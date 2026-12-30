# SPDX-License-Identifier: LGPL-2.1-or-later
"""All that hangs on a dialog's step, computed a few steps at a time (fission180/rest_in_turns.py), comes out as in one
recompute: the same shapes, the same steps in error, each step computed once, the picks of the later steps where they
were, and nothing after the history marker; also when other values break in, or Cancel. (Real FreeCAD, no window; run by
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
    doc.UndoMode = 1
    first = doc.addObject("PartDesign::Body", "Body")
    box = first.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    before = first
    for k in range(BODIES):
        body = doc.addObject("PartDesign::Body", "Next%d" % k)
        body.BaseFeature = before  # (its first step: a copy of the body before)
        body.Group[0].Label = "Copy%d" % k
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
    """As a dialog does it. meanwhile(number of the piece that follows) at each stop: False ends it there."""
    from fission180 import piecewise, preview, rest_in_turns

    whole = rest_in_turns.Whole()
    whole.begin(doc)
    try:
        if piecewise.finish(rest_in_turns.alone(doc, step)):
            for number, _ in enumerate(rest_in_turns.ahead(doc, whole), 1):
                if meanwhile(number) is False:
                    return False
        preview.recompute(doc)
        return True
    finally:
        whole.end()


def same_as_in_one():
    from fission180 import preview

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
        _say(max(map(len, some.calls)) <= len(wanted) / 2 and len(some.calls) >= 5, "a few steps in each call", some.calls)
        _say(not some.calls[-1], "nothing is left for the recompute at the end", some.calls[-1])
    finally:
        App.closeDocument(doc.Name)


def three_numbers():
    """Three values typed quickly: the first two are dropped, each at another place."""
    from fission180 import preview, rest_in_turns

    doc, box = _design()
    size, rest_in_turns.PIECE_S = rest_in_turns.PIECE_S, 1e-9  # (one step in each piece)
    try:
        want = {}
        for value in (44, 47, 50, 40):
            box.Length = value
            preview.recompute(doc)
            want[value] = _shapes(doc)
        _say(len({str(shapes) for shapes in want.values()}) == 4, "the values matter")
        box.Length = 50
        with Calls() as every:
            _in_turns(doc, box)
        pieces = len(every.calls) - 2  # (but for the dialog's own step and the recompute at the end)
        _say(pieces >= 3 * BODIES - 1, "a piece for each step", every.calls)
        for first in range(1, pieces):
            second = pieces - first
            box.Length = 40
            preview.recompute(doc)
            ended = []
            for value, stop in ((44, first), (47, second), (50, None)):
                box.Length = value
                ended.append(_in_turns(doc, box, lambda number, stop=stop: number != stop))
            what = "44 dropped before piece %d, 47 before piece %d, then 50" % (first, second)
            _say(ended == [False, False, True], what + ": dropped there", ended)
            _say(_shapes(doc) == want[50], what + ": as in one recompute", (_shapes(doc), want[50]))
        # OK takes what is left in one go
        box.Length = 44
        _in_turns(doc, box, lambda number: number < 3)
        preview.recompute(doc)
        _say(_shapes(doc) == want[44], "the rest in one recompute: the same", (_shapes(doc), want[44]))
        # Cancel
        for stop in (1, 2, pieces - 1):
            doc.openTransaction("a dialog")
            box.Length = 50
            _in_turns(doc, box, lambda number: number != stop)
            _say(_shapes(doc) != want[44], "Cancel before piece %d: some of it was computed" % stop)
            preview.end_transaction(doc, abort=True)
            preview.recompute_changed(doc)
            _say(_shapes(doc) == want[44], "Cancel before piece %d: all is back" % stop, (_shapes(doc), want[44]))
    finally:
        rest_in_turns.PIECE_S = size
        App.closeDocument(doc.Name)


def one_fails():
    """A chamfer that is too large: of a step in the middle, then of the dialog's own."""
    from fission180 import preview

    doc, box = _design()
    try:

        def chamfer(body, step):
            obj = doc.getObject(body).newObject("PartDesign::Chamfer", "Chamfer")
            obj.Base, obj.Size = (doc.getObject(step), ["Edge1"]), 1
            preview.recompute(doc)
            return obj

        own, later = chamfer("Body", "Box"), chamfer("Next2", "Cut2")
        doc.getObject("Cut0").Placement.Base.y = 4  # (clear of the edges)
        preview.recompute(doc)
        _say(own.isValid() and later.isValid(), "chamfers that fit", (own.State, later.State))
        for wrong in (later, own):
            results = []
            for how in (preview.recompute, lambda doc: _in_turns(doc, own)):
                own.Size = later.Size = 1
                preview.recompute(doc)
                own.Size = 2
                wrong.Size = 100
                how(doc)
                results.append(_shapes(doc))
            what = "the dialog's own step" if wrong is own else "a step in the middle"
            _say(results[0][wrong.Name][1], "%s: too large, so in error" % what, results[0][wrong.Name])
            _say(results[0] == results[1], "%s in error, and what stands on it, as in one recompute" % what, results)
            own.Size, later.Size = 2, 1
            _in_turns(doc, own)
            after = _shapes(doc)
            _say(not any(state[1] or state[2] for state in after.values()), "%s: whole again" % what, after)
        own.Size = 1
        preview.recompute(doc)
        own.Size = 2
        preview.recompute(doc)
        _say(_shapes(doc) == after, "...and as in one recompute", (_shapes(doc), after))
    finally:
        App.closeDocument(doc.Name)


def after_the_marker():
    """What waits while an earlier step is edited is not computed."""
    from fission180 import preview

    doc, box = _design()
    try:
        late = {o.Name for o in doc.Objects if o.Name[-1:] in "234"} | {
            o.Name for o in doc.Objects if o.Label[-1:] in "234"
        }
        preview._HELD[doc.Name] = set(late)
        box.Length = 44
        with Calls() as some:
            _in_turns(doc, box)
        _say(not late & set(some.steps()), "nothing after the marker is computed", (late, some.steps()))
        _say("Next1" in some.steps(), "all before it is", some.steps())
    finally:
        preview._HELD.pop(doc.Name, None)
        App.closeDocument(doc.Name)


def settled_at_the_end():
    """What mends a design after a recompute (timeline_ops.settle) looks at it once, when it is whole."""
    from fission180 import in_pieces, timeline_ops

    doc, box = _design()
    line, settled = [], []
    guard = timeline_ops.RecomputeGuard(lambda fn, ms=0: line.append(fn))
    settle, timeline_ops.settle = timeline_ops.settle, lambda doc: settled.append(_shapes(doc))

    def turns():
        for fn in [line.pop(0) for _ in line[:]]:
            fn()

    App.addDocumentObserver(guard)
    try:
        for asked_before in (False, True):
            what = "a settling asked for before" if asked_before else "none asked for before"
            if asked_before:
                box.Length = 41
                doc.recompute()
                _say(len(line) == 1, "%s: a recompute asks" % what, len(line))
            box.Length = 44 if box.Length.Value != 44 else 45
            asked = []

            def between(_number):
                asked.append(len(line))
                turns()

            _in_turns(doc, box, between)
            _say(len(asked) >= 4 and set(asked) == {int(asked_before)}, "%s: no piece asks for one" % what, asked)
            _say(not settled, "%s: nothing is settled between the pieces" % what, len(settled))
            turns()
            _say(settled == [_shapes(doc)], "%s: once, when all is there" % what, len(settled))
            _say(not line and not in_pieces.going(), "%s: nothing is left" % what, (line, in_pieces.going()))
            settled[:] = []
    finally:
        App.removeDocumentObserver(guard)
        timeline_ops.settle = settle
        App.closeDocument(doc.Name)


def joints_last():
    """A joint between two parts that change is computed when both are there."""
    from fission180 import preview, rest_in_turns
    from Fission180Tests.headless.assembly_hunt_check import boxes, joined

    doc, (a, b, lead) = boxes(3)
    try:
        joint = joined(doc, "rigid", a, b)
        for part in (a, b):
            part.setExpression("Height", "%s.Length" % lead.Name)
        doc.recompute()

        def places():
            at = [a.Placement, b.Placement, joint.Placement1, joint.Placement2]
            return [tuple(round(x, 6) for x in tuple(place.Base) + place.Rotation.Q) for place in at]

        for value in (12, 14):
            lead.Length = value
            preview.recompute(doc)
            want, lead.Length = places(), 10
            preview.recompute(doc)
            start = places()
            _say(start != want, "joint: at %d it meets elsewhere" % value, want)
            lead.Length, seen = value, []
            with Calls() as some:
                _in_turns(doc, lead, lambda _number: seen.append(places()))
            _say(places() == want, "joint: %d as in one recompute" % value, (places(), want))
            _say(seen and all(at == start for at in seen), "joint: it stays where it was until the last recompute", (start, seen))
            before = [name for call in some.calls[:-1] for name in call]
            _say(joint.Name not in before, "joint: left to the last recompute", some.calls)
            _say(joint.isValid(), "joint: it holds", joint.State)
        _say(rest_in_turns.waiting(doc) == [], "joint: nothing waits any more", rest_in_turns.waiting(doc))
    finally:
        App.closeDocument(doc.Name)


def picks_stay():
    """A chamfer, a fillet and a reference on edges that are numbered anew by a step computed pieces before them."""
    from fission180 import preview, rest_in_turns
    from Fission180Tests.headless import picks_renumbered_check as renumbered

    def bad(ok, what, detail=""):
        _say(ok, "picks: " + what, detail)

    def in_turns(doc):
        _in_turns(doc, doc.getObject("Block"))

    def cancelled(doc):
        """Typed, dropped in the middle, Cancel; then typed once more."""
        block, picked = doc.getObject("Block"), [doc.getObject(name) for name in ("Chamfer", "Fillet")]
        new = list(block.Corners)
        block.Corners = [App.Vector(*at) for at in ((0, 0, 0), (45, 0, 0), (45, 30, 0), (0, 30, 0))]
        doc.recompute()
        before = [obj.Base[1] for obj in picked], _shapes(doc)
        for stop in (1, 2, 3, 4):
            doc.openTransaction("a dialog")
            block.Corners = new
            _in_turns(doc, block, lambda number: number != stop)
            preview.end_transaction(doc, abort=True)
            preview.recompute_changed(doc)
            after = [obj.Base[1] for obj in picked], _shapes(doc)
            _say(before == after, "picks: Cancel before piece %d: picks, shapes and errors are back" % stop, (before, after))
        block.Corners = new
        _in_turns(doc, block)

    was, renumbered._print = renumbered._print, bad
    size, rest_in_turns.PIECE_S = rest_in_turns.PIECE_S, 1e-9  # (one step in each piece)
    try:
        for radius in (3.0, 40.0):
            moved = renumbered.in_pieces("in turns", in_turns, radius)
            _say(moved >= 2, "picks: the picked elements get other numbers", moved)
        renumbered.in_pieces("after a Cancel", cancelled, 3.0)
    finally:
        renumbered._print, rest_in_turns.PIECE_S = was, size


def main():
    from fission180 import doc_epoch, picks

    picks.install()
    doc_epoch.install()
    for check in (same_as_in_one, three_numbers, one_fails, after_the_marker, settled_at_the_end, joints_last, picks_stay):
        try:
            check()
        except Exception as exc:
            _say(False, "%s: ran" % check.__name__, repr(exc))
    print("\nrest check done %d, %d failed" % tuple(_count), flush=True)
    if _count[1]:
        raise SystemExit(1)
