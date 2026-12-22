# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser commands of 2026-12-22 as a stranger uses them: a window 1000 px wide, each part
in another look (Neon, Light, Dark), in a nested component, on a body that came from a STEP
file, Undo and Redo after each, saved and opened again. Only real input.

Main.FCStd: Arm (with Hand jointed to it, a Revolute joint) at x 100; a plate at the root; Import
(a STEP file: a block with a hole); Wheel, another design inserted.
  N1 (Neon) The STEP body > Cut, Hand > Paste: it is in Hand, where it stood; Undo, Redo.
  N2 The plate's sketch > Redefine Sketch Plane, a click on the STEP body's side: it is there;
     Undo, Redo.
  L1 (Light) Select By Size, Select By Boundary: OK and Cancel in sight, no text cut off.
  L2 The joint > Lock, Arm > Pin; saved, closed and opened: still locked and pinned, the browser
     says so; Undo has nothing to take back.
  D1 (Dark) Wheel > Edit In Place: the bar's buttons are whole and in sight; the plate > Cut,
     Wheel > Paste is refused with the reason; Wheel's Save Copy As too; Discard Changes.
  D2 Arm > Save Copy As; the copy opened: Hand's joint is in the browser, still locked; Unlock,
     Drive Joints 30: Hand turned; Undo, Redo; saved and opened again: 30.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import bodies_steps as b
from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import dialog_sizes
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
SIZE = (1000, 700)
s = {}


def look(name):
    from fission180 import theme

    theme.set_theme(name)


def place(obj):
    return obj.getGlobalPlacement()


def same(a, c):
    return a.isSame(c, 1e-5)


def body(label):
    return next(o for o in k.doc().Objects if o.TypeId == "PartDesign::Body" and o.Label == label)


def reopen(path):
    k.doc().save()
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    App.openDocument(path)


def in_sight(name, widgets):
    main = Gui.getMainWindow()
    h.check("%s: the window is still %d px wide" % (name, SIZE[0]), main.width() == SIZE[0], main.width())
    for x in widgets:
        need = x.fontMetrics().horizontalAdvance(x.text().replace("&", ""))
        h.check("%s: %s in sight" % (name, x.text()), h.on_screen(x) and x.width() >= need, x.geometry())


def setup():
    import Part

    from fission180 import design_insert, joints, sketch_ui, step_import

    Gui.activateWorkbench("Fission180Workbench")
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180/Files").SetBool("AskDescription", False)
    main = Gui.getMainWindow()
    main.showNormal()
    main.resize(*SIZE)
    look("neon")
    s["folder"] = tempfile.mkdtemp(prefix="fission180-stranger-")
    wheel = App.newDocument("Wheel")
    wheel.addObject("PartDesign::Body", "Body").newObject("PartDesign::AdditiveBox", "Box")
    wheel.recompute()
    wheel.saveAs(os.path.join(s["folder"], "Wheel.FCStd"))
    step = os.path.join(s["folder"], "Import.step")
    Part.makeBox(20, 20, 10).cut(Part.makeCylinder(4, 10, V(10, 10, 0))).exportStep(step)

    doc = App.newDocument("Main")
    doc.saveAs(os.path.join(s["folder"], "Main.FCStd"))
    arm = k.new_component("Arm", at=(100, 0, 0))
    k.add_box(arm, (0, 0, 20, 20), 40).Label = "Post"
    hand = k.new_component("Hand", parent=arm, at=(0, 0, 60))
    k.add_box(hand, (0, 0, 20, 20), 5).Label = "Palm"
    plate = k.add_box(None, (0, 0, 40, 30), 10)
    plate.Label = "Plate"
    doc.recompute()

    def pick(comp, z):
        solid = k.bodies_of(comp.Label)[0]
        face = [
            "Face%d" % n
            for n, f in enumerate(solid.Tip.Shape.Faces, 1)
            if abs(f.BoundBox.ZMin - z) < 1e-6 and abs(f.BoundBox.ZMax - z) < 1e-6
        ][0]
        p = joints.Pick(comp, solid.Tip, face)
        return p, joints.snap_candidates(p)[0]

    joint = joints.create_joint(doc, "revolute", *pick(hand, 0), *pick(arm, 40))
    joints.align(joint, first=True)
    joints.solve(doc)
    step_import.import_file(doc, step, mode="insert")
    design_insert.insert_linked(doc, wheel, None).Placement.Base = V(0, -40, 0)
    doc.recompute()
    s["joint"] = joint.Label
    came = [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and abs(o.Shape.Volume - 3497.345) < 1]
    came[0].Label = "Block"
    holder = k.container_label(came[0])
    if holder:
        k.part(holder).Placement.Base = V(0, 60, 0)
    else:
        came[0].Placement.Base = V(0, 60, 0)
    doc.recompute()
    top = [
        "Face%d" % n for n, f in enumerate(plate.Tip.Shape.Faces, 1) if abs(f.BoundBox.ZMin - 10) < 1e-6
    ][0]
    sketch = sketch_ui.create_sketch(plate, (plate.Tip, top))
    sketch.Label = "Round"
    sketch.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 4))
    doc.recompute()
    doc.save()
    k.settle_design()
    h.fit()


# -- Neon ----------------------------------------------------------------------------------------
def n1_cut():
    s["undo"], s["at"] = k.doc().UndoCount, place(body("Block"))
    s["home"] = k.container_label(body("Block"))
    t.row_menu("Block", "Cut")


def n1_paste():
    t.row_menu("Hand", "Paste")


def n1_check(when, home):
    h.check("N1 %s: the STEP body is in %s" % (when, home), k.container_label(body("Block")) == home)
    h.check("N1 %s: it stands where it stood" % when, same(place(body("Block")), s["at"]), place(body("Block")))


def n1_done():
    n1_check("Paste", "Hand")
    h.check("N1 one undo step", k.doc().UndoCount == s["undo"] + 1, k.doc().UndoNames[:3])
    h.shot("N1-neon")
    t.undo()


def n1_undone():
    n1_check("Undo", s["home"])
    t.redo()


def n1_redone():
    n1_check("Redo", "Hand")


def n2_menu():
    s["was"] = place(k.doc().getObjectsByLabel("Round")[0])
    t.row_menu("Round", "Redefine Sketch Plane")


def n2_click():
    dialog_buttons("N2 Redefine Sketch Plane")
    h.click(k.face_point(body("Block"), (1, 0, 0)))


def dialog_buttons(name):
    wrong = [x.text() for x in dialog_sizes.buttons() if not h.on_screen(x)]
    h.check("%s: its buttons are in sight" % name, dialog_sizes.buttons() and not wrong, wrong)


def n2_side():
    """The sketch lies on the block's side: its normal along x, its plane at that face."""
    at = place(k.doc().getObjectsByLabel("Round")[0])
    return at.Rotation.multVec(V(0, 0, 1)).isEqual(V(1, 0, 0), 1e-5) and abs(
        at.Base.x - k.box(body("Block"))[3]
    ) < 1e-4


def n2_done():
    h.check("N2 the sketch is on the STEP body's side", n2_side(), (place(k.doc().getObjectsByLabel("Round")[0]), k.box(body("Block"))))
    h.shot("N2-neon")
    t.undo()


def n2_undone():
    h.check("N2 Undo: back on the plate", same(place(k.doc().getObjectsByLabel("Round")[0]), s["was"]))
    t.redo()


def n2_redone():
    h.check("N2 Redo: on the side again", n2_side())
    look("light")


# -- Light ---------------------------------------------------------------------------------------
def l1_size():
    Gui.runCommand("Fission180_SelectBySize")


def l1_dialog(name):
    p = b.panel()
    if h.check("L1 %s opens" % name, p is not None and p.title == name, p and p.title):
        wrong = dialog_sizes.look_at(p, name)
        h.check("L1 %s: whole on a small window" % name, not wrong, wrong)
        h.shot("L1-" + name.replace(" ", "-"))
    h.keyboard(QtCore.Qt.Key_Escape)


def l1_size_seen():
    l1_dialog("Select By Size")


def l1_boundary():
    Gui.runCommand("Fission180_SelectByBoundary")


def l1_boundary_seen():
    l1_dialog("Select By Boundary")


def l2_lock():
    t.row_menu(s["joint"], "Lock")


def l2_pin():
    t.row_menu("Arm", "Pin")


def l2_save():
    reopen(k.doc().FileName)
    k.settle_design()


def l2_opened():
    from fission180 import joints

    joint = k.doc().getObjectsByLabel(s["joint"])[0]
    h.check("L2 opened again: the joint is locked", joints.is_locked(joint))
    h.check("L2 ... Arm is pinned", joints.is_pinned(k.part("Arm")))
    entries = [e for e, _on in t.row_menu_entries(s["joint"])]
    h.check("L2 ... the menus say so", "Unlock" in entries, entries)
    entries = [e for e, _on in t.row_menu_entries("Arm")]
    h.check("L2 ... Unpin", "Unpin" in entries, entries)
    n1_check("opened again", "Hand")
    h.check("L2 ... the sketch is on the side", n2_side())
    broken = [o.Label for o in k.doc().Objects if not o.isValid()]
    h.check("L2 ... nothing is broken", not broken, broken)
    h.shot("L2-light")
    look("dark")


# -- Dark ----------------------------------------------------------------------------------------
def bar():
    from fission180 import edit_in_place_ui

    found = edit_in_place_ui._BAR.get("widget")
    return found if found is not None and found.isVisible() else None


def d1_start():
    t.row_menu("Wheel", "Edit In Place")


d1_start.done = lambda: bar() is not None
d1_start.done_what = "the Edit In Place bar"


def d1_bar():
    in_sight("D1 the bar", bar().findChildren(QtWidgets.QPushButton))
    h.shot("D1-dark")
    s["undo"] = k.doc().UndoCount
    t.row_menu("Plate", "Cut")


def d1_paste():
    t.row_menu("Wheel", "Paste")


def d1_refused():
    from fission180 import commands

    h.check("D1 the plate does not go into Wheel", k.container_label(body("Plate")) != "Wheel")
    h.check("D1 ... and it says why", "edited in place" in (commands._TOLD["msg"] or ""), commands._TOLD["msg"])
    h.check("D1 ... no undo step", k.doc().UndoCount == s["undo"], k.doc().UndoNames[:3])
    commands._TOLD["msg"] = ""
    t.row_menu("Wheel", "Save Copy As")


def d1_no_copy():
    from fission180 import commands

    h.check("D1 Save Copy As waits for the end of it", "Finish Edit In Place" in commands._TOLD["msg"], commands._TOLD["msg"])
    h.check("D1 ... no Save dialog", save_dialog() is None)
    discard = bar().findChild(QtWidgets.QPushButton, "Fission180DiscardEditInPlace")
    w.click(discard, discard.rect().center())


d1_no_copy.done = lambda: bar() is None
d1_no_copy.done_what = "the Edit In Place bar to go"


def save_dialog():
    return Gui.getMainWindow().findChild(QtWidgets.QDialog, "Fission180SaveDialog")


def d2_menu():
    h.close_modals()
    t.row_menu("Arm", "Save Copy As")


def d2_save():
    dialog = save_dialog()
    if h.check("D2 the Save dialog opens", dialog is not None):
        dialog.location.setText(s["folder"])
        w.click(dialog.save, dialog.save.rect().center())


def d2_open():
    s["copy"] = os.path.join(s["folder"], "Arm.FCStd")
    if h.check("D2 the copy is written", os.path.isfile(s["copy"]), os.listdir(s["folder"])):
        reopen(s["copy"])
        k.settle_design()
        h.fit()


def d2_opened():
    from fission180 import joints

    found = joints.joints(k.doc())
    h.check("D2 the copy has Hand's joint, locked", len(found) == 1 and joints.is_locked(found[0]), found)
    h.check("D2 ... in the browser", s["joint"] in t.labels(), t.labels())
    h.shot("D2-copy-dark")
    t.row_menu(s["joint"], "Unlock")


def d2_drive():
    s["hand"] = place(k.part("Hand"))
    t.row_menu(s["joint"], "Drive Joints")


def d2_type():
    b.type_value(b.panel().angle.widget, "30")


def d2_ok():
    h.task_button("OK")


def turned():
    """How far Hand is turned from where it stood, in degrees."""
    import math

    return math.degrees((s["hand"].Rotation.inverted() * place(k.part("Hand")).Rotation).Angle)


def d2_driven():
    h.check("D2 driven: Hand turned 30", abs(turned() - 30) < 1e-3, turned())
    t.undo()


def d2_undone():
    h.check("D2 Undo: back", turned() < 1e-3, turned())
    t.redo()


def d2_redone():
    h.check("D2 Redo: 30 again", abs(turned() - 30) < 1e-3, turned())
    reopen(s["copy"])
    k.settle_design()


def d2_again():
    h.check("D2 saved and opened again: 30", abs(turned() - 30) < 1e-3, turned())
    t.no_popups("D2")


STEPS = [
    setup,
    n1_cut,
    n1_paste,
    n1_done,
    n1_undone,
    n1_redone,
    n2_menu,
    n2_click,
    n2_done,
    n2_undone,
    n2_redone,
    l1_size,
    l1_size_seen,
    l1_boundary,
    l1_boundary_seen,
    l2_lock,
    l2_pin,
    l2_save,
    l2_opened,
    d1_start,
    d1_bar,
    d1_paste,
    d1_refused,
    d1_no_copy,
    d2_menu,
    d2_save,
    d2_open,
    d2_opened,
    d2_drive,
    d2_type,
    d2_ok,
    d2_driven,
    d2_undone,
    d2_redone,
    d2_again,
]

h.run("browser_stranger", STEPS, paced_by="state")
