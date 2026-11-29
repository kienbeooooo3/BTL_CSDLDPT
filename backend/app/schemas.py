"""Shared Pydantic schemas (data contracts) for Group 25 - Report 2.

Owner: Thành viên 3 (Hoàng Trung Kiên) — chốt chuẩn giao tiếp giữa nhánh Giọng nói (TV1),
nhánh Nội dung (TV2) và tầng API/CSDL (TV3).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RankedMatch(BaseModel):
    """One ranked candidate item returned by voice or content search."""

    audio_id: int
    external_id: str | None = None
    title: str | None = None
    speaker: str | None = None
    topic: str | None = None
    duration_seconds: float | None = None
    score: float = Field(..., description="Cosine similarity score in descending order")


class CandidateScore(BaseModel):
    """Intermediate cosine similarity score for a candidate in the index."""

    audio_id: int
    score: float


class VoiceSearchResult(BaseModel):
    """Standard output contract for Thành viên 1 (Voice branch)."""

    intermediate: dict[str, Any] = Field(
        default_factory=dict,
        description="Raw acoustic features, z-score normalized vector sample, index stats metadata",
    )
    scores: list[CandidateScore] = Field(
        default_factory=list,
        description="Intermediate similarity scores across indexed candidates",
    )
    top3: list[RankedMatch] = Field(
        default_factory=list,
        description="Top 3 most similar audio files by voice (descending score)",
    )


class ContentSearchResult(BaseModel):
    """Standard output contract for Thành viên 2 (Content branch)."""

    intermediate: dict[str, Any] = Field(
        default_factory=dict,
        description="ASR transcript, keywords, predicted topic, entities, summary, embedding sample",
    )
    scores: list[CandidateScore] = Field(
        default_factory=list,
        description="Intermediate similarity scores across indexed candidates",
    )
    top3: list[RankedMatch] = Field(
        default_factory=list,
        description="Top 3 most similar audio files by content (descending score)",
    )


class CombinedSearchResponse(BaseModel):
    """Combined search output for Requirement 4 (3 content matches + 3 voice matches)."""

    input_filename: str
    elapsed_ms: float
    content: ContentSearchResult
    voice: VoiceSearchResult


class AudioAttributesResponse(BaseModel):
    """Stored metadata and extracted voice/content attributes for one audio file."""

    audio_id: int
    external_id: str
    title: str
    speaker: str | None = None
    topic: str | None = None
    voice_attributes: dict[str, Any] | None = None
    content_attributes: dict[str, Any] | None = None


class IngestAudioResponse(BaseModel):
    """Response returned after uploading and indexing a new audio file."""

    audio_id: int
    external_id: str
    relative_path: str
    status: str = "indexed"


class ExtractionStatusResponse(BaseModel):
    """Background batch extraction status."""

    state: str = Field(..., description="idle | running | completed | failed")
    processed: int = 0
    total: int = 0
    detail: str | None = None
