"""File input tab: offline pitch analysis of an audio file with a pitch contour plot."""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from ..app import TunerState
from ..dsp import FileAnalysisResult, analyze_file
from ..music import match_string
from . import theme
from .plots import PitchContourPlot
from .readout import Readout

AUDIO_FILETYPES = [
    ("Audio files", "*.wav *.mp3 *.flac *.ogg *.aiff *.aif"),
    ("All files", "*.*"),
]


class FileAnalysisTab(ttk.Frame):
    def __init__(self, master, state: TunerState, on_highlight: Callable[[Optional[int]], None], **kwargs):
        super().__init__(master, padding=10, **kwargs)
        self.state = state
        self.on_highlight = on_highlight
        self._busy = False
        self._job_id = 0
        self._after_id: Optional[str] = None

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        self.choose_button = ttk.Button(bar, text="Choose audio file\u2026", command=self.choose_file)
        self.choose_button.pack(side="left")
        self.file_label = ttk.Label(bar, text="No file selected", font=(theme.FONT_FAMILY, 10))
        self.file_label.pack(side="left", padx=12)

        self.readout = Readout(self)
        self.readout.pack(fill="x", pady=(6, 4))
        self.readout.clear("Choose an audio file (.wav, .mp3, .flac) to analyze pitch")

        self.plot = PitchContourPlot(self)
        self.plot.pack(fill="both", expand=True)

    def choose_file(self) -> None:
        if self._busy:
            return
        path = filedialog.askopenfilename(title="Choose Guitar Audio File", filetypes=AUDIO_FILETYPES)
        if path:
            self.analyze(path)

    def analyze(self, path: str) -> None:
        self._job_id += 1
        job_id = self._job_id
        self._busy = True
        self.file_label.config(text=os.path.basename(path))
        self.readout.clear("Analyzing audio\u2026")
        self.choose_button.config(state="disabled")

        outcome: dict = {}

        def worker():
            try:
                outcome["result"] = analyze_file(path)
            except BaseException as e:
                outcome["error"] = e

        def poll():
            self._after_id = None
            if job_id != self._job_id:
                return
            if "result" not in outcome and "error" not in outcome:
                self._after_id = self.after(50, poll)
                return
            self._busy = False
            self.choose_button.config(state="normal")
            if "error" in outcome:
                self.readout.clear("Error analyzing file.")
                self.plot.clear()
                messagebox.showerror("Analysis Error", f"Failed to analyze audio file:\n{outcome['error']}", parent=self)
            else:
                self._show_result(outcome["result"])

        threading.Thread(target=worker, daemon=True).start()
        self._after_id = self.after(50, poll)

    def _show_result(self, result: FileAnalysisResult) -> None:
        reading = match_string(result.dominant_hz, self.state.strings)
        if reading is not None:
            self.readout.show(reading)
            self.on_highlight(reading.string.index)
        else:
            self.readout.clear("No sustained pitch detected in audio file.")
            self.on_highlight(None)
        self.plot.show(result, reading)

    def destroy(self) -> None:
        self._job_id += 1
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        super().destroy()
