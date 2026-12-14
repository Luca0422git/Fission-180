# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design closed while one of its sketches is open ends the sketch quietly (phone pass,
2026-12-14; on the PC too): its tab's x, Don't Save, wrote seven or eight Fission 180
warnings "Cannot access attribute ... of deleted object" (sketch inference, could not repair
the sketch, sketch helpers, fillet radius, constraint check, sketch fixed colour, sketch text,
sketch palette). FreeCAD recomputes the sketch as it leaves it, in an undo step of its own;
that step's commit set off the sketch's after-a-step work, which then ran on the deleted
sketch. Real input:

A  A new design; Create Sketch on XY (the plane's square); L, two clicks, Esc: a line (the
   sketch now waits for FreeCAD's recompute, as after any drawing). The design's tab x; Don't
   Save: the design is closed, FreeCAD committed its "Sketch recompute" step on the way (the
   case that warned), the sketch session ended with it and nothing of it is left (no session,
   no SKETCH PALETTE, no text layer, no Text panel), no command open, no warning (the harness
   fails the scenario on any Fission 180 warning).
B  The same with the Text panel open (SKETCH > CREATE > Text) when the x is clicked.
C  The same with a second design in front: the x of the design in the back closes it (FreeCAD
   recomputes nothing then); the sketch ends with it; the design in front stays open and in
   front.

Quitting with a sketch open: quit_gui.py's case "sketch".
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import text_input as ti
from Fission180Tests.gui import widget_input as wi

V = App.Vector
s = {"commits": []}


class _Commits:
    """The designs FreeCAD committed an undo step in (while one closes: its sketch's recompute)."""

    def slotCommitTransaction(self, doc):
        try:
            s["commits"].append(doc.Name)
        except Exception:
            pass


def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def lines():
    sketch = h.in_sketch()
    return len(si.lines(sketch)) if sketch is not None else -1


def left_over():
    """What of an ended sketch session is still there (empty when nothing)."""
    from fission180 import sketch_mode, text_ui

    left = []
    if sketch_mode._state["session"] is not None or sketch_mode._state.get("closing"):
        left.append("the sketch session")
    if text_ui._state["layer"] is not None:
        left.append("the text layer")
    main = Gui.getMainWindow()
    for name in ("Fission180SketchPalette", "Fission180TextPanel"):
        found = [w for w in main.findChildren(QtWidgets.QWidget, name) if w.isVisible()]
        if found:
            left.append(name)
    return left


def tab_x(name):
    """Click the x of the design's tab (Fission 180's document tabs at the top)."""
    label = App.getDocument(name).Label
    bar = h.document_tabs()
    index = -1
    if bar is not None:
        for i in range(bar.count()):
            if bar.tabText(i).replace("*", "").strip().startswith(label):
                index = i
    if not h.check("%s has a tab" % label, index >= 0):
        return
    button = bar.tabButton(index, QtWidgets.QTabBar.RightSide) or bar.tabButton(
        index, QtWidgets.QTabBar.LeftSide
    )
    if not h.check("%s's tab has an x" % label, button is not None):
        return
    wi.click(button)


def asked():
    return p2.dialog("Fission180CloseDialog")


# -- the steps, once per case ------------------------------------------------------------------
def case(tag, text_panel=False, in_front=False):
    def new_design():
        Gui.activateWorkbench("Fission180Workbench")
        if "observer" not in s:
            s["observer"] = _Commits()
            App.addDocumentObserver(s["observer"])
        s["doc"] = App.newDocument("Close" + tag).Name
        h.fit()
        h.ribbon("Create Sketch")

    def pick_xy():
        pl.click_square("XY_Plane")

    pick_xy.done = lambda: h.in_sketch() is not None and session() is not None
    pick_xy.done_what = "the sketch to open in Fusion's sketch mode"

    def line_tool():
        h.press("l")

    def line_start():
        si.click(V(0, 0, 0))

    def line_end():
        si.click(V(30, 0, 0))

    line_end.done = lambda: lines() == 1
    line_end.done_what = "the line drawn"

    def line_stop():
        h.press(QtCore.Qt.Key_Escape)

    line_stop.done = lambda: not si.drawing()
    line_stop.done_what = "the Line tool to stop"

    def open_text():
        ti.open_text_tool()

    open_text.done = lambda: ti.dialog() is not None
    open_text.done_what = "the Text panel"

    def second_design():
        s["front"] = App.newDocument("InFront").Name
        h.fit()

    second_design.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == s["front"]
    second_design.done_what = "the second design in front"

    def close_tab():
        h.check("%s: the sketch is open before the close" % tag, s["doc"] in App.listDocuments())
        s["commits"] = []
        tab_x(s["doc"])

    close_tab.done = lambda: asked() is not None
    close_tab.done_what = "Fission 180's question (the design has changes)"

    def dont_save():
        wi.click(p2.child(asked(), "Fission180CloseDiscard"))

    dont_save.done = lambda: s["doc"] not in App.listDocuments()
    dont_save.done_what = "the design to close"

    def closed():
        h.check("%s: the design is closed" % tag, s["doc"] not in App.listDocuments(), App.listDocuments())
        if not in_front:
            # (FreeCAD recomputes only the design in front as it leaves a sketch: a design
            # closed in the back has no such step)
            h.check(
                "%s: FreeCAD committed the sketch's recompute while closing (the case that warned)"
                % tag,
                s["doc"] in s["commits"],
                s["commits"],
            )
        left = left_over()
        h.check("%s: the sketch session ended with it, nothing of it left" % tag, not left, left)
        h.check("%s: no command left open" % tag, not Gui.Control.activeDialog())
        if in_front:
            h.check(
                "%s: the design in front is still open and in front" % tag,
                App.ActiveDocument is not None and App.ActiveDocument.Name == s["front"],
                App.ActiveDocument and App.ActiveDocument.Name,
            )
        h.shot("closed-" + tag)

    steps = [new_design, pick_xy, line_tool, line_start, line_end, line_stop]
    if text_panel:
        steps.append(open_text)
    if in_front:
        steps.append(second_design)
    steps += [close_tab, dont_save, closed]
    for step in steps:
        step.__name__ = "%s_%s" % (tag, step.__name__)
    return steps


def close_all():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    App.removeDocumentObserver(s.pop("observer"))


h.run(
    "sketch_close_design",
    case("A") + case("B", text_panel=True) + case("C", in_front=True) + [close_all],
    paced_by="state",
)
