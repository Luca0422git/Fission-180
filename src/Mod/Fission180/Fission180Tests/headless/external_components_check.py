# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless checks of Edit In Place (fission180/design_insert.py: the other design's steps copied
in, written back to its file, every copy following; refused when something else there hangs on
them), in real FreeCAD without a window (run by unit/test_external_components_freecad.py). Each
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
        names = [n for n in z.namelist() if n.endswith(".brp") or n.endswith(".brep")]
        best = 0.0
        for n in names:
            data = z.read(n)
            tmp = os.path.join(tempfile.mkdtemp(prefix="extcomp-brep-"), "s.brp")
            with open(tmp, "wb") as f:
                f.write(data)
            shape = Part.Shape()
            try:
                shape.read(tmp)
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
        other = design_insert.write_back(comp)
        cart.commitTransaction()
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
    body outside the component cannot be written back (the reason names it); Discard leaves
    Wheel.FCStd as it was."""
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
        before = os.path.getmtime(os.path.join(folder, "Wheel.FCStd"))
        try:
            design_insert.write_back(comp)
            refused = ""
        except ValueError as exc:
            refused = str(exc)
        _out(
            "a step referring to Plate (outside Wheel): not written back, the reason names it",
            "Plate" in refused and os.path.getmtime(os.path.join(folder, "Wheel.FCStd")) == before,
            refused,
        )
        design_insert.end_in_place(comp)
        _out(
            "Discard: back to the linked copy, Wheel.FCStd as it was",
            not design_insert.in_place(comp)
            and _volume(cart, comp) == 1000
            and os.path.getmtime(os.path.join(folder, "Wheel.FCStd")) == before,
        )
    finally:
        _close_all()


def check_edit_in_place_refused_when_other_things_hang_on_the_body():
    """A body that a parameter of its design drives, or that another body there is made from,
    could not be put back without breaking it: refused before anything is changed, with the
    names."""
    from fission180 import components, design_insert

    folder, cart, (comp,) = _project()
    try:
        wheel = [d for d in App.listDocuments().values() if d.Label == "Wheel"][0]
        sizes = wheel.addObject("App::VarSet", "Sizes")
        sizes.addProperty("App::PropertyLength", "Side")
        sizes.Side = 10
        wheel.Box.setExpression("Length", "Sizes.Side")
        wheel.recompute()
        wheel.save()

        def refusal():
            bodies_before = len(components.bodies_in(cart, comp))
            try:
                design_insert.start_in_place(comp)
                return "", False
            except ValueError as exc:
                same = len(components.bodies_in(cart, comp)) == bodies_before
                return str(exc), same and not design_insert.in_place(comp)

        text, same = refusal()
        _out("a parameter drives it: refused by name", "Sizes" in text and "Open" in text and same, text)
        wheel = [d for d in App.listDocuments().values() if d.Label == "Wheel"][0]
        wheel.Box.setExpression("Length", None)
        wheel.removeObject("Sizes")
        cap = wheel.addObject("PartDesign::Body", "Cap")
        ref = cap.newObject("PartDesign::SubShapeBinder", "Ref")
        ref.Support = [(wheel.Body, ("Box.Face6",))]
        wheel.recompute()
        wheel.save()
        text, same = refusal()
        _out("another body is made from it: refused by name", "Ref" in text and same, text)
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


def main():
    checks = [v for k, v in sorted(globals().items()) if k.startswith("check_") and callable(v)]
    for check in checks:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("extcomp done %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
