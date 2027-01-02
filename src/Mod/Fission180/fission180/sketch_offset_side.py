# SPDX-License-Identifier: LGPL-2.1-or-later
"""A finished sketch offset put on the other side of its curves (FreeCAD App only, no GUI).

After OK an offset is tied to its curves by its one dimension (sketch_offset_build). FreeCAD
keeps such a dimension as a size: it cannot be less than 0, and nothing in the ties says on
which side the offset is, only how far away. So the side is where the curves stand. A number
less than 0 typed on that dimension (sketch_mode.DimensionEditor) puts the offset that far on
the other side of where it is now: its curves are placed there first, then the dimension takes
the size and the solver finds everything in place already. The dimension goes on showing the
size, without a sign.

- is_distance(): this dimension is an offset's.
- OtherSide(sketch, index, size): where everything goes; place() puts it there; landed() is
  asked after the sketch was solved. ValueError says why it cannot be done. An offset on both
  sides (Symmetric) has no other side: nothing moves, only the size counts.
"""

import FreeCAD as App

from . import sketch_geometry, sketch_helpers
from . import sketch_offset_build as build
from . import sketch_offset_core as core
from .i18n import tr

NEAR = 1e-5  # mm: an offset curve this near to where the offset has it has not been changed
ALONE = -2000  # FreeCAD's "no second curve"

CHANGED = tr(
    "This offset was changed after it was made, so it cannot change sides here. Delete it and "
    "offset the curves again on the other side."
)
HELD = tr(
    "Other dimensions or constraints hold this offset on its side. Take them out first, or "
    "delete the offset and offset the curves again on the other side."
)


def is_distance(sketch, index):
    """True when constraint `index` is the distance of a sketch Offset: the length of one of its
    unseen square lines, which ends on a curve of the offset."""
    try:
        c = sketch.Constraints[index]
        if c.Type != "Distance" or c.Second != ALONE or c.First < 0:
            return False
        if c.First not in sketch_helpers.hidden(sketch):
            return False
        return bool(_Ties(sketch, c.First).pairs)
    except Exception:
        return False


class _Ties:
    """What the offset with the square line `leader` is made of, read from its constraints."""

    def __init__(self, sketch, leader):
        constraints = sketch.Constraints
        hidden = sketch_helpers.hidden(sketch)
        lines = {leader}
        for c in constraints:
            if c.Type == "Equal" and leader in (c.First, c.Second):
                lines |= {g for g in (c.First, c.Second) if g in hidden}
        self.curves = set()  # the offset's own curves: the square lines end on them
        for c in constraints:
            if c.Type not in ("Coincident", "PointOnObject"):
                continue
            if c.First in lines and c.FirstPos == 2 and c.Second not in hidden:
                self.curves.add(c.Second)
            elif c.Second in lines and c.SecondPos in (0, 2) and c.First not in hidden:
                self.curves.add(c.First)
        # an open chain's last end has a square line without an Equal
        self.squares = lines | {
            c.First
            for c in constraints
            if c.Type == "Coincident"
            and c.First in hidden
            and c.FirstPos == 2
            and c.Second in self.curves
        }
        self.pairs = {}  # {original: [its offset curves]}
        for c in constraints:
            shared = c.Type == "Coincident" and c.FirstPos == 3 and c.SecondPos == 3
            if (c.Type == "Parallel" or shared) and c.InVirtualSpace:
                if c.Second in self.curves and c.First not in self.curves:
                    self.pairs.setdefault(c.First, []).append(c.Second)


class OtherSide:
    """The offset of dimension `index`, `size` (mm, more than 0) on the other side."""

    def __init__(self, sketch, index, size):
        from .sketch_build import geometry

        self.sketch = sketch
        self.index = index
        self.size = float(size)
        self.changes = {}  # {curve: its new geometry}
        ties = _Ties(sketch, sketch.Constraints[index].First)
        now = abs(sketch.getDatum(index).Value)
        if all(len(made) == 2 for made in ties.pairs.values()):
            return  # (Symmetric: both sides have it already)
        made = [g for group in ties.pairs.values() for g in group]
        if len(set(made)) != len(ties.pairs) or set(made) != ties.curves:
            raise ValueError(CHANGED)
        curves = {key: build.curve_of(geometry(sketch, key)) for key in ties.pairs}
        if None in curves.values():
            raise ValueError(CHANGED)
        for chain in core.chains(curves):
            side = self._side(chain, curves, ties, now)
            try:
                moved = core.offset(chain, curves, -side * self.size)
            except core.OffsetError:
                raise ValueError(self._too_far(chain, curves, -side))
            for (key, _rev), curve in zip(chain.items, moved):
                self.changes[ties.pairs[key][0]] = build.part_geometry(curve)
        for line in ties.squares:
            old = sketch.Geometry[line]
            start, end = old.StartPoint, old.EndPoint
            new = old.copy()
            new.EndPoint = start - (end - start) * (self.size / now)
            self.changes[line] = new

    def _side(self, chain, curves, ties, now):
        """+1 when the chain's offset is on its right, -1 on its left."""
        for side in (1, -1):
            try:
                there = core.offset(chain, curves, side * now)
            except core.OffsetError:
                continue
            if all(
                sketch_geometry.same_curve(
                    build.part_geometry(curve), self.sketch.Geometry[ties.pairs[key][0]], NEAR
                )
                for (key, _rev), curve in zip(chain.items, there)
            ):
                return side
        raise ValueError(CHANGED)

    def _too_far(self, chain, curves, side):
        from . import value_limits

        doc = self.sketch.Document
        step = value_limits.step_for()
        most = core.largest_step([chain], curves, [side], self.size, step)
        if most:
            return tr("{length} does not fit on the other side: at most {most} does.",
                      length=_length(self.size, doc), most=_length(most, doc))
        return tr("{length} does not fit on the other side.", length=_length(self.size, doc))

    def place(self):
        """The offset's curves and its square lines go where they will be. Nothing is solved:
        the dimension gets its new size next."""
        if self.changes:
            sketch_geometry.set_geometry(self.sketch, self.changes)

    def landed(self):
        """True when the solved sketch has the offset there (something else may hold it)."""
        now = self.sketch.Geometry
        return all(
            g < len(now) and sketch_geometry.same_curve(now[g], new, NEAR)
            for g, new in self.changes.items()
        )

    def said(self):
        return tr("The offset is on the other side now, {length} away. Its dimension shows the size, without a sign.",
                  length=_length(self.size, self.sketch.Document))


def _length(mm, doc):
    from . import browser_core

    return browser_core.length_text(mm, doc)
