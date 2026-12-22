# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch > Create > Project / Include: Spun Profile and Project to Surface's Direction, real input
only (sketch_spun.py, sketch_project_tool.py). Intersection Curve: scenario sketch_intersection_curve.

A block 30 x 20 x 10 at (40, 0, 0). The sketch: a circle of radius 5 round (55, 10).

  D  Spun Profile: the block, Next, the sketch's horizontal axis: 4 curves; Flip turns the preview
     over; OK: radius sqrt(20^2 + 10^2)
  E  Project to Surface, Along Vector, Direction, the block's upright edge: lands on the top
  F  Ctrl+Z, Ctrl+Y of the last; the block made 16 high: everything follows
  G  Finish Sketch, E, the area between the outline and the circle, 10 high
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
V = App.Vector


def block():
    doc = App.ActiveDocument
    doc.openTransaction("block")
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 30, 20, 10
    box.Placement.Base = V(40, 0, 0)
    doc.commitTransaction()
    doc.recompute()
    s["box"] = box


def setup():
    t3.look(110.0, V(30, 5, 10))
    h.draw_circle(s["sk"], 55, 10, 5)


def menu(name):
    s["undo"] = len(t3.undo_names())
    s["count"] = len(App.ActiveDocument.Objects)
    si.menu_item("CREATE", name)


def widget(name, kind=QtWidgets.QWidget):
    for w in Gui.getMainWindow().findChildren(kind, name):
        if w.isVisible():
            return w
    return None


def press(name):
    w = widget(name, QtWidgets.QAbstractButton)
    if h.check("the button %s" % name, w is not None and w.isEnabled()):
        ui.click(w)


def kept(proxy):
    from fission180 import sketch_companions

    return [
        o for o in sketch_companions.companions(s["sk"])
        if type(getattr(o, "Proxy", None)).__name__ == proxy
    ]


def zs(obj):
    b = obj.Shape.BoundBox
    return round(b.ZMin, 3), round(b.ZMax, 3)


def tick(name):
    w = widget(name, QtWidgets.QCheckBox)
    if h.check("the box %s" % name, w is not None):
        QtTest.QTest.mouseClick(
            w, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(8, w.height() // 2)
        )


# -- D ------------------------------------------------------------------------------------------
def d_menu():
    menu("Spun Profile")


def d_block():
    h.check("D it runs", st.tool_title() == "Spun Profile", st.tool_title())
    h.click(V(62, 16, 10))


def d_next():
    h.check("D the block", [o.Name for o, _s in st.tool().faces] == ["Block"], st.tool().faces)
    press("Fission180ProjectNext")


def d_axis():
    t3.click(25, 0, 0)


def d_flip():
    t = st.tool()
    h.check("D the sketch's own axis", t.curves and t.curves[0][1] == "H_Axis", t.curves)
    h.check("D drawn", t.preview_count == 4 and not t.problem, (t.preview_count, t.problem))
    s["side_y"] = t.edges_now().BoundBox.YMax
    h.shot("D-preview")
    tick("Fission180SpunFlip")


def d_flipped():
    t = st.tool()
    now = t.edges_now().BoundBox.YMax
    h.check("D Flip: the other side", t.flip and abs(abs(now - s["side_y"]) - math.sqrt(500)) < 1e-6, (now, s["side_y"]))
    if now < 1:
        tick("Fission180SpunFlip")  # (the side the block is on)


def d_ok():
    s["external"] = len(s["sk"].ExternalGeo)
    press("Fission180ProjectOK")


def radius():
    from fission180 import sketch_spun

    ref = next(o for o, _s in s["sk"].ExternalGeometry if sketch_spun.is_spun(o))
    return ref.Shape.BoundBox.YMax


def d_check():
    h.check("D four purple curves", len(s["sk"].ExternalGeo) == s["external"] + 4, len(s["sk"].ExternalGeo))
    h.check("D the radius", abs(radius() - math.sqrt(500)) < 1e-6, radius())
    h.check("D one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    h.shot("D-spun")


# -- E ------------------------------------------------------------------------------------------
def e_menu():
    menu("Project to Surface")


def e_face():
    h.click(V(62, 16, 10))


def e_next():
    press("Fission180ProjectNext")


def e_curve():
    t3.click(55, 5, 0)


def e_along():
    h.check("E Closest Point drawn at once", st.tool().preview_count == 1, st.tool().problem)
    box = widget("Fission180ProjectType", QtWidgets.QComboBox)
    h.check("E Along Vector", box is not None and ui.choose(box, "Along Vector"))


def e_direction():
    press("Fission180ProjectDirection")


def e_edge():
    h.check("E it asks for the direction", st.tool().asking)
    h.click(V(70, 0, 5))


def e_ok():
    t = st.tool()
    h.check("E the edge gives it", t.along is not None and t.along[1].startswith("Edge"), t.along)
    h.check("E drawn", t.preview_count == 1 and not t.problem, (t.preview_count, t.problem))
    h.shot("E-direction")
    press("Fission180ProjectOK")


def e_check():
    made = kept("ProjectedCurves")
    h.check("E on the top", len(made) == 1 and zs(made[0]) == (10, 10), [zs(o) for o in made])
    st.undo()


def f_undone():
    h.check("F Ctrl+Z", not kept("ProjectedCurves"))
    st.redo()


def f_change():
    h.check("F Ctrl+Y", len(kept("ProjectedCurves")) == 1)
    s["box"].Height = 16
    App.ActiveDocument.recompute()
    h.check("F the projected one", zs(kept("ProjectedCurves")[0]) == (16, 16))
    h.check("F the spun outline", abs(radius() - math.sqrt(656)) < 1e-6, radius())
    s["box"].ViewObject.Visibility = False
    h.ribbon("Finish Sketch")


def g_extrude():
    h.press("e")


def g_area():
    p = x.panel()
    if h.check("G Extrude open", p is not None):
        if p.profiles:  # (the circle, the only area drawn here, is taken by itself: out again)
            # (left of the middle: Extrude's arrow stands on the middle itself)
            pl.click_on_plane(V(52, 7, 0))


def g_outline():
    h.check("G nothing is picked", x.panel().profiles == [], x.panel().profiles)
    # (beside the circle: the ring of the taper angle shows over (45, 20))
    pl.click_on_plane(V(45, 3, 0))


def g_type():
    p = x.panel()
    h.check("G the area is picked", len(p.profiles) == 1, p.profiles)
    ui.type_into(p.distance.widget, "10")


def g_ok():
    h.check("G New Body", ui.choose(x.panel().operation, "New Body"))
    h.task_button("OK")


def g_check():
    want = (30 * math.sqrt(656) - 25 * math.pi) * 10
    got = max((o.Shape.Volume for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"), default=0)
    h.check("G the area of the outline without the circle", abs(got - want) < 0.05, (got, want))
    h.shot("G-extruded")


h.run(
    "sketch_spun_profile",
    si.watched(
        st.start_steps("SketchSpunProfile")[:1]
        + [block]
        + st.start_steps("SketchSpunProfile")[1:]
        + [
            setup, d_menu, d_block, d_next, d_axis, d_flip, d_flipped, d_ok, d_check,
            e_menu, e_face, e_next, e_curve, e_along, e_direction, e_edge, e_ok, e_check,
            f_undone, f_change, g_extrude, g_area, g_outline, g_type, g_ok, g_check,
        ]
    ),
    paced_by="state",
)
