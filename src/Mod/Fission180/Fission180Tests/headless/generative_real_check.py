# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design from the study to the body in the design with the real optimizer, mesher and Static Stress study (no
stand-ins), in real FreeCAD, no window. Prints "generative real BAD <what>" for every failed check and "generative real
done <n>" at the end. One outcome a run, on a coarse grid; run by
Fission180Tests/unit/test_generative_real_freecad.py:

    freecadcmd -c "from Fission180Tests.headless import generative_real_check as c; c.one('free')"

Two bosses 60 mm apart with a tool's room between them (generative_check.design): one bolted, the other pushed down and aside,
in aluminium, freely shaped, for a 3D print and for milling."""

import os
import sys
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import bodies, generative as gen, generative_core as core
from fission180 import simulation as sim
from Fission180Tests.headless import generative_check as gc

os.environ["FISSION180_GENERATIVE"] = "1"  # (what is still kept back is open here)

V = App.Vector
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("generative real %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


def studied(name="Real", aside=True, **settings):
    doc, left, right, away = gc.design(name)
    study = gen.create_study(doc, keep=[left, right], avoid=[away])
    gc.loaded(study, left, right)
    if aside:
        case = sim.add_load_case(study, "Aside")
        sim.add_item(study, "constraint", "fixed", [gc.hole(left)], None, None, case)
        sim.add_item(study, "load", "force", [gc.hole(right)], {"magnitude": 300.0, "direction": "vector", "vector": [0, 1, 0]}, None, case)
    gen.change_settings(study, dict({"detail": "draft", "materials": ["aluminium_6061"]}, **settings))
    return doc, study, left, right, away


def worked(study, limit=2200):
    start = time.time()
    run = gen.generate(study)
    said = [""]

    def tell():
        now = run.now.words if run.now is not None else ""
        if now != said[0]:
            said[0] = now
            print("  %5.1f s  %s" % (time.time() - start, now), flush=True)

    run.wait(limit, tell)
    for task in run.tasks:
        print("generative real task", core.way_text(task.wish["making"]), task.wish["goal"], task.state, task.words, "%.0f s" % (time.time() - start), flush=True)
    return run


def looked_at(study, row, away, keep):
    obj = study.Document.getObject(row["name"])
    shape = gen.solid_of(obj)
    print("generative real", {k: row.get(k) for k in ("title", "mass", "safety", "movement", "stress", "state", "why", "make")}, flush=True)
    check(shape.isValid() and len(shape.Solids) == 1 and shape.isClosed(), "%s: one valid closed solid" % row["title"], "%d faces" % len(shape.Faces))
    space = gen.Space(study, row["making"])  # (the free room in front of the bolts is another one for each way of making)
    thin = gen.strips(space, 0.1 * core.step_for(space.box, gen.settings(study)))
    check(not thin, "%s: no strip of a face in its space" % row["title"], thin[:4])
    inside = sum(s.common(shape).Volume for s in space.taken)
    check(inside < 1e-3, "%s: the avoided body and the holes are free" % row["title"], "%.2g mm3 inside" % inside)
    lacking = sum(s.cut(shape).Volume for s in space.keep)
    check(lacking < 1e-3 * sum(s.Volume for s in space.keep), "%s: the kept bodies are in it" % row["title"], "%.3g mm3 missing" % lacking)
    return obj


def put_into_the_design(doc, obj, kind, keep, away):
    before = [(b.Name, b.Shape.Volume, len(b.Shape.Faces)) for b in keep + [away]]
    start = time.time()
    try:
        body = gen.create(obj, kind)
    except gen.GenerativeError as exc:
        check(False, "a %s of %s" % (kind, obj.Label), str(exc))
        return None
    took = time.time() - start
    solid = bodies.global_shape(body)
    check(solid.isValid() and len(solid.Solids) == 1, "a %s of %s in the design" % (kind, obj.Label),
          "%.1f s, %.0f mm3 (the outcome: %.0f)" % (took, solid.Volume, gen.solid_of(obj).Volume))  # fmt: skip
    check(before == [(b.Name, b.Shape.Volume, len(b.Shape.Faces)) for b in keep + [away]], "the kept and avoided bodies are as they were")
    space = gen.Space(gen.studies(doc)[0], bodies.load_meta(obj, gen.OUT_PROP)["making"])
    inside = sum(s.common(solid).Volume for s in space.taken)
    lacking = sum(s.cut(solid).Volume for s in space.keep)
    check(inside < 1e-2 and lacking < 1e-2, "in the %s too the holes are free and the kept bodies whole" % kind, "%.3g %.3g" % (inside, lacking))
    check(abs(solid.Volume / gen.solid_of(obj).Volume - 1) < (0.001 if kind == "solid" else 0.08), "it weighs what the outcome does")
    name = body.Name
    doc.undo()
    check(doc.getObject(name) is None, "one Undo takes it away")
    doc.redo()
    check(doc.getObject(name) is not None and doc.getObject(name).Shape.isValid(), "Redo brings it back")
    return doc.getObject(name)


OUTCOMES = {
    # name: (ways of making, objectives, what is made of it)
    "small": ({"free": {"on": True}}, {"light": {"on": False, "safety": 1.2}, "stiff": {"on": True, "mass": 0.07}}, ("solid",)),
    "free": ({"free": {"on": True}}, {}, ("solid", "form")),
    "stiff": ({"free": {"on": True}}, {"light": {"on": False}, "stiff": {"on": True}}, ("solid", "form")),
    "gravity": ({"free": {"on": True}}, {"light": {"on": False}, "stiff": {"on": True}}, ("form",)),
    "print": ({"print": {"on": True, "up": ["+z"]}}, {}, ("solid", "form")),
    "mill": ({"mill": {"on": True, "ways": ["+z", "-z"], "tool": 6}}, {}, ("solid", "form")),
    "cut": ({"cut": {"on": True, "along": ["z"]}}, {}, ("solid", "form")),
    "pair": ({"free": {"on": True}, "print": {"on": True, "up": ["+z"]}}, {"light": {"on": False}, "stiff": {"on": True}}, ("form",)),
}
COARSE = 3500  # cubes: a try takes about a minute, and there are at most TRIES
TRIES = 6
SMALL = 1500  # cubes of the one that always runs: one weight and one load case, well above what is asked, and no form, so one search, one
# body and one Static Stress study


def _no_form(*_args):
    raise ValueError("no form in this test")


def one(name, cubes=None, **settings):
    ways, goals, kinds = OUTCOMES[name]
    cubes = cubes or (SMALL if name == "small" else COARSE)
    core.DETAILS["draft"], core.TRIES = cubes, TRIES
    doc, study, left, right, away = studied(name, name != "small", ways=dict({"free": {"on": False}}, **ways), **dict(goals, **settings))
    if name == "small":
        gen.ENGINE["form"] = _no_form
    if name == "gravity":  # (a load case with nothing but the part's own weight, a hundred times over)
        case = sim.add_load_case(study, "Own weight")
        sim.add_item(study, "constraint", "fixed", [gc.hole(left)], None, None, case)
        sim.set_case_gravity(study, case, {"on": True, "direction": [0, 0, -1], "g": 981000.0})
    run = worked(study)
    rows = gen.rows(study)
    if name == "gravity":
        own = [c for r in rows for c in r["cases"] if c["label"] == "Own weight"]
        check(len(own) == 1 and (own[0]["movement"] or 0) > 1e-4, "its own weight bends it, in a load case of its own", own)
    if name == "small":
        check([r["tries"] for r in rows] == [1] and "answers" in rows[0] and len(rows[0]["answers"]) == 1, "one body, one study", [(r["tries"], r["answers"]) for r in rows])
    check(len(rows) == len(run.tasks) == (2 if name == "pair" else 1), "every outcome is there", "%d of %d" % (len(rows), len(run.tasks)))
    if len(rows) > 1:
        best, why = core.reasons(rows)
        check(best is not None and why, "one of them is recommended", "%s: %s" % (best, why))
    for row in rows:
        obj = looked_at(study, row, away, [left, right])
        check(row["state"] == core.MEETS, "it holds what was asked", "%s: %s" % (row["state"], row["why"]))
        if row["making"]["way"] != core.FREE:
            check(row["make"]["level"] < 2, "it can be made so", row["make"]["words"])
        for kind in kinds:
            if kind == "form":  # (counted over all outcomes: not every body becomes one, but it says why and keeps its solid)
                why = gen.no_form(obj)
                print("generative form %s, %s: %s" % (name, row["title"], why or core.form_text(row)), flush=True)
                check(gen.solid_of(obj) is not None and (not why or "solid body" in why), "a form, or the reason and the solid", why)
                if why:
                    continue
            put_into_the_design(doc, obj, kind, [left, right], away)
    path = os.path.join(tempfile.mkdtemp(), "generative.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    facts = [[(r["title"], r["mass"], r["stale"]) for r in some] for some in (rows, gen.rows(gen.studies(doc)[0]))]
    check(facts[0] == facts[1] and not any(f[2] for f in facts[1]), "saved and opened again", "%.2f MB" % (os.path.getsize(path) / 1e6))
    keep = os.environ.get("FISSION180_GENERATIVE_KEEP")
    if keep:
        import shutil

        shutil.copy(path, keep)
    os.remove(path)
    print("generative real done %d" % _count[0], flush=True)


def reach():
    """The cutter's rule on the final surface (generative_mill): a block with an avoided square pocket and a slot narrower than
    the tool, straight through the mesher, with the rule and without."""
    import shutil

    import numpy as np

    from fission180 import generative_mill, shape_study_make, voxel_core

    def flat(shape):
        points, triangles = shape.tessellate(0.05)
        return np.array([tuple(p) for p in points]), np.array(triangles)

    pocket, keep = Part.makeBox(12, 12, 40, V(14, 9, -10)), Part.makeBox(6, 30, 12)
    shape = Part.makeBox(40, 30, 12).cut(pocket)
    grid = voxel_core.Grid((0, 0, 0), 1.0, (40, 30, 12))
    x, y, _z = np.meshgrid(*[np.arange(n) + 0.5 for n in grid.shape], indexing="ij")
    density = np.ones(grid.shape)
    density[((abs(x - 20) < 6) & (abs(y - 15) < 6)) | ((x > 30) & (abs(y - 15) < 2.1))] = 0.0
    making = {"way": core.MILL, "ways": ["+z", "-z"], "tool": 6.0, "depth": None}
    found = {}
    for rule in (None, generative_mill.Rule(making["ways"], 6.0, None, [flat(pocket)])):
        folder = tempfile.mkdtemp(prefix="Fission180-")
        try:
            made = shape_study_make.made(folder, grid, density, shape, [keep], rule=rule)
            solid = shape_study_make.read_solid(made["solid"])
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        found[rule is not None] = [core.makeability(*m, making, [flat(keep)])["share"] for m in ((made["points"], made["triangles"]), flat(solid))]
        check(solid.isValid() and solid.common(pocket).Volume < 0.1, "a sound solid, the avoided body free", "rule: %s" % (rule is not None))
    check(min(found[False]) > 0.03, "without the rule the cutter does not reach everything", found[False])
    check(max(found[True]) < 0.005, "with it, it does", found[True])
    cut, shares = {"way": core.CUT, "along": "z"}, []
    rough = density.copy()
    rough[8:12, 5:25, 7:] = 0.0  # (a step the optimizer would not leave: the outline's rule takes it away)
    for rule in (None, generative_mill.Outline("z")):
        folder = tempfile.mkdtemp(prefix="Fission180-")
        try:
            made = shape_study_make.made(folder, grid, rough, shape, [keep], rule=rule)
            solid = shape_study_make.read_solid(made["solid"])
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        shares.append([core.makeability(*m, cut, [flat(keep)])["share"] for m in ((made["points"], made["triangles"]), flat(solid))])
    check(min(shares[0]) > 0.01 > 0.002 > max(shares[1]), "one outline all through for a cut part, mesh and solid", shares)
    leaning = [f for f in solid.Faces if not isinstance(f.Surface, (Part.Plane, Part.Cylinder))]
    check(not leaning and len(solid.Faces) < 200, "its walls are flat or round, as a cutting machine wants them", len(solid.Faces))
    print("generative real done %d" % _count[0], flush=True)


def main():
    name = os.environ.get("FISSION180_GENERATIVE_OUTCOME") or "free"
    reach() if name == "reach" else one(name)
