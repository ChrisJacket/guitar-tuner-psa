"""
guitar_tuner/core/hold.py
=========================
Keeps the last tuning reading on screen briefly after the note stops, then expires it.
"""
from typing import Optional

from .reading import TuningReading


class ReadingHold:
    """
    ``update`` returns the reading that should be displayed: a fresh reading, the held previous
    one while within ``hold_seconds`` of it, or None once the hold has expired.
    """

    def __init__(self, hold_seconds: float = 1.2):
        self.hold_seconds = hold_seconds
        self._reading: Optional[TuningReading] = None
        self._timestamp = 0.0

    def update(self, reading: Optional[TuningReading], now: float) -> Optional[TuningReading]:
        if reading is not None:
            self._reading, self._timestamp = reading, now
        elif self._reading is not None and now - self._timestamp >= self.hold_seconds:
            self._reading = None
        return self._reading

    @property
    def current(self) -> Optional[TuningReading]:
        return self._reading

    def reset(self) -> None:
        self._reading = None
