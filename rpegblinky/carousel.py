"""The editor's home screen, laid out like the Batocera carousel.

Everything is read from Batocera's own files each time the editor opens, so new games,
collections, systems and Batocera updates show up without changing this program:

- es_systems.cfg (Batocera's, plus any es_systems_*.cfg the user added): each system's
  friendly name, its platforms (any with "arcade" go in the Arcade collection, as in
  Batocera's CollectionSystemManager) and its <group> (grouped systems share one entry).
- es_settings.cfg: HiddenSystems, CollectionSystemsAuto, CollectionSystemsCustom, and
  <system>.ungroup.
- collections/: custom-<name>.cfg (a list of games) and <name>.xcc (a title filter).

Lighting itself never depends on this: it only needs each game's system and file name.
If these files are missing or unreadable, every system with games is listed on its own.
"""
import glob
import os
import xml.etree.ElementTree as ET

SYSTEMS_CFG = "/usr/share/emulationstation/es_systems.cfg"
ES_DIR = "/userdata/system/configs/emulationstation"


def _parse(path):
    try:
        return ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None


def read_systems(paths):
    """{name: {"label", "platforms", "group"}} from es_systems files; later files win."""
    systems = {}
    for path in paths:
        root = _parse(path)
        if root is None:
            continue
        for s in root.iter("system"):
            name = (s.findtext("name") or "").strip()
            if not name:
                continue
            platforms = [p.strip() for p in (s.findtext("platform") or "").split(",") if p.strip()]
            systems[name] = {"label": (s.findtext("fullname") or "").strip() or name,
                             "platforms": platforms, "group": (s.findtext("group") or "").strip() or None}
    return systems


def read_settings(path):
    """{setting name: value as text} from es_settings.cfg; {} if unreadable."""
    root = _parse(path)
    if root is None:
        return {}
    return {item.get("name"): item.get("value", "") for item in root if item.get("name")}


def _present(roms_root):
    """Systems that have a game list, as the editor has always listed them."""
    try:
        names = os.listdir(roms_root)
    except OSError:
        return []
    return sorted(n for n in names if not n.startswith(".")
                  and os.path.isfile(os.path.join(roms_root, n, "gamelist.xml")))


def _sort(entries):
    return sorted(entries, key=lambda e: e["label"].lower())


def _entry(label, members):
    if len(members) == 1:
        return {"label": label, "kind": "system", "system": members[0]}
    return {"label": label, "kind": "group", "systems": sorted(members)}


def home(roms_root, es_dir=ES_DIR, systems_cfgs=None):
    """The home screen's entries, in order. Each is a dict with "label" and "kind":
    system (one system's default), group (pick one of "systems"), custom (the games in "file"),
    filter (games whose name holds "text"), folder (more "entries")."""
    present = _present(roms_root)
    paths = list(systems_cfgs if systems_cfgs is not None else [SYSTEMS_CFG])
    paths += sorted(glob.glob(os.path.join(es_dir, "es_systems_*.cfg")))
    info = read_systems(paths)
    settings = read_settings(os.path.join(es_dir, "es_settings.cfg"))
    hidden = {n.strip() for n in settings.get("HiddenSystems", "").split(";") if n.strip()}

    def label(name):
        return info.get(name, {}).get("label", name)

    def ungrouped(name):
        return settings.get(name + ".ungroup", "").lower() == "true"

    shown, tucked = [], []
    groups = {}
    for name in present:
        group = info.get(name, {}).get("group")
        if group and not ungrouped(name):
            groups.setdefault(group, []).append(name)
        else:
            (tucked if name in hidden else shown).append(_entry(label(name), [name]))
    for group, members in groups.items():
        entry = _entry(label(group) if group in info else (label(members[0]) if len(members) == 1
                                                            else group.title()), members)
        if len(members) == 1:
            entry["label"] = label(members[0])
        is_hidden = group in hidden or (len(members) == 1 and members[0] in hidden)
        (tucked if is_hidden else shown).append(entry)

    autos = [a.strip() for a in settings.get("CollectionSystemsAuto", "").split(",")]
    arcade = [n for n in present if "arcade" in info.get(n, {}).get("platforms", [])]
    if "arcade" in autos and arcade:
        shown.append({"label": "Arcade", "kind": "group", "systems": arcade})

    on_carousel = {n.strip() for n in settings.get("CollectionSystemsCustom", "").split(",") if n.strip()}
    more = []
    folder = os.path.join(es_dir, "collections")
    for path in sorted(glob.glob(os.path.join(folder, "custom-*.cfg"))):
        name = os.path.basename(path)[len("custom-"):-len(".cfg")]
        (shown if name in on_carousel else more).append({"label": name, "kind": "custom", "file": path})
    for path in sorted(glob.glob(os.path.join(folder, "*.xcc"))):
        root = _parse(path)
        text = (root.findtext("text") or "").strip() if root is not None else ""
        if text:
            name = root.get("name") or os.path.basename(path)[:-4]
            (shown if name in on_carousel else more).append({"label": name, "kind": "filter", "text": text})

    entries = _sort(shown)
    if more:
        entries.append({"label": "More collections", "kind": "folder", "entries": _sort(more)})
    if tucked:
        entries.append({"label": "Hidden systems", "kind": "folder", "entries": _sort(tucked)})
    return entries


def custom_games(path, roms_root):
    """[(system, rom path)] listed in a custom-<name>.cfg. Its lines are relative to /userdata."""
    base = os.path.dirname(os.path.normpath(roms_root))
    games = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [line.strip() for line in f]
    except OSError:
        return []
    for line in lines:
        if not line:
            continue
        full = os.path.normpath(line if os.path.isabs(line) else os.path.join(base, line))
        rel = os.path.relpath(full, roms_root)
        if rel.startswith("..") or os.sep not in rel:
            continue
        games.append((rel.split(os.sep, 1)[0], full))
    return games
