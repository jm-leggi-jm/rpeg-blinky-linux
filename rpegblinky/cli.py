"""rpegctl: check and drive an RPEG x Brook encoder's LEDs from the command line."""
import argparse
import json
import os
import subprocess
import sys
import time

from . import brightness, device, events, importer, layout, levels, palettes, press, protocol as p, resolve, wave

INPUT_MODES = {0: "XInput", 1: "Keyboard", 2: "Two-player"}


def default_home():
    home = os.environ.get("RPEGBLINKY_HOME") or os.path.join(os.path.expanduser("~"), ".rpegblinky")
    os.makedirs(home, exist_ok=True)
    return home


def player_limit(home):
    """How many players to use (the board always presents four), or None for all of them."""
    try:
        with open(os.path.join(home, "settings.json")) as f:
            limit = json.load(f).get("players")
        return limit if isinstance(limit, int) and limit > 0 else None
    except (OSError, ValueError, AttributeError):
        return None


def limited(open_boards, home):
    """open_boards that leaves out, and closes, players above the saved limit."""
    def opener():
        boards = open_boards()
        limit = player_limit(home)
        if limit is None:
            return boards
        keep = []
        for board in boards:
            try:
                wanted = board.identity() <= limit
            except device.DeviceError:
                wanted = True          # let the command itself report the problem
            if wanted:
                keep.append(board)
            else:
                board.close()
        return keep
    return opener


def _players(args, home, out):
    path = os.path.join(home, "settings.json")
    if args.count is not None:
        if args.count != "all" and not (args.count.isdigit() and 1 <= int(args.count) <= 4):
            print("Error: give a number from 1 to 4, or 'all'.", file=out)
            return 1
        try:
            with open(path) as f:
                settings = json.load(f)
        except (OSError, ValueError):
            settings = {}
        settings.pop("players", None)
        if args.count != "all":
            settings["players"] = int(args.count)
        with open(path + ".tmp", "w") as f:
            json.dump(settings, f, indent=2)
        os.replace(path + ".tmp", path)
    limit = player_limit(home)
    print("Using players 1 to %d only." % limit if limit else "Using every player the board presents.", file=out)
    return 0


def _panel(args, home, out):
    words = [w.lower() for w in args.buttons]
    if words == ["clear"]:
        layout.save_panel(home, {})
    elif words:
        pad = {}
        for word in words:
            name, _, number = word.partition("=")
            if name not in layout.FRIENDLY or number not in tuple("12345678"):
                print("Error: '%s' is not understood. Use pairs like south=5, with %s and a button "
                      "number from 1 to 8." % (word, ", ".join(layout.FRIENDLY)), file=out)
                return 1
            pad[layout.FRIENDLY[name]] = "BUTTON" + number
        if len(set(pad.values())) != len(pad):
            print("Error: two pad buttons were given the same button number.", file=out)
            return 1
        layout.save_panel(home, pad)
    pad = layout.load_panel(home)
    if not pad:
        print("The panel is not described, so game button 1 lights button 1, and so on.", file=out)
        return 0
    print("Arcade games light the button Batocera assigns:", file=out)
    for name, code in layout.FRIENDLY.items():
        if code in pad:
            print("  %-6s is button %s" % (name, pad[code][6:]), file=out)
    return 0


def _controls(boards):
    """[(player, board, settings, [(led, control name or None)])] sorted by player."""
    listing = []
    for player, board in sorted(device.by_player(boards).items()):
        settings = board.settings()
        leds = [board.read_led(slot) for slot in range(settings.led_count)]
        listing.append((player, board, settings, [(led, p.control_name(player, led.button)) for led in leds]))
    return listing


def _names(listing):
    return [name for _, _, _, leds in listing for _, name in leds if name]


def _detect(boards, args, state, out, sleep):
    for player, board, settings, leds in _controls(boards):
        print("Player %d  %s  %d LEDs  input: %s" % (
            player, board.path, settings.led_count,
            INPUT_MODES.get(settings.input_mode, "?")), file=out)
        print("  display mode %d, idle mode %d, idle time %d" % (
            settings.activity, settings.idle_effect, settings.idle_delay), file=out)
        print("  board brightness value %d" % settings.brightness, file=out)
        for led, name in leds:
            print("  LED %2d  %-14s #%02X%02X%02X" % ((led.slot + 1, name or "button id %d" % led.button) + led.rgb),
                  file=out)
    limit = player_limit(args.home)
    if limit:
        print("Players above %d are ignored. 'rpegctl players all' uses every player." % limit, file=out)
    return 0


def _brightness(boards, args, state, out, sleep):
    words = args.level
    players = sorted(device.by_player(boards).items())
    if words[:1] == ["board"]:
        if len(words) != 2 or not words[1].isdigit() or int(words[1]) > 255:
            print("Error: give the board's value as a number from 0 to 255.", file=out)
            return 1
        value = int(words[1])
        for player, board in players:
            settings = board.settings()
            board.write_settings(p.brightness_write(settings.raw, value))
            print("Player %d: board brightness value was %d, now %d. To go back: "
                  "rpegctl brightness board %d" % (player, settings.brightness, value, settings.brightness),
                  file=out)
        print("This is not saved on the board: unplugging it also puts the old value back.", file=out)
        return 0
    if words:
        if len(words) != 1 or not words[0].isdigit() or not brightness.LOWEST <= int(words[0]) <= 100:
            print("Error: give a brightness from %d to 100." % brightness.LOWEST, file=out)
            return 1
        brightness.save(args.home, int(words[0]))
        for board in boards:
            board.close()
        del boards[:]
        try:
            events.refresh(args.home, args.open_boards)
        except device.DeviceError as error:
            print("Saved, but the lights could not be redrawn: %s" % error, file=out)
    print("Brightness is %d%%." % brightness.load(args.home), file=out)
    for player, board in players if not words else []:
        print("Player %d: board brightness value %d" % (player, board.settings().brightness), file=out)
    return 0


PRESS_WORDS = {"always": "Always on", "lit": "Lights when pressed", "dark": "Goes dark when pressed"}


def _press(boards, args, state, out, sleep):
    """What a button's light does while held; the board does it itself (display mode, byte 5)."""
    if args.mode is not None:
        if args.mode.lower() not in PRESS_WORDS:
            print("Error: say always, lit or dark.", file=out)
            return 1
        press.save(args.home, PRESS_WORDS[args.mode.lower()])
        for board in boards:
            board.close()
        del boards[:]
        try:
            events.refresh(args.home, args.open_boards)
        except device.DeviceError as error:
            print("Saved, but the lights could not be redrawn: %s" % error, file=out)
        if device.press_warning:
            print("Note: %s." % device.press_warning, file=out)
        boards.extend(args.open_boards())
    print("When pressed: %s" % press.describe(args.home), file=out)
    for player, board in sorted(device.by_player(boards).items()):
        print("Player %d: board display mode %d" % (player, board.settings().activity), file=out)
    return 0


def _set(boards, args, state, out, sleep):
    name = args.control.upper()
    names = _names(_controls(boards))
    if name not in names:
        print("Error: no LED is wired as %s. This board has: %s" % (name, ", ".join(names)), file=out)
        return 1
    device.apply(boards, {name: args.rgb}, state, others="keep")
    print("%s set to %s" % (name, args.color), file=out)
    return 0


def _fill(boards, args, state, out, sleep):
    changed = device.apply(boards, {name: args.rgb for name in _names(_controls(boards))}, state)
    print("%d LEDs changed to %s" % (changed, args.color), file=out)
    return 0


def _default(boards, args, state, out, sleep):
    print("%d LEDs put back to the board's colors" % device.restore(boards, state), file=out)
    return 0


def _test(boards, args, state, out, sleep):
    names = _names(_controls(boards))
    try:
        for name in names:
            palette = {other: (0, 0, 0) for other in names}
            palette[name] = (255, 255, 255)
            device.apply(boards, palette, state)
            print("lit: %s" % name, file=out)
            sleep(args.seconds)
    finally:
        device.restore(boards, state)
    return 0


def _animate(boards, args, state, out, sleep):
    """Play one animation and say how long the board took: a test, not a feature yet."""
    report = wave.play(boards, args.kind, frames=args.frames, seconds=args.seconds, check=args.check,
                       sleep=sleep, loops=args.loops, together=not args.one_at_a_time,
                       pattern=args.pattern)
    times = " %d times" % args.loops if args.loops > 1 else ""
    print("Played %s%s: %d frames over %d lights in %.1f seconds. The colors are back as they were."
          % (args.kind, times, report["frames"], report["leds"], report["seconds"]), file=out)
    if not args.frames:
        print("No --frames given, so it sent as many frames as the board took: %.0f a second."
              % (report["frames"] / report["seconds"] if report["seconds"] else 0), file=out)
    rate = 1000.0 / report["write_ms"] if report["write_ms"] else 0
    print("Sending took %.1f ms per frame (%d writes, %s), so about %d frames a second at most."
          % (report["write_ms"], report["writes"], "checked" if args.check else "not checked", rate),
          file=out)
    if not args.check:
        print("Not checked means the lights were not read back: this is how fast frames were sent, "
              "and your eyes say whether the board showed them. Add --check to read every one back.",
              file=out)
    return 0


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


def _show(args, home, out):
    pairs, source = layout.find(home, args.system, args.rom)
    print(source, file=out)
    if layout.describe(home, args.system, args.rom):
        print(layout.describe(home, args.system, args.rom), file=out)
    for name, rgb in sorted(palettes.to_colors(pairs).items()):
        print("  %-14s %-10s %s" % (name, pairs[name], _hex(rgb)), file=out)
    return 0


def _import(args, home, out):
    for line in importer.run(args.path, home, replace=args.replace):
        print(line, file=out)
    return 0


def _apply(boards, args, state, out, sleep):
    pairs, source = layout.find(args.home, args.system, args.rom)
    colors = levels.lit(pairs)
    changed = device.apply(boards, colors, state) if colors else device.restore(boards, state)
    print("%s. %d LEDs changed." % (source.rstrip("."), changed), file=out)
    return 0


def _log(home, message):
    """Append to rpegblinky.log, starting it over once it passes 256 KB."""
    path = os.path.join(home, "rpegblinky.log")
    try:
        mode = "w" if os.path.exists(path) and os.path.getsize(path) > 262144 else "a"
        with open(path, mode) as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def _detach(mark):
    """Play the dim animation from a process of its own, so a game's launch never waits for it."""
    subprocess.Popen([sys.executable, os.path.realpath(sys.argv[0]), "dim-play", mark],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def _event(args, home, out, open_boards, sleep, detach=None):
    what = " ".join([args.name] + args.args)
    try:
        # A game's launch waits for its hook; the menu's hooks already run in the background.
        result = events.handle(home, args.name, args.args, open_boards, sleep,
                               detach if args.name == "game-start" else None)
    except (ValueError, device.DeviceError) as error:
        _log(home, "%s: Error: %s" % (what, error))
        print("Error: %s" % error, file=out)
        return 1
    _log(home, "%s: %s" % (what, result))
    print(result, file=out)
    return 0


def _open_boards():
    simulated = os.environ.get("RPEGBLINKY_FAKE")
    if simulated:
        from . import fakeboard
        return fakeboard.open_simulated(simulated)
    return device.open_boards()


def main(argv=None, open_boards=_open_boards, state_path=None, home=None, out=None,
         sleep=time.sleep, detach=None):
    if argv is None and detach is None:
        detach = _detach
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="rpegctl", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("detect", help="show connected players, LEDs and their colors").set_defaults(run=_detect)
    one = sub.add_parser("set", help="color one control, e.g. set P1_BUTTON1 red")
    one.add_argument("control")
    one.add_argument("color")
    one.set_defaults(run=_set)
    fill = sub.add_parser("fill", help="color every LED")
    fill.add_argument("color")
    fill.set_defaults(run=_fill)
    sub.add_parser("default", help="put back the board's own colors").set_defaults(run=_default)
    dim = sub.add_parser("brightness", help="how bright the colors are: brightness 50 (5 to 100). "
                         "'brightness board N' tries the board's own value instead")
    dim.add_argument("level", nargs="*")
    dim.set_defaults(run=_brightness)
    held = sub.add_parser("press", help="what a button's light does while held: press always, "
                          "press lit (lights when pressed) or press dark (goes dark when pressed)")
    held.add_argument("mode", nargs="?")
    held.set_defaults(run=_press)
    walk = sub.add_parser("test", help="light each LED in turn to check wiring")
    walk.add_argument("--seconds", type=float, default=1.0)
    walk.set_defaults(run=_test)
    anim = sub.add_parser("animate", help="play a short test animation and time it: animate rainbow, "
                          "or animate dim (a dark spot crossing the colors now showing)")
    anim.add_argument("kind", nargs="?", default="rainbow", choices=wave.KINDS)
    anim.add_argument("--frames", type=int, default=None,
                      help="frames per loop; leave out to send as many as the board takes")
    anim.add_argument("--seconds", type=float, default=1.5, help="how long one loop takes")
    anim.add_argument("--loops", type=int, default=1, help="how many times to play it")
    anim.add_argument("--pattern", default="across", choices=wave.PATTERNS,
                      help="how the two players move: across (player 1 then 2), sync (both together), "
                           "cross (both together, player 2 backwards)")
    anim.add_argument("--one-at-a-time", action="store_true",
                      help="write player 1's lights, then player 2's, instead of both together")
    anim.add_argument("--check", action="store_true", help="read every light back after writing it")
    anim.set_defaults(run=_animate)
    game = sub.add_parser("apply", help="show a game's palette: apply <batocera system> <rom path>")
    game.add_argument("system")
    game.add_argument("rom")
    game.set_defaults(run=_apply)
    show = sub.add_parser("show", help="print the palette a game would get, without touching the board")
    show.add_argument("system")
    show.add_argument("rom")
    show.set_defaults(offline=_show)
    imp = sub.add_parser("import", help="take palettes from your RPEGBlinky folder or RPEGBlinky.exe")
    imp.add_argument("path")
    imp.add_argument("--replace", action="store_true", help="overwrite the Colors.ini already here")
    imp.set_defaults(offline=_import)
    players = sub.add_parser("players", help="how many players are wired: players 2, or players all")
    players.add_argument("count", nargs="?")
    players.set_defaults(offline=_players)
    panel = sub.add_parser("panel", help="which light is under each pad button: panel south=5 east=6 ...")
    panel.add_argument("buttons", nargs="*")
    panel.set_defaults(offline=_panel)
    event = sub.add_parser("event", help="frontend event from a Batocera hook: " + ", ".join(sorted(events.EVENTS)))
    event.add_argument("name")
    event.add_argument("args", nargs="*")
    play = sub.add_parser("dim-play", help=argparse.SUPPRESS)     # run by "event" itself
    play.add_argument("mark")
    args = parser.parse_args(argv)
    args.home = home or default_home()
    state_path = state_path or os.path.join(args.home, "active-colors.json")
    open_boards = args.open_boards = limited(open_boards, args.home)

    if args.command == "event":
        return _event(args, args.home, out, open_boards, sleep, detach)
    if args.command == "dim-play":
        try:
            events.play_dim(args.home, args.mark, open_boards)
        except (device.DeviceError, OSError) as error:
            _log(args.home, "dim animation: Error: %s" % error)
            return 1
        return 0
    if hasattr(args, "offline"):
        try:
            return args.offline(args, args.home, out)
        except importer.ImportError_ as error:
            print("Error: %s" % error, file=out)
            return 1

    try:
        if hasattr(args, "color"):
            args.rgb = p.parse_color(args.color)
    except ValueError as error:
        print("Error: %s" % error, file=out)
        return 1
    boards = []
    try:
        boards = open_boards()
        if not boards:
            print("No RPEG x Brook lighting interface found. Check the USB cable, and that "
                  "this user may open /dev/hidraw* (run as root on Batocera).", file=out)
            return 1
        code = args.run(boards, args, state_path, out, sleep)
        if device.last_warning:
            print("Note: %s. Colors may go back to the board's own when a control is touched."
                  % device.last_warning, file=out)
        return code
    except device.DeviceError as error:
        print("Error: %s" % error, file=out)
        return 1
    finally:
        for board in boards:
            board.close()


if __name__ == "__main__":
    sys.exit(main())
