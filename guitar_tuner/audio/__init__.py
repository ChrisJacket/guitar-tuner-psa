"""
guitar_tuner/audio
==================
Audio hardware I/O and tone synthesis.
"""
from .devices import AudioDevice, DeviceCatalog
from .input import AudioInputError, LiveAudioInput, StreamInfo
from .player import AudioPlayer
from .synth import (
    HarmonicSynthesizer,
    KarplusStrongSynthesizer,
    SineSynthesizer,
    Synthesizer,
    get_synthesizer,
    synthesizer_names,
)

__all__ = [
    "AudioDevice",
    "DeviceCatalog",
    "AudioInputError",
    "LiveAudioInput",
    "StreamInfo",
    "AudioPlayer",
    "Synthesizer",
    "SineSynthesizer",
    "HarmonicSynthesizer",
    "KarplusStrongSynthesizer",
    "get_synthesizer",
    "synthesizer_names",
]
