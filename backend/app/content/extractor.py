
"""Content ASR, NLP attribute extraction & embedding."""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np
from faster_whisper import WhisperModel

from ..config import EMBEDDING_MODEL, PROJECT_ROOT
  
# Thêm thư mục gốc dự án để import được scripts khi chạy từ backend.
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ..embedding import get_model, transcript_chunks  # noqa: E402
from ..voice.extractor import _read_pcm  # noqa: E402
from scripts.content_attributes import (  # noqa: E402
    corpus_idf as calculate_corpus_idf,
    extract_content,
    term_frequency,
    tfidf_vector,
)
from scripts.curate_librispeech_long import TOPIC_PROFILES, profile_vectors  # noqa: E402

SAMPLE_RATE = 16_000
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")


@lru_cache(maxsize=1)
def get_whisper() -> WhisperModel:
    """Tải và cache mô hình Whisper ASR một lần cho mỗi tiến trình."""
    return WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")


def load_mono_16k(path: str | Path) -> np.ndarray:
    """Giải mã bất kỳ định dạng âm thanh nào về mảng float32 mono 16 kHz."""
    return _read_pcm(Path(path))


@lru_cache(maxsize=1)
def _topic_profiles() -> tuple[list[str], np.ndarray]:
    """Mã hóa hồ sơ chủ đề một lần cho mỗi tiến trình."""
    return list(TOPIC_PROFILES), np.asarray(
        profile_vectors(),
        dtype=np.float32,
    )


def _embed_chunks(chunks: list[str]) -> np.ndarray:
    if not chunks:
        raise ValueError("Transcript is empty")

    vectors = np.asarray(
        list(get_model().embed(chunks)),
        dtype=np.float32,
    )

    if vectors.ndim != 2 or vectors.shape[1] != 384:
        raise ValueError(
            "Embedding model must return 384-dimensional vectors"
        )

    norms = np.linalg.norm(vectors, axis=1, keepdims=True)

    if np.any(norms <= 0):
        raise ValueError("Invalid embedding vector")

    return vectors / norms


def embed_transcript(transcript: str) -> tuple[list[str], np.ndarray]:
    """Chia transcript thành các đoạn và mã hóa embedding."""
    chunks = transcript_chunks(transcript)
    return chunks, _embed_chunks(chunks)


def pool_embedding(chunk_vectors: np.ndarray) -> list[float]:
    """Gộp embedding các đoạn thành một vector đại diện."""
    embedding = chunk_vectors.mean(axis=0)
    norm = float(np.linalg.norm(embedding))

    if norm <= 0:
        raise ValueError("Cannot normalize content embedding")

    return (embedding / norm).astype(float).tolist()


def transcribe_audio(audio_path: Path) -> dict[str, Any]:
    audio_path = Path(audio_path)

    if not audio_path.is_file():
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

    audio = load_mono_16k(audio_path).reshape(-1)

    segments, info = get_whisper().transcribe(
        audio,
        beam_size=1,
        vad_filter=True,
    )

    transcript = " ".join(
        segment.text.strip()
        for segment in segments
        if segment.text.strip()
    )
    transcript = " ".join(transcript.split())

    if not transcript:
        raise ValueError(
            "Whisper could not recognize any speech"
        )

    return {
        "transcript": transcript,
        "language": info.language or "unknown",
        "duration_seconds": round(
            audio.size / SAMPLE_RATE,
            3,
        ),
        "asr_model": WHISPER_MODEL,
        "asr_version": version("faster-whisper"),
        "asr_config": {
            "device": "cpu",
            "compute_type": "int8",
            "beam_size": 1,
            "vad_filter": True,
            "sample_rate": SAMPLE_RATE,
        },
    }


def extract_content_attributes(
    transcript: str,
    corpus_idf: dict[str, float] | None = None,
    *,
    chunks: list[str] | None = None,
    chunk_vectors: np.ndarray | None = None,
) -> dict[str, Any]:
    """Trích xuất thuộc tính nội dung từ transcript."""
    transcript = " ".join(transcript.split())

    if not transcript:
        raise ValueError("Transcript must not be empty")

    frequency = term_frequency(transcript)

    if not frequency:
        raise ValueError(
            "Transcript contains no indexable terms"
        )

    # Dùng IDF nội bộ nếu gọi độc lập.
    # Tìm kiếm thực tế sử dụng IDF từ toàn bộ dữ liệu trong CSDL.
    idf = (
        calculate_corpus_idf([frequency])
        if corpus_idf is None
        else corpus_idf
    )

    weights = tfidf_vector(frequency, idf)

    if chunks is None or chunk_vectors is None:
        chunks, chunk_vectors = embed_transcript(transcript)

    names, profiles = _topic_profiles()

    topic_scores_array = (
        chunk_vectors @ profiles.T
    ).mean(axis=0)

    topic_scores = {
        name: float(score)
        for name, score in zip(
            names,
            topic_scores_array,
            strict=True,
        )
    }

    winner_index = int(np.argmax(topic_scores_array))
    main_topic = names[winner_index]

    # Chọn đoạn có độ tương đồng cao nhất với chủ đề chính.
    evidence_index = int(
        np.argmax(chunk_vectors @ profiles[winner_index])
    )
    evidence = chunks[evidence_index]

    return extract_content(
        transcript=transcript,
        language="en",
        main_topic=main_topic,
        evidence=evidence,
        weights=weights,
        frequency=frequency,
        topic_scores=topic_scores,
        embedding_model=EMBEDDING_MODEL,
    )


def build_content_embedding(transcript: str) -> list[float]:
    """Tạo embedding đại diện cho toàn bộ transcript."""
    _, vectors = embed_transcript(transcript)
    return pool_embedding(vectors)
