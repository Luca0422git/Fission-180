# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole project in the window: a sculpted game controller half with bosses and a lid (project_steps, form_steps).

A  A sketch with two points for the screws. Create Form: a Box of 140 x 80 x 40, 4 x 2 x 2 faces, mirrored left and
   right; a grip pulled towards the hands: the other follows. Finish Form.
B  Split Body with the XY plane: two halves, each half of the whole. A Shell of 2 mm in each, open at the cut: what is
   left, by the volume of the form 2 mm further in.
C  Boss on the two points: a screw's boss in the lid and its thread in the lower half: rings by hand in a cut 5 mm
   from the parting plane; both halves whole and in nothing.
D  STEP and 3MF read back, a photo.
E  Saved, closed, opened; the form opened again, the grip pulled further: halves, walls and bosses follow; nothing red.
F  A drawing from above.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import plastic_steps as pls
from Fission180Tests.gui import project_steps as ps
from Fission180Tests.gui import stranger_input as p
from Fission180Tests.gui import timeline_input as ti

b.beginner()
s = b.s
V = App.Vector
SCREW = 50.0


def exact(shape):
    from fission180 import volume_exact

    return sum(volume_exact.volume(x) for x in shape.Solids)


def halves():
    """(lower, lid): the design's two bodies by their place."""
    from fission180 import bodies

    found = [o for o in bodies.solid_bodies(App.ActiveDocument)]
    return sorted(found, key=lambda o: o.Shape.BoundBox.Center.z)


def whole():
    return f.steps_made()[0].Shape


def a_start():
    b.start("project-controller")
    b.new_design()
    b.save_as_new("Controller")


def a_points():
    p.begin("Screws")
    p.plane("XY")
    p.frame(-70, -40, 70, 40)
    p.menu("CREATE", "Point")
    p.exact(-SCREW, 0)
    p.exact(SCREW, 0)
    p.key("escape")
    p.finish()
    p.end()


def a_open():
    h.ribbon("Create Form")


def a_mirror():
    f.session().clear()
    h.fit()
    bs.menu("SYMMETRY", "Mirror - Internal")


def a_left():
    f.click("faces", f.nearest("faces", -17, -20, 20))


def a_right():
    f.click("faces", f.nearest("faces", 17, -20, 20))


def ok():
    h.task_button("OK")


def edit():
    f.session().clear()
    h.ribbon("Edit Form")


def grip(y, mm):
    """Steps: the grip's middle edge, on the left, pulled this far towards the hands; OK."""

    def pick():
        h.check("A: it is mirrored", f.cage().symmetry, f.cage().symmetry)
        f.click("points", f.nearest("points", -70, y, 0))

    def pull():
        f.drag_arrow(1, mm)

    return [pick, pull, ok]


def finish_form():
    h.ribbon("Finish Form")


def a_made():
    shape = whole()
    s["form"] = exact(shape)
    left = shape.common(__import__("Part").makeBox(200, 400, 200, V(-200, -200, -100)))
    h.check("A: left and right alike", abs(left.Volume * 2 / s["form"] - 1) < 1e-5, (left.Volume, s["form"]))
    points, facets = shape.tessellate(0.02)
    rough = sum(points[i].dot(points[j].cross(points[k])) for i, j, k in facets) / 6.0
    h.check("A: the volume, and that of its triangles", abs(rough / s["form"] - 1) < 1e-3, (s["form"], rough))
    p.note("form %.0f mm3, %s" % (s["form"], shape.BoundBox))
    h.fit()
    h.shot("form")
    b.say_nothing_wrong("A")


def b_split():
    Gui.Selection.clearSelection()
    h.ribbon("Split Body")


def b_body():
    h.click(V(0, 0, whole().BoundBox.ZMax))


def b_plane():
    pl.click_square("XY_Plane")


def b_two():
    got = [exact(o.Shape) for o in halves()]
    h.check("B: two halves of the whole", len(got) == 2 and all(abs(x * 2 / s["form"] - 1) < 1e-5 for x in got),
            (got, s["form"]))  # fmt: skip


def shell(hide, show, view):
    """Steps: the other half hidden with its eye, a Shell of 2 mm open at the cut."""

    def eyes():
        labels = [o.Label for o in halves()]
        if show is not None:
            ti.click_eye(labels[show])
        ti.click_eye(labels[hide])
        fb.look_from(view)
        Gui.Selection.clearSelection()
        h.ribbon("Shell")

    def pick():
        h.click(V(3, 3, 0))

    pick.timeout_s = 120  # (the Shell of a sculpted half is computed from the click on: over 30 s on a busy machine)

    def wall():
        h.shot("shell %s" % view)
        panel = bl.active_panel()
        h.check("B: the cut is picked", len(panel.names()) == 1, panel.names())
        bl.type_into(bl.task_spinboxes()[0], "2")
        h.caught_up(panel)
        ok()

    return [ps.step(eyes, lambda: bl.active_panel() is not None, "the Shell dialog"), pick,
            ps.step(wall, lambda: bl.active_panel() is None, "the Shell", 120)]  # fmt: skip


def walls(where):
    """What each half holds: half the form 2 mm further in, as the kernel moves its faces."""
    form = exact(whole())
    inside = exact(whole().Solids[0].makeOffsetShape(-2.0, 1e-4, False, False, 0, 2, False))
    return (form - inside) / 2


def b_shelled():
    ti.click_eye(halves()[0].Label)
    want, got = walls("B"), [exact(o.Shape) for o in halves()]
    h.check("B: the walls of both", all(abs(x / want - 1) < 5e-3 for x in got), (got, want))
    s["walls"] = got
    b.say_nothing_wrong("B")
    p.note("walls %.0f and %.0f mm3" % tuple(got))


def c_open():
    pls.plastic_tab()
    Gui.Selection.clearSelection()
    h.ribbon("Boss")


def c_row():
    h.check("C: the sketch's row clicked", pls.click_row("Sketch 1"))


def c_ok():
    panel = pls.boss_panel()
    pls.settle(panel)
    h.check("C: two points", len(panel.refs) == 2, panel.refs)
    h.check("C: no word of trouble", not panel.message.text(), panel.message.text())
    p.note("bosses: %s" % panel.bodies_label.text())
    h.shot("boss")
    ok()


def ring(shape, x, z):
    """Area of the material within 8 mm of a screw's axis, cut at height z."""
    import Part

    disc = Part.Face(Part.Wire(Part.makeCircle(8, V(x, 0, z))))
    return shape.common(disc).Area


def bosses(where):
    lower, lid = halves()
    tan = math.tan(math.radians(1))
    # (plastic_steps' sums: the thread's side starts 0.05 under the plane, 7.5 wide, its hole 2.4; the
    # head's side is 10 wide with 6.5 for the screw's head; both a degree wider with every mm)
    for x in (-SCREW, SCREW):
        got = ring(lower.Shape, x, -5), ring(lid.Shape, x, 5)
        want = [math.pi * ((r + (5 - at) * tan) ** 2 - bore**2) for r, at, bore in ((3.75, 0.05, 1.2), (5.0, 0.05, 3.25))]
        h.check("%s: rings by hand at %g" % (where, x), all(abs(a - c) < 0.01 for a, c in zip(got, want)), (got, want))
    h.check("%s: two whole halves" % where, all(o.Shape.isValid() and len(o.Shape.Solids) == 1 for o in (lower, lid)))
    shared = lower.Shape.common(lid.Shape).Volume
    h.check("%s: neither is in the other" % where, shared < 1e-6, shared)
    loose = max(v.Tolerance for o in (lower, lid) for v in o.Shape.Vertexes)
    h.check("%s: the corners are as exact as they were" % where, loose < 1e-3, loose)
    b.say_nothing_wrong(where)


def c_made():
    bosses("C")
    s["done"] = [exact(o.Shape) for o in halves()]
    h.check("C: both got material", all(a > c + 50 for a, c in zip(s["done"], s["walls"])), (s["done"], s["walls"]))
    fb.look_from("below")
    h.shot("below")
    h.fit()


def d_files():
    from fission180 import exchange, export

    doc = App.ActiveDocument
    exchange.export_cad(doc, "step", ps.out("controller.step"))
    export.export_mesh_files(doc, export.exportable_bodies(doc), "3MF", ps.out("controller.3mf"))
    want = sorted(s["done"])
    for got, off in ((ps.step_volumes(ps.out("controller.step")), 1e-3),
                     (ps.print_volumes(ps.out("controller.3mf")), 5e-3)):  # fmt: skip
        h.check("D: two halves read back", len(got) == 2 and all(abs(a / c - 1) < off for a, c in zip(got, want)),
                (got, want))  # fmt: skip


def e_again():
    got = [exact(o.Shape) for o in halves()]
    h.check("E: opened as it was", all(abs(a / c - 1) < 1e-6 for a, c in zip(got, s["done"])), (got, s["done"]))
    bs.timeline_double_click(f.steps_made()[0])


def e_followed():
    now = exact(whole())
    h.check("E: the form grew", now > s["form"] + 500, (s["form"], now))
    bosses("E")
    want, got = walls("E"), [exact(o.Shape) for o in halves()]
    more = [a - c for a, c in zip(s["done"], s["walls"])]
    h.check("E: the walls followed", all(abs((x - m) / want - 1) < 1e-2 for x, m in zip(got, more)), (got, more, want))
    h.fit()
    h.shot("longer grips")


def f_sheet(view):
    box = whole().optimalBoundingBox(False, False)
    wide, high = ps.extent(view)
    h.check("F: the sheet shows it from above", abs(wide - box.XLength) < 0.1 and abs(high - box.YLength) < 0.1,
            (wide, high, box))  # fmt: skip


in_form = lambda: f.session() is not None  # noqa: E731
h.run(
    "project_controller",
    [a_start, a_points, ps.step(a_open, in_form, "the FORM tab")]
    + f.make("Box", {"length": 140.0, "width": 80.0, "height": 40.0, "direction": "Symmetric", "length_faces": 4})
    + [a_mirror, a_left, a_right, ok, edit] + grip(-40, -30)
    + [ps.step(finish_form, lambda: not in_form(), "the form is finished", 120), a_made]
    + [b_split, b_body, b_plane, ps.step(ok, lambda: bs.panel() is None, "Split Body closed"), b_two]
    + shell(1, None, "viewTop") + shell(0, 1, "viewBottom") + [b_shelled]
    + [ps.step(c_open, lambda: pls.boss_panel() is not None, "the Boss dialog"), c_row,
       ps.step(c_ok, lambda: pls.boss_panel() is None, "the bosses", 120), c_made, d_files]
    + ps.picture("controller.png")
    + ps.reopened("Controller")
    + [ps.step(e_again, in_form, "the form is open again"), edit] + grip(-70, -15)
    + [ps.step(finish_form, lambda: not in_form(), "the form is finished", 200), e_followed]
    + ps.drawing("F", f_sheet, sheet="A3"),
    paced_by="state",
)  # fmt: skip
