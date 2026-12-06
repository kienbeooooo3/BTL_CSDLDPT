"""Management and v2 search endpoints for Report 2."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import (
    AudioAttributesResponse,
    CombinedSearchResponse,
    ExtractionStatusResponse,
    IngestAudioResponse,
)
from ..services.audio_manager import (
    begin_missing_extraction,
    delete_audio_file,
    extract_missing_attributes_task,
    get_audio_attributes,
    get_extraction_status,
    ingest_audio_file,
    reextract_audio,
)
from ..services.audio_upload import read_audio_metadata, staged_audio_upload
from ..services.search_pipeline import search_audio_combined
from ..voice.extractor import AudioDurationError

router = APIRouter(tags=["Report 2 - Management & Search"])


@router.post("/api/audio", response_model=IngestAudioResponse)
def upload_and_index_audio(
    file: UploadFile = File(...),
    title: str | None = Form(None),
    speaker_name: str | None = Form(None),
    topic_id: int | None = Form(None),
    transcript: str | None = Form(None),
    db: Session = Depends(get_db),
):
    """Upload 1 audio file mới, trích xuất toàn bộ đặc trưng và lưu vào CSDL."""
    try:
        return ingest_audio_file(
            file,
            db,
            title=title,
            speaker_name=speaker_name,
            topic_id=topic_id,
            transcript=transcript,
        )
    except AudioDurationError as exc:
        raise HTTPException(422, str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.get("/api/audio/{audio_id}/attributes", response_model=AudioAttributesResponse)
def read_audio_attributes(audio_id: int, db: Session = Depends(get_db)):
    """Xem toàn bộ đặc trưng giọng nói và nội dung đã lưu trong CSDL của 1 audio_id."""
    return get_audio_attributes(audio_id, db)


@router.post("/api/audio/{audio_id}/extract", response_model=AudioAttributesResponse)
def extract_single_audio(audio_id: int, db: Session = Depends(get_db)):
    """Chạy lại trích xuất đặc trưng giọng nói + nội dung cho 1 audio_id."""
    try:
        return reextract_audio(audio_id, db)
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.post("/api/attributes/extract-missing", response_model=ExtractionStatusResponse, status_code=202)
def trigger_missing_extraction(background_tasks: BackgroundTasks):
    """Kích hoạt tác vụ nền trích xuất đặc trưng cho các file còn thiếu trong DB."""
    if begin_missing_extraction():
        background_tasks.add_task(extract_missing_attributes_task)
    return get_extraction_status()


@router.get("/api/attributes/status", response_model=ExtractionStatusResponse)
def read_extraction_status():
    """Xem tiến độ tác vụ trích xuất đặc trưng chạy nền."""
    return get_extraction_status()


@router.delete("/api/audio/{audio_id}")
def remove_audio(
    audio_id: int,
    delete_disk_file: bool = False,
    db: Session = Depends(get_db),
):
    """Xóa bản ghi audio khỏi CSDL (và tùy chọn xóa file trên đĩa)."""
    return delete_audio_file(audio_id, db, delete_disk_file=delete_disk_file)


@router.post("/api/v2/search-audio", response_model=CombinedSearchResponse)
def search_audio_v2(
    file: UploadFile = File(...),
    top_k: int = Form(3, ge=1, le=3),
    db: Session = Depends(get_db),
):
    """Tìm kiếm âm thanh theo luồng tích hợp mới (TV1 giọng nói z-score + TV2 nội dung)."""
    try:
        with staged_audio_upload(file) as path:
            try:
                metadata = read_audio_metadata(path)
            except HTTPException as exc:
                if exc.status_code != 503:
                    raise
            else:
                if metadata["duration_seconds"] < 10:
                    raise HTTPException(422, "Audio duration must be at least 10 seconds")
            return search_audio_combined(path, file.filename or path.name, db, top_k=top_k)
    except AudioDurationError as exc:
        raise HTTPException(422, str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc
