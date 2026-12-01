"""Run the two search branches for Requirement 4.

Owner: Thành viên 3 (Hoàng Trung Kiên)
Integrates:
  - backend/app/voice/search.py (TV1)
  - backend/app/content/search.py (TV2)
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from math import isclose, isfinite
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..content.search import search_similar_content
from ..schemas import CombinedSearchResponse, ContentSearchResult, VoiceSearchResult
from ..voice.search import search_similar_voice


def _search_with_session(search, engine, audio_path: Path, top_k: int):
    with Session(engine) as branch_db:
        return search(audio_path, branch_db, top_k=top_k)


def _checked_ranking(result, top_k: int):
    scores = {candidate.audio_id: candidate.score for candidate in result.scores}
    if len(scores) != len(result.scores) or not all(isfinite(score) for score in scores.values()):
        raise ValueError("Search returned duplicate candidates or non-finite scores")
    if len(scores) < top_k:
        raise HTTPException(409, "The search index has too few usable candidates")

    matches = sorted(result.top3, key=lambda item: (-item.score, item.audio_id))
    highest_scores = sorted(scores.values(), reverse=True)[:top_k]
    if (
        len(matches) != top_k
        or len({item.audio_id for item in matches}) != top_k
        or any(
            item.audio_id not in scores
            or not isclose(item.score, scores[item.audio_id])
            or not isclose(item.score, expected_score)
            for item, expected_score in zip(matches, highest_scores, strict=True)
        )
    ):
        raise ValueError("Search returned an inconsistent top ranking")
    return result.model_copy(update={"top3": matches})


def search_audio_combined(
    audio_path: Path,
    input_filename: str,
    db: Session,
    *,
    top_k: int = 3,
) -> CombinedSearchResponse:
    """Run both branches in separate database sessions and combine their results."""
    started = time.perf_counter()
    engine = db.get_bind().engine
    with ThreadPoolExecutor(max_workers=2) as executor:
        content_job = executor.submit(_search_with_session, search_similar_content, engine, audio_path, top_k)
        voice_job = executor.submit(_search_with_session, search_similar_voice, engine, audio_path, top_k)
        content = _checked_ranking(ContentSearchResult.model_validate(content_job.result()), top_k)
        voice = _checked_ranking(VoiceSearchResult.model_validate(voice_job.result()), top_k)

    return CombinedSearchResponse(
        input_filename=input_filename,
        elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
        content=content,
        voice=voice,
    )
