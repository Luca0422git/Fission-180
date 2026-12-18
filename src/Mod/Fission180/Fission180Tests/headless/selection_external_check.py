# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless checks of Selection Sets (fission180/selection_sets.py) and of external components
(fission180/design_insert.py: Get Latest, out of date, brought up to date on open, not edited
in place), in real FreeCAD without a window (run by
Fission180Tests/unit/test_selection_external_freecad.py). Each check prints one line:

    selext OK <name>
    selext FAIL <name>: <what was found>

and the run ends with "selext done <count>".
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
        print("selext OK %s" % name, flush=True)
    else:
        print("selext FAIL %s: %s" % (name, detail), flush=True)


def _close(doc):
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _face_at(shape, z):
    for i, face in enumerate(shape.Faces):
        box = face.BoundBox
        if box.ZLength < 1e-9 and abs(box.ZMin - z) < 1e-9:
            return "Face%d" % (i + 1)
    return None


def _block(doc):
    from fission180 import components

    comp = components.new_component(doc, "Block", None)
    body = components.new_body_in(doc, comp, label="Body1")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 20, 10, 5
    doc.recompute()
    return comp, body


# -- Selection Sets --------------------------------------------------------------------------------
def check_a_set_keeps_its_faces_through_later_steps():
    """A set of a block's top face and the block's component: a hole and a boss added later
    renumber the faces: the set still selects the top face (FreeCAD's element map), the
    component whole; Update puts other things in; each change is one undo step; saved and
    opened again it is the same."""
    from fission180 import selection_sets as sets

    doc = App.newDocument("SelSet")
    doc.UndoMode = 1
    saved = os.path.join(tempfile.mkdtemp(prefix="selext-"), "sets.FCStd")
    try:
        comp, body = _block(doc)
        top = _face_at(body.Shape, 5.0)
        doc.openTransaction("Create Selection Set")
        made = sets.create(doc, [(body.Tip, top), (comp, "")])
        doc.commitTransaction()
        _out(
            "a set of the top face and the component, named Selection Set1",
            made.Label == "Selection Set1"
            and sets.members(made) == [(comp, ""), (body, top)]
            and sets.describe(made) == "1 component, 1 face",
            (made.Label, sets.members(made), sets.describe(made)),
        )
        doc.openTransaction("Hole")
        hole = body.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 1, 5
        hole.Placement = App.Placement(V(15, 5, 0), App.Rotation())
        boss = body.newObject("PartDesign::AdditiveBox", "Boss")
        boss.Length, boss.Width, boss.Height = 3, 3, 3
        boss.Placement = App.Placement(V(-3, 0, 0), App.Rotation())
        doc.commitTransaction()
        doc.recompute()
        found = [(o, e) for o, e in sets.members(made) if e]
        face = body.Shape.getElement(found[0][1]) if found else None
        _out(
            "after a hole and a boss renumbered the faces it still selects the top face",
            face is not None
            and abs(face.BoundBox.ZMin - 5) < 1e-9
            and face.BoundBox.ZLength < 1e-9
            and abs(face.BoundBox.XLength - 20) < 1e-9,
            (found, face and face.BoundBox),
        )
        bottom = _face_at(body.Shape, 0.0)
        doc.openTransaction("Update")
        sets.update(made, [(body.Tip, bottom)])
        doc.commitTransaction()
        updated = sets.members(made)
        doc.undo()
        back = sets.members(made)
        doc.redo()
        _out(
            "Update holds what is selected now; one undo puts the old things back",
            updated == [(body, bottom)] and len(back) == 2 and sets.members(made) == updated,
            (updated, back),
        )
        doc.undo()  # (the top face and the component again)
        body_name = body.Name
        doc.saveAs(saved)
        _close(doc)
        doc = App.openDocument(saved)
        doc.recompute()
        again = sets.selection_sets(doc)
        body = doc.getObject(body_name)
        found = [(o, e) for o, e in sets.members(again[0]) if e] if again else []
        face = body.Shape.getElement(found[0][1]) if found else None
        _out(
            "saved and opened again: the set, the same things",
            len(again) == 1
            and again[0].Label == "Selection Set1"
            and face is not None
            and abs(face.BoundBox.ZMin - 5) < 1e-9,
            (again, found),
        )
    finally:
        _close(doc)


def check_a_lost_edge_is_found_again():
    """An edge FreeCAD loses track of (a boss built against its face splits it) is found again
    by what it was (its place and kind)."""
    from fission180 import selection_sets as sets

    doc = App.newDocument("SelLost")
    try:
        _comp, body = _block(doc)
        edge = None
        for i, e in enumerate(body.Shape.Edges):
            mid = e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
            if abs(mid.x - 10) < 1e-9 and abs(mid.y) < 1e-9 and abs(mid.z - 5) < 1e-9:
                edge = "Edge%d" % (i + 1)  # the top front edge, x 0..20
        made = sets.create(doc, [(body.Tip, edge)])
        boss = body.newObject("PartDesign::AdditiveBox", "Boss")
        boss.Length, boss.Width, boss.Height = 4, 4, 4
        boss.Placement = App.Placement(V(-4, -4, 5), App.Rotation())
        doc.recompute()
        found = sets.members(made)
        el = body.Shape.getElement(found[0][1]) if found else None
        mid = el.valueAt(0.5 * (el.FirstParameter + el.LastParameter)) if el else None
        _out(
            "a renumbered or lost edge: the set still selects the top front edge",
            el is not None and abs(mid.y) < 1e-9 and abs(mid.z - 5) < 1e-9,
            (edge, found, mid),
        )
    finally:
        _close(doc)


def check_a_deleted_body_leaves_the_set():
    """A set of a second body and the block's top face: the second body deleted (Fission 180's
    Delete), the set keeps the face; undo puts the body back in it."""
    from fission180 import components, delete, selection_sets as sets

    doc = App.newDocument("SelDeleted")
    doc.UndoMode = 1
    try:
        comp, body = _block(doc)
        other = components.new_body_in(doc, comp, label="Body2")
        box = other.newObject("PartDesign::AdditiveBox", "Box")
        box.Placement = App.Placement(V(30, 0, 0), App.Rotation())
        doc.recompute()
        made = sets.create(doc, [(other, ""), (body.Tip, _face_at(body.Shape, 5))])
        before = sets.describe(made)
        doc.openTransaction("Delete")
        delete.delete_bodies(doc, [other])
        doc.commitTransaction()
        doc.recompute()
        after = sets.describe(made)
        doc.undo()
        doc.recompute()
        back = sets.describe(made)
        _out(
            "a deleted body leaves the set (the face stays); undo puts it back",
            before == "1 body, 1 face" and after == "1 face" and back == before,
            (before, after, back),
        )
    finally:
        _close(doc)


def check_a_set_is_no_timeline_step():
    from fission180 import selection_sets as sets, timeline_ops

    doc = App.newDocument("SelTimeline")
    try:
        comp, body = _block(doc)
        made = sets.create(doc, [(comp, "")])
        names = timeline_ops.timeline(doc).names()
        try:
            sets.create(doc, [])
            refused = ""
        except sets.SetError as exc:
            refused = str(exc)
        _out(
            "a set is not a timeline step; an empty one is refused with the reason",
            made.Name not in names and "Select something" in refused,
            (names, refused),
        )
    finally:
        _close(doc)


# -- external components ---------------------------------------------------------------------------
def _project():
    """A project folder with Wheel.FCStd (a 10 mm box) and Cart.FCStd (a design with Wheel
    inserted, linked), Cart saved; returns (folder, cart document, the Wheel component)."""
    from fission180 import design_insert

    folder = tempfile.mkdtemp(prefix="selext-link-")
    wheel = App.newDocument("Wheel")
    body = wheel.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    wheel.recompute()
    wheel.saveAs(os.path.join(folder, "Wheel.FCStd"))
    cart = App.newDocument("Cart")
    cart.UndoMode = 1
    cart.saveAs(os.path.join(folder, "Cart.FCStd"))
    cart.openTransaction("Insert")
    comp = design_insert.insert_linked(cart, wheel)
    cart.commitTransaction()
    cart.recompute()
    cart.save()
    return folder, cart, comp


def _changed_elsewhere(folder, length):
    """Another program saves Wheel.FCStd with a longer box (a copy edited and written over
    it): the Wheel open here still has the old one."""
    other = App.openDocument(os.path.join(folder, "Wheel.FCStd"))
    edit = os.path.join(folder, "edit", "Wheel.FCStd")
    os.makedirs(os.path.dirname(edit), exist_ok=True)
    shutil.copy(os.path.join(folder, "Wheel.FCStd"), edit)
    copy = App.openDocument(edit)
    copy.getObject("Box").Length = length
    copy.recompute()
    copy.save()
    App.closeDocument(copy.Name)
    shutil.copy(edit, os.path.join(folder, "Wheel.FCStd"))
    return other


def _volume(cart, comp):
    from fission180 import components

    return round(components.bodies_in(cart, comp)[0].Shape.Volume, 4)


def check_get_latest():
    """Wheel's file changed by another program: the linked component is out of date, keeps
    its old solid until Get Latest, which brings the new one in."""
    from fission180 import design_insert

    folder, cart, comp = _project()
    try:
        first = _volume(cart, comp)
        _changed_elsewhere(folder, 30)
        cart.recompute()
        stale = design_insert.out_of_date(comp)
        before = _volume(cart, comp)
        changed = design_insert.get_latest(comp)
        after = _volume(cart, comp)
        _out(
            "changed on disk: out of date, the old solid until Get Latest, then the new one",
            first == 1000
            and stale
            and before == 1000
            and changed
            and after == 3000
            and not design_insert.out_of_date(comp),
            (first, stale, before, changed, after),
        )
        _out(
            "Get Latest again: nothing changed",
            design_insert.get_latest(comp) is False,
        )
    finally:
        for name in list(App.listDocuments()):
            _close(App.getDocument(name))


def check_get_latest_takes_every_occurrence():
    """Wheel inserted twice: one Get Latest brings both up to date (Fusion: the occurrences
    of one external component)."""
    from fission180 import design_insert

    folder, cart, comp = _project()
    try:
        wheel = [App.getDocument(n) for n in App.listDocuments() if n.startswith("Wheel")][0]
        cart.openTransaction("Insert")
        second = design_insert.insert_linked(cart, wheel)
        cart.commitTransaction()
        cart.recompute()
        cart.save()
        _changed_elsewhere(folder, 20)
        stale = (design_insert.out_of_date(comp), design_insert.out_of_date(second))
        design_insert.get_latest(comp)
        _out(
            "both out of date; one Get Latest brings both (2000 each)",
            stale == (True, True)
            and _volume(cart, comp) == 2000
            and _volume(cart, second) == 2000
            and not design_insert.out_of_date(second),
            (stale, _volume(cart, comp), _volume(cart, second)),
        )
    finally:
        for name in list(App.listDocuments()):
            _close(App.getDocument(name))


def check_brought_up_to_date_on_open():
    """Cart closed; Wheel changed by another program; Cart opened again: the component is
    brought up to date at once and its name is given for the notice."""
    from fission180 import design_insert

    folder, cart, comp = _project()
    try:
        path, name = cart.FileName, comp.Name
        for doc_name in list(App.listDocuments()):
            _close(App.getDocument(doc_name))
        _changed_elsewhere(folder, 40)
        for doc_name in list(App.listDocuments()):
            _close(App.getDocument(doc_name))
        cart = App.openDocument(path)
        cart.recompute()
        comp = cart.getObject(name)
        stale = design_insert.out_of_date(comp)
        updated = design_insert.on_opened(cart)
        _out(
            "opened after its design changed: brought up to date, said by name",
            stale and updated == [comp.Label] and _volume(cart, comp) == 4000,
            (stale, updated, _volume(cart, comp)),
        )
        _out("opened again with nothing changed: nothing said", design_insert.on_opened(cart) == [])
    finally:
        for doc_name in list(App.listDocuments()):
            _close(App.getDocument(doc_name))


def check_an_older_insert_gets_its_stamp_quietly():
    """A design whose Wheel was inserted before Get Latest existed (no stamp): opened, nothing
    is said and nothing is out of date; Wheel changed afterwards: out of date."""
    from fission180 import design_insert

    folder, cart, comp = _project()
    try:
        comp.removeProperty(design_insert.LINKED_STAMP)
        cart.save()
        path, name = cart.FileName, comp.Name
        for doc_name in list(App.listDocuments()):
            _close(App.getDocument(doc_name))
        cart = App.openDocument(path)
        cart.recompute()
        comp = cart.getObject(name)
        said = design_insert.on_opened(cart)
        quiet = said == [] and not design_insert.out_of_date(comp)
        _changed_elsewhere(folder, 20)
        _out(
            "an older insert: nothing said when opened; out of date once Wheel changes",
            quiet and design_insert.out_of_date(comp),
            (said, design_insert.out_of_date(comp)),
        )
    finally:
        for doc_name in list(App.listDocuments()):
            _close(App.getDocument(doc_name))


def check_not_edited_in_place():
    """A step added to a body of the linked component is refused with the reason (open the
    design or Break Link); after Break Link it is taken."""
    from fission180 import bodies, components, design_insert

    _folder, cart, comp = _project()
    try:
        body = components.bodies_in(cart, comp)[0]
        try:
            bodies.insert_after_tip(body, "PartDesign::AdditiveBox", "Extra")
            refused = ""
        except ValueError as exc:
            refused = str(exc)
        _out(
            "a step in the linked body is refused with the reason",
            "Wheel.FCStd" in refused and "Break Link" in refused and "open" in refused,
            refused,
        )
        from fission180 import extrude

        try:
            extrude._insert(body, "PartDesign::Pad", "Pad")
            by_extrude = ""
        except ValueError as exc:
            by_extrude = str(exc)
        _out(
            "an Extrude or Press Pull step there is refused too",
            "Break Link" in by_extrude and by_extrude == refused,
            by_extrude,
        )
        _out(
            "the reason is given for the component, its body and its steps alike",
            design_insert.locked_reason(comp) == refused
            and design_insert.locked_reason(body.Tip) == refused
            and design_insert.locked_reason(cart.getObject("Body") or comp) in ("", refused),
        )
        cart.openTransaction("Break Link")
        design_insert.break_link(comp)
        cart.commitTransaction()
        body = components.bodies_in(cart, comp)[0]
        made = bodies.insert_after_tip(body, "PartDesign::AdditiveBox", "Extra")
        _out(
            "after Break Link the component is part of the design: the step is taken",
            made is not None and design_insert.locked_reason(body) == "",
        )
    finally:
        for doc_name in list(App.listDocuments()):
            _close(App.getDocument(doc_name))


def main():
    checks = [v for k, v in sorted(globals().items()) if k.startswith("check_") and callable(v)]
    for check in checks:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("selext done %d" % len(checks), flush=True)


if __name__ == "__main__":
    main()
