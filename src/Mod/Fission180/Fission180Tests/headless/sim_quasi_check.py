# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation against formulas a hand can follow: a block pushed along a floor
(friction), a snap hook, a ring pressed on a shaft. The formulas and where they come from:
docs/fission180/dev/research/fusion-event.md, part 7. Real FreeCAD, no window; run by
unit/test_sim_studies_freecad.py.

Prints the same rows as sim_nonlinear_check; "quasi done <n>" at the end. QUASI_ONLY="friction" runs only
those."""

import math
import os
import shutil
import tempfile

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_motion as motion
from fission180 import simulation_nonlinear as steps
from fission180 import transactions
from Fission180Tests.headless import sim_nonlinear_check as base
from Fission180Tests.headless.sim_nonlinear_check import V, check, flat, hold, make_body, solve
from Fission180Tests.headless.sim_nonlinear_check import materials

KIND = "quasi_static"
CASES = []
OPEN = []  # what does not pass yet: runs only when QUASI_ONLY names it


def case(function):
    CASES.append(function)
    return function


def still_open(function):
    OPEN.append(function)
    return function


bad = base.bad


def block(doc, name, size, at, key="steel"):
    body = make_body(doc, Part.makeBox(size[0], size[1], size[2], V(*at)), name)
    materials.assign(body, key)
    return body


def near_edge(edge, z):
    return abs(edge.CenterOfMass.z - z) < 1e-6


def study_of(doc, bodies, size, **settings):
    study = sim.create_study(doc, KIND, study_bodies=bodies)
    sim.set_settings(study, dict(settings, mesh={"size_mm": size}))
    return study


@case
def friction(doc):
    """A block pressed on a rigid floor and dragged along it: the drag is friction times the press."""
    floor = block(doc, "Floor", (40, 20, 4), (0, 0, -4))
    slider = block(doc, "Slider", (10, 10, 10), (5, 5, 0))
    study = study_of(doc, [floor, slider], 5.0, friction=0.3, step_intervals=5)
    motion.set_rigid(study, [floor])
    hold(study, [flat(floor, 2, 0.0)])
    drag = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(slider, 2, 10.0)], {"x": 8.0, "y": 0.0, "z": None}
    )
    press = sim.add_item(study, "load", "pressure", [flat(slider, 2, 10.0)], {"magnitude": 10.0})
    steps.set_item_curve(press, [[0, 0], [1, 1]])
    steps.set_item_curve(drag, [[0, 0], [1, 0], [2, 1]])
    done = solve(study)
    last = done["moments"][-1]
    check("Block dragged with friction 0.3 under 1000 N: the drag, N", 300.0, abs(last["reactions"][drag.Label][0]))
    check("Block dragged: what the floor carries, N", 1000.0, abs(last["reactions"]["Fixed 1"][2]))


@case
def pin_pushes(doc):
    """A rigid pin 1 mm away from a springy post meets it and bends it 2 mm: F = 3 E I d / L3."""
    post = block(doc, "Post", (4, 10, 95), (0, -5, 0))
    pin = make_body(doc, Part.makeCylinder(3.0, 14.0, V(-4.0, -7.0, 90.0), V(0, 1, 0)), "Pin")
    materials.assign(pin, "steel")
    study = study_of(doc, [post, pin], 4.0, friction=0.0, step_intervals=3)
    motion.set_rigid(study, [pin])
    steps.set_choice(study, post, {"model": "elastic"})
    hold(study, [flat(post, 2, 0.0)])
    push = sim.add_item(
        study, "constraint", "prescribed_translation", [(pin, "")], {"x": 3.0, "y": 0.0, "z": 0.0}
    )
    steps.set_item_curve(push, [[0, 0], [1, 1], [2, 0]])
    done = solve(study)
    young = base.material(study, post)["youngs_mpa"]
    rows = done["moments"]
    if [r["label"] for r in rows][2:5] != ["Step 0.667", "Step 1", "Step 1.33"]:
        bad("the moments' names: %s" % [r["label"] for r in rows])
    force = 3.0 * young * (10.0 * 4.0**3 / 12.0) * 2.0 / 90.0**3
    check("Pin bends a post 2 mm: force, N", force, abs(rows[3]["reactions"][push.Label][0]), 3.0)
    if abs(rows[1]["reactions"][push.Label][0]) > 1e-3 * force:
        bad("the pin feels a force before it touches: %s" % rows[1]["reactions"])
    if abs(rows[-1]["reactions"][push.Label][0]) > 1e-3 * force or rows[-1]["von_mises"] > 0.1:
        bad("the pin went back and the post does not: %s" % rows[-1])


@case
def bent_onto(doc):
    """A beam that a force bends 30 mm down comes to rest on a block 8 mm under it: the two carry the
    force, and the beam does not pass through."""
    beam = block(doc, "Beam", (100, 6, 2), (0, 0, 20))
    under = block(doc, "Block", (6, 6, 12), (60, 0, 0))
    study = study_of(doc, [beam, under], 6.0, friction=0.0, step_intervals=4)
    steps.set_choice(study, beam, {"model": "elastic"})
    root, foot = hold(study, [flat(beam, 0, 0.0)]), hold(study, [flat(under, 2, 0.0)])
    base.push(
        study, "force", [flat(beam, 0, 100.0)], magnitude=75.0, direction="vector", vector=[0, 0, -1]
    )
    last = solve(study)["moments"][-1]
    up = [last["reactions"][item.Label][2] for item in (root, foot)]
    check("Beam bent onto a block: both carry, N", 75.0, sum(up), 0.1)
    if not up[1] > 10.0:
        bad("the block carries %s N of the beam that lies on it" % up[1])
    res = sim.results(study, "t4")
    low = min(d.z for p, d in zip(res.points, res.displacements()) if abs(p.z - 20) < 1e-4 and 59 < p.x < 67)
    if low < -8.5:
        bad("the beam went %s mm down, into the block 8 mm under it" % -low)


@case
def moved_only(doc):
    """A rigid body nothing holds but Prescribed Translations, with a force and its weight on it."""
    part = block(doc, "Part", (10, 10, 10), (5, 5, 2))
    study = study_of(doc, [part], 10.0, step_intervals=1, gravity={"on": True})
    motion.set_rigid(study, [part])
    weight = base.material(study, part)["density"] * 1e-12 * 1000.0 * 9806.65
    sides = sim.add_item(
        study, "constraint", "prescribed_translation", [(part, "")], {"x": 0.0, "y": 0.0, "z": None}
    )
    lift = sim.add_item(
        study, "constraint", "prescribed_translation", [(part, "")], {"x": None, "y": None, "z": 1.0}
    )
    base.push(study, "force", [flat(part, 2, 12.0)], magnitude=100.0, direction="vector", vector=[0, 3, -4])
    last = solve(study)["moments"][-1]["reactions"]
    check("Rigid body with 100 N on it: sideways, N", -60.0, last[sides.Label][1], 0.1)
    check("Rigid body with 100 N on it: what lifts it, N", 80.0 + weight, last[lift.Label][2], 0.1)


@case
def turned(doc):
    """A rigid bar turned by a quarter about an axis at its end, and one held in part that slides."""
    bar = block(doc, "Bar", (40, 6, 6), (0, -3, -3))
    study = study_of(doc, [bar], 6.0, step_intervals=4)
    motion.set_rigid(study, [bar])
    hold(study, [flat(bar, 0, 0.0)])
    sim.add_item(
        study,
        "constraint",
        "prescribed_rotation",
        [(bar, "")],
        {"angle": 90.0, "axis": [0, 0, 1], "point": [0, 0, 0]},
    )
    done = solve(study)
    x, y, _z = base.moved(study, "t4", (0, 40.0))
    check("Bar turned by 90 degrees: its end in X, mm", -40.0, x, 0.1)
    check("Bar turned by 90 degrees: its end in Y, mm", 40.0, y, 0.1)
    if done["moments"][-1]["von_mises"] > 1e-3:
        bad("a rigid body has a stress: %s" % done["moments"][-1])


@case
def thrown(doc):
    """A lever on a pin, pushed by a force towards a wall it does not touch yet: there is no balance, and
    that is said soon. Moved by a distance it meets the wall."""
    shape = Part.makeBox(60, 10, 6, V(-10, -5, -3)).cut(Part.makeCylinder(3, 6, V(0, 0, -3)))
    lever = make_body(doc, shape, "Lever")
    materials.assign(lever, "steel")
    wall = block(doc, "Wall", (6, 6, 6), (40, 5.5, -3))
    study = study_of(doc, [lever, wall], 4.0, friction=0.0, step_intervals=2)
    motion.set_rigid(study, [wall])
    hold(study, [(wall, "Face1")])
    bore = (lever, base.one_face(lever, lambda f: f.Surface.TypeId == "Part::GeomCylinder"))
    hold(study, [bore], "pin", radial=True, axial=True, tangential=False)
    end = [flat(lever, 0, 50.0)]
    force = base.push(study, "force", end, magnitude=100.0, direction="vector", vector=[0, 1, 0])
    try:
        sim.solve(study, timeout=300)
        bad("a lever thrown by a force has a result")
    except sim.SimulationError as exc:
        if "flies off" not in str(exc):
            bad("a lever thrown by a force: %s" % exc)
    force.Suppressed = True
    hold(study, end, "prescribed_translation", x=None, y=0.8, z=None)
    last = solve(study)["moments"][-1]
    if not abs(last["reactions"]["Fixed 1"][1]) > 1.0:
        bad("the lever does not push on the wall: %s" % last["reactions"])


@case
def rigid_slider(doc):
    """A rigid block, free to sink, pressed on a soft floor by a force and dragged: friction again."""
    floor = block(doc, "Floor", (40, 20, 6), (0, 0, -6), "aluminium_6061")
    slider = block(doc, "Slider", (10, 10, 10), (5, 5, 0))
    study = study_of(doc, [floor, slider], 5.0, friction=0.2, step_intervals=4)
    motion.set_rigid(study, [slider])
    hold(study, [flat(floor, 2, -6.0)])
    drag = sim.add_item(
        study, "constraint", "prescribed_translation", [(slider, "")], {"x": 6.0, "y": 0.0, "z": None}
    )
    steps.set_item_curve(drag, [[0, 0], [1, 0], [2, 1]])
    base.push(
        study, "force", [flat(slider, 2, 10.0)], magnitude=2000.0, direction="vector", vector=[0, 0, -1]
    )
    last = solve(study)["moments"][-1]
    check("Rigid block dragged under 2000 N, friction 0.2, N", 400.0, abs(last["reactions"][drag.Label][0]))
    check("Rigid block: what the floor carries, N", 2000.0, abs(last["reactions"]["Fixed 1"][2]))


@case
def pressed(doc):
    """A column of two halves under 10 MPa: 10 MPa between them, shown on both; and it shortens by p L / E."""
    low = block(doc, "Low", (10, 10, 20), (0, 0, -20))
    top = block(doc, "Top", (10, 10, 20), (0, 0, 0), "aluminium_6061")
    study = study_of(doc, [low, top], 4.0, friction=0.0, step_intervals=1)
    hold(study, [flat(low, 2, -20.0)], "frictionless")
    sim.add_item(
        study, "constraint", "prescribed_translation", [flat(low, 2, -20.0)], {"x": 0.0, "y": 0.0, "z": None}
    )
    held = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(top, 2, 20.0)], {"x": 0.0, "y": 0.0, "z": -0.02}
    )
    last = solve(study)["moments"][-1]
    youngs = [base.material(study, b)["youngs_mpa"] for b in (low, top)]
    stress = 0.02 / (20.0 / youngs[0] + 20.0 / youngs[1])
    check("Two halves pressed 0.02 mm: force, N", 100.0 * stress, abs(last["reactions"][held.Label][2]), 3.0)
    felt = base.in_plane(study, "t1", "contact_pressure", (2, 0.0))
    check("Two halves: contact pressure on both, MPa", stress, sum(felt) / len(felt), 3.0)
    if min(felt) < 0.8 * stress:
        bad("a node between the two shows only %.1f of %.1f MPa" % (min(felt), stress))


@still_open
def ring(doc):
    """A shaft with a chamfer pushed into a ring too small for it by 0.1 mm (Lame). A quarter of both: the
    push grows evenly to mu p pi d L; the ring's inside is pulled round by p (D2 + d2) / (D2 - d2)."""
    d, outer, length, over, mu = 20.0, 40.0, 20.0, 0.1, 0.15
    size = float(os.environ.get("QUASI_RING_MM", "3.0"))
    r, r2 = d / 2.0, d / 2.0 + over / 2.0
    hub = Part.makeCylinder(outer / 2.0, length, V(0, 0, 0), V(0, 0, 1), 90)
    hub = hub.cut(Part.makeCylinder(r, length, V(0, 0, 0), V(0, 0, 1), 90)).Solids[0]
    hub = make_body(doc, hub, "Hub")
    # (from below; its tip, 0.15 mm thinner than the hole, starts 1 mm in front of it)
    outline = [V(0, 0, -31), V(r2, 0, -31), V(r2, 0, -3), V(r2 - 0.2, 0, -1), V(0, 0, -1), V(0, 0, -31)]
    shaft = Part.Face(Part.makePolygon(outline)).revolve(V(0, 0, 0), V(0, 0, 1), 90)
    shaft = make_body(doc, shaft.Solids[0] if shaft.Solids else shaft, "Shaft")
    study = study_of(doc, [hub, shaft], size, friction=mu, step_intervals=8)
    for body in (hub, shaft):
        materials.assign(body, "steel")
        steps.set_choice(study, body, {"model": "elastic"})
        hold(study, [flat(body, 0, 0.0)], "frictionless")
        hold(study, [flat(body, 1, 0.0)], "frictionless")
    hold(study, [flat(hub, 2, length)], x=False, y=False, z=True)
    travel = 24.0
    push = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(shaft, 2, -31.0)], {"x": None, "y": None, "z": travel}
    )
    rows = solve(study)["moments"]
    young = base.material(study, hub)["youngs_mpa"]
    squeeze = over / d * young * (outer**2 - d**2) / (2.0 * outer**2)
    whole = mu * squeeze * math.pi * d * length
    for row in rows[1:]:
        way = travel * row["seconds"]
        inside = min(max(way - 3.0, 0.0), length)
        print("  way %.2f in %.2f: push %.0f N, formula %.0f" % (way, inside, 4 * abs(row["reactions"][push.Label][2]), whole * inside / length), flush=True)
    check("Shaft pushed in: the force, N", whole, 4.0 * abs(rows[-1]["reactions"][push.Label][2]), 5.0)


@still_open
def hook(doc):
    """A snap hook pushed under a rigid catch and past it, and pulled out again. The arm is a beam:
    P = 3 E I y / L3; the push W = P (mu + tan a) / (1 - mu tan a) half-way up the ramp (Bayer, BASF: snap
    fit guides)."""
    length, thick, wide, over, mu = 20.0, 2.0, 1.0, 0.667, 0.3
    size, round_ = float(os.environ.get("QUASI_HOOK_MM", "0.125")), 0.3
    tall = over + 0.1  # the nose; there is 0.1 mm of air between arm and catch
    front, back = math.radians(30.0), math.radians(45.0)
    foot, heel = length + 0.3 + tall / math.tan(front), length - 0.3 - tall / math.tan(back)
    outline = [
        (0, 0),
        (foot + 0.3, 0),
        (foot + 0.3, thick),
        (foot, thick),
        (length + 0.3, thick + tall),
    ]
    outline += [(length - 0.3, thick + tall), (heel, thick), (0, thick)]
    face = Part.Face(Part.makePolygon([V(x, 0, z) for x, z in outline + outline[:1]]))
    solid = face.extrude(V(0, wide, 0))
    crest = [e for e in solid.Edges if near_edge(e, thick + tall) and abs(e.tangentAt(0).y) > 0.9]
    arm = make_body(doc, solid.makeFillet(round_, crest), "Hook")
    at = 22.3
    stop = Part.makeBox(2.0, wide + 1.0, 1.0, V(at, -0.5, thick + 0.1))
    low = [e for e in stop.Edges if near_edge(e, thick + 0.1) and abs(e.tangentAt(0).y) > 0.9]
    catch = make_body(doc, stop.makeFillet(round_, low), "Catch")
    study = study_of(doc, [arm, catch], 0.8, friction=mu, step_intervals=60)
    materials.assign(arm, "abs")
    materials.assign(catch, "steel")
    steps.set_choice(study, arm, {"model": "elastic"})
    motion.set_rigid(study, [catch])
    hold(study, [(catch, "")])
    nose = [
        (arm, "Face%d" % i)
        for i, f in enumerate(arm.Shape.Faces, 1)
        if f.BoundBox.ZMin > thick - 1e-6 and f.BoundBox.ZLength > 1e-3
    ]
    sim.add_item(study, "mesh", "local", nose, {"size": size})
    travel = 6.0
    push = sim.add_item(
        study,
        "constraint",
        "prescribed_translation",
        [flat(arm, 0, 0.0)],
        {"x": travel, "y": 0.0, "z": 0.0},
    )
    steps.set_item_curve(push, [[0, 0], [1, 1], [2, 0]])
    done = solve(study, timeout=2700)
    print("  (%s)" % done.get("slow"))
    rows = [
        (
            travel * (r["seconds"] if r["seconds"] <= 1 else 2 - r["seconds"]),
            r["seconds"] > 1,
            r["reactions"]["Fixed 1"],
        )
        for r in done["moments"][1:]
    ]
    young = base.material(study, arm)["youngs_mpa"]
    stiff = 3.0 * young * wide * thick**3 / 12.0 / length**3
    level = [
        r[2] for r in rows if at + 0.3 < length - 0.1 + r[0] and length + 0.1 + r[0] < at + 1.7
    ]
    for name, part in (("in", level[: len(level) // 2]), ("out", level[len(level) // 2 :])):
        down = [abs(f[2]) for f in part]
        check(
            "Hook under the catch, %s: mean force, N" % name,
            stiff * over,
            sum(down) / len(down),
            10.0,
        )
        if max(abs(f - stiff * over) for f in down) > 0.15 * stiff * over:
            bad(
                "hook, %s: under the catch %.3f to %.3f N for %.3f"
                % (name, min(down), max(down), stiff * over)
            )
    # (where the ramp's line touches the catch's rounded edge when the arm is bent half as far)
    half = over / 2.0
    way_in = (half + 0.1 + round_ - round_ / math.cos(front)) / math.tan(front) + at + round_ - foot
    way_out = (
        at + 2.0 - round_ - heel - (half + 0.1 + round_ - round_ / math.cos(back)) / math.tan(back)
    )
    for name, way, angle, is_out in (("in", way_in, front, False), ("out", way_out, back, True)):
        pull = stiff * half * (mu + math.tan(angle)) / (1.0 - mu * math.tan(angle))
        own = sorted((r[0], abs(r[2][0])) for r in rows if r[1] == is_out)
        k = next(i for i, r in enumerate(own) if r[0] >= way)
        (x0, f0), (x1, f1) = own[k - 1], own[k]
        found = f0 + (f1 - f0) * (way - x0) / (x1 - x0)
        check("Hook half-way up the ramp, %s: force along, N" % name, pull, found, 15.0)
    if abs(rows[-1][2][2]) > 1e-3 or abs(rows[-1][2][0]) > 1e-3:
        bad("the hook is out and the catch still feels it: %s" % (rows[-1],))


@case
def edge_on(doc):
    """A rigid square bar on its edge pressed into a plate with elements far wider than the edge: it does
    not sink in between the nodes, and by symmetry nothing pushes it sideways."""
    plate = block(doc, "Plate", (18, 12, 6), (-9, -6, -6))
    shape = Part.makeBox(6, 12, 6, V(0, -6, 0))
    shape.rotate(V(0, 0, 0), V(0, 1, 0), -45)
    shape.translate(V(0, 0, 0.02 - shape.BoundBox.ZMin))
    tool = make_body(doc, shape, "Tool")
    materials.assign(tool, "steel")
    study = study_of(doc, [plate, tool], 3.0, friction=0.0, step_intervals=1)
    motion.set_rigid(study, [tool])
    hold(study, [flat(plate, 2, -6.0)])
    down = sim.add_item(
        study, "constraint", "prescribed_translation", [(tool, "")], {"x": 0.0, "y": 0.0, "z": -0.07}
    )
    x, y, z = solve(study)["moments"][-1]["reactions"][down.Label]
    if abs(z) < 5000.0:
        bad("the edge sinks in: only %.0f N" % abs(z))
    if max(abs(x), abs(y)) > 0.06 * abs(z):
        bad("the edge is pushed sideways: %.0f and %.0f N of %.0f" % (x, y, z))


@case
def glued(doc):
    """Two halves of a beam glued in the Contact Manager bend as one beam: F = 3 E I d / L3."""
    parts = [block(doc, "Root", (50, 10, 5), (0, -5, 0)), block(doc, "Tip", (50, 10, 5), (50, -5, 0))]
    study = study_of(doc, parts, 5.0, step_intervals=2)
    for body in parts:
        steps.set_choice(study, body, {"model": "elastic"})
    sim.set_contact(study, parts[0], parts[1], "bonded")
    hold(study, [flat(parts[0], 0, 0.0)])
    down = sim.add_item(
        study, "constraint", "prescribed_translation", [flat(parts[1], 0, 100.0)], {"x": None, "z": -1.0}
    )
    last = solve(study)["moments"][-1]
    young = base.material(study, parts[0])["youngs_mpa"]
    force = 3.0 * young * (10.0 * 5.0**3 / 12.0) / 100.0**3  # (moved in Z only, the end may tilt)
    check("Glued halves bent by 1 mm: force, N", force, abs(last["reactions"][down.Label][2]), 3.0)


@case
def used(doc):
    """What a person does with it: undo, contacts switched off, wrong inputs, save and open again."""
    doc.UndoMode = 1
    plate = block(doc, "Plate", (12, 12, 3), (0, 0, 0))
    tool = block(doc, "Tool", (4, 4, 4), (4, 4, 3.5))
    study = study_of(doc, [plate, tool], 4.0, step_intervals=2)
    hold(study, [flat(plate, 2, 0.0)])

    def said(text):
        return any(text in t for level, t in sim.precheck(study) if level == "error")

    if not said("Nothing holds Tool") or not said("Nothing moves"):
        bad("a loose body is not told: %s" % sim.precheck(study))
    with transactions.undo_step(doc, "Rigid Bodies"):
        motion.set_rigid(study, [tool])
    doc.undo()
    if motion.rigid_names(study):
        bad("undo kept the rigid body")
    doc.redo()
    if motion.rigid_names(study) != [tool.Name]:
        bad("redo lost the rigid body")
    motion.set_rigid(study, [plate, tool])
    way = sim.add_item(study, "constraint", "prescribed_translation", [(tool, "")], {"z": -1.0})
    if not any("both rigid" in t for _level, t in sim.precheck(study)):
        bad("two rigid bodies pass through each other and nobody says so: %s" % sim.precheck(study))
    doc.removeObject(way.Name)
    motion.set_rigid(study, [tool])
    turn = sim.add_item(study, "constraint", "prescribed_rotation", [(plate, "")], {"angle": 5.0})
    if not said("turns rigid bodies only"):
        bad("a soft body can be turned: %s" % sim.precheck(study))
    doc.removeObject(turn.Name)
    for kind, category in (("displacement", "constraint"), ("linear_velocity", "load")):
        try:
            sim.add_item(study, category, kind, [flat(plate, 2, 3.0)])
            bad("%s was taken" % kind)
        except sim.SimulationError as exc:
            print("  (said: %s)" % exc)
    press = sim.add_item(
        study, "constraint", "prescribed_translation", [(tool, "")], {"x": 0.0, "y": 0.0, "z": -0.51}
    )
    old = sim.signature(study)
    done = solve(study)
    force = abs(done["moments"][-1]["reactions"][press.Label][2])
    if not force > 100.0 or done["moments"][-1]["von_mises"] < 10.0:
        bad("the tool does not press: %s" % done["moments"][-1])
    if sim.signature(study) != old:
        bad("solving changed the study")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_quasi_"), "quasi.FCStd")
    doc.saveAs(path)
    name = study.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study = doc.getObject(name)
    if motion.rigid_names(study) != [tool_name(doc)] or sim.out_of_date(study):
        bad("opened again: %s, out of date %s" % (motion.rigid_names(study), sim.out_of_date(study)))
    if len(sim.results(study, "t2").values("von_mises")) != done["mesh"]["nodes"]:
        bad("opened again: the results are gone")
    bodies = sim.study_bodies(study)
    sim.set_contact(study, bodies[0], bodies[1], "no_contact")
    if not sim.out_of_date(study):
        bad("contacts off: the results still count")
    if not any("pass through" in t for _level, t in sim.precheck(study)):
        bad("contacts off is not told")
    last = solve(study)["moments"][-1]
    if last["von_mises"] > 1e-3:
        bad("contacts off: the plate feels %s MPa" % last["von_mises"])
    shutil.rmtree(os.path.dirname(path))


def tool_name(doc):
    return next(o.Name for o in doc.Objects if o.Label == "Tool")


def main():
    only = os.environ.get("QUASI_ONLY", "")
    cases = CASES + [f for f in OPEN if f.__name__ in only.split()]
    base.run(cases, "quasi", KIND, only)
