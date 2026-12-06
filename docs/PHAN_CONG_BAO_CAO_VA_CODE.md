# Phân Công Đảm Nhận Báo Cáo 2 & Mã Nguồn (Kiến Trúc Mới) — Nhóm 25

Tài liệu này tổng hợp phần đảm nhận của từng thành viên cả về **nội dung trong `Report/Báo cáo 2 - Nhóm 25.docx`** và **các file mã nguồn thuộc kiến trúc mới** (không bao gồm phần kiến trúc cũ) để mỗi thành viên chuẩn bị, đối chiếu số liệu và nắm chắc phần mình phụ trách.

> **Lưu ý về phần đầu file báo cáo (`Báo cáo 2 - Nhóm 25.docx`):**
> Phần đầu báo cáo hiện tại **chưa có bảng/mục phân công nhiệm vụ thành viên** (trang bìa chỉ liệt kê tên 3 sinh viên, sau đó vào thẳng `MỤC LỤC` và `PHẦN 1`). Có thể dùng bảng tóm tắt ở Mục 1 dưới đây để bổ sung vào phần đầu báo cáo nếu cần.

---

## 1. Bảng tổng hợp phân công

| Thành viên | Mã SV | Nhánh phụ trách | Nội dung chính trong Báo cáo 2 | Nhóm file code (Kiến trúc mới) |
| :--- | :--- | :--- | :--- | :--- |
| **Lê Đức Anh** (TV1) | B23DCCN025 | **Nhánh Giọng nói (Voice)** | `1.3.4–1.3.5`, `1.4`, `2.1`, `3.1.1`, phần voice ở `3.2.2`, `4.1–4.3` | `backend/app/voice/*`, `scripts/voice_attributes.py` |
| **Trần Duy Hiếu** (TV2) | B23DCCN311 | **Nhánh Nội dung (ASR + NLP + Embedding)** | `1.3.6`, `2.2`, `3.1.2`, phần content ở `3.2.2`, `4.1–4.3` | `backend/app/content/*`, `backend/app/embedding.py`, `scripts/content_attributes.py` |
| **Hoàng Trung Kiên** (TV3) | B23DCCN459 | **CSDL, Tích hợp Pipeline, API v2 & Frontend** | `1.1–1.3.3`, `2.3`, `3.2.1`, `3.3`, kiến trúc `4.1`, tổng hợp `4.3.1–4.3.2`, `KẾT LUẬN` | `database/*`, `backend/app/schemas.py`, `backend/app/services/*`, `backend/app/routers/management.py`, `backend/static/*` |

---

## 2. Chi tiết phần đảm nhận từng thành viên

### Thành viên 1 — Lê Đức Anh (`B23DCCN025`) · Nhánh Giọng nói

#### A. Nội dung trong Báo cáo 2
- **Phần 1:**
  - `1.3.4. Phân bố độ dài` (Bảng 1.5) & `1.3.5. Người nói` (Bảng 1.6: 146 người nói, 73 nam / 73 nữ).
  - `1.4. Các đặc điểm chung của dữ liệu tiếng nói` (khoảng lặng 36,6%, khác biệt micro/kênh thu, phân biệt cùng phiên thu / khác phiên thu).
- **Phần 2:**
  - `2.1. Bộ thuộc tính giọng nói` (`2.1.1 – 2.1.8`, Bảng 2.1 – Bảng 2.8): 5 nhóm thuộc tính (Thanh quản 17, Ống cộng hưởng 64, Năng lượng 3, Nhịp điệu 14, Nhãn suy luận 4), nguyên tắc loại trường gây rò rỉ, xử lý giá trị thiếu bằng trung vị tập index và chuẩn hóa z-score trong ngưỡng $\pm 3\sigma$ tạo vector 95 chiều.
- **Phần 3:**
  - `3.1.1. Nhánh giọng nói` (Bảng 3.1: cấu hình trích rút giọng nói).
  - Phần kết quả trích rút giọng nói trong `3.2.2` (Bảng 3.3 phần giọng nói, Bảng 3.4 mẫu tham số $\mu, \sigma$ chuẩn hóa trên 570 tệp).
- **Phần 4:**
  - Luồng xử lý nhánh giọng nói trong `4.1`.
  - Kết quả trung gian phần giọng nói (`F0`, `F1`, tỷ lệ lặng, vector z-score, Top 3 giọng nói) trong `4.2` (`4.2.1` Camille, `4.2.2` Omnilingual, `4.2.3` Kubernetes — Bảng 4.1–4.6).
  - Đánh giá và phân tích ca giọng nói trong `4.3` (Bảng 4.7, Bảng 4.9, mục `4.3.3` về dao động cao độ/ngữ điệu và tỷ trọng 64/95 chiều ống cộng hưởng).

#### B. File code kiến trúc mới cần nắm
- [`backend/app/voice/extractor.py`](../backend/app/voice/extractor.py):
  - Giải mã âm thanh về 16 kHz mono PCM (`_read_pcm`, `_decode_mono_16k_ffmpeg`, fallback `_decode_mono_16k_torchaudio`).
  - `extract_voice_attributes(audio_path)`: trích xuất các đặc trưng thanh quản, ống cộng hưởng, năng lượng, nhịp điệu và nhãn suy luận.
  - `fit_index_stats(feature_rows)`: tính trung vị bù thiếu, $\mu$, $\sigma$ trên tập index.
  - `build_voice_vector(raw_features, index_stats)`: bù `NaN` bằng trung vị, chuẩn hóa z-score và cắt ngưỡng $[-3, 3]$.
- [`backend/app/voice/search.py`](../backend/app/voice/search.py):
  - `search_similar_voice(audio_path, db, top_k=3)`: đọc `voice_index_stats` từ DB, trích xuất & chuẩn hóa vector query, tính độ tương đồng Cosine với các ứng viên trong `collection_members`, trả về `VoiceSearchResult` (`intermediate`, `scores`, `top3`).
- [`scripts/voice_attributes.py`](../scripts/voice_attributes.py):
  - Các hàm xử lý tín hiệu âm học nền tảng được tái sử dụng cho nhánh giọng nói.

---

### Thành viên 2 — Trần Duy Hiếu (`B23DCCN311`) · Nhánh Nội dung

#### A. Nội dung trong Báo cáo 2
- **Phần 1:**
  - `1.3.6. Nội dung và bản ghi lời` (Bảng 1.7: 960 tệp TXT, 507.511 từ, 210 sách, 365 chương, vai trò bản ghi lời để đối chiếu nhánh nội dung).
- **Phần 2:**
  - `2.2. Bộ thuộc tính nội dung` (`2.2.1 – 2.2.4`, Bảng 2.9 – Bảng 2.14): 6 nhóm thuộc tính (thông tin văn bản, từ khóa/TF-IDF, chủ đề, embedding ngữ nghĩa BGE 384 chiều, thực thể, tóm tắt & phân loại nội dung) và quy trình trích rút nội dung.
- **Phần 3:**
  - `3.1.2. Nhánh nội dung` (Bảng 3.2: cấu hình Whisper ASR `base`, `faster-whisper`, `BAAI/bge-small-en-v1.5`, chunking, TF-IDF).
  - Phần kết quả trích rút nội dung trong `3.2.2` (Bảng 3.3 phần nội dung).
- **Phần 4:**
  - Luồng xử lý nhánh nội dung trong `4.1`.
  - Kết quả trung gian phần nội dung (bản chép lời Whisper, embedding BGE 384 chiều, chủ đề dự đoán, từ khóa, thực thể, tóm tắt, Top 3 nội dung) trong `4.2` (Bảng 4.1–4.6).
  - Đánh giá nhánh nội dung & đối chiếu lỗi ASR trong `4.3` (Bảng 4.7, Bảng 4.8 hạng đúng nhãn 12 ca, chỉ số `WER 8,23%` / `CER 3,69%`, Bảng 4.10 đối chiếu Whisper với TXT gốc, phân tích các ca trượt Top 3 ở `4.3.3`).

#### B. File code kiến trúc mới cần nắm
- [`backend/app/content/extractor.py`](../backend/app/content/extractor.py):
  - `transcribe_audio(audio_path)`: giải mã âm thanh 16 kHz mono (`load_mono_16k` qua `ffmpeg` / fallback `torchaudio`) và chạy Whisper (`faster-whisper`) tạo bản chép lời + metadata mô hình ASR.
  - `embed_transcript(transcript)` & `pool_embedding(chunk_vectors)`: chia đoạn và tạo vector embedding BGE 384 chiều chuẩn hóa L2.
  - `extract_content_attributes(transcript, corpus_idf)`: trích từ khóa, TF-IDF, chủ đề, thực thể, câu tóm tắt.
- [`backend/app/content/search.py`](../backend/app/content/search.py):
  - `search_similar_content(audio_path, db, top_k=3)`: ASR → lấy `audio_content_idf` từ DB → trích thuộc tính & embedding → tính Cosine trên toàn bộ ứng viên trong tập tra cứu → trả về `ContentSearchResult` (`intermediate`, `scores`, `top3`).
- [`backend/app/embedding.py`](../backend/app/embedding.py):
  - Load mô hình `BAAI/bge-small-en-v1.5` (`get_model`) và chia đoạn văn bản (`transcript_chunks`).
- [`scripts/content_attributes.py`](../scripts/content_attributes.py):
  - Các hàm tính `term_frequency`, `corpus_idf`, `tfidf_vector`, `extract_content` (từ khóa, thực thể, tóm tắt).

---

### Thành viên 3 — Hoàng Trung Kiên (`B23DCCN459`) · CSDL, Tích hợp Pipeline, API v2 & Giao diện

#### A. Nội dung trong Báo cáo 2
- **Phần 1 & Phần 2:**
  - `1.1. Yêu cầu lựa chọn dữ liệu`, `1.2. Bộ dữ liệu sử dụng`, `1.3.1 – 1.3.3` (nguồn gốc LibriSpeech-Long, thành phần dữ liệu, thông số kỹ thuật WAV 16 kHz mono — Bảng 1.1 – Bảng 1.4).
  - `2.3. Kết luận` (tổng hợp vai trò hai bộ thuộc tính giọng nói và nội dung).
- **Phần 3:**
  - `3.2.1. Quy trình xử lý hàng loạt` (lập danh mục `external_id`, đối chiếu cặp WAV/TXT bằng SHA-256, cấp `audio_id`, sàng lọc 570 tệp vào tập tra cứu).
  - `3.3. Thiết kế và cài đặt cơ sở dữ liệu` (Hình 3.1 ERD, Bảng 3.5 khóa/đặc trưng/chỉ mục chính, Bảng 3.6 bản ghi mẫu trong PostgreSQL + `pgvector`).
- **Phần 4 & Kết luận:**
  - `4.1. Sơ đồ khối và quy trình thực hiện (4a)` (Hình 4.1: quy trình lập chỉ mục & truy vấn song song 2 nhánh qua API `/api/v2/search-audio`, giao diện web).
  - Tổng hợp thiết lập kiểm thử & hiệu năng tổng thể (`4.3.1`, `4.3.2` — bộ 17 ca thử, độ trễ xử lý) và `KẾT LUẬN`.

#### B. File code kiến trúc mới cần nắm
- **Hạ tầng & Cơ sở dữ liệu:**
  - [`docker-compose.yml`](../docker-compose.yml): Service PostgreSQL + `pgvector` chạy độc lập.
  - [`database/init.sql`](../database/init.sql), [`database/collection.sql`](../database/collection.sql), [`database/attributes.sql`](../database/attributes.sql): Định nghĩa bảng `audio_files`, `speakers`, `topics`, `audio_chunks`, `collection_members`, `audio_voice_attributes`, `audio_content_attributes`, `audio_content_idf`, `voice_index_stats` và các chỉ mục `pgvector` / `GIN`.
  - [`backend/app/config.py`](../backend/app/config.py) & [`backend/app/db.py`](../backend/app/db.py): Cấu hình đường dẫn, định dạng cho phép (`ALLOWED_AUDIO_EXT`), giới hạn upload và kết nối SQLAlchemy.
- **Contract & Pipeline tích hợp:**
  - [`backend/app/schemas.py`](../backend/app/schemas.py): Contract JSON chung (`VoiceSearchResult`, `ContentSearchResult`, `CombinedSearchResponse`, `{intermediate, scores, top3}`).
  - [`backend/app/services/search_pipeline.py`](../backend/app/services/search_pipeline.py): `search_audio_combined` chạy song song `search_similar_content` (TV2) và `search_similar_voice` (TV1) bằng `ThreadPoolExecutor`, kiểm tra tính nhất quán bảng xếp hạng `_checked_ranking`.
  - [`backend/app/services/audio_upload.py`](../backend/app/services/audio_upload.py): `staged_audio_upload` (kiểm tra đuôi file, giới hạn 50 MB) và `read_audio_metadata` (dùng `ffprobe`).
  - [`backend/app/services/audio_index.py`](../backend/app/services/audio_index.py) & [`backend/app/services/audio_manager.py`](../backend/app/services/audio_manager.py): Quản lý nạp file mới, trích xuất & lưu đồng bộ đặc trưng 2 nhánh vào PostgreSQL, trích xuất bổ sung nền và xóa bản ghi.
- **API v2 & Giao diện Web:**
  - [`backend/app/routers/management.py`](../backend/app/routers/management.py): Endpoint `POST /api/v2/search-audio` (kiểm tra thời lượng $\ge 10$ giây, gọi `search_audio_combined`) và nhóm endpoint quản lý `/api/audio...`, `/api/attributes...`.
  - [`backend/app/main.py`](../backend/app/main.py): Khởi tạo FastAPI app, gắn `management_router`, phục vụ static frontend và stream audio (`/api/audio/{audio_id}`, `/api/demo-audio/{filename}`).
  - [`backend/static/index.html`](../backend/static/index.html), [`backend/static/app.js`](../backend/static/app.js), [`backend/static/styles.css`](../backend/static/styles.css): Giao diện web gọi `POST /api/v2/search-audio` và hiển thị kết quả Top 3 + chẩn đoán trung gian (`renderAudioDiagnostics`).
