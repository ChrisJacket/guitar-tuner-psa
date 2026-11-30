"""Tuning readout widget: note name, advice, horizontal cents meter, and exact numbers."""
import tkinter as tk
from tkinter import ttk
from typing import Optional

from ..music import IN_TUNE_CENTS, METER_RANGE_CENTS, TuningReading, tuning_hint
from . import theme


class Meter(tk.Canvas):
    """Needle meter from -50 to +50 cents with a green in-tune zone."""
    W, H = 580, 124
    PAD = 35.0
    TRACK_TOP, TRACK_BOTTOM = 40, 72

    def __init__(self, master, **kwargs):
        super().__init__(master, width=self.W, height=self.H, bg=theme.METER_BG, highlightthickness=0, **kwargs)
        self.draw(None)

    def _x(self, cents: float) -> float:
        return self.PAD + (cents + METER_RANGE_CENTS) / (2 * METER_RANGE_CENTS) * (self.W - 2 * self.PAD)

    def draw(self, cents: Optional[float]) -> None:
        self.delete("all")
        y0, y1, rng = self.TRACK_TOP, self.TRACK_BOTTOM, METER_RANGE_CENTS
        self.create_rectangle(self._x(-rng), y0, self._x(rng), y1, fill="#2a2a30", outline="")
        self.create_rectangle(self._x(-IN_TUNE_CENTS), y0, self._x(IN_TUNE_CENTS), y1, fill="#1f5f3a", outline="")

        for c in (-50, -25, 0, 25, 50):
            x = self._x(c)
            self.create_line(x, y0 - 6, x, y1 + 6, fill="#888888", width=1)
            self.create_text(x, y1 + 18, text=f"{c:+d}" if c else "0", fill=theme.TICK, font=(theme.FONT_FAMILY, 9))
        for c in (-40, -30, -20, -10, 10, 20, 30, 40):
            x = self._x(c)
            self.create_line(x, y0 - 3, x, y1 + 3, fill="#555555", width=1)

        label_font = (theme.FONT_FAMILY, 10)
        self.create_text(self._x(-rng), 16, anchor="w", text="\u266d flat (low)", fill="#999999", font=label_font)
        self.create_text(self._x(rng), 16, anchor="e", text="sharp (high) \u266f", fill="#999999", font=label_font)

        if cents is None:
            return
        x = self._x(max(-rng, min(rng, cents)))
        color = theme.deviation_color(cents)
        self.create_line(x, y0 - 14, x, y1 + 14, fill=color, width=5, capstyle="round")
        self.create_oval(x - 4, y0 + 12, x + 4, y0 + 20, fill="#ffffff", outline=color)
        if abs(cents) > rng:
            y_mid = (y0 + y1) / 2
            side = 1 if cents > 0 else -1
            tip = self._x(side * rng) + side * (self.PAD - 4)
            base = tip - side * 18
            self.create_polygon(base, y_mid - 9, tip, y_mid, base, y_mid + 9, fill=color, outline="")
            self.create_text(
                self._x(side * rng) - side * 8, y1 + 34,
                anchor="e" if side > 0 else "w", text=f"{cents:+.0f} cents off scale",
                fill=color, font=(theme.FONT_FAMILY, 9, "bold"),
            )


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
