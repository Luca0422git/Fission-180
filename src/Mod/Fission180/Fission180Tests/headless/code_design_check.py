# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Code step's program that looks at the design, body("Lid") and sketch("Outline"), in real FreeCAD without a window
(run by Fission180Tests/unit/test_code_freecad.py). Prints "code BAD <what>" for every failed check.

    freecadcmd -c "from Fission180Tests.headless import code_design_check as c; c.main()"

Every wanted number is a formula worked out by hand."""

import math
import os
import shutil
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import (
    bodies, code_design, code_run, code_step, combine, components, configurations, picks, primitives, timeline_core,
    timeline_ops,
)
from Fission180Tests.headless.code_check import V, near, ok, report, volume

pi = math.pi
CAP = """lid = body("Lid")
w, d, h = lid.size()
x, y, z = lid.center()
make(box(w + 4, d + 4, 3).move(x=x, y=y, z=lid.high()[2]))"""


def runs():
    return code_run.STATE["outside"] + code_run.STATE["here"]


def block(doc, w, d, h, name, x=0, component=None):
    step = code_step.build(doc, "w = param('w', %s, 'mm')\nmake(box(w, %s, %s).move(x=%s))" % (w, d, h, x),
                           component=component)
    body = bodies.body_of(step)
    body.Label = name
    timeline_ops.recompute(doc)
    return step, body


def add(doc, text, **more):
    step = code_step.build(doc, text, **more)
    timeline_ops.recompute(doc)
    return step


def refused(doc, text, words, what, **more):
    before = len(doc.Objects)
    try:
        code_step.build(doc, text, **more)
        ok(False, what, "it was made")
    except primitives.PrimitiveError as exc:
        ok(words in str(exc), what, exc)
    ok(len(doc.Objects) == before, what + ": nothing stays behind", len(doc.Objects) - before)


def wrong(step):
    return "Invalid" in step.State


def names_and_changes(folder):
    doc = App.newDocument("Lids")
    doc.UndoMode = 1
    base, lid = block(doc, 30, 20, 10, "Lid", x=7)
    cap = add(doc, CAP)
    box = cap.Shape.BoundBox
    ok(near(volume(cap.Shape), 34 * 24 * 3) and near(box.Center.x, 7) and near(box.ZMin, 10), "a cap for a body",
       (volume(cap.Shape), box))
    ok(near(volume(lid.Shape), 6000), "the body itself stays", volume(lid.Shape))

    before = runs()
    timeline_ops.recompute(doc)
    doc.recompute(None, True)
    timeline_ops.settle(doc)
    ok(runs() == before, "a rebuild runs nothing", runs() - before)
    base.Value_w = 50
    timeline_ops.recompute(doc)
    ok(near(volume(cap.Shape), 54 * 24 * 3), "the body changed: the cap follows", volume(cap.Shape))
    ok(runs() == before + 2, "one run for each of the two programs", runs() - before)

    # a step after the cap in the body it looks at: the cap does not see it; one before it does
    code_step.build(doc, "make(box(200, 5, 5))", options={"operation": "join", "into": lid.Name, "bodies": [lid]})
    timeline_ops.recompute(doc)
    ok(near(volume(cap.Shape), 54 * 24 * 3) and near(lid.Shape.BoundBox.XLength, 200, 1e-3),
       "a step behind it in the timeline is not seen", (volume(cap.Shape), lid.Shape.BoundBox))
    timeline_ops.move(doc, cap.Name, len(timeline_ops.timeline(doc).items))
    timeline_ops.recompute(doc)
    ok(near(volume(cap.Shape), 204 * 24 * 3), "dragged behind it, it is", (volume(cap.Shape), cap.Seen))
    doc.undo()
    timeline_ops.recompute(doc)
    ok(near(volume(cap.Shape), 54 * 24 * 3), "Undo of the drag", volume(cap.Shape))

    # another name
    before = runs()
    lid.Label = 'Top "A" é'
    timeline_ops.recompute(doc)
    ok('body("Top \\"A\\" é")' in cap.Code and not wrong(cap) and runs() == before,
       "a renamed body is renamed in the program", (cap.Code, runs() - before, cap.getStatusString()))
    lid.Label = "Lid"
    timeline_ops.recompute(doc)
    ok(cap.Code == CAP, "and back", cap.Code)

    # save and open
    path = os.path.join(folder, "lids.FCStd")
    doc.saveAs(path)
    known = [o.Name for o in (cap, base, lid)]
    App.closeDocument(doc.Name)
    before = runs()
    doc = App.openDocument(path)
    cap, base, lid = [doc.getObject(name) for name in known]
    ok(near(volume(cap.Shape), 54 * 24 * 3), "saved and opened", volume(cap.Shape))
    timeline_ops.recompute(doc)
    doc.recompute(None, True)
    timeline_ops.settle(doc)
    ok(runs() == before, "opening and rebuilding run nothing", runs() - before)
    base.Value_w = 40
    timeline_ops.recompute(doc)
    ok(near(volume(cap.Shape), 44 * 24 * 3), "after opening it still follows", volume(cap.Shape))

    # gone
    doc.UndoMode = 1
    doc.openTransaction("Delete")
    timeline_ops.delete_bodies(doc, [lid.Name], transaction=False)
    timeline_ops.recompute(doc)
    doc.commitTransaction()
    ok(wrong(cap) and "line 1" in cap.getStatusString() and "Lid" in cap.getStatusString(),
       "a body that is gone: red, with its line and name", (cap.State, cap.getStatusString()))
    doc.undo()
    timeline_ops.recompute(doc)
    ok(not wrong(cap) and near(volume(cap.Shape), 44 * 24 * 3), "Undo brings it back",
       (cap.getStatusString(), volume(cap.Shape)))
    timeline_ops.suppress(doc, [base.Name])
    ok(bodies.is_suppressed(cap), "the body's only step suppressed: what looks at it goes with it", cap.State)
    timeline_ops.unsuppress(doc, [base.Name])
    ok(not wrong(cap) and near(volume(cap.Shape), 44 * 24 * 3), "and back", cap.getStatusString())
    App.closeDocument(doc.Name)


def order():
    """What is not there before the step, and the history marker."""
    doc = App.newDocument("Order")
    doc.UndoMode = 1
    refused(doc, 'make(body("Lid"))', "line 1: There is no body called Lid in the design, and no other",
            "no body at all")
    one = add(doc, "make(box(10, 10, 10))")
    bodies.body_of(one).Label = "First"
    two = add(doc, "make(box(10, 10, 10).move(x=30))")
    bodies.body_of(two).Label = "Second"
    refused(doc, 'make(body("Lid"))', "There is: First, Second", "a name that is not there")
    try:
        code_step.update(one, text='make(body("Second"))')
        ok(False, "a body made later")
    except primitives.PrimitiveError as exc:
        ok("before this step" in str(exc), "a body made later is said", exc)
    try:
        code_step.update(one, text='make(body("First"))')
        ok(False, "its own body")
    except primitives.PrimitiveError as exc:
        ok("makes itself" in str(exc), "its own body is said", exc)
    timeline_ops.recompute(doc)
    both = combine.build({"target": bodies.body_of(one), "tools": [bodies.body_of(two)], "operation": "join"})
    timeline_ops.recompute(doc)
    refused(doc, 'make(body("Second"))', "used it up", "a body a Combine used up")
    sees = add(doc, 'make(box(body("First").size()[0], 1, 1).move(y=20))')
    ok(near(volume(sees.Shape), 40), "after the Combine it is both", volume(sees.Shape))
    timeline_ops.suppress(doc, [both.Name])
    ok(near(volume(sees.Shape), 10), "the Combine suppressed", volume(sees.Shape))
    timeline_ops.unsuppress(doc, [both.Name])
    ok(near(volume(sees.Shape), 40), "and back", volume(sees.Shape))

    # into the body it looks at: it sees it without itself
    hole = add(doc, 'b = body("First")\nmake(cylinder(4, b.size()[2]).move(x=b.high()[0] - 5))',
               options={"operation": "cut", "into": bodies.body_of(one).Name, "bodies": [bodies.body_of(one)]})
    ok(near(volume(bodies.body_of(one).Shape), 2000 - 40 * pi) and not wrong(hole), "a cut into the body it looks at",
       volume(bodies.body_of(one).Shape))
    one.Code = "make(box(20, 10, 20))"
    timeline_ops.recompute(doc)
    ok(near(volume(bodies.body_of(one).Shape), 5000 - 40 * pi), "and it follows it",
       (volume(bodies.body_of(one).Shape), hole.getStatusString()))

    # at the marker: what is behind it is not there
    timeline_ops.roll(doc, timeline_core.tips_for_step(timeline_ops.timeline(doc), "start"))
    refused(doc, 'make(body("First"))', "no solid before this step", "the marker at the start")
    timeline_ops.roll_to_end(doc)
    ok(near(volume(sees.Shape), 45), "the marker at the end", volume(sees.Shape))
    App.closeDocument(doc.Name)


def sketch(body, name, shapes, plane=None, offset=None):
    made = body.newObject("Sketcher::SketchObject", "Sketch")
    made.Label = name
    if plane is not None:
        made.AttachmentSupport = [(next(o for o in body.Origin.OriginFeatures if o.Role == plane), "")]
        made.MapMode = "FlatFace"
        if offset is not None:
            made.AttachmentOffset = App.Placement(offset, App.Rotation())
    for one in shapes:
        made.addGeometry(one, False)
    return made


def ring(*points):
    ends = [V(x, y, 0) for x, y in points]
    return [Part.LineSegment(a, b) for a, b in zip(ends, ends[1:] + ends[:1])]


def circle(x, y, r):
    return Part.Circle(V(x, y, 0), V(0, 0, 1), r)


def sketches():
    doc = App.newDocument("Sketches")
    doc.UndoMode = 1
    body = bodies.new_body(doc)
    square = ring((0, 0), (20, 0), (20, 20), (0, 20))
    rows = [
        ("Outline", square + [circle(10, 10, 5)], 400 - 25 * pi),
        ("Island", square + [circle(10, 10, 5), circle(10, 10, 2)], 400 - 21 * pi),
        ("Halves", square + [Part.LineSegment(V(10, 0, 0), V(10, 20, 0))], 400),
        ("Crossing", square + [Part.LineSegment(V(-5, 10, 0), V(25, 10, 0)), circle(10, 5, 2)], 400 - 4 * pi),
        ("Two", square + ring((30, 0), (40, 0), (40, 10), (30, 10)), 500),
        ("Overlap", [circle(0, 0, 5), circle(5, 0, 5)],
         50 * pi - (50 * math.acos(0.5) - 2.5 * math.sqrt(75))),
    ]
    made = {}
    for name, shapes, _area in rows:
        made[name] = sketch(body, name, shapes)
    timeline_ops.recompute(doc)
    for name, _shapes, area in rows:
        result = code_run.run('s = sketch("%s")\nprint(s.area())\nmake(union([s.extrude(2)]))' % name,
                              design=code_step.view(doc))
        ok(result.shape is not None and near(volume(result.shape), 2 * area), "the area of " + name,
           result.message or (volume(result.shape), 2 * area))

    up = sketch(body, "Side", ring((1, 0), (4, 0), (4, 6), (1, 6)), "XZ_Plane", V(0, 0, 3))
    line = sketch(body, "Way", [Part.LineSegment(V(0, 0, 0), V(30, 0, 0)), Part.LineSegment(V(30, 0, 0), V(30, 40, 0))])
    sketch(body, "Open", ring((0, 0), (5, 0), (5, 5))[:2] + [Part.LineSegment(V(50, 0, 0), V(60, 0, 0))])
    timeline_ops.recompute(doc)
    normal = up.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
    wall = add(doc, 'make(sketch("Side").extrude(5))')
    box = wall.Shape.BoundBox
    ends = sorted((normal.y * 3, normal.y * 8))
    ok(near(volume(wall.Shape), 90) and near(box.ZMax, 6) and near(box.XMin, 1) and near(box.YMin, ends[0])
       and near(box.YMax, ends[1]), "a sketch that stands is extruded along its normal", box)
    turned = add(doc, 'make(sketch("Side", flat=True).revolve())')
    ok(near(volume(turned.Shape), pi * 15 * 6), "laid flat it can be turned round", volume(turned.Shape))
    pipe = add(doc, 'make(circle(2).sweep(sketch("Way")))')
    ok(near(volume(pipe.Shape), pi * 70), "an open line is a path", volume(pipe.Shape))
    refused(doc, 'make(sketch("Open").extrude(1))', "encloses no area", "lines that do not close")
    refused(doc, 'make(sketch("Nothing").extrude(1))', "There is no sketch called Nothing", "a sketch that is not there")
    before = runs()
    line.addGeometry(Part.LineSegment(V(30, 40, 0), V(30, 60, 0)), False)
    timeline_ops.recompute(doc)
    ok(near(volume(pipe.Shape), pi * 90) and runs() == before + 1, "the sketch changed: the pipe follows",
       (volume(pipe.Shape), runs() - before))
    line.Label = "Route"
    timeline_ops.recompute(doc)
    ok('sketch("Route")' in pipe.Code and not wrong(pipe), "a renamed sketch", pipe.Code)
    timeline_ops.delete(doc, [line.Name])
    timeline_ops.recompute(doc)
    ok(wrong(pipe) and "Route" in pipe.getStatusString(), "a sketch that is gone", pipe.getStatusString())
    App.closeDocument(doc.Name)


def places():
    """Components that are moved and turned, two bodies of one name, inches, a value, copies."""
    from fission180 import design_paste, instances

    doc = App.newDocument("Places")
    doc.UndoMode = 1
    arm = components.new_component(doc, "Arm")
    arm.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    hand = components.new_component(doc, "Hand")
    hand.Placement = App.Placement(V(0, 50, 0), App.Rotation())
    doc.recompute()
    block(doc, 30, 10, 10, "Part", component=arm)
    _step, other = block(doc, 6, 6, 6, "Part", component=hand)
    root = add(doc, 'x, y, z = body("Part (Arm)").center()\nw, d, h = body("Part (Arm)").size()\n'
               'make(box(w, d, 1).move(x=x, y=y, z=20))')
    box = root.Shape.BoundBox
    ok(near(box.XLength, 10) and near(box.YLength, 30) and near(box.Center.x, 100), "a body of a turned component", box)
    refused(doc, 'make(body("Part"))', "2 bodies are called Part", "two bodies of one name")
    inside = add(doc, 'make(box(body("Part").size()[0], 1, 1).move(z=30))', component=hand)
    ok(near(volume(inside.Shape), 6), "in a component its own comes first", volume(inside.Shape))
    seen = add(doc, 'x, y, z = body("Part (Arm)").center()\nmake(box(2, 2, 2).move(x=x, y=y))', component=hand)
    where = bodies.global_shape(bodies.body_of(seen)).BoundBox.Center
    ok(near(where.x, 100) and near(where.y, 0, 1e-6), "seen from another component it is where it stands", where)
    before = runs()
    arm.Placement = App.Placement(V(60, 5, 0), App.Rotation(V(0, 0, 1), 90))
    timeline_ops.recompute(doc)
    where = bodies.global_shape(bodies.body_of(seen)).BoundBox.Center
    ok(near(where.x, 60) and near(where.y, 5), "the component moved: the step follows", (where, runs() - before))
    before = runs()
    timeline_ops.recompute(doc)
    timeline_ops.recompute(doc)
    ok(runs() == before, "and then rests", runs() - before)
    inch = add(doc, 'units("in")\nw, d, h = body("Part (Hand)").size()\nprint(w)\nmake(box(w, d, h).move(z=3))')
    ok(near(volume(inch.Shape), 216), "in inches", volume(inch.Shape))
    pick = add(doc, 'name = param("which", "Part (Hand)")\nmake(box(1, 1, body(name).size()[2]).move(x=300))')
    ok(near(volume(pick.Shape), 6), "a name from a value", volume(pick.Shape))
    pick.Value_which = "Part (Arm)"
    timeline_ops.recompute(doc)
    ok(near(volume(pick.Shape), 10) and [o.Name for o in pick.Seen] == [
        code_design.records_of(pick)[0]["source"]] and not wrong(pick), "another body by a value",
       (volume(pick.Shape), pick.Seen))

    twin = instances.paste_new(hand)
    timeline_ops.recompute(doc)
    copied = [o for o in twin.OutListRecursive if code_step.is_code(o)]
    ok(copied and not any(wrong(o) for o in copied), "Paste New of the component",
       [(o.Name, o.getStatusString()) for o in copied])

    second = App.newDocument("Elsewhere")
    design_paste.paste(second, [bodies.body_of(root)])
    timeline_ops.recompute(second)
    there = [o for o in second.Objects if code_step.is_code(o)]
    ok(there and all(wrong(o) and "Part (Arm)" in o.getStatusString() for o in there),
       "pasted into a design without that body: red, with its name", [(o.Name, o.getStatusString()) for o in there])
    # an own body beside the one that looks at it: the copy looks at its copy
    doc2 = App.newDocument("Pair")
    doc2.UndoMode = 1
    pair = components.new_component(doc2, "Pair")
    step, _lid = block(doc2, 30, 20, 10, "Lid", component=pair)
    cap = add(doc2, CAP, component=pair)
    twin = instances.paste_new(pair)
    timeline_ops.recompute(doc2)
    steps = {"cap": o for o in twin.OutListRecursive if code_step.is_code(o) and "body(" in o.Code}
    lids = [o for o in twin.OutListRecursive if code_step.is_code(o) and "body(" not in o.Code]
    lids[0].Value_w = 60
    timeline_ops.recompute(doc2)
    ok(near(volume(steps["cap"].Shape), 64 * 24 * 3) and near(volume(cap.Shape), 34 * 24 * 3),
       "a copy of the component looks at its own copy of the body",
       (volume(steps["cap"].Shape), volume(cap.Shape), steps["cap"].Code, steps["cap"].getStatusString()))
    App.closeDocument(doc2.Name)
    App.closeDocument(second.Name)
    App.closeDocument(doc.Name)


def messages():
    """What the two programs say to each other about the design is not trusted, in both directions."""
    import json

    doc = App.newDocument("Messages")
    block(doc, 30, 20, 10, "Lid")
    outside = code_run.OUTSIDE

    # the program asks: a damaged request gets words, and never a shape
    good = {"kind": "body", "name": "Lid"}
    for what, asked, fine in (
            ("a whole one", good, True), ("a list", [], False), ("no text", "", False), ("null", "null", False),
            ("another kind", dict(good, kind="file"), False), ("no name", dict(good, name=""), False),
            ("a name that is none", dict(good, name=["Lid"]), False), ("no kind", {"name": "Lid"}, False),
            ("more than that", dict(good, path="/etc/passwd"), False), ("deep", "[" * 99999, False),
            ("far too long", dict(good, name="x" * 99999), False), ("a path", dict(good, name="../../etc/passwd"), False)):
        job = code_run.Job("while True:\n    pass", design=code_step.view(doc))
        if not ok(job.number is not None, "there is a command-line program"):
            return
        code_run.write(outside.path("ask-%d-1.json" % job.number), asked if isinstance(asked, str) else json.dumps(asked))
        job.poll()
        with open(outside.path("give-%d-1.json" % job.number), encoding="utf-8") as handle:
            said = json.load(handle)
        shape = os.path.exists(outside.path("give-%d-1.bin" % job.number))
        ok(("error" not in said and shape) if fine else (0 < len(said.get("error", "")) < 400 and not shape),
           "a request: " + what, said)
        job.cancel(wait=True)
    job = code_run.Job("while True:\n    pass", design=code_step.view(doc))
    for number in range(1, code_run.MOST_ASKED + 2):
        code_run.write(outside.path("ask-%d-%d.json" % (job.number, number)), json.dumps(good))
        job.poll()
    with open(outside.path("give-%d-%d.json" % (job.number, code_run.MOST_ASKED + 1)), encoding="utf-8") as handle:
        ok("damaged" in json.load(handle).get("error", ""), "a request too many")
    job.cancel(wait=True)

    # the window answers: the program takes nothing that is not whole
    path = os.path.join(tempfile.gettempdir(), "fission180-code-give-%d.bin" % os.getpid())
    Part.makeBox(1, 2, 3).exportBinary(path)
    with open(path, "rb") as handle:
        whole = handle.read()
    mark, half = code_run.mark_of(path), whole[:len(whole) // 2]
    with open(path, "wb") as handle:
        handle.write(half)
    half_mark = code_run.mark_of(path)
    os.remove(path)
    turned = list(App.Placement(V(1, 2, 3), App.Rotation(V(1, 1, 0), 33)).toMatrix().A)
    answer = {"kind": "solid", "frame": None, "mark": mark, "size": [1, 6, 12]}
    for what, said, shape, fine in (
            ("a whole one", answer, whole, True), ("half a file", answer, half, False),
            ("half a file with its mark", dict(answer, mark=half_mark), half, False), ("no file", answer, None, False),
            ("no mark", {k: v for k, v in answer.items() if k != "mark"}, whole, False), ("a list", [], whole, False),
            ("no text", "", whole, False), ("null", "null", whole, False), ("deep", "[" * 99999, whole, False),
            ("another size", dict(answer, size=[1, 5, 12]), whole, False), ("another kind", dict(answer, kind="mesh"), whole, False),
            ("a frame that is none", dict(answer, frame=[1, 2]), whole, False),
            ("a frame that is bent", dict(answer, kind="flat", frame=[2.0] + turned[1:]), whole, False),
            ("a frame of texts", dict(answer, frame=["1"] * 16), whole, False),
            ("a word that is none", {"error": 5}, None, False)):
        job = code_run.Job("b = body('Lid')\nmake(b)", design=code_step.view(doc))
        if shape is not None:
            with open(outside.path("give-%d-1.bin" % job.number), "wb") as handle:
                handle.write(shape)
        code_run.write(outside.path("give-%d-1.json" % job.number), said if isinstance(said, str) else json.dumps(said))
        job.given = 1  # (this check answers in the window's place)
        while job.poll() is None:
            time.sleep(0.002)
        found = job.result
        ok(found.shape is not None and near(volume(found.shape), 6) if fine else
           found.shape is None and found.message.startswith("line 1: The body Lid could not be read") and len(found.message) < 300,
           "an answer: " + what, found.message or "it ran")
    ok(near(volume(code_run.run("make(body('Lid'))", design=code_step.view(doc)).shape), 6000), "and the next run works")

    # what a changed file says the program looked at
    step = add(doc, "make(body('Lid') - box(5, 5, 50))")
    before = volume(step.Shape)
    for text in ("", "[", "[5]", "{}", "null", '[{"kind": "body"}]', '[{"kind": "body", "name": "Lid", "object": "Body", '
                 '"source": "Code", "numbers": ["a", 1, 2, 3, 4, 5]}]', '[{"kind": "file", "name": "x", "object": "y", "source": "", '
                 '"numbers": [1, 2, 3, 4, 5]}]', step.SeenAs.replace('"numbers": [1', '"numbers": [2')):
        step.SeenAs = text
        step.touch()
        timeline_ops.recompute(doc)
        ok(not wrong(step) and near(volume(step.Shape), before), "a changed file: %s" % text[:50], step.getStatusString())
    App.closeDocument(doc.Name)


def looks():
    """numbers(): what must differ differs, what is the same is alike."""
    def holes(turn, count=3, x=0.0):
        plate = Part.makeCylinder(20, 5)
        for i in range(count):
            a = math.radians(turn + 360.0 * i / count)
            plate = plate.cut(Part.makeCylinder(2, 5, V(12 * math.cos(a) + x, 12 * math.sin(a), 0)))
        return code_design.numbers(plate)

    ok(code_design.alike(holes(0), holes(0)), "the same plate")
    ok(code_design.alike(holes(0), holes(120)), "turned onto itself", )
    for what, other in (("turned", holes(60)), ("a hair", holes(0.001)), ("moved", holes(0, x=0.0005)),
                        ("four", holes(0, 4))):
        ok(not code_design.alike(holes(0), other), "another plate: " + what)
    mirror = Part.makeBox(10, 10, 10).cut(Part.makeCylinder(1, 10, V(2, 3, 0)))
    ok(not code_design.alike(code_design.numbers(mirror), code_design.numbers(
        Part.makeBox(10, 10, 10).cut(Part.makeCylinder(1, 10, V(3, 2, 0))))), "a mirror image is another part")
    sphere = Part.makeSphere(10)
    ok(not code_design.alike(code_design.numbers(sphere), code_design.numbers(Part.makeSphere(10.00001))), "a ball")


def main(only=""):
    folder = tempfile.mkdtemp(prefix="fission180-code-")
    picks.install()
    App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("DuplicateLabels", True)  # (as theme.py)
    try:
        report([("names", lambda: names_and_changes(folder)), ("order", order), ("sketches", sketches),
                ("places", places), ("messages", messages), ("looks", looks)], only)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
