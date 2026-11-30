"""
guitar_tuner/core/reading.py
============================
Turning a detected frequency into a tuning reading relative to the closest string.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence

from .notes import cents_between
from .tuning import GuitarString

IN_TUNE_CENTS = 5.0
METER_RANGE_CENTS = 50.0


class Direction(Enum):
    IN_TUNE = "in tune"
    TUNE_UP = "tune up"
    TUNE_DOWN = "tune down"


@dataclass(frozen=True)
class TuningReading:
    """Detected pitch relative to its target string. ``cents`` < 0 means flat."""
    string: GuitarString
    detected_hz: float
    cents: float
    in_tune_cents: float = IN_TUNE_CENTS

    @property
    def target_hz(self) -> float:
        return self.string.frequency_hz

    @property
    def label(self) -> str:
        return self.string.label

    @property
    def offset_hz(self) -> float:
        return self.detected_hz - self.target_hz

    @property
    def in_tune(self) -> bool:
        return abs(self.cents) <= self.in_tune_cents

    @property
    def direction(self) -> Direction:
        if self.in_tune:
            return Direction.IN_TUNE
        return Direction.TUNE_UP if self.cents < 0 else Direction.TUNE_DOWN

    @property
    def is_off_scale(self) -> bool:
        """True when the deviation is beyond the meter's ±50 cent range."""
        return abs(self.cents) > METER_RANGE_CENTS

    @property
    def semitones(self) -> int:
        """Whole semitones between detected and target pitch (always >= 0)."""
        return int(abs(self.cents) // 100)

    @property
    def cents_remainder(self) -> float:
        """Cents left over after the whole semitones (0..100)."""
        return abs(self.cents) - 100 * self.semitones


def format_distance(reading: TuningReading) -> str:
    """'3 semitones + 20 cents', '1 semitone', '70 cents'."""
    parts = []
    if reading.semitones:
        parts.append(f"{reading.semitones} semitone{'s' if reading.semitones != 1 else ''}")
    if round(reading.cents_remainder) or not parts:
        parts.append(f"{reading.cents_remainder:.0f} cents")
    return " + ".join(parts)


def tuning_hint(reading: TuningReading) -> str:
    """Human-readable tuning advice for a reading."""
    if reading.direction is Direction.IN_TUNE:
        return "In tune \u2713"
    up = reading.direction is Direction.TUNE_UP
    if reading.is_off_scale:
        # Far from the target (e.g. below the lowest string): say how far to go
        action = "Too low \u2014 tune UP" if up else "Too high \u2014 tune DOWN"
        return f"{action} {format_distance(reading)}"
    amount = f"{abs(reading.cents):.1f} cents"
    if up:
        return f"Too low \u2014 tune UP ({amount} flat)"
    return f"Too high \u2014 tune DOWN ({amount} sharp)"


class StringMatcher:
    """Matches detected frequencies to the closest string of a tuning."""

    def __init__(self, in_tune_cents: float = IN_TUNE_CENTS):
        self.in_tune_cents = in_tune_cents

    def match(self, detected_hz: Optional[float], strings: Sequence[GuitarString]) -> Optional[TuningReading]:
        if not strings or detected_hz is None or detected_hz <= 0:
            return None
        best = min(strings, key=lambda s: abs(cents_between(detected_hz, s.frequency_hz)))
        return TuningReading(best, detected_hz, cents_between(detected_hz, best.frequency_hz), self.in_tune_cents)
