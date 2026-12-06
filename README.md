# Content-based Audio Search

Hệ thống tra cứu **570 đoạn sách nói tiếng Anh** được chọn từ 960 tệp LibriSpeech-Long v0.1. PostgreSQL lưu metadata và hỗ trợ tìm kiếm toàn văn. pgvector lưu embedding BGE cho nội dung và ECAPA-TDNN cho người nói. Whisper tạo bản chép lời cho tệp truy vấn.

## Cài đặt môi trường local

Yêu cầu **Python 3.11 hoặc 3.12**, **Docker Desktop** và **FFmpeg** trong `PATH`. Chạy trong PowerShell tại thư mục `BTL_CSDLDPT`:

```powershell
# 1. Cài FFmpeg nếu máy chưa có (mở lại PowerShell sau khi cài)
winget install Gyan.FFmpeg

# 2. Tạo và kích hoạt môi trường ảo Python
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Cài đặt thư viện cho Backend & xử lý AI/Audio
pip install --upgrade pip
pip install torch==2.7.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r backend/requirements.txt

# 4. Tạo file cấu hình .env
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

## Chuẩn bị bộ dữ liệu

Chạy trong PowerShell tại thư mục dự án (đã kích hoạt `.venv`).

```powershell
curl.exe --fail --location --retry 3 --continue-at - --output data_raw/librispeech-long-v0_1.tar.gz https://storage.googleapis.com/librispeech_long/v0_1.tar.gz
curl.exe --fail --location --retry 3 --continue-at - --output data_raw/librispeech-dev-clean.tar.gz https://openslr.trmal.net/resources/12/dev-clean.tar.gz
py scripts/prepare_librispeech_long.py data_raw/librispeech-long-v0_1.tar.gz data_raw/librispeech-dev-clean.tar.gz
```

Gói LibriSpeech-Long cung cấp FLAC và TXT. Script chuyển FLAC sang WAV PCM 16 bit, 16 kHz, mono, giữ TXT gốc và tạo `dataset/librispeech-long/manifest.json`. Gói LibriSpeech dev-clean cung cấp metadata về người nói, chương và sách. [LibriSpeech-Long](https://github.com/google-deepmind/librispeech-long) · [LibriSpeech gốc](https://www.openslr.org/12/)

Nếu đã có `manifest.json` và đủ WAV/TXT, bắt đầu ở bước nạp dữ liệu. Khi cần chạy lại bước chuyển đổi, có thể dùng thư mục `data_raw/librispeech-metadata` chứa ba bảng metadata gốc thay cho gói dev-clean.

## Nạp dữ liệu và khởi động

Docker chỉ dùng để chạy PostgreSQL + `pgvector` (`db`), còn Backend FastAPI và các script Python chạy trực tiếp trên máy local (trong `.venv` đã kích hoạt).

### 1. Bật Database và nạp dữ liệu (Terminal 1 tại `BTL_CSDLDPT`)

```powershell
docker compose up -d --wait db

# Bắt buộc khai báo để Python tìm thấy backend/app và trỏ đúng DB local
$env:PYTHONPATH = "$PWD;$PWD\backend"
$env:DATABASE_URL = "postgresql+psycopg://audio_user:audio_password@localhost:5432/audio_search"
$env:DATASET_ROOT = "$PWD\dataset"

python -m scripts.import_librispeech_long
python -m scripts.curate_librispeech_long
python scripts/extract_audio_features_fast.py
python -m scripts.extract_attributes
```

### 2. Khởi động Backend FastAPI (Terminal 1)

```powershell
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Kiểm thử vận hành (Terminal 2 tại `BTL_CSDLDPT`, khi `uvicorn` đang chạy)

```powershell
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = "postgresql+psycopg://audio_user:audio_password@localhost:5432/audio_search"
$env:DATASET_ROOT = "$PWD\dataset"
python scripts/system_test.py
```

Cấu hình Compose dùng volume riêng `postgres_librispeech_long`. Trang chủ ở `http://localhost:8000`, tài liệu API (Swagger) ở `http://localhost:8000/docs`.

Bước `curate_librispeech_long` tạo danh sách tệp dùng cho tra cứu từ 960 tệp đã nạp. Danh sách gồm lý do chọn hoặc loại và bằng chứng văn bản ở `dataset/librispeech-long/curation.json`. Dùng tùy chọn `--preview` để chạy bộ lọc và ghi báo cáo xem trước. Sau khi công bố bộ tra cứu, bước trích giọng bổ sung đặc trưng còn thiếu cho các tệp được chọn.

Lệnh `extract_attributes` tạo các bảng thuộc tính và nạp dữ liệu cho bộ tra cứu đã công bố, kể cả với volume PostgreSQL đã có từ trước. Lệnh hỗ trợ `--check` để kiểm tra dữ liệu đã lưu và `--workers` để chọn số tiến trình phân tích WAV. Khi máy có sẵn bản BGE đúng phiên bản, có thể đặt `EMBEDDING_MODEL_PATH` trỏ tới thư mục mô hình có tệp ONNX và tokenizer.

## Tra cứu

- `GET /api/search?q=life%20at%20sea&mode=hybrid` tìm đoạn chép lời liên quan. Khi bấm phát, hệ thống phát tệp WAV từ đầu vì bản chép lời gốc không có mốc thời gian.
- `POST /api/search-audio` nhận một tệp âm thanh qua trường `file` và trả tối đa 3 kết quả giống nội dung cùng 3 kết quả giống giọng nói. Gửi thêm `diagnostics=true` để xem số đoạn, số cửa sổ và sáu thành phần đầu của mỗi vector truy vấn.
- `GET /api/stats` trả số tệp, số người nói, thời lượng và số đoạn văn bản đã lập chỉ mục.

## Đánh giá và demo

Chạy bộ đánh giá qua API sau khi nạp dữ liệu, chọn tập tra cứu và trích xong hai bộ thuộc tính.

```powershell
python scripts/evaluate_audio_search.py
```

Dùng [kịch bản demo và các tệp WAV](demo/README.md) để thực hiện ca có nội dung trong kho và ca nội dung mới. [AUDIO_SEARCH.md](docs/AUDIO_SEARCH.md) ghi lại kết quả trung gian. [EVALUATION.md](docs/EVALUATION.md) báo cáo kết quả định lượng và nhận xét định tính trên bộ LibriSpeech-Long hiện hành. [TESTING.md](docs/TESTING.md) ghi các lệnh kiểm thử và nơi lưu JSON.

[DATASET.md](docs/DATASET.md) mô tả bộ dữ liệu và cách lọc tệp. [FEATURES.md](docs/FEATURES.md) trình bày hai bộ thuộc tính. [ARCHITECTURE.md](docs/ARCHITECTURE.md) trình bày các thành phần của hệ thống. [PHAN_CONG_BAO_CAO_VA_CODE.md](docs/PHAN_CONG_BAO_CAO_VA_CODE.md) ghi phân công báo cáo và mã nguồn kiến trúc mới của Nhóm 25. [THAY_DOI_CAU_TRUC.md](docs/THAY_DOI_CAU_TRUC.md) giải thích sự thay đổi sang cấu trúc mới và các tài liệu cần cập nhật.
