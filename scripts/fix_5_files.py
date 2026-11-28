"""Re-process only files where voice-quality columns are NULL."""

import os
import sys
sys.path.insert(0, "/app")
os.environ.setdefault("DATASET_ROOT", "/app/dataset")

from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import librosa
import numpy as np
import psycopg
import torch
import torchaudio
from speechbrain.inference.speaker import EncoderClassifier


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://audio_user:audio_password@db:5432/audio_search",
)
DATASET_ROOT = Path(os.getenv("DATASET_ROOT", "/app/dataset"))
SPEAKER_MODEL = "speechbrain/spkrec-ecapa-voxceleb"
MODEL_DIR = DATASET_ROOT / "models" / "spkrec-ecapa-voxceleb"
SAMPLE_RATE = 16000
WINDOW_SECONDS = 6
WINDOW_COUNT = 5


_WORKER_CLASSIFIER = None


def _init_worker():
    global _WORKER_CLASSIFIER
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    _WORKER_CLASSIFIER = EncoderClassifier.from_hparams(
        source=SPEAKER_MODEL,
        savedir=str(MODEL_DIR),
        run_opts={"device": "cpu"},
    )


def normalize(vector):
    vector = np.asarray(vector, dtype=np.float32)
    magnitude = np.linalg.norm(vector)
    return vector / magnitude if magnitude else vector


def select_windows(waveform, sample_rate):
    window_size = WINDOW_SECONDS * sample_rate
    total = waveform.shape[-1]
    if total <= window_size:
        return [torch.nn.functional.pad(waveform, (0, window_size - total))]
    starts = np.linspace(0, total - window_size, WINDOW_COUNT, dtype=int)
    windows = [waveform[:, start : start + window_size] for start in starts]
    energetic = [window for window in windows if window.square().mean().item() > 1e-6]
    return energetic or windows


def extract_voice_quality(sampled, sample_rate):
    """Trích 7 voice quality đặc trưng."""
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

    # Jitter (librosa pyin)
    jitter_pct = None
    try:
        f0, _, _ = librosa.pyin(
            sampled, fmin=50.0, fmax=600.0,
            sr=sample_rate, frame_length=4096, hop_length=512,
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

    # Shimmer (librosa envelope)
    shimmer_pct = None
    try:
        amplitude_envelope = np.abs(sampled)
        frame_len = int(0.005 * sample_rate)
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


def process_file(audio_id, relative_path):
    """Trích voice quality cho 1 file."""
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

        full_audio = waveform.squeeze().numpy()
        max_len = 10 * sample_rate
        if full_audio.size > max_len:
            full_audio = full_audio[:max_len]
        voice_q = extract_voice_quality(full_audio, sample_rate)

        # Tính lại các đặc trưng librosa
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

        features = {
            "audio_id": audio_id,
            "speaker_embedding": normalize(embeddings.mean(axis=0)),
            "mfcc_mean": mfcc.astype(np.float32),
            "pitch_mean_hz": float(pitches.mean()) if pitches.size else None,
            "pitch_std_hz": float(pitches.std()) if pitches.size else None,
            "rms_energy": rms,
            "spectral_centroid_hz": centroid,
            "analyzed_seconds": len(sampled) / sample_rate,
            "zcr_mean": zcr,
            "spectral_rolloff_hz": rolloff,
            "spectral_bandwidth_hz": bandwidth,
            "spectral_contrast": contrast,
            "chroma_mean": chroma,
            **voice_q,
        }
        return str(audio_id), features, None
    except Exception as e:
        return str(audio_id), None, str(e)


def write_features(features):
    conninfo = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE audio_features SET
                    speaker_embedding = %s, mfcc_mean = %s,
                    pitch_mean_hz = %s, pitch_std_hz = %s,
                    rms_energy = %s, spectral_centroid_hz = %s,
                    analyzed_seconds = %s,
                    formant_f1_hz = %s, formant_f2_hz = %s,
                    formant_f3_hz = %s, formant_f4_hz = %s,
                    jitter_pct = %s, shimmer_pct = %s, hnr_db = %s,
                    zcr_mean = %s,
                    spectral_rolloff_hz = %s, spectral_bandwidth_hz = %s,
                    spectral_contrast = %s, chroma_mean = %s,
                    speaker_model = %s, extracted_at = NOW()
                WHERE audio_id = %s
                """,
                (
                    str(features["speaker_embedding"].tolist()),
                    str(features["mfcc_mean"].tolist()),
                    features["pitch_mean_hz"], features["pitch_std_hz"],
                    features["rms_energy"], features["spectral_centroid_hz"],
                    features["analyzed_seconds"],
                    features["formant_f1_hz"], features["formant_f2_hz"],
                    features["formant_f3_hz"], features["formant_f4_hz"],
                    features["jitter_pct"], features["shimmer_pct"], features["hnr_db"],
                    features["zcr_mean"],
                    features["spectral_rolloff_hz"], features["spectral_bandwidth_hz"],
                    str(features["spectral_contrast"].tolist()),
                    str(features["chroma_mean"].tolist()),
                    SPEAKER_MODEL, features["audio_id"],
                ),
            )
        conn.commit()


def main():
    import psycopg
    conninfo = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, relative_path FROM audio_files WHERE id IN (%s, %s, %s, %s, %s)",
                (512, 523, 677, 777, 881),
            )
            targets = cur.fetchall()
    print(f"[stage] processing {len(targets)} specific files", flush=True)
    with ProcessPoolExecutor(max_workers=5, initializer=_init_worker) as ex:
        futures = {ex.submit(process_file, t[0], t[1]): t for t in targets}
        for fut in as_completed(futures):
            ext_id, f, err = fut.result()
            if f is None:
                print(f"  {ext_id}: ERROR {err}", flush=True)
            else:
                write_features(f)
                print(f"  audio_id={f['audio_id']}: jitter={f['jitter_pct']}, shimmer={f['shimmer_pct']}, hnr={f['hnr_db']}", flush=True)
    print("[done]", flush=True)


if __name__ == "__main__":
    main()