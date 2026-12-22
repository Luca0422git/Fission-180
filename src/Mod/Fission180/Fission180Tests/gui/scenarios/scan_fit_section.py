# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fit Curves to Mesh Section (fission180/sketch_fit_section_tool.py): from a scan to a part.

The scan: a plate 60 x 40 x 10 with corners of radius 8 and a hole of diameter 12 at its
middle, as triangles. Its section at 5 mm is cut (Create Mesh Section Sketch) and edited.

A  CREATE > Fit Curves to Mesh Section: its panel, Lines and Arcs, OK greyed.
B  Clicks on the outline and on the hole: 4 lines, 4 arcs and 1 circle, Max Deviation small.
   A second click on the outline drops it, a third takes it again.
C  OK: 9 curves, the radii 8 and 6, every section line construction, one undo step; the
   profile is the plate's own area: 60 x 40 - (4 - pi) 64 - 36 pi = 2231.97 mm2.
D  Undo: nothing left of it.
E  Line: two clicks on the long side; Arc: from the line's end to the next side; the ends
   are joined. Esc: nothing made.
F  A sketch without a section: the command says what to do and does not start.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as wi

V = App.Vector
s = {}
PANEL = "Fission180FitSectionPanel"
AREA = 60 * 40 - (4 - math.pi) * 64 - math.pi * 36


def panel():
    w = Gui.getMainWindow().findChild(QtWidgets.QFrame, PANEL)
    return w if w is not None and w.isVisible() else None


def widget(name):
    from fission180 import sketch_panel_buttons

    return sketch_panel_buttons.find(panel(), name)


def fitting():
    t = st.tool()
    return t if t is not None and t.title == "Fit Curves to Mesh Section" else None


def sk():
    return s["sk"]


def setup():
    import MeshPart
    import Part

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Scan")
    plate = Part.makeBox(60, 40, 10, V(-30, -20, 0))
    plate = plate.makeFillet(8, [e for e in plate.Edges if abs(e.tangentAt(0).z) > 0.9])
    plate = plate.cut(Part.makeCylinder(6, 10))
    triangles = MeshPart.meshFromShape(Shape=plate, LinearDeflection=0.02, AngularDeflection=0.2)
    base = doc.addObject("Mesh::Feature", "Scan")
    base.Mesh = triangles
    frame = App.Placement(V(0, 0, 5), App.Rotation())
    from fission180 import mesh_cut_ui

    s["sk"] = st.s["sk"] = mesh_cut_ui.make_section_sketch(doc, base, frame, None)
    doc.recompute()
    s["count"] = len(sk().Geometry)
    s["cons"] = len(sk().Constraints)
    doc.clearUndos()
    h.fit()
    Gui.getMainWindow().activateWindow()


def edit():
    Gui.ActiveDocument.setEdit(sk().Name)


def edited():
    h.wait_for(lambda: h.in_sketch() is not None, "the section sketch to open")
    h.fit(iso=False)


def a_start():
    si.menu_item("CREATE", "Fit Curves to Mesh Section")


def a_panel():
    h.wait_for(lambda: panel() is not None, "the FIT CURVES TO MESH SECTION panel")
    t = fitting()
    if not h.check("A: the tool runs", t is not None, st.tool_title()):
        return
    h.check("A: two section lines found", len(t.found) == 2, len(t.found))
    h.check("A: Lines and Arcs offered", widget("Fission180FitSectionType").currentText() == "Lines and Arcs")
    h.check("A: OK greyed", not widget(PANEL + "OK").isEnabled())


def b_outline():
    st.click(V(0, -20, 0))


def b_hole():
    h.check("B: 4 lines, 4 arcs", fitting().count_text() == "4 lines, 4 arcs", fitting().count_text())
    h.shot("B-outline")
    st.click(V(6, 0, 0))


def b_both():
    text = fitting().count_text()
    h.check("B: and the circle", text == "4 lines, 4 arcs, 1 circle", text)
    h.check("B: Max Deviation under 0.05 mm", fitting().deviation < 0.05, fitting().deviation)
    h.check(
        "B: the panel says it",
        widget("Fission180FitSectionDeviation").text().endswith("mm")
        and widget("Fission180FitSectionLines").text() == "2 selected",
    )
    st.click(V(0, 20, 0))


def b_dropped():
    h.check("B: a second click drops the outline", fitting().count_text() == "1 circle", fitting().count_text())
    st.click(V(0, 20, 0))


def c_ok():
    h.check("C: picked again", len(fitting().fits) == 2, fitting().fits)
    h.shot("C-ready")
    wi.click(widget(PANEL + "OK"))


def c_made():
    import Part

    h.settle("the fitted curves")
    h.check("C: the panel is gone", panel() is None and fitting() is None)
    new = range(s["count"], len(sk().Geometry))
    kinds = sorted(sk().Geometry[i].TypeId.split("Geom")[1] for i in new)
    h.check(
        "C: 9 curves", kinds == ["ArcOfCircle"] * 4 + ["Circle"] + ["LineSegment"] * 4, kinds
    )
    radii = sorted(round(sk().Geometry[i].Radius, 2) for i in new if hasattr(sk().Geometry[i], "Radius"))
    h.check("C: radii 6 and 8", radii == [6.0] + [8.0] * 4, radii)
    h.check(
        "C: the section lines are construction",
        all(sk().getConstruction(i) for i in range(s["count"]))
        and not any(sk().getConstruction(i) for i in new),
    )
    h.check("C: the sketch solves", sk().solve() == 0)
    App.ActiveDocument.recompute()
    area = Part.makeFace(sk().Shape, "Part::FaceMakerBullseye").Area
    h.check("C: the profile's area %.2f" % AREA, abs(area - AREA) < 1.0, area)
    names = App.ActiveDocument.UndoNames
    h.check("C: one undo step", names[:1] == ["Fit Curves to Mesh Section"], names)
    h.shot("C-made")
    st.undo()


def d_undone():
    h.settle("undo")
    h.check(
        "D: as before",
        len(sk().Geometry) == s["count"]
        and len(sk().Constraints) == s["cons"]
        and not sk().getConstruction(0),
        (len(sk().Geometry), len(sk().Constraints)),
    )


def e_line_type():
    h.wait_for(lambda: panel() is not None, "the panel again")
    widget("Fission180FitSectionType").setCurrentText("Line")


def e_first():
    h.check("E: Line asks for its start", "starts" in fitting().hint_text(), fitting().hint_text())
    st.click(V(-15, -20, 0))


def e_second():
    h.check("E: then for its end", "ends" in fitting().hint_text(), fitting().hint_text())
    st.click(V(22, -20, 0))


def e_line():
    t = fitting()
    h.check("E: one line", t.count_text() == "1 line", (t.count_text(), t.note))
    widget("Fission180FitSectionType").setCurrentText("Arc")


def e_kept():
    t = fitting()
    h.check("E: the straight piece stays a line, Arc is next", t.count_text() == "1 line", t.count_text())
    st.click(V(22, -20, 0))


def e_arc_end():
    st.click(V(30, -12, 0))


def e_arc():
    t = fitting()
    h.check("E: a line and an arc", t.count_text() == "1 line, 1 arc", (t.count_text(), t.note))
    curves, joints = t.results[0]
    h.check("E: joined, running on smoothly", len(joints) == 1 and joints[0][4], joints)
    h.check("E: the arc's radius 8", abs(curves[1]["radius"] - 8) < 0.1, curves[1])
    h.shot("E-pieces")
    st.esc()


def e_left():
    h.settle("Esc")
    h.check(
        "E: Esc makes nothing",
        fitting() is None and panel() is None and len(sk().Geometry) == s["count"],
        len(sk().Geometry),
    )


def f_empty():
    Gui.ActiveDocument.resetEdit()


def f_sketch():
    h.wait_for(lambda: h.in_sketch() is None, "the sketch to close")
    h.ribbon("Create Sketch")


def f_plane():
    pl.click_square("XZ_Plane")


def f_start():
    h.wait_for(lambda: h.in_sketch() is not None, "the plain sketch to open")
    si.menu_item("CREATE", "Fit Curves to Mesh Section")


def f_told():
    h.settle("the message")
    h.check("F: nothing starts", fitting() is None and panel() is None)
    h.check(
        "F: it says what to do",
        "holds no mesh section" in h.report_text(),
    )
    Gui.ActiveDocument.resetEdit()


def end():
    h.expect_no_errors("Fit Curves to Mesh Section")


STEPS = [
    setup,
    edit,
    edited,
    a_start,
    a_panel,
    b_outline,
    b_hole,
    b_both,
    b_dropped,
    c_ok,
    c_made,
    d_undone,
    a_start,
    e_line_type,
    e_first,
    e_second,
    e_line,
    e_kept,
    e_arc_end,
    e_arc,
    e_left,
    f_empty,
    f_sketch,
    f_plane,
    f_start,
    f_told,
    end,
]

h.run("scan_fit_section", si.watched(STEPS), paced_by="state")
