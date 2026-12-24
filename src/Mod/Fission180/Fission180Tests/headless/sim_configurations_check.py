# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which size is strong enough: a study solved for every configuration of its design
(fission180/simulation_configurations.py, docs/fission180/dev/briefs/track-together.md, part 1). Every
row is held against a textbook formula (a cantilever, its own frequency, Euler's column, a heated
bar, a bar that grows) and against a design built afresh with the row's values; then what a person
does with it: Cancel, a row that cannot be built, Undo, a changed value, Save and open, inches, two
bodies, a component, load cases. With the AI connector's tools and the engine the window uses.
Real FreeCAD with Gmsh and CalculiX, no window; run by unit/test_sim_configurations_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "sizes BAD <what>" for what is wrong and "sizes
done <n>"."""

import csv
import json
import math
import os
import random
import traceback

import FreeCAD as App

from fission180 import simulation as sim
from fission180 import simulation_configurations as sizes
from Fission180Tests.headless import configurations_matrix_check as m

_count = [0]
CASES = []


def case(function):
    CASES.append(function)
    return function


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("\nsizes BAD %s %s" % (what, detail), flush=True)
    return ok


def near(what, formula, found, tolerance=3.0):
    """found against formula, tolerance in %."""
    off = 100.0 * (found - formula) / formula if formula and found is not None else 0.0
    print("| %s | %.5g | %s | %+.2f %% |" % (what, formula, found, off), flush=True)
    return check(found is not None and abs(off) <= tolerance, what, "%s is not %s" % (found, formula))


def at(x=0, y=0, z=0, of=None):
    pick = {"face": {"normal": [x, y, z], "count": 1}}
    return [dict(pick, of=m.body(of).Name) if of else pick]


def study_now():
    return sim.studies(App.ActiveDocument)[-1]


def solved(**args):
    """{configuration: row} as the tool answers it, and its sentence."""
    text = m.call("solve_configurations", **args)
    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    said = text.replace(text[text.index("{"):text.rindex("}") + 1], "")
    return {r["configuration"]: r for r in data["configurations"]}, said


def files_left(doc):
    folder = os.path.dirname(doc.FileName) if doc.FileName else None
    return [f for f in os.listdir(folder) if f.startswith(".fission180")] if folder else []


def bar(name, length="100 mm", wide=10, deep="10 mm", material="steel", column="deep"):
    """A bar along X on the ground, its length and depth user parameters, `column` one of the
    configuration table's columns."""
    m.new(name)
    m.call("set_parameter", name="long", value=length)
    m.call("set_parameter", name="deep", value=deep)
    outline = m.sketch([{"rect": [0, 0, "long", wide]}])
    m.call("extrude", profile=outline, distance="deep", name="Bar")
    m.call("physical_material", body=m.body("Bar").Name, material=material)
    if column:
        m.edit("create")
        m.edit("add_columns", columns=[{"kind": "parameter", "target": column}])
        m.edit("rename", configuration=m.table()["configurations"][0]["name"], name="First")


def cantilever(name="Beam", force=100, **more):
    bar(name, **more)
    m.call("create_study", name="Bend")
    m.call("add_constraint", kind="fixed", on=at(-1))
    m.call("add_load", kind="force", on=at(1), magnitude=force, direction="vector", vector=[0, 0, -1])


def steel(study=None):
    study = study or study_now()
    return sim.study_material(study, sim.study_bodies(study)[0])[1]


def timoshenko(high, props, force=100.0, length=100.0, wide=10.0):
    young, nu = props["youngs_mpa"], props["poisson"]
    inertia, area = wide * high**3 / 12, wide * high
    return force * length**3 / (3 * young * inertia) + force * length / (
        5.0 / 6 * young / (2 * (1 + nu)) * area
    )


# -- against the formulas ----------------------------------------------------------------------
@case
def bending():
    """A beam 10 mm wide and 100 mm long under 100 N, 10, 20 and 5 mm deep."""
    cantilever()
    m.edit("add", name="Deep", values={"deep": 20})
    m.edit("add", name="Flat", values={"deep": 5})
    rows, said = solved(target=2)
    props = steel()
    for name, high in (("First", 10.0), ("Deep", 20.0), ("Flat", 5.0)):
        row = rows[name]
        near("beam %g deep, mass (kg)" % high, 10 * 100 * high * props["density"] * 1e-9, row["mass_kg"], 0.01)
        near("beam %g deep, movement (mm)" % high, timoshenko(high, props), row["max_movement_mm"], 2.0)
        stress = 100.0 * 100 * 6 / (10 * high**2)
        near("beam %g deep, stress (MPa)" % high, stress, row["max_stress_mpa"], 8.0)
        near("beam %g deep, safety" % high, props["yield_mpa"] / stress, row["safety_factor"], 8.0)
    check([r["worst"] for r in rows.values()] == [False, False, True], "beam: the flat one is the worst", rows)
    check([r["good_enough"] for r in rows.values()] == [True, True, False], "beam: good enough", rows)
    check("the lightest of them is First" in said and "Too weak: Flat" in said, "beam: said", said)
    fresh("beam", {"First": "10 mm", "Deep": "20 mm", "Flat": "5 mm"}, rows)


def fresh(what, values, rows):
    """The same numbers from designs without a table, built with each row's depth."""
    front = App.ActiveDocument.Name
    for name, deep in values.items():
        cantilever("Fresh", deep=deep, column=None)
        done = sim.solve(study_now(), timeout=600)["stats"]
        row = rows[name]
        near("%s %s: stress as built afresh" % (what, name), done["von_mises"]["max"], row["max_stress_mpa"], 0.05)
        near("%s %s: movement as built afresh" % (what, name), done["displacement"]["max"], row["max_movement_mm"], 0.05)
        App.closeDocument(App.ActiveDocument.Name)
        App.setActiveDocument(front)


@case
def own_frequency():
    """A clamped bar 20 mm wide, 200 mm long: the lower of its two ways to swing, so 40 mm deep
    it is no longer the depth that counts."""
    bar("Reed", length="200 mm", wide=20)
    for deep in (5, 40):
        m.edit("add", name="D%d" % deep, values={"deep": deep})
    m.call("create_study", type="modal")
    m.call("add_constraint", kind="fixed", on=at(-1))
    m.call("study_settings", modes=2)
    rows, said = solved()
    props = steel()
    for name, deep in (("First", 10.0), ("D5", 5.0), ("D40", 40.0)):
        soft = min(20 * deep**3, deep * 20**3) / 12
        hz = 1.8751**2 / (2 * math.pi * 200.0**2) * math.sqrt(
            props["youngs_mpa"] * soft / (props["density"] * 1e-12 * 20 * deep)
        )
        near("reed %g deep, lowest frequency (Hz)" % deep, hz, rows[name]["lowest_frequency_hz"], 2.5)
    check(rows["D5"]["worst"] and "lowest frequency has D5" in said, "reed: the worst one", said)
    rows, said = solved(solve=False, target=150)
    check(rows["First"]["good_enough"] and not rows["D5"]["good_enough"], "reed: at least 150 Hz", said)


@case
def column():
    """Euler's column, clamped below, free above, under 1000 N."""
    bar("Column", length="200 mm", wide=10, deep="5 mm")
    for deep in (8, 10):
        m.edit("add", name="D%d" % deep, values={"deep": deep})
    m.call("create_study", type="buckling")
    m.call("add_constraint", kind="fixed", on=at(-1))
    m.call("add_load", kind="force", on=at(1), magnitude=1000, direction="vector", vector=[-1, 0, 0])
    rows, said = solved()
    for name, deep in (("First", 5.0), ("D8", 8.0), ("D10", 10.0)):
        load = math.pi**2 * steel()["youngs_mpa"] * 10 * deep**3 / 12 / (4 * 200.0**2)
        near("column %g deep, load factor" % deep, load / 1000, rows[name]["load_factor"], 2.0)
    check(rows["First"]["worst"] and "buckles under these loads" not in said, "column: said", said)
    check("D8, D10 reach a load factor of 3; the lightest of them is D8" in said, "column: the answer", said)


@case
def heated_bar():
    """5 W into one end of a bar 10 x 10 mm, the other end kept at 20 degrees."""
    bar("Heater", length="50 mm", column="long")
    for long in (100, 200):
        m.edit("add", name="L%d" % long, values={"long": long})
    m.call("create_study", type="thermal")
    m.call("add_load", kind="heat_source", on=at(-1), magnitude=5)
    m.call("add_load", kind="applied_temperature", on=at(1), options={"temperature": 20})
    rows, said = solved(target=100)
    for name, long in (("First", 0.05), ("L100", 0.1), ("L200", 0.2)):
        near("bar %g m, hottest (C)" % long, 20 + 5 * long / (steel()["conductivity"] * 1e-4),
             rows[name]["hottest_c"], 1.0)
        near("bar %g m, coldest (C)" % long, 20.0, rows[name]["coldest_c"], 0.1)
    check("Too hot: L100" in said and "First stays below 100" in said, "heated bar: said", said)


@case
def growing_bar():
    """Heated by 80 degrees and free to grow: alpha L dT, for two lengths and two materials."""
    bar("Grow", column="long")
    m.edit("add_columns", columns=[{"kind": "material", "target": m.body("Bar").Name}])
    stuff = [c["id"] for c in m.table()["columns"] if c["kind"] == "material"][0]
    m.edit("add", name="Long", values={"long": 200})
    m.edit("add", name="Light", values={"long": 100, stuff: "Aluminium"})
    m.call("create_study", type="thermal_stress")
    sim.set_settings(study_now(), {"stress_free": 20.0})  # (25 degrees unless it is said)
    for normal in ((-1, 0, 0), (0, -1, 0), (0, 0, -1)):
        m.call("add_constraint", kind="frictionless", on=at(*normal))
    m.call("add_load", kind="applied_temperature", on=at(-1) + at(1), options={"temperature": 100})
    rows, said = solved()
    for name, long, alpha, density in (
        ("First", 100, 12e-6, 7900),
        ("Long", 200, 12e-6, 7900),
        ("Light", 100, 23.1e-6, 2700),
    ):
        # (the corner that moves most goes along all three axes)
        grown = alpha * 80 * math.sqrt(long**2 + 10**2 + 10**2)
        near("%s, grown (mm)" % name, grown, rows[name]["max_movement_mm"], 0.5)
        near("%s, mass (kg)" % name, long * 100 * density * 1e-9, rows[name]["mass_kg"], 1.0)
        near("%s, hottest" % name, 100.0, rows[name]["hottest_c"], 0.1)


# -- what a person does with it ----------------------------------------------------------------
@case
def undone_saved_changed():
    """The design is left alone; what is out of date is said of each row by itself."""
    cantilever("Kept")
    m.edit("add", name="Deep", values={"deep": 20})
    m.edit("add", name="Gone", values={"deep": 0})
    m.edit("add", name="Extra", values={"deep": 12})
    m.edit("activate", configuration="Deep")
    doc = m.reopened("Kept")
    study, before = study_now(), (doc.UndoCount, list(doc.UndoNames), list(App.listDocuments()))
    rows, said = solved()
    check((doc.UndoCount, list(doc.UndoNames), list(App.listDocuments())) == before,
          "nothing to undo, nothing left open", (doc.UndoNames, App.listDocuments()))
    check(files_left(doc) == [], "no file left beside the design", files_left(doc))
    check(App.ActiveDocument is doc, "the design is the active one")
    check(m.table()["configurations"][1]["active"], "Deep is still the active one", m.table())
    near("Deep: the volume as before", 100 * 10 * 20, m.volume("Bar"), 0.0001)
    check("cannot" in rows["Gone"]["status"].lower() or "fails" in rows["Gone"]["status"], "the reason", rows["Gone"])
    check("Not solved: Gone" in said, "the row that fails is named", said)
    check(sim.summary(study) == {}, "the study's own result is not touched", sim.summary(study))
    states = lambda: {r["name"]: (r["state"], r["fresh"]) for r in sizes.check(study_now()) if r.get("state")}
    true = {"First": ("done", True), "Deep": ("done", True), "Gone": ("failed", True), "Extra": ("done", True)}
    check(states() == true, "all true", states())
    # another configuration active: nothing changes
    m.edit("activate", configuration="First")
    check(states() == true, "true whichever is active", states())
    # one row's value
    m.edit("set", configuration="Extra", values={"deep": 13})
    check(states() == dict(true, Extra=("done", False)), "only the changed one is out of date", states())
    m.call("undo")
    check(states() == true, "undone: true again", states())
    # a failing row is repaired
    m.edit("set", configuration="Gone", values={"deep": 6})
    check(states()["Gone"] == ("failed", False), "a repaired row is out of date", states())
    rows, said = solved(configurations=["Gone"])
    check(rows["Gone"]["status"] == "Solved" and rows["Extra"]["status"] == "Solved", "the others are kept", rows)
    near("Gone, repaired: movement", timoshenko(6.0, steel()), rows["Gone"]["max_movement_mm"], 2.0)
    # the study itself
    load = [i for i in sim.items(study_now()) if "orce" in i.Label][0]
    m.call("edit_study_item", item=load.Name, magnitude=150)
    check(all(not f for _s, f in states().values()), "another load: all out of date", states())
    rows, said = solved(solve=False)
    check("Every result is out of date" in said, "said", said)
    check(all(r["out_of_date"] for r in rows.values()), "each of them", rows)
    m.call("edit_study_item", item=load.Name, magnitude=100)
    check(all(f for _s, f in states().values()), "the load as before: all true", states())
    # renamed, deleted, saved and opened
    m.edit("rename", configuration="Extra", name="Twelve")
    m.edit("delete", configuration="Gone")
    m.reopened("Kept")
    want = {"First": ("done", True), "Deep": ("done", True), "Twelve": ("done", True)}
    check(states() == want, "renamed, deleted, saved, opened", states())
    m.call("suppress_step", step=m.last("PartDesign::Pad"))
    check(states()["First"] == ("done", False), "a step suppressed: out of date", states())
    rows, said = solved()
    check(all("Could not be solved" in r["status"] for r in rows.values()), "no body: said for each", rows)
    check(said.count("None could be solved.") == 1, "said once", said)


@case
def stopped():
    """Cancel, before and in the middle: what is done stays, the rest as it was."""
    cantilever("Stopped")
    for deep in (12, 14):
        m.edit("add", name="D%d" % deep, values={"deep": deep})
    doc, study = App.ActiveDocument, study_now()
    names = list(App.listDocuments())
    run = sizes.Run(study)
    run.cancel()
    check(run.wait() == "cancelled" and not sizes.kept(study)["rows"], "cancelled at once", run.message)
    run = sizes.Run(study)
    seen = []
    while run.poll() == "running":
        seen.append(run.progress)
        check(App.ActiveDocument is doc, "the design stays in front") if App.ActiveDocument is not doc else None
        if run.number == 2 and run.job is not None:
            run.cancel()
    check(run.state == "cancelled" and run.solved == ["First"], "cancelled in the second", (run.state, run.solved))
    check(seen == sorted(seen), "the progress only goes up", seen[:5])
    check(list(App.listDocuments()) == names, "no copy left open", App.listDocuments())
    kept = [r["name"] for r in sizes.rows(study) if r.get("state")]
    check(kept == ["First"], "the first one is kept", kept)
    run = sizes.Run(study)
    run.wait(timeout=0.001)
    check(run.state == "cancelled" and "longer than" in run.message, "too slow", run.message)
    # an error in the middle of it
    original = sizes._numbers
    sizes._numbers = lambda study: 1 / 0
    try:
        sizes.solve(study)
        check(False, "an error is told")
    except sim.SimulationError as exc:
        check("division" in str(exc), "an error is told", exc)
    finally:
        sizes._numbers = original
    check(list(App.listDocuments()) == names, "no copy left open after an error", App.listDocuments())
    rows, said = solved()
    check([r["status"] for r in rows.values()] == ["Solved"] * 3, "and then all of them", rows)
    # the design closed while it is solved
    run = sizes.Run(study)
    for _i in range(3):
        run.poll()
    App.closeDocument(doc.Name)
    run.wait()
    check(run.state == "failed" and "closed" in run.message, "its design was closed", run.message)
    check(not App.listDocuments(), "nothing left open", App.listDocuments())


@case
def refusals():
    m.new("Plain")
    m.refused("no simulation study", "no study", "solve_configurations")
    cantilever("Table", column=None)
    m.refused("has no configurations", "no table", "solve_configurations")
    check("Create Configured Design" in sizes.problem(App.ActiveDocument), "what to do")
    m.edit("create")
    m.refused("not been solved", "nothing to read", "solve_configurations", solve=False)
    m.refused("Wide", "no such configuration", "solve_configurations", configurations=["Wide"])
    for wrong in (0, -2):
        m.refused("above 0", "a target of %s" % wrong, "solve_configurations", target=wrong)
    m.refused("does not exist", "no folder", "solve_configurations", csv=os.path.join(m.FOLDER, "missing", "all.csv"))
    # one row alone: nothing is the worst of one
    path = os.path.join(m.FOLDER, "=sum(1).csv")
    rows, said = solved(csv=path)
    check([r["worst"] for r in rows.values()] == [False], "one row alone", rows)
    m.HOST.allow_overwrite = False
    m.refused("already", "a file that is there", "solve_configurations", solve=False, csv=path)
    m.call("solve_configurations", solve=False, csv=path, overwrite=True)
    with open(path, encoding="utf-8-sig", newline="") as handle:
        read = list(csv.reader(handle))
    check(read[0][0] == "Configuration" and read[0][1] == "Mass (kg)", "the file's head", read)
    check(len(read) == 2 and abs(float(read[1][1]) - 0.079) < 1e-6 and read[1][-1] == "Solved: strong enough", "the file", read)


@case
def formula_names():
    """A configuration called like a formula does not run in a spreadsheet; its values are there."""
    cantilever("Csv")
    m.edit("add", name="=1+1", values={"deep": 20})
    path = os.path.join(m.FOLDER, "values.csv")
    solved(csv=path)
    with open(path, encoding="utf-8-sig", newline="") as handle:
        read = list(csv.reader(handle))
    check(read[0][:3] == ["Configuration", "deep", "Mass (kg)"], "the head", read[0])
    check([r[0] for r in read[1:]] == ["First", "'=1+1"], "no formula", read)
    check([r[1] for r in read[1:]] == ["10 mm", "20 mm"], "the values", read)


@case
def lost_face():
    """The loaded face goes away in one configuration: that row says so, the others are solved."""
    cantilever("Lost")
    outline = m.sketch([{"rect": [80, -5, 120, 30]}], name="Notch")
    m.call("extrude", profile=outline, distance=50, direction="symmetric", operation="cut", name="Notch")
    cut = m.last("PartDesign::Pocket")
    m.call("suppress_step", step=cut)
    m.edit("add_columns", columns=[{"kind": "suppress", "target": cut}])
    column = [c["id"] for c in m.table()["columns"] if c["kind"] == "suppress"][0]
    m.edit("add", name="Short", values={column: False})
    rows, said = solved()
    check(rows["First"]["status"] == "Solved", "the whole one", rows)
    print("lost face:", rows["Short"], flush=True)
    if rows["Short"]["status"] == "Solved":  # (found again at the new end: then the beam is 80 long)
        near("80 mm long: movement", timoshenko(10.0, steel(), length=80.0), rows["Short"]["max_movement_mm"], 3.0)
    else:
        check("Could not be solved" in rows["Short"]["status"], "why", rows["Short"])


@case
def inches():
    """The table in an inch design: pounds and psi, the numbers of the tool stay kg and MPa."""
    cantilever("Inch")
    m.edit("add", name="Deep", values={"deep": 20})
    m.call("design_units", units="in")
    path = os.path.join(m.FOLDER, "inch.csv")
    rows, _said = solved(csv=path)
    near("inch design, mass (kg)", 0.079, rows["First"]["mass_kg"], 0.01)
    with open(path, encoding="utf-8-sig", newline="") as handle:
        read = list(csv.reader(handle))
    print("inches:", read, flush=True)
    near("mass (lb)", 0.079 / 0.45359237, float(read[1][2]), 0.1)
    units = " ".join(read[0])
    check("lb" in units and "in)" in units, "the head's units", read[0])


@case
def two_bodies_in_a_component():
    """A bar and a block on it, in a component: the mass of both; two load cases, the worst told."""
    cantilever("Two")
    m.edit("add", name="Deep", values={"deep": 20})
    study = study_now()
    m.call("load_case", action="new", name="Heavy")
    m.call("load_case", action="activate", load_case="Heavy")
    m.call("add_constraint", kind="fixed", on=at(-1))
    m.call("add_load", kind="force", on=at(1), magnitude=400, direction="vector", vector=[0, 0, -1])
    rows, said = solved()
    print("cases:", rows, flush=True)
    for name, high in (("First", 10.0), ("Deep", 20.0)):
        near("%s, the heavier case" % name, 4 * timoshenko(high, steel()), rows[name]["max_movement_mm"], 2.0)
        check("worst in Heavy" in rows[name]["status"], "the case is named", rows[name])
    check(sim.active_case(study) == sim.active_case(study_now()), "the active case stays")
    App.closeDocument(App.ActiveDocument.Name)
    cantilever("Both")
    outline = m.sketch([{"rect": [0, 30, 50, 40]}], name="Second")
    m.call("extrude", profile=outline, distance="deep", operation="new_body", name="Second")
    m.call("physical_material", body=m.body("Second").Name, material="aluminium_6061")
    m.edit("add", name="Deep", values={"deep": 20})
    m.call("components_from_bodies", bodies=[m.body("Second").Name])
    m.call("create_study", name="Both")
    m.call("add_constraint", kind="fixed", on=at(-1, of="Bar") + at(-1, of="Second"))
    m.call("add_load", kind="force", on=at(1, of="Bar"), magnitude=100, direction="vector", vector=[0, 0, -1])
    rows, said = solved()
    aluminium = sim.study_material(study_now(), m.body("Second"))[1]["density"]
    for name, high in (("First", 10.0), ("Deep", 20.0)):
        near("%s, two bodies: mass" % name, (100 * 10 * high * 7900 + 50 * 10 * high * aluminium) * 1e-9,
             rows[name]["mass_kg"], 0.5)
        near("%s, two bodies: movement" % name, timoshenko(high, steel()), rows[name]["max_movement_mm"], 2.0)


@case
def any_order():
    """Six configurations with a size, a hole switched off, a material and a load's own size:
    whatever the order they are solved in, the numbers are the same and all are still true. (To
    0.01 %: a sketch's corner is off by 1e-15 mm, another one by every way it came there, and Gmsh
    then cuts the part another way: 130.62386 or 130.62957 MPa for one and the same part.)"""
    cantilever("Order")
    outline = m.sketch([{"circle": [50, 5, "deep / 5"]}], name="Hole")
    m.call("extrude", profile=outline, distance=100, direction="symmetric", operation="cut", name="Hole")
    hole = m.last("PartDesign::Pocket")
    m.edit("add_columns", columns=[
        {"kind": "suppress", "target": hole},
        {"kind": "material", "target": m.body("Bar").Name},
        {"kind": "parameter", "target": "long"},
    ])
    by = {c["kind"] + c["name"]: c["id"] for c in m.table()["columns"]}
    no_hole = [i for k, i in by.items() if k.startswith("suppress")][0]
    stuff = [i for k, i in by.items() if k.startswith("material")][0]
    m.edit("add", name="Whole", values={no_hole: True})
    m.edit("add", name="Light", values={stuff: "Aluminium"})
    m.edit("add", name="Long", values={"long": 150})
    m.edit("add", name="Deep", values={"deep": 16, no_hole: True, stuff: "Aluminium"})
    m.edit("add", name="Little", values={"deep": 8, "long": 60})
    study = study_now()
    ids = [r["id"] for r in sizes.rows(study)]
    first, chance = None, random.Random(7)
    for _turn in range(4):
        chance.shuffle(ids)
        for some in (ids[:2], ids[2:]):
            sizes.solve(study, some)
        found = {r["name"]: r["numbers"] for r in sizes.rows(study)}
        first = first or found
        same = all(
            abs(found[n][k] - v) <= 1e-4 * abs(v) for n, row in first.items() for k, v in row.items()
        )
        check(same and len(found) == 6, "the order %s changes nothing" % ids, (first, found))
        sizes._FRESH.clear()
        fresh = {r["name"]: r["fresh"] for r in sizes.check(study)}
        check(all(fresh.values()), "all still true after the order %s" % ids, fresh)
    near("Whole: movement", timoshenko(10.0, steel()), first["Whole"]["movement"], 2.0)
    near("Long: 1.5^3 as far as First", 1.5**3, first["Long"]["movement"] / first["First"]["movement"], 3.0)


@case
def noise_is_no_change():
    """A size reached by other ways leaves other rounding noise in the sketch: the fingerprint
    does not see it, also where a corner lies on the edge between two roundings (1/32 in), but it
    sees a real change of 0.001 mm; what was solved before 2026-12-24 or 2026-12-23 stays in date."""
    for long in (150, 0.79375 * 120, 12.34565 * 5):
        cantilever("Noise", length="%.12g mm" % long, column=None)
        study = study_now()
        sim.solve(study, timeout=600)
        marks, chance = {sim.signature(study)}, random.Random(3)
        for _turn in range(12):
            for other in chance.sample([100, 60, 120, 33.3], 2):
                m.call("set_parameter", name="long", value="%g mm" % other)
            check(sim.out_of_date(study), "%g mm: another length is a change" % long)
            m.call("set_parameter", name="long", value="%.12g mm" % long)
            marks.add(sim.signature(study))
        check(len(marks) == 1, "%g mm: one fingerprint, whatever the way" % long, marks)
        check(not sim.out_of_date(study), "%g mm: still in date" % long)
        for before in sim._fingerprint(study)[2:0:-1]:
            sim._save(study, "Fission180SimResult", dict(sim.summary(study), signature=before))
            check(not sim.out_of_date(study), "%g mm: solved before the change" % long)
        m.call("set_parameter", name="long", value="%.12g mm" % (long + 0.001))
        check(sim.out_of_date(study), "%g mm: 0.001 mm more is a change" % long)
        App.closeDocument(App.ActiveDocument.Name)
    m.new("End")


@case
def the_same_on_both_sides():
    """Changes that keep volume, area, box, faces and the middle: two holes moved apart, two holes turned about the middle, in
    one body or in one of two pieces; as the only body, in a moved component, and after saving and opening. (No solve.)"""
    import tempfile

    import Part

    from .sim_benchmarks import make_body, one_face

    def plate(off, more=False, across=False):
        out = Part.makeBox(100, 100, 10)
        for side in (-off, off):
            at = App.Vector(50, 50 + side, 0) if across else App.Vector(50 + side, 50, 0)
            out = out.cut(Part.makeCylinder(5, 10, at))
        return Part.makeCompound([out, Part.makeBox(5, 5, 5, App.Vector(200, 0, 0))]) if more else out

    for words, kind in (("one solid", {}), ("two solids", {"more": True}), ("in a component", {})):
        doc = App.newDocument("Sides")
        body = make_body(doc, plate(10, **kind), "Plate")
        if words == "in a component":
            part = doc.addObject("App::Part", "Comp")
            part.addObject(body)
            part.Placement = App.Placement(App.Vector(50, 60, 70), App.Rotation(App.Vector(1, 2, 3), 35))
            doc.recompute()
        study = sim.create_study(doc, "static_stress", None, [body])
        sim.add_item(study, "constraint", "fixed", [(body, one_face(body, lambda f: abs(f.CenterOfMass.x) < 1e-6))])
        now, meshes = sim._fingerprint(study), sim._mesh_signatures(study)
        # (the two older ways differ only in how they round: for a plain plate they can be the same)
        check(len(now) == len(meshes) == 3 and now[0] not in now[1:] and meshes[0] not in meshes[1:],
              "%s: now, and two older ways" % words)
        for other, shape in (("20 mm apart to 76", plate(38, **kind)), ("0.02 mm apart", plate(10.01, **kind)),
                             ("turned a quarter", plate(10, across=True, **kind))):
            body.BaseFeature.Shape = shape
            doc.recompute()
            check(not sim.same_signature(study, now[0]) and sim.mesh_signature(study) != meshes[0], "%s, %s: a change" % (words, other))
        body.BaseFeature.Shape = plate(10, **kind)
        doc.recompute()
        check(sim._fingerprint(study) == now and sim._mesh_signatures(study) == meshes, "%s: back as it was, one fingerprint" % words)
        path, name = os.path.join(tempfile.mkdtemp(), "sides.FCStd"), study.Name
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        check(sim._fingerprint(doc.getObject(name)) == now, "%s: saved and opened, one fingerprint" % words)
        App.closeDocument(doc.Name)


@case
def not_the_front_design():
    """Another design is in front, and a study is cloned: its table is its own."""
    cantilever("Back")
    m.edit("add", name="Deep", values={"deep": 20})
    study = study_now()
    m.new("Front")
    front = App.ActiveDocument
    run = sizes.solve(study)
    check(run.solved == ["First", "Deep"] and App.ActiveDocument is front, "the front one stays", run.solved)
    check(front.UndoCount == 0, "nothing to undo in it", front.UndoNames)
    App.setActiveDocument(study.Document.Name)
    twin = sim.clone_study(study)
    check(not sizes.kept(twin)["rows"], "a clone starts without a table", sizes.kept(twin))
    names = [r["name"] for r in sizes.rows(study) if r.get("state")]
    check(names == ["First", "Deep"], "the first keeps its own", names)


def main():
    only = os.environ.get("FISSION180_PARTS", "").split()
    for step in CASES:
        if only and step.__name__ not in only:
            continue
        m.HOST.allow_overwrite = False
        try:
            step()
        except Exception as exc:
            traceback.print_exc()
            check(False, step.__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("sizes done %d" % _count[0], flush=True)
