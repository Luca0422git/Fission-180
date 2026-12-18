# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing of an assembly follows Drive Joints (bug hunt 2026-12-18: after a component was
driven, the drawing kept its old pose, "Up-to-date", also after a recompute and in the
exported PDF / DXF: a view links its bodies, not their component, so moving the component
told it nothing). Real input for what is tested.

drawing_fixtures.assembly: Plate (80 x 50 x 8) and Post (20 x 20 x 30, x 30..50) on it;
an as-built Slider between them along X, at the Post's +X face (made by script with the
dialog's own function: the subject is the drawing).

  A  File > New Drawing, Full Assembly, base view Top at 1:1: the view is 80 wide (the Plate)
  B  Workspace > Design; ASSEMBLE > Drive Joints, the joint's row, 50 typed, OK: the Post
     stands at x 80..100; Workspace > Drawing: the view is redrawn, 100 wide
  C  the drawing exported to PDF and DXF (by script): both written, no error
  D  Workspace > Design, Ctrl+Z (the drive undone); the drawing: 80 wide again; Ctrl+Y: 100
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}


def jm():
    from fission180 import joints

    return joints


def new_design():
    s.new_design("DrivenAsm")()
    doc = App.ActiveDocument
    (state["plate"], _pb), (state["post"], body) = fx.assembly(doc)
    best = None
    for i, face in enumerate(body.Shape.Faces):
        if abs(face.normalAt(0.5, 0.5).x - 1) > 1e-6:
            continue
        pick = jm().Pick(state["post"], body, "Face%d" % (i + 1))
        for snap in jm().snap_candidates(pick):
            dist = (snap["point"] - V(50, 25, 23)).Length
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


def width():
    from fission180 import drawing

    w, _h = drawing.view_extent(d.bases()[0])
    return 2 * w


def drawn(wide):
    def condition():
        return abs(width() - wide) < 1e-3

    condition.__doc__ = "the view to be drawn %g wide" % wide
    return condition


def a_check():
    state["label"] = d.page().Label
    h.check("A the view is 80 wide (the Plate)", abs(width() - 80) < 1e-3, width())


def b_design():
    d.workspace("Design")


def b_drive():
    h.fit()
    j.menu("Drive Joints")


def b_row():
    t.click_row("Slider 1")


def b_type():
    p = j.panel()
    h.check("B Drive Joints took the joint", p is not None and p.joint is state["joint"])
    s.type_value(p.slide.widget, "50")


def b_ok():
    j.ok()


def b_driven():
    slide = jm().value(state["joint"])[1]
    h.check("B the joint is driven to 50", abs(slide - 50) < 1e-6, slide)
    d.workspace("Drawing", state["label"])


def b_check():
    h.wait_for(drawn(100), "the view to show the driven Post")
    h.check("B the drawing shows the Post where it was driven: 100 wide", abs(width() - 100) < 1e-3)


def c_export():
    from fission180 import drawing_sheets

    folder = tempfile.mkdtemp()
    for kind, export in (("pdf", drawing_sheets.export_pdf), ("dxf", drawing_sheets.export_dxf)):
        path = os.path.join(folder, "driven.%s" % kind)
        export(d.page(), path)
        h.check("C the %s is written" % kind.upper(), os.path.getsize(path) > 1000, path)


def d_design():
    d.workspace("Design")


def d_undo():
    s.undo()


def d_drawing():
    slide = jm().value(state["joint"])[1]
    h.check("D Ctrl+Z undid the drive", abs(slide) < 1e-6, slide)
    d.workspace("Drawing", state["label"])


def d_undone():
    h.wait_for(drawn(80), "the view to show the Post back")
    h.check("D the drawing follows the undo: 80 wide", abs(width() - 80) < 1e-3)
    s.redo()


def d_redone():
    h.wait_for(drawn(100), "the view to show the Post driven again")
    h.check("D ...and the redo: 100 wide", abs(width() - 100) < 1e-3)


h.run(
    "drawing_driven_assembly",
    [new_design]
    + d.drawing_steps("asm", base_at=(150.0, 180.0), scale="1:1", orientation="Top")
    + [a_check, b_design, b_drive, b_row, b_type, b_ok, b_driven, b_check, c_export]
    + [d_design, d_undo, d_drawing, d_undone, d_redone],
    paced_by="state",
)
