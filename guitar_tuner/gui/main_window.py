"""Main application window: tuning bar on top and Live / File / Replay tabs below."""
import tkinter as tk
from tkinter import ttk

from ..app import TunerState
from ..audio import AudioPlayer, DeviceCatalog, LiveAudioInput
from .file_tab import FileAnalysisTab
from .live_tab import LiveTunerTab
from .replay_tab import NoteReplayTab
from .tuning_bar import TuningBar
from .tuning_dialog import TuningDialog


class MainWindow(tk.Tk):
    def __init__(self, state: TunerState):
        super().__init__()
        self.state = state
        self.audio_input = LiveAudioInput(buffer_size=8192)
        self.devices = DeviceCatalog()
        self.player = AudioPlayer()

        self.title("Guitar Tuner")
        self.geometry("880x820")
        self.minsize(760, 720)

        self.tuning_bar = TuningBar(self, state, on_change_tuning=lambda: TuningDialog(self, self.state))
        self.tuning_bar.pack(fill="x", padx=10, pady=(10, 4))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        self.live_tab = LiveTunerTab(
            notebook, state, self.audio_input, self.devices, on_highlight=self.tuning_bar.highlight,
        )
        self.file_tab = FileAnalysisTab(notebook, state, on_highlight=self.tuning_bar.highlight)
        self.replay_tab = NoteReplayTab(notebook, state, self.player)

        notebook.add(self.live_tab, text="  Live Tuner  ")
        notebook.add(self.file_tab, text="  File Input  ")
        notebook.add(self.replay_tab, text="  Note Replay  ")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def close(self) -> None:
        self.live_tab.stop()
        self.player.stop()
        self.state.save()
        self.update_idletasks()
        self.destroy()
