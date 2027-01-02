# SPDX-License-Identifier: LGPL-2.1-or-later
"""The outlines of a text() of a Partdown sketch.

With a font: the letters of the DejaVu font files that come with FreeCAD, on every computer the same. Without one: the
line letters of Fission's drawings, each drawn with a round pen. What is asked of a text is looked at without FreeCAD;
its outlines are made with it (the font files are read by its text tool)."""

import math

from .text import Trouble, unknown
from .values import number
from ..i18n import tr

FILES = {"sans": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf", "serif": "DejaVuSerif.ttf", "mono": "DejaVuSansMono.ttf"}
ALIGN = ("left", "center", "right")
LEAN = math.tan(math.radians(10.0))
LONGEST = 200  # letters
DOT = 0.6  # a line letter's piece no larger than this (of 6 units of height) is a dot
LINE_TOLD = (
    tr("What the letters of a text() without font: look like is not written down. They are made with the line letters of"
    " Fission 180's drawings, so their shape and width can differ; their height and stroke are as written.")
)

_made = {}  # (what of a text shapes its letters) -> (its outlines with capitals 1 high, how wide it is)


def check(shape):
    """Raises Trouble when the text cannot be made; else what is worth telling."""
    string, font = shape["text"], shape.get("font")
    if not string.strip():
        raise Trouble(tr("This text() has no letters."))
    if "\n" in string or len(string) > LONGEST:
        raise Trouble(tr("A text() is one line of {most} letters at most.", most=LONGEST))
    if shape.get("height") is None or number(shape["height"]) <= 0:
        raise Trouble(tr("text() needs height:, larger than 0: how high its capitals are."))
    if shape.get("align") not in (None, *ALIGN):
        raise unknown(tr('Unknown align: of text(): "{word}".'), shape["align"], ALIGN)
    if font is not None:
        if font not in FILES:
            raise unknown(tr('Unknown font: of text(): "{word}".'), font, tuple(FILES))
        if shape.get("stroke") is not None:
            raise Trouble(tr("stroke: is for a text() without font:."))
        return tr("Which font files font: {name} means is not written down. The letters are made with {file}, which comes with "
                  "FreeCAD, so their shape and width can differ a little; their height is as written.", name=font, file=FILES[font])  # fmt: skip
    if shape.get("italic"):
        raise Trouble(tr("italic: is for a text() with a font:."))
    if shape.get("stroke") is None or number(shape["stroke"]) <= 0:
        raise Trouble(tr("text() needs font:, or stroke:, larger than 0: how wide the line of its letters is."))
    _all_there(string, _line_letters())
    return LINE_TOLD


def _line_letters():
    from ..ai import drawing_picture

    return drawing_picture.GLYPHS


def _all_there(string, known):
    missing = [c for c in dict.fromkeys(string) if c != " " and c not in known]
    if any(c.upper() in known for c in missing):
        raise Trouble(tr("Fission 180 has no small letters that are drawn with a line: give this text() a font:, or write it in capitals."))
    if missing:
        raise Trouble(tr("Fission 180 has no line letters for {letters}: give this text() a font:.", letters=" ".join(missing)))


def outlines(shape):
    """[one closed outline, [Line | Arc | Cubic, ...]], in place: counter-clockwise round a letter, clockwise round a
    hole in it."""
    check(shape)
    size, font = number(shape["height"]), shape.get("font")
    pen = None if font else round(number(shape["stroke"]) / size, 9)
    key = shape["text"], font, bool(shape.get("italic")), pen
    if key not in _made:
        if len(_made) > 40:
            _made.clear()
        _made[key] = _from_font(*key[:3]) if font else _from_lines(key[0], pen)
    found, wide = _made[key]
    x, y = (number(c) for c in shape.get("at") or (0.0, 0.0))
    x -= {"center": 0.5, "right": 1.0}.get(shape.get("align"), 0.0) * wide * size
    return [[_put(piece, size, x, y) for piece in outline] for outline in found]


def chain(shape):
    return [piece for outline in outlines(shape) for piece in outline]


def _put(piece, size, x, y, lean=0.0):
    """A piece of an outline `size` times as large, leant to the right, moved by (x, y). (An arc is never leant.)"""
    from .shapes import Arc, Cubic, Line

    def at(p):
        return (p[0] + lean * p[1]) * size + x, p[1] * size + y

    if isinstance(piece, Line):
        return Line(at(piece.a), at(piece.b))
    if isinstance(piece, Arc):
        return Arc(at(piece.c), at(piece.a), at(piece.b), piece.sweep)
    return Cubic(*(at(p) for p in piece.poles))


# ---- with FreeCAD


def _from_font(string, font, italic):
    try:
        from .. import fonts, text, text_core
    except ImportError as exc:
        raise Trouble(tr("The letters of a text() can only be made in FreeCAD.")) from exc
    info = fonts.read_info(_file(FILES[font]))
    missing = [c for c in dict.fromkeys(string) if not c.isspace() and not info.has_char(c)]
    if missing:
        raise Trouble(tr("{file} has no letter {letters}.", file=FILES[font], letters=" ".join(missing)))
    glyphs = text.font_glyphs(info)
    capital = max(v.Y for face in glyphs.get("H").faces for v in face.Vertexes)
    pens, wide = text_core.line_pens(string, info)
    unit = text.CACHE_EM / info.units_per_em / capital
    placed = []
    for char, pen in pens:
        faces = glyphs.get(char).faces
        if not faces and not char.isspace():
            raise Trouble(tr("The letter {letter} of {file} cannot be read.", letter=char, file=FILES[font]))
        for face in faces:
            rows = [_pieces(wire) for wire in face.Wires]
            placed.append([[_put(p, 1.0 / capital, pen * unit, 0.0, LEAN if italic else 0.0) for p in row] for row in rows])
    return _apart(placed), wide * unit


def _file(name):
    import os

    from .. import text

    for path in text.freecad_font_files():
        found = os.path.join(os.path.dirname(path), name)
        if os.path.isfile(found):
            return found
    raise Trouble(tr("The font file {name}, which should come with FreeCAD, is not there.", name=name))


def _from_lines(string, pen):
    try:
        import Part  # noqa: F401
    except ImportError as exc:
        raise Trouble(tr("The letters of a text() can only be made in FreeCAD.")) from exc
    from .. import merge_faces
    from ..ai import drawing_picture

    placed, unit = [], 1.0 / 6.0
    for i, char in enumerate(string):
        strokes = []
        for row in [] if char == " " else drawing_picture.GLYPHS[char]:
            xs, ys = [p[0] for p in row], [p[1] for p in row]
            if max(xs) - min(xs) <= DOT + 1e-9 and max(ys) - min(ys) <= DOT + 1e-9:
                row = [((max(xs) + min(xs)) / 2.0, min(ys))]
            left = i * drawing_picture.ADVANCE
            row = [((left + x * drawing_picture.GLYPH_WIDTH) * unit, y * unit) for x, y in row]
            strokes += [_drawn(a, b, pen / 2.0) for a, b in zip(row, row[1:])] or [_drawn(row[0], row[0], pen / 2.0)]
        if strokes:
            whole = merge_faces.splitter(strokes[0].fuse(strokes[1:])) if len(strokes) > 1 else strokes[0]
            placed += [[_pieces(wire) for wire in face.Wires] for face in whole.Faces]
    wide = ((len(string) - 1) * drawing_picture.ADVANCE + 4.0 * drawing_picture.GLYPH_WIDTH) * unit
    return _apart(placed), wide


def _drawn(a, b, half):
    """What a round pen draws from a to b, as a face."""
    import FreeCAD as App
    import Part

    up, a, b = App.Vector(0, 0, 1), App.Vector(*a, 0), App.Vector(*b, 0)
    if a.distanceToPoint(b) < 1e-9:
        return Part.Face(Part.Wire([Part.Circle(a, up, half).toShape()]))
    along = (b - a).normalize() * half
    side = App.Vector(-along.y, along.x, 0)
    return Part.Face(Part.Wire([
        Part.LineSegment(a - side, b - side).toShape(), Part.ArcOfCircle(b - side, b + along, b + side).toShape(),
        Part.LineSegment(b + side, a + side).toShape(), Part.ArcOfCircle(a + side, a - along, a - side).toShape(),
    ]))  # fmt: skip


def _pieces(wire):
    """The pieces of a wire of OpenCASCADE's, each beginning where the last one ends."""
    from .. import text

    out = []
    for curve in text._wire_geometry(wire):
        out.append(_read(curve))
    rows, first = [out.pop(0)], None
    if out:  # (which way the first piece runs shows where the second one goes on)
        first = rows[0][-1].b
        ends = out[0][0].a, out[0][-1].b
        if min(math.dist(first, e) for e in ends) > min(math.dist(rows[0][0].a, e) for e in ends):
            rows[0] = _back(rows[0])
    for row in out:
        end = rows[-1][-1].b
        rows.append(_back(row) if math.dist(end, row[-1].b) < math.dist(end, row[0].a) else row)
    pieces = [piece for row in rows for piece in row]
    if any(math.dist(p.b, q.a) > 1e-6 for p, q in zip(pieces, pieces[1:] + pieces[:1])):
        raise Trouble(tr("The outline of a letter is not closed."))
    return pieces


def _back(row):
    from .strokes import turned

    return [turned(piece) for piece in reversed(row)]


def _read(curve):
    """[pieces] of one curve of a sketch's kind."""
    from .shapes import Arc, Cubic, Line

    kind, flat = type(curve).__name__, lambda p: (p.x, p.y)
    if kind == "LineSegment":
        return [Line(flat(curve.StartPoint), flat(curve.EndPoint))]
    if kind == "Circle":
        c, r = flat(curve.Center), curve.Radius
        ends = (c[0] + r, c[1]), (c[0] - r, c[1])
        return [Arc(c, ends[0], ends[1], math.pi), Arc(c, ends[1], ends[0], math.pi)]
    if kind == "ArcOfCircle":
        turn = (curve.LastParameter - curve.FirstParameter) * (1.0 if curve.Axis.z > 0 else -1.0)
        return [Arc(flat(curve.Center), flat(curve.StartPoint), flat(curve.EndPoint), turn)]
    out = []
    for part in curve.toBezier():
        poles = [flat(p) for p in part.getPoles()]
        while len(poles) < 4:  # (the same curve with one more pole)
            n = len(poles)
            poles = [poles[0]] + [tuple((k * poles[k - 1][c] + (n - k) * poles[k][c]) / n for c in (0, 1))
                                  for k in range(1, n)] + [poles[-1]]  # fmt: skip
        if len(poles) > 4 or part.isRational():
            raise Trouble(tr("A letter has a curve that cannot be drawn."))
        out.append(Cubic(*poles))
    return out


def _apart(placed):
    """The outlines of all letters ([[outline, ...] of each face]); where two letters touch they become one."""
    import Part

    from .. import text
    from .outlines import curves_of

    faces = []
    for rows in placed:
        wires = [Part.Wire([curve.toShape() for curve in curves_of(row)]) for row in rows]
        made = text.make_faces(wires)
        if len(made) != 1:
            raise Trouble(tr("The outline of a letter cannot be filled."))
        faces += made
    whole = text._merge_overlaps(faces)
    if len(whole) != len(faces):
        placed = [[_pieces(wire) for wire in face.Wires] for face in whole]
    out = []
    for rows in placed:
        sizes = [_size(row) for row in rows]
        outer = max(range(len(rows)), key=lambda i: abs(sizes[i]))
        out += [row if (sizes[i] > 0) == (i == outer) else _back(row) for i, row in enumerate(rows)]
    return out


def _size(row):
    """The area inside an outline, below 0 when it runs clockwise."""
    points = [piece.at(k / 8.0) for piece in row for k in range(8)]
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
