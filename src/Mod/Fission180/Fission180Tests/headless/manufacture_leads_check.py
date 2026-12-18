# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE's 2D Contour leads with holding tabs, cutter compensation in the control
(G41 / G42 / G40 through FreeCAD's post processors) and Stock From preceding setup (what the
setup before left), in real FreeCAD without a window: run by
Fission180Tests/unit/test_manufacture_leads_freecad.py. Every toolpath is made by FreeCAD's
engine and Fission 180 as the dialogs make it; every program is read back by the checker;
every simulation is checked against the part (no cut into it, no rapid into the stock).
Prints "leads check BAD <what>" for every failed check and "leads check done <n>" at the end."""

import math

import FreeCAD as App

_count = [0]
_bad = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        _bad[0] += 1
    print(
        "leads check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def main():
    try:
        _checks()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s" % exc)
    print("leads check done %d" % _count[0], flush=True)


def _build(steps):
    from Fission180Tests.golden.builder import Builder

    doc = App.newDocument("LeadsCheck")
    b = Builder(doc)
    for step in steps:
        b.run(step)
    return b


BLOCK = {
    "op": "sf_primitive",
    "id": "b1",
    "kind": "box",
    "plane": "XY",
    "x": 0,
    "y": 0,
    "length": 60,
    "width": 40,
    "height": 10,
    "operation": "new_body",
}
SETUP = {
    "op": "cam_setup",
    "id": "s1",
    "stock": {
        "mode": "relative",
        "offset_mode": "sides_top_bottom",
        "side": 8,
        "top": 1,
        "bottom": 2,
    },
    "wcs": {"origin": "stock_point", "box_point": [-1, -1, 1]},
}
TOOL = {"type": "flat", "diameter": 6, "number": 2}
TABS = {"tabs": {"on": True, "positioning": "count", "count": 3}}


def contour(ident, **options):
    return {
        "op": "cam_operation",
        "id": ident,
        "setup": "s1",
        "kind": "contour2d",
        "faces": {"normal": [0, 0, -1], "count": 1},
        "tool": TOOL,
        "options": options,
    }


def _no_gouge(cam, setup, ops, what):
    """Simulate `ops`: no rapid move into the stock, and nothing cut into the part: every
    cell whose middle (and the middles a cell away round it) is under the part's top keeps
    at least that height."""
    play = cam.playback(setup, ops)
    play.finish()
    stats = play.statistics()
    _print(stats["collisions"] == 0, what + ": no rapid move into the stock", play.collisions[:3])
    _print(play.hits == [], what + ": no shoulder, shaft or holder in the stock", play.hits[:3])
    fr = cam.frame(setup)
    box = fr.model_box
    solid = fr.shapes[0]
    stock = play.stock
    top = box[5] - 0.05
    step = max(1, int(round((stock.nx * stock.ny / 4000.0) ** 0.5)))
    c = stock.cell
    worst = 0.0
    checked = 0
    for iy in range(0, stock.ny, step):
        y = stock.box[1] + (iy + 0.5) * c
        for ix in range(0, stock.nx, step):
            x = stock.box[0] + (ix + 0.5) * c
            if not (box[0] < x < box[3] and box[1] < y < box[4]):
                continue
            if not all(
                solid.isInside(App.Vector(x + dx, y + dy, top), 1e-6, True)
                for dx, dy in ((0, 0), (c, 0), (-c, 0), (0, c), (0, -c))
            ):
                continue
            checked += 1
            worst = max(worst, box[5] - float(stock.heights[iy, ix]))
    _print(
        checked > 50 and worst <= 0.01,
        what + ": nothing cut into the part",
        (checked, round(worst, 4)),
    )
    return stats


def _checks():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core
    from fission180 import manufacture_leads as leads

    # -- 1. tabs and leads together -------------------------------------------------------------
    b = _build(
        [
            BLOCK,
            SETUP,
            contour(
                "tabs",
                passes={"multiple_depths": True, "stepdown": 6},
                geometry=TABS,
            ),
        ]
    )
    setup, op = b.objects["s1"], b.objects["tabs"]
    res = cam.result(op)
    _print(cam.state(op) == "valid", "tabs + leads: a toolpath", res.get("error"))
    _print(
        not any("left out" in w for w in res.get("warnings") or []),
        "tabs + leads: no 'leads left out' warning",
        res.get("warnings"),
    )
    moves = [m for m in leads.read(cam.toolpath(op)) if isinstance(m, leads.Move)]
    found = leads.passes(moves)
    _print(len(found) == 2, "tabs + leads: two depth passes", len(found))
    arcs = all(moves[f].cmd in ("G2", "G3") and moves[l].cmd in ("G2", "G3") for f, l in found)
    _print(arcs, "tabs + leads: every pass starts and ends on a lead arc")
    # ... that starts and ends off the contour (the tool's centre path is the tool's radius
    # from the block; a lead of radius 3 starts 3 further out)
    box = cam.frame(setup).model_box

    def off(p):
        dx = max(box[0] - p[0], 0.0, p[0] - box[3])
        dy = max(box[1] - p[1], 0.0, p[1] - box[4])
        return math.hypot(dx, dy)

    away = [(round(off(moves[f].start), 3), round(off(moves[l].end), 3)) for f, l in found]
    _print(
        all(a > 5.5 and b > 5.5 for a, b in away),
        "tabs + leads: each lead starts and ends off the contour, beside it",
        away,
    )
    tab_pass = moves[found[-1][0] : found[-1][1] + 1]
    lifts = [m for m in tab_pass if not m.xy_moves() and m.end[2] > m.start[2]]
    _print(len(lifts) == 3, "tabs + leads: the last pass still climbs over 3 tabs", len(lifts))
    _no_gouge(cam, setup, [op], "tabs + leads")
    posted = cam.post_process(setup, "grbl")
    _print(
        posted["check"]["problems"] == [],
        "tabs + leads: Grbl program reads clean",
        posted["check"]["problems"],
    )

    # -- 2. compensation in the control ---------------------------------------------------------
    for comp, word in (("control", "G41"), ("wear", "G41"), ("inverse_wear", "G42")):
        b.run(
            {
                "op": "cam_edit",
                "target": "tabs",
                "options": {"passes": {"compensation": comp}},
                "generate": False,
            }
        )
        options = cam.op_data(op)["options"]
        _print(
            core.op_problems("contour2d", options, {"faces": 1}) == [],
            comp + ": allowed",
            core.op_problems("contour2d", options, {"faces": 1}),
        )
        errors = cam.generate([op])
        _print(
            not errors and cam.state(op) == "valid",
            comp + ": a toolpath",
            errors or cam.result(op).get("error"),
        )
        _print(cam.machine_comp(op), comp + ": a program for the machine beside the toolpath")
        _no_gouge(cam, setup, [op], comp)
        for post in leads.COMP_POSTS:
            # (in this FreeCAD, one after the other: the Fanuc post failed the second time
            # with "Cannot access attribute 'Proxy' of deleted object" before)
            out = cam.post_process(setup, post)
            text = out["gcode"]
            lines = [ln for ln in text.splitlines() if word in ln.split()]
            _print(
                out["check"]["problems"] == [],
                "%s / %s: the checker reads it clean" % (comp, post),
                out["check"]["problems"],
            )
            _print(
                len(lines) == 2 and all(" G1 " in " %s " % ln and "D2" in ln for ln in lines),
                "%s / %s: %s with G1 and D2 on each pass's lead-in" % (comp, post, word),
                lines,
            )
            off = [
                ln for ln in text.splitlines() if "G40" in ln.split() and ("X" in ln or "Y" in ln)
            ]
            _print(
                len(off) == 2 and all("G1" in ln.split() for ln in off),
                "%s / %s: G40 on a straight lead-out" % (comp, post),
                off,
            )
        try:
            cam.post_process(setup, "grbl")
            _print(False, comp + ": Grbl refused")
        except core.CamError as exc:
            _print("Grbl has no cutter compensation" in str(exc), comp + ": Grbl refused", exc)
        if comp == "control":
            # the program follows the part's own edge: the loop points are on the part
            import Part

            fr = cam.frame(setup)
            model = fr.shapes[0]
            on_edge = []
            inside_loop = False
            for command, params, _n in core.iter_gcode(cam.program(op)):
                if command == "G41":
                    inside_loop = True
                    continue
                if command == "G40":
                    inside_loop = False
                if inside_loop and command == "G1" and "X" in params and "Y" in params:
                    v = Part.Vertex(
                        App.Vector(
                            params["X"],
                            params["Y"],
                            max(params.get("Z", -5.0), fr.model_box[2] + 0.5),
                        )
                    )
                    on_edge.append(model.distToShape(v)[0])
            edge = [d for d in on_edge if d < 1e-4]
            _print(
                len(edge) >= 8,
                "control: the program's moves lie on the part's own edges",
                sorted(on_edge)[:12],
            )

    # -- 2b. In control inside a square hole: the program is the hole's own edge ---------------
    b = _build(
        [
            BLOCK,
            {
                "op": "sf_primitive",
                "id": "hole",
                "kind": "box",
                "plane": "XY",
                "x": 15,
                "y": 10,
                "length": 30,
                "width": 20,
                "height": 10,
                "operation": "cut",
            },
            SETUP,
            {
                "op": "cam_operation",
                "id": "in",
                "setup": "s1",
                "kind": "contour2d",
                "edges": {
                    "type": "line",
                    "parallel": [1, 0, 0],
                    "at": [{"axis": "z", "value": "min"}, {"axis": "y", "value": 10}],
                    "count": 1,
                },
                "chain": True,
                "tool": TOOL,
                "options": {"passes": {"compensation": "control"}},
            },
        ]
    )
    setup, op = b.objects["s1"], b.objects["in"]
    _print(cam.state(op) == "valid", "inside / control: a toolpath", cam.result(op).get("error"))
    fr = cam.frame(setup)
    # the hole is X 23..53, Y 18..38 in the setup's coordinates (stock 8 mm round the block)
    hole = (23.0, 18.0, 53.0, 38.0)
    worst = 0.0
    for seg in cam.segments(op):
        if seg["kind"] == "rapid":
            continue
        for p in seg["points"]:
            if p[2] < fr.model_box[5] - 0.1:
                room = min(p[0] - hole[0], hole[2] - p[0], p[1] - hole[1], hole[3] - p[1])
                worst = min(worst, room - 3.0)
    _print(worst >= -0.021, "inside / control: the tool's centre stays in the hole", worst)
    out = cam.post_process(setup, "linuxcnc")
    _print(
        out["check"]["problems"] == [],
        "inside / control: the checker reads it clean",
        out["check"]["problems"],
    )
    corners = set()
    for command, params, _n in core.iter_gcode(cam.program(op)):
        if command == "G1" and "X" in params and "Y" in params:
            corners.add((round(params["X"], 4), round(params["Y"], 4)))
    want = {(23.0, 18.0), (53.0, 18.0), (53.0, 38.0), (23.0, 38.0)}
    _print(
        want <= corners,
        "inside / control: the program goes to the hole's own corners",
        sorted(corners)[:8],
    )
    _no_gouge(cam, setup, [op], "inside / control")

    # -- 3. stock from the preceding setup --------------------------------------------------------
    b = _build(
        [
            BLOCK,
            SETUP,
            {
                "op": "cam_operation",
                "id": "face",
                "setup": "s1",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
            },
            contour(
                "through",
                heights={"bottom": {"from": "stock_bottom", "offset": -0.5}},
                geometry=TABS,
            ),
            {
                "op": "cam_setup",
                "id": "s2",
                "stock": {"mode": "preceding"},
                "wcs": {"flip_z": True},
            },
            {
                "op": "cam_operation",
                "id": "face2",
                "setup": "s2",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
            },
        ]
    )
    s1, s2 = b.objects["s1"], b.objects["s2"]
    fr2 = cam.Frame(s2)
    block = cam.Frame(s1).stock_shape().Volume
    _print(fr2.rest, "preceding: the stock is what Setup1 left", fr2.rest_note)
    _print(
        fr2.stock_solid is not None and fr2.stock_solid.Volume < block - 1000.0,
        "preceding: less than the whole block",
        (fr2.stock_solid.Volume if fr2.stock_solid is not None else None, block),
    )
    play1 = cam.playback(s1)
    play1.finish()
    _print(
        fr2.stock_solid is not None and fr2.stock_solid.Volume >= play1.stock.volume() - 1e-3,
        "preceding: never less than Setup1's simulation left",
        (fr2.stock_solid.Volume if fr2.stock_solid is not None else None, play1.stock.volume()),
    )
    play2 = cam.playback(s2)
    whole = (
        (fr2.stock_box[3] - fr2.stock_box[0])
        * (fr2.stock_box[4] - fr2.stock_box[1])
        * (fr2.stock_box[5] - fr2.stock_box[2])
    )
    _print(
        play2.stock.start_volume() < whole - 500.0,
        "preceding: Simulate starts from what Setup1 left (the cut through is open)",
        (play2.stock.start_volume(), whole),
    )
    _print(
        cam.state(b.objects["face2"]) == "valid",
        "preceding: Setup2's Face is made",
        cam.result(b.objects["face2"]).get("error"),
    )
    _no_gouge(cam, s2, [b.objects["face2"]], "preceding Face")
    # Setup1's toolpaths change: Setup2's need regenerating; until Setup1 is made again
    # the whole block is used, and the setup says so
    b.run(
        {
            "op": "cam_edit",
            "target": "through",
            "options": {"geometry": {"tabs": {"count": 4}}},
            "generate": False,
        }
    )
    _print(
        cam.state(b.objects["face2"]) == "stale",
        "preceding: Setup1 changed, Setup2 needs regenerating",
        cam.state(b.objects["face2"]),
    )
    fr2 = cam.Frame(s2)
    _print(
        not fr2.rest and fr2.rest_note and any("whole stock" in w for w in fr2.warnings),
        "preceding: whole block (and says so) while Setup1 is out of date",
        fr2.warnings,
    )
    cam.generate(cam.needing(s1))
    _print(cam.Frame(s2).rest, "preceding: Setup1 made again, its rest is used again")

    _more_checks(cam, core, leads)

    # -- 4. 3D Adaptive Clearing says it is experimental ------------------------------------------
    b = _build(
        [
            BLOCK,
            SETUP,
            {
                "op": "cam_operation",
                "id": "a3",
                "setup": "s1",
                "kind": "adaptive3d",
                "tool": TOOL,
                "generate": False,
            },
        ]
    )
    planned = cam.plan(b.objects["a3"])
    _print(
        any("experimental" in w and "Simulate" in w for w in planned["warnings"]),
        "3D Adaptive: the plan warns and points at Simulate",
        planned["warnings"],
    )


def _comp_program_ok(cam, core, leads, setup, op, what):
    """The program posted with LinuxCNC reads clean, every pass turns compensation on and
    off once, and nothing goes down sideways (a ramp) while it is on."""
    out = cam.post_process(setup, "linuxcnc")
    _print(
        out["check"]["problems"] == [],
        what + ": the checker reads it clean",
        out["check"]["problems"],
    )
    moves = [m for m in leads.read(cam.toolpath(op)) if isinstance(m, leads.Move)]
    on = off = 0
    comp = False
    bad = []
    pos = [None, None, None]
    for command, params, n in core.iter_gcode(out["gcode"]):
        start = list(pos)
        for i, a in enumerate("XYZ"):
            if a in params:
                pos[i] = params[a]
        if command in ("G41", "G42"):
            comp, on = True, on + 1
        if command == "G40" and comp:
            comp, off = False, off + 1
        if (
            comp
            and None not in start
            and pos[2] < start[2] - 1e-6
            and (abs(pos[0] - start[0]) > 1e-6 or abs(pos[1] - start[1]) > 1e-6)
        ):
            bad.append(n)
    _print(on == off and on >= 2, what + ": on and off once a pass", (on, off))
    _print(bad == [], what + ": no ramp while compensation is on", bad[:5])
    return out


def _more_checks(cam, core, leads):
    import math as _math

    import Part

    # -- Bore / Circular with stock above the hole (the default 1 mm): no rapid into it -------
    b = _build(
        [
            BLOCK,
            {
                "op": "sf_primitive",
                "id": "big",
                "kind": "cylinder",
                "plane": "XY",
                "x": 20,
                "y": 20,
                "diameter": 12,
                "height": 10,
                "operation": "cut",
            },
            SETUP,
        ]
        + [
            {
                "op": "cam_operation",
                "id": kind,
                "setup": "s1",
                "kind": kind,
                "faces": {"type": "cylinder", "radius": 6, "count": 1},
                "tool": TOOL,
            }
            for kind in ("bore", "circular")
        ]
    )
    for kind in ("bore", "circular"):
        _no_gouge(cam, b.objects["s1"], [b.objects[kind]], kind + " under 1 mm of stock")

    # -- Face: the whole stock top, with any face mill (FreeCAD kept the tool inside the
    # stock's outline: its corners stayed uncut over the part, and a 50 mm face mill on a 42 mm
    # wide stock was refused) -------------------------------------------------------------------
    import numpy as _np

    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "blk",
                "kind": "box",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "length": 60,
                "width": 40,
                "height": 20,
                "operation": "new_body",
            },
            {"op": "cam_setup", "id": "s1"},
        ]
    )
    for d in (10, 25, 50, 63):
        b.run(
            {
                "op": "cam_operation",
                "id": "f%d" % d,
                "setup": "s1",
                "kind": "face",
                "tool": core.make_tool("face", float(d)),
            }
        )
        face = b.objects["f%d" % d]
        _print(cam.state(face) == "valid", "face, %d mm face mill: a toolpath" % d)
        if cam.state(face) != "valid":
            continue
        play = cam.playback(b.objects["s1"], [face])
        play.finish()
        left = int((play.stock.heights > play.stock.heights.min() + 0.01).sum())
        _print(
            left == 0 and play.statistics()["collisions"] == 0,
            "face, %d mm face mill: the whole stock top faced, no rapid into it" % d,
            (left, play.collisions[:2], float(_np.max(play.stock.heights))),
        )

    # -- Parallel beside a pocket: no straight cut across the wall's edge (FreeCAD's drop
    # cutter cut straight from one sample to the next, 4 to 6 mm into the top of the wall) ---
    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "blk",
                "kind": "box",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "length": 60,
                "width": 40,
                "height": 20,
                "operation": "new_body",
            },
            {
                "op": "sf_primitive",
                "id": "pk",
                "kind": "box",
                "plane": "XY",
                "x": 10,
                "y": 2,
                "length": 40,
                "width": 36,
                "height": 20,
                "operation": "cut",
            },
            {
                "op": "sf_primitive",
                "id": "fl",
                "kind": "box",
                "plane": "XY",
                "x": 10,
                "y": 2,
                "length": 40,
                "width": 36,
                "height": 8,
                "operation": "join",
            },
            {"op": "cam_setup", "id": "s1"},
        ]
    )
    for tool_type in ("flat", "ball"):
        b.run(
            {
                "op": "cam_operation",
                "id": "par_" + tool_type,
                "setup": "s1",
                "kind": "parallel",
                "tool": core.make_tool(tool_type, 6.0),
            }
        )
        _no_gouge(cam, b.objects["s1"], [b.objects["par_" + tool_type]], "parallel, " + tool_type)

    # -- 3D Adaptive with little stock at the sides (a part whose sides an earlier setup
    # finished): FreeCAD's gave no toolpath at all, not even for the pocket in the part -------
    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "blk",
                "kind": "box",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "length": 60,
                "width": 40,
                "height": 20,
                "operation": "new_body",
            },
            {
                "op": "sf_primitive",
                "id": "bp",
                "kind": "cylinder",
                "plane": "XY",
                "x": 30,
                "y": 20,
                "diameter": 16,
                "height": 4,
                "operation": "cut",
            },
            {
                "op": "cam_setup",
                "id": "s1",
                "stock": {"mode": "relative", "side": 0.3, "top": 0, "bottom": 0},
                "wcs": {"flip_z": True},
            },
        ]
    )
    for d in (6, 12):
        ident = "adapt%d" % d
        try:
            b.run(
                {
                    "op": "cam_operation",
                    "id": ident,
                    "setup": "s1",
                    "kind": "adaptive3d",
                    "tool": core.make_tool("flat", float(d)),
                }
            )
        except Exception as exc:
            _print(False, "3D Adaptive, %d mm, 0.3 mm of side stock: a toolpath" % d, str(exc))
            continue
        play = _no_gouge(cam, b.objects["s1"], [b.objects[ident]], "3D Adaptive, %d mm" % d)
        _print(
            d != 6 or play["removed"] > 500.0,  # (12 mm: no room for its helix in there)
            "3D Adaptive, %d mm, 0.3 mm of side stock: the 16 mm pocket cleared" % d,
            play["removed"],
        )

    # -- two different cutters with one tool number: the machine would cut the second
    # operation's toolpath with the first one's cutter (both were posted as T1) ----------------
    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "blk",
                "kind": "box",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "length": 60,
                "width": 40,
                "height": 20,
                "operation": "new_body",
            },
            {"op": "cam_setup", "id": "s1"},
            {
                "op": "cam_operation",
                "id": "f",
                "setup": "s1",
                "kind": "face",
                "tool": core.make_tool("face", 50.0, number=1),
            },
            {
                "op": "cam_operation",
                "id": "c",
                "setup": "s1",
                "kind": "contour2d",
                "faces": {"normal": [0, 0, -1], "count": 1},
                "tool": core.make_tool("flat", 6.0, number=1),
            },
        ]
    )
    try:
        cam.post_process(b.objects["s1"], "grbl")
        said = ""
    except cam.CamError as exc:
        said = str(exc)
    _print(
        "T1 is the 50 mm face mill (Face1) and the 6 mm flat end mill (2D Contour1)" in said,
        "tool numbers: two cutters as T1 are not posted, and the refusal says which",
        said,
    )
    b.run(
        {
            "op": "cam_edit",
            "target": "c",
            "options": {"tool": core.make_tool("flat", 6.0, number=2)},
        }
    )
    out = cam.post_process(b.objects["s1"], "grbl")
    _print(
        out["check"]["problems"] == [] and "T2" in out["gcode"],
        "tool numbers: with its own number the program is posted",
        out["check"]["problems"],
    )

    # -- NC Program: two setups (the part turned) in one file -----------------------------------
    import re as _re
    import tempfile as _tempfile

    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "blk",
                "kind": "box",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "length": 60,
                "width": 40,
                "height": 20,
                "operation": "new_body",
            },
            {
                "op": "sf_primitive",
                "id": "bp",
                "kind": "cylinder",
                "plane": "XY",
                "x": 30,
                "y": 20,
                "diameter": 16,
                "height": 4,
                "operation": "cut",
            },
            {"op": "cam_setup", "id": "s1"},
            {
                "op": "cam_operation",
                "id": "f1",
                "setup": "s1",
                "kind": "face",
                "tool": core.make_tool("face", 50.0, number=1),
            },
            {
                "op": "cam_setup",
                "id": "s2",
                "stock": {"mode": "preceding"},
                "wcs": {"flip_z": True},
            },
            {
                "op": "cam_operation",
                "id": "f2",
                "setup": "s2",
                "kind": "face",
                "tool": core.make_tool("face", 50.0, number=1),
            },
            {
                "op": "cam_operation",
                "id": "p2",
                "setup": "s2",
                "kind": "pocket2d",
                "faces": {"type": "plane", "at": {"axis": "z", "value": 4}, "count": 1},
                "tool": core.make_tool("flat", 6.0, number=2),
            },
        ]
    )
    doc = b.objects["s1"].Document
    folder = _tempfile.mkdtemp(prefix="fission180-nc-")
    prog = cam.create_nc_program(doc, {"name": "2001", "post": "linuxcnc", "folder": folder})
    _print(
        [o.Label for o in cam.nc_operations(prog)] == ["Face1", "Face2", "2D Pocket1"],
        "NC Program: every operation of both setups by default, in browser order",
        [o.Label for o in cam.nc_operations(prog)],
    )
    out = cam.post_nc_program(prog)
    text = open(out["file"], encoding="utf-8").read() if out.get("file") else ""
    words = _re.findall(r"^(?:N\d+ )?(M0|M00|G5[4-9])\b", text, _re.M)
    stop = text.find("\nM0")
    _print(
        out["file"].endswith("2001.ngc")
        and out["check"]["problems"] == []
        and "M0" in words
        and stop > text.find("finish operation: Face1")
        and not _re.search(r"^G[0-3]\b", text[text.find("begin operation: Face2") : stop], _re.M),
        "NC Program: one LinuxCNC file, the program stops (M0) before the turned setup (both "
        "G54), nothing the checker minds",
        (out["file"], out["check"]["problems"], words),
    )
    b.run({"op": "cam_edit", "target": "s2", "post": {"wcs_offset": 2}})
    out = cam.post_nc_program(prog)
    lines = out["gcode"].splitlines()

    # every move of Setup2's operations comes after a G55 since the last G54
    def offset_at(marker):
        at = out["gcode"].find(marker)
        before = out["gcode"][:at]
        after = out["gcode"][at:]
        first_move = _re.search(r"^G[0-3]\b", after, _re.M)
        chunk = before + after[: first_move.start()] if first_move else before
        found = _re.findall(r"^(G5[4-9])\b", chunk, _re.M)
        return found[-1] if found else None

    _print(
        "M0" not in _re.findall(r"^(M0)\b", out["gcode"], _re.M)
        and offset_at("(Face2") == "G55"
        and offset_at("(2D Pocket1") == "G55"
        and offset_at("(Face1") == "G54",
        "NC Program: Setup2 in G55 (WCS Offset 2): its moves after G55, no stop",
        [ln for ln in lines if ln.split() and ln.split()[0] in ("G54", "G55", "M0")],
    )
    cam.update_nc_program(prog, ops=[b.objects["f1"], b.objects["p2"]])
    doc.removeObject(b.objects["f1"].Name)
    _print(
        [o.Label for o in cam.nc_operations(prog)] == ["2D Pocket1"],
        "NC Program: a deleted operation is simply gone from it",
        [o.Label for o in cam.nc_operations(prog)],
    )
    b.run(
        {
            "op": "cam_edit",
            "target": "p2",
            "options": {"tool": core.make_tool("flat", 6.0, number=1)},
        }
    )
    cam.update_nc_program(prog, ops=[b.objects["f2"], b.objects["p2"]])
    try:
        cam.post_nc_program(prog)
        said = ""
    except cam.CamError as exc:
        said = str(exc)
    _print("T1 is the" in said, "NC Program: a tool number clash is refused", said)

    # -- round stock along X, and a tube --------------------------------------------------------
    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "bar",
                "kind": "cylinder",
                "plane": "YZ",
                "x": 0,
                "y": 0,
                "diameter": 20,
                "height": 50,
                "operation": "new_body",
            },
            {
                "op": "cam_setup",
                "id": "s1",
                "stock": {"mode": "rel_cylinder", "axis": "x", "side": 2, "top": 1, "bottom": 1},
                "wcs": {"origin": "stock_point", "box_point": [0, 0, 1]},
            },
            {
                "op": "cam_operation",
                "id": "face",
                "setup": "s1",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
                "options": {"heights": {"bottom": {"from": "stock_top", "offset": -1.0}}},
            },
        ]
    )
    setup = b.objects["s1"]
    fr = cam.frame(setup)
    sb = fr.stock_box
    _print(
        fr.stock_solid is not None
        and abs(fr.stock_solid.Volume - _math.pi * 12.0**2 * 52.0) < 1.0
        and abs((sb[3] - sb[0]) - 52.0) < 1e-6
        and abs((sb[4] - sb[1]) - 24.0) < 1e-6,
        "round stock along X: 24 mm across (the bar's 20 and 2), 52 long, lying down",
        (fr.stock_solid.Volume if fr.stock_solid is not None else None, sb),
    )
    play = cam.playback(setup)
    lying = 52.0 * (24.0 * 12.0 + _math.pi * 12.0**2 / 2.0)  # (seen from above: under the top)
    _print(
        abs(play.stock.start_volume() - lying) < 0.03 * lying,
        "round stock along X: Simulate starts from its top, seen from above",
        (play.stock.start_volume(), lying),
    )
    _no_gouge(cam, setup, [b.objects["face"]], "round stock along X")

    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "ring",
                "kind": "cylinder",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "diameter": 60,
                "height": 10,
                "operation": "new_body",
            },
            {
                "op": "sf_primitive",
                "id": "hole",
                "kind": "cylinder",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "diameter": 30,
                "height": 10,
                "operation": "cut",
            },
            {
                "op": "cam_setup",
                "id": "s1",
                "stock": {
                    "mode": "fix_tube",
                    "diameter": 66,
                    "inner_diameter": 26,
                    "height": 12,
                    "z_position": "max",
                    "z_offset": 1,
                },
                "wcs": {"origin": "stock_point", "box_point": [0, 0, 1]},
            },
            {
                "op": "cam_operation",
                "id": "face",
                "setup": "s1",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
            },
        ]
    )
    setup = b.objects["s1"]
    fr = cam.frame(setup)
    tube = _math.pi * (33.0**2 - 13.0**2) * 12.0
    _print(
        fr.stock_solid is not None
        and abs(fr.stock_solid.Volume - tube) < 1.0
        and fr.warnings == [],
        "tube: 66 across, a 26 bore, 12 high, round the ring with nothing in its bore",
        (fr.stock_solid.Volume if fr.stock_solid is not None else None, tube, fr.warnings),
    )
    play = cam.playback(setup)
    _print(
        abs(play.stock.start_volume() - tube) < 0.04 * tube,
        "tube: Simulate starts from the tube (its bore empty)",
        (play.stock.start_volume(), tube),
    )
    _no_gouge(cam, setup, [b.objects["face"]], "tube")
    b.run({"op": "cam_edit", "target": "s1", "stock": {"inner_diameter": 40}})
    fr = cam.Frame(setup)
    _print(
        any("bore" in w for w in fr.warnings),
        "tube: a bore that cuts into the part says so",
        fr.warnings,
    )
    b.run({"op": "cam_edit", "target": "s1", "stock": {"inner_diameter": 30}})
    fr = cam.Frame(setup)
    _print(
        any("touches the tube's bore" in w for w in fr.warnings),
        "tube: a bore the part only touches (the ring's own 30 mm) says so too",
        fr.warnings,
    )
    b.run({"op": "cam_edit", "target": "s1", "stock": {"inner_diameter": 29.9}})
    fr = cam.Frame(setup)
    _print(
        fr.warnings == [],
        "tube: a bore 0.05 mm clear of the part says nothing",
        fr.warnings,
    )

    # -- round stock round a curved part: from its exact surface, never its edges' points ----
    # (a sphere's widest circle lies on none of its edges; a ball lying along X likewise)
    for axis in ("z", "x"):
        b = _build(
            [
                {
                    "op": "sf_primitive",
                    "id": "ball",
                    "kind": "sphere",
                    "plane": "XY",
                    "x": 0,
                    "y": 0,
                    "diameter": 40,
                    "operation": "new_body",
                },
                {
                    "op": "cam_setup",
                    "id": "s1",
                    "stock": {
                        "mode": "rel_cylinder",
                        "axis": axis,
                        "side": 0,
                        "top": 0,
                        "bottom": 0,
                    },
                },
            ]
        )
        fr = cam.Frame(b.objects["s1"])
        out = sum(s.cut(fr.stock_solid).Volume for s in fr.shapes)
        _print(
            out < 1e-3 and abs(fr.stock_box[4] - fr.stock_box[1] - 40.0) < 1e-3,
            "round stock along %s with no side offset round a 40 mm ball: nothing of the "
            "ball outside it, 40 mm across" % axis.upper(),
            (out, fr.stock_box),
        )

    # -- round stock (Relative size cylinder) round a round part ------------------------------

    b = _build(
        [
            {
                "op": "sf_primitive",
                "id": "rod",
                "kind": "cylinder",
                "plane": "XY",
                "x": 0,
                "y": 0,
                "diameter": 40,
                "height": 20,
                "operation": "new_body",
            },
            {
                "op": "cam_setup",
                "id": "s1",
                "stock": {"mode": "rel_cylinder", "side": 3, "top": 1, "bottom": 0},
                "wcs": {"origin": "stock_point", "box_point": [0, 0, 1]},
            },
            {
                "op": "cam_operation",
                "id": "face",
                "setup": "s1",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
            },
            {
                "op": "cam_operation",
                "id": "round",
                "setup": "s1",
                "kind": "contour2d",
                "faces": {"normal": [0, 0, -1], "count": 1},
                "tool": TOOL,
                "options": {"passes": {"multiple_depths": True, "stepdown": 5}},
            },
        ]
    )
    setup = b.objects["s1"]
    fr = cam.frame(setup)
    want = _math.pi * 23.0**2 * 21.0
    _print(
        fr.stock_solid is not None and abs(fr.stock_solid.Volume - want) < 1.0,
        "round stock: a cylinder 46 mm across (the rod's 40 and 3 a side), 21 high",
        (fr.stock_solid.Volume if fr.stock_solid is not None else None, want),
    )
    play = cam.playback(setup)
    _print(
        abs(play.stock.start_volume() - want) < 0.03 * want,
        "round stock: Simulate starts from the cylinder, not its box",
        (play.stock.start_volume(), want, 46.0 * 46.0 * 21.0),
    )
    for name in ("face", "round"):
        _print(
            cam.state(b.objects[name]) == "valid",
            "round stock: %s made" % name,
            cam.result(b.objects[name]).get("error"),
        )
    _no_gouge(cam, setup, [b.objects["face"], b.objects["round"]], "round stock")
    out = cam.post_process(setup, "grbl")
    _print(
        out["check"]["problems"] == [],
        "round stock: Grbl program reads clean",
        out["check"]["problems"],
    )

    # -- Drill > Tapping with a sample M6 tap; the sample tools' holders ---------------------
    m6 = [t for t in core.sample_library("mm") if t["type"] == "tap" and t["thread"] == "M6"][0]
    mill = [t for t in core.sample_library("mm") if t["name"] == "6 mm flat end mill"][0]
    deep = [t for t in core.sample_library("mm") if t["type"] == "drill" and t["diameter"] == 5.0][
        0
    ]
    b = _build(
        [
            BLOCK,
            {
                "op": "sf_primitive",
                "id": "h1",
                "kind": "cylinder",
                "plane": "XY",
                "x": 20,
                "y": 20,
                "diameter": 5,
                "height": 10,
                "operation": "cut",
            },
            SETUP,
            {
                "op": "cam_operation",
                "id": "tap",
                "setup": "s1",
                "kind": "drill",
                "faces": {"type": "cylinder", "radius": 2.5, "count": 1},
                "tool": m6,
                "options": {"passes": {"cycle": "tapping"}},
            },
            {
                "op": "cam_operation",
                "id": "g83",
                "setup": "s1",
                "kind": "drill",
                "faces": {"type": "cylinder", "radius": 2.5, "count": 1},
                "tool": deep,
                "options": {"passes": {"cycle": "deep_drilling", "peck_depth": 3}},
            },
            dict(contour("sample", passes={"multiple_depths": True, "stepdown": 4}), tool=mill),
        ]
    )
    setup, tap = b.objects["s1"], b.objects["tap"]
    _print(cam.state(tap) == "valid", "tapping: a toolpath", cam.result(tap).get("error"))
    speed = m6["cutting"]["spindle_speed"]
    for post, units, want in (
        ("fanuc", "mm", "F%.3f" % (speed * 1.0)),
        ("centroid", "mm", "F%.1f" % (speed * 1.0)),
        ("linuxcnc", "mm", "K1.0000"),
        ("fanuc", "in", "F%.4f" % (speed / 25.4)),
        ("linuxcnc", "in", "K0.0394"),
    ):
        cam.set_suppressed(b.objects["g83"], True)
        cam.set_suppressed(b.objects["sample"], True)
        out = cam.post_process(setup, post, units=units)
        lines = [ln for ln in out["gcode"].splitlines() if "G84" in ln or "G33.1" in ln]
        _print(
            out["check"]["problems"] == [],
            "tapping / %s %s: the checker reads it clean" % (post, units),
            out["check"]["problems"],
        )
        _print(
            lines and all(want in ln for ln in lines),
            "tapping / %s %s: one pitch a turn (%s)" % (post, units, want),
            lines,
        )
    # a left-hand tap: G74 with the spindle reversed (M4), in every post that taps
    b.run({"op": "cam_edit", "target": "tap", "tool": dict(m6, hand="left"), "generate": True})
    _print("G74" in cam.toolpath(tap), "left-hand tap: FreeCAD's G74")
    for post, want in (("fanuc", "G74"), ("centroid", "G74"), ("linuxcnc", "G33.1")):
        out = cam.post_process(setup, post)
        words = [core.strip_comment(ln).split() for ln in out["gcode"].splitlines()]
        flat = [w for ln in words for w in ln]
        _print(
            out["check"]["problems"] == [] and want in flat and "M4" in flat and "M3" not in flat,
            "left-hand tap / %s: %s with the spindle reversed, read clean" % (post, want),
            out["check"]["problems"],
        )
    b.run({"op": "cam_edit", "target": "tap", "tool": m6, "generate": True})
    for post in ("grbl", "marlin", "smoothie", "rrf", "mach3_mach4", "refactored_masso_g3"):
        try:
            cam.post_process(setup, post)
            _print(False, "tapping / %s: refused" % post)
        except core.CamError as exc:
            _print("taps, but" in str(exc), "tapping / %s: refused" % post, exc)
    cam.set_suppressed(tap, True)
    cam.set_suppressed(b.objects["g83"], False)
    for post in ("rrf", "grbl", "marlin"):
        out = cam.post_process(setup, post)
        words = {w for ln in out["gcode"].splitlines() for w in core.strip_comment(ln).split()}
        _print(
            not ({"G81", "G82", "G83", "G73", "G85"} & words),
            "deep drilling / %s: as plain moves" % post,
            sorted(words & {"G83"}),
        )
    cam.set_suppressed(tap, False)
    cam.set_suppressed(b.objects["sample"], False)
    play = cam.playback(setup)
    play.finish()
    _print(play.collisions == [], "tapping, drilling, sample end mill: no rapid into the stock")
    _print(
        play.hits == [],
        "sample tools in their ER holders: nothing but the flutes in the stock",
        play.hits[:2],
    )
    _print(
        all(float(t["holder"]["diameter"]) > 0 for t in (m6, mill, deep)),
        "sample tools carry their holders",
    )

    # -- Drill: Reaming (G85), and the cycles as moves for controllers without them -------------
    b = _build(
        [
            BLOCK,
            {
                "op": "sf_primitive",
                "id": "h1",
                "kind": "cylinder",
                "plane": "XY",
                "x": 20,
                "y": 20,
                "diameter": 6,
                "height": 10,
                "operation": "cut",
            },
            SETUP,
            {
                "op": "cam_operation",
                "id": "ream",
                "setup": "s1",
                "kind": "drill",
                "faces": {"type": "cylinder", "radius": 3, "count": 1},
                "tool": {"type": "drill", "diameter": 6, "number": 3},
                "options": {"passes": {"cycle": "reaming"}},
            },
            {
                "op": "cam_operation",
                "id": "peck",
                "setup": "s1",
                "kind": "drill",
                "faces": {"type": "cylinder", "radius": 3, "count": 1},
                "tool": {"type": "drill", "diameter": 6, "number": 3},
                "options": {"passes": {"cycle": "chip_breaking", "peck_depth": 4}},
            },
        ]
    )
    setup = b.objects["s1"]
    _print(
        cam.state(b.objects["ream"]) == "valid",
        "reaming: a toolpath",
        cam.result(b.objects["ream"]).get("error"),
    )
    _print("G85" in cam.toolpath(b.objects["ream"]), "reaming: FreeCAD's G85 cycle")
    for post in core.POSTS:
        out = cam.post_process(setup, post)
        words = {w for ln in out["gcode"].splitlines() for w in core.strip_comment(ln).split()}
        _print(
            out["check"]["problems"] == [],
            "drill / %s: the checker reads it clean" % post,
            out["check"]["problems"],
        )
        if post in core.EXPAND_CYCLES_POSTS:
            _print(
                not ({"G73", "G85"} & words),
                "drill / %s: no G73 / G85 for a controller without them" % post,
                sorted({"G73", "G85"} & words),
            )
        else:
            _print("G85" in words and "G73" in words, "drill / %s: G85 and G73 kept" % post)
    play = cam.playback(setup)
    play.finish()
    _print(
        play.collisions == [] and play.hits == [],
        "drill: nothing in the stock at rapid speed or by the holder",
    )

    # -- Simulate: the shoulder, the shaft and the holder ----------------------------------------
    short = dict(TOOL, flute_length=6.0, shoulder_length=7.0, body_length=30.0)
    # (9.5 mm below the holder: at the last pass, 11 mm down, the holder's face is 1.5 mm
    # into the stock, which stands 14 mm round the tool)
    holder = dict(TOOL, flute_length=9.0, shoulder_length=9.0, body_length=9.5)
    holder["holder"] = {"name": "ER16", "diameter": 28.0, "length": 40.0}
    b = _build(
        [
            BLOCK,
            SETUP,
            dict(contour("deep_one"), tool=short),
            dict(
                contour("deep_steps", passes={"multiple_depths": True, "stepdown": 4}),
                tool=short,
            ),
            dict(contour("held", passes={"multiple_depths": True, "stepdown": 4}), tool=holder),
        ]
    )
    setup = b.objects["s1"]
    for name, part, want in (
        ("deep_one", "shoulder", True),
        ("deep_steps", None, False),
        ("held", "holder", True),
    ):
        play = cam.playback(setup, [b.objects[name]])
        play.finish()
        parts = sorted({h["part"] for h in play.hits})
        if want:
            _print(part in parts, "Simulate: %s finds the %s in the stock" % (name, part), parts)
        else:
            _print(parts == [], "Simulate: %s has nothing in the stock" % name, play.hits[:2])
        _print(play.collisions == [], "Simulate: %s has no rapid into the stock" % name)

    # -- compensation with finishing passes, and with a ramp ------------------------------------
    b = _build(
        [
            BLOCK,
            SETUP,
            contour(
                "fin",
                passes={
                    "compensation": "control",
                    "finishing_passes": 1,
                    "finishing_stepover": 0.5,
                },
            ),
            contour(
                "ramp",
                passes={"compensation": "control", "multiple_depths": True, "stepdown": 4},
                linking={"ramp": "helix", "ramp_angle": 5},
                geometry=TABS,
            ),
        ]
    )
    setup = b.objects["s1"]
    for name in ("fin", "ramp"):
        op = b.objects[name]
        _print(
            cam.state(op) == "valid", "control + %s: a toolpath" % name, cam.result(op).get("error")
        )
        _no_gouge(cam, setup, [op], "control + " + name)
        _comp_program_ok(cam, core, leads, setup, op, "control + " + name)
        cam.set_suppressed(op, True)
    for name in ("fin", "ramp"):
        cam.set_suppressed(b.objects[name], False)

    # -- the passes come down at rapid speed through what the pass before cut ----------------------
    b = _build([BLOCK, SETUP, contour("deep", passes={"multiple_depths": True, "stepdown": 4})])
    setup, op = b.objects["s1"], b.objects["deep"]
    downs = [
        s["points"][-1][2]
        for s in cam.segments(op)
        if s["kind"] == "rapid" and s["points"][-1][2] < 0.0
    ]
    _print(
        sorted(round(z, 3) for z in downs) == [-7.5, -3.5],
        "between passes: rapid down to 0.5 mm above the cut before",
        downs,
    )
    stats = _no_gouge(cam, setup, [op], "between passes")
    _print(stats["time_s"] > 0, "between passes: simulated")

    # -- Entry positions --------------------------------------------------------------------------
    # a click on the block's left face (design x 0, y 30): the setup's origin is the stock's
    # -X -Y top corner, 8 mm round the block and 1 mm above it, so the contour starts at
    # (8 - 3, 38) in the setup
    b = _build(
        [
            BLOCK,
            SETUP,
            contour(
                "entry",
                passes={"multiple_depths": True, "stepdown": 6},
                linking={"entry_points": [[0.0, 30.0, 5.0]]},
            ),
        ]
    )
    setup, op = b.objects["s1"], b.objects["entry"]
    _print(cam.state(op) == "valid", "entry: a toolpath", cam.result(op).get("error"))
    moves = [m for m in leads.read(cam.toolpath(op)) if isinstance(m, leads.Move)]
    starts = [moves[f].end for f, _l in leads.passes(moves)]
    _print(
        starts and all(abs(p[0] - 5.0) < 1e-4 and abs(p[1] - 38.0) < 1e-4 for p in starts),
        "entry: every pass meets the contour where it was clicked",
        starts,
    )
    _no_gouge(cam, setup, [op], "entry")
    b.run(
        {
            "op": "cam_edit",
            "target": "entry",
            "options": {"linking": {"entry_points": [[30.0, 70.0, 5.0]]}},
            "generate": False,
        }
    )
    try:
        cam.plan(op)
        _print(False, "entry: a point off the contour is refused")
    except core.CamError as exc:
        _print(
            "Entry position 1 is not on the picked contour" in str(exc),
            "entry: a point off the contour is refused",
            exc,
        )

    # -- the rest stock knows what was cut from the far side ----------------------------------------
    # Setup1 faces 4 mm off the top (into the block: only the stock matters here); Setup2 (turned over, stock from Setup1) faces
    # the bottom; Setup3 (turned back, stock from Setup2) must still see Setup1's pocket
    b = _build(
        [
            BLOCK,
            SETUP,
            {
                "op": "cam_operation",
                "id": "pocket",
                "setup": "s1",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
                "options": {"heights": {"bottom": {"from": "stock_top", "offset": -4.0}}},
            },
            {
                "op": "cam_setup",
                "id": "s2",
                "stock": {"mode": "preceding"},
                "wcs": {"flip_z": True},
            },
            {
                "op": "cam_operation",
                "id": "back",
                "setup": "s2",
                "kind": "face",
                "tool": {"type": "flat", "diameter": 10, "number": 1},
            },
            {"op": "cam_setup", "id": "s3", "stock": {"mode": "preceding"}},
        ]
    )
    s1, s2, s3 = b.objects["s1"], b.objects["s2"], b.objects["s3"]
    rest1, _w = cam.rest_stock(s1)
    rest2, why = cam.rest_stock(s2)
    _print(rest2 is not None, "far side: Setup2 leaves a rest", why)
    if rest2 is not None:
        # Setup1 took the top 4 mm (design Z 7..11 over the stock); Setup2, seen from its own
        # side, cannot see that: the rest must still not have it
        probe = App.Vector(30.0, 20.0, 9.0)
        _print(not rest2.isInside(probe, 1e-6, True), "far side: what Setup1 cut stays cut", probe)
        _print(
            rest2.Volume <= rest1.Volume + 1e-6,
            "far side: never more than Setup1 left",
            (rest2.Volume, rest1.Volume),
        )
        # Setup3 (the top up again) starts from both: Setup1's cut on top and Setup2's under
        # the block are gone in the middle (the corners a round tool cannot reach stay)
        fr3 = cam.Frame(s3)
        shape3 = fr3.stock_shape()  # (design coordinates)
        gone = [App.Vector(30.0, 20.0, 9.0), App.Vector(30.0, 20.0, -1.0)]
        _print(
            fr3.rest and not any(shape3.isInside(v, 1e-6, True) for v in gone),
            "far side: Setup3's stock has neither cut (top and underneath)",
            [shape3.isInside(v, 1e-6, True) for v in gone],
        )
        _print(
            shape3.isInside(App.Vector(30.0, 20.0, 5.0), 1e-6, True),
            "far side: the block itself is still there",
        )
    del Part
