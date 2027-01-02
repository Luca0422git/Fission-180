# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of Fission 180's sketch inference (sketch_infer.py does the mouse and the
drawing): where the point FreeCAD's line tool gets should go, and why.

Fusion, while you draw a line:
- remembers the last few points you hovered ("acquired" points) and the points of the
  lines drawn in the current command; when the pointer lines up with one of them
  horizontally or vertically, a dashed guide shows and the point snaps onto it;
- snaps a line that is nearly level or upright to exactly level or upright;
- snaps a line that starts from, or ends on, another line at about 90 degrees to
  exactly 90 degrees (perpendicular);
- (unconfirmed, off by default here) snaps a line nearly parallel to a line you hovered.

A point or curve right under the pointer always wins: that is FreeCAD's own snapping
(end points, middles, centres, curves), which Fission 180 leaves alone.

The same guides apply to every point the other drawing tools place (rectangle corners,
circle centres and rim points, arc points, polygon centre and corner, slot centres); the
level/upright/perpendicular direction applies to the line and to the slot's centre line.
Fusion's tangent arc (press on the end of the line being drawn and drag) has its maths
here too (tangent_arc, chain_tangent).

No FreeCAD, no Qt here: plain (x, y) tuples in sketch millimetres, so it is unit tested.
`px` is how many millimetres one screen pixel is at the moment, so tolerances given in
pixels feel the same at every zoom.
"""

import math

HORIZONTAL, VERTICAL = "h", "v"
PERPENDICULAR, PARALLEL = "perp", "parallel"
DIAGONAL = "diag"  # 45, 135, 225 or 315 degrees (beyond Fusion: Luca's wish)
# a guide keeps one coordinate of a point: "x" = straight above/below it (a vertical
# guide line), "y" = level with it (a horizontal guide line)
SAME_X, SAME_Y = "x", "y"

# Which FreeCAD / Fission 180 drawing command places which kind of shape. The guides apply
# to the points a tool places with a click (POINTS says how many); after that a tool
# asks for sizes (a corner radius, a slot's width, an arc's angle), which get no guides.
TOOLS = {
    "Fission180_SketchLine": "line",
    "Sketcher_CreateLine": "line",
    "Sketcher_CreateRectangle": "rect",
    "Sketcher_CreateRectangle_Center": "rect_center",
    "Sketcher_CreateCircle": "circle",
    "Sketcher_Create3PointCircle": "circle3",
    "Sketcher_CreateArc": "arc",
    "Sketcher_Create3PointArc": "arc3",
    "Sketcher_CreateSlot": "slot",
    "Fission180_PolygonCircumscribed": "polygon",
    "Fission180_PolygonInscribed": "polygon",
    "Sketcher_CreateHexagon": "polygon",
    "Sketcher_CreateTriangle": "polygon",
    "Sketcher_CreateSquare": "polygon",
    "Sketcher_CreatePentagon": "polygon",
    "Sketcher_CreateHeptagon": "polygon",
    "Sketcher_CreateOctagon": "polygon",
    "Sketcher_CreateRegularPolygon": "polygon",
    # FreeCAD's spline tools: each click places a point (Luca, 2026-11-05: "spline just
    # does not snap. all the other tools do")
    # (replay-g) CREATE > Point: one click, one point, snapped like the first click of any
    # other tool (the book places hole centres with it; left to FreeCAD's own grid rule a
    # point clicked at 15 on a 10 mm grid stayed at 14.82, where every other tool, and
    # Fusion, puts it on the grid)
    "Sketcher_CreatePoint": "point",
    "Sketcher_CreateBSpline": "spline",
    "Sketcher_CreateBSplineByInterpolation": "spline",
    "Sketcher_CreatePeriodicBSpline": "spline",
    "Sketcher_CreatePeriodicBSplineByInterpolation": "spline",
    "Sketcher_CompCreateBSpline": "spline",
}
# clicked points per shape: line start/end; rectangle two corners (or centre + corner);
# circle centre + rim point (or three rim points); arc centre + start (its end is on the
# circle at the pointer's angle: no guide), or three points; polygon centre + corner;
# slot two centres (the third click gives the width)
POINTS = {
    "line": 2,
    "rect": 2,
    "rect_center": 2,
    "circle": 2,
    "circle3": 3,
    "arc": 2,
    "arc3": 3,
    "slot": 2,
    "polygon": 2,
    "point": 1,
    "spline": 10**6,  # as many points as are clicked, each snapped like any other
}
# shapes whose second point is the end of a direction from the first (level / upright /
# perpendicular apply, and the constraint goes on a line of the shape)
DIRECTION = ("line", "slot")


class Options:
    """Tolerances (pixels or degrees). The Fusion values are not published; these are
    Fission 180's starting values (sketch_infer.PARAMS lets them be changed)."""

    def __init__(self, **values):
        self.guide_px = 6.0  # how close (pixels) the pointer must be to a guide
        self.pick_px = 6.0  # a point or curve this close is FreeCAD's snap, not ours
        self.hv_deg = 4.0  # level/upright within this angle snaps (FreeCAD alone: 2)
        self.perp_deg = 4.0  # 90 degrees to a touching line within this angle snaps
        self.parallel = False  # parallel to a hovered line (Fusion: unconfirmed)
        self.parallel_deg = 3.0
        self.diag_deg = 4.0  # 45 / 135 / 225 / 315 degrees within this angle snaps
        self.min_len_px = 10.0  # shorter lines have no direction to infer from
        self.grid = None  # grid spacing (mm) when grid snap is on, else None
        # how far (mm) a grid line pulls a coordinate: a distance on the screen (the
        # sketch's GridSnapPixels), never a share of the spacing alone (grid_snap)
        self.grid_reach = None
        # the VR laser at rest only (sketch_infer, sketch_draw): what placed the point at the
        # event before, so a trembling hand does not flip it (RELEASE): that Result, the grid
        # lines [(axis, value)] it sat on, and how far (mm) past their reach those hold
        self.held = None
        self.held_grid = None
        self.held_margin = 0.0
        for name, value in values.items():
            if not hasattr(self, name):
                raise AttributeError(name)
            setattr(self, name, value)


class Guide:
    """A dashed alignment guide from an acquired point `anchor` (sketch vertex `key`)."""

    def __init__(self, key, anchor, axis):
        self.key = key
        self.anchor = anchor
        self.axis = axis

    def __repr__(self):
        return "Guide(%r, %r, %r)" % (self.key, self.anchor, self.axis)


class Result:
    """Where the point goes and why.

    point     the exact sketch point (the line tool gets the screen pixel nearest to it;
              the exact value is set after the click)
    guides    Guide objects the point lies on
    kind      None, HORIZONTAL, VERTICAL, DIAGONAL, PERPENDICULAR or PARALLEL (the new
              line's direction)
    direction the unit direction of the new line for `kind`
    other     the other line's geometry index (PERPENDICULAR / PARALLEL)
    on_line   True when the point lies on `other` (a line ending on another line)
    corner    where the right-angle mark goes (PERPENDICULAR), with `along` the other
              line's direction from there
    snap      the SnapPoint the point sits on (an end, a middle, a centre...), or None
    """

    def __init__(self, point, guides=(), kind=None, direction=None, other=None):
        self.point = point
        self.guides = list(guides)
        self.kind = kind
        self.direction = direction
        self.other = other
        self.on_line = False
        self.corner = None
        self.along = None
        self.start = None  # the line's first point (None before the first click)
        self.snap = None  # SnapPoint the point sits on exactly (snap_result), or None
        # the line ends on a curve where its direction meets it (a line drawn at 90
        # degrees from the line it starts on, onto an arc): the index of that curve in the
        # `curves` given to infer(), or None
        self.on_curve = None
        # the grid lines [(axis, value)] a point with a guide or a level / upright direction
        # sits on with its other coordinate (held at the next event: Options.held_grid)
        self.beside_grid = None
        # a free point the grid alone placed (grid_capped): the (axis, value) pairs of
        # the coordinates on a grid line, [] when none is; None for every other result
        self.grid = None

    def __repr__(self):
        return "Result(%r, guides=%r, kind=%r, other=%r)" % (  # no-tr
            self.point,
            self.guides,
            self.kind,
            self.other,
        )


# -- small vector helpers (2D tuples) -------------------------------------------------
def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def mul(a, k):
    return (a[0] * k, a[1] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def length(a):
    return math.hypot(a[0], a[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def unit(a):
    n = length(a)
    return (a[0] / n, a[1] / n) if n > 1e-12 else None


def angle_between(a, b):
    """Angle (radians, 0..pi) between two directions."""
    na, nb = length(a), length(b)
    if na < 1e-12 or nb < 1e-12:
        return math.pi
    c = max(-1.0, min(1.0, dot(a, b) / (na * nb)))
    return math.acos(c)


def segment_distance(p, a, b):
    """Distance from p to the segment a-b."""
    ab = sub(b, a)
    n2 = dot(ab, ab)
    if n2 < 1e-24:
        return dist(p, a)
    t = max(0.0, min(1.0, dot(sub(p, a), ab) / n2))
    return dist(p, add(a, mul(ab, t)))


def curve_distance(p, curve):
    """Distance from p to a curve given as ("seg", a, b), ("line", point, direction)
    (endless, the axes), ("circle", centre, radius) or ("poly", [points])."""
    kind = curve[0]
    if kind == "seg":
        return segment_distance(p, curve[1], curve[2])
    if kind == "line":
        d = unit(curve[2])
        if d is None:
            return dist(p, curve[1])
        v = sub(p, curve[1])
        return abs(v[0] * d[1] - v[1] * d[0])
    if kind == "circle":
        return abs(dist(p, curve[1]) - curve[2])
    if kind == "poly":
        pts = curve[1]
        if len(pts) == 1:
            return dist(p, pts[0])
        return min(segment_distance(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    return float("inf")


def nearest_on_curve(p, curve):
    """The point of a curve (as for curve_distance) nearest to p, or None."""
    kind = curve[0]
    if kind == "seg":
        a, b = curve[1], curve[2]
        ab = sub(b, a)
        n2 = dot(ab, ab)
        if n2 < 1e-24:
            return a
        t = max(0.0, min(1.0, dot(sub(p, a), ab) / n2))
        return add(a, mul(ab, t))
    if kind == "line":
        d = unit(curve[2])
        if d is None:
            return curve[1]
        return add(curve[1], mul(d, dot(sub(p, curve[1]), d)))
    if kind == "circle":
        u = unit(sub(p, curve[1]))
        return add(curve[1], mul(u, curve[2])) if u is not None else None
    if kind == "poly":
        pts = curve[1]
        if len(pts) == 1:
            return pts[0]
        best = None
        for i in range(len(pts) - 1):
            q = nearest_on_curve(p, ("seg", pts[i], pts[i + 1]))
            if best is None or dist(p, q) < dist(p, best):
                best = q
        return best
    return None


def tangent_point(p, centre, radius, near):
    """Where a line from `p` touches the circle: the one of the two places nearer to `near`;
    None for a point inside the circle (or on it)."""
    v = sub(p, centre)
    d = length(v)
    if radius <= 0 or d <= radius * (1 + 1e-9):
        return None
    along = mul(v, radius * radius / (d * d))
    across = mul((-v[1], v[0]), radius * math.sqrt(d * d - radius * radius) / (d * d))
    both = (add(centre, add(along, across)), add(centre, sub(along, across)))
    return min(both, key=lambda q: dist(q, near))


def disc(centre, radius, n=20):
    """A filled round dot as a polygon (n points round the centre)."""
    return [
        (
            centre[0] + radius * math.cos(2 * math.pi * i / n),
            centre[1] + radius * math.sin(2 * math.pi * i / n),
        )
        for i in range(n)
    ]


def poly(points, circle=None):
    """A curve given by points ("poly", points, bounding box) for near_curve. `circle`:
    ("circle", centre, radius) when the points are an arc of it (ray_hits then meets the
    arc exactly)."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    box = (min(xs), min(ys), max(xs), max(ys))
    if circle is not None:
        return ("poly", list(points), box, circle)
    return ("poly", list(points), box)


def near_curve(p, curve, tol):
    """The curve passes within tol of p (a quick box test first: this runs for every
    curve of the sketch on every mouse move)."""
    kind = curve[0]
    if kind == "seg":
        return segment_within(p, curve[1], curve[2], tol)
    if kind == "poly" and len(curve) > 2:
        x0, y0, x1, y1 = curve[2]
        if p[0] < x0 - tol or p[0] > x1 + tol or p[1] < y0 - tol or p[1] > y1 + tol:
            return False
    return curve_distance(p, curve) <= tol


def grid_line(value, grid):
    """The nearest grid line (FreeCAD's rounding)."""
    q = value / grid
    return (math.ceil(q - 0.5) if q < 0 else math.floor(q + 0.5)) * grid


FULL = float("inf")  # a grid reach: every free coordinate goes to its nearest grid line


def grid_snap(value, grid, reach=None):
    """The grid snap of one coordinate: to the nearest grid line when closer than a fifth
    of the spacing (FreeCAD's rule) and, with `reach` (mm), closer than that too. With
    `reach` FULL: always to the nearest grid line (Fusion's Snap: the pointer goes from one
    grid crossing to the next; wave 7, sketch-c).

    FreeCAD's rule alone is a distance in the model that grows with the grid: on a grid
    of 50 mm lines a click 8 mm (40 pixels) off the X axis landed on it (the book parity
    report, 2026-11-10). `reach` is a distance on the screen (a few pixels, as for the
    points of curves), so a coarse grid pulls no harder than a fine one."""
    if not grid or grid <= 0:
        return value
    nearest = grid_line(value, grid)
    if reach == FULL:
        return nearest
    tol = grid / 5.0
    if reach is not None:
        tol = min(tol, reach)
    return nearest if abs(value - nearest) < tol else value


def flat_with(point, previous, flat):
    """True when `point` as the next click of a shape makes it of no size: on the point the
    shape started from, or (`flat`: a rectangle) level with it in either direction."""
    if dist(point, previous) < 1e-9:
        return True
    return bool(flat) and (abs(point[0] - previous[0]) < 1e-9 or abs(point[1] - previous[1]) < 1e-9)


def crossing_apart(raw, grid, previous, flat=False):
    """The grid crossing nearest the pointer `raw` that does not make the shape of no size
    with its previous click (flat_with), or None. With Fusion's full grid snap a circle's
    rim, a line's end or a rectangle's corner clicked within half a grid step of the centre
    or first corner landed on it, and FreeCAD then made nothing at all, without a word (a
    5 mm circle on a 10 mm grid: wave 7, builder regress). The next crossing out is where
    the pointer is closest to a shape that has a size."""
    if not grid or grid <= 0:
        return None
    i0 = math.floor(raw[0] / grid)
    j0 = math.floor(raw[1] / grid)
    best = None
    for i in range(i0 - 1, i0 + 3):
        for j in range(j0 - 1, j0 + 3):
            q = (i * grid, j * grid)
            if flat_with(q, previous, flat):
                continue
            d = dist(q, raw)
            if best is None or d < best[0] - 1e-12:
                best = (d, q)
    return best[1] if best is not None else None


def grid_capped(raw, grid, reach):
    """Where the grid puts the free point `raw` when a grid line's pull ends at `reach`
    (mm) before FreeCAD's fifth of the spacing, as a Result (its `grid`: the coordinates
    that snapped); None when both rules agree on this point (FreeCAD's own snap then
    places it, exactly)."""
    if not grid or grid <= 0 or reach is None:
        return None
    if reach != FULL and reach >= grid / 5.0:
        return None
    mine = (grid_snap(raw[0], grid, reach), grid_snap(raw[1], grid, reach))
    theirs = (grid_snap(raw[0], grid), grid_snap(raw[1], grid))
    # (right at the end of FreeCAD's fifth its answer hangs on the last digit: the point is given then)
    edge = any(abs(abs(value - grid_line(value, grid)) - grid / 5.0) < 1e-4 * grid for value in raw)
    if mine == theirs and not edge:
        return None
    result = Result(mine)
    result.grid = [(axis, mine[axis]) for axis in (0, 1) if mine[axis] != raw[axis]]
    return result


def segment_within(p, a, b, tol):
    """The segment a-b passes within tol of p (box test first)."""
    if p[0] < min(a[0], b[0]) - tol or p[0] > max(a[0], b[0]) + tol:
        return False
    if p[1] < min(a[1], b[1]) - tol or p[1] > max(a[1], b[1]) + tol:
        return False
    return segment_distance(p, a, b) <= tol


def touches(point, a, b, eps):
    """The point is an end of the segment a-b or lies on it."""
    return segment_within(point, a, b, eps)


# -- what is under the pointer --------------------------------------------------------
def nearest_vertex(raw, vertices, tol):
    """(key, point) of the vertex nearest to raw within tol, or None."""
    best = None
    for key, point in vertices:
        d = dist(raw, point)
        if d <= tol and (best is None or d < best[0]):
            best = (d, key, point)
    return (best[1], best[2]) if best else None


AXES = (-1, -2)  # the sketch's X and Y axes (FreeCAD's H and V axes): the origin's


def curve_before_grid(raw, hits, grid, pick, start=None):
    """(geo, point): the curve of the sketch (never an axis) that `raw` is close beside, up to
    twice `pick`, when the crossing of the grid it would go to is farther away than that; None
    when the grid is nearer. Six pixels off a circle's rim the grid carried the end of a line
    fifteen pixels the other way (the stranger's cam, 2026-12-22). A curve the shape starts on
    is none of them (`start`: a line's own beginning)."""
    cross = (grid_line(raw[0], grid), grid_line(raw[1], grid))
    best = None
    for geo, curve in hits:
        if geo in AXES or geo is None or not near_curve(raw, curve, 2 * pick):
            continue
        if start is not None and curve_distance(start, curve) <= 0.2 * pick:
            continue
        q = nearest_on_curve(raw, curve)
        if q is not None and (best is None or dist(q, raw) < best[0]):
            best = (dist(q, raw), geo, q)
    if best is None or best[0] >= dist(cross, raw):
        return None
    return best[1], best[2]


def curves_under(raw, hits, tol):
    """The curves of `hits` ([(geo, curve)]) within `tol` of `raw`, as geometry indices,
    best first: the nearest first, of two equally near the sketch's own (geo >= 0) before a
    projected one, and the sketch's two axes (AXES) after every other curve there.

    The axes are the origin's: in a sketch on an origin plane the planes at right angles lie
    edge-on over them, and the origin's axes run there too once the Origin is shown. A tool
    that picks curves takes the sketch's curve through them (Fusion's selection priority:
    origin and construction geometry come last; for a model edge behind a plane or axis the
    same is sketch_project_across.element_at). By distance alone the axis won whenever the
    pointer was a hair nearer to it than to the line: D on the Tensegrity arm's bottom line,
    clicked at its middle where the YZ plane lies edge-on over the Y axis, picked the axis
    and made no dimension (replay_04_tensegrity arm_base_driven; fix-3, wave 7).

    Where only an axis is within `tol`, a curve that crosses the axis there and is within
    twice `tol` still comes first: aimed at the middle of a plate's edge and six pixels off,
    D took the axis, and the size typed after it went nowhere. A curve that runs beside the
    axis leaves it its clicks."""
    found = []
    for geo, curve in hits:
        if not near_curve(raw, curve, tol):
            continue
        d = curve_distance(raw, curve)
        found.append((geo in AXES, round(d, 6), 0 if geo >= 0 else 1, geo))
    if found and all(entry[0] for entry in found):
        axes = [curve for geo, curve in hits if geo in AXES and near_curve(raw, curve, tol)]
        for geo, curve in hits:
            if geo in AXES or not near_curve(raw, curve, 2 * tol):
                continue
            q = nearest_on_curve(raw, curve)
            if q is not None and any(curve_distance(q, axis) <= tol for axis in axes):
                d = round(curve_distance(raw, curve), 6)
                found.append((False, d, 0 if geo >= 0 else 1, geo))
    out = []
    for _axis, _d, _own, geo in sorted(found):
        if geo not in out:
            out.append(geo)
    return out


def nearest_line(raw, lines, tol):
    """(geo, a, b) of the inference line nearest to raw within tol, or None."""
    best = None
    for geo, a, b in lines:
        if not segment_within(raw, a, b, tol):
            continue
        d = segment_distance(raw, a, b)
        if best is None or d < best[0]:
            best = (d, (geo, a, b))
    return best[1] if best else None


def remember(items, item, keep):
    """Add item as the newest of a short "last hovered" list (Fusion keeps 3)."""
    items = [i for i in items if i != item]
    items.append(item)
    return items[-keep:] if keep > 0 else []


# -- snap points (Fusion: end points, middles, centres; Fission 180 adds quadrants and the
# crossings of curves) ----------------------------------------------------------------
END, MIDDLE, CENTRE, QUADRANT, CROSSING = "end", "mid", "centre", "quadrant", "crossing"
VERTEX_KINDS = (END, CENTRE)  # FreeCAD sketch points: a click there gets a Coincident
QUADRANTS = (0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi)


class SnapPoint:
    """A point a click snaps to exactly.

    kind   END (a curve's end, a sketch point, the origin), MIDDLE (of a line or arc),
           CENTRE (of a circle, arc or ellipse), QUADRANT (0/90/180/270 degrees on a
           circle or arc), CROSSING (where two curves cross)
    point  (x, y) in sketch millimetres
    key    (geo, pos) of FreeCAD's sketch point for END / CENTRE (Coincident), else None
    geo    the curve it belongs to (MIDDLE, QUADRANT, CROSSING: the first curve)
    other  CROSSING: the second curve
    """

    __slots__ = ("kind", "point", "key", "geo", "other")

    def __init__(self, kind, point, key=None, geo=None, other=None):
        self.kind = kind
        self.point = point
        self.key = key
        self.geo = geo
        self.other = other

    def __repr__(self):
        return "SnapPoint(%s, %r, key=%r, geo=%r, other=%r)" % (  # no-tr
            self.kind,
            self.point,
            self.key,
            self.geo,
            self.other,
        )


def _angle(c, p):
    return math.atan2(p[1] - c[1], p[0] - c[0])


def on_arc(angle, start, end, mid):
    """True when the direction `angle` (radians, from the centre) lies on the arc that
    runs from the angle `start` to `end` through `mid` (either way round)."""
    two_pi = 2.0 * math.pi

    def ccw(a, b):  # the counterclockwise sweep from a to b, 0..2pi
        return (b - a) % two_pi

    sweep = ccw(start, end)
    if ccw(start, mid) <= sweep:  # the arc runs counterclockwise from start to end
        return ccw(start, angle) <= sweep + 1e-12
    return ccw(end, angle) <= two_pi - sweep + 1e-12


def snap_points(items):
    """Every snap point of the sketch's curves and of its projected (external) curves.

    items: descriptions of the curves (sketch_infer.describe), each starting with its
    kind and FreeCAD geometry index:
      ("point", geo, p)
      ("line", geo, a, b)
      ("circle", geo, centre, radius)
      ("arc", geo, centre, radius, start, end, mid)      (mid: the arc's middle point)
      ("ellipse", geo, centre)
      ("conic_arc", geo, centre, start, end)             (arcs of ellipse, hyperbola...)
      ("spline", geo, start, end)
    FreeCAD numbers a curve's points 1 (start), 2 (end), 3 (centre)."""
    out = []
    for item in items:
        kind, geo = item[0], item[1]
        if kind == "point":
            out.append(SnapPoint(END, item[2], (geo, 1)))
        elif kind == "line":
            a, b = item[2], item[3]
            out += [SnapPoint(END, a, (geo, 1)), SnapPoint(END, b, (geo, 2))]
            if dist(a, b) > 1e-9:
                out.append(SnapPoint(MIDDLE, mul(add(a, b), 0.5), geo=geo))
        elif kind == "circle":
            c, r = item[2], item[3]
            out.append(SnapPoint(CENTRE, c, (geo, 3)))
            for q in QUADRANTS:
                p = (c[0] + r * math.cos(q), c[1] + r * math.sin(q))
                out.append(SnapPoint(QUADRANT, p, geo=geo))
        elif kind == "arc":
            c, r, start, end, mid = item[2:7]
            out += [
                SnapPoint(END, start, (geo, 1)),
                SnapPoint(END, end, (geo, 2)),
                SnapPoint(CENTRE, c, (geo, 3)),
                SnapPoint(MIDDLE, mid, geo=geo),
            ]
            a0, a1, am = _angle(c, start), _angle(c, end), _angle(c, mid)
            eps = 1e-9 * max(1.0, r)
            for q in QUADRANTS:
                p = (c[0] + r * math.cos(q), c[1] + r * math.sin(q))
                if not on_arc(q, a0, a1, am):
                    continue
                if min(dist(p, start), dist(p, end), dist(p, mid)) <= eps:
                    continue  # already an end or the middle
                out.append(SnapPoint(QUADRANT, p, geo=geo))
        elif kind == "ellipse":
            out.append(SnapPoint(CENTRE, item[2], (geo, 3)))
        elif kind == "conic_arc":
            out += [
                SnapPoint(END, item[3], (geo, 1)),
                SnapPoint(END, item[4], (geo, 2)),
                SnapPoint(CENTRE, item[2], (geo, 3)),
            ]
        elif kind == "spline":
            out += [SnapPoint(END, item[2], (geo, 1)), SnapPoint(END, item[3], (geo, 2))]
    return out


# A line's or arc's middle is the one snap point nothing marks until the pointer is on it,
# and a point that lands on it by accident is held there by a constraint that fights the
# next dimension (the book parity report, Drone: "the construction line's end snapped to the
# MIDPOINT of the arm line ... which later fights the arm length"; Tensegrity: a Coincident
# click on a line made the centre the line's midpoint). Its reach is the triangle drawn for
# it, not the whole snap reach: 0.6 of it (8 screen pixels: about 5). (Guess: Autodesk gives
# no pixel number; in Fusion the triangle appears only with the pointer on the midpoint.)
MIDDLE_REACH = 0.6


def nearest_snap(raw, points, tol):
    """The snap point nearest to raw within tol (a middle: within MIDDLE_REACH of it), or
    None. Where points lie on top of each other (a corner of the sketch on a projected
    corner, an end on a middle) a sketch point (Coincident) wins, then the sketch's own
    curves over projected ones."""
    best = None
    for s in points:
        d = dist(raw, s.point)
        if d > (tol * MIDDLE_REACH if s.kind == MIDDLE else tol):
            continue
        rank = (0 if s.kind in VERTEX_KINDS else 1, 0 if _own(s) else 1)
        if best is None or d < best[0] - 1e-9 or (abs(d - best[0]) <= 1e-9 and rank < best[1]):
            best = (d, rank, s)
    return best[2] if best else None


def _own(snap):
    geo = snap.key[0] if snap.key is not None else snap.geo
    return geo is not None and geo >= 0


# -- hysteresis: a snap holds against a small wobble -------------------------------------
# Luca on the Quest (2026-12-21): "The shapes snap, but any slight movement of the pointer
# makes it twitch around". A pointer near the edge of a snap's reach crossed it back and forth
# with every wobble of the hand, and the point flipped between snapped and free several times
# a second. Once caught, a snap now holds until the pointer is RELEASE times its reach away
# (a quick move leaves that at once); another point takes over inside that only when the
# pointer has left the held one's own reach or is much nearer the other one (SWITCH); a pointer
# moving on quickly (moving_on: more than FAST of the reach an event) holds nothing. Only for
# the VR laser (sketch_infer, sketch_draw: pointer.in_event): a mouse does not shake, and on
# the PC a click 7 pixels beside a line's middle lands there (book_sketch_c_grid B2).
RELEASE = 1.8
SWITCH = 0.5
HOLD_SHARE = 0.16  # a full grid snap holds a point at most this share of the spacing past half way
FAST = 0.5  # a pointer that moved more than this share of the snap reach since the event before


def moving_on(raw, previous, reach):
    """True when the pointer at `raw` moved more than FAST times `reach` (mm) since the event
    before (`previous`; None: True): a laser swept across a snap or a grid line, not a hand
    shaking on it, so nothing it touched on the way holds it (the Quest journey's QT: a laser
    that crossed a grid line on its way to the click kept the point on that line)."""
    if previous is None:
        return True
    return dist(raw, previous) > FAST * max(float(reach), 0.0)


def same_snap(a, b, eps=1e-7):
    """True when the snap points a and b are the same point of the same curves."""
    if a is None or b is None:
        return False
    return (
        a.kind == b.kind
        and a.key == b.key
        and a.geo == b.geo
        and a.other == b.other
        and dist(a.point, b.point) <= eps * max(1.0, abs(a.point[0]), abs(a.point[1]))
    )


def sticky_snap(raw, held, found, points, tol, release=None):
    """The snap point for the pointer at `raw`, with hysteresis. found: nearest_snap(raw,
    points, tol) (the one it would take afresh); held: the one it sat on at the event before
    (or None). The held point stays while it is still one of `points` and raw is within
    `release` times its reach (tol; a middle's: MIDDLE_REACH of it), unless `found` is another
    point and raw has left the held one's own reach or is SWITCH times nearer `found`."""
    if held is None:
        return found
    current = None
    for p in points:
        if same_snap(p, held):
            current = p
            break
    if current is None:
        return found
    release = RELEASE if release is None else release
    reach = tol * MIDDLE_REACH if current.kind == MIDDLE else tol
    d = dist(raw, current.point)
    if d > release * reach:
        return found
    if found is None or same_snap(found, current):
        return current
    if d > reach or dist(raw, found.point) < SWITCH * d:
        return found
    return current


def held_line(value, axis, held, grid, reach, margin):
    """The grid line of `held` ([(axis, value)]) that coordinate `axis` stays on: `value` (mm) is
    within the line's own reach (grid_snap's: half the spacing with FULL) plus `margin` of it.
    None: no such line (or none of this grid: the spacing changed meanwhile, the zoom)."""
    if not held or not grid or grid <= 0 or reach is None:
        return None
    catch = grid / 2.0 if reach == FULL else min(grid / 5.0, reach)
    for a, line in held:
        if a != axis or abs(line - grid_line(line, grid)) > 1e-9 * max(1.0, abs(line)):
            continue
        if abs(value - line) <= catch + max(float(margin), 0.0):
            return line
    return None


def grid_held(raw, held, grid, reach, margin):
    """Where the free point at `raw` goes when it sat on the grid lines `held` ([(axis,
    value)], a Result's `grid`) at the event before: each of those coordinates stays on its
    line while raw is within the line's own reach (grid_snap's: half the spacing with FULL)
    plus `margin` (mm) of it; the other coordinate snaps as always. A Result (its `grid` as
    grid_capped's) when a held line kept a coordinate that would have gone elsewhere, else
    None (no line held, or none made a difference)."""
    if not held or not grid or grid <= 0 or reach is None:
        return None
    point = [grid_snap(raw[0], grid, reach), grid_snap(raw[1], grid, reach)]
    kept = False
    for axis in (0, 1):
        line = held_line(raw[axis], axis, held, grid, reach, margin)
        if line is not None and point[axis] != line:
            point[axis] = line
            kept = True
    if not kept:
        return None
    result = Result(tuple(point))
    result.grid = [(axis, point[axis]) for axis in (0, 1) if point[axis] != raw[axis]]
    return result


def grid_hold_margin(grid, reach, snap_reach):
    """How far (mm) past a grid line's own reach a point on it stays there (grid_held): the
    RELEASE of the reach, measured against the snap points' reach on the screen (`snap_reach`,
    mm) so a full grid snap (reach: half the spacing) does not hold a point most of the way to
    the next line."""
    if not grid or grid <= 0 or reach is None:
        return 0.0
    catch = grid / 2.0 if reach == FULL else min(grid / 5.0, reach)
    margin = (RELEASE - 1.0) * min(catch, max(float(snap_reach), 0.0))
    if reach == FULL:
        # (a laser resting 9 mm from a 10 mm grid's line stayed on it, 1 mm from the next one)
        margin = min(margin, HOLD_SHARE * grid)
    return margin


def crossings(raw, items, tol):
    """Where two curves near `raw` (within tol) cross, as CROSSING snap points (lines,
    circles, arcs; the ends of curves are END points already and are left out)."""
    near = []
    for item in items:
        kind = item[0]
        if kind == "line" and segment_within(raw, item[2], item[3], tol):
            near.append(item)
        elif kind in ("circle", "arc") and abs(dist(raw, item[2]) - item[3]) <= tol:
            near.append(item)
    out = []
    for i in range(len(near)):
        for j in range(i + 1, len(near)):
            for p in _cross(near[i], near[j]):
                if dist(p, raw) > tol or _is_end(p, near[i]) or _is_end(p, near[j]):
                    continue
                out.append(SnapPoint(CROSSING, p, geo=near[i][1], other=near[j][1]))
    return out


def _is_end(p, item, eps=1e-7):
    if item[0] == "line":
        return dist(p, item[2]) <= eps or dist(p, item[3]) <= eps
    if item[0] == "arc":
        return dist(p, item[4]) <= eps or dist(p, item[5]) <= eps
    return False


def _cross(a, b):
    """Crossing points of two curve descriptions (line / circle / arc)."""
    if a[0] != "line" and b[0] == "line":
        a, b = b, a
    if a[0] == "line" and b[0] == "line":
        p = _line_line(a[2], a[3], b[2], b[3])
        return [p] if p is not None else []
    if a[0] == "line":
        points = _line_circle(a[2], a[3], b[2], b[3])
        return [p for p in points if _on_item(p, b)]
    points = _circle_circle(a[2], a[3], b[2], b[3])
    return [p for p in points if _on_item(p, a) and _on_item(p, b)]


def _on_item(p, item):
    if item[0] != "arc":
        return True
    c, _r, start, end, mid = item[2:7]
    return on_arc(_angle(c, p), _angle(c, start), _angle(c, end), _angle(c, mid))


def _line_line(a, b, c, d):
    r, s = sub(b, a), sub(d, c)
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12 * max(1.0, length(r) * length(s)):
        return None  # parallel
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return add(a, mul(r, t))
    return None


def _line_circle(a, b, c, r):
    d = sub(b, a)
    f = sub(a, c)
    qa = dot(d, d)
    if qa < 1e-24:
        return []
    qb = 2 * dot(f, d)
    qc = dot(f, f) - r * r
    disc = qb * qb - 4 * qa * qc
    if disc < 0:
        return []
    root = math.sqrt(disc)
    out = []
    for t in ((-qb - root) / (2 * qa), (-qb + root) / (2 * qa)):
        if -1e-9 <= t <= 1 + 1e-9:
            p = add(a, mul(d, t))
            if all(dist(p, q) > 1e-9 for q in out):
                out.append(p)
    return out


def _circle_circle(c1, r1, c2, r2):
    d = dist(c1, c2)
    if d < 1e-12 or d > r1 + r2 + 1e-9 or d < abs(r1 - r2) - 1e-9:
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    u = mul(sub(c2, c1), 1.0 / d)
    m = add(c1, mul(u, a))
    n = (-u[1], u[0])
    points = [add(m, mul(n, h))]
    if h > 1e-9:
        points.append(add(m, mul(n, -h)))
    return points


def snap_result(snap, start=None):
    """The Result of a click on a snap point (the point is placed exactly there)."""
    result = Result(snap.point)
    result.snap = snap
    result.start = start
    return result


# -- the inference ----------------------------------------------------------------
def infer(raw, start, acquired, lines, vertices, curves, px, opt, parallel_lines=(), anchors=()):
    """Where the point the tool is placing should go (a Result), or None to leave the
    pointer alone.

    raw        the pointer on the sketch
    start      the point the new direction starts from (a line's first point, a slot's
               first centre), or None when the point has no direction (before the first
               click; a rectangle corner, a circle's centre...)
    acquired   [(key, point)] points that make guides (hovered + this command's)
    lines      [(geo, a, b)] lines a new line can be perpendicular to (not construction)
    vertices   [(key, point)] every point FreeCAD snaps to
    curves     every curve FreeCAD snaps to (see curve_distance)
    parallel_lines  [(geo, a, b)] hovered lines a new line can be parallel to
    anchors    points this shape already placed (a rectangle's first corner, a circle's
               centre): no guide from them (lining the new point up with them would
               flatten the shape; for a line, level/upright covers it)
    """
    pick = opt.pick_px * px
    if nearest_vertex(raw, vertices, pick) is not None:
        return None  # FreeCAD snaps to that point
    if any(near_curve(raw, c, pick) for c in curves):
        result = _ends_on_line(raw, start, lines, pick, px, opt) if start else None
        met = None
        if start is not None and dist(raw, start) >= opt.min_len_px * px:
            met = direction_meets_curve(raw, start, lines, parallel_lines, curves, px, opt)
        if met is not None and (result is None or dist(met.point, raw) < dist(result.point, raw)):
            result = met
        if result is not None:
            result.start = start
        return result  # None: FreeCAD snaps onto that curve
    direction = None
    if start is not None and dist(raw, start) >= opt.min_len_px * px:
        direction = _held_direction(raw, start, lines, parallel_lines, px, opt)
    best_x, best_y = _guides(raw, start, acquired, px, opt, anchors)
    result = _combine(raw, start, direction, best_x, best_y, px, opt)
    if result is not None:
        result.start = start
    return result


def _ends_on_line(raw, start, lines, pick, px, opt):
    """A new line ending on another line at about 90 degrees: the point goes to the
    foot of the perpendicular from the start (on that line)."""
    eps = max(1e-4, 0.05 * px)
    best = None
    for geo, a, b in lines:
        if not segment_within(raw, a, b, pick) or touches(start, a, b, eps):
            continue
        ab = sub(b, a)
        n2 = dot(ab, ab)
        if n2 < 1e-18:
            continue
        t = dot(sub(start, a), ab) / n2
        if t < -1e-9 or t > 1 + 1e-9:
            continue  # the foot is beyond the line's ends
        foot = add(a, mul(ab, t))
        if dist(foot, start) < opt.min_len_px * px:
            continue
        if abs(t - 0.5) < 0.05:
            continue  # FreeCAD snaps to the line's middle there (SnapManager: 5%)
        deviation = angle_between(sub(raw, start), sub(foot, start))
        if deviation <= math.radians(opt.perp_deg) and (best is None or deviation < best[0]):
            best = (deviation, geo, a, b, foot)
    if best is None:
        return None
    _deviation, geo, a, b, foot = best
    d = unit(sub(foot, start))
    kind = _axis_kind(d, math.radians(0.1))
    result = Result(foot, kind=kind or PERPENDICULAR, direction=d, other=None if kind else geo)
    result.on_line = True
    if not kind:
        result.corner = foot
        far = a if dist(a, foot) > dist(b, foot) else b
        result.along = unit(sub(far, foot))
    return result


def direction_meets_curve(raw, start, lines, parallel_lines, curves, px, opt):
    """The pointer is on a curve and the line from `start` points the way it would snap to
    in free space (90 degrees to the line it starts on, level, upright, 45 degrees...):
    the line ends where that direction meets the curve, so it keeps its direction AND
    ends on the curve (Luca, 2026-11-02: a line drawn at 90 degrees from a line to an arc
    went to the arc wherever the pointer touched it, a degree or two off the right
    angle). A Result with `on_curve` (the curve's index in `curves`), or None.

    The meeting point must be about as near the pointer as the direction's own snap
    allows (its angle tolerance at the pointer's distance, plus the pick radius)."""
    direction = _held_direction(raw, start, lines, parallel_lines, px, opt)
    if direction is None:
        return None
    kind, d, other, corner, along = direction
    degrees = max(opt.hv_deg, opt.perp_deg, opt.diag_deg, opt.parallel_deg if opt.parallel else 0)
    reach = opt.pick_px * px + dist(raw, start) * math.tan(math.radians(degrees))
    best = None
    for index, curve in enumerate(curves):
        for t, point in ray_hits(start, d, curve):
            if t < opt.min_len_px * px:
                continue
            gap = dist(point, raw)
            if gap <= reach and (best is None or gap < best[0]):
                best = (gap, point, index)
    if best is None:
        return None
    result = Result(best[1], [], kind, d, other)
    result.on_curve = best[2]
    if kind == PERPENDICULAR:
        result.corner, result.along = corner, along
    return result


def ray_hits(start, d, curve):
    """Where the ray start + t d (d a unit vector, t > 0) meets a curve given as for
    curve_distance: [(t, point)]. An arc drawn as a polyline that carries its circle
    (poly(points, circle=...)) is met on the circle itself, exactly."""
    kind = curve[0]
    eps = 1e-9
    out = []
    if kind in ("seg", "line"):
        a = curve[1]
        e = sub(curve[2], a) if kind == "seg" else curve[2]
        denom = d[0] * e[1] - d[1] * e[0]
        if abs(denom) < 1e-12:
            return []  # parallel: no single meeting point
        w = sub(a, start)
        t = (w[0] * e[1] - w[1] * e[0]) / denom
        u = (w[0] * d[1] - w[1] * d[0]) / denom
        if t > eps and (kind == "line" or -1e-9 <= u <= 1 + 1e-9):
            out.append((t, add(start, mul(d, t))))
        return out
    if kind == "circle":
        return _ray_circle(start, d, curve[1], curve[2])
    if kind == "poly":
        pts = curve[1]
        exact = curve[3] if len(curve) > 3 else None
        if exact is not None and exact[0] == "circle":
            # on the circle, where the arc is (its polyline within a hair of it)
            tol = max(1e-6, 0.01 * exact[2])
            return [
                (t, p)
                for t, p in _ray_circle(start, d, exact[1], exact[2])
                if curve_distance(p, ("poly", pts)) <= tol
            ]
        for i in range(len(pts) - 1):
            out += ray_hits(start, d, ("seg", pts[i], pts[i + 1]))
        return out
    return []


def _ray_circle(start, d, centre, r):
    w = sub(start, centre)
    b = dot(d, w)
    c = dot(w, w) - r * r
    disc = b * b - c
    if disc < 0:
        return []
    root = math.sqrt(disc)
    return [(t, add(start, mul(d, t))) for t in (-b - root, -b + root) if t > 1e-9]


def _axis_kind(d, tol):
    """HORIZONTAL / VERTICAL when the direction d is that close to an axis."""
    ang = abs(math.atan2(d[1], d[0]))
    if ang <= tol or math.pi - ang <= tol:
        return HORIZONTAL
    if abs(ang - math.pi / 2) <= tol:
        return VERTICAL
    return None


def diagonal(d, tol):
    """The unit direction at 45, 135, 225 or 315 degrees that d is within tol (radians)
    of, or None."""
    ang = math.atan2(d[1], d[0])
    nearest = (math.floor(ang / (math.pi / 2)) + 0.5) * (math.pi / 2)
    if abs(ang - nearest) <= tol:
        return (math.cos(nearest), math.sin(nearest))
    return None


def diagonal_angle(d):
    """The multiple of 45 degrees (radians, -pi..pi) nearest to the direction d."""
    ang = math.atan2(d[1], d[0])
    snapped = round(ang / (math.pi / 4)) * (math.pi / 4)
    return snapped - 2 * math.pi if snapped > math.pi + 1e-12 else snapped


def _direction(raw, start, lines, parallel_lines, px, opt):
    """(kind, unit direction, other line, corner, along) the new line snaps to, or None.
    Level/upright first (FreeCAD adds that constraint itself), then perpendicular to a
    line through the start, then 45 degrees (and 135, 225, 315: beyond Fusion), then
    parallel to a hovered line (when switched on)."""
    d = sub(raw, start)
    kind = _axis_kind(d, math.radians(opt.hv_deg))
    if kind == HORIZONTAL:
        return (kind, (1.0 if d[0] >= 0 else -1.0, 0.0), None, None, None)
    if kind == VERTICAL:
        return (kind, (0.0, 1.0 if d[1] >= 0 else -1.0), None, None, None)
    eps = max(1e-4, 0.05 * px)
    best = None
    for geo, a, b in lines:
        if not touches(start, a, b, eps):
            continue
        u = unit(sub(b, a))
        if u is None:
            continue
        n = (-u[1], u[0])
        if dot(d, n) < 0:
            n = (-n[0], -n[1])
        deviation = angle_between(d, n)
        if deviation <= math.radians(opt.perp_deg) and (best is None or deviation < best[0]):
            far = a if dist(a, start) > dist(b, start) else b
            along = unit(sub(far, start)) if dist(far, start) > eps else u
            best = (deviation, geo, n, along)
    if best is not None:
        return (PERPENDICULAR, best[2], best[1], start, best[3])
    if opt.diag_deg > 0:
        diag = diagonal(d, math.radians(opt.diag_deg))
        if diag is not None:
            return (DIAGONAL, diag, None, None, None)
    if opt.parallel:
        best = None
        for geo, a, b in parallel_lines:
            if touches(start, a, b, eps):
                continue  # parallel to a line through the start = on top of it
            u = unit(sub(b, a))
            if u is None:
                continue
            if dot(d, u) < 0:
                u = (-u[0], -u[1])
            deviation = angle_between(d, u)
            if deviation <= math.radians(opt.parallel_deg) and (
                best is None or deviation < best[0]
            ):
                best = (deviation, geo, u)
        if best is not None:
            return (PARALLEL, best[2], best[1], None, None)
    return None


def _held_direction(raw, start, lines, parallel_lines, px, opt):
    """_direction, with the direction of the event before holding against a small wobble
    (Options.held: the VR laser at rest). It stays up to RELEASE times its own angle, and never
    more than RELEASE - 1 times a guide's reach (on the screen) further off than that angle
    allows; another direction takes over only when the held one is out of its own angle or the
    new one is SWITCH times nearer."""
    fresh = _direction(raw, start, lines, parallel_lines, px, opt)
    held = opt.held
    if held is None or held.kind is None or held.direction is None or held.start is None or held.on_line:
        return fresh  # (on_line: the foot of a perpendicular on another line, no direction of its own)
    if dist(held.start, start) > 1e-9 * max(1.0, abs(start[0]), abs(start[1])):
        return fresh  # (another line's)
    if held.other is not None and all(geo != held.other for geo, _a, _b in list(lines) + list(parallel_lines)):
        return fresh  # (the line it was square to is gone)
    if fresh is not None and fresh[0] == held.kind and angle_between(fresh[1], held.direction) < 1e-9:
        return fresh
    degrees = {HORIZONTAL: opt.hv_deg, VERTICAL: opt.hv_deg, PERPENDICULAR: opt.perp_deg,
               DIAGONAL: opt.diag_deg, PARALLEL: opt.parallel_deg}.get(held.kind, 0.0)
    own = math.radians(degrees)
    v = sub(raw, start)
    off = angle_between(v, held.direction)
    slack = math.asin(min(1.0, (RELEASE - 1.0) * opt.guide_px * px / max(length(v), 1e-9)))
    if own <= 0.0 or off > min(own * RELEASE, own + slack):
        return fresh
    if fresh is not None and (off > own or angle_between(v, fresh[1]) < SWITCH * off):
        return fresh
    return (held.kind, held.direction, held.other, held.corner, held.along)


def _guides(raw, start, acquired, px, opt, anchors=()):
    """The nearest vertical guide (same x) and horizontal guide (same y), or None. A guide the
    point was on at the event before (Options.held) holds as a snap point does (sticky_snap)."""
    tol = opt.guide_px * px
    eps = max(1e-4, 0.05 * px)
    near = opt.pick_px * px  # anchors are where FreeCAD put them, known to a pixel or so
    found = {SAME_X: [], SAME_Y: []}  # axis: (distance, Guide)
    for key, point in acquired:
        if start is not None and dist(point, start) <= eps:
            continue  # the line's own start: level/upright covers it
        if any(dist(point, a) <= near for a in anchors):
            continue  # a point of the shape being drawn
        for i, axis in ((0, SAME_X), (1, SAME_Y)):
            d = abs(raw[i] - point[i])
            if d <= tol or (d <= RELEASE * tol and _on_guide(opt.held, key, axis)):
                found[axis].append((d, Guide(key, point, axis)))
    return _guide_of(found[SAME_X], tol, opt.held), _guide_of(found[SAME_Y], tol, opt.held)


def _on_guide(held, key, axis):
    """The Result `held` (or None) has its point on the guide of `key` along `axis`."""
    return held is not None and any(g.key == key and g.axis == axis for g in held.guides)


def _guide_of(found, tol, held):
    """The Guide to take of `found` [(distance, Guide)]: the nearest, unless the held one is there
    and still within its own reach `tol` and not SWITCH times further than the nearest."""
    if not found:
        return None
    near = min(found, key=lambda item: item[0])
    kept = next((item for item in found if _on_guide(held, item[1].key, item[1].axis)), None)
    if kept is None or kept is near:
        return near[1]
    return near[1] if kept[0] > tol or near[0] < SWITCH * kept[0] else kept[1]


def _combine(raw, start, direction, guide_x, guide_y, px, opt):
    tol = opt.guide_px * px
    if direction is not None:
        kind, d, other, corner, along = direction
        best = None
        for guide in (guide_x, guide_y):
            if guide is None:
                continue
            i = 0 if guide.axis == SAME_X else 1
            if abs(d[i]) < 1e-9:
                continue  # the guide runs along the line: nothing to meet
            t = (guide.anchor[i] - start[i]) / d[i]
            if t <= 0:
                continue
            point = add(start, mul(d, t))
            gap = dist(point, raw)
            wide = RELEASE if _on_guide(opt.held, guide.key, guide.axis) else 1.0
            if gap <= 2 * tol * wide and (best is None or gap < best[0]):
                best = (gap, point, guide)
        if best is not None:
            result = Result(best[1], [best[2]], kind, d, other)
        else:
            t = dot(sub(raw, start), d)
            point = add(start, mul(d, t))
            free = {HORIZONTAL: 0, VERTICAL: 1}.get(kind)  # (the coordinate the grid may place)
            loose = point
            if free is not None:
                at = _grid_or_held(point[free], free, opt)
                point = (at, point[1]) if free == 0 else (point[0], at)
            result = Result(point, [], kind, d, other)
            result.beside_grid = [(free, point[free])] if point != loose else None
        if kind == PERPENDICULAR:
            result.corner, result.along = corner, along
        return result
    if guide_x is None and guide_y is None:
        return None
    x = guide_x.anchor[0] if guide_x else _grid_or_held(raw[0], 0, opt)
    y = guide_y.anchor[1] if guide_y else _grid_or_held(raw[1], 1, opt)
    result = Result((x, y), [g for g in (guide_x, guide_y) if g is not None])
    result.beside_grid = [
        (axis, at) for axis, at, guide in ((0, x, guide_x), (1, y, guide_y)) if not guide and at != raw[axis]
    ] or None
    return result


def _grid_or_held(value, axis, opt):
    """One free coordinate on the grid line it sat on at the event before (held_line), else where
    the grid snap puts it."""
    line = held_line(value, axis, opt.held_grid, opt.grid, opt.grid_reach, opt.held_margin)
    return grid_snap(value, opt.grid, opt.grid_reach) if line is None else line


def locked_values(result, start=None):
    """The coordinates a result fixes: (axis index, value) pairs (a guide keeps x or y,
    a level line keeps the start's y, an upright one its x)."""
    start = start if start is not None else result.start
    locked = [((0, g.anchor[0]) if g.axis == SAME_X else (1, g.anchor[1])) for g in result.guides]
    if start is not None and result.kind == HORIZONTAL:
        locked.append((1, start[1]))
    elif start is not None and result.kind == VERTICAL:
        locked.append((0, start[0]))
    return locked


def grid_off(result, grid, px):
    """True when FreeCAD's own grid snap has to be off while it takes this point: it
    would pull a fixed coordinate (or a slanted direction) off the inference. Otherwise
    it stays on, so the free coordinate lands exactly on the grid as before. A snap
    point is exact already (the grid must not pull it off)."""
    if result.snap is not None or result.kind in (PERPENDICULAR, PARALLEL, DIAGONAL):
        return True
    if result.on_line or result.grid is not None:
        return True
    if not grid or grid <= 0:
        return False
    # a coordinate FreeCAD's rule (a fifth of the spacing) would still move: a fixed one
    # off the grid, or a free one that the screen reach left where the pointer is
    for value in result.point:
        off = abs(value - grid_line(value, grid))
        if 1e-6 < off < grid / 5.0 + px:
            return True
    return False


def typed_axis(kind, start, end, hv_deg):
    """ "Horizontal" / "Vertical" for a line drawn from `start` along a level (upright) guide
    whose end a value typed into FreeCAD's field placed (no click for it), when the line
    FreeCAD made runs within `hv_deg` of that axis; else None. Decided from the line itself,
    at the commit: the pointer's own record of the guide is lost when any pointer event
    comes after the typed value (the end is then off the pointer: _check_preview), which
    happened on GitHub's slower machine and left a typed vertical 12 0.03 mm off upright
    (sketch_qa_keys R2; fix-2)."""
    if kind not in (HORIZONTAL, VERTICAL) or start is None or end is None:
        return None
    v = sub(end, start)
    length = math.hypot(v[0], v[1])
    if length < 1e-9:
        return None
    off = abs(v[1] if kind == HORIZONTAL else v[0]) / length
    if math.degrees(math.asin(min(1.0, off))) > hv_deg:
        return None
    return "Horizontal" if kind == HORIZONTAL else "Vertical"


def pointer_angle(kind, angle, start, pointer, px):
    """True when `angle` (radians from the sketch's X axis), which FreeCAD gave a line drawn
    from `start` along a level (upright) guide, is only the pointer's pixel off that axis:
    within the angle 1.5 pixels (`px` mm each) make at the pointer's distance. FreeCAD
    takes its on-screen angle field as it stands when a typed length is accepted, and that
    angle is read off the pixel the pointer is on: 89.856 degrees instead of 90 on GitHub's
    screen (fix-2). An angle the person typed is further off and is kept."""
    if kind not in (HORIZONTAL, VERTICAL) or start is None or pointer is None or not px:
        return False
    d = dist(start, pointer)
    if d < 1e-9:
        return False
    axis = 0.0 if kind == HORIZONTAL else math.pi / 2
    off = abs(math.remainder(float(angle) - axis, math.pi))
    return off <= math.atan2(1.5 * px, d)


def exact_point(result, placed, px, start=None):
    """Where the point FreeCAD placed (`placed`, at most a pixel away from the guide)
    goes exactly, or None when FreeCAD put it somewhere else (a typed length, a point
    it snapped to instead). A free coordinate FreeCAD placed elsewhere (a typed length)
    is kept.
    `start`: the line's first point as it is now (default: as it was when inferred)."""
    tol = 1.5 * px
    start = start if start is not None else result.start
    if result.snap is not None:
        return result.point if dist(placed, result.point) <= tol else None
    if result.grid is not None:
        # a free point: only its coordinates on a grid line are made exact
        point = list(placed)
        for axis, value in result.grid:
            if abs(placed[axis] - value) > tol:
                return None
            point[axis] = value
        return tuple(point)
    if (
        result.on_line
        or result.on_curve is not None
        or (result.guides and result.direction is not None)
    ):
        return result.point if dist(placed, result.point) <= tol else None
    if result.guides or result.kind in (HORIZONTAL, VERTICAL):
        # a free coordinate within a pixel of the inferred one (the grid) takes its value
        point = [
            result.point[i] if abs(placed[i] - result.point[i]) <= tol else placed[i]
            for i in (0, 1)
        ]
        for axis, value in locked_values(result, start):
            if abs(placed[axis] - value) > tol:
                return None
            point[axis] = value
        if result.kind in (HORIZONTAL, VERTICAL) and dot(sub(placed, start), result.direction) <= 0:
            return None
        return tuple(point)
    if result.direction is not None and start is not None:
        d = result.direction
        v = sub(placed, start)
        if abs(v[0] * d[1] - v[1] * d[0]) > tol or dot(v, d) <= 0:
            return None
        return add(start, mul(d, dot(v, d)))
    return None


def right_angle_mark(corner, a, b, size):
    """The little square corner symbol for a right angle at `corner` between the unit
    directions a and b: three points of a polyline."""
    p1 = add(corner, mul(a, size))
    p2 = add(p1, mul(b, size))
    p3 = add(corner, mul(b, size))
    return [p1, p2, p3]


def parallel_mark(a, b, size):
    """Two short strokes beside the middle of the segment a-b (the parallel symbol)."""
    d = unit(sub(b, a))
    if d is None:
        return []
    n = (-d[1], d[0])
    mid = mul(add(a, b), 0.5)
    strokes = []
    for k in (1.0, 1.8):
        c = add(mid, mul(n, size * k))
        strokes.append([add(c, mul(d, -size * 0.6)), add(c, mul(d, size * 0.6))])
    return strokes


# The marks sit near the pointer's end: FreeCAD's length and angle boxes cover the
# middle of the line (above it and below it).
MARK_ALONG = 0.92


def level_mark(a, b, size):
    """Fission 180's level mark: a short horizontal stroke under the level line a-b, near
    its end b (shown while drawing; FreeCAD's own glyph takes over after the click)."""
    at = add(a, mul(sub(b, a), MARK_ALONG))
    c = (at[0], at[1] - size * 1.2)
    return [[(c[0] - size * 0.8, c[1]), (c[0] + size * 0.8, c[1])]]


def upright_mark(a, b, size):
    """Fission 180's upright mark: a short vertical stroke beside the upright line a-b,
    near its end b."""
    at = add(a, mul(sub(b, a), MARK_ALONG))
    c = (at[0] + size * 1.2, at[1])
    return [[(c[0], c[1] - size * 0.8), (c[0], c[1] + size * 0.8)]]


def tangent_mark(joint, tangent, away, size):
    """Fission 180's tangent mark while a tangent arc is dragged: a short stroke along the
    tangent, a little outside the joint (on the side away from the arc's centre)."""
    c = add(joint, mul(away, size * 1.2))
    return [[add(c, mul(tangent, -size * 0.8)), add(c, mul(tangent, size * 0.8))]]


# -- snap glyphs (Fission 180's own pictograms, Fusion's look is not documented: the
# midpoint triangle is Fusion's, sourced; the rest are Fission 180's) ---------------------
def _closed(points):
    return list(points) + [points[0]]


def end_mark(p, size):
    """A small square round an end point (end / coincident)."""
    s = size * 0.7
    return [
        _closed(
            [(p[0] - s, p[1] - s), (p[0] + s, p[1] - s), (p[0] + s, p[1] + s), (p[0] - s, p[1] + s)]
        )
    ]


def mid_mark(p, size):
    """A small triangle round a middle point (Fusion's midpoint glyph)."""
    s = size
    return [_closed([(p[0] - s, p[1] - 0.6 * s), (p[0] + s, p[1] - 0.6 * s), (p[0], p[1] + s)])]


def centre_mark(p, size, n=16):
    """A small circle with a dot in it (a centre)."""
    r = size * 0.9
    ring = [
        (p[0] + r * math.cos(2 * math.pi * k / n), p[1] + r * math.sin(2 * math.pi * k / n))
        for k in range(n + 1)
    ]
    d = size * 0.15
    dot = _closed(
        [(p[0] - d, p[1] - d), (p[0] + d, p[1] - d), (p[0] + d, p[1] + d), (p[0] - d, p[1] + d)]
    )
    return [ring, dot]


def quadrant_mark(p, size):
    """A small diamond round a quadrant point (0 / 90 / 180 / 270 degrees on a circle)."""
    s = size
    return [_closed([(p[0] + s, p[1]), (p[0], p[1] + s), (p[0] - s, p[1]), (p[0], p[1] - s)])]


def crossing_mark(p, size):
    """A small X on a crossing of two curves."""
    s = size * 0.8
    return [
        [(p[0] - s, p[1] - s), (p[0] + s, p[1] + s)],
        [(p[0] - s, p[1] + s), (p[0] + s, p[1] - s)],
    ]


GLYPHS = {
    END: end_mark,
    MIDDLE: mid_mark,
    CENTRE: centre_mark,
    QUADRANT: quadrant_mark,
    CROSSING: crossing_mark,
}


def snap_mark(snap, size):
    """The glyph (polylines) of a snap point."""
    draw = GLYPHS.get(snap.kind)
    return draw(snap.point, size) if draw is not None else []


# stroke digits for the angle label (a seven-segment look): segments of a unit cell
# (0..1 wide, 0..2 high), a = top, b = top right, c = bottom right, d = bottom,
# e = bottom left, f = top left, g = middle
_SEGMENTS = {
    "a": ((0, 2), (1, 2)),
    "b": ((1, 2), (1, 1)),
    "c": ((1, 1), (1, 0)),
    "d": ((1, 0), (0, 0)),
    "e": ((0, 0), (0, 1)),
    "f": ((0, 1), (0, 2)),
    "g": ((0, 1), (1, 1)),
}
_DIGITS = {
    "0": "abcdef",
    "1": "bc",
    "2": "abged",
    "3": "abgcd",
    "4": "fgbc",
    "5": "afgcd",
    "6": "afgedc",
    "7": "abc",
    "8": "abcdefg",
    "9": "abcdfg",
}


def digit_strokes(text, at, size):
    """Polylines writing the digits of `text`, the bottom left of the first at `at`, each
    digit `size` wide and twice as high."""
    out = []
    x = at[0]
    for ch in text:
        for seg in _DIGITS.get(ch, ""):
            (x0, y0), (x1, y1) = _SEGMENTS[seg]
            out.append([(x + x0 * size, at[1] + y0 * size), (x + x1 * size, at[1] + y1 * size)])
        x += size * 1.6
    return out


def diagonal_mark(start, end, size):
    """Fission 180's 45 degree glyph while a line snaps to 45 / 135 / 225 / 315 degrees: a
    small arc at the line's start from the level direction round to the line, and "45"
    beside it."""
    d = unit(sub(end, start))
    if d is None:
        return []
    r = size * 4.0
    level = 0.0 if d[0] >= 0 else math.pi
    ang = math.atan2(d[1], d[0])
    turn = ang - level
    while turn > math.pi:
        turn -= 2 * math.pi
    while turn < -math.pi:
        turn += 2 * math.pi
    n = 8
    arc = [
        (
            start[0] + r * math.cos(level + turn * k / n),
            start[1] + r * math.sin(level + turn * k / n),
        )
        for k in range(n + 1)
    ]
    mid = level + turn / 2.0
    label = (
        start[0] + (r + size * 2.2) * math.cos(mid),
        start[1] + (r + size * 2.2) * math.sin(mid),
    )
    h = size * 0.8
    return [arc] + digit_strokes("45", (label[0] - h * 1.3, label[1] - h), h)


# -- the other tools' previews --------------------------------------------------------
def preview_anchor(kind, polylines):
    """The point the direction of the shape's next point starts from, read from
    FreeCAD's preview (its edit curve, split into polylines), or None. A line: its first
    point; a slot: the centre of its first arc (a half circle: the middle of the chord
    between the arc's ends). Other shapes have no direction."""
    if kind == "line":
        if len(polylines) == 1 and len(polylines[0]) == 2:
            return polylines[0][0]
        return None
    if kind == "slot":
        if len(polylines) >= 3 and len(polylines[0]) >= 3:
            arc = polylines[0]
            return mul(add(arc[0], arc[-1]), 0.5)
        return None
    return None


def preview_kind(polylines):
    """The shape a preview (FreeCAD's edit curve as polylines) belongs to, as far as it
    can be told from its parts: "line", "circle" (a circle, or the first step of an arc
    or three-point circle), "rect" (four sides), "polygon", "slot" (two arcs, two
    sides), "arc" (an arc and two radius lines), "arc3" (a circle and a line), or
    None for no preview."""
    if not polylines:
        return None
    sizes = [len(p) for p in polylines]
    curved = sum(1 for n in sizes if n > 2)
    straight = len(sizes) - curved
    if len(sizes) == 1:
        return "line" if sizes[0] == 2 else "circle"
    if curved == 0:
        return "rect" if straight == 4 else "polygon"
    if curved == 2 and straight == 2:
        return "slot"
    if curved == 1 and straight == 2:
        return "arc"
    if curved == 1 and straight == 1:
        return "arc3"
    return None


# which previews a tool of each kind can show (the arc tools start with a circle, a
# four-sided polygon looks like a rectangle)
PREVIEWS = {
    "line": ("line",),
    "rect": ("rect",),
    "rect_center": ("rect",),
    "circle": ("circle",),
    "circle3": ("circle",),
    "arc": ("circle", "arc"),
    "arc3": ("circle", "arc3", "arc"),
    "slot": ("slot",),
    "polygon": ("polygon", "rect"),
}


def tool_kind(recorded, polylines):
    """The kind of shape being drawn: the tool Fission 180 last ran (`recorded`, a kind or
    None), unless FreeCAD's preview shows another shape (a tool started another way,
    FreeCAD's own toolbar): then what the preview shows. No preview: the record."""
    if recorded is None:
        return None
    if recorded in ("spline", "point"):
        # a spline's preview (a curve through the points) looks like anything; a point
        # has none
        return recorded
    shown = preview_kind(polylines)
    if shown is None or shown in PREVIEWS.get(recorded, ()):
        return recorded
    return shown


def preview_pointer(kind, polylines, near):
    """The point of FreeCAD's preview that follows the pointer (the line's end, a slot's
    second centre, otherwise the preview vertex nearest to `near`), or None. A typed
    value puts it elsewhere: then the guide is not shown and nothing is added."""
    if not polylines:
        return None
    if kind == "line":
        return polylines[0][1] if len(polylines[0]) == 2 else None
    if kind == "slot":
        if len(polylines) >= 3 and len(polylines[1]) >= 3:
            arc = polylines[1]
            return mul(add(arc[0], arc[-1]), 0.5)
        return None
    best = None
    for poly in polylines:
        for p in poly:
            d = dist(p, near)
            if best is None or d < best[0]:
                best = (d, p)
    return best[1] if best else None


# -- the tangent arc (Fusion's Line tool: press on the last point and drag) -----------
class Arc:
    """An arc of a circle: centre, radius, counterclockwise from angle a1 to a2 (as
    FreeCAD's Part.ArcOfCircle), `joint_pos` the end (1 = start, 2 = end) that joins the
    previous curve, `free_pos` the other one (where the pointer is)."""

    def __init__(self, centre, radius, a1, a2, joint_pos):
        self.centre = centre
        self.radius = radius
        self.a1 = a1
        self.a2 = a2
        self.joint_pos = joint_pos
        self.free_pos = 2 if joint_pos == 1 else 1

    def point(self, angle):
        return (
            self.centre[0] + self.radius * math.cos(angle),
            self.centre[1] + self.radius * math.sin(angle),
        )

    def points(self, n=48):
        """A polyline along the arc (for the preview)."""
        step = (self.a2 - self.a1) / n
        return [self.point(self.a1 + i * step) for i in range(n + 1)]

    def __repr__(self):
        return "Arc(%r, %r, %r, %r, joint=%r)" % (  # no-tr
            self.centre,
            self.radius,
            self.a1,
            self.a2,
            self.joint_pos,
        )


def tangent_arc(start, tangent, point, min_len, straight_deg=1.0):
    """The arc that leaves `start` in the direction `tangent` (unit) and ends at `point`,
    or None when the point is too close (min_len) or straight ahead/behind (within
    straight_deg: that is a line, not an arc). The arc's centre lies on the normal at
    the start; the pointer's side picks the side, so moving across the tangent flips
    the arc (Fusion)."""
    d = sub(point, start)
    if length(d) < min_len:
        return None
    n = (-tangent[1], tangent[0])  # the left normal
    dn = dot(d, n)
    if abs(dn) <= length(d) * math.sin(math.radians(straight_deg)):
        return None
    k = dot(d, d) / (2.0 * dn)  # signed: + = centre on the left = turning left (ccw)
    centre = add(start, mul(n, k))
    radius = abs(k)
    a_start = math.atan2(start[1] - centre[1], start[0] - centre[0])
    a_point = math.atan2(point[1] - centre[1], point[0] - centre[0])
    if k > 0:
        # counterclockwise from the start to the point: the joint is the arc's start
        a1, a2 = a_start, a_point
        joint = 1
    else:
        # clockwise from the start: as a counterclockwise arc it runs point -> start
        a1, a2 = a_point, a_start
        joint = 2
    while a2 <= a1:
        a2 += 2 * math.pi
    return Arc(centre, radius, a1, a2, joint)


def chain_tangent(start, curves, eps):
    """The direction a chain of curves leaves `start` in, and the curve's end there:
    (unit tangent, (geo, pos)), or None when no curve ends at `start`. `curves` newest
    first: ("line", geo, a, b) or ("arc", geo, centre, start point, end point) with
    FreeCAD's counterclockwise arcs. A line's far end tells its direction; an arc's
    tangent at its end follows the arc round."""
    for curve in curves:
        if curve[0] == "line":
            _, geo, a, b = curve
            for here, far, pos in ((b, a, 2), (a, b, 1)):
                if dist(here, start) <= eps:
                    t = unit(sub(here, far))
                    if t is not None:
                        return t, (geo, pos)
        elif curve[0] == "arc":
            _, geo, centre, sp, ep = curve
            for here, pos, sign in ((ep, 2, 1.0), (sp, 1, -1.0)):
                if dist(here, start) <= eps:
                    radial = sub(here, centre)
                    t = unit((-radial[1] * sign, radial[0] * sign))
                    if t is not None:
                        return t, (geo, pos)
    return None


def nearest_within(pointer, points, reach):
    """Index of the point of `points` ((x, y), or None for one that is not on show)
    nearest `pointer` and no further than `reach` from it, or None (a click at the centre
    of a round model edge: sketch_reference.round_centre_under)."""
    best = None
    for i, p in enumerate(points):
        if p is None:
            continue
        d = dist(p, pointer)
        if d <= reach and (best is None or d < best[0]):
            best = (d, i)
    return best[1] if best is not None else None
