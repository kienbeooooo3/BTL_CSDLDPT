# Kiểm thử hệ thống tìm kiếm âm thanh

Các phép kiểm tra dưới đây dùng bộ 570 tệp LibriSpeech-Long đang tra cứu. Tập nguồn có 960 bản ghi và được lưu để tái tạo dữ liệu và chọn tệp truy vấn.

## Kiểm thử vận hành

```powershell
docker compose exec -T api python /app/scripts/system_test.py
```

Bộ kiểm thử kiểm tra tập tra cứu khớp danh sách chọn, độ phủ của vector và các đặc trưng dùng trong bản tìm kiếm, ba chế độ tìm văn bản, bộ lọc chủ đề và API phát WAV hỗ trợ byte range. Nó cũng kiểm tra một tệp bị loại khỏi bộ tra cứu trả HTTP 404 khi gọi tuyến phát công khai.

Kết quả chi tiết được ghi vào [system_test_report.json](dataset/librispeech-long/system_test_report.json).

Kiểm tra dữ liệu lưu cho yêu cầu 3 sau khi hoàn tất lượt trích thuộc tính.

```powershell
docker compose exec -T api python -m scripts.extract_attributes --check
```

Kết quả JSON báo số tệp hợp lệ trong mỗi bộ thuộc tính, số từ trong bộ IDF, số tệp có thực thể được nhận diện và số giá trị âm học thiếu điều kiện đo theo từng trường. Lệnh trả lỗi nếu độ phủ của một trong hai bộ thuộc tính thấp hơn số tệp tra cứu.

## Kiểm thử WAV đầu vào và đo chất lượng

```powershell
docker compose exec -T api python /app/scripts/evaluate_audio_search.py
```

Script gửi đủ 17 ca trong [danh sách thử nghiệm](../demo/evaluation_cases.json) tới `POST /api/search-audio`. Mỗi ca kiểm tra hai nhóm có ba tệp khác nhau, đúng tập tra cứu, đúng nhãn chủ đề trong PostgreSQL và có điểm cosine giảm dần. Script kiểm tra mã tệp và SHA-256 của nguồn truy vấn để tránh tự khớp. Với WAV sao sang thư mục demo, script xác nhận SHA-256 trùng với bản nguồn trước khi tải lên. Các phép đo chất lượng sử dụng nhãn đối chiếu mô tả trong [EVALUATION.md](EVALUATION.md).

[JSON đánh giá](../dataset/librispeech-long/audio_search_evaluation.json) chứa bản chép lời, giá trị trung gian của hai vector, các tệp và điểm cosine, hạng khớp nhãn đối chiếu và thời gian API. Dùng [kịch bản demo](../demo/README.md) để thực hiện lại bằng giao diện.

Lượt rà soát dữ liệu bổ sung xác minh tiêu chí kỹ thuật trên 570 tệp và chủ đề trên 12 bản chép lời được đọc đầy đủ. Phép thử thay bằng TXT gốc kiểm tra bốn ca nội dung ngoài top 3. [Tiêu chí dữ liệu](dataset/librispeech-long/criteria_audit.json) · [Đối chiếu các ca nội dung](dataset/librispeech-long/content_case_audit.json)
