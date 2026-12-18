# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole and Thread through a construction plane drawn in front of the part: hovering lights
the face behind the plane, a click takes it (selection_ui._behind_hover / _behind_glyphs;
known issue "Construction geometry can be in the way"). Their selection filters refuse the
plane; before, the click picked nothing and nothing lit up.

Setup (in code): a plate 0..40 x 0..30 x 10 with a boss d6 round (30, 15) standing 12 on it
(z 10..22), one body; an Offset Plane 15 above the plate's top (z 25), shown: from the home
view it lies in front of the plate's top and of the boss's side. Then only real input:

  H  Hole: hovering the plate's top through the plane lights the top face; a click there
     places the hole where it was clicked (20, 15). Cancel.
  T  Thread: hovering the boss's front side through the plane lights that round face; a
     click takes it: the thread is previewed. Cancel.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}
TOP = V(20, 15, 10)  # the plate's top face, behind the plane
SIDE = V(30, 12, 16)  # the boss's front side, behind the plane


def doc():
    return App.ActiveDocument


def _under(point):
    spot = tuple(int(round(c)) for c in h.view().getPointOnViewport(point))
    return [i.get("Object") for i in (h.view().getObjectsInfo(spot) or [])]


def _lit():
    """(object of the lit element, its short name) FreeCAD shows lit, or None."""
    pre = Gui.Selection.getPreselection()
    if not getattr(pre, "ObjectName", ""):
        return None
    names = list(getattr(pre, "SubElementNames", []) or [])
    sub = names[0] if names else ""
    return pre.ObjectName, sub.rsplit(".", 1)[-1]


def _behind():
    from fission180 import selection_ui

    return selection_ui.lit_behind()


def setup():
    import Part

    from fission180 import construct, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("HoleThreadThrough")
    body = doc().addObject("PartDesign::Body", "Body")
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    plate = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(plate, 0, 0, 40, 30)
    doc().recompute()
    extrude.make(body, plate, {"distance": 10.0})
    doc().recompute()
    pad = body.Tip
    top = next(
        "Face%d" % (i + 1)
        for i, f in enumerate(pad.Shape.Faces)
        if abs(f.CenterOfMass.z - 10) < 1e-6
    )
    boss = sketch_ui.create_sketch(body, xy)
    boss.addGeometry(Part.Circle(V(30, 15, 0), V(0, 0, 1), 3))
    doc().recompute()
    extrude.make(body, boss, {"distance": 22.0})
    doc().recompute()
    s["plane"] = construct.make(body, "OffsetPlane", [(pad, top)], {"distance": 15.0})
    doc().recompute()
    s["body"] = body
    Gui.Selection.clearSelection()
    h.fit()
    for what, point in (("the plate's top", TOP), ("the boss's side", SIDE)):
        hits = _under(point)
        h.check(
            "the plane is the first thing under the pointer at %s" % what,
            bool(hits) and hits[0] == s["plane"].Name,
            hits,
        )


# -- H: Hole ------------------------------------------------------------------------------------
def h_start():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.ribbon("Hole")


def h_hover():
    p = hs.hole_panel()
    h.check("H the Hole dialog waits for a face", p is not None and p.target is None)
    h.move(h.screen_point(TOP))
    h.settle("the hover to light what is under the pointer")


def h_lit():
    lit, behind = _lit(), _behind()
    h.check(
        "H the plate's top lights up through the plane",
        lit is not None and lit[1].startswith("Face") and behind is not None,
        (lit, behind),
    )


def h_click():
    h.click(TOP)


def h_placed():
    p = hs.hole_panel()
    target = p.target if p is not None else None
    h.check("H a hole is previewed (the face was taken)", target is not None)
    if target is None:
        return
    c = hs.centre_of(target)
    h.check("H where the click was (20, 15)", hs.vnear(c, TOP, 0.5), c)
    h.shot("H-hole")


def h_cancel():
    h.task_button("Cancel")


def h_cancelled():
    h.check("H no hole", hs.hole_panel() is None and not Gui.Control.activeDialog())


# -- T: Thread ------------------------------------------------------------------------------------
def t_start():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    si.menu_item("CREATE", "Thread")


def t_hover():
    p = hs.thread_panel()
    h.check("T the Thread dialog waits", p is not None and not p.faces)
    h.move(h.screen_point(SIDE))
    h.settle("the hover to light what is under the pointer")


def t_lit():
    lit, behind = _lit(), _behind()
    h.check(
        "T the boss's side lights up through the plane",
        lit is not None and lit[1].startswith("Face") and behind is not None,
        (lit, behind),
    )


def t_click():
    h.click(SIDE)


def t_taken():
    p = hs.thread_panel()
    h.check(
        "T the boss's side is taken (a thread is previewed)",
        p is not None and len(p.faces) == 1 and p.target is not None,
        p and (p.faces, p.target),
    )
    h.shot("T-thread")


def t_cancel():
    h.task_button("Cancel")


def t_cancelled():
    h.check("T no thread", hs.thread_panel() is None and not Gui.Control.activeDialog())


h.run(
    "construction_click_through_hole_thread",
    [
        setup,
        h_start,
        h_hover,
        h_lit,
        h_click,
        h_placed,
        h_cancel,
        h_cancelled,
        t_start,
        t_hover,
        t_lit,
        t_click,
        t_taken,
        t_cancel,
        t_cancelled,
    ],
    paced_by="state",
)
