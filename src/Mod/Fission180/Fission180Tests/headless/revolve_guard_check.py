# SPDX-License-Identifier: LGPL-2.1-or-later
"""A revolve's Join and Cut against an answer from outside (revolve_guard.py), in real FreeCAD without a
window; run by Fission180Tests/unit/test_revolve_guard_freecad.py. Prints "revolve-guard BAD <what>" for
every failed check and "revolve-guard done <n>" at the end.

    freecadcmd -c "from Fission180Tests.headless import revolve_guard_check as c; c.main()"

The outside answer: points thrown at the box around both (always the same ones). A point is in the turned
body when, turned back by its own angle around the axis, it lies in the profile; no boolean has a part in
it. FISSION180_REVOLVES=all tries every flat face of the parts about every straight edge of it
(by hand; an hour, or FISSION180_REVOLVES_SHARE=<how many of each part>), or the names of parts, with
commas.
"""

import math
import os
import random

import FreeCAD as App
import Part

V = App.Vector
POINTS = 2500
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("revolve-guard %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _sketch(body, corners, plane="XY_Plane"):
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    origin = [o for o in body.Origin.OriginFeatures if o.Role == plane][0]
    sketch.AttachmentSupport = [(origin, "")]
    sketch.MapMode = "FlatFace"
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
    body.Document.recompute()
    return sketch


def _step(body, kind, sketch, length):
    step = body.newObject("PartDesign::" + kind, kind)
    step.Profile, step.Length = sketch, length
    if kind == "Pocket":
        step.Type = "ThroughAll"
        step.Midplane = True
    body.Document.recompute()
    return step


def _box(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    _step(body, "Pad", _sketch(body, [(0, 0), (40, 0), (40, 30), (0, 30)]), 15)
    return body


def _step_part(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    corners = [(0, 0), (40, 0), (40, 6), (12, 6), (12, 25), (0, 25)]
    _step(body, "Pad", _sketch(body, corners, "XZ_Plane"), 20)
    return body


def _slotted(doc):
    body = _box(doc)
    _step(body, "Pocket", _sketch(body, [(10, 11), (16, 11), (16, 20), (10, 20)], "XZ_Plane"), 5)
    return body


def _turned(doc):
    """The part of the report: a groove turned in the front, a round bar turned on the right side."""
    from fission180 import revolve

    body = _box(doc)
    sketch = _sketch(body, [(10, 15), (10, 11), (16, 11), (16, 15)], "XZ_Plane")
    edge = _edge(body.Shape, V(0, 0, 15), V(40, 0, 15))
    options = {"operation": "cut", "angle": 90.0, "type": "angle", "bodies": [body]}
    for angle in (90.0, -90.0):  # (whichever way goes into the block)
        try:
            revolve.make([(sketch, "")], (body.Tip, edge), dict(options, angle=angle))
            break
        except revolve.RevolveError:
            pass
    doc.recompute()
    face = _face(body.Shape, V(1, 0, 0), 40)
    edge = _edge(body.Shape, V(40, 0, 15), V(40, 30, 15))
    revolve.make([(body.Tip, face)], (body.Tip, edge), {"operation": "join", "type": "full"})
    doc.recompute()
    return body


PARTS = {"box": _box, "step": _step_part, "slotted": _slotted, "turned": _turned}


def _edge(shape, a, b):
    for i, edge in enumerate(shape.Edges):
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) == 2 and any(
            (p - a).Length < 1e-6 and (q - b).Length < 1e-6 for p, q in (ends, ends[::-1])
        ):
            return "Edge%d" % (i + 1)
    raise LookupError("no edge from %s to %s" % (a, b))


def _face(shape, normal, height):
    for i, face in enumerate(shape.Faces):
        if face.Surface.TypeId == "Part::GeomPlane":
            if abs(face.Surface.Position.dot(normal) - height) < 1e-6:
                if face.normalAt(0, 0).cross(normal).Length < 1e-6:
                    return "Face%d" % (i + 1)
    raise LookupError("no face at %s %s" % (normal, height))


def by_points(base, face, point, way, angle, operation):
    """(volume, three times its uncertainty) of `base` with `face` turned `angle` degrees around the
    axis joined to it or cut from it."""
    whole = face.revolve(point, way, 360.0).BoundBox
    box = base.BoundBox
    box.add(whole)
    out = face.CenterOfMass - point
    out = (out - way * out.dot(way)).normalize()
    side = way.cross(out)
    dice, inside = random.Random(180), 0
    for _ in range(POINTS):
        p = V(
            *(
                dice.uniform(a, b)
                for a, b in ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))
            )
        )
        d = p - point
        along, x, y = way * d.dot(way), d.dot(out), d.dot(side)
        turn = math.degrees(math.atan2(y, x)) % 360.0
        if angle < 0:
            turn = (-turn) % 360.0
        flat = point + along + out * math.hypot(x, y)
        turned = turn <= abs(angle) and face.isInside(flat, 1e-6, True)
        solid = base.isInside(p, 1e-6, True)
        inside += (turned or solid) if operation == "join" else (solid and not turned)
    size, share = box.XLength * box.YLength * box.ZLength, inside / float(POINTS)
    return size * share, 3.0 * size * math.sqrt(max(share * (1 - share), 1.0 / POINTS) / POINTS)


def _one_side(face, point, way):
    """The axis does not run through the face."""
    out = face.CenterOfMass - point
    out = (out - way * out.dot(way)).normalize()
    return all((p - point).dot(out) > -1e-6 for e in face.Edges for p in e.discretize(9))


def _try(name, body, face, edge, angle, operation):
    """One revolve made, compared with both answers from outside, and taken away: True when it was
    refused in words."""
    from fission180 import revolve, timeline_ops

    doc, tip = body.Document, body.Tip
    base = tip.Shape.copy()
    options = {"operation": operation, "type": "angle", "angle": float(angle)}
    options["bodies"] = [body]
    if abs(angle) == 360:
        options["type"] = "full"
    before = base.getElement(face).copy()
    line = base.getElement(edge)
    point, way = (
        line.Vertexes[0].Point,
        (line.Vertexes[1].Point - line.Vertexes[0].Point).normalize(),
    )
    what = "%s: %s about %s, %g degrees, %s" % (name, face, edge, angle, operation)
    step = revolve.make([(tip, face)], (tip, edge), options)
    doc.recompute()
    got, valid = _volume(body.Shape), body.Shape.isValid()
    said = timeline_ops.problem(step)[1] or revolve.problem(step)
    turn = -angle if step.Axis.dot(way) < 0 else angle
    volume, near = by_points(base, before, point, way, turn, operation)
    if said:
        idle = operation == "cut" and base.Volume - volume <= near
        _print(idle, "%s: refused: %s" % (what, said))
    else:
        want = by_eighths(base, before, point, way, turn, operation)
        close = abs(got - want) < 1e-4 * max(got, want)
        _print(close, "%s: %.2f mm3, in eighths %.2f" % (what, got, want))
        fits = abs(got - volume) <= near and valid
        _print(
            fits,
            "%s: %.0f mm3, by points %.0f +- %.0f%s"
            % (what, got, volume, near, "" if valid else ", broken"),
        )
    revolve.remove(step)
    doc.recompute()
    same = abs(body.Shape.Volume - base.Volume) < 1e-3
    if not same:
        _print(False, "%s: the part is not as before once it is taken away" % what)
    return bool(said)


def _volume(shape):
    """Measured exactly: FreeCAD's own is up to 0.3 % off where a curved face has curved sides."""
    from fission180 import mass_exact

    return sum(mass_exact.volume(solid) for solid in shape.Solids)


def by_eighths(base, face, point, way, angle, operation):
    """The volume right for `operation`: the turned body in eighths (Pappus), and what each of them has
    in common with the part."""
    arm = face.CenterOfMass - point
    arm = (arm - way * arm.dot(way)).Length
    both, turned = 0.0, 0.0
    while turned < abs(angle) - 1e-9:
        turn = min(45.0, abs(angle) - turned)
        sign = 1.0 if angle > 0 else -1.0
        piece = face.copy()
        piece.rotate(point, way, sign * turned)
        both += _volume(base.common(piece.revolve(point, way, sign * turn)))
        turned += turn
    whole = face.Area * arm * math.radians(abs(angle)) if operation == "join" else 0.0
    return _volume(base) + whole - both


def known():
    """The part of the report, and the other ways to turn it."""
    doc = App.newDocument("RevolveGuard", hidden=True)
    try:
        body = _turned(doc)
        face = _face(body.Shape, V(0, 1, 0), 0)
        edge = _edge(body.Shape, V(0, 0, 0), V(40, 0, 0))
        for angle in (360, 300, -300, 90):
            _try("turned", body, face, edge, angle, "join")
    finally:
        App.closeDocument(doc.Name)


def search(names, share):
    from fission180 import revolve

    refused = idle = 0
    for name in names:
        doc = App.newDocument("RevolveGuard", hidden=True)
        try:
            body = PARTS[name](doc)
            shape, ways = body.Shape, []
            for i, face in enumerate(shape.Faces):
                if face.Surface.TypeId != "Part::GeomPlane":
                    continue
                for edge in face.Edges:
                    if edge.Curve.TypeId != "Part::GeomLine":
                        continue
                    sub = [k for k, e in enumerate(shape.Edges) if e.isSame(edge)]
                    a, b = (v.Point for v in edge.Vertexes)
                    if sub and _one_side(face, a, (b - a).normalize()):
                        for angle in (360, 270, -270, 180, -120, 90, -45):
                            for operation in ("join", "cut"):
                                ways.append(
                                    ("Face%d" % (i + 1), "Edge%d" % (sub[0] + 1), angle, operation)
                                )
            random.Random(7).shuffle(ways)
            for way in ways[: len(ways) if share is None else share]:
                try:
                    refused += _try(name, body, *way)
                except revolve.RevolveError as exc:
                    if way[3] == "join":
                        _print(False, "%s %s: %s" % (name, way, exc))
                    idle += 1  # (turned away from the part there is nothing to cut)
                except Exception as exc:
                    _print(False, "%s %s: %s: %s" % (name, way, type(exc).__name__, exc))
        finally:
            App.closeDocument(doc.Name)
    print("revolve-guard refused %d, nothing to cut %d" % (refused, idle), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180 import picks

    picks.install()
    asked = os.environ.get("FISSION180_REVOLVES", "")
    share = int(os.environ.get("FISSION180_REVOLVES_SHARE", "0")) or None
    known()
    if asked:
        search(list(PARTS) if asked == "all" else asked.split(","), share)
    else:
        search(["turned", "slotted"], 6)
    print("revolve-guard done %d" % _count[0], flush=True)
