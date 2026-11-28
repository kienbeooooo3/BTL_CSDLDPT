# Content-based Audio Search

Hệ thống tra cứu **570 đoạn sách nói tiếng Anh** được chọn từ 960 tệp LibriSpeech-Long v0.1. PostgreSQL lưu metadata và hỗ trợ tìm kiếm toàn văn. pgvector lưu embedding BGE cho nội dung và ECAPA-TDNN cho người nói. Whisper tạo bản chép lời cho tệp truy vấn.

## Chuẩn bị bộ dữ liệu

Chạy trong PowerShell tại thư mục dự án. Cần Python 3.11 trở lên, FFmpeg trong PATH và Docker Desktop.

```powershell
curl.exe --fail --location --retry 3 --continue-at - --output data_raw/librispeech-long-v0_1.tar.gz https://storage.googleapis.com/librispeech_long/v0_1.tar.gz
curl.exe --fail --location --retry 3 --continue-at - --output data_raw/librispeech-dev-clean.tar.gz https://openslr.trmal.net/resources/12/dev-clean.tar.gz
py scripts/prepare_librispeech_long.py data_raw/librispeech-long-v0_1.tar.gz data_raw/librispeech-dev-clean.tar.gz
```

Gói LibriSpeech-Long cung cấp FLAC và TXT. Script chuyển FLAC sang WAV PCM 16 bit, 16 kHz, mono, giữ TXT gốc và tạo `dataset/librispeech-long/manifest.json`. Gói LibriSpeech dev-clean cung cấp metadata về người nói, chương và sách. [LibriSpeech-Long](https://github.com/google-deepmind/librispeech-long) · [LibriSpeech gốc](https://www.openslr.org/12/)

Nếu đã có `manifest.json` và đủ WAV/TXT, bắt đầu ở bước nạp dữ liệu. Khi cần chạy lại bước chuyển đổi, có thể dùng thư mục `data_raw/librispeech-metadata` chứa ba bảng metadata gốc thay cho gói dev-clean.

## Nạp dữ liệu và khởi động

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d --wait
docker compose exec -T api python -m scripts.import_librispeech_long
docker compose exec -T api python -m scripts.curate_librispeech_long
docker compose exec -T api python /app/scripts/extract_audio_features_fast.py
docker compose exec -T api python -m scripts.extract_attributes
docker compose exec -T api python /app/scripts/system_test.py
```

Cấu hình Compose dùng volume riêng `postgres_librispeech_long`. Tệp MP3 và volume PostgreSQL từng dùng cho TED-LIUM được giữ lại. Trang chủ ở `http://localhost:8000`, tài liệu API ở `http://localhost:8000/docs`.

Bước `curate_librispeech_long` tạo danh sách tệp dùng cho tra cứu từ 960 tệp đã nạp. Danh sách gồm lý do chọn hoặc loại và bằng chứng văn bản ở `dataset/librispeech-long/curation.json`. Dùng tùy chọn `--preview` để chạy bộ lọc và ghi báo cáo xem trước. Sau khi công bố bộ tra cứu, bước trích giọng bổ sung đặc trưng còn thiếu cho các tệp được chọn.

Lệnh `extract_attributes` tạo các bảng thuộc tính và nạp dữ liệu cho bộ tra cứu đã công bố, kể cả với volume PostgreSQL đã có từ trước. Lệnh hỗ trợ `--check` để kiểm tra dữ liệu đã lưu và `--workers` để chọn số tiến trình phân tích WAV. Khi máy có sẵn bản BGE đúng phiên bản, có thể đặt `EMBEDDING_MODEL_PATH` trỏ tới thư mục mô hình có tệp ONNX và tokenizer.

## Tra cứu

- `GET /api/search?q=life%20at%20sea&mode=hybrid` tìm đoạn chép lời liên quan. Khi bấm phát, hệ thống phát tệp WAV từ đầu vì bản chép lời gốc không có mốc thời gian.
- `POST /api/search-audio` nhận một tệp âm thanh qua trường `file` và trả tối đa 3 kết quả giống nội dung cùng 3 kết quả giống giọng nói. Gửi thêm `diagnostics=true` để xem số đoạn, số cửa sổ và sáu thành phần đầu của mỗi vector truy vấn.
- `GET /api/stats` trả số tệp, số người nói, thời lượng và số đoạn văn bản đã lập chỉ mục.

## Đánh giá và demo

Chạy bộ đánh giá qua API sau khi nạp dữ liệu, chọn tập tra cứu và trích xong hai bộ thuộc tính.

```powershell
docker compose exec -T api python /app/scripts/evaluate_audio_search.py
```

Dùng [kịch bản demo và các tệp WAV](demo/README.md) để thực hiện ca có nội dung trong kho và ca nội dung mới. [AUDIO_SEARCH.md](AUDIO_SEARCH.md) ghi lại kết quả trung gian. [EVALUATION.md](EVALUATION.md) báo cáo kết quả định lượng và nhận xét định tính trên bộ LibriSpeech-Long hiện hành. [TESTING.md](TESTING.md) ghi các lệnh kiểm thử và nơi lưu JSON.

[DATASET.md](DATASET.md) mô tả bộ dữ liệu và cách lọc tệp. [FEATURES.md](FEATURES.md) trình bày hai bộ thuộc tính. [ARCHITECTURE.md](ARCHITECTURE.md) trình bày các thành phần của hệ thống.
