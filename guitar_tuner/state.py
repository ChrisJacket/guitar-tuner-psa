"""
guitar_tuner/state.py
=====================
Observable application state shared by the GUI components: the active tuning and pitch reference.
"""
import logging
from typing import Callable, List, Optional

from .core.notes import PitchReference, clamp_a4
from .core.tuning import GuitarString, Tuning, TuningId
from .storage import SettingsStore, TuningLibrary, UserSettings

log = logging.getLogger(__name__)

Listener = Callable[["TunerState"], None]

FALLBACK_TUNING = Tuning.from_formula("E standard", "6-String", "E A D G B E")


class TunerState:
    """Holds the active tuning and A4 reference and notifies subscribers whenever either changes."""

    def __init__(self, library: TuningLibrary, settings_store: Optional[SettingsStore] = None):
        self.library = library
        self._store = settings_store
        self._settings = settings_store.load() if settings_store else UserSettings()
        for category, tunings in self._settings.custom_tunings.items():
            for name, formula in tunings.items():
                try:
                    library.add_custom(category, name, formula)
                except ValueError as e:
                    log.warning("Ignoring stored custom tuning %s/%s: %s", category, name, e)

        self._reference = PitchReference(clamp_a4(self._settings.a4_hz))
        self._listeners: List[Listener] = []
        last = self._settings.last_tuning
        self._tuning = (library.find(last) if last else None) or library.find(library.default_id()) \
            or FALLBACK_TUNING
        self._strings = self._tuning.strings(self._reference)

    @property
    def tuning(self) -> Tuning:
        return self._tuning

    @property
    def reference(self) -> PitchReference:
        return self._reference

    @property
    def strings(self) -> List[GuitarString]:
        """Open strings of the active tuning (cached until the tuning or reference changes)."""
        return list(self._strings)

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def select_tuning(self, tuning_id: TuningId) -> bool:
        tuning = self.library.find(tuning_id)
        if tuning is None:
            return False
        self._set_tuning(tuning)
        return True

    def add_custom_tuning(self, category: str, name: str, formula: str) -> Tuning:
        """Validate, store and activate a custom tuning. Raises ValueError on invalid input."""
        tuning = self.library.add_custom(category, name, formula)
        self._set_tuning(tuning)
        self.save()
        return tuning

    def set_a4(self, a4_hz: float) -> float:
        """Change the A4 reference (clamped to the supported range). Returns the value applied."""
        a4_hz = clamp_a4(a4_hz)
        if a4_hz != self._reference.a4_hz:
            self._reference = PitchReference(a4_hz)
            self._set_tuning(self._tuning)
        return a4_hz

    def save(self) -> bool:
        """Persist the user settings (no-op without a settings store)."""
        self._settings.last_tuning = self._tuning.id
        self._settings.custom_tunings = self.library.custom_tunings
        self._settings.a4_hz = self._reference.a4_hz
        return self._store.save(self._settings) if self._store else True

    def _set_tuning(self, tuning: Tuning) -> None:
        self._tuning = tuning
        self._strings = tuning.strings(self._reference)
        self._notify()

    def _notify(self) -> None:
        for listener in list(self._listeners):
            try:
                listener(self)
            except Exception:
                log.exception("State listener failed")
