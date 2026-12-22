# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of Fusion's 3D Sketch (no FreeCAD, no Qt: unit tested).

Fusion (Autodesk help "Create a 3D sketch"; Autodesk tech tip "Allow 3D sketching of lines
and splines"; Fusion forum): with 3D Sketch checked in the Sketch Palette, lines and
splines can have points off the sketch plane. A manipulator (three small planes and the
axes) shows where the next point is drawn: on the active plane through the last point
placed (the sketch's own plane to begin with); a click on one of its planes makes that
plane the active one. A point placed on geometry of the design (a corner of a body)
lands there. A point already drawn can be moved in 3D with the arrows of a triad.

Coordinates are the sketch's own (x, y on its plane, z along its normal): planes
"XY" (the sketch plane), "YZ" and "ZX". Points are (x, y, z) tuples.
"""

import math

PLANES = ("XY", "YZ", "ZX")
NORMALS = {"XY": (0.0, 0.0, 1.0), "YZ": (1.0, 0.0, 0.0), "ZX": (0.0, 1.0, 0.0)}
# the two in-plane axes of each plane (for the grid and the manipulator's squares)
AXES = {
    "XY": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "YZ": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    "ZX": ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
}
AXIS_DIRECTIONS = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
EPS = 1e-12


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def length(a):
    return math.sqrt(dot(a, a))


EDGE_ON = 0.05  # a plane seen under less than 3 degrees: nothing can be aimed at on it


def edge_on(direction, plane):
    """True when the ray runs along the plane, or all but."""
    return abs(dot(direction, NORMALS[plane])) <= EDGE_ON * length(direction)


def ray_plane(origin, direction, point, plane):
    """Where the ray (origin, direction) meets the plane `plane` through `point`, or None
    when the ray runs along it (the meeting place flies about: a VR laser in the plane put a point
    where the hand was, 2026-12-22)."""
    n = NORMALS[plane]
    den = dot(direction, n)
    if edge_on(direction, plane):
        return None
    t = dot(sub(point, origin), n) / den
    return add(origin, mul(direction, t))


def grid_snap(point, anchor, plane, grid):
    """The point's in-plane coordinates moved onto the grid lines (the grid runs through
    the sketch origin, as the sketch's own grid) when within a fifth of the spacing, as
    FreeCAD's sketch snaps (sketch_infer_core.grid_snap); the plane's offset is kept."""
    if not grid or grid <= 0:
        return point
    out = point
    for axis in AXES[plane]:
        value = dot(point, axis)
        nearest = round(value / grid) * grid
        if abs(value - nearest) < grid / 5.0:
            out = add(out, mul(axis, nearest - value))
    return out


def closest_on_axis(ray_origin, ray_dir, axis_point, axis_dir):
    """How far along the axis (from axis_point, in units of axis_dir) the point of the
    axis nearest to the ray lies (the drag of a triad arrow), or None when they run
    side by side."""
    w0 = sub(axis_point, ray_origin)
    a = dot(axis_dir, axis_dir)
    b = dot(axis_dir, ray_dir)
    c = dot(ray_dir, ray_dir)
    d = dot(axis_dir, w0)
    e = dot(ray_dir, w0)
    den = a * c - b * b
    if abs(den) <= 1e-12 * max(1.0, a * c):
        return None
    return (b * e - c * d) / den


# -- a turned drawing plane (Fusion's manipulator has handles that turn it) ----------------------
# frame: where the sketch's X, Y and Z axes point after the turn, three unit vectors; None:
# straight. Everything is worked out in the straight planes: a point or direction is taken into
# the frame (into_frame), and the answer back out (out_of_frame).
TURN_STEP = math.radians(5.0)
HANDLE_AT = 1.75  # how far out the handles lie, in manipulator sizes (clear of the squares)


def out_of_frame(v, frame):
    if frame is None:
        return v
    return add(add(mul(frame[0], v[0]), mul(frame[1], v[1])), mul(frame[2], v[2]))


def into_frame(v, frame):
    return v if frame is None else (dot(v, frame[0]), dot(v, frame[1]), dot(v, frame[2]))


def turned(v, axis, angle):
    """`v` turned by `angle` (radians) about the unit vector `axis` through the origin."""
    c, s = math.cos(angle), math.sin(angle)
    along = mul(axis, dot(axis, v) * (1.0 - c))
    return add(add(mul(v, c), mul(cross(axis, v), s)), along)


def turn_frame(frame, name, angle):
    """The frame turned about its own axis `name` ("X", "Y", "Z"); None when it is straight."""
    start = frame or tuple(AXIS_DIRECTIONS[k] for k in "XYZ")
    axis = start["XYZ".index(name)]
    out = tuple(unit(turned(v, axis, angle)) for v in start)
    straight = all(length(sub(v, AXIS_DIRECTIONS[k])) < 1e-9 for v, k in zip(out, "XYZ"))
    return None if straight else out


def turn_handle(anchor, size, name, frame=None, steps=12):
    """The arc of the handle that turns about axis `name`: points between the two other axes,
    its middle (the ball to drag) the one in the middle."""
    i = "XYZ".index(name)
    u, v = (tuple(AXIS_DIRECTIONS[k] for k in "XYZ")[(i + n) % 3] for n in (1, 2))
    out = []
    for k in range(steps + 1):
        a = math.radians(25.0 + 40.0 * k / steps)
        at = add(mul(u, math.cos(a)), mul(v, math.sin(a)))
        out.append(add(anchor, out_of_frame(mul(at, size * HANDLE_AT), frame)))
    return out


def angle_about(ray_origin, ray_dir, anchor, name, frame):
    """The pointer's angle about the frame's axis `name` through `anchor`, or None when the ray
    runs along the plane it turns in."""
    plane = {"X": "YZ", "Y": "ZX", "Z": "XY"}[name]
    origin = into_frame(sub(ray_origin, anchor), frame)
    hit = ray_plane(origin, into_frame(ray_dir, frame), (0.0, 0.0, 0.0), plane)
    if hit is None:
        return None
    u, v = AXES[plane]
    return math.atan2(dot(hit, v), dot(hit, u))


def squares(anchor, size):
    """{plane: four corners} of the manipulator's small plane squares at the anchor: each
    in its plane's first quadrant, from a fifth of `size` to `size`."""
    out = {}
    lo, hi = size * 0.2, size
    for plane in PLANES:
        u, v = AXES[plane]
        out[plane] = [
            add(anchor, add(mul(u, a), mul(v, b)))
            for a, b in ((lo, lo), (hi, lo), (hi, hi), (lo, hi))
        ]
    return out


def point_in_polygon(x, y, poly):
    """Even-odd test of a screen point in a polygon [(x, y)]."""
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            cross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < cross:
                inside = not inside
    return inside


def segment_distance(p, a, b):
    """Screen distance from p to the segment a-b ((x, y) tuples)."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    den = dx * dx + dy * dy
    if den <= EPS:
        return math.hypot(p[0] - ax, p[1] - ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / den))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def segment_nearest(p, a, b):
    """(screen distance, t) from p to the segment a-b ((x, y) tuples): t in 0..1 along it."""
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    den = dx * dx + dy * dy
    if den <= EPS:
        return math.hypot(p[0] - ax, p[1] - ay), 0.0
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / den))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy)), t


def polyline_nearest(p, poly, screen):
    """(screen distance, 3D point) of the polyline `poly` (3D points) nearest to screen
    point p, its points seen at `screen` ((x, y) each): the 3D point where the pointer is
    over it, or None for fewer than two points."""
    best = None
    for i in range(len(poly) - 1):
        d, t = segment_nearest(p, screen[i], screen[i + 1])
        if best is None or d < best[0]:
            best = (d, add(poly[i], mul(sub(poly[i + 1], poly[i]), t)))
    return best


def next_plane(plane):
    """The plane after `plane` (a key cycles them)."""
    return PLANES[(PLANES.index(plane) + 1) % len(PLANES)]


def on_sketch_plane(points, tol=1e-9):
    """True when every point lies on the sketch's own plane (z = 0)."""
    return all(abs(p[2]) <= tol for p in points)


# -- the stored curves ---------------------------------------------------------------------
def pairs(flat):
    """[(a, b)] from a flat list [a0, b0, a1, b1, ...] (the stored lines)."""
    return [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)]


CLOSED_MARK = "o:"  # a stored spline or arc that closes on itself (smooth all round)


def parse_spline(text):
    """[indices] of a stored spline ("0,3,4"; "o:0,3,4,5" for one that closes on itself) or
    arc ("0,1,2": from 0 through 1 to 2; "o:0,1,2": the whole circle through the three)."""
    if text.startswith(CLOSED_MARK):
        text = text[len(CLOSED_MARK) :]
    return [int(p) for p in text.split(",") if p.strip() != ""]


def is_closed(text):
    """True for a stored spline or arc that closes on itself (CLOSED_MARK)."""
    return text.startswith(CLOSED_MARK)


def curve_text(indices, closed=False):
    """The stored text of a spline or an arc through point numbers `indices`."""
    return (CLOSED_MARK if closed else "") + ",".join(str(int(i)) for i in indices)


def renumber(text, old_to_new):
    """A stored spline or arc with its point numbers changed (old_to_new: {old: new})."""
    return curve_text([old_to_new[i] for i in parse_spline(text)], is_closed(text))


def join_index(points, point, tol=1e-9):
    """The index of a stored point at `point`, or None (a new line starting where another
    ends shares its point, so moving it moves both)."""
    for i, q in enumerate(points):
        if length(sub(q, point)) <= tol:
            return i
    return None


def without(count, lines, splines, arcs=(), lone=(), drop=(), keep=()):
    """The stored 3D curves after some are deleted: the one rule for every delete (a picked
    3D line, spline or point; one of the kept curves of sketch_curve_picks).

    count: how many points are stored; lines: the flat stored list [a0, b0, a1, b1, ...];
    splines / arcs: the stored texts ("0,3,4"; CLOSED_MARK kept); lone: the points that stand
    alone; keep: points kept though no curve goes through them (a spline's tangent handles);
    drop: [(kind, number)] to delete, kind "line" (0 = the first pair), "spline",
    "arc" or "point" (a point that stands alone, by its place in `lone`).
    Returns (kept, lines, splines, arcs, lone): kept[i] is the new number of old point i
    (None: dropped, nothing uses it any more), the rest renumbered."""
    drop = set(drop)
    old_lines = pairs(list(lines))
    left_lines = [ab for k, ab in enumerate(old_lines) if ("line", k) not in drop]
    left_splines = [s for k, s in enumerate(splines) if ("spline", k) not in drop]
    left_arcs = [s for k, s in enumerate(arcs) if ("arc", k) not in drop]
    left_lone = [i for k, i in enumerate(lone) if ("point", k) not in drop]
    used = set(i for ab in left_lines for i in ab)
    for text in left_splines + left_arcs:
        used.update(parse_spline(text))
    used.update(left_lone)
    used.update(keep)
    kept, n = [], 0
    for i in range(count):
        if i in used:
            kept.append(n)
            n += 1
        else:
            kept.append(None)
    mapping = {i: k for i, k in enumerate(kept) if k is not None}

    def text(t):
        return curve_text([mapping[i] for i in parse_spline(t) if i in mapping], is_closed(t))

    new_lines = []
    for a, b in left_lines:
        if a in mapping and b in mapping:
            new_lines += [mapping[a], mapping[b]]
    return (
        kept,
        new_lines,
        [text(s) for s in left_splines],
        [text(s) for s in left_arcs],
        [mapping[i] for i in left_lone if i in mapping],
    )


def without_curves(count, lines, splines, drop_lines=(), drop_splines=(), drop_point=None):
    """The stored curves after some are deleted (Fusion: a picked 3D line or spline goes with
    Delete; a picked 3D point goes with every curve through it).

    count: how many points are stored; lines: the flat stored list [a0, b0, a1, b1, ...];
    splines: the stored texts ("0,3,4"); drop_lines / drop_splines: the numbers of the lines
    (0 = the first pair) and splines to delete; drop_point: a point whose curves all go.
    Returns (kept, lines, splines): kept[i] is the new number of old point i (None: dropped,
    no curve uses it any more), the lines and splines renumbered (without)."""
    drop = [("line", k) for k in drop_lines] + [("spline", k) for k in drop_splines]
    if drop_point is not None:
        drop += [("line", k) for k, ab in enumerate(pairs(list(lines))) if drop_point in ab]
        drop += [("spline", k) for k, s in enumerate(splines) if drop_point in parse_spline(s)]
    kept, new_lines, new_splines, _arcs, _lone = without(count, lines, splines, drop=drop)
    return kept, new_lines, new_splines


# -- Include 3D Geometry (sketch_include3d.py) -----------------------------------------------
PLANE_TOL = 1e-6  # mm: model geometry this close to the sketch plane lies in it
# an included edge's start, end, middle, centre, and a circle's (or an arc's) quadrants
SPOTS = ("s", "e", "m", "c", "q0", "q1", "q2", "q3")
INCLUDE_PREFIX = "i:"


def leaves_plane(points, tol=PLANE_TOL):
    """True when some of the points (sketch coordinates) lie off the sketch plane: Include 3D
    Geometry keeps such an element at its place in space; one that lies in the plane comes
    in as the sketch's own reference curves. None for no points (nothing to judge)."""
    points = list(points)
    if not points:
        return None
    return not on_sketch_plane(points, tol)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    n = length(a)
    return mul(a, 1.0 / n) if n > EPS else None


def quadrants(centre, radius, axis, x=(1.0, 0.0, 0.0), y=(0.0, 1.0, 0.0), z=(0.0, 0.0, 1.0)):
    """[(spot, point)] of a circle's four quadrants ("q0" to "q3", a quarter turn apart),
    as Fusion's sketch shows them: the first along the sketch's X laid onto the circle's
    plane (its Y, then its Z, when X runs along the circle's axis), the next a quarter turn
    on about the axis turned toward the sketch's Z (X, Y: a circle standing on edge). x, y,
    z: the sketch's axes in the circle's coordinates."""
    n = unit(axis)
    if n is None or radius <= EPS:
        return []
    for ref in (z, x, y):
        side = dot(n, ref)
        if abs(side) > 1e-9:
            if side < 0:
                n = mul(n, -1.0)
            break
    u = None
    for ref in (x, y, z):
        flat = sub(ref, mul(n, dot(ref, n)))
        if length(flat) > 1e-6:
            u = unit(flat)
            break
    if u is None:
        return []
    v = cross(n, u)
    dirs = (u, v, mul(u, -1.0), mul(v, -1.0))
    return [("q%d" % i, add(centre, mul(d, radius))) for i, d in enumerate(dirs)]


def edge_spots(start, end, middle=None, centre=None, tol=1e-9, quadrants=()):
    """[(spot, point)] where a 3D point snaps on an included edge: its ends ("s", "e"; a
    closed curve has one), its middle ("m", an open edge), its centre ("c", a circle or
    an arc) and the quadrants given (quadrants(): those that lie on it)."""
    closed = length(sub(end, start)) <= tol
    out = [("s", tuple(start))]
    if not closed:
        out.append(("e", tuple(end)))
        if middle is not None:
            out.append(("m", tuple(middle)))
    if centre is not None:
        out.append(("c", tuple(centre)))
    out += [(spot, tuple(p)) for spot, p in quadrants]
    return out


def include_tie(name, link, piece, spot, source=""):
    """The stored tie of a 3D point to a point of included geometry:
    "i:<object>:<link>:<piece>:<spot>:<source>": the Included Curves object, the number of
    the picked element in it, the edge of that element (a face has several), which point of
    the edge (SPOTS), and the name of the object the element is on (a check: a tie whose
    element was taken away is not read as another one's)."""
    return "%s%s:%d:%d:%s:%s" % (INCLUDE_PREFIX, name, int(link), int(piece), spot, source)


def parse_include_tie(tie):
    """(object name, link, piece, spot, source) of an include tie, or None."""
    if not tie or not tie.startswith(INCLUDE_PREFIX):
        return None
    parts = tie[len(INCLUDE_PREFIX) :].split(":")
    if len(parts) != 5 or not parts[0] or parts[3] not in SPOTS:
        return None
    try:
        link, piece = int(parts[1]), int(parts[2])
    except ValueError:
        return None
    if link < 0 or piece < 0:
        return None
    return parts[0], link, piece, parts[3], parts[4]


def is_include_tie(tie):
    return parse_include_tie(tie) is not None
