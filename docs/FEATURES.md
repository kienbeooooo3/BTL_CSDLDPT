# Hai bộ thuộc tính âm thanh

Hai bộ thuộc tính dùng chung mã `audio_id` để nối với tệp WAV, người đọc và nội dung chương. Bộ đang tra cứu có **570 tệp**, mỗi tệp có vector giọng 192 chiều và vector nội dung 384 chiều. Bộ văn bản có **2.643 đoạn** được lập chỉ mục. [Mô tả dữ liệu](DATASET.md) · [Schema PostgreSQL](../database/init.sql)

## Bộ thuộc tính giọng nói

Hệ thống hỗ trợ 2 cách tiếp cận đặc trưng giọng nói (dùng chung khóa `audio_id`), trong đó **cấu trúc mới** bám sát quy trình chuẩn hóa trong Báo cáo 1:

### 1. Phương pháp chuẩn hóa z-score từ 102 thuộc tính âm học (Cấu trúc mới — `/api/v2/search-audio`)
- **Trích rút đặc trưng (`audio_voice_attributes.features`):** Phân tích tệp WAV mono 16 kHz để trích 5 nhóm thuộc tính: **thanh quản** (F0, jitter, shimmer, HNR), **ống cộng hưởng** (Formant F1–F4, MFCC, đặc trưng phổ), **năng lượng** (RMS), **nhịp điệu** (tốc độ nói, tỷ lệ khoảng lặng) và **nhãn suy luận** (4 nhãn mô tả). [Khung TV1](../backend/app/voice/extractor.py) · [Mã trích 102 thuộc tính](../scripts/voice_attributes.py)
- **Chuẩn hóa thành vector tìm kiếm (5 bước theo Báo cáo 1):**
  1. Loại bỏ metadata nội dung và 4 nhãn suy luận để tránh rò rỉ nhãn.
  2. Chọn các nhóm đặc trưng âm học chính (thanh quản, ống cộng hưởng, nhịp điệu).
  3. Bù giá trị thiếu (`NaN` / `null`) bằng **trung vị** của cột trên tập index (không thay bằng `0`).
  4. Chuẩn hóa **z-score** theo $\mu, \sigma$ cố định của tập index (không fit lại trên query) và cắt ngưỡng outlier về $\pm 3\sigma$.
  5. Tính **Cosine similarity** giữa vector query và các vector đã lưu, xếp giảm dần để trả Top 3. [Khung tìm kiếm TV1](../backend/app/voice/search.py)

### 2. Phương pháp embedding học sâu ECAPA-TDNN (Cấu trúc cũ — `/api/search-audio`, giữ để đối chiếu)
Ngoài bộ 102 thuộc tính trên, bảng `audio_features` vẫn lưu sẵn vector `speaker_embedding` (192 chiều, trích từ 1 cửa sổ 6 giây bằng ECAPA-TDNN ở bước lập chỉ mục và tối đa 5 cửa sổ 6 giây khi truy vấn) cùng các thống kê tóm tắt (`mfcc_mean`, `pitch_mean_hz`, `pitch_std_hz`, `rms_energy`, `spectral_centroid_hz`, `speaking_rate_wpm`). Nhóm có thể dùng kết quả từ `/api/search-audio` để so sánh đối chiếu với phương pháp z-score ở mục đánh giá. [Mã trích cũ](../scripts/extract_audio_features_fast.py) · [Mã truy vấn cũ](../backend/app/infer.py)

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

Giá trị giọng nói thiếu điều kiện đo được lưu dưới dạng JSON `null`, chẳng hạn độ dài khoảng lặng khi tệp không có khoảng lặng đạt 200 ms. Các nhãn âm vực và giới tính ước lượng dựa trên F0, mang tính mô tả tín hiệu (không đưa vào vector tìm kiếm). `source_sha256` và phiên bản bộ trích giúp chạy tiếp trên các tệp còn thiếu hoặc đã thay đổi. [Bộ trích nội dung](../scripts/content_attributes.py) · [Bộ trích giọng nói](../scripts/voice_attributes.py) · [Lược đồ](../database/attributes.sql)

```sql
SELECT c.audio_id, c.main_topic, c.keywords, c.summary,
       v.features ->> 'f0_mean_hz' AS f0_hz
FROM audio_content_features c
JOIN audio_voice_attributes v USING (audio_id)
ORDER BY c.audio_id
LIMIT 5;
```
