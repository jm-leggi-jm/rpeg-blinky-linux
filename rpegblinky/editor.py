"""What the on-cabinet editor can read and change. No drawing here; screen.py and app.py use this."""
import json
import os
import re
import xml.etree.ElementTree as ET

from . import carousel, defaults, device, events, layout, palettes, press, protocol as p, resolve
from . import levels as dimming

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SYSTEM = re.compile(r"^[A-Za-z0-9._+-]+$")


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


def _dimmed(pairs):
    """{"level", "levels"} for a palette's pairs; each is only there when it is not full brightness."""
    level, buttons = dimming.read(pairs)
    found = {}
    if level != 100:
        found["level"] = level
    if buttons:
        found["levels"] = buttons
    return found


def _with_levels(colors, level, levels):
    """Clean colors plus the brightness keys to save beside them (only for buttons that have a color)."""
    pairs = _clean(colors)
    kept = {str(n).upper(): v for n, v in (levels or {}).items() if str(n).upper() in pairs}
    pairs.update(dimming.write(level, kept))
    return pairs


def _json_levels(pairs):
    """The brightness in a palette's pairs, as the fields the JSON files keep it in."""
    found = _dimmed(pairs)
    fields = {}
    if "level" in found:
        fields["Brightness"] = found["level"]
    if "levels" in found:
        fields["Levels"] = found["levels"]
    return fields


def _from_json_levels(one):
    buttons = one.get("Levels")
    return dimming.write(one.get("Brightness", 100), buttons if isinstance(buttons, dict) else {})


def _clean(colors):
    """Validated {CONTROL: "#RRGGBB"}; anything else is refused so it cannot corrupt Colors.ini."""
    clean = {}
    for name, value in colors.items():
        name = str(name).upper()
        if not palettes.CONTROL.match(name):
            raise ValueError("%s is not a control name" % name)
        if not _HEX.match(str(value)):
            raise ValueError("%s needs a #RRGGBB color" % name)
        clean[name] = value.upper()
    return clean


class Editor:
    def __init__(self, home, roms_root="/userdata/roms", open_boards=device.open_boards,
                 es_dir=carousel.ES_DIR, systems_cfgs=None):
        self.home = home
        self.roms_root = roms_root
        self.open_boards = open_boards
        self.es_dir, self.systems_cfgs = es_dir, systems_cfgs
        self.ini = os.path.join(home, "Colors.ini")
        self._library, self._stamp = None, None

    # --- game library -------------------------------------------------------

    def carousel(self):
        """The home screen's collections, read fresh from Batocera's files."""
        return carousel.home(self.roms_root, self.es_dir, self.systems_cfgs)

    def _named(self, pairs):
        """Game rows for [(system, rom path)], named from each system's game list, in the given order."""
        known = {}
        rows = []
        for system, path in pairs:
            if system not in known:
                try:
                    known[system] = {g["path"]: g for g in self.games(system)}
                except ValueError:
                    known[system] = {}
            game = known[system].get(os.path.normpath(path))
            if game is None:
                name = os.path.splitext(os.path.basename(path))[0]
                game = {"name": name, "path": os.path.normpath(path), "kind": "", "colors": [], "system": system}
            rows.append(game)
        return rows

    def collection_games(self, path):
        """The games in a custom collection file, across systems, by name."""
        return sorted(self._named(carousel.custom_games(path, self.roms_root)), key=lambda g: g["name"].lower())

    def filter_games(self, text):
        """Games in any system whose name holds text, as a Batocera .xcc collection does."""
        text = text.lower()
        found = []
        for entry in self.systems():
            found += [g for g in self.games(entry["system"]) if text in g["name"].lower()]
        return sorted(found, key=lambda g: g["name"].lower())

    def recent_games(self):
        """The last games launched, newest first."""
        return self._named([tuple(g) for g in events.recent(self.home)])

    def _system_dir(self, system):
        if not _SYSTEM.match(system or "") or system in (".", ".."):
            raise ValueError("not a system name: %r" % (system,))
        return os.path.join(self.roms_root, system)

    def systems(self):
        try:
            names = sorted(os.listdir(self.roms_root))
        except OSError:
            return []
        return [{"system": name, "arcade": resolve.arcade_platform(name) is not None}
                for name in names
                if _SYSTEM.match(name) and os.path.isfile(os.path.join(self.roms_root, name, "gamelist.xml"))]

    def library(self):
        """Colors.ini, read once and read again only when the file changes."""
        try:
            st = os.stat(self.ini)
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if self._library is None or stamp != self._stamp:
            self._library, self._stamp = resolve.Library(self.home), stamp
        return self._library

    def _changed(self):
        self._library = None

    def games(self, system):
        folder = self._system_dir(system)
        try:
            root = ET.parse(os.path.join(folder, "gamelist.xml")).getroot()
        except (OSError, ET.ParseError):
            return []
        library = self.library()
        games = []
        for game in root.iter("game"):
            path = (game.findtext("path") or "").strip()
            if not path:
                continue
            full = os.path.normpath(os.path.join(folder, path))
            pairs, _, kind = library.explain(system, full)
            dots = []
            for rgb in palettes.to_colors(pairs).values():
                if rgb != (0, 0, 0) and _hex(rgb) not in dots:
                    dots.append(_hex(rgb))
            games.append({"name": (game.findtext("name") or "").strip() or os.path.basename(full),
                          "path": full, "kind": kind, "colors": dots[:5], "system": system})
        return sorted(games, key=lambda g: g["name"].lower())

    # --- palettes -------------------------------------------------------------

    def palette(self, system, rom):
        pairs, source, kind = layout.explain(self.home, system, rom, self.library())
        return dict({"colors": {k: _hex(v) for k, v in palettes.to_colors(pairs).items()},
                     "source": source, "kind": kind}, **_dimmed(pairs))

    def save_game(self, system, rom, colors, level=100, levels=None):
        palettes.write_section(self.ini, resolve.game_section(system, rom),
                               layout.to_game(self.home, system, rom, _with_levels(colors, level, levels)))
        self._changed()

    def reset_game(self, system, rom):
        palettes.write_section(self.ini, resolve.game_section(system, rom), None)
        self._changed()

    def fallback(self, system):
        pairs, builtin = resolve.system_default(self.home, system, self.library())
        return dict({"colors": {k: _hex(v) for k, v in palettes.to_colors(pairs).items()},
                     "editable": resolve.fallback_section(system) is not None, "builtin": builtin},
                    **_dimmed(pairs))

    def save_fallback(self, system, colors, level=100, levels=None):
        section = resolve.fallback_section(system)
        if section is None:
            raise ValueError("MAME games have no platform default; they use automatic white lighting")
        palettes.write_section(self.ini, section, _with_levels(colors, level, levels) if _clean(colors) else None)
        self._changed()

    def menu(self):
        """The CastleCade default (menu colors). Until some are saved, the built-in purple theme."""
        saved = defaults.saved_menu(self.home)
        if saved is None:
            return {"enabled": True, "colors": dict(defaults.CASTLECADE), "builtin": True}
        enabled, colors = saved
        return dict({"enabled": enabled, "builtin": False,
                     "colors": {k: v for k, v in colors.items() if palettes.CONTROL.match(k)}}, **_dimmed(colors))

    def reset_menu(self):
        """Back to the built-in CastleCade colors."""
        try:
            os.remove(os.path.join(self.home, "MenuPalette.json"))
        except FileNotFoundError:
            pass

    def save_menu(self, enabled, colors, level=100, levels=None):
        path = os.path.join(self.home, "MenuPalette.json")
        saved = {"SchemaVersion": 1, "Enabled": bool(enabled), "Colors": _clean(colors)}
        saved.update(_json_levels(_with_levels(colors, level, levels)))
        with open(path + ".tmp", "w") as f:
            json.dump(saved, f)
        os.replace(path + ".tmp", path)

    # --- saved palettes (favorites) ---------------------------------------------

    def _favorites_path(self):
        return os.path.join(self.home, "SavedPalettes.json")

    def favorites(self):
        """[{"name", "colors"}] in name order: sets of colors kept to bring back later."""
        try:
            with open(self._favorites_path()) as f:
                saved = json.load(f)["Palettes"]
            found = [dict({"name": str(one["Name"]), "colors": _clean(one["Colors"])},
                          **_dimmed(_from_json_levels(one))) for one in saved]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return []
        return sorted(found, key=lambda one: one["name"].lower())

    def _write_favorites(self, found):
        path = self._favorites_path()
        if os.path.isfile(path) and not found and not self.favorites():
            try:
                with open(path) as f:
                    json.load(f)["Palettes"]
            except (OSError, ValueError, KeyError, TypeError):
                os.replace(path, path + ".damaged")     # keep what could not be read
        with open(path + ".tmp", "w") as f:
            json.dump({"SchemaVersion": 1, "Palettes": [
                dict({"Name": one["name"], "Colors": one["colors"]},
                     **_json_levels(_with_levels(one["colors"], one.get("level", 100), one.get("levels"))))
                for one in found]}, f, indent=1)
        os.replace(path + ".tmp", path)

    def save_favorite(self, name, colors, level=100, levels=None):
        """Keep colors under a name. The same name in other capitals replaces that palette."""
        name = " ".join(str(name).split())
        if not name:
            raise ValueError("a palette needs a name")
        kept = dict({"colors": _clean(colors)}, **_dimmed(_with_levels(colors, level, levels)))
        found = self.favorites()
        if not found:
            self._write_favorites([])                   # sets a damaged file aside first
        for one in found:
            if one["name"].lower() == name.lower():
                one.pop("level", None), one.pop("levels", None)
                one.update(kept)
                break
        else:
            found.append(dict({"name": name}, **kept))
        self._write_favorites(found)

    def delete_favorite(self, name):
        self._write_favorites([one for one in self.favorites() if one["name"].lower() != name.lower()])

    # --- the board --------------------------------------------------------------

    def board(self):
        boards = []
        try:
            boards = self.open_boards()
            if not boards:
                return {"connected": False, "players": [],
                        "error": "No RPEG x Brook lighting interface found."}
            players = []
            for player, board in sorted(device.by_player(boards).items()):
                controls = []
                for slot in range(board.settings().led_count):
                    led = board.read_led(slot)
                    name = p.control_name(player, led.button)
                    if name:
                        controls.append({"name": name, "color": _hex(led.rgb)})
                players.append({"player": player, "controls": controls})
            return {"connected": True, "players": players}
        except device.DeviceError as error:
            return {"connected": False, "players": [], "error": str(error)}
        finally:
            for board in boards:
                board.close()

    def preview(self, colors, level=100, levels=None):
        lit = dimming.dim(palettes.to_colors(_clean(colors)), level, levels)
        return events.preview(self.home, lit, self.open_boards)

    def end_preview(self):
        return events.refresh(self.home, self.open_boards)
