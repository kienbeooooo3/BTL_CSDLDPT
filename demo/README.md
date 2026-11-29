# Kịch bản demo tìm kiếm âm thanh

Mở [bản chạy cục bộ](http://127.0.0.1:8002). Với bản Docker, mở [trang chủ cổng 8000](http://localhost:8000). Trang chủ hiển thị 570 tệp và 142 người đọc. [Ảnh trang chủ](giao-dien.png) · [Ảnh kết quả truy vấn WAV](ket-qua-giao-dien.png)

## Ca có nội dung trong bộ dữ liệu

1. Mở tab **Tìm bằng tệp âm thanh** và bấm **Camille · Nội dung đã có** để chạy ngay [camille-known.wav](camille-known.wav). Để thử tệp tải lên, chọn tệp trong vùng thả rồi bấm **Phân tích & tìm kiếm**.
2. Xem ba tệp giống nội dung và ba tệp giống giọng theo điểm cosine giảm dần. Trong lần chạy ghi trong báo cáo, nhánh nội dung trả các đoạn của *Camille*. Nhánh giọng trả các đoạn do Sophia Choi đọc, trong đó có các đoạn thuộc chương khác.
3. Mở **Chi tiết đặc trưng truy vấn** để xem bản chép lời Whisper, số đoạn văn bản, số cửa sổ giọng, kích thước vector và sáu thành phần đầu của mỗi vector. Phát kết quả đầu ở mỗi nhánh để nghe đối chiếu.

Đây là bản đọc thật `3997-180294-0003` của Sophia Choi, chương 12 trong *Camille*. Tệp dài 32,79 giây và được giữ ngoài bộ tra cứu. Âm thanh lấy từ LibriSpeech-Long v0.1 theo giấy phép CC BY 4.0. [Nguồn LibriSpeech-Long](https://github.com/google-deepmind/librispeech-long)

## Ca nội dung mới

1. Bấm **Hoosier và đống muối · Nội dung mới** để chạy [salt-pile-novel.wav](salt-pile-novel.wav) của Bill Mosley. Có thể tải thủ công [omnilingual-novel.wav](omnilingual-novel.wav), đoạn Mark Nelson đọc về việc thành lập một hội khảo cổ Sao Hỏa. Kho tra cứu thiếu sách *Omnilingual* và các cụm kiểm tra `Martian archaeology` và `Anthony Lattimer`.
2. Mở **Chi tiết đặc trưng truy vấn** rồi đối chiếu bản chép lời và điểm cosine của ba kết quả nội dung với ca *Camille*. Các kết quả thể hiện ba đoạn gần nhất trong kho. Nhánh giọng tiếp tục so sánh với các bản đọc đang có.
3. Phát kết quả đầu của từng nhánh và nhận xét nội dung, giọng và điểm tương đồng.

Tệp `251-136532-0002` dài 33,14 giây, lấy từ phần 4 của *Omnilingual* trong LibriSpeech-Long v0.1 theo CC BY 4.0. [Nguồn LibriSpeech-Long](https://github.com/google-deepmind/librispeech-long)

## Sáu WAV giọng người thật bổ sung

| Nhóm | Tệp | Người đọc | Thời lượng |
|---|---|---|---:|
| Đã có chương tương ứng | [Shiloh](shiloh-known.wav) | Winston Tharp | 45,90 giây |
| Đã có chương tương ứng | [Alexander’s Bridge](alexanders-bridge-known.wav) | Jen Maxwell | 35,79 giây |
| Đã có chương tương ứng | [Anne of Green Gables](anne-known.wav) | Susan Hooks | 48,17 giây |
| Đã có chương tương ứng | [My Antonia](my-antonia-known.wav) | Ransom | 21,04 giây |
| Nội dung mới | [Hoosier và đống muối](salt-pile-novel.wav) | Bill Mosley | 42,10 giây |
| Nội dung mới | [Cậu bé kiêu căng](fribble-novel.wav) | Ashwin Jain | 60,53 giây |

Các bản đọc này đến từ LibriSpeech-Long v0.1 theo CC BY 4.0 và được giữ ngoài tập 570 tệp. Cả hai ca nội dung mới có sách nguồn vắng trong kho và có bản đọc khác chương để đối chiếu giọng. [Nguồn LibriSpeech-Long](https://github.com/google-deepmind/librispeech-long) · [Danh sách ca thử](evaluation_cases.json)

Hai ca mở rộng dùng giọng tổng hợp Microsoft Zira Desktop. [Kubernetes](kubernetes-novel.wav) kiểm tra nhận dạng thuật ngữ triển khai dịch vụ. [Vé tàu bằng mã QR](qr-fare-novel.wav) kiểm tra chủ đề thanh toán bằng điện thoại. Câu gốc được lưu trong danh sách ca thử. [Kết quả trung gian](../docs/AUDIO_SEARCH.md) · [Báo cáo đánh giá](../docs/EVALUATION.md)
