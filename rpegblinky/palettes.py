"""Colors.ini palettes and the MAME controls table, in RPEGBlinky's formats.

See docs/palettes.md. Section names are case-insensitive (returned lower-case);
keys are returned upper-case.
"""
import gzip
import os
import re

from . import protocol as p

CONTROL = re.compile(r"^P[1-4]_[A-Z0-9]+$")


def _header(line):
    text = line.strip()
    return text[1:-1] if text.startswith("[") and text.endswith("]") else None


def read_sections(path):
    sections = {}
    try:
        f = open(path, encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        return sections
    with f:
        current = None
        for line in f:
            name = _header(line)
            if name is not None:
                current = sections.setdefault(name.lower(), {})
                continue
            text = line.strip()
            cut = text.find("=")
            if current is not None and cut > 0 and not text.startswith((";", "#")):
                current[text[:cut].strip().upper()] = text[cut + 1:].strip()
    return sections


def write_section(path, name, pairs):
    """Replace, add (or with pairs=None, remove) one section; everything else is left as it was."""
    try:
        with open(path, "rb") as f:
            lines = f.read().decode("utf-8", errors="surrogateescape").splitlines(keepends=True)
    except FileNotFoundError:
        lines = []
    eol = "\n" if lines and not lines[0].endswith("\r\n") else "\r\n"
    body = [] if pairs is None else ["%s=%s%s" % (key, value, eol) for key, value in pairs.items()]

    start = next((i for i, line in enumerate(lines)
                  if (_header(line) or "").lower() == name.lower() and _header(line) is not None), None)
    if start is None:
        if pairs is not None:
            if lines and not lines[-1].endswith(("\n", "\r")):
                lines[-1] += eol
            lines += ([eol] if lines else []) + ["[%s]%s" % (name, eol)] + body
    else:
        end = next((i for i in range(start + 1, len(lines)) if _header(lines[i]) is not None), len(lines))
        gap = [eol] if end < len(lines) else []
        lines[start:end] = [] if pairs is None else [lines[start]] + body + gap

    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write("".join(lines).encode("utf-8", errors="surrogateescape"))
    os.replace(tmp, path)


def to_colors(pairs):
    """{"P1_BUTTON1": "Red", ...} -> {"P1_BUTTON1": (255, 0, 0)}; other keys and unreadable colors are dropped."""
    colors = {}
    for key, value in pairs.items():
        if CONTROL.match(key.upper()):
            try:
                colors[key.upper()] = p.parse_color(value)
            except ValueError:
                pass
    return colors


def mame_controls(path, rom):
    """Row [rom, coins, players, p1mask..p4mask] for a MAME short name, or None."""
    prefix = rom.lower() + ","
    try:
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.lower().startswith(prefix):
                    return line.strip().split(",")
    except (FileNotFoundError, OSError):
        return None
    return None


def mame_table(path):
    """Every row of the MAME controls table, keyed by lower-case ROM name."""
    table = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line and not line.startswith("#"):
                    row = line.strip().split(",")
                    if len(row) >= 7:
                        table.setdefault(row[0].lower(), row)
    except (FileNotFoundError, OSError):
        pass
    return table
