# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's outline(), the edge of the face that a sketch lies on, in FreeCAD without a window: against solids made
with OpenCASCADE itself, and after the face became another one. Run by Fission180Tests/unit/test_partdown_freecad.py.
Prints "partdown OK|BAD <what>" per check and "partdown rims done <n>"."""

import os
import random
import tempfile
import traceback

import FreeCAD as App
import Part

from . import partdown_follow_check as follow_check
from .partdown_build_check import built, part, solid
from .partdown_follow_check import say
from .partdown_shapes_check import apart

V = App.Vector


def changed(doc, name, value):
    from fission180 import parameters

    doc.openTransaction("Change Parameters")
    parameters.set_user(doc, name, "%r%s" % (value, "" if name == "n" else " mm"))
    doc.recompute()
    doc.commitTransaction()


def box(x, y, z, a, b, c):
    """A box around (x, y) that stands on z."""
    return Part.makeBox(a, b, c, V(x - a / 2.0, y - b / 2.0, z))


def rod(x, y, z, r, h):
    return Part.makeCylinder(r, h, V(x, y, z))


def rounded(a, b, r, z, h):
    whole = box(0, 0, z, a, b, h)
    return whole.makeFillet(r, [e for e in whole.Edges if abs(e.tangentAt(e.FirstParameter).z) > 0.99])


def made_of(what, text, wanted):
    """The part of a text is the solid; no finding but notes."""
    doc, made = built({"a.part": part(text)})
    try:
        if any(f["level"] != "note" for f in made.findings):
            return say(False, "%s: %s" % (what, [f["reason"] for f in made.findings]))
        got = solid(made)
        left = apart(got, wanted, random.Random(5))
        held = all(o.solve() == 0 and o.FullyConstrained for o in doc.Objects if o.TypeId == "Sketcher::SketchObject")
        return say(left < 1e-4 and got.isValid() and held and len(got.Solids) == len(wanted.Solids),
                   "%s: %.4f mm3 for %.4f, %.1e off%s" % (what, got.Volume, wanted.Volume, left, "" if held else ", loose"))  # fmt: skip
    finally:
        App.closeDocument(doc.Name)


PLATE = """param w: length = 40
param d: length = 6
param n: count = 3
sketch plan on xy { base = rect(w, 24, corner: 4) }
plate = extrude(plan, 5)
sketch spots on plate.top { round = repeat(circle(d: d), at: row(from: [-12, 0], to: [12, 0], count: n)) }
bores = cut(spots, depth: 5)
%s"""


def plate(w=40.0, d=6.0, n=3, high=5.0):
    whole = rounded(w, 24, 4, 0, high)
    for i in range(n):
        whole = whole.cut(rod(-12 + 24.0 * i / (n - 1), 0, -1, d / 2.0, high + 2))
    return whole


def faces():
    """The edges of faces of all kinds."""
    whole = plate()
    made_of("a plate with bores made higher", PLATE % "sketch rim on plate.top { all = outline() }\nmore = extrude(rim, 3)", plate(high=8.0))
    grown = whole.fuse(rounded(36, 20, 2, 5, 2).cut([rod(x, 0, 0, 5, 9) for x in (-12, 0, 12)]))
    made_of("a step 2 mm inside of its edges", PLATE % "sketch rim on plate.top { all = offset(outline(), -2) }\nmore = extrude(rim, 2)", grown)
    lip = rounded(40, 24, 4, 5, 2).cut(rounded(34, 18, 1, 0, 9))
    made_of("a lip along the edge", """sketch plan on xy { base = rect(40, 24, corner: 4) }
plate = extrude(plan, 5)
sketch rim on plate.top {
o = outline()
all = o - offset(o, -3)
}
lip = extrude(rim, 2)""", rounded(40, 24, 4, 0, 5).fuse(lip))
    side = box(0, 0, 0, 40, 24, 10).fuse(box(25, 0, 0, 10, 10, 10).common(box(25, 0, 2, 20, 6, 6)))
    made_of("part of a side face", """sketch plan on xy { base = rect(40, 24) }
block = extrude(plan, 10)
sketch rim on block.right { all = outline() & rect(6, 6, center: [0, 5]) }
nose = extrude(rim, 10)""", side)
    arch = Part.Face(Part.Wire([Part.makeLine(V(-10, 0, 0), V(10, 0, 0)), Part.Arc(V(10, 0, 0), V(0, 10, 0), V(-10, 0, 0)).toShape()]))
    made_of("a half disc", """sketch plan on xy { base = path([-10, 0], line([10, 0]), arc([-10, 0], through: [0, 10])) }
half = extrude(plan, 4)
sketch rim on half.top { all = outline() }
more = extrude(rim, 4)""", arch.extrude(V(0, 0, 8)))
    oval = Part.Face(Part.Wire([Part.Ellipse(V(15, 0, 0), V(0, 8, 0), V(0, 0, 0)).toShape()])).extrude(V(0, 0, 9))
    made_of("an ellipse", """sketch plan on xy { base = ellipse(30, 16) }
half = extrude(plan, 4)
sketch rim on half.top { all = outline() }
more = extrude(rim, 5)""", oval)
    ramp = Part.Face(Part.makePolygon([V(0, 0, 0), V(24, 0, 0), V(0, 0, 10), V(0, 0, 0)])).extrude(V(0, 12, 0))
    slope = V(10, 0, 24) / 26.0
    layer = Part.Face(Part.makePolygon([V(0, 0, 10), V(24, 0, 0), V(24, 12, 0), V(0, 12, 10), V(0, 0, 10)]))
    made_of("a face that slopes", """sketch plan on xz { side = polygon([[0, 0], [24, 0], [0, 10]]) }
ramp = extrude(plan, 12, down: true)
sketch rim on ramp.side(edge[1]) { all = outline() }
more = extrude(rim, 2)""", ramp.fuse(layer.extrude(slope * 2)))
    below = plate().fuse(plate(high=2.0).translated(V(0, 0, -2)))
    made_of("the lower face", PLATE % "sketch rim on plate.bottom { all = outline() }\nmore = extrude(rim, 2)", below)


RIM = PLATE % "sketch rim on plate.top { all = offset(outline(), -2) }\nmore = extrude(rim, 3)"
FLUSH = PLATE % "sketch rim on plate.top { all = outline() }\nmore = extrude(rim, 3)"
EARLY = """param w: length = 40
param d: length = 6
param n: count = 3
sketch plan on xy { base = rect(w, 24, corner: 4) }
plate = extrude(plan, 5)
sketch rim on plate.top { all = outline() }
sketch spots on plate.top { round = repeat(circle(d: d), at: row(from: [-12, 0], to: [12, 0], count: n)) }
bores = cut(spots, depth: 5)
more = extrude(rim, 3)"""


def fresh(text):
    doc, made = built({"a.part": part(text)})
    try:
        return solid(made).copy()
    finally:
        App.closeDocument(doc.Name)


def holds(what, doc, body, text):
    """The body is what a new import of the text gives, its sketches solved."""
    wanted = fresh(text)
    left = apart(body, wanted, random.Random(7))
    loose = [o.Label for o in doc.Objects if o.TypeId == "Sketcher::SketchObject" and (o.solve() or not o.FullyConstrained)]
    return say(left < 1e-4 and body.isValid() and not loose,
               "%s: %.4f mm3 for %.4f, %.1e off %s" % (what, body.Volume, wanted.Volume, left, loose or ""))  # fmt: skip


def following():
    """The face becomes another one with a parameter: a longer one, one with more holes or with fewer."""
    made_of("the face as it is at the first use", EARLY, plate(high=8.0))
    for what, text in (("inside the edges", RIM), ("drawn before the bores", EARLY)):
        doc, made = built({"a.part": part(text)})
        first = solid(made).copy()
        changed(doc, "w", 50)
        holds(what + ", longer", doc, solid(made), text.replace("= 40", "= 50"))
        changed(doc, "n", 4)
        holds(what + ", more holes", doc, solid(made), text.replace("= 40", "= 50").replace("count = 3", "count = 4"))
        doc.undo()
        doc.undo()
        doc.recompute()
        left = apart(solid(made), first, random.Random(3))
        say(left < 1e-4, "%s, both undone: %.1e off" % (what, left))
        changed(doc, "n", 2)
        changed(doc, "d", 9)
        holds(what + ", fewer and larger holes", doc, solid(made), text.replace("count = 3", "count = 2").replace("length = 6", "length = 9"))
        App.closeDocument(doc.Name)
    doc, made = built({"a.part": part(RIM)})
    path = os.path.join(tempfile.mkdtemp(), "rim.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    changed(doc, "w", 45)
    changed(doc, "n", 4)
    body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body").Shape
    holds("after a save and an open", doc, body, RIM.replace("= 40", "= 45").replace("count = 3", "count = 4"))
    App.closeDocument(doc.Name)
    os.remove(path)


def new_text():
    """A changed text gives the design the shape that a new import of it has."""
    from fission180 import transactions
    from fission180.partdown import design, intake, plan

    for what, first, old, new, many in (
        ("the same text", RIM, "w", "w", 0),
        ("the same text, drawn before the bores", EARLY, "w", "w", 0),
        ("a longer plate", EARLY, "= 40", "= 46", 1),
        ("other corners of the plate", EARLY, "corner: 4", "corner: 6", 1),
        ("more bores", EARLY, "count = 3", "count = 4", 2),
        ("one more hole", FLUSH, "sketch rim", "vent = hole(on: plate.top, at: [[0, 8]], d: 2)\nsketch rim", 1),
        ("a wider step", RIM, "-2", "-1", 1),
        ("a shape instead of the edge", FLUSH, "outline()", "rect(20, 10)", 1),
        ("the edge instead of a shape", FLUSH.replace("outline()", "rect(20, 10)"), "rect(20, 10)", "outline()", 1),
    ):
        source = {"files": {"a.part": part(first)}, "main": "a.part", "left_out": []}
        doc = App.newDocument("Update")
        doc.UndoMode = 1
        design.bring_in(doc, source, plan.make(source))
        found = intake.compare(doc, dict(source, files={"a.part": part(first.replace(old, new))}))
        said = [c["say"] for c in found["changes"]]
        if len(said) != many:
            say(False, "%s: %d changes, not %d: %s" % (what, len(said), many, said))
        with transactions.undo_step(doc, "Update from Partdown"):
            intake.bring_up(doc, found, None)
        body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body").Shape
        holds("a changed text, " + what, doc, body, first.replace(old, new))
        App.closeDocument(doc.Name)


def refused():
    """What is not clear is not made, with the reason."""
    from fission180.partdown import plan, rims

    two = """sketch plan on xy { base = rect(10, 10, center: [-10, 0]) + rect(10, 10, center: [10, 0]) }
posts = extrude(plan, 5)
sketch rim on posts.top { all = outline() }
more = extrude(rim, 3)"""
    doc, made = built({"a.part": part(two)})
    say(any("2 faces" in f["reason"] for f in made.findings), "two faces: %s" % [f["reason"] for f in made.findings])
    App.closeDocument(doc.Name)
    doc, made = built({"a.part": part("""param w: length = 10
sketch plan on xy { base = rect(40, 20) }
block = extrude(plan, 5)
sketch across on block.top { a = rect(4, w) }
groove = cut(across, depth: 2)
sketch rim on block.top { all = outline() }
more = extrude(rim, 3)""")})
    lines, before = [], rims.warn
    rims.warn = lines.append
    try:
        changed(doc, "w", 14)
        say(not lines, "a longer groove in the face: %s" % lines)
        changed(doc, "w", 30)
        say(len(lines) == 1 and "came apart" in lines[0], "a face that came apart is told: %s" % lines)
    finally:
        rims.warn = before
    App.closeDocument(doc.Name)
    for plane in ("xy", "xz(20)"):
        found = plan.make({"files": {"a.part": part("sketch s on %s { a = outline() }\nb = extrude(s, 5)" % plane)}, "main": "a.part", "left_out": []})
        say(any("not on a face" in f["reason"] for f in found["findings"]), "on %s: %s" % (plane, [f["reason"] for f in found["findings"]][:1]))


def main():
    for check in (faces, following, new_text, refused):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown rims done %d" % follow_check._checks["n"], flush=True)
