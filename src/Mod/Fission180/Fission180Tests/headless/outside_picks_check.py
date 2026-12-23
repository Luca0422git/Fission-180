# SPDX-License-Identifier: LGPL-2.1-or-later
"""What stands on a face or an edge of a body without being a step of it keeps that face after a
big early edit: a milling setup and its operations, a section analysis, a pattern of components
(real FreeCAD, no window; run by Fission180Tests/unit/test_outside_picks_freecad.py). Prints
"outside BAD <what>" for every failed check and "outside done <n>" at the end.

The body ends with a step that keeps no element names (a Press Pull): FreeCAD itself then keeps such
a pick by its number alone, and a toolpath was silently on another face after the edit.
"""

import os
import shutil
import tempfile
import traceback

import FreeCAD as App
import Part as P

from Fission180Tests.headless.edits_kept_check import UP, X, disc, extrude, face, rect, sketch

V = App.Vector
KINDS = {"Face": "Faces", "Edge": "Edges", "Vertex": "Vertexes"}
_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\noutside %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _build():
    """A plate 80 x 50 x 20 with a pocket (40..70 x 10..40, 8 deep) and a hole (15, 25, radius 4),
    its right side pushed out 2 mm by a Press Pull."""
    from fission180 import picks, timeline_ops
    from fission180.ai import ops  # noqa: F401  (every step kind registered)
    from Fission180Tests.golden.builder import Builder

    picks.install()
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


def main():
    from fission180 import timeline_ops

    for name, change in EDITS:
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
        _off_and_on()
    except Exception:
        _say(False, "off and on ran", " | ".join(traceback.format_exc().split("\n")[-9:]))
    print("\noutside done %d" % _count[0], flush=True)
