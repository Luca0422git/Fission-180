# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch put on a face of a linked copy (Copy, Paste) of the very component that is being
worked on (the bug hunt of 2026-12-21): it hung on the copy, which is made from the component,
so the design was a loop for good: FreeCAD said "the graph must be a DAG" at every change, the
design stayed marked as not worked out, and the face's edges were not there.

Setup (in code): a block 40 x 30 x 20 in the component Lid, active, and a linked copy of it
turned and moved beside it.

  A  Create Sketch, a click on the copy's top: the sketch opens on the original's top with its
     four edges, and a tip says that the copy is a copy
  B  C, a circle of radius 4; Finish Sketch; E, 5 high, OK: the boss is on the original and on
     the copy; the design is worked out and holds no loop
  C  Undo twice brings both blocks back
  D  E, a click on the copy's top, 5 high, OK: both blocks are 25 high (a new body in the copy
     had made the same loop); Undo
  E  CONSTRUCT > Offset Plane, a click on the copy's top, OK: a plane 10 above the original's
     top, no loop (there was one)
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import arrow_input as arrows
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}
STANDS = App.Placement(V(75, 5, 0), App.Rotation(V(0, 0, 1), 90))
BLOCK = 40 * 30 * 20.0


def doc():
    return App.ActiveDocument


def setup():
    from fission180 import commands, components, extrude, instances, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LinkedCopy")
    body = s["body"] = commands.ensure_body()
    base = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    h.draw_rectangle(base, 0, 0, 40, 30)
    doc().recompute()
    s["block"] = extrude.make(body, base, {"distance": 20.0})
    lid = components.new_component(doc(), "Lid")
    components.place(body, lid)
    doc().recompute()
    s["copy"] = instances.make_instance(lid, placement=STANDS)
    doc().recompute()
    components.activate_body(body)
    h.fit()


def volumes():
    from fission180 import components

    copies = components.bodies_in(doc(), s["copy"])
    return s["body"].Shape.Volume, sum(b.Shape.Volume for b in copies)


def no_loop(name):
    order = len(doc().TopologicalSortedObjects)
    h.check("%s: no loop in the design" % name, order == len(doc().Objects), order)
    left = [o.Label for o in doc().Objects if "Touched" in o.State or "Invalid" in o.State]
    h.check("%s: the design is worked out" % name, not left, left)


def create():
    h.check("block and copy", all(abs(v - BLOCK) < 1e-6 for v in volumes()), volumes())
    h.ribbon("Create Sketch")


def click_copy():
    h.click(STANDS.multVec(V(30, 8, 20)))


def a_check():
    sketch = s["sketch"] = h.in_sketch()
    h.check("A the sketch opens", sketch is not None)
    support = [(o.Name, tuple(n)) for o, n in sketch.AttachmentSupport]
    h.check("A ...on the original's face", support[0][0] == s["block"].Name, support)
    h.check("A ...with the face's edges", len(sketch.ExternalGeo) == 6, len(sketch.ExternalGeo))
    h.check("A a tip says it is a copy", "linked copy" in si.tooltip(), si.tooltip())
    h.press("c")


def centre():
    si.click(V(20, 15, 20))


def radius():
    si.click(V(24, 15, 20))


def finish():
    h.press(QtCore.Qt.Key_Escape)
    s["r"] = si.circles(s["sketch"], construction=False)[0][1].Radius
    h.ribbon("Finish Sketch")


def extrude():
    no_loop("B")
    h.click_empty()
    h.press("e")


def pick():
    from fission180 import extrude_ui

    panel = extrude_ui.ExtrudePanel.last
    if not panel.profiles:
        h.click(V(20, 15, 20))


def ok():
    arrows.type_distance("5")
    h.task_button("OK")


def b_check():
    want = BLOCK + math.pi * s["r"] ** 2 * 5
    got = volumes()
    h.check("B the boss is on both", all(abs(v - want) < 1e-3 for v in got), (got, want))
    no_loop("B")


def undo():
    Gui.runCommand("Std_Undo")


def c_check():
    h.check("C Undo: two plain blocks", all(abs(v - BLOCK) < 1e-6 for v in volumes()), volumes())
    no_loop("C")


def extrude_face():
    h.fit()
    h.click_empty()
    h.press("e")


def d_check():
    want = 40 * 30 * 25.0
    got = volumes()
    h.check("D both blocks are higher", all(abs(v - want) < 1e-3 for v in got), (got, want))
    no_loop("D")


def e_plane():
    h.fit()
    h.click_empty()
    Gui.runCommand("Fission180_Construct_OffsetPlane")


def e_ok():
    h.task_button("OK")


def e_check():
    planes = [o for o in doc().Objects if o.TypeId == "PartDesign::Plane"]
    h.check("E one plane", len(planes) == 1, planes)
    if planes:
        z = planes[0].getGlobalPlacement().Base.z
        h.check("E ...10 above the original's top", abs(z - 30) < 1e-6, z)
    no_loop("E")


h.run(
    "sketch_on_linked_copy",
    si.watched(
        [
            setup,
            create,
            click_copy,
            a_check,
            centre,
            radius,
            finish,
            extrude,
            pick,
            ok,
            b_check,
            undo,
            undo,
            c_check,
            extrude_face,
            click_copy,
            ok,
            d_check,
            undo,
            c_check,
            e_plane,
            click_copy,
            e_ok,
            e_check,
        ]
    ),
    paced_by="state",
)
