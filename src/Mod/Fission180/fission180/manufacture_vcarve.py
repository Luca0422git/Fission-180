# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 2D > Engrave as a V-carve: the tip of a chamfer mill (a V bit) runs along the
middle of every stroke, as deep as the stroke is wide there, and comes up to the surface in the
sharp corners, so that the sides of the V end exactly on the picked outlines.

FreeCAD's Voronoi diagram gives the middle lines. How far each point of them is from the
outline is measured here (FreeCAD's own V-carve reads it at the ends of a piece only, and where
the Bottom Height stops the tool it cuts the middle line alone: the outline of a wide stroke
was never reached). Where a stroke is wider than the tool gets at the Bottom Height the tool goes
round inside the outline at that depth instead, and what is between is left (a pocket's work).

Runs in the toolpath engine (manufacture_engine): no import of the rest of Fission 180."""

import math


def V(*at):
    import FreeCAD as App  # (only here: the sums above are tested without FreeCAD)

    return App.Vector(*at)


JOIN = 0.02  # mm: a piece that starts this close to where the tool is goes on without lifting


class _Settings:
    """What FreeCAD's Vcarve.buildMedialWires reads of its operation."""

    def __init__(self, tolerance):
        self.Discretize = tolerance
        self.Colinear = 10.0


def _outline(face, tolerance):
    """The face's outline as straight pieces: arrays (starts, ends) of x, y."""
    import numpy

    starts, ends = [], []
    for wire in face.Wires:
        points = wire.discretize(QuasiDeflection=tolerance)
        points = [(p.x, p.y) for p in points]
        if points and math.dist(points[0], points[-1]) > 1e-9:
            points.append(points[0])
        starts += points[:-1]
        ends += points[1:]
    return numpy.array(starts), numpy.array(ends)


def distances(points, starts, ends):
    """How far each of `points` (x, y) is from the nearest of the straight pieces."""
    import numpy

    points = numpy.asarray(points, dtype=float).reshape(-1, 2)
    out = numpy.empty(len(points))
    along = ends - starts
    square = numpy.maximum((along**2).sum(axis=1), 1e-30)
    for at in range(0, len(points), 512):
        some = points[at : at + 512]
        off = some[:, None, :] - starts[None, :, :]
        t = numpy.clip((off * along[None, :, :]).sum(axis=2) / square[None, :], 0.0, 1.0)
        nearest = off - t[:, :, None] * along[None, :, :]
        out[at : at + 512] = numpy.sqrt((nearest**2).sum(axis=2).min(axis=1))
    return out


def middle_lines(face, tolerance):
    """The middle lines of a flat face: lists of (x, y), each a run of the diagram."""
    import Path.Op.Vcarve as Vcarve

    settings = _Settings(tolerance)
    # (the method reads nothing else of its operation)
    found = Vcarve.ObjectVcarve.buildMedialWires(_Bare(), settings, [face])
    runs = []
    for wires in found.values():
        for wire in wires:
            run = []
            for edge in wire:
                shape = edge.toShape()
                if edge.isCurved():
                    points = shape.discretize(QuasiDeflection=tolerance)
                else:
                    points = [
                        shape.valueAt(shape.FirstParameter),
                        shape.valueAt(shape.LastParameter),
                    ]
                points = [(p.x, p.y) for p in points]
                begin = edge.Vertices[0].toPoint()
                if math.dist(points[0], (begin.x, begin.y)) > math.dist(
                    points[-1], (begin.x, begin.y)
                ):
                    points.reverse()
                run += points if not run else points[1:]
            if len(run) > 1:
                runs.append(run)
    return runs


class _Bare:
    voronoiDebugCache = None


def _split(run, radii, limit):
    """The pieces of a run no wider than `limit` (radius), cut where it is passed."""
    pieces, piece = [], []
    for i, (point, radius) in enumerate(zip(run, radii)):
        if i:
            before, was = run[i - 1], radii[i - 1]
            if (radius > limit) != (was > limit):
                t = (limit - was) / (radius - was)
                edge = tuple(a + t * (b - a) for a, b in zip(before, point))
                piece.append((edge, limit))
                if radius > limit:
                    pieces.append(piece)
                    piece = []
        if radius <= limit:
            piece.append((point, radius))
    if piece:
        pieces.append(piece)
    return [p for p in pieces if len(p) > 1]


def _thin(points, tolerance):
    """The run without the points that lie on the straight line between their neighbours."""
    if len(points) < 3:
        return points
    keep = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = keep[-1], points[i], points[i + 1]
        ab = [q - p for p, q in zip(a, b)]
        ac = [q - p for p, q in zip(a, c)]
        size = math.sqrt(sum(v * v for v in ac))
        if size < 1e-9:
            keep.append(b)
            continue
        t = sum(p * q for p, q in zip(ab, ac)) / (size * size)
        off = math.sqrt(sum((p - t * q) ** 2 for p, q in zip(ab, ac)))
        if off > tolerance or not 0.0 <= t <= 1.0:
            keep.append(b)
    keep.append(points[-1])
    return keep


def strokes(face, spec):
    """The runs to cut in one face at full depth: lists of (x, y, z)."""
    tolerance = float(spec["tolerance"])
    slope = math.tan(math.radians(float(spec["half_angle"])))
    tip = float(spec["tip_radius"])
    top = face.BoundBox.ZMax
    deepest = max(top - float(spec["bottom"]), 0.0)
    limit = min(float(spec["tool_radius"]), tip + deepest * slope)
    starts, ends = _outline(face, tolerance / 2.0)

    def height(radius):
        return top - max(0.0, radius - tip) / slope

    out = []
    widest = 0.0
    for run in middle_lines(face, tolerance):
        # (the depth changes along a straight piece too, not evenly: near a corner of the
        # outline its middle line bends down)
        run = _dense(run, max(10.0 * tolerance, 0.1))
        radii = distances(run, starts, ends)
        widest = max(widest, float(radii.max()))
        for piece in _split(run, radii, limit):
            out.append([(p[0], p[1], height(r)) for p, r in piece])
    if widest > limit + 1e-6:
        out += _round(face, limit, height(limit), tolerance)
    return [_thin(run, tolerance / 4.0) for run in out], widest > limit + max(0.05, tolerance)


def _dense(run, step):
    out = [run[0]]
    for a, b in zip(run, run[1:]):
        n = max(1, int(math.ceil(math.dist(a, b) / step)))
        for i in range(1, n + 1):
            out.append(tuple(p + (q - p) * i / n for p, q in zip(a, b)))
    return out


def _round(face, radius, z, tolerance):
    """Once round inside the outline, `radius` away from it, at the height z."""
    if radius < 1e-6:
        return []
    import Part

    try:
        # (each outline by itself: FreeCAD moves a hole's the same way as the outside's)
        inner = Part.Face(face.OuterWire).makeOffset2D(-radius, 0, False, False)
        if not inner.Faces:
            inner = Part.makeCompound([Part.Face(w) for w in inner.Wires])
        for wire in face.Wires:
            if not wire.isSame(face.OuterWire):
                grown = Part.Face(wire).makeOffset2D(radius, 0, False, False)
                inner = inner.cut(grown if grown.Faces else Part.Face(grown.Wires[0]))
    except Exception:
        return []  # (nothing of the face is that far from its outline)
    out = []
    for wire in inner.Wires:
        points = [(p.x, p.y, z) for p in wire.discretize(QuasiDeflection=tolerance)]
        if len(points) > 2:
            if math.dist(points[0], points[-1]) > 1e-9:
                points.append(points[0])
            out.append(points)
    return out


def _order(runs, here):
    """Nearest first; a run may be cut from its other end (a closed one from where it is)."""
    left = list(runs)
    out = []
    while left:
        best = None
        for i, run in enumerate(left):
            for end, turned in ((run[0], False), (run[-1], True)):
                away = math.dist(end[:2], here[:2])
                if best is None or away < best[0] - 1e-9:
                    best = (away, i, turned)
        _away, i, turned = best
        run = left.pop(i)
        if turned:
            run = run[::-1]
        out.append(run)
        here = run[-1]
    return out


def gcode(faces, spec):
    """The toolpath (FreeCAD's units: mm, mm/s) of every face, and whether some stroke is wider
    than the tool gets. `spec`: bottom, half_angle (one side, degrees), tip_radius, tool_radius,
    tolerance, stepdown (0: one pass), safe (rapid above it), clearance (between far cuts),
    feed, plunge (mm/s)."""
    lines = ["G0 Z%.4f" % spec["clearance"]]
    here = (0.0, 0.0)
    left_over = False
    for face in _near_first(faces):
        runs, wide = strokes(face, spec)
        left_over = left_over or wide
        if not runs:
            continue
        top = face.BoundBox.ZMax
        lowest = min(p[2] for run in runs for p in run)
        steps = [lowest]
        down = float(spec.get("stepdown") or 0.0)
        if down > 0 and top - lowest > down + 1e-6:
            count = int(math.ceil((top - lowest) / down - 1e-9))
            steps = [top - (top - lowest) * (i + 1) / count for i in range(count)]
        done = top
        for floor in steps:
            position = None
            for run in _order(runs, here):
                if min(p[2] for p in run) > done - 1e-6 and floor != steps[0]:
                    continue  # (this stroke was cut to its depth by the step before)
                points = [(x, y, max(z, floor)) for x, y, z in run]
                first = points[0]
                if position is None or math.dist(position, first) > JOIN:
                    if position is not None:
                        lines.append("G0 Z%.4f" % spec["safe"])
                    lines.append("G0 X%.4f Y%.4f" % first[:2])
                    lines.append("G0 Z%.4f" % spec["safe"])
                    lines.append("G1 X%.4f Y%.4f Z%.4f F%.5f" % (first + (spec["plunge"],)))
                for point in points[1:]:
                    lines.append("G1 X%.4f Y%.4f Z%.4f F%.5f" % (point + (spec["feed"],)))
                position = points[-1]
                here = position
            done = floor
            lines.append("G0 Z%.4f" % spec["safe"])
        lines.append("G0 Z%.4f" % spec["clearance"])
    return "\n".join(lines), left_over


def _near_first(faces):
    left = list(faces)
    out = []
    here = None
    while left:
        if here is None:
            nxt = min(left, key=lambda f: (round(f.BoundBox.XMin, 3), f.BoundBox.YMin))
        else:
            nxt = min(left, key=lambda f: (f.BoundBox.Center - here).Length)
        left = [f for f in left if f is not nxt]
        out.append(nxt)
        here = nxt.BoundBox.Center
    return out
