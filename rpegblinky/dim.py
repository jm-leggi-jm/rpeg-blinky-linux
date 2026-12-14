"""When the dim animation (a dark spot crossing the colors now showing) plays on its own.

Chosen with "Dim animation" on the editor's home screen. The animation is sent light by
light from the cabinet; nothing about it is saved to the board.
"""
import json
import os

FILE = "dim.json"
ORDER = ("One after the other", "In sync", "Crossing", "Off")
DEFAULT = ORDER[0]
# How the two players move, as rpegblinky.wave names it. It plays at game start only.
PATTERNS = {"One after the other": "across", "In sync": "sync", "Crossing": "cross"}


def load(home):
    try:
        with open(os.path.join(home, FILE)) as f:
            name = json.load(f)["when"]
        return name if name in ORDER else DEFAULT
    except (OSError, ValueError, KeyError, TypeError):
        return DEFAULT


def save(home, name):
    if name not in ORDER:
        raise ValueError("%s is not one of: %s" % (name, ", ".join(ORDER)))
    path = os.path.join(home, FILE)
    with open(path + ".tmp", "w") as f:
        json.dump({"when": name}, f)
    os.replace(path + ".tmp", path)


def describe(home):
    return load(home)


def next_mode(name):
    """The choice after this one, going round."""
    return ORDER[(ORDER.index(name if name in ORDER else DEFAULT) + 1) % len(ORDER)]


def plays(home, event):
    """Is the animation due on this event? Only a game starting plays it."""
    return event == "game-start" and load(home) in PATTERNS


def pattern(home):
    """The chosen movement, or None when it is off."""
    return PATTERNS.get(load(home))
