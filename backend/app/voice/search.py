"""Voice similarity search implementation.

Owner: Thành viên 1 (Lê Đức Anh)
Reference:
  - Báo cáo 1 (Mục 2.8)
  - docs/Ke_hoach_Bao_cao_2_Nhom_25.md (Mục 3: format {intermediate, scores, top3})
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..schemas import CandidateScore, RankedMatch, VoiceSearchResult
from .extractor import (
    VECTOR_FIELDS,
    build_voice_vector,
    extract_voice_attributes,
    fit_index_stats,
)


def _load_index_stats(db: Session) -> tuple[dict[str, dict[str, float]], dict[str, Any]]:
    """Load fixed scaling statistics from `voice_index_stats`, or compute from DB rows."""
    row = (
        db.execute(
            text(
                """
                SELECT feature_set, extractor_version, stats, sample_count
                FROM voice_index_stats
                ORDER BY updated_at DESC
                LIMIT 1
                """
            )
        )
        .mappings()
        .first()
    )
    if row is not None and isinstance(row["stats"], dict):
        return row["stats"], {
            "feature_set": row["feature_set"],
            "extractor_version": row["extractor_version"],
            "sample_count": row["sample_count"],
            "source": "voice_index_stats",
        }

    feature_rows = [
        r["features"]
        for r in db.execute(
            text(
                """
                SELECT ava.features
                FROM audio_voice_attributes ava
                JOIN collection_members cm ON cm.audio_id = ava.audio_id
                """
            )
        )
        .mappings()
        .all()
        if isinstance(r["features"], dict)
    ]
    if not feature_rows:
        raise ValueError("No indexed voice features or voice_index_stats found in database")

    computed = fit_index_stats(feature_rows)
    return computed, {
        "feature_set": "computed_fallback",
        "extractor_version": None,
        "sample_count": len(feature_rows),
        "source": "audio_voice_attributes",
    }


def _cosine_similarities(query_vec: list[float], candidate_vecs: list[list[float]]) -> np.ndarray:
    """Compute cosine similarity between a query vector and a matrix of candidate vectors."""
    if not candidate_vecs:
        return np.empty(0, dtype=np.float64)

    query = np.asarray(query_vec, dtype=np.float64)
    matrix = np.asarray(candidate_vecs, dtype=np.float64)
    query_norm = float(np.linalg.norm(query))
    if query_norm <= 0.0:
        return np.zeros(len(candidate_vecs), dtype=np.float64)

    cand_norms = np.linalg.norm(matrix, axis=1)
    denom = cand_norms * query_norm
    dots = matrix @ query
    sims = np.divide(dots, denom, out=np.zeros_like(dots), where=denom > 0.0)
    return np.clip(sims, -1.0, 1.0)


def search_similar_voice(
    audio_path: Path,
    db: Session,
    top_k: int = 3,
) -> VoiceSearchResult:
    """Find top-k audio files with the most similar voice to the query audio."""
    raw_features = extract_voice_attributes(audio_path)
    index_stats, stats_meta = _load_index_stats(db)
    query_vector = build_voice_vector(raw_features, index_stats)
    expected_dim = len(query_vector)

    rows = (
        db.execute(
            text(
                """
                SELECT
                    ava.audio_id,
                    ava.zscore_vector,
                    ava.features,
                    af.external_id,
                    af.title,
                    sp.name AS speaker,
                    tp.name AS topic,
                    af.duration_seconds
                FROM audio_voice_attributes ava
                JOIN collection_members cm ON cm.audio_id = ava.audio_id
                JOIN audio_files af ON af.id = ava.audio_id
                LEFT JOIN speakers sp ON sp.id = af.speaker_id
                LEFT JOIN topics tp ON tp.id = coalesce(cm.topic_id, af.topic_id)
                ORDER BY ava.audio_id
                """
            )
        )
        .mappings()
        .all()
    )

    candidates: list[dict[str, Any]] = []
    candidate_vectors: list[list[float]] = []
    for row in rows:
        vec = row["zscore_vector"]
        if vec is None or len(vec) != expected_dim:
            if isinstance(row["features"], dict):
                vec = build_voice_vector(row["features"], index_stats)
            else:
                continue
        candidates.append(dict(row))
        candidate_vectors.append([float(v) for v in vec])

    similarities = _cosine_similarities(query_vector, candidate_vectors)

    ranked_pairs = sorted(
        zip(candidates, similarities.tolist(), strict=True),
        key=lambda item: (-item[1], item[0]["audio_id"]),
    )

    scores = [
        CandidateScore(audio_id=int(cand["audio_id"]), score=float(score))
        for cand, score in ranked_pairs
    ]
    limit = max(0, top_k)
    top_matches = [
        RankedMatch(
            audio_id=int(cand["audio_id"]),
            external_id=cand["external_id"],
            title=cand["title"],
            speaker=cand["speaker"],
            topic=cand["topic"],
            duration_seconds=(
                float(cand["duration_seconds"])
                if cand["duration_seconds"] is not None
                else None
            ),
            score=float(score),
        )
        for cand, score in ranked_pairs[:limit]
    ]

    intermediate = {
        "raw_features": raw_features,
        "zscore_vector_dim": expected_dim,
        "zscore_vector_sample": {
            name: round(val, 6)
            for name, val in zip(VECTOR_FIELDS[:10], query_vector[:10], strict=True)
        },
        "zscore_vector": [round(val, 6) for val in query_vector],
        "index_stats_meta": stats_meta,
        "stats_sample": {
            name: index_stats[name]
            for name in VECTOR_FIELDS[:5]
            if name in index_stats
        },
        "candidate_count": len(candidates),
    }

    return VoiceSearchResult(
        intermediate=intermediate,
        scores=scores,
        top3=top_matches,
    )
