# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling around its solver, in real FreeCAD without a window: the openings found from
clicks, the design as the solver's case, the pre-check's sentences, the job with a quick stand-in for
the solver (cooling_stub.py), the results kept, saved, reopened, cloned, undone, out of date.
Run by unit/test_cooling_freecad.py. Prints "setup BAD <what>" for what is wrong and "setup done <n>"."""

import os
import tempfile
import traceback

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


def bad(text):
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
               (len(said) == 1 and said[0][0] == "warning" and "gap between" in said[0][1]) if wanted else said == [], str(said))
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
        try:
            function()
            done += 1
            print("setup ok %s" % function.__name__, flush=True)
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nsetup done %d" % done, flush=True)
