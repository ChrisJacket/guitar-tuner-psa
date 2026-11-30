"""
guitar_tuner/gui/tuning_bar.py
==============================
Top bar showing the active tuning, its string chips, the A4 reference and the tuning dialog launcher.
"""
import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional, Sequence

from ..core.notes import MAX_A4_HZ, MIN_A4_HZ
from ..core.tuning import GuitarString
from ..state import TunerState
from . import theme


class StringChips(ttk.Frame):
    """Row of string labels with one optionally highlighted."""

    def __init__(self, master, caption: str = "Strings (low \u2192 high):", **kwargs):
        super().__init__(master, **kwargs)
        ttk.Label(self, text=caption, font=(theme.FONT_FAMILY, 10)).pack(side="left", padx=(0, 8))
        self._chips: List[tk.Label] = []
        self.highlighted: Optional[int] = None

    def set_strings(self, strings: Sequence[GuitarString]) -> None:
        for chip in self._chips:
            chip.destroy()
        self._chips = []
        for string in strings:
            chip = tk.Label(self, text=string.label, width=6, font=(theme.FONT_FAMILY, 11, "bold"),
                            padx=6, pady=4, relief="groove")
            chip.pack(side="left", padx=3)
            self._chips.append(chip)
        self.highlight(None)

    def highlight(self, index: Optional[int]) -> None:
        self.highlighted = index
        for i, chip in enumerate(self._chips):
            active = i == index
            chip.config(bg=theme.CHIP_ON_BG if active else theme.CHIP_BG,
                        fg=theme.CHIP_ON_FG if active else theme.CHIP_FG)

    @property
    def labels(self) -> List[str]:
        return [chip.cget("text") for chip in self._chips]


class ReferencePitchControl(ttk.Frame):
    """Spinbox editing the A4 reference frequency of the shared TunerState."""

    def __init__(self, master, state: TunerState, **kwargs):
        super().__init__(master, **kwargs)
        self.state = state
        ttk.Label(self, text="Reference A4:").pack(side="left", padx=(0, 4))
        self.var = tk.StringVar()
        self.spinbox = ttk.Spinbox(self, from_=MIN_A4_HZ, to=MAX_A4_HZ, increment=0.5, width=6,
                                   textvariable=self.var, command=self.commit)
        self.spinbox.pack(side="left")
        self.spinbox.bind("<Return>", lambda _e: self.commit())
        self.spinbox.bind("<FocusOut>", lambda _e: self.commit())
        ttk.Label(self, text="Hz").pack(side="left", padx=(4, 0))
        state.subscribe(lambda _state: self._show(self.state.reference.a4_hz))
        self._show(state.reference.a4_hz)

    def _show(self, a4_hz: float) -> None:
        self.var.set(f"{a4_hz:g}")

    def commit(self) -> None:
        """Apply the typed value; invalid input reverts to the current reference."""
        try:
            value = float(self.var.get().replace(",", "."))
        except ValueError:
            value = self.state.reference.a4_hz
        self._show(self.state.set_a4(value))


class TuningBar(ttk.LabelFrame):
    """Shows the active tuning and lets the user open the tuning selector and set the A4 reference."""

    def __init__(self, master, state: TunerState, on_change_tuning: Callable[[], None], **kwargs):
        super().__init__(master, text="Target Tuning", padding=10, **kwargs)
        self.state = state

        top_row = ttk.Frame(self)
        top_row.pack(fill="x")
        self.title_label = ttk.Label(top_row, text="", font=(theme.FONT_FAMILY, 12, "bold"))
        self.title_label.pack(side="left")
        ttk.Button(top_row, text="\u2699 Change Tuning\u2026", command=on_change_tuning).pack(side="right", padx=4)
        self.reference_control = ReferencePitchControl(top_row, state)
        self.reference_control.pack(side="right", padx=(4, 16))

        self.chips = StringChips(self)
        self.chips.pack(fill="x", pady=(8, 0))

        state.subscribe(lambda _state: self.refresh())
        self.refresh()

    def refresh(self) -> None:
        tuning = self.state.tuning
        self.title_label.config(text=f"Current: {tuning.name}  ({tuning.category})")
        self.chips.set_strings(self.state.strings)

    def highlight(self, index: Optional[int]) -> None:
        self.chips.highlight(index)
