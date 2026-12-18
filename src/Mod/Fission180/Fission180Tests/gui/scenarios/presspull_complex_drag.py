# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull on complex shapes with real drags (known issue "work in progress on complex
shapes", removed with this fix). Only real input: Q, clicks on faces, the arrow dragged with
the button held at a hand's pace, OK.

A  A body 40 x 30 x 20 with every edge rounded 4 mm (a base feature, as an imported or
   direct-edited part: no fillet step to edit). Q, the top face, the arrow dragged up: the
   live picture follows, the exact solid comes when the mouse rests: the rounds are kept, the
   part is the box of the new height with every edge rounded 4 (volume worked out by hand,
   26 faces, as before the drag). OK: the same solid stays.
B  A block 40 x 40 whose top is an arch drawn as a spline (a freeform face). Q, the arch,
   the arrow dragged down into the part: the arch moves along its normals, the upright sides
   are trimmed to meet it (volume worked out by hand: the arch is a circle of radius 50, its
   offset the circle of radius 50 + d), 6 faces, no step. OK.
C  A plate 100 x 80 x 5 with 20 round bosses (r3, 5 high) whose top edges are rounded 1 mm.
   Q, the 20 boss tops clicked one by one, the arrow dragged up: every boss grows by the
   distance with its round kept (pi 3^2 d each), the face count stays. OK.
D  A cylinder r10 h10 with a half ball on top (a revolve: the ball is tangent to the
   cylinder). Q, the ball, the arrow dragged up: the ball grows round the same centre and the
   cylinder goes on up along its own surface until it meets it (Fusion assumption: a face that
   stays is extended along its own surface; volume worked out by hand), 3 faces. OK.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}


def panel():
    from fission180 import presspull_ui

    p = presspull_ui.PressPullPanel.last
    return p if p is not None and not p._closed else None


def new_body(name, shape):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    holder = doc.addObject("Part::Feature", name + "Shape")
    holder.Shape = shape
    body.BaseFeature = holder
    doc.recompute()
    try:
        Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
    except Exception:
        pass
    s["body"] = body
    s["faces"] = len(shape.Faces)
    Gui.SendMsgToActiveView("ViewFit")
    h.fit()
    h.check("%s: the part" % name, body.Shape.isValid(), body.Shape.Volume)


def drag(along, name):
    p = panel()
    if p is None or p.dragger is None:
        h.check("%s: the arrow" % name, False)
        return
    dragger = p.dragger
    head = a.head_point(dragger)
    s["samples"] = []

    def sample(_index):
        q = panel()
        if q is not None:
            s["samples"].append(q.field.value())

    s["drag"] = a.HeldDrag(
        h.screen_point(head),
        h.screen_point(head + dragger.direction * along),
        moves=25,
        every_ms=40,
        sample=sample,
    )
    s["drag"].run()


def dragged(name, want, faces=None):
    """After the drag: a distance was taken, the live value followed the mouse, the exact
    solid is `want(d)` (a hand-worked volume) with `faces` faces, no step note."""
    p = panel()
    if p is None:
        h.check("%s: the dialog is still open" % name, False)
        return
    d = p.field.value()
    s["d"] = d
    h.check("%s: the arrow moved the distance" % name, abs(d) > 0.3, d)
    h.check(
        "%s: the value followed the mouse" % name,
        len(set(round(v, 2) for v in s["samples"])) > 3,
        s["samples"][:8],
    )
    shape = h.body().Shape
    h.check("%s: a valid solid" % name, shape.isValid())
    h.check(
        "%s: volume worked out by hand" % name,
        b.close(shape.Volume, want(d)),
        (shape.Volume, want(d), d),
    )
    if faces is not None:
        h.check("%s: %d faces" % (name, faces), len(shape.Faces) == faces, len(shape.Faces))
    h.check("%s: no error, no step" % name, p.message.text() == "", p.message.text())
    h.shot("%s-dragged" % name)


def ok_kept(name, want, faces=None):
    h.check("%s: OK closed the dialog" % name, panel() is None and not Gui.Control.activeDialog())
    shape = h.body().Shape
    h.check(
        "%s: the result stays" % name,
        shape.isValid() and b.close(shape.Volume, want(s["d"])),
        (shape.Volume, want(s["d"])),
    )
    if faces is not None:
        h.check(
            "%s: %d faces after OK" % (name, faces), len(shape.Faces) == faces, len(shape.Faces)
        )


# -- A: every edge rounded ----------------------------------------------------------------------
def rounded_box(a_, b_, c_, r):
    x, y, z = a_ - 2 * r, b_ - 2 * r, c_ - 2 * r
    return (
        x * y * z
        + 2 * r * (x * y + x * z + y * z)
        + math.pi * r * r * (x + y + z)
        + 4.0 / 3.0 * math.pi * r**3
    )


def want_a(d):
    return rounded_box(40, 30, 20 + d, 4)


def a_part():
    box = Part.makeBox(40, 30, 20)
    new_body("RoundedBox", box.makeFillet(4, box.Edges))


def q():
    h.click_empty()
    h.press("q")


def a_click_top():
    h.fit()
    h.click(V(20, 15, 20))


def a_picked():
    p = panel()
    h.check("A: the top face picked", p is not None and len(p.names) == 1, p and p.names)


def a_drag():
    drag(6.0, "A")


def a_dragged():
    dragged("A", want_a, 26)


def ok():
    h.task_button("OK")


def a_ok():
    ok_kept("A", want_a, 26)


# -- B: a freeform arch ------------------------------------------------------------------------------
def arch_volume(radius):
    def integral(rr):
        f = (
            lambda x: (x * math.sqrt(rr * rr - x * x) + rr * rr * math.asin(x / rr)) / 2.0
        )  # noqa: E731
        return f(20.0) - f(-20.0)

    return 40.0 * (integral(radius) - 30.0 * 40.0)


def want_b(d):
    return arch_volume(50.0 + d)


def b_part():
    r, c = 50.0, -30.0
    end = c + math.sqrt(r * r - 400.0)
    arc = Part.Arc(V(0, 0, end), V(20, 0, c + r), V(40, 0, end))
    wire = Part.Wire(
        [
            Part.makeLine(V(0, 0, 0), V(40, 0, 0)),
            Part.makeLine(V(40, 0, 0), V(40, 0, end)),
            arc.toBSpline().toShape(),
            Part.makeLine(V(0, 0, end), V(0, 0, 0)),
        ]
    )
    new_body("Arch", Part.Face(wire).extrude(V(0, 40, 0)))
    top = [f for f in s["body"].Shape.Faces if f.CenterOfMass.z > 10.0]
    h.check(
        "B: the top is freeform",
        len(top) == 1 and type(top[0].Surface).__name__ not in ("Plane", "Cylinder"),
    )


def b_click_top():
    h.fit()
    h.click(V(20, 20, 20))


def b_picked():
    p = panel()
    h.check("B: the arch picked", p is not None and len(p.names) == 1, p and p.names)


def b_drag():
    drag(-6.0, "B")


def b_dragged():
    dragged("B", want_b, 6)


def b_ok():
    ok_kept("B", want_b, 6)


# -- C: 20 rounded bosses ---------------------------------------------------------------------------
BOSSES = [(10 + 20 * i, 10 + 20 * j) for i in range(5) for j in range(4)]


def plate_with_bosses():
    plate = Part.makeBox(100, 80, 5)
    bosses = [Part.makeCylinder(3, 5, V(x, y, 5)) for x, y in BOSSES]
    solid = plate.fuse(bosses[0].multiFuse(bosses[1:])).removeSplitter()
    tops = [
        e
        for e in solid.Edges
        if type(e.Curve).__name__ == "Circle" and abs(e.Vertexes[0].Point.z - 10) < 1e-6
    ]
    return solid.makeFillet(1, tops)


def want_c(d):
    return s["volume_c"] + len(BOSSES) * math.pi * 9 * d


def c_part():
    shape = plate_with_bosses()
    s["volume_c"] = shape.Volume
    new_body("Bosses", shape)


def c_clicks():
    h.fit()
    for x, y in BOSSES:
        h.click(V(x, y, 10))


def c_picked():
    p = panel()
    h.check("C: the 20 boss tops picked", p is not None and len(p.names) == 20, p and p.names)


def c_drag():
    drag(4.0, "C")


def c_dragged():
    dragged("C", want_c, s["faces"])


def c_ok():
    ok_kept("C", want_c, s["faces"])


# -- D: a dome on a cylinder ------------------------------------------------------------------------
def want_d(d):
    r = 10.0 + d
    top = 10.0 + math.sqrt(r * r - 100.0)
    cap = 10.0 + r - top
    return math.pi * 100.0 * top + math.pi * cap * cap * (3 * r - cap) / 3.0


def d_part():
    wire = Part.Wire(
        [
            Part.makeLine(V(0, 0, 0), V(10, 0, 0)),
            Part.makeLine(V(10, 0, 0), V(10, 0, 10)),
            Part.Arc(
                V(10, 0, 10),
                V(10 * math.cos(math.pi / 4), 0, 10 + 10 * math.sin(math.pi / 4)),
                V(0, 0, 20),
            ).toShape(),
            Part.makeLine(V(0, 0, 20), V(0, 0, 0)),
        ]
    )
    dome = Part.Face(wire).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    if dome.ShapeType != "Solid":
        dome = Part.Solid(Part.Shell(dome.Faces))
    new_body("Dome", dome)


def d_click_ball():
    h.fit()
    # a point of the ball facing the isometric camera
    eye = V(1, -1, 1).normalize()
    h.click(V(0, 0, 10) + eye * 10.0)


def d_picked():
    p = panel()
    h.check("D: the ball picked", p is not None and len(p.names) == 1, p and p.names)


def d_drag():
    drag(5.0, "D")


def d_dragged():
    dragged("D", want_d, 3)


def d_ok():
    ok_kept("D", want_d, 3)


h.run(
    "presspull_complex_drag",
    [
        a_part,
        q,
        a_click_top,
        a_picked,
        a_drag,
        a_dragged,
        ok,
        a_ok,
        b_part,
        q,
        b_click_top,
        b_picked,
        b_drag,
        b_dragged,
        ok,
        b_ok,
        c_part,
        q,
        c_clicks,
        c_picked,
        c_drag,
        c_dragged,
        ok,
        c_ok,
        d_part,
        q,
        d_click_ball,
        d_picked,
        d_drag,
        d_dragged,
        ok,
        d_ok,
    ],
    paced_by="state",
)
