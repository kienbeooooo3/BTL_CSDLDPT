# Khôi phục môi trường và CSDL LibriSpeech

**Hoàng Trung Kiên · Nhóm 25 · Báo cáo 2**

Thực hiện trên Windows ngày 30/11/2026 sau khi pull commit `f37309b`.

## Công việc của Kiên

Bản repo mới chạy **FastAPI trực tiếp trên Windows** và **PostgreSQL + pgvector trong Docker**. Công việc của mình là đưa lại dữ liệu LibriSpeech đã xử lý vào môi trường mới, bổ sung schema cho nhánh giọng nói và đối chiếu các bản ghi để nhóm có thể tiếp tục tích hợp API. [Phân công Báo cáo 2](PHAN_CONG_BAO_CAO_VA_CODE.md) · [Kiến trúc mới](THAY_DOI_CAU_TRUC.md)

1. Cài Python 3.12.10 và tạo `.venv` với các thư viện của repo, gồm PyTorch và torchaudio bản CPU. FFmpeg đã có trên máy.
2. Cấu hình FastAPI kết nối tới `localhost:5433` và đọc WAV từ thư mục `dataset` của repo. Do cổng 5432 và 8000 đang được dự án khác sử dụng, môi trường này dùng cổng 5433 cho PostgreSQL và 8002 cho FastAPI. Compose lấy cổng PostgreSQL từ `POSTGRES_PORT`, mặc định vẫn là 5432.
3. Tìm lại CSDL LibriSpeech chạy trên PostgreSQL 18.3 của Windows tại `data_raw/librispeech-native-db`. Mình kiểm tra thấy volume Docker mới khởi tạo có 0 tệp và CSDL Windows còn đủ dữ liệu đã xử lý.
4. Áp dụng [`database/attributes.sql`](../database/attributes.sql) để tạo các bảng thuộc tính và bổ sung `audio_voice_attributes.zscore_vector` cùng bảng `voice_index_stats`. Hai vị trí này dành cho vector giọng nói đã chuẩn hóa và bộ tham số trung vị, trung bình và độ lệch chuẩn của tập lập chỉ mục.
5. Dùng `pg_dump` để xuất dữ liệu từ PostgreSQL Windows rồi nạp vào volume `btl-csdldpt_postgres_librispeech_long` của PostgreSQL 16.15. Bản xuất chỉ chứa dữ liệu và đã bỏ thiết lập `transaction_timeout` dành cho phiên bản mới hơn. Việc nạp và kiểm tra số bản ghi chạy trong cùng một giao dịch. [Tài liệu pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html) · [Tài liệu psql](https://www.postgresql.org/docs/16/app-psql.html)

## Kết quả đã kiểm tra

| Kiểm tra | Kết quả |
| --- | ---: |
| Tệp nguồn trong `audio_files`, khớp với manifest | 960 |
| Tệp tra cứu trong `collection_members`, khớp với danh sách chọn | 570 |
| Bản ghi trong `audio_features` | 960 |
| Bản ghi trong mỗi bảng thuộc tính giọng nói và nội dung | 570 |
| Đoạn bản chép lời trong `transcript_segments` | 3.868 |
| WAV hoặc TXT thiếu trên ổ đĩa so với manifest | 0 |
| Tệp tra cứu thiếu metadata, thuộc tính, embedding hoặc đoạn văn bản đối chiếu | 0 |
| Vector z-score đã nạp trong `audio_voice_attributes` | 0 |
| Bộ thống kê đã nạp trong `voice_index_stats` | 0 |

Mình đối chiếu số bản ghi từng bảng giữa Windows và Docker, đồng thời so mã băm của hai nhóm dữ liệu theo thứ tự khóa. Nhóm thứ nhất gồm `audio_id`, mã tệp `external_id` và SHA-256 của tệp. Nhóm thứ hai gồm `audio_id`, chủ đề và đoạn văn bản đối chiếu của bộ tra cứu. Hai CSDL khớp ở cả hai nhóm. Một bản ghi có thể dùng để giải thích là `audio_id = 3`, mã tệp `1272-135031-0000`, người đọc John Rose, chủ đề *Mystery and investigation*.

FastAPI trả `status: ok` ở `/health`. `/api/stats` trả 570 tệp, 142 người đọc và 2.643 đoạn bản chép lời trong tập tra cứu. Swagger mở được ở `/docs` và yêu cầu phát một phần WAV của `audio_id = 3` trả HTTP 206.

Dữ liệu đầy đủ của tập tra cứu đã sẵn sàng cho API đọc thuộc tính. Nhánh giọng nói v2 sẽ dùng hai thành phần schema mới sau khi tính thống kê chuẩn hóa và nạp vector.

## Chạy lại trên máy đã khôi phục

Mở Docker Desktop và chạy từ thư mục gốc của repo. File `.env` trên máy này chứa `POSTGRES_PORT=5433`, URL kết nối tới `localhost:5433` và đường dẫn tuyệt đối tới `dataset`. Khi áp dụng trên máy khác, dùng cổng và đường dẫn của máy đó. [Cài đặt môi trường của repo](../README.md)

```powershell
docker compose up -d --wait db

Push-Location backend
try {
    & ..\.venv\Scripts\python.exe -m uvicorn app.main:app --env-file ../.env --host 127.0.0.1 --port 8002
} finally {
    Pop-Location
}
```

Chạy FastAPI từ thư mục `backend` vì ứng dụng phục vụ giao diện từ `static` tương đối với thư mục hiện hành. Uvicorn đọc `.env` qua `--env-file`.

Trong PowerShell khác, chạy các lệnh sau để kiểm tra trạng thái API và đối chiếu số bản ghi. `/api/stats` đếm **570 tệp tra cứu**. Câu SQL đếm cả **960 bản ghi nguồn**.

```powershell
Invoke-RestMethod http://127.0.0.1:8002/health
Invoke-RestMethod http://127.0.0.1:8002/api/stats

docker compose exec -T db psql -X -U audio_user -d audio_search -c "SELECT (SELECT count(*) FROM audio_files) AS source_files, (SELECT count(*) FROM collection_members) AS searchable_files, (SELECT count(*) FROM audio_voice_attributes) AS voice_attributes, (SELECT count(*) FROM audio_content_attributes) AS content_attributes;"
```

Nếu đã mang dữ liệu tới một volume cũ và muốn áp dụng lại schema mới, chạy từ thư mục gốc của repo. Script có thể chạy lặp lại trên CSDL dự án. [Hướng dẫn chuyển đổi](MIGRATION_CU_SANG_MOI.md)

```powershell
Get-Content -LiteralPath database/attributes.sql -Raw -Encoding UTF8 |
    docker compose exec -T db psql -X -v ON_ERROR_STOP=1 --single-transaction -U audio_user -d audio_search -f -
```

## Giải thích ngắn khi trình bày

> Phần của mình là khôi phục CSDL và kết nối lại backend sau khi nhóm chuyển sang mô hình Docker chỉ chạy PostgreSQL. Mình tìm được dữ liệu đã xử lý trên PostgreSQL Windows rồi chuyển sang volume Docker, giữ nguyên mã tệp và liên kết giữa các bảng. Mình kiểm tra đủ 960 tệp nguồn và 570 tệp dùng để tìm kiếm, mỗi tệp trong bộ tra cứu có cả thuộc tính giọng nói lẫn nội dung. Mình cũng bổ sung schema để Đức Anh có chỗ lưu thống kê chuẩn hóa và vector z-score cho nhánh tìm kiếm mới.
