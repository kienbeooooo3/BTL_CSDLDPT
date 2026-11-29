"""Management & v2 search API endpoints (TODO skeleton).

Owner: Thành viên 3 (Hoàng Trung Kiên)
Note: Các endpoint hiện có trong app/main.py được giữ nguyên. Router này cung cấp
khung API để nhóm tự hoàn thiện phần quản lý file, trích xuất đặc trưng và tìm kiếm v2.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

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
    delete_audio_file,
    extract_missing_attributes_task,
    get_audio_attributes,
    get_extraction_status,
    ingest_audio_file,
    reextract_audio,
)
from ..services.search_pipeline import search_audio_combined

router = APIRouter(tags=["Report 2 - Management & Pipeline (TODO)"])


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
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.get("/api/audio/{audio_id}/attributes", response_model=AudioAttributesResponse)
def read_audio_attributes(audio_id: int, db: Session = Depends(get_db)):
    """Xem toàn bộ đặc trưng giọng nói và nội dung đã lưu trong CSDL của 1 audio_id."""
    try:
        return get_audio_attributes(audio_id, db)
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.post("/api/audio/{audio_id}/extract", response_model=AudioAttributesResponse)
def extract_single_audio(audio_id: int, db: Session = Depends(get_db)):
    """Chạy lại trích xuất đặc trưng giọng nói + nội dung cho 1 audio_id."""
    try:
        return reextract_audio(audio_id, db)
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.post("/api/attributes/extract-missing")
def trigger_missing_extraction(background_tasks: BackgroundTasks):
    """Kích hoạt tác vụ nền trích xuất đặc trưng cho các file còn thiếu trong DB."""
    # TODO (Thành viên 3): kiểm tra nếu job đang chạy thì trả về trạng thái hiện tại,
    # ngược lại đưa extract_missing_attributes_task vào background_tasks.
    _ = (background_tasks, extract_missing_attributes_task)
    raise HTTPException(501, "TODO (Thành viên 3): implement trigger_missing_extraction")


@router.get("/api/attributes/status", response_model=ExtractionStatusResponse)
def read_extraction_status():
    """Xem tiến độ tác vụ trích xuất đặc trưng chạy nền."""
    try:
        return get_extraction_status()
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.delete("/api/audio/{audio_id}")
def remove_audio(
    audio_id: int,
    delete_disk_file: bool = False,
    db: Session = Depends(get_db),
):
    """Xóa bản ghi audio khỏi CSDL (và tùy chọn xóa file trên đĩa)."""
    try:
        return delete_audio_file(audio_id, db, delete_disk_file=delete_disk_file)
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.post("/api/v2/search-audio", response_model=CombinedSearchResponse)
def search_audio_v2(
    file: UploadFile = File(...),
    top_k: int = Form(3),
    db: Session = Depends(get_db),
):
    """Tìm kiếm âm thanh theo luồng tích hợp mới (TV1 giọng nói z-score + TV2 nội dung)."""
    suffix = Path(file.filename or "").suffix.lower() or ".wav"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            shutil.copyfileobj(file.file, tmp)
            tmp_path = Path(tmp.name)
        return search_audio_combined(tmp_path, file.filename or tmp_path.name, db, top_k=top_k)
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
