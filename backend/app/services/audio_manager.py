"""Audio file management and DB feature-extraction orchestration skeleton.

Owner: Thành viên 3 (Hoàng Trung Kiên)
Reference:
  - database/init.sql & database/attributes.sql
  - scripts/extract_attributes.py & scripts/import_librispeech_long.py
"""

from __future__ import annotations

from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from ..schemas import (
    AudioAttributesResponse,
    ExtractionStatusResponse,
    IngestAudioResponse,
)


def ingest_audio_file(
    file: UploadFile,
    db: Session,
    *,
    title: str | None = None,
    speaker_name: str | None = None,
    topic_id: int | None = None,
    transcript: str | None = None,
) -> IngestAudioResponse:
    """Save an uploaded audio file, run voice + content extractors, and store in DB.

    TODO (Thành viên 3):
      1. Lưu file upload vào DATASET_ROOT, tính sha256 và thông số kỹ thuật (duration, sample_rate...).
      2. Nếu chưa có transcript, gọi nhánh Nội dung (transcribe_audio) để sinh bản chép lời.
      3. Gọi nhánh Giọng nói (extract_voice_attributes) và nhánh Nội dung (extract_content_attributes, build_content_embedding).
      4. Ghi bản ghi vào audio_files, transcript_segments, audio_features,
         audio_voice_attributes và audio_content_attributes trong cùng transaction.
      5. Trả về IngestAudioResponse.
    """
    raise NotImplementedError("TODO (Thành viên 3): implement ingest_audio_file")


def get_audio_attributes(audio_id: int, db: Session) -> AudioAttributesResponse:
    """Fetch stored metadata, voice attributes, and content attributes for one audio_id.

    TODO (Thành viên 3):
      1. Truy vấn bảng audio_files JOIN speakers, topics, audio_voice_attributes, audio_content_attributes.
      2. Nếu không tồn tại audio_id -> raise HTTPException(404).
      3. Trả về AudioAttributesResponse.
    """
    raise NotImplementedError("TODO (Thành viên 3): implement get_audio_attributes")


def reextract_audio(audio_id: int, db: Session) -> AudioAttributesResponse:
    """Re-run voice and content attribute extraction for an existing audio_id.

    TODO (Thành viên 3):
      1. Tìm đường dẫn file thực tế từ audio_files.relative_path.
      2. Gọi lại extractor của TV1 và TV2 để cập nhật audio_voice_attributes & audio_content_attributes.
      3. Trả về AudioAttributesResponse sau khi cập nhật.
    """
    raise NotImplementedError("TODO (Thành viên 3): implement reextract_audio")


def extract_missing_attributes_task() -> None:
    """Background task to extract missing attributes for indexed audio files.

    TODO (Thành viên 3):
      1. Cập nhật trạng thái toàn cục (running, total, processed).
      2. Lọc các audio_id chưa có bản ghi ở audio_voice_attributes hoặc audio_content_attributes.
      3. Chạy vòng lặp gọi extractor của TV1 & TV2 và upsert vào DB.
      4. Cập nhật trạng thái completed / failed khi xong.
    """
    raise NotImplementedError("TODO (Thành viên 3): implement extract_missing_attributes_task")


def get_extraction_status() -> ExtractionStatusResponse:
    """Return current status of the background batch extraction job.

    TODO (Thành viên 3): đọc từ state theo dõi tiến độ của extract_missing_attributes_task.
    """
    raise NotImplementedError("TODO (Thành viên 3): implement get_extraction_status")


def delete_audio_file(audio_id: int, db: Session, *, delete_disk_file: bool = False) -> dict:
    """Delete an audio record from PostgreSQL (cascade to feature tables).

    TODO (Thành viên 3):
      1. Kiểm tra audio_id tồn tại và lấy relative_path.
      2. Xóa bản ghi trong audio_files (ON DELETE CASCADE sẽ dọn các bảng đặc trưng).
      3. Nếu delete_disk_file=True, xóa file trên ổ đĩa (chỉ trong DATASET_ROOT).
    """
    raise NotImplementedError("TODO (Thành viên 3): implement delete_audio_file")
