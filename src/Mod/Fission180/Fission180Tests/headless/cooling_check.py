# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling from a design to its numbers with the real solver, in real FreeCAD without a
window: a chip on a board in a box (closed, with vents, with a fan), heated upright plates against
the published channel correlation, and a whole study made, solved and read with the AI tools.

    COOLING_ONLY="closed fan" freecadcmd -c "from Fission180Tests.headless import cooling_check; cooling_check.main()"

runs only those cases, COOLING_CELLS=15000 on another grid. The grids are small (a test, not a study): what is asked of the numbers says so."""

import math
import os
import sys
import time
import traceback

import FreeCAD as App
import Part

from fission180 import cooling, cooling_core, simulation_results
from fission180 import simulation as sim
from Fission180Tests.headless import cooling_designs as designs
from Fission180Tests.headless.cooling_setup_check import BAD, bad, expect, near, stacked
from Fission180Tests.headless.sim_benchmarks import make_body

CASES = []
DONE = {}  # name -> the "cooling" of a solve, for the comparison at the end
V = App.Vector


def case(function):
    CASES.append(function)
    return function


def solve(study, cells, timeout=1500, always=False):
    """The study solved on about `cells` cells (always: whatever COOLING_CELLS says); its numbers printed and returned."""
    cells = cells if always else int(os.environ.get("COOLING_CELLS", cells))
    kept = cooling_core.GRIDS
    cooling_core.GRIDS = tuple((key, words, cells) for key, words, _n in kept)
    start = time.time()
    try:
        summary = sim.solve(study, timeout=timeout)
    finally:
        cooling_core.GRIDS = kept
    done = summary["cooling"]
    print("cooling %s: %.0f s, %d cells, settled %s; %s" % (
        study.Label, time.time() - start, done["cells"], done["converged"],
        ", ".join("%s %.1f" % (p["label"], p["highest"]) for p in done["parts"] if p["highest"] is not None)), flush=True)
    for name in ("fans", "vents", "balance"):
        print("cooling    %s %s" % (name, done[name]), flush=True)
    print("cooling    %s" % " ".join(str(w) for w in cooling.said(study)), flush=True)
    return done


def balanced(done, made):
    expect("it settled", done["converged"], done["words"])
    b = done["balance"]
    near("the heat made", b["made"], made, 1e-6 * made)
    expect("the heat adds up", abs(b["missing"]) < 0.02, str(b))


def boxed(vents, fan, power=2.0, flow=None):
    doc = App.newDocument("Cooling")
    parts = designs.boxed(doc, vents=vents, fan=fan)
    study = sim.create_study(doc, cooling_core.KIND)
    sim.add_item(study, "load", "part_heat", [(parts["chip"], "")], {"power": power, "limited": True, "limit": 85.0})
    sim.add_item(study, "load", "circuit_board", [(parts["board"], "")])
    if fan:
        hole = designs.round_hole(parts["case"])
        sim.add_item(study, "load", "fan", [(parts["case"], hole)], {"flow": flow})
    doc.recompute()
    return study, parts


def chip(done):
    return [p for p in done["parts"] if p["label"] == "Chip"][0]


def judged(study):
    """(state, the legend's words, {part: the table's words}, all sentences) of a solved study."""
    done = cooling.cooling_of(study)
    rows = {p["label"]: cooling_core.judged_words(done, p) for p in done["parts"]}
    return simulation_results.verdict(study)[0], simulation_results.short_verdict(study, None, None)[1], rows, " ".join(
        cooling_core.sentences(done))


def still_air(warmer, area):
    """W/(m2 K) that a warm block as a whole gives to still air of 25 °C when it is `warmer` K over it; area: m2 of the faces
    the air reaches. M. M. Yovanovich's form for blocks of any shape, on the square root of the area:
    Nu = 3.47 + 0.97 x 0.513 Ra^0.25. A formula, not read in the original (two people wrote it down from memory alike);
    good for about 15 %. Flat walls added up give a third too much: the air warmed at the sides flows on over the top."""
    from fission180 import air_grid_core as ag

    a = ag.air_at(25.0 + warmer / 2.0)
    length = math.sqrt(area)
    ra = 9.80665 * a.expansion * warmer * length**3 / (a.viscosity / a.density * a.conductivity / a.density / a.heat)
    return (3.47 + 0.97 * 0.513 * ra**0.25) * a.conductivity / length


def outer_walls(result, size):
    """((m2, K over the room) of the four outer sides, the same of the lid) of a case standing on Z = 0 at the origin."""
    import numpy as np

    grid, wide = result.grid, [np.diff(e) for e in result.grid.edges]
    rows = []
    for axis, end, at in ((0, -1, 0.0), (0, 1, size[0]), (1, -1, 0.0), (1, 1, size[1]), (2, 1, size[2])):
        k = int(np.argmin(np.abs(grid.edges[axis] - at)))
        body, room = (k, k - 1) if end < 0 else (k - 1, k)
        on = (np.take(result.solid, body, axis=axis) >= 0) & (np.take(result.solid, room, axis=axis) < 0)
        area = np.outer(*[wide[n] for n in range(3) if n != axis])[on] * 1e-6
        rows.append((float(area.sum()), float((np.take(result.temperature, body, axis=axis)[on] * area).sum())))
    parts = [tuple(sum(c) for c in zip(*some)) for some in (rows[:4], rows[4:])]
    return [(area, warm / area - 25.0) for area, warm in parts]


@case
def closed():
    """No air gets in or out: all the heat goes through the walls, whose outside is as warm as the hand
    formula for a surface in still air says."""
    study, _parts = boxed(False, False)
    done = DONE["closed"] = solve(study, 40000)
    balanced(done, 2.0)
    expect("no fan and no vent", not done["fans"] and not done["vents"])
    walls = {p["label"]: p for p in done["parts"]}
    out = walls["Case"]["to_air"] + walls["Case"]["radiated"] + walls["Lid"]["to_air"] + walls["Lid"]["radiated"]
    # (what the walls give the room less what the air inside gives them is all there is; the part
    # numbers count both sides, so only the sum with the chip and the board is the 2 W)
    inside = sum(walls[n]["to_air"] + walls[n]["radiated"] for n in ("Chip", "Board"))
    near("the walls pass on what the parts give", out + inside, 2.0, 0.1)
    # by hand: the four sides and the lid (the floor stands on a table) in still air, by the formula for a whole block
    (sides, side), (top, over) = outer_walls(cooling.air_result(study), (120.0, 80.0, 40.0))
    area = sides + top
    warmer = (sides * side + top * over) / area
    by_air, by_hand = done["balance"]["by_air"], area * warmer * still_air(warmer, area)
    print("cooling    outside: sides %.1f K, lid %.1f K over the room; by air %.3f W, by the formula %.3f W"
          % (side, over, by_air, by_hand), flush=True)
    expect("the walls give the air what the formula says", abs(by_air / by_hand - 1.0) < 0.15, "%.3f, by hand %.3f" % (by_air, by_hand))


@case
def vents():
    """Slots in both ends: cooler than closed, and air goes in and out by itself."""
    study, _parts = boxed(True, False)
    done = DONE["vents"] = solve(study, 40000)
    balanced(done, 2.0)
    if "closed" in DONE:
        expect("vents cool the chip", chip(done)["highest"] < chip(DONE["closed"])["highest"] - 1.0,
               "%.1f, closed %.1f" % (chip(done)["highest"], chip(DONE["closed"])["highest"]))


@case
def grilles():
    """Two grilles that are not drawn, on a wall and on the lid: warm air leaves by the lid, as much as the wall lets in."""
    study, parts = boxed(False, False)
    low = designs.face_of(parts["case"], lambda f: abs(f.CenterOfMass.x) < 1e-6)
    top = designs.face_of(parts["lid"], lambda f: f.CenterOfMass.z > 39.999)
    for body, face in ((parts["case"], low), (parts["lid"], top)):
        sim.add_item(study, "load", "vent", [(body, face)], {"free": 40.0, "hole": 2.0})
    done = DONE["grilles"] = solve(study, 40000)
    balanced(done, 2.0)
    wall, lid = done["vents"]
    come = wall["flow_in"] - wall["flow_out"]
    leave = lid["flow_out"] - lid["flow_in"]
    expect("in by the wall, out by the lid", come > 0 and leave > 0, str(done["vents"]))
    near("what comes in goes out", leave, come, 0.03 * come)
    expect("the air that leaves is warm", lid["temperature"] is not None and lid["temperature"] > 25.5, str(lid))
    expect("the box is still there", {"Case", "Lid"} <= {p["label"] for p in done["parts"]})
    if "closed" in DONE:
        expect("cooler than closed", chip(done)["highest"] < chip(DONE["closed"])["highest"] - 2.0)


@case
def fan():
    """A fan that always moves the same air: what it carries off warms it by P / (rho c Q)."""
    study, _parts = boxed(True, True, flow=3.0)
    done = DONE["fan"] = solve(study, 40000)
    balanced(done, 2.0)
    (row,) = done["fans"]
    near("the fan's airflow", row["flow"], 3.0 / 3600.0, 1e-3 * 3.0 / 3600.0)
    for other in ("closed", "vents"):
        if other in DONE:
            expect("a fan is better than %s" % other, chip(done)["highest"] < chip(DONE[other])["highest"] - 2.0)
    # On the Normal grid the chip shows 64.7 degrees and is green against 85, with "80" in the documents. That 80 is the bound, not
    # the estimate: the highest value of the swing, plus the grid's doubt (4.0), plus 20 % of the rise for turbulent air and
    # 9 % for how the fan's air divides between the slots, all added up though they hardly come together. A green means that
    # even the bound is under the limit. What the study puts no number on (a real case was never measured) is not in it.
    part = chip(done)
    top = max(part["highest"], part["peak"]) + max(cooling_core.MARGIN, part["unsure"] + part["warmer"])
    print("cooling    chip %.1f, at most %.1f with every doubt, limit %g: %s" % (
        part["highest"], top, part["limit"], cooling_core.judged_words(done, part)), flush=True)
    expect("green only when the bound is under the limit", (cooling_core.judged(done, part) == "ok") == (
        top <= part["limit"] and not cooling_core.too_rough(done, part)), "%.2f, %s" % (top, cooling_core.judged(done, part)))
    # the air that leaves by the slots, on a probe row just inside them
    result = cooling.air_result(study)
    import numpy as np

    x = 117.0
    ys, zs = np.meshgrid(np.linspace(20.5, 59.5, 40), np.concatenate([np.linspace(k, k + 4, 9) for k in (12.2, 20.2, 28.2)]))
    points = np.stack([np.full(ys.size, x), ys.ravel(), zs.ravel()], axis=1)
    speed, warm = result.velocity_at(points)[:, 0], result.temperature_at(points)
    out = np.maximum(speed, 0.0)
    leaves = float((out * warm).sum() / out.sum())
    rho_c = 1.184 * 1006.0
    carried = done["balance"]["by_air"]
    by_hand = 25.0 + carried / (rho_c * row["flow"])
    print("cooling    air leaves at %.2f, by hand %.2f (%.2f W of 2)" % (leaves, by_hand, carried), flush=True)
    expect("the air is warmed by P / (rho c Q)", abs(leaves - by_hand) < 0.35 * (by_hand - 25.0),
           "%.2f, by hand %.2f" % (leaves, by_hand))


@case
def two_at_once():
    """Two studies solved side by side, each in a program of its own, get the numbers they get alone, to the last digit."""
    cells = int(os.environ.get("COOLING_CELLS", 15000))
    kept = cooling_core.GRIDS
    cooling_core.GRIDS = tuple((key, words, cells) for key, words, _n in kept)
    try:
        studies = [boxed(True, False)[0], boxed(True, True, flow=3.0)[0]]
        jobs = [sim.Job(study) for study in studies]
        end, together = time.time() + 1200, False
        while "running" in [job.poll() for job in jobs] and time.time() < end:
            together = together or all(job.stage == "air" and job.share > 0.0 for job in jobs)
            time.sleep(0.02)
        expect("both done", [job.state for job in jobs] == ["done", "done"], str([(job.state, job.message) for job in jobs]))
        expect("both were at it at the same time", together)
        side = [cooling.cooling_of(study) for study in studies]
        for study, done in zip(studies, side):
            alone = sim.solve(study, timeout=1200)["cooling"]
            print("cooling    side by side %.4f, alone %.4f" % (chip(done)["highest"], chip(alone)["highest"]), flush=True)
            expect("the same alone", [p["highest"] for p in done["parts"]] == [p["highest"] for p in alone["parts"]],
                   "%s %s" % (done["parts"], alone["parts"]))
    finally:
        cooling_core.GRIDS = kept


@case
def hairline():
    """A sink drawn 0.08 mm above the chip: no grid has that air, so what it holds back is counted, and it is told. It fits in
    with a sink that touches and with one 0.12 mm off, which the grid has."""
    hot = {}
    for gap in (0.0, 0.08, 0.12):
        study, parts = boxed(True, False)
        sim.update_item(sim.items(study, "load")[0], opts={"power": 5.0, "limit": 200.0})
        doc = study.Document
        box = parts["chip"].Shape.BoundBox
        sink = make_body(doc, Part.makeBox(30, 30, 10, V(box.Center.x - 15, box.Center.y - 15, box.ZMax + gap)), "Sink")
        designs.set_material(sink, "aluminium_6061")
        doc.recompute()
        done = solve(study, 40000)
        _state, short, rows, said = judged(study)
        hot[gap] = chip(done)["highest"]
        print("cooling    gap %.2f mm: chip %.1f, %s" % (gap, hot[gap], rows["Chip"]), flush=True)
        expect("the chip is judged", not rows["Chip"].startswith("Not judged"), str(rows))
        expect("the gap is told", ("(about 0.08 mm) are drawn with a little air" in said) == (gap == 0.08), said)
    # (over 225 mm2 the air holds back 1 K for every 0.1 mm and 0.6 W)
    expect("between the two", hot[0.0] + 1.0 < hot[0.08] < hot[0.12], str(hot))
    expect("near what it must be", abs(hot[0.08] - (hot[0.0] + (hot[0.12] - hot[0.0]) * 0.08 / 0.12)) < 0.35 * (hot[0.12] - hot[0.0]), str(hot))


def same(what, one, other, room=25.0, share=0.06):
    """Two temperatures that must be alike, but for this share of their rise."""
    expect(what, abs(one - other) <= share * (max(one, other) - room), "%.1f and %.1f" % (one, other))


@case
def through_a_part():
    """Chip, spreader, 0.09 mm of air, sink: no grid has that gap, and the chip gets as hot as it does with 0.11 mm, which the
    grid has. Heat passed there as if they touched once: the chip was 130 K cooler."""
    hot = {}
    for gap in (0.09, 0.11):
        study, _parts = stacked(gap=gap, power=5.0, limit=180.0)
        done = solve(study, 40000)
        _state, short, rows, said = judged(study)
        hot[gap] = chip(done)["highest"]
        print("cooling    gap %.2f mm: chip %.1f, %s; %s" % (gap, hot[gap], short, rows), flush=True)
        expect("the part that stands alone keeps its verdict", rows["Alone"] == "Stays cool enough", str(rows))
        expect("too hot", rows["Chip"].startswith("Too hot"), str(rows))
    same("the grid's gap and the counted one", hot[0.09], hot[0.11])
    # a sleeve of plastic between the chip (radius 3 mm, 20 mm high, 1 W) and the sink. By hand, ln(outside / inside) / (2 pi k length)
    # with 0.158 W/(m K): 1.00 K from the chip to the sink for 0.0601 mm, 14.5 K for 1 mm (a little less really: some heat leaves by the
    # chip's bare ends). 40000 cells have no cell for the thin one and count it as drawn; 12000 make it one cell thick, which holds back
    # far more: too warm, and said to be a guess
    for sleeve, cells, wanted in ((0.0601, 12000, "Not judged: a part in the heat's way"), (0.0601, 40000, "Not judged: use a finer grid"),
                                  (1.0, 40000, "Stays cool enough")):
        by_hand = math.log((3.0 + sleeve) / 3.0) / (2.0 * math.pi * 0.158 * 0.020)
        study, _parts = stacked(sleeve=sleeve, power=1.0, limit=180.0)
        done = solve(study, cells, always=True)
        _state, short, rows, said = judged(study)
        hot[sleeve, cells] = chip(done)["highest"]
        found = hot[sleeve, cells] - next(p["highest"] for p in done["parts"] if p["name"] == "Sink")
        what = "a sleeve of %g mm, %d cells" % (sleeve, cells)
        print("cooling    %s: chip %.1f, %.2f K over the sink (by hand %.2f), %s; %s" % (what, hot[sleeve, cells], found, by_hand, short, rows), flush=True)
        expect(what, rows["Chip"].startswith(wanted), str(rows))
        if cells == 12000:
            expect("%s: too warm, not too cool" % what, found > by_hand, "%.2f, by hand %.2f" % (found, by_hand))
        else:
            near("%s: what it holds back" % what, found, by_hand, 0.1 * by_hand)
    expect("the thinner sleeve holds back less", hot[0.0601, 40000] < hot[1.0, 40000], str(hot))


@case
def across_the_air():
    """The same gap behind 0.15 mm of air, and behind a plastic pad with a small boss: the third review's green that was none."""
    from Fission180Tests.headless import cooling_setup_check as setup

    for what, rows_of, gaps in (("behind thin air", setup.bossed, (0.09, 0.11)),
                                ("behind a pad, boss 3.5", lambda gap: setup.padded(3.5, gap), (0.09, 0.11, 0.3))):
        warm = {}
        for gap in gaps:
            study, _parts = setup.pile(rows_of(gap), power=5.0, limit=190.0)
            done = solve(study, 12000)
            part = chip(done)
            warm[gap] = part["highest"]
            print("cooling    %s, gap %g mm: chip %.1f, %s" % (what, gap, part["highest"], cooling_core.judged_words(done, part)), flush=True)
            expect("%s: too hot" % what, cooling_core.judged_words(done, part).startswith("Too hot"), str(warm))
            expect("%s: no reason not to judge" % what, part["why"] is None, str(part["why"]))
        same(what, warm[0.09], warm[0.11])
        expect("%s: the wider the gap the warmer" % what, sorted(warm.values()) == [warm[gap] for gap in gaps], str(warm))


@case
def board_on_posts():
    """A board with holes for screws on four posts: empty holes, pins with play and screws change the chip by next to nothing, and it is
    judged like the board without them."""
    from Fission180Tests.headless import cooling_setup_check as setup

    hot = {}
    for what, kind in (("no posts", None), ("empty holes", {}), ("pins", {"pins": 0.2}), ("screws", {"screws": 0.2})):
        doc, parts = setup.new(vents=True, fan=True)
        if kind is not None:
            setup.posts(doc, parts, **kind)
        study = setup.study_of(doc, parts, power=1.0, limit=120.0)
        fan = designs.face_of(parts["case"], lambda f: "Cylinder" in type(f.Surface).__name__ and abs(f.Surface.Radius - 12) < 0.01)
        sim.add_item(study, "load", "fan", [(parts["case"], fan)], {"flow": 5.0})
        done = solve(study, 40000)
        hot[what] = chip(done)["highest"]
        words = cooling_core.judged_words(done, chip(done))
        print("cooling    %s: chip %.1f, %s" % (what, hot[what], words), flush=True)
        expect("%s: green" % what, words == "Stays cool enough", words)
        same(what, hot[what], hot["no posts"], share=0.03)


@case
def stands_apart():
    """A battery that stands apart in a closed case with a heater, whose way out is a gap that no grid has: it gets as warm as with a
    wider gap that lets the same through (0.09 mm over 36 mm2, 0.3 mm over 120). It was 20 K too cool, and green, once."""
    from Fission180Tests.headless import cooling_setup_check as setup

    hot = {}
    for gap, boss in ((0.09, 6.0), (0.3, 10.95)):
        study, parts = setup.pile(setup.boxed_heater(gap, boss), power=14.0, limit=300.0)
        sim.add_item(study, "load", "temperature_limit", [(parts["Battery"], "")], {"limit": 70.0})
        done = solve(study, 20000)
        (battery,) = [part for part in done["parts"] if part["label"] == "Battery"]
        hot[gap] = battery["highest"]
        words = cooling_core.judged_words(done, battery)
        print("cooling    gap %g mm: battery %.1f, heater %.1f, %s" % (gap, hot[gap], chip(done)["highest"], words), flush=True)
        expect("no green", words != "Stays cool enough", words)
    same("the battery", hot[0.09], hot[0.3])


@case
def fans_slots():
    """The three slots a fan with a fixed flow blows out by have one cell across on this grid, two on a study's. That is no
    longer charged as air too much, and what is left of the doubt is wider than what six cells change. Without a fan, or with
    a data sheet, the slots are charged as before."""
    from fission180 import air_grid_core as ag
    from fission180 import air_heat_core as ah

    np = cooling._np()

    def look(study, done):
        case, result = cooling.plan(study).case, cooling.air_result(study)
        label, openings, _notes = ag.rasterize(case, result.grid)
        (cells, _vents, split), _runs = cooling._given_flow(case, result.grid, result.solid, openings, result.velocity)
        middle = result.grid.centers()[0]
        in_wall = cells[(middle > 118) & (middle < 120)].any()
        left, _split, _wide = cooling._gap_notes(result, case, openings)
        print("cooling    slots given %s, split %.3f, gap doubt %.3f of %.3f, chip %.2f, unsure %.2f, warmer %.2f" % (
            in_wall, split, cooling_core.grid_doubt(left), cooling_core.grid_doubt(result.notes), chip(done)["highest"],
            chip(done)["unsure"], chip(done)["warmer"]), flush=True)
        return case, result, in_wall

    study, _parts = boxed(True, True, flow=3.0)
    done = solve(study, 40000)
    case, result, in_wall = look(study, done)
    expect("the fan's slots are left out", in_wall)
    x, y, z = (np.array(e, float) for e in result.grid.edges)
    z = [v for v in z if not (20.01 < v < 23.99 or 28.01 < v < 31.99)] + [a + 4.0 * k / 6 for a in (20.0, 28.0) for k in range(1, 6)]
    z = [v for v in z if not 12.01 < v < 15.99 or abs(v - 13.6) < 0.01] + [12.6, 13.1, 14.2, 14.8, 15.4]
    fine = ah.solve(case, ag.Options(edges=(x, y, np.array(sorted(z)))))
    there = [s for s in fine.solids if s.name == "Chip"][0].highest
    change = there - chip(done)["highest"]
    print("cooling    six cells across every slot: chip %.2f, %+.2f" % (there, change), flush=True)
    expect("the change is inside the doubt that is left", abs(change) <= chip(done)["unsure"] + chip(done)["warmer"], str(change))
    expect("and inside the grid's own", abs(change) <= chip(done)["unsure"], str(change))
    study, _parts = boxed(True, False)
    expect("without a fan nothing is", not look(study, solve(study, 40000))[2])
    study, _parts = boxed(True, True, flow=3.0)
    (fan,) = [i for i in sim.items(study, "load") if sim.item_data(i)["kind"] == "fan"]
    sim.update_item(fan, opts={"given": "curve", "free_flow": 4.0, "stall": 10.0})
    expect("with a data sheet nothing is", not look(study, solve(study, 40000))[2])


@case
def guard():
    """A fan with a guard on its own hole: the guard brakes the fan that has a curve, both move the same air, and a fan
    with a fixed flow must press harder."""
    found = {}
    for given in ("curve", "flow"):
        for guarded in (False, True):
            study, parts = boxed(True, True, flow=3.0)
            (fan,) = [i for i in sim.items(study, "load") if sim.item_data(i)["kind"] == "fan"]
            if given == "curve":
                sim.update_item(fan, opts={"given": "curve", "free_flow": 4.0, "stall": 10.0})
            if guarded:
                sim.add_item(study, "load", "vent", [(parts["case"], designs.round_hole(parts["case"]))], {"free": 25.0, "hole": 3.0})
            done = solve(study, 40000)
            found[given, guarded] = row, _vents, hot = done["fans"][0], done["vents"], chip(done)["highest"]
            print("cooling    %s, guard %s: %.3f m³/h, %.2f Pa, chip %.1f" % (given, guarded, row["flow"] * 3600, row["pressure"], hot),
                  flush=True)
    free, braked = found["curve", False], found["curve", True]
    expect("the guard brakes the fan", braked[0]["flow"] < 0.97 * free[0]["flow"], str((free[0], braked[0])))
    expect("less air, a warmer chip", braked[2] > free[2], "%.1f %.1f" % (braked[2], free[2]))
    (vent,) = braked[1]
    near("both move the same air", abs(vent["flow_in"] - vent["flow_out"]), braked[0]["flow"], 0.01 * braked[0]["flow"])
    free, braked = found["flow", False], found["flow", True]
    near("a fixed flow stays", braked[0]["flow"], 3.0 / 3600.0, 1e-3 * 3.0 / 3600.0)
    expect("but the fan must press harder", braked[0]["pressure"] > free[0]["pressure"] + 0.1, str((braked[0], free[0])))


@case
def screw_holes():
    """A Vent on a lid whose only holes are four for screws cools as little as those holes do without it."""
    study, parts = boxed(False, False)
    doc, lid = study.Document, parts["lid"].Shape
    for x in (6, 114):
        for y in (6, 74):
            lid = lid.cut(Part.makeCylinder(1.6, 4, V(x, y, 37)))
    doc.removeObject(parts["lid"].Name)
    lid = make_body(doc, lid.removeSplitter(), "Lid")
    designs.set_material(lid, "abs")
    doc.recompute()
    without = chip(solve(study, 40000))["highest"]
    sim.add_item(study, "load", "vent", [(lid, designs.face_of(lid, lambda f: f.CenterOfMass.z > 39.9))])
    warm = chip(solve(study, 40000))["highest"]
    print("cooling    screw holes: chip %.1f without the Vent, %.1f with it" % (without, warm), flush=True)
    expect("no cooler than those holes make it", warm > without - 0.03 * (without - 25.0), "%.1f, %.1f" % (without, warm))


def shine_by_hand(faces, emissivity=None):
    """W that bare steel faces [(m2, K over the room)] radiate to the room at 25 °C."""
    if emissivity is None:
        emissivity = cooling_core.emissivity_of("Steel-Generic", 50.0)
    return sum(emissivity * 5.67e-8 * area * ((298.15 + warmer) ** 4 - 298.15**4) for area, warmer in faces)


def warmer_by_hand(power, area):
    """K over the room of a bare steel block that gives `power` W to still air and as radiation."""
    low, high = 0.0, 500.0
    for _ in range(60):
        warmer = (low + high) / 2.0
        gives = area * warmer * still_air(warmer, area) + shine_by_hand([(area, warmer)])
        low, high = (warmer, high) if gives < power else (low, warmer)
    return low


GRILLES = ((V(-1, 60, 10), (3, 80, 25)), (V(200, 60, 98), (80, 80, 3)))  # corner and size of the holes in the big case


def steel(size, board, at, holes=(), free=40.0, shine=None, chip=0.0, spread=10.0):
    """A study of a 1 mm steel case with its board (size, corner), holes (as GRILLES) with a grille each, W in the chip and
    over the board. shine: the emissivity of (the board, the chip) by a Surface each; None: left alone."""
    doc = App.newDocument("Big")
    parts = designs.boxed(doc, size=size, wall=1.0)
    shapes = {"board": Part.makeBox(*board, V(*at)), "case": parts["case"].Shape, "lid": parts["lid"].Shape}
    for key, (corner, wide) in zip(("case", "lid"), holes):
        shapes[key] = shapes[key].cut(Part.makeBox(*wide, corner)).removeSplitter()
    for key, shape in shapes.items():
        shape = shape.copy()
        doc.removeObject(parts[key].Name)
        parts[key] = make_body(doc, shape, key.title())
        designs.set_material(parts[key], "fibreglass" if key == "board" else "steel")
    doc.recompute()
    study = sim.create_study(doc, cooling_core.KIND)
    if chip:
        sim.add_item(study, "load", "part_heat", [(parts["chip"], "")], {"power": chip})
    sim.add_item(study, "load", "part_heat", [(parts["board"], "")], {"power": spread})  # (its many small parts together)
    sim.add_item(study, "load", "circuit_board", [(parts["board"], "")])
    for key, (corner, wide) in zip(("case", "lid"), holes):
        body, middle = parts[key], corner + V(*wide) / 2.0
        sides = []
        for n, face in enumerate(body.Shape.Faces, 1):  # the hole's own four sides: 1 mm deep and round its middle
            box = face.BoundBox
            deep = min(range(3), key=lambda i: wide[i])
            spans = (box.XLength, box.YLength, box.ZLength)
            if abs(spans[deep] - 1.0) < 0.01 and (box.Center - middle).Length < 0.51 * max(wide) + 1.0:
                sides.append("Face%d" % n)
        expect("the hole's sides", len(sides) == 4, "%s %s" % (key, sides))
        sim.add_item(study, "load", "vent", [(body, f) for f in sides], {"free": free, "hole": 2.0})
    for key, value in zip(("board", "chip"), shine or ()):
        if value is not None:
            sim.add_item(study, "load", "surface_finish", [(parts[key], "")], {"emissivity": value})
    doc.recompute()
    return study


BIG = ((300.0, 200.0, 100.0), (200.0, 130.0, 1.6), (50.0, 35.0, 10.0))


@case
def big():
    """A 300 x 200 x 100 case of 1 mm steel with a grille low in one end and one in the lid: thin walls in a big space
    are still walls, the room gets the heat through them and the grilles, and the air inside stays warmer than they are."""
    import numpy as np

    size = BIG[0]
    study = steel(*BIG, holes=GRILLES, chip=2.0, spread=8.0)
    done = DONE["big"] = solve(study, 60000)
    balanced(done, 10.0)
    result = cooling.air_result(study)
    made = cooling.plan(study)
    volume = np.einsum("i,j,k->ijk", *(np.diff(e) for e in result.grid.edges))
    for part in made.parts:
        there = float(volume[result.solid == part.index].sum())
        near("%s has its volume" % part.key, there / part.shape.Volume, 1.0, 0.1)
    wall, lid = done["vents"]
    come, leave = wall["flow_in"] - wall["flow_out"], lid["flow_out"] - lid["flow_in"]
    near("in by the wall, out by the lid", leave, come, 0.03 * abs(come))
    expect("air goes in below", come > 0, str(done["vents"]))
    (sides, side), (top, over) = outer_walls(result, size)
    inside = float(result.temperature_at(np.array([[60.0, 100.0, 90.0], [150.0, 40.0, 90.0], [150.0, 160.0, 90.0]])).mean()) - 25.0
    expect("the air inside is warmer than the walls", inside > max(side, over), "%.1f, walls %.1f and %.1f" % (inside, side, over))
    # by hand: what the air takes and does not carry out through the lid's grille, it takes from the sides and the lid (the
    # floor stands on a table), by the formula for a whole block. 15 %, how good the formula is, was settled before the first
    # solve; that only the heat to the AIR is compared was chosen after a result was seen: the first sum by hand took in the
    # radiation too and left out what shines out through the grilles (`shines` looks at that, `shut` has no such way out)
    carried = 1.184 * 1006.0 * lid["flow_out"] * (lid["temperature"] - 25.0)
    area = sides + top
    warmer = (sides * side + top * over) / area
    by_air, by_hand = done["balance"]["by_air"] - carried, area * warmer * still_air(warmer, area)
    print("cooling    big: sides %.1f K, lid %.1f K, air under it %.1f K over the room; the grille carries off %.2f W, the walls "
          "give the air %.2f W, by the formula %.2f W" % (side, over, inside, carried, by_air, by_hand), flush=True)
    expect("the walls give the air what the formula says", abs(by_air / by_hand - 1.0) < 0.15, "%.2f, by hand %.2f" % (by_air, by_hand))


def through_the_grilles(board, walls, free, shine=0.9):
    """W that shine out of the big case through its two grilles, by hand. board, walls: K over the room; free: the open share;
    shine: the board's emissivity.
    Hole by hole: its area x the open share x what comes to it. It sees the board's top with the share that adding up
    cos x cos / (pi r2) over both rectangles gives, and steel with the rest. Steel mirrors: what it sends on is what comes to
    a wall from everything in there, each by its area. The floor counts where the board does not cover it."""
    import numpy as np

    black = lambda warmer: 5.67e-8 * ((298.15 + warmer) ** 4 - 298.15**4)  # W/m2, less what the room sends
    size, (long, wide, thick), at = BIG
    bare = cooling_core.emissivity_of("Steel-Generic", 50.0)
    inner = [n - 2.0 for n in size]
    holes = [80.0 * 25.0, 80.0 * 80.0]  # mm2
    top = long * wide
    metal = 2 * inner[2] * (inner[0] + inner[1]) + 2 * inner[0] * inner[1] - top - sum(holes) * free
    steel_sends, board_sends = 0.0, 0.0
    for _ in range(200):
        comes = (top * board_sends + metal * steel_sends) / (top + metal + sum(holes) * free)
        steel_sends = bare * black(walls) + (1.0 - bare) * comes
        up = steel_sends * metal / (metal + sum(holes) * free)
        board_sends = shine * black(board) + (1.0 - shine) * up
    n = 40
    spots = lambda low, length: low + (np.arange(n) + 0.5) * length / n
    bx, by = (v.ravel() for v in np.meshgrid(spots(at[0], long), spots(at[1], wide)))
    bz = at[2] + thick
    out = 0.0
    for area, (hx, hy, hz), straight in (
        (holes[0], np.meshgrid([0.0], spots(60.0, 80.0), spots(10.0, 25.0)), 0),
        (holes[1], np.meshgrid(spots(200.0, 80.0), spots(60.0, 80.0), [size[2]]), 2),
    ):
        d = np.stack([bx[None] - hx.ravel()[:, None], by[None] - hy.ravel()[:, None], bz - np.repeat(hz.ravel()[:, None], n * n, 1)])
        r2 = (d**2).sum(axis=0)
        view = np.abs(d[straight]) * np.maximum(-d[2], 0.0) / (math.pi * r2 * r2)  # (only from above does it see the top)
        share = float(view.sum(axis=1).mean()) * top / (n * n)
        out += area * 1e-6 * free * (share * board_sends + (1.0 - share) * steel_sends)
        print("cooling    a hole of %.0f mm2 sees the board with %.0f %%" % (area, 100.0 * share), flush=True)
    return out


@case
def shines():
    """The big case once with a board that radiates nothing: the room gets what bare steel walls radiate, outside and, past the
    bars of the grilles, inside. And once with the board as it is: then the board shines out through the grilles as well."""
    for board in (0.0, None):
        study = steel(*BIG, holes=GRILLES, free=40.0, shine=(board, 0.0))
        done = solve(study, 15000)
        balanced(done, 10.0)
        faces = outer_walls(cooling.air_result(study), BIG[0])
        walls, whole = shine_by_hand(faces), done["balance"]["by_radiation"]
        warm = [p["mean"] for p in done["parts"] if p["label"] == "Board"][0] - 25.0
        warmer = sum(a * w for a, w in faces) / sum(a for a, _w in faces)
        if board == 0.0:
            # (the inner steel was missing from this sum at first. It came in before the case was solved with bars, but after a
            # solve without them: 0.909 W, the outside of the walls 0.636 W. The 15 % is older than that)
            inner = through_the_grilles(warm, warmer, 0.4, shine=0.0)
            print("cooling    shines: a board that does not radiate: %.3f W, by hand %.3f W outside + %.3f W past the bars"
                  % (whole, walls, inner), flush=True)
            expect("the walls radiate what bare steel does", abs(whole / (walls + inner) - 1.0) < 0.15,
                   "%.3f, by hand %.3f" % (whole, walls + inner))
            continue
        by_hand = through_the_grilles(warm, warmer, 0.4)
        print("cooling    shines: board %.1f K, walls %.1f K over the room; %.3f W, the walls %.3f W of it; through the grilles %.3f W, by "
              "hand %.3f W (without bars %.3f W)" % (warm, warmer, whole, walls, whole - walls, by_hand,
                                                     through_the_grilles(warm, warmer, 1.0)), flush=True)
        # (25 %: settled before it was solved with bars; without them a solve had shown about 1.5 W)
        expect("past the bars shines what the hand sum says", abs((whole - walls) / by_hand - 1.0) < 0.25,
               "%.3f, by hand %.3f" % (whole - walls, by_hand))


@case
def shut():
    """A bare steel case without any opening: all the heat has to leave through its sides and lid (the floor stands on a
    table), so the sum by hand is complete, and the size and the power were in no solve before the rule was written."""
    size = (240.0, 160.0, 80.0)
    study = steel(size, (150.0, 100.0, 1.6), (45.0, 30.0, 10.0), spread=6.0)
    done = solve(study, 60000)
    balanced(done, 6.0)
    faces = outer_walls(cooling.air_result(study), size)
    area = sum(a for a, _w in faces)
    warmer = sum(a * w for a, w in faces) / area
    by_hand = warmer_by_hand(6.0, area)
    print("cooling    shut: sides %.1f K, lid %.1f K, together %.2f K over the room, by hand %.2f K; to the air %.2f W, radiated %.2f W"
          % (faces[0][1], faces[1][1], warmer, by_hand, done["balance"]["by_air"], done["balance"]["by_radiation"]), flush=True)
    # (no hole, so all that is radiated leaves from the outside; seen before on a closed case of 300 mm: 1.533 W, by hand 1.531)
    near("it radiates what bare steel does", done["balance"]["by_radiation"] / shine_by_hand(faces), 1.0, 0.05)
    expect("its outside is as warm as the formula says", abs(warmer / by_hand - 1.0) < 0.15, "%.2f, by hand %.2f" % (warmer, by_hand))


@case
def few_cells():
    """A big closed steel case on far too few cells: it settles and its heat adds up, but the second grid says something else
    by more than the chip's way to its limit. It is not judged then, wherever the result is shown."""
    from fission180 import simulation_results
    from Fission180Tests.headless.ai_cam_sim_check import call, data

    doc = App.newDocument("Few")
    parts = designs.boxed(doc, size=(300.0, 200.0, 100.0), wall=1.0)
    doc.removeObject(parts["board"].Name)
    parts["board"] = make_body(doc, Part.makeBox(200, 130, 1.6, V(50, 35, 10)), "Board")
    for key, material in (("board", "fibreglass"), ("case", "steel"), ("lid", "steel")):
        designs.set_material(parts[key], material)
    doc.recompute()
    study = sim.create_study(doc, cooling_core.KIND)
    sim.add_item(study, "load", "part_heat", [(parts["board"], "")], {"power": 10.0})
    sim.add_item(study, "load", "circuit_board", [(parts["board"], "")])
    sim.add_item(study, "load", "temperature_limit", [(parts["chip"], "")], {"limit": 88.0})
    doc.recompute()
    done = solve(study, 3000, always=True)
    balanced(done, 10.0)
    found = chip(done)
    expect("the doubt is more than the way to the limit", found["unsure"] > abs(found["limit"] - cooling_core.peak(found)), str(found))
    wanted = "Not judged: use a finer grid"
    expect("in the table", dict((c[0], c[4]) for _s, c in cooling_core.table_rows(done)["parts"])["Chip"] == wanted)
    for where, (state, first) in (("on the model", simulation_results.short_verdict(study, None, None)[:2]),
                                  ("in the report", simulation_results.report_data(study)["verdict"][:2])):
        expect("%s: amber, and why" % where, state == "meets" and "judged" in first.lower(), "%s %s" % (state, first))
    told = [p for p in data(call("study_results"))["cooling"]["parts"] if p["body"] == "Chip"][0]
    expect("in the AI tools' answer", told["judged"] == wanted, str(told))


# -- a published benchmark, as a design ------------------------------------------------------------------
GAP, HIGH, WIDE = 8.0, 80.0, 120.0  # mm


def channel_by_hand(warmer, gap=GAP, high=HIGH):
    """W/(m2 K) of each of two upright plates at one temperature, `warmer` K over the room at 25 °C,
    with air rising between them: A. Bar-Cohen, W. M. Rohsenow, "Thermally Optimum Spacing of
    Vertical, Natural Convection Cooled, Parallel Plates", J. Heat Transfer 106 (1984), the composite
    relation for symmetric isothermal plates Nu = (576 / El^2 + 2.873 / El^0.5)^-0.5."""
    t = 273.15 + 25.0 + warmer / 2.0
    k = 0.0241 * (t / 273.0) ** 1.5 * (273.0 + 194.0) / (t + 194.0)
    mu = 1.716e-5 * (t / 273.0) ** 1.5 * (273.0 + 111.0) / (t + 111.0)
    rho = 101325.0 / (287.05 * t)
    b, length = gap * 1e-3, high * 1e-3
    el = 9.80665 * (1.0 / t) * warmer * b**4 * rho**2 * 1006.0 / (mu * k * length)
    return (576.0 / el**2 + 2.873 / math.sqrt(el)) ** -0.5 * k / b, el


@case
def plates():
    """Two heated aluminium plates let into the sides of a plastic chimney, 8 mm apart and 80 mm
    high: the heat they give the air against the published correlation."""
    doc = App.newDocument("Plates")
    back = 15.0
    block = Part.makeBox(GAP + 2 * back, WIDE + 2 * back, HIGH, V(-back, -back, 0))
    block = block.cut(Part.makeBox(GAP + 4.0, WIDE, HIGH, V(-2.0, 0, 0)))
    foam = make_body(doc, block, "Chimney")
    left = make_body(doc, Part.makeBox(2.0, WIDE, HIGH, V(-2.0, 0, 0)), "Left")
    right = make_body(doc, Part.makeBox(2.0, WIDE, HIGH, V(GAP, 0, 0)), "Right")
    doc.recompute()
    study = sim.create_study(doc, cooling_core.KIND)
    designs.set_material(foam, "abs")
    for plate in (left, right):
        designs.set_material(plate, "aluminium_6061")
    sim.add_item(study, "load", "part_heat", [(left, ""), (right, "")], {"power": 3.0})
    cooling.set_settings(study, {"stands": "free", "radiation": False})
    done = DONE["plates"] = solve(study, 60000)
    balanced(done, 6.0)
    rows = [p for p in done["parts"] if p["label"] in ("Left", "Right")]
    near("both alike", rows[0]["mean"], rows[1]["mean"], 0.5)
    warmer = sum(p["mean"] for p in rows) / 2.0 - 25.0
    found = sum(p["to_air"] for p in rows) / 2.0 / (WIDE * HIGH * 1e-6) / warmer
    published, el = channel_by_hand(warmer)
    print("cooling    plates %.1f K warmer: %.2f W/(m2 K), published %.2f (El %.0f), %+.0f %%"
          % (warmer, found, published, el, 100.0 * (found / published - 1.0)), flush=True)
    expect("within 15 % of the published value", abs(found / published - 1.0) < 0.15,
           "%.2f, published %.2f" % (found, published))


@case
def by_ai():
    """The fan's study once more with nothing but the AI tools, from an empty design to the answer."""
    from fission180.ai.catalog import cooling_tools
    from Fission180Tests.headless.ai_cam_sim_check import call, data

    expect("the tools offer the study", cooling_tools.READY)
    designs.by_ai(call)
    expect("nothing in the way", data(call("precheck_study"))["verdict"] != "cannot solve")
    kept = cooling_core.GRIDS
    cooling_core.GRIDS = tuple((key, words, int(os.environ.get("COOLING_CELLS", 40000))) for key, words, _n in kept)
    try:
        call("solve_study")
    finally:
        cooling_core.GRIDS = kept
    found = data(call("study_results"))
    rows = {p["body"]: p for p in found["cooling"]["parts"]}
    print("cooling    by AI: %s" % rows, flush=True)
    expect("it settled", found["settled"], str(found["cooling"]))
    expect("warmer than the room, judged against its limit",
           25.0 < rows["Chip"]["hottest_c"] and rows["Chip"]["limit_c"] == 85, str(rows["Chip"]))
    if "fan" in DONE:  # (the same chip and fan in a slightly smaller case)
        near("much as the case drawn by hand", rows["Chip"]["hottest_c"], chip(DONE["fan"])["highest"], 12.0)


def main():
    designs.switch_on()
    only = os.environ.get("COOLING_ONLY", "").split()
    done = 0
    for function in CASES:
        if only and function.__name__ not in only:
            continue
        before = len(BAD)
        try:
            function()
            if len(BAD) == before:
                done += 1
                print("cooling ok %s" % function.__name__, flush=True)
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\ncooling done %d" % done, flush=True)
    if BAD:
        sys.exit(1)
