# SPDX-License-Identifier: LGPL-2.1-or-later
"""Load cases and adaptive mesh refinement in the study types besides Static Stress: every load case
gives what a study with only that case gives (and its formula), and refining the mesh comes nearer to
the formula. Real FreeCAD, no window; run by unit/test_sim_studies_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "cases BAD <what>" for what is wrong and
"cases done <n>". CASES_ONLY="..." runs only those."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_results as results_data
from fission180 import simulation_studies_core as rules
from Fission180Tests.headless.sim_benchmarks import make_body, material
from Fission180Tests.headless.sim_heat_check import at_x, box, load

V = App.Vector
CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\ncases BAD %s" % text, flush=True)


def check(name, formula, found, tolerance=1.0):
    off = 100.0 * (found - formula) / formula if formula else 100.0 * found
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))


def solve(study):
    done = sim.solve(study, timeout=600)
    if sim.out_of_date(study):
        bad("%s: out of date right after its solve" % study.Label)
    return done


def alone(study, one):
    """The study with only load case `one`, solved: what the case has to give."""
    copy = sim.clone_study(study)
    for row in sim.load_cases(copy):
        if row["id"] != one:
            sim.delete_load_case(copy, row["id"])
    sim.solve(copy, timeout=600)
    return copy


def same(name, study, one, keys):
    """Every node of load case `one` against the study with only that case."""
    copy = alone(study, one)
    for key in keys:
        a = sim.results(study, sim.shown_case(study, one)).values(key)
        b = sim.results(copy).values(key)
        worst = max(abs(x - y) for x, y in zip(a, b))
        size = max(abs(y) for y in b) or 1.0
        if len(a) != len(b) or worst > 1e-5 * size:
            bad("%s, %s: %g of %g off a study with this case alone" % (name, key, worst, size))
    sim.delete_study(copy)


@case
def thermal(doc):
    """A wall warm on one side, then on the other; the third case has nothing yet."""
    body = box(doc, 0, 20, 50, 50)
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    load(study, "applied_temperature", [at_x(body, 0)], temperature=100.0)
    load(study, "applied_temperature", [at_x(body, 20)], temperature=20.0)
    second = sim.add_load_case(study, "Winter")
    sim.add_item(study, "load", "heat_source", [at_x(body, 0)], {"magnitude": 50.0})
    sim.add_item(study, "load", "convection", [at_x(body, 20)], {"film": 100.0, "ambient": -10.0})
    solve(study)
    k = material(study, body)["conductivity"]
    check("wall, 1st case, heat (W)", k * 0.0025 * 80 / 0.02, sim.summary(study, "1")["heat"]["into"])
    cold = -10 + 50 / (100 * 0.0025)
    found = sim.summary(study, second)["stats"]["temperature"]
    check("wall, 2nd case, cold face", cold, found["min"])
    check("wall, 2nd case, warm face", cold + 50 * 0.02 / (k * 0.0025), found["max"])
    if sim.solved_cases(study) != ["1", second] or sim.shown_case(study) != second:
        bad("thermal: %s, shown %s" % (sim.solved_cases(study), sim.shown_case(study)))
    same("thermal", study, "1", ["temperature", "heat_flux"])
    same("thermal", study, second, ["temperature", "heat_flux"])
    said = " ".join(results_data.said(study, "1"))
    if "from 20 °C to 100 °C" not in said or "Winter" in said:
        bad("thermal, the words of the first case: %s" % said)
    sim.add_load_case(study, "Empty")
    errors = [t for level, t in sim.precheck(study, "every") if level == "error"]
    if len(errors) != 1 or not errors[0].startswith("Empty: "):
        bad("a case without loads: %s" % errors)


@case
def over_time(doc):
    """Heat over time with two cases: each has its own moments."""
    body = box(doc, 0, 20, 20, 20)
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    sim.set_settings(study, {"over_time": True, "duration": 20.0, "moments": 4})
    load(study, "applied_temperature", [at_x(body, 0)], temperature=100.0)
    second = sim.add_load_case(study)
    sim.add_item(study, "load", "internal_heat", [(body, "")], {"magnitude": 100.0})
    solve(study)
    ids = ["t%d" % k for k in range(5)] + ["2:t%d" % k for k in range(5)]
    if sim.solved_cases(study) != ids or sim.shown_case(study) != "2:t4":
        bad("over time: %s, shown %s" % (sim.solved_cases(study), sim.shown_case(study)))
    props = material(study, body)
    rise = 100.0 * 20.0 / (props["density"] * props["specific_heat"] * 8e-6)
    check("over time, 2nd case", 20 + rise, sim.summary(study)["stats"]["temperature"]["max"], 0.1)
    if sim.case_label(study, "2:t0") != "Load Case 2, Start":
        bad("over time: named %s" % sim.case_label(study, "2:t0"))
    sim.set_active_case(study, "1")
    if sim.shown_case(study) != "t4":
        bad("over time: the first case shows %s" % sim.shown_case(study))
    times, fields = results_data.history(study, second)
    check("over time, half way", 20 + rise / 2, float(fields[2].mean()), 0.1)
    same("over time", study, "1", ["temperature"])


@case
def thermal_stress(doc):
    """A bar between two walls: a hot day, a cold day, a hot day with a pull on it."""
    body = box(doc, 0, 100)
    study = sim.create_study(doc, "thermal_stress", study_bodies=[body])
    sim.set_settings(study, {"stress_free": 20.0})
    for x in (0, 100):
        sim.add_item(study, "constraint", "frictionless", [at_x(body, x)])
    names = ["Face%d" % (i + 1) for i in range(6)]
    side = [n for n in names if abs(body.Shape.getElement(n).CenterOfMass.y + 10) < 1e-6]
    floor = [n for n in names if abs(body.Shape.getElement(n).CenterOfMass.z + 5) < 1e-6]
    for name in side + floor:
        sim.add_item(study, "constraint", "frictionless", [(body, name)])
    sim.add_item(study, "load", "applied_temperature", [(body, "")], {"temperature": 60.0})
    second = sim.add_load_case(study, "Winter", copy_from="1")
    for item in sim.items(study, "load", second):
        sim.update_item(item, opts={"temperature": -10.0})
    solve(study)
    props = material(study, body)
    push = props["youngs_mpa"] * props["expansion"] * 1e-6
    for one, warmer in (("1", 40.0), (second, -30.0)):
        res = sim.results(study, one)
        middle = [s for p, s in zip(res.points, res.values("sxx")) if 30 < p.x < 70]
        check("bar, %+g deg (MPa)" % warmer, -push * warmer, sum(middle) / len(middle), 0.5)
        if abs(sim.summary(study, one)["stats"]["temperature"]["max"] - 20 - warmer) > 1e-3:
            bad("bar, case %s: %s" % (one, sim.summary(study, one)["stats"]["temperature"]))
        same("thermal stress", study, one, ["von_mises", "temperature", "displacement"])


@case
def modal(doc):
    """A cantilever: held at one end, then at both; the second case's modes follow the first's."""
    body = box(doc, 0, 200)
    study = sim.create_study(doc, "modal", study_bodies=[body])
    sim.set_settings(study, {"modes": 3})
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    second = sim.add_load_case(study, "Both ends")
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    sim.add_item(study, "constraint", "fixed", [at_x(body, 200)])
    solve(study)
    props = material(study, body)
    swing = math.sqrt(props["youngs_mpa"] * 100 / 12.0 / (props["density"] * 1e-12))
    for one, root in (("1", 1.8751), (second, 4.7300)):
        rows = sim.summary(study, sim.shown_case(study, one))["modes"]
        if len(rows) != 3:
            bad("modal, case %s: %d modes" % (one, len(rows)))
        check("cantilever, case %s (Hz)" % one, (root / 200) ** 2 * swing / 2 / math.pi, rows[0]["hz"], 3)
        same("modal", study, one, ["mode"])
    if sim.solved_cases(study) != ["m1", "m2", "m3", "2:m1", "2:m2", "2:m3"]:
        bad("modal: %s" % sim.solved_cases(study))
    if not sim.case_label(study, "2:m1").startswith("Both ends, Mode 1: "):
        bad("modal: named %s" % sim.case_label(study, "2:m1"))
    sim.set_active_case(study, "m2")
    if (sim.active_case(study), sim.shown_case(study)) != ("1", "m2") or sim.out_of_date(study):
        bad("modal: the first case's second mode chosen: %s" % sim.shown_case(study))
    path = os.path.join(tempfile.mkdtemp(), "cases.html")
    results_data.write_report(study, path)
    text = open(path, encoding="utf-8").read()
    if text.count("<th>Frequency</th>") != 2 or "Both ends" not in text:
        bad("modal, the report: %d lists of modes" % text.count("<th>Frequency</th>"))


@case
def buckling(doc):
    """Euler's column pushed by 1 kN, then by 5 kN with its top pinned too."""
    body = box(doc, 0, 200)
    study = sim.create_study(doc, "buckling", study_bodies=[body])
    sim.set_settings(study, {"modes": 1})
    push = {"direction": "vector", "vector": [-1, 0, 0]}
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    sim.add_item(study, "load", "force", [at_x(body, 200)], dict(push, magnitude=1000.0))
    second = sim.add_load_case(study, copy_from="1")
    for item in sim.items(study, "load", second):
        sim.update_item(item, opts={"magnitude": 50000.0})
    solve(study)
    euler = math.pi**2 * material(study, body)["youngs_mpa"] * 20 * 1000 / 12.0 / 400.0**2
    for one, force in (("1", 1000.0), (second, 50000.0)):
        found = sim.summary(study, sim.shown_case(study, one))["modes"][0]["factor"]
        check("column, case %s" % one, euler / force, found, 2)
    said = " ".join(results_data.said(study)), " ".join(results_data.said(study, "m1"))
    if "BUCKLES" not in said[0] or "BUCKLES" in said[1]:
        bad("buckling: %s" % (said,))


@case
def refined(doc):
    """A coarse mesh made finer where it matters: nearer to the formula than the first solve."""
    body = box(doc, 0, 100, 10, 2, key="steel")
    study = sim.create_study(doc, "modal", study_bodies=[body])
    sim.set_settings(
        study,
        {
            "modes": 1,
            "mesh": {"size_mm": 20.0, "thin_walls": False},
            "adaptive": {"level": "custom", "passes": 5, "tolerance": 0.3, "portion": 40.0},
        },
    )
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    done = solve(study)
    props = material(study, body)
    swing = math.sqrt(props["youngs_mpa"] * 4 / 12.0 / (props["density"] * 1e-12))
    formula = (1.8751 / 100) ** 2 * swing / 2 / math.pi
    nearer("strip's hum (Hz)", formula, done, 1.5)
    if done["adaptive"]["result"] != "frequency" or "Lowest Frequency" not in " ".join(done["notes"]):
        bad("refined modal: %s %s" % (done["adaptive"], done["notes"]))

    pin = box(doc, 0, 100, 5, 5, name="Pin")
    study = sim.create_study(doc, "thermal", study_bodies=[pin])
    sim.set_settings(
        study,
        {
            "mesh": {"size_mm": 40.0, "thin_walls": False},
            "adaptive": {
                "level": "custom", "passes": 5, "tolerance": 0.2, "portion": 40.0, "result": "temperature"
            },
        },
    )
    foot, h = at_x(pin, 0)[1], 100.0
    load(study, "applied_temperature", [(pin, foot)], temperature=100.0)
    faces = [(pin, "Face%d" % i) for i in range(1, 7) if "Face%d" % i != foot]
    load(study, "convection", faces, film=h, ambient=20.0)
    done = solve(study)
    k = material(study, pin)["conductivity"]
    m = math.sqrt(h * 0.02 / (k * 2.5e-5))
    c, s, r = math.cosh(m * 0.1), math.sinh(m * 0.1), h / (m * k)
    nearer("fin, foot less tip (deg)", 80 - 80 / (c + r * s), done, 1.0)

    bar = box(doc, 0, 60, name="Bar")
    study = sim.create_study(doc, "thermal_stress", study_bodies=[bar])
    sim.set_settings(study, {"adaptive": {"level": "low"}, "mesh": {"size_mm": 15.0}})
    sim.add_item(study, "constraint", "fixed", [at_x(bar, 0)])
    load(study, "applied_temperature", [at_x(bar, 0)], temperature=100.0)
    load(study, "applied_temperature", [at_x(bar, 60)], temperature=20.0)
    done = solve(study)
    if len(done["adaptive"]["passes"]) != 2 or done["adaptive"]["result"] != "von_mises":
        bad("refined thermal stress: %s" % done["adaptive"])
    if not done["heat"]["ok"] or done["mesh"]["nodes"] != done["adaptive"]["passes"][1]["nodes"]:
        bad("refined thermal stress: %s, %s" % (done["heat"], done["mesh"]))
    left = [o.Name for o in doc.Objects if o.isDerivedFrom("Fem::FemAnalysis")]
    if len(left) != 3:
        bad("refined: %d solves left in the design" % len(left))


def nearer(name, formula, done, tolerance):
    values = [p["value"] for p in done["adaptive"]["passes"]]
    nodes = [p["nodes"] for p in done["adaptive"]["passes"]]
    first, last = (abs(v - formula) / formula for v in (values[0], values[-1]))
    print("%s: %s at %s nodes" % (name, values, nodes), flush=True)
    check("%s, refined" % name, formula, values[-1], tolerance)
    if len(values) < 2 or last > first or nodes != sorted(nodes):
        bad("%s: refining did not come nearer: %.3f %% then %.3f %%" % (name, 100 * first, 100 * last))


def main():
    done = 0
    only = os.environ.get("CASES_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Cases")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\ncases done %d" % done, flush=True)
    os._exit(0)
