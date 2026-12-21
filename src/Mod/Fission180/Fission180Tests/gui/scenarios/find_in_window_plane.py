# SPDX-License-Identifier: LGPL-2.1-or-later
"""Find in Window on a construction plane and a construction axis (their shapes have no end).

A 40 x 30 x 10 block, a plane 200 above it, an axis along the block's edge. The view shows the
block only. Plane 1's row > Find in Window: the plane's middle is on the screen and near its
centre, nothing in the Report view. The same for the axis."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
s = {}


def setup():
    from fission180 import construct, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("FindPlane")
    body = k.add_box(None, (0, 0, 40, 30), 10)
    planes = sketch_ui.origin_planes(body)
    s["plane"] = construct.make(body, "OffsetPlane", [(planes["XY_Plane"], "")], {"distance": 200.0})
    s["axis"] = construct.make(body, "AxisEdge", [(body.Tip, "Edge1")])
    k.settle_design()


def look(key):
    def step():
        h.fit()
        obj = s[key]
        s["zoom"] = Gui.ActiveDocument.ActiveView.getCameraNode().height.getValue()
        t.row_menu(obj.Label, "Find in Window")

    step.__name__ = "find_%s" % key
    return step


def middle(key, centre):
    def step():
        gl = h.gl_widget()
        at = h.screen_point(centre)
        off = (abs(at.x() - gl.width() / 2.0), abs(at.y() - gl.height() / 2.0))
        h.check(
            "%s is in the middle of the view" % s[key].Label,
            off[0] < gl.width() * 0.25 and off[1] < gl.height() * 0.25,
            (off, gl.width(), gl.height()),
        )
        h.shot(key)

    step.__name__ = "middle_%s" % key
    return step


h.run(
    "find_in_window_plane",
    [setup, look("plane"), middle("plane", V(20, 15, 200)), look("axis"), middle("axis", V(0, 0, 5))],
    paced_by="state",
)
