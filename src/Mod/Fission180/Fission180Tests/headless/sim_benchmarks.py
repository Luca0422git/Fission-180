# SPDX-License-Identifier: LGPL-2.1-or-later
"""Accuracy benchmarks of Fission 180's Static Stress engine (fission180/simulation.py) against hand
calculations: the evidence outline 0.8 and 7.18 ask for ("golden studies match hand
calculations within a few percent"). Every case is solved at the study's default mesh and at
a finer one, through the same code the SIMULATION workspace and the AI tools use, in real
FreeCAD without a window:

    freecadcmd -c "from Fission180Tests.headless import sim_benchmarks; sim_benchmarks.main()"

tools/fission180/run_tests.sh runs it with --only sim (and base). It writes sim-benchmarks.json /
.md to FISSION180_HEADLESS_OUT (default: FreeCAD's user data folder); FISSION180_SIM_FILTER runs
only the cases whose name contains that text. The table is copied into
docs/fission180/parity/simulation.md ("Benchmarks").

Each case builds its bodies (plain shapes as the base of PartDesign bodies), a study with its
constraints and loads, solves, and checks numbers against the formula with a tolerance:
the cantilever (beam theory), a plate with a hole in tension (Peterson's Kt, Remove rigid body
modes), a thick-walled ring under internal pressure (Lame; Frictionless symmetry planes), a
half model on a symmetry plane against the full model, two bonded materials in series, a
shaft twisted by a moment (tau = T r / J), a bar hanging under gravity (sigma = rho g L),
a remote force (tip deflection with its lever arm), a prescribed displacement (its reaction),
a beam held by two pins and a lug with a bearing load (reactions balance the load).
"""

import json
import math
import os
import platform
import shutil
import tempfile
import time
import traceback

OMP = "1"  # one CalculiX thread: the timings compare between machines and runs


# -- building ---------------------------------------------------------------------------------
def make_body(doc, shape, label="Body"):
    """A PartDesign body whose solid is `shape` (the base feature of the body; a body takes
    its base feature's geometry without the feature's placement, so a moved shape is baked)."""
    from fission180 import bodies

    base = doc.addObject("Part::Feature", label + "Shape")
    base.Shape = bodies.baked(shape)
    body = doc.addObject("PartDesign::Body", label)
    body.BaseFeature = base
    doc.recompute()
    base.Visibility = False
    return body


def faces(body, pred):
    return ["Face%d" % i for i, f in enumerate(body.Shape.Faces, 1) if pred(f)]


def one_face(body, pred):
    found = faces(body, pred)
    if len(found) != 1:
        raise AssertionError("expected one face, found %d" % len(found))
    return found[0]


def vertex_at(body, point, tol=1e-6):
    import FreeCAD as App

    p = App.Vector(*point)
    for i, v in enumerate(body.Shape.Vertexes, 1):
        if (v.Point - p).Length < tol:
            return "Vertex%d" % i
    raise AssertionError("no corner at %s" % (point,))


def near(value, target, tol=1e-6):
    return abs(value - target) <= tol


def material(study, body):
    from fission180 import simulation as sim

    _name, props, _src = sim.study_material(study, body)
    return props


def shear_modulus(props):
    return props["youngs_mpa"] / (2.0 * (1.0 + props["poisson"]))


# -- reading ----------------------------------------------------------------------------------
def node_values(study, key):
    """[(point (x, y, z), value)] of a result at every node."""
    from fission180 import simulation as sim

    res = sim.results(study)
    values = res.values(key)
    return [((p.x, p.y, p.z), v) for p, v in zip(res.points, values) if p is not None]


def node_vectors(study):
    from fission180 import simulation as sim

    res = sim.results(study)
    return [((p.x, p.y, p.z), (d.x, d.y, d.z)) for p, d in zip(res.points, res.displacements())]


def mean(values):
    values = list(values)
    if not values:
        raise AssertionError("no nodes where the check reads")
    return sum(values) / len(values)


# -- the cases --------------------------------------------------------------------------------
# A case: (name, title, build(doc) -> (study, ctx), [(check name, expected(ctx), got(study,
# ctx, summary), tolerance %)], fine settings). Each runs at the default mesh and at `fine`.
CASES = []


def case(name, title, fine, local=None):
    def register(fn):
        CASES.append({"name": name, "title": title, "build": fn, "fine": fine, "local": local})
        return fn

    return register


@case("cantilever", "Cantilever 100 x 10 x 10 mm, steel, 100 N at the tip", {"size_pct": 3.0})
def cantilever(doc):
    import Part

    from fission180 import simulation as sim

    body = make_body(doc, Part.makeBox(100, 10, 10))
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 100)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0},
    )
    props = material(study, body)
    E, inertia, F, L, c = props["youngs_mpa"], 10.0 * 10.0**3 / 12.0, 100.0, 100.0, 5.0

    def bending(study, summary):
        # sigma_xx on the top face between 20 and 80 mm over M(x) c / I there (= 1)
        ratios = [
            v / (F * (L - p[0]) * c / inertia)
            for p, v in node_values(study, "sxx")
            if near(p[2], 10.0, 1e-6) and 20.0 <= p[0] <= 80.0
        ]
        return mean(ratios)

    checks = [
        (
            "tip deflection (mm)",
            F * L**3 / (3 * E * inertia),
            lambda s, m: m["stats"]["displacement"]["max"],
            3.0,
        ),
        ("bending stress / (M c / I), top face 20-80 mm", 1.0, bending, 3.0),
        ("reaction at the fixed end (N)", F, lambda s, m: m["reactions"]["Fixed 1"]["total"], 1.0),
    ]
    return study, checks


@case(
    "plate_hole",
    "Plate 200 x 100 x 5 mm with a 20 mm hole, 10 MPa tension both ends, Remove rigid body modes",
    {"size_pct": 5.0},
    local=1.0,
)
def plate_hole(doc):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    W, L, t, d, s = 100.0, 200.0, 5.0, 20.0, 10.0
    plate = Part.makeBox(L, W, t).cut(Part.makeCylinder(d / 2, t, App.Vector(L / 2, W / 2, 0)))
    body = make_body(doc, plate)
    study = sim.create_study(doc)
    sim.set_settings(study, {"remove_rigid": True})
    ends = faces(body, lambda f: near(f.CenterOfMass.x, 0) or near(f.CenterOfMass.x, L))
    sim.add_item(study, "load", "pressure", [(body, e) for e in ends], {"magnitude": -s})
    hole = one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    sim.add_item(study, "mesh", "local", [(body, hole)], {"size": 1.0})
    ratio = d / W
    kt = 3.0 - 3.14 * ratio + 3.667 * ratio**2 - 1.527 * ratio**3  # Peterson / Heywood, net
    expected = kt * s * W / (W - d)
    checks = [
        (
            "max 1st principal stress at the hole (MPa), Kt %.3f on the net section" % kt,
            expected,
            lambda st, m: m["stats"]["principal_1"]["max"],
            5.0,
        ),
    ]
    return study, checks


@case(
    "thick_cylinder",
    "Thick ring, inner 20 / outer 40 mm, 10 MPa inside; quarter model on Frictionless planes",
    {"size_pct": 4.0},
)
def thick_cylinder(doc):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    ri, ro, h, p = 20.0, 40.0, 10.0, 10.0
    ring = Part.makeCylinder(ro, h, App.Vector(0, 0, 0), App.Vector(0, 0, 1), 90).cut(
        Part.makeCylinder(ri, h, App.Vector(0, 0, 0), App.Vector(0, 0, 1), 90)
    )
    body = make_body(doc, ring)
    study = sim.create_study(doc)
    planes = faces(
        body,
        lambda f: f.Surface.TypeId == "Part::GeomPlane",
    )  # the two cuts and both ends: symmetry and plane strain
    sim.add_item(study, "constraint", "frictionless", [(body, f) for f in planes])
    inner = one_face(
        body, lambda f: f.Surface.TypeId == "Part::GeomCylinder" and near(f.Surface.Radius, ri)
    )
    sim.add_item(study, "load", "pressure", [(body, inner)], {"magnitude": p})
    props = material(study, body)
    E, nu = props["youngs_mpa"], props["poisson"]
    hoop = p * (ro**2 + ri**2) / (ro**2 - ri**2)
    u_in = (1 + nu) * p * ri**2 / (E * (ro**2 - ri**2)) * ((1 - 2 * nu) * ri + ro**2 / ri)

    def inner_hoop(study, summary):
        vals = [
            v
            for pt, v in node_values(study, "principal_1")
            if near(math.hypot(pt[0], pt[1]), ri, 1e-3)
        ]
        return mean(vals)

    checks = [
        ("hoop stress at the bore (MPa), Lame", hoop, inner_hoop, 3.0),
        (
            "bore growth (mm), Lame plane strain",
            u_in,
            lambda st, m: m["stats"]["displacement"]["max"],
            3.0,
        ),
    ]
    return study, checks


@case(
    "symmetry_half",
    "Half cantilever on a Frictionless symmetry plane against the full model",
    {"size_pct": 3.0},
)
def symmetry_half(doc):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    full = make_body(doc, Part.makeBox(100, 10, 10), "Full")
    half_shape = Part.makeBox(100, 5, 10)
    half_shape.translate(App.Vector(0, 40, 0))
    half = make_body(doc, half_shape, "Half")
    a = sim.create_study(doc, study_bodies=[full])
    sim.add_item(
        a, "constraint", "fixed", [(full, one_face(full, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        a,
        "load",
        "force",
        [(full, one_face(full, lambda f: near(f.CenterOfMass.x, 100)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0},
    )
    b = sim.create_study(doc, study_bodies=[half])
    sim.add_item(
        b, "constraint", "fixed", [(half, one_face(half, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        b,
        "constraint",
        "frictionless",
        [(half, one_face(half, lambda f: near(f.CenterOfMass.y, 45)))],
    )
    sim.add_item(
        b,
        "load",
        "force",
        [(half, one_face(half, lambda f: near(f.CenterOfMass.x, 100)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 50.0},
    )
    holder = {}

    def full_value(key):
        def read(study, summary):
            if "full" not in holder:
                holder["full"] = sim.solve(a, timeout=600)
            return holder["full"]["stats"][key]["max"]

        return read

    checks = [
        (
            "half model tip deflection = full model's (mm)",
            "full:displacement",
            lambda s, m: m["stats"]["displacement"]["max"],
            2.0,
        ),
        (
            "half model max von Mises = full model's (MPa)",
            "full:von_mises",
            lambda s, m: m["stats"]["von_mises"]["max"],
            4.0,
        ),
    ]
    return b, {"checks": checks, "reference": a, "settings_also": [a]}


@case(
    "bonded_bars",
    "Steel and aluminium bars glued end to end (one 0.05 mm apart), 10 kN pull",
    {"size_pct": 3.0},
)
def bonded_bars(doc):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    gap = 0.05
    steel = make_body(doc, Part.makeBox(50, 10, 10), "SteelBar")
    alu_shape = Part.makeBox(50, 10, 10)
    alu_shape.translate(App.Vector(50 + gap, 0, 0))
    alu = make_body(doc, alu_shape, "AluBar")
    study = sim.create_study(doc)
    sim.set_study_material(study, alu, "aluminium")
    sim.add_item(
        study,
        "constraint",
        "frictionless",
        [(steel, one_face(steel, lambda f: near(f.CenterOfMass.x, 0)))],
    )
    sim.add_item(study, "constraint", "fixed", [(steel, vertex_at(steel, (0, 0, 0)))], {"x": False})
    sim.add_item(
        study,
        "constraint",
        "fixed",
        [(steel, vertex_at(steel, (0, 10, 0)))],
        {"x": False, "y": False},
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(alu, one_face(alu, lambda f: near(f.CenterOfMass.x, 100 + gap)))],
        {"direction": "vector", "vector": [1, 0, 0], "magnitude": 10000.0},
    )
    es, ea = material(study, steel)["youngs_mpa"], material(study, alu)["youngs_mpa"]
    F, A = 10000.0, 100.0
    stretch = F * 50 / (es * A) + F * (50 + gap) / (ea * A)

    def end_dx(study, summary):
        return mean(d[0] for p, d in node_vectors(study) if near(p[0], 100 + gap, 1e-4))

    def mid_stress(study, summary):
        return mean(v for p, v in node_values(study, "sxx") if 20 <= p[0] <= 30 or 70 <= p[0] <= 80)

    checks = [
        ("end of the bars moves (mm), two springs in series", stretch, end_dx, 3.0),
        ("stress in both bars (MPa) = F / A", F / A, mid_stress, 3.0),
        ("the two bodies are glued (one contact found)", 1, lambda s, m: len(sim.contacts(s)), 0.0),
    ]
    return study, checks


@case(
    "torsion",
    "Round shaft 20 mm x 100 mm twisted by 10 N m at its end (a Moment)",
    {"size_pct": 4.0},
)
def torsion(doc):
    import Part

    from fission180 import simulation as sim

    r, L, T = 10.0, 100.0, 10000.0
    body = make_body(doc, Part.makeCylinder(r, L))
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.z, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "moment",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.z, L)))],
        {"direction": "vector", "vector": [0, 0, 1], "magnitude": T},
    )
    props = material(study, body)
    J = math.pi * (2 * r) ** 4 / 32.0
    tau = T * r / J
    twist = T * L / (shear_modulus(props) * J)

    def surface_vm(study, summary):
        return mean(
            v
            for p, v in node_values(study, "von_mises")
            if near(math.hypot(p[0], p[1]), r, 1e-3) and 30 <= p[2] <= 70
        )

    checks = [
        (
            "von Mises on the surface, 30-70 mm (MPa) = sqrt(3) T r / J",
            math.sqrt(3) * tau,
            surface_vm,
            3.0,
        ),
        (
            "rim turns (mm) = T L r / (G J)",
            twist * r,
            lambda s, m: m["stats"]["displacement"]["max"],
            3.0,
        ),
    ]
    return study, checks


@case(
    "hanging_bar",
    "Steel bar 20 x 20 x 200 mm hanging from its top, gravity only",
    {"size_pct": 4.0},
)
def hanging_bar(doc):
    import Part

    from fission180 import simulation as sim

    L = 200.0
    body = make_body(doc, Part.makeBox(20, 20, L))
    study = sim.create_study(doc)
    sim.set_settings(study, {"gravity": {"on": True, "direction": [0, 0, -1]}})
    top = one_face(body, lambda f: near(f.CenterOfMass.z, L))
    sim.add_item(study, "constraint", "frictionless", [(body, top)])
    sim.add_item(study, "constraint", "fixed", [(body, vertex_at(body, (0, 0, L)))], {"z": False})
    sim.add_item(
        study,
        "constraint",
        "fixed",
        [(body, vertex_at(body, (20, 0, L)))],
        {"x": False, "z": False},
    )
    props = material(study, body)
    rho = props["density"] * 1e-12  # kg/m3 -> t/mm3
    g = 9806.65
    E = props["youngs_mpa"]

    def top_stress(study, summary):
        return mean(v for p, v in node_values(study, "szz") if near(p[2], L, 1e-6))

    checks = [
        ("stress at the top (MPa) = rho g L", rho * g * L, top_stress, 3.0),
        (
            "the bottom drops (mm) = rho g L^2 / 2E",
            rho * g * L**2 / (2 * E),
            lambda s, m: m["stats"]["displacement"]["max"],
            3.0,
        ),
        (
            "the hold carries the weight (N) = rho g V",
            rho * g * L * 400.0,
            lambda s, m: m["reactions"]["Frictionless 1"]["total"],
            1.0,
        ),
    ]
    return study, checks


@case(
    "remote_force",
    "Cantilever with 100 N acting 50 mm beyond its tip (a Remote Force)",
    {"size_pct": 3.0},
)
def remote_force(doc):
    import Part

    from fission180 import simulation as sim

    body = make_body(doc, Part.makeBox(100, 10, 10))
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "remote_force",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 100)))],
        {"vector": [0, 0, -1], "magnitude": 100.0, "point": [150.0, 5.0, 5.0]},
    )
    props = material(study, body)
    E, inertia, F, L, a = props["youngs_mpa"], 10.0 * 10.0**3 / 12.0, 100.0, 100.0, 50.0
    tip = F * L**3 / (3 * E * inertia) + (F * a) * L**2 / (2 * E * inertia)

    def tip_dz(study, summary):
        return -mean(d[2] for p, d in node_vectors(study) if near(p[0], 100, 1e-6))

    checks = [
        ("tip deflection (mm) = F L^3 / 3EI + F a L^2 / 2EI", tip, tip_dz, 3.0),
        ("reaction (N)", F, lambda s, m: m["reactions"]["Fixed 1"]["total"], 1.0),
    ]
    return study, checks


@case(
    "prescribed",
    "Cantilever whose tip is pushed down 0.2 mm (a Prescribed Displacement)",
    {"size_pct": 3.0},
)
def prescribed(doc):
    import Part

    from fission180 import simulation as sim

    body = make_body(doc, Part.makeBox(100, 10, 10))
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "constraint",
        "displacement",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 100)))],
        {"x": None, "y": None, "z": -0.2},
    )
    props = material(study, body)
    E, inertia, L = props["youngs_mpa"], 10.0 * 10.0**3 / 12.0, 100.0
    force = 3 * E * inertia * 0.2 / L**3
    checks = [
        (
            "force it takes (N) = 3 E I d / L^3",
            force,
            lambda s, m: m["reactions"]["Prescribed Displacement 1"]["total"],
            3.0,
        ),
        ("the tip moved 0.2 mm", 0.2, lambda s, m: m["stats"]["displacement"]["max"], 1.0),
    ]
    return study, checks


@case(
    "pinned_beam",
    "Beam 420 x 20 x 10 mm on two pins 400 mm apart, 1 N/mm on top",
    {"size_pct": 3.0},
)
def pinned_beam(doc):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    span, over, h, b, d, w = 400.0, 10.0, 20.0, 10.0, 6.0, 1.0
    total = span + 2 * over
    shape = Part.makeBox(total, b, h)
    for x in (over, over + span):
        shape = shape.cut(Part.makeCylinder(d / 2, b, App.Vector(x, 0, h / 2), App.Vector(0, 1, 0)))
    body = make_body(doc, shape)
    study = sim.create_study(doc)
    holes = faces(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    sim.add_item(study, "constraint", "pin", [(body, f) for f in holes])
    top = one_face(body, lambda f: near(f.CenterOfMass.z, h))
    sim.add_item(study, "load", "pressure", [(body, top)], {"magnitude": w / b})
    props = material(study, body)
    E, G = props["youngs_mpa"], shear_modulus(props)
    inertia = b * h**3 / 12.0
    bending = w * span**2 * (5 * span**2 - 24 * over**2) / (384 * E * inertia)
    # shear adds M / (kappa G A) between a support and the middle (M from the supports)
    shear = (w * span**2 / 8.0) / ((5.0 / 6.0) * G * b * h)

    def mid_dz(study, summary):
        return -mean(
            d[2]
            for p, d in node_vectors(study)
            if abs(p[0] - total / 2) <= 6 and near(p[2], 0, 1e-6)
        )

    def reactions(study, summary):
        return summary["reactions"]["Pin 1"]["total"]

    checks = [
        ("middle of the span drops (mm), bending + shear", bending + shear, mid_dz, 3.0),
        ("the pins carry the load (N)", w * total, reactions, 1.0),
    ]
    return study, checks


@case(
    "bearing_lug", "Lug fixed at its foot, 1 kN bearing load in its 10 mm hole", {"size_pct": 4.0}
)
def bearing_lug(doc):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    shape = Part.makeBox(40, 10, 60).cut(
        Part.makeCylinder(5, 10, App.Vector(20, 0, 40), App.Vector(0, 1, 0))
    )
    body = make_body(doc, shape)
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.z, 0)))]
    )
    hole = one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    sim.add_item(
        study, "load", "bearing", [(body, hole)], {"vector": [0, 0, 1], "magnitude": 1000.0}
    )

    def along(study, summary):
        return summary["reactions"]["Fixed 1"]["z"] * -1.0

    def across(study, summary):
        r = summary["reactions"]["Fixed 1"]
        return abs(r["x"]) + abs(r["y"])

    checks = [
        ("the foot holds the load (N, along it)", 1000.0, along, 1.0),
        ("nothing sideways (N)", 0.0, across, 1.0),
    ]
    return study, checks


@case(
    "hollow_sphere",
    "Hollow steel ball, outer 40 / inner 36 mm, 10 MPa inside, held by nothing (Remove rigid "
    "body modes)",
    {"size_pct": 4.0},
)
def hollow_sphere(doc):
    import Part

    from fission180 import simulation as sim

    R, r, p = 20.0, 18.0, 10.0
    body = make_body(doc, Part.makeSphere(R).cut(Part.makeSphere(r)), "Ball")
    study = sim.create_study(doc)
    sim.set_settings(study, {"remove_rigid": True})
    inner = [
        "Face%d" % i
        for i, f in enumerate(body.Shape.Faces, 1)
        if abs(getattr(f.Surface, "Radius", 0.0) - r) < 1e-6
    ]
    sim.add_item(study, "load", "pressure", [(body, n) for n in inner], {"magnitude": p})
    # Lame for a thick sphere: the hoop stress at the bore
    hoop = p * (R**3 + 2 * r**3) / (2 * (R**3 - r**3))

    def bore_hoop(study, summary):
        return mean(
            v
            for q, v in node_values(study, "principal_1")
            if abs(math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2) - r) < 0.05
        )

    checks = [
        ("hoop stress at the bore (MPa), Lame for a sphere", hoop, bore_hoop, 3.0),
    ]
    return study, checks


# -- engine checks (not accuracy: what must hold around a solve) ------------------------------
# Each check(doc, out) appends (name, ok, detail) to `out`; they run after the accuracy cases.
ENGINE_CHECKS = []


def engine_check(name):
    def register(fn):
        ENGINE_CHECKS.append((name, fn))
        return fn

    return register


def _cantilever(doc, label="Body", placement=None, part=None, size_pct=10.0):
    import Part

    from fission180 import simulation as sim

    body = make_body(doc, Part.makeBox(100, 10, 10), label)
    if part is not None:
        part.addObject(body)
    if placement is not None:
        (part or body).Placement = placement
    doc.recompute()
    study = sim.create_study(doc, study_bodies=[body])
    sim.set_settings(study, {"mesh": {"size_pct": size_pct}})
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 100)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0},
    )
    return body, study


def _sim_objects(doc):
    from fission180 import simulation as sim

    return sorted(o.Name for o in doc.Objects if sim._type(o) in (sim.RUN, sim.MODEL, sim.HELPER))


@engine_check("cancel at every stage")
def check_cancel(doc, out):
    """Cancel just before each stage runs (the slow ones, mesh and solve, run in the
    background: cancel stops their program)."""
    from fission180 import simulation as sim

    body, study = _cantilever(doc, size_pct=3.0)
    first = sim.solve(study, timeout=600)
    kept = sim.result_object(study)
    objects = _sim_objects(doc)

    def background_done(job):
        return job._thread is None or not job._thread.is_alive()

    def step(job):
        # (the work on the document is cut into short turns: where it is)
        return getattr(job, "slice_step", None) if job._slices is not None else None

    moments = (
        ("model", lambda job: True),  # before the first turn
        ("model's second turn", lambda job: job.stage == "model" and job._checked),
        ("mesh", lambda job: job.stage == "mesh" and not background_done(job)),
        ("input", lambda job: job.stage == "mesh" and background_done(job)),
        # (the work on the document is cut into turns: the input's, the results')
        ("input's second turn", lambda job: step(job) == "input: cards"),
        ("solve", lambda job: job.stage == "solve" and not background_done(job)),
        ("results", lambda job: job.stage == "solve" and background_done(job)),
        ("results' mesh", lambda job: step(job) == "results: mesh"),
        ("results' objects", lambda job: step(job) == "results: objects"),
        ("results' last turn", lambda job: step(job) == "results: finish"),
    )
    slice_seconds = sim.SLICE_SECONDS
    sim.SLICE_SECONDS = 0.0  # (one step of the work cut into turns per turn: each is reached)
    try:
        _cancel_at(sim, study, kept, first, objects, moments, out, doc)
    finally:
        sim.SLICE_SECONDS = slice_seconds


def _cancel_at(sim, study, kept, first, objects, moments, out, doc):
    for stage, ready in moments:
        job = sim.Job(study)
        tries = 0
        while job.state == "running" and not ready(job) and tries < 20000:
            tries += 1
            if job._thread is not None and job._thread.is_alive():
                job._thread.join(0.002)
                continue
            job.poll()
        if job.state != "running" or not ready(job):
            out.append(("cancel before %s: got there" % stage, False, (job.state, job.stage)))
            job.cancel()
            job.wait(60)
            continue
        job.cancel()
        job.wait(60)
        out.append(("cancel before %s: cancelled" % stage, job.state == "cancelled", job.message))
        out.append(
            (
                "cancel before %s: temporary folder gone" % stage,
                not os.path.isdir(job.work),
                job.work,
            )
        )
        out.append(
            (
                "cancel before %s: last results and objects kept" % stage,
                sim.result_object(study) is kept
                and sim.summary(study) == first
                and _sim_objects(doc) == objects,
                (_sim_objects(doc), objects),
            )
        )


@engine_check("a failed solve keeps the last results")
def check_failed(doc, out):
    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    first = sim.solve(study, timeout=600)
    kept = sim.result_object(study)
    fixed = sim.items(study, "constraint")[0]
    sim.update_item(fixed, suppressed=True)
    job = sim.Job(study)
    job.wait(120)
    out.append(
        (
            "refused: nothing holds it",
            job.state == "failed" and "Nothing holds" in job.message,
            job.message,
        )
    )
    out.append(
        ("results kept", sim.result_object(study) is kept and sim.summary(study) == first, "")
    )
    out.append(("now out of date", sim.out_of_date(study), ""))
    sim.update_item(fixed, suppressed=False)
    out.append(("back in date", not sim.out_of_date(study), ""))
    # a model held in X only can still move: CalculiX's complaint becomes a sentence
    sim.update_item(fixed, opts={"y": False, "z": False})
    job = sim.Job(study)
    job.wait(300)
    out.append(
        (
            "not held enough: a sentence",
            job.state == "failed" and "not held enough" in job.message,
            job.message,
        )
    )
    out.append(("results still kept", sim.result_object(study) is kept, ""))


@engine_check("Generate Mesh")
def check_mesh_only(doc, out):
    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    summary = sim.solve(study, timeout=600)
    kept = sim.result_object(study)
    sim.set_settings(study, {"mesh": {"size_pct": 5.0}})
    info = sim.generate_mesh(study, timeout=600)
    out.append(
        ("mesh statistics", info["nodes"] > summary["mesh"]["nodes"] and info["smallest"] > 0, info)
    )
    out.append(("results kept next to the new mesh", sim.result_object(study) is kept, ""))
    out.append(
        ("the newest mesh is shown", sim.mesh_object(study).FemMesh.NodeCount == info["nodes"], "")
    )
    out.append(("mesh summary not stale", not sim.mesh_summary(study)["stale"], ""))
    sim.set_settings(study, {"mesh": {"size_pct": 6.0}})
    out.append(("mesh summary stale after a mesh setting", sim.mesh_summary(study)["stale"], ""))
    sim.solve(study, timeout=600)
    out.append(
        ("a solve replaces the Generate Mesh run", sim.run_of(study, "SimMeshRun") is None, "")
    )
    run = sim.run_of(study)
    touched = [o.Name for o in [study] + list(sim._run_members(run)) if "Touched" in o.State]
    out.append(("nothing left needing a recompute after the solve", not touched, touched))


@engine_check("save and reopen")
def check_reopen(doc, out):
    import tempfile

    import FreeCAD as App

    from fission180 import simulation as sim

    body, study = _cantilever(doc, size_pct=3.0)
    summary = sim.solve(study, timeout=600)
    folder = tempfile.mkdtemp(prefix="fission180-bench-")
    kept_path = os.path.join(folder, "kept.FCStd")
    doc.saveAs(kept_path)
    sim.set_settings(study, {"keep_results": False})
    small_path = os.path.join(folder, "small.FCStd")
    doc.saveAs(small_path)
    sizes = (os.path.getsize(kept_path), os.path.getsize(small_path))
    out.append(
        (
            "file size: %.0f kB with results, %.0f kB without (%d nodes)"
            % (sizes[0] / 1024.0, sizes[1] / 1024.0, summary["mesh"]["nodes"]),
            sizes[1] < sizes[0] / 5,
            sizes,
        )
    )
    name = doc.Name
    App.closeDocument(name)
    again = App.openDocument(kept_path)
    st = sim.studies(again)[0]
    res = sim.results(st)
    out.append(
        ("reopened: results back", res is not None and len(res.values("von_mises")) > 100, "")
    )
    out.append(
        (
            "reopened: same summary, not out of date",
            sim.summary(st) == summary and not sim.out_of_date(st),
            "",
        )
    )
    out.append(
        ("reopened: items and picks", len(sim.items(st)) == 2 and not sim.lost_items(st), "")
    )
    App.closeDocument(again.Name)
    small = App.openDocument(small_path)
    st = sim.studies(small)[0]
    out.append(("without results: the numbers stay", sim.summary(st) == summary, ""))
    out.append(
        (
            "without results: not out of date (keeping them changes nothing)",
            not sim.out_of_date(st),
            "",
        )
    )
    out.append(
        (
            "without results: solve again to see them",
            sim.results(st) is None and sim.results_dropped(st),
            "",
        )
    )
    again = sim.solve(st, timeout=600)
    out.append(
        ("solved again after reopening", sim.results(st) is not None, again["mesh"]["nodes"])
    )
    App.closeDocument(small.Name)


@engine_check("a body in a moved component")
def check_component(doc, out):
    import FreeCAD as App

    from fission180 import simulation as sim

    body, study = _cantilever(doc, "Plain")
    plain = sim.solve(study, timeout=600)
    part = doc.addObject("App::Part", "Component")
    place = App.Placement(App.Vector(200, 50, 30), App.Rotation(App.Vector(0, 0, 1), 90))
    moved, study2 = _cantilever(doc, "Moved", placement=place, part=part)
    summary = sim.solve(study2, timeout=600)
    a, b = plain["stats"]["displacement"]["max"], summary["stats"]["displacement"]["max"]
    out.append(("same bend as unmoved", abs(a - b) <= 0.02 * a, (a, b)))
    at = summary["stats"]["displacement"]["max_at"]
    tip = place.multVec(App.Vector(100, 5, 5))
    out.append(
        (
            "the tip is where the component put it",
            abs(at[0] - tip.x) < 6 and abs(at[1] - tip.y) < 6,
            (at, tip),
        )
    )
    out.append(
        (
            "reaction 100 N",
            abs(summary["reactions"]["Fixed 2"]["total"] - 100) < 0.5,
            summary["reactions"],
        )
    )


@engine_check("two components' bodies with the same name")
def check_same_labels(doc, out):
    """Fusion numbers bodies per component: two components can each have a "Body1". The
    result summary keeps them apart (sim-ui's report)."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    params = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    allowed = params.GetBool("DuplicateLabels", False)
    params.SetBool("DuplicateLabels", True)  # (Fission 180's own setting, theme.py)
    try:
        first = doc.addObject("App::Part", "CompA")
        second = doc.addObject("App::Part", "CompB")
        first.Label, second.Label = "Bracket", "Plate"
        a = make_body(doc, Part.makeBox(100, 10, 10), "SameA")
        b = make_body(doc, Part.makeBox(100, 10, 10, App.Vector(0, 50, 0)), "SameB")
        first.addObject(a)
        second.addObject(b)
        a.Label = "Body1"
        b.Label = "Body1"
        doc.recompute()
        study = sim.create_study(doc, study_bodies=[a, b])
        sim.add_item(
            study,
            "constraint",
            "fixed",
            [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0))) for body in (a, b)],
        )
        sim.add_item(
            study,
            "load",
            "force",
            [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 100))) for body in (a, b)],
            {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0, "per_entity": True},
        )
        summary = sim.solve(study, timeout=600)
        rows = summary.get("bodies", {})
        keys = (sim.body_key(study, a), sim.body_key(study, b))
        out.append(
            (
                "both named Body1, two rows: %s" % ", ".join(sorted(rows)),
                a.Label == b.Label == "Body1" and len(rows) == 2 and keys[0] != keys[1],
                (a.Label, b.Label, sorted(rows), keys),
            )
        )
        out.append(
            (
                "each row is its own body (bends 0.2 mm, as one cantilever)",
                all(
                    k in rows
                    and rows[k].get("name") == body.Name
                    and abs(rows[k]["displacement_max"] - 0.2) <= 0.006
                    for k, body in zip(keys, (a, b))
                ),
                rows,
            )
        )
    finally:
        params.SetBool("DuplicateLabels", allowed)


@engine_check("a body whose middle is a hole, glued to another")
def check_hollow_owners(doc, out):
    """A steel plate with a hole in its middle under a solid aluminium plate, glued: each
    piece of the model keeps its own body, so its own material (the holed plate's centre of
    mass, in the hole, is nearer the other plate: Fission 180 first went by it)."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    holed = Part.makeBox(100, 100, 5).cut(Part.makeCylinder(10, 5, App.Vector(50, 50, 0)))
    lower = make_body(doc, holed, "Lower")
    upper = make_body(doc, Part.makeBox(100, 100, 5, App.Vector(0, 0, 5)), "Upper")
    study = sim.create_study(doc, study_bodies=[lower, upper])
    sim.set_study_material(study, upper, "aluminium")
    model, owners = sim.build_model(study)
    right = all(
        owner is (lower if solid.BoundBox.ZMax <= 5 + 1e-6 else upper)
        for solid, owner in zip(model.Solids, owners)
    )
    out.append(
        (
            "each piece of the model belongs to its own plate",
            right and len(owners) == 2,
            [(round(s.BoundBox.ZMax, 3), o.Label) for s, o in zip(model.Solids, owners)],
        )
    )
    sim.add_item(
        study,
        "constraint",
        "fixed",
        [(lower, one_face(lower, lambda f: near(f.CenterOfMass.z, 0)))],
    )
    sim.add_item(
        study,
        "load",
        "pressure",
        [(upper, one_face(upper, lambda f: near(f.CenterOfMass.z, 10)))],
        {"magnitude": 1.0},
    )
    summary = sim.solve(study, timeout=600)
    rows = summary.get("bodies", {})
    out.append(
        (
            "each plate keeps its material in the results",
            rows.get("Lower", {}).get("material", "").startswith("Steel")
            and "lumin" in rows.get("Upper", {}).get("material", ""),
            {k: v.get("material") for k, v in rows.items()},
        )
    )


@engine_check("a design saved while it solves")
def check_saved_mid_solve(doc, out):
    """Saved while CalculiX runs, the design holds that solve's half-made run (its mesh too);
    the next solve removes it, and nothing of a running job is ever removed."""
    import tempfile

    import FreeCAD as App

    from fission180 import simulation as sim

    body, study = _cantilever(doc, size_pct=3.0)
    sim.solve(study, timeout=600)
    job = sim.Job(study)
    tries = 0
    while job.state == "running" and job.stage != "solve" and tries < 20000:
        tries += 1
        if job._thread is not None and job._thread.is_alive():
            job._thread.join(0.002)
            continue
        job.poll()
    out.append(
        (
            "a running job's run is not taken for left over",
            not [o.Name for o in sim._orphans(doc)],
            [o.Name for o in sim._orphans(doc)],
        )
    )
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-bench-"), "mid.FCStd")
    doc.saveAs(path)
    job.cancel()
    job.wait(60)
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    try:
        st = sim.studies(again)[0]
        left = [o.Name for o in sim._orphans(again)]
        out.append(("reopened: the half-made run is in the file", bool(left), left))
        sim.solve(st, timeout=600)
        out.append(
            (
                "the next solve removes it and solves",
                not sim._orphans(again) and sim.results(st) is not None,
                [o.Name for o in sim._orphans(again)],
            )
        )
    finally:
        App.closeDocument(again.Name)


@engine_check("saved in the headset's app in between")
def check_saved_without_fem(doc, out):
    """The app for headsets and phones has no Fem: a solved design saved there loses the run, its
    mesh and its results, but kept the run's material, one more after every such round trip."""
    from fission180 import simulation as sim

    def materials():
        return [o.Name for o in doc.Objects if o.TypeId == "App::MaterialObjectPython"]

    body, study = _cantilever(doc)
    sim.solve(study, timeout=600)
    before = len(materials())
    study.SimRun = None
    for obj in [o for o in doc.Objects if o.TypeId.startswith("Fem::")]:
        doc.removeObject(obj.Name)
    out.append(("the material alone is left", before == 1 and len(materials()) == 1, materials()))
    sim.solve(study, timeout=600)
    out.append(("the next solve takes it away", len(materials()) == 1, materials()))
    out.append(("and solves", sim.results(study) is not None, ""))


@engine_check("undo steps opened while it solves")
def check_steps_between_turns(doc, out):
    """Someone opens an undo step before every turn of the solve (a command running between
    the timer's ticks): the step is closed before the turn changes anything, so undoing them
    all leaves the solve's results."""
    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    doc.UndoMode = 1
    job = sim.Job(study)
    turns = 0
    while job.state == "running" and turns < 20000:
        if job._thread is not None and job._thread.is_alive():
            job._thread.join(0.002)
            continue
        doc.openTransaction("Someone's step %d" % turns)
        turns += 1
        job.poll()
    if getattr(doc, "HasPendingTransaction", False):
        doc.commitTransaction()
    out.append(("solved", job.state == "done", job.message))
    for _ in range(int(doc.UndoCount)):
        doc.undo()
    out.append(
        (
            "every step undone: the results stay (%d turns)" % turns,
            sim.results(study) is not None and sim.result_object(study) is not None,
            list(doc.UndoNames),
        )
    )


@engine_check("a study material that is gone")
def check_gone_material(doc, out):
    """A study material chosen from the materials and later deleted there: the study falls back
    to the body's own material, and the pre-check says so (never silently)."""
    from fission180 import bodies
    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    sim.set_study_material(study, body, "aluminium")
    data = sim.study_data(study)
    data["materials"][body.Name] = "a material deleted since"
    bodies.save_meta(study, sim.STUDY_PROP, data)
    name, _props, source = sim.study_material(study, body)
    checks = sim.precheck(study)
    out.append(
        (
            "the body's own material is used, and the pre-check warns",
            source == "model"
            and any(l == "warning" and "no longer in the materials" in t for l, t in checks),
            (name, source, checks),
        )
    )


@engine_check("a thin plate at a fine mesh")
def check_thin_plate(doc, out):
    """A 3 mm steel plate, 200 x 100 mm, cantilevered, 50 N at its free edge, at 2 % mesh: Gmsh
    leaves a flat sliver element there, whose two diagonals' middles its node merging once
    made one node (CalculiX then refused the mesh). The tip lies between beam theory and
    plate theory (a wide plate is stiffer by 1 / (1 - nu^2))."""
    import Part

    from fission180 import simulation as sim

    L, W, T, F = 200.0, 100.0, 3.0, 50.0
    body = make_body(doc, Part.makeBox(L, W, T), "Plate")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": {"size_pct": 2.0}})
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.x, L)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": F},
    )
    job = sim.Job(study)
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    if job.state != "done":
        return
    props = material(study, body)
    beam = F * L**3 / (3 * props["youngs_mpa"] * W * T**3 / 12.0)
    plate = beam * (1 - props["poisson"] ** 2)
    tip = job.summary["stats"]["displacement"]["max"]
    out.append(
        (
            "the tip bends between plate and beam theory (%.3f .. %.3f mm): %.3f mm"
            % (plate, beam, tip),
            plate * 0.99 <= tip <= beam * 1.01,
            (plate, tip, beam),
        )
    )


@engine_check("a thin tube at the default mesh")
def check_thin_tube(doc, out):
    """A steel tube 50 mm across with a 1 mm wall, 200 mm long, pushed along its axis: at the
    default element size (20 mm) Gmsh's surface mesh of the two walls crossed itself and the
    solve failed. Fission 180 meshes again with smaller elements and says so, and says that the
    elements across the wall are stretched (the result is a guide: 11 % stiff here)."""
    import Part

    from fission180 import simulation as sim

    tube = Part.makeCylinder(25, 200).cut(Part.makeCylinder(24, 200))
    body = make_body(doc, tube, "Tube")
    study = sim.create_study(doc)
    # (Size elements to thin walls off: the study's plain 20 mm size, as before it was there)
    sim.set_settings(study, {"mesh": {"thin_walls": False}})
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.z, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.z, 200)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0},
    )
    job = sim.Job(study)
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    notes = " ".join(job.notes)
    out.append(("a note: the elements were made smaller", "times smaller" in notes, job.notes))
    out.append(("a note: stretched elements across the wall", "stretched" in notes, job.notes))


@engine_check("a thin plate at the default mesh")
def check_thin_default(doc, out):
    """A clamped circular steel plate, 100 mm across and 2.5 mm thick, under 0.1 MPa, at the
    default mesh: the centre deflection within 3 % of plate theory (Roark's q a^4 / 64 D,
    Table 11.2 case 10b, plus Mindlin's shear q a^2 / 4 kappa G t) with no thin-wall note.
    Before 0.1.0-beta.4.5.1 the default elements were 5 times the wall: 10.5 % too stiff, and
    a note said so. With Size elements to thin walls off it is that again."""
    import Part

    from fission180 import simulation as sim

    a, t, q = 50.0, 2.5, 0.1
    body = make_body(doc, Part.makeCylinder(a, t), "Plate")
    study = sim.create_study(doc)
    rim = one_face(body, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
    sim.add_item(study, "constraint", "fixed", [(body, rim)])
    top = one_face(body, lambda f: near(f.CenterOfMass.z, t))
    sim.add_item(study, "load", "pressure", [(body, top)], {"magnitude": q})
    props = material(study, body)
    E, nu = props["youngs_mpa"], props["poisson"]
    D = E * t**3 / (12 * (1 - nu**2))
    w0 = q * a**4 / (64 * D) + q * a**2 / (4 * (5.0 / 6.0) * E / (2 * (1 + nu)) * t)
    for thin_walls, tolerance in ((True, 3.0), (False, None)):
        sim.set_settings(study, {"mesh": {"thin_walls": thin_walls}})
        job = sim.Job(study)
        job.wait(900)
        if not job.state == "done":
            out.append(("solved (thin walls %s)" % thin_walls, False, job.message))
            continue
        got = job.summary["stats"]["displacement"]["max"]
        error = (got - w0) / w0 * 100.0
        noted = any("too stiff" in n for n in job.notes)
        if tolerance:
            out.append(
                (
                    "default mesh: %.5f mm, plate theory %.5f mm (%.1f %%, within %.0f %%), "
                    "no thin-wall note (%d nodes)"
                    % (got, w0, error, tolerance, job.summary["mesh"]["nodes"]),
                    abs(error) <= tolerance and not noted,
                    job.notes,
                )
            )
        else:
            out.append(
                (
                    "thin walls off: the coarse mesh is too stiff (%.1f %%) and the note says so"
                    % error,
                    error < -5.0 and noted,
                    job.notes,
                )
            )


@engine_check("a change while it solves")
def check_change_during(doc, out):
    """The results are of the study as the solve started: a load changed while CalculiX runs
    leaves them out of date (sim-ui's report)."""
    from fission180 import simulation as sim

    body, study = _cantilever(doc, size_pct=3.0)
    job = sim.Job(study)
    tries = 0
    while job.state == "running" and job.stage != "solve" and tries < 20000:
        tries += 1
        if job._thread is not None and job._thread.is_alive():
            job._thread.join(0.002)
            continue
        job.poll()
    load = sim.items(study, "load")[0]
    sim.update_item(load, opts={"magnitude": 200.0})
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    out.append(("out of date: the load changed while it solved", sim.out_of_date(study), ""))
    sim.solve(study, timeout=600)
    out.append(("solved again: up to date", not sim.out_of_date(study), ""))


@engine_check("a deleted body")
def check_deleted_body(doc, out):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    other = make_body(doc, Part.makeBox(10, 10, 10, App.Vector(0, 50, 0)), "Other")
    sim.add_item(
        study,
        "load",
        "pressure",
        [(other, one_face(other, lambda f: near(f.CenterOfMass.z, 10)))],
        {"magnitude": 1},
    )
    study.SimBodies = [body]
    checks = sim.precheck(study)
    out.append(
        (
            "a load on a body the study leaves out: refused, naming both",
            any("Pressure 1 is on Other" in t and "leaves out" in t for _l, t in checks),
            checks,
        )
    )
    study.SimBodies = [body, other]
    doc.removeObject(other.Name)
    doc.removeObject("OtherShape")
    doc.recompute()
    checks = sim.precheck(study)
    lost = [t for level, t in checks if level == "error" and "lost what it was on" in t]
    out.append(
        (
            "the pre-check names the load that lost its face",
            len(lost) == 1 and "Pressure" in lost[0],
            checks,
        )
    )
    job = sim.Job(study)
    job.wait(120)
    out.append(
        (
            "the solve refuses with that sentence",
            job.state == "failed" and "lost" in job.message,
            job.message,
        )
    )


@engine_check("a solve is no undo step")
def check_undo(doc, out):
    import FreeCAD as App

    from fission180 import simulation as sim

    doc.UndoMode = 1
    doc.openTransaction("Make beam")
    body, study = _cantilever(doc)
    doc.commitTransaction()
    before = list(doc.UndoNames)
    doc.openTransaction("Left open")  # (a dialog's undo step, not closed yet)
    sim.solve(study, timeout=600)
    after = list(doc.UndoNames)
    out.append(("the undo list did not grow with the solve", after == before, (before, after)))
    out.append(
        ("no undo step left open", not App.getActiveTransaction(), App.getActiveTransaction())
    )
    name = study.Name
    doc.undo()
    out.append(("undo takes the setup back", doc.getObject(name) is None, list(doc.UndoNames)))
    doc.redo()
    study = doc.getObject(name)
    out.append(
        (
            "redo brings it back with its results",
            study is not None and sim.results(study) is not None and not sim.out_of_date(study),
            list(doc.RedoNames),
        )
    )


@engine_check("Netgen when Gmsh fails")
def check_netgen(doc, out):
    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    real = sim._binary

    def broken(name):
        if name == "gmsh":
            return "/bin/false" if os.name != "nt" else real(name)
        return real(name)

    sim._binary = broken
    try:
        job = sim.Job(study)
        job.wait(600)
    finally:
        sim._binary = real
    if os.name == "nt":
        out.append(("(skipped on Windows)", True, ""))
        return
    out.append(
        (
            "solved with Netgen",
            job.state == "done" and job.summary["mesh"].get("mesher") == "netgen",
            job.message,
        )
    )
    out.append(("a note says so", any("Netgen" in n for n in (job.notes or [])), job.notes))
    tip = (job.summary or {}).get("stats", {}).get("displacement", {}).get("max")
    out.append(
        ("Netgen's mesh bends the same (3 %)", tip is not None and abs(tip - 0.2) < 0.006, tip)
    )


@engine_check("CalculiX stops without a reason: solved again with SPOOLES")
def check_spooles_again(doc, out):
    """Windows' CalculiX stopped right after reading the input of two small cantilevers (CI,
    2026-10-27), with no result and no complaint: the job solves once more with SPOOLES. A
    stand-in ccx stops the same way while the input names no solver."""
    from fission180 import simulation as sim

    if os.name == "nt":
        out.append(("(skipped on Windows)", True, ""))
        return
    body, study = _cantilever(doc)
    real = sim._binary
    folder = tempfile.mkdtemp(prefix="fission180_ccx_")
    script = os.path.join(folder, "ccx")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(
            "#!/bin/sh\n"
            'if grep -qi "SOLVER=SPOOLES" "$2.inp"; then exec "%s" "$@"; fi\n'
            "echo ' data points in all amplitudes:            2'\n"
            "echo ' property cards:            0'\n"
            "exit 3\n" % real("ccx")
        )
    os.chmod(script, 0o755)
    sim._binary = lambda name: script if name == "ccx" else real(name)
    try:
        job = sim.Job(study)
        job.wait(600)
    finally:
        sim._binary = real
        shutil.rmtree(folder, ignore_errors=True)
    out.append(("solved on the second try", job.state == "done", job.message))
    tip = (job.summary or {}).get("stats", {}).get("displacement", {}).get("max")
    same = tip is not None and abs(tip - 0.2) < 0.006
    out.append(("it bends as with CalculiX's own choice (3 %)", same, tip))
    # Windows' ccx.exe also crashed on the SPOOLES retry now and then (exit 0xC0000005, CI #94,
    # #166, #182) and solved the same input the next time: two stops, then it solves
    folder = tempfile.mkdtemp(prefix="fission180_ccx_")
    script = os.path.join(folder, "ccx")
    count = os.path.join(folder, "count")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(
            "#!/bin/sh\n"
            'n=$(cat "%s" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "%s"\n'
            'if [ $n -ge 3 ]; then exec "%s" "$@"; fi\n'
            "echo ' property cards:            0'\n"
            "exit 3\n" % (count, count, real("ccx"))
        )
    os.chmod(script, 0o755)
    sim._binary = lambda name: script if name == "ccx" else real(name)
    try:
        job = sim.Job(study)
        job.wait(600)
    finally:
        sim._binary = real
    out.append(("two stops, then solved on the third try", job.state == "done", job.message))
    shutil.rmtree(folder, ignore_errors=True)
    # a stop that keeps happening still fails, with CalculiX's words, after three tries
    folder = tempfile.mkdtemp(prefix="fission180_ccx_")
    script = os.path.join(folder, "ccx")
    count = os.path.join(folder, "count")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(
            "#!/bin/sh\n"
            'n=$(cat "%s" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "%s"\n'
            "echo ' property cards:            0'\nexit 3\n" % (count, count)
        )
    os.chmod(script, 0o755)
    sim._binary = lambda name: script if name == "ccx" else real(name)
    try:
        job = sim.Job(study)
        job.wait(600)
        with open(count, encoding="utf-8") as handle:
            tries = int(handle.read().strip() or 0)
    finally:
        sim._binary = real
        shutil.rmtree(folder, ignore_errors=True)
    out.append(
        (
            "a stop that keeps happening fails with CalculiX's words",
            job.state == "failed" and "property cards" in (job.message or ""),
            job.message,
        )
    )
    out.append(("... after three tries", tries == 3, tries))
    # Windows' crash (exit code 0xC0000005, which a script here cannot end with: put in its
    # place) five times in a row: solved on the sixth try
    folder = tempfile.mkdtemp(prefix="fission180_ccx_")
    script = os.path.join(folder, "ccx")
    count = os.path.join(folder, "count")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(
            "#!/bin/sh\n"
            'n=$(cat "%s" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "%s"\n'
            'if [ $n -ge 6 ]; then exec "%s" "$@"; fi\n'
            "exit 3\n" % (count, count, real("ccx"))
        )
    os.chmod(script, 0o755)
    sim._binary = lambda name: script if name == "ccx" else real(name)
    after = sim.Job._after_background

    def crashed(job):
        if job.stage == "solve" and job._returncode == 3:
            job._returncode = 0xC0000005
        return after(job)

    sim.Job._after_background = crashed
    try:
        job = sim.Job(study)
        job.wait(600)
    finally:
        sim._binary = real
        sim.Job._after_background = after
        shutil.rmtree(folder, ignore_errors=True)
    out.append(("five Windows crashes, then solved", job.state == "done", job.message))


@engine_check("adaptive mesh refinement")
def check_adaptive(doc, out):
    """The plate with a hole of the accuracy cases, without a local mesh control, at the
    default mesh: adaptive refinement makes the elements where the stress changes the most
    smaller, solve after solve, until the peak stress settles; it ends nearer Peterson's Kt
    than the first solve."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    W, L, t, d, s = 100.0, 200.0, 5.0, 20.0, 10.0
    plate = Part.makeBox(L, W, t).cut(Part.makeCylinder(d / 2, t, App.Vector(L / 2, W / 2, 0)))
    body = make_body(doc, plate)
    study = sim.create_study(doc)
    sim.set_settings(
        study,
        {
            "remove_rigid": True,
            "adaptive": {
                "level": "custom",
                "passes": 4,
                "tolerance": 2.0,
                "portion": 10.0,
                "result": "principal_1",
            },
        },
    )
    ends = faces(body, lambda f: near(f.CenterOfMass.x, 0) or near(f.CenterOfMass.x, L))
    sim.add_item(study, "load", "pressure", [(body, e) for e in ends], {"magnitude": -s})
    ratio = d / W
    kt = 3.0 - 3.14 * ratio + 3.667 * ratio**2 - 1.527 * ratio**3
    expected = kt * s * W / (W - d)
    summary = sim.solve(study, timeout=1200)
    passes = (summary.get("adaptive") or {}).get("passes") or []
    out.append(("several solves", len(passes) >= 2, passes))
    out.append(
        (
            "each solve on a finer mesh",
            all(b["nodes"] > a["nodes"] for a, b in zip(passes, passes[1:])),
            [p["nodes"] for p in passes],
        )
    )
    first = abs(passes[0]["value"] - expected) / expected if passes else 1.0
    last = abs(summary["stats"]["principal_1"]["max"] - expected) / expected
    out.append(
        (
            "the peak stress ends nearer Kt: first %.1f %% off, last %.1f %% (within 5 %%)"
            % (first * 100, last * 100),
            last < first and last <= 0.05,
            [p["value"] for p in passes],
        )
    )
    out.append(("a note says so", any("Adaptive" in n for n in summary["notes"]), summary["notes"]))


@engine_check("contacts and loose bodies")
def check_contacts(doc, out):
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    a = make_body(doc, Part.makeBox(50, 10, 10), "A")
    b = make_body(doc, Part.makeBox(50, 10, 10, App.Vector(50.05, 0, 0)), "B")
    make_body(doc, Part.makeBox(50, 10, 10, App.Vector(100.6, 0, 0)), "C")
    make_body(doc, Part.makeBox(10, 10, 10, App.Vector(40, 5, 0)), "D")  # overlaps A
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(a, one_face(a, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(b, one_face(b, lambda f: near(f.CenterOfMass.z, 10)))],
        {"magnitude": 10.0},
    )
    pairs = sorted((p.Label, q.Label) for p, q, _k in sim.contacts(study))
    out.append(
        (
            "0.05 mm apart is glued, 0.55 mm is not",
            ("A", "B") in pairs and not any("C" in p for p in pairs),
            pairs,
        )
    )
    checks = sim.precheck(study)
    text = " ".join(t for _l, t in checks)
    out.append(("C would fly away: an error naming it", "C is not held" in text, checks))
    out.append(
        (
            "A and D overlap: a warning",
            any(l == "warning" and "A and D overlap" in t for l, t in checks),
            checks,
        )
    )
    # the contacts are remembered per geometry (the pre-check runs after every command):
    # moving a body or changing its shape is seen at once
    b.Placement = App.Placement(App.Vector(1, 0, 0), App.Rotation())
    doc.recompute()
    moved = sorted((p.Label, q.Label) for p, q, _k in sim.contacts(study))
    b.Placement = App.Placement()
    doc.recompute()
    back = sorted((p.Label, q.Label) for p, q, _k in sim.contacts(study))
    out.append(
        (
            "B moved 1 mm away: no longer glued; moved back: glued again",
            ("A", "B") not in moved and ("A", "B") in back and back == pairs,
            (moved, back),
        )
    )
    b.BaseFeature.Shape = Part.makeBox(49, 10, 10, App.Vector(51, 0, 0))
    doc.recompute()
    shorter = sorted((p.Label, q.Label) for p, q, _k in sim.contacts(study))
    out.append(("B made shorter, 1 mm off A: not glued", ("A", "B") not in shorter, shorter))


def _stacked(doc, kind, dz, dx=None, friction=None):
    """Two steel blocks 20 x 20 x 10 mm, B on A. A slides on the ground (Frictionless base),
    both are held on their x = 0 and y = 0 sides by Frictionless planes (so each can still
    grow sideways: a uniaxial stress, no help from the supports), and B's top is moved by dz
    (and dx: then B's x = 0 side is free). Returns (study, A, B, Young's modulus)."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    a = make_body(doc, Part.makeBox(20, 20, 10), "A")
    b = make_body(doc, Part.makeBox(20, 20, 10, App.Vector(0, 0, 10)), "B")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": {"size_pct": 15.0}})
    sim.add_item(
        study, "constraint", "frictionless", [(a, one_face(a, lambda f: near(f.CenterOfMass.z, 0)))]
    )
    for body in (a, b):
        if not (body is b and dx is not None):
            sim.add_item(
                study,
                "constraint",
                "frictionless",
                [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))],
            )
        sim.add_item(
            study,
            "constraint",
            "frictionless",
            [(body, one_face(body, lambda f: near(f.CenterOfMass.y, 0)))],
        )
    sim.add_item(
        study,
        "constraint",
        "displacement",
        [(b, one_face(b, lambda f: near(f.CenterOfMass.z, 20)))],
        {"x": dx, "y": None, "z": dz},
    )
    if kind != "bonded":
        sim.set_contact(study, a, b, kind, friction)
    return study, a, b, material(study, a)["youngs_mpa"]


def _top_force(summary):
    r = summary["reactions"]["Prescribed Displacement 1"]
    return r["x"], r["z"]


@engine_check("contacts: separation, sliding, rough, no contact")
def check_contact_types(doc, out):
    """Fusion's contact types against hand calculations. Two blocks of 10 mm, pressed or
    pulled 0.01 mm at the top: a uniaxial stress through both, so the force is
    E * area * 0.01 / 20 mm = 40 000 N (steel) wherever the contact carries it. Separation
    and Rough carry a push but no pull (pulled: no force, the top block lifts off); Sliding
    carries both but no sideways force (moved sideways while pressed: no force along x);
    No Contact carries nothing; Bonded carries everything (sideways too)."""
    import FreeCAD as App

    from fission180 import simulation as sim

    def solved(kind, dz, dx=None):
        d = App.newDocument("Contacts")
        try:
            study, a, b, E = _stacked(d, kind, dz, dx)
            hand = E * 400.0 * abs(dz) / 20.0
            types = [k for _a, _b, k in sim.contacts(study)]
            job = sim.Job(study)
            job.wait(600)
            if job.state != "done":
                return None, hand, types, job.message
            return _top_force(job.summary), hand, types, job.summary
        finally:
            App.closeDocument(d.Name)

    def close(got, want, pct):
        return abs(got - want) <= abs(want) * pct / 100.0

    for kind in ("separation", "sliding", "rough", "no_contact"):
        force, hand, types, detail = solved(kind, -0.01)
        out.append(("%s: the pair has the type" % kind, types == [kind], types))
        if force is None:
            out.append(("%s pressed: solved" % kind, False, detail))
            continue
        want = 0.0 if kind == "no_contact" else hand
        out.append(
            (
                "%s pressed 0.01 mm: %.0f N (hand: %.0f N, within 0.5 %%)"
                % (kind, abs(force[1]), want),
                close(abs(force[1]), want, 0.5) if want else abs(force[1]) < 1e-6 * hand,
                force,
            )
        )
        force, hand, _types, detail = solved(kind, 0.01)
        if force is None:
            out.append(("%s pulled: solved" % kind, False, detail))
            continue
        want = hand if kind == "sliding" else 0.0
        out.append(
            (
                "%s pulled 0.01 mm: %.0f N (hand: %.0f N%s)"
                % (
                    kind,
                    abs(force[1]),
                    want,
                    ": it never opens" if want else ": the block lifts off, no pull",
                ),
                close(abs(force[1]), want, 0.5) if want else abs(force[1]) < 1e-3 * hand,
                force,
            )
        )
    # sideways while pressed: Bonded and Rough hold, Sliding and Separation (no friction) let go
    bonded, _hand, _t, detail = solved("bonded", -0.01, 0.005)
    out.append(("bonded pressed and moved sideways: solved", bonded is not None, detail))
    if bonded is not None:
        out.append(
            ("bonded: a sideways force (%.0f N)" % abs(bonded[0]), abs(bonded[0]) > 1000.0, bonded)
        )
        for kind in ("sliding", "separation", "rough"):
            force, hand, _t, detail = solved(kind, -0.01, 0.005)
            if force is None:
                out.append(("%s sideways: solved" % kind, False, detail))
                continue
            if kind == "rough":
                ok = close(abs(force[0]), abs(bonded[0]), 5.0)
                text = "rough holds like bonded (%.0f N against %.0f N, within 5 %%)" % (
                    abs(force[0]),
                    abs(bonded[0]),
                )
            else:
                ok = abs(force[0]) < 1e-3 * abs(bonded[0])
                text = "%s slides: no sideways force (%.3g N; bonded %.0f N)" % (
                    kind,
                    abs(force[0]),
                    abs(bonded[0]),
                )
            out.append((text, ok, (force, bonded)))


@engine_check("contacts: a body pulled off its contact")
def check_pulled_off(doc, out):
    """A bar fixed at its end and a second one held only by its Rough contact with it, pulled
    away with 100 N: nothing holds it, so the study says so (before 2026-12-21 it "solved" as
    if the two were glued, 100 N carried by the open contact; 1000 N blamed "two constraints").
    Pushed on, it solves."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    a = make_body(doc, Part.makeBox(50, 10, 10), "A")
    b = make_body(doc, Part.makeBox(50, 10, 10, App.Vector(50, 0, 0)), "B")
    study = sim.create_study(doc)
    sim.add_item(
        study, "constraint", "fixed", [(a, one_face(a, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    load = sim.add_item(
        study,
        "load",
        "force",
        [(b, one_face(b, lambda f: near(f.CenterOfMass.x, 100)))],
        {"direction": "vector", "vector": [1, 0, 0], "magnitude": 100.0},
    )
    sim.set_contact(study, a, b, "rough")
    job = sim.Job(study)
    job.wait(120)
    out.append(
        (
            "pulled with 100 N: refused with the contact named",
            job.state == "failed" and "contact" in job.message,
            (job.state, job.message),
        )
    )
    sim.update_item(load, opts={"vector": [-1, 0, 0]})
    job = sim.Job(study)
    job.wait(120)
    moved = job.summary["stats"]["displacement"]["max"] if job.state == "done" else 0.0
    hand = 100.0 * 100.0 / (material(study, a)["youngs_mpa"] * 100.0)
    out.append(
        (
            "pushed with 100 N: %.4g mm (hand: %.4g mm, within 6 %%)" % (moved, hand),
            abs(moved - hand) <= 0.06 * hand,
            (job.state, job.message),
        )
    )


@engine_check("results of a load case made or deleted after the solve")
def check_cases_after_solve(doc, out):
    """A load case added after the solve has no results: the report shows the solved one (it
    listed the new case's empty setup beside the other's numbers). One deleted after the solve
    is not in the report any more (it was, under the name "2")."""
    import tempfile

    from fission180 import simulation as sim
    from fission180 import simulation_results as results

    body, study = _cantilever(doc)
    fixed = [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    tip = [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 100)))]
    sim.solve(study)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_report_"), "report.html")

    def report():
        results.write_report(study, path)
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    second = sim.add_load_case(study, "Second")
    out.append(("one case solved", sim.solved_cases(study) == ["1"], sim.solved_cases(study)))
    text = report()
    out.append(("a new case is not in the report", "Second" not in text, ""))
    out.append(("the solved case's constraint is", "Fixed 1" in text, ""))
    sim.add_item(study, "constraint", "fixed", fixed)
    sim.add_item(
        study,
        "load",
        "force",
        tip,
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 50.0},
    )
    sim.solve(study)
    out.append(("both solved", sorted(sim.solved_cases(study)) == ["1", second], ""))
    out.append(("both in the report", report().count("<h2>Results</h2>") == 2, ""))
    sim.delete_load_case(study, second)
    out.append(("deleted: one left", sim.solved_cases(study) == ["1"], sim.solved_cases(study)))
    out.append(("deleted: one in the report", report().count("<h2>Results</h2>") == 1, ""))


@engine_check("a body in two pieces")
def check_two_pieces(doc, out):
    """One body made of two blocks 20 mm apart, the first held: the pre-check says that a piece
    of the body is held by nothing (it was green, and the solve then failed with "every body
    must be held", which this body was). Held too, it solves."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    shape = Part.makeCompound(
        [Part.makeBox(10, 10, 10), Part.makeBox(10, 10, 10, App.Vector(30, 0, 0))]
    )
    body = make_body(doc, shape)
    study = sim.create_study(doc)
    down = {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0}
    end = one_face(body, lambda f: near(f.CenterOfMass.x, 40))
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(study, "load", "force", [(body, end)], down)
    errors = [t for level, t in sim.precheck(study) if level == "error"]
    out.append(
        ("one piece held by nothing: said so", len(errors) == 1 and "piece" in errors[0], errors)
    )
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 30)))]
    )
    errors = [t for level, t in sim.precheck(study) if level == "error"]
    out.append(("both held: no error", not errors, errors))
    job = sim.Job(study)
    job.wait(120)
    out.append(("and it solves", job.state == "done", job.message))


@engine_check("contacts: friction and the contact manager's settings")
def check_contact_settings(doc, out):
    """A pair's own type wins over the study's automatic type; None goes back to it; an
    unbuilt type is refused with its sentence; the type is kept by Clone Study; separation's
    friction coefficient is kept (and only separation has one)."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim
    from fission180 import simulation_core as core

    a = make_body(doc, Part.makeBox(20, 20, 10), "A")
    b = make_body(doc, Part.makeBox(20, 20, 10, App.Vector(0, 0, 10)), "B")
    study = sim.create_study(doc)
    out.append(("automatic: bonded", [k for _a, _b, k in sim.contacts(study)] == ["bonded"], None))
    sim.set_settings(study, {"contacts": "sliding"})
    out.append(
        (
            "the study's automatic type: sliding",
            [k for _a, _b, k in sim.contacts(study)] == ["sliding"],
            [(p.Label, q.Label, k) for p, q, k in sim.contacts(study)],
        )
    )
    got = sim.set_contact(study, b, a, "separation", 0.3)
    out.append(("the pair's own: separation, friction 0.3", got == {"type": "separation", "friction": 0.3, "penetration": "symmetric"}, got))
    clone = sim.clone_study(study)
    out.append(("Clone Study keeps it", sim.contact_options(clone, a, b) == got, sim.contact_options(clone, a, b)))
    got = sim.set_contact(study, a, b, "rough", 0.3)
    out.append(("rough has no friction coefficient to set", got["friction"] == 0.0, got))
    try:
        sim.set_contact(study, a, b, "glue")
        refused = None
    except sim.SimulationError as exc:
        refused = str(exc)
    out.append(("an unknown type refused with its sentence", bool(refused) and core.CONTACT_NOT_AVAILABLE in refused, refused))
    got = sim.set_contact(study, a, b, "offset_bonded")
    kinds = [k for _p, _q, k in sim.contacts(study)]
    out.append(("offset bonded on touching bodies: glued (Bonded through the shared mesh)", got["type"] == "offset_bonded" and kinds == ["offset_bonded"] and not sim._contact_plan(study, None, [a, b])[0], (got, kinds)))
    sim.set_contact(study, a, b, None)
    out.append(("None: back to the automatic type", sim.contact_options(study, a, b)["type"] == "sliding", sim.contact_options(study, a, b)))
    checks = sim.precheck(study)
    out.append(
        (
            "the pre-check says what a sliding contact needs",
            any(l == "warning" and "Sliding contact" in t for l, t in checks),
            checks,
        )
    )


@engine_check("several load cases in one study")
def check_load_cases(doc, out):
    """Fusion's load cases: one study, one mesh, each case its own constraints and loads. A
    steel cantilever 100 x 10 x 10 mm: Load Case 1 fixed at x = 0 with 100 N down at x = 100;
    Load Case 2 (New Load Case) fixed at x = 100 with 300 N up at x = 0. Each case against
    beam theory, F L^3 / 3EI (within 3 %, as the cantilever benchmark), its own reaction, and
    the results shown follow the active case without making the study out of date; Clone
    Load Case copies a case's items; deleting a case takes its items with it."""
    import Part

    from fission180 import simulation as sim

    body = make_body(doc, Part.makeBox(100, 10, 10))
    study = sim.create_study(doc)
    end0 = one_face(body, lambda f: near(f.CenterOfMass.x, 0))
    end1 = one_face(body, lambda f: near(f.CenterOfMass.x, 100))
    out.append(("one load case to begin with", [c["label"] for c in sim.load_cases(study)] == ["Load Case 1"], sim.load_cases(study)))
    sim.add_item(study, "constraint", "fixed", [(body, end0)])
    sim.add_item(study, "load", "force", [(body, end1)], {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0})
    second = sim.add_load_case(study)
    out.append(("New Load Case: Load Case 2, active", sim.active_case(study) == second and sim.case_label(study, second) == "Load Case 2", sim.load_cases(study)))
    sim.add_item(study, "constraint", "fixed", [(body, end1)])
    sim.add_item(study, "load", "force", [(body, end0)], {"direction": "vector", "vector": [0, 0, 1], "magnitude": 300.0})
    labels = lambda case: [i.Label for i in sim.items(study, case=case)]  # noqa: E731
    out.append(("each case its own items", labels("1") == ["Fixed 1", "Force 1"] and labels(second) == ["Fixed 2", "Force 2"], (labels("1"), labels(second))))
    job = sim.Job(study)
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    if job.state != "done":
        return
    props = material(study, body)
    E, inertia, L = props["youngs_mpa"], 10.0 * 10.0**3 / 12.0, 100.0
    for case, force, fixed in (("1", 100.0, "Fixed 1"), (second, 300.0, "Fixed 2")):
        m = sim.summary(study, case)
        hand = force * L**3 / (3 * E * inertia)
        tip = m["stats"]["displacement"]["max"]
        out.append(
            (
                "%s: tip %.4f mm, beam theory %.4f (%.1f %%, within 3 %%)"
                % (sim.case_label(study, case), tip, hand, (tip / hand - 1) * 100),
                abs(tip / hand - 1) <= 0.03,
                m["stats"]["displacement"],
            )
        )
        reaction = m["reactions"].get(fixed, {}).get("total")
        out.append(("%s: %s takes %.0f N" % (sim.case_label(study, case), fixed, force), reaction is not None and abs(reaction - force) <= 0.01 * force, m["reactions"]))
    first_result = sim.result_object(study, "1")
    out.append(("a result object per case", first_result is not None and sim.result_object(study, second) is not first_result, None))
    sim.set_active_case(study, "1")
    shown = sim.summary(study)
    out.append(("Load Case 1 active: its results shown", shown.get("case") == "1" and sim.result_object(study) is first_result, shown.get("case")))
    out.append(("switching cases leaves the results up to date", not sim.out_of_date(study), None))
    cloned = sim.add_load_case(study, "Copy", copy_from=second)
    out.append(("Clone Load Case copies its items", len(sim.items(study, case=cloned)) == 2 and sim.case_label(study, cloned) == "Copy", labels(cloned)))
    out.append(("a new case makes the results out of date", sim.out_of_date(study), None))
    sim.delete_load_case(study, cloned)
    out.append(("deleting a case takes its items", len(sim.items(study)) == 4 and cloned not in [c["id"] for c in sim.load_cases(study)], [i.Label for i in sim.items(study)]))
    try:
        sim.delete_load_case(study, "1")
        sim.delete_load_case(study, second)
        refused = None
    except sim.SimulationError as exc:
        refused = str(exc)
    out.append(("a study keeps one load case", bool(refused) and len(sim.load_cases(study)) == 1, refused))


@engine_check("contacts: penetration type")
def check_penetration(doc, out):
    """Fusion's Penetration Type on a Separation contact: two 10 mm steel blocks pressed
    0.01 mm (hand: E * 400 * 0.01 / 20 = 40 000 N). Symmetric (the default: each body's nodes
    against the other's faces, two contact pairs in CalculiX) and Unsymmetric (one pair) both
    within 0.5 %; pulled, both let go."""
    import FreeCAD as App

    from fission180 import simulation as sim

    for penetration in ("symmetric", "unsymmetric"):
        for dz in (-0.01, 0.01):
            d = App.newDocument("Penetration")
            try:
                study, a, b, E = _stacked(d, "separation", dz)
                sim.set_contact(study, a, b, "separation", None, penetration)
                job = sim.Job(study)
                job.wait(600)
                if job.state != "done":
                    out.append(("%s %s: solved" % (penetration, dz), False, job.message))
                    continue
                force = abs(_top_force(job.summary)[1])
                hand = E * 400.0 * 0.01 / 20.0
                if dz < 0:
                    out.append(("%s pressed: %.0f N (hand %.0f, within 0.5 %%)" % (penetration, force, hand), abs(force / hand - 1) <= 0.005, force))
                else:
                    out.append(("%s pulled: %.3g N (lets go)" % (penetration, force), force < 1e-3 * hand, force))
            finally:
                App.closeDocument(d.Name)


@engine_check("contacts: contact pressure")
def check_contact_pressure(doc, out):
    """Contact Pressure, read from CalculiX's contact output (*CONTACT FILE: FreeCAD's reader
    skips it). Two 20 x 20 mm steel blocks pressed 0.01 mm through a Separation contact: hand
    calculation force / area = (E * 400 * 0.01 / 20) / 400 = E * 0.0005 (about 100 MPa for
    steel), the same at every node of the contact face, and the force the solve reports over
    the face area agrees. Bonded blocks have no contact, so no Contact Pressure result."""
    import FreeCAD as App

    from fission180 import simulation as sim

    study, a, b, E = _stacked(doc, "separation", -0.01)
    job = sim.Job(study)
    job.wait(600)
    out.append(("pressed: solved", job.state == "done", job.message))
    if job.state != "done":
        return
    hand = E * 0.0005
    force = abs(_top_force(job.summary)[1])
    res = sim.Results(sim.result_object(study))
    try:
        values = res.values("contact_pressure")
    except Exception as exc:
        out.append(("pressed: has a Contact Pressure result", False, exc))
        return
    face = [v for v, p in zip(values, res.points) if p is not None and abs(p.z - 10.0) < 1e-6]
    on = sorted(v for v in face if v > 0)
    mean = sum(on) / len(on) if on else 0.0
    median = on[len(on) // 2] if on else 0.0
    out.append(("pressed: pressure on %d of the %d contact-face nodes" % (len(on), len(face)), face and len(on) >= 0.9 * len(face), (len(on), len(face))))
    out.append(("pressed: median %.2f MPa (hand force / area %.2f, within 2 %%)" % (median, hand), abs(median / hand - 1) <= 0.02, on[:5] + on[-5:]))
    out.append(("pressed: mean %.2f MPa (within 3 %%; reaction / area %.2f)" % (mean, force / 400.0), abs(mean / hand - 1) <= 0.03 and abs(force / 400.0 / hand - 1) <= 0.01, (mean, force)))
    away = [v for v, p in zip(values, res.points) if p is not None and abs(p.z - 10.0) > 1.0]
    out.append(("pressed: none away from the contact", max(away or [0.0]) == 0.0, max(away or [0.0])))
    stats = job.summary.get("stats", {}).get("contact_pressure") or {}
    out.append(("pressed: summary max %.2f MPa (within 10 %% of the hand value)" % stats.get("max", 0.0), abs(stats.get("max", 0.0) / hand - 1) <= 0.10, stats))
    d = App.newDocument("Bonded")
    try:
        study, a, b, E = _stacked(d, "bonded", -0.01)
        job = sim.Job(study)
        job.wait(600)
        out.append(("bonded: solved", job.state == "done", job.message))
        if job.state == "done":
            out.append(("bonded: no Contact Pressure result", "contact_pressure" not in job.summary.get("stats", {}), list(job.summary.get("stats", {}))))
    finally:
        App.closeDocument(d.Name)


def _gapped(doc, gap, dz, dx=None):
    """Steel blocks A (20 x 20 x 10 mm) and B on top of it with a `gap` between them, held as
    _stacked's (A on a Frictionless base, both on Frictionless x = 0 and y = 0 sides; B's
    x = 0 side free when dx is given), B's top moved by (dx, dz). Returns (study, A, B, E)."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    a = make_body(doc, Part.makeBox(20, 20, 10), "A")
    b = make_body(doc, Part.makeBox(20, 20, 10, App.Vector(0, 0, 10 + gap)), "B")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": {"size_pct": 15.0}})
    sim.add_item(study, "constraint", "frictionless", [(a, one_face(a, lambda f: near(f.CenterOfMass.z, 0)))])
    for body in (a, b):
        if not (body is b and dx is not None):
            sim.add_item(study, "constraint", "frictionless", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))])
        sim.add_item(study, "constraint", "frictionless", [(body, one_face(body, lambda f: near(f.CenterOfMass.y, 0)))])
    top = 20 + gap
    sim.add_item(study, "constraint", "displacement", [(b, one_face(b, lambda f: near(f.CenterOfMass.z, top)))], {"x": dx, "y": None, "z": dz})
    return study, a, b, material(study, a)["youngs_mpa"]


@engine_check("contacts: offset bonded")
def check_offset_bonded(doc, out):
    """Fusion's Offset Bonded: bodies farther apart than the contact tolerance (0.1 mm) but
    within the search distance (1 mm by default) glued across their gap (CalculiX *TIE, the
    gap kept rigid). Hand calculation: two 10 mm steel blocks with a 0.5 mm gap, B's top
    pushed 0.01 mm: the steel is 20 mm long in all, E * 400 * 0.01 / 20 = 40 000 N, as for
    Bonded blocks that touch (within 2 %); the gap does not close (A's top moves as B's
    bottom, within 2 %). Pushed sideways 0.01 mm (x) the tie carries shear too: within 5 %
    of the same blocks Bonded (touching). Not found:
    a 2 mm gap (outside the search distance) is not glued."""
    import FreeCAD as App

    from fission180 import simulation as sim

    study, a, b, E = _gapped(doc, 0.5, -0.01)
    gaps = [(p.Label, q.Label, round(g, 3)) for p, q, g in sim.near_pairs(study)]
    out.append(("0.5 mm gap: a pair within the search distance, not touching", gaps == [("A", "B", 0.5)] and not sim.contacts(study), (gaps, sim.contacts(study))))
    sim.set_contact(study, a, b, "offset_bonded")
    kinds = [(p.Label, q.Label, k) for p, q, k in sim.contacts(study)]
    out.append(("glued across it", kinds == [("A", "B", "offset_bonded")], kinds))
    errors = [t for level, t in sim.precheck(study) if level == "error"]
    out.append(("the pre-check holds B through A (nothing loose)", not errors, errors))
    job = sim.Job(study)
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    if job.state != "done":
        return
    hand = E * 400.0 * 0.01 / 20.0
    force = abs(_top_force(job.summary)[1])
    out.append(("pressed 0.01 mm: %.0f N (hand %.0f, within 2 %%)" % (force, hand), abs(force / hand - 1) <= 0.02, job.summary["reactions"]))
    res = sim.Results(sim.result_object(study))
    dz = [v for v in res.values("dz")]
    a_top = [d for d, p in zip(dz, res.points) if p is not None and near(p.z, 10.0)]
    b_bottom = [d for d, p in zip(dz, res.points) if p is not None and near(p.z, 10.5)]
    mean = lambda v: sum(v) / len(v) if v else 0.0  # noqa: E731
    out.append(("the gap does not close: A's top %.5f, B's bottom %.5f mm (hand -0.005)" % (mean(a_top), mean(b_bottom)), a_top and b_bottom and abs(mean(a_top) / -0.005 - 1) <= 0.02 and abs(mean(b_bottom) / mean(a_top) - 1) <= 0.02, (mean(a_top), mean(b_bottom))))
    side = {}
    for gap, kind in ((0.0, "bonded"), (0.5, "offset_bonded")):
        d = App.newDocument("Sideways")
        try:
            st, pa, pb, _E = _gapped(d, gap, 0.0, 0.01)
            sim.set_contact(st, pa, pb, kind)
            job = sim.Job(st)
            job.wait(600)
            side[kind] = abs(_top_force(job.summary)[0]) if job.state == "done" else None
        finally:
            App.closeDocument(d.Name)
    ok = side.get("bonded") and side.get("offset_bonded")
    out.append(("pushed sideways: %s N against Bonded %s N (within 5 %%)" % (side.get("offset_bonded"), side.get("bonded")), bool(ok) and abs(side["offset_bonded"] / side["bonded"] - 1) <= 0.05, side))
    d = App.newDocument("FarGap")
    try:
        st, pa, pb, _E = _gapped(d, 2.0, -0.01)
        out.append(("2 mm gap: outside the 1 mm search distance", not sim.near_pairs(st), sim.near_pairs(st)))
        sim.set_contact(st, pa, pb, "offset_bonded")
        out.append(("2 mm gap: not glued", not sim.contacts(st), sim.contacts(st)))
    finally:
        App.closeDocument(d.Name)


@engine_check("contacts: three bodies along one edge")
def check_three_bodies(doc, out):
    """Blocks B and C stand side by side on block A and are glued (Bonded) to each other; A-B
    and A-C are Separation. The mesh is cut apart between A and the B + C pair only: no node
    of A is a node of B or C, and B and C still share every node of their common face,
    including the line where all three meet (before 0.1.0-beta.4.5.1 C's nodes on that line
    went with A, and B and C came apart there). Hand calculation: A fixed at its base, B and C
    pressed 0.01 mm at their tops: E * 400 mm2 * 0.01 / 20 mm = 40 000 N through the
    contact, B + C's joint face unloaded."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    a = make_body(doc, Part.makeBox(20, 20, 10), "A")
    b = make_body(doc, Part.makeBox(20, 10, 10, App.Vector(0, 0, 10)), "B")
    c = make_body(doc, Part.makeBox(20, 10, 10, App.Vector(0, 10, 10)), "C")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": {"size_pct": 15.0}})
    sim.add_item(study, "constraint", "frictionless", [(a, one_face(a, lambda f: near(f.CenterOfMass.z, 0)))])
    for body in (a, b, c):
        sim.add_item(study, "constraint", "frictionless", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))])
    sim.add_item(study, "constraint", "frictionless", [(a, one_face(a, lambda f: near(f.CenterOfMass.y, 0)))])
    sim.add_item(study, "constraint", "frictionless", [(b, one_face(b, lambda f: near(f.CenterOfMass.y, 0)))])
    tops = [(body, one_face(body, lambda f: near(f.CenterOfMass.z, 20))) for body in (b, c)]
    sim.add_item(study, "constraint", "displacement", tops, {"x": None, "y": None, "z": -0.01})
    sim.set_contact(study, a, b, "separation")
    sim.set_contact(study, a, c, "separation")
    kinds = sorted((p.Label, q.Label, k) for p, q, k in sim.contacts(study))
    out.append(("A-B, A-C separation, B-C bonded", kinds == [("A", "B", "separation"), ("A", "C", "separation"), ("B", "C", "bonded")], kinds))
    job = sim.Job(study)
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    if job.state != "done":
        return
    plain = job._plain
    nodes_of = {}
    for index, body in enumerate(job._owners, 1):
        for e in plain.groups["Solid"][index][0]:
            nodes_of.setdefault(body.Label, set()).update(plain.volumes[e])
    out.append(("no node of A is B's or C's", not (nodes_of["A"] & (nodes_of["B"] | nodes_of["C"])), None))
    joint = {n for n in nodes_of["B"] & nodes_of["C"]}
    wanted = {n for n in nodes_of["B"] | nodes_of["C"] if abs(plain.nodes[n][1] - 10.0) < 1e-6}
    edge = {n for n in wanted if abs(plain.nodes[n][2] - 10.0) < 1e-6}
    out.append(("B and C share their whole joint face (%d nodes), the line all three meet on (%d) too" % (len(wanted), len(edge)), joint == wanted and edge and edge <= joint, (len(joint), len(wanted), len(edge & joint), len(edge))))
    E = material(study, a)["youngs_mpa"]
    hand = E * 400.0 * 0.01 / 20.0
    got = abs(job.summary["reactions"]["Prescribed Displacement 1"]["z"])
    out.append(("pressed 0.01 mm: %.0f N (hand %.0f, within 0.5 %%)" % (got, hand), abs(got / hand - 1) <= 0.005, job.summary["reactions"]))


@engine_check("held only through a frictionless contact")
def check_contact_held(doc, out):
    """Block B rests on block A, which is fixed at its base; B is pushed down. Bonded or Rough:
    B is held through A. Sliding, or Separation without friction: across the contact A holds
    B only along the contact's normal, so B could still slide in X and Y and turn about Z:
    the pre-check names it (CalculiX would fail on it), and DOF View shows those three ways.
    Frictionless planes on B's x = 0 and y = 0 sides hold the rest: no error."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    a = make_body(doc, Part.makeBox(20, 20, 10), "A")
    b = make_body(doc, Part.makeBox(20, 20, 10, App.Vector(0, 0, 10)), "B")
    study = sim.create_study(doc)
    sim.add_item(study, "constraint", "fixed", [(a, one_face(a, lambda f: near(f.CenterOfMass.z, 0)))])
    sim.add_item(study, "load", "force", [(b, one_face(b, lambda f: near(f.CenterOfMass.z, 20)))], {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0})

    def b_errors():
        return [t for l, t in sim.precheck(study) if l == "error" and "B" in t]

    for kind, friction, held in (("bonded", None, True), ("rough", None, True), ("separation", 0.3, True), ("sliding", None, False), ("separation", 0.0, False)):
        sim.set_contact(study, a, b, kind, friction)
        errors = b_errors()
        name = "%s%s" % (kind, "" if friction is None else " (friction %g)" % friction)
        if held:
            out.append(("%s: B held through A" % name, not errors, errors))
        else:
            out.append(("%s: the pre-check says B can still slide" % name, bool(errors) and "slide" in errors[0], errors))
            free = [m for piece, _c, modes in sim.free_motions(study) if [x.Label for x in piece] == ["B"] for m in modes]
            kinds = sorted((k, tuple(round(abs(v), 3) for v in d)) for k, d, _p in free)
            out.append(("%s: DOF View: slides in X and Y, turns about Z" % name, kinds == [("slide", (0.0, 1.0, 0.0)), ("slide", (1.0, 0.0, 0.0)), ("turn", (0.0, 0.0, 1.0))], kinds))
    sim.set_contact(study, a, b, "sliding")
    sim.add_item(study, "constraint", "frictionless", [(b, one_face(b, lambda f: near(f.CenterOfMass.x, 0)))])
    sim.add_item(study, "constraint", "frictionless", [(b, one_face(b, lambda f: near(f.CenterOfMass.y, 0)))])
    out.append(("sliding with B's sides on frictionless planes: held", not b_errors(), b_errors()))
    job = sim.Job(study)
    job.wait(300)
    out.append(("and it solves", job.state == "done", job.message))


@engine_check("a report covering several load cases")
def check_case_report(doc, out):
    """RESULT TOOLS > Report on a study with two load cases (a cantilever: 100 N down at the
    tip, then fixed at the other end with 300 N up): one part per case, each with its own
    loads and reactions (100 N and 300 N, the hand's statics), the case shown first."""
    import tempfile

    import Part

    from fission180 import simulation as sim
    from fission180 import simulation_results as results

    body = make_body(doc, Part.makeBox(100, 10, 10))
    study = sim.create_study(doc)
    end0 = one_face(body, lambda f: near(f.CenterOfMass.x, 0))
    end1 = one_face(body, lambda f: near(f.CenterOfMass.x, 100))
    sim.add_item(study, "constraint", "fixed", [(body, end0)])
    sim.add_item(study, "load", "force", [(body, end1)], {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0})
    second = sim.add_load_case(study, "Turned")
    sim.add_item(study, "constraint", "fixed", [(body, end1)])
    sim.add_item(study, "load", "force", [(body, end0)], {"direction": "vector", "vector": [0, 0, 1], "magnitude": 300.0})
    sim.solve(study, timeout=600)
    sim.set_active_case(study, "1")
    with tempfile.TemporaryDirectory() as work:
        path = results.write_report(study, work + "/report.html")
        text = open(path, encoding="utf-8").read()
    import re

    one = text.find('<h1 class="study">Study 1 - Static Stress, Load Case 1')
    two = text.find('<h1 class="study">Study 1 - Static Stress, Turned')
    out.append(("a part per load case, the one shown first", 0 <= one < two, (one, two)))
    first, rest = text[one:two], text[two:]

    def reaction(part, label):
        found = re.search(
            r"<td>%s</td>(?:<td>[^<]*</td>){3}<td>([^<]*)</td>" % re.escape(label), part
        )
        return float(found.group(1)) if found else None

    r1, r2 = reaction(first, "Fixed 1"), reaction(rest, "Fixed 2")
    out.append(("Load Case 1's part: Force 1 (100 N), Fixed 1 takes %s N" % r1, "Force 100 N" in first and "Force 2" not in first and r1 is not None and abs(r1 - 100.0) < 1.0, r1))
    out.append(("Turned's part: Force 2 (300 N), Fixed 2 takes %s N" % r2, "Force 300 N" in rest and "Force 1<" not in rest and r2 is not None and abs(r2 - 300.0) < 3.0, r2))
    out.append(("the contacts line is honest", "No bodies of the study touch." in text, None))
    del second


@engine_check("gravity per load case")
def check_case_gravity(doc, out):
    """Fusion keeps gravity in each load case. A steel bar 20 x 20 x 200 mm hanging from its
    top (as the hanging_bar benchmark): Load Case 1 with gravity, the top stress rho g L;
    Load Case 2 (Clone Load Case, gravity switched off there) pulled by 20 N at its bottom: the
    top stress 20 N / 400 mm2 = 0.05 MPa and a reaction of 20 N, no weight in it (with the
    weight it would read 0.065 MPa). A New Load Case starts without gravity."""
    import Part

    from fission180 import simulation as sim

    L = 200.0
    body = make_body(doc, Part.makeBox(20, 20, L))
    study = sim.create_study(doc)
    sim.set_settings(study, {"gravity": {"on": True, "direction": [0, 0, -1]}})
    top = one_face(body, lambda f: near(f.CenterOfMass.z, L))
    sim.add_item(study, "constraint", "frictionless", [(body, top)])
    sim.add_item(study, "constraint", "fixed", [(body, vertex_at(body, (0, 0, L)))], {"z": False})
    sim.add_item(study, "constraint", "fixed", [(body, vertex_at(body, (20, 0, L)))], {"x": False, "z": False})
    pulled = sim.add_load_case(study, "Pulled", copy_from="1")
    out.append(("Clone Load Case keeps gravity", sim.settings(study)["gravity"]["on"], sim.settings(study)["gravity"]))
    sim.set_settings(study, {"gravity": {"on": False}})
    bottom = one_face(body, lambda f: near(f.CenterOfMass.z, 0))
    sim.add_item(study, "load", "force", [(body, bottom)], {"direction": "vector", "vector": [0, 0, -1], "magnitude": 20.0})
    out.append(("switched off in Pulled only", sim.case_gravity(study, "1")["on"] and not sim.case_gravity(study, pulled)["on"], (sim.case_gravity(study, "1"), sim.case_gravity(study, pulled))))
    fresh = sim.add_load_case(study, "Empty")
    out.append(("a New Load Case starts without gravity", not sim.case_gravity(study, fresh)["on"], sim.case_gravity(study, fresh)))
    sim.delete_load_case(study, fresh)
    job = sim.Job(study)
    job.wait(600)
    out.append(("solved", job.state == "done", job.message))
    if job.state != "done":
        return
    props = material(study, body)
    weight_stress = props["density"] * 1e-12 * 9806.65 * L

    def top_stress():
        return mean(v for p, v in node_values(study, "szz") if near(p[2], L, 1e-6))

    sim.set_active_case(study, "1")
    got = top_stress()
    out.append(("Load Case 1: top stress %.5f MPa = rho g L %.5f (within 3 %%)" % (got, weight_stress), abs(got / weight_stress - 1) <= 0.03, got))
    sim.set_active_case(study, pulled)
    got = top_stress()
    out.append(("Pulled: top stress %.5f MPa = 20 N / 400 mm2 (no weight in it)" % got, abs(got / 0.05 - 1) <= 0.03, got))
    total = sum(r["z"] for r in sim.summary(study, pulled)["reactions"].values())
    out.append(("Pulled: the supports take 20 N (%.3f)" % total, abs(abs(total) - 20.0) <= 0.2, sim.summary(study, pulled)["reactions"]))


@engine_check("a load case with nothing to hold it is named by the pre-check")
def check_load_case_precheck(doc, out):
    """A second load case with a load but no constraint: the solve's pre-check names that
    case (the first one is fine)."""
    import Part

    from fission180 import simulation as sim

    body = make_body(doc, Part.makeBox(100, 10, 10))
    study = sim.create_study(doc)
    end0 = one_face(body, lambda f: near(f.CenterOfMass.x, 0))
    end1 = one_face(body, lambda f: near(f.CenterOfMass.x, 100))
    sim.add_item(study, "constraint", "fixed", [(body, end0)])
    sim.add_item(study, "load", "force", [(body, end1)], {"magnitude": 10.0})
    out.append(("one case: ready", not [t for l, t in sim.precheck(study, "every") if l == "error"], sim.precheck(study, "every")))
    sim.add_load_case(study, "Lifted")
    sim.add_item(study, "load", "force", [(body, end1)], {"magnitude": 10.0})
    errors = [t for l, t in sim.precheck(study, "every") if l == "error"]
    out.append(("the second case is named", errors and all(t.startswith("Lifted: ") for t in errors), errors))
    job = sim.Job(study)
    job.wait(300)
    out.append(("the solve refuses with it", job.state == "failed" and "Lifted:" in job.message, job.message))


@engine_check("a study solved before thin-wall sizing is not out of date")
def check_old_signature(doc, out):
    """A study saved by a version without "Size elements to thin walls" (its settings have no
    such key) keeps its fingerprints after the update (its results are not marked out of
    date); switching the setting off counts as a change, on again is as before."""
    from fission180 import bodies
    from fission180 import simulation as sim

    body, study = _cantilever(doc)
    now = (sim.signature(study), sim.mesh_signature(study))
    data = sim.study_data(study)
    data["settings"]["mesh"].pop("thin_walls", None)
    bodies.save_meta(study, sim.STUDY_PROP, data)
    out.append(
        (
            "saved without the setting: the same fingerprints",
            (sim.signature(study), sim.mesh_signature(study)) == now,
            now,
        )
    )
    sim.set_settings(study, {"mesh": {"thin_walls": False}})
    off = (sim.signature(study), sim.mesh_signature(study))
    out.append(("switched off: both change", off[0] != now[0] and off[1] != now[1], off))
    sim.set_settings(study, {"mesh": {"thin_walls": True}})
    out.append(
        (
            "on again: as before",
            (sim.signature(study), sim.mesh_signature(study)) == now,
            None,
        )
    )


@engine_check("a big study is handed over without freezing the window")
def check_big_handover(doc, out):
    """A plate with 144 holes meshed fine (about 156 000 nodes): every turn the solve takes on
    the caller's thread (the window's, through a timer) is timed with the test's own clock.
    Before 0.1.0-beta.4.5.1 FreeCAD's mesh reader, solver input writer and result import ran
    there whole: turns of 1 to 2.4 s on a 160 000-node study (about 3 s on a slower PC)."""
    import FreeCAD as App
    import Part

    from fission180 import simulation as sim

    plate = Part.makeBox(300, 300, 10)
    holes = []
    for i in range(12):
        for j in range(12):
            holes.append(Part.makeCylinder(4, 10, App.Vector(15 + i * 270.0 / 11, 15 + j * 270.0 / 11, 0)))
    plate = plate.cut(Part.makeCompound(holes))
    body = make_body(doc, plate, "Plate")
    study = sim.create_study(doc)
    sim.set_settings(study, {"mesh": {"size_pct": 3.0}})
    sim.add_item(
        study, "constraint", "fixed", [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 0)))]
    )
    sim.add_item(
        study,
        "load",
        "force",
        [(body, one_face(body, lambda f: near(f.CenterOfMass.x, 300)))],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0},
    )
    sim.precheck(study)  # (the pre-check runs after every command in the window, not here)
    job = sim.Job(study)
    turns = []
    end = time.time() + 900
    while job.state == "running" and time.time() < end:
        if job._thread is not None and job._thread.is_alive():
            job._thread.join(0.01)
            continue
        stage = job.stage
        t, worked = time.perf_counter(), time.thread_time()
        job.poll()
        turns.append((time.thread_time() - worked, stage, time.perf_counter() - t))
    out.append(("solved", job.state == "done", job.message))
    if job.state != "done":
        return
    nodes = job.summary["mesh"]["nodes"]
    longest = max(turns)
    limit = BIG_TURN_LIMIT
    out.append(
        (
            "%d nodes: the longest turn on the window's thread %.2f s (%s; at most %.2f s; by the clock %.2f s)"
            % (nodes, longest[0], longest[1], limit, max(t[2] for t in turns)),
            nodes > 40000 and longest[0] <= limit and max(t[2] for t in turns) <= 4 * limit,
            sorted(turns, reverse=True)[:6],
        )
    )


# the longest turn a big study may take on the window's thread (s): 0.23 s in the Claude sandbox
# (4 cores); the old code took 2.2 s there on the same 156 000 nodes. The thread's own work counts:
# with four other programs beside it on the same cores the clock said 0.85 s (2026-12-29). The clock's
# limit is four times as much, for a turn that waits instead of working.
BIG_TURN_LIMIT = 0.6


# -- running ----------------------------------------------------------------------------------
def _close(doc):
    import FreeCAD as App

    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def run_case(entry, level):
    """Rows for one case at one mesh level ("default" / "fine")."""
    import FreeCAD as App

    from fission180 import simulation as sim

    doc = App.newDocument("Bench_%s_%s" % (entry["name"], level))
    rows = []
    try:
        built = entry["build"](doc)
        study, extra = built
        if isinstance(extra, dict):
            checks = extra["checks"]
            also = extra.get("settings_also", [])
            reference = extra.get("reference")
        else:
            checks, also, reference = extra, [], None
        if level == "fine":
            for st in [study] + also:
                sim.set_settings(st, {"mesh": dict(entry["fine"])})
            if entry.get("local"):
                for item in sim.items(study, "mesh"):
                    data = sim.item_data(item)["options"]
                    sim.update_item(item, opts={"size": float(data["size"]) / 2.0})
        start = time.time()
        summary = sim.solve(study, timeout=900)
        seconds = time.time() - start
        ref_summary = None
        for name, expected, got, tol in checks:
            try:
                if isinstance(expected, str) and expected.startswith("full:"):
                    if ref_summary is None:
                        ref_summary = sim.solve(reference, timeout=900)
                    expected = ref_summary["stats"][expected[5:]]["max"]
                value = got(study, summary)
                if tol == 0.0:
                    ok = value == expected
                    error = 0.0 if ok else 100.0
                elif expected == 0:
                    error = abs(value)
                    ok = error <= tol
                else:
                    error = abs(value - expected) / abs(expected) * 100.0
                    ok = error <= tol
                rows.append(
                    {
                        "case": entry["name"],
                        "title": entry["title"],
                        "mesh": level,
                        "check": name,
                        "expected": expected,
                        "got": value,
                        "error_pct": round(error, 3),
                        "tolerance_pct": tol,
                        "nodes": summary["mesh"]["nodes"],
                        "elements": summary["mesh"]["elements"],
                        "seconds": round(seconds, 2),
                        "status": "pass" if ok else "fail",
                    }
                )
            except Exception as exc:
                rows.append(_error_row(entry, level, name, exc))
    except Exception as exc:
        rows.append(_error_row(entry, level, "solve", exc))
    finally:
        _close(doc)
    return rows


def _error_row(entry, level, name, exc):
    return {
        "case": entry["name"],
        "title": entry["title"],
        "mesh": level,
        "check": name,
        "expected": None,
        "got": None,
        "error_pct": None,
        "tolerance_pct": None,
        "nodes": None,
        "elements": None,
        "seconds": None,
        "status": "fail",
        "problem": "%s\n%s" % (exc, traceback.format_exc()),
    }


def markdown(report):
    lines = [
        "# Static Stress accuracy benchmarks",
        "",
        "FreeCAD %s, %s, CalculiX on %s thread(s). %d checks: %s"
        % (
            report["freecad"],
            report["platform"],
            OMP,
            len(report["rows"]),
            "PASS" if report["passed"] else "FAIL",
        ),
        "",
        "| Case | Mesh | Check | Hand calculation | Fission 180 | Error % | Tolerance % | Nodes | "
        "Solve (s) | Result |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in report["rows"]:
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (
                r["case"],
                r["mesh"],
                r["check"],
                _num(r["expected"]),
                _num(r["got"]),
                _num(r["error_pct"]),
                _num(r["tolerance_pct"]),
                r["nodes"] if r["nodes"] is not None else "",
                _num(r["seconds"]),
                r["status"].upper(),
            )
        )
    if report.get("engine"):
        lines += ["", "## Engine checks", "", "| Check | | Result |", "|---|---|---|"]
        for r in report["engine"]:
            lines.append("| %s | %s | %s |" % (r["case"], r["check"], r["status"].upper()))
    return "\n".join(lines) + "\n"


def _num(value):
    if value is None:
        return ""
    if isinstance(value, (int,)) and not isinstance(value, bool):
        return str(value)
    try:
        return "%.4g" % value
    except TypeError:
        return str(value)


def main():
    import FreeCAD as App

    os.environ["OMP_NUM_THREADS"] = OMP
    out_dir = os.environ.get("FISSION180_HEADLESS_OUT") or App.getUserAppDataDir()
    os.makedirs(out_dir, exist_ok=True)
    wanted = os.environ.get("FISSION180_SIM_FILTER", "")
    report = {
        "freecad": ".".join(App.Version()[:3]),
        "platform": platform.platform(),
        "rows": [],
    }
    for entry in CASES:
        if wanted and wanted not in entry["name"]:
            continue
        for level in ("default", "fine"):
            rows = run_case(entry, level)
            report["rows"] += rows
            for r in rows:
                App.Console.PrintMessage(
                    "[Fission 180] sim %s %s/%s %s: expected %s got %s (%s %%, tolerance %s %%) %s\n"
                    % (
                        r["status"].upper(),
                        r["case"],
                        r["mesh"],
                        r["check"],
                        _num(r["expected"]),
                        _num(r["got"]),
                        _num(r["error_pct"]),
                        _num(r["tolerance_pct"]),
                        (r.get("problem") or "")[:600],
                    )
                )
    report["engine"] = []
    for name, fn in ENGINE_CHECKS:
        if wanted and wanted not in name:
            continue
        doc = App.newDocument("Engine")
        doc_name = doc.Name
        found = []
        start = time.time()
        try:
            fn(doc, found)
        except Exception as exc:
            found.append(("raised", False, "%s\n%s" % (exc, traceback.format_exc())))
        finally:
            if doc_name in App.listDocuments():
                App.closeDocument(doc_name)
        for check, ok, detail in found:
            row = {
                "case": name,
                "check": check,
                "status": "pass" if ok else "fail",
                "detail": str(detail)[:600],
                "seconds": round(time.time() - start, 2),
            }
            report["engine"].append(row)
            App.Console.PrintMessage(
                "[Fission 180] sim %s engine/%s: %s %s\n"
                % (row["status"].upper(), name, check, "" if ok else row["detail"])
            )
    report["passed"] = (
        bool(report["rows"] or report["engine"])
        and all(r["status"] == "pass" for r in report["rows"])
        and all(r["status"] == "pass" for r in report["engine"])
    )
    with open(os.path.join(out_dir, "sim-benchmarks.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    with open(os.path.join(out_dir, "sim-benchmarks.md"), "w", encoding="utf-8") as handle:
        handle.write(markdown(report))
    App.Console.PrintMessage(
        "[Fission 180] sim summary: %d checks, %d failed\n"
        % (
            len(report["rows"]) + len(report["engine"]),
            len([r for r in report["rows"] + report["engine"] if r["status"] != "pass"]),
        )
    )
    return report
