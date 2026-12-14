"""The on-cabinet editor's behaviour, driven the way the joystick drives it. No display involved."""
import gzip
import os
import tempfile
import unittest

from rpegblinky import brightness, device, dim, editor, events, palettes, press, screen, saver
from rpegblinky.fakeboard import FakeBoard

WHITE, RED = (255, 255, 255), (255, 0, 0)
INI = "[sf2]\nP1_BUTTON1=Red\nP1_BUTTON2=Blue\nP2_BUTTON1=Lime\n"


def gamelist(*games):
    return "<gameList>" + "".join("<game><path>./%s.zip</path><name>%s</name></game>" % (rom, name)
                                  for rom, name in games) + "</gameList>"


class ScreenCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home, self.roms = os.path.join(d.name, "home"), os.path.join(d.name, "roms")
        self.es = os.path.join(d.name, "es")
        os.makedirs(self.es)
        os.makedirs(self.home)
        lists = {"mame": gamelist(("alpha", "Alpha"), ("amidar", "Amidar"), ("galaga", "Galaga"),
                                  ("pacman", "Pac-Man"), ("sf2", "Street Fighter II")),
                 "snes": gamelist(("zelda", "Zelda"))}
        for system, text in lists.items():
            os.makedirs(os.path.join(self.roms, system))
            with open(os.path.join(self.roms, system, "gamelist.xml"), "w") as f:
                f.write(text)
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write(INI)
        self.fakes = [FakeBoard(player=1, buttons=(5, 6, 7, 9, 16), color=WHITE),
                      FakeBoard(player=2, buttons=(5, 6), color=WHITE)]
        self.s = self.make()

    def make(self):
        ed = editor.Editor(self.home, self.roms, lambda: [device.Board(f, "fake") for f in self.fakes],
                           es_dir=self.es, systems_cfgs=[])
        return screen.Screen(ed)

    def press(self, *actions):
        for action in actions:
            self.s.handle(action)

    def goto(self, name):
        self.s.row = [r["label"] for r in self.s.rows].index(name)

    def game(self, name):
        """From the home screen, into the mame game list and onto a game."""
        self.goto("mame")
        self.press("select")
        self.goto(name)

    def sections(self):
        return palettes.read_sections(os.path.join(self.home, "Colors.ini"))


class Home(ScreenCase):
    def labels(self):
        return [r["label"] for r in self.s.rows]

    def open(self, *labels):
        for label in labels:
            self.goto(label)
            self.press("select")

    def test_home_lists_the_menu_colors_then_the_collections(self):
        self.assertEqual(self.labels(), ["Menu and default colors", "Screensaver lights", "Brightness", "When pressed", "Dim animation", "mame", "snes"])
        self.assertEqual(self.s.row, 0)

    def test_dim_animation_steps_through_its_choices(self):
        self.goto("Dim animation")
        self.assertEqual(self.s.rows[self.s.row]["note"], "One after the other")
        self.press("select")
        self.assertEqual(dim.load(self.home), "In sync")
        self.assertEqual(self.s.rows[self.s.row]["note"], "In sync")
        self.assertEqual(self.s.message, "Dim animation: In sync.")
        self.press("select")
        self.assertEqual(dim.load(self.home), "Crossing")
        self.press("select")
        self.assertEqual(dim.load(self.home), "Off")

    def test_a_system_with_a_default_opens_its_colors_on_the_panel(self):
        self.open("snes")
        self.assertEqual((self.s.mode, self.s.target), ("panel", ("fallback", "snes")))

    def test_an_arcade_system_has_no_default_so_it_opens_its_games(self):
        self.open("mame")
        self.assertEqual((self.s.mode, self.labels()),
                         ("list", ["Alpha", "Amidar", "Galaga", "Pac-Man", "Street Fighter II"]))

    def test_game_lists_are_only_read_when_opened(self):
        ed = editor.Editor(self.home, self.roms, lambda: [], es_dir=self.es, systems_cfgs=[])
        read, games = [], ed.games
        ed.games = lambda system: read.append(system) or games(system)
        self.s = screen.Screen(ed)
        self.assertEqual(read, [])
        self.open("mame")
        self.assertEqual(read, ["mame"])

    def test_edit_a_game_from_a_systems_colors(self):
        self.open("snes")
        self.press("menu")
        self.assertEqual(self.s.options[0], "Edit a game...")
        self.press("select")
        self.assertEqual((self.s.mode, self.labels()), ("list", ["Zelda"]))

    def test_back_from_a_game_list_returns_to_the_row_you_came_from(self):
        self.open("mame")
        self.press("back")
        self.assertEqual(self.s.rows[self.s.row]["label"], "mame")
        self.assertFalse(self.s.quit)

    def test_left_goes_back_and_right_opens(self):
        self.goto("mame")
        self.press("right")
        self.assertEqual(self.labels()[0], "Alpha")
        self.press("left")
        self.assertEqual(self.labels()[0], "Menu and default colors")
        self.press("left")
        self.assertFalse(self.s.quit)

    def test_back_from_home_quits(self):
        self.press("back")
        self.assertTrue(self.s.quit)

    def test_recently_played_games_are_one_row_away(self):
        events._remember(self.home, "mame", os.path.join(self.roms, "mame", "sf2.zip"))
        self.s = self.make()
        self.assertEqual(self.labels()[1], "Recently played")
        self.open("Recently played")
        self.assertEqual(self.labels(), ["Street Fighter II"])

    def test_games_with_their_own_colors_are_marked(self):
        self.open("mame")
        marks = {r["label"]: r["note"] for r in self.s.rows}
        self.assertEqual(marks["Street Fighter II"], "own colors")
        self.assertNotEqual(marks["Galaga"], "own colors")

    def test_next_and_previous_letter(self):
        self.open("mame")
        self.press("letter_next")
        self.assertEqual(self.s.rows[self.s.row]["label"], "Galaga")
        self.press("jump")
        self.assertEqual(self.s.rows[self.s.row]["label"], "Pac-Man")
        self.press("letter_prev")
        self.assertEqual(self.s.rows[self.s.row]["label"], "Galaga")
        self.press("letter_prev")
        self.assertEqual(self.s.rows[self.s.row]["label"], "Alpha")

    def test_down_and_up_stop_at_the_ends(self):
        self.open("mame")
        self.press(*["up"] * 5)
        self.assertEqual(self.s.row, 0)
        self.press(*["down"] * 50)
        self.assertEqual(self.s.rows[self.s.row]["label"], "Street Fighter II")

    def test_page_down_moves_ten_rows(self):
        self.open("mame")
        self.press("page_down")
        self.assertEqual(self.s.row, len(self.s.rows) - 1)

    def test_the_highlighted_row_previews_its_colors(self):
        self.goto("snes")
        self.assertEqual(self.s.preview()["P1_BUTTON1"], "#8000FF")        # SNES purple
        self.goto("mame")
        self.assertIsNone(self.s.preview())                               # lit per game
        self.open("mame")
        self.goto("Street Fighter II")
        self.assertEqual(self.s.preview()["P1_BUTTON1"], "#FF0000")

    def test_no_game_lists_at_all_says_so(self):
        self.roms = self.roms + "-missing"
        self.s = self.make()
        self.assertIn("No game lists", self.s.message)


class ScreensaverLights(ScreenCase):
    def setUp(self):
        super().setUp()
        self.s = self.make()
        self.goto("Screensaver lights")

    def rows(self):
        return [(r["label"], r["note"]) for r in self.s.rows]

    def test_the_home_row_says_what_is_chosen(self):
        self.assertEqual(self.s.rows[self.s.row]["note"], "Rainbow after 15 seconds")

    def test_opening_it_lists_the_effect_and_the_wait(self):
        self.press("select")
        self.assertEqual(self.rows(), [("Effect", "Rainbow"), ("Wait", "15 seconds")])

    def test_select_steps_to_the_next_choice_and_saves_it(self):
        self.press("select", "select", "down", "select")
        self.assertEqual(self.rows(), [("Effect", "Breathing"), ("Wait", "30 seconds")])
        self.assertEqual(saver.load(self.home), {"effect": "Breathing", "wait": 30})

    def test_back_returns_home_with_the_new_choice_shown(self):
        self.press("select", "select", "back")
        self.assertEqual(self.s.rows[self.s.row]["note"], "Breathing after 15 seconds")

    def test_it_has_no_panel_preview(self):
        self.assertIsNone(self.s.preview())
        self.press("select")
        self.assertIsNone(self.s.preview())


class Brightness(ScreenCase):
    def setUp(self):
        super().setUp()
        self.goto("Brightness")

    def test_the_home_row_says_the_level(self):
        self.assertEqual(self.s.rows[self.s.row]["note"], "100%")

    def test_select_steps_to_the_next_level_and_saves_it(self):
        self.press("select")
        self.assertEqual(self.s.rows[self.s.row]["note"], "75%")
        self.assertEqual(brightness.load(self.home), 75)
        self.assertEqual(self.s.message, "Brightness: 75%.")

    def test_the_real_buttons_change_straight_away(self):
        events.handle(self.home, "frontend-start", [], self.s.editor.open_boards, lambda s: None)
        lit = self.fakes[0].colors[0]
        self.press("select", "select")
        self.assertEqual(self.fakes[0].colors[0], brightness.scale(lit, 50))

    def test_it_has_no_panel_preview(self):
        self.assertIsNone(self.s.preview())


class Collections(ScreenCase):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.es, "collections"))
        with open(os.path.join(self.es, "es_settings.cfg"), "w") as f:
            f.write('<config><string name="CollectionSystemsCustom" value="fighters" /></config>')
        with open(os.path.join(self.es, "collections", "custom-fighters.cfg"), "w") as f:
            f.write("./%s/mame/sf2.zip\n./%s/snes/zelda.zip\n" % ((os.path.basename(self.roms),) * 2))
        with open(os.path.join(self.es, "collections", "pac.xcc"), "w") as f:
            f.write('<filter name="pac"><text>PAC</text></filter>')
        self.s = self.make()

    def open(self, *labels):
        for label in labels:
            self.goto(label)
            self.press("select")

    def test_a_custom_collection_lists_its_games_from_every_system(self):
        self.open("fighters")
        self.assertEqual([(r["label"], r["open"][1]) for r in self.s.rows],
                         [("Street Fighter II", "mame"), ("Zelda", "snes")])

    def test_a_title_filter_collection_lists_matching_games(self):
        self.open("More collections", "pac")
        self.assertEqual([r["label"] for r in self.s.rows], ["Pac-Man"])

    def test_a_system_without_its_own_colors_previews_the_castlecade_default(self):
        os.makedirs(os.path.join(self.roms, "ports"))
        with open(os.path.join(self.roms, "ports", "gamelist.xml"), "w") as f:
            f.write(gamelist(("doom", "Doom")))
        self.s = self.make()
        self.goto("ports")
        menu = self.s.editor.menu()["colors"]
        self.assertEqual(self.s.preview()["P1_BUTTON1"], menu["P1_BUTTON1"])
        self.assertEqual(self.s.rows[self.s.row]["note"], "CastleCade default")

    def test_the_jump_button_does_nothing_on_the_panel(self):
        self.goto("snes")
        self.press("select")
        before = (self.s.mode, list(self.s.cursor), dict(self.s.draft))
        self.press("jump")
        self.assertEqual((self.s.mode, list(self.s.cursor), dict(self.s.draft)), before)

    def test_save_and_more_do_nothing_in_a_list(self):
        self.goto("mame")
        self.press("save", "menu")
        self.assertEqual((self.s.mode, self.s.rows[self.s.row]["label"]), ("list", "mame"))

    def test_folders_and_collections_have_no_preview(self):
        for label in ("fighters", "More collections"):
            self.goto(label)
            self.assertIsNone(self.s.preview())

    def test_a_game_from_a_collection_is_edited_under_its_own_system(self):
        self.open("fighters", "Zelda")
        self.assertEqual(self.s.target[:2], ("game", "snes"))


class Panel(ScreenCase):
    def enter(self, name="Street Fighter II"):
        self.game(name)
        self.press("select")

    def test_select_opens_the_panel_with_the_boards_wired_buttons(self):
        self.enter()
        self.assertEqual(self.s.mode, "panel")
        self.assertEqual([[c["name"] for c in p["controls"]] for p in self.s.players],
                         [["P1_BUTTON1", "P1_BUTTON2", "P1_BUTTON3", "P1_BUTTON4", "P1_START"],
                          ["P2_BUTTON1", "P2_BUTTON2"]])

    def test_panel_shows_the_games_colors_and_black_for_buttons_it_leaves_out(self):
        self.enter()
        self.assertEqual((self.s.draft["P1_BUTTON1"], self.s.draft["P1_BUTTON3"]), ("#FF0000", "#000000"))

    def test_a_game_with_no_palette_starts_from_the_colors_it_gets_now(self):
        self.enter("Alpha")
        self.assertEqual(self.s.draft["P1_BUTTON1"], "#8000FF")      # the CastleCade default

    def test_opening_the_panel_lights_the_cabinet_with_the_games_colors(self):
        self.enter()
        self.assertEqual(self.fakes[0].colors[0], RED)

    def test_stick_moves_between_buttons_and_across_to_player_two(self):
        self.enter()
        self.press("right", "right")
        self.assertEqual(self.s.current, "P1_BUTTON3")
        self.press("right")
        self.assertEqual(self.s.current, "P2_BUTTON1")
        self.press("left")
        self.assertEqual(self.s.current, "P1_BUTTON3")

    def test_down_moves_a_row_and_stops_at_the_last_row(self):
        self.enter()
        self.press("down")
        self.assertEqual(self.s.current, "P1_BUTTON4")
        self.press("down")
        self.assertEqual(self.s.current, "P1_BUTTON4")

    def test_picking_a_color_changes_the_draft_and_the_real_button_as_you_move(self):
        self.enter()
        self.press("select")
        self.assertEqual(self.s.mode, "colors")
        start = self.s.color_index
        self.press("right")
        chosen = screen.COLORS[(start + 1) % len(screen.COLORS)]
        self.assertEqual(self.s.draft["P1_BUTTON1"], chosen)
        self.assertEqual("#%02X%02X%02X" % self.fakes[0].colors[0], chosen)

    def test_the_color_strip_opens_on_the_buttons_current_color(self):
        self.enter()
        self.press("select")
        self.assertEqual(screen.COLORS[self.s.color_index], "#FF0000")

    def test_back_from_the_color_strip_puts_the_old_color_back(self):
        self.enter()
        self.press("select", "right", "right", "back")
        self.assertEqual((self.s.mode, self.s.draft["P1_BUTTON1"]), ("panel", "#FF0000"))
        self.assertFalse(self.s.dirty)

    def test_select_in_the_color_strip_keeps_the_color(self):
        self.enter()
        self.press("select", "right", "select")
        self.assertEqual(self.s.mode, "panel")
        self.assertTrue(self.s.dirty)

    def test_without_a_board_a_standard_two_player_panel_is_shown_with_a_warning(self):
        self.fakes = []
        self.s = self.make()
        self.enter()
        self.assertEqual(len(self.s.players), 2)
        self.assertIn("P1_JOYSTICK", self.s.draft)
        self.assertIn("not connected", self.s.message)


class NearestButton(ScreenCase):
    """On the full panel the stick goes to the nearest button in the direction pushed."""

    def setUp(self):
        super().setUp()
        self.fakes = []
        self.s = self.make()
        self.game("Street Fighter II")
        self.press("select")

    def at(self, name):
        for p, player in enumerate(self.s.players):
            for i, control in enumerate(player["controls"]):
                if control["name"] == name:
                    self.s.cursor = [p, i]
        self.assertEqual(self.s.current, name)

    def move(self, start, action):
        self.at(start)
        self.press(action)
        return self.s.current

    def test_up_from_the_first_button_reaches_the_left_small_light(self):
        self.assertEqual(self.move("P1_BUTTON1", "up"), "P1_START")

    def test_up_from_the_top_row_reaches_the_right_small_light(self):
        self.assertEqual(self.move("P1_BUTTON2", "up"), "P1_COIN")
        self.assertEqual(self.move("P1_BUTTON3", "up"), "P1_COIN")

    def test_up_from_the_bottom_row_goes_to_the_button_above(self):
        self.assertEqual(self.move("P1_BUTTON4", "up"), "P1_BUTTON1")
        self.assertEqual(self.move("P1_BUTTON6", "up"), "P1_BUTTON3")

    def test_down_from_start_and_coin_returns_to_the_buttons(self):
        self.assertEqual(self.move("P1_START", "down"), "P1_BUTTON1")
        self.assertEqual(self.move("P1_COIN", "down"), "P1_BUTTON2")

    def test_player_one_has_start_left_of_coin(self):
        self.assertEqual(self.move("P1_START", "right"), "P1_COIN")
        self.assertEqual(self.move("P1_COIN", "left"), "P1_START")

    def test_right_from_player_one_crosses_to_player_two_on_the_same_row(self):
        self.assertEqual(self.move("P1_BUTTON3", "right"), "P2_BUTTON1")
        self.assertEqual(self.move("P1_BUTTON6", "right"), "P2_BUTTON4")
        self.assertEqual(self.move("P1_COIN", "right"), "P2_COIN")

    def test_left_from_player_two_crosses_back(self):
        self.assertEqual(self.move("P2_BUTTON1", "left"), "P1_BUTTON3")
        self.assertEqual(self.move("P2_COIN", "left"), "P1_COIN")

    def test_player_two_reaches_its_start_and_coin(self):
        self.assertEqual(self.move("P2_BUTTON1", "up"), "P2_START")
        self.assertEqual(self.move("P2_BUTTON3", "up"), "P2_START")
        self.assertEqual(self.move("P2_START", "left"), "P2_COIN")

    def test_with_nothing_that_way_the_cursor_stays(self):
        self.assertEqual(self.move("P1_BUTTON4", "down"), "P1_BUTTON4")
        self.assertEqual(self.move("P1_BUTTON1", "left"), "P1_BUTTON1")
        self.assertEqual(self.move("P1_COIN", "up"), "P1_COIN")

    def test_every_button_can_be_reached_from_every_other(self):
        names = [c["name"] for p in self.s.players for c in p["controls"]]
        self.at("P1_BUTTON1")
        seen, todo = {"P1_BUTTON1"}, ["P1_BUTTON1"]
        while todo:
            start = todo.pop()
            for action in ("up", "down", "left", "right"):
                there = self.move(start, action)
                if there not in seen:
                    seen.add(there)
                    todo.append(there)
        self.assertEqual(seen, set(names))


class ColorNames(unittest.TestCase):
    def test_every_color_on_the_strip_has_its_own_name(self):
        names = [screen.color_name(c) for c in screen.COLORS]
        self.assertEqual(len(set(names)), len(screen.COLORS))
        self.assertEqual((names[0], names[5], names[9], names[13], names[15]),
                         ("Red", "Green", "Blue", "White", "Off"))

    def test_a_color_that_is_not_on_the_strip_shows_its_code(self):
        self.assertEqual(screen.color_name("#123456"), "#123456")
        self.assertEqual(screen.color_name("#ff0000"), "Red")


class FillAll(ScreenCase):
    def setUp(self):
        super().setUp()
        self.game("Street Fighter II")
        self.press("select", "menu")

    def choose(self, option):
        self.s.option = self.s.options.index(option)
        self.press("select")

    def shown(self):
        return {self.s.draft[c["name"]] for p in self.s.players for c in p["controls"]}

    def test_the_menu_offers_it_after_the_options_it_already_had(self):
        self.assertEqual(self.s.options[:3], ["Restore default", "Copy player 1 to player 2",
                                              "Fill all with one color"])
        self.assertEqual(self.s.options[-1], "Cancel")

    def test_it_starts_on_the_color_of_the_button_you_were_on(self):
        self.choose("Fill all with one color")
        self.assertEqual(self.s.mode, "fill")
        self.assertEqual(self.shown(), {"#FF0000"})

    def test_the_stick_changes_every_button_and_the_real_lights(self):
        self.choose("Fill all with one color")
        self.press("right")
        self.assertEqual(self.shown(), {"#FF6000"})
        self.assertEqual(self.fakes[0].colors[0], (255, 96, 0))
        self.assertEqual(self.fakes[1].colors[1], (255, 96, 0))

    def test_select_keeps_it_as_an_unsaved_change(self):
        self.choose("Fill all with one color")
        self.press("right", "select")
        self.assertEqual(self.s.mode, "panel")
        self.assertTrue(self.s.dirty)
        self.assertEqual(self.shown(), {"#FF6000"})

    def test_back_puts_every_button_back(self):
        before = dict(self.s.draft)
        self.choose("Fill all with one color")
        self.press("right", "right", "back")
        self.assertEqual(self.s.mode, "panel")
        self.assertEqual(self.s.draft, before)
        self.assertFalse(self.s.dirty)


class Favorites(ScreenCase):
    """Saved, named palettes: keep a set of colors you like and bring it back later."""

    def setUp(self):
        super().setUp()
        self.game("Street Fighter II")
        self.press("select")

    def choose(self, option):
        self.press("menu")
        self.s.option = self.s.options.index(option)
        self.press("select")

    def key(self, name):
        for r, row in enumerate(screen.KEYS):
            if name in row:
                self.s.key = [r, row.index(name)]
        self.press("select")

    def test_the_name_box_state_exists_before_any_naming(self):
        # the footer is drawn from it on every screen
        self.assertEqual((self.s.in_field, self.s.at), (False, 0))

    def test_the_menu_offers_saving_loading_and_deleting(self):
        self.press("menu")
        self.assertEqual(self.s.options[3:], ["Save as a palette", "Load a palette", "Delete a palette", "Cancel"])

    def test_saving_suggests_a_name_and_keeps_the_colors_under_it(self):
        self.choose("Save as a palette")
        self.assertEqual((self.s.mode, self.s.name), ("name", "Palette 1"))
        self.press("save")
        self.assertEqual(self.s.mode, "panel")
        saved = self.s.editor.favorites()
        self.assertEqual([f["name"] for f in saved], ["Palette 1"])
        self.assertEqual(saved[0]["colors"]["P1_BUTTON1"], "#FF0000")
        self.assertIn("Palette 1", self.s.message)

    def test_the_next_suggestion_skips_names_already_used(self):
        self.choose("Save as a palette")
        self.press("save")
        self.choose("Save as a palette")
        self.assertEqual(self.s.name, "Palette 2")

    def test_picking_letters_replaces_the_suggestion(self):
        self.choose("Save as a palette")
        for name in ("N", "E", "O", "N", "Space", "N", "I", "G", "H", "T", "S", "Delete"):
            self.key(name)
        self.assertEqual(self.s.name, "Neon Night")
        self.key("Done")
        self.assertEqual([f["name"] for f in self.s.editor.favorites()], ["Neon Night"])

    def test_the_stick_walks_the_letters_and_stops_at_the_edges(self):
        self.choose("Save as a palette")
        self.assertEqual(self.s.key, [0, 0])
        self.press("left", "right", "down")
        self.assertEqual(screen.KEYS[self.s.key[0]][self.s.key[1]], "L")
        self.press("down", "down", "down", "down")
        self.assertEqual(self.s.key[0], len(screen.KEYS) - 1)

    def test_a_keyboard_can_type_the_name(self):
        self.choose("Save as a palette")
        for letter in "Fire & ice":
            self.s.typed(letter)
        self.assertEqual(self.s.name, "Fire & ice")

    def test_names_stop_at_a_sensible_length_and_cannot_be_blank(self):
        self.choose("Save as a palette")
        for letter in "x" * 60:
            self.s.typed(letter)
        self.assertEqual(len(self.s.name), screen.NAME_LENGTH)
        self.key("Clear")
        self.assertEqual(self.s.name, "")
        self.press("save")
        self.assertEqual(self.s.mode, "name")
        self.assertEqual(self.s.editor.favorites(), [])

    def test_back_leaves_the_keyboard_without_saving(self):
        self.choose("Save as a palette")
        self.press("back")
        self.assertEqual(self.s.mode, "panel")
        self.assertEqual(self.s.editor.favorites(), [])

    def test_delete_takes_one_character_even_from_the_suggested_name(self):
        self.choose("Save as a palette")
        self.key("Delete")
        self.assertEqual(self.s.name, "Palette ")
        self.key("Delete")
        self.assertEqual(self.s.name, "Palette")

    def test_clear_empties_the_line(self):
        self.choose("Save as a palette")
        self.key("Delete")
        self.key("Clear")
        self.assertEqual((self.s.name, self.s.at), ("", 0))

    def test_the_text_cursor_starts_at_the_end(self):
        self.choose("Save as a palette")
        self.assertEqual(self.s.at, len("Palette 1"))

    def test_button_3_moves_the_text_cursor_right_and_button_6_moves_it_left(self):
        # on the panel button 3 is L1 (letter_prev) and button 6 is R1 (letter_next)
        self.choose("Save as a palette")
        self.press("letter_next", "letter_next")
        self.assertEqual(self.s.at, 7)
        self.press("letter_prev")
        self.assertEqual(self.s.at, 8)
        self.press("letter_prev", "letter_prev")
        self.assertEqual(self.s.at, 9)                      # stops at the end
        self.press(*["letter_next"] * 20)
        self.assertEqual(self.s.at, 0)                      # and at the start

    def test_letters_go_in_at_the_text_cursor(self):
        self.choose("Save as a palette")
        for letter in "Nen":
            self.s.typed(letter)
        self.press("letter_next")
        self.key("O")
        self.assertEqual((self.s.name, self.s.at), ("Neon", 3))

    def test_delete_takes_the_character_before_the_text_cursor(self):
        self.choose("Save as a palette")
        for letter in "Neoon":
            self.s.typed(letter)
        self.press("letter_next")
        self.key("Delete")
        self.assertEqual((self.s.name, self.s.at), ("Neon", 3))
        self.press(*["letter_next"] * 5)
        self.key("Delete")                                   # nothing before the cursor
        self.assertEqual(self.s.name, "Neon")

    def test_moving_the_text_cursor_keeps_the_suggested_name_to_edit(self):
        self.choose("Save as a palette")
        self.press("letter_next")
        self.key("X")
        self.assertEqual(self.s.name, "Palette X1")        # a capital, after the space

    def test_a_letter_after_a_space_is_a_capital_wherever_the_cursor_is(self):
        self.choose("Save as a palette")
        for letter in "Neon ight":
            self.s.typed(letter)
        self.press(*["letter_next"] * 4)
        self.key("N")
        self.assertEqual(self.s.name, "Neon Night")

    def test_up_from_the_top_row_goes_into_the_name_box(self):
        self.choose("Save as a palette")
        self.assertFalse(self.s.in_field)
        self.press("up")
        self.assertTrue(self.s.in_field)
        self.press("left", "left")
        self.assertEqual((self.s.at, self.s.key), (7, [0, 0]))
        self.press("right")
        self.assertEqual(self.s.at, 8)
        self.press("down")
        self.assertFalse(self.s.in_field)
        self.assertEqual(self.s.key, [0, 0])
        self.press("down")
        self.assertEqual(self.s.key, [1, 0])

    def test_select_in_the_name_box_goes_back_to_the_letters(self):
        self.choose("Save as a palette")
        self.press("up", "select")
        self.assertFalse(self.s.in_field)
        self.assertEqual(self.s.name, "Palette 1")

    def test_a_keyboards_backspace_rubs_out_one_character(self):
        self.choose("Save as a palette")
        self.press("rub_out")
        self.assertEqual(self.s.name, "Palette ")

    def test_names_cannot_start_with_a_space(self):
        self.choose("Save as a palette")
        self.key("Clear")
        self.key("Space")
        self.assertEqual((self.s.name, self.s.at), ("", 0))

    def test_a_full_name_takes_no_more_letters(self):
        self.choose("Save as a palette")
        for letter in "x" * screen.NAME_LENGTH:
            self.s.typed(letter)
        self.press("letter_next")
        self.s.typed("y")
        self.assertEqual((self.s.name, self.s.at), ("x" * screen.NAME_LENGTH, screen.NAME_LENGTH - 1))

    def test_saving_under_a_name_already_used_replaces_it(self):
        self.s.editor.save_favorite("Neon", {"P1_BUTTON1": "#00FF00"})
        self.choose("Save as a palette")
        for letter in "neon":
            self.s.typed(letter)
        self.press("save")
        saved = self.s.editor.favorites()
        self.assertEqual([f["name"] for f in saved], ["Neon"])
        self.assertEqual(saved[0]["colors"]["P1_BUTTON1"], "#FF0000")

    def test_loading_with_nothing_saved_says_so(self):
        self.choose("Load a palette")
        self.assertEqual(self.s.mode, "panel")
        self.assertIn("No saved palettes", self.s.message)

    def test_loading_shows_each_palette_on_the_buttons_as_you_move(self):
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00", "P2_BUTTON1": "#00FF00"})
        self.s.editor.save_favorite("Blues", {"P1_BUTTON1": "#0000FF"})
        self.choose("Load a palette")
        self.assertEqual((self.s.mode, self.s.options), ("palettes", ["Blues", "Greens"]))
        self.assertEqual(self.s.draft["P1_BUTTON1"], "#0000FF")
        self.assertEqual(self.fakes[0].colors[0], (0, 0, 255))
        self.press("down")
        self.assertEqual(self.s.draft["P1_BUTTON1"], "#00FF00")
        self.assertEqual(self.fakes[1].colors[0], (0, 255, 0))

    def test_select_keeps_the_palette_as_an_unsaved_change(self):
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.choose("Load a palette")
        self.press("select")
        self.assertEqual(self.s.mode, "panel")
        self.assertTrue(self.s.dirty)
        self.assertEqual(self.s.draft["P1_BUTTON1"], "#00FF00")
        self.assertEqual(self.s.draft["P1_BUTTON2"], "#0000FF")      # not in the palette: left alone

    def test_back_puts_the_colors_back(self):
        before = dict(self.s.draft)
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.choose("Load a palette")
        self.press("back")
        self.assertEqual((self.s.mode, self.s.draft, self.s.dirty), ("panel", before, False))

    def test_more_on_a_palette_asks_before_deleting_it(self):
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.s.editor.save_favorite("Blues", {"P1_BUTTON1": "#0000FF"})
        self.choose("Load a palette")
        self.press("menu")
        self.assertEqual((self.s.mode, self.s.options), ("delete", ["Keep it", "Delete it"]))
        self.press("select")
        self.assertEqual(len(self.s.editor.favorites()), 2)
        self.assertEqual(self.s.mode, "palettes")
        self.press("menu", "down", "select")
        self.assertEqual([f["name"] for f in self.s.editor.favorites()], ["Greens"])
        self.assertEqual((self.s.mode, self.s.options), ("palettes", ["Greens"]))

    def test_delete_a_palette_in_more_lists_them_and_asks_first(self):
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.s.editor.save_favorite("Blues", {"P1_BUTTON1": "#0000FF"})
        self.choose("Delete a palette")
        self.assertEqual((self.s.mode, self.s.deleting, self.s.options), ("palettes", True, ["Blues", "Greens"]))
        self.press("select")
        self.assertEqual((self.s.mode, self.s.options), ("delete", ["Keep it", "Delete it"]))
        self.press("down", "select")
        self.assertEqual([f["name"] for f in self.s.editor.favorites()], ["Greens"])
        self.assertEqual((self.s.mode, self.s.options), ("palettes", ["Greens"]))

    def test_deleting_the_last_palette_says_it_was_deleted(self):
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.choose("Delete a palette")
        self.press("select", "down", "select")
        self.assertEqual((self.s.mode, self.s.message), ("panel", "Deleted the palette Greens."))

    def test_leaving_delete_a_palette_changes_no_colors(self):
        before = dict(self.s.draft)
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.choose("Delete a palette")
        self.press("back")
        self.assertEqual((self.s.mode, self.s.draft, self.s.dirty), ("panel", before, False))

    def test_delete_a_palette_with_none_saved_says_so(self):
        self.choose("Delete a palette")
        self.assertEqual(self.s.mode, "panel")
        self.assertIn("No saved palettes", self.s.message)

    def test_load_a_palette_after_deleting_loads_again(self):
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.choose("Delete a palette")
        self.press("back")
        self.choose("Load a palette")
        self.press("select")
        self.assertEqual((self.s.mode, self.s.draft["P1_BUTTON1"]), ("panel", "#00FF00"))

    def test_deleting_the_last_palette_returns_to_the_panel_unchanged(self):
        before = dict(self.s.draft)
        self.s.editor.save_favorite("Greens", {"P1_BUTTON1": "#00FF00"})
        self.choose("Load a palette")
        self.press("menu", "down", "select")
        self.assertEqual((self.s.mode, self.s.draft), ("panel", before))


class Saving(ScreenCase):
    def edit_first_button(self):
        self.game("Street Fighter II")
        self.press("select", "select", "right", "select")
        return self.s.draft["P1_BUTTON1"]

    def test_save_writes_the_game_palette_and_says_so(self):
        color = self.edit_first_button()
        self.press("save")
        self.assertEqual(self.sections()["mame:sf2"]["P1_BUTTON1"], color)
        self.assertFalse(self.s.dirty)
        self.assertIn("Saved", self.s.message)

    def test_back_with_unsaved_changes_asks_first(self):
        self.edit_first_button()
        self.press("back")
        self.assertEqual(self.s.mode, "confirm")
        self.assertEqual(self.s.options, ["Save", "Discard", "Keep editing"])

    def test_discard_leaves_the_file_alone_and_returns_to_the_list(self):
        self.edit_first_button()
        self.press("back", "down", "select")
        self.assertEqual(self.s.mode, "list")
        self.assertNotIn("mame:sf2", self.sections())

    def test_save_from_the_question_saves_and_returns_to_the_list(self):
        color = self.edit_first_button()
        self.press("back", "select")
        self.assertEqual(self.s.mode, "list")
        self.assertEqual(self.sections()["mame:sf2"]["P1_BUTTON1"], color)

    def test_leaving_the_panel_returns_the_cabinet_to_what_the_menu_was_showing(self):
        self.game("Street Fighter II")
        self.press("select", "back")
        self.assertEqual(self.fakes[0].colors[0], (128, 0, 255))      # the CastleCade default

    def test_the_list_row_shows_the_new_colors_after_saving(self):
        color = self.edit_first_button()
        self.press("save", "back")
        self.assertIn(color, self.s.rows[self.s.row]["colors"])

    def test_restore_default_removes_the_games_own_palette(self):
        self.edit_first_button()
        self.press("save", "menu")
        self.assertEqual(self.s.options[0], "Restore default")
        self.press("select")
        self.assertNotIn("mame:sf2", self.sections())
        self.assertEqual(self.s.draft["P1_BUTTON1"], "#FF0000")

    def test_copy_player_one_to_player_two(self):
        self.game("Street Fighter II")
        self.press("select", "menu", "down", "select")
        self.assertEqual((self.s.draft["P2_BUTTON1"], self.s.draft["P2_BUTTON2"]), ("#FF0000", "#0000FF"))
        self.assertTrue(self.s.dirty)

    def test_platform_default_is_saved_as_the_systems_fallback(self):
        self.goto("snes")
        self.press("select", "select", "right", "select", "save")
        self.assertIn("fallback:super nintendo entertainment system", self.sections())

    def test_menu_colors_are_saved_and_switched_on(self):
        self.goto("Menu and default colors")
        self.press("select", "select", "right", "select", "save")
        ed = editor.Editor(self.home, self.roms, lambda: [])
        self.assertTrue(ed.menu()["enabled"])
        self.assertEqual(ed.menu()["colors"]["P1_BUTTON1"], self.s.draft["P1_BUTTON1"])

    def test_closing_the_editor_hands_the_lights_back(self):
        self.game("Street Fighter II")
        self.press("select")
        self.s.close()
        self.assertEqual(self.fakes[0].colors[0], (128, 0, 255))      # the CastleCade default


class PaletteBrightness(ScreenCase):
    def enter(self, name="Street Fighter II"):
        self.game(name)
        self.press("select")

    def test_a_palette_opens_at_full_brightness(self):
        self.enter()
        self.assertEqual((self.s.level, self.s.levels), (100, {}))

    def test_r1_dims_the_whole_palette_and_the_real_buttons(self):
        self.enter()
        self.press("letter_next", "letter_next")
        self.assertEqual(self.s.level, 50)
        self.assertEqual(self.fakes[0].colors[0], (128, 0, 0))
        self.assertTrue(self.s.dirty)

    def test_l1_brightens_it_again_and_stops_at_full(self):
        self.enter()
        self.press("letter_next", "letter_prev", "letter_prev")
        self.assertEqual(self.s.level, 100)
        self.assertEqual(self.fakes[0].colors[0], RED)

    def test_it_stops_at_the_lowest_step(self):
        self.enter()
        self.press(*["letter_next"] * 9)
        self.assertEqual(self.s.level, 10)

    def test_the_colors_in_the_draft_are_not_changed_by_it(self):
        self.enter()
        self.press("letter_next")
        self.assertEqual(self.s.draft["P1_BUTTON1"], "#FF0000")

    def test_down_in_the_color_strip_dims_just_that_button(self):
        self.enter()
        self.press("select", "down", "down")
        self.assertEqual(self.s.levels, {"P1_BUTTON1": 50})
        self.assertEqual((self.fakes[0].colors[0], self.fakes[0].colors[1]), ((128, 0, 0), (0, 0, 255)))

    def test_up_brightens_that_button_again(self):
        self.enter()
        self.press("select", "down", "down", "up")
        self.assertEqual(self.s.levels, {"P1_BUTTON1": 75})

    def test_keeping_a_changed_brightness_counts_as_a_change(self):
        self.enter()
        self.press("select", "down", "select")
        self.assertEqual((self.s.mode, self.s.levels), ("panel", {"P1_BUTTON1": 75}))
        self.assertTrue(self.s.dirty)

    def test_back_puts_the_old_brightness_back_too(self):
        self.enter()
        self.press("select", "down", "select", "select", "down", "right", "back")
        self.assertEqual((self.s.levels, self.s.draft["P1_BUTTON1"]), ({"P1_BUTTON1": 75}, "#FF0000"))
        self.assertEqual(self.fakes[0].colors[0], (191, 0, 0))

    def test_palette_and_button_brightness_multiply_on_the_buttons(self):
        self.enter()
        self.press("letter_next", "letter_next", "select", "down", "down")
        self.assertEqual(self.fakes[0].colors[0], (64, 0, 0))

    def test_saving_writes_both_into_the_games_palette(self):
        self.enter()
        self.press("letter_next", "select", "down", "down", "down", "select", "save")
        saved = self.sections()["mame:sf2"]
        self.assertEqual((saved["BRIGHTNESS"], saved["P1_BUTTON1_BRIGHTNESS"]), ("75", "25"))
        self.assertNotIn("P1_BUTTON2_BRIGHTNESS", saved)

    def test_a_saved_brightness_comes_back_when_the_game_is_opened_again(self):
        self.enter()
        self.press("letter_next", "select", "down", "select", "save")
        self.s = self.make()
        self.enter()
        self.assertEqual((self.s.level, self.s.levels), (75, {"P1_BUTTON1": 75}))

    def test_the_picture_on_screen_dims_with_the_buttons(self):
        self.enter()
        full = self.s.shown_colors()["P1_BUTTON1"]
        self.press("letter_next", "letter_next", "letter_next")
        dim = self.s.shown_colors()
        self.assertEqual(full, "#FF0000")
        self.assertLess(int(dim["P1_BUTTON1"][1:3], 16), 255)
        self.assertGreater(int(dim["P1_BUTTON1"][1:3], 16), 100)       # still easy to tell which color it is
        self.assertEqual(dim["P1_BUTTON3"], "#000000")

    def test_a_saved_palette_carries_its_brightness_to_another_game(self):
        self.enter()
        self.press("letter_next", "letter_next", "select", "down", "select")
        self.press("menu")
        self.s.option = self.s.options.index("Save as a palette")
        self.press("select")
        for r, row in enumerate(screen.KEYS):
            if "A" in row:
                self.s.key = [r, row.index("A")]
        self.press("select", "save")
        saved = self.s.editor.favorites()[0]
        self.assertEqual((saved["level"], saved["levels"]), (50, {"P1_BUTTON1": 75}))

    def test_every_button_the_same_color_keeps_the_brightness(self):
        self.enter()
        self.press("letter_next")
        self.press("menu")
        self.s.option = self.s.options.index(screen.FILL_ALL)
        self.press("select", "right", "select")
        self.assertEqual(self.s.level, 75)

    def test_copying_player_one_copies_each_buttons_brightness(self):
        self.enter()
        self.press("select", "down", "select", "menu")
        self.s.option = self.s.options.index("Copy player 1 to player 2")
        self.press("select")
        self.assertEqual(self.s.levels, {"P1_BUTTON1": 75, "P2_BUTTON1": 75})


class WhenPressed(ScreenCase):
    def setUp(self):
        super().setUp()
        for fake in self.fakes:
            fake.display_mode = 2
        self.goto("When pressed")

    def test_the_home_row_says_always_on_to_begin_with(self):
        self.assertEqual(self.s.rows[self.s.row]["note"], "Always on")

    def test_select_steps_to_the_next_choice_and_saves_it(self):
        self.press("select")
        self.assertEqual(self.s.rows[self.s.row]["note"], "Lights when pressed")
        self.assertEqual(press.load(self.home), "Lights when pressed")
        self.assertEqual(self.s.message, "When pressed: Lights when pressed.")

    def test_the_board_is_told_straight_away(self):
        self.press("select")
        self.assertEqual([f.display_mode for f in self.fakes], [3, 3])
        self.press("select")
        self.assertEqual([f.display_mode for f in self.fakes], [8, 8])

    def test_the_third_press_is_back_to_always_on(self):
        self.press("select", "select", "select")
        self.assertEqual(self.s.rows[self.s.row]["note"], "Always on")
        self.assertEqual([f.display_mode for f in self.fakes], [2, 2])

    def test_a_board_that_refuses_is_reported(self):
        self.fakes[0].ignore_settings_writes = True
        self.press("select")
        self.assertIn("could not be changed", self.s.message)

    def test_it_has_no_panel_preview(self):
        self.assertIsNone(self.s.preview())


if __name__ == "__main__":
    unittest.main()
