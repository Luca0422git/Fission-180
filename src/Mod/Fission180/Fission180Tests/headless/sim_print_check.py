# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3D-printed body in a study: the solve gives back the numbers put in (along, across and slanted
to the layers), a printed bar bends as a box with walls and a soft inside does, its weight and
its heat are those of walls and infill, and a published tensile test at 25 % infill comes out about as
measured. Real FreeCAD, no window; run by unit/test_sim_studies_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "print BAD <what>" for what is wrong and
"print done <n>". PRINT_ONLY="..." runs only those."""

import math
import os
import tempfile
import traceback

import FreeCAD as App

from fission180 import material as materials
from fission180 import simulation as sim
from fission180 import simulation_print as printing
from fission180 import simulation_print_core as rules
from fission180 import simulation_results as results_data
from Fission180Tests.headless.sim_benchmarks import make_body, material
from Fission180Tests.headless.sim_heat_check import at_x, box, load

CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\nprint BAD %s" % text, flush=True)


def check(name, formula, found, tolerance=1.0):
    off = 100.0 * (found - formula) / formula if formula else 100.0 * found
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))


def pulled(doc, body, size=100.0, **printed):
    """A bar held so that it can narrow, pulled along X."""
    study = sim.create_study(doc, "static_stress", study_bodies=[body])
    printing.set_options(study, body, printed)
    sim.add_item(study, "constraint", "frictionless", [at_x(body, 0)])
    names = ["Face%d" % (i + 1) for i in range(6)]
    box_ = body.Shape.BoundBox
    for axis, low in (("y", box_.YMin), ("z", box_.ZMin)):
        name = [n for n in names if abs(getattr(body.Shape.getElement(n).CenterOfMass, axis) - low) < 1e-6]
        sim.add_item(study, "constraint", "frictionless", [(body, name[0])])
    opts = {"magnitude": size, "direction": "vector", "vector": [1, 0, 0]}
    sim.add_item(study, "load", "force", [at_x(body, box_.XMax)], opts)
    return study


def solve(study):
    errors = [t for level, t in sim.precheck(study) if level == "error"]
    if errors:
        bad("%s: %s" % (study.Label, errors))
    done = sim.solve(study, timeout=600)
    if done.get("balance") and not done["balance"]["ok"]:
        bad("%s: %s" % (study.Label, done["balance"]))
    if "ESTIMATE" not in " ".join(done["notes"]):
        bad("%s: not said to be an estimate: %s" % (study.Label, done["notes"]))
    return done


def stiffness(study, area, length, size=100.0):
    return size / area * length / sim.summary(study)["stats"]["dx"]["max"]


@case
def full_print(doc):
    """100 % infill: the stiffness along, across and at 45 degrees to the layers (the textbook's turned
    modulus), and the safety factor of each."""
    body = box(doc, 0, 60, 10, 4, key="pla")
    card = material(sim.create_study(doc, study_bodies=[body]), body)
    along = rules.ALONG_STIFF * card["youngs_mpa"]
    study = pulled(doc, body, infill=100)
    done = solve(study)
    check("along the layers (MPa)", along, stiffness(study, 40, 60))
    check("its safety factor", min(card["yield_mpa"] / 2.5, 15.0), done["stats"]["safety"]["min"])
    printing.set_options(study, body, {"direction": [1, 0, 0]})
    if not sim.out_of_date(study):
        bad("another direction of the layers leaves the results up to date")
    for item in sim.items(study, "load"):
        sim.update_item(item, opts={"magnitude": 200.0})
    done = solve(study)
    across = along * rules.ACROSS_STIFF
    check("across the layers (MPa)", across, stiffness(study, 40, 60, 200.0))
    check("its safety factor", card["yield_mpa"] * 0.33 / 5.0, done["stats"]["safety"]["min"])
    printing.set_options(study, body, {"direction": [1, 0, 1]})
    done = solve(study)
    nu, shear = card["poisson"], across / 2 / (1 + card["poisson"])
    turned = 1 / ((1 / along + 1 / across + 1 / shear - 2 * nu / along) / 4)
    res = sim.results(study)
    pull = [s for p, s in zip(res.points, res.values("sxx")) if 25 < p.x < 35]
    move = [(p.x, d) for p, d in zip(res.points, res.values("dx")) if 15 < p.x < 45]
    n = len(move)
    mx, md = sum(x for x, _d in move) / n, sum(d for _x, d in move) / n
    slope = sum((x - mx) * (d - md) for x, d in move) / sum((x - mx) ** 2 for x, _d in move)
    check("at 45 degrees (MPa)", turned, sum(pull) / len(pull) / slope, 2.5)


@case
def thick_walls(doc):
    """A printed bar, 20 % infill, thick walls that the elements see: bends as a box of solid walls round a
    soft inside."""
    bends(doc, 6, 13, 6.0)


@case
def bending(doc):
    """The usual walls, in the mesh Fission 180 makes by itself (the elements are larger than the 1 mm of
    top layers: too soft, and said so); and its own weight."""
    study, body, card, opts = bends(doc, 3, 5, 16.0)
    sim.set_settings(study, {"gravity": {"on": True}, "mesh": {"size_mm": 4.0, "thin_walls": False}})
    done = solve(study)
    side, flat = rules.skins(opts)
    r = opts["infill"] / 100
    skin = 1 - (120 - 2 * side) * (16 - 2 * side) * (12 - 2 * flat) / (120 * 16 * 12)
    weight = card["density"] * (skin + (1 - skin) * r) * 120 * 16 * 12 * 1e-9 * 9.80665
    check("held weight and push (N)", 5 + weight, sum(v["z"] for v in done["reactions"].values()), 1.0)
    rough = sim.study_material(study, body)[1]["density"]
    check("weight in the lists (kg/m3)", card["density"] * (skin + (1 - skin) * r), rough, 3.0)


def bends(doc, walls, layers, tolerance):
    body = box(doc, 0, 120, 16, 12, key="pla")
    card = material(sim.create_study(doc, study_bodies=[body]), body)
    along = rules.ALONG_STIFF * card["youngs_mpa"]
    study = sim.create_study(doc, "static_stress", study_bodies=[body])
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    push = {"magnitude": 5.0, "direction": "vector", "vector": [0, 0, -1]}
    sim.add_item(study, "load", "force", [at_x(body, 120)], push)
    printing.set_options(study, body, {"infill": 20.0, "walls": walls, "layers": layers})
    opts = printing.options(study, body)
    side, flat = rules.skins(opts)
    _r, soft, _strong = rules.infill_shares(opts)
    inside = (16 - 2 * side) * (12 - 2 * flat) ** 3 / 12
    bend = along * (16 * 12**3 / 12 - inside + soft * inside)
    done = solve(study)
    name = "bar's end, %g mm of top layers (mm)" % flat
    check(name, 5 * 120**3 / 3 / bend, -done["stats"]["dz"]["min"], tolerance)
    if ("thinner than the mesh" in " ".join(done["notes"])) != (flat < 2):
        bad("the note on thin walls: %s" % done["notes"])
    return study, body, card, opts


@case
def published(doc):
    """Materials 2025, 18, 3262: PLA test pieces at 25 % infill weighed 60 % of the full ones and were 0.471
    times as stiff (1245 of 2645 MPa). The usual 10 x 4 mm test piece with 2 walls of 0.4 and 4 layers of
    0.2 mm (the paper's own walls are not known here)."""
    body = box(doc, 0, 80, 10, 4, key="pla")
    found = {}
    for infill in (100, 25):
        study = pulled(doc, body, infill=infill, walls=2, line_width=0.4, layers=4, layer_height=0.2)
        sim.set_settings(study, {"mesh": {"size_mm": 2.0}})
        solve(study)
        found[infill] = stiffness(study, 40, 80), sim.study_material(study, body)[1]["density"]
    check("weight at 25 %, share of the full print", 0.60, found[25][1] / found[100][1], 10.0)
    check("stiffness at 25 %, share of the full print", 0.471, found[25][0] / found[100][0], 20.0)
    check("full print, stiffness (MPa; measured 2300 to 2645)", 2470, found[100][0], 7.0)


@case
def other_types(doc):
    """Vibration, heat, heat over time and heat stress with a print, beside a metal part."""
    body = box(doc, 0, 100, 10, 10, key="pla")
    study = sim.create_study(doc, "modal", study_bodies=[body])
    printing.set_options(study, body, {"infill": 100})
    sim.set_settings(study, {"modes": 1})
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    card = material(study, body)["printed"]["solid"]
    swing = math.sqrt(card["youngs_mpa"] * rules.ALONG_STIFF * 100 / 12 / (card["density"] * 1e-12))
    hz = (1.8751 / 100) ** 2 * swing / 2 / math.pi
    check("printed bar's hum (Hz)", hz, solve(study)["modes"][0]["hz"], 2.0)

    metal = box(doc, 100, 100, 10, 10, name="Metal", key="aluminium")
    study = sim.create_study(doc, "thermal", study_bodies=[body, metal])
    printing.set_options(study, body, {"infill": 30, "walls": 0, "layers": 0})
    load(study, "applied_temperature", [at_x(body, 0)], temperature=60.0)
    load(study, "applied_temperature", [at_x(metal, 200)], temperature=20.0)
    done = solve(study)
    k = rules.conducts(card["conductivity"] or 0.13, 0.3)
    metal_k = material(study, metal)["conductivity"]
    check("heat through infill (W)", 40 * 1e-4 / (0.1 / k + 0.1 / metal_k), done["heat"]["into"], 1.0)
    study = sim.create_study(doc, "thermal", study_bodies=[body, metal])
    printing.set_options(study, body, {"infill": 30, "walls": 0, "layers": 0})
    sim.set_settings(study, {"over_time": True, "duration": 60.0, "moments": 4, "mesh": {"size_mm": 8.0}})
    load(study, "internal_heat", [(body, "")], magnitude=0.5)
    done = solve(study)
    check("heat taken up in a minute (J)", 30.0, done["moments"][-1]["energy"], 0.5)
    study = sim.create_study(doc, "thermal_stress", study_bodies=[body])
    printing.set_options(study, body, {"infill": 100})
    for x in (0, 100):
        sim.add_item(study, "constraint", "frictionless", [at_x(body, x)])
    names = ["Face%d" % (i + 1) for i in range(6)]
    for axis in "yz":
        name = [n for n in names if getattr(body.Shape.getElement(n).CenterOfMass, axis) < -4.9]
        sim.add_item(study, "constraint", "frictionless", [(body, name[0])])
    load(study, "applied_temperature", [(body, "")], temperature=45.0)
    solve(study)
    props = material(study, body)
    stress = -card["youngs_mpa"] * rules.ALONG_STIFF * props["expansion"] * 1e-6 * 20
    res = sim.results(study)
    middle = [s for p, s in zip(res.points, res.values("sxx")) if 30 < p.x < 70]
    check("print warmed between two walls (MPa)", stress, sum(middle) / len(middle), 1.0)


@case
def a_person(doc):
    """Undo, clone, save and open again, a study without prints, a metal set as printed, the words."""
    doc.UndoMode = 1
    body = box(doc, 0, 40, 20, 10, key="pla")
    study = sim.create_study(doc, study_bodies=[body])
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    push = {"magnitude": 50.0, "direction": "vector", "vector": [0, 0, -1]}
    sim.add_item(study, "load", "force", [at_x(body, 40)], push)
    sim.solve(study)
    before = sim.summary(study)["stats"]["safety"]["min"]
    if results_data.is_estimate(study) or "printed" in sim.study_data(study):
        bad("a study without a print is an estimate")
    doc.openTransaction("Study Materials")
    printing.set_options(study, body, {"infill": 15, "walls": 2})
    doc.commitTransaction()
    if not sim.out_of_date(study):
        bad("printed: still up to date")
    doc.undo()
    if printing.options(study, body) or sim.out_of_date(study):
        bad("Undo: %s, out of date %s" % (printing.options(study, body), sim.out_of_date(study)))
    doc.redo()
    done = solve(study)
    if not done["stats"]["safety"]["min"] < 0.6 * before:
        bad("a hollow print is as safe as solid plastic: %s, %s" % (done["stats"]["safety"]["min"], before))
    text = results_data.short_verdict(study, 3, 6)[1]
    name = sim.material_label(sim.study_material(study, body)[0])
    if "estimate" not in text or name != "PLA, 3D-printed, 15 %":
        bad("the words: %s; %s" % (text, name))
    if printing.options(sim.clone_study(study), body)["walls"] != 2:
        bad("Clone Study forgot the print")
    report = os.path.join(tempfile.mkdtemp(), "print.html")
    results_data.write_report(study, report)
    page = open(report, encoding="utf-8").read()
    if "3D-printed, 15 %" not in page or "ESTIMATE" not in page:
        bad("the report does not say that it is an estimate")
    path = os.path.join(tempfile.mkdtemp(), "print.FCStd")
    doc.saveAs(path)
    names = study.Name, body.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study, body = (doc.getObject(n) for n in names)
    if sim.out_of_date(study) or printing.options(study, body)["infill"] != 15:
        bad("opened again: %s" % printing.options(study, body))
    materials.assign(body, "steel")
    if "for plastics" not in " ".join(t for _l, t in sim.precheck(study)):
        bad("printed steel: %s" % sim.precheck(study))


def main():
    done = 0
    only = os.environ.get("PRINT_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Print")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nprint done %d" % done, flush=True)
    os._exit(0)
