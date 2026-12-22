# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONSTRUCT and INSPECT from every tab of the Design workspace, real clicks on careless parts.

The design: a block whose walls lean inwards (a loft: flat walls that are spline surfaces, base
40 x 40 at z 0, top 24 x 24 at z 30), and to the right a box 10 x 10 x 14 inside which a longer one ends, 0.000001
mm aside (as a move leaves it): they share 10 x 10 x 10 = 1000 mm3.

In SURFACE, SHEET METAL, PLASTIC and MESH in turn:
  the tab's own CONSTRUCT > Offset Plane, a click on the leaning wall, 5 typed, OK: the plane is
  parallel to the wall (its normal leans 8 out of 30 up), 5 mm off; the tab stays; one Undo takes
  it back, Redo brings it. In the next tab the same click lands on that plane, which stands in
  front of the wall by now: the planes stand 5, 10, 15 and 20 mm off.
  INSPECT > Interference, both boxes clicked, Compute: one overlap of 1000 mm3; Cancel: nothing
  left behind.
Then the block's top grows to 40 x 40 (upright walls): they stand 5, 10, 15, 20 mm off the upright
wall; the design saved, closed and opened: the same.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as ins
from Fission180Tests.gui import inspect_steps as s
from Fission180Tests.gui import widget_input as w

V = App.Vector
TABS = ("surface", "sheet_metal", "plastic", "mesh")
st = {}
LEAN = math.hypot(30, 8)
NORMAL = V(0, -30 / LEAN, 8 / LEAN)  # of the wall in front
ON_WALL = V(0, -16, 15)  # half way up the wall in front


def block(top):
    def square(half, z):
        corners = [(-half, -half), (half, -half), (half, half), (-half, half), (-half, -half)]
        return Part.makePolygon([V(x, y, z) for x, y in corners])

    return Part.makeLoft([square(20, 0), square(top, 30)], True)


def body(doc, name, shape):
    from fission180 import bodies

    made = doc.addObject("PartDesign::Body", name)
    held = doc.addObject("Part::Feature", name + "Shape")
    held.Shape = shape
    held.Visibility = False
    bodies.hide_from_timeline(held)
    made.BaseFeature = held
    doc.recompute()
    return made


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("EveryTab")
    doc.UndoMode = 1
    body(doc, "Block", block(12))
    body(doc, "One", Part.makeBox(10, 10, 14, V(60, 0, 0)))
    two = Part.makeBox(10, 10, 10, V(60.000001, 0, 0)).fuse(Part.makeBox(10, 10, 10, V(70.000001, 0, 0)))
    body(doc, "Two", two.removeSplitter())
    Gui.ActiveDocument.ActiveView.viewIsometric()
    h.fit()


def tab_shown():
    from fission180 import shell

    ribbon = shell.ribbon()
    return [name for name, button in ribbon.tab_buttons.items() if button.isChecked()]


def planes():
    return s.datums("PartDesign::Plane")


def off_wall(plane, normal, on_wall):
    """(parallel to the wall, how far out of it) of a plane."""
    place = plane.getGlobalPlacement()
    return s.normal_of(plane).dot(normal), (place.Base - on_wall).dot(normal)


def interference():
    from fission180 import interference_ui, taskui

    panel = taskui.current()
    return panel if isinstance(panel, interference_ui.InterferencePanel) else None


def in_tab(tab, index):
    def go():
        ins.ribbon_tab(tab)

    def plane_start():
        h.click_empty()
        s.menu("CONSTRUCT", "Offset Plane")

    def plane_pick():
        h.click(ON_WALL)

    def plane_type():
        panel = s.construct_panel()
        h.check("%s: Offset Plane takes the leaning wall" % tab, panel and panel.datum, panel)
        if panel is not None:
            s.type_into(panel.distance.widget, "5")
            h.task_button("OK")

    plane_type.done = lambda: s.construct_panel() is None
    plane_type.done_what = "the dialog to close"

    def plane_made():
        found = planes()
        h.check("%s: one more plane" % tab, len(found) == index + 1, [o.Label for o in found])
        if found:
            along, far = off_wall(found[-1], NORMAL, ON_WALL)
            want = 5 * (index + 1)
            h.check(
                "%s: parallel to the wall, %d off" % (tab, want),
                s.close(along, 1) and s.close(far, want),
                (along, far),
            )
        h.check("%s: the tab stays" % tab, tab_shown() == [tab], tab_shown())
        s.undo()

    def plane_undone():
        h.check("%s: one Undo" % tab, len(planes()) == index, len(planes()))
        s.redo()

    def boxes_start():
        h.check("%s: Redo" % tab, len(planes()) == index + 1, len(planes()))
        st["objects"] = len(App.ActiveDocument.Objects)
        h.click_empty()
        s.menu("INSPECT", "Interference")

    boxes_start.done = lambda: interference() is not None
    boxes_start.done_what = "Interference is open"

    def boxes_pick():
        h.click(V(62, 5, 14))

    def boxes_pick_two():
        h.click(V(76, 5, 10))

    def boxes_compute():
        panel = interference()
        h.check("%s: two bodies picked" % tab, len(panel.picked) == 2, [b.Label for b in panel.picked])
        w.click(panel.compute)

    def boxes_found():
        from fission180 import analysis

        panel = interference()
        rows = analysis.results(panel.target) if panel is not None and panel.target is not None else []
        h.check("%s: 1000 mm3 shared" % tab, len(rows) == 1 and abs(rows[0][2] - 1000) < 1, rows)
        h.task_button("Cancel")

    boxes_found.done = lambda: interference() is None
    boxes_found.done_what = "Interference closed"

    def boxes_gone():
        now = len(App.ActiveDocument.Objects)
        h.check("%s: Cancel leaves nothing" % tab, now == st["objects"], (now, st["objects"]))
        h.check("%s: the tab still stays" % tab, tab_shown() == [tab], tab_shown())

    steps = [go, plane_start, plane_pick, plane_type, plane_made, plane_undone, boxes_start]
    steps += [boxes_pick, boxes_pick_two, boxes_compute, boxes_found, boxes_gone]
    for step in steps:
        step.__name__ = "%s_%s" % (tab, step.__name__)
    return steps


def grow():
    doc = App.ActiveDocument
    doc.BlockShape.Shape = block(20)
    doc.recompute()


def upright(what):
    def step():
        found = [off_wall(p, V(0, -1, 0), V(0, -20, 15)) for p in planes()]
        good = len(found) == len(TABS) and all(
            s.close(a, 1) and s.close(d, 5 * (i + 1)) for i, (a, d) in enumerate(found)
        )
        h.check("%s: 5, 10, 15, 20 off the upright wall" % what, good, found)

    step.__name__ = "upright_" + what
    return step


def reopen():
    path = os.path.join(tempfile.mkdtemp(), "EveryTab.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)


steps = [setup]
for number, name in enumerate(TABS):
    steps += in_tab(name, number)
steps += [grow, upright("grown"), reopen, upright("opened again")]

h.run("panels_every_tab", steps, paced_by="state")
