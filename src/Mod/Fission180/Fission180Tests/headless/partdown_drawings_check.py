# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's import() of an SVG or a DXF in a sketch, in FreeCAD without a window: against solids made with OpenCASCADE
itself, against FreeCAD's own reader of SVGs, and after a changed parameter or file. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown drawings done <n>"."""

import math
import os
import random
import tempfile
import traceback

import FreeCAD as App
import Part

from . import partdown_follow_check as follow_check
from .partdown_build_check import built, solid
from .partdown_follow_check import follows, new_text, say, text_of
from .partdown_shapes_check import apart

V, UP = App.Vector, App.Vector(0, 0, 5)
SVG = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" %s>%s</svg>'
SHEET = 'width="60mm" height="40mm" viewBox="0 0 60 40"'


def poly(*points):
    points = [V(x, y, 0) for x, y in points]
    return Part.Face(Part.makePolygon(points + points[:1]))


def rect(x, y, w, h):
    return poly((x, y), (x + w, y), (x + w, y + h), (x, y + h))


def disc(x, y, r):
    return Part.Face(Part.Wire([Part.Circle(V(x, y, 0), V(0, 0, 1), r).toShape()]))


def flipped(face, high=40.0):
    """A face that was made with y downwards, as an SVG says it."""
    return face.mirror(V(0, high / 2.0, 0), V(0, 1, 0))


def same(what, files, line, wanted, notes=()):
    """The extruded import is the extruded face; its note says all of `notes`."""
    from fission180.partdown import plan

    source = dict(files, **{"a.part": text_of(line)})
    told = " ".join(f["reason"] for f in plan.make({"files": source, "main": "a.part", "left_out": []})["findings"])
    doc, made = built(source)
    try:
        if any(f["level"] != "note" for f in made.findings):
            return say(False, "%s: %s" % (what, made.findings))
        got, want = solid(made), wanted.extrude(UP)
        left, silent = apart(got, want, random.Random(5)), [n for n in notes if n not in told]
        return say(left < 1e-4 and got.isValid() and not silent,
                   "%s: %.4f mm3 for %.4f, %.1e off %s" % (what, got.Volume, want.Volume, left, [silent, told] if silent else ""))  # fmt: skip
    finally:
        App.closeDocument(doc.Name)


def painted():
    """Filled shapes over each other."""
    behind = '<rect x="5" y="5" width="30" height="20"/><circle cx="35" cy="20" r="10" fill="#d22"/>'
    a, b, c = rect(5, 5, 30, 20), disc(35, 20, 10), disc(28, 18, 4)
    more = '<circle cx="28" cy="18" r="4" fill="white"/><rect x="27" y="10" width="2" height="16" fill="blue"/>'
    bar = rect(27, 10, 2, 16)
    logo = {"l.svg": SVG % (SHEET, behind + more)}
    whole = a.fuse(b).cut(c).fuse(bar)
    notes = ("3 filled shapes", "1 white", "#dd2222", "#0000ff")
    same("shapes, a white one and one on it", logo, 'a = import("l.svg")', flipped(whole), notes)
    same("what shows of one color", logo, 'a = import("l.svg", color: "#dd2222")', flipped(b.cut(c).cut(bar)))
    same("what shows of a covered one", logo, 'a = import("l.svg", color: "black")', flipped(a.cut(b).cut(c).cut(bar)))
    star = [(20 + 15 * math.sin(4 * math.pi * k / 5), 20 - 15 * math.cos(4 * math.pi * k / 5)) for k in range(5)]
    drawn = '<path %%s d="M%sz"/>' % " L".join("%.12f %.12f" % p for p in star)
    inner = [p for i in range(5) for p in [_cross(star[i], star[(i + 1) % 5], star[(i + 2) % 5], star[(i + 3) % 5])]]
    middle = poly(*sorted(inner, key=lambda p: math.atan2(p[1] - 20, p[0] - 20)))
    tips = [poly(p, *sorted(inner, key=lambda q: math.dist(p, q))[:2]) for p in star]
    full = tips[0].fuse(tips[1:] + [middle])
    same("a star that crosses itself", {"l.svg": SVG % (SHEET, drawn % "")}, 'a = import("l.svg")', flipped(full))
    odd = {"l.svg": SVG % (SHEET, drawn % 'fill-rule="evenodd"')}
    same("the same, filled by the other rule", odd, 'a = import("l.svg")', flipped(tips[0].fuse(tips[1:])))
    beside = '<path d="M5 5h10v10h-10z M15 5h10v10h-10z"/><path fill="red" d="M25 5h10v10h-10zM35 15h5v5h-5z"/>'
    row = rect(5, 5, 30, 10).fuse(rect(35, 15, 5, 5))
    same("shapes side by side", {"l.svg": SVG % (SHEET, beside)}, 'a = import("l.svg")', flipped(row))


def _cross(a, b, c, d):
    k = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / (
        (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
    )
    return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k


def _less(whole, face):
    try:
        left = whole.cut(face)
        return left if left.Faces else None
    except ValueError:  # (FreeCAD, of a shell that is covered from end to end: "Null shape")
        return None


def at_random():
    """Shapes on a coarse grid in a few colors: many of their edges lie on each other."""
    from fission180.partdown import drawings, plan, shapes

    pick, wrong, tried = random.Random(11), [], 0
    for seed in range(30):
        drawn, layers = [], []
        for _k in range(pick.randint(2, 9)):
            x, y = pick.randint(0, 7) * 5, pick.randint(0, 5) * 5
            w, h, color = pick.randint(1, 4) * 5, pick.randint(1, 3) * 5, pick.choice(("white", "red", "red", "blue", "blue"))
            if pick.random() < 0.3:
                drawn.append('<circle cx="%d" cy="%d" r="%g" fill="%s"/>' % (x + 5, y + 5, h / 2 + 2.5, color))
                layers.append((color, disc(x + 5, y + 5, h / 2 + 2.5)))
            elif pick.random() < 0.3:
                drawn.append('<path d="M%d %dh%dv%dz" fill="%s"/>' % (x, y, w, h, color))
                layers.append((color, poly((x, y), (x + w, y), (x + w, y + h))))
            else:
                drawn.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s"/>' % (x, y, w, h, color))
                layers.append((color, rect(x, y, w, h)))
        for asked, takes in (("", ("red", "blue")), (', color: "red"', ("red",))):
            whole = None
            for color, face in layers:
                if color in takes:
                    whole = face if whole is None else whole.fuse(face)
                elif whole is not None:
                    whole = _less(whole, face)
            if whole is None or whole.Area < 1e-6:
                continue
            tried += 1
            source = {"l.svg": SVG % (SHEET, "".join(drawn)), "a.part": text_of('a = import("l.svg"%s)' % asked)}
            step = plan.make({"files": source, "main": "a.part", "left_out": []})["parts"][0]["steps"][0]
            try:
                rows = drawings.outlines(step["shapes"][0])
                area = shapes.area_of(step)
                spots = [(pick.uniform(0, 60), pick.uniform(0, 40)) for _k in range(60)]
                other = [p for p in spots if area.inside(*p) != whole.isInside(V(p[0], 40 - p[1], 0), 1e-9, True)]
                mine = sum(drawings.drawn.size(row) for row in rows)
                if abs(mine - whole.Area) > 1e-5 or other:
                    wrong.append((seed, asked, mine, whole.Area, other[:2]))
            except Exception as exc:
                wrong.append((seed, asked, repr(exc)))
    say(not wrong and tried > 30, "%d drawings at random: %s" % (tried, wrong[:3]))


PATHS = (
    ("curves", "M10 10c5 -8 12 -8 15 0s10 8 15 0q5 -10 10 0t5 5V30H10Z"),
    ("arcs", "M10 20a5 5 0 0140 0v10a20 8 20 1 1-40 0zM20 25a3 6 -30 1 0 8 2z"),
    ("lines", "m10 10 20 0 5 10-5 10h-20v-5l3-5z"),
)
MOVED = '<g transform="translate(3 2) rotate(20 20 20)"><g transform="matrix(.8 .1 -.2 .7 6 4)"><path d="%s"/></g></g>'
PARTS = (
    '<defs><symbol id="s" viewBox="0 0 10 10" fill="none"><rect x="1" y="1" width="8" height="8" rx="2"/></symbol></defs>'
    '<use xlink:href="#s" x="10" y="5" width="30" height="20"/><ellipse cx="45" cy="30" rx="9" ry="4"/>'
    '<polygon points="2,30 12,30 7,38"/><polyline points="20,30 30,30 25,38"/>'
)


def as_freecad_reads_it():
    """Each curve lies where FreeCAD's reader of SVGs draws it."""
    from fission180 import insert
    from fission180.partdown import svg_shapes

    drawn = [(name, SVG % (SHEET, '<path d="%s"/>' % d)) for name, d in PATHS]
    drawn += [("moved " + name, SVG % (SHEET, MOVED % d)) for name, d in PATHS]
    drawn += [("used parts", SVG % (SHEET, PARTS)), ("another size", SVG % ('width="3in" height="50mm" viewBox="-5 -5 70 50"', PARTS))]
    for name, text in drawn:
        path = os.path.join(tempfile.mkdtemp(), "a.svg")
        with open(path, "w", encoding="utf-8") as out:
            out.write(text)
        edges = Part.makeCompound([edge for _layer, found in insert.read_curves(path) for edge in found])
        rows = [row for shape in svg_shapes.read(text.encode("utf-8")).shapes for row, _closed in shape.rows]
        spots = [piece.at(t) for row in rows for piece in row for t in (0.0, 0.3, 0.6)]
        box = edges.optimalBoundingBox(False)  # (where it puts the page is another matter)
        x0, y0, _x1, _y1 = svg_shapes.drawn.bounds(rows)
        far = max(Part.Vertex(x + box.XMin - x0, y + box.YMin - y0, 0).distToShape(edges)[0] for x, y in spots)
        long = sum(e.Length for e in edges.Edges)
        mine = sum(math.dist(p.at(k / 50), p.at((k + 1) / 50)) for row in rows for p in row for k in range(50))
        say(far < 2e-3 and abs(long - mine) < 2e-3 * long, "%s: %.1e off, %.3f mm long for %.3f" % (name, far, mine, long))
        os.remove(path)


def colors():
    from PySide import QtGui

    from fission180.partdown import svg_colors

    wrong = [n for n, value in svg_colors.NAMES.items() if n != "rebeccapurple" and QtGui.QColor(n).name() != value]
    say(not wrong and len(svg_colors.NAMES) == 148, "%d colors have the values that Qt has: %s" % (len(svg_colors.NAMES), wrong))


def pairs(*rows):
    return "".join("%s\n%s\n" % (code, value) for row in rows for code, value in zip(row[::2], row[1::2]))


def dxf(entities, unit=4, tables="", blocks=""):
    parts = [("HEADER", pairs((9, "$ACADVER", 1, "AC1015"), (9, "$INSUNITS", 70, unit)) if unit is not None else "")]
    parts += [("TABLES", tables), ("BLOCKS", blocks), ("ENTITIES", entities)]
    return "".join("0\nSECTION\n2\n%s\n%s0\nENDSEC\n" % part for part in parts) + "0\nEOF\n"


def line(x0, y0, x1, y1, layer="0", *more):
    return (0, "LINE", 8, layer, *more, 10, x0, 20, y0, 11, x1, 21, y1)


def plates():
    """Lines, arcs, circles, polylines, ellipses and splines of a DXF."""
    table = pairs((0, "LTYPE", 2, "Gaps", 70, 0, 73, 2, 40, 3.0, 49, 2.0, 49, -1.0), (0, "LAYER", 2, "Cut", 70, 0, 62, 7, 6, "CONTINUOUS"),
                  (0, "LAYER", 2, "Fold", 70, 0, 62, 1, 6, "Gaps"), (0, "LAYER", 2, "Off", 70, 0, 62, -3, 6, "CONTINUOUS"))  # fmt: skip
    rim = [line(0, 0, 40, 0, "Cut"), line(40, 20, 0, 20, "Cut"), line(0, 0, 0, 20, "Cut")]
    entities = pairs(
        *rim, (0, "ARC", 8, "Cut", 10, 40, 20, 10, 40, 10, 50, 270, 51, 90),
        (0, "CIRCLE", 8, "Cut", 10, 10, 20, 10, 40, 3),
        (0, "LWPOLYLINE", 8, "Cut", 90, 4, 70, 1, 10, 20, 20, 5, 10, 30, 20, 5, 42, 1, 10, 30, 20, 15, 10, 20, 20, 15, 42, 1),
        line(0, 10, 50, 10, "Fold"), line(0, 5, 3, 5, "Cut", 6, "GAPS"), line(1, 1, 60, 1, "Off"), line(10, 30, 20, 30, "Cut"),
        (0, "TEXT", 8, "Cut", 10, 0, 20, 0, 40, 3, 1, "PLATE"), (0, "POINT", 8, "Cut", 10, 0, 20, 0),
        (0, "CIRCLE", 8, "Marks", 10, 30, 20, 40, 40, 5),
    )  # fmt: skip
    plate = rect(0, 0, 40, 20).fuse(disc(40, 10, 10)).cut(disc(10, 10, 3)).cut(rect(20, 5, 10, 10)).cut([disc(20, 10, 5), disc(30, 10, 5)])
    notes = ("1 text", "2 lines with gaps", "1 hidden", "1 line that is not closed", "Cut", "Marks", "POINT")
    files = {"p.dxf": dxf(entities, 4, table)}
    same("a plate of lines and arcs", files, 'a = import("p.dxf", layer: "Cut")', plate, notes)
    same("all layers of it", files, 'a = import("p.dxf")', plate.fuse(disc(30, 40, 5)))
    inches = {"p.dxf": dxf(entities, 1, table)}
    same("in inches", inches, 'a = import("p.dxf", layer: "cut", scale: 1 / 25.4)', plate)
    same("its width, its middle", inches, 'a = import("p.dxf", layer: "Cut", width: 100, at: [5, 6])',
         _placed(plate, 2.0, 5 - 50, 6 - 20))  # fmt: skip
    knots = [0, 0, 0, 0, 1, 2, 3, 3, 3, 3]
    poles = [(0, 0), (4, 8), (10, 9), (16, 7), (20, 2), (24, 0)]
    spline = [(0, "SPLINE", 8, "0", 70, 8, 71, 3, 72, 10, 73, 6, *[v for k in knots for v in (40, k)],
               *[v for p in poles for v in (10, p[0], 20, p[1], 30, 0)])]  # fmt: skip
    curve = Part.BSplineCurve()
    curve.buildFromPolesMultsKnots([V(x, y, 0) for x, y in poles], [4, 1, 1, 4], [0, 1, 2, 3], False, 3)
    half = Part.ArcOfEllipse(Part.Ellipse(V(24, 0, 0), V(12, 5, 0), V(12, 0, 0)), math.pi, 2 * math.pi)
    face = Part.Face(Part.Wire(Part.sortEdges([curve.toShape(), half.toShape()])[0]))
    face.validate()
    entities = pairs(*spline, (0, "ELLIPSE", 8, "0", 10, 12, 20, 0, 11, 12, 21, 0, 40, 5 / 12, 41, math.pi, 42, 2 * math.pi))
    same("a spline and half an ellipse", {"p.dxf": dxf(entities)}, 'a = import("p.dxf")', face)
    block = pairs((0, "BLOCK", 2, "HOLE", 10, 0, 20, 0), (0, "CIRCLE", 8, "0", 10, 0, 20, 0, 40, 2), (0, "ENDBLK"))
    entities = pairs((0, "LWPOLYLINE", 8, "0", 90, 4, 70, 1, 10, 0, 20, 0, 10, 40, 20, 0, 10, 40, 20, 20, 10, 0, 20, 20),
                     (0, "INSERT", 2, "HOLE", 8, "0", 10, 10, 20, 10, 41, 1, 42, 1.5), (0, "INSERT", 2, "HOLE", 8, "0", 10, 30, 20, 10))  # fmt: skip
    oval = Part.Face(Part.Wire([Part.Ellipse(V(10, 13, 0), V(12, 10, 0), V(10, 10, 0)).toShape()]))
    same("a block that is used twice", {"p.dxf": dxf(entities, None, "", block)}, 'a = import("p.dxf")',
         rect(0, 0, 40, 20).cut(oval).cut(disc(30, 10, 2)), ("its unit",))  # fmt: skip


def _placed(face, k, x, y):
    out = face.copy()
    out.scale(k, V())
    out.translate(V(x, y, 0))
    return out


def lines():
    """An SVG without fills: closed lines, and holes in holes."""
    drawn = ('<g fill="none" stroke="black"><path d="M5 5H55V35H5Z"/><circle cx="20" cy="20" r="10"/><circle cx="20" cy="20" r="6"/>'
             '<path d="M35 10H50"/><path stroke="#0a0" d="M50 10V30L35 10"/></g>')  # fmt: skip
    want = rect(5, 5, 50, 30).cut(disc(20, 20, 10)).fuse(disc(20, 20, 6)).cut(poly((35, 10), (50, 10), (50, 30)))
    same("closed lines in each other", {"l.svg": SVG % (SHEET, drawn)}, 'a = import("l.svg")', flipped(want), ("4 closed lines",))
    both = drawn.replace("<circle", '<rect x="1" y="1" width="2" height="2" fill="red" stroke="none"/><circle', 1)
    same("lines beside a fill", {"l.svg": SVG % (SHEET, both)}, 'a = import("l.svg", lines: true)', flipped(want), ("without a line",))
    cross = '<g fill="none" stroke="black"><circle cx="20" cy="20" r="10"/><circle cx="30" cy="20" r="10"/></g>'
    doc, made = built({"l.svg": SVG % (SHEET, cross), "a.part": text_of('a = import("l.svg")')})
    say(any("cross" in f["reason"] and f["level"] != "note" for f in made.findings), "closed lines that cross are refused")
    App.closeDocument(doc.Name)


def close_together():
    """Shapes that only touch, or that lie on each other but for the rounded numbers of a file."""
    oval = Part.Face(Part.Wire([Part.Ellipse(V(30, 35, 0), V(37, 20, 0), V(30, 20, 0)).toShape()]))
    ball = '<circle cx="30" cy="20" r="15"/><ellipse cx="30" cy="20" rx="7" ry="15" fill="white"/>'
    same("an oval that touches a disc from inside", {"t.svg": SVG % (SHEET, ball)}, 'a = import("t.svg")', disc(30, 20, 15).cut(oval))
    tiles = ('<path d="M5 5H20V20.00007H5Z"/><path d="M20.00004 5H35V20H20.00004Z"/><path d="M5 20H34.99995V30H5Z"/>'
             '<path fill="white" d="M10 10H20.00002V15H10Z"/>')  # fmt: skip
    want = rect(5, 5, 30, 25).cut(rect(10, 10, 10, 5))
    same("tiles side by side", {"t.svg": SVG % (SHEET, tiles)}, 'a = import("t.svg")', flipped(want))
    inside = '<rect x="5" y="5" width="40" height="30"/><circle cx="20" cy="20" r="8" fill="white"/><circle cx="20" cy="20" r="3"/>'
    same("an island in a hole", {"t.svg": SVG % (SHEET, inside + '<path d="M40 30h12v8h-12z"/>')}, 'a = import("t.svg")',
         flipped(rect(5, 5, 40, 30).cut(disc(20, 20, 8)).fuse(disc(20, 20, 3)).fuse(rect(40, 30, 12, 8))))  # fmt: skip


LOGO = SVG % (SHEET, '<rect x="5" y="5" width="30" height="20" rx="4"/><ellipse cx="35" cy="20" rx="12" ry="7" fill="red"/>'
              '<circle cx="20" cy="15" r="5" fill="#fff"/>')  # fmt: skip


def following():
    follow_check.ALONG["l.svg"] = LOGO
    try:
        follows("a drawing, its width", 'a = import("l.svg", width: p, at: [3, 1])', 30, 45, back=True)
        follows("a drawing, its height", 'a = import("l.svg", height: p)', 30, 45)
        follows("a drawing, its scale and place", 'a = import("l.svg", scale: p / 10, at: [p, 2])', 8, 12)
        follows("a drawing cut out of a plate", 'b = import("l.svg", width: p, at: [0, 0])\nwhole = rect(60, 40) - b', 40, 30)
        follows("a turned drawing", 'a = turn(import("l.svg", width: 30, at: [9, 0]), t)', 0, 25, "t")
        follows("a drawing made larger all round", 'b = import("l.svg")\na = offset(b, p)', 0.5, 0.8)
        new_text((
            ("a drawing, its width", 'a = import("l.svg", width: 30)', "width: 30", "width: 24"),
            ("a drawing, one color of it", 'a = import("l.svg", width: 30)', "width: 30", 'color: "red"'),
        ))  # fmt: skip
    finally:
        follow_check.ALONG.clear()


def another_file():
    """An update sees that the drawing is another one, also in a design that was saved, and does without it when it did
    not come along."""
    from fission180 import transactions
    from fission180.partdown import design, files, intake, plan

    text = text_of('a = import("art/l.svg", width: 30)')
    folder = tempfile.mkdtemp()
    os.mkdir(os.path.join(folder, "art"))
    drawing = os.path.join(folder, "art", "l.svg")

    def put(svg):
        for path, said in ((drawing, svg), (os.path.join(folder, "a.part.txt"), text)):
            with open(path, "w", encoding="utf-8") as out:
                out.write(said)

    put(LOGO)
    source = files.read(folder)
    doc = App.newDocument("Update")
    doc.UndoMode = 1
    design.bring_in(doc, source, plan.make(source))
    path = os.path.join(folder, "one.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    found = intake.compare(doc, files.read(folder))
    say(not found["changes"], "the same files change nothing: %s" % [c["say"][:80] for c in found["changes"]][:3])
    put(LOGO.replace('rx="12"', 'rx="16"').replace('r="5"', 'r="3"'))
    found = intake.compare(doc, files.read(os.path.join(folder, "a.part.txt")))
    said = [c["say"] for c in found["changes"]]
    with transactions.undo_step(doc, "Update from Partdown"):
        intake.bring_up(doc, found, None)
    body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body")
    other, made = built({"art/l.svg": files.read(folder)["files"]["art/l.svg"], "a.part": text})
    gap = apart(body.Shape, solid(made), random.Random(3))
    say(len(said) == 1 and all(len(s) < 400 for s in said) and gap < 1e-4, "a changed drawing: %s, %.1e off" % (said, gap))
    App.closeDocument(other.Name)
    alone = intake.compare(doc, {"files": {"a.part": text.replace("30", "20")}, "main": "a.part", "left_out": []})
    said = [c["say"] for c in alone["changes"]]
    say(len(said) == 1 and "20" in said[0], "without the drawing the one that was there stays: %s" % said)
    App.closeDocument(doc.Name)


def main():
    for check in (painted, at_random, as_freecad_reads_it, colors, plates, lines, close_together, following, another_file):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown drawings done %d" % follow_check._checks["n"], flush=True)
