# SPDX-License-Identifier: LGPL-2.1-or-later
"""The arithmetic of Fillet's and Chamfer's live picture (fillet_live.py), without FreeCAD:
unit tested in Fission180Tests/unit/test_fillet_live_core.py.

While the radius or distance arrow is dragged, the dialog shows the round (or the bevel)
moving with the mouse and builds the exact solid only when the mouse rests, as Draft does
(draft_live.py). The picture is worked out at sample points along each picked edge, in the
plane square to the edge there:

  Fillet (a rolling ball): the ball of radius r touches both faces. With the faces' outward
  normals n0, n1 at the edge point P (c = n0 . n1), its centre is
      C = P + s r (n0 + n1) / (1 + c)        s = -1 on an outside (convex) edge: the ball
                                             is in the material; +1 on an inside edge
  (at distance r from both faces' tangent planes), and the round is the arc of the ball's
  circle from the point where it touches face 0, C - s r n0, to the one where it touches
  face 1, C - s r n1. Every point of it is P + r * V with V depending only on the normals:
  V = s (n0 + n1) / (1 + c) + slerp(-s n0, -s n1, t). So a new radius moves each point by
  one multiply-add (ball_dirs()). This is exact where the faces' cross-sections are straight
  lines in that plane: two flat faces, a flat face and a cylinder or cone at a circle edge, a
  flat top on an extruded (spline) wall; elsewhere it is off by about r^2 times the
  curvature, and the exact solid replaces it as soon as the mouse rests.

  Chamfer: the flat band from the point a along face 0 to the point b along face 1, each
  measured square to the edge across its face (into0, into1: the directions from the edge
  across each face). Equal distance a = b = d; Two Distances: d1 on the reference face, d2
  on the other; Distance and Angle: b from the law of sines, fillet_core.angle_distance2.

  Where two picked edges meet at a corner the bands would run through each other: each is
  cut at the plane that halves the corner (mitre()), the points past it slid back onto it
  along the edge (clamp()). Two equal rounds meet exactly on that plane.
"""

import math

EPS = 1e-12


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def norm(a):
    return math.sqrt(dot(a, a))


def unit(a):
    n = norm(a)
    if n < EPS:
        raise ValueError("zero vector")  # no-tr
    return scale(a, 1.0 / n)


def slerp(a, b, t):
    """The unit vector a fraction t of the way from unit a to unit b (the short way)."""
    c = max(-1.0, min(1.0, dot(a, b)))
    angle = math.acos(c)
    if angle < 1e-9:
        return a
    s = math.sin(angle)
    wa = math.sin((1.0 - t) * angle) / s
    wb = math.sin(t * angle) / s
    return add(scale(a, wa), scale(b, wb))


def side(convex):
    """s of the formulas above: -1 on an outside edge (the ball in the material), +1 inside."""
    return -1.0 if convex else 1.0


def turn(n0, n1):
    """The angle (radians) the normals turn by across the edge (90 degrees on a box edge); the
    corner's angle gamma is pi minus it."""
    return math.acos(max(-1.0, min(1.0, dot(n0, n1))))


def ball_dirs(n0, n1, convex, steps):
    """[V_0 .. V_steps]: the round's points at radius r are P + r V_j, from face 0 (j = 0) to
    face 1 (j = steps). Raises ValueError for faces that are tangent or fold back (c ~ -1)."""
    c = dot(n0, n1)
    if 1.0 + c < 1e-9:
        raise ValueError("the faces fold back on each other")  # no-tr
    if turn(n0, n1) < 1e-6:
        raise ValueError("the faces are tangent")  # no-tr
    s = side(convex)
    w = scale(add(n0, n1), s / (1.0 + c))
    u0, u1 = scale(n0, -s), scale(n1, -s)
    return [add(w, slerp(u0, u1, j / float(steps))) for j in range(steps + 1)]


def conic_dirs(n0, n1, into0, into1, steps):
    """([A_0 .. A_steps], [B_0 .. B_steps]): an Asymmetric round's points with distance d0
    on face 0 and d1 on face 1 are P + d0 A_j + d1 B_j, from face 0 (j = 0) to face 1 (j =
    steps). The round is the rational quadratic Bezier curve from P + d0 into0 over the
    corner P to P + d1 into1 with the corner's weight w = sin(gamma / 2) = cos(turn / 2)
    (fillet_core.conic): at t, ((1-t)^2 (P + d0 into0) + 2t(1-t) w P + t^2 (P + d1 into1))
    / D, D = (1-t)^2 + 2t(1-t) w + t^2, so A = (1-t)^2 into0 / D and B = t^2 into1 / D.
    Raises ValueError for tangent faces."""
    angle = turn(n0, n1)
    if angle < 1e-6:
        raise ValueError("the faces are tangent")  # no-tr
    w = math.cos(angle / 2.0)
    first, second = [], []
    for j in range(steps + 1):
        t = j / float(steps)
        a, c = (1.0 - t) ** 2, t * t
        total = a + 2.0 * t * (1.0 - t) * w + c
        first.append(scale(into0, a / total))
        second.append(scale(into1, c / total))
    return first, second


def ball_centre(p, n0, n1, convex, r):
    """The rolling ball's centre at edge point p (tests)."""
    c = dot(n0, n1)
    return add(p, scale(add(n0, n1), side(convex) * r / (1.0 + c)))


def chord_radius(chord, n0, n1):
    """The radius whose round has chord `chord` here (fillet_core.chord_radius)."""
    half = math.sin(turn(n0, n1) / 2.0)
    if half < 1e-6:
        raise ValueError("the faces are tangent")  # no-tr
    return float(chord) / (2.0 * half)


def angle_second(distance, angle, n0, n1):
    """The second distance of a Distance and Angle chamfer here (fillet_core.angle_distance2:
    the corner's angle gamma = pi - turn); None when the bevel never reaches the other face."""
    a = math.radians(float(angle))
    gamma = math.pi - turn(n0, n1)
    far = math.sin(gamma + a)
    if not 0.0 < a < math.pi or a + gamma >= math.pi - 1e-9 or far <= 1e-9:
        return None
    return float(distance) * math.sin(a) / far


def interp(positions, radii, x):
    """The radius at position x (0..1), straight between the points (fillet_core.law)."""
    x = min(1.0, max(0.0, float(x)))
    for (p0, r0), (p1, r1) in zip(zip(positions, radii), zip(positions[1:], radii[1:])):
        if x <= p1 + 1e-12:
            if p1 - p0 < 1e-12:
                return r1
            return r0 + (r1 - r0) * (x - p0) / (p1 - p0)
    return radii[-1]


def smooth(positions, radii, x):
    """The radius at position x (0..1) of a Variable round, smooth through the points: a
    cubic between each two points whose slope at a point is the mean of the straight slopes
    on both sides (at the ends: the slope of the first / last piece). OpenCASCADE rounds the
    law off through the points too; measured on a 40 mm edge (start 1, 3 at 0.5, end 1.5)
    this is within 0.09 mm of its radius everywhere, the straight law (interp) 0.24 mm."""
    x = min(1.0, max(0.0, float(x)))
    n = len(positions)
    if n < 2:
        return radii[0]
    slopes = []
    for i in range(n - 1):
        h = positions[i + 1] - positions[i]
        slopes.append((radii[i + 1] - radii[i]) / h if h > 1e-12 else 0.0)
    tangents = [slopes[0]] + [(a + b) / 2.0 for a, b in zip(slopes, slopes[1:])] + [slopes[-1]]
    for i in range(n - 1):
        x0, x1 = positions[i], positions[i + 1]
        if x <= x1 + 1e-12 or i == n - 2:
            h = x1 - x0
            if h < 1e-12:
                return radii[i + 1]
            t = (x - x0) / h
            t2, t3 = t * t, t * t * t
            return (
                (2 * t3 - 3 * t2 + 1) * radii[i]
                + (t3 - 2 * t2 + t) * h * tangents[i]
                + (-2 * t3 + 3 * t2) * radii[i + 1]
                + (t3 - t2) * h * tangents[i + 1]
            )
    return radii[-1]


def mitre(vertex, away, other_away):
    """(point, normal) of the plane that halves the corner at `vertex` between an edge that
    leaves it along unit `away` and another that leaves it along unit `other_away`: the edge's
    band keeps the points with (p - point) . normal >= 0. None for edges that double back on
    each other (nothing sensible to cut)."""
    m = sub(away, other_away)
    if norm(m) < 1e-9:
        return None
    return vertex, unit(m)


def clamp(p, tangent, plane):
    """p slid along `tangent` back onto the plane (point, normal) when it lies past it."""
    point, normal = plane
    d = dot(sub(p, point), normal)
    if d >= 0.0:
        return p
    along = dot(tangent, normal)
    if abs(along) < 1e-9:
        return p
    return sub(p, scale(tangent, d / along))
