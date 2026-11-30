"""
guitar_tuner/gui/replay_tab.py
==============================
Note replay tab: play reference tones (A1..C6 or the open strings) with selectable timbre and looping.
"""
import tkinter as tk
from tkinter import ttk

from ..audio import AudioPlayer, get_synthesizer, synthesizer_names
from ..core.notes import Note
from ..state import TunerState
from . import theme

REPLAY_NOTES = [Note(m) for m in range(33, 85)]  # A1 .. C6
DEFAULT_NOTE = Note.parse("E2")


class NoteReplayTab(ttk.Frame):
    def __init__(self, master, state: TunerState, player: AudioPlayer, **kwargs):
        super().__init__(master, padding=12, **kwargs)
        self.state = state
        self.player = player
        self.note = DEFAULT_NOTE

        self.note_label = ttk.Label(self, font=(theme.FONT_FAMILY, 54, "bold"), anchor="center")
        self.note_label.pack(fill="x", pady=(8, 0))
        self.freq_label = ttk.Label(self, font=(theme.FONT_FAMILY, 12), anchor="center")
        self.freq_label.pack(fill="x", pady=(0, 10))

        self._build_note_selector()
        self._build_options()
        self._build_actions()

        self.strings_box = ttk.LabelFrame(self, text="Open Strings of Active Tuning (click to select and play)",
                                          padding=10)
        self.strings_box.pack(fill="x", padx=20, pady=16)

        state.subscribe(lambda _state: self.refresh())
        self.refresh()

    def _build_note_selector(self) -> None:
        row = ttk.Frame(self)
        row.pack(pady=8)
        ttk.Button(row, text="\u25c0 \u22121 Semitone", command=lambda: self.step(-1)).pack(side="left", padx=5)
        self.note_var = tk.StringVar(value=self.note.label)
        combo = ttk.Combobox(row, textvariable=self.note_var, values=[n.label for n in REPLAY_NOTES],
                             state="readonly", width=7, font=(theme.FONT_FAMILY, 11))
        combo.pack(side="left", padx=5)
        combo.bind("<<ComboboxSelected>>", lambda _e: self.select_note(Note.parse(self.note_var.get())))
        ttk.Button(row, text="+1 Semitone \u25b6", command=lambda: self.step(1)).pack(side="left", padx=5)

    def _build_options(self) -> None:
        box = ttk.LabelFrame(self, text="Sound & Playback Settings", padding=12)
        box.pack(fill="x", padx=20, pady=12)
        grid = ttk.Frame(box)
        grid.pack()

        ttk.Label(grid, text="Timbre / Waveform:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.synth_var = tk.StringVar(value=synthesizer_names()[0])
        ttk.Combobox(grid, textvariable=self.synth_var, values=synthesizer_names(),
                     state="readonly", width=16).grid(row=0, column=1, sticky="w", padx=6, pady=4)

        self.loop_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(grid, text="Loop Repetition", variable=self.loop_var).grid(
            row=0, column=2, sticky="w", padx=16, pady=4)

        ttk.Label(grid, text="Delay between loops (s):").grid(row=0, column=3, sticky="w", padx=6, pady=4)
        self.interval_var = tk.DoubleVar(value=1.0)
        ttk.Spinbox(grid, from_=0.1, to=10.0, increment=0.5, textvariable=self.interval_var, width=5).grid(
            row=0, column=4, sticky="w", padx=6, pady=4)

    def _build_actions(self) -> None:
        row = ttk.Frame(self)
        row.pack(pady=8)
        ttk.Button(row, text="\u25b6  Play Tone", command=self.play).pack(side="left", padx=8)
        ttk.Button(row, text="\u25a0  Stop", command=self.player.stop).pack(side="left", padx=8)

    def refresh(self) -> None:
        """Rebuild the open-string buttons and frequency labels for the active tuning."""
        for widget in self.strings_box.winfo_children():
            widget.destroy()
        for string in self.state.strings:
            ttk.Button(
                self.strings_box,
                text=f"{string.label} ({string.frequency_hz:.1f} Hz)",
                command=lambda note=string.note: self.play_note(note),
            ).pack(side="left", padx=4, pady=4)
        self.select_note(self.note)

    def select_note(self, note: Note) -> None:
        self.note = Note(note.midi)
        self.note_var.set(self.note.label)
        self.note_label.config(text=self.note.label)
        self.freq_label.config(text=f"{self.frequency:.2f} Hz")

    @property
    def frequency(self) -> float:
        return self.state.reference.frequency(self.note)

    def step(self, semitones: int) -> None:
        lowest, highest = REPLAY_NOTES[0].midi, REPLAY_NOTES[-1].midi
        self.select_note(Note(max(lowest, min(highest, self.note.midi + semitones))))

    def play_note(self, note: Note) -> None:
        self.select_note(note)
        self.play()

    def play(self) -> None:
        try:
            interval = float(self.interval_var.get())
        except (tk.TclError, ValueError):
            interval = 1.0
        self.player.play(self.frequency, get_synthesizer(self.synth_var.get()),
                         loop=self.loop_var.get(), interval_sec=interval)
