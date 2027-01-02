# SPDX-License-Identifier: LGPL-2.1-or-later
"""The symbol fonts Fission brings to Android, and the characters they must cover (pure logic, no
Qt, no FreeCAD: unit tested; android_fonts.py registers the fonts with Qt).

Why: on Android, Qt draws a character the interface font (Roboto) lacks with the first font of its
fallback list that has it. Android's symbols (the backspace key's erase sign, the ribbon's small
down triangle, the drawing's dimension signs, ...) are in /system/fonts/NotoSansSymbols-Regular-
Subsetted.ttf, but a second file, NotoSansSymbols-Regular-Subsetted2.ttf, has the same family name
and style ("Noto Sans Symbols", Regular 400). Android's own text keeps them apart (fonts.xml); Qt's
font list keeps one font per family and style, the file it read last (Subsetted2, which has none of
Fission's symbols), so Qt never finds them and draws a box ("tofu"). Fission therefore brings its
own fonts for every non-ASCII character it shows. The PC never uses them.

How Qt finds them on Android: Qt's Android font list (QAndroidPlatformFontDatabase, Qt 6.8.3)
starts every fallback list with the families named in the environment variable QT_ANDROID_FONTS
(Qt's Java loader sets "Roboto;Droid Sans;Droid Sans Fallback"; ..._MONOSPACE and ..._SERIF for
those styles), read each time a list is made, then every family on the device in name order.
with_fallbacks() puts Fission's families right after the first name (the interface font): Roboto
still draws every character it has, Fission's fonts fill its gaps before any device font. (Qt's
own call for this, QFontDatabase.setApplicationFallbackFontFamilies, is not in PySide6 6.8.3.)

FALLBACK lists the fonts in that order: DejaVu Sans first (the most characters, the look the Linux
PC has), then Noto Sans Symbols, Symbols 2 and Math for the technical signs DejaVu lacks. Every
font file sits in fission180/fonts/ with its licence file (LICENCES).

ui_characters() finds the characters Fission shows: every non-ASCII character of a Python string
in the package (docstrings left out; escapes such as "\\u25be" and chr(0x25be) included) and of its
.ui, .qss and .json files. Fission180Tests/unit/test_android_fonts_core.py fails when one of them is
in none of the fonts.
"""

import ast
import os
import struct
import unicodedata

FONTS_FOLDER = "fonts"  # (in the fission180 package)
# (file, family, licence file): the order Qt tries them in when the interface font lacks a character
FALLBACK = (
    ("DejaVuSans.ttf", "DejaVu Sans", "LICENSE-DejaVu.txt"),  # no-tr
    ("NotoSansSymbols-Regular.ttf", "Noto Sans Symbols", "OFL-NotoSansSymbols.txt"),  # no-tr
    ("NotoSansSymbols2-Regular.ttf", "Noto Sans Symbols 2", "OFL-NotoSansSymbols.txt"),  # no-tr
    ("NotoSansMath-Regular.ttf", "Noto Sans Math", "OFL-NotoSansMath.txt"),  # no-tr
)
LICENCES = tuple(sorted(set(entry[2] for entry in FALLBACK)))
# Unicode categories that are never drawn as a glyph (a byte-order mark, controls)
NOT_DRAWN = ("Cc", "Cf", "Cs", "Co", "Cn")
DATA_FILES = (".ui", ".qss", ".json", ".po")  # (.po: the languages' texts, languages/)
SKIP_FOLDERS = ("Fission180Tests", "__pycache__")
SKIP_FILES = ("find_words.py", "i18n_bidi.py")  # (letters that are compared, never drawn)


def font_paths(package_root):
    """[(path, family)] of FALLBACK under PACKAGE_ROOT (the fission180 package folder)."""
    return [(os.path.join(package_root, FONTS_FOLDER, name), family) for name, family, _lic in FALLBACK]


def families():
    """The fallback families, in Qt's order."""
    return [family for _name, family, _lic in FALLBACK]


# Qt's Android fallback lists: the environment variables and what Qt's Java loader sets them to
FALLBACK_VARIABLES = (
    ("QT_ANDROID_FONTS", "Roboto;Droid Sans;Droid Sans Fallback"),  # no-tr
    ("QT_ANDROID_FONTS_MONOSPACE", "Droid Sans Mono;Droid Sans;Droid Sans Fallback"),  # no-tr
    ("QT_ANDROID_FONTS_SERIF", "Droid Serif"),  # no-tr
)


def with_fallbacks(current, ours):
    """CURRENT (a QT_ANDROID_FONTS value, "a;b;c") with the families OURS right after its first
    family; a family of OURS already in it moves there (calling it twice changes nothing)."""
    names = [name for name in (current or "").split(";") if name.strip()]
    rest = [name for name in names if name not in ours]
    return ";".join(rest[:1] + list(ours) + rest[1:])


def fallback_environment(environ, ours):
    """[(variable, new value)] for Qt's three Android fallback lists, each from ENVIRON's value
    (or the loader's when unset)."""
    return [(name, with_fallbacks(environ.get(name) or default, ours)) for name, default in FALLBACK_VARIABLES]


# -- what the fonts have ---------------------------------------------------------------------------
def _tables(data):
    if data[:4] == b"ttcf":
        raise ValueError("a font collection (.ttc): one font file is expected")  # no-tr
    if data[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        raise ValueError("not a TrueType/OpenType font")  # no-tr
    count = struct.unpack_from(">H", data, 4)[0]
    tables = {}
    for i in range(count):
        tag, _checksum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        tables[tag] = (offset, length)
    return tables


def _format4(data, sub, points):
    seg2 = struct.unpack_from(">H", data, sub + 6)[0]
    seg = seg2 // 2
    ends = struct.unpack_from(">%dH" % seg, data, sub + 14)
    starts = struct.unpack_from(">%dH" % seg, data, sub + 16 + seg2)
    deltas = struct.unpack_from(">%dh" % seg, data, sub + 16 + 2 * seg2)
    offsets_at = sub + 16 + 3 * seg2
    offsets = struct.unpack_from(">%dH" % seg, data, offsets_at)
    for k in range(seg):
        for code in range(starts[k], ends[k] + 1):
            if code == 0xFFFF:
                continue
            if offsets[k] == 0:
                glyph = (code + deltas[k]) & 0xFFFF
            else:
                at = offsets_at + 2 * k + offsets[k] + 2 * (code - starts[k])
                glyph = struct.unpack_from(">H", data, at)[0]
                if glyph:
                    glyph = (glyph + deltas[k]) & 0xFFFF
            if glyph:
                points.add(code)


def _format12(data, sub, points):
    groups = struct.unpack_from(">I", data, sub + 12)[0]
    for k in range(groups):
        start, end, glyph = struct.unpack_from(">III", data, sub + 16 + 12 * k)
        for code in range(start, end + 1):
            if glyph + (code - start):  # (glyph 0 is the missing-character box)
                points.add(code)


def code_points(path):
    """The set of characters (code points) the font file at PATH draws: its 'cmap' table's Unicode
    subtables (formats 4 and 12). Raises ValueError for a file it cannot read."""
    with open(path, "rb") as handle:
        data = handle.read()
    try:
        tables = _tables(data)
        if b"cmap" not in tables:
            raise ValueError("no cmap table")  # no-tr
        base = tables[b"cmap"][0]
        count = struct.unpack_from(">H", data, base + 2)[0]
        points = set()
        for i in range(count):
            platform, encoding, offset = struct.unpack_from(">HHI", data, base + 4 + 8 * i)
            if not (platform == 0 or (platform == 3 and encoding in (1, 10))):
                continue  # (Unicode subtables only)
            sub = base + offset
            kind = struct.unpack_from(">H", data, sub)[0]
            if kind == 4:
                _format4(data, sub, points)
            elif kind == 12:
                _format12(data, sub, points)
        return points
    except struct.error as exc:
        raise ValueError("a damaged font file: %s" % exc)  # no-tr


# -- what Fission shows ----------------------------------------------------------------------------
def drawn(char):
    """True for a character that is drawn (needs a glyph): not ASCII, not a control or format mark."""
    return ord(char) > 127 and unicodedata.category(char) not in NOT_DRAWN


def _docstrings(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                found.add(id(body[0].value))
    return found


def python_characters(source):
    """The drawn characters of SOURCE's strings (docstrings and comments left out; escapes and
    chr(<number>) included)."""
    tree = ast.parse(source)
    docs = _docstrings(tree)
    chars = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            chars.update(c for c in node.value if drawn(c))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "chr" \
                and len(node.args) == 1 and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, int) and 0 <= node.args[0].value <= 0x10FFFF:
            char = chr(node.args[0].value)
            if drawn(char):
                chars.add(char)
    return chars


def ui_characters(module_root):
    """{character: [files that have it]} for MODULE_ROOT (src/Mod/Fission180): its Python strings
    and its .ui, .qss, .json and .po files, Fission180Tests left out. Paths are relative, with "/"."""
    found = {}
    for folder, dirs, files in os.walk(module_root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_FOLDERS)
        for name in sorted(set(files) - set(SKIP_FILES)):
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, module_root).replace(os.sep, "/")
            if name.endswith(".py"):
                with open(path, "r", encoding="utf-8") as handle:
                    chars = python_characters(handle.read())
            elif name.endswith(DATA_FILES):
                with open(path, "r", encoding="utf-8") as handle:
                    chars = set(c for c in set(handle.read()) if drawn(c))
            else:
                continue
            for char in chars:
                found.setdefault(char, []).append(rel)
    return found


# The letters of whole languages (Hindi; Chinese, Japanese and Korean with their punctuation): Android itself
# has a font for each of them, under a name of its own, so Qt finds it. Fission brings symbols, not alphabets
# (the Chinese one alone is 15 MB). Arabic and Cyrillic letters are in DejaVu Sans.
DEVICE_SCRIPTS = (
    (0x0900, 0x097F), (0x1100, 0x11FF), (0x3000, 0x30FF), (0x3130, 0x318F), (0x3400, 0x4DBF), (0x4E00, 0x9FFF),
    (0xAC00, 0xD7AF), (0xFF00, 0xFFEF),
)


def device_draws(char):
    """True for a letter Android's own fonts draw (DEVICE_SCRIPTS)."""
    return any(first <= ord(char) <= last for first, last in DEVICE_SCRIPTS)


def missing(characters, fonts):
    """The characters of CHARACTERS (an iterable) that no font of FONTS ({name: set of code
    points}) has, sorted; without those the device's own fonts draw (device_draws)."""
    return sorted((c for c in set(characters) if not device_draws(c)
                   and not any(ord(c) in points for points in fonts.values())), key=ord)


def describe(char):
    """'U+232B ⌫ ERASE TO THE LEFT'."""
    return "U+%04X %s %s" % (ord(char), char, unicodedata.name(char, "?"))
