# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every command ends the tool that runs, Measure among them, and Measure has a pointer of its own (Luca,
2027-01-01: "The measure tool is lacking a cursor icon? also clicking on measure doesnt override the tool thats
currently selected. that needs to happen with ALL tools").

A sweep of all 116 tools of the SKETCH tab showed it: only the sketch's own commands ended the running one. Measure,
Window Selection, Change Parameters and a dozen more left it on under them, and nothing ended Measure in a sketch.

A  In a sketch: Fillet, then I: the Fillet has ended, Measure is open, the pointer is the arrow with the ruler, and
   the sketch does not take that pointer for a drawing tool.
B  A pan: the ruler is back after it (FreeCAD puts its plain arrow there). Fit leaves Measure open: it only looks.
C  L: Measure has closed, the Line runs with its crosshair. Window Selection: the Line has ended.
D  FreeCAD's 2-Point Rectangle, then the ribbon's Measure: the Rectangle has ended, the ruler shows. The Rectangle
   again: Measure has closed, the Rectangle runs. Esc ends it.
E  The sketch finished: I shows the ruler, E closes Measure, opens Extrude and the pointer is the plain arrow.
   I again: Extrude has closed. Then Extrude and the ribbon's Properties: Extrude has closed.
F  What is being drawn is kept by a command that is none of the sketch's own, as by Finish Sketch: a spline of three
   points and then Measure, and another and then E for Extrude. L in its place drops it, as Esc does.
"""
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import tool_switch_steps as t

session, run, freecad_tool_running = t.session, t.run, t.freecad_tool_running


def viewer():
    from fission180 import sketch_mode

    return sketch_mode.view_widget(h.gl_widget())


def pointer():
    """"ruler", "arrow", or what else the 3D view shows."""
    from fission180 import sketch_cursor

    now = h.gl_widget().cursor()
    if now.shape() == QtCore.Qt.BitmapCursor:
        return "ruler" if sketch_cursor.at_rest(now) else "a tool's picture"
    return "arrow" if now.shape() == QtCore.Qt.ArrowCursor else str(now.shape())


def measure():
    """The open Measure dialog, or None."""
    from fission180 import measure_ui

    last = measure_ui.MeasurePanel.last
    return last if last is not None and not last._closed else None


def own_tool():
    s = session()
    return s is not None and ((s.tool is not None and s.tool.active) or s.line.active)


def a_fillet():
    h.check("the sketch is open", session() is not None)
    run("Fillet", "sketch")


def a_measure():
    h.check("Fillet runs", own_tool())
    h.keyboard("i")


def a_ended():
    h.check("A: I ends the Fillet", not own_tool())
    h.check("...Measure is open", measure() is not None)
    h.check("...its pointer is the arrow with the ruler", pointer() == "ruler", pointer())
    h.check("...which the sketch does not take for a drawing tool", not session().tool_running())
    h.shot("A-measure-in-sketch")


def b_pan():
    gl, mid = h.gl_widget(), QtCore.Qt.MiddleButton
    seen, spot = [], gl.rect().center()

    def send(kind, at, button, buttons):
        event = QtGui.QMouseEvent(kind, QtCore.QPointF(at), QtCore.QPointF(gl.mapToGlobal(at)), button, buttons,
                                  QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(gl, event)
        seen.append(pointer())

    send(QtCore.QEvent.MouseButtonPress, spot, mid, mid)
    for step in range(1, 5):
        send(QtCore.QEvent.MouseMove, spot + QtCore.QPoint(8 * step, 4 * step), QtCore.Qt.NoButton, mid)
    send(QtCore.QEvent.MouseButtonRelease, spot + QtCore.QPoint(32, 16), mid, QtCore.Qt.NoButton)
    h.settle("the pan to end")
    h.check("B: the pan showed its own pointer", "a tool's picture" in seen, seen)
    h.check("...and the ruler is back after it", pointer() == "ruler", pointer())
    from fission180 import ribbon_ui

    ribbon_ui.run(ribbon_ui.resolve("Std_ViewFitAll", set(Gui.listCommands())), "Fit")
    h.settle("the view to fit")
    h.check("Fit leaves Measure open", measure() is not None and pointer() == "ruler", pointer())
    h.fit(iso=False)


def c_line():
    h.gl_widget().setFocus()
    h.keyboard("l")


def c_ended():
    h.check("C: L closes Measure", measure() is None)
    h.check("...and the Line runs", session().line.active)
    run("Window Selection", "sketch")
    h.settle("the selection mode")
    h.check("Window Selection ends the Line", not own_tool())
    run("Select", "sketch")


def d_rectangle():
    h.ribbon("2-Point Rectangle")


def d_measure():
    h.check("the Rectangle runs", freecad_tool_running())
    run("Measure", "sketch")


def d_ended():
    h.check("D: the ribbon's Measure ends FreeCAD's Rectangle", not freecad_tool_running())
    h.check("...Measure is open, with its ruler", measure() is not None and pointer() == "ruler", pointer())
    h.ribbon("2-Point Rectangle")


def d_again():
    h.check("the Rectangle closes Measure", measure() is None)
    h.check("...and runs", freecad_tool_running())
    h.gl_widget().setFocus()
    h.keyboard(QtCore.Qt.Key_Escape)


def e_finish():
    h.check("Esc ends the Rectangle", not freecad_tool_running())
    h.ribbon("Finish Sketch")


def e_measure():
    h.check("the sketch is closed", session() is None)
    h.click_empty()
    h.press("i")


def e_ruler():
    h.check("E: Measure shows its ruler in the design", measure() is not None and pointer() == "ruler", pointer())
    h.press("e")


def e_extrude():
    from fission180 import extrude_ui

    h.check("E closes Measure", measure() is None)
    h.check("...opens Extrude", t.panel_open(extrude_ui.ExtrudePanel))
    h.check("...and the pointer is the plain arrow", pointer() == "arrow", pointer())
    h.press("i")


def e_closed():
    from fission180 import extrude_ui

    h.check("I closes Extrude", measure() is not None and not t.panel_open(extrude_ui.ExtrudePanel))
    h.press("e")


def e_properties():
    from fission180 import extrude_ui

    h.check("Extrude is open again", t.panel_open(extrude_ui.ExtrudePanel))
    run("Properties", "solid")
    h.settle("Properties")
    h.check("Properties closes Extrude", not t.panel_open(extrude_ui.ExtrudePanel))
    h.check("...nothing else is open", not Gui.Control.activeDialog())


def splines():
    obj = session().sketch if session() is not None else App.ActiveDocument.getObject(NAME[0])
    return len([g for g in obj.Geometry if "BSpline" in g.TypeId])


NAME = []


def spline_from(x0, y):
    def spline():
        run("Fit Point Spline", "sketch")
        h.settle("the spline tool")
        for x, off in ((0, 0), (6, 1.5), (12, 0)):
            h.click(App.Vector(x0 + x, y + off, 0))
            h.settle("a point of the spline")

    return spline


def f_sketch():
    Gui.Control.closeDialog()
    t.setup()


def f_measure():
    NAME[:] = [session().sketch.Name]
    h.press("i")


def f_kept():
    h.check("F: the spline that was being drawn is made when Measure opens", splines() == 1, splines())
    h.check("...and Measure is open", measure() is not None)
    NAME.append(len(session().sketch.Geometry))  # (with the points the spline goes through)


def f_line():
    h.press("l")


def f_dropped():
    h.check("L drops a spline that is being drawn", splines() == 1, splines())
    h.check("...no point of it is left", len(session().sketch.Geometry) == NAME[1], (len(session().sketch.Geometry), NAME[1]))
    h.press(QtCore.Qt.Key_Escape)
    h.press(QtCore.Qt.Key_Escape)


def f_extrude():
    h.press("e")


def f_extruding():
    h.check("E keeps the spline that was being drawn", splines() == 2, splines())
    h.check("...and the sketch is closed", session() is None)


h.run(
    "tool_ends_running",
    [t.setup, a_fillet, a_measure, a_ended, b_pan, c_line, c_ended, d_rectangle, d_measure, d_ended, d_again, e_finish,
     e_measure, e_ruler, e_extrude, e_closed, e_properties, f_sketch, spline_from(5, -5), f_measure, f_kept, spline_from(25, -5),
     f_line, f_dropped, spline_from(5, 34), f_extrude, f_extruding],
    paced_by="state",
)
