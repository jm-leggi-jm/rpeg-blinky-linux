"""Brightness saved with a palette: one level for the whole palette and one for each button.

They are kept beside the colors: BRIGHTNESS=50 for the palette and P1_BUTTON1_BRIGHTNESS=25
for a button, in percent. Both are applied here, in software, before the cabinet's own
brightness (brightness.py), so the three multiply. Full brightness is never written down.
"""
import re

from . import brightness, palettes

PALETTE = "BRIGHTNESS"
SUFFIX = "_BRIGHTNESS"
STEPS = brightness.LEVELS
_BUTTON = re.compile(r"^(P[1-4]_[A-Z0-9]+)_BRIGHTNESS$")


def _level(value):
    try:
        level = int(str(value).strip())
    except ValueError:
        return 100
    return level if brightness.LOWEST <= level <= 100 else 100


def read(pairs):
    """(the palette's level, {control: level}) from a palette's pairs; anything unreadable is full."""
    level, buttons = 100, {}
    for key, value in pairs.items():
        key = key.upper()
        if key == PALETTE:
            level = _level(value)
            continue
        match = _BUTTON.match(key)
        if match and _level(value) != 100:
            buttons[match.group(1)] = _level(value)
    return level, buttons


def write(level, buttons):
    """The pairs to save beside the colors."""
    pairs = {}
    if _level(level) != 100:
        pairs[PALETTE] = str(_level(level))
    for name, value in (buttons or {}).items():
        if _level(value) != 100:
            pairs[name.upper() + SUFFIX] = str(_level(value))
    return pairs


def dim(colors, level, buttons):
    """{control: rgb} dimmed by the palette's level and then each button's own."""
    return {name: brightness.scale(brightness.scale(rgb, level), (buttons or {}).get(name, 100))
            for name, rgb in colors.items()}


def lit(pairs):
    """A palette's pairs as the colors to show: palettes.to_colors(), dimmed as the palette says."""
    level, buttons = read(pairs)
    return dim(palettes.to_colors(pairs), level, buttons)


def step(level, direction):
    """The next step brighter (direction 1) or dimmer (-1), stopping at either end."""
    if direction > 0:
        higher = [s for s in STEPS if s > level]
        return higher[-1] if higher else STEPS[0]
    lower = [s for s in STEPS if s < level]
    return lower[0] if lower else STEPS[-1]
