# SPDX-License-Identifier: LGPL-2.1-or-later
"""How good the solids of form_brep are, in real FreeCAD: faces, largest gap, largest angle across a
smooth edge, the volume against the surface itself, time.

    freecadcmd -c "from Fission180Tests.headless import form_solid_measure as m; m.main()" """

import math
import time

import FreeCAD as App
import numpy as np
import Part

STEPS = [0.0] + [2.0**-n for n in range(14, 1, -1)] + [0.4, 0.5]  # fine towards both ends


def sharp_middles(builder):
    """Where the middle of each creased edge is (to tell them from the smooth ones)."""
    lay, border, out = builder.layout, builder.surface.quads.border, []
    for chain in lay.chains:
        if border[chain[0]]:
            poles, knots = builder.surface.curve(chain)
            curve = Part.BSplineCurve()
            ends = [4] + [1] * (len(knots) - 2) + [4]
            curve.buildFromPolesMultsKnots([App.Vector(*p) for p in poles], ends, list(knots), False, 3)
            out.append(curve.value(0.5 * knots[-1]))
    return out


def measure(shape, sharp=()):
    """(largest gap mm, largest angle in degrees along the edges that are smooth, where it is)."""
    gap, angle, where = 0.0, 0.0, None
    for edge in shape.Edges:
        a, b = edge.ParameterRange
        tracks = []
        for number in (0, 1):
            try:
                found = edge.curveOnSurface(number)
            except Exception:
                found = None
            if found:
                tracks.append(found[:2])
        middle = edge.valueAt(0.5 * (a + b))
        smooth = len(tracks) == 2 and not any((middle - p).Length < 1e-9 for p in sharp)
        for t in [a + (b - a) * s for s in STEPS] + [b - (b - a) * s for s in STEPS]:
            place = edge.valueAt(t)
            for curve, surface in tracks:
                uv = curve.value(t)
                gap = max(gap, (surface.value(uv.x, uv.y) - place).Length)
            turn = _turn(tracks, t) if smooth else None
            if turn is not None and turn > angle:
                angle, where = turn, (tuple(round(x, 4) for x in place), round(t - a, 5))
    return gap, angle, where


def _turn(tracks, t):
    normals = []
    for curve, surface in tracks:
        uv = curve.value(t)
        try:
            normals.append(surface.normal(uv.x, uv.y))
        except Exception:
            return None
    return math.degrees(normals[0].getAngle(normals[1])) if len(normals) == 2 else None


def volume_of(cage):
    """The volume inside the surface itself: from its small faces, two finenesses drawn out to none."""
    from fission180 import form_subdiv as fs

    deep = 5 if len(cage.faces) < 60 else 4 if len(cage.faces) < 200 else 3
    a, b = (fs.Refined(cage, n).volume() for n in (deep - 1, deep))
    return b + (b - a) / 3.0


def exact_volume(shape):
    """The volume inside the solid's faces, summed exactly over every stretch of their knots (planes: area
    times distance): FreeCAD's own sum looks at too few places on a face bent sharply in its middle (one
    face of a box pulled 9 mm: 0.2 % off; the shape is right)."""
    total = 0.0
    for face in shape.Faces:
        way = -1.0 if face.Orientation == "Reversed" else 1.0
        if "Plane" in face.Surface.TypeId:
            total += face.CenterOfMass.dot(face.Surface.Axis) * way * face.Area
            continue
        s = face.Surface
        poles = np.array([[tuple(p) for p in row] for row in s.getPoles()])
        places = []
        for knots, mults, degree in ((s.getUKnots(), s.getUMultiplicities(), s.UDegree),
                                     (s.getVKnots(), s.getVMultiplicities(), s.VDegree)):  # fmt: skip
            t, breaks = np.repeat(knots, mults), np.array(knots)
            x, w = np.polynomial.legendre.leggauss(8)
            half = np.diff(breaks) / 2
            at = ((breaks[:-1] + half)[:, None] + half[:, None] * x).ravel()
            places.append((_basis(t, degree, at), _slopes(t, degree, at), (half[:, None] * w).ravel()))
        (bu, du, wu), (bv, dv, wv) = places
        p, pu, pv = (np.einsum("xi,yj,ijc->xyc", a, b, poles) for a, b in ((bu, bv), (du, bv), (bu, dv)))
        total += way * float(np.einsum("x,y,xy->", wu, wv, np.einsum("xyc,xyc->xy", p, np.cross(pu, pv))))
    return total / 3.0


def _basis(t, degree, x):
    b = ((t[None, :-1] <= x[:, None]) & (x[:, None] < t[None, 1:])).astype(float)
    for d in range(1, degree + 1):
        low, high = t[d:-1] - t[: -d - 1], t[d + 1 :] - t[1:-d]
        one = np.where(low > 0, (x[:, None] - t[None, : -d - 1]) / np.where(low > 0, low, 1), 0)
        two = np.where(high > 0, (t[None, d + 1 :] - x[:, None]) / np.where(high > 0, high, 1), 0)
        b = one * b[:, :-1] + two * b[:, 1:]
    return b


def _slopes(t, degree, x):
    b = _basis(t, degree - 1, x)
    low, high = t[degree:-1] - t[: -degree - 1], t[degree + 1 :] - t[1:-degree]
    return degree * (np.where(low > 0, b[:, :-1] / np.where(low > 0, low, 1), 0)
                     - np.where(high > 0, b[:, 1:] / np.where(high > 0, high, 1), 0))  # fmt: skip


def main(levels=None):
    from Fission180Tests import form_shapes
    from fission180 import form_brep, form_patches

    for name, cage in form_shapes.all_shapes().items():
        began = time.perf_counter()
        shape = form_brep.shape(cage, levels or form_patches.LEVELS)
        took = time.perf_counter() - began
        sharp = sharp_middles(form_brep.Builder(cage, levels or form_patches.LEVELS))
        gap, angle, where = measure(shape, sharp)
        if shape.ShapeType == "Solid":
            true = volume_of(cage)
            volume = "%.1e" % abs(shape.Volume / true - 1)
        else:
            volume = "open"
        print("%-20s cage %4d faces %3d valid %s gap %.1e angle %.4f %s volume off %s time %.3f" % (
            name, len(cage.faces), len(shape.Faces), shape.isValid(), gap, angle, where, volume, took))  # fmt: skip
