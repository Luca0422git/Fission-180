# SPDX-License-Identifier: LGPL-2.1-or-later
"""Loft and Sweep with a thin area on the screen (the bug hunt of 2026-12-21, features-create): a
click in the middle of an area a few pixels wide takes the area. Its outline is so near that
FreeCAD finds a line there, and Loft took that line for a rail ("Rail 1 does not touch profile 1"),
Sweep for its path.

T1  Loft, Profiles: a click in the middle of a strip about 8 pixels wide picks it, no rail.
T2  The same in Sweep, no path.
T3  Sweep: a click right on the path's line, with the Path box waiting, still takes the line.
"""
import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input

V = App.Vector
LONG, WIDE = 120.0, 1.6
s = {}


def dialog():
    from fission180 import taskui

    return taskui.current() if Gui.Control.activeDialog() else None


def setup():
    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Thin")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    strip = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(strip, 0, 0, LONG, WIDE)
    other = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(other, 0, 40, LONG, WIDE)
    path = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    path.addGeometry(Part.LineSegment(V(0, 0, 0), V(0, 60, 0)), False)
    doc.recompute()
    s.update(strip=strip, path=path)
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    h.fit()
    view = Gui.ActiveDocument.ActiveView
    (ax, ay), (bx, by) = (view.getPointOnViewport(V(60, y, 0)) for y in (0, WIDE))
    across = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
    h.check("the strip is a few pixels wide", 5 < across < 14, across)


def opens(name):
    def step():
        h.click_empty()
        sketch_input.menu_item("CREATE", name)

    step.__name__ = "open_%s" % name.lower()
    step.done = lambda: dialog() is not None
    step.done_what = "the %s dialog is open" % name
    return step


def middle():
    h.click(V(60, WIDE / 2, 0))
    h.caught_up(dialog())


def loft_took():
    p = dialog()
    h.check("T1 Loft takes the strip", [o for o, _s in p.profiles] == [s["strip"]], p.profiles)
    h.check("T1 no rail", not p.rails, p.rails)


def profile_box():
    dialog().activate("profiles")  # (the newest sketch's area was picked by itself)


def sweep_took():
    p = dialog()
    h.check("T2 Sweep takes the strip", s["strip"] in [o for o, _s in p.profiles], p.profiles)
    h.check("T2 no path", not p.path, p.path)
    p.activate("path")
    h.click(V(0, 0, 30))
    h.caught_up(p)


def path_took():
    p = dialog()
    h.check("T3 the line is the path", [o for o, _s in p.path] == [s["path"]], p.path)
    h.check("T3 the strips are still the profile", len(p.profiles) == 2, p.profiles)


def cancel():
    h.task_button("Cancel")


cancel.done = lambda: dialog() is None
cancel.done_what = "the dialog is closed"


h.run(
    "create_thin_areas",
    [setup, opens("Loft"), middle, loft_took, cancel]
    + [opens("Sweep"), profile_box, middle, sweep_took, path_took, cancel],
    paced_by="state",
)
