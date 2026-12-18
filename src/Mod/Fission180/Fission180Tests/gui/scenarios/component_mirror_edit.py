# SPDX-License-Identifier: LGPL-2.1-or-later
"""A mirrored component is edited on its own (bug hunt round 6, 2026-12-18; known-issues
"Components"). Fusion: a Mirror of components always makes a new component, and the original
and the mirror can be modified on their own (Autodesk forum, "How do I make components in
pattern individuals?"). Before this, activating the mirrored copy activated the original and
a fillet on the copy went into the original. Real input for what is tested.

"Wall" (a 10 x 30 x 20 block from x 60) at the root; CREATE > Mirror, Components, the Wall,
Mirror Plane YZ, OK: "Wall (Mirror)" at x -70..-60 (as book_components_pattern C).

  A  the ring of the "Wall (Mirror)" row: it is the active component (not the Wall)
  B  F, a click on the mirrored Wall's top front edge, OK (radius 1): the round is on the
     mirrored Wall (its volume 6000 - 10 (1 - pi / 4)), in its own body; the Wall is still
     6000
  C  Ctrl+Z: the round goes; Ctrl+Y: back
  D  the Wall made 25 tall (its extrude, by script): the mirrored Wall follows (25 tall) and
     keeps its round
  E  save, close, reopen: the same
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import replay_f_steps as rf
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ComponentMirrorEdit")
    wall = k.new_component("Wall")
    state["wall_body"] = k.add_box(wall, (60, 0, 70, 30), 20).Name
    k.settle_design()


def steps(kind):
    from fission180 import component_pattern, pattern

    return [
        o
        for o in k.doc().Objects
        if component_pattern.is_component_pattern(o) and pattern.kind_of(o) == kind
    ]


def copies(step):
    from fission180 import component_pattern

    return component_pattern.copies(step)


def closed():
    return ps.panel() is None


# -- A ---------------------------------------------------------------------------------------------
def ok():
    p = ps.panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


ok.done = closed
ok.done_what = "the dialog closed"


def c_open():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    ps.menu("Mirror")


c_open.done = lambda: ps.panel() is not None
c_open.done_what = "the Mirror dialog is open"


def c_type():
    p = ps.panel()
    if h.check("Mirror open", p is not None and p.kind == "mirror", p):
        h.check(
            "Pattern Type reads Components (it was 'not built yet')",
            p.options["pattern_type"] == "components",
            p.options["pattern_type"],
        )
        if p.options["pattern_type"] != "components":
            b.choose(p.pattern_type, "Components")


def c_click_wall():
    h.click(V(65, 15, 20))  # the Wall's top


def c_plane_box():
    p = ps.panel()
    h.check(
        "the Wall is picked",
        p is not None and p.options["objects"] == [(k.part("Wall"), "")],
        [(o.Label, s_) for o, s_ in (p.options["objects"] if p else [])],
    )
    ps.click_box("plane")


def c_click_yz():
    h.fit()
    pl.click_square("YZ_Plane")


def c_preview():
    p = ps.panel()
    plane = p.options["plane"] if p else None
    h.check(
        "the YZ plane is the mirror plane", plane is not None and plane[0].Role == "YZ_Plane", plane
    )


def c_done():
    found = steps("mirror")
    if not h.check("one Mirror step", len(found) == 1, found):
        return
    state["mirror"] = found[0].Name
    made = copies(found[0])
    if h.check("one mirrored copy", len(made) == 1, [x.Label for x in made]):
        state["wall_copy"] = made[0].Name
        # (wave 7, components-2) a mirrored component is the other hand of the part: a
        # component of its own in name, not "Wall:2" (which made the original "Wall:1")
        h.check("named Wall (Mirror)", made[0].Label == "Wall (Mirror)", made[0].Label)
        k.box_is("the Wall mirrored across YZ: x -70..-60", made[0], [-70, 0, 0, -60, 30, 20])
        h.check(
            "the same volume", k.close(sum(k.volume(x) for x in k.bodies_of(made[0].Label)), 6000.0)
        )
    k.box_is("the Wall itself stayed", k.part("Wall"), [60, 0, 0, 70, 30, 20])
    h.check("the timeline shows a Mirror step", any("Mirror" in x for x in t.titles()), t.titles())
    h.shot("C-mirror")


def d_taller():
    from fission180 import extrude

    doc = k.doc()
    body = doc.getObject(state["wall_body"])
    feature = body.Tip
    doc.openTransaction("Edit Extrude")
    extrude.apply(feature, {"distance": 25.0})
    doc.commitTransaction()
    doc.recompute()


ROUND = 10.0 * (1.0 - math.pi / 4.0)  # a radius 1 round along a 10 mm edge


def mirror_copy():
    return k.doc().getObject(state.get("wall_copy", ""))


def copy_volume():
    copy = mirror_copy()
    return sum(k.volume(x) for x in k.bodies_of(copy.Label)) if copy is not None else None


def wall_volume():
    return sum(k.volume(x) for x in k.bodies_of("Wall"))


def a_check():
    h.check("A the ring made the mirrored Wall active (not the Wall)",
            k.active_label() == "Wall (Mirror)", k.active_label())


def b_fillet():
    h.fit()
    h.press("f")


def b_edge():
    h.click_edge(V(-65, 0, 20))


def b_ok():
    p = b.blend_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


b_ok.done = lambda: b.blend_panel() is None
b_ok.done_what = "the Fillet dialog closed"


def b_check():
    v = copy_volume()
    h.check("B the round is on the mirrored Wall", v is not None and k.close(v, 6000.0 - ROUND, 1e-3), v)
    h.check("B the Wall is still 6000", k.close(wall_volume(), 6000.0, 1e-6), wall_volume())
    from fission180 import components

    rounds = [o for o in k.doc().Objects if o.TypeId == "PartDesign::Fillet"]
    h.check("B one Fillet, in the mirrored Wall", len(rounds) == 1 and components.container_of(
        rounds[0].getParentGeoFeatureGroup()) is mirror_copy() if rounds else False,
        [(r.Name, getattr(r.getParentGeoFeatureGroup(), "Label", None)) for r in rounds])
    s_undo = k.doc().UndoNames
    print("[Fission 180] mirror edit: undo %s" % s_undo[:3], flush=True)
    t.ctrl("z")


def c_undone():
    h.wait_for(lambda: k.close(copy_volume() or 0, 6000.0, 1e-3), "the round to go")
    h.check("C Ctrl+Z: the round goes", k.close(copy_volume(), 6000.0, 1e-3), copy_volume())
    t.ctrl("y")


def c_redone():
    h.wait_for(lambda: k.close(copy_volume() or 0, 6000.0 - ROUND, 1e-3), "the round back")
    h.check("C Ctrl+Y: back", k.close(copy_volume(), 6000.0 - ROUND, 1e-3), copy_volume())


def d_followed():
    k.box_is("D the Wall is 25 tall", k.part("Wall"), [60, 0, 0, 70, 30, 25])
    k.box_is("D the mirrored Wall followed", mirror_copy(), [-70, 0, 0, -60, 30, 25])
    h.check("D ...and kept its round", k.close(copy_volume(), 7500.0 - ROUND, 1e-3), copy_volume())


def e_reopen():
    doc = k.doc()
    path = os.path.join(tempfile.mkdtemp(), "mirror_edit.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    App.ActiveDocument.recompute()


def e_check():
    copy = [o for o in k.doc().Objects if o.Label == "Wall (Mirror)"]
    state["wall_copy"] = copy[0].Name if copy else ""
    h.check("E reopened: the mirrored Wall with its round", k.close(copy_volume() or 0, 7500.0 - ROUND, 1e-3),
            copy_volume())
    h.check("E ...the Wall without one", k.close(wall_volume(), 7500.0, 1e-6), wall_volume())


h.run(
    "component_mirror_edit",
    [new_design, c_open, c_type, c_click_wall, c_plane_box, c_click_yz, c_preview, ok, c_done,
     rf.activate("Wall (Mirror)"), a_check, b_fillet, b_edge, b_ok, b_check, c_undone, c_redone,
     d_taller, d_followed, e_reopen, e_check],
    paced_by="state",
)
