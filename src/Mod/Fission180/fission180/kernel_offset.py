# SPDX-License-Identifier: LGPL-2.1-or-later
"""OpenCASCADE's offset and thick solid, without the harm they do to the shape they are given.

Both work on the very corners and edges of the part. Where they get stuck (the cut of a sculpted body split in two, its
sides upright there) they widen the tolerance of some of them, up to several mm, and leave it so, also when they then
give up: the part looked and measured the same, but every mesh made of it afterwards (a 3MF, an STL, the picture in the
window) was allowed that much error: 0.6 mm where 0.05 was asked for.
"""

from . import shape_read

GROWN = 1e-3  # mm: less than this is what the kernel needs now and then


def tolerances(shape):
    """[(face, edge or corner, its tolerance, "Face" | "Edge" | "Vertex")] of `shape`."""
    read = shape_read.of("Tolerance", "Vertex"), shape_read.of("Tolerance", "Edge"), shape_read.of("Tolerance", "Face")
    kinds = (shape.Vertexes, "Vertex", read[0]), (shape.Edges, "Edge", read[1]), (shape.Faces, "Face", read[2])
    return [(part, tolerance(part), kind) for parts, kind, tolerance in kinds for part in parts]


def set_tolerance(part, value, kind):
    """The tolerance of this one face, edge or corner, not of what it is made of."""
    import Part

    part.fixTolerance(value, getattr(Part, kind))


def _put_back(before):
    for part, was, kind in before:
        if part.Tolerance > max(GROWN, 10.0 * was):
            set_tolerance(part, was, kind)


def thickness(shape, *args, **kwargs):
    """shape.makeThickness(...); `shape` keeps its tolerances."""
    before = tolerances(shape)
    try:
        return shape.makeThickness(*args, **kwargs)
    finally:
        _put_back(before)


def offset(shape, *args, **kwargs):
    """shape.makeOffsetShape(...); `shape` keeps its tolerances."""
    before = tolerances(shape)
    try:
        return shape.makeOffsetShape(*args, **kwargs)
    finally:
        _put_back(before)
