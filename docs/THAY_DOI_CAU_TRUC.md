# Thông Tin Thay Đổi Cấu Trúc Hệ Thống (Cũ → Mới)

Tài liệu này giúp các thành viên nắm rõ **sự khác biệt giữa cấu trúc cũ và cấu trúc mới**, tránh nhầm lẫn khi đọc code hoặc tham khảo các file tài liệu cũ trong thư mục `docs/`. Nếu máy bạn **đã chạy cấu trúc cũ và có sẵn dữ liệu trong Docker**, xem thêm hướng dẫn chuyển đổi nhanh tại [MIGRATION_CU_SANG_MOI.md](MIGRATION_CU_SANG_MOI.md).

---

## 1. Vì sao thay đổi cấu trúc?

1. **Tách Docker chỉ chạy Database:** Trước đây Docker chạy cả `db` và `api`. Khi phát triển, mỗi lần sửa code backend lại phải build lại image và khó debug. Nay Docker chỉ chạy `db` (`pgvector/pgvector:pg16`), còn Backend chạy trực tiếp trên máy local (`uvicorn app.main:app --reload`).
2. **Đưa trích xuất đặc trưng vào `backend/` và chia theo nhóm:** Trước đây phần trích xuất 2 bộ thuộc tính chỉ nằm ở `scripts/` (chạy CLI), còn `/api/search-audio` lại dùng ECAPA-TDNN (192 chiều) chứ chưa dùng bộ thuộc tính giọng nói z-score như Báo cáo 1. Cấu trúc mới mở sẵn khung `TODO` trong `backend/app/` chia đều cho 3 thành viên theo [Ke_hoach_Bao_cao_2_Nhom_25.md](Ke_hoach_Bao_cao_2_Nhom_25.md).
3. **Giữ an toàn cho phần đang chạy:** Toàn bộ code và API cũ (`/api/search`, `/api/search-audio`, `scripts/`) vẫn được giữ nguyên để đối chiếu và làm nền tham khảo trong lúc nhóm tự cài đặt phần mới.

---

## 2. So sánh Cấu trúc cũ và Cấu trúc mới

| Thành phần | Cấu trúc cũ (đang giữ để tham chiếu) | Cấu trúc mới (hướng tới hoàn thiện) |
| :--- | :--- | :--- |
| **Docker** | Chạy cả `db` và `api` | **Chỉ chạy `db`** (PostgreSQL + `pgvector` ở cổng `5432`) |
| **Backend (`FastAPI`)** | Chạy trong container `api` | Chạy trực tiếp ở local (`uvicorn app.main:app --reload`) |
| **Trích xuất đặc trưng** | Chỉ chạy batch qua `scripts/` | Đưa vào `backend/app/voice/`, `backend/app/content/` và thao tác qua API |
| **Tìm kiếm giọng nói** | `/api/search-audio` dùng ECAPA-TDNN (192d) | `/api/v2/search-audio` dùng bộ thuộc tính giọng nói + chuẩn hóa z-score ($\pm 3\sigma$) theo Báo cáo 1 |
| **Quản lý file qua API** | Chưa có | Khung API mới: upload (`POST /api/audio`), xem đặc trưng (`GET /api/audio/{id}/attributes`), trích xuất lại, xóa |
| **Tài liệu `.md`** | Nằm rải ở thư mục gốc | Gom gọn vào `docs/` (trừ `README.md` ở gốc và `demo/README.md`) |

---

## 3. Mô tả Cấu trúc mới

```text
BTL_CSDLDPT/
├── docker-compose.yml              # Chỉ chạy service `db` (PostgreSQL + pgvector)
├── .env.example                    # DATABASE_URL mặc định trỏ localhost:5432
├── README.md                       # Tổng quan dự án
├── database/                       # Schema SQL (init.sql, collection.sql, attributes.sql)
├── docs/                           # Toàn bộ tài liệu dự án & phân công
│   ├── THAY_DOI_CAU_TRUC.md        # File này
│   ├── PHAN_CONG_BAO_CAO_VA_CODE.md # Phân công báo cáo & code cho 3 thành viên
│   └── ...                         # Các tài liệu kỹ thuật & đánh giá
├── backend/
│   ├── requirements.txt
│   ├── static/                     # Frontend (HTML/CSS/JS)
│   └── app/
│       ├── config.py, db.py        # Cấu hình local & kết nối DB
│       ├── embedding.py, infer.py  # Luồng tìm kiếm cũ (vẫn hoạt động)
│       ├── main.py                 # App FastAPI chính (route cũ + gắn management_router)
│       ├── schemas.py              # [MỚI] Contract dữ liệu chung ({intermediate, scores, top3})
│       ├── voice/                  # [MỚI - TODO TV1] Trích xuất & tìm kiếm giọng nói
│       ├── content/                # [MỚI - TODO TV2] ASR, NLP & tìm kiếm nội dung
│       ├── services/               # [MỚI - TODO TV3] Quản lý file, trích xuất DB & ghép 2 nhánh
│       └── routers/
│           └── management.py       # [MỚI - TODO TV3] Các endpoint quản lý & /api/v2/search-audio
└── scripts/                        # Các script CLI batch, test và đánh giá
```

### Luồng hoạt động mục tiêu của cấu trúc mới
- **Quản lý & Trích xuất (Yêu cầu 3):** Upload hoặc chọn file qua API (`POST /api/audio`, `POST /api/audio/{id}/extract`, `POST /api/attributes/extract-missing`) $\rightarrow$ `services/audio_manager.py` gọi `voice/extractor.py` (TV1) và `content/extractor.py` (TV2) $\rightarrow$ lưu vào PostgreSQL $\rightarrow$ xem lại bằng `GET /api/audio/{id}/attributes`.
- **Tìm kiếm kết hợp (Yêu cầu 4):** Gọi `POST /api/v2/search-audio` $\rightarrow$ `services/search_pipeline.py` chạy song song `voice/search.py` (TV1) và `content/search.py` (TV2) $\rightarrow$ trả về kết quả trung gian (`intermediate`), điểm ứng viên (`scores`) và Top 3 giảm dần (`top3`) cho cả 2 nhánh.

*(Lưu ý: Các endpoint mới trong `routers/management.py` hiện đang trả về `501 Not Implemented` kèm ghi chú `TODO` cho đến khi từng thành viên hoàn thiện code).*

---

## 4. Danh sách tài liệu cũ & nội dung cần chỉnh sửa

Khi nhóm hoàn thiện xong cấu trúc mới và hướng tới loại bỏ cấu trúc cũ, cần rà soát lại các file sau:

| Tài liệu | Tình trạng hiện tại | Việc cần chỉnh sửa cho cấu trúc mới |
| :--- | :--- | :--- |
| [PHAN_CONG_BAO_CAO_VA_CODE.md](PHAN_CONG_BAO_CAO_VA_CODE.md) | Đúng với cấu trúc mới | Giữ nguyên để theo dõi phần đảm nhận báo cáo & code của 3 thành viên. |
| [DATASET.md](DATASET.md) | Đúng (mô tả dữ liệu) | Giữ nguyên, chỉ sửa nếu sau này thay đổi số lượng hoặc cách lọc tệp. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | **Cần sửa** (đang vẽ sơ đồ cũ) | Vẽ lại sơ đồ khối mới: Docker chỉ có `db`, Backend local gồm `voice/`, `content/`, `services/`, `routers/management.py`, cập nhật luồng `/api/audio` và `/api/v2/search-audio`. |
| [FEATURES.md](FEATURES.md) | **Đã chỉnh sửa** | Đã cập nhật phần *Bộ thuộc tính giọng nói* theo quy trình chuẩn hóa z-score từ 102 thuộc tính (Báo cáo 1) và giữ phần đối chiếu với ECAPA-TDNN (192d). |
| [TESTING.md](TESTING.md) | **Cần sửa lệnh chạy** | Đổi các lệnh `docker compose exec -T api python ...` sang chạy `python ...` trực tiếp trên máy local; bổ sung hướng dẫn test các endpoint mới (`/api/audio`, `/api/v2/search-audio`). |
| [AUDIO_SEARCH.md](AUDIO_SEARCH.md) | **Chạy lại số liệu** | Số liệu hiện tại là của cấu trúc cũ (ECAPA-TDNN). Sau khi TV1, TV2, TV3 code xong `/api/v2/search-audio`, chạy lại 2 kịch bản (nội dung đã có / chưa có) và thay bảng kết quả trung gian mới. |
| [EVALUATION.md](EVALUATION.md) | **Chạy lại số liệu** | Chạy lại bộ đánh giá trên cấu trúc mới để cập nhật `Precision@3`, thời gian xử lý và nhận xét định tính mới cho Báo cáo 2. |
| [README.md](../README.md) | **Đã chỉnh sửa** | Đã bỏ `docker compose up --build` và `docker compose exec -T api ...`; thay bằng hướng dẫn bật `docker compose up -d --wait db` và chạy `python` + `uvicorn` ở local. |

---

## 5. Các thành phần đang gọi API cũ cần chuyển đổi sau khi hoàn thiện `TODO`

Để không làm hỏng giao diện và công cụ kiểm thử hiện tại trong lúc nhóm đang code phần `TODO`, các thành phần sau **tạm thời vẫn gọi API cũ (`/api/search-audio`)**. Sau khi TV1, TV2, TV3 hoàn thiện `/api/v2/search-audio`, cần cập nhật lại các chỗ này:

| Thành phần | Đang dùng API cũ | Khác biệt ở cấu trúc mới (`/api/v2/search-audio`) | Hành động đề xuất |
| :--- | :--- | :--- | :--- |
| [backend/static/app.js](../backend/static/app.js#L279) | Gọi `POST /api/search-audio`, đọc `content_matches`, `voice_matches`, `diagnostics` | API v2 trả về `CombinedSearchResponse`: `content.top3`, `voice.top3`, `content.intermediate`, `voice.intermediate` | Sau khi test `/api/v2/search-audio` ổn trên `/docs`, cập nhật `app.js` (hoặc thêm nút chuyển V1/V2) để Demo trực tiếp trên web. |
| [scripts/evaluate_audio_search.py](../scripts/evaluate_audio_search.py#L36) & [scripts/debug_misses.py](../scripts/debug_misses.py#L51) | Gửi 17 ca thử tới `POST /api/search-audio` | Format JSON trả về của v2 khác (`content.top3`, `voice.top3`) | Viết script đánh giá mới hoặc thêm tùy chọn gọi `/api/v2/search-audio` để lấy số liệu `Precision@3` mới cho mục 4c Báo cáo 2. |
| [scripts/generate_report.py](../scripts/generate_report.py) | Ghi cứng tên API cũ và bảng file cũ trước khi gom vào `docs/` | Cấu trúc thư mục và endpoint v2 đã thay đổi | Không dùng bản sinh tự động cũ cho Báo cáo 2 nếu chưa cập nhật nội dung. |

> **Lưu ý:** Các API `/api/stats`, `/api/topics`, `/api/search` (tìm bằng văn bản), `/api/audio/{id}` (phát audio) và `/api/demo-audio/{filename}` **không thay đổi** — vẫn dùng chung bình thường giữa giao diện web, `system_test.py` và cấu trúc mới.
