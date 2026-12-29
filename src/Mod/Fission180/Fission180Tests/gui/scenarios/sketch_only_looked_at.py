# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch opened and finished without a change builds nothing again (Fusion does not either).

FreeCAD solves a sketch as it opens and writes its curves again, so the sketch counted as
changed and Finish Sketch built every step after it again: half a minute in a big design, for
a look at an early sketch. Showing the design as it was at the sketch counted as a change of
the components hidden meanwhile, and copies of those were built again too.

The made-up design: a round post (a sketch with a radius, an Extrude), a component made after
it, and a copy of that component; steps are counted as they are computed. Looked at: none is
computed, and what was shown is shown again; Ctrl+Z then takes back the step before the look (a box
made longer) and computes none either. The radius changed from 5 to 6: the post follows
(volume pi*36*10). Undo: 5 again (pi*25*10)."""
import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}
computed = []


class Copy:
    """A copy of a component, as Paste New or a pattern makes one."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLinkGlobal", "Root")
        obj.Proxy = self

    def execute(self, obj):
        obj.Shape = Part.makeBox(4, 4, 4, V(60, 0, 0))


class Watch:
    def slotRecomputedObject(self, obj):
        computed.append(obj.Name)


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("OnlyLookedAt")
    body = commands.ensure_body()
    sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 3, -1, 1))
    s["radius"] = sk.addConstraint(Sketcher.Constraint("Radius", 0, 5))
    doc.recompute()
    s["post"] = extrude.make(body, sk, {"distance": 10.0})
    s["sketch"] = sk
    part = doc.addObject("App::Part", "Later")
    inside = part.newObject("PartDesign::Body", "LaterBody")
    box = inside.newObject("PartDesign::AdditiveBox", "LaterBox")
    box.Length = box.Width = box.Height = 4
    inside.Placement.Base = V(40, 0, 0)
    s["later"] = [part, inside, box]
    s["copy"] = doc.addObject("Part::FeaturePython", "Copy")
    s["copy"].ViewObject.Proxy = 0
    Copy(s["copy"])
    s["copy"].Root = part
    doc.recompute()
    doc.openTransaction("Longer")
    box.Length = 5
    doc.recompute()
    doc.commitTransaction()
    doc.recompute()
    h.check("the design is up to date", not waiting(), waiting())
    h.fit()
    App.addDocumentObserver(s.setdefault("watch", Watch()))


def waiting():
    return [o.Name for o in App.ActiveDocument.Objects if "Touched" in o.State]


def shown():
    return all(o.ViewObject.Visibility for o in s["later"])


def button():
    from fission180 import timeline_ui

    bar = timeline_ui.widget()
    bar.refresh()
    for b in bar._buttons:
        if b.item.name == s["sketch"].Name:
            return b
    return None


def open_it():
    b = button()
    h.check("the sketch is in the timeline", b is not None)
    del computed[:]
    if b is not None:
        w.double_click(b, w.center(b))


def opened():
    h.check("the sketch is open", h.in_sketch() is s["sketch"], h.in_sketch())
    h.check("what was made later is not shown", not shown())
    h.check("opening it leaves nothing to compute", not waiting(), waiting())


def finish():
    h.ribbon("Finish Sketch")


def nothing_computed():
    h.check("the sketch is closed", h.in_sketch() is None)
    h.check("a look at it computes no step", not computed, computed)
    h.check("nothing waits", not waiting(), waiting())
    h.check("what was made later is shown again", shown())
    h.check("the post as it was", near(s["post"].Shape.Volume, 25), s["post"].Shape.Volume)


def undone_after_a_look():
    from fission180 import undo_fast

    box = s["later"][2]
    h.check("Ctrl+Z after a look: the box as it was", near_box(box, 4), box.Shape.Volume)
    ledger = undo_fast.ledger(App.ActiveDocument.Name)
    h.check("Ctrl+Z after a look computes no step", not computed, (computed, ledger.decision))


undone_after_a_look.ready = lambda: near_box(s["later"][2], 4)


def near_box(box, length):
    return box.Length.Value == length and abs(box.Shape.Volume - length * 16) < 1e-6


def near(volume, r2):
    return abs(volume - math.pi * r2 * 10) < 1e-6


def change():
    doc = App.ActiveDocument
    h.check("the sketch is open again", h.in_sketch() is s["sketch"])
    doc.openTransaction("Radius")
    s["sketch"].setDatum(s["radius"], App.Units.Quantity("6 mm"))
    doc.commitTransaction()


def followed():
    h.check("the sketch is closed again", h.in_sketch() is None)
    h.check("the post was computed", s["post"].Name in computed, computed)
    h.check("the post follows the radius", near(s["post"].Shape.Volume, 36), s["post"].Shape.Volume)
    h.check("nothing waits after the change", not waiting(), waiting())


def undo():
    Gui.runCommand("Std_Undo", 0)


def back():
    h.check("undone: the post of before", near(s["post"].Shape.Volume, 25), s["post"].Shape.Volume)
    App.removeDocumentObserver(s["watch"])


h.run(
    "sketch_only_looked_at",
    [setup, open_it, opened, finish, nothing_computed, undo, undone_after_a_look]
    + [open_it, change, finish, followed, undo, back],
    paced_by="state",
)
