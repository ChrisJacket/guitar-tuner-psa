"""
guitar_tuner/gui/main_window.py
===============================
Main application window: tuning bar on top and Live / File / Replay tabs below.
"""
import tkinter as tk
from tkinter import ttk

from ..audio import AudioPlayer, DeviceCatalog, LiveAudioInput
from ..core.reading import StringMatcher
from ..dsp import AudioFileAnalyzer, SpectrumAnalyzer, YinPitchDetector
from ..state import TunerState
from .file_tab import FileAnalysisTab
from .live_tab import LiveTunerTab
from .replay_tab import NoteReplayTab
from .tuning_bar import TuningBar
from .tuning_dialog import TuningDialog


class MainWindow(tk.Tk):
    def __init__(self, state: TunerState, audio_input: LiveAudioInput = None, player: AudioPlayer = None,
                 devices: DeviceCatalog = None):
        super().__init__()
        self.state = state
        self.audio_input = audio_input or LiveAudioInput(buffer_size=8192)
        self.devices = devices or DeviceCatalog()
        self.player = player or AudioPlayer()

        self.title("Guitar Tuner")
        self.geometry("880x820")
        self.minsize(760, 720)

        matcher = StringMatcher()
        detector = YinPitchDetector(min_freq=40.0, max_freq=1000.0, min_rms=0.0005)

        self.tuning_bar = TuningBar(self, state, on_change_tuning=self.open_tuning_dialog)
        self.tuning_bar.pack(fill="x", padx=10, pady=(10, 4))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        self.live_tab = LiveTunerTab(
            self.notebook, state, self.audio_input, self.devices, detector,
            SpectrumAnalyzer(n_fft=4096, min_freq=40.0, max_freq=700.0), matcher,
            on_highlight=self.tuning_bar.highlight,
        )
        self.file_tab = FileAnalysisTab(
            self.notebook, state, AudioFileAnalyzer(detector), matcher,
            on_highlight=self.tuning_bar.highlight,
        )
        self.replay_tab = NoteReplayTab(self.notebook, state, self.player)
        self.notebook.add(self.live_tab, text="  Live Tuner  ")
        self.notebook.add(self.file_tab, text="  File Input  ")
        self.notebook.add(self.replay_tab, text="  Note Replay  ")

        self.protocol("WM_DELETE_WINDOW", self.close)

    def open_tuning_dialog(self) -> TuningDialog:
        return TuningDialog(parent=self, state=self.state)

    def close(self) -> None:
        self.live_tab.stop()
        self.player.stop()
        self.state.save()
        self.update_idletasks()  # flush pending matplotlib idle redraws before the widgets go away
        self.destroy()
