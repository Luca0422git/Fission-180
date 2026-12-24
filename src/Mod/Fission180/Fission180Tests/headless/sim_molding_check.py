# SPDX-License-Identifier: LGPL-2.1-or-later
"""Injection Molding, the fill estimate, on the meshes Fission 180 makes: against the textbook's answers
for a strip, a disc, a tube, two legs, two gates and a cooling plate (closed forms in
docs/fission180/dev/research/fusion-injection-molding.md, part D), then what a person does with such a
study. Real FreeCAD, no window; run by unit/test_sim_nonlinear_freecad.py.

Prints "| case | formula | Fission 180 | off |" rows, "molding BAD <what>" for what is wrong and
"molding done <n>". MOLDING_ONLY="strip disc" runs only those."""

import json
import math
import os
import tempfile
import time
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from fission180 import simulation_core as core
from fission180 import simulation_molding as side
from fission180 import simulation_molding_core as molding
from Fission180Tests.headless.sim_benchmarks import make_body, one_face

V = App.Vector
CASES = []
# the melt of most textbook cases: a power law (polypropylene at 200 °C), Pa s^n
THICK, THINS = 7500.0, 0.38


def case(function):
    CASES.append(function)
    return function


def bad(text):
    print("\nmolding BAD %s" % str(text).encode("ascii", "replace").decode(), flush=True)


def check(name, formula, found, tolerance, whole=None):
    """tolerance and the difference: %, of `whole` or of the formula's value."""
    off = 100.0 * (found - formula) / (whole or formula)
    print("| %s | %.4g | %.4g | %+.1f %% |" % (name, formula, found, off), flush=True)
    if not abs(off) <= tolerance:
        bad("%s: %.5g is not %.5g (%.1f %%)" % (name, found, formula, off))


def expect(true, what):
    if not true:
        bad(what)


def switch_on():
    """The study type as it is once it is released (the flag itself is turned on by hand)."""
    core.STUDY_TYPES = tuple(
        (key, title, ok or key == molding.KIND) for key, title, ok in core.STUDY_TYPES
    )


# -- the textbook on Fission 180's meshes ----------------------------------------------------------
def cavity(doc, shape, size):
    """The flow's Cavity of a shape, on the mesh a study makes of it."""
    import numpy as np

    from fission180 import simulation_molding_flow as flow

    body = make_body(doc, shape)
    study = sim.create_study(doc, molding.KIND, study_bodies=[body])
    sim.set_settings(study, {"mesh": {"size_mm": size}})
    sim.generate_mesh(study, timeout=300)
    mesh = sim.mesh_object(study).FemMesh
    rows = np.array([mesh.getElementNodes(v)[:4] for v in mesh.Volumes], dtype=np.int64)
    used = np.unique(rows)
    nodes = mesh.Nodes
    points = np.array([tuple(nodes[n]) for n in used.tolist()])
    return flow.Cavity(points, np.searchsorted(used, rows))


def on(cave, pick):
    """[the points of the part's skin for which pick(x, y, z) is true]"""
    x, y, z = cave.points.T
    import numpy as np

    return np.flatnonzero(pick(x, y, z)).tolist()


def power_law(rate):
    return THICK * 1e-6 * rate ** (THINS - 1.0)


def newton(rate):
    return 100e-6 + 0.0 * rate


def fill(cave, law, gates, seconds, highest=1e4):
    from fission180 import simulation_molding_flow as flow

    return flow.Fill(cave, flow.Melt(law), gates, seconds, highest).run()


def slot(q, width, long, h, k=THICK, n=THINS):
    """MPa along a slot (Q mm3/s, mm)."""
    rate = 2.0 * (2.0 * n + 1.0) / n * q / (width * h * h)
    return 2.0 * k * 1e-6 * long * rate**n / h


@case
def strip(doc):
    """100 x 50 x 2 mm from the whole of one end, 20 cm3/s."""
    cave = cavity(doc, Part.makeBox(100, 50, 2), 4.0)
    gate = [on(cave, lambda x, y, z: x < 1e-6)]
    now = fill(cave, power_law, gate, 0.5)
    check("strip, power law: pressure (MPa)", 10.06, now.top, 5)
    check("strip: fill time (s)", 0.5, now.seconds_taken, 2)
    from fission180 import simulation_molding_flow as flow

    check("strip: clamp force (kN)", 25.14, flow.most_force(cave, now, (0, 0, 1)) / 1e3, 5)
    # (the melt also sticks to the two narrow sides: 12 η Q L / (W h³) / (1 - 0.63 h/W))
    check(
        "strip, Newton: pressure (MPa)",
        6.0 / (1 - 0.63 * 2 / 50),
        fill(cave, newton, gate, 0.5).top,
        5,
    )
    law = molding.viscosity(molding.PLASTICS["abs"], 240.0)
    check(
        "strip, ABS at 240 C, walls as hot: pressure (MPa)",
        17.98,
        fill(cave, law, gate, 0.5).top,
        5,
    )
    volume = float(cave.own.sum())
    check("strip: volume of the mesh (mm3)", 10000.0, volume, 0.01)


@case
def finer(doc):
    """The strip on three meshes: the pressure settles."""
    found = []
    for size in (8.0, 4.0, 2.5):
        cave = cavity(doc, Part.makeBox(100, 50, 2), size)
        now = fill(cave, power_law, [on(cave, lambda x, y, z: x < 1e-6)], 0.5)
        found.append(now.top)
        check("strip, elements of %s mm: pressure (MPa)" % core.fmt(size), 10.06, now.top, 6)
        # what went in is what is there: no melt is lost or made
        went = sum(
            (b[0] - a[0]) * b[3] for a, b in zip(now.history, now.history[1:]) if b[1] < 0.97
        )
        there = [b[1] for b in now.history if b[1] < 0.97][-1] * float(cave.own.sum())
        # (at a held pressure the time goes with the way to the power 3.6, so the corners that are full
        # at the start count, and with the pressure to the power -2.6: said as the pressure it is like)
        held = fill(cave, power_law, [on(cave, lambda x, y, z: x < 1e-6)], 0.01, 10.0)
        way = 100.0 - float(cave.own[on(cave, lambda x, y, z: x < 1e-6)].sum()) / 100.0
        due = 0.1397 * (way / 100.0) ** (1 + 1 / THINS)
        like = 10.0 * (due / held.seconds_taken) ** THINS
        check(
            "strip, 10 MPa held (%.4f s, due %.4f): like (MPa)" % (held.seconds_taken, due),
            10.0,
            like,
            4,
        )
        first = cave.own[on(cave, lambda x, y, z: x < 1e-6)].sum()
        check("strip: melt that went in (mm3)", there, went, 1.0 + 100.0 * first / there)


@case
def step(doc):
    """50 mm with a wall of 3 mm, then 50 mm with 2 mm."""
    shape = Part.makeBox(50, 50, 3).fuse(Part.makeBox(50, 50, 2, V(50, 0, 0))).removeSplitter()
    for size, off in ((4.0, 8), (1.2, 4)):  # (the step is spread over an element or two)
        cave = cavity(doc, shape, size)
        now = fill(cave, power_law, [on(cave, lambda x, y, z: x < 1e-6)], 12500.0 / 20000.0)
        check(
            "3 mm wall, then 2 mm, elements of %s mm: pressure (MPa)" % core.fmt(size),
            7.491,
            now.top,
            off,
        )


@case
def disc(doc):
    """Radius 100, 2 mm, from a gate of radius 2 in the middle, 20 cm3/s."""
    import numpy as np

    cave = cavity(doc, Part.makeCylinder(100, 2), 6.0)
    gate = [cave.gate((0, 0, 2), 4.0)]
    now = fill(cave, power_law, gate, 3.1416)
    check("disc: pressure (MPa)", 5.651, now.top, 8)
    check("disc: fill time (s)", 3.140, now.seconds_taken, 2)
    far = np.hypot(*cave.points.T[:2])
    for seconds, radius in ((0.5, 39.94), (1.0, 56.45), (2.0, 79.81)):
        near = np.abs(now.times - seconds) < 0.05
        ring = float((far[near] * np.sqrt(seconds / now.times[near])).mean())
        check("disc: the front after %s s (mm)" % core.fmt(seconds), radius, ring, 3)
    from fission180 import simulation_molding_flow as flow

    check("disc: clamp force (kN)", 46.09, flow.most_force(cave, now, (0, 0, 1)) / 1e3, 6)


@case
def tube(doc):
    """Radius 2, 50 mm long, 20 cm3/s. Straight elements make the round section a polygon, which is
    narrower: the error has to go away with the size of the elements, and does."""
    volume = math.pi * 4 * 50
    tops = {}
    for size in (1.2, 0.6):
        cave = cavity(doc, Part.makeCylinder(2, 50), size)
        gate = [on(cave, lambda x, y, z: z < 1e-6)]
        lost = 1.0 - float(cave.own.sum()) / volume
        print("(elements of %s mm: the polygon is %.1f %% smaller)" % (size, 100 * lost))
        for name, law, due, n in (
            ("power law", power_law, 9.153, THINS),
            ("Newton", newton, 15.92, 1.0),
        ):
            top = fill(cave, law, gate, volume / 2e4).top
            tops[name, size] = abs(top / due - 1.0)
            # (the coarse one: what its smaller section adds as well. At the same speed the pressure
            # goes with R^-(1 + n), R² with the section)
            due = due / (1.0 - lost) ** (0.5 * (1.0 + n)) if size > 1 else due
            check("tube, %s, elements of %s mm: pressure (MPa)" % (name, size), due, top, 6)
    expect(tops["Newton", 0.6] < 0.6 * tops["Newton", 1.2], "a finer tube is not closer: %s" % tops)


@case
def legs(doc):
    """Two legs of 100 x 20 from one gate, 3 and 2 mm: the thick one is ahead by the ratio of the
    walls, whatever the melt."""
    import numpy as np

    shape = Part.makeBox(100, 20, 3).fuse(Part.makeBox(100, 20, 2, V(-100, 0, 0))).removeSplitter()
    cave = cavity(doc, shape, 4.0)
    now = fill(cave, power_law, [on(cave, lambda x, y, z: abs(x) < 2.0)], 1.0)
    x = cave.points[:, 0]
    # (from the gate's rim; where both still run: the thick one is full at 0.8667 s)
    share = [
        np.interp(t, *np.sort(np.array([now.times[x > 2], x[x > 2] - 2]), axis=1))
        / np.interp(t, *np.sort(np.array([now.times[x < -2], -x[x < -2] - 2]), axis=1))
        for t in (0.3, 0.5, 0.7)
    ]
    check("two legs, 3 and 2 mm: how much further the thick one is", 1.5, float(np.mean(share)), 5)
    check("two legs: the thick one is full after (s)", 0.8667, float(now.times[x > 99.9].mean()), 5)


@case
def gates(doc):
    """The strip from both ends: the fronts meet in the middle."""
    import numpy as np

    from fission180 import simulation_molding_flow as flow

    cave = cavity(doc, Part.makeBox(100, 50, 2), 4.0)
    ends = [on(cave, lambda x, y, z: x < 1e-6), on(cave, lambda x, y, z: x > 100 - 1e-6)]
    now = fill(cave, power_law, ends, 0.5)
    check("two gates: pressure (MPa)", 3.864, now.top, 6)
    met = flow.welds(cave, now.times, 12.0, ends, molding.WELD)
    x = cave.points[met > 0, 0]
    expect(len(x) > 5, "two gates: no weld line")
    expect(
        len(flow.groups(cave, met > 0)) == 1,
        "two gates: %d weld lines" % len(flow.groups(cave, met > 0)),
    )
    check("two gates: where they meet (mm)", 50.0, float(np.mean(x)), 2, 100)
    expect(
        float(np.abs(x - 50).max()) < 6.0,
        "two gates: weld line from %.1f to %.1f" % (x.min(), x.max()),
    )


@case
def plate_cools(doc):
    """The middle of a 2 mm plate at the ejection temperature."""
    from fission180 import simulation_molding_flow as flow

    for name, spread, melt, mold, eject, seconds in (
        ("ABS", 0.08479, 240, 45, 91, 8.059),
        ("polycarbonate", 0.09991, 300, 100, 130, 8.676),
        ("polystyrene", 0.07200, 220, 35, 96, 7.605),
    ):
        check(
            "cooling of 2 mm of %s (s)" % name,
            seconds,
            float(flow.cooling(1.0, 1.0, spread, melt, mold, eject)),
            0.1,
        )
    cave = cavity(doc, Part.makeBox(60, 60, 2), 4.0)
    middle = on(cave, lambda x, y, z: (abs(x - 30) < 15) & (abs(y - 30) < 15))
    check("wall of a 2 mm plate (mm)", 2.0, float(cave.thickness[middle].mean()), 0.5)


# -- as a study ------------------------------------------------------------------------------------
def study_of(doc, shape, key="abs", size=None, **opts):
    from fission180 import material

    body = make_body(doc, shape)
    material.assign(body, key)
    study = sim.create_study(doc, molding.KIND)
    settings = {"molding": opts}
    if size:
        settings["mesh"] = {"size_mm": size}
    sim.set_settings(study, settings)
    return study, body


def top_face(body, height):
    return one_face(
        body, lambda f: abs(f.CenterOfMass.z - height) < 1e-6 and f.normalAt(0, 0).z > 0.9
    )


def locate(study, body, height, point):
    face = top_face(body, height)
    return sim.add_item(
        study, "load", molding.LOCATION, [(body, face)], {"at": side.at_of(body, face, V(*point))}
    )


def refused(fn, words):
    try:
        fn()
    except Exception as exc:
        expect(words in str(exc), "%r is not in: %s" % (words, exc))
    else:
        bad("nothing refused where %r was due" % words)


@case
def whole(doc):
    """A lid from the middle, start to end: results, words, reopened, out of date, a clone."""
    study, body = study_of(doc, Part.makeBox(120, 80, 2))
    refused(lambda: sim.solve(study), "no way in")
    item = locate(study, body, 2.0, (60, 40, 2))
    place = side.place_of(item)
    expect((place - V(60, 40, 2)).Length < 1e-6, "the gate is at %s" % (place,))
    started = time.time()
    done = sim.solve(study, timeout=300)
    print(
        "lid: %.1f s, %d nodes; %s"
        % (time.time() - started, done["mesh"]["nodes"], " ".join(done["words"]))
    )
    now = done["molding"]
    expect(now["verdict"] == "easy" and now["filled"] > 0.999, "the lid: %s" % now)
    check("lid: weight (g)", 120 * 80 * 2 * 1.06e-3, now["mass"], 3)
    check("lid: wall (mm)", 2.0, now["thickest"], 5)
    expect(done["words"][0].startswith("Estimate"), "not called an estimate: %s" % done["words"][0])
    expect(not now["welds"], "weld lines on a plain lid: %s" % now["welds"])
    expect(len(done["moments"]) == side.MOMENTS + 1, "%d moments" % len(done["moments"]))
    results = sim.results(study)
    for key in molding.KEYS:
        found = results.values(key)
        expect(len(found) == len(results.node_ids), "%s: %d values" % (key, len(found)))
    early = sim.results(study, "t5")
    unfilled = sum(1 for v in early.values("fill_time") if v != v)
    expect(0 < unfilled < len(early.node_ids), "after a quarter: %d places empty" % unfilled)
    expect(
        sum(1 for v in early.values("weld_lines") if v != v) == unfilled,
        "weld lines ahead of the melt",
    )
    expect(not sim.out_of_date(study), "out of date right after the solve")
    copy = sim.clone_study(study)
    expect(len(side.locations(copy)) == 1, "the clone has no injection location")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_molding_"), "lid.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    try:
        study = sim.studies(again)[0]
        expect(not sim.out_of_date(study), "out of date after reopening")
        expect(
            sim.summary(study)["molding"]["pressure"] == now["pressure"],
            "another pressure after reopening",
        )
        expect(len(sim.results(study).values("fill_time")) > 100, "no results after reopening")
        sim.set_settings(study, {"molding": {"melt_temperature": 255.0}})
        expect(sim.out_of_date(study), "still up to date after another melt temperature")
        hotter = sim.solve(study, timeout=300)["molding"]["pressure"]
        expect(
            hotter < now["pressure"],
            "hotter melt needs %s MPa, not less than %s" % (hotter, now["pressure"]),
        )
    finally:
        App.closeDocument(again.Name)
        os.remove(path)


@case
def short_shot(doc):
    """A long thin strip that cannot fill."""
    study, body = study_of(doc, Part.makeBox(300, 20, 0.6), size=4.0)
    locate(study, body, 0.6, (1, 10, 0.6))
    done = sim.solve(study, timeout=300)
    now = done["molding"]
    print("short shot: %s" % " ".join(done["words"]))
    expect(
        now["verdict"] == "short" and 0.05 < now["filled"] < 0.9,
        "0.6 mm x 300 mm: %s" % now["filled"],
    )
    expect(
        "no clamp force can be told" in " ".join(done["words"])
        and "rule of thumb" not in " ".join(done["words"]),
        "a clamp force of a short shot",
    )
    from fission180.ai.actions import simulate_actions

    told = simulate_actions._filled(study, done)
    expect(
        told["clamp_force_kn"] is None and "machine_clamp_force_rule_of_thumb_kn" not in told,
        "an AI is told a clamp force of a short shot: %s" % told,
    )
    values = sim.results(study).values("fill_time")
    empty = sum(1 for v in values if v != v)
    expect(empty > 0, "no empty places")
    expect(not now["welds"], "weld lines on a strip with one gate: %s" % now["welds"])
    # (at a frozen front every place is a last one: none is told)
    expect(
        not now["traps"] and not any("fills last" in w for w in done["words"]),
        "last places of a short shot",
    )


@case
def ring(doc):
    """A frame around an opening: the fronts meet on the other side of it."""
    shape = Part.makeBox(120, 80, 2).cut(Part.makeBox(60, 40, 2, V(30, 20, 0)))
    study, body = study_of(doc, shape, "polypropylene", size=5.0)
    locate(study, body, 2.0, (5, 40, 2))
    now = sim.solve(study, timeout=300)["molding"]
    print("frame: weld lines %s, last %s" % (now["welds"], now["last"]))
    expect(now["last"]["edge"], "the last place is not at the edge: %s" % now["last"])
    expect(len(now["welds"]) == 1, "%d weld lines, not one" % len(now["welds"]))
    for row in now["welds"][:1]:
        expect(
            row["place"][0] > 85 and abs(row["place"][1] - 40) < 8, "weld line at %s" % row["place"]
        )


@case
def tray(doc):
    """An open box with a rib and a boss: walls that turn and end, but no opening: no weld line. The same
    with a hole in its floor: one, behind it."""
    box = Part.makeBox(100, 60, 30).cut(Part.makeBox(96, 56, 28, V(2, 2, 2)))
    box = box.fuse(Part.makeBox(1.2, 56, 10, V(70, 2, 2))).fuse(
        Part.makeCylinder(3, 12, V(20, 15, 2))
    )
    for shape, due in ((box, 0), (box.cut(Part.makeCylinder(6, 2, V(75, 40, 0))), 1)):
        study, body = study_of(doc, shape.removeSplitter(), size=4.0)
        for other in sim.design_bodies(doc):
            if other is not body:
                doc.removeObject(other.Name)
        face = one_face(body, lambda f: abs(f.CenterOfMass.z) < 1e-6)
        sim.add_item(
            study,
            "load",
            molding.LOCATION,
            [(body, face)],
            {"at": side.at_of(body, face, V(45, 30, 0))},
        )
        done = sim.solve(study, timeout=300)
        now = done["molding"]
        print("tray: %.1f s, %d nodes, %s" % (done["seconds"], done["mesh"]["nodes"], now["welds"]))
        expect(now["filled"] > 0.999, "the tray: %s filled" % now["filled"])
        expect(
            len(now["welds"]) == due, "the tray: %d weld lines, not %d" % (len(now["welds"]), due)
        )
        for row in now["welds"]:
            expect(row["place"][0] > 78, "the weld line is not behind the hole: %s" % row["place"])
        for old in sim.studies(doc):
            sim.delete_study(old)


@case
def people(doc):
    """What is refused or said."""
    study, body = study_of(doc, Part.makeBox(60, 40, 2), "steel")
    expect(side.plastic_of(study, body)[0] == "abs", "a steel part is not taken as ABS")
    face = top_face(body, 2.0)
    refused(
        lambda: sim.add_item(study, "constraint", "fixed", [(body, face)]), "Only molten plastic"
    )
    refused(lambda: sim.add_item(study, "load", "force", [(body, face)]), "Only molten plastic")
    refused(
        lambda: sim.add_item(study, "load", "convection", [(body, face)]), "Only molten plastic"
    )
    static = sim.create_study(doc, "static_stress")
    refused(
        lambda: sim.add_item(static, "load", molding.LOCATION, [(body, face)]),
        "Injection Molding study",
    )
    item = locate(study, body, 2.0, (0, 0, 2))  # (the very corner)
    done = sim.solve(study, timeout=300)["molding"]
    expect(done["filled"] > 0.999, "from the corner: %s" % done["filled"])
    sim.update_item(item, suppressed=True)
    expect(sim.out_of_date(study), "up to date without its gate")
    refused(lambda: sim.solve(study), "no way in")
    sim.update_item(item, suppressed=False)
    sim.set_study_material(study, body, "nylon")
    refused(lambda: sim.solve(study), "not known here")
    sim.set_study_material(study, body, "polystyrene")
    sim.set_settings(study, {"molding": {"mold_temperature": 120.0}})
    refused(lambda: sim.solve(study), "never get stiff")
    sim.set_settings(study, {"molding": {"mold_temperature": 0.0, "melt_temperature": 300.0}})
    said = [text for level, text in sim.precheck(study) if level == "warning"]
    expect(any("unusual" in text for text in said), "300 °C melt: %s" % said)
    make_body(doc, Part.makeBox(10, 10, 10, V(200, 0, 0)), "Other")
    refused(lambda: sim.solve(study), "for one part")


def _json(text):
    return json.loads(text[text.index("{") :])


@case
def every_configuration(_doc):
    """Solve Configurations: a plate 100 mm long, 2, 1 and 0.5 mm thick. The thinner, the harder."""
    from Fission180Tests.headless import configurations_matrix_check as m

    m.new("MoldSizes")
    m.call("set_parameter", name="deep", value="2 mm")
    outline = m.sketch([{"rect": [0, 0, 100, 30]}])
    m.call("extrude", profile=outline, distance="deep", name="Lid")
    m.call("physical_material", body=m.body("Lid").Name, material="abs")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "parameter", "target": "deep"}])
    m.edit("rename", configuration=m.table()["configurations"][0]["name"], name="Two")
    m.edit("add", name="One", values={"deep": 1})
    m.edit("add", name="Half", values={"deep": 0.5})
    m.call("create_study", type="injection_molding")
    m.call("add_load", kind="injection_location", point=[2, 15, 2])
    text = m.call("solve_configurations", target=60)
    rows = {r["configuration"]: r for r in _json(text)["configurations"]}
    print("(sizes of a lid: %s)" % rows)
    push = [rows[name]["injection_pressure_mpa"] for name in ("Two", "One", "Half")]
    expect(push[0] < push[1] < push[2] <= 180.0, "the thinner the harder: %s" % push)
    good = [rows[name]["good_enough"] for name in ("Two", "One", "Half")]
    expect(good == [True, False, False], "good enough: %s of %s" % (good, push))
    expect("estimate" in text.lower(), "not called an estimate: %s" % text)


@case
def by_ai(_doc):
    """An AI's whole way, with the tools it has: a plate, two gates, a slow machine, the numbers, the
    report, Undo, a gate moved and left out, and an inch design."""
    from Fission180Tests.headless import configurations_matrix_check as m

    m.new("MoldAI")
    m.plate(80, 2)
    m.call("create_study", type="injection_molding")
    refuse = lambda words, tool, **args: refused(lambda: m.call(tool, **args), words)  # noqa: E731
    refuse("no way in", "solve_study")
    refuse(
        "Only molten plastic",
        "add_load",
        kind="force",
        on=[{"face": {"normal": [0, 0, 1], "count": 1}}],
        magnitude=5,
    )
    refuse("Only molten plastic", "study_settings", gravity=True)
    refuse("needs point", "add_load", kind="injection_location")
    refuse("molding has no speed", "study_settings", molding={"speed": 3})
    refuse("max_pressure is at least", "study_settings", molding={"max_pressure": 0})
    refuse("does not apply", "add_load", kind="injection_location", point=[1, 1, 2], magnitude=3)
    m.call("add_load", kind="injection_location", point=[10, 20, 9])
    m.call(
        "add_load",
        kind="injection_location",
        on=[{"face": {"normal": [0, 0, 1], "count": 1}}],
        point=[70, 20, 2],
    )
    setup = _json(m.call("study_setup"))
    places = [row["at_mm"] for row in setup["items"]]
    expect(places == [[10.0, 20.0, 2.0], [70.0, 20.0, 2.0]], "the gates are at %s" % places)
    now = _json(m.call("study_settings", molding={"injection_time": 1.0, "melt_temperature": 250}))[
        "molding"
    ]
    expect(now["injection_time"] == 1.0 and now["used"]["mold"] == 45.0, "settings: %s" % now)
    m.call("solve_study")
    text = m.call("study_results")
    found = _json(text)
    done = found["molding"]
    expect(
        "Estimate" in found["verdict"] and "30 %" in done["estimate"],
        "not called an estimate: %s" % text[:300],
    )
    expect(
        done["filled_percent"] > 99.9 and abs(done["injection_time_s"] - 1.0) < 0.05,
        "filled: %s" % done,
    )
    lines = done["weld_lines"]
    expect(
        len(lines) == 1 and abs(lines[0]["at"][0] - 40) < 3,
        "one weld line in the middle: %s" % lines,
    )
    half = _json(m.call("study_results", time=0.5))["molding"]["shown_moment"]
    expect(40 < half["filled_percent"] < 60, "half way: %s" % half)
    refuse("heat over time", "study_results", reaches=50)
    spot = _json(m.call("study_probe", points=[[40, 20, 1]]))
    expect(
        0.7 < spot["points"][0]["values"]["fill_time"] <= 1.05, "the middle fills last: %s" % spot
    )
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_molding_"), "report.html")
    m.call("study_report", path=path)
    with open(path, encoding="utf-8") as handle:
        page = handle.read()
    for words in ("Fill Estimate", "Clamp Force", "off by 30 %", "Injection Location"):
        expect(words in page, "the report does not say %s" % words)
    for words in ("CalculiX", "afety factor", "nan"):
        expect(words not in page, "the report says %s" % words)
    os.remove(path)
    items = sim.items(sim.studies(App.ActiveDocument)[0], "load")
    m.call("edit_study_item", item=items[1].Name, suppressed=True)
    expect(_json(m.call("study_results"))["out_of_date"], "a gate left out: still up to date")
    m.call("edit_study_item", item=items[0].Name, point=[40, 20, 2])
    m.call("solve_study")
    one = _json(m.call("study_results"))["molding"]
    expect(not one["weld_lines"], "one gate in the middle: %s" % one["weld_lines"])
    m.call("undo")
    m.call("undo")
    m.call("undo")
    expect(side.place_of(items[0]).x == 10 and not items[1].Suppressed, "undone")
    m.reopened("MoldAI")
    m.call("design_units", units="in")
    m.call("solve_study")
    words = _json(m.call("study_results"))["verdict"]
    expect("ksi" in words or "psi" in words, "an inch design in MPa: %s" % words)
    print("inches: %s" % words.encode("ascii", "replace").decode())
    App.closeDocument(App.ActiveDocument.Name)


@case
def grows(doc):
    """The place of a gate moves along when the part grows; a gate on an edge and on a corner."""
    study, body = study_of(doc, Part.makeBox(60, 40, 2))
    item = locate(study, body, 2.0, (15, 10, 2))
    base = body.BaseFeature
    base.Shape = Part.makeBox(120, 40, 2)
    doc.recompute()
    place = side.place_of(item)
    expect((place - V(30, 10, 2)).Length < 1e-3, "the gate is now at %s" % (place,))
    sim.delete_item(item)
    sim.add_item(study, "load", molding.LOCATION, [(body, "Vertex1")])
    done = sim.solve(study, timeout=300)["molding"]
    expect(done["filled"] > 0.999, "from a corner: %s" % done["filled"])
    sim.add_item(study, "load", molding.LOCATION, [(body, "Edge5")], {"at": [0.25]})
    done = sim.solve(study, timeout=300)["molding"]
    expect(done["locations"] == 2, "%s gates, not 2" % done["locations"])


@case
def sizes(doc):
    """Thick, tiny and huge parts, a ball: an answer or a sentence, no crash."""
    for name, shape, height in (
        ("cube 30", Part.makeBox(30, 30, 30), 30),
        ("tiny plate", Part.makeBox(2, 2, 0.2), 0.2),
        ("huge plate", Part.makeBox(2000, 1000, 5), 5),
    ):
        study, body = study_of(doc, shape)
        for other in sim.design_bodies(doc):
            if other is not body:
                doc.removeObject(other.Name)
        locate(study, body, height, (1, 1, height))
        done = sim.solve(study, timeout=300)
        now = done["molding"]
        print("%s: %.1f s; %s" % (name, done["seconds"], " ".join(done["words"])))
        expect(math.isfinite(now["pressure"]) and now["mass"] > 0, "%s: %s" % (name, now))
        expect(
            not now["welds"],
            "%s: weld lines with one gate and no opening: %s" % (name, now["welds"]),
        )
        expect(now["chunky"] == (name == "cube 30"), "%s: too thick: %s" % (name, now["chunky"]))
        for old in sim.studies(doc):
            sim.delete_study(old)


@case
def stops(doc):
    """Cancelled on the way: nothing is left behind."""
    study, body = study_of(doc, Part.makeBox(200, 200, 3), size=5.0)
    locate(study, body, 3.0, (100, 100, 3))
    job = sim.Job(study)
    end = time.time() + 120
    while job.state == "running" and time.time() < end:
        job.poll()
        if job.stage == "solve" and job.message.startswith("Estimate: Filling"):
            job.cancel()
        time.sleep(0.01)
    expect(job.state == "cancelled", "cancelled: %s, %s" % (job.state, job.message))
    expect(sim.summary(study) is None or not sim.summary(study), "a cancelled solve left results")


def main():
    switch_on()
    only = os.environ.get("MOLDING_ONLY", "").split()
    count = 0
    print("| case | formula | Fission 180 | off |\n|---|---|---|---|")
    for function in CASES:
        if only and function.__name__ not in only:
            continue
        doc = App.newDocument("Molding")
        started = time.time()
        try:
            function(doc)
            count += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        print("(%s: %.1f s)" % (function.__name__, time.time() - started), flush=True)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nmolding done %d" % count, flush=True)
