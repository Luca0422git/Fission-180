# SPDX-License-Identifier: LGPL-2.1-or-later
"""Heat over time, load cases, shaking and 3D-printed bodies against textbook solutions that their own
checks (sim_time_check, sim_cases_check, sim_shake_check, sim_print_check) do not have, and what people do
wrong with them. Real FreeCAD, no window; run by unit/test_sim_studies_freecad.py.

Prints "| case | paper | Fission 180 | off |" rows, "second BAD <what>" for what is wrong and
"second done <n>". SECOND_ONLY="name name" runs some."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_print as printing
from fission180 import simulation_print_core as print_core
from Fission180Tests.headless.sim_published_check import (
    at,
    body,
    hold,
    load,
    mean,
    near,
    on,
    push,
    slide,
    study_of,
    tidy,
)

V = App.Vector
CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\nsecond BAD %s" % text, flush=True)


def check(name, paper, found, tolerance=1.0, whole=None):
    off = 100.0 * (found - paper) / abs(whole or paper)
    print("| %s | %.5g | %.5g | %+.2f %% |" % (name, paper, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.6g is not %.6g (%.2f %%)" % (name, found, paper, off))


def solve(study):
    return sim.solve(study, timeout=600)


def said(study, level=None):
    return [t for lv, t in sim.precheck(study) if level in (None, lv)]


def over_time(study, start, duration, moments):
    sim.set_settings(
        study,
        dict(over_time=True, start_temperature=start, duration=duration, moments=moments),
    )


def heat_store(study, part):
    """J/(m3 K)"""
    props = sim.study_material(study, part)[1]
    return props["density"] * props["specific_heat"]


# -- heat over time --------------------------------------------------------------------------------
@case
def half_infinite_wall(doc):
    """Incropera 5.7: a long bar whose end is suddenly 100 degrees hotter, erfc(x / 2 sqrt(a t)); put into
    hot air at its end; and heated evenly there."""
    L, k, t = 200.0, 50.0, 60.0
    part = body(doc, Part.makeBox(L, 10, 10), k=k)
    study = study_of(doc, "thermal", [part], 5)
    over_time(study, 20.0, t, 20)
    a = k / heat_store(study, part)
    load(study, "applied_temperature", on(part, "x", 0), temperature=120.0)
    solve(study)
    for x in (10.0, 30.0, 60.0):
        want = 20 + 100 * math.erfc(x * 1e-3 / (2 * math.sqrt(a * t)))
        res = sim.results(study)
        k_ = min(range(len(res.points)), key=lambda i: abs(res.points[i].x - x))
        x_ = res.points[k_].x
        want = 20 + 100 * math.erfc(x_ * 1e-3 / (2 * math.sqrt(a * t)))
        check("hot end, %.0f mm in" % x_, want, res.values("temperature")[k_], 1.0, 100)
    sim.delete_item(sim.items(study, "load")[0])
    air = load(study, "convection", on(part, "x", 0), film=2000.0, ambient=120.0)
    solve(study)
    b = 2000.0 * math.sqrt(a * t) / k
    want = 20 + 100 * (1 - math.exp(b * b) * math.erfc(b))
    check("hot air, its face", want, at(study, "temperature", x=0), 1.0, 100)
    sim.delete_item(air)
    load(study, "heat_source", on(part, "x", 0), magnitude=5.0)
    solve(study)
    want = 20 + 2 * 5e4 * math.sqrt(a * t / math.pi) / k
    check("heated evenly, its face", want, at(study, "temperature", x=0), 1.0, want - 20)


@case
def lump_with_heat(doc):
    """A small block with its own heat in moving air: T = Tair + P/hA (1 - exp(-t hA/mc)); without air it
    warms by P t / m c, and that much heat (J) is in it."""
    part = body(doc, Part.makeBox(10, 10, 10), k=400.0)
    study = study_of(doc, "thermal", [part], 4)
    over_time(study, 20.0, 600.0, 12)
    mc = heat_store(study, part) * 1e-6
    load(study, "internal_heat", [(part, "")], magnitude=2.0)
    done = solve(study)
    check("no air, warmer by", 2.0 * 600 / mc, done["stats"]["temperature"]["max"] - 20, 0.1)
    check("no air, heat in it (J)", 1200.0, done["moments"][-1]["energy"], 0.1)
    faces = [(part, "Face%d" % k) for k in range(1, 7)]
    load(study, "convection", faces, film=40.0, ambient=20.0)
    solve(study)
    ha = 40.0 * 6e-4
    for row in sim.summary(study)["moments"][1:]:
        want = 2.0 / ha * (1 - math.exp(-row["seconds"] * ha / mc))
        check("in air, %.0f s" % row["seconds"], want, row["max"] - 20, 1.0, 2.0 / ha)


@case
def settles_when(doc):
    """"It settles after": a thin plate and a thick block side by side settle at the slower one's time."""
    thin = body(doc, Part.makeBox(20, 20, 1), "Thin", k=400.0)
    thick = body(doc, Part.makeBox(20, 20, 20, V(50, 0, 0)), "Thick", k=400.0)
    study = study_of(doc, "thermal", [thin, thick], 5)
    over_time(study, 20.0, 60.0, 4)
    mc = heat_store(study, thick) * 8e-6
    for part in (thin, thick):
        faces = [(part, "Face%d" % k) for k in range(1, 7)]
        load(study, "convection", faces, film=50.0, ambient=100.0)
    # (99 % of the change)
    tau = mc / (50.0 * 24e-4)
    want = tau * math.log(100.0)
    for duration in (3.0 * tau, 8.0 * tau):
        over_time(study, 20.0, duration, 24)
        found = solve(study)["settling"]
        if (duration > want) != found["settled"]:
            bad("settled after %.0f s of %.0f: %s" % (duration, want, found))
        check("it settles after (s)", want, found["after"], 12.0)


# -- load cases ------------------------------------------------------------------------------------
@case
def cases_add_up(doc):
    """Superposition: with the loads A, B and both, both = A + B node by node, in heat and in stress."""
    part = body(doc, Part.makeBox(100, 20, 10))
    study = study_of(doc, "thermal_stress", [part], 8, stress_free=0.0)
    hold(study, on(part, "x", 0))
    ends = on(part, "x", 100)
    load(study, "applied_temperature", on(part, "x", 0), temperature=0.0)
    hot = load(study, "heat_source", ends, magnitude=8.0)
    second = sim.add_load_case(study, "Force", copy_from="1")
    both = sim.add_load_case(study, "Both", copy_from="1")
    del hot
    for item in sim.items(study, "load", second):
        if sim.item_data(item)["kind"] == "heat_source":
            sim.update_item(item, suppressed=True)
    options = {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1.0]}
    for one in (second, both):
        sim.add_item(study, "load", "force", ends, options, case=one)
    solve(study)
    for key in ("temperature", "dz", "dx", "sxx"):
        a, b, c = (sim.results(study, one).values(key) for one in ("1", second, both))
        off = max(abs(x + y - z) for x, y, z in zip(a, b, c))
        top = max(abs(z) for z in c)
        if off > 1e-4 * top:
            bad("superposition of %s: %.3g of %.3g" % (key, off, top))
    print("cases add up", flush=True)


# -- shaking ---------------------------------------------------------------------------------------
@case
def beam_shaken_at_its_end(doc):
    """A cantilever with a swinging force at its end (Bishop and Johnson's receptance): F / (E I b3) x
    (cos bL sinh bL - sin bL cosh bL) / (1 + cos bL cosh bL), below, between and above its modes."""
    L, b, h = 300.0, 20.0, 5.0
    part = body(doc, Part.makeBox(L, b, h, V(0, -b / 2, -h / 2)))
    study = study_of(doc, "modal", [part], 5)
    hold(study, on(part, "x", 0))
    push(study, on(part, "x", L), 1.0, (0, 0, 1))
    stiff, line = 2e5 * b * h**3 / 12, 8e-9 * b * h
    for hz in (15.0, 80.0, 150.0, 420.0):
        sim.set_settings(study, dict(shake=True, shake_hz=hz, damping=0.01, shake_by="loads"))
        done = solve(study)
        z = (line * (2 * math.pi * hz) ** 2 / stiff) ** 0.25
        c, s, ch, sh = math.cos(z * L), math.sin(z * L), math.cosh(z * L), math.sinh(z * L)
        tip = abs((c * sh - s * ch) / (stiff * z**3 * (1 + c * ch)))
        study_shape = sim.results(study, "s1")
        found = mean(
            abs(v)
            for p, v in zip(study_shape.points, study_shape.values("dz"))
            if near(p.x, L, 1e-6)
        )
        check("shaken at %g Hz, its end (mm)" % hz, tip, found, 3.0)
        if done["shake"]["most"] < 0.97 * tip:  # (between two modes the end swings less than the middle)
            bad("shaken at %g Hz: says %s at most" % (hz, done["shake"]["most"]))


@case
def shaken_too_fast(doc):
    """Faster than the vibrations that were looked for: said, and no "nearest vibration" that is not."""
    from fission180 import simulation_results as results_data

    part = body(doc, Part.makeBox(30, 10, 10))
    study = study_of(doc, "modal", [part], 15, shake=True, shake_hz=1e6, damping=1.0)
    hold(study, on(part, "x", 0))
    push(study, on(part, "x", 30), 1.0, (0, 0, 1))
    solve(study)
    state, _head, words = results_data.verdict(study)
    if state == "above" or not any("looked for only up to" in w for w in words):
        bad("1 MHz: %s, %s" % (state, words))
    if any("nearest vibration" in w for w in words):
        bad("1 MHz: a nearest vibration is named: %s" % words)
    sim.set_settings(study, {"shake_hz": 200.0})
    solve(study)
    if any("looked for only" in w for w in results_data.verdict(study)[2]):
        bad("200 Hz: %s" % results_data.verdict(study)[2])


@case
def heat_in_few_steps(doc):
    """Two moments for the whole time, short, middling and long: a bar in hot air at its end against
    the series (Heisler), at its far end."""
    L, film = 0.060, 1000.0
    part = body(doc, Part.makeBox(60, 10, 10))
    study = study_of(doc, "thermal", [part], 4)
    load(study, "convection", on(part, "x", 0), film=film, ambient=120.0)
    biot, terms = film * L / 50.0, []
    for n in range(40):
        low, high = n * math.pi, n * math.pi + math.pi / 2
        for _k in range(60):
            z = (low + high) / 2
            if (z * math.sin(z) - biot * math.cos(z)) * (-1) ** n > 0:
                high = z
            else:
                low = z
        terms.append((z, 4 * math.sin(z) / (2 * z + math.sin(2 * z))))
    for duration in (20.0, 300.0, 3000.0):
        over_time(study, 20.0, duration, 2)
        solve(study)
        fourier = 50.0 / heat_store(study, part) * duration / L**2
        left = sum(c * math.exp(-z * z * fourier) for z, c in terms)
        found = at(study, "temperature", x=60)
        check("two moments in %g s" % duration, 20 + 100 * (1 - left), found, 1.0, 100)


@case
def print_is_never_flattered(doc):
    """The lowest safety factor of a bent print is not above the one of a sandwich beam whose solid skin
    breaks first, whatever the infill, the walls and the way up."""
    from fission180 import material as materials

    L, b, h = 120.0, 16.0, 12.0
    for infill, walls, layers, up in ((20, 3, 5, "z"), (60, 0, 5, "z"), (20, 3, 5, "x"), (100, 3, 5, "x")):
        direction = [1.0, 0, 0] if up == "x" else [0, 0, 1.0]
        opts = dict(infill=float(infill), walls=walls, layers=layers, direction=direction)
        part, study = _printed(doc, Part.makeBox(L, b, h), 4.0, **opts)
        materials.assign(part, "pla")
        hold(study, on(part, "x", 0))
        push(study, on(part, "x", L), 20.0, (0, 0, -1))
        solve(study)
        printed = sim.study_material(study, part)[1]["printed"]
        side, flat = print_core.skins(printed)
        _r, share, _s = print_core.infill_shares(printed)
        high = side if up == "x" else flat
        inside = max(b - 2 * side, 0) * max(h - 2 * high, 0) ** 3 / 12
        whole = b * h**3 / 12
        skin = 20.0 * (L / 2) * (h / 2) / (whole - inside + share * inside)
        strong = sim.core.strength(printed["solid"], "yield") * (printed["across"] if up == "x" else 1.0)
        res = sim.results(study)
        found = min(
            v for p, v in zip(res.points, res.values("safety")) if abs(p.x - L / 2) < 4
        )
        print("| print %d %%, %s up | %.3g | %.3g |" % (infill, up, strong / skin, found), flush=True)
        if found > 1.03 * strong / skin:
            bad("a print of %d %%, %s up, is flattered: %s, on paper %s" % (infill, up, found, strong / skin))


# -- 3D-printed bodies -----------------------------------------------------------------------------
def _printed(doc, shape, size, **options):
    part = body(doc, shape, gpa=3.0, nu=0.35, density=1.24)
    study = study_of(doc, "static_stress", [part], size)
    printing.set_options(study, part, options)
    return part, study


@case
def laminate(doc):
    """A printed bar with solid top layers and infill between, as a sandwich beam (Timoshenko, with
    the shear of its core): bent, and pulled (rule of mixtures)."""
    L, b, h, t = 160.0, 20.0, 12.0, 2.0
    opts = dict(infill=30.0, walls=0, line_width=0.4, layers=10, layer_height=0.2)
    part, study = _printed(doc, Part.makeBox(L, b, h), 2.5, **opts)
    hold(study, on(part, "x", 0))
    item = push(study, on(part, "x", L), 10.0, (0, 0, -1))
    solve(study)
    solid = 3000.0 * print_core.ALONG_STIFF
    _r, share, _strong = print_core.infill_shares(print_core.options(opts))
    core_e = solid * share
    inside = h - 2 * t
    bend = solid * b * (h**3 - inside**3) / 12 + core_e * b * inside**3 / 12
    shear = core_e * print_core.ACROSS_STIFF / 2.7 * b * (h - t) ** 2 / inside

    def along(key, x):
        """A movement on the middle line (away from the ends, where the push and the holding bite)."""
        res = sim.results(study)
        rows = [(p.x, v) for p, v in zip(res.points, res.values(key)) if abs(p.x - x) < 4]
        return mean(v for _x, v in rows)

    def bent(x):
        return 10 * (L * x * x / 2 - x**3 / 6) / bend + 10 * x / shear

    found = -(along("dz", 130) - along("dz", 30))
    # (elements 1.2 times the solid layers: 8 % too soft, as the program's own note says; at 2.5 times
    # 34 %, so the error is the mesh's, and to the safe side)
    check("sandwich bar, bent (mm)", bent(130) - bent(30), found, 10.0)
    sim.update_item(item, opts={"vector": [1.0, 0.0, 0.0], "magnitude": 100.0})
    solve(study)
    pull = solid * b * 2 * t + core_e * b * inside
    found = along("dx", 120) - along("dx", 40)
    check("sandwich bar, pulled (mm)", 100 * 80 / pull, found, 5.0)


@case
def nothing_but_infill(doc):
    """No walls, no top layers: the infill's own law; and nothing at all is refused in words."""
    for infill in (10.0, 50.0, 100.0):
        opts = dict(infill=infill, walls=0, layers=0)
        part, study = _printed(doc, Part.makeBox(100, 20, 20), 8.0, **opts)
        slide(study, on(part, "x", 0), on(part, "y", 0), on(part, "z", 0))
        push(study, on(part, "x", 100), 40.0, (1, 0, 0))
        solve(study)
        r = infill / 100.0
        share = 1.0 if r == 1 else r**1.74 * (0.651 + 0.349 * r**4)
        want = 40.0 / 400 / (2100.0 * share) * 100
        check("only infill, %g %%" % infill, want, at(study, "dx", x=100), 0.5)
    part, study = _printed(doc, Part.makeBox(100, 20, 20), 8.0, infill=0.0, walls=0, layers=0)
    hold(study, on(part, "x", 0))
    push(study, on(part, "x", 100), 40.0, (1, 0, 0))
    if not said(study, "error"):
        bad("a print of nothing at all is not refused before the solve: %s" % said(study))


@case
def slanted_layers(doc):
    """Pulled at an angle to its layers a print breaks where (pull across, shear along) say: the safety
    factor against the formula, for four angles."""
    limit = {}
    for degrees in (0, 30, 60, 90):
        a = math.radians(degrees)
        part, study = _printed(
            doc, Part.makeBox(60, 20, 20), 8.0, infill=100.0,
            direction=[math.sin(a), 0.0, math.cos(a)],
        )
        from fission180 import material as materials

        materials.assign(part, "pla")
        slide(study, on(part, "x", 0), on(part, "y", 0), on(part, "z", 0))
        push(study, on(part, "x", 60), 4000.0, (1, 0, 0))
        done = solve(study)
        props = sim.study_material(study, part)[1]
        strong, across = sim.core.strength(props["printed"]["solid"], "yield"), props["printed"]["across"]
        stress = 10.0
        pull, shear = stress * math.sin(a) ** 2, stress * math.sin(a) * math.cos(a)
        apart = math.sqrt(pull**2 + 3 * shear**2)
        want = min(strong / stress, strong * across / apart if apart > 1e-9 else 99)
        res = sim.results(study)
        middle = [v for p, v in zip(res.points, res.values("safety")) if 20 < p.x < 40]
        check("layers %d degrees off" % degrees, want, mean(middle), 1.5)
        limit[degrees] = done["stats"]["safety"]["min"]
    print("lowest:", limit, flush=True)


# -- set up wrongly --------------------------------------------------------------------------------
@case
def wrong_settings(doc):
    """Impossible values do not get into a solve, or are said."""
    part = body(doc, Part.makeBox(60, 20, 10))
    study = study_of(doc, "thermal", [part], 8)
    load(study, "applied_temperature", on(part, "x", 0), temperature=80.0)
    for start, duration, moments in ((-400.0, 10.0, 5), (20.0, -5.0, 5), (20.0, 10.0, 0)):
        try:
            over_time(study, start, duration, moments)
        except sim.SimulationError as exc:
            print("refused:", exc, flush=True)
            continue
        opts = sim.settings(study)
        if opts["start_temperature"] < -273.15 or opts["duration"] <= 0 or opts["moments"] < 1:
            bad("heat over time takes %s" % ((start, duration, moments),))
    over_time(study, 80.0, 60.0, 4)
    if not any("nothing" in t.lower() for t in said(study)):
        bad("everything at 80 from the start: %s" % said(study))
    # a material without a specific heat
    from fission180 import material as materials

    materials.assign(part, "carbon_fibre")
    if not any("specific heat" in t.lower() for t in said(study, "error")):
        bad("no specific heat: %s" % said(study))
    steel = body(doc, Part.makeBox(60, 20, 10, V(0, 50, 0)))
    metal = study_of(doc, "static_stress", [steel], 8)
    hold(metal, on(steel, "x", 0))
    push(metal, on(steel, "x", 60), 10.0, (0, 0, -1))
    printing.set_options(metal, steel, {})
    if not any("plastics" in t for t in said(metal)):
        bad("printed steel: %s" % said(metal))
    shaken = study_of(doc, "modal", [steel], 8, shake=True, shake_hz=0.0, damping=0.0)
    hold(shaken, on(steel, "x", 0))
    if not said(shaken, "error"):
        bad("shaking with nothing that pushes is not refused: %s" % said(shaken))
    opts = sim.settings(shaken)
    if opts["shake_hz"] <= 0 or opts["damping"] <= 0:
        bad("shaking at %s Hz, damping %s" % (opts["shake_hz"], opts["damping"]))


@case
def on_their_own_mesh(doc):
    """What is drawn stands on the mesh of its own solve: also after two solves of which only the last is
    looked at, and in a new design with the name of one that was closed (2026-12-30: FreeCAD gives a mesh the
    name of one that is gone, and the old one's places were drawn with the new values)."""
    from fission180 import simulation_results as results_data

    def pulled(doc, length):
        part = body(doc, Part.makeBox(length, 10, 10))
        study = study_of(doc, "static_stress", [part], 5)
        hold(study, on(part, "x", 0))
        push(study, on(part, "x", length), 1000.0, (1, 0, 0))
        solve(study)
        return study

    def drawn(study, what, length):
        data, own = results_data.data(study), sim.results(study)
        try:
            there = len(data.values("von_mises"))
        except sim.SimulationError as exc:
            there = str(exc)
        if (there, round(float(data.points[:, 0].max()), 6)) != (len(own.node_ids), length):
            bad("%s: %s places up to x = %g, not %d up to %g" % (what, there, data.points[:, 0].max(), len(own.node_ids), length))
        return data

    study = pulled(doc, 20.0)
    first, name = drawn(study, "solved once", 20.0), sim.results(study).result.Mesh.Name
    for size in (4.0, 3.0, 2.5):
        sim.set_settings(study, {"mesh": {"size_mm": size}})
        solve(study)
        if size < 4.0 and sim.results(study).result.Mesh.Name == name:
            break
    else:
        bad("no mesh with the name of an earlier one: this check says nothing")
    drawn(study, "solved twice, looked at once", 20.0)
    if results_data.ResultData(study, like=results_data.data(study)).points is not results_data.data(study).points:
        bad("two results of one solve do not share their mesh")
    called = doc.Name
    App.closeDocument(called)
    doc = App.newDocument(called)
    drawn(pulled(doc, 30.0), "a design with the name of a closed one", 30.0)
    del first


@case
def they_live(doc):
    """Undo, clone, out of date, save and reopen, the report, of each of the four."""
    from fission180 import simulation_results as results_data

    doc.UndoMode = 1
    part = body(doc, Part.makeBox(60, 20, 10), gpa=3.0, density=1.24)
    timed = study_of(doc, "thermal", [part], 8)
    load(timed, "applied_temperature", on(part, "x", 0), temperature=80.0)
    over_time(timed, 20.0, 60.0, 4)
    shaken = study_of(doc, "modal", [part], 8, shake=True, shake_hz=100.0)
    hold(shaken, on(part, "x", 0))
    push(shaken, on(part, "x", 60), 1.0, (0, 0, -1))
    printed = study_of(doc, "static_stress", [part], 8)
    hold(printed, on(part, "x", 0))
    push(printed, on(part, "x", 60), 1.0, (0, 0, -1))
    printing.set_options(printed, part, {"infill": 40.0})
    sim.add_load_case(printed, "Second", copy_from="1")
    studies = {"time": timed, "shake": shaken, "print": printed}
    before = {}
    for name, study in studies.items():
        solve(study)
        before[name] = sim.summary(study)
        if sim.out_of_date(study):
            bad("%s: out of date right after its solve" % name)
        path = os.path.join(tempfile.mkdtemp(), name + ".html")
        results_data.write_report(study, path)
        text = open(path, encoding="utf-8").read()
        words = {"time": "Heat over time", "shake": "Shaking at", "print": "ESTIMATE"}[name]
        if words not in text:
            bad("%s: its report has no %r" % (name, words))
        copy = sim.clone_study(study)
        if sim.study_data(copy).get("printed") != sim.study_data(study).get("printed"):
            bad("%s: the clone's print settings" % name)
        if sim.settings(copy) != sim.settings(study) or sim.summary(copy):
            bad("%s: the clone differs" % name)
    for moment, warmed in ((0, False), (4, True)):
        text = " ".join(results_data.verdict(timed, case=sim.rules.moment_id(moment, "1"))[2])
        if ("Since the start" in text) != warmed:
            bad("moment %d, the heat it has taken up: %s" % (moment, text))
    for name, change in (
        ("time", lambda s: sim.set_settings(s, {"start_temperature": 30.0})),
        ("shake", lambda s: sim.set_settings(s, {"damping": 5.0})),
        ("print", lambda s: printing.set_options(s, part, {"infill": 60.0})),
    ):
        doc.openTransaction("Change")
        change(studies[name])
        doc.commitTransaction()
        if not sim.out_of_date(studies[name]):
            bad("%s: a changed setting leaves it up to date" % name)
        doc.undo()
        if sim.out_of_date(studies[name]):
            bad("%s: undo leaves it out of date" % name)
    path = os.path.join(tempfile.mkdtemp(), "second.FCStd")
    names = {k: s.Name for k, s in studies.items()}
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    for name, inner in names.items():
        study = doc.getObject(inner)
        if sim.out_of_date(study) or sim.summary(study) != before[name]:
            bad("%s: reopened, out of date %s" % (name, sim.out_of_date(study)))
        if sim.results(study) is None or not results_data.verdict(study)[1]:
            bad("%s: reopened without results" % name)


@case
def breaks_first(doc):
    """A material whose card has the yield strength above the ultimate one (PLA 35.9 over 26.4 MPa): the
    lower one counts everywhere, and it is said; steel stays as it was."""
    from fission180 import material as materials
    from fission180 import simulation_dialogs, simulation_results as results_data
    from fission180.ai.actions import simulate_actions

    words = "breaks before it yields"
    own = materials.create_user_material(
        "Brittle of my own",
        "steel",
        2.0,
        {"YieldStrength": "50", "UltimateTensileStrength": "30"},
    )
    studies, parts = {}, {}
    for number, (name, key, printed, strong) in enumerate(
        (
            ("solid", "pla", None, 26.4),
            ("printed", "pla", {"infill": 100.0}, 26.4),
            ("half", "pla", {"infill": 50.0, "walls": 0, "layers": 0}, None),
            ("own", own, None, 30.0),
            ("steel", "steel", None, None),
        )
    ):
        part = body(doc, Part.makeBox(60, 20, 10, V(0, 40 * number, 0)))
        materials.assign(part, key)
        study = studies[name] = study_of(doc, "static_stress", [part], 8)
        parts[name] = part
        if printed:
            printing.set_options(study, part, printed)
        slide(study, on(part, "x", 0), on(part, "y", 40 * number), on(part, "z", 0))
        stress = 100.0 if name == "steel" else 5.0
        item = push(study, on(part, "x", 60), 200.0 * stress, (1, 0, 0))
        second = sim.add_load_case(study, "Twice", copy_from="1")
        solve(study)
        props = sim.study_material(study, part)[1]
        card = props["printed"]["solid"] if printed else props
        lower = name != "steel"
        if sim.core.breaks_first(card) != lower:
            bad("%s: yield %s, ultimate %s" % (name, card["yield_mpa"], card["ultimate_mpa"]))
        if strong is None:
            strong = min(card["yield_mpa"], card["ultimate_mpa"])
            if printed:
                strong *= print_core.infill_shares(props["printed"])[2]
        row = results_data.body_rows(study)[0]
        check("%s: safety factor" % name, strong / stress, row["safety_min"], 1.5)
        shown = simulation_dialogs._props_text(name, props, "yield")
        report = os.path.join(tempfile.mkdtemp(), "r.html")
        results_data.write_report(study, report)
        table = results_data.core.body_table("static_stress", [row])[1][0][2]
        said_in = {
            "results": " ".join(results_data.verdict(study)[2]),
            "the other load case": " ".join(results_data.verdict(study, case=second)[2]),
            "Study Materials": shown,
            "the report": open(report, encoding="utf-8").read().replace("&#x27;", "'"),
            "the AI's material": str(simulate_actions._material_row(name, props, "body")),
        }
        for where, text in said_in.items():
            if (words in text) != lower:
                bad("%s: %s %s it" % (name, where, "says" if not lower else "does not say"))
        if ("lower than yield" in table) != lower:
            bad("%s: the table per body: %s" % (name, table))
        if "%s" % sim.core.fmt(props["yield_mpa"]) not in shown or "Ultimate" not in shown:
            bad("%s: Study Materials hides a strength: %s" % (name, shown))
        if lower and not printed:
            # (by the ultimate strength on purpose: the same number, nothing to explain)
            sim.set_body_basis(study, part, "ultimate")
            solve(study)
            check("%s, ultimate" % name, strong / 5.0, results_data.min_safety(study), 1.5)
            if words in " ".join(results_data.verdict(study)[2]):
                bad("%s: explained without need" % name)
            sim.set_body_basis(study, part, "yield")
            solve(study)
        if name == "solid":
            sim.update_item(item, opts={"vector": [1.0, 0.0, 0.0], "magnitude": 6000.0})
            solve(study)  # (30 MPa: under the yield strength, over the ultimate one)
            head = results_data.verdict(study, case="1")[1]
            print(head, flush=True)
            if "the part breaks" not in head:
                bad("pulled beyond its strength: %s" % head)
    # the other study types that look at the strength
    part = parts["own"]
    for name, kind, extra in (
        ("buckling", "buckling", {}),
        ("shaking", "modal", {"shake": True, "shake_hz": 100.0}),
    ):
        study = studies[name] = study_of(doc, kind, [part], 8, **extra)
        hold(study, on(part, "x", 0))
        push(study, on(part, "x", 60), 100.0, (-1, 0, 0))
        solve(study)
        text = " ".join([results_data.verdict(study)[1]] + results_data.verdict(study)[2])
        print(text, flush=True)
        if "ultimate tensile strength" not in text:
            bad("%s does not say which strength counts: %s" % (name, text))
    path = os.path.join(tempfile.mkdtemp(), "lower.FCStd")
    before = {n: (s.Name, sim.summary(s), results_data.verdict(s)) for n, s in studies.items()}
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    for name, (inner, summary, verdict) in before.items():
        study = doc.getObject(inner)
        if sim.out_of_date(study) or (sim.summary(study), results_data.verdict(study)) != (summary, verdict):
            bad("%s: reopened it says something else" % name)


def main():
    done, only = 0, os.environ.get("SECOND_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Second")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    from fission180 import material as materials

    for row in materials.user_entries():  # (none stays behind in this profile's own materials)
        if row["label"] == "Brittle of my own":
            materials.delete_user_material(row["key"])
    tidy()
    print("\nsecond done %d" % done, flush=True)
    os._exit(0)
