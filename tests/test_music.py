import os
import tempfile
import unittest

from rpegblinky import music


class FakeMixer:
    """Stands in for pygame.mixer.music. Files named bad* refuse to load."""

    def __init__(self):
        self.played, self.volume, self.stopped = [], None, False

    def load(self, path):
        if os.path.basename(path).startswith("bad"):
            raise RuntimeError("cannot read " + path)
        self._loaded = path

    def play(self):
        self.played.append(self._loaded)

    def set_volume(self, volume):
        self.volume = volume

    def stop(self):
        self.stopped = True


class Folder(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def make(self, *names):
        for name in names:
            path = os.path.join(self.dir, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()
        return self.dir


class Tracks(Folder):
    def test_lists_the_music_files_and_nothing_else(self):
        self.make("user/b.ogg", "user/a.MP3", "user/notes.txt", "user/cover.png")
        found = music.tracks([os.path.join(self.dir, "user")])
        self.assertEqual([os.path.basename(p) for p in found], ["a.MP3", "b.ogg"])

    def test_the_first_folder_with_music_wins(self):
        self.make("user/readme.txt", "stock/s.ogg", "extra/e.ogg")
        found = music.tracks([os.path.join(self.dir, n) for n in ("missing", "user", "stock", "extra")])
        self.assertEqual([os.path.basename(p) for p in found], ["s.ogg"])

    def test_no_music_anywhere_is_an_empty_list(self):
        self.assertEqual(music.tracks([os.path.join(self.dir, "missing")]), [])


class Settings(Folder):
    def cfg(self, body):
        path = os.path.join(self.dir, "es_settings.cfg")
        with open(path, "w") as f:
            f.write('<?xml version="1.0"?>\n<config>\n%s\n</config>\n' % body)
        return path

    def test_reads_the_menu_music_volume(self):
        self.assertEqual(music.settings(self.cfg('<int name="MusicVolume" value="60" />')), (True, 0.6))

    def test_music_switched_off_in_batocera_stays_off(self):
        on, _ = music.settings(self.cfg('<bool name="audio.bgmusic" value="false" />'))
        self.assertFalse(on)

    def test_a_missing_file_means_batocera_s_defaults(self):
        self.assertEqual(music.settings(os.path.join(self.dir, "nothing.cfg")), (True, 1.0))

    def test_a_volume_out_of_range_is_held_to_the_range(self):
        self.assertEqual(music.settings(self.cfg('<int name="MusicVolume" value="250" />')), (True, 1.0))


class PlayerTest(unittest.TestCase):
    def player(self, tracks, volume=0.5):
        self.mixer = FakeMixer()
        return music.Player(self.mixer, tracks, volume, shuffle=lambda items: items.reverse())

    def test_start_plays_the_first_shuffled_track_at_the_volume(self):
        p = self.player(["a.ogg", "b.ogg", "c.ogg"])
        self.assertEqual(p.start(), "c.ogg")
        self.assertEqual((self.mixer.played, self.mixer.volume), (["c.ogg"], 0.5))

    def test_next_moves_on_and_goes_round_again(self):
        p = self.player(["a.ogg", "b.ogg"])
        p.start()
        self.assertEqual([p.next(), p.next()], ["a.ogg", "b.ogg"])

    def test_a_track_that_will_not_load_is_skipped(self):
        p = self.player(["a.ogg", "bad.ogg"])
        self.assertEqual(p.start(), "a.ogg")
        self.assertEqual(p.skipped, ["bad.ogg"])

    def test_when_nothing_loads_it_gives_up_quietly(self):
        p = self.player(["bad1.ogg", "bad2.ogg"])
        self.assertIsNone(p.start())
        self.assertIsNone(p.next())
        self.assertEqual(self.mixer.played, [])

    def test_no_tracks_plays_nothing(self):
        self.assertIsNone(self.player([]).start())

    def test_stop_stops_the_mixer(self):
        p = self.player(["a.ogg"])
        p.start()
        p.stop()
        self.assertTrue(self.mixer.stopped)


class FakePygame:
    """Just the parts of pygame that music.begin touches."""
    USEREVENT = 100

    class _Mixer:
        def __init__(self, broken):
            self.broken, self.music = broken, FakeMixer()
            self.music.set_endevent = lambda event: setattr(self.music, "endevent", event)

        def init(self):
            if self.broken:
                raise RuntimeError("no sound card")

    def __init__(self, broken=False):
        self.mixer = self._Mixer(broken)


class Begin(Folder):
    def begin(self, pg=None, env=None, cfg="missing.cfg"):
        self.pg = pg or FakePygame()
        return music.begin(self.pg, env or {}, [os.path.join(self.dir, "music")],
                           os.path.join(self.dir, cfg))

    def test_plays_a_track_and_says_which_in_the_log(self):
        self.make("music/a.ogg")
        player, line = self.begin()
        self.assertEqual(self.pg.mixer.music.played, [os.path.join(self.dir, "music", "a.ogg")])
        self.assertIn("a.ogg", line)
        self.assertEqual(self.pg.mixer.music.endevent, music.ended(self.pg))
        self.assertIsNotNone(player)

    def test_no_sound_card_means_no_player_and_a_reason(self):
        self.make("music/a.ogg")
        player, line = self.begin(FakePygame(broken=True))
        self.assertIsNone(player)
        self.assertIn("no sound card", line)

    def test_no_music_files_means_no_player_and_a_reason(self):
        player, line = self.begin()
        self.assertIsNone(player)
        self.assertIn("no music found", line)

    def test_music_switched_off_in_batocera_plays_nothing(self):
        self.make("music/a.ogg")
        with open(os.path.join(self.dir, "es.cfg"), "w") as f:
            f.write('<config><bool name="audio.bgmusic" value="false" /></config>')
        player, line = self.begin(cfg="es.cfg")
        self.assertIsNone(player)
        self.assertEqual(self.pg.mixer.music.played, [])
        self.assertIn("off in Batocera", line)

    def test_the_owner_can_switch_the_editor_s_music_off(self):
        self.make("music/a.ogg")
        player, line = self.begin(env={"RPEGBLINKY_MUSIC": "off"})
        self.assertIsNone(player)
        self.assertIn("RPEGBLINKY_MUSIC", line)

    def test_the_owner_can_point_it_at_another_folder(self):
        self.make("mine/z.ogg", "music/a.ogg")
        self.begin(env={"RPEGBLINKY_MUSIC": os.path.join(self.dir, "mine")})
        self.assertEqual(self.pg.mixer.music.played, [os.path.join(self.dir, "mine", "z.ogg")])


if __name__ == "__main__":
    unittest.main()
