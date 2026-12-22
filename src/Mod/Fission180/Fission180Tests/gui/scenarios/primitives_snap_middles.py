# SPDX-License-Identifier: LGPL-2.1-or-later
"""Placing a Box or Cylinder snaps to the middle of an edge and to points off the plane, which
are taken straight down onto it (gap G-49). Only real input.

A block 40 x 30 x 10 on XY and a shown sketch 18 mm up: a line from (70, -20) to (90, -20).

M1  Box on XY: the first corner beside the middle of the block's lower front edge: (20, 0). The
    opposite corner beside the middle of the sketch line in the air: (80, -20); while the mouse
    is there a line is drawn from it to the plane. 60 x 20 x 20 = 24000 beside the block's 12000.
M2  Cylinder on XY: the centre at the block's TOP front corner (40, 0, 10): (40, 0) on the plane.
M3  The middle of the block's hidden back edge (0, 30, 5), behind the part, is no target.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi

V = App.Vector
s = {}


def near2(point, wanted):
    return point is not None and all(abs(a - b) < 1e-6 for a, b in zip(point, wanted))


def aim(point, dx=4, dy=-3):
    """A click a few pixels beside a 3D point, as a hand aims."""
    spot = h.screen_point(point)
    s["spot"] = QtCore.QPoint(spot.x() + dx, spot.y() + dy)
    return s["spot"]


def click_at(pos):
    from PySide6 import QtTest

    h.move(pos)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)


def rail():
    import Part

    sk = x.doc().addObject("Sketcher::SketchObject", "Rail")
    sk.Placement = App.Placement(V(0, 0, 18), App.Rotation())
    sk.addGeometry(Part.LineSegment(V(70, -20, 0), V(90, -20, 0)), False)
    x.doc().recompute()
    h.click_empty()
    h.fit()


def box():
    pi.menu("Box")


def plane():
    pl.click_on_plane(V(-12, -12, 0))


def m1_first():
    p = pi.panel("BoxPanel")
    h.check("M1 placing on XY", p is not None and p.state == "place", p and p.state)
    h.fit()
    click_at(aim(V(20, 0, 0), 4, 3))


def m1_first_checks():
    p = pi.panel("BoxPanel")
    h.check("M1 the middle of the lower edge", len(p.points) == 1 and near2(p.points[0], (20, 0)), p.points)
    h.move(aim(V(80, -20, 18)))


def m1_hover():
    p = pi.panel("BoxPanel")
    h.check("M1 over the line's middle: its foot", near2(p.placer.mouse, (80, -20)), p.placer.mouse)
    counts = list(p.placer.lines.numVertices.getValues())
    h.check("M1 a line from it down to the plane", counts and counts[-1] == 2, counts)
    h.shot("M1")
    click_at(s["spot"])


def m1_checks():
    p = pi.panel("BoxPanel")
    got = (p.length.value(), p.width.value(), p.height.value())
    h.check("M1 60 x 20 x 20", got == (60.0, 20.0, 20.0), got)
    h.check("M1 the block and the box", pi.near(pi.total_volume(), 36000.0), pi.total_volume())
    h.press(QtCore.Qt.Key_Escape)


def cylinder():
    h.check("M1 Esc: only the block", pi.near(pi.total_volume(), 12000.0), pi.total_volume())
    h.click_empty()
    h.fit()
    pi.menu("Cylinder")


def m2_centre():
    h.fit()
    click_at(aim(V(40, 0, 10)))


def m2_checks():
    p = pi.panel("CylinderPanel")
    h.check("M2 straight under the top corner", p.points and near2(p.points[0], (40, 0)), p.points)
    h.press(QtCore.Qt.Key_Escape)


def cylinder_again():
    h.click_empty()
    h.fit()
    pi.menu("Cylinder")


def m3_hidden():
    h.fit()
    s["placer"] = pi.panel("CylinderPanel").placer
    h.move(aim(V(0, 30, 5), 0, 0))


def m3_hover():
    placer = s["placer"]
    h.check("M3 a hidden point is no target", placer.over is None, placer.over)
    h.press(QtCore.Qt.Key_Escape)


def done():
    h.check("nothing left", not Gui.Control.activeDialog() and pi.near(pi.total_volume(), 12000.0))


h.run(
    "primitives_snap_middles",
    [
        x.new_design("SnapMiddles"),
        *x.xy_block("block", (0, 0, 40, 30), 10, 12000.0, click=V(-12, -12, 0)),
        rail,
        box,
        plane,
        m1_first,
        m1_first_checks,
        m1_hover,
        m1_checks,
        cylinder,
        plane,
        m2_centre,
        m2_checks,
        cylinder_again,
        plane,
        m3_hidden,
        m3_hover,
        done,
    ],
    paced_by="state",
)
