"""
guitar_tuner/audio/input.py
===========================
Live microphone capture from sounddevice.InputStream into a thread-safe ring buffer.
"""
import logging
import threading
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
import sounddevice as sd

from .devices import DEFAULT_DEVICE_NAME, device_label

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StreamInfo:
    """Describes the input stream that was actually opened."""
    requested_index: Optional[int]
    device_index: Optional[int]
    device_name: str
    sample_rate: int
    channels: int

    @property
    def used_fallback(self) -> bool:
        return self.device_index != self.requested_index


class AudioInputError(RuntimeError):
    """No input device could be opened. ``attempts`` lists (device name, reason) for each try."""

    def __init__(self, attempts: List[Tuple[str, str]]):
        self.attempts = attempts
        details = "\n".join(f"\u2022 {name}: {reason}" for name, reason in attempts) or "No input devices found."
        super().__init__(f"Could not open any audio input device.\n{details}")


class LiveAudioInput:
    """Manages audio capture from sounddevice.InputStream into a thread-safe ring buffer."""

    def __init__(self, buffer_size: int = 8192, block_size: int = 1024, backend=sd):
        self.buffer_size = buffer_size
        self.block_size = block_size
        self.sample_rate = 44100
        self.device_index: Optional[int] = None
        self.ring_buffer = np.zeros(self.buffer_size, dtype=np.float32)
        self.lock = threading.Lock()
        self.stream = None
        self._backend = backend
        self._is_active = False

    def _audio_callback(self, indata, frames, time_info, status):
        # Mix multi-channel input down to mono
        data = np.mean(indata, axis=1) if indata.ndim > 1 else indata
        n_samples = len(data)
        with self.lock:
            if n_samples >= self.buffer_size:
                self.ring_buffer[:] = data[-self.buffer_size:]
            else:
                self.ring_buffer = np.roll(self.ring_buffer, -n_samples)
                self.ring_buffer[-n_samples:] = data

    def _candidates(self, device_idx: Optional[int]) -> List[Optional[int]]:
        """Requested device first, then the system default, then every other input device."""
        candidates: List[Optional[int]] = [device_idx]
        if device_idx is not None:
            candidates.append(None)
        try:
            candidates += [i for i, d in enumerate(self._backend.query_devices())
                           if d.get("max_input_channels", 0) > 0 and i != device_idx]
        except Exception as e:
            log.warning("Could not list input devices: %s", e)
        return candidates

    def start(self, device_idx: Optional[int] = None) -> StreamInfo:
        """
        Open the requested input (None = system default), falling back to other devices.
        Returns the stream actually opened; raises AudioInputError if none works.
        """
        if self._is_active:
            self.stop()

        attempts: List[Tuple[str, str]] = []
        for dev in self._candidates(device_idx):
            name = DEFAULT_DEVICE_NAME if dev is None else f"Device {dev}"
            try:
                info = self._backend.query_devices(dev) if dev is not None \
                    else self._backend.query_devices(kind="input")
                name = device_label(self._backend, info) if dev is not None \
                    else f"{DEFAULT_DEVICE_NAME} ({info.get('name', 'unknown')})"
                sample_rate = int(info.get("default_samplerate", 44100)) or 44100
                channels = min(2, max(1, int(info.get("max_input_channels", 1))))
                with self.lock:
                    self.ring_buffer.fill(0.0)
                self.stream = self._backend.InputStream(
                    device=dev,
                    samplerate=sample_rate,
                    channels=channels,
                    dtype="float32",
                    blocksize=self.block_size,
                    callback=self._audio_callback,
                )
                self.stream.start()
            except Exception as e:
                attempts.append((name, str(e) or type(e).__name__))
                self._close_stream()
                continue

            self.sample_rate = sample_rate
            self.device_index = dev
            self._is_active = True
            stream_info = StreamInfo(device_idx, dev, name, sample_rate, channels)
            if stream_info.used_fallback:
                log.warning("Input device %s unavailable; using %s", device_idx, name)
            return stream_info

        self._is_active = False
        raise AudioInputError(attempts)

    def _close_stream(self) -> None:
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    def stop(self) -> None:
        self._is_active = False
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                log.error("Error stopping audio stream: %s", e)
            finally:
                self.stream = None

    def is_running(self) -> bool:
        return self._is_active and self.stream is not None and self.stream.active

    def get_latest_buffer(self) -> Tuple[np.ndarray, int]:
        with self.lock:
            buf = self.ring_buffer.copy()
        return buf, self.sample_rate

