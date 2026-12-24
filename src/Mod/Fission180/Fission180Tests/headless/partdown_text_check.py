# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's text() in FreeCAD without a window: every letter against FreeCAD's own faces of it, letters drawn with a
line against that line, and texts after a changed parameter or text. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown text done <n>"."""

import math
import traceback

import FreeCAD as App
import Part

from . import partdown_follow_check as follow_check
from .partdown_build_check import built, solid
from .partdown_follow_check import follows, new_text, say, text_of

LATIN = "".join(chr(c) for c in list(range(33, 127)) + list(range(161, 383)) if c != 173)
CYRILLIC = "".join(chr(c) for c in range(0x410, 0x460))


def every_letter():
    """The outlines enclose what FreeCAD fills, holes left out, and capitals are as high as asked."""
    from fission180 import fonts, text
    from fission180.partdown import letters

    for font, tried in (("sans", LATIN), ("bold", LATIN), ("serif", CYRILLIC), ("mono", CYRILLIC)):
        glyphs, wrong = text.font_glyphs(fonts.read_info(letters._file(letters.FILES[font]))), []
        high = max(v.Y for v in glyphs.get("H").faces[0].Vertexes)
        for char in tried:
            rows = letters.outlines({"text": char, "font": font, "height": 7.0})
            faces = glyphs.get(char).faces
            whole = faces[0].multiFuse(faces[1:]) if len(faces) > 1 else faces[0]
            want = whole.Area * (7.0 / high) ** 2
            got = sum(_exact(row) for row in rows)
            if abs(got - want) > 1e-6 * want or not all(f.isValid() for f in faces):
                wrong.append((char, got, want))
        say(not wrong, "font: %s, %d letters: %s" % (font, len(tried), wrong[:5]))


def _exact(row):
    """The area in an outline of lines and cubics (Green's theorem, three points of Gauss on each: exact)."""
    out = 0.0
    for piece in row:
        poles = getattr(piece, "poles", None)
        if poles is None:
            poles = [tuple(p + (q - p) * k / 3.0 for p, q in zip(piece.a, piece.b)) for k in range(4)]
        for t, w in ((0.5 - math.sqrt(0.15), 5 / 18), (0.5, 8 / 18), (0.5 + math.sqrt(0.15), 5 / 18)):
            s = 1 - t
            x, y = (s**3 * a + 3 * s * s * t * b + 3 * s * t * t * c + t**3 * d for a, b, c, d in zip(*poles))
            dx, dy = (3 * (s * s * (b - a) + 2 * s * t * (c - b) + t * t * (d - c)) for a, b, c, d in zip(*poles))
            out += w * (x * dy - y * dx) / 2.0
    return out


def placed():
    """Where a text stands: on `at`, its capitals `height` high, and the sides that align: means."""
    for what, more, at in (("begins", "", 3.0), ("ends", ", align: right", -1.0), ("lies round", ", align: center", None)):
        doc, made = built({"a.part": text_of('a = text("HIH", height: 6, font: sans, at: [3, 2]%s)' % more)})
        box = solid(made).optimalBoundingBox(False)
        side = {3.0: box.XMin, -1.0: box.XMax, None: box.Center.x}[at]
        # (the letters keep a little space beside them: less than a fifth of their height)
        say(abs(box.YMin - 2) < 1e-6 and abs(box.YLength - 6) < 1e-6 and abs(side - 3) < (1.2 if at else 1e-6),
            "a text %s at its point: x %.4f, y %.4f to %.4f" % (what, side, box.YMin, box.YMax))  # fmt: skip
        App.closeDocument(doc.Name)


def lines():
    """A letter drawn with a line: all that lies within half the stroke of its line."""
    from fission180.ai import drawing_picture

    for char in "AR8":
        doc, made = built({"a.part": text_of('a = text("%s", height: 12, stroke: 1.5)' % char)})
        got = solid(made)
        rows = [[App.Vector(x * drawing_picture.GLYPH_WIDTH * 2, y * 2, 0) for x, y in row] for row in drawing_picture.GLYPHS[char]]
        line = Part.makeCompound([Part.makePolygon(row) for row in rows])
        wrong, box = 0, got.BoundBox
        for i in range(24):
            for j in range(36):
                spot = App.Vector(box.XMin + box.XLength * (i + 0.5) / 24, box.YMin + box.YLength * (j + 0.5) / 36, 2.5)
                far = Part.Vertex(spot.x, spot.y, 0).distToShape(line)[0]
                wrong += abs(far - 0.75) > 1e-4 and got.isInside(spot, 1e-6, True) != (far < 0.75)
        say(not wrong and got.isValid() and made.findings == [], "a line letter %s: %d places wrong" % (char, wrong))
        App.closeDocument(doc.Name)


def following():
    follows("a text, its height", 'a = text("Boa8", height: p, font: sans)', 6, 9, back=True)
    follows("a text, its place", 'a = text("Rg", height: 8, font: serif, at: [p, 2], align: center)', 3, 11)
    follows("a text that leans", 'a = text("Öl", height: p, font: bold, italic: true)', 6, 8)
    follows("a text cut out of a plate", 'b = text("O8", height: p, font: mono, align: center)\nwhole = rect(40, 24) - b', 9, 7)
    follows("a text with letters that touch", 'a = text("LTA", height: 10, stroke: p)', 1, 3.2)
    follows("a turned text", 'a = turn(text("Be", height: 10, font: sans), t)', 0, 25, "t")
    follows("a mirrored text", 'b = text("Pa", height: p, font: sans, at: [2, 0])\na = mirror(b, across: y)', 9, 11)
    follows("a text made bolder", 'b = text("Hi", height: 10, font: sans)\na = offset(b, p)', 0.2, 0.35)
    new_text((
        ("a text", 'a = text("Boa", height: 8, font: sans)', "Boa", "Boat 2"),
        ("a text with another letter", 'a = text("BOB", height: 8, font: sans)', '"BOB"', '"BoB"'),
        ("a text in another font", 'a = text("Boa", height: 8, font: sans)', "font: sans", "font: serif"),
        ("a text, its height", 'a = text("Boa", height: 8, font: sans)', "height: 8", "height: 5"),
    ))  # fmt: skip


def main():
    for check in (every_letter, placed, lines, following):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown text done %d" % follow_check._checks["n"], flush=True)
