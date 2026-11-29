# Sơ đồ khối & quy trình hệ thống

## 1. Kiến trúc tổng thể

```mermaid
flowchart TB
    subgraph DataLayer["Khối dữ liệu (PostgreSQL + pgvector)"]
        SP[("speakers")]
        TP[("topics")]
        AF[("audio_files<br/>960 tệp · WAV PCM 16 bit · 16 kHz · mono")]
        CM[("collection_members<br/>570 tệp có chủ đề chính")]
        TS[("transcript_segments<br/>Đoạn văn bản không có mốc thời gian")]
        AFE[("audio_features<br/>content 384d + speaker 192d")]
    end

    subgraph FeatureExt["Khối trích đặc trưng (scripts/)"]
        PREP["prepare_librispeech_long.py<br/>FLAC → WAV · TXT · metadata"]
        IMP["import_librispeech_long.py<br/>Metadata · đoạn văn bản · embedding"]
        EXF["extract_audio_features_fast.py<br/>content 384d + speaker 192d<br/>+ MFCC + pitch + RMS + centroid + WPM"]
        ASGN["curate_librispeech_long.py<br/>Chọn tệp, gán chủ đề và ghi đoạn đại diện"]
    end

    subgraph Backend["Khối backend (FastAPI)"]
        HSTT["/api/search?q=text"]
        HSTA["/api/search-audio (file upload)"]
        HSTATS["/api/stats · /api/topics · /health"]
        HSAUDIO["/api/audio/{id} (byte-range)"]
    end

    subgraph Frontend["Khối frontend (HTML/CSS/JS)"]
        F1["Tìm bằng văn bản (text)"]
        F2["Tìm bằng file âm thanh (audio)"]
    end

    SP --> AF
    TP --> CM
    AF --> TS
    AF --> AFE
    PREP --> IMP
    IMP --> AF
    IMP --> TS
    EXF --> AFE
    AF --> ASGN
    TS --> ASGN
    ASGN --> CM
    CM --> HSTA
    CM --> HSTT
    CM --> HSTATS
    AFE --> HSTA
    TS --> HSTT
    F1 --> HSTT
    F2 --> HSTA
    HSTT --> F1
    HSTA --> F2
    CM --> HSAUDIO
    HSAUDIO --> F1
```

## 2. Quy trình tìm kiếm bằng âm thanh (Yêu cầu 4)

```mermaid
flowchart LR
    A["File âm thanh đầu vào<br/>(.wav/.mp3/.sph/...)"]
    A --> B["Tiền xử lý<br/>Đọc âm thanh và đổi sang mono 16 kHz"]
    B --> C1["Whisper ASR<br/>(base)"]
    B --> C2["ECAPA-TDNN<br/>(SpeechBrain)"]
    C1 --> D1["Chia transcript thành đoạn<br/>BGE-small-en-v1.5 · trung bình vector · 384d"]
    C2 --> D2["Speaker embedding<br/>ECAPA · 192d"]
    D1 --> E1["Cosine vs audio_features.content_embedding"]
    D2 --> E2["Cosine vs audio_features.speaker_embedding"]
    E1 --> F1["Top 3 giống nội dung<br/>sắp xếp giảm dần"]
    E2 --> F2["Top 3 giống giọng nói<br/>sắp xếp giảm dần"]
    F1 --> G["Kết quả trả về"]
    F2 --> G
```

## 3. Pipeline triển khai (lệnh)

| Bước | Mục đích | Lệnh |
|------|---------|------|
| 1 | Chuẩn bị WAV, TXT và manifest | Xem [README.md](../README.md) |
| 2 | Khởi động Postgres và API | `docker compose up --build -d --wait` |
| 3 | Nạp 960 tệp và embedding văn bản | `docker compose exec -T api python -m scripts.import_librispeech_long` |
| 4 | Chọn tệp đủ nội dung và gán chủ đề | `docker compose exec -T api python -m scripts.curate_librispeech_long` |
| 5 | Bổ sung đặc trưng giọng cho bộ tra cứu | `docker compose exec -T api python /app/scripts/extract_audio_features_fast.py` |
| 6 | Kiểm thử hệ thống | `docker compose exec -T api python /app/scripts/system_test.py` |

## 4. Pipeline truy vấn (runtime)

| API | Đầu vào | Đầu ra |
|-----|--------|--------|
| `GET /api/search?q=…&mode=keyword/semantic/hybrid` | Văn bản | Danh sách đoạn transcript có audio + điểm |
| `POST /api/search-audio` (multipart) | Tệp âm thanh, tùy chọn `diagnostics=true` | Ba tệp giống nội dung và ba tệp giống giọng, kèm độ tương đồng. Khi bật tùy chọn, trả thêm kích thước và sáu thành phần đầu của hai vector. |
| `GET /api/audio/{id}` | ID | Tệp WAV (hỗ trợ byte-range 206) |
