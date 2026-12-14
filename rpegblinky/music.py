"""Menu music for the editor.

EmulationStation stops its own music when it opens a game or a port, so the editor plays
Batocera's menu tracks itself: the owner's /userdata/music if it has any, else the tracks that
ship with Batocera. It follows EmulationStation's own switch and volume for menu music.
Nothing here may ever stop the editor: no music, no sound card, a bad file - it stays silent.
"""
import os
import random
import xml.etree.ElementTree as ET

FOLDERS = ["/userdata/music", "/usr/share/batocera/music"]
ES_SETTINGS = "/userdata/system/configs/emulationstation/es_settings.cfg"
KINDS = (".ogg", ".mp3", ".flac", ".wav")


def tracks(folders=FOLDERS):
    """The music files of the first folder that has any, in name order."""
    for folder in folders:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        found = [os.path.join(folder, n) for n in names
                 if n.lower().endswith(KINDS) and not n.startswith(".")]
        if found:
            return found
    return []


def settings(path=ES_SETTINGS):
    """(menu music on?, volume 0..1) from EmulationStation's settings; its defaults if unreadable."""
    on, volume = True, 1.0
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return on, volume
    for item in root:
        name, value = item.get("name"), item.get("value", "")
        if name == "audio.bgmusic":
            on = value.strip().lower() != "false"
        elif name == "MusicVolume":
            try:
                volume = min(1.0, max(0.0, int(value) / 100.0))
            except ValueError:
                pass
    return on, volume


class Player:
    """Plays the tracks in a shuffled order, round and round, skipping any that will not load.

    `mixer` is pygame.mixer.music (or anything with load, play, set_volume and stop).
    """

    def __init__(self, mixer, tracks, volume=1.0, shuffle=random.shuffle):
        self.mixer, self.volume = mixer, volume
        self.order = list(tracks)
        shuffle(self.order)
        self.at = -1
        self.skipped = []

    def start(self):
        return self.next()

    def next(self):
        """Start the next track that loads; its path, or None when none will play."""
        for _ in range(len(self.order)):
            self.at = (self.at + 1) % len(self.order)
            path = self.order[self.at]
            if path in self.skipped:
                continue
            try:
                self.mixer.load(path)
                self.mixer.set_volume(self.volume)
                self.mixer.play()
                return path
            except Exception:                   # a bad file or a lost sound card: move on
                self.skipped.append(path)
        return None

    def stop(self):
        try:
            self.mixer.stop()
        except Exception:
            pass


def ended(pg):
    """The event pygame sends when a track finishes."""
    return pg.USEREVENT + 7


def begin(pg, env=os.environ, folders=FOLDERS, settings_path=ES_SETTINGS):
    """Start the menu music. Returns (player or None, a line for the log saying what happened).

    RPEGBLINKY_MUSIC=off keeps the editor silent; RPEGBLINKY_MUSIC=<folder> plays that folder.
    """
    choice = env.get("RPEGBLINKY_MUSIC", "").strip()
    if choice.lower() in ("off", "0", "no", "false"):
        return None, "editor: music off (RPEGBLINKY_MUSIC)"
    on, volume = settings(settings_path)
    if not on:
        return None, "editor: music off, because menu music is off in Batocera"
    if choice:
        folders = [choice]
    found = tracks(folders)
    if not found:
        return None, "editor: no music found in %s" % ", ".join(folders)
    try:
        pg.mixer.init()
        pg.mixer.music.set_endevent(ended(pg))
    except Exception as error:
        return None, "editor: no music, the sound did not start (%s)" % error
    player = Player(pg.mixer.music, found, volume)
    playing = player.start()
    if playing is None:
        return None, "editor: no music, none of the %d track(s) would play" % len(found)
    return player, "editor: music %s (%d track(s), volume %d%%)" % (
        os.path.basename(playing), len(found), round(volume * 100))
