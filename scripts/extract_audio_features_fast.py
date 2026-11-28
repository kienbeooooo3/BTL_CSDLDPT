"""Populate missing speaker embeddings and acoustic features from one 6-second window."""

import os
import re
import sys
from pathlib import Path

import librosa
import numpy as np
import torch
import torchaudio
from sqlalchemy import create_engine, text
from speechbrain.inference.speaker import EncoderClassifier


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))
SPEAKER_MODEL = os.getenv("SPEAKER_MODEL", "speechbrain/spkrec-ecapa-voxceleb")
MODEL_DIR = DATASET_ROOT / "models" / "spkrec-ecapa-voxceleb"
SAMPLE_RATE = 16000
WINDOW_SECONDS = 6


def normalize(vector):
    vector = np.asarray(vector, dtype=np.float32)
    magnitude = np.linalg.norm(vector)
    return vector / magnitude if magnitude else vector


def parse_vector(value):
    return np.fromstring(value.strip("[]"), sep=",", dtype=np.float32)


def extract_fast(path: Path, classifier) -> dict:
    waveform, sample_rate = torchaudio.load(path)
    waveform = waveform.mean(dim=0, keepdim=True)
    if sample_rate != SAMPLE_RATE:
        waveform = torchaudio.functional.resample(waveform, sample_rate, SAMPLE_RATE)
        sample_rate = SAMPLE_RATE

    total = waveform.shape[-1]
    window = WINDOW_SECONDS * SAMPLE_RATE
    # Center the window in the recording.
    start = max(0, (total - window) // 2)
    chunk = waveform[:, start : start + window]
    if chunk.shape[-1] < window:
        chunk = torch.nn.functional.pad(chunk, (0, window - chunk.shape[-1]))

    with torch.inference_mode():
        emb = classifier.encode_batch(chunk).squeeze(1).cpu().numpy()
    # When there is only one window encode_batch keeps an extra batch dim,
    # so collapse it again to a 1-D 192d vector.
    emb = np.asarray(emb).reshape(-1)

    sampled = chunk.squeeze().numpy()
    mfcc = librosa.feature.mfcc(y=sampled, sr=sample_rate, n_mfcc=13).mean(axis=1)
    rms = float(librosa.feature.rms(y=sampled).mean())
    centroid = float(librosa.feature.spectral_centroid(y=sampled, sr=sample_rate).mean())
    pitches = librosa.yin(sampled, fmin=65, fmax=400, sr=sample_rate)
    pitches = pitches[np.isfinite(pitches)]

    return {
        "speaker_embedding": normalize(emb),
        "mfcc_mean": mfcc.astype(np.float32),
        "pitch_mean_hz": float(pitches.mean()) if pitches.size else None,
        "pitch_std_hz": float(pitches.std()) if pitches.size else None,
        "rms_energy": rms,
        "spectral_centroid_hz": centroid,
        "analyzed_seconds": len(sampled) / sample_rate,
    }


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(DATABASE_URL)
    classifier = EncoderClassifier.from_hparams(
        source=SPEAKER_MODEL,
        savedir=str(MODEL_DIR),
        run_opts={"device": "cpu"},
    )

    with engine.connect() as conn:
        files = conn.execute(
            text(
                """
                SELECT a.id, a.external_id, a.relative_path, a.duration_seconds,
                  (SELECT avg(s.embedding)::text FROM transcript_segments s
                   WHERE s.audio_id = a.id) content_embedding,
                  (SELECT string_agg(s.transcript, ' ') FROM transcript_segments s
                   WHERE s.audio_id = a.id) transcript
                FROM audio_files a
                JOIN collection_members m ON m.audio_id = a.id
                LEFT JOIN audio_features f ON f.audio_id = a.id
                WHERE f.speaker_embedding IS NULL
                ORDER BY a.id
                """
                + (" LIMIT :limit" if args.limit else "")
            ),
            {"limit": args.limit} if args.limit else {},
        ).mappings().all()

    completed = 0
    for number, item in enumerate(files, 1):
        path = DATASET_ROOT / item["relative_path"]
        try:
            features = extract_fast(path, classifier)
            content_embedding = normalize(parse_vector(item["content_embedding"]))
            word_count = len(re.findall(r"\b[A-Za-z]+(?:'[A-Za-z]+)?\b", item["transcript"]))
            speaking_rate = word_count / (item["duration_seconds"] / 60)

            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO audio_features (
                          audio_id, content_embedding, speaker_embedding, mfcc_mean,
                          pitch_mean_hz, pitch_std_hz, rms_energy,
                          spectral_centroid_hz, speaking_rate_wpm, analyzed_seconds,
                          speaker_model, extracted_at
                        ) VALUES (
                          :audio_id, :content_embedding, :speaker_embedding, :mfcc_mean,
                          :pitch_mean_hz, :pitch_std_hz, :rms_energy,
                          :spectral_centroid_hz, :speaking_rate_wpm, :analyzed_seconds,
                          :speaker_model, NOW()
                        )
                        ON CONFLICT (audio_id) DO UPDATE SET
                          content_embedding = EXCLUDED.content_embedding,
                          speaker_embedding = EXCLUDED.speaker_embedding,
                          mfcc_mean = EXCLUDED.mfcc_mean,
                          pitch_mean_hz = EXCLUDED.pitch_mean_hz,
                          pitch_std_hz = EXCLUDED.pitch_std_hz,
                          rms_energy = EXCLUDED.rms_energy,
                          spectral_centroid_hz = EXCLUDED.spectral_centroid_hz,
                          speaking_rate_wpm = EXCLUDED.speaking_rate_wpm,
                          analyzed_seconds = EXCLUDED.analyzed_seconds,
                          speaker_model = EXCLUDED.speaker_model,
                          extracted_at = NOW()
                        """
                    ),
                    {
                        "audio_id": item["id"],
                        "content_embedding": str(content_embedding.tolist()),
                        "speaker_embedding": str(features["speaker_embedding"].tolist()),
                        "mfcc_mean": str(features["mfcc_mean"].tolist()),
                        "pitch_mean_hz": features["pitch_mean_hz"],
                        "pitch_std_hz": features["pitch_std_hz"],
                        "rms_energy": features["rms_energy"],
                        "spectral_centroid_hz": features["spectral_centroid_hz"],
                        "speaking_rate_wpm": speaking_rate,
                        "analyzed_seconds": features["analyzed_seconds"],
                        "speaker_model": SPEAKER_MODEL,
                    },
                )
            completed += 1
            print(f"[{number}/{len(files)}] {item['external_id']}: saved", flush=True)
        except Exception as error:
            print(f"[{number}/{len(files)}] {item['external_id']}: ERROR {error}", flush=True)

    print(f"Completed {completed}/{len(files)} pending files", flush=True)
    if completed != len(files):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
