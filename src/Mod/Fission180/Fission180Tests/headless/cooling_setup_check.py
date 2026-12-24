# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling around its solver, in real FreeCAD without a window: the openings found from
clicks, the design as the solver's case, the pre-check's sentences, the job with a quick stand-in for
the solver (cooling_stub.py), the results kept, saved, reopened, cloned, undone, out of date.
Run by unit/test_cooling_freecad.py. Prints "setup BAD <what>" for what is wrong and "setup done <n>"."""

import math
import os
import sys
import tempfile
import time
import traceback
import types

import FreeCAD as App
import Part

from fission180 import cooling, cooling_core
from fission180 import simulation as sim
from fission180 import simulation_results
from Fission180Tests.headless import cooling_designs as designs
from Fission180Tests.headless import cooling_stub

CASES = []
V = App.Vector


def case(function):
    CASES.append(function)
    return function


BAD = []


def bad(text):
    BAD.append(text)
    print("\nsetup BAD %s" % text, flush=True)


def expect(what, ok, more=""):
    if not ok:
        bad("%s %s" % (what, more))


def near(what, found, wanted, tolerance=1e-6):
    expect(what, abs(found - wanted) <= tolerance, "is %r, not %r" % (found, wanted))


def study_of(doc, parts, power=5.0, limit=85.0):
    study = sim.create_study(doc, "electronics_cooling")
    sim.add_item(study, "load", "part_heat", [(parts["chip"], "")], {"power": power, "limited": True, "limit": limit})
    return study


def new(**kind):
    doc = App.newDocument("Cooling")
    doc.UndoMode = 1
    return doc, designs.boxed(doc, **kind)


def errors(study):
    return [t for level, t in sim.precheck(study) if level == "error"]


@case
def openings():
    """What a click on a hole, a face or a body means."""
    doc, parts = new(vents=True, fan=True)
    shell = parts["case"]
    hole = designs.round_hole(shell)
    (one,) = cooling.openings_at([(shell, hole)])
    expect("round hole", one.round)
    near("its radius", one.half[0], 12.0, 1e-6)
    near("its depth", abs(one.depth[1] - one.depth[0]), 2.0, 1e-6)
    near("its middle", one.middle.y, 40.0, 1e-6)
    inside = [
        "Face%d" % n
        for n, f in enumerate(shell.Shape.Faces, 1)
        if abs(f.BoundBox.XLength - 2.0) < 1e-6 and f.BoundBox.XMin > 100 and abs(f.BoundBox.YLength - 40) < 1e-6
    ]
    expect("the slots' long sides", len(inside) == 6, str(inside))
    slots = cooling.openings_at([(shell, f) for f in inside])
    expect("two sides of one slot are one opening", len(slots) == 3, str(len(slots)))
    near("a slot's area", slots[0].area, 160.0, 1e-6)
    end = designs.face_of(shell, lambda f: abs(f.CenterOfMass.x - 120.0) < 1e-6)
    (field,) = cooling.openings_at([(shell, end)])
    near("a grille's field", field.area, 40.0 * 20.0, 1e-6)
    near("as deep as its wall", abs(field.depth[1] - field.depth[0]), 2.0, 1e-3)
    near("its holes", field.holes, 3 * 160.0, 1e-6)
    inner = designs.face_of(shell, lambda f: abs(f.CenterOfMass.x - 118.0) < 1e-6)
    (field,) = cooling.openings_at([(shell, inner)])
    near("the grille from inside, not the open top", field.area, 40.0 * 20.0, 1e-6)
    near("its holes' width, from the drawing", field.hole, 4 * 160.0 / 88.0, 1e-6)
    near("drawn open", cooling.drawn_share([(shell, inner)]), 60.0, 1e-6)
    (body,) = cooling.openings_at([(parts["chip"], "")])
    near("a drawn fan's area", body.area, 15.0 * 15.0 * 3.14159265 / 4, 1e-3)
    top = designs.face_of(parts["lid"], lambda f: f.CenterOfMass.z > 39.999)
    (flat,) = cooling.openings_at([(parts["lid"], top)])
    # (its rim lies on the case's walls: cut away there, air would slip in under the grille)
    near("a lid without a hole: what is over the inside of the case", flat.area, 116.0 * 76.0, 1.0)
    near("through the lid", abs(flat.depth[1] - flat.depth[0]), 2.0, 1e-3)
    plain = Part.makeBox(120, 80, 38).cut(Part.makeBox(116, 76, 40, App.Vector(2, 2, 2)))
    shell = designs.make_body(doc, plain, "Plain")
    end = designs.face_of(shell, lambda f: abs(f.CenterOfMass.x) < 1e-6)
    (flat,) = cooling.openings_at([(shell, end)])
    near("a wall without a hole: not the side walls and the floor behind its edges", flat.area, 76.0 * 36.0, 1.0)
    near("its middle", flat.middle.z, 20.0, 0.01)


@case
def grille_not_drawn():
    """A Vent on a plain wall and one on the lid: only the wall goes, not a rib behind it, and no air gets in beside
    them."""
    import numpy as np

    doc, parts = new()
    ribbed = parts["case"].Shape.fuse(Part.makeBox(16, 3, 36, V(2, 60, 2))).removeSplitter()
    doc.removeObject(parts["case"].Name)
    parts["case"] = designs.make_body(doc, ribbed, "Case")
    designs.set_material(parts["case"], "abs")
    doc.recompute()
    study = study_of(doc, parts)
    low = designs.face_of(parts["case"], lambda f: abs(f.CenterOfMass.x) < 1e-6)
    top = designs.face_of(parts["lid"], lambda f: f.CenterOfMass.z > 39.999)
    for body, face in ((parts["case"], low), (parts["lid"], top)):
        sim.add_item(study, "load", "vent", [(body, face)], {"free": 40.0, "hole": 2.0})
    made = cooling.plan(study)
    ag = cooling._grid()
    names = [s.name for s in made.case.solids]
    # (the walls at the vents' edges, near them and far behind)
    whole = {"Case": [(1, 1, 20), (60, 1, 20), (60, 79, 20), (1, 40, 1), (60, 40, 1), (119, 40, 20),
                      (4, 61.5, 20), (17, 61.5, 20)],
             "Lid": [(60, 1, 39), (60, 79, 39), (1, 40, 39), (119, 40, 39)]}
    for key in ("fast", "normal"):
        grid = ag.make_grid(made.case, ag.Options(cells=cooling_core.cells_of(key)))
        label, openings, _notes = ag.rasterize(made.case, grid)

        def at(field, point):
            return field[tuple(int(v) for v in np.ravel(grid.find(np.array([point], float))))]

        for body, points in whole.items():
            for point in points:
                expect("%s grid, still there: %s at %s" % (key, body, point), at(label, point) == names.index(body))
        expect("%s grid, the grilles are open" % key, at(label, (1, 40, 20)) < 0 and at(label, (60, 40, 39)) < 0)
        # with both vents stopped up no air gets from the inside to the room
        region = cooling.regions(label < 0, openings)
        inside, room = at(region, (20, 40, 30)), at(region, (-50, 40, 100))
        expect("%s grid, no way past the grilles" % key, inside >= 0 and inside != room, "%s %s" % (inside, room))


@case
def lost_on_the_grid():
    """What is drawn and not there on the grid is said, and nothing is solved with a wall missing. The grids are made
    by hand and the solver's own care for thin walls is switched off: the pre-check does not lean on it."""
    ag = cooling._grid()
    kept = ag.rasterize, ag._lost_walls
    ag.rasterize = lambda case, grid, openings=True, thin=True: kept[0](case, grid, openings, thin=False)
    ag._lost_walls = lambda *_of: []
    try:
        _lost_on_the_grid(ag)
    finally:
        ag.rasterize, ag._lost_walls = kept


def _lost_on_the_grid(ag):
    import numpy as np

    def lost(made, *edges):
        grid = ag.Grid(*[np.asarray(e, float) for e in edges])
        label, openings, _notes = ag.rasterize(made.case, grid)
        return cooling._lost(made.case, grid, openings, label)

    def around(made, *inner):
        return [np.unique(np.concatenate([np.linspace(made.case.lo[n], made.case.hi[n], 7), inner[n]])) for n in range(3)]

    def lines(low, high, wall=2.0, step=7.0):
        return np.concatenate([[low, low + wall, high - wall, high], np.arange(low + 5.0, high - 5.0, step)])

    # a closed box: right with its walls' own lines, open with one wall between the lines
    doc, parts = new()
    made = cooling.plan(study_of(doc, parts))
    x, y, z = lines(0, 120), lines(0, 80), np.concatenate([lines(0, 40), [10.0, 11.6, 13.6]])
    expect("every wall is there", lost(made, *around(made, x, y, z)) == [], str(lost(made, *around(made, x, y, z))))
    said = lost(made, *around(made, x[x != 118.0], y, z))
    expect("one wall is gone", len(said) == 1 and said[0][0] == "error" and "walls of Case" in said[0][1]
           and "open where it is drawn closed" in said[0][1], str(said))
    rough = np.arange(-5.0, 130.0, 10.0)
    said = lost(made, *around(made, rough, rough, rough))
    expect("all the walls are gone", said and said[0][0] == "error" and "Lid" in said[0][1], str(said))
    # the pre-check says it and the job does not start
    kept = ag.make_grid
    ag.make_grid = lambda case, options: ag.Grid(*around(made, x[x != 118.0], y, z))
    try:
        study = doc.getObject(sim.studies(doc)[0].Name)
        expect("the pre-check refuses", any("walls of Case" in text for text in errors(study)), str(errors(study)))
        try:
            sim.solve(study, timeout=60)
            bad("a study with a missing wall was solved")
        except Exception as exc:
            expect("the job says why", "walls of Case" in str(exc), str(exc))
    finally:
        ag.make_grid = kept
    App.closeDocument(doc.Name)

    # a fan's hole and slots are no missing wall; a missing wall beside them is still one
    doc, parts = new(vents=True, fan=True)
    study = study_of(doc, parts)
    sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))], {"flow": 3.0})
    made = cooling.plan(study)
    expect("holes are holes", lost(made, *around(made, x, y, z)) == [], str(lost(made, *around(made, x, y, z))))
    said = lost(made, *around(made, x, y[y != 78.0], z))
    expect("gone, though not closed as drawn", len(said) == 1 and "walls of Case" in said[0][1]
           and "open where it is drawn closed" not in said[0][1], str(said))
    App.closeDocument(doc.Name)

    # two blocks 0.4 mm apart: two bodies on one grid, one lump on the other; drawn touching: nothing to say
    for gap, line, wanted in ((0.4, True, False), (0.4, False, True), (0.0, False, False)):
        doc = App.newDocument("Gap")
        blocks = {"chip": designs.make_body(doc, Part.makeBox(30, 30, 10), "Chip"),
                  "sink": designs.make_body(doc, Part.makeBox(30, 30, 10, V(0, 0, 10 + gap)), "Sink")}
        for body in blocks.values():
            designs.set_material(body, "aluminium_6061")
        doc.recompute()
        made = cooling.plan(study_of(doc, blocks))
        side = np.linspace(0.0, 30.0, 7)
        said = lost(made, *around(made, side, side, [0, 5, 10, 15, 20] + ([10.4, 20.4] if line else [])))
        expect("gap %g, line %s" % (gap, line),
               (len(said) == 1 and said[0][0] == "warning" and "Sink (about 0.4 mm) are drawn with a little air" in said[0][1]) if wanted else said == [], str(said))
        App.closeDocument(doc.Name)

    # round, slanted and finned bodies on the grids people use: nothing is missing
    doc, parts = new()
    fins = Part.makeBox(30, 30, 2, V(20, 45, 11.6))
    for k in range(7):
        fins = fins.fuse(Part.makeBox(1.0, 30, 12, V(20 + k * 29 / 6.0, 45, 13.6)))
    leaning = Part.makeBox(20, 3.0, 15, V(80, 30, 11.6))
    leaning.rotate(V(80, 30, 12), V(0, 0, 1), 30)
    more = {"Sink": fins.removeSplitter(), "Can": Part.makeCylinder(4, 12, V(80, 55, 11.6)), "Bead": Part.makeSphere(3, V(35, 25, 20)),
            "Leaning": leaning}
    for name, shape in more.items():
        designs.set_material(designs.make_body(doc, shape, name), "aluminium_6061")
    doc.recompute()
    study = study_of(doc, parts)
    for key in ("fast", "normal"):
        cooling.set_settings(study, {"grid": key})
        said = [text for _level, text in sim.precheck(study) if "too thin" in text or "too narrow" in text]
        expect("%s grid, all there" % key, said == [], str(said))


@case
def the_air_outside():
    """Every grid has two cells or more in the warm layer round the case, also a small one; a grid without the thin first
    cells there is told apart, and what is said of it then reaches the person."""
    doc, parts = new()
    made = cooling.plan(study_of(doc, parts))
    ag = cooling._grid()
    for cells in (12000, cooling_core.cells_of("fast"), cooling_core.cells_of("normal")):
        grid = ag.make_grid(made.case, ag.Options(cells=cells))
        expect("%d cells" % cells, not cooling._coarse_outside(made.case, grid))
    thick = ag.make_grid(made.case, ag.Options(cells=12000, wall=1e9, spots=False))
    expect("thick cells outside", cooling._coarse_outside(made.case, thick))
    study = doc.getObject(sim.studies(doc)[0].Name)
    expect("not said on Fast", not any("thin layer of warm air" in t for _level, t in sim.precheck(study)))
    kept, ag.make_grid = ag.make_grid, lambda case, options: thick
    try:
        expect("said when coarse", any("thin layer of warm air" in t for level, t in sim.precheck(study) if level == "warning"))
    finally:
        ag.make_grid = kept


@case
def filter_drawn_as_a_body():
    """A square filter plate over a square hole, wider than it: the whole hole goes through the filter, and no air
    gets in by its corners or its rim."""
    import numpy as np

    for wide in (30.0, 40.0):  # (in the hole's size, and lying over its edge)
        doc = App.newDocument("Filter")
        doc.UndoMode = 1
        parts = designs.boxed(doc, lid=False)
        lid = Part.makeBox(120, 80, 2, V(0, 0, 38)).cut(Part.makeBox(30, 30, 4, V(45, 25, 37)))
        parts["lid"] = designs.make_body(doc, lid, "Lid")
        plate = Part.makeBox(wide, wide, 2.0, V(60 - wide / 2, 40 - wide / 2, 40.0 if wide > 30 else 38.0))
        parts["filter"] = designs.make_body(doc, plate, "Filter")
        for name in ("lid", "filter"):
            designs.set_material(parts[name], "abs")
        doc.recompute()
        study = study_of(doc, parts)
        sim.add_item(study, "load", "vent", [(parts["filter"], "")], {"free": 40.0, "filter": 20.0})
        made = cooling.plan(study)
        near("the hole, %g wide filter" % wide, (made.case.vents[0].hi[0] - made.case.vents[0].lo[0]) ** 2, 900.0, 5.0)
        expect("square", not made.case.vents[0].round)
        ag = cooling._grid()
        grid = ag.make_grid(made.case, ag.Options(cells=60000))
        label, openings, _notes = ag.rasterize(made.case, grid)
        region = cooling.regions(label < 0, openings)
        inside, room = (region[tuple(int(v) for v in np.ravel(grid.find(np.array([at], float))))] for at in ((20, 40, 30), (-50, 40, 100)))
        expect("no way past the filter, %g wide" % wide, inside >= 0 and inside != room, "%s %s" % (inside, room))
        App.closeDocument(doc.Name)


@case
def the_case():
    """The solver's case: bodies big to small, the fan inwards, the table, a board's copper."""
    doc, parts = new(vents=True, fan=True)
    study = study_of(doc, parts)
    fan = sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))], {"flow": 36.0})
    sim.add_item(study, "load", "circuit_board", [(parts["board"], "")], {"layers": 4})
    made = cooling.plan(study)
    names = [s.name for s in made.case.solids]
    expect("order", names[-1] == "Chip" and len(names) == 4, str(names))
    near("fan's airflow", made.case.fans[0].flow, 0.01, 1e-9)
    expect("fan blows in", made.case.fans[0].way == 1 and made.case.fans[0].axis == 0, repr(made.case.fans[0]))
    sim.update_item(fan, opts={"flip": True})
    expect("flipped", cooling.plan(study).case.fans[0].way == -1)
    board = made.case.solids[names.index("Board")].conductivity
    expect("board conducts along itself", board[0] == board[1] > 15 > 1 > board[2], str(board))
    expect("on the table", made.case.sides["z-"].kind == "wall" and abs(made.case.lo[2]) < 1e-6)
    expect("open around", made.case.lo[0] < -50 and made.case.sides["x+"].kind == "open")
    cooling.set_settings(study, {"stands": "free", "room": 35.0, "natural": False, "altitude": 1500.0})
    made = cooling.plan(study)
    expect("free in the air", made.case.sides["z-"].kind == "open" and made.case.lo[2] < -10)
    near("the room", made.case.ambient, 35.0)
    near("no natural airflow", abs(made.case.gravity[2]), 0.0)
    near("thinner air", made.case.pressure, 84556.0, 1.0)


@case
def turned():
    """A design that stands turned about Z is worked out along its own faces."""
    turn = App.Rotation(App.Vector(0, 0, 1), 30.0)
    doc, parts = new(vents=True, fan=True, turn=turn)
    study = study_of(doc, parts)
    sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))])
    made = cooling.plan(study)
    size = [b - a for a, b in zip(*made.box)]
    near("its own length", max(size), 120.0, 1e-4)
    near("its own height", size[2], 40.0, 1e-4)
    near("down stays down", made.case.gravity[2], -9.80665, 1e-6)
    fan = made.case.fans[0]
    near("the fan's hole", fan.hi[1] - fan.lo[1], 24.0, 1e-4)
    expect("its pre-check", not errors(study), str(errors(study)))


@case
def sentences():
    """The pre-check says what cannot work."""
    doc, parts = new(fan=True)
    study = sim.create_study(doc, "electronics_cooling")
    expect("no heat", any("Nothing makes heat" in t for t in errors(study)), str(errors(study)))
    sim.add_item(study, "load", "part_heat", [(parts["chip"], "")])
    expect("then it can be solved", not errors(study), str(errors(study)))
    fan = sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))])
    expect("no way out", any("closed space" in t and "leave" in t for t in errors(study)), str(sim.precheck(study)))
    sim.delete_item(fan)
    top = designs.face_of(parts["lid"], lambda f: f.CenterOfMass.z > 39.999)
    sim.delete_item(sim.items(study, "load")[0])
    sim.add_item(study, "load", "part_heat", [(parts["chip"], "")])
    doc2, parts2 = new()
    closed = study_of(doc2, parts2)
    said = [t for _l, t in sim.precheck(closed)]
    expect("shut in", any("shut in" in t for t in said) and not errors(closed), str(said))
    sim.add_item(closed, "load", "vent", [(parts2["lid"], top)])
    said = [t for _l, t in sim.precheck(closed)]
    expect("a vent in the lid opens it", not any("shut in" in t for t in said), str(said))
    grille = sim.items(closed, "load")[-1]
    asked = [t for level, t in sim.precheck(closed) if "how wide are the holes" in t and level == "warning"]
    expect("a grille's hole size is asked for", len(asked) == 1, str(sim.precheck(closed)))
    sim.solve(closed, timeout=300)
    said = " ".join(cooling_core.sure_words(cooling.cooling_of(closed)))
    expect("and the results say it", asked[0] in said, said)
    old = sim.item_data(grille)
    del old["options"]["hole"]
    sim._save(grille, sim.ITEM_PROP, old)
    expect("a study from before the value works", any("how wide" in t for _l, t in sim.precheck(closed)) and not errors(closed),
           str(sim.precheck(closed)))
    sim.update_item(grille, opts={"free": 50.0, "hole": 2.0})
    expect("until it is given", not any("how wide" in t for _l, t in sim.precheck(closed)), str(sim.precheck(closed)))
    expect("and the solver gets it", cooling.plan(closed).case.vents[0].hole == 2.0)
    for kind, opts, words in (
        ("part_heat", {"power": 0.0}, "above 0 W"),
        ("fan", {"flow": -1.0}, "Flip"),
        ("vent", {"free": 0.0}, "open area"),
        ("circuit_board", {"layers": 2.5}, "whole number"),
        ("surface_finish", {"emissivity": 2.0}, "0 to 1"),
    ):
        try:
            sim.add_item(closed, "load", kind, [(parts2["chip"], "")], opts)
            bad("%s %s was taken" % (kind, opts))
        except sim.SimulationError as exc:
            expect(kind, words in str(exc), str(exc))
    static = sim.create_study(doc2, "static_stress")
    try:
        sim.add_item(static, "load", "fan", [(parts2["chip"], "")])
        bad("a fan in a Static Stress study was taken")
    except sim.SimulationError as exc:
        expect("why not", "Electronics Cooling" in str(exc), str(exc))
    try:
        sim.add_item(closed, "constraint", "fixed", [(parts2["chip"], "Face1")])
        bad("a Fixed in a cooling study was taken")
    except sim.SimulationError as exc:
        expect("why not", "COOLING" in str(exc), str(exc))


@case
def solved():
    """The job, the results kept, a copy, undo, out of date, saved and reopened."""
    doc, parts = new(vents=True, fan=True)
    study = study_of(doc, parts, power=10.0, limit=85.0)
    sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))])
    done = sim.solve(study, timeout=300)
    cool = done["cooling"]
    chip = [p for p in cool["parts"] if p["label"] == "Chip"][0]
    expect("the chip is judged", chip["state"] == "over" and chip["limit"] == 85.0, str(chip))
    expect("every body has a row", set(done["bodies"]) == {"Case", "Lid", "Board", "Chip"}, str(list(done["bodies"])))
    data = simulation_results.data(study)
    values = data.values("temperature")
    near("hottest colour", float(values.max()), chip["highest"], 3.0)
    expect("each body's mesh", len(set(data.tet_bodies().tolist())) == 4, str(set(data.tet_bodies().tolist())))
    state, head, words = simulation_results.verdict(study)
    expect("too hot is red", state == "below" and "Chip is too hot" in head, "%s %s" % (state, head))
    expect("the fan is told", any("20 m³/h" in w for w in words), str(words))
    expect("fresh", not sim.out_of_date(study))
    copy = sim.clone_study(study)
    expect("a copy has the items and no results", len(sim.items(copy, "load")) == 2 and not sim.summary(copy))
    doc.openTransaction("warmer")
    cooling.set_settings(study, {"room": 40.0})
    doc.commitTransaction()
    expect("another room: out of date", sim.out_of_date(study))
    doc.undo()
    near("undone", cooling.settings(study)["room"], 25.0)
    expect("and fresh again", not sim.out_of_date(study))
    cooling.set_settings(study, cooling.settings(study))
    expect("Airflow Settings opened and nothing changed: still fresh", not sim.out_of_date(study))
    for new_one in ({"room": 40.0}, {"grid": "fine"}, {"room": 25.0, "grid": "normal"}):
        cooling.set_settings(study, new_one)
    expect("changed and typed back: fresh", not sim.out_of_date(study), str(sim.study_data(study).get("cooling")))
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "cooling.FCStd")
    doc.saveAs(path)
    name = study.Name
    App.closeDocument(doc.Name)
    cooling._AIR.clear()
    doc = App.openDocument(path)
    study = doc.getObject(name)
    expect("fresh after reopening", not sim.out_of_date(study))
    air = cooling.air_result(study)
    expect("the air is there", air is not None and float(abs(air.velocity).max()) > 1.0)
    expect("the colours too", simulation_results.has_results(study))
    print("setup size %d kB" % (os.path.getsize(path) // 1024))
    sim.set_settings(study, {"keep_results": False})
    doc.save()
    App.closeDocument(doc.Name)
    cooling._AIR.clear()
    doc = App.openDocument(path)
    study = doc.getObject(name)
    expect("not kept in the file", cooling.air_result(study) is None and simulation_results.results_dropped(study))
    expect("the numbers stay", cooling.cooling_of(study)["parts"][0]["label"] == "Chip")


@case
def not_settled():
    """A solve that did not settle is never called fine; Cancel leaves nothing behind."""
    doc, parts = new(vents=True)
    study = study_of(doc, parts, power=1.0)
    cooling.solver = lambda *a: cooling_stub.solve(*a, converged=False)
    try:
        sim.solve(study, timeout=300)
    finally:
        cooling.solver = cooling_stub.solve
    state, head, _words = simulation_results.verdict(study)
    expect("red", state == "below" and head == cooling_core.NOT_SETTLED, "%s %s" % (state, head))
    from fission180.ai.actions import cooling_actions
    from fission180.ai.actions import simulate_actions  # noqa: F401 (registers the tools)

    def told():
        answer = cooling_actions.results(study, sim.summary(study))
        return answer, {p["body"]: p for p in answer["cooling"]["parts"]}["Chip"]

    answer, chip = told()
    expect("the AI is told", not answer["settled"] and chip["judged"] == cooling_core.STATES["unknown"], str(answer))
    for little in (True, False):
        cooling.solver = lambda *a: cooling_stub.solve(*a, swing=1.0, converged=little)
        try:
            sim.solve(study, timeout=300)
        finally:
            cooling.solver = cooling_stub.solve
        state, head, _words = simulation_results.verdict(study)
        answer, chip = told()
        if little:
            expect("a little swing in the headline", "as the air swings" in head and "up to" in head, head)
            expect("and judged on its top", answer["settled"] and abs(chip["up_to_c"] - chip["hottest_c"] - 0.5) < 0.11, str(chip))
            expect("and said to the AI", "always say it" in answer["steady"], str(answer))
        else:
            expect("much swing is red", state == "below" and head == cooling_core.ONLY_AVERAGES, head)
            expect("and no part judged", not answer["settled"] and chip["judged"] == cooling_core.STATES["unknown"], str(chip))
    count = len(doc.Objects)
    job = sim.Job(study)
    while job.stage in ("model",) and job.state == "running":
        job.poll()
    job.cancel()
    job.wait(60)
    expect("cancelled", job.state == "cancelled", "%s %s" % (job.state, job.message))
    expect("nothing left behind", len(doc.Objects) == count, "%d, was %d" % (len(doc.Objects), count))


@case
def goes_wrong():
    """What the solver raises in the background ends the job with a sentence and leaves the design and its last results as
    they were; a body that comes later makes the results out of date; one configuration at a time is said to Claude too."""
    from Fission180Tests.headless.ai_cam_sim_check import call

    doc, parts = new(vents=True)
    study = study_of(doc, parts, power=1.0)
    sim.solve(study, timeout=300)
    count, before = len(doc.Objects), sim.summary(study)
    ag = cooling._grid()
    for raised, wanted in ((ag.BadCase("The walls of Case are lost on this grid: use finer cells."), "Case"),
                           (RuntimeError("the airflow broke"), "The solve failed: the airflow broke"),
                           (MemoryError(), "not enough memory")):
        def broken(*_args, error=raised):
            raise error

        cooling.solver = broken
        try:
            job = sim.Job(study)
            job.wait(60)
        finally:
            cooling.solver = cooling_stub.solve
        expect("%r fails with a sentence" % raised, job.state == "failed" and wanted in job.message, "%s %s" % (job.state, job.message))
        expect("nothing left behind", len(doc.Objects) == count, "%d, was %d" % (len(doc.Objects), count))
        expect("the last results stay", sim.summary(study) == before and not sim.out_of_date(study))
    said = call("solve_configurations", {"study": study.Name}, fails=True)
    expect("one configuration at a time", "one configuration" in said, said)
    designs.make_body(doc, Part.makeBox(5, 5, 5, V(100, 60, 15)), "Late")
    doc.recompute()
    expect("a body that came later: out of date", sim.out_of_date(study))
    sim.solve(study, timeout=300)
    expect("and it counts then", "Late" in sim.summary(study)["bodies"])


@case
def pictures():
    """The air as it is drawn: a cut, arrows, lines, in a design that stands turned."""
    import numpy as np

    from fission180 import cooling_view

    turn = App.Placement(V(7, 3, 0), App.Rotation(V(0, 0, 1), 30))
    doc, parts = new(vents=True, fan=True, turn=turn)
    study = study_of(doc, parts)
    sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))])
    done = sim.solve(study, timeout=300)["cooling"]
    air = cooling_view.Air(cooling.air_result(study), done)
    chip = [p for p in done["parts"] if p["label"] == "Chip"][0]
    near("the hottest", air.hottest, chip["highest"], 3.0)
    at = air.middle(1)
    lo, hi = np.asarray(done["box"][0]), np.asarray(done["box"][1])
    expect("the cut starts through the case", lo[1] < at < hi[1], str(at))
    expect("not far beyond the case", bool((air.lo >= lo - 0.13 * (hi - lo).max()).all()), "%s %s" % (air.lo, lo))
    picture, corners = air.cut(1, at, "speed", (0.0, air.fastest), 64, 32)
    expect("the parts are left out of the cut", 0 < (picture[..., 3] == 0).mean() < 0.6, str((picture[..., 3] == 0).mean()))
    expect("flat", np.ptp(corners[:, 1]) == 0.0)
    segments, count = air.arrows(1, at)
    expect("arrows of three strokes on both sides", count > 20 and len(segments) == 6 * count, "%d %d" % (count, len(segments)))
    lines = air.lines()
    expect("lines", len(lines) > 5, str(len(lines)))
    for points, speed, warm in lines:
        expect("a line's numbers", len(points) == len(speed) == len(warm) and np.isfinite(points).all())
    fan = [o for o in done["openings"] if o["label"] == "Fan 1"][0]
    middle = np.asarray(done["turn"]) @ np.array(turn.multVec(V(1, 40, 20)))
    near("the fan where it is", float(np.abs(np.asarray(fan["middle"]) - middle).max()), 0.0, 1.5)


@case
def with_ai():
    """The whole study with the AI tools alone (the quick stand-in solves it)."""
    from Fission180Tests.headless.ai_cam_sim_check import call, data

    designs.by_ai(call)
    told = data(call("precheck_study"))
    expect("nothing in the way, the narrow slots said", told["verdict"] == "caution" and "narrowest gaps" in str(told["messages"]),
           str(told))
    call("study_settings", {"airflow": {"room": 30}})
    call("study_settings", {"mesh_size": 5}, fails=True)
    call("add_load", {"kind": "part_heat", "on": [{"body": "Chip"}], "magnitude": 3}, fails=True)
    call("solve_study")
    found = data(call("study_results"))
    rows = {p["body"]: p for p in found["cooling"]["parts"]}
    expect("settled, the chip judged", found["settled"] and rows["Chip"]["limit_c"] == 85, str(rows))
    expect("the fan's airflow", found["cooling"]["fans"][0]["m3h"] == 3, str(found["cooling"]["fans"]))
    probe = data(call("study_probe", {"points": [[50, 30, 30], [50, 30, 12.6]]}))["points"]
    expect("the air at a point", probe[0].get("in_air") and probe[0]["air"]["speed_m_s"] > 0, str(probe[0]))
    expect("a part at a point", probe[1]["inside"] and probe[1]["values"]["temperature"] > 30, str(probe[1]))
    call("edit_study_item", {"item": "Fan 1", "options": {"flow": 6}})
    expect("out of date then", data(call("study_results"))["out_of_date"])
    setup = data(call("study_setup"))
    expect("the setup is this type's", setup["airflow"]["room"] == 30 and "free_motions" not in setup, str(setup))


@case
def after_an_edit():
    """An edit gives the picked face another number, or takes the hole away and makes it again: the fan stays on its hole,
    and the person is told; a hole that is gone is said, never an error out of the program."""
    doc, parts = new(vents=True, fan=True)
    study = study_of(doc, parts, power=1.0)
    shell = parts["case"]
    picked = designs.round_hole(shell)
    fan = sim.add_item(study, "load", "fan", [(shell, picked)], {"flow": 3.0})
    sim.solve(study, timeout=300)
    source = [o for o in doc.Objects if o.Label.startswith("CaseShape")][0]
    source.Shape = Part.makeCylinder(1, 1)
    shape = Part.makeBox(120, 80, 38).cut(Part.makeBox(116, 76, 40, V(2, 2, 2))).cut(Part.makeBox(6, 6, 12, V(-1, -1, -1)))
    for x in (20, 110):
        shape = shape.cut(Part.makeCylinder(2, 4, V(x, 10, -1)))
    for k in range(3):
        shape = shape.cut(Part.makeBox(4, 40, 4, V(117, 20, 12 + 8 * k)))
    source.Shape = shape.cut(Part.makeCylinder(12, 4, V(-1, 40, 20), V(1, 0, 0)))
    doc.recompute()
    hole = designs.face_of(shell, lambda f: "Cylinder" in type(f.Surface).__name__ and f.Surface.Radius > 5)
    expect("the edit gave the hole another number", hole != picked, hole)
    said = [t for level, t in sim.precheck(study) if level == "warning"]
    expect("the pre-check says it", any("Fan 1 is on was found again" in t for t in said), str(sim.precheck(study)))
    made = cooling.plan(study).case.fans[0]
    near("the fan is still in its hole", made.hi[2] - made.lo[2], 24.0, 1e-3)
    sim.solve(study, timeout=300)
    expect("and the study's pick is mended", [n for _o, n in sim._picks(fan.References)] == [hole], str(fan.References))
    said = str(sim.summary(study)["notes"])
    expect("the results say it", "found again" in said, said)
    expect("up to date", not sim.out_of_date(study))
    App.closeDocument(doc.Name)

    doc, parts = new(vents=True, lid=False)
    top = doc.addObject("PartDesign::Body", "Top")
    plate = doc.addObject("PartDesign::AdditiveBox", "Plate")
    top.addObject(plate)
    plate.Length, plate.Width, plate.Height = 120, 80, 2
    plate.Placement = App.Placement(V(0, 0, 38), App.Rotation())

    def drill(name):
        step = doc.addObject("PartDesign::SubtractiveCylinder", name)
        top.addObject(step)
        step.Radius, step.Height = 12, 10
        step.Placement = App.Placement(V(60, 40, 36), App.Rotation())
        doc.recompute()
        return step

    first = drill("First")
    designs.set_material(top, "abs")
    study = study_of(doc, parts, power=1.0)
    sim.add_item(study, "load", "fan", [(top, designs.round_hole(top))], {"flow": 3.0, "flip": True})
    doc.removeObject(first.Name)
    doc.recompute()
    expect("the hole is gone: said", any("Fan 1 lost what it was on" in t for t in errors(study)), str(sim.precheck(study)))
    job = sim.Job(study)
    job.wait(60)
    expect("and not solved", job.state == "failed" and "Fan 1 lost" in job.message, "%s %s" % (job.state, job.message))
    top.Tip = plate
    drill("Second")
    expect("made again: found again", not errors(study), str(sim.precheck(study)))
    made = cooling.plan(study).case.fans[0]
    near("in the new hole", made.hi[0] - made.lo[0], 24.0, 1e-3)
    job = sim.Job(study)
    job.wait(300)
    expect("solved", job.state == "done", job.message)


def judged(study):
    done = cooling.cooling_of(study)
    rows = {p["label"]: cooling_core.judged_words(done, p) for p in done["parts"]}
    return simulation_results.verdict(study)[0], simulation_results.short_verdict(study, None, None)[1], rows, " ".join(
        cooling_core.sentences(done))


@case
def no_green_past_a_doubt():
    """Whatever the words say may be much warmer is no green: a gap the solver could not count, a grille of unknown holes, an
    outside too coarse. And no finer grid is asked for where it does not help. A gap that is counted is only told."""
    ag = cooling._grid()
    doc, parts = new(vents=True)
    sink = designs.make_body(doc, Part.makeBox(30, 30, 10, V(45, 25, 13.6 + 0.8 * ag.TOUCH)), "Sink")
    designs.set_material(sink, "aluminium_6061")
    doc.recompute()
    study = study_of(doc, parts, power=1.0, limit=200.0)
    told = "(about 0.08 mm) are drawn with a little air"
    expect("a hair of air: the pre-check tells", any(told in text for _level, text in sim.precheck(study)), str(sim.precheck(study)))
    sim.solve(study, timeout=300)
    state, short, rows, said = judged(study)
    expect("a hair of air: judged, and told", state == "above" and told in said, "%s %s %s" % (state, short, said))
    App.closeDocument(doc.Name)

    doc, parts = new(vents=True)
    study = study_of(doc, parts, power=1.0, limit=46.0)
    sim.solve(study, timeout=300)
    expect("nothing said, far under: green", judged(study)[0] == "above", str(judged(study)))
    # a hair of air that only the solver found, with its own note
    real = cooling.solver

    def hair(case, *more, **kind):
        result = real(case, *more, **kind)
        result.touching = [("Chip", "Board", 0.05)]
        result.notes.append("A gap of 1 mm has only 2 cells across it")
        result.notes.append("Chip and Board are drawn 0.05 mm apart. Gaps up to 0.1 mm are closed here, so heat goes too easily.")
        return result

    cooling.solver = hair
    try:
        sim.solve(study, timeout=300)
        state, short, rows, said = judged(study)
        expect("a hair of air: not judged", state == "meets" and "gap" in rows["Chip"] and rows["Chip"].startswith("Not judged"),
               "%s %s" % (state, rows))
        expect("said once", said.count("between Chip and Board") == 1 and "are closed here" not in said, said)
        expect("no finer grid for it", "finer Grid" not in said and "finer grid" not in short + rows["Chip"], short + said)
        expect("the gap before the grid's other faults", 0 < said.find("between Chip and Board") < said.find("choose Fine"), said)
    finally:
        cooling.solver = real
    kept, cooling._coarse_outside = cooling._coarse_outside, lambda *_a: True
    try:
        sim.update_item(sim.items(study, "load")[0], opts={"power": 5.0, "limit": 80.0})  # (40 K warmer: 15 % is 6 K)
        sim.solve(study, timeout=300)
        chip = [p for p in cooling.cooling_of(study)["parts"] if p["label"] == "Chip"][0]
        near("15 % of its rise", chip["warmer"], 0.15 * (chip["peak"] - 25.0), 1e-6)
        # (four times the heat, a limit 12 % of the rise above it: more than 10 K)
        sim.update_item(sim.items(study, "load")[0], opts={"power": 20.0, "limit": 25.0 + 4.0 * (chip["peak"] - 25.0) * 1.12})
        sim.solve(study, timeout=300)
        state, short, rows, said = judged(study)
        expect("a coarse outside bridges it: amber", state == "meets" and rows["Chip"] == cooling_core.MAYBE, "%s %s" % (state, rows))
        expect("and how warm it may be", "not surely" in said and "may really get up to" in said, said)
    finally:
        cooling._coarse_outside = kept
    App.closeDocument(doc.Name)

    doc, parts = new()
    study = study_of(doc, parts, power=2.0, limit=52.0)
    vent = sim.add_item(study, "load", "vent", [(parts["lid"], designs.face_of(parts["lid"], lambda f: f.CenterOfMass.z > 39.999))],
                        {"free": 40.0})
    sim.solve(study, timeout=300)
    state, short, rows, said = judged(study)
    expect("holes nobody measured: amber", state == "meets" and rows["Chip"] == cooling_core.MAYBE, "%s %s %s" % (state, rows, said))
    sim.update_item(vent, opts={"hole": 4.0})
    sim.solve(study, timeout=300)
    expect("measured: green", judged(study)[0] == "above", str(judged(study)))


def stacked(gap=0.0, spreader=True, sleeve=0.0, power=1.0, limit=180.0):
    """In open air: a board, a chip on it, a spreader on that, `gap` mm of air, a sink; or (sleeve) a round chip in the bore of
    a sink with a plastic sleeve of that thickness between them. And a second chip that stands alone and touches nothing of
    it. Both chips have a limit."""
    doc = App.newDocument("Stack")
    doc.UndoMode = 1
    parts, middle = {}, V(20, 20, 0)
    if sleeve:
        round_ = lambda radius: Part.makeCylinder(radius, 20, middle)  # noqa: E731
        shapes = {"Chip": round_(3), "Sleeve": round_(3 + sleeve).cut(round_(3)),
                  "Sink": Part.makeBox(30, 30, 20, V(5, 5, 0)).cut(round_(3 + sleeve))}
    else:
        shapes, top = {}, 0.0
        for name, size, high in (("Board", 40, 1.6), ("Chip", 10, 2.0), ("Spreader", 10, 2.0), ("Sink", 40, 15.0)):
            if name != "Spreader" or spreader:
                top += gap if name == "Sink" else 0.0
                shapes[name] = Part.makeBox(size, size, high, V(20 - size / 2.0, 20 - size / 2.0, top))
                top += high
    for name, shape in shapes.items():
        parts[name] = designs.make_body(doc, shape, name)
        designs.set_material(parts[name], "abs" if name in ("Board", "Sleeve") else "aluminium_6061")
    parts["Alone"] = designs.make_body(doc, Part.makeBox(10, 10, 10, V(70, 15, 0)), "Alone")
    designs.set_material(parts["Alone"], "aluminium_6061")
    doc.recompute()
    study = study_of(doc, {"chip": parts["Chip"]}, power=power, limit=limit)
    sim.add_item(study, "load", "part_heat", [(parts["Alone"], "")], {"power": 0.2, "limited": True, "limit": 180.0})
    return study, parts


@case
def through_a_part():
    """A sheet that the grid makes thicker counts for every part that touches: none of them is judged. A part that touches none
    is. A gap or a sheet that is no cell is counted, so the chip is judged."""
    study, _parts = stacked()
    real = cooling.solver

    def thin(case, *more, **kind):
        result = real(case, *more, **kind)
        result.notes.append("Spreader is thinner than the cells; it was made one cell thick.")
        return result

    cooling.solver = thin
    try:
        sim.solve(study, timeout=300)
        state, short, rows, _said = judged(study)
        expect("no green", state == "meets" and "cool enough" not in short, "%s %s %s" % (state, short, rows))
        expect("the chip is not judged", rows["Chip"].startswith("Not judged") and "too thin for the grid" in rows["Chip"], str(rows))
        expect("the part that stands alone is", rows["Alone"] == "Stays cool enough", str(rows))
        sim.update_item(sim.items(study, "load")[0], opts={"limit": 28.0})
        sim.solve(study, timeout=300)
        expect("over its limit stays red", judged(study)[0] == "below" and judged(study)[2]["Chip"] == "Too hot", str(judged(study)))
    finally:
        cooling.solver = real
    App.closeDocument(study.Document.Name)
    for kind in ({}, {"sleeve": 1.0}, {"sleeve": 0.06}, {"gap": 0.09}, {"gap": 0.09, "spreader": False}):
        study, parts = stacked(**kind)
        if kind.get("sleeve") == 0.06:
            sim.add_item(study, "load", "temperature_limit", [(parts["Sleeve"], "")], {"limit": 180.0})
        sim.solve(study, timeout=300)
        state, _short, rows, said = judged(study)
        expect("nothing lost: the chip is judged", rows["Chip"] == "Stays cool enough", "%s %s" % (kind, judged(study)))
        expect("only a gap is told", ("(about 0.09 mm) are drawn with a little air" in said) == ("gap" in kind), "%s %s" % (kind, said))
        if kind.get("sleeve") == 0.06:
            expect("the sleeve itself is not", rows["Sleeve"].startswith("Not judged") and state == "meets", "%s %s" % (state, rows))
        else:
            expect("green", state == "above", "%s %s" % (kind, state))
        App.closeDocument(study.Document.Name)


@case
def hairlines_of_any_shape():
    """A gap of 0.06 mm is counted between round faces and tilted ones too, with the heat that so much still air lets through."""
    tilt = App.Placement(V(0, 0, 30), App.Rotation(V(0, 1, 0), 8)).toMatrix()
    chip, sink = Part.makeBox(15, 15, 2, V(-7.5, -7.5, -2)), Part.makeBox(30, 30, 8, V(-15, -15, 0.06))
    for shape in (chip, sink):
        shape.transformShape(tilt, True)
    for what, one, other in (("tilted", chip, sink), ("a pin in a bore", Part.makeCylinder(3, 12), Part.makeBox(30, 30, 12, V(-15, -15, 0)).cut(
            Part.makeCylinder(3.06, 12)))):
        doc = App.newDocument("Hair")
        parts = [designs.make_body(doc, shape, name) for shape, name in (
            (one, "Chip"), (other, "Sink"), (Part.makeBox(60, 60, 2, V(-30, -30, -20)), "Floor"))]
        for body in parts:
            designs.set_material(body, "aluminium_6061")
        doc.recompute()
        made = cooling.plan(study_of(doc, {"chip": parts[0]}))
        direct, through = meets(made.case, 60000)["Chip", "Sink"]
        # (where a cell has its middle in the gap, the grid has air there, wider than it is)
        whole = 226.0 * 1e-6 * 0.0262 / 0.06e-3
        expect(what, 0.5 * whole < through < 1.1 * whole, "%.4f, not %.4f W/K" % (through, whole))
        expect("%s: nowhere as if they touched" % what, direct == 0, str(direct))
        App.closeDocument(doc.Name)


def meets(case, cells):
    """{(body, body) by name: [mm2 that touch as if nothing were between, W/K through what is counted between]} on the grid."""
    import numpy as np

    from fission180 import air_contact_core

    ag = cooling._grid()
    grid = ag.make_grid(case, ag.Options(cells=cells))
    label = ag.rasterize(case, grid)[0]
    held = air_contact_core.contacts(case, grid, label, ag.air_at(case.ambient))
    out, names = {}, [s.name for s in case.solids]
    for axis in range(3):
        lab = np.moveaxis(label, axis, 0)
        wide = np.outer(*[np.diff(grid.edges[n]) for n in range(3) if n != axis])
        holds = np.moveaxis(held[axis], axis, 0)[:-1] if held is not None else np.zeros(lab[1:].shape)
        there = (lab[:-1] >= 0) & (lab[1:] >= 0) & ((lab[:-1] != lab[1:]) | (holds > 0))
        area = np.broadcast_to(wide, there.shape)
        for a, b, mm2, r in zip(lab[:-1][there], lab[1:][there], area[there], holds[there]):
            row = out.setdefault(tuple(sorted((names[a], names[b]))), [0.0, 0.0])
            row[0] += float(mm2) if r == 0 else 0.0
            row[1] += float(mm2) * 1e-6 / float(r) if r > 0 else 0.0
    return out


def pile(rows, power=5.0, limit=205.0):
    """(study, parts) of [(name, shape, material)] standing in the open, the heat in "Chip"."""
    doc = App.newDocument("Pile")
    parts = {name: designs.make_body(doc, shape, name) for name, shape, _material in rows}
    for name, _shape, material in rows:
        designs.set_material(parts[name], material)
    doc.recompute()
    return study_of(doc, {"chip": parts["Chip"]}, power=power, limit=limit), parts


def box(x, y, z, dx, dy, dz):
    return Part.makeBox(dx, dy, dz, V(x, y, z))


ALU = "aluminium_6061"


def bossed(gap, air=0.15):
    """Board, chip, `air`, a spreader with a small boss, `gap`, a sink."""
    top = 3.6 + air
    return [("Board", box(0, 0, 0, 40, 40, 1.6), "fibreglass"), ("Chip", box(5, 5, 1.6, 30, 30, 2), ALU),
            ("Spreader", box(5, 5, top, 30, 30, 2).fuse(box(16.5, 16.5, top + 2, 7, 7, 2)).removeSplitter(), ALU),
            ("Sink", box(0, 0, top + 4 + gap, 40, 40, 15), ALU), ("Alone", box(120, 0, 0, 10, 10, 10), ALU)]


def padded(boss, gap, pad="abs", board=True):
    """Board, chip, 0.15 mm of air, a cap, a pad of 0.5 mm, a spreader with a boss, `gap`, a sink."""
    rows = [("Board", box(0, 0, 0, 40, 40, 1.6), "fibreglass"), ("Chip", box(5, 5, 1.6, 30, 30, 2), ALU), ("Cap", box(5, 5, 3.75, 30, 30, 1), ALU),
            ("Pad", box(5, 5, 4.75, 30, 30, 0.5), pad),
            ("Spreader", box(5, 5, 5.25, 30, 30, 2).fuse(box(20 - boss / 2, 20 - boss / 2, 7.25, boss, boss, 2)).removeSplitter(), ALU),
            ("Sink", box(0, 0, 9.25 + gap, 40, 40, 15), ALU)]
    return rows if board else rows[1:]


def boxed_heater(gap, boss, long=120.0, high=100.0):
    """A closed case with a finned heater in it, a sink outside that comes in through the wall and meets the heater with a boss over
    `gap`, and a battery that stands apart."""
    case_ = box(0, 0, 0, long, long, high - 2).cut(box(2, 2, 2, long - 4, long - 4, high)).cut(box(-1, 24, 28, 5, 24, 24))
    sink = box(-29, 24, 28, 33, 24, 24).fuse(box(4, 36 - boss / 2, 40 - boss / 2, 20 - gap, boss, boss)).fuse(box(-35, -40, -30, 6, 152, 150))
    for k in range(6):
        sink = sink.fuse(box(-65, -40 + 29.8 * k, -30, 30, 3, 150))
    heater = box(24, 18, 22, 8, 36, 40)
    for k in range(3):
        heater = heater.fuse(box(32, 18 + 16.5 * k, 22, 24, 3, 40))
    return [("Case", case_, "abs"), ("Lid", box(0, 0, high - 2, long, long, 2), "abs"), ("Sink", sink.removeSplitter(), ALU),
            ("Chip", heater.removeSplitter(), ALU), ("Battery", box(80, 80, 70, 20, 20, 3), ALU)]


def leaning(lean, pad=0.0, sheet=0.0):
    """In a closed case on a sink: 1 mm of air, a chip, and on it a plastic pad of `pad` mm with fins; or without the pad a sheet of `sheet`
    mm that lies on the sink's side of the air. All of it leans by `lean` degrees. And a battery that stands apart."""
    def turned(shape):
        shape.rotate(V(36, 38, 30), V(0, 1, 0), -lean)
        return shape

    case_ = box(0, 0, 0, 120, 120, 98).cut(box(2, 2, 2, 116, 116, 100)).cut(box(16, 18, -1, 40, 40, 4))
    sink = box(16, 18, -20, 40, 40, 28).fuse(turned(box(16, 18, 12, 40, 40, 17 - sheet))).fuse(box(-40, -40, -26, 200, 200, 6))
    rows = [("Case", case_, "abs"), ("Lid", box(0, 0, 98, 120, 120, 2), "abs"), ("Sink", sink.removeSplitter(), ALU),
            ("Chip", turned(box(16, 18, 30, 40, 40, 8)), ALU), ("Battery", box(86, 86, 78, 20, 20, 3), ALU)]
    if sheet:
        rows.append(("Sheet", turned(box(16, 18, 29 - sheet, 40, 40, sheet)), ALU))
    if pad:
        fins = box(16, 18, 38 + pad, 40, 40, 3).fuse(box(16, 18, 41 + pad, 40, 4, 30)).fuse(box(16, 54, 41 + pad, 40, 4, 30))
        rows += [("Pad", turned(box(16, 18, 38, 40, 40, pad)), "abs"), ("Fins", turned(fins.removeSplitter()), ALU)]
    return rows


@case
def beside_a_leaning_pad():
    """The grid makes a thin pad that leans thicker, so too little heat gets to the fins behind it: with the real solver a battery beside
    them was 48 degrees instead of 59. So no green for it, unless there is that much room. A flat pad is as thick as drawn."""
    for lean, wanted in ((0, "Stays cool enough"), (15, cooling_core.MAYBE), (35, cooling_core.MAYBE)):
        study, parts = pile(leaning(lean, pad=0.3), power=10.0, limit=900.0)
        sim.add_item(study, "load", "temperature_limit", [(parts["Battery"], "")], {"limit": 62.0})
        for grid in ("fast", "normal"):
            cooling.set_settings(study, {"grid": grid})
            sim.solve(study, timeout=300)
            _state, _short, rows, said = judged(study)
            expect("a pad that leans %d, %s" % (lean, grid), rows["Battery"] == wanted, "%s %s" % (rows, said))
            expect("and it is said", ("Pad is thin and slanted or round" in said) == bool(lean), said)
        App.closeDocument(study.Document.Name)


@case
def round_parts_are_no_sheets():
    """The grid makes a round post fatter, not longer: the heat runs along it as drawn, so nobody has to doubt the parts beside it. A sleeve
    round a pin gets longer the way the heat goes."""
    rod = lambda radius, high, x, y, z: Part.makeCylinder(radius, high, V(x, y, z))  # noqa: E731
    tube = lambda radius, hole, high, x, y, z: rod(radius, high, x, y, z).cut(rod(hole, high + 2, x, y, z - 1))  # noqa: E731
    floor, plate = ("Floor", box(-40, -40, -4, 120, 120, 4), ALU), lambda high: ("Chip", box(0, 0, high, 40, 40, 4), ALU)
    tests = [("a post of %g mm, %g high" % (2 * radius, high), [floor, plate(high), ("Between", rod(radius, high, 20, 20, 0), "abs")], False)
             for radius, high in ((1.5, 8.0), (3.0, 8.0), (10.0, 0.3), (10.0, 3.0))]
    tests += [("a spacer", [floor, plate(8.0), ("Between", tube(3, 1.6, 8, 20, 20, 0), ALU)], False),
              ("a thin tube", [floor, plate(8.0), ("Between", tube(5, 4, 8, 20, 20, 0), ALU)], False),
              ("a sleeve", [floor, ("Chip", rod(5, 30, 20, 20, 0), ALU), ("Between", tube(5.06, 5, 20, 20, 20, 5), "abs"),
                            ("Fins", box(0, 0, 5, 40, 40, 20).cut(rod(5.06, 40, 20, 20, 0)), ALU)], True)]
    ag = cooling._grid()
    for what, rows, wanted in tests:
        study, _parts = pile(rows)
        case_ = cooling.plan(study).case
        for cells in (60000, 200000):
            grid, ways = ag.make_grid(case_, ag.Options(cells=cells)), {}
            label, openings, _notes = ag.rasterize(case_, grid)
            cooling._lost(case_, grid, openings, label, ways=ways)
            sheets = {case_.solids[n].name for n in ways["sheets"]}
            expect("%s, %d cells" % (what, cells), sheets == ({"Between"} if wanted else set()), str(sheets))
        App.closeDocument(study.Document.Name)
    # a board on four round spacers in a closed case: the battery on it has room, so it is green
    rows = [("Case", box(0, 0, 0, 120, 80, 40).cut(box(2, 2, 2, 116, 76, 40)), "abs"), ("Lid", box(0, 0, 40, 120, 80, 2), "abs"),
            ("Board", box(20, 15, 10, 80, 50, 1.6), "abs"), ("Chip", box(50, 32, 11.6, 16, 16, 2), ALU), ("Battery", box(25, 20, 11.6, 14, 10, 5), ALU)]
    rows += [("Spacer%d" % n, tube(3, 1.6, 8, x, y, 2), ALU) for n, (x, y) in enumerate(((25, 18), (95, 18), (25, 62), (95, 62)))]
    study, parts = pile(rows, power=3.0, limit=900.0)
    sim.add_item(study, "load", "temperature_limit", [(parts["Battery"], "")], {"limit": 70.0})
    cooling.set_settings(study, {"grid": "normal"})
    sim.solve(study, timeout=300)
    _state, _short, rows, said = judged(study)
    expect("the battery is green", rows["Battery"] == "Stays cool enough", "%s %s" % (rows, said))
    expect("no doubt about the spacers", "between two other parts" not in said, said)
    App.closeDocument(study.Document.Name)


@case
def shut_gaps_have_no_draught():
    """No air goes through the play between a screw and its spacer, however wide it is on the grid. Under the cap of a warm chip it is
    shut off too, but there the gap holds back heat: that is no pocket to forget."""
    rod = lambda radius, high, x, y, z: Part.makeCylinder(radius, high, V(x, y, z))  # noqa: E731
    places, board = ((25, 18), (95, 18), (25, 62), (95, 62)), box(20, 15, 10, 80, 50, 1.6)
    case_ = [("Case", box(0, 0, 0, 120, 80, 40).cut(box(2, 2, 2, 116, 76, 40)), "abs"), ("Lid", box(0, 0, 40, 120, 80, 2), "abs"),
             ("Chip", box(50, 32, 11.6, 16, 16, 2), ALU), ("Battery", box(25, 20, 11.6, 14, 10, 5), ALU)]
    drilled, screws = board, []
    for n, (x, y) in enumerate(places):
        drilled = drilled.cut(rod(1.6, 9, x, y, 6))
        screws += [("Spacer%d" % n, rod(3, 8, x, y, 2).cut(rod(1.6, 10, x, y, 1)), ALU),
                   ("Screw%d" % n, rod(1.5, 11, x, y, 2).fuse(rod(3, 2, x, y, 11.6)).removeSplitter(), "steel")]
    study, parts = pile(case_ + [("Board", drilled, "abs")] + screws, power=3.0, limit=900.0)
    sim.add_item(study, "load", "temperature_limit", [(parts["Battery"], "")], {"limit": 45.0})
    for grid in ("fast", "normal"):
        cooling.set_settings(study, {"grid": grid})
        sim.solve(study, timeout=300)
        _state, _short, rows, said = judged(study)
        expect("green with screws, %s" % grid, rows["Battery"] == "Stays cool enough", "%s %s" % (rows, said))
    App.closeDocument(study.Document.Name)
    cap = box(45, 27, 11.6, 26, 26, 5).cut(box(49.2, 31.2, 11.6, 17.6, 17.6, 2.8))
    study, _parts = pile(case_ + [("Board", board, "abs"), ("Cap", cap, ALU)], power=3.0, limit=900.0)
    plan, ag, np = cooling.plan(study), cooling._grid(), cooling._np()
    grid = ag.make_grid(plan.case, ag.Options(cells=60000))
    label, openings, _notes = ag.rasterize(plan.case, grid)
    runs, chip = cooling._narrow_runs(plan.case, grid, label), [s.name for s in plan.case.solids].index("Chip")
    for warmer, wanted in ((0.0, True), (20.0, False)):
        result = types.SimpleNamespace(grid=grid, solid=label, temperature=np.where(label == chip, 40.0 + warmer, 40.0))
        found = cooling._pockets(result, plan.case, openings, runs)
        expect("a chip %g degrees warmer than its cap" % warmer, found.any() == wanted, "%d cells" % found.sum())
    App.closeDocument(study.Document.Name)


def posts(doc, parts, pins=0.0, screws=0.0):
    """Puts the board of a boxed design on four round posts of 6 mm, over holes of 3.4 mm: empty ones, or with pins of the case or steel
    screws that have so many mm of play."""
    places = [(x, y) for x in (25, 95) for y in (20, 60)]
    case, board = parts["case"].Shape, parts["board"].Shape
    for x, y in places:
        case = case.fuse(Part.makeCylinder(3, 8, V(x, y, 2)))
        board = board.cut(Part.makeCylinder(1.7, 5, V(x, y, 8)))
        if pins:
            case = case.fuse(Part.makeCylinder(1.7 - pins, 12, V(x, y, 2)))
        if screws:
            case = case.cut(Part.makeCylinder(1.7 - screws, 6, V(x, y, 5)))
            screw = Part.makeCylinder(1.7 - screws, 6.6, V(x, y, 5)).fuse(Part.makeCylinder(2.8, 2, V(x, y, 11.6)))
            designs.set_material(designs.make_body(doc, screw.removeSplitter(), "Screw"), "steel")
    for name, shape, material in (("case", case, "abs"), ("board", board, "fibreglass")):
        doc.removeObject(parts[name].Name)
        parts[name] = designs.make_body(doc, shape.removeSplitter(), name.title())
        designs.set_material(parts[name], material)
    doc.recompute()


@case
def board_on_posts():
    """The most ordinary box there is, a board with holes on four posts: judged on every grid, and nothing is said of its holes."""
    for what, kind in (("empty holes", {}), ("pins, 0.2 mm of play", {"pins": 0.2}), ("pins, 0.5 mm", {"pins": 0.5}), ("screws", {"screws": 0.2})):
        doc, parts = new(vents=True, fan=True)
        posts(doc, parts, **kind)
        study = study_of(doc, parts)
        sim.add_item(study, "load", "fan", [(parts["case"], designs.face_of(
            parts["case"], lambda f: "Cylinder" in type(f.Surface).__name__ and abs(f.Surface.Radius - 12) < 0.01))], {"flow": 5.0})
        for grid in ("fast", "normal", "fine"):
            cooling.set_settings(study, {"grid": grid})
            sim.solve(study, timeout=300)
            state, _short, rows, said = judged(study)
            expect("%s, %s" % (what, grid), state == "above" and rows["Chip"] == "Stays cool enough", "%s %s" % (state, rows))
            expect("%s, %s: no word on them" % (what, grid), "little air between" not in said and "too narrow" not in said, said)
        App.closeDocument(doc.Name)


@case
def every_false_touch():
    """Wherever two parts touch on the grid and have air (or a layer too thin for it) between them as drawn, the air is counted,
    with what it lets through; and not where they really touch."""

    def pin(shape, clearance, size=80, lean=0):
        def rod(radius, low, high):
            if shape == "round":
                out = Part.makeCylinder(radius, high - low, V(15, 15, low))
            elif shape == "square":
                out = box(15 - radius, 15 - radius, low, 2 * radius, 2 * radius, high - low)
            else:  # (a thread: rings)
                out = Part.makeCylinder(radius, high - low, V(15, 15, low))
                for k in range(int((high - low) / 1.0)):
                    out = out.fuse(Part.makeCone(radius, radius + 0.6, 0.5, V(15, 15, low + k)).fuse(
                        Part.makeCone(radius + 0.6, radius, 0.5, V(15, 15, low + k + 0.5))))
            if lean:
                out.rotate(V(15, 15, 6), V(0, 1, 0), lean)
            return out
        wide = 8 if shape == "thread" else 3
        block = box(0, 0, 3.6, size, size, 5).cut(rod(wide + clearance, 0, 12))
        sink = box(-20, -20, 13.6, size + 40, size + 40, 12).fuse(rod(wide, 4 if shape != "thread" else 0, 14)).removeSplitter()
        return [("Chip", box(size / 2, size / 2, 1.6, 15, 15, 2), ALU), ("Block", block, ALU), ("Sink", sink, ALU)]

    plate = lambda name, z, high, size=80: (name, box(0, 0, z, size, size, high), ALU)  # noqa: E731
    pads = box(0, 0, 5.09, 80, 80, 8)
    for x, y in ((10, 10), (60, 12), (33, 60), (70, 70)):
        pads = pads.fuse(box(x, y, 5.0, 2.5, 2.5, 0.2))
    sleeve = Part.makeCylinder(3.06, 8, V(15, 15, 3)).fuse(Part.makeCylinder(12, 3, V(15, 15, 11))).cut(Part.makeCylinder(3, 12, V(15, 15, 2)))
    pinned = pin("round", 0.06)
    block, collar = pinned[1][1], sleeve.removeSplitter()
    sink = Part.makeCylinder(3, 14, V(15, 15, 3)).fuse(box(-20, -20, 17, 120, 120, 8)).removeSplitter()
    slant = box(40, -5, -1, 0.12, 25.5, 7)
    slant.rotate(V(40, 10, 0), V(0, 0, 1), 20)
    cut = box(0, 0, 0, 80, 20, 5).cut(slant).fuse(box(0, 20, 0, 80, 1, 0.6)).removeSplitter()
    air = lambda mm2, mm: mm2 * 1e-6 * 0.0262 / (mm * 1e-3)  # noqa: E731  (W/K)
    tests = [  # (what, rows, the two bodies, W/K by hand and the part it may be off by, or None: they touch)
        ("a round pin, 0.09 mm", pin("round", 0.09), "Block Sink", air(math.pi * 6.09 * 5, 0.09), 0.15),
        ("a square pin, 0.09 mm", pin("square", 0.09), "Block Sink", air(4 * 6.05 * 5, 0.09), 0.1),
        ("a thread, 0.08 mm", pin("thread", 0.08), "Block Sink", None, 0),
        ("a leaning pin, 0.08 mm", pin("round", 0.08, 80, 12), "Block Sink", air(math.pi * 6.08 * 5.1, 0.08), 0.15),
        ("small feet, 0.08 mm", [("Chip", box(30, 30, 0, 10, 10, 2), ALU), plate("Block", 2, 2.92), ("Sink", pads.removeSplitter(), ALU)],
         "Block Sink", air(25.0, 0.08), 0.1),
        ("a cut in one part, 0.12 mm", [("Chip", box(5, 5, 5, 10, 10, 2), ALU), ("Bar", cut, ALU), plate("Far", 40, 3)], "Bar Bar",
         air(20.0 * 5.0, 0.12), 0.15),
        ("a sleeve with a collar", [("Chip", box(40, 40, 1.6, 15, 15, 2), ALU), ("Block", block, ALU), ("Sleeve", collar, "abs"),
                                    ("Sink", sink, ALU)], "Block Sink", None, 0),
        ("a boss, 0.09 mm", padded(3.5, 0.09), "Sink Spreader", air(3.5 * 3.5, 0.09), 0.1),
        ("a thin sheet that leans, 1 mm", leaning(15, sheet=0.3), "Chip Sheet", air(1600.0, 1.0), 0.4),
        ("a pin that fits", pin("round", 0.0), "Block Sink", 0.0, 0),
        ("plates that touch", [("Chip", box(30, 30, 0, 10, 10, 2), ALU), plate("Block", 2, 3), plate("Sink", 5, 9)], "Block Sink", 0.0, 0),
        ("feet that touch", [("Chip", box(30, 30, 0, 10, 10, 2), ALU), plate("Block", 2, 2.98), ("Sink", pads.fuse(
            box(0, 0, 6, 80, 80, 7)).cut(box(-1, -1, 5.2, 90, 90, 0.7)).removeSplitter(), ALU)], "Block Sink", 0.0, 0),
    ]
    for what, rows, pair, wanted, off in tests:
        study, _parts = pile(rows)
        case_ = cooling.plan(study).case
        for cells in (60000, 200000):
            direct, through = meets(case_, cells).get(tuple(pair.split()), [0.0, 0.0])
            print("setup      %s, %d cells: %.4f W/K, by hand %s, %.1f mm2 as if they touched" % (what, cells, through, wanted, direct))
            if wanted == 0.0:
                expect("%s, %d cells: they touch" % (what, cells), direct > 20.0 and through == 0, "%s %s" % (direct, through))
            else:
                expect("%s, %d cells: nowhere as if they touched" % (what, cells), direct == 0 and through > 0, "%s %s" % (direct, through))
            if wanted:
                near("%s, %d cells" % (what, cells), through, wanted, off * wanted)
        App.closeDocument(study.Document.Name)


@case
def slots_with_a_given_flow():
    """Few cells across a slot let no more air through when a fan's fixed flow must go there: such slots cost no doubt. As
    soon as the air could go another way, or is not given, they do."""
    np, ag = cooling._np(), cooling._grid()

    def given(change=None, options=None, back=0.0, more=1.0, cells=30000):
        """What _given_flow says of a case with a fan and three slots, with the air a solver would find there."""
        doc, parts = new(vents=True, fan=True)
        if change:
            change(doc, parts)
        doc.recompute()
        study = study_of(doc, parts)
        sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))], options or {"flow": 3.0})
        case = cooling.plan(study).case
        grid = ag.make_grid(case, ag.Options(cells=cells))
        label, openings, _notes = ag.rasterize(case, grid)
        x, y, z = np.meshgrid(*grid.centers(), indexing="ij")
        slots = (x > 118) & (x < 120) & (y > 20) & (y < 60) & (label < 0) & (z > 12) & (z < 32)
        first = grid.centers()[0][grid.centers()[0] > 118][0]
        area = (np.multiply.outer(np.diff(grid.y), np.diff(grid.z)) * slots[x[:, 0, 0] == first][0]).sum() * 1e-6
        speed = more * 3.0 / 3600.0 / area
        velocity = np.zeros(label.shape + (3,))
        velocity[slots, 0] = speed
        velocity[slots & (z < 16), 0] *= 1.0 - 2.0 * back
        (cells, vents, split), runs = cooling._given_flow(case, grid, label, openings, velocity)
        App.closeDocument(doc.Name)
        return cells, vents, split, runs, slots

    cells, _vents, split, runs, slots = given()
    expect("the slots are found", (cells & slots).sum() == slots.sum() > 0, "%d of %d" % ((cells & slots).sum(), slots.sum()))
    left = {run[3] for run in runs if not cells.ravel()[run[4]].all()}
    expect("a gap between two parts stays", left == {-1}, str(left))
    expect("how the air divides stays a doubt", 0.0 <= split < 0.5, str(split))
    expect("air that also comes back: nothing", not given(back=1.0)[0].any())
    expect("not the fan's air: nothing", not given(more=1.5)[0].any())
    expect("a fan with a data sheet: nothing", not given(options={"given": "curve", "free_flow": 4.0, "stall": 10.0})[0].any())

    def unequal(doc, parts):
        whole = parts["case"].Shape.fuse(box(118, 20, 12, 2, 40, 20)).cut(box(117, 20, 21, 4, 40, 9)).cut(box(117, 25, 15, 4, 30, 2.0))
        doc.removeObject(parts["case"].Name)
        parts["case"] = designs.make_body(doc, whole.removeSplitter(), "Case")
        designs.set_material(parts["case"], "abs")

    cells, _vents, split, runs, slots = given(unequal, cells=60000)
    expect("a small slot beside a large one gets too much air", split > 0.3,
           "%s, %d of %d, %s" % (split, (cells & slots).sum(), slots.sum(), sorted({run[:4] for run in runs})))

    def flat_slot(doc, parts):
        whole = parts["case"].Shape.fuse(box(118, 20, 12, 2, 40, 20)).cut(box(117, 20, 27, 4, 40, 4)).cut(box(117, 25, 14, 4, 30, 1.6))
        doc.removeObject(parts["case"].Name)
        parts["case"] = designs.make_body(doc, whole.removeSplitter(), "Case")
        designs.set_material(parts["case"], "abs")

    doc, parts = new(vents=True)
    flat_slot(doc, parts)
    doc.recompute()
    case = cooling.plan(study_of(doc, parts)).case
    grid = ag.make_grid(case, ag.Options(cells=60000))
    label, there, _notes = ag.rasterize(case, grid)
    runs = cooling._narrow_runs(case, grid, label)
    found = {round(run[1] / much, 1): much for run, much in zip(runs, cooling.wider_than_drawn(case, grid, runs)) if run[2:4] == (2, 0)}
    expect("a slot of 1.6 mm that is wider on the grid", found.get(1.6, 0.0) > 1.2, str(found))
    expect("one of 4 mm is not", abs(found.get(4.0, 9.0) - 1.0) < 0.02, str(found))
    result = type("Result", (), {"grid": grid, "solid": label, "notes": [], "velocity": np.zeros(label.shape + (3,))})
    doubt, drawn, on_grid = cooling._gap_notes(result, case, there)[2]
    expect("it is said and counts", doubt >= found[1.6] - 1.0 and abs(drawn - 1.6) < 0.01 and on_grid > 1.9, str((doubt, drawn, on_grid)))
    App.closeDocument(doc.Name)

    def channels(doc, parts):
        case = parts["case"].Shape.fuse(box(0, 20, 5, 2, 40, 28)).cut(Part.makeCylinder(6, 4, V(-1, 40, 20), V(1, 0, 0)))
        doc.removeObject(parts["case"].Name)
        parts["case"] = designs.make_body(doc, case.removeSplitter(), "Case")
        designs.set_material(parts["case"], "abs")
        block = box(2, 34, 12.5, 45, 12, 15)
        for y in (36.0, 41.0):
            block = block.cut(box(1, y, 14, 50, 2, 15))
        parts["sink"] = designs.make_body(doc, block, "Sink")
        designs.set_material(parts["sink"], ALU)

    cells, _vents, _split, runs, _slots = given(channels)
    deep = [run for run in runs if run[3] > 0]
    expect("the ways between the sink's fins are there", bool(deep), str({run[3] for run in runs}))
    expect("they are not the fan's hole", not any(cells.ravel()[run[4]].any() for run in deep))

    def hole(doc, parts):
        lid = designs.make_body(doc, parts["lid"].Shape.cut(Part.makeBox(90, 60, 9, V(15, 10, 35))), "Open lid")
        designs.set_material(lid, "abs")
        doc.removeObject(parts["lid"].Name)

    cells, _vents, _split, _runs, slots = given(hole)
    expect("another way out: the slots stay in doubt", not (cells & slots).any(), str((cells & slots).sum()))

    def fins(doc, parts):
        block = Part.makeBox(30, 40, 20, V(90, 20, 12))
        for k in range(3):
            block = block.cut(Part.makeBox(40, 40, 4, V(85, 20, 12 + 8 * k)))
        whole = parts["case"].Shape.cut(Part.makeBox(4, 40, 20, V(117, 20, 12))).fuse(block).removeSplitter()
        doc.removeObject(parts["case"].Name)
        parts["case"] = designs.make_body(doc, whole, "Case")
        designs.set_material(parts["case"], "abs")

    cells, _vents, _split, _runs, slots = given(fins)
    expect("deep ways as between fins stay in doubt", not (cells & slots).any(), str((cells & slots).sum()))


@case
def two_in_one_hole():
    """Two fans in one hole are refused before Solve; a guard on a fan's hole is fine."""
    doc, parts = new(vents=True, fan=True)
    study = study_of(doc, parts)
    hole = (parts["case"], designs.round_hole(parts["case"]))
    sim.add_item(study, "load", "fan", [hole], {"flow": 3.0})
    guard = sim.add_item(study, "load", "vent", [hole], {"free": 60.0, "hole": 3.0})
    expect("a guard is fine", not errors(study), str(errors(study)))
    sim.delete_item(guard)
    second = sim.add_item(study, "load", "fan", [hole], {"flow": 2.0, "flip": True})
    expect("two fans are not", [t for t in errors(study) if "Fan 1 and Fan 2 blow through the same hole" in t], str(errors(study)))
    sim.delete_item(second)
    expect("one again", not errors(study), str(errors(study)))


@case
def no_heat_gets_lost():
    """Heat on a body that air goes through is refused, a limit on one is not judged, and a calculation that had less heat
    than the study gives no verdict."""
    doc, parts = new(vents=True)
    grille = Part.makeBox(1.0, 44, 24, V(120, 18, 10))
    for k in range(3):
        grille = grille.cut(Part.makeBox(3, 40, 4, V(119, 20, 12 + 8 * k)))
    grille = designs.make_body(doc, grille, "Grille")
    blower = designs.make_body(doc, Part.makeCylinder(12, 6, V(3, 40, 20), V(1, 0, 0)), "Blower")
    for body in (grille, blower):
        designs.set_material(body, "abs")
    doc.recompute()
    study = study_of(doc, parts, power=1.0)
    sim.add_item(study, "load", "vent", [(grille, "")])
    sim.add_item(study, "load", "fan", [(blower, "")], {"flow": 3.0})
    for body in (grille, blower):
        heat = sim.add_item(study, "load", "part_heat", [(body, "")], {"power": 7.0})
        expect("heat on %s is refused" % body.Label, any("its heat would be lost" in t for t in errors(study)), str(sim.precheck(study)))
        sim.delete_item(heat)
    for body in (grille, blower):
        sim.add_item(study, "load", "temperature_limit", [(body, "")], {"limit": 26.0})
    # (the grille lies over slots in the wall: its rim stays, and has a temperature)
    said = [t for _l, t in sim.precheck(study) if "cannot be held against its limit" in t]
    expect("said before", len(said) == 1 and said[0].startswith("Blower stands for Fan 1"), str(sim.precheck(study)))
    sim.solve(study, timeout=300)
    state, short, rows, said = judged(study)
    expect("no green", state == "meets" and "cool enough" not in short, "%s %s" % (state, short))
    expect("not judged", rows["Blower"].startswith("Not judged"), str(rows))
    from fission180.ai.actions import cooling_actions
    from fission180.ai.actions import simulate_actions  # noqa: F401 (registers the tools)

    told = {p["body"]: p for p in cooling_actions.results(study, sim.summary(study))["cooling"]["parts"]}
    expect("Claude hears it", told["Blower"]["hottest_c"] is None and told["Blower"]["judged"].startswith("Not judged"), str(told))
    cooling_core.table_rows(cooling.cooling_of(study))

    def forgets(*args):
        found = cooling_stub.solve(*args)
        found.balance.made, found.balance.by_air, found.balance.by_radiation = 0.5, 0.4, 0.1
        return found

    cooling.solver = forgets
    try:
        sim.solve(study, timeout=300)
    finally:
        cooling.solver = cooling_stub.solve
    state, short, rows, said = judged(study)
    expect("heat that is not in the calculation: red", state == "below" and "only 500 mW" in said.replace("0.5 W", "500 mW"), said)
    expect("and no part judged", set(rows.values()) <= {"", cooling_core.STATES["none"], cooling_core.STATES["unknown"]}, str(rows))


@case
def holes_as_drawn():
    """A Vent on drawn holes is as open as they are, whoever makes it: from a face, a body, the dialog, Claude or a script."""
    doc, parts = new(vents=True)
    study = study_of(doc, parts)
    end = designs.face_of(parts["case"], lambda f: abs(f.CenterOfMass.x) < 1e-6)
    vent = sim.add_item(study, "load", "vent", [(parts["case"], end)])
    made = cooling.plan(study)
    near("a wall with slots", made.case.vents[0].free, 0.6, 1e-6)
    near("their width", made.case.vents[0].hole, 4 * 160.0 / 88.0, 1e-6)
    expect("nothing is asked", not made.unsized and not made.assumed, "%s %s" % (made.unsized, made.assumed))
    expect("in the browser", "as drawn" in sim.core.describe("load", "vent", sim.item_data(vent)["options"]))
    sim.update_item(vent, opts={"free": 30.0})
    near("what is given counts", cooling.plan(study).case.vents[0].free, 0.3, 1e-6)
    sim.delete_item(vent)
    App.closeDocument(doc.Name)
    # a grille drawn as a body: slots in a plate; and a round one with round holes
    doc, parts = new()
    study = study_of(doc, parts)
    bars = Part.makeBox(1.0, 40, 20, V(120, 20, 10))
    for k in range(3):
        bars = bars.cut(Part.makeBox(3, 36, 4, V(119, 22, 12 + 6 * k)))
    disc = Part.makeCylinder(20, 2, V(60, 40, 40))
    for x in (-10, 0, 10):
        for y in (-10, 0, 10):
            disc = disc.cut(Part.makeCylinder(3, 4, V(60 + x, 40 + y, 39)))
    for shape, free, hole in ((bars, 3 * 36 * 4 / 800.0, 4 * 144.0 / 80.0), (disc, 9 * 9.0 / 400.0, 6.0 * 0.785)):
        body = designs.make_body(doc, shape, "Grille")
        designs.set_material(body, "abs")
        doc.recompute()
        vent = sim.add_item(study, "load", "vent", [(body, "")])
        found = cooling.plan(study).case.vents[0]
        near("the body's open share", found.free, free, 0.01)
        near("its holes' width", found.hole, hole, 0.15)
        near("the dialog's number", cooling.drawn_share([(body, "")]), 100.0 * free, 1.0)
        sim.delete_item(vent)
        doc.removeObject(body.Name)
        doc.recompute()
    # a lid with three slots, taken as a whole: its slots, and its rim stays on the walls
    slotted = parts["lid"].Shape
    for k in range(3):
        slotted = slotted.cut(Part.makeBox(20, 2, 4, V(50, 36 + 4 * k, 37)))
    slotted = designs.make_body(doc, slotted.removeSplitter(), "Slotted")
    designs.set_material(slotted, "abs")
    kept = parts["lid"].Shape
    doc.removeObject(parts["lid"].Name)
    doc.recompute()
    vent = sim.add_item(study, "load", "vent", [(slotted, "")])
    made = cooling.plan(study)
    found = made.case.vents[0]
    near("a lid's slots", found.free * (found.hi[0] - found.lo[0]) * (found.hi[1] - found.lo[1]), 120.0, 3.0)
    near("their width", found.hole, 4 * 40.0 / 44.0, 0.1)
    expect("only over the inside", found.hi[0] - found.lo[0] < 116.1 and "Slotted" in [x.name for x in made.case.solids],
           "%s %s" % (found, [x.name for x in made.case.solids]))
    sim.delete_item(vent)
    doc.removeObject(slotted.Name)
    parts["lid"] = designs.make_body(doc, kept.copy(), "Lid")
    designs.set_material(parts["lid"], "abs")
    doc.recompute()
    # no holes drawn: half of it, and that is said
    top = designs.face_of(parts["lid"], lambda f: f.CenterOfMass.z > 39.999)
    vent = sim.add_item(study, "load", "vent", [(parts["lid"], top)])
    near("not drawn", cooling.plan(study).case.vents[0].free, 0.5, 1e-6)
    expect("and said", any("no holes are drawn" in t for _l, t in sim.precheck(study)), str(sim.precheck(study)))
    sim.delete_item(vent)
    # four screw holes are no grille
    lid = parts["lid"].Shape
    for x in (6, 114):
        for y in (6, 74):
            lid = lid.cut(Part.makeCylinder(1.6, 4, V(x, y, 37)))
    doc.removeObject(parts["lid"].Name)
    lid = designs.make_body(doc, lid.removeSplitter(), "Screwed")
    designs.set_material(lid, "abs")
    doc.recompute()
    sim.add_item(study, "load", "vent", [(lid, designs.face_of(lid, lambda f: f.CenterOfMass.z > 39.9))])
    found = cooling.plan(study).case.vents[0]
    expect("nearly shut", found.free < 0.005 and found.loss > 1e5, "%s %s" % (found.free, found.loss))
    expect("and said", any("% of it is open as drawn" in t for _l, t in sim.precheck(study)), str(sim.precheck(study)))


@case
def fans_way():
    """The arrow points where the solver's fan blows, also from the very middle of the case and in a turned design."""
    for turn in (None, App.Rotation(V(0, 0, 1), 30.0)):
        for at in (59.0, 20.0, 100.0):
            doc, parts = new(turn=turn)
            wall = Part.makeBox(2, 76, 36, V(at, 2, 2)).cut(Part.makeCylinder(10, 4, V(at - 1, 40, 28), V(1, 0, 0)))
            if turn is not None:
                wall.transformShape(turn.toMatrix(), True)
            wall = designs.make_body(doc, wall, "Partition")
            designs.set_material(wall, "abs")
            doc.recompute()
            study = study_of(doc, parts)
            sim.add_item(study, "load", "fan", [(wall, designs.round_hole(wall))], {"flow": 3.0})
            for flip in (False, True):
                sim.update_item(sim.items(study, "load")[-1], opts={"flip": flip})
                made = cooling.plan(study)
                fan, opening = made.case.fans[0], list(made.openings.values())[0][1]
                blows = V(*made.turn[fan.axis]) * float(fan.way)
                near("turn %s, at %g, flip %s" % (turn, at, flip), cooling.fan_way(study, opening, flip).dot(blows), 1.0, 1e-9)
            App.closeDocument(doc.Name)


@case
def out_of_date():
    """Results of another design are never green: not in the window, the legend, the panel or Claude's answer."""
    from fission180.ai.actions import cooling_actions
    from fission180.ai.actions import simulate_actions  # noqa: F401 (registers the tools)

    doc, parts = new(vents=True)
    study = study_of(doc, parts, power=1.0)
    sim.solve(study, timeout=300)
    expect("green first", simulation_results.verdict(study)[0] == "above", str(simulation_results.verdict(study)))
    doc.openTransaction("warmer")
    sim.update_item(sim.items(study, "load")[0], opts={"power": 4.0})
    doc.commitTransaction()
    state, head, words = simulation_results.verdict(study)
    expect("then grey, and said first", state == "none" and head == cooling_core.OUT_OF_DATE, "%s %s" % (state, head))
    expect("the old words after it", words and words[0].startswith("Before the change: Every part"), str(words[:2]))
    expect("the legend", simulation_results.short_verdict(study, None, None) == ("none", cooling_core.STATES["stale"]))
    done = cooling.shown_of(study)
    expect("the window", cooling_core.sentences(done)[0] == head and {s for s, _c in cooling_core.table_rows(done)["parts"]} <= {"stale", "none"},
           str(cooling_core.table_rows(done)))
    told = {p["body"]: p for p in cooling_actions.results(study, sim.summary(study))["cooling"]["parts"]}
    expect("Claude", told["Chip"]["judged"] == cooling_core.STATES["stale"], str(told["Chip"]))
    doc.undo()
    expect("undone: green again", simulation_results.verdict(study)[0] == "above", str(simulation_results.verdict(study)))


@case
def two_at_once():
    """Two studies of one design and one of another solved side by side: each has its own numbers."""
    doc, parts = new(vents=True)
    studies = [study_of(doc, parts, power=1.0)]
    other, more = new(vents=True, fan=True)
    studies += [study_of(doc, parts, power=3.0), study_of(other, more, power=2.0)]
    jobs = [sim.Job(s) for s in studies]
    end = time.monotonic() + 300  # (a number of rounds ran out before the solvers did on a quick machine)
    while [j for j in jobs if j.poll() == "running"] and time.monotonic() < end:
        time.sleep(0.01)
    expect("all done", [j.state for j in jobs] == ["done"] * 3, str([(j.state, j.message) for j in jobs]))
    for study, power in zip(studies, (1.0, 3.0, 2.0)):
        chip = [p for p in cooling.cooling_of(study)["parts"] if p["label"] == "Chip"][0]
        near("its own heat", chip["power"], power)
        sim.solve(study, timeout=300)
        alone = [p for p in cooling.cooling_of(study)["parts"] if p["label"] == "Chip"][0]
        near("the same as alone", chip["highest"], alone["highest"], 1e-9)
        expect("up to date", not sim.out_of_date(study))
    expect("one run each", len([o for o in doc.Objects if o.TypeId == "Fem::FemAnalysis"]) == 2,
           str([o.Name for o in doc.Objects if o.TypeId == "Fem::FemAnalysis"]))


@case
def ai_options():
    """What Claude leaves unsaid is understood or refused, never dropped: a data sheet's fan, a limit, yes and no."""
    from Fission180Tests.headless.ai_cam_sim_check import call, data

    designs.by_ai(call)
    chip, hole = [{"body": "Chip"}], [{"face": {"type": "cylinder", "radius": 12, "count": 1}, "of": "Case"}]

    def items():
        return {i["label"]: i["options"] for i in data(call("study_setup"))["items"]}

    before = set(items())

    def add(kind, on, opts, **more):
        text = call("add_load", dict({"kind": kind, "on": on, "options": opts}, **more))
        expect("made", "Done" in text, text)
        (label,) = set(items()) - before
        found = items()[label]
        call("edit_study_item", {"item": label, "delete": True})
        return found

    found = add("fan", hole, {"free_flow": 4, "stall": 10})
    expect("a data sheet's fan", found["given"] == "curve" and found["free_flow"] == 4, str(found))
    expect("a limit is a limit", add("part_heat", chip, {"power": 2, "limit": 60})["limited"] is True)
    expect("flip in options", add("fan", hole, {"flow": 3, "flip": True})["flip"] is True)
    expect("flip beside them", add("fan", hole, {"flow": 3}, flip=True)["flip"] is True)
    expect("a vent as drawn", add("vent", [{"face": {"normal": [1, 0, 0], "count": 1, "at": {"axis": "x", "value": "max"}}, "of": "Case"}], {}).get("free") is None)
    for kind, on, opts in (("fan", hole, {"free_flow": 4}), ("fan", hole, {"flow": 3, "free_flow": 4, "stall": 10}),
                           ("fan", hole, {"given": "flow", "free_flow": 4, "stall": 10}), ("fan", hole, {"flow": 3, "flip": "false"}),
                           ("fan", hole, {"flow": "3 CFM"}), ("part_heat", chip, {"power": 2, "limited": "no", "limit": 50}),
                           ("part_heat", chip, {"power": 2, "limited": False, "limit": 50}), ("part_heat", chip, {"power": 2, "watts": 4})):
        call("add_load", {"kind": kind, "on": on, "options": opts}, fails=True)
    expect("nothing was made of those", set(items()) == before, str(items()))
    call("edit_study_item", {"item": "Fan 1", "options": {"free_flow": 5, "stall": 12}})
    expect("edited to a data sheet's", items()["Fan 1"]["given"] == "curve", str(items()["Fan 1"]))
    call("edit_study_item", {"item": "Fan 1", "options": {"stall": 14}})
    call("edit_study_item", {"item": "Fan 1", "options": {"flip": "no"}}, fails=True)
    expect("one of its values", items()["Fan 1"]["stall"] == 14 and items()["Fan 1"]["free_flow"] == 5, str(items()["Fan 1"]))


@case
def inches():
    """An inch design reads and says inches, °F, BTU/h and CFM."""
    from fission180 import simulation_setup_core as setup

    units = setup.unit_set("in")
    text = setup.describe("load", "fan", {"flow": 16.9901082}, units)
    expect("CFM", text == "Fan 10 CFM", text)
    text = setup.describe("load", "part_heat", {"power": 0.29307107, "limited": True, "limit": 100.0}, units)
    expect("BTU/h", text == "Heat Source 1 BTU/h, at most 212 °F", text)
    near("typed", setup.parse_quantity("10 CFM", "airflow"), 16.99, 0.01)
    near("typed", setup.parse_quantity("5 l/s", "airflow"), 18.0, 1e-9)
    words = cooling_core.sentences(
        {"converged": True, "parts": [{"label": "U1", "highest": 100.0, "limit": 90.0, "state": "over", "unsure": 1.0}],
         "balance": {"made": 1.0}, "fans": [], "vents": []}, units)
    expect("°F", "212 °F, 18 °F over its limit of 194 °F" in words[0], str(words))


def main():
    designs.switch_on()
    cooling_stub.install()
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
                print("setup ok %s" % function.__name__, flush=True)
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nsetup done %d" % done, flush=True)
    if BAD:
        sys.exit(1)
