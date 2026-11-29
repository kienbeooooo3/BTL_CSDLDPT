# Kế Hoạch Thực Hiện Báo Cáo 2 — Nhóm 25

**Môn học:** Cơ sở dữ liệu đa phương tiện  
**Đề tài:** Xây dựng hệ CSDL lưu trữ và tìm kiếm âm thanh theo nội dung  
**Phạm vi:** Yêu cầu 3 và Yêu cầu 4 (nối tiếp từ Báo cáo 1)  
**Hình thức phân công:** 3 thành viên theo 2 nhánh chuyên môn (Giọng nói / Nội dung) và 1 đầu mối (CSDL, Tích hợp & Tổng hợp)

---

## 1. Cấu Trúc Đề Xuất Cho Báo Cáo 2

> **Nguyên tắc trình bày:** Không lặp lại phần lý thuyết đã nêu ở Báo cáo 1 (mô tả tập dữ liệu `LibriSpeech-Long` 960 tệp, định nghĩa từng thuộc tính giọng nói/nội dung). Chỉ dẫn chiếu ngắn gọn khi cần và tập trung vào **công cụ thực thi, số liệu trích rút thực tế, thiết kế CSDL, sơ đồ hệ thống, kết quả trung gian và đánh giá**.

### PHẦN 3. TRÍCH RÚT ĐẶC TRƯNG VÀ XÂY DỰNG CƠ SỞ DỮ LIỆU (Yêu cầu 3)

1. **3.1. Tổng quan công cụ và môi trường thực thi**
   - Công cụ/thư viện cho nhánh giọng nói (trích rút thanh quản, ống cộng hưởng, năng lượng, nhịp điệu, nhãn suy luận).
   - Công cụ/mô hình cho nhánh nội dung (mô hình ASR chuyển giọng nói thành văn bản, tiền xử lý NLP, trích rút từ khóa, chủ đề, thực thể, tóm tắt, mô hình tạo vector embedding ngữ nghĩa).
   - Quy ước tham số cố định (tần số lấy mẫu 16 kHz, phiên bản mô hình ASR/embedding, quy tắc xử lý giá trị thiếu và chuẩn hoá) để đảm bảo đồng nhất giữa lúc lập chỉ mục (index) và lúc truy vấn (query).
2. **3.2. Quy trình trích rút và kết quả thống kê trên tập dữ liệu**
   - Quy trình trích rút hàng loạt cho 960 tệp âm thanh (sinh `audio_id`, chạy song song nhánh giọng nói và nhánh nội dung, kiểm tra hợp lệ).
   - Kết quả trích rút nhánh giọng nói: số tệp trích rút thành công/lỗi, tỷ lệ giá trị thiếu được bù bằng trung vị, bộ tham số chuẩn hoá ($\mu, \sigma$, trung vị tập index), thống kê thời gian xử lý.
   - Kết quả trích rút nhánh nội dung: tỷ lệ nhận dạng ASR thành công, độ dài bản chép lời trung bình, số lượng từ khóa/chủ đề/thực thể, kích thước vector embedding, thời gian xử lý.
3. **3.3. Thiết kế và cài đặt Cơ sở dữ liệu**
   - Mô hình dữ liệu và sơ đồ quan hệ (ERD): bảng quản lý metadata tệp âm thanh (`audio_id`, đường dẫn, thời lượng, thông số kỹ thuật), bảng đặc trưng giọng nói, bảng đặc trưng nội dung, bảng lưu tham số chuẩn hoá/phiên bản mô hình và bảng ghi nhận lịch sử truy vấn (nếu cần).
   - Nguyên tắc thiết kế: tách biệt vector đặc trưng giọng nói và vector embedding nội dung, liên kết qua khóa `audio_id`, đánh chỉ mục (index) để tối ưu tốc độ tìm kiếm.
   - Minh hoạ dữ liệu thực tế đã nạp vào CSDL (ảnh chụp cấu trúc bảng và một số bản ghi mẫu).

---

### PHẦN 4. HỆ THỐNG TÌM KIẾM ÂM THANH THEO NỘI DUNG VÀ GIỌNG NÓI (Yêu cầu 4)

1. **4.1. Sơ đồ khối và quy trình thực hiện hệ thống (Yêu cầu 4a)**
   - **Sơ đồ khối tổng thể** gồm 2 pha:
     - *Pha ngoại tuyến (Offline / Indexing)*: 960 tệp âm thanh $\rightarrow$ trích rút đặc trưng giọng nói & nội dung $\rightarrow$ chuẩn hoá $\rightarrow$ lưu vào CSDL.
     - *Pha trực tuyến (Online / Query)*: Tệp âm thanh đầu vào mới $\rightarrow$ đưa đồng thời qua 2 nhánh:
       - **Nhánh giọng nói:** trích rút đặc trưng âm học $\rightarrow$ bù thiếu & chuẩn hoá z-score bằng $\mu, \sigma$ của tập index (cắt ngưỡng $\pm 3\sigma$) $\rightarrow$ tính độ tương đồng Cosine $\rightarrow$ xếp thứ tự giảm dần $\rightarrow$ **Top 3 tệp có giọng nói giống nhất**.
       - **Nhánh nội dung:** nhận dạng ASR $\rightarrow$ tiền xử lý văn bản $\rightarrow$ tạo vector embedding (cùng mô hình với tập index) $\rightarrow$ tính độ tương đồng Cosine $\rightarrow$ xếp thứ tự giảm dần $\rightarrow$ **Top 3 tệp có nội dung giống nhất**.
   - **Quy trình xử lý chi tiết từng bước:** Từ lúc tiếp nhận tệp đầu vào mới (kể cả tệp có nội dung đã có hoặc chưa có trong dữ liệu) đến khi xuất đủ 2 danh sách kết quả xếp hạng giảm dần.

2. **4.2. Kết quả trung gian của quá trình tìm kiếm (Yêu cầu 4b)**
   - Trình bày tối thiểu **2 kịch bản truy vấn đại diện**:
     - *Kịch bản 1:* Tệp âm thanh đầu vào có **nội dung đã có** trong bộ dữ liệu (ví dụ cùng chủ đề hoặc cùng người nói).
     - *Kịch bản 2:* Tệp âm thanh đầu vào có **nội dung chưa có** trong bộ dữ liệu.
   - Với mỗi kịch bản, thể hiện đầy đủ các kết quả trung gian:
     - Thông tin tệp đầu vào (thời lượng, định dạng, bản chép lời ASR sinh ra).
     - Giá trị đặc trưng nhánh giọng nói của query: bảng mẫu giá trị thô và giá trị sau chuẩn hoá z-score (nhóm thanh quản, ống cộng hưởng, nhịp điệu).
     - Giá trị đặc trưng nhánh nội dung của query: bản chép lời, từ khóa trích rút, chủ đề dự đoán, thực thể, mẫu thành phần vector embedding.
     - Bảng điểm độ tương đồng Cosine trung gian với các ứng viên trong CSDL và **Top 3 kết quả đầu ra** cho mỗi nhánh (kèm `audio_id`, tên tệp, thông tin người nói/chủ đề, điểm tương đồng giảm dần).

3. **4.3. Đánh giá kết quả đạt được (Yêu cầu 4c)**
   - **Đánh giá định lượng:**
     - Độ chính xác tìm kiếm giọng nói (ví dụ: Precision@3 / Top-1 / Top-3 theo nhãn người nói tham chiếu).
     - Độ chính xác tìm kiếm nội dung (ví dụ: Precision@3 theo chủ đề/chương tham chiếu; đánh giá chất lượng ASR trên tập mẫu bằng WER/CER nếu có).
     - Hiệu năng thời gian: thời gian trích rút cho 1 tệp mới (giọng nói vs nội dung) và thời gian truy vấn CSDL.
   - **Đánh giá định tính và phân tích hạn chế:**
     - Phân tích trường hợp tìm kiếm tốt và trường hợp còn nhầm lẫn (nguyên nhân từ chất lượng âm thanh, độ dài đoạn nói, lỗi ASR hay độ phân tách giọng).
     - So sánh hành vi hệ thống giữa nội dung đã có và nội dung chưa có trong CSDL.
     - Đề xuất hướng cải thiện (làm tiền đề cho buổi Demo).

---

## 2. Phân Chia Công Việc Cho 3 Thành Viên

- **Thành viên 1:** Lê Đức Anh
- **Thành viên 2:** Trần Duy Hiếu
- **Thành viên 3:** Hoàng Trung Kiên

### Thành viên 1 (Lê Đức Anh) — Phụ trách nhánh Giọng nói (Trọn gói từ trích rút đến tìm kiếm & đánh giá giọng nói)
- **Mục tiêu:** Làm chủ toàn bộ phần đặc trưng âm học, chuẩn hoá và tìm kiếm Top 3 giọng nói giống nhất.
- **Công việc kỹ thuật:**
  1. Hoàn thiện chương trình trích rút toàn bộ nhóm thuộc tính giọng nói cho 960 tệp.
  2. Tính và lưu lại bộ tham số thống kê của tập index (trung vị từng cột, trung bình $\mu$, độ lệch chuẩn $\sigma$) để dùng cố định cho bước truy vấn.
  3. Xuất dữ liệu đặc trưng giọng nói của 960 tệp theo đúng định dạng thống nhất để nạp vào CSDL.
  4. Xây dựng module tìm kiếm giọng nói cho 1 tệp âm thanh đầu vào mới: trả về đầy đủ giá trị đặc trưng thô, giá trị sau z-score, danh sách điểm tương đồng Cosine và Top 3 tệp giống nhất.
  5. Chạy đánh giá định lượng nhánh giọng nói trên bộ truy vấn kiểm thử (Precision@3 theo người nói, thời gian xử lý, phân tích ca đúng/sai).
- **Phần viết trong Báo cáo 2:**
  - Mục 3.1 & 3.2 (phần công cụ, quy trình và thống kê trích rút giọng nói).
  - Mục 4.2 (kết quả trung gian nhánh giọng nói cho các kịch bản).
  - Mục 4.3 (đánh giá kết quả tìm kiếm giọng nói).

---

### Thành viên 2 (Trần Duy Hiếu) — Phụ trách nhánh Nội dung (Trọn gói từ ASR/NLP đến tìm kiếm & đánh giá nội dung)
- **Mục tiêu:** Làm chủ toàn bộ phần nhận dạng tiếng nói, trích rút ngữ nghĩa và tìm kiếm Top 3 nội dung giống nhất.
- **Công việc kỹ thuật:**
  1. Hoàn thiện chương trình chạy ASR và trích rút bộ thuộc tính nội dung (văn bản, từ khóa, chủ đề, thực thể, tóm tắt, vector embedding) cho 960 tệp.
  2. Lưu lại thông tin mô hình (tên mô hình, phiên bản, cấu hình chia đoạn nếu văn bản dài) để đảm bảo tính tái lập.
  3. Xuất dữ liệu đặc trưng nội dung của 960 tệp theo đúng định dạng thống nhất để nạp vào CSDL.
  4. Xây dựng module tìm kiếm nội dung cho 1 tệp âm thanh đầu vào mới: trả về bản chép lời ASR, từ khóa/chủ đề trích rút, mẫu vector embedding, điểm tương đồng Cosine và Top 3 tệp giống nhất.
  5. Chạy đánh giá định lượng nhánh nội dung trên bộ truy vấn kiểm thử (Precision@3 theo chủ đề/chương, kiểm tra chất lượng ASR mẫu, thời gian xử lý, phân tích ca đúng/sai).
- **Phần viết trong Báo cáo 2:**
  - Mục 3.1 & 3.2 (phần công cụ, quy trình và thống kê trích rút nội dung).
  - Mục 4.2 (kết quả trung gian nhánh nội dung cho các kịch bản).
  - Mục 4.3 (đánh giá kết quả tìm kiếm nội dung).

---

### Thành viên 3 (Hoàng Trung Kiên) — Phụ trách CSDL, Tích hợp hệ thống & Tổng hợp Báo cáo 2
- **Mục tiêu:** Thiết kế và vận hành CSDL chung, ghép 2 nhánh thành hệ thống tìm kiếm thống nhất, chuẩn bị bộ test chung và hoàn thiện tài liệu nộp.
- **Công việc kỹ thuật:**
  1. Thiết kế lược đồ CSDL quản trị toàn bộ đặc trưng của 960 tệp (bảng metadata, bảng đặc trưng giọng nói, bảng đặc trưng nội dung, đánh chỉ mục và ràng buộc khóa `audio_id`).
  2. Viết script nạp dữ liệu đầu ra từ Thành viên 1 và Thành viên 2 vào CSDL; kiểm tra đủ số lượng 960 bản ghi và không lỗi liên kết.
  3. Xây dựng luồng tích hợp: nhận 1 tệp âm thanh truy vấn $\rightarrow$ gọi đồng thời module giọng nói và module nội dung $\rightarrow$ tổng hợp kết quả gồm 3 tệp nội dung + 3 tệp giọng nói xếp hạng giảm dần (sẵn sàng làm lõi cho buổi Demo).
  4. Chuẩn bị **bộ tệp truy vấn kiểm thử chung** (gồm cả tệp nội dung đã có và tệp nội dung chưa có) gửi Thành viên 1 và Thành viên 2 cùng chạy để đảm bảo số liệu đánh giá đồng nhất.
- **Phần viết trong Báo cáo 2:**
  - Mục 3.3 (Thiết kế ERD, cài đặt CSDL, chỉ mục và minh hoạ dữ liệu đã nạp).
  - Mục 4.1 (Vẽ sơ đồ khối hệ thống và trình bày quy trình thực hiện Yêu cầu 4a).
  - Mục 4.2 & 4.3 (Ghép số liệu trung gian 2 nhánh trên cùng bộ test, viết phần đánh giá tổng thể hệ thống, rà soát thuật ngữ thống nhất với Báo cáo 1 và định dạng file Word hoàn chỉnh).

---

## 3. Quy Ước Giao Tiếp Chung (Bắt Buộc Chốt Trước Khi Làm)

Để 3 người chạy song song mà không phải đợi nhau hay sửa lại code khi ghép, cả nhóm cần thống nhất 3 điểm sau ngay từ đầu:

1. **Mã định danh chung (`audio_id`)**
   - Cả 3 thành viên dùng cùng một danh sách `audio_id` ánh xạ tới 960 tệp âm thanh gốc. Mọi bảng đặc trưng giọng nói và nội dung đều phải gắn đúng `audio_id` này.
2. **Định dạng dữ liệu bàn giao vào CSDL**
   - Thành viên 3 ban hành cấu trúc bảng/cột chuẩn trước; Thành viên 1 và Thành viên 2 xuất kết quả trích rút khớp đúng tên cột và kiểu dữ liệu đó để nạp thẳng vào CSDL.
3. **Định dạng đầu ra của 2 module tìm kiếm**
   - Mỗi module tìm kiếm (`giọng nói` / `nội dung`) khi nhận 1 đường dẫn tệp âm thanh cần trả về cấu trúc dữ liệu chuẩn gồm 3 phần:
     - `intermediate`: các giá trị trung gian (đặc trưng thô, đặc trưng chuẩn hoá / bản chép lời, từ khóa, chủ đề).
     - `scores`: danh sách các ứng viên và điểm tương đồng Cosine tương ứng.
     - `top3`: danh sách đúng 3 phần tử có điểm cao nhất xếp giảm dần (`audio_id`, tên tệp, thông tin mô tả, điểm tương đồng).

---

## 4. Lộ Trình Phối Hợp 3 Giai Đoạn

1. **Giai đoạn 1 — Chốt chuẩn & Khởi tạo song song:**
   - Thành viên 3 chốt `audio_id`, cấu trúc CSDL và bộ tệp query mẫu.
   - Thành viên 1 & Thành viên 2 chạy trích rút hàng loạt trên 960 tệp; đồng thời Thành viên 3 dựng CSDL bằng dữ liệu mẫu và vẽ trước sơ đồ khối.
2. **Giai đoạn 2 — Nạp CSDL & Ghép hệ thống tìm kiếm:**
   - Thành viên 1 & Thành viên 2 bàn giao dữ liệu trích rút cho Thành viên 3 nạp vào CSDL.
   - Hoàn thiện 2 module tìm kiếm và ghép vào luồng tổng hợp của Thành viên 3.
3. **Giai đoạn 3 — Chạy thực nghiệm, Đánh giá & Hoàn thiện Báo cáo 2:**
   - Cả 2 nhánh chạy trên cùng bộ tệp query chung của Thành viên 3 để lấy kết quả trung gian (4b) và bảng đánh giá (4c).
   - Thành viên 3 tổng hợp toàn bộ nội dung từ 3 người, rà soát tính nhất quán với Báo cáo 1 và xuất bản Báo cáo 2.
