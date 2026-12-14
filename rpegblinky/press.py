"""What a button's light does while the button is held.

The board does this itself: settings byte 5 is its display mode, and the Windows program
offers three of them. They are plain on and off, not a dimming. Until one is chosen here the
board's own mode is never touched. (Read from the Windows program; see docs/protocol.md for
what has been seen on real hardware.)
"""
import json
import os

FILE = "press.json"
MODES = {"Always on": 2, "Lights when pressed": 3, "Goes dark when pressed": 8}
ORDER = ("Always on", "Lights when pressed", "Goes dark when pressed")


def load(home):
    """The chosen mode's name, or None if none was ever chosen."""
    try:
        with open(os.path.join(home, FILE)) as f:
            name = json.load(f)["mode"]
        return name if name in MODES else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save(home, name):
    if name not in MODES:
        raise ValueError("%s is not one of: %s" % (name, ", ".join(ORDER)))
    path = os.path.join(home, FILE)
    with open(path + ".tmp", "w") as f:
        json.dump({"mode": name}, f)
    os.replace(path + ".tmp", path)


def describe(home):
    return load(home) or ORDER[0]


def next_mode(name):
    """The choice after this one, going round."""
    return ORDER[(ORDER.index(name if name in MODES else ORDER[0]) + 1) % len(ORDER)]


def wire(home):
    """The board's value for the chosen mode, or None if none was chosen."""
    return MODES.get(load(home))
