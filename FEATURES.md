# Hai bộ thuộc tính âm thanh

Hai bộ thuộc tính dùng chung mã `audio_id` để nối với tệp WAV, người đọc và nội dung chương. Bộ đang tra cứu có **570 tệp**, mỗi tệp có vector giọng 192 chiều và vector nội dung 384 chiều. Bộ văn bản có **2.643 đoạn** được lập chỉ mục. [Mô tả dữ liệu](DATASET.md) · [Schema PostgreSQL](database/init.sql)

## Bộ thuộc tính giọng nói

Bước lập chỉ mục đọc WAV mono 16 kHz và lấy **một cửa sổ dài 6 giây ở giữa tệp**. Các thống kê âm học dưới đây được tính trên cửa sổ đó. Tốc độ nói được ước lượng trên toàn tệp bằng bản chép lời và thời lượng. [Mã trích đặc trưng](scripts/extract_audio_features_fast.py)

| Trường trong PostgreSQL | Nguyên lý trích | Cách sử dụng |
|---|---|---|
| `speaker_embedding` (192 chiều) | ECAPA-TDNN học đặc điểm người nói từ tín hiệu. Mạng tổng hợp thống kê theo thời gian với trọng số chú ý và chuẩn hóa vector theo chuẩn L2. | Xếp hạng các tệp giống giọng bằng cosine. |
| `mfcc_mean` (13 chiều) | Chuyển tín hiệu theo khung sang phổ. Lấy log năng lượng qua bộ lọc Mel, dùng DCT để thu 13 hệ số và lấy trung bình theo thời gian. | Mô tả phân bố năng lượng phổ và âm sắc của cửa sổ. |
| `pitch_mean_hz` và `pitch_std_hz` | YIN tìm chu kỳ lặp của tín hiệu trong từng khung để ước lượng F0 trong dải 65–400 Hz. Lấy trung bình và độ lệch chuẩn từ các giá trị hữu hạn. | Mô tả cao độ trung bình và độ biến thiên cao độ. |
| `rms_energy` | Tính căn trung bình bình phương biên độ trong từng khung, sau đó lấy trung bình qua các khung. | Mô tả mức năng lượng tín hiệu. |
| `spectral_centroid_hz` | Tính trung bình tần số có trọng số là độ lớn phổ ở mỗi khung, sau đó lấy trung bình qua các khung. | Mô tả mức tập trung năng lượng về vùng tần số cao hay thấp. |
| `speaking_rate_wpm` | Đếm từ tiếng Anh trong bản chép lời đã lập chỉ mục rồi chia cho thời lượng toàn tệp tính bằng phút. | Ước lượng tốc độ nói, tính cả thời gian ngắt nghỉ. |
| `analyzed_seconds` và `speaker_model` | Ghi độ dài cửa sổ và tên checkpoint SpeechBrain. | Đối chiếu cấu hình khi kiểm tra kết quả. |

Khi nhận tệp truy vấn, hệ thống rải đều tối đa **năm cửa sổ 6 giây**. Hệ thống bỏ các cửa sổ có năng lượng quá thấp nếu còn cửa sổ phù hợp. Âm thanh ngắn hơn sáu giây được đệm số không. Hệ thống tính ECAPA-TDNN trên từng cửa sổ, lấy trung bình các vector và chuẩn hóa L2. Điểm cosine với `speaker_embedding` đã lưu xác định ba kết quả giống giọng. MFCC, F0, RMS, trọng tâm phổ và tốc độ nói là các trường mô tả. [Mã xử lý truy vấn giọng nói](backend/app/infer.py)

## Bộ thuộc tính nội dung

Tập dữ liệu dùng bản chép lời TXT gốc. Hệ thống chuẩn hóa chữ thường và khoảng trắng, rồi chia văn bản thành các đoạn gần đều, mỗi đoạn tối đa 150 từ. Khi người dùng truy vấn bằng WAV, Whisper tạo bản chép lời từ tín hiệu mono 16 kHz và đưa văn bản qua cùng quy tắc chia đoạn. [Mã chia đoạn](backend/app/embedding.py) · [Mã lập chỉ mục](scripts/import_librispeech_long.py)

| Trường trong PostgreSQL | Nguyên lý trích | Cách sử dụng |
|---|---|---|
| `transcript_segments.transcript` | Lưu từng đoạn văn bản đã chuẩn hóa theo thứ tự. | Hiển thị đoạn liên quan và làm đầu vào cho mô hình BGE. |
| `transcript_segments.search_vector` | PostgreSQL tách từ, chuẩn hóa gốc từ tiếng Anh qua `to_tsvector` và tạo chỉ mục GIN. | Chế độ từ khóa dùng `ts_rank_cd` để chấm mức khớp trong văn bản. |
| `transcript_segments.embedding` (384 chiều) | BGE-small-en-v1.5 mã hóa nghĩa của từng đoạn vào vector có kích thước cố định. | Chế độ ngữ nghĩa so cosine giữa truy vấn văn bản và vector từng đoạn. Chế độ kết hợp dùng 5% điểm từ khóa đã chuẩn hóa và 95% điểm ngữ nghĩa. |
| `audio_features.content_embedding` (384 chiều) | Lấy trung bình vector BGE của các đoạn trong cùng tệp rồi chuẩn hóa L2. | Đối với truy vấn WAV, so cosine giữa hai vector cấp tệp và trả ba tệp giống nội dung nhất. |
| `collection_members.topic_id` và `evidence_chunk_index` | So các đoạn với hồ sơ chủ đề, kiểm tra độ liền mạch và chọn một chủ đề chính cho mỗi tệp được đưa vào bộ tra cứu. | Lọc tìm kiếm theo chủ đề và đối chiếu nhãn với đoạn văn bản đại diện. |

Hai nhánh truy vấn WAV xếp hạng độc lập trên tập 570 tệp. Cosine đo mức tương đồng giữa hai vector. Tệp TXT gốc thiếu mốc thời gian nên kết quả trích đoạn văn bản và phát WAV từ đầu tệp. [Mã tìm kiếm văn bản](backend/app/main.py) · [Mã xếp hạng WAV](backend/app/infer.py) · [Danh sách kiểm tra dữ liệu](dataset/librispeech-long/curation.json)

## Thuộc tính lưu cho yêu cầu 3

Lệnh `python -m scripts.extract_attributes` trích thuộc tính cho các tệp trong `collection_members`. Các bảng dùng khóa `audio_id` liên kết với `audio_files`. [Lược đồ](database/attributes.sql) · [Lệnh trích rút](scripts/extract_attributes.py)

| Nhóm | Cách trích và lưu |
|---|---|
| Thông tin văn bản | Lưu TXT gốc, ngôn ngữ nguồn, số ký tự, số đơn vị tách theo khoảng trắng và số đoạn câu nhận diện qua dấu kết câu. |
| Từ khóa | Tách từ, bỏ từ dừng tiếng Anh, lưu tần suất và vector TF-IDF thưa đã chuẩn hóa L2. `audio_content_idf` giữ trọng số IDF chung của bộ tra cứu. Khi đổi tập thành viên, chạy lại bước nội dung để tái tính IDF và các vector trong cùng giao dịch. |
| Chủ đề và ngữ nghĩa | Giữ nhãn chính đã duyệt và thêm hai nhãn phụ theo cosine trung bình giữa BGE của các đoạn và hồ sơ chủ đề. Lưu điểm cosine của cả chín chủ đề. Nhóm ngữ nghĩa là hồ sơ có điểm cao nhất. Từ khóa ngữ nghĩa lấy từ đoạn đại diện, xếp theo TF-IDF của cả tệp. `audio_content_features` ghép các thuộc tính với vector BGE cấp tệp hiện có. |
| Thực thể, tóm tắt và loại nội dung | Dùng từ điển và dấu hiệu ngữ cảnh để nhận diện một số người, tổ chức, địa điểm và thời gian trong TXT viết hoa. Danh sách có thể trống khi quy tắc thiếu căn cứ nhận diện. Tóm tắt chọn tối đa ba câu theo độ nổi bật TF-IDF và giữ thứ tự gốc. Nhãn loại nội dung là đoạn sách nói. |
| Giọng nói | Phân tích toàn tệp WAV để tính 102 thuộc tính và `n_cycles`. Lưu theo tên trường trong JSONB `audio_voice_attributes.features`. Tự tương quan dùng cho cao độ và nhóm thanh quản. LPC bậc 14 ước lượng formant. Cửa sổ phổ, bộ lọc Mel và sai phân dùng cho MFCC và thống kê phổ. Đường bao RMS và các đoạn hữu thanh dùng cho năng lượng và nhịp điệu. |

Giá trị giọng nói thiếu điều kiện đo được lưu dưới dạng JSON `null`, chẳng hạn độ dài khoảng lặng khi tệp không có khoảng lặng đạt 200 ms. Các nhãn âm vực và giới tính ước lượng dựa trên F0, mang tính mô tả tín hiệu. `source_sha256` và phiên bản bộ trích giúp chạy tiếp trên các tệp còn thiếu hoặc đã thay đổi. Truy vấn WAV vẫn dùng BGE và ECAPA để tính cosine. [Bộ trích nội dung](scripts/content_attributes.py) · [Bộ trích giọng nói](scripts/voice_attributes.py)

```sql
SELECT c.audio_id, c.main_topic, c.keywords, c.summary,
       v.features ->> 'f0_mean_hz' AS f0_hz
FROM audio_content_features c
JOIN audio_voice_attributes v USING (audio_id)
ORDER BY c.audio_id
LIMIT 5;
```
