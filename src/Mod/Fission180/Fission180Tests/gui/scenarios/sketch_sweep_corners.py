# SPDX-License-Identifier: LGPL-2.1-or-later
"""One click on a path with sharp corners takes the whole of it, in Sweep and in Pipe, and the
corners are mitred (Chain Selection on: curves.path_chain), with real clicks.

A circle of r 2 on the ground and, in another sketch, a line 20 up from it, a line 30 across and
one 15 down: 65 mm in all.
A  Sweep: the circle is taken by itself; a click on the first line takes the three; OK: one
   solid of pi x 4 x 65. Undo.
B  Sweep again with Chain Selection off: one click, one line; Cancel.
C  Pipe: a click on the middle line takes the three; OK: the same solid (its section is 4 wide).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import primitive_input as pi

V = App.Vector
WHOLE = math.pi * 4 * 65


def sweep_panel():
    from fission180 import sweep_ui

    return sweep_ui.SweepPanel.last


def made(what):
    bad = [o.Name for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check(what, abs(h.solid_volume() - WHOLE) < 1e-2 and not bad, (h.solid_volume(), WHOLE, bad))


def setup():
    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Corners")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    sk.addGeometry(
        [Part.LineSegment(V(*a), V(*b)) for a, b in (((0, 0, 0), (0, 20, 0)),
                                                     ((0, 20, 0), (30, 20, 0)),
                                                     ((30, 20, 0), (30, 5, 0)))])  # fmt: skip
    disc = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    disc.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 2))
    doc.recompute()
    Gui.Selection.clearSelection()
    h.fit()
    pi.menu("Sweep")


# -- A
def sweep_click():
    p = sweep_panel()
    h.check("A the Sweep dialog, its profile taken", p is not None and len(p.profiles) == 1, p)
    p.activate("path")
    h.click_edge(V(0, 0, 12))


def sweep_taken():
    p = sweep_panel()
    h.check("A one click took the whole path", len(p.path) == 3, p.path)
    h.shot("1-sweep")
    h.task_button("OK")


def sweep_made():
    made("A the sweep goes round both corners")
    h.shot("2-swept")
    Gui.runCommand("Std_Undo")


def sweep_again():
    h.check("A Undo is one step", h.solid_volume() == 0, h.solid_volume())
    pi.menu("Sweep")


# -- B
def chain_off():
    pi.tick(sweep_panel().chain)


def click_alone():
    p = sweep_panel()
    h.check("B Chain Selection is off", not p.chain.isChecked())
    p.activate("path")
    h.click_edge(V(0, 0, 12))


def alone():
    p = sweep_panel()
    h.check("B ... and one click takes one line", len(p.path) == 1, p.path)
    h.task_button("Cancel")


def pipe_start():
    h.check("B Cancel left nothing", h.solid_volume() == 0, h.solid_volume())
    pi.menu("Pipe")


# -- C
def pipe_click():
    h.check("C the Pipe dialog", pi.pipe_panel() is not None)
    h.click_edge(V(15, 0, 20))


def pipe_taken():
    p = pi.pipe_panel()
    h.check("C one click took the whole path", len(p.path) == 3, p.path)
    set_size(p, "4")


def set_size(panel, text):
    from Fission180Tests.gui import dialog_input as ui

    ui.type_into(panel.size.widget, text)


def pipe_ok():
    h.shot("3-pipe")
    h.task_button("OK")


def pipe_made():
    made("C the pipe goes round both corners")
    h.shot("4-end")


h.run(
    "sketch_sweep_corners",
    [setup, sweep_click, sweep_taken, sweep_made, sweep_again, chain_off, click_alone, alone,
     pipe_start, pipe_click, pipe_taken, pipe_ok, pipe_made],
    paced_by="state",
)  # fmt: skip
