# SPDX-License-Identifier: LGPL-2.1-or-later
"""F6 (Fit) on a small part seen from far away: the part fills the view, however the layout grid,
which follows the zoom on a timer, is drawn anew while FreeCAD moves the camera. (2026-12-23: the new
grid was framed instead, and every F6 made the part ten times smaller.) Several distances, since
it was a race."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

FAR = (100.0, 1000.0, 10000.0, 100000.0)
s = {}


def height():
    return h.view().getCameraNode().height.getValue()


def setup():
    from fission180 import grid_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("FitGrid")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 200, 20, 10
    doc.recompute()
    h.fit()
    # (the harness turns FreeCAD's camera moves off: no other test could see this)
    App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseNavigationAnimations", True)
    grid_ui.put("LayoutGrid", True)
    grid_ui.redraw_all()
    h.check("the layout grid is drawn", bool(grid_ui._STATE["nodes"]))
    h.check("the camera moves in steps", h.view().isAnimationEnabled())


def far(distance):
    def step():
        from fission180 import grid_ui

        h.view().getCameraNode().height.setValue(distance)
        # the grid is drawn anew in the middle of the fit, as its timer did by chance
        s["timer"] = timer = h.QtCore.QTimer()
        timer.timeout.connect(lambda: grid_ui.draw(App.ActiveDocument, h.view()))
        timer.start(20)
        Gui.runCommand("Fission180_Fit")
        timer.stop()
        h.check("from %g mm the part fills the view" % distance, 100 < height() < 500, height())

    step.__name__ = "far_%d" % distance
    return step


h.run("fit_while_grid_follows", [setup] + [far(d) for d in FAR], paced_by="state")
