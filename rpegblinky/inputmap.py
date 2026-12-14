"""Which joystick button does what in the on-cabinet editor, kept in an editable file."""
import json
import os

ACTIONS = ("select", "back", "save", "menu", "jump")
DEFAULT = {
    "buttons": {"0": "select", "1": "back", "2": "jump", "3": "menu",
                "6": "menu", "7": "save", "8": "menu", "9": "save"},
    "axis_x": 0, "axis_y": 1, "dead_zone": 0.5,
}
FILE = "editor-input.json"
# Batocera's names for the buttons behind each action (its B is south, A east, Y west, X north).
NAMES = {"select": "South", "back": "East", "jump": "West", "menu": "North", "save": "Start",
         "letter_prev": "L1", "letter_next": "R1"}
# The same names for the panel's lights: 1-3 are the top row, 4-6 the bottom row.
PANEL_NAMES = {"BUTTON1": "West", "BUTTON2": "North", "BUTTON3": "L1",
               "BUTTON4": "South", "BUTTON5": "East", "BUTTON6": "R1"}


class Mapping:
    def __init__(self, data):
        self.buttons = {str(k): v for k, v in data.get("buttons", {}).items() if v in ACTIONS}
        self.axis_x = data.get("axis_x", 0)
        self.axis_y = data.get("axis_y", 1)
        self.dead_zone = float(data.get("dead_zone", 0.5))

    def button(self, index):
        return self.buttons.get(str(index))

    def axis(self, index, value):
        if abs(value) < self.dead_zone:
            return None
        if index == self.axis_x:
            return "left" if value < 0 else "right"
        if index == self.axis_y:
            return "up" if value < 0 else "down"
        return None

    def hat(self, value):
        x, y = value
        if y:
            return "up" if y > 0 else "down"
        if x:
            return "left" if x < 0 else "right"
        return None

    def label(self, action):
        """What to call the button for an action in the on-screen hints."""
        return NAMES.get(action, "(not set)")


def load(home):
    path = os.path.join(home, FILE)
    try:
        with open(path) as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("buttons", {}), dict):
            raise ValueError
        return Mapping(data)
    except FileNotFoundError:
        try:
            os.makedirs(home, exist_ok=True)
            with open(path, "w") as f:
                json.dump(DEFAULT, f, indent=2)
        except OSError:
            pass
    except (OSError, ValueError):
        pass
    return Mapping(DEFAULT)


BATOCERA_INPUT = "/userdata/system/configs/emulationstation/es_input.cfg"
_OPPOSITE = {"up": "down", "left": "right"}
# L1 and R1. "l2"/"r2" too: on CastleCade's encoder R1 was saved as R2 in Batocera.
BUTTON_ACTIONS = {"pageup": "letter_prev", "pagedown": "letter_next", "l2": "letter_prev", "r2": "letter_next"}
# Batocera's own menus: B is OK and A is back. Select and the hotkey are never used here.
FACE_ACTIONS = {"b": "select", "a": "back", "y": "jump", "x": "menu", "start": "save"}
RESERVED = ("hotkey", "select")
PANEL_MAKER = "120c"      # Brook, who make the cabinet's encoder: bytes 4-5 of an SDL controller id


def is_panel(guid):
    """Whether a controller is the cabinet's own encoder, which keeps its button numbers."""
    return (guid or "").lower()[8:12] == PANEL_MAKER


class Pad:
    """The directions (and L1/R1) Batocera's controller settings give one controller."""

    def __init__(self, entries, buttons=None, triggers=None, faces=None):
        self.entries = entries          # [(direction, kind, id, value)]
        self.buttons = buttons or {}    # {button number: action}
        self.faces = faces or {}        # {button number: action}, by Batocera's button names
        self.triggers = triggers or []  # [(axis number, value, action)]: L1/R1 saved on a trigger

    def button(self, n):
        return self.buttons.get(n)

    def face(self, n):
        """What a face button or Start does in the editor, by its name in Batocera. None for
        Select and the hotkey, and for a button that shares its number with either."""
        return self.faces.get(n)

    def pulled(self, axis, dead_zone, state):
        """Actions of triggers pulled since the last call. state: a dict kept per controller.

        A trigger fires once per pull. One already pulled when first read waits for a release.
        """
        actions = []
        for n, value, action in self.triggers:
            v = axis(n)
            pushed = abs(v) >= dead_zone and (v > 0) == (value > 0)
            if pushed and state.get(n) is False:
                actions.append(action)
            state[n] = pushed
        return actions

    def read(self, axis, hat, button, dead_zone):
        """Direction held now, or None. axis/hat/button read the controller by number."""
        for direction, kind, n, value in self.entries:
            if kind == "axis":
                v = axis(n)
                if abs(v) >= dead_zone and (v > 0) == (value > 0):
                    return direction
            elif kind == "hat":
                x, y = hat(n)
                held = (1 if y > 0 else 0) | (2 if x > 0 else 0) | (4 if y < 0 else 0) | (8 if x < 0 else 0)
                if held & value:
                    return direction
            elif kind == "button" and button(n):
                return direction
        return None


def load_batocera(path=BATOCERA_INPUT):
    """Batocera's controller settings: {("guid", id) or ("name", name): Pad}. {} if unreadable."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return {}
    pads = {}
    for device in root.iter("inputConfig"):
        if device.get("type") != "joystick":
            continue
        dpad, analog, buttons, triggers, faces, reserved = [], [], {}, [], {}, set()
        for item in device.iter("input"):
            name, kind = item.get("name", ""), item.get("type")
            try:
                n, value = int(item.get("id")), int(item.get("value"))
            except (TypeError, ValueError):
                continue
            if name in ("up", "down", "left", "right") and kind in ("axis", "hat", "button"):
                dpad.append((name, kind, n, value))
            elif name in BUTTON_ACTIONS and kind == "button":
                if name in ("pageup", "pagedown") or n not in buttons:     # L1/R1 win a shared button
                    buttons[n] = BUTTON_ACTIONS[name]
            elif name in BUTTON_ACTIONS and kind == "axis" and n not in [t[0] for t in triggers]:
                triggers.append((n, value, BUTTON_ACTIONS[name]))
            elif name in FACE_ACTIONS and kind == "button":
                faces[n] = FACE_ACTIONS[name]
            elif name in RESERVED and kind == "button":
                reserved.add(n)
            elif name in ("joystick1up", "joystick1left") and kind == "axis":
                toward = name[len("joystick1"):]
                analog += [(toward, kind, n, value), (_OPPOSITE[toward], kind, n, -value)]
        if dpad or analog:
            faces = {n: action for n, action in faces.items() if n not in reserved}
            pad = Pad(dpad + analog, buttons, triggers, faces)
            pads.setdefault(("guid", (device.get("deviceGUID") or "").lower()), pad)
            pads.setdefault(("name", device.get("deviceName")), pad)
    return pads


def batocera_pad(pads, guid, name):
    """The Pad Batocera has for a controller, matched by its id, then by its name. None if none."""
    return pads.get(("guid", (guid or "").lower())) or pads.get(("name", name))


class Settle:
    """Ignores any axis or hat that is already pushed when the editor first sees it.

    Pedals and triggers rest at one end of their travel, which reads as a stick held
    up (or left) forever. Such an input only counts once it has been seen centred.
    """

    def __init__(self):
        self._live = {}

    def live(self, key, pushed):
        """Whether this input should be listened to now. pushed: past the dead zone."""
        if key not in self._live or not pushed:
            self._live[key] = self._live.get(key, False) or not pushed
        return self._live[key]

    def ignored(self):
        return [key for key, live in self._live.items() if not live]


class TypingGuard:
    """Keeps a controller's buttons from typing while a palette is being named.

    On the cabinet each panel button also arrives as a keyboard letter (South as "b", West as
    "y", L1 as "l"). A key that comes within a moment of a controller press, either side of it,
    is dropped. A key on its own, from a real keyboard, is typed after a wait too short to see.
    """

    HOLD = 0.06      # how long a key waits for a controller press to turn up
    AFTER = 0.3      # how long after a controller press keys are still dropped

    def __init__(self):
        self._waiting = []          # [(when, key)]
        self._pressed = None

    def key(self, key, now):
        """A keyboard key arrived. False if it is dropped at once."""
        if self._pressed is not None and 0 <= now - self._pressed <= self.AFTER:
            return False
        self._waiting.append((now, key))
        return True

    def pad(self, now):
        """A controller button was pressed. Returns the waiting keys it drops."""
        self._pressed = now
        dropped, self._waiting = [key for _, key in self._waiting], []
        return dropped

    def due(self, now):
        """The keys that have waited long enough, in the order they arrived."""
        ready = [key for when, key in self._waiting if now - when >= self.HOLD]
        self._waiting = [(when, key) for when, key in self._waiting if now - when < self.HOLD]
        return ready


class Repeater:
    """Turns a held stick direction into repeated moves, then pages after a long hold."""

    def __init__(self, delay=0.4, interval=0.08, page_after=2.0):
        self.delay, self.interval, self.page_after = delay, interval, page_after
        self.held = None
        self.since = self.next = 0.0

    def update(self, direction, now):
        if direction != self.held:
            self.held, self.since, self.next = direction, now, now + self.delay
            return [direction] if direction else []
        if direction is None or now < self.next:
            return []
        self.next = now + self.interval
        if direction in ("up", "down") and now - self.since >= self.page_after:
            return ["page_" + direction]
        return [direction]
