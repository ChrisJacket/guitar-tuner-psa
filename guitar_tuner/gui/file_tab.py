"""
guitar_tuner/gui/file_tab.py
============================
File input tab: offline pitch analysis of an audio file with a pitch contour plot.
"""
import os
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from ..core.reading import StringMatcher, TuningReading
from ..dsp import AudioFileAnalyzer, FileAnalysisResult
from ..state import TunerState
from . import theme
from .plots import PitchContourPlot
from .readout import Readout
from .tasks import BackgroundTask

AUDIO_FILETYPES = [
    ("Audio files", "*.wav *.mp3 *.flac *.ogg *.aiff *.aif"),
    ("All files", "*.*"),
]


class FileAnalysisTab(ttk.Frame):
    def __init__(
        self,
        master,
        state: TunerState,
        analyzer: AudioFileAnalyzer,
        matcher: StringMatcher,
        on_highlight: Callable[[Optional[int]], None],
        **kwargs,
    ):
        super().__init__(master, padding=10, **kwargs)
        self.state = state
        self.analyzer = analyzer
        self.matcher = matcher
        self.on_highlight = on_highlight
        self._task: Optional[BackgroundTask] = None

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
        if self.busy:
            return
        path = filedialog.askopenfilename(title="Choose Guitar Audio File", filetypes=AUDIO_FILETYPES)
        if path:
            self.analyze(path)

    @property
    def busy(self) -> bool:
        return self._task is not None and self._task.running

    def analyze(self, path: str) -> BackgroundTask:
        """Analyse ``path`` on a worker thread; the result is shown when it completes."""
        if self._task is not None:
            self._task.cancel()
        self.file_label.config(text=os.path.basename(path))
        self.readout.clear("Analyzing audio\u2026")
        self.choose_button.config(state="disabled")
        self._task = BackgroundTask(
            self,
            lambda: self.analyzer.analyze(path),
            on_success=self._on_analysis_done,
            on_error=self._on_analysis_failed,
        ).start()
        return self._task

    def _on_analysis_done(self, result: FileAnalysisResult) -> None:
        self.choose_button.config(state="normal")
        self.show_result(result)

    def _on_analysis_failed(self, error: BaseException) -> None:
        self.choose_button.config(state="normal")
        self.readout.clear("Error analyzing file.")
        self.plot.clear()
        messagebox.showerror("Analysis Error", f"Failed to analyze audio file:\n{error}", parent=self)

    def destroy(self) -> None:
        if self._task is not None:
            self._task.cancel()
        super().destroy()

    def show_result(self, result: FileAnalysisResult) -> Optional[TuningReading]:
        reading = self.matcher.match(result.dominant_hz, self.state.strings)
        if reading is not None:
            self.readout.show(reading)
            self.on_highlight(reading.string.index)
        else:
            self.readout.clear("No sustained pitch detected in audio file.")
            self.on_highlight(None)
        self.plot.show(result, reading)
        return reading
