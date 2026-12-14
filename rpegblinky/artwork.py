"""Gives the editor's entry in Batocera's Pygame list its marquee picture.

Run by install.sh:  python3 -m rpegblinky.artwork /userdata/roms/pygame/gamelist.xml
It only ever adds: other games, and a marquee the owner already chose, are left as they are.
"""
import os
import shutil
import sys
import xml.etree.ElementTree as ET

GAME = "./rpegblinky/RPEG Blinky.pygame"
MARQUEE = "./images/RPEG Blinky-marquee.png"
NAME = "RPEG Blinky"


def set_marquee(path, game=GAME, marquee=MARQUEE, name=NAME):
    """Returns "added", "updated", "kept", or "left alone: <why>"."""
    existed = os.path.exists(path)
    if existed:
        try:
            tree = ET.parse(path)
        except (OSError, ET.ParseError) as error:
            return "left alone: the game list could not be read (%s)" % error
        root = tree.getroot()
        if root.tag != "gameList":
            return "left alone: not a game list"
    else:
        root = ET.Element("gameList")
        tree = ET.ElementTree(root)
    entry = next((g for g in root.findall("game") if g.findtext("path") == game), None)
    if entry is None:
        entry = ET.SubElement(root, "game")
        ET.SubElement(entry, "path").text = game
        ET.SubElement(entry, "name").text = name
        result = "added"
    elif (entry.findtext("marquee") or "").strip():
        return "kept"
    else:
        result = "updated"
        for empty in entry.findall("marquee"):
            entry.remove(empty)
    ET.SubElement(entry, "marquee").text = marquee
    if existed and not os.path.exists(path + ".before-rpegblinky"):
        shutil.copyfile(path, path + ".before-rpegblinky")
    if hasattr(ET, "indent"):
        ET.indent(tree, "\t")
    tree.write(path, encoding="unicode", xml_declaration=True)
    return result


if __name__ == "__main__":
    print("Marquee picture in the Pygame game list: %s" % set_marquee(sys.argv[1]))
