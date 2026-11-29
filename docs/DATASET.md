# Bộ dữ liệu LibriSpeech-Long

Hệ thống tra cứu **570 đoạn sách nói tiếng Anh** được chọn từ 960 bản ghi của LibriSpeech-Long v0.1. Kho nguồn lưu đủ WAV, bản chép lời và metadata của cả 960 tệp. Các đoạn được lấy từ tập dev và test của LibriSpeech, theo giấy phép CC BY 4.0. [LibriSpeech-Long](https://github.com/google-deepmind/librispeech-long) · [Bài báo của Park và cộng sự](https://arxiv.org/abs/2412.18603)

## Tiêu chí chọn tệp

1. Mỗi tệp giữ một người đọc và một chương theo mã nguồn LibriSpeech. Tệp dài từ 120 đến 240 giây, có ít nhất 200 từ và ít nhất ba dấu kết câu trong bản chép lời.
2. Hệ thống chia bản chép lời thành các đoạn văn bản tối đa 150 từ, mã hóa bằng BGE và tính cosine trung bình giữa mọi cặp đoạn trong cùng tệp. Ngưỡng 0,70 sàng lọc các tệp có nội dung phân tán.
3. Mỗi chủ đề có hai mô tả tiếng Anh hướng đến nội dung sách nói. Điểm của tệp đối với một chủ đề là cosine trung bình của các đoạn với vector chủ đề. Hệ thống chọn chủ đề có điểm cao nhất và yêu cầu chủ đề đó nằm trong hai vị trí đầu của ít nhất 60% số đoạn.
4. Năm tệp có nhãn được xác nhận hoặc sửa sau khi đọc bản chép lời. Hai ca rà soát ban đầu là cảnh ở trang trại trong *Adam Bede* và đối thoại trào phúng trong *Gargantua and Pantagruel*. Trong lượt rà soát bổ sung, ba cảnh giải cứu hoặc trốn thoát được gán lại vào `Travel and adventure`. Cả năm tệp đáp ứng tiêu chí thời lượng và văn bản.

Trong 960 tệp, danh sách cuối có 565 quyết định tự động và năm quyết định theo rà soát bản chép lời. Có 188 tệp dưới 120 giây, 134 tệp dưới ngưỡng liền mạch và 68 tệp thiếu đồng thuận chủ đề. Lượt kiểm tra bổ sung đối chiếu WAV, TXT, thời lượng, SHA-256, mã nguồn người đọc và đoạn văn đại diện của toàn bộ 570 tệp. Đánh giá độ trọn ý và nhãn chủ đề được thực hiện bằng cách đọc đầy đủ 12 mẫu ưu tiên gồm một đoạn có điểm liền mạch thấp nhất mỗi nhóm và ba đoạn ngắn nhất. [Kết quả rà soát](dataset/librispeech-long/criteria_audit.json)

[Danh sách kiểm tra](dataset/librispeech-long/curation.json) ghi lý do chọn hoặc loại từng tệp, điểm liền mạch, chủ đề, số đoạn hỗ trợ và đoạn chép lời đại diện khi đã tính điểm. PostgreSQL dùng bảng `collection_members` cho bộ tra cứu. Một tệp trong bảng có một chủ đề chính và chỉ số của đoạn văn bản đại diện.

## Đặc điểm âm thanh

Tệp phát hành gốc ở định dạng FLAC. Dự án lưu **WAV PCM 16 bit, 16 kHz, mono** và giữ bản chép lời TXT gốc. Bộ tra cứu có 142 người đọc, 305 chương và 185 sách. Tổng thời lượng là 35,36 giờ và dung lượng WAV là 4,07 GB. Tệp ngắn nhất dài 120,22 giây, dài nhất 239,98 giây và trung vị 234,58 giây.

| Tập nguồn | Tổng số tệp | Số tệp tra cứu |
|---|---:|---:|
| dev-clean | 295 | 176 |
| dev-other | 188 | 100 |
| test-clean | 270 | 160 |
| test-other | 207 | 134 |
| **Tổng** | **960** | **570** |

Bộ tra cứu có 57 tệp từ 120 đến dưới 180 giây và 513 tệp từ 180 đến 240 giây. Danh tính người đọc, chương và sách lấy từ `SPEAKERS.TXT`, `CHAPTERS.TXT` và `BOOKS.TXT` của LibriSpeech. [Nguồn metadata LibriSpeech](https://www.openslr.org/12/)

## Đặc điểm nội dung

Bản chép lời có khoảng 353.589 từ khi đếm theo khoảng trắng. Nội dung gồm tình tiết tiểu thuyết, truyện trinh thám, cảnh sinh hoạt, ghi chép lịch sử và đoạn trình bày về phát minh. Các nhãn sau là chủ đề chính ở cấp tệp và được dùng để lọc tìm kiếm.

| Chủ đề | Số tệp |
|---|---:|
| Friendship and relationships | 124 |
| Mystery and investigation | 121 |
| Belief and moral reflection | 104 |
| Society and personal choices | 82 |
| Family and everyday life | 52 |
| Nature and animals | 28 |
| Conflict and public life | 23 |
| Travel and adventure | 22 |
| Work, craft and discovery | 14 |

Ví dụ, đoạn *The Adventure of the Three Students, part 2* trong *The Return of Sherlock Holmes* minh họa nhóm trinh thám. Đoạn *Introduction Of The Edison Electric Light* trong *Edison, His Life and Inventions* minh họa nhóm công việc và phát minh.

Bản chép lời gốc thiếu mốc thời gian. Các đoạn văn bản chỉ phục vụ tìm kiếm và gán chủ đề. Trình phát mở toàn bộ tệp WAV từ đầu khi chọn một kết quả.

Quy trình tạo bộ dữ liệu và nạp vào PostgreSQL nằm trong [README.md](../README.md). Các đặc trưng dùng trong truy vấn được mô tả ở [FEATURES.md](FEATURES.md).
