# SPDX-License-Identifier: LGPL-2.1-or-later
"""Look At with something selected (the bug hunt of 2026-12-21). FreeCAD's tool behind it did
nothing for a sketch, a body, a corner or two faces, without a word,
and with a line of the open sketch selected it turned the view edge-on to the sketch.

Setup (in code): a block 40 x 30 x 20 with a tapered post on it, in a body turned 90 degrees
about X and moved, and the block's sketch.

  A  the sketch selected in the browser's way (the whole sketch): the view looks squarely at
     it, the right way up
  B  a line of the sketch selected: the same
  C  the tapered post's wall: squarely onto it, upright
  D  two faces selected: onto the first; both stay selected
  E  the body selected (nothing to look at in it): Look At waits for a click and says so; a
     click on an edge of the top face, as a hand that misses the face: onto a face there
  G  Look At with nothing selected, then Create Sketch, then a click on the block's top: the
     sketch opens on it (Look At kept waiting and took the click: no sketch came)
  F  in the open sketch with a line, then a corner, selected: the sketch stays squarely in view
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

V = App.Vector
s = {}


def doc():
    return App.ActiveDocument


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LookAtSelected")
    body = s["body"] = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    block = s["sketch"] = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(block, 0, 0, 40, 30)
    doc().recompute()
    extrude.make(body, block, {"distance": 20.0})
    post = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(post, 10, 8, 26, 22)
    doc().recompute()
    s["post"] = extrude.make(body, post, {"distance": 35.0, "taper": -8.0})
    body.Placement = App.Placement(V(15, 25, 5), App.Rotation(V(1, 0, 0), 90))
    doc().recompute()
    h.check("block and post", body.Shape.isValid() and body.Shape.Volume > 24000, h.solid_volume())


def turned(v):
    """A direction of the body, in the design."""
    return s["body"].Placement.Rotation.multVec(v)


def face(pred):
    """"Extrude001.FaceN" of the first face `pred` takes (the post step's own axes)."""
    for i, f in enumerate(s["post"].Shape.Faces):
        if pred(f):
            return "%s.Face%d" % (s["post"].Name, i + 1)
    raise RuntimeError("no such face")


def top(f):
    return f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - 20) < 1e-6


def front(f):
    return f.Surface.TypeId == "Part::GeomPlane" and abs(f.BoundBox.YMax) < 1e-6


def wall(f):
    return f.Surface.TypeId != "Part::GeomPlane" and f.CenterOfMass.x > 20


def turn_away():
    view = h.view()
    view.viewIsometric()
    view.fitAll()
    h.view_still()
    Gui.Selection.clearSelection()


def look(*picks):
    def step():
        turn_away()
        for obj, path in (p() for p in picks):
            Gui.Selection.addSelection(obj, path)
        Gui.runCommand("Fission180_LookAt")

    return step


def squarely(name, away, up=None):
    """The view looks against `away` (and `up` is up on the screen)."""
    view = h.view()
    seen = V(*view.getViewDirection())
    ok = seen.getAngle(V(away) * -1) < 1e-4
    if up is not None:
        ok = ok and V(*view.getUpDirection()).getAngle(V(up)) < 1e-4
    h.check(name, ok, "looks along %s, up %s" % (seen, view.getUpDirection()))


def in_body(path):
    return lambda: (s["body"], path() if callable(path) else path)


def a_check():
    squarely("A a sketch: squarely, the right way up", turned(V(0, 0, 1)), turned(V(0, 1, 0)))


def b_check():
    squarely("B a line of a sketch: its sketch", turned(V(0, 0, 1)), turned(V(0, 1, 0)))


def c_check():
    path = face(wall)
    normal = s["body"].getSubObject(path).normalAt(0.5, 0.5)
    seen = V(*h.view().getViewDirection())
    h.check("C a tapered wall: straight onto it", seen.cross(normal).Length < 1e-4, seen)
    h.check("C ...upright", h.view().getUpDirection()[2] > 0.9 or abs(normal.z) > 0.3)


def d_check():
    seen = V(*h.view().getViewDirection())
    h.check("D two faces: onto the first", seen.cross(turned(V(0, 0, 1))).Length < 1e-4, seen)
    picked = [
        "%s.%s" % (s["post"].Name, n.rsplit(".", 1)[-1])
        for sel in Gui.Selection.getSelectionEx("", 0)
        for n in sel.SubElementNames
    ]
    h.check("D ...both stay selected", picked == [face(top), face(front)], picked)


def e_waits():
    from fission180 import look_at_ui

    h.check("E a body: Look At waits for a click", look_at_ui.waiting())


def e_click():
    h.click_edge(s["body"].Placement.multVec(V(40, 15, 20)))


def e_check():
    from fission180 import look_at_ui

    seen = V(*h.view().getViewDirection())
    onto = [n for n in (V(0, 0, 1), V(1, 0, 0)) if seen.cross(turned(n)).Length < 1e-4]
    h.check("E ...a click on a face's edge: onto a face there", len(onto) == 1, seen)
    h.check("E ...and Look At is done", not look_at_ui.waiting())


def g_look():
    turn_away()
    Gui.runCommand("Fission180_LookAt")


def g_create():
    from fission180 import look_at_ui

    h.check("G Look At waits", look_at_ui.waiting())
    h.ribbon("Create Sketch")
    h.check("G Create Sketch: Look At gives up", not look_at_ui.waiting())


def g_face():
    h.click(s["body"].Placement.multVec(V(35, 5, 20)))


def g_check():
    made = h.in_sketch()
    h.check("G the sketch opens on the face clicked", made is not None)
    if made is not None:
        base = made.getGlobalPlacement().Base - s["body"].Placement.multVec(V(35, 5, 20))
        h.check("G ...lies on it", abs(base.dot(turned(V(0, 0, 1)))) < 1e-6, base)


def f_open():
    from fission180 import sketch_ui

    Gui.Selection.clearSelection()
    sketch_ui.edit_sketch(s["sketch"])


def f_check():
    h.check("F the sketch is open", h.in_sketch() is s["sketch"])
    squarely("F a pick in the open sketch: the sketch", turned(V(0, 0, 1)), turned(V(0, 1, 0)))


def f_leave():
    h.ribbon("Finish Sketch")


def own(sub):
    return lambda: (s["sketch"], sub)


h.run(
    "look_at_selected",
    [
        setup,
        look(in_body(lambda: s["sketch"].Name + ".")),
        a_check,
        look(in_body(lambda: s["sketch"].Name + ".Edge1")),
        b_check,
        look(in_body(lambda: face(wall))),
        c_check,
        look(in_body(lambda: face(top)), in_body(lambda: face(front))),
        d_check,
        look(in_body("")),
        e_waits,
        e_click,
        e_check,
        g_look,
        g_create,
        g_face,
        g_check,
        f_leave,
        f_open,
        look(own("Edge1")),
        f_check,
        look(own("Edge2")),
        f_check,
        look(own("Vertex1")),
        f_check,
        f_leave,
    ],
    paced_by="state",
)
