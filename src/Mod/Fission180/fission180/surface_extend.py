# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exact extension of a B-spline curve or surface past its ends (Press Pull, outline 9.1).

OpenCASCADE's GeomLib::ExtendSurfByLength is not reachable from FreeCAD's Python. A B-spline's
end span is one polynomial (rational: one polynomial in homogeneous coordinates), so the
surface continues exactly by that polynomial: it is evaluated past the end with de Boor's
algorithm on the end span, written as a Bezier piece of the same degree on the new stretch,
and joined at the old end with a knot of multiplicity `degree` (the same polynomial on both
sides, so the join is as smooth as the polynomial itself). Inside its old bounds the extended
curve or surface is the very same one: a face's offset on it is the face's exact offset.

Pure Python on top of Part's B-splines; no GUI.
"""


def _flat(knots, mults):
    out = []
    for k, m in zip(knots, mults):
        out += [k] * m
    return out


def _de_boor(poles, flat, degree, span, t):
    """The polynomial of knot span `span` (flat[span] <= ... < flat[span + 1]) at `t`, which may
    lie outside the span (the polynomial continued). Poles in homogeneous coordinates."""
    p = degree
    d = [list(poles[j + span - p]) for j in range(p + 1)]
    for r in range(1, p + 1):
        for j in range(p, r - 1, -1):
            left = flat[j + span - p]
            right = flat[j + 1 + span - r]
            alpha = (t - left) / (right - left)
            d[j] = [(1.0 - alpha) * a + alpha * b for a, b in zip(d[j - 1], d[j])]
    return d[p]


def _binomial(n, k):
    out = 1
    for i in range(1, k + 1):
        out = out * (n - k + i) // i
    return out


def _solve(matrix, rows):
    """Gaussian elimination with partial pivoting: matrix (n x n) times X = rows (n x m)."""
    n = len(matrix)
    a = [list(matrix[i]) + list(rows[i]) for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col and a[r][col] != 0.0:
                f = a[r][col] / a[col][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
    return [[x / a[i][i] for x in a[i][n:]] for i in range(n)]


def _extend_end(poles, flat, degree, length):
    """Homogeneous poles and flat knots of a clamped B-spline, continued by `length` (in
    parameter) past its last knot. Returns (poles, flat)."""
    p = degree
    end = flat[-1]
    span = len(poles) - 1  # the last span starts at flat[span] (clamped: flat[n-1] < flat[n])
    while flat[span] >= end:
        span -= 1
    new_end = end + length
    samples = [end + length * k / p for k in range(p + 1)]
    values = [_de_boor(poles, flat, p, span, t) for t in samples]
    # Bernstein matrix on [end, new_end] at the samples
    matrix = []
    for k in range(p + 1):
        s = k / p
        matrix.append([_binomial(p, i) * s**i * (1.0 - s) ** (p - i) for i in range(p + 1)])
    bezier = _solve(matrix, values)
    bezier[0] = list(poles[-1])  # the same point: exact, not a solved copy
    new_flat = flat[: -(p + 1)] + [end] * p + [new_end] * (p + 1)
    return list(poles) + bezier[1:], new_flat


def _extend_both(poles, flat, degree, grow):
    """Continued past both ends by `grow` times the parameter range."""
    length = (flat[-1] - flat[0]) * grow
    poles, flat = _extend_end(poles, flat, degree, length)
    # the start: the same on the reversed curve
    rev_flat = [-k for k in reversed(flat)]
    rev, rev_flat = _extend_end(list(reversed(poles)), rev_flat, degree, length)
    return list(reversed(rev)), [-k for k in reversed(rev_flat)]


def _unflat(flat):
    knots, mults = [], []
    for k in flat:
        if knots and abs(k - knots[-1]) < 1e-14:
            mults[-1] += 1
        else:
            knots.append(k)
            mults.append(1)
    return knots, mults


def _homogeneous(point, weight):
    return [point.x * weight, point.y * weight, point.z * weight, weight]


def _point(h):
    import FreeCAD as App

    return App.Vector(h[0] / h[3], h[1] / h[3], h[2] / h[3]), h[3]


def extend_curve(curve, grow=0.5):
    """A B-spline curve continued past both ends by `grow` times its parameter range, the same
    curve inside its old range; None for a periodic curve."""
    import Part

    if curve.isPeriodic():
        return None
    flat = _flat(curve.getKnots(), curve.getMultiplicities())
    weights = curve.getWeights()
    poles = [_homogeneous(p, w) for p, w in zip(curve.getPoles(), weights)]
    poles, flat = _extend_both(poles, flat, curve.Degree, grow)
    knots, mults = _unflat(flat)
    points, new_weights = zip(*[_point(h) for h in poles])
    out = Part.BSplineCurve()
    out.buildFromPolesMultsKnots(list(points), mults, knots, False, curve.Degree, list(new_weights))
    _smooth_joins(out.removeKnot, len(knots))
    return out


def _smooth_joins(remove, count):
    """The joins (the old ends, second and second-to-last knots) carry the same polynomial on
    both sides: their extra multiplicity is taken away exactly (an offset surface needs more
    than a C0 join). A join that will not go stays as it is (still the same surface)."""
    for index in (count - 1, 2):  # 1-based; the far one first so the other keeps its index
        try:
            remove(index, 1, 1e-9)
        except Exception:
            pass


def extend_surface(surface, grow=0.5):
    """A B-spline surface continued past its four sides by `grow` times its parameter ranges,
    the same surface inside its old bounds; None for a periodic surface."""
    import Part

    if surface.isUPeriodic() or surface.isVPeriodic():
        return None
    poles = surface.getPoles()  # [u][v]
    weights = surface.getWeights()
    grid = [[_homogeneous(p, w) for p, w in zip(row, wrow)] for row, wrow in zip(poles, weights)]
    uflat = _flat(surface.getUKnots(), surface.getUMultiplicities())
    vflat = _flat(surface.getVKnots(), surface.getVMultiplicities())
    # along u: every column of poles (fixed v) is a curve in u
    columns = []
    new_uflat = None
    for j in range(len(grid[0])):
        column, new_uflat = _extend_both([row[j] for row in grid], uflat, surface.UDegree, grow)
        columns.append(column)
    grid = [[columns[j][i] for j in range(len(columns))] for i in range(len(columns[0]))]
    # along v: every row (fixed u)
    rows = []
    new_vflat = None
    for row in grid:
        extended, new_vflat = _extend_both(row, vflat, surface.VDegree, grow)
        rows.append(extended)
    uknots, umults = _unflat(new_uflat)
    vknots, vmults = _unflat(new_vflat)
    points = [[_point(h)[0] for h in row] for row in rows]
    new_weights = [[h[3] for h in row] for row in rows]
    out = Part.BSplineSurface()
    out.buildFromPolesMultsKnots(
        points,
        umults,
        vmults,
        uknots,
        vknots,
        False,
        False,
        surface.UDegree,
        surface.VDegree,
        new_weights,
    )
    _smooth_joins(out.removeUKnot, len(uknots))
    _smooth_joins(out.removeVKnot, len(vknots))
    return out


def extended_face(face, grow=0.5):
    """`face`'s surface continued past the face's edges by `grow` of its size each way, as a
    face over the whole continued surface, or None when the surface is not one this can
    continue exactly (then the caller falls back). Planes, cylinders and other analytic
    surfaces are unbounded: their face is the surface over larger parameter bounds."""
    import Part

    surf = face.Surface
    kind = type(surf).__name__
    u0, u1, v0, v1 = face.ParameterRange
    du, dv = (u1 - u0) * grow, (v1 - v0) * grow
    try:
        if kind == "BSplineSurface":
            ext = extend_surface(_segment(surf, u0, u1, v0, v1), grow)
            if ext is None:
                return None
            return ext.toShape()
        if kind == "SurfaceOfExtrusion":
            curve = surf.BasisCurve
            if type(curve).__name__ != "BSplineCurve":
                return None
            curve = curve.copy()
            curve.segment(u0, u1)
            ext = extend_curve(curve, grow)
            if ext is None:
                return None
            new = Part.SurfaceOfExtrusion(ext, surf.Direction)
            a, b = ext.FirstParameter, ext.LastParameter
            return new.toShape(a, b, v0 - dv, v1 + dv)
        if kind == "SurfaceOfRevolution":
            curve = surf.BasisCurve
            if type(curve).__name__ != "BSplineCurve":
                return None
            curve = curve.copy()
            curve.segment(v0, v1)
            ext = extend_curve(curve, grow)
            if ext is None:
                return None
            new = Part.SurfaceOfRevolution(ext, surf.Location, surf.Direction)
            a, b = ext.FirstParameter, ext.LastParameter
            return new.toShape(u0 - du, u1 + du, a, b)
        if kind in ("Plane", "Cylinder", "Cone", "Sphere", "Toroid"):
            import math

            # unbounded (or closed) surfaces: the same surface over larger bounds, a turn at
            # most round a closed direction, short of a cone's tip or a sphere's poles
            a0, a1 = u0 - du, u1 + du
            if kind != "Plane" and a1 - a0 > 2 * math.pi:
                a0, a1 = 0.0, 2 * math.pi
            b0, b1 = v0 - dv, v1 + dv
            if kind == "Sphere":
                b0, b1 = max(b0, -math.pi / 2 + 1e-6), min(b1, math.pi / 2 - 1e-6)
            if kind == "Toroid" and b1 - b0 > 2 * math.pi:
                b0, b1 = 0.0, 2 * math.pi
            if kind == "Cone":
                # v runs along the cone's side from its reference circle: stop short of the tip
                tip = -surf.Radius / math.sin(surf.SemiAngle) if surf.SemiAngle else -1e9
                if b0 <= tip:
                    b0 = tip + 1e-6 * max(1.0, abs(tip))
            return surf.toShape(a0, a1, b0, b1)
    except Exception:
        return None
    return None


def _segment(surface, u0, u1, v0, v1):
    out = surface.copy()
    a0, a1, b0, b1 = out.bounds()
    out.segment(max(u0, a0), min(u1, a1), max(v0, b0), min(v1, b1))
    return out


def neighbour_sheet(face, grow=1.0):
    """A sheet on `face`'s own surface past its edges, for cutting along a neighbour of a moved
    face. The same surface object where it goes on by itself (a spline extruded: along the
    extrusion; a plane, a cylinder...): the pieces it leaves then merge back into one face
    (a copy of the surface, even exact, leaves a seam). Otherwise extended_face."""
    surf = face.Surface
    kind = type(surf).__name__
    if kind == "SurfaceOfExtrusion":
        u0, u1, v0, v1 = face.ParameterRange
        dv = (v1 - v0) * grow + 1.0
        try:
            return surf.toShape(u0, u1, v0 - dv, v1 + dv)
        except Exception:
            pass
    return extended_face(face, grow)
