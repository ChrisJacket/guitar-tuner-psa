"""
guitar_tuner/gui/theme.py
=========================
Shared colours, fonts and colour rules for the GUI components.
"""
from ..core.reading import IN_TUNE_CENTS

FONT_FAMILY = "Helvetica"

# Tuning status colours
GREEN = "#2ecc71"
AMBER = "#f39c12"
RED = "#e74c3c"
BLUE = "#3498db"
HINT_OK = "#1e9e55"
HINT_BAD = "#c0392b"
MUTED = "#666666"
STOPPED = "#888888"

# String chips
CHIP_BG, CHIP_FG = "#e4e4ea", "#222222"
CHIP_ON_BG, CHIP_ON_FG = GREEN, "#ffffff"

# Dark plot / meter palette
FIGURE_BG = "#1e1e24"
AXES_BG = "#121216"
METER_BG = "#1b1b1f"
GRID = "#2b2b35"
SPINE = "#444444"
AXIS_LABEL = "#cccccc"
TICK = "#aaaaaa"
REFERENCE_LINE = "#555566"

CLOSE_CENTS = 15.0


def deviation_color(cents: float) -> str:
    """Green when in tune, amber when close, red otherwise."""
    abs_cents = abs(cents)
    if abs_cents <= IN_TUNE_CENTS:
        return GREEN
    return AMBER if abs_cents <= CLOSE_CENTS else RED
