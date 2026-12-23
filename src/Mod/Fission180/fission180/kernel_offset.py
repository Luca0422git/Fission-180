# SPDX-License-Identifier: LGPL-2.1-or-later
"""OpenCASCADE's offset and thick solid, without the harm they do to the shape they are given.

Both work on the very corners and edges of the part. Where they get stuck (the cut of a sculpted body split in two, its
sides upright there) they widen the tolerance of some of them, up to several mm, and leave it so, also when they then
give up: the part looked and measured the same, but every mesh made of it afterwards (a 3MF, an STL, the picture in the
window) was allowed that much error: 0.6 mm where 0.05 was asked for.
"""

GROWN = 1e-3  # mm: less than this is what the kernel needs now and then


def _tolerances(shape):
    return [(part, part.Tolerance) for part in shape.Vertexes + shape.Edges + shape.Faces]


def _put_back(before):
    for part, was in before:
        if part.Tolerance > max(GROWN, 10.0 * was):
            part.fixTolerance(was)


def thickness(shape, *args, **kwargs):
    """shape.makeThickness(...); `shape` keeps its tolerances."""
    before = _tolerances(shape)
    try:
        return shape.makeThickness(*args, **kwargs)
    finally:
        _put_back(before)


def offset(shape, *args, **kwargs):
    """shape.makeOffsetShape(...); `shape` keeps its tolerances."""
    before = _tolerances(shape)
    try:
        return shape.makeOffsetShape(*args, **kwargs)
    finally:
        _put_back(before)
