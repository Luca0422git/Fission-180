# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chamfer: a second size typed while the first one's largest size that fits is still being
looked for (the independent verifier, 2026-12-16: Distance 50, Tab, Distance 2 = 2 within 0.3 s;
the box kept 50, "Distance 50 mm is too big here" in red, no blue note, OK did nothing). Only
real input (one round fakes a kernel that fits nothing, and says so).

On the front top edge of a 100 x 100 x 5 plate, at each gap of blend_race_steps (before the
first preview, the search started, two builds in, the search ended):

  * Equal Distance: 50, then 40 in the same box: held at the largest that fits, "40 mm does
    not fit: limited to 5.00 mm";
  * Two Distances: Distance 1 = 50, then Distance 2 = 2: Distance 1 held at 5.00, "Distance 1:
    50 mm does not fit: limited to 5.00 mm" in blue, no red, OK not greyed, and OK makes 5 / 2
    (a bevel of 5 x 2 along the 100 mm edge: 500 mm3);
  * Distance and Angle: Distance = 50, then Angle 30, and Angle 80 (the distance runs down the
    5 mm front face: held at 5.00 with either angle);

and with a kernel that fits nothing (Two Distances, 50 then 2): the refusal stays and names
the sizes the boxes show, without "too big" and with "No smaller size fits either" (the search
found that not even the smallest builds: value_limits.no_smaller), OK is greyed with that
reason as its tooltip and a click on it does nothing, the sizes are never changed; a size typed
gives OK back at once, and once a size fits OK makes it."""

import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import blend_race_steps as r
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h

s = {}


def distance(p):
    return p.distance


def distance2(p):
    return p.distance2


def angle(p):
    return p.angle


def chamfer_type(label):
    def setup(p):
        if label != "Equal Distance":
            b.choose(p.ctype, label)

    return setup


CASES = [
    r.Case(
        "chamfer equal",
        "Chamfer",
        (0, "distance", "Distance", distance, "50"),
        (0, "distance", "Distance", distance, "40"),
        chamfer_type("Equal Distance"),
        removed=lambda d, _d: 0.5 * d * d * r.DEEP,
    ),
    r.Case(
        "chamfer two distances",
        "Chamfer",
        (0, "distance", "Distance 1", distance, "50"),
        (0, "distance2", "Distance 2", distance2, "2"),
        chamfer_type("Two Distances"),
        removed=lambda d1, d2: 0.5 * d1 * d2 * r.DEEP,
    ),
    r.Case(
        "chamfer angle 30",
        "Chamfer",
        (0, "distance", "Distance", distance, "50"),
        (0, "angle", "Angle", angle, "30"),
        chamfer_type("Distance and Angle"),
    ),
    r.Case(
        "chamfer angle 80",
        "Chamfer",
        (0, "distance", "Distance", distance, "50"),
        (0, "angle", "Angle", angle, "80"),
        chamfer_type("Distance and Angle"),
    ),
]


# -- a kernel that fits nothing: the refusal stays, OK is greyed with its reason --------------
MESSAGE = "Distances %g mm and %g mm are too big here (a test kernel that fits no size)"


def refusal(d1, d2):
    """What the dialog says once its search found that no smaller size builds either: the
    kernel's words without "too big", and that nothing smaller fits (down to 0.1 mm)."""
    from fission180 import value_limits

    return "⚠ " + value_limits.no_smaller(MESSAGE % (d1, d2), "size", 0.1)


def fake_kernel(on):
    """Every build refused as too big, naming the sizes it was given (the one thing here that
    is not real input)."""
    from fission180 import blend, fillet_ui

    if on and "real" not in s:
        s["real"] = fillet_ui.check_blend

        def refuse(kind, info, base, spec, *rest):
            row = spec["sets"][0]
            raise blend.BlendError(MESSAGE % (row["distance"], row["distance2"]))

        fillet_ui.check_blend = refuse
    elif not on and "real" in s:
        fillet_ui.check_blend = s.pop("real")


def nothing_start():
    Gui.Selection.clearSelection()
    h.fit()
    h.ribbon("Chamfer")


def nothing_pick():
    h.click_edge(r.FRONT)


def nothing_setup():
    p = b.blend_panel()
    if h.check("fits nothing: the front edge picked", p is not None and len(p.refs) == 1):
        b.choose(p.ctype, "Two Distances")


def nothing_race():
    p = b.blend_panel()
    fake_kernel(True)
    b.type_into(p.distance.widget, "50")
    QtTest.QTest.keyClick(p.distance.widget, QtCore.Qt.Key_Tab)
    if r.drive(p, 1):
        r.type_now(p.distance2.widget, "2")


def nothing_refused():
    p = b.blend_panel()
    if p is None:
        h.check("fits nothing: the dialog", False)
        return
    want = refusal(50, 2)
    h.check(
        "fits nothing: the refusal names the sizes shown, and that nothing smaller fits",
        r.red(p) == want and "too big" not in want and "No smaller size fits" in want,
        r.red(p),
    )
    h.check(
        "fits nothing: the boxes keep 50 and 2",
        (p.distance.value(), p.distance2.value()) == (50.0, 2.0),
        (p.distance.value(), p.distance2.value()),
    )
    h.check("fits nothing: no blue note", r.note(p) == "", r.note(p))
    button = r.ok_button()
    h.check(
        "fits nothing: OK greyed, its tooltip says why",
        button is not None and not button.isEnabled() and button.toolTip() == want,
        button and (button.isEnabled(), button.toolTip()),
    )
    h.shot("race-fits-nothing")
    h.task_button("OK")  # a click on the greyed OK


def nothing_still():
    p = b.blend_panel()
    h.check(
        "fits nothing: the click on OK did nothing (the dialog is open)",
        p is not None and bool(Gui.Control.activeDialog()),
    )
    if p is None:
        return
    h.check("fits nothing: the same refusal", r.red(p) == refusal(50, 2), r.red(p))
    h.check(
        "fits nothing: the sizes never changed",
        (p.spec["sets"][0]["distance"], p.spec["sets"][0]["distance2"]) == (50.0, 2.0),
        p.spec["sets"][0],
    )
    h.check("fits nothing: OK still greyed", not r.ok_enabled())
    fake_kernel(False)
    r.type_now(p.distance.widget, "3")
    h.check("fits nothing: a size typed gives OK back at once", r.ok_enabled())


def nothing_fixed():
    p = b.blend_panel()
    if p is None:
        h.check("fits nothing: the dialog", False)
        return
    h.check("fits nothing: 3 / 2 fits, no red", r.red(p) == "", r.red(p))
    h.check("fits nothing: OK not greyed", r.ok_enabled())
    h.task_button("OK")


def nothing_made():
    h.check("fits nothing: OK made it", b.blend_panel() is None and not Gui.Control.activeDialog())
    steps = f2.steps()
    if h.check("fits nothing: one chamfer", len(steps) == 1, steps):
        sizes = r.step_sizes(steps[0])[0]
        h.check(
            "fits nothing: 3 and 2", (sizes["distance"], sizes["distance2"]) == (3.0, 2.0), sizes
        )
    v = h.solid_volume()
    want = r.s["v0"] - 0.5 * 3 * 2 * r.DEEP
    h.check("fits nothing: the volume", b.close(v, want, 1e-5), (v, want))
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def nothing_undone():
    fake_kernel(False)
    h.check("fits nothing: Ctrl+Z", b.close(h.solid_volume(), r.s["v0"]) and not f2.steps())


steps = r.plate_steps("ChamferTypingRace")
for _case in CASES:
    for _gap in r.GAPS:
        steps += r.round_of(_case, _gap)
steps += [
    nothing_start,
    nothing_pick,
    nothing_setup,
    nothing_race,
    nothing_refused,
    nothing_still,
    nothing_fixed,
    nothing_made,
    nothing_undone,
]

h.run("chamfer_typing_race", steps, paced_by="state")
