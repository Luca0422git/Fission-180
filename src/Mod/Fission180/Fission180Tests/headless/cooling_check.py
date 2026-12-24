# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling from a design to its numbers with the real solver, in real FreeCAD without a
window: a chip on a board in a box (closed, with vents, with a fan), heated upright plates against
the published channel correlation, and a whole study made, solved and read with the AI tools.

    COOLING_ONLY="closed fan" freecadcmd -c "from Fission180Tests.headless import cooling_check; cooling_check.main()"

runs only those cases, COOLING_CELLS=15000 on another grid. The grids are small (a test, not a study): what is asked of the numbers says so."""

import math
import os
import time
import traceback

import FreeCAD as App
import Part

from fission180 import cooling, cooling_core
from fission180 import simulation as sim
from Fission180Tests.headless import cooling_designs as designs
from Fission180Tests.headless.cooling_setup_check import bad, expect, near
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
        ", ".join("%s %.1f" % (p["label"], p["highest"]) for p in done["parts"])), flush=True)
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
def big():
    """A 300 x 200 x 100 case of 1 mm steel with a grille low in one end and one in the lid: thin walls in a big space
    are still walls, the room gets the heat through them and the grilles, and the air inside stays warmer than they are."""
    import numpy as np

    size = (300.0, 200.0, 100.0)
    doc = App.newDocument("Big")
    parts = designs.boxed(doc, size=size, wall=1.0)
    holes = {"case": Part.makeBox(3, 80, 25, V(-1, 60, 10)), "lid": Part.makeBox(80, 80, 3, V(200, 60, 98))}
    shapes = {key: parts[key].Shape.cut(hole).removeSplitter() for key, hole in holes.items()}
    shapes["board"] = Part.makeBox(200, 130, 1.6, V(50, 35, 10))
    for key, shape in shapes.items():
        doc.removeObject(parts[key].Name)
        parts[key] = make_body(doc, shape, key.title())
        designs.set_material(parts[key], "fibreglass" if key == "board" else "steel")
    doc.recompute()
    study = sim.create_study(doc, cooling_core.KIND)
    sim.add_item(study, "load", "part_heat", [(parts["chip"], "")], {"power": 2.0})
    sim.add_item(study, "load", "part_heat", [(parts["board"], "")], {"power": 8.0})  # (its many small parts together)
    sim.add_item(study, "load", "circuit_board", [(parts["board"], "")])
    low = [f for f in ("Face%d" % n for n in range(1, len(parts["case"].Shape.Faces) + 1))
           if (lambda b: b.XMax < 1.01 and b.XLength > 0.9 and b.YMin > 59 and b.YMax < 141)(parts["case"].Shape.getElement(f).BoundBox)]
    top = [f for f in ("Face%d" % n for n in range(1, len(parts["lid"].Shape.Faces) + 1))
           if (lambda b: b.ZLength > 0.9 and b.XMin > 199 and b.XMax < 281 and b.YMin > 59 and b.YMax < 141)(parts["lid"].Shape.getElement(f).BoundBox)]
    expect("the holes' sides", (len(low), len(top)) == (4, 4), "%s %s" % (low, top))
    for body, faces in ((parts["case"], low), (parts["lid"], top)):
        sim.add_item(study, "load", "vent", [(body, f) for f in faces], {"free": 40.0, "hole": 2.0})
    doc.recompute()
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
    # by hand: what does not leave with the air through the lid's grille goes through the sides and the lid (the floor
    # stands on a table), to still air by the formula for a whole block and as radiation from bare steel
    carried = 1.184 * 1006.0 * lid["flow_out"] * (lid["temperature"] - 25.0)
    area = sides + top
    warmer = (sides * side + top * over) / area
    shine = cooling_core.emissivity_of("Steel-Generic", 50.0) * 4.0 * 5.67e-8 * (298.15 + warmer / 2.0) ** 3
    by_hand = area * warmer * (still_air(warmer, area) + shine)
    print("cooling    big: sides %.1f K, lid %.1f K, air under it %.1f K over the room; the grille carries off %.2f W, the walls "
          "give %.2f W, by the formula %.2f W" % (side, over, inside, carried, 10.0 - carried, by_hand), flush=True)
    # (15 %: how good the formula is, settled before the case was first solved this way)
    expect("the walls give what the formula says", abs((10.0 - carried) / by_hand - 1.0) < 0.15,
           "%.2f, by hand %.2f" % (10.0 - carried, by_hand))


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
        try:
            function()
            done += 1
            print("cooling ok %s" % function.__name__, flush=True)
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\ncooling done %d" % done, flush=True)
