"""RPEGBLINKY_FAKE=<file> makes rpegctl use a simulated board whose colors persist in that file."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class Simulate(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.env = dict(os.environ, RPEGBLINKY_HOME=d.name, RPEGBLINKY_FAKE=os.path.join(d.name, "fake.json"))

    def rpegctl(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "rpegctl")] + list(args),
                              env=self.env, capture_output=True, text=True, timeout=20)

    def test_colors_set_by_one_run_are_seen_by_the_next(self):
        self.assertEqual(self.rpegctl("set", "P1_BUTTON1", "#123456").returncode, 0)
        self.assertIn("P1_BUTTON1     #123456", self.rpegctl("detect").stdout)

    def test_simulated_cabinet_has_two_players(self):
        out = self.rpegctl("detect").stdout
        self.assertIn("Player 1", out)
        self.assertIn("Player 2", out)


if __name__ == "__main__":
    unittest.main()
