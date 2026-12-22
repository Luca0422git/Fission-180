# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a mesh step of millions of faces must not do, checked on small ones by counting (real
FreeCAD, no window; run by Fission180Tests/unit/test_mesh_big_work_freecad.py). Prints "mesh work
ok|BAD <what>" for every check and "mesh work done <n>".

redo     Undo and Redo of a mesh step, and of Suppress, put the meshes back that were made: no
         step is worked out again (a Reduce of a million faces was reduced again by Ctrl+Y: 25 s)
combine  how two bodies touch is not looked for when the exact way gives the answer (47 s)
convert  a flat face is made once, however many rounds it takes; too many faces are refused with
         words, not tried; Cancel in each part stops the whole conversion
scan     so is the cleaning of a noisy scan and the try with its small rounded edges sharp
count    Reduce comes to the number of faces asked for; a saved one stays as it was
fill     Erase and Fill makes even faces, about as many as asked for; a saved one stays as it was
ai       its Direct Edit picks faces of a body of 5,000 faces and more
cancel   the numbers of a long step are worked out beside the window, and Cancel leaves the body as
         it was"""

import os
import tempfile

import FreeCAD as App
import Mesh
import numpy as np

from fission180 import insert, mesh, mesh_fit, mesh_fit_core, timeline_ops, undo_fast
from fission180 import mesh_core as core
from fission180.mesh_boolean_core import Cancelled

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nmesh work %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


class Counted:
    """Counts the calls of a function while it stands in its place."""

    def __init__(self, owner, name):
        self.owner, self.name, self.real, self.calls = owner, name, getattr(owner, name), 0

    def __enter__(self):
        def call(*args, **kwargs):
            self.calls += 1
            return self.real(*args, **kwargs)

        setattr(self.owner, self.name, call)
        return self

    def __exit__(self, *_exc):
        setattr(self.owner, self.name, self.real)


class Window:
    """Stands in for the progress window: notes what ran beside it, and presses Cancel in the part
    whose title holds `stop`."""

    stop, beside, titles = None, [], []
    title = ""

    def _look(self):
        self.titles.append(self.title)
        if self.stop is not None and self.stop in self.title:
            raise Cancelled()

    def __call__(self, _fraction):
        self._look()

    def run(self, work, leave=False):
        self._look()
        self.beside.append(self.title)
        return work(lambda _fraction: None)

    def close(self):
        pass


def check_redo():
    undo_fast.install()
    doc = App.newDocument("Redo")
    doc.UndoMode = 1
    body = doc.addObject("Mesh::Feature", "Ball")
    body.Mesh = Mesh.createSphere(10.0, 40)
    doc.recompute()
    doc.openTransaction("Reduce")
    first = mesh.new_step(doc, "MeshReduce", body)
    first.Target, first.Proportion = "Proportion", 50.0
    second = mesh.new_step(doc, "MeshScale", first)
    doc.recompute()
    doc.commitTransaction()
    faces = second.Mesh.CountFacets
    names = first.Name, second.Name
    with Counted(mesh, "_compute") as worked:
        for turn, call in (("Undo", doc.undo), ("Redo", doc.redo)):
            call()
            if undo_fast.touched(doc) and not undo_fast.settle_without_rebuild(doc):
                doc.recompute()
            _print(worked.calls == 0, "%s of two mesh steps works nothing out" % turn, worked.calls)
        first, second = (doc.getObject(n) for n in names)
        _print(second is not None and second.Mesh.CountFacets == faces, "Redo: the same mesh")
        doc.recompute()
        _print(worked.calls == 0, "nor does the recompute after it", worked.calls)
    doc.openTransaction("Edit")
    first.Proportion = 25.0
    doc.recompute()
    doc.commitTransaction()
    fewer = second.Mesh.CountFacets
    _print(fewer < 0.6 * faces, "the first step edited: the step after it follows", (faces, fewer))
    with Counted(mesh, "_compute") as worked:
        doc.undo()
        _print(undo_fast.settle_without_rebuild(doc) and second.Mesh.CountFacets == faces
               and worked.calls == 0, "Undo of the edit: both meshes back", worked.calls)
        doc.redo()
        _print(undo_fast.settle_without_rebuild(doc) and second.Mesh.CountFacets == fewer
               and worked.calls == 0, "Redo of the edit: both again", worked.calls)
    timeline_ops.suppress(doc, [names[0]])
    whole = second.Mesh.CountFacets
    with Counted(mesh, "_compute") as worked:
        doc.undo()
        back = undo_fast.settle_without_rebuild(doc), second.Mesh.CountFacets
        doc.redo()
        again = undo_fast.settle_without_rebuild(doc), second.Mesh.CountFacets
        _print(back == (True, fewer) and again == (True, whole) and worked.calls == 0,
               "Suppress, Undo, Redo: nothing worked out again", (back, again, worked.calls))
    App.closeDocument(doc.Name)


def check_combine():
    a, b = Mesh.createSphere(10.0, 60), Mesh.createSphere(10.0, 60)
    b.translate(8.0, 0.7, 0.3)
    with Counted(core, "touching") as looked:
        result = mesh._boolean(a, b, "Join")
    _print(result.isSolid() and result.CountFacets > 5000 and looked.calls == 0,
           "Combine does not look for touching faces when it has the answer",
           (result.CountFacets, looked.calls))


def _rough():
    """A closed ball of about 6,000 faces, moved in and out a little: some of its flat pieces are
    not flat enough for OpenCASCADE, so it takes more than one round."""
    points, facets = mesh._arrays(Mesh.createSphere(10.0, 55))
    k = np.arange(len(points))
    return mesh.from_topology(
        points * (1.0 + 2e-3 * np.sin(12.9898 * k) * np.cos(78.233 * k))[:, None], facets
    )


def check_convert():
    import Part

    rough = _rough()
    rounds = Counted(insert, "_solid_of_faces")
    with rounds, Counted(Part, "Face") as faces:
        solid = insert._solid_from_regions(rough, True, 2e-2)
    _print(solid.isValid() and rounds.calls > 1, "a rough ball takes %d rounds" % rounds.calls)
    _print(faces.calls < 1.3 * len(solid.Faces), "each flat face is made once",
           (faces.calls, len(solid.Faces), rounds.calls))
    most, insert.MOST_FLAT = insert.MOST_FLAT, 1000
    try:
        with Counted(insert, "_sewn_solid") as sewn:
            insert.solid_from_mesh(rough, "Faceted")
        _print(False, "too many faces are refused")
    except insert.InsertError as exc:
        _print("too many" in str(exc) and "Reduce" in str(exc) and not sewn.calls,
               "too many faces are refused with what to do", (str(exc), sewn.calls))
    finally:
        insert.MOST_FLAT = most
    most, insert.MOST_TRIANGLES = insert.MOST_TRIANGLES, 1000
    try:
        with Counted(mesh, "is_closed") as looked, Counted(insert, "_untangled") as crossed:
            insert.solid_from_mesh(rough, "Prismatic")
        _print(False, "a mesh of too many triangles is refused")
    except insert.InsertError as exc:
        _print("too many to convert" in str(exc) and "Reduce" in str(exc)
               and not looked.calls and not crossed.calls,
               "a mesh of too many triangles is refused at once", (str(exc), looked.calls))
    finally:
        insert.MOST_TRIANGLES = most
    said = []

    def go_on(fraction):
        said.append(fraction)
        return fraction < stop

    mesh_fit.PROGRESS = go_on
    try:
        parts = ((0.0, "looking for faces that cross"), (0.2, "finding the flat faces"),
                 (0.5, "making them"))
        for stop, part in parts:
            del said[:]
            try:
                insert.solid_from_mesh(rough, "Faceted")
                _print(False, "Cancel while %s" % part)
            except insert.ConvertStopped as exc:
                _print("nothing was converted" in str(exc) and said[-1] >= stop
                       and (len(said) < 2 or said[-2] < stop) and insert._RUN == [None],
                       "Cancel while %s stops it all" % part, (str(exc), said))
        stop = 2.0
        del said[:]
        insert.solid_from_mesh(rough, "Faceted")
        _print(said[0] == 0.0 and said[-1] == 1.0 and len(said) > 10, "it says how far it is", said)
    finally:
        mesh_fit.PROGRESS = None
    check_beside()


def check_beside():
    """The numbers of a conversion with a window: on a thread; Cancel does not wait for it."""
    import threading

    let_go, ended = threading.Event(), threading.Event()

    class Whole:
        window, asked = object(), 0

        def __call__(self, _fraction):
            self.asked += 1
            return self.asked < 3

    def work(report):
        on = threading.current_thread()
        let_go.wait(60)
        report(0.5)
        ended.set()
        return on

    whole = Whole()
    try:
        mesh_fit.beside(work, mesh_fit.Share(whole, 0.0, 1.0))
        _print(False, "Cancel does not wait for the numbers")
    except mesh_fit_core.Cancelled:
        _print(not ended.is_set() and whole.asked == 3, "Cancel does not wait for the numbers")
    let_go.set()
    _print(ended.wait(60), "the thread left behind ends")
    whole.asked = -1000000
    _print(mesh_fit.beside(work, mesh_fit.Share(whole, 0.0, 1.0)) is not threading.main_thread(),
           "the numbers are worked out beside the window")


def check_scan():
    """A noisy scan: its cleaning, its faces and the try with sharp edges are worked out beside
    the window, and each can be stopped."""
    import threading

    from Fission180Tests.headless import scan_samples
    from fission180 import mesh_denoise_core, mesh_scan_core

    scan = scan_samples.bracket_scan(patch=False, place=False)
    main, seen = threading.main_thread(), {}

    class Whole:
        window, stop = object(), None

        def __call__(self, _fraction):
            return self.stop is None or self.stop not in seen

    def noted(owner, name):
        real = getattr(owner, name)

        def call(*args, **kwargs):
            seen[name] = threading.current_thread() is not main
            return real(*args, **kwargs)

        setattr(owner, name, call)
        return lambda: setattr(owner, name, real)

    parts = ((mesh_denoise_core, "denoised"), (mesh_fit_core, "segment"),
             (mesh_scan_core, "sharpened"))
    back = [noted(owner, name) for owner, name in parts]
    whole = mesh_fit.PROGRESS = Whole()
    try:
        solid = insert.solid_from_mesh(scan, "Prismatic")
        _print(solid.isValid() and len(solid.Faces) < 20 and "noise" in insert.convert_note(),
               "a noisy scan becomes a clean solid, and says so",
               (len(solid.Faces), insert.convert_note()))
        _print(seen == {name: True for _owner, name in parts},
               "cleaned, taken apart and made sharp beside the window", seen)
        for _owner, name in parts:
            seen.clear()
            whole.stop = name
            try:
                insert.solid_from_mesh(scan, "Prismatic")
                _print(False, "Cancel in %s" % name)
            except insert.ConvertStopped:
                _print(True, "Cancel in %s stops it all" % name)
    finally:
        mesh_fit.PROGRESS = None
        for undo in back:
            undo()


def check_hardly_round():
    """Thousands of faces are not sewn for a few round ones (here: any part with over 30 faces
    and under 90 % round)."""
    from Fission180Tests.headless import mesh_fit_check

    knob = mesh_fit_check._stl(mesh_fit_check.knob(), linear=0.05, angular=0.3)
    kept = mesh_fit.MANY_FACES, mesh_fit.HARDLY_ROUND
    _print(kept[0] >= 5000 and kept[1] <= 0.005, "a hole in a free form is still fitted", kept)
    try:
        with Counted(mesh_fit, "_assemble") as built:
            mesh_fit.MANY_FACES, mesh_fit.HARDLY_ROUND = 30, 0.9
            solid, stats = mesh_fit.solid(knob)
            _print(solid is None and not built.calls and "round" in stats["why"],
                   "many faces and hardly a round one: not sewn", (built.calls, stats.get("why")))
            with Counted(mesh_fit_core, "outline") as outlined, Counted(mesh_fit, "solid") as tries:
                flat = insert.solid_from_mesh(knob, "Prismatic")
            _print(not outlined.calls and tries.calls == 1 and len(flat.Faces) > 200,
                   "... said before their outline, and tried once", (outlined.calls, tries.calls))
            mesh_fit.MANY_FACES, mesh_fit.HARDLY_ROUND = 30, 0.3
            solid, stats = mesh_fit.solid(knob)
            _print(solid is not None and built.calls, "round enough: sewn", stats.get("why"))
    finally:
        mesh_fit.MANY_FACES, mesh_fit.HARDLY_ROUND = kept


def check_count():
    """Reduce comes to the number of faces asked for where FreeCAD's decimation gives up above it
    (here it always does, at three times the number). A step saved before keeps its faces."""
    doc = App.newDocument("Count")
    ball = doc.addObject("Mesh::Feature", "Ball")
    ball.Mesh = Mesh.createSphere(20.0, 100)

    def reduce(version, target="Face Count", kind="Adaptive"):
        step = mesh.new_step(doc, "MeshReduce", ball)
        step.Target, step.FaceCount, step.Proportion, step.ReduceType = target, 2000, 10.0, kind
        if version is None:
            step.removeProperty("ReduceVersion")
        elif version != step.ReduceVersion:
            step.ReduceVersion = version
        doc.recompute()
        return step

    real = mesh._decimated
    mesh._decimated = lambda m, *how: real(m, *(int(3 * how[0]),) + how[1:]) if len(how) == 1 else real(m, *how)
    path = None
    try:
        new, share, even = reduce(2), reduce(2, "Proportion"), reduce(2, kind="Uniform")
        first, before = reduce(1), reduce(None)
        whole = ball.Mesh.CountFacets
        _print(mesh.near_count(new.Mesh.CountFacets, 2000) and mesh.is_closed(new.Mesh)
               and abs(new.Mesh.Volume / ball.Mesh.Volume - 1) < 0.01,
               "Reduce comes to the number asked for", new.Mesh.CountFacets)
        _print(mesh.near_count(share.Mesh.CountFacets, 0.1 * whole)
               and mesh.near_count(even.Mesh.CountFacets, 2000),
               "... to a Proportion too, and with even faces", (share.Mesh.CountFacets, even.Mesh.CountFacets))
        _print(first.Mesh.CountFacets == before.Mesh.CountFacets == 6000,
               "a Reduce saved before stays as it was", (first.Mesh.CountFacets, before.Mesh.CountFacets))
        near, mesh._to_count = mesh._to_count, lambda m, wanted: real(m.copy(), 3 * wanted)
        try:
            short = reduce(2)
        finally:
            mesh._to_count = near
        _print("2000 were asked for" in short.StepInfo and "asked" not in new.StepInfo
               and "a new Reduce" in before.StepInfo,
               "a number that cannot be reached is said, with why", (short.StepInfo, new.StepInfo, before.StepInfo))
        path = os.path.join(tempfile.mkdtemp(), "count.FCStd")
        names = new.Name, before.Name
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        again = [doc.getObject(n) for n in names]
        for step in again:
            step.touch()
        doc.recompute()
        _print([mesh.near_count(again[0].Mesh.CountFacets, 2000), again[1].Mesh.CountFacets] == [True, 6000],
               "... after saving, opening and working it out again", [o.Mesh.CountFacets for o in again])
    finally:
        mesh._decimated = real
        App.closeDocument(doc.Name)


def check_fill():
    """Erase and Fill, Uniform: about as many faces as the Density asks for, and even ones. A step,
    and an edit of Direct Edit, saved before give what they gave."""
    import json

    from fission180 import mesh_edit_core as edit_core

    doc = App.newDocument("Fill")
    ball = doc.addObject("Mesh::Feature", "Ball")
    ball.Mesh = Mesh.createSphere(20.0, 60)
    points, facets = mesh._arrays(ball.Mesh)
    middles = points[facets].mean(axis=1)
    picked = np.linalg.norm(middles - [20.0, 0.0, 0.0], axis=1) < 6.0
    picks = [App.Vector(*p) for p in middles[picked].tolist()]
    one = 0.5 * np.linalg.norm(np.cross(points[facets[:, 1]] - points[facets[:, 0]],
                                        points[facets[:, 2]] - points[facets[:, 0]]), axis=1)
    asked = one[picked].sum() / core.erase_fill_area(one[~picked].mean(), 0.5)

    def step(old):
        made = mesh.new_step(doc, "MeshEraseFill", ball)
        made.Picks, made.FillType, made.Density = picks, "Uniform", 0.5
        if old:
            made.removeProperty("FillVersion")
        doc.recompute()
        return made

    def direct(old):
        edit = edit_core.make_edit("erase_fill", [tuple(p) for p in picks])
        if old:
            del edit["even"]
        state = edit_core.EditState(*mesh.topology(ball.Mesh))
        edit_core.apply(state, json.loads(edit_core.encode(edit)))
        return len(state.facets)

    rest = int((~picked).sum())
    try:
        new, before = step(False), step(True)
        count = [x.Mesh.CountFacets - rest for x in (new, before)]
        cut = edit_core.patched(points, facets, ~picked, "Uniform", 0.5)
        _print(0.5 * asked < count[0] < 2.0 * asked and mesh.is_closed(new.Mesh)
               and abs(new.Mesh.Volume / before.Mesh.Volume - 1) < 1e-3,
               "Erase and Fill makes about as many faces as asked for", (round(asked), count))
        _print(count[1] == len(cut[1]) - rest and count[1] > 4 * count[0],
               "... and one saved before what it made then", count)
        _print(abs(direct(False) - rest - count[0]) <= 0.1 * count[0]
               and abs(direct(True) - rest - count[1]) <= 0.02 * count[1],
               "the same in Direct Edit", (direct(False) - rest, direct(True) - rest, count))
    finally:
        App.closeDocument(doc.Name)


def check_flaps():
    """Reduce takes off the faces that lie back to back when FreeCAD's decimation leaves some,
    so that a closed body stays one."""

    class Leaves:
        """A mesh whose decimation leaves a flap (as a ring of 4 million triangles did)."""

        def __init__(self, whole):
            self.whole = whole

        def decimate(self, *how):
            self.whole.decimate(*how)
            points, facets = mesh.topology(self.whole)
            a, b = (App.Vector(*points[k]) for k in facets[0][:2])
            tip = a * 1.2
            for corners in ((a, b, tip), (b, a, tip)):  # (Mesh.Mesh(facets) itself would drop them)
                self.whole.addFacet(*corners)

    real, held = mesh._arrays, Leaves(Mesh.createSphere(10.0, 60))
    mesh._arrays = lambda m: real(getattr(m, "whole", m))
    try:
        work = mesh._decimated(held, 2000)
    finally:
        mesh._arrays = real
    work = getattr(work, "whole", work)
    _print(held.whole.hasNonManifolds() and not work.hasNonManifolds() and mesh.is_closed(work)
           and work.CountFacets == held.whole.CountFacets - 2,
           "Reduce: no faces back to back left", (held.whole.CountFacets, work.CountFacets))


def check_cancel():
    doc = App.newDocument("Beside")
    body = doc.addObject("Mesh::Feature", "Ball")
    body.Mesh = _rough()
    whole = body.Mesh.CountFacets
    points, facets = mesh._arrays(body.Mesh)
    middles = points[facets].mean(axis=1)
    kinds = {
        "MeshReduce": {"Tolerance": 0.05}, "MeshRemesh": {}, "MeshSmooth": {"Smoothness": 0.5},
        "MeshShell": {"Thickness": 0.5}, "MeshFaceGroups": {},
        "MeshEraseFill": {"Picks": [App.Vector(*map(float, middles[k])) for k in (10, 11, 12)]},
    }
    slow = dict(mesh.SECONDS_A_MILLION)
    mesh.SECONDS_A_MILLION.update({kind: 1e9 for kind in kinds})
    mesh.PROGRESS = Window
    try:
        for kind, values in kinds.items():
            Window.beside, Window.stop = [], None
            step = mesh.new_step(doc, kind, body)
            for name, value in values.items():
                setattr(step, name, value)
            doc.recompute()
            _print(len(Window.beside) >= 1 and not mesh.problem(step),
                   "%s: its numbers beside the window (%d times)" % (kind, len(Window.beside)),
                   mesh.problem(step))
            Window.stop = ":"  # (every title has one)
            step.touch()
            mesh._cache(step).clear()
            doc.recompute()
            _print("Cancelled" in (mesh.problem(step) or "") and step.Mesh.CountFacets == whole,
                   "%s: Cancel leaves the body as it was" % kind,
                   (mesh.problem(step), step.Mesh.CountFacets))
            Window.stop = None
            doc.removeObject(step.Name)
    finally:
        mesh.PROGRESS, Window.stop = None, None
        mesh.SECONDS_A_MILLION.update(slow)
    App.closeDocument(doc.Name)


def check_ai():
    """The AI's Direct Edit picks faces of a body whose edits are kept in arrays."""
    from fission180.ai.actions import mesh_actions

    doc = App.newDocument("AiEdits")
    body = doc.addObject("Mesh::Feature", "Ball")
    body.Mesh = _rough()
    edits = [
        {"op": "group", "faces": {"box": [-20, -20, 8, 20, 20, 20]}},
        {"op": "move", "direction": "normal", "distance": 1.0, "faces": {"groups": [1]}},
        {"op": "delete", "faces": {"ray": {"from": [0.1, 0.1, 50], "direction": [0, 0, -1]}}},
    ]
    step = mesh.new_step(doc, "MeshDirectEdit", body)
    step.Edits = mesh_actions._direct_edits(body, edits)
    doc.recompute()
    _print(not mesh.problem(step) and step.Mesh.CountFacets == body.Mesh.CountFacets - 1
           and step.Mesh.BoundBox.ZMax > 10.8 and len(set(step.FaceGroups)) == 2,
           "the AI's edits by box, face group and ray",
           (mesh.problem(step), step.Mesh.CountFacets, step.Mesh.BoundBox.ZMax))
    App.closeDocument(doc.Name)


def main():
    from fission180 import memory_back

    for check in (check_redo, check_combine, check_convert, check_scan, check_hardly_round, check_count, check_fill, check_flaps, check_cancel, check_ai):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s ran to its end" % check.__name__, exc)
    import platform

    _print(memory_back.now() == (platform.libc_ver()[0] == "glibc"),
           "freed memory goes back to the computer")
    print("\nmesh work done %d" % _count[0], flush=True)
