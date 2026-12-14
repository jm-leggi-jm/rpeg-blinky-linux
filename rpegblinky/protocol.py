"""RPEG x Brook encoder messages. Pure functions, no I/O.

Frames are 65 bytes using the offsets in docs/protocol.md: frame[0] is the HID
report id (always 0), frame[1] the command. The transport layer deals with how
the operating system adds or strips byte 0.
"""
from collections import namedtuple

FRAME = 65
MAX_SLOTS = 32

CMD_IDENTITY = 0x00
CMD_SETTINGS = 0x01
CMD_SETTINGS_WRITE = 0x81
CMD_LED_READ = 0x20
CMD_LED_WRITE = 0xA0
# 0x80 (save to board memory) is deliberately not implemented here.

BUTTONS = {
    1: "UP", 2: "DOWN", 3: "LEFT", 4: "RIGHT",
    5: "BUTTON1", 6: "BUTTON2", 7: "BUTTON3", 8: "BUTTON7",
    9: "BUTTON4", 10: "BUTTON5", 11: "BUTTON6", 12: "BUTTON8",
    13: "EB1", 14: "EB2", 15: "COIN", 16: "START", 17: "GUIDE",
    18: "JOYSTICK", 19: "TRACKBALL",
}

# .NET's named web colors (what RPEGBlinky accepts). "Green" is the exception:
# RPEGBlinky treats it as pure green (Lime), not .NET's darker #008000.
_WEB_COLORS = """
aliceblue f0f8ff
antiquewhite faebd7
aqua 00ffff
aquamarine 7fffd4
azure f0ffff
beige f5f5dc
bisque ffe4c4
black 000000
blanchedalmond ffebcd
blue 0000ff
blueviolet 8a2be2
brown a52a2a
burlywood deb887
cadetblue 5f9ea0
chartreuse 7fff00
chocolate d2691e
coral ff7f50
cornflowerblue 6495ed
cornsilk fff8dc
crimson dc143c
cyan 00ffff
darkblue 00008b
darkcyan 008b8b
darkgoldenrod b8860b
darkgray a9a9a9
darkgreen 006400
darkkhaki bdb76b
darkmagenta 8b008b
darkolivegreen 556b2f
darkorange ff8c00
darkorchid 9932cc
darkred 8b0000
darksalmon e9967a
darkseagreen 8fbc8f
darkslateblue 483d8b
darkslategray 2f4f4f
darkturquoise 00ced1
darkviolet 9400d3
deeppink ff1493
deepskyblue 00bfff
dimgray 696969
dodgerblue 1e90ff
firebrick b22222
floralwhite fffaf0
forestgreen 228b22
fuchsia ff00ff
gainsboro dcdcdc
ghostwhite f8f8ff
gold ffd700
goldenrod daa520
gray 808080
greenyellow adff2f
honeydew f0fff0
hotpink ff69b4
indianred cd5c5c
indigo 4b0082
ivory fffff0
khaki f0e68c
lavender e6e6fa
lavenderblush fff0f5
lawngreen 7cfc00
lemonchiffon fffacd
lightblue add8e6
lightcoral f08080
lightcyan e0ffff
lightgoldenrodyellow fafad2
lightgray d3d3d3
lightgreen 90ee90
lightpink ffb6c1
lightsalmon ffa07a
lightseagreen 20b2aa
lightskyblue 87cefa
lightslategray 778899
lightsteelblue b0c4de
lightyellow ffffe0
lime 00ff00
limegreen 32cd32
linen faf0e6
magenta ff00ff
maroon 800000
mediumaquamarine 66cdaa
mediumblue 0000cd
mediumorchid ba55d3
mediumpurple 9370db
mediumseagreen 3cb371
mediumslateblue 7b68ee
mediumspringgreen 00fa9a
mediumturquoise 48d1cc
mediumvioletred c71585
midnightblue 191970
mintcream f5fffa
mistyrose ffe4e1
moccasin ffe4b5
navajowhite ffdead
navy 000080
oldlace fdf5e6
olive 808000
olivedrab 6b8e23
orange ffa500
orangered ff4500
orchid da70d6
palegoldenrod eee8aa
palegreen 98fb98
paleturquoise afeeee
palevioletred db7093
papayawhip ffefd5
peachpuff ffdab9
peru cd853f
pink ffc0cb
plum dda0dd
powderblue b0e0e6
purple 800080
red ff0000
rosybrown bc8f8f
royalblue 4169e1
saddlebrown 8b4513
salmon fa8072
sandybrown f4a460
seagreen 2e8b57
seashell fff5ee
sienna a0522d
silver c0c0c0
skyblue 87ceeb
slateblue 6a5acd
slategray 708090
snow fffafa
springgreen 00ff7f
steelblue 4682b4
tan d2b48c
teal 008080
thistle d8bfd8
tomato ff6347
turquoise 40e0d0
violet ee82ee
wheat f5deb3
white ffffff
whitesmoke f5f5f5
yellow ffff00
yellowgreen 9acd32
"""
NAMED_COLORS = {name: tuple(bytes.fromhex(rgb)) for name, rgb in
                (line.split() for line in _WEB_COLORS.split("\n") if line)}
NAMED_COLORS["green"] = (0, 255, 0)

Settings = namedtuple("Settings", "activity led_count brightness input_mode idle_effect idle_delay raw")
Led = namedtuple("Led", "slot button rgb raw")


class ProtocolError(Exception):
    """The board sent something that does not match the documented protocol."""


def _request(command, count):
    f = bytearray(FRAME)
    f[1] = command
    f[4] = count
    return bytes(f)


def _check_slot(slot):
    if not 0 <= slot < MAX_SLOTS:
        raise ValueError("LED slot must be 0-31, got %r" % (slot,))


def identity_request():
    return _request(CMD_IDENTITY, 0)


def settings_request():
    return _request(CMD_SETTINGS, 1)


def led_read_request(slot):
    _check_slot(slot)
    return _request(CMD_LED_READ | slot, 1)


def _check_frame(reply, command, length_byte, what):
    if len(reply) != FRAME or reply[0] != 0 or reply[1] != command or reply[2] != length_byte:
        raise ProtocolError("unexpected %s reply from the board" % what)


def parse_identity(reply):
    _check_frame(reply, CMD_IDENTITY, 4, "identity")
    player = reply[5]
    if not 1 <= player <= 4:
        raise ProtocolError("board reported player %d" % player)
    return player


def parse_settings(reply):
    _check_frame(reply, CMD_SETTINGS, 4, "settings")
    if reply[4] != 1 or reply[6] > MAX_SLOTS or reply[8] >> 4 > 2:
        raise ProtocolError("board returned invalid settings")
    return Settings(reply[5], reply[6], reply[7], reply[8] >> 4, reply[11], reply[12], bytes(reply))


def parse_led(reply, slot):
    _check_slot(slot)
    _check_frame(reply, CMD_LED_READ | slot, 12, "LED")
    if reply[4] != 1 or reply[5] != slot:
        raise ProtocolError("board answered for a different LED slot")
    return Led(slot, reply[6], tuple(reply[9:12]), bytes(reply))


def settings_write(current, idle_mode, idle_time):
    """Turn a settings read reply into a write that changes only the idle mode and idle time.

    Mirrors RPEGBlinky's RpegIdleModeRuntime.BuildReport: bytes 5..12 are carried over.
    This is a live setting, not the save-to-memory command.
    """
    out = bytearray(FRAME)
    out[1], out[2], out[4] = CMD_SETTINGS_WRITE, 4, 1
    out[5:13] = current[5:13]
    out[11], out[12] = idle_mode, idle_time
    return bytes(out)


def brightness_write(current, value):
    """Turn a settings read reply into a write that changes only the board's brightness value.

    Byte 7 is named "brightness" in the Palette Editor's RpegBoardDefaults.SettingNames; its
    range is not known. This is a live setting, not the save-to-memory command.
    """
    if not 0 <= value <= 255:
        raise ValueError("the board's brightness value goes from 0 to 255")
    out = bytearray(settings_write(current, current[11], current[12]))
    out[7] = value
    return bytes(out)


PRESS_MODES = (2, 3, 8)   # always on, lights when pressed, goes dark when pressed


def display_write(current, mode):
    """Turn a settings read reply into a write that changes only the board's display mode.

    Byte 5 is what the Windows program's press modes set (RpegPressModeRuntime). Only its three
    values are allowed here. This is a live setting, not the save-to-memory command.
    """
    if mode not in PRESS_MODES:
        raise ValueError("the display mode must be one of %s" % (PRESS_MODES,))
    out = bytearray(settings_write(current, current[11], current[12]))
    out[5] = mode
    return bytes(out)


def led_write(original, rgb):
    """Turn an LED read reply into a write of the same slot with a new color."""
    out = bytearray(original)
    out[1] = CMD_LED_WRITE | original[5]
    out[9:12] = bytes(rgb)
    out[13:16] = bytes(rgb)
    return bytes(out)


def same_colors(a, b):
    return a[9:12] == b[9:12] and a[13:16] == b[13:16]


def control_name(player, button):
    name = BUTTONS.get(button)
    return None if name is None else "P%d_%s" % (player, name)


def parse_color(value):
    value = value.strip()
    if value.startswith("#"):
        if len(value) != 7:
            raise ValueError("invalid RGB value %s" % value)
        try:
            return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            raise ValueError("invalid RGB value %s" % value)
    try:
        return NAMED_COLORS[value.lower()]
    except KeyError:
        raise ValueError("unknown color %s" % value)


def led_restore(current, original):
    """Write for `current`'s slot that puts back both color triples of `original`."""
    out = bytearray(current)
    out[1] = CMD_LED_WRITE | current[5]
    out[9:12] = original[9:12]
    out[13:16] = original[13:16]
    return bytes(out)
