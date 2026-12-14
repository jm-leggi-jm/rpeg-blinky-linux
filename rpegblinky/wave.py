"""Short panel animations played by sending LED colors quickly, then putting the colors back.

Nothing here is a board feature: each frame is ordinary LED writes (docs/protocol.md), nothing
is saved on the board, and the colors that were showing are always written back at the end.
The rainbow is the one RPEGBlinky 2.29 to 2.31 played at startup, from its leftover recovery
code; how smooth any of this looks depends on how fast the real board takes LED writes, which
`rpegctl animate` exists to find out.
"""
import threading
import time

from . import device, protocol as p

KINDS = ("rainbow", "dim")
# across: one line over player 1, then player 2. sync: every player at the same time.
# cross: the same, with every second player running backwards.
PATTERNS = ("across", "sync", "cross")
WIDTH, CORE = 0.2, 0.04     # dim: how far the fade reaches, and the part that is fully dark


def rainbow(position, t):
    """Color of the button at `position` (0 to 1 across the panel) at time `t` (0 to 1)."""
    hue = position * 0.75 - t * 1.5
    part = (hue - hue // 1) * 6.0
    step = int(part) % 6
    up = int(round((part - int(part)) * 255.0))
    down = 255 - up
    return ((255, up, 0), (down, 255, 0), (0, 255, up), (0, down, 255), (up, 0, 255), (255, 0, down))[step]


def dim(rgb, position, t, stretch=1.0):
    """`rgb` as a dark spot passes: it enters before the first button and leaves after the last.
    `stretch` widens the spot, for a line with fewer lights on it."""
    width, core = WIDTH * stretch, CORE * stretch
    center = -width + (1 + 2 * width) * t
    level = min(1.0, max(0.0, round((abs(position - center) - core) / (width - core), 6)))
    return tuple(int(value * level) for value in rgb)


def order(count):
    """Slots in the order the wave crosses them: Coin and Start (lights 7 and 8), then the rest."""
    slots = list(range(count))
    return slots[6:8] + slots[:6] + slots[8:] if count >= 8 else slots


def _send(jobs, send, together):
    """Do each board's writes for one frame; with `together`, every board at the same time."""
    if not together or len(jobs) < 2:
        for board, frames in jobs.items():
            for frame in frames:
                send(board, frame)
        return
    errors = []

    def work(board, frames):
        try:
            for frame in frames:
                send(board, frame)
        except Exception as error:      # carried back to the caller's thread below
            errors.append(error)

    threads = [threading.Thread(target=work, args=job) for job in jobs.items()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        raise errors[0]


def play(boards, kind="rainbow", frames=None, seconds=1.5, check=False, sleep=time.sleep,
         clock=time.monotonic, loops=1, together=True, pattern="across"):
    """Play one animation over every LED, `loops` times, and put the colors back.

    `pattern` is how the players move: "across" is one line, player 1's lights then player 2's;
    "sync" runs every player at the same time; "cross" does too, with player 2 backwards (button 6 first, Coin last). In
    the last two the dark spot covers as many lights as it does in "across".

    Each loop takes `seconds`. With `frames` that many are sent per loop, evenly spaced; without,
    frames are sent as fast as the board takes them (60 a second at most) until the time is up.
    Both players are written at the same time unless `together` is off. Frames are sent without
    reading them back unless `check`; the colors written back at the end are always checked.
    Returns {"frames", "leds", "writes", "seconds", "write_ms"}, where write_ms is the average
    time one frame's writes took.
    """
    if kind not in KINDS:
        raise ValueError("no animation called %s; there are: %s" % (kind, ", ".join(KINDS)))
    if pattern not in PATTERNS:
        raise ValueError("no pattern called %s; there are: %s" % (pattern, ", ".join(PATTERNS)))
    leds, places = [], []
    for number, (player, board) in enumerate(sorted(device.by_player(boards).items())):
        line = [(board, board.read_led(slot).raw) for slot in order(board.settings().led_count)]
        leds += line
        if pattern == "cross" and number % 2:       # backwards over the buttons; spare lights stay last
            line = line[:8][::-1] + line[8:] if len(line) >= 8 else line[::-1]
        places.append(line)
    send = device.Board.write_led if check else device.Board.send_led
    last = len(leds) - 1 or 1
    longest = max([len(line) for line in places] or [1])
    if pattern == "across":
        positions, stretch = [index / last for index in range(len(leds))], 1.0
    else:
        where = {id(led): index / (longest - 1 or 1) for line in places for index, led in enumerate(line)}
        positions, stretch = [where[id(led)] for led in leds], len(leds) / longest
    shown = [tuple(raw[9:12]) for _, raw in leds]
    loops = max(1, loops)
    total = frames * loops if frames else None
    writes, writing, start, sent = 0, 0.0, clock(), 0
    try:
        while True:
            began = clock()
            if total:
                if sent >= total:
                    break
                at = sent / (total - 1 or 1) * loops
            else:
                at = (began - start) / seconds if seconds > 0 else loops
                if at >= loops:
                    break
            t = at if kind == "rainbow" else (at % 1.0 or (1.0 if at else 0.0))
            jobs = {}
            for index, (board, raw) in enumerate(leds):
                position = positions[index]
                rgb = rainbow(position, t) if kind == "rainbow" else dim(tuple(raw[9:12]), position, t, stretch)
                if rgb != shown[index]:
                    jobs.setdefault(board, []).append(p.led_write(raw, rgb))
                    shown[index] = rgb
                    writes += 1
            _send(jobs, send, together)
            sent += 1
            writing += clock() - began
            if total:
                sleep(max(0.0, start + sent * seconds / frames - clock()))
            else:
                sleep(max(0.0, began + 1.0 / 60 - clock()))
    finally:
        failed = None
        for board, raw in leds:
            try:
                board.write_led(p.led_restore(raw, raw))
            except device.DeviceError as error:
                failed = failed or error
        if failed:
            raise failed
    return {"frames": sent, "leds": len(leds), "writes": writes, "seconds": clock() - start,
            "write_ms": writing * 1000.0 / max(sent, 1)}
