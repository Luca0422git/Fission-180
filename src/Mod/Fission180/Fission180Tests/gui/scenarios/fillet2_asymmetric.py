# SPDX-License-Identifier: LGPL-2.1-or-later
"""Radius Type Asymmetric (Luca's bug 7: "Fusion just has 2 distances"): Distance 1 on one face of
the edge, Distance 2 on the other, Flip swaps them; on a box edge the round is a quarter of an
ellipse. Only real input: F, a click on the box's front top edge, the Radius Type drop-down,
typing both distances, the Flip button, dragging Distance 2's arrow, typing in its value box
(Enter: OK), a timeline double-click (the step reopened), two more clicks (the right top edge
and the upright edge at the front right: three picked edges at one corner, which the verifier
found refused on 2026-12-16), typing Distance 1 equal to Distance 2, Esc.

Measured on the part (box 40 x 30 x 10): where the round meets the top and the front face (the
edges of the round face in those planes: Distance 1 / Distance 2 within 1e-6 mm), and the
volume it takes, (1 - pi/4) D1 D2 40; with the corner of three, the volume between the Constant
rounds of 2 and 4 on those edges; with equal distances, the Constant round's (OpenCASCADE's
ball corner)."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import arrow_input as ai
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
FRONT_TOP = V(20, 0, 10)
RIGHT_TOP = V(40, 15, 10)
UPRIGHT = V(40, 0, 3)  # (the front top edge's round reaches 4 down the front at most)


def panel():
    return b.blend_panel()


def meets(plane_point, plane_normal):
    """How far from the old front top edge the round meets the plane face through `plane_point`
    across `plane_normal` (an edge of the round face in that plane, along x), or None."""
    best = None
    for face in h.body().Shape.Faces:
        if face.Surface.__class__.__name__ == "Plane":
            continue
        for edge in face.Edges:
            ends = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
            mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
            if any(abs((p - plane_point).dot(plane_normal)) > 1e-7 for p in ends + [mid]):
                continue
            if abs(abs((ends[1] - ends[0]).normalize().x) - 1.0) > 1e-9:
                continue
            d = math.hypot(mid.y - 0.0, mid.z - 10.0)
            if best is None or d < best:
                best = d
    return best


def landing():
    """(on the top, down the front) of the round now."""
    return meets(V(0, 0, 10), V(0, 0, 1)), meets(V(0, 0, 0), V(0, 1, 0))


def taken(d1, d2):
    return (1.0 - math.pi / 4.0) * d1 * d2 * 40.0


def start():
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


def pick():
    h.click_edge(FRONT_TOP)


def asymmetric():
    p = panel()
    h.check("the edge picked", p is not None and len(p.refs) == 1, p and p.refs)
    if p:
        b.choose(p.radius_type, "Asymmetric")


def asymmetric_rows():
    p = panel()
    if p is None:
        return
    h.check(
        "Asymmetric shows Distance 1, Distance 2 and Flip (no radius)",
        p.distance1_field.widget.isVisible()
        and p.distance2_field.widget.isVisible()
        and p.flip.isVisible()
        and not p.radius.widget.isVisible(),
    )
    h.check("Continuity and Corner Type still there", p.continuity.isVisible())
    h.check("one arrow on each face", len(p.arrows) == 2, len(p.arrows))
    whats = sorted(a[1]["what"] for a in p.arrows)
    h.check("Distance 1's and Distance 2's", whats == ["distance", "distance2"], whats)
    h.check("Fission 180's step", f2.is_sets(p.target), p.target)
    # from Constant 1 mm: both distances 1 (the same round on a box edge)
    h.check("same round to start", b.close(h.solid_volume(), b.BOX - taken(1, 1)), h.solid_volume())
    b.type_into(p.distance1_field.widget, "2")


def distance_two():
    p = panel()
    if p:
        b.type_into(p.distance2_field.widget, "4")


def two_and_four():
    p = panel()
    if p is None:
        return
    h.check(
        "2 / 4", p.options.get("distance") == 2.0 and p.options.get("distance2") == 4.0, p.options
    )
    h.check("no refusal", p.message.text() == "", p.message.text())
    top, front = landing()
    s["landing"] = (top, front)
    h.check(
        "the round meets one face 2 mm, the other 4 mm from the edge",
        top is not None
        and front is not None
        and abs(min(top, front) - 2.0) < 1e-6
        and abs(max(top, front) - 4.0) < 1e-6,
        (top, front),
    )
    v = h.solid_volume()
    h.check(
        "it takes (1 - pi/4) * 2 * 4 * 40",
        b.close(v, b.BOX - taken(2, 4)),
        (v, b.BOX - taken(2, 4)),
    )
    h.check("the row says it", "asymmetric 2 / 4 mm" in f2.row_texts(p)[0], f2.row_texts(p))
    h.shot("1-two-four")
    b.click_widget(p.flip)


def flipped():
    p = panel()
    if p is None:
        return
    h.check("Flip on", p.flip.isChecked() and p.options.get("flip") is True, p.options)
    top, front = landing()
    before = s["landing"]
    h.check(
        "Flip swaps the faces",
        top is not None and abs(top - before[1]) < 1e-6 and abs(front - before[0]) < 1e-6,
        (before, (top, front)),
    )
    h.check("the same volume", b.close(h.solid_volume(), b.BOX - taken(2, 4)))
    s["landing"] = (top, front)
    h.shot("2-flipped")
    index = [i for i, a in enumerate(p.arrows) if a[1]["what"] == "distance2"]
    if h.check("Distance 2's arrow", bool(index)):
        a, c = b.arrow_screen(p, index[0], along=1.0)
        h.drag(a, c)


def dragged():
    p = panel()
    if p is None:
        return
    d2 = p.options.get("distance2")
    h.check("dragging Distance 2's arrow makes it bigger", d2 > 4.3, d2)
    index = [i for i, a in enumerate(p.arrows) if a[1]["what"] == "distance2"]
    box = ai.value_box("distance2#%d" % index[0]) if index else None
    s["v"] = b.BOX - taken(2, 4)
    if h.check("its value box", box is not None):
        ai.type_in_box(box, "4")  # Enter: OK


def after_ok():
    h.check("4 typed in the value box, Enter: OK", not Gui.Control.activeDialog())
    steps = f2.steps()
    h.check("one step", len(steps) == 1, steps)
    if steps:
        spec = f2.spec_of(steps[0])
        row = spec["sets"][0]
        h.check(
            "saved in the step: Asymmetric 2 / 4, flipped",
            row.get("radius_type") == "asymmetric"
            and row.get("distance") == 2.0
            and row.get("distance2") == 4.0
            and row.get("flip") is True,
            row,
        )
    h.check("the part: 2 / 4", b.close(h.solid_volume(), s["v"]), (h.solid_volume(), s["v"]))
    top, front = landing()
    h.check(
        "flipped, as previewed",
        top is not None
        and abs(top - s["landing"][0]) < 1e-6
        and abs(front - s["landing"][1]) < 1e-6,
        (top, front, s["landing"]),
    )
    h.check("valid solid", h.body().Shape.isValid())
    h.check("no kernel errors", not f2.report_errors(), f2.report_errors())
    b.timeline_double_click("Fillet 1", click_first=True)


def reopened():
    p = panel()
    h.check("the step reopens in the dialog", p is not None and not p.created)
    if p is None:
        return
    h.check(
        "Asymmetric, 2 / 4, Flip on",
        p.radius_type.currentText() == "Asymmetric"
        and abs(p.distance1_field.value() - 2.0) < 1e-9
        and abs(p.distance2_field.value() - 4.0) < 1e-9
        and p.flip.isChecked(),
        (p.radius_type.currentText(), p.options),
    )
    h.check("its two arrows", len(p.arrows) == 2, len(p.arrows))
    h.check("no refusal", p.message.text() == "", p.message.text())
    s["base"] = p.info.shape
    h.click_edge(RIGHT_TOP)


def second_edge():
    p = panel()
    h.check("the right top edge added", p is not None and len(p.refs) == 2, p and p.refs)
    h.click_edge(UPRIGHT)


def corner_of_three():
    p = panel()
    if not h.check("the upright edge added: three edges at the corner", p and len(p.refs) == 3):
        return
    text = p.message.text()
    h.check("no refusal (it said: An Asymmetric round cannot make this corner)", text == "", text)
    shape = s["base"]
    edges = [shape.getElement(n) for n in p.refs]
    s["edges"] = edges
    v = h.solid_volume()
    small = shape.makeFillet(2.0, edges).Volume
    big = shape.makeFillet(4.0, edges).Volume
    h.check("between the Constant rounds of 4 and 2", big < v < small, (big, v, small))
    h.check("valid solid", h.body().Shape.isValid())
    top, front = landing()
    h.check(
        "the front top edge's round still meets its faces at 2 and 4 (flipped)",
        top is not None
        and abs(top - s["landing"][0]) < 1e-6
        and abs(front - s["landing"][1]) < 1e-6,
        (top, front, s["landing"]),
    )
    h.shot("4-corner-of-three")
    b.type_into(p.distance1_field.widget, "4")


def equal_distances():
    p = panel()
    if p is None:
        return
    h.check(
        "4 / 4", p.options.get("distance") == 4.0 and p.options.get("distance2") == 4.0, p.options
    )
    h.check("no refusal", p.message.text() == "", p.message.text())
    shape = s["base"]
    const = shape.makeFillet(4.0, s["edges"]).Volume
    v = h.solid_volume()
    balls = [f for f in h.body().Shape.Faces if f.Surface.__class__.__name__ == "Sphere"]
    h.check(
        "equal distances: the Constant 4 round, its ball corner",
        b.close(v, const) and len(balls) == 1,
        (v, const, len(balls)),
    )
    h.shot("5-equal")
    h.press(QtCore.Qt.Key_Escape)


def end():
    h.check("Esc: unchanged", b.close(h.solid_volume(), s["v"]))
    h.check("dialog closed", not Gui.Control.activeDialog())
    h.check("no kernel errors", not f2.report_errors(), f2.report_errors())
    h.shot("3-end")


h.run(
    "fillet2_asymmetric",
    b.box_steps("Asymmetric")
    + [
        start,
        pick,
        asymmetric,
        asymmetric_rows,
        distance_two,
        two_and_four,
        flipped,
        dragged,
        after_ok,
        reopened,
        second_edge,
        corner_of_three,
        equal_distances,
        end,
    ],
    paced_by="state",
)
