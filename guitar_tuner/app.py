"""
guitar_tuner/app.py
===================
Composition root: builds the application objects and runs the GUI.
"""
import logging
import os

from .gui.main_window import MainWindow
from .state import TunerState
from .storage import SettingsStore, TuningLibrary

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESETS_FILE = "tunings.json"
SETTINGS_FILE = "user_settings.json"


def build_state(base_dir: str = PROJECT_DIR) -> TunerState:
    library = TuningLibrary.from_presets_file(os.path.join(base_dir, PRESETS_FILE))
    return TunerState(library, SettingsStore(os.path.join(base_dir, SETTINGS_FILE)))


def run(base_dir: str = PROJECT_DIR) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = MainWindow(build_state(base_dir))
    app.mainloop()
