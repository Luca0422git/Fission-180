# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two leftovers of the INSPECT / Change Parameters hunt (2026-12-18), with real input.

A ball (radius 7) and a cone (radii 5 and 2, 10 high, at x = 30), as bodies; a sketch on XY
with a 40 x 30 rectangle and two dimensions, the width 40 (d5) and the height 30 (d6), as a
version before names were kept saved it, opened.

A  INSPECT > Measure (I), the ball clicked: its area 4 pi 49, its radius 7 and diameter 14,
   no "Perimeter 0" (a whole ball has no edge). The cone's side clicked: its half angle
   atan(3 / 10) = 16.699 deg and the radius at each end (2 and 5), its perimeter (the two
   circles, 14 pi). Before, a ball showed "Perimeter 0.000 mm" and no radius, a cone no angle.
B  The sketch opened for editing, the width dimension (d5) clicked and deleted with Del,
   Finish Sketch. MODIFY > Change Parameters lists the height as d6, as before the delete
   (it was listed as d5: names went by the constraint's place). Cancel. Saved, closed and
   opened: still d6. A new dimension in the sketch gets d7, not the deleted d5.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}


def doc():
    return App.ActiveDocument


def setup():
    import Part
    import Sketcher

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("MeasureRoundNames")
    ball = d.addObject("PartDesign::Body", "Body")
    sphere = ball.newObject("PartDesign::AdditiveSphere", "Sphere")
    sphere.Radius = 7
    cone_body = d.addObject("PartDesign::Body", "Body001")
    cone = cone_body.newObject("PartDesign::AdditiveCone", "Cone")
    cone.Radius1, cone.Radius2, cone.Height = 5, 2, 10
    cone_body.Placement.Base = V(30, 0, 0)
    sketch_body = d.addObject("PartDesign::Body", "Body002")
    sk = sketch_body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(sketch_body.Origin.OriginFeatures[3], "")]  # (XY)
    sk.MapMode = "FlatFace"
    pts = [V(0, -60, 0), V(40, -60, 0), V(40, -30, 0), V(0, -30, 0)]
    for k in range(4):
        sk.addGeometry(Part.LineSegment(pts[k], pts[(k + 1) % 4]))
    sk.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 30.0))
    d.recompute()
    s["sk"] = sk.Name
    # saved as a version before names were kept saved it, and opened: the sketch shows the
    # names it showed then, d5 and d6 (a sketch made now gets the design's next numbers)
    from fission180 import model_names

    name = d.Name
    path = os.path.join(tempfile.mkdtemp(prefix="f180-dimnames-"), "%s.FCStd" % name)
    model_names.HOLD.add(name)
    d.saveAs(path)
    App.closeDocument(name)
    model_names.HOLD.discard(name)
    App.openDocument(path)
    h.fit()


# == A: Measure ===================================================================================
def panel():
    from fission180 import measure_ui, taskui

    p = taskui.current()
    return p if isinstance(p, measure_ui.MeasurePanel) else None


def values():
    p = panel()
    return p.values() if p is not None else {}


def a_open():
    h.click_empty()
    h.press("i")


a_open.done = lambda: panel() is not None
a_open.done_what = "Measure is open"


def a_ball():
    h.fit()
    h.click(V(0, -7, 0))  # the ball's front


a_ball.done = lambda: bool(values().get("Selection 1"))
a_ball.done_what = "the ball measured"


def a_ball_check():
    got = values().get("Selection 1", {})
    h.check("A the ball's area 4 pi 49", got.get("Area") == "615.752 mm^2", got)
    h.check("A its radius 7", got.get("Radius") == "7.000 mm", got)
    h.check("A its diameter 14", got.get("Diameter") == "14.000 mm", got)
    h.check("A no perimeter 0 for a whole ball", "Loop Length" not in got, got)


def a_cone():
    h.click(V(30, -3.5, 5))  # the cone's side, facing the viewer (radius 3.5 at mid height)


def _cone_measured():
    for section in values().values():
        if "Half Angle" in section:
            return True
    return False


a_cone.done = _cone_measured
a_cone.done_what = "the cone's side measured"


def a_cone_check():
    got = [v for v in values().values() if "Half Angle" in v][0]
    half = math.degrees(math.atan(3.0 / 10.0))
    h.check("A the cone's half angle", got.get("Half Angle") == "%.3f deg" % half, got)
    h.check("A its small end 2", got.get("Small End Radius") == "2.000 mm", got)
    h.check("A its large end 5", got.get("Large End Radius") == "5.000 mm", got)
    h.check(
        "A its perimeter: the two circles",
        got.get("Loop Length") == "%.3f mm" % (14 * math.pi),
        got,
    )


def a_close():
    h.press(QtCore.Qt.Key_Escape)


a_close.done = lambda: panel() is None
a_close.done_what = "Measure closed"


# == B: dimension names ===========================================================================
def sketch():
    return doc().getObject(s["sk"])


def dimension_rows():
    from fission180 import parameters

    return [
        (r["label"], round(r["value"], 6))
        for r in parameters.model_parameters(doc())
        if r["object"] == s["sk"]
    ]


def b_names_before():
    rows = dimension_rows()
    h.check("B before: d5 40 and d6 30", rows == [("d5", 40.0), ("d6", 30.0)], rows)


def b_edit():
    si.browser_double_click("Sketch")


b_edit.done = lambda: h.in_sketch() is not None
b_edit.done_what = "the sketch open"


def b_select_width():
    from fission180 import sketch_dimension_names

    s["kept"] = sketch_dimension_names._stored(sketch())
    h.check(
        "B opening the sketch kept the names",
        sorted(s["kept"].values()) == ["d5", "d6"],
        s["kept"],
    )
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc().Name, sketch().Name, "Constraint5")  # the width (d5)


def b_delete():
    h.press(QtCore.Qt.Key_Delete)


b_delete.done = lambda: len(sketch().Constraints) == 5
b_delete.done_what = "the width dimension deleted"


def b_finish():
    h.ribbon("Finish Sketch")


b_finish.done = lambda: h.in_sketch() is None
b_finish.done_what = "the sketch closed"


def b_open_parameters():
    si.menu_item("MODIFY", "Change Parameters")


def _dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


b_open_parameters.done = lambda: _dialog() is not None
b_open_parameters.done_what = "Change Parameters open"


def b_listed():
    rows = dimension_rows()
    h.check("B after the delete: the height is still d6", rows == [("d6", 30.0)], rows)
    d = _dialog()
    found = []
    for i in range(d.model.topLevelItemCount()):
        top = d.model.topLevelItem(i)
        for j in range(top.childCount()):
            found.append(top.child(j).text(1))
    h.check("B ...in the dialog too", "d6" in found and "d5" not in found, found)
    from PySide import QtWidgets

    from Fission180Tests.gui import widget_input as w

    cancel = [
        b for b in d.findChildren(QtWidgets.QPushButton) if b.text().replace("&", "") == "Cancel"
    ]
    h.check("B the dialog's Cancel", bool(cancel))
    if cancel:
        w.click(cancel[0])


b_listed.done = lambda: _dialog() is None
b_listed.done_what = "Change Parameters closed"


def b_save():
    path = os.path.join(tempfile.mkdtemp(prefix="f180-dimnames-"), "names.FCStd")
    s["path"] = path
    doc().saveAs(path)
    App.closeDocument(doc().Name)


def b_reopen():
    App.openDocument(s["path"])


b_reopen.done = lambda: (
    App.ActiveDocument is not None and App.ActiveDocument.getObject(s["sk"]) is not None
)
b_reopen.done_what = "the design open again"


def b_reopened():
    import Sketcher

    h.check("B saved and opened: still d6", dimension_rows() == [("d6", 30.0)], dimension_rows())
    doc().openTransaction("Dimension")
    sketch().addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, -40.0))
    doc().commitTransaction()
    doc().recompute()
    rows = dimension_rows()
    h.check(
        "B a new dimension gets d7, not the deleted d5",
        [label for label, _v in rows] == ["d6", "d7"],
        rows,
    )


h.run(
    "measure_round_dimension_names",
    [
        setup,
        a_open,
        a_ball,
        a_ball_check,
        a_cone,
        a_cone_check,
        a_close,
        b_names_before,
        b_edit,
        b_select_width,
        b_delete,
        b_finish,
        b_open_parameters,
        b_listed,
        b_save,
        b_reopen,
        b_reopened,
    ],
    paced_by="state",
)
