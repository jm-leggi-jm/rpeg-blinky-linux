"""The on-cabinet editor's behaviour: what each joystick action does and what should be shown.

No drawing and no Pygame here (app.py does that), so this can be tested anywhere.
Actions: up, down, left, right, page_up, page_down, jump, select, back, save, menu.
"""
import re

from . import brightness, device, dim, levels, look, palettes, press, resolve, saver

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

COLORS = ["#FF0000", "#FF6000", "#FFA500", "#FFFF00", "#80FF00", "#00FF00", "#00FF80", "#00FFFF",
          "#0080FF", "#0000FF", "#8000FF", "#FF00FF", "#FF0080", "#FFFFFF", "#808080", "#000000"]
COLOR_NAMES = ["Red", "Orange", "Amber", "Yellow", "Lime", "Green", "Spring green", "Cyan",
               "Sky blue", "Blue", "Purple", "Magenta", "Pink", "White", "Gray", "Off"]
PAGE = 10
STANDARD_PANEL = ["BUTTON1", "BUTTON2", "BUTTON3", "BUTTON4", "BUTTON5", "BUTTON6",
                  "START", "COIN", "JOYSTICK"]
KEEPERS = device.KEEP_WHEN_OMITTED


SHOWN = ("BUTTON1", "BUTTON2", "BUTTON3", "BUTTON4", "BUTTON5", "BUTTON6", "START", "COIN")
EDIT_A_GAME = "Edit a game..."
FILL_ALL, SAVE_PALETTE, LOAD_PALETTE = "Fill all with one color", "Save as a palette", "Load a palette"
DELETE_PALETTE = "Delete a palette"
NAME_LENGTH = 24
KEYS = ["ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ0123", ["4", "5", "6", "7", "8", "9", "-", "Space", "Delete", "Clear", "Done"]]


def color_name(value):
    """What to call a color on screen: its name on the strip, or its code if it is not there."""
    value = value.upper()
    return COLOR_NAMES[COLORS.index(value)] if value in COLORS else value


def _panel_order(player, controls):
    """The buttons drawn on the panel, in cursor order: the two rows of three, then the two
    small lights left to right as they sit on the cabinet (Start then Coin for player 1, Coin
    then Start for player 2)."""
    by_part = {c["name"].split("_", 1)[1]: c for c in controls}
    tail = ("START", "COIN") if player == 1 else ("COIN", "START")
    return [by_part[part] for part in SHOWN[:6] + tail if part in by_part]


class Screen:
    def __init__(self, editor):
        self.editor = editor
        self.mode = "list"            # list, panel, colors, menu, confirm
        self.quit = False
        self.message = ""
        self.dirty = False
        self.draft = {}
        self.level, self.levels = 100, {}      # this palette's brightness, and each button's own
        self.target = None            # ("game", system, path) | ("fallback", system) | ("menu",)
        self.title = self.source = ""
        self.cursor = [0, 0]          # player index, control index
        self.color_index = 0
        self.options, self.option = [], 0
        self.deleting = False         # the palette list was opened to delete one, not to load one
        self.name, self.key, self.at, self.in_field, self._suggested = "", [0, 0], 0, False, False
        self._previewing = False
        self._load_board()
        self._previews = {}
        self.stack = []               # list screens, home first; each {"title", "rows", "row", "fill"}
        self._push("CastleCade", self._home_rows)
        if not self.editor.systems():
            self.message = "No game lists found in %s. Scrape or refresh your games in Batocera first." \
                           % self.editor.roms_root

    # --- what is on screen -------------------------------------------------------

    @property
    def rows(self):
        return self.stack[-1]["rows"]

    @property
    def row(self):
        return self.stack[-1]["row"]

    @row.setter
    def row(self, value):
        self.stack[-1]["row"] = value

    @property
    def heading(self):
        return " / ".join(level["title"] for level in self.stack[1:]) or self.stack[0]["title"]

    @property
    def current(self):
        """Name of the control under the cursor."""
        return self.players[self.cursor[0]]["controls"][self.cursor[1]]["name"]

    def _load_board(self):
        board = self.editor.board()
        self.connected = board["connected"]
        players = [p for p in board["players"] if p["controls"]] if self.connected else []
        if not players:
            players = [{"player": n, "controls": [{"name": "P%d_%s" % (n, c), "color": "#FFFFFF"}
                                                  for c in STANDARD_PANEL]} for n in (1, 2)]
            self.message = "Board not connected. You can edit and save, but the buttons won't light."
        self.board_colors = {c["name"]: c["color"] for p in players for c in p["controls"]}
        self.players = [{"player": p["player"], "controls": _panel_order(p["player"], p["controls"])}
                        for p in players]
        self.players = [p for p in self.players if p["controls"]]

    # --- the lists ---------------------------------------------------------------------

    def preview(self):
        """Colours of the highlighted row, to show on the panel while browsing; None if it has none."""
        if not self.rows:
            return None
        what = self.rows[self.row]["open"]
        if what[0] not in ("menu", "system", "game"):
            return None                     # lists of systems or games have no single set of colours
        if what not in self._previews:
            colors = None
            if what[0] == "menu":
                colors = self.editor.menu()["colors"]
            elif what[0] == "system":
                fallback = self.editor.fallback(what[1])
                colors = fallback["colors"] if fallback["editable"] else None
                if colors is not None and not self._dots(colors):     # games use the CastleCade default
                    colors = self.editor.menu()["colors"]
            elif what[0] == "game":
                colors = self.editor.palette(what[1], what[2])["colors"]
            self._previews[what] = colors
        return self._previews[what]

    def _push(self, title, fill):
        self.stack.append({"title": title, "fill": fill, "rows": fill(), "row": 0})

    def _refresh(self):
        self._previews.clear()
        level = self.stack[-1]
        level["rows"] = level["fill"]()
        level["row"] = min(level["row"], max(len(level["rows"]) - 1, 0))

    def _dots(self, colors):
        dots = []
        for value in colors.values():
            if value != "#000000" and value not in dots:
                dots.append(value)
        return dots[:6]

    def _home_rows(self):
        rows = [{"label": "Menu and default colors", "open": ("menu",), "kind": "special", "note": "",
                 "colors": self._dots(self.editor.menu()["colors"])}]
        if self.editor.recent_games():
            rows.append({"label": "Recently played", "open": ("recent",), "kind": "folder",
                         "note": "", "colors": []})
        rows.append({"label": "Screensaver lights", "open": ("saver",), "kind": "special",
                     "note": saver.describe(self.editor.home), "colors": []})
        rows.append({"label": "Brightness", "open": ("brightness",), "kind": "special",
                     "note": "%d%%" % brightness.load(self.editor.home), "colors": []})
        rows.append({"label": "When pressed", "open": ("press",), "kind": "special",
                     "note": press.describe(self.editor.home), "colors": []})
        rows.append({"label": "Dim animation", "open": ("dim",), "kind": "special",
                     "note": dim.describe(self.editor.home), "colors": []})
        return rows + self._entry_rows(self.editor.carousel())

    def _step_press(self):
        mode = press.next_mode(press.load(self.editor.home))
        try:
            press.save(self.editor.home, mode)
            self.message = "When pressed: %s." % mode
            if self.connected:
                self.editor.end_preview()
                if device.press_warning:
                    self.message = "Saved, but %s." % device.press_warning
        except OSError as error:
            self.message = "Could not save the setting: %s" % error
        except device.DeviceError as error:
            self.message = "Board: %s" % error
        self._refresh()

    def _step_dim(self):
        when = dim.next_mode(dim.load(self.editor.home))
        try:
            dim.save(self.editor.home, when)
            self.message = "Dim animation: %s." % when
        except OSError as error:
            self.message = "Could not save the setting: %s" % error
        self._refresh()

    def _step_brightness(self):
        level = brightness.next_level(brightness.load(self.editor.home))
        try:
            brightness.save(self.editor.home, level)
            self.message = "Brightness: %d%%." % level
            if self.connected:
                self.editor.end_preview()
        except OSError as error:
            self.message = "Could not save the brightness: %s" % error
        except device.DeviceError as error:
            self.message = "Board: %s" % error
        self._refresh()

    def _saver_rows(self):
        chosen = saver.load(self.editor.home)
        return [{"label": "Effect", "open": ("saver_effect",), "kind": "special",
                 "note": chosen["effect"], "colors": []},
                {"label": "Wait", "open": ("saver_wait",), "kind": "special",
                 "note": "%d seconds" % chosen["wait"], "colors": []}]

    def _step_saver(self, what):
        chosen = saver.load(self.editor.home)
        if what == "saver_effect":
            chosen["effect"] = saver.next_effect(chosen["effect"])
        else:
            chosen["wait"] = saver.next_wait(chosen["wait"])
        try:
            saver.save(self.editor.home, chosen["effect"], chosen["wait"])
            self.message = "Screensaver lights: %s." % saver.describe(self.editor.home)
        except OSError as error:
            self.message = "Could not save the screensaver lights: %s" % error
        self._refresh()

    def _entry_rows(self, entries):
        rows = []
        for e in entries:
            kind = e["kind"]
            if kind == "system":
                fallback = self.editor.fallback(e["system"])
                dots = self._dots(fallback["colors"]) if fallback["editable"] else []
                note = "" if dots else ("CastleCade default" if fallback["editable"] else "per game")
                rows.append({"label": e["label"], "open": ("system", e["system"]), "kind": "system",
                             "note": note, "colors": dots})
            elif kind == "group":
                rows.append({"label": e["label"], "open": ("group", e["label"], e["systems"]),
                             "kind": "folder", "note": "%d systems" % len(e["systems"]), "colors": []})
            elif kind == "folder":
                rows.append({"label": e["label"], "open": ("folder", e["label"], e["entries"]),
                             "kind": "folder", "note": "%d" % len(e["entries"]), "colors": []})
            elif kind == "custom":
                rows.append({"label": e["label"], "open": ("custom", e["label"], e["file"]),
                             "kind": "folder", "note": "collection", "colors": []})
            elif kind == "filter":
                rows.append({"label": e["label"], "open": ("filter", e["label"], e["text"]),
                             "kind": "folder", "note": "collection", "colors": []})
        return rows

    def _system_rows(self, systems):
        names = {}
        for e in self.editor.carousel():
            for sub in [e] + e.get("entries", []):
                if sub["kind"] == "system":
                    names[sub["system"]] = sub["label"]
        return self._entry_rows([{"label": names.get(s, s), "kind": "system", "system": s} for s in systems])

    def _game_rows(self, games):
        return [{"label": g["name"], "open": ("game", g["system"], g["path"]), "kind": g["kind"],
                 "note": "own colors" if g["kind"] == "game" else "", "colors": g["colors"]} for g in games]

    # --- input -------------------------------------------------------------------

    def handle(self, action):
        getattr(self, "_in_" + self.mode)(action)

    def _in_list(self, action):
        last = len(self.rows) - 1
        if action == "up":
            self.row = max(self.row - 1, 0)
        elif action == "down":
            self.row = min(self.row + 1, last)
        elif action == "page_up":
            self.row = max(self.row - PAGE, 0)
        elif action == "page_down":
            self.row = min(self.row + PAGE, last)
        elif action in ("jump", "letter_next"):
            self._letter(1)
        elif action == "letter_prev":
            self._letter(-1)
        elif action in ("select", "right") and self.rows:
            self._open(self.rows[self.row])
        elif action in ("back", "left"):
            if len(self.stack) > 1:
                self.stack.pop()
                self._refresh()
            elif action == "back":
                self.quit = True

    def _letter(self, step):
        """To the first row of the next (or previous) starting letter, wrapping around."""
        if not self.rows:
            return
        first = [r["label"][:1].upper() for r in self.rows]
        starts = [i for i in range(len(first)) if i == 0 or first[i] != first[i - 1]]
        here = max(i for i in starts if i <= self.row)
        index = starts.index(here)
        if step < 0 and self.row != here:
            self.row = here
            return
        self.row = starts[(index + step) % len(starts)]

    def _nearest(self, action):
        """[player index, control index] of the nearest button in the direction pushed, or None.

        Buttons within 45 degrees of the direction are tried first, then a wider cone, so a
        push always lands on the button the eye expects (Start and Coin included)."""
        dx, dy = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}[action]
        spots = {}
        for p, player in enumerate(self.players):
            parts = look.layout(player["player"])[0]
            for i, control in enumerate(player["controls"]):
                part = control["name"].split("_", 1)[1]
                if part in parts:
                    spots[(p, i)] = parts[part][:2]
        here = spots.get(tuple(self.cursor))
        if here is None:
            return None
        for cone in (1.0, 2.0):
            best = None
            for key, (x, y) in spots.items():
                along = (x - here[0]) * dx + (y - here[1]) * dy
                off = abs((x - here[0]) * dy - (y - here[1]) * dx)
                if along > 0.01 and off <= cone * along:
                    score = along + 2 * off
                    if best is None or score < best[0]:
                        best = (score, key)
            if best:
                return list(best[1])
        return None

    def _in_panel(self, action):
        if action in ("up", "down", "left", "right"):
            self.cursor = self._nearest(action) or self.cursor
        elif action in ("letter_prev", "letter_next"):      # L1 brighter, R1 dimmer: the whole palette
            level = levels.step(self.level, 1 if action == "letter_prev" else -1)
            if level != self.level:
                self.level, self.dirty = level, True
                self._preview()
        elif action == "select":
            self._previous = (self.draft[self.current], self.levels.get(self.current, 100))
            self.color_index = COLORS.index(self._previous[0]) if self._previous[0] in COLORS else 0
            self.mode = "colors"
        elif action == "save":
            self._save()
        elif action == "menu":
            first = [EDIT_A_GAME] if self.target[0] == "fallback" else []
            self._ask("menu", first + ["Restore default", "Copy player 1 to player 2", FILL_ALL,
                                       SAVE_PALETTE, LOAD_PALETTE, DELETE_PALETTE, "Cancel"])
        elif action == "back":
            if self.dirty:
                self._ask("confirm", ["Save", "Discard", "Keep editing"])
            else:
                self._leave()

    def _in_colors(self, action):
        if action in ("left", "right"):
            self.color_index = (self.color_index + (1 if action == "right" else -1)) % len(COLORS)
            self.draft[self.current] = COLORS[self.color_index]
            self._preview()
        elif action in ("up", "down"):                       # this button only
            self._set_level(self.current, levels.step(self.levels.get(self.current, 100),
                                                      1 if action == "up" else -1))
            self._preview()
        elif action == "select":
            now = (self.draft[self.current], self.levels.get(self.current, 100))
            self.dirty = self.dirty or now != self._previous
            self.mode = "panel"
        elif action == "back":
            self.draft[self.current] = self._previous[0]
            self._set_level(self.current, self._previous[1])
            self._preview()
            self.mode = "panel"
        elif action == "save":
            self._save()
            self.mode = "panel"

    # --- one color on every button -------------------------------------------------

    def _shown(self):
        return [c["name"] for p in self.players for c in p["controls"]]

    def _set_level(self, name, level):
        if level == 100:
            self.levels.pop(name, None)
        else:
            self.levels[name] = level

    def shown_colors(self):
        """The draft as the picture on screen shows it: dimmed like the buttons, but only part
        of the way, so a color at 10% can still be told from its neighbours across the room."""
        shown = {}
        for name, value in self.draft.items():
            share = self.level * self.levels.get(name, 100) / 10000.0
            keep = 0.4 + 0.6 * share
            rgb = [int(value[i:i + 2], 16) for i in (1, 3, 5)] if _HEX.match(value) else None
            shown[name] = value if rgb is None or share >= 1 else \
                "#%02X%02X%02X" % tuple(int(round(part * keep)) for part in rgb)
        return shown

    def _snapshot(self):
        return dict(self.draft), self.level, dict(self.levels)

    def _restore(self, kept):
        self.draft, self.level, self.levels = dict(kept[0]), kept[1], dict(kept[2])

    def _start_fill(self):
        self._before = self._snapshot()
        value = self.draft[self.current]
        self.color_index = COLORS.index(value) if value in COLORS else 0
        self.mode = "fill"
        self._fill()

    def _fill(self):
        for name in self._shown():
            self.draft[name] = COLORS[self.color_index]
        self._preview()

    def _in_fill(self, action):
        if action in ("left", "right"):
            self.color_index = (self.color_index + (1 if action == "right" else -1)) % len(COLORS)
            self._fill()
        elif action == "select":
            self.dirty = self.dirty or self._snapshot() != self._before
            self.mode = "panel"
        elif action == "back":
            self._put_back()

    def _put_back(self):
        self._restore(self._before)
        self._preview()
        self.mode = "panel"

    # --- saved palettes ---------------------------------------------------------------

    def _start_name(self):
        used = {one["name"].lower() for one in self.editor.favorites()}
        n = 1
        while "palette %d" % n in used:
            n += 1
        self.name, self.key, self._suggested = "Palette %d" % n, [0, 0], True
        self.at, self.in_field = len(self.name), False      # the text cursor; stick is in the box
        self.mode = "name"

    def typed(self, text):
        """Letters from a keyboard, or from the letters on screen, while naming a palette. They
        go in at the text cursor; the first one replaces the suggested name."""
        if self.mode != "name" or not text.isprintable():
            return
        if self._suggested:
            self.name, self.at, self._suggested = "", 0, False
        text = text[:NAME_LENGTH - len(self.name)]
        name = self.name[:self.at] + text + self.name[self.at:]
        self.name = name.lstrip()
        self.at = max(0, self.at + len(text) - (len(name) - len(self.name)))

    def _move_cursor(self, by):
        self.at = max(0, min(self.at + by, len(self.name)))
        self._suggested = False             # moving through the suggestion means editing it

    def _in_name(self, action):
        row, col = self.key
        if action in ("letter_prev", "letter_next"):        # panel button 3 right, button 6 left
            self._move_cursor(1 if action == "letter_prev" else -1)
        elif self.in_field and action in ("left", "right"):
            self._move_cursor(1 if action == "right" else -1)
        elif self.in_field and action in ("down", "select"):
            self.in_field = False
        elif self.in_field and action == "up":
            pass
        elif action in ("left", "right"):
            self.key[1] = max(0, min(col + (1 if action == "right" else -1), len(KEYS[row]) - 1))
        elif action == "up" and row == 0:
            self.in_field = True
        elif action in ("up", "down"):
            self.key[0] = max(0, min(row + (1 if action == "down" else -1), len(KEYS) - 1))
            self.key[1] = min(self.key[1], len(KEYS[self.key[0]]) - 1)
        elif action == "select":
            key = KEYS[row][col]
            if key == "Done":
                self._keep_name()
            elif key == "Delete":
                self._rub_out()
            elif key == "Clear":
                self.name, self.at, self._suggested = "", 0, False
            elif key == "Space":
                self.typed(" ")
            else:                       # capitals start each word, as "Neon Night"
                start = self._suggested or self.at == 0 or self.name[self.at - 1] == " "
                self.typed(key if start else key.lower())
        elif action == "rub_out":
            self._rub_out()
        elif action in ("back", "cancel"):
            self.mode = "panel"
        elif action == "save":
            self._keep_name()

    def _rub_out(self):
        """Take out the one character before the text cursor."""
        if self.at:
            self.name = self.name[:self.at - 1] + self.name[self.at:]
            self.at -= 1
        self._suggested = False

    def _keep_name(self):
        name = " ".join(self.name.split())
        if not name:
            self.message = "Give the palette a name first."
            return
        try:
            self.editor.save_favorite(name, {n: self.draft[n] for n in self._shown()}, self.level, self.levels)
        except (OSError, ValueError) as error:
            self.message = "Could not save the palette: %s" % error
            return
        self.message = "Saved these colors as the palette %s." % name
        self.mode = "panel"

    def _start_load(self, deleting=False):
        self._before = self._snapshot()
        self.deleting = deleting
        self._list_palettes(0)

    def _start_delete(self):
        self._start_load(deleting=True)

    def _list_palettes(self, option, said=""):
        self.palettes = self.editor.favorites()
        if not self.palettes:
            self._put_back()
            self.message = said or "No saved palettes yet. Choose Save as a palette to keep these colors."
            return
        self._ask("palettes", [one["name"] for one in self.palettes])
        self.option = min(option, len(self.options) - 1)
        self._show_palette()

    def _show_palette(self):
        self._restore(self._before)
        chosen = self.palettes[self.option]
        for name, value in chosen["colors"].items():
            if name in self.draft:
                self.draft[name] = value
                self._set_level(name, chosen.get("levels", {}).get(name, 100))
        self.level = chosen.get("level", 100)           # a palette brings its brightness with it
        self._preview()

    def _in_palettes(self, action):
        if action in ("up", "down"):
            self.option = max(0, min(self.option + (1 if action == "down" else -1), len(self.options) - 1))
            self._show_palette()
        elif action == "menu" or (action == "select" and self.deleting):
            self.doomed = (self.options[self.option], self.option)
            self._ask("delete", ["Keep it", "Delete it"])
        elif action == "select":
            self.dirty = self.dirty or self._snapshot() != self._before
            self.message = "Loaded the palette %s. Save to keep it for %s." % (
                self.options[self.option], self.title)
            self.mode = "panel"
        elif action == "back":
            self._put_back()

    def _in_delete(self, action):
        name, option = self.doomed
        if action in ("up", "down"):
            self.option = 1 if action == "down" else 0
        elif action == "back" or (action == "select" and self.option == 0):
            self._list_palettes(option)
        elif action == "select":
            try:
                self.editor.delete_favorite(name)
                self.message = "Deleted the palette %s." % name
            except OSError as error:
                self.message = "Could not delete the palette: %s" % error
            self._list_palettes(option, self.message)

    def _ask(self, mode, options):
        self.mode, self.options, self.option = mode, options, 0

    def _in_menu(self, action):
        self._choose(action, {EDIT_A_GAME: self._edit_a_game, "Restore default": self._restore_default,
                              "Copy player 1 to player 2": self._copy_player_one,
                              FILL_ALL: self._start_fill, SAVE_PALETTE: self._start_name,
                              LOAD_PALETTE: self._start_load, DELETE_PALETTE: self._start_delete,
                              "Cancel": lambda: None})

    def _in_confirm(self, action):
        self._choose(action, {"Save": lambda: (self._save(), self._leave()),
                              "Discard": self._leave, "Keep editing": lambda: None})

    def _choose(self, action, effects):
        if action == "up":
            self.option = max(self.option - 1, 0)
        elif action == "down":
            self.option = min(self.option + 1, len(self.options) - 1)
        elif action == "back":
            self.mode = "panel"
        elif action == "select":
            self.mode = "panel"
            effects[self.options[self.option]]()

    # --- editing -------------------------------------------------------------------

    def _open(self, row):
        what = row["open"]
        kind = what[0]
        if kind == "group":
            self._push(what[1], lambda: self._system_rows(what[2]))
        elif kind == "folder":
            self._push(what[1], lambda: self._entry_rows(what[2]))
        elif kind == "custom":
            self._push(what[1], lambda: self._game_rows(self.editor.collection_games(what[2])))
        elif kind == "filter":
            self._push(what[1], lambda: self._game_rows(self.editor.filter_games(what[2])))
        elif kind == "saver":
            self._push("Screensaver lights", self._saver_rows)
        elif kind in ("saver_effect", "saver_wait"):
            self._step_saver(kind)
        elif kind == "brightness":
            self._step_brightness()
        elif kind == "press":
            self._step_press()
        elif kind == "dim":
            self._step_dim()
        elif kind == "recent":
            self._push("Recently played", lambda: self._game_rows(self.editor.recent_games()))
        elif kind == "system" and not self.editor.fallback(what[1])["editable"]:
            self._open_games(what[1], row["label"])
        elif kind == "system":
            self._edit(("fallback", what[1]), row["label"])
        elif kind == "game":
            self._edit(what, row["label"])
        else:
            self._edit(("menu",), row["label"])

    def _open_games(self, system, label):
        self._push(label, lambda: self._game_rows(self.editor.games(system)))

    def _edit(self, target, title):
        self.target, self.title = target, title
        self._load_draft()
        self.cursor, self.dirty, self.mode = [0, 0], False, "panel"
        if self.connected:
            self.message = ""
        self._preview()

    def _edit_a_game(self):
        if self.dirty:
            self.message = "Save or put back your changes first."
            return
        system, title = self.target[1], self.title
        self._leave()
        self._open_games(system, title)

    def _load_draft(self):
        kind = self.target[0]
        if kind == "game":
            found = self.editor.palette(self.target[1], self.target[2])
            shown = found
            colors, self.source, empty = found["colors"], found["source"], found["kind"] == "none"
        elif kind == "fallback":
            shown = self.editor.fallback(self.target[1])
            colors = shown["colors"]
            empty = not colors
            self.source = ("Built-in colors for %s." % self.target[1] if shown.get("builtin")
                           else "No platform default saved yet." if empty else "Saved platform default.")
        else:
            shown = self.editor.menu()
            colors = shown["colors"]
            empty = not colors
            self.source = ("Built-in CastleCade colors. Used in the menus and wherever nothing else is set."
                           if shown.get("builtin") else "Menu colors are off." if empty else "Saved menu colors.")
        self.draft = {}
        self.level = shown.get("level", 100)
        self.levels = {n: v for n, v in shown.get("levels", {}).items() if n in self.board_colors}
        for name, board_color in self.board_colors.items():
            if name in colors:
                self.draft[name] = colors[name]
            elif empty or name.endswith(KEEPERS):
                self.draft[name] = board_color
            else:
                self.draft[name] = "#000000"

    def _save(self):
        kind = self.target[0]
        try:
            if kind == "game":
                self.editor.save_game(self.target[1], self.target[2], self.draft, self.level, self.levels)
            elif kind == "fallback":
                self.editor.save_fallback(self.target[1], self.draft, self.level, self.levels)
            else:
                self.editor.save_menu(True, self.draft, self.level, self.levels)
        except (OSError, ValueError) as error:
            self.message = "Could not save: %s" % error
            return
        self.dirty = False
        self.message = "Saved colors for %s." % self.title

    def _restore_default(self):
        kind = self.target[0]
        try:
            if kind == "game":
                self.editor.reset_game(self.target[1], self.target[2])
            elif kind == "fallback":
                self.editor.save_fallback(self.target[1], {})
            else:
                self.editor.reset_menu()
        except (OSError, ValueError) as error:
            self.message = "Could not restore: %s" % error
            return
        self._load_draft()
        self.dirty = False
        self.message = "Restored the default for %s." % self.title
        self._preview()

    def _copy_player_one(self):
        if len(self.players) < 2:
            return
        for control in self.players[1]["controls"]:
            twin = "P1_" + control["name"].split("_", 1)[1]
            if twin not in self.draft:
                continue
            both = (self.draft[twin], self.levels.get(twin, 100))
            if (self.draft[control["name"]], self.levels.get(control["name"], 100)) != both:
                self.draft[control["name"]] = both[0]
                self._set_level(control["name"], both[1])
                self.dirty = True
        self._preview()

    def _leave(self):
        self.dirty = False
        self.mode = "list"
        self._end_preview()
        self._refresh()

    # --- the real buttons -----------------------------------------------------------

    def _preview(self):
        if not self.connected:
            return
        try:
            self.editor.preview(self.draft, self.level, self.levels)
            self._previewing = True
        except device.DeviceError as error:
            self.message = "Board: %s" % error

    def _end_preview(self):
        if not self._previewing:
            return
        self._previewing = False
        try:
            self.editor.end_preview()
        except device.DeviceError as error:
            self.message = "Board: %s" % error

    def close(self):
        """Hand the lights back to whatever the menu was showing."""
        self._end_preview()
