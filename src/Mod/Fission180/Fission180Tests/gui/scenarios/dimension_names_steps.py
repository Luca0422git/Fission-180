# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every model parameter has a d-name, renamed in Change Parameters; a Trim that would take a
used dimension away is refused; a sketch only looked at, opened by FreeCAD's own command,
leaves the design saved; closing it asks nothing. With real input (model_names.py,
parameters_ui.ParametersDialog, sketch_mode.SketchSession._taken_away, sketch_ui.still_saved).

A design saved before names were kept is opened: a sketch with a 40 x 30 rectangle (its width
and height d5, d6 as it showed them), an Extrude of it 10 deep, and a sketch "Cuts" with a
line 40 long (its length d1) crossed by a short line.

A  Opened: not marked as changed; the Extrude got d7 (distance) and d8 (taper).
B  MODIFY > Change Parameters: the Extrude's row says Distance in Parameter and d7 in Name.
   + User Parameter Twice = d7 * 2 (20 mm), Uses = d1 * 2 (80 mm), Old_Way = Extrude.Length
   + 1 (11 mm: FreeCAD's way still works). d7 typed over: Depth; Twice reads Depth * 2,
   Old_Way Depth + 1 mm. d5 typed over Depth: refused in red (another parameter's name). OK.
C  Saved. Cuts opened, Trim (T) on the line's end past the short line: FreeCAD's trim takes
   the length d1 away, which Uses needs: undone at once, the words say what uses it; the
   line is whole. Finish Sketch.
D  Saved. The rectangle's sketch opened from the browser and finished: the design is not
   marked as changed. (Opened by FreeCAD's own Edit Sketch command and closed by FreeCAD it
   still is: the steps d_freecad_* are left out until the design can be noted before that
   command without a view observer, which broke Chamfer and Fillet picking.)
E  The design's tab closed (Automatic version on close off, so a changed design would be
   asked about): no question to save, nothing written, the design is closed.
F  Opened again: Depth, Twice = Depth * 2, Uses = 80 mm, the line whole.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = st.s
NAME = "StepNames"


def doc():
    return App.getDocument(NAME) if NAME in App.listDocuments() else None


def gdoc():
    return Gui.getDocument(NAME)


def obj(name):
    d = doc()
    return d.getObject(name) if d is not None else None


def setup():
    """The design as one saved before names were kept: made by a script, saved, closed."""
    import Part
    import Sketcher

    from fission180 import model_names

    Gui.activateWorkbench("Fission180Workbench")
    model_names.HOLD.add(NAME)  # (saved as an older version saved it: no names kept)
    d = App.newDocument(NAME)
    body = d.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(d.getObject("XY_Plane"), "")]
    sk.MapMode = "FlatFace"
    pts = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % 4]))
    sk.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    pad = body.newObject("PartDesign::Pad", "Extrude")
    pad.Profile = sk
    pad.Length = 10
    cuts = body.newObject("Sketcher::SketchObject", "Cuts")
    cuts.AttachmentSupport = [(d.getObject("XY_Plane"), "")]
    cuts.MapMode = "FlatFace"
    cuts.addGeometry(Part.LineSegment(V(0, -20, 0), V(40, -20, 0)))
    cuts.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    cuts.addGeometry(Part.LineSegment(V(30, -30, 0), V(30, -10, 0)))
    d.recompute()
    sk.Visibility = False
    for o in (sk, pad, cuts):  # (an older design: no names kept)
        if "Fission180DimensionNames" in o.PropertiesList:
            o.removeProperty("Fission180DimensionNames")
    # (named as the design: opened again, it has the same name)
    s["path"] = os.path.join(tempfile.mkdtemp(prefix="f180-stepnames-"), "%s.FCStd" % NAME)
    d.saveAs(s["path"])
    App.closeDocument(d.Name)
    model_names.HOLD.discard(NAME)


def open_saved():
    App.openDocument(s["path"])
    h.fit()


open_saved.done = lambda: doc() is not None and obj("Extrude") is not None
open_saved.done_what = "the saved design is open"


# == A ============================================================================================
def a_check():
    from fission180 import model_names, sketch_dimension_names

    h.check("A opened: not marked as changed", not gdoc().Modified)
    h.check(
        "A the Extrude got d7 and d8",
        model_names.stored(obj("Extrude")) == {"Length": "d7", "TaperAngle": "d8"},
        model_names.stored(obj("Extrude")),
    )
    h.check(
        "A the sketches keep the names they showed",
        sorted(sketch_dimension_names.names(obj("Sketch")).values()) == ["d5", "d6"]
        and list(sketch_dimension_names.names(obj("Cuts")).values()) == ["d1"],
        (sketch_dimension_names.names(obj("Sketch")), sketch_dimension_names.names(obj("Cuts"))),
    )


# == B ============================================================================================
def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def adder():
    d = dialog()
    a = d.adder if d is not None else None
    try:
        return a if a is not None and a.isVisible() else None
    except RuntimeError:
        return None


def user(name):
    from fission180 import parameters

    rows = [r for r in parameters.user_rows(doc()) if r["name"] == name]
    return rows[0] if rows else {}


def model_item(object_name, path):
    d = dialog()
    for i in range(d.model.topLevelItemCount()):
        top = d.model.topLevelItem(i)
        top.setExpanded(True)
        for j in range(top.childCount()):
            row = top.child(j).data(0, QtCore.Qt.UserRole)
            if row and row["object"] == object_name and row["path"] == path:
                return top.child(j)
    return None


def edit_cell(item, column, text):
    """Double-click a cell of the model list, type over it, Enter (as a person does)."""
    d = dialog()
    d.model.scrollToItem(item)
    rect = d.model.visualItemRect(item)
    x = d.model.header().sectionPosition(column) + 10
    d.window().activateWindow()
    QtWidgets.QApplication.processEvents()
    w.double_click(d.model.viewport(), QtCore.QPoint(x, rect.center().y()))
    editors = [e for e in d.model.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not h.check("an editor in the cell", bool(editors)):
        return
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editors[0], text)
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)
    QtWidgets.QApplication.processEvents()


def b_open():
    si.menu_item("MODIFY", "Change Parameters")


b_open.done = lambda: dialog() is not None
b_open.done_what = "Change Parameters open"


def b_columns():
    item = model_item("Extrude", "Length")
    texts = (item.text(0), item.text(1)) if item is not None else None
    h.check(
        "B the Extrude's distance: Parameter Distance, Name d7", texts == ("Distance", "d7"), texts
    )
    item = model_item("Sketch", ".Constraints[5]")
    texts = (item.text(0), item.text(1)) if item is not None else None
    h.check(
        "B the sketch's height: Vertical Dimension, d6",
        texts == ("Vertical Dimension", "d6"),
        texts,
    )


def add_box():
    w.click(dialog().add_button)


add_box.done = lambda: adder() is not None
add_box.done_what = "the Add User Parameter box open"


def typed_add(name, expression):
    def step():
        a = adder()
        si.type_into(a.name, name, enter=False)
        si.type_into(a.expression, expression, enter=False)
        w.click(a.buttons.button(QtWidgets.QDialogButtonBox.Ok))

    step.__name__ = "add_%s" % name
    step.done = lambda: adder() is None and bool(user(name))
    step.done_what = "%s added" % name
    return step


def b_added():
    h.check(
        "B Twice = d7 * 2: 20 mm", abs(user("Twice").get("value", 0) - 20) < 1e-9, user("Twice")
    )
    h.check("B Uses = d1 * 2: 80 mm", abs(user("Uses").get("value", 0) - 80) < 1e-9, user("Uses"))
    h.check(
        "B Old_Way = Extrude.Length + 1 (FreeCAD's way): 11 mm, shown with d7",
        abs(user("Old_Way").get("value", 0) - 11) < 1e-9
        and user("Old_Way").get("expression") == "d7 + 1 mm",
        user("Old_Way"),
    )


def b_rename():
    edit_cell(model_item("Extrude", "Length"), 1, "Depth")


def _named(object_name, path, name):
    from fission180 import parameters

    rows = parameters.model_parameters(doc())
    return any(r["object"] == object_name and r["path"] == path and r["name"] == name for r in rows)


b_rename.done = lambda: _named("Extrude", "Length", "Depth")
b_rename.done_what = "the Extrude's distance renamed Depth"


def _user_cell(name):
    d = dialog()
    for r in range(d.user.rowCount()):
        first = d.user.item(r, 0)
        if first is not None and first.data(QtCore.Qt.UserRole) == name:
            cell = d.user.item(r, 2)
            return cell.text() if cell is not None else None
    return None


def b_renamed():
    h.check(
        "B Twice's formula reads Depth * 2", _user_cell("Twice") == "Depth * 2", _user_cell("Twice")
    )
    h.check(
        "B Old_Way's reads Depth + 1 mm",
        _user_cell("Old_Way") == "Depth + 1 mm",
        _user_cell("Old_Way"),
    )
    h.check("B the Name cell says Depth", model_item("Extrude", "Length").text(1) == "Depth")
    h.check("B no complaint", dialog().message.text() == "", dialog().message.text())


b_renamed.done = lambda: _user_cell("Twice") == "Depth * 2"
b_renamed.done_what = "the dialog shows the new name"


def b_taken():
    edit_cell(model_item("Extrude", "Length"), 1, "d5")


b_taken.done = lambda: "another model parameter" in dialog().message.text()
b_taken.done_what = "the taken name refused in red"


def b_taken_check():
    h.check("B d5 refused: still Depth", _named("Extrude", "Length", "Depth"))


def b_ok():
    d = dialog()
    buttons = d.findChildren(QtWidgets.QPushButton)
    w.click([b for b in buttons if b.text().replace("&", "") == "OK"][0])


b_ok.done = lambda: dialog() is None
b_ok.done_what = "Change Parameters closed"


# == C ============================================================================================
def save():
    Gui.runCommand("Std_Save")


save.done = lambda: not gdoc().Modified
save.done_what = "the design saved"


def c_edit():
    si.browser_double_click("Cuts")


c_edit.done = lambda: h.in_sketch() is not None and h.in_sketch().Name == "Cuts"
c_edit.done_what = "Cuts open"


def c_trim():
    s["sk"] = obj("Cuts")
    s["count"] = len(obj("Cuts").Constraints)
    Gui.Selection.clearSelection()
    h.press("t")


c_trim.done = lambda: st.tool_title() == "Trim"
c_trim.done_what = "Trim running"


def _refused():
    import fission180

    return [m for m in fission180.RECENT if "d1 is used by: the parameter Uses" in m]


def c_click():
    st.click(V(35, -20, 0))


c_click.done = lambda: bool(_refused())
c_click.done_what = "the trim refused"


def c_check():
    line = obj("Cuts").Geometry[0]
    h.check(
        "C the line is whole again (40 long)",
        abs(line.EndPoint.x - 40) < 1e-6 and abs(line.StartPoint.x) < 1e-6,
        (line.StartPoint, line.EndPoint),
    )
    h.check(
        "C ...its length d1 is back",
        len(obj("Cuts").Constraints) == s["count"]
        and any(c.Type == "DistanceX" for c in obj("Cuts").Constraints),
        [c.Type for c in obj("Cuts").Constraints],
    )
    h.check("C Uses is still 80 mm", abs(user("Uses").get("value", 0) - 80) < 1e-9, user("Uses"))
    h.check("C the words say what uses it", bool(_refused()), _refused())


def finish():
    st.esc()
    h.ribbon("Finish Sketch")


def _put_away(name):
    from fission180 import sketch_mode, sketch_ui

    return (
        h.in_sketch() is None
        and sketch_mode.current() is None
        and (NAME, name) not in sketch_ui._SHOWN_BEFORE
        and not sketch_ui._SAVED_AT_OPEN
    )


finish.done = lambda: _put_away("Cuts")
finish.done_what = "the sketch closed and put away"


# == D ============================================================================================
def d_edit():
    si.browser_double_click("Sketch")


d_edit.done = lambda: h.in_sketch() is not None and h.in_sketch().Name == "Sketch"
d_edit.done_what = "the sketch open"


def d_finish():
    h.ribbon("Finish Sketch")


d_finish.done = lambda: _put_away("Sketch")
d_finish.done_what = "the sketch closed and put away"


def d_looked():
    h.check("D opened from the browser, only looked at: not changed", not gdoc().Modified)


def d_freecad_edit():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(NAME, "Sketch")
    Gui.runCommand("Sketcher_EditSketch")


d_freecad_edit.done = lambda: h.in_sketch() is not None and h.in_sketch().Name == "Sketch"
d_freecad_edit.done_what = "the sketch open by FreeCAD's Edit Sketch"


def d_freecad_close():
    gdoc().resetEdit()


d_freecad_close.done = lambda: _put_away("Sketch")
d_freecad_close.done_what = "the sketch closed by FreeCAD and put away"


def d_freecad_looked():
    h.check("D opened by FreeCAD's command, only looked at: not changed", not gdoc().Modified)


# == E ============================================================================================
def close_dialog():
    return p2.dialog("Fission180CloseDialog")


def e_close():
    # (Automatic version on close off: a changed design is asked about, not saved quietly)
    App.ParamGet(p2.PREFS).SetBool("VersionOnClose", False)
    s["mtime"] = os.path.getmtime(s["path"])
    p2.close_tab(doc())


e_close.done = lambda: doc() is None or close_dialog() is not None
e_close.done_what = "the design closed, or a question asked"


def e_check():
    asked = close_dialog()
    h.check("E closed without a question to save", asked is None)
    if asked is not None:
        w.click(p2.child(asked, "Fission180CloseDiscard"))
    h.check("E ...and nothing written", os.path.getmtime(s["path"]) == s["mtime"])
    App.ParamGet(p2.PREFS).SetBool("VersionOnClose", True)


e_check.done = lambda: doc() is None
e_check.done_what = "the design closed"


# == F ============================================================================================
def f_open():
    App.openDocument(s["path"])


f_open.done = lambda: doc() is not None and obj("Extrude") is not None
f_open.done_what = "the design open again"


def f_check():
    from fission180 import parameters

    doc().recompute()
    rows = parameters.model_parameters(doc())
    names = [r["name"] for r in rows if r["object"] == "Extrude" and r["path"] == "Length"]
    h.check("F the Extrude's distance is still Depth", names == ["Depth"], names)
    h.check("F Twice = Depth * 2", user("Twice").get("expression") == "Depth * 2", user("Twice"))
    h.check("F Uses = 80 mm", abs(user("Uses").get("value", 0) - 80) < 1e-9, user("Uses"))
    line = obj("Cuts").Geometry[0]
    h.check("F the line whole", abs(line.EndPoint.x - 40) < 1e-6, line.EndPoint)
    h.check("F opened: not changed", not gdoc().Modified)


h.run(
    "dimension_names_steps",
    [
        setup,
        open_saved,
        a_check,
        b_open,
        b_columns,
        add_box,
        typed_add("Twice", "d7 * 2"),
        add_box,
        typed_add("Uses", "d1 * 2"),
        add_box,
        typed_add("Old_Way", "Extrude.Length + 1"),
        b_added,
        b_rename,
        b_renamed,
        b_taken,
        b_taken_check,
        b_ok,
        save,
        c_edit,
        c_trim,
        c_click,
        c_check,
        finish,
        save,
        d_edit,
        d_finish,
        d_looked,
        e_close,
        e_check,
        f_open,
        f_check,
    ],
    paced_by="state",
)
