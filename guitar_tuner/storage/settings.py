"""
guitar_tuner/storage/settings.py
================================
Per-user settings (last selected tuning, A4 reference, custom tunings) stored in user_settings.json.
"""
import math
from dataclasses import dataclass, field
from typing import Dict, Optional

from ..core.notes import DEFAULT_A4_HZ, MAX_A4_HZ, MIN_A4_HZ
from ..core.tuning import TuningId
from .json_store import JsonFile


@dataclass
class UserSettings:
    last_tuning: Optional[TuningId] = None
    custom_tunings: Dict[str, Dict[str, str]] = field(default_factory=dict)
    a4_hz: float = DEFAULT_A4_HZ

    def to_dict(self) -> dict:
        data: dict = {"a4_hz": self.a4_hz, "custom_tunings": self.custom_tunings}
        if self.last_tuning is not None:
            data["last_tuning"] = {"category": self.last_tuning.category, "name": self.last_tuning.name}
        return data

    @classmethod
    def from_dict(cls, data) -> "UserSettings":
        """Build settings from parsed JSON, ignoring malformed fields."""
        settings = cls()
        if not isinstance(data, dict):
            return settings
        last = data.get("last_tuning")
        if isinstance(last, dict) and isinstance(last.get("category"), str) and isinstance(last.get("name"), str):
            settings.last_tuning = TuningId(last["category"], last["name"])
        custom = data.get("custom_tunings")
        if isinstance(custom, dict):
            settings.custom_tunings = {
                cat: {n: f for n, f in tunings.items() if isinstance(f, str)}
                for cat, tunings in custom.items() if isinstance(tunings, dict)
            }
        a4 = data.get("a4_hz")
        if isinstance(a4, (int, float)) and not isinstance(a4, bool) and math.isfinite(a4) \
                and MIN_A4_HZ <= a4 <= MAX_A4_HZ:
            settings.a4_hz = float(a4)
        return settings


class SettingsStore:
    def __init__(self, path: str):
        self._file = JsonFile(path)

    @property
    def path(self) -> str:
        return self._file.path

    def load(self) -> UserSettings:
        return UserSettings.from_dict(self._file.load())

    def save(self, settings: UserSettings) -> bool:
        return self._file.save(settings.to_dict())
