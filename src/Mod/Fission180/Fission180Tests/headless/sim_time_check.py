# SPDX-License-Identifier: LGPL-2.1-or-later
"""Heat over time (a Thermal study's Heat over Time) against the series solutions that Heisler's
charts are drawn from: a wall, a round bar and a ball put into another temperature or into moving
air; a small block as one lump; the heat that went in against the heat that is there. Then what a
person does with it. Real FreeCAD, no window; run by unit/test_sim_studies_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "time BAD <what>" for what is wrong and
"time done <n>". TIME_ONLY="wall ball" runs only those."""

import functools
import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_time_core as time_core
from Fission180Tests.headless.sim_benchmarks import make_body, material, one_face
from Fission180Tests.headless.sim_heat_check import SIGMA, at_x, box, load

V = App.Vector
CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\ntime BAD %s" % text, flush=True)


def check(name, formula, found, whole=None, tolerance=1.0):
    """whole: the range the difference is a share of (a temperature's own number has no
    natural zero), else the formula's value."""
    off = 100.0 * (found - formula) / (whole or formula)
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, formula, off))


# -- the textbook: the eigenvalues found by halving, the series added up ---------------------------
def root(f, low, high):
    rising = f(high) > f(low)
    for _k in range(80):
        mid = (low + high) / 2
        if (f(mid) > 0) == rising:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def bessel(order, x):
    """J0 or J1, from its integral."""
    n = 100
    total = 0.0
    for k in range(n):
        t = math.pi * (k + 0.5) / n
        total += math.cos(order * t - x * math.sin(t))
    return total / n


@functools.lru_cache(None)
def wall_terms(bi):
    """[(eigenvalue, its share)] of a wall."""
    out = []
    for n in range(30):
        low = n * math.pi
        z = root(lambda z: z * math.sin(z) - bi * math.cos(z), low, low + math.pi / 2)
        out.append((z, 4 * math.sin(z) / (2 * z + math.sin(2 * z))))
    return out


def wall_series(x, fo, bi):
    """Share of the start difference left in a wall (x: from the middle 0 to the face 1)."""
    return sum(c * math.exp(-z * z * fo) * math.cos(z * x) for z, c in wall_terms(bi))


ZEROS_J0 = [2.404826, 5.520078, 8.653728, 11.791534, 14.930918]
ZEROS_J1 = [0.0, 3.831706, 7.015587, 10.173468, 13.323692]


@functools.lru_cache(None)
def bar_terms(bi):
    out = []
    for low, high in zip(ZEROS_J1, ZEROS_J0):
        z = root(lambda z: z * bessel(1, z) - bi * bessel(0, z), low + 1e-9, high)
        j0, j1 = bessel(0, z), bessel(1, z)
        out.append((z, 2 * j1 / (z * (j0 * j0 + j1 * j1))))
    return out


def bar_series(r, fo, bi):
    """The same for a long round bar (r: from its axis 0 to its face 1)."""
    return sum(c * math.exp(-z * z * fo) * bessel(0, z * r) for z, c in bar_terms(bi))


@functools.lru_cache(None)
def ball_terms(bi):
    out = []
    for n in range(30):
        low, high = n * math.pi + 1e-6, (n + 1) * math.pi
        z = root(lambda z: (bi - 1) * math.sin(z) + z * math.cos(z), low, high)
        out.append((z, 4 * (math.sin(z) - z * math.cos(z)) / (2 * z - math.sin(2 * z))))
    return out


def ball_series(r, fo, bi):
    """The same for a ball."""
    return sum(
        c * math.exp(-z * z * fo) * (math.sin(z * r) / (z * r) if r > 1e-6 else 1.0)
        for z, c in ball_terms(bi)
    )


def study_of(doc, body, start, duration, moments=10, **settings):
    study = sim.create_study(doc, "thermal", study_bodies=[body] if hasattr(body, "Name") else body)
    sim.set_settings(
        study,
        dict(
            settings, over_time=True, start_temperature=start, duration=duration, moments=moments
        ),
    )
    return study


def solve(study):
    done = sim.solve(study, timeout=600)
    notes = [n for n in done["notes"] if "straight-sided" not in n]
    if notes:
        bad("%s: %s" % (study.Label, notes))
    if done["moments"][0]["energy"] != 0.0:
        bad("%s: heat taken up at the start: %s J" % (study.Label, done["moments"][0]["energy"]))
    return done


def store(props):
    """Density x specific heat, J/(m3 K)."""
    return props["density"] * props["specific_heat"]


def against(name, study, place, series, scale, start, end, first=1):
    """Every node at every moment against the series. place(point) -> x or r (0..1); scale: Fourier
    number per second."""
    rows = sim.summary(study)["moments"]
    worst, kept = 0.0, {}
    for row in rows[first:]:
        res = sim.results(study, "t%d" % row["number"])
        for p, t in zip(res.points, res.values("temperature")):
            x = round(place(p), 2)
            key = (row["number"], x)
            if key not in kept:
                kept[key] = end + (start - end) * series(x, scale * row["seconds"])
            worst = max(worst, abs(t - kept[key]))
    share = 100.0 * worst / abs(start - end)
    print("%s: at most %.2f %% of the range off, anywhere, at any moment" % (name, share), flush=True)
    return share


@case
def wall(doc):
    """A wall in moving air on both sides, Biot 1: the middle, the face, everywhere."""
    body = box(doc, 0, 40, 20, 20, key="stainless")
    k = 15.0
    h = 1.0 * k / 0.02
    fo_1 = 0.02**2 / (k / (7800.0 * 500.0))  # s where the Fourier number is 1
    study = study_of(doc, body, 200.0, 2 * fo_1)
    props = material(study, body)
    values = [props[k] for k in ("conductivity", "density", "specific_heat")]
    if any(abs(a - b) > 1e-6 for a, b in zip(values, (15.0, 7800.0, 500.0))):
        bad("stainless: %s" % props)
    for x in (0, 40):
        load(study, "convection", [at_x(body, x)], film=h, ambient=20.0)
    solve(study)
    series = lambda x, fo: wall_series(x, fo, 1.0)  # noqa: E731
    share = against("wall", study, lambda p: abs(p.x - 20) / 20, series, 1 / fo_1, 200, 20)
    if share > 1.0:
        bad("wall: %.2f %% off" % share)
    # (Heisler: Biot 1, Fourier 1: 1.1191 exp(-0.8603^2) = 0.534 of the difference is left)
    mid = [t for p, t in zip(*_field(study, "t5")) if abs(p.x - 20) < 0.7]
    check("wall, Biot 1, Fourier 1, the middle", 20 + 180 * 0.534, sum(mid) / len(mid), 180)


def _field(study, case):
    res = sim.results(study, case)
    return res.points, res.values("temperature")


@case
def sudden_wall(doc):
    """Both faces of a steel wall put at 100 °C: the hardest start there is."""
    body = box(doc, 0, 20, 20, 20)
    study = study_of(doc, body, 20.0, 10.0, 10, mesh={"size_mm": 2.5})
    load(study, "applied_temperature", [at_x(body, 0), at_x(body, 20)], temperature=100.0)
    solve(study)
    props = material(study, body)
    scale = props["conductivity"] / store(props) / 0.01**2

    def series(x, fo):
        out = 0.0
        for n in range(40):
            z = (n + 0.5) * math.pi
            out += 2 * (-1) ** n / z * math.cos(z * x) * math.exp(-z * z * fo)
        return out

    share = against("sudden wall", study, lambda p: abs(p.x - 10) / 10, series, scale, 20, 100)
    if share > 1.0:
        bad("sudden wall: %.2f %% off" % share)
    times, values = zip(*[(m["seconds"], [m["min"], m["max"]]) for m in sim.summary(study)["moments"]])
    # (the middle, the coldest place, at 60 °C: half the difference: Fourier 0.3788)
    when = float(time_core.reach_times(times, values, 60.0)[0])
    check("sudden wall, its middle at 60 °C (s)", 0.3788 / scale, when, tolerance=1.5)


@case
def round_bar(doc):
    """A long round bar taken out of the oven, Biot 2."""
    body = make_body(doc, Part.makeCylinder(15, 12), "Bar")
    from fission180 import material as materials

    materials.assign(body, "glass")
    fo_1 = 0.015**2 / (1.0 / (2520.0 * 720.0))
    study = study_of(doc, body, 300.0, fo_1, mesh={"size_mm": 4.0})
    side = one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    load(study, "convection", [(body, side)], film=2.0 * 1.0 / 0.015, ambient=25.0)
    solve(study)
    series = lambda r, fo: bar_series(r, fo, 2.0)  # noqa: E731
    share = against(
        "round bar", study, lambda p: min(math.hypot(p.x, p.y) / 15, 1.0), series, 1 / fo_1, 300, 25
    )
    if share > 1.0:
        bad("round bar: %.2f %% off" % share)
    # (Heisler: Biot 2, Fourier 0.5: 1.3384 exp(-1.5995^2 / 2) = 0.372 is left on the axis)
    axis = [t for p, t in zip(*_field(study, "t5")) if math.hypot(p.x, p.y) < 0.5]
    check("round bar, Biot 2, Fourier 0.5, the axis", 25 + 275 * 0.3724, sum(axis) / len(axis), 275)


@case
def ball(doc):
    """A hot ball in a stream of air, Biot 1."""
    from fission180 import material as materials

    body = make_body(doc, Part.makeSphere(10), "Ball")
    materials.assign(body, "glass")
    fo_1 = 0.01**2 / (1.0 / (2520.0 * 720.0))
    study = study_of(doc, body, 120.0, fo_1, mesh={"size_mm": 3.0})
    load(study, "convection", [(body, "Face1")], film=1.0 / 0.01, ambient=20.0)
    done = solve(study)
    series = lambda r, fo: ball_series(r, fo, 1.0)  # noqa: E731
    share = against(
        "ball", study, lambda p: min(p.Length / 10, 1.0), series, 1 / fo_1, 120, 20
    )
    if share > 1.0:
        bad("ball: %.2f %% off" % share)
    # (Heisler: Biot 1, Fourier 1: 1.2732 exp(-1.5708^2) = 0.1080 is left in the middle)
    check("ball, Biot 1, Fourier 1, the middle", 20 + 100 * 0.108, done["stats"]["temperature"]["max"], 100)


@case
def one_lump(doc):
    """A small aluminium block in air: one temperature, falling as exp(-t h A / (m c)); by radiation
    alone the time to a temperature has a formula of its own; heated with nowhere to go it rises
    evenly, and the heat that went in is there."""
    body = box(doc, 0, 10, 10, 10, key="aluminium_6061")
    faces = [(body, "Face%d" % i) for i in range(1, 7)]
    volume, area = 1e-6, 6e-4
    study = study_of(doc, body, 150.0, 600.0)
    load(study, "convection", faces, film=30.0, ambient=25.0)
    done = solve(study)
    props = material(study, body)
    tau = store(props) * volume / (30.0 * area)
    for row in done["moments"][1::3]:
        left = 25 + 125 * math.exp(-row["seconds"] / tau)
        check("lump after %g s" % row["seconds"], left, row["min"], 125, 0.3)
    history = [m["seconds"] for m in done["moments"]], [[m["max"]] for m in done["moments"]]
    when = float(time_core.reach_times(*history, 60.0)[0])
    check("lump, down to 60 °C (s)", tau * math.log(125 / 35.0), when, tolerance=0.5)
    settle = done["settling"]
    check("lump, settles after (s)", tau * math.log(100), settle["after"], tolerance=10)
    out = sum(r["watts"] for r in done["heat"]["rows"] if r["kind"] == "convection")
    check("lump, heat to the air at the end (W)", -30 * area * (done["moments"][-1]["max"] - 25), out)

    glow = study_of(doc, body, 500.0, 900.0, 12)
    load(glow, "radiation", faces, emissivity=0.9, ambient=-273.15)
    done = solve(glow)
    row = done["moments"][-1]
    hot, now = 773.15, row["max"] + 273.15
    when = store(props) * volume / (3 * 0.9 * SIGMA * area) * (now**-3 - hot**-3)
    check("glowing lump, time to its last temperature (s)", when, row["seconds"], tolerance=0.5)

    heated = study_of(doc, body, 20.0, 120.0, 5)
    load(heated, "heat_source", [faces[0]], magnitude=5.0)
    done = solve(heated)
    check("heated lump, heat in it (J)", 600.0, done["moments"][-1]["energy"], tolerance=0.1)
    rise = 600.0 / (store(props) * volume)
    middle = (done["moments"][-1]["max"] + done["moments"][-1]["min"]) / 2
    check("heated lump, how hot", 20 + rise, middle, rise, 0.5)
    if done["settling"]["settled"] or done["settling"]["after"] is not None:
        bad("heated lump: %s" % done["settling"])
    print("heated lump:", time_core.sentences(done), flush=True)


@case
def two_materials(doc):
    """Copper on plastic that touch: the heat of both adds up to what went in, and the end of a long
    time is the steady study's answer."""
    parts = [box(doc, 0, 10, name="Cu", key="copper"), box(doc, 10, 5, name="Plastic", key="abs")]
    study = study_of(doc, parts, 20.0, 60.0, 10)
    load(study, "internal_heat", [(parts[0], "")], magnitude=2.0)
    done = solve(study)
    check("two materials, heat in them (J)", 120.0, done["moments"][-1]["energy"], tolerance=0.1)
    slow = study_of(doc, parts, 20.0, 20000.0, 20)
    steady = sim.create_study(doc, "thermal", study_bodies=parts)
    for one in (slow, steady):
        load(one, "internal_heat", [(parts[0], "")], magnitude=2.0)
        load(one, "convection", [at_x(parts[1], 15)], film=100.0, ambient=20.0)
        sim.solve(one, timeout=600)
    a, b = sim.summary(slow), sim.summary(steady)
    if not a["settling"]["settled"]:
        bad("two materials: %s" % a["settling"])
    top = b["stats"]["temperature"]["max"]
    check("two materials, after a long time", top, a["stats"]["temperature"]["max"], top - 20, 0.2)
    if a["heat"]["rows"][-1]["kind"] != "stored" or abs(a["heat"]["rows"][-1]["watts"]) > 0.02:
        bad("two materials: %s" % a["heat"]["rows"])


@case
def a_person(doc):
    """Undo, save and open again, Clone Study, the settings, the pre-check, a study made before
    heat over time came."""
    body = box(doc, 0, 20, 20, 10)
    doc.UndoMode = 1
    study = sim.create_study(doc, "thermal", study_bodies=[body])
    load(study, "applied_temperature", [at_x(body, 0)], temperature=100.0)
    sim.solve(study, timeout=300)
    if sim.out_of_date(study) or sim.shown_case(study) != "1" or sim.solved_cases(study) != ["1"]:
        bad("a steady study: %s %s" % (sim.shown_case(study), sim.solved_cases(study)))
    doc.openTransaction("Study Settings")
    sim.set_settings(study, {"over_time": True, "duration": 30.0, "moments": 6})
    doc.commitTransaction()
    if not sim.out_of_date(study):
        bad("switched on, the old results still count")
    doc.undo()
    if sim.settings(study)["over_time"] or sim.out_of_date(study):
        bad("Undo did not take heat over time back")
    doc.redo()
    done = sim.solve(study, timeout=300)
    if sim.solved_cases(study) != ["t%d" % k for k in range(7)] or sim.shown_case(study) != "t6":
        bad("moments: %s, shown %s" % (sim.solved_cases(study), sim.shown_case(study)))
    if sim.case_label(study, "t0") != "Start" or sim.case_label(study, "t3") != "15 s":
        bad("labels: %s" % [sim.case_label(study, i) for i in sim.solved_cases(study)])
    sim.set_active_case(study, "t2")
    if sim.shown_case(study) != "t2" or sim.out_of_date(study) or sim.summary(study)["moment"] != 2:
        bad("a moment chosen: %s" % sim.shown_case(study))
    copy = sim.clone_study(study)
    if not sim.settings(copy)["over_time"] or sim.summary(copy):
        bad("Clone Study: %s" % sim.settings(copy))
    path = os.path.join(tempfile.mkdtemp(), "time.FCStd")
    doc.saveAs(path)
    name = study.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study = doc.getObject(name)
    if sim.out_of_date(study) or sim.shown_case(study) != "t2":
        bad("opened again: %s, out of date %s" % (sim.shown_case(study), sim.out_of_date(study)))
    if max(sim.results(study, "t6").values("temperature")) != done["stats"]["temperature"]["max"]:
        bad("opened again: another temperature")
    load_ = sim.items(study, "load")[0]
    load_.Suppressed = True
    if [level for level, _t in sim.precheck(study)] != ["error"]:
        bad("nothing heats it: %s" % sim.precheck(study))
    load_.Suppressed = False
    sim.set_settings(study, {"start_temperature": 100.0})
    if [level for level, _t in sim.precheck(study)] != ["warning"]:
        bad("the same as the start: %s" % sim.precheck(study))
    from fission180 import material as materials

    materials.assign(study.Document.getObject(body_name(study)), "fibreglass")
    said = " ".join(t for level, t in sim.precheck(study) if level == "error")
    if "no specific heat" not in said:
        bad("fibreglass: %s" % sim.precheck(study))


def body_name(study):
    return sim.study_bodies(study)[0].Name


def main():
    done = 0
    only = os.environ.get("TIME_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Time")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\ntime done %d" % done, flush=True)
    os._exit(0)
