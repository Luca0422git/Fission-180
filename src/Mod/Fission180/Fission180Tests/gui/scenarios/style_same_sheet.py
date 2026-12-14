# SPDX-License-Identifier: LGPL-2.1-or-later
"""A style sheet set again with the same text leaves the widget alone (Fission 180's
setStyleSheet hook, theme._install_hook; docs/fission180/quest-native/efficiency/qt-ui.md
E8-04). Qt re-styles and repaints a shown widget on every setStyleSheet, even with the same
text (one StyleChange and two PaletteChange events each), and the sketch panels refresh on
every drag step of a handle.

The sketch: a rectangle (10,10)-(30,20).

A  L, then MODIFY > Move/Copy: the MOVE/COPY panel, Objects active (its Select button in the
   active style). 50 refresh() with nothing changed: no StyleChange in the panel; the button
   keeps its style. Esc: the panel goes.
B  MODIFY > Sketch Scale: the SKETCH SCALE panel (it sets its two style sheets on every refresh
   without a check of its own). 50 refresh(): no StyleChange in the panel. Point's Select:
   the active style moves to Point (a real change still re-styles: StyleChange events).
C  The Light look: the active button in the light colours; 50 refresh(): no StyleChange and
   still the light colours. Back to Dark: the dark colours again.
D  The panel's base point note: its own style sheet set 50 times more: no StyleChange; another
   colour: re-styled at once, then its own again.
E  Esc, Finish Sketch: nothing left, no error.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as wi

s = {}
NOTE_STYLE = "color: #aab4c3;"  # the Scale panel's base point note (sketch_scale_tool.py)


class StyleChanges(QtCore.QObject):
    """Counts the StyleChange events Qt sends to a panel and the widgets in it."""

    def __init__(self, panel):
        super().__init__()
        self.panel, self.count = panel, 0
        QtWidgets.QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.StyleChange and isinstance(obj, QtWidgets.QWidget):
                if obj is self.panel or self.panel.isAncestorOf(obj):
                    self.count += 1
        except Exception:
            pass
        return False

    def stop(self):
        QtWidgets.QApplication.instance().removeEventFilter(self)
        return self.count


def found(name):
    w = Gui.getMainWindow().findChild(QtWidgets.QFrame, name)
    return w if w is not None and w.isVisible() else None


def move_panel():
    return found("Fission180SketchMovePanel")


def scale_panel():
    return found("Fission180SketchScalePanel")


def tool(title):
    t = st.tool()
    return t if t is not None and t.title == title else None


def active():
    from fission180 import sketch_move_tool

    return sketch_move_tool._ACTIVE


def refresh_50(panel):
    """50 refresh() with nothing changed; the StyleChange events they caused (Qt sends them at
    once, inside setStyleSheet, and posted ones arrive with the events processed after)."""
    counter = StyleChanges(panel)
    try:
        for _ in range(50):
            panel.refresh()
        QtWidgets.QApplication.processEvents()
    finally:
        changes = counter.stop()
    return changes


# -- setup -------------------------------------------------------------------------------------
def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SameStyle")
    h.fit()
    Gui.getMainWindow().activateWindow()


def create_sketch():
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


def opened():
    s["sk"] = st.s["sk"] = h.in_sketch()
    if not h.check("sketch open on XY", s["sk"] is not None):
        return
    doc = App.ActiveDocument
    doc.openTransaction("Setup")
    h.draw_rectangle(s["sk"], 10, 10, 30, 20)
    s["sk"].solve()
    doc.commitTransaction()
    doc.recompute()
    h.fit(iso=False)


# -- A: Move/Copy ------------------------------------------------------------------------------
def a_line_tool():
    h.press("l")


def a_button():
    h.wait_for(si.drawing, "the Line tool to run")
    si.menu_item("MODIFY", "Move/Copy")


def a_refresh():
    from fission180 import theme

    h.wait_for(lambda: move_panel() is not None, "the MOVE/COPY panel")
    panel = move_panel()
    t = tool("Move/Copy")
    h.check("A: Move/Copy runs, Objects active", t is not None and t.field == "objects")
    button = panel.findChild(QtWidgets.QPushButton, "Fission180SketchMoveObjects")
    if not h.check("A: the Objects Select button", button is not None):
        return
    h.check("A: in the active style", button.styleSheet() == theme.translate(active()))
    changes = refresh_50(panel)
    h.check("A: 50 refresh() with nothing changed: no StyleChange", changes == 0, changes)
    h.check("A: the button keeps its style", button.styleSheet() == theme.translate(active()))


def a_esc():
    si.key(QtCore.Qt.Key_Escape)


def a_gone():
    h.wait_for(lambda: move_panel() is None and tool("Move/Copy") is None, "Move/Copy to end")


# -- B: Sketch Scale ---------------------------------------------------------------------------
def b_start():
    Gui.Selection.clearSelection()
    si.menu_item("MODIFY", "Sketch Scale")


def b_refresh():
    h.wait_for(lambda: scale_panel() is not None, "the SKETCH SCALE panel")
    panel = scale_panel()
    t = tool("Sketch Scale")
    h.check("B: Sketch Scale runs, Objects active", t is not None and t.field == "objects")
    h.check("B: Objects in the active style", panel.objects.styleSheet() != "")
    h.check("B: Point not", panel.point.styleSheet() == "")
    changes = refresh_50(panel)
    h.check("B: 50 refresh() with nothing changed: no StyleChange", changes == 0, changes)


def b_point():
    s["changes"] = StyleChanges(scale_panel())
    wi.click(scale_panel().point)


def b_moved():
    from fission180 import theme

    h.wait_for(lambda: tool("Sketch Scale").field == "point", "Point to be active")
    panel = scale_panel()
    h.wait_for(lambda: panel.point.styleSheet() != "", "Point's Select in the active style")
    changes = s.pop("changes").stop()
    h.check(
        "B: Point's Select in the active style",
        panel.point.styleSheet() == theme.translate(active()),
    )
    h.check("B: Objects' no more", panel.objects.styleSheet() == "", panel.objects.styleSheet())
    h.check("B: a real change still re-styles", changes > 0, changes)


# -- C: the Light look -------------------------------------------------------------------------
def c_light():
    from fission180 import theme

    theme.set_theme("light")


def c_refresh():
    from fission180 import theme

    h.wait_for(lambda: theme.is_light(), "the Light look")
    panel = scale_panel()
    light = theme.translate(active())
    h.check("C: the light colours differ from the dark ones", light != active())
    h.check("C: the active button in the light colours", panel.point.styleSheet() == light)
    # (a switch also puts the kept original back on Objects' button, set to "" since: the
    # panel's next refresh clears it, as before)
    panel.refresh()
    h.check("C: Objects' button cleared again", panel.objects.styleSheet() == "")
    changes = refresh_50(panel)
    h.check("C: 50 refresh() in Light: no StyleChange", changes == 0, changes)
    h.check("C: still the light colours", panel.point.styleSheet() == light)


def c_dark():
    from fission180 import theme

    theme.set_theme("dark")


def c_back():
    from fission180 import theme

    h.wait_for(lambda: not theme.is_light(), "the Dark look")
    panel = scale_panel()
    panel.refresh()
    h.check(
        "C: back in Dark: the dark colours again",
        panel.point.styleSheet() == theme.translate(active()),
        panel.point.styleSheet(),
    )


# -- D: a label through the hook ---------------------------------------------------------------
def d_label():
    from fission180 import theme

    note = scale_panel().point_note
    own = theme.translate(NOTE_STYLE)
    h.check("D: the note has its own style", note.styleSheet() == own, note.styleSheet())
    counter = StyleChanges(note)
    try:
        for _ in range(50):
            note.setStyleSheet(NOTE_STYLE)
        QtWidgets.QApplication.processEvents()
    finally:
        changes = counter.stop()
    h.check("D: its own style 50 times more: no StyleChange", changes == 0, changes)
    counter = StyleChanges(note)
    try:
        note.setStyleSheet("color: #aab4c4;")
        QtWidgets.QApplication.processEvents()
    finally:
        changes = counter.stop()
    h.check("D: another colour: re-styled at once", changes > 0, changes)
    h.check("D: the other colour set", note.styleSheet() == theme.translate("color: #aab4c4;"))
    note.setStyleSheet(NOTE_STYLE)
    h.check("D: its own again", note.styleSheet() == own, note.styleSheet())


# -- E -----------------------------------------------------------------------------------------
def e_esc():
    si.key(QtCore.Qt.Key_Escape)


def e_gone():
    h.wait_for(
        lambda: scale_panel() is None and tool("Sketch Scale") is None, "Sketch Scale to end"
    )


def finish():
    h.ribbon("Finish Sketch")


def end():
    h.check("the sketch is closed", h.in_sketch() is None)
    h.expect_no_errors("same style sheets")


STEPS = [
    new_design,
    create_sketch,
    pick_xy,
    opened,
    a_line_tool,
    a_button,
    a_refresh,
    a_esc,
    a_gone,
    b_start,
    b_refresh,
    b_point,
    b_moved,
    c_light,
    c_refresh,
    c_dark,
    c_back,
    d_label,
    e_esc,
    e_gone,
    finish,
    end,
]

h.run("style_same_sheet", si.watched(STEPS), paced_by="state")
