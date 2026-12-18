# SPDX-License-Identifier: LGPL-2.1-or-later
"""Revolve and Box pushed into ANOTHER body: the Operation list switches to Cut as the
handle goes into it, and the Cut is made in that body; an operation picked by hand stays
(known issue fixed 2026-12-17: they looked only at their own body, so pushed into the block
beside it they stayed New Body or Join). Real drags of the blue handles.

Test setup (code, not the subject): Home, a 10 mm cube at the origin (the active body:
its planes hold the sketches and the box), and Block, a separate body x 30..90, y -20..20,
z -18..2. Two sketches in Home on the XZ plane (y 0), each a 10 x 6 rectangle at z 3..9
(1 mm above Block's top): Ring1 at x 35..45, Ring2 at x 55..65.

Revolve 1: Ring1 and the X axis selected, Revolve. Turned a full turn about the X axis
(2 mm under Block's top) the ring lies 61 % inside Block (by hand: the annulus r 3..9 less
the parts above z 2, 226.2 - 88.4 of 226.2 mm2): Cut, Block under Bodies to Cut (the old
rule looked at Home only: New Body). The angle handle dragged to 40: the ring stays above
Block's top (z 3 cos 40 = 2.3 > 2), touches nothing: New Body. Dragged to 200: Cut again.
FreeCAD's selection takes that drag's release as a click on the revolve's own new face; the
dialog's clock is moved 5 s ahead before it looks at it (a slow preview rebuild, as on CI):
no warning, the click was the handle's. OK: Block lost the ring's piece, Home is 1000 as
before, the revolve is in Block.

Revolve 2: Ring2, the X axis, Revolve: Cut; New Body picked in the list by hand; the
handle dragged to 40 and to 250: New Body stays. OK: a body of its own, Block unchanged.

Box: SOLID > CREATE > Box on the XY plane (Home's), corners (72, -4) and (80, 4) (beyond
the rings): 8 x 8, 10 high (z 0..10, 2 of 10 inside Block): Join (it overlaps Block; the
old rule: New Body). The
height handle dragged to -8 (z -8..0, all in Block): Cut by itself. Join picked by hand,
the handle dragged to -6: Join stays; Cut picked again, OK: Block lost 8 x 8 x 8 = 512,
the box is in Block.
"""

import time as _time

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import primitive_input as pi
from Fission180Tests.gui import revolve_input as ri

V = App.Vector
s = {}
HOME = 1000.0
BLOCK = 60.0 * 40.0 * 20.0


def doc():
    return App.ActiveDocument


def obj(key):
    return doc().getObject(s[key])


def vol(key):
    shape = obj(key).Shape
    return 0.0 if shape.isNull() else shape.Volume


def near(a, b, tol=1e-6):
    return ri.near(a, b, tol)


def invalid():
    return [o.Label for o in doc().Objects if "Invalid" in o.State]


def operation(p):
    return p.operation.currentText() if p is not None else None


# == test setup =====================================================================================
def _sketch(body, x0):
    sk = body.newObject("Sketcher::SketchObject", "Ring")
    plane = [o for o in body.Origin.OutList if getattr(o, "Role", "") == "XZ_Plane"][0]
    sk.AttachmentSupport = [(plane, "")]
    sk.MapMode = "FlatFace"
    pts = [V(x0, 3, 0), V(x0 + 10, 3, 0), V(x0 + 10, 9, 0), V(x0, 9, 0)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        sk.addGeometry(Part.LineSegment(a, b))
    return sk


def new_design():
    from fission180 import primitives

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("AutoOperationInto")
    home = d.addObject("PartDesign::Body", "Home")
    home.Label = "Home"
    xy = [o for o in home.Origin.OutList if getattr(o, "Role", "") == "XY_Plane"][0]
    primitives.make(
        "box", (xy, ""), {"length": 10, "width": 10, "height": 10, "operation": "new_body"}
    )
    block = d.addObject("PartDesign::Body", "Block")
    block.Label = "Block"
    cube = block.newObject("PartDesign::AdditiveBox", "BlockBox")
    cube.Length, cube.Width, cube.Height = 60.0, 40.0, 20.0
    cube.Placement = App.Placement(V(30, -20, -18), App.Rotation())
    s["ring1"] = _sketch(home, 35.0).Name
    s["ring2"] = _sketch(home, 55.0).Name
    d.recompute()
    s["home"], s["block"] = home.Name, block.Name
    s["x_axis"] = [o for o in home.Origin.OutList if getattr(o, "Role", "") == "X_Axis"][0].Name
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", home)
    h.fit()


def setup_done():
    h.check("Home is 1000", near(vol("home"), HOME), vol("home"))
    h.check("Block is 48000", near(vol("block"), BLOCK), vol("block"))
    h.check("nothing broken", not invalid(), invalid())


# == Revolve 1: Cut by itself, dragged out (New Body) and in again (Cut), OK ======================
def r1_start():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc().Name, s["ring1"])
    Gui.Selection.addSelection(doc().Name, s["x_axis"])
    h.ribbon("Revolve")


def r1_open():
    p = ri.panel()
    h.check("Revolve open", p is not None)
    if p is None:
        return
    h.check(
        "Ring1 and the X axis taken",
        len(p.profiles) == 1 and p.axis is not None,
        (p.profiles, p.axis),
    )
    h.check("a full turn, 61 % inside Block: Cut by itself", operation(p) == "Cut", operation(p))
    h.check(
        "Block is under Bodies to Cut",
        s["block"] in (p.bodies_row.touched("cut") or []),
        p.bodies_row.way,
    )
    h.shot("1-revolve-cut")


def r1_drag_out():
    p = ri.panel()
    handle = p.handles.get("angle") if p is not None else None
    h.check("the angle handle is there", handle is not None)
    if handle is not None:
        s["sign"] = 1.0 if handle.angle() >= 0 else -1.0
        ri.drag_handle(handle, 40.0 * s["sign"], steps=40)


def r1_out():
    p = ri.panel()
    if p is None:
        return
    a = abs(p.angle.value())
    h.check("dragged to about 40", 30.0 < a < 50.0, a)
    h.check(
        "above Block's top, touching nothing: New Body", operation(p) == "New Body", operation(p)
    )
    h.check("Block not cut", near(vol("block"), BLOCK), vol("block"))
    handle = p.handles.get("angle")
    if handle is not None:
        ri.drag_handle(handle, 200.0 * s["sign"], steps=40)
        _late_pick(p)


class _Later:
    """The time as the dialog sees it, `ahead` seconds later than it is: a preview rebuild
    that kept the event loop busy that long (a clock the test drives: no wait)."""

    def __init__(self, ahead):
        self.ahead = ahead

    def time(self):
        return _time.time() + self.ahead

    def __getattr__(self, name):
        return getattr(_time, name)


def _late_pick(p):
    """FreeCAD's selection takes the release of a drag as a click on the face under the
    mouse, here the revolve's own new face; the dialog gets to that click only after the
    preview rebuild (CI: once more than 0.6 s later, "That face belongs to this revolve
    itself" at r1_in). The click is made now, right at the release, and the dialog's clock
    then jumps 5 s ahead before the dialog looks at it: a click is judged by when it was
    made."""
    from fission180 import handles3d, revolve_ui

    own = None
    try:
        target = p.target
        for i in range(1, len(target.Shape.Faces) + 1):
            if p._base_face(target, "Face%d" % i) is None:
                own = "Face%d" % i
                break
    except Exception:
        own = None
    h.check("the revolve has a face of its own to click", own is not None)
    if own is None:
        return
    # (the release is through: a handle still held would make any click the handle's)
    h.wait_for(lambda: not any(x.dragging() for x in p.handles.values()), "the drag to end")
    # FreeCAD's selection of that face, told to the dialog as FreeCAD tells it (the dialog's
    # observer by hand, the selection made without it: selecting runs other observers,
    # which may let Qt's timers run, and the dialog then looked at the click at once); then
    # the dialog looks at it with its clock 5 s ahead, here, not in its timer: nothing else
    # can run in between (with the timer, the old code passed 2 runs in 3)
    Gui.Selection.removeObserver(p.observer)
    try:
        Gui.Selection.addSelection(doc().Name, p.target.Name, own)
    finally:
        Gui.Selection.addObserver(p.observer)
    p.observer.addSelection(doc().Name, p.target.Name, own, (0, 0, 0))
    profiles = list(p.profiles)
    clocks = (revolve_ui.time, handles3d.time)
    revolve_ui.time = handles3d.time = _Later(5.0)
    try:
        p._selection_changed()
    finally:
        revolve_ui.time, handles3d.time = clocks
    # (checked at once: a warning said here is gone after the next preview rebuild)
    h.check(
        "the drag's release, looked at late, is no pick: no warning",
        "⚠" not in p.message.text(),
        p.message.text(),
    )
    h.check("... and the profiles stay", list(p.profiles) == profiles, (p.profiles, profiles))


def r1_in():
    p = ri.panel()
    if p is None:
        return
    a = abs(p.angle.value())
    h.check("dragged to about 200", 185.0 < a < 215.0, a)
    h.check("turned into Block again: Cut by itself", operation(p) == "Cut", operation(p))
    h.check("no warning", "⚠" not in p.message.text(), p.message.text())
    s["a1"] = a
    h.task_button("OK")


def r1_made():
    from fission180 import revolve

    h.check("Home is still 1000", near(vol("home"), HOME), vol("home"))
    lost = BLOCK - vol("block")
    h.check("Block lost the ring's piece inside it", 50.0 < lost < 10.0 * 226.2, lost)
    steps = [o for o in ri.revolves() if revolve.owner_body(o) is obj("block")]
    h.check(
        "the revolve is in Block",
        len(steps) == 1,
        [(o.Label, revolve.owner_body(o).Label) for o in ri.revolves()],
    )
    h.check(
        "two bodies, nothing broken",
        len(pi.bodies()) == 2 and not invalid(),
        (pi.bodies(), invalid()),
    )
    s["block1"] = vol("block")


# == Revolve 2: New Body picked by hand stays while the handle is dragged =========================
def r2_start():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc().Name, s["ring2"])
    Gui.Selection.addSelection(doc().Name, s["x_axis"])
    h.ribbon("Revolve")


def r2_open():
    p = ri.panel()
    h.check("Revolve open again", p is not None)
    if p is None:
        return
    h.check("Ring2: Cut by itself", operation(p) == "Cut", operation(p))
    h.check("pick New Body", ui.choose(p.operation, "New Body"))


def r2_drag():
    p = ri.panel()
    handle = p.handles.get("angle") if p is not None else None
    h.check("the angle handle is there", handle is not None)
    if handle is not None:
        s["sign2"] = 1.0 if handle.angle() >= 0 else -1.0
        ri.drag_handle(handle, 40.0 * s["sign2"], steps=40)


def r2_dragged():
    p = ri.panel()
    if p is None:
        return
    h.check("at 40: New Body (picked)", operation(p) == "New Body", operation(p))
    handle = p.handles.get("angle")
    if handle is not None:
        ri.drag_handle(handle, 250.0 * s["sign2"], steps=40)


def r2_kept():
    p = ri.panel()
    if p is None:
        return
    a = abs(p.angle.value())
    h.check("dragged to about 250", 235.0 < a < 265.0, a)
    h.check("into Block: New Body stays, as picked", operation(p) == "New Body", operation(p))
    h.task_button("OK")


def r2_made():
    h.check("three bodies", len(pi.bodies()) == 3, pi.bodies())
    h.check("Block unchanged by the new body", near(vol("block"), s["block1"]), vol("block"))
    h.check("nothing broken", not invalid(), invalid())


# == Box on Home's XY plane, its height dragged into Block ========================================
def b_start():
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", obj("home"))
    pi.menu("Box")


def b_plane():
    pl.click_on_plane(V(15, -15, 0))


def b_corner1():
    p = pi.panel("BoxPanel")
    h.check("placing on Home's XY plane", p is not None and p.state == "place", p and p.state)
    if p is not None and p.ref is not None:
        from fission180 import primitives

        h.check("the plane is Home's", primitives.owner_body(p.ref[0]) is obj("home"), p.ref)
    pl.click_on_plane(V(72, -4, 0))


def b_corner2():
    pl.click_on_plane(V(80, 4, 0))


def b_placed():
    p = pi.panel("BoxPanel")
    if p is None:
        h.check("Box open", False)
        return
    h.check("placed", p.state == "ready", p.state)
    h.check(
        "8 x 8, 10 high",
        (p.length.value(), p.width.value(), p.height.value()) == (8.0, 8.0, 10.0),
        (p.length.value(), p.width.value(), p.height.value()),
    )
    h.check("a quarter in Block: Join (it overlaps Block)", operation(p) == "Join", operation(p))
    handle = p.handles.get("height")
    h.check("the height handle is there", handle is not None)
    if handle is not None:
        pi.drag_handle(handle, -8.0, steps=32)


def b_cut():
    p = pi.panel("BoxPanel")
    if p is None:
        return
    height = p.height.value()
    h.check("dragged down to about -8", -9.0 < height < -7.0, height)
    h.check("all in Block: Cut by itself", operation(p) == "Cut", operation(p))
    h.check("pick Join", ui.choose(p.operation, "Join"))


def b_join_drag():
    p = pi.panel("BoxPanel")
    handle = p.handles.get("height") if p is not None else None
    if handle is not None:
        pi.drag_handle(handle, -6.0, steps=16)


def b_join_kept():
    p = pi.panel("BoxPanel")
    if p is None:
        return
    h.check("Join stays, as picked", operation(p) == "Join", operation(p))
    ui.type_into(p.height.widget, "-8")


def b_cut_again():
    p = pi.panel("BoxPanel")
    if p is None:
        return
    h.check("pick Cut", ui.choose(p.operation, "Cut"))


def b_ok():
    p = pi.panel("BoxPanel")
    if p is None:
        return
    h.check("no warning", "⚠" not in p.message.text(), p.message.text())
    h.task_button("OK")


def b_made():
    from fission180 import primitives

    lost = s["block1"] - vol("block")
    h.check("Block lost 8 x 8 x 8 = 512", near(lost, 512.0, 1e-5), lost)
    h.check("Home is still 1000", near(vol("home"), HOME), vol("home"))
    boxes = [o for o in doc().Objects if o.TypeId == "PartDesign::SubtractiveBox"]
    h.check(
        "the box is a Cut in Block",
        len(boxes) == 1 and primitives.owner_body(boxes[0]) is obj("block"),
        [(o.Label, primitives.owner_body(o).Label) for o in boxes],
    )
    h.check("nothing broken", not invalid(), invalid())
    h.shot("2-box-cut")


STEPS = [
    new_design,
    setup_done,
    r1_start,
    r1_open,
    r1_drag_out,
    r1_out,
    r1_in,
    r1_made,
    r2_start,
    r2_open,
    r2_drag,
    r2_dragged,
    r2_kept,
    r2_made,
    b_start,
    b_plane,
    b_corner1,
    b_corner2,
    b_placed,
    b_cut,
    b_join_drag,
    b_join_kept,
    b_cut_again,
    b_ok,
    b_made,
]

h.run("auto_operation_into", STEPS, paced_by="state")
