# SPDX-License-Identifier: LGPL-2.1-or-later
"""Modal Frequencies and Structural Buckling against textbook formulas (Euler and Bernoulli's
beam, a mass on a spring, Euler's column held four ways), and what a person does with such a study:
an inch design, two bodies, a component, a suppressed load, undo, save and reopen. Real FreeCAD, no
window; run by unit/test_sim_studies_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "modes BAD <what>" for what is wrong and
"modes done <n>"."""

import math
import os
import tempfile
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_studies_core as rules
from Fission180Tests.headless.sim_benchmarks import make_body, material, near, one_face

V = App.Vector
CASES = []


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\nmodes BAD %s" % text, flush=True)


def check(name, formula, found, tolerance=3.0):
    off = 100.0 * (found - formula) / formula if formula else 0.0
    print("| %s | %.4g | %.4g | %+.1f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.5g is not %.5g (%.1f %%)" % (name, found, formula, off))
    return off


def face(body, axis, where):
    return (body, one_face(body, lambda f: near(getattr(f.CenterOfMass, axis), where)))


class Bar:
    """A steel bar along X, b wide (Y), h high (Z), its axis through (0, 0)."""

    def __init__(self, doc, kind, L=200.0, b=20.0, h=10.0, mesh=None, shape=None):
        self.L, self.b, self.h = L, b, h
        self.body = make_body(doc, shape or Part.makeBox(L, b, h, V(0, -b / 2, -h / 2)), "Bar")
        self.study = sim.create_study(doc, kind, study_bodies=[self.body])
        if mesh:
            sim.set_settings(self.study, {"mesh": mesh})
        props = material(self.study, self.body)
        self.E, self.rho = props["youngs_mpa"], props["density"] * 1e-12
        self.A = b * h
        self.soft, self.stiff = b * h**3 / 12.0, h * b**3 / 12.0

    def hold(self, where, kind="fixed", **options):
        return sim.add_item(
            self.study, "constraint", kind, [face(self.body, "x", where)], options or None
        )

    def push(self, force, where=None, **more):
        """A force along X: above 0 presses the bar together from its end."""
        options = {"magnitude": force, "direction": "vector", "vector": [-1.0, 0.0, 0.0]}
        options.update(more)
        where = self.L if where is None else where
        return sim.add_item(self.study, "load", "force", [face(self.body, "x", where)], options)

    def solve(self):
        return sim.solve(self.study, timeout=600)

    def beam_hz(self, root, inertia=None):
        """Euler and Bernoulli: root^2 / (2 pi L^2) sqrt(E I / (rho A))."""
        inertia = inertia or self.soft
        return (
            root**2 / (2 * math.pi * self.L**2) * math.sqrt(self.E * inertia / (self.rho * self.A))
        )

    def euler(self, k, inertia=None):
        """Euler's column: pi^2 E I / (k L)^2."""
        return math.pi**2 * self.E * (inertia or self.soft) / (k * self.L) ** 2


def change(item, **options):
    sim.update_item(item, opts=dict(sim.item_data(item)["options"], **options))


def hz(done):
    return [r["hz"] for r in done["modes"] if not r["rigid"]]


@case
def cantilever(doc):
    bar = Bar(doc, "modal")
    bar.hold(0)
    done = bar.solve()
    found = hz(done)
    if len(found) != 8 or any(r["rigid"] for r in done["modes"]):
        bad("cantilever: %d modes, asked 8" % len(found))
    check("cantilever, 1st bending (Hz)", bar.beam_hz(1.8751), found[0])
    check("cantilever, 1st bending the stiff way", bar.beam_hz(1.8751, bar.stiff), found[1])
    check("cantilever, 2nd bending", bar.beam_hz(4.6941), found[2])
    # (the share of the mass in the first bending mode of a cantilever: 61.3 %)
    check("cantilever, mass in the 1st mode (%)", 61.3, 100 * done["modes"][0]["mass"][2], 2.0)
    res = sim.results(bar.study)
    sizes = res.values("mode")
    if not near(max(sizes), 1.0) or min(sizes) > 1e-6:
        bad("cantilever: the shape goes from %s to %s" % (min(sizes), max(sizes)))
    tip = max(range(len(sizes)), key=lambda k: sizes[k])
    if not near(res.points[tip].x, 200.0):
        bad("cantilever: the largest movement is at x %s" % res.points[tip].x)
    # (along the bar the shape is the beam's: at half length 0.3395 of the tip's)
    middle = [v for p, v in zip(res.points, sizes) if abs(p.x - 100.0) < 4.0]
    check("cantilever, shape at half length", 0.3395, sum(middle) / len(middle), 4.0)


@case
def free_beam(doc):
    bar = Bar(doc, "modal")
    done = bar.solve()
    rigid = [r for r in done["modes"] if r["rigid"]]
    if len(rigid) != 6 or len(hz(done)) != 8:
        bad("free beam: %d rigid and %d other modes" % (len(rigid), len(hz(done))))
    if not any("moving or turning as a whole" in n for n in done["words"]):
        bad("free beam: the notes do not say what the 0 Hz modes are: %s" % done["words"])
    check("free beam, 1st bending (Hz)", bar.beam_hz(4.7300), hz(done)[0])
    if sim.shown_case(bar.study) != "m7":
        bad("free beam: shows %s first" % sim.shown_case(bar.study))


@case
def finer_is_nearer(doc):
    """A slim bar on a coarse and on a finer mesh: the finer one is nearer the formula."""
    off = []
    for size in (20.0, 5.0):
        bar = Bar(doc, "modal", 400.0, 10.0, 6.0, {"size_mm": size, "thin_walls": False})
        bar.hold(0)
        sim.set_settings(bar.study, {"modes": 1})
        off.append(
            abs(
                check(
                    "slim cantilever, %g mm mesh" % size,
                    bar.beam_hz(1.8751),
                    hz(bar.solve())[0],
                    6.0,
                )
            )
        )
    if off[1] > off[0]:
        bad("a finer mesh is farther from the formula: %s" % off)


@case
def mass_on_a_beam(doc):
    """A 0.5 kg point mass on the end (Rayleigh: 33 / 140 of the beam's own mass counts), and
    one 60 mm above it (its lever makes it slower)."""
    bar = Bar(doc, "modal")
    bar.hold(0)
    end = face(bar.body, "x", 200.0)
    item = sim.add_item(bar.study, "load", "point_mass", [end], {"mass": 0.5, "point": [200, 0, 0]})
    own = 33.0 / 140.0 * bar.rho * bar.A * bar.L
    k = 3 * bar.E * bar.soft / bar.L**3
    first = hz(bar.solve())[0]
    said = [text for _level, text in sim.precheck(bar.study)]
    if said:  # (it needs no gravity: it swings along)
        bad("a mass on the end: %s" % said)
    check("0.5 kg on the end (Hz)", math.sqrt(k / (0.5e-3 + own)) / (2 * math.pi), first)
    sim.update_item(item, opts={"mass": 0.5, "point": [260.0, 0, 0]})
    # (a rigid arm e: the mass moves by u + e t; 2 x 2 stiffness of the beam's end)
    e, L, EI, m = 60.0, 200.0, bar.E * bar.soft, 0.5e-3
    # flexibility at the mass: L^3/3EI + e L^2/EI + e^2 L/EI
    soft = L**3 / (3 * EI) + e * L**2 / EI + e**2 * L / EI
    check(
        "0.5 kg 60 mm beyond the end",
        1 / math.sqrt(soft * m) / (2 * math.pi),
        hz(bar.solve())[0],
        6.0,
    )


@case
def preload(doc):
    """A beam between two pins pulled and pushed along its axis: f = f0 sqrt(1 + P / Pcr)."""
    bar = Bar(doc, "modal")
    bar.hold(0)
    P = bar.euler(2.0)
    base = hz(bar.solve())[0]
    load = bar.push(0.5 * P)
    if hz(bar.solve())[0] != base:
        bad("preload off: the force changed the frequency")
    if not any(rules.LOADS_IGNORED == t for _l, t in sim.precheck(bar.study)):
        bad("preload off: nothing says that the loads are left out")
    sim.set_settings(bar.study, {"preload": True})
    # (a cantilever's first mode follows this within 3 %: Blevins)
    check("pressed with half the buckling load", base * math.sqrt(0.5), hz(bar.solve())[0], 4.0)
    change(load, magnitude=-0.5 * P)
    check("pulled with half the buckling load", base * math.sqrt(1.5), hz(bar.solve())[0], 4.0)
    change(load, magnitude=1.5 * P)
    done = bar.solve()
    if not done["modes"][0]["buckled"] or not any("buckles" in n for n in done["words"]):
        bad("pressed beyond buckling: %s %s" % (done["modes"][0], done["words"]))


@case
def euler_columns(doc):
    """Euler's column held four ways (effective length 2, 1, 0.699 and 0.5 times its own)."""
    guide = {"x": None, "y": 0.0, "z": 0.0}
    upright = {"x": False, "point": [200.0, 0.0, 0.0]}
    ends = (
        ("free at one end", 2.0, [(0, "fixed", {})]),
        (
            "pinned at both ends",
            1.0,
            [
                (0, "displacement", guide),
                (200, "displacement", guide),
                (0, "remote", {k: k == "x" for k in ("x", "y", "z", "rx", "ry", "rz")}),
            ],
        ),
        (
            "held at one, pinned at the other",
            0.6992,
            [(0, "fixed", {}), (200, "displacement", guide)],
        ),
        ("held at both ends", 0.5, [(0, "fixed", {}), (200, "remote", upright)]),
    )
    for name, k, held in ends:
        bar = Bar(doc, "buckling")
        for where, kind, options in held:
            bar.hold(where, kind, **options)
        bar.push(1000.0)
        done = bar.solve()
        check("column %s (x 1 kN)" % name, bar.euler(k) / 1000.0, done["modes"][0]["factor"], 5.0)
        if len(done["modes"]) != 3:
            bad("column %s: %d modes" % (name, len(done["modes"])))


@case
def too_much(doc):
    """Loads five times too large: the factor is 0.2, not the second mode's."""
    bar = Bar(doc, "buckling")
    bar.hold(0)
    P = bar.euler(2.0)
    load = bar.push(5.0 * P)
    done = bar.solve()
    check("5 times the buckling load", 0.2, done["modes"][0]["factor"])
    if not any("BUCKLES" in n for n in done["words"]):
        bad("5 times the buckling load: %s" % done["words"])
    change(load, magnitude=-P)
    try:
        bar.solve()
        bad("a pulled column buckled")
    except sim.SimulationError as exc:
        if "Turned round, they would buckle it at 1" not in str(exc):
            bad("a pulled column: %s" % exc)


@case
def plate_pressed(doc):
    """A thin square plate pressed on two edges, all four edges kept in its plane (simply
    supported): sigma = 4 pi^2 D / (b^2 t), Timoshenko."""
    a, t = 200.0, 2.0
    bar = Bar(doc, "buckling", a, a, t, {"size_mm": 10.0, "thin_walls": False})
    flat = {"x": None, "y": None, "z": 0.0}
    # (held along the lower edge of each side: a whole side face held would keep it upright)
    edges = [
        "Edge%d" % i
        for i, e in enumerate(bar.body.Shape.Edges, 1)
        if near(e.CenterOfMass.z, -t / 2) and near(e.Length, a)
    ]
    sim.add_item(bar.study, "constraint", "displacement", [(bar.body, e) for e in edges], flat)
    bar.hold(0, "remote", y=False, z=False, rx=False, ry=False, rz=False)
    sim.add_item(
        bar.study,
        "constraint",
        "remote",
        [face(bar.body, "y", -a / 2)],
        {"x": False, "z": False, "rx": False, "ry": False, "point": [100, -100, 0]},
    )
    bar.push(1000.0)
    D = bar.E * t**3 / (12 * (1 - 0.3**2))
    done = bar.solve()
    check(
        "square plate pressed (x 1 kN)",
        4 * math.pi**2 * D / a**2 * a / 1000.0,
        done["modes"][0]["factor"],
        6.0,
    )


@case
def two_bodies(doc):
    """Two bars that touch end to end are one beam (Bonded); an open contact is refused."""
    one = make_body(doc, Part.makeBox(120, 20, 10, V(0, -10, -5)), "One")
    two = make_body(doc, Part.makeBox(80, 20, 10, V(120, -10, -5)), "Two")
    study = sim.create_study(doc, "modal", study_bodies=[one, two])
    sim.add_item(study, "constraint", "fixed", [face(one, "x", 0)])
    props = material(study, one)
    f = 1.8751**2 / (2 * math.pi * 200.0**2)
    f *= math.sqrt(props["youngs_mpa"] * 100.0 / 12.0 / (props["density"] * 1e-12))
    done = sim.solve(study, timeout=600)
    check("two bars glued, 1st bending (Hz)", f, hz(done)[0])
    if sorted(done["bodies"]) != ["One", "Two"] or done["bodies"]["Two"]["mode_max"] < 0.99:
        bad("two bodies: %s" % done["bodies"])
    sim.set_settings(study, {"contacts": "separation"})
    if not any(level == "error" and "Separation" in t for level, t in sim.precheck(study)):
        bad("two bodies: an open contact is not refused")
    sim.set_settings(study, {"contacts": "sliding"})
    sim.set_settings(study, {"modes": 4})
    loose = sim.solve(study, timeout=600)
    rigid = [r for r in loose["modes"] if r["rigid"]]
    # (the second bar slides on the first's end face: two ways to slide, one to turn)
    if len(rigid) != 3:
        bad("two bodies, sliding: %d free movements, not 3" % len(rigid))


@case
def frequency_range(doc):
    bar = Bar(doc, "modal")
    bar.hold(0)
    sim.set_settings(bar.study, {"modes": 4})
    every = hz(bar.solve())
    sim.set_settings(bar.study, {"frequency_min": every[2] - 1.0, "frequency_max": 5000.0})
    found = hz(bar.solve())
    if not near(found[0], every[2]) or max(found) > 5000.0 or len(found) > 4:
        bad("range: %s of %s" % (found, every))
    sim.set_settings(bar.study, {"frequency_min": every[0] + 1, "frequency_max": every[1] - 1})
    try:
        bar.solve()
        bad("range: something was found between two modes")
    except sim.SimulationError as exc:
        if "frequency range" not in str(exc):
            bad("range: %s" % exc)
    sim.set_settings(bar.study, {"frequency_min": 500.0, "frequency_max": 100.0})
    said = [text for level, text in sim.precheck(bar.study) if level == "error"]
    if len(said) != 1 or "ends at 100 Hz" not in said[0]:
        bad("a range that ends before it starts: %s" % said)


@case
def a_study_lives(doc):
    """Undo, clone, the shown mode, out of date, save and reopen."""
    doc.UndoMode = 1
    bar = Bar(doc, "modal")
    bar.hold(0)
    sim.set_settings(bar.study, {"modes": 2})
    doc.openTransaction("New Study")
    second = sim.create_study(doc, "buckling", study_bodies=[bar.body])
    doc.commitTransaction()
    name = second.Name
    doc.undo()
    if doc.getObject(name) is not None or len(sim.studies(doc)) != 1:
        bad("undo of New Study left the study")
    done = bar.solve()
    if sim.solved_cases(bar.study) != ["m1", "m2"] or sim.shown_case(bar.study) != "m1":
        bad("modes: %s, shown %s" % (sim.solved_cases(bar.study), sim.shown_case(bar.study)))
    sim.set_active_case(bar.study, "m2")
    if sim.shown_case(bar.study) != "m2" or sim.out_of_date(bar.study):
        bad("showing mode 2: %s" % sim.shown_case(bar.study))
    if sim.active_case(bar.study) != "1" or len(sim.items(bar.study, None, "active")) != 1:
        bad("the setup's load case is %s" % sim.active_case(bar.study))
    copy = sim.clone_study(bar.study)
    if sim.study_data(copy)["type"] != "modal" or sim.settings(copy)["modes"] != 2:
        bad("clone: %s" % sim.study_data(copy))
    if sim.summary(copy):
        bad("clone: it has results")
    try:
        sim.add_load_case(bar.study)
        bad("a load case was added to a modal study")
    except sim.SimulationError:
        pass
    label = sim.case_label(bar.study, "m2")
    path = os.path.join(tempfile.mkdtemp(prefix="modes_"), "modes.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    study = sim.studies(again)[0]
    res = sim.results(study)
    if sim.out_of_date(study) or res is None or sim.shown_case(study) != "m2":
        bad("reopened: out of date %s, shown %s" % (sim.out_of_date(study), sim.shown_case(study)))
    elif sim.case_label(study, "m2") != label or not near(max(res.values("mode")), 1.0):
        bad("reopened: %s" % sim.case_label(study, "m2"))
    if len(sim.summary(study)["modes"]) != len(done["modes"]):
        bad("reopened: %s" % sim.summary(study).get("modes"))
    sim.set_settings(study, {"modes": 3})
    if not sim.out_of_date(study):
        bad("asking for more modes did not make the results out of date")
    App.closeDocument(again.Name)


@case
def bad_curves(doc):
    """A tube whose coarse curved elements turn inside out: they are made straight for every solve
    of a study (more modes than the first solve found, the three solves of a buckling study). The
    tube twists at n / (2 L) sqrt(G / rho), exactly."""
    L = 100.0
    body = make_body(doc, Part.makeCylinder(30, L).cut(Part.makeCylinder(10, L)), "Tube")
    low, top = face(body, "z", 0.0), face(body, "z", L)

    def study_of(kind):
        study = sim.create_study(doc, kind, study_bodies=[body])
        sim.set_settings(study, {"mesh": {"size_mm": 8.0}})
        return study

    def said(done):
        if sum("straight-sided" in n for n in done["notes"]) != 1:
            bad("bad curves: nothing had to be made straight: %s" % done["notes"])

    study = study_of("modal")
    sim.set_settings(study, {"modes": 3, "frequency_min": 15000.0})
    done = sim.solve(study, timeout=600)
    said(done)
    props = material(study, body)
    shear = props["youngs_mpa"] * 1e6 / (2 * (1 + props["poisson"]))
    twist = math.sqrt(shear / props["density"]) / (2 * L * 1e-3)
    if len(hz(done)) != 3 or min(hz(done)) < 15000.0:
        bad("bad curves: modes %s" % hz(done))
    check("free tube, 1st twisting (Hz)", twist, min(hz(done), key=lambda f: abs(f - twist)), 1.0)
    study = study_of("buckling")
    sim.add_item(study, "constraint", "fixed", [low])
    push = {"magnitude": 1e5, "direction": "vector", "vector": [0.0, 0.0, -1.0]}
    sim.add_item(study, "load", "force", [top], push)
    done = sim.solve(study, timeout=600)
    said(done)
    if len(done["modes"]) != 3 or done["modes"][0]["factor"] < 100:
        bad("bad curves: factors %s" % done["modes"])


@case
def an_older_study(doc):
    """A Static Stress study saved before the other types existed (fixtures/static_study_v1.FCStd):
    its results are still up to date, a new solve gives the same, and its body takes a study of
    another type."""
    import shutil

    from fission180 import simulation_results as results_data

    here = os.path.dirname(os.path.abspath(__file__))
    old = os.path.join(os.path.dirname(here), "fixtures", "static_study_v1.FCStd")
    path = os.path.join(tempfile.mkdtemp(), "old.FCStd")
    shutil.copy(old, path)
    doc = App.openDocument(path)
    study = sim.studies(doc)[0]
    before = sim.summary(study)["stats"]
    if sim.study_data(study)["type"] != "static_stress" or sim.out_of_date(study):
        bad("older study: out of date %s" % sim.out_of_date(study))
    if results_data.kind_of(study) != "static_stress" or not results_data.verdict(study)[1]:
        bad("older study: %s" % (results_data.verdict(study),))
    after = sim.solve(study, timeout=600)["stats"]
    for key in ("displacement", "von_mises", "safety"):
        if not near(after[key]["max"] / before[key]["max"], 1.0, 1e-3):
            bad("older study: %s was %s, is %s" % (key, before[key]["max"], after[key]["max"]))
    print("older study: %d results, the same" % len(before), flush=True)
    body = sim.study_bodies(study)[0]
    other = sim.create_study(doc, "modal", study_bodies=[body])
    if len(sim.solve(other, timeout=600)["modes"]) != 14:  # (free: 6 + 8)
        bad("older design: a modal study of it: %s" % len(sim.summary(other)["modes"]))


@case
def odd_inputs(doc):
    """What a person does wrong: no load, no density, a part held by nothing, many modes of a
    coarse mesh, a cancelled solve."""
    bar = Bar(doc, "buckling")
    bar.hold(0)
    errors = [t for level, t in sim.precheck(bar.study) if level == "error"]
    if errors != [rules.BUCKLING_NEEDS_LOADS]:
        bad("buckling without a load: %s" % errors)
    load = bar.push(100.0)
    sim.update_item(load, suppressed=True)
    if rules.BUCKLING_NEEDS_LOADS not in [t for _l, t in sim.precheck(bar.study)]:
        bad("buckling with its load suppressed is not refused")
    sim.update_item(load, suppressed=False)
    for item in sim.items(bar.study, "constraint"):
        item.Suppressed = True
    if not any(level == "error" for level, _t in sim.precheck(bar.study)):
        bad("buckling of a part nothing holds is not refused")
    cube = make_body(doc, Part.makeBox(10, 10, 10, V(500, 0, 0)), "Cube")
    study = sim.create_study(doc, "modal", study_bodies=[cube])
    sim.set_settings(study, {"modes": 24, "mesh": {"size_mm": 10.0}})
    done = sim.solve(study, timeout=600)
    if len(done["modes"]) != 30 or not done["modes"][5]["rigid"]:
        bad("24 modes of a coarse cube: %d" % len(done["modes"]))
    job = sim.Job(study)
    while job.poll() == "running" and job.stage != "solve":
        pass
    before = sim.summary(study)["solved"], len(doc.Objects)
    job.cancel()
    job.wait()
    if job.state != "cancelled" or sim.summary(study)["solved"] != before[0]:
        bad("cancelled: %s" % job.state)


def main():
    done = 0
    only = os.environ.get("MODES_ONLY", "").split()  # (some cases by name, while working on them)
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Modes")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nmodes done %d" % done, flush=True)
    os._exit(0)
