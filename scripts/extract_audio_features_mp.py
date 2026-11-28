"""Re-extract 14 features with multiprocessing for faster bulk run.

Sử dụng ProcessPoolExecutor để trích đặc trưng nhiều file song song.
Tránh overhead khởi tạo ECAPA-TDNN nhiều lần: mỗi worker tự load model 1 lần.

Số worker mặc định = os.cpu_count() - 1. Test trên máy 4 cores → 3 workers,
giảm thời gian từ ~100 phút xuống ~30-35 phút.

Chạy trong container API:
    docker compose exec -T api python /app/scripts/extract_audio_features_mp.py
"""

import argparse
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import librosa
import numpy as np
import psycopg
import torch
import torchaudio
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
    """Trích voice quality: formant (4), jitter, shimmer, hnr."""
    import parselmouth
    from parselmouth.praat import call

    snd = parselmouth.Sound(sampled, sampling_frequency=sample_rate)

    # Formant
    try:
        formant = call(snd, "To Formant (burg)", 0.0, 5, 5000, 0.025, 50.0)
        f_values = []
        for i in range(1, 5):
            try:
                f_values.append(float(call(formant, "Get mean", i, 0.0, 0.0, "hertz")))
            except Exception:
                f_values.append(None)
    except Exception:
        f_values = [None, None, None, None]

    # HNR
    hnr_db = None
    try:
        harmonicity = call(snd, "To Harmonicity (cc)", 0.01, 75.0, 0.1, 1.0)
        hnr = call(harmonicity, "Get mean", 0.0, 0.0)
        if hnr is not None:
            hnr_db = float(hnr)
    except Exception:
        hnr_db = None

    # Jitter (librosa pyin — ổn định hơn Praat point process)
    jitter_pct = None
    try:
        f0, _, _ = librosa.pyin(
            sampled, fmin=75.0, fmax=500.0,
            sr=sample_rate, frame_length=2048, hop_length=512,
        )
        if f0 is not None:
            voiced_f0 = f0[~np.isnan(f0)]
            if voiced_f0.size > 3:
                periods = 1.0 / voiced_f0
                diff_periods = np.abs(np.diff(periods))
                mean_period = periods.mean()
                if mean_period > 0:
                    jitter = diff_periods.mean() / mean_period
                    if jitter == jitter and jitter > 0:
                        jitter_pct = float(jitter) * 100.0
    except Exception:
        jitter_pct = None

    # Shimmer (librosa — envelope peaks)
    shimmer_pct = None
    try:
        amplitude_envelope = np.abs(sampled)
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

    return {
        "formant_f1_hz": f_values[0],
        "formant_f2_hz": f_values[1],
        "formant_f3_hz": f_values[2],
        "formant_f4_hz": f_values[3],
        "jitter_pct": jitter_pct,
        "shimmer_pct": shimmer_pct,
        "hnr_db": hnr_db,
    }


# Worker init: load model 1 lần per worker
_WORKER_CLASSIFIER = None


def _init_worker():
    global _WORKER_CLASSIFIER
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    _WORKER_CLASSIFIER = EncoderClassifier.from_hparams(
        source=SPEAKER_MODEL,
        savedir=str(MODEL_DIR),
        run_opts={"device": "cpu"},
    )


def process_file(args):
    """Trích 14 đặc trưng cho 1 file. Chạy trong worker process."""
    audio_id, external_id, relative_path, duration_seconds, transcript_text = args
    classifier = _WORKER_CLASSIFIER
    path = DATASET_ROOT / relative_path
    try:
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

        # 8 acoustic (librosa)
        mfcc = librosa.feature.mfcc(y=sampled, sr=sample_rate, n_mfcc=13).mean(axis=1)
        rms = float(librosa.feature.rms(y=sampled).mean())
        centroid = float(librosa.feature.spectral_centroid(y=sampled, sr=sample_rate).mean())
        pitches = librosa.yin(sampled, fmin=65, fmax=400, sr=sample_rate)
        pitches = pitches[np.isfinite(pitches)]
        zcr = float(librosa.feature.zero_crossing_rate(y=sampled).mean())
        rolloff = float(librosa.feature.spectral_rolloff(y=sampled, sr=sample_rate, roll_percent=0.85).mean())
        bandwidth = float(librosa.feature.spectral_bandwidth(y=sampled, sr=sample_rate).mean())
        contrast = librosa.feature.spectral_contrast(y=sampled, sr=sample_rate, n_bands=6).mean(axis=1).astype(np.float32)
        chroma = librosa.feature.chroma_stft(y=sampled, sr=sample_rate, n_chroma=12).mean(axis=1).astype(np.float32)

        # Voice quality (Praat + librosa pyin)
        full_audio = waveform.squeeze().numpy()
        # 10s đầu là đủ cho jitter/shimmer ở giọng 150Hz (~1500 chu kỳ)
        max_len = 10 * sample_rate
        if full_audio.size > max_len:
            full_audio = full_audio[:max_len]
        voice_q = extract_voice_quality_parsemouth(full_audio, sample_rate)

        # Speaking rate
        word_count = len(re.findall(r"\b[A-Za-z]+(?:'[A-Za-z]+)?\b", transcript_text or ""))
        speaking_rate = word_count / (duration_seconds / 60) if duration_seconds > 0 else 0

        features = {
            "audio_id": audio_id,
            "speaker_embedding": normalize(embeddings.mean(axis=0)),
            "mfcc_mean": mfcc.astype(np.float32),
            "pitch_mean_hz": float(pitches.mean()) if pitches.size else None,
            "pitch_std_hz": float(pitches.std()) if pitches.size else None,
            "rms_energy": rms,
            "spectral_centroid_hz": centroid,
            "speaking_rate_wpm": speaking_rate,
            "analyzed_seconds": len(sampled) / sample_rate,
            "zcr_mean": zcr,
            "spectral_rolloff_hz": rolloff,
            "spectral_bandwidth_hz": bandwidth,
            "spectral_contrast": contrast,
            "chroma_mean": chroma,
            **voice_q,
        }
        return external_id, features, None
    except Exception as e:
        return external_id, None, str(e)


def write_to_db(features, speaker_model):
    """Ghi features vào DB bằng psycopg COPY-friendly update."""
    conninfo = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE audio_features SET
                    speaker_embedding = %s,
                    mfcc_mean = %s,
                    pitch_mean_hz = %s,
                    pitch_std_hz = %s,
                    rms_energy = %s,
                    spectral_centroid_hz = %s,
                    speaking_rate_wpm = %s,
                    analyzed_seconds = %s,
                    formant_f1_hz = %s,
                    formant_f2_hz = %s,
                    formant_f3_hz = %s,
                    formant_f4_hz = %s,
                    jitter_pct = %s,
                    shimmer_pct = %s,
                    hnr_db = %s,
                    zcr_mean = %s,
                    spectral_rolloff_hz = %s,
                    spectral_bandwidth_hz = %s,
                    spectral_contrast = %s,
                    chroma_mean = %s,
                    speaker_model = %s,
                    extracted_at = NOW()
                WHERE audio_id = %s
                """,
                (
                    str(features["speaker_embedding"].tolist()),
                    str(features["mfcc_mean"].tolist()),
                    features["pitch_mean_hz"],
                    features["pitch_std_hz"],
                    features["rms_energy"],
                    features["spectral_centroid_hz"],
                    features["speaking_rate_wpm"],
                    features["analyzed_seconds"],
                    features["formant_f1_hz"],
                    features["formant_f2_hz"],
                    features["formant_f3_hz"],
                    features["formant_f4_hz"],
                    features["jitter_pct"],
                    features["shimmer_pct"],
                    features["hnr_db"],
                    features["zcr_mean"],
                    features["spectral_rolloff_hz"],
                    features["spectral_bandwidth_hz"],
                    str(features["spectral_contrast"].tolist()),
                    str(features["chroma_mean"].tolist()),
                    speaker_model,
                    features["audio_id"],
                ),
            )
        conn.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT a.id, a.external_id, a.relative_path, a.duration_seconds,
                  (SELECT string_agg(s.transcript, ' ') FROM transcript_segments s
                   WHERE s.audio_id = a.id) transcript
                FROM audio_files a
                JOIN audio_features f ON f.audio_id = a.id
                ORDER BY a.id
                """
            ),
        ).mappings().all()
    files = [
        (r["id"], r["external_id"], r["relative_path"], r["duration_seconds"], r["transcript"] or "")
        for r in rows
    ]
    if args.limit:
        files = files[: args.limit]
    print(f"[stage] processing {len(files)} files with {args.workers} workers", flush=True)

    completed = errors = 0
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_init_worker) as ex:
        futures = {ex.submit(process_file, f): f for f in files}
        for i, fut in enumerate(as_completed(futures), 1):
            external_id, features, error = fut.result()
            if features is None:
                print(f"[{i}/{len(files)}] {external_id}: ERROR {error}", flush=True)
                errors += 1
                continue
            try:
                write_to_db(features, SPEAKER_MODEL)
                completed += 1
                if i % 10 == 0 or i == len(files):
                    print(f"[{i}/{len(files)}] saved={completed} errors={errors}", flush=True)
            except Exception as e:
                print(f"[{i}/{len(files)}] {external_id}: DB ERROR {e}", flush=True)
                errors += 1

    print(f"[done] saved={completed} errors={errors}", flush=True)
    if errors > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()