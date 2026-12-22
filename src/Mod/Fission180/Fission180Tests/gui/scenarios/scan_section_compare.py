# SPDX-License-Identifier: LGPL-2.1-or-later
"""A scan beside the part rebuilt from it: Section Analysis cuts both; a mesh body copied and
pasted.

The scan: a closed 40 x 30 x 10 mesh block with a 10 x 10 square hole down its middle. The part:
a 38 x 28 x 10 box in the same place.

A  A section along XZ at the middle: the mesh body is clipped as the solid is; its cut face is
   10 x (40 - 10) = 300 mm2, the solid's 10 x 38 = 380.
B  The mesh body hidden: its cut face goes; shown: back.
C  The analysis deleted: no clip is left on the mesh body.
D  Ctrl+C, Ctrl+V on the mesh body: its Move/Copy with Create Copy on; 60 mm along X, OK: two
   mesh bodies, 60 mm apart, one undo step.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import mesh_steps as m

V = App.Vector
s = {}


def setup():
    import Mesh
    import MeshPart
    import Part

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Compare")
    block = Part.makeBox(40, 30, 10, V(-20, -15, 0)).cut(Part.makeBox(10, 10, 10, V(-5, -5, 0)))
    scan = doc.addObject("Mesh::Feature", "Scan")
    scan.Mesh = MeshPart.meshFromShape(Shape=block, MaxLength=4.0)
    part = doc.addObject("Part::Feature", "Part")
    part.Shape = Part.makeBox(38, 28, 10, V(-19, -14, 0))
    doc.recompute()
    doc.clearUndos()
    s.update(scan=scan, part=part)
    del Mesh
    h.fit()


def clips(obj):
    from fission180 import section_ui

    return len(section_ui._clip_nodes(obj.ViewObject.RootNode))


def areas():
    caps = s["cut"].ViewObject.Proxy._caps
    return {k: round(sum(f.Area for f in cap.faces), 1) for k, cap in caps.items()}


def a_section():
    from fission180 import section, section_ui

    doc = App.ActiveDocument
    plane = doc.addObject("App::Plane", "Cut")
    plane.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
    s["cut"] = section.make(doc, (plane, ""), None)
    section_ui.make_view(s["cut"])
    doc.recompute()
    section_ui.schedule(doc)


def a_cut():
    h.wait_for(lambda: clips(s["scan"]) == 1, "the mesh body to be cut")
    h.check("A: both cut", clips(s["part"]) == 1 and clips(s["scan"]) == 1)
    h.check("A: the cut faces", areas() == {"Scan": 300.0, "Part": 380.0}, areas())
    h.shot("A-cut")
    s["scan"].ViewObject.Visibility = False


def b_hidden():
    h.wait_for(lambda: "Scan" not in areas(), "its cut face to go")
    h.check("B: hidden: only the part's", areas() == {"Part": 380.0}, areas())
    s["scan"].ViewObject.Visibility = True


def b_shown():
    h.wait_for(lambda: "Scan" in areas(), "its cut face to come back")
    h.check("B: shown again", areas().get("Scan") == 300.0, areas())
    App.ActiveDocument.removeObject(s["cut"].Name)


def c_gone():
    h.wait_for(lambda: clips(s["scan"]) == 0, "the clip to go")
    h.check("C: no clip left", clips(s["scan"]) == 0 and clips(s["part"]) == 0)
    App.ActiveDocument.clearUndos()
    m.mesh_tab()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["scan"])
    Gui.runCommand("Fission180_Copy")
    Gui.runCommand("Fission180_Paste")


def d_paste():
    h.wait_for(lambda: type(m.panel()).__name__ == "MeshMovePanel", "Move/Copy of the mesh body")
    p = m.panel()
    h.check("D: Create Copy is on", p.copy.isChecked())
    m.type_field(p.free_fields["move", 0], "60")


def d_ok():
    h.task_button("OK")


def d_two():
    from fission180 import mesh

    shown = [o for o in m.mesh_objects() if m.shown(o)]
    middles = sorted(round(mesh.global_mesh(o).BoundBox.Center.x, 3) for o in shown)
    h.check("D: two mesh bodies, 60 mm apart", middles == [0.0, 60.0], middles)
    h.check("D: one undo step", len(App.ActiveDocument.UndoNames) == 1, App.ActiveDocument.UndoNames)
    h.expect_no_errors("sections and copies of mesh bodies")


h.run(
    "scan_section_compare",
    [setup, a_section, a_cut, b_hidden, b_shown, c_gone, d_paste, d_ok, d_two],
    paced_by="state",
)
