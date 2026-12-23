# SPDX-License-Identifier: LGPL-2.1-or-later
"""A right click on a thing means that thing (right_click.py), with nothing selected before.

Block 40 x 30 x 10, everything with the mouse in the 3D view.
A  Right click on the top face: it is selected while the menu is open, and every row of
   the list is on the screen (the last four were not). Esc: nothing is selected.
B  The same, Press Pull: its dialog has that face. Cancel.
C  Right click on an edge, Fillet in the list: its dialog has that edge. Cancel.
D  Right click on a face, Fit (not about a thing): nothing is selected afterwards.
E  An edge selected with a left click, then a right click on a face: the edge stays selected, also
   after Esc.
F  Right click beside the part: nothing is selected.
G  Fillet open with an edge: a right click on a face leaves its edge as it is.
H  Right click on the top face, Create Sketch: the sketch is on that face (10 mm up).
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

V = App.Vector
TOP, EDGE, SIDE = V(28, 8, 10), V(20, 0, 10), V(20, 0, 5)
RIGHT = QtCore.Qt.RightButton
s = {}


def selected():
    return [name.split(".")[-1] for x in Gui.Selection.getSelectionEx("*", 0) for name in x.SubElementNames]


def panel():
    from fission180 import taskui

    return taskui.current()


def settled(done, what):
    def wrap(fn):
        fn.done, fn.done_what = done, what
        return fn

    return wrap


def closed():
    return panel() is None and not Gui.Control.activeDialog()


def menu_open():
    return si.marking_menu() is not None


def menu_closed():
    return not menu_open()


def setup():
    from fission180 import commands, home_ui

    home_ui.new_design()
    doc = App.ActiveDocument
    body = commands.ensure_body()
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    s.update(doc=doc, body=body)
    h.fit()


def right_click(point, name):
    @settled(menu_open, "the menu")
    def step():
        h.click(point, button=RIGHT)

    step.__name__ = name
    return step


def slot(label, done, what, name):
    @settled(done, what)
    def step():
        si.marking_slot(label)

    step.__name__ = name
    return step


def row(label, done, what, name):
    @settled(done, what)
    def step():
        menu = si.marking_menu()
        for i in range(menu.list.count()):
            item = menu.list.item(i)
            if item.text().split("    ")[0] == label:
                w.click(menu.list.viewport(), menu.list.visualItemRect(item).center())
                return
        h.check("the list has " + label, False)

    step.__name__ = name
    return step


def every_row_shown():
    from fission180 import screens

    menu = si.marking_menu()
    listing, unseen = menu.list, []
    screen = screens.of(menu).geometry()
    bar = listing.verticalScrollBar()
    if bar.maximum() > 0:  # (no room for all under the ring: a bar to be seen, and rows to scroll to)
        h.check("A the longer list has its scroll bar", bar.isVisible())
        if not bar.isVisible():
            unseen.append("no scroll bar")
    for i in range(listing.count()):
        listing.scrollToItem(listing.item(i))
        corner = listing.visualItemRect(listing.item(i)).bottomLeft()
        seen = listing.viewport().rect().contains(corner)
        seen = seen and menu.rect().contains(listing.viewport().mapTo(menu, corner))
        if not (seen and screen.contains(listing.viewport().mapToGlobal(corner))):
            unseen.append(listing.item(i).text())
    h.check("A every row of the list can be seen", listing.count() > 10 and not unseen, unseen)
    ring = menu.pos() + QtCore.QPoint(menu.width() // 2, menu.width() // 2)
    h.check("A the ring is round the spot that was clicked",
            (ring - menu.asked_at).manhattanLength() <= 2, (ring, menu.asked_at))


def escape(name):
    @settled(menu_closed, "the menu closed")
    def step():
        QtTest.QTest.keyClick(si.marking_menu(), QtCore.Qt.Key_Escape)

    step.__name__ = name
    return step


@settled(closed, "the dialog closed")
def cancel():
    h.task_button("Cancel")


def expect(what, wanted, name):
    def step():
        h.check(what, selected() == wanted, selected())

    step.__name__ = name
    return step


def b_target():
    names = list(getattr(panel(), "names", []))
    h.check("B Press Pull has the face right-clicked", names == ["Face6"], names)


def edges():
    return [name for x in Gui.Selection.getSelectionEx("*", 0) for name in x.SubElementNames]


def c_edges():
    s["row"] = panel().message.text() if hasattr(panel(), "message") else ""
    h.check("C Fillet does not ask for an edge", closed() is False and preview_there(), s["row"])


def preview_there():
    return s["body"].Tip is not None and s["body"].Tip.Name.startswith("Fillet")


def g_same():
    h.check("G the fillet keeps its edge", preview_there(), s["body"].Tip.Name)
    h.check("G the ring has OK", "OK" in si.marking_labels(), si.marking_labels())
    s["base"] = list(s["body"].Tip.Base[1])
    h.check("G one edge", len(s["base"]) == 1, s["base"])


def left_edge():
    h.click(EDGE)
    s["edge"] = selected()
    h.check("E an edge is selected", len(s["edge"]) == 1 and s["edge"][0].startswith("Edge"), s["edge"])


def e_same(when):
    def step():
        h.check("E the edge stays selected " + when, selected() == s["edge"], selected())

    step.__name__ = "e_" + when.split()[-1].lower()
    return step


@settled(menu_open, "the menu")
def f_beside():
    gl = h.gl_widget()
    w.click(gl, QtCore.QPoint(60, 60), button=RIGHT)


def clear():
    Gui.Selection.clearSelection()


def in_sketch():
    edited = Gui.ActiveDocument.getInEdit()
    return edited is not None and edited.Object.TypeId.startswith("Sketcher")


def h_plane():
    sketch = Gui.ActiveDocument.getInEdit().Object
    h.check("H the sketch lies on the face right-clicked", abs(sketch.getGlobalPlacement().Base.z - 10) < 1e-6,
            sketch.getGlobalPlacement().Base)


h.run(
    "right_click_takes",
    [
        setup,
        clear,
        right_click(TOP, "a_right"),
        expect("A the face is selected while the menu is open", ["Face6"], "a_selected"),
        every_row_shown,
        escape("a_escape"),
        expect("A Esc lets it go", [], "a_gone"),
        right_click(TOP, "b_right"),
        slot("Press Pull", lambda: panel() is not None, "Press Pull's dialog", "b_press_pull"),
        b_target,
        cancel,
        clear,
        right_click(EDGE, "c_right"),
        row("Fillet", lambda: panel() is not None and preview_there(), "a fillet on the edge", "c_fillet"),
        c_edges,
        right_click(TOP, "g_right"),
        g_same,
        escape("g_escape"),
        cancel,
        clear,
        right_click(TOP, "d_right"),
        row("Fit", menu_closed, "the menu closed", "d_fit"),
        expect("D Fit leaves nothing selected", [], "d_gone"),
        left_edge,
        right_click(TOP, "e_right"),
        e_same("with the menu open"),
        escape("e_escape"),
        e_same("after Esc"),
        clear,
        f_beside,
        expect("F nothing beside the part", [], "f_nothing"),
        escape("f_escape"),
        right_click(TOP, "h_right"),
        slot("Create Sketch", in_sketch, "the sketch open", "h_sketch"),
        h_plane,
    ],
    paced_by="state",
)
