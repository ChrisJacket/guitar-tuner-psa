"""
guitar_tuner/gui/meter.py
=========================
Horizontal cents deviation meter drawn on a Tk canvas.
"""
import tkinter as tk
from typing import Optional

from ..core.reading import IN_TUNE_CENTS, METER_RANGE_CENTS
from . import theme


class Meter(tk.Canvas):
    """Needle meter from -50 to +50 cents with a green in-tune zone."""
    W, H = 580, 124
    PAD = 35.0
    TRACK_TOP, TRACK_BOTTOM = 40, 72

    def __init__(self, master, **kwargs):
        super().__init__(master, width=self.W, height=self.H, bg=theme.METER_BG, highlightthickness=0, **kwargs)
        self.cents: Optional[float] = None
        self.draw(None)

    def _x(self, cents: float) -> float:
        span = 2 * METER_RANGE_CENTS
        return self.PAD + (cents + METER_RANGE_CENTS) / span * (self.W - 2 * self.PAD)

    def draw(self, cents: Optional[float]) -> None:
        self.cents = cents
        self.delete("all")
        self._draw_scale()
        if cents is not None:
            self._draw_needle(cents)

    def _draw_scale(self) -> None:
        y0, y1 = self.TRACK_TOP, self.TRACK_BOTTOM
        rng = METER_RANGE_CENTS
        self.create_rectangle(self._x(-rng), y0, self._x(rng), y1, fill="#2a2a30", outline="")
        self.create_rectangle(self._x(-IN_TUNE_CENTS), y0, self._x(IN_TUNE_CENTS), y1, fill="#1f5f3a", outline="")

        for c in (-50, -25, 0, 25, 50):
            x = self._x(c)
            self.create_line(x, y0 - 6, x, y1 + 6, fill="#888888", width=1)
            self.create_text(x, y1 + 18, text=f"{c:+d}" if c else "0", fill=theme.TICK,
                             font=(theme.FONT_FAMILY, 9))
        for c in (-40, -30, -20, -10, 10, 20, 30, 40):
            x = self._x(c)
            self.create_line(x, y0 - 3, x, y1 + 3, fill="#555555", width=1)

        label_font = (theme.FONT_FAMILY, 10)
        self.create_text(self._x(-rng), 16, anchor="w", text="\u266d flat (low)", fill="#999999", font=label_font)
        self.create_text(self._x(rng), 16, anchor="e", text="sharp (high) \u266f", fill="#999999", font=label_font)

    def _draw_needle(self, cents: float) -> None:
        y0, y1 = self.TRACK_TOP, self.TRACK_BOTTOM
        x = self._x(max(-METER_RANGE_CENTS, min(METER_RANGE_CENTS, cents)))
        color = theme.deviation_color(cents)
        self.create_line(x, y0 - 14, x, y1 + 14, fill=color, width=5, capstyle="round")
        self.create_oval(x - 4, y0 + 12, x + 4, y0 + 20, fill="#ffffff", outline=color)
        if abs(cents) > METER_RANGE_CENTS:
            self._draw_off_scale_arrow(cents, color)

    def _draw_off_scale_arrow(self, cents: float, color: str) -> None:
        """Arrow beyond the pinned needle pointing off the scale, labelled with the real offset."""
        y_mid = (self.TRACK_TOP + self.TRACK_BOTTOM) / 2
        side = 1 if cents > 0 else -1
        tip = self._x(side * METER_RANGE_CENTS) + side * (self.PAD - 4)
        base = tip - side * 18
        self.create_polygon(base, y_mid - 9, tip, y_mid, base, y_mid + 9, fill=color, outline="",
                            tags="offscale")
        self.create_text(self._x(side * METER_RANGE_CENTS) - side * 8, self.TRACK_BOTTOM + 34,
                         anchor="e" if side > 0 else "w", text=f"{cents:+.0f} cents off scale",
                         fill=color, font=(theme.FONT_FAMILY, 9, "bold"), tags="offscale")
