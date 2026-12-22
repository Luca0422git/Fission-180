# SPDX-License-Identifier: LGPL-2.1-or-later
"""A scan as scanners give it, from the file to a solid with a timeline; only real input.

The scan (headless/scan_samples.py): a bracket with 2 mm holes and edges rounded by 1 mm, 0.05 mm
of noise on about 38,000 triangles, a patch missing, standing askew.

A  INSERT > Insert Mesh with the file, OK: a mesh body, not closed.
B  MESH > Repair, click it, OK: closed.
C  MESH > Convert Mesh, click it: a solid of 14 faces: 8 flat, 6 round (both 2 mm holes, the 7 mm
   one, the fillet, two corners); the dialog says the noise was cleaned and the small rounded
   edges were left sharp. OK: the solid shows, the scan is hidden.
D  Fillet, a click on a sharp edge of the base, 1 typed, OK: the edges that run on from it are
   round again, 1 mm.
E  The timeline has Repair, Convert Mesh and Fillet; Ctrl+Z three times and Ctrl+Y three times:
   the same solid.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m
from Fission180Tests.headless import scan_samples

V = App.Vector
PLACE = App.Placement(V(*scan_samples.PLACE[0]), App.Rotation(*scan_samples.PLACE[1]))
state = {}


def setup():
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-scan-"), "bracket.stl")
    scan_samples.bracket_scan().write(path)
    state["path"] = path


setup.timeout_s = 120


def solid():
    found = [x for x in s.bodies() if x.Shape.Solids]
    return found[-1] if found else None


def round_radii():
    return sorted(
        f.Surface.Radius for f in solid().Shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"
    )


def look():
    """From above the bracket's front (its own axes), so that the base's front edge shows."""
    way = PLACE.Rotation.multVec(V(-0.5, 1.0, -1.0)).normalize()
    up = PLACE.Rotation.multVec(V(0, 0, 1))
    right = way.cross(up).normalize()
    Gui.ActiveDocument.ActiveView.setCameraOrientation(
        App.Rotation(right, right.cross(way), way * -1.0).Q
    )
    Gui.ActiveDocument.ActiveView.fitAll()


def on_scan():
    """A point on the base's front side."""
    return PLACE.multVec(V(20, 0, 2.5))


# -- A ---------------------------------------------------------------------------------------------
def a_insert():
    i.use_file(state["path"])
    h.ribbon("Insert Mesh")


def a_ok():
    h.task_button("OK")


def a_check():
    h.check("A: one mesh body", len(m.bodies()) == 1, m.bodies())
    h.check("A: with its hole", not m.closed(m.bodies()[0]))
    look()
    m.mesh_tab()


# -- B ---------------------------------------------------------------------------------------------
def b_repair():
    h.ribbon("Repair")


def b_click():
    h.click(on_scan())


def b_ok():
    h.wait_for(lambda: m.steps("MeshRepair"), "the Repair step", 60)
    h.task_button("OK")


b_ok.timeout_s = 90


def b_check():
    h.check("B: closed", m.closed(m.bodies()[0]), m.analysis(m.bodies()[0]))


# -- C ---------------------------------------------------------------------------------------------
def c_convert():
    look()
    h.ribbon("Convert Mesh")


def c_click():
    h.click(on_scan())


c_click.timeout_s = 150


def c_made():
    h.wait_for(lambda: solid() is not None, "the solid", 120)
    kinds = [f.Surface.TypeId for f in solid().Shape.Faces]
    h.check("C: 14 faces, 8 of them flat", (len(kinds), kinds.count("Part::GeomPlane")) == (14, 8), kinds)
    want = [1.0, 1.0, 3.5, 4.0, 6.0, 6.0]
    got = round_radii()
    h.check(
        "C: the holes, the fillet and the corners",
        len(got) == 6 and all(abs(x - y) < 0.1 for x, y in zip(got, want)),
        got,
    )
    text = m.panel().info.text()
    h.check("C: the noise and the sharp edges are said", "noise" in text and "Fillet" in text, text)
    h.shot("converted")
    h.task_button("OK")


c_made.timeout_s = 150


def c_check():
    h.check("C: the scan is hidden", not m.shown(m.bodies()[0]))
    state["volume"] = solid().Shape.Volume


# -- D ---------------------------------------------------------------------------------------------
def d_fillet():
    look()
    i.ribbon_tab("SOLID")
    h.ribbon("Fillet")


def d_edge():
    h.click_edge(PLACE.multVec(V(20, 0, 5)))


def d_type():
    p = b.blend_panel()
    if h.check("D: one edge picked", p is not None and len(p.refs) == 1, p and p.refs):
        b.type_into(p.radius.widget, "1")


def d_ok():
    h.shot("fillet")
    h.task_button("OK")


def d_check():
    small = [r for r in round_radii() if abs(r - 1.0) < 1e-6]
    h.check("D: rounds of 1 mm all along the chain", len(small) >= 5, round_radii())
    h.check("D: a valid solid", solid().Shape.isValid())
    state["after"] = solid().Shape.Volume
    # (the edges that run on smoothly from the one picked: twice 25 mm of base, 9.4 round the
    # corner, 6.3 along the fillet and 13 up the wall, and 14 across the end: 121 mm, with a
    # corner of 1 x 1 less a quarter disc, 0.2146 mm2, off each: 26 mm3)
    h.check("D: the corner taken off", abs(state["volume"] - state["after"] - 26.0) < 1.5,
            state["volume"] - state["after"])


# -- E ---------------------------------------------------------------------------------------------
def e_timeline():
    titles = b.timeline_titles()
    for word in ("Repair", "Convert Mesh", "Fillet"):
        h.check("E: %s in the timeline" % word, any(word in t for t in titles), titles)
    for _ in range(3):
        s.undo()


def e_undone():
    h.check("E: undone", solid() is None, s.bodies())
    for _ in range(3):
        s.redo()


def e_again():
    h.check("E: the same solid again", solid() is not None and abs(solid().Shape.Volume - state["after"]) < 1e-3)
    h.expect_no_errors("a scan to a solid")


h.run(
    "scan_noisy_bracket",
    [
        i.new_design("Scan"), setup, a_insert, a_ok, a_check, b_repair, b_click, b_ok, b_check,
        c_convert, c_click, c_made, c_check, d_fillet, d_edge, d_type, d_ok, d_check,
        e_timeline, e_undone, e_again,
    ],
    paced_by="state",
)
