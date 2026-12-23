# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > MODIFY > Volumetric Lattice, in its dialog. A block of 30 x 20 x 10 mm.

A  From the ribbon: the dialog waits for a body, a click on the block takes it, the quick look shows
   by itself: the lattice inside the see-through block. Typed values follow. OK: a "Volumetric Lattice"
   step, a closed mesh body as big as the block, the block itself is used up.
B  Its volume is what the asked solidity makes it: skin 1 mm, 30 %: 6000 - 28 x 18 x 8 x 0.7 =
   3177.6 mm3.
C  Double-click on the step: the values are back; another cell; Cancel leaves the step as it was; again
   with OK it changes. Undo and Redo.
I  Looked into: INSPECT > Section Analysis, a click on the XZ square, 10 mm typed: the cut lattice shows,
   filled in (300 - 224 x 0.7 = 143 mm2 on the average of all such cuts).
D  Between two faces, both clicked on the block while the dialog is open. Then with the top face open
   (clicked too), and with no skin at all: volumes by hand.
E  A bigger one stopped by Esc in its progress window: the dialog says so and stays, the block shows.
F  Only the rows that count are shown.
G  A box of 30 x 20 x 16 mm with a closed hollow (walls of 2 mm): Fill shows, the hollow is filled, 25 %:
   9600 - 26 x 16 x 12 x 0.75 = 5856 mm3.
H  The same edited: Blend Distance 0.6 (the volume stays), Drain Holes ticked: the dialog says how many empty spaces
   there are and how many holes they get, the quick look shows where. A face clicked for them, OK: two round holes of
   2.5 mm in the top, 2 x 4.909 mm2. Undo takes both away.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import direct_steps as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import mesh_steps as m

V = App.Vector
s = {}


def by_hand(skin, percent):
    inside = (30 - 2 * skin) * (20 - 2 * skin) * (10 - 2 * skin)
    return 6000.0 - inside * (1 - percent / 100.0)


def step():
    found = m.steps("Lattice")
    return found[-1] if found else None


def ready():
    p = m.panel()
    return p is not None and p.step is not None and p.step.Mesh.CountFacets > 0


def value(key, text):
    m.type_field(m.panel().numbers[key].widget, text)


def clear(body):
    """How see-through a body is, in percent."""
    return int(body.ViewObject.Transparency)


def row(widget):
    return widget.isVisible()


def setup():
    from fission180 import bodies

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("LatticeDialog")
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = "Block"
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 30, 20, 10
    doc.recompute()
    s["body"] = body
    h.check("setup: the block", bodies.has_solid(body), body.Shape.Volume)
    h.fit()
    Gui.Selection.clearSelection()


# -- A: made ----------------------------------------------------------------------------------
def a_open():
    d.ribbon_menu("MODIFY", "Volumetric Lattice")


a_open.done = lambda: m.panel() is not None
a_open.done_what = "the Volumetric Lattice dialog is open"


def a_pick():
    p = m.panel()
    h.check("A: the dialog", p.title == "Volumetric Lattice", p.title)
    h.check("A: it waits for a body", "Click the solid body" in p.message.text() + p.info.text(),
            p.message.text() + p.info.text())
    h.shot("1-empty")
    h.click(V(15, 10, 10))


a_pick.done = ready
a_pick.done_what = "the quick look"


def a_values():
    p = m.panel()
    h.caught_up(p)
    h.check("A: the block is picked", p.body is s["body"], p.body)
    h.check("A: the quick look came by itself", p.preview.isChecked())
    h.check("A: the lattice shows inside the see-through block",
            bs.shown(s["body"]) and m.shown(p.step) and clear(s["body"]) > 50, clear(s["body"]))
    value("size", "5")
    value("solidity", "30")
    value("skin", "1")
    h.caught_up(p)
    h.check("A: the step took them",
            [round(float(v), 6) for v in (p.step.CellSize, p.step.Solidity, p.step.Skin)] == [5, 30, 1])
    text = p.info.text()
    h.check("A: says how big it gets", "OK makes about" in text, text)
    h.check("A: no refusal", not p.message.text(), p.message.text())
    s["draft"] = p.step.Mesh.CountFacets
    h.shot("2-quick-look")
    h.task_button("OK")


a_values.done = lambda: m.panel() is None
a_values.done_what = "the dialog closed"
a_values.timeout_s = 60


def b_made():
    from fission180 import bodies

    made = step()
    s["step"], s["volume"] = made, m.volume(made)
    h.check("B: a mesh body", [o.Name for o in m.bodies()] == [made.Name], [o.Name for o in m.bodies()])
    h.check("B: closed", m.closed(made))
    h.check("B: finer than the quick look", made.Mesh.CountFacets > s["draft"],
            (made.Mesh.CountFacets, s["draft"]))
    want = by_hand(1.0, 30)
    h.check("B: the volume by hand", abs(s["volume"] - want) < 0.02 * want, (s["volume"], want))
    size = made.Mesh.BoundBox
    h.check("B: as big as the block",
            [round(v, 4) for v in (size.XLength, size.YLength, size.ZLength)] == [30, 20, 10], str(size))
    h.check("B: the block is used up", s["body"].Name in bodies.consumed(App.ActiveDocument)
            and not bs.shown(s["body"]) and m.shown(made))
    h.check("B: the block is no longer see-through", clear(s["body"]) == 0, clear(s["body"]))
    h.check("B: in the timeline", m.timeline_title(made).startswith("Volumetric Lattice"),
            m.timeline_title(made))
    h.check("B: in the browser", made.Label in m.browser_labels(), m.browser_labels())
    h.shot("3-made")
    bs.timeline_double_click(made)


b_made.done = ready
b_made.done_what = "the dialog for editing"


# -- C: edited ---------------------------------------------------------------------------------
def c_cancel():
    p = m.panel()
    h.check("C: the values are back",
            [p.numbers[k].value() for k in ("size", "solidity", "skin")] == [5, 30, 1])
    m.choose(p.shape, "Octet")
    h.caught_up(p)
    h.check("C: an octet now", p.step.CellShape == "Octet")
    h.task_button("Cancel")


c_cancel.done = lambda: m.panel() is None
c_cancel.done_what = "the dialog closed"
c_cancel.timeout_s = 60


def c_again():
    made = s["step"]
    h.check("C: Cancel leaves it as it was",
            made.CellShape == "Gyroid" and abs(m.volume(made) - s["volume"]) < 1e-3,
            (made.CellShape, m.volume(made), s["volume"]))
    h.check("C: the block is hidden again, and not see-through",
            not bs.shown(s["body"]) and m.shown(made) and clear(s["body"]) == 0)
    h.check("C: at the picked refinement", made.Mesh.CountFacets > s["draft"], made.Mesh.CountFacets)
    bs.timeline_double_click(made)


c_again.done = ready
c_again.done_what = "the dialog for editing"
c_again.timeout_s = 60


def c_thickness():
    p = m.panel()
    m.choose(p.shape, "Octet")
    m.choose(p.density, "Thickness")
    h.check("F: Strut Thickness instead of Solidity",
            row(p.numbers["thickness"].widget) and not row(p.numbers["solidity"].widget))
    h.check("F: struts are called struts",
            p.layout.labelForField(p.numbers["thickness"].widget).text() == "Strut Thickness")
    h.check("F: no rows of the other choices", not any(
        row(p.numbers[k].widget)
        for k in ("size_x", "end_solidity", "end_thickness", "length", "move_x", "turn_z")))
    value("thickness", "0.8")
    h.caught_up(p)
    h.shot("4-octet")
    h.task_button("OK")


c_thickness.done = lambda: m.panel() is None
c_thickness.done_what = "the dialog closed"
c_thickness.timeout_s = 60


def c_undo():
    made = s["step"]
    s["octet"] = m.volume(made)
    h.check("C: an octet of 0.8 mm struts", made.CellShape == "Octet" and m.closed(made)
            and abs(s["octet"] - s["volume"]) > 50, (s["octet"], s["volume"]))
    bs.undo()
    h.check("C: undo", made.CellShape == "Gyroid" and abs(m.volume(made) - s["volume"]) < 1e-3,
            m.volume(made))
    bs.redo()
    h.check("C: redo", made.CellShape == "Octet" and abs(m.volume(made) - s["octet"]) < 1e-3,
            m.volume(made))
    bs.undo()
    h.ribbon("Section Analysis")


c_undo.done = lambda: section_panel() is not None
c_undo.done_what = "the Section Analysis dialog"
c_undo.timeout_s = 90


# -- I: looked into -----------------------------------------------------------------------------
def section_panel():
    from fission180 import section_ui, taskui

    p = taskui.current()
    return p if isinstance(p, section_ui.SectionPanel) else None


def i_square():
    from Fission180Tests.gui import plane_input as pl

    point = pl.square_point("XZ_Plane")
    if h.check("I: the XZ square shows", point is not None):
        h.click(point)


i_square.done = lambda: bool(section_panel() and section_panel().analysis)
i_square.done_what = "the section on the clicked square"


def i_into():
    p = section_panel()
    n = p.analysis.CutPlacement.Rotation.multVec(V(0, 0, 1))
    m.type_field(p.distance, "%g" % (10 * (1 if n.y > 0 else -1)))
    h.caught_up(p)
    y = p.analysis.CutPlacement.Base.y
    h.check("I: it cuts through the middle of the block", abs(y - 10) < 1e-6, y)
    want = 30 * 10 - 28 * 8 * 0.7
    got = sum(face.Area for face in cut_faces(s["step"], p.analysis.CutPlacement))
    h.check("I: the cut lattice is filled in: its area by hand", abs(got - want) < 0.12 * want, (got, want))
    h.shot("3b-section")
    h.task_button("Cancel")


i_into.done = lambda: section_panel() is None
i_into.done_what = "the section's dialog closed"


def cut_faces(obj, placement):
    from fission180 import section, section_mesh

    shape = section_mesh.of(obj)
    return shape.caps(placement) if hasattr(shape, "caps") else section.cut_faces(shape, placement)


def i_back():
    bs.timeline_double_click(s["step"])


i_back.done = ready
i_back.done_what = "the dialog for editing"


# -- D: between two faces ----------------------------------------------------------------------
def d_faces():
    p = m.panel()
    m.choose(p.grading, "Between Faces")
    h.check("F: the rows of Between Faces", row(p.fields["start"].widget) and row(p.fields["end"].widget)
            and row(p.numbers["end_solidity"].widget) and not row(p.direction))
    h.caught_up(p)
    h.check("D: says what is missing", bool(p.message.text()), p.message.text())
    value("solidity", "20")
    value("end_solidity", "50")
    bs.click_box("start")
    h.settle()
    h.check("D: the block shows as it is while its faces are picked",
            bs.shown(s["body"]) and clear(s["body"]) == 0)
    h.click(V(15, 10, 10))


def d_end():
    p = m.panel()
    h.check("D: the top face is taken", len(p.links["start"]) == 1, p.links)
    bs.click_box("end")
    h.settle()
    h.click(V(30, 10, 5))
    h.settle()
    h.check("D: the side face is taken", len(p.links["end"]) == 1, p.links)
    h.shot("5-faces")
    h.caught_up(p)
    h.check("D: no refusal", not p.message.text(), p.message.text())
    h.task_button("OK")


d_end.done = lambda: m.panel() is None
d_end.done_what = "the dialog closed"
d_end.timeout_s = 60


def d_made():
    made = s["step"]
    h.check("D: closed, between 20 and 50 %",
            m.closed(made) and by_hand(1, 20) < m.volume(made) < by_hand(1, 50),
            (m.volume(made), by_hand(1, 20), by_hand(1, 50)))
    h.check("D: the lattice shows, the block is hidden", m.shown(made) and not bs.shown(s["body"]))
    h.shot("6-between")
    bs.timeline_double_click(made)


d_made.done = ready
d_made.done_what = "the dialog for editing"
d_made.timeout_s = 60


def d_open():
    p = m.panel()
    m.choose(p.grading, "Even")
    value("solidity", "30")
    m.choose(p.skin_on, "With Open Faces")
    h.check("F: Open Faces has its row", row(p.fields["open"].widget) and row(p.numbers["skin"].widget))
    h.caught_up(p)
    h.check("D: says that open faces are missing", "stay open" in p.message.text(), p.message.text())
    bs.click_box("open")
    h.settle()
    h.click(V(15, 10, 10))
    h.settle()
    h.check("D: the top face is open", len(p.links["open"]) == 1, p.links)
    h.caught_up(p)
    h.check("D: open: no refusal", not p.message.text(), p.message.text())
    h.task_button("OK")


d_open.done = lambda: m.panel() is None
d_open.done_what = "the dialog closed"
d_open.timeout_s = 60


def d_opened():
    made = s["step"]
    want = 6000.0 - 28 * 18 * 9 * 0.7
    h.check("D: open at the top: the volume by hand", m.closed(made)
            and abs(m.volume(made) - want) < 0.03 * want, (m.volume(made), want))
    h.shot("6b-open")
    bs.timeline_double_click(made)


d_opened.done = ready
d_opened.done_what = "the dialog for editing"
d_opened.timeout_s = 60


def d_bare():
    p = m.panel()
    m.choose(p.skin_on, "None")
    h.check("F: no Skin Thickness without a skin",
            not row(p.numbers["skin"].widget) and not row(p.fields["open"].widget))
    h.check("F: and nothing to blend into or to drain", not row(p.numbers["blend"].widget) and not row(p.drain))
    h.caught_up(p)
    h.check("D: no skin: the block is not shown round it", not bs.shown(s["body"]) and m.shown(p.step))
    h.shot("6c-bare")
    h.task_button("OK")


d_bare.done = lambda: m.panel() is None
d_bare.done_what = "the dialog closed"
d_bare.timeout_s = 60


def d_bared():
    made = s["step"]
    h.check("D: no skin: 30 % of the block", m.closed(made) and abs(m.volume(made) - 1800) < 54,
            m.volume(made))
    for _ in range(4):
        bs.undo()
    h.check("undo to the block", step() is None and bs.shown(s["body"]))


# -- E: stopped --------------------------------------------------------------------------------
def look():
    """Esc into the progress window as soon as it shows."""
    from fission180 import mesh_progress

    w = mesh_progress.STATE["open"]
    if w is not None and w.isVisible() and s.get("press"):
        s["pressed"] += 1
        s["title"] = " ".join(x.text() for x in w.findChildren(QtWidgets.QLabel))
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_Escape)


def e_open():
    box = App.ActiveDocument.getObject("Box")
    box.Length, box.Width, box.Height = 90, 80, 30
    App.ActiveDocument.recompute()
    h.fit()
    s["names"] = sorted(o.Name for o in App.ActiveDocument.Objects)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["body"])
    d.ribbon_menu("MODIFY", "Volumetric Lattice")


e_open.done = ready
e_open.done_what = "the dialog with the block picked before"


def e_stop():
    p = m.panel()
    value("size", "2.5")
    value("solidity", "20")
    h.caught_up(p)
    h.check("E: too many triangles: said before OK", "million triangles" in p.message.text(), p.message.text())
    value("size", "5")
    h.caught_up(p)
    h.check("E: the quick look shows one slice of so big a lattice", p.preview.isChecked()
            and "at one slice" in p.info.text() and 0 < p.step.Mesh.CountFacets < 600000 and not p.message.text(),
            (p.step.Mesh.CountFacets, p.info.text(), p.message.text()))
    h.check("E: in the see-through block", bs.shown(s["body"]) and m.shown(p.step) and clear(s["body"]) > 50)
    h.shot("6d-slice")
    h.check("E: says that it takes some time", "Esc stops it" in p.info.text(), p.info.text())
    s.update(press=True, pressed=0, timer=QtCore.QTimer())
    s["timer"].timeout.connect(look)
    s["timer"].start(20)
    h.task_button("OK")


e_stop.done = lambda: s["pressed"] and "ancelled" in m.panel().message.text()
e_stop.done_what = "the dialog says it was stopped"
e_stop.timeout_s = 90


def e_stopped():
    s["timer"].stop()
    p = m.panel()
    h.check("E: the window said what it does", "lattice" in s.get("title", "").lower(), s.get("title"))
    h.check("E: the dialog is still open", p is not None)
    h.shot("7-stopped")
    h.press(QtCore.Qt.Key_Escape)


e_stopped.done = lambda: m.panel() is None
e_stopped.done_what = "the dialog closed"


def e_nothing():
    names = sorted(o.Name for o in App.ActiveDocument.Objects)
    h.check("E: nothing is left", names == s["names"], names)
    h.check("E: the block shows", bs.shown(s["body"]))


# -- G: the hollow of a shelled body -------------------------------------------------------------
def g_open():
    import Part
    from Fission180Tests.headless.lattice_check import solid

    doc = App.ActiveDocument
    s["body"].ViewObject.Visibility = False
    outside = Part.makeBox(30, 20, 16)
    s["case"] = solid(doc, outside.cut(Part.makeBox(26, 16, 12, V(2, 2, 2))), "Case")
    h.fit()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["case"])
    d.ribbon_menu("MODIFY", "Volumetric Lattice")


g_open.done = ready
g_open.done_what = "the dialog with the shelled body"


def g_fill():
    p = m.panel()
    h.check("G: a body with a closed hollow has the Fill row", row(p.fill))
    m.choose(p.fill, "Closed Hollow")
    h.check("G: it says all it has to say", p.info.height() >= p.info.heightForWidth(p.info.width())
            and p.note.height() >= p.note.heightForWidth(p.note.width()),
            (p.info.height(), p.info.heightForWidth(p.info.width())))
    h.check("G: its own wall is the skin", not row(p.skin_on) and not row(p.numbers["skin"].widget))
    value("size", "5")
    value("solidity", "25")
    h.caught_up(p)
    h.check("G: no refusal", not p.message.text(), p.message.text())
    h.shot("8-hollow")
    h.task_button("OK")


g_fill.done = lambda: m.panel() is None
g_fill.done_what = "the dialog closed"
g_fill.timeout_s = 60


def g_made():
    made, want = step(), 30 * 20 * 16 - 0.75 * 26 * 16 * 12
    h.check("G: the hollow is filled: the volume by hand", m.closed(made)
            and abs(m.volume(made) - want) < 0.02 * want, (m.volume(made), want))
    s["plain"] = m.volume(made)
    bs.timeline_double_click(made)


g_made.done = ready
g_made.done_what = "the dialog for editing"
g_made.timeout_s = 60


# -- H: a blend and drain holes ------------------------------------------------------------------
def h_values():
    p = m.panel()
    h.check("H: Blend Distance and Drain Holes have their rows", row(p.numbers["blend"].widget) and row(p.drain))
    h.check("H: no more rows until it is ticked",
            not row(p.numbers["drain_size"].widget) and not row(p.fields["drain"].widget))
    h.check("H: the empty spaces that are closed are counted", "2 separate empty spaces, closed all round"
            in p.info.text(), p.info.text())
    value("blend", "0.6")
    p.drain.click()
    h.check("H: the diameter and the faces", row(p.numbers["drain_size"].widget) and row(p.fields["drain"].widget))
    value("drain_size", "2.5")
    h.caught_up(p)
    h.check("H: the dialog says what it makes", "2 drain holes of 2.5 mm" in p.info.text(), p.info.text())
    h.check("H: it says all it has to say", p.info.height() >= p.info.heightForWidth(p.info.width()),
            (p.info.height(), p.info.heightForWidth(p.info.width())))
    h.check("H: they stand out at the bottom", p.step.Mesh.BoundBox.ZMin < -2 and p.step.Mesh.BoundBox.ZMax < 16.01,
            str(p.step.Mesh.BoundBox))
    h.settle()
    h.check("H: and that is in sight", p.info.visibleRegion().boundingRect().height() > 0.9 * p.info.heightForWidth(
        p.info.width()), (p.info.visibleRegion().boundingRect().height(), p.info.heightForWidth(p.info.width())))
    h.shot("9-drain")
    bs.click_box("drain")
    h.settle()
    h.click(V(20, 12, 16))
    h.settle()
    h.check("H: a face is picked, and where", len(p.links["drain"]) == 1 and len(p.drain_near) == 1
            and (p.drain_near[0] - V(20, 12, 16)).Length < 1.0, (p.links, p.drain_near))
    h.caught_up(p)
    h.check("H: no refusal", not p.message.text(), p.message.text())
    h.task_button("OK")


h_values.done = lambda: m.panel() is None
h_values.done_what = "the dialog closed"
h_values.timeout_s = 60


def h_made():
    import math
    from Fission180Tests.headless.lattice_check import filled

    made = step()
    gone = 600 - filled(made.Mesh, (0, 0, 15.5))
    want = 2 * math.pi * 1.25**2
    h.check("H: two round holes of 2.5 mm in the top", m.closed(made) and abs(gone - want) < 0.02 * want, (gone, want))
    h.check("H: the volume stays, less the holes", 0 < s["plain"] - m.volume(made) < 0.01 * s["plain"],
            (m.volume(made), s["plain"]))
    h.shot("10-drained")
    bs.undo()
    h.check("H: undo", abs(m.volume(made) - s["plain"]) < 1e-3 and not made.Drain, m.volume(made))


def end():
    h.expect_no_errors("Volumetric Lattice")


h.run(
    "lattice_dialog",
    [setup, a_open, a_pick, a_values, b_made, c_cancel, c_again, c_thickness, c_undo, i_square, i_into, i_back, d_faces, d_end,
     d_made, d_open, d_opened, d_bare, d_bared, e_open, e_stop, e_stopped, e_nothing,
     g_open, g_fill, g_made, h_values, h_made, end],
    paced_by="state",
)
