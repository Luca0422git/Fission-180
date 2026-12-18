# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch dimensions named in formulas (Fusion's d6 * 2) and a sketch only looked at, with
real input (fission180/sketch_dimension_names.py, parameters.dimension_entries,
parameters_core.with_dimensions).

A design saved before (a sketch with a 40 x 30 rectangle, its width d5 and height d6, and an
Extrude of it, 10 deep) is opened.

A  The sketch opened for editing from the browser and finished without a change: the design
   is not marked as changed (FreeCAD counted opening a sketch as a change, and keeping the
   dimensions' names did too: closing asked to save).
B  MODIFY > Change Parameters: + User Parameter Area_Side = d6 * 2: 60 mm. The Extrude's
   Distance typed d6 / 3 in the model parameters: the Extrude is 10 deep, listed as d6 / 3.
   OK. The height set to 36 in the sketch: the Extrude follows (12), Area_Side too (72).
C  The sketch opened, the height dimension (d6) picked and Del: refused, it stays, the words
   say what uses it. Finish Sketch.
D  A second sketch as an older design has it (made by a script, no names kept, saved and
   opened: its dimensions keep d5 and d6 too): Change Parameters lists "d6 (Sketch 1)" and
   "d6 (Sketch 2)"; a user parameter typed bare d6 + 1 is refused in red with the choices;
   d6 (Sketch 2) + 1 is taken (31 mm).
E  Saved, closed and opened: the formulas still read d6 (Sketch 1) / 3 and the Extrude is 12.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}


def doc():
    return App.ActiveDocument


def gdoc():
    return Gui.getDocument(doc().Name)


def sketch():
    return doc().getObject("Sketch")


def pad():
    return doc().getObject("Extrude")


def _rect(body, name, x0, d):
    import Part
    import Sketcher

    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(d.getObject("XY_Plane"), "")]
    sk.MapMode = "FlatFace"
    pts = [V(x0, 0, 0), V(x0 + 40, 0, 0), V(x0 + 40, 30, 0), V(x0, 30, 0)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % 4]))
    sk.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    return sk


def setup():
    """The design as one saved before: made by a script, saved, closed."""
    from fission180 import model_names

    Gui.activateWorkbench("Fission180Workbench")
    model_names.HOLD.add("DimensionNames")  # (saved as an older version saved it: none kept)
    d = App.newDocument("DimensionNames")
    body = d.addObject("PartDesign::Body", "Body")
    sk = _rect(body, "Sketch", 0, d)
    p = body.newObject("PartDesign::Pad", "Extrude")
    p.Profile = sk
    p.Length = 10
    d.recompute()
    sk.Visibility = False
    path = os.path.join(tempfile.mkdtemp(prefix="f180-dimformula-"), "before.FCStd")
    s["path"] = path
    d.saveAs(path)
    App.closeDocument(d.Name)
    model_names.HOLD.discard("DimensionNames")


def open_saved():
    App.openDocument(s["path"])
    h.fit()


open_saved.done = lambda: App.ActiveDocument is not None and pad() is not None
open_saved.done_what = "the saved design is open"


# == A ============================================================================================
def a_unchanged():
    h.check("A just opened: not changed", not gdoc().Modified, gdoc().Modified)


def a_edit():
    si.browser_double_click("Sketch")


a_edit.done = lambda: h.in_sketch() is not None
a_edit.done_what = "the sketch open"


def a_finish():
    h.ribbon("Finish Sketch")


def _finished():
    """The sketch closed and Fission 180's work after Finish Sketch done (sketch_mode.
    _show_finished asks sketch_ui.shown_before_edit, which forgets the sketch)."""
    from fission180 import sketch_mode, sketch_ui

    return (
        h.in_sketch() is None
        and sketch_mode.current() is None
        and (doc().Name, "Sketch") not in sketch_ui._SHOWN_BEFORE
    )


a_finish.done = _finished
a_finish.done_what = "the sketch closed and put away"


def a_check():
    from fission180 import sketch_dimension_names

    h.check(
        "A the names were kept",
        sorted((sketch_dimension_names._stored(sketch()) or {}).values()) == ["d5", "d6"],
        sketch_dimension_names._stored(sketch()),
    )
    h.check("A only looked at: the design is not marked as changed", not gdoc().Modified)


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


def user_value(name):
    from fission180 import parameters

    rows = [r for r in parameters.user_rows(doc()) if r["name"] == name]
    return rows[0]["value"] if rows else None


def b_open():
    si.menu_item("MODIFY", "Change Parameters")


b_open.done = lambda: dialog() is not None
b_open.done_what = "Change Parameters open"


def add_box():
    w.click(dialog().add_button)


add_box.done = lambda: adder() is not None
add_box.done_what = "the Add User Parameter box open"


def typed_add(name, expression, ok):
    def step():
        a = adder()
        si.type_into(a.name, name, enter=False)
        si.type_into(a.expression, expression, enter=False)
        w.click(a.buttons.button(QtWidgets.QDialogButtonBox.Ok))

    step.__name__ = "add_%s" % name
    if ok:
        step.done = lambda: adder() is None
        step.done_what = "the Add box closed"
    return step


def b_area_check():
    h.check("B Area_Side = d6 * 2: 60 mm", abs((user_value("Area_Side") or 0) - 60) < 1e-9)


def b_distance():
    d = dialog()
    item = None
    for i in range(d.model.topLevelItemCount()):
        top = d.model.topLevelItem(i)
        for j in range(top.childCount()):
            row = top.child(j).data(0, QtCore.Qt.UserRole)
            if row and row["object"] == "Extrude" and row["path"] == "Length":
                item = top.child(j)
    h.check("B the Extrude's Distance is listed", item is not None)
    if item is None:
        return
    d.model.scrollToItem(item)
    rect = d.model.visualItemRect(item)
    x = d.model.header().sectionPosition(2) + 10
    d.window().activateWindow()
    QtWidgets.QApplication.processEvents()
    w.double_click(d.model.viewport(), QtCore.QPoint(x, rect.center().y()))
    editors = [e for e in d.model.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    h.check("B an editor in the Expression cell", bool(editors))
    if editors:
        from PySide6 import QtTest

        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(editors[0], "d6 / 3")
        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)
        QtWidgets.QApplication.processEvents()


b_distance.done = lambda: pad().ExpressionEngine != []
b_distance.done_what = "the Extrude's Distance bound to d6 / 3"


def b_distance_check():
    from fission180 import parameters

    h.check("B the Extrude is 10 deep", abs(pad().Length.Value - 10) < 1e-9, pad().Length)
    rows = [r for r in parameters.model_parameters(doc()) if r["object"] == "Extrude"]
    shown = [r["expression"] for r in rows if r["path"] == "Length"]
    h.check("B ...listed as d6 / 3", shown == ["d6 / 3"], shown)


def b_ok():
    d = dialog()
    buttons = d.findChildren(QtWidgets.QPushButton)
    w.click([b for b in buttons if b.text().replace("&", "") == "OK"][0])


b_ok.done = lambda: dialog() is None
b_ok.done_what = "Change Parameters closed"


def b_taller():
    doc().openTransaction("Height")
    sketch().setDatum(5, App.Units.Quantity("36 mm"))
    doc().commitTransaction()
    doc().recompute()


def b_taller_check():
    h.check("B the height 36: the Extrude 12", abs(pad().Length.Value - 12) < 1e-9, pad().Length)
    h.check("B ...Area_Side 72", abs((user_value("Area_Side") or 0) - 72) < 1e-9)


# == C ============================================================================================
def c_edit():
    si.browser_double_click("Sketch")


c_edit.done = lambda: h.in_sketch() is not None
c_edit.done_what = "the sketch open"


def c_delete():
    s["count"] = len(sketch().Constraints)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc().Name, sketch().Name, "Constraint6")  # the height, d6
    h.press(QtCore.Qt.Key_Delete)


def c_check():
    h.check("C d6 used by formulas: not deleted", len(sketch().Constraints) == s["count"])
    import fission180

    said = [m for m in fission180.RECENT if "d6 is used by" in m and "Extrude" in m]
    h.check("C ...said what uses it (next to the pointer)", bool(said), fission180.RECENT[-3:])


def c_finish():
    h.ribbon("Finish Sketch")


c_finish.done = lambda: h.in_sketch() is None
c_finish.done_what = "the sketch closed"


# == D ============================================================================================
def d_second():
    """A second sketch as an older design has it (no names kept): made by a script, saved,
    and the design opened again (a sketch made now gets the design's next numbers)."""
    from fission180 import model_names, sketch_dimension_names

    body = doc().getObject("Body")
    second = _rect(body, "Sketch001", 100, doc())
    doc().recompute()
    second.Visibility = False
    if sketch_dimension_names.PROP in second.PropertiesList:
        second.removeProperty(sketch_dimension_names.PROP)
    name = doc().Name
    model_names.HOLD.add(name)  # (saved as an older version saved it: none kept)
    doc().save()
    App.closeDocument(name)
    model_names.HOLD.discard(name)
    App.openDocument(s["path"])


d_second.done = lambda: App.ActiveDocument is not None and pad() is not None
d_second.done_what = "the design open again"

d_open = b_open


def d_listed():
    from fission180 import parameters

    labels = [
        r["label"] for r in parameters.model_parameters(doc()) if r["object"].startswith("Sketch")
    ]
    h.check(
        "D the shared names shown with their sketch",
        "d6 (Sketch 1)" in labels and "d6 (Sketch 2)" in labels,
        labels,
    )


def d_refused():
    a = adder()
    text = a.message.text() if a is not None else ""
    h.check("D bare d6 + 1: the box stays open", a is not None)
    h.check("D ...and says which to type", "d6 (Sketch 1) or d6 (Sketch 2)" in text, text)
    a.expression.clear()


def d_taken():
    h.check("D d6 (Sketch 2) + 1: 31 mm", abs((user_value("Side_Two") or 0) - 31) < 1e-9)


def d_ok():
    b_ok()


d_ok.done = lambda: dialog() is None
d_ok.done_what = "Change Parameters closed"


# == E ============================================================================================
def e_save():
    doc().save()
    App.closeDocument(doc().Name)


def e_reopen():
    App.openDocument(s["path"])


e_reopen.done = lambda: App.ActiveDocument is not None and pad() is not None
e_reopen.done_what = "the design open again"


def e_check():
    from fission180 import parameters

    doc().recompute()
    rows = [r for r in parameters.model_parameters(doc()) if r["object"] == "Extrude"]
    shown = [r["expression"] for r in rows if r["path"] == "Length"]
    h.check("E saved and opened: d6 (Sketch 1) / 3", shown == ["d6 (Sketch 1) / 3"], shown)
    h.check("E ...the Extrude 12 deep", abs(pad().Length.Value - 12) < 1e-9, pad().Length)


h.run(
    "dimension_names_formulas",
    [
        setup,
        open_saved,
        a_unchanged,
        a_edit,
        a_finish,
        a_check,
        b_open,
        add_box,
        typed_add("Area_Side", "d6 * 2", True),
        b_area_check,
        b_distance,
        b_distance_check,
        b_ok,
        b_taller,
        b_taller_check,
        c_edit,
        c_delete,
        c_check,
        c_finish,
        d_second,
        d_open,
        d_listed,
        add_box,
        typed_add("Side_Two", "d6 + 1", False),
        d_refused,
        typed_add("Side_Two", "d6 (Sketch 2) + 1", True),
        d_taken,
        d_ok,
        e_save,
        e_reopen,
        e_check,
    ],
    paced_by="state",
)
