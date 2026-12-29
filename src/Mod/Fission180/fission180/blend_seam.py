# SPDX-License-Identifier: LGPL-2.1-or-later
"""A round whose face starts on its own seam (2026-12-24).

A fillet's face along a straight edge is a piece of a cylinder that begins at angle 0, on the cylinder's seam. Where a
curved round ends on it, OpenCASCADE fits the common edge as three curves at once: one in space and one in the numbers
of each of the two faces (angle and height on the cylinder). The first point lies on the seam, where 0 and a whole
turn are the same place, and a difference in the last digit decides which of the two is taken. When it is the wrong
one, the curve on the cylinder has to run once around it in the first hundredth of a millimeter, and it pulls the other
two along: the edge overshoots there by a few hundredths. The solid counts as invalid, or as valid with a corner's
tolerance of millimeters and a volume that is wrong. The same part a little to the side can be right.

Past that first piece the curves are where they should be, more or less (the fit is worse than elsewhere), and the corner
itself is right. `mended` starts from them, works out points where the two faces really meet, lays the three curves
through those and leaves everything else as the kernel made it, the names of the faces and edges too. They are exchanged in
the shape's text (BREP): nothing in FreeCAD's Python replaces the curves of an edge that is part of a solid."""

import math

from . import shape_read

TURN = 2.0 * math.pi
ROUND = ("Cylinder", "Cone", "Toroid", "Sphere")  # their first number is an angle
OVER = 1e-3  # (radians) a face that reaches further around than a turn and this is one of them
OFF = 2e-3  # mm: a curve this far from the edge in space is wrong; the new one lies much nearer
MEET = 1e-3  # two edges end at one place, in the face's own numbers
GAP = 0.25  # the piece that is laid anew is at most this part of the edge's length
POINTS = 48  # the new curves go through about this many points of the old ones


def _angles(face):
    return face.ParameterRange[:2]


def _suspects(shape):
    """The numbers of the faces that reach around more than a whole turn: no face does."""
    out = []
    surface = shape_read.of("Surface", "Face")
    for i, face in enumerate(shape.Faces):
        try:
            if type(surface(face)).__name__ in ROUND:
                low, high = _angles(face)
                if high - low > TURN + OVER:
                    out.append(i)
        except Exception:
            continue
    return out


def _curves_on(edge):
    """The edge's curves in its faces' own numbers: [(curve, surface in space, first, last)]."""
    out = []
    for k in range(8):
        found = edge.curveOnSurface(k)
        if found is None:
            break
        curve, surface, place, first, last = found
        surface = surface.copy()
        surface.transform(place.toMatrix())
        out.append((curve, surface, first, last))
    return out


def _curve_on(edge, face):
    surface = face.Surface
    for row in _curves_on(edge):
        if type(row[1]) is type(surface) and all(
            (row[1].value(u, v) - surface.value(u, v)).Length < 1e-7 for u, v in ((0.0, 0.0), (1.0, 1.0), (2.5, 0.5))
        ):
            return row
    return None


def _spans(edge, first, last):
    try:
        inner = [k for k in edge.Curve.getKnots() if first < k < last]
    except Exception:
        inner = []
    knots = [first] + inner + [last]
    return list(zip(knots, knots[1:]))


def _apart(edge, rows, a, b, count=8):
    """How far the curves on the faces lie from the edge in space between two parameters, at most."""
    worst = 0.0
    for k in range(count + 1):
        t = a + (b - a) * k / count
        at = edge.valueAt(t)
        for curve, surface, _first, _last in rows:
            p = curve.value(t)
            worst = max(worst, (surface.value(p.x, p.y) - at).Length)
    return worst


def _wrong(edge, rows):
    return max(_apart(edge, rows, a, b) for a, b in _spans(edge, rows[0][2], rows[0][3])) > OFF


def _anew(edge, rows):
    """The edge's curves through their right points: (parameters, points in space, [points on each face]), or None."""
    first, last = rows[0][2], rows[0][3]
    spans = _spans(edge, first, last)
    good = [_apart(edge, rows, a, b) <= OFF for a, b in spans]
    if len(rows) != 2 or any(row[2] != first or row[3] != last for row in rows) or not any(good):
        return None
    low = good.index(True)
    high = len(good) - good[::-1].index(True)
    if not all(good[low:high]):
        return None  # (a fault in the middle: not this one)
    each = max(4, -(-POINTS // (high - low)))
    at = [a + (b - a) * j / each for a, b in spans[low:high] for j in range(each)] + [spans[high - 1][1]]
    at = ([first] if low else []) + at + ([last] if high < len(good) else [])
    space, flat = [], []
    for t in at:
        ends = [(p.x, p.y) for p in (row[0].value(t) for row in rows)]
        if t in (first, last):
            space.append(edge.valueAt(t))
            flat.append(ends)
            continue
        met = _where_they_meet(rows[0][1], rows[1][1], ends)
        if met is None:
            return None
        space.append(met[0])
        flat.append(met[1])
    lengths = [(q - p).Length for p, q in zip(space, space[1:])]
    whole = sum(lengths)
    if min(lengths) <= 0.0 or (lengths[0] if low else 0.0) + (lengths[-1] if high < len(good) else 0.0) > GAP * whole:
        return None
    params, run = [first], 0.0
    for length in lengths:  # (by the way along the edge: the old one's own pace is part of the fault)
        run += length
        params.append(first + (last - first) * run / whole)
    params[-1] = last
    out = []
    for k, row in enumerate(rows):
        points = [list(both[k]) for both in flat]
        if type(row[1]).__name__ in ROUND:
            middle = len(points) // 2
            for order, beside in ((range(middle - 1, -1, -1), 1), (range(middle + 1, len(points)), -1)):
                for i in order:  # (from the middle out: only the ends can lie on the seam)
                    points[i][0] += TURN * round((points[i + beside][0] - points[i][0]) / TURN)
        out.append(points)
    return params, space, out


def _where_they_meet(one, two, start):
    """The point where two surfaces meet, near the ones their numbers `start` give: (point, numbers), or None."""
    import numpy as np

    (a, b), (c, d) = start
    origin = None
    for _turn in range(12):
        p, pu, pv = one.value(a, b), one.getDN(a, b, 1, 0), one.getDN(a, b, 0, 1)
        q, qu, qv = two.value(c, d), two.getDN(c, d, 1, 0), two.getDN(c, d, 0, 1)
        origin = origin or (p + q) * 0.5
        along = pu.cross(pv).cross(qu.cross(qv))
        if along.Length < 1e-12:
            return None
        along.normalize()
        gap = q - p
        if gap.Length < 1e-10 and _turn:
            return (p + q) * 0.5, [(a, b), (c, d)]
        # (four numbers: the two points become one, and it stays level with the start)
        rows = [[pu[i], pv[i], -qu[i], -qv[i]] for i in range(3)] + [[along.dot(pu), along.dot(pv), 0.0, 0.0]]
        try:
            step = np.linalg.solve(np.array(rows), np.array([gap.x, gap.y, gap.z, along.dot(origin - p)]))
        except np.linalg.LinAlgError:
            return None
        a, b, c, d = a + step[0], b + step[1], c + step[2], d + step[3]
    p, q = one.value(a, b), two.value(c, d)
    return ((p + q) * 0.5, [(a, b), (c, d)]) if (p - q).Length < 1e-7 and (p - origin).Length < 10 * OFF else None


def _meet(a, b):
    """Two points in the face's numbers are one place: a whole turn is no difference."""
    off = (a[0] - b[0]) / TURN
    return abs(off - round(off)) * TURN < MEET and abs(a[1] - b[1]) < MEET


def _changes(face):
    """[(a wrong curve, parameters, points)] of a face's edges, or None when it is not this fault."""
    if len(face.Wires) != 1:
        return None
    told = []
    for edge in face.Wires[0].OrderedEdges:
        mine, rows = _curve_on(edge, face), _curves_on(edge)
        if mine is None:
            return None
        if not _wrong(edge, rows):
            told.append((None, [(p.x, p.y) for p in (mine[0].value(mine[2]), mine[0].value(mine[3]))]))
            continue
        if any(type(row[0]).__name__ != "BSplineCurve2d" for row in rows) or type(edge.Curve).__name__ != "BSplineCurve":
            return None
        new = _anew(edge, rows)
        if new is None:
            return None
        k = next(i for i, row in enumerate(rows) if _same_poles(_flat(row[0]), _flat(mine[0])))
        told.append(((edge, rows, new, k), [tuple(new[2][k][0]), tuple(new[2][k][-1])]))
    start = next((i for i, row in enumerate(told) if row[0] is None), None)
    if start is None or len(told) < 2:
        return None
    told, out = told[start:] + told[:start], []
    # around the face, each edge begins where the one before it ends
    at = next((end for end in told[0][1] if any(_meet(end, other) for other in told[1][1])), None)
    for change, ends in told[1:]:
        near = next((k for k in (0, 1) if at is not None and _meet(at, ends[k])), None)
        if near is None:
            return None
        shift = TURN * round((at[0] - ends[near][0]) / TURN)
        far = ends[1 - near]
        at = (far[0] + shift, far[1])
        if change is None:
            if shift:
                return None  # (a right one that would have to move: not this fault)
            continue
        edge, rows, (params, space, flat), k = change
        out.append((edge.Curve, params, [tuple(p) for p in space]))
        for i, row in enumerate(rows):
            out.append((row[0], params, [(u + (shift if i == k else 0.0), v) for u, v in flat[i]]))
    return out


def _flat(curve):
    return [tuple(p) if len(p) == 3 else (p[0], p[1]) for p in (_words(q) for q in curve.getPoles())]


def _words(pole):
    return (pole.x, pole.y, pole.z) if hasattr(pole, "z") else (pole.x, pole.y)


def _spline_text(params, points):
    """A curve through the points as the BREP text says it (two numbers a point, or three)."""
    import FreeCAD as App
    import Part

    size = len(points[0])
    curve = Part.BSplineCurve()
    curve.interpolate(Points=[App.Vector(*(tuple(p) + (0.0,) * (3 - size))) for p in points], Parameters=params)
    poles, knots, mults = curve.getPoles(), curve.getKnots(), curve.getMultiplicities()
    words = ["7 0 0 %d %d %d " % (curve.Degree, len(poles), len(knots))]
    words += [" ".join(repr(x) for x in (p.x, p.y, p.z)[:size]) for p in poles]
    return " ".join(words + ["\n"] + ["%r %d" % pair for pair in zip(knots, mults)])


def _rewrite(text, changes):
    """The shape's text with those curves exchanged; None when not each of them was found."""
    for title, end, size in (("\nCurve2ds ", "\nCurves ", 2), ("\nCurves ", "\nPolygon3D ", 3)):
        head = text.find(title)
        foot = text.find(end, head + 1)
        if head < 0 or foot < 0:
            return None
        part = _exchanged(text[head:foot], [row for row in changes if len(row[2][0]) == size], size)
        if part is None:
            return None
        text = text[:head] + part + text[foot:]
    return text


def _exchanged(text, changes, size):
    lines, out, found, n = text.split("\n"), [], set(), 0
    wanted = [(_flat(curve), params, points) for curve, params, points in changes]
    while n < len(lines):
        words = lines[n].split()
        if len(words) < 6 or words[0] != "7":
            out.append(lines[n])
            n += 1
            continue
        step, count, knots = size + (words[1] == "1"), int(words[4]), int(words[5])
        whole, used = words[:], 1
        while len(whole) < 6 + count * step + 2 * knots and n + used < len(lines):
            whole += lines[n + used].split()
            used += 1
        poles = [tuple(float(x) for x in whole[6 + i * step : 6 + i * step + size]) for i in range(count)]
        same = [k for k, row in enumerate(wanted) if _same_poles(row[0], poles)]
        if any(wanted[k][2] != wanted[same[0]][2] for k in same[1:]):
            return None  # (one text for two curves that become different ones)
        found.update(same)
        out += [_spline_text(*wanted[same[0]][1:])] if same else lines[n : n + used]
        n += used
    return "\n".join(out) if len(found) == len(wanted) else None


def _same_poles(a, b):
    return len(a) == len(b) and all(abs(x - y) < 1e-9 for p, q in zip(a, b) for x, y in zip(p, q))


def _right(face):
    low, high = _angles(face)
    return high - low <= TURN and not any(_wrong(edge, _curves_on(edge)) for edge in face.Edges)


def _tightened(shape, base):
    """The tolerances as they are without the fault: the kernel had made the corner's as large as it. The smallest one
    that is enough. False when the solid isn't valid with any."""
    before = shape.getTolerance(1)
    own = base.getTolerance(1)
    for tolerance in (1e-6, 1e-5, 1e-4, 1e-3):
        if tolerance < own or tolerance >= before:
            continue
        shape.fixTolerance(tolerance)
        if shape.isValid():
            return True
    if before <= 1e-3:
        shape.fixTolerance(before)
        return shape.isValid()
    return False


def mended(result, base):
    """`result`, the kernel's blend of `base`, with this fault put right; `result` itself when it does not have it or it
    could not be put right."""
    try:
        wrong = _suspects(result)
        if not wrong:
            return result
        faces, changes = result.Faces, []
        for i in wrong:
            found = _changes(faces[i])
            if not found:
                return result
            changes += found
        text = _rewrite(result.exportBrepToString(), changes)
        if text is None:
            return result
        import Part

        out = Part.Shape()
        out.importBrepFromString(text)
        after = out.Faces
        if len(after) != len(faces) or len(out.Edges) != len(result.Edges) or not all(_right(after[i]) for i in wrong):
            return result
        if not _tightened(out, base):
            return result
        names = dict(result.ElementMap)
        try:
            out.Hasher = result.Hasher
        except Exception:
            pass
        out.Tag = result.Tag
        if names:
            out.ElementMap = names
        return out
    except Exception:
        return result
