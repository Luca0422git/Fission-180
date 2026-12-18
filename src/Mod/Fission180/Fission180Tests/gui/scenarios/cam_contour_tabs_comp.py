# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: 2D Contour with holding tabs AND its lead-in / lead-out, and Compensation
Type In control (G41 / G42), through the operation dialog with real input.

On the plate: 2D Contour (Entry Positions: a click on the plate's right side, where each
pass then comes onto the contour) (a 6 mm end mill from the sample library, one click on a bottom
edge takes the outline), Tabs on, Multiple Depths 4 mm. On the Passes tab In control is
offered (it was greyed before) and picking it puts the Linking tab where it works: both
leads on, a Linear Lead-In Distance at least the tool's radius, a Lead Radius wider than
the tool. OK makes the toolpath: every depth pass, the tab pass too, starts and ends on a
lead arc (before: with tabs the leads were left out, and the dialog said so), the tabs are
still climbed over, nothing comes nearer the plate than the tool's radius. Posted with
LinuxCNC the program turns compensation on with G1 G41 D<tool> on each straight lead-in and
off with G1 G40, and the checker reads it clean; Grbl (no cutter compensation) is refused
with the reason. Then Wear: the same G41 on the tool's centre path."""

import math

from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h

V = cam.V
s = {}
METRIC = "Fission 180 Samples (Metric)"


def closed_and_generated():
    return cam.panel() is None and cam.generated()


def enter():
    s["volume"] = round(cam.body().Shape.Volume, 3)
    h.check("Manufacture", cam.enter())


def contour():
    h.ribbon("2D Contour")


contour.done = lambda: cam.panel() is not None
contour.done_what = "the 2D Contour dialog is open"


def contour_tool():
    h.check("a 6 mm end mill", cam.select_tool("6 mm flat end mill", METRIC))


def contour_pick():
    h.check("the Geometry tab", cam.tab("Geometry"))
    h.click_edge(V(50, 0, 0))


def contour_picked():
    h.check(
        "one click took the whole loop",
        cam.box_text("geometry") == "4 edges",
        cam.box_text("geometry"),
    )
    h.check("Tabs on", cam.tick("tabs_on", True))


def passes():
    h.check("the Passes tab", cam.tab("Passes"))
    h.check("Multiple Depths", cam.tick("multiple_depths", True))
    cam.type_number("stepdown", "4")
    box = cam.field("compensation")
    offered = {}
    for i in range(box.count()):
        item = box.model().item(i)
        offered[box.itemText(i)] = bool(item is None or item.isEnabled())
    h.check(
        "In control, Wear and Inverse wear are offered (not greyed)",
        offered.get("In control") and offered.get("Wear") and offered.get("Inverse wear"),
        offered,
    )
    h.check("Compensation Type: In control", cam.choose("compensation", "In control"))


def linking():
    h.check("the Linking tab", cam.tab("Linking"))
    h.check("Lead-In stays on", cam.value("lead_in") is True)
    h.check("Lead-Out stays on", cam.value("lead_out") is True)
    h.check(
        "the straight lead is at least the tool's radius",
        float(cam.value("lead_linear")) >= 3.0,
        cam.value("lead_linear"),
    )
    h.check(
        "the lead arc is wider than the tool",
        float(cam.value("lead_radius")) > 3.0,
        cam.value("lead_radius"),
    )
    h.check("ready", cam.message() == "", cam.message())
    h.check(
        "the Entry Positions box is offered",
        cam.box_text("entry_points") == "Click on the contour",
        cam.box_text("entry_points"),
    )
    h.check("it takes the clicks", cam.click_box("entry_points"))


ENTRY = V(100, 25, 5)  # on the plate's right side (it faces the view; the plate is X 0..100)


def entry_click():
    h.click(ENTRY)


entry_click.done = lambda: len(cam.panel().entry_points) == 1
entry_click.done_what = "the entry position was taken"


def entry_taken():
    h.check("1 point", cam.box_text("entry_points") == "1 point", cam.box_text("entry_points"))
    p = cam.panel().entry_points[0]
    h.check("where the click landed", abs(p[0] - 100.0) < 1.0 and abs(p[1] - 25.0) < 1.0, p)
    h.check("the contour's own picks are untouched", cam.box_text("geometry") == "4 edges")
    h.check("still ready", cam.message() == "", cam.message())


def ok():
    cam.ok()


ok.done = closed_and_generated
ok.done_what = "the dialog closed and the toolpath was generated"
ok.timeout_s = 120


def made():
    op = cam.op("2D Contour1")
    res = cam.cam().result(op)
    h.check("2D Contour1 has a toolpath", cam.state("2D Contour1") == "valid", res)
    h.check(
        "no word about leads left out",
        not any("left out" in w for w in res.get("warnings") or []),
        res.get("warnings"),
    )
    from fission180 import manufacture_leads as leads

    moves = [m for m in leads.read(cam.cam().toolpath(op)) if isinstance(m, leads.Move)]
    found = leads.passes(moves)
    h.check("three depth passes", len(found) == 3, len(found))
    h.check(
        "each comes in along its straight lead and arc, and leaves the same way",
        all(
            moves[a].cmd == "G1"
            and moves[a].xy_moves()
            and moves[a + 1].cmd in ("G2", "G3")
            and moves[b - 1].cmd in ("G2", "G3")
            and moves[b].cmd == "G1"
            for a, b in found
        ),
        [(moves[a].cmd, moves[a + 1].cmd, moves[b - 1].cmd, moves[b].cmd) for a, b in found],
    )
    # each pass meets the contour (the end of its lead-in arc) where the entry was clicked:
    # the plate's right side, the tool's centre 3 mm out (setup coordinates: the origin on the
    # stock's top centre, the design's (50, 30)) (on a tab it goes to the tab's end)
    meets = [moves[a + 1].end for a, _b in found]
    h.check(
        "each pass comes onto the contour at the entry position",
        all(abs(p[0] - 53.0) < 1e-3 and abs(p[1] + 5.0) < 8.0 for p in meets),
        meets,
    )
    last = moves[found[-1][0] : found[-1][1] + 1]
    h.check(
        "the last pass still climbs over the tabs",
        len([m for m in last if not m.xy_moves() and m.end[2] > m.start[2]]) >= 2,
    )
    # the plate is 100 x 60 round the origin (setup coordinates: the stock's top centre)
    near = []
    for seg in cam.cam().segments(op):
        if seg["kind"] == "rapid":
            continue
        for p in seg["points"]:
            dx, dy = abs(p[0]) - 50.0, abs(p[1]) - 30.0
            near.append(math.hypot(max(dx, 0.0), max(dy, 0.0)) if max(dx, dy) > 0 else -1.0)
    h.check(
        "nothing comes nearer the plate than the tool's radius",
        min(near) >= 3.0 - 0.021,
        min(near),
    )
    h.check("a program for the machine beside it", cam.cam().machine_comp(op))


def posted():
    out = cam.cam().post_process(cam.setup(), "linuxcnc", background=True)
    lines = out["gcode"].splitlines()
    on = [ln for ln in lines if "G41" in ln.split()]
    off = [ln for ln in lines if "G40" in ln.split() and "X" in ln]
    h.check(
        "G1 G41 with the tool's D register on each pass's lead-in",
        len(on) == 3 and all(ln.split()[:2] == ["G1", "G41"] and "D" in ln for ln in on),
        on,
    )
    h.check("G1 G40 on each lead-out", len(off) == 3 and all("G1" in ln for ln in off), off)
    h.check("the checker reads it clean", out["check"]["problems"] == [], out["check"]["problems"])
    try:
        cam.cam().post_process(cam.setup(), "grbl", background=True)
        h.check("Grbl is refused", False)
    except Exception as exc:
        h.check("Grbl is refused, with why", "no cutter compensation" in str(exc), str(exc))


def edit():
    cam.double_click_row("[T6] 2D Contour1")


edit.done = lambda: cam.panel() is not None
edit.done_what = "the 2D Contour dialog is open again"


def wear():
    h.check("the Passes tab", cam.tab("Passes"))
    h.check("Compensation Type: Wear", cam.choose("compensation", "Wear"))


def wear_made():
    op = cam.op("2D Contour1")
    h.check("still a toolpath", cam.state("2D Contour1") == "valid", cam.cam().result(op))
    out = cam.cam().post_process(cam.setup(), "linuxcnc", background=True)
    on = [ln for ln in out["gcode"].splitlines() if "G41" in ln.split()]
    h.check("Wear: G41 too", len(on) == 3, on)
    h.check("the checker reads it clean", out["check"]["problems"] == [], out["check"]["problems"])
    h.check("the design's body is unchanged", round(cam.body().Shape.Volume, 3) == s["volume"])


h.run(
    "cam_contour_tabs_comp",
    [
        cam.new_plate("CamComp"),
        enter,
        contour,
        contour_tool,
        contour_pick,
        contour_picked,
        passes,
        linking,
        entry_click,
        entry_taken,
        ok,
        made,
        posted,
        edit,
        wear,
        ok,
        wear_made,
    ],
    paced_by="state",
)
