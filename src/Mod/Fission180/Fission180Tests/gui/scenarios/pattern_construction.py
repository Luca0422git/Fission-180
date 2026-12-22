# SPDX-License-Identifier: LGPL-2.1-or-later
"""CREATE > Pattern and Mirror with Pattern Type Construction Geometry, with real input.

A 100 x 30 x 10 block; an Offset Plane 10 from YZ (made for the scenario).

A  The plane's row clicked in the browser, then Rectangular Pattern: the type is Construction
   Geometry with one object. Direction: the X axis clicked; Quantity 3, Distance 20 as Spacing: two
   more planes, at 30 and 50, listed in the browser. OK: one step in the timeline.
B  A copy double-clicked in the browser: the pattern's dialog opens with its values; Quantity 4:
   planes at 30, 50, 70. OK.
C  The marker dragged before the pattern hides the copies, at the end they are back.
D  Mirror, Pattern Type picked in the list, the plane clicked in the browser, the block's right
   side as Mirror Plane: a plane at 190. OK. Undo, Redo.
E  The pattern deleted in the timeline: its copies go, the plane stays.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as ti

V = App.Vector
s = {}


def planes(shown=False):
    found = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Plane"]
    if shown:
        found = [o for o in found if o.ViewObject.isVisible()]
    return sorted(round(o.getGlobalPlacement().Base.x, 6) for o in found)


def built():
    p = ps.panel()
    return p is not None and p.target is not None and not p._timer.isActive()


def closed():
    return ps.panel() is None


def setup():
    from fission180 import construct

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Planes")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 100, 30, 10
    doc.recompute()
    yz = [o for o in body.Origin.OriginFeatures if o.Role == "YZ_Plane"][0]
    s["plane"] = construct.make(body, "OffsetPlane", [(yz, "")], {"distance": 10.0})
    doc.recompute()
    doc.clearUndos()
    h.fit()


def a_start():
    ti.click_row(s["plane"].Label)
    h.ribbon("Rectangular Pattern")


a_start.done = lambda: ps.panel() is not None
a_start.done_what = "the Rectangular Pattern dialog"


def a_direction():
    p = ps.panel()
    h.check(
        "A: Construction Geometry", p.pattern_type.currentText() == "Construction Geometry",
        p.pattern_type.currentText(),
    )
    h.check("A: the plane is its object", [o.Name for o, _s in p.options["objects"]] == [s["plane"].Name])
    ps.click_box("direction")
    h.fit()
    pl.click_on_plane(V(-30, 0, 0))


a_direction.done = lambda: ps.panel().options["direction"] is not None
a_direction.done_what = "the X axis as the direction"


def a_values():
    p = ps.panel()
    h.check("Spacing picked", b.choose(p.distribution, "Spacing"))
    ps.type_quantity(p.quantity, "3")
    ps.type_value(p.distance_field.widget, "20")


a_values.done = lambda: built() and planes() == [10, 30, 50]
a_values.done_what = "planes at 10, 30 and 50"


def a_ok():
    p = ps.panel()
    h.check("A: no red text", not p.message.text().startswith("⚠"), p.message.text())
    h.shot("A-pattern")
    h.task_button("OK")


a_ok.done = closed
a_ok.done_what = "the dialog closed"


def b_open():
    titles = ps.timeline_titles()
    h.check("A: one step more", titles[-1] == "Rectangular Pattern 1" and len(titles) == 3, titles)
    from fission180 import construct_pattern

    copy = construct_pattern.copies(ps.patterns()[0] if ps.patterns() else step())[0]
    h.check("A: the copies are in the browser", copy.Label in ti.labels(), ti.labels())
    ti.double_click_row(copy.Label)


def step():
    from fission180 import construct_pattern

    found = [o for o in App.ActiveDocument.Objects if construct_pattern.is_construction_pattern(o)]
    return found[0] if found else None


b_open.done = lambda: ps.panel() is not None and ps.panel().editing
b_open.done_what = "the pattern's dialog again"


def b_more():
    p = ps.panel()
    h.check("B: its values", (p.quantity.value(), p.distance_field.value()) == (3, 20))
    ps.type_quantity(p.quantity, "4")


b_more.done = lambda: built() and planes() == [10, 30, 50, 70]
b_more.done_what = "a fourth plane"


def c_marker():
    ti.drag_marker(before_title="Rectangular Pattern 1")


c_marker.done = lambda: planes(shown=True) == [10]
c_marker.done_what = "the copies hidden behind the marker"


def c_end():
    ti.drag_marker(to_end=True)


c_end.done = lambda: planes(shown=True) == [10, 30, 50, 70]
c_end.done_what = "the copies back"


def d_start():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.ribbon("Mirror")


d_start.done = a_start.done
d_start.done_what = "the Mirror dialog"


def d_type():
    p = ps.panel()
    h.check("the type picked", b.choose(p.pattern_type, "Construction Geometry"))
    ti.click_row(s["plane"].Label)


d_type.done = lambda: len(ps.panel().options["objects"]) == 1
d_type.done_what = "the plane as the object"


def d_plane():
    ps.click_box("plane")
    h.fit()
    h.click(V(100, 15, 5))


d_plane.done = lambda: built() and 190 in planes()
d_plane.done_what = "the mirrored plane at 190"


def d_check():
    h.shot("D-mirror")
    h.task_button("OK")


d_check.done = closed
d_check.done_what = "the dialog closed"


def d_undo():
    ti.undo()
    h.check("D: Undo", planes() == [10, 30, 50, 70], planes())
    ti.redo()
    h.check("D: Redo", planes() == [10, 30, 50, 70, 190], planes())


def e_delete():
    ti.menu("Rectangular Pattern 1", "Delete")


e_delete.done = lambda: planes() == [10, 190]
e_delete.done_what = "the pattern's copies gone"


def e_check():
    bad = [o.Label for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check("E: nothing broken", not bad, bad)
    h.shot("E-end")


def again(fn, name):
    def one():
        fn()

    one.__name__ = name
    one.done, one.done_what = fn.done, fn.done_what
    return one


h.run(
    "pattern_construction",
    [
        setup,
        a_start,
        a_direction,
        a_values,
        a_ok,
        b_open,
        b_more,
        again(d_check, "b_ok"),
        c_marker,
        c_end,
        d_start,
        d_type,
        d_plane,
        d_check,
        d_undo,
        e_delete,
        e_check,
    ],
    paced_by="state",
)
