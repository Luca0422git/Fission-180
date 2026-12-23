# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > CREATE > Code: a program saved under a name, started from again, exported and imported as a text file, and an
OpenSCAD file read with the list of what it could not read.

By hand: the plate of the OpenSCAD file is 20 x 20 x 5 less a hole of 4 mm: 2000 - 20 pi."""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from fission180 import code_programs, code_ui, mass_exact

s = {}
SCAD = "// a tile\nsize = 20;\ndifference() {\n  cube([size, size, 5]);\n  translate([10, 10, -1]) cylinder(h=7, d=4);\n}\n" \
       "hull() { cube(1); sphere(1); }\n"


def panel():
    p = code_ui.CodePanel.last
    return p if p is not None and not p._closed else None


def quiet():
    p = panel()
    return p is not None and p.job is None and not p._typed_timer.isActive() and not p.dirty \
        and not p._timer.isActive() and p.target is not None


def volume():
    return mass_exact.volume(panel().target.Shape)


def made(wanted):
    return lambda: quiet() and abs(volume() - wanted) < 1e-5 * wanted


def pick(title):
    box = panel().examples
    index = box.findText(title)
    h.check("%s is in the list" % title, index > 0, [box.itemText(i) for i in range(box.count())])
    box.setCurrentIndex(index)
    box.activated.emit(index)


def start():
    s["doc"] = App.newDocument("CodePrograms")
    code_programs.FOLDER[0] = os.path.join(h.OUT_DIR, "own-programs")
    Gui.runCommand("Fission180_Code")


start.done = quiet


def save():
    panel().editor.replace_all("make(box(10, 20, 30))\n")


save.done = made(6000)


def saved():
    panel().save_as("My block")
    h.check("it is said that it is saved", "My block" in panel().info.text(), panel().info.text())
    panel().export_file(os.path.join(h.OUT_DIR, "block"))
    pick("Honeycomb plate")


saved.done = lambda: quiet() and volume() > 9000


def again():
    h.shot("a-example")
    pick("My block")


again.done = made(6000)


def imported():
    h.check("the exported file is the program", code_programs.read(os.path.join(h.OUT_DIR, "block.f180code"))[0]
            == "make(box(10, 20, 30))\n")
    path = os.path.join(h.OUT_DIR, "tile.scad")
    with open(path, "w") as handle:
        handle.write(SCAD)
    panel().import_file(path)


imported.done = made(2000 - 20 * math.pi)


def listed():
    window = panel().missing
    said = window.rows.toPlainText() if window is not None else ""
    h.check("what was not read is listed with its line", said.startswith("line 7: hull"), said)
    h.check("a size of the file is a value of the step", "size" in panel().rows, list(panel().rows))
    h.shot("b-openscad")
    window.grab().save(os.path.join(h.OUT_DIR, "code_programs-missing.png"))
    panel().import_file(os.path.join(h.OUT_DIR, "block.f180code"))


listed.done = made(6000)


def end():
    h.check("the list of the other file is gone", panel().missing is None)
    code_programs.remove("My block")
    panel()._fill_examples()
    h.check("a deleted one leaves the list", panel().examples.findText("My block") < 0)
    h.task_button("Cancel")


end.done = lambda: panel() is None

h.run("code_programs", [start, save, saved, again, imported, listed, end], paced_by="state")
