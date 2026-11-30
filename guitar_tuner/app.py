"""Application state, composition root, and GUI entry point."""
import logging
import os
import sys
from typing import Callable, List, Optional

from .music import DEFAULT_A4_HZ, GuitarString, Tuning, TuningId, clamp_a4
from .storage import TuningLibrary, UserSettings, load_json, save_json

log = logging.getLogger(__name__)

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESOURCE_DIR = getattr(sys, "_MEIPASS", PROJECT_DIR)
DATA_DIR = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else PROJECT_DIR
PRESETS_FILE = "tunings.json"
SETTINGS_FILE = "user_settings.json"
FALLBACK_TUNING = Tuning.from_formula("E standard", "6-String", "E A D G B E")


class TunerState:
    """Holds the active tuning and A4 reference and notifies subscribers on change."""

    def __init__(self, library: TuningLibrary, settings_path: Optional[str] = None):
        self.library = library
        self._settings_path = settings_path
        self._settings = UserSettings.from_dict(load_json(settings_path)) if settings_path else UserSettings()

        for category, tunings in self._settings.custom_tunings.items():
            for name, formula in tunings.items():
                try:
                    library.add_custom(category, name, formula)
                except ValueError as e:
                    log.warning("Ignoring stored custom tuning %s/%s: %s", category, name, e)

        self.a4_hz: float = clamp_a4(self._settings.a4_hz) if self._settings.a4_hz else DEFAULT_A4_HZ
        self._listeners: List[Callable[["TunerState"], None]] = []
        last = self._settings.last_tuning
        self.tuning: Tuning = (library.find(last) if last else None) or library.find(library.default_id()) \
            or FALLBACK_TUNING
        self._strings: List[GuitarString] = self.tuning.strings(self.a4_hz)

    @property
    def strings(self) -> List[GuitarString]:
        return list(self._strings)

    def subscribe(self, listener: Callable[["TunerState"], None]) -> None:
        self._listeners.append(listener)

    def select_tuning(self, tuning_id: TuningId) -> bool:
        tuning = self.library.find(tuning_id)
        if tuning is None:
            return False
        self._set_tuning(tuning)
        return True

    def add_custom_tuning(self, category: str, name: str, formula: str) -> Tuning:
        tuning = self.library.add_custom(category, name, formula)
        self._set_tuning(tuning)
        self.save()
        return tuning

    def set_a4(self, a4_hz: float) -> float:
        a4_hz = clamp_a4(a4_hz)
        if a4_hz != self.a4_hz:
            self.a4_hz = a4_hz
            self._set_tuning(self.tuning)
        return a4_hz

    def save(self) -> bool:
        self._settings.last_tuning = self.tuning.id
        self._settings.custom_tunings = self.library.custom_tunings
        self._settings.a4_hz = self.a4_hz
        return save_json(self._settings_path, self._settings.to_dict()) if self._settings_path else True

    def _set_tuning(self, tuning: Tuning) -> None:
        self.tuning = tuning
        self._strings = tuning.strings(self.a4_hz)
        for listener in list(self._listeners):
            try:
                listener(self)
            except Exception:
                log.exception("State listener failed")


def build_state(base_dir: Optional[str] = None) -> TunerState:
    presets_dir = base_dir if base_dir is not None else RESOURCE_DIR
    settings_dir = base_dir if base_dir is not None else DATA_DIR
    library = TuningLibrary.from_presets_file(os.path.join(presets_dir, PRESETS_FILE))
    return TunerState(library, os.path.join(settings_dir, SETTINGS_FILE))


def run(base_dir: Optional[str] = None) -> None:
    from .gui.main_window import MainWindow

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    MainWindow(build_state(base_dir)).mainloop()
