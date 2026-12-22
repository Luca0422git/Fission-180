# SPDX-License-Identifier: LGPL-2.1-or-later
"""The items the hunt and parity reports still listed as open (2026-12-22), one part each.
Prints "open lists check BAD ..." for each failure and "... done N" at the end.
"""

import math
import os
import tempfile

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


def construction_patterns():
    """Pattern Type Construction Geometry: planes, axes and points repeated and mirrored."""
    from fission180 import construct, construct_pattern, pattern, timeline_ops

    doc = App.newDocument("Rows")
    doc.UndoMode = 1
    body = bodies.new_body(doc)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 100, 30, 10
    doc.recompute()
    axis = {o.Role: o for o in body.Origin.OriginFeatures}
    right = ["Face%d" % i for i, f in enumerate(box.Shape.Faces, 1) if f.CenterOfMass.x > 99.9][0]
    corner = ["Vertex%d" % i for i, v in enumerate(box.Shape.Vertexes, 1) if v.Point.Length < 1e-6][0]
    plane = construct.make(body, "OffsetPlane", [(axis["YZ_Plane"], "")], {"distance": 10.0})
    point = construct.make(body, "PointVertex", [(box, corner)])
    doc.recompute()
    doc.clearUndos()

    def places(step):
        found = [d.getGlobalPlacement().Base for d in construct_pattern.copies(step)]
        return [tuple(round(c, 6) + 0.0 for c in p) for p in found]

    parameters.add_user(doc, "Many", "", "3")
    options = {
        "pattern_type": "construction",
        "objects": [(plane, ""), (point, "")],
        "direction": (axis["X_Axis"], ""),
        "quantity": 3,
        "distance": 20.0,
        "distribution": "spacing",
        "expressions": {"quantity": "Many"},
    }
    doc.openTransaction("Pattern")
    step = pattern.build("rectangular", options)
    doc.recompute()
    doc.commitTransaction()
    want = [(30, 0, 0), (20, 0, 0), (50, 0, 0), (40, 0, 0)]
    check(sorted(places(step)) == sorted(want), "a plane and a point, twice each", places(step))
    kinds = sorted(d.TypeId for d in construct_pattern.copies(step))
    check(kinds == ["PartDesign::Plane"] * 2 + ["PartDesign::Point"] * 2, "of their kind", kinds)
    normal = construct_pattern.copies(step)[0].getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
    check(abs(abs(normal.x) - 1) < 1e-9, "a copied plane looks the same way", normal)
    names = [i.name for i in timeline_ops.timeline(doc).items]
    check(step.Name in names and len(names) == 4, "one step in the timeline", names)
    construct.update(plane, "OffsetPlane", [(axis["YZ_Plane"], "")], {"distance": 12.0})
    doc.recompute()
    check((32, 0, 0) in places(step), "the copies follow the original", places(step))
    parameters.set_user(doc, "Many", "5")
    doc.recompute()
    pattern._follow_components(doc)
    doc.recompute()
    check(len(places(step)) == 8, "and a quantity from a parameter", places(step))
    kind, read = pattern.read(step)
    check(kind == "rectangular" and read["pattern_type"] == "construction", "read back", read)
    check([o.Name for o, _s in read["objects"]] == [plane.Name, point.Name], "with its objects")
    changed = dict(read, expressions={}, quantity=2, suppressed=[])
    step = pattern.build("rectangular", changed, feature=step)
    doc.recompute()
    check(len(places(step)) == 2, "edited to two", places(step))
    # a sketch on a copy keeps standing when the pattern goes
    copy = [d for d in construct_pattern.copies(step) if d.TypeId == "PartDesign::Plane"][0]
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport, sketch.MapMode = [(copy, "")], "FlatFace"
    doc.recompute()
    check(abs(sketch.getGlobalPlacement().Base.x - 32) < 1e-6, "a sketch on a copy", sketch.Placement)
    count = len(doc.Objects)
    timeline_ops.delete(doc, [step.Name])
    check(len(doc.Objects) == count - 5, "Delete takes the copies along", count - len(doc.Objects))
    check(not [o for o in doc.Objects if "Invalid" in o.State], "and breaks nothing")
    doc.undo()
    doc.recompute()
    step = [o for o in doc.Objects if construct_pattern.is_construction_pattern(o)][0]
    check(len(places(step)) == 2, "Undo brings them back", places(step))

    slanted = construct.make(body, "PlaneAtAngle", [(axis["Z_Axis"], "")], {"angle": 30.0})
    doc.recompute()
    mirror = pattern.build(
        "mirror",
        {"pattern_type": "construction", "objects": [(slanted, ""), (point, "")], "plane": (box, right)},
    )
    doc.recompute()
    check((200, 0, 0) in places(mirror), "a mirrored point", places(mirror))
    before = slanted.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
    copy = [d for d in construct_pattern.copies(mirror) if d.TypeId == "PartDesign::Plane"][0]
    after = copy.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
    check((after - V(-before.x, before.y, before.z)).Length < 1e-9, "a mirrored plane", (before, after))
    box.Length = 80
    doc.recompute()
    check((160, 0, 0) in places(mirror), "it follows the mirror plane", places(mirror))
    ring = pattern.build(
        "circular",
        {
            "pattern_type": "construction",
            "objects": [(plane, "")],
            "axis": (axis["Z_Axis"], ""),
            "quantity": 4,
        },
    )
    doc.recompute()
    check((0, 12, 0) in places(ring) and len(places(ring)) == 3, "round an axis", places(ring))
    path = os.path.join(tempfile.mkdtemp(), "Rows.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.getObject("Box").Length = 60
    doc.recompute()
    mirror = doc.getObject("Mirror")
    check((120, 0, 0) in places(mirror), "saved, opened and changed", places(mirror))


def derived_rename():
    """A derived parameter renamed in its design: the Derive follows, formulas on it too."""
    from fission180 import derive

    folder = tempfile.mkdtemp()
    source = App.newDocument("Source")
    parameters.add_user(source, "Width", "mm", "10")
    parameters.add_user(source, "Depth", "mm", "4")
    source.saveAs(os.path.join(folder, "Source.FCStd"))
    doc = App.newDocument("Target")
    doc.saveAs(os.path.join(folder, "Target.FCStd"))
    master = derive.derive(doc, derive.read_source(source.FileName), ["parameter:Width", "parameter:Depth"])
    parameters.add_user(doc, "Double", "mm", "Width * 2")
    parameters.rename_user(source, "Width", "Breadth")
    parameters.rename_user(source, "Breadth", "Span")
    parameters.set_user(source, "Span", "25")
    source.save()
    gone = derive.update(master)
    doc.recompute()
    names = parameters.derived_names(doc)
    check(gone == [], "nothing is said to be gone", gone)
    check(sorted(names) == ["Depth", "Span"], "it has the new name", names)
    near(doc.getObject("Parameters").Double.Value, 50.0, "a formula on it follows")
    check("parameter:Span" in master.Items, "the Derive's list", master.Items)
    parameters.set_user(source, "Span", "30")
    source.save()
    derive.update(master)
    doc.recompute()
    near(doc.getObject("Parameters").Double.Value, 60.0, "and later changes come in")
    parameters.remove_user(source, "Depth")
    source.save()
    check(derive.update(master) == ["parameter:Depth"], "a deleted one is still said to be gone")


def text_in_another_design():
    """A sketch Text copied into another design brings the parameters its words name."""
    from fission180 import design_paste, text

    one = App.newDocument("One")
    parameters.add_user(one, "Size", "mm", "12")
    parameters.add_user(one, "Rev", "text", "'B'")
    parameters.add_user(one, "Tag", "text", "'R' + Rev + if(Size > 10 mm; ' big'; ' small')")
    parameters.add_user(one, "Unused", "mm", "1")
    body = one.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    item = text.make(sketch, dict(text.default_spec(), text="Tag + ' / ' + Rev", width=80.0, frame_height=20.0))
    one.recompute()
    was = item.ResolvedText
    two = App.newDocument("Two")
    parameters.add_user(two, "Rev", "text", "'Z'")
    names = {}
    copied = design_paste.copy_between(two, [body], names)[0]
    two.recompute()
    made = [o for o in two.Objects if text.is_text(o)]
    check(len(made) == 1 and copied.Document is two, "the text is copied", made)
    check(made[0].ResolvedText == was == "RB big / B", "it says the same", (was, made[0].ResolvedText, made[0].Text))
    check(sorted(parameters.own_names(two)) == ["Rev", "Rev_1", "Size", "Tag"], "its parameters", parameters.own_names(two))
    check(names == {"Rev": "Rev_1", "Size": "Size", "Tag": "Tag"}, "the names here", names)


def crowded_copies():
    """60 holes over each other are drawn light and warned of; far apart, however deep, not."""
    from fission180 import pattern_light

    def moves(step, count=59):
        return [App.Matrix(1, 0, 0, step * i, 0, 1, 0, 0, 0, 0, 1, 0) for i in range(1, count + 1)]

    wall = [f for f in Part.makeCylinder(3, 10).Faces if f.Surface.TypeId == "Part::GeomCylinder"]
    deep = [f for f in Part.makeCylinder(1.5, 100).Faces if f.Surface.TypeId == "Part::GeomCylinder"]
    check(pattern_light.crowded(wall, moves(0.7)), "60 holes 0.7 mm apart")
    check(not pattern_light.crowded(wall, moves(6.0)), "side by side")
    check(not pattern_light.crowded(deep, moves(10.0, 300)), "300 deep holes 10 mm apart")
    check(not pattern_light.crowded(wall, moves(0.7, 10)), "only ten")
    check(not pattern_light.crowded([], moves(0.7)), "nothing picked")


def microns():
    """250 microns, as Fusion's unit list has it."""
    doc = App.newDocument("Small")
    parameters.add_user(doc, "Gap", "mm", "250 micron")
    parameters.add_user(doc, "Two", "mm", "1 mm + 2.5 microns")
    held = doc.getObject("Parameters")
    near(held.Gap.Value, 0.25, "250 micron")
    near(held.Two.Value, 1.0025, "in a sum")


PARTS = [crowded_copies, microns, text_in_another_design, derived_rename, construction_patterns, coordinate_system, text_choices, names_and_order, pipe_sizes, empty_intersection]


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
