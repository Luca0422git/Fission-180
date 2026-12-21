# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tools' steps on the Front plane (XZ) build what the matching dialog builds (step
rules 6, fission180/ai/ops/step_rules.py; Luca, 2026-12-18: "Yes match the dialogs"), in real
FreeCAD without a window; run by Fission180Tests/unit/test_ai_front_plane_freecad.py. Prints
"front ai BAD <what>" for every failed check and "front ai done <n>" at the end.

Each case builds a step of rules 6 with the step language (what an AI tool call runs) in one
design, and in another the same thing the way its dialog builds it (the module calls the
dialog makes, with the note the dialog gives a new step: the Extrude / Rib dialog marks the
sketch, extrude.adopt_fusion_side; an Offset Plane, Box, Cylinder or Coil notes "front"; a Gear
gear.FRONT_KEY), then compares the solids (volume, exact box, nothing of one outside the
other) or the planes. Numbers by hand: plus is +Y on XZ, so a 5 mm extrude of a sketch on XZ
lies at y 0..5, an offset of 5 puts the sketch at y 5, a box at x 2, y 3 (4 x 5, 10 high) at
X 2..6, Z 3..8, Y 0..10. The same steps without rules (every golden model, every step list
written before) still build FreeCAD's way, -Y."""

import FreeCAD as App
import Part

from fission180 import coil, construct, extrude, gear, primitives, rib

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("front ai %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _box(shape):
    b = shape.optimalBoundingBox(False, False)
    return [round(v, 4) + 0.0 for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]


def _same(a, b, tol=1e-5):
    """True when two solids are the same solid: volume, exact box, no piece of either one
    outside the other."""
    try:
        if abs(a.Volume - b.Volume) > tol * max(1.0, a.Volume):
            return False
        if any(abs(x - y) > 1e-4 for x, y in zip(_box(a), _box(b))):
            return False
        return a.cut(b).Volume < tol * max(1.0, a.Volume) and b.cut(a).Volume < tol * max(
            1.0, a.Volume
        )
    except Exception:
        return False


def _ai(name, steps, rules=6):
    """A design built with the step language: [steps], each of `rules`."""
    from fission180.ai.ops import core

    doc = App.newDocument(name)
    builder = core.Builder(doc)
    for step in steps:
        step = dict(step)
        if rules is not None:
            step["rules"] = rules
        builder.run(step)
        doc.recompute()
    return doc, builder


def _plane(body, role="XZ_Plane"):
    return [o for o in body.Origin.OutList if getattr(o, "Role", "") == role][0]


def _dialog_doc(name):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    return doc, body


def _dialog_sketch(body, rect, support=None):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(support or _plane(body), "")]
    sk.MapMode = "FlatFace"
    x0, y0, x1, y1 = rect
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        sk.addGeometry(Part.LineSegment(a, b))
    body.Document.recompute()
    return sk


def _extrude_options(**more):
    options = {
        "operation": "new_body",
        "direction": "one_side",
        "extent": "distance",
        "distance": 5.0,
        "distance2": 5.0,
        "taper": 0.0,
        "extent2": "distance",
        "taper2": 0.0,
        "measurement": "whole",
        "start": "profile",
        "start_offset": 0.0,
    }
    options.update(more)
    return options


def _dialog_extrude(body, sketch, **more):
    """What the Extrude dialog builds: the sketch marked Fusion's way on first use, then the
    options as typed."""
    extrude.adopt_fusion_side(sketch)
    feature = extrude.make(body, sketch, _extrude_options(**more))
    body.Document.recompute()
    return feature


def _close(*docs):
    for doc in docs:
        try:
            App.closeDocument(doc.Name)
        except Exception:
            pass


def extrudes():
    cases = (
        ("one side 5", {"distance": 5}, {"distance": 5.0}, [0, 0, 0, 20, 5, 10]),
        (
            "two sides 3 / 7",
            {"direction": "two_sides", "distance": 3, "distance2": 7},
            {"direction": "two_sides", "distance": 3.0, "distance2": 7.0},
            [0, -7, 0, 20, 3, 10],
        ),
        (
            "start offset 2",
            {"distance": 5, "start": "offset", "start_offset": 2},
            {"distance": 5.0, "start": "offset", "start_offset": 2.0},
            [0, 2, 0, 20, 7, 10],
        ),
        ("flip", {"distance": 5, "flip": True}, {"distance": -5.0}, [0, -5, 0, 20, 0, 10]),
    )
    for tag, step_more, dialog_more, want in cases:
        sketch = {"op": "sketch", "id": "s1", "plane": "XZ", "geometry": [{"rect": [0, 0, 20, 10]}]}
        step = {"op": "extrude", "id": "e1", "profile": "s1", "operation": "new_body"}
        step.update(step_more)
        doc, builder = _ai("front_ai_e", [sketch, step])
        ai = builder.objects["e1"].Shape
        ddoc, body = _dialog_doc("front_dlg_e")
        dialog = _dialog_extrude(body, _dialog_sketch(body, (0, 0, 20, 10)), **dialog_more).Shape
        _print(
            _same(ai, dialog),
            "extrude %s: the AI's is the dialog's (%s / %s)" % (tag, _box(ai), _box(dialog)),
        )
        _print(_box(ai) == want, "extrude %s: y %s, by hand %s" % (tag, _box(ai)[1::3], want[1::3]))
        _close(doc, ddoc)
    # rules 1 (a golden model, a step list written before): FreeCAD's way, -Y
    doc, builder = _ai(
        "front_ai_r1",
        [
            {"op": "sketch", "id": "s1", "plane": "XZ", "geometry": [{"rect": [0, 0, 20, 10]}]},
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5},
        ],
        rules=None,
    )
    _print(
        _box(builder.objects["e1"].Shape)[1::3] == [-5, 0],
        "extrude without rules: y -5..0, as before",
    )
    _close(doc)


def offsets():
    # a sketch offset 5 from XZ: the AI's at y +5, the dialog's on an Offset Plane of 5
    doc, builder = _ai(
        "front_ai_o",
        [
            {
                "op": "sketch",
                "id": "s1",
                "plane": "XZ",
                "offset": 5,
                "geometry": [{"rect": [0, 0, 20, 10]}],
            },
            {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5, "operation": "new_body"},
            {
                "op": "sf_curves",
                "id": "c1",
                "plane": "XZ",
                "offset": 5,
                "curves": [{"line": [0, 0, 10, 0]}],
            },
            {
                "op": "construct",
                "id": "p1",
                "preset": "OffsetPlane",
                "refs": [{"plane": "XZ"}],
                "values": {"distance": 10},
            },
        ],
    )
    sk = builder.objects["s1"]
    _print(
        abs(sk.getGlobalPlacement().Base.y - 5.0) < 1e-9,
        "sketch offset 5 from XZ: y %g" % sk.getGlobalPlacement().Base.y,
    )
    curves = builder.objects["c1"]
    _print(
        abs(curves.getGlobalPlacement().Base.y - 5.0) < 1e-9,
        "sf_curves offset 5 from XZ: y %g" % curves.getGlobalPlacement().Base.y,
    )
    ddoc, body = _dialog_doc("front_dlg_o")
    plane = construct.make(
        body, "OffsetPlane", [(_plane(body), "")], {"distance": 5.0, "front": True}
    )
    ddoc.recompute()
    dialog = _dialog_extrude(body, _dialog_sketch(body, (0, 0, 20, 10), plane), distance=5.0).Shape
    ai = builder.objects["e1"].Shape
    _print(
        _same(ai, dialog),
        "extrude of a sketch offset 5: the AI's is the dialog's (%s / %s)"
        % (_box(ai), _box(dialog)),
    )
    _print(
        _box(ai)[1::3] == [5, 10], "extrude of a sketch offset 5 from XZ: y %s" % (_box(ai)[1::3],)
    )
    p_ai = builder.objects["p1"]
    p_dlg = construct.make(
        body, "OffsetPlane", [(_plane(body), "")], {"distance": 10.0, "front": True}
    )
    ddoc.recompute()
    _print(
        p_ai.Placement.isSame(p_dlg.Placement, 1e-9) and abs(p_ai.Placement.Base.y - 10.0) < 1e-9,
        "offset plane 10 from XZ: the AI's at y %g, the dialog's at y %g"
        % (p_ai.Placement.Base.y, p_dlg.Placement.Base.y),
    )
    _close(doc, ddoc)
    doc, builder = _ai(
        "front_ai_o1",
        [
            {
                "op": "sketch",
                "id": "s1",
                "plane": "XZ",
                "offset": 5,
                "geometry": [{"rect": [0, 0, 20, 10]}],
            }
        ],
        rules=None,
    )
    _print(
        abs(builder.objects["s1"].getGlobalPlacement().Base.y + 5.0) < 1e-9,
        "sketch offset 5 without rules: y -5, as before",
    )
    _close(doc)


def shapes():
    """Box, Cylinder, Coil: the dialog places them by clicks in the Front plane's turned frame
    (its y is -Z), so the same box there has y -3 and sy -1; the AI's x / y stay X / Z."""
    ai_steps = [
        {
            "op": "sf_primitive",
            "id": "b1",
            "kind": "box",
            "plane": "XZ",
            "x": 2,
            "y": 3,
            "length": 4,
            "width": 5,
            "height": 10,
            "operation": "new_body",
        },
        {
            "op": "sf_primitive",
            "id": "c1",
            "kind": "cylinder",
            "plane": "XZ",
            "x": 20,
            "y": 3,
            "diameter": 4,
            "height": 10,
            "operation": "new_body",
        },
        {
            "op": "sf_coil",
            "id": "k1",
            "plane": "XZ",
            "x": 40,
            "y": 0,
            "diameter": 10,
            "height": 30,
            "revolutions": 3,
            "section_size": 1,
            "operation": "new_body",
        },
        {
            "op": "sf_gear",
            "id": "g1",
            "plane": "XZ",
            "x": 80,
            "y": 5,
            "module": 1,
            "teeth": 12,
            "thickness": 5,
            "hole": 0,
            "operation": "new_body",
        },
    ]
    doc, builder = _ai("front_ai_s", ai_steps)
    ddoc, body = _dialog_doc("front_dlg_s")
    ref = (_plane(body), "")
    box = primitives.make(
        "box",
        ref,
        {
            "x": 2,
            "y": -3,
            "sy": -1.0,
            "length": 4,
            "width": 5,
            "height": 10,
            "operation": "new_body",
            "front": True,
        },
    )
    cyl = primitives.make(
        "cylinder",
        ref,
        {"x": 20, "y": -3, "diameter": 4, "height": 10, "operation": "new_body", "front": True},
    )
    options = dict(coil.DEFAULTS)
    options.update(
        x=40.0,
        y=0.0,
        diameter=10.0,
        height=30.0,
        revolutions=3.0,
        section_size=1.0,
        operation="new_body",
        front=True,
    )
    spring = coil.make(ref, options)
    g = dict(gear.DEFAULTS)
    g.update(x=80.0, y=5.0, module=1.0, teeth=12, thickness=5.0, hole=0.0, operation="new_body")
    g[gear.FRONT_KEY] = True
    wheel = gear.make(ref, g)
    ddoc.recompute()
    for key, dialog, want in (
        ("b1", box, [2, 0, 3, 6, 10, 8]),
        ("c1", cyl, [18, 0, 1, 22, 10, 5]),
        ("k1", spring, None),
        ("g1", wheel, None),
    ):
        ai = builder.objects[key].Shape
        _print(
            _same(ai, dialog.Shape, 1e-4),
            "%s: the AI's is the dialog's (%s / %s)" % (key, _box(ai), _box(dialog.Shape)),
        )
        if want is not None:
            _print(_box(ai) == want, "%s: %s, by hand %s" % (key, _box(ai), want))
        else:
            _print(
                _box(ai)[1] > -1.0 and _box(ai)[4] > 4.0,
                "%s grows to +Y (%s)" % (key, _box(ai)[1::3]),
            )
    kind, _r, saved = primitives.read(builder.objects["b1"])
    _print(saved.get("front") is True, "the AI's box notes front, as the dialog's")
    # an AI edit of its box: y 1 is still the plane's Z
    builder.run(
        {"op": "sf_primitive_edit", "target": "b1", "set": {"y": 1, "height": 6}, "rules": 6}
    )
    doc.recompute()
    _print(
        _box(builder.objects["b1"].Shape) == [2, 0, 1, 6, 6, 6],
        "the AI's box edited to y 1, 6 high: %s" % _box(builder.objects["b1"].Shape),
    )
    _close(doc, ddoc)
    doc, builder = _ai("front_ai_s1", ai_steps[:1], rules=None)
    _print(
        _box(builder.objects["b1"].Shape) == [2, -10, 3, 6, 0, 8],
        "box without rules: y -10..0, as before (%s)" % _box(builder.objects["b1"].Shape),
    )
    _close(doc)


def ribs():
    """An L bracket extruded 20 from XZ and a rib drawn on its far face (offset 20), One Side
    flipped back into the part: y 17..20 (rules 1: the golden sf_rib_one_side_flip, y -20..-17)."""
    steps = [
        {
            "op": "sketch",
            "id": "s0",
            "plane": "XZ",
            "geometry": [{"polyline": [[0, 0], [40, 0], [40, 5], [5, 5], [5, 40], [0, 40]]}],
        },
        {"op": "extrude", "id": "e1", "profile": "s0", "distance": 20},
        {
            "op": "sf_curves",
            "id": "r",
            "plane": "XZ",
            "curves": [{"line": [5, 25, 25, 5]}],
            "offset": 20,
        },
        {
            "op": "sf_rib",
            "id": "rib",
            "curves": "r",
            "thickness": 3,
            "thickness_side": "one_side",
            "flip_side": True,
        },
    ]
    doc, builder = _ai("front_ai_rib", steps)
    ai = builder.body.Shape
    ddoc, body = _dialog_doc("front_dlg_rib")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(_plane(body), "")]
    sk.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(40, 0, 0), V(40, 5, 0), V(5, 5, 0), V(5, 40, 0), V(0, 40, 0)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        sk.addGeometry(Part.LineSegment(a, b))
    ddoc.recompute()
    _dialog_extrude(body, sk, distance=20.0, operation="join")
    plane = construct.make(
        body, "OffsetPlane", [(_plane(body), "")], {"distance": 20.0, "front": True}
    )
    ddoc.recompute()
    line = body.newObject("Sketcher::SketchObject", "RibSketch")
    line.AttachmentSupport = [(plane, "")]
    line.MapMode = "FlatFace"
    line.addGeometry(Part.LineSegment(V(5, 25, 0), V(25, 5, 0)))
    ddoc.recompute()
    extrude.adopt_fusion_side(line)  # (the Rib dialog marks it: rib_ui._picks_changed)
    rib.make([(line, "Edge1")], {"thickness": 3, "thickness_side": "one_side", "flip_side": True})
    ddoc.recompute()
    dialog = body.Shape
    _print(
        _same(ai, dialog), "rib: the AI's part is the dialog's (%s / %s)" % (_box(ai), _box(dialog))
    )
    _print(
        abs(ai.Volume - 8100.0) < 1e-6 and _box(ai)[1::3] == [0, 20],
        "rib: 8100 mm3, y 0..20 (%g, %s)" % (ai.Volume, _box(ai)[1::3]),
    )
    _close(doc, ddoc)


def plastic():
    """The plastic tools' sketch (Boss, Rest: plane and offset) offset from XZ: y +5 with
    rules 6, as on an Offset Plane of 5 in the dialog; -5 with rules 1 to 5."""
    from fission180.ai.ops import core, plastic_ops

    for rules, want in ((6, 5.0), (4, -5.0), (3, -5.0), (None, -5.0)):
        doc = App.newDocument("front_ai_plastic")
        builder = core.Builder(doc)
        step = {"op": "sf_boss", "id": "b1", "plane": "XZ", "offset": 5}
        if rules:
            step["rules"] = rules
        sketch = plastic_ops._sketch(builder, step, "BossPoints")
        doc.recompute()
        y = sketch.getGlobalPlacement().Base.y
        _print(
            abs(y - want) < 1e-9,
            "plastic sketch offset 5 from XZ, rules %s: y %g" % (rules or 1, y),
        )
        _close(doc)


def construct_extrude():
    """construct_extrude (circles on a construction plane, extruded): on a plane 10 from XZ the
    AI's 5 mm go to y 10..15, as the dialog's extrude of a sketch on that plane."""
    doc, builder = _ai(
        "front_ai_ce",
        [
            {
                "op": "construct",
                "id": "p1",
                "preset": "OffsetPlane",
                "refs": [{"plane": "XZ"}],
                "values": {"distance": 10},
            },
            {
                "op": "construct_extrude",
                "id": "ce",
                "plane": "p1",
                "circles": [[20, 10, 5, 3]],
                "distance": 5,
                "operation": "new_body",
            },
        ],
    )
    box = _box(builder.objects["ce"].Shape)
    _print(box[1::3] == [10, 15], "construct_extrude on a plane 10 from XZ: y %s" % (box[1::3],))
    _close(doc)


def tool_calls():
    """The AI tools themselves (the 2026-12-20 report: "create_sketch XZ offset 0.8 put the
    sketch at Y +0.8 and the extrude went +Y, but get_sketch said normal -Y"): the sketch at
    y 0.8, a 5 mm extrude from y 0.8 to 5.8, and get_sketch's normal, its origin and
    extrudes_toward all on +Y (the saved -Y given as own_normal)."""
    import json

    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=False)

    def call(tool, args):
        got = headless.call(tool, args, host)
        if not got.get("ok", True) or got["text"].startswith("Not done"):
            raise RuntimeError("%s: %s" % (tool, got["text"][:300]))
        return got["text"]

    call("new_design", {"name": "front_ai_tools"})
    call(
        "create_sketch",
        {"plane": "XZ", "offset": 0.8, "geometry": [{"rect": [0, 0, 10, 10]}], "name": "Front"},
    )
    text = call("get_sketch", {"sketch": "Front"})
    data = json.loads(text[text.find("{") :])
    place = data["placement"]
    _print(place["origin"][1] == 0.8, "create_sketch XZ offset 0.8: origin %s" % place["origin"])
    _print(
        place["normal"] == [0.0, 1.0, 0.0] == data["extrudes_toward"],
        "get_sketch on XZ: normal %s, extrudes_toward %s (both +Y)"
        % (place["normal"], data["extrudes_toward"]),
    )
    _print(
        place.get("own_normal") == [0.0, -1.0, 0.0] and place.get("y_axis") == [0.0, 0.0, 1.0],
        "get_sketch on XZ: own_normal %s, y_axis %s"
        % (place.get("own_normal"), place.get("y_axis")),
    )
    call("extrude", {"profile": "Front", "distance": 5, "operation": "new_body", "name": "Slab"})
    doc = App.ActiveDocument
    shape = [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Shape.Volume > 1][0]
    _print(
        _box(shape.Shape)[1::3] == [0.8, 5.8],
        "extrude 5 of the XZ sketch at 0.8: y %s" % (_box(shape.Shape)[1::3],),
    )
    text = call("get_sketch", {"sketch": "Front"})
    data = json.loads(text[text.find("{") :])
    _print(
        data["placement"]["normal"] == data["extrudes_toward"] == [0.0, 1.0, 0.0],
        "get_sketch after the extrude: normal %s, extrudes_toward %s"
        % (data["placement"]["normal"], data["extrudes_toward"]),
    )
    text = call(
        "create_sketch", {"plane": "XY", "geometry": [{"circle": [0, 0, 2]}], "name": "Top"}
    )
    text = call("get_sketch", {"sketch": "Top"})
    data = json.loads(text[text.find("{") :])
    _print(
        data["placement"]["normal"] == [0.0, 0.0, 1.0] and "own_normal" not in data["placement"],
        "get_sketch on XY: normal %s, no own_normal" % (data["placement"]["normal"],),
    )
    _close(doc)


def main():
    for check in (extrudes, offsets, shapes, ribs, plastic, construct_extrude, tool_calls):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s stopped: %s" % (check.__name__, exc))
    print("front ai done %d" % _count[0], flush=True)
