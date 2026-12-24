# SPDX-License-Identifier: LGPL-2.1-or-later
"""Components between designs and scaled as a whole, in real FreeCAD without a window
(parity round of 2026-12-22: G-16, G-22, G-50, G-10).

    freecadcmd -c "from Fission180Tests.headless import component_parity_check as c; c.main()"

  paste    Bracket (a 30 x 20 x 5 plate, its width the parameter Width) with a nested Pin, a
           copy of Pin and a copy of Screw, a component beside it, pasted into another design:
           the same tree, places and volumes, nothing loose beside it, its own Width
  clash    the other design has a Width of its own (50): the plate keeps 20, as Width_1
  edit     a slot cut through two bodies, copied (Paste New, another design), then edited in the copy
  linked   Motor (Case, turned and moved, with a Screw and its copy in it) inserted with a link:
           the tree, the places and the part numbers; saved and opened again; the design
           changed, then Get Latest; Break Link: the features come in, one set of parameters
  scale    an assembly scaled 2 about its origin: every volume x 8, every place x 2, a linked copy
           at the same distance; moved afterwards it stays as it is; the factor changed; deleted
  step     bodies named by the person come back under their names after a STEP round trip

Prints "[Fission 180] parity check ok|BAD <what>", then "[Fission 180] parity check done <n>".
"""

import os
import tempfile

import FreeCAD as App

V = App.Vector
_count = [0]


def _say(ok, what):
    _count[0] += 1
    print("[Fission 180] parity check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _box(doc, comp, size, label=None, at=None):
    from fission180 import components

    body = components.new_body_in(doc, comp, label)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = size
    if at is not None:
        body.Placement.Base = V(*at)
    return body, box


def _extent(body):
    """(min corner, max corner) of a body in the design, rounded."""
    from fission180 import bodies

    box = bodies.global_shape(body).BoundBox
    corners = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
    return tuple(round(v, 5) + 0.0 for v in corners)


def _tree(doc, comp):
    """{path of labels: [volume, extent]} of the bodies in a component."""
    from fission180 import components

    found = {}

    def walk(part, path):
        for body in components.bodies_in(doc, part):
            found[path + "/" + body.Label] = (round(body.Shape.Volume, 4), _extent(body))
        for inner in components.components_in(doc, part):
            walk(inner, path + "/" + inner.Label)

    walk(comp, comp.Label)
    return found


def _errors(doc):
    return [o.Label for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]


def _bracket_design(name):
    from fission180 import components, instances, parameters

    doc = App.newDocument(name)
    parameters.add_user(doc, "Half", "mm", "10")
    parameters.add_user(doc, "Width", "mm", "Half * 2")
    parameters.add_user(doc, "Unused", "mm", "7")
    screw = components.new_component(doc, "Screw")
    _box(doc, screw, (2, 2, 10))
    other = components.new_component(doc, "Other")
    _body, face_of = _box(doc, other, (5, 5, 5))
    bracket = components.new_component(doc, "Bracket")
    bracket.Placement.Base = V(100, 0, 0)
    plate, step = _box(doc, bracket, (30, 20, 5), "Plate")
    step.setExpression("Width", "Parameters.Width")
    pin = components.new_component(doc, "Pin", bracket)
    pin.Placement.Base = V(0, 0, 5)
    _box(doc, pin, (3, 3, 8))
    doc.recompute()
    instances.make_instance(screw, bracket).Placement.Base = V(1, 1, 1)
    instances.make_instance(pin, bracket).Placement.Base = V(10, 0, 5)
    doc.recompute()
    components.reference_binder(plate, face_of, ["Face1"])
    doc.recompute()
    return doc, bracket


WANTED = {
    "Bracket/Plate": (3000.0, (100, 0, 0, 130, 20, 5)),
    "Bracket/Pin/Body1": (72.0, (100, 0, 5, 103, 3, 13)),
    "Bracket/Screw/Body1": (40.0, (101, 1, 1, 103, 3, 11)),
    "Bracket/Pin:2/Body1": (72.0, (110, 0, 5, 113, 3, 13)),
}


def check_paste():
    from fission180 import components, design_paste, instances, parameters

    doc, bracket = _bracket_design("PasteFrom")
    before = len(doc.Objects)
    into = App.newDocument("PasteInto")
    made = design_paste.paste(into, [bracket])[0]
    into.recompute()
    _say(_tree(into, made) == WANTED, "paste: the same tree %s" % _tree(into, made))
    _say(len(doc.Objects) == before, "paste: the design copied from is as it was")
    _say(not _errors(into), "paste: no step with an error %s" % _errors(into))
    top = [c.Label for c in components.components_in(into, None)]
    loose = [b.Label for b in components.bodies_in(into, None)]
    _say(top == ["Bracket"] and not loose, "paste: nothing beside it %s %s" % (top, loose))
    rows = {r["name"]: (r["value"], r["expression"]) for r in parameters.user_rows(into)}
    _say(
        rows.get("Half") == (10.0, "") and rows.get("Width", (0,))[0] == 20.0 and len(rows) == 2,
        "paste: the parameters it uses, not the others %s" % rows,
    )
    sets = [o.Name for o in into.Objects if o.TypeId == "App::VarSet"]
    _say(sets == ["Parameters"], "paste: one set of parameters %s" % sets)
    parameters.set_user(into, "Half", "20")
    into.recompute()
    plate = [b for b in components.bodies_in(into, made) if b.Label == "Plate"][0]
    _say(abs(plate.Shape.Volume - 6000) < 1e-6, "paste: Half 20: the plate is 40 wide")
    screw = [c for c in components.components_in(into, made) if c.Label == "Screw"][0]
    _say(not instances.is_instance(screw), "paste: the screw is a component of its own")
    again = design_paste.paste(into, [bracket])[0]
    into.recompute()
    _say(again.Label == "Bracket (1)", "paste: a second one is %s" % again.Label)
    body = [b for b in components.bodies_in(doc, bracket) if b.Label == "Plate"][0]
    alone = design_paste.paste(into, [body])[0]
    into.recompute()
    _say(
        components.container_of(alone) is None and _extent(alone) == (100, 0, 0, 130, 20, 5),
        "paste: a body alone, where it stood %s" % (_extent(alone),),
    )
    pin2 = [c for c in components.components_in(doc, bracket) if c.Label == "Pin:2"][0]
    pinned = design_paste.paste(into, [pin2], made)[0]
    into.recompute()
    _say(
        components.container_of(pinned) is made
        and not instances.is_instance(pinned)
        and _tree(into, pinned)[pinned.Label + "/Body1"] == (72.0, (110, 0, 5, 113, 3, 13)),
        "paste: a linked copy comes in as a part of its own, where it stood %s" % pinned.Label,
    )
    App.closeDocument(doc.Name)
    into.recompute(None, True)
    _say(not _errors(into), "paste: whole with the other design closed")
    App.closeDocument(into.Name)


def check_clash():
    from fission180 import design_paste, parameters

    doc, bracket = _bracket_design("ClashFrom")
    into = App.newDocument("ClashInto")
    parameters.add_user(into, "Width", "mm", "50")
    made = design_paste.paste(into, [bracket])[0]
    into.recompute()
    _say(_tree(into, made) == WANTED, "clash: the plate keeps its 20 %s" % _tree(into, made))
    rows = {r["name"]: r["value"] for r in parameters.user_rows(into)}
    _say(rows == {"Width": 50.0, "Half": 10.0, "Width_1": 20.0}, "clash: both widths %s" % rows)
    App.closeDocument(doc.Name)
    App.closeDocument(into.Name)


def check_edit():
    """A copied extrude that cuts two bodies is edited: its own sketch and bodies change, the first component's do not."""
    import Part

    from fission180 import components, design_paste, extrude, instances, parameters

    def solid(body):
        return round(body.Shape.Volume, 4)

    doc = App.newDocument("EditCopy")
    doc.UndoMode = 1
    parameters.add_user(doc, "Deep", "mm", "4 mm")
    pair = components.new_component(doc, "Pair")
    first, _box_ = _box(doc, pair, (20, 20, 10), "First")
    second, _box_ = _box(doc, pair, (20, 20, 10), "Second", (0, 0, -10))
    sketch = first.newObject("Sketcher::SketchObject", "Sketch")
    spots = [V(5, 5, 0), V(15, 5, 0), V(15, 15, 0), V(5, 15, 0)]
    sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(spots, spots[1:] + spots[:1])], False)
    doc.recompute()
    options = {"operation": "cut", "start": "offset", "start_offset": 2.0, "distance": -4.0, "bodies": [first, second], "expressions": {"distance": "-Deep"}}
    extrude.make(first, sketch, options, "Slot")
    doc.recompute()
    _say((solid(first), solid(second)) == (3800.0, 3800.0), "edit: a slot in two bodies %s" % [solid(first), solid(second)])

    def through(there, copied, what):
        a, b = components.bodies_in(there, copied)
        feature = next(o for o in a.Group if o.TypeId == "PartDesign::Pocket")
        profiles, had = extrude.read(feature)
        own = profiles[0][0] in a.Group and had["bodies"] == [a, b]
        _say(own, "edit, %s: its own sketch and bodies %s" % (what, [o.Name for o, _s in profiles] + [o.Name for o in had["bodies"]]))
        had.update(distance=-5.0, expressions={})
        extrude.update(feature, profiles, had)
        there.recompute()
        _say((solid(a), solid(b)) == (3800.0, 3700.0), "edit, %s: the copy changed %s" % (what, [solid(a), solid(b)]))
        _say((solid(first), solid(second)) == (3800.0, 3800.0), "edit, %s: the first did not %s" % (what, [solid(first), solid(second)]))

    copy = instances.paste_new(pair)
    doc.recompute()
    sets = [o.Name for o in doc.Objects if o.TypeId == "App::VarSet"]
    _say(sets == ["Parameters"], "edit: Paste New shares the design's parameters %s" % sets)
    parameters.set_user(doc, "Deep", "6 mm")
    doc.recompute()
    got = [solid(b) for b in components.bodies_in(doc, copy)]
    _say(got == [3800.0, 3600.0], "edit: and follows them %s" % got)
    parameters.set_user(doc, "Deep", "4 mm")
    doc.recompute()
    through(doc, copy, "Paste New")
    other = App.newDocument("EditThere")
    holder = components.new_component(other, "Busy")  # (objects that have the names of the first design's)
    taken, _box_ = _box(other, holder, (5, 5, 5), "Taken")
    taken.newObject("Sketcher::SketchObject", "Sketch")
    other.recompute()
    pasted = design_paste.paste(other, [pair])[0]
    other.recompute()
    through(other, pasted, "in another design")
    _say(solid(taken) == 125.0, "edit: what was there has not changed %s" % solid(taken))
    App.closeDocument(other.Name)
    App.closeDocument(doc.Name)


def _motor(folder):
    from fission180 import components, instances, parameters

    doc = App.newDocument("Motor")
    parameters.add_user(doc, "L", "mm", "20")
    _box(doc, None, (1, 1, 1), "Loose")
    case = components.new_component(doc, "Case")
    case.Placement = App.Placement(V(10, 0, 0), App.Rotation(V(0, 0, 1), 90))
    _body, step = _box(doc, case, (20, 10, 5), "Housing")
    step.setExpression("Length", "Parameters.L")
    screw = components.new_component(doc, "Screw", case)
    screw.Placement.Base = V(0, 0, 5)
    _box(doc, screw, (2, 2, 3))
    doc.recompute()
    instances.make_instance(screw, case).Placement.Base = V(10, 0, 5)
    doc.recompute()
    doc.saveAs(os.path.join(folder, "Motor.FCStd"))
    return doc


# Case is turned 90 degrees about Z: its X is the design's Y, its Y the design's -X
LINKED = {
    "Motor/Loose": (1.0, (100, 0, 0, 101, 1, 1)),
    "Motor/Case/Housing": (1000.0, (100, 0, 0, 110, 20, 5)),
    "Motor/Case/Screw/Body1": (12.0, (108, 0, 5, 110, 2, 8)),
    "Motor/Case/Screw:2/Body1": (12.0, (108, 10, 5, 110, 12, 8)),
}


def check_linked():
    from fission180 import component_move, components, design_insert, instances, joints
    from fission180 import parameters

    folder = tempfile.mkdtemp(prefix="fission180 parity ")
    motor = _motor(folder)
    cart = App.newDocument("Cart")
    cart.saveAs(os.path.join(folder, "Cart.FCStd"))
    made = design_insert.insert_linked(cart, motor)
    made.Placement.Base = V(100, 0, 0)
    cart.recompute()
    _say(_tree(cart, made) == LINKED, "linked: the design's tree %s" % _tree(cart, made))
    rows = {r.Label: r for r in design_insert.linked_rows(made)}
    numbers = {label: instances.part_number(r) for label, r in rows.items()}
    _say(
        numbers == {"Case": "Case", "Screw": "Screw", "Screw:2": "Screw"},
        "linked: part numbers %s" % numbers,
    )
    case = rows["Case"]
    _say(joints.is_part(made) and not joints.is_part(case), "linked: it moves as one part")
    _say(
        "linked to another design" in component_move.refusal(case), "linked: Move on Case says why"
    )
    _say(bool(design_insert.locked_reason(case)), "linked: Case is not edited here")
    cart.save()
    App.closeDocument("Cart")
    App.closeDocument("Motor")

    cart = App.openDocument(os.path.join(folder, "Cart.FCStd"))
    made = [c for c in components.list_components(cart) if c.Label == "Motor"][0]
    design_insert.refresh(cart)
    cart.recompute()
    _say(_tree(cart, made) == LINKED, "linked: the same after opening %s" % _tree(cart, made))

    motor = App.openDocument(os.path.join(folder, "Motor.FCStd"))
    case = [c for c in components.list_components(motor) if c.Label == "Case"][0]
    case.Placement.Base = V(50, 0, 0)
    case.Label = "Shell"
    parameters.set_user(motor, "L", "30")
    _box(motor, components.new_component(motor, "Cap", case), (4, 4, 4))
    motor.recompute()
    motor.save()
    changed = {
        "Motor/Loose": (1.0, (100, 0, 0, 101, 1, 1)),
        "Motor/Shell/Housing": (1500.0, (140, 0, 0, 150, 30, 5)),
        "Motor/Shell/Screw/Body1": (12.0, (148, 0, 5, 150, 2, 8)),
        "Motor/Shell/Screw:2/Body1": (12.0, (148, 10, 5, 150, 12, 8)),
        "Motor/Shell/Cap/Body1": (64.0, (146, 0, 0, 150, 4, 4)),
    }
    _say(design_insert.get_latest(made), "linked: Get Latest found changes")
    _say(_tree(cart, made) == changed, "linked: Get Latest %s" % _tree(cart, made))
    design_insert.break_link(made)
    cart.recompute()
    _say(_tree(cart, made) == changed, "linked: Break Link %s" % _tree(cart, made))
    _say(
        not design_insert.linked_rows(made) and not design_insert.is_linked(made),
        "linked: no longer linked",
    )
    boxes = [o for o in cart.Objects if o.TypeId == "PartDesign::AdditiveBox"]
    _say(len(boxes) == 4, "linked: the features came in, a copy still a copy (%d)" % len(boxes))
    names = {r["name"]: r["value"] for r in parameters.user_rows(cart)}
    sets = [o.Name for o in cart.Objects if o.TypeId == "App::VarSet"]
    _say(names == {"L": 30.0} and sets == ["Parameters"], "linked: L came in %s %s" % (names, sets))
    copy = design_insert.insert_copy(cart, motor)
    cart.recompute()
    sets = [o.Name for o in cart.Objects if o.TypeId == "App::VarSet"]
    _say(
        len(_tree(cart, copy)) == 5 and sets == ["Parameters"] and not _errors(cart),
        "linked: a copy from the Data Panel shares L %s" % sets,
    )
    App.closeDocument(cart.Name)
    App.closeDocument(motor.Name)


def check_scale():
    from fission180 import components, instances, scale

    doc, _bracket = _bracket_design("ScaleParts")
    screw = [c for c in components.list_components(doc) if c.Label == "Screw"][0]
    try:
        scale.bodies_of_component(_bracket)
        _say(False, "scale: a copy of a part outside is refused")
    except scale.ScaleError as exc:
        _say("linked copy of Screw" in str(exc), "scale: a copy of a part outside: %s" % exc)
    outer = components.new_component(doc, "Assembly")
    for part in (screw, _bracket):
        components.place(part, outer)
    doc.recompute()
    before = _tree(doc, outer)
    members = scale.bodies_of_component(outer)
    lead = scale.make(members[0], members[0].Tip, None, {"uniform": True, "factor": 2.0})
    scale.sync_bodies(lead, members[1:])
    doc.recompute()
    zero = members[0].getGlobalPlacement().Base

    def grown(factor):
        out = {}
        for path, (volume, box) in before.items():
            ends = [zero[i % 3] + factor * (box[i] - zero[i % 3]) for i in range(6)]
            out[path] = (round(volume * factor**3, 4), tuple(round(v, 5) + 0.0 for v in ends))
        return out

    _say(_tree(doc, outer) == grown(2), "scale: 2 %s" % _tree(doc, outer))
    _say(not _errors(doc), "scale: no errors %s" % _errors(doc))
    lead.Factor = 0.5
    doc.recompute()
    _say(_tree(doc, outer) == grown(0.5), "scale: 0.5 %s" % _tree(doc, outer))
    # a part moved afterwards goes as it is, also when everything is worked out again
    pin2 = [c for c in components.list_components(doc) if c.Label == "Pin:2"][0]
    pin = [c for c in components.list_components(doc) if c.Label == "Pin"][0]
    path2, path1 = "Assembly/Bracket/Pin:2/Body1", "Assembly/Bracket/Pin/Body1"
    was = _tree(doc, outer)
    pin2.Placement.Base += V(7, 0, 0)
    doc.recompute(None, True)
    now = _tree(doc, outer)
    moved = tuple(round(v + (7 if i % 3 == 0 else 0), 5) for i, v in enumerate(was[path2][1]))
    _say(now[path2] == (was[path2][0], moved), "scale: a copy moved 7 stays 7 %s" % (now[path2],))
    pin.Placement.Base += V(0, 9, 0)
    doc.recompute(None, True)
    now = _tree(doc, outer)
    moved = tuple(round(v + (9 if i % 3 == 1 else 0), 5) for i, v in enumerate(was[path1][1]))
    _say(now[path1] == (was[path1][0], moved), "scale: a part moved 9 stays 9 %s" % (now[path1],))
    scale.remove(lead)
    pin2.Placement.Base -= V(7, 0, 0)
    pin.Placement.Base -= V(0, 9, 0)
    doc.recompute()
    _say(_tree(doc, outer) == before, "scale: deleted, all as before %s" % _tree(doc, outer))
    _say(
        instances.source_of(pin2) is pin and scale.definition_of(pin2) is pin,
        "scale: a linked copy picked scales its original",
    )
    App.closeDocument(doc.Name)


def check_step():
    from fission180 import components, exchange, exchange_core, export_report, instances
    from fission180 import step_import, step_names

    doc = App.newDocument("Names")
    _box(doc, None, (1, 1, 9), "Stand")
    _box(doc, None, (1, 1, 8), "Hook", (5, 5, 5))
    case = components.new_component(doc, "Case")
    _box(doc, case, (10, 10, 1), "Lid")
    _box(doc, case, (20, 20, 5), "Dose \u00f6 'x' \\", (30, 0, 0))
    _box(doc, components.new_component(doc, "Knob", case), (3, 3, 3), "Cap")
    pair = components.new_component(doc, "Pair")
    _box(doc, pair, (1, 2, 3), "One")
    _box(doc, pair, (4, 5, 6), "One", (10, 0, 0))
    doc.recompute()
    instances.make_instance(pair).Placement.Base = V(50, 0, 0)
    doc.recompute()
    lost = export_report.step_names_lost(doc, "design", None)
    _say(lost == 1, "step: only the second One loses its name (%d)" % lost)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180 step "), "names.step")
    exchange.export_cad(doc, "step", path)
    group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    group.SetBool("DuplicateLabels", False)  # as without the window: the file is the same
    try:
        plain = os.path.join(os.path.dirname(path), "plain.step")
        exchange.export_cad(doc, "step", plain)
        kinds = [[p for p, _s in step_names.products(open(f, "rb").read())] for f in (path, plain)]
        _say(kinds[0] == kinds[1] == ["Names", "Case", "Knob", "Pair"], "step: products %s" % kinds)
        _say(not group.GetBool("DuplicateLabels", True), "step: the person's setting is back")
    finally:
        group.SetBool("DuplicateLabels", True)
    App.closeDocument(doc.Name)
    wanted = {
        "Case": {"Lid": 100, "Dose \u00f6 'x' \\": 2000},
        "Knob": {"Cap": 27},
        "Pair": {"One": 6, "Body2": 120},
        "Pair:2": {"One": 6, "Body2": 120},
    }
    for mode, top in ((exchange_core.OPEN, None), (exchange_core.INSERT, "names")):
        back = App.newDocument("Back")
        step_import.import_file(back, path, mode)
        back.recompute()
        found = {}
        for part in [None] + components.list_components(back):
            label = part.Label if part is not None else None
            listed = {b.Label: round(b.Shape.Volume) for b in components.bodies_in(back, part)}
            if listed:
                found[label] = listed
        _say(
            found == {**wanted, top: {"Stand": 9, "Hook": 8}},
            "step: %s %s" % (mode, ascii(found)),
        )
        App.closeDocument(back.Name)


def check_ai():
    """The AI tools: copy_component from another open design, scale of a component."""
    from fission180 import components
    from fission180.ai import headless

    names = os.environ.get("FISSION180_AI_NAMES")
    os.environ["FISSION180_AI_NAMES"] = "off"  # (a test driver: no names owed)
    doc, _bracket = _bracket_design("AiFrom")
    into = App.newDocument("AiInto")
    try:
        App.setActiveDocument(into.Name)
        answer = headless.call(
            "copy_component", {"component": "Bracket", "from_design": "AiFrom", "dy": 50}
        )
        made = [c for c in components.components_in(into, None)]
        ok = not answer["is_error"] and len(made) == 1
        _say(
            ok and _tree(into, made[0])["Bracket/Plate"] == (3000.0, (100, 50, 0, 130, 70, 5)),
            "ai: copied from another design, moved 50 %s" % answer["text"][:200],
        )
        answer = headless.call("scale", {"component": made[0].Name, "factor": 2})
        found = _tree(into, made[0])
        wanted = {
            "Bracket/Plate": (24000.0, (100, 50, 0, 160, 90, 10)),
            "Bracket/Pin/Body1": (576.0, (100, 50, 10, 106, 56, 26)),
            "Bracket/Screw/Body1": (320.0, (102, 52, 2, 106, 56, 22)),
            "Bracket/Pin:2/Body1": (576.0, (120, 50, 10, 126, 56, 26)),
        }
        _say(
            not answer["is_error"] and found == wanted,
            "ai: the component scaled 2 %s %s" % (answer["text"][:200], found),
        )
        answer = headless.call("scale", {"component": made[0].Name, "factors": [1, 1, 2]})
        _say(answer["is_error"], "ai: not with three factors: %s" % answer["text"][:120])
    finally:
        if names is None:
            os.environ.pop("FISSION180_AI_NAMES", None)
        else:
            os.environ["FISSION180_AI_NAMES"] = names
        App.closeDocument(doc.Name)
        App.closeDocument(into.Name)


def _face(body, z, up=None):
    """The flat face of a body (its own coordinates) at a height."""
    for index, face in enumerate(body.Shape.Faces, 1):
        box = face.BoundBox
        if box.ZLength < 1e-9 and abs(box.ZMin - z) < 1e-9:
            return "Face%d" % index
    raise ValueError("no face at %s" % z)


def _stack(name):
    """Gripper: Base (20 x 20 x 10) with Arm (10 x 4 x 4) turning on it, Slide sliding on Base, Tip in
    a rigid group with Arm; the two joints linked (90 degrees = 5 mm); outside, Floor under Base."""
    from fission180 import components, joints, parameters

    doc = App.newDocument(name)
    parameters.add_user(doc, "Most", "deg", "120")
    top = components.new_component(doc, "Gripper")
    top.Placement = App.Placement(V(50, 0, 0), App.Rotation(V(0, 0, 1), 30))
    made = {}
    for label, size, at in (
        ("Base", (20, 20, 10), (0, 0, 0)),
        ("Arm", (10, 4, 4), (30, 0, 0)),
        ("Slide", (6, 6, 2), (0, 30, 0)),
        ("Tip", (2, 2, 2), (60, 0, 0)),
    ):
        part = components.new_component(doc, label, top)
        part.Placement.Base = V(*at)
        made[label] = (part, _box(doc, part, size)[0])
    floor = components.new_component(doc, "Floor")
    made["Floor"] = (floor, _box(doc, floor, (90, 90, 5))[0])
    doc.recompute()

    def pick(label, z):
        part, body = made[label]
        found = joints.Pick(part, body, _face(body, z))
        return found, [c for c in joints.snap_candidates(found) if c["kind"] == "centre"][0]

    def joint(kind, one, two, **offset):
        new = joints.create_joint(doc, kind, *(pick(*one) + pick(*two)))
        if offset:
            joints.set_offset(new, **offset)
        joints.align(new, first=True)
        doc.recompute()
        return new

    turn = joint("revolute", ("Arm", 0), ("Base", 10), x=2.0)
    turn.Label = "Wrist"
    joints.set_limits(turn, angle={"min": -30, "max": 120, "rest": None})
    joints.set_limit_formulas(turn, angle={"max": "Most"})
    slide = joint("slider", ("Slide", 0), ("Base", 10), x=6.0)
    joint("rigid", ("Base", 0), ("Floor", 5))
    joints.create_motion_link(doc, turn, slide, 90, 5)
    joints.create_rigid_group(doc, [made["Arm"][0], made["Tip"][0]])
    doc.recompute()
    return doc, top


def _joints_like_there(what, doc, top, source_tree):
    """The joints of a copied Gripper: three steps more, satisfied, and they work."""
    from fission180 import components, joints, parameters

    inside = [
        j
        for j in joints.joints(doc)
        if components.is_inside(joints.part1(j), top) and components.is_inside(joints.part2(j), top)
    ]
    kinds = sorted((joints.fusion_type(j), j.Label) for j in inside)
    _say(
        len(kinds) == 2 and kinds[0][0] == "revolute" and kinds[1][0] == "slider",
        "%s: the two joints inside, not the one to the floor %s" % (what, kinds),
    )
    turn = [j for j in inside if joints.fusion_type(j) == "revolute"][0]
    found = {k: v[1] for k, v in _tree(doc, top).items()}
    _say(found == source_tree, "%s: every part where it stood %s" % (what, found))
    _say(all(joints.satisfied(j) for j in inside), "%s: the joints hold" % what)
    limits = joints.limits(turn)["angle"]
    follows = joints.limit_formulas(turn)["angle"]
    _say(
        abs(limits["min"] + 30) < 1e-9
        and abs(limits["max"] - 120) < 1e-9
        and "Most" in str(follows),
        "%s: limits %s, following %s" % (what, limits, follows),
    )
    members = [
        g for g in joints.rigid_groups(doc) if all(components.is_inside(m, top) for m in g.Members)
    ]
    links = [k for k in joints.motion_links(doc) if k.Joint1 in inside and k.Joint2 in inside]
    _say(len(members) == 1 and len(links) == 1, "%s: the rigid group and the motion link" % what)
    parts = {c.Label: c for c in components.components_in(doc, top)}
    tip, slide = parts["Tip"], parts["Slide"]
    arm = parts["Arm"].Placement.inverse().multiply(tip.Placement)
    joints.drive(turn, angle=0)
    before = App.Vector(slide.Placement.Base)
    joints.drive(turn, angle=45)
    doc.recompute()
    kept = parts["Arm"].Placement.inverse().multiply(tip.Placement)
    gone = (slide.Placement.Base - before).Length
    _say(
        abs(joints.value(turn)[0] - 45) < 1e-3 and abs(gone - 2.5) < 1e-3,
        "%s: 45 degrees slide 2.5 mm (%.4f)" % (what, gone),
    )
    _say((kept.Base - arm.Base).Length < 1e-3, "%s: the tip goes with the arm" % what)
    joints.drive(turn, angle=0)
    doc.recompute()
    _say(not parameters.own_names(doc) or not _errors(doc), "%s: no errors" % what)


def check_joints():
    from fission180 import components, design_insert, design_paste, instances, joints

    doc, top = _stack("JointsFrom")
    tree = {k: v[1] for k, v in _tree(doc, top).items()}
    into = App.newDocument("JointsInto")
    made = design_paste.paste(into, [top])[0]
    into.recompute()
    _joints_like_there("joints pasted", into, made, tree)
    names = {j.Label for j in joints.joints(into)}
    _say("Wrist" in names, "joints pasted: a joint keeps the name given to it %s" % names)
    App.closeDocument(into.Name)

    count = len(joints.joints(doc))
    copy = instances.paste_new(top)
    doc.recompute()
    renamed = {k.replace("Gripper", copy.Label, 1): v for k, v in tree.items()}
    _joints_like_there("joints Paste New", doc, copy, renamed)
    _say(len(joints.joints(doc)) == count + 2, "joints Paste New: the original's stay")
    components.remove(doc, copy)

    folder = tempfile.mkdtemp(prefix="fission180 joints ")
    doc.saveAs(os.path.join(folder, "From.FCStd"))
    cart = App.newDocument("JointsCart")
    cart.saveAs(os.path.join(folder, "Cart.FCStd"))
    linked = design_insert.insert_linked(cart, doc)
    cart.recompute()
    design_insert.break_link(linked)
    cart.recompute()
    inner = [c for c in components.components_in(cart, linked) if c.Label == "Gripper"][0]
    _joints_like_there("joints Break Link", cart, inner, tree)
    App.closeDocument(cart.Name)
    App.closeDocument(doc.Name)


def check_mirrored():
    from fission180 import component_pattern, components, design_paste, instances

    doc, bracket = _bracket_design("MirrorFrom")
    screw = [c for c in components.list_components(doc) if c.Label == "Screw"][0]
    components.place(screw, bracket)
    origin = {f.Role: f for f in components.list_components(doc)[1].Origin.OriginFeatures}
    options = {
        "pattern_type": "components",
        "objects": [(bracket, "")],
        "plane": (origin["YZ_Plane"], ""),
    }
    step = component_pattern.build("mirror", options)
    doc.recompute()
    mirror = component_pattern.copies(step)[0]
    there = _tree(doc, mirror)
    # mirrored across X = 0: the plate at 100..130 is at -130..-100
    _say(
        there[mirror.Label + "/Plate"] == (3000.0, (-130, 0, 0, -100, 20, 5)),
        "mirrored: in its own design %s" % there,
    )
    into = App.newDocument("MirrorInto")
    made = design_paste.paste(into, [mirror])[0]
    into.recompute()
    _say(_tree(into, made) == there, "mirrored: pasted the same %s" % _tree(into, made))
    _say(
        made.Label == mirror.Label
        and not instances.is_instance(made)
        and [c.Label for c in components.components_in(into, None)] == [made.Label]
        and not _errors(into),
        "mirrored: a component of its own, nothing beside it %s" % _errors(into),
    )
    plate = [b for b in components.bodies_in(into, made) if b.Label == "Plate"][0]
    box = [o for o in plate.Group if o.TypeId == "PartDesign::AdditiveBox"][0]
    box.Length = 40
    into.recompute()
    _say(
        _extent(plate) == (-140, 0, 0, -100, 20, 5),
        "mirrored: 40 long, it grows the other way %s" % (_extent(plate),),
    )
    # work of its own on the mirrored copy comes along
    body = [b for b in components.bodies_in(doc, mirror) if b.Label == "Plate"][0]
    extra = body.newObject("PartDesign::AdditiveBox", "Extra")
    extra.Length = extra.Width = extra.Height = 5
    extra.Placement.Base = body.getGlobalPlacement().inverse().multVec(V(-110, 0, 5))
    body.Tip = extra
    doc.recompute()
    there = _tree(doc, mirror)
    again = design_paste.paste(into, [mirror])[0]
    into.recompute()
    found = {k.replace(again.Label, mirror.Label, 1): v for k, v in _tree(into, again).items()}
    _say(
        found == there and there[mirror.Label + "/Plate"][0] == 3125.0,
        "mirrored: with a step of its own %s" % found,
    )
    _say(not _errors(into), "mirrored: no errors %s" % _errors(into))
    App.closeDocument(doc.Name)
    App.closeDocument(into.Name)


def check_part_of_mirrored():
    """One part out of a mirrored sub-assembly, and a sub-assembly that holds a mirrored part of
    something outside it: both come in with their steps, standing as they stood."""
    from fission180 import component_pattern, components, design_paste, instances

    doc, bracket = _bracket_design("PartOfMirrored")
    screw = [c for c in components.list_components(doc) if c.Label == "Screw"][0]
    components.place(screw, bracket)
    screw.Placement = App.Placement(V(3, 7, 11), App.Rotation(V(0, 0, 1), 30))
    doc.recompute()
    origin = {f.Role: f for f in components.list_components(doc)[1].Origin.OriginFeatures}

    def mirrored(what):
        options = {"pattern_type": "components", "objects": [(what, "")]}
        step = component_pattern.build("mirror", dict(options, plane=(origin["YZ_Plane"], "")))
        doc.recompute()
        return component_pattern.copies(step)[0]

    mirror = mirrored(bracket)
    inside = [c for c in components.components_in(doc, mirror) if c.Label.startswith("Screw")][0]
    there = _tree(doc, inside)
    into = App.newDocument("PartOfMirroredInto")
    made = design_paste.paste(into, [inside])[0]
    into.recompute()
    _say(_tree(into, made) == there, "part of mirrored: the same %s %s" % (_tree(into, made), there))
    steps = [o.TypeId for b in components.bodies_in(into, made) for o in b.Group]
    _say(
        not instances.is_instance(made)
        and any("Additive" in t for t in steps)
        and [c.Label for c in components.components_in(into, None)] == [made.Label]
        and not _errors(into),
        "part of mirrored: with its own steps, nothing beside it %s %s" % (steps, _errors(into)),
    )

    # moved after it was mirrored: where it stands now, not where the mirror put it
    mirror.Placement = App.Placement(V(5, 6, 7), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    there = _tree(doc, mirror)
    whole = design_paste.paste(into, [mirror])[0]
    into.recompute()
    found = {k.replace(whole.Label, mirror.Label, 1): v for k, v in _tree(into, whole).items()}
    _say(found == there, "mirrored, then moved: %s %s" % (found, there))
    components.remove(into, whole)

    # a frame that holds the mirror of a screw which stands beside the frame
    loose = components.new_component(doc, "Bolt")
    _body, _step = _box(doc, loose, (4, 6, 8), "Shank", (50, 2, 0))
    frame = components.new_component(doc, "Frame")
    _box(doc, frame, (10, 10, 10), "Bar")
    doc.recompute()
    other = mirrored(loose)
    components.place(other, frame)
    frame.Placement = App.Placement(V(0, 0, 40), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    there = _tree(doc, frame)
    again = design_paste.paste(into, [frame])[0]
    into.recompute()
    _say(_tree(into, again) == there, "mirror of a part outside: %s %s" % (_tree(into, again), there))
    held = components.components_in(into, again)
    steps = [o.TypeId for c in held for b in components.bodies_in(into, c) for o in b.Group]
    _say(
        len(held) == 1 and any("Additive" in t for t in steps) and not _errors(into),
        "mirror of a part outside: with its steps %s %s" % (steps, _errors(into)),
    )
    _say(
        sorted(c.Label for c in components.components_in(into, None))
        == sorted([made.Label, again.Label]),
        "mirror of a part outside: nothing beside it",
    )
    App.closeDocument(doc.Name)
    App.closeDocument(into.Name)


def check_flat():
    """A design inserted before its tree was shown: Get Latest grows it, with a joint, a move and
    a sketch reference of this design on a nested body."""
    from fission180 import components, design_insert, joints

    folder = tempfile.mkdtemp(prefix="fission180 flat ")
    motor = _motor(folder)
    cart = App.newDocument("FlatCart")
    cart.saveAs(os.path.join(folder, "FlatCart.FCStd"))
    row_for = design_insert._row_for
    design_insert._row_for = lambda comp, source: comp
    try:
        made = design_insert.insert_linked(cart, motor)
    finally:
        design_insert._row_for = row_for
    made.removeProperty(design_insert.LINKED_TREE)
    base = components.new_component(cart, "Base")
    under, _step = _box(cart, base, (40, 40, 10))
    cart.recompute()
    housing = [b for b in components.bodies_in(cart, made) if b.Label == "Housing"][0]
    one = joints.Pick(made, housing, _face(housing, 0))
    two = joints.Pick(base, under, _face(under, 10))
    snaps = [[c for c in joints.snap_candidates(p) if c["kind"] == "centre"][0] for p in (one, two)]
    joint = joints.create_joint(cart, "revolute", one, snaps[0], two, snaps[1])
    joints.align(joint, first=True)
    joints.drive(joint, angle=25)
    ref = components.reference_binder(under, housing.Tip, [_face(housing, 5)])
    cart.recompute()
    place, frame = App.Placement(made.Placement), joints.jcs_global(joint, 0)
    volumes = {k.split("/")[-1]: v for k, v in _tree(cart, made).items() if "Body" not in k}
    middle = ref.Shape.BoundBox.Center
    _say(not design_insert.linked_rows(made), "flat: as inserted before, no rows")
    design_insert.get_latest(made)
    cart.recompute()
    rows = sorted(r.Label for r in design_insert.linked_rows(made))
    _say(rows == ["Case", "Screw", "Screw:2"], "flat: Get Latest shows the components %s" % rows)
    now = {k.split("/")[-1]: v for k, v in _tree(cart, made).items() if "Body" not in k}
    _say(now == volumes and len(_tree(cart, made)) == 4, "flat: every body where it was %s" % now)
    _say(
        joints.joints(cart) == [joint]
        and joints.jcs_global(joint, 0).isSame(frame, 1e-7)
        and joints.same_place(made.Placement, place, 1e-9)
        and joints.satisfied(joint)
        and not joints.lost_joints(cart),
        "flat: the joint holds, nothing moved %s" % joints.lost_joints(cart),
    )
    joints.drive(joint, angle=40)
    _say(abs(joints.value(joint)[0] - 40) < 1e-3, "flat: and it turns")
    joints.drive(joint, angle=25)
    _say(
        (ref.Shape.BoundBox.Center - middle).Length < 1e-6 and not _errors(cart),
        "flat: a copied face stays in its place %s" % ref.Shape.BoundBox.Center,
    )
    App.closeDocument(cart.Name)
    App.closeDocument(motor.Name)


CHECKS = (
    ("paste", check_paste),
    ("clash", check_clash),
    ("edit", check_edit),
    ("linked", check_linked),
    ("scale", check_scale),
    ("step", check_step),
    ("ai", check_ai),
    ("joints", check_joints),
    ("mirrored", check_mirrored),
    ("part_of_mirrored", check_part_of_mirrored),
    ("flat", check_flat),
)


def main(only=()):
    group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    before = group.GetBool("DuplicateLabels", False)
    group.SetBool("DuplicateLabels", True)  # as the app sets it at start-up (theme.py)
    try:
        for name, run in [c for c in CHECKS if not only or c[0] in only]:
            try:
                run()
            except Exception as exc:
                import traceback

                traceback.print_exc()
                _say(False, "%s: %r" % (name, exc))
    finally:
        group.SetBool("DuplicateLabels", before)
    print("[Fission 180] parity check done %d" % _count[0], flush=True)
