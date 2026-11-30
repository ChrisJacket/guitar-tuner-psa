"""
guitar_tuner/core/tuning.py
===========================
Guitar tunings: parsing tuning formulas ('E A D G B E') into notes with inferred octaves.
"""
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .notes import Note, PitchReference, parse_note_token, pitch_class_of


@dataclass(frozen=True)
class GuitarString:
    """An open string of a tuning, resolved to a frequency under a pitch reference."""
    index: int
    note: Note
    frequency_hz: float

    @property
    def label(self) -> str:
        return self.note.label


def _lowest_string_octave(pitch_class: int, num_strings: int) -> int:
    """
    Octave of the lowest string, anchored around standard guitar registers:
    6-string E2 (A/A#/B in drop tunings sit in octave 1), 7-string B1, 8-string F#1.
    """
    if num_strings >= 7:
        return 1
    return 1 if pitch_class in (9, 10, 11) else 2


def infer_notes(formula: str, num_strings: Optional[int] = None) -> List[Note]:
    """
    Convert a formula like 'E A D G B E' or 'D2 A2 D3 G3 B3 E4' into notes, low to high.
    Missing octaves are inferred so that each string is higher than the previous one.
    """
    parsed = [parse_note_token(t) for t in formula.split()]
    if not parsed:
        return []
    n_strings = num_strings if num_strings is not None else len(parsed)

    notes: List[Note] = []
    prev_midi: Optional[int] = None
    for name, octave in parsed:
        pc = pitch_class_of(name)
        if octave is None:
            if prev_midi is None:
                octave = _lowest_string_octave(pc, n_strings)
            else:
                # Smallest octave placing this string above the previous one
                octave = (prev_midi - pc) // 12 - 1
                while 12 * (octave + 1) + pc <= prev_midi:
                    octave += 1
        note = Note.from_pitch_class(pc, octave, name)
        notes.append(note)
        prev_midi = note.midi
    return notes


@dataclass(frozen=True)
class TuningId:
    """Unique tuning key: names are only unique within a category (e.g. 6- and 7-string 'Drop A')."""
    category: str
    name: str

    def __str__(self) -> str:
        return f"{self.name} ({self.category})"


@dataclass(frozen=True)
class Tuning:
    """A named tuning: an ordered tuple of open-string notes (low to high)."""
    name: str
    category: str
    formula: str
    notes: Tuple[Note, ...]

    @classmethod
    def from_formula(cls, name: str, category: str, formula: str) -> "Tuning":
        """Build a tuning; raises ValueError for empty or unparsable formulas."""
        notes = infer_notes(formula)
        if not notes:
            raise ValueError("A tuning needs at least one note")
        return cls(name.strip(), category.strip(), " ".join(formula.split()), tuple(notes))

    @property
    def id(self) -> TuningId:
        return TuningId(self.category, self.name)

    def strings(self, reference: PitchReference) -> List[GuitarString]:
        return [GuitarString(i, n, reference.frequency(n)) for i, n in enumerate(self.notes)]

    @property
    def num_strings(self) -> int:
        return len(self.notes)
