# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Combine uses its tool bodies as they stand at its place in the timeline, and its booleans
are checked (AI report 2026-12-20, issues 3b, 8, 10 and 11). In real FreeCAD without a window;
run by Fission180Tests/unit/test_combine_follow_freecad.py. Prints "combine follow BAD <what>"
for every failed check and "combine follow done <n>" at the end.

- follow: Seed (0..20) joined with Stack (A: 10..30, B: 30..40), tools kept. Deleting B (a
  step of the tool body, not the body) makes the Combine use A; it kept a frozen copy of B
  and dropped Stack from its tools before. A step moved before the Combine in the timeline
  is used; one added after it is not (Fusion). A tool frozen the old way and picked again
  replaces its frozen copy (they were unioned: the volume grew). Deleting the whole body
  keeps its shape.
- booleans: a 10 mm cube and six copies moved +-0.2 mm, joined and cut through the Combine;
  then OpenCASCADE made to answer wrongly (two copies left out of the join; a cut that adds
  material and falls into 128 pieces): the Combine tries again and gets it right, or refuses
  with a plain reason when every way is wrong.
- judge: answers wrong only inside the others' box (a join that left out the middle body, a
  cut that skipped one hole or did nothing, an intersect of the right volume elsewhere) are
  found by points just inside each body; the right answers pass.
- tool deleted: the timeline's and the browser's Delete of a tool body, or of the component it is in, leave
  the cut as it was, where it was; Undo gives the Combine its tool back.
- marker: rolled to before the Combine, a step added to the tool body goes in before it.
- worked out ahead: what the dialog has worked out in pieces before the step is computed is what the step would give,
  names of faces and edges and the words of a refusal too, and the bodies are not combined a second time; a body that
  changed in between, or a shape kept of a deleted one, is combined anew (2026-12-30).
"""

import os

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("combine follow %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (case_follow, case_tool_deleted, case_marker, case_booleans, case_wrong_answers, case_judge, case_worked_out_ahead):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("combine follow done %d" % _count[0], flush=True)


def _box(body, name, x0, x1, y0=0.0, w=10.0, h=10.0, z0=0.0):
    box = body.newObject("PartDesign::AdditiveBox", name)
    box.Length, box.Width, box.Height = x1 - x0, w, h
    box.Placement = App.Placement(App.Vector(x0, y0, z0), App.Rotation())
    body.Tip = box
    return box


def _near(a, b, tol=1e-3):
    return abs(a - b) <= tol


def case_follow():
    from fission180 import bodies, combine, delete, timeline_ops

    doc = App.newDocument("CombineFollow")
    seed = bodies.new_body(doc, "Seed")
    _box(seed, "S1", 0, 20)
    stack = bodies.new_body(doc, "Stack")
    _box(stack, "A", 10, 30)
    _box(stack, "B", 30, 40)
    doc.recompute()
    f = combine.build({"target": seed, "tools": [stack], "keep_tools": True})
    timeline_ops.recompute(doc)
    _print(_near(seed.Shape.Volume, 4000), "join: %.3f (4000)" % seed.Shape.Volume)

    timeline_ops.delete(doc, ["B"])
    tools = [t.Name for t in f.Tools]
    _print(tools == ["A"], "a tool step deleted: the Combine uses the step before: %s" % tools)
    _print(combine.frozen_count(f) == 0, "nothing frozen: %d" % combine.frozen_count(f))
    _print(_near(seed.Shape.Volume, 3000), "volume %.3f (3000)" % seed.Shape.Volume)

    # a step added to Stack, then moved before the Combine: the Combine takes it
    _box(stack, "C", 30, 40)
    timeline_ops.recompute(doc)
    _print(_near(seed.Shape.Volume, 3000), "C after the Combine: %.3f (3000)" % seed.Shape.Volume)
    timeline_ops.move(doc, "C", timeline_ops.timeline(doc).names().index(f.Name))
    tools = [t.Name for t in f.Tools]
    _print(tools == ["C"], "C moved before the Combine: it uses C: %s" % tools)
    _print(_near(seed.Shape.Volume, 4000), "volume %.3f (4000)" % seed.Shape.Volume)
    _box(stack, "D", 40, 50)
    timeline_ops.recompute(doc)
    tools = [t.Name for t in f.Tools]
    _print(
        tools == ["C"] and _near(seed.Shape.Volume, 4000),
        "D added after the Combine changes nothing (Fusion): %s %.3f" % (tools, seed.Shape.Volume),
    )

    # frozen the old way (Stack as it stands at D, 10..50; the link dropped), then Stack
    # picked again: its frozen copy goes (unioned with it, the volume grew to 5000)
    f.Tools = [doc.getObject("D")]
    combine.freeze_tools(f, {"D"}, reroute=False)
    timeline_ops.recompute(doc)
    options = combine.read(f)
    options["tools"] = [stack]
    combine.build(options, f)
    timeline_ops.recompute(doc)
    _print(
        combine.frozen_count(f) == 0 and [t.Name for t in f.Tools] == ["C"],
        "Stack picked again replaces its frozen copy: frozen %d, tools %s"
        % (combine.frozen_count(f), [t.Name for t in f.Tools]),
    )
    _print(_near(seed.Shape.Volume, 4000), "volume %.3f (4000)" % seed.Shape.Volume)

    name = stack.Name
    delete.delete_bodies(doc, [stack])
    timeline_ops.recompute(doc)
    _print(
        combine.frozen_count(f) == 1 and list(f.FrozenBodies) == [name],
        "Stack deleted: kept as its shape: %d %s" % (combine.frozen_count(f), list(f.FrozenBodies)),
    )
    _print(_near(seed.Shape.Volume, 4000), "volume %.3f (4000)" % seed.Shape.Volume)
    _print(list(f.ToolBodies) == [], "no tool body by its name: %s" % list(f.ToolBodies))
    App.closeDocument(doc.Name)


def case_tool_deleted():
    """(Without a window, where nothing watches for a delete, the Combine lost its tools, and the cut was gone; with
    one, the tool was kept as its last step alone, out of its body: where that stands without it. 2026-12-29)"""
    from fission180 import combine, components, timeline_ops, undo_fast

    for whole, watched in ((False, False), (True, False), (False, True), (True, True)):
        doc = App.newDocument("ToolDeleted")
        doc.UndoMode = 1
        undo_fast.install()
        holder, other = (components.new_component(doc, name) for name in ("Holder", "Other"))
        tool, plate = components.new_body_in(doc, holder, "Tool"), components.new_body_in(doc, other, "Plate")
        _box(tool, "First", 0, 10, h=5.0)
        _box(tool, "Second", 10, 20, h=5.0)
        holder.Placement.Base = App.Vector(20, 0, 0)
        tool.Placement.Base = App.Vector(0, 2, 0)
        _box(plate, "Block", 0, 60)
        timeline_ops.recompute(doc)
        f = combine.build({"target": plate, "tools": [tool], "operation": "cut", "keep_tools": True})
        timeline_ops.recompute(doc)
        said = "%s deleted%s" % ("the tool's component" if whole else "the tool body", ", watched" if watched else "")

        def looks():
            centre = plate.Shape.CenterOfGravity
            return [round(v, 6) for v in (plate.Shape.Volume, centre.x, centre.y, centre.z)]

        want = looks()
        _print(_near(want[0], 6000 - 20 * 8 * 5), "%s: cut before it: %s" % (said, want))

        class Watch:
            """As the window's (bodies_gui.freeze_for)."""

            def slotDeletedObject(self, obj):
                if not doc.Transacting:
                    for user in list(obj.InList):
                        if combine.is_combine(user) and obj in list(user.Tools):
                            combine.freeze_tools(user, {obj.Name})

        watch = Watch()
        if watched:
            App.addDocumentObserver(watch)
        name = tool.Name
        try:
            if whole:
                components.remove(doc, holder)
            else:
                timeline_ops.delete_bodies(doc, [name])
        finally:
            if watched:
                App.removeDocumentObserver(watch)
        _print(doc.getObject(name) is None and f.isValid(), "%s: the Combine is not in error: %s" % (said, f.State))
        _print(looks() == want, "%s: the cut is as it was: %s, %s" % (said, looks(), want))
        _print(list(f.Tools) == [] and combine.frozen_count(f) == 1, "%s: one shape kept: %d" % (said, combine.frozen_count(f)))
        for go, tools, frozen in ((doc.undo, 1, 0), (doc.redo, 0, 1), (doc.undo, 1, 0)):
            go()
            if not undo_fast.settle_without_rebuild(doc):
                timeline_ops.recompute(doc)
            _print(
                (len(f.Tools), combine.frozen_count(f)) == (tools, frozen) and looks() == want and f.isValid(),
                "%s, %s: %s %d %s" % (said, go.__name__, [o.Name for o in f.Tools], combine.frozen_count(f), looks()),
            )
        doc.getObject("Second").Length = 20
        timeline_ops.recompute(doc)
        _print(_near(plate.Shape.Volume, 6000 - 30 * 8 * 5), "%s, undone: the cut follows its tool: %.3f" % (said, plate.Shape.Volume))
        App.closeDocument(doc.Name)


def case_marker():
    """The marker rolled to before the Combine, a step added to the tool body (the AI's
    tools): it goes in at the marker, before the Combine, which takes it (it went in after
    the Combine, by its creation order: built, yet shown after the marker)."""
    from fission180 import timeline_ops
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            _print(False, "%s: %s" % (tool, answer["text"][:300]))

    call("new_design", {})
    box = {"kind": "box", "plane": "XY", "width": 10, "height": 10}
    call("primitive", dict(box, length=20))
    call("primitive", dict(box, x=10, length=20, operation="new_body"))
    call("combine", {"target": "Primitive1", "tools": ["Primitive2"], "keep_tools": True})
    call("roll_timeline", {"before": "Combine"})
    call("primitive", dict(box, x=30, length=10, operation="join"))
    doc = App.ActiveDocument
    order = timeline_ops.step_order(doc)
    _print(
        order.index("Primitive3") < order.index("Combine"),
        "a step added with the marker before the Combine goes in before it: %s" % order,
    )
    call("roll_timeline", {"to": "end"})
    seed = doc.getObject("Primitive1").getParentGeoFeatureGroup()
    _print(
        _near(seed.Shape.Volume, 4000),
        "the Combine takes it: %.3f (4000)" % seed.Shape.Volume,
    )
    App.closeDocument(doc.Name)


def _copies(doc, label, x0=0.0, d=0.2):
    """Six bodies: a 10 mm cube at x0 moved +-d along X, Y and Z."""
    from fission180 import bodies

    found = []
    for i, (dx, dy, dz) in enumerate(
        ((d, 0, 0), (-d, 0, 0), (0, d, 0), (0, -d, 0), (0, 0, d), (0, 0, -d))
    ):
        body = bodies.new_body(doc, "%s%d" % (label, i))
        _box(body, "Cube", x0 + dx, x0 + dx + 10, dy, 10, 10, dz)
        found.append(body)
    return found


def case_booleans():
    from fission180 import bodies, combine, timeline_ops

    doc = App.newDocument("CombineBooleans")
    cube = bodies.new_body(doc, "Cube")
    _box(cube, "C0", 0, 10)
    tools = _copies(doc, "Copy")
    doc.recompute()
    combine.build({"target": cube, "tools": tools, "keep_tools": True})
    timeline_ops.recompute(doc)
    shape = cube.Shape
    _print(
        _near(shape.Volume, 1120) and len(shape.Solids) == 1,
        "join of six +-0.2 copies: %.3f (1120), %d solid" % (shape.Volume, len(shape.Solids)),
    )
    half = bodies.new_body(doc, "Half")
    _box(half, "H", -5, 15, -5, 20, 20, -5)
    doc.recompute()
    cuts = _copies(doc, "Cutter")
    doc.recompute()
    combine.build({"target": half, "tools": cuts, "operation": "cut", "keep_tools": True})
    timeline_ops.recompute(doc)
    first = half.Shape.Volume
    _print(_near(first, 8000 - 1120), "cut of the copies: %.3f (6880)" % first)
    again = _copies(doc, "Again")  # the same copies again: their faces lie on the cavity's
    doc.recompute()
    combine.build({"target": half, "tools": again, "operation": "cut", "keep_tools": True})
    timeline_ops.recompute(doc)
    shape = half.Shape
    _print(
        _near(shape.Volume, first) and len(shape.Solids) == 1,
        "cut again on the cavity's faces: %.3f (%.3f), %d solid"
        % (shape.Volume, first, len(shape.Solids)),
    )
    App.closeDocument(doc.Name)


def case_wrong_answers():
    """OpenCASCADE answering wrongly (made to, here): tried again, or refused."""
    import Part

    from fission180 import boolean_guard, combine
    from fission180.piecewise import in_pieces

    real = boolean_guard._do
    cube = Part.makeBox(10, 10, 10)
    copies = []
    for v in ((0.2, 0, 0), (-0.2, 0, 0), (0, 0.2, 0), (0, -0.2, 0), (0, 0, 0.2), (0, 0, -0.2)):
        c = cube.copy()
        c.translate(App.Vector(*v))
        copies.append(c)

    @in_pieces
    def drops_two(base, tools, operation, fuzzy=0.0, one_by_one=False):
        yield
        if operation == "join" and not fuzzy and not one_by_one:
            return real(base, [t for i, t in enumerate(tools) if i not in (2, 5)], operation)
        return real(base, tools, operation, fuzzy, one_by_one)

    @in_pieces
    def grows(base, tools, operation, fuzzy=0.0, one_by_one=False):
        yield
        if operation == "cut":  # every way: more material, in 128 pieces
            extra = [Part.makeBox(0.5, 0.5, 0.5, App.Vector(30 + i, 0, 0)) for i in range(127)]
            return Part.makeCompound([base.copy()] + extra)
        return real(base, tools, operation, fuzzy, one_by_one)

    before = dict(boolean_guard._COUNTS)
    try:
        boolean_guard._do = drops_two
        solids = combine.combine_shapes(cube, copies, "join")
        volume = sum(s.Volume for s in solids)
        _print(_near(volume, 1120), "a join that lost +Y and -Z, tried again: %.3f (1120)" % volume)
        _print(
            boolean_guard._COUNTS["retried"] == before["retried"] + 1,
            "said in the log as tried again",
        )
        boolean_guard._do = grows
        block = Part.makeBox(20, 20, 20, App.Vector(-5, -5, -5))
        try:
            combine.combine_shapes(block, copies, "cut")
            _print(False, "a cut that adds material every way was reported as done")
        except combine.CombineError as exc:
            text = str(exc)
            _print("added material" in text and "nothing was changed" in text, "refused: %s" % text)
    finally:
        boolean_guard._do = real
    # a cut whose tools take nothing: fine (the guard does not refuse what is right)
    far = Part.makeBox(1, 1, 1, App.Vector(50, 50, 50))
    solids = combine.combine_shapes(cube, [far], "cut")
    _print(_near(sum(s.Volume for s in solids), 1000), "a cut that misses: the cube stays")


def case_judge():
    """Silent wrong answers inside the others' box (judge() looked at volumes and boxes
    only): a join that left out the middle body, a cut that skipped one of two holes or did
    nothing, an intersect with extra material. Right answers pass."""
    import Part

    from fission180 import boolean_guard as g

    V = App.Vector

    def problems(result, base, tools, operation):
        hard, soft = g.judge(result, g._Facts(base, tools), operation)
        return hard + soft

    left, right = Part.makeBox(10, 10, 10), Part.makeBox(10, 10, 10, V(20, 0, 0))
    middle = Part.makeBox(10, 10, 10, V(10, 0, 0))
    wrong = left.fuse(right)  # the middle box left out: 2000 mm3, inside the others' box
    found = problems(wrong, left, [right, middle], "join")
    _print(bool(found), "a join that left out the middle body is wrong: %s" % found)
    found = problems(left.fuse([right, middle]), left, [right, middle], "join")
    _print(not found, "the right join passes: %s" % found)

    plate = Part.makeBox(30, 10, 10)
    hole_a = Part.makeCylinder(1, 10, V(5, 5, 0))
    hole_b = Part.makeCylinder(1, 10, V(25, 5, 0))
    found = problems(plate.cut(hole_a), plate, [hole_a, hole_b], "cut")
    _print(bool(found), "a cut that skipped one hole is wrong: %s" % found)
    found = problems(plate.copy(), plate, [hole_a, hole_b], "cut")
    _print(bool(found), "a cut that did nothing is wrong: %s" % found)
    found = problems(plate.cut([hole_a, hole_b]), plate, [hole_a, hole_b], "cut")
    _print(not found, "the right cut passes: %s" % found)

    big = Part.makeBox(20, 20, 20)
    small = Part.makeBox(10, 10, 10, V(5, 5, 5))
    elsewhere = Part.makeBox(10, 10, 10, V(-30, -30, -30))  # the right volume, elsewhere
    found = problems(elsewhere, big, [small], "intersect")
    _print(bool(found), "an intersect of material outside its bodies is wrong: %s" % found)
    found = problems(big.common(small), big, [small], "intersect")
    _print(not found, "the right intersect passes: %s" % found)


def case_worked_out_ahead():
    from fission180 import bodies, boolean_guard, combine, timeline_ops
    from fission180.piecewise import finish

    doc = App.newDocument("CombineAhead")
    seed, stack = bodies.new_body(doc, "Seed"), bodies.new_body(doc, "Stack")
    _box(seed, "S1", 0, 20)
    pin = _box(stack, "A", 10, 30, 2, 6, 6, 2)
    doc.recompute()
    runs, real = [], boolean_guard.run.pieces

    def told(step):
        """The shape to its last digit, what its faces and edges are called, and the error."""
        shape = step.Shape
        return shape.exportBrepToString(), sorted(shape.ElementMap.items()), timeline_ops.problem(step)

    def counted(*args, **options):
        runs.append(args[2])
        return real(*args, **options)

    def computed():
        """(what the step is, how often bodies were combined for it) once the design is computed."""
        del runs[:]
        timeline_ops.recompute(doc)
        return told(step), len(runs)

    boolean_guard.run.pieces = counted
    try:
        for new_body in (False, True):
            for operation in combine.OPERATIONS:
                options = {"target": seed, "tools": [stack], "operation": operation, "new_body": new_body}
                what = "%s%s" % (operation, ", a new body" if new_body else "")
                finish(combine.ahead(options))
                step = combine.build(options)
                found, times = computed()
                _print(times == 0 and step.Shape.isValid(), "%s: worked out ahead, not combined again (%d)" % (what, times))
                combine.forget_ahead()
                step.touch()
                wanted, times = computed()
                _print(times == 1 and found == wanted, "%s: as the step does it by itself" % what)
                # the step is there (the dialog's next change, or a saved one edited)
                finish(combine.ahead(dict(combine.read(step), operation="cut"), step))
                combine.build(dict(combine.read(step), operation="cut"), step)
                _found, times = computed()
                _print(times == 0, "%s, then a cut: worked out ahead (%d)" % (what, times))
                # half way, then dropped; a body that changes in between
                work = combine.ahead(combine.read(step), step)
                next(work)
                work.close()
                finish(combine.ahead(combine.read(step), step))
                pin.Width = 5
                found, times = computed()
                combine.forget_ahead()
                step.touch()
                _print(times == 1 and found == computed()[0], "%s: a tool changed in between is combined anew" % what)
                pin.Width = 6
                combine.remove(step)
                timeline_ops.recompute(doc)
        # what cannot be: the same words, and not tried twice
        pin.Placement.Base = App.Vector(50, 0, 0)
        doc.recompute()
        options = {"target": seed, "tools": [stack], "operation": "intersect"}
        finish(combine.ahead(options))
        step = combine.build(options)
        (_shape, _names, said), times = computed()
        _print(times == 0 and "do not overlap" in said[1], "apart: worked out ahead, and says so: %s" % (said,))
        combine.forget_ahead()
        step.touch()
        (_shape, _names, again), times = computed()
        _print(times == 1 and again == said, "... in the words of the step")
        # a shape kept of a deleted body: the step does it by itself
        pin.Placement.Base = App.Vector(10, 2, 2)
        timeline_ops.recompute(doc)
        combine.freeze_tools(step, {"A"}, reroute=False)
        finish(combine.ahead(dict(combine.read(step), operation="cut"), step))
        _print(not combine._AHEAD, "with the shape of a deleted body: nothing ahead")
    finally:
        boolean_guard.run.pieces = real
        combine.forget_ahead()
        App.closeDocument(doc.Name)
