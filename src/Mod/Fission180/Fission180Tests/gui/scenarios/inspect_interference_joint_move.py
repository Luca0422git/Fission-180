# SPDX-License-Identifier: LGPL-2.1-or-later
"""An Interference follows the components when a joint moves them (bug hunt 2026-12-18: after
Drive Joints moved a component away, INSPECT > Interference kept showing the old overlap,
marked up to date, also after a recompute: the analysis links the bodies, not the
components that place them, so a moved component told it nothing). Real input.

drawing_fixtures.assembly with the Post sunk 4 into the Plate (z 4..34, x 30..50, y 15..35):
the two overlap 20 * 20 * 4 = 1600. An as-built Slider along X between them (by script, as in
drawing_driven_assembly: the subject is the analysis).

  A  INSPECT > Interference, the Plate and the Post clicked, Compute: 1600; OK
  B  ASSEMBLE > Drive Joints, the Slider's row, 50 typed, OK: the Post stands at x 80..100,
     only touching the Plate: Interference1 reports no overlap and shows no red
  C  Ctrl+Z (the drive undone): 1600 again; Ctrl+Y: none again
  D  edited again from the browser: the dialog shows no overlap row; Esc
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}
OVERLAP = 20.0 * 20.0 * 4.0


def jm():
    from fission180 import joints

    return joints


def an():
    from fission180 import analysis

    return analysis


def new_design():
    s.new_design("InterferenceMove")()
    doc = App.ActiveDocument
    (state["plate"], _pb), (state["post"], body) = fx.assembly(doc)
    body.Tip.Placement.Base = V(30, 15, 4)  # sunk 4 into the Plate
    doc.recompute()
    best = None
    for i, face in enumerate(body.Shape.Faces):
        if abs(face.normalAt(0.5, 0.5).x - 1) > 1e-6:
            continue
        pick = jm().Pick(state["post"], body, "Face%d" % (i + 1))
        for snap in jm().snap_candidates(pick):
            dist = (snap["point"] - V(50, 25, 19)).Length
            if best is None or dist < best[0]:
                best = (dist, pick, snap)
    doc.openTransaction("As-built Joint")
    state["joint"] = jm().create_as_built_joint(
        doc, "slider", state["post"], state["plate"], best[1], best[2]
    )
    doc.commitTransaction()
    doc.recompute()
    h.check("an as-built Slider", state["joint"].Label == "Slider 1", state["joint"].Label)
    h.fit()


def interference():
    found = an().of_kind(App.ActiveDocument, an().INTERFERENCE_KIND)
    return found[0] if found else None


def overlap():
    """The overlap Interference1 stores (0 when it reports none)."""
    obj = interference()
    return sum(v for _a, _b, v in an().results(obj)) if obj is not None else -1.0


def reports(volume):
    def condition():
        return abs(overlap() - volume) < 1e-3

    condition.__doc__ = "Interference1 to report %g" % volume
    return condition


# -- A ------------------------------------------------------------------------------------------
def a_start():
    h.click_empty()
    ins.menu("INSPECT", "Interference")


def a_plate():
    from fission180 import interference_ui

    h.check("Interference open", isinstance(b.active_panel(), interference_ui.InterferencePanel))
    h.click(V(10, 10, 8))


def a_post():
    h.click(V(40, 25, 34))


def a_compute():
    p = b.active_panel()
    h.check("A the Plate and the Post picked", len(p.picked) == 2, p.picked)
    di.click(p.compute)


def a_result():
    p = b.active_panel()
    rows = p.rows()
    h.check("A one overlap of 1600", len(rows) == 1 and rows[0][3] == "1600.000 mm^3", rows)
    h.task_button("OK")


def a_kept():
    h.check("A Interference1 kept with 1600", abs(overlap() - OVERLAP) < 1e-3, overlap())
    h.shot("1-overlap")


# -- B ------------------------------------------------------------------------------------------
def b_drive():
    h.click_empty()
    j.menu("Drive Joints")


def b_row():
    t.click_row("Slider 1")


def b_type():
    p = j.panel()
    h.check("B Drive Joints took the joint", p is not None and p.joint is state["joint"])
    s.type_value(p.slide.widget, "50")


def b_ok():
    j.ok()


def b_check():
    slide = jm().value(state["joint"])[1]
    h.check("B the joint is driven to 50", abs(slide - 50) < 1e-6, slide)
    h.wait_for(reports(0.0), "the Interference to follow the moved Post")
    obj = interference()
    h.check("B no overlap after the Post moved away", an().results(obj) == [], obj.Results)
    h.check("B nothing drawn red", obj.Overlap.isNull() or obj.Overlap.Volume < 1e-6)
    h.check("B the analysis is up to date", "Touched" not in obj.State, obj.State)
    h.shot("2-moved")


# -- C ------------------------------------------------------------------------------------------
def c_undo():
    s.undo()


def c_undone():
    slide = jm().value(state["joint"])[1]
    h.check("C Ctrl+Z undid the drive", abs(slide) < 1e-6, slide)
    h.wait_for(reports(OVERLAP), "the Interference to follow the undo")
    h.check("C the overlap is back: 1600", abs(overlap() - OVERLAP) < 1e-3, overlap())
    s.redo()


def c_redone():
    h.wait_for(reports(0.0), "the Interference to follow the redo")
    h.check("C ...and gone again after Ctrl+Y", abs(overlap()) < 1e-3, overlap())


# -- D ------------------------------------------------------------------------------------------
def d_select():
    h.click_empty()
    t.click_row("Interference1")


def d_edit():
    ins.menu("INSPECT", "Interference")


def d_dialog():
    from fission180 import interference_ui

    p = b.active_panel()
    h.check("D opens to edit", isinstance(p, interference_ui.InterferencePanel) and p.editing)
    if isinstance(p, interference_ui.InterferencePanel):
        h.check("D the dialog lists no overlap", p.rows() == [], p.rows())
    ins.press_escape()


def d_closed():
    h.check("D Esc closes", not Gui.Control.activeDialog())
    h.check("no pop-ups", not h.popups(), h.popups())


h.run(
    "inspect_interference_joint_move",
    [new_design, a_start, a_plate, a_post, a_compute, a_result, a_kept]
    + [b_drive, b_row, b_type, b_ok, b_check]
    + [c_undo, c_undone, c_redone]
    + [d_select, d_edit, d_dialog, d_closed],
    paced_by="state",
)
