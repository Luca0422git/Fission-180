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

import itertools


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


class Itself:
    """The key of a shape wherever it stands (at_home's). (Not `of`: isSame also compares the places, and one that is
    set to nothing is a new place to OpenCASCADE each time.)"""

    __slots__ = ("shape", "number")

    def __init__(self, shape):
        self.shape = shape
        self.number = hash((shape.Orientation,) + tuple(shape.countElement(k) for k in ("Face", "Edge", "Vertex")))

    def __eq__(self, other):
        return self.number == other.number and bool(self.shape.isPartner(other.shape))

    def __hash__(self):
        return self.number


def at_home(shape):
    """(the shape at its own origin, where it stands): the same faces, nothing copied."""
    import FreeCAD as App
    import Part

    place = App.Placement(shape.Placement)
    own = Part.Shape(shape)
    own.Placement = App.Placement()
    return own, place


_SEEN = {}  # who -> [(shape, its number)], newest last
_NUMBERS = itertools.count(1)
KEEP = 4  # shapes of one body that stay known (Undo and Redo bring the same ones back)
KEEP_WHO = 5000


def number(who, shape):
    """A number that no other shape of `who` (a body's document and name) ever gets, for keys of caches that keep
    thousands of answers: `of` would keep a shape in memory for each; here only the last few of each body are.
    A shape forgotten meanwhile gets a new number: worked out again, never mistaken."""
    seen = _SEEN.get(who)
    if seen is None:
        if len(_SEEN) >= KEEP_WHO:
            _SEEN.pop(next(iter(_SEEN)))
        seen = _SEEN[who] = []
    for i, (known, given) in enumerate(seen):
        if known.isSame(shape):
            seen.append(seen.pop(i))
            return given
    seen.append((shape, next(_NUMBERS)))
    del seen[:-KEEP]
    return seen[-1][1]
