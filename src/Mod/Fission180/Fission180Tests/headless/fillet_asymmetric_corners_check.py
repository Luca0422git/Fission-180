# SPDX-License-Identifier: LGPL-2.1-or-later
"""Asymmetric fillets where picked edges meet at corners, run in real FreeCAD without a window
(Fission180Tests/unit/test_fillet_asymmetric_corners_freecad.py runs it).

Found by the independent verifier (2026-12-16) on a 40 x 30 x 20 box:
  1. Asymmetric 2 / 2 on all 12 edges was refused ("An Asymmetric round cannot make this
     corner..."), while Constant 2 on the same edges builds;
  2. the top 4 + vertical 4 edges at 2 / 3 were refused (three picked edges at a corner);
  3. Constant 2 on a vertical edge with Asymmetric 1 / 3 on the top edge, two sets, was refused
     ("the sets do not fit together", the search then held it at 1.51);
  4. the AI built an asymmetric set without distance2 with 1 mm there.

Now (fillet_sets._swept, fillet_section.asymmetric):
  * equal distances are OpenCASCADE's own round of radius d tan(gamma / 2), as a Constant set
    (spherical corners): the same solid as Constant;
  * where picked outside edges meet in a way a mitre cannot join (three at a box's corner, two
    whose sections are not mirror images), each round runs on through the corner and what they
    take away together makes it: the rounds meet in creases where their surfaces cross, which
    run together at one point;
  * inside corners round a pocket's corner (three of them too) run into each other's walls;
  * a round of another set that changed the corner is met the same way (the Asymmetric round
    runs on through it).

Measured on the solids (every build goes through fillet_sets.compute, the function the dialog's
preview, OK and its search for the largest size that fits use):
  * a valid single solid that OpenCASCADE's check of booleans passes;
  * where each round meets each face away from the corners, read off the solid's edges: the
    distance the set gives that face (within 1e-6 mm), the round tangent to the face there;
  * the volume between those of the Constant rounds of the smaller and the larger distance;
  * nothing taken away (or added) outside the reach of the rounds: the boxes D1 x D2 along the
    picked edges;
  * at a corner where three rounds meet: one point where three curved faces meet.

Prints "fillet asymcorners OK|BAD <what>" per check and "fillet asymcorners done <n>".
"""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless.fillet_variable_asymmetric_check import (
    build,
    close,
    edge_between,
    meets,
    refused,
    tangent_at,
)
from fission180 import blend, fillet_sets

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("fillet asymcorners %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def asym(d1, d2, **more):
    row = {"radius_type": "asymmetric", "distance": d1, "distance2": d2}
    row.update(more)
    return row


def const(r):
    return {"radius_type": "constant", "radius": r}


def names(shape):
    return ["Edge%d" % i for i in range(1, len(shape.Edges) + 1)]


def box():
    return Part.makeBox(40, 30, 20)


def pocket():
    """A box 40 x 30 x 20 with a pocket 20 x 15, 10 deep, in its top."""
    return Part.makeBox(40, 30, 20).cut(Part.makeBox(20, 15, 10, V(10, 8, 10)))


def pocket_edges(shape):
    """The pocket's four floor edges and four upright edges (its inside corners)."""
    out = []
    for name in names(shape):
        b = shape.getElement(name).BoundBox
        if b.XMin < 9.9 or b.XMax > 30.1 or b.YMin < 7.9 or b.YMax > 23.1:
            continue
        if b.ZMin > 19.9 or b.ZMax < 9.9:
            continue
        out.append(name)
    return out


# -- measuring ------------------------------------------------------------------------------------
def sound(shape):
    """A valid single solid that OpenCASCADE's check of booleans finds nothing wrong with."""
    try:
        copy = shape.copy()
        copy.limitTolerance(1e-5)
        copy.check(True)
    except Exception:
        return False
    return shape.isValid() and len(shape.Solids) == 1


def sides(shape, row, refs):
    """[(edge, (face, distance), (face, distance))] of an Asymmetric row on `shape`: the
    distance the set gives each face of each edge (fillet_sets.asymmetric_items)."""
    info = blend.ShapeInfo(shape)
    items, _square = fillet_sets.asymmetric_items(info, row, refs, row.get("tangent_chain", True))
    out = []
    for index, a, b in items:
        edge = shape.Edges[index - 1]
        f1, f2 = blend.faces_of(shape, edge)
        out.append((edge, (f1, a), (f2, b)))
    return out


def _plane(face, point):
    u, v = face.Surface.parameter(point)
    normal = face.normalAt(u, v)
    normal.normalize()
    return normal


def setbacks(result, shape, edge, landing, tol=1e-6):
    """(ok, text) for one picked edge: where the round of `result` meets each of its two flat
    faces (the edge of the round face in that face's plane along the edge, read at its middle):
    the distance the set gives that face, and tangent there."""
    a = edge.valueAt(edge.FirstParameter)
    b = edge.valueAt(edge.LastParameter)
    direction = b - a
    ok, text = True, []
    for face, distance in landing:
        normal = _plane(face, (a + b) * 0.5)
        found = meets(result, a, direction, a, normal)
        if found is None:
            return False, "no edge of the round on the face across %s" % normal
        angle = tangent_at(result, found[1], normal)
        good = abs(found[0] - distance) < tol and angle is not None and angle < tol
        ok = ok and good
        text.append("%.9f (%g) %s rad" % (found[0], distance, angle))
    return ok, ", ".join(text)


def constant_sides(shape, row, refs):
    """sides() of a Constant row of radius r on edges between faces square to each other: r on
    both faces."""
    r = float(row["radius"])
    out = []
    for name in refs:
        edge = shape.getElement(name)
        f1, f2 = blend.faces_of(shape, edge)
        out.append((edge, (f1, r), (f2, r)))
    return out


def reach(shape, row_sides, depth=0.0, convex=True):
    """The boxes the rounds of a set reach on a part whose faces are square to each other:
    along each edge, for each face the strip the round covers on it (`distance` from the edge,
    away from the other face: into the part for an outside edge, into the air for an inside
    corner) and as deep, as one solid."""
    sign = -1.0 if convex else 1.0
    solids = []
    for edge, (f1, d1), (f2, d2) in row_sides:
        a = edge.valueAt(edge.FirstParameter)
        b = edge.valueAt(edge.LastParameter)
        m = (a + b) * 0.5
        n1, n2 = _plane(f1, m), _plane(f2, m)
        # (on face 1 the strip runs d1 from the edge, away from face 2: along -n2 on an
        # outside edge, +n2 in an inside corner)
        corners = []
        for p in (a, b):
            for s1 in (0.0, 1.0):
                for s2 in (0.0, 1.0):
                    corners.append(p + n2 * (sign * d1 * s1) + n1 * (sign * d2 * s2))
        bb = App.BoundBox()
        for p in corners:
            bb.add(p)
        bb.enlarge(depth)
        solids.append(
            Part.makeBox(
                max(bb.XLength, 1e-6),
                max(bb.YLength, 1e-6),
                max(bb.ZLength, 1e-6),
                V(bb.XMin, bb.YMin, bb.ZMin),
            )
        )
    out = solids[0]
    for solid in solids[1:]:
        out = out.fuse(solid)
    return out


def outside_reach(changed, region):
    """mm3 of `changed` (what a round took away or added) outside `region`."""
    try:
        return changed.cut(region).Volume
    except Exception:
        return float("inf")


def three_way_points(result, point, within):
    """Vertices of `result` within `within` of `point` where three or more curved faces meet."""
    found = []
    for vertex in result.Vertexes:
        if (vertex.Point - point).Length > within:
            continue
        faces = result.ancestorsOfType(vertex, Part.Face)
        curved = [f for f in faces if f.Surface.__class__.__name__ != "Plane"]
        unique = []
        for face in curved:
            if not any(face.isSame(u) for u in unique):
                unique.append(face)
        if len(unique) >= 3:
            found.append(vertex.Point)
    return found


def square(shape):
    """True when every two faces of `shape` that meet are square to each other or parallel
    (reach()'s boxes hold)."""
    for edge in shape.Edges:
        faces = blend.faces_of(shape, edge)
        if len(faces) != 2:
            continue
        m = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        try:
            d = abs(_plane(faces[0], m).dot(_plane(faces[1], m)))
        except Exception:
            return False
        if d > 1e-9 and abs(d - 1.0) > 1e-9:
            return False
    return True


def check_set(label, shape, rows, groups, convex=True, corners=()):
    """Build, then the checks of the module's text; returns the result (or None)."""
    try:
        result = build(shape, rows, groups)
    except blend.BlendError as exc:
        _print(False, "%s: refused (%s)" % (label, exc))
        return None
    _print(sound(result), "%s: one valid solid, its booleans checked" % label)
    all_sides = []
    for row, refs in zip(rows, groups):
        if row.get("radius_type") != "asymmetric":
            all_sides.extend(constant_sides(shape, row, refs))
            continue
        row_sides = sides(shape, row, refs)
        all_sides.extend(row_sides)
        worst = []
        for edge, s1, s2 in row_sides:
            ok, text = setbacks(result, shape, edge, (s1, s2))
            if not ok:
                worst.append(text)
        _print(
            not worst,
            "%s: every round meets its faces at its distances, tangent (%d edges)%s"
            % (label, len(row_sides), (": " + "; ".join(worst[:3])) if worst else ""),
        )
    if all_sides and square(shape):
        region = reach(shape, all_sides, 1e-7, convex)
        changed = shape.cut(result) if convex else result.cut(shape)
        spill = outside_reach(changed, region)
        _print(
            spill < 1e-9,
            "%s: nothing %s outside the reach of the rounds (%.3g mm3)"
            % (label, "taken" if convex else "added", spill),
        )
    for point in corners:
        within = 2.0 * max(max(r.get("distance", 0), r.get("distance2", 0)) for r in rows)
        found = three_way_points(result, point, within)
        _print(
            len(found) == 1,
            "%s: at the corner %s the three rounds meet at one point (%s)"
            % (label, point, [tuple(round(c, 4) for c in p) for p in found]),
        )
    return result


def between(label, result, low, high):
    """The result's volume between those of `low` and `high` (the Constant rounds)."""
    v = result.Volume
    lo, hi = min(low.Volume, high.Volume), max(low.Volume, high.Volume)
    _print(
        lo < v < hi,
        "%s: volume %.6f between the Constant rounds' %.6f and %.6f" % (label, v, lo, hi),
    )


# -- 1. equal distances: the Constant round ---------------------------------------------------------
def case_equal_is_constant():
    """2 / 2 on all 12 box edges: the same solid as Constant 2 (OpenCASCADE's own, spherical
    corners); 1.5 / 1.5 on a triangular prism's upright edges (a 60 degree wedge): the round
    meets each side 1.5 from the edge, the circular round of radius 1.5 tan(30 degrees)."""
    shape = box()
    every = names(shape)
    a = build(shape, [asym(2.0, 2.0)], [every])
    c = build(shape, [const(2.0)], [every])
    spheres = [f for f in a.Faces if f.Surface.__class__.__name__ == "Sphere"]
    _print(
        sound(a)
        and close(a.Volume, c.Volume, 1e-12)
        and len(a.Faces) == len(c.Faces)
        and len(spheres) == 8,
        "box, 12 edges, Asymmetric 2 / 2 = Constant 2 (%.9f vs %.9f, %d faces vs %d, %d ball "
        "corners)" % (a.Volume, c.Volume, len(a.Faces), len(c.Faces), len(spheres)),
    )
    for flip in (False, True):
        a = build(shape, [asym(3.0, 3.0, flip=flip)], [every])
        c = build(shape, [const(3.0)], [every])
        _print(
            close(a.Volume, c.Volume, 1e-12),
            "box, 12 edges, 3 / 3 flip %s = Constant 3 (%.9f)" % (flip, a.Volume),
        )
    # a 60 degree wedge
    r_tri = 10.0
    pts = [
        V(
            r_tri * math.cos(math.radians(90 + 120 * k)),
            r_tri * math.sin(math.radians(90 + 120 * k)),
            0,
        )
        for k in range(3)
    ]
    prism = Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(0, 0, 20))
    upright = [n for n in names(prism) if prism.getElement(n).BoundBox.ZLength > 19.0]
    a = build(prism, [asym(1.5, 1.5)], [upright])
    r = 1.5 * math.tan(math.radians(30.0))
    occ = prism.makeFillet(r, [prism.getElement(n) for n in upright])
    worst = 0.0
    for name in upright:
        edge = prism.getElement(name)
        for face in blend.faces_of(prism, edge):
            p, q = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
            found = meets(a, p, q - p, p, _plane(face, (p + q) * 0.5))
            worst = max(worst, abs(found[0] - 1.5) if found else 1e9)
    _print(
        sound(a) and close(a.Volume, occ.Volume, 1e-9) and worst < 1e-6,
        "triangular prism, upright edges, 1.5 / 1.5: meets each side 1.5 from the edge (worst "
        "%.2g), = the round of radius 1.5 tan 30 (%.9f vs %.9f)" % (worst, a.Volume, occ.Volume),
    )


# -- 2. a box's corners -------------------------------------------------------------------------
def case_box_corners():
    """2 / 3 on: the three edges at one corner (and 3 / 2), the top 4 + the upright 4 (the
    verifier's), all 12 (and flipped)."""
    shape = box()
    every = names(shape)
    top = [n for n in every if shape.getElement(n).BoundBox.ZMin > 19.9]
    upright = [n for n in every if shape.getElement(n).BoundBox.ZLength > 19.9]
    corner = V(40, 0, 20)
    three = [
        edge_between(shape, V(0, 0, 20), corner),
        edge_between(shape, V(40, 30, 20), corner),
        edge_between(shape, V(40, 0, 0), corner),
    ]
    tops = [V(x, y, 20) for x in (0, 40) for y in (0, 30)]
    allc = tops + [V(p.x, p.y, 0) for p in tops]
    c2 = build(shape, [const(2.0)], [every])
    c3 = build(shape, [const(3.0)], [every])
    for label, rows, picks, corners, lo_hi in (
        ("three edges at a corner, 2 / 3", [asym(2.0, 3.0)], three, [corner], None),
        ("three edges at a corner, 3 / 2", [asym(3.0, 2.0)], three, [corner], None),
        ("top 4 + upright 4, 2 / 3", [asym(2.0, 3.0)], top + upright, tops, None),
        ("all 12 edges, 2 / 3", [asym(2.0, 3.0)], every, allc, (c2, c3)),
        ("all 12 edges, 2 / 3 flipped", [asym(2.0, 3.0, flip=True)], every, allc, (c2, c3)),
        ("all 12 edges, 0.5 / 4", [asym(0.5, 4.0)], every, allc, None),
    ):
        result = check_set("box, " + label, shape, rows, [picks], corners=corners)
        if result is None:
            continue
        if lo_hi is None:
            lo = build(shape, [const(min(rows[0]["distance"], rows[0]["distance2"]))], [picks])
            hi = build(shape, [const(max(rows[0]["distance"], rows[0]["distance2"]))], [picks])
        else:
            lo, hi = lo_hi
        between("box, " + label, result, lo, hi)


def regular_prism(n, radius, height):
    pts = [
        V(
            radius * math.cos(math.radians(90 + 360.0 * k / n)),
            radius * math.sin(math.radians(90 + 360.0 * k / n)),
            0,
        )
        for k in range(n)
    ]
    return Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(V(0, 0, height)), pts


def case_prisms():
    """Corners that are not square: a triangular prism's 9 edges (60 degree upright edges, 60
    degree corners on the top) and a hexagonal prism's top + upright edges (120 degree corners),
    2 / 3: each round at its distances and tangent, the volume between those of 2 / 2 and 3 / 3
    (the Constant rounds meeting each face 2 and 3 from the edge), one meeting point at each
    top corner."""
    for label, (shape, pts), picks_of in (
        ("triangular prism, all 9 edges", regular_prism(3, 10.0, 20.0), lambda s: names(s)),
        (
            "hexagonal prism, top + upright edges",
            regular_prism(6, 15.0, 20.0),
            lambda s: [n for n in names(s) if s.getElement(n).BoundBox.ZMax > 19.9],
        ),
    ):
        picks = picks_of(shape)
        tops = [V(p.x, p.y, 20) for p in pts]
        result = check_set(label + ", 2 / 3", shape, [asym(2.0, 3.0)], [picks], corners=tops)
        if result is None:
            continue
        lo = build(shape, [asym(2.0, 2.0)], [picks])
        hi = build(shape, [asym(3.0, 3.0)], [picks])
        between(label + ", 2 / 3", result, lo, hi)


def case_too_big():
    """Too big stays a limit (a smaller size cures it): 9 / 12 on all 12 edges of the 20 mm
    high box (two rounds down one side wider than it); 9.5 / 9.9 fits."""
    from fission180 import value_limits

    shape = box()
    every = names(shape)
    text = refused(shape, [asym(9.0, 12.0)], [every])
    _print(
        text is not None and value_limits.is_limit_error(text),
        "all 12 edges 9 / 12: too big (%s)" % text,
    )
    result = build(shape, [asym(9.5, 9.9)], [every])
    _print(sound(result), "all 12 edges 9.5 / 9.9: fits (%.3f mm3)" % result.Volume)


# -- 3. with a Constant set ------------------------------------------------------------------------
def case_with_constant_set():
    """The verifier's case: Constant 2 on the upright edge at the front right, Asymmetric 1 / 3 on
    the front top edge (two sets, one corner): built, each round its size, the volume between
    the larger of the two alone and both alone together; and the other way round (Asymmetric on
    the upright edge, Constant on the top edge). The real limit: a distance down the 20 mm front
    face of 19.9 fits with the Constant round there, 20.5 is too big (it was held at 1.51)."""
    from fission180 import value_limits

    shape = box()
    corner = V(40, 0, 20)
    upright = edge_between(shape, V(40, 0, 0), corner)
    top = edge_between(shape, V(0, 0, 20), corner)
    for label, rows, groups, round_edge, r in (
        (
            "Constant 2 upright + Asymmetric 1 / 3 top",
            [const(2.0), asym(1.0, 3.0)],
            [[upright], [top]],
            upright,
            2.0,
        ),
        (
            "Asymmetric 1 / 3 upright + Constant 2 top",
            [asym(1.0, 3.0), const(2.0)],
            [[upright], [top]],
            top,
            2.0,
        ),
    ):
        result = check_set(label, shape, rows, groups)
        if result is None:
            continue
        edge = shape.getElement(round_edge)
        ok, text = setbacks(result, shape, edge, [(f, r) for f in blend.faces_of(shape, edge)])
        _print(ok, "%s: the Constant round is %g on both faces, tangent (%s)" % (label, r, text))
        alone = [build(shape, [row], [g]) for row, g in zip(rows, groups)]
        took = shape.Volume - result.Volume
        each = [shape.Volume - x.Volume for x in alone]
        _print(
            max(each) < took < sum(each),
            "%s: takes %.6f, between %.6f (the larger alone) and %.6f (both alone)"
            % (label, took, max(each), sum(each)),
        )
    # the real limit: which distance goes down the front face
    info = blend.ShapeInfo(shape)
    probe = asym(1.0, 3.0)
    items, _sq = fillet_sets.asymmetric_items(info, probe, [top])
    edge = shape.Edges[items[0][0] - 1]
    f1 = blend.faces_of(shape, edge)[0]
    front_first = abs(abs(f1.Surface.Axis.y) - 1.0) < 1e-9
    down = items[0][1] if front_first else items[0][2]  # the distance on the front face
    key = "distance" if abs(down - 1.0) < 1e-12 else "distance2"
    for value, fits in ((19.9, True), (20.5, False)):
        row = asym(1.0, 3.0)
        row[key] = value
        text = refused(shape, [const(2.0), row], [[upright], [top]])
        if fits:
            _print(text is None, "%s %g down the 20 mm front face fits (%s)" % (key, value, text))
        else:
            _print(
                text is not None and value_limits.is_limit_error(text),
                "%s %g down the 20 mm front face: too big (%s)" % (key, value, text),
            )


def case_two_asymmetric_sets():
    """Two Asymmetric sets of different sizes meeting at the top corners (top 2 / 3, upright
    1 / 4): one swept build, the corners made as one set's."""
    shape = box()
    every = names(shape)
    top = [n for n in every if shape.getElement(n).BoundBox.ZMin > 19.9]
    upright = [n for n in every if shape.getElement(n).BoundBox.ZLength > 19.9]
    tops = [V(x, y, 20) for x in (0, 40) for y in (0, 30)]
    check_set(
        "two sets, top 2 / 3 + upright 1 / 4",
        shape,
        [asym(2.0, 3.0), asym(1.0, 4.0)],
        [top, upright],
        corners=tops,
    )


# -- 4. a pocket's corners -----------------------------------------------------------------------
def case_pocket_corner():
    """The pocket's inside corner where its two floor edges and its upright edge meet (three
    picked inside corners), and all eight of its inside corners: the fills run into each
    other's walls."""
    shape = pocket()
    c = V(10, 8, 10)
    three = [
        edge_between(shape, c, V(30, 8, 10)),
        edge_between(shape, c, V(10, 23, 10)),
        edge_between(shape, c, V(10, 8, 20)),
    ]
    eight = pocket_edges(shape)
    _print(len(eight) == 8, "the pocket has 8 inside corners (%d)" % len(eight))
    for label, picks, (d1, d2), flip in (
        ("pocket corner, three edges, 1 / 2", three, (1.0, 2.0), False),
        ("pocket corner, three edges, 1 / 3 flipped", three, (1.0, 3.0), True),
        ("pocket, all 8 inside corners, 1 / 2", eight, (1.0, 2.0), False),
        ("pocket, all 8 inside corners, 3 / 1", eight, (3.0, 1.0), False),
    ):
        result = check_set(label, shape, [asym(d1, d2, flip=flip)], [picks], convex=False)
        if result is None:
            continue
        lo = build(shape, [const(min(d1, d2))], [picks])
        hi = build(shape, [const(max(d1, d2))], [picks])
        between(label, result, lo, hi)


# -- 5. still refused, with the reason -------------------------------------------------------------
def case_still_refused():
    """An L block's edges all round (its inner upright edge is an inside corner where outside
    edges meet): no sweep makes that corner; two top edges at the L's inner corner with rounds
    of different sizes (two sets): each would run on into the other arm. Refused with the
    reason, not as too big."""
    from fission180 import value_limits

    shape = Part.makeBox(40, 10, 10).fuse(Part.makeBox(10, 40, 10)).removeSplitter()
    text = refused(shape, [asym(2.0, 3.0)], [names(shape)])
    _print(
        text is not None and not value_limits.is_limit_error(text) and "corner" in text,
        "L block, every edge: refused with the reason (%s)" % text,
    )
    inner = V(10, 10, 10)
    a = edge_between(shape, inner, V(40, 10, 10))
    b = edge_between(shape, inner, V(10, 40, 10))
    text = refused(shape, [asym(2.0, 3.0), asym(1.0, 2.5)], [[a], [b]])
    _print(
        text is not None and not value_limits.is_limit_error(text) and "corner" in text,
        "L block's inner top corner, two sets of other sizes: refused with the reason (%s)" % text,
    )
    result = build(shape, [asym(2.0, 3.0)], [[a, b]])
    _print(
        sound(result),
        "L block's inner top corner, one set 2 / 3 (mirror images there): mitred, built",
    )


# -- 6. a tapered prism: flat walls that are B-spline surfaces -------------------------------------
TAPER_R, TAPER_H, TAPER_DEG = 30.0, 100.0, -5.0


def tapered_prism():
    """Luca's part (2026-12-18): a triangle (corners 30 mm from the axis, inradius 15) extruded
    100 mm with a -5 degree taper (Fission 180's own extrude, extrude_prism.tapered): its three
    walls are OpenCASCADE loft's B-spline surfaces, flat; the top a triangle of inradius
    15 - 100 tan 5 = 6.2511 mm."""
    from fission180 import extrude_prism

    pts = [
        V(
            TAPER_R * math.cos(math.radians(90 + 120 * k)),
            TAPER_R * math.sin(math.radians(90 + 120 * k)),
            0,
        )
        for k in range(3)
    ]
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    return extrude_prism.tapered(face, V(0, 0, TAPER_H), TAPER_DEG, holes="fusion")


def _round_meets(rounds, a, b, face_point, normal):
    """(distance from the old edge a-b, point) where one of the `rounds` meets the flat face
    through `face_point` across `normal`: its edge in that plane, along a-b, nearest the old
    edge (read at its middle), or None."""
    along = b - a
    along.normalize()
    best = None
    for face in rounds:
        for edge in face.Edges:
            ends = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
            mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            if any(abs((p - face_point).dot(normal)) > 1e-7 for p in ends + [mid]):
                continue
            run = ends[1] - ends[0]
            if run.Length < 1e-6 or abs(abs(run.normalize().dot(along)) - 1.0) > 1e-9:
                continue
            offset = mid - a
            distance = (offset - along * offset.dot(along)).Length
            if best is None or distance < best[0]:
                best = (distance, mid, face)
    return best


def case_tapered_prism():
    """Luca's tapered prism (2026-12-18): Asymmetric 26.87 / 3.66 on the top's three edges
    (Tangent Chain on, one loop) was refused at every size, "An edge of this set is of another
    kind", the walls being B-spline surfaces (flat: fillet_section._plane_of); the live picture
    showed rounds that never came. Now: built (one sound solid), each round meeting each face
    at its distance and tangent to it (read off the round faces' edges), the live picture on
    the result (fillet_live.Picture: every point on its faces), and the largest sizes that fit
    the real ones: Distance 2 across the top up to its inradius (the three rounds then meet
    at one point, the tip), Distance 1 down the walls up to their height."""
    from fission180 import fillet_live, fillet_section, value_limits

    shape = tapered_prism()
    walls = [f for f in shape.Faces if f.Surface.__class__.__name__ == "BSplineSurface"]
    _print(
        len(walls) == 3 and all(fillet_section.flat(f) for f in walls),
        "tapered prism: its 3 walls are B-spline surfaces, flat (%d)" % len(walls),
    )
    z = shape.BoundBox.ZMax
    top = [
        "Edge%d" % i
        for i, e in enumerate(shape.Edges, start=1)
        if all(abs(v.Point.z - z) < 1e-9 for v in e.Vertexes)
    ]
    inradius = TAPER_R / 2.0 + TAPER_H * math.tan(math.radians(TAPER_DEG))
    for d1, d2 in ((26.87, 3.66), (24.18, 3.66), (26.87, inradius - 1e-4)):
        label = "tapered prism top, %g / %g" % (d1, d2)
        row = asym(d1, d2, tangent_chain=True)
        try:
            result = build(shape, [row], [top])
        except blend.BlendError as exc:
            _print(False, "%s: refused (%s)" % (label, exc))
            continue
        _print(sound(result), "%s: one valid solid, its booleans checked" % label)
        rounds = [f for f in result.Faces if not fillet_section.flat(f)]
        worst = []
        on_walls = []
        for edge, s1, s2 in sides(shape, row, top):
            a = edge.valueAt(edge.FirstParameter)
            b = edge.valueAt(edge.LastParameter)
            for face, distance in (s1, s2):
                normal = _plane(face, (a + b) * 0.5)
                found = _round_meets(rounds, a, b, a, normal)
                if found is None:
                    worst.append("no edge of a round on the face across %s" % normal)
                    continue
                gap, point, round_face = found
                u, v = round_face.Surface.parameter(point)
                n = round_face.normalAt(u, v)
                angle = min(n.getAngle(normal), n.getAngle(normal * -1.0))
                if abs(gap - distance) > 1e-6 or angle > 1e-6:
                    worst.append("%.7f (%g), %.2g rad" % (gap, distance, angle))
                if abs(normal.z) < 0.5:
                    on_walls.append(distance)
        _print(
            not worst and len(on_walls) == 3 and max(on_walls) == d1,
            "%s: every round meets the top and its wall at its distances (%g down the walls), "
            "tangent%s"
            % (label, max(on_walls or [0]), (": " + "; ".join(worst[:3])) if worst else ""),
        )
        spec, _flat = spec_of([row], [top])
        picture = fillet_live.Picture(blend.ShapeInfo(shape), spec, [list(top)])
        trouble = picture.trouble(spec)
        faces = Part.Compound(result.Faces)
        far = max(faces.distToShape(Part.Vertex(V(*p)))[0] for p in picture.points(spec))
        _print(
            trouble is None and far < 1e-5,
            "%s: the live picture is the result (%s, farthest point %.2g mm off)"
            % (label, trouble, far),
        )

    # the largest sizes that fit: the dialog's search (fillet_ui: Limiter.find)
    for what, big, other, expect in (
        ("distance2", 10.0, 26.87, inradius),
        ("distance", 150.0, 3.66, TAPER_H / math.cos(math.radians(TAPER_DEG))),
    ):

        def works(value, what=what, other=other):
            row = asym(other, value) if what == "distance2" else asym(value, other)
            build(shape, [row], [top])
            return True

        try:
            works(big)
            text = None
        except blend.BlendError as exc:
            text = str(exc)
        _print(
            text is not None and value_limits.is_limit_error(text),
            "tapered prism, %s %g: too big, a limit (%s)" % (what, big, text),
        )
        limits = value_limits.Limiter()
        limits.build_typed_past = True
        limits.gap_refusals = value_limits.GAP_REFUSALS
        limits.search_clock = lambda: 0.0  # (a slow machine stopped at 100.31 after 30 s)
        found = limits.find(value_limits.make_key("tapered prism", what), works, big, 0.1)
        _print(
            found is not None and expect - 0.011 < found <= expect + 1e-9,
            "tapered prism, %s: the largest that fits %r (the part's %.4f)" % (what, found, expect),
        )


def spec_of(rows, groups):
    from Fission180Tests.headless.fillet_variable_asymmetric_check import spec_of as of

    return of(rows, groups)


# -- 7. the AI ---------------------------------------------------------------------------------
def case_ai_needs_both():
    """The AI's fillet_sets: an asymmetric set with only one of its distances is refused, saying
    both are needed (it was built with 1 mm on the other face); with both it builds."""
    import os

    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        return answer["is_error"], answer["text"]

    for tool, args in (
        ("new_design", {"name": "AiAsymCorners"}),
        ("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 40, 30], "name": "b"}]}),
        ("extrude", {"profile": "Sketch1", "distance": 20}),
    ):
        error, text = call(tool, args)
        if error:
            _print(False, "AI setup %s: %s" % (tool, text))
            return
    upright = {"type": "line", "parallel": [0, 0, 1], "count": 4}
    for given in ("distance", "distance2"):
        error, text = call(
            "fillet_sets",
            {"sets": [{"edges": upright, "radius_type": "asymmetric", given: 2}]},
        )
        other = "distance2" if given == "distance" else "distance"
        _print(
            error and "both distances" in text and ("%s is missing" % other) in text,
            "asymmetric with only %s: refused, both are needed (%s)" % (given, text[:200]),
        )
    doc = App.ActiveDocument
    _print(
        not any(o.Name.startswith("Fillet") for o in doc.Objects),
        "nothing built by the refused calls",
    )
    top = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
    error, text = call(
        "fillet_sets",
        {
            "sets": [
                {"edges": top, "radius_type": "asymmetric", "distance": 2, "distance2": 3},
                {"edges": upright, "radius_type": "asymmetric", "distance": 2, "distance2": 3},
            ]
        },
    )
    _print(not error and "Done" in text, "top + upright 2 / 3 in two sets builds: %s" % text[:160])
    App.closeDocument(doc.Name)


def main():
    for case in (
        case_equal_is_constant,
        case_box_corners,
        case_prisms,
        case_too_big,
        case_with_constant_set,
        case_two_asymmetric_sets,
        case_pocket_corner,
        case_still_refused,
        case_tapered_prism,
        case_ai_needs_both,
    ):
        try:
            case()
        except Exception as exc:  # a case that breaks is a failed check, not a crash
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %r" % (case.__name__, exc))
            for doc in list(App.listDocuments().values()):
                App.closeDocument(doc.Name)
    print("fillet asymcorners done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
