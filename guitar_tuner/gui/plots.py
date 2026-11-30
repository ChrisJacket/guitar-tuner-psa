"""
guitar_tuner/gui/plots.py
=========================
Embedded matplotlib plots sharing a dark style: live spectrum and file pitch contour.
"""
from tkinter import ttk
from typing import List, Optional, Sequence

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import numpy as np

from ..core.reading import TuningReading
from ..core.tuning import GuitarString
from ..dsp import FileAnalysisResult
from . import theme


class DarkPlot(ttk.Frame):
    """A single-axes matplotlib figure embedded in a Tk frame with the app's dark styling."""

    def __init__(self, master, xlabel: str, ylabel: str, figsize=(6.4, 2.5), **kwargs):
        super().__init__(master, **kwargs)
        self._xlabel, self._ylabel = xlabel, ylabel
        self.figure = Figure(figsize=figsize, dpi=100, facecolor=theme.FIGURE_BG)
        self.figure.subplots_adjust(left=0.08, right=0.96, bottom=0.22, top=0.90)
        self.ax = self.figure.add_subplot(111)
        self._style_axes()
        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def _style_axes(self) -> None:
        ax = self.ax
        ax.set_facecolor(theme.AXES_BG)
        ax.set_xlabel(self._xlabel, color=theme.AXIS_LABEL, fontsize=9)
        ax.set_ylabel(self._ylabel, color=theme.AXIS_LABEL, fontsize=9)
        ax.tick_params(colors=theme.TICK, labelsize=8)
        for spine in ax.spines.values():
            spine.set_color(theme.SPINE)
        ax.grid(True, color=theme.GRID, linestyle="--", linewidth=0.6)

    def reset_axes(self) -> None:
        self.ax.clear()
        self._style_axes()

    def redraw(self) -> None:
        self.canvas.draw_idle()


class SpectrumPlot(DarkPlot):
    """Live magnitude spectrum with string reference lines and detected/target pitch markers."""

    def __init__(self, master, min_freq: float = 40.0, max_freq: float = 700.0, **kwargs):
        super().__init__(master, "Frequency (Hz)", "Normalized Magnitude", **kwargs)
        self.min_freq, self.max_freq = min_freq, max_freq
        self.ax.set_xlim(min_freq, max_freq)
        self.ax.set_ylim(0.0, 1.05)
        (self._spectrum_line,) = self.ax.plot([], [], color=theme.BLUE, linewidth=1.5)
        (self._peak_marker,) = self.ax.plot([], [], "ro", markersize=6)
        self._target_line = self.ax.axvline(x=0, color=theme.GREEN, linestyle="--", alpha=0.0, linewidth=1.5)
        self._detected_line = self.ax.axvline(x=0, color=theme.RED, linestyle=":", alpha=0.0, linewidth=1.5)
        self._offset_text = self.ax.text(
            0.03, 0.92, "", transform=self.ax.transAxes,
            color=theme.GREEN, fontsize=10, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", fc=theme.METER_BG, ec=theme.SPINE, alpha=0.85),
        )
        self._string_lines: List = []

    def _in_range(self, freq: float) -> bool:
        return self.min_freq <= freq <= self.max_freq

    def set_strings(self, strings: Sequence[GuitarString]) -> None:
        for line in self._string_lines:
            line.remove()
        self._string_lines = [
            self.ax.axvline(x=s.frequency_hz, color=theme.REFERENCE_LINE, linestyle=":", linewidth=1.0, alpha=0.6)
            for s in strings if self._in_range(s.frequency_hz)
        ]
        self.redraw()

    def update_spectrum(self, freqs: np.ndarray, mags: np.ndarray) -> None:
        self._spectrum_line.set_data(freqs, mags)

    def show_reading(self, reading: TuningReading) -> None:
        self._show_vline(self._target_line, reading.target_hz)
        self._show_vline(self._detected_line, reading.detected_hz)

        freqs, mags = self._spectrum_line.get_data()
        if self._in_range(reading.detected_hz) and len(freqs):
            peak_mag = mags[int(np.argmin(np.abs(np.asarray(freqs) - reading.detected_hz)))]
            self._peak_marker.set_data([reading.detected_hz], [peak_mag])
        else:
            self._peak_marker.set_data([], [])

        self._offset_text.set_text(
            f"{reading.label}:  Offset {reading.offset_hz:+.2f} Hz  ({reading.cents:+.1f} cents)"
        )
        self._offset_text.set_color(theme.deviation_color(reading.cents))

    def _show_vline(self, line, freq: float) -> None:
        if self._in_range(freq):
            line.set_xdata([freq, freq])
            line.set_alpha(0.85)
        else:
            line.set_alpha(0.0)

    def clear_reading(self) -> None:
        self._peak_marker.set_data([], [])
        self._target_line.set_alpha(0.0)
        self._detected_line.set_alpha(0.0)
        self._offset_text.set_text("")

    def clear(self) -> None:
        self._spectrum_line.set_data([], [])
        self.clear_reading()
        self.redraw()


class PitchContourPlot(DarkPlot):
    """Detected pitch over time for an analysed file, with target and dominant pitch lines."""

    def __init__(self, master, **kwargs):
        super().__init__(master, "Time (s)", "Pitch (Hz)", **kwargs)

    def show(self, result: FileAnalysisResult, reading: Optional[TuningReading]) -> None:
        self.reset_axes()
        valid = ~np.isnan(result.pitches)
        if reading is not None and np.any(valid):
            ax = self.ax
            ax.plot(result.times, result.pitches, color=theme.BLUE, linewidth=1.8, label="Detected Pitch (Hz)")
            ax.axhline(reading.target_hz, color=theme.GREEN, linestyle="--",
                       label=f"Target {reading.label} ({reading.target_hz:.2f} Hz)")
            ax.axhline(reading.detected_hz, color=theme.AMBER, linestyle=":",
                       label=f"Dominant ({reading.detected_hz:.2f} Hz)")
            voiced = result.pitches[valid]
            y_min = max(30, min(np.min(voiced) * 0.9, reading.target_hz * 0.9))
            y_max = max(np.max(voiced) * 1.1, reading.target_hz * 1.1)
            ax.set_ylim(y_min, y_max)
            ax.legend(facecolor=theme.FIGURE_BG, edgecolor=theme.SPINE, labelcolor="#dddddd", fontsize=8)
        self.redraw()

    def clear(self) -> None:
        self.reset_axes()
        self.redraw()
