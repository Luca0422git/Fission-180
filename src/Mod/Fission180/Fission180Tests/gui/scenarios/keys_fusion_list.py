# SPDX-License-Identifier: LGPL-2.1-or-later
"""The keys of Autodesk's "Fusion keyboard shortcuts reference" that did nothing, or something
else, with the X server's own keyboard (hunt of 2026-12-22, hunt-reports/app-shell.md).

A  Home in front, a design open behind it: E opens no dialog over Home, Ctrl+Z takes back
   nothing in the design nobody sees, F6 says that it works in a design; letters go into Home's
   search box while it has the keyboard, and Ctrl+N makes a new design from there too (FreeCAD
   drops every shortcut while a text box has the keyboard).
B  A new design has nothing selected (FreeCAD left its body selected: Delete took it away).
C  L, C and R in the design with no sketch open: Create Sketch asks for a plane; a click on one
   opens the sketch and the tool draws at once (Autodesk's blog: a sketch key pressed in the
   modeling environment starts a new sketch and brings up its command). Esc while it asks:
   nothing is left behind. T says it works inside a sketch.
D  V: the body of the selected face hides, V again: it shows; a selected sketch the same.
E  Ctrl++, Ctrl+= and Ctrl+-: closer and back, also right after a dialog's box had the keyboard.
F  J with one body says that a joint needs two. Shift+J: As-built Joint. Ctrl+] and Ctrl+[: down and up the workspace list, no way round.
G  Ctrl+Tab goes through all four tabs in their order (it went to and fro between the last two),
   Ctrl+Shift+Tab back; the design in front is the tab's.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import x_input as xi

V = App.Vector
s = {"told": []}


def dialog():
    from fission180 import taskui

    panel = taskui.current() if Gui.Control.activeDialog() else None
    return type(panel).__name__ if panel is not None else ""


def told(words):
    return any(words in text for text in s["told"])


def height():
    return Gui.ActiveDocument.ActiveView.getCameraNode().height.getValue()


def tab():
    bar = h.document_tabs()
    return bar.tabText(bar.currentIndex()).rstrip("*")


def setup():
    from fission180 import commands, home_ui

    h.check("X input is available", xi.available())
    s["tell"] = commands.tell

    def tell(text):
        s["told"].append(text)
        s["tell"](text)

    commands.tell = tell
    home_ui.show()


def b_new_design():
    from fission180 import home_ui

    s["doc"] = home_ui.new_design()


def b_nothing_selected():
    h.check("B a new design: nothing selected", not Gui.Selection.getSelection())
    xi.tap("delete")


def b_body_stays():
    bodies = [o for o in s["doc"].Objects if o.TypeId == "PartDesign::Body"]
    h.check("B Delete takes nothing from it", len(bodies) == 1, len(bodies))


def c_line():
    s["told"].clear()
    xi.tap("l")


c_line.done = lambda: dialog() == "SketchPicker"
c_line.done_what = "Create Sketch to ask for a plane"


def c_escape():
    xi.tap("escape")


c_escape.done = lambda: not dialog()


def c_nothing_left():
    sketches = [o for o in s["doc"].Objects if o.TypeId == "Sketcher::SketchObject"]
    h.check("C Esc: no sketch, not sketching", not sketches and h.in_sketch() is None)
    s["told"].clear()
    xi.tap("t")


def c_trim_says():
    h.check("C T says that it works inside a sketch", told("Trim works inside a sketch"), s["told"])
    xi.tap("r")


c_trim_says.done = lambda: dialog() == "SketchPicker"
c_trim_says.done_what = "Create Sketch to ask for a plane (R)"


def c_plane():
    pl.click_square("XY_Plane")


c_plane.done = lambda: h.in_sketch() is not None and _tool() != ""
c_plane.done_what = "the sketch to open with the rectangle tool"


def _tool():
    """The drawing tool running in the open sketch (FreeCAD's own ones hide the arrow)."""
    from fission180 import recent, sketch_mode

    if sketch_mode.current() is None:
        return ""
    return recent.last()[0] if recent.last() else ""


def c_first():
    h.check("C the tool is the rectangle", _tool() == "Sketcher_CreateRectangle", _tool())
    xi.click(h.screen_point(V(-20, -15, 0)))


def c_second():
    xi.click(h.screen_point(V(20, 15, 0)))


c_second.done = lambda: len(h.in_sketch().Geometry) == 4
c_second.done_what = "the rectangle"


def c_extrude():
    s["sketch"] = h.in_sketch()
    xi.tap("escape")
    xi.tap("escape")
    xi.tap("e")


c_extrude.done = lambda: dialog() == "ExtrudePanel"
c_extrude.done_what = "Extrude's dialog"


def c_size():
    h.keyboard_text("10\n")


c_size.done = lambda: not dialog() and h.solid_volume() > 11000
c_size.done_what = "the plate"


def c_circle_on_face():
    h.fit()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["doc"].Name, h.body().Name, _face(V(0, 0, 10)))
    xi.tap("c")


def _face(point):
    import Part

    for i, face in enumerate(h.body().Shape.Faces, 1):
        if face.distToShape(Part.Vertex(point))[0] < 1e-6:
            return "Face%d" % i


c_circle_on_face.done = lambda: h.in_sketch() is not None and _tool() == "Sketcher_CreateCircle"
c_circle_on_face.done_what = "a sketch on the selected face with the circle tool"


def c_circle():
    xi.click(h.screen_point(V(0, 0, 10)))
    xi.click(h.screen_point(V(5, 0, 10)))


c_circle.done = lambda: [g.TypeId for g in h.in_sketch().Geometry] == ["Part::GeomCircle"]
c_circle.done_what = "the circle"


def c_finish():
    xi.tap("escape")
    xi.tap("escape")
    Gui.runCommand("Fission180_FinishSketch")


c_finish.done = lambda: h.in_sketch() is None


def shown():
    from fission180 import body_visibility

    return body_visibility.body_shown(h.body())


def d_hide():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["doc"].Name, h.body().Name, "Face1")
    h.check("D the body shows", shown())
    xi.tap("v")


def d_show():
    h.check("D V: the selected face's body is hidden", not shown())
    xi.tap("v")


def d_sketch():
    h.check("D V again: it shows", shown())
    sketch = [o for o in s["doc"].Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    s["circle"], s["was"] = sketch, sketch.ViewObject.Visibility
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch)
    xi.tap("v")


def d_sketch_done():
    now = s["circle"].ViewObject.Visibility
    h.check("D a selected sketch: V turns its eye", now != s["was"], (s["was"], now))
    Gui.Selection.clearSelection()
    s["told"].clear()
    xi.tap("v")


def e_closer():
    h.check("D nothing selected: V says what to select", told("Select a body"), s["told"])
    s["height"] = height()
    xi.tap("plus", ("ctrl", "shift"))


def e_equal():
    h.check("E Ctrl++ comes closer", height() < s["height"] - 1e-6, (s["height"], height()))
    s["closer"] = height()
    xi.tap("equal", ("ctrl",))


def e_back():
    h.check("E Ctrl+= too", height() < s["closer"] - 1e-6, (s["closer"], height()))
    xi.tap("minus", ("ctrl",))
    xi.tap("minus", ("ctrl",))


def e_dialog():
    h.check("E Ctrl+- goes back", abs(height() - s["height"]) < 1e-3, (s["height"], height()))
    xi.tap("e")


e_dialog.done = lambda: dialog() == "ExtrudePanel"


def e_leave():
    h.keyboard_text("7\t")  # (its box has the keyboard)
    xi.tap("escape")


e_leave.done = lambda: not dialog()


def e_after_dialog():
    s["height"] = height()
    xi.tap("equal", ("ctrl",))


def f_one_body():
    h.check("E Ctrl+= after the dialog too", height() < s["height"] - 1e-6, height())
    s["told"].clear()
    xi.tap("j")


def f_joint():
    h.check("F J with one body says what it needs", told("Needs two bodies"), s["told"])
    s["doc"].addObject("PartDesign::Body", "Body").addObject(
        s["doc"].addObject("PartDesign::AdditiveBox", "Box")
    )
    s["doc"].recompute()
    xi.tap("j", ("shift",))


f_joint.done = lambda: dialog() == "AsBuiltPanel"
f_joint.done_what = "As-built Joint's dialog (Shift+J)"


def f_close():
    xi.tap("escape")


f_close.done = lambda: not dialog()


def _workspace():
    from fission180 import workspace_switch

    return workspace_switch.current()


def _after_design():
    """The workspace below Design in the list: a greyed one is passed by."""
    from fission180 import ribbon_ui

    return "render" if ribbon_ui.refused("generative") else "generative"


def f_up_at_the_top():
    xi.tap("bracketleft", ("ctrl",))


def f_down():
    h.check("F Ctrl+[ in Design stays there", _workspace() == "design", _workspace())
    xi.tap("bracketright", ("ctrl",))


f_down.done = lambda: _workspace() == _after_design()
f_down.done_what = "the next workspace in the list that is not grey (Ctrl+])"


def f_down_again():
    if _workspace() == "render":
        return
    xi.tap("bracketright", ("ctrl",))


f_down_again.done = lambda: _workspace() == "render"
f_down_again.done_what = "the Render workspace (Ctrl+] again)"


def f_up():
    xi.tap("bracketleft", ("ctrl",))


f_up.done = lambda: _workspace() == ("generative" if _after_design() == "generative" else "design")
f_up.done_what = "the one above it that is not grey (Ctrl+[)"


def f_up_again():
    if _workspace() == "design":
        return
    xi.tap("bracketleft", ("ctrl",))


f_up_again.done = lambda: _workspace() == "design"
f_up_again.done_what = "Design again (Ctrl+[)"


def g_more():
    from fission180 import home_ui

    s["names"] = ["Home", s["doc"].Label]
    for _i in range(2):
        s["names"].append(home_ui.new_design().Label)


def g_round():
    s["seen"] = []
    for _i in range(4):
        xi.tap("tab", ("ctrl",))
        s["seen"].append(tab())
    h.check("G Ctrl+Tab goes through every tab in order", s["seen"] == s["names"], s["seen"])
    xi.tap("tab", ("ctrl", "shift"))
    h.check("G Ctrl+Shift+Tab goes back", tab() == s["names"][2], tab())
    h.check("G its design is in front", App.ActiveDocument.Label == s["names"][2])


def a_home():
    from fission180 import home_ui

    s["steps"] = App.ActiveDocument.UndoCount
    s["behind"] = s["doc"]
    App.setActiveDocument(s["doc"].Name)
    home_ui.show()


a_home.done = lambda: tab() == "Home"


def a_letters():
    box = home_ui_search()
    box.setFocus()
    xi.tap("e")
    xi.tap("l")
    h.check("A letters typed into Home's search box", box.text() == "el", box.text())
    box.clear()
    box.clearFocus()
    s["undo"] = s["doc"].UndoCount
    s["told"].clear()
    xi.tap("e")


def home_ui_search():
    from fission180 import home_ui

    return home_ui.view().findChild(QtWidgets.QLineEdit, "Fission180HomeSearch")


def a_no_dialog():
    h.check("A E on Home opens no dialog", not Gui.Control.activeDialog(), dialog())
    h.check("A it says why", told("Extrude works in a design"), s["told"])
    xi.tap("z", ("ctrl",))
    xi.tap("f6")


def a_nothing_undone():
    h.check("A Ctrl+Z on Home undoes nothing", s["doc"].UndoCount == s["undo"], s["doc"].UndoCount)
    h.check("A it says so", told("Undo works in a design") and told("Fit works"), s["told"])
    h.shot("home")


def a_new_from_box():
    box = home_ui_search()
    box.setFocus()
    xi.tap("n", ("ctrl",))


a_new_from_box.done = lambda: tab() == "Untitled3"
a_new_from_box.done_what = "a new design (Ctrl+N with the keyboard in Home's search box)"


def end():
    from fission180 import commands

    commands.tell = s["tell"]


steps = [setup, b_new_design, b_nothing_selected, b_body_stays]
steps += [c_line, c_escape, c_nothing_left, c_trim_says, c_plane, c_first, c_second, c_extrude]
steps += [c_size, c_circle_on_face, c_circle, c_finish]
steps += [d_hide, d_show, d_sketch, d_sketch_done, e_closer, e_equal, e_back, e_dialog, e_leave]
steps += [e_after_dialog, f_one_body, f_joint, f_close, f_up_at_the_top, f_down, f_down_again]
steps += [f_up, f_up_again, g_more, g_round]
steps += [a_home, a_letters, a_no_dialog, a_nothing_undone, a_new_from_box, end]
h.run("keys_fusion_list", steps, paced_by="state")
