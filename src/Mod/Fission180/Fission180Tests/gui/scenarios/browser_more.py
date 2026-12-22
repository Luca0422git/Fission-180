# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right-click entries of the browser, the timeline and the 3D view that came with the
parity round of 2026-12-22. Only real input: right-click menus, clicks in the 3D view, keys.

A component Wall (a tall block at x 100) and, at the root, a plate with a round post on it.
  C1 Right-click the plate's body > Cut, right-click Wall > Paste: the body is in Wall, where it
     stood. Undo puts it back.
  R1 Right-click the post's sketch > Redefine Sketch Plane: the dialog waits; a click on the
     plate's side puts the sketch there and the post follows, one undo step; Undo: back on top.
  R2 The same from the sketch's step in the timeline; Esc: nothing changed, no undo step.
  S1 Right-click the post's sketch > Show Dimensions: it shows with its dimension drawn, ticked in
     the menu; Show Profile: its area is clear, unticked. Hide the sketch: the drawing goes too.
  J1 A revolute joint: right-click > Lock, the menu then has Unlock; Drive Joints says so.
  J2 Right-click Wall > Pin, then Unpin.
  T1 The design's own row: Show All Components shows the hidden Wall; Physical Material starts
     with every body of the design; Properties opens on the whole design.
  G1 Right-click Wall > Rigid Group: the dialog starts with Wall in it.
  F1 A click on the plate, then the 3D view's right-click > Find in Browser, with the browser
     hidden and Bodies folded: the browser shows, the plate's row is selected and seen. Find in
     Window: the plate fills the view. Select Other: the list names what is under the spot that
     was right-clicked (not under the menu's row), Esc closes it.
  V1 Right-click Wall > Save Copy As: the Save dialog has its name; Save writes the design; the
     open design stays the one shown.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import rebuild_steps as r
from Fission180Tests.gui import timeline_input as t

s = {}


def near(a, b, tol=1e-4):
    return abs(a - b) < tol


def undo_count():
    return k.doc().UndoCount


def setup():
    Gui.runCommand("Std_New")
    doc = App.ActiveDocument
    doc.openTransaction("setup")
    wall = k.new_component("Wall", at=(100, 0, 0))
    k.add_box(wall, (0, 0, 10, 30), 50).Label = "Tall"
    plate = k.add_box(None, (0, 0, 40, 30), 10)
    plate.Label = "Plate"
    top = plate.Tip
    from fission180 import extrude, sketch_ui

    face = [
        "Face%d" % n
        for n, f in enumerate(top.Shape.Faces, 1)
        if near(f.BoundBox.ZMin, 10) and near(f.BoundBox.ZMax, 10)
    ][0]
    sketch = sketch_ui.create_sketch(plate, (top, face))
    import Part
    import Sketcher

    sketch.Label = "Round"
    circle = sketch.addGeometry(Part.Circle(App.Vector(20, 15, 0), App.Vector(0, 0, 1), 4))
    sketch.addConstraint(Sketcher.Constraint("Radius", circle, 4))
    doc.recompute()
    spot = sketch.Placement.multVec(App.Vector(20, 15, 0))
    areas = [n for n, f in extrude.regions(sketch) if f.isInside(spot, 1e-6, True)]
    extrude.make(plate, [(sketch, areas[0])], {"distance": 6.0, "operation": "join"})
    doc.recompute()
    doc.commitTransaction()
    k.settle_design()
    s["plate"], s["round"] = plate.Name, sketch.Name
    h.fit()


def plate():
    return k.doc().getObject(s["plate"])


def round_sketch():
    return k.doc().getObject(s["round"])


# -- Cut ---------------------------------------------------------------------------------------
def c1_cut():
    s["undo"] = undo_count()
    s["box"] = str(k.box(plate()))
    t.row_menu("Plate", "Cut")


def c1_paste():
    h.check("C1 cut alone changes nothing", undo_count() == s["undo"])
    t.row_menu("Wall", "Paste")


def c1_done():
    h.check("C1 the body is in Wall", k.container_label(plate()) == "Wall", k.container_label(plate()))
    h.check("C1 it stands where it stood", str(k.box(plate())) == s["box"], k.box(plate()))
    h.check("C1 one undo step", undo_count() == s["undo"] + 1, (s["undo"], undo_count()))
    entries = [e for e, _ok in t.row_menu_entries("Wall")]
    h.check("C1 a cut pastes once", "Paste" not in entries, entries)
    t.undo()


def c1_undone():
    h.check("C1 Undo: back at the root", k.container_label(plate()) != "Wall")


# -- Redefine Sketch Plane ---------------------------------------------------------------------
def r1_menu():
    s["undo"] = undo_count()
    t.row_menu("Round", "Redefine Sketch Plane")


def r1_click():
    h.check("R1 the dialog waits for a plane", t.dialog_open())
    h.shot("R1-waiting")
    h.click(k.face_point(plate(), (1, 0, 0)))


def r1_done():
    box = plate().Shape.BoundBox
    h.check("R1 the post stands on the side", near(box.XMax, 46), box)
    h.check("R1 ... and is gone from the top", box.ZMax < 19.01, box)  # (15 up the side, r 4)
    h.check("R1 the dialog closed", not t.dialog_open())
    h.check("R1 one undo step", undo_count() == s["undo"] + 1, (s["undo"], undo_count()))
    h.shot("R1-on-the-side")
    t.undo()


def r1_undone():
    h.check("R1 Undo: on the top again", near(plate().Shape.BoundBox.ZMax, 16))


def r2_timeline():
    s["undo"] = undo_count()
    t.menu("Round", "Redefine Sketch Plane")


def r2_escape():
    h.check("R2 the timeline's menu starts it too", t.dialog_open())
    h.keyboard(QtCore.Qt.Key_Escape)


def r2_done():
    h.check("R2 Esc: the dialog closed", not t.dialog_open())
    h.check("R2 Esc: no undo step", undo_count() == s["undo"], (s["undo"], undo_count()))
    h.check("R2 Esc: the post still on top", near(plate().Shape.BoundBox.ZMax, 16))
    t.no_popups("R2")


# -- what a sketch shows -----------------------------------------------------------------------
def drawn_labels():
    """How many dimension labels are in what the view draws of the sketch now."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName("Fission180SketchDimensions")
    search.setInterest(coin.SoSearchAction.FIRST)
    search.apply(Gui.ActiveDocument.ActiveView.getSceneGraph())  # (not in a switch that is off)
    path = search.getPath()
    return path.getTail().getNumChildren() - 1 if path is not None else 0


def ticks():
    """{entry: ticked} of the sketch's right-click menu."""
    from fission180 import browser_ui

    tree, pos = t.row_point("Round")
    menu = browser_ui.widget().build_menu(tree.itemAt(pos))
    seen = {a.text(): a.isChecked() for a in menu.actions() if a.isCheckable()}
    menu.deleteLater()
    return seen


def s1_dimensions():
    h.check("S1 both entries, only the profile ticked", ticks() == {"Show Profile": True, "Show Dimensions": False}, ticks())
    t.row_menu("Round", "Show Dimensions")


def s1_shown():
    h.check("S1 the sketch shows", round_sketch().ViewObject.Visibility)
    h.check("S1 its dimension is drawn", drawn_labels() == 1, drawn_labels())
    h.shot("S1-dimensions")
    t.row_menu("Round", "Show Profile")


def s1_clear():
    h.check("S1 now the other way round", ticks() == {"Show Profile": False, "Show Dimensions": True}, ticks())
    t.row_menu("Round", "Hide")


def s1_hidden():
    h.check("S1 a hidden sketch shows no dimension", drawn_labels() == 0, drawn_labels())


# -- Lock --------------------------------------------------------------------------------------
def j1_joint():
    from fission180 import joints

    doc = k.doc()
    doc.openTransaction("joint")
    pin = k.new_component("Pin", at=(150, 0, 0))
    k.add_box(pin, (0, 0, 10, 30), 10).Label = "PinBody"
    wall = k.part("Wall")

    def pick(comp, z):
        body = k.bodies_of(comp.Label)[0]
        name = [
            "Face%d" % n
            for n, f in enumerate(body.Tip.Shape.Faces, 1)
            if near(f.BoundBox.ZMin, z) and near(f.BoundBox.ZMax, z)
        ][0]
        p = joints.Pick(comp, body.Tip, name)
        return p, joints.snap_candidates(p)[0]

    joint = joints.create_joint(doc, "revolute", *pick(pin, 0), *pick(wall, 50))
    joints.align(joint, first=True)
    joints.solve(doc)
    doc.recompute()
    doc.commitTransaction()
    s["joint"] = joint.Name
    k.settle_design()


def joint_label():
    return k.doc().getObject(s["joint"]).Label


def j1_lock():
    s["undo"] = undo_count()
    t.row_menu(joint_label(), "Lock")


def j1_locked():
    from fission180 import joints

    h.check("J1 it is locked", joints.is_locked(k.doc().getObject(s["joint"])))
    h.check("J1 one undo step", undo_count() == s["undo"] + 1, k.doc().UndoNames[:2])
    entries = [e for e, _ok in t.row_menu_entries(joint_label())]
    h.check("J1 the menu has Unlock now", "Unlock" in entries and "Lock" not in entries, entries)
    t.row_menu(joint_label(), "Drive Joints")


def j1_not_driven():
    from fission180 import taskui

    panel = taskui.current()
    text = panel.message.text() if panel is not None else ""
    h.check("J1 Drive Joints says it is locked, and does not take it", "is locked" in text and panel.joint is None, text)
    h.keyboard(QtCore.Qt.Key_Escape)


def j2_pin():
    s["undo"] = undo_count()
    t.row_menu("Wall", "Pin")


def j2_pinned():
    from fission180 import joints

    wall = k.part("Wall")
    h.check("J2 Wall is pinned, in one undo step", joints.is_pinned(wall) and undo_count() == s["undo"] + 1)
    h.shot("j2-pinned")
    t.row_menu("Wall", "Unpin")


def j2_free():
    from fission180 import joints

    h.check("J2 Unpin frees it", not joints.is_grounded(k.part("Wall")))


# -- the design's own row ----------------------------------------------------------------------
def top():
    return t.labels()[0]


def t1_hide():
    t.row_menu("Wall", "Hide")


def t1_show():
    h.check("T1 Wall is hidden", not t.shown(k.part("Wall")))
    t.row_menu(top(), "Show All Components")


def t1_material():
    h.check("T1 Show All Components shows it", t.shown(k.part("Wall")))
    t.row_menu(top(), "Physical Material")


def t1_all():
    from fission180 import taskui

    panel = taskui.current()
    names = sorted(o.Label for o in getattr(panel, "pending", []))
    title = getattr(panel, "title", None)
    h.check("T1 the Physical Material dialog", title == "Physical Material", title)
    h.check("T1 ... with every body", names == ["PinBody", "Plate", "Tall"], names)
    h.keyboard(QtCore.Qt.Key_Escape)


def t1_properties():
    t.row_menu(top(), "Properties")


def t1_whole():
    from fission180 import properties_ui

    dialog = properties_ui.dialog()
    counted = len(dialog.counted) if dialog is not None else None
    h.check("T1 Properties of the whole design", counted == 3, counted)
    if dialog is not None:
        dialog.close()


def g1_rigid():
    t.row_menu("Wall", "Rigid Group")


def g1_dialog():
    from fission180 import taskui

    panel = taskui.current()
    members = [m.Label for m in getattr(panel, "members", [])]
    h.check("G1 Rigid Group starts with Wall", members == ["Wall"], members)
    h.keyboard(QtCore.Qt.Key_Escape)


# -- the marking menu ------------------------------------------------------------------------------
CORNER = App.Vector(3, 3, 10)  # on the plate's top


def f1_hide():
    from fission180 import layout_ui

    layout_ui.show_browser(False)
    h.fit()


def f1_pick():
    gl = h.gl_widget()
    pos = h.screen_point(CORNER)
    h.pointer_to(gl, pos)
    QtTest.QTest.mouseClick(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


def f1_find():
    h.check("F1 the plate's top is selected", bool(Gui.Selection.getSelection()), h.seen_now())
    menu = r.open_marking_menu(CORNER)
    if menu is not None:
        r.click_marking_row(menu, "Find in Browser")


def f1_found():
    from fission180 import layout_ui

    h.check("F1 the browser is back", layout_ui.browser_shown())
    h.check("F1 the plate's row is selected", [x.split()[0] for x in t.selected_rows()] == ["Plate"], t.selected_rows())
    s["wide"] = seen_width()
    menu = r.open_marking_menu(CORNER)
    if menu is not None:
        r.click_marking_row(menu, "Find in Window")


def seen_width():
    """How wide the plate is on the screen, in pixels."""
    corners = [h.screen_point(App.Vector(x, y, 0)) for x in (0, 40) for y in (0, 30)]
    return max(p.x() for p in corners) - min(p.x() for p in corners)


def f1_window():
    h.check("F1 the plate fills the view", seen_width() > 1.5 * s["wide"], (s["wide"], seen_width()))
    menu = r.open_marking_menu(CORNER)
    if menu is not None:
        r.click_marking_row(menu, "Select Other")


def other_list():
    return next(
        (w for w in QtWidgets.QApplication.topLevelWidgets()
         if w.objectName() == "Fission180SelectOther" and w.isVisible()),
        None,
    )


f1_window.done = lambda: other_list() is not None
f1_window.done_what = "the Select Other list"


def f1_other():
    menu = other_list()
    gl = h.gl_widget()
    spot = gl.mapToGlobal(h.screen_point(CORNER))
    away = (menu.pos() - spot).manhattanLength()
    rows = [a.text() for a in menu.actions() if a.text()]
    h.check("F1 Select Other: the list opens at the spot", away < 60, away)
    h.check("F1 ... and names the plate's top and bottom", sum("Face" in r or "face" in r for r in rows) >= 2, rows)
    QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Escape)


f1_other.done = lambda: other_list() is None


# -- Save Copy As ------------------------------------------------------------------------------
def v1_menu():
    s["folder"] = tempfile.mkdtemp()
    s["active"] = App.ActiveDocument.Name
    t.row_menu("Wall", "Save Copy As")


def save_dialog():
    return Gui.getMainWindow().findChild(QtWidgets.QDialog, "Fission180SaveDialog")


def v1_save():
    dialog = save_dialog()
    if not h.check("V1 the Save dialog opens", dialog is not None):
        return
    h.check("V1 with the component's name", dialog.name.text() == "Wall", dialog.name.text())
    dialog.location.setText(s["folder"])
    from Fission180Tests.gui import widget_input as w

    w.click(dialog.save, dialog.save.rect().center())


def v1_saved():
    path = os.path.join(s["folder"], "Wall.FCStd")
    h.check("V1 the design is written", os.path.isfile(path), os.listdir(s["folder"]))
    h.check("V1 the open design stays", App.ActiveDocument.Name == s["active"])
    h.check("V1 no hidden design is left", len(App.listDocuments()) == 1, list(App.listDocuments()))
    t.no_popups("V1")


STEPS = [
    setup,
    c1_cut,
    c1_paste,
    c1_done,
    c1_undone,
    r1_menu,
    r1_click,
    r1_done,
    r1_undone,
    r2_timeline,
    r2_escape,
    r2_done,
    s1_dimensions,
    s1_shown,
    s1_clear,
    s1_hidden,
    j1_joint,
    j1_lock,
    j1_locked,
    j1_not_driven,
    j2_pin,
    j2_pinned,
    j2_free,
    t1_hide,
    t1_show,
    t1_material,
    t1_all,
    t1_properties,
    t1_whole,
    g1_rigid,
    g1_dialog,
    f1_hide,
    f1_pick,
    f1_find,
    f1_found,
    f1_window,
    f1_other,
    v1_menu,
    v1_save,
    v1_saved,
]

h.run("browser_more", STEPS, paced_by="state")
