# SPDX-License-Identifier: LGPL-2.1-or-later
"""Any tool replaces the one running, as in Fusion (Luca, 2026-11-09: "Selecting other tools
while having a tool already selected sometimes does not work. This is a bug i have reported
multiple times and it is still not fixed. FIX IT.").

What a sweep of every SKETCH and SOLID command after another found (2026-11-09): FreeCAD's own
drawing tools, started from the ribbon or a key, left Fission 180's Line or Fillet running under
them (both took the clicks); FreeCAD's own panel commands stopped at FreeCAD's "A dialog is
already open" question. commands.make_way_for now ends the running tool first.

A  In a sketch: L (Fission 180's Line), then the ribbon's 2-Point Rectangle button: the Line
   has stopped, FreeCAD's Rectangle runs. Fillet, then C (Center Diameter Circle by its key):
   the Fillet has stopped, the circle tool runs.
   L again, then S (the command search), "2-Point Rectangle", Enter: the Line has stopped,
   FreeCAD's Rectangle runs (the search ran commands without ending the running one).
   The keys of A are typed as a real keyboard sends them (h.keyboard: to the widget with the
   keyboard focus; h.press aimed at the 3D view). After the Rectangle's first click its value
   box has the keyboard: C goes into it (the text box for a parameter's name, "c"; Fusion's
   value boxes take letters); Esc closes it, Esc stops the Rectangle, then C starts the circle.
B  Finish Sketch. Extrude (E) open, then CONSTRUCT > User Coordinate System: no question pops
   up, the Extrude panel is gone, the coordinate system's panel is open.
C  ... and the Fission 180 interface stays on with it (FreeCAD switches to Part Design to edit
   it: the interface went off, ribbon and keys with it, found by a sweep of every tool then E,
   2026-11-10). E: the coordinate system's panel is finished, Extrude opens, the interface is
   still on.
"""
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

state = {}
V = App.Vector


def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def freecad_tool_running():
    """FreeCAD's drawing tool: its cursor on the 3D view (sketch_mode.tool_running)."""
    s = session()
    if s is None or s.gl is None:
        return False
    return s.gl.cursor().shape() != QtCore.Qt.ArrowCursor and not s.line.active and not (
        s.tool is not None and s.tool.active
    )


def run(label, tab_id):
    from fission180 import ribbon_config as cfg, ribbon_ui

    available = set(Gui.listCommands())
    for tab in cfg.TABS:
        if tab["id"] != tab_id:
            continue
        for grp in tab["groups"]:
            for entry in cfg.iter_items(grp["items"]):
                if entry["label"] == label:
                    resolved = ribbon_ui.resolve(entry["command"], available)
                    if resolved:
                        ribbon_ui.run(resolved, label)  # what its button or menu entry does
                        return True
    h.check("the command %s exists" % label, False)
    return False


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ToolSwitch")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    block = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(block, 0, 0, 40, 30)
    extrude.make(body, block, {"distance": 10.0})
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 50, 0, 80, 20)
    App.ActiveDocument.recompute()
    state["sketch"] = sk
    Gui.ActiveDocument.setEdit(sk.Name)
    h.fit(iso=False)
    h.gl_widget().setFocus()  # (the person's last click was in the 3D view: it has the keys)


def a_line():
    h.check("the sketch is open", session() is not None)
    h.keyboard("l")


def a_rectangle():
    s = session()
    h.check("L: Fission 180's Line runs", s is not None and s.line.active)
    h.ribbon("2-Point Rectangle")


def a_rectangle_runs():
    s = session()
    h.check("the ribbon's Rectangle: the Line has stopped", s is not None and not s.line.active)
    h.check("...and FreeCAD's Rectangle runs", freecad_tool_running())
    h.keyboard(QtCore.Qt.Key_Escape)


def a_fillet():
    run("Fillet", "sketch")


def a_circle_key():
    s = session()
    h.check("Fillet runs", s is not None and s.tool is not None and s.tool.active
            and type(s.tool).__name__ == "SketchFillet", s and s.tool)
    h.keyboard("c")


def a_circle_runs():
    s = session()
    h.check("C: the Fillet has stopped", s is not None and (s.tool is None or not s.tool.active),
            s and s.tool)
    h.check("...and the circle tool runs", freecad_tool_running())
    h.keyboard(QtCore.Qt.Key_Escape)


def a_rectangle_click():
    h.ribbon("2-Point Rectangle")


def a_rectangle_first():
    h.check("the Rectangle runs", freecad_tool_running())
    _click(V(60, 30, 0))


def a_after_click_key():
    _move(V(70, 36, 0))
    from Fission180Tests.gui import sketch_input as si

    h.check(
        "after its first click the Rectangle's value box has the keyboard",
        si.focus_class() == "Gui::QuantitySpinBox",
        si.focus_class(),
    )
    h.keyboard("c")


def a_into_the_box():
    s = session()
    box = s.names.box if s is not None else None
    h.check(
        "...so C goes into it: the text box for a parameter's name opens",
        box is not None and box.isVisible() and box.text() == "c",
        box and box.text(),
    )
    h.check("...and the Rectangle still runs", freecad_tool_running())
    h.keyboard(QtCore.Qt.Key_Escape)


def a_box_closed():
    s = session()
    h.check("Esc closes that text box, the Rectangle still runs",
            s is not None and s.names.box is None and freecad_tool_running())
    h.keyboard(QtCore.Qt.Key_Escape)


def a_rectangle_stopped():
    h.check("a second Esc stops the Rectangle", not freecad_tool_running())
    h.keyboard("c")


def a_circle_after():
    from fission180 import recent

    last = recent.last()
    h.check("then C starts the circle tool",
            last is not None and last[0] == "Sketcher_CreateCircle" and freecad_tool_running(),
            last)
    h.keyboard(QtCore.Qt.Key_Escape)


def _sketch_point(p):
    return state["sketch"].getGlobalPlacement().multVec(p)


def _move(p):
    from PySide import QtGui as _QtGui

    pos = h.screen_point(_sketch_point(p))
    _QtGui.QCursor.setPos(h.gl_widget().mapToGlobal(pos))
    h.move(pos)
    h.view_drawn()


def _click(p):
    _move(p)
    pos = h.screen_point(_sketch_point(p))
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def a_line_again():
    h.keyboard("l")


def a_search():
    s = session()
    h.check("L: the Line runs again", s is not None and s.line.active)
    h.keyboard("s")


def a_search_type():
    from fission180 import search_ui

    def dialog():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, search_ui.CommandSearchDialog) and w.isVisible():
                return w
        return None

    h.wait_for(lambda: dialog() is not None, "the command search")
    box = dialog()
    QtTest.QTest.keyClicks(box._edit, "2-Point Rectangle")
    QtWidgets.QApplication.processEvents()
    h.wait_for(lambda: box._list.count() > 0, "a search result")
    item = box._list.currentItem() or box._list.item(0)
    h.check("the search finds 2-Point Rectangle", "2-Point Rectangle" in item.text(), item.text())
    QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Return)
    QtWidgets.QApplication.processEvents()


def a_search_runs():
    h.settle("the rectangle tool")
    s = session()
    h.check("the search's Rectangle: the Line has stopped", s is not None and not s.line.active)
    h.check("...and FreeCAD's Rectangle runs", freecad_tool_running())
    h.keyboard(QtCore.Qt.Key_Escape)


def b_finish():
    h.ribbon("Finish Sketch")


def b_extrude():
    h.check("the sketch is closed", session() is None)
    h.click_empty()
    h.press("e")


def b_ucs():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    h.check("Extrude is open", p is not None and not p._closed)
    state["popups"] = []
    watch = h.when(lambda: bool(h.popups()), lambda: state["popups"].extend(h.popups()) or h.close_popups(),
                   "a question from FreeCAD")
    try:
        run("User Coordinate System", "solid")
        h.settle("the coordinate system to open")
    finally:
        watch["cancelled"] = True


def b_ucs_open():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    h.check("no question popped up", not state["popups"], state["popups"])
    h.check("the Extrude panel is gone", p is None or p._closed)
    edit = Gui.ActiveDocument.getInEdit()
    h.check("the coordinate system's panel is open",
            bool(Gui.Control.activeDialog()) and edit is not None
            and edit.Object.TypeId == "PartDesign::CoordinateSystem",
            edit.Object.TypeId if edit is not None else None)
    h.shot("B-ucs-after-extrude")


def c_interface_on():
    from fission180 import shell

    h.check("C: the interface stays on while it is open", shell.is_on())
    ribbon = shell.ribbon()
    h.check("...its ribbon shown", ribbon is not None and ribbon.isVisible())
    h.press("e")


def c_extrude():
    from fission180 import extrude_ui, shell

    p = extrude_ui.ExtrudePanel.last
    edit = Gui.ActiveDocument.getInEdit()
    h.check("C: E finished the coordinate system's panel",
            edit is None or edit.Object.TypeId != "PartDesign::CoordinateSystem",
            edit.Object.TypeId if edit is not None else None)
    h.check("...and Extrude opens", p is not None and not p._closed)
    h.check("...the interface still on", shell.is_on())
    h.task_button("Cancel")


def b_closed():
    h.check("Cancel closes it", not Gui.Control.activeDialog())


h.run(
    "tool_switch_any",
    [setup, a_line, a_rectangle, a_rectangle_runs, a_fillet, a_circle_key, a_circle_runs,
     a_rectangle_click, a_rectangle_first, a_after_click_key, a_into_the_box, a_box_closed,
     a_rectangle_stopped, a_circle_after, a_line_again,
     a_search, a_search_type, a_search_runs, b_finish,
     b_extrude, b_ucs, b_ucs_open, c_interface_on, c_extrude, b_closed],
    paced_by="state",
)
