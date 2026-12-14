"""Run the real hook scripts with a stand-in rpegctl that records how it was called."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "batocera")
GAME_HOOK = os.path.join(ROOT, "scripts", "rpegblinky.sh")
ES_HOOK = os.path.join(ROOT, "es-hook.sh")
STUB = '#!/bin/sh\nfor a in "$@"; do printf "[%s]" "$a"; done >> "$CALLS"\necho >> "$CALLS"\n'


class Hooks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.calls = os.path.join(self.dir, "calls")
        stub = os.path.join(self.dir, "rpegctl")
        with open(stub, "w") as f:
            f.write(STUB)
        os.chmod(stub, 0o755)
        self.env = dict(os.environ, RPEGCTL=stub, CALLS=self.calls, RPEGBLINKY_HOME=self.dir)

    def run_hook(self, script, *args):
        subprocess.run(["sh", script] + list(args), env=self.env, check=True, timeout=10)
        for _ in range(100):               # ES hooks hand off to the background
            if os.path.exists(self.calls):
                break
            time.sleep(0.02)
        try:
            with open(self.calls) as f:
                return f.read().strip()
        except FileNotFoundError:
            return ""

    def es(self, event, *args):
        folder = os.path.join(self.dir, "scripts", event)
        os.makedirs(folder)
        script = os.path.join(folder, "rpegblinky.sh")
        shutil.copy(ES_HOOK, script)
        return self.run_hook(script, *args)

    def test_game_start_passes_system_and_rom(self):
        self.assertEqual(
            self.run_hook(GAME_HOOK, "gameStart", "mame", "mame", "mame", "/userdata/roms/mame/sf2.zip"),
            "[event][game-start][mame][/userdata/roms/mame/sf2.zip]")

    def test_game_start_takes_the_rom_from_the_last_argument(self):
        self.assertEqual(
            self.run_hook(GAME_HOOK, "gameStart", "snes", "libretro", "snes9x", "extra", "/roms/snes/A Game (USA).sfc"),
            "[event][game-start][snes][/roms/snes/A Game (USA).sfc]")

    def test_game_stop(self):
        self.assertEqual(self.run_hook(GAME_HOOK, "gameStop", "mame", "mame", "mame", "/r/sf2.zip"),
                         "[event][game-stop]")

    def test_other_batocera_events_are_ignored(self):
        self.assertEqual(self.run_hook(GAME_HOOK, "somethingElse", "x"), "")

    def test_hook_arguments_are_logged_for_checking_on_the_cabinet(self):
        self.run_hook(GAME_HOOK, "gameStart", "mame", "mame", "mame", "/r/sf2.zip")
        with open(os.path.join(self.dir, "hooks.log")) as f:
            self.assertIn("gameStart mame mame mame /r/sf2.zip", f.read())

    def test_es_game_selected_passes_system_and_path(self):
        self.assertEqual(self.es("game-selected", "mame", "/userdata/roms/mame/pac man.zip", "Pac-Man"),
                         "[event][game-selected][mame][/userdata/roms/mame/pac man.zip]")

    def test_es_system_selected_passes_the_system(self):
        self.assertEqual(self.es("system-selected", "snes"), "[event][system-selected][snes]")

    def test_es_screensaver_events(self):
        self.assertEqual(self.es("screensaver-start"), "[event][screensaver-start]")

    def test_es_quit_closes_the_lighting_session(self):
        self.assertEqual(self.es("quit"), "[event][frontend-stop]")


if __name__ == "__main__":
    unittest.main()
