"""Colors used when nothing more specific is saved.

1. Built-in system colors, taken from each console's own controller (SNES purple, PlayStation
   symbols, ...). They are written per pad button (south, east, ...) and placed on the lights
   the owner described in panel.json. Buttons a system does not have are switched off.
2. The CastleCade default, for the menus and for anything without colors of its own (ports,
   systems with no built-in colors, unknown arcade games). It is the menu colors saved in the
   editor (MenuPalette.json), or the cabinet's purple theme below when none were saved.

Which pad button Batocera gives each original button follows the RetroPad layout (B south,
A east, Y west, X north). For N64 and Neo Geo CD that is a best guess, not checked on the cabinet.
"""
import json
import os
import re

from . import layout, levels

OFF, WHITE = "#000000", "#FFFFFF"
SNES_PURPLE = "#8000FF"
NES_RED = "#FF0000"
GB_MAGENTA = "#FF0080"
PS_BLUE, PS_RED, PS_PINK, PS_GREEN = "#0040FF", "#FF0000", "#FF40C0", "#00FF40"
GREEN, RED, BLUE, YELLOW = "#00FF00", "#FF0000", "#0040FF", "#FFC000"
CC_PURPLE, CC_BLUE = "#8000FF", "#0040FF"

PADS = ("west", "north", "l1", "south", "east", "r1")
# This cabinet's order, used when no panel.json says otherwise:
# top row West, North, L1 = lights 1-3; bottom row South, East, R1 = lights 4-6.
STANDARD = {"west": "BUTTON1", "north": "BUTTON2", "l1": "BUTTON3",
            "south": "BUTTON4", "east": "BUTTON5", "r1": "BUTTON6"}


def _style(start=WHITE, **pads):
    style = {pad: pads.get(pad, OFF) for pad in PADS}
    style["start"] = style["coin"] = start
    return style


_SNES = _style(west=SNES_PURPLE, north=SNES_PURPLE, south=SNES_PURPLE, east=SNES_PURPLE, l1=WHITE, r1=WHITE)
_NES = _style(south=NES_RED, east=NES_RED)
_GB = _style(south=GB_MAGENTA, east=GB_MAGENTA)
_GBA = _style(south=GB_MAGENTA, east=GB_MAGENTA, l1=WHITE, r1=WHITE)
_NEOGEO = _style(south=RED, east=YELLOW, west=GREEN, north=BLUE)      # A B C D
_PS = _style(south=PS_BLUE, east=PS_RED, west=PS_PINK, north=PS_GREEN, l1=WHITE, r1=WHITE)

SYSTEMS = {
    "snes": _SNES, "snes-msu1": _SNES, "satellaview": _SNES, "sufami": _SNES, "sfc": _SNES,
    "nes": _NES, "fds": _NES, "famicom": _NES,
    "gb": _GB, "gbc": _GB, "gba": _GBA,
    "psx": _PS, "ps2": _PS,
    "xbox": _style(south=GREEN, east=RED, west=BLUE, north=YELLOW, l1=WHITE, r1=WHITE),
    "dreamcast": _style(south=RED, east=BLUE, west=YELLOW, north=GREEN),
    "neogeocd": _NEOGEO, "neogeo": _NEOGEO,
    "n64": _style(south=BLUE, west=GREEN, l1=WHITE, r1=WHITE),
}

CASTLECADE = {"P%d_%s" % (n, c): CC_PURPLE for n in (1, 2) for c in ("BUTTON%d" % b for b in range(1, 7))}
CASTLECADE.update({"P%d_%s" % (n, c): CC_BLUE for n in (1, 2) for c in ("START", "COIN")})

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def lights(home):
    """{pad button: "BUTTONn"} for this cabinet."""
    panel = layout.load_panel(home)
    if not panel:
        return dict(STANDARD)
    by_friendly = {friendly: pad for pad, friendly in layout.FRIENDLY.items()}
    return {by_friendly[friendly]: light for friendly, light in panel.items() if friendly in by_friendly}


def system(home, name):
    """Built-in colors for a Batocera system as {control: "#RRGGBB"}, or {} if it has none."""
    style = SYSTEMS.get((name or "").strip().lower())
    if not style:
        return {}
    where = lights(home)
    pairs = {}
    for n in (1, 2):
        for pad in PADS:
            light = where.get(pad)
            if light:
                pairs["P%d_%s" % (n, light)] = style[pad]
        pairs["P%d_START" % n] = style["start"]
        pairs["P%d_COIN" % n] = style["coin"]
    return pairs


def saved_menu(home):
    """(enabled, colors) from MenuPalette.json, or None if there is no readable file.
    A saved brightness comes back as levels.py's keys beside the colors."""
    try:
        with open(os.path.join(home, "MenuPalette.json")) as f:
            data = json.load(f)
        colors = {k.upper(): str(v).upper() for k, v in data.get("Colors", {}).items() if _HEX.match(str(v))}
        buttons = data.get("Levels")
        colors.update(levels.write(data.get("Brightness", 100), buttons if isinstance(buttons, dict) else {}))
        return data.get("Enabled") is True, colors
    except (OSError, ValueError, AttributeError):
        return None


def castlecade(home):
    """The CastleCade default as {control: "#RRGGBB"}; {} means the menu colors are switched off."""
    saved = saved_menu(home)
    if saved is None:
        return dict(CASTLECADE)
    enabled, colors = saved
    return colors if enabled else {}
