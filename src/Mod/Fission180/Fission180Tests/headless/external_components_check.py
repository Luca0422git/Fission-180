# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless checks of Edit In Place (fission180/design_insert.py: the other design's steps copied
in, written back into the objects they came from, every copy following), in real FreeCAD without a window (run by unit/test_external_components_freecad.py). Each
check prints one line:

    extcomp OK <name>
    extcomp FAIL <name>: <what was found>

and the run ends with "extcomp done <count>".
"""

import os
import shutil
import tempfile
import traceback

import FreeCAD as App

V = App.Vector
RESULTS = []


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    if ok:
        print("extcomp OK %s" % name, flush=True)
    else:
        print("extcomp FAIL %s: %s" % (name, detail), flush=True)


def _close_all():
    for name in list(App.listDocuments()):
        try:
            App.closeDocument(name)
        except Exception:
            pass


def _project(copies=1):
    """A project folder with Wheel.FCStd (a 10 mm box) and Cart.FCStd inserting it `copies`
    times, linked; Cart saved. Returns (folder, cart, [components])."""
    from fission180 import design_insert

    folder = tempfile.mkdtemp(prefix="extcomp-")
    wheel = App.newDocument("Wheel")
    body = wheel.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    wheel.recompute()
    wheel.saveAs(os.path.join(folder, "Wheel.FCStd"))
    cart = App.newDocument("Cart")
    cart.UndoMode = 1
    cart.saveAs(os.path.join(folder, "Cart.FCStd"))
    comps = []
    for _ in range(copies):
        cart.openTransaction("Insert")
        comps.append(design_insert.insert_linked(cart, wheel))
        cart.commitTransaction()
    cart.recompute()
    cart.save()
    return folder, cart, comps


def _volume(cart, comp):
    from fission180 import design_insert

    found = [design_insert.copy_body(f) for f in design_insert.copy_features(comp)]
    return round(found[0].Shape.Volume, 4) if found and found[0] is not None else None


def _file_volume(path):
    """The volume of the body of the design saved at `path` (read on its own)."""
    import zipfile

    import Part

    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith((".brp", ".bin"))]
        best = 0.0
        for n in names:
            data = z.read(n)
            tmp = os.path.join(tempfile.mkdtemp(prefix="extcomp-brep-"), "s" + n[-4:])
            with open(tmp, "wb") as f:
                f.write(data)
            shape = Part.Shape()
            try:
                shape.importBinary(tmp) if n.endswith(".bin") else shape.read(tmp)
                best = max(best, shape.Volume)
            except Exception:
                pass
        return round(best, 4)


# -- Get Latest is one undo step ----------------------------------------------------------------
# -- Edit In Place ------------------------------------------------------------------------------
def check_edit_in_place_writes_back_and_every_copy_follows():
    """Edit In Place on one of two Wheels: Wheel's Box step is here to change (the copies are
    hidden meanwhile); its box made 20 long; written back: Wheel.FCStd holds it (2000), both
    Wheels show it, the component is still edited in place; Finish: the step bodies go, the
    copies show again. Undo of the start puts the linked component back as it was."""
    from fission180 import components, design_insert

    folder, cart, (comp, second) = _project(copies=2)
    try:
        cart.openTransaction("Edit In Place")
        made = design_insert.start_in_place(comp)
        cart.commitTransaction()
        boxes = [o for o in made[0].Group if o.TypeId == "PartDesign::AdditiveBox"] if made else []
        copies_hidden = all(
            not design_insert.copy_body(f).Visibility for f in design_insert.copy_features(comp)
        )
        _out(
            "Edit In Place: Wheel's Box step is here to change, the copies hidden",
            design_insert.in_place(comp)
            and len(made) == 1
            and len(boxes) == 1
            and copies_hidden
            and design_insert.locked_reason(made[0]) == ""
            and design_insert.locked_reason(comp) == "",
            (made, boxes, copies_hidden, design_insert.locked_reason(made[0])),
        )
        cart.undo()
        undone = (design_insert.in_place(comp), len(components.bodies_in(cart, comp)))
        cart.redo()
        made = design_insert.in_place_bodies(comp)
        _out(
            "undo: no longer edited in place (one copy body); redo: edited again",
            undone == (False, 1) and design_insert.in_place(comp) and len(made) == 1,
            (undone, design_insert.in_place(comp), made),
        )
        box = [o for o in made[0].Group if o.TypeId == "PartDesign::AdditiveBox"][0]
        cart.openTransaction("Length")
        box.Length = 20
        cart.commitTransaction()
        cart.recompute()
        changed = design_insert.in_place_changed(comp)
        cart.openTransaction("Save to Wheel")
        design_insert.write_back(comp)
        cart.commitTransaction()
        other = _wheel()
        wheel_file = os.path.join(folder, "Wheel.FCStd")
        _out(
            "written back: Wheel.FCStd holds the 20 mm box, both Wheels show it",
            changed
            and _file_volume(wheel_file) == 2000
            and _volume(cart, comp) == 2000
            and _volume(cart, second) == 2000
            and design_insert.in_place(comp)
            and not design_insert.out_of_date(second)
            and [b.Label for b in design_insert.source_bodies(other)] == ["Body"],
            (
                changed,
                _file_volume(wheel_file),
                _volume(cart, comp),
                _volume(cart, second),
                [b.Label for b in design_insert.source_bodies(other)],
            ),
        )
        _out(
            "nothing changed since: Finish writes nothing",
            not design_insert.in_place_changed(comp),
        )
        cart.openTransaction("Finish Edit In Place")
        design_insert.end_in_place(comp)
        cart.commitTransaction()
        shown = [design_insert.copy_body(f).Visibility for f in design_insert.copy_features(comp)]
        _out(
            "Finish: the step bodies go, the copy shows again (2000), linked as before",
            not design_insert.in_place(comp)
            and len(components.bodies_in(cart, comp)) == 1
            and shown == [True]
            and _volume(cart, comp) == 2000
            and design_insert.locked_reason(components.bodies_in(cart, comp)[0]) != "",
            (design_insert.in_place(comp), components.bodies_in(cart, comp), shown),
        )
    finally:
        _close_all()


def check_edit_in_place_refusals_and_discard():
    """While edited in place: Get Latest is refused with the reason; a step referring to a
    body outside the component is written back with a fixed copy of what it uses; Discard
    leaves Wheel.FCStd as it was."""
    import Part

    from fission180 import components, design_insert

    folder, cart, (comp,) = _project()
    try:
        plate = components.new_body_in(cart, None, "Plate")
        base = cart.addObject("Part::Feature", "PlateShape")
        base.Shape = Part.makeBox(30, 30, 2, V(-40, 0, 0))
        plate.BaseFeature = base
        cart.recompute()
        made = design_insert.start_in_place(comp)
        try:
            design_insert.get_latest(comp)
            refused = ""
        except ValueError as exc:
            refused = str(exc)
        _out("Get Latest while edited in place: refused with the reason", "Finish" in refused)
        binder = made[0].newObject("PartDesign::SubShapeBinder", "Ref")
        binder.Support = [(plate, ("Face6",))]
        cart.recompute()
        area = binder.Shape.Area
        design_insert.write_back(comp)
        wheel = _wheel()
        kept = wheel.getObject("Ref")
        fixed = kept.Support[0][0] if kept is not None and kept.Support else None
        _out(
            "a step made from Plate (outside Wheel): Wheel gets a fixed copy of what it uses",
            fixed is not None
            and fixed.Document is wheel
            and not fixed.Visibility
            and abs(kept.Shape.Area - area) < 1e-6
            and (kept.Shape.BoundBox.Center - binder.Shape.BoundBox.Center).Length < 1e-6,
            (kept, fixed, area),
        )
        made[0].Group[0].Length = 50
        before = os.path.getmtime(os.path.join(folder, "Wheel.FCStd"))
        design_insert.end_in_place(comp)
        _out(
            "Discard: back to the linked copy, Wheel.FCStd as it was",
            not design_insert.in_place(comp)
            and _volume(cart, comp) == 1000
            and os.path.getmtime(os.path.join(folder, "Wheel.FCStd")) == before,
            (_volume(cart, comp),),
        )
    finally:
        _close_all()


def _wheel():
    return [d for d in App.listDocuments().values() if d.Label == "Wheel"][0]


def _edit(cart, comp):
    """Edit In Place on `comp`; {original's name: its copy here}."""
    from fission180 import design_insert

    cart.openTransaction("Edit In Place")
    design_insert.start_in_place(comp)
    cart.commitTransaction()
    names = design_insert._state(comp)[0]
    return {source: cart.getObject(name) for name, source in names.items()}


def _finish(cart, comp, save=None):
    from fission180 import design_insert

    cart.recompute()
    cart.openTransaction("Finish Edit In Place")
    both = design_insert.write_back(comp, save) if design_insert.in_place_changed(comp) else None
    design_insert.end_in_place(comp)
    cart.commitTransaction()
    return both


def _opened(folder, name="Wheel"):
    """The design read from its file, on its own; with the labels of what is broken in it."""
    _close_all()
    doc = App.openDocument(os.path.join(folder, "%s.FCStd" % name))
    doc.recompute(None, True)
    return doc, [o.Label for o in doc.Objects if not o.isValid()]


def check_in_place_parameters():
    """Wheel's size is a parameter: in place the parameter itself can be changed (Cart has one of
    the same name, which stays), a new one is made and used; both are in Wheel after."""
    from fission180 import components, parameters

    folder, cart, (comp,) = _project()
    found = components.active_component
    try:
        wheel = _wheel()
        parameters.add_user(wheel, "side", "mm", "10")
        wheel.Box.setExpression("Length", "Parameters.side")
        wheel.recompute()
        wheel.save()
        parameters.add_user(cart, "side", "mm", "99")
        here = _edit(cart, comp)
        found = components.active_component
        components.active_component = lambda doc=None: comp  # (chosen in the window only)
        seen = {n: float(parameters.container(cart).side) for n in parameters.user_names(cart)}
        parameters.set_user(cart, "side", "14")
        parameters.add_user(cart, "tall", "mm", "side * 2")
        got = parameters.read(cart, "tall / 2")
        here["Box"].setExpression("Height", got.freecad)
        cart.recompute()
        size = here["Body"].Shape.Volume
        components.active_component = found
        outer = float(parameters.container(cart).side)
        _out(
            "in place: Wheel's own parameters are the ones shown and changed (Cart's stay)",
            seen == {"side": 10} and outer == 99 and abs(size - 14 * 10 * 14) < 1e-6,
            (seen, outer, size, got.freecad),
        )
        _finish(cart, comp)
        shown = _volume(cart, comp)
        left = [o.Name for o in cart.Objects if o.TypeId == "App::VarSet"]
        wheel, bad = _opened(folder)
        box = wheel.Box
        _out(
            "... and saved in Wheel: both parameters, the formulas, the shape",
            abs(shown - 1960) < 1e-6
            and left == ["Parameters"]
            and not bad
            and abs(wheel.Body.Shape.Volume - 1960) < 1e-6
            and dict(box.ExpressionEngine).get("Length") == "Parameters.side"
            and "Parameters.tall" in dict(box.ExpressionEngine).get("Height", "")
            and float(wheel.Parameters.tall) == 28,
            (shown, left, bad, box.ExpressionEngine, wheel.Parameters.PropertiesList),
        )
    finally:
        components.active_component = found
        _close_all()


def check_in_place_another_body_joint_and_drawing():
    """Wheel has a second body made from the first, a component joined to another one and a
    drawing of the body. A size changed in place: the second body follows, the joint and the
    drawing are still there, still tied to the same bodies."""
    from fission180 import components, joints
    from Fission180Tests.headless import browser_commands_check as made_by_hand

    folder, cart, (comp,) = _project()
    try:
        wheel = _wheel()
        cap = wheel.addObject("PartDesign::Body", "Cap")
        ref = cap.newObject("PartDesign::SubShapeBinder", "Ref")
        ref.Support = [(wheel.Body, ("Box.Face6",))]
        pad = cap.newObject("PartDesign::Pad", "CapPad")
        pad.Profile = (ref, ["Face1"])
        pad.Length = 3
        one = components.new_component(wheel, "One")
        two = components.new_component(wheel, "Two")
        a = made_by_hand.block(wheel, "A", one, at=(40, 0, 0), size=(8, 8), height=5)
        b = made_by_hand.block(wheel, "B", two, at=(60, 0, 0), size=(8, 8), height=5)
        wheel.recompute()

        def pick(part, body, way):
            face = made_by_hand.face_towards(body.Tip, (0, 0, way))
            found = joints.Pick(part, body.Tip, face)
            return found, joints.snap_candidates(found)[0]

        joint = joints.create_joint(wheel, "revolute", *pick(two, b, -1), *pick(one, a, 1))
        joints.solve(wheel)
        page = wheel.addObject("TechDraw::DrawPage", "Page")
        page.Template = wheel.addObject("TechDraw::DrawSVGTemplate", "Template")
        view = wheel.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [wheel.Body]
        wheel.recompute()
        wheel.save()
        high = two.Placement.Base.z
        tied = [joints.part1(joint).Name, joints.part2(joint).Name]
        name, two, a_tip = joint.Name, two.Name, a.Tip.Name  # (the design is read again)
        here = _edit(cart, comp)
        here["Box"].Length = 20
        here[a_tip].Length = 9  # (B stands on its top)
        there = [o.Label for o in cart.Objects if o.TypeId.startswith("TechDraw")]
        _finish(cart, comp)
        wheel, bad = _opened(folder)
        joint = wheel.getObject(name)
        solved = joints.solve(wheel)
        _out(
            "another body made from it, a joint and a drawing: written back, all still tied",
            not there
            and not bad
            and abs(wheel.Cap.Shape.Volume - 20 * 10 * 3) < 1e-6
            and abs(wheel.Body.Shape.Volume - 2000) < 1e-6
            and joint is not None
            and solved == 0
            and abs(wheel.getObject(two).Placement.Base.z - high - 4) < 1e-6
            and [joints.part1(joint).Name, joints.part2(joint).Name] == tied
            and [o.Name for o in wheel.View.Source] == ["Body"],
            (there, bad, solved, wheel.Cap.Shape.Volume, joint, wheel.View.Source, high,
             wheel.getObject(two).Placement, wheel.Body.Shape.Volume, tied),
        )
    finally:
        _close_all()


def check_in_place_new_and_deleted_steps():
    """Steps added in place (a rounded edge, a boss on a new sketch, a new body) are in Wheel
    after, in that order; a step and a body deleted in place are gone there."""
    from fission180 import bodies, components, timeline_ops
    from Fission180Tests.headless import browser_commands_check as made_by_hand

    folder = tempfile.mkdtemp(prefix="extcomp-")
    try:
        wheel = App.newDocument("Wheel")
        body = made_by_hand.block(wheel, "Body1", None, size=(20, 20), height=5)
        wheel.recompute()
        top = (body.Tip, made_by_hand.face_towards(body.Tip, (0, 0, 1)))
        ring = made_by_hand.circle_on(wheel, body, top, (5, 5), 2, "Ring")
        made_by_hand.boss(wheel, body, ring, (5, 5), 4.0, operation="join")
        spare = made_by_hand.block(wheel, "Spare", None, at=(50, 0, 0), size=(5, 5), height=5)
        wheel.recompute()
        wheel.saveAs(os.path.join(folder, "Wheel.FCStd"))
        main, boss, gone = body.Name, body.Tip.Name, spare.Name
        cart = App.newDocument("Cart")
        cart.UndoMode = 1
        cart.saveAs(os.path.join(folder, "Cart.FCStd"))
        from fission180 import design_insert

        comp = design_insert.insert_linked(cart, wheel)
        cart.recompute()
        here = _edit(cart, comp)
        body = here[main]
        components.activate_body(body)
        cart.openTransaction("Fillet")
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (here[boss], ["Edge1"])
        fillet.Radius = 0.5
        cart.commitTransaction()
        cart.recompute()
        top = (fillet, made_by_hand.face_towards(fillet, (0, 0, 1)))
        ring = made_by_hand.circle_on(cart, body, top, (5, 5), 1, "Ring2")
        made_by_hand.boss(cart, body, ring, (5, 5), 6.0, operation="join")
        extra = made_by_hand.block(cart, "Extra", comp, at=(80, 0, 0), size=(4, 4), height=4)
        bodies.remove_body(here[gone])
        cart.recompute()
        want = (body.Shape.Volume, extra.Shape.Volume)
        steps = [o.TypeId for o in body.Group]
        _finish(cart, comp)
        shown = sorted(
            round(design_insert.copy_body(f).Shape.Volume, 4)
            for f in design_insert.copy_features(comp)
        )
        wheel, bad = _opened(folder)
        body = wheel.getObject(main)
        extra = [o for o in wheel.Objects if o.Label == "Extra" and bodies.is_body(o)]
        order = [n for n in timeline_ops.step_order(wheel)]
        _out(
            "steps and a body added, a body deleted: Wheel has them, whole and in order",
            not bad
            and abs(body.Shape.Volume - want[0]) < 1e-3
            and [o.TypeId for o in body.Group] == steps
            and len(extra) == 1
            and abs(extra[0].Shape.Volume - want[1]) < 1e-6
            and wheel.getObject(gone) is None
            and shown == sorted(round(v, 4) for v in want)
            and order.index(boss) < order.index("Fillet") < order.index(body.Tip.Name),
            (bad, want, body.Shape.Volume, extra, wheel.getObject(gone), shown, order),
        )
    finally:
        _close_all()


def check_in_place_undo_after_finish():
    """Finish, then Ctrl+Z here: still (again) edited in place with the change; the change
    undone too and Finish again: Wheel has its old size back."""
    from fission180 import design_insert

    folder, cart, (comp,) = _project()
    try:
        here = _edit(cart, comp)
        cart.openTransaction("Length")
        here["Box"].Length = 20
        cart.commitTransaction()
        _finish(cart, comp)
        first = _file_volume(os.path.join(folder, "Wheel.FCStd"))
        cart.undo()
        cart.undo()
        cart.recompute()
        again = design_insert.in_place(comp)
        _finish(cart, comp)
        second = _file_volume(os.path.join(folder, "Wheel.FCStd"))
        _out(
            "Finish, undo twice, Finish: Wheel has its old size again",
            (first, again, second, _volume(cart, comp)) == (2000, True, 1000, 1000),
            (first, again, second, _volume(cart, comp)),
        )
        cart.undo()
        cart.redo()
        _out("... undo and redo of that: 1000 still", _volume(cart, comp) == 1000)
    finally:
        _close_all()


def check_in_place_other_design_changed_meanwhile():
    """Wheel changed and saved on its own while it is edited in place here: what was changed
    there and what was changed here are both in it; the same size changed on both sides: ours,
    and it is said."""
    folder, cart, (comp,) = _project()
    try:
        here = _edit(cart, comp)
        here["Box"].Length = 20
        wheel = _wheel()
        wheel.Box.Height = 30
        wheel.recompute()
        wheel.save()
        both = _finish(cart, comp)
        volume = _file_volume(os.path.join(folder, "Wheel.FCStd"))
        _out(
            "changed there meanwhile: both changes are in Wheel (20 x 10 x 30)",
            both == [] and volume == 6000 and _volume(cart, comp) == 6000,
            (both, volume, _volume(cart, comp)),
        )
        here = _edit(cart, comp)
        here["Box"].Width = 5
        wheel = _wheel()
        wheel.Box.Width = 7
        wheel.recompute()
        wheel.save()
        both = _finish(cart, comp)
        volume = _file_volume(os.path.join(folder, "Wheel.FCStd"))
        _out(
            "the same size changed on both sides: the one made here, and it says so",
            both == ["Box"] and volume == 3000,
            (both, volume),
        )
    finally:
        _close_all()


def check_in_place_a_save_that_fails():
    """The save of Wheel fails, or leaves half a file: Wheel.FCStd is byte for byte what it was,
    nothing is left beside it, and Cart is still editing with the change."""
    from fission180 import design_insert

    folder, cart, (comp,) = _project()
    path = os.path.join(folder, "Wheel.FCStd")
    try:
        with open(path, "rb") as f:
            before = f.read()

        def half(doc):
            with open(doc.FileName, "wb") as f:
                f.write(before[: len(before) // 2])

        def full(doc):
            half(doc)
            raise OSError("no space left on device")

        here = None
        for name, save in (("half a file", half), ("no space left", full)):
            here = _edit(cart, comp) if not design_insert.in_place(comp) else here
            here["Box"].Length = 20
            cart.recompute()
            try:
                design_insert.write_back(comp, save)
                said = ""
            except Exception as exc:
                said = str(exc)
            with open(path, "rb") as f:
                after = f.read()
            _out(
                "a save that fails (%s): Wheel.FCStd as it was, still editing" % name,
                said
                and after == before
                and design_insert.in_place(comp)
                and design_insert.in_place_changed(comp)
                and [n for n in os.listdir(folder) if "Wheel" in n] == ["Wheel.FCStd"],
                (said, len(after), len(before), sorted(os.listdir(folder))),
            )
        _finish(cart, comp)
        _out("... and Finish works after that", _file_volume(path) == 2000, _file_volume(path))
    finally:
        _close_all()


def check_in_place_a_design_with_an_inserted_design():
    """Wheel has a Bolt from another folder inserted: in place the Bolt is there, linked and not
    to be changed; a size of Wheel changed: written back with the Bolt still linked to its own
    file, by the way there from Wheel's folder."""
    from fission180 import design_insert

    folder, cart, (comp,) = _project()
    parts = tempfile.mkdtemp(prefix="extcomp-parts-")
    try:
        bolt = App.newDocument("Bolt")
        body = bolt.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 3
        bolt.recompute()
        path = os.path.join(parts, "Bolt.FCStd")
        bolt.saveAs(path)
        wheel = _wheel()
        inner = design_insert.insert_linked(wheel, bolt)
        wheel.recompute()
        wheel.save()
        name, way = inner.Name, inner.Fission180LinkedFile
        cart.saveAs(os.path.join(tempfile.mkdtemp(prefix="extcomp-cart-"), "Cart.FCStd"))
        design_insert.refresh(cart)
        here = _edit(cart, comp)
        found = design_insert.source_path(here[name])
        locked = design_insert.locked_reason(design_insert.copy_body(
            design_insert.copy_features(here[name])[0]))
        here["Box"].Length = 20
        _finish(cart, comp)
        both = sorted(
            round(design_insert.copy_body(f).Shape.Volume, 3)
            for f in design_insert.copy_features(comp)
        )
        wheel, bad = _opened(folder)
        inner = wheel.getObject(name)
        copies = design_insert.copy_features(inner)
        _out(
            "a design with another one inserted in it: still linked to its file after",
            os.path.samefile(found, path)
            and locked != ""
            and both == [27, 2000]
            and not bad
            and inner.Fission180LinkedFile == way
            and len(copies) == 1
            and copies[0].Source is not None
            and copies[0].Source.Document.Label == "Bolt",
            (found, locked, both, bad, inner.Fission180LinkedFile, way, copies),
        )
    finally:
        _close_all()


def check_in_place_components_inside():
    """Wheel has a component with a moved part in it: in place it is a component at its place;
    a size changed in it and the component moved are in Wheel after."""
    from fission180 import components
    from Fission180Tests.headless import browser_commands_check as made_by_hand

    folder, cart, (comp,) = _project()
    try:
        wheel = _wheel()
        hub = components.new_component(wheel, "Hub")
        part = made_by_hand.block(wheel, "HubBody", hub, size=(8, 8), height=5)
        hub.Placement = App.Placement(V(0, 0, 30), App.Rotation())
        wheel.recompute()
        wheel.save()
        hub, part, pad = hub.Name, part.Name, part.Tip.Name
        comp.Placement = App.Placement(V(100, 0, 0), App.Rotation())
        here = _edit(cart, comp)
        box = here[part].Shape.copy()
        box.Placement = here[part].getGlobalPlacement()
        at = (here[hub].Label, tuple(round(v, 4) for v in box.BoundBox.Center))
        here[pad].Length = 10
        here[hub].Placement = App.Placement(V(0, 0, 50), App.Rotation())
        _finish(cart, comp)
        wheel, bad = _opened(folder)
        _out(
            "a component inside it: at its place while edited, changed and moved in Wheel after",
            # (without the window FreeCAD numbers a name in use: the hidden copy has it)
            at[0].rstrip("0123456789") == "Hub"
            and at[1] == (104.0, 4.0, 32.5)
            and not bad
            and abs(wheel.getObject(part).Shape.Volume - 640) < 1e-6
            and wheel.getObject(hub).Placement.Base.z == 50,
            (at, bad, wheel.getObject(part).Shape.Volume, wheel.getObject(hub).Placement),
        )
    finally:
        _close_all()


def check_edit_in_place_of_a_drawn_part():
    """A part made as people make it (a sketched block, a circle on its top with
    Auto project, Fission 180's Extrude): its
    sketch and steps are here to change; written back, its design still opens whole, with one
    body and nothing broken."""
    from fission180 import design_insert
    from Fission180Tests.headless import browser_commands_check as made_by_hand

    folder = tempfile.mkdtemp(prefix="extcomp-")
    try:
        pin = App.newDocument("Pin")
        body = made_by_hand.block(pin, "PinBody", None, size=(10, 10), height=5)
        pin.recompute()
        top = (body.Tip, made_by_hand.face_towards(body.Tip, (0, 0, 1)))
        ring = made_by_hand.circle_on(pin, body, top, (5, 5), 2, "Ring")
        made_by_hand.boss(pin, body, ring, (5, 5), 4.0, operation="join")
        pin.recompute()
        there = [o.TypeId for o in body.Group]
        pin.saveAs(os.path.join(folder, "Pin.FCStd"))
        cart = App.newDocument("Cart")
        cart.UndoMode = 1
        cart.saveAs(os.path.join(folder, "Cart.FCStd"))
        comp = design_insert.insert_linked(cart, pin)
        cart.recompute()
        was = _volume(cart, comp)
        made = design_insert.start_in_place(comp)
        steps = [o.TypeId for o in made[0].Group]
        _out(
            "a drawn part: its two sketches and two extrudes are here",
            steps == there and len(steps) >= 4,
            steps,
        )
        extrude = [o for o in made[0].Group if "Length" in o.PropertiesList][0]
        extrude.Length = float(extrude.Length) * 2
        cart.recompute()
        design_insert.write_back(comp)
        design_insert.end_in_place(comp)
        twice = _volume(cart, comp)
        path = os.path.join(folder, "Pin.FCStd")
        _close_all()
        pin = App.openDocument(path)
        bodies_ = design_insert.source_bodies(pin)
        bad = [o.Label for o in pin.Objects if not o.isValid()]
        here = bodies_[0].Shape.Volume
        _out(
            "... 5 mm higher here and in its design, one body there, nothing broken",
            abs(twice - was - 500) < 1e-3
            and abs(here - twice) < 1e-3
            and [b.Label for b in bodies_] == ["PinBody"]
            and not bad,
            (was, twice, here, [b.Label for b in bodies_], bad),
        )
    finally:
        _close_all()


def check_edit_in_place_saved_and_opened_again():
    """Cart saved while Wheel is edited in place, closed, opened again: still edited in place
    (its step bodies there, the copies hidden), and writing back still works."""
    from fission180 import design_insert

    folder, cart, (comp,) = _project()
    try:
        design_insert.start_in_place(comp)
        path, name = cart.FileName, comp.Name
        cart.save()
        _close_all()
        cart = App.openDocument(path)
        cart.UndoMode = 1
        comp = cart.getObject(name)
        made = design_insert.in_place_bodies(comp)
        box = [o for o in made[0].Group if o.TypeId == "PartDesign::AdditiveBox"][0]
        box.Height = 30
        cart.recompute()
        design_insert.write_back(comp)
        design_insert.end_in_place(comp)
        _out(
            "saved and opened in place: written back after (3000 in the file and here)",
            _file_volume(os.path.join(folder, "Wheel.FCStd")) == 3000
            and _volume(cart, comp) == 3000,
            (_file_volume(os.path.join(folder, "Wheel.FCStd")), _volume(cart, comp)),
        )
    finally:
        _close_all()


def check_in_place_in_and_out():
    """While Wheel is edited in place nothing of this design goes into it or out of it, and it
    is not copied, saved as a copy or unlinked half changed: each is refused with the reason."""
    from fission180 import components, design_insert, instances, save_copy_ui

    folder, cart, (comp,) = _project()
    try:
        plate = components.new_body_in(cart, None, "Plate")
        plate.newObject("PartDesign::AdditiveBox", "PlateBox")
        cart.recompute()
        body = _edit(cart, comp)["Body"]
        why = components.why_not_into(comp, [plate])
        _out("in place: a body of this design does not go in", "edited in place" in why, why)
        why = components.why_not_into(None, [body])
        _out("in place: a body of Wheel does not go out", "edited in place" in why, why)
        _out("in place: other moves are free", not components.why_not_into(None, [plate]))
        tries = {
            "copied": lambda: instances.make_instance(comp, None),
            "saved as a copy": lambda: save_copy_ui.copy_to_design(comp),
            "unlinked": lambda: design_insert.break_link(comp),
        }
        for name, act in tries.items():
            count = len(cart.Objects)
            try:
                act()
                text = ""
            except ValueError as exc:
                text = str(exc)
            _out(
                "in place: Wheel is not %s" % name,
                "Finish Edit In Place" in text and len(cart.Objects) == count,
                (text, count, len(cart.Objects)),
            )
        with open(os.path.join(folder, "Wheel.FCStd"), "rb") as handle:
            before = handle.read()
        cart.removeObject(body.Group[0].Name)
        cart.removeObject(body.Name)
        cart.recompute()
        try:
            design_insert.write_back(comp)
            text = ""
        except ValueError as exc:
            text = str(exc)
        with open(os.path.join(folder, "Wheel.FCStd"), "rb") as handle:
            same = handle.read() == before
        _out("in place: every body deleted: not saved, with the reason", "no body" in text, text)
        _out("in place: ...Wheel.FCStd is as it was", same)
        design_insert.end_in_place(comp)
        shown = design_insert.copy_body(design_insert.copy_features(comp)[0])
        _out(
            "in place: ...and Discard shows the wheel again",
            shown.Visibility and _volume(cart, comp) == 1000,
            (shown.Visibility, _volume(cart, comp)),
        )
        _edit(cart, comp)
        _out("in place: ...it can be edited again", design_insert.in_place(comp))
    finally:
        _close_all()


def check_save_copy_of_a_component_with_an_inserted_design():
    """Save Copy As in a design that has another design inserted: of a component beside it, and
    of the one it is in; the copy finds the inserted design from the folder it is saved in."""
    from fission180 import components, design_insert, save_copy_ui

    folder, cart, (comp,) = _project()

    try:
        frame = components.new_component(cart, "Frame", None)
        body = components.new_body_in(cart, frame, "Bar")
        body.newObject("PartDesign::AdditiveBox", "BarBox")
        cart.recompute()
        cart.save()
        names = frame.Name, comp.Name
        path = os.path.join(folder, "Frame.FCStd")
        save_copy_ui.save_copy_to(frame, path)
        there, bad = _opened(folder, "Frame")
        got = [round(b.Shape.Volume) for b in there.Objects if components.is_body(b)]
        _out("save copy: a component beside an inserted design", got == [1000] and not bad, got)

        cart, bad = _opened(folder, "Cart")
        frame, comp = [cart.getObject(n) for n in names]
        components.place(comp, frame)
        cart.recompute()
        os.mkdir(os.path.join(folder, "sub"))
        save_copy_ui.save_copy_to(frame, os.path.join(folder, "sub", "Frame.FCStd"))
        there, bad = _opened(os.path.join(folder, "sub"), "Frame")
        linked = design_insert.linked_components(there)
        _out(
            "save copy: with an inserted design in it: still inserted there",
            len(linked) == 1
            and not bad
            and os.path.samefile(
                design_insert.source_path(linked[0]), os.path.join(folder, "Wheel.FCStd")
            )
            and _volume(there, linked[0]) == 1000,
            (linked, bad, [getattr(c, design_insert.LINKED_FILE, "") for c in linked]),
        )
        left = sorted(n for _d, _s, names in os.walk(folder) for n in names if "Std" in n and n[0] != "v")
        wanted = ["Cart.FCStd", "Frame.FCStd", "Frame.FCStd", "Wheel.FCStd"]
        _out("save copy: no other file is left behind", left == wanted, left)
    finally:
        _close_all()


# -- a design saved with changes of the other one that were not -----------------------------------
def check_saved_with_unsaved_changes_of_the_other_design():
    """Wheel is open with a change that is not saved; Cart takes it and is saved. Opened again, Cart shows the Wheel of
    Wheel's file, and says so once. Nothing is said where nothing changed, nor twice of a Wheel that was saved since."""
    from fission180 import design_insert

    folder, cart, (comp,) = _project()
    path = os.path.join(folder, "Cart.FCStd")

    def again():
        _close_all()
        doc = App.openDocument(path)
        one = design_insert.linked_components(doc)[0]
        before = _volume(doc, one)
        return doc, (before, design_insert.bring_up(doc), _volume(doc, one), design_insert.bring_up(doc))

    try:
        _doc, seen = again()
        _out("nothing changed: nothing is said", seen == (1000, "", 1000, ""), seen)
        doc = _doc
        _wheel().getObject("Box").Length = 25
        _wheel().recompute()
        doc.recompute()
        held = _volume(doc, design_insert.linked_components(doc)[0])
        doc.save()
        doc, seen = again()
        words = "Shown as last saved in its own design: Wheel (this design still held another shape of it)."
        _out("saved with an unsaved Wheel: the saved one is shown, and it is said",
             held == 2500 and seen == (2500, words, 1000, ""), (held, seen))
        # both: held with an unsaved change, and Wheel saved with another one since
        _wheel().getObject("Box").Length = 25
        _wheel().recompute()
        doc.recompute()
        doc.save()
        _close_all()
        wheel = App.openDocument(os.path.join(folder, "Wheel.FCStd"))
        wheel.getObject("Box").Length = 30
        wheel.recompute()
        wheel.save()
        doc, seen = again()
        _out("Wheel saved since: that is what is said, once",
             seen[2] == 3000 and seen[1].startswith("Brought up to date with the saved design: Wheel")
             and "Shown as" not in seen[1] and seen[3] == "", seen)
    finally:
        _close_all()


def main(only=None):
    checks = [
        v
        for k, v in sorted(globals().items())
        if k.startswith("check_") and callable(v) and (not only or k[6:] in only)
    ]
    for check in checks:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("extcomp done %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
