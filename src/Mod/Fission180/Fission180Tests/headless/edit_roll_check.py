# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step opened for editing, cancelled, changed: what is computed for it (edit_rollback, edit_marker), in real
FreeCAD without a window; run by Fission180Tests/unit/test_edit_roll_freecad.py. Prints "edit roll BAD <what>"
for every failed check and "edit roll done <n>" at the end.

The timeline goes back to a step while its dialog is open. No step changes by that, only each body whose last step is
another one then. FreeCAD's recompute computed all that uses these bodies as well: the components, the joints, the
copies of a component, 200 to 330 objects of a large design for every step opened and closed again (2026-12-29)."""

import os
import shutil
import tempfile

import FreeCAD as App

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nedit roll %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


class _Computed:
    """Names of what is computed in the block, in order."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_exc):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _design():
    """Four components of one body with two steps each, made in turn: all the first steps, then all the second ones; a
    linked copy of each; a joint between the first two; a body cut with another component's body."""
    from fission180 import components, instances

    doc = App.newDocument("EditRoll")
    doc.UndoMode = 1
    parts, first = [], []
    for i in range(4):
        part = components.new_component(doc, "Part%d" % i)
        body = components.new_body_in(doc, part, "Plate%d" % i)
        box = body.newObject("PartDesign::AdditiveBox", "First%d" % i)
        box.Length, box.Width, box.Height = 20, 20, 5
        parts.append(part)
        first.append(box)
        doc.recompute()
    for i, part in enumerate(parts):
        post = first[i].getParentGeoFeatureGroup().newObject("PartDesign::AdditiveBox", "Second%d" % i)
        post.Length, post.Width, post.Height = 5, 5, 10 + i
        doc.recompute()
    for part in parts:
        instances.make_instance(part, placement=App.Placement(App.Vector(0, 100, 0), App.Rotation()))
    doc.recompute()
    return doc


def _sizes(doc):
    return {
        o.Name: (round(o.Shape.Volume, 6), len(o.Shape.Faces), [round(x, 6) for x in o.Shape.CenterOfGravity])
        for o in doc.Objects
        if "Shape" in o.PropertiesList and not o.Shape.isNull() and o.Shape.Solids
    }


def _open(doc, obj):
    """As a dialog of ours opens on an existing step (taskui.edit_object, Panel)."""
    from fission180 import edit_rollback, preview

    edit_rollback.request(obj)
    preview.dialog_opened(doc)
    doc.openTransaction("Edit")
    edit_rollback.take(doc)
    preview.hold(doc)


def _cancel(doc):
    from fission180 import preview, undo_fast

    preview.end_transaction(doc, abort=True)
    if not undo_fast.after_cancel(doc) and not preview.nothing_changed(doc):
        doc.recompute()


def _ok(doc):
    from fission180 import preview

    preview.recompute_changed(doc)
    preview.end_transaction(doc)


def _waits(doc):
    return [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]


_APP = []


def _a_moment():
    """What waits for the next moment is done (doc_opened, instances): left to the end of the program it crashed."""
    from fission180.compat import QtCore

    if not _APP:  # (without a window there is none)
        _APP.append(QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([]))
    _APP[0].processEvents()


def _from_scratch(doc, what):
    quick = _sizes(doc)
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    whole = _sizes(doc)
    _print(quick == whole, "%s: as computed from scratch" % what, [k for k in whole if quick.get(k) != whole[k]])


def _check_body_that_stays():
    """A body whose last step is before the marker, with a plane after it: nothing about it changes."""
    from fission180 import components, preview

    doc = App.newDocument("EditRollStays")
    doc.UndoMode = 1
    stays, edited = (components.new_body_in(doc, components.new_component(doc, name)) for name in ("Stays", "Edited"))
    for body, name in ((stays, "Still"), (edited, "Step")):
        box = body.newObject("PartDesign::AdditiveBox", name)
        box.Length, box.Width, box.Height = 20, 20, 5
        doc.recompute()
    stays.newObject("PartDesign::Plane", "Later")
    doc.recompute()
    _open(doc, doc.Step)
    doc.Step.Length = 25
    with _Computed() as made:
        preview.recompute(doc)
    _print("Step" in made.names and stays.Name not in made.names, "a value typed: not a body that stays", made.names)
    _cancel(doc)
    App.closeDocument(doc.Name)


class _Fails:
    """A step of a body that never works out."""

    tried = 0

    def __init__(self, obj):
        obj.addProperty("App::PropertyLength", "Size")
        obj.Proxy = self

    def execute(self, obj):
        _Fails.tried += 1
        raise ValueError("It does not fit on %d" % round(obj.BaseFeature.Shape.BoundBox.XLength))


def _check_red_step():
    """A step in error after the one that is edited: tried once at OK, for then it stands on another shape, and neither
    at the next OK of a step it has nothing to do with, nor when what it stands on is put back."""
    from fission180 import components, failed_steps, preview, timeline_ops, undo_fast

    doc = App.newDocument("EditRollRed")
    doc.UndoMode = 1
    names = "Holds", "Beside"
    bodies = [components.new_body_in(doc, components.new_component(doc, name)) for name in names]
    for name, body in zip(names, bodies):
        for n in (1, 2):
            box = body.newObject("PartDesign::AdditiveBox", name + str(n))
            box.Length, box.Width, box.Height = 20, 20, 5 * n
    red = bodies[0].newObject("PartDesign::FeaturePython", "Red")
    _Fails(red)
    after = bodies[0].newObject("PartDesign::AdditiveBox", "After")
    after.Length, after.Width, after.Height = 5, 5, 20
    doc.openTransaction("Red")
    timeline_ops.recompute(doc)
    doc.commitTransaction()

    def edit(step, size):
        _open(doc, step)
        step.Length = size
        preview.recompute(doc)
        _Fails.tried = 0
        _ok(doc)
        timeline_ops.settle(doc)
        return _Fails.tried

    tried = edit(doc.Beside1, 21), edit(doc.Beside1, 22)
    known = tried, red.State
    _print("Invalid" in red.State and tried == (0, 0), "a step in error: not tried for another part", known)
    tried = edit(doc.Holds1, 31)
    _print(tried == 1, "the step before it edited: tried once at OK", tried)
    size = bodies[0].Shape.BoundBox.XLength
    known = size, red.State
    _print(abs(size - 31) < 1e-6 and "Invalid" in red.State, "... red, and its part has the new size", known)
    tried = edit(doc.Beside1, 23)
    _print(tried == 0, "... not at the OK of another part after that", tried)
    _open(doc, doc.Holds1)
    doc.Holds1.Length = 41
    preview.recompute(doc)
    _cancel(doc)
    timeline_ops.settle(doc)
    tried, why = _Fails.tried, failed_steps.why(red)
    _print(tried == 0 and why.endswith("on 31"), "... nor by a Cancel of the step before it", (tried, why, red.State))
    doc.undo()
    undo_fast.settle_without_rebuild(doc)
    for go, size in ((doc.undo, 20), (doc.redo, 31), (doc.undo, 20)):
        _Fails.tried = 0
        go()
        fast = undo_fast.settle_without_rebuild(doc)
        why = failed_steps.why(red)
        _print(fast and _Fails.tried == 0, "... %s: not tried" % go.__name__, (fast, _Fails.tried))
        _print("Invalid" in red.State and why.endswith("on %d" % size), "... red, for the reason it had then", why)
    with _Computed() as made:
        before, tried = dict(timeline_ops.WORK), edit(doc.Beside1, 24)
    _print(tried == 0, "... nor at the OK of another part then", (tried, red.State))
    _print("After" not in made.names and timeline_ops.WORK == before, "... which computes nothing after it", made.names)
    _open(doc, red)
    red.Size = 3
    _Fails.tried = 0
    preview.recompute(doc)
    _print(_Fails.tried == 1, "... its own dialog tries each value", _Fails.tried)
    _cancel(doc)
    _open(doc, doc.Holds1)
    doc.Holds1.Length = 25
    preview.recompute(doc)
    _Fails.tried = 0
    _ok(doc)
    _print(_Fails.tried == 1, "... and what it is built on changed after all that: tried", _Fails.tried)
    tries = []
    for name, off in (("Holds2", True), ("Beside2", True), ("Beside2", False), ("Beside2", True), ("Holds2", False)):
        _Fails.tried = 0
        timeline_ops.suppress_many(doc, [name], off)
        tries.append(_Fails.tried)
    _print(tries[0] and tries[-1], "the step before it suppressed, and back: tried", tries)
    _print(tries[1:-1] == [0, 0, 0], "... not as one of another part is suppressed, and back", tries)
    _from_scratch(doc, "with a step in error")
    App.closeDocument(doc.Name)


def _check_repeated():
    """A change in a component that a pattern repeats and a Mirror mirrors, undone and redone: nothing is computed, and
    nothing waits to be."""
    from fission180 import component_pattern, components, timeline_ops, undo_fast

    doc = App.newDocument("EditRollRepeated")
    doc.UndoMode = 1
    part = components.new_component(doc, "Post")
    box = components.new_body_in(doc, part).newObject("PartDesign::AdditiveBox", "Post1")
    timeline_ops.recompute(doc)
    along, plane = ([f for f in part.Origin.OriginFeatures if f.Role == role][0] for role in ("X_Axis", "YZ_Plane"))
    options = {"objects": [(part, "")], "direction": (along, ""), "quantity": 2, "distance": 200.0}
    row = component_pattern.build("rectangular", dict(options, distribution="spacing"))
    across = component_pattern.build("mirror", {"objects": [(part, "")], "plane": (plane, "")})
    timeline_ops.recompute(doc)
    copies = component_pattern.copies(row) + component_pattern.copies(across)
    sizes = lambda: [round(o.Shape.Volume) for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    start = sizes()
    doc.openTransaction("Longer")
    box.Length = 25
    timeline_ops.recompute(doc)
    doc.commitTransaction()
    longer = sizes()
    _print(len(copies) == 2 and len(start) == 3 and longer != start, "a component, repeated and mirrored", longer)
    for go, wanted in ((doc.undo, start), (doc.redo, longer), (doc.undo, start)):
        go()
        with _Computed() as made:
            fast = undo_fast.settle_without_rebuild(doc)
        found = fast, made.names, undo_fast._dirty(doc)
        _print(found == (True, [], []), "... %s: nothing computed" % go.__name__, found)
        _print(sizes() == wanted, "... all of them are as they were", (sizes(), wanted))
    _from_scratch(doc, "with a component repeated")
    App.closeDocument(doc.Name)


def _check_component_shape():
    """FreeCAD keeps the shape a component has as a whole. What takes a component as one shape has the new one after
    OK, and the old one again after a Cancel, also when it was asked for while the marker was at the step."""
    import Part

    from fission180 import components, preview, undo_fast

    doc = App.newDocument("EditRollWhole")
    doc.UndoMode = 1
    outer = components.new_component(doc, "Outer")
    part = components.new_component(doc, "Inner")
    outer.addObject(part)
    body = components.new_body_in(doc, part)
    for n in (1, 2):
        box = body.newObject("PartDesign::AdditiveBox", "Whole%d" % n)
        box.Length, box.Width, box.Height = 20, 20, 5 * n
    doc.recompute()
    high = lambda: [round(Part.getShape(taken).BoundBox.ZLength) for taken in (part, outer)]
    for close in (_cancel, _ok):  # (nobody asked for it before)
        _open(doc, doc.Whole1)
        there = high()
        doc.Whole1.Length = 20 if close is _cancel else 21
        close(doc)
        _print((there, high()) == ([5, 5], [10, 10]), "a component's shape, asked for in a dialog first", (there, high()))
    doc.undo()
    undo_fast.settle_without_rebuild(doc)
    taker = components.new_body_in(doc, components.new_component(doc, "Taker"))
    binder = taker.newObject("PartDesign::SubShapeBinder", "Binder")
    binder.Support = [(outer, "")]
    doc.recompute()

    def asked():
        boxes = [Part.getShape(taken).BoundBox for taken in (part, outer, binder)]
        return [(round(box.XLength), round(box.ZLength)) for box in boxes]

    _print(asked() == [(20, 10)] * 3, "a component taken as one shape", asked())
    now = old = 20
    for size, close in ((25, _cancel), (30, _ok), (35, _ok)):
        _open(doc, doc.Whole1)
        there = asked()[:2]
        doc.Whole1.Length = size
        preview.recompute(doc)
        typed = asked()[:2]
        close(doc)
        now = now if close is _cancel else size
        what = "... %d typed in the dialog of its step, %s" % (size, close.__name__[1:])
        _print(asked() == [(now, 10)] * 3, what, asked())
        _print((there, typed) == ([(old, 5)] * 2, [(size, 5)] * 2), "... at the marker as it is there", (there, typed))
        old = now
    for go, size in ((doc.undo, 30), (doc.undo, 20), (doc.redo, 30)):
        go()
        fast = undo_fast.settle_without_rebuild(doc)
        _print(fast and asked() == [(size, 10)] * 3, "... %s" % go.__name__, (fast, asked()))
    _print(not _waits(doc), "... nothing waits", _waits(doc))
    _from_scratch(doc, "with a component taken as one shape")
    App.closeDocument(doc.Name)


def main():
    try:
        _check()
        _check_body_that_stays()
        _check_red_step()
        _check_repeated()
        _check_component_shape()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised", exc)
    print("\nedit roll done %d" % _count[0], flush=True)


def _many_undone(doc, step, copies):
    """More edits undone than a copy remembers what it was built from: the copies of parts that did not change were
    built again by each OK from then on."""
    from fission180 import instances, preview, undo_fast

    before, times = _sizes(doc), instances.KNOWN + 3
    for n in range(times):
        _open(doc, step)
        step.Length = 31 + n
        preview.recompute(doc)
        _ok(doc)
    late = {}
    for n in range(times):
        doc.undo()
        undo_fast.settle_without_rebuild(doc)
        stale = [copy.Name for copy in copies.values() if not instances._up_to_date(copy)]
        if stale:
            late[n + 1] = stale
    _print(not late, "many edits undone: no copy counts as out of date", late)
    _print(_sizes(doc) == before, "... and all is as before them")
    _open(doc, step)
    step.Length = 45
    preview.recompute(doc)
    with _Computed() as made:
        _ok(doc)
    copied = [n for n in made.names if n.startswith("InstanceCopy")]
    _print(len(copied) == 2, "... and the next OK builds only the copies that showed the earlier step", copied)
    _from_scratch(doc, "... after that OK")
    copy, told = next(iter(copies.values())), []
    for waits in (copy, copy.Source, None):  # (what waits to be computed was not built from what is there)
        copy.Proxy._known = []
        if waits is not None:
            waits.touch()
        instances.note_put_back(doc, [copy.Name, copy.Source.Name])
        told.append(instances._up_to_date(copy))
        if waits is not None:
            waits.purgeTouched()
    _print(told == [False, False, True], "... a copy that waits, or whose part does, counts as out of date", told)


def _check():
    from fission180 import bodies as bodies_module
    from fission180 import instances, timeline_ops, undo_fast

    timeline_ops.install_guard()
    undo_fast.install()
    instances.install_watch()
    _a_moment()
    doc = _design()
    before = _sizes(doc)
    step = doc.First1
    solids = [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Tip is not None]
    plates = {o.Name for o in solids if o.Tip.Name.startswith("Second")}
    _print(len(plates) == 4 and len(before) >= 12, "the design", (plates, sorted(before)))

    with _Computed() as made:
        _open(doc, step)
    tips = {name: doc.getObject(name).Tip for name in plates}
    copies = {o.Source.Name: o for o in doc.Objects if o.Name.startswith("InstanceCopy")}
    bodies_of = {name: instances.copy_body(copy) for name, copy in copies.items()}
    may = plates | {o.Name for name in copies for o in (copies[name], bodies_of[name], bodies_of[name].Tip)}
    twice = [n for n in made.names if made.names.count(n) > 1]
    _print(set(made.names) <= may and not twice, "opened: only bodies and their copies are made, each once", made.names)
    last = {t.Name if t else None for t in tips.values()}
    _print(last == {"First0", "First1", None}, "the marker is at the step", tips)
    shapes = {name: (tip.Shape.Volume if tip else 0) for name, tip in tips.items()}
    now = {name: (0 if doc.getObject(name).Shape.isNull() else doc.getObject(name).Shape.Volume) for name in plates}
    _print(all(abs(now[n] - shapes[n]) < 1e-6 for n in plates), "each body is its last step before the marker", now)
    shown = {name: bodies_of[name].Shape.Volume for name, size in now.items() if size}
    _print(
        len(shown) == 2 and all(abs(shown[n] - now[n]) < 1e-6 for n in shown),
        "a linked copy shows what its original shows", (shown, now),
    )  # fmt: skip
    _print(not _waits(doc), "nothing waits to be computed", _waits(doc))

    with _Computed() as made:
        _cancel(doc)
    _print(made.names == [], "cancelled: nothing is computed", made.names)
    _print(_sizes(doc) == before and not _waits(doc), "and all is as it was", _waits(doc))
    stale = [copy.Name for copy in copies.values() if not instances._up_to_date(copy)]
    _print(not stale, "no copy counts as out of date", stale)

    # (this one shows an earlier step while the dialog is open, and what it showed before when it closes)
    other = copies[doc.Second0.getParentGeoFeatureGroup().Name]
    names, built = dict(other.Shape.ElementMap), []
    copied = [other, bodies_of[other.Source.Name], bodies_of[other.Source.Name].Tip]
    looks = [(o.Shape.ElementMap, _sizes(doc).get(o.Name)) for o in copied]
    shape, global_shape = other.Shape, bodies_module.global_shape
    bodies_module.global_shape = lambda source: (built.append(source.Name), global_shape(source))[1]
    _open(doc, step)
    _print(not other.Shape.isPartner(shape), "a copy shows the earlier step")
    built.clear()
    step.Length = 25
    from fission180 import preview

    with _Computed() as made:
        preview.recompute(doc)
    _print("Second0" not in made.names and "Second1" not in made.names, "a value typed: no later step", made.names)
    with _Computed() as made:
        _ok(doc)
    bodies_module.global_shape = global_shape
    now = [(o.Shape.ElementMap, _sizes(doc).get(o.Name)) for o in copied]
    _print(names and now == looks, "OK: that copy is the one it was, its faces have the names they had", (looks, now))
    _print(other.Source.Name not in built, "and it was not built anew", built)
    others = [n for n in made.names if n.startswith(("First", "Second")) and n != "Second1"]
    _print(others == [], "OK: of the steps only the one behind it", made.names)
    _print(all(made.names.count(n) <= 1 for n in plates), "OK: each body once", made.names)
    copied = [n for n in made.names if n.startswith("InstanceCopy")]
    _print(len(copied) == 2 and len(set(copied)) == 2, "OK: only the copies that showed the earlier step", made.names)
    _print(abs(doc.getObject([p for p in plates if doc.getObject(p).Tip is doc.Second1][0]).Shape.Volume
               - (25 * 20 * 5 + 5 * 5 * 6)) < 1e-6, "the part has the new size", _sizes(doc))  # fmt: skip
    _print(not _waits(doc), "nothing waits", _waits(doc))
    changed = _sizes(doc)

    doc.undo()
    fast = undo_fast.settle_without_rebuild(doc)
    _print(fast and _sizes(doc) == before, "Undo: as before, nothing built", fast)
    stale = [copy.Name for copy in copies.values() if not instances._up_to_date(copy)]
    _print(not stale, "Undo: no copy counts as out of date", stale)
    doc.redo()
    fast = undo_fast.settle_without_rebuild(doc)
    _print(fast and _sizes(doc) == changed, "Redo: as after OK, nothing built", fast)
    stale = [copy.Name for copy in copies.values() if not instances._up_to_date(copy)]
    _print(not stale, "Redo: no copy counts as out of date", stale)
    _open(doc, step)
    for length in (26, 27, 28, 29, 30):  # (values typed: the copies are built for each)
        step.Length = length
        preview.recompute(doc)
    _ok(doc)
    for times in (1, 2):
        doc.undo()
        undo_fast.settle_without_rebuild(doc)
        stale = [copy.Name for copy in copies.values() if not instances._up_to_date(copy)]
        _print(not stale, "another edit, undone %d: no copy counts as out of date" % times, stale)
    _print(_sizes(doc) == before, "both undone: as before")
    doc.redo()
    undo_fast.settle_without_rebuild(doc)
    _from_scratch(doc, "after Redo")
    _many_undone(doc, step, copies)

    # (no copy of an opened design knew what it was built from: the first OK built all of them)
    folder = tempfile.mkdtemp()
    doc.saveAs(os.path.join(folder, "roll.FCStd"))
    App.closeDocument(doc.Name)
    doc = App.openDocument(os.path.join(folder, "roll.FCStd"))
    _a_moment()
    doc.UndoMode = 1
    _open(doc, doc.First1)
    doc.First1.Length = 22
    preview.recompute(doc)
    with _Computed() as made:
        _ok(doc)
    copied = [n for n in made.names if n.startswith("InstanceCopy")]
    _print(len(copied) == 2 and len(set(copied)) == 2, "opened from its file: as few copies are built", made.names)
    _from_scratch(doc, "after opening it from its file")
    App.closeDocument(doc.Name)
    _a_moment()
    shutil.rmtree(folder, ignore_errors=True)
