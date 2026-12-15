# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chamfer, all three types: OK makes the distance the dialog shows when it was dragged and
typed past the largest that fits (Luca's screenshot, 2026-12-15, was a fillet; the same rule
holds for Chamfer). Only real input (one round per type fakes a kernel, and says so).

A slot 30 x 10 (two straight sides, two half circles of radius 5), 3.5 high; Chamfer on the
straight top edge (a chamfer always follows the tangent chain: the whole rim). For Equal
Distance, Two Distances and Distance and Angle:

  * the arrow of Distance dragged far: held at the largest distance D, blue "Largest that
    fits here: D", no red text; "50" typed in the Distance box and OK at once (the box never
    left): the chamfer is made with Distance D;
  * the same with the step refusing the largest distance the search found (the search builds
    a model of the step; here the model fits 0.05 mm more than the step, as the part of the
    screenshot did): held a step below, at D, said in blue, and made at D (it showed "Distance
    ... is too big here" in red under a distance it had shown as fitting, and OK refused).

Equal Distance d along the rim removes 40 d^2 / 2 + 2 pi (5 - d / 3) d^2 / 2 (Pappus: the
triangle's centroid is d / 3 in from the side)."""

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
SIDE = V(20, 10, HIGH)
TYPES = (
    ("equal", "Equal Distance"),
    ("two", "Two Distances"),
    ("angle", "Distance and Angle"),
)


def profile(sketch):
    b.draw_slot(sketch, 10, 15, 30, 15, 10)


def rim(d):
    return 40 * d * d / 2 + 2 * math.pi * (5 - d / 3) * d * d / 2


def panel():
    return b.blend_panel()


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def red(p):
    return p.message.text() if p is not None else ""


def chamfers():
    from fission180 import fillet_sets

    return [
        o for o in h.body().Group if o.TypeId == "PartDesign::Chamfer" or fillet_sets.is_sets(o)
    ]


def distance_of(step):
    from fission180 import fillet_sets

    if fillet_sets.is_sets(step):
        return float(fillet_sets.read_spec(step)["sets"][0]["distance"])
    return step.Size.Value


def model_fits_more(on):
    """The search's model of the step fits 0.05 mm more than the step itself (a fake kernel,
    the one thing here that is not real input)."""
    from fission180 import fillet_ui

    cls = fillet_ui.BlendPanel
    if on:
        original = cls._limit_works
        s["patched"] = original

        def model(self, row, what):
            works = original(self, row, what)
            return lambda value: works(value - 0.05 if value > 0.06 else value)

        cls._limit_works = model
    elif "patched" in s:
        cls._limit_works = s.pop("patched")


def slot_made():
    s["v0"] = h.solid_volume()
    h.check("slot made", b.close(s["v0"], (200 + 25 * math.pi) * HIGH), s["v0"])


def round_of(ctype, label, model):
    tag = "%s%s" % (label, ", step refuses the search's limit" if model else "")

    def start():
        if model:
            model_fits_more(True)
        Gui.Selection.clearSelection()
        h.fit()
        h.ribbon("Chamfer")

    def pick():
        h.click_edge(SIDE)

    def picked():
        p = panel()
        h.check("%s: Chamfer with one pick" % tag, p is not None and len(p.refs) == 1)
        if p is not None and ctype != "equal":
            b.choose(p.ctype, label)

    def drag():
        p = panel()
        found = [x for x in (p.arrows if p is not None else []) if x[1]["what"] == "distance"]
        if not h.check("%s: the Distance arrow" % tag, bool(found), p and len(p.arrows)):
            return
        dragger, spot, _origin, direction = found[0]
        head = a.head_point(dragger)
        grow = direction * (-1.0 if spot.get("per_unit", 1.0) < 0 else 1.0)
        s["drag"] = a.HeldDrag(
            h.screen_point(head),
            h.screen_point(head + grow * 20.0),
            moves=30,
            every_ms=40,
            hold_ms=400,
        )
        s["drag"].run()

    def held():
        p = panel()
        if p is None:
            h.check("%s: the dialog after the drag" % tag, False)
            return
        h.check("%s: the type" % tag, p.ctype.currentData() == ctype, p.ctype.currentData())
        d = p.distance.value()
        if model:
            h.check(
                "%s: held a step below the search's limit, at what builds" % tag,
                abs(d - s[ctype]) < 1e-9,
                (d, s[ctype]),
            )
            lowered = list(p.limits.lowered.values())
            h.check(
                "%s: the search's limit was refused by the step" % tag,
                len(lowered) == 1 and abs(lowered[0][0] - (d + 0.05)) < 1e-9,
                lowered,
            )
        else:
            s[ctype] = d
            h.check("%s: held at a largest distance" % tag, 0.5 < d <= 10.0, d)
        h.check("%s: no red text" % tag, red(p) == "", red(p))
        h.check(
            "%s: the blue note" % tag, note(p) == "Largest that fits here: %.2f mm" % d, note(p)
        )
        h.shot("%s-%s" % (ctype, "model" if model else "held"))
        # "50" typed in the Distance box, and OK at once (the box never left)
        widget = p.distance.widget
        widget.setFocus()
        QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton)
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(widget, "50")
        QtWidgets.QApplication.processEvents()
        h.task_button("OK")

    def made():
        model_fits_more(False)
        p = panel()
        h.check(
            "%s: OK made it at once" % tag,
            p is None and not Gui.Control.activeDialog(),
            p and (red(p), note(p), p.distance.widget.text()),
        )
        ch = chamfers()
        h.check("%s: one chamfer" % tag, len(ch) == 1, ch)
        d = distance_of(ch[0]) if ch else 0.0
        h.check(
            "%s: its distance is the one the dialog showed" % tag,
            abs(d - s.get(ctype, -1)) < 1e-9,
            (d, s.get(ctype)),
        )
        v = h.solid_volume()
        if ctype == "equal":
            h.check("%s: the bevel of the whole rim" % tag, b.close(v, s["v0"] - rim(d)), v)
        else:
            h.check("%s: a bevel" % tag, v < s["v0"] - 1.0, v)
        h.check("%s: valid solid" % tag, h.body().Shape.isValid())
        h.check("%s: nothing in the Report view" % tag, not b.report_has_kernel_errors())
        h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)

    def undone():
        h.check("%s: Ctrl+Z" % tag, b.close(h.solid_volume(), s["v0"]) and not chamfers())

    return [start, pick, picked, drag, held, made, undone]


steps = b.box_steps("ChamferLimitOk", height=HIGH, profile=profile) + [slot_made]
for _ctype, _label in TYPES:
    steps += round_of(_ctype, _label, False) + round_of(_ctype, _label, True)

h.run("chamfer_limit_ok", steps, paced_by="state")
