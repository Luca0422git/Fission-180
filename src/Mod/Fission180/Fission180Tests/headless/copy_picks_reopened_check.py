# SPDX-License-Identifier: LGPL-2.1-or-later
"""A chamfer on one copy of a pattern stays with that copy, or is red when the copy is no longer made: in a
design that was saved and opened again, after an Undo, and when one of its edges was gone for a while (real FreeCAD,
no window; Fission180Tests/unit/test_picks_renumbered_freecad.py runs it). Where each edge has to be is worked out here
by hand. Prints "copy picks check BAD <what>" for every failed check and "copy picks check done <n>".

Until 2026-12-30 each pick that was read from a file counted as picked again: a chamfer went to another copy, without a
word, when the count or the spacing of the pattern was changed after opening the design.
"""

import os
import sys
import tempfile

import FreeCAD as App
import Part

from fission180 import doc_epoch, parameters, pattern_copies, picks, undo_fast
from Fission180Tests.headless.patterns_construct_hunt_check import _box, _hole, _linear, _origin, _row
from Fission180Tests.headless.picks_renumbered_check import Nameless

NAMED = (False, True)
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\ncopy picks check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _rim(shape, x, y):
    """The upper rim of the hole of radius 1 at (x, y)."""
    for i, edge in enumerate(shape.Edges, 1):
        curve, box = edge.Curve, edge.BoundBox
        if curve.TypeId != "Part::GeomCircle" or abs(curve.Radius - 1) > 1e-6 or min(box.ZMin, 20 - box.ZMax) < 9.999:
            continue
        if abs(curve.Center.x - x) < 1e-3 and abs(curve.Center.y - y) < 1e-3:
            return "Edge%d" % i
    raise ValueError("no hole at %g, %g" % (x, y))


def _corner(shape):
    """The upright edge of the plate at its far corner."""
    for i, edge in enumerate(shape.Edges, 1):
        box = edge.BoundBox
        if box.XMin > 199.999 and box.YMin > 99.999 and box.ZLength > 9.999:
            return i
    raise ValueError("no corner")


class Design:
    """A plate 200 x 100 x 10 with a hole at (20, 20), a pattern of it along X and Y, and a chamfer
    on the upper rims of the copies `on`: [(which along X, which along Y)]."""

    def __init__(self, along, across, on, named, name="CopyPicks", corner=False):
        self.what = "%s, %d x %d" % ("named" if named else "no names", along, across)
        self.now = {"Quantity": along, "Quantity 2": across, "Spacing": 20.0, "Spacing 2": 20.0}
        doc = self.doc = App.newDocument(name)
        doc.UndoMode = 1
        body = _box(doc, "Plate", 200, 100, 10)
        self.first = 20.0  # (where the first hole is, along X)
        hole = _hole(body, 20, 20, 1, 10)
        self.drawn = hole.Profile[0].Name
        self.row = _linear(
            body, hole, quantity=along, direction2=(_origin(body, "Y_Axis"), ""), quantity2=across, distance2=20.0
        )
        doc.recompute()
        self.base = self.row
        if not named:
            self.base = body.newObject("PartDesign::FeaturePython", "Plain")
            Nameless(self.base)
            self.base.BaseFeature = self.row
            body.Tip = self.base
            doc.recompute()
        if corner:  # (a corner of the plate is cut before the holes' rims are)
            before, self.base = self.base, body.newObject("PartDesign::Chamfer", "Corner")
            self.base.Base = (before, ["Edge%d" % _corner(before.Shape)])
            self.base.Size = 3
            doc.recompute()
        self.chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        self.chamfer.Size = 0.5
        self.pick(*on)
        doc.recompute()
        doc.recompute()  # (what a step stands on is remembered after the first good one)

    def pick(self, *on):
        spots = [(self.first + x * self.now["Spacing"], 20 + y * self.now["Spacing 2"]) for x, y in on]
        self.chamfer.Base = (self.base, [_rim(self.base.Shape, *spot) for spot in spots])

    def set(self, **values):
        """Quantity, Spacing, Quantity_2, Spacing_2."""
        for label, value in values.items():
            label = label.replace("_", " ")
            parameters.set_model(self.doc, _row(self.doc, self.row, label), str(value))
            self.now[label] = value
        self.doc.recompute()

    def moved(self, along):
        """The hole that is repeated is drawn elsewhere."""
        sketch = self.doc.getObject(self.drawn)
        self.first += along
        sketch.Geometry = [Part.Circle(App.Vector(self.first, 20, 0), App.Vector(0, 0, 1), 1)]
        self.doc.recompute()

    def undone(self, **values):
        before = dict(self.now)
        self.doc.openTransaction("A change")
        self.set(**values)
        self.doc.commitTransaction()
        self.doc.undo()
        if not undo_fast.settle_without_rebuild(self.doc):
            self.doc.recompute()
        self.now = before
        self.as_remembered("undone")

    def cancelled(self, **values):
        """Changed in the dialog of the step before the chamfer, which is then cancelled."""
        from fission180 import edit_rollback, preview

        doc = self.doc
        edit_rollback.request(self.base)
        preview.dialog_opened(doc)
        doc.openTransaction("Edit")
        edit_rollback.take(doc)
        preview.hold(doc)
        for label, value in values.items():
            parameters.set_model(doc, _row(doc, self.row, label.replace("_", " ")), str(value))
        preview.recompute(doc)
        preview.end_transaction(doc, abort=True)
        if not undo_fast.after_cancel(doc) and not preview.nothing_changed(doc):
            doc.recompute()

    def reopened(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "CopyPicks.FCStd")
            self.doc.saveAs(path)
            names = self._names()
            self.close()
            self.doc = App.openDocument(path)
        self._take(self.doc, names)
        return self

    def copied(self):
        """Into a design that has something else in it already (FreeCAD reads copies in as it reads a file)."""
        there = App.newDocument("Other")
        _box(there, "Else", 10, 10, 10).Placement.Base.z = 50
        there.recompute()
        there.copyObject([self.base.getParentGeoFeatureGroup()], True)
        names = self._names()
        self.close()
        self.doc = there
        self._take(there, names)
        return self

    def _names(self):
        return [one.Name for one in (self.row, self.base, self.chamfer)]

    def _take(self, doc, names):
        self.row, self.base, self.chamfer = (doc.getObject(name) for name in names)

    def look(self, when, *on, red=False):
        """The chamfer is on the copies `on` and on no other; `red`: it failed."""
        linked, subs = self.chamfer.Base
        there = []
        for sub in subs:
            if not sub.startswith("?"):
                at = linked.Shape.getElement(sub).Curve.Center
                there.append((round(at.x, 3), round(at.y, 3)))
        want = sorted((self.first + x * self.now["Spacing"], 20.0 + y * self.now["Spacing 2"]) for x, y in on)
        failed = "Invalid" in self.chamfer.State
        _print(
            sorted(there) == want and failed == red,
            "%s: %s" % (self.what, when),
            "on %s, not %s, %s" % (sorted(there), want, "red" if failed else "not red"),
        )

    def as_remembered(self, when):
        """What was given back is no other pick than the one that is remembered. (It counted as picked again, and did
        not follow its copy the next time.)"""
        again = [key for key in pattern_copies._PICKED_AGAIN if key[0] == self.doc.Name]
        _print(not again, "%s: %s, nothing was picked again" % (self.what, when), again)

    def close(self):
        App.closeDocument(self.doc.Name)


def opened(named):
    """Saved and opened, then the pattern is changed: once, and once more."""
    one = Design(4, 3, [(3, 2)], named).reopened()
    one.look("opened", (3, 2))
    one.set(Quantity=2)
    one.look("opened, its copy gone", red=True)
    one.set(Quantity_2=4, Spacing=10)
    one.look("opened, its copy still gone", red=True)
    one.set(Quantity=5)
    one.look("opened, its copy is back", (3, 2))
    one.close()
    three = Design(3, 2, [(2, 0), (1, 1), (0, 1)], named).reopened()
    three.set(Quantity_2=3)
    three.look("opened, a row more", (2, 0), (1, 1), (0, 1))
    three.set(Quantity=5, Spacing_2=15)
    three.look("opened, and changed again", (2, 0), (1, 1), (0, 1))
    three = three.reopened()
    three.set(Quantity=2)
    three.look("opened twice, one of three gone", (1, 1), (0, 1))
    three.close()


def red_when_saved(named):
    """Saved while it was red: its copy is back after the opening, and so is the chamfer."""
    one = Design(4, 2, [(3, 1)], named)
    one.set(Quantity=3)
    one.look("its copy gone", red=True)
    one = one.reopened()
    one.set(Quantity_2=3)
    one.look("saved red, its copy still gone", red=True)
    one.set(Quantity=4)
    one.look("saved red, its copy is back", (3, 1))
    one.close()


def picked_again(named):
    """Picked on another copy, and red for another reason when it was saved or copied into another design: what
    is remembered there is of the pick before."""
    for how in ("not saved", "saved red and opened", "copied red"):
        one = Design(4, 3, [(3, 2)], named)
        one.chamfer.Size = 30
        one.pick((1, 0))
        one.doc.recompute()
        one.look("picked again, too large", (1, 0), red=True)
        if how == "saved red and opened":
            one.reopened()
        elif how == "copied red":
            one.copied()
        one.set(Quantity_2=2)
        one.chamfer.Size = 0.5
        one.doc.recompute()
        one.look("picked again, %s" % how, (1, 0))
        one.close()


def copied(named):
    one = Design(4, 3, [(3, 2), (1, 0)], named).copied()
    one.set(Quantity=3)
    one.look("copied, one of two gone", (1, 0))
    one.set(Quantity=5, Spacing=10)
    one.look("copied, it is back", (3, 2), (1, 0))
    one.close()


def same_name(named):
    """Another design of the same name was open before, with other picks."""
    first = Design(4, 3, [(0, 1)], named)
    second = Design(4, 3, [(3, 2)], named, "Other").reopened()
    first = first.reopened()
    first.set(Quantity=3)
    first.look("beside another", (0, 1))
    name = first.doc.Name
    first.close()
    again = Design(4, 3, [(3, 1)], named).reopened()
    _print(again.doc.Name == name, "%s: the name is there again" % again.what, again.doc.Name)
    again.set(Quantity=2)
    again.look("one of the same name was open before", red=True)
    second.set(Quantity=2)
    second.look("the other one", red=True)
    again.close()
    second.close()


def undone(named):
    one = Design(3, 2, [(2, 0)], named)
    one.undone(Quantity_2=4)
    one.look("undone", (2, 0))
    one.set(Quantity=2)
    one.look("undone, then its copy gone", red=True)
    one.set(Quantity_2=5)
    one.look("undone, its copy still gone", red=True)
    one.close()
    two = Design(3, 2, [(0, 1), (2, 1)], named)
    two.undone(Quantity=5)
    two.set(Quantity_2=4)
    two.look("undone, a row more", (0, 1), (2, 1))
    two.set(Quantity=2, Spacing_2=15)
    two.look("undone, one of two gone", (0, 1))
    two.close()


def cancelled(named):
    """What a dialog's preview made of the picks is taken back by Cancel, and they follow their copy after it."""
    for corner in (False, True):
        one = Design(4, 3, [(3, 2)], named, corner=corner)
        one.cancelled(Quantity=3)
        one.look("cancelled", (3, 2))
        one.as_remembered("cancelled")
        one.moved(5)
        one.look("cancelled, then the first hole moved", (3, 2))
        one.set(Quantity=5)
        one.look("cancelled, then moved and one more", (3, 2))
        one.close()


def one_of_two(named):
    """The chamfer goes on without an edge that is gone: another copy is not that one."""
    one = Design(4, 2, [(0, 1), (2, 1)], named)
    one.set(Quantity=2)
    one.look("one of two gone", (0, 1))
    one.set(Quantity_2=4)
    one.look("one of two still gone", (0, 1))
    one.set(Quantity=3)
    one.look("both are there again", (0, 1), (2, 1))
    one.close()


def main():
    picks.install()
    doc_epoch.install()  # (as in the program)
    undo_fast.install()
    for case in (opened, red_when_saved, picked_again, copied, same_name, undone, cancelled, one_of_two):
        for named in NAMED:
            try:
                case(named)
            except Exception:
                import traceback

                _print(False, "%s ran" % case.__name__, " | ".join(traceback.format_exc().split("\n")[-6:]))
    _print(not pattern_copies._LOOKED and not pattern_copies._PICKED_AGAIN, "nothing is kept of closed designs")
    print("\ncopy picks check done %d" % _count[0], flush=True)
    sys.stdout.flush()
