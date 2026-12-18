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
            out = cam.post_process(setup, post, background=(post == "fanuc"))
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
