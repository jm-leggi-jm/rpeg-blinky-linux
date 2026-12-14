"""The editor's home screen follows the Batocera carousel, read from Batocera's own files."""
import os
import tempfile
import unittest

from rpegblinky import carousel

ES_SYSTEMS = """<?xml version="1.0"?>
<systemList>
  <system><name>mame</name><fullname>Mame</fullname><platform>arcade</platform></system>
  <system><name>fbneo</name><fullname>Final Burn Neo</fullname><platform>arcade</platform></system>
  <system><name>neogeo</name><fullname>Neo-Geo</fullname><platform>neogeo, arcade</platform></system>
  <system><name>snes</name><fullname>Super Nintendo Entertainment System</fullname><platform>snes</platform><group>snes</group></system>
  <system><name>satellaview</name><fullname>Satellaview</fullname><platform>satellaview</platform><group>snes</group></system>
  <system><name>nes</name><fullname>Nintendo Entertainment System</fullname><platform>nes</platform><group>nes</group></system>
  <system><name>fds</name><fullname>Family Computer Disk System</fullname><platform>fds</platform><group>nes</group></system>
  <system><name>ports</name><fullname>Ports</fullname><platform>ports</platform><group>ports</group></system>
  <system><name>prboom</name><fullname>PrBoom</fullname><platform>doom</platform><group>ports</group></system>
  <system><name>amiga500</name><fullname>Amiga 500</fullname><platform>amiga</platform><group>amiga</group></system>
  <system><name>amiga1200</name><fullname>Amiga 1200</fullname><platform>amiga</platform><group>amiga</group></system>
  <system><name>pygame</name><fullname>Pygame</fullname><platform>pygame</platform></system>
</systemList>
"""
EXTRA = """<?xml version="1.0"?>
<systemList>
  <system><name>switch</name><fullname>Nintendo Switch</fullname><platform>switch</platform></system>
</systemList>
"""
SETTINGS = """<?xml version="1.0"?>
<config>
  <bool name="amiga500.ungroup" value="true" />
  <string name="CollectionSystemsAuto" value="all,arcade,favorites" />
  <string name="CollectionSystemsCustom" value="Henry" />
  <string name="HiddenSystems" value="mame;fbneo;ports" />
</config>
"""


class Carousel(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name
        self.roms = os.path.join(self.root, "roms")
        self.es = os.path.join(self.root, "es")
        self.cfg = os.path.join(self.root, "es_systems.cfg")
        for system in ("mame", "fbneo", "neogeo", "snes", "nes", "fds", "ports", "prboom",
                       "amiga500", "amiga1200", "pygame", "switch", "homebrew"):
            os.makedirs(os.path.join(self.roms, system))
            open(os.path.join(self.roms, system, "gamelist.xml"), "w").close()
        os.makedirs(os.path.join(self.roms, "satellaview"))          # no games: left out
        os.makedirs(os.path.join(self.es, "collections"))
        self.write(self.cfg, ES_SYSTEMS)
        self.write(os.path.join(self.es, "es_systems_switch.cfg"), EXTRA)
        self.write(os.path.join(self.es, "es_settings.cfg"), SETTINGS)
        self.write(os.path.join(self.es, "collections", "custom-Henry.cfg"), "./roms/snes/a.zip\n")
        self.write(os.path.join(self.es, "collections", "custom-shmups.cfg"), "./roms/mame/1942.zip\n")
        self.write(os.path.join(self.es, "collections", "mario.xcc"),
                   '<?xml version="1.0"?>\n<filter name="mario">\n\t<text>MARIO</text>\n</filter>\n')

    def write(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def home(self):
        return carousel.home(self.roms, self.es, [self.cfg])

    def entry(self, label, entries=None):
        for e in entries if entries is not None else self.home():
            if e["label"] == label:
                return e
        self.fail("%s not in %s" % (label, [e["label"] for e in (entries or self.home())]))

    def labels(self, entries=None):
        return [e["label"] for e in (entries if entries is not None else self.home())]

    def test_a_system_on_its_own_shows_under_its_batocera_name(self):
        self.assertEqual(self.entry("Pygame"), {"label": "Pygame", "kind": "system", "system": "pygame"})

    def test_grouped_systems_show_as_one_collection(self):
        nes = self.entry("Nintendo Entertainment System")
        self.assertEqual((nes["kind"], nes["systems"]), ("group", ["fds", "nes"]))

    def test_a_group_with_only_one_system_with_games_opens_that_system(self):
        self.assertEqual(self.entry("Super Nintendo Entertainment System"),
                         {"label": "Super Nintendo Entertainment System", "kind": "system", "system": "snes"})

    def test_an_ungrouped_system_stands_on_its_own(self):
        self.assertIn("Amiga 500", self.labels())
        self.assertEqual(self.entry("Amiga 1200")["kind"], "system")

    def test_the_arcade_collection_holds_every_arcade_system_hidden_or_not(self):
        arcade = self.entry("Arcade")
        self.assertEqual((arcade["kind"], arcade["systems"]), ("group", ["fbneo", "mame", "neogeo"]))

    def test_hidden_systems_are_kept_off_the_top_but_still_reachable(self):
        self.assertNotIn("Mame", self.labels())
        self.assertNotIn("Ports", self.labels())
        hidden = self.entry("Hidden systems")
        self.assertEqual(hidden["kind"], "folder")
        self.assertEqual(self.labels(hidden["entries"]), ["Final Burn Neo", "Mame", "Ports"])
        self.assertEqual(self.entry("Ports", hidden["entries"])["systems"], ["ports", "prboom"])

    def test_systems_added_by_the_user_are_included(self):
        self.assertEqual(self.entry("Nintendo Switch")["system"], "switch")

    def test_a_system_batocera_does_not_list_shows_under_its_folder_name(self):
        self.assertEqual(self.entry("homebrew")["system"], "homebrew")

    def test_custom_collections_on_the_carousel_are_on_top_and_the_rest_are_grouped(self):
        self.assertEqual(self.entry("Henry")["kind"], "custom")
        more = self.entry("More collections")
        self.assertEqual(self.labels(more["entries"]), ["mario", "shmups"])
        self.assertEqual(self.entry("mario", more["entries"]), {"label": "mario", "kind": "filter", "text": "MARIO"})
        self.assertTrue(self.entry("shmups", more["entries"])["file"].endswith("custom-shmups.cfg"))

    def test_the_list_is_in_name_order_with_the_folders_last(self):
        labels = self.labels()
        self.assertEqual(labels[-2:], ["More collections", "Hidden systems"])
        self.assertEqual(labels[:-2], sorted(labels[:-2], key=str.lower))

    def test_without_batocera_files_every_system_with_games_is_listed(self):
        entries = carousel.home(self.roms, os.path.join(self.root, "nothing"), [self.cfg + ".missing"])
        self.assertEqual([e["system"] for e in entries], sorted(
            ["mame", "fbneo", "neogeo", "snes", "nes", "fds", "ports", "prboom",
             "amiga500", "amiga1200", "pygame", "switch", "homebrew"]))

    def test_a_broken_file_is_skipped(self):
        self.write(os.path.join(self.es, "es_settings.cfg"), "<config><string")
        self.assertIn("Mame", self.labels())        # nothing hidden any more, but still works

    def test_custom_collection_lines_become_system_and_rom_path(self):
        games = carousel.custom_games(os.path.join(self.es, "collections", "custom-shmups.cfg"), self.roms)
        self.assertEqual(games, [("mame", os.path.join(self.roms, "mame", "1942.zip"))])


if __name__ == "__main__":
    unittest.main()
