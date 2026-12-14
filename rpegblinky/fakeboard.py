"""A stand-in for one player's lighting interface on an RPEG x Brook encoder.

Speaks the protocol in docs/protocol.md as far as it is understood, keeps LED
colors in memory and records every frame written to it. It is a model built
from the Windows software, not from a real board.
"""
import os
from collections import deque


class FakeBoard:
    def __init__(self, player=1, buttons=(5, 6, 18), color=(255, 255, 255), noise=(),
                 silent=False, ignore_led_writes=False, drop_led_write=None, brightness=0):
        self.player = player
        self.input_mode = 0
        self.idle_mode = self.idle_time = 0
        self.brightness = brightness
        self.display_mode = 1
        self.ignore_settings_writes = False
        self.buttons = list(buttons)
        self.colors = [tuple(color)] * len(self.buttons)      # first triple
        self.pressed = [tuple(color)] * len(self.buttons)     # second triple
        self.noise = list(noise)
        self.silent = silent
        self.ignore_led_writes = ignore_led_writes
        self.drop_led_write = drop_led_write  # 1-based: this LED write is lost, others work
        self.writes = []
        self.led_writes = 0
        self.on_led_write = None
        self._replies = deque()

    def write(self, frame):
        frame = bytes(frame)
        self.writes.append(frame)
        cmd = frame[1]
        if 0xA0 <= cmd < 0xC0:
            self._led_write(cmd & 0x1F, frame)
        elif cmd == 0x81:
            if not self.ignore_settings_writes:
                self.brightness, self.idle_mode, self.idle_time = frame[7], frame[11], frame[12]
                self.display_mode = frame[5]
        elif self.silent:
            return
        elif cmd == 0x00:
            self._reply({1: 0x00, 2: 4, 5: self.player})
        elif cmd == 0x01:
            self._reply({1: 0x01, 2: 4, 4: 1, 5: self.display_mode, 6: len(self.buttons), 7: self.brightness,
                         8: self.input_mode << 4,
                         11: self.idle_mode, 12: self.idle_time})
        elif 0x20 <= cmd < 0x40 and (cmd & 0x1F) < len(self.buttons):
            slot = cmd & 0x1F
            r, g, b = self.colors[slot]
            r2, g2, b2 = self.pressed[slot]
            self._reply({1: cmd, 2: 12, 4: 1, 5: slot, 6: self.buttons[slot],
                         9: r, 10: g, 11: b, 13: r2, 14: g2, 15: b2})

    def read(self, timeout):
        if not self._replies:
            raise TimeoutError("fake board has nothing to say")
        return self._replies.popleft()

    def close(self):
        pass

    def _reply(self, at):
        self._replies.extend(self.noise)
        frame = bytearray(65)
        for offset, value in at.items():
            frame[offset] = value
        self._replies.append(bytes(frame))

    def _led_write(self, slot, frame):
        self.led_writes += 1
        if self.on_led_write:
            self.on_led_write()
        if self.ignore_led_writes or self.led_writes == self.drop_led_write:
            return
        if slot < len(self.buttons):
            self.colors[slot] = tuple(frame[9:12])
            self.pressed[slot] = tuple(frame[13:16])


def open_simulated(path):
    """Two simulated players whose LED colors are kept in a JSON file between runs.

    For trying rpegctl and the hooks without a cabinet (RPEGBLINKY_FAKE=<file>).
    """
    import json
    from . import device

    buttons = (5, 6, 7, 9, 10, 11, 15, 16, 18)
    try:
        with open(path) as f:
            saved = json.load(f)
    except (FileNotFoundError, ValueError):
        saved = {}
    fakes = []
    for player in (1, 2):
        fake = FakeBoard(player=player, buttons=buttons, color=(0, 128, 255))
        if str(player) in saved:
            fake.colors = [tuple(c) for c in saved[str(player)]]
            fake.pressed = list(fake.colors)
        fakes.append(fake)

    class Saving(device.Board):
        def close(self):
            with open(path + ".tmp", "w") as f:
                json.dump({str(f_.player): f_.colors for f_ in fakes}, f)
            os.replace(path + ".tmp", path)

    return [Saving(fake, "simulated-player-%d" % fake.player) for fake in fakes]
