"""Top bar showing the active tuning, string chips, A4 reference, and tuning dialog button."""
import tkinter as tk
from tkinter import ttk
from typing import Callable, List, Optional

from ..app import TunerState
from ..music import MAX_A4_HZ, MIN_A4_HZ
from . import theme


class TuningBar(ttk.LabelFrame):
    def __init__(self, master, state: TunerState, on_change_tuning: Callable[[], None], **kwargs):
        super().__init__(master, text="Target Tuning", padding=10, **kwargs)
        self.state = state
        self._chips: List[tk.Label] = []

        top_row = ttk.Frame(self)
        top_row.pack(fill="x")
        self.title_label = ttk.Label(top_row, text="", font=(theme.FONT_FAMILY, 12, "bold"))
        self.title_label.pack(side="left")
        ttk.Button(top_row, text="\u2699 Change Tuning\u2026", command=on_change_tuning).pack(side="right", padx=4)

        ref_frame = ttk.Frame(top_row)
        ref_frame.pack(side="right", padx=(4, 16))
        ttk.Label(ref_frame, text="Reference A4:").pack(side="left", padx=(0, 4))
        self.a4_var = tk.StringVar()
        spin = ttk.Spinbox(ref_frame, from_=MIN_A4_HZ, to=MAX_A4_HZ, increment=0.5, width=6,
                           textvariable=self.a4_var, command=self._commit_a4)
        spin.pack(side="left")
        spin.bind("<Return>", lambda _e: self._commit_a4())
        spin.bind("<FocusOut>", lambda _e: self._commit_a4())
        ttk.Label(ref_frame, text="Hz").pack(side="left", padx=(4, 0))

        self._chips_row = ttk.Frame(self)
        self._chips_row.pack(fill="x", pady=(8, 0))
        ttk.Label(self._chips_row, text="Strings (low \u2192 high):",
                  font=(theme.FONT_FAMILY, 10)).pack(side="left", padx=(0, 8))

        state.subscribe(lambda _s: self.refresh())
        self.refresh()

    def _commit_a4(self) -> None:
        try:
            value = float(self.a4_var.get().replace(",", "."))
        except ValueError:
            value = self.state.a4_hz
        self.a4_var.set(f"{self.state.set_a4(value):g}")

    def refresh(self) -> None:
        tuning = self.state.tuning
        self.title_label.config(text=f"Current: {tuning.name}  ({tuning.category})")
        self.a4_var.set(f"{self.state.a4_hz:g}")
        for chip in self._chips:
            chip.destroy()
        self._chips = []
        for s in self.state.strings:
            chip = tk.Label(self._chips_row, text=s.label, width=6, font=(theme.FONT_FAMILY, 11, "bold"),
                            padx=6, pady=4, relief="groove")
            chip.pack(side="left", padx=3)
            self._chips.append(chip)
        self.highlight(None)

    def highlight(self, index: Optional[int]) -> None:
        for i, chip in enumerate(self._chips):
            active = i == index
            chip.config(bg=theme.CHIP_ON_BG if active else theme.CHIP_BG,
                        fg=theme.CHIP_ON_FG if active else theme.CHIP_FG)
