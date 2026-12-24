# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo while another workspace than Design is in front leaves nothing waiting to be built.

FreeCAD puts the shapes back at an Undo but leaves some steps "touched"; the timeline's watcher tidies that up. A workspace
without a timeline stopped the watcher too: the steps stayed touched, that was written into the file, and the design counted as
changed as soon as it was opened again (found in Electronics, 2026-12-24; the other workspaces stopped it the same way).

A block with a hole and rounded edges. In each workspace, and in Design with the timeline hidden: its depth changed (one undo
step), Ctrl+Z, Ctrl+Y, Ctrl+Z: the right shape each time and nothing left waiting. The same with a new step, whose Ctrl+Z leaves
its body touched. In Animation an Undo never takes a design's step back (as in Fusion): the part stays as it is.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as sim
from Fission180Tests.gui import timeline_input as t

S = {}
MODULES = {
    "Manufacture": "manufacture_ui",
    "Simulation": "simulation_ui",
    "Animation": "animation_ui",
    "Render": "render_ui",
    "View": "view_ui",
}


def shapes():
    """{object: (volume, bounding box)} of every solid in the design."""
    out = {}
    for o in App.ActiveDocument.Objects:
        try:
            shape = o.Shape
        except Exception:
            continue
        if shape.isNull() or not shape.Solids:
            continue
        box = shape.BoundBox
        out[o.Name] = (round(shape.Volume, 5), tuple(round(v, 5) for v in (box.XMax, box.YMax, box.ZMax)))
    return out


def setup():
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("UndoWorkspaces")
    builder = Builder(doc)
    S["builder"] = builder
    for step in (
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 30]}]},
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 10},
        {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"circle": [20, 15, 4]}]},
        {"op": "extrude", "id": "e2", "profile": "s2", "distance": 10, "operation": "cut"},
        {
            "op": "fillet",
            "id": "f1",
            "edges": {
                "any_of": [
                    {"type": "line", "parallel": [0, 0, 1], "at": {"axis": "x", "value": "min"}},
                    {"type": "line", "parallel": [0, 0, 1], "at": {"axis": "x", "value": "max"}},
                ],
                "count": 4,
            },
            "radius": 2,
        },
    ):
        builder.run(step)
    doc.recompute()
    h.fit()
    h.check("the part is built", shapes())


def inside(name):
    import importlib

    return importlib.import_module("fission180." + MODULES[name]).in_workspace()


def waiting():
    return [one.Name for one in App.ActiveDocument.Objects if "Touched" in one.State]


def go(name):
    def step():
        d.workspace(name)
        h.wait_for(lambda: inside(name), "the %s workspace" % name)
        if name == "Simulation":  # (its New Study window opens by itself, and has the keys until it is answered)
            h.wait_for(sim.new_study_dialog, "the New Study window")
            sim.child(sim.new_study_dialog(), "Fission180SimNewStudyCancel").click()
            h.wait_for(lambda: not sim.new_study_dialog(), "the New Study window to close")

    step.__name__ = "go_" + name
    return step


def back(name):
    def step():
        d.workspace("Design")
        h.wait_for(lambda: not inside(name), "the Design workspace")
        h.check("%s: nothing waits after coming back" % name, not waiting(), waiting())

    step.__name__ = "back_from_" + name
    return step


def extrude():
    return next(one for one in App.ActiveDocument.Objects if one.TypeId == "PartDesign::Pad")


def edit(new):
    """One undo step made without a window (as an AI's or a panel's): deeper, or a new step."""

    def step():
        doc = App.ActiveDocument
        doc.recompute()
        S["before"] = shapes()
        doc.openTransaction("New step" if new else "Deeper")
        if new:
            name = "s%d" % len(doc.Objects)
            S["builder"].run({"op": "sketch", "id": name, "plane": "XY", "geometry": [{"rect": [5, 5, 10, 10]}]})
            S["builder"].run({"op": "extrude", "id": "e" + name, "profile": name, "distance": 25, "operation": "join"})
        else:
            extrude().Length = 14 if extrude().Length.Value < 12 else 10
        doc.recompute()
        doc.commitTransaction()
        S["after"], S["steps"] = shapes(), doc.UndoNames[:3]
        h.check("the part changed", S["after"] != S["before"])

    step.__name__ = "edit_new" if new else "edit_depth"
    return step


def same(which, what):
    if which == "before" and what.startswith("Animation"):
        which = "after"  # (the design's step is put back at once)

    def step():
        doc = App.ActiveDocument
        h.check("%s: the part is right" % what, shapes() == S[which], (doc.UndoNames[:3], doc.RedoNames[:3], S["steps"], shapes(), S[which]))
        h.check("%s: nothing waits to be built" % what, not waiting(), waiting())

    step.__name__ = "same_" + which
    return step


def undo():
    t.ctrl("z")


def redo():
    t.ctrl("y")


def timeline(on):
    def step():
        from fission180 import layout_ui, timeline_ui

        layout_ui.show_timeline(on)
        h.check("the timeline is %s" % ("there" if on else "hidden"), timeline_ui._ensure_dock().isVisible() == on)
        h.check("nothing waits", not waiting(), waiting())

    step.__name__ = "timeline_there" if on else "timeline_hidden"
    return step


def in_one(name):
    out = [go(name) if name in MODULES else timeline(False), h.idle_step()]
    for new in (False, True):
        what = "%s, %s" % (name, "a new step" if new else "a depth")
        out += [edit(new), h.idle_step(), undo, h.idle_step(), same("before", what + ", Ctrl+Z")]
        out += [redo, h.idle_step(), same("after", what + ", Ctrl+Y")]
        out += [undo, h.idle_step(), same("before", what + ", Ctrl+Z again")]
    return out + [back(name) if name in MODULES else timeline(True), h.idle_step()]


h.run(
    "undo_in_workspaces",
    [setup, h.idle_step(), *[step for name in (*MODULES, "Design without its timeline") for step in in_one(name)]],
    paced_by="state",
)
