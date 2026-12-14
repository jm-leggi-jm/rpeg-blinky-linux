"""What the lights do during Batocera's screensaver: one of the board's own animations.

The board runs the animation itself once nothing has been touched for the wait. The choice is
sent as a live setting each time the screensaver starts; it is never saved to the board.
"""
import json
import os

FILE = "screensaver.json"
EFFECTS = {"Rainbow": 5, "Breathing": 4, "Pastel": 7, "Off": 1}   # the board's idle effect codes
WAITS = (15, 30, 45, 60)                                          # seconds; the board has no shorter wait
DEFAULT = {"effect": "Rainbow", "wait": 15}


def load(home):
    try:
        with open(os.path.join(home, FILE)) as f:
            data = json.load(f)
        if data["effect"] in EFFECTS and data["wait"] in WAITS:
            return {"effect": data["effect"], "wait": data["wait"]}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return dict(DEFAULT)


def save(home, effect, wait):
    if effect not in EFFECTS or wait not in WAITS:
        raise ValueError("the board has no %s after %s seconds" % (effect, wait))
    path = os.path.join(home, FILE)
    with open(path + ".tmp", "w") as f:
        json.dump({"effect": effect, "wait": wait}, f)
    os.replace(path + ".tmp", path)


def idle(home):
    """(idle effect code, idle wait) to give the board while the screensaver runs."""
    chosen = load(home)
    return EFFECTS[chosen["effect"]], chosen["wait"]


def describe(home):
    chosen = load(home)
    return "Off" if chosen["effect"] == "Off" else "%s after %d seconds" % (chosen["effect"], chosen["wait"])


def _after(choices, value):
    choices = list(choices)
    return choices[(choices.index(value) + 1) % len(choices)]


def next_effect(effect):
    return _after(EFFECTS, effect)


def next_wait(wait):
    return _after(WAITS, wait)
