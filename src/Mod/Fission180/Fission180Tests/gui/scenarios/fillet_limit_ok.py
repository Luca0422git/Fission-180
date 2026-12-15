# SPDX-License-Identifier: LGPL-2.1-or-later
"""OK makes the size the dialog shows when a size was dragged and typed past the largest that
fits, with Tangent Chain on (Luca's screenshot, 2026-12-15: Fillet, 1 edge, Tangent Chain on,
Constant, Rolling Ball; the box and the set row said 4.03 mm, the preview showed the round, the
red message said "Radius 4.39 mm is too big here..." and OK refused; no blue note). Only real
input (one step below fakes a kernel, and says so).

A slot 30 x 10 (two straight sides, two half circles of radius 5), 3.5 high. F, a click on
the straight top edge: Tangent Chain rounds the whole loop round the top. Its largest radius
is just under the 3.5 mm of the side faces.

1. The arrow dragged far: held at the largest radius L, blue "Largest that fits here: L", no
   red text. "4.39" typed in the Radius box: held, the note says so, no red text. OK pressed
   at once (the box never left, OK clicked without taking the focus): the fillet is made at
   L, the round of the whole loop.
2. Ctrl+Z, F again: "4.39" typed and Enter in the box at once: made at L.
3. Ctrl+Z, F again: "4.39" typed in the box next to the arrow, OK at once (no Enter): made at
   L (the text typed there was dropped: the fillet was made at the 1 mm shown before).
4. The step refuses the largest size the search found (the search builds a model of the step;
   here the model is made to fit 0.05 mm more than the step, as the part of the screenshot
   did): the dialog steps down to the largest that builds, L, says so in blue, and "4.39"
   typed then OK at once makes it (it showed "Radius ... is too big here" in red under a size
   it had shown as fitting, and OK refused).
5. Press Pull on that round's face edits its radius: dragged past, "50" typed, OK at once:
   held at the largest radius, the box shows it, no red text; with the model fitting 0.05 mm
   more than the step, the same (it refused with FreeCAD's words).

A round of radius r on an outside 90 degree edge of length L removes L r^2 (1 - pi/4); on the
rim of the half circles (radius 5) it removes, by Pappus, 2 pi (5 - xbar) r^2 (1 - pi/4)
(blend_steps.xbar)."""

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
HIGH = 3.5
SIDE = V(20, 10, HIGH)  # the slot's straight front edge, on top
TYPED = "4.39"


def profile(sketch):
    b.draw_slot(sketch, 10, 15, 30, 15, 10)


def loop(r):
    return 40 * b.spandrel(r) + 2 * math.pi * (5 - b.xbar(r)) * b.spandrel(r)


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


def model_fits_more(on, cls_name="BlendPanel", module="fillet_ui", method="_limit_works"):
    """The search's model of the step fits 0.05 mm more than the step itself (a fake kernel,
    the one thing here that is not real input): the limit the search finds is refused by the
    step, as on the part of Luca's screenshot."""
    import importlib

    mod = importlib.import_module("fission180." + module)
    cls = getattr(mod, cls_name)
    if on:
        original = getattr(cls, method)
        s["patched"] = (cls, method, original)

        def model(self, *args):
            works = original(self, *args)
            return lambda value: works(value - 0.05 if value > 0.06 else value)

        setattr(cls, method, model)
    else:
        found = s.pop("patched", None)
        if found is not None:
            setattr(found[0], found[1], found[2])


def held_drag(along):
    p = panel()
    if p is None or not p.arrows:
        h.check("an arrow to drag", False)
        return
    dragger, spot, _origin, direction = p.arrows[0]
    head = a.head_point(dragger)
    grow = direction * (-1.0 if spot.get("per_unit", 1.0) < 0 else 1.0)
    start, end = h.screen_point(head), h.screen_point(head + grow * along)
    s["drag"] = a.HeldDrag(start, end, moves=30, every_ms=40, hold_ms=400)
    s["drag"].run()


def type_keys(widget, text):
    """Click into a box, select what is there and type, as a person does; the box keeps the
    keyboard (nothing leaves it)."""
    widget.setFocus()
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(widget, text)
    QtWidgets.QApplication.processEvents()


# -- making the slot, picking its edge ---------------------------------------------------------
def slot_made():
    s["v0"] = h.solid_volume()
    h.check("slot made", b.close(s["v0"], (200 + 25 * math.pi) * HIGH), s["v0"])


def fillet_start():
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


def pick_side():
    h.click_edge(SIDE)


def picked():
    p = panel()
    h.check("Fillet with one pick", p is not None and len(p.refs) == 1, p and p.refs)
    h.check("Tangent Chain on", p is not None and p.chain.isChecked())
    h.check("Constant, Rolling Ball", p is not None and p.radius_type.currentData() == "constant")
    h.check("the whole loop is rounded", b.close(h.solid_volume(), s["v0"] - loop(1)))
    h.check("no note, no red text", p is not None and not note(p) and not red(p))


def undo():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    h.check("Ctrl+Z: the slot again", b.close(h.solid_volume(), s["v0"]) and not fillets())


def made_at_limit(what):
    def check():
        h.check("%s: OK made it at once" % what, panel() is None and not Gui.Control.activeDialog())
        fl = fillets()
        h.check("%s: one fillet" % what, len(fl) == 1, fl)
        r = radius_of(fl[0]) if fl else 0.0
        h.check(
            "%s: its radius is the size the dialog showed (%.2f)" % (what, s["limit"]),
            abs(r - s["limit"]) < 1e-9,
            r,
        )
        v = h.solid_volume()
        h.check(
            "%s: the round of the whole loop" % what,
            b.close(v, s["v0"] - loop(s["limit"])),
            (v, s["v0"] - loop(s["limit"])),
        )
        h.check("%s: valid solid" % what, h.body().Shape.isValid())
        h.check("%s: nothing in the Report view" % what, not b.report_has_kernel_errors())

    return check


# -- 1. dragged past, typed past, OK -----------------------------------------------------------
def drag_far():
    held_drag(20.0)


def dragged_far():
    p = panel()
    if p is None:
        h.check("the dialog after the drag", False)
        return
    r = p.radius.value()
    s["limit"] = r
    h.check("held just under the side faces' 3.5 mm", 3.0 < r <= HIGH, r)
    h.check("no red text", red(p) == "", red(p))
    h.check("the blue note", note(p) == "Largest that fits here: %.2f mm" % r, note(p))
    h.check("the set row says that size", p.rows.item(0).text() == "1: 1 pick · %g mm" % r)
    h.check("the preview is that round", b.close(h.solid_volume(), s["v0"] - loop(r)))
    from fission180 import blend

    try:
        blend.trial("fillet", p.info, p.refs, {"radius": r + 0.01})
        bigger = "works"
    except blend.BlendError:
        bigger = "refused"
    h.check("0.01 mm more does not fit (it is the limit)", bigger == "refused", bigger)
    h.shot("1-dragged")


def type_past():
    p = panel()
    if p is not None:
        type_keys(p.radius.widget, TYPED)


def typed_past():
    p = panel()
    if p is None:
        h.check("the dialog after typing", False)
        return
    h.check("the box keeps the focus (never left)", p.radius.widget.hasFocus())
    h.check("no red text", red(p) == "", red(p))
    h.check(
        "the note says the number typed is held",
        note(p) == "%s mm does not fit: limited to %.2f mm" % (TYPED, s["limit"]),
        note(p),
    )
    h.check("the size used is the limit", abs(p._value(0, "radius") - s["limit"]) < 1e-9)
    h.check("the set row", p.rows.item(0).text() == "1: 1 pick · %g mm" % s["limit"])
    h.shot("2-typed")
    h.task_button("OK")  # (a click on OK that does not take the focus from the box)


# -- 2. typed past, Enter at once -------------------------------------------------------------
def type_enter():
    p = panel()
    if p is not None:
        type_keys(p.radius.widget, TYPED)
        QtTest.QTest.keyClick(p.radius.widget, QtCore.Qt.Key_Return)
        QtWidgets.QApplication.processEvents()


# -- 3. typed in the box next to the arrow, OK at once ----------------------------------------
def type_arrow_box_ok():
    p = panel()
    boxes = list(p.value_boxes.shown().values()) if p is not None else []
    if not h.check("the box next to the arrow", len(boxes) == 1, len(boxes)):
        return
    box = boxes[0]
    QtTest.QTest.mouseClick(box, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()
    box.selectAll()
    QtTest.QTest.keyClicks(box, TYPED)
    QtWidgets.QApplication.processEvents()
    h.check("typed there, not taken yet", box.edited and box.text() == TYPED, box.text())
    h.task_button("OK")


# -- 4. the step refuses the limit the search found --------------------------------------------
def model_on():
    model_fits_more(True)


def drag_far_model():
    held_drag(20.0)


def stepped_down():
    p = panel()
    if p is None:
        h.check("the dialog after the drag", False)
        return
    r = p.radius.value()
    h.check(
        "the step refused the search's limit: held a step below, at what builds",
        abs(r - s["limit"]) < 1e-9,
        (r, s["limit"]),
    )
    h.check("no red text", red(p) == "", red(p))
    h.check(
        "the blue note says what fits", note(p) == "Largest that fits here: %.2f mm" % r, note(p)
    )
    h.check("the preview is that round", b.close(h.solid_volume(), s["v0"] - loop(r)))
    lowered = list(p.limits.lowered.values())
    h.check(
        "the search's limit (0.05 mm more) was refused by the step and stepped down",
        len(lowered) == 1 and abs(lowered[0][0] - (r + 0.05)) < 1e-9,
        lowered,
    )
    h.shot("3-stepped-down")
    type_keys(p.radius.widget, TYPED)
    h.task_button("OK")


def model_off():
    model_fits_more(False)


# -- 5. Press Pull on the round's face ---------------------------------------------------------
def pp_panel():
    from fission180 import presspull_ui

    p = presspull_ui.PressPullPanel.last
    return p if p is not None and not p._closed else None


def round_face():
    r = s["limit"]
    c = math.cos(math.pi / 4)
    return V(20, 10 + r - r * c, HIGH - r + r * c)


def q_round():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.press("q")


def click_round():
    h.fit()
    h.click(round_face())


def editing_round():
    p = pp_panel()
    h.check("Press Pull edits the fillet's radius", p is not None and p.mode == "edit_blend")
    if p is not None:
        s["pp_dragger"] = p.dragger is not None


def pp_type_ok(model):
    def run():
        p = pp_panel()
        if p is None:
            return
        if model:
            model_fits_more(True, "PressPullPanel", "presspull_ui", "limit_works")
        type_keys(p.field.widget, "50")
        h.task_button("OK")

    return run


def pp_made(what):
    def check():
        p = pp_panel()
        h.check(
            "%s: OK made it at once" % what,
            p is None and not Gui.Control.activeDialog(),
            p and (p.message.text(), p.limit_label.text(), p.field.widget.text()),
        )
        fl = fillets()
        r = radius_of(fl[0]) if fl else 0.0
        s.setdefault("pp", []).append(r)
        if "model" in what:
            from fission180 import presspull_ui

            last = presspull_ui.PressPullPanel.last
            lowered = list(last.limits.lowered.values()) if last is not None else []
            h.check(
                "%s: the search's limit was refused by the step and stepped down" % what,
                len(lowered) == 1 and abs(lowered[0][0] - (r + 0.05)) < 1e-9,
                lowered,
            )
        h.check("%s: the radius is held under 3.5 mm" % what, 3.0 < r <= HIGH, r)
        h.check("%s: valid solid" % what, h.body().Shape.isValid())
        h.check(
            "%s: the round of the whole loop" % what,
            b.close(h.solid_volume(), s["v0"] - loop(r)),
            (h.solid_volume(), s["v0"] - loop(r)),
        )
        model_fits_more(False)

    return check


def pp_same():
    pp = s.get("pp", [])
    h.check(
        "Press Pull: the same radius when the step refuses the search's limit",
        len(pp) == 2 and abs(pp[0] - pp[1]) < 1e-9,
        pp,
    )


h.run(
    "fillet_limit_ok",
    b.box_steps("FilletLimitOk", height=HIGH, profile=profile)
    + [slot_made]
    # 1
    + [fillet_start, pick_side, picked, drag_far, dragged_far, type_past, typed_past]
    + [made_at_limit("dragged, typed, OK"), undo, undone]
    # 2
    + [fillet_start, pick_side, picked, type_enter, made_at_limit("typed, Enter"), undo, undone]
    # 3
    + [fillet_start, pick_side, picked, type_arrow_box_ok, made_at_limit("arrow box, OK")]
    + [undo, undone]
    # 4
    + [model_on, fillet_start, pick_side, picked, drag_far_model, stepped_down, model_off]
    + [made_at_limit("step refuses the limit")]
    # 5
    + [q_round, click_round, editing_round, pp_type_ok(False), pp_made("Press Pull, 50, OK")]
    + [q_round, click_round, editing_round, pp_type_ok(True), pp_made("Press Pull, model")]
    + [pp_same],
    paced_by="state",
)
