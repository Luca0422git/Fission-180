# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rib with a draft and a base fillet (Fusion's plastic options of Rib), only real input.

A plate: a sketch on XY, a 40 x 20 rectangle (x 0..40, y -10..10), Extrude 5. A sketch on XZ
with a line from (0, 15) to (40, 15), right across the plate. Click the line, CREATE > Rib:
To Next fills down to the plate, 2 thick. Draft Angle 2: the sides tilt (the pull: from the
plate up to the line); the Pull Direction, Flip Pull and Thickness At rows appear. Thickness
At Top. Click the Pull Direction box, then the plate's top face: the same pull (up); Flip
Pull: pulled down, 2 thick at the top so narrower at the plate. Clear the box, Flip Pull off,
Thickness At Bottom. A 30 degree draft is refused (the rib would come to an edge), 0 again.
Fillet Radius 1, a 20 mm fillet is refused, 1 again with the 2 degree draft; OK. Undo / redo;
edit from the timeline shows 2 deg and 1 mm; Cancel.

Hand-derived: the plate 40 x 20 x 5 = 4000; the rib 40 long, 10 high (z 5..15), 2 thick =
800. With a draft a each side tilts by a: thickness 2 - 2 h tan a at h above the plate
(Thickness At Bottom), volume 800 - 4000 tan a; At Top: 2 + 2 (10 - h) tan a, 800 + 4000
tan a. A fillet r on both inside corners (40 long): 80 r^2 (1 - pi / 4).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
PLATE = 4000.0
RIB = 800.0
TAN2 = math.tan(math.radians(2.0))
BOTTOM = PLATE + RIB - 4000.0 * TAN2
TOP = PLATE + RIB + 4000.0 * TAN2
FILLET1 = PLATE + RIB + 80.0 * (1.0 - math.pi / 4.0)
s = {}


def panel():
    return st.panel("rib")


def vol():
    return h.solid_volume()


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("RibDraft")
    h.fit()
    h.ribbon("Create Sketch")


def pick_xy():
    pl.click_square("XY_Plane")


def draw_plate():
    sk = h.in_sketch()
    h.check("sketch open on XY", sk is not None and sk.AttachmentSupport[0][0].Role == "XY_Plane")
    if sk:
        st.add_lines(sk, [(0, -10), (40, -10), (40, 10), (0, 10)], closed=True)


def finish_plate():
    h.ribbon("Finish Sketch")


def extrude():
    h.fit()
    h.press("e")


def extrude_distance():
    from fission180 import taskui

    p = taskui.current()
    field = getattr(getattr(p, "distance", None), "widget", None)
    h.check("extrude dialog", field is not None)
    if field is not None:
        ui.type_into(field, "5")


def extrude_ok():
    h.task_button("OK")


def plate():
    h.check("plate 40 x 20 x 5", st.near(vol(), PLATE), vol())
    h.fit()
    h.ribbon("Create Sketch")


def pick_xz():
    pl.click_square("XZ_Plane")


def draw_line():
    sk = h.in_sketch()
    h.check("sketch open on XZ", sk is not None and sk.AttachmentSupport[0][0].Role == "XZ_Plane")
    if sk:
        st.add_lines(sk, [(0, 15), (40, 15)])


def finish_line():
    h.ribbon("Finish Sketch")


def select_line():
    h.fit()
    h.click_empty()
    h.check("clicked the line before the command", h.click_edge(V(20, 0, 15)))


def rib_start():
    st.menu("Rib")


def plain():
    p = panel()
    h.check("Rib dialog open", p is not None and p.kind == "rib")
    if p is None:
        return
    h.check("rib down to the plate: 40 x 10 x 2", st.near(vol(), PLATE + RIB), vol())
    h.check(
        "Draft Angle and Fillet Radius shown, both 0",
        p.draft.widget.isVisible()
        and p.fillet.widget.isVisible()
        and p.draft.value() == 0
        and p.fillet.value() == 0,
    )
    h.check(
        "no draft: no Pull Direction / Flip Pull / Thickness At",
        not p.pull.widget.isVisible() and not p.flip_pull.isVisible() and not p.thickness_at.isVisible(),
    )
    ui.type_into(p.draft.widget, "2")


def drafted():
    p = panel()
    h.check("2 deg draft, 2 thick at the bottom: 800 - 4000 tan 2", st.near(vol(), BOTTOM), vol())
    h.check(
        "Pull Direction, Flip Pull, Thickness At shown",
        p.pull.widget.isVisible() and p.flip_pull.isVisible() and p.thickness_at.isVisible(),
    )
    h.check(
        "the pull box says what it does when empty",
        "part to the curve" in p.pull.button.text(),
        p.pull.button.text(),
    )
    h.check("choose Thickness At Top", ui.choose(p.thickness_at, "Top"))


def at_top():
    p = panel()
    h.check("2 thick at the top: 800 + 4000 tan 2", st.near(vol(), TOP), vol())
    QtTest.QTest.mouseClick(p.pull.button, QtCore.Qt.LeftButton)


def pull_box():
    p = panel()
    h.check("the Pull Direction box takes the clicks", p.pull.button.isChecked() and p.active == "pull")
    h.fit()
    h.click(V(30, -6, 5))  # the plate's top face, on the near side of the rib


def pull_face():
    p = panel()
    pull = p.options.get("pull")
    h.check("the top face is the pull", pull is not None and pull[1].startswith("Face"), pull)
    h.check("the box names it", "Face" in p.pull.button.text(), p.pull.button.text())
    h.check("the Curve box takes the clicks again", p.active == "curves")
    h.check("pulled up like the default: same rib", st.near(vol(), TOP), vol())
    hole_steps.click_checkbox(p.flip_pull)


def flipped():
    p = panel()
    h.check(
        "pulled down, 2 thick at the top: narrower at the plate (800 - 4000 tan 2)",
        st.near(vol(), BOTTOM),
        vol(),
    )
    QtTest.QTest.mouseClick(p.pull.clear, QtCore.Qt.LeftButton)


def cleared():
    p = panel()
    h.check("the pull box is empty again", p.options.get("pull") is None)
    hole_steps.click_checkbox(p.flip_pull)


def unflipped():
    p = panel()
    h.check("default pull, at the top again", st.near(vol(), TOP), vol())
    h.check("choose Thickness At Bottom", ui.choose(p.thickness_at, "Bottom"))


def bottom_again():
    p = panel()
    h.check("back to the bottom", st.near(vol(), BOTTOM), vol())
    ui.type_into(p.draft.widget, "30")


def too_steep():
    p = panel()
    h.check("a 30 deg draft is refused: the rib comes to an edge", "edge" in p.message.text(), p.message.text())
    h.check("the last good rib stays", st.near(vol(), BOTTOM), vol())
    ui.type_into(p.draft.widget, "0")


def no_draft():
    p = panel()
    h.check("draft 0: the plain rib", st.near(vol(), PLATE + RIB), vol())
    h.check("message gone", p.message.text() == "", p.message.text())
    ui.type_into(p.fillet.widget, "1")


def filleted():
    p = panel()
    h.check("fillet 1 at both sides of the base: 80 (1 - pi/4)", st.near(vol(), FILLET1), vol())
    ui.type_into(p.fillet.widget, "20")


def fillet_too_big():
    p = panel()
    h.check("a 20 mm fillet is refused with the reason", "fillet" in p.message.text(), p.message.text())
    ui.type_into(p.fillet.widget, "1")


def fillet_and_draft():
    p = panel()
    h.check("fillet 1 again", st.near(vol(), FILLET1), vol())
    ui.type_into(p.draft.widget, "2")


def both():
    v = vol()
    s["both"] = v
    h.check("draft and fillet: less than the fillet alone, more than the draft alone", BOTTOM < v < FILLET1, v)
    h.task_button("OK")


def kept():
    rib = [o for o in h.body().Group if getattr(o, "Fission180Type", "") == "Rib"]
    h.check("one Rib step", len(rib) == 1)
    if rib:
        f = rib[0]
        h.check(
            "it keeps Draft Angle 2 and Fillet Radius 1",
            abs(float(f.DraftAngle) - 2) < 1e-9 and abs(f.FilletRadius.Value - 1) < 1e-9,
            (f.DraftAngle, f.FilletRadius),
        )
    h.check("the same part after OK", st.near(vol(), s["both"]), vol())


def undo():
    h.check("Undo button", ui.quick_access("Undo"))


def undone():
    h.check("Undo removes the rib", st.near(vol(), PLATE), vol())


def redo():
    h.check("Redo button", ui.quick_access("Redo"))


def redone():
    h.check("Redo brings it back", st.near(vol(), s["both"]), vol())


def edit():
    h.check("double-click Rib 1", st.edit_in_timeline("Rib 1"))


def editing():
    p = panel()
    h.check(
        "the edit shows 2 deg and 1 mm",
        p is not None and abs(p.draft.value() - 2) < 1e-9 and abs(p.fillet.value() - 1) < 1e-9,
        p and (p.draft.value(), p.fillet.value()),
    )
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel keeps it", st.near(vol(), s["both"]), vol())


h.run(
    "plastic_rib_draft",
    [
        new_design,
        pick_xy,
        draw_plate,
        finish_plate,
        extrude,
        extrude_distance,
        extrude_ok,
        plate,
        pick_xz,
        draw_line,
        finish_line,
        select_line,
        rib_start,
        plain,
        drafted,
        at_top,
        pull_box,
        pull_face,
        flipped,
        cleared,
        unflipped,
        bottom_again,
        too_steep,
        no_draft,
        filleted,
        fillet_too_big,
        fillet_and_draft,
        both,
        kept,
        undo,
        undone,
        redo,
        redone,
        edit,
        editing,
        cancelled,
    ],
    paced_by="state",
)
