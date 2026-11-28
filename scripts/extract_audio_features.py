"""Extract file-level content, speaker and acoustic features for imported audio."""

import argparse
import os
import re
from pathlib import Path

import librosa
import numpy as np
import torch
import torchaudio
import parselmouth
from parselmouth.praat import call
from sqlalchemy import create_engine, text
from speechbrain.inference.speaker import EncoderClassifier


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))
SPEAKER_MODEL = os.getenv("SPEAKER_MODEL", "speechbrain/spkrec-ecapa-voxceleb")
MODEL_DIR = DATASET_ROOT / "models" / "spkrec-ecapa-voxceleb"
SAMPLE_RATE = 16000
WINDOW_SECONDS = 6
WINDOW_COUNT = 5


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audio_features (
  audio_id BIGINT PRIMARY KEY REFERENCES audio_files(id) ON DELETE CASCADE,
  content_embedding VECTOR(384) NOT NULL,
  speaker_embedding VECTOR(192),
  mfcc_mean VECTOR(13),
  pitch_mean_hz DOUBLE PRECISION,
  pitch_std_hz DOUBLE PRECISION,
  rms_energy DOUBLE PRECISION,
  spectral_centroid_hz DOUBLE PRECISION,
  speaking_rate_wpm DOUBLE PRECISION,
  analyzed_seconds DOUBLE PRECISION,
  formant_f1_hz DOUBLE PRECISION,
  formant_f2_hz DOUBLE PRECISION,
  formant_f3_hz DOUBLE PRECISION,
  formant_f4_hz DOUBLE PRECISION,
  jitter_pct DOUBLE PRECISION,
  shimmer_pct DOUBLE PRECISION,
  hnr_db DOUBLE PRECISION,
  zcr_mean DOUBLE PRECISION,
  spectral_rolloff_hz DOUBLE PRECISION,
  spectral_bandwidth_hz DOUBLE PRECISION,
  spectral_contrast VECTOR(7),
  chroma_mean VECTOR(12),
  speaker_model TEXT,
  extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audio_features_content_hnsw
  ON audio_features USING hnsw (content_embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_audio_features_speaker_hnsw
  ON audio_features USING hnsw (speaker_embedding vector_cosine_ops);
"""


def normalize(vector):
    vector = np.asarray(vector, dtype=np.float32)
    magnitude = np.linalg.norm(vector)
    return vector / magnitude if magnitude else vector


def parse_vector(value):
    return np.fromstring(value.strip("[]"), sep=",", dtype=np.float32)


def select_windows(waveform, sample_rate):
    window_size = WINDOW_SECONDS * sample_rate
    total = waveform.shape[-1]
    if total <= window_size:
        return [torch.nn.functional.pad(waveform, (0, window_size - total))]

    starts = np.linspace(0, total - window_size, WINDOW_COUNT, dtype=int)
    windows = [waveform[:, start : start + window_size] for start in starts]
    energetic = [window for window in windows if window.square().mean().item() > 1e-6]
    return energetic or windows


def extract_voice_quality_parsemouth(sampled, sample_rate):
    """Trích đặc trưng voice quality bằng Praat (Parselmouth).

    Trả về:
      - 4 formant đầu (F1, F2, F3, F4) tính bằng Hz
      - jitter_local (%) — độ rung tần số
      - shimmer_local (%) — độ rung biên độ
      - hnr_mean (dB) — tỉ số hài/ồn trung bình

    Các bước Praat:
      1. Tạo Sound object từ numpy array
      2. Lấy Pitch (cho jitter)
      4. Lấy Harmonicity (cho HNR)
      5. Lấc Formant (cho F1..F4)
      6. Tạo PointProcess từ Sound + Pitch (cho jitter/shimmer)
    """
    snd = parselmouth.Sound(sampled, sampling_frequency=sample_rate)

    # Formant: lấy 5 formant đầu, max 5500 Hz (tiếng nói nam-nữ)
    try:
        formant = call(snd, "To Formant (burg)", 0.0, 5, 5000, 0.025, 50.0)
        f_values = []
        for i in range(1, 5):  # F1, F2, F3, F4
            try:
                mean_f = call(formant, "Get mean", i, 0.0, 0.0, "hertz")
                f_values.append(float(mean_f))
            except Exception:
                f_values.append(None)
    except Exception:
        f_values = [None, None, None, None]

    # Pitch object (cần cho PointProcess) — lấy toàn file để có nhiều chu kỳ
    pitch_obj = None
    try:
        pitch_obj = call(snd, "To Pitch", 0.0, 75.0, 500.0)  # max F0 lên 500 Hz để bao trọn giọng nữ
    except Exception:
        pitch_obj = None

    # PointProcess từ Sound + Pitch (an toàn hơn từ riêng Sound)
    point_process = None
    if pitch_obj is not None:
        try:
            # dùng min/max pitch rộng (60-500 Hz) để khớp với mọi giọng
            point_process = call([snd, pitch_obj], "To PointProcess (periodic, cc)", 60.0, 500.0)
        except Exception:
            point_process = None

    # Jitter local (%) — dùng librosa pyin thay vì Praat (ổn định hơn trên audio có silence)
    # Công thức: jitter = std(diff(pitch_periods)) / mean(pitch_periods)
    jitter_pct = None
    try:
        import librosa
        f0, voiced_flag, voiced_prob = librosa.pyin(
            sampled,
            fmin=75.0,
            fmax=500.0,
            sr=sample_rate,
            frame_length=2048,
            hop_length=512,
        )
        if f0 is not None:
            voiced_f0 = f0[~np.isnan(f0)]
            if voiced_f0.size > 3:
                # pitch periods in seconds
                periods = 1.0 / voiced_f0
                diff_periods = np.abs(np.diff(periods))
                mean_period = periods.mean()
                if mean_period > 0:
                    jitter = diff_periods.mean() / mean_period
                    if jitter == jitter and jitter > 0:  # NaN check
                        jitter_pct = float(jitter) * 100.0
    except Exception:
        jitter_pct = None

    # Shimmer local (%) — dao động biên độ giữa các chu kỳ
    shimmer_pct = None
    try:
        import librosa
        # Tính envelope amplitude theo pitch period
        amplitude_envelope = np.abs(sampled)
        if sample_rate <= 0:
            raise ValueError("invalid sr")
        # Lấy peak amplitude trong mỗi ~10ms frame
        frame_len = int(0.01 * sample_rate)
        n_frames = len(amplitude_envelope) // frame_len
        if n_frames > 3:
            frames = amplitude_envelope[: n_frames * frame_len].reshape(n_frames, frame_len)
            peaks = frames.max(axis=1)
            diff_peaks = np.abs(np.diff(peaks))
            mean_peak = peaks.mean()
            if mean_peak > 0:
                shimmer = diff_peaks.mean() / mean_peak
                if shimmer == shimmer and shimmer > 0:
                    shimmer_pct = float(shimmer) * 100.0
    except Exception:
        shimmer_pct = None

    # HNR mean (dB) — dùng cross-correlation method
    hnr_db = None
    try:
        harmonicity = call(snd, "To Harmonicity (cc)", 0.01, 75.0, 0.1, 1.0)
        hnr = call(harmonicity, "Get mean", 0.0, 0.0)
        if hnr is not None:
            hnr_db = float(hnr)
    except Exception:
        hnr_db = None

    return {
        "formant_f1_hz": f_values[0],
        "formant_f2_hz": f_values[1],
        "formant_f3_hz": f_values[2],
        "formant_f4_hz": f_values[3],
        "jitter_pct": jitter_pct,
        "shimmer_pct": shimmer_pct,
        "hnr_db": hnr_db,
    }


def extract_signal_features(path, classifier):
    waveform, sample_rate = torchaudio.load(path)
    waveform = waveform.mean(dim=0, keepdim=True)
    if sample_rate != SAMPLE_RATE:
        waveform = torchaudio.functional.resample(waveform, sample_rate, SAMPLE_RATE)
        sample_rate = SAMPLE_RATE

    windows = select_windows(waveform, sample_rate)
    with torch.inference_mode():
        batch = torch.cat(windows, dim=0)
        embeddings = classifier.encode_batch(batch).squeeze(1).cpu().numpy()

    sampled = torch.cat(windows, dim=1).squeeze().numpy()

    # --- 8 đặc trưng acoustic gốc (giữ nguyên) ---
    mfcc = librosa.feature.mfcc(y=sampled, sr=sample_rate, n_mfcc=13).mean(axis=1)
    rms = float(librosa.feature.rms(y=sampled).mean())
    centroid = float(librosa.feature.spectral_centroid(y=sampled, sr=sample_rate).mean())
    pitches = librosa.yin(sampled, fmin=65, fmax=400, sr=sample_rate)
    pitches = pitches[np.isfinite(pitches)]

    # --- 8 đặc trưng mở rộng (librosa) ---
    # 4. Zero-crossing rate
    zcr = float(librosa.feature.zero_crossing_rate(y=sampled).mean())

    # 5. Spectral rolloff (tần số mà dưới đó tích lũy 85% năng lượng)
    rolloff = float(librosa.feature.spectral_rolloff(y=sampled, sr=sample_rate, roll_percent=0.85).mean())

    # 6. Spectral bandwidth (độ rộng phổ)
    bandwidth = float(librosa.feature.spectral_bandwidth(y=sampled, sr=sample_rate).mean())

    # 7. Spectral contrast (7 dải tần)
    contrast = librosa.feature.spectral_contrast(y=sampled, sr=sample_rate, n_bands=6).mean(axis=1)
    contrast = np.asarray(contrast, dtype=np.float32)

    # 8. Chroma (12 nốt nhạc)
    chroma = librosa.feature.chroma_stft(y=sampled, sr=sample_rate, n_chroma=12).mean(axis=1)
    chroma = np.asarray(chroma, dtype=np.float32)

    # --- 7 đặc trưng voice quality (Praat Parselmouth) ---
    # Dùng FULL waveform (không phải 30s concat) để Praat có đủ chu kỳ cho jitter/shimmer
    full_audio = waveform.squeeze().numpy()
    # Cap ở 30s — jitter/shimmer cần ≥ ~50 chu kỳ, với giọng ~150Hz chỉ cần ~7s
    # 30s đảm bảo robust ngay cả khi có nhiều silence; vừa đủ nhanh
    max_len = 30 * sample_rate
    if full_audio.size > max_len:
        full_audio = full_audio[:max_len]
    voice_quality = extract_voice_quality_parsemouth(full_audio, sample_rate)

    return {
        "speaker_embedding": normalize(embeddings.mean(axis=0)),
        "mfcc_mean": mfcc.astype(np.float32),
        "pitch_mean_hz": float(pitches.mean()) if pitches.size else None,
        "pitch_std_hz": float(pitches.std()) if pitches.size else None,
        "rms_energy": rms,
        "spectral_centroid_hz": centroid,
        "analyzed_seconds": len(sampled) / sample_rate,
        # Mở rộng:
        "zcr_mean": zcr,
        "spectral_rolloff_hz": rolloff,
        "spectral_bandwidth_hz": bandwidth,
        "spectral_contrast": contrast,
        "chroma_mean": chroma,
        **voice_quality,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="Maximum number of pending files")
    parser.add_argument("--force", action="store_true", help="Recompute existing rows")
    args = parser.parse_args()

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(DATABASE_URL)
    with engine.begin() as connection:
        for statement in filter(str.strip, SCHEMA_SQL.split(";")):
            connection.execute(text(statement))

    classifier = EncoderClassifier.from_hparams(
        source=SPEAKER_MODEL,
        savedir=str(MODEL_DIR),
        run_opts={"device": "cpu"},
    )

    where = "" if args.force else "WHERE f.speaker_embedding IS NULL"
    limit = "LIMIT :limit" if args.limit else ""
    with engine.connect() as connection:
        files = connection.execute(
            text(
                f"""
                SELECT a.id, a.external_id, a.relative_path, a.duration_seconds,
                  (SELECT avg(s.embedding)::text FROM transcript_segments s
                   WHERE s.audio_id = a.id) content_embedding,
                  (SELECT string_agg(s.transcript, ' ') FROM transcript_segments s
                   WHERE s.audio_id = a.id) transcript
                FROM audio_files a
                LEFT JOIN audio_features f ON f.audio_id = a.id
                {where}
                ORDER BY a.id
                {limit}
                """
            ),
            {"limit": args.limit} if args.limit else {},
        ).mappings().all()

    completed = 0
    for number, item in enumerate(files, 1):
        path = DATASET_ROOT / item["relative_path"]
        try:
            features = extract_signal_features(path, classifier)
            content_embedding = normalize(parse_vector(item["content_embedding"]))
            word_count = len(re.findall(r"\b[A-Za-z]+(?:'[A-Za-z]+)?\b", item["transcript"]))
            speaking_rate = word_count / (item["duration_seconds"] / 60)

            with engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO audio_features (
                          audio_id, content_embedding, speaker_embedding, mfcc_mean,
                          pitch_mean_hz, pitch_std_hz, rms_energy,
                          spectral_centroid_hz, speaking_rate_wpm, analyzed_seconds,
                          formant_f1_hz, formant_f2_hz, formant_f3_hz, formant_f4_hz,
                          jitter_pct, shimmer_pct, hnr_db, zcr_mean,
                          spectral_rolloff_hz, spectral_bandwidth_hz,
                          spectral_contrast, chroma_mean,
                          speaker_model, extracted_at
                        ) VALUES (
                          :audio_id, :content_embedding, :speaker_embedding, :mfcc_mean,
                          :pitch_mean_hz, :pitch_std_hz, :rms_energy,
                          :spectral_centroid_hz, :speaking_rate_wpm, :analyzed_seconds,
                          :formant_f1_hz, :formant_f2_hz, :formant_f3_hz, :formant_f4_hz,
                          :jitter_pct, :shimmer_pct, :hnr_db, :zcr_mean,
                          :spectral_rolloff_hz, :spectral_bandwidth_hz,
                          :spectral_contrast, :chroma_mean,
                          :speaker_model, NOW()
                        )
                        ON CONFLICT (audio_id) DO UPDATE SET
                          content_embedding = EXCLUDED.content_embedding,
                          speaker_embedding = EXCLUDED.speaker_embedding,
                          mfcc_mean = EXCLUDED.mfcc_mean,
                          pitch_mean_hz = EXCLUDED.pitch_mean_hz,
                          pitch_std_hz = EXCLUDED.pitch_std_hz,
                          rms_energy = EXCLUDED.rms_energy,
                          spectral_centroid_hz = EXCLUDED.spectral_centroid_hz,
                          speaking_rate_wpm = EXCLUDED.speaking_rate_wpm,
                          analyzed_seconds = EXCLUDED.analyzed_seconds,
                          formant_f1_hz = EXCLUDED.formant_f1_hz,
                          formant_f2_hz = EXCLUDED.formant_f2_hz,
                          formant_f3_hz = EXCLUDED.formant_f3_hz,
                          formant_f4_hz = EXCLUDED.formant_f4_hz,
                          jitter_pct = EXCLUDED.jitter_pct,
                          shimmer_pct = EXCLUDED.shimmer_pct,
                          hnr_db = EXCLUDED.hnr_db,
                          zcr_mean = EXCLUDED.zcr_mean,
                          spectral_rolloff_hz = EXCLUDED.spectral_rolloff_hz,
                          spectral_bandwidth_hz = EXCLUDED.spectral_bandwidth_hz,
                          spectral_contrast = EXCLUDED.spectral_contrast,
                          chroma_mean = EXCLUDED.chroma_mean,
                          speaker_model = EXCLUDED.speaker_model,
                          extracted_at = NOW()
                        """
                    ),
                    {
                        "audio_id": item["id"],
                        "content_embedding": str(content_embedding.tolist()),
                        "speaker_embedding": str(features["speaker_embedding"].tolist()),
                        "mfcc_mean": str(features["mfcc_mean"].tolist()),
                        "pitch_mean_hz": features["pitch_mean_hz"],
                        "pitch_std_hz": features["pitch_std_hz"],
                        "rms_energy": features["rms_energy"],
                        "spectral_centroid_hz": features["spectral_centroid_hz"],
                        "speaking_rate_wpm": speaking_rate,
                        "analyzed_seconds": features["analyzed_seconds"],
                        "formant_f1_hz": features["formant_f1_hz"],
                        "formant_f2_hz": features["formant_f2_hz"],
                        "formant_f3_hz": features["formant_f3_hz"],
                        "formant_f4_hz": features["formant_f4_hz"],
                        "jitter_pct": features["jitter_pct"],
                        "shimmer_pct": features["shimmer_pct"],
                        "hnr_db": features["hnr_db"],
                        "zcr_mean": features["zcr_mean"],
                        "spectral_rolloff_hz": features["spectral_rolloff_hz"],
                        "spectral_bandwidth_hz": features["spectral_bandwidth_hz"],
                        "spectral_contrast": str(features["spectral_contrast"].tolist()),
                        "chroma_mean": str(features["chroma_mean"].tolist()),
                        "speaker_model": SPEAKER_MODEL,
                    },
                )
            completed += 1
            print(f"[{number}/{len(files)}] {item['external_id']}: saved", flush=True)
        except Exception as error:
            print(f"[{number}/{len(files)}] {item['external_id']}: ERROR {error}", flush=True)

    print(f"Completed {completed}/{len(files)} pending files", flush=True)
    if completed != len(files):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
