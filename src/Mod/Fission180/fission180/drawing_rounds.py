# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a circle TechDraw shows one of the part's own? (needs FreeCAD's Part, no Qt)

TechDraw takes a free curve for a circle when nine places on it, evenly apart, lie on one (Geometry.cpp,
getCircleParms). So a lamp shade's rim of 8 waves came out as three round circles, and the side of a
vase as an arc: the sheet said "\u230094" and "R170.89" of a part with no round in it (2026-12-23). How it is
drawn is FreeCAD's own code; what the sheet says about it is ours: such an edge is a "curve", which gets
no radius.

    real(view, name, radius)   False for a circle that no round face, no circular edge and no curve
                               that really runs along a circle of the part's explains
"""

import FreeCAD as App

from . import shape_id

NEAR = 1e-3  # mm: the same radius (and 1e-5 of it)
PLACES = 37  # looked at along a curve: no wave repeats 37 times by chance
MOST = 3000  # edges: a bigger part (a scan) is taken as it is
ROUND_FACES = ("Cylinder", "Sphere", "Toroid", "Cone")
FREE_FACES = ("BSplineSurface", "BezierSurface", "OffsetSurface", "SurfaceOfExtrusion", "SurfaceOfRevolution")
_KNOWN = {}  # shape (shape_id), edges and size -> the radii of its rounds, or None: every circle is one


def real(view, name, radius):
    try:
        if name and _drawn_by_us(view, name):
            return True
        for source in _sources(view):
            radii = _radii(source)
            if radii is None or any(abs(radius - r) < NEAR + 1e-5 * r for r in radii):
                return True
        return False
    except Exception:
        return True


def _drawn_by_us(view, name):
    """A cosmetic edge (a centre mark, a thread's circle): none of the part's."""
    from . import drawing

    return drawing.cosmetic_of(view, name) is not None


def _sources(view):
    from . import bodies

    found = []
    for obj in list(getattr(view, "Source", []) or []) + list(getattr(view, "XSource", []) or []):
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull():
            shape = bodies.global_shape(obj)
        found.append(shape)
    return found or [App.Base]  # (nothing known: _radii fails, and the circle is believed)


def _radii(shape):
    key = (shape_id.of(shape), shape.countElement("Edge"), round(shape.BoundBox.DiagonalLength, 6))
    if key not in _KNOWN:
        if len(_KNOWN) > 64:
            _KNOWN.clear()
        _KNOWN[key] = _read(shape)
    return _KNOWN[key]


def _read(shape):
    if shape.countElement("Edge") > MOST:
        return None
    kinds = [type(face.Surface).__name__ for face in shape.Faces]
    if not any(kind in FREE_FACES for kind in kinds):
        return None  # (no free curve that TechDraw could take for a circle)
    radii = set()
    for face, kind in zip(shape.Faces, kinds):
        if kind == "Cone":
            return None  # (cut across, it is a circle of any size)
        if kind in ("Cylinder", "Sphere"):
            radii.add(face.Surface.Radius)
        elif kind == "Toroid":
            big, small = face.Surface.MajorRadius, face.Surface.MinorRadius
            radii |= {small, big, big + small, abs(big - small)}
        elif kind == "SurfaceOfRevolution":
            return None
    for edge in shape.Edges:
        try:
            curve = edge.Curve
        except Exception:
            continue
        name = type(curve).__name__
        if name in ("Circle", "ArcOfCircle"):
            radii.add(curve.Radius)
        elif name not in ("Line", "LineSegment"):
            found = circle_of(edge)
            if found is not None:
                radii.add(found)
    return radii


def circle_of(edge):
    """The radius of the circle a free curve runs along, None when it does not."""
    import Part

    first, last = edge.FirstParameter, edge.LastParameter
    points = [edge.valueAt(first + (last - first) * k / (PLACES + 0.5)) for k in range(PLACES)]
    try:
        circle = Part.Arc(points[0], points[PLACES // 3], points[2 * PLACES // 3]).toShape().Curve
    except Exception:
        return None
    middle, radius, up = circle.Center, circle.Radius, circle.Axis
    for p in points:
        out = p - middle
        if abs(out.Length - radius) > NEAR + 1e-5 * radius or abs(out.dot(up)) > NEAR + 1e-5 * radius:
            return None
    return radius


def false_circles(view):
    """How many whole circles the view shows that are none of the part's."""
    import Part

    from . import drawing

    count, misses, i = 0, 0, 0
    while misses < 4 and i < MOST:
        try:
            edge = drawing.view_edge(view, "Edge%d" % i)
        except Exception:
            edge = None
        if edge is None:
            misses += 1
        else:
            misses = 0
            curve = edge.Curve
            if isinstance(curve, Part.Circle) and edge.isClosed():
                count += not real(view, "Edge%d" % i, curve.Radius)
        i += 1
    return count
