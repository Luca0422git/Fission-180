# SPDX-License-Identifier: LGPL-2.1-or-later
"""Calls that end FreeCAD on Linux inside OpenCASCADE 7.8.1 where nothing guards them (core patch #61),
found by trying some 1000 made-up parts. kernel_crash_check.py makes them, only in a program that has
the patch: any other one ends at the first.
"""

import math

import FreeCAD as App
import Part

from fission180 import drafting

V = App.Vector


def _one(shape):
    return shape.removeSplitter().Solids[0]


def _ring(points):
    return Part.makePolygon(points + points[:1])


def boss():
    """A plate with a half round boss of radius 3 on its side."""
    return _one(Part.makeBox(30, 16, 4).fuse(Part.makeCylinder(3, 4, V(30, 8, 0))))


def oval():
    """An oval disc with a groove along it and a round bite out of its side."""
    disc = Part.Face(Part.Wire(Part.Ellipse(V(), 15, 10).toShape())).extrude(V(0, 0, 8))
    disc = _one(disc.cut(Part.makeBox(32, 6, 8, V(-16, -3, 6))))
    return _one(disc.cut(Part.makeCylinder(4, 8, V(15, 10, 2))))


def ball_on_prism():
    """A six-sided prism with a ball on the middle of one of its upper edges."""
    corners = [
        V(12 * math.cos(i * math.pi / 3), 12 * math.sin(i * math.pi / 3), 0) for i in range(6)
    ]
    prism = Part.Face(_ring(corners)).extrude(V(0, 0, 20))
    return _one(prism.fuse(Part.makeSphere(3, V(0, -12 * math.sin(math.pi / 3), 20))))


def ball_out_of_corner():
    """A plate with a ball cut out of its corner."""
    return _one(Part.makeBox(30, 20, 4).cut(Part.makeSphere(3, V(30, 20, 4))))


def _arc(shape, radius, z):
    for edge in shape.Edges:
        curve = edge.Curve
        if (
            curve.TypeId == "Part::GeomCircle"
            and abs(curve.Radius - radius) < 1e-9
            and abs(curve.Center.z - z) < 1e-9
        ):
            return edge
    raise ValueError("no such arc")


def _towards(shape, *ways):
    """The names of the flat faces that look along `ways`."""
    found = []
    for i, face in enumerate(shape.Faces, 1):
        if face.Surface.TypeId == "Part::GeomPlane" and any(
            (face.normalAt(0, 0) - V(*way)).Length < 1e-3 for way in ways
        ):
            found.append("Face%d" % i)
    return found


def _fillet(make, radius, z):
    shape = make()
    return shape.makeFillet(radius, [_arc(shape, radius, z)])


def _offset(make, distance, fill):
    skin = Part.makeCompound(make().Faces)
    skin.sewShape()
    return skin.makeOffsetShape(distance, 1e-6, False, False, 0, 2, fill)


def _draft(make, degrees, *ways):
    shape = make()
    return drafting._occ_build(
        shape, _towards(shape, *ways), (V(), V(0, 0, 1)), V(0, 0, -1), degrees
    )


HALF = math.sqrt(3) / 2.0
CALLS = [  # (what, the call)
    ("a fillet of the boss's own radius, below", lambda: _fillet(boss, 3.0, 0)),
    ("a fillet of the boss's own radius, above", lambda: _fillet(boss, 3.0, 4)),
    ("an oval's skin 5 mm inwards", lambda: _offset(oval, -5.0, False)),
    ("an oval's skin 5 mm thick inwards", lambda: _offset(oval, -5.0, True)),
] + [
    ("draft beside a ball, %g degrees" % a, lambda a=a: _draft(ball_on_prism, a, (0, -1, 0)))
    for a in (-5.0, -3.0)
]
CALLS += [
    (
        "draft beside a cut out ball, %g degrees" % a,
        lambda a=a: _draft(ball_out_of_corner, a, (0, 1, 0)),
    )
    for a in (5.0, -20.0, 20.0, 3.0)
] + [
    (
        "draft of the side beside it, %g degrees" % a,
        lambda a=a: _draft(ball_out_of_corner, a, (1, 0, 0)),
    )
    for a in (-3.0, -1.0, 1.0, 45.0)
]
