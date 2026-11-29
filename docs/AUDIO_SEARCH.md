# Tìm kiếm bằng tệp âm thanh

Hệ thống so sánh mỗi tệp truy vấn với **570 tệp LibriSpeech-Long** đã chọn. Kết quả gồm ba tệp giống nội dung và ba tệp giống giọng. Mỗi nhánh có điểm cosine và thứ hạng riêng. [Bộ dữ liệu](DATASET.md) · [Sơ đồ khối](ARCHITECTURE.md#2-quy-trình-tìm-kiếm-bằng-âm-thanh-yêu-cầu-4)

## Quy trình tìm kiếm

1. Đọc tệp đầu vào và chuẩn hóa tín hiệu về mono 16 kHz.
2. Nhánh nội dung dùng Whisper để chép lời, chia văn bản thành các đoạn tối đa 150 từ, mã hóa mỗi đoạn bằng BGE-small-en-v1.5 rồi lấy trung bình và chuẩn hóa L2.
3. Nhánh giọng lấy tối đa năm cửa sổ 6 giây. ECAPA-TDNN tạo vector cho mỗi cửa sổ. Hệ thống lấy trung bình và chuẩn hóa L2.
4. Tính cosine giữa vector truy vấn và từng vector cùng loại trong bộ tra cứu. Xếp giảm dần trong mỗi nhánh và trả ba tệp có điểm cao nhất.

Trong giao diện, mở **Chi tiết đặc trưng truy vấn** để xem bản chép lời và các giá trị trung gian. Với API, gửi `diagnostics=true` cùng tệp WAV.

```powershell
curl.exe -F "file=@demo/camille-known.wav" -F "diagnostics=true" http://127.0.0.1:8002/api/search-audio
```

## Kết quả trung gian

Hai ca dưới đây dùng bản đọc của người thật và đều được giữ ngoài bộ tra cứu. Trường `diagnostics` hiển thị sáu thành phần đầu của mỗi vector đã chuẩn hóa. Điểm cosine được tính trên toàn bộ vector. [JSON lần chạy](dataset/librispeech-long/audio_search_evaluation.json)

| Giá trị | Camille, chương 12 | Omnilingual, phần 4 |
|---|---|---|
| Âm thanh sau chuẩn hóa | 32,79 giây, mono 16 kHz | 33,14 giây, mono 16 kHz |
| Số đoạn văn bản cho BGE | 1 | 1 |
| Số cửa sổ giọng cho ECAPA-TDNN | 5 × 6 giây | 5 × 6 giây |
| BGE (384 chiều), sáu thành phần đầu | `[0.019301, 0.003235, 0.006085, 0.033794, -0.01009, -0.030391]` | `[-0.00859, 0.077406, 0.044738, 0.033097, 0.015771, 0.004432]` |
| ECAPA-TDNN (192 chiều), sáu thành phần đầu | `[0.063784, 0.042179, -0.006212, -0.003939, -0.068931, -0.014421]` | `[0.024283, 0.000744, 0.042187, -0.025653, -0.001878, -0.179952]` |
| Chuẩn L2 của hai vector | 1,000000 / 1,000000 | 1,000000 / 1,000000 |
| Thời gian API | 12,88 giây | 9,19 giây |

### Ca nội dung đã có

[camille-known.wav](demo/camille-known.wav) là đoạn Sophia Choi đọc trong *Camille*. Whisper nhận dạng phần mở đầu “After all, the presence of M. Dujee and Margaret's box was the most natural thing in the world.” Các đoạn khác trong chương 12 đã có trong bộ tra cứu.

| Hạng | Tệp gần về nội dung | Cosine | Tệp gần về giọng | Cosine |
|---:|---|---:|---|---:|
| 1 | `3997-180294-0002` | 0,850434 | `3997-180297-0001` · Sophia Choi | 0,827719 |
| 2 | `3997-180297-0000` | 0,818741 | `3997-180294-0000` · Sophia Choi | 0,802352 |
| 3 | `3997-180297-0001` | 0,817344 | `3997-182399-0001` · Sophia Choi | 0,800022 |

Kết quả nội dung đứng đầu thuộc đúng chương 12. Cả ba kết quả giọng là Sophia Choi. Hai kết quả giọng thuộc chương khác với truy vấn.

### Ca nội dung mới

[omnilingual-novel.wav](demo/omnilingual-novel.wav) là đoạn Mark Nelson đọc về việc thành lập hội khảo cổ Sao Hỏa. Whisper nhận dạng “The organization of a society of Martian archaeology, with Anthony Latimer, PhD, the logical candidate for the chair.” Kho tra cứu thiếu sách *Omnilingual* và hai cụm chủ đề đã dùng để đối chiếu.

| Hạng | Tệp gần về nội dung | Cosine | Tệp gần về giọng | Cosine |
|---:|---|---:|---|---:|
| 1 | `8463-294828-0000` | 0,672818 | `251-137823-0000` · Mark Nelson | 0,775288 |
| 2 | `6128-63244-0000` | 0,663990 | `251-118436-0001` · Mark Nelson | 0,758245 |
| 3 | `6128-63244-0001` | 0,659884 | `251-137823-0001` · Mark Nelson | 0,755911 |

Ba tệp nhánh nội dung là những tệp gần nhất theo cosine trong kho. Cả ba tệp nhánh giọng giữ đúng người đọc Mark Nelson ở chương khác. [Kịch bản và tệp demo](../demo/README.md) · [Đánh giá các ca thử](EVALUATION.md)
