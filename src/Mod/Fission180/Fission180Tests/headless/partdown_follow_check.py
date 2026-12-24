# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown sketches follow their parameters, in FreeCAD without a window: a shape is imported with one number, the
parameter gets another, and the solid has to be what the same text gives with that number from the start. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown follow done <n>"."""

import os
import random
import tempfile
import traceback

import FreeCAD as App

from .partdown_build_check import built, part, solid
from .partdown_shapes_check import apart

_checks = {"n": 0}
ALONG = {}  # {name: text}: files that come along with each part (partdown_drawings_check.py)
UNITS = {"p": " mm", "w": " mm", "n": "", "t": " deg"}
TEXT = """param p: length = %(p)r
param n: count = %(n)r
param t: angle = %(t)r
sketch s on xy {
%(shape)s
}
body = extrude(s, 5)"""


def say(ok, what):
    _checks["n"] += 1
    print("partdown %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def text_of(shape, name="p", value=10):
    return part(TEXT % dict({"p": 10, "n": 4, "t": 20}, shape=shape, **{name: value}))


def changed(doc, name, value):
    from fission180 import parameters

    doc.openTransaction("Change Parameters")
    parameters.set_user(doc, name, "%r%s" % (value, UNITS[name]))
    doc.recompute()
    doc.commitTransaction()


def fresh(shape, name, value):
    doc, made = built(dict(ALONG, **{"a.part": text_of(shape, name, value)}))
    try:
        if made.findings:
            raise ValueError(made.findings[0]["reason"])
        return solid(made).copy()
    finally:
        App.closeDocument(doc.Name)


def sketch_of(doc):
    return next(o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject")


def follows(what, shape, before, after, name="p", back=False):
    doc, made = built(dict(ALONG, **{"a.part": text_of(shape, name, before)}))
    try:
        if made.findings:
            return say(False, "%s: %s" % (what, made.findings[0]["reason"]))
        first, pick = solid(made).copy(), random.Random(7)
        changed(doc, name, after)
        got, wanted, sketch = solid(made), fresh(shape, name, after), sketch_of(doc)
        left = apart(got, wanted, pick)
        good = left < 1e-4 * max(1.0, wanted.Volume / 1000.0) and got.isValid() and apart(first, wanted, pick) > 1e-3
        good = good and sketch.solve() == 0 and sketch.FullyConstrained
        if back:  # (one undo step takes all of it back, and the parameter set back does the same)
            doc.undo()
            doc.recompute()
            good = good and apart(solid(made), first, pick) < 1e-4
            changed(doc, name, after)
            changed(doc, name, before)
            good = good and apart(solid(made), first, pick) < 1e-4
        return say(good, "%s: %.4f -> %.4f mm3, %.1e off" % (what, first.Volume, got.Volume, left))
    finally:
        App.closeDocument(doc.Name)


HOLE = "a = rect(20, 12)\nb = circle(d: 6, center: [p, 0])\nwhole = a %s b"
BENT = "path([0, 0], line([%s, 0]), arc([%s, 10], %s), line([0, 10]))"


def numbers():
    """Each number of each shape."""
    for row in (
        ("a rectangle", "a = rect(p, 4, center: [p, 1])", 10, 14, "p", True),
        ("a turned rectangle", "a = rect(p, 4, center: [p, 2], corner: p / 10, turn: 30 deg)", 10, 14),
        ("the angle of a rectangle", "a = rect(20, 4, turn: t)", 20, 35, "t"),
        ("a rectangle in turn()", "a = turn(rect(p, 4), 30 deg)", 10, 14),
        ("the angle of turn()", "a = turn(rect(20, 4, center: [3, 0]), t)", 20, 35, "t"),
        ("a rectangle with round ends", "a = rect(p, 6, corner: 3)", 20, 24),
        ("an ngon", "a = ngon(6, across: p)", 10, 14),
        ("the middle of an ngon", "a = ngon(5, across: 8, center: [p, 1], turn: t)", 10, 14),
        ("an ngon in turn()", "a = turn(ngon(5, across: p, center: [9, 9]), 25 deg)", 20, 25),
        ("the sides of an ngon", "a = ngon(n, across: 10)", 4, 7, "n"),
        ("an ellipse", "a = ellipse(p, 6, center: [p, 1], turn: 10 deg)", 10, 14),
        ("an ellipse whose longer side changes", "a = ellipse(p, 12)", 10, 14),
        ("the angle of an ellipse", "a = ellipse(20, 12, center: [p, 1], turn: t)", 20, 35, "t"),
        ("round corners", "a = polygon([[0, 0], [p, 0], [p, 8], [0, 8]], corner: 2)", 10, 14),
        ("the radius of corners", "a = polygon([[0, 0], [30, 0], [30, 28], [0, 28]], corner: p / 4)", 12, 20),
        ("corners of several sizes", "a = polygon([[0, 0], [p, 0], [p, 8], [0, 18]], corner: [2, 0, 1, p / 10])", 20, 24),
        ("a slot", "a = slot(from: [0, 0], to: [p, 5], width: 4)", 10, 14),
        ("an arc through a point", "a = " + BENT % (20, 20, "through: [p, 5]"), 24, 23),
        ("the ends of an arc through a point", "a = " + BENT % ("p", "p", "through: [30, 5]"), 24, 26),
        ("the middle of an arc", "a = " + BENT % ("p", "p", "center: [p - 4, 5], way: ccw"), 24, 26),
        ("the radius of an arc", "a = " + BENT % (20, 20, "radius: p, way: ccw"), 7, 9),
        ("the ends of an arc with a radius", "a = " + BENT % ("p", "p", "radius: 8, way: ccw"), 24, 26),
    ):
        follows(*row)


def copies():
    """Copies, images and offsets of shapes, and how many there are."""
    for row in (
        ("a path in turn()", "b = " + BENT % ("p", "p", "through: [30, 5]") + "\na = turn(b, 25 deg)", 24, 26),
        ("holes round a middle", "a = circle(d: 40) - spin(circle(d: 4, center: [p, 0]), count: 5)", 10, 14),
        ("their number", "a = circle(d: 40) - spin(circle(d: 4, center: [10, 0]), count: n)", 4, 6, "n", True),
        ("slots round a middle", "a = spin(slot(from: [4, 0], to: [p, 0], width: 4), count: 3)", 10, 14),
        ("the angle between copies", "a = spin(slot(from: [4, 0], to: [18, 0], width: 4), count: 3, step: t)", 40, 60, "t"),
        ("holes in a row", "a = rect(80, 20) - repeat(circle(d: 4), at: row(from: [-30, 0], to: [30, 0], count: n))", 3, 5, "n"),
        ("one more hole, now one in the middle", "a = rect(80, 20) - repeat(circle(d: 4), at: row(from: [-30, 0], to: [30, 0], count: n))",
         4, 5, "n"),
        ("lugs on a bar", "a = rect(80, 2) + repeat(circle(d: 6), at: row(from: [-30, 0], to: [30, 0], count: n))", 3, 5, "n"),
        ("holes in a grid", "a = rect(80, 40) - repeat(circle(d: 4), at: grid(center: [0, 0], count: [n, 2], step: [10, 12]))",
         3, 5, "n"),
        ("holes in a ring", "a = circle(d: 60) - repeat(circle(d: 4), at: ring(center: [0, 0], d: 40, count: n, start: t))",
         6, 4, "n"),
        ("images of an ellipse", "b = ellipse(p, 12, center: [30, 1], turn: 10 deg)\na = b + mirror(b, across: y)", 20, 25),
        ("copies of an ellipse", "a = repeat(ellipse(p, 12, turn: 10 deg), at: [[0, 0], [40, p], [80, 0]])", 20, 25),
        ("images of round corners", "b = polygon([[1, 0], [p, 0], [p, 8], [1, 18]], corner: [2, 0, 1, 1])\n"
         "a = b + mirror(b, across: y)", 20, 24),
        ("an image across a line that moves", "b = polygon([[1, 0], [9, 0], [9, 8]])\na = b + mirror(b, across: y, at: p)", 10, 14),
        ("an offset of a path", "b = " + BENT % ("p", "p", "through: [30, 5]") + "\na = offset(b, 1)", 24, 26),
        ("an offset of a spline", "b = path([0, 0], line([p, 0]), spline([[p, 8], [12, 14], [0, 10]]))\na = offset(b, -1)", 18, 22),
        ("an offset of a sum", "b = rect(p, 6)\nc = circle(d: 9, center: [p / 2, 0])\na = offset(b + c, 1)", 18, 22),
        ("a sum made smaller", "b = rect(p, 12)\nc = circle(d: 18, center: [p / 2, 0])\na = offset(b + c, -1)", 22, 26),
        ("rounded corners of a sum", "b = rect(p, 12)\nc = circle(d: 18, center: [p / 2, 0])\na = round(b + c, 2)", 22, 26),
        ("another radius of rounded corners", "a = round(rect(30, 8) + rect(8, 30), p)", 2, 3),
        ("rounded tips of a lens", "a = round(circle(d: 40) & circle(d: 40, center: [p, 0]), 3)", 20, 16),
    ):  # fmt: skip
        follows(*row)


def areas():
    """The steps take the areas that the text means, whatever the curves do."""
    for row in (
        ("a boss that reaches out", HOLE % "+", 3, 10, "p", True),
        ("a boss that comes off", HOLE % "+", 10, 16),
        ("a hole that comes in", HOLE % "-", 10, 3),
        ("a hole that reaches the edge", HOLE % "-", 3, 9),
        ("what two shapes share", HOLE % "&", 3, 9),
        ("three shapes", "a = rect(20, 12)\nb = circle(d: 6, center: [p, 0])\nc = rect(4, 30, center: [p, 0])\nwhole = a - b + c",
         3, 14),
    ):  # fmt: skip
        follows(*row)


def by_hand():
    """What a person changed stays: a step that was given other areas, a curve that was drawn another way."""
    from fission180 import extrude

    doc, made = built(dict(ALONG, **{"a.part": text_of(HOLE % "+", "p", 10)}))
    body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Pad")
    profiles, options = extrude.read(body)
    extrude.update(body, profiles[:1], options)
    doc.recompute()
    kept = solid(made).Volume
    changed(doc, "p", 11)
    now = len(extrude.read(body)[0])
    say(now == 1 and solid(made).Volume < fresh(HOLE % "+", "p", 11).Volume - 1.0,
        "a step that takes one area of several goes on doing so (%d, %.1f -> %.1f mm3)" % (now, kept, solid(made).Volume))  # fmt: skip
    App.closeDocument(doc.Name)


def opened_again():
    shape = "a = circle(d: 40) - spin(circle(d: 4, center: [p, 0]), count: n)"
    doc, made = built(dict(ALONG, **{"a.part": text_of(shape, "p", 10)}))
    path = os.path.join(tempfile.mkdtemp(), "follow.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body")
    changed(doc, "p", 14)
    changed(doc, "n", 6)
    wanted = fresh(shape.replace("n)", "6)"), "p", 14)
    say(apart(body.Shape, wanted, random.Random(3)) < 1e-4 and body.Shape.isValid(), "after a save and an open")
    App.closeDocument(doc.Name)
    os.remove(path)


SHAPES = (  # the shape, the dimension changed by hand, its new value, the number of the text it is
    ("a rectangle", "a = rect(20, 8, corner: 2, center: [3, 1], turn: 30 deg)", "a_width", 24, "width"),
    ("its angle", "a = rect(20, 8, corner: 2, center: [3, 1], turn: 30 deg)", "a_turn", 40, "turn"),
    ("an ngon", "a = ngon(6, across: 12, center: [3, 1], turn: 100 deg)", "a_across", 15, "across"),
    ("an ellipse", "a = ellipse(12, 20, center: [3, 1], turn: 10 deg)", "a_width", 14, "width"),
    ("corners", "a = polygon([[0, 0], [20, 0], [20, 9], [0, 12]], corner: 2)", "a_radius1", 3, "corner"),
    ("some corners", "a = polygon([[0, 0], [20, 0], [20, 9], [0, 12]], corner: [2, 0, 1, 1.5])", "a_radius2", 3, "corner.2"),
    ("a slot", "a = slot(from: [1, 2], to: [14, 5], width: 4)", "a_width", 6, "width"),
)


def plain_values(thing, path=""):
    """{path: number or point} of a shape of a plan."""
    from fission180.partdown import merge, values

    out = {}
    merge._walk({k: v for k, v in thing.items() if k not in merge.SAID}, "", out)
    return {k.strip("."): [values.number(c) for c in v] if isinstance(v, list) else values.number(v) for k, v in out.items()}


def near(a, b):
    a, b = (v if isinstance(v, list) else [v] for v in (a, b))
    return len(a) == len(b) and all(abs(p - q) < 1e-6 for p, q in zip(a, b))


def _again(path):
    """The start of a piece behind the first one: the end of the one before it, which is read back."""
    return path.startswith("pieces.") and path.endswith(".from") and not path.startswith("pieces.0.")


def read_back(shapes=SHAPES):
    """The numbers of a shape are read back from its sketch, also after one was changed there by hand."""
    from fission180.partdown import merge, now, plan

    for what, shape, dimension, value, path in shapes:
        text = text_of(shape)
        doc, made = built(dict(ALONG, **{"a.part": text}))
        step = plan.make({"files": dict(ALONG, **{"a.part": text}), "main": "a.part", "left_out": []})["parts"][0]["steps"][0]
        sketch, said = sketch_of(doc), plain_values(step["shapes"][0])
        found = {k.split(".", 2)[2]: v for k, v in now._sketch_values(sketch, step).items() if k.startswith("shapes.")}
        wrong = [k for k in said if k not in ("count",) and not _again(k) and (k not in found or not near(found[k], said[k]))]
        i = [c.Name for c in sketch.Constraints].index(dimension)
        sketch.setDatum(i, App.Units.Quantity("%g %s" % (value, "deg" if path in merge.ANGLES else "mm")))
        doc.recompute()
        value = [value, said[path][1]] if isinstance(said[path], list) else value  # (of a point its x is changed)
        after = {k.split(".", 2)[2]: v for k, v in now._sketch_values(sketch, step).items() if k.startswith("shapes.")}
        others = [k for k in said if k in found and k != path and not near(after[k], said[k])]
        say(not wrong and not others and near(after[path], value),
            "read back: %s %s %s, %s is %s" % (what, wrong, others, path, after.get(path)))  # fmt: skip
        App.closeDocument(doc.Name)


TEXTS = (
    ("a rectangle", "a = rect(20, 8, corner: 2, center: [3, 1], turn: 30 deg)", "30 deg", "50 deg"),
    ("an ngon", "a = ngon(6, across: 12, center: [3, 1], turn: 10 deg)", "12", "17"),
    ("an ellipse", "a = ellipse(12, 20, center: [3, 1], turn: 10 deg)", "[3, 1]", "[4, 7]"),
    ("corners", "a = polygon([[0, 0], [20, 0], [20, 9], [0, 12]], corner: 2)", "[20, 9]", "[25, 7]"),
    ("holes round a middle", "a = circle(d: 40) - spin(circle(d: 4, center: [10, 0]), count: 5)", "[10, 0]", "[13, 1]"),
    ("a boss that reaches out", "a = rect(20, 12)\nb = circle(d: 6, center: [4, 0])\nwhole = a + b", "[4, 0]", "[10, 0]"),
    ("a hole that reaches the edge", "a = rect(20, 12)\nb = circle(d: 6, center: [4, 0])\nwhole = a - b", "[4, 0]", "[10, 0]"),
)  # fmt: skip


def new_text(texts=TEXTS):
    """A changed text gives an import the shape that a fresh import of it has, with the areas it means."""
    from fission180 import transactions
    from fission180.partdown import design, intake, plan

    for what, shape, old, new in texts:
        first = text_of(shape)
        source = {"files": dict(ALONG, **{"a.part": first}), "main": "a.part", "left_out": []}
        doc = App.newDocument("Update")
        doc.UndoMode = 1
        design.bring_in(doc, source, plan.make(source))
        found = intake.compare(doc, dict(source, files=dict(ALONG, **{"a.part": first.replace(old, new)})))
        with transactions.undo_step(doc, "Update from Partdown"):
            intake.bring_up(doc, found, None)
        body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body")
        wanted = fresh(shape.replace(old, new), "p", 10)
        gap = apart(body.Shape, wanted, random.Random(3))
        say(gap < 1e-4 * max(1.0, wanted.Volume / 1000.0) and body.Shape.isValid(),
            "a changed text: %s, %.4f mm3 for %.4f, %.1e off" % (what, body.Shape.Volume, wanted.Volume, gap))  # fmt: skip
        App.closeDocument(doc.Name)


HOLED = """param n: count = %d
param w: length = 60
sketch s on xy { a = rect(100, 40) }
body = extrude(s, 10)
%s"""


def holes():
    """As many holes as the parameter says, made larger with it or without, there and back."""
    row = "row(from: [-w / 2, 0], to: [w / 2, 0], count: n)"
    drilled = lambda at, more="": "holes = hole(body.end, at: %s, d: 5%s)" % (at, more)  # noqa: E731
    first = "one = hole(body.end, at: [-40, 12], d: 4)\nmore = repeat(one, at: %s)"
    for what, lines, was, now in (
        ("holes in a row", drilled(row), 3, 5),
        ("fewer holes in a row", drilled(row, ", depth: 4"), 5, 2),
        ("screw holes in a grid", drilled("grid(center: [0, 0], count: [n, 2], step: [12, 16])", ", counterbore_d: 8, counterbore_depth: 3"), 2, 4),
        ("holes in a ring", drilled("ring(r: 14, count: n)"), 4, 7),
        ("holes with draft in a row", drilled(row, ", depth: 6, draft: 5 deg"), 3, 4),
        ("copies in a row", first % "row(from: [0, 0], to: [w, -20], count: n)", 3, 5),
        ("copies in a grid", first % "grid(center: [35, 12], count: [n, 2], step: [w / 6, -14])", 3, 5),
    ):
        doc, made = built({"a.part": part(HOLED % (was, lines))})
        other, right = built({"a.part": part(HOLED % (now, lines))})
        try:
            if made.findings or right.findings:
                say(False, "%s: %s" % (what, [f["reason"] for f in made.findings + right.findings]))
                continue
            App.setActiveDocument(doc.Name)
            first, pick, wanted = solid(made).copy(), random.Random(7), solid(right).copy()
            changed(doc, "n", now)
            got = solid(made).copy()
            left = apart(got, wanted, pick)
            say(left < 1e-3 and got.isValid() and len(got.Faces) == len(wanted.Faces), "%s, %d to %d: %.1e off" % (what, was, now, left))
            changed(doc, "w", 70)
            changed(doc, "w", 60)
            changed(doc, "n", was)
            back = apart(solid(made), first, pick)
            say(back < 1e-3 and not [o for o in doc.Objects if "Invalid" in o.State], "... and back: %.1e off" % back)
        finally:
            App.closeDocument(other.Name)
            App.closeDocument(doc.Name)
    slope = """param n: count = 3
sketch s on xz { a = polygon([[-50, 0], [50, 0], [50, 10], [-50, 30]]) }
body = extrude(s, 20, both: true)
holes = hole(body.side(edge[2]), at: row(from: [-30, 0, 26], to: [30, 0, 14], count: n), d: 5)"""
    doc, made = built({"a.part": part(slope)})
    say(any("There stay 3 holes" in f["reason"] for f in made.findings), "where it cannot follow, it says so: %s" % [
        f["reason"] for f in made.findings])  # fmt: skip
    App.closeDocument(doc.Name)


def main():
    for check in (numbers, copies, holes, areas, by_hand, opened_again, read_back, new_text):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown follow done %d" % _checks["n"], flush=True)
