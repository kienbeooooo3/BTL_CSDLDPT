"""Single-file audio inference pipeline.

Extract content (384d) and speaker (192d) embeddings from a single audio file
and rank the closest matches stored in the database.

Used both by:
- ``extract_audio_features.py`` style batch jobs (audio_features table).
- ``/api/search-audio`` endpoint: take an uploaded audio file and return
  the top-3 files with similar content and top-3 files with similar voice.

The pipeline is intentionally idempotent and CPU-friendly.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
import torchaudio
from faster_whisper import WhisperModel
from sqlalchemy import create_engine, text
from speechbrain.inference.speaker import EncoderClassifier

from .embedding import get_model, transcript_chunks


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
SPEAKER_MODEL = os.getenv("SPEAKER_MODEL", "speechbrain/spkrec-ecapa-voxceleb")
SAMPLE_RATE = 16_000
WINDOW_SECONDS = 6
WINDOW_COUNT = 5
TOP_K = 3


# ---------------------------------------------------------------------------
# Model loaders (cached, single instance per process)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_speaker_classifier():
    savedir = Path(os.getenv("DATASET_ROOT", "/app/dataset")) / "models" / "spkrec-ecapa-voxceleb"
    savedir.mkdir(parents=True, exist_ok=True)
    return EncoderClassifier.from_hparams(
        source=SPEAKER_MODEL,
        savedir=str(savedir),
        run_opts={"device": "cpu"},
    )


@lru_cache(maxsize=1)
def get_whisper() -> WhisperModel:
    return WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize(vector: np.ndarray) -> np.ndarray:
    vector = np.asarray(vector, dtype=np.float32)
    magnitude = float(np.linalg.norm(vector))
    return vector / magnitude if magnitude else vector


def load_mono_16k(path: str | Path) -> torch.Tensor:
    """Load any audio file (sph/wav/mp3/flac) and return mono waveform at 16 kHz."""
    waveform, sample_rate = torchaudio.load(str(path))
    if waveform.shape[0] > 1:
        waveform = waveform.mean(dim=0, keepdim=True)
    if sample_rate != SAMPLE_RATE:
        waveform = torchaudio.functional.resample(waveform, sample_rate, SAMPLE_RATE)
    return waveform


def select_windows(waveform: torch.Tensor) -> list[torch.Tensor]:
    """Pick up to WINDOW_COUNT non-silent 6-second windows from the waveform."""
    window = WINDOW_SECONDS * SAMPLE_RATE
    total = waveform.shape[-1]
    if total <= window:
        return [torch.nn.functional.pad(waveform, (0, window - total))]

    starts = np.linspace(0, total - window, WINDOW_COUNT, dtype=int)
    windows = [waveform[:, s : s + window] for s in starts]
    energetic = [w for w in windows if w.square().mean().item() > 1e-6]
    return energetic or windows


def transcribe(audio: str | Path | torch.Tensor) -> str:
    """Transcribe a file or its decoded mono 16 kHz waveform."""
    waveform = load_mono_16k(audio) if isinstance(audio, (str, Path)) else audio
    model = get_whisper()
    segments, _ = model.transcribe(waveform.squeeze(0).cpu().numpy(), beam_size=1, vad_filter=True)
    return " ".join(seg.text.strip() for seg in segments).strip()


def embed_content(chunks: list[str]) -> np.ndarray:
    """Encode normalized transcript chunks into a 384-d content embedding."""
    if not chunks:
        return np.zeros(384, dtype=np.float32)
    vectors = np.asarray(list(get_model().embed(chunks)), dtype=np.float32)
    return normalize(vectors.mean(axis=0))


def embed_speaker(windows: list[torch.Tensor]) -> np.ndarray:
    """Encode speech windows into a 192-d ECAPA-TDNN speaker embedding."""
    classifier = get_speaker_classifier()
    with torch.inference_mode():
        batch = torch.cat(windows, dim=0)
        embeddings = classifier.encode_batch(batch).squeeze(1).cpu().numpy()
    return normalize(embeddings.mean(axis=0))


# ---------------------------------------------------------------------------
# Database queries
# ---------------------------------------------------------------------------

def fetch_candidates(engine) -> list[dict]:
    """Load embeddings and metadata for the searchable collection."""
    sql = text(
        """
        SELECT a.id, a.external_id, a.title, a.relative_path, a.duration_seconds,
               sp.name AS speaker, t.name AS topic,
               f.content_embedding::text AS content_embedding,
               f.speaker_embedding::text AS speaker_embedding
        FROM audio_files a
        JOIN collection_members m ON m.audio_id = a.id
        JOIN audio_features f ON f.audio_id = a.id
        LEFT JOIN speakers sp ON sp.id = a.speaker_id
        JOIN topics t ON t.id = m.topic_id
        """
    )
    with engine.connect() as conn:
        rows = conn.execute(sql).mappings().all()
    out = []
    for row in rows:
        out.append(
            {
                "audio_id": row["id"],
                "external_id": row["external_id"],
                "title": row["title"],
                "relative_path": row["relative_path"],
                "duration_seconds": row["duration_seconds"],
                "speaker": row["speaker"],
                "topic": row["topic"],
                "content_embedding": _parse_vector(row["content_embedding"]),
                "speaker_embedding": _parse_vector(row["speaker_embedding"]),
            }
        )
    return out


def _parse_vector(value: str | None) -> np.ndarray | None:
    if value is None:
        return None
    return np.fromstring(value.strip("[]"), sep=",", dtype=np.float32)


def rank_by(candidates: list[dict], query: np.ndarray, embedding_key: str, k: int) -> list[dict]:
    """Return the top-k candidates sorted by cosine similarity to ``query``."""
    scored: list[tuple[float, dict]] = []
    for cand in candidates:
        vec = cand.get(embedding_key)
        if vec is None or vec.size == 0 or query is None or query.size == 0:
            continue
        denom = float(np.linalg.norm(vec) * np.linalg.norm(query))
        if denom == 0:
            continue
        score = float(np.dot(vec, query) / denom)
        scored.append((score, cand))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {**cand, "score": round(score, 6)}
        for score, cand in scored[:k]
    ]


# ---------------------------------------------------------------------------
# Main entry: used by both the API endpoint and the CLI
# ---------------------------------------------------------------------------

def infer_file(path: str | Path, engine=None, *, include_diagnostics: bool = False) -> dict:
    """End-to-end inference for a single audio file."""
    engine = engine or create_engine(DATABASE_URL)
    waveform = load_mono_16k(path)
    transcript = transcribe(waveform)
    chunks = transcript_chunks(transcript)
    windows = select_windows(waveform)
    content_vec = embed_content(chunks)
    speaker_vec = embed_speaker(windows)
    candidates = fetch_candidates(engine)

    content_matches = rank_by(candidates, content_vec, "content_embedding", TOP_K)
    speaker_matches = rank_by(candidates, speaker_vec, "speaker_embedding", TOP_K)

    result = {
        "input_path": str(path),
        "transcript": transcript,
        "content_embedding_norm": float(np.linalg.norm(content_vec)),
        "speaker_embedding_norm": float(np.linalg.norm(speaker_vec)),
        "content_matches": content_matches,
        "speaker_matches": speaker_matches,
    }
    if include_diagnostics:
        result["diagnostics"] = {
            "sample_rate_hz": SAMPLE_RATE,
            "channels": waveform.shape[0],
            "duration_seconds": round(waveform.shape[-1] / SAMPLE_RATE, 3),
            "candidate_count": len(candidates),
            "content_chunks": len(chunks),
            "speaker_windows": len(windows),
            "speaker_window_seconds": WINDOW_SECONDS,
            "content_vector_dimensions": content_vec.size,
            "speaker_vector_dimensions": speaker_vec.size,
            "content_vector_preview": [round(float(value), 6) for value in content_vec[:6]],
            "speaker_vector_preview": [round(float(value), 6) for value in speaker_vec[:6]],
        }
    return result


def main():
    """CLI: ``python infer_audio.py <path-to-audio>`` for ad-hoc verification."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--diagnostics", action="store_true")
    args = parser.parse_args()

    result = infer_file(args.path, include_diagnostics=args.diagnostics)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
