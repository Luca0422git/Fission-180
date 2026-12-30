# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step in error that stands in a design for good costs nothing when something else changes, and
is tried again when there is a reason (timeline_ops._pass_through_failures, failed_steps.py), in
real FreeCAD without a window; run by Fission180Tests/unit/test_failed_steps_freecad.py. Prints
"failed steps BAD <what>" for every failed check and "failed steps done <n>" at the end.

The made-up design: a body whose second step fails, a third step after it, a copy of that body
(an object beside the bodies, as a pasted component's) and a body made of the copy, which stood
still for good: "waiting" for the copy, the failed step was passed over once for every body of
the design, after every change of anything. The steps count how often they are computed."""

import os
import shutil
import tempfile

import FreeCAD as App
import Part

V = App.Vector
WHY = "The spring cannot be bent like that"
FLAT = "The spring was bent flat"
_count = [0]
runs = {}  # step -> how often it was computed


def _print(ok, what):
    _count[0] += 1
    print("failed steps %s %s" % ("ok" if ok else "BAD", what), flush=True)


class Step:
    """A step of a body that adds a post, or fails while its Bend is over 90."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyAngle", "Bend")
        obj.addProperty("App::PropertyFloat", "At")
        obj.Proxy = self

    def execute(self, obj):
        runs[obj.Name] = runs.get(obj.Name, 0) + 1
        base = obj.BaseFeature.Shape
        if float(obj.Bend) > 90 or base.BoundBox.ZMax > 50:
            raise ValueError(FLAT if float(obj.Bend) > 200 else WHY)
        obj.Shape = base.fuse(Part.makeBox(2, 2, 30, V(obj.At, 2, 0)))


class Polite(Step):
    """The same, but it passes its base through by itself before it fails, as Fission 180's own steps do."""

    def execute(self, obj):
        try:
            Step.execute(self, obj)
        except ValueError:
            obj.Shape = obj.BaseFeature.Shape
            raise


class First:
    """The first step of a body: a box, or in error while its Bend is over 90."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyAngle", "Bend")
        obj.Proxy = self

    def execute(self, obj):
        runs[obj.Name] = runs.get(obj.Name, 0) + 1
        if float(obj.Bend) > 90:
            raise ValueError(WHY)
        obj.Shape = Part.makeBox(5, 5, 5)


class Copy:
    """A copy of a body beside the bodies (as instances.py makes one)."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLink", "Source")
        obj.Proxy = self

    def execute(self, obj):
        runs[obj.Name] = runs.get(obj.Name, 0) + 1
        there = App.Matrix()
        there.move(V(100, 0, 0))
        obj.Shape = obj.Source.Shape.transformGeometry(there)


def _design():
    doc = App.newDocument("failed_steps_check")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 10, 5
    for name, at in (("Leg", 10), ("After", 30)):
        step = body.newObject("PartDesign::FeaturePython", name)
        Step(step)
        step.At = at
    copy = doc.addObject("Part::FeaturePython", "Copy")
    Copy(copy)
    copy.Source = body
    other = doc.addObject("PartDesign::Body", "Other")
    other.BaseFeature = copy
    for i in range(12):  # (the rest of the design)
        more = doc.addObject("PartDesign::Body", "More%d" % i)
        more.newObject("PartDesign::AdditiveBox", "MoreBox%d" % i)
    return doc


def _posts(shape):
    """Where the posts of the part stand (they reach higher than its plate)."""
    tops = [f for f in shape.Faces if abs(f.CenterOfMass.z - 30) < 1e-6]
    return sorted(round(f.CenterOfMass.x) for f in tops)


def _red(obj):
    return "Invalid" in obj.State


def _ran(doc, act, step=True):
    """What was computed when `act` was done and the design recomputed: {step: how often}. `step`: as a
    dialog does it, all in one undo step."""
    from fission180 import timeline_ops

    before = dict(runs)
    if step:
        doc.openTransaction("Something")
    act()
    timeline_ops.recompute(doc)
    if step:
        doc.commitTransaction()
    timeline_ops.settle(doc)  # (the window settles after every recompute, whoever started it)
    return {n: k - before.get(n, 0) for n, k in runs.items() if k != before.get(n, 0)}


def _passed_over(doc, where):
    """The failed step adds nothing, what stands after it and on it is there."""
    leg, other = doc.Leg, doc.Other
    _print(_red(leg) and _posts(leg.Shape) == [], "%s: the failed step is red, adds nothing" % where)
    _print(_posts(doc.Body.Shape) == [31] and not _red(doc.After), "%s: the step after it is there" % where)
    _print(_posts(other.Shape) == [131], "%s: the body made of the copy too (%s)" % (where, _posts(other.Shape)))


def _all_there(doc, where):
    _print(not _red(doc.Leg), "%s: no step is red" % where)
    _print(_posts(doc.Body.Shape) == [11, 31], "%s: the step has its shape back" % where)
    _print(_posts(doc.Other.Shape) == [111, 131], "%s: so has the copy (%s)" % (where, _posts(doc.Other.Shape)))


def _kept_in_the_file(folder):
    """A compiled step that failed with all it holds is not built again at the next opening: it would only fail
    again. It is tried where it could come out otherwise, and by Compute All."""
    from fission180 import failed_steps, timeline_ops

    doc = App.newDocument("kept_in_the_file")
    doc.UndoMode = 1
    for part in ("", "More"):
        body = doc.addObject("PartDesign::Body", "%sBody" % part)
        box = body.newObject("PartDesign::AdditiveBox", "%sBox" % part)
        box.Length, box.Width, box.Height = 40, 10, 5
    doc.recompute()
    fillet = doc.Body.newObject("PartDesign::Fillet", "Round")
    fillet.Base, fillet.Radius = (doc.Box, ["Edge1"]), 1
    fillet.recompute()
    _print(not _red(fillet), "a fillet that fits")
    tries = []
    note = failed_steps._note

    def counted(obj):
        tries.append(obj.Name)
        note(obj)

    def saved(change=None, computed=True, by=None):
        """The design changed, saved and opened again; the steps tried while something else in it changes."""
        nonlocal doc
        if change is not None:
            change(doc)
        if computed:
            timeline_ops.recompute(doc)
        path = os.path.join(folder, "kept%d.FCStd" % len(os.listdir(folder)))
        maker = failed_steps._maker
        if by:
            failed_steps._maker = lambda: by
        try:
            doc.saveAs(path)
        finally:
            failed_steps._maker = maker
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        doc.UndoMode = 1

    def tried(act=None):
        del tries[:]
        _ran(doc, act or (lambda: setattr(doc.MoreBox, "Length", float(doc.MoreBox.Length) + 1)))
        return list(tries)

    def stands(where):
        said = timeline_ops.problem(doc.Round)
        _print(_red(doc.Round) and said[0] == "error" and bool(said[1]), "%s: red, with its reason: %s" % (where, said))
        _print(abs(doc.Body.Shape.Volume - doc.Box.Shape.Volume) < 1e-6, "%s: it adds nothing" % where)

    failed_steps._note = counted
    try:
        saved(lambda d: setattr(d.Round, "Radius", 30))
        _print("Touched" not in doc.Round.State, "opened, it does not wait to be computed: %s" % doc.Round.State)
        _print(tried() == [], "opened, it is not tried for something else: %s" % tries)
        stands("opened")
        saved()
        _print(tried() == [], "nor after another opening: %s" % tries)
        stands("opened twice")
        ran = tried(lambda: [obj.touch() for obj in doc.Objects])
        _print("Round" in ran, "Compute All tries it: %s" % ran)

        saved()
        ran = tried(lambda: setattr(doc.Box, "Width", 11))
        _print("Round" in ran, "it is tried when the step before it changes: %s" % ran)
        stands("after that")
        saved(lambda d: setattr(d.Box, "Width", 12), computed=False)
        ran = tried()
        _print("Round" in ran, "and where that was saved before it was computed: %s" % ran)
        saved(lambda d: setattr(d.Round, "Radius", 31), computed=False)
        ran = tried()
        _print("Round" in ran, "so for a value of its own: %s" % ran)

        saved()
        doc.Round.Radius = 32  # (between the two calls that every opening makes)
        failed_steps.opened(doc)
        ran = tried()
        _print("Round" in ran, "a value changed right after the opening counts: %s" % ran)
        saved(by="another version")
        _print("Round" in tried(), "a file of another version: it is tried: %s" % tries)

        def again(change=None):
            """The same file opened again (nothing saved), `change` done to the file before."""
            nonlocal doc
            path = doc.FileName
            App.closeDocument(doc.Name)
            if change:
                change(path)
            doc = App.openDocument(path)
            doc.UndoMode = 1

        def looked_at():
            """What its opening does in the window (doc_opened._compute_what_waits)."""
            del tries[:]
            timeline_ops.recompute(doc)
            timeline_ops.settle(doc)
            failed_steps.remember(doc)
            return list(tries)

        saved(lambda d: setattr(d.Round, "Radius", 40))
        saved(by="another version")
        whole = open(doc.FileName, "rb").read()
        _print("Round" in looked_at(), "opened for the first time by this version: it is tried: %s" % tries)
        again()
        _print(looked_at() == [], "opened again and never saved: not tried again: %s" % tries)
        stands("opened again")
        _print(open(doc.FileName, "rb").read() == whole, "the file is as it was")
        ran = tried(lambda: setattr(doc.Box, "Width", 13))
        _print("Round" in ran, "it is tried when the step before it changes, here too: %s" % ran)
        again()
        real, failed_steps._maker = failed_steps._maker, lambda: "the next version"
        try:
            again()
            _print("Round" in looked_at(), "by the next version it is tried: %s" % tries)
        finally:
            failed_steps._maker = real
        again(lambda path: os.utime(path, ns=(1, 1)))
        _print("Round" in looked_at(), "and in a file that is another one now: %s" % tries)
        again()
        _print(looked_at() == [], "which is kept in mind in its turn: %s" % tries)
        with open(failed_steps._mind(), "w") as handle:
            handle.write("[{")
        again()
        _print("Round" in looked_at(), "a list that cannot be read is no harm: %s" % tries)

        saved()
        tried(lambda: setattr(doc.Round, "Radius", 1))
        _print(not _red(doc.Round), "put right after an opening: no step is red")
        _print(doc.Body.Shape.Volume < doc.Box.Shape.Volume - 0.1, "and the fillet is there")
        saved()
        _print(failed_steps.TRIED not in doc.Meta, "nothing about it is left in the file: %s" % sorted(doc.Meta))
    finally:
        failed_steps._note = note
    App.closeDocument(doc.Name)


def _passes_by_itself(doc):
    """The body and its copy follow a last step that failed and gave itself the shape before it."""
    body = doc.addObject("PartDesign::Body", "Hooked")
    box = body.newObject("PartDesign::AdditiveBox", "HookBox")
    box.Length, box.Width, box.Height = 40, 10, 5
    hook = body.newObject("PartDesign::FeaturePython", "Hook")
    Polite(hook)
    hook.At = 10
    copy = doc.addObject("Part::FeaturePython", "HookedCopy")
    Copy(copy)
    copy.Source = body
    _ran(doc, lambda: None)
    _print(_posts(body.Shape) == [11] and _posts(copy.Shape) == [111], "a last step that holds")
    _ran(doc, lambda: setattr(hook, "Bend", 120))
    _print(_red(hook) and _posts(body.Shape) == [], "it failed: the body is without it")
    _print(_posts(copy.Shape) == [], "and so is the copy of the body")
    ran = _ran(doc, lambda: None, step=False)
    _print(set(ran) == {"Hook"}, "a recompute: only the step is tried: %s" % ran)
    _ran(doc, lambda: setattr(hook, "Bend", 10))
    _print(_posts(body.Shape) == [11] and _posts(copy.Shape) == [111], "put right: both have it again")

    # the same with a step after it, and what is before it changing while it is in error
    last = body.newObject("PartDesign::FeaturePython", "Last")
    Step(last)
    last.At = 30
    _ran(doc, lambda: None)
    _ran(doc, lambda: setattr(hook, "Bend", 120))
    _print(_posts(body.Shape) == [31] and _posts(copy.Shape) == [131], "the step after it: without it too")
    _ran(doc, lambda: setattr(box, "Width", 14))
    wide = [round(o.Shape.BoundBox.YMax) for o in (hook, last, body, copy)]
    _print(wide == [14, 14, 14, 14], "a change before it reaches what is after it: %s" % wide)
    _ran(doc, lambda: setattr(doc.MoreBox3, "Length", 27))
    ran = _ran(doc, lambda: setattr(doc.MoreBox3, "Length", 28))
    _print(ran == {}, "and it rests: %s" % ran)

    # tried in an undo step of something else, which holds what that trial made: undone and redone it rests
    for what, back in (("undone", doc.undo), ("redone", doc.redo)):
        if back == doc.undo:
            ran = _ran(doc, lambda: (setattr(doc.MoreBox3, "Length", 29), hook.touch()))
            _print(ran.get("Hook", 0) >= 1, "tried in another undo step: %s" % ran)
        back()
        _print(_red(hook) and "Touched" not in hook.State, "%s, it is at rest: %s" % (what, hook.State))
        ran = _ran(doc, lambda: None, step=False)
        _print("Hook" not in ran, "%s, it is not tried again: %s" % (what, ran))
    _ran(doc, lambda: setattr(box, "Width", 15))
    doc.undo()
    ran = _ran(doc, lambda: None, step=False)
    _print(ran.get("Hook", 0) >= 1, "it is, where the step before it was put back: %s" % ran)
    wide = [round(o.Shape.BoundBox.YMax) for o in (hook, last, body, copy)]
    _print(wide == [14, 14, 14, 14], "and all of it is as it was: %s" % wide)


def _beside_a_dialog(doc):
    """A dialog opens right after a step failed: the step rests when the dialog's own step does not stand on it. What
    it is built on changes and only that is computed (a preview leaves out what comes after): it is not taken for
    tried, and does not rest for a dialog of something else."""
    from fission180 import failed_steps

    leg = doc.Leg
    for step, stays in ((doc.After, True), (leg, True), (doc.MoreBox3, False), (None, False)):
        name = step.Name if step is not None else "a new one"
        _ran(doc, lambda: setattr(leg, "Bend", 10))
        _ran(doc, lambda: setattr(leg, "Bend", 120))
        failed_steps.rest_beside(doc, step)
        _print(("Touched" in leg.State) == stays, "a dialog of %s: the red step %s" % (
            name, "is tried in it" if stays else "rests"))  # fmt: skip

    _ran(doc, lambda: setattr(leg, "Bend", 10))
    _ran(doc, lambda: setattr(leg, "Bend", 120))
    doc.openTransaction("The step before it")
    doc.Box.Width = 18
    doc.recompute([doc.Box])
    wide = [round(o.Shape.BoundBox.YMax) for o in (doc.Box, leg)]
    _print(wide[0] == 18 and wide[1] != 18, "only the box is computed: %s" % wide)
    doc.commitTransaction()
    failed_steps.rest_beside(doc, doc.MoreBox3)
    ran = _ran(doc, lambda: None, step=False)
    wide = [round(o.Shape.BoundBox.YMax) for o in (leg, doc.After, doc.Body, doc.Other)]
    _print(ran.get("Leg", 0) >= 1 and wide == [18] * 4, "the red step after it does not rest: %s %s" % (ran, wide))
    _ran(doc, lambda: (setattr(doc.Box, "Width", 12), setattr(leg, "Bend", 10)))
    _all_there(doc, "put right after the dialogs")


def _says_the_reason_it_stands_for(doc):
    """A red step changed to one that fails for another reason, and Undo: it is not tried again, and says the reason
    it stands in the design for, not the one FreeCAD heard last."""
    from fission180 import timeline_ops, undo_fast

    undo_fast.install()
    _ran(doc, lambda: setattr(doc.Leg, "Bend", 120))
    _ran(doc, lambda: setattr(doc.Leg, "Bend", 230))
    said = timeline_ops.problem(doc.Leg)
    _print(said[0] == "error" and FLAT in said[1], "bent flat: it says so: %s" % (said,))
    before = dict(runs)
    doc.undo()
    fast = undo_fast.settle_without_rebuild(doc)
    said = timeline_ops.problem(doc.Leg)
    _print(fast and runs == before, "undone: nothing is tried")
    _print(said[0] == "error" and WHY in said[1], "and it says what it stands there for: %s" % (said,))
    _ran(doc, lambda: setattr(doc.Leg, "Bend", 10))
    _all_there(doc, "put right after that")


def _nothing_left(doc):
    """A body whose only step fails has nothing left, which is no fault of the body: FreeCAD does not try
    to compute it (it would tell the person "Tip shape is empty": the unit test looks for it)."""
    from fission180 import timeline_ops

    body = doc.addObject("PartDesign::Body", "Alone")
    first = body.newObject("PartDesign::FeaturePython", "First")
    First(first)
    _ran(doc, lambda: None)
    _print(abs(body.Shape.Volume - 125) < 1e-6, "a body of one step")
    first.Bend = 120
    for what, act in (
        ("the step fails", lambda: None),
        ("something else changed", lambda: setattr(doc.MoreBox2, "Length", 27)),
        ("its step hidden", lambda: setattr(first, "Visibility", not first.Visibility)),
        ("shown", lambda: setattr(first, "Visibility", not first.Visibility)),
        ("another thing done", lambda: setattr(doc.MoreBox2, "Length", 28)),
        ("the body marked as something in it is hidden", lambda: setattr(body, "_GroupTouched", True)),
    ):
        doc.openTransaction(what)
        act()
        doc.recompute()  # (as the window does: not muted)
        doc.commitTransaction()
        timeline_ops.settle(doc)
        _print(_red(first) and body.Shape.isNull(), "%s: nothing is left of it" % what)
    _ran(doc, lambda: setattr(first, "Bend", 10))
    _print(abs(body.Shape.Volume - 125) < 1e-6 and not _red(body), "the step put right: the body is back")
    doc.removeObject(first.Name)
    doc.removeObject(body.Name)


def main():
    folder = tempfile.mkdtemp(prefix="failed-steps-")
    try:
        _check(folder)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s" % exc)
    shutil.rmtree(folder, ignore_errors=True)
    print("failed steps done %d" % _count[0], flush=True)


def _check(folder):
    from fission180 import timeline_ops

    timeline_ops.install_guard()
    doc = _design()
    _ran(doc, lambda: None)
    _all_there(doc, "to begin with")

    ran = _ran(doc, lambda: setattr(doc.Leg, "Bend", 120))
    _passed_over(doc, "its own value changed")
    _print(max(ran.values()) <= 2, "each step is computed once or twice, not once for each body: %s" % ran)
    _print(WHY in timeline_ops.problem(doc.Leg)[1], "the timeline says why: %s" % (timeline_ops.problem(doc.Leg),))

    # no rest while it is worked on: every recompute tries it and has its reason
    _print("Touched" in doc.Leg.State, "it does not rest at once: %s" % doc.Leg.State)
    for what in ("a recompute", "one more"):
        ran = _ran(doc, lambda: None, step=False)
        _print(ran.get("Leg", 0) >= 1 and WHY in doc.Leg.getStatusString(), "%s tries it: %s" % (what, ran))
        _print(set(ran) == {"Leg"}, "%s: and nothing that stands on it: %s" % (what, ran))
    doc.openTransaction("A dialog")
    doc.MoreBox1.Length = 24
    _ran(doc, lambda: None, step=False)
    _print("Touched" in doc.Leg.State, "nor while an undo step is open: %s" % doc.Leg.State)
    doc.commitTransaction()

    _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 26))  # (the next thing done: tried a last time)
    _print("Touched" not in doc.Leg.State and _red(doc.Leg), "then it rests: %s" % doc.Leg.State)
    ran = _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 25))
    _print(ran == {}, "something else changed: none of it is computed again: %s" % ran)
    _passed_over(doc, "something else changed")
    said = timeline_ops.problem(doc.Leg)
    _print(said[0] == "error" and WHY in said[1], "it still says why: %s" % (said,))

    ran = _ran(doc, lambda: setattr(doc.Box, "Width", 12))
    _print(ran.get("Leg", 0) >= 1, "the step before it changed: it is tried again: %s" % ran)
    _passed_over(doc, "the step before it changed")
    wide = [round(o.Shape.BoundBox.YMax) for o in (doc.Leg, doc.Body, doc.Other)]
    _print(wide == [12, 12, 12], "the change reaches everything after it: %s" % wide)

    _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 26))
    ran = _ran(doc, lambda: setattr(doc.After, "At", 20))
    _print(ran.get("Leg", 0) == 0 and _posts(doc.Other.Shape) == [121], "a step after it: only that (%s)" % ran)
    _ran(doc, lambda: setattr(doc.After, "At", 30))

    # a change that waits (Compute All off) is not taken for tried
    doc.RecomputesFrozen = True
    doc.Leg.Bend = 45
    timeline_ops.settle(doc)
    _print("Touched" in doc.Leg.State, "a value changed while nothing is computed waits: %s" % doc.Leg.State)
    doc.RecomputesFrozen = False
    _ran(doc, lambda: None)
    _all_there(doc, "computed again")

    _ran(doc, lambda: setattr(doc.Leg, "Bend", 100))
    _passed_over(doc, "red again")
    _ran(doc, lambda: setattr(doc.Leg, "Bend", 10))
    _all_there(doc, "its value put right")
    _ran(doc, doc.undo, step=False)
    _passed_over(doc, "after an Undo")
    _ran(doc, doc.undo, step=False)
    _all_there(doc, "after another Undo")
    _ran(doc, doc.redo, step=False)
    _passed_over(doc, "after a Redo")

    ran = _ran(doc, lambda: [obj.touch() for obj in doc.Objects])
    _print(ran.get("Leg", 0) >= 1, "Compute All tries it (%s)" % ran)
    _passed_over(doc, "Compute All")

    # saved and opened again
    _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 26))
    path = os.path.join(folder, "a.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    doc.Leg.ShapeMaterial = doc.Leg.ShapeMaterial  # (as the person's own materials are put back)
    said = timeline_ops.problem(doc.Leg)
    _print(said[0] == "error" and WHY in said[1], "opened again it says why: %s" % (said,))
    ran = _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 27))
    _print(ran.get("Leg", 0) >= 1, "opened again it is tried once more: %s" % ran)
    _print(set(ran) <= {"Leg"}, "and nothing else is computed for it: %s" % ran)
    _passed_over(doc, "opened again")
    ran = _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 26))
    _print(ran == {}, "then it rests: %s" % ran)
    doc.openTransaction("Cancelled")
    doc.MoreBox1.Length = 24
    doc.abortTransaction()
    ran = _ran(doc, lambda: None, step=False)
    _print(ran == {}, "after a Cancel of something else it is not tried: %s" % ran)
    for how, computed in (("computed", True), ("not computed", False)):
        doc.openTransaction("Cancelled")
        doc.Box.Width = 16
        if computed:
            timeline_ops.recompute(doc)
        doc.abortTransaction()
        ran = _ran(doc, lambda: None, step=False)
        _print(ran.get("Leg", 0) >= 1, "it is, where the step before it was changed (%s): %s" % (how, ran))
        _passed_over(doc, "after that Cancel")
        _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 25))
        ran = _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 26))
        _print(ran == {}, "and rests again: %s" % ran)
    _ran(doc, lambda: setattr(doc.Leg, "Bend", 5))
    _all_there(doc, "put right after opening")

    # the step before it is what is wrong; two in error, one after the other
    _ran(doc, lambda: setattr(doc.Box, "Height", 60))
    _print(_red(doc.Leg) and _red(doc.After), "both steps after a tall box are red")
    _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 28))
    ran = _ran(doc, lambda: setattr(doc.MoreBox1, "Length", 27))
    _print(ran == {}, "and rest: %s" % ran)
    _ran(doc, lambda: setattr(doc.Box, "Height", 5))
    _all_there(doc, "the box put right")
    _beside_a_dialog(doc)
    _says_the_reason_it_stands_for(doc)
    _passes_by_itself(doc)
    _nothing_left(doc)
    App.closeDocument(doc.Name)
    _kept_in_the_file(folder)
