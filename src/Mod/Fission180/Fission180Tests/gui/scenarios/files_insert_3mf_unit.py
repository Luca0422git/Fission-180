# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3MF that says its unit comes in at that unit (files bug hunt, 2026-12-18).

A 3MF file names its unit (`<model unit="inch">`); STL and OBJ do not. Insert Mesh started
at the design's unit whatever the file said, and FreeCAD reads the file's numbers as they
are: a part exported from Fission 180 as 3MF in inches (Export, Unit Type Inch) came back
25.4 times too small, with no word. Now Unit Type starts at the unit the 3MF names (it can
still be changed); STL and OBJ start at the design's unit as before.

Setup (in code, as a file made elsewhere): a 20 x 10 x 5 mm box exported as 3MF with Unit
Type Inch, and as STL. Then only real input, in a new mm design:
  A  INSERT > Insert Mesh with the 3MF: Unit Type Inch, the mesh is 20 x 10 x 5 mm. Unit Type
     Millimeter: the numbers as mm (0.787 x 0.394 x 0.197). Cancel.
  B  INSERT > Insert Mesh with the STL: Unit Type Millimeter (the design's), 20 x 10 x 5. Cancel.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

s = {}


def mesh():
    found = i.mesh_bodies()
    return found[-1] if found else None


def setup():
    from fission180 import export

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("Made")
    body = d.addObject("PartDesign::Body", "Body")
    box = d.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = 20, 10, 5
    d.recompute()
    folder = tempfile.mkdtemp(prefix="fission180-3mf-unit-")
    s["3mf"] = export.export_mesh_files(d, [body], "3MF", os.path.join(folder, "box in"), unit="Inch")[0][0]
    s["stl"] = export.export_mesh_files(d, [body], "STL (Binary)", os.path.join(folder, "box"))[0][0]
    App.closeDocument(d.Name)
    App.newDocument("Insert3mf")
    h.fit()


def a_open():
    i.use_file(s["3mf"])
    h.fit()
    h.ribbon("Insert Mesh")


def a_inch():
    p = i.panel()
    h.check("A Insert Mesh dialog", p is not None and p.title == "Insert Mesh", p)
    if p is None:
        return
    h.check("A Unit Type: the 3MF's own, Inch", p.unit.currentText() == "Inch", p.unit.currentText())
    m = mesh()
    h.check("A 20 x 10 x 5 mm", m is not None and i.bbox(m) == (0, 0, 0, 20, 10, 5), m and i.bbox(m))
    b.choose(p.unit, "Millimeter")


def a_millimetres():
    m = mesh()
    want = (0, 0, 0, round(20 / 25.4, 3), round(10 / 25.4, 3), round(5 / 25.4, 3))
    h.check("A Millimeter: the numbers as mm", m is not None and i.bbox(m) == want, m and i.bbox(m))
    h.task_button("Cancel")


def b_open():
    h.check("A cancelled: no mesh body", not i.mesh_bodies())
    i.use_file(s["stl"])
    h.fit()
    h.ribbon("Insert Mesh")


def b_stl():
    p = i.panel()
    h.check(
        "B an STL starts at the design's unit",
        p is not None and p.unit.currentText() == "Millimeter",
        p and p.unit.currentText(),
    )
    m = mesh()
    h.check("B 20 x 10 x 5 mm", m is not None and i.bbox(m) == (0, 0, 0, 20, 10, 5), m and i.bbox(m))
    h.task_button("Cancel")


h.run(
    "files_insert_3mf_unit",
    [setup, a_open, a_inch, a_millimetres, b_open, b_stl],
    paced_by="state",
)
