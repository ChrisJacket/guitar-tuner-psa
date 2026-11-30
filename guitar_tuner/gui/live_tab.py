"""
guitar_tuner/gui/live_tab.py
============================
Live tuner tab: microphone capture, pitch detection, readout, level meter and spectrum.
"""
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from ..audio import AudioInputError, DeviceCatalog, LiveAudioInput, StreamInfo
from ..audio.devices import DEFAULT_INPUT
from ..core.hold import ReadingHold
from ..core.reading import StringMatcher, TuningReading
from ..core.smoothing import PitchSmoother
from ..dsp import PitchDetector, SpectrumAnalyzer, compute_rms
from ..state import TunerState
from . import theme
from .plots import SpectrumPlot
from .readout import Readout

IDLE_MESSAGE = "Press \u201cStart listening\u201d and pluck a string"
LISTENING_MESSAGE = "Listening\u2026 pluck a string"


class LiveTunerTab(ttk.Frame):
    TICK_MS = 50            # ~20 Hz refresh
    HOLD_SECONDS = 1.2      # keep the last reading visible after the note stops
    FULL_SCALE_RMS = 0.05   # RMS that fills the level bar

    def __init__(
        self,
        master,
        state: TunerState,
        audio_input: LiveAudioInput,
        devices: DeviceCatalog,
        detector: PitchDetector,
        spectrum_analyzer: SpectrumAnalyzer,
        matcher: StringMatcher,
        on_highlight: Callable[[Optional[int]], None],
        **kwargs,
    ):
        super().__init__(master, padding=10, **kwargs)
        self.state = state
        self.audio_input = audio_input
        self.devices = devices
        self.detector = detector
        self.spectrum_analyzer = spectrum_analyzer
        self.matcher = matcher
        self.on_highlight = on_highlight

        self.running = False
        self._after_id: Optional[str] = None
        self.hold = ReadingHold(self.HOLD_SECONDS)
        self.smoother = PitchSmoother()

        self._build_controls()
        self.readout = Readout(self)
        self.readout.pack(fill="x", pady=(4, 4))
        self.readout.clear(IDLE_MESSAGE)

        self.spectrum = SpectrumPlot(self, spectrum_analyzer.min_freq, spectrum_analyzer.max_freq)
        self.spectrum.pack(fill="both", expand=True)
        self.spectrum.set_strings(state.strings)
        state.subscribe(lambda s: self.spectrum.set_strings(s.strings))

    def _build_controls(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 4))

        self.toggle_button = ttk.Button(bar, text="Start listening", command=self.toggle)
        self.toggle_button.pack(side="left")

        ttk.Label(bar, text="Input Device:").pack(side="left", padx=(14, 4))
        self.device_var = tk.StringVar(value=DEFAULT_INPUT.name)
        self.device_combo = ttk.Combobox(bar, textvariable=self.device_var, state="readonly", width=34)
        self.device_combo.pack(side="left", padx=4)
        self.device_combo.bind("<<ComboboxSelected>>", self._on_device_changed)
        self._populate_devices()
        self.refresh_button = ttk.Button(bar, text="\u27f3", width=3, command=self.refresh_devices)
        self.refresh_button.pack(side="left")

        ttk.Label(bar, text="Mic Level:").pack(side="left", padx=(12, 4))
        self.level_bar = ttk.Progressbar(bar, orient="horizontal", length=80, mode="determinate")
        self.level_bar.pack(side="left")

        self.status_label = ttk.Label(self, text="Ready.", foreground=theme.MUTED)
        self.status_label.pack(fill="x", pady=(0, 2))

    def _populate_devices(self) -> None:
        self.device_combo.config(values=[d.name for d in self.devices.devices])

    def _selected_device(self) -> Optional[int]:
        device = self.devices.find(self.device_var.get())
        return device.index if device else None

    def refresh_devices(self) -> None:
        """Rescan input devices, keeping the selection if it still exists."""
        was_running = self.running
        if was_running:
            self.stop()  # the audio backend cannot be re-initialised with an open stream
        selected = self.device_var.get()
        self.devices.refresh()
        self._populate_devices()
        lost = self.devices.find(selected) is None
        if lost:
            self.device_var.set(DEFAULT_INPUT.name)
        if was_running:
            self.start()
        if lost:
            self.status_label.config(text=f"\u201c{selected}\u201d is no longer available \u2014 "
                                          f"switched to {DEFAULT_INPUT.name}.", foreground=theme.AMBER)
        elif not was_running:
            count = len(self.devices.devices) - 1
            self.status_label.config(text=f"Device list refreshed: {count} input device(s) found.",
                                     foreground=theme.MUTED)

    def _on_device_changed(self, _event=None) -> None:
        if self.running:
            self.start()

    def toggle(self) -> None:
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self) -> None:
        self._cancel_tick()
        try:
            info = self.audio_input.start(self._selected_device())
        except AudioInputError as e:
            self.stop()
            self.status_label.config(text="No input device available.", foreground=theme.RED)
            messagebox.showerror("Audio Error", f"{e}\n\nCheck that a microphone is connected and not in use "
                                                "by another application.", parent=self)
            return
        self.running = True
        self.hold.reset()
        self.smoother.reset()
        self.readout.clear(LISTENING_MESSAGE)
        self.toggle_button.config(text="Stop listening")
        self.report_stream(info)
        self._tick()

    def report_stream(self, info: StreamInfo) -> None:
        """Show which device is in use, flagging (and selecting) a fallback device."""
        if info.used_fallback:
            fallback_name = self.devices.name_of(info.device_index)
            if fallback_name is not None:
                self.device_var.set(fallback_name)
            self.status_label.config(text=f"Selected device unavailable \u2014 using {info.device_name}",
                                     foreground=theme.AMBER)
        else:
            self.status_label.config(text=f"Listening on {info.device_name}\u2026", foreground=theme.GREEN)

    def stop(self) -> None:
        self._cancel_tick()
        self.running = False
        self.hold.reset()
        self.smoother.reset()
        self.audio_input.stop()
        self.toggle_button.config(text="Start listening")
        self.status_label.config(text="Stopped.", foreground=theme.STOPPED)
        self.level_bar["value"] = 0
        self.readout.clear(IDLE_MESSAGE)
        self.on_highlight(None)
        self.spectrum.clear()

    def _cancel_tick(self) -> None:
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None

    def _tick(self) -> None:
        self._after_id = None
        if not self.running:
            return
        buffer, sample_rate = self.audio_input.get_latest_buffer()
        self.process_buffer(buffer, sample_rate, time.monotonic())
        self._after_id = self.after(self.TICK_MS, self._tick)

    def process_buffer(self, buffer, sample_rate: int, now: float) -> Optional[TuningReading]:
        """Analyse one audio buffer and update all live visuals."""
        rms = compute_rms(buffer)
        self.level_bar["value"] = min(100.0, rms / self.FULL_SCALE_RMS * 100.0)

        pitch = self.smoother.update(self.detector.detect(buffer, sample_rate))
        reading = self.matcher.match(pitch, self.state.strings)
        freqs, mags = self.spectrum_analyzer.compute(buffer, sample_rate)
        self.spectrum.update_spectrum(freqs, mags)

        was_showing = self.hold.current is not None
        displayed = self.hold.update(reading, now)
        if reading is not None:
            self.readout.show(reading)
            self.on_highlight(reading.string.index)
            self.spectrum.show_reading(reading)
        elif displayed is None and was_showing:
            # Hold expired: clear every reading-related visual together
            self.smoother.reset()
            self.readout.clear(LISTENING_MESSAGE)
            self.on_highlight(None)
            self.spectrum.clear_reading()
        self.spectrum.redraw()
        return reading
