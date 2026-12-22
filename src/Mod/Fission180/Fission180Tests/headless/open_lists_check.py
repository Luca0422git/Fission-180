# SPDX-License-Identifier: LGPL-2.1-or-later
"""The items the hunt and parity reports still listed as open (2026-12-22), one part each.
Prints "open lists check BAD ..." for each failure and "... done N" at the end.
"""

import math

import FreeCAD as App
import Part
import Sketcher

from fission180 import bodies, parameters

V = App.Vector
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("open lists check BAD %s %s" % (what, detail), flush=True)


def near(got, wanted, what, tol=1e-6):
    check(abs(got - wanted) <= tol * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted))


def refused(call, words, what):
    try:
        call()
    except Exception as exc:
        check(words in str(exc), what, exc)
        return
    check(False, what, "not refused")


def text_choices():
    """A text parameter that chooses: if(Length < 20 mm; 'Short'; 'Long') (Autodesk's API help)."""
    doc = App.newDocument("Texts")
    parameters.add_user(doc, "Length", "mm", "10")
    parameters.add_user(doc, "Material", "text", "'Steel'")
    parameters.add_user(doc, "Size", "text", "if(Length < 20 mm; 'Short'; 'Long')")
    parameters.add_user(
        doc, "Words", "text", "'a ' + if(Material == 'Steel'; 'st ' + Length; if(Length > 1 in; 'x'; 'y'))"
    )

    def texts():
        found = {row["name"]: row["text"] for row in parameters.text_parameters(doc)}
        return found["Size"], found["Words"]

    check(texts() == ("Short", "a st 10"), "chosen", texts())
    parameters.set_user(doc, "Length", "30")
    parameters.set_user(doc, "Material", "'Brass; (new)'")
    check(texts() == ("Long", "a x"), "chosen again", texts())
    parameters.rename_user(doc, "Length", "Long_side")
    typed = {row["name"]: row["expression"] for row in parameters.text_parameters(doc)}
    check("if(Long_side < 20 mm" in typed["Size"], "a renamed parameter", typed)
    for text, words in (
        ("if(Long_side < 2; 'a')", "if is written like this"),
        ("if(Long_side < 2; 'a'; 'b'", "bracket"),
        ("if(Nope < 2; 'a'; 'b')", "Nope"),
    ):
        refused(lambda: parameters.set_user(doc, "Size", text), words, text)


def names_and_order():
    doc = App.newDocument("Order")
    for name, unit, text in (("b10", "mm", "5"), ("B2", "in", "1"), ("a", "", "7"), ("_a", "mm", "1")):
        parameters.add_user(doc, name, unit, text)
    refused(lambda: parameters.add_user(doc, "9a", "mm", "1"), "not a digit first", "9a")
    rows = parameters.user_rows(doc)
    order = lambda *how: [r["name"] for r in parameters.core.sorted_rows(rows, *how)]  # noqa: E731
    check(order("Name") == ["_a", "a", "B2", "b10"], "by name", order("Name"))
    check(order("Name", True) == ["b10", "B2", "a", "_a"], "the other way", order("Name", True))
    check(order("Value") == ["_a", "b10", "a", "B2"], "by value", order("Value"))


def pipe_sizes():
    """A pipe's sizes are in Change Parameters (they were not), and change it from there."""
    from fission180 import pipe

    doc = App.newDocument("Pipe")
    body = bodies.new_body(doc)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(50, 0, 0)))
    doc.recompute()
    step = pipe.make([(sketch, "Edge1")], {"section_size": 6.0, "hollow": True, "thickness": 1.0})
    doc.recompute()
    near(step.Shape.Volume, math.pi * (9 - 4) * 50, "the pipe")

    def rows():
        found = [r for r in parameters.model_parameters(doc) if r["owner"] == step.Label]
        return {r["parameter"]: r for r in found}

    labels = sorted(rows())
    check(labels == ["Distance (0 to 1)", "Section Size", "Section Thickness"], "listed", labels)
    parameters.add_user(doc, "Bore", "mm", "10")
    parameters.set_model(doc, rows()["Section Size"], "Bore")
    parameters.set_model(doc, rows()["Distance (0 to 1)"], "0.5")
    doc.recompute()
    near(step.Shape.Volume, math.pi * (25 - 16) * 25, "changed from the list")
    _path, options = pipe.read(step)
    check(options["expressions"].get("section_size") == "Bore", "its dialog shows it", options)
    near(options["distance"], 0.5, "and the distance")


def empty_intersection():
    """Two bodies in one place, a hair apart: Combine > Intersect gave nothing, without a word."""
    from fission180 import boolean_guard

    ring = Part.makeTorus(10, 2)
    for hair in (1e-3, 1e-5, 1e-6, 1e-7):
        got = boolean_guard.run(ring, [ring.translated(V(hair, 0, 0))], "intersect")
        near(got.Volume, ring.Volume, "rings %g mm apart" % hair, 1e-3)
    apart = boolean_guard.run(ring, [ring.translated(V(100, 0, 0))], "intersect")
    check(abs(apart.Volume) < 1e-9, "rings that do not touch share nothing", apart.Volume)


def coordinate_system():
    """CONSTRUCT > User Coordinate System in Fission 180's own dialog (it was FreeCAD's)."""
    from fission180 import construct

    doc = App.newDocument("Ucs")
    body = bodies.new_body(doc)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    doc.recompute()

    def named(kind, test):
        items = getattr(box.Shape, kind + ("es" if kind == "Vertex" else "s"))
        return ["%s%d" % (kind, i) for i, one in enumerate(items, 1) if test(one)][0]

    corner = named("Vertex", lambda v: (v.Point - V(40, 30, 10)).Length < 1e-6)
    right = named("Face", lambda f: f.CenterOfMass.x > 39.9)
    along_y = named("Edge", lambda e: abs(e.Length - 30) < 1e-6 and e.CenterOfMass.x > 39.9)

    def axes(ucs):
        rot = ucs.getGlobalPlacement().Rotation
        return [
            tuple(round(c, 6) + 0.0 for c in rot.multVec(v)) for v in (V(1, 0, 0), V(0, 0, 1))
        ]

    ucs = construct.make(body, "UCS", [(box, corner)])
    doc.recompute()
    check(ucs.TypeId == construct.UCS_TYPE and ucs.Label.startswith("UCS"), "made", ucs.Label)
    check((ucs.getGlobalPlacement().Base - V(40, 30, 10)).Length < 1e-9, "at the corner")
    check(axes(ucs) == [(1, 0, 0), (0, 0, 1)], "the design's directions", axes(ucs))
    box.Length = 50
    doc.recompute()
    check((ucs.getGlobalPlacement().Base - V(50, 30, 10)).Length < 1e-9, "it follows the corner")
    parameters.add_user(doc, "Lift", "mm", "5")
    values = {"slots": "zx", "angle_z": 90.0}
    construct.update(
        ucs, "UCS", [(box, corner), (box, right), (box, along_y)], values, formulas={"offset_z": "Lift"}
    )
    doc.recompute()
    way = axes(ucs)
    check(way[1] == (1, 0, 0), "Z square to the face picked", way)
    check(abs(way[0][2]) == 1, "X along the edge, turned by 90 about Z", way)
    check((ucs.getGlobalPlacement().Base - V(55, 30, 10)).Length < 1e-9, "Offset Z from a parameter")
    key, refs, _points, read, formulas = construct.read(ucs)
    check((key, len(refs), read["slots"]) == ("UCS", 3, "zx"), "read back", (key, refs, read))
    check(formulas == {"offset_z": "Lift"}, "and its formula", formulas)
    rows = {r["parameter"]: r for r in parameters.model_parameters(doc) if r["owner"] == ucs.Label}
    check(len(rows) == 6 and rows["Offset Z"]["expression"] == "Lift", "in Change Parameters", rows)
    refused(
        lambda: construct.make(
            body, "UCS", [(box, corner), (box, right), (box, right)], {"slots": "zx"}
        ),
        "same way",
        "one direction for two axes",
    )


PARTS = [coordinate_system, text_choices, names_and_order, pipe_sizes, empty_intersection]


def main():
    for part in PARTS:
        try:
            part()
        except Exception as exc:
            import traceback

            check(False, part.__name__, "%s\n%s" % (exc, traceback.format_exc()))
        for name in list(App.listDocuments()):
            try:
                App.closeDocument(name)
            except Exception:
                pass
    print("open lists check done %d" % _count[0], flush=True)
