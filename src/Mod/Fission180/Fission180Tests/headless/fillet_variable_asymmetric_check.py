# SPDX-License-Identifier: LGPL-2.1-or-later
"""Variable radius on several edges of one set (Luca's bug 6) and the Asymmetric fillet (bug 7),
run in real FreeCAD without a window (Fission180Tests/unit/test_fillet_variable_asymmetric_
freecad.py runs it).

Bug 6 (Luca's screenshot, 2026-12-15): a triangular prism's three top edges in one Variable set,
start 1, end 1: Fission 180 refused ("A Variable radius set rounds one edge"), Fusion builds it.
Now connected edges are one run (Start Radius at its start, End Radius at its end, one radius at
every corner), separate edges a run each, radius points on any run (fillet_core.runs /
run_laws, fillet_sets.variable_plan).

Bug 7 (Luca: "Fusion just has 2 distances"): Radius Type Asymmetric, Distance 1 on one face,
Distance 2 on the other, Flip swaps them; the round's section is the conic of
fillet_core.conic (a quarter ellipse on a 90 degree edge), swept along the edges
(fillet_section.asymmetric).

Every build goes through fillet_sets.compute, the function the dialog's preview, OK and its
search for the largest size that fits all use (fillet_ui.check_blend) and the step's own
execute. Measured on the solids:

  * the radius of a round on a 90 degree edge: how far down the side face the material is
    gone (bisection, to 1e-9 mm);
  * where an Asymmetric round meets each face: the same on each face (it must be Distance 1 /
    Distance 2 within 1e-6 mm), and that the round is tangent to the face there;
  * volumes against values worked out by hand: (1 - pi/4) D1 D2 L on a straight 90 degree
    edge; round a triangle's top, mitred at its corners: 3 A (L - 2 sqrt(3) xbar), xbar the
    centroid of the section's distance from the edge along the top (a (5/6 - pi/4) /
    (1 - pi/4) for the quarter ellipse with half axis a on the top);
  * Variable with equal radii and Asymmetric with equal distances against OpenCASCADE's own
    constant fillet of that radius (the same solid: volume within 1e-6).

Prints "fillet varasym OK|BAD <what>" per check and "fillet varasym done <n>".
"""

import math
import os
import shutil
import tempfile

import FreeCAD as App
import Part

from fission180 import blend, fillet_core, fillet_live, fillet_sets

V = App.Vector
_checks = {"n": 0}
SQ3 = math.sqrt(3.0)
XBAR = (5.0 / 6.0 - math.pi / 4.0) / (1.0 - math.pi / 4.0)  # the spandrel's centroid / size


def _print(ok, what):
    _checks["n"] += 1
    print("fillet varasym %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def close(a, b, rel=1e-6, abs_=1e-6):
    return abs(a - b) <= max(abs_, rel * abs(b))


# -- parts ---------------------------------------------------------------------------------------
R_TRI, H_TRI = 10.0, 20.0
SIDE = R_TRI * SQ3  # 17.32...


def prism():
    """A triangular prism (corners 10 mm from the axis), 20 high: Luca's screenshot."""
    pts = [
        V(
            R_TRI * math.cos(math.radians(90 + 120 * k)),
            R_TRI * math.sin(math.radians(90 + 120 * k)),
            0,
        )
        for k in range(3)
    ]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(0, 0, H_TRI))


def top_edges(shape, z):
    return [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, start=1)
        if len(e.Vertexes) == 2 and all(abs(v.Point.z - z) < 1e-9 for v in e.Vertexes)
    ]


def edge_between(shape, a, b):
    for i, edge in enumerate(shape.Edges, start=1):
        ends = [v.Point for v in edge.Vertexes]
        if len(ends) == 2 and (
            ((ends[0] - a).Length < 1e-6 and (ends[1] - b).Length < 1e-6)
            or ((ends[0] - b).Length < 1e-6 and (ends[1] - a).Length < 1e-6)
        ):
            return "Edge%d" % i
    raise ValueError("no edge from %s to %s" % (a, b))


def box():
    return Part.makeBox(40, 30, 10)


def step_block():
    """A box 40 x 30 x 10 with a block 40 x 15 x 10 on its back half: an inside corner along x
    at y = 15, z = 10 (the lower top face in front, the block's wall behind)."""
    return Part.makeBox(40, 30, 10).fuse(Part.makeBox(40, 15, 10, V(0, 15, 10))).removeSplitter()


def spec_of(rows, groups):
    spec = fillet_core.default_spec("fillet")
    spec["sets"] = []
    for row in rows:
        one = fillet_core.new_set("fillet")
        one.update(row)
        spec["sets"].append(one)
    flat, counts = fillet_core.join_refs(groups)
    for one, count in zip(spec["sets"], counts):
        one["count"] = count
    return spec, flat


def build(shape, rows, groups):
    spec, flat = spec_of(rows, groups)
    return fillet_sets.compute(shape, spec, flat)


def refused(shape, rows, groups):
    try:
        build(shape, rows, groups)
    except blend.BlendError as exc:
        return str(exc)
    return None


# -- measuring ------------------------------------------------------------------------------------
def gone_to(shape, point, direction, far=12.0):
    """How far from `point` (on an outside edge) along `direction` (along a face, away from
    the edge) the material of `shape` is gone: past it the point lies on the face again."""
    lo, hi = 0.0, far
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if shape.isInside(point + direction * mid, 1e-9, True):
            hi = mid
        else:
            lo = mid
    return hi


def filled_to(shape, point, direction, far=12.0):
    """How far from `point` (on an inside corner) along `direction` (along a face) material was
    added: closer, the point lies inside the solid (not on its face)."""
    lo, hi = 0.0, far
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if shape.isInside(point + direction * mid, 1e-9, False):
            lo = mid
        else:
            hi = mid
    return lo


def meets(shape, line_point, line_dir, plane_point, plane_normal):
    """(distance, point) of the line where the round of `shape` meets the plane face through
    `plane_point` across `plane_normal`: the edge of a curved face of `shape` that lies in
    that plane, runs along `line_dir` and is nearest the old edge (the line through
    `line_point` along `line_dir`); its distance from that line at its middle. None when
    there is none. (Read off the solid's edges: probing points just inside a face the round
    is tangent to cannot tell where it starts closer than about 1e-4 mm.)"""
    line_dir = V(line_dir)
    line_dir.normalize()
    best = None
    for face in shape.Faces:
        if face.Surface.__class__.__name__ == "Plane":
            continue
        for edge in face.Edges:
            ends = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
            mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            if any(abs((p - plane_point).dot(plane_normal)) > 1e-7 for p in ends + [mid]):
                continue
            along = ends[1] - ends[0]
            if along.Length < 1e-6 or abs(abs(along.normalize().dot(line_dir)) - 1.0) > 1e-9:
                continue
            offset = mid - line_point
            distance = (offset - line_dir * offset.dot(line_dir)).Length
            if best is None or distance < best[0]:
                best = (distance, mid)
    return best


def tangent_at(shape, point, normal):
    """The angle (radians) between `normal` and the normal of the curved face of `shape` at
    `point` (where the round meets a face): 0 when the round is tangent to that face."""
    best = None
    for face in shape.Faces:
        if face.Surface.__class__.__name__ == "Plane":
            continue
        d = face.distToShape(Part.Vertex(point))[0]
        if best is None or d < best[0]:
            best = (d, face)
    if best is None or best[0] > 1e-5:
        return None
    face = best[1]
    u, v = face.Surface.parameter(point)
    n = face.normalAt(u, v)
    return min(n.getAngle(normal), n.getAngle(normal * -1.0))


def side_depth(shape, a, b, f):
    """The radius of a round on the top edge a-b of the prism at fraction f: how far down its
    side face the material is gone."""
    d = b - a
    d.normalize()
    out = d.cross(V(0, 0, 1))
    if out.dot((a + b) * 0.5) < 0:
        out = out * -1.0
    p = a + (b - a) * f - out * 1e-9
    return gone_to(shape, p, V(0, 0, -1))


# -- Variable radius on several edges (bug 6) ------------------------------------------------------
def case_luca_triangle():
    """Luca's case: the three top edges in one Variable set, 1 -> 1 mm: the same solid as a
    constant 1 mm fillet of them (OpenCASCADE's own), and through a step in a document."""
    shape = prism()
    top = top_edges(shape, H_TRI)
    _print(len(top) == 3, "the prism has three top edges")
    result = build(shape, [{"radius_type": "variable", "start": 1.0, "end": 1.0}], [top])
    const = shape.makeFillet(1.0, [shape.getElement(n) for n in top])
    _print(
        result.isValid() and close(result.Volume, const.Volume, 1e-9),
        "Variable 1 -> 1 on the three top edges = the constant 1 mm fillet (%.9f vs %.9f)"
        % (result.Volume, const.Volume),
    )


def case_closed_loop():
    """1 -> 3 mm round the triangle's top: a loop, it starts at the first picked edge's first
    vertex and returns there; 5/3 and 7/3 at the other two corners (one radius at each); the
    middle of each edge halfway between its corners (OpenCASCADE's law along an edge is flat at
    its ends and symmetric about its middle)."""
    shape = prism()
    top = top_edges(shape, H_TRI)
    result = build(shape, [{"radius_type": "variable", "start": 1.0, "end": 3.0}], [top])
    _print(result.isValid() and len(result.Solids) == 1, "1 -> 3 round the loop: one valid solid")
    info = blend.ShapeInfo(shape)
    layout = fillet_sets.Layout(info, top)
    _print(len(layout.runs) == 1 and layout.runs[0]["closed"], "the three top edges are one loop")
    edges = layout.edges_of(0)
    _print(edges[0][0] == top[0] and not edges[0][2], "it starts with the first picked edge")
    corners = []
    for name, edge, rev in edges:
        a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        corners.append((b, a) if rev else (a, b))
    # the corners in the run's order: start A, then B, C
    law = [1.0, 5.0 / 3.0, 7.0 / 3.0, 3.0]
    for k, (a, b) in enumerate(corners):
        at_start = side_depth(result, a, b, 0.0)
        at_end = side_depth(result, a, b, 1.0)
        middle = side_depth(result, a, b, 0.5)
        if k > 0:  # (at A the loop closes: 1 on one side, 3 on the other)
            _print(
                abs(at_start - law[k]) < 1e-3,
                "edge %d starts at the corner with %.4f (corner radius %.4f)"
                % (k + 1, at_start, law[k]),
            )
        if k < 2:
            _print(
                abs(at_end - law[k + 1]) < 1e-3,
                "edge %d ends at the corner with %.4f (corner radius %.4f): no step"
                % (k + 1, at_end, law[k + 1]),
            )
        mid = (law[k] + law[k + 1]) / 2.0
        _print(
            abs(middle - mid) < 1e-3, "edge %d middle %.4f (expected %.4f)" % (k + 1, middle, mid)
        )
    # the start and the end, a little away from A (where the two meet with their two radii)
    a, b = corners[0]
    near_start = side_depth(result, a, b, 0.06)
    a, b = corners[2]
    near_end = side_depth(result, a, b, 0.94)
    _print(
        1.0 <= near_start < 1.05 and 2.95 < near_end <= 3.0 + 1e-6,
        "start radius 1 (%.4f), end radius 3 (%.4f)" % (near_start, near_end),
    )


def case_open_chain():
    """1 -> 3 mm on two top edges of a box that meet at a corner (front then right): start 1 at
    the front edge's free end, the corner 1 + 2 * 40/70, end 3 at the right edge's free end."""
    shape = box()
    front = edge_between(shape, V(0, 0, 10), V(40, 0, 10))
    right = edge_between(shape, V(40, 0, 10), V(40, 30, 10))
    result = build(shape, [{"radius_type": "variable", "start": 1.0, "end": 3.0}], [[front, right]])
    _print(result.isValid(), "open chain of two edges: valid")
    info = blend.ShapeInfo(shape)
    layout = fillet_sets.Layout(info, [front, right])
    _print(len(layout.runs) == 1 and not layout.runs[0]["closed"], "two edges at a corner: one run")
    edge = shape.getElement(front)
    start = edge.valueAt(edge.FirstParameter)
    corner = V(40, 0, 10)
    # (the run follows the front edge's own way: from (0, 0) it starts there; from (40, 0)
    # the right edge is behind it and the run starts at (40, 30))
    del edge, start
    run_start = layout.runs[0]["vertices"][0]
    first = layout.vertices.points[run_start]
    last = layout.vertices.points[layout.runs[0]["vertices"][-1]]
    shared = 1.0 + 2.0 * (first - corner).Length / 70.0
    down = V(0, 0, -1)

    def radius_at(point, face_normal):
        return gone_to(result, point - face_normal * 1e-9, down)

    for point, expect in ((first, 1.0), (last, 3.0)):
        normal = V(0, -1, 0) if abs(point.y) < 1e-9 else V(1, 0, 0)
        found = radius_at(point, normal)
        _print(
            abs(found - expect) < 1e-3, "free end %s: %.5f (expected %g)" % (point, found, expect)
        )
    for normal in (V(0, -1, 0), V(1, 0, 0)):
        found = radius_at(corner, normal)
        _print(
            abs(found - shared) < 1e-3,
            "the shared corner, on the %s face: %.5f (expected %.5f, one radius)"
            % ("front" if normal.y else "right", found, shared),
        )


def case_two_separate_edges():
    """Two separate top edges of a box (front and back), 1 -> 2: each is a run of its own,
    Start at its own start and End at its end; a radius point on the second edge (run 1)."""
    shape = box()
    front = edge_between(shape, V(0, 0, 10), V(40, 0, 10))
    back = edge_between(shape, V(0, 30, 10), V(40, 30, 10))
    rows = [{"radius_type": "variable", "start": 1.0, "end": 2.0, "points": [[0.5, 3.0, 1]]}]
    result = build(shape, rows, [[front, back]])
    _print(result.isValid(), "two separate edges, a point on the second: valid")
    info = blend.ShapeInfo(shape)
    layout = fillet_sets.Layout(info, [front, back])
    _print(len(layout.runs) == 2, "two runs")
    down = V(0, 0, -1)
    for k, (name, y_out) in enumerate(((front, V(0, -1, 0)), (back, V(0, 1, 0)))):
        edge = shape.getElement(name)
        a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        r_a = gone_to(result, a - y_out * 1e-9, down)
        r_b = gone_to(result, b - y_out * 1e-9, down)
        middle = gone_to(result, (a + b) * 0.5 - y_out * 1e-9, down)
        expect_mid = 1.5 if k == 0 else 3.0
        _print(
            abs(r_a - 1.0) < 1e-3 and abs(r_b - 2.0) < 1e-3 and abs(middle - expect_mid) < 1e-3,
            "edge %d: start %.4f, middle %.4f, end %.4f (expected 1, %g, 2)"
            % (k + 1, r_a, middle, r_b, expect_mid),
        )


def case_smooth_loop():
    """A circle (a cylinder's top edge) is a loop that goes on smoothly where it starts: Start
    and End must be equal (OpenCASCADE would make the whole loop the Start Radius)."""
    shape = Part.makeCylinder(10, 20)
    circle = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, start=1)
        if e.Curve.__class__.__name__ == "Circle" and abs(e.BoundBox.ZMin - 20) < 1e-9
    ]
    text = refused(shape, [{"radius_type": "variable", "start": 1.0, "end": 3.0}], [circle])
    _print(
        text is not None and "Start and End Radius must be the same" in text,
        "a circle with start 1, end 3: refused with the reason (%s)" % text,
    )
    result = build(
        shape,
        [{"radius_type": "variable", "start": 1.0, "end": 1.0, "points": [[0.5, 3.0]]}],
        [circle],
    )
    edge = shape.getElement(circle[0])
    point = edge.valueAt(edge.FirstParameter + math.pi)
    out = V(point.x, point.y, 0)
    out.normalize()
    found = gone_to(result, point - out * 1e-9, V(0, 0, -1))
    _print(abs(found - 3.0) < 2e-3, "1, a point of 3 halfway round, 1: %.4f there" % found)


def case_variable_too_big():
    shape = prism()
    top = top_edges(shape, H_TRI)
    text = refused(shape, [{"radius_type": "variable", "start": 1.0, "end": 20.0}], [top])
    from fission180 import value_limits

    _print(
        text is not None and value_limits.is_limit_error(text),
        "end radius 20 on the triangle: refused as too big (the search for the largest that "
        "fits starts): %s" % text,
    )


# -- Asymmetric (bug 7) ----------------------------------------------------------------------------
def case_box_edge():
    """D1 = 2, D2 = 4 on the front top edge of a box, and flipped: where the round meets the top
    and the front face, tangent there, the volume (1 - pi/4) D1 D2 L."""
    shape = box()
    front = edge_between(shape, V(0, 0, 10), V(40, 0, 10))
    info = blend.ShapeInfo(shape)
    ref = blend.reference_face(info, front, False)
    ref_face = info.frame(front)["faces"][ref]
    ref_top = abs(ref_face.Surface.Axis.z) > 0.5  # Distance 1 on the top (the reference face)
    found = {}
    for flip in (False, True):
        result = build(
            shape,
            [{"radius_type": "asymmetric", "distance": 2.0, "distance2": 4.0, "flip": flip}],
            [[front]],
        )
        on_top = meets(result, V(0, 0, 10), V(1, 0, 0), V(0, 0, 10), V(0, 0, 1))
        on_front = meets(result, V(0, 0, 10), V(1, 0, 0), V(0, 0, 0), V(0, 1, 0))
        top, side = on_top[0], on_front[0]
        found[flip] = (top, side)
        d1_top = ref_top != flip
        expect = (2.0, 4.0) if d1_top else (4.0, 2.0)
        _print(
            abs(top - expect[0]) < 1e-6 and abs(side - expect[1]) < 1e-6,
            "box edge, flip %s: meets the top %.9f, the front %.9f from the edge (expected %g, %g)"
            % (flip, top, side, expect[0], expect[1]),
        )
        t1 = tangent_at(result, on_top[1], V(0, 0, 1))
        t2 = tangent_at(result, on_front[1], V(0, -1, 0))
        _print(
            t1 is not None and t2 is not None and t1 < 1e-6 and t2 < 1e-6,
            "tangent to the top and the front there (%s, %s rad)" % (t1, t2),
        )
        removed = shape.Volume - result.Volume
        expect_v = (1.0 - math.pi / 4.0) * 8.0 * 40.0
        _print(
            result.isValid() and close(removed, expect_v, 1e-9),
            "box edge flip %s: removes %.9f mm3 = (1 - pi/4) * 2 * 4 * 40 = %.9f"
            % (flip, removed, expect_v),
        )
    _print(
        abs(found[False][0] - found[True][1]) < 1e-9
        and abs(found[False][1] - found[True][0]) < 1e-9,
        "Flip swaps the faces",
    )


def case_inside_corner():
    """D1 = 2, D2 = 4 in the inside corner of a step block: the fill, where it meets the floor
    and the wall, tangent there, the volume added (1 - pi/4) D1 D2 L; flipped too."""
    shape = step_block()
    corner = edge_between(shape, V(0, 15, 10), V(40, 15, 10))
    found = {}
    for flip in (False, True):
        result = build(
            shape,
            [{"radius_type": "asymmetric", "distance": 2.0, "distance2": 4.0, "flip": flip}],
            [[corner]],
        )
        on_floor = meets(result, V(0, 15, 10), V(1, 0, 0), V(0, 0, 10), V(0, 0, 1))
        on_wall = meets(result, V(0, 15, 10), V(1, 0, 0), V(0, 15, 0), V(0, 1, 0))
        floor, wall = on_floor[0], on_wall[0]
        found[flip] = (floor, wall)
        _print(
            sorted((floor, wall))[0] - 2.0 < 1e-6
            and abs(sorted((floor, wall))[0] - 2.0) < 1e-6
            and abs(sorted((floor, wall))[1] - 4.0) < 1e-6,
            "inside corner, flip %s: meets the floor %.9f, the wall %.9f from the corner"
            % (flip, floor, wall),
        )
        t1 = tangent_at(result, on_floor[1], V(0, 0, 1))
        t2 = tangent_at(result, on_wall[1], V(0, 1, 0))
        _print(
            t1 is not None and t2 is not None and t1 < 1e-6 and t2 < 1e-6,
            "tangent to the floor and the wall (%s, %s rad)" % (t1, t2),
        )
        added = result.Volume - shape.Volume
        expect_v = (1.0 - math.pi / 4.0) * 8.0 * 40.0
        _print(
            result.isValid() and close(added, expect_v, 1e-9),
            "inside corner flip %s: adds %.9f mm3 (expected %.9f)" % (flip, added, expect_v),
        )
    _print(
        abs(found[False][0] - found[True][1]) < 1e-6
        and abs(found[False][1] - found[True][0]) < 1e-6,
        "Flip swaps the faces in the inside corner",
    )


def case_equal_distances():
    """Equal distances = the constant round of that radius (on a 90 degree edge the round meets
    each face one radius away): a box edge (3 mm), the triangle's top loop (1 mm, mitred
    corners = OpenCASCADE's), an inside corner (2 mm)."""
    shape = box()
    front = edge_between(shape, V(0, 0, 10), V(40, 0, 10))
    asym = build(
        shape, [{"radius_type": "asymmetric", "distance": 3.0, "distance2": 3.0}], [[front]]
    )
    const = shape.makeFillet(3.0, [shape.getElement(front)])
    _print(
        close(asym.Volume, const.Volume, 1e-9),
        "box edge 3 / 3 = fillet 3 (%.9f vs %.9f)" % (asym.Volume, const.Volume),
    )
    shape = prism()
    top = top_edges(shape, H_TRI)
    asym = build(shape, [{"radius_type": "asymmetric", "distance": 1.0, "distance2": 1.0}], [top])
    const = shape.makeFillet(1.0, [shape.getElement(n) for n in top])
    _print(
        close(asym.Volume, const.Volume, 1e-9),
        "triangle top 1 / 1 = fillet 1 (%.9f vs %.9f)" % (asym.Volume, const.Volume),
    )
    shape = step_block()
    corner = edge_between(shape, V(0, 15, 10), V(40, 15, 10))
    asym = build(
        shape, [{"radius_type": "asymmetric", "distance": 2.0, "distance2": 2.0}], [[corner]]
    )
    const = shape.makeFillet(2.0, [shape.getElement(corner)])
    _print(
        close(asym.Volume, const.Volume, 1e-9),
        "inside corner 2 / 2 = fillet 2 (%.9f vs %.9f)" % (asym.Volume, const.Volume),
    )


def case_triangle_loop():
    """D1 = 2, D2 = 4 round the triangle's top with Tangent Chain on (one loop): Distance 1 on
    the same face of every edge, the rounds meeting at the planes halving the corners; the
    volume 3 A (L - 2 sqrt(3) xbar)."""
    shape = prism()
    top = top_edges(shape, H_TRI)
    for flip in (False, True):
        rows = [
            {
                "radius_type": "asymmetric",
                "distance": 2.0,
                "distance2": 4.0,
                "flip": flip,
                "tangent_chain": True,
            }
        ]
        result = build(shape, rows, [top])
        tops, sides = [], []
        for name in top:
            edge = shape.getElement(name)
            a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
            mid = (a + b) * 0.5
            out = V(mid.x, mid.y, 0)
            out.normalize()
            tops.append(meets(result, a, b - a, a, V(0, 0, 1))[0])
            sides.append(meets(result, a, b - a, a, out)[0])
        same = max(tops) - min(tops) < 1e-9 and max(sides) - min(sides) < 1e-9
        pair = sorted((tops[0], sides[0]))
        _print(
            same and abs(pair[0] - 2.0) < 1e-6 and abs(pair[1] - 4.0) < 1e-6,
            "triangle top, flip %s: every edge's round meets the top %.6f, the side %.6f away"
            % (flip, tops[0], sides[0]),
        )
        a_top = tops[0]
        area = (1.0 - math.pi / 4.0) * 8.0
        expect = 3.0 * area * (SIDE - 2.0 * SQ3 * XBAR * a_top)
        removed = shape.Volume - result.Volume
        # (the mitres' intersection curves are OpenCASCADE's approximations: 1e-5)
        _print(
            result.isValid() and close(removed, expect, 1e-5),
            "triangle top 2 / 4 flip %s removes %.6f mm3 (expected %.6f)" % (flip, removed, expect),
        )


def case_asymmetric_refusals():
    """Too big is a limit (a smaller size cures it); an edge of another kind is not."""
    from fission180 import value_limits

    shape = box()
    front = edge_between(shape, V(0, 0, 10), V(40, 0, 10))
    info = blend.ShapeInfo(shape)
    ref = info.frame(front)["faces"][blend.reference_face(info, front, False)]
    ref_front = abs(ref.Surface.Axis.y) > 0.5  # (Distance 1 is on the front face)
    for flip in (False, True):
        on_front = "distance" if ref_front != flip else "distance2"
        row = {"radius_type": "asymmetric", "distance": 2.0, "distance2": 2.0, "flip": flip}
        row[on_front] = 12.0
        text = refused(shape, [row], [[front]])
        _print(
            text is not None and value_limits.is_limit_error(text),
            "flip %s: 12 mm down the 10 mm front face: too big (%s)" % (flip, text),
        )
        row[on_front] = 2.0
        row["distance" if on_front == "distance2" else "distance2"] = 12.0
        _print(
            refused(shape, [row], [[front]]) is None,
            "flip %s: 12 mm across the 30 mm top fits" % flip,
        )
    ok = build(shape, [{"radius_type": "asymmetric", "distance": 9.9, "distance2": 9.9}], [[front]])
    _print(ok.isValid(), "9.9 / 9.9 fits")
    # an edge between a flat face and a B-spline wall: not one a sweep makes
    sk = Part.BSplineCurve()
    sk.interpolate([V(0, 0, 0), V(10, 3, 0), V(20, -2, 0), V(30, 0, 0)])
    face = Part.Face(
        Part.Wire(
            [
                sk.toShape(),
                Part.makeLine(V(30, 0, 0), V(30, -10, 0)),
                Part.makeLine(V(30, -10, 0), V(0, -10, 0)),
                Part.makeLine(V(0, -10, 0), V(0, 0, 0)),
            ]
        )
    )
    solid = face.extrude(V(0, 0, 5))
    curve_top = [
        "Edge%d" % i
        for i, e in enumerate(solid.Edges, start=1)
        if e.Curve.__class__.__name__ == "BSplineCurve" and abs(e.BoundBox.ZMin - 5) < 1e-9
    ]
    text = refused(
        solid, [{"radius_type": "asymmetric", "distance": 1.0, "distance2": 0.5}], [curve_top]
    )
    _print(
        text is not None
        and not value_limits.is_limit_error(text)
        and "another kind: it is a freeform (spline) curve" in text,
        "a B-spline edge: refused with the reason, what the edge is, not as too big (%s)" % text,
    )
    # no live picture of a round the exact solid refuses at every size (Luca, 2026-12-18)
    spec, _flat = spec_of(
        [{"radius_type": "asymmetric", "distance": 1.0, "distance2": 0.5}], [curve_top]
    )
    try:
        fillet_live.Picture(blend.ShapeInfo(solid), spec, [curve_top])
        hidden = False
    except ValueError:
        hidden = True
    _print(hidden, "a B-spline edge: no live picture of the Asymmetric round")


def case_mixed_sets():
    """An Asymmetric set and a Constant set in one step: the constant one by OpenCASCADE, the
    asymmetric one swept, on separate edges of a box: the volumes add up."""
    shape = box()
    front = edge_between(shape, V(0, 0, 10), V(40, 0, 10))
    back = edge_between(shape, V(0, 30, 10), V(40, 30, 10))
    result = build(
        shape,
        [
            {"radius_type": "asymmetric", "distance": 2.0, "distance2": 4.0},
            {"radius_type": "constant", "radius": 1.5},
        ],
        [[front], [back]],
    )
    expect = (1.0 - math.pi / 4.0) * (8.0 + 1.5 * 1.5) * 40.0
    _print(
        result.isValid() and close(shape.Volume - result.Volume, expect, 1e-9),
        "two sets (asymmetric 2/4 + constant 1.5): %.9f removed (expected %.9f)"
        % (shape.Volume - result.Volume, expect),
    )


def _mixed_material(c, top, side, p):
    """True when `p` is material of the box 40 x 30 x 10 with its upright edges rounded at `c`
    and its top edges rounded Asymmetric (`top` along the top face, `side` down the side
    faces: a quarter ellipse), the top rounds mitred at the corners (each the plane halving
    the corner); worked out here without OpenCASCADE."""
    x, y, z = p.x, p.y, p.z
    if not (0.0 < x < 40.0 and 0.0 < y < 30.0 and 0.0 < z < 10.0):
        return False
    for cx, cy in ((0.0, 0.0), (40.0, 0.0), (40.0, 30.0), (0.0, 30.0)):
        dx, dy = abs(x - cx), abs(y - cy)
        if dx < c and dy < c and (dx - c) ** 2 + (dy - c) ** 2 > c * c:
            return False  # (a corner the upright round took away)
    v = 10.0 - z
    for u, owns in (
        (y, y <= min(x, 40.0 - x)),
        (30.0 - y, 30.0 - y <= min(x, 40.0 - x)),
        (x, x <= min(y, 30.0 - y)),
        (40.0 - x, 40.0 - x <= min(y, 30.0 - y)),
    ):
        if owns and u < top and v < side:
            if ((u - top) / top) ** 2 + ((v - side) / side) ** 2 > 1.0:
                return False  # (the top round took it away)
    return True


def _mixed_model(c, top, side, p, near=2e-4):
    """_mixed_material, or None when `p` lies within `near` of a boundary of it."""
    found = _mixed_material(c, top, side, p)
    for d in (
        V(near, 0, 0),
        V(-near, 0, 0),
        V(0, near, 0),
        V(0, -near, 0),
        V(0, 0, near),
        V(0, 0, -near),
    ):
        if _mixed_material(c, top, side, p + d) != found:
            return None
    return found


def case_mixed_corner_sizes():
    """Asymmetric 1 / 2 on a box's four top edges, Constant on its four upright edges: 0.5 and
    0.78 built, 0.9 to 1.9 were refused ("Largest radius that fits here: 0.78 mm"), 2 to 3
    built (the independent verifier, 2026-12-16). OpenCASCADE's booleans gave nothing to cut
    where an upright round between the two distances touches a top round at a point (both
    tangent to the side face there): fillet_section.asymmetric tries them again fuzzy. Every
    size builds a valid solid that is, point by point, the box with both rounds (worked out
    here), each top round tangent at its distances."""
    import random

    shape = box()
    tops = [
        edge_between(shape, V(0, 0, 10), V(40, 0, 10)),
        edge_between(shape, V(40, 0, 10), V(40, 30, 10)),
        edge_between(shape, V(40, 30, 10), V(0, 30, 10)),
        edge_between(shape, V(0, 30, 10), V(0, 0, 10)),
    ]
    uprights = [
        edge_between(shape, V(x, y, 0), V(x, y, 10))
        for x, y in ((0, 0), (40, 0), (40, 30), (0, 30))
    ]
    asym = {"radius_type": "asymmetric", "distance": 1.0, "distance2": 2.0}
    alone = build(shape, [asym], [tops])
    # (measured where the round leaves the face at a tangent: within 1e-3, as the other cases)
    top = gone_to(alone, V(20, 0, 10), V(0, 1, 0))
    side = gone_to(alone, V(20, 0, 10), V(0, 0, -1))
    _print(
        abs(top + side - 3.0) < 2e-3 and abs(abs(top - side) - 1.0) < 2e-3,
        "Asymmetric 1 / 2 alone on the top edges: %.6f along the top, %.6f down the side"
        % (top, side),
    )
    top, side = float(round(top)), float(round(side))
    rng = random.Random(7)
    points = []
    for cx, cy in ((0, 0), (40, 0), (40, 30), (0, 30)):
        for _ in range(110):
            points.append(
                V(cx + rng.uniform(-3.5, 3.5), cy + rng.uniform(-3.5, 3.5), rng.uniform(7.0, 10.2))
            )
    for _ in range(80):
        points.append(V(rng.uniform(4, 36), rng.uniform(-0.2, 3.0), rng.uniform(7.0, 10.2)))
        points.append(V(rng.uniform(-0.2, 3.0), rng.uniform(4, 26), rng.uniform(7.0, 10.2)))
    for c in (0.5, 0.9, 1.0, 1.25, 1.5, 1.9, 2.5):
        name = "Asymmetric 1 / 2 on the top edges, Constant %g on the upright ones" % c
        try:
            result = build(
                shape, [asym, {"radius_type": "constant", "radius": c}], [tops, uprights]
            )
        except blend.BlendError as exc:
            _print(False, "%s: built (refused: %s)" % (name, exc))
            continue
        bop = True
        try:
            result.check(True)
        except Exception:
            bop = False
        _print(
            result.isValid() and len(result.Solids) == 1 and bop,
            "%s: one valid solid (BOPCheck too)" % name,
        )
        wrong, looked = [], 0
        for p in points:
            want = _mixed_model(c, top, side, p)
            if want is None:
                continue
            looked += 1
            if bool(result.isInside(p, 1e-9, True)) != want:
                wrong.append(p)
        _print(
            looked > 500 and not wrong,
            "%s: point by point the box with both rounds (%d of %d points wrong%s)"
            % (name, len(wrong), looked, ": %s" % wrong[:3] if wrong else ""),
        )
        # each top round still lands at its own distances, away from the corners
        landed = [
            gone_to(result, V(20, 0, 10), V(0, 1, 0)),
            gone_to(result, V(20, 0, 10), V(0, 0, -1)),
            gone_to(result, V(0, 15, 10), V(1, 0, 0)),
            gone_to(result, V(0, 15, 10), V(0, 0, -1)),
        ]
        _print(
            all(abs(a - b) < 1e-3 for a, b in zip(landed, (top, side, top, side))),
            "%s: the top rounds land at %s" % (name, ["%.6f" % d for d in landed]),
        )


def case_mixed_corner_sizes_ai():
    """The verifier's call: fillet_sets with the Asymmetric 1 / 2 top set and a Constant 1.25
    upright set builds (it was refused: "Largest radius that fits here: 0.78 mm")."""
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    host = headless.HeadlessHost()
    for tool, args in (
        ("new_design", {"name": "AiMixedCorner"}),
        ("primitive", {"kind": "box", "plane": "XY", "length": 40, "width": 30, "height": 10}),
    ):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            _print(False, "AI setup %s: %s" % (tool, answer["text"]))
            return
    doc = App.ActiveDocument
    before = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1].Shape.Volume
    answer = headless.call(
        "fillet_sets",
        {
            "sets": [
                {
                    "edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4},
                    "radius_type": "asymmetric",
                    "distance": 1,
                    "distance2": 2,
                },
                {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 4}, "radius": 1.25},
            ]
        },
        host,
    )
    shape = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1].Shape
    _print(
        not answer["is_error"] and shape.isValid() and shape.Volume < before - 60.0,
        "AI: Asymmetric 1 / 2 on the top edges with Constant 1.25 on the upright ones builds: "
        "%s" % answer["text"][:200],
    )
    App.closeDocument(doc.Name)


def slot():
    """A slot 30 long, 10 wide (straight sides 20 long, half circles of radius 5), 10 high."""
    z = V(0, 0, 1)
    edges = [
        Part.makeLine(V(0, 0, 0), V(20, 0, 0)),
        Part.ArcOfCircle(Part.Circle(V(20, 5, 0), z, 5), -math.pi / 2, math.pi / 2).toShape(),
        Part.makeLine(V(20, 10, 0), V(0, 10, 0)),
        Part.ArcOfCircle(Part.Circle(V(0, 5, 0), z, 5), math.pi / 2, 3 * math.pi / 2).toShape(),
    ]
    return Part.Face(Part.Wire(edges)).extrude(V(0, 0, 10))


def case_slot_tangent_chain():
    """D1 1, D2 2 on a slot's top with Tangent Chain on (one click on a straight edge: the
    whole loop, half circles revolved): volume A (40 + 2 pi (5 - xbar_top)) (Pappus); Tangent
    Chain off: the straight edge alone, cut square where the half circles go on: A 20."""
    shape = slot()
    side = edge_between(shape, V(0, 0, 10), V(20, 0, 10))
    area = (1.0 - math.pi / 4.0) * 2.0
    for chain in (True, False):
        row = {
            "radius_type": "asymmetric",
            "distance": 1.0,
            "distance2": 2.0,
            "tangent_chain": chain,
        }
        result = build(shape, [row], [[side]])
        on_top = meets(result, V(0, 0, 10), V(1, 0, 0), V(0, 0, 10), V(0, 0, 1))
        top = on_top[0] if on_top else None
        removed = shape.Volume - result.Volume
        if chain:
            expect = area * (40.0 + 2.0 * math.pi * (5.0 - XBAR * top)) if top else None
            what = "slot's top loop (Tangent Chain on)"
        else:
            expect = area * 20.0
            what = "slot's straight edge alone (Tangent Chain off)"
        _print(
            result.isValid()
            and top is not None
            and min(abs(top - 1.0), abs(top - 2.0)) < 1e-6
            and close(removed, expect, 1e-6),
            "%s: meets the top %s, removes %.6f mm3 (expected %s)" % (what, top, removed, expect),
        )


def case_pocket_corner():
    """Two inside corners at a pocket's floor that meet at its corner run into each other's
    wall: D1 1, D2 2 (Distance 1 on the floor for both: they share it)."""
    shape = Part.makeBox(40, 30, 20).cut(Part.makeBox(20, 15, 10, V(10, 8, 10)))
    a = edge_between(shape, V(10, 8, 10), V(30, 8, 10))
    b_ = edge_between(shape, V(30, 8, 10), V(30, 23, 10))
    result = build(
        shape, [{"radius_type": "asymmetric", "distance": 1.0, "distance2": 2.0}], [[a, b_]]
    )
    floor_a = meets(result, V(10, 8, 10), V(1, 0, 0), V(0, 0, 10), V(0, 0, 1))
    floor_b = meets(result, V(30, 8, 10), V(0, 1, 0), V(0, 0, 10), V(0, 0, 1))
    _print(
        result.isValid()
        and floor_a is not None
        and floor_b is not None
        and abs(floor_a[0] - floor_b[0]) < 1e-9
        and result.Volume > shape.Volume,
        "a pocket's corner: both fills valid, the same distance on the floor they share (%s, %s)"
        % (floor_a and floor_a[0], floor_b and floor_b[0]),
    )


def case_ledge_feet():
    """Luca's Body1 (bug 5): the prism's three feet on the cylinder's 2 mm ledge, D1 2, D2 4:
    built, the fill cut flush by the cylinder's wall (nothing past the radius of 24)."""
    cyl = Part.makeCylinder(24, 113)
    tri = [
        V(22 * math.cos(math.radians(90 + 120 * k)), 22 * math.sin(math.radians(90 + 120 * k)), 113)
        for k in range(3)
    ]
    pr = Part.Face(Part.makePolygon(tri + [tri[0]])).extrude(V(0, 0, 27))
    shape = Part.Solid(cyl.fuse(pr).removeSplitter().Shells[0])
    feet = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, start=1)
        if e.Curve.__class__.__name__ == "Line"
        and all(abs(v.Point.z - 113) < 1e-9 for v in e.Vertexes)
    ]
    for d1, d2 in ((2.0, 4.0), (4.0, 2.0)):
        result = build(
            shape, [{"radius_type": "asymmetric", "distance": d1, "distance2": d2}], [feet]
        )
        outside = result.cut(Part.makeCylinder(24, 300, V(0, 0, -50))).Volume
        _print(
            result.isValid() and result.Volume > shape.Volume and outside < 1e-6,
            "Body1's feet, asymmetric %g / %g: built, added %.4f mm3, %.2e past the wall"
            % (d1, d2, result.Volume - shape.Volume, outside),
        )


# -- the step in a document: saved, reopened, Press Pull, live picture ----------------------------
def case_document_step():
    from fission180 import bodies

    folder = tempfile.mkdtemp(prefix="fission180-varasym-")
    path = os.path.join(folder, "varasym.FCStd")
    doc = App.newDocument("VarAsym")
    try:
        volumes = {}
        for what, shape, rows, groups in (
            ("variable", prism(), [{"radius_type": "variable", "start": 1.0, "end": 3.0}], None),
            (
                "asymmetric",
                box(),
                [{"radius_type": "asymmetric", "distance": 2.0, "distance2": 4.0, "flip": True}],
                None,
            ),
        ):
            if what == "variable":
                groups = [top_edges(shape, H_TRI)]
            else:
                groups = [[edge_between(shape, V(0, 0, 10), V(40, 0, 10))]]
            body = bodies.new_body(doc, what)
            base = doc.addObject("Part::Feature", "Base" + what)
            base.Shape = shape
            body.BaseFeature = base
            doc.recompute()
            spec, flat = spec_of(rows, groups)
            preview = fillet_sets.compute(base.Shape, spec, flat)
            step = fillet_sets.make(body, base, spec, flat)
            doc.recompute()
            state = list(step.State)
            _print(
                "Invalid" not in state and close(step.Shape.Volume, preview.Volume, 1e-12),
                "%s: the step builds the preview's solid (%.9f vs %.9f, %s)"
                % (what, step.Shape.Volume, preview.Volume, state),
            )
            volumes[step.Name] = step.Shape.Volume
            if what == "asymmetric":
                prop, label = fillet_sets.size_of_face(
                    step,
                    [f for f in step.Shape.Faces if f.Surface.__class__.__name__ != "Plane"][0],
                )
                _print(
                    prop == "Size1" and label == "Distance 1 (set 1)",
                    "Press Pull edits Distance 1 (%s, %s)" % (prop, label),
                )
                _print(
                    abs(step.Size1.Value - 2.0) < 1e-12 and abs(step.SizeB1.Value - 4.0) < 1e-12,
                    "its two distances are properties (Size1 %s, SizeB1 %s)"
                    % (step.Size1, step.SizeB1),
                )
                info = blend.ShapeInfo(base.Shape)
                picture = fillet_live.Picture(info, spec, groups)
                pts = picture.points(spec)
                _print(pts.shape[0] == picture.count, "the live picture of the asymmetric round")
            else:
                info = blend.ShapeInfo(base.Shape)
                picture = fillet_live.Picture(info, spec, groups)
                _print(
                    picture.points(spec).shape[0] == picture.count,
                    "the live picture of the variable loop",
                )
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        for name, volume in volumes.items():
            step = doc.getObject(name)
            _print(
                step is not None
                and close(step.Shape.Volume, volume, 1e-9)
                and "Invalid" not in list(step.State),
                "%s reopened and rebuilt: the same solid" % name,
            )
        # Asymmetric edited through its property (Press Pull's box, a parameter): D1 3
        steps = [
            o
            for o in doc.Objects
            if fillet_sets.is_sets(o)
            and "Size1" in o.PropertiesList
            and "SizeB1" in o.PropertiesList
        ]
        if steps:
            step = steps[0]
            step.Size1 = 3.0
            doc.recompute()
            removed = 1200.0 * 10.0 - step.Shape.Volume
            expect = (1.0 - math.pi / 4.0) * 3.0 * 4.0 * 40.0
            _print(
                close(removed, expect, 1e-9),
                "Distance 1 set to 3 through its property: %.9f (expected %.9f)"
                % (removed, expect),
            )
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


# -- bug 5's open note: the live picture of feet only runs past the rim --------------------------
def case_live_feet_on_ledge():
    """The prism standing 2 mm inside a cylinder's rim, its three feet picked: the live picture
    is drawn while the bands stay on the ledge, and not past the rim (3.59 mm at the prism's
    corners: the exact solid is cut flush by the wall there)."""
    cyl = Part.makeCylinder(24, 113)
    tri = [
        V(22 * math.cos(math.radians(90 + 120 * k)), 22 * math.sin(math.radians(90 + 120 * k)), 113)
        for k in range(3)
    ]
    pr = Part.Face(Part.makePolygon(tri + [tri[0]])).extrude(V(0, 0, 27))
    shape = Part.Solid(cyl.fuse(pr).removeSplitter().Shells[0])
    feet = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, start=1)
        if e.Curve.__class__.__name__ == "Line"
        and all(abs(v.Point.z - 113) < 1e-9 for v in e.Vertexes)
    ]
    info = blend.ShapeInfo(shape)
    spec, _flat = spec_of([{"radius": 1.0}], [feet])
    picture = fillet_live.Picture(info, spec, [feet])
    shown = []
    for r in (1.0, 2.0, 3.5, 3.6, 7.5):
        spec["sets"][0]["radius"] = r
        try:
            picture.points(spec)
            shown.append(r)
        except ValueError:
            pass
    _print(
        shown == [1.0, 2.0, 3.5],
        "feet on the ledge: drawn at 1, 2, 3.5; not at 3.6, 7.5 (%s)" % shown,
    )


def case_live_bracket():
    """An L bracket's inside corner (a base 40 x 30 x 5, a wall 5 thick and 20 high at its
    back): the base's and the wall's side rims pass through the ends of the corner edge (they
    do not count); the room is 25 on the base (to its front rim) and 15 up the wall (to its
    top): the band is drawn up to 14.9, not past the wall's top."""
    shape = Part.makeBox(40, 30, 5).fuse(Part.makeBox(40, 5, 20, V(0, 25, 0))).removeSplitter()
    corner = edge_between(shape, V(0, 25, 5), V(40, 25, 5))
    info = blend.ShapeInfo(shape)
    spec, _flat = spec_of([{"radius": 1.0}], [[corner]])
    picture = fillet_live.Picture(info, spec, [[corner]])
    shown = []
    for r in (1.0, 10.0, 14.9, 24.0, 26.0):
        spec["sets"][0]["radius"] = r
        try:
            picture.points(spec)
            shown.append(r)
        except ValueError:
            pass
    rooms = [e.room for e in picture.edges]
    _print(
        shown == [1.0, 10.0, 14.9]
        and len(rooms) == 1
        and sorted(round(x, 9) for x in rooms[0]) == [15.0, 25.0],
        "an L bracket's corner: room 25 on the base, 15 up the wall (%s); drawn up to 14.9, "
        "not at 24, 26 (%s)" % (rooms, shown),
    )


# -- the AI tool (fillet_sets) ---------------------------------------------------------------------
def case_ai_tool():
    """The AI's fillet_sets tool takes the new options: its catalogue example (Variable round the
    plate's top loop, Asymmetric on its vertical edges) builds, and a row without its distances
    is refused before anything is built."""
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import catalog, headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        return answer["is_error"], answer["text"]

    for tool, args in (
        ("new_design", {"name": "AiVarAsym"}),
        ("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}),
        ("extrude", {"profile": "Sketch1", "distance": 10}),
    ):
        error, text = call(tool, args)
        if error:
            _print(False, "AI setup %s: %s" % (tool, text))
            return
    examples = catalog.tool("fillet_sets")["examples"]
    args = examples[-1]["arguments"]
    _print(
        args["sets"][0].get("radius_type") == "variable"
        and args["sets"][1].get("radius_type") == "asymmetric",
        "the catalogue's example has a variable and an asymmetric set",
    )
    error, text = call("fillet_sets", args)
    _print(not error and "Done" in text, "the example builds: %s" % text[:200])
    doc = App.ActiveDocument
    bodies_ = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    shape = bodies_[0].Shape if bodies_ else None
    _print(
        shape is not None and shape.isValid() and len(shape.Solids) == 1 and shape.Volume < 24000.0,
        "a valid solid, rounded (%.3f mm3)" % (shape.Volume if shape is not None else -1),
    )
    error, text = call(
        "fillet_sets",
        {
            "sets": [
                {
                    "edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
                    "radius_type": "asymmetric",
                }
            ]
        },
    )
    _print(
        error and "distance" in text, "asymmetric without its distances: refused (%s)" % text[:160]
    )
    App.closeDocument(doc.Name)


def main():
    for case in (
        case_luca_triangle,
        case_closed_loop,
        case_open_chain,
        case_two_separate_edges,
        case_smooth_loop,
        case_variable_too_big,
        case_box_edge,
        case_inside_corner,
        case_equal_distances,
        case_triangle_loop,
        case_asymmetric_refusals,
        case_mixed_sets,
        case_mixed_corner_sizes,
        case_mixed_corner_sizes_ai,
        case_slot_tangent_chain,
        case_pocket_corner,
        case_ledge_feet,
        case_document_step,
        case_live_feet_on_ledge,
        case_live_bracket,
        case_ai_tool,
    ):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("fillet varasym done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
