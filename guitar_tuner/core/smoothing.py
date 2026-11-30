"""
guitar_tuner/core/smoothing.py
==============================
Stabilises successive pitch estimates so the tuner needle moves smoothly.
"""
import statistics
from collections import deque
from typing import Deque, Optional

from .notes import cents_between


class PitchSmoother:
    """
    Median of the last ``window`` pitches (rejects isolated outliers) followed by exponential
    smoothing in the cents domain. A jump larger than ``reset_cents`` that persists for
    ``confirm_frames`` consecutive frames is treated as a new note and adopted immediately,
    so the display does not lag behind a fresh pluck.
    """

    def __init__(self, window: int = 5, alpha: float = 0.35, reset_cents: float = 50.0, confirm_frames: int = 2):
        if window < 1 or not 0 < alpha <= 1 or confirm_frames < 1:
            raise ValueError("Invalid smoothing parameters")
        self.alpha = alpha
        self.reset_cents = reset_cents
        self.confirm_frames = confirm_frames
        self._history: Deque[float] = deque(maxlen=window)
        self._smoothed: Optional[float] = None
        self._jump_frames = 0

    @property
    def value(self) -> Optional[float]:
        return self._smoothed

    def reset(self) -> None:
        self._history.clear()
        self._smoothed = None
        self._jump_frames = 0

    def update(self, frequency_hz: Optional[float]) -> Optional[float]:
        """Feed one pitch estimate (None = no pitch this frame) and return the smoothed pitch."""
        if frequency_hz is None or frequency_hz <= 0:
            return None
        if self._smoothed is None:
            return self._restart(frequency_hz)

        if abs(cents_between(frequency_hz, self._smoothed)) > self.reset_cents:
            self._jump_frames += 1
            if self._jump_frames >= self.confirm_frames:
                return self._restart(frequency_hz)
            return self._smoothed  # possibly a one-frame glitch: ignore it for now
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
