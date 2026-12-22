# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D Print to a 3MF with the colours of the design (never-lose-work, 2026-12-22).

Two boxes: Red (20 x 10 x 5: 1000 mm3, all red, its top face blue) and Glass (10 x 10 x 10:
1000 mm3, green, half see-through).

  A  3D Print, 3MF, Send to a stand-in slicer: it gets the file; read with a reader of this
     file's own: Red's triangles are red but for its top (20 x 10 = 200 mm2 of blue), Glass is
     green with its see-through share, the names, millimetres, each part 1000 mm3.
  B  The message about what is left out does not speak of colours any more; for an STL it does.
  C  One File Per Body (Save As Mesh's way): each file has its own body's colours only.
  D  No look given to any body: the file says nothing about colours.
"""

import os
import stat
import tempfile
import zipfile
from xml.etree import ElementTree

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

CORE = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
RED, BLUE, GREEN = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)
s = {}


def read(path):
    """{name: {"colours": {word: area}, "volume"}}, unit"""
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
    words = [b.get("displaycolor") for b in root.iter(CORE + "base")]
    found = {}
    for thing in root.iter(CORE + "object"):
        points = [App.Vector(*(float(v.get(a)) for a in "xyz")) for v in thing.iter(CORE + "vertex")]
        own = thing.get("pindex")
        areas, volume = {}, 0.0
        for t in thing.iter(CORE + "triangle"):
            a, b, c = (points[int(t.get(k))] for k in ("v1", "v2", "v3"))
            which = t.get("p1", own)
            word = words[int(which)] if which is not None else None
            areas[word] = areas.get(word, 0.0) + (b - a).cross(c - a).Length / 2.0
            volume += a.dot(b.cross(c)) / 6.0
        found[thing.get("name")] = {
            "colours": {k: round(v, 3) for k, v in areas.items()},
            "volume": round(volume, 3),
        }
    return found, root.get("unit")


def box(label, x, size):
    doc = App.ActiveDocument
    body = doc.addObject("PartDesign::Body", "Body")
    step = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(step)
    step.Length, step.Width, step.Height = size
    body.Placement.Base = App.Vector(x, 0, 0)
    body.Label = label
    doc.recompute()
    return body


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import export

    s["folder"] = tempfile.mkdtemp(prefix="fission180-print-colours-")
    s["doc"] = App.newDocument("Lamp")
    s["red"], s["glass"] = box("Red", 0, (20, 10, 5)), box("Glass", 40, (10, 10, 10))
    # D first: no look given
    path = os.path.join(s["folder"], "Plain.3mf")
    export.export_mesh_files(s["doc"], [s["red"], s["glass"]], "3MF", path)
    found, _unit = read(path)
    h.check("D no look given: no colours in the file", found["Red"]["colours"] == {None: 700.0}, found)


def coloured():
    from fission180 import appearance, export_ui

    red, glass = s["red"], s["glass"]
    appearance.set_body(red, appearance.custom(RED))
    tip = red.Tip
    top = [
        "Face%d" % (i + 1)
        for i, f in enumerate(tip.Shape.Faces)
        if abs(f.CenterOfMass.z - 5) < 1e-6
    ]
    appearance.set_faces(red, tip, top, appearance.custom(BLUE))
    appearance.set_body(glass, appearance.custom(GREEN, transparency=0.5))
    for body in (red, glass):
        appearance.apply(body)
    # the stand-in slicer: writes down what it was given
    s["got"] = os.path.join(s["folder"], "slicer.log")
    program = os.path.join(s["folder"], "slicer.sh")
    with open(program, "w") as handle:
        handle.write('#!/bin/sh\necho "$1" > "%s.part" && mv "%s.part" "%s"\n' % ((s["got"],) * 3))
    os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
    Gui.runCommand("Fission180_3DPrint")
    d = export_ui.PrintDialog.last
    h.check("A the dialog is open", d is not None and d.isVisible())
    d.other_program = program
    from fission180 import slicer_core

    d.set_target(slicer_core.OTHER)
    d.program.setText(program)
    d.format.setCurrentText("3MF")
    d.bodies.tick_all(True)
    h.check("A sent", d.save() is True, d.message.text())


coloured.done = lambda: os.path.isfile(s["got"])
coloured.done_what = "the slicer to be started with the file"


def slicer_reads():
    with open(s["got"]) as handle:
        path = handle.read().strip()
    found, unit = read(path)
    h.check("A millimetres", unit == "millimeter", unit)
    h.check("A the names", sorted(found) == ["Glass", "Red"], sorted(found))
    h.check("A both are 1000 mm3", [v["volume"] for v in found.values()] == [1000.0, 1000.0], found)
    red, glass = found["Red"]["colours"], found["Glass"]["colours"]
    h.check("A Red is red with a blue top", red == {"#FF0000": 500.0, "#0000FF": 200.0}, red)
    h.check("A Glass is green, half see-through", glass == {"#00FF0080": 600.0}, glass)


def words():
    from fission180 import export, export_report

    both = [s["red"], s["glass"]]
    said = " ".join(e["text"] for e in export_report.losses(s["doc"], both, "3MF"))
    h.check("B nothing about colours for a 3MF", "colour" not in said, said)
    said = " ".join(e["text"] for e in export_report.losses(s["doc"], both, "STL (Binary)"))
    h.check("B an STL still says it", "the colours of 2 bodies" in said, said)
    files = export.export_mesh_files(s["doc"], both, "3MF", os.path.join(s["folder"], "Each.3mf"), per_body=True)
    each = [read(path)[0] for path, _count in files]
    h.check("C two files", len(each) == 2, files)
    h.check("C Red's own colours", set(each[0]["Red"]["colours"]) == {"#FF0000", "#0000FF"}, each[0])
    h.check("C Glass' own", set(each[1]["Glass"]["colours"]) == {"#00FF0080"}, each[1])


h.run("lose_print_colours", [setup, coloured, slicer_reads, words], paced_by="state")
