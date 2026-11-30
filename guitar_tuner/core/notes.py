"""
guitar_tuner/core/notes.py
==========================
Note names, MIDI numbers, cents arithmetic and the A4 pitch reference.
"""
import math
import re
from dataclasses import dataclass, field
from typing import Optional, Tuple

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

_PITCH_CLASS_ALIASES = {
    "C": 0, "B#": 0,
    "C#": 1, "DB": 1,
    "D": 2,
    "D#": 3, "EB": 3,
    "E": 4, "FB": 4,
    "F": 5, "E#": 5,
    "F#": 6, "GB": 6,
    "G": 7,
    "G#": 8, "AB": 8,
    "A": 9,
    "A#": 10, "BB": 10,
    "B": 11, "CB": 11,
}

_TOKEN_RE = re.compile(r"^([A-Ga-g])([#bB]?)(-?\d+)?$")

DEFAULT_A4_HZ = 440.0
MIN_A4_HZ = 415.0
MAX_A4_HZ = 466.0
A4_MIDI = 69


def clamp_a4(a4_hz: float) -> float:
    """Limit an A4 reference to the supported range (about a semitone either side of 440 Hz)."""
    return min(MAX_A4_HZ, max(MIN_A4_HZ, float(a4_hz)))


def cents_between(frequency_hz: float, reference_hz: float) -> float:
    """Pitch distance in cents: 1200 * log2(frequency / reference). 0 for invalid input."""
    if frequency_hz <= 0 or reference_hz <= 0:
        return 0.0
    return 1200.0 * math.log2(frequency_hz / reference_hz)


def parse_note_token(token: str) -> Tuple[str, Optional[int]]:
    """Parse 'E', 'f#', 'Eb', 'C#4' into (canonical spelling, octave or None)."""
    m = _TOKEN_RE.match(token.strip())
    if not m:
        raise ValueError(f"Invalid note token: {token!r}")
    letter, accidental, octave = m.groups()
    accidental = "b" if accidental in ("b", "B") else accidental
    return letter.upper() + accidental, (int(octave) if octave is not None else None)


def pitch_class_of(name: str) -> int:
    key = name.upper()
    if key not in _PITCH_CLASS_ALIASES:
        raise ValueError(f"Unknown note name: {name!r}")
    return _PITCH_CLASS_ALIASES[key]


@dataclass(frozen=True, order=True)
class Note:
    """A note identified by its MIDI number. ``spelling`` keeps the user's accidental (e.g. 'Eb')."""
    midi: int
    spelling: Optional[str] = field(default=None, compare=False)

    @classmethod
    def from_pitch_class(cls, pitch_class: int, octave: int, spelling: Optional[str] = None) -> "Note":
        return cls(12 * (octave + 1) + pitch_class, spelling)

    @classmethod
    def parse(cls, token: str, default_octave: Optional[int] = None) -> "Note":
        """Parse a note with octave ('E2'); ``default_octave`` is used when the token has none."""
        name, octave = parse_note_token(token)
        if octave is None:
            if default_octave is None:
                raise ValueError(f"Note {token!r} has no octave")
            octave = default_octave
        return cls.from_pitch_class(pitch_class_of(name), octave, name)

    @property
    def pitch_class(self) -> int:
        return self.midi % 12

    @property
    def octave(self) -> int:
        return self.midi // 12 - 1

    @property
    def name(self) -> str:
        return self.spelling or NOTE_NAMES[self.pitch_class]

    @property
    def label(self) -> str:
        return f"{self.name}{self.octave}"

    def transpose(self, semitones: int) -> "Note":
        return Note(self.midi + semitones)

    def __str__(self) -> str:
        return self.label


class PitchReference:
    """Equal-temperament frequency mapping anchored at a configurable A4."""

    def __init__(self, a4_hz: float = DEFAULT_A4_HZ):
        if a4_hz <= 0:
            raise ValueError("A4 reference must be positive")
        self._a4_hz = float(a4_hz)

    @property
    def a4_hz(self) -> float:
        return self._a4_hz

    def frequency(self, note: Note) -> float:
        return self.midi_to_hz(note.midi)

    def midi_to_hz(self, midi: float) -> float:
        return self._a4_hz * 2.0 ** ((midi - A4_MIDI) / 12.0)

    def hz_to_midi(self, frequency_hz: float) -> float:
        return A4_MIDI + 12.0 * math.log2(max(frequency_hz, 1e-6) / self._a4_hz)

    def nearest_note(self, frequency_hz: float) -> Note:
        return Note(int(round(self.hz_to_midi(frequency_hz))))

    def __eq__(self, other) -> bool:
        return isinstance(other, PitchReference) and other._a4_hz == self._a4_hz

    def __hash__(self) -> int:
        return hash(self._a4_hz)

    def __repr__(self) -> str:
        return f"PitchReference(a4_hz={self._a4_hz})"
