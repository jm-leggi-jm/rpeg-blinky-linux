"""Pick the palette for a game Batocera is launching. Mirrors RPEGBlinky's
GameColors.Find (see docs/palettes.md); MAME cfg remap routing is not done."""
import os
import re

from . import defaults, palettes

ROM_EXTENSIONS = (".zip", ".7z", ".chd", ".xml", ".exe", ".elf", ".lst", ".bin", ".dat", ".acgame")

# Normalised emulator/system label -> RPEGBlinky arcade platform (from its ArcadePlatform).
_ARCADE = {}
for _platform, _labels in {
    "mame": "arcade finalburnneo fbneo fbneolibretro",
    "Sega Model 1": "model1 segamodel1",
    "Sega Model 2": "model2 segamodel2 model2emulator segamodel2emulator sm2 sm2emu",
    "Sega Model 3": "model3 segamodel3 supermodel rpegsupermodel",
    "Sega Naomi": "naomi seganaomi",
    "Sega Naomi 2": "naomi2 seganaomi2",
    "Sammy Atomiswave": "atomiswave sammyatomiswave segaatomiswave",
    "Flycast": "flycast flycastdojo flycastlibretro rpegflycast",
    "Demul": "demul",
    "Sega Chihiro": "chihiro segachihiro xemuchihiro",
    "Sega Triforce": "triforce segatriforce dolphintriforce",
    "Sega Lindbergh": "lindbergh segalindbergh",
    "Sega System 16": "system16 segasystem16",
    "Sega System 18": "system18 segasystem18",
    "Sega System 24": "system24 segasystem24",
    "Sega System 32": "system32 segasystem32",
    "Sega System SP": "systemsp segasystemsp",
    "Sega ST-V": "stv segastv",
    "Capcom CPS-1": "cps1 capcomcps1",
    "Capcom CPS-2": "cps2 capcomcps2",
    "Capcom CPS-3": "cps3 capcomcps3",
    "Neo Geo MVS": "neogeo snkneogeo neogeomvs snkneogeomvs",
    # namco2x6 is Batocera's name for this system; the rest are RPEGBlinky's.
    "Namco System 246/256": "namco246 namco256 namco246256 namcosystem246 namcosystem256 "
                            "namcosystem246256 namco2x6",
    "Taito F3": "taitof3 taitof3system",
    "Taito Type X": "typex taitotypex taitotypex2 taitotypex3",
    "TeknoParrot": "tekno teknoparrot teknoparrotui",
}.items():
    for _label in _labels.split():
        _ARCADE[_label] = _platform

# Batocera system -> LaunchBox's default platform name, so palettes made in the
# Windows editor apply here. Written from memory of LaunchBox's defaults and not
# checked against a LaunchBox install; the Batocera name itself always works too.
LAUNCHBOX = {
    "nes": "Nintendo Entertainment System", "snes": "Super Nintendo Entertainment System",
    "n64": "Nintendo 64", "gamecube": "Nintendo GameCube", "wii": "Nintendo Wii",
    "wiiu": "Nintendo Wii U", "switch": "Nintendo Switch", "gb": "Nintendo Game Boy",
    "gbc": "Nintendo Game Boy Color", "gba": "Nintendo Game Boy Advance", "nds": "Nintendo DS",
    "3ds": "Nintendo 3DS", "fds": "Nintendo Famicom Disk System", "virtualboy": "Nintendo Virtual Boy",
    "megadrive": "Sega Genesis", "mastersystem": "Sega Master System", "gamegear": "Sega Game Gear",
    "segacd": "Sega CD", "sega32x": "Sega 32X", "saturn": "Sega Saturn", "dreamcast": "Sega Dreamcast",
    "sg1000": "Sega SG-1000", "psx": "Sony Playstation", "ps2": "Sony Playstation 2",
    "ps3": "Sony Playstation 3", "psp": "Sony PSP", "psvita": "Sony Playstation Vita",
    "xbox": "Microsoft Xbox", "xbox360": "Microsoft Xbox 360", "pcengine": "NEC TurboGrafx-16",
    "pcenginecd": "NEC TurboGrafx-CD", "supergrafx": "NEC PC Engine SuperGrafx",
    "neogeocd": "SNK Neo Geo CD", "ngp": "SNK Neo Geo Pocket", "ngpc": "SNK Neo Geo Pocket Color",
    "atari2600": "Atari 2600", "atari5200": "Atari 5200", "atari7800": "Atari 7800",
    "jaguar": "Atari Jaguar", "lynx": "Atari Lynx", "colecovision": "ColecoVision",
    "intellivision": "Mattel Intellivision", "vectrex": "GCE Vectrex", "3do": "3DO Interactive Multiplayer",
    "c64": "Commodore 64", "amiga500": "Commodore Amiga", "amiga1200": "Commodore Amiga",
    "msx1": "Microsoft MSX", "msx2": "Microsoft MSX2", "dos": "MS-DOS", "scummvm": "ScummVM",
    "daphne": "Daphne", "windows": "Windows", "wswan": "WonderSwan", "wswanc": "WonderSwan Color",
}


def rom_name(path):
    name = os.path.basename(path.strip().strip('"').replace("\\", "/"))
    for ext in ROM_EXTENSIONS:
        if name.lower().endswith(ext):
            return name[:-len(ext)].lower()
    return name.lower()


def arcade_platform(label):
    label = (label or "").strip().strip('"').strip()
    if label.lower().endswith(".exe"):
        label = label[:-4]
    key = re.sub(r"[^a-z0-9]", "", label.lower())
    if key.startswith("mame"):
        return "mame"
    if key == "":
        return None if label else "mame"
    return _ARCADE.get(key)


def _section(sections, platform, rom, shared):
    """RPEGBlinky's FindIni: ({pairs}, matched section name or None)."""
    own = sections.get(("%s:%s" % (platform, rom)).lower())
    if own is not None:
        matched = "%s:%s" % (platform, rom)
        target = own.get("ROM")
        if target is None:
            return own, matched
        redirected = sections.get(target.lower())
        if redirected is None:
            return {}, matched
        return redirected, "%s -> %s" % (matched, target)
    if shared and rom in sections:
        return sections[rom], rom
    return {}, None


def _white_fallback(row, pairs):
    coins, players = int(row[1]), int(row[2])
    for n in range(1, 5):
        if n <= coins:
            pairs["P%d_COIN" % n] = "White"
        if n <= players:
            pairs["P%d_START" % n] = "White"
        mask = int(row[n + 2])
        for button in range(1, 9):
            if mask & (1 << (button - 1)):
                pairs["P%d_BUTTON%d" % (n, button)] = "White"


def _dark_unused_joysticks(pairs, players):
    used = (1 << players) - 1
    if used == 0:
        for n in range(1, 5):
            prefix = "P%d_" % n
            if any(k.startswith(prefix) and k != prefix + "COIN" and v.lower() not in ("black", "#000000")
                   for k, v in pairs.items()):
                used |= 1 << (n - 1)
    if used == 0:
        return
    for n in range(1, 5):
        if not used & (1 << (n - 1)):
            pairs["P%d_JOYSTICK" % n] = "Black"


def _labels(system):
    arcade = arcade_platform(system)
    system = (system or "").strip()
    return arcade, [arcade] if arcade else [l for l in (LAUNCHBOX.get(system.lower()), system) if l]


class Library:
    """Colors.ini and the MAME table read once, for looking up many games."""

    def __init__(self, home):
        self.home = home
        self.sections = palettes.read_sections(os.path.join(home, "Colors.ini"))
        self._table = None

    def _controls(self, rom):
        if self._table is None:
            self._table = palettes.mame_table(os.path.join(self.home, "MameControls.csv.gz"))
        return self._table.get(rom)

    def fallback(self, system):
        """The [fallback:Platform] palette for a Batocera system, or {} (MAME has none)."""
        arcade, labels = _labels(system)
        if arcade == "mame":
            return {}
        for label in labels:
            found = self.sections.get(("fallback:%s" % label).lower())
            if found:
                return dict(found)
        return {}

    def explain(self, system, rom_path):
        """({control: color string}, source text, kind) where kind is
        "game", "fallback", "auto" (MAME white), "system" (built-in colors for the system),
        "default" (the CastleCade default) or "none" (the board's own colors)."""
        sections = self.sections
        rom = rom_name(rom_path)
        arcade, labels = _labels(system)

        pairs, source, own = {}, "No Colors.ini profile for %s. Using the board's colors." % rom, False
        kind = "none"
        for label in labels:
            found, matched = _section(sections, label, rom, shared=arcade is not None)
            if matched is not None:
                if found:
                    pairs, source, own, kind = dict(found), "Colors.ini for %s" % matched, True, "game"
                break
        if not own and arcade != "mame":
            for label in labels:
                fallback = sections.get(("fallback:%s" % label).lower())
                if fallback:
                    pairs, source, kind = dict(fallback), "Colors.ini platform fallback for %s" % label, "fallback"
                    break

        row = self._controls(rom) if arcade == "mame" else None
        if not own and row is not None:
            _white_fallback(row, pairs)
            if pairs:
                source, kind = "MAME white fallback for %s" % rom, "auto"
        if pairs and (own or row is not None):
            _dark_unused_joysticks(pairs, int(row[2]) if row is not None else 0)
        if not pairs and arcade != "mame":
            pairs = defaults.system(self.home, system)
            if pairs:
                source, kind = "Built-in colors for %s" % system, "system"
        if not pairs:
            pairs = defaults.castlecade(self.home)
            if pairs:
                source, kind = "CastleCade default colors", "default"
        return pairs, source, kind


def game_section(system, rom_path):
    """Name of the section that overrides everything else for this game."""
    return "%s:%s" % (_labels(system)[1][0], rom_name(rom_path))


def fallback_section(system):
    """Name of a system's platform-default section, or None for MAME (which has none)."""
    arcade, labels = _labels(system)
    return None if arcade == "mame" else "fallback:%s" % labels[0]


def platform_fallback(home, system):
    return Library(home).fallback(system)


def system_default(home, system, library=None):
    """(colors, built_in) for a system: the saved platform default, else its built-in colors."""
    saved = (library or Library(home)).fallback(system)
    if saved:
        return saved, False
    builtin = {} if arcade_platform(system) == "mame" else defaults.system(home, system)
    return builtin, bool(builtin)


def find(home, system, rom_path):
    """({control: color string}, where it came from) for a Batocera system and ROM path.

    An empty dict means "leave the board's own colors".
    """
    return Library(home).explain(system, rom_path)[:2]
