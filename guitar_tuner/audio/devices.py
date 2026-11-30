"""
guitar_tuner/audio/devices.py
=============================
Discovery of audio input devices, with rescanning for hot-plugged hardware.
"""
import logging
from dataclasses import dataclass
from typing import List, Optional

import sounddevice as sd

log = logging.getLogger(__name__)

DEFAULT_DEVICE_NAME = "Default System Input"


@dataclass(frozen=True)
class AudioDevice:
    index: Optional[int]  # None = system default input
    name: str


DEFAULT_INPUT = AudioDevice(None, DEFAULT_DEVICE_NAME)


def device_label(backend, info) -> str:
    """Display name for a device: '<name> (<host API>)'."""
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
        """
        Rescan the devices. PortAudio only enumerates hardware when initialised, so it is
        restarted first; callers must close any open stream before refreshing.
        """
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
                    devices.append(AudioDevice(idx, device_label(self._backend, info)))
        except Exception as e:
            log.error("Error querying audio devices: %s", e)
        return devices
