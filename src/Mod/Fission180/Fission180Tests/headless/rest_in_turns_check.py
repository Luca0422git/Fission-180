# SPDX-License-Identifier: LGPL-2.1-or-later
"""All that hangs on a dialog's step, computed a few steps at a time (fission180/rest_in_turns.py), comes out as in one
recompute: the same shapes, the same steps in error, each step computed once, the picks of the later steps where they
were, and nothing after the history marker. (Real FreeCAD, no window; run by
Fission180Tests/unit/test_rest_in_turns_freecad.py.) Prints "rest check BAD <what>" for every failed check, and at the end
"rest check done <n>, <m> failed".

    freecadcmd -c "from Fission180Tests.headless import rest_in_turns_check; rest_in_turns_check.main()"
"""

import FreeCAD as App

_count = [0, 0]
BODIES = 5


def _say(ok, what, detail=""):
    _count[0] += 1
    _count[1] += not ok
    print("\nrest check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


class Calls:
    """Which steps are computed in which call of doc.recompute()."""

    def __init__(self):
        self.calls, self._now = [], []

    def slotRecomputedObject(self, obj):
        self._now.append(obj.Name)

    def slotRecomputedDocument(self, _doc):
        self.calls.append(self._now)
        self._now = []

    def __enter__(self):
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_):
        App.removeDocumentObserver(self)

    def steps(self):
        return [name for call in self.calls for name in call]


def _design():
    """A block, and after it BODIES more bodies in a row, each made of the one before it with a step of its own."""
    doc = App.newDocument("RestInTurns")
    first = doc.addObject("PartDesign::Body", "Body")
    box = first.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    before = first
    for k in range(BODIES):
        body = doc.addObject("PartDesign::Body", "Next%d" % k)
        copy = body.newObject("PartDesign::SubShapeBinder", "Copy%d" % k)
        copy.Support = [(before, ("",))]
        body.Tip = copy
        doc.recompute()
        cut = body.newObject("PartDesign::SubtractiveBox", "Cut%d" % k)
        cut.Length, cut.Width, cut.Height = 3, 3, 50
        cut.Placement.Base = App.Vector(5 * k + 2, 2, -5)
        before = body
        doc.recompute()
    return doc, box


def _shapes(doc):
    found = {}
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        size = None if shape is None or shape.isNull() else (len(shape.Faces), round(shape.Area, 6), round(shape.Volume, 6))
        found[obj.Name] = (size, "Invalid" in obj.State, "Touched" in obj.State)
    return found


def _in_turns(doc, step, meanwhile=lambda number: None):
    """As a dialog does it: the steps computed at each stop. meanwhile(number of stops): False ends it there."""
    from fission180 import preview, rest_in_turns

    whole = rest_in_turns.Whole()
    whole.begin(doc)
    try:
        if rest_in_turns.alone(doc, step):
            for number, _ in enumerate(rest_in_turns.ahead(doc), 1):
                if meanwhile(number) is False:
                    return False
        preview.recompute(doc)
        return True
    finally:
        whole.end()


def same_as_in_one():
    from fission180 import preview, rest_in_turns

    doc, box = _design()
    try:
        box.Length = 44
        with Calls() as one:
            preview.recompute(doc)
        want, wanted = _shapes(doc), sorted(one.steps())
        _say(len(wanted) >= 3 * BODIES, "one recompute has much to do", wanted)
        box.Length = 40
        preview.recompute(doc)
        _say(_shapes(doc) != want, "the value matters")
        box.Length = 44
        with Calls() as some:
            _in_turns(doc, box)
        _say(_shapes(doc) == want, "the same shapes and states", (_shapes(doc), want))
        _say(sorted(some.steps()) == wanted, "each step is computed once", (some.calls, wanted))
        most = max(map(len, some.calls))
        _say(most <= rest_in_turns.MOST, "a few steps in each call", some.calls)
        _say(not some.calls[-1], "nothing is left for the recompute at the end", some.calls[-1])

        # another value comes in between two calls
        box.Length = 50
        ended = _in_turns(doc, box, lambda number: number < 3)
        _say(ended is False and _shapes(doc) != want, "dropped in the middle", ended)
        box.Length = 44
        _in_turns(doc, box)
        _say(_shapes(doc) == want, "begun anew with the next value: the same", (_shapes(doc), want))
        box.Length = 50
        _in_turns(doc, box, lambda number: number < 3)
        preview.recompute(doc)
        rest = _shapes(doc)
        box.Length = 44
        preview.recompute(doc)
        box.Length = 50
        preview.recompute(doc)
        _say(rest == _shapes(doc), "dropped, then the rest in one recompute: the same", (rest, _shapes(doc)))
    finally:
        App.closeDocument(doc.Name)


def one_fails():
    """A step in the middle that cannot be built."""
    from fission180 import preview

    doc, box = _design()
    try:
        cut = doc.getObject("Cut2")
        results = []
        for how in (preview.recompute, lambda doc: _in_turns(doc, box)):
            box.Length, cut.Length = 40, 3
            preview.recompute(doc)
            box.Length, cut.Length = 44, 0
            how(doc)
            results.append(_shapes(doc))
        _say(results[0]["Cut2"][1], "a step without a size is in error", results[0]["Cut2"])
        _say(results[0] == results[1], "in error, and what stands on it, as in one recompute", results)
        cut.Length = 3
        _in_turns(doc, box)
        _say(not any(state[1] for state in _shapes(doc).values()), "whole again", _shapes(doc))
        for wrong in (0, 44):  # (the dialog's own step)
            box.Length = wrong
            _in_turns(doc, box)
            _say(box.isValid() == bool(wrong), "the dialog's step with %d" % wrong, box.State)
        last = doc.getObject("Next%d" % (BODIES - 1))
        _say(abs(last.Shape.BoundBox.XMax - 44) < 1e-6, "all follows the first value that is right", last.Shape.BoundBox)
    finally:
        App.closeDocument(doc.Name)


def after_the_marker():
    """What waits while an earlier step is edited is not computed."""
    from fission180 import preview

    doc, box = _design()
    try:
        late = {o.Name for o in doc.Objects if o.Name[-1:] in "234"}
        preview._HELD[doc.Name] = set(late)
        box.Length = 44
        with Calls() as some:
            _in_turns(doc, box)
        _say(not late & set(some.steps()), "nothing after the marker is computed", some.steps())
        _say("Next1" in some.steps(), "all before it is", some.steps())
        preview._HELD.pop(doc.Name)
    finally:
        preview._HELD.pop(doc.Name, None)
        App.closeDocument(doc.Name)


def picks_stay():
    """A chamfer, a fillet and a reference on edges that are numbered anew by a step computed calls before them."""
    from fission180 import rest_in_turns
    from Fission180Tests.headless import picks_renumbered_check as renumbered

    def bad(ok, what, detail=""):
        _say(ok, "picks: " + what, detail)

    was, renumbered._print = renumbered._print, bad
    most, rest_in_turns.MOST = rest_in_turns.MOST, 1
    try:
        for radius in (3.0, 40.0):
            moved = renumbered.in_pieces("in turns", lambda doc: _in_turns(doc, doc.getObject("Block")), radius)
            _say(moved >= 2, "picks: the picked elements get other numbers", moved)
    finally:
        renumbered._print, rest_in_turns.MOST = was, most


def main():
    from fission180 import doc_epoch, picks

    picks.install()
    doc_epoch.install()
    for check in (same_as_in_one, one_fails, after_the_marker, picks_stay):
        try:
            check()
        except Exception as exc:
            _say(False, "%s: ran" % check.__name__, repr(exc))
    print("\nrest check done %d, %d failed" % tuple(_count), flush=True)
