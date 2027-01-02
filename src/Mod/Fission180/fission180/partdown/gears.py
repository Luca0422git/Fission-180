# SPDX-License-Identifier: LGPL-2.1-or-later
"""The outline of a gear() of a Partdown sketch: involute teeth as lines and arcs. Pure logic, no FreeCAD.

The flank of a tooth is the path of a string's end that comes off the base circle. It is drawn as FLATS chords (or
ARCS arcs) with equal turns of the string, which lie 0.015 (0.0007) modules beside the exact curve."""

import math

from .text import Trouble
from .values import number
from ..i18n import tr

FLATS, ARCS = 4, 3
TIP, ROOT = 1.0, 1.25  # modules: how far a tooth reaches out of the pitch circle, and the gap into it (ISO 53)
TOLD = (
    tr("How high the teeth of a gear() are is not written down; they are made by the usual rule (ISO 53): 1 module above"
    " the pitch circle and 1.25 modules below it, without an undercut.")
)


def refuse(shape):
    """Why this gear cannot be made; None when it can."""
    if shape.get("cone") is not None:
        return tr("How the slice of a bevel gear (cone:) is worked out is not written down, so it cannot be converted.")
    if shape.get("inside") and number(shape.get("shift") or 0):
        return tr("Which way shift: moves the teeth of a ring (inside: true) is not written down, so it cannot be converted.")
    return None


def radii(shape):
    """(root, base, pitch, tip) of the outline; for a ring those of its hole, whose teeth are the ring's gaps."""
    m, half, shift = number(shape["module"]), number(shape["count"]) / 2.0, number(shape.get("shift") or 0)
    out, into = (ROOT, TIP) if shape.get("inside") else (TIP, ROOT)
    pitch = m * half
    return m * (half - into + shift), pitch * math.cos(_pressure(shape)), pitch, m * (half + out + shift)


def _pressure(shape):
    return math.radians(number(shape["pressure_angle"]) if shape.get("pressure_angle") is not None else 20.0)


def flank(shape):
    """([(x, y)] along the upper flank of the tooth on +x from its foot to its tip: the ends of the pieces and between
    each two of them a middle; the point on the root circle below a foot that begins further out, or None)"""
    z, alpha, (root, base, pitch, tip) = number(shape["count"]), _pressure(shape), radii(shape)
    if root <= 0:
        raise Trouble(tr("A gear with so few teeth has no body left between them."))
    # half the angle of a tooth at the pitch circle, and from it what the flank would have on the base circle
    wide = (math.pi / 2 + 2 * number(shape.get("shift") or 0) * math.tan(alpha)) / z
    play = number(shape.get("backlash") or 0) / (2.0 * pitch)
    wide += (play if shape.get("inside") else -play) + math.tan(alpha) - alpha

    def at(t):  # (t: how far the string has turned)
        angle, r = wide - (t - math.atan(t)), base * math.hypot(1.0, t)
        return r * math.cos(angle), r * math.sin(angle)

    many = 2 * (ARCS if shape.get("arcs") else FLATS)
    low, high = (math.sqrt(max((r / base) ** 2 - 1.0, 0.0)) for r in (root, tip))
    points = [at(low + (high - low) * k / many) for k in range(many + 1)]
    if points[-1][1] <= 1e-4 * tip:
        raise Trouble(tr("The teeth of this gear come to a point before they have their full height."))
    foot = None
    if root < base - 1e-9:
        size = math.hypot(*points[0])
        foot = points[0][0] * root / size, points[0][1] * root / size
    low = foot or points[0]
    if math.pi / z - math.atan2(low[1], low[0]) <= 1e-4:
        raise Trouble(tr("The teeth of this gear leave no gap at their root."))
    return points, foot


def chain(shape):
    """The outline, counter-clockwise, from the foot of the tooth on +x."""
    from .shapes import Line, arc_between

    why = refuse(shape)
    if why:
        raise Trouble(why)
    points, foot = flank(shape)
    z, turn, out, middle = int(number(shape["count"])), number(shape.get("turn") or 0), [], (0.0, 0.0)
    for k in range(z):
        angle = math.radians(turn) + 2 * math.pi * k / z
        c, s = math.cos(angle), math.sin(angle)

        def put(p, up, c=c, s=s):
            y = p[1] if up else -p[1]
            return c * p[0] - s * y, s * p[0] + c * y

        up, down = [put(p, False) for p in points], [put(p, True) for p in reversed(points)]
        first, last = (put(foot, False), put(foot, True)) if foot else (up[0], down[-1])
        if out:
            out.append(arc_between(middle, out[-1].b, first, True))
        if foot:
            out.append(Line(first, up[0]))
        out += _pieces(up, shape.get("arcs"))
        out.append(arc_between(middle, up[-1], down[0], True))
        out += _pieces(down, shape.get("arcs"))
        if foot:
            out.append(Line(down[-1], last))
    out.append(arc_between(middle, out[-1].b, out[0].a, True))
    return out


def _pieces(points, arcs):
    from .shapes import Line

    ends = zip(points[::2], points[1::2], points[2::2])
    return [_through(a, m, b) if arcs else Line(a, b) for a, m, b in ends]


def _through(a, m, b):
    """The arc from a over m to b."""
    from .shapes import arc_between
    from .sketching import circle_through

    found = circle_through(a, m, b)
    if found is None:
        raise Trouble(tr("A flank of this gear is too short to be drawn."))
    return arc_between(found[0], a, b, found[1])
