"""How bright RPEG Blinky's colors are: every color is dimmed before it is sent to the board.

This is done here, in software. The board also has a brightness value of its own (settings
byte 7); its range is not known, so `rpegctl brightness board N` only tries one out as a live
setting and nothing here depends on it.
"""
import json
import os

FILE = "brightness.json"
LEVELS = (100, 75, 50, 25, 10)     # percent; the steps the editor offers
LOWEST = 5


def load(home):
    try:
        with open(os.path.join(home, FILE)) as f:
            level = json.load(f)["level"]
        if type(level) is int and LOWEST <= level <= 100:
            return level
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return 100


def save(home, level):
    if type(level) is not int or not LOWEST <= level <= 100:
        raise ValueError("brightness goes from %d to 100" % LOWEST)
    path = os.path.join(home, FILE)
    with open(path + ".tmp", "w") as f:
        json.dump({"level": level}, f)
    os.replace(path + ".tmp", path)


def scale(rgb, level):
    """rgb dimmed to level percent. A part that was lit stays at least barely lit."""
    if level >= 100:
        return tuple(rgb)
    return tuple(max(1, (value * level + 50) // 100) if value else 0 for value in rgb)


def next_level(level):
    """The editor's next step down, going back to full after the lowest."""
    lower = [step for step in LEVELS if step < level]
    return lower[0] if lower else LEVELS[0]
