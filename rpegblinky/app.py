"""The on-cabinet editor's display: draws a Screen with Pygame and feeds it the joystick.

Run from Batocera's Pygame menu (see batocera/pygame). RPEGBLINKY_WINDOW=1280x720 opens a
window instead of full screen, for trying it on a desk.
"""
import os
import time

from . import cli, editor, inputmap, levels, look, music, screen as screens

NIGHT, TEXT, SOFT, DIM, FAINT = look.NIGHT, look.TEXT, look.SOFT, look.DIM, (52, 44, 74)
CYAN, MAGENTA, WARN = look.CYAN, (236, 40, 190), (255, 200, 61)
# The list reads like Batocera's own: white capitals, a violet bar on the row you are on.
BAR, TAG, HEADING = (96, 88, 222), (124, 136, 255), (255, 236, 40)
POPUPS = {"menu": None, "confirm": "Save your changes?", "palettes": "Load a palette", "delete": None}
LABELS = {"JOYSTICK": "Stick", "TRACKBALL": "Trackball", "START": "Start", "COIN": "Coin",
          "GUIDE": "Guide", "UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right",
          "EB1": "Extra 1", "EB2": "Extra 2"}
KIND_NOTE = {"auto": "cabinet colors", "fallback": "platform", "system": "built-in", "default": "CastleCade"}


def control_label(name):
    part = name.split("_", 1)[1]
    if part.startswith("BUTTON"):
        return inputmap.PANEL_NAMES.get(part, "Button " + part[6:])
    return LABELS.get(part, part.title())


def spoken(name):
    """A light's name with its player: "Player 1 South"."""
    return "Player %s %s" % (name[1], control_label(name))


_rgb = look.rgb


def asset(name):
    """Where a picture that ships with the editor is kept."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", name)


def mixed(rows):
    """Whether a list holds games from more than one system, so each needs its system's tag."""
    return len({row["open"][1] for row in rows if row["open"][0] == "game"}) > 1


def row_text(row, tags):
    """(label, tag) as the list shows a row: SUPER METROID [SNES]."""
    tag = "[%s]" % row["open"][1].upper() if tags and row["open"][0] == "game" else ""
    return row["label"].upper(), tag


def shown_color(s):
    """The name of the color being looked at: the highlighted one while picking, else the button's."""
    if s.mode in ("colors", "fill"):
        return screens.COLOR_NAMES[s.color_index]
    return screens.color_name(s.draft[s.current])


def name_key(key, text):
    """What a real keyboard's key does while naming a palette: ("typed", text), ("action", name)
    or None. key: "return", "escape", "backspace" or anything else."""
    special = {"return": "save", "escape": "cancel", "backspace": "rub_out"}
    if key in special:
        return ("action", special[key])
    if text and text.isprintable():
        return ("typed", text)
    return None


class View:
    """Mockup C, Etched Acrylic: near-black, the lit panel is the picture, cyan marks the cursor."""

    def __init__(self, pygame, surface, mapping):
        self.pg, self.surface, self.mapping = pygame, surface, mapping
        self.w, self.h = surface.get_size()
        self.u = self.h / 720.0
        self._fonts = {}
        self.panel = look.Panel(pygame)
        self.stars = self._stars()
        self.logo = self._logo(self.px(60), int(self.w * 0.3))

    def px(self, n):
        return int(round(n * self.u))

    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self._fonts:
            f = self.pg.font.Font(None, self.px(size))
            f.set_bold(bold)
            self._fonts[key] = f
        return self._fonts[key]

    def text(self, value, size, color, x, y, right=False, center=False, max_width=None, bold=False):
        font = self.font(size, bold)
        if max_width:
            while len(value) > 4 and font.size(value)[0] > max_width:
                value = value[:-4] + "..."
        image = font.render(value, True, color)
        if right:
            x -= image.get_width()
        elif center:
            x -= image.get_width() // 2
        self.surface.blit(image, (x, y))
        return image.get_width()

    def _logo(self, height, max_width):
        """The marquee's lettering, trimmed of its black surround and sized for the top corner.
        None if the picture is missing or unreadable: the name is then written out instead."""
        pg = self.pg
        try:
            picture = pg.image.load(asset("marquee.png"))
            picture.set_colorkey((0, 0, 0))
            box = picture.get_bounding_rect()
            if not box.width or not box.height:
                return None
            flat = pg.Surface(box.size, 0, 24)
            flat.blit(picture, (0, 0), box)
            scale = min(height / box.height, max_width / box.width)
            return pg.transform.smoothscale(flat, (max(int(box.width * scale), 1), max(int(box.height * scale), 1)))
        except (pg.error, OSError, ValueError):
            return None

    def _stars(self):
        import random
        rnd = random.Random(4)
        stars = self.pg.Surface((self.w, self.h))
        stars.fill(NIGHT)
        for _ in range(int(260 * self.w * self.h / (1920 * 1080))):
            b = rnd.randint(50, 140)
            stars.set_at((rnd.randint(0, self.w - 1), rnd.randint(0, self.h - 1)), (b, max(0, b - 20), min(255, b + 30)))
        return stars

    def draw(self, s):
        px = self.px
        self.surface.blit(self.stars, (0, 0))
        top, bottom = px(92), self.h - px(52)
        if self.logo:
            self.surface.blit(self.logo, (px(36), px(14)), special_flags=self.pg.BLEND_ADD)
            w = self.logo.get_width()
        else:
            w = self.text("CASTLECADE", 46, MAGENTA, px(36), px(26), bold=True)
        self.text("button colors", 30, DIM, px(54) + w, px(36))
        status = "Board connected" if s.connected else "Board not connected"
        self.text(status, 24, DIM if s.connected else WARN, self.w - px(36), px(36), right=True)
        if s.mode == "list":
            self._browse(s, top, bottom)
        else:
            self._edit(s, top, bottom)
        if s.mode in POPUPS:
            self._choices(s)
        elif s.mode == "name":
            self._naming(s)
        self._footer(s, bottom)

    # --- browsing ---------------------------------------------------------------------

    def _browse(self, s, top, bottom):
        pg, px = self.pg, self.px
        split = int(self.w * 0.42)
        self.text(s.heading, 32, HEADING, px(36), top, max_width=split - px(60), bold=True)
        tags = mixed(s.rows)
        y0, line = top + px(46), px(42)
        visible = max((bottom - y0 - px(10)) // line, 1)
        first = min(max(s.row - visible // 2, 0), max(len(s.rows) - visible, 0))
        y = y0
        for index in range(first, min(first + visible, len(s.rows))):
            row, here = s.rows[index], index == s.row
            if here:
                pg.draw.rect(self.surface, BAR, (px(24), y, split - px(36), line - px(4)),
                             border_radius=px(4))
            quiet = TEXT if here else DIM
            right = split - px(28)
            if row["kind"] == "folder":
                self.text(">", 28, quiet, right, y + px(9), right=True, bold=True)
                right -= px(26)
            if row["colors"]:
                right = self._dots(row["colors"], right, y + (line - px(4)) // 2, px(7))
            elif row["note"]:
                right -= self.text(row["note"], 22, quiet, right, y + px(12), right=True) + px(10)
            label, tag = row_text(row, tags)
            room = right - px(54)
            tag_w = self.font(28, True).size(" " + tag)[0] if tag else 0
            w = self.text(label, 28, TEXT, px(40), y + px(10), max_width=room - tag_w, bold=True)
            if tag:
                self.text(tag, 28, TEXT if here else TAG, px(40) + w + px(8), y + px(10), bold=True)
            y += line
        if len(s.rows) > visible:
            bar_h = max(px(30), (bottom - y0) * visible // len(s.rows))
            bar_y = y0 + (bottom - y0 - bar_h) * first // max(len(s.rows) - visible, 1)
            pg.draw.rect(self.surface, FAINT, (split - px(6), bar_y, px(3), bar_h))

        area = pg.Rect(split + px(20), top + px(30), self.w - split - px(50), bottom - top - px(120))
        row = s.rows[s.row] if s.rows else None
        colors = s.preview() if row else None
        if colors is not None:
            full = {name: colors.get(name, "#000000") for name in s.board_colors}
            self.panel.draw(self.surface, area, full, font=self.font(20))
            hint = "%s: edit these colors" % self.mapping.label("select")
        elif row:
            what = row["open"][0]
            hint = {"system": "Lit game by game with its cabinet colors. %s: pick a game",
                    "group": "%s: pick a system", "folder": "%s: open",
                    "custom": "%s: see its games", "filter": "%s: see its games",
                    "recent": "%s: see the games you played last",
                    "saver": "What the buttons do during Batocera's screensaver. %s: change",
                    "brightness": "How bright every button color is. %s: next level",
                    "press": "What a button's light does while you hold it. %s: next",
                    "dim": "When a dark spot sweeps across the buttons. %s: next",
                    "saver_effect": "The board's own animations. %s: next one",
                    "saver_wait": "How long after the screensaver starts. %s: next"}.get(what, "%s: open")
            hint = hint % self.mapping.label("select")
        else:
            hint = ""
        if row:
            self.text(row["label"], 40, TEXT, area.centerx, area.bottom + px(18), center=True,
                      max_width=area.width, bold=True)
            self.text(hint, 26, DIM, area.centerx, area.bottom + px(62), center=True, max_width=area.width)

    def _dots(self, colors, right, cy, radius):
        x = right - radius
        for color in reversed(colors):
            self.pg.draw.circle(self.surface, _rgb(color), (x, cy), radius)
            x -= radius * 2 + self.px(5)
        return x - radius

    # --- editing ------------------------------------------------------------------------

    def _edit(self, s, top, bottom):
        pg, px = self.pg, self.px
        self.text(s.title, 40, TEXT, px(36), top - px(6), max_width=self.w - px(72), bold=True)
        note = s.source + ("   Unsaved changes." if s.dirty else "")
        self.text(note, 24, WARN if s.dirty else DIM, px(36), top + px(34), max_width=self.w - px(72))
        strip = px(96)
        area = pg.Rect(px(24), top + px(62), self.w - px(48), bottom - top - px(62) - strip)
        self.panel.draw(self.surface, area, s.shown_colors(), selected=s.current, font=self.font(22))

        y = bottom - strip + px(8)
        picking = s.mode in ("colors", "fill")
        if s.mode == "fill":
            label = "Color for every button"
        elif picking:
            label = "Color for %s" % spoken(s.current)
        else:
            label = "%s: change %s" % (self.mapping.label("select"), spoken(s.current))
        x0 = px(380)
        self.text(label, 24, CYAN if picking else SOFT, px(36), y + px(6), max_width=x0 - px(48))
        name = shown_color(s)
        shade = _rgb(screens.COLORS[s.color_index] if picking else s.draft[s.current])
        self.pg.draw.circle(self.surface, shade, (px(48), y + px(54)), px(11))
        self.pg.draw.circle(self.surface, DIM, (px(48), y + px(54)), px(11), 1)
        self.text(name, 36, TEXT, px(70), y + px(40), max_width=x0 - px(82), bold=True)
        count = len(screens.COLORS)
        meters = px(470) if s.mode != "fill" else 0
        step = min((self.w - x0 - px(40) - meters) // count, px(54))
        if meters:
            mx = self.w - meters
            self._meter("This button", s.levels.get(s.current, 100), mx, y + px(10), s.mode == "colors")
            self._meter("Whole palette", s.level, mx, y + px(50), s.mode == "panel")
        r = int(step * 0.34)
        for index, value in enumerate(screens.COLORS):
            cx, cy = x0 + index * step + step // 2, y + px(34)
            pg.draw.circle(self.surface, _rgb(value), (cx, cy), r)
            if value == "#000000":
                pg.draw.circle(self.surface, FAINT, (cx, cy), r, 1)
            if picking and index == s.color_index:
                pg.draw.circle(self.surface, TEXT, (cx, cy), r + px(7), max(px(3), 2))

    def _meter(self, label, level, x, y, live):
        """One brightness readout: a name, a pip for each step, and the number."""
        pg, px = self.pg, self.px
        self.text(label, 22, SOFT if live else DIM, x, y)
        steps = sorted(levels.STEPS)
        for index, value in enumerate(steps):
            box = pg.Rect(x + px(170) + index * px(34), y + px(4), px(26), px(18))
            if value <= level:
                pg.draw.rect(self.surface, CYAN if live else SOFT, box)
            else:
                pg.draw.rect(self.surface, FAINT, box, max(px(2), 1))
        self.text("%d%%" % level, 24, TEXT if live else SOFT, x + px(170) + len(steps) * px(34) + px(12),
                  y - px(1), bold=True)

    def _choices(self, s):
        pg, px = self.pg, self.px
        w, line = px(520), px(54)
        h = px(84) + line * len(s.options)
        box = pg.Rect((self.w - w) // 2, (self.h - h) // 2, w, h)
        pg.draw.rect(self.surface, (12, 8, 26), box)
        pg.draw.rect(self.surface, CYAN, box, max(px(2), 1))
        heading = POPUPS[s.mode] or s.title
        if s.mode == "palettes" and s.deleting:
            heading = "Delete a palette"
        if s.mode == "delete":
            heading = "Delete the palette %s?" % s.doomed[0]
        self.text(heading, 32, TEXT, box.x + px(28), box.y + px(22), max_width=w - px(56))
        for index, option in enumerate(s.options):
            y = box.y + px(70) + index * line
            if index == s.option:
                pg.draw.rect(self.surface, (24, 16, 46), (box.x + px(14), y, w - px(28), line - px(8)))
                pg.draw.rect(self.surface, CYAN, (box.x + px(14), y, px(4), line - px(8)))
            self.text(option, 30, CYAN if index == s.option else SOFT, box.x + px(32), y + px(10))

    def _naming(self, s):
        """The letters to pick with the stick while naming a palette."""
        pg, px = self.pg, self.px
        cell, gap, wide = px(62), px(8), px(112)
        w = px(48) + 10 * (cell + gap) - gap + px(48)
        last = screens.KEYS[-1]
        words = [k for k in last if len(k) > 1]
        w = max(w, px(96) + (len(last) - len(words)) * (cell + gap) + len(words) * (wide + gap) - gap)
        h = px(170) + len(screens.KEYS) * (cell + gap) + px(20)
        box = pg.Rect((self.w - w) // 2, (self.h - h) // 2, w, h)
        pg.draw.rect(self.surface, (12, 8, 26), box)
        pg.draw.rect(self.surface, CYAN, box, max(px(2), 1))
        self.text("Name this palette", 32, TEXT, box.x + px(28), box.y + px(22))
        field = pg.Rect(box.x + px(28), box.y + px(70), w - px(56), px(64))
        pg.draw.rect(self.surface, (4, 2, 10), field)
        pg.draw.rect(self.surface, CYAN if s.in_field else BAR, field, max(px(4 if s.in_field else 2), 1))
        self.text(s.name, 40, TEXT, field.x + px(16), field.y + px(14), bold=True)
        if s.in_field or int(time.monotonic() * 2) % 2 == 0:
            before = self.font(40, True).size(s.name[:s.at])[0]
            pg.draw.rect(self.surface, CYAN, (field.x + px(16) + before, field.y + px(12), px(3), px(40)))
        y = field.bottom + px(22)
        for r, keys in enumerate(screens.KEYS):
            x = box.x + px(48) if r < len(screens.KEYS) - 1 else \
                box.x + (w - sum((wide if len(k) > 1 else cell) + gap for k in keys) + gap) // 2
            for c, key in enumerate(keys):
                kw = wide if len(key) > 1 else cell
                here = [r, c] == list(s.key) and not s.in_field
                pg.draw.rect(self.surface, BAR if here else (26, 20, 48), (x, y, kw, cell), border_radius=px(6))
                self.text(key, 34 if len(key) == 1 else 26, TEXT if here else SOFT, x + kw // 2,
                          y + (px(18) if len(key) == 1 else px(21)), center=True, bold=True)
                x += kw + gap
            y += cell + gap

    def _footer(self, s, bottom):
        m = self.mapping.label
        hints = {
            "list": "Stick: move    %s: open    %s: back    %s / %s: previous / next letter"
                    % (m("select"), m("back"), m("letter_prev"), m("letter_next")),
            "panel": "Stick: pick a button    %s: change color    %s / %s: palette brighter / dimmer    "
                     "%s: save    %s: more    %s: back"
                     % (m("select"), m("letter_prev"), m("letter_next"), m("save"), m("menu"), m("back")),
            "colors": "Stick left/right: pick a color    up/down: this button brighter / dimmer    "
                      "%s: keep it    %s: put it back" % (m("select"), m("back")),
            "fill": "Stick left/right: pick a color    %s: keep it    %s: put the old colors back"
                    % (m("select"), m("back")),
            "name": "Stick: move in the box    %s: back to the letters    %s / %s: cursor right / left    "
                    "%s: save    %s: leave" % (m("select"), m("letter_prev"), m("letter_next"),
                                               m("save"), m("back"))
                    if s.in_field else
                    "Stick: pick a letter (up: into the name)    %s: type it    %s / %s: cursor right / left    "
                    "%s: save    %s: leave" % (m("select"), m("letter_prev"), m("letter_next"),
                                               m("save"), m("back")),
            "palettes": "Stick: up/down to see one    %s: delete it    %s: cancel" % (m("select"), m("back"))
                        if s.deleting else
                        "Stick: up/down to try one    %s: use it    %s: delete it    %s: cancel"
                        % (m("select"), m("menu"), m("back")),
        }
        hint = hints.get(s.mode, "Stick: up/down    %s: choose    %s: cancel" % (m("select"), m("back")))
        self.pg.draw.rect(self.surface, (8, 5, 18), (0, bottom, self.w, self.h - bottom))
        if s.message:
            self.text(s.message, 24, WARN, self.px(36), bottom + self.px(6), max_width=self.w - self.px(72))
            self.text(hint, 22, DIM, self.px(36), bottom + self.px(30), max_width=self.w - self.px(72))
        else:
            self.text(hint, 24, DIM, self.px(36), bottom + self.px(16), max_width=self.w - self.px(72))


def _keys(pygame):
    return ({pygame.K_RETURN: "select", pygame.K_SPACE: "select", pygame.K_ESCAPE: "back",
             pygame.K_BACKSPACE: "back", pygame.K_s: "save", pygame.K_m: "menu", pygame.K_TAB: "jump",
             pygame.K_PAGEUP: "page_up", pygame.K_PAGEDOWN: "page_down",
             pygame.K_LEFTBRACKET: "letter_prev", pygame.K_RIGHTBRACKET: "letter_next"},
            {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right"})


PRESSES_LOGGED = 40      # the first presses of each run go to the log, to check a button's number


def press_line(n, name, button, actions, batocera):
    return "editor: button %d on %d %s (%s) -> %s" % (
        button, n, name, "Batocera setup" if batocera else "editor-input.json", ", ".join(actions) or "nothing")


def button_actions(batocera, editor):
    """Both actions a button has. A button can be L1/R1 in Batocera and Save or More in the
    editor; lists only use the letter jumps and the panel only uses Save and More."""
    return [a for i, a in enumerate((batocera, editor)) if a and a not in (batocera, editor)[:i]]


def pad_actions(pad, guid, button, mapping):
    """What a controller's button does. The cabinet's own encoder (and a controller Batocera has
    no setup for) goes by button number, from editor-input.json. Any other controller goes by the
    names in Batocera's controller setup, so OK, back and Start are where its menus have them."""
    if pad is None or inputmap.is_panel(guid):
        return button_actions(pad and pad.button(button), mapping.button(button))
    return button_actions(pad.button(button), pad.face(button))


class Controllers:
    """The controllers connected right now, each with Batocera's setup for it (or None)."""

    def __init__(self, batocera):
        self.batocera = batocera
        self._known = {}        # {instance id: (joystick, pad)}, in the order they connected

    def add(self, stick):
        stick.init()
        key = stick.get_instance_id() if hasattr(stick, "get_instance_id") else len(self._known)
        if key not in self._known:
            self._known[key] = (stick, inputmap.batocera_pad(self.batocera, _guid(stick), stick.get_name()))
        return key

    def remove(self, instance):
        self._known.pop(instance, None)

    def find(self, instance):
        return self._known.get(instance, (None, None))

    def all(self):
        return list(self._known.values())

    def items(self):
        return list(self._known.items())


def pick_display(sizes, choice):
    """(index, size) of the screen to fill: the largest one, so a marquee is never used even
    when it is listed first (on CastleCade the 1920x360 marquee comes before the main screen).
    RPEGBLINKY_DISPLAY=2 picks the second screen instead."""
    if not sizes:
        return 0, (0, 0)
    try:
        index = int(choice) - 1
    except (TypeError, ValueError):
        index = -1
    if not 0 <= index < len(sizes):
        index = max(range(len(sizes)), key=lambda i: (sizes[i][0] * sizes[i][1], -i))
    return index, tuple(sizes[index])


def _log(home, lines):
    try:
        with open(os.path.join(home, "rpegblinky.log"), "a") as f:
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            f.writelines("%s  %s\n" % (stamp, line) for line in lines)
    except OSError:
        pass


def _systems_cfgs():
    path = os.environ.get("RPEGBLINKY_ES_SYSTEMS")
    return [path] if path else None


def _guid(stick):
    try:
        return stick.get_guid()
    except AttributeError:      # pygame before 2.1
        return ""


def _log_controllers(home, sticks, settle, pads):
    """Write which controllers the editor sees, and which inputs it ignores, to rpegblinky.log."""
    lines = ["editor: %d controller(s)" % len(sticks)]
    for n, stick in enumerate(sticks):
        lines.append("editor:   %d %s (%s): %d axes, %d hats, %d buttons, directions from %s" % (
            n, stick.get_name(), _guid(stick), stick.get_numaxes(), stick.get_numhats(),
            stick.get_numbuttons(), "Batocera" if pads[n] else "editor-input.json"))
    for n, name, what in settle.ignored():
        lines.append("editor:   ignoring %s on %d %s (pushed since the editor opened)" % (what, n, name))
    try:
        with open(os.path.join(home, "rpegblinky.log"), "a") as f:
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            f.writelines("%s  %s\n" % (stamp, line) for line in lines)
    except OSError:
        pass


def main():
    import pygame

    home = cli.default_home()
    roms = os.environ.get("RPEGBLINKY_ROMS", "/userdata/roms")
    mapping = inputmap.load(home)
    pygame.init()
    pygame.joystick.init()
    window = os.environ.get("RPEGBLINKY_WINDOW")
    if window:
        surface = pygame.display.set_mode(tuple(int(n) for n in window.lower().split("x")))
    else:
        sizes = pygame.display.get_desktop_sizes() if hasattr(pygame.display, "get_desktop_sizes") else []
        index, size = pick_display(sizes, os.environ.get("RPEGBLINKY_DISPLAY"))
        try:
            surface = pygame.display.set_mode(size, pygame.FULLSCREEN, display=index)
        except TypeError:                                   # Pygame 1 has no display argument
            surface = pygame.display.set_mode(size, pygame.FULLSCREEN)
        pygame.mouse.set_visible(False)
        _log(home, ["editor: screens %s, using screen %d at %dx%d" % (
            ", ".join("%dx%d" % s for s in sizes) or "unknown", index + 1, *surface.get_size())])
    pygame.display.set_caption("RPEG Blinky")
    # Directions come from Batocera's controller settings where it has the controller.
    controllers = Controllers(inputmap.load_batocera(
        os.environ.get("RPEGBLINKY_ES_INPUT", inputmap.BATOCERA_INPUT)))
    for i in range(pygame.joystick.get_count()):
        controllers.add(pygame.joystick.Joystick(i))
    added = getattr(pygame, "JOYDEVICEADDED", None)
    removed = getattr(pygame, "JOYDEVICEREMOVED", None)
    typing_keys = {pygame.K_RETURN: "return", pygame.K_KP_ENTER: "return", pygame.K_ESCAPE: "escape",
                   pygame.K_BACKSPACE: "backspace"}

    s = screens.Screen(editor.Editor(home, roms, cli.limited(cli._open_boards, home),
                                     es_dir=os.environ.get("RPEGBLINKY_ES_DIR", editor.carousel.ES_DIR),
                                     systems_cfgs=_systems_cfgs()))
    view = View(pygame, surface, mapping)
    presses, held = _keys(pygame)
    repeat = inputmap.Repeater()
    guard, dropped_logged = inputmap.TypingGuard(), 0
    settle = inputmap.Settle()
    started, reported = time.monotonic(), False
    logged_presses = 0
    trigger_state = {}
    clock = pygame.time.Clock()
    player, said = music.begin(pygame)
    _log(home, [said])
    track_ended = music.ended(pygame)
    try:
        while not s.quit:
            actions, ignored = [], []
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    s.quit = True
                elif event.type == track_ended:
                    if player:
                        player.next()
                elif event.type == pygame.KEYDOWN and s.mode == "name":
                    # a real keyboard types the name: S, M and Space are letters here
                    # a panel button can arrive as a letter as well: the guard drops those
                    typed = name_key(typing_keys.get(event.key, ""), getattr(event, "unicode", ""))
                    if typed and not guard.key(typed, time.monotonic()):
                        ignored.append(typed)
                elif event.type == pygame.KEYDOWN and event.key in presses:
                    actions.append(presses[event.key])
                elif added is not None and event.type == added:
                    try:
                        stick = pygame.joystick.Joystick(event.device_index)
                        key = controllers.add(stick)
                        _log(home, ["editor: connected %s (%s), set up from %s" % (
                            stick.get_name(), _guid(stick),
                            "Batocera" if controllers.find(key)[1] else "editor-input.json")])
                    except pygame.error as error:
                        _log(home, ["editor: a controller connected but could not be opened: %s" % error])
                elif removed is not None and event.type == removed:
                    stick = controllers.find(event.instance_id)[0]
                    if stick is not None:
                        _log(home, ["editor: disconnected %s" % stick.get_name()])
                    controllers.remove(event.instance_id)
                    trigger_state.pop(event.instance_id, None)
                elif event.type == pygame.JOYBUTTONDOWN:
                    key = getattr(event, "instance_id", getattr(event, "joy", 0))
                    stick, pad = controllers.find(key)
                    if stick is None:
                        continue
                    ignored += guard.pad(time.monotonic())
                    pressed_actions = pad_actions(pad, _guid(stick), event.button, mapping)
                    actions += pressed_actions
                    if logged_presses < PRESSES_LOGGED:
                        logged_presses += 1
                        _log(home, [press_line(key, stick.get_name(), event.button, pressed_actions,
                                               pad is not None)])
            direction = None
            pressed = pygame.key.get_pressed()
            for key, name in held.items():
                if pressed[key]:
                    direction = name
            for n, (stick, pad) in controllers.items():
                if pad:
                    pulled = pad.pulled(stick.get_axis, mapping.dead_zone, trigger_state.setdefault(n, {}))
                    if pulled:
                        ignored += guard.pad(time.monotonic())
                    actions += pulled
                    direction = direction or pad.read(
                        stick.get_axis, stick.get_hat, stick.get_button, mapping.dead_zone)
                    continue
                for hat in range(stick.get_numhats()):
                    move = mapping.hat(stick.get_hat(hat))
                    if settle.live((n, stick.get_name(), "hat %d" % hat), move is not None):
                        direction = direction or move
                for axis in range(stick.get_numaxes()):
                    value = stick.get_axis(axis)
                    if settle.live((n, stick.get_name(), "axis %d" % axis), abs(value) >= mapping.dead_zone):
                        direction = direction or mapping.axis(axis, value)
            if not reported and time.monotonic() - started > 2:
                reported = True
                _log_controllers(home, [stick for stick, _ in controllers.all()], settle,
                                 [pad for _, pad in controllers.all()])
            for kind, value in guard.due(time.monotonic()):
                if s.mode != "name":
                    break
                if kind == "typed":
                    s.typed(value)
                else:
                    s.handle(value)
            for kind, value in ignored[:max(0, 12 - dropped_logged)]:
                dropped_logged += 1
                _log(home, ["editor: ignored the key %r, it came with a controller button" % value])
            actions += repeat.update(direction, time.monotonic())
            for action in actions:
                if s.mode != "list" and action.startswith("page_"):
                    action = action[5:]
                s.handle(action)
            view.draw(s)
            pygame.display.flip()
            clock.tick(30)
    finally:
        if player:
            player.stop()
        s.close()
        pygame.quit()


if __name__ == "__main__":
    main()
