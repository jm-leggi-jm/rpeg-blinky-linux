import gzip
import os
import struct
import tempfile
import unittest

from rpegblinky import importer

HERE = os.path.dirname(os.path.abspath(__file__))
REAL_EXE = os.path.join(HERE, "..", "vendor", "extracted", "ThirdParty", "RPEGBlinky", "RPEGBlinky.exe")
REAL_DECOMP = os.path.join(HERE, "..", "analysis", "decomp", "RPEGBlinky.exe")

INI = b"; stock palette\r\n[sf2]\r\nP1_BUTTON1=Red\r\n" * 40
CSV = gzip.compress(b"# MAME 0.289\nmk,4,2,63,63,0,0\nsf2,2,2,63,63,0,0\n" * 40)


def resource(data):
    return struct.pack("<I", len(data)) + data


def fake_exe():
    return b"MZ" + os.urandom(300) + resource(os.urandom(64)) + resource(INI) + b"\0\0\0" + resource(CSV) + os.urandom(99)


class Import(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.src = os.path.join(d.name, "RPEGBlinky")
        self.home = os.path.join(d.name, "home")
        os.makedirs(self.src)
        with open(os.path.join(self.src, "RPEGBlinky.exe"), "wb") as f:
            f.write(fake_exe())

    def read(self, name):
        with open(os.path.join(self.home, name), "rb") as f:
            return f.read()

    def test_stock_palette_and_controls_are_pulled_out_of_the_exe(self):
        importer.run(self.src, self.home)
        self.assertEqual(self.read("Colors.ini"), INI)
        self.assertEqual(self.read("MameControls.csv.gz"), CSV)

    def test_the_exe_itself_can_be_given_instead_of_its_folder(self):
        importer.run(os.path.join(self.src, "RPEGBlinky.exe"), self.home)
        self.assertEqual(self.read("Colors.ini"), INI)

    def test_a_colors_ini_beside_the_exe_wins_over_the_stock_one(self):
        with open(os.path.join(self.src, "Colors.ini"), "wb") as f:
            f.write(b"[mine]\r\nP1_BUTTON1=Blue\r\n")
        importer.run(self.src, self.home)
        self.assertEqual(self.read("Colors.ini"), b"[mine]\r\nP1_BUTTON1=Blue\r\n")

    def test_an_existing_palette_is_kept_unless_replace_is_asked_for(self):
        os.makedirs(self.home)
        with open(os.path.join(self.home, "Colors.ini"), "wb") as f:
            f.write(b"[keep]\r\n")
        report = importer.run(self.src, self.home)
        self.assertEqual(self.read("Colors.ini"), b"[keep]\r\n")
        self.assertIn("kept", " ".join(report))
        importer.run(self.src, self.home, replace=True)
        self.assertEqual(self.read("Colors.ini"), INI)

    def test_saved_menu_colors_come_across_too(self):
        with open(os.path.join(self.src, "MenuPalette.json"), "wb") as f:
            f.write(b'{"SchemaVersion":1,"Enabled":true,"Colors":{}}')
        report = importer.run(self.src, self.home)
        self.assertEqual(self.read("MenuPalette.json"), b'{"SchemaVersion":1,"Enabled":true,"Colors":{}}')
        self.assertIn("MenuPalette.json", " ".join(report))

    def test_existing_menu_colors_are_kept_unless_replace_is_asked_for(self):
        with open(os.path.join(self.src, "MenuPalette.json"), "wb") as f:
            f.write(b"new")
        os.makedirs(self.home)
        with open(os.path.join(self.home, "MenuPalette.json"), "wb") as f:
            f.write(b"old")
        importer.run(self.src, self.home)
        self.assertEqual(self.read("MenuPalette.json"), b"old")
        importer.run(self.src, self.home, replace=True)
        self.assertEqual(self.read("MenuPalette.json"), b"new")

    def test_a_folder_without_rpegblinky_is_an_error(self):
        os.remove(os.path.join(self.src, "RPEGBlinky.exe"))
        with self.assertRaises(importer.ImportError_):
            importer.run(self.src, self.home)

    @unittest.skipUnless(os.path.exists(REAL_EXE) and os.path.isdir(REAL_DECOMP),
                         "needs the downloaded RPEGBlinky and its decompiled resources")
    def test_real_rpegblinky_resources_match_what_the_decompiler_extracted(self):
        importer.run(REAL_EXE, self.home)
        for ours, theirs in (("Colors.ini", "RPEG.PortableDefaults.Colors.ini"),
                             ("MameControls.csv.gz", "MameControls.csv.gz")):
            with open(os.path.join(REAL_DECOMP, theirs), "rb") as f:
                self.assertEqual(self.read(ours), f.read(), ours)


if __name__ == "__main__":
    unittest.main()
