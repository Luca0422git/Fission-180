# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a point inside a solid? The answer of Shape.isInside, quicker on a part with many faces.

Shape.isInside prepares every face of the solid anew for each point: 0.11 s a point on a bar
with 40 ribs (206 faces). An extrude asks for dozens of points (which bodies it reaches, whether
it only touches them), so one more rib took 0.1 s at the start of a design and 7 s after forty.
Here only the few faces near the point, or in the way of a line from it, are looked at, with
their boxes and outlines kept for the last few shapes: about 0.001 s.

It answers only what it is sure of, else the kernel is asked:
* the point lies on no face, or clearly on one (its place and four around it are in the face);
* a line from the point runs through flat and cylindrical faces only, meets each clear of its
  edges, and two ways of reading it agree: how often it crosses the skin (odd: inside), and
  whether the first face it meets is left or entered there.
Needs FreeCAD; no Qt.
"""

import math

MANY = 40  # faces: from here on the kernel's own test takes longer than this one
NEAR = 1e-4  # mm: nearer to a face than this, the point must be clearly on it
SURE = 1e-6  # mm: a line passing a corner nearer than this is not counted on
TURN = 2 * math.pi
CLEAR = 1e-3  # mm: a crossing nearer to the face's edge than this is not counted on
DIRECTIONS = ((0.5231, 0.3187, 0.7904), (-0.6377, 0.7219, -0.2690), (0.1873, -0.8351, 0.5172))
ANALYTIC = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")
_KEEP = 4
_READ = []  # [_Skin], newest last


class _Skin:
    """The faces of one shape: their boxes, and the surface of those looked at."""

    def __init__(self, shape):
        from .shape_checks import face_boxes

        self.shape = shape
        self.key = shape.hashCode()
        self.closed = bool(shape.Solids) and shape.countElement("Face") == sum(
            s.countElement("Face") for s in shape.Solids
        )
        self.faces = [
            (face, (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax))
            for face, b in face_boxes(shape)
        ]
        self.surfaces = {}
        self.trims = {}  # {face number: what tells which part of the surface it is}

    def surface(self, i):
        if i not in self.surfaces:
            surface = self.faces[i][0].Surface
            self.surfaces[i] = (type(surface).__name__, surface)
        return self.surfaces[i]


def _skin(shape):
    key = shape.hashCode()
    for skin in _READ:
        if skin.key == key and skin.shape.isSame(shape):
            return skin
    skin = _Skin(shape)
    _READ.append(skin)
    del _READ[:-_KEEP]
    return skin


def inside(shape, point, tol, on, count=None):
    """shape.isInside(point, tol, on); count(): called before each question to the kernel."""
    try:
        if shape.countElement("Face") >= MANY:
            told = state(shape, point, tol)
            if told is not None:
                return told == "in" or (on and told == "on")
    except Exception:
        pass
    if count is not None:
        count()
    return shape.isInside(point, tol, on)


def state(shape, point, tol=1e-7):
    """ "in", "on" (within tol of the skin) or "out"; None when it cannot be told for sure."""
    skin = _skin(shape)
    if not skin.closed or tol > NEAR:
        return None
    near = _near(skin, point, tol)
    if near != "off":
        return near
    for direction in DIRECTIONS:
        told = _along(skin, point, direction)
        if told is not None:
            return told
    return None


def _near(skin, point, tol):
    """ "on" a face, "off" them all, None when it is not clear."""
    x, y, z = point.x, point.y, point.z
    for i, (_face, (x0, y0, z0, x1, y1, z1)) in enumerate(skin.faces):
        if (
            x < x0 - NEAR
            or x > x1 + NEAR
            or y < y0 - NEAR
            or y > y1 + NEAR
            or z < z0 - NEAR
            or z > z1 + NEAR
        ):
            continue
        kind, surface = skin.surface(i)
        if kind not in ANALYTIC:
            return None
        away = (surface.value(*surface.parameter(point)) - point).Length
        if away > NEAR:
            continue
        held = _held(skin, i, point)
        if held is None:
            return None
        if held:
            return "on" if away < tol * 0.1 else None
    return "off"


def _held(skin, i, point):
    """Face i holds this point of its surface and those CLEAR around it: True; none of them:
    False; some, or not told: None."""
    trim = skin.trims.get(i)
    if trim is None:
        kind, surface = skin.surface(i)
        make = {"Plane": _Outline, "Cylinder": _Band}.get(kind)
        try:
            trim = make(skin.faces[i][0], surface) if make else _Unknown()
        except Exception:
            trim = _Unknown()
        skin.trims[i] = trim
    return trim.holds(point)


class _Unknown:
    def holds(self, point):
        return None


def _asked(face, surface, point, across):
    """The kernel's word on the place and four around it (4 to 35 ms on a design's flat
    faces, whose edges it lays out anew each time: only for the outlines not read here)."""
    u, v = surface.parameter(point)
    a = face.ParameterRange[0]
    if type(surface).__name__ == "Cylinder":  # (the face may use another turn)
        u = a + (u - a) % TURN
        if TURN - (u - a) < 2 * across:
            return None
    around = ((0, 0), (across, 0), (-across, 0), (0, CLEAR), (0, -CLEAR))
    held = sum(1 for du, dv in around if face.isPartOfDomain(u + du, v + dv))
    return True if held == len(around) else (False if not held else None)


class _Band:
    """A cylinder's face: a plain piece of it (two circles, two lines) is told by its range."""

    def __init__(self, face, surface):
        self.face, self.surface = face, surface
        self.across = CLEAR / surface.Radius
        kinds = [type(e.Curve).__name__ for e in face.Edges]
        self.plain = (
            len(face.Wires) == 1
            and set(kinds) == {"Line", "Circle"}
            and kinds.count("Circle") == 2
            and len(kinds) <= 4
        )
        self.range = face.ParameterRange

    def holds(self, point):
        if not self.plain:
            return _asked(self.face, self.surface, point, self.across)
        u0, u1, v0, v1 = self.range
        u, v = self.surface.parameter(point)
        height = min(v - v0, v1 - v)
        if abs(height) < CLEAR:
            return None
        if height < 0:
            return False
        if u1 - u0 > TURN - 1e-9:
            return True
        round_ = (u - u0) % TURN
        if min(round_, TURN - round_, abs(round_ - (u1 - u0))) < self.across:
            return None
        return round_ < u1 - u0


class _Outline:
    """A flat face's edges in its plane, when all are lines and circles."""

    AHEAD = (0.8191520443, 0.5735764364)  # (a slanted way: rarely through a corner)

    def __init__(self, face, surface):
        self.face, self.surface = face, surface
        self.origin = surface.value(0, 0)
        self.u = surface.value(1, 0) - self.origin
        self.v = surface.value(0, 1) - self.origin
        self.lines, self.arcs = [], []
        for edge in face.Edges:
            kind = type(edge.Curve).__name__
            a, b = edge.ParameterRange
            start, end = self._flat(edge.valueAt(a)), self._flat(edge.valueAt(b))
            if kind == "Line":
                self.lines.append(start + end)
            elif kind == "Circle":
                centre = self._flat(edge.Curve.Center)
                first, middle, last = (
                    math.atan2(q[1] - centre[1], q[0] - centre[0])
                    for q in (start, self._flat(edge.valueAt((a + b) / 2)), end)
                )
                if (middle - first) % TURN > b - a:  # (it runs clockwise here)
                    first = last
                self.arcs.append(centre + (edge.Curve.Radius, first, b - a))
            else:
                self.lines = None
                return

    def _flat(self, point):
        q = point - self.origin
        return (q.dot(self.u), q.dot(self.v))

    def holds(self, point):
        if self.lines is None:
            return _asked(self.face, self.surface, point, CLEAR)
        x, y = self._flat(point)
        cx, cy = self.AHEAD
        crossed = 0
        for ax, ay, bx, by in self.lines:
            ax, ay, bx, by = ax - x, ay - y, bx - x, by - y
            sa, sb = cx * ay - cy * ax, cx * by - cy * bx  # (left or right of the way)
            wx, wy = bx - ax, by - ay
            long_ = wx * wx + wy * wy
            t = min(1.0, max(0.0, -(ax * wx + ay * wy) / long_)) if long_ else 0.0
            if (ax + wx * t) ** 2 + (ay + wy * t) ** 2 < CLEAR**2:
                return None
            if (abs(sa) < SURE and ax * cx + ay * cy > 0) or (
                abs(sb) < SURE and bx * cx + by * cy > 0
            ):
                return None
            if (sa > 0) != (sb > 0) and (ax * wy - ay * wx) / (cx * wy - cy * wx) > 0:
                crossed += 1
        for mx, my, radius, first, sweep in self.arcs:
            mx, my = x - mx, y - my
            far = math.hypot(mx, my)
            if abs(far - radius) < CLEAR and (
                far < CLEAR
                or _within(math.atan2(my, mx), first, sweep, CLEAR / radius) is not False
            ):
                return None
            along = mx * cx + my * cy
            root = along * along - (far * far - radius * radius)
            if abs(root) < SURE * max(1.0, radius):
                return None
            if root < 0:
                continue
            for t in (-along - math.sqrt(root), -along + math.sqrt(root)):
                if t <= 0:
                    continue
                on = _within(math.atan2(my + cy * t, mx + cx * t), first, sweep, SURE / radius)
                if on is None:
                    return None
                crossed += on
        return crossed % 2 == 1


def _within(angle, first, sweep, near):
    """The angle lies in the arc: True, False; None within `near` of its ends."""
    if sweep > TURN - 1e-9:
        return True
    at = (angle - first) % TURN
    if min(at, TURN - at, abs(at - sweep)) < near:
        return None
    return at < sweep


def _along(skin, p, d):
    """ "in" or "out" by a line from p, None when a face in its way does not say clearly."""
    x, y, z = p.x, p.y, p.z
    dx, dy, dz = d
    crossings = []
    for i, (face, box) in enumerate(skin.faces):
        low, high = 0.0, 1e99
        for at, way, lo, hi in (
            (x, dx, box[0], box[3]),
            (y, dy, box[1], box[4]),
            (z, dz, box[2], box[5]),
        ):
            t0, t1 = (lo - CLEAR - at) / way, (hi + CLEAR - at) / way
            if t0 > t1:
                t0, t1 = t1, t0
            if t0 > low:
                low = t0
            if t1 < high:
                high = t1
        if low > high:
            continue
        kind, surface = skin.surface(i)
        found = _hits(kind, surface, p, d)
        if found is None:
            return None
        for t, normal in found:
            if t < 0:
                continue
            held = _held(skin, i, p + _vector(d) * t)
            if held is None:
                return None
            if held:
                out = normal if face.Orientation == "Forward" else -normal
                crossings.append((t, out))
    if not crossings:
        return "out"
    crossings.sort()
    if len(crossings) > 1 and crossings[1][0] - crossings[0][0] < CLEAR:
        return None
    leaves = crossings[0][1] > 0
    if leaves != (len(crossings) % 2 == 1):
        return None
    return "in" if leaves else "out"


def _vector(d):
    import FreeCAD as App

    return App.Vector(*d)


def _hits(kind, surface, p, d):
    """[(t, the surface's normal along d)] where p + t d meets the surface; None when that is
    not worked out here or not clear (a line along the surface, or just touching it)."""
    way = _vector(d)
    if kind == "Plane":
        n = _plane_normal(surface)
        slope = way.dot(n)
        if abs(slope) < 1e-3:
            return None
        return [((surface.Position - p).dot(n) / slope, slope)]
    if kind != "Cylinder":
        return None
    axis = surface.Axis
    from_axis = p - surface.Center
    a = way - axis * way.dot(axis)
    b = from_axis - axis * from_axis.dot(axis)
    aa, ab, bb = a.dot(a), a.dot(b), b.dot(b) - surface.Radius**2
    root = ab * ab - aa * bb
    if aa < 1e-6 or abs(root) < 1e-6 * max(1.0, surface.Radius**2):
        return None
    if root < 0:
        return []
    turn = 1.0 if _right_handed(surface) else -1.0
    out = []
    for sign in (-1.0, 1.0):
        t = (-ab + sign * math.sqrt(root)) / aa
        out.append((t, turn * (b + a * t).dot(way) / surface.Radius))
    return out


def _plane_normal(surface):
    """(d/du x d/dv: what the face's orientation refers to; Axis is that too but for a mirrored
    plane)"""
    here = surface.value(0, 0)
    n = (surface.value(1, 0) - here).cross(surface.value(0, 1) - here)
    return n.normalize()


def _right_handed(surface):
    """The cylinder's own normal (d/du x d/dv) points outwards."""
    here = surface.value(0, 0)
    du = surface.value(0.01, 0) - here
    dv = surface.value(0, 1) - here
    return du.cross(dv).dot(here - surface.Center) > 0
