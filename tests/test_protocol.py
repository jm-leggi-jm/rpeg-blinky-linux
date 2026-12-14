"""Byte-level tests. Expected bytes come from docs/protocol.md (Windows offsets:
frame[0] is the HID report id, always 0)."""
import unittest

from rpegblinky import protocol as p


def frame(**at):
    f = bytearray(65)
    for k, v in at.items():
        f[int(k[1:])] = v
    return bytes(f)


class Requests(unittest.TestCase):
    def test_identity_request_is_all_zero(self):
        self.assertEqual(p.identity_request(), bytes(65))

    def test_settings_request_is_command_1_count_1(self):
        self.assertEqual(p.settings_request(), frame(b1=0x01, b4=1))

    def test_led_read_request_ors_slot_into_0x20(self):
        self.assertEqual(p.led_read_request(5), frame(b1=0x25, b4=1))

    def test_led_read_request_rejects_slot_32(self):
        with self.assertRaises(ValueError):
            p.led_read_request(32)


class Replies(unittest.TestCase):
    def test_parse_identity_returns_player(self):
        self.assertEqual(p.parse_identity(frame(b2=4, b5=3)), 3)

    def test_parse_identity_rejects_player_5(self):
        with self.assertRaises(p.ProtocolError):
            p.parse_identity(frame(b2=4, b5=5))

    def test_parse_settings_reads_led_count_and_input_mode(self):
        s = p.parse_settings(frame(b1=1, b2=4, b4=1, b5=2, b6=14, b8=0x1F, b11=3, b12=30))
        self.assertEqual((s.activity, s.led_count, s.input_mode, s.idle_effect, s.idle_delay),
                         (2, 14, 1, 3, 30))

    def test_parse_settings_rejects_more_than_32_leds(self):
        with self.assertRaises(p.ProtocolError):
            p.parse_settings(frame(b1=1, b2=4, b4=1, b6=33))

    def test_parse_led_reads_button_and_color(self):
        led = p.parse_led(frame(b1=0x22, b2=12, b4=1, b5=2, b6=7, b9=10, b10=20, b11=30,
                                b13=10, b14=20, b15=30), 2)
        self.assertEqual((led.slot, led.button, led.rgb), (2, 7, (10, 20, 30)))

    def test_parse_led_rejects_reply_for_another_slot(self):
        with self.assertRaises(p.ProtocolError):
            p.parse_led(frame(b1=0x22, b2=12, b4=1, b5=2), 3)


class LedWrite(unittest.TestCase):
    def setUp(self):
        self.original = frame(b1=0x22, b2=12, b4=1, b5=2, b6=7, b7=0x55, b8=0x66,
                              b9=1, b10=2, b11=3, b12=0x77, b13=4, b14=5, b15=6, b16=0x88)

    def test_write_sets_command_0xA0_and_both_color_triples(self):
        out = p.led_write(self.original, (255, 128, 0))
        self.assertEqual(out[1], 0xA2)
        self.assertEqual(out[9:12], bytes([255, 128, 0]))
        self.assertEqual(out[13:16], bytes([255, 128, 0]))

    def test_write_preserves_every_other_byte(self):
        out = p.led_write(self.original, (255, 128, 0))
        keep = [i for i in range(65) if i not in (1, 9, 10, 11, 13, 14, 15)]
        self.assertEqual([out[i] for i in keep], [self.original[i] for i in keep])


class LedRestore(unittest.TestCase):
    def test_restore_copies_both_original_triples_separately(self):
        current = frame(b1=0x22, b2=12, b4=1, b5=2, b6=7, b9=9, b10=9, b11=9, b13=9, b14=9, b15=9)
        original = frame(b1=0x22, b2=12, b4=1, b5=2, b6=7, b9=1, b10=2, b11=3, b13=4, b14=5, b15=6)
        out = p.led_restore(current, original)
        self.assertEqual((out[1], out[9:12], out[13:16]), (0xA2, bytes([1, 2, 3]), bytes([4, 5, 6])))


class Names(unittest.TestCase):
    def test_button_id_7_is_button3(self):
        self.assertEqual(p.control_name(1, 7), "P1_BUTTON3")

    def test_button_id_8_is_button7(self):
        self.assertEqual(p.control_name(2, 8), "P2_BUTTON7")

    def test_unknown_button_id_has_no_name(self):
        self.assertIsNone(p.control_name(1, 99))


class Colors(unittest.TestCase):
    def test_hex(self):
        self.assertEqual(p.parse_color("#00ff80"), (0, 255, 128))

    def test_green_is_pure_green_like_rpegblinky(self):
        self.assertEqual(p.parse_color("green"), (0, 255, 0))

    def test_named(self):
        self.assertEqual(p.parse_color("Red"), (255, 0, 0))

    def test_bad_hex_rejected(self):
        with self.assertRaises(ValueError):
            p.parse_color("#12345")


if __name__ == "__main__":
    unittest.main()
