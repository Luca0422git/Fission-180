# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two picked edges that meet at a corner: the dialog's limit is the one for both together,
its preview is the one fillet OK makes, and a refusal says the edges do not fit together at
that corner (Luca, 2026-12-15: a triangular prism on a cylinder's top, its corner 2 mm inside
the rim; its vertical edge and its foot each took 3.59 mm alone, together only 1.97 mm; the
dialog previewed both at 3.59, each round drawn on its own and cut flat at the shared corner,
and the refusal read "1 of the 2 edges cannot be rounded"). Only real input.

A cylinder of radius 24, 10 high; on its top a triangular prism 10 high, its corner A at
(22, 0), 2 mm inside the rim, its foot A-B along y (6 long) on the face x = 22 that looks at
the rim, its third corner at (16, 0). F; the vertical edge at A and the foot A-B picked (an
outside edge and an inside corner meeting at A, where the other foot, unpicked, ends too).
Each takes a bigger round on its own than the two together.

  * no live picture is drawn for these picks (two bands cut flat at A looked like a round
    that fits): the exact solid shows each time the value rests;
  * the arrow dragged far: held at the largest radius that fits both together, L; the blue
    note says so, no red text; the preview is OpenCASCADE's one fillet of both edges at L
    (the corner blended), 0.01 mm more refused by it;
  * a size each edge takes alone but not together, typed and OK at once: held at L and made
    at L, the one fillet of both;
  * the same size as a parameter (not held: a formula is never rewritten): the refusal says
    the edges meet at a corner where it does not fit together although each takes it alone,
    with the largest that fits, never "1 of the 2 edges cannot be rounded"."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
A = V(22, 0, 10)
B = V(22, 6, 10)
C = V(16, 0, 10)
TOP = 10.0
VERT_AT = V(22, 0, 15)  # the middle of the vertical edge at A
FOOT_AT = V(22, 3, 10)  # the middle of the foot A-B


def cylinder(sketch):
    h.draw_circle(sketch, 0, 0, 24)


def panel():
    return b.blend_panel()


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def red(p):
    return p.message.text() if p is not None else ""


def fillets():
    from fission180 import fillet_sets

    return [o for o in h.body().Group if o.TypeId == "PartDesign::Fillet" or fillet_sets.is_sets(o)]


def radius_of(step):
    from fission180 import fillet_sets

    if fillet_sets.is_sets(step):
        return float(fillet_sets.read_spec(step)["sets"][0]["radius"])
    return step.Radius.Value


def one_fillet(r):
    """The volume of OpenCASCADE's ONE fillet of both picked edges at r on the part before
    the step (None when it refuses): the corner where they meet blended, as OK makes it."""
    shape = s["base"]
    try:
        edges = [shape.getElement(n) for n in s["picks"]]
        result = shape.makeFillet(r, edges)
        if result.isNull() or not result.isValid() or len(result.Solids) != 1:
            return None
        return result.Volume
    except Exception:
        return None


def fits(refs, r):
    from fission180 import blend, fillet_robust

    p = panel()
    fillet_robust.reset()
    try:
        blend.check_build("fillet", p.info, refs, {"radius": r})
        return True
    except blend.BlendError:
        return False


# -- the part -----------------------------------------------------------------------------------
def cylinder_made():
    v = h.solid_volume()
    h.check("the cylinder", b.close(v, math.pi * 24 * 24 * TOP), v)


def create_sketch_on_top():
    Gui.Selection.clearSelection()
    h.fit()
    h.ribbon("Create Sketch")


def click_top():
    h.fit()
    h.click(V(-8, -14, TOP))


def draw_triangle():
    sk = h.in_sketch()
    if not h.check("a sketch is open on the cylinder's top", sk is not None):
        return
    normal = sk.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
    h.check("it lies on the top face", abs((A - sk.getGlobalPlacement().Base).dot(normal)) < 1e-6)
    import Part

    points = [V(*h.to_sketch(sk, p), 0) for p in (A, B, C)]
    for i in range(3):
        sk.addGeometry(Part.LineSegment(points[i], points[(i + 1) % 3]))
    App.ActiveDocument.recompute()


def finish_sketch():
    h.ribbon("Finish Sketch")


def extrude():
    h.fit()
    h.press("e")


def extrude_distance():
    p = b.active_panel()
    field = getattr(getattr(p, "distance", None), "widget", None)
    if h.check("the Extrude dialog", field is not None):
        b.type_into(field, "10")


def extrude_ok():
    h.task_button("OK")


def prism_made():
    v = h.solid_volume()
    h.check("the prism joined on top", b.close(v, math.pi * 24 * 24 * TOP + 18 * 10), v)
    h.check("one solid", len(h.body().Shape.Solids) == 1)
    s["v0"] = v


# -- the fillet ---------------------------------------------------------------------------------
def fillet_start():
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


def pick_vertical():
    h.click_edge(VERT_AT)


def pick_foot():
    h.click_edge(FOOT_AT)


def picked():
    p = panel()
    if not h.check("Fillet with two picks", p is not None and len(p.refs) == 2, p and p.refs):
        return
    s["picks"] = list(p.refs)
    s["base"] = p.info.shape
    shape = s["base"]
    edges = [shape.getElement(n) for n in p.refs]
    ends = [{tuple(round(c, 6) for c in v.Point) for v in e.Vertexes} for e in edges]
    h.check("they meet at the corner A", tuple(round(c, 6) for c in A) in ends[0] & ends[1], ends)
    h.check("Tangent Chain on", p.chain.isChecked())
    h.check(
        "no live picture of two bands cut flat at the corner",
        p._live_overlay() is None,
        p._live_failed is not None,
    )
    # each edge takes 1.2 mm alone; the two together do not
    h.check("the vertical edge alone takes 1.2 mm", fits(s["picks"][:1], 1.2))
    h.check("the foot alone takes 1.2 mm", fits(s["picks"][1:], 1.2))
    h.check("both together do not", not fits(s["picks"], 1.2))


def drag_far():
    p = panel()
    if p is None or not p.arrows:
        h.check("an arrow to drag", False)
        return
    dragger, spot, _origin, direction = p.arrows[0]
    head = a.head_point(dragger)
    grow = direction * (-1.0 if spot.get("per_unit", 1.0) < 0 else 1.0)
    s["drag"] = a.HeldDrag(
        h.screen_point(head), h.screen_point(head + grow * 8.0), moves=30, every_ms=40, hold_ms=400
    )
    s["drag"].run()


def dragged():
    p = panel()
    if p is None:
        h.check("the dialog after the drag", False)
        return
    r = p.radius.value()
    s["limit"] = r
    h.check("held at a radius under the 1.2 mm each edge takes alone", 0.1 < r < 1.2, r)
    h.check("the blue note", note(p) == "Largest that fits here: %.2f mm" % r, note(p))
    h.check("no red text", red(p) == "", red(p))
    expect = one_fillet(r)
    v = h.solid_volume()
    h.check(
        "the preview is the ONE fillet of both edges (the corner blended)",
        expect is not None and b.close(v, expect),
        (v, expect),
    )
    h.check("0.01 mm more: the one fillet refuses it", one_fillet(r + 0.01) is None)
    h.shot("1-held-together")


def type_and_ok():
    p = panel()
    if p is None:
        return
    widget = p.radius.widget
    widget.setFocus()
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(widget, "1.2")
    QtWidgets.QApplication.processEvents()
    h.task_button("OK")


def made():
    h.check("OK made it at once", panel() is None and not Gui.Control.activeDialog())
    fl = fillets()
    h.check("one fillet step", len(fl) == 1, fl)
    r = radius_of(fl[0]) if fl else 0.0
    h.check("at the size the dialog showed", abs(r - s["limit"]) < 1e-9, (r, s["limit"]))
    expect = one_fillet(r)
    h.check(
        "the part is the one fillet of both edges",
        expect is not None and b.close(h.solid_volume(), expect),
        (h.solid_volume(), expect),
    )
    h.check("valid solid", h.body().Shape.isValid())
    h.check("nothing in the Report view", not b.report_has_kernel_errors())


def add_parameter():
    from fission180 import parameters

    parameters.add_user(App.ActiveDocument, "corner_r", "mm", "1.2")
    App.ActiveDocument.recompute()


def edit_fillet():
    b.timeline_double_click("Fillet 1")


def type_formula():
    p = panel()
    h.check("editing the fillet", p is not None and not p.created)
    if p is not None:
        b.type_into(p.radius.widget, "corner_r")
        QtTest.QTest.keyClick(p.radius.widget, QtCore.Qt.Key_Tab)


def formula_explained():
    p = panel()
    text = red(p)
    h.check("a formula is not rewritten", p is not None and "corner_r" in p.formulas.text())
    h.check("refused", text.startswith("⚠") and "too big" in text, text)
    h.check(
        "it says the edges meet at a corner where they do not fit together",
        "meet at a corner" in text and "on its own" in text,
        text,
    )
    h.check("never that one of the edges cannot be rounded", "cannot be rounded" not in text, text)
    h.check(
        "with the largest that fits",
        "Largest that fits here: %.2f mm" % s["limit"] in text,
        text,
    )
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel closed it", not Gui.Control.activeDialog())
    fl = fillets()
    h.check("the fillet kept its radius", fl and abs(radius_of(fl[0]) - s["limit"]) < 1e-9)


h.run(
    "fillet_corner_limit",
    b.box_steps("FilletCornerLimit", height=TOP, profile=cylinder)
    + [cylinder_made, create_sketch_on_top, click_top, draw_triangle, finish_sketch]
    + [extrude, extrude_distance, extrude_ok, prism_made]
    + [fillet_start, pick_vertical, pick_foot, picked, drag_far, dragged, type_and_ok, made]
    + [add_parameter, edit_fillet, type_formula, formula_explained, cancelled],
    paced_by="state",
)
