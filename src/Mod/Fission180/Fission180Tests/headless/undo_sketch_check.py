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


def _two_turns():
    """Ctrl+Z of a curve and the constraints glued to it, in the open sketch: the curve is gone in one turn, the
    sketch computed in the next (both in one stood still for 0.6 s in a big sketch). With no sketch open, at once."""
    from fission180 import sketch_mode

    doc = App.newDocument("UndoTwoTurns")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    waiting = []
    editing, go_on = sketch_mode.editing_sketch, sketch_mode._go_on
    sketch_mode._go_on = lambda name, step, wait_ms=0: waiting.append((name, step))

    def line(at):
        doc.openTransaction("Add sketch line")
        sketch.addGeometry(Part.LineSegment(V(at, 20, 0), V(at, 30, 0)), False)
        doc.commitTransaction()
        doc.openTransaction(sketch_mode.INFER_STEP)
        sketch.addConstraint(Sketcher.Constraint("Vertical", sketch.GeometryCount - 1))
        doc.commitTransaction()

    def step(undo):
        """What Ctrl+Z (Ctrl+Y) does: FreeCAD's own step, then the glued one."""
        doc.undo() if undo else doc.redo()
        sketch_mode._one_more_step(doc.Name, undo)

    def next_turns():
        with _Computed() as computed:
            while waiting:
                name, fn = waiting.pop(0)
                fn(name)
        return sorted(set(computed.names))

    try:
        sketch_mode.editing_sketch = lambda: sketch
        line(20), line(22)
        for undo, left in ((True, 2), (False, 3)):
            with _Computed() as computed:
                step(undo)
            what = "Ctrl+Z" if undo else "Redo"
            _print(sketch.GeometryCount == left, "%s takes the line with its constraint" % what, sketch.GeometryCount)
            _print(not computed.names and len(waiting) == 1, "...and computes nothing yet", computed.names)
            made = next_turns()
            _print(made == ["Sketch"] and len(sketch.Shape.Edges) == left, "...the sketch in the next turn", made)
        step(True), step(True)  # (the second before anything was computed)
        next_turns()
        _print(len(sketch.Shape.Edges) == sketch.GeometryCount == 1, "two in a row: as after both", sketch.GeometryCount)
        sketch_mode.editing_sketch = lambda: None  # (Finish Sketch)
        doc.recompute()
        step(False)
        _print(not waiting and len(sketch.Shape.Edges) == 2, "with no sketch open it is computed at once", len(waiting))
    finally:
        sketch_mode.editing_sketch, sketch_mode._go_on = editing, go_on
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


def _is_right(doc, objects, what):
    """Everything is as it comes out when all of it is computed anew."""
    from fission180 import undo_fast

    def now():
        return [(o.Name, getattr(o, "Profile", None) and o.Profile[1], round(o.Shape.Volume, 6),
                 round(o.Shape.Length, 6), o.Shape.ElementMapSize) for o in objects]  # fmt: skip

    waits, was = _touched(doc), now()
    counted = undo_fast.ledger(doc.Name).seq
    for obj in doc.Objects:
        obj.touch()
    with undo_fast.rebuilding(doc):
        doc.recompute()
    undo_fast.ledger(doc.Name).seq = counted
    _print(not waits and was == now(), what, (waits, was, now()))


def _more_than_areas(around):
    """What a step takes from a sketch besides its areas counts as well: a Revolve around a line of the sketch, and
    an Extrude as long as a dimension of it says. That line, that dimension changed, a line drawn beside it, Finish
    Sketch, Ctrl+Z: the areas are the very same ones, and the step is built. `around`: the Revolve, else the Extrude
    (one at a time: what is built on a step that is built is built anyway)."""
    from fission180 import undo_fast

    doc = App.newDocument("UndoMoreThanAreas")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    sketch.addGeometry(Part.Circle(V(20, 0, 0), V(0, 0, 1), 5), False)
    sketch.addGeometry(Part.LineSegment(V(0, -10, 0), V(0, 10, 0)), True)
    for point in (1, 2):
        where = sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 1, point, 0.0))
        sketch.renameConstraint(where, "End%d" % point)
    sketch.addGeometry(Part.LineSegment(V(0, 40, 0), V(6, 40, 0)), True)
    sketch.renameConstraint(sketch.addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, 6.0)), "Long")
    doc.recompute()
    step = body.newObject("PartDesign::Revolution" if around else "PartDesign::Pad", "Step")
    step.Profile = (sketch, ["InternalFace1"])
    if around:
        step.ReferenceAxis, step.Angle = (sketch, ["Axis0"]), 360
    else:
        step.setExpression("Length", "Sketch.Constraints.Long")
    doc.recompute()
    doc.recompute()
    doc.clearUndos()

    def changed(work):
        doc.openTransaction("Edit sketch")
        work()
        doc.commitTransaction()

    def to(value, *names):
        return lambda: [sketch.setDatum(name, App.Units.Quantity("%s mm" % value)) for name in names]

    def lies():  # (how far the ring reaches, or how high the disk is)
        box = step.Shape.optimalBoundingBox(False)
        return round(box.XMin if around else box.ZMax, 3)

    names, value, was, then = (("End1", "End2"), 1, -25, -23) if around else (("Long",), 8, 6, 8)
    try:
        _print(lies() == was and step.isValid(), "a design to try it on", lies())
        changed(to(value, *names))
        changed(lambda: sketch.addGeometry(Part.LineSegment(V(40, 0, 0), V(50, 0, 0)), False))
        changed(doc.recompute)
        _print(lies() == then, "%s of the sketch changed" % names[0], lies())
        for times, wanted in ((2, then), (1, was)):
            for _ in range(times):
                doc.undo()
            if not undo_fast.settle_without_rebuild(doc):
                with undo_fast.rebuilding(doc):
                    doc.recompute()
            _print(lies() == wanted, "...Ctrl+Z: what takes more than areas is built", (lies(), wanted))
            _is_right(doc, (sketch, step, body), "...and all is right")
    finally:
        App.closeDocument(doc.Name)


def _beside_the_areas(between):
    """Lines drawn in a sketch beside the areas the part is made of, one after the other, and Finish Sketch. Each
    Ctrl+Z and Ctrl+Y after it computes the sketch alone (the state between two lines was never built, and all that
    is on the sketch was built again each time, 2026-12-30). An area that is changed is built, with what is on it.
    `between`: after each change another one, taken back while the sketch is open: it is computed alone then, and its
    areas are newer than those the part is made of."""
    from fission180 import built_from, picks, sketch_area_id, sketch_external, sketch_mode, undo_fast

    sketch_area_id.install()
    picks.install()  # (a sketch on a face finds that face again)
    doc = App.newDocument("UndoBesideAreas")
    doc.UndoMode = 1
    other = doc.addObject("PartDesign::Body", "Other").newObject("PartDesign::AdditiveBox", "Block")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
    sketch.addGeometry(Part.Circle(V(20, 0, 0), V(0, 0, 1), 5), False)
    size = sketch.addConstraint(Sketcher.Constraint("Radius", 0, 5.0))
    sketch.addConstraint(Sketcher.Constraint("Radius", 1, 5.0))
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    first = next(i for i, face in enumerate(sketch.InternalShape.Faces, 1) if abs(face.BoundBox.Center.x) < 1)
    pad.Profile, pad.Length = (sketch, ["InternalFace%d" % first]), 10
    doc.recompute()
    on_it = body.newObject("Sketcher::SketchObject", "OnIt")
    on_it.AttachmentSupport, on_it.MapMode = [(pad, "Face3")], "FlatFace"
    on_it.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 2), False)
    hole = body.newObject("PartDesign::Pocket", "Hole")
    hole.Profile, hole.Length = on_it, 3
    drawn_from = body.newObject("Sketcher::SketchObject", "DrawnFrom")  # (an edge of the sketch taken over in another)
    drawn_from.addExternal(sketch.Name, "Edge2")
    doc.recompute()
    doc.recompute()
    doc.clearUndos()

    def drawn(work, between=between):
        doc.openTransaction("Add sketch line")
        work()
        doc.commitTransaction()
        if between:
            drawn(line(60), False)
            editing, sketch_mode.editing_sketch = sketch_mode.editing_sketch, lambda: sketch
            try:
                pressed(doc.undo, settle=lambda: sketch_mode._up_to_date(doc))
            finally:
                sketch_mode.editing_sketch = editing

    def finished(red=()):
        doc.openTransaction("Sketch recompute")
        doc.recompute()
        doc.commitTransaction()
        found = [obj.Name for obj in doc.Objects if not obj.isValid()]
        if found != list(red):
            _print(False, "the design of this check is sound", found)

    def line(y):
        return lambda: sketch.addGeometry(Part.LineSegment(V(40, y, 0), V(50, y, 0)), False)

    def circle(x):  # (a new area: the others may get other numbers)
        return lambda: sketch.addGeometry(Part.Circle(V(x, 30, 0), V(0, 0, 1), 5), False)

    def pressed(step, times=1, settle=None):
        with _Computed() as computed:
            for _ in range(times):
                step()
            fast = (settle or (lambda: undo_fast.settle_without_rebuild(doc)))()
            if settle:
                return
            if not fast:
                with undo_fast.rebuilding(doc):
                    doc.recompute()
        return fast, sorted(set(computed.names))

    def is_right(what):
        _is_right(doc, (sketch, pad, on_it, hole, body), what)

    try:
        numbers = {pad.Profile[1][0]}
        for work in (circle(-9), line(5), circle(9), circle(-3)):
            drawn(work)
        finished()
        numbers.add(pad.Profile[1][0])
        alone = (True, ["DrawnFrom", "Sketch"])
        for step, back, count in ((doc.undo, "Ctrl+Z", 4), (doc.redo, "Ctrl+Y", 4), (doc.undo, "Ctrl+Z again", 2)):
            for i in range(count):
                made = pressed(step, 2 if step == doc.undo and i == 0 and back == "Ctrl+Z" else 1)
                _print(made == alone, "drawn beside the areas, %s %d: the sketches alone" % (back, i + 1), made)
                numbers.add(pad.Profile[1][0])
            is_right("...and all is right")
        _print(len(numbers) > 1, "...though the area had other numbers in between", numbers)
        while doc.UndoCount:  # (several at once: FreeCAD tells nothing of the states in between)
            pressed(doc.undo)
        for step, back in ((doc.redo, "Ctrl+Y"), (doc.undo, "Ctrl+Z"), (doc.redo, "Ctrl+Y")):
            fast, _made = pressed(step, doc.RedoCount or doc.UndoCount)
            _print(fast, "all of them at once, %s: nothing has to be built" % back)
            is_right("...and all is right")
        # (snapped to an edge of another part: the sketch keeps a hidden copy of it, in the body as well)
        drawn(lambda: sketch_external.project_across(sketch, other, "Edge1"))
        drawn(line(25))
        finished()
        for times in (2, 1):
            made = pressed(doc.undo, times)
            _print(made[0] and "Sketch" in made[1] and not {"Pad", "Hole", "Body"} & set(made[1]),
                   "an edge of another part projected: nothing on the sketch is built", made)  # fmt: skip
        is_right("...and all is right")
        drawn(lambda: sketch.setDatum(size, App.Units.Quantity("6 mm")))
        drawn(line(20))
        finished()
        made = pressed(doc.undo, 2)
        _print(made[0] and {"Pad", "Hole", "Body"} <= set(made[1]), "the area itself changed: it is built", made)
        _print(round(pad.Shape.BoundBox.XLength, 6) == 12, "...as the sketch says", pad.Shape.BoundBox.XLength)
        is_right("...and all is right")
        made = pressed(doc.undo)
        _print(round(pad.Shape.BoundBox.XLength, 6) == 10, "...and one more as before", pad.Shape.BoundBox.XLength)
        is_right("...and all is right")

        # (a parameter changes a step while it waits for the sketch: it waits for a change of its own then)
        drawn(line(30))
        drawn(lambda: setattr(pad, "Length", 10.5))
        drawn(line(35))
        finished()
        made = pressed(doc.undo, 2)
        _print(made[0] and "Pad" in made[1], "a step with a change of its own as well: it is built", made)
        high = round(pad.Shape.BoundBox.ZMax, 6)
        _print(high == 10.5 == pad.Length.Value, "...as high as it says", high)
        is_right("...and all is right")

        # (a change of the step, one of its area, and both taken back at once: the sketch still has the areas of the
        # second one when the step has its first shape again, and the two do not belong together)
        drawn(lambda: setattr(pad, "Length", 13), False)
        finished()
        drawn(lambda: sketch.setDatum(size, App.Units.Quantity("6.5 mm")))
        drawn(line(38))
        finished()
        pressed(doc.undo, 2)
        pressed(doc.undo, 3)
        _print(pad.Length.Value != 13, "a change of the step and of the area taken back at once", pad.Length)
        drawn(lambda: sketch.setDatum(size, App.Units.Quantity("6.5 mm")))
        drawn(line(40))
        finished()
        pressed(doc.undo, 2)
        wide = round(pad.Shape.BoundBox.XLength, 6)
        _print(wide == 13, "...and the area again: as the sketch says", wide)
        is_right("...and all is right")

        # (a body whose list of steps an Undo puts back, and that was computed since: it alone is computed again)
        drawn(lambda: sketch_external.project_across(sketch, other, "Edge2"))
        drawn(lambda: sketch.setDatum(size, App.Units.Quantity("7 mm")))
        drawn(line(45))
        finished()
        pressed(doc.undo, 2)
        pressed(doc.undo)
        made = pressed(doc.undo)
        _print(made[0], "a copy of an edge taken out of the body again: nothing else is built", made)
        is_right("...and all is right")

        # (the sketch moved: its areas are the same ones, elsewhere)
        drawn(lambda: setattr(sketch, "Placement", App.Placement(V(0, 0, 3), App.Rotation())))
        drawn(line(48))
        finished()
        pressed(doc.undo, 2)
        _print(round(pad.Shape.BoundBox.ZMin, 6) == 3, "the sketch moved: the step is where it is", pad.Shape.BoundBox)
        is_right("...and all is right")
        pressed(doc.undo)
        is_right("...and after Ctrl+Z of that")

        # (the area itself deleted, and brought back by Ctrl+Z)
        had = pad.Profile[1], round(body.Shape.Volume, 6)
        drawn(lambda: sketch.delGeometry(0))
        drawn(line(50))
        finished(["Pad"])
        lost = [built_from.lost_its_area(pad, sketch)]
        pressed(doc.undo, 2)
        pressed(doc.undo)
        lost.append(built_from.lost_its_area(pad, sketch))
        now = pad.Profile[1], round(body.Shape.Volume, 6)
        _print(lost == [True, False], "...FreeCAD says so while the area is not there", lost)
        _print(now == had and pad.isValid() and hole.isValid(), "the area deleted and brought back", (had, now))
        is_right("...and all is right")

        def higher(length):  # (a step, and a construction line in the sketch on it: that sketch waits for the step)
            def work():
                pad.Length = length
                on_it.addGeometry(Part.LineSegment(V(length, 8, 0), V(length + 5, 8, 0)), True)

            return work

        for length in (11, 12):
            drawn(higher(length))
        finished()
        doc.undo()
        with _Computed() as computed:
            doc.undo()
            fast = undo_fast.settle_without_rebuild(doc)
        names, high = computed.names, round(on_it.Shape.BoundBox.ZMax, 6)
        _print(fast and names.count("OnIt") == 1, "a sketch on a step that waits: once, after it", names)
        _print(high == 11 == pad.Length.Value, "...where the step is", high)
        is_right("...and all is right")
    finally:
        App.closeDocument(doc.Name)


def _only_the_note():
    """Finish Sketch leaves a step alone whose areas stay, but for its note of them: its undo step holds no shape of
    it. Once an Undo of something before that had the step built, the Redo of it built the whole design. The shape
    the step has is right where it was built from the areas it takes now, and nothing else it is made from changed."""
    from fission180 import sketch_area_id, sketch_put_back, transactions, undo_fast

    sketch_area_id.install()
    doc = App.newDocument("OnlyTheNote")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length, block.Width, block.Height, block.Placement.Base = 4, 4, 20, V(-60, 0, 0)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    for x in (0, 20):
        sketch.addGeometry(Part.Circle(V(x, 0, 0), V(0, 0, 1), 5), False)
    size = sketch.addConstraint(Sketcher.Constraint("Radius", 0, 5.0))
    sketch.addConstraint(Sketcher.Constraint("Radius", 1, 5.0))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 1, 3, 20.0))
    doc.recompute()

    def area(x):
        return "InternalFace%d" % next(
            i for i, face in enumerate(sketch.InternalShape.Faces, 1) if abs(face.BoundBox.Center.x - x) < 1
        )

    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = (sketch, [area(0)]), 10
    second = body.newObject("PartDesign::Pad", "Second")
    second.Profile, second.Length = (sketch, [area(20)]), 6
    doc.recompute()
    round_ = body.newObject("PartDesign::Fillet", "Round")
    round_.Base, round_.Radius = (second, ["Edge3"]), 0.5
    doc.recompute()
    doc.recompute()
    doc.clearUndos()

    def session(*works):
        """The sketch opened, drawn in and finished, as the program does it."""
        sketch_put_back.watch(sketch)
        for work in works:
            doc.openTransaction("Add sketch line")
            work()
            doc.commitTransaction()
        with _Computed() as computed:
            sketch_put_back.finish(sketch)
            doc.openTransaction("Sketch recompute")
            doc.recompute()
            transactions.close(doc)  # (an empty one as well)
        return sorted(set(computed.names))

    def both(work):
        """Changes and their compute, in an undo step each."""
        doc.openTransaction("Both")
        work()
        doc.commitTransaction()
        doc.openTransaction("Sketch recompute")
        doc.recompute()
        doc.commitTransaction()

    def pressed(step, times=1):
        with _Computed() as computed:
            for _ in range(times):
                step()
            fast = undo_fast.settle_without_rebuild(doc)
            if not fast:
                with undo_fast.rebuilding(doc):
                    doc.recompute()
        return fast, sorted(set(computed.names))

    def is_right(what):
        _is_right(doc, (block, sketch, pad, second, round_, body), what)

    def circle(x):
        return lambda: sketch.addGeometry(Part.Circle(V(x, 30, 0), V(0, 0, 1), 5), False)

    def line(y):
        return lambda: sketch.addGeometry(Part.LineSegment(V(40, y, 0), V(50, y, 0)), False)

    def radius(mm):
        return lambda: sketch.setDatum(size, App.Units.Quantity("%s mm" % mm))

    def again(prop, step):  # (the very same value, in the undo step)
        setattr(step, prop, getattr(step, prop))

    steps = {"Pad", "Second", "Round"}
    try:
        made = session(radius(6), line(20))
        _print(steps <= set(made), "an area changed: the steps are built", made)
        for x in (-9, -30):
            made = session(circle(x))
            _print(not steps & set(made), "a circle beside them, and Finish Sketch leaves them alone", made)
        noted = [getattr(step, undo_fast.AREA_NOTE, None) for step in (pad, second)]
        for times in (2, 2):  # (a change with its compute, as Ctrl+Z takes them back)
            made = pressed(doc.undo, times)
            _print(made[0] and not steps & set(made[1]), "Ctrl+Z of a circle: none of the steps is built", made)
        made = pressed(doc.undo, doc.UndoCount - 1)  # (the area is changed, the line after that not drawn: never built)
        _print(made[0] and "Pad" in made[1], "Ctrl+Z to a state that was never built: it is built", made)
        is_right("...and all is right")
        for times in (doc.RedoCount - 4, 2, 2):
            made = pressed(doc.redo, times)
            _print(made[0] and not steps & set(made[1]), "Ctrl+Y: none of the steps is built", made)
            is_right("...and all is right")
        now = [getattr(step, undo_fast.AREA_NOTE, None) for step in (pad, second)]
        _print(not doc.RedoCount and now == noted, "...to the end, their notes as they were", (now, noted))
        while doc.UndoCount:
            pressed(doc.undo)
        for times in (3, doc.RedoCount - 3):
            made = pressed(doc.redo, times)
            _print(made[0], "%d at once" % times, made)
            is_right("...and all is right")

        # (the note and the area itself: the shape there is was built from another one)
        both(lambda: (radius(7)(), again("Profile", pad)))
        for wide in (14, 12):
            made = pressed(doc.undo)
            found = round(pad.Shape.BoundBox.YLength, 6)
            _print(found == wide, "Ctrl+Z of an area that changed as well: as the sketch says", (found, made))
            is_right("...and all is right")

        # (the note, and a size of the step itself)
        both(lambda: (setattr(pad, "Length", 30), again("Profile", pad)))
        for high in (30, 20):  # (20: the block)
            made = pressed(doc.undo)
            found = round(pad.Shape.BoundBox.ZMax, 6)
            _print(found == high, "Ctrl+Z of a size of the step as well: as high as it says", (found, made))
            is_right("...and all is right")

        # (the sketch gets its shape back and need not be computed itself, and the step was built since from what the
        # sketch was then: that its areas are others is only seen where the two are compared)
        def with_its_shape():
            radius(7)()
            sketch.recompute()
            again("Profile", pad)

        doc.openTransaction("With its shape")
        with_its_shape()
        doc.commitTransaction()
        with undo_fast.rebuilding(doc):
            doc.recompute()
        for step, wide in ((doc.undo, 12), (doc.redo, 14), (doc.undo, 12)):
            made = pressed(step)
            found = round(pad.Shape.BoundBox.YLength, 6)
            _print(found == wide, "a step built since from another area: as the sketch says", (found, made))
            is_right("...and all is right")

        # (the note, and the step it stands on computed in the same undo step)
        def base():
            block.Height = 21
            block.recompute()
            again("Profile", pad)

        both(base)
        for high in (21, 20):
            made = pressed(doc.undo)
            found = round(pad.Shape.BoundBox.ZMax, 6)
            _print(found == high == block.Height.Value, "Ctrl+Z of what it stands on: it stands on that", (found, made))
            is_right("...and all is right")
    finally:
        App.closeDocument(doc.Name)


def _noted_with_its_own_areas():
    """What a step was built from is noted with the areas it took then. One that is given another area, with a line
    drawn in the sketch before anything is computed, was noted with the new area for the shape of the old one."""
    from fission180 import built_from, sketch_area_id, undo_fast

    sketch_area_id.install()
    doc = App.newDocument("OwnAreas")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    for x, wide in ((0, 4.5), (20, 4)):
        sketch.addGeometry(Part.Circle(V(x, 0, 0), V(0, 0, 1), wide), False)
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = (sketch, ["InternalFace1"]), 10
    doc.recompute()
    doc.recompute()
    doc.clearUndos()

    def pressed(step):
        step()
        with _Computed() as computed:
            fast = undo_fast.settle_without_rebuild(doc)
            if not fast:
                with undo_fast.rebuilding(doc):
                    doc.recompute()
        return fast, sorted(set(computed.names))

    try:
        doc.openTransaction("Both")
        pad.Profile = sketch, ["InternalFace2"]
        sketch.addGeometry(Part.LineSegment(V(40, 0, 0), V(50, 0, 0)), False)
        sketch.recompute()
        doc.commitTransaction()
        doc.openTransaction("Sketch recompute")
        doc.recompute()
        doc.commitTransaction()
        wrong = []
        for shape, subs, was in built_from._notes.get(doc.Name, {}).get((pad.Name, sketch.Name), ()):
            faces = [was[0].Faces[int(sub[len("InternalFace") :]) - 1] for sub in subs or ()]
            if abs(sum(face.Area for face in faces) * 10 - shape.Volume) > 1e-6:
                wrong.append((subs, shape.Volume))
        _print(not wrong, "a step given another area: its shape is noted with the area it was built from", wrong)
        for step, back in ((doc.undo, "Ctrl+Z"), (doc.undo, "Ctrl+Z"), (doc.redo, "Ctrl+Y"), (doc.redo, "Ctrl+Y")):
            made = pressed(step)
            _print(made[0], "%s: not everything is built" % back, made)
            _is_right(doc, (sketch, pad, body), "...and all is right")
    finally:
        App.closeDocument(doc.Name)


def _last_digits():
    """The solver moves the last digits of a curve when something is drawn elsewhere: the step on it stays as it is.
    A change of the curve that is one is built, however small."""
    from fission180 import sketch_area_id, undo_fast

    sketch_area_id.install()
    doc = App.newDocument("LastDigits")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.MakeInternals = True
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 4.5), False)
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = (sketch, ["InternalFace1"]), 10
    doc.recompute()
    doc.recompute()
    doc.clearUndos()
    try:
        for more, built, what in ((2e-12, False, "in the last digits"), (1e-6, True, "by a millionth of a mm")):
            doc.openTransaction("Moved")
            curves = sketch.Geometry
            curves[0].Radius += more
            sketch.Geometry = curves
            moved = sketch.Geometry[0].Radius != 4.5
            sketch.addGeometry(Part.LineSegment(V(40, 0, 0), V(50, 0, 0)), False)
            doc.commitTransaction()
            doc.openTransaction("Add sketch line")
            sketch.addGeometry(Part.LineSegment(V(40, 9, 0), V(50, 9, 0)), False)
            doc.commitTransaction()
            doc.openTransaction("Sketch recompute")
            doc.recompute()
            doc.commitTransaction()
            doc.undo()
            doc.undo()  # (the curve as it was moved: never built so)
            with _Computed() as computed:
                fast = undo_fast.settle_without_rebuild(doc)
            _print(moved and fast and ("Pad" in computed.names) == built, "a curve moved %s: %s" % (
                what, "built" if built else "not built"), (moved, fast, computed.names))  # fmt: skip
            _is_right(doc, (sketch, pad, body), "...and all is right")
            doc.undo()
            if not undo_fast.settle_without_rebuild(doc):
                doc.recompute()
    finally:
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
    _two_turns()
    _area_notes()
    _not_recorded()
    _closed_after_an_undo()
    _beside_the_areas(False)
    _beside_the_areas(True)
    _more_than_areas(True)
    _more_than_areas(False)
    _only_the_note()
    _noted_with_its_own_areas()
    _last_digits()
    print("\nundo check done %d" % _count[0], flush=True)
