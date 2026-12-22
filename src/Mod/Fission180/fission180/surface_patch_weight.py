# SPDX-License-Identifier: LGPL-2.1-or-later
"""Patch's Tangency Weight: how far a Tangent or Curvature patch goes on the way the faces
round it point before it turns over. No GUI code.

Autodesk's help: the weight "increases or decreases the scale of tangency weight", for
Tangent and Curvature, per edge or for all; its rule is not documented. Fission 180's rule:
OpenCASCADE's patch is the weight 0.5 (Fusion's starting value). On a round opening of radius
r whose walls lean in by the angle a that patch is a parabola: its slope grows evenly from 0
in the middle to tan a at the edge, and it is r tan a / 2 high. With the weight w the slope
at the share x of the radius is

    tan a * c x / sqrt(1 + (c^2 - 1) x^2)        c = 2 w

so the edge and the slope there stay, a bigger weight keeps to the walls' slope longer (towards
the cone they would meet in), a smaller one lies flatter: the patch is r tan a * c / (c + 1)
high (0.17, 0.5 and 0.8 of r tan a for the weights 0.1, 0.5 and 2). Any other opening is
changed by the same rule of its own height (`lift`).
"""

import math

import FreeCAD as App

from . import loft_skin_core as skin

START = 0.5
COARSE = 24  # places along each side of the patch where its height is measured
FINE = 60  # and where the new surface goes through
FINEST = 140  # (a small weight turns over close to the edge)


def lift(t, weight):
    """How high the weighted patch stands where OpenCASCADE's stands t (1: its highest place;
    0: the edge). Just outside the edge (t < 0) the curve is carried on by its first terms, so
    that the surface is as smooth there as inside."""
    c = 2.0 * float(weight)
    k = c * c - 1.0
    if abs(k) < 1e-9:
        return t
    if t < 0.0:
        t = max(t, -0.3)
        return t + k * t * t / (4.0 * c * c) + k * k * t**3 / (8.0 * c**4)
    return 2.0 * c * (c - math.sqrt(max(0.0, c * c - k * t))) / k


def _shape(t, weight, bent):
    """What the weight adds at t; bent: where the patch also keeps the walls' curvature
    (Curvature, G2), less near the edge."""
    if t < 0.0:  # past the edge: carried on, evenly brought to a halt (no kink out there that
        t /= (1.0 + (t / 0.3) ** 4) ** 0.25  # the smooth surface would pass on to the edge)
    more = lift(t, weight) - t
    if bent:
        s = min(1.0, t)
        more *= s * (2.0 - s)
    return more


def weighted(face, flat, base, edges, normal, bent=False):
    """The patch `face` (OpenCASCADE's, weight 0.5) with other weights. flat: (point, normal)
    of the plane the boundary lies in, or None; base: the same boundary's Connected patch, when
    it is not flat; edges: [(edge, weight)] with a support; normal: the way the patch faces."""
    weights = [w for _e, w in edges]
    if not edges or all(abs(w - START) < 1e-9 for w in weights):
        return face
    n = App.Vector(normal)
    n.normalize()
    surface = face.Surface
    u0, u1, v0, v1 = surface.bounds()
    height = _heights(surface, flat, base, n, (u0, u1, v0, v1))
    top = _highest(face, height, (u0, u1, v0, v1))
    if abs(top) < 1e-7 * max(1.0, face.BoundBox.DiagonalLength):
        return face  # the walls lie in the patch: no slope to weigh
    even = max(weights) - min(weights) < 1e-9
    share = None if even else _weights(surface, edges, (u0, u1, v0, v1))
    fine = FINE if min(weights) >= 0.25 else FINEST
    rows = []
    for i in range(fine + 1):
        u = u0 + (u1 - u0) * i / float(fine)
        line = height.row(u)
        mix = share.row(u) if share is not None else None
        row = []
        for j in range(fine + 1):
            v = v0 + (v1 - v0) * j / float(fine)
            t = line.at(v)[0] / abs(top)
            w = weights[0] if mix is None else min(max(weights), max(min(weights), mix.at(v)[0]))
            size = abs(t)
            if t * top >= 0:  # on the high side; and just past the edge, carried on
                more = _shape(size, w, bent) * (1.0 if t >= 0 else -1.0)
            else:
                near = _shape(-size, w, bent)
                more = near * (1.0 if top > 0 else -1.0)
            p = surface.value(u, v) + n * (more * abs(top))
            row.append((p.x, p.y, p.z))
        rows.append(row)
    return _faced(face, _surface(rows, (u0, u1, v0, v1)))


class Lifted:
    """How far the weight lifts a patch: `plain` (OpenCASCADE's, the weight 0.5) and `made` (the
    same with its weights) have the same u and v; at(q) is the lift where q is."""

    def __init__(self, plain, made, normal):
        self.plain, self.made = plain.Surface, made.Surface
        self.n = App.Vector(normal)
        self.n.normalize()

    def at(self, point):
        q = App.Vector(point)
        for _k in range(8):  # the place of the plain patch right under it
            u, v = self.plain.parameter(q)
            under = self.plain.value(u, v)
            move = (under - q).dot(self.n)
            q = q + self.n * move
            if abs(move) < 1e-8:
                break
        return (self.made.value(u, v) - under).dot(self.n)

    def lowered(self, point):
        return App.Vector(point) - self.n * self.at(point)

    def lowered_edge(self, edge):
        """An interior rail lowered by the lift: the patch through it, lifted, holds the rail."""
        import Part

        curve = Part.BSplineCurve()
        points = [self.lowered(p) for p in edge.discretize(33)]
        curve.interpolate(points)
        return curve.toShape()

    def lift(self, face):
        """`face` (a patch through the lowered points) lifted."""
        surface = face.Surface
        u0, u1, v0, v1 = surface.bounds()
        rows = []
        for i in range(FINE + 1):
            row = []
            for j in range(FINE + 1):
                p = surface.value(u0 + (u1 - u0) * i / FINE, v0 + (v1 - v0) * j / FINE)
                p = p + self.n * self.at(p)
                row.append((p.x, p.y, p.z))
            rows.append(row)
        return _faced(face, _surface(rows, (u0, u1, v0, v1)))


class _Field:
    """Numbers on a grid over the patch's parameters, smooth between them."""

    def __init__(self, values, rect):
        self.u0, self.u1, self.v0, self.v1 = rect
        count = len(values) - 1
        self.us = [self.u0 + (self.u1 - self.u0) * i / float(count) for i in range(count + 1)]
        self.vs = [self.v0 + (self.v1 - self.v0) * j / float(count) for j in range(count + 1)]
        self.along = skin.Spline(self.us, [tuple(row) for row in values], _slopes(self.us, values))

    def row(self, u):
        line = [(x,) for x in self.along.at(u)]
        return skin.Spline(self.vs, line, _slopes(self.vs, line))


def _slopes(xs, rows):
    rows = [tuple(r) for r in rows]
    return (skin.end_slope(xs, rows), skin.end_slope(xs[::-1], rows[::-1]))


def _heights(surface, flat, base, n, rect):
    """How far the patch stands over the flat (or Connected) one, along n."""
    u0, u1, v0, v1 = rect
    rows = []
    for i in range(COARSE + 1):
        row = []
        for j in range(COARSE + 1):
            p = surface.value(
                u0 + (u1 - u0) * i / float(COARSE), v0 + (v1 - v0) * j / float(COARSE)
            )
            if flat is not None:
                row.append((p - flat[0]).dot(n))
                continue
            q = App.Vector(p)
            for _k in range(6):  # the place of the Connected patch right under p
                under = base.Surface.value(*base.Surface.parameter(q))
                move = (under - q).dot(n)
                q = q + n * move
                if abs(move) < 1e-8:
                    break
            row.append((p - q).dot(n))
        rows.append(row)
    return _Field(rows, rect)


def _highest(face, height, rect):
    """The height farthest from 0 inside the patch (signed)."""
    u0, u1, v0, v1 = rect
    best = 0.0
    count = 2 * COARSE
    for i in range(count + 1):
        u = u0 + (u1 - u0) * i / float(count)
        line = height.row(u)
        for j in range(count + 1):
            v = v0 + (v1 - v0) * j / float(count)
            h = line.at(v)[0]
            if abs(h) > abs(best) and face.isPartOfDomain(u, v):
                best = h
    return best


def _weights(surface, edges, rect):
    """Every edge's own weight beside it, changing evenly from one to the next (by the
    distances to the edges)."""
    import Part

    u0, u1, v0, v1 = rect
    rows = []
    for i in range(COARSE + 1):
        row = []
        for j in range(COARSE + 1):
            p = Part.Vertex(
                surface.value(
                    u0 + (u1 - u0) * i / float(COARSE), v0 + (v1 - v0) * j / float(COARSE)
                )
            )
            total = mixed = 0.0
            for edge, weight in edges:
                k = 1.0 / max(edge.distToShape(p)[0], 1e-6) ** 2
                total += k
                mixed += k * weight
            row.append(mixed / total)
        rows.append(row)
    return _Field(rows, rect)


def _surface(rows, rect):
    """The cubic surface through a grid of points."""
    import Part

    u0, u1, v0, v1 = rect
    count = len(rows) - 1
    us = [u0 + (u1 - u0) * i / float(count) for i in range(count + 1)]
    vs = [v0 + (v1 - v0) * j / float(count) for j in range(count + 1)]
    lines = []
    for row in rows:
        lines.append(skin.poles_of(skin.Spline(vs, row, _slopes(vs, row))))
    flat = [tuple(c for p in line for c in p) for line in lines]
    poles = skin.poles_of(skin.Spline(us, flat, _slopes(us, flat)))
    grid = [[App.Vector(*r[k : k + 3]) for k in range(0, len(r), 3)] for r in poles]
    surface = Part.BSplineSurface()
    mults = [4] + [1] * (count - 1) + [4]
    surface.buildFromPolesMultsKnots(grid, mults, mults, us, vs, False, False, 3, 3)
    return surface


def _faced(face, surface):
    """The new surface with the edges of `face` (they keep their places in its u and v)."""
    import Part

    wires = []
    for wire in [face.OuterWire] + [w for w in face.Wires if not w.isSame(face.OuterWire)]:
        edges = []
        for edge in wire.OrderedEdges:
            curve, a, b = face.curveOnSurface(edge)[:3]
            new = curve.toShape(surface, a, b)
            if edge.Orientation == "Reversed":
                new.reverse()
            edges.append(new)
        wires.append(Part.Wire(edges))
    made = Part.Face(surface, wires[0]) if len(wires) == 1 else Part.Face([surface] + wires)
    if face.Orientation == "Reversed":
        made.reverse()
    return made
