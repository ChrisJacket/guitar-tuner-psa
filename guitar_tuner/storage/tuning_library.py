"""
guitar_tuner/storage/tuning_library.py
======================================
Tuning catalogue: read-only presets (tunings.json) merged with user-defined custom tunings.
"""
import logging
from typing import Dict, Optional

from ..core.tuning import Tuning, TuningId
from .json_store import JsonFile

log = logging.getLogger(__name__)

Catalogue = Dict[str, Dict[str, str]]  # category -> {name -> formula}

BUILTIN_PRESETS: Catalogue = {"6-String": {"E standard": "E A D G B E"}}
BUILTIN_DEFAULT = TuningId("6-String", "E standard")


def _clean_catalogue(raw) -> Catalogue:
    """Keep only well-formed {category: {name: formula}} string entries."""
    if not isinstance(raw, dict):
        return {}
    return {
        str(cat): {str(n): f for n, f in tunings.items() if isinstance(f, str)}
        for cat, tunings in raw.items() if isinstance(tunings, dict)
    }


class TuningLibrary:
    """Looks up tunings by TuningId. Presets are never modified; custom tunings are kept separately."""

    def __init__(self, presets: Catalogue, custom: Catalogue = None, default_name: str = ""):
        self._presets = _clean_catalogue(presets) or dict(BUILTIN_PRESETS)
        self._custom: Catalogue = {}
        self._default_name = default_name
        for category, tunings in _clean_catalogue(custom or {}).items():
            for name, formula in tunings.items():
                try:
                    self.add_custom(category, name, formula)
                except ValueError as e:
                    log.warning("Ignoring invalid custom tuning %s/%s: %s", category, name, e)

    @classmethod
    def from_presets_file(cls, path: str) -> "TuningLibrary":
        data = JsonFile(path).load()
        if not isinstance(data, dict):
            log.error("No usable presets in %s; using built-in E standard", path)
            data = {}
        return cls(data.get("ALL_TUNINGS", {}), default_name=str(data.get("DEFAULT_TUNING", "")))

    def categories(self) -> Catalogue:
        """Presets followed by custom tunings, grouped by category."""
        merged: Catalogue = {cat: dict(tunings) for cat, tunings in self._presets.items()}
        for cat, tunings in self._custom.items():
            merged.setdefault(cat, {}).update(tunings)
        return merged

    @property
    def custom_tunings(self) -> Catalogue:
        return {cat: dict(tunings) for cat, tunings in self._custom.items() if tunings}

    def is_preset(self, tuning_id: TuningId) -> bool:
        return tuning_id.name in self._presets.get(tuning_id.category, {})

    def find(self, tuning_id: TuningId) -> Optional[Tuning]:
        formula = self.categories().get(tuning_id.category, {}).get(tuning_id.name)
        if formula is None:
            return None
        try:
            return Tuning.from_formula(tuning_id.name, tuning_id.category, formula)
        except ValueError:
            return None

    def find_by_name(self, name: str) -> Optional[TuningId]:
        for category, tunings in self.categories().items():
            if name in tunings:
                return TuningId(category, name)
        return None

    def default_id(self) -> TuningId:
        """Configured default if valid, else the first available tuning."""
        tuning_id = self.find_by_name(self._default_name) if self._default_name else None
        if tuning_id and self.find(tuning_id):
            return tuning_id
        for category, tunings in self.categories().items():
            for name in tunings:
                if self.find(TuningId(category, name)):
                    return TuningId(category, name)
        return BUILTIN_DEFAULT

    def add_custom(self, category: str, name: str, formula: str) -> Tuning:
        """Validate and register a custom tuning. Raises ValueError on invalid input or preset clashes."""
        if not name.strip():
            raise ValueError("Please provide a name for this tuning.")
        tuning = Tuning.from_formula(name, category.strip() or "Custom", formula)
        if self.is_preset(tuning.id):
            raise ValueError(f"A preset named '{tuning.name}' already exists in {tuning.category}.")
        self._custom.setdefault(tuning.category, {})[tuning.name] = tuning.formula
        return tuning
