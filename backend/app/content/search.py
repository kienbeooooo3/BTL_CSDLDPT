"""Content similarity search skeleton.

Owner: Thành viên 2 (Trần Duy Hiếu)
Reference:
  - Báo cáo 1 (Mục 3.5)
  - docs/Ke_hoach_Bao_cao_2_Nhom_25.md (Mục 3: format {intermediate, scores, top3})
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from ..schemas import ContentSearchResult


def search_similar_content(
    audio_path: Path,
    db: Session,
    top_k: int = 3,
) -> ContentSearchResult:
    """Find top-k audio files with the most similar content to the query audio.

    TODO (Thành viên 2):
      1. Gọi transcribe_audio(audio_path) để sinh bản chép lời ASR.
      2. Gọi extract_content_attributes(transcript) để lấy từ khóa, chủ đề, thực thể, tóm tắt.
      3. Gọi build_content_embedding(transcript) để tạo vector embedding truy vấn.
      4. Tính độ tương đồng Cosine với vector content_embedding trong CSDL (pgvector hoặc NumPy).
      5. Sắp xếp giảm dần theo score và trả về ContentSearchResult gồm:
         - intermediate: transcript, keywords, main_topic, entities, summary, mẫu vector
         - scores: danh sách CandidateScore
         - top3: đúng top_k (mặc định 3) RankedMatch giảm dần
    """
    raise NotImplementedError("TODO (Thành viên 2): implement search_similar_content")
