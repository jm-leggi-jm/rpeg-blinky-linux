"""Find RPEG x Brook lighting interfaces on Linux and change LED colors."""
import base64
import json
import os
import select
import time

from . import brightness, press, protocol as p

BOARD_IDS = {(0x0C12, 0x01F3), (0x0C12, 0x01F4)}   # the 0416:A316 bootloader is never opened
TIMEOUT = 0.8
# Controls that keep the board's own color when a palette leaves them out.
KEEP_WHEN_OMITTED = ("_EB1", "_EB2", "_GUIDE", "_TRACKBALL", "_JOYSTICK")


class DeviceError(Exception):
    """The board is missing, silent, or did not do what was asked."""


class FdTransport:
    """65-byte frames over a hidraw file descriptor.

    hidraw wants the report id (0) in front of what we write and leaves it off
    what we read, so reads get it put back.
    """

    def __init__(self, fd):
        self.fd = fd

    def write(self, frame):
        os.write(self.fd, frame)

    def read(self, timeout):
        ready, _, _ = select.select([self.fd], [], [], max(timeout, 0))
        if not ready:
            raise TimeoutError("no report from the board")
        data = os.read(self.fd, p.FRAME)
        return b"\0" + data if len(data) == p.FRAME - 1 else data

    def close(self):
        os.close(self.fd)


class Board:
    """One player's lighting interface."""

    def __init__(self, transport, path=""):
        self.transport = transport
        self.path = path

    def close(self):
        self.transport.close()

    def _ask(self, request):
        try:
            self.transport.write(request)
            deadline = time.monotonic() + TIMEOUT
            while True:
                reply = self.transport.read(deadline - time.monotonic())
                if len(reply) == p.FRAME and reply[0] == 0 and reply[1] == request[1]:
                    return reply
        except (TimeoutError, OSError) as error:
            raise DeviceError("%s: no answer from the board (%s)" % (self.path, error))

    def _parsed(self, parse, *args):
        try:
            return parse(*args)
        except p.ProtocolError as error:
            raise DeviceError("%s: %s" % (self.path, error))

    def identity(self):
        return self._parsed(p.parse_identity, self._ask(p.identity_request()))

    def settings(self):
        return self._parsed(p.parse_settings, self._ask(p.settings_request()))

    def read_led(self, slot):
        return self._parsed(p.parse_led, self._ask(p.led_read_request(slot)), slot)

    def write_led(self, frame):
        """Send an LED write frame and check the board kept the colors."""
        slot = frame[5]
        try:
            self.transport.write(frame)
        except OSError as error:
            raise DeviceError("%s: write failed (%s)" % (self.path, error))
        if not p.same_colors(self.read_led(slot).raw, frame):
            raise DeviceError("%s: LED %d did not keep the requested color" % (self.path, slot + 1))

    def send_led(self, frame):
        """Send an LED write frame without reading it back: for animation frames, where speed
        matters and the colors are put back, checked, afterwards."""
        try:
            self.transport.write(frame)
        except OSError as error:
            raise DeviceError("%s: write failed (%s)" % (self.path, error))

    def write_settings(self, frame):
        """Send a settings write frame and check the board took it and changed nothing else."""
        try:
            self.transport.write(frame)
        except OSError as error:
            raise DeviceError("%s: write failed (%s)" % (self.path, error))
        if self.settings().raw[5:13] != frame[5:13]:
            raise DeviceError("%s: the board did not confirm the setting" % self.path)

    def set_led(self, slot, rgb):
        self.write_led(p.led_write(self.read_led(slot).raw, rgb))


def by_player(boards):
    players = {}
    for board in boards:
        player = board.identity()
        if player in players:
            raise DeviceError("two interfaces both report player %d" % player)
        players[player] = board
    return players


def _load(state_path):
    try:
        with open(state_path) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def _save(state_path, entries):
    tmp = state_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(entries, f)
    os.replace(tmp, state_path)


HELD = (2, 0)          # idle mode, idle time RPEGBlinky sets while it owns the lights
last_warning = ""      # set by apply()/restore() when the idle hold could not be changed
press_warning = ""     # likewise, when the press mode could not be changed


def _journal(state_path):
    return os.path.join(os.path.dirname(state_path), "idle-hold.json")


def hold(boards, journal_path, target=HELD):
    """Stop the board falling idle (and repainting its saved colors) while ours are showing.

    Each player's own idle mode and time are written to `journal_path` before the first change.
    With another `target` the board is given that idle mode and time instead (the screensaver's
    animation); release() puts the board's own back either way.
    """
    target = tuple(target)
    saved = _load(journal_path)
    known = {entry["player"]: entry for entry in saved}
    todo, new = [], False
    for player, board in sorted(by_player(boards).items()):
        settings = board.settings()
        if player not in known:
            known[player] = {"player": player, "idle_mode": settings.idle_effect,
                             "idle_time": settings.idle_delay}
            saved.append(known[player])
            new = True
        if known[player].get("set", list(HELD)) != list(target):
            known[player]["set"] = list(target)
            new = True
        if (settings.idle_effect, settings.idle_delay) != target:
            todo.append((board, settings))
    if new:
        _save(journal_path, saved)
    for board, settings in todo:
        board.write_settings(p.settings_write(settings.raw, *target))


def _keep(path, entries):
    """Write the entries still waiting for their board, or remove the file when none are."""
    if entries:
        _save(path, entries)
    else:
        os.remove(path)


def release(boards, journal_path):
    """Give each player back the idle mode and time saved by hold().

    A player whose board is not connected stays in the journal for when it returns.
    """
    saved = _load(journal_path)
    if not saved:
        return
    players = by_player(boards)
    for entry in saved:
        board = players.get(entry["player"])
        if board is None:
            continue
        settings = board.settings()
        original = (entry["idle_mode"], entry["idle_time"])
        ours = (HELD, tuple(entry.get("set", HELD)))      # only undo what we set ourselves
        if (settings.idle_effect, settings.idle_delay) in ours and original != (settings.idle_effect, settings.idle_delay):
            board.write_settings(p.settings_write(settings.raw, *original))
    _keep(journal_path, [e for e in saved if e["player"] not in players])


def animate(boards, state_path, target):
    """Let the board run its own idle animation: `target` is (idle mode, idle time)."""
    _idle(lambda b, journal: hold(b, journal, target), boards, state_path)


def _press_journal(state_path):
    return os.path.join(os.path.dirname(state_path), "press-mode.json")


def hold_press(boards, journal_path, mode):
    """Put the boards in display mode `mode` (2 always on, 3 lit when pressed, 8 dark when pressed).

    Each player's own mode is written to `journal_path` before its first change. A board whose
    mode is not one of those three is in some state we do not understand, and is left alone.
    """
    saved = _load(journal_path)
    known = {entry["player"]: entry for entry in saved}
    todo, new = [], False
    for player, board in sorted(by_player(boards).items()):
        settings = board.settings()
        if settings.activity not in p.PRESS_MODES:
            continue
        if player not in known:
            if settings.activity == mode:
                continue
            known[player] = {"player": player, "mode": settings.activity}
            saved.append(known[player])
            new = True
        if known[player].get("set") != mode:
            known[player]["set"] = mode
            new = True
        if settings.activity != mode:
            todo.append((board, settings))
    if new:
        _save(journal_path, saved)
    for board, settings in todo:
        board.write_settings(p.display_write(settings.raw, mode))


def release_press(boards, journal_path):
    """Give each player back the display mode saved by hold_press(), if it is still what we set."""
    saved = _load(journal_path)
    if not saved:
        return
    players = by_player(boards)
    for entry in saved:
        board = players.get(entry["player"])
        if board is None:
            continue
        settings = board.settings()
        if settings.activity == entry.get("set") and settings.activity != entry["mode"] \
                and entry["mode"] in p.PRESS_MODES:
            board.write_settings(p.display_write(settings.raw, entry["mode"]))
    _keep(journal_path, [e for e in saved if e["player"] not in players])


def _press(boards, state_path, holding):
    """Set or give back the press mode; a board that refuses is reported, not fatal."""
    global press_warning
    try:
        mode = press.wire(os.path.dirname(state_path)) if holding else None
        if mode is not None:
            hold_press(boards, _press_journal(state_path), mode)
        elif not holding:
            release_press(boards, _press_journal(state_path))
    except DeviceError as error:
        press_warning = "the board's press mode could not be changed (%s)" % error


def _idle(action, boards, state_path):
    global last_warning
    try:
        action(boards, _journal(state_path))
    except DeviceError as error:
        last_warning = "the board's idle setting could not be changed (%s)" % error


def apply(boards, palette, state_path, others="black"):
    """Show `palette` ({"P1_BUTTON1": (r, g, b), ...}) on the boards.

    The board's original colors are saved to `state_path` before the first
    change so restore() can put them back. Returns the number of LEDs changed.
    Controls the palette leaves out go black (joystick, trackball, EB1/EB2 and
    Guide keep the board's color), or are left untouched with others="keep".
    Nothing here writes to the board's permanent memory.
    """
    global last_warning, press_warning
    last_warning = press_warning = ""
    _idle(hold, boards, state_path)
    _press(boards, state_path, True)
    level = brightness.load(os.path.dirname(state_path))
    palette = {name.upper(): brightness.scale(rgb, level) for name, rgb in palette.items()}
    backup = _load(state_path)
    originals = {(e["player"], e["slot"]): base64.b64decode(e["report"]) for e in backup}
    edits = []
    for player, board in sorted(by_player(boards).items()):
        for slot in range(board.settings().led_count):
            current = board.read_led(slot)
            name = p.control_name(player, current.button)
            if name is None:
                continue
            original = originals.get((player, slot))
            if name in palette:
                frame = p.led_write(current.raw, palette[name])
            elif others == "keep":
                continue
            elif name.endswith(KEEP_WHEN_OMITTED):
                if original is None:
                    continue
                frame = p.led_restore(current.raw, original)
            else:
                frame = p.led_write(current.raw, (0, 0, 0))
            if p.same_colors(frame, current.raw):
                continue
            if original is None:
                backup.append({"player": player, "slot": slot, "button": current.button,
                               "report": base64.b64encode(current.raw).decode("ascii")})
            edits.append((board, frame))
    if not edits:
        return 0
    _save(state_path, backup)
    try:
        for board, frame in edits:
            board.write_led(frame)
    except DeviceError as error:
        try:
            restore(boards, state_path)
        except DeviceError as second:
            raise DeviceError("%s; putting the original colors back also failed: %s" % (error, second))
        raise
    return len(edits)


def restore(boards, state_path):
    """Put back the colors saved by apply(). Returns the number of LEDs changed.

    Colors saved for a player whose board is not connected stay saved for when it returns.
    """
    global last_warning, press_warning
    last_warning = press_warning = ""
    backup = _load(state_path)
    if not backup:
        _idle(release, boards, state_path)
        _press(boards, state_path, False)
        return 0
    players = by_player(boards)
    changed = 0
    for entry in backup:
        board = players.get(entry["player"])
        if board is None:
            continue                # kept in the backup for when that board returns
        original = base64.b64decode(entry["report"])
        current = board.read_led(entry["slot"])
        if current.button != entry["button"]:
            raise DeviceError("LED wiring changed since the colors were saved; not restoring")
        if not p.same_colors(current.raw, original):
            board.write_led(p.led_restore(current.raw, original))
            changed += 1
    _keep(state_path, [e for e in backup if e["player"] not in players])
    _idle(release, boards, state_path)
    _press(boards, state_path, False)
    return changed


def report_bits(descriptor):
    """(input bits, output bits, uses report ids) of a HID report descriptor."""
    size = count = in_bits = out_bits = 0
    ids = False
    i = 0
    while i < len(descriptor):
        head = descriptor[i]
        if head == 0xFE:                       # long item
            i += 3 + descriptor[i + 1] if i + 1 < len(descriptor) else 3
            continue
        n = (0, 1, 2, 4)[head & 3]
        value = int.from_bytes(descriptor[i + 1:i + 1 + n], "little")
        tag = head & 0xFC
        if tag == 0x74:
            size = value
        elif tag == 0x94:
            count = value
        elif tag == 0x84:
            ids = True
        elif tag == 0x80:
            in_bits += size * count
        elif tag == 0x90:
            out_bits += size * count
        i += 1 + n
    return in_bits, out_bits, ids


def find_hidraw(sys_root="/sys/class/hidraw", dev_root="/dev"):
    """Device paths of every lighting interface: right USB id, 64-byte reports, no report ids."""
    try:
        names = sorted(os.listdir(sys_root))
    except FileNotFoundError:
        return []
    found = []
    for name in names:
        base = os.path.join(sys_root, name, "device")
        try:
            with open(os.path.join(base, "uevent")) as f:
                fields = dict(line.strip().split("=", 1) for line in f if "=" in line)
            _, vid, pid = fields["HID_ID"].split(":")
            if (int(vid, 16), int(pid, 16)) not in BOARD_IDS:
                continue
            with open(os.path.join(base, "report_descriptor"), "rb") as f:
                if report_bits(f.read()) != (512, 512, False):
                    continue
        except (OSError, KeyError, ValueError):
            continue
        found.append(os.path.join(dev_root, name))
    return found


def open_boards():
    boards = []
    for path in find_hidraw():
        try:
            boards.append(Board(FdTransport(os.open(path, os.O_RDWR)), path))
        except OSError as error:
            for board in boards:
                board.close()
            raise DeviceError("cannot open %s: %s" % (path, error))
    return boards
