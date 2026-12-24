# SPDX-License-Identifier: LGPL-2.1-or-later
"""What people do wrong with Modal, Buckling, Thermal and Thermal Stress studies, and what they do after
the solve: a symmetry plane that hides the lowest mode, a setting left over from another type, tiny
loads, a warm bolt, a material without a strength, a full disk, an edit, a configuration, two
studies solved side by side. A wrong number without a word is what each looks for. Real FreeCAD, no
window; run by unit/test_sim_studies_freecad.py.

Prints "mistakes BAD <what>" for what is wrong and "mistakes done <n>". MISTAKES_ONLY="name"."""

import os
import shutil
import time
import traceback

import FreeCAD as App
import Part

from fission180 import configurations
from fission180 import simulation as sim
from fission180 import simulation_core as core
from fission180 import simulation_studies_core as rules
from Fission180Tests.headless.sim_published_check import (
    body,
    hold,
    load,
    move,
    on,
    push,
    round_faces,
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
    print("\nmistakes BAD %s" % text, flush=True)


def close(what, found, wanted, percent=0.5):
    if not abs(found - wanted) <= abs(wanted) * percent / 100.0:
        bad("%s: %s, not %s" % (what, found, wanted))


def solve(study):
    return sim.solve(study, timeout=600)


def said(study, level=None):
    return [t for lv, t in sim.precheck(study) if level in (None, lv)]


def bar(doc, kind, size=10.0, **settings):
    part = body(doc, Part.makeBox(200, 20, 10))
    return part, study_of(doc, kind, [part], size, **settings)


@case
def symmetry_plane(doc):
    """Half a column hums twice as high and carries four times as much: both say why."""
    for kind, word in (("modal", "swings"), ("buckling", "folds")):
        part, study = bar(doc, kind)
        hold(study, on(part, "x", 0))
        if kind == "buckling":
            push(study, on(part, "x", 200), 1000, (-1, 0, 0))
        if said(study):
            bad("%s, the whole bar: %s" % (kind, said(study)))
        for how, options in (
            ("frictionless", {}),
            ("fixed", {"x": False, "y": False, "z": True}),
            ("displacement", {"x": None, "y": None, "z": 0.0}),
        ):
            cut = hold(study, on(part, "z", 0), how, **options)
            if not any(cut.Label in t and word in t for t in said(study, "warning")):
                bad("%s, %s as a symmetry plane: %s" % (kind, how, said(study)))
            sim.delete_item(cut)
        slide(study, on(part, "z", 0))
        if not any("whole part" in n for n in solve(study)["notes"]):
            bad("%s: the results do not say it" % kind)


@case
def left_over_setting(doc):
    """Remove rigid body modes (from the AI connector or an older setup) holds no free part."""
    _part, study = bar(doc, "modal")
    free = [r["hz"] for r in solve(study)["modes"]]
    sim.set_settings(study, {"remove_rigid": True})
    held = [r["hz"] for r in solve(study)["modes"]]
    if len(held) != len(free) or held[:6] != [0.0] * 6:
        bad("Remove rigid body modes in Modal: %s" % held)
    close("its first vibration", held[6], free[6])


@case
def tiny_loads(doc):
    """CalculiX reads 20 characters of a number: longer ones came in a million times too large."""
    part, study = bar(doc, "static_stress")
    hold(study, on(part, "x", 0))
    small = 7.682101638860643e-06  # (22 characters with its sign)
    item = load(study, "pressure", on(part, "x", 200), magnitude=small)
    close("a tiny pressure (N)", solve(study)["balance"]["reactions"][0], small * 200.0)
    sim.update_item(item, opts={"magnitude": -small})
    close("a tiny pull (N)", solve(study)["balance"]["reactions"][0], -small * 200.0)
    part, study = bar(doc, "buckling")
    hold(study, on(part, "x", 0))
    item = load(study, "pressure", on(part, "x", 200), magnitude=1.0)
    first = solve(study)["modes"][0]["factor"]
    part, twin = bar(doc, "buckling")
    hold(twin, on(part, "x", 0))
    push(twin, on(part, "x", 200), 200.0, (-1, 0, 0))
    close("a pressure buckles as its force does", first, solve(twin)["modes"][0]["factor"])
    sim.update_item(item, opts={"magnitude": small})
    close("a tiny pressure's factor", solve(study)["modes"][0]["factor"], first / small)


@case
def first_factor(doc):
    """A bar pushed sideways: among tiny loads CalculiX gives 112 as its first factor, not 72."""
    part, study = bar(doc, "buckling")
    hold(study, on(part, "x", 0))
    push(study, on(part, "x", 200), 1000, (0, 0, -1))
    done = solve(study)
    if any("TAKE CARE" in w for w in done["words"]):
        bad("sideways: %s" % done["words"])
    seen = done["modes"][0]["factor"]
    # (the same loads 1000 times larger: the same bar, 1000 times less)
    sim.update_item(sim.items(study, "load")[0], opts={"magnitude": 1e4})
    close("ten times the push", solve(study)["modes"][0]["factor"], seen / 10.0, 1.0)


def _plates(doc):
    """(two plates on each other with a hole through both, the picks of a bolt in it)"""
    hole = Part.makeCylinder(5, 20, V(20, 20, 0))
    low = body(doc, Part.makeBox(40, 40, 10).cut(hole), "Low")
    high = body(doc, Part.makeBox(40, 40, 10, V(0, 0, 10)).cut(hole), "High")

    def rim(part, z):
        return [
            (part, "Edge%d" % i)
            for i, e in enumerate(part.Shape.Edges, 1)
            if hasattr(e.Curve, "Radius") and abs(e.CenterOfMass.z - z) < 1e-6
        ]

    return low, high, rim(high, 20) + rim(low, 0)


@case
def bolt_moved_as_a_whole(doc):
    """A bolted pair pushed 0.1 mm to another place: its bolt feels nothing of it."""
    low, high, refs = _plates(doc)
    for subtype in ("nut", "rigid"):
        study = study_of(doc, "static_stress", [low, high], 8)
        foot = move(study, on(low, "z", 0), x=0.0, y=0.0, z=0.0)
        push(study, on(high, "z", 20), 100.0, (0, 0, -1))
        if subtype == "nut":
            options = {"preload": "axial", "force": 5000.0}
            sim.add_item(study, "constraint", "bolt_connector", refs, options, roles=["head", "nut"])
        else:
            sim.add_item(study, "constraint", "rigid_connector", refs, {}, roles=["anchor", "to"])
        seen = []
        for away in ((0.0, 0.0, 0.0), (0.05, -0.02, 0.1)):
            sim.update_item(foot, opts=dict(zip("xyz", away)))
            done = solve(study)
            pull = [b["axial"] for b in (done.get("bolts") or {}).values()]
            holds = done["balance"]["reactions"][2]
            seen.append(pull + [done["stats"]["von_mises"]["max"], holds])
        for still, moved in zip(*seen):
            close("%s, moved as a whole %s" % (subtype, seen), moved, still)


@case
def warm_bolt(doc):
    """A bolt of the plates' own growth keeps its tightening when all of it gets warm."""
    low, high, refs = _plates(doc)
    study = study_of(doc, "thermal_stress", [low, high], 8, stress_free=20.0)
    hot = load(study, "applied_temperature", [(low, ""), (high, "")], temperature=20.0)
    slide(study, on(low, "z", 0), on(low, "x", 0) + on(high, "x", 0))
    slide(study, on(low, "y", 0) + on(high, "y", 0))
    sim.set_contact(study, low, high, "sliding")
    options = {"preload": "axial", "force": 5000.0}
    sim.add_item(study, "constraint", "bolt_connector", refs, options, roles=["head", "nut"])
    cold = list(solve(study)["bolts"].values())[0]["axial"]
    close("a cold bolt's pull (N)", cold, 5000.0, 2.0)
    sim.update_item(hot, opts={"temperature": 120.0})
    done = solve(study)
    close("a warm bolt's pull (N)", list(done["bolts"].values())[0]["axial"], cold, 1.0)
    if not any("taken at 120 °C" in n for n in done["notes"]):
        bad("warm bolt: %s" % done["notes"])


@case
def remote_on_a_fine_face(doc):
    """A Remote on a face of some hundred nodes: many short equations in place of six long ones
    say the same to the last digit, and take seconds (3 mm elements: they took minutes)."""
    from fission180 import simulation_extras_core as xcore

    many = xcore.MANY_TIED

    def told(kind, size):
        part = body(doc, Part.makeCylinder(20, 20).cut(Part.makeCylinder(12, 20)))
        study = study_of(doc, kind, [part], size)
        hold(study, round_faces(part, 12), "remote", point=[0, 0, 0])
        if kind == "modal":
            load(study, "point_mass", on(part, "z", 20), mass=0.5, point=[5, 0, 40])
        elif kind == "thermal_stress":
            load(study, "applied_temperature", round_faces(part, 12), temperature=100.0)
            load(study, "applied_temperature", round_faces(part, 20), temperature=20.0)
        else:
            push(study, on(part, "z", 20), 1000.0, (0.3, 0, -1))
        done = solve(study)
        if done.get("modes"):
            return [r.get("hz", r.get("factor")) for r in done["modes"]][:2]
        found = done["stats"]
        out = [found["displacement"]["max"], found["von_mises"]["max"]]
        if kind == "static_stress":
            out += [done["balance"]["reactions"][0], done["balance"]["reactions"][2]]
        return out

    try:
        for kind in ("static_stress", "modal", "buckling", "thermal_stress"):
            xcore.MANY_TIED = 20
            short = told(kind, 7.0)
            xcore.MANY_TIED = 10**9
            for a, b in zip(short, told(kind, 7.0)):
                close("Remote, %s" % kind, a, b, 0.001)
    finally:
        xcore.MANY_TIED = many
    start = time.time()
    told("static_stress", 3.0)
    if time.time() - start > 60.0:
        bad("Remote on a fine face: %.0f s" % (time.time() - start))
    # a beam held only by a Remote on its finely meshed end: F L3 / (3 E I) at its tip, and more
    # sideways for a force beside its axis, which twists it
    beam = body(doc, Part.makeBox(300, 20, 20, V(0, -10, -10)))
    study = study_of(doc, "static_stress", [beam], 10.0)
    hold(study, on(beam, "x", 0), "remote", point=[0, 0, 0])
    sim.add_item(study, "mesh", "local", on(beam, "x", 0), {"size": 1.5})
    options = {"magnitude": 100.0, "vector": [0.0, 0.0, -1.0], "point": [300.0, 40.0, 0.0]}
    sim.add_item(study, "load", "remote_force", on(beam, "x", 300), options)
    solve(study)
    res = sim.results(study)
    tip = [(p, v) for p, v in zip(res.points, res.values("dz")) if abs(p.x - 300) < 1e-6]
    middle = [v for p, v in tip if abs(p.y) < 1e-6 and abs(p.z) < 1e-6]
    middle = middle or [sum(v for _p, v in tip) / len(tip)]
    inertia, shear = 20.0**4 / 12, 2e5 / 2.6
    close("its tip", -middle[0], 100 * 300**3 / (3 * 2e5 * inertia) + 1.2 * 3e4 / shear / 400, 1.0)

    def turned(x):
        """How far the section at x has turned about the beam (rad), from its two upright sides."""
        near_by = [(p, v) for p, v in zip(res.points, res.values("dz")) if abs(p.x - x) < 6]
        out = [v for p, v in near_by if abs(p.y + 10) < 1e-6]
        away = [v for p, v in near_by if abs(p.y - 10) < 1e-6]
        return (sum(out) / len(out) - sum(away) / len(away)) / 20.0

    found = (turned(250) - turned(50)) / 200.0
    close("its twist per mm", found, 100 * 40 / (shear * 0.1406 * 20**4), 3.0)


@case
def heat_through_a_bolt(doc):
    """Two plates that pass no heat to each other, joined by a steel bolt: k A / L of its shank."""
    low, high, refs = _plates(doc)
    study = study_of(doc, "thermal_stress", [low, high], 6, stress_free=20.0)
    sim.set_contact(study, low, high, "no_contact")
    hold(study, on(low, "y", 0) + on(high, "y", 0))
    load(study, "applied_temperature", on(high, "z", 20), temperature=120.0)
    if not any("nowhere to go" in t for t in said(study, "error")):
        bad("a plate apart: %s" % said(study))
    load(study, "applied_temperature", on(low, "z", 0), temperature=20.0)
    options = {"preload": "none"}
    sim.add_item(study, "constraint", "bolt_connector", refs, options, roles=["head", "nut"])
    paper = 50.0 * 3.14159265 * 25e-6 / 0.020
    done = solve(study)
    close("heat through a bolt (W)", done["heat"]["into"], paper * 100.0, 0.01)
    close("and out again (W)", done["heat"]["out"], paper * 100.0, 0.01)
    if not any("19.6 W flow through it, from its head to its nut" in n for n in done["notes"]):
        bad("a bolt's heat is not said: %s" % done["notes"])
    # (5 W into the upper plate, with the bolt as their only way out)
    sim.update_item(sim.items(study, "load")[0], suppressed=True)
    load(study, "heat_source", on(high, "z", 20), magnitude=5.0)
    if said(study, "error"):
        bad("a plate a bolt cools: %s" % said(study, "error"))
    done = solve(study)
    if not done["heat"]["ok"] or done["stats"]["temperature"]["max"] < 20.0 + 5.0 / paper:
        bad("5 W through a bolt: %s" % done["stats"]["temperature"])


@case
def coarse_walls(doc):
    """Elements far too long for thin walls: said before the solve, with a size that is good."""
    import re

    def coarse(shape, kind, size, holds, thin_walls=False):
        part = body(doc, shape)
        study = study_of(doc, kind, [part], size)
        sim.set_settings(study, {"mesh": {"thin_walls": thin_walls}})
        hold(study, holds(part))
        return part, study, [t for t in said(study) if "walls are" in t]

    box = Part.makeBox(120, 80, 40).cut(Part.makeBox(116, 76, 40, V(2, 2, 2)))
    top = lambda p: on(p, "z", 40)  # noqa: E731
    foot = lambda p: on(p, "x", 0)  # noqa: E731
    part, study, words = coarse(box, "static_stress", 12.0, top)
    if len(words) != 1 or "thin walls" not in words[0]:
        bad("a housing at 12 mm: %s" % words)
        return
    good = float(re.search(r"Size to ([\d.]+) mm", words[0]).group(1))
    push(study, on(part, "z", 0), 100.0, (0, 0, -1))
    moved = {}
    for size in (12.0, good, 3.0):
        sim.set_settings(study, {"mesh": {"size_mm": size}})
        if size < 12.0 and any("walls are" in t for t in said(study)):
            bad("a housing at %s mm: %s" % (size, said(study)))
        moved[size] = solve(study)["stats"]["displacement"]["max"]
    if moved[12.0] > 0.85 * moved[3.0]:
        bad("a housing at 12 mm is not that wrong: %s" % moved)
    close("a housing at the size it proposes", moved[good], moved[3.0], 5.0)
    if coarse(box, "static_stress", 12.0, top, True)[2]:
        bad("a housing whose elements follow its walls gets a warning")
    if "too high" not in " ".join(coarse(box, "modal", 12.0, top)[2]):
        bad("a housing's frequencies at 12 mm")
    strip, angle = Part.makeBox(200, 10, 2), Part.makeBox(150, 60, 3)
    for shape in (strip, angle, Part.makeBox(400, 10, 6)):
        if coarse(shape, "static_stress", 25.0, foot)[2]:
            bad("a strip that bends one way gets a warning")


@case
def no_strength(doc):
    """A Thermal Stress study says before the solve that there will be no safety factor."""
    part, study = bar(doc, "thermal_stress")
    hold(study, on(part, "x", 0))
    load(study, "applied_temperature", [(part, "")], temperature=60.0)
    if not any("no yield strength" in t for t in said(study, "warning")):
        bad("no strength: %s" % said(study))


@case
def never_settles(doc):
    """A gigawatt into a small bar: a sentence about the heat, not CalculiX's last words."""
    part, study = bar(doc, "thermal")
    load(study, "heat_source", on(part, "x", 0), magnitude=1e9)
    load(study, "convection", on(part, "x", 200), film=1e-9, ambient=20.0)
    try:
        solve(study)
        bad("a gigawatt was solved")
    except sim.SimulationError as exc:
        if str(exc) != rules.NOT_SETTLED:
            bad("a gigawatt: %s" % exc)


@case
def full_disk(doc):
    """No room for the solve's files: said so, and the last results stay."""
    part, study = bar(doc, "thermal")
    load(study, "applied_temperature", on(part, "x", 0), temperature=100.0)
    load(study, "convection", on(part, "x", 200), film=100.0, ambient=20.0)
    before, count, usage = solve(study), len(doc.Objects), shutil.disk_usage
    shutil.disk_usage = lambda path: usage(path)._replace(free=core.DISK_LEFT - 1)
    try:
        solve(study)
        bad("a full disk was not noticed")
    except sim.SimulationError as exc:
        if "disk is full" not in str(exc):
            bad("a full disk: %s" % exc)
    finally:
        shutil.disk_usage = usage
    if sim.summary(study) != before or sim.out_of_date(study) or len(doc.Objects) != count:
        bad("a full disk changed the study")


def _four(doc, part, size=10.0):
    out = []
    for kind in ("modal", "buckling", "thermal", "thermal_stress"):
        study = study_of(doc, kind, [part], size)
        if kind != "thermal":
            hold(study, on(part, "x", 0))
        if kind == "buckling":
            push(study, on(part, "x", 200), 1000, (-1, 0, 0))
        if "thermal" in kind:
            load(study, "applied_temperature", on(part, "x", 0), temperature=100.0)
            load(study, "convection", on(part, "x", 200), film=100.0, ambient=20.0)
        out.append(study)
    return out


def _numbers(study):
    done = sim.summary(study)
    if done.get("modes"):
        return [round(r.get("hz", r.get("factor")), 6) for r in done["modes"]]
    return {k: round(v["max"], 6) for k, v in done["stats"].items()}


@case
def side_by_side(doc):
    """Four studies of one part solved at once give what each gives alone."""
    studies = _four(doc, body(doc, Part.makeBox(200, 20, 10)))
    jobs = [sim.Job(s) for s in studies]
    end = time.time() + 300
    while any([job.poll() == "running" for job in jobs]) and time.time() < end:
        time.sleep(0.005)
    if [job.state for job in jobs] != ["done"] * 4:
        bad("side by side: %s" % [(job.state, job.message) for job in jobs])
        return
    together = [_numbers(s) for s in studies]
    if any(sim.out_of_date(s) for s in studies):
        bad("side by side: out of date")
    for study, was in zip(studies, together):
        solve(study)
        if _numbers(study) != was:
            bad("side by side, %s: %s, alone %s" % (study.Label, was, _numbers(study)))


@case
def configurations_and_edits(doc):
    """Another configuration makes all four out of date, the way back makes them right again."""
    part = body(doc, Part.makeBox(200, 20, 10))
    slot = doc.addObject("PartDesign::SubtractiveBox", "Slot")
    part.addObject(slot)
    slot.Length, slot.Width, slot.Height = 20, 30, 5
    slot.Placement = App.Placement(V(90, -5, 5), App.Rotation())
    part.Tip = slot
    doc.recompute()
    studies = _four(doc, part)
    for study in studies:
        solve(study)
    configurations.create(doc)
    wanted = [
        a["aspect"]
        for a in configurations.aspects(doc)
        if a["aspect"]["kind"] == "suppress" and a["aspect"]["object"] == slot.Name
    ]
    column = configurations.add_columns(doc, wanted)[0]
    first = configurations.load(doc)["active"]
    configurations.add_rows(doc)
    table = configurations.load(doc)
    plain = next(r["id"] for r in table["rows"] if r["id"] != first)
    configurations.set_cell(doc, plain, column, True)
    if any(sim.out_of_date(s) for s in studies):
        bad("a configuration table alone made a study out of date")
    configurations.activate(doc, plain)
    if not all(sim.out_of_date(s) for s in studies):
        bad("another configuration: %s" % [sim.out_of_date(s) for s in studies])
    configurations.activate(doc, first)
    if any(sim.out_of_date(s) for s in studies):
        bad("back again: %s" % [sim.out_of_date(s) for s in studies])


def main():
    done, only = 0, os.environ.get("MISTAKES_ONLY", "").split()
    for function in [f for f in CASES if not only or f.__name__ in only]:
        doc = App.newDocument("Mistakes")
        try:
            function(doc)
            done += 1
        except Exception:
            bad("%s: %s" % (function.__name__, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    tidy()
    print("\nmistakes done %d" % done, flush=True)
    os._exit(0)
