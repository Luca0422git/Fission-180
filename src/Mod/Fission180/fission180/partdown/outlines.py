# SPDX-License-Identifier: LGPL-2.1-or-later
"""The curves in a sketch of Partdown shapes whose outline is worked out: stroke(), gear(), text(), import() and outline()
(no Qt).

A stroke of straight pieces is held by its middle line: circles of its width stand at the corners of that line, and its
sides touch them. So its points and its width are dimensions. All other outlines stand fixed in the sketch, and
follow.py works them out again when a parameter changes."""

import FreeCAD as App
import Part

from . import shapes, sized, sketches, strokes
from .numbers_of import val


def loops(shape, name):
    """The Loops of the shape: one, but for a text or a drawing one for each outline in it."""
    if shape["kind"] == "gear":
        return [_still(name, [[piece] for piece in shapes.chain(shape)])]
    if shape["kind"] == "text":
        from . import letters

        return [_still("%s_%d" % (name, i + 1), _runs(row)) for i, row in enumerate(letters.outlines(shape))]
    if shape["kind"] == "import":
        from . import drawings

        return [_still("%s_%d" % (name, i + 1), _runs(row)) for i, row in enumerate(drawings.outlines(shape))]
    if shape["kind"] == "outline":
        from . import rims

        return [_still("%s_%d" % (name, i + 1), _runs(row)) for i, row in enumerate(rims.outlines(shape))]
    return [_stroke(shape, name)]


def _runs(pieces):
    """The pieces of a closed outline, those of a curve that run on without a corner together."""
    out = []
    for piece in pieces:
        smooth = out and isinstance(piece, shapes.Cubic) and isinstance(out[-1][-1], shapes.Cubic)
        if smooth and len(out[-1]) < len(pieces) - 1:
            (ax, ay), (bx, by) = strokes.way(out[-1][-1], 1), strokes.way(piece, 0)
            if abs(ax * by - ay * bx) < 1e-6 and ax * bx + ay * by > 0:
                out[-1].append(piece)
                continue
        out.append([piece])
    return out


def curves_of(pieces):
    """The Part curves of a closed outline."""
    return [curve["curve"] for curve in _still("", _runs(pieces)).curves]


def _stroke(shape, name):
    lines = [piece for piece in shape["pieces"] if piece["kind"] == "line"]
    if len(lines) < len(shape["pieces"]) or (len(lines) > sized.MANY and not sized.any_said(shape)):
        return _still(name, strokes.runs(shape))
    out = sketches._of_pieces(name, shapes.chain(shape))
    points = [lines[0]["from"]] + [piece["to"] for piece in lines]
    out.sizes = {"kind": "stroke", "width": shape["width"], "points": points}
    return out


def _still(name, runs):
    """A Loop of fixed curves, one for each run of pieces."""
    corners, curves = [list(run[0].a) for run in runs], []
    for run in runs:
        if isinstance(run[0], shapes.Cubic):
            curves.append({"kind": "given", "curve": _one_spline(run), "was": "spline"})
            continue
        (made,) = sketches._geometry_of(run[0])
        curves.append({"kind": "given", "curve": made, "was": "arc" if isinstance(run[0], shapes.Arc) else "line"})
    return sketches.Loop("fixed", name, corners, curves)


def _one_spline(cubics):
    """Cubic pieces that run on smoothly, as one curve: each piece as long, by its parameter, as its speed says."""
    if len(cubics) == 1:
        return sketches._bezier(cubics[0].poles)
    points, knots, long = [App.Vector(*cubics[0].a, 0)], [0.0], 1.0
    for i, cubic in enumerate(cubics):
        a, b, c, _d = (App.Vector(*p, 0) for p in cubic.poles)
        if i:
            long *= (b - a).Length / (a - points[-1]).Length
        points += [b, c]
        knots.append(knots[-1] + long)
    points.append(App.Vector(*cubics[-1].b, 0))
    curve = Part.BSplineCurve()
    curve.buildFromPolesMultsKnots(points, [4] + [2] * (len(cubics) - 1) + [4], knots, False, 3)
    return curve


def hold_stroke(drawing, loop_, joints):
    """Straight sides `width` apart along a line through the points."""
    sizes, name, drawn = loop_.sizes, loop_.name, loop_.drawn["curves"]
    points, half = [App.Vector(*sketches._flat(p), 0) for p in sizes["points"]], val(sizes["width"]) / 2.0
    many = len(points) - 1
    for a, b in joints:
        drawing._hold("Coincident", [a, b])
    lines = [drawing._curve(Part.LineSegment(a, b), True) for a, b in zip(points, points[1:])]
    for a, b in zip(lines, lines[1:]):
        drawing._hold("Coincident", [(a, 2), (b, 1)])
    places = [(k, 1) for k in lines] + [(lines[-1], 2)]
    drawing.corners_held(name, sizes["points"], places, lines + [None])
    rounds = [drawing._curve(Part.Circle(p, App.Vector(0, 0, 1), half), True) for p in points]
    for k, place in zip(rounds, places):
        drawing._hold("Coincident", [(k, 3), place])
    for k in rounds[1:]:
        drawing._hold("Equal", [(rounds[0], 0), (k, 0)])
    drawing._dimension("Diameter", [(rounds[0], 0)], sizes["width"], name + ".width")
    for i in range(many):
        for side in (drawn[i], drawn[2 * many - i]):  # (right[i], left[i])
            for k in (rounds[i], rounds[i + 1]):
                drawing._hold("Tangent", [(side, 0), (k, 0)])
    for cap, line, place in ((drawn[many], lines[-1], places[-1]), (drawn[-1], lines[0], places[0])):
        drawing._hold("PointOnObject", [place, (cap, 0)])
        drawing._hold("Perpendicular", [(cap, 0), (line, 0)])
    loop_.drawn["middle"] = places


def read_stroke(shape, loop_, places):
    """(path, number) of a stroke of straight pieces as it is in the sketch now."""
    middle = [places.at(place) for place in loop_.drawn["middle"]]
    a, b = (places.at(loop_.drawn[key][-1]) for key in ("starts", "ends"))
    yield "width", (App.Vector(*a, 0) - App.Vector(*b, 0)).Length
    yield "pieces.0.from", middle[0]
    for i, point in enumerate(middle[1:]):
        yield "pieces.%d.to" % i, point


def piece_name(kind, k, many):
    """(name, index) of curve k of an outline of `many`."""
    if kind in ("gear", "text", "import", "outline"):
        return "edge", None  # (which of them is edge[0] is not written down: only all of them have a name)
    n = many // 2 - 1
    if k in (n, many - 1):
        return "end_cap" if k == n else "start_cap", None
    return ("right", k) if k < n else ("left", 2 * n - k)
