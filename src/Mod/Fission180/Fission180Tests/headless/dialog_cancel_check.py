# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog closed without a change computes nothing again (preview.dialog_opened, nothing_changed), a
look given to a body neither, and a picture's triangles made by the program beside this one
(render_ahead) are the ones made here; real FreeCAD without a window, run by
Fission180Tests/unit/test_dialog_cancel_freecad.py. Prints "dialog cancel BAD <what>" for every failed
check and "dialog cancel done <n>" at the end.

The made-up design has a step in error, which FreeCAD computes again in every recompute with all that
stands on it: Cancel of any dialog did, 20 seconds in a big design (Luca, 2026-12-28)."""

import os
import tempfile
import time

import FreeCAD as App
import Part

V = App.Vector
_count = [0]
runs = {}


def _print(ok, what):
    _count[0] += 1
    print("dialog cancel %s %s" % ("ok" if ok else "BAD", what), flush=True)


class Step:
    """Adds a post, or fails while Bend is over 90; counts how often it is computed."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyAngle", "Bend")
        obj.Proxy = self

    def execute(self, obj):
        runs[obj.Name] = runs.get(obj.Name, 0) + 1
        if float(obj.Bend) > 90:
            raise ValueError("The spring cannot be bent like that")
        obj.Shape = obj.BaseFeature.Shape.fuse(Part.makeBox(2, 2, 30, V(4, 2, 0)))


def _design():
    doc = App.newDocument("dialog_cancel_check")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 10, 5
    for name in ("Leg", "Good"):
        step = body.newObject("PartDesign::FeaturePython", name)
        Step(step)
    doc.recompute()
    doc.Leg.Bend = 120
    doc.recompute()
    return doc


def _closed(doc, change=None, abort=False):
    """A dialog opens, `change` is made in it, it closes: (was it computed, the steps that were)."""
    from fission180 import preview

    before = dict(runs)
    preview.dialog_opened(doc)
    doc.openTransaction("A dialog")
    if change is not None:
        change()
    if abort:
        doc.abortTransaction()
    computed = preview.recompute_changed(doc)
    if not abort:
        doc.commitTransaction()
    return computed, {n: k - before.get(n, 0) for n, k in runs.items() if k != before.get(n, 0)}


def _dialogs():
    from fission180 import appearance

    from fission180 import timeline_ops

    timeline_ops.install_guard()  # (as in the window: a step in error rests, a Cancel wakes it)
    doc = _design()
    timeline_ops.settle(doc)
    body = doc.Body
    _print("Invalid" in doc.Leg.State, "a step stands in error")
    _print(_closed(doc, abort=True) == (False, {}), "Cancel with nothing done computes nothing")
    _print(_closed(doc) == (False, {}), "OK with nothing done computes nothing")

    look = appearance.custom((0.8, 0.1, 0.1), 0.4, 0.0)
    told = _closed(doc, lambda: appearance.set_body(body, look), abort=True)
    _print(told == (False, {}), "Cancel with the design's first look given computes nothing (%s)" % (told,))
    _print(appearance.get(body).get("body") is None, "and the look is gone")
    told = _closed(doc, lambda: appearance.set_body(body, look))
    _print(told == (False, {}), "OK with a look given computes nothing (%s)" % (told,))
    _print(appearance.get(body).get("body") == look, "the look is there")
    _print("Touched" not in body.State or not body.MustExecute, "the body waits for nothing (%s)" % (body.State,))
    other = appearance.custom((0.1, 0.1, 0.8), 0.4, 0.0)
    told = _closed(doc, lambda: appearance.set_body(body, other), abort=True)
    _print(told == (False, {}), "Cancel with a look given computes nothing (%s)" % (told,))
    _print(appearance.get(body).get("body") == look, "the look from before is back")
    doc.undo()
    _print(appearance.get(body).get("body") is None, "Undo takes the look away")
    doc.redo()
    _print(appearance.get(body).get("body") == look, "Redo gives it back")
    for height in (6, 7):
        _closed(doc, lambda: setattr(doc.Box, "Height", height))
    for _again in range(2):  # (it rests after the first, as in the window; the second does not try it)
        doc.recompute()
        timeline_ops.settle(doc)
    _print("Touched" not in doc.Leg.State, "the step in error is at rest (%s)" % (doc.Leg.State,))
    told = _closed(doc, lambda: appearance.set_body(body, other), abort=True)
    _print(told == (False, {}), "Cancel computes nothing, however long the step rests (%s)" % (told,))
    _print("Invalid" in doc.Leg.State and "Touched" not in doc.Leg.State, "and the step in error rests again")

    computed, ran = _closed(doc, lambda: setattr(doc.Box, "Height", 8))
    _print(computed and ran.get("Leg"), "a changed size is computed (%s)" % ran)
    _print(abs(doc.Box.Shape.BoundBox.ZMax - 8) < 1e-6, "and is in the part")
    computed, _ran = _closed(doc, lambda: setattr(doc.Leg, "Bend", 10))
    _print(computed and "Invalid" not in doc.Leg.State, "the step in error put right is computed")
    _print(_closed(doc, lambda: doc.Good.touch())[0], "a step marked to be computed again is")
    made = _closed(doc, lambda: doc.addObject("Part::Box", "New"))
    _print(made[0] and not doc.New.Shape.isNull(), "a new object is computed")
    mended_after_an_edit(doc)
    preview_unknown(doc)
    App.closeDocument(doc.Name)


def mended_after_an_edit(doc):
    """OK of an edit: the marker's way back computed everything before the held steps catch up. What the
    edit broke is looked for all the same; after nothing was changed it is not."""
    from fission180 import preview, timeline_ops

    looked, mend = [], timeline_ops.mend_drafts
    timeline_ops.mend_drafts = lambda which: looked.append(which.Name)
    try:
        for height in (None, 9):
            preview.dialog_opened(doc)
            preview._HELD[doc.Name] = {"Good"}
            if height:
                doc.Box.Height = height
                timeline_ops.recompute(doc)  # (edit_rollback.restore)
            preview.catch_up(doc)
            _print(len(looked) == (1 if height else 0), "looked for a broken draft (height %s: %s)" % (height, looked))
    finally:
        timeline_ops.mend_drafts = mend


def preview_unknown(doc):
    from fission180 import preview

    preview.dialog_opened(doc, in_step=True)
    _print(preview.recompute_changed(doc), "a dialog inside an open undo step always computes")


def _materials():
    """The user's own materials are read once, not for every body and value; a change shows at once."""
    from fission180 import material

    read, reads, clock = material._read_user_entries, [], [100.0]
    material._read_user_entries = lambda: reads.append(1) or read()
    now, material._now = material._now, lambda: clock[0]
    material._ROWS.clear()
    name, key = "Dialog Cancel Alloy %d" % os.getpid(), None

    def density():
        return round(material.density_of(key) * 1e6, 6)

    try:
        key = material.create_user_material(name, "steel", 3.0)
        doc = App.newDocument("dialog_materials_check")
        made = [doc.addObject("PartDesign::Body", "Body%d" % i) for i in range(12)]
        for body in made:
            body.newObject("PartDesign::AdditiveBox", body.Name + "Box")
        doc.recompute()
        for body in made:
            material.assign(body, key)
        del reads[:]
        _print(all(material.effective(b)[0] == name for b in made), "every body is made of the user's own material")
        material.search("")
        _print(len(reads) <= 1, "opening Physical Material reads the materials once (%d times)" % len(reads))
        del reads[:]
        material.cards_follow_undo(doc)
        _print(len(reads) <= 1, "and so does its Cancel (%d times)" % len(reads))
        material.entry(key)["label"] = "Spoiled"
        _print(material.entry(key)["label"] == name, "who gets a row cannot change the list")

        material.update_user_material(key, 4.0)
        _print(density() == 4.0, "an edited card is there at once (%s)" % density())
        del reads[:]
        with open(material.user_material_file(material.entry(key)), "a", encoding="utf-8") as card:
            card.write("\n")
        material.entry(key)
        _print(len(reads) == 1, "a card's file changed by another program: read again")
        clock[0] += material.KEPT_S + 1
        material.entry(key)
        _print(len(reads) == 2, "a while later: read again")
        material.delete_user_material(key)
        _print(material.entry(key) is None, "a deleted one is gone at once")
        App.closeDocument(doc.Name)
    finally:
        material._read_user_entries, material._now = read, now
        if key is not None and material.entry(key) is not None:
            material.delete_user_material(key)


def _marker():
    """Whether steps wait after the history marker is told without reading the timeline, and told right."""
    from fission180 import preview, timeline_ops

    doc = App.newDocument("dialog_marker_check")
    made = []
    for i in range(2):
        body = doc.addObject("PartDesign::Body", "Body%d" % i)
        made.append(body)
        for kind, name in (("PartDesign::AdditiveBox", "Box"), ("Sketcher::SketchObject", "Sketch"),
                           ("PartDesign::FeaturePython", "Step"), ("PartDesign::Plane", "Plane")):  # fmt: skip
            step = body.newObject(kind, "%s%d" % (name, i))
            if name == "Step":
                Step(step)
    doc.recompute()

    def by_timeline():
        return not any(item.state == "rolled_back" for item in timeline_ops.timeline(doc, deps=False).items)

    wrong, seen = [], set()
    for body in made:
        end = body.Tip
        for tip in [None] + list(body.Group):
            try:
                body.Tip = tip
            except Exception:
                continue  # (FreeCAD takes only a step that makes a solid)
            for note in ("", "Sketch1", "Plane1"):
                timeline_ops._set_marker_note(doc, note)
                told, right = timeline_ops.nothing_rolled_back(doc), by_timeline()
                seen.add(right)
                if told and not right:
                    wrong.append((body.Name, getattr(tip, "Name", None), note))
                if not note and told != right:
                    wrong.append((body.Name, getattr(tip, "Name", None), "read for nothing"))
        body.Tip = end
    timeline_ops._set_marker_note(doc, "")
    _print(seen == {True, False} and not wrong, "steps after the marker are never overlooked (%s)" % wrong)
    asked, read = [], timeline_ops.timeline
    timeline_ops.timeline = lambda *a, **k: asked.append(1) or read(*a, **k)
    try:
        preview.hold(doc)
        _print(not asked and not preview.holding(doc), "the marker at the end: a dialog opens without reading the timeline")
        made[0].Tip = doc.Box0
        preview.hold(doc)
        _print("Step0" in preview._HELD.get(doc.Name, ()), "steps after it still wait while a dialog is open")
    finally:
        timeline_ops.timeline = read
        preview.release(doc)
    App.closeDocument(doc.Name)


def _plate(number):
    shape = Part.makeBox(60, 40, 10)
    for i in range(4):
        shape = shape.cut(Part.makeCylinder(2 + 0.2 * number, 20, V(8 + 12 * i, 20, -2)))
    shape.Placement = App.Placement(V(0, 0, 20 * number), App.Rotation(10 * number, 0, 0))
    return shape


def _same(one, other):
    import numpy as np

    return len(one) == len(other) and all(
        len(a) == len(b) and all(np.array_equal(x, y) for x, y in zip(a, b)) for a, b in zip(one, other)
    )


def _until(ahead):
    end = time.monotonic() + 300
    while ahead.busy() and time.monotonic() < end:
        time.sleep(0.01)
    return ahead


def _ahead():
    from fission180 import render, render_ahead

    calls, here = [], render._tessellated
    render._tessellated = lambda *args: calls.append(1) or here(*args)
    folders = []
    make = tempfile.mkdtemp
    tempfile.mkdtemp = lambda *a, **k: folders.append(make(*a, **k)) or folders[-1]
    look, render.shape_to_read = render.shape_to_read, lambda shape: shape
    many, render_ahead.MANY_FACES[0] = render_ahead.MANY_FACES[0], 20
    try:
        shapes = [_plate(i) for i in range(4)]
        ahead = _until(render_ahead.Ahead(shapes, 0.05))
        got = [render.tessellated(s, 0.05) for s in shapes]
        _print(not calls, "the triangles of many bodies are not made here (%d were)" % len(calls))
        _print(all(_same(a, here(s, 0.05, 10.0)) for a, s in zip(got, shapes)), "they are the same as made here")
        ahead.close()
        _print(not render._READY, "nothing is kept twice")
        _print(not render_ahead.Ahead(shapes, 0.05).going, "what was read is not read again")
        _print(render_ahead.Ahead([_plate(9)], 0.05).busy() is False, "one small body is made here")

        ahead = render_ahead.Ahead([_plate(i + 20) for i in range(4)], 0.05)
        ahead.busy()
        ahead.cancel()
        _print(not ahead.busy() and not render._READY, "given up: over at once")
        thread = ahead._thread
        if thread is not None:
            thread.join(60)
        _print(not [f for f in folders if os.path.isdir(f)], "no folder is left (%d were made)" % len(folders))

        def fails(*_args, **_more):
            raise RuntimeError("no such program")

        run, render_ahead.own_process.run = render_ahead.own_process.run, fails
        try:
            more = [_plate(i + 30) for i in range(4)]
            _until(render_ahead.Ahead(more, 0.05))
            _print(all(_same(render.tessellated(s, 0.05), here(s, 0.05, 10.0)) for s in more) and len(calls) == 4,
                   "where no other program starts they are made here")  # fmt: skip
        finally:
            render_ahead.own_process.run = run
    finally:
        render._tessellated, render.shape_to_read, tempfile.mkdtemp = here, look, make
        render_ahead.MANY_FACES[0] = many


def main():
    for part in (_dialogs, _materials, _marker, _ahead):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (part.__name__, exc))
    print("dialog cancel done %d" % _count[0], flush=True)
