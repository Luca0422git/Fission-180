# SPDX-License-Identifier: LGPL-2.1-or-later
"""A mirrored component is edited on its own (0.1.0-beta.4.5.1). Only real input for what is
tested.

Fusion: Mirror of a component makes a new component holding the mirrored bodies; a feature
added to it after the Mirror changes it alone; what the original had when mirrored still
shows. Before this, Fission 180 edited a mirrored component through its original
(activating it activated the original, a fillet on it went to the original).

Setup (through the modules): "Bracket" holds a 40 x 30 x 10 block (x 10..50, y 0..30).

  CREATE > Mirror, Pattern Type Components, the Bracket's row, plane XZ, OK: "Bracket
  (Mirror)" at y -30..0. Its ring: it is the active component (not the Bracket). F, a click
  on its upright edge at x 50, y -30, 1 mm, OK: the mirror is rounded, the Bracket is not;
  the fillet is in the mirror's body and shows in its timeline. The Bracket's block made 20
  high (its extrude): the mirror follows, still rounded. Saved, closed, opened: the same.
  Ctrl+Z after reopening is not tested (a new design's history starts empty).
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}
BLOCK = 40 * 30 * 10.0
ROUND = 10 * (1 - math.pi / 4)  # a 1 mm round along a 10 mm upright edge


def mirrored():
    from fission180 import component_pattern, pattern

    for o in k.doc().Objects:
        if component_pattern.is_component_pattern(o) and pattern.kind_of(o) == "mirror":
            made = component_pattern.copies(o)
            return made[0] if made else None
    return None


def mirror_body():
    from fission180 import components

    m = mirrored()
    found = components.bodies_in(k.doc(), m) if m is not None else []
    return found[0] if found else None


def vol(body):
    return k.volume(body) if body is not None else 0.0


def original_body():
    return k.doc().getObject(state["block"])


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ComponentMirrorEdit")
    bracket = k.new_component("Bracket")
    state["block"] = k.add_box(bracket, (10, 0, 50, 30), 10).Name
    k.settle_design()


def mirror_open():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    ps.menu("Mirror")


mirror_open.done = lambda: ps.panel() is not None
mirror_open.done_what = "the Mirror dialog is open"


def components_type():
    p = ps.panel()
    if h.check("the dialog is open", p is not None, p):
        if p.options["pattern_type"] != "components":
            b.choose(p.pattern_type, "Components")


def bracket_row():
    t.click_row("Bracket")


def plane_box():
    p = ps.panel()
    h.check(
        "the Bracket is picked from its row",
        p is not None and p.options["objects"] == [(k.part("Bracket"), "")],
        [(o.Label, s_) for o, s_ in (p.options["objects"] if p else [])],
    )
    ps.click_box("plane")


def click_xz():
    h.fit()
    pl.click_square("XZ_Plane")


def mirror_ok():
    p = ps.panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


mirror_ok.done = lambda: ps.panel() is None
mirror_ok.done_what = "the Mirror dialog closed"


def mirror_made():
    m = mirrored()
    if not h.check("a mirrored component", m is not None):
        return
    h.check("named Bracket (Mirror)", m.Label == "Bracket (Mirror)", m.Label)
    k.box_is("mirrored across XZ", mirror_body(), [10, -30, 0, 50, 0, 10])
    cs.click_radio("Bracket (Mirror)")


mirror_made.done = lambda: k.active_label() != "Bracket" and k.active_label() is not None
mirror_made.done_what = "a component other than the Bracket is active"


def activated():
    h.check("the mirrored component itself is active (not the Bracket)",
            k.active_label() == "Bracket (Mirror)", k.active_label())
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


activated.done = lambda: b.blend_panel() is not None and t.dialog_open()
activated.done_what = "the Fillet dialog is open"


def fillet_edge():
    h.click_edge(V(50, -30, 5))


def fillet_value():
    p = b.blend_panel()
    if h.check("the mirror's upright edge is picked", bool(p.refs), p.refs):
        h.check("on the mirror's own body", p.body is mirror_body(),
                p.body and p.body.Label)
        b.type_into(p.radius.widget, "1")


def fillet_ok():
    p = b.blend_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


fillet_ok.done = lambda: not t.dialog_open()
fillet_ok.done_what = "the Fillet dialog closed"


def rounded():
    h.check("the mirror is rounded", k.close(vol(mirror_body()), BLOCK - ROUND),
            vol(mirror_body()))
    h.check("the Bracket is not", k.close(vol(original_body()), BLOCK), vol(original_body()))
    found = [o for o in mirror_body().Group if o.TypeId == "PartDesign::Fillet"]
    h.check("the fillet is in the mirror's body", len(found) == 1, [o.Name for o in found])
    if found:
        state["fillet"] = found[0].Name
        shown = [i.name for i in t.tl().items() if i.name not in t.tl()._hidden]
        h.check("the mirror's timeline shows its fillet", found[0].Name in shown, shown)
    h.check("the mirror is still the active component", k.active_label() == "Bracket (Mirror)",
            k.active_label())
    # the original changed (its extrude 20 high): the mirror follows, still rounded
    pad = [o for o in original_body().Group if o.TypeId == "PartDesign::Pad"][0]
    pad.Length = 20
    k.doc().recompute()


def followed():
    h.check("the Bracket 20 high", k.close(vol(original_body()), BLOCK * 2), vol(original_body()))
    k.box_is("the mirror follows", mirror_body(), [10, -30, 0, 50, 0, 20])
    h.check("still rounded (its own step after the mirror)",
            k.close(vol(mirror_body()), BLOCK * 2 - 2 * ROUND), vol(mirror_body()))
    state["path"] = os.path.join(tempfile.mkdtemp(), "component_mirror_edit.FCStd")
    k.doc().saveAs(state["path"])
    App.closeDocument(k.doc().Name)


followed.done = lambda: App.ActiveDocument is None
followed.done_what = "the design closed"


def reopen():
    App.openDocument(state["path"])
    Gui.activateWorkbench("Fission180Workbench")
    h.fit()


reopen.done = lambda: mirror_body() is not None
reopen.done_what = "the design opened again"


def reopened():
    h.check("reopened: the mirror still rounded",
            k.close(vol(mirror_body()), BLOCK * 2 - 2 * ROUND), vol(mirror_body()))
    h.check("reopened: the Bracket not", k.close(vol(original_body()), BLOCK * 2),
            vol(original_body()))
    k.no_empty_invalid_bodies()


steps = [
    new_design,
    mirror_open,
    components_type,
    bracket_row,
    plane_box,
    click_xz,
    mirror_ok,
    mirror_made,
    activated,
    fillet_edge,
    fillet_value,
    fillet_ok,
    rounded,
    followed,
    reopen,
    reopened,
]

h.run("component_mirror_edit", steps, paced_by="state")
