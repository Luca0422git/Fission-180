# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes of a drawing's sketch (Fusion's DRAWING > CREATE > Create Sketch): lines,
rectangles, circles and texts drawn on the sheet or on a view. Pure Python (no FreeCAD, no
Qt), unit tested (Fission180Tests/unit/test_drawing_sketch_core.py).

A shape is a small dictionary, kept with the drawing:

    {"line": [x1, y1, x2, y2]}
    {"rect": [x1, y1, x2, y2]}      two opposite corners
    {"circle": [x, y, radius]}
    {"text": "words", "at": [x, y], "size": 3.5}     at: the left end, half way up

On the sheet the numbers are millimetres of paper from its bottom left corner; on a view they
are the part's own millimetres from the view's middle, so the sketch grows and turns with the
view. A text's size is millimetres of paper in both, and texts always read from the bottom."""

import math

from . import drawing_annot_core as ac
from .i18n import tr

LINE = 0.35  # mm: as wide as a part's visible edges
MIN_SIZE = 0.01  # mm: anything smaller was a click twice on one place
KINDS = ("line", "rect", "circle", "text")


class SketchError(Exception):
    """A sentence for the person: why a shape cannot be drawn."""


def _numbers(value, count, what):
    try:
        out = [float(v) for v in value]
    except (TypeError, ValueError):
        out = []
    if len(out) != count or not all(math.isfinite(v) for v in out):
        raise SketchError("%s takes %d numbers." % (what, count))  # no-tr
    return out


def shape(given):
    """A complete, checked shape (SketchError says what is wrong with it)."""
    kinds = [k for k in KINDS if k in (given or {})]
    if len(kinds) != 1:
        raise SketchError("Each shape is a line, a rect, a circle or a text.")  # no-tr
    kind = kinds[0]
    if kind == "text":
        text = str(given["text"]).strip("\n")
        if not text.strip():
            raise SketchError(tr("Type the text first."))
        size = float(given.get("size") or ac.TEXT)
        if not 0.5 <= size <= 100.0:
            raise SketchError(tr("The text height is between 0.5 and 100 mm."))
        return {"text": text, "at": _numbers(given.get("at") or [], 2, "at"), "size": size}
    if kind == "circle":
        x, y, r = _numbers(given["circle"], 3, "circle [x, y, radius]")  # no-tr
        if r < MIN_SIZE:
            raise SketchError(tr("The circle's radius must be more than 0."))
        return {"circle": [x, y, r]}
    x1, y1, x2, y2 = _numbers(given[kind], 4, "%s [x1, y1, x2, y2]" % kind)
    if kind == "line" and math.hypot(x2 - x1, y2 - y1) < MIN_SIZE:
        raise SketchError(tr("The line's two ends are the same point."))
    if kind == "rect" and min(abs(x2 - x1), abs(y2 - y1)) < MIN_SIZE:
        raise SketchError(tr("Click the opposite corner a little further away."))
    return {kind: [x1, y1, x2, y2]}


def corners(rect):
    x1, y1, x2, y2 = rect
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def prims_of(one, place, scale):
    """A shape as drawing_annot_core primitives. place(point) gives its point on the sheet,
    scale how much larger the view shows it."""
    if "line" in one:
        a, b = place(one["line"][:2]), place(one["line"][2:])
        return [("line", a[0], a[1], b[0], b[1], LINE)]
    if "rect" in one:
        return [("poly", [place(p) for p in corners(one["rect"])], False, LINE)]
    if "circle" in one:
        x, y = place(one["circle"][:2])
        return [("circle", x, y, one["circle"][2] * scale, LINE)]
    x, y = place(one["at"])
    return ac.text_lines(one["text"].split("\n"), x, y, one["size"])


def snaps(shapes):
    """The points of `shapes` a new one is drawn from or to: ends, corners, centres."""
    out = []
    for one in shapes:
        if "line" in one:
            out += [tuple(one["line"][:2]), tuple(one["line"][2:])]
        elif "rect" in one:
            out += corners(one["rect"])
        elif "circle" in one:
            out.append(tuple(one["circle"][:2]))
    return out


def snap(points, point, tol):
    """The nearest of `points` within `tol` of `point`, or None."""
    near = [(math.hypot(p[0] - point[0], p[1] - point[1]), p) for p in points]
    near = [n for n in near if n[0] <= tol]
    return min(near)[1] if near else None


def straightened(start, point, tol):
    """A line's end put level with, or straight above, its start when it is nearly so."""
    if abs(point[1] - start[1]) <= tol < abs(point[0] - start[0]):
        return (point[0], start[1])
    if abs(point[0] - start[0]) <= tol < abs(point[1] - start[1]):
        return (start[0], point[1])
    return point


def rect_corner(start, pointer, width=None, height=None):
    """The corner opposite `start`: a typed width or height holds, on the pointer's side."""
    x, y = pointer
    if width is not None:
        x = start[0] + math.copysign(width, x - start[0])
    if height is not None:
        y = start[1] + math.copysign(height, y - start[1])
    return (x, y)


def moved(one, dx, dy):
    one = dict(one)
    if "circle" in one:
        x, y, r = one["circle"]
        one["circle"] = [x + dx, y + dy, r]
    elif "text" in one:
        one["at"] = [one["at"][0] + dx, one["at"][1] + dy]
    else:
        kind = "line" if "line" in one else "rect"
        x1, y1, x2, y2 = one[kind]
        one[kind] = [x1 + dx, y1 + dy, x2 + dx, y2 + dy]
    return one


def _to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length < 1e-18 else ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length
    t = min(max(t, 0.0), 1.0)
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def distance(prims, point):
    """How far a point of the sheet is from the lines of `prims` (0 inside a text)."""
    best = float("inf")
    for p in prims:
        if p[0] == "line":
            d = _to_segment(point, (p[1], p[2]), (p[3], p[4]))
        elif p[0] == "circle":
            d = abs(math.hypot(point[0] - p[1], point[1] - p[2]) - p[3])
        elif p[0] == "poly":
            d = min(_to_segment(point, a, b) for a, b in zip(p[1], p[1][1:] + p[1][:1]))
        else:
            x0, y0, x1, y1 = ac.bbox([p])
            d = math.hypot(
                max(x0 - point[0], 0.0, point[0] - x1), max(y0 - point[1], 0.0, point[1] - y1)
            )
        best = min(best, d)
    return best


def said(shapes):
    """What a sketch holds, in words: "2 lines, a circle"."""
    names = {"line": "line", "rect": "rectangle", "circle": "circle", "text": "text"}
    out = []
    for kind in KINDS:
        n = sum(1 for one in shapes if kind in one)
        if n:
            out.append("a %s" % names[kind] if n == 1 else "%d %ss" % (n, names[kind]))
    return ", ".join(out) or "nothing"
