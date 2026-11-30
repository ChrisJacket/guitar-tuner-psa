"""JSON persistence, user settings, and preset/custom tuning catalogue."""
import json
import logging
import math
import os
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from .music import DEFAULT_A4_HZ, MAX_A4_HZ, MIN_A4_HZ, Tuning, TuningId

log = logging.getLogger(__name__)

Catalogue = Dict[str, Dict[str, str]]
BUILTIN_PRESETS: Catalogue = {"6-String": {"E standard": "E A D G B E"}}
BUILTIN_DEFAULT = TuningId("6-String", "E standard")


def load_json(path: str) -> Optional[Any]:
    """Load JSON from ``path``; back up unreadable files so later saves cannot overwrite them."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        log.error("Could not read %s: %s", path, e)
        try:
            os.replace(path, f"{path}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
        except OSError as be:
            log.error("Could not back up %s: %s", path, be)
        return None


def save_json(path: str, data: Any) -> bool:
    """Atomically write JSON to ``path`` via a sibling temporary file."""
    directory = os.path.dirname(os.path.abspath(path))
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
        return True
    except OSError as e:
        log.error("Could not save %s: %s", path, e)
        return False


def _clean_catalogue(raw: Any) -> Catalogue:
    if not isinstance(raw, dict):
        return {}
    return {
        str(cat): {str(n): f for n, f in tunings.items() if isinstance(f, str)}
        for cat, tunings in raw.items() if isinstance(tunings, dict)
    }


@dataclass
class UserSettings:
    last_tuning: Optional[TuningId] = None
    custom_tunings: Catalogue = field(default_factory=dict)
    a4_hz: float = DEFAULT_A4_HZ

    def to_dict(self) -> dict:
        data: dict = {"a4_hz": self.a4_hz, "custom_tunings": self.custom_tunings}
        if self.last_tuning is not None:
            data["last_tuning"] = {"category": self.last_tuning.category, "name": self.last_tuning.name}
        return data

    @classmethod
    def from_dict(cls, data: Any) -> "UserSettings":
        settings = cls()
        if not isinstance(data, dict):
            return settings
        last = data.get("last_tuning")
        if isinstance(last, dict) and isinstance(last.get("category"), str) and isinstance(last.get("name"), str):
            settings.last_tuning = TuningId(last["category"], last["name"])
        settings.custom_tunings = _clean_catalogue(data.get("custom_tunings"))
        a4 = data.get("a4_hz")
        if isinstance(a4, (int, float)) and not isinstance(a4, bool) and math.isfinite(a4) \
                and MIN_A4_HZ <= a4 <= MAX_A4_HZ:
            settings.a4_hz = float(a4)
        return settings


class TuningLibrary:
    """Read-only preset tunings merged with user-defined custom tunings."""

    def __init__(self, presets: Catalogue, default_name: str = ""):
        self._presets = _clean_catalogue(presets) or dict(BUILTIN_PRESETS)
        self._custom: Catalogue = {}
        self._default_name = default_name

    @classmethod
    def from_presets_file(cls, path: str) -> "TuningLibrary":
        data = load_json(path)
        if not isinstance(data, dict):
            log.error("No usable presets in %s; using built-in E standard", path)
            data = {}
        return cls(data.get("ALL_TUNINGS", {}), default_name=str(data.get("DEFAULT_TUNING", "")))

    def categories(self) -> Catalogue:
        merged: Catalogue = {cat: dict(tunings) for cat, tunings in self._presets.items()}
        for cat, tunings in self._custom.items():
            merged.setdefault(cat, {}).update(tunings)
        return merged

    @property
    def custom_tunings(self) -> Catalogue:
        return {cat: dict(tunings) for cat, tunings in self._custom.items() if tunings}

    def find(self, tuning_id: TuningId) -> Optional[Tuning]:
        formula = self.categories().get(tuning_id.category, {}).get(tuning_id.name)
        if formula is None:
            return None
        try:
            return Tuning.from_formula(tuning_id.name, tuning_id.category, formula)
        except ValueError:
            return None

    def default_id(self) -> TuningId:
        cats = self.categories()
        if self._default_name:
            for cat, tunings in cats.items():
                if self._default_name in tunings and self.find(TuningId(cat, self._default_name)):
                    return TuningId(cat, self._default_name)
        for cat, tunings in cats.items():
            for name in tunings:
                if self.find(TuningId(cat, name)):
                    return TuningId(cat, name)
        return BUILTIN_DEFAULT

    def add_custom(self, category: str, name: str, formula: str) -> Tuning:
        if not name.strip():
            raise ValueError("Please provide a name for this tuning.")
        tuning = Tuning.from_formula(name, category.strip() or "Custom", formula)
        if tuning.name in self._presets.get(tuning.category, {}):
            raise ValueError(f"A preset named '{tuning.name}' already exists in {tuning.category}.")
        self._custom.setdefault(tuning.category, {})[tuning.name] = tuning.formula
        return tuning
