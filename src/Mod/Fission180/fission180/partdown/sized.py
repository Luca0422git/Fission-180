# SPDX-License-Identifier: LGPL-2.1-or-later
"""How the shapes of a Partdown sketch that have numbers of their own are held in a Fission sketch (no Qt): a rectangle by
its width, height, corner, middle and angle, a slot by its width and its two ends, a polygon with round corners by its
corner points and the radius, an ngon by the size over its flats, an ellipse by its two diameters.

Each number of the text is one dimension with that formula, so a parameter moves the shape and a person can change it in
the sketch. sketches.Drawing calls hold() for a Loop that has `sizes`."""

import math

import FreeCAD as App
import Part

from .numbers_of import add, any_of, said, same, val

NEAR = 1e-7
MANY = 40  # corners: a longer outline is fixed instead, when no formula drives it


def hold(drawing, loop, joints):
    kind = loop.sizes["kind"]
    if kind == "slot":
        _slot(drawing, loop, joints)
    elif kind == "polygon":
        _polygon(drawing, loop, joints)
    elif kind == "ngon":
        _ngon(drawing, loop, joints)
    elif kind == "stroke":
        from . import outlines

        outlines.hold_stroke(drawing, loop, joints)
    else:
        _rect(drawing, loop, joints)


def _round(loop):
    return [k for k, c in enumerate(loop.curves) if c["kind"] == "arc"]


def _straight(loop):
    return [k for k, c in enumerate(loop.curves) if c["kind"] == "line"]


def _joined(drawing, loop, joints):
    """Each curve goes on where the last one ends, smoothly where one of them is an arc."""
    arcs, n = _round(loop), len(joints)
    for k, (a, b) in enumerate(joints):
        drawing._hold("Tangent" if k in arcs or (k - 1) % n in arcs else "Coincident", [a, b])


def _slot(drawing, loop, joints):
    sizes, name, curves = loop.sizes, loop.name, loop.drawn["curves"]
    _joined(drawing, loop, joints)
    far, near = _round(loop)  # (shapes.py: side, the arc round `to`, side, the arc round `from`)
    if sizes.get("end_width") is not None and not same(sizes["end_width"], sizes["width"]):
        drawing._dimension("Diameter", [(curves[far], 0)], sizes["end_width"], name + ".end_width")
    else:
        drawing._hold("Equal", [(curves[near], 0), (curves[far], 0)])
    drawing._dimension("Diameter", [(curves[near], 0)], sizes["width"], name + ".width")
    drawing._at((curves[near], 3), sizes["from"], name)
    drawing._at((curves[far], 3), sizes["to"], name, ("x2", "y2"))


def _middle(drawing, loop, center):
    """A place for the middle of a shape: the sketch's own origin, or a point put there."""
    if all(abs(val(c)) < NEAR and not said(c) for c in center):
        return drawing.ORIGIN
    p = drawing._curve(Part.Point(App.Vector(val(center[0]), val(center[1]), 0)), True)
    drawing._at((p, 1), center, loop.name)
    return p, 1


def _rect(drawing, loop, joints):
    sizes, name, curves = loop.sizes, loop.name, loop.drawn["curves"]
    turn, corner = sizes.get("turn"), sizes.get("corner")
    _joined(drawing, loop, joints)
    bottom, right, top, left = [curves[k] for k in _straight(loop)]
    if any_of(turn):
        drawing._hold("Perpendicular", [(bottom, 0), (right, 0)])
        drawing._hold("Parallel", [(bottom, 0), (top, 0)])
        drawing._hold("Parallel", [(right, 0), (left, 0)])
        drawing._angle([(bottom, 0)], turn, name + ".turn")
        drawing._dimension("Distance", [(left, 1), (right, 0)], sizes["width"], name + ".width")
        drawing._dimension("Distance", [(bottom, 1), (top, 0)], sizes["height"], name + ".height")
    else:
        for side, kind in ((bottom, "Horizontal"), (right, "Vertical"), (top, "Horizontal"), (left, "Vertical")):
            drawing._hold(kind, [(side, 0)])
        drawing._dimension("DistanceX", [(left, 1), (right, 1)], sizes["width"], name + ".width")
        drawing._dimension("DistanceY", [(bottom, 1), (top, 1)], sizes["height"], name + ".height")
    arcs = [curves[k] for k in _round(loop)]
    if arcs:
        for k in arcs[1:]:
            drawing._hold("Equal", [(arcs[0], 0), (k, 0)])
        one = corner[0] if isinstance(corner, list) else corner
        drawing._dimension("Radius", [(arcs[0], 0)], one, name + ".radius")
    # (the start of the right side and of the left one lie opposite each other: they run opposite ways)
    drawing._hold("Symmetric", [(left, 1), (right, 1), _middle(drawing, loop, sizes["center"])])


def _ngon(drawing, loop, joints):
    """Its corners on one circle, its sides alike, and a circle inside that just reaches them."""
    sizes, name, curves = loop.sizes, loop.name, loop.drawn["curves"]
    up, at = App.Vector(0, 0, 1), App.Vector(val(sizes["center"][0]), val(sizes["center"][1]), 0)
    across = val(sizes["across"])
    around = drawing._curve(Part.Circle(at, up, across / 2.0 / math.cos(math.pi / len(curves))), True)
    inner = drawing._curve(Part.Circle(at, up, across / 2.0), True)
    _joined(drawing, loop, joints)
    for k in curves:
        drawing._hold("PointOnObject", [(k, 1), (around, 0)])
    for k in curves[1:]:
        drawing._hold("Equal", [(curves[0], 0), (k, 0)])
    drawing._hold("Coincident", [(inner, 3), (around, 3)])
    drawing._hold("Tangent", [(inner, 0), (curves[0], 0)])
    drawing._dimension("Diameter", [(inner, 0)], sizes["across"], name + ".across")
    drawing._at((around, 3), sizes["center"], name)
    first = add(sizes.get("turn") or 0.0, 90.0 + 180.0 / len(curves), " deg")
    drawing._angle([(curves[0], 0)], first, name + ".turn")


def _polygon(drawing, loop, joints):
    """The sharp corners are points of their own, on the sides beside them: the radius can change, they stay."""
    sizes, name, curves = loop.sizes, loop.name, loop.drawn["curves"]
    points, n = sizes["points"], len(sizes["points"])
    lines, arcs = _straight(loop), _round(loop)
    _joined(drawing, loop, joints)
    places, radii = [], sizes["corner"] if isinstance(sizes["corner"], list) else [sizes["corner"]] * n
    for i in range(n):  # (line i runs from corner i to the next one)
        before = lines[i - 1]
        between = (before + 1) % len(curves)
        if between == lines[i]:
            places.append(loop.drawn["starts"][lines[i]])
            continue
        p = drawing._curve(Part.Point(App.Vector(val(points[i][0]), val(points[i][1]), 0)), True)
        places.append((p, 1))
        for k in (before, lines[i]):
            drawing._hold("PointOnObject", [(p, 1), (curves[k], 0)])
        first = next((j for j in range(i) if (lines[j - 1] + 1) % len(curves) != lines[j] and same(radii[j], radii[i])), None)
        arc = curves[between]
        if first is None:
            drawing._dimension("Radius", [(arc, 0)], radii[i], "%s.radius%s" % (name, arcs.index(between) + 1))
        else:
            drawing._hold("Equal", [(curves[(lines[first - 1] + 1) % len(curves)], 0), (arc, 0)])
    drawing.corners_held(name, points, places, [curves[k] for k in lines])


def oval(drawing, loop, curve):
    """An ellipse: its two diameters are lines of the sketch, as Fusion draws them."""
    sizes, name = loop.sizes, loop.name
    k = drawing._curve(curve)
    w, h = val(sizes["width"]), val(sizes["height"])
    at, long, short = curve.Center, curve.XAxis * curve.MajorRadius, curve.YAxis * curve.MinorRadius
    major = drawing._curve(Part.LineSegment(at - long, at + long), True)
    minor = drawing._curve(Part.LineSegment(at - short, at + short), True)
    drawing._hold("InternalAlignment:EllipseMajorDiameter", [(major, 0), (k, 0)])
    drawing._hold("InternalAlignment:EllipseMinorDiameter", [(minor, 0), (k, 0)])
    wide, high = (major, minor) if w > h else (minor, major)
    drawing._dimension("Distance", [(wide, 0)], sizes["width"], name + ".width")
    drawing._dimension("Distance", [(high, 0)], sizes["height"], name + ".height")
    turn = sizes.get("turn") or 0.0
    drawing._angle([(major, 0)], turn if w > h else add(turn, 90.0, " deg"), name + ".turn")
    drawing._at((k, 3), sizes["center"], name)
    loop.drawn.update(curves=[k], center=(k, 3), wide=wide, high=high)


def ellipse(sizes):
    """The curve of an ellipse with these numbers."""
    w, h = val(sizes["width"]) / 2.0, val(sizes["height"]) / 2.0
    at = App.Vector(val(sizes["center"][0]), val(sizes["center"][1]), 0)
    angle = math.radians(val(sizes.get("turn") or 0.0))
    x, y = App.Vector(math.cos(angle), math.sin(angle), 0), App.Vector(-math.sin(angle), math.cos(angle), 0)
    if w > h:
        return Part.Ellipse(at + x * w, at + y * h, at)
    return Part.Ellipse(at + y * h, at - x * w, at)


def keeps(shape):
    """Has this shape numbers that a sketch can hold as dimensions, whatever they are?"""
    kind = shape["kind"]
    if kind == "polygon":
        corner = shape.get("corner")
        if not any_of(corner):
            return False
        if isinstance(corner, list) and any(said(c) and not val(c) for c in corner):
            return False
        return len(shape["points"]) <= MANY or any_said(shape)
    if kind == "ngon":
        return not said(shape["count"])
    if kind == "ellipse":
        # (FreeCAD's solver cannot turn the longer diameter into the shorter one: near a circle a formula may ask that)
        ratio = val(shape["width"]) / val(shape["height"])
        return max(ratio, 1.0 / ratio) > (1.5 if any_said([shape["width"], shape["height"]]) else 1.0 + 1e-6)
    return kind in ("rect", "slot")


def any_said(thing):
    """Does a formula stand anywhere in it?"""
    if isinstance(thing, dict):
        return bool(said(thing)) if "value" in thing else any(any_said(v) for v in thing.values())
    if isinstance(thing, (list, tuple)):
        return any(any_said(v) for v in thing)
    return False


def turned(sizes, put, angle):
    """The numbers of a shape turned round the origin; None when a formula would be lost in it."""
    out = dict(sizes)
    kind = sizes["kind"]
    if kind in ("rect", "ngon", "ellipse"):
        away = any(val(c) or said(c) for c in sizes["center"])
        if away and (said(angle) or any(said(c) for c in sizes["center"])):
            return None
        out["center"] = put(sizes["center"]) if away else sizes["center"]
        out["turn"] = add(sizes.get("turn") or 0.0, angle, " deg")
        return out
    keys = {"slot": ("from", "to")}.get(kind, ("points",))
    if said(angle) or any(any_said(sizes[key]) for key in keys):
        return None
    for key in keys:
        out[key] = [put(p) for p in sizes[key]] if key == "points" else put(sizes[key])
    return out


def quantity(kind, value):
    """The number of a dimension of this kind, for the sketch."""
    if kind == "Angle":
        return App.Units.Quantity(math.degrees(value), App.Units.Angle)
    return App.Units.Quantity(value, App.Units.Length)


# ---- read back from the sketch as it is now


def read(shape, loop, places):
    """(path, number) of each number of a drawn shape, as the text has them."""
    kind = shape["kind"]
    if kind == "stroke":
        from . import outlines

        yield from outlines.read_stroke(shape, loop, places)
        return
    curves = [places.geometry[places.curves[k]] for k in loop.drawn["curves"]]
    if kind == "ellipse":
        across, up = (places.geometry[places.curves[loop.drawn[k]]] for k in ("wide", "high"))
        yield "width", across.length()
        yield "height", up.length()
        yield from _place(shape, curves[0].Center, across.EndPoint - across.StartPoint, 0.0, 180.0)
        return
    if kind == "slot":
        far, near = [curves[k] for k in _round(loop)]
        yield "width", 2.0 * near.Radius
        if "end_width" in shape:
            yield "end_width", 2.0 * far.Radius
        yield "from", _xy(near.Center)
        yield "to", _xy(far.Center)
        return
    sides = [curves[k] for k in _straight(loop)]
    if kind == "rect":
        bottom, right, top, left = sides
        along = (bottom.EndPoint - bottom.StartPoint).normalize()
        yield "width", (right.StartPoint - left.StartPoint).dot(along)
        yield "height", (top.StartPoint - bottom.StartPoint).dot(App.Vector(-along.y, along.x, 0))
        yield from _place(shape, (right.StartPoint + left.StartPoint) / 2.0, along, 0.0, 180.0)
        corners = [curves[k] for k in _round(loop)]
        if corners and not isinstance(shape["corner"], list):
            yield "corner", corners[0].Radius
    elif kind == "ngon":
        middle = sum((c.StartPoint for c in sides), App.Vector()) / float(len(sides))
        first = sides[0].EndPoint - sides[0].StartPoint
        yield "across", 2.0 * (sides[0].StartPoint - middle).cross(first).Length / first.Length
        yield from _place(shape, middle, first, 90.0 + 180.0 / len(sides), 360.0 / len(sides))
    elif kind == "polygon":
        many, arcs = isinstance(shape["corner"], list), []
        for i, side in enumerate(sides):
            before = sides[i - 1]
            between = (_straight(loop)[i - 1] + 1) % len(curves)
            yield "points.%d" % i, _meet(before, side)
            arcs.append((i, curves[between].Radius if between != _straight(loop)[i] else 0.0))
        for i, radius in arcs if many else [a for a in arcs if a[1]][:1]:
            yield "corner.%d" % i if many else "corner", radius


def _place(shape, center, along, less, round_):
    """The middle and the angle of a shape. The angle is the one near the text's: it is the same after `round_`."""
    if "center" in shape:
        yield "center", _xy(center)
    if "turn" in shape:
        turn, was = math.degrees(math.atan2(along.y, along.x)) - less, val(shape["turn"])
        yield "turn", was + (turn - was + round_ / 2.0) % round_ - round_ / 2.0


def _xy(point):
    return [point.x, point.y]


def _meet(a, b):
    """The point where two sides would meet."""
    p, u, v = a.StartPoint, a.EndPoint - a.StartPoint, b.EndPoint - b.StartPoint
    if (a.EndPoint - b.StartPoint).Length < NEAR:
        return _xy(b.StartPoint)
    return _xy(p + u * ((b.StartPoint - p).cross(v).z / u.cross(v).z))
