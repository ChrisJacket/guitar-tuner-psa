"""
guitar_tuner/audio/synth.py
===========================
Reference tone synthesizers sharing a common interface, plus a name-based registry.
"""
from abc import ABC, abstractmethod
from typing import Dict, List

import numpy as np
from scipy.signal import lfilter

DEFAULT_SAMPLE_RATE = 44100


class Synthesizer(ABC):
    """Generates a mono float32 note of ``duration`` seconds."""

    name: str = ""
    default_duration: float = 1.5

    def __init__(self, duration: float = None):
        self.duration = self.default_duration if duration is None else duration

    @abstractmethod
    def generate(self, freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
        """Return the synthesized samples."""

    def _time_axis(self, sample_rate: int) -> np.ndarray:
        return np.arange(int(sample_rate * self.duration)) / sample_rate

    @staticmethod
    def _normalize(wave: np.ndarray, peak: float) -> np.ndarray:
        max_val = np.max(np.abs(wave)) if len(wave) else 0.0
        return wave / max_val * peak if max_val > 1e-5 else wave

    @staticmethod
    def _fade(wave: np.ndarray, sample_rate: int, attack_s: float = 0.0, release_s: float = 0.0) -> np.ndarray:
        wave = wave.copy()
        attack = min(int(sample_rate * attack_s), len(wave) // 4)
        release = min(int(sample_rate * release_s), len(wave) // 4)
        if attack > 0:
            wave[:attack] *= np.linspace(0, 1, attack)
        if release > 0:
            wave[-release:] *= np.linspace(1, 0, release)
        return wave


class SineSynthesizer(Synthesizer):
    """Pure fundamental with a short attack/release envelope."""
    name = "Sine"
    default_duration = 1.5

    def generate(self, freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
        wave = 0.5 * np.sin(2 * np.pi * freq * self._time_axis(sample_rate))
        return self._fade(wave, sample_rate, attack_s=0.02, release_s=0.1).astype(np.float32)


class HarmonicSynthesizer(Synthesizer):
    """Fundamental plus decaying overtones, approximating an acoustic string."""
    name = "Harmonics"
    default_duration = 1.8

    # (harmonic multiple, amplitude, exponential decay rate)
    PARTIALS = (
        (1.0, 0.50, 1.0),
        (2.0, 0.30, 1.4),
        (3.0, 0.18, 1.9),
        (4.0, 0.10, 2.5),
        (5.0, 0.05, 3.2),
        (6.0, 0.02, 4.0),
    )

    def generate(self, freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
        t = self._time_axis(sample_rate)
        wave = np.zeros_like(t)
        for multiple, amp, decay in self.PARTIALS:
            f_h = freq * multiple
            if f_h < sample_rate / 2.0:
                wave += amp * np.sin(2 * np.pi * f_h * t) * np.exp(-decay * t)
        wave = self._normalize(wave, 0.6)
        return self._fade(wave, sample_rate, release_s=0.05).astype(np.float32)


class KarplusStrongSynthesizer(Synthesizer):
    """
    Karplus-Strong plucked string, tuned with sub-sample accuracy.

    The feedback loop is: integer delay z^-N, a two-point averaging low-pass (0.5 sample delay)
    and a first-order allpass providing the remaining fractional delay, so the total loop delay
    equals sample_rate / freq exactly at the fundamental.
    """
    name = "Plucked String"
    default_duration = 2.0
    decay_factor = 0.994      # loss per trip around the loop
    MIN_ALLPASS_DELAY = 0.1   # keep the allpass delay in its well-behaved range [0.1, 1.1)
    DIRECT_FILTER_MAX_DELAY = 150

    def __init__(self, duration: float = None, rng: np.random.Generator = None):
        super().__init__(duration)
        self._rng = rng or np.random.default_rng()

    @staticmethod
    def allpass_coefficient(delay: float, omega: float) -> float:
        """Allpass C giving exactly ``delay`` samples of phase delay at angular frequency ``omega``."""
        return float(np.sin(omega * (1.0 - delay) / 2.0) / np.sin(omega * (1.0 + delay) / 2.0))

    def generate(self, freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
        period = sample_rate / freq
        n_delay = int(np.floor(period - 0.5 - self.MIN_ALLPASS_DELAY))
        if n_delay < 2:
            return HarmonicSynthesizer(self.duration).generate(freq, sample_rate)

        frac = period - 0.5 - n_delay
        c = self.allpass_coefficient(frac, 2.0 * np.pi * freq / sample_rate)

        total = int(sample_rate * self.duration)
        excitation = np.zeros(total)
        burst = self._rng.uniform(-1.0, 1.0, min(n_delay, total))
        excitation[:len(burst)] = burst - np.mean(burst)

        if n_delay <= self.DIRECT_FILTER_MAX_DELAY:
            out = self._render_direct(excitation, n_delay, c)
        else:
            out = self._render_blocks(excitation, n_delay, c)
        out = self._normalize(out, 0.65)
        return self._fade(out, sample_rate, release_s=0.05).astype(np.float32)

    def _render_direct(self, excitation: np.ndarray, n_delay: int, c: float) -> np.ndarray:
        """Whole loop as one IIR filter: cheap when the delay (filter order) is short."""
        g = 0.5 * self.decay_factor
        # Y/X = (1 + C z^-1) / [(1 + C z^-1) - g (1 + z^-1)(C + z^-1) z^-N]
        a = np.zeros(n_delay + 3)
        a[0], a[1] = 1.0, c
        a[n_delay] -= g * c
        a[n_delay + 1] -= g * (1.0 + c)
        a[n_delay + 2] -= g
        return lfilter([1.0, c], a, excitation)

    def _render_blocks(self, excitation: np.ndarray, n_delay: int, c: float) -> np.ndarray:
        """
        y[n] = x[n] + decay * allpass(0.5 * (y[n-N] + y[n-N-1])). Each block of N samples depends
        only on earlier blocks, so long delays run block-wise with the allpass state carried over.
        """
        ap_b, ap_a = np.array([c, 1.0]), np.array([1.0, c])
        total = len(excitation)
        history = n_delay + 1
        y = np.zeros(history + total)
        zi = np.zeros(1)
        for start in range(0, total, n_delay):
            length = min(n_delay, total - start)
            pos = history + start
            delayed = y[pos - n_delay:pos - n_delay + length]
            delayed_prev = y[pos - n_delay - 1:pos - n_delay - 1 + length]
            filtered, zi = lfilter(ap_b, ap_a, 0.5 * (delayed + delayed_prev), zi=zi)
            y[pos:pos + length] = excitation[start:start + length] + self.decay_factor * filtered
        return y[history:]


_REGISTRY: Dict[str, type] = {
    cls.name: cls for cls in (HarmonicSynthesizer, SineSynthesizer, KarplusStrongSynthesizer)
}


def synthesizer_names() -> List[str]:
    return list(_REGISTRY)


def get_synthesizer(name: str) -> Synthesizer:
    """Instantiate a synthesizer by display name (defaults to Harmonics for unknown names)."""
    return _REGISTRY.get(name, HarmonicSynthesizer)()
