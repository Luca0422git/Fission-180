# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets and chamfers OpenCASCADE never comes back from (blend_beside.py). Run by
Fission180Tests/unit/test_blend_beside_freecad.py. Each check prints "blend beside OK|BAD <what>", the last line "blend
beside done <n> checks, <m> bad"."""

import contextlib
import math
import os
import shutil
import tempfile
import time
import zipfile

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("\nblend beside %s %s" % ("OK" if ok else "BAD", what), flush=True)


@contextlib.contextmanager
def short(seconds=2.0):
    """Nobody waits here for as long as a person's size is worth."""
    from fission180 import blend_beside

    blend_beside.PATIENCE[0] = seconds
    try:
        yield
    finally:
        blend_beside.PATIENCE[0] = None


@contextlib.contextmanager
def asked():
    """[how many questions the program beside this one was asked in this block]"""
    from fission180 import tries_outside

    before, count = tries_outside.STATE["asked"], [0]
    yield count
    count[0] = tries_outside.STATE["asked"] - before


def shaft(radius=4.0, turn=1):
    """A turned shaft with two steps, thin end down. `turn` -1: its edges have other numbers."""
    corners = [(0, 0), (radius, 0), (radius, 8), (6, 8), (6, 13), (8, 13), (8, 18), (0, 18), (0, 0)][::turn]
    section = Part.Face(Part.makePolygon([V(x, 0, z) for x, z in corners]))
    turned = section.revolve(V(), V(0, 0, 1), 360)
    return turned if turned.ShapeType == "Solid" else turned.Solids[0]


def end(shape):
    """The number of the rim at the thin end."""
    return next(
        number
        for number, edge in enumerate(shape.Edges, 1)
        if edge.Closed and abs(edge.CenterOfMass.z) < 1e-9 and edge.Curve.TypeId == "Part::GeomCircle"
    )


def boss():
    """A plate with a rounded end and a boss on its front edge, and the four edges round its foot."""
    plate = Part.makeBox(20, 16, 4)
    top = next(e for e in plate.Edges if abs(e.CenterOfMass.x) < 1e-9 and abs(e.CenterOfMass.z - 4) < 1e-9)
    part = plate.makeFillet(2, [top]).fuse(Part.makeCylinder(4, 8, V(10, 0, 0))).removeSplitter().Solids[0]
    places = (V(3, 0, 0), V(20, 0, 2), V(20, 8, 0))
    numbers = [n for n, e in enumerate(part.Edges, 1) if any((e.CenterOfMass - p).Length < 1e-6 for p in places)]
    foot = next(
        n
        for n, e in enumerate(part.Edges, 1)
        if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 4) < 1e-9 and abs(e.Curve.Center.z) < 1e-9
    )
    return part, sorted(numbers + [foot])


def _made(kind, info, names, options):
    from fission180 import blend

    try:
        return "%.2f" % blend.trial(kind, info, names, options).Volume
    except blend.BlendError as exc:
        return str(exc)


def ordinary():
    """What nearly every blend is: nobody is asked."""
    from fission180 import blend

    block = Part.makeBox(40, 30, 20)
    holes = block.cut(Part.makeCylinder(5, 20, V(12, 15, 0))).cut(Part.makeCylinder(3, 20, V(28, 15, 0)))
    part, foot = boss()
    names = ["Edge%d" % n for n in range(1, 13)]
    jobs = [
        ("fillet", block, names, {"radius": 3}),
        ("chamfer", block, names, {"distance": 3}),
        ("chamfer", block, names[:1], {"type": "two", "distance": 2, "distance2": 7}),
        ("fillet", holes, ["Edge%d" % n for n in range(1, len(holes.Edges) + 1) if holes.Edges[n - 1].Closed], {"radius": 2}),
        ("chamfer", part, ["Edge%d" % n for n in foot], {"distance": 2}),
        ("fillet", shaft(), ["Edge%d" % end(shaft())], {"radius": 2}),
    ]
    with asked() as count:
        came = [_made(kind, blend.info_of(shape), names, options) for kind, shape, names, options in jobs]
    _print(all(text.replace(".", "").isdigit() for text in came), "ordinary ones are made: %s" % came)
    _print(count[0] == 0, "and %d questions asked" % count[0])


def dialog_sizes():
    """blend.trial, which all of a dialog and Press Pull go through."""
    from fission180 import blend, tries_outside, value_limits

    rod = shaft()
    info, names = blend.info_of(rod), ["Edge%d" % end(rod)]
    with short():
        with asked() as count:
            whole = _made("fillet", info, names, {"radius": 4})
        _print(whole == "1905.90" and count[0] == 1, "the whole end at the rod's radius: %s, asked %d" % (whole, count[0]))
        with asked() as count:
            again = _made("fillet", info, names, {"radius": 4})
        _print(again == whole and count[0] == 0, "again: asked %d" % count[0])
        before = tries_outside.STATE["too_long"]
        why = _made("fillet", info, names, {"radius": 4.0001})
        _print("too big" in why, "0.0001 mm more: %s" % why)
        _print(tries_outside.STATE["too_long"] > before, "it never came back there")
        with asked() as count:
            _print(_made("fillet", info, names, {"radius": 4.0001}) == why and not count[0], "again: it is known")

        def works(size):
            return blend.trial("fillet", info, names, {"radius": size}) is not None

        limit = value_limits.Limiter().find("rod", works, 4.0001, 1.0)
        _print(limit is not None and 3.9 < limit <= 4.0, "the largest that fits: %s" % limit)
        part, foot = boss()
        info, names = blend.info_of(part), ["Edge%d" % n for n in foot]
        why = _made("chamfer", info, names, {"distance": 6})
        _print("too big" in why, "a bevel far past the faces: %s" % why)


def _changed_elsewhere():
    from fission180 import blend

    rod = shaft()
    other = rod.cut(Part.makeBox(4, 20, 2, V(6.5, -10, 16))).Solids[0]
    with short(), asked() as count:
        made = _made("fillet", blend.info_of(other), ["Edge%d" % end(other)], {"radius": 4})
    _print(made.replace(".", "").isdigit() and count[0] == 0, "another change on the part: %s, asked %d" % (made, count[0]))


def ai_search():
    """The AI's "largest that fits" of a red step (ai/out_of_date.py): its sizes close in on the limit from both sides."""
    from fission180 import tries_outside
    from fission180.ai import out_of_date

    rod = shaft()
    block = Part.makeBox(40, 30, 10)
    for kind in ("fillet", "chamfer"):
        before = tries_outside.STATE["too_long"]
        found = out_of_date._search(kind, rod, [rod.Edges[end(rod) - 1]], 4.5)
        lost = tries_outside.STATE["too_long"] - before
        _print(found == 3.9 and lost == 1, "the AI's largest %s on the rod: %s, %d never came back" % (kind, found, lost))
        with asked() as count:
            found = out_of_date._search(kind, block, block.Edges[:1], 12.0)
        _print(found == 11.0 and count[0] == 0, "and one of 12 on a block: %s, asked %d" % (found, count[0]))


def alone():
    """On a headset there is no program beside this one: made as before there was one."""
    from fission180 import blend, blend_beside, tries_outside

    rod = shaft(5.0)
    info, names = blend.info_of(rod), ["Edge%d" % end(rod)]
    tries_outside.close()
    tries_outside.FORCE[0] = False
    try:
        _print(not blend_beside.harmless("fillet", rod, [(end(rod), 5.0, 5.0)]), "a size it does not vouch for")
        made = _made("fillet", info, names, {"radius": 5})
        _print(made.replace(".", "").isdigit(), "without a program beside this one: %s" % made)
    finally:
        tries_outside.FORCE[0] = None


def _design(name, radius=4.0):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("PartDesign::Feature", "Rod")
    base.Shape = shaft(radius)
    body.Tip = base
    return doc, body, base


def _recompute(doc):
    """As in a program with a window: FreeCAD tells the observers beforehand."""
    from fission180 import blend_beside

    blend_beside._watch["observer"].slotBeforeRecomputeDocument(doc)
    doc.recompute()


def steps():
    """FreeCAD's own step: from a parameter, a formula, an earlier step."""
    from fission180 import blend_beside, failed_steps, picks

    picks.install()
    doc, body, base = _design("Steps")
    doc.UndoMode = 1
    numbers = doc.addObject("App::VarSet", "Numbers")
    numbers.addProperty("App::PropertyLength", "round")
    numbers.round = 2
    step = body.newObject("PartDesign::Fillet", "Fillet")
    step.Label = "Thin end"
    step.Base = (base, ["Edge%d" % end(base.Shape)])
    step.setExpression("Radius", "Numbers.round")
    after = body.newObject("PartDesign::Fillet", "After")
    try:
        with short():
            _recompute(doc)
            top = next(
                "Edge%d" % n
                for n, e in enumerate(step.Shape.Edges, 1)
                if e.Closed and abs(e.CenterOfMass.z - 18) < 1e-9
            )
            after.Base, after.Radius = (step, [top]), 1
            with asked() as count:
                _recompute(doc)
            small = step.Shape.Volume
            _print(step.isValid() and after.isValid() and count[0] == 0, "a small one: made, asked %d" % count[0])
            for way, change in (
                ("a formula", lambda: setattr(numbers, "round", 4.0001)),
                ("an earlier step", lambda: (setattr(numbers, "round", 4), setattr(base, "Shape", shaft(3.9999)))),
            ):
                kept = step.Base, step.ExpressionEngine, step.Label
                doc.openTransaction(way)
                change()
                began = time.monotonic()
                _recompute(doc)
                took = time.monotonic() - began
                doc.commitTransaction()
                why = failed_steps.why(step)
                _print("Invalid" in step.State and "never finishes" in why, "%s: %s (%.1f s)" % (way, why, took))
                _print((step.Base, step.ExpressionEngine, step.Label) == kept, "it keeps what it was made with")
                _print(body.Group == [base, step, after] and after.BaseFeature == step, "and its place")
                with asked() as count:
                    _recompute(doc)
                _print("Invalid" in step.State and count[0] == 0, "computed again: known, asked %d" % count[0])
                doc.undo()
                _recompute(doc)
                right = step.isValid() and after.isValid() and abs(step.Shape.Volume - small) < 1e-6
                _print(right, "one Undo: right again (%s)" % step.State)
                _print("never finishes" not in failed_steps.why(step), "and nothing is said of it")
            numbers.round = 4.0001
            _recompute(doc)
            numbers.round = 3
            _recompute(doc)
            _print(step.isValid() and after.isValid(), "and it works again once it is smaller")
            numbers.round = 4.0001
            steps_back = doc.UndoCount
            _recompute(doc)
            _print("Invalid" in step.State and doc.UndoCount == steps_back, "in error: no step of Undo of its own")
            numbers.round, base.Shape = 2, shaft(turn=-1)
            _recompute(doc)
            right = step.isValid() and abs(step.Shape.Volume - small) < 1e-6 and step.Base[1] != kept[0][1]
            _print(right, "it finds its edge again where that has another number: %s" % (step.Base[1],))
            numbers.round = 4
            _recompute(doc)
            _print(step.isValid() and after.isValid(), "a size that comes back is made")
            _print(not blend_beside._watch["observer"].held, "nothing is held")
    finally:
        App.closeDocument(doc.Name)


def behind():
    """Two fillets on a step that is computed only because of the rod before it: both are looked at on what it becomes."""
    from fission180 import blend_beside, failed_steps

    doc, body, base = _design("Behind")
    try:
        body = doc.addObject("PartDesign::Body", "Copy")
        between = body.newObject("PartDesign::FeatureBase", "Between")
        between.BaseFeature = base
        _recompute(doc)
        both = [body.newObject("PartDesign::Fillet", name) for name in ("One", "Other")]
        for step in both:
            step.Base, step.Radius = (between, ["Edge%d" % end(between.Shape)]), 4.0001
        with short():
            _recompute(doc)
            why = [failed_steps.why(step) for step in both]
            _print(all("never finishes" in text for text in why), "two on one step: %s" % why)
            base.Shape = shaft(5.0)
            _recompute(doc)
            _print(all(step.isValid() for step in both), "a thicker rod: %s" % [failed_steps.why(step) for step in both])
            base.Shape = shaft()
            _recompute(doc)
            _print(all("Invalid" in step.State for step in both), "and back: %s" % [step.State for step in both])
        _print(not blend_beside._watch["observer"].held, "nothing is held")
    finally:
        App.closeDocument(doc.Name)


def after_red():
    """A step before it is in error, so FreeCAD does not come to it when it gets a good size: it is made all the same."""
    from fission180 import failed_steps, timeline_ops
    from fission180.ai import headless

    headless.HeadlessHost()  # (its watch computes what comes after a step in error)
    doc, body, base = _design("Red")
    doc.UndoMode = 1
    try:
        earlier = body.newObject("PartDesign::Chamfer", "Earlier")
        top = next(n for n, e in enumerate(base.Shape.Edges, 1) if e.Closed and abs(e.CenterOfMass.z - 18) < 1e-9)
        earlier.Base, earlier.Size = (base, ["Edge%d" % top]), 1
        body.Tip = earlier
        doc.recompute()
        step = body.newObject("PartDesign::Fillet", "Fillet")
        step.Base, step.Radius = (earlier, ["Edge%d" % end(earlier.Shape)]), 1
        body.Tip = step
        doc.recompute()
        timeline_ops.settle(doc)
        with short():
            for obj, prop, value, red in (
                (earlier, "Size", 45, [True, False]),
                (step, "Radius", 4.0001, [True, True]),
                (step, "Radius", 2, [True, False]),
                (earlier, "Size", 1, [False, False]),
            ):
                doc.openTransaction("Change")
                setattr(obj, prop, value)
                timeline_ops.recompute(doc)
                doc.commitTransaction()
                now = [not one.isValid() for one in (earlier, step)]
                _print(now == red, "%s %s: in error %s (%s)" % (obj.Label, value, now, failed_steps.why(step)))
    finally:
        App.closeDocument(doc.Name)


def rolled(shape, by):
    """The same solid with its faces, and so its edges, in another order."""
    return Part.Solid(Part.Shell(shape.Faces[by:] + shape.Faces[:by]))


def renumbered():
    """Its edge gets another number in the very recompute that does not compute it, and then again another."""
    from fission180 import picks

    doc, body, base = _design("Renumbered")
    keeper, noted = picks._keeper["observer"], []

    def recomputed(of, **how):
        noted.append(len(step.Base[1]))
        return type(keeper).recomputed(keeper, of, **how)

    try:
        step = body.newObject("PartDesign::Fillet", "Fillet")
        step.Base, step.Radius = (base, ["Edge%d" % end(base.Shape)]), 3
        _recompute(doc)
        volume, rod = step.Shape.Volume, base.Shape
        keeper.recomputed = recomputed
        with short():
            for by, radius in ((2, 4.0001), (5, 4.0001), (0, 3), (3, 3)):
                base.Shape, step.Radius = rolled(rod, by), radius
                _recompute(doc)
                there = "Edge%d" % end(base.Shape)
                _print(list(step.Base[1]) == [there], "%s mm, its edge is %s now: %s" % (radius, there, step.Base[1]))
                if radius == 3:
                    _print(step.isValid() and abs(step.Shape.Volume - volume) < 1e-6, "made as before")
                else:
                    _print("Invalid" in step.State, "in error")
        _print(noted == [1] * 4, "it has its edge whenever a recompute is noted: %s" % noted)
    finally:
        vars(keeper).pop("recomputed", None)
        App.closeDocument(doc.Name)


def stopped():
    """A person stops a recompute after the step that is not to be computed: its edge is still noted, and found again
    where that has another number."""
    from fission180 import in_pieces, in_pieces_ui
    from Fission180Tests.headless.operation_pieces_check import Job

    doc, body, base = _design("Stopped")
    kept = in_pieces_ui._can, in_pieces_ui._window, in_pieces.PIECE_S, in_pieces.FEWEST
    try:
        step = body.newObject("PartDesign::Fillet", "Fillet")
        step.Base, step.Radius = (base, ["Edge%d" % end(base.Shape)]), 3
        other = doc.addObject("PartDesign::Body", "Other")
        for number in range(8):
            box = other.newObject("PartDesign::AdditiveBox", "Box%d" % number)
            box.Length = 10 + number
        _recompute(doc)
        volume = step.Shape.Volume
        in_pieces_ui._can = lambda _doc: not in_pieces.going()  # (as with a window)
        in_pieces_ui._window, in_pieces.PIECE_S, in_pieces.FEWEST = Job, 0.0, 3
        Job.made = Job.runs = Job.asked_for = 0
        for obj in doc.Objects:
            obj.touch()
        rod = base.Shape
        base.Shape, step.Radius = rolled(rod, 2), 4.0001
        there = "Edge%d" % end(base.Shape)
        order = in_pieces.many(doc)
        Job.end_at, Job.end_asked, Job.at = (1, order.index(step.Name) + 2), None, []
        with short():
            in_pieces_ui.recompute(doc, "Working")
        waits = in_pieces.waiting(doc)
        _print(in_pieces.stopped(doc) and "Box7" in waits, "stopped after it: %s wait" % waits)
        found = "Invalid" in step.State and list(step.Base[1]) == [there]
        _print(found, "it is in error and its edge is %s now: %s" % (there, step.Base[1]))
        in_pieces_ui._can = lambda _doc: False
        for words, shape in (("3 mm", base.Shape), ("and with other numbers", rolled(rod, 5))):
            base.Shape, step.Radius = shape, 3
            _recompute(doc)
            right = step.isValid() and abs(step.Shape.Volume - volume) < 1e-6
            _print(right and list(step.Base[1]) == ["Edge%d" % end(shape)], "%s: %s" % (words, step.Base[1]))
    finally:
        in_pieces_ui._can, in_pieces_ui._window, in_pieces.PIECE_S, in_pieces.FEWEST = kept
        App.closeDocument(doc.Name)


class _Looks:
    """What another observer sees of `step` whenever something else is computed, and in a save it makes then."""

    def __init__(self, step, path):
        self.step, self.path, self.seen, self.saved = step, path, [], []

    def slotRecomputedObject(self, obj):
        if obj is not self.step and obj.Document is self.step.Document:
            obj.Document.saveCopy(self.path)
            with zipfile.ZipFile(self.path) as file:
                text = file.read("Document.xml").decode()
            self.saved.append('<LinkSub value="%s" count="1">' % self.step.Base[0].Name in text)
            self.seen.append(len(self.step.Base[1]))


def seen():
    """Nothing is saved without its edges, and nothing is left without them."""
    from fission180 import blend_beside, timeline_ops

    doc, body, base = _design("Seen")
    path = os.path.join(tempfile.mkdtemp(), "copy.FCStd")
    looks = None
    try:
        step = body.newObject("PartDesign::Fillet", "Fillet")
        step.Base, step.Radius = (base, ["Edge%d" % end(base.Shape)]), 4.0001
        other = doc.addObject("PartDesign::Body", "Other").newObject("PartDesign::AdditiveBox", "Box")
        with short():
            _recompute(doc)
            for obj in doc.Objects:
                obj.touch()
            looks = _Looks(step, path)
            App.addDocumentObserver(looks)
            _recompute(doc)
            _print(0 in looks.seen, "held back while others are computed: %s" % looks.seen)
            _print(looks.saved and all(looks.saved), "a copy saved meanwhile has its edge: %s" % looks.saved)
            _print("Invalid" in step.State and len(step.Base[1]) == 1, "and so has the step then")
            App.removeDocumentObserver(looks)
            looks = None
            _print(other.isValid(), "the others are made")
            timeline_ops._computed_again(base)  # (it alone)
            _print(len(step.Base[1]) == 1, "what it stands on computed by itself: the step has its edge")
            watch, unnoticed, times = blend_beside._watch["observer"], blend_beside._unnoticed, [0]

            @contextlib.contextmanager
            def broken():
                times[0] += 1
                with unnoticed():
                    yield
                if times[0] == 1:
                    raise RuntimeError("made up")

            blend_beside._unnoticed = broken
            try:
                base.touch()
                _recompute(doc)
            finally:
                blend_beside._unnoticed = unnoticed
            right = times[0] == 2 and len(step.Base[1]) == 1 and not watch.held
            _print(right, "an error once it is held back: it has its edge (%d)" % times[0])
    finally:
        if looks is not None:
            App.removeDocumentObserver(looks)
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
        App.closeDocument(doc.Name)


def angles():
    """Distance and Angle, and a flipped one: only the step itself can say."""
    from fission180 import blend_beside

    doc, body, base = _design("Angles")
    try:
        step = body.newObject("PartDesign::Chamfer", "Chamfer")
        step.Base = (base, ["Edge%d" % end(base.Shape)])
        step.ChamferType, step.Size, step.Angle = "Distance and Angle", 1, 45
        with short():
            with asked() as count:
                _recompute(doc)
            _print(step.isValid() and not count[0], "1 mm at 45 degrees: asked %d" % count[0])
            step.Size = 3.9
            with asked() as count:
                _recompute(doc)
            _print(step.isValid() and count[0] == 1, "3.9 mm: %s, asked %d" % (step.State, count[0]))
            volume = step.Shape.Volume
            step.ChamferType, step.Size, step.Size2, step.FlipDirection = "Two distances", 3.9, 2, True
            with asked() as count:
                _recompute(doc)
            _print(step.isValid() and count[0] == 1, "3.9 and 2 mm flipped: %s, asked %d" % (step.State, count[0]))
            _print(abs(step.Shape.Volume - volume) > 1, "another shape")
        _print(not blend_beside._watch["observer"].held, "nothing is held")
    finally:
        App.closeDocument(doc.Name)


def by_itself():
    """A step computed by itself (timeline_ops._computed_again), of which nobody is told beforehand."""
    from fission180 import failed_steps, timeline_ops

    doc, body, base = _design("Single")
    try:
        step = body.newObject("PartDesign::Fillet", "Fillet")
        step.Base, step.Radius = (base, ["Edge%d" % end(base.Shape)]), 4.0001
        with short():
            _print(not timeline_ops._computed_again(step), "a step computed by itself: %s" % failed_steps.why(step))
            _print(step.Base[1] == ("Edge%d" % end(base.Shape),) or list(step.Base[1]) == ["Edge%d" % end(base.Shape)], "it keeps its edge")
            step.Radius = 1
            _print(timeline_ops._computed_again(step) and "never finishes" not in failed_steps.why(step), "1 mm: made")
    finally:
        App.closeDocument(doc.Name)


def own_step():
    """Fission 180's own step (fillet_sets) at a recompute."""
    from fission180 import blend, fillet_sets

    rod = shaft(3.5)
    with short():
        for size, fits in ((2.0, True), (3.5, True), (3.5001, False)):
            spec = {"kind": "fillet", "sets": [{"radius": size, "count": 1}]}
            try:
                fillet_sets.compute(rod, spec, ["Edge%d" % end(rod)], [], [], [])
                _print(fits, "%s mm: made" % size)
            except blend.BlendError as exc:
                _print(not fits, "%s mm: %s" % (size, exc))


def surfaces():
    """SURFACE > Fillet, and rounds that a pulled or deleted face gets again."""
    from fission180 import blend_beside, fillet_sets, surfmod

    can = Part.makeCylinder(3, 20)
    can = Part.Shell([face for face in can.Faces if face.CenterOfMass.z > 5])
    rim = next(n for n, e in enumerate(can.Edges, 1) if abs(e.CenterOfMass.z - 20) < 1e-6 and e.Closed)
    with short():
        for size, questions in ((1, 0), (3, 1)):
            with asked() as count:
                made = surfmod.blend_shape(can, ["Edge%d" % rim], "surface_fillet", {"radius": size})
            # (Pappus: the middle of the quarter circle)
            want = math.pi * (3 - size) ** 2 + 6 * math.pi * (20 - size)
            want += math.pi**2 * size * (3 - size) + 2 * math.pi * size**2
            _print(abs(made.Area - want) < 1e-3, "an open can, %d mm: %.3f of %.3f" % (size, made.Area, want))
            _print(count[0] == questions, "asked %d" % count[0])
        rod = shaft(2.5)
        edge = rod.Edges[end(rod) - 1]
        _print(abs(blend_beside.round_edges(rod, [edge], 1).Volume - rod.makeFillet(1, [edge]).Volume) < 1e-9, "a round again")
        try:
            blend_beside.round_edges(rod, [edge], 2.5001)
            _print(False, "2.5001 mm: made")
        except fillet_sets.KernelError as exc:
            _print("never" in str(exc), "2.5001 mm: %s" % exc)


def waiting():
    """In a dialog: one question for all of a size, and nothing stands still."""
    from fission180 import blend, blend_beside, fillet_sets, tries_outside

    rod = shaft(4.5)
    name = "Edge%d" % end(rod)
    info = blend.info_of(rod)

    def at(size):
        spec = {"sets": [{"radius": size}]}
        rest = [spec, [[name]], [], [], [], True]
        whole = lambda: blend_beside.question("fillet", rod, None, *rest)
        with tries_outside.no_wait(whole) as waits:
            try:
                fillet_sets.check_blend("fillet", info, None, *rest)
                return "fits", waits
            except blend.BlendError as exc:
                return str(exc), waits
        return "waits", waits

    again = tries_outside.STATE["again"]
    with short(), asked() as count:
        _print(at(2.0)[0] == "fits", "2 mm: at once")
        for size, wanted in ((4.5, "fits"), (4.5001, "too big")):
            first, waits = at(size)
            _print(first == "waits" and len(waits) == 1, "%s mm: %s" % (size, first))
            key, question = waits[-1]
            until = time.monotonic() + 600  # (against a hang of the check itself)
            while question.answer() is None and time.monotonic() < until:
                time.sleep(0.01)  # (the pace of looking, as the dialog's)
            _print(blend_beside.heard(key, question.answer()), "it is heard")
            then, waits = at(size)
            _print(wanted in then and not waits, "then: %s" % then)
    # (what never ended is asked once more without it: another way may do)
    again = tries_outside.STATE["again"] - again
    _print(count[0] - again == 2, "%d questions for the two, %d more" % (count[0] - again, again))


def threaded():
    """A part with a modeled thread, whose steps are only in this program: the one beside gives the same answers. (It
    called every size on the rim of a tapped hole too big, and the search for one that fits went on for minutes.)"""
    from fission180 import blend, blend_beside, fillet_core, fillet_robust, fillet_sets, tries_outside
    from Fission180Tests.headless import fillet_thread_cuts_check as cuts

    def forget():
        for known in (tries_outside._FATE, blend_beside._TOLD, fillet_sets._RESULTS, fillet_sets._FAILED):
            known.clear()
        for name in ("fails", "memo", "suspects", "tables", "clean", "passed", "corners", "refined"):
            fillet_robust._STATE[name].clear()

    done = []

    def compared(name, body, kind, size, refs, *_more):
        base, case = body.Tip, name[0] + kind
        if "M5" in name or done.count(case) >= 2:
            return
        also = () if case in done else (20.0,)
        done.append(case)
        shape, info = base.Shape, blend.info_of(base.Shape)
        for size in (size,) + also:
            row, spec = fillet_core.new_set(kind), fillet_core.default_spec(kind)
            row["count"], row["radius" if kind == "fillet" else "distance"] = len(refs), size
            spec["sets"] = [row]
            how = [spec, [list(refs)], [], [], [], True]

            def here():
                try:
                    fillet_sets.check_blend(kind, info, base, *how)
                    return True, ""
                except blend.BlendError as exc:
                    return False, str(exc)

            forget()
            key, wanted = blend_beside.question(kind, shape, base, *how)
            question = tries_outside.ask(*wanted)
            while question.answer() is None:
                time.sleep(0.005)
            there = question.answer()
            with asked() as count:
                blend_beside.heard(key, there)
                again = here()
            forget()
            real, blend_beside.harmless = blend_beside.harmless, lambda *args: True
            try:
                mine = here()
            finally:
                blend_beside.harmless = real
            ok = (there.fits, there.why) == mine == again and not count[0]
            words = "there %s, here %s, asked %d more" % ((there.fits, there.why[:40]), (mine[0], mine[1][:40]), count[0])
            _print(ok, "%s: %s %g: %s" % (name.split(":")[0], kind, size, words))

    silent = lambda *args, **more: None
    kept = cuts._blend, cuts._after_refusal, cuts._print, cuts._points
    cuts._blend, cuts._after_refusal, cuts._print, cuts._points = compared, silent, silent, lambda *args, **more: []
    try:
        # (the bracket with two threads and the patterned holes take minutes: the same there as here on 2026-12-31)
        cuts.case_tapped_rim()
        cuts.case_rod()
    finally:
        cuts._blend, cuts._after_refusal, cuts._print, cuts._points = kept

    # a thread, a chamfer after it, and then the other end
    doc, body = cuts._rod()

    def rim(z):
        """The edges of the rod's end there (a face picked is never carried to the part under a thread)."""
        boxes = [edge.BoundBox for edge in body.Tip.Shape.Edges]
        return ["Edge%d" % n for n, box in enumerate(boxes, 1) if max(abs(box.ZMin - z), abs(box.ZMax - z)) < 1e-6]

    compared("T", body, "chamfer", 1.0, rim(30))
    blend.make_best(body, body.Tip, rim(30), "chamfer", dict(blend.default_options("chamfer"), distance=1.0))
    doc.recompute()
    compared("T, its other end", body, "fillet", 0.5, rim(0))
    # the same as a dialog does it, in a design just opened: the chamfer in between has to be tried itself first
    base, shape = body.Tip, body.Tip.Shape
    row, spec = fillet_core.new_set("fillet"), fillet_core.default_spec("fillet")
    row["count"], row["radius"], spec["sets"] = len(rim(0)), 0.5, [row]
    how = [spec, [rim(0)], [], [], [], True]
    forget()
    for name in ("between", "told", "twins", "ungrooved"):
        fillet_robust._STATE[name].clear()
    real, blend_beside.harmless = blend_beside.harmless, lambda *args: False
    waits, said = 0, None
    try:
        while said is None and waits < 20:
            with tries_outside.no_wait(lambda: blend_beside.question("fillet", shape, base, *how)) as asked_for:
                try:
                    fillet_sets.check_blend("fillet", blend.info_of(shape), base, *how)
                    said = "built"
                except blend.BlendError as exc:
                    said = str(exc)
            if asked_for:
                said, waits = None, waits + 1
                key, question = asked_for[-1]
                while question.answer() is None:
                    time.sleep(0.005)
                blend_beside.heard(key, question.answer())
    finally:
        blend_beside.harmless = real
    _print(said == "built" and waits < 5, "a chamfer between them that has to be tried too: %s after %d waits" % (said, waits))
    App.closeDocument(doc.Name)

    # it was not told of a thread the blend does come near: nobody can say, never "too big"
    doc, body = cuts._design("NotTold", Part.makeBox(30, 30, 16))
    cuts._tapped(body, cuts._face(body.Tip.Shape, lambda f: cuts._flat(f, "z", 16)), V(15, 15, 16), size="8", designation="M8x1.25", depth=12.0)
    base, shape = body.Tip, body.Tip.Shape
    circle = max((e.Length, n) for n, e in enumerate(shape.Edges, 1) if e.BoundBox.ZMin > 16 - 1e-6 and 5 < e.BoundBox.XMin and e.BoundBox.XMax < 25)[1]
    forget()
    real, blend_beside._largest = blend_beside._largest, lambda spec: -100.0
    fillet_robust._STATE["told"].clear()
    try:
        key, wanted = blend_beside.question("fillet", shape, base, spec, [["Edge%d" % circle]], [], [], [], True)
    finally:
        blend_beside._largest = real
    question = tries_outside.ask(*wanted)
    while question.answer() is None:
        time.sleep(0.005)
    ok = question.answer().fits is None and not blend_beside.heard(key, question.answer())
    _print(ok, "not told of a thread it comes near: %s" % (question.answer(),))
    App.closeDocument(doc.Name)


def main():
    from fission180 import tries_outside

    assert math.isclose(shaft().Volume, Part.makeCylinder(4, 8).Volume + math.pi * 5 * (36 + 64), rel_tol=1e-9)
    if tries_outside.warm() is None:
        _print(False, "no command-line FreeCAD found beside this one")
    else:
        for check in (ordinary, dialog_sizes, _changed_elsewhere, waiting, steps, behind, after_red, renumbered, stopped, seen, angles, by_itself, own_step, surfaces, threaded, ai_search, alone):
            try:
                check()
            except Exception as exc:
                import traceback

                traceback.print_exc()
                _print(False, "%s stopped: %s" % (check.__name__, exc))
    tries_outside.close()
    print("\nblend beside done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
