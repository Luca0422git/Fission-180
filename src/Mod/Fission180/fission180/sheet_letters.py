# SPDX-License-Identifier: LGPL-2.1-or-later
"""The letters of a drawing's text that osifont does not have: Chinese, Japanese, Korean, Hindi, Arabic.

osifont, the lettering of a sheet, has Latin, Greek and Cyrillic letters. In the window Qt takes the others from a font
of this computer; a PDF made without the window, and the picture an AI gets, had boxes. Here Qt sets such a text too
(joined, from right to left, vowels where they belong) and gives the outlines of its letters:

    shape(text)        a Shape: its width and its letters, or None when this computer has no font for it
    lacking(texts)     the texts no font here has the letters of
    ready(texts)       before the window prints: the fonts we bring (Hindi, Arabic) where this computer has none

What a letter is here is what stays together when it is copied: a syllable of Hindi, a letter of Arabic with its signs.
Everything is in thousandths of the font's size, y up. Which fonts: language_fonts.py. The letters become a font of the
PDF with just these outlines in it: drawing_pdf_font.DrawnLetters."""

import itertools
from collections import namedtuple

from . import language_fonts, log

EM = 1000
# letters: [Letter] as they stand from left to right; rtl: read from the right
Shape = namedtuple("Shape", "width letters rtl")
# text: what it says; wide: to the next one; path: (("m" | "l", x, y) | ("c", x1, y1, x2, y2, x, y)) ...
Letter = namedtuple("Letter", "text wide path")
_kept = {}  # (text, the window's language) -> Shape or None
MOST = 4000


def _window():
    from . import i18n

    try:
        return i18n.language()
    except Exception:
        return "en"


def fonts_for(text):
    """(a QFont with osifont first and then the fonts of the text's own scripts, one without osifont: it has about
    150 Japanese and Chinese letters, smaller and thinner, which stood between the others)."""
    import os

    from .compat import QtGui, running_qt
    from .drawing_core import FONT

    if not isinstance(running_qt(), QtGui.QGuiApplication):
        raise RuntimeError("Qt runs without its fonts")  # no-tr
    if not QtGui.QFontDatabase.hasFamily(FONT):
        from . import drawing_pdf_export

        path = drawing_pdf_export.font_path()
        if os.path.isfile(path):
            QtGui.QFontDatabase.addApplicationFont(path)
    names = []
    for code in language_fonts.codes_of(text, _window()):
        names += [n for n in language_fonts.families(code) if n not in names]
    fonts = []
    for some in ([FONT] + names, names or [FONT]):
        font = QtGui.QFont()
        font.setFamilies(some)
        font.setPixelSize(EM)
        font.setHintingPreference(QtGui.QFont.PreferNoHinting)
        fonts.append(font)
    return fonts


def shape(text):
    """The text set by Qt in the fonts of its scripts, or None (no font here has all its letters)."""
    text = str(text)
    key = (text, _window())
    if key not in _kept:
        if len(_kept) > MOST:
            _kept.clear()
        try:
            _kept[key] = _set(text)
        except Exception as exc:
            log("letters of %r: %s" % (text[:40], exc))
            _kept[key] = None
    return _kept[key]


def _set(text):
    from .compat import QtCore, QtGui

    sheets, own = fonts_for(text)
    layout = QtGui.QTextLayout(text, sheets)
    layout.setFormats(_ranges(text, own))
    option = QtGui.QTextOption()
    option.setWrapMode(QtGui.QTextOption.NoWrap)
    option.setTextDirection(QtCore.Qt.LayoutDirectionAuto)
    layout.setTextOption(option)
    layout.beginLayout()
    layout.createLine()
    layout.endLayout()
    whole = _glyphs(layout.glyphRuns())
    if not whole:
        return None
    units = text.encode("utf-16-le")  # (Qt counts in these)
    groups = []  # [the places of its letters, its glyphs]
    for place in range(len(units) // 2):
        # (asked letter by letter: where a glyph's text begins is wrong in Qt 6.8 for Arabic in two fonts, and
        # osifont has its spaces)
        mine = _glyphs(layout.glyphRuns(place, 1)) or {}
        same = next((g for g in reversed(groups[-4:]) if g[1].keys() & mine.keys()), None)
        if same is None and not mine and groups:
            same = groups[-1]  # (a sign without a look of its own)
        if same is None:
            groups.append(([place], mine))
        else:
            same[0].append(place)
            same[1].update(mine)
    if set(whole) - {spot for _places, mine in groups for spot in mine}:
        return None  # (a letter would be missing: never seen)
    base = layout.lineAt(0).ascent()
    placed = []
    for places, mine in groups:
        if mine:
            said = b"".join(units[2 * i : 2 * i + 2] for i in places).decode("utf-16-le", "replace")
            placed.append((min(x for x, _y, _g in mine), max(x + one[0] for (x, _y, _g), one in mine.items()), said, mine))
    placed.sort(key=lambda one: one[:2])
    letters = []
    for i, (left, right, said, mine) in enumerate(placed):
        after = placed[i + 1][0] if i + 1 < len(placed) else right
        path = []
        for (x, y, glyph), (_step, raw) in mine.items():
            path += _path(raw.pathForGlyph(glyph), x - left, y - base)
        letters.append(Letter(said, round(after - left, 1), tuple(path)))
    return Shape(sum(one.wide for one in letters), letters, text_is_rtl(text))


def _ranges(text, font):
    """Where the text's Chinese, Arabic... letters are, as formats with `font`."""
    from .compat import QtGui
    from .drawing_core import foreign

    out, at = [], 0
    for strange, some in itertools.groupby(text, foreign):
        size = len("".join(some).encode("utf-16-le")) // 2
        if strange:
            one = QtGui.QTextLayout.FormatRange()
            one.start, one.length = at, size
            one.format.setFont(font)
            out.append(one)
        at += size
    return out


def _glyphs(runs):
    """{(x, y, glyph): (its advance, its font)}, or None when one is a box."""
    out = {}
    for run in runs:
        if language_fonts.boxes(run):
            return None
        raw, numbers = run.rawFont(), list(run.glyphIndexes())
        for glyph, at, step in zip(numbers, run.positions(), raw.advancesForGlyphIndexes(numbers)):
            out[(round(at.x(), 2), round(at.y(), 2), glyph)] = (step.x(), raw)
    return out


def _path(path, dx, dy):
    """A QPainterPath (y down) moved by dx, dy, as the letters' own steps (y up)."""
    out, i = [], 0
    while i < path.elementCount():
        one = path.elementAt(i)
        kind = getattr(one.type, "value", one.type)
        if kind == 2:  # (a curve: this and the two after it)
            spots = [path.elementAt(i + k) for k in range(3)]
            i += 3
        else:
            spots = [one]
            i += 1
        flat = []
        for spot in spots:
            flat += [round(spot.x + dx, 1), round(-(spot.y + dy), 1)]
        out.append(("mlc"[kind], *flat))
    return out


def text_is_rtl(text):
    """Arabic (or Hebrew) is in it: what reads such a PDF turns each of its words round by itself."""
    return any(0x0590 <= ord(c) < 0x0900 or 0xFB1D <= ord(c) < 0xFE00 or 0xFE70 <= ord(c) < 0xFEFF for c in text)


def rings(letter, steps=4):
    """A letter's outlines as closed polygons, its curves in `steps` pieces (for a picture)."""
    found = []
    for step in letter.path:
        if step[0] == "m":
            found.append([step[1:]])
        elif step[0] == "l":
            found[-1].append(step[1:])
        else:
            (ax, ay), (bx, by, cx, cy, dx, dy) = found[-1][-1], step[1:]
            for k in range(1, steps + 1):
                t = k / float(steps)
                u = 1.0 - t
                a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
                found[-1].append((a * ax + b * bx + c * cx + d * dx, a * ay + b * by + c * cy + d * dy))
    return [ring for ring in found if len(ring) > 2]


def lacking(texts):
    """Of these texts the ones with a letter no font of this computer has."""
    return [t for t in dict.fromkeys(str(t) for t in texts) if language_fonts.codes_of(t) and shape(t) is None]


def package(texts):
    """The Linux package with a font for the first of them ("" for none)."""
    codes = language_fonts.codes_of(str(texts[0]), _window()) if texts else []
    return language_fonts.PACKAGES.get(codes[0], "") if codes else ""


def ready(texts):
    """Before the window prints these texts of a sheet: where this computer has no font for Hindi or Arabic, ours."""
    _behind(c for t in texts for c in language_fonts.codes_of(str(t), _window()))


def start():
    """The same for both, before the window draws its first sheet: Qt keeps the squares it drew once, and a note was
    never without them again in that session."""
    _behind(("hi", "ar"))


def _behind(codes):
    try:
        for code in dict.fromkeys(codes):
            language_fonts.behind_sheet(code)
    except Exception as exc:
        log("fonts of the sheet: %s" % exc)
