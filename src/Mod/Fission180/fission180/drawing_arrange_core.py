# SPDX-License-Identifier: LGPL-2.1-or-later
"""DIMENSIONS > Arrange Dimensions, the numbers (no FreeCAD; unit tested in
test_drawing_arrange_core.py): where each dimension's text goes so the dimension lines stand
evenly spaced (Stack) or on one line (Align).

A dimension is a dict in page mm (y up): {"kind": "line" / "angle", "a", "b": the points it
measures between (for an angle: a point on each side), "center": the angle's corner,
"direction": (x, y) of a line dimension's line, "text": its text's place}."""

import math
from .i18n import english, pair, shown, tr

PARALLEL = 1e-3  # (sine of the angle two lines may differ by and still be parallel)
SAME = 1e-6
SAME_CORNER = 0.05  # mm


class ArrangeError(ValueError):
    """Dimensions that cannot be arranged together: the sentence for the person."""


def _dot(p, q):
    return p[0] * q[0] + p[1] * q[1]


def _unit(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-12 else (1.0, 0.0)


def fits(base, other):
    """None, or why `other` cannot be arranged with `base`."""
    if base["kind"] != other["kind"]:
        return tr("an angle and a length cannot be arranged together")
    if base["kind"] == "angle":
        c, d = base["center"], other["center"]
        if math.hypot(c[0] - d[0], c[1] - d[1]) > SAME_CORNER:
            return tr("it is not about the same corner as the base dimension")
        return None
    u, v = _unit(base["direction"]), _unit(other["direction"])
    if abs(u[0] * v[1] - u[1] * v[0]) > PARALLEL:
        return tr("it is not parallel to the base dimension")
    return None


def arrange(base, others, mode="stack", spacing=8.0):
    """[the new text place of each of `others`, in their order]. Stack: lines `spacing` apart,
    going away from the part from the base dimension's, the shortest first so that no line
    crosses another's extension lines. Align: every line on the base's."""
    for other in others:
        why = fits(base, other)
        if why:
            raise ArrangeError(pair(english(why)[0].upper() + english(why)[1:], shown(why)[0].upper() + shown(why)[1:]) + ".")
    if base["kind"] == "angle":
        return _angles(base, others, mode, spacing)
    u = _unit(base["direction"])
    n = (-u[1], u[0])
    level = _dot(base["text"], n)
    middle = (_dot(base["a"], n) + _dot(base["b"], n)) / 2.0
    side = 1.0 if level >= middle else -1.0
    rows = [
        {
            "span": tuple(sorted((_dot(d["a"], u), _dot(d["b"], u)))),
            "level": _dot(d["text"], n),
        }
        for d in [base] + others
    ]
    if mode == "align":
        _apart([r["span"] for r in rows])
        levels = {i: level for i in range(len(others))}
    else:
        order = sorted(
            range(len(others)),
            key=lambda i: (
                round(rows[i + 1]["span"][1] - rows[i + 1]["span"][0], 4),
                side * rows[i + 1]["level"],
                i,
            ),
        )
        levels = {i: level + side * spacing * k for k, i in enumerate(order, 1)}
    out = []
    for i, other in enumerate(others):
        move = levels[i] - rows[i + 1]["level"]
        x, y = other["text"]
        out.append((x + n[0] * move, y + n[1] * move))
    return out


def _apart(spans):
    """Align needs dimensions beside each other: an ArrangeError when two spans overlap."""
    for (_a, end), (start, _b) in zip(sorted(spans), sorted(spans)[1:]):
        if start < end - max(SAME, 1e-4):
            raise ArrangeError(
                tr("These dimensions overlap along the line, so they cannot stand on one line: "
                "choose Stack, or leave out the ones that overlap.")
            )


def sweep(angle):
    """(start, sweep) in degrees, counterclockwise, of the arc the angle's text is on."""
    c = angle["center"]
    at = lambda p: math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) % 360.0  # noqa: E731
    a, b, t = at(angle["a"]), at(angle["b"]), at(angle["text"])
    if (t - a) % 360.0 <= (b - a) % 360.0:
        return a, (b - a) % 360.0
    return b, (a - b) % 360.0


def _angles(base, others, mode, spacing):
    c = base["center"]
    radius = lambda p: math.hypot(p[0] - c[0], p[1] - c[1])  # noqa: E731
    first = radius(base["text"])
    if mode == "align":
        arcs = sorted(sweep(d) for d in [base] + others)
        spans = arcs + [(arcs[0][0] + 360.0, arcs[0][1])]
        _apart([(s, s + w) for s, w in spans])
        radii = {i: first for i in range(len(others))}
    else:
        order = sorted(
            range(len(others)),
            key=lambda i: (round(sweep(others[i])[1], 4), radius(others[i]["text"]), i),
        )
        radii = {i: first + spacing * k for k, i in enumerate(order, 1)}
    out = []
    for i, other in enumerate(others):
        d = _unit((other["text"][0] - c[0], other["text"][1] - c[1]))
        out.append((c[0] + d[0] * radii[i], c[1] + d[1] * radii[i]))
    return out
