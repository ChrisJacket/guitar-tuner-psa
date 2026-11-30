"""Audio device discovery, live microphone capture, note synthesis, and playback."""
import logging
import threading
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import sounddevice as sd
from scipy.signal import lfilter

log = logging.getLogger(__name__)

DEFAULT_DEVICE_NAME = "Default System Input"
DEFAULT_SAMPLE_RATE = 44100


@dataclass(frozen=True)
class AudioDevice:
    index: Optional[int]
    name: str


DEFAULT_INPUT = AudioDevice(None, DEFAULT_DEVICE_NAME)


def _device_label(backend, info: dict) -> str:
    try:
        api_name = backend.query_hostapis(info.get("hostapi", 0)).get("name", "Unknown API")
    except Exception:
        api_name = "Unknown API"
    return f"{info.get('name', 'Unknown device')} ({api_name})"


class DeviceCatalog:
    """Input devices offered to the user; the system default always comes first."""

    def __init__(self, backend=sd):
        self._backend = backend
        self._devices: List[AudioDevice] = self._query()

    @property
    def devices(self) -> List[AudioDevice]:
        return list(self._devices)

    def refresh(self) -> List[AudioDevice]:
        try:
            self._backend._terminate()
            self._backend._initialize()
        except Exception as e:
            log.warning("Could not re-initialise the audio backend: %s", e)
        self._devices = self._query()
        return self.devices

    def find(self, name: str) -> Optional[AudioDevice]:
        return next((d for d in self._devices if d.name == name), None)

    def name_of(self, index: Optional[int]) -> Optional[str]:
        return next((d.name for d in self._devices if d.index == index), None)

    def _query(self) -> List[AudioDevice]:
        devices = [DEFAULT_INPUT]
        try:
            for idx, info in enumerate(self._backend.query_devices()):
                if info.get("max_input_channels", 0) > 0:
                    devices.append(AudioDevice(idx, _device_label(self._backend, info)))
        except Exception as e:
            log.error("Error querying audio devices: %s", e)
        return devices


@dataclass(frozen=True)
class StreamInfo:
    requested_index: Optional[int]
    device_index: Optional[int]
    device_name: str
    sample_rate: int
    channels: int

    @property
    def used_fallback(self) -> bool:
        return self.device_index != self.requested_index


class AudioInputError(RuntimeError):
    def __init__(self, attempts: List[Tuple[str, str]]):
        self.attempts = attempts
        details = "\n".join(f"\u2022 {name}: {reason}" for name, reason in attempts) or "No input devices found."
        super().__init__(f"Could not open any audio input device.\n{details}")


class LiveAudioInput:
    """Captures microphone input from sounddevice.InputStream into a thread-safe ring buffer."""

    def __init__(self, buffer_size: int = 8192, block_size: int = 1024, backend=sd):
        self.buffer_size = buffer_size
        self.block_size = block_size
        self.sample_rate = DEFAULT_SAMPLE_RATE
        self.ring_buffer = np.zeros(buffer_size, dtype=np.float32)
        self.lock = threading.Lock()
        self.stream = None
        self._backend = backend

    def _audio_callback(self, indata, _frames, _time_info, _status):
        data = np.mean(indata, axis=1) if indata.ndim > 1 else indata
        n = len(data)
        with self.lock:
            if n >= self.buffer_size:
                self.ring_buffer[:] = data[-self.buffer_size:]
            else:
                self.ring_buffer = np.roll(self.ring_buffer, -n)
                self.ring_buffer[-n:] = data

    def _candidates(self, device_idx: Optional[int]) -> List[Optional[int]]:
        candidates: List[Optional[int]] = [device_idx]
        if device_idx is not None:
            candidates.append(None)
        try:
            candidates += [
                i for i, d in enumerate(self._backend.query_devices())
                if d.get("max_input_channels", 0) > 0 and i != device_idx
            ]
        except Exception as e:
            log.warning("Could not list input devices: %s", e)
        return candidates

    def start(self, device_idx: Optional[int] = None) -> StreamInfo:
        self.stop()
        attempts: List[Tuple[str, str]] = []
        for dev in self._candidates(device_idx):
            name = DEFAULT_DEVICE_NAME if dev is None else f"Device {dev}"
            try:
                info = self._backend.query_devices(dev) if dev is not None else self._backend.query_devices(kind="input")
                name = _device_label(self._backend, info) if dev is not None \
                    else f"{DEFAULT_DEVICE_NAME} ({info.get('name', 'unknown')})"
                sample_rate = int(info.get("default_samplerate", DEFAULT_SAMPLE_RATE)) or DEFAULT_SAMPLE_RATE
                channels = min(2, max(1, int(info.get("max_input_channels", 1))))
                with self.lock:
                    self.ring_buffer.fill(0.0)
                self.stream = self._backend.InputStream(
                    device=dev, samplerate=sample_rate, channels=channels,
                    dtype="float32", blocksize=self.block_size, callback=self._audio_callback,
                )
                self.stream.start()
            except Exception as e:
                attempts.append((name, str(e) or type(e).__name__))
                self.stop()
                continue

            self.sample_rate = sample_rate
            return StreamInfo(device_idx, dev, name, sample_rate, channels)
        raise AudioInputError(attempts)

    def stop(self) -> None:
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                log.error("Error stopping audio stream: %s", e)
            finally:
                self.stream = None

    def get_latest_buffer(self) -> Tuple[np.ndarray, int]:
        with self.lock:
            return self.ring_buffer.copy(), self.sample_rate


# ---------------------------------------------------------------------------
# Reference tone synthesis & background playback
# ---------------------------------------------------------------------------

def _normalize(wave: np.ndarray, peak: float) -> np.ndarray:
    max_val = np.max(np.abs(wave)) if len(wave) else 0.0
    return wave / max_val * peak if max_val > 1e-5 else wave


def _fade(wave: np.ndarray, sample_rate: int, attack_s: float = 0.0, release_s: float = 0.0) -> np.ndarray:
    wave = wave.copy()
    attack = min(int(sample_rate * attack_s), len(wave) // 4)
    release = min(int(sample_rate * release_s), len(wave) // 4)
    if attack > 0:
        wave[:attack] *= np.linspace(0, 1, attack)
    if release > 0:
        wave[-release:] *= np.linspace(1, 0, release)
    return wave


def _synth_sine(freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    t = np.arange(int(sample_rate * 1.5)) / sample_rate
    return _fade(0.5 * np.sin(2 * np.pi * freq * t), sample_rate, attack_s=0.02, release_s=0.1).astype(np.float32)


def _synth_harmonics(freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    t = np.arange(int(sample_rate * 1.8)) / sample_rate
    wave = np.zeros_like(t)
    for mult, amp, decay in ((1.0, 0.50, 1.0), (2.0, 0.30, 1.4), (3.0, 0.18, 1.9),
                             (4.0, 0.10, 2.5), (5.0, 0.05, 3.2), (6.0, 0.02, 4.0)):
        if freq * mult < sample_rate / 2.0:
            wave += amp * np.sin(2 * np.pi * freq * mult * t) * np.exp(-decay * t)
    return _fade(_normalize(wave, 0.6), sample_rate, release_s=0.05).astype(np.float32)


def _synth_plucked(freq: float, sample_rate: int = DEFAULT_SAMPLE_RATE) -> np.ndarray:
    """Karplus-Strong plucked string with allpass fractional-delay tuning."""
    period = sample_rate / freq
    n_delay = int(np.floor(period - 0.6))
    if n_delay < 2:
        return _synth_harmonics(freq, sample_rate)

    frac = period - 0.5 - n_delay
    omega = 2.0 * np.pi * freq / sample_rate
    c = float(np.sin(omega * (1.0 - frac) / 2.0) / np.sin(omega * (1.0 + frac) / 2.0))

    total = int(sample_rate * 2.0)
    excitation = np.zeros(total)
    burst = np.random.default_rng().uniform(-1.0, 1.0, min(n_delay, total))
    excitation[:len(burst)] = burst - np.mean(burst)

    ap_b, ap_a = np.array([c, 1.0]), np.array([1.0, c])
    history = n_delay + 1
    y = np.zeros(history + total)
    zi = np.zeros(1)
    for start in range(0, total, n_delay):
        length = min(n_delay, total - start)
        pos = history + start
        avg = 0.5 * (y[pos - n_delay:pos - n_delay + length] + y[pos - n_delay - 1:pos - n_delay - 1 + length])
        filtered, zi = lfilter(ap_b, ap_a, avg, zi=zi)
        y[pos:pos + length] = excitation[start:start + length] + 0.994 * filtered
    return _fade(_normalize(y[history:], 0.65), sample_rate, release_s=0.05).astype(np.float32)


SYNTHESIZERS: Dict[str, Callable[[float, int], np.ndarray]] = {
    "Harmonics": _synth_harmonics,
    "Sine": _synth_sine,
    "Plucked String": _synth_plucked,
}


def synthesizer_names() -> List[str]:
    return list(SYNTHESIZERS)


class AudioPlayer:
    """Plays a synthesized note on a worker thread, optionally looping with a delay."""

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE, backend=sd):
        self.sample_rate = sample_rate
        self._backend = backend
        self._lock = threading.Lock()
        self._stop_event: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None

    def play(self, freq: float, synth_name: str, loop: bool = False, interval_sec: float = 1.0) -> None:
        self.stop()
        stop_event = threading.Event()
        synth_fn = SYNTHESIZERS.get(synth_name, _synth_harmonics)
        thread = threading.Thread(
            target=self._run, args=(stop_event, freq, synth_fn, loop, max(0.0, interval_sec)), daemon=True
        )
        with self._lock:
            self._stop_event, self._thread = stop_event, thread
        thread.start()

    def _run(self, stop_event: threading.Event, freq: float, synth_fn, loop: bool, interval_sec: float) -> None:
        try:
            audio = synth_fn(freq, self.sample_rate)
            duration = len(audio) / self.sample_rate
            while not stop_event.is_set():
                with self._lock:
                    if stop_event.is_set():
                        return
                    self._backend.play(audio, samplerate=self.sample_rate)
                if stop_event.wait(duration) or not loop or stop_event.wait(interval_sec):
                    return
        except Exception:
            log.exception("Audio playback failed")

    def stop(self) -> None:
        with self._lock:
            stop_event, thread = self._stop_event, self._thread
            self._stop_event, self._thread = None, None
            if stop_event is None:
                return
            stop_event.set()
            try:
                self._backend.stop()
            except Exception as e:
                log.warning("Could not stop audio output: %s", e)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=0.5)
