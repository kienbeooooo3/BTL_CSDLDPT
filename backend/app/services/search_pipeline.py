"""Combined audio search pipeline skeleton (Requirement 4).

Owner: Thành viên 3 (Hoàng Trung Kiên)
Integrates:
  - backend/app/voice/search.py (TV1)
  - backend/app/content/search.py (TV2)
"""

from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy.orm import Session

from ..content.search import search_similar_content
from ..schemas import CombinedSearchResponse
from ..voice.search import search_similar_voice


def search_audio_combined(
    audio_path: Path,
    input_filename: str,
    db: Session,
    *,
    top_k: int = 3,
) -> CombinedSearchResponse:
    """Run both content and voice search branches and merge into one response.

    TODO (Thành viên 3):
      1. Ghi nhận thời gian bắt đầu (time.perf_counter()).
      2. Gọi search_similar_content(audio_path, db, top_k=top_k) của TV2.
      3. Gọi search_similar_voice(audio_path, db, top_k=top_k) của TV1.
      4. Tính elapsed_ms và trả về CombinedSearchResponse gồm đủ 2 nhánh + kết quả trung gian.
    """
    _ = (search_similar_content, search_similar_voice, time)
    raise NotImplementedError("TODO (Thành viên 3): implement search_audio_combined")
