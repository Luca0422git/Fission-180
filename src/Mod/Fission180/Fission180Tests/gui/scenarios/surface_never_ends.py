# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > Offset by a distance FreeCAD's geometry kernel never comes back from, real input.

A plate 10 high with a free-form outline and a hole across it. Offset, its top, its side and its bottom, 5 mm inwards:
the two flat sides would come to lie in one plane, and OpenCASCADE goes round for ever, or 10 s, by the order of the
picks (2026-12-30: the window stood still all that time). The program beside this one tries it: the dialog says so, its
clock goes on, and Cancel closes it at once, long before that try is given up. Again: held at the farthest that fits.
1 mm: made, OK.

Thicken of three sides of a plain box, 2 mm inwards, never came back either: 4128 mm3."""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as st

V = App.Vector
S = {}


def _body(doc, name, shape):
    body = doc.addObject("PartDesign::Body", name)
    solid = body.newObject("PartDesign::Feature", name + "Solid")
    solid.Shape = shape
    body.Tip = solid
    doc.recompute()
    return body


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("NeverEnds")
    curve = Part.BSplineCurve()
    curve.interpolate([V(20, 0, 0), V(8, 14, 0), V(-15, 10, 0), V(-18, -9, 0), V(6, -13, 0)], PeriodicFlag=True)
    plate = Part.Face(Part.Wire([curve.toShape()])).extrude(V(0, 0, 10))
    S["plate"] = _body(doc, "Plate", plate.cut(Part.makeCylinder(3, 200, V(-100, 1, 5), V(1, 0, 0))).Solids[0])
    st.tab("SURFACE")
    h.fit()


def offset():
    st.menu("CREATE", "Offset")


def pick_seen():
    h.check("Offset is open", st.panel() is not None)
    h.click(V(0, 0, 10))
    h.click(V(6, -13, 3))


def turn_over():
    h.check("the top and the side", len(st.panel().picks["faces"]) == 2, st.panel().picks["faces"])
    h.view().viewBottom()
    h.fit(iso=False)


def pick_bottom():
    h.click(V(0, 0, 0))


def tried_beside():
    from fission180 import tries_outside, value_limits

    p = st.panel()
    h.check("and the bottom", len(p.picks["faces"]) == 3, p.picks["faces"])
    real = tries_outside.ask

    def ask(module, function, shapes, arguments, limit=None):
        """(a try that nothing but Cancel ends, on a quick computer too)"""
        S["asked"] = (module, function, arguments)
        return real("Fission180Tests.headless.shell_tries_check", "never_ends", shapes, [], 600.0)

    tries_outside.ask = ask
    try:
        st.type_field("distance", "-5")
        h.wait_for(lambda: note(p) == value_limits.TRYING, "the dialog to say that it tries this distance")
    finally:
        tries_outside.ask = real
    h.check("this distance is asked", S["asked"] == ("fission180.kernel_offset", "sharp_made", [-5.0]), S["asked"])
    ticks, clock = [], QtCore.QTimer()
    clock.timeout.connect(lambda: ticks.append(1))
    clock.start(0)
    h.wait_for(lambda: len(ticks) >= 50, "the window to live while the try runs")
    clock.stop()
    h.check("it is still tried", note(p) == value_limits.TRYING, note(p))
    h.check("no red text meanwhile", "⚠" not in st.message(), st.message())
    h.shot("1-trying")
    S["dropped"] = tries_outside.STATE["dropped"]
    st.cancel()


def cancelled():
    from fission180 import tries_outside

    h.check("Cancel closes it at once", st.panel() is None and not Gui.Control.activeDialog())
    h.check("the try ends with it", tries_outside.STATE["dropped"] == S["dropped"] + 1, tries_outside.STATE)
    h.check("no surface is left", not st.surface_bodies(), st.surface_bodies())
    h.view().viewIsometric()
    h.fit()
    st.menu("CREATE", "Offset")


def half_again():
    h.check("the three faces again", len(st.panel().picks["faces"]) == 3, st.panel().picks["faces"])
    st.type_field("distance", "-5")


def held():
    st.settle()
    p = st.panel()
    # (the hole across it begins 2 mm under the top: farther in, the side has no upper edge any more)
    h.check("held where it fits, in words", note(p) == "-5 mm does not fit: limited to -1.99 mm", (note(p), st.message()))
    h.shot("2-held")
    st.type_field("distance", "-1")


def fits():
    st.settle()
    body = st.step_body()
    h.check("1 mm: the three faces moved", body is not None and len(body.Shape.Faces) == 3, st.message())
    h.check("no red text", "⚠" not in st.message(), st.message())
    st.ok()


def made():
    h.check("OK closes it", st.panel() is None)
    doc = App.ActiveDocument
    S["box"] = _body(doc, "Box", Part.makeBox(40, 24, 10, V(60, 0, 0)))
    h.fit()
    st.menu("CREATE", "Thicken")


def pick_box():
    h.check("Thicken is open", st.panel() is not None)
    h.click(V(80, 12, 10))
    h.click(V(80, 0, 5))


def turn_again():
    h.view().viewBottom()
    h.fit(iso=False)


def pick_under():
    h.click(V(70, 6, 0))  # (its arrow stands in the middle)


def two_mm():
    h.check("the top, the front and the bottom", len(st.panel().picks["faces"]) == 3, st.panel().picks["faces"])
    st.type_field("thickness", "-2")


def thick():
    st.settle()
    # (the front is 40 long: 40 (24 x 10 - 22 x 6))
    found = st.volume(st.step_body())
    h.check("three sides 2 mm thick", st.near(found, 40 * (24 * 10 - 22 * 6), 1e-6), (found, st.message()))
    h.shot("3-three-sides")
    st.ok()


def done():
    h.check("OK closes Thicken", st.panel() is None)


h.run(
    "surface_never_ends",
    [
        setup,
        offset,
        pick_seen,
        turn_over,
        pick_bottom,
        tried_beside,
        cancelled,
        pick_seen,
        turn_over,
        pick_bottom,
        half_again,
        held,
        fits,
        made,
        pick_box,
        turn_again,
        pick_under,
        two_mm,
        thick,
        done,
    ],
    paced_by="state",
)
