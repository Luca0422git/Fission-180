# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which shape something was worked out from: the part of a cache's key that says so.

FreeCAD's `shape.hashCode()` is a number made from the shape's address in memory. Once a shape
is freed, the next one made often lies at its address and has its number: in a design without
undo (the AI without a window) most edits of a box gave the number of the edit before, and a
body's readout showed the volume it had before (hunt 2026-12-21, headless/shape_id_check.py).
A cache keyed by the number alone then answers for a shape that is gone.

`of(shape)` stands in such a key in the number's place. It holds the shape, so its address
cannot be used again while the key is kept, and it is equal only to the same shape at the same
place (isSame), at the cost of keeping that one shape in memory. A cache that keeps the shape
itself next to its answer and compares with isSame is as good.
"""


class ShapeId:
    __slots__ = ("shape", "number")

    def __init__(self, shape):
        self.shape = shape
        self.number = shape.hashCode()

    def __eq__(self, other):
        if not isinstance(other, ShapeId):
            return NotImplemented
        return self.number == other.number and bool(self.shape.isSame(other.shape))

    def __hash__(self):
        return self.number

    def __repr__(self):
        return "ShapeId(%d)" % self.number


def of(shape):
    """The key of `shape`, or None when there is none."""
    return None if shape is None else ShapeId(shape)
