# Hướng Dẫn Chuyển Đổi Cho Thành Viên Đang Dùng Cấu Trúc Cũ

Tài liệu này dành cho thành viên **đã cài Docker và nạp sẵn dữ liệu theo cấu trúc cũ** (có sẵn volume `postgres_librispeech_long`). Bạn **không cần xóa hay nạp lại dữ liệu từ đầu**.

---

## 1. Dọn container `api` cũ và chỉ bật `db`

Chạy trong PowerShell tại thư mục `BTL_CSDLDPT`:

```powershell
docker compose down --remove-orphans
docker compose up -d --wait db
```

> **Lưu ý:** Tuyệt đối **không** dùng `docker compose down -v` vì cờ `-v` sẽ xóa mất volume `postgres_librispeech_long` chứa dữ liệu đã nạp.

---

## 2. Cập nhật schema mới (giữ nguyên toàn bộ dữ liệu cũ)

Chạy lệnh sau để bổ sung cột `zscore_vector` vào bảng `audio_voice_attributes` và tạo bảng `voice_index_stats` từ [attributes.sql](../database/attributes.sql):

```powershell
Get-Content database/attributes.sql -Raw | docker compose exec -T db psql -U audio_user -d audio_search
```

- Lệnh dùng `ADD COLUMN IF NOT EXISTS` và `CREATE TABLE IF NOT EXISTS` nên **không làm mất dữ liệu cũ**.
- Toàn bộ 960/570 bản ghi trong `audio_files`, `transcript_segments`, `audio_features`, `audio_voice_attributes` và `audio_content_attributes` vẫn giữ nguyên.
- Sau này nhánh Giọng nói (TV1) có thể đọc trực tiếp từ `audio_voice_attributes.features` (JSONB) đã lưu trong DB để tính `voice_index_stats` và điền `zscore_vector`, không cần giải nén hay trích lại từ file WAV.

---

## 3. Chuyển Backend sang chạy ở local

Vì Docker không còn chạy service `api`, bạn cài môi trường Python trên máy theo mục **Cài đặt môi trường local** trong [README.md](../README.md#L5-L25):

1. Cài `ffmpeg` (nếu máy chưa có): `winget install Gyan.FFmpeg`
2. Tạo và kích hoạt `.venv` (Python 3.11 hoặc 3.12), cài `torch`, `torchaudio` và `backend/requirements.txt`.
3. Kiểm tra lại `.env` đảm bảo `DATABASE_URL` trỏ về `localhost:5432` (thay vì `db:5432` như bản Docker cũ) và `DATASET_ROOT=./dataset`.
4. Chạy Backend local:
   ```powershell
   cd backend
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
