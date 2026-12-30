# SPDX-License-Identifier: LGPL-2.1-or-later
"""What follows a change of one part of an assembly is work on that part, not on all the others (real
FreeCAD, no window; run by Fission180Tests/unit/test_edit_cost_freecad.py). Prints "edit cost check BAD
<what>" for every failed check and "edit cost check done <n>" at the end.

Counted, not timed: how many steps are recorded again, bodies looked at, shapes copied, materials read. In
a large assembly all of these ran for every body after every change, and each value typed
in Extrude took seconds (found 2026-12-28)."""

import traceback

import FreeCAD as App

from Fission180Tests.headless.change_log_check import _part

V = App.Vector
PARTS = 12
_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\nedit cost check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


class _Calls:
    """How often each of `names` ("function" of `module`) is called in the block."""

    def __init__(self, module, *names):
        self.module, self.names = module, names

    def __enter__(self):
        self.real = {name: getattr(self.module, name) for name in self.names}
        self.count = dict.fromkeys(self.names, 0)

        def counted(name):
            def call(*args, **kwargs):
                self.count[name] += 1
                return self.real[name](*args, **kwargs)

            return call

        for name in self.names:
            setattr(self.module, name, counted(name))
        return self

    def __exit__(self, *_exc):
        for name, real in self.real.items():
            setattr(self.module, name, real)
        return False


def after_a_recompute(doc, made):
    """timeline_ops.settle: the picks and places it records, the splits it looks after."""
    from fission180 import split_face, timeline_ops

    timeline_ops.recompute(doc)
    timeline_ops.recompute(doc)
    pad = made[4][3]
    with _Calls(timeline_ops, "_ref_props", "_face_place") as calls:
        with _Calls(split_face, "_keeps_a_split") as split:
            pad.Length = 8
            timeline_ops.recompute(doc)
    _say(calls.count["_ref_props"] <= 6, "the steps whose picks are recorded again", calls.count)
    _say(calls.count["_face_place"] <= 6, "the sketches whose faces are measured again", calls.count)
    _say(split.count["_keeps_a_split"] <= 9, "the steps looked at for a split face", split.count)
    refs, frames = dict(timeline_ops._REFS[doc.Name]), dict(timeline_ops._FRAMES[doc.Name])
    timeline_ops._RECORDED.forget(doc.Name)
    timeline_ops._FRAMES_READ.forget(doc.Name)
    timeline_ops.remember_references(doc)
    now = timeline_ops._REFS[doc.Name]
    _say(refs and {k: v[0] for k, v in refs.items()} == {k: v[0] for k, v in now.items()}, "...and all are as read anew", len(refs))
    same = set(frames) == set(timeline_ops._FRAMES[doc.Name])
    _say(frames and same and all(a[0].isSame(timeline_ops._FRAMES[doc.Name][k][0], 1e-9) for k, a in frames.items()),
         "...the sketches' places too", len(frames))  # fmt: skip


def extrude_preview(doc, made):
    """The bodies an extrude can act on: asked once for each preview, not copied."""
    from fission180 import bodies, extrude_bodies

    comp, body, sketch, _pad = made[5]
    top = body.newObject("Sketcher::SketchObject", "Top")
    import Part

    for a, b in ((V(2, 2), V(6, 2)), (V(6, 2), V(6, 6)), (V(6, 6), V(2, 6)), (V(2, 6), V(2, 2))):
        top.addGeometry(Part.LineSegment(a, b))
    doc.recompute()
    options = {"operation": "join", "distance": 7}
    with _Calls(extrude_bodies, "_candidate_bodies", "_step_times") as calls:
        way = extrude_bodies.in_the_way([(top, "")], options)
        extrude_bodies.inside_others([(top, "")], options, own=set())
    _say(calls.count["_candidate_bodies"] == 1, "the bodies an extrude can meet are looked for once", calls.count)
    _say(way is not None and [b.Name for b in way[2]] == [body.Name], "the extrude meets the part it is in", way)
    found = dict((b.Name, s) for b, s in extrude_bodies.candidate_bodies(doc))
    _say(len(found) == PARTS and all(s.isPartner(doc.getObject(n).Shape) for n, s in found.items()), "their shapes are not copied", len(found))
    apart = []
    for name, shape in found.items():
        want = bodies.global_shape(doc.getObject(name))
        a, b = shape.BoundBox, want.BoundBox
        if abs(shape.Volume - want.Volume) > 1e-6 or (a.Center - b.Center).Length > 1e-6:
            apart.append(name)
    _say(not apart, "...and stand where the bodies stand", apart)
    comp.Placement.Base = V(0, 0, 40)
    moved = dict((b.Name, s) for b, s in extrude_bodies.candidate_bodies(doc))[body.Name]
    _say(abs(moved.BoundBox.ZMin - 40) < 1e-6, "a part that was moved is found where it is now", moved.BoundBox)
    doc.recompute()


def materials(doc, made):
    """After an undo a material of the person's own is read once, not once for every body made of it."""
    from fission180 import material

    key = material.create_user_material("Edit cost stock", "steel", 3.5)
    try:
        with _Calls(material, "user_entries") as calls:
            material.assign(made[0][1], key)
            one = made[0][1]
            material.cards_follow_undo(doc)
        first = calls.count["user_entries"]
        for _comp, body, _sketch, _pad in made[1:]:
            material.assign(body, key)
        with _Calls(material, "user_entries") as calls:
            material.cards_follow_undo(doc)
        _say(calls.count["user_entries"] <= 4, "the person's materials are read", (first, calls.count))
        material._write_card(material.entry(key), 9.0, {})
        material.cards_follow_undo(doc)
        rho = material.density_of(key)
        _say(abs(rho * 1e6 - 3.5) < 1e-6 and one is not None, "a card that differs still gets its value back", rho)
    finally:
        material.delete_user_material(key)


def cosmetic_threads(made):
    """Whether a step failed is asked of holes and threads, not of every step."""
    from fission180 import preview, thread_ui

    class Shown:
        Visibility = True

    class Body:
        ViewObject = Shown()

        def __init__(self, body):
            self.body = body

        def __getattr__(self, name):
            return getattr(self.body, name)

    class Doc:
        def findObjects(self, _kind):
            return [Body(body) for _comp, body, _sketch, _pad in made]

    with _Calls(preview, "failure") as calls:
        found = thread_ui.cosmetic_spots(Doc())
    _say(found == [] and calls.count["failure"] == 0, "steps that are no thread are not asked", (found, calls.count))


def forms(doc):
    """Without a form an undo does not read the browser and the timeline once more for the Form workspace."""
    from fission180 import form_ui

    form_ui._WATCH.pop("inside", None)
    with _Calls(form_ui, "_refresh_browser", "_refresh_timeline") as calls:
        form_ui.sync()  # (the first design of the day)
        first = dict(calls.count)
        form_ui.sync()
    _say(not any(first.values()), "a design without a form is opened: nothing is read once more", first)
    _say(calls.count == first, "no form: nothing is read again", (first, calls.count))


def recovery_waits(doc):
    """A big design's recovery copy waits for a good moment, and not for ever; a small one does not."""
    from fission180 import recovery_core, versions_ui
    from fission180.compat import QtCore

    class Timer:
        def __init__(self, left):
            self.left, self.started = left, 0

        def start(self, _ms=0):
            self.started += 1

        def stop(self):
            pass

        def isActive(self):
            return self.left > 0

        def interval(self):
            return 300000

        def remainingTime(self):
            return self.left

    recovery = versions_ui.Recovery.__new__(versions_ui.Recovery)
    recovery._took, recovery._waits, recovery._packing = {doc.Name: 0.05}, None, []
    recovery.timer, recovery.again = Timer(300000), Timer(0)
    written, away = [], versions_ui._is_away
    recovery.save_all = lambda forced, wait: written.append(1) or 1
    recovery.busy = lambda: False
    hands, clock, monotonic = [0], [1000.0], versions_ui.time.monotonic
    recovery._hands = lambda: (hands[0], 0, QtCore.Qt.NoButton)

    def ticks(*steps):
        """How many copies: (seconds later, where the pointer is) by turns."""
        del written[:]
        for later, hands[0] in steps:
            clock[0] += later
            recovery.tick()
        return len(written)

    versions_ui.time.monotonic, versions_ui._is_away = lambda: clock[0], lambda: False
    try:
        _say(ticks((0, 0)) == 1, "a small design's copy is written at once")
        recovery._took[doc.Name] = 3.0
        started = recovery.timer.started
        _say(ticks((0, 1), (2.5, 2), (3, 2), (2.5, 2)) == 0, "a big one's waits, also in a pause of a few seconds")
        _say(recovery.again.started == 4 and recovery.timer.started == started, "... and looks again", recovery.again.started)
        _say(ticks((5, 2)) == 1 and recovery.timer.started == started + 1, "... until the hands rest; the next is due an interval later")
        moving = [(2.5, 10 + i) for i in range(int(recovery_core.LATEST / 2.5))]
        _say(ticks((0, 3), *moving[:-1]) == 0 and ticks((2.5, 5000)) == 1, "...but not for ever", clock)
        del written[:]
        recovery.moment(True)
        _say(not written, "work ended, just after a copy: nothing")
        recovery.timer.left = 140000
        versions_ui._is_away = lambda: True
        recovery.moment(False)
        versions_ui._is_away = lambda: False
        _say(len(written) == 1, "another program came to the front, half the interval is over: written")
        recovery.busy = lambda: True
        recovery.moment(True)
        recovery.busy = lambda: False
        _say(len(written) == 1 and recovery._waits is None, "not while a command is open")
        recovery.moment(True)
        _say(len(written) == 2, "long work ended: written")
    finally:
        versions_ui.time.monotonic, versions_ui._is_away = monotonic, away

    class Box:
        said = "1"

        def text(self):
            return Box.said

    before = versions_ui._typed(Box())
    Box.said = "12"
    _say(versions_ui._typed(Box()) != before, "typing with the mouse at rest is work too", before)


def threads_wait():
    """While one design is computed the others are not looked through for threads to draw, again and again."""
    import types

    from fission180 import thread_ui

    designs = {name: types.SimpleNamespace(Name=name, Recomputing=name == "Busy") for name in ("Busy", "Large")}
    threads = thread_ui._CosmeticThreads()
    looked, waits = [], []
    threads.refresh, threads.schedule = lambda doc: looked.append(doc.Name), lambda: waits.append(1)
    app, thread_ui.App = thread_ui.App, types.SimpleNamespace(listDocuments=lambda: designs, getDocument=designs.get)
    try:
        threads.refresh_all()
        _say(not looked and len(waits) == 1, "threads: nobody is looked through while a design is computed", (looked, waits))
        designs["Busy"].Recomputing = False
        threads.refresh_all()
        _say(sorted(looked) == ["Busy", "Large"], "threads: all are afterwards", looked)
    finally:
        thread_ui.App = app


def names_of_sizes(doc, made):
    """After a new step only what changed is asked whether its sizes have their d-numbers."""
    from fission180 import model_names, parameters

    def names():
        return {o.Name: model_names.stored(o) for o in doc.Objects if model_names.stored(o)}

    model_names.keep_all(doc)
    model_names.keep_all(doc)
    first = names()
    body, pad = made[3][1], made[3][3]
    with _Calls(parameters, "_object_rows") as calls:
        model_names.keep_all(doc)
        idle = calls.count["_object_rows"]
        pocket = body.newObject("PartDesign::Chamfer", "Chamfer")
        pocket.Base, pocket.Size = (body.Tip, ["Edge1"]), 0.5
        doc.recompute()
        model_names.keep_all(doc)
    _say(idle == 0, "nothing changed: no step is asked for its sizes", idle)
    most = len(doc.Objects) // 2  # (its part, with the origins in it; twice, for the names just written)
    _say(calls.count["_object_rows"] <= most, "a step made: the part it is in is asked", (calls.count, most))
    now = names()
    given = [n for found in now.values() for n in found.values()]
    _say(all(now.get(k) == v for k, v in first.items()), "the names given stay")
    new = list(now.get(pocket.Name, {}).values())
    top = max(int(n[1:]) for found in first.values() for n in found.values())
    _say(new and all(int(n[1:]) > top for n in new), "the new step's are the next ones", (new, top))
    _say(len(given) == len(set(given)), "no name twice", len(given))
    left = model_names.names(doc)[1]
    _say(not left, "every size has a name", left)
    _say(pad.Name in now, "an extrude's distance has one", list(now)[:5])


def joints_left_alone():
    """A change of a part no joint holds does not measure the joints again."""
    from Fission180Tests.headless.assembly_hunt_check import boxes, joined
    from fission180 import joints, joints_ui

    doc, (a, b, c, d) = boxes(4)
    joined(doc, "rigid", b, a)
    joined(doc, "slider", c, b)
    doc.recompute()
    watch = joints_ui.Watch()
    for _ in range(3):
        watch._run(doc.Name)
    with _Calls(joints, "repair_references") as calls:
        d.Height = 17
        doc.recompute()
        watch._run(doc.Name)
        alone = calls.count["repair_references"]
        a.Height = 17
        doc.recompute()
        watch._run(doc.Name)
    _say(alone == 0, "a part without joints: the joints are left alone", alone)
    _say(calls.count["repair_references"] == 1, "a part with a joint: they are looked at", calls.count)
    _say(not joints.needs_solve(doc), "...and in order")
    App.closeDocument(doc.Name)


def joints_found_at_opening():
    """A joint that lost its element's name finds it once, when the design is opened: the Undo of the
    next step cannot take that back."""
    from Fission180Tests.headless.assembly_hunt_check import boxes, joined
    from fission180 import joints, joints_ui, undo_fast

    doc, (a, b, c, d) = boxes(4)
    joint = joined(doc, "rigid", b, a)
    doc.recompute()
    subs = list(joint.Reference1[1])
    joint.Reference1 = [joint.Reference1[0], [s.replace("Face5", "?Face5") for s in subs]]
    doc.recompute()
    doc.clearUndos()
    joints_ui.find_references_opened(doc)
    _say(list(joint.Reference1[1]) == subs, "the lost name is found at the opening", joint.Reference1[1])
    _say(not [o.Name for o in doc.Objects if "Touched" in o.State], "...and nothing is to be computed for it")
    watch = joints_ui.Watch()
    doc.openTransaction("taller")
    d.Height = 21
    doc.recompute()
    watch._run(doc.Name)
    doc.commitTransaction()
    doc.undo()
    before = undo_fast.stats["skipped"]
    fast = undo_fast.settle_without_rebuild(doc)
    _say(fast and undo_fast.stats["skipped"] == before + 1, "the next Undo builds nothing again", undo_fast.stats)
    App.closeDocument(doc.Name)


def main():
    from fission180 import components, doc_epoch, extrude, undo_fast

    doc_epoch.install()
    undo_fast.install()
    doc = App.newDocument("Costs")
    doc.UndoMode = 1
    made = [_part(doc, components, extrude, n) for n in range(PARTS)]
    for _comp, body, _sketch, pad in made:
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base, fillet.Radius = (pad, ["Edge1"]), 1
        on = body.newObject("Sketcher::SketchObject", "On")
        on.AttachmentSupport, on.MapMode = [(fillet, "Face6")], "FlatFace"
    doc.recompute()
    for what in (lambda: after_a_recompute(doc, made), lambda: extrude_preview(doc, made), lambda: materials(doc, made),
                 lambda: names_of_sizes(doc, made), lambda: recovery_waits(doc), lambda: cosmetic_threads(made), lambda: forms(doc), threads_wait, joints_left_alone, joints_found_at_opening):  # fmt: skip
        try:
            what()
        except Exception:
            _say(False, "ran", traceback.format_exc())
    App.closeDocument(doc.Name)
    print("\nedit cost check done %d" % _count[0], flush=True)
