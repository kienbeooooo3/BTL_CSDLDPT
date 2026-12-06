"""Voice feature extraction & z-score normalization skeleton.

Owner: Thành viên 1 (Lê Đức Anh)
Reference:
  - Báo cáo 1 (Phần 2 & Mục 2.8)
  - scripts/voice_attributes.py (cách trích xuất 5 nhóm đặc trưng âm học)
"""

from __future__ import annotations

from pathlib import Path
import subprocess
from typing import Any
import math
import numpy as np
import wave
from numpy.lib.stride_tricks import sliding_window_view
from collections import defaultdict
from scipy.fft import dct, irfft, next_fast_len, rfft
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks

SAMPLE_RATE = 16_000
HOP = 160
PITCH_FRAME = 640
SPECTRAL_FRAME = 400
FFT_SIZE = 512
REFERENCE_HZ = 55
BATCH_SIZE = 1024
FORMANT_BANDS = ((200, 1100), (700, 2600), (1600, 3800), (2600, 4800))
EXTRACTOR_VERSION = 1  # Matches the currently stored acoustic attributes.

VECTOR_FIELDS: tuple[str, ...] = (
    # Nhóm Thanh quản (17)
    "f0_mean_hz", "f0_median_hz", "f0_std_hz", "f0_min_hz", "f0_max_hz",
    "f0_mean_st", "f0_std_st", "f0_range_st", "f0_slope_st_per_s",
    "jitter_local", "jitter_rap", "jitter_ppq5",
    "shimmer_local", "shimmer_apq3", "shimmer_apq11", "hnr_db", "voiced_ratio",
    # Nhóm Ống cộng hưởng (64)
    *(f"formant_f{i}_{stat}" for i in range(1, 5) for stat in ("mean_hz", "std_hz", "found")),
    "formant_dispersion_hz",
    *(f"mfcc_{i}_{stat}" for i in range(13) for stat in ("mean", "std")),
    *(f"dmfcc_{i}_std" for i in range(13)),
    *(f"{feature}_{stat}" for feature in ("centroid", "bandwidth", "rolloff", "flatness", "slope")
      for stat in ("mean", "std")),
    "ltas_alpha_ratio_db", "ltas_tilt_db_per_khz",
    # Nhóm Nhịp điệu (14)
    "syllable_count", "syllable_rate", "articulation_rate",
    "pause_count", "pause_mean_ms", "pause_max_ms", "pause_total_ratio",
    "phonation_ratio", "silence_ratio", "vocalic_ratio_pct",
    "delta_v", "delta_c", "npvi", "rms_dynamic_db",
)

VOICE_FIELDS: tuple[str, ...] = (
    *VECTOR_FIELDS,
    # Nhóm Năng lượng (3)
    "rms_mean", "rms_std", "rms_voiced_db",
    # Nhóm Nhãn suy luận (4) + phụ trợ (1)
    "gender_est", "voice_register", "gender_conf", "intonation_st", "n_cycles",
)

class AudioDurationError(ValueError):
    """Raised when an audio clip is shorter than the minimum required duration."""


def _decode_mono_16k_ffmpeg(path: Path) -> np.ndarray:
    proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "pipe:1",
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    if not proc.stdout:
        raise ValueError(f"ffmpeg produced no audio samples for {path}")
    return np.frombuffer(proc.stdout, dtype="<i2").astype(np.float32) / 32768


def _decode_mono_16k_torchaudio(path: Path) -> np.ndarray:
    import torch
    import torchaudio

    waveform, sample_rate = torchaudio.load(str(path))
    if waveform.shape[0] > 1:
        waveform = waveform.mean(dim=0, keepdim=True)
    if sample_rate != SAMPLE_RATE:
        waveform = torchaudio.functional.resample(waveform, sample_rate, SAMPLE_RATE)
    samples = torch.clamp(waveform.squeeze(0), -1.0, 1.0).cpu().numpy()
    return np.asarray(samples, dtype=np.float32)


def _read_pcm(path: Path) -> np.ndarray:
    try:
        with wave.open(str(path), "rb") as wav:
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (SAMPLE_RATE, 1, 2):
                return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
    except wave.Error:
        pass

    try:
        return _decode_mono_16k_ffmpeg(path)
    except FileNotFoundError:
        return _decode_mono_16k_torchaudio(path)
    except subprocess.SubprocessError as exc:
        try:
            return _decode_mono_16k_torchaudio(path)
        except Exception as fallback_exc:
            raise ValueError(f"Could not convert audio to 16 kHz mono PCM: {exc}") from fallback_exc

def _frame_view(signal: np.ndarray, size: int) -> np.ndarray:
    padded = np.pad(signal, (size // 2, size // 2 - 1))
    return sliding_window_view(padded, size)[::HOP]

def _spans(mask: np.ndarray) -> np.ndarray:
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)

def _linear_slope(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    centered = x - x.mean()
    return (y @ centered) / np.dot(centered, centered)

def _autocorrelation(frames: np.ndarray, max_lag: int) -> np.ndarray:
    size = next_fast_len(frames.shape[1] + max_lag)
    spectrum = rfft(frames, n=size, axis=1)
    return irfft(np.abs(spectrum) ** 2, n=size, axis=1)[:, :max_lag + 1]

def _normalized_acf(frames: np.ndarray, low: int, high: int) -> np.ndarray:
    frames = frames - frames.mean(axis=1, keepdims=True)
    size = frames.shape[1]
    lags = np.arange(low - 1, high + 2)
    prefix = np.pad(np.cumsum(frames ** 2, axis=1, dtype=np.float64), ((0, 0), (1, 0)))
    energy = np.sqrt(prefix[:, size - lags] * np.maximum(prefix[:, -1:] - prefix[:, lags], 0))
    corr = _autocorrelation(frames, high + 1)[:, low - 1:high + 2]
    return np.clip(np.divide(corr, energy, out=np.zeros_like(corr), where=energy > 1e-12), -1, 1)

def _estimate_periods(frames: np.ndarray, low: int, high: int) -> tuple[np.ndarray, np.ndarray]:
    corr = _normalized_acf(frames, low, high)
    left, center, right = corr[:, :-2], corr[:, 1:-1], corr[:, 2:]
    peaks = (center >= left) & (center > right)
    maximum = np.where(peaks, center, -1).max(axis=1, keepdims=True)
    selected = peaks & (center >= np.maximum(0.35, 0.85 * maximum))
    peaks_index = selected.argmax(axis=1)
    rows = np.arange(len(frames))
    best = center[rows, peaks_index]
    previous = left[rows, peaks_index]
    following = right[rows, peaks_index]
    curvature = 2 * (previous - 2 * best + following)
    offset = np.divide(previous - following, curvature, out=np.zeros_like(best), where=curvature != 0)
    valid = selected.any(axis=1)
    return np.where(valid, low + peaks_index + np.clip(offset, -0.5, 0.5), np.nan), np.where(valid, best, np.nan)

def _pitch_track(signal: np.ndarray, active: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    frames = _frame_view(signal, PITCH_FRAME)
    period = np.full(len(frames), np.nan)
    strength = period.copy()
    indexes = np.flatnonzero(active)
    for start in range(0, len(indexes), BATCH_SIZE):
        block = indexes[start:start + BATCH_SIZE]
        period[block], strength[block] = _estimate_periods(frames[block], 40, 267)
    return SAMPLE_RATE / period, strength

def _perturbation(signal: np.ndarray, f0: np.ndarray, voiced: np.ndarray, result: dict[str, Any]) -> None:
    groups = defaultdict(list)
    for start, stop in _spans(voiced):
        if stop - start < 5:
            continue
        step = int(round(SAMPLE_RATE / np.median(f0[start:stop])))
        left = max(0, start * HOP - HOP // 2)
        right = min(len(signal), stop * HOP - HOP // 2)
        starts = np.arange(left, right - 2 * step + 1, step)
        if starts.size:
            groups[step].append(starts)

    counts = defaultdict(int)
    deviation = defaultdict(float)
    all_periods = all_amplitudes = 0.0
    for step, runs in groups.items():
        frames = sliding_window_view(signal, 2 * step)
        starts = np.concatenate(runs)
        periods = []
        amplitudes = []
        for index in range(0, len(starts), BATCH_SIZE):
            batch = frames[starts[index:index + BATCH_SIZE]]
            estimated, _ = _estimate_periods(batch, round(0.7 * step), round(1.4 * step))
            periods.extend(estimated)
            amplitudes.extend(np.ptp(batch, axis=1))
        boundaries = np.cumsum([len(run) for run in runs])[:-1]
        for times, peaks in zip(np.split(periods, boundaries), np.split(amplitudes, boundaries), strict=True):
            for begin, end in _spans(np.isfinite(times) & (peaks > 0)):
                times_run, peaks_run = times[begin:end], peaks[begin:end]
                result["n_cycles"] += len(times_run)
                all_periods += times_run.sum()
                all_amplitudes += peaks_run.sum()
                for prefix, values, sizes in (("jitter", times_run, (2, 3, 5)), ("shimmer", peaks_run, (2, 3, 11))):
                    for size in sizes:
                        if len(values) < size:
                            continue
                        windows = sliding_window_view(values, size)
                        differences = (
                            windows[:, 0] - windows[:, 1]
                            if size == 2
                            else windows[:, size // 2] - windows.mean(axis=1)
                        )
                        deviation[prefix, size] += np.abs(differences).sum()
                        counts[prefix, size] += len(differences)

    means = {"jitter": all_periods, "shimmer": all_amplitudes}
    for name, prefix, size in (
        ("jitter_local", "jitter", 2), ("jitter_rap", "jitter", 3), ("jitter_ppq5", "jitter", 5),
        ("shimmer_local", "shimmer", 2), ("shimmer_apq3", "shimmer", 3), ("shimmer_apq11", "shimmer", 11),
    ):
        count = counts[prefix, size]
        if count and means[prefix] > 0:
            result[name] = 100 * deviation[prefix, size] * result["n_cycles"] / (count * means[prefix])

def _lpc_roots(frames: np.ndarray) -> np.ndarray:
    order = 14
    corr = _autocorrelation(frames, order).astype(np.float64)
    corr /= np.maximum(corr[:, :1], 1e-12)
    error = np.ones(len(frames))
    coefs = np.zeros((len(frames), order))
    for index in range(order):
        reflection = -(corr[:, index + 1] + (coefs[:, :index] * corr[:, index:0:-1]).sum(axis=1)) / error
        reflection = np.clip(reflection, -0.999, 0.999)
        coefs[:, :index] += reflection[:, None] * coefs[:, :index][:, ::-1]
        coefs[:, index] = reflection
        error = np.maximum(error * (1 - reflection**2), 1e-12)
    companion = np.zeros((len(frames), order, order))
    companion[:, 0, :] = -coefs
    diagonal = np.arange(order - 1)
    companion[:, diagonal + 1, diagonal] = 1
    return np.linalg.eigvals(companion)


def _formant_attributes(signal: np.ndarray, voiced: np.ndarray, result: dict[str, Any]) -> None:
    indexes = np.flatnonzero(voiced)[::4]
    if not indexes.size:
        return
    emphasized = np.r_[signal[0], signal[1:] - 0.97 * signal[:-1]]
    frames = _frame_view(emphasized, SPECTRAL_FRAME)
    window = np.hamming(SPECTRAL_FRAME).astype(np.float32)
    found = []
    for start in range(0, len(indexes), BATCH_SIZE):
        roots = _lpc_roots(frames[indexes[start:start + BATCH_SIZE]] * window)
        freq = np.angle(roots) * SAMPLE_RATE / (2 * np.pi)
        bandwidth = -SAMPLE_RATE / np.pi * np.log(np.maximum(np.abs(roots), 1e-12))
        freq = np.where((bandwidth >= 0) & (bandwidth <= 350), freq, np.inf)
        lower_bound = np.zeros((len(roots), 1))
        columns = []
        for lower, upper in FORMANT_BANDS:
            valid = (freq >= np.maximum(lower, lower_bound)) & (freq <= upper)
            value = np.where(valid, freq, np.inf).min(axis=1, keepdims=True)
            columns.append(np.where(np.isfinite(value), value, np.nan))
            lower_bound = np.where(np.isfinite(value), value + 250, lower_bound)
        found.append(np.concatenate(columns, axis=1))

    formants = np.concatenate(found)
    for index, column in enumerate(formants.T, 1):
        finite = column[np.isfinite(column)]
        result[f"formant_f{index}_found"] = len(finite) / len(column)
        if finite.size:
            result[f"formant_f{index}_mean_hz"] = np.median(finite)
            result[f"formant_f{index}_std_hz"] = finite.std()
    dispersion = formants[:, 1] - formants[:, 0]
    if np.isfinite(dispersion).any():
        result["formant_dispersion_hz"] = np.nanmedian(dispersion)

def _mel_filters(freq: np.ndarray) -> np.ndarray:
    mel_edges = np.linspace(2595 * np.log10(1 + 20 / 700), 2595 * np.log10(1 + 8000 / 700), 28)
    edges = 700 * (10 ** (mel_edges / 2595) - 1)
    centers = edges[1:-1]
    rising = (freq[:, None] - edges[:-2]) / (centers - edges[:-2])
    falling = (edges[2:] - freq[:, None]) / (edges[2:] - centers)
    return np.maximum(np.minimum(rising, falling), 0).astype(np.float32)


def _spectrum_attributes(frames: np.ndarray, result: dict[str, Any]) -> None:
    freq = np.fft.rfftfreq(FFT_SIZE, 1 / SAMPLE_RATE).astype(np.float32)
    bank = _mel_filters(freq)
    window = np.hamming(SPECTRAL_FRAME).astype(np.float32)
    freq_khz = freq / 1000
    centered = freq_khz - freq_khz.mean()
    slope_weights = centered / np.dot(centered, centered)
    mfccs = []
    spectra = defaultdict(list)
    ltas_sum = np.zeros(freq.size)
    for start in range(0, len(frames), BATCH_SIZE):
        batch = frames[start:start + BATCH_SIZE] * window
        power = np.abs(rfft(batch, n=FFT_SIZE, axis=1)) ** 2
        ltas_sum += power.sum(axis=0, dtype=np.float64)
        mel_energy = np.maximum(power @ bank, 1e-12)
        mfccs.append(dct(np.log(mel_energy), type=2, axis=1, norm="ortho")[:, :13])
        total = power.sum(axis=1)
        valid = total > 1e-12
        power, total = power[valid], total[valid]
        if not total.size:
            continue
        centroid = (power @ freq) / total
        second_moment = (power @ freq**2) / total
        spectra["centroid"].append(centroid)
        spectra["bandwidth"].append(np.sqrt(np.maximum(second_moment - centroid**2, 0)))
        spectra["rolloff"].append(freq[(np.cumsum(power, axis=1) >= 0.85 * total[:, None]).argmax(axis=1)])
        log_power = np.log(np.maximum(power, 1e-12))
        spectra["flatness"].append(np.clip(np.exp(log_power.mean(axis=1)) / power.mean(axis=1), 0, 1))
        spectra["slope"].append(log_power @ slope_weights * (10 / np.log(10)))

    coefficients = np.concatenate(mfccs)
    differences = np.diff(coefficients, axis=0)
    for index, (mean, std, diff_std) in enumerate(zip(
        coefficients.mean(axis=0),
        coefficients.std(axis=0),
        differences.std(axis=0),
        strict=True,
    )):
        result[f"mfcc_{index}_mean"] = mean
        result[f"mfcc_{index}_std"] = std
        result[f"dmfcc_{index}_std"] = diff_std
    for feature, arrays in spectra.items():
        values = np.concatenate(arrays)
        result[f"{feature}_mean"] = values.mean()
        result[f"{feature}_std"] = values.std()

    ltas = ltas_sum / len(frames)
    low_energy = ltas[(freq >= 50) & (freq < 1000)].sum()
    high_energy = ltas[(freq >= 1000) & (freq <= 4000)].sum()
    if low_energy > 0 and high_energy > 0:
        result["ltas_alpha_ratio_db"] = 10 * np.log10(high_energy / low_energy)
    if ltas.any():
        band = (freq >= 50) & (freq <= 5000)
        result["ltas_tilt_db_per_khz"] = _linear_slope(freq_khz[band], 10 * np.log10(np.maximum(ltas[band], 1e-12)))

def _rhythm_attributes(
    rms_db: np.ndarray,
    active: np.ndarray,
    voiced: np.ndarray,
    duration: float,
    result: dict[str, Any],
) -> None:
    frames_per_second = SAMPLE_RATE / HOP
    pauses = np.diff(_spans(~active), axis=1).ravel() / frames_per_second
    pauses = pauses[pauses >= 0.2]
    voiced_seconds = min(duration, voiced.sum() / frames_per_second)
    smoothed = uniform_filter1d(rms_db, size=5)
    peaks, _ = find_peaks(smoothed, distance=10, prominence=2)
    syllables = np.count_nonzero(voiced[peaks])
    segments_v = np.diff(_spans(voiced), axis=1).ravel()
    segments_c = np.diff(_spans(active & ~voiced), axis=1).ravel()
    drift = (
        100 * np.mean(np.abs(np.diff(segments_v)) / ((segments_v[1:] + segments_v[:-1]) / 2))
        if len(segments_v) > 1
        else None
    )
    pause_ratio = min(1, pauses.sum() / duration)
    result.update(
        syllable_count=int(syllables),
        syllable_rate=syllables / duration,
        articulation_rate=syllables / voiced_seconds if voiced_seconds else None,
        pause_count=len(pauses),
        pause_mean_ms=1000 * pauses.mean() if pauses.size else None,
        pause_max_ms=1000 * pauses.max() if pauses.size else None,
        pause_total_ratio=pause_ratio,
        phonation_ratio=1 - pause_ratio,
        silence_ratio=(~active).mean(),
        vocalic_ratio_pct=100 * voiced_seconds / duration,
        delta_v=segments_v.std() / segments_v.mean() if segments_v.size else None,
        delta_c=segments_c.std() / segments_c.mean() if segments_c.size else None,
        npvi=drift,
        rms_dynamic_db=np.diff(np.percentile(rms_db, [5, 95]))[0],
    )

def extract_voice_attributes(audio_path: Path) -> dict[str, Any]:
    """Extract all 5 voice attribute groups from a single audio file.
    """

    signal = _read_pcm(audio_path)
    duration = len(signal) / SAMPLE_RATE
    if duration < 10:
        raise AudioDurationError("voice attributes require at least ten seconds")

    result: dict[str, Any] = dict.fromkeys(VOICE_FIELDS)
    result["n_cycles"] = 0

    frames = _frame_view(signal, SPECTRAL_FRAME)
    rms = np.concatenate([
        np.sqrt(np.mean(frames[i:i + BATCH_SIZE] ** 2, axis = 1))
        for i in range(0, len(frames), BATCH_SIZE)
    ])
    rms_db = 20 * np.log10(np.maximum(rms, 1e-7))
    active = (rms_db >= np.percentile(rms_db, 95) - 35) & (rms > 1e-7)

    result["rms_mean"] = float(rms.mean())
    result["rms_std"] = float(rms.std())

    f0, strength = _pitch_track(signal, active)
    voiced = np.isfinite(f0)
    result["voiced_ratio"] = float(voiced.mean())

    if voiced.any():
        pitch = f0[voiced]
        semitones = 12 * np.log2(pitch / REFERENCE_HZ)
        mean = pitch.mean()
        low, high = np.percentile(pitch, [5, 95])
        r = np.clip(strength[voiced], 0.001, 0.999)

        if mean < 145:
            gender, confidence = "M", "high" if mean < 130 else "medium"
        elif mean > 185:
            gender, confidence = "F", "high" if mean > 200 else "medium"
        else:
            gender, confidence = "ambiguous", "low"
        register = ("bass", "baritone", "tenor", "alto", "soprano")[
            np.searchsorted([100, 140, 175, 220], mean, side="right")
        ]

        result.update(
            f0_mean_hz=mean,
            f0_median_hz=np.median(pitch),
            f0_std_hz=pitch.std(),
            f0_min_hz=low,
            f0_max_hz=high,
            f0_mean_st=semitones.mean(),
            f0_std_st=semitones.std(),
            f0_range_st=12 * np.log2(high / low),
            f0_slope_st_per_s=(
                _linear_slope(np.flatnonzero(voiced) * HOP / SAMPLE_RATE, semitones)
                if len(pitch) > 1
                else None
            ),
            hnr_db=10 * np.log10(r / (1 - r)).mean(),
            rms_voiced_db=20 * np.log10(rms[voiced].mean()),
            gender_est=gender,
            gender_conf=confidence,
            voice_register=register,
            intonation_st=semitones.std(),
        )
        _perturbation(signal, f0, voiced, result)
        _formant_attributes(signal, voiced, result)

    _spectrum_attributes(frames, result)
    _rhythm_attributes(rms_db, active, voiced, duration, result)
    return {key: value.item() if isinstance(value, np.generic) else value for key, value in result.items()}

def _to_finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None

def fit_index_stats(feature_rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Compute per-column median, mean (mu), and std (sigma) on the indexed dataset.
    """

    stats: dict[str, dict[str, float]] = {}
    for col in VECTOR_FIELDS:
        values: list[float] = []
        for row in feature_rows:
            num = _to_finite_float(row.get(col))
            if num is not None:
                values.append(num)

        if not values:
            stats[col] = {"median": 0.0, "mean": 0.0, "std": 0.0}
            continue

        arr = np.asanyarray(values, dtype=np.float64)
        stats[col] = {
            "median": float(np.median(arr)),
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
        }

    return stats


def build_voice_vector(
    raw_features: dict[str, Any],
    index_stats: dict[str, dict[str, float]],
) -> list[float]:
    """Impute missing values with index median, apply z-score, and clip to +-3 sigma.
    """

    vector: list[float] = []
    for col in VECTOR_FIELDS:
        col_stats = index_stats[col]
        x = _to_finite_float(raw_features.get(col))
        if x is None:
            x = col_stats["median"]

        std = col_stats["std"]
        z = (x - col_stats["mean"]) / std if std > 0.0 else 0.0
        z = max(-3.0, min(3.0, z))
        vector.append(float(z))

    return vector