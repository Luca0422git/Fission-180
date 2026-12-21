# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rounds and bevels on edges a modeled thread runs out through, when other steps (a cut, a
hole) stand between the thread and the blend, and on the rim of a modeled tapped hole: run in
real FreeCAD without a window (Fission180Tests/unit/test_fillet_thread_cuts_freecad.py).

The Pizza Cutter's Wheel Bracket (the book, project 12): a shank with a modeled thread, its end
chamfered, a flat cut on the body beside it, a tapped hole (modeled, countersunk) in the flat,
then a 0.02 in round on the flat face's edges. OpenCASCADE refuses the edges the threads run out
through at any size. fillet_robust built such a blend on the part under the thread and cut the
grooves again, but only when nothing but fillets and chamfers stood between the thread and the
blend, and never for a Hole's thread (known open since 2026-11).

  W  the Wheel Bracket: round 0.02, 0.04 in and bevel 0.02 in on the flat's face;
  H  a block with one modeled M8 tapped hole: round and bevel 0.5 and 1.2 on the hole's rim;
  P  a plate with one M6 tapped hole patterned to four: a bevel on all four rims;
  R  a threaded rod with a plain hole drilled across it: bevel 1 and round 0.8 on its end;
  U  what must stay as it is: the rod with a collar joined over its thread (the grooves cannot
     simply be cut again: they would run into the collar) is never built wrong.
Each result: one valid solid, and point by point near the blend it is the plain part (built here
with Part alone, without threads) with that blend, where the threaded part before it had
material; the step itself recomputes to the same solid.

Prints "thread cuts OK|BAD <what>" per check, "thread cuts done <n>".
"""

import math
import random
import time

import FreeCAD as App
import Part

V = App.Vector
IN = 25.4
UNTOUCHED = 50  # points beside the blend asked for each result
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("thread cuts %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _design(name, solid):
    doc = App.newDocument(name)
    part = doc.addObject("Part::Feature", "Part")
    part.Shape = solid
    body = doc.addObject("PartDesign::Body", "Body")
    body.BaseFeature = part
    doc.recompute()
    return doc, body


def _pocket(doc, body, points, depth, both=False):
    """A PartDesign Pocket of the polygon `points` (x, y) sketched on the XY plane, upward."""
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    plane = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    corners = [V(x, y, 0) for x, y in points]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b))
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sketch
    pocket.Length = depth
    if both:
        pocket.Midplane = True
    else:
        pocket.Reversed = True  # (up, into the part)
    body.Tip = pocket
    doc.recompute()
    return pocket


def _face(shape, test):
    found = ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if test(f)]
    if len(found) != 1:
        raise RuntimeError("%d faces instead of one" % len(found))
    return found[0]


def _flat(face, axis, value, area=0.0):
    return (
        face.Surface.TypeId == "Part::GeomPlane"
        and abs(getattr(face.CenterOfMass, axis) - value) < 1e-6
        and face.Area > area
    )


def _points(centre, spread, seed, count=260):
    rng = random.Random(seed)
    return [centre + V(*[rng.uniform(-s, s) for s in spread]) for _ in range(count)]


def _near(shape, p, gap=2e-3):
    return any(sh.distToShape(Part.Vertex(p))[0] < gap for sh in shape.Shells)


def _same(name, result, before, plain, wanted, points):
    """`result` against `wanted` (the plain part with the blend, by Part alone): where the blend
    took material the result has none, where it added some the result has it, and elsewhere it
    is `before` (the threaded part)."""
    wrong, moved, others = [], 0, 0
    for p in points:
        a, b = plain.isInside(p, 1e-9, True), wanted.isInside(p, 1e-9, True)
        if a == b:
            others += 1
            if others > UNTOUCHED:  # (asking a threaded solid takes 30 ms a point)
                continue
        want = before.isInside(p, 1e-9, True) if a == b else b
        moved += a != b
        if bool(result.isInside(p, 1e-9, True)) != bool(want) and not any(
            _near(one, p) for one in (wanted, plain, before, result)
        ):
            wrong.append(tuple(round(c, 3) for c in p))
    _print(
        moved >= 3 and not wrong,
        "%s: point by point the plain part's blend (%d points in it, %d wrong %s)"
        % (name, moved, len(wrong), wrong[:2]),
    )


def _blend(name, body, kind, size, refs, plain=None, wanted=None, points=()):
    """The blend made as the dialog and the AI make it; checked, then taken away again."""
    from fission180 import blend

    doc, base = body.Document, body.Tip
    options = dict(blend.default_options(kind))
    options["radius" if kind == "fillet" else "distance"] = size
    began = time.time()
    try:
        step = blend.make_best(body, base, refs, kind, options)
        doc.recompute()
    except Exception as exc:
        _print(False, "%s: built (%s)" % (name, str(exc)[:200]))
        return None
    shape = step.Shape
    good = step.isValid() and not shape.isNull() and shape.isValid() and len(shape.Solids) == 1
    _print(good, "%s: one valid solid, %.1f s" % (name, time.time() - began))
    result = shape.copy() if good else None
    if good and wanted is not None:
        _same(name, result, base.Shape, plain, wanted, points)
    body.removeObject(step)
    doc.removeObject(step.Name)
    body.Tip = base
    doc.recompute()
    return result


def _tapped(body, face, at, **more):
    from fission180 import hole

    options = dict(tap_type="tapped", modeled=True, **more)
    made = hole.make_single(body, body.Tip, face, at, options)
    body.Document.recompute()
    return made


# -- W: the Wheel Bracket -----------------------------------------------------------------------
def _revolved():
    """The bracket's shank, body and round end as the book makes them: one profile on the
    Front plane, revolved. The plain drill of the tapped hole, its seam where Part puts it, cut
    nothing out of this one (the replay found it; the bracket made of primitives did not)."""
    points = [(3.75, 0), (3.75, 0.125), (4.25, 0.125), (4.25, 0.5), (6.0, 0.5)]
    points = [V(x * IN, 0, z * IN) for x, z in points]
    edges = [Part.makeLine(a, b) for a, b in zip(points, points[1:])]
    middle = V((6 + 0.5 * math.cos(math.pi / 4)) * IN, 0, 0.5 * math.sin(math.pi / 4) * IN)
    edges.append(Part.Arc(points[-1], middle, V(6.5 * IN, 0, 0)).toShape())
    edges.append(Part.makeLine(V(6.5 * IN, 0, 0), points[0]))
    made = Part.Face(Part.Wire(edges)).revolve(V(0, 0, 0), V(1, 0, 0), 360).Solids[0]
    if made.Volume < 0:
        made.reverse()
    return made


def _bracket(threads):
    if threads:
        return _revolved()
    shank = Part.makeCylinder(0.125 * IN, 0.5 * IN, V(3.75 * IN, 0, 0), V(1, 0, 0))
    round_part = Part.makeCylinder(0.5 * IN, 1.75 * IN, V(4.25 * IN, 0, 0), V(1, 0, 0)).fuse(
        Part.makeSphere(0.5 * IN, V(6 * IN, 0, 0))
    )
    solid = shank.fuse(round_part).removeSplitter().Solids[0]
    end = [
        e
        for e in solid.Edges
        if e.BoundBox.XMax < 3.75 * IN + 1e-6
    ]
    solid = solid.makeChamfer(0.02 * IN, end)
    solid = solid.cut(Part.makeBox(2.35 * IN, 0.4375 * IN, 4 * IN, V(4.25 * IN, -0.5 * IN, -2 * IN)))
    at, along = V(6 * IN, -0.0625 * IN, 0), V(0, 1, 0)
    drill = Part.makeCylinder(0.1005 * IN, 0.625 * IN, at, along)
    sink = Part.makeCone(0.125 * IN, 0.1005 * IN, 0.0245 * IN, at, along)
    return solid.cut(drill).cut(sink).Solids[0]


def case_bracket():
    from fission180 import blend, thread

    doc, body = _design("ThreadCutsBracket", _bracket(True))
    shank = _face(
        body.Tip.Shape,
        lambda f: f.Surface.TypeId == "Part::GeomCylinder" and f.Surface.Radius < 0.2 * IN,
    )
    thread.make(
        body,
        body.Tip,
        [shank],
        {"standard": "ansi", "size": "1/4", "designation": "1/4-20 UNC", "modeled": True},
    )
    doc.recompute()
    ends = [
        "Edge%d" % i
        for i, e in enumerate(body.Tip.Shape.Edges, 1)
        if e.BoundBox.XMax < 3.75 * IN + 1e-6
    ]
    options = dict(blend.default_options("chamfer"), distance=0.02 * IN)
    blend.make_best(body, body.Tip, ends, "chamfer", options)
    doc.recompute()
    x0, x1, y0, y1 = 4.25 * IN, 6.6 * IN, -0.5 * IN, -0.0625 * IN
    _pocket(doc, body, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 100, both=True)

    def flat():
        return _face(body.Tip.Shape, lambda f: _flat(f, "y", y1, 50))

    _tapped(
        body,
        flat(),
        V(6 * IN, y1, 0),
        standard="ansi",
        size="1/4",
        designation="1/4-20 UNC",
        thread_class="2B",
        hole_type="countersink",
        csink_diameter=0.25 * IN,
        csink_angle=90.0,
        depth=0.625 * IN,
    )
    ok = body.Tip.isValid() and body.Tip.Shape.isValid() and len(body.Tip.Shape.Solids) == 1
    _print(ok, "W: the bracket stands (%d faces)" % len(body.Tip.Shape.Faces))
    plain = _bracket(False)
    face = flat()
    edge_points = []
    for seed, (at, spread) in enumerate(
        (
            (V(6 * IN, y1, 0), (3.6, 0.5, 3.6)),  # the hole's rim
            (V(4.25 * IN, y1, 0), (0.6, 0.6, 5.0)),  # the shoulder, across the shank
            (V(6.45 * IN, y1, 0), (1.2, 0.5, 6.0)),  # the round end
        )
    ):
        edge_points += _points(at, spread, seed, 220)
    ring = plain.getElement(_face(plain, lambda f: _flat(f, "y", y1, 50)))
    outside = [e for e in ring.Edges if not (abs(e.CenterOfMass.x - x0) < 1e-6 and abs(e.CenterOfMass.z) < 1e-3)]
    inside = [e for e in ring.Edges if not any(e.isSame(o) for o in outside)]
    for kind, inches in (("fillet", 0.02), ("fillet", 0.04), ("chamfer", 0.02)):
        make = "makeFillet" if kind == "fillet" else "makeChamfer"
        # (the outside corners, then what is left of the inside one at the shank's cut end)
        wanted = getattr(plain, make)(inches * IN, outside)
        middle = inside[0].valueAt((inside[0].FirstParameter + inside[0].LastParameter) / 2)
        left = [e for e in wanted.Edges if e.distToShape(Part.Vertex(middle))[0] < 1e-6]
        wanted = getattr(wanted, make)(inches * IN, left)
        name = "W: %s %g in on the flat" % (kind, inches)
        _blend(name, body, kind, inches * IN, [face], plain, wanted, edge_points)
    App.closeDocument(doc.Name)


# -- H: the rim of a modeled tapped hole -------------------------------------------------------
def case_tapped_rim():
    box = Part.makeBox(30, 30, 16)
    for size, designation, radius in (("8", "M8x1.25", 3.4), ("5", "M5x0.8", 2.1)):
        doc, body = _design("ThreadCutsRim", box)
        top = _face(body.Tip.Shape, lambda f: _flat(f, "z", 16))
        made = _tapped(body, top, V(15, 15, 16), size=size, designation=designation, depth=12.0)
        drilled = made.Diameter.Value / 2.0
        plain = box.cut(Part.makeCylinder(drilled, 12, V(15, 15, 4)))
        shape = body.Tip.Shape
        rim = [
            "Edge%d" % i
            for i, e in enumerate(shape.Edges, 1)
            if e.BoundBox.ZMin > 16 - 1e-6 and e.BoundBox.XMin > 5 and e.BoundBox.XMax < 25
        ]
        circle = [
            e
            for e in plain.Edges
            if e.BoundBox.ZMin > 16 - 1e-6 and 5 < e.BoundBox.XMin and e.BoundBox.XMax < 25
        ]
        points = _points(V(15, 15, 15.4), (radius + 1.5, radius + 1.5, 0.6), 5, 900)
        for kind, amount in (("fillet", 0.5), ("fillet", 1.2), ("chamfer", 0.5), ("chamfer", 1.2)):
            make = "makeFillet" if kind == "fillet" else "makeChamfer"
            wanted = getattr(plain, make)(amount, circle)
            name = "H: %s %g on the rim of a modeled %s hole (%d edges)" % (
                kind,
                amount,
                designation,
                len(rim),
            )
            _blend(name, body, kind, amount, rim, plain, wanted, points)
        wanted = plain.makeChamfer(0.7, circle)
        for name in rim if size == "8" else ():
            length = shape.getElement(name).Length
            title = "H: chamfer 0.7, one edge of the rim picked (%s, %.2f long)" % (name, length)
            _blend(title, body, "chamfer", 0.7, [name], plain, wanted, points)
        _after_refusal(name="H: M%s" % size, base=body.Tip, rim=rim[:1])
        App.closeDocument(doc.Name)


def _after_refusal(name, base, rim):
    """A size that fits builds after one far too big was refused (the dialog's search for the
    largest that fits begins so): each kind asked as the dialog asks."""
    from fission180 import blend, fillet_robust

    info = blend.ShapeInfo(base.Shape)
    for kind, word in (("fillet", "radius"), ("chamfer", "distance")):
        said = []
        for amount in (40.0, 0.2, 1.0, 40.0, 0.6):
            options = dict(blend.default_options(kind))
            options[word] = amount
            try:
                with fillet_robust.source(base):
                    blend.check_build(kind, info, rim, options)
                said.append(True)
            except blend.BlendError:
                said.append(False)
        good = said == [False, True, True, False, True]
        _print(good, "%s: %s 40, 0.2, 1, 40, 0.6 in turn: %s" % (name, kind, said))


def case_patterned():
    """Four tapped holes, the usual way: one, patterned, then all four rims bevelled at once."""
    from fission180 import pattern

    doc, body = _design("ThreadCutsPattern", Part.makeBox(60, 40, 12))
    top = _face(body.Tip.Shape, lambda f: _flat(f, "z", 12))
    made = _tapped(body, top, V(10, 10, 12), size="6", designation="M6x1", depth=8.0)
    axes = {o.Role: o for o in body.Origin.OriginFeatures}
    pattern.build(
        "rectangular",
        {
            "pattern_type": "features",
            "objects": [(made, "")],
            "direction": (axes["X_Axis"], ""),
            "quantity": 2,
            "distance": 40.0,
            "direction2": (axes["Y_Axis"], ""),
            "quantity2": 2,
            "distance2": 20.0,
        },
    )
    doc.recompute()
    drilled = made.Diameter.Value / 2.0
    plain = Part.makeBox(60, 40, 12)
    for x in (10, 50):
        for y in (10, 30):
            plain = plain.cut(Part.makeCylinder(drilled, 8, V(x, y, 4)))
    plain = plain.Solids[0]
    tip = body.Tip
    _print(pattern.is_pattern(tip) and tip.Shape.isValid(), "P: four patterned M6 holes")
    circles = [e for e in plain.Edges if e.BoundBox.ZMin > 12 - 1e-6 and 1 < e.BoundBox.XLength < 9]
    rims = [
        "Edge%d" % i
        for i, e in enumerate(tip.Shape.Edges, 1)
        if e.BoundBox.ZMin > 12 - 1e-6 and e.BoundBox.DiagonalLength < 15
    ]
    points = []
    for seed, (x, y) in enumerate(((10, 10), (50, 10), (10, 30), (50, 30))):
        points += _points(V(x, y, 11.4), (4, 4, 0.6), seed, 90)
    wanted = plain.makeChamfer(0.8, circles)
    name = "P: chamfer 0.8 on the rims of four patterned M6 holes (%d circles)" % len(circles)
    _blend(name, body, "chamfer", 0.8, rims, plain, wanted, points)
    App.closeDocument(doc.Name)


# -- R, U: a threaded rod ------------------------------------------------------------------------
def _rod():
    from fission180 import thread

    doc, body = _design("ThreadCutsRod", Part.makeCylinder(5, 30))
    side = _face(body.Tip.Shape, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    thread.make(body, body.Tip, [side], {"designation": "M10x1.5", "size": "10", "modeled": True})
    doc.recompute()
    return doc, body


def case_rod():
    from fission180 import fillet_robust

    doc, body = _rod()
    blank, _grooves = fillet_robust.thread_twin(body.Tip)
    _pocket(doc, body, [(-6, -1.5), (6, -1.5), (6, 1.5), (-6, 1.5)], 12)
    halves = [f for f in body.Tip.Shape.Faces if _flat(f, "z", 0)]
    top = _face(body.Tip.Shape, lambda f: _flat(f, "z", 30))
    slotted = blank.cut(Part.makeBox(12, 3, 12, V(-6, -1.5, 0))).Solids[0]
    _print(len(halves) == 2 and body.Tip.Shape.isValid(), "R: a threaded rod, a slot in its end")
    end = [e for e in slotted.Edges if e.BoundBox.ZMin > 30 - 1e-6]
    _after_refusal("R", body.Tip, [top])
    points = _points(V(0, 0, 29.4), (5.1, 5.1, 0.6), 7, 700)
    for kind, amount in (("chamfer", 1.0), ("fillet", 0.8)):
        make = "makeFillet" if kind == "fillet" else "makeChamfer"
        wanted = getattr(slotted, make)(amount, end)
        name = "R: %s %g on the far end of a threaded, slotted rod" % (kind, amount)
        _blend(name, body, kind, amount, [top], slotted, wanted, points)
    App.closeDocument(doc.Name)


def case_collar():
    """The collar is joined over the thread: cutting the grooves again would run into it."""
    from fission180 import blend

    doc, body = _rod()
    sketch = body.newObject("Sketcher::SketchObject", "Collar")
    sketch.AttachmentOffset = App.Placement(V(0, 0, 10), App.Rotation())
    plane = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 8))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 5
    body.Tip = pad
    doc.recompute()
    before = pad.Shape
    good = pad.isValid() and before.isValid() and len(before.Solids) == 1
    _print(good, "U: a collar joined over the thread")
    top = _face(before, lambda f: _flat(f, "z", 30))
    options = dict(blend.default_options("chamfer"), distance=1.0)
    probes = [V(6 * math.cos(a), 6 * math.sin(a), 12.5) for a in (0.3, 2.0, 4.0)]
    probes += [V(4.7 * math.cos(a), 4.7 * math.sin(a), z) for a in (0, 1.6, 3.1, 4.7) for z in (11, 12, 13, 14)]
    try:
        step = blend.make_best(body, pad, [top], "chamfer", options)
        doc.recompute()
        full = all(step.Shape.isInside(p, 1e-9, True) for p in probes)
        said = "built"
    except blend.BlendError as exc:
        full, said = True, "refused: %s" % str(exc)[:120]
    _print(full, "U: bevel 1 on its end: the collar is whole (%s)" % said)
    App.closeDocument(doc.Name)


CASES = (case_bracket, case_tapped_rim, case_patterned, case_rod, case_collar)


def main(only=None):
    for case in CASES:
        if only and case.__name__ != only:
            continue
        try:
            case()
        except Exception as exc:
            import traceback

            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
            print(traceback.format_exc()[-1200:], flush=True)
    print("thread cuts done %d" % _checks["n"], flush=True)
