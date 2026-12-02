
"""Content similarity search."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..schemas import (
    CandidateScore,
    ContentSearchResult,
    RankedMatch,
)
from .extractor import (
    embed_transcript,
    extract_content_attributes,
    pool_embedding,
    transcribe_audio,
)


def _parse_vector(value: str | list | tuple) -> np.ndarray:
    if isinstance(value, str):
        value = value.strip().strip("[]")
        vector = np.fromstring(
            value,
            sep=",",
            dtype=np.float32,
        )
    else:
        vector = np.asarray(
            value,
            dtype=np.float32,
        )

    if vector.size != 384:
        raise ValueError(
            f"Expected a 384-dimensional content vector, "
            f"received {vector.size}"
        )

    norm = np.linalg.norm(vector)

    if norm <= 0:
        raise ValueError(
            "Database contains an invalid content vector"
        )

    return vector / norm


def search_similar_content(
    audio_path: Path,
    db: Session,
    top_k: int = 3,
    *,
    exclude_audio_ids: set[int] | None = None,
) -> ContentSearchResult:
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    exclude_audio_ids = exclude_audio_ids or set()

    timings: dict[str, float] = {}
    started = time.perf_counter()

    # 1. Nhận dạng giọng nói thành transcript.
    asr_result = transcribe_audio(audio_path)
    transcript = asr_result["transcript"]

    timings["asr_s"] = time.perf_counter() - started

    # 2. Lấy IDF đã được tính trên toàn bộ dữ liệu.
    idf_rows = db.execute(
        text(
            "SELECT term, idf FROM audio_content_idf"
        )
    ).mappings().all()

    corpus_idf = {
        row["term"]: float(row["idf"])
        for row in idf_rows
    }

    if not corpus_idf:
        raise ValueError(
            "audio_content_idf is empty. "
            "Run scripts/extract_attributes.py "
            "with --content-only before searching."
        )

    # 3. Mã hóa các đoạn một lần.
    # Dùng chung embedding cho truy vấn và phân loại chủ đề.
    step = time.perf_counter()

    chunks, chunk_vectors = embed_transcript(transcript)

    query_vector = np.asarray(
        pool_embedding(chunk_vectors),
        dtype=np.float32,
    )

    timings["embedding_s"] = (
        time.perf_counter() - step
    )

    query_norm = np.linalg.norm(query_vector)

    if query_vector.size != 384 or query_norm <= 0:
        raise ValueError(
            "Invalid query content embedding"
        )

    query_vector = query_vector / query_norm

    # 4. Trích xuất thuộc tính nội dung.
    step = time.perf_counter()

    attributes = extract_content_attributes(
        transcript,
        corpus_idf=corpus_idf,
        chunks=chunks,
        chunk_vectors=chunk_vectors,
    )

    attributes["language"] = asr_result["language"]

    timings["attributes_s"] = (
        time.perf_counter() - step
    )

    # 5. Lấy các audio thuộc collection_members có embedding nội dung.
    step = time.perf_counter()

    rows = db.execute(
        text("""
            SELECT
                a.id AS audio_id,
                a.external_id,
                a.title,
                a.duration_seconds,
                sp.name AS speaker,
                ca.main_topic AS topic,
                f.content_embedding::text AS content_embedding
            FROM audio_files a
            JOIN collection_members cm
                ON cm.audio_id = a.id
            JOIN audio_features f
                ON f.audio_id = a.id
            LEFT JOIN audio_content_attributes ca
                ON ca.audio_id = a.id
            LEFT JOIN speakers sp
                ON sp.id = a.speaker_id
            WHERE f.content_embedding IS NOT NULL
            ORDER BY a.id
        """)
    ).mappings().all()

    if not rows:
        raise ValueError(
            "No audio files with content embeddings found "
            "in collection_members."
        )

    # 6. Tính Cosine Similarity.
    # Loại các audio được yêu cầu loại khỏi kết quả.
    candidates = []

    for row in rows:
        if row["audio_id"] in exclude_audio_ids:
            continue

        candidate_vector = _parse_vector(
            row["content_embedding"]
        )

        score = float(
            np.dot(query_vector, candidate_vector)
        )

        candidates.append({
            "audio_id": row["audio_id"],
            "external_id": row["external_id"],
            "title": row["title"],
            "speaker": row["speaker"],
            "topic": row["topic"],
            "duration_seconds": row["duration_seconds"],
            "score": score,
        })

    if not candidates:
        raise ValueError(
            "No candidates left after exclusions"
        )

    # Điểm cao hơn xếp trước.
    # Nếu hòa điểm, audio_id nhỏ hơn xếp trước.
    candidates.sort(
        key=lambda item: (
            -item["score"],
            item["audio_id"],
        )
    )

    timings["db_and_cosine_s"] = (
        time.perf_counter() - step
    )

    timings["total_s"] = (
        time.perf_counter() - started
    )

    # 7. Chuyển đổi sang schema kết quả.
    scores = [
        CandidateScore(
            audio_id=item["audio_id"],
            score=item["score"],
        )
        for item in candidates
    ]

    top3 = [
        RankedMatch(
            audio_id=item["audio_id"],
            external_id=item["external_id"],
            title=item["title"],
            speaker=item["speaker"],
            topic=item["topic"],
            duration_seconds=item["duration_seconds"],
            score=item["score"],
        )
        for item in candidates[:top_k]
    ]

    # 8. Các thông tin trung gian phục vụ hiển thị và đánh giá.
    intermediate = {
        "transcript": transcript,
        "language": asr_result["language"],
        "duration_seconds": asr_result["duration_seconds"],
        "asr_model": asr_result["asr_model"],
        "asr_version": asr_result["asr_version"],
        "asr_config": asr_result["asr_config"],
        "word_count": attributes["word_count"],
        "sentence_count": attributes["sentence_count"],
        "keywords": attributes["keywords"],
        "main_topic": attributes["main_topic"],
        "topic_labels": attributes["topic_labels"],
        "topic_scores": attributes["topic_scores"],
        "entities": {
            "person_entities": attributes["person_entities"],
            "organization_entities": attributes["organization_entities"],
            "location_entities": attributes["location_entities"],
            "time_entities": attributes["time_entities"],
        },
        "summary": attributes["summary"],
        "embedding_model": attributes["embedding_model"],
        "embedding_dimensions": int(query_vector.size),
        "chunk_count": len(chunks),
        "embedding_preview": (
            query_vector[:10].astype(float).tolist()
        ),
        "candidate_count": len(candidates),
        "timings_s": {
            key: round(value, 3)
            for key, value in timings.items()
        },
    }

    return ContentSearchResult(
        intermediate=intermediate,
        scores=scores,
        top3=top3,
    )
