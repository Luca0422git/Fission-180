# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole project in the window: a chair's leg on its plate, with a foot that turns (project_steps, joints_steps).

A  Change Parameters: long = 400. Three components, each from a sketch: a plate 100 x 100 x 18, a leg that gets
   thinner by 1 degree (a frustum, by hand), a foot of 24 x 6.
B  J: the leg's thick end on the underside of the plate (Rigid), the foot under the leg (Revolute, turns).
   Where each stands, by hand; nothing overlaps.
C  STEP: three solids where they stand; 3MF of all; a photo.
D  Saved, closed, opened; long 400 -> 450: the leg grows down and the foot goes along.
E  A drawing of the whole, as high as it is.
"""

import math

import FreeCAD as App

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import project_steps as ps
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s
V = App.Vector
TAN = math.tan(math.radians(1))


def leg(long):
    a, c = 20.0, 20.0 - long * TAN
    return math.pi * long / 3 * (a * a + a * c + c * c)


PLATE, FOOT = 100 * 100 * 18.0, math.pi * 144 * 6


def a_start():
    b.start("project-leg")
    b.new_design()
    b.save_as_new("Leg")


def part(name, frame, draw, inside, height, taper=None):
    """Steps: a sketch on the ground, its outline, extruded as a component of its own, named."""

    def sketch():
        p.begin(name)
        p.plane("XY")
        p.frame(*frame)
        draw()
        p.key("escape")
        p.finish()

    def pull():
        p.key("e")
        if not b.panel().profiles:
            p.on_part(*inside, 0)
        p.operation("New Component")
        if taper is not None:
            from Fission180Tests.gui import blend_steps as bl

            bl.type_into(b.panel().taper.widget, taper)
        h.caught_up(b.panel())
        b.field(b.panel().distance.widget, height)
        h.caught_up(b.panel())
        h.shot(name)
        h.task_button("OK")
        p.end()

    return [sketch, ps.step(pull, lambda: b.panel() is None, "%s is made" % name, 60),
            ps.step(lambda: cs.click_radio("Leg"), lambda: cs.active_component() is None, "the design is active")]  # fmt: skip


def square():
    p.key("r")
    p.exact(-100, -100)
    p.exact(0, 0)


def round_(x, y, d):
    def draw():
        p.key("c")
        p.exact(x, y)
        p.typed("%g\n" % d)

    return draw


def boxes():
    """{part: (exact volume, box)} by their volumes' order: foot, plate, leg."""
    from fission180 import bodies

    found = []
    for o in App.ActiveDocument.Objects:
        if o.TypeId == "PartDesign::Body" and not o.Shape.isNull() and o.Shape.Solids:
            shape = bodies.global_shape(o)
            found.append((shape.Volume, shape.optimalBoundingBox(False, False), shape))
    return sorted(found, key=lambda x: x[0])


def a_made():
    foot, plate, stick = [x[0] for x in sorted(boxes(), key=lambda x: x[0])][:3]
    want = sorted((FOOT, PLATE, leg(400)))
    h.check("A: three parts by hand", all(abs(a / c - 1) < 1e-6 for a, c in zip((foot, plate, stick), want)),
            ((foot, plate, stick), want))  # fmt: skip
    b.say_nothing_wrong("A")


def joint(first, second, kind, look_one, look_two):
    """Steps: J, a click near one place, the view turned, a click near the other, the type, OK."""

    def press():
        j.press_j()

    def one():
        fb.look_from(look_one)
        h.click(V(*first()))

    def two():
        fb.look_from(look_two)
        h.click(V(*second()))

    def motion():
        if kind != "Rigid":
            j.click_tab(j.panel(), "Motion")
            j.choose_type(j.panel(), kind)

    def done():
        h.shot("joint %s" % kind)
        j.ok()

    return [ps.step(press, lambda: j.panel() is not None, "the Joint dialog"),
            ps.step(one, lambda: j.panel().picks["comp1"] is not None, "the first component is taken"),
            ps.step(two, lambda: len(s["joints"]) < len(j.joint_list()) or bool(j.joint_list()), "the joint"),
            motion, ps.step(done, lambda: j.panel() is None, "the dialog closed")]  # fmt: skip


def count():
    s["joints"] = list(j.joint_list())


def stand(long):
    """Plate from 0 to 18, the leg from 0 down, the foot under it, all on the plate's middle."""
    def look():
        found = {"foot": None, "plate": None, "leg": None}
        for volume, box, _shape in boxes():
            for name, want in (("foot", FOOT), ("plate", PLATE), ("leg", leg(long))):
                if abs(volume / want - 1) < 1e-5:
                    found[name] = box
        if not h.check("the three parts are there", all(found.values()), [x[0] for x in boxes()]):
            return
        base = found["plate"].ZMin
        top, bottom = found["leg"].ZMax - base, found["leg"].ZMin - base
        h.check("the leg hangs under the plate", abs(top) < 1e-4 and abs(bottom + long) < 1e-4, (top, bottom))
        h.check("the foot under the leg", abs(found["foot"].ZMax - base + long) < 1e-4
                and abs(found["foot"].ZMin - base + long + 6) < 1e-4, (found["foot"].ZMin, found["foot"].ZMax))
        middle = found["plate"].Center
        h.check("on the middle of the plate", all(abs(found[n].Center.x - middle.x) < 1e-3
                and abs(found[n].Center.y - middle.y) < 1e-3 for n in ("leg", "foot")))  # fmt: skip
        shapes = [x[2] for x in boxes()]
        shared = sum(a.common(c).Volume for i, a in enumerate(shapes) for c in shapes[i + 1:])
        h.check("nothing overlaps", shared < 1e-6, shared)
        b.say_nothing_wrong("%g long" % long)
        h.fit()
        h.shot("leg %g" % long)

    return look


def c_files():
    from fission180 import exchange, export

    exchange.export_cad(App.ActiveDocument, "step", ps.out("leg.step"))
    got, want = ps.step_volumes(ps.out("leg.step")), sorted((FOOT, PLATE, leg(400)))
    h.check("C: three solids in the STEP", len(got) == 3 and all(abs(a / c - 1) < 1e-5 for a, c in zip(got, want)),
            (got, want))  # fmt: skip
    import Part

    shape = Part.Shape()
    shape.read(ps.out("leg.step"))
    h.check("C: standing as in the design", abs(shape.optimalBoundingBox(False, False).ZLength - 424) < 1e-4)
    export.export_mesh_files(App.ActiveDocument, export.exportable_bodies(App.ActiveDocument), "3MF", ps.out("leg.3mf"))
    got = ps.print_volumes(ps.out("leg.3mf"))
    h.check("C: three parts in the 3MF", len(got) == 3 and all(abs(a / c - 1) < 5e-3 for a, c in zip(got, want)),
            (got, want))  # fmt: skip


def e_sheet(view):
    wide, high = ps.extent(view)
    h.check("E: the sheet shows the whole", abs(high - 474) < 0.05 and abs(wide - 100) < 0.05, (wide, high))


thick_end = lambda: (201, 51, 0)  # noqa: E731
under_plate = lambda: (-49, -49, 0)  # noqa: E731
foot_top = lambda: (301, 51, 6)  # noqa: E731


def thin_end():
    """The leg's thin end, where it stands now."""
    box = next(x[1] for x in boxes() if abs(x[0] / leg(400) - 1) < 1e-5)
    return box.Center.x + 1, box.Center.y + 1, box.ZMin


h.run(
    "project_chair_leg",
    [a_start]
    + ps.new_parameters(("long", "mm", "400"))
    + part("Plate", (-120, -120, 20, 20), square, (-50, -50), "18")
    + part("Leg", (170, 20, 230, 80), round_(200, 50, 40), (200, 50), "long", "-1")
    + part("Foot", (280, 30, 320, 70), round_(300, 50, 24), (300, 50), "6")
    + [a_made, count]
    + joint(thick_end, under_plate, "Rigid", "below", "below")
    + [count]
    + joint(foot_top, thin_end, "Revolute", "viewIsometric", "below")
    + [stand(400), c_files]
    + ps.picture("leg.png")
    + ps.reopened("Leg")
    + [stand(400)]
    + ps.change_parameter("long", "450")
    + [stand(450)]
    + ps.drawing("E", e_sheet, orientation="Front", sheet="A3", scale="1:5"),
    paced_by="state",
)
