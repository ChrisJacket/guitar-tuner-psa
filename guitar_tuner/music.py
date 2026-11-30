"""Note names, MIDI/frequency math, guitar tunings, and pitch-to-string matching."""
import math
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Sequence, Tuple

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

_PITCH_CLASS_ALIASES = {
    "C": 0, "B#": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3,
    "E": 4, "FB": 4, "F": 5, "E#": 5, "F#": 6, "GB": 6, "G": 7,
    "G#": 8, "AB": 8, "A": 9, "A#": 10, "BB": 10, "B": 11, "CB": 11,
}
_TOKEN_RE = re.compile(r"^([A-Ga-g])([#bB]?)(-?\d+)?$")

DEFAULT_A4_HZ = 440.0
MIN_A4_HZ = 415.0
MAX_A4_HZ = 466.0
A4_MIDI = 69
IN_TUNE_CENTS = 5.0
METER_RANGE_CENTS = 50.0


def clamp_a4(a4_hz: float) -> float:
    return min(MAX_A4_HZ, max(MIN_A4_HZ, float(a4_hz)))


def cents_between(frequency_hz: float, reference_hz: float) -> float:
    if frequency_hz <= 0 or reference_hz <= 0:
        return 0.0
    return 1200.0 * math.log2(frequency_hz / reference_hz)


def midi_to_hz(midi: float, a4_hz: float = DEFAULT_A4_HZ) -> float:
    return float(a4_hz) * 2.0 ** ((midi - A4_MIDI) / 12.0)


def parse_note_token(token: str) -> Tuple[str, Optional[int]]:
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
    midi: int
    spelling: Optional[str] = field(default=None, compare=False)

    @classmethod
    def from_pitch_class(cls, pitch_class: int, octave: int, spelling: Optional[str] = None) -> "Note":
        return cls(12 * (octave + 1) + pitch_class, spelling)

    @classmethod
    def parse(cls, token: str, default_octave: Optional[int] = None) -> "Note":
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

    def __str__(self) -> str:
        return self.label


@dataclass(frozen=True)
class GuitarString:
    index: int
    note: Note
    frequency_hz: float

    @property
    def label(self) -> str:
        return self.note.label


def infer_notes(formula: str) -> List[Note]:
    """Parse 'E A D G B E' or 'D2 A2 D3 G3 B3 E4' into notes ordered low to high."""
    parsed = [parse_note_token(t) for t in formula.split()]
    if not parsed:
        return []
    n_strings = len(parsed)
    notes: List[Note] = []
    prev_midi: Optional[int] = None
    for name, octave in parsed:
        pc = pitch_class_of(name)
        if octave is None:
            if prev_midi is None:
                octave = 1 if (n_strings >= 7 or pc in (9, 10, 11)) else 2
            else:
                octave = (prev_midi - pc) // 12 - 1
                while 12 * (octave + 1) + pc <= prev_midi:
                    octave += 1
        note = Note.from_pitch_class(pc, octave, name)
        notes.append(note)
        prev_midi = note.midi
    return notes


@dataclass(frozen=True)
class TuningId:
    category: str
    name: str

    def __str__(self) -> str:
        return f"{self.name} ({self.category})"


@dataclass(frozen=True)
class Tuning:
    name: str
    category: str
    formula: str
    notes: Tuple[Note, ...]

    @classmethod
    def from_formula(cls, name: str, category: str, formula: str) -> "Tuning":
        notes = infer_notes(formula)
        if not notes:
            raise ValueError("A tuning needs at least one note")
        return cls(name.strip(), category.strip(), " ".join(formula.split()), tuple(notes))

    @property
    def id(self) -> TuningId:
        return TuningId(self.category, self.name)

    def strings(self, a4_hz: float = DEFAULT_A4_HZ) -> List[GuitarString]:
        return [GuitarString(i, n, midi_to_hz(n.midi, a4_hz)) for i, n in enumerate(self.notes)]


class Direction(Enum):
    IN_TUNE = "in tune"
    TUNE_UP = "tune up"
    TUNE_DOWN = "tune down"


@dataclass(frozen=True)
class TuningReading:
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
        return abs(self.cents) > METER_RANGE_CENTS


def tuning_hint(reading: TuningReading) -> str:
    if reading.direction is Direction.IN_TUNE:
        return "In tune \u2713"
    up = reading.direction is Direction.TUNE_UP
    if reading.is_off_scale:
        semis = int(abs(reading.cents) // 100)
        rem = abs(reading.cents) - 100 * semis
        parts = []
        if semis:
            parts.append(f"{semis} semitone{'s' if semis != 1 else ''}")
        if round(rem) or not parts:
            parts.append(f"{rem:.0f} cents")
        action = "Too low \u2014 tune UP" if up else "Too high \u2014 tune DOWN"
        return f"{action} {' + '.join(parts)}"
    amount = f"{abs(reading.cents):.1f} cents"
    return f"Too low \u2014 tune UP ({amount} flat)" if up else f"Too high \u2014 tune DOWN ({amount} sharp)"


def match_string(detected_hz: Optional[float], strings: Sequence[GuitarString]) -> Optional[TuningReading]:
    if not strings or detected_hz is None or detected_hz <= 0:
        return None
    best = min(strings, key=lambda s: abs(cents_between(detected_hz, s.frequency_hz)))
    return TuningReading(best, detected_hz, cents_between(detected_hz, best.frequency_hz))
