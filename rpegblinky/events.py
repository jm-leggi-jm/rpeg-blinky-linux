"""Turn frontend events (game start/stop, menu highlight, screensaver) into LED colors.

Each event is its own short-lived process, like RPEGBlinky.exe on Windows. A
lock file keeps two of them off the board at once, and a sequence number lets
a burst of menu-highlight events collapse to the latest one.
"""
import contextlib
import fcntl
import json
import os
import re
import time

from . import defaults, dim, layout, levels, device, palettes, saver, wave

DEBOUNCE = 0.15          # seconds a menu highlight waits to see if another follows
LOCK_TIMEOUT = 12.0
DIM_SECONDS = 4.0       # one line over both players; the shorter patterns take SHORT of it,
SHORT = 0.6             # which keeps the dark spot moving at the same speed        # one pass of the dim animation
EVENTS = {                # name: number of required arguments
    "frontend-start": 0, "frontend-stop": 0, "game-start": 2, "game-stop": 0,
    "game-selected": 2, "system-selected": 1, "screensaver-start": 0, "screensaver-stop": 0,
}
_FRESH = {"seq": 0, "in_game": None, "selected_game": None, "selected_system": None,
          "screensaver": False, "stopped": False}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


@contextlib.contextmanager
def _locked(home):
    fd = os.open(os.path.join(home, "lock"), os.O_CREAT | os.O_RDWR, 0o644)
    try:
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise device.DeviceError("another lighting event is still running")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)


def _load(home):
    state = dict(_FRESH)
    try:
        with open(os.path.join(home, "session.json")) as f:
            state.update(json.load(f))
    except (FileNotFoundError, ValueError):
        pass
    return state


def _save(home, state):
    path = os.path.join(home, "session.json")
    with open(path + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(path + ".tmp", path)


RECENT = 10
NOT_REMEMBERED = ("pygame",)     # the editor itself is launched from here


def recent(home):
    """The last games launched, newest first: [[system, rom path], ...]."""
    try:
        with open(os.path.join(home, "recent.json")) as f:
            games = json.load(f)
        return [g for g in games if isinstance(g, list) and len(g) == 2][:RECENT]
    except (OSError, ValueError):
        return []


def _remember(home, system, rom):
    if system in NOT_REMEMBERED:
        return
    games = [[system, rom]] + [g for g in recent(home) if g != [system, rom]]
    path = os.path.join(home, "recent.json")
    try:
        with open(path + ".tmp", "w") as f:
            json.dump(games[:RECENT], f)
        os.replace(path + ".tmp", path)
    except OSError:
        pass


def menu_palette(home):
    """The CastleCade default: saved menu colors, the built-in theme if none were saved,
    or {} if they were switched off."""
    return levels.lit(defaults.castlecade(home))


def _view(home, state):
    """(colors to show, why). Empty colors mean the board's own."""
    if state["stopped"]:
        return {}, "Frontend closed. Using the board's colors."
    if state["in_game"]:
        pairs, source = layout.find(home, *state["in_game"])
        return levels.lit(pairs), source
    if state["screensaver"]:
        return {}, "Screensaver. Using the board's colors."
    if state["selected_game"]:
        pairs, source = layout.find(home, *state["selected_game"])
        colors = levels.lit(pairs)
        if colors:
            return colors, "Highlight preview: " + source
    # Highlighting a system in the carousel keeps the menu colors; a system's own
    # colors only show once one of its games is highlighted or launched.
    menu = menu_palette(home)
    return menu, "Menu palette" if menu else "Menu. Using the board's colors."


def _update(state, name, args):
    """Apply the event to the session. Returns False if the LEDs should be left as they are."""
    if name == "frontend-stop":
        seq = state["seq"]
        state.clear()
        state.update(_FRESH, seq=seq, stopped=True)
        return True
    state["stopped"] = False
    if name == "game-start":
        state["in_game"] = args[:2]
    elif name == "game-stop":
        state["in_game"] = None
    elif name == "game-selected":
        state["selected_game"], state["selected_system"] = args[:2], args[0]
        return not (state["in_game"] or state["screensaver"])
    elif name == "system-selected":
        state["selected_game"], state["selected_system"] = None, args[0]
        return not (state["in_game"] or state["screensaver"])
    elif name == "screensaver-start":
        state["screensaver"] = True
    elif name == "screensaver-stop":
        state["screensaver"] = False
    return True


def knock(home):
    """Tell a dim animation that is playing to stop: something newer wants the lights.
    Returns the new mark; an animation plays only while its own mark is the latest."""
    mark = "%d-%d" % (os.getpid(), time.monotonic_ns())
    path = os.path.join(home, "knock")
    try:
        with open("%s.%d.tmp" % (path, os.getpid()), "w") as f:
            f.write(mark)
        os.replace("%s.%d.tmp" % (path, os.getpid()), path)
    except OSError:
        pass
    return mark


def knocked(home):
    try:
        with open(os.path.join(home, "knock")) as f:
            return f.read()
    except OSError:
        return ""


class _Cut(Exception):
    pass


def play_dim(home, mark, open_boards=device.open_boards):
    """Play the dim animation once over the colors showing, unless something newer than
    `mark` has asked for the lights; stops within a frame when something does.
    The colors always come back. Returns True if it played to the end."""
    def wait(seconds):
        if knocked(home) != mark:
            raise _Cut()
        time.sleep(seconds)

    with _locked(home):
        if knocked(home) != mark:
            return False
        boards = open_boards()
        try:
            if not boards:
                return False
            pattern = dim.pattern(home) or "across"
            wave.play(boards, "dim", seconds=DIM_SECONDS * (1.0 if pattern == "across" else SHORT),
                      sleep=wait, pattern=pattern)
            return True
        except _Cut:
            return False
        finally:
            for board in boards:
                board.close()


def handle(home, name, args, open_boards=device.open_boards, sleep=time.sleep, detach=None):
    """Process one event; returns a line describing what happened.

    If the dim animation is due it plays before this returns, or, given `detach`, the
    mark is handed to detach(mark) to play it elsewhere with play_dim.
    """
    if name not in EVENTS:
        raise ValueError("unknown event %s (known: %s)" % (name, ", ".join(sorted(EVENTS))))
    if len(args) < EVENTS[name]:
        raise ValueError("%s needs %d argument(s)" % (name, EVENTS[name]))

    mark = knock(home)
    with _locked(home):
        state = _load(home)
        refresh = _update(state, name, args)
        if name == "game-start":
            _remember(home, args[0], args[1])
        state["seq"] += 1
        mine = state["seq"]
        _save(home, state)
    if not refresh:
        return "%s noted; LEDs left as they are" % name
    if name in ("game-selected", "system-selected"):
        sleep(DEBOUNCE)

    with _locked(home):
        state = _load(home)
        if state["seq"] != mine:
            return "%s superseded by a newer event" % name
        colors, source = _view(home, state)
        resting = state["screensaver"] and not state["in_game"] and not state["stopped"]
        changed = _show(home, colors, open_boards, saver.idle(home) if resting else None)
    if dim.plays(home, name) and args[0] not in NOT_REMEMBERED:
        try:
            detach(mark) if detach else play_dim(home, mark, open_boards)
        except (device.DeviceError, OSError) as error:
            _note(home, "dim animation: %s" % error)
    return "%s. %d LEDs changed." % (source.rstrip("."), changed)


def _note(home, message):
    try:
        with open(os.path.join(home, "rpegblinky.log"), "a") as f:
            f.write("%s  note: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def _show(home, colors, open_boards, idle=None):
    """Put colors (or, if empty, the board's own) on the board. Caller holds the lock."""
    boards = open_boards()
    try:
        if not boards:
            raise device.DeviceError("no RPEG x Brook lighting interface found")
        backup = os.path.join(home, "active-colors.json")
        changed = device.apply(boards, colors, backup) if colors else device.restore(boards, backup)
        if idle:
            device.animate(boards, backup, idle)
        for warning in (device.last_warning, device.press_warning):
            if warning:
                _note(home, warning)
        return changed
    finally:
        for board in boards:
            board.close()


def preview(home, colors, open_boards=device.open_boards):
    """Show colors chosen in the editor, without changing what the frontend session remembers."""
    knock(home)
    with _locked(home):
        return _show(home, colors, open_boards)


def refresh(home, open_boards=device.open_boards):
    """Show again whatever the frontend session calls for (after a preview or a saved edit)."""
    with _locked(home):
        colors, source = _view(home, _load(home))
        return "%s. %d LEDs changed." % (source.rstrip("."), _show(home, colors, open_boards))
