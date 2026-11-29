# Đánh giá truy vấn tệp âm thanh

Lần chạy trên **570 tệp LibriSpeech-Long** dùng **17 WAV độc lập với bộ tra cứu**. Nhóm có nội dung trong kho gồm 12 bản đọc của người thật. Nhóm nội dung mới gồm ba bản đọc của người thật và hai WAV giọng tổng hợp. Sáu WAV giọng người thật được bổ sung để demo. [Danh sách ca](../demo/evaluation_cases.json) · [Thư mục demo](../demo/README.md) · [JSON kết quả](../dataset/librispeech-long/audio_search_evaluation.json)

## Cách đối chiếu

- **Nội dung.** Với nhóm đã có, tệp đối chiếu thuộc cùng sách và cùng chương với đầu vào. Đây là nhãn đại diện theo metadata. Đoạn liên quan ở chương khác có thể nằm ngoài tập đối chiếu.
- **Giọng nói.** Tệp đối chiếu thuộc cùng người đọc và khác chương, để so sánh giọng qua các đoạn đọc khác nhau.
- **Chủ đề mới.** Script kiểm tra các cụm từ phân biệt trong kho bản chép lời. Với cả ba ca giọng thật, script còn kiểm tra sách nguồn vắng trong tập tra cứu và xác định được người đọc trên các chương khác.

Hit@3 là tỷ lệ truy vấn có ít nhất một kết quả đúng nhãn trong top 3. Precision@3 là tỷ lệ kết quả đúng nhãn trung bình trong ba vị trí. MRR@3 lấy trung bình nghịch đảo hạng của kết quả đúng nhãn đầu tiên, với giá trị 0 cho ca thiếu kết quả đúng nhãn trong top 3.

## Kết quả 12 truy vấn có nội dung trong kho

| Nhánh | Hit@3 | Precision@3 | MRR@3 |
|---|---:|---:|---:|
| Nội dung | 8/12 (66,67%) | 30,56% | 0,5556 |
| Giọng nói | 12/12 (100,00%) | 47,22% | 0,5278 |

| Ca thử | Tệp truy vấn | Hạng đúng sách và chương | Hạng đúng người đọc khác chương |
|---|---|---|---|
| Camille | `3997-180294-0003` | 1 | 1, 3 |
| Lịch sử Ireland | `2035-152373-0002` | 1, 2 | 3 |
| Giám định ngộ độc | `1998-15444-0002` | 1 | 3 |
| Cuộc cứu hộ ở dãy Rockies | `6313-66125-0002` | 1, 3 | 2 |
| Hypatia | `2902-9008-0002` | — | 2, 3 |
| The Diamond Cross Mystery | `6432-63722-0002` | 3 | 1, 3 |
| Planet of the Damned | `1272-141231-0002` | — | 3 |
| War and Peace | `1701-141759-0002` | 3 | 3 |
| Shiloh | `5694-64025-0002` | — | 2, 3 |
| Alexander’s Bridge | `4446-2275-0002` | 1 | 2 |
| Anne of Green Gables | `700-122867-0002` | 1, 3 | 2, 3 |
| My Antonia | `1988-147956-0002` | — | 2 |

### Bốn ca nội dung ngoài top 3

Giữ nguyên 570 tệp để so sánh và mã hóa lại mỗi truy vấn bằng bản chép lời gốc TXT. Tỷ lệ lỗi từ là khoảng cách chỉnh sửa chia cho số từ chuẩn, sau khi đổi về chữ thường và bỏ dấu câu ngoài dấu nháy trong từ. Bảng ghi hạng của tệp cùng sách và chương cao nhất. [Dữ liệu đối chiếu](dataset/librispeech-long/content_case_audit.json)

| Ca thử | Tỷ lệ lỗi từ | Hạng với Whisper | Hạng với TXT gốc |
|---|---:|---:|---:|
| Hypatia | 1,49% | 46 | 41 |
| Planet of the Damned | 9,62% | 55 | 1 |
| Shiloh | 10,27% | 200 | 168 |
| My Antonia | 4,92% | 40 | 24 |

*Planet of the Damned* lên hạng 1 khi thay bản chép lời, cho thấy kết quả nhạy với bước nhận dạng. Ba ca còn lại vẫn thiếu tệp cùng chương trong top 3 khi dùng TXT gốc. Nhãn cùng chương có thể bao gồm nhiều cảnh khác nhau, và embedding trung bình biểu diễn toàn đoạn dài.

## Kết quả năm ca nội dung mới

| Ca thử | Giọng đầu vào | Cosine nội dung theo hạng 1–3 | Hạng đúng người đọc khác chương |
|---|---|---|---|
| Omnilingual | Mark Nelson | 0,6728 / 0,6640 / 0,6599 | 1, 2, 3 |
| Hoosier và đống muối | Bill Mosley | 0,7546 / 0,7478 / 0,7397 | 1, 2 |
| Cậu bé kiêu căng | Ashwin Jain | 0,8013 / 0,8004 / 0,7932 | 1, 2, 3 |
| Kubernetes | Microsoft Zira Desktop (tổng hợp) | 0,5982 / 0,5941 / 0,5863 | Chưa có nhãn |
| Vé tàu QR | Microsoft Zira Desktop (tổng hợp) | 0,5839 / 0,5834 / 0,5767 | Chưa có nhãn |

Cả ba ca giọng thật tìm được cùng người đọc ở chương khác. Ca *Cậu bé kiêu căng* đạt cosine nội dung trên 0,79 dù sách nguồn và cụm từ kiểm tra vắng trong kho. Điểm cosine thể hiện độ gần trong không gian embedding và hệ thống hiện trả top 3 cho cả truy vấn có sẵn và truy vấn mới.

Cả **17/17 truy vấn** trả đủ ba kết quả mỗi nhánh, đúng bộ 570 tệp và theo điểm giảm dần. Trung vị thời gian API là **8,95 giây** trong lần chạy CPU cục bộ. Ca *Shiloh* ghi nhận một lần đo ngoại lệ 890,38 giây trong log. Khi tải lại qua giao diện Chrome, ca này trả đủ hai nhóm kết quả sau 14,09 giây theo bộ đếm của giao diện. Bộ kiểm thử vận hành đạt **31/31**. [Kiểm thử vận hành](../dataset/librispeech-long/system_test_report.json) · [Chi tiết vector và kết quả](AUDIO_SEARCH.md)
