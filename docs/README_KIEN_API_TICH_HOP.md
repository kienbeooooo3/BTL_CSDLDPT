# Quản lý tệp âm thanh và tích hợp tìm kiếm v2

**Hoàng Trung Kiên · Nhóm 25 · Công việc số 3**

Kiểm tra ngày 30/11/2026 trên FastAPI chạy ở cổng 8002 và PostgreSQL trong Docker.

## Phần Kiên đã thực hiện

| Endpoint | Xử lý |
| --- | --- |
| `GET /api/audio/{audio_id}/attributes` | Đọc metadata và hai bộ thuộc tính theo cùng khóa `audio_id`. Giá trị `null` biểu thị bộ thuộc tính chưa có trong CSDL. Mã tệp không tồn tại trả HTTP 404. |
| `POST /api/audio` | Kiểm tra tệp, dùng FFprobe đọc thông số, tính SHA-256 và gọi hai bộ trích. Ghi metadata, đoạn bản chép lời, embedding và các thuộc tính trong một giao dịch. Chấp nhận bản chép lời gửi kèm, hoặc gọi ASR khi thiếu. Tải lại cùng nội dung trả về cùng mã bản ghi. |
| `POST /api/audio/{audio_id}/extract` | Tính lại SHA-256 để phát hiện tệp đã đổi, dùng TXT gốc hoặc bản chép lời đang lưu nếu có, rồi cập nhật đặc trưng và embedding. |
| `POST /api/attributes/extract-missing` | Trả HTTP 202 và chạy nền cho các tệp trong tập tra cứu còn thiếu bản ghi thuộc tính. Lệnh gọi lặp trong cùng tiến trình trả trạng thái của tác vụ đang chạy. |
| `GET /api/attributes/status` | Trả trạng thái và tiến độ qua `state`, `processed`, `total` và `detail`. Trạng thái được lưu trong tiến trình FastAPI và đặt lại khi khởi động lại. |
| `DELETE /api/audio/{audio_id}` | Xóa bản ghi và các hàng liên kết qua khóa ngoại. Tệp âm thanh trên ổ đĩa chỉ được xóa khi gửi `delete_disk_file=true`. |
| `POST /api/v2/search-audio` | Gọi hai nhánh song song, mỗi nhánh dùng một session PostgreSQL riêng. Ghép dữ liệu trung gian, điểm theo ứng viên và Top 3 của từng nhánh. `top_k` nhận giá trị từ 1 đến 3. |

[Router](../backend/app/routers/management.py) · [Quản lý bản ghi](../backend/app/services/audio_manager.py) · [Ghi thuộc tính và embedding](../backend/app/services/audio_index.py) · [Tích hợp hai nhánh](../backend/app/services/search_pipeline.py)

Tệp do API nhận được lưu dưới `dataset/audio/` và đánh dấu `source_split = 'upload'`. Tập tra cứu vẫn lấy ứng viên từ `collection_members`. Các script nạp, chọn và kiểm tra kho nguồn nhận biết bản ghi upload để tiếp tục làm việc với tập LibriSpeech. Khi trích lại, vector z-score được tạo nếu CSDL có một bộ thống kê phù hợp với phiên bản bộ trích và tập tra cứu hiện hành. [Phạm vi dữ liệu](README_KIEN_BAN_GIAO_DU_LIEU.md) · [File SQL](../database/attributes.sql)

## Kết quả kiểm tra

| Môi trường | Kết quả |
| --- | --- |
| CSDL thật | `audio_id=3` trả 103 khóa đặc trưng âm học và embedding nội dung 384 chiều. `audio_id=1` trả metadata với hai bộ thuộc tính là `null`. ID chưa có trả 404. |
| CSDL thật | `/health` trả `ok`. Kiểm tra lại API tìm văn bản, lọc chủ đề và phát WAV đạt **31/31** kiểm tra trong bộ kiểm thử vận hành. CSDL còn đủ **960 bản ghi nguồn và 570 tệp tra cứu**. |
| Schema PostgreSQL và tệp tạm | Dùng bộ trích giả lập, đã kiểm tra tải lên đồng thời hai bản giống nhau chỉ tạo một bản ghi, hoàn tác khi bộ trích báo lỗi, trích lại, bổ sung thuộc tính thiếu và xóa với cả hai tùy chọn giữ hoặc xóa tệp. |
| Schema PostgreSQL và tệp tạm | Dùng hai module tìm kiếm giả lập, đã xác nhận chạy song song, mỗi nhánh trả đủ ba kết quả đúng thứ tự, giữ dữ liệu trung gian và từ chối `top_k=4`. |

**Trạng thái v2 trên dữ liệu thật.** Hai module tìm kiếm của Đức Anh và Hiếu vẫn đang ở phần TODO. Truy vấn WAV thật qua v2 hiện trả **HTTP 501**. Các API upload và trích lại cũng cần hai bộ trích hoàn chỉnh để xử lý thành công tệp thật. Các bài kiểm tra dùng dữ liệu giả lập xác nhận phần tích hợp và ghi dữ liệu của Kiên. Số liệu đánh giá v2 sẽ được lấy sau khi hai nhánh bàn giao. [Nhánh giọng](../backend/app/voice/search.py) · [Nhánh nội dung](../backend/app/content/search.py)

## Tự kiểm tra ở máy Kiên

Mở Swagger tại [localhost:8002/docs](http://127.0.0.1:8002/docs) hoặc chạy PowerShell từ thư mục gốc của repo. Nếu cần khởi động lại dịch vụ, xem [README khôi phục môi trường](README_KIEN_KHOI_PHUC_CSDL.md).

```powershell
$api = 'http://127.0.0.1:8002'
Invoke-RestMethod "$api/health"
Invoke-RestMethod "$api/api/audio/3/attributes" |
    Select-Object audio_id, external_id, title, speaker, topic
Invoke-RestMethod "$api/api/attributes/status"

curl.exe -i -F "file=@demo/camille-known.wav" "$api/api/v2/search-audio"
```

## Giải thích ngắn khi trình bày

> Mình làm API đọc và quản lý bản ghi âm thanh theo `audio_id`, rồi nối hai nhánh tìm kiếm vào một endpoint v2. Mỗi nhánh xử lý riêng và trả ba kết quả giống nhất cùng điểm Cosine. Mình đã kiểm tra API đọc trên CSDL thật và dùng dữ liệu giả lập để kiểm tra cả luồng upload, hoàn tác, trích lại, xóa và ghép hai bảng xếp hạng. Nhóm có thể dùng chính endpoint v2 để lấy số liệu thực nghiệm khi hai module hoàn tất.
