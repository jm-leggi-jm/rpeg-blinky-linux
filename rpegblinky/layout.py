"""Moves a game's colors onto the physical buttons Batocera assigns to each game button.

Colors.ini speaks in game buttons (P1_BUTTON1 is the game's first button). Batocera gives each
game button a pad button (south, east, ...) by a scheme that depends on the game, and the
cabinet owner says which light sits under each pad button (panel.json, `rpegctl panel`).
With no panel described, nothing is moved.
"""
import json
import os
import re

from . import batocera_layouts, resolve

FRIENDLY = {"south": "b", "east": "a", "west": "y", "north": "x",
            "l1": "pageup", "r1": "pagedown", "l2": "l2", "r2": "r2"}
SCHEME_NAMES = {"default": "standard", "sfsnes": "Street Fighter six-button",
                "mksnes": "Mortal Kombat", "kisnes": "Killer Instinct",
                "neomini": "Neo Geo", "twinstick": "twin stick"}
# A button's color, or its brightness (levels.py), which moves with it.
_BUTTON = re.compile(r"^(P[1-4])_(BUTTON\d+)(_BRIGHTNESS)?$")


def load_panel(home):
    """{pad button: "BUTTONn"} as described by the owner, or {}."""
    try:
        with open(os.path.join(home, "panel.json")) as f:
            pad = json.load(f).get("pad", {})
        return {k: v for k, v in pad.items() if k in FRIENDLY.values() and re.match(r"^BUTTON[1-8]$", str(v))}
    except (OSError, ValueError, AttributeError):
        return {}


def save_panel(home, pad):
    path = os.path.join(home, "panel.json")
    if not pad:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path + ".tmp", "w") as f:
        json.dump({"pad": pad}, f, indent=2)
    os.replace(path + ".tmp", path)


def scheme(system, rom):
    """Name of the button scheme for a game.

    For MAME these are Batocera's own rules with its 'auto' layout setting. Other arcade
    emulators (FinalBurn Neo) lay Street Fighter style games out the same way, punches on the
    top row; their other games are treated as standard. That part is from observation on one
    cabinet, not from Batocera's source.
    """
    name = resolve.rom_name(rom)
    roms = batocera_layouts.ROMS
    if system != "mame":
        return "sfsnes" if name in roms["capcom"] else "default"
    for group, chosen in (("capcom", "sfsnes"), ("mortal_kombat", "mksnes"), ("killer_instinct", "kisnes"),
                          ("neogeo", "neomini"), ("twin_stick", "twinstick")):
        if name in roms[group]:
            return chosen
    return "default"


def _pads(system, rom):
    """{game button: pad button} for a game."""
    mapping = dict(batocera_layouts.SCHEMES["default"])
    mapping.update(batocera_layouts.SCHEMES.get(scheme(system, rom), {}))
    return mapping


def _active(home, system):
    panel = load_panel(home)
    return panel if panel and resolve.arcade_platform(system) is not None else None


def to_panel(home, system, rom, pairs):
    """Game-button palette -> the same colors on the physical buttons that will be used."""
    panel = _active(home, system)
    if not panel:
        return pairs
    pads = _pads(system, rom)
    moved = {}
    for name, value in pairs.items():
        match = _BUTTON.match(name)
        if not match:
            moved[name] = value
            continue
        light = panel.get(pads.get(match.group(2)))
        if light:
            moved.setdefault("%s_%s%s" % (match.group(1), light, match.group(3) or ""), value)
    return moved


def to_game(home, system, rom, pairs):
    """The reverse of to_panel, for saving what was edited on the physical panel."""
    panel = _active(home, system)
    if not panel:
        return pairs
    pad_of = {light: pad for pad, light in panel.items()}
    button_of = {}
    for button, pad in sorted(_pads(system, rom).items(), key=lambda item: int(item[0][6:])):
        button_of.setdefault(pad, button)
    game = {}
    for name, value in pairs.items():
        match = _BUTTON.match(name)
        if not match:
            game[name] = value
            continue
        button = button_of.get(pad_of.get(match.group(2)))
        if button:
            game["%s_%s%s" % (match.group(1), button, match.group(3) or "")] = value
    return game


# These are already written per light, so the game's button layout must not move them.
LIGHT_KINDS = ("system", "default")


def explain(home, system, rom, library=None):
    """resolve's (pairs, source, kind), moved onto the physical panel."""
    pairs, source, kind = (library or resolve.Library(home)).explain(system, rom)
    if kind not in LIGHT_KINDS:
        pairs = to_panel(home, system, rom, pairs)
    return pairs, source, kind


def find(home, system, rom):
    """resolve.find(), moved onto the physical panel."""
    return explain(home, system, rom)[:2]


def describe(home, system, rom):
    """One line saying which button layout was used, or "" when nothing is moved."""
    if not _active(home, system):
        return ""
    name = scheme(system, rom)
    return "Button layout: %s" % SCHEME_NAMES.get(name, name)
