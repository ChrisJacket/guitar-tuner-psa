"""
guitar_tuner/audio/player.py
============================
Background playback of synthesized notes with optional looping.
"""
import logging
import threading
from typing import Optional

import sounddevice as sd

from .synth import DEFAULT_SAMPLE_RATE, Synthesizer

log = logging.getLogger(__name__)


class _Playback:
    """One play() request: its own stop token, so an old worker can never affect a newer one."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.finished = threading.Event()
        self.thread: Optional[threading.Thread] = None


class AudioPlayer:
    """Plays a synthesized note on a worker thread, optionally repeating it with a delay."""

    JOIN_TIMEOUT_S = 0.5

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE, backend=sd):
        self.sample_rate = sample_rate
        self._backend = backend
        # Serialises backend play/stop calls with stop requests
        self._lock = threading.Lock()
        self._current: Optional[_Playback] = None

    def is_playing(self) -> bool:
        with self._lock:
            playback = self._current
        return playback is not None and not playback.finished.is_set()

    def play(self, freq: float, synth: Synthesizer, loop: bool = False, interval_sec: float = 1.0) -> None:
        self.stop()
        playback = _Playback()
        playback.thread = threading.Thread(
            target=self._run, args=(playback, freq, synth, loop, max(0.0, interval_sec)), daemon=True
        )
        with self._lock:
            self._current = playback
        playback.thread.start()

    def _run(self, playback: _Playback, freq: float, synth: Synthesizer, loop: bool, interval_sec: float) -> None:
        try:
            audio = synth.generate(freq, self.sample_rate)
            duration = len(audio) / self.sample_rate
            while True:
                with self._lock:
                    if playback.stop_event.is_set():
                        return
                    self._backend.play(audio, samplerate=self.sample_rate)
                if playback.stop_event.wait(duration) or not loop:
                    return
                if playback.stop_event.wait(interval_sec):
                    return
        except Exception:
            log.exception("Audio playback failed")
        finally:
            playback.finished.set()

    def stop(self) -> None:
        with self._lock:
            playback, self._current = self._current, None
            if playback is None:
                return
            playback.stop_event.set()
            try:
                self._backend.stop()
            except Exception as e:
                log.warning("Could not stop audio output: %s", e)
        if playback.thread is not None and playback.thread is not threading.current_thread():
            playback.thread.join(timeout=self.JOIN_TIMEOUT_S)
