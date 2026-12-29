# SPDX-License-Identifier: LGPL-2.1-or-later
"""Edit In Place of an external component (Fusion: right-click the external component > Edit
In Place; its timeline shows, the rest of the design stays for reference; Finish Edit In Place
at the top of the canvas; the change is saved to its design and shows wherever it is used).
Real input: the browser's right-click menu, Ctrl+Z / Ctrl+Y / Ctrl+S, Q (Press Pull), clicks
on faces, the bar's buttons.

Cart (a plate) with Wheel.FCStd (a 10 mm box) inserted twice: Wheel at 0, Wheel (2) at X 30.
E1  Right-click Wheel > Edit In Place: the bar over the view names it; Wheel is the active
    component; the timeline shows Wheel's Box step; Wheel's browser rows show one body (the
    copy is hidden); Wheel (2) is as it was.
E2  Ctrl+Z: no longer edited in place, the bar goes; Ctrl+Y: edited again.
E3  Q, click Wheel's +X face, 10, Enter: Wheel is 2000 here; Wheel (2) and Wheel.FCStd
    still 1000.
E4  Finish Edit In Place (the bar): Wheel.FCStd holds 2000, both Wheels show 2000, the bar
    goes, Wheel is linked as before (its body cannot be changed here again).
E5  Ctrl+Z: edited in place again (the file keeps its new version); Ctrl+Y: finished.
E6  Wheel (2) > Edit In Place; Press Pull 10 more (3000); Ctrl+S: Wheel.FCStd holds 3000,
    still edited in place, Wheel shows 3000.
E7  Press Pull 10 more (4000); Discard Changes: back to 3000, the file still 3000.
E8  Wheel's width is its parameter `side` (Cart has one too, 99): Edit In Place, Change
    Parameters shows Wheel's `side`, 20 typed: 6000 here; Finish: Wheel.FCStd holds 6000,
    Cart's `side` is still 99.
"""

import os
import shutil
import tempfile
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import params_steps
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"


def cart():
    return App.getDocument("Cart") if "Cart" in App.listDocuments() else None


def comp(label="Wheel"):
    return x.comp(label, cart())


def copy_volume(label="Wheel"):
    from fission180 import design_insert

    c = comp(label)
    found = [design_insert.copy_body(f) for f in design_insert.copy_features(c)] if c else []
    return round(found[0].Shape.Volume, 3) if found and found[0] is not None else None


def edited_volume(label="Wheel"):
    from fission180 import design_insert

    c = comp(label)
    found = design_insert.in_place_bodies(c) if c is not None else []
    return round(found[0].Shape.Volume, 3) if found else None


def in_place(label="Wheel"):
    from fission180 import design_insert

    c = comp(label)
    return c is not None and design_insert.in_place(c)


def bar():
    from fission180 import edit_in_place_ui

    return edit_in_place_ui.bar()


def bar_gone():
    return bar() is None


def bar_shown():
    return bar() is not None


def wheel_tab():
    """True when Wheel, open only for its links, got a tab of its own."""
    docs = [d for d in App.listDocuments().values() if d.Label == "Wheel"]
    return any(Gui.getDocument(d.Name).mdiViewsOfType("Gui::View3DInventor") for d in docs)


def file_volume():
    """The solid saved in Wheel.FCStd, read from the file itself."""
    import Part

    best = 0.0
    with zipfile.ZipFile(s["wheel"]) as z:
        for name in z.namelist():
            if not name.endswith((".brp", ".bin")):
                continue
            tmp = os.path.join(s["scratch"], "s" + name[-4:])
            with open(tmp, "wb") as f:
                f.write(z.read(name))
            shape = Part.Shape()
            try:
                shape.importBinary(tmp) if name.endswith(".bin") else shape.read(tmp)
                best = max(best, shape.Volume)
            except Exception:
                pass
    return round(best, 3)


def setup():
    import Part

    from fission180 import components, design_insert, parameters

    Gui.activateWorkbench("Fission180Workbench")
    App.ParamGet(PREFS).SetBool("AskDescription", False)  # (Ctrl+S saves without a question)
    s["folder"] = tempfile.mkdtemp(prefix="fission180-eip-")
    s["scratch"] = tempfile.mkdtemp(prefix="fission180-eip-read-")
    wheel = App.newDocument("Wheel")
    body = wheel.addObject("PartDesign::Body", "Body")
    box = wheel.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length = box.Width = box.Height = 10
    parameters.add_user(wheel, "side", "mm", "10")
    box.setExpression("Width", "Parameters.side")
    wheel.recompute()
    s["wheel"] = os.path.join(s["folder"], "Wheel.FCStd")
    wheel.saveAs(s["wheel"])
    doc = App.newDocument("Cart")
    parameters.add_user(doc, "side", "mm", "99")
    plate = components.new_body_in(doc, None, "Plate")
    base = doc.addObject("Part::Feature", "PlateShape")
    base.Shape = Part.makeBox(40, 30, 2, App.Vector(-60, 0, 0))
    plate.BaseFeature = base
    doc.recompute()
    doc.saveAs(os.path.join(s["folder"], "Cart.FCStd"))
    design_insert.insert_linked(doc, wheel, None)
    second = design_insert.insert_linked(doc, wheel, None)
    second.Placement = App.Placement(V(30, 0, 0), App.Rotation())
    doc.recompute()
    doc.save()
    path, plate_name = doc.FileName, plate.Name
    for name in list(App.listDocuments()):  # (opened again: Wheel is read only for its links)
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    doc = App.openDocument(path)
    components.activate_body(doc.getObject(plate_name))
    h.fit()


# -- E1 ----------------------------------------------------------------------------------------
def e1_start():
    entries = [e for e, _on in t.row_menu_entries("Wheel")]
    h.check("E1 the menu has Edit In Place", "Edit In Place" in entries, entries)
    h.check("E1 not Finish Edit In Place yet", "Finish Edit In Place" not in entries, entries)
    t.row_menu("Wheel", "Edit In Place")


e1_start.done = bar_shown
e1_start.done_what = "the Edit In Place bar (it follows the design twice a second)"


def e1_check():
    from fission180 import components

    b = bar()
    h.check("E1 the bar names Wheel", b is not None and "Wheel" in b.label.text(), b)
    h.check("E1 Wheel is edited in place", in_place())
    active = components.active_component(cart())
    h.check("E1 Wheel is the active component", active is comp(), active and active.Label)
    titles = i.timeline_titles()
    h.check(
        "E1 the timeline shows Wheel's Box step", any(tt.startswith("Box") for tt in titles), titles
    )
    h.check(
        "E1 one body row in Wheel (its copy hidden)",
        len([b for b in t.labels() if b.startswith("Body")]) == 2,
        t.labels(),
    )
    h.check("E1 Wheel (2) is not edited", not in_place("Wheel (2)"))
    h.check("E1 no tab for Wheel", not wheel_tab())
    h.check("E1 it says how to finish", "Finish Edit In Place" in x.told(), x.told())
    h.shot("1-edit-in-place")
    t.ctrl("z")


e1_check.done = bar_gone
e1_check.done_what = "the bar to go after Ctrl+Z"


# -- E2 ----------------------------------------------------------------------------------------
def e2_undone():
    h.check("E2 Ctrl+Z: no longer edited in place", not in_place())
    h.check("E2 the copy is back", copy_volume() == 1000, copy_volume())
    t.ctrl("y")


e2_undone.done = bar_shown
e2_undone.done_what = "the bar again after Ctrl+Y"


def e2_redone():
    h.check("E2 Ctrl+Y: edited in place again", in_place())
    from fission180 import components, design_insert

    made = design_insert.in_place_bodies(comp())
    if made:
        components.activate_body(made[0])  # (the step bodies are what Press Pull changes)
    Gui.Selection.clearSelection()
    h.press("q")


# -- E3 ----------------------------------------------------------------------------------------
def e3_face():
    h.click(V(10, 5, 5))


def e3_distance():
    from fission180 import presspull_ui

    p = presspull_ui.PressPullPanel.last
    h.check(
        "E3 Press Pull took Wheel's face",
        p is not None and p.mode == "faces",
        p and p.message.text(),
    )
    h.keyboard_text("10")


def e3_ok():
    h.press(QtCore.Qt.Key_Return)


def e3_check():
    h.check("E3 the dialog closed", not Gui.Control.activeDialog())
    h.check("E3 Wheel is 2000 here", edited_volume() == 2000, edited_volume())
    h.check(
        "E3 Wheel (2) is still 1000", copy_volume("Wheel (2)") == 1000, copy_volume("Wheel (2)")
    )
    h.check("E3 Wheel.FCStd still holds 1000", file_volume() == 1000, file_volume())
    b = bar()
    if b is not None:
        w.click(b.finish)


e3_check.done = bar_gone
e3_check.done_what = "Finish Edit In Place to end (the bar goes)"


# -- E4 ----------------------------------------------------------------------------------------
def e4_check():
    from fission180 import design_insert

    h.check("E4 Wheel.FCStd holds 2000", file_volume() == 2000, file_volume())
    h.check("E4 Wheel shows 2000", copy_volume() == 2000, copy_volume())
    h.check("E4 Wheel (2) shows 2000", copy_volume("Wheel (2)") == 2000, copy_volume("Wheel (2)"))
    h.check("E4 no longer edited in place", not in_place())
    body = design_insert.copy_body(design_insert.copy_features(comp())[0])
    h.check("E4 linked as before", design_insert.locked_reason(body) != "")
    h.check("E4 it says so", "saved to its design" in x.told(), x.told())
    h.check("E4 neither is out of date", not design_insert.out_of_date(comp("Wheel (2)")))
    h.shot("2-finished")
    t.ctrl("z")


e4_check.done = bar_shown
e4_check.done_what = "the bar again after Ctrl+Z"


# -- E5 ----------------------------------------------------------------------------------------
def e5_undone():
    h.check("E5 Ctrl+Z: edited in place again", in_place())
    h.check("E5 its step body is 2000", edited_volume() == 2000, edited_volume())
    t.ctrl("y")


e5_undone.done = bar_gone
e5_undone.done_what = "the bar to go after Ctrl+Y"


def e5_redone():
    h.check("E5 Ctrl+Y: finished again", not in_place())
    t.row_menu("Wheel (2)", "Edit In Place")


e5_redone.done = bar_shown
e5_redone.done_what = "the bar for Wheel (2)"


# -- E6 ----------------------------------------------------------------------------------------
def e6_press_pull():
    h.check("E6 Wheel (2) is edited in place", in_place("Wheel (2)"))
    Gui.Selection.clearSelection()
    h.press("q")


def e6_face():
    h.click(V(50, 5, 5))  # (+X face of Wheel (2), 20 long now, at X 30)


def e6_distance():
    h.keyboard_text("10")


def e6_ok():
    h.press(QtCore.Qt.Key_Return)


def e6_save():
    h.check(
        "E6 Wheel (2) is 3000 here", edited_volume("Wheel (2)") == 3000, edited_volume("Wheel (2)")
    )
    t.ctrl("s")


def e6_saved():
    return file_volume() == 3000 and not Gui.getDocument("Cart").Modified


e6_save.done = e6_saved
e6_save.done_what = "Ctrl+S to write Wheel.FCStd and save Cart"


def e6_check():
    h.check("E6 Ctrl+S: Wheel.FCStd holds 3000", file_volume() == 3000, file_volume())
    h.check("E6 still edited in place", in_place("Wheel (2)"))
    h.check("E6 Wheel shows 3000", copy_volume() == 3000, copy_volume())
    Gui.Selection.clearSelection()
    h.press("q")


# -- E7 ----------------------------------------------------------------------------------------
def e7_face():
    h.click(V(60, 5, 5))


def e7_distance():
    h.keyboard_text("10")


def e7_ok():
    h.press(QtCore.Qt.Key_Return)


def e7_discard():
    h.check(
        "E7 Wheel (2) is 4000 here", edited_volume("Wheel (2)") == 4000, edited_volume("Wheel (2)")
    )
    b = bar()
    if h.check("E7 the bar", b is not None):
        w.click(b.discard)


e7_discard.done = bar_gone
e7_discard.done_what = "Discard Changes to end (the bar goes)"


def e7_check():
    h.check(
        "E7 Discard: Wheel (2) shows 3000",
        copy_volume("Wheel (2)") == 3000,
        copy_volume("Wheel (2)"),
    )
    h.check("E7 the file still holds 3000", file_volume() == 3000, file_volume())
    h.check("E7 not edited in place", not in_place("Wheel (2)"))


# -- E8 ----------------------------------------------------------------------------------------
def e8_start():
    t.row_menu("Wheel", "Edit In Place")


e8_start.done = bar_shown
e8_start.done_what = "the bar for Wheel"


def e8_check():
    from fission180 import parameters

    h.check("E8 Wheel is 6000 here", edited_volume() == 6000, edited_volume())
    own = float(cart().getObject("Parameters").side)
    h.check("E8 Cart's own side is still 99", own == 99, own)
    h.check("E8 the parameters shown are Wheel's", float(parameters.container(cart()).side) == 20)
    h.shot("3-parameters")
    b = bar()
    if b is not None:
        w.click(b.finish)


e8_check.done = bar_gone
e8_check.done_what = "Finish Edit In Place to end (the bar goes)"


def e8_finished():
    h.check("E8 no tab for Wheel", not wheel_tab())
    h.check("E8 Wheel.FCStd holds 6000", file_volume() == 6000, file_volume())
    h.check("E8 Wheel (2) shows 6000", copy_volume("Wheel (2)") == 6000, copy_volume("Wheel (2)"))


def cleanup():
    for name in list(App.listDocuments()):
        try:
            Gui.getDocument(name).Modified = False
        except Exception:
            pass
        App.closeDocument(name)
    shutil.rmtree(s["folder"], ignore_errors=True)
    shutil.rmtree(s["scratch"], ignore_errors=True)
    App.ParamGet(PREFS).RemBool("AskDescription")
    h.new_errors()


h.run(
    "external_edit_in_place",
    [
        setup,
        e1_start,
        e1_check,
        e2_undone,
        e2_redone,
        e3_face,
        e3_distance,
        e3_ok,
        e3_check,
        e4_check,
        e5_undone,
        e5_redone,
        e6_press_pull,
        e6_face,
        e6_distance,
        e6_ok,
        e6_save,
        e6_check,
        e7_face,
        e7_distance,
        e7_ok,
        e7_discard,
        e7_check,
        e8_start,
        *params_steps.change("E8", ("side", "20")),
        e8_check,
        e8_finished,
        cleanup,
    ],
    paced_by="state",
)
