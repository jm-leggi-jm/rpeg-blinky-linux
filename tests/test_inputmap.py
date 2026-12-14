import json
import os
import tempfile
import unittest

from rpegblinky import inputmap


class Mapping(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name

    def test_first_run_writes_the_default_mapping_so_it_can_be_edited(self):
        m = inputmap.load(self.home)
        with open(os.path.join(self.home, "editor-input.json")) as f:
            self.assertEqual(json.load(f)["buttons"], m.buttons)

    def test_default_buttons(self):
        m = inputmap.load(self.home)
        self.assertEqual((m.button(0), m.button(1), m.button(99)), ("select", "back", None))

    def test_an_edited_mapping_is_used(self):
        with open(os.path.join(self.home, "editor-input.json"), "w") as f:
            json.dump({"buttons": {"4": "select"}}, f)
        m = inputmap.load(self.home)
        self.assertEqual((m.button(4), m.button(0)), ("select", None))

    def test_a_broken_mapping_file_falls_back_to_the_defaults(self):
        with open(os.path.join(self.home, "editor-input.json"), "w") as f:
            f.write("{nope")
        self.assertEqual(inputmap.load(self.home).button(0), "select")

    def test_unknown_actions_in_the_file_are_ignored(self):
        with open(os.path.join(self.home, "editor-input.json"), "w") as f:
            json.dump({"buttons": {"0": "explode", "1": "back"}}, f)
        m = inputmap.load(self.home)
        self.assertEqual((m.button(0), m.button(1)), (None, "back"))

    def test_stick_axes_become_directions_past_the_dead_zone(self):
        m = inputmap.load(self.home)
        self.assertEqual(m.axis(0, -1.0), "left")
        self.assertEqual(m.axis(1, 0.9), "down")
        self.assertIsNone(m.axis(0, 0.2))
        self.assertIsNone(m.axis(5, 1.0))

    def test_hat_becomes_a_direction(self):
        m = inputmap.load(self.home)
        self.assertEqual((m.hat((0, 1)), m.hat((1, 0)), m.hat((0, 0))), ("up", "right", None))


ES_INPUT = """<?xml version="1.0"?>
<inputList>
  <inputConfig type="keyboard" deviceName="Keyboard" deviceGUID="-1">
    <input name="up" type="key" id="1073741906" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="RPEG Brook Stick" deviceGUID="0300aaaa">
    <input name="up" type="axis" id="1" value="1" />
    <input name="down" type="axis" id="1" value="-1" />
    <input name="left" type="axis" id="0" value="1" />
    <input name="right" type="axis" id="0" value="-1" />
    <input name="a" type="button" id="1" value="1" />
    <input name="pageup" type="button" id="4" value="1" />
    <input name="pagedown" type="button" id="5" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Brook P4 Wired Gamepad V1.6" deviceGUID="03000000120c0000300c000011010000">
    <input name="up" type="hat" id="0" value="1" />
    <input name="pageup" type="button" id="4" value="1" />
    <input name="r2" type="button" id="5" value="1" />
    <input name="l2" type="button" id="6" value="1" />
    <input name="pagedown" type="button" id="7" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Generic X-Box pad" deviceGUID="03000000120c0000f301000000010000">
    <input name="joystick1left" type="axis" id="0" value="-1" />
    <input name="joystick1up" type="axis" id="1" value="-1" />
    <input name="pagedown" type="axis" id="5" value="1" />
    <input name="pageup" type="button" id="5" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Bluetooth Pad" deviceGUID="050000005e040000fd02000030110000">
    <input name="up" type="hat" id="0" value="1" />
    <input name="a" type="button" id="1" value="1" />
    <input name="b" type="button" id="0" value="1" />
    <input name="x" type="button" id="3" value="1" />
    <input name="y" type="button" id="2" value="1" />
    <input name="start" type="button" id="7" value="1" />
    <input name="select" type="button" id="6" value="1" />
    <input name="hotkey" type="button" id="8" value="1" />
    <input name="pageup" type="button" id="4" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Shared Hotkey Pad" deviceGUID="0500eeee">
    <input name="up" type="hat" id="0" value="1" />
    <input name="b" type="button" id="2" value="1" />
    <input name="a" type="button" id="3" value="1" />
    <input name="start" type="button" id="0" value="1" />
    <input name="hotkey" type="button" id="0" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Hat Pad" deviceGUID="0300bbbb">
    <input name="up" type="hat" id="0" value="1" />
    <input name="right" type="hat" id="0" value="2" />
    <input name="down" type="hat" id="0" value="4" />
    <input name="left" type="hat" id="0" value="8" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Button Pad" deviceGUID="0300cccc">
    <input name="up" type="button" id="11" value="1" />
    <input name="down" type="button" id="12" value="1" />
  </inputConfig>
  <inputConfig type="joystick" deviceName="Analog Only" deviceGUID="0300dddd">
    <input name="joystick1up" type="axis" id="3" value="-1" />
    <input name="joystick1left" type="axis" id="2" value="-1" />
  </inputConfig>
</inputList>
"""


class FakeStick:
    def __init__(self, axes=(), hat=(0, 0), buttons=()):
        self.axes, self.hat_value, self.buttons = dict(axes), hat, set(buttons)

    def axis(self, n):
        return self.axes.get(n, 0.0)

    def hat(self, n):
        return self.hat_value

    def button(self, n):
        return n in self.buttons


class FaceButtons(unittest.TestCase):
    """Another controller works the editor with the buttons Batocera's own menus use."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = os.path.join(d.name, "es_input.cfg")
        with open(path, "w") as f:
            f.write(ES_INPUT)
        config = inputmap.load_batocera(path)
        self.pad = inputmap.batocera_pad(config, "050000005e040000fd02000030110000", "x")
        self.shared = inputmap.batocera_pad(config, "0500eeee", "x")

    def test_batoceras_ok_and_back_buttons_choose_and_go_back(self):
        self.assertEqual((self.pad.face(0), self.pad.face(1)), ("select", "back"))

    def test_the_other_two_face_buttons_jump_and_open_more(self):
        self.assertEqual((self.pad.face(2), self.pad.face(3)), ("jump", "menu"))

    def test_start_saves(self):
        self.assertEqual(self.pad.face(7), "save")

    def test_select_and_the_hotkey_do_nothing(self):
        self.assertEqual((self.pad.face(6), self.pad.face(8)), (None, None))

    def test_a_button_that_is_also_the_hotkey_does_nothing(self):
        self.assertIsNone(self.shared.face(0))
        self.assertEqual(self.shared.face(2), "select")

    def test_a_shoulder_button_is_not_a_face_button(self):
        self.assertIsNone(self.pad.face(4))
        self.assertEqual(self.pad.button(4), "letter_prev")

    def test_the_cabinets_own_encoder_is_told_apart_by_its_maker(self):
        self.assertTrue(inputmap.is_panel("03000000120c0000f301000000010000"))
        self.assertTrue(inputmap.is_panel("03000000120C0000300C000011010000"))
        self.assertFalse(inputmap.is_panel("050000005e040000fd02000030110000"))
        self.assertFalse(inputmap.is_panel(""))


class BatoceraDirections(unittest.TestCase):
    """The editor follows the directions set up in Batocera's controller settings."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "es_input.cfg")
        with open(self.path, "w") as f:
            f.write(ES_INPUT)
        self.config = inputmap.load_batocera(self.path)

    def read(self, guid, name, stick):
        pad = inputmap.batocera_pad(self.config, guid, name)
        return pad.read(stick.axis, stick.hat, stick.button, 0.5)

    def test_a_stick_wired_upside_down_follows_batocera(self):
        self.assertEqual(self.read("0300aaaa", "x", FakeStick({1: 1.0})), "up")
        self.assertEqual(self.read("0300aaaa", "x", FakeStick({1: -1.0})), "down")
        self.assertEqual(self.read("0300aaaa", "x", FakeStick({0: 1.0})), "left")
        self.assertEqual(self.read("0300aaaa", "x", FakeStick({0: -1.0})), "right")

    def test_a_centred_stick_is_no_direction(self):
        self.assertIsNone(self.read("0300aaaa", "x", FakeStick({0: 0.2, 1: -0.3})))

    def test_a_controller_is_found_by_name_when_the_id_differs(self):
        self.assertEqual(self.read("ffff", "RPEG Brook Stick", FakeStick({1: 1.0})), "up")

    def test_hat_directions(self):
        self.assertEqual(self.read("0300bbbb", "x", FakeStick(hat=(0, 1))), "up")
        self.assertEqual(self.read("0300bbbb", "x", FakeStick(hat=(-1, 0))), "left")
        self.assertEqual(self.read("0300bbbb", "x", FakeStick(hat=(0, -1))), "down")

    def test_directions_on_buttons(self):
        self.assertEqual(self.read("0300cccc", "x", FakeStick(buttons=[12])), "down")

    def test_an_analog_stick_gives_all_four_directions(self):
        self.assertEqual(self.read("0300dddd", "x", FakeStick({3: -0.9})), "up")
        self.assertEqual(self.read("0300dddd", "x", FakeStick({3: 0.9})), "down")
        self.assertEqual(self.read("0300dddd", "x", FakeStick({2: 0.9})), "right")

    def test_l1_and_r1_jump_letters(self):
        pad = inputmap.batocera_pad(self.config, "0300aaaa", "x")
        self.assertEqual((pad.button(4), pad.button(5), pad.button(1)), ("letter_prev", "letter_next", None))

    def test_r1_saved_as_r2_still_jumps_letters(self):
        # CastleCade's encoder: L1 is page-up, but R1 was saved as "r2" and page-down sits on R2
        pad = inputmap.batocera_pad(self.config, "03000000120c0000300c000011010000", "x")
        self.assertEqual([pad.button(n) for n in (4, 5, 6, 7)],
                         ["letter_prev", "letter_next", "letter_prev", "letter_next"])

    def test_r1_on_a_trigger_jumps_to_the_next_letter_once_per_pull(self):
        # CastleCade's encoder in X-Box mode: panel button 3 sends RB (saved as page up),
        # panel button 6 sends the right trigger, axis 5 (saved as page down)
        pad = inputmap.batocera_pad(self.config, "03000000120c0000f301000000010000", "x")
        self.assertEqual(pad.button(5), "letter_prev")
        state = {}
        pulls = [-1.0, 1.0, 1.0, 0.8, -1.0, 1.0]
        got = [pad.pulled(lambda n, v=v: v if n == 5 else 0.0, 0.5, state) for v in pulls]
        self.assertEqual(got, [[], ["letter_next"], [], [], [], ["letter_next"]])

    def test_a_trigger_held_when_the_editor_opens_does_nothing_until_released(self):
        pad = inputmap.batocera_pad(self.config, "03000000120c0000f301000000010000", "x")
        state = {}
        got = [pad.pulled(lambda n, v=v: v if n == 5 else 0.0, 0.5, state) for v in (1.0, 1.0, -1.0, 1.0)]
        self.assertEqual(got, [[], [], [], ["letter_next"]])

    def test_an_unknown_controller_has_no_batocera_setup(self):
        self.assertIsNone(inputmap.batocera_pad(self.config, "9999", "Mystery"))

    def test_a_missing_or_broken_file_means_no_setups(self):
        self.assertEqual(inputmap.load_batocera(self.path + ".missing"), {})
        with open(self.path, "w") as f:
            f.write("<inputList><inputConfig")
        self.assertEqual(inputmap.load_batocera(self.path), {})


class Settle(unittest.TestCase):
    """An axis already pushed when the editor opens (a pedal, a trigger) is ignored until it centres."""

    def setUp(self):
        self.gate = inputmap.Settle()

    def test_a_centred_stick_works_straight_away(self):
        self.assertTrue(self.gate.live("stick", False))
        self.assertTrue(self.gate.live("stick", True))

    def test_an_axis_pushed_from_the_start_is_ignored(self):
        for _ in range(100):
            self.assertFalse(self.gate.live("pedal", True))

    def test_it_counts_once_it_has_centred(self):
        self.gate.live("pedal", True)
        self.gate.live("pedal", False)
        self.assertTrue(self.gate.live("pedal", True))

    def test_each_axis_is_judged_on_its_own(self):
        self.gate.live("pedal", True)
        self.assertTrue(self.gate.live("stick", False))
        self.assertTrue(self.gate.live("stick", True))
        self.assertFalse(self.gate.live("pedal", True))

    def test_it_lists_what_it_is_ignoring(self):
        self.gate.live(("Wheel", "axis 1"), True)
        self.gate.live(("Stick", "axis 0"), False)
        self.assertEqual(self.gate.ignored(), [("Wheel", "axis 1")])


class Repeat(unittest.TestCase):
    def test_a_held_direction_fires_at_once_then_repeats_after_a_pause(self):
        r = inputmap.Repeater(delay=0.4, interval=0.1)
        self.assertEqual(r.update("down", 0.0), ["down"])
        self.assertEqual(r.update("down", 0.3), [])
        self.assertEqual(r.update("down", 0.4), ["down"])
        self.assertEqual(r.update("down", 0.5), ["down"])

    def test_releasing_stops_the_repeat(self):
        r = inputmap.Repeater(delay=0.4, interval=0.1)
        r.update("down", 0.0)
        self.assertEqual(r.update(None, 0.5), [])
        self.assertEqual(r.update("down", 0.6), ["down"])

    def test_a_long_hold_pages_through_the_list(self):
        r = inputmap.Repeater(delay=0.4, interval=0.1, page_after=2.0)
        r.update("down", 0.0)
        self.assertEqual(r.update("down", 2.5), ["page_down"])

    def test_only_up_and_down_turn_into_pages(self):
        r = inputmap.Repeater(delay=0.4, interval=0.1, page_after=2.0)
        r.update("left", 0.0)
        self.assertEqual(r.update("left", 2.5), ["left"])


if __name__ == "__main__":
    unittest.main()


class BatoceraNames(unittest.TestCase):
    """The hints call the buttons what Batocera calls them, not by number."""

    def test_each_action_is_named_after_its_batocera_button(self):
        m = inputmap.Mapping(inputmap.DEFAULT)
        self.assertEqual([m.label(a) for a in ("select", "back", "jump", "menu", "save")],
                         ["South", "East", "West", "North", "Start"])

    def test_the_shoulder_buttons_are_l1_and_r1(self):
        m = inputmap.Mapping(inputmap.DEFAULT)
        self.assertEqual((m.label("letter_prev"), m.label("letter_next")), ("L1", "R1"))


class TypingGuardTest(unittest.TestCase):
    """On the cabinet a panel button also arrives as a keyboard letter (South types "b", West
    "y"). Keys that come with a controller press are dropped; a real keyboard still types."""

    def setUp(self):
        self.g = inputmap.TypingGuard()

    def test_a_key_on_its_own_is_typed_after_a_short_wait(self):
        self.g.key("n", 10.0)
        self.assertEqual(self.g.due(10.01), [])
        self.assertEqual(self.g.due(10.0 + self.g.HOLD), ["n"])
        self.assertEqual(self.g.due(11.0), [])

    def test_a_key_just_after_a_controller_press_is_dropped(self):
        self.g.pad(10.0)
        self.assertFalse(self.g.key("b", 10.05))
        self.assertEqual(self.g.due(11.0), [])

    def test_a_key_just_before_a_controller_press_is_dropped(self):
        self.g.key("b", 10.0)
        self.assertEqual(self.g.pad(10.02), ["b"])
        self.assertEqual(self.g.due(11.0), [])

    def test_typing_carries_on_once_the_controller_is_quiet(self):
        self.g.pad(10.0)
        self.assertTrue(self.g.key("n", 10.0 + self.g.AFTER + 0.01))
        self.assertEqual(self.g.due(12.0), ["n"])

    def test_keys_come_out_in_the_order_typed(self):
        self.g.key("n", 10.0)
        self.g.key("e", 10.01)
        self.assertEqual(self.g.due(11.0), ["n", "e"])
