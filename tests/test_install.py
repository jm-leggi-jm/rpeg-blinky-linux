"""Run the real installer and uninstaller against a stand-in for Batocera's /userdata."""
import os
import shutil
import subprocess
import tempfile
import unittest

PROJECT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ES_EVENTS = ("game-selected", "system-selected", "screensaver-start", "screensaver-stop", "quit")


class InstallCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name
        self.home = os.path.join(self.root, "system", "rpegblinky")
        self.env = dict(os.environ, RPEGBLINKY_ROOT=self.root,
                        RPEGBLINKY_FAKE=os.path.join(self.root, "board.json"))
        self.env.pop("RPEGBLINKY_HOME", None)

    def sh(self, script, *args):
        return subprocess.run(["sh", os.path.join(PROJECT, script)] + list(args), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def es_hook(self, event):
        return self.path("system", "configs", "emulationstation", "scripts", event, "rpegblinky.sh")


class Install(InstallCase):
    def setUp(self):
        super().setUp()
        self.result = self.sh("install.sh")

    def test_it_succeeds(self):
        self.assertEqual(self.result.returncode, 0, self.result.stdout)

    def test_the_tool_is_installed_and_runs_from_its_new_place(self):
        run = subprocess.run([os.path.join(self.home, "rpegctl"), "detect"], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertIn("Player 1", run.stdout)

    def test_the_game_hook_is_installed_and_executable(self):
        self.assertTrue(os.access(self.path("system", "scripts", "rpegblinky.sh"), os.X_OK))

    def test_every_menu_event_gets_its_hook(self):
        for event in ES_EVENTS:
            self.assertTrue(os.access(self.es_hook(event), os.X_OK), event)

    def test_the_editor_appears_in_the_pygame_menu(self):
        self.assertTrue(os.path.isfile(self.path("roms", "pygame", "rpegblinky", "RPEG Blinky.pygame")))

    def test_the_boot_service_is_installed(self):
        self.assertTrue(os.access(self.path("system", "services", "rpegblinky"), os.X_OK))

    def test_the_editors_pictures_are_copied(self):
        self.assertTrue(os.path.isfile(os.path.join(self.home, "rpegblinky", "assets", "marquee.png")))

    def test_only_what_the_cabinet_needs_is_copied(self):
        self.assertEqual(sorted(n for n in os.listdir(self.home) if not n.endswith((".log", ".ini", ".gz"))),
                         [".installed", "rpegblinky", "rpegctl", "uninstall.sh"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "rpegblinky", "__pycache__")))

    def test_installing_again_keeps_your_colors(self):
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write("[sf2]\nP1_BUTTON1=Red\n")
        self.assertEqual(self.sh("install.sh").returncode, 0)
        with open(os.path.join(self.home, "Colors.ini")) as f:
            self.assertIn("P1_BUTTON1=Red", f.read())

    def test_the_tool_run_by_hand_uses_the_same_folder_as_the_hooks(self):
        subprocess.run([os.path.join(self.home, "rpegctl"), "fill", "#FF0000"], env=self.env,
                       stdout=subprocess.PIPE, timeout=30, check=True)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "active-colors.json")))

    @unittest.skipUnless(os.path.isfile(os.path.join(PROJECT, "data", "Colors.ini")), "no bundled palette")
    def test_the_bundled_game_palette_is_put_in_place(self):
        run = subprocess.run([os.path.join(self.home, "rpegctl"), "show", "mame", "sf2.zip"], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
        self.assertIn("Colors.ini for sf2", run.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "MameControls.csv.gz")))

    def test_it_says_what_to_do_next(self):
        self.assertIn("rpegctl detect", self.result.stdout)


class CleanUp(InstallCase):
    """Installing from a copy on the share removes earlier copies left there."""

    def setUp(self):
        super().setUp()
        self.bundle = self.path("rpeg-blinky-build7")
        os.makedirs(self.bundle)
        for name in ("install.sh", "uninstall.sh", "rpegctl"):
            shutil.copy(os.path.join(PROJECT, name), self.bundle)
        for name in ("rpegblinky", "batocera"):
            shutil.copytree(os.path.join(PROJECT, name), os.path.join(self.bundle, name),
                            ignore=shutil.ignore_patterns("__pycache__"))
        self.old = [self.path("rpeg-blinky-build5", "install.sh"), self.path("rpeg-blinky-batocera-build5.zip"),
                    self.path("rpeg-blinky-build7.zip"), self.path("__MACOSX", "rpeg-blinky-build6", "._install.sh")]
        self.mine = [self.path("roms", "snes", "zelda.sfc"), self.path("notes.txt"),
                     self.path("__MACOSX", "other-thing", "._a")]
        for p in self.old + self.mine:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").close()
        self.result = subprocess.run(["sh", os.path.join(self.bundle, "install.sh")], env=self.env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)

    def test_it_succeeds(self):
        self.assertEqual(self.result.returncode, 0, self.result.stdout)

    def test_earlier_copies_and_zips_are_removed(self):
        for p in ("rpeg-blinky-build5", "rpeg-blinky-batocera-build5.zip", "rpeg-blinky-build7.zip",
                  os.path.join("__MACOSX", "rpeg-blinky-build6")):
            self.assertFalse(os.path.exists(self.path(p)), p)

    def test_the_copy_being_installed_is_kept(self):
        self.assertTrue(os.path.isfile(os.path.join(self.bundle, "install.sh")))

    def test_other_files_are_left_alone(self):
        for p in self.mine:
            self.assertTrue(os.path.isfile(p), p)

    def test_it_says_what_it_removed(self):
        self.assertIn("rpeg-blinky-build5", self.result.stdout)
        self.assertIn("rpeg-blinky-batocera-build5.zip", self.result.stdout)


class Uninstall(InstallCase):
    def setUp(self):
        super().setUp()
        self.sh("install.sh")
        with open(os.path.join(self.home, "Colors.ini"), "w") as f:
            f.write("[sf2]\nP1_BUTTON1=Red\n")
        self.other = os.path.join(os.path.dirname(self.es_hook("game-selected")), "someone-elses.sh")
        with open(self.other, "w") as f:
            f.write("#!/bin/sh\n")

    def test_it_removes_the_hooks_service_and_editor(self):
        self.assertEqual(self.sh("uninstall.sh").returncode, 0)
        gone = [self.path("system", "scripts", "rpegblinky.sh"), self.path("system", "services", "rpegblinky"),
                self.path("roms", "pygame", "rpegblinky"), os.path.join(self.home, "rpegctl"),
                os.path.join(self.home, "rpegblinky")] + [self.es_hook(e) for e in ES_EVENTS]
        self.assertEqual([p for p in gone if os.path.exists(p)], [])

    def test_it_keeps_your_colors(self):
        self.sh("uninstall.sh")
        self.assertTrue(os.path.isfile(os.path.join(self.home, "Colors.ini")))

    def test_it_leaves_other_peoples_scripts_alone(self):
        self.sh("uninstall.sh")
        self.assertTrue(os.path.isfile(self.other))

    def test_purge_removes_your_colors_too(self):
        self.sh("uninstall.sh", "--purge")
        self.assertFalse(os.path.exists(self.home))

    def test_the_installed_copy_of_the_uninstaller_works(self):
        run = subprocess.run(["sh", os.path.join(self.home, "uninstall.sh")], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertFalse(os.path.exists(self.path("system", "scripts", "rpegblinky.sh")))

    def test_the_lights_go_back_to_the_boards_own_colors(self):
        ctl = os.path.join(self.home, "rpegctl")
        subprocess.run([ctl, "fill", "#FF0000"], env=self.env, stdout=subprocess.PIPE, timeout=30, check=True)
        self.sh("uninstall.sh")
        with open(self.env["RPEGBLINKY_FAKE"]) as f:
            self.assertNotIn("255, 0, 0", f.read().replace("\n", " ").replace("  ", " "))


if __name__ == "__main__":
    unittest.main()
