"""
guitar_tuner/dsp/utils.py
=========================
Small numeric helpers shared by the DSP components.
"""
from typing import Tuple

import numpy as np


def compute_rms(signal: np.ndarray) -> float:
    """Root Mean Square amplitude (0 for an empty signal)."""
    if len(signal) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(signal, dtype=np.float64))))


def parabolic_interpolation(array: np.ndarray, x: int) -> Tuple[float, float]:
    """Refine the extremum at index ``x`` with a parabola. Returns (refined_x, value)."""
    if x <= 0 or x >= len(array) - 1:
        return float(x), float(array[x])

    alpha, beta, gamma = float(array[x - 1]), float(array[x]), float(array[x + 1])
    denom = alpha - 2.0 * beta + gamma
    if abs(denom) < 1e-12:
        return float(x), beta

    delta = 0.5 * (alpha - gamma) / denom
    return float(x + delta), float(beta - 0.25 * (alpha - gamma) * delta)
