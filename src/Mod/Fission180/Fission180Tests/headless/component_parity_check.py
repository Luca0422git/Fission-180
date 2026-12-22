# SPDX-License-Identifier: LGPL-2.1-or-later
"""Components between designs and scaled as a whole, in real FreeCAD without a window
(parity round of 2026-12-22: G-16, G-22, G-50, G-10).

    freecadcmd -c "from Fission180Tests.headless import component_parity_check as c; c.main()"

  paste    Bracket (a 30 x 20 x 5 plate, its width the parameter Width) with a nested Pin, a
           copy of Pin and a copy of Screw, a component beside it, pasted into another design:
           the same tree, places and volumes, nothing loose beside it, its own Width
  clash    the other design has a Width of its own (50): the plate keeps 20, as Width_1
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
    _say(
        rows == {"Width": 50.0, "Half": 10.0, "Width_1": 20.0}, "clash: both widths %s" % rows
    )
    App.closeDocument(doc.Name)
    App.closeDocument(into.Name)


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
    _say("linked to another design" in component_move.refusal(case), "linked: Move on Case says why")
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


CHECKS = (
    ("paste", check_paste),
    ("clash", check_clash),
    ("linked", check_linked),
    ("scale", check_scale),
    ("step", check_step),
    ("ai", check_ai),
)


def main():
    group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    before = group.GetBool("DuplicateLabels", False)
    group.SetBool("DuplicateLabels", True)  # as the app sets it at start-up (theme.py)
    try:
        for name, run in CHECKS:
            try:
                run()
            except Exception as exc:
                import traceback

                traceback.print_exc()
                _say(False, "%s: %r" % (name, exc))
    finally:
        group.SetBool("DuplicateLabels", before)
    print("[Fission 180] parity check done %d" % _count[0], flush=True)
