# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long an assembly keeps a person waiting: FISSION180_ASSEMBLY_PARTS components (default 60,
kept small for the daily run) in sub-assemblies of ten, every third one a linked copy, each with two
steps, one joint per sub-assembly.

Timed (from the input until the app has settled): activate a component and the design again, select
a row, Move a component (open, type, OK), Undo, hide and show, New Component, save, close, open. The
times are printed ("[Fission 180] assembly speed ..."); FISSION180_ASSEMBLY_PROFILE=<folder> also
writes a profile of each. The daily run checks the results, and that nothing takes longer than a
generous limit (a machine without a graphics card, other tests beside it).
"""

import cProfile
import os
import pstats
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
COUNT = int(os.environ.get("FISSION180_ASSEMBLY_PARTS", "60"))
PROFILES = os.environ.get("FISSION180_ASSEMBLY_PROFILE", "")
LIMIT_S = float(os.environ.get("FISSION180_ASSEMBLY_LIMIT", "20"))
state = {"times": {}}


def timed(name, action, settle=True):
    profile = cProfile.Profile() if PROFILES else None
    start = time.perf_counter()
    if profile:
        profile.enable()
    try:
        action()
        if settle:
            h.settle(name)
    finally:
        if profile:
            profile.disable()
    took = time.perf_counter() - start
    state["times"][name] = took
    print("[Fission 180] assembly speed %d parts: %s %.2f s" % (COUNT, name, took), flush=True)
    if profile:
        with open(os.path.join(PROFILES, "%d %s.txt" % (COUNT, name)), "w") as handle:
            stats = pstats.Stats(profile, stream=handle)
            stats.sort_stats("cumulative").print_stats(60)
            stats.sort_stats("tottime").print_stats(25)


def build():
    from fission180 import components, instances, joints

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Machine")
    made = 0
    part = None
    group = 0
    while made < COUNT:
        group += 1
        top = components.new_component(doc, "Group%d" % group)
        top.Placement.Base = V(0, 60 * group, 0)
        made += 1
        inside = []
        for k in range(9):
            if made >= COUNT:
                break
            made += 1
            at = V(25 * k, 0, 0)
            if k % 3 == 2:
                part = instances.make_instance(inside[-1])
                part.Placement.Base = at
                continue
            part = components.new_component(doc, "Part%d" % made, top)
            part.Placement.Base = at
            body = components.new_body_in(doc, part)
            box = body.newObject("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 20, 20, 5 + k
            hole = body.newObject("PartDesign::SubtractiveCylinder", "Hole")
            hole.Radius, hole.Height = 4, 20
            hole.Placement.Base = V(10, 10, 0)
            inside.append(part)
        doc.recompute()
        if len(inside) >= 2:
            one, two = [
                joints.Pick(p, components.bodies_in(doc, p)[0], "Face1") for p in inside[:2]
            ]
            snaps = [joints.snap_candidates(p)[0] for p in (one, two)]
            joints.create_as_built_joint(doc, "revolute", one.part, two.part, two, snaps[1])
    doc.recompute()
    components.set_active(None, doc)
    state["last"] = inside[-1].Label
    state["group"] = top.Label
    state["count"] = len(components.list_components(doc))
    h.fit()


build.timeout_s = 900


def activate():
    timed("activate", lambda: cs.click_radio(state["last"]))
    h.check("the part is active", cs.active_label() == state["last"], cs.active_label())


def activate_root():
    timed("activate the design", lambda: cs.click_radio(App.ActiveDocument.Label))
    h.check("the design is active", cs.active_component() is None)


def select():
    timed("select a row", lambda: t.click_row(state["group"]))


def move_open():
    timed("move opens", lambda: h.press("m"))
    h.check("Move open", c.component_panel() is not None, c.panel())


def move_type():
    p = c.component_panel()
    timed("move typed", lambda: c.type_value(p, "dx", "40"))


def move_ok():
    timed("move OK", lambda: h.task_button("OK"))
    h.check("it moved 40", abs(c.at(c.part(state["group"]))[0] - 40) < 1e-6)


def undo():
    from Fission180Tests.gui import bodies_steps as s

    timed("undo", s.undo)
    h.check("it moved back", abs(c.at(c.part(state["group"]))[0]) < 1e-6)


def hide():
    timed("hide", lambda: t.row_menu(state["group"], "Hide"))


def show():
    timed("show", lambda: t.row_menu(state["group"], "Show"))


def edit_step():
    def change():
        doc = App.ActiveDocument
        doc.getObject("Box").Height = 9
        doc.recompute()

    timed("a step changed", change)


def save():
    state["path"] = os.path.join(tempfile.mkdtemp(), "Machine.FCStd")
    timed("save", lambda: App.ActiveDocument.saveAs(state["path"]))


def close():
    timed("close", lambda: App.closeDocument(App.ActiveDocument.Name))


def reopen():
    timed("open", lambda: App.openDocument(state["path"]))


def end():
    from fission180 import components

    found = len(components.list_components(App.ActiveDocument))
    h.check("every component is back", found == state["count"], (found, state["count"]))
    slow = {k: round(v, 1) for k, v in state["times"].items() if v > LIMIT_S}
    h.check("nothing keeps a person waiting", not slow, slow)
    print("[Fission 180] assembly speed table %d %s" % (
        COUNT, " | ".join("%s %.2f" % kv for kv in state["times"].items())), flush=True)


STEPS = [
    build,
    activate,
    activate_root,
    select,
    move_open,
    move_type,
    move_ok,
    undo,
    hide,
    show,
    edit_step,
    save,
    close,
    reopen,
    end,
]
for _step in STEPS:
    if not hasattr(_step, "timeout_s"):
        _step.timeout_s = 300

h.run("assembly_speed", STEPS, paced_by="state")
