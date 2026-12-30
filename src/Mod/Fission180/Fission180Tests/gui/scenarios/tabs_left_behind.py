# SPDX-License-Identifier: LGPL-2.1-or-later
"""Another tab comes to the front while a command or a sketch is open (hunt of 2026-12-22,
hunt-reports/app-shell.md; fission180/behind.py). The X server's own mouse and keyboard.

A  Extrude open, a click on the Home tab: the dialog is not over Home. 7, Enter and Esc on Home do
   nothing to it (7 went into its box and brought the design back, Esc cancelled it). Its tab
   clicked: the dialog is back, its value as it was.
B  Extrude open with its profile and 12, a click on another design's tab: no dialog stands over
   that design, 7 and Esc there do nothing to it; its tab again: it is back. E in the other
   design: the first extrude is made (as when another command starts in one design), in its own
   design.
C  A sketch open in the first design, the other tab in front: no Sketch Palette, no SKETCH tab, E
   there works on that design and closes the sketch; Cancel there leaves the first design as it
   was, its sketch showing. Its tab in between: palette and SKETCH tab back, the sketch still open.
D  Home in front, the x of the other design's tab: Home stays in front (it went to the last design). The
   title loses its * while the x is pressed: the click counts all the same (the tabs were made anew then).
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as xi

V = App.Vector
s = {}


def dialog():
    from fission180 import taskui

    panel = taskui.current()
    return type(panel).__name__ if panel is not None else ""


def panel_shows():
    from fission180 import shell

    return shell._right_overlay().isVisible() and Gui.Control.activeDialog()


def tab():
    bar = h.document_tabs()
    return bar.tabText(bar.currentIndex()).rstrip("*")


def to_tab(label):
    def step():
        bl.click_tab(label)

    step.__name__ = "to_%s" % label.lower()
    step.done = lambda: tab() == label
    step.done_what = "the tab %s in front" % label
    return step


def sketch_tab():
    from fission180 import shell

    return shell.ribbon().tab_buttons["sketch"].isVisible()


def setup():
    from fission180 import home_ui

    h.check("X input is available", xi.available())
    home_ui.show()
    s["other"] = home_ui.new_design()
    s["doc"] = home_ui.new_design()
    s["other"].Label, s["doc"].Label = "Other", "Plate"
    import Part
    import Sketcher  # noqa: F401

    body = [o for o in s["doc"].Objects if o.TypeId == "PartDesign::Body"][0]
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    points = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for a, b in zip(points, points[1:] + points[:1]):
        sketch.addGeometry(Part.LineSegment(a, b))
    s["doc"].recompute()
    s["doc"].clearUndos()
    h.fit()


def a_extrude():
    xi.tap("e")


a_extrude.done = lambda: dialog() == "ExtrudePanel" and panel_shows()
a_extrude.done_what = "Extrude's dialog"


def a_value():
    h.keyboard_text("12\t")
    s["value"] = _value()


def _value():
    from fission180 import taskui

    return round(float(taskui.current().distance.value()), 3)


def a_home():
    h.check("A Home in front: no dialog over it", not panel_shows())
    h.shot("home")
    for key in ("7", "enter", "escape"):
        xi.tap(key)
    h.check("A 7, Enter and Esc leave Home in front", tab() == "Home", tab())
    h.check("A ... and Extrude open behind it", dialog() == "ExtrudePanel", dialog())


def a_back():
    h.check("A its tab: the dialog is back", panel_shows() and dialog() == "ExtrudePanel", dialog())
    h.check("A ... with its value", _value() == s["value"] == 12.0, (s["value"], _value()))


def b_other():
    h.check("B another design in front: no dialog over it", not panel_shows())
    xi.tap("7")
    xi.tap("escape")
    h.check("B 7 and Esc leave it in front", tab() == "Other", tab())
    h.check("B ... and Extrude open in its design", dialog() == "ExtrudePanel", dialog())


def b_back():
    h.check("B its tab: the dialog is back", panel_shows() and dialog() == "ExtrudePanel", dialog())
    h.check("B ... with its value", _value() == 12.0, _value())


def b_extrude():
    xi.tap("e")


b_extrude.done = lambda: _dialog_in() == s["other"].Name and panel_shows()
b_extrude.done_what = "Extrude's dialog in the other design"


def _dialog_in():
    from fission180 import taskui

    panel = taskui.current()
    return panel.doc.Name if panel is not None else ""


def b_made():
    pads = [o for o in s["doc"].Objects if o.TypeId == "PartDesign::Pad"]
    h.check("B the first extrude was made, 12 mm", [round(o.Length.Value, 3) for o in pads] == [12.0], pads)
    h.check("B one step, there", len(s["doc"].UndoNames) == 1, s["doc"].UndoNames)
    h.check("B nothing came into the other design", s["other"].UndoCount == 0, s["other"].UndoNames)
    xi.tap("escape")


b_made.done = lambda: not Gui.Control.activeDialog()


def c_edit():
    from fission180 import taskui

    taskui.edit_object(s["doc"].Sketch)


c_edit.done = lambda: h.in_sketch() is not None and sketch_tab() and panel_shows()
c_edit.done_what = "the sketch open again"


def c_other():
    h.check("C no Sketch Palette over the other design", not panel_shows())
    h.check("C no SKETCH tab there", not sketch_tab())
    h.check("C the sketch is still open", Gui.getDocument(s["doc"].Name).getInEdit() is not None)
    h.shot("other-design")


def c_again():
    h.check("C back: the palette", panel_shows())
    h.check("C back: the SKETCH tab", sketch_tab())


def c_extrude():
    s["steps"] = s["doc"].UndoCount
    s["shown"] = s["doc"].Sketch.Visibility
    xi.tap("e")


c_extrude.done = lambda: dialog() == "ExtrudePanel" and panel_shows()
c_extrude.done_what = "Extrude's dialog in the other design"


def c_cancel():
    from fission180 import taskui

    h.check("C Extrude works on the design in front", taskui.current().doc.Name == s["other"].Name)
    h.check("C the first design's sketch is closed", Gui.getDocument(s["doc"].Name).getInEdit() is None)
    s["undos"] = list(s["doc"].UndoNames)
    s["eye"] = s["doc"].Sketch.Visibility
    xi.tap("escape")


c_cancel.done = lambda: not Gui.Control.activeDialog()


def c_kept():
    h.check("C Cancel there changes nothing here", list(s["doc"].UndoNames) == s["undos"], s["undos"])
    h.check("C ... the sketch's eye neither", s["doc"].Sketch.Visibility == s["eye"], s["eye"])
    h.check("C no step left open", not s["doc"].HasPendingTransaction)


def d_changed():
    from fission180 import versions_ui

    versions_ui.set_modified(s["other"], True)


d_changed.done = lambda: "Other*" in _titles()
d_changed.done_what = "the other design's tab with a *"


def _titles():
    bar = h.document_tabs()  # (in step with FreeCAD's own tabs)
    return [bar.tabText(i) for i in range(bar.count())]


def d_press():
    from fission180 import versions_ui

    bar = h.document_tabs()
    s["doc_count"] = len(App.listDocuments())
    button = bar.tabButton(_titles().index("Other*"), QtWidgets.QTabBar.RightSide)
    xi.move_to(button.mapTo(bar, button.rect().center()), bar)
    xi.button(True)
    versions_ui.set_modified(s["other"], False)  # (no question)


d_press.done = lambda: "Other" in _titles()
d_press.done_what = "the * gone while the x is pressed"


def d_close():
    xi.button(False)


d_close.done = lambda: len(App.listDocuments()) < s["doc_count"] and tab() == "Home"
d_close.done_what = "the other design closed, Home in front"


def d_closed():
    h.check("D Home is still in front", tab() == "Home", tab())


steps = [setup, a_extrude, a_value, to_tab("Home"), a_home, to_tab("Plate"), a_back]
steps += [to_tab("Other"), b_other, to_tab("Plate"), b_back]
steps += [to_tab("Other"), b_extrude, b_made, to_tab("Plate"), c_edit, to_tab("Other"), c_other]
steps += [to_tab("Plate"), c_again, to_tab("Other"), c_extrude, c_cancel, c_kept]
steps += [to_tab("Home"), d_changed, d_press, d_close, d_closed]
h.run("tabs_left_behind", steps, paced_by="state")
