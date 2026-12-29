# SPDX-License-Identifier: LGPL-2.1-or-later
"""What builds on a body with a step in error follows the body as it is without that step (2026-12-29).

FreeCAD leaves everything that depends on a failed step out of a recompute, and says so nowhere. The same design
is changed twice, once so that a rounding fails with the change, once without that rounding: every analysis, view,
picture and step made on the body must come out the same. Run by unit/test_red_step_users_freecad.py."""

import os
import struct
import tempfile
import traceback
import zlib

import FreeCAD as App
import Part

V = App.Vector
KEEP = {}


def bad(text):
    print("\nred step users BAD " + text, flush=True)


def picture():
    path = os.path.join(tempfile.mkdtemp(prefix="red_users_"), "dot.png")
    rows = b"".join(b"\0" + b"\xff\0\0" * 4 for _ in range(4))

    def part(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    with open(path, "wb") as out:
        out.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)))
        out.write(part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))
    return path


def far_face(body):
    """Its flat face farthest along x."""
    faces = [(f.CenterOfMass.x, "Face%d" % (i + 1)) for i, f in enumerate(body.Shape.Faces) if abs(f.normalAt(0, 0).x) > 0.99]
    return max(faces)[1]


def design(name):
    from fission180 import analysis, decal, drawing, drawing_breakout, manufacture, section, surface_analysis as sa

    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Cover")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length, block.Width, block.Height = 20, 20, 20
    rounding = body.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (block, ["Edge1"]), 1.0
    other = doc.addObject("Part::Box", "Other")
    other.Length = other.Width = other.Height = 10
    other.Placement.Base = V(15, 5, 5)
    doc.recompute()
    made = {"body": body, "block": block, "rounding": rounding, "other": other}
    made["interference"] = analysis.make_interference(doc, [body, other])
    made["centre"] = analysis.make_com(doc, [body])
    made["section"] = section.make(doc, (body, far_face(body)), {"distance": -3})
    for kind in sa.KINDS:
        one = made[kind] = sa.make(doc, kind)
        picks = {"bodies": [], "faces": [far_face(body)], "edges": ["Edge1"]}[sa.picks(kind)]
        sa.set_targets(one, [(body, picks)])
    cut = doc.addObject("Part::Cut", "Cutaway")
    cut.Base, cut.Tool = body, other
    made["cut"] = cut
    made["setup"] = manufacture.create_setup(doc, None, [body])
    try:
        made["decal"] = decal.make(body, far_face(body), V(20, 10, 10), KEEP.setdefault("picture", picture()), (4, 4))
    except Exception as exc:
        bad("no decal: %s" % exc)
    page = made["page"] = drawing.create_drawing(doc, [body])
    base = made["front"] = drawing.add_base_view(page, [body], 60, 60, "Front", scale=1.0)
    made["side"] = drawing.add_projected(base, "Right", 120, 60)
    doc.recompute()
    try:
        made["trimmed"] = drawing_breakout.add_breakout(made["side"], [(-4, -4), (4, -4), (4, 4), (-4, 4)], 5.0)
    except Exception as exc:
        print("no breakout: %s" % exc)
    doc.recompute()
    return doc, made


def box(shape):
    b = shape.BoundBox
    return [round(v, 3) for v in (b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax)]


def view_box(view):
    edges = view.getVisibleEdges(True)
    return box(Part.Compound(edges)) if edges else None


def facts(made):
    from fission180 import analysis, export, manufacture, mass_exact, section, surface_analysis as sa

    out = {"body": box(made["body"].Shape)}
    out["interference"] = [round(r[2], 3) for r in analysis.results(made["interference"])], analysis.problem(made["interference"])
    out["centre"] = round(made["centre"].Volume, 3), [round(v, 3) for v in made["centre"].Position]
    out["section"] = [round(v, 3) for v in made["section"].CutPlacement.Base], section.problem(made["section"])
    for kind in sa.KINDS:
        one = made[kind]
        out[kind] = one.Problem, [(o.Name, list(n)) for o, n in sa.targets(one)], [round(v, 3) for v in getattr(one, "PullVector", V())]
    out["cut"] = box(made["cut"].Shape), round(made["cut"].Shape.Volume, 3)
    if "decal" in made:
        out["decal"] = {
            p: str(getattr(made["decal"], p)) for p in made["decal"].PropertiesList
            if made["decal"].getTypeIdOfProperty(p) in ("App::PropertyVector", "App::PropertyPlacement", "App::PropertyString")
            and p not in ("Label", "Label2", "ExpressionEngine", "FaceRecord")
        }  # fmt: skip
    out["mass"] = round(mass_exact.volume(made["body"].Shape), 3)
    out["stock"] = [round(v, 3) for v in manufacture.frame(made["setup"]).stock_box]
    path = os.path.join(tempfile.mkdtemp(prefix="red_users_"), "body.step")
    export.export_step([made["body"]], path)
    out["step file"] = box(Part.read(path))
    for name in ("front", "side"):
        if name in made:
            out[name] = view_box(made[name])
    return out


def change(made, red):
    if red:
        made["rounding"].Radius = 1000.0
    made["block"].Length = 30
    from fission180 import timeline_ops

    doc = made["body"].Document
    doc.recompute()
    timeline_ops.settle(doc)  # (the window settles after every recompute, whoever started it)


def without(made):
    body, rounding = made["body"], made.pop("rounding")
    body.removeObject(rounding)
    body.Document.removeObject(rounding.Name)
    body.Tip = made["block"]


def held(name, red):
    """Where a block stands that is joined to the far side of the body."""
    from fission180 import timeline_ops
    from Fission180Tests.headless import mechanisms_check as m

    doc = App.newDocument(name)
    parts = []
    for label, at in (("Arm", 0), ("Block", 60)):
        part = doc.addObject("App::Part", label)
        body = doc.addObject("PartDesign::Body", label + "Body")
        part.addObject(body)
        cube = body.newObject("PartDesign::AdditiveBox", label + "Cube")
        cube.Length, cube.Width, cube.Height = 20, 20, 20
        part.Placement.Base = V(at, 0, 0)
        parts.append((part, body, cube))
    (arm, body, cube), (block, _body, _cube) = parts
    rounding = body.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (cube, ["Edge1"]), 1.0
    doc.recompute()
    from fission180 import joints

    joints.ground(arm)
    m.joint(doc, "rigid", m.face(block, (-1, 0, 0)), m.face(arm, (1, 0, 0)))
    if red:
        rounding.Radius = 1000.0
    else:
        without({"body": body, "rounding": rounding, "block": cube})
    cube.Length = 30
    doc.recompute()
    timeline_ops.settle(doc)
    joints.repair_references(doc)  # (what the window does after a recompute: joints_ui.Watch)
    joints.follow_geometry(doc)
    return [round(v, 3) for v in block.Placement.Base]


def ring(sketch, x, y, radius):
    """A ring drawn anew."""
    while sketch.GeometryCount:
        sketch.delGeometry(0)
    for r in (radius, radius - 2):
        sketch.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r))


def made_of_ring(body, sketch, name="Extrude"):
    """A step that starts at a distance from its sketch: it is made from a copy of the sketch's outline."""
    from fission180 import extrude

    step = extrude.make(body, sketch, {"operation": "join", "start": "offset", "start_offset": -1, "distance": 6}, name)
    if not any(getattr(o, "Fission180Role", "") == "ExtrudeProfile" for o in step.OutListRecursive):
        bad("the step is made from the sketch itself: this check says nothing")
    return step


def outlined(name, red, drawn):
    """A boss on a sketch that lies on the body, and a change that makes the rounding under it fail: the boss is made
    from a copy of the sketch's outline, which has to be computed between the two. `drawn`: the sketch is drawn anew
    in the same change; else it only goes along with its face."""
    from fission180 import timeline_ops

    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Cover")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length, block.Width, block.Height = 20, 20, 20
    rounding = body.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (block, ["Edge1"]), 1.0
    if not red:
        without({"body": body, "rounding": rounding, "block": block})
    under = rounding if red else block
    doc.recompute()
    top = next("Face%d" % (i + 1) for i, f in enumerate(under.Shape.Faces) if f.normalAt(0, 0).z > 0.99)
    sketch = body.newObject("Sketcher::SketchObject", "Outline")
    sketch.AttachmentSupport, sketch.MapMode = (under, [top]), "FlatFace"
    ring(sketch, 10, 10, 4)
    doc.recompute()
    boss = made_of_ring(body, sketch)
    doc.recompute()
    timeline_ops.settle(doc)
    if red:
        rounding.Radius = 1000.0
    block.Height = 30
    if drawn:
        ring(sketch, 10, 10, 6)
    doc.recompute()
    timeline_ops.settle(doc)
    return [round(boss.Shape.Volume, 2), box(boss.Shape), round(body.Shape.Volume, 2), boss.isValid()]


def between():
    """A design computed one step at a time (a box around a circuit board), and settled between two of them: at
    the end all is as when it is computed in one go. (The lid of such a box kept the lip of its old wall, 2026-12-29.)"""
    from fission180 import timeline_ops

    doc = App.newDocument("Between")
    body = doc.addObject("PartDesign::Body", "Lid")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length, block.Width, block.Height = 60, 20, 5
    doc.recompute()
    steps, sketches = [], []
    for n in range(3):
        sketch = body.newObject("Sketcher::SketchObject", "Outline%d" % n)
        sketch.Placement.Base = V(0, 0, 5)
        ring(sketch, 10 + 20 * n, 10, 4)
        doc.recompute()
        steps.append(made_of_ring(body, sketch, "Post%d" % n))
        sketches.append(sketch)
        doc.recompute()
    timeline_ops.settle(doc)

    def volumes():
        return [round(one.Shape.Volume, 2) for one in steps + [body]]

    for sketch in sketches:
        ring(sketch, 10 + 20 * sketches.index(sketch), 10, 6)
    for one in steps:
        one.touch()  # (as a parameter in its sizes does)
    for one in [block] + steps:
        doc.recompute([one])
        timeline_ops.settle(doc)
    doc.recompute()
    timeline_ops.settle(doc)
    got = volumes()
    for one in doc.Objects:
        one.touch()
    doc.recompute()
    return got, volumes()


def across():
    """The same with the sketch in another body than the step made from it, and that body made later."""
    from fission180 import extrude, timeline_ops

    doc = App.newDocument("Across")
    first, second = (doc.addObject("PartDesign::Body", name) for name in ("First", "Second"))
    for body in (first, second):
        block = body.newObject("PartDesign::AdditiveBox", body.Name + "Block")
        block.Length, block.Width, block.Height = 20, 20, 5
    second.Placement.Base = V(0, 40, 0)
    doc.recompute()
    sketch = second.newObject("Sketcher::SketchObject", "Outline")
    sketch.Placement.Base = V(0, 0, 5)
    ring(sketch, 10, -30, 4)
    doc.recompute()
    options = {"operation": "join", "start": "offset", "start_offset": -1, "distance": 6, "bodies": [first]}
    step = extrude.make(first, sketch, options, "Post")
    doc.recompute()
    timeline_ops.settle(doc)
    where = next(one.Name for one in (first, second) if step in one.Group)
    ring(sketch, 10, -30, 6)
    step.touch()
    doc.recompute([doc.getObject("SecondBlock")])
    timeline_ops.settle(doc)
    doc.recompute()
    timeline_ops.settle(doc)

    def volumes():
        return where, [round(one.Shape.Volume, 2) for one in (step, first, second)]

    got = volumes()
    for one in doc.Objects:
        one.touch()
    doc.recompute()
    timeline_ops.settle(doc)
    return got, volumes()


def once(crossed):
    """A step in error, and behind it steps made from a sketch that stands outside their body and follows that step:
    each is computed once, after the sketch. (They were computed on the sketch as it was, and once more after it.)
    `crossed`: two bodies, each with such a sketch the other
    follows, so that neither can go first as a whole. Returns what was computed more than once, what was left out,
    and the volumes now and with everything computed."""
    from fission180 import timeline_ops

    doc = App.newDocument("Once")
    made = []
    for number in range(2 if crossed else 1):
        body = doc.addObject("PartDesign::Body", "Cover%d" % number)
        body.Placement.Base = V(0, 60 * number, 0)
        block = body.newObject("PartDesign::AdditiveBox", "Block%d" % number)
        block.Length, block.Width, block.Height = 20, 20, 20
        rounding = body.newObject("PartDesign::Fillet", "Rounding%d" % number)
        rounding.Base, rounding.Radius = (block, ["Edge1"]), 1.0
        made.append((body, block, rounding))
    doc.recompute()
    steps = []
    for number, (body, _block, _rounding) in enumerate(made):
        block, rounding = made[-1 - number][1:]
        sketch = doc.addObject("Sketcher::SketchObject", "Outside%d" % number)  # (beside the bodies)
        ring(sketch, 10, 10, 4)
        sketch.setExpression("Placement.Base.z", "%s.Height + 0 * %s.Radius" % (block.Name, rounding.Name))
        doc.recompute()
        post = body.newObject("PartDesign::Pad", "Post%d" % number)
        post.Profile, post.Length = sketch, 6
        doc.recompute()
        knob = body.newObject("PartDesign::AdditiveBox", "Knob%d" % number)
        knob.Length = knob.Width = knob.Height = 3
        steps += [sketch, post, knob]
    doc.recompute()
    timeline_ops.settle(doc)
    real, count, walk, walks = timeline_ops._computed_again, {}, timeline_ops._ToCome.changed, []

    def counted(obj):
        count[obj.Name] = count.get(obj.Name, 0) + 1
        return real(obj)

    timeline_ops._computed_again = counted
    timeline_ops._ToCome.changed = lambda self, obj: walks.append(obj.Name) or walk(self, obj)
    try:
        for _body, block, rounding in made:
            block.Height, rounding.Radius = 25, 1000.0
        timeline_ops.recompute(doc)
    finally:
        timeline_ops._computed_again, timeline_ops._ToCome.changed = real, walk
    if len(walks) > len(made):
        bad("the way behind a step in error is walked more than once: %s" % walks)

    def volumes():
        return [round(one.Shape.Volume, 2) for one in steps[1::3] + steps[2::3] + [m[0] for m in made]]

    got = volumes()
    left = [o.Name for o in doc.Objects if "Touched" in o.State and "Invalid" not in o.State]
    if any("Invalid" not in m[2].State for m in made) or not any(name.startswith("Post") for name in count):
        bad("no step stands behind one in error: %s" % count)
    for one in doc.Objects:
        one.touch()
    doc.recompute()
    timeline_ops.settle(doc)
    return {name: n for name, n in count.items() if n > 1}, left, got, volumes()


def face_gone(how):
    """A boss with a hole drawn on its top, a chamfer round the top of the plate and of the boss, and steps after them,
    in this body and in another: what the boss was drawn from is deleted (or the boss switched off, and the hole with
    it). The hole's sketch stays where it lay and the chamfer goes on with the plate's edge, before what is built on
    them is computed: that is computed once. (FreeCAD leaves them out behind the boss in error, so they failed only once all of the design was
    computed without it, and all of it was computed again.) Returns what was computed more than once, what is wrong,
    and the volumes now, with everything computed, and after the Undo with those before."""
    from fission180 import picks, sketch_kept, timeline_ops

    picks.install()
    doc = App.newDocument("FaceGone")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Plate")
    block = body.newObject("PartDesign::AdditiveBox", "Block")
    block.Length, block.Width, block.Height = 40, 40, 10
    plan = body.newObject("Sketcher::SketchObject", "BossPlan")
    plan.addGeometry(Part.Circle(V(20, 20, 0), V(0, 0, 1), 8))
    plan.Placement.Base = V(0, 0, 10)
    boss = body.newObject("PartDesign::Pad", "Boss")
    boss.Profile, boss.Length = plan, 5
    doc.recompute()

    def named(shape, items, test):
        return next("%s%d" % (items[:-1], i + 1) for i, one in enumerate(getattr(shape, items)) if test(one))

    top = named(boss.Shape, "Faces", lambda f: abs(f.CenterOfMass.z - 15) < 1e-6)
    hole_plan = body.newObject("Sketcher::SketchObject", "HolePlan")
    hole_plan.AttachmentSupport, hole_plan.MapMode = [(boss, top)], "FlatFace"
    doc.recompute()
    middle = hole_plan.Placement.inverse().multVec(V(20, 20, 15))
    hole_plan.addGeometry(Part.Circle(V(middle.x, middle.y, 0), V(0, 0, 1), 2))
    hole = body.newObject("PartDesign::Pocket", "Hole")
    hole.Profile, hole.Length = hole_plan, 9
    doc.recompute()
    edges = [
        named(hole.Shape, "Edges", lambda e: abs(e.CenterOfMass.z - 10) < 1e-6 and abs(e.CenterOfMass.x) < 1e-6),
        named(hole.Shape, "Edges", lambda e: abs(e.CenterOfMass.z - 15) < 1e-6 and e.Length > 40),
    ]
    chamfer = body.newObject("PartDesign::Chamfer", "Rim")
    chamfer.Base, chamfer.Size = (hole, edges), 1.0
    knob = body.newObject("PartDesign::AdditiveBox", "Knob")
    knob.Length = knob.Width = knob.Height = 3
    knob.Placement.Base = V(30, 30, 9)
    lid = doc.addObject("PartDesign::Body", "Lid")
    lid.Placement.Base = V(0, 80, 0)
    lid_plan = lid.newObject("Sketcher::SketchObject", "LidPlan")
    ring(lid_plan, 0, 0, 6)
    lid_plan.setExpression("Placement.Base.z", "Knob.Height")
    post = lid.newObject("PartDesign::Pad", "Post")
    post.Profile, post.Length = lid_plan, 4
    doc.recompute()
    timeline_ops.settle(doc)
    steps = [boss, hole, chamfer, knob, body, post, lid]
    if not all(one.isValid() for one in steps):
        bad("the design is not sound before the change: %s" % [o.Name for o in steps if not o.isValid()])

    def volumes():
        return [round(one.Shape.Volume, 2) for one in (body, lid)]

    before, count, real = volumes(), {}, timeline_ops._computed_again

    def counted(obj):
        count[obj.Name] = count.get(obj.Name, 0) + 1
        return real(obj)

    timeline_ops._computed_again = counted
    try:
        if how == "delete":
            timeline_ops.delete(doc, [plan.Name])
        else:
            timeline_ops.suppress(doc, [boss.Name])
    finally:
        timeline_ops._computed_again = real
    wrong = []
    if how == "delete" and ("Invalid" not in boss.State or "Knob" not in count):
        wrong.append("no step stands behind one in error: %s" % count)
    if how == "delete" and not (sketch_kept.kept(hole_plan) and hole_plan.isValid()):
        wrong.append("the hole's sketch did not stay where it lay")
    if not chamfer.isValid() or len(chamfer.Base[1]) != 1:
        wrong.append("the chamfer did not go on with the plate's edge: %s" % (chamfer.Base,))
    got = volumes()
    for one in doc.Objects:
        one.touch()
    timeline_ops.recompute(doc)
    meant = volumes()
    # (a sketch that lost its face and a step that lost an edge are computed in vain first)
    helped = ("HolePlan", "Rim")
    twice = {n: k for n, k in count.items() if k > (2 if n in helped else 1)}
    doc.undo()
    timeline_ops.recompute_kept(doc)
    if sketch_kept.kept(hole_plan) or len(chamfer.Base[1]) != 2:
        wrong.append("after the Undo the picks are not as they were")
    return twice, wrong, got, meant, volumes(), before


def compare(later=lambda doc: None):
    """[what differs]."""
    doc, made = design("Red")
    before = facts(made)
    change(made, True)
    if "Invalid" not in made["rounding"].State:
        bad("the rounding did not fail")
    later(doc)
    got = facts(made)
    left = [o.Name for o in doc.Objects if "Touched" in o.State and "Invalid" not in o.State]
    plain, same = design("Plain")
    without(same)
    change(same, False)
    later(plain)
    want = facts(same)
    wrong = []
    for key in want:
        moved = "" if want[key] != before.get(key) else " (same as before the change)"
        if got.get(key) != want[key]:
            wrong.append(key)
            one, two = got.get(key), want[key]
            if isinstance(two, dict):
                one, two = ({k: v for k, v in x.items() if one.get(k) != two.get(k)} for x in (one, two))
            print("\nDIFF %s: %s, should be %s" % (key, one, two), flush=True)
        else:
            print("\nok %s%s" % (key, moved), flush=True)
    print("\nLEFT %s" % left, flush=True)
    return wrong, left


def main():
    from fission180 import timeline_ops

    timeline_ops.install_guard()
    if os.environ.get("RED_USERS_OFF"):  # (to see that this check notices it)
        from fission180 import left_out

        left_out.catch_up = lambda *_a: []
    try:
        wrong, left = compare()
        if wrong:
            bad("not worked out beside a red step: %s" % ", ".join(wrong))
        there, meant = held("HeldRed", True), held("HeldPlain", False)
        print("\njoined to the body: %s, should be %s" % (there, meant), flush=True)
        if there != meant or abs(meant[0] - 30) > 1e-6:
            bad("what is joined to a body with a red step does not follow it: %s, should be %s" % (there, meant))
        for drawn in (True, False):
            there, meant = outlined("OutlineRed", True, drawn), outlined("OutlinePlain", False, drawn)
            print("\nthe outline of a step: %s, should be %s" % (there, meant), flush=True)
            if there != meant:
                bad("a step after a red one is made from the outline its sketch had before: %s, should be %s" % (there, meant))
        there, meant = between()
        print("\ncomputed one by one: %s, should be %s" % (there, meant), flush=True)
        if there != meant:
            bad("a design settled while it is computed step by step stays out of date: %s, should be %s" % (there, meant))
        there, meant = across()
        print("\nfrom another body: %s, should be %s" % (there, meant), flush=True)
        if there != meant:
            bad("a step made from another body's sketch stays out of date: %s, should be %s" % (there, meant))
        for crossed in (False, True):
            twice, left, there, meant = once(crossed)
            print("\nbehind a sketch outside: %s, should be %s" % (there, meant), flush=True)
            if twice or left or there != meant:
                bad("computed more than once %s, left out %s, %s should be %s" % (twice, left, there, meant))
        for how in ("delete", "suppress"):
            twice, wrong, there, meant, undone, before = face_gone(how)
            print("\n%s a boss: %s, should be %s; undone %s of %s" % (how, there, meant, undone, before), flush=True)
            if twice or wrong or there != meant or undone != before:
                bad("%s a boss: computed more than once %s; %s" % (how, twice, "; ".join(wrong)))
        print("\nred step users done %d" % 1, flush=True)
    except Exception:
        bad(traceback.format_exc())
    os._exit(0)
