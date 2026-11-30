"""
guitar_tuner/dsp/pitch.py
=========================
Fundamental frequency (f0) detection.

YinPitchDetector implements the YIN algorithm (de Cheveigné & Kawahara, 2002) with an
FFT-based difference function, DC offset removal, RMS energy gating and parabolic
interpolation for sub-sample accuracy.
"""
from abc import ABC, abstractmethod
from typing import Optional

import numpy as np

from .utils import compute_rms, parabolic_interpolation


class PitchDetector(ABC):
    """Estimates the fundamental frequency of a mono signal frame."""

    @abstractmethod
    def detect(self, signal: np.ndarray, sample_rate: int) -> Optional[float]:
        """Return the detected f0 in Hz, or None when the frame is silent/unvoiced."""


class YinPitchDetector(PitchDetector):
    def __init__(
        self,
        min_freq: float = 40.0,
        max_freq: float = 1000.0,
        threshold: float = 0.20,
        fallback_threshold: float = 0.45,
        min_rms: float = 0.0005,
    ):
        if not 0 < min_freq < max_freq:
            raise ValueError("Require 0 < min_freq < max_freq")
        self.min_freq = min_freq
        self.max_freq = max_freq
        self.threshold = threshold
        self.fallback_threshold = fallback_threshold
        self.min_rms = min_rms

    def detect(self, signal: np.ndarray, sample_rate: int) -> Optional[float]:
        x = np.asarray(signal, dtype=np.float64)
        if x.ndim > 1:
            x = np.mean(x, axis=1)
        if len(x) == 0:
            return None
        x = x - np.mean(x)

        if compute_rms(x) < self.min_rms:
            return None

        min_period = int(np.floor(sample_rate / self.max_freq))
        max_period = int(np.ceil(sample_rate / self.min_freq))
        if len(x) < 2 * max_period:
            max_period = len(x) // 2
            if max_period <= min_period:
                return None
        w_size = len(x) - max_period

        d_prime = self._cumulative_mean_normalized_difference(x, w_size, max_period)
        tau = self._choose_period(d_prime, min_period, max_period)
        if tau is None:
            return None

        refined_tau, _ = parabolic_interpolation(d_prime, tau)
        if refined_tau <= 0:
            return None
        freq = sample_rate / refined_tau
        return float(freq) if self.min_freq <= freq <= self.max_freq else None

    @staticmethod
    def _cumulative_mean_normalized_difference(x: np.ndarray, w_size: int, max_period: int) -> np.ndarray:
        # d(tau) = sum_j (x[j] - x[j+tau])^2 = E0 + E(tau) - 2 r(tau), with r computed via FFT
        n_fft = 1 << int(np.ceil(np.log2(2 * w_size + max_period)))
        x_part = x[:w_size]
        spectrum_a = np.fft.rfft(x_part, n=n_fft)
        spectrum_b = np.fft.rfft(x[:w_size + max_period], n=n_fft)
        r = np.fft.irfft(spectrum_a.conj() * spectrum_b, n=n_fft)[:max_period + 1]

        cum_x2 = np.concatenate(([0.0], np.cumsum(x ** 2)))
        taus = np.arange(1, max_period + 1)
        energy_shifted = cum_x2[w_size + taus] - cum_x2[taus]
        d = np.zeros(max_period + 1)
        d[1:] = np.maximum(0.0, np.sum(x_part ** 2) + energy_shifted - 2.0 * r[1:])

        d_prime = np.ones_like(d)
        running = np.cumsum(d[1:])
        valid = running > 0
        d_prime[1:][valid] = d[1:][valid] * taus[valid] / running[valid]
        return d_prime

    def _choose_period(self, d_prime: np.ndarray, min_period: int, max_period: int) -> Optional[int]:
        window = d_prime[min_period:max_period]
        if len(window) == 0:
            return None
        below = np.nonzero(window < self.threshold)[0]
        if len(below):
            tau = int(below[0]) + min_period
            # Walk down to the local minimum of the dip
            while tau + 1 < max_period and d_prime[tau + 1] < d_prime[tau]:
                tau += 1
            return tau
        tau = int(np.argmin(window)) + min_period
        return tau if d_prime[tau] < self.fallback_threshold else None
