"""DSP utilities: YIN pitch detection, pitch smoothing, FFT spectrum, and audio file analysis."""
import statistics
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Deque, Optional, Tuple

import numpy as np
import soundfile as sf

from .music import cents_between


def compute_rms(signal: np.ndarray) -> float:
    if len(signal) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(signal, dtype=np.float64))))


def _parabolic_interpolation(array: np.ndarray, x: int) -> float:
    if x <= 0 or x >= len(array) - 1:
        return float(x)
    alpha, beta, gamma = float(array[x - 1]), float(array[x]), float(array[x + 1])
    denom = alpha - 2.0 * beta + gamma
    if abs(denom) < 1e-12:
        return float(x)
    return float(x + 0.5 * (alpha - gamma) / denom)


def detect_pitch(
    signal: np.ndarray,
    sample_rate: int,
    min_freq: float = 40.0,
    max_freq: float = 1000.0,
    threshold: float = 0.20,
    fallback_threshold: float = 0.45,
    min_rms: float = 0.0005,
) -> Optional[float]:
    """Estimate fundamental frequency (Hz) with the YIN algorithm, or None if silent/unvoiced."""
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    if len(x) == 0:
        return None
    x = x - np.mean(x)
    if compute_rms(x) < min_rms:
        return None

    min_period = int(np.floor(sample_rate / max_freq))
    max_period = int(np.ceil(sample_rate / min_freq))
    if len(x) < 2 * max_period:
        max_period = len(x) // 2
        if max_period <= min_period:
            return None
    w_size = len(x) - max_period

    # FFT-based cumulative mean normalized difference function
    n_fft = 1 << int(np.ceil(np.log2(2 * w_size + max_period)))
    x_part = x[:w_size]
    r = np.fft.irfft(
        np.fft.rfft(x_part, n=n_fft).conj() * np.fft.rfft(x[:w_size + max_period], n=n_fft),
        n=n_fft,
    )[:max_period + 1]

    cum_x2 = np.concatenate(([0.0], np.cumsum(x ** 2)))
    taus = np.arange(1, max_period + 1)
    d = np.zeros(max_period + 1)
    d[1:] = np.maximum(0.0, np.sum(x_part ** 2) + (cum_x2[w_size + taus] - cum_x2[taus]) - 2.0 * r[1:])

    d_prime = np.ones_like(d)
    running = np.cumsum(d[1:])
    valid = running > 0
    d_prime[1:][valid] = d[1:][valid] * taus[valid] / running[valid]

    window = d_prime[min_period:max_period]
    if len(window) == 0:
        return None
    below = np.nonzero(window < threshold)[0]
    if len(below):
        tau = int(below[0]) + min_period
        while tau + 1 < max_period and d_prime[tau + 1] < d_prime[tau]:
            tau += 1
    else:
        tau = int(np.argmin(window)) + min_period
        if d_prime[tau] >= fallback_threshold:
            return None

    refined_tau = _parabolic_interpolation(d_prime, tau)
    if refined_tau <= 0:
        return None
    freq = sample_rate / refined_tau
    return float(freq) if min_freq <= freq <= max_freq else None


class PitchSmoother:
    """Median + exponential smoothing in cents, resetting promptly on a confirmed note jump."""

    def __init__(self, window: int = 5, alpha: float = 0.35, reset_cents: float = 50.0, confirm_frames: int = 2):
        self.alpha = alpha
        self.reset_cents = reset_cents
        self.confirm_frames = confirm_frames
        self._history: Deque[float] = deque(maxlen=window)
        self._smoothed: Optional[float] = None
        self._jump_frames = 0

    def reset(self) -> None:
        self._history.clear()
        self._smoothed = None
        self._jump_frames = 0

    def update(self, frequency_hz: Optional[float]) -> Optional[float]:
        if frequency_hz is None or frequency_hz <= 0:
            return None
        if self._smoothed is None:
            return self._restart(frequency_hz)

        if abs(cents_between(frequency_hz, self._smoothed)) > self.reset_cents:
            self._jump_frames += 1
            if self._jump_frames >= self.confirm_frames:
                return self._restart(frequency_hz)
            return self._smoothed
        self._jump_frames = 0

        self._history.append(frequency_hz)
        median = statistics.median(self._history)
        self._smoothed *= 2.0 ** (self.alpha * cents_between(median, self._smoothed) / 1200.0)
        return self._smoothed

    def _restart(self, frequency_hz: float) -> float:
        self._history.clear()
        self._history.append(frequency_hz)
        self._smoothed = frequency_hz
        self._jump_frames = 0
        return frequency_hz


@lru_cache(maxsize=4)
def _hann_window(n_fft: int) -> np.ndarray:
    return np.hanning(n_fft)


def compute_spectrum(
    signal: np.ndarray, sample_rate: int, n_fft: int = 4096, min_freq: float = 40.0, max_freq: float = 700.0
) -> Tuple[np.ndarray, np.ndarray]:
    """Return (frequencies, normalized_magnitudes) restricted to [min_freq, max_freq]."""
    if len(signal) == 0:
        return np.array([]), np.array([])
    sig = np.asarray(signal, dtype=np.float64)
    sig = sig - np.mean(sig)
    sig = np.pad(sig, (0, n_fft - len(sig))) if len(sig) < n_fft else sig[-n_fft:]

    magnitudes = np.abs(np.fft.rfft(sig * _hann_window(n_fft)))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
    mask = (freqs >= min_freq) & (freqs <= max_freq)
    freqs, magnitudes = freqs[mask], magnitudes[mask]
    peak = np.max(magnitudes) if len(magnitudes) else 0.0
    if peak > 1e-6:
        magnitudes = magnitudes / peak
    return freqs, magnitudes


@dataclass(frozen=True)
class FileAnalysisResult:
    times: np.ndarray
    pitches: np.ndarray
    dominant_hz: Optional[float]


def analyze_file(filepath: str, frame_size: int = 4096, hop_size: int = 1024) -> FileAnalysisResult:
    data, sample_rate = sf.read(filepath, dtype="float32")
    if data.ndim > 1:
        data = np.mean(data, axis=1)
    if len(data) < frame_size:
        frame_size = len(data)
        hop_size = max(1, frame_size // 2)

    times, pitches, energies = [], [], []
    if frame_size > 0:
        for start in range(0, len(data) - frame_size + 1, hop_size):
            frame = data[start:start + frame_size]
            pitch = detect_pitch(frame, sample_rate)
            times.append((start + frame_size / 2.0) / sample_rate)
            energies.append(compute_rms(frame))
            pitches.append(np.nan if pitch is None else pitch)

    pitches_arr = np.array(pitches, dtype=np.float64)
    energies_arr = np.array(energies, dtype=np.float64)
    valid = ~np.isnan(pitches_arr)
    dominant_hz: Optional[float] = None
    if np.any(valid):
        vp, ve = pitches_arr[valid], energies_arr[valid]
        if len(ve) > 4:
            loud = ve >= np.percentile(ve, 50)
            if np.any(loud):
                vp = vp[loud]
        dominant_hz = float(np.median(vp))

    return FileAnalysisResult(times=np.array(times, dtype=np.float64), pitches=pitches_arr, dominant_hz=dominant_hz)
