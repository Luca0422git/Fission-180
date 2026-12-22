# SPDX-License-Identifier: LGPL-2.1-or-later
"""Static Stress against closed formulas, one table: what the formula gives, what Fission 180
gives with the mesh a new study has (10 % of the size, 10-node elements), with a finer one, and
with 4-node (linear) elements. Real FreeCAD, no window; run by unit/test_sim_formulas_freecad.py.

Prints "| case | formula | default | finer | linear |" rows, "formulas BAD <what>" for every row
more than 5 % off with the default or the finer mesh, and "formulas done <n>". The long suites
(sim_benchmarks, sim_accuracy_qa, sim_extras_check) hold the other loads and supports; here are the
loads and contacts of this branch, and the plain cases to compare them with.

A bar is held at one end; bending is read away from the held end (a rigid support squeezes the
part there: the formula knows nothing of it) as the mean of stress / formula over the skin's nodes."""

import os
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from Fission180Tests.headless.sim_benchmarks import make_body, material, near, one_face

V = App.Vector
G = 9806.65
MESHES = (
    ("default", {}),
    ("finer", {"size_pct": 4.0}),
    ("linear", {"order": "linear"}),
)
CASES = []


def case(function):
    CASES.append(function)
    return function


def mean(rows):
    rows = list(rows)
    return sum(rows) / len(rows) if rows else float("nan")


def face(body, axis, where):
    return (body, one_face(body, lambda f: near(getattr(f.CenterOfMass, axis), where)))


def nodes(study, keep):
    """[(point, stress along X, Y, Z, movement)] of the nodes `keep` takes."""
    res, obj = sim.results(study), sim.result_object(study)
    rows = zip(
        res.points, obj.NodeStressXX, obj.NodeStressYY, obj.NodeStressZZ, obj.DisplacementVectors
    )
    return [r for r in rows if r[0] is not None and keep(r[0])]


class Bar:
    """A bar of steel along X, held at x 0: b wide (Y), h high (Z), its axis through (0, 0)."""

    def __init__(self, doc, mesh, L=200.0, b=10.0, h=10.0, shape=None):
        self.L, self.b, self.h = L, b, h
        shape = shape or Part.makeBox(L, b, h, V(0, -b / 2, -h / 2))
        self.body = make_body(doc, shape, "Bar")
        self.study = sim.create_study(doc, study_bodies=[self.body])
        sim.set_settings(self.study, {"mesh": mesh})
        sim.add_item(self.study, "constraint", "fixed", [face(self.body, "x", 0)])
        props = material(self.study, self.body)
        self.E, self.nu = props["youngs_mpa"], props["poisson"]
        self.rho = props["density"] * 1e-12
        self.I, self.A = b * h**3 / 12.0, b * h

    def load(self, kind, refs, **options):
        return sim.add_item(self.study, "load", kind, refs, options)

    def end(self):
        return face(self.body, "x", self.L)

    def solve(self):
        found = sim.solve(self.study, timeout=600)["balance"]
        if not (found and found["ok"]):
            print("\nformulas BAD the supports do not take the loads: %s" % found, flush=True)

    def sag(self, x=None):
        x = self.L if x is None else x
        return -mean(r[4].z for r in nodes(self.study, lambda p: abs(p.x - x) < 1e-6))

    def bending(self, moment):
        """The stress at mid length: `moment`(x) c / I, times how the skin's nodes compare."""
        half = self.h / 2.0
        rows = nodes(
            self.study,
            lambda p: abs(abs(p.z) - half) < 1e-6 and 0.3 * self.L < p.x < 0.7 * self.L,
        )
        share = mean(sx * self.I / (moment(p.x) * p.z) for p, sx, _y, _z, _m in rows)
        whole = moment(self.L / 2) * half / self.I
        return whole, whole * share


@case
def tip_force(doc, mesh):
    bar = Bar(doc, mesh)
    bar.load("force", [bar.end()], magnitude=100.0, direction="vector", vector=[0, 0, -1])
    bar.solve()
    yield "Force at the tip: sag, F L^3 / 3 E I", "mm", 100 * bar.L**3 / 3 / bar.E / bar.I, bar.sag()
    yield ("Force at the tip: stress, F (L - x) c / I", "MPa") + bar.bending(
        lambda x: 100 * (bar.L - x)
    )


@case
def own_weight(doc, mesh):
    bar = Bar(doc, mesh)
    g = 100 * G
    sim.set_settings(bar.study, {"gravity": {"on": True, "g": g, "direction": [0, 0, -1]}})
    bar.solve()
    q = bar.rho * bar.A * g
    yield "Own weight at 100 g: sag, q L^4 / 8 E I", "mm", q * bar.L**4 / 8 / bar.E / bar.I, bar.sag()


@case
def hydrostatic_full(doc, mesh):
    # a heavy fluid (100 times water) over the whole top, deepest at the held end
    bar = Bar(doc, mesh)
    top = face(bar.body, "z", bar.h / 2)
    bar.load("hydrostatic", [top], magnitude=1e5, vector=[-1, 0, 0], point=[bar.L, 0, 0])
    bar.solve()
    q = 1e5 * 1e-12 * G * bar.L * bar.b  # N/mm at the held end
    yield "Hydrostatic, full: sag, q L^4 / 30 E I", "mm", q * bar.L**4 / 30 / bar.E / bar.I, bar.sag()
    yield ("Hydrostatic, full: stress, q (L - x)^3 c / 6 L I", "MPa") + bar.bending(
        lambda x: q * (bar.L - x) ** 3 / 6 / bar.L
    )


@case
def hydrostatic_half(doc, mesh):
    bar = Bar(doc, mesh)
    a = bar.L / 2
    top = face(bar.body, "z", bar.h / 2)
    bar.load("hydrostatic", [top], magnitude=1e5, vector=[-1, 0, 0], point=[a, 0, 0])
    bar.solve()
    q = 1e5 * 1e-12 * G * a * bar.b
    sag = q * a**4 / 30 + q * a**3 / 24 * (bar.L - a)
    yield "Hydrostatic, half full: sag, q a^4 / 30 E I + q a^3 (L - a) / 24 E I", "mm", (
        sag / bar.E / bar.I
    ), bar.sag()


@case
def remote_moment(doc, mesh):
    bar = Bar(doc, mesh)
    bar.load("remote_moment", [bar.end()], magnitude=20000.0, vector=[0, 1, 0])
    bar.solve()
    sag = 20000.0 * bar.L**2 / 2 / bar.E / bar.I
    yield "Remote Moment, bending: sag, M L^2 / 2 E I", "mm", sag, bar.sag()
    yield ("Remote Moment, bending: stress, M c / I", "MPa") + bar.bending(lambda x: 20000.0)


@case
def remote_twist(doc, mesh):
    r, L, turn = 10.0, 200.0, 50000.0
    bar = Bar(doc, mesh, L, shape=Part.makeCylinder(r, L, V(), V(1, 0, 0)))
    bar.load("remote_moment", [bar.end()], magnitude=turn, vector=[1, 0, 0])
    bar.solve()
    J = 3.141592653589793 * r**4 / 2
    shear = bar.E / 2 / (1 + bar.nu)

    def angle(x):
        rows = nodes(bar.study, lambda p: abs(p.x - x) < 1e-6 and p.y**2 + p.z**2 > 25)
        return mean((p.y * m.z - p.z * m.y) / (p.y**2 + p.z**2) for p, _a, _b, _c, m in rows)

    yield "Remote Moment, twist of a shaft: angle, T L / G J", "rad", turn * L / shear / J, angle(L)
    res = sim.results(bar.study)
    skin = [
        v
        for p, v in zip(res.points, res.values("von_mises"))
        if p is not None and 0.3 * L < p.x < 0.7 * L and abs((p.y**2 + p.z**2) ** 0.5 - r) < 1e-3
    ]
    yield "Remote Moment, twist: von Mises on the skin, sqrt(3) T r / J", "MPa", (
        3**0.5 * turn * r / J
    ), mean(skin)


@case
def limit_target(doc, mesh):
    bar = Bar(doc, mesh)
    a, F = bar.L / 2, 200.0
    top = face(bar.body, "z", bar.h / 2)
    spot = {"direction": "vector", "vector": [0, 0, -1], "limit": 4.0, "point": [a, 0, bar.h / 2]}
    bar.load("force", [top], magnitude=F, **spot)
    bar.solve()
    sag = F * a**2 * (3 * bar.L - a) / 6 / bar.E / bar.I
    yield "Limit Target at mid length: sag at the tip, F a^2 (3 L - a) / 6 E I", "mm", sag, bar.sag()


@case
def remote_force(doc, mesh):
    bar = Bar(doc, mesh)
    F, d = 100.0, 50.0
    bar.load("remote_force", [bar.end()], magnitude=F, vector=[0, 0, -1], point=[bar.L + d, 0, 0])
    bar.solve()
    sag = (F * bar.L**3 / 3 + F * d * bar.L**2 / 2) / bar.E / bar.I
    yield "Remote Force 50 mm past the tip: sag, F L^3 / 3 E I + F d L^2 / 2 E I", "mm", sag, bar.sag()


@case
def point_mass(doc, mesh):
    bar = Bar(doc, mesh)
    d = 50.0
    sim.set_settings(bar.study, {"gravity": {"on": True, "g": G, "direction": [0, 0, -1]}})
    bar.load("point_mass", [bar.end()], mass=10.0, point=[bar.L + d, 0, 0])
    bar.solve()
    F, q = 10.0 * G * 1e-3, bar.rho * bar.A * G
    sag = (F * bar.L**3 / 3 + F * d * bar.L**2 / 2 + q * bar.L**4 / 8) / bar.E / bar.I
    yield "Point Mass of 10 kg, 50 mm past the tip, with gravity: sag", "mm", sag, bar.sag()


@case
def remote_support(doc, mesh):
    """The held end from a point 40 mm behind it: with every direction on, as good as Fixed."""
    bar = Bar(doc, mesh)
    held = sim.items(bar.study, "constraint")[0]
    sim.delete_item(held)
    sim.add_item(
        bar.study, "constraint", "remote", [face(bar.body, "x", 0)], {"point": [-40, 0, 0]}
    )
    bar.load("force", [bar.end()], magnitude=100.0, direction="vector", vector=[0, 0, -1])
    bar.solve()
    sag = 100 * bar.L**3 / 3 / bar.E / bar.I
    yield "Remote constraint, all held: sag, F L^3 / 3 E I", "mm", sag, bar.sag()


@case
def remote_hinges(doc, mesh):
    """A bar on two hinges 50 mm beyond its ends, joined to them by stiff arms, 400 N on a spot in
    the middle: only the bar bends, from 50 to 150 mm from each hinge."""
    bar = Bar(doc, mesh)
    sim.delete_item(sim.items(bar.study, "constraint")[0])
    for x, at in ((0, -50.0), (bar.L, bar.L + 50.0)):
        free = {"point": [at, 0, 0], "ry": False}
        if x:
            free["x"] = False
        sim.add_item(bar.study, "constraint", "remote", [face(bar.body, "x", x)], free)
    F, mid = 400.0, bar.L / 2
    spot = {"direction": "vector", "vector": [0, 0, -1], "limit": 4.0, "point": [mid, 0, bar.h / 2]}
    bar.load("force", [face(bar.body, "z", bar.h / 2)], magnitude=F, **spot)
    bar.solve()
    sag = F / 6 / bar.E / bar.I * (150.0**3 - 50.0**3)
    under = nodes(bar.study, lambda p: abs(p.x - mid) < 6 and abs(p.z + bar.h / 2) < 1e-6)
    yield "Remote hinges beyond both ends: sag in the middle", "mm", sag, -mean(
        r[4].z for r in under
    )
    row = sim.summary(bar.study)["reactions"]["Remote 1"]
    yield "Remote hinge: its share of the load, F / 2", "N", F / 2, row["z"]
    # (its force goes through the hinge: about the origin it turns 50 mm x F / 2)
    yield "Remote hinge: where its force acts, moment / force", "mm", 50.0, (
        row["origin"][1] / row["z"]
    )


@case
def bearing(doc, mesh):
    L, b, h, F = 200.0, 20.0, 10.0, 2000.0
    shape = Part.makeBox(L, b, h, V(0, -b / 2, -h / 2)).cut(
        Part.makeCylinder(5, h, V(L - 15, 0, -h / 2))
    )
    bar = Bar(doc, mesh, L, b, h, shape)
    hole = one_face(bar.body, lambda f: "Cylinder" in f.Surface.TypeId)
    bar.load("bearing", [(bar.body, hole)], magnitude=F, vector=[1, 0, 0])
    bar.solve()
    middle = nodes(bar.study, lambda p: 0.3 * L < p.x < 0.7 * L)
    yield "Bearing Load in a bar's hole: stress at mid length, F / A", "MPa", F / bar.A, mean(
        r[1] for r in middle
    )
    # (a line through the movements: the ends are squeezed)
    xs, us = [r[0].x for r in middle], [r[4].x for r in middle]
    mx, mu = mean(xs), mean(us)
    slope = sum((x - mx) * (u - mu) for x, u in zip(xs, us)) / sum((x - mx) ** 2 for x in xs)
    yield "Bearing Load: stretch of 100 mm, F l / E A", "mm", F * 100 / bar.E / bar.A, slope * 100


def two_leaves(doc, mesh, kind):
    """Two leaves 200 x 10 x 5 on each other, held at one end, 40 N on the upper one's tip."""
    L, b, h, F = 200.0, 10.0, 5.0, 40.0
    lower = make_body(doc, Part.makeBox(L, b, h, V(0, 0, -h)), "Lower")
    upper = make_body(doc, Part.makeBox(L, b, h), "Upper")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": mesh, "contacts": kind})
    for body in (lower, upper):
        sim.add_item(study, "constraint", "fixed", [face(body, "x", 0)])
    down = {"magnitude": F, "direction": "vector", "vector": [0, 0, -1]}
    sim.add_item(study, "load", "force", [face(upper, "x", L)], down)
    sim.solve(study, timeout=900)
    E, one = material(study, lower)["youngs_mpa"], b * h**3 / 12
    whole = 8 * one if kind == "bonded" else 2 * one
    tip = mean(r[4].z for r in nodes(study, lambda p: abs(p.x - L) < 1e-6))
    return F * L**3 / 3 / E / whole, -tip


@case
def leaves_bonded(doc, mesh):
    yield ("Two leaves, Bonded: they bend as one, F L^3 / 3 E (8 I)", "mm") + two_leaves(
        doc, mesh, "bonded"
    )


@case
def leaves_sliding(doc, mesh):
    yield ("Two leaves, Sliding: each on its own, F L^3 / 3 E (2 I)", "mm") + two_leaves(
        doc, mesh, "sliding"
    )


@case
def leaves_separation(doc, mesh):
    yield ("Two leaves, Separation: each on its own, F L^3 / 3 E (2 I)", "mm") + two_leaves(
        doc, mesh, "separation"
    )


@case
def pressed_blocks(doc, mesh):
    F, a, h = 40000.0, 20.0, 20.0
    low = make_body(doc, Part.makeBox(a, a, h), "Low")
    high = make_body(doc, Part.makeBox(a, a, h, V(0, 0, h)), "High")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": mesh, "contacts": "separation"})
    # (free to grow sideways: on planes it slides on)
    refs = [face(low, "z", 0)] + [face(b, k, 0) for b in (low, high) for k in ("x", "y")]
    sim.add_item(study, "constraint", "frictionless", refs)
    down = {"magnitude": F, "direction": "vector", "vector": [0, 0, -1]}
    sim.add_item(study, "load", "force", [face(high, "z", 2 * h)], down)
    sim.solve(study, timeout=900)
    E = material(study, low)["youngs_mpa"]
    top = mean(r[4].z for r in nodes(study, lambda p: abs(p.z - 2 * h) < 1e-6))
    yield "Two pressed blocks, Separation: they shorten by F 2 h / E A", "mm", (
        F * 2 * h / E / a / a
    ), -top
    res = sim.results(study)
    touching = [
        v
        for p, v in zip(res.points, res.values("contact_pressure"))
        if p is not None and abs(p.z - h) < 1e-6 and v is not None
    ]
    yield "Two pressed blocks: contact pressure, F / A", "MPa", F / a / a, mean(touching)


def main():
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    wanted = os.environ.get("FISSION180_SIM_FILTER", "")
    lines = []  # (printed together at the end: the mesher writes over what comes between)
    for make in CASES:
        if wanted and wanted not in make.__name__:
            continue
        table = {}
        for mesh_name, mesh in MESHES:
            doc = App.newDocument("Formula")
            try:
                for title, unit, formula, got in make(doc, dict(mesh)):
                    table.setdefault((title, unit, formula), {})[mesh_name] = got
            except Exception:
                print("\nformulas BAD %s, %s stopped: %s" % (make.__name__, mesh_name, traceback.format_exc()))
            App.closeDocument(doc.Name)
        for (title, unit, formula), found in table.items():
            cells = []
            for mesh_name, _mesh in MESHES:
                got = found.get(mesh_name, float("nan"))
                off = 100.0 * (got / formula - 1.0)
                cells.append("%.4g (%+.1f %%)" % (got, off))
                if mesh_name != "linear" and not abs(off) <= 5.0:
                    print("\nformulas BAD %s, %s: %.5g, not %.5g" % (title, mesh_name, got, formula))
            lines.append("| %s | %s | %.4g | %s |" % (title, unit, formula, " | ".join(cells)))
    print("\nformulas | Case | Unit | Formula | Default mesh | Finer mesh | 4-node elements |")
    for line in lines:
        print("formulas " + line)
    print("formulas done %d" % len(lines), flush=True)
