# SPDX-License-Identifier: LGPL-2.1-or-later
"""The triangles of a shape for a picture of it, no finer than the 3D view's own. No GUI code.

`shape.tessellate(deflection)` turns 6 degrees at most from one triangle to the next, however large the deflection: a
picture of a round part had five times the triangles of the part it lies on, and a spring took seconds. They also stay in
the shape, whose BoundBox is then theirs."""

ANGLE = 0.5  # radians: the 3D view's (28.6 degrees)


def triangles(shape, deflection):
    """(points, triples of indexes) of `shape`, at most `deflection` off it."""
    own = shape.copy(False)
    try:
        import MeshPart

        MeshPart.meshFromShape(Shape=own, LinearDeflection=float(deflection), AngularDeflection=ANGLE, Relative=False)
    except Exception:
        return own.tessellate(deflection)
    return own.tessellate(1e9)  # (any deflection: what is there)
