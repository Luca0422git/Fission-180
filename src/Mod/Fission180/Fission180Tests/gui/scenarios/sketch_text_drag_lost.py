# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dragging a sketch text that ends some other way than by letting go of the left button over
the 3D view: its undo step "Move Text" is closed all the same (hunt 2026-12-21; it stayed
open, and what was done next went into it).

  A  the view never gets the release (a dialog took the mouse): the next move with no button
     down ends the drag; the text stays where it was dragged, one step "Move Text"
  B  the right button pressed and let go in the middle of a drag, then the left one let go:
     the same
Before them the sketch opens slowly, other timers running meanwhile, as on a busy computer: the
text's handles looked for the sketch once, 50 ms after it opened, and stayed away for good when it
was not ready by then (this scenario failed once in seven, 2026-12-22).
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import text_input as ti

V = App.Vector
s = st.s


def undo_names():
    return list(App.ActiveDocument.UndoNames)


def layer():
    from fission180 import text_ui

    return text_ui.current_layer()


def slow_start():
    """Sketch mode takes longer to start than text_ui's look at it (50 ms after it opened):
    events go on until that look was made."""
    from fission180 import sketch_mode, text_ui

    real, look = sketch_mode.repark_keys, text_ui._session_changed
    looked = []

    def looking():
        looked.append(True)
        look()

    def slowly():
        sketch_mode.repark_keys = real
        while not looked:
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.WaitForMoreEvents)
        text_ui._session_changed = look
        s["slow"] = True
        real()

    text_ui._session_changed = looking
    sketch_mode.repark_keys = slowly


def make_text():
    h.check("the sketch opened slowly", s.get("slow"))
    from fission180 import text

    view = h.view()
    view.viewTop()
    view.getCameraNode().height.setValue(90.0)
    spec = text.default_spec()
    spec.update(text="HI", height=12.0, corner=(-20.0, 0.0), width=40.0, frame_height=16.0)
    doc = App.ActiveDocument
    doc.openTransaction("Text")
    s["text"] = text.make(s["sk"], spec)
    doc.commitTransaction()
    doc.recompute()


make_text.done = lambda: layer() is not None and bool(s["text"].Shape.Faces)
make_text.done_what = "the text in the open sketch"


def drag():
    """Press the first letter and drag it 8 mm to the right and up. Returns the last pixel."""
    s["undo"], s["at"] = undo_names(), ti.frame_of(s["text"])[0]
    x, y = ti.middle_of_first_letter(s["text"])
    st.press(V(x, y, 0))
    st.drag_to(V(x + 8, y + 8, 0), steps=6)
    return h.screen_point(st.g(V(x + 8, y + 8, 0)))


def check(tag):
    doc = App.ActiveDocument
    now = ti.frame_of(s["text"])[0]
    h.check("%s the text stays where it was dragged" % tag,
            now[0] > s["at"][0] + 5 and now[1] > s["at"][1] + 5, (s["at"], now))
    h.check("%s no undo step is left open" % tag,
            not doc.HasPendingTransaction and App.getActiveTransaction() is None,
            (doc.HasPendingTransaction, App.getActiveTransaction()))
    names = undo_names()
    h.check("%s one step 'Move Text'" % tag,
            names[:1] == ["Move Text"] and len(names) == len(s["undo"]) + 1, names[:3])


def a_lost():
    Gui.Selection.clearSelection()
    pos = drag()
    QtTest.QTest.mouseRelease(Gui.getMainWindow().statusBar(), QtCore.Qt.LeftButton)
    widget = h.gl_widget()
    event = QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove,
        QtCore.QPointF(pos),
        QtCore.QPointF(widget.mapToGlobal(pos)),
        QtCore.Qt.NoButton,
        QtCore.Qt.NoButton,
        QtCore.Qt.NoModifier,
    )
    QtWidgets.QApplication.sendEvent(widget, event)
    QtWidgets.QApplication.processEvents()
    check("A")


def b_right():
    pos = drag()
    widget = h.gl_widget()
    QtTest.QTest.mousePress(widget, QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)
    QtTest.QTest.mouseRelease(widget, QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)
    st.release(pos)
    h.close_menus()


def b_check():
    check("B")


h.run("sketch_text_drag_lost", [slow_start] + st.start_steps("TextDragLost") + [make_text, a_lost, b_right, b_check],
      paced_by="state")
