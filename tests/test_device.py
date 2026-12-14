import json
import os
import socket
import tempfile
import unittest

from rpegblinky import device, protocol as p
from rpegblinky.fakeboard import FakeBoard

RED, BLUE, BLACK, WHITE = (255, 0, 0), (0, 0, 255), (0, 0, 0), (255, 255, 255)


def board(player=1, buttons=(5, 6, 18), color=WHITE, **kw):
    fake = FakeBoard(player=player, buttons=buttons, color=color, **kw)
    return fake, device.Board(fake, path="fake%d" % player)


class BoardBasics(unittest.TestCase):
    def test_identity_returns_player_number(self):
        _, b = board(player=3)
        self.assertEqual(b.identity(), 3)

    def test_settings_reports_led_count(self):
        _, b = board(buttons=(5, 6, 7, 9))
        self.assertEqual(b.settings().led_count, 4)

    def test_read_led_returns_button_and_color(self):
        _, b = board(buttons=(5, 16), color=BLUE)
        led = b.read_led(1)
        self.assertEqual((led.button, led.rgb), (16, BLUE))

    def test_unrelated_reports_are_skipped(self):
        noise = bytes([0, 0x7F]) + bytes(63)
        _, b = board(player=2, noise=[noise, noise])
        self.assertEqual(b.identity(), 2)

    def test_silent_board_raises_device_error(self):
        fake, b = board(silent=True)
        with self.assertRaises(device.DeviceError):
            b.identity()

    def test_set_led_changes_the_board_color(self):
        fake, b = board()
        b.set_led(0, RED)
        self.assertEqual(fake.colors[0], RED)

    def test_set_led_raises_when_board_does_not_keep_the_color(self):
        _, b = board(ignore_led_writes=True)
        with self.assertRaises(device.DeviceError):
            b.set_led(0, RED)


class Apply(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.state = os.path.join(self.dir.name, "active-colors.json")

    def test_palette_colors_reach_the_named_buttons(self):
        fake, b = board(buttons=(5, 6))
        device.apply([b], {"P1_BUTTON1": RED, "P1_BUTTON2": BLUE}, self.state)
        self.assertEqual(fake.colors, [RED, BLUE])

    def test_buttons_missing_from_palette_go_black(self):
        fake, b = board(buttons=(5, 6))
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(fake.colors[1], BLACK)

    def test_keep_others_leaves_unnamed_buttons_alone(self):
        fake, b = board(buttons=(5, 6))
        device.apply([b], {"P1_BUTTON1": RED}, self.state, others="keep")
        self.assertEqual(fake.colors, [RED, WHITE])

    def test_joystick_missing_from_palette_keeps_its_color(self):
        fake, b = board(buttons=(5, 18))
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(fake.colors[1], WHITE)

    def test_each_player_gets_its_own_colors(self):
        f1, b1 = board(player=1, buttons=(5,))
        f2, b2 = board(player=2, buttons=(5,))
        device.apply([b1, b2], {"P1_BUTTON1": RED, "P2_BUTTON1": BLUE}, self.state)
        self.assertEqual((f1.colors, f2.colors), ([RED], [BLUE]))

    def test_slots_already_the_right_color_are_not_written(self):
        fake, b = board(buttons=(5,), color=RED)
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(fake.led_writes, 0)

    def test_two_boards_claiming_the_same_player_is_an_error(self):
        _, b1 = board(player=1)
        _, b2 = board(player=1)
        with self.assertRaises(device.DeviceError):
            device.apply([b1, b2], {}, self.state)

    def test_apply_never_sends_the_save_to_memory_command(self):
        fake, b = board()
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        device.restore([b], self.state)
        self.assertFalse([w for w in fake.writes if w[1] == 0x80])

    def test_originals_are_backed_up_before_any_led_write(self):
        fake, b = board(buttons=(5,))
        seen = []
        fake.on_led_write = lambda: seen.append(os.path.exists(self.state))
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        self.assertEqual(seen, [True])

    def test_restore_puts_original_colors_back_and_removes_backup(self):
        fake, b = board(buttons=(5, 6), color=WHITE)
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        device.restore([b], self.state)
        self.assertEqual(fake.colors, [WHITE, WHITE])
        self.assertFalse(os.path.exists(self.state))

    def test_second_apply_still_restores_to_the_first_originals(self):
        fake, b = board(buttons=(5,), color=WHITE)
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        device.apply([b], {"P1_BUTTON1": BLUE}, self.state)
        device.restore([b], self.state)
        self.assertEqual(fake.colors, [WHITE])

    def test_restore_without_backup_does_nothing(self):
        fake, b = board()
        device.restore([b], self.state)
        self.assertEqual(fake.led_writes, 0)

    def test_restore_refuses_when_led_wiring_changed(self):
        fake, b = board(buttons=(5,))
        device.apply([b], {"P1_BUTTON1": RED}, self.state)
        fake.buttons[0] = 6
        with self.assertRaises(device.DeviceError):
            device.restore([b], self.state)

    def test_failed_write_rolls_back_and_raises(self):
        fake, b = board(buttons=(5, 6), color=WHITE, drop_led_write=2)
        with self.assertRaises(device.DeviceError):
            device.apply([b], {"P1_BUTTON1": RED, "P1_BUTTON2": BLUE}, self.state)
        self.assertEqual(fake.colors, [WHITE, WHITE])


def descriptor(report_id=False):
    d = bytes([0x06, 0x00, 0xFF, 0x09, 0x00, 0xA1, 0x01])
    if report_id:
        d += bytes([0x85, 0x01])
    d += bytes([0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x40,
                0x09, 0x00, 0x81, 0x02, 0x09, 0x00, 0x91, 0x02, 0xC0])
    return d


KEYBOARD = bytes([0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0x75, 0x01, 0x95, 0x08, 0x81, 0x02,
                  0x95, 0x05, 0x91, 0x02, 0xC0])


class Discovery(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.sys = os.path.join(self.dir.name, "sys")

    def add(self, name, hid_id, desc):
        d = os.path.join(self.sys, name, "device")
        os.makedirs(d)
        with open(os.path.join(d, "uevent"), "w") as f:
            f.write("DRIVER=hid-generic\nHID_ID=%s\nHID_NAME=x\n" % hid_id)
        with open(os.path.join(d, "report_descriptor"), "wb") as f:
            f.write(desc)

    def find(self):
        return device.find_hidraw(self.sys, "/dev")

    def test_finds_lighting_interface_of_pid_01f3(self):
        self.add("hidraw3", "0003:00000C12:000001F3", descriptor())
        self.assertEqual(self.find(), ["/dev/hidraw3"])

    def test_finds_pid_01f4(self):
        self.add("hidraw0", "0003:00000C12:000001F4", descriptor())
        self.assertEqual(self.find(), ["/dev/hidraw0"])

    def test_skips_the_boards_keyboard_interface(self):
        self.add("hidraw1", "0003:00000C12:000001F3", KEYBOARD)
        self.assertEqual(self.find(), [])

    def test_skips_other_vendors(self):
        self.add("hidraw2", "0003:0000046D:0000C52B", descriptor())
        self.assertEqual(self.find(), [])

    def test_never_returns_the_bootloader(self):
        self.add("hidraw4", "0003:00000416:0000A316", descriptor())
        self.assertEqual(self.find(), [])

    def test_skips_interfaces_that_use_report_ids(self):
        self.add("hidraw5", "0003:00000C12:000001F3", descriptor(report_id=True))
        self.assertEqual(self.find(), [])

    def test_missing_sysfs_means_no_boards(self):
        self.assertEqual(self.find(), [])


class Transport(unittest.TestCase):
    def setUp(self):
        self.ours, self.theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(self.theirs.close)
        self.t = device.FdTransport(self.ours.detach())
        self.addCleanup(self.t.close)

    def test_write_sends_all_65_bytes_with_leading_zero(self):
        self.t.write(p.led_read_request(1))
        self.assertEqual(self.theirs.recv(100), p.led_read_request(1))

    def test_read_prepends_the_report_id_to_a_64_byte_report(self):
        self.theirs.send(bytes([0x21]) + bytes(63))
        self.assertEqual(self.t.read(0.5), bytes([0, 0x21]) + bytes(63))

    def test_read_times_out(self):
        with self.assertRaises(TimeoutError):
            self.t.read(0.05)


if __name__ == "__main__":
    unittest.main()
