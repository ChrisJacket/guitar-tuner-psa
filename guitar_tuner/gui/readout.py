"""
guitar_tuner/gui/readout.py
===========================
Compound widget showing a tuning reading: note name, advice, meter and exact numbers.
"""
from tkinter import ttk

from ..core.reading import TuningReading, tuning_hint
from . import theme
from .meter import Meter


class Readout(ttk.Frame):
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.note_label = ttk.Label(self, text="\u2014", font=(theme.FONT_FAMILY, 52, "bold"), anchor="center")
        self.note_label.pack(fill="x", pady=(2, 0))

        self.hint_label = ttk.Label(self, text="", font=(theme.FONT_FAMILY, 13), anchor="center")
        self.hint_label.pack(fill="x")

        self.meter = Meter(self)
        self.meter.pack(pady=6)

        self.info_label = ttk.Label(self, text="", font=(theme.FONT_FAMILY, 10), anchor="center")
        self.info_label.pack(fill="x", pady=(0, 2))

    def clear(self, message: str = "") -> None:
        self.note_label.config(text="\u2014")
        self.hint_label.config(text=message, foreground="")
        self.info_label.config(text="")
        self.meter.draw(None)

    def show(self, reading: TuningReading) -> None:
        self.note_label.config(text=reading.label)
        self.hint_label.config(text=tuning_hint(reading),
                               foreground=theme.HINT_OK if reading.in_tune else theme.HINT_BAD)
        self.info_label.config(
            text=f"Detected: {reading.detected_hz:.2f} Hz   \u2022   Target: {reading.target_hz:.2f} Hz"
                 f"   \u2022   Offset: {reading.cents:+.1f} cents"
        )
        self.meter.draw(reading.cents)
