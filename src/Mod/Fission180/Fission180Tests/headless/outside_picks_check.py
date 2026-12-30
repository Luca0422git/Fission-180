# SPDX-License-Identifier: LGPL-2.1-or-later
"""What stands on a face or an edge of a body without being a step of it keeps that face after a
big early edit: a milling setup and its operations, a section analysis, a pattern of components
(real FreeCAD, no window; run by Fission180Tests/unit/test_outside_picks_freecad.py). Prints
"outside BAD <what>" for every failed check and "outside done <n>" at the end.

The body ends with a step that keeps no element names (a Press Pull): FreeCAD itself then keeps such
a pick by its number alone, and a toolpath was silently on another face after the edit.

Also: a Revolve about an upright edge, and what stands on the walls of a Shell that turns from Inside
to Outside; a boss's sketch put on
another face or plane; and that a closed design leaves nothing behind for the next one of its name.
"""

import math
import os
import shutil
import tempfile
import traceback

import FreeCAD as App
import Part as P

from Fission180Tests.headless.edits_kept_check import (
    UP,
    X,
    circle,
    disc,
    extrude,
    face,
    fillet,
    line,
    rect,
    sketch,
)

V = App.Vector
KINDS = {"Face": "Faces", "Edge": "Edges", "Vertex": "Vertexes"}
_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\noutside %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _build():
    """A plate 80 x 50 x 20 with a pocket (40..70 x 10..40, 8 deep) and a hole (15, 25, radius 4),
    its right side pushed out 2 mm by a Press Pull."""
    from fission180 import doc_epoch, picks, timeline_ops
    from fission180.ai import ops  # noqa: F401  (every step kind registered)
    from Fission180Tests.golden.builder import Builder

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    b = Builder(App.newDocument("Outside"))
    b.doc.UndoMode = 1
    for step in (
        sketch("base", "XY", [rect("r", 0, 0, 80, 50)]),
        extrude("plate", "base", 20),
        sketch("in", "XY", [rect("q", 40, 10, 70, 40)], 20, face(UP, z=20)),
        extrude("pocket", "in", 8, "cut", flip=True),
        sketch("spot", "XY", [disc("c", 15, 25, 4)], 20, face(UP, z=20)),
        extrude("hole", "spot", 40, "cut", flip=True),
        {"op": "press_pull", "id": "pp", "distance": 2, "faces": face(X, x=80)},
    ):
        b.run(step)
    timeline_ops.recompute(b.doc)
    return b


def _find(shape, kind, test):
    for i, element in enumerate(getattr(shape, KINDS[kind]), 1):
        if test(element):
            return "%s%d" % (kind, i)
    raise ValueError("no such %s" % kind)


def _flat(way, **at):
    """The flat face looking `way` at x, y or z."""

    way = V(*way)

    def test(f):
        if not isinstance(f.Surface, P.Plane) or (f.normalAt(0, 0) - way).Length > 1e-6:
            return False
        return all(abs(getattr(f.CenterOfMass, k) - v) < 1e-4 for k, v in at.items())

    return test


def _rim(z):
    def test(e):
        c = getattr(e, "Curve", None)
        return isinstance(c, P.Circle) and abs(c.Center.z - z) < 1e-4 and abs(c.Radius - 4) < 1e-4

    return test


def _stand(b):
    """What stands on the plate: a setup (up: its top face, along: its front edge, zero: a corner),
    a Pocket on the pocket's floor, a Contour round the hole, a section on the right side, a circle
    of pegs about the hole."""
    from fission180 import manufacture, pattern, section, selection_sets, simulation

    doc = b.doc
    body = b.objects["base"].getParentGeoFeatureGroup()
    shape = body.Shape
    out = {}
    front = _find(shape, "Edge", _straight(X, y=0, z=20))
    corner = _find(shape, "Vertex", lambda v: (v.Point - V(0, 0, 20)).Length < 1e-4)
    out["setup"] = manufacture.create_setup(
        doc,
        {"wcs": {"orientation": "z_x", "origin": "selected"}},
        [body],
        z=[(body, _find(shape, "Face", _flat(UP, z=20)))],
        x=[(body, front)],
        point=[(body, corner)],
    )
    floor = _find(shape, "Face", _flat(UP, z=12))
    out["pocket"] = manufacture.add_operation(out["setup"], "pocket2d", [(body, floor)])
    out["contour"] = manufacture.add_operation(
        out["setup"], "contour2d", [(body, _find(shape, "Edge", _rim(20)))]
    )
    out["section"] = section.make(doc, (body, _find(shape, "Face", _flat(X, x=82))))
    study = simulation.create_study(doc, study_bodies=[body])
    side = _find(shape, "Face", _flat(X, x=82))
    out["fixed"] = simulation.add_item(study, "constraint", "fixed", [(body, side)])
    out["force"] = simulation.add_item(
        study, "load", "force", [(body, floor)], {"magnitude": 100.0}
    )
    rim = _find(shape, "Edge", _rim(20))
    out["set"] = selection_sets.create(doc, [(body, floor), (body, rim)])
    b.run(sketch("peg_s", "XY", [disc("p", 35, 25, 2)]))
    b.run(extrude("peg", "peg_s", 5, operation="new_body"))
    b.run({"op": "components_from_bodies", "id": "k", "bodies": ["peg"], "label": "Peg"})
    out["pegs"] = pattern.build(
        "circular",
        {
            "pattern_type": "components",
            "objects": [(b.objects["k"], "")],
            "axis": (body, _find(body.Shape, "Edge", _rim(20))),
            "quantity": 4,
        },
    )
    doc.recompute()
    return body, out


def _straight(way, **at):
    way = V(*way)

    def test(e):
        if not isinstance(getattr(e, "Curve", None), P.Line) or len(e.Vertexes) != 2:
            return False
        a, b = (v.Point for v in e.Vertexes)
        if abs(abs((b - a).normalize().dot(way)) - 1) > 1e-6:
            return False
        return all(abs(getattr((a + b) * 0.5, k) - v) < 1e-4 for k, v in at.items())

    return test


def _look(what, body, out, p):
    """Everything still on its own face: p = the plate's length, width, height, the hole's x."""
    w, d, h, hole = p["w"], p["d"], p["h"], p["hole"]
    shape = body.Shape

    def one(value):
        entry = value[0] if isinstance(value, list) else value
        sub = entry[1][0] if isinstance(entry[1], (list, tuple)) else entry[1]
        try:
            return sub, shape.getElement(sub)
        except Exception:
            return sub, None

    def check(name, value, good, tell):
        sub, element = one(value)
        try:
            fine = element is not None and bool(good(element))
            detail = (sub, tell(element) if element is not None else None)
        except Exception as exc:
            fine, detail = False, (sub, repr(exc))
        _say(fine, "%s: %s" % (what, name), detail)

    middle = lambda e: e.CenterOfMass  # noqa: E731
    check("the setup looks along the top", out["setup"].CamZ, _flat(UP, z=h), middle)
    check("...along the front edge", out["setup"].CamX, _straight(X, y=0, z=h), middle)
    if p.get("corner", True):
        check(
            "...from its corner", out["setup"].CamPoint,
            lambda v: (v.Point - V(0, 0, h)).Length < 1e-4, lambda v: v.Point,
        )  # fmt: skip
    else:
        _say(one(out["setup"].CamPoint)[1] is None, "%s: ...whose corner is gone" % what,
             one(out["setup"].CamPoint))  # fmt: skip
    check("the pocket is milled in its floor", out["pocket"].References, _flat(UP, z=h - 8), middle)
    check(
        "the contour goes round the hole", out["contour"].References,
        lambda e: _rim(h)(e) and abs(e.Curve.Center.x - hole) < 1e-4, middle,
    )  # fmt: skip
    check("the section stands on the right side", out["section"].Plane, _flat(X, x=w + 2), middle)
    cut = out["section"].CutPlacement.Base
    _say(abs(cut.x - (w + 2)) < 1e-4, "%s: ...and cuts there" % what, cut)
    check(
        "the pegs go round the hole", out["pegs"].Axis,
        lambda e: _rim(h)(e) and abs(e.Curve.Center.x - hole) < 1e-4, middle,
    )  # fmt: skip
    from fission180 import selection_sets, simulation

    for name, key, good in (
        ("the fixed face of the study is the right side", "fixed", _flat(X, x=w + 2)),
        ("the force of the study is on the pocket's floor", "force", _flat(UP, z=h - 8)),
    ):
        found = simulation.resolve_picks(out[key])
        check(name, (body, [(found[0][1] or ["?"])[0]]), good, middle)
    held = dict((sub[:4], sub) for _obj, sub in selection_sets.members(out["set"]))
    floor = (body, [held.get("Face", "?")])
    check("the set holds the pocket's floor", floor, _flat(UP, z=h - 8), middle)
    check(
        "...and the hole's rim",
        (body, [held.get("Edge", "?")]),
        lambda e: _rim(h)(e) and abs(e.Curve.Center.x - hole) < 1e-4,
        middle,
    )
    moves = [m.multVec(V(hole + 20, 25, 0)) for m in out["pegs"].Moves]
    want = V(hole - 20, 25, 0)  # (the peg opposite the first)
    _say(
        any((m - want).Length < 1e-4 for m in moves),
        "%s: ...each at its place" % what, moves,
    )  # fmt: skip


def _outline(s, corners):
    """The outline drawn again from nothing: its lines deleted, new ones drawn."""
    s.deleteAllGeometry()
    for a, z in zip(corners, corners[1:] + corners[:1]):
        s.addGeometry(P.LineSegment(V(a[0], a[1], 0), V(z[0], z[1], 0)), False)


def _wider(b, p):
    p.update(w=120, d=60)
    _outline(b.objects["base"], [(0, 0), (120, 0), (120, 60), (0, 60)])


def _hole_before(b, p):
    b.objects["base"].addGeometry(P.Circle(V(30, 42, 0), V(0, 0, 1), 3), False)


def _corner_cut(b, p):
    p.update(corner=False)
    _outline(b.objects["base"], [(0, 12), (12, 0), (80, 0), (80, 50), (0, 50)])


def _far_corner_cut(b, p):
    _outline(b.objects["base"], [(0, 0), (80, 0), (80, 50), (12, 50), (0, 38)])


def _thicker(b, p):
    p.update(h=30)
    b.objects["plate"].Length = 30


EDITS = (
    ("a hole before it", _hole_before),
    ("wider, drawn again", _wider),
    ("a far corner cut off", _far_corner_cut),
    ("its corner cut off", _corner_cut),
    ("thicker", _thicker),
    ("a hole before it, reopened", _hole_before),
)
REOPENED = ("a hole before it, reopened",)


def _reopened(b, body, out):
    """The design saved, closed and opened again."""
    doc = b.doc
    folder = tempfile.mkdtemp()
    try:
        path = os.path.join(folder, "outside.FCStd")
        doc.saveAs(path)
        steps = {name: obj.Name for name, obj in b.objects.items()}
        rest = {name: obj.Name for name, obj in out.items()}
        there = body.Name
        App.closeDocument(doc.Name)
        b.doc = App.openDocument(path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    b.doc.UndoMode = 1
    b.objects = {name: b.doc.getObject(had) for name, had in steps.items()}
    return b.doc.getObject(there), {name: b.doc.getObject(had) for name, had in rest.items()}


def _off_and_on():
    """The hole suppressed: what stood on its rim says so, in words; switched on again, all is back.
    A setup whose corner is gone says that too."""
    from fission180 import manufacture, timeline_ops

    b = _build()
    body, out = _stand(b)
    p = {"w": 80, "d": 50, "h": 20, "hole": 15}
    timeline_ops.suppress(b.doc, [b.objects["hole"].Name])
    for name, key, prop in (("contour", "contour", "References"), ("pegs", "pegs", "Axis")):
        value = getattr(out[key], prop)
        sub = (value[0] if isinstance(value, list) else value)[1][0]
        _say(sub.startswith("?"), "the hole off: the %s lost its rim" % name, value)
    said = timeline_ops.problem(out["pegs"])[1]
    _say("edge is gone" in said and "?" not in said, "the hole off: the pegs say so", said)
    timeline_ops.unsuppress(b.doc, [b.objects["hole"].Name])
    _look("the hole off and on", body, out, p)
    _corner_cut(b, p)
    b.doc.recompute()
    timeline_ops.settle(b.doc)
    try:
        manufacture.frame(out["setup"])
        said = "nothing"
    except manufacture.CamError as exc:
        said = str(exc)
    _say("origin is gone" in said, "the setup says that its corner is gone", said)
    App.closeDocument(b.doc.Name)


def _turned_volume(w):
    """A plate w x 50 x 10; its side turned out 30 degrees about its lower edge (a sector of radius
    10, 50 long); a rib 5 x 14 x 6; the rib's end, 5 wide, turned about the upright line through
    (40, 10) until it points at the plate's corner (w, 0)."""
    side = 0.5 * 10**2 * math.pi / 6 * 50
    end = 0.5 * 5**2 * (math.pi - math.atan2(10, w - 40)) * 6
    return w * 50 * 10 + side + 5 * 14 * 6 + end


def _revolves(older):
    """Faces and edges of the part as the profile, the axis and the end of a Revolve. `older`: a design
    saved before the hidden helpers of a Revolve held links to them."""
    from fission180 import doc_epoch, picks, timeline_ops
    from Fission180Tests.headless.edits_kept_check import line

    what = "revolves%s: " % (", an older design" if older else "")
    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    from fission180.ai import ops  # noqa: F401
    from Fission180Tests.golden.builder import Builder

    b = Builder(App.newDocument("Turned"))
    b.doc.UndoMode = 1
    for step in (
        sketch("base", "XY", [rect("r", 0, 0, 80, 50)]),
        extrude("plate", "base", 10),
        {"op": "sf_revolve", "id": "side", "face": face(X, x=80),
         "axis": {"edge": line([0, 1, 0], x=80, z=0)}, "angle": 30, "operation": "join"},
        sketch("ribs", "XY", [rect("q", 35, 10, 40, 24)], 10, face(UP, z=10)),
        extrude("rib", "ribs", 6),
        {"op": "sf_revolve", "id": "end", "face": face([0, -1, 0], y=10, z=13),
         "axis": {"edge": line(UP, x=40, y=10, z=13)}, "type": "to", "to": {"vertex": [80, 0, 10]},
         "operation": "join"},
    ):  # fmt: skip
        b.run(step)
    timeline_ops.recompute(b.doc)
    body = b.objects["base"].getParentGeoFeatureGroup()

    def right(name, w):
        said = [
            timeline_ops.problem(o)[1] for o in b.objects.values() if timeline_ops.problem(o)[0]
        ]
        volume, want = body.Shape.Volume, _turned_volume(w)
        _say(abs(volume - want) < 1e-6 * want and not said, what + name, (volume, want, said))

    right("as built", 80)
    held = [(o, p) for o in b.doc.Objects for p in o.PropertiesList if p.startswith("Picked")]
    kept = [(o.Name, p, bool(getattr(o, p))) for o, p in held]
    _say(sum(one[2] for one in kept) >= 4, what + "they hold their picks", kept)
    if older:
        for obj, prop in held:
            setattr(obj, prop, [])
        body, _none = _reopened(b, body, {})
        for name in ("side", "end"):
            b.objects[name].touch()
        b.doc.recompute()
        timeline_ops.settle(b.doc)
        right("opened", 80)
    for w in (160, 65):
        b.doc.openTransaction("wider")
        _outline(b.objects["base"], [(0, 0), (w, 0), (w, 50), (0, 50)])
        b.doc.recompute()
        timeline_ops.settle(b.doc)
        b.doc.commitTransaction()
        right("%d long, drawn again" % w, w)
        b.doc.undo()
        timeline_ops.recompute(b.doc)
        right("%d undone" % w, 80)
    App.closeDocument(b.doc.Name)


QUICK = os.environ.get("FISSION180_OUTSIDE")  # "revolves": only those


def _shell_turned():
    """An open box 80 x 50 x 20 with a peg outside on a wall (5 long), a foot under the floor (1), a post on
    the floor (6) and its rim; the Shell goes from Inside to Both and Outside, and back: every one
    stays on its side of the wall. Volumes worked out by hand."""
    from Fission180Tests.headless import hard_edits as h
    from Fission180Tests.headless.edits_kept_check import (
        DOWN, UP, X, circle, disc, extrude, face, fillet, rect, sketch
    )  # fmt: skip

    b = h.build("Turned", [
        sketch("s1", "XY", [rect("r", 0, 0, 80, 50)]), extrude("e1", "s1", 20, "new_body"),
        {"op": "sf_shell", "id": "sh", "faces": face(UP, z=20), "inside": 2},
        sketch("s2", "YZ", [disc("peg", 25, 10, 3)], 80, face(X, x=80)), extrude("e2", "s2", 5),
        sketch("s3", "XY", [rect("foot", 10, 10, 30, 20)], 0, face(DOWN, z=0)),
        extrude("e3", "s3", 1, flip=True),
        sketch("s4", "XY", [disc("post", 50, 25, 4)], 2, face(UP, z=2)), extrude("e4", "s4", 6),
        fillet("f1", circle(4, z=8), 1),
    ])  # fmt: skip
    # the post without the ring a round of radius 1 takes off its rim (Pappus)
    ring = 2 * math.pi * ((1 - math.pi / 4) * 4 - (1 / 2 - (math.pi / 4 - 1 / 3)))
    more = math.pi * 9 * 5 + 200 + math.pi * 16 * 6 - ring
    for inside, outside, way in ((2, 1, "both"), (2, 0, "inside"), (0, 2, "outside"),
                                 (1, 3, "both"), (2, 0, "inside")):  # fmt: skip
        sizes = {k: v for k, v in (("inside", inside), ("outside", outside)) if v}
        b.run({"op": "sf_shell_edit", "target": "sh", "set": dict(sizes, direction=way)})
        i, o = inside, outside
        wall = (80 + 2 * o) * (50 + 2 * o) * (20 + o) - (80 - 2 * i) * (50 - 2 * i) * (20 - i)
        shape = b.objects["f1"].getParentGeoFeatureGroup().Shape
        box, want = shape.BoundBox, wall + more
        _say(abs(shape.Volume - want) < 1e-3, "shell %s %g/%g: the volume" % (way, i, o),
             "%.3f instead of %.3f" % (shape.Volume, want))  # fmt: skip
        _say(abs(box.XMax - 85 - o) < 1e-5 and abs(box.ZMin + 1 + o) < 1e-5,
             "...its peg and its foot stand outside", (box.XMax, box.ZMin))  # fmt: skip
    App.closeDocument(b.doc.Name)


def _turned_over():
    """The plate's Extrude goes down instead of up: the sketch on its end turns over with that face,
    which mirrors its drawing, and says so; not any more when it goes up again, or is moved."""
    from fission180 import timeline_ops
    from Fission180Tests.headless import hard_edits as h
    from Fission180Tests.headless.edits_kept_check import edit_extrude

    b = h.build("Over", [
        sketch("s1", "XY", [rect("r", 0, 0, 80, 50)]), extrude("e1", "s1", 12, "new_body"),
        sketch("s2", "XY", [disc("p", 20, 25, 4)], 12, face(UP, z=12)),
        extrude("e2", "s2", 3, "cut", flip=True),
    ])  # fmt: skip
    drawn = b.objects["s2"]

    def says(what, expected, y):
        said = timeline_ops.problem(drawn)
        place = drawn.Placement.multVec(drawn.Geometry[0].Center)
        _say(("other way" in said[1]) == expected, "turned over, %s: what it says" % what, said)
        _say(abs(place.y - y) < 1e-6, "...where it is drawn", place)

    def way(distance):
        with timeline_ops.joined(b.doc, "way"):
            edit_extrude("e1", distance=distance)(b, None)
            timeline_ops.recompute(b.doc)

    says("up", False, 25)
    way(-12)
    says("down", True, -25)
    h.undo(b.doc)
    says("undone", False, 25)
    h.undo(b.doc, True)
    says("redone", True, -25)
    way(-20)
    says("down and thicker", True, -25)
    way(15)
    says("up again", False, 25)
    way(-15)
    drawn.setDatum("p.x", 30)
    timeline_ops.recompute(b.doc)
    says("moved by hand", False, -25)
    App.closeDocument(b.doc.Name)


def _boss_elsewhere():
    """The sketch of a boss put on another face or plane: its round and the hole in its top go along,
    the plate's own steps stay. The volumes by formula."""
    from fission180 import sketch_plane, timeline_ops
    from Fission180Tests.headless import hard_edits as h

    b = h.build("Boss", [
        sketch("s1", "XY", [rect("r", 0, 0, 100, 60)]), extrude("e1", "s1", 10, "new_body"),
        fillet("f0", line(UP, 1, x=0, y=0), 6),
        sketch("s2", "XY", [disc("boss", 70, 30, 8)], 10, face(UP, z=10)), extrude("e2", "s2", 12),
        fillet("f1", circle(8, z=22), 1),
        sketch("s3", "XY", [disc("bore", 70, 32, 3)], 22, face(UP, z=22)),
        extrude("e3", "s3", 5, "cut", flip=True),
        sketch("s4", "XY", [disc("hole", 20, 30, 4)], 10, face(UP, z=10)),
        extrude("e4", "s4", 30, "cut", flip=True), fillet("f2", circle(4, z=10), 1),
    ])  # fmt: skip
    drawn, doc = b.objects["s2"], b.doc
    # what a round of 1 mm takes off a rim: a square less a quarter of a circle, once round (Pappus)
    corner = 1 - math.pi / 4
    rim, in_hole = 2 * math.pi * (7 * corner + 1 / 6.0), 2 * math.pi * (5 * corner - 1 / 6.0)
    plate = 60000 - 36 * (1 - math.pi / 4) * 10 - math.pi * 160 - in_hole
    whole = plate + math.pi * 64 * 12 - rim - math.pi * 45

    def looks(what, volume, top):
        shape, said = b.body.Shape, [timeline_ops.problem(o)[1] for o in b.objects.values()]
        _say(
            abs(shape.Volume - volume) < 0.01,
            "a boss %s: its volume" % what,
            (shape.Volume, volume),
        )
        _say(abs(shape.BoundBox.ZMax - top) < 1e-6, "...its top", shape.BoundBox.ZMax)
        _say(not any(said), "...nothing lost", [s for s in said if s])

    looks("on the plate", whole, 22)
    below = _find(b.objects["f0"].Shape, "Face", _flat((0, 0, -1), z=0.0))
    sketch_plane.redefine(drawn, (b.objects["f0"], below))
    looks("below it", whole, 10)
    _say(abs(b.body.Shape.BoundBox.ZMin + 12) < 1e-6, "...its end", b.body.Shape.BoundBox.ZMin)
    ground = next(o for o in doc.Objects if getattr(o, "Role", "") == "XY_Plane")
    sketch_plane.redefine(drawn, (ground, ""))
    looks("on the ground plane", plate + math.pi * 128 - rim - math.pi * 45, 12)
    for redo, what, volume, top in ((False, "undone", whole, 10), (True, "redone", None, 12)):
        h.undo(doc, redo)
        looks(what, volume or plate + math.pi * 128 - rim - math.pi * 45, top)
    App.closeDocument(doc.Name)


def _mirrored():
    """A hole and its mirror image, the rim of the image bevelled; the Mirror switched off and on, deleted
    and undone, and the plate made longer meanwhile: the bevel is on the image or nowhere, never on the
    first hole. The volumes, and where their middle is, by formula."""
    from fission180 import timeline_ops
    from Fission180Tests.headless import hard_edits as h
    from Fission180Tests.headless.hard_parts import _mirror, size

    b = h.build("Mirrored", [
        sketch("s1", "XY", [rect("r", 0, 0, 100, 60)]), extrude("e1", "s1", 10, "new_body"),
        sketch("s2", "XY", [disc("p", 20, 30, 4)], 10, face(UP, z=10)),
        extrude("e2", "s2", 30, "cut", flip=True),
        {"op": "construct", "id": "mid", "preset": "Midplane",
         "refs": [{"face": face((-1, 0, 0), x=0)}, {"face": face((1, 0, 0), x=100)}]},
        {"op": "sf_mirror_on", "id": "m1", "run": _mirror("m1", "e2", "mid"), "features": ["e2"]},
        fillet("f1", circle(4, x=80, z=10), 1),
    ])  # fmt: skip
    doc, mirror, step = b.doc, b.objects["m1"].Name, b.objects["f1"].Name
    hole = math.pi * 160
    # what the round takes off the rim: a square less a quarter of a circle, once round (Pappus)
    rim = 2 * math.pi * (5 * (1 - math.pi / 4) - 1 / 6.0)

    def long(w):
        with timeline_ops.joined(doc, "size"):
            size("s1", r_width="w")(b, {"w": w})
            timeline_ops.recompute(doc)

    def looks(what, w, image, rounded):
        taken = (
            [(hole, 20)]
            + ([(hole, w - 20)] if image else [])
            + ([(rim, w - 20)] if rounded else [])
        )
        volume = 600.0 * w - sum(v for v, _x in taken)
        middle = (600.0 * w * w / 2 - sum(v * x for v, x in taken)) / volume
        shape = b.body.Shape
        _say(
            abs(shape.Volume - volume) < 0.01, "a mirrored hole, %s" % what, (shape.Volume, volume)
        )
        _say(abs(shape.CenterOfGravity.x - middle) < 1e-5, "...its middle",
             (shape.CenterOfGravity.x, middle))  # fmt: skip
        said = timeline_ops.problem(doc.getObject(step))[1] if doc.getObject(step) else ""
        off = timeline_ops.is_suppressed(doc.getObject(step)) if doc.getObject(step) else True
        _say(rounded != bool(off or said), "...the round says so", (rounded, off, said))

    looks("round on the image", 100, True, True)
    timeline_ops.suppress(doc, [mirror])
    looks("the Mirror off", 100, False, False)
    timeline_ops.unsuppress(doc, [mirror])
    looks("on again", 100, True, True)
    timeline_ops.suppress(doc, [step])
    timeline_ops.suppress(doc, [mirror])
    timeline_ops.unsuppress(doc, [step])
    looks("the round on, the Mirror off", 100, False, False)
    timeline_ops.unsuppress(doc, [mirror])
    looks("the Mirror on again behind it", 100, True, True)
    timeline_ops.suppress(doc, [mirror])
    for w in (160, 100, 60, 100):
        long(w)
        looks("the Mirror off, %d long" % w, w, False, False)
    long(160)
    timeline_ops.unsuppress(doc, [mirror])
    looks("on again, 160 long", 160, True, True)
    long(100)
    timeline_ops.delete(doc, [mirror])
    looks("the Mirror deleted", 100, False, False)
    h.undo(doc)
    looks("undone", 100, True, True)
    App.closeDocument(doc.Name)


def _split_off():
    """A block split in two, the bottom of the lower half moved down, its side pressed, a plane on that
    side: the split switched off and on. All stay on their faces, of the whole block then. The sizes
    by formula. (The Move took the block's front for its bottom, without a word.)"""
    from fission180 import bodies, presspull, timeline_ops
    from Fission180Tests.headless import hard_edits as h
    from Fission180Tests.headless.hard_parts import _split

    b = h.build("SplitOff", [
        sketch("s1", "XY", [rect("r", 0, 0, 100, 60)]), extrude("e1", "s1", 40, "new_body"),
        fillet("f0", line(UP, 1, x=0, y=0), 6),
        {"op": "construct", "id": "cutter", "preset": "OffsetPlane",
         "refs": [{"face": face((0, 0, -1), z=0)}], "values": {"distance": -20}},
        {"op": "split_on", "id": "x1", "run": _split("x1", "e1", "cutter")},
        {"op": "move_face", "id": "mf", "faces": face((0, 0, -1), z=0), "move": [0, 0, -5]},
        {"op": "press_pull", "id": "pp", "distance": 3, "faces": face((1, 0, 0), x=100)},
        {"op": "construct", "id": "pl", "preset": "OffsetPlane",
         "refs": [{"face": face((1, 0, 0), x=103)}], "values": {"distance": 7}},
    ])  # fmt: skip
    doc, corner = b.doc, 36 * (1 - math.pi / 4)
    body, split = bodies.body_of(b.objects["pp"]), b.objects["x1"].Name
    plane = b.objects["pl"]

    def looks(what, high):
        volume, box = 103 * 60 * high - corner * high, body.Shape.BoundBox
        _say(
            abs(body.Shape.Volume - volume) < 0.01,
            "a block, %s" % what,
            (body.Shape.Volume, volume),
        )
        ends = (box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin)
        _say(all(abs(x - y) < 1e-6 for x, y in zip(ends, (0, 103, 0, 60, -5))), "...its ends", ends)
        _say(abs(plane.Placement.Base.x - 110) < 1e-6, "...the plane", plane.Placement.Base)
        said = [timeline_ops.problem(o)[1] for o in b.objects.values()]
        _say(not any(said), "...nothing lost", [s for s in said if s])

    _say(presspull.is_press_pull(b.objects["pp"]), "a Press Pull")
    looks("split", 25)
    for _again in range(2):
        timeline_ops.suppress(doc, [split])
        looks("the split off", 45)
        timeline_ops.unsuppress(doc, [split])
        looks("on again", 25)
    h.undo(doc)
    looks("undone: off", 45)
    h.undo(doc, True)
    looks("redone: on", 25)
    timeline_ops.delete(doc, [split])
    looks("the split deleted", 45)
    h.undo(doc)
    looks("undone", 25)
    App.closeDocument(doc.Name)


def _corners():
    """Six rounded corners, the outline drawn anew with three (with five, with eight), and with six
    again: the round has all six again, by itself. The volumes by formula."""
    from fission180 import timeline_ops
    from Fission180Tests.headless import hard_edits as h
    from Fission180Tests.headless.hard_parts import drawn, outline, poly

    def corners(p):
        turn, r = 2 * math.pi / p["n"], p["r"]
        return [
            ("c%d" % i, (r * math.cos(i * turn), r * math.sin(i * turn))) for i in range(p["n"])
        ]

    def volume(n, r, rounds):
        half = math.pi / 2 - math.pi / n  # half the angle of a corner
        off = 4 * (1 / math.tan(half) - (math.pi / 2 - half))
        return 10 * (n / 2.0 * r * r * math.sin(2 * math.pi / n) - rounds * off)

    six = {"n": 6, "r": 20.0}
    b = h.build("Corners", [
        sketch("s1", "XY", [poly("o", corners(six))]),
        drawn("s1", corners(six)), extrude("e1", "s1", 10, "new_body"),
        fillet("f1", {"type": "line", "parallel": UP, "count": 6}, 2),
    ])  # fmt: skip
    change, step = outline("s1", corners), b.objects["f1"]

    def make(n, r):
        with timeline_ops.joined(b.doc, "outline"):
            change(b, {"n": n, "r": r})
            timeline_ops.recompute(b.doc)

    def right(n, r, rounds, what):
        got, want = b.body.Shape.Volume, volume(n, r, rounds)
        _say(abs(got - want) < 0.01, what, (got, want, timeline_ops.problem(step)))

    right(6, 20.0, 6, "six rounded corners")
    for n, r in ((3, 30.0), (8, 25.0), (5, 20.0), (3, 12.0)):
        make(n, r)
        rounds = len(step.Base[1])
        _say(rounds <= n and bool(timeline_ops.problem(step)[1]) == (rounds < 6),
             "%d corners: says which are gone" % n, (rounds, timeline_ops.problem(step)))  # fmt: skip
        right(n, r, rounds, "...and rounds the others")
        make(6, 20.0)
        right(6, 20.0, 6, "...six again: all six")
        _say(not timeline_ops.problem(step)[1], "...and says nothing", timeline_ops.problem(step))
    App.closeDocument(b.doc.Name)


def _closed():
    """A closed design leaves nothing behind that the next design of the same name would take for its
    own (2026-12-23: a round of a new design went to the edge the closed one's had been on)."""
    from fission180 import (
        carried,
        lineage,
        refind,
        sketch_auto_project,
        sketch_external,
        sketch_sides,
        timeline_ops,
    )
    from Fission180Tests.headless import hard_edits as h
    from Fission180Tests.headless.edits_kept_check import edit_extrude

    b = h.build("Closed", [
        sketch("s1", "XY", [rect("r", 0, 0, 80, 50)]), extrude("e1", "s1", 12, "new_body"),
        fillet("f1", line(UP, 1, x=0, y=0), 5),
        sketch("s2", "XY", [disc("p", 20, 25, 4)], 12, face(UP, z=12)),
        extrude("e2", "s2", 3, "cut", flip=True), fillet("f2", circle(4, z=9), 1),
    ])  # fmt: skip
    edit_extrude("e1", distance=20)(b, None)
    timeline_ops.recompute(b.doc)
    timeline_ops.settle(b.doc)
    name = b.doc.Name

    def kept():
        found = []
        for module in (timeline_ops, sketch_auto_project, sketch_external, sketch_sides, carried,
                       lineage, refind):  # fmt: skip
            for what, store in vars(module).items():
                if what.startswith("__") or not isinstance(store, (dict, set)):
                    continue
                for key in store:
                    if key == name or (isinstance(key, tuple) and key[:1] == (name,)):
                        found.append("%s.%s" % (module.__name__, what))
                        break
        return found

    _say(bool(kept()), "a design that is open is remembered")
    App.closeDocument(name)
    _say(not kept(), "a design that was closed is not", kept())


def main():
    from fission180 import timeline_ops

    for name, change in () if QUICK else EDITS:
        b = None
        try:
            b = _build()
            body, out = _stand(b)
            p = {"w": 80, "d": 50, "h": 20, "hole": 15}
            if name in REOPENED:
                body, out = _reopened(b, body, out)
            _look("as built", body, out, p)
            b.doc.openTransaction(name)
            change(b, p)
            b.doc.recompute()
            timeline_ops.settle(b.doc)
            b.doc.commitTransaction()
            _look(name, body, out, p)
            b.doc.undo()
            timeline_ops.recompute(b.doc)
            _look(name + ", undone", body, out, {"w": 80, "d": 50, "h": 20, "hole": 15})
        except Exception:
            _say(False, "%s ran" % name, " | ".join(traceback.format_exc().split("\n")[-9:]))
        if b is not None:
            App.closeDocument(b.doc.Name)
    try:
        if not QUICK:
            _off_and_on()
    except Exception:
        _say(False, "off and on ran", " | ".join(traceback.format_exc().split("\n")[-9:]))
    for older in (False, True):
        try:
            _revolves(older)
        except Exception:
            _say(False, "revolves ran", " | ".join(traceback.format_exc().split("\n")[-9:]))
    for case in (
        _shell_turned,
        _turned_over,
        _boss_elsewhere,
        _mirrored,
        _split_off,
        _corners,
        _closed,
    ):
        try:
            case()
        except Exception:
            _say(
                False, "%s ran" % case.__name__, " | ".join(traceback.format_exc().split("\n")[-9:])
            )
    print("\noutside done %d" % _count[0], flush=True)
