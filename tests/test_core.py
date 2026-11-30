"""Headless unit tests for core music, DSP, storage, and application state."""
import os
import tempfile
import unittest

import numpy as np

from guitar_tuner.app import build_state
from guitar_tuner.dsp import compute_rms, detect_pitch
from guitar_tuner.music import DEFAULT_A4_HZ, Tuning, cents_between, clamp_a4


class TestMusic(unittest.TestCase):
    def test_clamp_a4(self):
        self.assertEqual(clamp_a4(440.0), 440.0)
        self.assertEqual(clamp_a4(300.0), 415.0)
        self.assertEqual(clamp_a4(500.0), 466.0)

    def test_cents_between(self):
        self.assertAlmostEqual(cents_between(440.0, 440.0), 0.0, places=6)
        self.assertAlmostEqual(cents_between(880.0, 440.0), 1200.0, places=6)
        self.assertAlmostEqual(cents_between(220.0, 440.0), -1200.0, places=6)

    def test_standard_tuning_frequencies(self):
        tuning = Tuning.from_formula("E standard", "6-String", "E A D G B E")
        strings = tuning.strings(DEFAULT_A4_HZ)
        self.assertEqual(len(strings), 6)
        self.assertAlmostEqual(strings[0].frequency_hz, 82.4069, places=3)
        self.assertAlmostEqual(strings[-1].frequency_hz, 329.6276, places=3)


class TestDSP(unittest.TestCase):
    def test_detect_pitch_sine_waves(self):
        sr = 44100
        t = np.arange(8192) / sr
        for target_hz in (82.41, 110.0, 440.0):
            signal = 0.5 * np.sin(2.0 * np.pi * target_hz * t)
            detected = detect_pitch(signal, sr)
            self.assertIsNotNone(detected)
            self.assertAlmostEqual(detected, target_hz, delta=1.5)

    def test_detect_pitch_silence(self):
        sr = 44100
        silence = np.zeros(4096)
        self.assertIsNone(detect_pitch(silence, sr))
        self.assertEqual(compute_rms(silence), 0.0)


class TestAppState(unittest.TestCase):
    def test_build_and_persist_state(self):
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        presets_src = os.path.join(repo_root, "tunings.json")
        with open(presets_src, "r", encoding="utf-8") as f:
            presets_content = f.read()

        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, "tunings.json"), "w", encoding="utf-8") as f:
                f.write(presets_content)

            state = build_state(tmpdir)
            self.assertEqual(len(state.strings), 6)
            state.set_a4(442.0)
            self.assertTrue(state.save())

            reloaded = build_state(tmpdir)
            self.assertAlmostEqual(reloaded.a4_hz, 442.0, places=6)


if __name__ == "__main__":
    unittest.main()
