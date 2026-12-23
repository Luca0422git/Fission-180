# SPDX-License-Identifier: LGPL-2.1-or-later
"""Geometry the 2026-12-21 hunts found and left, in real FreeCAD without a window
(Fission180Tests/unit/test_left_geometry_freecad.py runs it). Sizes are worked out here by
hand, never with the code under test.

1  A sweep or a pipe whose path is made tighter by a later change of its sketch runs through
   itself: the timeline's yellow note says so, and goes when the path is round enough again.
2  A step on a pattern's copy (a fillet, a sketch, constructions, one more step in between)
   stays with that copy: with fewer copies it says that what it was on is gone (it jumped to
   another copy), and it is back on its own when the count is. With another spacing, and in a
   design saved and opened again, it goes along; a face picked again is the one picked.
3  A pattern whose size follows a parameter that is 0 now names the parameter, in plain words.
5  The AI's "Bodies now:" (and get_design) leave out the copies of a mirror, pattern or paste the
   history marker stands before; roll_timeline to the end shows them again.
6  The straight edge a round part gets where it is cut in half is an edge like any other: drawn,
   measured, joined to, closed by Delete Face. A round face's own seam still is none.
7  check_design warns of a closed space inside a body, with its place and the step that made it.
8  The corner reliefs of a plate with four flanges: the part of before (2026-12-21's volumes and
   faces), without lofting the corners again when only the flanges' height changes.

Prints "left geometry OK|BAD <what>" per check and "left geometry done <n>".
"""

import math
import traceback

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("left geometry %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _bend(body, radius):
    """A half circle in XZ from the origin on, its radius a dimension."""
    path = body.newObject("Sketcher::SketchObject", "Path")
    path.Placement = App.Placement(V(), App.Rotation(V(1, 0, 0), 90))
    circle = Part.Circle(V(radius, 0, 0), V(0, 0, 1), radius)
    path.addGeometry(Part.ArcOfCircle(circle, 0, math.pi))
    path.addConstraint(Sketcher.Constraint("PointOnObject", 0, 3, -1))
    path.addConstraint(Sketcher.Constraint("Coincident", 0, 2, -1, 1))
    path.addConstraint(Sketcher.Constraint("Radius", 0, radius))
    return path


def tighter_paths():
    from fission180 import pipe, sweep, timeline_ops

    for kind, more in (
        ("sweep", {}),
        ("sweep", {"twist": 30}),
        ("sweep cut", {"operation": "cut"}),
        ("pipe", {}),
        ("pipe", {"hollow": True, "thickness": 1}),
        ("pipe cut", {"operation": "cut"}),
    ):
        doc = App.newDocument("lgTighter")
        body = doc.addObject("PartDesign::Body", "Body")
        if more.get("operation") == "cut":
            box = body.newObject("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 60, 40, 40
            box.Placement.Base = V(-20, -20, 0)
        path = _bend(body, 8)
        if kind.startswith("pipe"):
            doc.recompute()
            step = pipe.build(
                [(path, "Edge1")], dict({"section_size": 10, "operation": "join"}, **more)
            )
        else:
            disc = body.newObject("Sketcher::SketchObject", "Disc")
            disc.addGeometry(Part.Circle(V(), V(0, 0, 1), 5))
            doc.recompute()
            step = sweep.build(
                [(disc, "")], [(path, "Edge1")], [], dict({"operation": "join"}, **more)
            )
        said = []
        for radius in (8, 3, 5.5):
            path.setDatum(2, App.Units.Quantity("%s mm" % radius))
            doc.recompute()
            said.append(timeline_ops.problem(step))
        yellow = (
            said[1][0] == "warning" and "3.00 mm" in said[1][1] and "through itself" in said[1][1]
        )
        _print(
            said[0] == said[2] == ("", "") and yellow,
            "%s %s: its path made tighter and rounder again: %s" % (kind, more, said),
        )
        App.closeDocument(doc.Name)


# -- 2 --------------------------------------------------------------------------------------------
def _role(body, role):
    return next(f for f in body.Origin.OriginFeatures if getattr(f, "Role", "") == role)


def _plate(name, how):
    """A 240 x 240 x 10 plate about the origin with a round boss (radius 5, 8 high) at (30, 0)
    repeated 4 times: every 20 mm along X, or round the middle. `how` it is repeated decides
    which code repeats it: FreeCAD's own steps ("row", "ring"), Fission 180's ("formula",
    "faces")."""
    from fission180 import parameters, pattern

    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 240, 240, 10
    box.Placement.Base = V(-120, -120, 0)
    boss = body.newObject("PartDesign::Pad", "Boss")
    boss.Profile = _disc(body, 30, 0, 5, 10)
    boss.Length = 8
    doc.recompute()
    kind, options = "rectangular", {
        "objects": [(boss, "")],
        "direction": (_role(body, "X_Axis"), ""),
        "distance": 20.0,
        "quantity": 4,
        "distribution": "spacing",
    }
    if how == "ring":
        kind = "circular"
        options = {"objects": [(boss, "")], "axis": (_role(body, "Z_Axis"), ""), "quantity": 4}
    elif how == "formula":
        parameters.add_user(doc, "n", "", "4")
        options["expressions"] = {"quantity": "n"}
    elif how == "faces":
        options["pattern_type"] = "faces"
        options["objects"] = [
            (boss, "Face%d" % i) for i, f in enumerate(boss.Shape.Faces, 1) if f.CenterOfMass.z > 11
        ]
    pattern.build(kind, options)
    doc.recompute()
    return doc, body


def _disc(body, x, y, r, z):
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, z), App.Rotation())
    sketch.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r))
    return sketch


def _pattern(doc):
    from fission180 import pattern

    return next(o for o in doc.Objects if pattern.is_pattern(o))


def _set(doc, how, **values):
    """The dialog's OK with other values, or the parameter the count follows."""
    from fission180 import parameters, pattern

    if how == "formula" and "quantity" in values:
        parameters.set_user(doc, "n", str(values.pop("quantity")))
    if values:
        kind, options = pattern.read(_pattern(doc))
        options.update(values)
        pattern.build(kind, options, _pattern(doc))
    doc.recompute()


def _copy(how, count, k, step=20.0):
    if how == "ring":
        turn = 2 * math.pi * k / count
        return V(30 * math.cos(turn), 30 * math.sin(turn), 0)
    return V(30 + step * k, 0, 0)


def _named(shape, kind, test):
    elements = shape.Faces if kind == "Face" else shape.Edges
    return next("%s%d" % (kind, i) for i, e in enumerate(elements, 1) if test(e))


def _rim(at):
    return lambda e: e.Curve.TypeId == "Part::GeomCircle" and (e.Curve.Center - at).Length < 1e-6


def _wall(at):
    return lambda f: (
        f.Surface.TypeId == "Part::GeomCylinder"
        and (f.Surface.Center - at).cross(V(0, 0, 1)).Length < 1e-6
    )


def _top(at):
    return lambda f: f.Surface.TypeId == "Part::GeomPlane" and (f.CenterOfMass - at).Length < 1e-6


def _on_copy(doc, body, what, at):
    """A step on the boss that stands at `at`."""
    from fission180 import construct

    step = body.Tip
    if what == "axis after a step":
        step = body.newObject("PartDesign::Pad", "Side")
        step.Profile = _disc(body, -80, -80, 4, 10)
        step.Length = 3
        doc.recompute()
    on = step if what != "point on the body" else body
    top = at + V(0, 0, 18)
    if what == "fillet":
        made = body.newObject("PartDesign::Fillet", "Round")
        made.Base = (step, [_named(step.Shape, "Edge", _rim(top))])
        made.Radius = 1
    elif what == "sketch":
        made = body.newObject("Sketcher::SketchObject", "OnTop")
        made.AttachmentSupport = [(step, _named(step.Shape, "Face", _top(top)))]
        made.MapMode = "FlatFace"
        made.addGeometry(Part.Circle(V(), V(0, 0, 1), 2))
    elif what.startswith("axis"):
        made = construct.make(body, "AxisCylinder", [(on, _named(step.Shape, "Face", _wall(at)))])
    else:
        made = construct.make(body, "PointCenter", [(on, _named(step.Shape, "Edge", _rim(top)))])
    doc.recompute()
    return made


def _stands(step):
    """The middle of the boss the step is on now, None when it says its reference is gone."""
    from fission180 import timeline_ops

    lost = bool(timeline_ops.problem(step)[0])
    if step.TypeId in ("PartDesign::Line", "PartDesign::Point"):
        at = step.Placement.Base
        return None if lost else V(at.x, at.y, 0)
    linked, name = step.Base if step.TypeId == "PartDesign::Fillet" else step.AttachmentSupport[0]
    name = name if isinstance(name, str) else name[0]
    if lost or name.startswith("?"):
        return None if lost else V(0, 0, -1)
    at = linked.Shape.getElement(name).BoundBox.Center
    return V(at.x, at.y, 0)


def _there(got, want):
    if got is None or want is None:
        return got is want
    return (got - want).Length < 1e-5


def copies_are_called_alike():
    """FreeCAD tells elements of the same name apart by a random number (";D1f2"): no part of what a face is known by."""
    from fission180 import refind

    doc, body = _plate("lgAlike", "formula")
    _set(doc, "formula", quantity=5)
    shape = body.Tip.Shape
    pool = refind.pool_of(shape, body.Tip)
    tops = [i for i, f in enumerate(shape.Faces, 1) if f.BoundBox.ZMin > 17 and f.BoundBox.ZLength < 1e-6]
    made = {pool.origin(i) for i in tops}
    _print(len(tops) == 5 and len(made) == 1 and "" not in made, "the tops of five copies: made by the same curves %s" % sorted(made))
    old = {"m": ["Sketch.g1/FAC/G0XTR/D338", "Sketch.g2/D|Sketch.g3/DFT/SHL"], "v": refind.VERSION}
    _print(
        refind.origins_of(old) == ["Sketch.g1/FAC/G0XTR", "Sketch.g2|Sketch.g3/DFT"],
        "and that number left out of what was noted before: %s" % refind.origins_of(old),
    )


def copies_that_go():
    for how in ("row", "formula", "ring", "faces"):
        for what, k in (
            ("fillet", 2),
            ("sketch", 2),
            ("sketch", 1),
            ("axis", 3),
            ("axis after a step", 2),
            ("point on the body", 2),
        ):
            doc, body = _plate("lgCopies", how)
            made = _on_copy(doc, body, what, _copy(how, 4, k))
            wrong = [] if _there(_stands(made), _copy(how, 4, k)) else ["at first"]
            for count in (3, 2, 4, 1, 4):
                _set(doc, how, quantity=count)
                want = _copy(how, count, k) if k < count else None
                if not _there(_stands(made), want):
                    wrong.append("%d copies: %s, not %s" % (count, _stands(made), want))
            _print(not wrong, "%s: %s on copy %d follows it: %s" % (how, what, k, wrong or "yes"))
            App.closeDocument(doc.Name)


def copies_that_move():
    import os
    import tempfile

    doc, body = _plate("lgMoves", "row")
    made = [_on_copy(doc, body, what, V(70, 0, 0)) for what in ("sketch", "axis")]
    _set(doc, "row", distance=40.0)
    _print(all(_there(_stands(m), V(110, 0, 0)) for m in made), "20 to 40 mm apart: they go along")
    path = os.path.join(tempfile.mkdtemp(), "copies.FCStd")
    names = [m.Name for m in made]
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    made = [doc.getObject(name) for name in names]
    _set(doc, "row", quantity=2)
    _print(all(_stands(m) is None for m in made), "saved, opened, 2 copies: both say it is gone")
    # picked again on the copy that is left (the dialog's OK)
    step = _pattern(doc)
    sketch = made[0]
    from fission180 import sketch_plane

    sketch_plane.place(sketch, (step, _named(step.Shape, "Face", _top(V(70, 0, 18)))))
    doc.recompute()
    _print(_there(_stands(sketch), V(70, 0, 0)), "picked again on copy 1: %s" % _stands(sketch))
    _set(doc, "row", quantity=4)
    _print(_there(_stands(sketch), V(70, 0, 0)), "...and it stays there with 4 copies")
    # the other one, still waiting for its face: that taken away altogether is no trouble any more
    from fission180 import timeline_ops

    _set(doc, "row", quantity=2)
    sketch = doc.addObject("Sketcher::SketchObject", "Waits")
    step.getParentGeoFeatureGroup().addObject(sketch)
    sketch.AttachmentSupport = [(step, _named(step.Shape, "Face", _top(V(70, 0, 18))))]
    sketch.MapMode = "FlatFace"
    doc.recompute()
    _set(doc, "row", quantity=1)
    gone = bool(timeline_ops.problem(sketch)[0])
    sketch.AttachmentSupport = []
    doc.recompute()
    now = timeline_ops.problem(sketch)[0]
    _print(gone and not now, "its face gone (%s), then none picked: no warning (%s)" % (gone, now))
    App.closeDocument(doc.Name)


# -- 3 --------------------------------------------------------------------------------------------
def sizes_of_zero():
    from fission180 import parameters, pattern, timeline_ops

    for name, zero, more in (
        ("distance", "The distance must not be 0. It follows the parameter size", {}),
        (
            "distance",
            "The distance must not be 0. It follows the parameter size",
            {"suppressed": [1]},
        ),
        ("distance", "The distance must not be 0.", {"direction_type": "symmetric"}),
        ("distance2", "from size * 2, which gives 0", {"quantity2": 2, "distance2": 20.0}),
        ("angle", "The total angle must not be 0. It follows the parameter size", {}),
        ("quantity", "at least 1. It follows the parameter size", {}),
    ):
        doc, body = _plate("lgZero", "row")
        kind, options = pattern.read(_pattern(doc))
        unit, value = {"angle": ("deg", "90"), "quantity": ("", "3")}.get(name, ("mm", "20"))
        parameters.add_user(doc, "size", unit, value)
        options.update(more, expressions={name: "size * 2" if name == "distance2" else "size"})
        step = _pattern(doc)
        if name == "distance2":
            options["direction2"] = (_role(body, "Y_Axis"), "")
        if name == "angle":
            kind, step = "circular", None
            options.update(axis=(_role(body, "Z_Axis"), ""), circular_type="angle", angle=90.0)
        step = pattern.build(kind, options, step)
        doc.recompute()
        first = timeline_ops.problem(step)
        parameters.set_user(doc, "size", "0")
        doc.recompute()
        said = timeline_ops.problem(step)
        _print(
            first == ("", "") and said[0] == "error" and zero in said[1],
            "%s %s that becomes 0: %s" % (name, more, said[1]),
        )
        App.closeDocument(doc.Name)


# -- 5 --------------------------------------------------------------------------------------------
def bodies_at_the_marker():
    import json
    import os
    import re

    from fission180.ai import headless

    os.environ["FISSION180_AI_NAMES"] = "off"
    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            print("left geometry: %s: %s" % (tool, answer["text"][:300]), flush=True)
        return answer["text"]

    def listed(text):
        return text.partition("Bodies now: ")[2].count(" mm3, ")

    apart = {"direction": "X", "quantity": 3, "distance": 30, "distribution": "spacing"}
    for what, count, make in (
        ("a mirror's body", 2, lambda _c: call("mirror", bodies=["Body"], plane="YZ")),
        ("a pattern's bodies", 3, lambda _c: call("rectangular_pattern", bodies=["Body"], **apart)),
        (
            "a component pattern's copies",
            3,
            lambda c: call("pattern_components", component=c, kind="rectangular", **apart),
        ),
    ):
        call("new_design", name="Marker")
        call("primitive", kind="box", plane="XY", length=10, width=10, height=10)
        part = None
        if "component" in what:
            made = call("components_from_bodies", bodies=["Body"], label="Block")
            part = re.search(r"Its id is '([^']+)'", made).group(1)
        full = make(part)
        step = json.loads(call("get_timeline"))["steps"][-1]["id"]
        back = call("roll_timeline", before=step)
        design = len(json.loads(call("get_design"))["bodies"])
        end = call("roll_timeline", to="end")
        got = (listed(full), listed(back), design, listed(end))
        _print(
            got == (count, 1, 1, count),
            "%s: with it, before it, in get_design there, at the end again: %r" % (what, got),
        )
        App.closeDocument(App.ActiveDocument.Name)


# -- 6 --------------------------------------------------------------------------------------------
def half_round_edges():
    """A cylinder (OpenCASCADE closes it along a line at angle 0) cut in half right through
    that line by FreeCAD's Part Cut: a design made in FreeCAD, opened here (and what our own
    steps cut on the way to their result). A body's shape has the edge made anew: it is no
    seam to OpenCASCADE there."""
    import types

    import Part

    from fission180 import construct, delete_heal, drawing_depth, joints, measure, seam_edges

    def straight(face):
        return [e for e in face.Edges if e.Curve.TypeId == "Part::GeomLine"]

    def middles(edges):
        points = [e.valueAt((e.FirstParameter + e.LastParameter) / 2.0) for e in edges]
        return [{"kind": "midpoint", "point": p} for p in points]

    doc = App.newDocument("lgHalf")
    cylinder, box, cut = (doc.addObject("Part::" + k, k) for k in ("Cylinder", "Box", "Cut"))
    cylinder.Radius, cylinder.Height = 5.0, 10.0
    box.Length, box.Width, box.Height = 20.0, 20.0, 20.0
    box.Placement = App.Placement(V(-10, -20, -5), App.Rotation())
    cut.Base, cut.Tool = cylinder, box
    doc.recompute()
    whole = cylinder.Shape
    side = next(f for f in whole.Faces if f.Surface.TypeId == "Part::GeomCylinder")
    _print(
        len(seam_edges.hidden_of(cylinder)) == 1 and abs(measure.perimeter(side) - 62.832) < 0.01,
        "a whole round part's seam is no edge: %s hidden" % len(seam_edges.hidden_of(cylinder)),
    )
    half = cut.Shape
    side = next(f for f in half.Faces if f.Surface.TypeId == "Part::GeomCylinder")
    lines = straight(side)
    _print(
        len(lines) == 2 and any(e.isSeam(side) for e in lines),
        "the half round part has two straight edges, one a seam to OpenCASCADE",
    )
    _print(
        not seam_edges.hidden_of(cut)
        and not any(seam_edges.is_hidden(cut, "Edge%d" % n) for n in range(1, len(half.Edges) + 1)),
        "every edge of the half round part can be seen and picked",
    )
    around = measure.perimeter(side)
    _print(abs(around - 51.416) < 0.01, "its round face's perimeter: %.3f" % around)
    spots = joints._face_keypoints(half, side, middles(side.Edges))
    _print(len(spots) == 4, "a joint finds the middle of all 4 edges: %d" % len(spots))
    flat = max(
        (f for f in half.Faces if f.Surface.TypeId == "Part::GeomPlane"), key=lambda f: f.Area
    )
    gap = delete_heal._gap(half, [flat])[1]
    _print(len(gap) == 4, "the gap of a deleted flat side has 4 edges: %d" % len(gap))
    joins = [drawing_depth._smooth_join(half, side, e) for e in lines]
    _print(joins == [False, False], "a section view draws both straight edges: %r" % joins)
    skin = types.SimpleNamespace(Shape=Part.Shell([side]))
    taken = [construct.seam_face(skin, "Edge%d" % n) for n in range(1, 5)]
    _print(
        taken == [None] * 4, "a half round surface's edges are not taken for the face: %r" % taken
    )
    App.closeDocument(doc.Name)


# -- 7 --------------------------------------------------------------------------------------------
def closed_spaces():
    import json

    from fission180.ai import headless

    host = headless.HeadlessHost()

    def warned():
        text = headless.call("check_design", {"interference": False}, host)["text"]
        found = json.loads(text[text.index("{") :])["warnings"]
        return " ".join(w for w in found if "closed space" in w)

    headless.call("new_design", {"name": "Hollow"}, host)
    doc = App.ActiveDocument
    body = doc.getObject("Body")

    def step(kind, label, at, **sizes):
        made = body.newObject("PartDesign::" + kind, label)
        for name, value in sizes.items():
            setattr(made, name, value)
        made.Placement = App.Placement(V(*at), App.Rotation())
        doc.recompute()

    step("AdditiveBox", "Block", (0, 0, 0), Length=40, Width=40, Height=20)
    said = warned()
    _print(not said, "a plain block has no closed space: %s" % said)
    step("SubtractiveCylinder", "Pocket", (20, 20, 5), Radius=5, Height=10)
    said = warned()
    _print(
        "a closed space" in said and "785.4 mm3 at (20, 20, 10) mm" in said and "(Pocket)" in said,
        "a cut that does not come out: %s" % said,
    )
    step("SubtractiveSphere", "Ball", (5, 5, 10), Radius=2)
    said = warned()
    _print("2 closed spaces" in said and "(Ball)" in said, "a second one: %s" % said)
    step("SubtractiveCylinder", "Vent", (20, 20, -1), Radius=1, Height=10)
    said = warned()
    _print(
        "a closed space" in said and "(Ball)" in said and "(Pocket)" not in said,
        "the first one opened: %s" % said,
    )
    App.closeDocument(doc.Name)


# -- 8 --------------------------------------------------------------------------------------------
def _is(face, kind):
    return kind in face.Surface.TypeId


def corner_reliefs():
    from fission180 import sheetmetal_relief as relief
    from Fission180Tests.golden.builder import Builder

    lofts, tools = [], []
    real_piece, real_tools = relief._bend_piece, relief.corner_tools

    def piece(*args):
        lofts.append(1)
        return real_piece(*args)

    def corner(*args):
        tools.append(real_tools(*args))
        return tools[-1]

    relief._bend_piece, relief.corner_tools = piece, corner
    relief._KEPT.clear()
    edges = [[120, 40, 1], [60, 80, 1], [0, 40, 1], [60, 0, 1]]
    square = {"override_corner_relief": True, "corner_shape": "square", "corner_size": 4.0}
    tight = {"override_bend_radius": True, "bend_radius": 0.05}
    try:
        # (four corners, two bends each: the same corner turned is worked out once; a round
        # relief takes 4 x 0.09896 more since it goes on to the bends' ends, _tips)
        for what, options, volume, faces, made in (
            ("round", {"height": 20}, 17116.1624, 58, 2),
            ("round, higher flanges", {"height": 25}, 19067.8781, 58, 0),
            ("square", dict(square, height=20), 17106.3428, 62, 2),
            ("round, a bend radius of 0.05", dict(tight, height=20), 17279.7441, 50, 2),
        ):
            del lofts[:], tools[:]
            part = App.newDocument("lgFlange")
            other = Builder(part)
            other.run(
                {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 120, 80]}]}
            )
            other.run({"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"})
            other.run(
                {"op": "sf_flange", "id": "f2", "kind": "edge", "edges": edges, "options": options}
            )
            shape = other.shape()
            got = (round(shape.Volume, 3), len(shape.Faces), shape.isValid(), len(lofts))
            _print(
                abs(shape.Volume - volume) < 0.002 and got[1:] == (faces, True, made),
                "%s: volume, faces, valid, bends lofted %r" % (what, got),
            )
            App.closeDocument(part.Name)
        # (a corner's pieces are joined: of each of its two bends only the round outline is free-form)
        ends = [sum(_is(f, "BSpline") for f in t.Faces) for all_of in tools for t in all_of]
        _print(ends == [2] * 4, "the bends' pieces are cylinders inside and outside: %s" % ends)
    finally:
        relief._bend_piece, relief.corner_tools = real_piece, real_tools


CASES = [
    tighter_paths,
    copies_are_called_alike,
    copies_that_go,
    copies_that_move,
    sizes_of_zero,
    bodies_at_the_marker,
    half_round_edges,
    closed_spaces,
    corner_reliefs,
]


def main():
    from fission180 import picks

    picks.install()  # (the window does)
    for case in CASES:
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s: %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("left geometry done %d" % _checks["n"], flush=True)
