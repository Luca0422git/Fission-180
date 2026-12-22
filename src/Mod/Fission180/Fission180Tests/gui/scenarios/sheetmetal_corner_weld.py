# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs (Linear Weld, Arc Weld, Laser Weld) the way a Fusion user picks them,
only real input.

1. SHEET METAL > MODIFY > Corner Closure on a notched plate with two edge flanges: click the
   two flanges' corner edges (Symmetric Gap, the rule's gap), then the Relief Shape list:
   Tear; Arc Weld (the bends meet on the mitre: the same solid as Tear); Linear Weld (each
   bend's seam made straight on the flat: a little less material, no size rows); Laser Weld
   (Linear's seams ending in a round: no more material than Linear); Overlap with Linear Weld
   refused with the reason, Arc Weld accepted there; back to Symmetric Gap and Linear Weld;
   OK; the step keeps Linear Weld; Ctrl+Z / Ctrl+Y.
2. The Flange's Corner Relief override: a plate with flanges on two edges that meet (built),
   the Flange edited from the timeline, Override Corner Relief ticked, Linear Weld chosen (no
   Placement row: it is for Round and Square), OK: the folded part is the golden model
   sheetmetal_weld_linear_folded's (2220.36688 mm3), and Ctrl+Z gives the rule's Round
   relief back (cut into the folded corner: 2216.05883, golden sheetmetal_edge_flange_miter)."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import flatpattern_steps as fs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sheetmetal_steps as sm
from Fission180Tests.gui import smmore_steps as st

V = App.Vector
s = {}
OUTLINE = [(0, 0), (95, 0), (95, 5), (100, 5), (100, 40), (0, 40)]
DOMINANT = V(100, 5, 12)
SUBMISSIVE = V(95, 0, 12)
L_STEPS = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 50, 30]}]},
    {"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"},
    {
        "op": "sf_flange",
        "id": "f2",
        "kind": "edge",
        "edges": [[50, 15, 1], [25, 30, 1]],
        "options": {"height": 10},
    },
]
LINEAR_FOLDED = 2220.36688  # golden sheetmetal_weld_linear_folded
ROUND_FOLDED = 2216.05883  # with the rule's Round relief (golden sheetmetal_edge_flange_miter)


def same(a, b):
    """Equal to a thousandth of a cubic millimetre."""
    return abs(a - b) < 1e-3


def panel():
    from fission180 import sheetmetal_corner_ui

    return st.panel(sheetmetal_corner_ui.CornerPanel)


def relief_settled():
    p = panel()
    st.settle(p, 15000)
    return p, st.volume(s["body"])


# -- 1. Corner Closure ----------------------------------------------------------------------
def setup():
    st.new_design("SmCornerWeld")
    s["body"], _p = st.plate(0, 0, 100, 40, outline=OUTLINE)
    st.edge_flange(s["body"], V(100, 20, 1), 20)
    st.edge_flange(s["body"], V(50, 0, 1), 20)
    s["open"] = st.volume(s["body"])
    h.fit()


def open_dialog():
    Gui.Selection.clearSelection()
    st.tab()
    st.menu("MODIFY", "Corner Closure")


def weld_items_offered():
    p = panel()
    h.check("Corner Closure dialog open", p is not None)
    box = p.fields["relief"] if p else None
    texts = [box.itemText(i) for i in range(box.count())] if box else []
    for label in ("Linear Weld", "Arc Weld", "Laser Weld"):
        index = texts.index(label) if label in texts else -1
        item = box.model().item(index) if index >= 0 else None
        h.check("%s offered" % label, item is not None and item.isEnabled(), texts)


def click_dominant():
    h.fit()
    h.click_edge(DOMINANT)


def click_submissive():
    h.click_edge(SUBMISSIVE)


def own_relief():
    p = panel()
    st.settle(p)
    h.check("both edges picked", p is not None and all(len(p.picks[k]) == 1 for k in p.picks))
    st.toggle(p, "rule_defaults")  # Use Rule Defaults off: the dialog's own Relief Shape


def choose_tear():
    p = panel()
    st.settle(p)
    h.check("Use Rule Defaults off", p is not None and not p.value("rule_defaults"))
    st.choose(p, "relief", "Tear")


def tear_done():
    p, v = relief_settled()
    h.check("Tear: the corner closed", v > s["open"] + 5 and st.message(p) == "", st.message(p))
    s["tear"] = v


def choose_arc():
    st.choose(panel(), "relief", "Arc Weld")


def arc_done():
    p, v = relief_settled()
    h.check("Arc Weld: no message", st.message(p) == "", st.message(p))
    h.check(
        "Arc Weld: the bends meet on the mitre, nothing cut (the Tear's solid)",
        same(v, s["tear"]),
        (v, s["tear"]),
    )
    s["arc"] = v


def choose_linear():
    st.choose(panel(), "relief", "Linear Weld")


def linear_done():
    p, v = relief_settled()
    h.check("Linear Weld: no message", st.message(p) == "", st.message(p))
    h.check(
        "Linear Weld: the slivers beside the straight seams cut from the bends",
        s["arc"] - 3.0 < v < s["arc"] - 0.1,
        (v, s["arc"]),
    )
    h.check(
        "no relief size rows for a weld",
        not p.rows["use_rule_relief"][0].isVisible() and not p.rows["relief_value"][0].isVisible(),
    )
    h.shot("sm-corner-weld-1-linear")
    s["linear"] = v


def choose_laser():
    st.choose(panel(), "relief", "Laser Weld")


def laser_done():
    p, v = relief_settled()
    h.check("Laser Weld: no message", st.message(p) == "", st.message(p))
    h.check(
        "Laser Weld: Linear's seams and a round where they start (no more material)",
        s["linear"] - 3.0 < v <= s["linear"] + 1e-6,
        (v, s["linear"]),
    )


def overlap_linear():
    p = panel()
    st.choose(p, "relief", "Linear Weld")
    st.choose(p, "alignment", "Overlap")


def overlap_refused():
    p = panel()
    st.settle(p)
    msg = st.message(p)
    h.check(
        "Linear Weld with Overlap is explained",
        "lies over itself" in msg and "Linear Weld" in msg,
        msg,
    )


def overlap_arc():
    st.choose(panel(), "relief", "Arc Weld")


def overlap_arc_done():
    p = panel()
    st.settle(p, 15000)
    h.check("Arc Weld with Overlap: no message", st.message(p) == "", st.message(p))


def back_to_linear():
    p = panel()
    st.choose(p, "alignment", "Symmetric Gap")
    st.choose(p, "relief", "Linear Weld")


def ok():
    p, v = relief_settled()
    h.check("Linear Weld again", same(v, s["linear"]), (v, s["linear"]))
    st.ok()


def after_ok():
    steps = st.steps("SheetMetalCornerClosure")
    h.check("one Corner Closure step", len(steps) == 1, steps)
    h.check(
        "the step keeps Linear Weld",
        bool(steps) and str(steps[0].Relief) == "Linear Weld",
        steps and steps[0].Relief,
    )
    h.check("its solid", same(st.volume(s["body"]), s["linear"]))


def undo():
    st.undo()


def after_undo():
    h.check("Ctrl+Z: the corner is open again", same(st.volume(s["body"]), s["open"]))


def redo():
    st.redo()


def after_redo():
    h.check("Ctrl+Y: the Linear Weld corner", same(st.volume(s["body"]), s["linear"]))


# -- 2. the Flange's Corner Relief override -------------------------------------------------
def setup_flange():
    fs.build("SmFlangeWeld", L_STEPS)
    fs.tab("sheet_metal")
    s["fbody"] = fs.STATE["body"]
    v = s["fbody"].Shape.Volume
    h.check("the Flange's mitred corner with the rule's Round relief", abs(v - ROUND_FOLDED) < 1e-3, v)


def edit_flange():
    titles = [t for t in fs.timeline_titles() if t.startswith("Flange")]
    sm.double_click_timeline(titles[-1] if titles else "Flange 2")


def override_on():
    sm.settle()
    sm.toggle("override_corner_relief")


def choose_linear_override():
    sm.settle()
    h.check("Corner Shape shown", sm.shown("corner_shape"))
    sm.choose("corner_shape", "Linear Weld")


def override_preview():
    sm.settle()
    h.check("no Placement row for a weld", not sm.shown("corner_placement"))
    h.check("no message", sm.message() == "", sm.message())
    v = s["fbody"].Shape.Volume
    h.check("the preview has the straight seams", abs(v - LINEAR_FOLDED) < 1e-3, v)


def flange_ok():
    sm.ok()


def after_flange_ok():
    fs.settle()
    v = s["fbody"].Shape.Volume
    h.check("Linear Weld corner kept", abs(v - LINEAR_FOLDED) < 1e-3, v)
    h.shot("sm-corner-weld-2-flange")


def flange_undo():
    sm.undo()


def after_flange_undo():
    fs.settle()
    v = s["fbody"].Shape.Volume
    h.check("Ctrl+Z: the rule's Round relief again", abs(v - ROUND_FOLDED) < 1e-3, v)


h.run(
    "sheetmetal_corner_weld",
    [
        setup,
        open_dialog,
        weld_items_offered,
        click_dominant,
        click_submissive,
        own_relief,
        choose_tear,
        tear_done,
        choose_arc,
        arc_done,
        choose_linear,
        linear_done,
        choose_laser,
        laser_done,
        overlap_linear,
        overlap_refused,
        overlap_arc,
        overlap_arc_done,
        back_to_linear,
        ok,
        after_ok,
        undo,
        after_undo,
        redo,
        after_redo,
        setup_flange,
        edit_flange,
        override_on,
        choose_linear_override,
        override_preview,
        flange_ok,
        after_flange_ok,
        flange_undo,
        after_flange_undo,
    ],
    paced_by="state",
)
