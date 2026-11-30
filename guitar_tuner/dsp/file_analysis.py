"""
guitar_tuner/dsp/file_analysis.py
=================================
Offline, frame-by-frame pitch analysis of audio files.
"""
from dataclasses import dataclass
from typing import Optional

import numpy as np
import soundfile as sf

from .pitch import PitchDetector, YinPitchDetector
from .utils import compute_rms


@dataclass(frozen=True)
class FileAnalysisResult:
    times: np.ndarray            # frame centre timestamps (s)
    pitches: np.ndarray          # detected f0 per frame (NaN when unvoiced)
    dominant_hz: Optional[float]  # overall pitch estimate

    @property
    def has_pitch(self) -> bool:
        return self.dominant_hz is not None


class AudioFileAnalyzer:
    """Runs a pitch detector over overlapping frames and estimates the dominant pitch."""

    def __init__(self, detector: PitchDetector = None, frame_size: int = 4096, hop_size: int = 1024):
        self.detector = detector or YinPitchDetector()
        self.frame_size = frame_size
        self.hop_size = hop_size

    def analyze(self, filepath: str) -> FileAnalysisResult:
        data, sample_rate = sf.read(filepath, dtype="float32")
        return self.analyze_signal(data, sample_rate)

    def analyze_signal(self, data: np.ndarray, sample_rate: int) -> FileAnalysisResult:
        if data.ndim > 1:
            data = np.mean(data, axis=1)

        frame_size, hop_size = self.frame_size, self.hop_size
        if len(data) < frame_size:
            frame_size = len(data)
            hop_size = max(1, frame_size // 2)

        times, pitches, energies = [], [], []
        if frame_size > 0:
            for start in range(0, len(data) - frame_size + 1, hop_size):
                frame = data[start:start + frame_size]
                pitch = self.detector.detect(frame, sample_rate)
                times.append((start + frame_size / 2.0) / sample_rate)
                energies.append(compute_rms(frame))
                pitches.append(np.nan if pitch is None else pitch)

        pitches_arr = np.array(pitches, dtype=np.float64)
        return FileAnalysisResult(
            times=np.array(times, dtype=np.float64),
            pitches=pitches_arr,
            dominant_hz=self._dominant_pitch(pitches_arr, np.array(energies)),
        )

    @staticmethod
    def _dominant_pitch(pitches: np.ndarray, energies: np.ndarray) -> Optional[float]:
        valid = ~np.isnan(pitches)
        if not np.any(valid):
            return None
        valid_pitches, valid_energies = pitches[valid], energies[valid]
        # Use the louder half of voiced frames to ignore the decaying tail and noise
        if len(valid_energies) > 4:
            loud = valid_energies >= np.percentile(valid_energies, 50)
            if np.any(loud):
                valid_pitches = valid_pitches[loud]
        return float(np.median(valid_pitches))
