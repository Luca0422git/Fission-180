# SPDX-License-Identifier: LGPL-2.1-or-later
"""What kind of curve an edge is (line, circle, ellipse, bspline...), read so that no edge can
stop the caller: the one place every edge classification goes through (the AI's selectors and
query_geometry, Auto Timeline, Measure, the hole and joint snaps, the live fillet...).

Reading `edge.Curve` raises for two kinds of edges FreeCAD has no curve type for:

* a degenerated edge: a point that OpenCASCADE keeps as an edge, with no length, where a
  revolved curve meets its axis (a sphere's poles, a dome's top) or at a cone's tip. Reading
  its curve raised TypeError "undefined curve type", and one such edge made the AI's
  query_geometry and every edge selector with type / parallel / radius fail for the whole
  body (Luca's Body1, 2026-12-15: revolved from a sketch with 0.02 mm stubs and slivers).
  Such an edge is never picked: `describe` names it DEGENERATE, with the reason (WHY_DEGENERATE).
* an edge with no 3D curve of its own, only its trace on its faces (some imported or
  repaired shapes): FreeCAD cannot name its curve either. `describe` works its kind out from
  points along it (a straight one is a line with a direction, points on a circle an arc,
  anything else "other") and says so (WHY_UNNAMED).

curve / curve_name / type_id / is_line / is_circle are the strict readings for code that goes
on to use the curve itself (its Direction, Center, Radius): None / "" / False for both kinds.

The arithmetic (kind_from_points) is plain Python on (x, y, z) tuples; the rest only reads
attributes of FreeCAD edges, so it imports nothing and the unit tests feed it stand-ins.
"""

import math

LENGTH_TOL = 1e-7  # mm (OpenCASCADE's Precision::Confusion): a shorter edge is no edge
SAMPLES = 9  # points read along an edge whose curve FreeCAD cannot name

DEGENERATE = "degenerate"
OTHER = "other"
LINE_NAMES = ("Line", "LineSegment")
CIRCLE_NAMES = ("Circle", "ArcOfCircle")
# FreeCAD's curve class -> the kind the AI's selectors use (fission180/ai/ops/selectors.py)
KINDS = {
    "Line": "line",
    "LineSegment": "line",
    "Circle": "circle",
    "ArcOfCircle": "circle",
    "Ellipse": "ellipse",
    "ArcOfEllipse": "ellipse",
    "BSplineCurve": "bspline",
    "BezierCurve": "bspline",
}

# no-tr: begin
WHY_DEGENERATE = (
    "a degenerated edge: a single point OpenCASCADE keeps as an edge, with no length (where a "
    "revolved curve meets its axis, a sphere's pole, a cone's tip); there is nothing to round, "
    "chamfer or measure there, so selectors never pick it"
)
WHY_UNNAMED = (
    "FreeCAD cannot name this edge's curve type (it has no 3D curve of its own, only its trace "
    "on its faces), so its type was worked out from points along it: %s"
)
_WORDS = {"line": "a straight line", "circle": "an arc of a circle", OTHER: "a curve"}
# no-tr: end


# -- plain arithmetic on (x, y, z) tuples ---------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _length(a):
    return math.sqrt(_dot(a, a))


def _scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _unit(a):
    n = _length(a)
    return _scale(a, 1.0 / n) if n > 0 else None


def tolerance(points):
    """How far points may stray from a line or circle and still count as on it: a millionth
    of the points' spread, at least LENGTH_TOL (curves without a 3D curve of their own carry
    an approximation error of that order)."""
    if not points:
        return LENGTH_TOL
    spread = max(_length(_sub(p, points[0])) for p in points)
    return max(LENGTH_TOL, 1e-6 * spread)


def straight(points, tol=None):
    """The unit direction from the first point to the last when every point lies on that
    line (within tol), else None (None also for points that do not get anywhere)."""
    if len(points) < 2:
        return None
    tol = tolerance(points) if tol is None else tol
    d = _unit(_sub(points[-1], points[0]))
    if d is None or _length(_sub(points[-1], points[0])) <= tol:
        return None
    for p in points[1:-1]:
        off = _sub(p, points[0])
        if _length(_sub(off, _scale(d, _dot(off, d)))) > tol:
            return None
    return d


def circle_through(points, tol=None):
    """(centre, unit axis, radius) of the circle through the points, when they all lie on
    one (within tol), else None. The circle is the one through the first point, the middle
    one and the one a third of the way (so a closed run of points works too)."""
    if len(points) < 3:
        return None
    tol = tolerance(points) if tol is None else tol
    a, b, c = points[0], points[len(points) // 3], points[(2 * len(points)) // 3]
    if len(points) == 3:
        b, c = points[1], points[2]
    ab, ac = _sub(b, a), _sub(c, a)
    normal = _cross(ab, ac)
    nn = _dot(normal, normal)
    if nn <= (tol * tol) * max(_dot(ab, ab), _dot(ac, ac), 1e-30):
        return None  # (in a row: no circle)
    # centre = a + (|ac|^2 (n x ab) + |ab|^2 (ac x n)) / (2 |n|^2)
    t1 = _scale(_cross(normal, ab), _dot(ac, ac))
    t2 = _scale(_cross(ac, normal), _dot(ab, ab))
    centre = tuple(a[i] + (t1[i] + t2[i]) / (2.0 * nn) for i in range(3))
    radius = _length(_sub(a, centre))
    axis = _unit(normal)
    for p in points:
        off = _sub(p, centre)
        if abs(_dot(off, axis)) > tol or abs(_length(off) - radius) > tol:
            return None
    return centre, axis, radius


def kind_from_points(points, tol=None):
    """(kind, facts) of a curve known only by points along it: ("line", {"direction"}),
    ("circle", {"center", "axis", "radius"}) or ("other", {}); (DEGENERATE, {}) for points
    that all lie in one spot."""
    points = [tuple(float(c) for c in p) for p in points]
    tol = tolerance(points) if tol is None else tol
    if len(points) < 2 or all(_length(_sub(p, points[0])) <= tol for p in points):
        return DEGENERATE, {}
    d = straight(points, tol)
    if d is not None:
        return "line", {"direction": d}
    found = circle_through(points, tol)
    if found is not None:
        centre, axis, radius = found
        return "circle", {"center": centre, "axis": axis, "radius": radius}
    return OTHER, {}


# -- reading FreeCAD edges (no import needed: only their attributes) -------------------------------
def _xyz(v):
    return (float(v.x), float(v.y), float(v.z))


def is_degenerate(edge):
    """True for a degenerated edge (OpenCASCADE's BRep_Tool::Degenerated: a point kept as an
    edge, at a pole or a cone's tip)."""
    try:
        return bool(edge.Degenerated)
    except Exception:
        return False


def _named_curve(edge):
    try:
        return edge.Curve
    except Exception:  # (TypeError "undefined curve type", RuntimeError for a broken offset)
        return None


def curve(edge):
    """The edge's curve (Part.Line, Part.Circle...), or None for a degenerated edge and for an
    edge whose curve FreeCAD cannot name. Never raises."""
    if is_degenerate(edge):
        return None
    return _named_curve(edge)


def curve_name(edge):
    """ "Line", "Circle", "BSplineCurve"..., or "" (see curve)."""
    found = curve(edge)
    return type(found).__name__ if found is not None else ""


def type_id(edge):
    """ "Part::GeomLine", "Part::GeomCircle"..., or "" (see curve)."""
    found = curve(edge)
    try:
        return found.TypeId if found is not None else ""
    except Exception:
        return ""


def is_line(edge):
    return curve_name(edge) in LINE_NAMES


def is_straight(edge, tol=1e-7):
    """True for a straight edge, whatever curve OpenCASCADE gave it: a line, or a B-spline
    (Bezier) curve whose poles lie on one line (the upright edges of a tapered extrude or a
    ruled loft, flat_faces)."""
    if is_line(edge):
        return True
    found = curve(edge)
    if type(found).__name__ not in ("BSplineCurve", "BezierCurve"):
        return False
    try:
        poles = found.getPoles()
        a, b = poles[0], poles[-1]
        along = b - a
        if along.Length < 1e-12:
            return False
        along.normalize()
        for p in poles:
            d = p - a
            if (d - along * d.dot(along)).Length > tol:
                return False
        return True
    except Exception:
        return False


def is_circle(edge):
    return curve_name(edge) in CIRCLE_NAMES


def points(edge, count=SAMPLES):
    """count points along the edge as (x, y, z), evenly by length where FreeCAD can, else
    by parameter; [] when it cannot be read at all."""
    try:
        return [_xyz(p) for p in edge.discretize(Number=count)]
    except Exception:
        pass
    try:
        t0, t1 = edge.FirstParameter, edge.LastParameter
        return [_xyz(edge.valueAt(t0 + (t1 - t0) * k / (count - 1.0))) for k in range(count)]
    except Exception:
        return []


class Kind:
    """What describe() found out about an edge. kind: line | circle | ellipse | bspline |
    other | degenerate. curve: FreeCAD's curve (None when it has none it can name). why:
    plain words for an edge that is degenerate or whose kind came from points (else "")."""

    def __init__(self, edge, kind, found=None, why="", fitted=None):
        self.edge = edge
        self.kind = kind
        self.curve = found
        self.why = why
        self.fitted = fitted or {}

    @property
    def degenerate(self):
        return self.kind == DEGENERATE

    @property
    def guessed(self):
        """True when the kind was worked out from points (FreeCAD has no name for it)."""
        return self.curve is None and not self.degenerate

    def direction(self):
        """Unit (x, y, z) from the first vertex to the last, for a line; else None. (The
        selectors' "parallel" has always measured a line between its vertices.)"""
        if self.kind != "line":
            return None
        try:
            verts = self.edge.Vertexes
            return _unit(_sub(_xyz(verts[-1].Point), _xyz(verts[0].Point)))
        except Exception:
            return self.fitted.get("direction")

    def circle(self):
        """(centre, unit axis, radius) of a circle (x, y, z tuples), else None."""
        if self.kind != "circle":
            return None
        if self.curve is not None:
            try:
                axis = _unit(_xyz(self.curve.Axis))
                return _xyz(self.curve.Center), axis, float(self.curve.Radius)
            except Exception:
                return None
        f = self.fitted
        return f["center"], f["axis"], f["radius"]

    def radius(self):
        found = self.circle()
        return found[2] if found is not None else None


def describe(edge):
    """The Kind of an edge. Never raises: a degenerated edge is DEGENERATE, an edge whose curve
    FreeCAD cannot name is classified from points along it (and says so in why)."""
    if is_degenerate(edge):
        return Kind(edge, DEGENERATE, why=WHY_DEGENERATE)
    found = _named_curve(edge)
    if found is not None:
        return Kind(edge, KINDS.get(type(found).__name__, OTHER), found)
    try:
        length = float(edge.Length)
    except Exception:
        length = 0.0
    if length < LENGTH_TOL:
        return Kind(edge, DEGENERATE, why=WHY_DEGENERATE)
    kind, fitted = kind_from_points(points(edge))
    if kind == DEGENERATE:
        return Kind(edge, DEGENERATE, why=WHY_DEGENERATE)
    return Kind(edge, kind, why=WHY_UNNAMED % _WORDS[kind], fitted=fitted)


def kind(edge):
    """line | circle | ellipse | bspline | other | degenerate (see describe)."""
    return describe(edge).kind
