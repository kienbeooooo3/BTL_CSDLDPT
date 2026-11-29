"""Voice similarity search skeleton.

Owner: Thành viên 1 (Lê Đức Anh)
Reference:
  - Báo cáo 1 (Mục 2.8)
  - docs/Ke_hoach_Bao_cao_2_Nhom_25.md (Mục 3: format {intermediate, scores, top3})
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from ..schemas import VoiceSearchResult


def search_similar_voice(
    audio_path: Path,
    db: Session,
    top_k: int = 3,
) -> VoiceSearchResult:
    """Find top-k audio files with the most similar voice to the query audio.

    TODO (Thành viên 1):
      1. Gọi extract_voice_attributes(audio_path) để lấy đặc trưng thô của query.
      2. Tải index_stats (median, mu, sigma) của tập dữ liệu và gọi build_voice_vector(...).
      3. Tải các vector giọng nói đã chuẩn hóa của tập index từ CSDL.
      4. Tính độ tương đồng Cosine giữa vector query và từng ứng viên trong CSDL.
      5. Sắp xếp giảm dần theo score và trả về VoiceSearchResult gồm:
         - intermediate: đặc trưng thô mẫu, vector sau z-score mẫu, thông tin thống kê
         - scores: danh sách CandidateScore
         - top3: đúng top_k (mặc định 3) RankedMatch giảm dần
    """
    raise NotImplementedError("TODO (Thành viên 1): implement search_similar_voice")
