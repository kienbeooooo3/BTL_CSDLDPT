# Phạm vi dữ liệu và chuẩn bàn giao Báo cáo 2

**Hoàng Trung Kiên · Nhóm 25 · Công việc số 2**

Đối chiếu ngày 30/11/2026 trên CSDL đã khôi phục từ repo ở commit `f37309b`.

## Phạm vi đề xuất cho hai nhánh

Dùng **960 tệp làm kho nguồn** và **570 tệp trong `collection_members` làm tập tra cứu chung** cho cả giọng nói, nội dung và đánh giá v2. CSDL hiện có 960 bản ghi nguồn, 570 dòng thuộc tính âm học và 570 dòng thuộc tính nội dung theo tập đã chọn. Khi viết mục 3.2 và 3.3, ghi rõ mẫu số của từng kết quả. Kế hoạch ban đầu đặt mục tiêu trích rút trên cả 960 tệp. Nếu nhóm giữ mục tiêu đó, cần trích bổ sung cho 390 tệp còn lại và xác nhận phạm vi xếp hạng riêng. [Kế hoạch Báo cáo 2](Ke_hoach_Bao_cao_2_Nhom_25.md) · [Quy tắc chọn dữ liệu](DATASET.md)

Giữ tập 570 giúp dùng lại bộ thử đã kiểm chứng. Trong 17 ca thử có 15 tệp đến từ kho 960 và được giữ ngoài tập 570. Nếu đưa cả 960 tệp vào tập tra cứu, cần chốt lại dữ liệu giữ riêng cho truy vấn và tính lại tập kết quả tham chiếu. [Danh sách ca thử](../demo/evaluation_cases.json)

## Mã tệp và bản xuất dùng chung

[Bản ánh xạ JSON](../data_raw/nhom25-audio-id-map.json) chứa **960 dòng trong `audio_files` và 17 ca trong `evaluation_queries`**. Kiên đã đối chiếu mã tệp, đường dẫn, SHA-256 và metadata nguồn với `manifest.json`, đồng thời đối chiếu toàn bộ danh sách 570 tệp và nhãn chủ đề với `curation.json`.

- **`audio_id`** là khóa số của `audio_files.id` trên CSDL dùng chung. Ví dụ tệp `1272-135031-0000` có `audio_id = 3`.
- **`external_id`** là mã LibriSpeech dùng để đối chiếu giữa các máy. Khi bàn giao kết quả từ CSDL dựng lại, dùng mã này để tra `audio_id` trên CSDL đích và đối chiếu SHA-256 trước khi nạp.
- **`relative_path` và `transcript_path`** tính từ `DATASET_ROOT`. **`in_collection`** cho biết tệp thuộc tập tra cứu. `search_external_ids_sha256` nhận diện đúng tập 570 bằng mã băm của các `external_id` đã sắp xếp, mỗi mã một dòng, có dấu xuống dòng cuối.
- **`evaluation_queries`** chứa đường dẫn tính từ gốc repo, SHA-256 thực tế của WAV và danh sách mã tệp tham chiếu cho từng nhánh. `null` ở trường tham chiếu biểu thị ca thiếu nhãn để tính chỉ số của nhánh đó.

Bản xuất nằm trong `data_raw/`, được Git bỏ qua. Khi bàn giao qua Git, gửi kèm file JSON này để các thành viên có cùng danh sách. [Lược đồ CSDL](../database/init.sql) · [Khôi phục CSDL](README_KIEN_KHOI_PHUC_CSDL.md)

## Dữ liệu hai nhánh bàn giao cho Kiên

| Người chuẩn bị | Dữ liệu bàn giao | Nơi lưu |
| --- | --- | --- |
| Đức Anh | Cho mỗi tệp, gửi `external_id`, `source_sha256`, `extractor_version`, `features` dạng JSON và vector z-score. Mỗi vector dùng đúng thứ tự đã công bố trong `feature_names`. | `audio_voice_attributes.features` và `audio_voice_attributes.zscore_vector` theo `audio_id`. |
| Đức Anh | Gửi một bộ thống kê cho tập tra cứu, gồm `feature_set`, phiên bản bộ trích, thứ tự `feature_names`, `stats` theo từng tên đặc trưng với `median`, `mean`, `std`, và `sample_count`. | `voice_index_stats`. |
| Hiếu | Cho mỗi tệp, gửi `external_id`, thông tin nguồn bản chép lời, thuộc tính nội dung theo tên cột SQL và embedding cấp tệp. Thuộc tính gồm bản chép lời, ngôn ngữ, thống kê văn bản, từ khóa, TF-IDF, chủ đề, thực thể, tóm tắt và `embedding_model`. | `audio_content_attributes` và `audio_features.content_embedding`, ghép qua `audio_id`. |

**Giọng nói.** Kiên đã kiểm tra 570 dòng hiện có đều do bộ trích phiên bản 1 tạo, mỗi dòng có 103 khóa gồm 102 thuộc tính và `n_cycles`. Giữ `n_cycles`, bốn nhãn suy luận và metadata ở ngoài vector tìm kiếm. Đức Anh cần xác nhận danh sách đặc trưng và thứ tự chính xác, cách xử lý cột thiếu toàn bộ hoặc có độ lệch chuẩn bằng 0, rồi tính thống kê trên tập 570. Khi truy vấn, dùng lại bộ thống kê đã lưu, bù thiếu bằng trung vị và cắt giá trị z trong `[-3, 3]`. CSDL hiện có **0 vector z-score và 0 dòng thống kê**. [Tài liệu đặc trưng](FEATURES.md) · [Bộ trích hiện có](../scripts/voice_attributes.py) · [Schema lưu thuộc tính](../database/attributes.sql)

**Nội dung.** Kiên đã đối chiếu cả 570 bản chép lời trong CSDL với TXT gốc. Cả 570 vector kiểm tra đều mang nhãn `BAAI/bge-small-en-v1.5`, có 384 chiều. Phương án bàn giao là dùng TXT gốc cho tập lập chỉ mục, dùng Whisper cho WAV truy vấn, và dùng cùng quy tắc văn bản cho cả hai gồm chữ thường, chia đoạn gần đều tối đa 150 từ, lấy trung bình embedding rồi chuẩn hóa L2. Hiếu cần xác nhận phiên bản và cấu hình ASR thực tế trước khi chạy. Nếu nhóm yêu cầu dùng chung ASR cho cả hai pha, hãy thống nhất chạy lại dữ liệu nội dung trên bản chép lời ASR, gồm cả embedding và IDF. Bảng IDF hiện có 20.849 từ. [Chia đoạn và embedding](../backend/app/embedding.py) · [Nhận dạng truy vấn hiện có](../backend/app/infer.py) · [Tạo thuộc tính nội dung](../scripts/extract_attributes.py)

## Chuẩn đầu ra để Kiên tích hợp v2

Hai module nhận đường dẫn âm thanh, session CSDL và `top_k=3`. Mỗi nhánh trả kết quả theo schema Pydantic hiện có. Các khóa bên trong `intermediate` dưới đây là đề xuất để hai nhánh bàn giao cùng định dạng. [Schema](../backend/app/schemas.py) · [Luồng tích hợp](../backend/app/services/search_pipeline.py)

| Trường | Nội dung bàn giao |
| --- | --- |
| `intermediate` nhánh giọng | `raw_features`, `zscore_sample` kèm tên đặc trưng, và `feature_set` để truy ngược bộ thống kê. Dùng JSON `null` cho giá trị thô thiếu. |
| `intermediate` nhánh nội dung | `transcript`, `asr_model`, `keywords`, `main_topic`, `entities`, `summary`, `embedding_model` và `embedding_sample`. |
| `scores` | Danh sách `{audio_id, score}` của các ứng viên đủ điều kiện trong tập 570. Dùng điểm Cosine hữu hạn. |
| `top3` | Ba `audio_id` khác nhau, cùng điểm với `scores` và xếp giảm dần. Điền thêm `external_id`, `title`, `speaker`, `topic` và `duration_seconds` từ CSDL khi có. Có thể lấy tên tệp từ `relative_path` khi lập bảng báo cáo. |

Phản hồi tích hợp có `input_filename`, `elapsed_ms`, `voice` và `content`. Mỗi nhánh xếp hạng riêng trên tập ứng viên chung. Đây là chuẩn bàn giao cho v2. Các hàm tìm kiếm v2 của hai nhánh vẫn đang ở phần TODO. [Nhánh giọng](../backend/app/voice/search.py) · [Nhánh nội dung](../backend/app/content/search.py)

## Bộ truy vấn chung và xác nhận của nhóm

| Mục đích | Ca dùng chung | Cách đối chiếu |
| --- | --- | --- |
| Mục 4.2, nội dung đã có | [Camille](../demo/camille-known.wav) | Có 3 tệp tham chiếu cùng sách và chương, 4 tệp tham chiếu cùng người đọc ở chương khác. |
| Mục 4.2, nội dung mới | [Omnilingual](../demo/omnilingual-novel.wav) | Sách và cụm từ dùng để đối chiếu vắng trong tập tra cứu. Có 3 tệp tham chiếu cùng người đọc ở chương khác. |
| Mục 4.3, đánh giá chung | [17 ca](../demo/evaluation_cases.json) | 12 ca nội dung đã có và 5 ca nội dung mới. Tính Precision@3 theo nhãn cùng sách và chương cho nội dung đã có, theo người đọc cùng mã ở chương khác cho giọng nói. Trong nhóm nội dung mới, 3 ca có nhãn đối chiếu giọng. Phân tích kết quả nội dung của 5 ca này theo điểm và độ gần chủ đề. |

Kiên đã kiểm tra không có ca nào trùng mã hoặc SHA-256 với 570 ứng viên, và hai WAV demo khớp SHA-256 của ca tương ứng. Số lượng tệp tham chiếu ở trên là căn cứ chấm điểm. Kết quả xếp hạng v2 sẽ có sau khi tích hợp module. [Quy tắc đánh giá hiện có](../scripts/evaluate_audio_search.py)

**Cần cả nhóm xác nhận** phương án 960 tệp nguồn và 570 tệp tra cứu. Đức Anh xác nhận danh sách đặc trưng và quy tắc thống kê. Hiếu xác nhận nguồn bản chép lời, phiên bản mô hình và cách chia đoạn. Sau khi xác nhận, dùng cùng bản ánh xạ và bộ ca trên để bàn giao kết quả.

## Giải thích ngắn khi trình bày

> Mình đối chiếu CSDL với tập nguồn và xuất một danh sách mã tệp chung để dữ liệu của hai nhánh nối đúng bản ghi. Mình đề xuất dùng 570 tệp đã chọn để hai nhánh xếp hạng trên cùng một tập, rồi kiểm tra 17 tệp truy vấn nằm ngoài tập đó. Mình cũng ghi rõ Đức Anh và Hiếu cần giao những trường nào trong CSDL và trong phản hồi tìm kiếm để khi tích hợp, hai nhánh dùng cùng định dạng.
