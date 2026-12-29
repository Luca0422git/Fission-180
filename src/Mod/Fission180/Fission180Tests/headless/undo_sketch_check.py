# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo leaves alone what it has nothing to do with (real FreeCAD, no window; run by
Fission180Tests/unit/test_picks_renumbered_freecad.py). Prints "undo check BAD <what>" for every
failed check and "undo check done <n>" at the end.

A command on a sketch was cancelled (its changes taken back); some time later a step was made
and undone. FreeCAD then solved that sketch again and left it out of date, and everything
built on it was built again: Ctrl+Z of a joint rebuilt a whole housing (found 2026-12-22).
_built_after_an_undo and _open_sketch: what an Undo computes, and that nothing is computed twice.
"""

import FreeCAD as App
import Part
import Sketcher

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nundo check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _touched(doc):
    return [o.Name for o in doc.Objects if "Touched" in o.State]


class _Computed:
    """The names of the objects computed while the block runs."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_error):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _built_after_an_undo():
    """A design built after an Undo that could not vouch for its shapes is right from then on: the next Ctrl+Z
    builds nothing. (All the building did counted as changes, and every Undo and Redo after it built again.)"""
    from fission180 import sketch_mode, undo_fast

    doc = App.newDocument("UndoBuilt")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    copy = doc.addObject("Part::Offset", "Copy")
    copy.Source, copy.Value = box, 1
    doc.recompute()
    for length in (20, 30, 40):
        doc.openTransaction("Longer")
        box.Length = length
        doc.recompute()
        doc.commitTransaction()
    built, vouches = [], undo_fast.settle_without_rebuild
    try:
        undo_fast.settle_without_rebuild = lambda _doc, _sketch=None: False  # (as for a step it cannot vouch for)
        for _i in range(3):
            doc.undo()
            with _Computed() as computed:
                sketch_mode._up_to_date(doc)
            undo_fast.settle_without_rebuild = vouches
            built.append(sorted(set(computed.names)))
    finally:
        undo_fast.settle_without_rebuild = vouches
    size = (box.Shape.BoundBox.XLength, copy.Shape.BoundBox.XLength)
    _print(built == [["Box", "Copy"], [], []], "one build after an Undo, none after the next ones", built)
    _print(size[0] == 10 and abs(size[1] - 12) < 1e-6, "...and the shapes are the first ones", size)
    App.closeDocument(doc.Name)


def _open_sketch():
    """Ctrl+Z in an open sketch computes the sketch alone, also when the change undone is not the first one since it
    opened: that one started with the sketch out of date, and all that is made from it was built (2026-12-29)."""
    from fission180 import sketch_mode, undo_fast

    doc = App.newDocument("UndoOpenSketch")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
    size = sketch.addConstraint(Sketcher.Constraint("Radius", 0, 5.0))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    loose = doc.addObject("Part::Box", "Loose")
    on_it = doc.addObject("Part::Offset", "OnLoose")
    on_it.Source, on_it.Value = loose, 1
    doc.recompute()

    def change(radius, more=None):
        doc.openTransaction("Edit dimension")
        sketch.setDatum(size, App.Units.Quantity("%r mm" % radius))
        if more:
            more()
        doc.commitTransaction()

    def pressed(step):
        with _Computed() as computed:
            step()
            sketch_mode._up_to_date(doc)
        return sorted(set(computed.names))

    def radius(shape):
        return round(shape.BoundBox.XLength / 2, 6)

    def is_right(size_now, what):
        _print(radius(pad.Shape) == radius(body.Shape) == size_now, what, (radius(pad.Shape), radius(body.Shape)))

    editing, sketch_mode.editing_sketch = sketch_mode.editing_sketch, lambda: sketch
    try:
        change(6)
        change(7)
        made = pressed(doc.undo)
        _print(made == ["Sketch"], "Ctrl+Z in an open sketch computes it alone", made)
        _print(radius(sketch.Shape) == 6, "...as it is then", radius(sketch.Shape))
        is_right(5, "...and the part is as it was")
        _print("Pad" in _touched(doc), "...and waits", _touched(doc))
        made = pressed(doc.redo)
        _print(made == ["Sketch"] and radius(sketch.Shape) == 7, "Redo the same", (made, radius(sketch.Shape)))
        is_right(5, "...the part is still as it was")
        change(8)
        made = pressed(doc.undo)
        _print(made == ["Sketch"], "also when what is made from it waited already", made)
        sketch_mode.editing_sketch = lambda: None  # (Finish Sketch)
        doc.openTransaction("Recompute")
        doc.recompute()
        doc.commitTransaction()
        is_right(7, "the sketch closed: the part is as the sketch says")
        pressed(doc.undo)
        is_right(7, "...after Ctrl+Z of the building too")
        pressed(doc.undo)
        is_right(6, "...and after one more, the sketch closed")
        pressed(doc.undo)
        is_right(5, "...and as it was at first")
        pressed(doc.redo)
        is_right(6, "...and after Redo")

        sketch_mode.editing_sketch = lambda: sketch
        loose.Length = 20  # (something else is out of date as well when the change starts)
        change(9)
        pressed(doc.undo)
        wide = (loose.Shape.BoundBox.XLength, on_it.Shape.BoundBox.XLength)
        _print(wide[0] == 20 and abs(wide[1] - 22) < 1e-6, "another part out of date is computed with it", wide)

        def both(radius_now, length, loose_length=None):
            doc.openTransaction("Several things")
            sketch.setDatum(size, App.Units.Quantity("%r mm" % radius_now))
            pad.Length = length
            if loose_length:
                loose.Length = loose_length
            doc.commitTransaction()

        def closed(radius_now, length, what):
            sketch_mode.editing_sketch = lambda: None
            doc.recompute()
            sketch_mode.editing_sketch = lambda: sketch
            got = radius(body.Shape), round(body.Shape.BoundBox.ZLength, 6), on_it.Shape.BoundBox.XLength
            _print(got[:2] == (radius_now, length) and abs(got[2] - loose.Length.Value - 2) < 1e-6, what, got)

        # one Ctrl+Z that takes back a change of the sketch and of a step made from it, or of one that is not
        both(7, 11)
        both(8, 12)
        pressed(doc.undo)
        closed(7, 11, "a change of the sketch and of its step taken back: right once the sketch closes")
        both(7.5, 13, 30)
        both(8, 14, 40)
        pressed(doc.undo)
        closed(7.5, 13, "...and with a part beside it")
        _print(loose.Length.Value == 30, "...which is as it was", loose.Length.Value)
    finally:
        sketch_mode.editing_sketch = editing
        App.closeDocument(doc.Name)


def _closed_after_an_undo():
    """A change in an open sketch, another one, Ctrl+Z of that, Finish Sketch. The Ctrl+Z after it takes back the first
    change and what was built from it, but no undo step holds the shape of the sketch, which was computed alone: only
    the sketch is computed (all that is made from it was; 2026-12-29)."""
    from fission180 import sketch_mode, undo_fast

    doc = App.newDocument("UndoClosedAfter")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
    size = sketch.addConstraint(Sketcher.Constraint("Radius", 0, 5.0))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    copy = doc.addObject("Part::Offset", "Copy")
    copy.Source, copy.Value = body, 1
    doc.recompute()

    def change(radius):
        doc.openTransaction("Edit dimension")
        sketch.setDatum(size, App.Units.Quantity("%r mm" % radius))
        doc.commitTransaction()

    def pressed(step, times=1):
        with _Computed() as computed:
            for _ in range(times):
                step()
            if not undo_fast.settle_without_rebuild(doc):
                with undo_fast.rebuilding(doc):
                    doc.recompute()
        return sorted(set(computed.names))

    def is_right(wanted, what):
        found = [round(o.Shape.BoundBox.XLength / 2, 6) for o in (sketch, pad, body)]
        found += [round(f.Surface.Radius, 6) for f in copy.Shape.Faces if isinstance(f.Surface, Part.Cylinder)]
        _print(found == [wanted] * 3 + [wanted + 1] and not _touched(doc), what, (found, _touched(doc)))

    editing, sketch_mode.editing_sketch = sketch_mode.editing_sketch, lambda: sketch
    try:
        change(6)
        change(7)
        doc.undo()
        sketch_mode._up_to_date(doc)
        sketch_mode.editing_sketch = lambda: None  # (Finish Sketch)
        doc.openTransaction("Recompute")
        doc.recompute()
        doc.commitTransaction()
        is_right(6, "Ctrl+Z in a sketch, and the sketch closed")
        for once in ("", ", once more"):
            made = pressed(doc.undo, 2)  # (what was built and the change it was built for: one Ctrl+Z)
            _print(made == ["Sketch"], "Ctrl+Z after it computes the sketch alone" + once, made)
            is_right(5, "...and all is as it was at first")
            made = pressed(doc.redo, 2)
            _print(made == ["Sketch"], "Ctrl+Y the same" + once, made)
            is_right(6, "...and all is as it was before it")
        pad.Length = 12  # (a change no undo step holds: now the design has to be built)
        doc.recompute()
        made = pressed(doc.undo, 2)
        _print("Copy" in made, "after a change outside the undo steps the design is built", made)
        is_right(5, "...and right")
        _print(round(body.Shape.BoundBox.ZLength, 6) == 12, "...with that change", body.Shape.BoundBox.ZLength)
    finally:
        sketch_mode.editing_sketch = editing
        App.closeDocument(doc.Name)


def _not_recorded():
    """A transaction nobody recorded stands between two others: its Undo builds the design once, and the older one is
    vouched for all the same."""
    from fission180 import undo_fast

    doc = App.newDocument("UndoNotRecorded")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    copy = doc.addObject("Part::Offset", "Copy")
    copy.Source, copy.Value = box, 1
    doc.recompute()
    watch = undo_fast._observer["app"]
    try:
        for length, recorded in ((20, True), (30, False), (40, True)):
            if not recorded:
                App.removeDocumentObserver(watch)
            doc.openTransaction("Longer")
            box.Length = length
            if not recorded:
                App.addDocumentObserver(watch)
            doc.recompute()
            doc.commitTransaction()
        for step, length, builds in (("undo", 30, False), ("undo", 20, True), ("undo", 10, False),
                                     ("redo", 20, False), ("redo", 30, True), ("redo", 40, False)):  # fmt: skip
            getattr(doc, step)()
            fast = undo_fast.settle_without_rebuild(doc)
            if not fast:
                with undo_fast.rebuilding(doc):
                    doc.recompute()
            wide = box.Shape.BoundBox.XLength, copy.Shape.BoundBox.XLength
            _print(fast is not builds, "%s to %d: %s" % (step, length, "built once" if builds else "nothing built"))
            _print(wide[0] == length and abs(wide[1] - length - 2) < 1e-6, "...and right", wide)
    finally:
        App.closeDocument(doc.Name)


def _area_notes():
    """The note on a step about the sketch areas it is made from follows the sketch as the open sketch is computed
    alone. That is no change that makes the next Ctrl+Z build the design, and an Undo leaves the note as it was."""
    from fission180 import sketch_area_id, sketch_mode, undo_fast

    sketch_area_id.install()
    doc = App.newDocument("UndoAreaNotes")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    for x in (0, 6):  # (two circles that overlap: three areas)
        sketch.addGeometry(Part.Circle(V(x, 0, 0), V(0, 0, 1), 5), False)
    size = sketch.addConstraint(Sketcher.Constraint("Radius", 0, 5.0))
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = (sketch, ["InternalFace1"]), 10
    doc.recompute()
    loose = doc.addObject("Part::Box", "Loose")
    doc.recompute()

    def step(name, work, build=False):
        doc.openTransaction(name)
        work()
        if build:
            doc.recompute()
        doc.commitTransaction()

    def pressed(work):
        with _Computed() as computed:
            work()
            sketch_mode._up_to_date(doc)
        return sorted(set(computed.names))

    def now():
        return getattr(pad, undo_fast.AREA_NOTE, ""), round(pad.Shape.Volume, 6), round(sketch.Shape.Length, 6)

    def radius(value):
        return lambda: sketch.setDatum(size, App.Units.Quantity("%r mm" % value))

    editing = sketch_mode.editing_sketch
    try:
        step("Longer", lambda: setattr(loose, "Length", 20), True)
        first = now()
        _print("InternalFace1" in first[0], "the step has a note about its area", first)
        sketch_mode.editing_sketch = lambda: sketch
        step("Edit dimension", radius(5.5))
        step("Edit dimension", radius(6))
        made = pressed(doc.undo)
        _print(made == ["Sketch"] and now()[0] != first[0], "Ctrl+Z in the sketch: the note follows it", (made, now()))
        sketch_mode.editing_sketch = lambda: None  # (Finish Sketch)
        step("Recompute", lambda: None, True)
        built = now()
        _print(built[1] != first[1], "the sketch closed: the step is as the sketch says", (built, first))
        for _round in range(2):
            pressed(doc.undo)  # (the building)
            made = pressed(doc.undo)
            _print(now() == first, "after Ctrl+Z of the change all is as it was, the note too", (now(), first))
            made = pressed(doc.undo)
            _print(made == [], "the Ctrl+Z before it builds nothing", made)
            _print(now() == first and loose.Shape.BoundBox.XLength == 10, "...and is right", (now(), first))
            for _i in range(3):
                pressed(doc.redo)
            _print(now() == built, "after Redo of all three it is as it was built", (now(), built))
    finally:
        sketch_mode.editing_sketch = editing
        App.closeDocument(doc.Name)


def main():
    from fission180 import undo_fast

    undo_fast.install()
    doc = App.newDocument("UndoSketch")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        points = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
        for a, b in zip(points, points[1:] + points[:1]):
            sketch.addGeometry(Part.LineSegment(a, b), False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10
        doc.recompute()

        def cancelled():
            doc.openTransaction("Cancelled")
            sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)
            doc.abortTransaction()

        def undo_of_a_new_step():
            doc.openTransaction("Another step")
            box = doc.addObject("Part::Box", "Box")
            doc.recompute()
            doc.commitTransaction()
            assert box is not None
            doc.undo()

        cancelled()
        doc.recompute()
        volume = pad.Shape.Volume
        _print(not _touched(doc), "up to date after the cancelled command", _touched(doc))
        undo_of_a_new_step()
        _print("Sketch" not in _touched(doc), "the sketch is left alone by another step's Undo", _touched(doc))
        _print(abs(volume - 12000) < 1e-6 and sketch.GeometryCount == 4, "nothing changed", volume)
        doc.redo()
        _print("Sketch" not in _touched(doc), "...and by its Redo", _touched(doc))
        doc.undo()

        doc.openTransaction("Hole")
        sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)
        doc.recompute()
        doc.commitTransaction()
        cancelled()
        doc.undo()
        _print(sketch.GeometryCount == 4, "the Undo of an edit of the sketch", sketch.GeometryCount)
        doc.recompute()
        _print(abs(pad.Shape.Volume - 12000) < 1e-6, "...gives the part back", pad.Shape.Volume)

        cancelled()
        sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)  # (not computed yet)
        undo_of_a_new_step()
        _print("Sketch" in _touched(doc), "a sketch out of date before the Undo stays so", _touched(doc))
        doc.recompute()
        _print(pad.Shape.Volume < 11990, "...and is computed", pad.Shape.Volume)
    finally:
        App.closeDocument(doc.Name)
    _built_after_an_undo()
    _open_sketch()
    _area_notes()
    _not_recorded()
    _closed_after_an_undo()
    print("\nundo check done %d" % _count[0], flush=True)
