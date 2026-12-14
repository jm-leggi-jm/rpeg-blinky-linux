"""Copy palette data out of the user's own RPEGBlinky download.

RPEGBlinky.exe carries its stock Colors.ini and MAME controls table as embedded
resources (a 4-byte length followed by the bytes). Those are RPEG's files, so
this project does not ship them; it lifts them from the copy the user has.
"""
import gzip
import os
import re
import shutil
import struct

EXE = "RPEGBlinky.exe"
_TEXT = bytes(b for b in range(256) if b in (9, 10, 13) or b >= 32)
_CSV_ROW = re.compile(rb"^[^,\s]+,\d+,\d+,\d+")


class ImportError_(Exception):
    """The given path does not hold a usable RPEGBlinky."""


def _sized(data, start):
    """Bytes of the length-prefixed resource whose data begins at `start`, or None."""
    if start < 4:
        return None
    (length,) = struct.unpack_from("<I", data, start - 4)
    return data[start:start + length] if 0 < length <= len(data) - start else None


def stock_controls(data):
    for match in re.finditer(b"\x1f\x8b\x08", data):
        blob = _sized(data, match.start())
        if blob is None:
            continue
        try:
            rows = [l for l in gzip.decompress(blob).split(b"\n") if l and not l.startswith(b"#")]
        except (OSError, EOFError, ValueError):
            continue
        if rows and _CSV_ROW.match(rows[0]):
            return blob
    return None


def stock_palette(data):
    marker = data.find(b"_BUTTON1=")
    if marker < 0:
        return None
    start = marker
    while start > 0 and data[start - 1] in _TEXT:
        start -= 1
    best = None
    for candidate in range(max(start - 8, 4), min(start + 8, marker) + 1):
        blob = _sized(data, candidate)
        if (blob is not None and candidate + len(blob) > marker and not blob.translate(None, _TEXT)
                and (best is None or len(blob) > len(best))):
            best = blob
    return best


def _write(path, data):
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)


def run(source, home, replace=False):
    """Fill `home` from an RPEGBlinky folder (or its RPEGBlinky.exe). Returns lines saying what happened."""
    folder = source if os.path.isdir(source) else os.path.dirname(source)
    exe = os.path.join(folder, EXE) if os.path.isdir(source) else source
    if not os.path.isfile(exe):
        raise ImportError_("%s not found in %s" % (EXE, folder))
    with open(exe, "rb") as f:
        data = f.read()
    os.makedirs(home, exist_ok=True)
    report = []

    target = os.path.join(home, "Colors.ini")
    saved = os.path.join(folder, "Colors.ini")
    if os.path.exists(target) and not replace:
        report.append("Colors.ini: kept the one already here (use --replace to overwrite)")
    elif os.path.isfile(saved):
        shutil.copyfile(saved, target)
        report.append("Colors.ini: copied your saved palettes from %s" % folder)
    else:
        palette = stock_palette(data)
        if palette is None:
            raise ImportError_("could not find the stock palette inside %s" % exe)
        _write(target, palette)
        report.append("Colors.ini: stock palette taken from %s" % EXE)

    menu = os.path.join(folder, "MenuPalette.json")
    if os.path.isfile(menu):
        target = os.path.join(home, "MenuPalette.json")
        if os.path.exists(target) and not replace:
            report.append("MenuPalette.json: kept the one already here (use --replace to overwrite)")
        else:
            shutil.copyfile(menu, target)
            report.append("MenuPalette.json: copied your menu colors from %s" % folder)

    controls = stock_controls(data)
    if controls is None:
        report.append("MameControls.csv.gz: not found in %s; MAME white fallback will be off" % EXE)
    else:
        _write(os.path.join(home, "MameControls.csv.gz"), controls)
        report.append("MameControls.csv.gz: taken from %s" % EXE)
    return report
