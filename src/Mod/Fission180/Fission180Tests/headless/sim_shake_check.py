# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part that hums under a load (Modal Frequencies with Compute Preloaded Modes: a tightened wire) and how
much it shakes at a frequency (Shake at a Frequency), against the textbook: a string, a mass on a spring
with a damper, a cantilever pushed to and fro, and CalculiX's own *STEADY STATE DYNAMICS. Real FreeCAD, no
window; run by unit/test_sim_studies_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "shake BAD <what>" for what is wrong and
"shake done <n>". SHAKE_ONLY="..." runs only those."""

import math
import os
import subprocess
import tempfile
import traceback

import FreeCAD as App

from fission180 import simulation as sim
from fission180 import simulation_io as sio
from fission180 import simulation_shake as shaking
from fission180 import simulation_studies_core as rules
from Fission180Tests.headless.sim_benchmarks import material
from Fission180Tests.headless.sim_heat_check import at_x, box

CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\nshake BAD %s" % text, flush=True)


def check(name, formula, found, tolerance=1.0):
    off = 100.0 * (found - formula) / formula if formula else 100.0 * found
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))


def modal(doc, body, **settings):
    study = sim.create_study(doc, "modal", study_bodies=[body])
    sim.set_settings(study, settings)
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    return study


def force(study, body, x, size, vector):
    opts = {"magnitude": size, "direction": "vector", "vector": list(vector)}
    return sim.add_item(study, "load", "force", [at_x(body, x)], opts)


def solve(study):
    errors = [t for level, t in sim.precheck(study, "every") if level == "error"]
    if errors:
        bad("%s: %s" % (study.Label, errors))
    return sim.solve(study, timeout=600)


def magnify(r, zeta):
    """How many times as far as at rest a mass on a spring swings, r: frequency over its own."""
    return 1.0 / math.sqrt((1 - r * r) ** 2 + (2 * zeta * r) ** 2)


def pulled(tension, bend, mass, length, string):
    """The lowest frequency (Hz) of the beam above, found by halving from the string's up."""

    def miss(hz):
        half = tension / 2 / bend
        root = math.sqrt(half * half + mass * (2 * math.pi * hz) ** 2 / bend)
        a, b = math.sqrt(root + half), math.sqrt(root - half)
        return math.sin(b * length) / b - math.tanh(a * length) / a * math.cos(b * length)

    low, high = string, string
    while miss(high) * miss(low) > 0:
        high *= 1.02
    for _k in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if miss(middle) * miss(low) > 0 else (low, middle)
    return low


@case
def tightened_wire(doc):
    """A thin strip pulled ever harder hums higher: a beam with a pull T in it, one end clamped, the
    other free to tilt and to give way along the pull: tanh(a L) / a = tan(b L) / b, with a^2, b^2 =
    sqrt((T / 2 E I)^2 + m w^2 / E I) +- T / 2 E I; for a wire without stiffness the string's
    f = sqrt(T / m) / 2 L."""
    length, wide, thick = 200.0, 2.0, 1.0
    body = box(doc, 0, length, wide, thick)
    study = modal(doc, body, modes=2, preload=True, mesh={"size_mm": 3.0, "thin_walls": False})
    # (the far end moves along only while it is tightened: the pull goes in there)
    sim.add_item(study, "constraint", "fixed", [at_x(body, length)], {"x": False})
    pull = force(study, body, length, 100.0, (1, 0, 0))
    props = material(study, body)
    mass = props["density"] * 1e-12 * wide * thick
    bend = props["youngs_mpa"] * wide * thick**3 / 12.0
    before = 0.0
    for tension in (100.0, 400.0):
        sim.update_item(pull, opts={"magnitude": tension})
        hum = solve(study)["modes"][0]["hz"]
        string = math.sqrt(tension / mass) / 2 / length
        formula = pulled(tension, bend, mass, length, string)
        check("wire pulled by %g N (Hz; as a string %.4g)" % (tension, string), formula, hum, 1.5)
        if hum <= before:
            bad("the tighter wire does not hum higher")
        before = hum


@case
def mass_on_a_spring(doc):
    """A heavy weight on the end of a light strip, pushed to and fro; then its holding shakes."""
    body = box(doc, 0, 100)
    study = modal(doc, body, shake=True, damping=5.0, modes=3)
    push = force(study, body, 100, 20.0, (0, 0, -1))
    mass = 2.0
    end = at_x(body, 100)
    sim.add_item(study, "load", "point_mass", [end], {"mass": mass, "point": [100.0, 0.0, 0.0]})
    sim.set_settings(study, {"shake_hz": 1.0})
    own = solve(study)["modes"][0]["hz"]
    rest = sim.summary(study, "s0")["shake"]["most"]
    props = material(study, body)
    stiff = 3 * props["youngs_mpa"] * 20 * 1000 / 12.0 / 100.0**3
    check("strip, 20 N at rest (mm)", 20 / stiff, rest, 1.5)
    check("weight on it (Hz)", math.sqrt(stiff / (mass * 1e-3)) / 2 / math.pi, own, 1.5)
    for r in (0.5, 0.9, 1.0, 1.1, 2.0):
        sim.set_settings(study, {"shake_hz": r * own})
        found = solve(study)["shake"]["most"]
        check("pushed at %g of its frequency (times)" % r, magnify(r, 0.05), found / rest, 1.0)
        if r == 0.5:
            stress = sim.summary(study)["stats"]["von_mises"]["max"]
            calm = sim.summary(study, "s0")["stats"]["von_mises"]["max"]
            check("its stress too (times)", magnify(r, 0.05), stress / calm, 1.0)
    sim.delete_item(push)
    # (the weight against its holding, which shakes by 1 g: a / w^2 at rest, and the same answer)
    sim.set_settings(
        study, {"shake_by": "holding", "shake_g": 1.0, "shake_direction": [0, 0, 1], "shake_hz": own}
    )
    done = solve(study)
    check("holding shaken by 1 g at its frequency (mm)", 9806.65 / (2 * math.pi * own) ** 2 * 10,
          done["shake"]["most"], 2.0)  # fmt: skip
    if "against what holds it" not in " ".join(_said(study)) or "TAKE CARE" not in " ".join(_said(study)):
        bad("the words: %s" % _said(study))


def _said(study, one=None):
    from fission180 import simulation_results as results_data

    _state, head, rest = results_data.verdict(study, case=one)
    return [head] + rest


@case
def cantilever(doc):
    """A bar pushed at its end far below, between and above its vibrations, almost without damping:
    F (sin cosh - cos sinh) / (E I b^3 (1 + cos cosh)), b^4 = m w^2 / E I."""
    body = box(doc, 0, 300)
    study = modal(doc, body, shake=True, damping=0.01, modes=4)
    force(study, body, 300, 10.0, (0, 0, -1))
    props = material(study, body)
    mass, bend = props["density"] * 1e-12 * 200, props["youngs_mpa"] * 20 * 1000 / 12.0
    for hz in (45.0, 200.0, 330.0):
        sim.set_settings(study, {"shake_hz": hz})
        done = solve(study)
        b = (mass * (2 * math.pi * hz) ** 2 / bend) ** 0.25
        z = b * 300
        top = math.sin(z) * math.cosh(z) - math.cos(z) * math.sinh(z)
        tip = 10.0 * top / (bend * b**3 * (1 + math.cos(z) * math.cosh(z)))
        res = sim.results(study)
        end = [v for p, v in zip(res.points, res.values("displacement")) if abs(p.x - 300) < 1e-6]
        check("bar's end at %g Hz (mm)" % hz, abs(tip), sum(end) / len(end), 4.0)
        if done["modes"][-1]["hz"] < 2 * hz:
            bad("cantilever: too few modes for %g Hz" % hz)
    if [m["number"] for m in done["modes"]] != list(range(1, len(done["modes"]) + 1)):
        bad("cantilever: %s" % done["modes"])


@case
def calculix_itself(doc):
    """The same swing worked out by CalculiX's *STEADY STATE DYNAMICS from the same input: movement and
    stress of every node, a skew push and damping of 3 %."""
    body = box(doc, 0, 120, 30, 6, key="aluminium_6061")
    study = modal(doc, body, shake=True, damping=3.0, modes=20, shake_hz=310.0, preload=False)
    force(study, body, 120, 40.0, (1, 2, -3))
    kept = {}
    write = shaking.Shaking.write_rest

    def and_keep(self, path):
        write(self, path)
        kept["rest"] = open(path, encoding="utf-8").read()
        kept["ids"] = list(self.side.node_ids)

    shaking.Shaking.write_rest = and_keep
    try:
        done = solve(study)
    finally:
        shaking.Shaking.write_rest = write
    folder = tempfile.mkdtemp()
    head, _star, tail = kept["rest"].partition("*STEP")
    held = tail[tail.index("*BOUNDARY") : tail.index("*CLOAD")]
    push = tail[tail.index("*CLOAD") : tail.index("*NODE FILE")]
    count = len(done["modes"])
    text = head + "*STEP\n*FREQUENCY, STORAGE=YES\n%d\n%s*END STEP\n" % (count, held)
    text += "*STEP\n*STEADY STATE DYNAMICS\n310.,310.0001,2,1.\n*MODAL DAMPING\n1,%d,0.03\n%s" % (count, push)
    text += "*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n"
    with open(os.path.join(folder, "ssd.inp"), "w", encoding="utf-8") as handle:
        handle.write(text)
    run = subprocess.run(
        [sim._binary("ccx"), "-i", "ssd"], cwd=folder, capture_output=True, text=True, timeout=300
    )
    fields = sio.read_fields(os.path.join(folder, "ssd.frd"), ("DISP", "DISPI"))
    if len(fields) < 2:
        return bad("CalculiX's own: %s %s" % ([f[0] for f in fields], run.stdout[-400:]))
    real, imaginary = fields[-2], fields[-1]
    at = {n: k for k, n in enumerate(real[2])}
    rows = [at[n] for n in kept["ids"]]
    from fission180 import simulation_shake_core as shake_core

    own = shake_core.reach(real[3][rows][:, :3] + 1j * imaginary[3][rows][:, :3])
    mine = sim.results(study).values("displacement")
    # (CalculiX adds up the modes only; Fission 180 adds what the left out ones give at rest)
    check("CalculiX's own, largest movement (mm)", float(own.max()), max(mine), 1.0)
    worst = max(abs(a - b) for a, b in zip(own, mine)) / float(own.max())
    check("every place, off the largest at most (%)", 0.0, worst, 1.0)


@case
def a_person(doc):
    """Loads that swing by pressure and by a global load, what does not fit, load cases, an older
    study, save and open again."""
    body = box(doc, 0, 100)
    study = modal(doc, body, modes=2)
    sim.solve(study)
    if sim.out_of_date(study) or sim.shown_case(study) != "m1":
        bad("a study without shaking: %s" % sim.shown_case(study))
    sim.set_settings(study, {"shake": True, "shake_hz": 100.0})
    errors = lambda: [t for level, t in sim.precheck(study) if level == "error"]  # noqa: E731
    if len(errors()) != 1 or "nothing pushes" not in errors()[0]:
        bad("nothing shakes: %s" % errors())
    top = [n for n in ("Face%d" % i for i in range(1, 7))
           if body.Shape.getElement(n).CenterOfMass.z > 4.9]  # fmt: skip
    sim.add_item(study, "load", "pressure", [(body, top[0])], {"magnitude": 0.01})
    done = solve(study)
    if sim.shown_case(study) != "s1" or sim.solved_cases(study)[:2] != ["s0", "s1"]:
        bad("shown: %s of %s" % (sim.shown_case(study), sim.solved_cases(study)))
    # (a distributed load w on a cantilever at rest: w L^4 / 8 E I)
    props = material(study, body)
    bend = props["youngs_mpa"] * 20 * 1000 / 12.0
    check("pressure at rest (mm)", 0.01 * 20 * 100**4 / 8 / bend, sim.summary(study, "s0")["shake"]["most"], 2)
    second = sim.add_load_case(study)
    sim.add_item(study, "constraint", "fixed", [at_x(body, 0)])
    opts = {"magnitude": 9806.65, "vector": [0, 0, -1]}
    sim.add_item(study, "load", "linear_global", [], opts)
    done = solve(study)
    weight = props["density"] * 1e-12 * 200 * 9806.65
    check("its own weight at rest (mm)", weight * 100**4 / 8 / bend, done["shake"]["rest"], 2)
    if sim.shown_case(study) != second + ":s1" or "Load Case 2, Shaking at 100 Hz" != sim.case_label(study, "2:s1"):
        bad("the second case: %s" % sim.case_label(study, sim.shown_case(study)))
    sim.set_settings(study, {"preload": True})
    if "cannot swing too" not in " ".join(errors()):
        bad("preload and shake: %s" % errors())
    sim.set_settings(study, {"preload": False})
    from fission180 import simulation_results as results_data

    path = os.path.join(tempfile.mkdtemp(), "shake.html")
    results_data.write_report(study, path)
    text = open(path, encoding="utf-8").read()
    for what in ("Shaking at", "Damping", "Displacement: Total", "<th>Frequency</th>", "Load Case 2"):
        if what not in text:
            bad("the report has no %s" % what)
    where = os.path.join(tempfile.mkdtemp(), "shake.FCStd")
    before = sim.results(study).values("displacement")
    doc.saveAs(where)
    name = study.Name
    App.closeDocument(doc.Name)
    study = App.openDocument(where).getObject(name)
    if sim.out_of_date(study) or sim.results(study).values("displacement") != before:
        bad("opened again: out of date %s" % sim.out_of_date(study))
    if "swings up to" not in " ".join(_said(study)):
        bad("the words: %s" % _said(study))


def main():
    done = 0
    only = os.environ.get("SHAKE_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Shake")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nshake done %d" % done, flush=True)
    os._exit(0)
