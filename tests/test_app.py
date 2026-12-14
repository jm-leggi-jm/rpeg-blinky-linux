import os
import unittest

from rpegblinky import app


class Display(unittest.TestCase):
    """With a marquee attached, full screen must cover one screen, not the whole desktop."""

    def test_full_screen_uses_the_largest_screen(self):
        self.assertEqual(app.pick_display([(1920, 1080), (1280, 390)], None), (0, (1920, 1080)))

    def test_the_marquee_listed_first_is_not_used(self):
        # CastleCade: SDL lists the 1920x360 marquee (DP-1) before the main screen (HDMI-A-1)
        self.assertEqual(app.pick_display([(1920, 360), (1920, 1080)], None), (1, (1920, 1080)))

    def test_another_screen_can_be_chosen(self):
        self.assertEqual(app.pick_display([(1920, 1080), (1280, 390)], "2"), (1, (1280, 390)))

    def test_a_screen_that_does_not_exist_falls_back_to_the_largest(self):
        self.assertEqual(app.pick_display([(1920, 1080)], "3"), (0, (1920, 1080)))
        self.assertEqual(app.pick_display([(1920, 360), (1920, 1080)], "7"), (1, (1920, 1080)))
        self.assertEqual(app.pick_display([(1920, 1080)], "x"), (0, (1920, 1080)))

    def test_without_screen_sizes_the_desktop_size_is_used(self):
        self.assertEqual(app.pick_display([], None), (0, (0, 0)))


class Buttons(unittest.TestCase):
    def test_a_button_sends_both_its_batocera_and_its_editor_action(self):
        # page-down and Save share a button on CastleCade's encoder; each screen uses its own
        self.assertEqual(app.button_actions("letter_next", "save"), ["letter_next", "save"])

    def test_the_same_action_is_sent_once(self):
        self.assertEqual(app.button_actions("letter_next", "letter_next"), ["letter_next"])

    def test_no_action_sends_nothing(self):
        self.assertEqual(app.button_actions(None, None), [])


class FakePad:
    def button(self, n):
        return {5: "letter_next"}.get(n)

    def face(self, n):
        return {0: "select", 1: "back", 7: "save"}.get(n)


class FakeMapping:
    def button(self, n):
        return {0: "select", 1: "back", 5: "save", 6: "menu"}.get(n)


PANEL, OTHER = "03000000120c0000f301000000010000", "050000005e040000fd02000030110000"


class OtherControllers(unittest.TestCase):
    """A Bluetooth pad uses Batocera's button names; the cabinet's panel keeps its own numbers."""

    def test_the_panel_keeps_its_button_numbers(self):
        self.assertEqual(app.pad_actions(FakePad(), PANEL, 6, FakeMapping()), ["menu"])
        self.assertEqual(app.pad_actions(FakePad(), PANEL, 5, FakeMapping()), ["letter_next", "save"])

    def test_another_pad_uses_batoceras_names(self):
        self.assertEqual(app.pad_actions(FakePad(), OTHER, 7, FakeMapping()), ["save"])
        self.assertEqual(app.pad_actions(FakePad(), OTHER, 0, FakeMapping()), ["select"])

    def test_another_pads_numbers_are_not_also_used(self):
        # button 6 is Select (Batocera's hotkey) on most pads: it must not open the menu
        self.assertEqual(app.pad_actions(FakePad(), OTHER, 6, FakeMapping()), [])
        self.assertEqual(app.pad_actions(FakePad(), OTHER, 5, FakeMapping()), ["letter_next"])

    def test_a_pad_batocera_does_not_know_falls_back_to_numbers(self):
        self.assertEqual(app.pad_actions(None, OTHER, 6, FakeMapping()), ["menu"])


class FakeJoystick:
    def __init__(self, instance, name="Pad", guid=OTHER):
        self.instance, self.name, self.guid, self.started = instance, name, guid, False

    def init(self):
        self.started = True

    def get_instance_id(self):
        return self.instance

    def get_name(self):
        return self.name

    def get_guid(self):
        return self.guid


class HotPlug(unittest.TestCase):
    """A controller switched on while the editor is open works without restarting it."""

    def setUp(self):
        self.batocera = {("guid", OTHER): "the pad"}
        self.c = app.Controllers(self.batocera)

    def test_a_controller_that_connects_is_used(self):
        stick = FakeJoystick(4)
        self.c.add(stick)
        self.assertTrue(stick.started)
        self.assertEqual(self.c.find(4), (stick, "the pad"))
        self.assertEqual(self.c.all(), [(stick, "the pad")])

    def test_a_controller_added_twice_is_listed_once(self):
        self.c.add(FakeJoystick(4))
        self.c.add(FakeJoystick(4))
        self.assertEqual(len(self.c.all()), 1)

    def test_a_controller_that_disconnects_is_dropped(self):
        self.c.add(FakeJoystick(4))
        self.c.add(FakeJoystick(5, guid="other"))
        self.c.remove(4)
        self.assertEqual([stick.instance for stick, _ in self.c.all()], [5])
        self.assertEqual(self.c.find(4), (None, None))

    def test_removing_an_unknown_controller_is_harmless(self):
        self.c.remove(9)
        self.assertEqual(self.c.all(), [])

    def test_a_controller_batocera_does_not_know_has_no_pad(self):
        stick = FakeJoystick(6, guid="nobody")
        self.c.add(stick)
        self.assertEqual(self.c.find(6), (stick, None))


class NamingKeys(unittest.TestCase):
    """A real keyboard types a palette's name; its letters must not save or open menus."""

    def test_letters_are_typed(self):
        self.assertEqual(app.name_key("", "s"), ("typed", "s"))
        self.assertEqual(app.name_key("", "M"), ("typed", "M"))
        self.assertEqual(app.name_key("", " "), ("typed", " "))

    def test_enter_keeps_the_name(self):
        self.assertEqual(app.name_key("return", "\r"), ("action", "save"))

    def test_backspace_rubs_out(self):
        self.assertEqual(app.name_key("backspace", "\x08"), ("action", "rub_out"))

    def test_escape_gives_up(self):
        self.assertEqual(app.name_key("escape", "\x1b"), ("action", "cancel"))

    def test_other_keys_do_nothing(self):
        self.assertIsNone(app.name_key("tab", "\t"))
        self.assertIsNone(app.name_key("", ""))


class ListLettering(unittest.TestCase):
    """Rows read like Batocera's own lists: capitals, with the system in brackets."""

    def game(self, system, name="Super Metroid"):
        return {"label": name, "open": ("game", system, "/roms/x"), "kind": "game", "note": "", "colors": []}

    def test_labels_are_capitals(self):
        self.assertEqual(app.row_text(self.game("snes"), True), ("SUPER METROID", "[SNES]"))

    def test_a_list_from_one_system_has_no_tags(self):
        self.assertEqual(app.row_text(self.game("snes"), False), ("SUPER METROID", ""))

    def test_systems_and_folders_have_no_tag(self):
        row = {"label": "Dreamcast", "open": ("system", "dreamcast"), "kind": "system", "note": "", "colors": []}
        self.assertEqual(app.row_text(row, True), ("DREAMCAST", ""))

    def test_tags_show_only_when_games_come_from_several_systems(self):
        self.assertTrue(app.mixed([self.game("snes"), self.game("nes")]))
        self.assertFalse(app.mixed([self.game("snes"), self.game("snes")]))
        self.assertFalse(app.mixed([]))


class FakeScreen:
    def __init__(self, mode, color_index=0):
        self.mode, self.color_index, self.current = mode, color_index, "P1_BUTTON1"
        self.draft = {"P1_BUTTON1": "#00ffff", "P1_BUTTON2": "#123456"}


class ColorNames(unittest.TestCase):
    def test_on_the_panel_it_names_the_buttons_color(self):
        self.assertEqual(app.shown_color(FakeScreen("panel")), "Cyan")

    def test_a_color_off_the_strip_shows_its_code(self):
        s = FakeScreen("panel")
        s.current = "P1_BUTTON2"
        self.assertEqual(app.shown_color(s), "#123456")

    def test_while_picking_it_names_the_highlighted_color(self):
        self.assertEqual(app.shown_color(FakeScreen("colors", 0)), "Red")
        self.assertEqual(app.shown_color(FakeScreen("fill", 13)), "White")


class Logo(unittest.TestCase):
    def test_the_marquee_picture_ships_with_the_editor(self):
        self.assertTrue(os.path.isfile(app.asset("marquee.png")))


class PressLog(unittest.TestCase):
    def test_a_press_says_controller_button_and_what_it_did(self):
        self.assertEqual(app.press_line(1, "Brook P4 Wired Gamepad V1.6", 5, ["letter_next"], True),
                         "editor: button 5 on 1 Brook P4 Wired Gamepad V1.6 (Batocera setup) -> letter_next")

    def test_a_press_that_does_nothing_says_so(self):
        self.assertEqual(app.press_line(0, "Pad", 9, [], False),
                         "editor: button 9 on 0 Pad (editor-input.json) -> nothing")


if __name__ == "__main__":
    unittest.main()


class PanelNames(unittest.TestCase):
    """The panel's buttons go by Batocera's names: 1-3 West, North, L1 and 4-6 South, East, R1."""

    def test_the_six_buttons(self):
        self.assertEqual([app.control_label("P1_BUTTON%d" % n) for n in range(1, 7)],
                         ["West", "North", "L1", "South", "East", "R1"])

    def test_start_and_coin_keep_their_names(self):
        self.assertEqual((app.control_label("P2_START"), app.control_label("P2_COIN")), ("Start", "Coin"))

    def test_buttons_the_panel_does_not_have_keep_a_number(self):
        self.assertEqual(app.control_label("P1_BUTTON7"), "Button 7")

    def test_a_highlighted_button_is_named_with_its_player(self):
        self.assertEqual(app.spoken("P1_BUTTON4"), "Player 1 South")
        self.assertEqual(app.spoken("P2_BUTTON3"), "Player 2 L1")
        self.assertEqual(app.spoken("P2_COIN"), "Player 2 Coin")

    def test_player_one_start_and_coin_carry_their_own_names(self):
        # The crossed light plugs on player 1 were put right on 2026-12-13.
        self.assertEqual((app.control_label("P1_COIN"), app.control_label("P1_START")), ("Coin", "Start"))
        self.assertEqual(app.spoken("P1_COIN"), "Player 1 Coin")
        self.assertEqual(app.spoken("P1_JOYSTICK"), "Player 1 Stick")
