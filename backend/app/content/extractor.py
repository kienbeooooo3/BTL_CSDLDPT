"""Content ASR, NLP attribute extraction & embedding skeleton.

Owner: Thành viên 2 (Trần Duy Hiếu)
Reference:
  - Báo cáo 1 (Phần 3 & Mục 3.4)
  - scripts/content_attributes.py & app/embedding.py & app/infer.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def transcribe_audio(audio_path: Path) -> dict[str, Any]:
    """Run ASR on an audio file and return transcript plus model metadata.

    TODO (Thành viên 2):
      1. Chuẩn hóa âm thanh đầu vào về mono 16 kHz.
      2. Chạy cùng một mô hình ASR (ví dụ faster-whisper) như lúc lập chỉ mục.
      3. Tiền xử lý văn bản theo cùng quy tắc.
      4. Trả về dict gồm: {"transcript": str, "language": str, "asr_model": str}.
    """
    raise NotImplementedError("TODO (Thành viên 2): implement transcribe_audio")


def extract_content_attributes(
    transcript: str,
    corpus_idf: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Extract keywords, TF-IDF, topic, entities, and summary from transcript.

    TODO (Thành viên 2):
      1. Tính thống kê văn bản (word_count, sentence_count, char_count).
      2. Trích xuất từ khóa & vector thưa TF-IDF (dùng corpus_idf nếu có).
      3. Phân loại chủ đề chính / danh sách nhãn chủ đề & điểm số.
      4. Nhận diện thực thể (person, organization, location, time) và tạo tóm tắt ngắn.
      5. Trả về dict khớp các cột của bảng audio_content_attributes.
    """
    raise NotImplementedError("TODO (Thành viên 2): implement extract_content_attributes")


def build_content_embedding(transcript: str) -> list[float]:
    """Chunk long transcript if needed and encode semantic embedding vector.

    TODO (Thành viên 2):
      1. Chia đoạn văn bản nếu dài (dùng cùng cấu hình chunk như lúc lập chỉ mục).
      2. Tạo vector embedding bằng cùng mô hình (ví dụ BAAI/bge-small-en-v1.5).
      3. Trung bình cộng & chuẩn hóa L2 nếu có nhiều chunk, trả về list[float].
    """
    raise NotImplementedError("TODO (Thành viên 2): implement build_content_embedding")
