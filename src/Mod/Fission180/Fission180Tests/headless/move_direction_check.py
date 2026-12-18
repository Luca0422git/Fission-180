# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move's direction in real FreeCAD without a window (insert / export hunt, 2026-12-18): which
way a positive value goes. Fusion's Translate has a Direction setting: Design XYZ (the X / Y /
Z Distances along the design's axes) and Pick Direction ("select an edge or axis to move along,
then specify Distance"). Fission 180 had the first only.

    freecadcmd -c "from Fission180Tests.headless import move_direction_check as c; c.main()"

Checks (each prints "[Fission 180] move direction ok|BAD <what>", then "... done <n>"):
  axes      Design XYZ: dx, dy, dz move along +X, +Y, +Z; a negative value the other way;
            Rotate turns right-handed about the axis (Z: x -> y)
  ways      positive_way: an edge along -X counts as +X, along -Z as +Z, a slanted one rises
            along the axis it runs most along; direction_of: the origin's X / Y / Z axes their
            own way, every straight edge of a box along its design axis whichever end the
            kernel starts it at, a round edge along its axis (+Z for a circle in XY)
  pick      Translate with Pick Direction: Distance 10 along a box's vertical edge lifts the
            body 10 in Z, -4 lowers it 4; along a slanted sketch line (3, 4) it moves (6, 8)
            for 10
  stored    the step keeps Direction, the edge's name and the Distance (read back as the
            dialog shows them); a Move saved before (no Direction in it) reads as Design XYZ
  formula   a Distance typed as a parameter follows it (lift = 12, then 20)
"""

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] move direction %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _near(a, b, tol=1e-6):
    return (V(*a) - V(*b)).Length < tol


def _box_body(doc, name, at):
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 20, 10, 5
    box.Placement.Base = V(*at)
    doc.recompute()
    return body


def _min(body):
    box = body.Shape.BoundBox
    return (box.XMin, box.YMin, box.ZMin)


def check_axes():
    from fission180 import move

    for key, want in (("dx", (7, 0, 0)), ("dy", (0, 7, 0)), ("dz", (0, 0, 7))):
        place = move.transform({"move_type": "translate", key: 7.0})
        _say(_near(place.Base, want), "Design XYZ %s 7 moves %s (%s)" % (key, want, place.Base))
        place = move.transform({"move_type": "translate", key: -7.0})
        back = tuple(-c for c in want)
        _say(_near(place.Base, back), "Design XYZ %s -7 moves %s" % (key, back))
    place = move.transform(
        {"move_type": "rotate", "axis_point": [0, 0, 0], "axis_dir": [0, 0, 1], "angle": 90.0}
    )
    got = place.multVec(V(1, 0, 0))
    _say(_near(got, (0, 1, 0)), "Rotate 90 about +Z turns X to Y (right-handed) %s" % got)


def check_ways(doc):
    from fission180 import move

    cases = (
        ((-1, 0, 0), (1, 0, 0)),
        ((0, 0, -1), (0, 0, 1)),
        ((0, -1, 0), (0, 1, 0)),
        ((-0.6, 0.8, 0), (-0.6, 0.8, 0)),
        ((0.6, -0.8, 0), (-0.6, 0.8, 0)),
    )
    for given, want in cases:
        got = move.positive_way(V(*given))
        _say(_near(got, want), "positive_way %s -> %s (%s)" % (given, want, got))
    body = _box_body(doc, "Ways", (0, 0, 0))
    roles = {f.Role: f for f in body.Origin.OriginFeatures}
    for role, want in (("X_Axis", (1, 0, 0)), ("Y_Axis", (0, 1, 0)), ("Z_Axis", (0, 0, 1))):
        got = move.direction_of(roles[role], "")
        _say(got is not None and _near(got, want), "origin %s goes %s (%s)" % (role, want, got))
    bad = []
    for index, edge in enumerate(body.Shape.Edges, 1):
        way = move.direction_of(body, "Edge%d" % index)
        span = edge.Vertexes[-1].Point - edge.Vertexes[0].Point
        axis = max(range(3), key=lambda i: abs(span[i]))
        want = [0, 0, 0]
        want[axis] = 1
        if way is None or not _near(way, want):
            bad.append(("Edge%d" % index, way))
    _say(not bad, "every box edge goes + along its design axis %s" % bad)
    # a round edge: its axis
    cyl = doc.addObject("PartDesign::Body", "Round")
    c = cyl.newObject("PartDesign::AdditiveCylinder", "Cyl")
    c.Radius, c.Height = 3, 4
    doc.recompute()
    round_edges = [
        i for i, e in enumerate(cyl.Shape.Edges, 1) if e.Curve.TypeId == "Part::GeomCircle"
    ]
    way = move.direction_of(cyl, "Edge%d" % round_edges[0]) if round_edges else None
    _say(way is not None and _near(way, (0, 0, 1)), "a circle in XY goes +Z (%s)" % way)
    doc.removeObject(cyl.Name)


def _vertical_edge(body):
    for index, edge in enumerate(body.Shape.Edges, 1):
        span = edge.Vertexes[-1].Point - edge.Vertexes[0].Point
        if abs(span.z) > 1e-6 and abs(span.x) < 1e-9 and abs(span.y) < 1e-9:
            return "Edge%d" % index
    return None


def check_pick(doc):
    from fission180 import move

    body = _box_body(doc, "Lift", (100, 0, 0))
    edge = _vertical_edge(body)
    way = move.direction_of(body, edge)
    options = {
        "bodies": [body],
        "move_type": "translate",
        "direction": "pick",
        "dir_vec": list(way),
        "dir_label": "Edge of Lift",
        "distance": 10.0,
    }
    step = move.build(options)[0]
    doc.recompute()
    _say(_near(_min(body), (100, 0, 10)), "Distance 10 along a vertical edge lifts 10 %s" % (_min(body),))
    options["distance"] = -4.0
    move.build(options, [step])
    doc.recompute()
    _say(_near(_min(body), (100, 0, -4)), "Distance -4 lowers 4 %s" % (_min(body),))
    read, _steps = move.read(step)
    _say(
        read["direction"] == "pick"
        and _near(read["dir_vec"], (0, 0, 1))
        and read["dir_label"] == "Edge of Lift"
        and abs(read["distance"] + 4.0) < 1e-9,
        "the step keeps Direction, its edge and the Distance %s"
        % ({k: read.get(k) for k in ("direction", "dir_vec", "dir_label", "distance")},),
    )
    # a slanted sketch line (3, 4): 10 along it is (6, 8)
    slant = _box_body(doc, "Slant", (200, 0, 0))
    sketch = doc.addObject("Sketcher::SketchObject", "Line")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(-3, -4, 0)), False)  # drawn backwards
    doc.recompute()
    way = move.direction_of(sketch, "Edge1")
    _say(way is not None and _near(way, (0.6, 0.8, 0)), "a sketch line drawn backwards still rises (%s)" % way)
    options = {
        "bodies": [slant],
        "move_type": "translate",
        "direction": "pick",
        "dir_vec": list(way),
        "distance": 10.0,
    }
    move.build(options)
    doc.recompute()
    _say(_near(_min(slant), (206, 8, 0)), "10 along (3, 4) moves (6, 8) %s" % (_min(slant),))
    # a Move saved before Direction existed: its meta has no "direction"
    from fission180 import bodies

    old = _box_body(doc, "Old", (300, 0, 0))
    step = move.build({"bodies": [old], "move_type": "translate", "dx": 5.0})[0]
    meta = bodies.load_meta(step, move.META)
    for key in ("direction", "dir_vec", "dir_label", "distance"):
        meta.pop(key, None)
    bodies.save_meta(step, move.META, meta)
    read, _steps = move.read(step)
    _say(
        read["direction"] == "design" and abs(read["dx"] - 5.0) < 1e-9,
        "a Move saved before reads as Design XYZ (%s, dx %s)" % (read["direction"], read["dx"]),
    )
    # without an edge: Pick Direction asks for one
    try:
        move.transform({"move_type": "translate", "direction": "pick", "distance": 3.0})
        _say(False, "no edge: asks for one")
    except move.NeedsPick as exc:
        _say("edge or axis" in str(exc), "no edge: asks for one (%s)" % exc)


def check_formula(doc):
    from fission180 import move, parameters

    body = _box_body(doc, "Formula", (400, 0, 0))
    parameters.add_user(doc, "lift", "mm", "12")
    doc.recompute()
    options = {
        "bodies": [body],
        "move_type": "translate",
        "direction": "pick",
        "dir_vec": [0, 0, 1],
        "distance": 12.0,
        "expressions": {"distance": "lift"},
    }
    step = move.build(options)[0]
    doc.recompute()
    _say(abs(_min(body)[2] - 12.0) < 1e-6, "Distance = lift (12) %s" % (_min(body),))
    from fission180 import timeline_ops

    parameters.set_user(doc, "lift", "20")
    timeline_ops.recompute(doc)
    _say(abs(_min(body)[2] - 20.0) < 1e-6, "lift = 20: it follows %s" % (_min(body),))
    read, _steps = move.read(step)
    _say(
        read["expressions"] == {"distance": "lift"} and abs(read["distance"] - 20.0) < 1e-9,
        "read back: Distance = lift, 20 (%s, %s)" % (read["expressions"], read["distance"]),
    )


def main():
    doc = App.newDocument("MoveDirection")
    for name, run in (
        ("axes", lambda: check_axes()),
        ("ways", lambda: check_ways(doc)),
        ("pick", lambda: check_pick(doc)),
        ("formula", lambda: check_formula(doc)),
    ):
        try:
            run()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _say(False, "%s: %r" % (name, exc))
    print("[Fission 180] move direction done %d" % _count[0], flush=True)
