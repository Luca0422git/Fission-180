# SPDX-License-Identifier: LGPL-2.1-or-later
"""The operation Revolve, Sweep, Loft, Coil, Pipe, the shapes and Gear propose, and the body
they act on, when pushed into ANOTHER body (known issue fixed 2026-12-17: they looked only
at their own body, so pushed into the block beside it they stayed New Body or Join), in real
FreeCAD without a window; run by Fission180Tests/unit/test_auto_operation_freecad.py. Prints
"auto check BAD <what>" for every failed check and "auto check done <n>" at the end.

The design (numbers by hand): Home, a 10 mm cube at x 0..10, y 0..10, z 0..10 (its planes
hold every sketch and every shape's plane), and Block, a separate body x 30..50, y -10..10,
z 0..20 (8000 mm3). Each tool's solid as its dialog builds it (the same tool_shape the
dialog's preview uses), answered by extrude_bodies.auto_into / coil.auto_into:

  inside Block       a box 10 x 10 x 10 at (35, -5), a cylinder d 8 x 10, a sphere d 6, a
                     torus, a coil d 8 x 15, a gear (module 1, 10 teeth, 5 thick), a pipe
                     d 4 along a line at z 10, a revolve (ring r 2..4, z 5..15 round x 40),
                     a sweep (d 4 along x 32..48 at y -7, z 10) and a loft (d 6 at z 5 to
                     d 4 at z 15, round (33.5, 6)): Cut, Block first (each one's old rule,
                     which looked at Home only, said New Body; the coil's did not cut)
  touching Home      a box on Home's side (x 10..15): Join, Home
  touching Block     a box on Block's side (x 25..30): Join, Block (it was a New Body)
  in the air         a box at x 15..20 and a revolve round x 20: New Body

Then each Cut built as the dialog builds it ("into" for the one-step tools, Bodies "auto"
for Revolve, Sweep and Loft): Block loses the volume, Home keeps its 1000 mm3, the step is
in Block. A step without "into" (made before) stays in its plane's body.

The Gear on the Front plane: a new gear (gear.FRONT_KEY noted, as the dialog does) grows to
+Y, away from the front viewer, like a Box there; one without the note (made before, the AI
tools, scripts) grows to -Y as it always did, also read back and edited.

Components (ai_components, step rules 4): through the AI tools without a window, a shape
made while a new, empty component is active beside (or on) another component's part is a
New Body there, not a Join to that part; one inside that part still cuts it by itself
(Extrude's row 1b), and the AI goes on working in its own component after a step that cut
another component's part. A rules 3 step (a step list written before) builds as it did.
"""

import os

import FreeCAD as App
import Part

from fission180 import coil, extrude_bodies, gear, loft, pipe, primitives, revolve, sweep
from fission180 import extrude_bodies_core as core

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("auto check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _planes(body):
    return {getattr(o, "Role", ""): o for o in body.Origin.OutList}


def _body(doc, name):
    body = doc.addObject("PartDesign::Body", name)
    body.Label = name
    return body


def _box(body, x, y, sx, sy, h):
    ref = (_planes(body)["XY_Plane"], "")
    options = {"x": x, "y": y, "length": sx, "width": sy, "height": h, "operation": "new_body"}
    return primitives.make("box", ref, options)


def _sketch(body, role, z=0.0):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(_planes(body)[role], "")]
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(V(0, 0, z), App.Rotation())
    return sk


def _rect(sk, x0, y0, x1, y1):
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        sk.addGeometry(Part.LineSegment(a, b))


def _design(name):
    doc = App.newDocument(name)
    home = _body(doc, "Home")
    _box(home, 0.0, 0.0, 10.0, 10.0, 10.0)
    block = _body(doc, "Block")
    _box(block, 30.0, -10.0, 20.0, 20.0, 20.0)
    doc.recompute()
    return doc, home, block


def _answer(doc, tool):
    operation, into, joinable = extrude_bodies.auto_into(doc, tool)
    return operation, [b.Label for b in into], [b.Label for b in joinable]


def _check(doc, tag, tool, want_op, want_first, old=None):
    operation, into, joinable = _answer(doc, tool)
    first = None
    if operation == "cut":
        first = into[0] if into else None
    elif operation == "join":
        first = joinable[0] if joinable else None
    _print(
        (operation, first) == (want_op, want_first),
        "%s: %s %s, expected %s %s (into %s, touches %s)"
        % (tag, operation, first, want_op, want_first, into, joinable),
    )
    if old is not None:
        _print(old != want_op, "%s: the old rule said %s (Home only)" % (tag, old))


def _volume(body):
    return body.Shape.Volume if not body.Shape.isNull() else 0.0


def shapes():
    """Box, Cylinder, Sphere, Torus: the answer, and the Cut built in Block."""
    doc, home, block = _design("auto_shapes")
    ref = (_planes(home)["XY_Plane"], "")
    base = primitives.base_shape(home)
    cases = (
        ("box", {"x": 35.0, "y": -5.0, "length": 10.0, "width": 10.0, "height": 10.0}),
        ("cylinder", {"x": 40.0, "y": 0.0, "diameter": 8.0, "height": 10.0}),
        ("sphere", {"x": 40.0, "y": 0.0, "diameter": 6.0}),
        ("torus", {"x": 40.0, "y": 0.0, "inner_diameter": 8.0, "torus_diameter": 2.0}),
    )
    for kind, options in cases:
        if kind in ("sphere", "torus"):
            ref_z = (_planes(home)["XY_Plane"], "")
            options = dict(options)
            tool = primitives.tool_shape(kind, ref_z, dict(options, operation="join"))
            tool.translate(V(0, 0, 10))  # (the dialog's sphere and torus sit on the plane)
        else:
            tool = primitives.tool_shape(kind, ref, dict(options, operation="join"))
        old = primitives.auto_operation(base, tool)
        _check(doc, "%s inside Block" % kind, tool, "cut", "Block", old)
    # the box, built as the dialog builds it: Cut, into Block
    options = dict(cases[0][1], operation="cut", into=block.Name)
    step = primitives.make("box", ref, options)
    doc.recompute()
    _print(primitives.owner_body(step) is block, "box Cut: the step is in Block")
    _print(
        abs(_volume(block) - 7000.0) < 1e-6, "box Cut: Block %.3f, expected 7000" % _volume(block)
    )
    _print(abs(_volume(home) - 1000.0) < 1e-6, "box Cut: Home keeps 1000 (%.3f)" % _volume(home))
    _kind, _ref, back = primitives.read(step)
    _print(back.get("into") == block.Name, "box Cut: read back into %s" % back.get("into"))
    primitives.update(step, options=dict(back, height=5.0))
    doc.recompute()
    _print(
        primitives.owner_body(step) is block and abs(_volume(block) - 7500.0) < 1e-6,
        "box Cut edited to 5 high stays in Block (%.3f)" % _volume(block),
    )
    # touching Home's side: Join Home; touching Block's side: Join Block (a New Body before)
    tool = primitives.tool_shape("box", ref, {"x": 10.0, "y": 0.0, "length": 5.0, "width": 5.0})
    _check(doc, "box beside Home", tool, "join", "Home")
    near = {"x": 25.0, "y": -2.5, "length": 5.0, "width": 5.0, "height": 5.0}
    tool = primitives.tool_shape("box", ref, near)
    _check(doc, "box beside Block", tool, "join", "Block", primitives.auto_operation(base, tool))
    op, into, joinable = extrude_bodies.auto_into(doc, tool)
    body = core.one_body(op, home, into, joinable)
    _print(body is block, "box beside Block: the Join goes into %s" % getattr(body, "Label", body))
    before = _volume(block)
    joined = primitives.make("box", ref, dict(near, operation="join", into=block.Name))
    doc.recompute()
    _print(
        primitives.owner_body(joined) is block and abs(_volume(block) - before - 125.0) < 1e-6,
        "box Join into Block: %.3f more" % (_volume(block) - before),
    )
    tool = primitives.tool_shape("box", ref, {"x": 15.0, "y": 0.0, "length": 5.0, "width": 5.0})
    _check(doc, "box in the air", tool, "new_body", None)
    # a step made before (no "into") stays in its plane's body: a Cut of Home
    old_step = primitives.make(
        "box", ref, {"x": 2.0, "y": 2.0, "length": 2, "width": 2, "height": 2, "operation": "cut"}
    )
    doc.recompute()
    _print(
        primitives.owner_body(old_step) is home and abs(_volume(home) - 992.0) < 1e-6,
        "a Cut without into stays in Home (%.3f)" % _volume(home),
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "shapes: no step in error (%s)" % bad)
    App.closeDocument(doc.Name)


def coil_gear_pipe():
    doc, home, block = _design("auto_coil")
    ref = (_planes(home)["XY_Plane"], "")
    base = primitives.base_shape(home)
    options = dict(coil.DEFAULTS)
    options.update(x=40.0, y=0.0, diameter=8.0, height=15.0, revolutions=3.0, section_size=1.0)
    full = coil.with_defaults(dict(options, operation="join"))
    operation, into, joinable = coil.auto_into(doc, ref, full)
    _print(
        operation == "cut" and [b.Label for b in into][:1] == ["Block"],
        "coil inside Block: %s %s" % (operation, [b.Label for b in into]),
    )
    _print(coil.auto_operation(base, ref, full) != "cut", "coil: the old rule did not cut")
    outside = coil.with_defaults(dict(options, x=20.0, operation="join"))
    _print(coil.auto_into(doc, ref, outside)[0] == "new_body", "coil in the air: New Body")
    before = _volume(block)
    spring = coil.make(ref, dict(options, operation="cut", into=block.Name))
    doc.recompute()
    _print(
        primitives.owner_body(spring) is block and _volume(block) < before - 1.0,
        "coil Cut in Block: %.3f less" % (before - _volume(block)),
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "coil: no step in error (%s)" % bad)
    App.closeDocument(doc.Name)
    # Gear (a design of its own: the coil's helical groove is in the gear's way)
    doc, home, block = _design("auto_gear")
    base = primitives.base_shape(home)
    ref = (_planes(home)["XY_Plane"], "")
    g = dict(gear.DEFAULTS)
    g.update(x=40.0, y=0.0, module=1.0, teeth=10, thickness=5.0, hole=0.0, fillet=0.2)
    tool = gear._tool_shape(ref, g)
    _check(doc, "gear inside Block", tool, "cut", "Block", primitives.auto_operation(base, tool))
    before = _volume(block)
    wheel = gear.make(ref, dict(g, operation="cut", into=block.Name))
    doc.recompute()
    _print(
        primitives.owner_body(wheel) is block and abs(before - _volume(block) - tool.Volume) < 1e-3,
        "gear Cut in Block: %.3f less, the gear is %.3f" % (before - _volume(block), tool.Volume),
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "gear: no step in error (%s)" % bad)
    App.closeDocument(doc.Name)
    # Pipe along a line at z 10 through Block
    doc, home, block = _design("auto_pipe")
    base = primitives.base_shape(home)
    sk = _sketch(home, "XY_Plane", 10.0)
    sk.addGeometry(Part.LineSegment(V(32, 0, 0), V(48, 0, 0)))
    doc.recompute()
    path = [(sk, "Edge1")]
    p = dict(pipe.DEFAULTS, section_size=4.0, operation="join")
    tool = pipe.tool_shape(path, p)
    _check(doc, "pipe inside Block", tool, "cut", "Block", primitives.auto_operation(base, tool))
    before = _volume(block)
    tube = pipe.make(path, dict(p, operation="cut", into=block.Name))
    doc.recompute()
    _print(
        primitives.owner_body(tube) is block and abs(before - _volume(block) - tool.Volume) < 1e-3,
        "pipe Cut in Block: %.3f less, the pipe is %.3f" % (before - _volume(block), tool.Volume),
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "pipe: no step in error (%s)" % bad)
    App.closeDocument(doc.Name)


def _ring_sketch(home, x):
    """A sketch on Home's XZ plane: a rectangle x-4..x-2, z 5..15 and a construction line
    at x (the axis): revolved, a ring r 2..4 round the upright line x, y 0."""
    sk = _sketch(home, "XZ_Plane")
    _rect(sk, x - 4.0, 5.0, x - 2.0, 15.0)
    sk.addGeometry(Part.LineSegment(V(x, 0, 0), V(x, 20, 0)), True)  # (construction)
    home.Document.recompute()
    return sk


def revolve_sweep_loft():
    doc, home, block = _design("auto_revolve")
    base = primitives.base_shape(home)
    sk = _ring_sketch(home, 40.0)
    profiles, axis = [(sk, "")], (sk, revolve.construction_lines(sk)[-1][0])
    options = revolve.options_with_defaults({"operation": "join"})
    tool = revolve.tool_shape(profiles, axis, options)
    _check(
        doc,
        "revolve inside Block",
        tool,
        "cut",
        "Block",
        revolve.auto_operation(base, profiles, axis, options),
    )
    air = _ring_sketch(home, 20.0)
    axis_air = (air, revolve.construction_lines(air)[-1][0])
    tool_air = revolve.tool_shape([(air, "")], axis_air, options)
    _check(doc, "revolve in the air", tool_air, "new_body", None)
    before = _volume(block)
    ring = revolve.make(profiles, axis, dict(options, operation="cut", bodies="auto"))
    doc.recompute()
    _print(
        abs(before - _volume(block) - tool.Volume) < 1e-3 and abs(_volume(home) - 1000.0) < 1e-6,
        "revolve Cut: Block %.3f less (the ring %.3f), Home %.3f"
        % (before - _volume(block), tool.Volume, _volume(home)),
    )
    _print(revolve.owner_body(ring) is block, "revolve Cut: the step is in Block")
    # Sweep: a circle d 4 on a plane across the path, along x 32..48 at y -7, z 10 (beside
    # the ring)
    path_sk = _sketch(home, "XY_Plane", 10.0)
    path_sk.addGeometry(Part.LineSegment(V(32, -7, 0), V(48, -7, 0)))
    prof = _sketch(home, "YZ_Plane", 32.0)
    prof.addGeometry(Part.Circle(V(-7, 10, 0), V(0, 0, 1), 2.0))
    doc.recompute()
    s_opts = sweep.options_with_defaults({"operation": "join"})
    tool = sweep.tool_shape([(prof, "")], [(path_sk, "Edge1")], [], s_opts)
    _check(
        doc,
        "sweep inside Block",
        tool,
        "cut",
        "Block",
        sweep.auto_operation(base, [(prof, "")], [(path_sk, "Edge1")], [], s_opts),
    )
    before = _volume(block)
    sweep.make([(prof, "")], [(path_sk, "Edge1")], dict(s_opts, operation="cut", bodies="auto"))
    doc.recompute()
    _print(
        abs(before - _volume(block) - tool.Volume) < 1e-2 and abs(_volume(home) - 1000.0) < 1e-6,
        "sweep Cut: Block %.3f less (the sweep %.3f)" % (before - _volume(block), tool.Volume),
    )
    # Loft: d 6 at z 5 to d 4 at z 15, round (33.5, 6) (beside the ring and the sweep)
    low = _sketch(home, "XY_Plane", 5.0)
    low.addGeometry(Part.Circle(V(33.5, 6, 0), V(0, 0, 1), 3.0))
    high = _sketch(home, "XY_Plane", 15.0)
    high.addGeometry(Part.Circle(V(33.5, 6, 0), V(0, 0, 1), 2.0))
    doc.recompute()
    l_opts = loft.options_with_defaults({"operation": "join"})
    sections = [(low, ""), (high, "")]
    tool = loft.tool_shape(sections, [], [], l_opts)
    _check(
        doc,
        "loft inside Block",
        tool,
        "cut",
        "Block",
        loft.auto_operation(base, sections, [], [], l_opts),
    )
    before = _volume(block)
    loft.make(sections, dict(l_opts, operation="cut", bodies="auto"))
    doc.recompute()
    _print(
        abs(before - _volume(block) - tool.Volume) < 1e-2 and abs(_volume(home) - 1000.0) < 1e-6,
        "loft Cut: Block %.3f less (the loft %.3f)" % (before - _volume(block), tool.Volume),
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "revolve, sweep, loft: no step in error (%s)" % bad)
    App.closeDocument(doc.Name)


def _span_y(shape):
    b = shape.BoundBox
    return round(b.YMin, 3), round(b.YMax, 3)


def gear_front():
    doc = App.newDocument("auto_gear_front")
    body = _body(doc, "Body1")
    front = (_planes(body)["XZ_Plane"], "")
    g = dict(gear.DEFAULTS)
    g.update(x=0.0, y=0.0, module=1.0, teeth=12, thickness=5.0, hole=0.0, operation="new_body")
    old = gear.make(front, g)
    doc.recompute()
    _print(
        _span_y(old.Shape) == (-5.0, 0.0), "a gear without the note: y %s" % (_span_y(old.Shape),)
    )
    noted = dict(g, x=40.0)
    noted[gear.FRONT_KEY] = True
    new = gear.make(front, noted)
    doc.recompute()
    _print(
        _span_y(new.Shape) == (0.0, 5.0),
        "a new gear on the Front plane: y %s (+Y)" % (_span_y(new.Shape),),
    )
    tool = gear._tool_shape(front, noted)
    _print(_span_y(tool) == (0.0, 5.0), "its preview solid: y %s" % (_span_y(tool),))
    c = new.Shape.BoundBox.Center
    _print(abs(c.x - 40.0) < 1e-6 and abs(c.z) < 1e-6, "it lies where it was put (%s)" % c)
    ref, back = gear.read(new)
    _print(
        abs(back["thickness"] - 5.0) < 1e-9 and back.get(gear.FRONT_KEY),
        "read back: thickness %s" % back["thickness"],
    )
    gear.update(new, options=dict(back, thickness=-3.0))
    doc.recompute()
    _print(_span_y(new.Shape) == (-3.0, 0.0), "a thickness of -3: y %s" % (_span_y(new.Shape),))
    _ref, back_old = gear.read(old)
    gear.update(old, options=dict(back_old, thickness=8.0))
    doc.recompute()
    _print(
        _span_y(old.Shape) == (-8.0, 0.0),
        "the old gear edited to 8 keeps its side: y %s" % (_span_y(old.Shape),),
    )
    top = (_planes(body)["XY_Plane"], "")
    on_top = gear.make(top, dict(noted, x=80.0))
    doc.recompute()
    zb = on_top.Shape.BoundBox
    _print(
        (round(zb.ZMin, 3), round(zb.ZMax, 3)) == (0.0, 5.0), "a new gear on the Top plane: z 0..5"
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "gears: no step in error (%s)" % bad)
    App.closeDocument(doc.Name)


AI_STEPS = (
    # (step, what the step builds when it is inside Block)
    {
        "op": "sf_primitive",
        "id": "b1",
        "kind": "box",
        "plane": "XY",
        "x": 32,
        "y": -8,
        "length": 4,
        "width": 4,
        "height": 4,
    },
    {"op": "sketch", "id": "s3", "plane": "XZ", "geometry": [{"rect": [42, 5, 46, 9]}]},
    {
        "op": "sf_revolve",
        "id": "r1",
        "profile": "s3",
        "type": "full",
        "axis": {"sketch": "s3", "construction": [[40, 0], [40, 20]]},
    },
    {
        "op": "sf_coil",
        "id": "c1",
        "plane": "XY",
        "x": 44,
        "y": -7,
        "diameter": 4,
        "revolutions": 3,
        "height": 12,
        "section_size": 1,
    },
    {
        "op": "sf_path_sketch",
        "id": "p1",
        "plane": "XZ",
        "segments": [{"line": [[32, 15], [48, 15]]}],
    },
    {"op": "sf_pipe", "id": "pp", "path": {"sketch": "p1", "edge": 1}, "section_size": 3},
)
AI_MADE = ("b1", "r1", "c1", "pp")


def ai_steps():
    """The AI tools' steps (the step language): "operation" auto with rules 2 (what the AI
    tools build with since 2026-12-17: ai/ops/step_rules.py) looks at every shown body, as
    the dialogs do: a box, a revolve, a coil and a pipe made from Home's planes inside Block
    cut Block and are made in it. Without rules (the golden models, step lists written
    before) the same steps make new bodies, as they always did."""
    from fission180.ai.ops import core, step_rules

    _print(
        step_rules.with_rules({"op": "x"})["rules"] == step_rules.RULES, "AI calls: newest rules"
    )
    for rules in (1, 2):
        doc = App.newDocument("auto_ai_%d" % rules)
        builder = core.Builder(doc)

        def run(step):
            builder.run(dict(step, rules=rules) if rules > 1 else dict(step))
            doc.recompute()

        run({"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
        run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 10})
        run({"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"rect": [30, -10, 50, 10]}]})
        run({"op": "extrude", "id": "e2", "profile": "s2", "distance": 20, "operation": "new_body"})
        home = primitives.owner_body(builder.objects["e1"])
        block = primitives.owner_body(builder.objects["e2"])
        for step in AI_STEPS:
            run({"op": "use_body", "step": "e1"})
            before = _volume(block)
            run(step)
            if step["id"] not in AI_MADE:
                continue
            made = builder.objects[step["id"]]
            inside = primitives.owner_body(made) is block and _volume(block) < before - 1.0
            want = rules >= 2
            _print(
                inside == want,
                "AI %s with rules %d: %s (Block %.3f less, in %s)"
                % (
                    step["op"],
                    rules,
                    "cuts Block" if want else "a new body",
                    before - _volume(block),
                    primitives.owner_body(made).Label,
                ),
            )
        _print(abs(_volume(home) - 1000.0) < 1e-6, "AI rules %d: Home keeps 1000" % rules)
        bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        _print(not bad, "AI rules %d: no step in error (%s)" % (rules, bad))
        App.closeDocument(doc.Name)


_HOST = []


def _call(tool, args):
    """One AI tool call as an AI app's arrives (fission180/ai/headless.py): (text, error)."""
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def _component_volume(doc, label):
    from fission180 import components

    part = [p for p in components.list_components(doc) if p.Label == label][0]
    return sum(_volume(b) for b in components.bodies_in(doc, part))


def _working_in(doc):
    """The component the AI works in now (the label of its body's component)."""
    from fission180 import components

    body = _HOST[0].find_body(doc)
    part = components.container_of(body) if body is not None else None
    return part.Label if part is not None else "(the design)"


def ai_components():
    """A step made while a component is active stays in it (step rules 4; CI scenario
    ai_plan_approach, 2026-12-18), through the AI tools without a window, as an AI app's
    calls arrive. Base holds a plate x -20..20, y -20..20, z 0..5 (8000 mm3); each new
    component is the active one, empty, when its first shape is made:

      Wheel    a box beside the plate (x 20..40, touching its side): a New Body in Wheel
               (rules 3 joined it to Base's plate without the window)
      Spinner  a revolve sitting on the plate (r 10, z 5..8): a New Body in Spinner
      Disc     a cylinder d 30 x 4 inside the plate: Cut from Base's plate by itself (Extrude's
               row 1b, more than half inside another component's part), the answer naming
               Base; the next box goes into Disc (rules 3 went on in Base's body)
      Pin      an extrude given Cut, Bodies auto, into the plate: the next box goes into Pin

    Then the same beside-box as a rules 3 step (a step list written before): joined to the
    plate, as it always was."""
    import math

    from fission180 import components
    from fission180.ai.ops import core as ai_core

    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    _call("new_design", {"name": "AutoComponents"})
    doc = App.ActiveDocument
    _call("new_component", {"label": "Base"})
    _call(
        "primitive",
        {"kind": "box", "plane": "XY", "x": -20, "y": -20, "length": 40, "width": 40, "height": 5},
    )
    _print(abs(_component_volume(doc, "Base") - 8000.0) < 1e-6, "components: Base's plate")

    _call("new_component", {"label": "Wheel"})
    text, error = _call(
        "primitive",
        {"kind": "box", "plane": "XY", "x": 20, "y": -20, "length": 20, "width": 40, "height": 5},
    )
    _print(
        not error
        and abs(_component_volume(doc, "Wheel") - 4000.0) < 1e-6
        and abs(_component_volume(doc, "Base") - 8000.0) < 1e-6,
        "components: a box beside another component's plate is a New Body in the active, empty "
        "component (Wheel %.1f, Base %.1f): %s"
        % (_component_volume(doc, "Wheel"), _component_volume(doc, "Base"), text[-160:]),
    )
    _print("New Body" in text, "components: ... and the answer says New Body: %s" % text[-160:])
    _print(
        _working_in(doc) == "Wheel", "components: ... the AI works in Wheel (%s)" % _working_in(doc)
    )

    _call("new_component", {"label": "Spinner"})
    _call("create_sketch", {"plane": "XZ", "geometry": [{"rect": [0, 5, 10, 8]}]})
    sketch = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    text, error = _call("revolve", {"profile": sketch.Name, "axis": "Z"})
    want = math.pi * 100.0 * 3.0
    _print(
        not error
        and abs(_component_volume(doc, "Spinner") - want) < 1e-3
        and abs(_component_volume(doc, "Base") - 8000.0) < 1e-6,
        "components: a revolve sitting on another component's plate is a New Body in the active "
        "component (Spinner %.1f of %.1f, Base %.1f): %s"
        % (_component_volume(doc, "Spinner"), want, _component_volume(doc, "Base"), text[-160:]),
    )

    _call("new_component", {"label": "Disc"})
    text, error = _call(
        "primitive",
        {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 30, "height": 4},
    )
    hole = math.pi * 225.0 * 4.0
    _print(
        not error and abs(_component_volume(doc, "Base") - (8000.0 - hole)) < 1e-3,
        "components: a cylinder inside another component's plate cuts it by itself (row 1b; "
        "Base %.1f): %s" % (_component_volume(doc, "Base"), text[-200:]),
    )
    _print(
        "of component Base" in text,
        "components: ... and the answer names the plate's component: %s" % text[-200:],
    )
    _print(
        _working_in(doc) == "Disc",
        "components: ... the AI still works in Disc (%s)" % _working_in(doc),
    )
    text, error = _call(
        "primitive", {"kind": "box", "plane": "XY", "x": 100, "length": 5, "width": 5, "height": 5}
    )
    _print(
        not error and abs(_component_volume(doc, "Disc") - 125.0) < 1e-6,
        "components: ... so the next box goes into Disc (Disc %.1f, Base %.1f)"
        % (_component_volume(doc, "Disc"), _component_volume(doc, "Base")),
    )

    _call("new_component", {"label": "Pin"})
    _call("create_sketch", {"plane": "XY", "geometry": [{"circle": [17, 17, 2]}]})
    sketch = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    before = _component_volume(doc, "Base")
    text, error = _call(
        "extrude", {"profile": sketch.Name, "distance": 3, "operation": "cut", "bodies": "auto"}
    )
    _print(
        not error and abs(before - _component_volume(doc, "Base") - math.pi * 12.0) < 1e-3,
        "components: an extrude given Cut cuts the plate (Base %.2f less): %s"
        % (before - _component_volume(doc, "Base"), text[-160:]),
    )
    _print(
        _working_in(doc) == "Pin",
        "components: ... the AI still works in Pin (%s)" % _working_in(doc),
    )
    text, error = _call(
        "primitive", {"kind": "box", "plane": "XY", "x": 120, "length": 5, "width": 5, "height": 5}
    )
    _print(
        not error and abs(_component_volume(doc, "Pin") - 125.0) < 1e-6,
        "components: ... so the next box goes into Pin (Pin %.1f)" % _component_volume(doc, "Pin"),
    )
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    _print(not bad, "components: no step in error (%s)" % bad)

    # A step list written before (rules 3) builds what it built: without the window the box
    # beside the plate is joined to it, and the plate's body is the one worked in after it.
    base = [p for p in components.list_components(doc) if p.Label == "Base"][0]
    plate = components.bodies_in(doc, base)[0]
    old = components.new_component(doc, "Old")
    old_body = components.new_body_in(doc, old)
    builder = ai_core.Builder.attach(doc, old_body)
    before = _volume(plate)
    builder.run(
        {
            "op": "sf_primitive",
            "id": "old_box",
            "kind": "box",
            "plane": "XY",
            "x": -20,
            "y": 20,
            "length": 40,
            "width": 10,
            "height": 5,
            "rules": 3,
        }
    )
    doc.recompute()
    _print(
        abs(_volume(plate) - before - 2000.0) < 1e-6 and builder.body is plate,
        "components: rules 3 still joins the plate (+%.1f) and works on in it (%s)"
        % (_volume(plate) - before, builder.body.Label),
    )
    App.closeDocument(doc.Name)


def ai_extrude_bodies():
    """The 2026-12-20 report: "with body A active, extrude(operation="join") from a new
    sketch whose solid overlaps a different body B made a new body ('Body8') instead of
    joining". Step rules 7: the AI's extrude acts on the shown bodies it reaches, as the
    Extrude dialog's Bodies row starts. A (x 0..10) and B (x 30..40), 10 x 10 x 5 each."""
    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=False)

    def call(tool, args):
        return headless.call(tool, args, host)

    call("new_design", {"name": "AutoExtrudeBodies"})
    for name, x in (("A", 0), ("B", 30)):
        call("create_sketch", {"plane": "XY", "geometry": [{"rect": [x, 0, x + 10, 10]}]})
        sketch = App.ActiveDocument.Objects[-1].Name
        call("extrude", {"profile": sketch, "distance": 5, "operation": "new_body", "name": name})
    doc = App.ActiveDocument
    a, b = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][:2]
    call("activate", {"target": a.Name})
    # a 10 x 6 x 5 block at z 2 overlapping B by 5 x 6 x 3: B grows by 300 - 90 = 210
    call("create_sketch", {"plane": "XY", "offset": 2, "geometry": [{"rect": [35, 2, 45, 8]}]})
    got = call("extrude", {"profile": doc.Objects[-1].Name, "distance": 5, "operation": "join"})
    count = len([o for o in doc.Objects if o.TypeId == "PartDesign::Body"])
    _print(
        not got["is_error"] and count == 2 and abs(b.Shape.Volume - 710.0) < 1e-6,
        "join with A active into B: B %.1f mm3 (710), %d bodies (2): %s"
        % (b.Shape.Volume, count, got["text"][:200]),
    )
    _print(abs(a.Shape.Volume - 500.0) < 1e-6, "join into B: A keeps 500 (%.1f)" % a.Shape.Volume)
    # a cut through B with A active: B loses 2 x 2 x 5 = 20
    call("activate", {"target": a.Name})
    call("create_sketch", {"plane": "XY", "offset": 5, "geometry": [{"rect": [31, 1, 33, 3]}]})
    got = call(
        "extrude",
        {"profile": doc.Objects[-1].Name, "distance": 5, "flip": True, "operation": "cut"},
    )
    _print(
        not got["is_error"] and abs(b.Shape.Volume - 690.0) < 1e-6,
        "cut with A active through B: B %.1f mm3 (690): %s" % (b.Shape.Volume, got["text"][:200]),
    )
    # a join in the air: a new body, and the answer says why
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [60, 0, 65, 5]}]})
    got = call(
        "extrude",
        {"profile": doc.Objects[-1].Name, "distance": 5, "operation": "join", "name": "Loose"},
    )
    count = len([o for o in doc.Objects if o.TypeId == "PartDesign::Body"])
    _print(
        not got["is_error"] and count == 3 and "reached no shown body" in got["text"],
        "join in the air: a new body, said (%d bodies): %s" % (count, got["text"][:300]),
    )
    # the first solid of an empty body (new_body) goes into it, even touching B
    call("new_body", {})
    empty = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][-1]
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [40, 0, 45, 10]}]})
    got = call("extrude", {"profile": doc.Objects[-1].Name, "distance": 5})
    _print(
        not got["is_error"]
        and abs(empty.Shape.Volume - 250.0) < 1e-6
        and abs(b.Shape.Volume - 690.0) < 1e-6,
        "an empty body's first extrude touching B fills it: %.1f mm3 (250), B %.1f (690)"
        % (empty.Shape.Volume, b.Shape.Volume),
    )
    App.closeDocument(doc.Name)


def main():
    for check in (
        shapes,
        coil_gear_pipe,
        revolve_sweep_loft,
        gear_front,
        ai_steps,
        ai_components,
        ai_extrude_bodies,
    ):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s stopped: %s" % (check.__name__, exc))
    print("auto check done %d" % _count[0], flush=True)
