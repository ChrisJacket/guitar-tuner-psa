"""Live tuner tab: microphone capture, pitch detection, readout, level meter, and spectrum."""
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional

from ..app import TunerState
from ..audio import DEFAULT_INPUT, AudioInputError, DeviceCatalog, LiveAudioInput, StreamInfo
from ..dsp import PitchSmoother, compute_rms, compute_spectrum, detect_pitch
from ..music import TuningReading, match_string
from . import theme
from .plots import SpectrumPlot
from .readout import Readout

IDLE_MESSAGE = "Press \u201cStart listening\u201d and pluck a string"
LISTENING_MESSAGE = "Listening\u2026 pluck a string"


class LiveTunerTab(ttk.Frame):
    TICK_MS = 50
    HOLD_SECONDS = 1.2
    FULL_SCALE_RMS = 0.05
    MIN_FREQ = 40.0
    MAX_FREQ = 700.0

    def __init__(
        self,
        master,
        state: TunerState,
        audio_input: LiveAudioInput,
        devices: DeviceCatalog,
        on_highlight: Callable[[Optional[int]], None],
        **kwargs,
    ):
        super().__init__(master, padding=10, **kwargs)
        self.state = state
        self.audio_input = audio_input
        self.devices = devices
        self.on_highlight = on_highlight

        self.running = False
        self._after_id: Optional[str] = None
        self._held_reading: Optional[TuningReading] = None
        self._held_at: float = 0.0
        self.smoother = PitchSmoother()

        self._build_controls()
        self.readout = Readout(self)
        self.readout.pack(fill="x", pady=(4, 4))
        self.readout.clear(IDLE_MESSAGE)

        self.spectrum = SpectrumPlot(self, self.MIN_FREQ, self.MAX_FREQ)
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
        self.device_combo.bind("<<ComboboxSelected>>", lambda _e: self.start() if self.running else None)
        self._populate_devices()
        ttk.Button(bar, text="\u27f3", width=3, command=self.refresh_devices).pack(side="left")

        ttk.Label(bar, text="Mic Level:").pack(side="left", padx=(12, 4))
        self.level_bar = ttk.Progressbar(bar, orient="horizontal", length=80, mode="determinate")
        self.level_bar.pack(side="left")

        self.status_label = ttk.Label(self, text="Ready.", foreground=theme.MUTED)
        self.status_label.pack(fill="x", pady=(0, 2))

    def _populate_devices(self) -> None:
        self.device_combo.config(values=[d.name for d in self.devices.devices])

    def refresh_devices(self) -> None:
        was_running = self.running
        if was_running:
            self.stop()
        selected = self.device_var.get()
        self.devices.refresh()
        self._populate_devices()
        lost = self.devices.find(selected) is None
        if lost:
            self.device_var.set(DEFAULT_INPUT.name)
        if was_running:
            self.start()
        if lost:
            self.status_label.config(
                text=f"\u201c{selected}\u201d is no longer available \u2014 switched to {DEFAULT_INPUT.name}.",
                foreground=theme.AMBER,
            )
        elif not was_running:
            count = len(self.devices.devices) - 1
            self.status_label.config(text=f"Device list refreshed: {count} input device(s) found.",
                                     foreground=theme.MUTED)

    def toggle(self) -> None:
        self.stop() if self.running else self.start()

    def start(self) -> None:
        self._cancel_tick()
        device = self.devices.find(self.device_var.get())
        try:
            info = self.audio_input.start(device.index if device else None)
        except AudioInputError as e:
            self.stop()
            self.status_label.config(text="No input device available.", foreground=theme.RED)
            messagebox.showerror("Audio Error", f"{e}\n\nCheck that a microphone is connected and not in use "
                                                "by another application.", parent=self)
            return
        self.running = True
        self._held_reading = None
        self.smoother.reset()
        self.readout.clear(LISTENING_MESSAGE)
        self.toggle_button.config(text="Stop listening")
        self._report_stream(info)
        self._tick()

    def _report_stream(self, info: StreamInfo) -> None:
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
        self._held_reading = None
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
        self.level_bar["value"] = min(100.0, compute_rms(buffer) / self.FULL_SCALE_RMS * 100.0)

        pitch = self.smoother.update(detect_pitch(buffer, sample_rate))
        reading = match_string(pitch, self.state.strings)
        freqs, mags = compute_spectrum(buffer, sample_rate, min_freq=self.MIN_FREQ, max_freq=self.MAX_FREQ)
        self.spectrum.update_spectrum(freqs, mags)

        was_showing = self._held_reading is not None
        if reading is not None:
            self._held_reading, self._held_at = reading, now
            self.readout.show(reading)
            self.on_highlight(reading.string.index)
            self.spectrum.show_reading(reading)
        elif was_showing and now - self._held_at >= self.HOLD_SECONDS:
            self._held_reading = None
            self.smoother.reset()
            self.readout.clear(LISTENING_MESSAGE)
            self.on_highlight(None)
            self.spectrum.clear_reading()
        self.spectrum.redraw()
        return reading
