"""
guitar_tuner/dsp/spectrum.py
============================
Windowed FFT magnitude spectrum for live visualisation.
"""
from typing import Tuple

import numpy as np


class SpectrumAnalyzer:
    """Hann-windowed magnitude spectrum of the most recent ``n_fft`` samples, normalised to 0..1."""

    def __init__(self, n_fft: int = 4096, min_freq: float = 40.0, max_freq: float = 700.0):
        self.n_fft = n_fft
        self.min_freq = min_freq
        self.max_freq = max_freq
        self._window = np.hanning(n_fft)

    def compute(self, signal: np.ndarray, sample_rate: int) -> Tuple[np.ndarray, np.ndarray]:
        """Return (frequencies, magnitudes) restricted to [min_freq, max_freq]."""
        if len(signal) == 0:
            return np.array([]), np.array([])

        sig = np.asarray(signal, dtype=np.float64)
        sig = sig - np.mean(sig)
        if len(sig) < self.n_fft:
            sig = np.pad(sig, (0, self.n_fft - len(sig)))
        else:
            sig = sig[-self.n_fft:]

        magnitudes = np.abs(np.fft.rfft(sig * self._window))
        freqs = np.fft.rfftfreq(self.n_fft, d=1.0 / sample_rate)

        mask = (freqs >= self.min_freq) & (freqs <= self.max_freq)
        freqs, magnitudes = freqs[mask], magnitudes[mask]
        peak = np.max(magnitudes) if len(magnitudes) else 0.0
        if peak > 1e-6:
            magnitudes = magnitudes / peak
        return freqs, magnitudes
