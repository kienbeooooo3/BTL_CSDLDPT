# Phân Công Thực Hiện Code — Nhóm 25 (Báo cáo 2)

Tài liệu này ánh xạ trực tiếp kế hoạch trong [Ke_hoach_Bao_cao_2_Nhom_25.md](Ke_hoach_Bao_cao_2_Nhom_25.md) vào các file code khung (`TODO`) trong `BTL_CSDLDPT/`.

> **Nguyên tắc:**
> - **Docker chỉ chạy Database** (`docker compose up -d db`).
> - **Backend chạy trực tiếp trên máy** (`uvicorn app.main:app --reload` từ thư mục `BTL_CSDLDPT/backend`).
> - Toàn bộ các route và script đã chạy ổn trước đó **vẫn được giữ nguyên**. Phần cần nhóm tự thực hiện nằm trong các file khung có đánh dấu `TODO`.

---

## 1. Bảng phân công theo thành viên

| Thành viên | Nhánh phụ trách | Các file trực tiếp code (`TODO`) | File tham khảo có sẵn |
| :--- | :--- | :--- | :--- |
| **Lê Đức Anh** (TV1) | **Nhánh Giọng nói** | - `backend/app/voice/extractor.py`<br>- `backend/app/voice/search.py` | - `scripts/voice_attributes.py`<br>- `scripts/extract_attributes.py` |
| **Trần Duy Hiếu** (TV2) | **Nhánh Nội dung** | - `backend/app/content/extractor.py`<br>- `backend/app/content/search.py` | - `scripts/content_attributes.py`<br>- `backend/app/embedding.py`<br>- `backend/app/infer.py` |
| **Hoàng Trung Kiên** (TV3) | **CSDL, Tích hợp & API** | - `backend/app/schemas.py` *(contract chung)*<br>- `backend/app/services/audio_manager.py`<br>- `backend/app/services/search_pipeline.py`<br>- `backend/app/routers/management.py` | - `database/init.sql`, `database/attributes.sql`<br>- `backend/app/main.py` |

---

## 2. Chi tiết đầu việc từng người

### Thành viên 1 — Lê Đức Anh (`backend/app/voice/`)
1. **[extractor.py](backend/app/voice/extractor.py)**
   - `extract_voice_attributes(audio_path)`: trích xuất 5 nhóm thuộc tính giọng nói (thanh quản, ống cộng hưởng, năng lượng, nhịp điệu, nhãn suy luận).
   - `fit_index_stats(feature_rows)`: tính trung vị bù thiếu, trung bình $\mu$, độ lệch chuẩn $\sigma$ trên tập index (loại 4 nhãn suy luận & metadata).
   - `build_voice_vector(raw_features, index_stats)`: bù `NaN` bằng trung vị, chuẩn hóa z-score, cắt ngưỡng $\pm 3\sigma$.
2. **[search.py](backend/app/voice/search.py)**
   - `search_similar_voice(audio_path, db, top_k=3)`: trích đặc trưng file query $\rightarrow$ chuẩn hóa $\rightarrow$ tính Cosine với tập index $\rightarrow$ trả về `VoiceSearchResult` (`intermediate`, `scores`, `top3`).

### Thành viên 2 — Trần Duy Hiếu (`backend/app/content/`)
1. **[extractor.py](backend/app/content/extractor.py)**
   - `transcribe_audio(audio_path)`: chạy ASR (Whisper) tạo bản chép lời + metadata mô hình.
   - `extract_content_attributes(transcript, corpus_idf)`: trích từ khóa, TF-IDF, chủ đề, thực thể, tóm tắt.
   - `build_content_embedding(transcript)`: chia đoạn và tạo vector embedding ngữ nghĩa.
2. **[search.py](backend/app/content/search.py)**
   - `search_similar_content(audio_path, db, top_k=3)`: ASR $\rightarrow$ trích thuộc tính $\rightarrow$ embedding $\rightarrow$ tính Cosine $\rightarrow$ trả về `ContentSearchResult` (`intermediate`, `scores`, `top3`).

### Thành viên 3 — Hoàng Trung Kiên (`backend/app/schemas.py`, `services/`, `routers/`)
1. **[schemas.py](backend/app/schemas.py)**: Giữ chuẩn JSON giao tiếp giữa 2 nhánh và API.
2. **[audio_manager.py](backend/app/services/audio_manager.py)**:
   - `ingest_audio_file(...)`: nhận file upload, gọi extractor của TV1 & TV2, ghi vào các bảng PostgreSQL.
   - `get_audio_attributes(...)`: đọc toàn bộ đặc trưng của 1 `audio_id` từ DB.
   - `reextract_audio(...)`: trích xuất lại cho 1 `audio_id`.
   - `extract_missing_attributes_task()` & `get_extraction_status()`: chạy nền bổ sung đặc trưng còn thiếu.
   - `delete_audio_file(...)`: xóa bản ghi khỏi DB (và file đĩa nếu chọn).
3. **[search_pipeline.py](backend/app/services/search_pipeline.py)**:
   - `search_audio_combined(...)`: gọi `search_similar_voice` (TV1) + `search_similar_content` (TV2) và gộp thành `CombinedSearchResponse`.
4. **[management.py](backend/app/routers/management.py)**: Hoàn thiện kết nối các endpoint (`/api/audio`, `/api/audio/{audio_id}/attributes`, `/api/audio/{audio_id}/extract`, `/api/attributes/extract-missing`, `/api/attributes/status`, `/api/v2/search-audio`).

---

## 3. Cách chạy môi trường phát triển (Local + Docker DB)

1. **Bật PostgreSQL + pgvector bằng Docker:**
   ```powershell
   cd BTL_CSDLDPT
   docker compose up -d db
   ```
2. **Chạy Backend FastAPI trên máy (trong `venv` đã cài `backend/requirements.txt`):**
   ```powershell
   cd BTL_CSDLDPT/backend
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
3. **Kiểm tra:**
   - Giao diện web & API cũ: `http://localhost:8000`
   - Swagger UI (có cả các endpoint `TODO` mới): `http://localhost:8000/docs` *(các endpoint chưa cài đặt sẽ trả về mã `501 Not Implemented` kèm ghi chú `TODO` của thành viên phụ trách)*.
