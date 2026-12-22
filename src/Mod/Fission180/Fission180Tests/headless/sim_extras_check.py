# SPDX-License-Identifier: LGPL-2.1-or-later
"""Global loads, point masses, connectors and Simplify of a Static Stress study against hand
calculations. Real FreeCAD, no window; run by Fission180Tests/unit/test_sim_extras_freecad.py
(FISSION180_SIM_FILTER runs only the checks whose name contains that text). Prints "extras
check BAD <what>" for every failed number and "extras check done <n>" at the end.

line      a bar under its own acceleration: stress at the root = density x a x L, end movement
          density a L2 / (2 E), reaction = mass x a; the direction from a face, flipped
turning   a spinning ring and disc: Lame's rotating disc, a thin ring's density w2 r2; angular
          acceleration: reaction = mass x alpha x radius of the centre of mass
mass      Point Mass (Manual) = a remote force of m g at its point; Point Mass (Auto): the body
          leaves the model, its weight stays; without gravity the pre-check says it weighs nothing
rigid     a lever: a force on a block joined to a cantilever's end by a Rigid Body Connector
          bends it by F (L3 / 3 + d L2 / 2) / E I; Interpolation: the anchor moves as the face does
bolt      two sleeves clamped by a bolt: the preload is the bolt's force; a load F on top adds
          F kb / (kb + kj); past opening the bolt carries the whole load; torque = K d F
kept      undo, save and reopen, the picks' roles after an edit of the design
"""

import json
import math
import os
import tempfile
import traceback

RHO = 7.85e-9  # t/mm3 (the check's own steel)
E, NU = 210000.0, 0.3
BAD, COUNT = [], [0]


def ok(what, cond, got=""):
    COUNT[0] += 1
    if not cond:
        BAD.append(what)
        print("extras check BAD %s: %s" % (what, got))


def near(what, got, want, pct=0.5):
    print("extras check  %s: %.6g (by hand %.6g)" % (what, got, want))
    ok(what, abs(got - want) <= abs(want) * pct / 100.0 + 1e-12, "%.6g, by hand %.6g" % (got, want))


def _helpers():
    from Fission180Tests.headless import sim_benchmarks as b

    return b


def study_of(doc, bodies_, **settings):
    from fission180 import simulation as sim

    study = sim.create_study(doc, study_bodies=bodies_)
    sim.set_settings(study, settings)
    return study


def face(body, pred):
    return (body, _helpers().one_face(body, pred))


def at(axis, value):
    return lambda f: f.Surface.TypeId == "Part::GeomPlane" and abs(
        getattr(f.CenterOfMass, axis) - value
    ) < 1e-6 and abs(abs(getattr(f.normalAt(0, 0), axis)) - 1.0) < 1e-6


def props(study, body):
    _b = _helpers().material(study, body)
    return float(_b["youngs_mpa"]), float(_b["poisson"]), float(_b["density"]) * 1e-12


def values(study, key, pred):
    """The values at the nodes `pred` takes: "stress_x" and "displacement_z" are the numbers
    along that design axis."""
    from fission180 import simulation as sim

    res = sim.results(study)
    kind, axis = key.split("_")
    if kind == "stress":
        rows = getattr(sim.result_object(study), "NodeStress" + axis.upper() * 2)
    else:
        rows = [getattr(v, axis) for v in sim.result_object(study).DisplacementVectors]
    return [v for p, v in zip(res.points, rows) if p is not None and pred((p.x, p.y, p.z))]


def mean(rows):
    return _helpers().mean(rows)


def symmetric_bar(doc, L=100.0):
    """A bar along Z on three planes it slides on: pure tension, no pinching at the root."""
    import Part

    from fission180 import simulation as sim

    body = _helpers().make_body(doc, Part.makeBox(10, 10, L))
    study = study_of(doc, [body])
    sim.add_item(
        study,
        "constraint",
        "frictionless",
        [face(body, at("z", 0)), face(body, at("x", 0)), face(body, at("y", 0))],
    )
    return body, study


def check_line(doc):
    from fission180 import simulation as sim

    L, a = 100.0, 1000.0 * 9806.65
    body, study = symmetric_bar(doc, L)
    e, _nu, rho = props(study, body)
    item = sim.add_item(
        study, "load", "linear_global", [], {"magnitude": a, "vector": [0, 0, -1]}
    )
    ok("line: no error before the solve", not [t for l, t in sim.precheck(study) if l == "error"], sim.precheck(study))
    done = sim.solve(study, timeout=300)
    near("line: stress at the root = rho a L", -mean(values(study, "stress_z", lambda p: p[2] < 1e-6)), rho * a * L)
    near("line: end movement = rho a L2 / 2E", -mean(values(study, "displacement_z", lambda p: p[2] > L - 1e-6)), rho * a * L * L / 2 / e)
    near("line: reaction = mass x a", done["reactions"]["Frictionless 1"]["z"], rho * 100 * L * a, 0.01)
    # the direction from the top face (into the body: down), flipped: pulls
    sim.update_item(item, refs=[face(body, at("z", L))], opts={"direction": "normal", "flip": True})
    done = sim.solve(study, timeout=300)
    near("line: from a face, flipped", mean(values(study, "stress_z", lambda p: p[2] < 1e-6)), rho * a * L)
    # gravity on top: they add up
    sim.set_settings(study, {"gravity": {"on": True, "g": a, "direction": [1.0, 0.0, 0.0]}})
    done = sim.solve(study, timeout=300)
    r = done["reactions"]["Frictionless 1"]
    near("line: with gravity along X, X", -r["x"], rho * 100 * L * a, 0.01)
    near("line: with gravity along X, Z", -r["z"], rho * 100 * L * a, 0.01)


def check_turning(doc):
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim

    def quarter(a, b, h, label):
        ring = Part.makeCylinder(b, h, App.Vector(), App.Vector(0, 0, 1), 90)
        if a:
            ring = ring.cut(Part.makeCylinder(a, h))
        body = _helpers().make_body(doc, ring, label)
        study = study_of(doc, [body], mesh={"size_pct": 3.0})
        sim.add_item(
            study,
            "constraint",
            "frictionless",
            [face(body, at("x", 0)), face(body, at("y", 0)), face(body, at("z", 0))],
        )
        return body, study

    w = 1000.0
    a, b = 95.0, 100.0
    body, study = quarter(a, b, 5.0, "Ring")
    e, nu, rho = props(study, body)
    sim.add_item(study, "load", "angular_global", [], {"velocity": w})
    done = sim.solve(study, timeout=300)
    hoop = lambda r: (3 + nu) / 8 * rho * w * w * (  # noqa: E731
        a * a + b * b + a * a * b * b / r**2 - (1 + 3 * nu) / (3 + nu) * r * r
    )
    # (on the x = 0 plane the hoop stress is XX)
    on = lambda r: (lambda p: abs(p[0]) < 1e-6 and abs(p[1] - r) < 1e-3)  # noqa: E731
    near("turning: ring, hoop stress inside", mean(values(study, "stress_x", on(a))), hoop(a), 1.0)
    near("turning: ring, hoop stress outside", mean(values(study, "stress_x", on(b))), hoop(b), 1.0)
    middle = mean(values(study, "stress_x", lambda p: abs(p[0]) < 1e-6))
    near("turning: thin ring = rho w2 r2", middle, rho * w * w * 97.5**2, 1.0)
    # the pull of a quarter ring: rho w2 h (b3 - a3) / 3 on each cut
    near("turning: pull on the cuts", math.hypot(done["reactions"]["Frictionless 1"]["x"], done["reactions"]["Frictionless 1"]["y"]) / math.sqrt(2), rho * w * w * 5.0 * (b**3 - a**3) / 3, 0.1)
    body, study = quarter(0, 50.0, 5.0, "Disc")
    sim.add_item(study, "load", "angular_global", [], {"velocity": w})
    sim.solve(study, timeout=300)
    centre = mean(values(study, "stress_x", lambda p: math.hypot(p[0], p[1]) < 3.0))
    near("turning: disc, stress at the middle", centre, (3 + nu) / 8 * rho * w * w * 2500.0, 1.0)
    # speeding up: an arm on an axis at its end is left behind
    arm = _helpers().make_body(doc, Part.makeBox(100, 10, 10, App.Vector(0, -5, 0)), "Arm")
    study = study_of(doc, [arm])
    sim.add_item(study, "constraint", "fixed", [face(arm, at("x", 0))])
    sim.add_item(study, "load", "angular_global", [], {"velocity": 0.0, "acceleration": 1e5})
    done = sim.solve(study, timeout=300)
    near("turning: speeding up, reaction = m alpha r", done["reactions"]["Fixed 1"]["y"], rho * 1e4 * 1e5 * 50.0, 0.01)
    ok("turning: nothing along the arm", abs(done["reactions"]["Fixed 1"]["x"]) < 1e-3, done["reactions"])


def check_mass(doc):
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim

    g = 9806.65
    beam = _helpers().make_body(doc, Part.makeBox(100, 10, 10), "Beam")
    block = _helpers().make_body(doc, Part.makeBox(20, 10, 30, App.Vector(80, 0, 10)), "Motor")
    top = face(beam, at("z", 10))
    study = study_of(doc, [beam])
    _e, _nu, rho = props(study, beam)
    fixed = sim.add_item(study, "constraint", "fixed", [face(beam, at("x", 0))])
    mass = sim.add_item(study, "load", "point_mass", [top], {"mass": 2.0, "point": [50, 5, 60]})
    warned = [t for l, t in sim.precheck(study) if "weighs nothing" in t]
    ok("mass: without gravity it says it weighs nothing", len(warned) == 1, sim.precheck(study))
    sim.set_settings(study, {"gravity": {"on": True, "g": g, "direction": [0.6, 0.0, -0.8]}})
    done = sim.solve(study, timeout=300)
    weight = (2e-3 + rho * 1e4) * g
    near("mass: weight on the support, Z", done["reactions"][fixed.Label]["z"], weight * 0.8, 0.01)
    tip = lambda: mean(values(study, "displacement_z", lambda p: p[0] > 99.99))  # noqa: E731
    with_mass = tip()
    sim.delete_item(mass)
    sim.add_item(
        study,
        "load",
        "remote_force",
        [top],
        {"direction": "vector", "vector": [0.6, 0, -0.8], "magnitude": 2e-3 * g, "point": [50, 5, 60]},
    )
    sim.solve(study, timeout=300)
    near("mass: bends as a remote force m g at its point", with_mass, tip(), 0.001)
    # the motor replaced by its mass
    study = study_of(doc, [beam, block], gravity={"on": True, "g": g, "direction": [0.0, 0.0, -1.0]})
    sim.add_item(study, "constraint", "fixed", [face(beam, at("x", 0))])
    whole = sim.solve(study, timeout=300)
    near("mass: the two bodies weigh", whole["reactions"]["Fixed 2"]["z"], rho * 1.6e4 * g, 0.01)
    auto = sim.add_item(
        study, "load", "point_mass_auto", [(block, ""), top], {}, roles=["body", "to"]
    )
    ok("mass: the motor leaves the study", [b.Name for b in sim.study_bodies(study)] == [beam.Name])
    ok("mass: no error", not [t for l, t in sim.precheck(study) if l == "error"], sim.precheck(study))
    done = sim.solve(study, timeout=300)
    ok("mass: only the beam has results", list(done["bodies"]) == ["Beam"], list(done["bodies"]))
    near("mass: the weight stays", done["reactions"]["Fixed 2"]["z"], rho * 1.6e4 * g, 0.01)
    from fission180 import simulation_extras as extras

    kg, centre = extras.point_mass(study, auto)
    near("mass: kg of the motor", kg, rho * 6000 * 1000, 0.001)
    ok("mass: at its centre", max(abs(p - q) for p, q in zip(centre, (90, 5, 25))) < 1e-6, centre)
    auto.Suppressed = True
    ok("mass: suppressed, the motor is back", len(sim.study_bodies(study)) == 2)


def check_rigid(doc):
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim

    beam = _helpers().make_body(doc, Part.makeBox(200, 10, 10), "Beam")
    block = _helpers().make_body(doc, Part.makeBox(20, 10, 10, App.Vector(240, 0, 0)), "Block")
    study = study_of(doc, [beam, block], mesh={"size_pct": 3.0})
    e, _nu, _rho = props(study, beam)
    sim.add_item(study, "constraint", "fixed", [face(beam, at("x", 0))])
    F = 10.0
    down = {"direction": "vector", "vector": [0, 0, -1], "magnitude": F}
    sim.add_item(study, "load", "force", [face(block, at("x", 260))], down)
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("rigid: the loose block is an error", any("Block" in t for t in errors), errors)
    joint = sim.add_item(
        study,
        "constraint",
        "rigid_connector",
        [face(beam, at("x", 200)), face(block, at("x", 240)), (block, "Vertex1")],
        {},
        roles=["to", "to", "anchor"],
    )
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("rigid: joined, no error", not errors, errors)
    done = sim.solve(study, timeout=300)
    inertia, L, d = 10.0 * 10**3 / 12, 200.0, 60.0
    tip = -mean(values(study, "displacement_z", lambda p: abs(p[0] - 200) < 1e-6))
    near("rigid: lever, tip = F (L3/3 + d L2/2) / EI", tip, F * (L**3 / 3 + d * L * L / 2) / (e * inertia), 1.0)
    near("rigid: reaction", done["reactions"]["Fixed 1"]["z"], F, 0.01)
    # on a corner held by a constraint: the reaction is the whole load
    sim.delete_item(joint)
    beam2 = _helpers().make_body(doc, Part.makeBox(50, 10, 10, App.Vector(0, 50, 0)), "Post")
    study = study_of(doc, [beam2])
    corner = (beam2, _helpers().vertex_at(beam2, (0, 50, 0)))
    ends = [face(beam2, at("x", 0)), face(beam2, at("x", 50))]
    sim.add_item(study, "constraint", "fixed", [corner])
    sim.add_item(study, "constraint", "rigid_connector", [corner, ends[0]], {}, roles=["anchor", "to"])
    sim.add_item(study, "constraint", "fixed", [ends[1]], {"x": False, "y": True, "z": True})
    sim.add_item(study, "load", "force", [ends[1]], {"direction": "vector", "vector": [1, 0, 0], "magnitude": 500.0})
    done = sim.solve(study, timeout=300)
    near("rigid: a held corner carries the load", -done["reactions"]["Fixed 2"]["x"], 500.0, 0.1)
    # interpolation: a corner follows the average of a face
    a = _helpers().make_body(doc, Part.makeBox(100, 10, 10, App.Vector(0, 100, 0)), "A")
    b = _helpers().make_body(doc, Part.makeBox(100, 10, 10, App.Vector(120, 100, 0)), "B")
    study = study_of(doc, [a, b])
    corner = (b, _helpers().vertex_at(b, (120, 100, 0)))
    sim.add_item(study, "constraint", "fixed", [face(a, at("x", 0)), face(b, at("x", 220))])
    sim.add_item(study, "load", "force", [face(a, at("x", 100))], dict(down, magnitude=100.0))
    sim.add_item(
        study, "constraint", "rigid_connector", [corner, face(a, at("x", 100))],
        {"subtype": "interpolation"}, roles=["anchor", "to"],
    )
    done = sim.solve(study, timeout=300)
    on_face = lambda p: abs(p[0] - 100) < 1e-6  # noqa: E731
    res = sim.results(study)
    rows = [
        (p, v)
        for p, v in zip(res.points, sim.result_object(study).DisplacementVectors)
        if p is not None and on_face((p.x, p.y, p.z))
    ]

    def slope(xs, ys):
        mx, my = mean(xs), mean(ys)
        return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)

    # the face as a whole: its middle's movement and its two turns, carried to the corner
    turn_y = slope([p.z for p, _v in rows], [v.x for _p, v in rows])
    turn_x = slope([p.y for p, _v in rows], [v.z for _p, v in rows])
    want = mean([v.z for _p, v in rows]) + turn_x * (100 - 105) - turn_y * (120 - 100)
    corner_z = mean(values(study, "displacement_z", lambda p: math.dist(p, (120, 100, 0)) < 1e-6))
    near("rigid: interpolation, the corner moves as the face does", corner_z, want, 1.0)
    near("rigid: interpolation, the reaction", done["reactions"]["Fixed 4"]["z"], 100.0, 0.01)


def check_bolt(doc):
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim

    def sleeve(z, label):
        ring = Part.makeCylinder(10, 50, App.Vector(0, 0, z)).cut(
            Part.makeCylinder(5, 50, App.Vector(0, 0, z))
        )
        return _helpers().make_body(doc, ring, label)

    def rim(body, z):
        for i, edge in enumerate(body.Shape.Edges, 1):
            curve = edge.Curve
            if hasattr(curve, "Radius") and abs(curve.Radius - 5) < 1e-6 and abs(curve.Center.z - z) < 1e-6:
                return (body, "Edge%d" % i)
        raise AssertionError("no rim")

    low, high = sleeve(0, "Low"), sleeve(50, "High")
    study = study_of(doc, [low, high], mesh={"size_pct": 4.0}, contacts="separation")
    e, _nu, _rho = props(study, low)
    sim.add_item(study, "constraint", "frictionless", [face(low, at("z", 0))])
    # (held sideways by a corner-sized amount: the sleeves' outer faces against turning)
    round_ = [(b, _helpers().one_face(b, lambda f: hasattr(f.Surface, "Radius") and f.Surface.Radius > 9)) for b in (low, high)]
    sim.add_item(study, "constraint", "pin", round_, {"radial": False, "axial": False, "tangential": True})
    P, F = 5000.0, 2000.0
    bolt = sim.add_item(
        study,
        "constraint",
        "bolt_connector",
        [rim(high, 100), rim(low, 0)],
        {"preload": "axial", "force": P, "head_diameter": 20.0},
        roles=["head", "nut"],
    )
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("bolt: no error", not errors, errors)
    done = sim.solve(study, timeout=600)
    near("bolt: tightened, its force is the preload", done["bolts"][bolt.Label]["axial"], P, 0.1)
    press = -mean(values(study, "stress_z", lambda p: 20 < p[2] < 30))
    joint_area = math.pi * (100 - 25)
    near("bolt: the sleeves are pressed by P / A", press, P / joint_area, 2.0)
    ok("bolt: no reaction from the preload alone", abs(done["reactions"]["Frictionless 1"]["z"]) < 0.01 * P, done["reactions"])
    load = sim.add_item(
        study, "load", "force", [face(high, at("z", 100))],
        {"direction": "vector", "vector": [0, 0, 1], "magnitude": F},
    )
    done = sim.solve(study, timeout=600)
    kb, kj = 210000.0 * math.pi * 25 / 100, e * joint_area / 100
    row = done["bolts"][bolt.Label]
    near("bolt: loaded, T = P + F kb / (kb + kj)", row["axial"], P + F * kb / (kb + kj), 1.0)
    near("bolt: its stress", row["stress"], row["axial"] / (math.pi * 25), 3.0)
    near("bolt: the reaction is the load", -done["reactions"]["Frictionless 1"]["z"], F, 1.0)
    sim.update_item(load, opts={"magnitude": 20000.0})
    done = sim.solve(study, timeout=600)
    near("bolt: past opening it carries the whole load", done["bolts"][bolt.Label]["axial"], 20000.0, 0.5)
    # glued instead (a linear solve: the preload and the load apart, added up)
    sim.set_settings(study, {"contacts": "bonded"})
    sim.update_item(load, opts={"magnitude": F})
    sim.update_item(bolt, opts={"preload": "torque", "torque": 10000.0, "friction": 0.2})
    done = sim.solve(study, timeout=600)
    near("bolt: tightening torque, F = T / (K d)", done["bolts"][bolt.Label]["preload"], 5000.0, 0.001)
    near("bolt: bonded, T = P + F kb / (kb + kj)", done["bolts"][bolt.Label]["axial"], P + F * kb / (kb + kj), 1.0)
    near("bolt: bonded, the reaction is the load", -done["reactions"]["Frictionless 1"]["z"], F, 1.0)
    # apart, no preload: the bolt alone joins them
    low, high = sleeve(200, "Low2"), sleeve(260, "High2")
    study = study_of(doc, [low, high], mesh={"size_pct": 4.0})
    sim.add_item(study, "constraint", "fixed", [face(low, at("z", 200))])
    bolt = sim.add_item(
        study, "constraint", "bolt_connector", [rim(high, 310), rim(low, 200)],
        {"head_diameter": 20.0}, roles=["head", "nut"],
    )
    H = 100.0
    side = {"direction": "vector", "vector": [1, 0, 0], "magnitude": H}
    sim.add_item(study, "load", "force", [face(high, at("z", 310))], side)
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("bolt: apart, no error", not errors, errors)
    done = sim.solve(study, timeout=600)
    inertia, length = math.pi * 10**4 / 64, 110.0
    phi = 12 * 210000.0 * inertia / (0.9 * 210000.0 / 2.6 * math.pi * 25 * length**2)
    want = H * length**3 / (3 * 210000.0 * inertia) * (1 + phi / 4)
    near("bolt: apart, bends as a round cantilever", mean(values(study, "displacement_x", lambda p: p[2] > 309.99)), want, 1.0)
    row = done["bolts"][bolt.Label]
    near("bolt: apart, shear", row["shear"], H, 0.1)
    near("bolt: apart, bending moment", row["moment"], H * length, 0.5)
    near("bolt: apart, reaction", -done["reactions"]["Fixed 1"]["x"], H, 0.1)


def check_kept(doc):
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim
    from fission180 import simulation_extras as extras

    plate = Part.makeBox(60, 40, 10).cut(Part.makeCylinder(5, 10, App.Vector(30, 20, 0)))
    a = _helpers().make_body(doc, plate, "PlateA")
    study = study_of(doc, [a])
    rims = [
        (a, "Edge%d" % i)
        for i, e in enumerate(a.Shape.Edges, 1)
        if hasattr(e.Curve, "Radius")
    ]
    bolt = sim.add_item(study, "constraint", "bolt_connector", rims, {"diameter": 9.0}, roles=["nut", "head"])
    frame = extras.bolt_frame(bolt)
    ok("kept: length", abs(frame["length"] - 10) < 1e-6, frame)
    ok("kept: nut and head told apart", [n for _o, n in extras.picks_of(bolt, "nut")] == [rims[0][1]])
    doc.UndoMode = 1
    doc.openTransaction("load")
    sim.add_item(study, "load", "angular_global", [], {"velocity": 5.0})
    doc.commitTransaction()
    count = len(sim.items(study))
    doc.undo()
    ok("kept: one undo takes the load back", len(sim.items(study)) == count - 1)
    doc.redo()
    ok("kept: redo", len(sim.items(study)) == count)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_extras_"), "kept.FCStd")
    doc.saveAs(path)
    names = (study.Name, bolt.Name)
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    study, bolt = again.getObject(names[0]), again.getObject(names[1])
    ok("kept: reopened, the bolt's picks", extras.roles_of(bolt) == ["nut", "head"], extras.roles_of(bolt))
    ok("kept: reopened, its diameter", extras.bolt_frame(bolt)["diameter"] == 9.0)
    clone = sim.clone_study(study)
    copies = [i for i in sim.items(clone, "constraint")]
    ok("kept: Clone Study keeps the roles", extras.roles_of(copies[0]) == ["nut", "head"])
    return again


def check_ai(doc):
    """The same through the AI's tools: two plates 10 mm thick, a hole of 10 mm, a bolt
    tightened to 5000 N; a rotor's load; a mass; refusals in words."""
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim
    from fission180.ai import headless

    def plate(z, label):
        box = Part.makeBox(40, 40, 10, App.Vector(-20, -20, z))
        return _helpers().make_body(doc, box.cut(Part.makeCylinder(5, 10, App.Vector(0, 0, z))), label)

    plate(0, "Low")
    plate(10, "High")
    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        return answer["text"], bool(answer["is_error"])

    def done(what, tool, **args):
        text, error = call(tool, **args)
        ok("ai: " + what, not error, text)
        return text

    def rim(of, z):
        return {"edge": {"radius": 5, "at": {"axis": "z", "value": z}}, "of": of}

    done("a study", "create_study")
    sim.set_settings(sim.studies(doc)[0], {"contacts": "separation"})
    done("held", "add_constraint", kind="fixed", on=[{"face": {"normal": [0, 0, -1], "count": 1}, "of": "Low"}])
    text = done(
        "a bolt", "add_constraint", kind="bolt_connector",
        on=[dict(rim("High", 20), **{"as": "head"}), dict(rim("Low", 0), **{"as": "nut"})],
        options={"preload": "axial", "force": 5000},
    )
    ok("ai: the bolt is named", "Bolt Connector 1" in text, text)
    done("a rotor", "add_load", kind="angular_global", options={"velocity": 100}, vector=[0, 0, 1], point=[0, 0, 0])
    done("a push on everything", "add_load", kind="linear_global", magnitude=9806.65, vector=[0, 0, -1])
    top = {"face": {"normal": [0, 0, 1], "count": 1}, "of": "High"}
    done("a mass", "add_load", kind="point_mass", options={"mass": 2.0}, point=[0, 0, 50], on=[top])
    text, error = call("add_load", kind="force", on=[top])
    ok("ai: a force without a size refused", error and "magnitude" in text, text)
    text, error = call("add_constraint", kind="bolt_connector", on=[rim("Low", 0)])
    ok("ai: a pick without its part refused", error and "head" in text, text)
    text, error = call("add_load", kind="angular_global", options={"speed": 3})
    ok("ai: an unknown option refused", error and "velocity" in text, text)
    done("solved", "solve_study")
    text = done("results", "study_results")
    found = json.loads(text[text.index("{"):]).get("bolts") or {}
    near("ai: the bolt's force", (found.get("Bolt Connector 1") or {}).get("axial", 0.0), 5000.0, 1.0)
    mass = 2 * (40 * 40 * 10 - math.pi * 25 * 10) * 7.9e-6  # (2 % for the steel chosen)
    study = sim.studies(doc)[0]
    pull = sim.summary(study)["reactions"]["Fixed 1"]["z"]
    near("ai: the reaction is the weight of both", pull, (mass + 2.0) * 9.80665, 2.0)


def check_simplify(doc):
    """SIMPLIFY: the study's bodies lose a hole, a blind hole and a round; the design keeps
    them. The bar then bends as the plain bar does."""
    import Part

    import FreeCAD as App
    from fission180 import simulation as sim
    from fission180 import simulation_simplify as simp

    def stepped(label, at=(0, 0, 0)):
        body = doc.addObject("PartDesign::Body", label)
        body.Label = label
        body.Placement.Base = App.Vector(*at)
        box = body.newObject("PartDesign::AdditiveBox", label + "Box")
        box.Length, box.Width, box.Height = 100, 20, 10
        body.Tip = box
        for name, x, depth in (("Through", 50, 10), ("Blind", 30, 6)):
            hole = body.newObject("PartDesign::SubtractiveCylinder", label + name)
            hole.Radius, hole.Height = 2, depth
            hole.Placement.Base = App.Vector(x, 10, 10 - depth)
            body.Tip = hole
        doc.recompute()
        edge = next(
            "Edge%d" % i
            for i, e in enumerate(body.Tip.Shape.Edges, 1)
            if abs(e.CenterOfMass.x) < 1e-6 and abs(e.CenterOfMass.z - 10) < 1e-6
        )
        last = body.Tip  # (newObject makes the new step the tip)
        rounds = body.newObject("PartDesign::Fillet", label + "Round")
        rounds.Base = (last, [edge])
        rounds.Radius = 1.5
        body.Tip = rounds
        doc.recompute()
        return body

    bar = stepped("Bar")
    plain = _helpers().make_body(doc, Part.makeBox(100, 20, 10, App.Vector(0, 60, 0)), "Plain")
    whole = bar.Shape.Volume
    ok("simplify: the bar has its holes and its round", len(bar.Shape.Faces) == 10, len(bar.Shape.Faces))

    def held(body):
        study = study_of(doc, [body], mesh={"size_pct": 4.0})
        sim.add_item(study, "constraint", "fixed", [face(body, at("x", 0))])
        # (on the top face, where the holes are)
        top = {"direction": "vector", "vector": [0, 0, -1], "magnitude": 200.0}
        sim.add_item(study, "load", "force", [face(body, at("z", 10))], top)
        return study

    study = held(bar)
    before = sim.signature(study)
    steps = simp.steps_of(bar)
    ok("simplify: its steps", [s.Name for s in steps] == ["BarThrough", "BarBlind", "BarRound"], steps)
    ok("simplify: a hole's faces", len(simp.step_faces(steps[1], bar)) == 2, simp.step_faces(steps[1], bar))
    doc.UndoMode = 1
    doc.openTransaction("Simplify")
    item = simp.set_picks(study, [(s, "") for s in steps])
    doc.commitTransaction()
    shape = simp.shape_of(study, bar)
    near("simplify: the study's bar is the plain bar", shape.Volume, 100 * 20 * 10.0, 1e-6)
    ok("simplify: with a plain bar's faces", len(shape.Faces) == 6, len(shape.Faces))
    ok("simplify: the design keeps them", bar.Shape.Volume == whole)
    ok("simplify: the results would be out of date", sim.signature(study) != before)
    ok("simplify: not among the loads", item not in sim.items(study))
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("simplify: no error", not errors, errors)
    got = sim.solve(study, timeout=600)
    want = sim.solve(held(plain), timeout=600)
    near(
        "simplify: it bends as the plain bar",
        got["stats"]["displacement"]["max"], want["stats"]["displacement"]["max"], 0.2,
    )
    near("simplify: the whole force acts on the grown face", got["reactions"]["Fixed 1"]["z"], 200.0, 0.01)
    # what the loads give is reckoned on the bar without its holes too, as it is solved
    from fission180 import simulation_balance

    press = sim.add_item(study, "load", "pressure", [face(bar, at("z", 10))], {"magnitude": 1.0})
    sim.set_settings(study, {"gravity": {"on": True}})
    asked = {r["kind"]: r["force"][2] for r in simulation_balance.meant(study)}
    near("simplify: 1 MPa on the whole top", asked["pressure"], -2000.0, 0.01)
    weight = 20000.0 * props(study, bar)[2] * 9806.65
    near("simplify: the plain bar's weight", asked["gravity"], -weight, 0.01)
    sim.solve(study, timeout=600)
    sim.set_settings(study, {"gravity": {"on": False}})
    sim.delete_item(press)
    ok("simplify: said in words", simp.describe(study).startswith("Without "), simp.describe(study))
    doc.undo()
    ok("simplify: one undo and it is the design again", simp.item_of(study) is None and simp.shape_of(study, bar).Volume == whole)
    ok("simplify: the same fingerprint as before", sim.signature(study) == before)
    doc.redo()
    ok("simplify: redo", simp.item_of(study) is not None)
    # a design change flows through
    doc.getObject("BarBox").Length = 120
    doc.recompute()
    near("simplify: a longer bar, still without them", simp.shape_of(study, bar).Volume, 120 * 20 * 10.0, 1e-6)
    # small round features found by size
    found = simp.find_small(bar, 4.0)
    ok("simplify: found by size: both holes, the blind one's floor, the round", len(found) == 4, found)
    ok("simplify: nothing smaller than 1 mm", simp.find_small(bar, 1.0) == [])
    ok("simplify: the holes only below the round's 3 mm", len(simp.find_small(bar, 3.0)) == 1)
    # refusals in words
    wall = next(n for n in found if "Cylinder" in bar.Shape.getElement(n).Surface.TypeId and bar.Shape.getElement(n).Area > 100)
    load = sim.add_item(study, "load", "bearing", [(bar, wall)], {"magnitude": 10.0})
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("simplify: a load on a hole taken off is refused", any(load.Label in t and "Simplify" in t for t in errors), errors)
    sim.delete_item(load)
    simp.set_picks(study, [(bar, n) for n in found[:0]] + [face(bar, at("x", 120))])
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("simplify: an end face cannot go", any("cannot take" in t for t in errors), errors)
    sim.update_item(simp.item_of(study), suppressed=True)
    ok("simplify: suppressed, the design as it is", simp.shape_of(study, bar).Volume == bar.Shape.Volume)
    ok("simplify: emptied, it goes", simp.set_picks(study, []) is None and simp.item_of(study) is None)
    # the AI's way
    from fission180.ai import headless

    host = headless.HeadlessHost()
    args = {"study": study.Label, "simplify": [{"step": "BarBlind"}, {"face": {"radius": 1.5}, "of": "Bar"}]}
    answer = headless.call("study_settings", args, host)
    ok("simplify: the AI's study_settings", not answer["is_error"] and "BarBlind, 1 face" in answer["text"], answer["text"])
    ok("simplify: two of them gone", len(simp.shape_of(study, bar).Faces) == 7, len(simp.shape_of(study, bar).Faces))
    args["simplify"] = [{"face": {"normal": [1, 0, 0]}, "of": "Bar"}]
    answer = headless.call("study_settings", args, host)
    ok("simplify: refused to the AI in words", answer["is_error"] and "cannot take" in answer["text"], answer["text"])
    args["simplify"] = []
    answer = headless.call("study_settings", args, host)
    ok("simplify: emptied by the AI", not answer["is_error"] and simp.item_of(study) is None, answer["text"])
    # two bodies face to face, a hole through both, in a moved place
    under = stepped("Under", (0, 200, 0))
    over = stepped("Over", (0, 200, 10))
    pair = study_of(doc, [under, over], mesh={"size_pct": 5.0})
    simp.set_picks(pair, [(s, "") for b in (under, over) for s in simp.steps_of(b)])
    model, owners = sim.build_model(pair)
    near("simplify: two bodies glued", model.Volume, 2 * 20000.0, 1e-6)
    ok("simplify: and touching", len(sim._contact_data(pair)[0]) == 1)
    clone = sim.clone_study(pair)
    ok("simplify: Clone Study keeps it", len(simp.picks(simp.item_of(clone))[0]) == 6)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_extras_"), "simplify.FCStd")
    names = pair.Name, under.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    pair, under = again.getObject(names[0]), again.getObject(names[1])
    near("simplify: reopened", simp.shape_of(pair, under).Volume, 20000.0, 1e-6)
    sim.delete_study(pair)
    ok("simplify: gone with its study", len([o for o in again.Objects if sim.is_item(o)]) == 1 + 4)
    return again


def check_primitives(doc):
    """SIMPLIFY > Replace with Primitives: a ribbed bar as a box bends as the box by hand; a
    bolt and its nut as one cylinder; a load on a place the primitive does not have is
    refused; the design's edits, undo, saving."""
    import FreeCAD as App
    import Part
    from fission180 import simulation as sim
    from fission180 import simulation_simplify as simp

    V = App.Vector
    ribbed = Part.makeBox(100, 20, 4).fuse(Part.makeBox(100, 4, 10, V(0, 8, 0)))
    ribbed = ribbed.fuse(Part.makeBox(2, 20, 10)).fuse(Part.makeBox(2, 20, 10, V(98, 0, 0)))
    bar = _helpers().make_body(doc, ribbed.removeSplitter(), "Bar")
    study = study_of(doc, [bar], mesh={"size_pct": 4.0})
    sim.add_item(study, "constraint", "fixed", [face(bar, at("x", 0))])
    down = {"direction": "vector", "vector": [0, 0, -1], "magnitude": 200.0}
    sim.add_item(study, "load", "force", [face(bar, at("x", 100))], down)
    before = sim.signature(study)
    doc.UndoMode = 1
    doc.openTransaction("Replace with Primitives")
    simp.set_picks(study, [], [{"bodies": [bar.Name], "shape": "box"}])
    doc.commitTransaction()
    box = simp.shape_of(study, bar)
    near("primitives: the box round the bar", box.Volume, 100 * 20 * 10.0, 1e-4)
    ok("primitives: a box", len(box.Faces) == 6, len(box.Faces))
    ok("primitives: out of date", sim.signature(study) != before)
    ok("primitives: said in words", simp.describe(study) == "Bar as a box", simp.describe(study))
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("primitives: no error", not errors, errors)
    got = sim.solve(study, timeout=600)
    # by hand: F L^3 / (3 E I) with I = 20 x 10^3 / 12, and the shear's 1.2 F L / (G A)
    e, nu, _rho = props(study, bar)
    bend = 200.0 * 100.0**3 / (3.0 * e * 20.0 * 10.0**3 / 12.0)
    bend += 1.2 * 200.0 * 100.0 / (e / 2.0 / (1.0 + nu) * 200.0)
    near("primitives: it bends as a box does", got["stats"]["displacement"]["max"], bend, 1.5)
    doc.undo()
    ok(
        "primitives: one undo",
        simp.item_of(study) is None and sim.signature(study) == before,
        simp.describe(study),
    )
    doc.redo()
    # a typed size stays, the others follow the bodies
    simp.set_picks(study, [], [{"bodies": [bar.Name], "shape": "box", "size": [None, 30.0]}])
    near("primitives: 30 wide", simp.shape_of(study, bar).Volume, 100 * 30 * 10.0, 1e-4)
    # a load on a face the box does not have
    rib = face(bar, lambda f: abs(f.CenterOfMass.z - 4) < 1e-6 and f.CenterOfMass.y < 8)
    load = sim.add_item(study, "load", "force", [rib], down)
    errors = [t for l, t in sim.precheck(study) if l == "error"]
    ok("primitives: refused with why", any("which is a box" in t for t in errors), errors)
    sim.delete_item(load)

    # -- a bolt and its nut, standing at 30 degrees ------------------------------------------
    turn = App.Rotation(V(0, 1, 0), 30)
    away = App.Placement(V(200, 0, 0), turn)
    shank = Part.makeCylinder(4, 40).fuse(Part.makeCylinder(6.5, 5.5, V(0, 0, -5.5)))
    nut = Part.makeCylinder(7.5, 6.0, V(0, 0, 30)).cut(Part.makeCylinder(4, 6, V(0, 0, 30)))
    bolt = _helpers().make_body(doc, shank.removeSplitter(), "Bolt")
    ring = _helpers().make_body(doc, nut, "Nut")
    bolt.Placement = ring.Placement = away
    doc.recompute()
    pair = study_of(doc, [bolt, ring])
    row = {"bodies": [bolt.Name, ring.Name], "shape": "cylinder"}
    simp.set_picks(pair, [], [row])
    ok(
        "primitives: one body stands for both",
        [b.Name for b in sim.study_bodies(pair)] == [bolt.Name]
        and len(sim.chosen_bodies(pair)) == 2,
        [b.Label for b in sim.study_bodies(pair)],
    )
    import math

    made = simp.shape_of(pair, bolt)
    near("primitives: 15 across and 45.5 high", made.Volume, math.pi * 7.5**2 * 45.5, 0.05)
    lean = next(f for f in made.Faces if "Cylinder" in f.Surface.TypeId).Surface.Axis
    ok("primitives: it leans as the bolt", abs(abs(lean.dot(turn.multVec(V(0, 0, 1)))) - 1) < 1e-6, lean)
    ok("primitives: words", simp.describe(pair) == "Bolt and 1 more as a cylinder", simp.describe(pair))
    simp.set_picks(pair, [], [dict(row, shape="sphere")])
    ball = simp.shape_of(pair, bolt)
    radius = (3.0 * ball.Volume / 4.0 / math.pi) ** (1.0 / 3.0)
    middle = ball.Solids[0].CenterOfMass
    for body in (bolt, ring):
        far = max((v.Point - middle).Length for v in body.Shape.Vertexes)
        ok("primitives: the ball holds the %s" % body.Label, far <= radius + 1e-3, (far, radius))
    # the nut changes: the pair's fingerprint too, though it is not in the study itself
    simp.set_picks(pair, [], [row])
    mark, key = sim.signature(pair), simp.key(pair)
    ring.Placement = App.Placement(away.multVec(V(0, 0, 4)), turn)
    doc.recompute()
    ok("primitives: a moved nut counts", sim.signature(pair) != mark and simp.key(pair) != key)
    near("primitives: as long as before", simp.shape_of(pair, bolt).Volume, math.pi * 7.5**2 * 45.5, 0.05)

    # -- the AI's way ------------------------------------------------------------------------
    from fission180.ai import headless

    host = headless.HeadlessHost()
    rows = [{"bodies": ["Bolt", "Nut"], "shape": "cylinder", "size": [20]}]
    args = {"study": pair.Label, "replace_with_primitives": rows}
    answer = headless.call("study_settings", args, host)
    said = answer["text"]
    ok("primitives: the AI's", not answer["is_error"] and "as a cylinder" in said, said)
    near("primitives: 20 across", simp.shape_of(pair, bolt).Volume, math.pi * 100 * 45.5, 0.05)
    args["replace_with_primitives"] = rows + [{"bodies": ["Nut"], "shape": "box"}]
    answer = headless.call("study_settings", args, host)
    ok("primitives: twice is refused", answer["is_error"] and "Nut is in two" in answer["text"])
    ok("primitives: and changed nothing", len(simp.replacements(pair)) == 1)

    # -- saved, opened -----------------------------------------------------------------------
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_prim_"), "p.FCStd")
    label = pair.Label
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    again = next(st for st in sim.studies(doc) if st.Label == label)
    ok("primitives: saved and opened", simp.describe(again) == "Bolt and 1 more as a cylinder")
    # the bolt deleted: the nut's own cylinder is left; both: nothing
    doc.removeObject(doc.getObjectsByLabel("Nut")[0].Name)
    ok("primitives: without the nut", simp.describe(again) == "Bolt as a cylinder", simp.describe(again))
    ok("primitives: taken out again", simp.set_picks(again, [], []) is None and simp.item_of(again) is None)
    return doc


CHECKS = {
    "simplify": check_simplify,
    "primitives": check_primitives,
    "ai": check_ai,
    "line": check_line,
    "turning": check_turning,
    "mass": check_mass,
    "rigid": check_rigid,
    "bolt": check_bolt,
    "kept": check_kept,
}


def watch_the_balance():
    """Every solve of these checks: what the loads give (worked out from the design,
    simulation_balance) is what the constraints take, in force and in moment."""
    from fission180 import simulation as sim

    plain = sim.solve

    def solve(study, *args, **kwargs):
        done = plain(study, *args, **kwargs)
        found = (done or {}).get("balance")
        ok("the loads and the reactions match", bool(found and found["ok"]), found)
        return done

    sim.solve = solve


def main():
    watch_the_balance()
    import FreeCAD as App

    os.environ.setdefault("OMP_NUM_THREADS", "1")
    wanted = os.environ.get("FISSION180_SIM_FILTER", "")
    for name, check in CHECKS.items():
        if wanted and wanted not in name:
            continue
        doc = App.newDocument("extras_" + name)
        try:
            doc = check(doc) or doc
        except Exception:
            BAD.append(name)
            print("extras check BAD %s stopped: %s" % (name, traceback.format_exc()))
        try:
            App.closeDocument(doc.Name)
        except Exception:
            pass
    print("extras check done %d, %d bad" % (COUNT[0], len(BAD)))
