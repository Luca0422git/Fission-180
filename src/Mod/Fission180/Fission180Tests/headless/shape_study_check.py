# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization in real FreeCAD without a window (shape_setup, shape_study_check, shape_study):

    freecadcmd -c "from Fission180Tests.headless import shape_study_check; shape_study_check.main('bracket', 'body')"

main() runs all parts (PARTS; each a few minutes at most), main(names) or FISSION180_SHAPE_ONLY=names those only. Writes shape-study.json to FISSION180_HEADLESS_OUT. The numbers
it compares with come from statics and the beam formulas, not from the code."""

import copy
import json
import math
import os
import time
import traceback

from .sim_benchmarks import make_body, one_face

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print("%s %s %s" % ("ok  " if ok else "FAIL", name, detail), flush=True)


def keep_input(job, why):
    """What the body was to be made of, in a file, so that a refused or badly meshed one can be made again: its path."""
    import tempfile

    import numpy as np

    if job.grid is None or getattr(job, "found", None) is None:
        return ""
    folder = os.environ.get("FISSION180_HEADLESS_OUT") or tempfile.mkdtemp(prefix="shape-")
    path = os.path.join(folder, "%s-%d.npz" % (job.study.Document.Name, int(time.time())))
    found, body = job.found, getattr(job, "new", None)
    np.savez_compressed(path, why=why, origin=job.grid.origin, step=job.grid.step, density=found.density, share=found.part, solid=job.solid,
                        volume=job.setup.volume, part=job.text, kept=np.array(job.kept),
                        body=body.exportBrepToString() if body is not None else "")
    print("   kept for another try: %s (%s)" % (path, why), flush=True)
    return path


def solve(study):
    """Solves it for real and says what came out: shape_study.found()."""
    from fission180 import shape_study, shape_study_check, simulation as sim

    job = sim.Job(study)
    job.wait(1500)
    notes = (sim.summary(study) or {}).get("notes") or []
    other = shape_study_check.OTHER_SIZE.split("{size}")[0]
    if job.state != "done":
        keep_input(job, job.message)
    elif shape_study.found(study)["state"] == "unknown" or any(n.startswith(other) for n in notes):
        keep_input(job, "; ".join([shape_study.found(study)["text"]] + [n for n in notes if n.startswith(other)]))
    done = shape_study.found(study) if job.state == "done" else {}
    words = {k: done.get(k) for k in ("text", "doubt", "efficiency", "estimate", "advice", "facts", "cube", "cubes")}
    print("   solved: %s %s %s %s" % (job.state, job.message, job.timings, words), flush=True)
    print("   notes: %s" % sim.summary(study).get("notes"), flush=True)
    check("solved, and checked by CalculiX", bool(done) and "cases" in done["new"], done.get("text") or job.message)
    return done


def near(name, value, wanted, tol):
    """tol: relative."""
    off = abs(value - wanted) / max(abs(wanted), 1e-12)
    check(name, off <= tol, "%.6g, by hand %.6g (%.3g %%)" % (value, wanted, off * 100.0))


def new_doc(name="ShapeStudy"):
    import FreeCAD as App

    return App.newDocument(name)


def at(axis, value, tol=1e-6):
    return lambda f: abs(getattr(f.CenterOfMass, axis) - value) < tol and f.Surface.TypeId == "Part::GeomPlane"


def cantilever(doc, size=(100.0, 20.0, 10.0), force=100.0, kind="static_stress", down=(0, 0, -1)):
    """A bar held at x = 0 with a force on its other end: (body, study)."""
    import Part

    from fission180 import material, simulation as sim

    body = make_body(doc, Part.makeBox(*size), "Bar")
    material.assign(body, "steel")
    study = sim.create_study(doc, kind, None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 0.0)))])
    sim.add_item(study, "load", "force", [(body, one_face(body, at("x", size[0])))],
                 {"magnitude": force, "direction": "vector", "vector": list(down)})
    return body, study


# -- the forces on the cubes ------------------------------------------------------------------------------
def forces_on_cubes():
    """Every load and constraint on a grid of cubes, against statics."""
    import FreeCAD as App
    import numpy as np
    import Part

    from fission180 import shape_setup, simulation as sim, voxelize_core

    doc = new_doc()
    block = Part.makeBox(60, 40, 20)
    hole = Part.makeCylinder(6, 20, App.Vector(45, 20, 0))
    body = make_body(doc, block.cut(hole), "Lug")
    study = sim.create_study(doc, "static_stress", None, [body])
    left, right, top = (one_face(body, at(*w)) for w in (("x", 0.0), ("x", 60.0), ("z", 20.0)))
    bore = one_face(body, lambda f: "Cylinder" in f.Surface.TypeId)
    sim.add_item(study, "constraint", "fixed", [(body, left)])
    middle_top = np.array(tuple(body.Shape.getElement(top).CenterOfMass))
    wanted = {}  # label -> (force, moment about the origin)

    def load(kind, on, opts, force, moment):
        item = sim.add_item(study, "load", kind, [(body, on)], opts)
        wanted[item.Label] = (np.array(force, float), np.array(moment, float))

    area = body.Shape.getElement(top).Area
    load("force", right, {"magnitude": 300.0, "direction": "normal"}, (-300, 0, 0), np.cross((60, 20, 10), (-300, 0, 0)))
    load("force", top, {"magnitude": 50.0, "direction": "vector", "vector": [1, 2, 2]}, np.array((50, 100, 100)) / 3.0,
         np.cross(middle_top, np.array((50, 100, 100)) / 3.0))
    load("pressure", top, {"magnitude": 0.5}, (0, 0, -0.5 * area), np.cross(middle_top, (0, 0, -0.5 * area)))
    load("moment", right, {"magnitude": 2000.0, "direction": "vector", "vector": [0, 0, 1]}, (0, 0, 0), (0, 0, 2000))
    load("remote_force", right, {"magnitude": 10.0, "vector": [0, 0, -1], "point": [160.0, 20.0, 10.0]}, (0, 0, -10),
         np.cross((160, 20, 10), (0, 0, -10)))
    load("bearing", bore, {"magnitude": 80.0, "vector": [1, 0, 0]}, (80, 0, 0), np.cross((45, 20, 10), (80, 0, 0)))
    # water 1000 kg/m3 to the brim of the block, on its right side: rho g b H2 / 2 at a third of the height
    push = 1e-12 * 1000 * 9806.65 * 40 * 20**2 / 2
    load("hydrostatic", right, {"magnitude": 1000.0, "vector": [0, 0, -1], "point": [0, 0, 20.0]}, (-push, 0, 0),
         np.cross((60, 20, 20 / 3.0), (-push, 0, 0)))
    edge = next("Edge%d" % i for i, e in enumerate(body.Shape.Edges, 1)
                if (e.CenterOfMass - App.Vector(60, 20, 20)).Length < 1e-6)
    load("force", edge, {"magnitude": 7.0, "direction": "vector", "vector": [0, 0, 1]}, (0, 0, 7), np.cross((60, 20, 20), (0, 0, 7)))
    for turned in (False, True):
        setup = shape_setup.setup_of(study, step=1.0)
        if turned:  # (the grid's own axes askew: the same forces in them)
            a = math.radians(30)
            setup.frame = [[math.cos(a), math.sin(a), 0.0], [-math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]]
        shape = setup.local_shape()
        points, triangles = shape.tessellate(0.05)
        grid, filled = voxelize_core.voxelize([tuple(p) for p in points], triangles, 2.0)
        solid = filled >= 0.5
        snap = shape_setup.score.Snapper(grid, solid)
        back = np.asarray(setup.frame)
        inside = np.zeros(grid.node_count, bool)
        inside[np.flatnonzero(grid.touched(solid).ravel())] = True
        for push_ in setup.cases[0]["pushes"]:
            nodes, forces = snap.forces(setup.local(push_["points"]), setup.local(push_["forces"]))
            force, moment = wanted[push_["label"]]
            places = snap.place(nodes) @ back
            forces = forces @ back
            size = max(np.linalg.norm(force), 1.0)
            off = np.linalg.norm(forces.sum(0) - force) / size
            turn = np.linalg.norm(np.cross(places, forces).sum(0) - moment) / max(np.linalg.norm(moment), 60.0 * size)
            name = "%s%s" % (push_["label"], " (askew)" if turned else "")
            check(name + ": force and moment", off < 2e-3 and turn < 2e-3 and inside[nodes].all(),
                  "off by %.2g and %.2g, %d corners" % (off, turn, len(nodes)))
        case = shape_setup.cases_of(setup, grid, solid)[0]
        held = snap.place(case.held) @ back
        check("held corners lie on the held face%s" % (" (askew)" if turned else ""),
              len(held) and np.abs(held[:, 0]).max() <= 1.51, "%d corners, off by %.3g mm" % (len(held), np.abs(held[:, 0]).max()))
    App.closeDocument(doc.Name)


def frames():
    """A part that stands askew is turned straight."""
    import FreeCAD as App
    import numpy as np
    import Part

    from fission180 import shape_setup

    box = Part.makeBox(30, 20, 10)
    check("a straight part keeps the design's axes", shape_setup.frame_of(box) == shape_setup.STRAIGHT)
    box.rotate(App.Vector(), App.Vector(1, 2, 3), 35)
    frame = np.array(shape_setup.frame_of(box))
    check("the axes of a turned part are square", np.allclose(frame @ frame.T, np.eye(3)) and np.linalg.det(frame) > 0.99)
    setup = shape_setup.Setup()
    setup.shape, setup.frame = box, frame.tolist()
    sides = setup.local_shape().BoundBox
    check("turned straight, its box is the box", sorted(round(v, 4) for v in (sides.XLength, sides.YLength, sides.ZLength))
          == [10, 20, 30], sides)
    there = setup.local_shape().copy()
    there = there.transformed(setup.placement().toMatrix())
    check("and back", (there.CenterOfMass - box.CenterOfMass).Length < 1e-9)


# -- the check --------------------------------------------------------------------------------------------
def the_check():
    """The check of a plain bar against the beam formulas, and against the same study made by hand."""
    import FreeCAD as App

    from fission180 import shape_study_core as score

    from fission180 import refind, shape_setup, shape_study_check, simulation as sim

    doc = new_doc()
    body, study = cantilever(doc)
    before = [o.Name for o in doc.Objects]
    setup = shape_setup.setup_of(study)
    kept = [id(p) for p in refind.pools_now()], set(sim._MEASURED), set(sim._LOCAL_SHAPES)
    found = shape_study_check.check_part(setup.shape, setup)
    now = [id(p) for p in refind.pools_now()], set(sim._MEASURED), set(sim._LOCAL_SHAPES)
    check("no copy of the checked body stays in memory (0.3 GB for each check of a big one)", now == kept and bool(kept[0]),
          [len(k) for k in now + kept])
    e, inertia = setup.material["youngs_mpa"], 20 * 10**3 / 12.0
    near("bar: how far its end moves", found["movement"], 100 * 100**3 / (3 * e * inertia), 0.03)
    near("bar: its weight", found["mass"], 100 * 20 * 10 * 1e-9 * setup.material["density"], 1e-9)
    check("nothing is left behind", [o.Name for o in doc.Objects] == before and len(App.listDocuments()) == 1
          and App.ActiveDocument is doc, App.listDocuments().keys())
    rims = shape_study_check.rims(body.Shape, setup, sim._global_size(study, body.Shape))
    solved = []
    for part in (2.0, 1.0):  # (the check's own finer elements where the hold stops)
        for item in sim.items(study, "mesh"):
            sim.delete_item(item)
        shape_study_check.refine(study, body, rims, part)
        sim.solve(study)
        solved.append(shape_study_check.measured(study, rims))
    by_hand = shape_study_check.judged(solved[1], solved[0], None, rims)
    near("the check is the study made by hand (but for the mesher's second pass)", found["stress"], by_hand["stress"], 0.005)
    near("... and its safety factor", found["safety"], by_hand["safety"], 0.005)
    # hardly loaded: the true factor, which the study caps
    tiny = next(i for i in sim.items(study, "load"))
    sim.update_item(tiny, opts={"magnitude": 0.1})
    sim.solve(study)
    faint = shape_study_check.measured(study, rims)[0]["away"]
    check("a safety factor above the study's 15 is known", abs(faint["safety"] / (1000.0 * solved[1][0]["away"]["safety"]) - 1.0) < 0.01, (faint, solved[1][0]["away"]))
    check("... and shown as 15", shape_study_check.judged([dict(solved[1][0], away=faint, rims={})])["safety"] == 15.0)
    sim.update_item(tiny, opts={"magnitude": 100.0})
    # a hole in the middle: faces are other names, the same loads
    import Part

    drilled = body.Shape.cut(Part.makeCylinder(3, 10, App.Vector(50, 10, 0)))
    found2 = shape_study_check.check_part(drilled, setup)
    check("a part with a hole moves a bit more", 1.0 < found2["movement"] / found["movement"] < 1.1,
          found2["movement"] / found["movement"])
    try:
        shape_study_check.check_part(body.Shape.cut(Part.makeBox(5, 20, 10)), setup)
        check("a part without its held face is refused", False)
    except sim.SimulationError as exc:
        check("a part without its held face is refused", "Fixed" in str(exc), exc)
    one = shape_study_check.Check(setup.shape, setup)
    one.poll(), one.poll(), one.cancel()
    check("cancelled: nothing left", one.state == "cancelled" and len(App.listDocuments()) == 1, one.message)
    read, shape_study_check.READ = shape_study_check.READ, 1e-4  # (one step of it at a time)
    try:
        one = shape_study_check.Check(setup.shape, setup)
        while one.poll() == "running" and one.reading is None:
            if one.busy is not None:
                one.busy.join(0.05)
        looking = one.message
        one.cancel()
    finally:
        shape_study_check.READ = read
    check("cancelled while it looks for the weakest place: nothing left", looking == "Looking for the weakest place" and one.state == "cancelled"
          and one.result is None and one.reading is None and len(App.listDocuments()) == 1, (looking, one.state, one.message))
    mesher_that_never_ends(setup, found)
    too_big_for_this_computer(setup, found)
    creases_beside_the_limit(setup, found)

    # the mesher refuses a free-formed body (2026-12-23, a bracket): other element sizes are tried, and it is said
    real, asked = sim.Job, []

    def refusing(times):
        class Refusing(real):
            def poll(self):
                if len(asked) < times and not getattr(self, "said", False):
                    self.said = True
                    asked.append(sim.settings(self.study)["mesh"]["size_mm"])
                    self.message = "Gmsh could not mesh some faces of Body."
                return "failed" if getattr(self, "said", False) else super().poll()

        del asked[:]
        return Refusing

    try:
        sim.Job = refusing(1)
        other = shape_study_check.check_part(setup.shape, setup)
        check("refused once: done with smaller elements, and said", asked == [0.0] and abs(other["element"] / other["usual"] - 0.85) < 1e-6
              and any("could not be meshed with elements of" in n for n in other["notes"]), (asked, other["notes"], other["nodes"]))
        near("... with the same answer", other["movement"], found["movement"], 0.01)
        sim.Job = refusing(4)
        last = shape_study_check.check_part(setup.shape, setup)
        check("refused four times: done without evening out the elements, and said", len(asked) == 4 and shape_study_check.UNEVEN in last["notes"], (asked, last["notes"]))
        sim.Job = refusing(5)
        try:
            shape_study_check.check_part(setup.shape, setup)
            check("refused five times: no number", False)
        except sim.SimulationError as exc:
            check("refused five times: no number, four sizes named", len(asked) == 5 and asked[2] < asked[1] < asked[3]
                  and "bad spot" in str(exc) and "Gmsh" not in str(exc), (asked, exc))
    finally:
        sim.Job = real
    # a peak on an element without height: meshed again; still flat: the higher stress of the two, and it is said
    real, passes = shape_study_check.measuring, []

    def flattened(times):
        def measuring(study, held=(), skin_of=None, asked=None):
            mesh = next(o for o in study.Document.Objects if "OptimizeNetgen" in o.PropertiesList)
            passes.append((round(sim.settings(study)["mesh"]["size_mm"], 2), mesh.OptimizeNetgen))
            rows = yield from real(study, held, skin_of, asked)
            for row in rows if passes[-1][0] == 0 or times > 1 else ():
                for place in [row["away"], *row["rims"].values()]:
                    place["even"] = 1e-5
            return rows

        del passes[:]
        return measuring

    try:
        for times in (1, 2):
            shape_study_check.measuring = flattened(times)
            again = shape_study_check.check_part(setup.shape, setup)
            said = [n for n in again["notes"] if "next to no height" in n]
            check("a peak on a flat element, %s: meshed again with smaller elements, both sizes solved twice, with the second pass" %
                  ("then on a good one" if times == 1 else "again"), [p[0] for p in passes] == [0.0, 0.0, 8.71, 8.71] and all(p[1] for p in passes), passes)
            check("... %s" % ("the new number counts, nothing is said" if times == 1 else "the higher stress counts, and it is said"),
                  len(said) == times - 1 and (times == 1 or again["stress"] >= found["stress"] * 0.999), (again["stress"], found["stress"], again["notes"]))
    finally:
        shape_study_check.measuring = real
    # the finer check: really finer where the numbers come from, or no answer (2026-12-24: the same 79,892 nodes twice)
    size = score.FINER * found["usual"]
    finer = shape_study_check.check_part(setup.shape, setup, size, like=found)
    check("a finer check has elements half as long at the deciding place", finer["nodes"] > 1.1 * found["nodes"], (finer["nodes"], found["nodes"]))
    near("... and the same answer", finer["stress"], found["stress"], 0.05)
    finer_mesh, shape_study_check.finer_mesh = shape_study_check.finer_mesh, lambda like, size, *_a, **_k: (size, [], None)
    try:
        shape_study_check.check_part(setup.shape, setup, size, like=found)
        check("a mesh that a smaller element size does not change is no second check", False)
    except sim.SimulationError as exc:
        check("a mesh that a smaller element size does not change is no second check", str(exc) == shape_study_check.NOT_FINER, exc)
    finally:
        shape_study_check.finer_mesh = finer_mesh
    # (the editable form of a part: three solves of the same 162,198 nodes, half an hour for nothing, 2026-12-24)
    solved, solving, same = [], sim.Job._stage_input, copy.copy(found)
    sim.Job._stage_input = lambda self: solved.append(self._plain.node_count) or solving(self)
    shape_study_check.finer_mesh = lambda like, size, *_a, **_k: (size, [], None)
    try:
        for turn in ("another mesh", "the same mesh"):
            del solved[:]
            try:
                shape_study_check.check_part(setup.shape, setup, size, like=same)
                said = ""
            except sim.SimulationError as exc:
                said = str(exc)
            check("%s: %s" % (turn, "solved once, and not again when the next one is no other" if turn[0] == "a" else "not solved again, and it says why"),
                  len(solved) == 1 and said == shape_study_check.NOT_FINER if turn[0] == "a" else not solved and said == shape_study_check.NOT_FINER, (solved, said))
            same["nodes"] = (solved or [0])[0]
    finally:
        shape_study_check.finer_mesh, sim.Job._stage_input = finer_mesh, solving
    check("an ordinary study is meshed as ever", not any(o.OptimizeNetgen for o in doc.Objects if "OptimizeNetgen" in o.PropertiesList))
    check("nothing is left behind by the tries", len(App.listDocuments()) == 1, App.listDocuments().keys())

    # sharp inside corners
    sharp, _study, _loads = l_bracket(doc, 500.0, 175.0, sharp=True)
    smooth, _study, _loads = l_bracket(doc, 500.0, 175.0)
    corner = shape_study_check.inside_corner
    check("the L's inside edge is one, its ends too", corner(sharp.Shape, [20, 10.98, 20]) and corner(sharp.Shape, [20, 0, 20]))
    for words, shape, at in (("a flat face", sharp.Shape, [40, 20, 20]), ("an outside edge", sharp.Shape, [80, 20, 20]),
                             ("a bolt hole's rim", sharp.Shape, [20, 10, 31.5]), ("a fillet", smooth.Shape, [28, 20, 20]),
                             ("nowhere", sharp.Shape, None)):
        check("%s is not" % words, not corner(shape, at), at)
    App.closeDocument(doc.Name)


def mesher_that_never_ends(setup, found):
    """2026-12-24: Gmsh went round for ever on a closed spline face. It is stopped, the body meshed another way, and then given up."""
    import shutil
    import stat
    import tempfile

    import FreeCAD as App

    from fission180 import shape_study_check, shape_study_core as score, simulation as sim

    if os.name == "nt":  # (the stand-in is a shell script)
        return
    now, ways, waits, binary, meshed = [0.0], [], [], sim._binary, sim._write_fields
    folder = tempfile.mkdtemp()
    never = os.path.join(folder, "never")
    with open(never, "w", encoding="utf-8") as handle:
        handle.write("#!/bin/sh\nexec sleep 3600\n")
    os.chmod(never, os.stat(never).st_mode | stat.S_IXUSR)

    def written(path, *args):
        with open(path, encoding="utf-8") as handle:
            ways.append(next(line.split("=")[1].strip(" ;\n") for line in handle if line.startswith("Mesh.Algorithm =")))
        return meshed(path, *args)

    def run(times, like=None, before=1.0):
        """The Check, whose first `times` meshers never end; the clock moves on only while one of those is at work."""
        del ways[:], waits[:]
        sim._binary = lambda name: never if name == "gmsh" and len(ways) < times else binary(name)
        one = shape_study_check.Check(setup.shape, setup, score.FINER * found["usual"] if like else 0.0, like)
        one.meshing = before
        seen = None
        while one.poll() == "running":
            process = getattr(one.job, "_process", None)
            if process is not None and process.args[0] == never:
                if process is not seen:
                    seen = process
                    waits.append([process, now[0], 0.0])
                now[0] += 50.0
                waits[-1][2] = now[0] - waits[-1][1]
            elif one.busy is not None:
                one.busy.join(0.05)
        return one

    clock = shape_study_check.clock
    try:
        sim._write_fields, shape_study_check.clock = written, lambda: now[0]
        one = run(1)
        ended = [w[0].poll() is not None for w in waits]
        check("a mesher that never ends is stopped after ten minutes, and the body meshed another way", one.state == "done" and ways[:2] == ["2", "6"]
              and ended == [True] and 600 <= waits[0][2] <= 750, (one.state, one.message, ways, ended, [w[1:] for w in waits]))
        near("... with the same answer", (one.result or {}).get("movement") or 0.0, found["movement"], 0.01)
        check("... and the next mesh of this body goes that way at once", one.result is not None and one.result.other_way)
        one = run(1, before=100.0)
        check("where the mesh before took long, it gets twenty times that", 2000 <= waits[0][2] <= 2150, [w[1:] for w in waits])
        one = run(9)
        check("stuck twice: no number, a sentence, nothing left", one.state == "failed" and one.message == shape_study_check.HUNG and one.result is None
              and len(waits) == 2 and all(w[0].poll() is not None for w in waits) and len(App.listDocuments()) == 1, (one.state, one.message, ways))
        one = run(9, like=found)
        check("the finer mesh stuck twice: no second answer", one.state == "failed" and one.message == shape_study_check.HUNG, (one.state, one.message))
        one = run(0)
        check("a mesher that ends is left alone", one.state == "done" and set(ways) == {"2"} and not waits, (one.state, ways))
    finally:
        sim._binary, sim._write_fields, shape_study_check.clock = binary, meshed, clock
        shutil.rmtree(folder, ignore_errors=True)


def creases_beside_the_limit(setup, found):
    """Which creases with too long elements get shorter ones on the next mesh, and the mesh after the last planned one, which is for them
    alone: a crease at 1.88, 1.95, 2.1 and 2.3 times what is asked."""
    import copy

    from fission180 import shape_study_check as checking, shape_study_core as score

    places = {least: [([x, 10.0, 10.0], 3.0)] for x, least in ((20.0, 1.88), (35.0, 1.95), (50.0, 2.1), (65.0, 2.3))}
    rows = [{"id": c["id"], "close": [], "blind": [(2.0 * least, (least,), spots) for least, spots in places.items()]} for c in found["cases"]]
    close, weak, must = checking.near(rows, found, 2.0)
    check("creases at 1.88, 1.95 and 2.1 times: the next mesh sees them, one at 2.3 is let be; only the first decides",
          (close, weak, must) == ([], [places[1.88], places[1.95], places[2.1]], 1), (close, weak, must))

    like = copy.copy(found)
    like["element"], like.weak, like.must, like.number, like.spots = 0.0, weak, must, score.MESHES, [[80.0, 10.0, 5.0, 3.0, 1.2]]
    one = checking.Check(setup.shape, setup, 0.6 * found["usual"], like)
    one.poll()
    spots = json.loads(getattr(one.job.study, checking.SPOTS_PROP)) if one.job else []
    one.cancel()
    check("the mesh after the last planned one: the same elements everywhere, shorter ones at those creases, and the earlier places kept",
          one.last and not one.element_size and sorted(s[0] for s in spots) == [20.0, 35.0, 50.0, 80.0], (one.message, one.element_size, spots))
    kept = checking.MOST_NODES
    checking.MOST_NODES = 100
    try:
        one = checking.Check(setup.shape, setup, 0.0, like)
        one.poll()
    finally:
        checking.MOST_NODES = kept
    check("no room for the crease that decides: no such mesh, and why", one.state == "failed" and one.message == score.TOO_MANY, (one.state, one.message))


def too_big_for_this_computer(setup, found):
    """2026-12-24: a finer mesh of 252,809 nodes, whose solver was ended for want of memory. It has a size now, and what the computer cannot
    do is amber, with the reason."""
    import copy
    import shutil
    import stat
    import tempfile

    from fission180 import shape_study_check as checking, shape_study_core as score, simulation as sim

    size, like, starts = score.FINER * found["usual"], copy.copy(found), []
    edge = like.sizes.at([[50, 10, 5]])[0]
    like.weak = [[([x, 10.0, 10.0], 0.4 * edge)] for x in (20.0, 35.0, 50.0, 65.0, 80.0)]  # (five creases, the weakest first)
    kept = {n: getattr(checking, n) for n in ("MOST_NODES", "OVER_NODES", "free_memory")}
    binary = sim._binary

    def run(weak=True, **now):
        """(the Check, stopped when its finer mesh is about to be solved; how many nodes that has; the places that are finer in it)."""
        for name, value in dict(kept, **now).items():
            setattr(checking, name, value)
        one, nodes, spots = checking.Check(setup.shape, setup, size, like if weak else found), 0, []
        while one.poll() == "running":
            if getattr(one.job, "stage", "") == "solve" and sim._binary is binary:
                nodes, spots = one.job.mesh_info["nodes"], json.loads(getattr(one.job.study, checking.SPOTS_PROP))
                one.cancel()
            elif one.busy is not None:
                one.busy.join(0.02)
        return one, nodes, spots

    folder = tempfile.mkdtemp()
    try:
        whole, nodes, every = run()
        plain, base, none = run(weak=False)
        check("there is room: every crease gets shorter ones", nodes and len(every) == len(none) + 5, (whole.state, whole.message, len(every), len(none)))
        check("... and the mesh has about as many nodes as it was planned for", 0.6 < nodes / whole.planned < 1.6, (nodes, whole.planned))
        # what goes first when there is room for less and less: the finer elements everywhere else, then the strongest creases, then the places near
        # the highest stress; the place that decides never does
        size_, _spots, most = checking.finer_mesh(like, size, most=math.inf)
        first, steps = [list(at) for at, _edge in checking.deciding(like)], []
        while most and len(steps) < 200:
            try:
                size_, spots, count = checking.finer_mesh(like, size, most=most)
            except checking.SimulationError as exc:
                most, said = 0, str(exc)
            else:
                here = [s[0] for s in spots if s[1:3] == [10.0, 10.0]]
                steps.append((size_ == size, here, len(spots), count <= most, [s[:3] for s in spots[:len(first)]] == first))
                most = 0.97 * count
        creases = [row[1] for row in steps]
        check("room for less and less: the elements everywhere else, then the creases, the weakest last, never the place that decides", steps[0][:2] == (True, [20.0, 35.0, 50.0, 65.0, 80.0])
              and [row[0] for row in steps] == sorted((row[0] for row in steps), reverse=True) and not steps[-1][0] and [20.0] in creases
              and all(c == creases[0][:len(c)] for c in creases) and all(row[3] and row[4] for row in steps) and said == score.TOO_MANY, steps)
        less, fewer, some = run(OVER_NODES=0.97 * nodes, MOST_NODES=max(nodes, whole.planned))
        check("the mesh comes out too big: once more with less, and that one is solved", less.made_again and 0 < fewer <= 0.97 * nodes, (less.state, less.message, less.most, len(some)))
        less, fewer, some = run(OVER_NODES=1000)
        check("still too big: it is not solved, and why", not fewer and less.state == "failed" and less.message == score.TOO_MANY, (less.state, less.message))
        less, fewer, some = run(weak=False, OVER_NODES=0.97 * base)
        check("... without a single weak crease too", less.made_again and 0 < fewer <= 0.97 * base, (less.state, less.message, fewer, base))
        one = checking.Check(setup.shape, setup)
        checking.OVER_NODES = 1000
        one.wait()
        check("the first mesh of a body has the same end", one.made_again and one.state == "failed" and one.message == score.TOO_MANY, (one.state, one.message))
        small, _nodes, _spots = run(free_memory=lambda: 0.5)
        check("not enough free memory: no finer mesh, and how much it needs", small.state == "failed" and "enough free memory for a finer look" in small.message
              and ", 0.5 GB are free" in small.message and small.job is None, small.message)
        state, text = score.verdict(score.together([dict(found, safety=2.2, surely=2.2)], 2.0, 0.0, small.message), 2.0)
        check("... amber, and it says so", state == score.UNKNOWN and "a finer mesh: this computer hasn't enough free memory" in text, (state, text))
        check("nobody knows how much is free: it is tried", run(free_memory=lambda: None)[1] == nodes)
        if os.name != "nt":  # (the stand-in is a shell script)
            for name, last in (("killed", "kill -9 $$"), ("said", "echo '*ERROR in u_malloc: memory allocation failed'; exit 201")):
                path = os.path.join(folder, name)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("#!/bin/sh\necho x >> %s/starts\n%s\n" % (folder, last))
                os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
                sim._binary = lambda program, path=path: path if program == "ccx" else binary(program)
                died, _nodes, _spots = run()
                with open(os.path.join(folder, "starts"), encoding="utf-8") as handle:
                    starts.append(len(handle.read().split()))
                check("the solver dies for want of memory (%s): not again, and the reason" % name, died.state == "failed" and starts[-1] == len(starts)
                      and "enough free memory to solve it (it ran out with a mesh of %d nodes)" % nodes in died.message, (died.message, starts))
    finally:
        sim._binary = binary
        for name, value in kept.items():
            setattr(checking, name, value)
        shutil.rmtree(folder, ignore_errors=True)
    check("the computer's free memory is known here", score.free_memory() is None or 0.05 < score.free_memory() < 10000.0, score.free_memory())


# -- the study with stand-ins for the engine and the mesher -------------------------------------------------
def odd():
    """What people ask that no example has: the planes of a part whose kept areas are all on one side, notes and shapes that miss
    what was asked, everything kept, a support that is not on the part. (No shape is worked out.)"""
    import FreeCAD as App
    import numpy as np
    import Part

    from fission180 import material, shape_study, simulation as sim

    doc = new_doc("ShapeOdd")
    body = make_body(doc, Part.makeBox(100, 20, 10, App.Vector(30, -7, 4)), "Bar")
    beside = make_body(doc, Part.makeBox(20, 20, 10, App.Vector(0, 100, 0)), "Beside")
    material.assign(body, "steel")
    study = sim.create_study(doc, "shape_optimization", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 30.0)))])
    sim.add_item(study, "load", "force", [(body, one_face(body, at("x", 130.0)))], {"magnitude": 100.0, "direction": "vector", "vector": [0, 0, -1]})
    top = next("Edge%d" % i for i, e in enumerate(body.Shape.Edges, 1) if e.CenterOfMass.z > 13.9 and e.CenterOfMass.x == 80)
    shape_study.add_region(study, [(body, top)], {"shape": "sphere", "radius": 6.0})  # (on one side of the middle)
    shape_study.set_criteria(study, {"percent": 60.0, "safety": 1.5, "mirror": [False, True, True]})
    with StandIns() as fake:
        sim.solve(study)
    check("the symmetry planes are the part's middle, as they are drawn", max(abs(a - b) for a, b in zip(fake.asked[0].planes, (80, 3, 9))) < 1e-6,
          fake.asked[0].planes)

    def missed(problem, options, progress):
        found = fake.optimize(problem, options, progress)
        found.met, found.notes = False, ["One said by the engine.", "And 7 mm of another."]
        return found

    with StandIns() as fake:
        shape_study.optimize = missed
        sim.solve(study)
    done, notes = shape_study.found(study), sim.summary(study)["notes"]
    check("a shape that misses what was asked for says so, with every note", done["state"] == "good" and done["text"].startswith("The shape is not all it was to be")
          and {"One said by the engine.", "And 7 mm of another."} <= set(notes), (done["text"], notes))

    with StandIns():
        job = sim.Job(study)
        job.wait(100)
    before = shape_study.found(study)
    again = np.load(keep_input(job, "a try"))
    check("what a body is made of can be kept for another try", (again["density"] == job.found.density).all() and len(str(again["part"])) > 1000
          and len(again["kept"]) == 2, {k: again[k].shape for k in again.files})

    def refused(what, words):
        job = sim.Job(study)
        with StandIns():
            job.wait(100)
        check("%s: said, and the last result stays" % what, job.state == "failed" and words in job.message
              and shape_study.found(study) == before, (job.state, job.message))

    everything = shape_study.add_region(study, [(body, top)], {"shape": "box", "sizes": [400.0, 400.0, 400.0]})
    refused("everything kept", "Nothing is left to take away")
    everything.Suppressed = True
    sim.add_item(study, "constraint", "fixed", [(beside, one_face(beside, at("z", 10.0)))])
    refused("a support that is not on the part", "is not on a face, edge or corner of the study's body")
    App.closeDocument(doc.Name)


def the_review():
    """What the review of 2026-12-24 found, each as it was found: results that stay true or say that they are not, a second try
    that fails, small regions, what a check is held to, and what is said. (Shapes that stand in, checks that are real.)"""
    import tempfile

    import FreeCAD as App
    import Part

    from fission180 import (material, shape_study, shape_study_body, shape_study_check, simulation as sim, simulation_core as core, simulation_studies_core,
                            simulation_results, simulation_studies_core as rules, voxel_core)
    from fission180 import shape_study_core as score
    from fission180.ai import executor, headless

    host = headless.HeadlessHost()
    engine = shape_study.optimize

    def call(tool, **args):
        answer = executor.run(tool, args, host)
        return bool(answer.get("is_error")), answer["text"]

    def fresh(whole_design=False, **criteria):
        doc = new_doc("ShapeReview")
        doc.UndoMode = 1
        body, study = cantilever(doc, kind="shape_optimization")
        if whole_design:
            study.SimBodies = []
        shape_study.set_criteria(study, dict({"percent": 60.0, "safety": 1.5, "detail": "coarse"}, **criteria))
        return doc, body, study

    # two holes moved apart: the same volume, area, box, faces and middle
    def plate(off):
        out = Part.makeBox(100, 40, 10)
        for x in (50 - off, 50 + off):
            out = out.cut(Part.makeCylinder(5, 10, App.Vector(x, 20, 0)))
        return out

    doc = new_doc("ShapeReview")
    body = make_body(doc, plate(10), "Plate")
    material.assign(body, "steel")
    study = sim.create_study(doc, "shape_optimization", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 0.0)))])
    sim.add_item(study, "load", "force", [(body, one_face(body, at("x", 100.0)))], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    shape_study.set_criteria(study, {"percent": 60.0, "safety": 1.1, "detail": "coarse"})
    with StandIns(widths=(3.0,)):
        sim.solve(study)
        first = shape_study.found(study)["original"]["safety"]
        body.BaseFeature.Shape = plate(38)
        doc.recompute()
        check("two holes moved apart: out of date", sim.out_of_date(study))
        sim.solve(study)
        second = shape_study.found(study)["original"]["safety"]
        shape_study._ORIGINALS.clear()
        sim.solve(study)
    check("and the part as it is, is checked again", abs(second - shape_study.found(study)["original"]["safety"]) < 1e-3 < 0.2 < abs(first - second),
          (first, second, shape_study.found(study)["original"]["safety"]))
    App.closeDocument(doc.Name)

    # a round body that was looked at: a finer drawing of it is no change
    doc = new_doc("ShapeRound")
    body = make_body(doc, Part.makeCylinder(20, 100, App.Vector(0, 0, 0), App.Vector(1, 0, 0)).cut(Part.makeCylinder(10, 100, App.Vector(0, 0, 0), App.Vector(1, 0, 0))), "Tube")
    material.assign(body, "steel")
    study = sim.create_study(doc, "shape_optimization", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 0.0)))])
    sim.add_item(study, "load", "force", [(body, one_face(body, at("x", 100.0)))], {"magnitude": 500.0, "direction": "vector", "vector": [0, 0, -1]})
    shape_study.set_criteria(study, {"percent": 60.0, "safety": 1.1, "detail": "coarse"})
    with StandIns(widths=(3.0,)):
        sim.solve(study)
        key, box = shape_study._original_key(study, body), body.Shape.BoundBox.ZMax
        for step in (2.0, 0.005):
            body.Shape.tessellate(step)
        check("a round body drawn finer: in date, and the part as it is, is not checked again", not sim.out_of_date(study)
              and shape_study._original_key(study, body) == key, (sim.out_of_date(study), box, body.Shape.BoundBox.ZMax))
    App.closeDocument(doc.Name)

    # "lightest": the second try is refused, by the engine itself; by the program that makes the body; by a fault
    def second_try(words, wanted, refuse):
        doc, _body, study = fresh(goal="light", safety=wanted, cube=5.0)
        with StandIns(widths=(4.0,)) as fake:
            tries = [0]

            def optimize(problem, options, progress):
                tries[0] += 1
                return fake.optimize(problem, options, progress) if tries[0] == 1 else refuse(problem, options, progress)

            shape_study.optimize = optimize
            job = sim.Job(study)
            job.wait(200)
        done = shape_study.found(study)
        notes = sim.summary(study).get("notes") or []
        check("the second try %s: the first shape stays, with its verdict and the reason" % words, tries[0] == 2 and job.state == "done"
              and done["state"] == "weak" and done["tries"] == 1 and any("stronger shape could not be found" in n for n in notes),
              (tries, job.state, job.message, done.get("text"), notes))
        App.closeDocument(doc.Name)
        return notes

    def fault(*_args):
        raise MemoryError("no room")

    second_try("is refused by the engine", 6.5, lambda problem, options, progress: engine(
        problem, voxel_core.Options(voxel_core.LIGHT, safety=1000.0), progress))
    second_try("ends in a fault", 6.0, fault)

    # a study of the whole design goes on when its new body comes
    doc, body, study = fresh(True)
    with StandIns():
        sim.solve(study)
    made, checked = shape_study_body.create(study)
    check("a study without chosen bodies: its own new body does not make it out of date", not sim.out_of_date(study)
          and shape_study.the_body(study) is body, [b.Label for b in sim.study_bodies(study)])
    doc.undo()
    failed, said = call("create_optimized_body", study=study.Name)
    check("and by the AI's tool", not failed and not sim.out_of_date(study), said)
    check("another body of the design changes nothing either", make_body(doc, Part.makeBox(5, 5, 5, App.Vector(0, 200, 0)), "Beside") is not None
          and not sim.out_of_date(study))
    body.BaseFeature.Shape = Part.makeBox(100, 20, 11)
    doc.recompute()
    check("its own body does", sim.out_of_date(study))
    # what the check is held to is what the body was made for
    made = next(b for b in sim.study_bodies(sim.studies(doc)[-1]))
    checked = sim.studies(doc)[-1]
    before = simulation_results.verdict(checked)[:2]
    check("the check is held to what was wanted", simulation_results.targets_of(checked) == (1.5, 6.0), simulation_results.targets_of(checked))
    shape_study.set_criteria(study, {"safety": 0.3})
    check("also when the study asks for something else by now", simulation_results.verdict(checked)[:2] == before)
    sim.delete_study(study)
    check("and when the study is gone", simulation_results.verdict(checked)[:2] == before, simulation_results.verdict(checked)[:2])
    path, name = os.path.join(tempfile.mkdtemp(), "held.FCStd"), checked.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check("saved and opened too", simulation_results.targets_of(doc.getObject(name)) == (1.5, 6.0))
    App.closeDocument(doc.Name)

    # regions thinner than a cube
    doc, body, study = fresh(cube=2.5)
    top = one_face(body, at("z", 10.0))
    edge = next("Edge%d" % i for i, e in enumerate(body.Shape.Edges, 1) if e.CenterOfMass.z > 9.9 and abs(e.CenterOfMass.x - 50) < 1e-6)

    def cells():
        with StandIns() as fake:
            seen = []

            def optimize(problem, options, progress):
                seen[:] = [int(problem.keep.sum()), problem.yield_]
                return fake.optimize(problem, options, progress)

            shape_study.optimize = optimize
            sim.solve(study)
        return seen, sim.summary(study)["notes"]

    (alone, _y), quiet = cells()
    region = shape_study.add_region(study, [(body, top)], {"depth": 1.0})
    (kept, _y), notes = cells()
    check("a face 1 mm deep in cubes of 2.5: a layer stays, and it is said", kept - alone == 36 * 8 and any("1 mm deep is less than a cube" in n for n in notes),
          (alone, kept, notes))
    sim.delete_item(region)
    region = shape_study.add_region(study, [(body, edge)], {"shape": "sphere", "radius": 0.5})
    (kept, _y), notes = cells()
    check("a ball of 0.5 mm: a cube at least stays, and it is said", kept > alone and any("smaller than a cube" in n for n in notes), (alone, kept, notes))
    sim.delete_item(region)
    region = shape_study.add_region(study, [(body, top)], {"shape": "box", "sizes": [30.0, 10.0, 0.4]})
    (kept, _y), notes = cells()
    check("a box of 0.4 mm: a layer stays", kept - alone >= 12 * 4 and any("smaller than a cube" in n for n in notes), (alone, kept, notes))
    sim.delete_item(region)
    shape_study.set_criteria(study, {"depth": 1.0})
    (kept, _y), notes = cells()
    check("held faces 1 mm deep: a layer of each", kept == 2 * 8 * 4 and any("What is held or loaded: 1 mm" in n for n in notes), (kept, notes))
    check("nothing of it is said otherwise", not any("a cube" in n for n in quiet), quiet)
    # the strength the study goes by
    shape_study.set_criteria(study, {"depth": 0.0})
    card = sim.study_material(study, body)[1]
    (_k, went), _n = cells()
    sim.set_body_basis(study, body, "ultimate")
    (_k, breaks), _n = cells()
    check("the engine goes by the strength the check goes by", (went, breaks) == (core.strength(card, "yield"), core.strength(card, "ultimate"))
          and went < breaks, (went, breaks))
    App.closeDocument(doc.Name)

    # what is said
    doc, body, study = fresh(movement=0.001)
    with StandIns():
        sim.solve(study)
    done = sim.summary(study)
    check("strong enough and moving too far is not called too weak", done["shape"]["state"] == "weak"
          and score.short_headline(done)[1].endswith("but it moves too far"), score.short_headline(done))
    check("the browser shows the limit that decided it", "moving 0.001 mm at most" in score.words(shape_study.criteria(study)))
    said = call("study_results", study=study.Name)[1]
    check("the AI hears that it moves too far", "moves too far" in said and "not strong enough" not in said, said[:400])
    made, _none = shape_study_body.create(study)
    check("the body is called so", made.Label == "Bar, optimized (moves too far)", made.Label)
    doc.undo()
    shape_study.set_criteria(study, {"movement": 0.0})
    with StandIns(movement=0.1) as fake:

        def missed(problem, options, progress):
            found = fake.optimize(problem, options, progress)
            found.met, found.notes = False, ["The weight came out at 64 %, 60 % were wanted.", "It is an estimate on cubes, so check it."]
            return found

        shape_study.optimize = missed
        failed, said = call("solve_study", study=study.Name)
    done = sim.summary(study)
    check("not known is not called too weak", done["shape"]["state"] == "unknown" and score.short_headline(done)[0] == "doubt"
          and "too weak" not in score.short_headline(done)[1], score.short_headline(done))
    check("the AI's solve says every note, and that it is not known", not failed and "64 %, 60 % were wanted" in said and "neither good nor too weak" in said
          and "not strong enough" not in said, said)
    check("what the study has checked is not called unchecked", "so check it" not in said, said)
    failed, said = call("study_results", study=study.Name)
    check("its results too", '"strong_enough":null' in said.replace(" ", "") and '"outcome":"notknown"' in said.replace(" ", ""), said[-900:])
    failed, said = call("solve_configurations", study=study.Name)
    check("Solve Configurations is refused with the reason", failed and "one configuration at a time" in said
          and "one configuration at a time" in rules.refuses("shape_optimization", "Fission180_SimSolveConfigurations"), said)
    failed, said = call("study_settings", study=study.Name, shape={"safety": 20.0})
    check("a wish the check cannot show is refused", failed and "15 at most" in said and shape_study.criteria(study)["safety"] == 1.5, said)
    metric, doc.UnitSystem = doc.UnitSystem, doc.getEnumerationsOfProperty("UnitSystem")[3]
    shape_study.set_criteria(study, {"target": "mass", "mass": 5.0})
    said = " ".join(t for _level, t in shape_study.precheck(study))
    check("an inch design reads pounds and ounces before the solve", "weighs now (5.57 oz)" in said, said)
    shape_study.set_criteria(study, {"target": "percent"})
    with StandIns():
        sim.solve(study)
    said = score.headline(sim.summary(study))[2][0]
    check("and after it", " oz of 5.57 oz" in said and " g" not in said, said)
    doc.UnitSystem = metric

    # the part as it is cannot be checked
    real = shape_study_check.Check

    class Refused(real):
        def poll(self):
            if self.state == "running" and abs(self.shape.Volume - 20000.0) < 1.0:
                self._end("failed", "The mesher refused the original.")
            return super().poll()

    shape_study._ORIGINALS.clear()
    shape_study_check.Check = Refused
    try:
        with StandIns():
            sim.solve(study)
    finally:
        shape_study_check.Check = real
    done = sim.summary(study)
    check("no check of the part as it is: said, with the reason", done["shape"]["original"].get("safety") is None
          and any("nothing to compare" in n and "refused the original" in n for n in done["notes"]), done["notes"])

    # strong enough, but the engine calls the shape poor: never green, in no place
    shape_study.set_criteria(study, {"safety": 1.2, "percent": 60.0})
    for notes, word in ((["This shape is poor: it carries little. Use smaller cubes."], "poor shape"), (["It could not be cut that way."], "not as asked")):
        with StandIns(notes=notes, met=False):
            sim.solve(study)
        done = shape_study.found(study)
        _failed, answer = call("study_results", study=study.Name)
        state, short = simulation_studies_core.short_headline("shape_optimization", sim.summary(study))
        check("strong enough but %s: amber, and said first" % word, done["state"] == "good" and score.tone(done) == "amber" and state == "meets"
              and all(("poor" if word == "poor shape" else "not all") in t for t in (done["text"][:30], short)), (done["text"], state, short))
        check("... the AI is told", '"outcome":"%s"' % word in answer.replace(": ", ":") and "Tell the person it is strong enough, but not" in answer, answer[:900])
        made, _checked = shape_study_body.create(study)
        check("... and the new body's name says it", made.Label.endswith("(%s)" % word), made.Label)
        doc.undo()

    # an edit gives the faces other names: found again by their shape; gone: a sentence
    shape_study.set_criteria(study, {"safety": 1.5, "percent": 60.0})
    shape_study.add_region(study, [(body, one_face(body, at("z", 10.0)))], {"depth": 2.0})
    with StandIns():
        sim.solve(study)
        before = shape_study.found(study)
        rows = sim.items(study, "all")
        names = [sim._picks(i.References)[0][1] for i in rows]
        turned = Part.Solid(Part.Shell(list(reversed(Part.makeBox(100, 20, 10).Faces))))
        body.BaseFeature.Shape = turned
        doc.recompute()
        for item, name in zip(rows, names):  # (FreeCAD follows this edit; as after one that it cannot follow)
            item.References = [(body, (name,))]
        check("other names for the same faces: nothing is lost", sim.precheck(study) == [], sim.precheck(study))
        sim.solve(study)
        after, now = shape_study.found(study), [sim._picks(i.References)[0][1] for i in rows]
        check("solved as before, on the faces found again, and said", all(a != b for a, b in zip(now, names))
              and abs(after["original"]["safety"] / before["original"]["safety"] - 1) < 0.01
              and abs(after["new"]["movement"] / before["new"]["movement"] - 1) < 0.02
              and any("found again the faces" in n for n in sim.summary(study)["notes"]), (names, now, after["text"], sim.summary(study)["notes"]))
        made, checked = shape_study_body.create(study)
        sim.solve(checked)
        # (0.3249 mm, 0.3330 mm on the finer mesh that the study's own check ends with)
        near("and its check is loaded and held there too", sim.summary(checked)["stats"]["displacement"]["max"], after["new"]["movement"], 0.04)
        doc.undo()
    for item in sim.items(study, "all"):
        kept = item.References
        data = sim.item_data(item)
        item.References = [(body, ("?Face7",))]
        sim._save(item, sim.ITEM_PROP, dict(data, sigs=None))
        said = " ".join(t for level, t in sim.precheck(study, "every") if level == "error")
        with StandIns():
            job = sim.Job(study)
            job.wait(60)
        failed, answer = call("solve_study", study=study.Name)
        check("%s on a face that is gone: a sentence, before and in the solve" % item.Label, item.Label + " lost what it was on" in said
              and job.state == "failed" and "lost what it was on" in job.message and failed and "lost what it was on" in answer, (said, job.message, answer))
        item.References = kept
        sim._save(item, sim.ITEM_PROP, data)
    for region in shape_study.regions(study):
        sim.delete_item(region)

    # the design is changed while it solves
    for stage in ("model", "shape", "check"):
        shape_study._ORIGINALS.clear()
        body.BaseFeature.Shape = Part.makeBox(100, 20, 10)
        doc.recompute()
        with StandIns():
            job, changed = sim.Job(study), False
            while job.poll() == "running":
                if job.stage == stage and not changed:
                    changed = True
                    body.BaseFeature.Shape = Part.makeBox(100, 20, 14)
                    doc.recompute()
            now = shape_study.found(study)["original"]
            stale = sim.out_of_date(study)
            sim.solve(study)
        thick = shape_study.found(study)["original"]
        check("the part made thicker during the stage %s: out of date or of the new part, never mixed" % stage, changed and job.state == "done"
              and (stale or now == thick) and thick["volume"] == 28000.0 and thick["safety"] > 11.0, (job.state, job.message, stale, now["safety"], thick["safety"]))
    App.closeDocument(doc.Name)


def the_gravity():
    """Its own weight, alone and with a load, with a limit on the movement, on a part that stands askew; two loads of very
    different size. The real engine, body and check."""
    import FreeCAD as App
    import Part

    from fission180 import material, shape_setup, shape_study, simulation as sim

    size, g = (400.0, 40.0, 80.0), 9806.65
    doc = new_doc("ShapeGravity")

    def bar(askew=0.0, force=0.0):
        turn = App.Rotation(App.Vector(0, 0, 1), askew)
        shape = Part.makeBox(*size).transformed(App.Placement(App.Vector(), turn).toMatrix(), True)
        body = make_body(doc, shape, "Shelf")
        material.assign(body, "steel")
        study = sim.create_study(doc, "shape_optimization", None, [body])
        ends = [next("Face%d" % i for i, f in enumerate(body.Shape.Faces, 1)
                     if (f.CenterOfMass - turn.multVec(App.Vector(x, 20, 40))).Length < 1e-6) for x in (0.0, size[0])]
        sim.add_item(study, "constraint", "fixed", [(body, ends[0])])
        if force:
            sim.add_item(study, "load", "force", [(body, ends[1])], {"magnitude": force, "direction": "vector", "vector": [0, 0, -1]})
        sim.set_case_gravity(study, sim.load_cases(study)[0]["id"], {"on": True, "direction": [0, 0, -1], "g": g})
        return body, study, ends

    def run(study, name, **criteria):
        shape_study.set_criteria(study, dict({"percent": 45.0, "cube": 10.0}, **criteria))
        print("-- %s" % name, flush=True)
        done = solve(study)
        if done:
            guess = done["estimate"]["movement"]
            apart = done["new"]["movement"] / guess if guess else 0.0  # (0: the engine did not say)
            check("%s: movement, the check and the estimate" % name, 1 / 1.5 < apart < 1.5, (done["new"]["movement"], done["estimate"]))
        return done

    # by hand: q L^4 / 8 E I + F L^3 / 3 E I + shear
    body, study, ends = bar()
    alone = [t for _level, t in shape_study.precheck(study)]
    shape_study.add_region(study, [(body, ends[1])])  # (or nothing would need the far end)
    check("its own weight alone: what goes away is said before", shape_study.ONLY_WEIGHT in alone
          and shape_study.ONLY_WEIGHT not in [t for _level, t in shape_study.precheck(study)], alone)
    card = shape_setup.setup_of(study).material
    e, area, inertia = card["youngs_mpa"], size[1] * size[2], size[1] * size[2] ** 3 / 12.0
    q = float(card["density"]) * 1e-12 * g * area
    sag = q * size[0] ** 4 / (8 * e * inertia) + q * size[0] ** 2 / 2 / (5 / 6.0 * e / 2.6 * area)
    done = run(study, "its own weight alone")
    if done:
        near("its own weight alone: the part as it is, by the beam formula", done["original"]["movement"], sag, 0.05)
        # (a plain bar sags as much whatever its width; the cubes are coarse, 4 x 8 of them, and the kept end is dead weight)
        check("its own weight alone: not much softer than a plain bar of that weight", done["new"]["movement"] < 1.5 * sag,
              (done["new"]["movement"], sag))
    # (less than the whole bar moves: under its own weight a lighter one can)
    done = run(study, "a movement limit under its own weight", goal="light", safety=1.0, movement=0.9 * sag)
    if done:
        check("a movement limit the whole bar breaks under its own weight: a lighter one keeps it", done["state"] == "good"
              and done["new"]["movement"] <= 0.9 * sag < done["original"]["movement"], (done["state"], done["text"], done["part"], 0.9 * sag))
    body, study, _ends = bar(30.0, 500.0)
    done = run(study, "its weight and a load, askew")
    if done:
        push = 500 * size[0] ** 3 / (3 * e * inertia) + 500 * size[0] / (5 / 6.0 * e / 2.6 * area)
        near("its weight and a load, askew: the part as it is, by the beam formula", done["original"]["movement"], sag + push, 0.05)
    body, study, ends = bar(0.0, 2000.0)
    sim.set_case_gravity(study, sim.load_cases(study)[0]["id"], {"on": False})
    small = sim.add_load_case(study, "A finger")
    sim.add_item(study, "constraint", "fixed", [(body, ends[0])], None, None, small)
    sim.add_item(study, "load", "force", [(body, ends[1])], {"magnitude": 1.0, "direction": "vector", "vector": [0, 1, 0]}, None, small)
    done = run(study, "2000 N and 1 N")
    if done:
        check("2000 N and 1 N: both are checked", [c["label"] for c in done["new"]["cases"]] == ["Load Case 1", "A finger"], done["new"]["cases"])
    App.closeDocument(doc.Name)


def _meshed(shape, setup, spots=()):
    """The creases.Skin of a body with the mesh its check would solve; spots: [[x, y, z, radius, element size]] where that is finer."""
    from fission180 import shape_study_check as checking, shape_study_core as score

    like = checking.Answer()
    like.spots, like.number = list(spots), score.MESHES
    one = checking.Check(shape, setup, 0.0, like)
    while one.poll() == "running" and not (one.job is not None and one.job.stage in ("input", "solve") and one.job._plain is not None):
        if one.busy is not None:
            one.busy.join(0.02)
    skin = one._skin(one.job._mesh.FemMesh)
    one.cancel()
    return skin


def how_a_mean_is_taken(doc):
    """Which pieces of the skin a crease's mean is made of. (2026-12-24: a grown form of 43.29 g was red for three ordinary edges that took
    more than 200,000 pieces, and one mean in thirty missed a long triangle beside short ones.)"""
    import numpy as np
    import Part

    from fission180 import shape_study_creases as creases

    def step(wide, high, length):
        """(the setup, the body): an inside corner of 90 degrees between a face `wide` mm and one `high` mm wide."""
        body = _prism([(0, 0), (10 + wide, 0), (10 + wide, 10), (10, 10), (10, 10 + high), (0, 10 + high)], 0, length)
        return _pulled(doc, Part.makeBox(10 + wide, length, 10), 10 + wide, 1000.0), body

    def field(skin, crease):
        """A stress that is highest at the crease, and different all along it."""
        near = np.maximum(crease.far(skin.points), 0.01) / min(crease.widths)
        return 100.0 * (1.0 + 0.3 * np.sin(1.3 * skin.points[:, 1])) * near**-0.2

    counted, pieces = [], creases.Skin._pieces

    def counting(self, *args):
        found = pieces(self, *args)
        counted.append(None if found is None else len(found[0]))
        return found

    creases.Skin._pieces = counting
    try:
        setup, body = step(10.0, 1.1657, 9.794)
        skin = _meshed(body, setup)
        (crease,) = skin.creases
        mean, _at, _edge = skin.mean(crease, field(skin, crease))
        flat = skin.mean(crease, np.full(len(skin.points), 7.0))[0]
        check("a narrow face beside a wide one is judged (1.17 beside 10 mm, 9.8 mm long)", sorted(crease.widths) == [crease.widths[1], 10.0] and not crease.lost
              and mean > 100.0 and abs(flat - 7.0) < 1e-9, (crease.widths, crease.lost, mean, flat, counted))
        del counted[:]
        setup, body = step(2.16, 2.16, 7.18)
        skin = _meshed(body, setup)
        (crease,) = skin.creases
        plain = skin.mean(crease, field(skin, crease))[0]
        side = next(n for n, face in enumerate(skin.faces) if n not in crease.faces and abs(face.CenterOfMass.y) < 1e-6)
        skin._ends = lambda c: [(c.a if abs(c.a[1]) < 1e-6 else c.b, side)]
        skin.sizes[side] = 0.268  # (a tiny face where the crease ends: pieces of 0.008 mm there)
        mean = skin.mean(crease, field(skin, crease))[0]
        check("a crease of 7.18 mm with something tiny at one end is judged, and that costs little", not crease.lost and mean >= plain * 0.999
              and None not in counted and sum(counted) < 200000, (crease.lost, mean, plain, counted))
    finally:
        creases.Skin._pieces = pieces
    # a crease never stands for a node it did not look at
    far = int(np.argmax(crease.far(skin.points)))
    alone, at_ = np.full(len(skin.points), 5.0), skin._at
    alone[far], used = 50.0, np.ones(len(skin.points), bool)
    skin._at = lambda p: [crease]
    try:
        first = skin.highest(alone, used)[0]
        check("a high node far from every crease counts by itself, whichever crease claims it", first["node"] == far and first["stress"] == 50.0, first)
    finally:
        skin._at = at_
    # one end of the crease with elements of 0.3 mm: long triangles beside short ones
    y = 1.0
    skin = _meshed(body, setup, [[10.0, y, 10.0, 0.5, 0.15]])
    (crease,) = skin.creases
    stress = field(skin, crease)
    mean, at, _edge = skin.mean(crease, stress)
    all_ = creases.Skin._near
    creases.Skin._near = lambda self, line, centres, reach: np.arange(len(self.tri))
    try:
        whole, there, _edge = skin.mean(crease, stress)
    finally:
        creases.Skin._near = all_
    check("no triangle near a crease is missed, however long it is", abs(mean / whole - 1.0) < 1e-9 and np.allclose(at, there), (mean, whole, at, there))


def the_creases():
    from fission180 import shape_study_creases

    as_it_is, shape_study_creases.MEANS = shape_study_creases.MEANS, True  # (the rule itself, also while the program does without it)
    try:
        creases_by_their_means()
    finally:
        shape_study_creases.MEANS = as_it_is


def creases_by_their_means():
    """The creases of a grown skin: a pulled bar with a round notch, drawn round and with flat facets, on two meshes; and what must not be
    taken for one: a real notch, and a corner of the original."""
    import FreeCAD as App
    import Part

    from fission180 import shape_setup, shape_study_check as checking, shape_study_core as score, shape_study_creases

    doc = new_doc("ShapeCreases")
    how_a_mean_is_taken(doc)
    size = (60.0, 6.0, 15.0)
    body, study = cantilever(doc, size, 2000.0, down=(1, 0, 0))
    setup = shape_setup.setup_of(study)
    bar = body.Shape.copy()

    def notched(points):
        points = [App.Vector(30 + x, -1, 15 + z) for x, z in points]
        return bar.cut(Part.Face(Part.makePolygon(points + points[:1])).extrude(App.Vector(0, 8, 0))).Solids[0]

    def arc(step, first=0.0):  # (5 mm deep; the corners of the facets lie on the circle)
        turns = [-90.0] + [a for a in (first + step * n for n in range(-9, 10)) if -88.0 < a < 88.0] + [90.0]
        corners = [(5 * math.sin(math.radians(a)), -5 * math.cos(math.radians(a))) for a in turns]
        return notched(corners + [(5.0, 1.0), (-5.0, 1.0)])

    def twice(shape, setup=setup):
        first = checking.check_part(shape, setup)
        return first, checking.check_part(shape, setup, score.FINER * (first["element"] or first["usual"]), like=first)

    # without the rule: the node counts, and long elements beside a crease ask for a second look at up to 1.5 times
    shape_study_creases.MEANS = False
    one, two = twice(arc(25.0))
    third = checking.check_part(arc(25.0), setup, 0.4 * score.FINER * (two["element"] or two["usual"]), like=two)
    shape_study_creases.MEANS = True
    check("every node counts: the number is a node's, and climbs", one["cases"][0]["where"] == "away from held edges" and third["stress"] > 1.05 * one["stress"], (one["stress"], two["stress"], third["stress"]))
    check("elements longer than 0.3 of a facet at the highest stress: rough; then finer ones: not rough", one["rough"] and not third["rough"], (one["rough"], two["rough"], third["rough"], one["cases"], third["cases"]))
    check("rough: a pass by 1.4 times is looked at again", score._too_long(one, "rough", one["safety"] / 1.4) and not score._too_long(third, "rough", third["safety"] / 1.4))
    true = twice(bar.cut(Part.makeCylinder(5, 8, App.Vector(30, -1, 15), App.Vector(0, 1, 0))).Solids[0])[1]["stress"]
    check("the round notch: about one and a half times the 83 MPa of its neck, which is pulled and bent", 110.0 < true < 140.0, true)
    for step, first in ((25.0, 0.0), (40.0, 0.0), (40.0, 20.0)):
        one, two = twice(arc(step, first))
        third = checking.check_part(arc(step, first), setup, score.FINER * (two["element"] or two["usual"]), like=two)
        finest = third
        if two["rough"]:
            try:
                finest = checking.check_part(arc(step, first), setup, score.FINER * third["element"], like=third)
            except Exception as error:
                if str(error) != checking.NOT_FINER:  # (the third's 33,956 nodes again: it is the finest there is)
                    raise
        two = third if two["rough"] else two  # (the rule is for elements shorter than 0.3 of the facet)
        mean, last = (a["stress"] * a["safety"] / a["surely"] for a in (two, finest))
        check("the same with facets that turn %g degrees%s: 3 %% too low to 40 %% too high, not the peak of one point" % (step, ", a facet lowest" if first else ""),
              0.97 * true <= two["stress"] <= 1.4 * true and "in a crease" in two["cases"][0]["where"] and finest["cases"][0]["peak"] > 1.2 * last,
              (true, one["stress"], mean, two["cases"][0], finest["cases"][0]))
        check("... it counts with %s" % ("that" if step < 30.0 else "a little more, not settled"), two["open"] == "" and mean == two["stress"] if step < 30.0 else two["open"] and 1.1 < two["stress"] / mean < 1.2, (two["stress"], mean, two["open"]))
        check("... and the next mesh says nearly the same", abs(finest["stress"] / two["stress"] - 1.0) < 0.1 and not two["rough"], (two["stress"], finest["stress"], two["rough"]))
    # a notch that is one: 5 mm deep, with 60 and with 130 degrees between its sides
    neck = 2000.0 / (6 * 10.0) + 2000.0 * 2.5 * 6 / (6 * 10.0 ** 2)
    for half in (30.0, 65.0):
        wide = 6.0 * math.tan(math.radians(half))
        deep = twice(notched([(0.0, -5.0), (wide, 1.0), (-wide, 1.0)]))[1]
        check("a V of %g degrees counts with more than its neck with the bending in it" % (2 * half), deep["stress"] > 1.2 * neck, (neck, deep["cases"][0]))
        holds = deep["safety"] * deep["stress"]
        check("... a part whose neck alone is too weak fails", score.verdict(deep, 1.02 * holds / neck)[0] == score.WEAK, (deep["safety"], deep["surely"], holds / neck))
        check("... and with a fifth more in its ground it never passes", score.verdict(deep, holds / (1.2 * neck))[0] != score.GOOD, (deep["safety"], deep["surely"]))
        if half == 30.0:
            check("... its number is not settled, and says so", "an inside corner of 60 degrees" in deep["open"] and deep["surely"] > 1.3 * deep["safety"], deep["open"])
            state, text = score.verdict(score.together([deep], 1.1 * deep["safety"]), 1.1 * deep["safety"])
            check("... it is no pass and no failure either", state == score.UNKNOWN and "no settled value" in text, text)
    # the same facets, but they are the original's own
    whole = arc(25.0)
    own = make_body(doc, whole, "Own")
    from fission180 import material, simulation as sim

    material.assign(own, "steel")
    other = sim.create_study(doc, "static_stress", None, [own])
    sim.add_item(other, "constraint", "fixed", [(own, one_face(own, at("x", 0.0)))])
    sim.add_item(other, "load", "force", [(own, one_face(own, at("x", size[0])))], {"magnitude": 2000.0, "direction": "vector", "vector": [1, 0, 0]})
    real = checking.check_part(whole, shape_setup.setup_of(other))
    check("the original's own corners are real ones", "in a crease" not in real["cases"][0]["where"], real["cases"][0])
    # the new skin meets a flat face that stays, in a sharp corner: never settled, but the same number on every mesh
    slot = [App.Vector(x, 0, z) for x, z in ((30, 10), (45, 10), (45, 16), (30, 16), (30, 10))]
    slotted = make_body(doc, bar.cut(Part.Face(Part.makePolygon(slot)).extrude(App.Vector(0, 6, 0))).Solids[0], "Slotted")
    material.assign(slotted, "steel")
    with_slot = sim.create_study(doc, "static_stress", None, [slotted])
    sim.add_item(with_slot, "constraint", "fixed", [(slotted, one_face(slotted, at("x", 0.0)))])
    sim.add_item(with_slot, "load", "force", [(slotted, one_face(slotted, at("x", size[0])))], {"magnitude": 2000.0, "direction": "vector", "vector": [1, 0, 0]})
    setup = shape_setup.setup_of(with_slot)
    floor = [App.Vector(x, 0, z) for x, z in ((30, 10), (32, 10.2), (45, 13), (45, 16), (30, 16), (30, 10))]
    grown = bar.cut(Part.Face(Part.makePolygon(floor)).extrude(App.Vector(0, 6, 0))).Solids[0]
    one, two = twice(grown, setup)
    third = checking.check_part(grown, setup, score.FINER * two["element"], like=two)
    corner = third["cases"][0]
    check("the new skin meets a face that stays: not settled, and says so", "a face that stays there in an inside corner of 84 degrees" in third["open"]
          and abs(third["safety"] * 1.5 - third["surely"]) < 0.01 * third["surely"], corner)
    check("... the same number on a finer mesh, while its node climbs", abs(third["stress"] / two["stress"] - 1.0) < 0.05
          and corner["peak"] > 1.15 * two["cases"][0]["peak"], (one["stress"], two["stress"], third["stress"], two["cases"][0]["peak"], corner["peak"]))
    # a saddle: a round bar with a round groove, inside corners along it, outside ones round it, and points where all of them meet
    rod = Part.makeCylinder(10, 60, App.Vector(0, 0, 0), App.Vector(1, 0, 0))
    held = make_body(doc, rod, "Rod")
    material.assign(held, "steel")
    pulled = sim.create_study(doc, "static_stress", None, [held])
    sim.add_item(pulled, "constraint", "fixed", [(held, one_face(held, at("x", 0.0)))])
    sim.add_item(pulled, "load", "force", [(held, one_face(held, at("x", 60.0)))], {"magnitude": 8000.0, "direction": "vector", "vector": [1, 0, 0]})
    setup = shape_setup.setup_of(pulled)

    def lathe(sides, step):
        profile = [(0.0, 10.0)] + [(30 + 5 * math.sin(math.radians(a)), 10 - 5 * math.cos(math.radians(a))) for a in (-90, *range(-3 * step, 90, step), 90)] + [(60.0, 10.0)]
        ring = [[App.Vector(x, r * math.cos(2 * math.pi * (k + 0.31) / sides), r * math.sin(2 * math.pi * (k + 0.31) / sides)) for k in range(sides)] for x, r in profile]
        faces = [Part.Face(Part.makePolygon(end + end[:1])) for end in (ring[0], ring[-1])]
        for one, two in zip(ring, ring[1:]):
            faces += [Part.Face(Part.makePolygon([one[k - 1], two[k - 1], two[k], one[k], one[k - 1]])) for k in range(sides)]
        solid = Part.makeSolid(Part.makeShell(faces))
        return solid if solid.Volume > 0 else solid.reversed()

    true = twice(rod.cut(Part.makeTorus(10.0, 5.0, App.Vector(30, 0, 0), App.Vector(1, 0, 0))).Solids[0], setup)[1]["stress"]
    check("a round groove round a bar: its neck carries 102 MPa, its ground up to a half more", 110.0 < true < 155.0, true)
    one, two = twice(lathe(16, 25), setup)
    third = checking.check_part(lathe(16, 25), setup, score.FINER * (two["element"] or two["usual"]), like=two)
    check("the same with flat faces, where creases of both kinds meet: 3 % too low to 25 % too high", 0.97 * true <= third["stress"] <= 1.25 * true, (true, one["stress"], two["stress"], third["stress"]))
    check("... settled, while single points climb", abs(third["stress"] / two["stress"] - 1.0) < 0.05 and third["cases"][0]["peak"] > 1.2 * third["stress"], (two["stress"], third["cases"][0]))


def the_sharp_corner():
    """A corner of the part itself, as people draw them: an L-shaped block, and the same with a fillet."""
    from fission180 import material, shape_setup, shape_study_check as checking, shape_study_core as score, simulation as sim
    import FreeCAD as App
    import Part

    doc = new_doc("ShapeCorner")
    corners = [App.Vector(x, 0, z) for x, z in ((0, 0), (60, 0), (60, 15), (15, 15), (15, 60), (0, 60), (0, 0))]
    sharp = Part.Face(Part.makePolygon(corners)).extrude(App.Vector(0, 20, 0))
    inside = [e for e in sharp.Edges if e.BoundBox.XLength + e.BoundBox.ZLength < 0.1 and abs(e.BoundBox.XMin - 15) + abs(e.BoundBox.ZMin - 15) < 0.1]
    answers = {}
    for name, shape in (("sharp", sharp), ("round", sharp.makeFillet(6.0, inside))):
        body = make_body(doc, shape, name)
        material.assign(body, "steel")
        study = sim.create_study(doc, "static_stress", None, [body])
        sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("z", 60.0)))])
        sim.add_item(study, "load", "force", [(body, one_face(body, at("x", 60.0)))], {"magnitude": 700.0, "direction": "vector", "vector": [0, 0, -1]})
        answers[name] = checking.check_part(shape, shape_setup.setup_of(study), 3.0)  # (4 mm and more hardly see the corner)
    one, two = answers["sharp"], answers["round"]
    check("a sharp inside corner of the part itself is found", one["sharp"] and abs(one["sharp"]["at"][0] - 15) + abs(one["sharp"]["at"][2] - 15) < 3.0
          and any("sharp inside corner of the part itself" in n and "no final value" in n and "fillet" in n for n in one["notes"]), (one["sharp"], one["notes"], one["cases"]))
    check("... with a fillet there is nothing to say", two["sharp"] is None and not any("sharp" in n for n in two["notes"]), (two["sharp"], two["notes"], two["cases"]))
    wanted = one["safety"] / 1.4
    state, text = score.verdict(score.together([one, one], wanted), wanted)  # (two meshes that agree)
    check("... under 1.5 times what is asked for it is amber", state == score.UNKNOWN and "sharp inside corner" in text and score.tone({"state": state, "text": text}) == "amber", text)
    # the usual, long elements: found too, and the stress on the corner's own nodes is kept beside it (another place could read higher)
    setups = {}
    for study in sim.studies(doc):
        setups[study.Name] = shape_setup.setup_of(study)
    coarse, smooth = (checking.check_part(setup.shape, setup) for setup in setups.values())
    check("... on a coarse mesh too, and what its own edge says", coarse["sharp"] and coarse["own"]
          and abs(coarse["own"]["at"][0] - 15) + abs(coarse["own"]["at"][2] - 15) < 0.01, (coarse["sharp"], coarse["own"], coarse["cases"]))
    coarse["sharp"], wanted = None, coarse["own"]["safety"] / 1.45
    state, text = score.verdict(coarse, wanted)
    check("... and amber under 1.5 times of its own number", state == score.UNKNOWN and "may be the weakest place" in text, (state, text, coarse["safety"], wanted))
    check("... green from there on; nothing of it with a fillet", score.verdict(coarse, coarse["own"]["safety"] / 1.55)[0] == score.GOOD and smooth["own"] is None, smooth["own"])
    # the same corner, cut into a new skin by a body to be kept free: nothing of it is the user's own
    setup = setups[next(iter(setups))]
    whole, setup.shape = setup.shape, None
    setup.limits = whole
    cut = checking.check_part(whole, setup)
    check("a corner that a body to be kept free cut into the part: its own number", cut["sharp"] is None and cut["cut"]
          and abs(cut["cut"]["at"][0] - 15) + abs(cut["cut"]["at"][2] - 15) < 0.01, (cut["sharp"], cut["cut"], cut["cases"]))
    check("... its mean counts as before, like that of any crease", cut["safety"] < cut["surely"] and "crease" in cut["cases"][0]["where"], cut["cases"])
    check("... and the words say whose corner it is, once", "that a body to be kept free" in cut["cases"][0]["where"] and "body to be kept free" in cut["cases"][0]["open"]
          and len([n for n in cut["notes"] if score.CUT_FILLET in n]) == 1 and not any("new skin" in n for n in cut["notes"]), (cut["notes"], cut["open"]))
    same = dict(cut, safety=1.01 * cut["cut"]["safety"], open="")
    state, text = score.verdict(same, cut["cut"]["safety"] / 1.45)
    check("... amber under 1.5 times, and the cure that fits", state == score.UNKNOWN and "fillet on the body to be kept free" in text, text)
    check("... green from there on, with a note", score.verdict(same, cut["cut"]["safety"] / 1.55)[0] == score.GOOD and len(score.at_cut(same)) == 1)
    setup.limits = None
    check("... without a limit there it is a crease of the skin", checking.check_part(whole, setup)["cut"] is None)
    check("... from 1.5 times on green, with the sentence", score.verdict(one, one["safety"] / 1.55)[0] == score.GOOD)
    check("... the round one is green in both", all(score.verdict(two, two["safety"] / f)[0] == score.GOOD for f in (1.4, 1.55)))
    App.closeDocument(doc.Name)
    _new_on_round()


def _new_on_round():
    """A cone of the new skin meets a round pin that stays: no crease (none of the two is flat), and no corner that a person drew."""
    import FreeCAD as App
    import numpy as np
    import Part

    from fission180 import material, shape_setup, simulation as sim
    from fission180 import shape_study_check as checking, shape_study_core as score

    doc, way = new_doc(), App.Vector(1, 0, 0)
    disc = Part.makeCylinder(14, 3, App.Vector(0, 0, 0), way)
    pin = Part.makeCylinder(5, 48, App.Vector(12, 0, 0), way)
    cone = Part.makeCone(14, 5, 6, App.Vector(9, 0, 0), way)
    whole = disc.fuse([Part.makeCylinder(14, 6, App.Vector(3, 0, 0), way), cone, pin]).removeSplitter()
    answers = []
    for drawn in (Part.makeCompound([disc, pin]), whole):
        body = make_body(doc, drawn, "Pin")
        material.assign(body, "steel")
        study = sim.create_study(doc, "static_stress", None, [body])
        sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 0.0)))])
        sim.add_item(study, "load", "force", [(body, one_face(body, at("x", 60.0)))], {"magnitude": 300.0, "direction": "vector", "vector": [0, 0, -1]})
        setup = shape_setup.setup_of(study)
        setup.asked = 1.0
        answers.append(checking.check_part(whole, setup))
    new, own = answers
    check("a new round skin that runs into a round pin that stays: a corner with its own number", new["round"] and not new["own"] and not new["sharp"]
          and abs(new["round"]["at"][0] - 15) < 6.0 and new["round"]["safety"] <= 1.1 * new["safety"], (new["round"], new["own"], new["sharp"], new["safety"]))
    wanted = new["safety"] / 1.3
    state, text = score.verdict(new, wanted)
    check("... amber under 1.5 times, not called the part's own", state == score.UNKNOWN and "new skin runs into a round face" in text and "part itself" not in text
          and score.tone({"state": state, "text": text}) == "amber", (state, text))
    check("... green from there on, with a note", score.verdict(new, new["round"]["safety"] / 1.55)[0] == score.GOOD
          and len([n for n in new["notes"] if score.MET_FILLET in n]) == 1, new["notes"])
    check("... drawn by the person it is the part's own", own["round"] is None and own["own"] and "part itself" in score.verdict(own, own["safety"] / 1.3)[1],
          (own["round"], own["own"]))
    # as steep as half a right angle and less it counts too: 28 degrees, on one mesh 2.05 of 1.58 and on finer ones 1.52
    slim = disc.fuse([Part.makeCylinder(14, 6, App.Vector(3, 0, 0), way), Part.makeCone(14, 5, 9 / math.tan(math.radians(28)), App.Vector(9, 0, 0), way), pin]).removeSplitter()
    body = make_body(doc, Part.makeCompound([disc, pin]), "Slim")
    material.assign(body, "steel")
    study = sim.create_study(doc, "static_stress", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 0.0)))])
    sim.add_item(study, "load", "force", [(body, one_face(body, at("x", 60.0)))], {"magnitude": 300.0, "direction": "vector", "vector": [0, 0, -1]})
    setup_ = shape_setup.setup_of(study)
    setup_.asked = 1.0
    flat = checking.check_part(slim, setup_)
    state, text = score.verdict(flat, flat["safety"] / 1.3)
    check("... a slim cone of 28 degrees as well", flat["round"] and state == score.UNKNOWN and "new skin runs into a round face" in text, (flat["round"], flat["safety"], text))
    # all of the nodes round a drawn corner are looked at, not only those at the ends of eight pieces
    skin = _meshed(whole, setup)
    count = np.arange(len(skin.points))
    nodes = [n for n in count if abs(skin.points[n][0] - 15) < 1e-4 and abs(math.hypot(*skin.points[n][1:]) - 5) < 1e-3]
    missed = [n for n in nodes if max((u["stress"] for u in skin.own((count == n) * 1.0, count >= 0)), default=0.0) < 1.0]
    check("... every node round it counts", len(nodes) >= 8 and not missed, (len(nodes), len(missed)))
    # a fault of the program itself: no number and no colour, plain words for the person, the rest for the log
    keep, checking.creases.Skin.met = checking.creases.Skin.met, lambda self, stress: None
    try:
        checking.check_part(whole, setup)
        said = "an answer"
    except sim.SimulationError as exc:
        said = str(exc)
    finally:
        checking.creases.Skin.met = keep
    check("a fault of the program is no answer, and said in plain words", said == checking.FAULT and "argument" not in said, said)
    # inside or outside is told by which way round the edges go: the same as asking the body
    for name, shape in (("pin on a cone", whole), ("two round bars across", Part.makeCylinder(8, 60, App.Vector(-30, 0, 0), way).fuse(
            Part.makeCylinder(6, 60, App.Vector(0, 0, -30))).removeSplitter()),
            ("a cross hole", Part.makeCylinder(8, 60, App.Vector(-30, 0, 0), way).cut(Part.makeCylinder(4, 60, App.Vector(0, 0, -30))))):
        skin = _meshed(whole, setup) if shape is whole else checking.creases.Skin(shape, shape, _one_tet())
        rows = [row for row in skin.round if all(skin.normals[n] is None for n in row["faces"])]
        turns = [skin._turns(row["edge"], row["faces"]) for row in rows]
        asked = [_ask_the_body(shape, skin, row) for row in rows]
        check("inside corners of %s" % name, rows and all((max(t) > 0.0) == a for t, a in zip(turns, asked)), (turns, asked))
        skin.shape = None  # (nobody asks it: 0.1 s an edge in a form of 250 faces)
        told = [skin._inside_corner(row["edge"], row["faces"]) for row in skin.round]
        asked = [_ask_the_body(shape, skin, row) for row in skin.round]
        check("... with a flat face too", [t > 0.0 for t in told] == asked, (told, asked))
    App.closeDocument(doc.Name)


def _ask_the_body(shape, skin, row):
    """Whether an edge beside a round face is an inside corner: there is material on the other side of its faces."""
    from fission180 import shape_study_creases as creases

    edge = row["edge"]
    middle = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    one, two = (skin.faces[n].normalAt(*skin.faces[n].Surface.parameter(middle)) for n in row["faces"])
    across = one - two
    turn = 2.0 * math.degrees(math.asin(min(0.5 * across.Length, 1.0)))
    return turn >= creases.FLAT and shape.isInside(middle + across * (0.02 / across.Length), 1e-7, False)


def _one_tet():
    """A mesh of one element: for what only asks the shape."""
    import Fem

    mesh = Fem.FemMesh()
    for n, p in enumerate(((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)), 1):
        mesh.addNode(*map(float, p), n)
    mesh.addVolume([1, 2, 3, 4])
    return mesh


def _prism(points, y0, y1):
    """A solid from y0 to y1 mm over a line of (x, z)."""
    import FreeCAD as App
    import Part

    return Part.Face(Part.makePolygon([App.Vector(x, y0, z) for x, z in list(points) + [points[0]]])).extrude(App.Vector(0, y1 - y0, 0))


def _pulled(doc, shape, x, force):
    """What a study on a bar says that is held at -x or 0 and pulled at x: shape_setup.setup_of()."""
    from fission180 import material, shape_setup, simulation as sim

    body = make_body(doc, shape, "Bar")
    material.assign(body, "steel")
    study = sim.create_study(doc, "static_stress", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", shape.BoundBox.XMin)))])
    sim.add_item(study, "load", "force", [(body, one_face(body, at("x", x)))], {"magnitude": force, "direction": "vector", "vector": [1, 0, 0]})
    return shape_setup.setup_of(study)


def the_hidden():
    """Weak places that a mean, or a higher place somewhere else, could hide (2026-12-24: all of them came out green)."""
    import math

    import FreeCAD as App
    import Part

    from fission180 import shape_study_check as checking, shape_study_core as score, shape_study_creases as creases

    doc, V = new_doc("ShapeHidden"), App.Vector
    # the part's own hole through a web, along a crease of 8 degrees: the hole's edge counts, not the skin round it
    hole = Part.makeCylinder(2.5, 40, V(0, 0, -20))
    part = Part.makeBox(60, 24, 8, V(-30, -12, -4)).cut(hole)
    line = [(-30, 1.42), (-6, 1.42), (0, 1.0), (6, 1.42), (30, 1.42)]
    web = _prism(line + [(x, -z) for x, z in reversed(line)], -12, 12).cut(hole)
    setup = _pulled(doc, part, 30.0, 2280.0)
    found = checking.check_part(web, setup, 1.5)
    creases.MEANS = False
    try:
        plain = checking.check_part(web, setup, 1.5)
    finally:
        creases.MEANS = True
    check("a hole's edge where a shallow crease runs into it counts itself", found["safety"] < 1.02 * plain["safety"] and found["surely"] < 1.1 * plain["safety"],
          (found["safety"], found["surely"], plain["safety"], found["cases"]))
    check("... so it is not green", score.verdict(found, 0.95 * found["surely"])[0] == score.UNKNOWN or found["surely"] < 1.02 * plain["safety"],
          (score.verdict(found, 0.95 * found["surely"]), plain["safety"]))
    # a neck, and a steep crease whose mean lies below it: with its bound it is the number
    neck = Part.makeBox(120, 16, 24, V(0, 0, -12))
    for sign in (1, -1):
        neck = neck.cut(_prism([(43, sign * 13), (60, sign * 4.5), (100, sign * 4.5), (117, sign * 13)], -1, 17))
    wide, deep = 5.0 * math.sin(math.radians(80)), 5.0 * (1 - math.cos(math.radians(80)))
    new = neck.cut(_prism([(25 - wide, 12.0), (25, 12.0 - deep), (25 + wide, 12.0)], 0, 16)).removeSplitter()
    from scipy.spatial import cKDTree
    import numpy as np

    held = {}

    class Kept(creases.Skin):
        def highest_steps(self, stress, used, *more):
            held.update(skin=self, stress=stress, used=used)
            return super().highest_steps(stress, used, *more)

    old, creases.Skin = creases.Skin, Kept
    try:
        checking.check_part(new, _pulled(doc, neck, 120.0, 20000.0))
    finally:
        creases.Skin = old
    skin = held["skin"]
    at_vee = cKDTree([[25.0, y, 12.0 - deep] for y in range(17)]).query(skin.points)[0] < 4.0
    far = np.linalg.norm(skin.points - [80.0, 8.0, 4.5], axis=1)
    stress = np.where(at_vee, 100.0, 10.0)
    stress[np.argmin(np.where(held["used"], far, 1e9))] = 125.0
    tops = skin.highest(stress, held["used"], 1.1)
    check("a steep crease counts with its bound, also where its nodes are not the highest", tops[0]["crease"] is not None and abs(tops[0]["low"] - 100.0) < 2.0
          and abs(tops[0]["stress"] / tops[0]["low"] - creases.times(80.0, 0.0, True)) < 0.01 and tops[0]["stress"] > 150.0 and tops[0]["open"], tops)
    # a corner of the part itself, lower than the highest place by far more than a tenth
    slot = neck.cut(Part.makeBox(8, 16, 4, V(21, 0, 8))).removeSplitter()
    found = checking.check_part(slot, _pulled(doc, slot, 120.0, 20000.0))
    own = found["own"]
    check("a sharp corner of the part itself has its own number, wherever the highest stress is", own and abs(abs(own["at"][0] - 25.0) - 4.0) < 0.01
          and own["safety"] > found["safety"] and score.verdict(dict(found, sharp=None), own["safety"] / 1.45)[0] != score.GOOD, (own, found["safety"], found["cases"]))
    # a round boss: its foot is the person's corner when they drew the boss, and a careful number without their name when nobody did
    plate = Part.makeBox(80, 24, 6, V(-40, -12, 0))
    whole = plate.fuse(Part.makeCylinder(6, 12, V(0, 0, 0))).removeSplitter()
    drawn = _pulled(doc, whole, 40.0, 10000.0)
    one = checking.check_part(whole, drawn, 2.0)
    drawn.shape = plate
    two = checking.check_part(whole, drawn, 2.0)
    foot = one["own"] and one["own"]["at"]
    check("a round boss that was drawn: a corner of the part itself", foot and abs(math.hypot(foot[0], foot[1]) - 6.0) < 0.1 and abs(foot[2] - 6.0) < 0.01, (one["own"], one["cases"]))
    check("... its own number is that of a point", one["cases"][0]["where"].startswith("in a crease") is False, one["cases"])
    check("... one that nobody drew: not blamed on them, more than any point there, not settled", two["own"] is None and two["sharp"] is None
          and "meets a round face there in an inside corner of 90 degrees" in two["open"] and "a round face" in two["cases"][0]["where"]
          and two["cases"][0]["stress"] > 1.3 * two["cases"][0]["peak"] and two["surely"] > 1.2 * two["safety"], (two["safety"], two["surely"], two["cases"]))
    # whose a face is, also where its middle is not on it: a ring round a hole, an L (2026-12-24: a person's ring was taken for the new skin's)
    ring = plate.cut(Part.makeCylinder(6, 12, V(0, 0, 0)))
    ell = Part.makeBox(40, 40, 6).cut(Part.makeBox(34, 34, 6, V(6, 6, 0)))
    for words, shape in (("a ring", ring), ("a ring round a boss", whole), ("an L", ell)):
        own, new = creases.Skin(shape, shape, None), creases.Skin(shape, Part.makeBox(1, 1, 1, V(500, 0, 0)), None)
        check("a person's faces are theirs, the skin's are its own: %s" % words, all(own._drawn(n) for n in range(len(own.faces)))
              and not any(new._drawn(n) for n in range(len(new.faces))), [own._drawn(n) for n in range(len(own.faces))])
    # a splinter of 0.02 mm between two faces of 30 mm: no corner of its own, and no work for hours (28 million pieces, 2026-12-24)
    import resource

    bar = Part.makeBox(60, 6, 15, V(-30, 0, -15))
    setup, most = _pulled(doc, bar, 30.0, 2000.0), creases.MOST
    split, plain = (_prism([(-30, -15), (-30, 0)] + line + [(30, 0), (30, -15)], 0, 6) for line in ([(-0.012, -5.0), (0.012, -5.0)], [(0, -5.0)]))
    setup.cube = 2.0
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    found, same = (checking.check_part(shape, setup, 1.5) for shape in (split, plain))
    check("a splinter in a corner changes nothing", abs(found["stress"] / same["stress"] - 1.0) < 0.1 and abs(found["safety"] / found["surely"] - same["safety"] / same["surely"]) < 0.01,
          (found["cases"], same["cases"]))
    setup.cube = 0.0
    alike = checking.check_part(split, setup, 1.5)
    check("... and takes no memory, whatever is known of the cubes", alike["safety"] and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before < 600000, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before)
    creases.MOST = 50
    try:
        none = checking.check_part(plain, setup, 1.5)
    finally:
        creases.MOST = most
    least = none["unjudged"]["safety"] if none["unjudged"] else 0.0
    (state, text), alright = (score.verdict(score.together([dict(none, open="")], w), w) for w in (1.01 * least, 0.99 * least))
    check("a corner with too many pieces cannot be judged: not green where it could decide, and said", least and state == score.UNKNOWN and "nobody can judge" in text,
          (none["unjudged"], state, text))
    check("... and no word where twice its highest point would do", alright[0] == score.GOOD, (alright, none["safety"]))
    # a form's own round faces beside flat ones of the part
    curve = Part.BSplineCurve()
    curve.interpolate([V(x, 0, z) for x, z in ((-12, -5.5), (-6, -5.0), (0, -4.8), (6, -5.0), (12, -5.5))])
    lines = [Part.makeLine(V(*a), V(*b)) for a, b in (((12, 0, -5.5), (12, 0, 1)), ((12, 0, 1), (-12, 0, 1)), ((-12, 0, 1), (-12, 0, -5.5)))]
    slotted = bar.cut(Part.makeBox(24, 6, 5, V(-12, 0, -5)))
    formed = checking.check_part(bar.cut(Part.Face(Part.Wire([curve.toShape()] + lines)).extrude(V(0, 6, 0))), _pulled(doc, slotted, 30.0, 2000.0), 1.5)
    check("a round floor that meets a flat wall that stays: a mean, not settled", "round face" in formed["cases"][0]["where"] and "meets a round face" in formed["open"], formed["cases"])
    # a flat face by another name (as a loft makes it) is flat
    def drawn_with(line):
        shape = _prism([(0, -20), (0, 0)] + line + [(60, 0), (60, -20)], 0, 20)
        out = creases.Skin(shape.toNurbs(), None, None)
        return out, sorted(out.creases, key=lambda c: c.a[0])

    vee, (one,) = drawn_with([(25, 0), (30, -5), (35, 0)])
    check("flat faces that are no planes by name have creases too", abs(one.turn - 90.0) < 0.01 and not vee.round and vee.faces[0].Surface.TypeId != "Part::GeomPlane", (one.turn, len(vee.round)))
    trough, three = drawn_with([(20, 0), (24, -5), (30, -7), (36, -5), (40, 0)])
    check("... alone, or one of a row", vee.alone(one) and not any(trough.alone(c) for c in three), [trough.alone(c) for c in three])
    _shape, pair = drawn_with([(10, 0), (13, -3), (16, 0), (18, 0), (21, -3), (24, 0)])
    far, two = drawn_with([(10, 0), (13, -3), (16, 0), (44, 0), (47, -3), (50, 0)])
    check("... two notches: in doubt a row when they are near each other", not _shape.alone(pair[0]) and all(far.alone(c) for c in two), ())
    # a groove over a web that is thin at one end only
    solid = Part.Face(Part.makePolygon([V(0, 0, 0), V(0, 40, 0), V(0, 40, -31), V(0, 0, -7), V(0, 0, 0)])).extrude(V(100, 0, 0))
    solid = solid.cut(_prism([(44, 0), (50, -3.2), (56, 0), (56, 1), (44, 1)], -1, 41)).removeSplitter()
    check("how thick a part is behind a crease is asked along all of it", 3.0 < _thickness_at(creases, solid, (50.0, -3.2)) < 5.8, _thickness_at(creases, solid, (50.0, -3.2)))
    App.closeDocument(doc.Name)


def _thickness_at(creases, solid, at_):
    """Skin.thickness() of the crease along y at (x, z), without a mesh."""
    import numpy as np

    skin = creases.Skin(solid, None, None)
    points, facets = solid.tessellate(0.1)
    skin.points, skin.tri = np.array([tuple(p) for p in points]), np.array(facets)
    return skin.thickness(next(c for c in skin.creases if abs(c.a[0] - at_[0]) + abs(c.a[2] - at_[1]) < 0.01))


def the_rims():
    """Where a rigid hold stops: its edges only, not between two held faces, not a hole's seam; the band in mm round it; and
    what is made of two meshes, on numbers typed here."""
    import FreeCAD as App
    import Part

    from fission180 import shape_setup, shape_study_check as checking, shape_study_core as score, simulation as sim

    doc = new_doc("ShapeRims")
    body, study = cantilever(doc, (100.0, 20.0, 40.0), 500.0)
    found = checking.rims(body.Shape, shape_setup.setup_of(study))
    check("a held end of 20 x 40: its four edges, elements of 2 mm, a band of 4", len(found) == 4
          and all(abs(r["size"] - 2.0) < 1e-9 and abs(r["band"] - 4.0) < 1e-9 and abs(r["element"].BoundBox.XMax) < 1e-9
                  and body.Shape.getElement(r["name"]).isSame(r["element"]) for r in found), found)
    inside, _which, on = checking.near_rims([(0, 0, 20), (0, 10, 20), (3.9, 0, 20), (4.1, 0, 20), (50, 0, 0), (0, 5, 37)], found)
    check("in the band: by distance", inside.tolist() == [True, False, True, False, False, True], inside.tolist())
    check("on the rim itself", on.tolist() == [True, False, False, False, False, False], on.tolist())
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("z", 0.0)))])
    found = checking.rims(body.Shape, shape_setup.setup_of(study))
    check("two held faces: the edge between them is no rim", len(found) == 6
          and not any(abs(r["element"].CenterOfMass.x) < 1e-9 and abs(r["element"].CenterOfMass.z) < 1e-9 for r in found), len(found))
    plate = make_body(doc, Part.makeBox(60, 40, 20).cut(Part.makeCylinder(4, 20, App.Vector(20, 20, 0))), "Plate")
    study = sim.create_study(doc, "static_stress", None, [plate])
    sim.add_item(study, "constraint", "frictionless", [(plate, one_face(plate, at("x", 60.0)))])
    sim.add_item(study, "constraint", "fixed", [(plate, hole_of(plate, 4.0))])
    setup = shape_setup.setup_of(study)
    found = checking.rims(plate.Shape, setup)
    check("a held hole of 4 mm radius: its two circles, elements of 0.4 mm, a band of 1; Frictionless has none", len(found) == 2
          and all(abs(r["element"].Length - 8 * math.pi) < 1e-6 and abs(r["size"] - 0.4) < 1e-9 and abs(r["band"] - 1.0) < 1e-9 for r in found), found)
    ring = [(20 + 4 * math.cos(0.1 + a), 20 + 4 * math.sin(0.1 + a), 20) for a in (0.0, 0.7, 2.0, 4.0)]
    check("a round rim: points between the ones it is measured with are on it too", checking.near_rims(ring, found)[2].all())
    sheet = make_body(doc, Part.makeBox(60, 40, 2).cut(Part.makeCylinder(4, 2, App.Vector(20, 20, 0))), "Sheet")
    study = sim.create_study(doc, "static_stress", None, [sheet])
    sim.add_item(study, "constraint", "fixed", [(sheet, hole_of(sheet, 4.0))])
    thin = checking.rims(sheet.Shape, shape_setup.setup_of(study))
    check("a hole in a thin sheet: the band goes by its 2 mm length, half of the bore stays outside", len(thin) == 2
          and all(abs(r["size"] - 0.2) < 1e-9 and abs(r["band"] - 0.5) < 1e-9 and abs(r["arc"] - 4) < 1e-9 for r in thin), thin)
    most, checking.RIM_MOST = checking.RIM_MOST, 4000
    try:
        wider = checking.rims(plate.Shape, setup)
    finally:
        checking.RIM_MOST = most
    check("too many nodes: bigger elements, and the band with them", wider[0]["coarser"] > 1.5 and abs(wider[0]["band"] - 2.5 * wider[0]["size"]) < 1e-9
          and wider[0]["size"] > found[0]["size"], wider)
    study = sim.create_study(doc, "static_stress", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, "Edge1")])
    line = checking.rims(body.Shape, shape_setup.setup_of(study), 10.0)
    check("held along an edge: that edge", [r["name"] for r in line] == ["Edge1"] and line[0]["size"] <= 2.5, line)
    App.closeDocument(doc.Name)

    # two meshes, two load cases, one held face. The third number is the mean along the rim; without it the stress itself
    def rows(*pairs):
        return [{"id": str(n), "label": "Case %d" % n, "movement": 0.1, "away": {"safety": 200.0 / p[0], "stress": p[0], "at": [9, 0, 0]},
                 "rims": {"Face1": {"safety": 200.0 / p[1], "stress": p[1], "at": [1, 0, 0], "mean": p[-1]}}} for n, p in enumerate(pairs, 1)]

    # is a second mesh finer where it matters? Two load cases, each with one place: (safety factor before, now, element before, now)
    class Before:
        def __init__(self, sizes):
            self.sizes = sizes

        def at(self, places):
            return [self.sizes[int(p[0])] for p in places]

    def answer(cases, sizes=None):
        out = checking.Answer(safety=min(c[0] for c in cases), cases=[{"id": n, "safety": c[0], "places": [[[n, 0, 0], c[1]]]} for n, c in enumerate(cases)])
        out.sizes = Before(sizes)
        return out

    def finer(*cases):
        return checking.finer_there(answer([(c[0], c[2]) for c in cases], [c[2] for c in cases]), answer([(c[1], c[3]) for c in cases]))

    check("finer where it decides; another load case far from it, at the smallest element there is, does not matter",
          finer((1.43, 1.2, 0.384, 0.169), (3.5, 3.4, 0.0556, 0.0493)))
    check("... near it, at the smallest element there is: as fine as it gets", finer((1.43, 1.2, 0.384, 0.169), (1.5, 1.45, 0.0556, 0.0493)))
    check("... near it and simply not finer: no second answer", not finer((1.43, 1.2, 0.384, 0.169), (1.5, 1.45, 1.5, 1.4)))
    check("the deciding place at the smallest element there is: could not be checked finer", not finer((1.43, 1.2, 0.0556, 0.0493), (3.5, 3.4, 0.4, 0.2)))
    check("a case that turned into the deciding one has to be finer too", not finer((1.43, 1.4, 0.4, 0.2), (3.0, 1.2, 1.5, 1.4)))
    first = answer([(1.43, 0.334)], [9.0, 0.6])  # (the deciding place moves from x = 0 to x = 1, where the elements were 0.6 mm long)
    moved = checking.Answer(safety=1.4, cases=[{"id": 0, "safety": 1.4, "places": [[[1, 0, 0], 0.26]]}])
    check("... compared with the elements that were at the same place before", checking.finer_there(first, moved))

    held = [{"face": "Face1", "label": "Fixed 1", "band": 1.0, "coarser": 1.0}]
    # an edge at its cap, its elements as small as they get: the place beside it sets the number, and only that has to be finer
    def beside(rim, rim_edge, away_edge, mean):
        return [{"id": "1", "label": "Case 1", "movement": 0.1, "away": {"safety": 2.0, "stress": 100.0, "at": [9, 0, 0], "edge": away_edge},
                 "rims": {"Face1": {"safety": 200.0 / rim, "stress": rim, "at": [1, 0, 0], "mean": mean, "edge": rim_edge}}}]

    coarse = checking.judged(beside(250, 0.052, 0.53, 250), beside(200, 0.1, 0.53, 200), None, held)
    check("an edge at its cap: the place beside it is the deciding one", checking.deciding(coarse) == [([9, 0, 0], 0.53)] and coarse["stress"] > 109.9, coarse["cases"])
    fine = checking.judged(beside(310, 0.047, 0.37, 310), None, coarse["rims"], held)
    rough = checking.judged(beside(310, 0.047, 0.5, 310), None, coarse["rims"], held)
    before = checking.Answer(coarse)
    before.sizes = Before({9: 0.53, 1: 0.052})
    check("... and the finer check passes when that got finer", checking.finer_there(before, fine) and not checking.finer_there(before, rough))
    settled = checking.judged(beside(250, 0.4, 0.53, 250), beside(249, 0.8, 0.53, 249), None, held)
    check("... an edge that counts in full decides itself", checking.deciding(settled) == [([1, 0, 0], 0.4)], settled["cases"])
    out = checking.judged(rows((100, 160), (50, 61)), rows((100, 125), (50, 50)), None, held)
    said = " ".join(score.at_rims(out["rims"], out))
    check("grown in both: a tenth more than beside it counts, and it is said", abs(out["stress"] - 110) < 1e-9 and abs(out["safety"] - 200 / 110) < 1e-9
          and not any(r["share"] for r in out["rims"]) and "depends on the mesh" in said and "up to a tenth" in said and "settled" not in said, (out, said))
    out = checking.judged(rows((100, 160), (50, 125)), rows((100, 125), (50, 124)), None, held)
    check("grown in one case, settled in the other: that one counts there in full", abs(out["safety"] - 1.6) < 1e-9 and out["at"] == [1, 0, 0]
          and [round(c["safety"], 4) for c in out["cases"]] == [1.8182, 1.6] and out["stress"] == 125, out)
    def grown(times, peak=150):
        return checking.judged(rows((100, peak)), rows((100, peak / times)), None, held)

    check("settled: it counts, nothing to say", abs(grown(1.015)["stress"] - 150) < 1e-9
          and score.at_rims(grown(1.015)["rims"], grown(1.015)) == [], grown(1.015)["stress"])
    half = grown(1.06)
    said = " ".join(score.at_rims(half["rims"], half))
    check("half way: half of it counts, in the stress and in the safety factor", abs(half["stress"] - 125) < 1e-6 and abs(half["safety"] - 200 / 125) < 1e-6
          and "only partly" in said, (half, said))
    check("a rim less than a tenth above the rest counts as it is, whatever it grew by", abs(grown(1.3, 107)["stress"] - 107) < 1e-9, grown(1.3, 107)["stress"])
    curve = [grown(1.0 + 0.001 * k)["stress"] for k in range(151)]
    check("it goes over evenly, without a jump", all(0 <= a - b < 0.7 for a, b in zip(curve, curve[1:])) and curve[0] == 150 and abs(curve[-1] - 110) < 1e-9,
          max(a - b for a, b in zip(curve, curve[1:])))
    out = checking.judged(rows((100, 160, 100)), rows((100, 125, 99)), None, held)
    check("the mean along the rim says how much it grew, not one point", out["stress"] == 160 and abs(out["rims"][0]["times"] - 100 / 99) < 1e-9, out)
    out = checking.judged(rows((100, 160)), None, None, held)
    check("no second mesh: the rim counts", abs(out["safety"] - 1.25) < 1e-9 and "could not be compared" in " ".join(score.at_rims(out["rims"], out)), out)
    first = checking.judged(rows((100, 160)), rows((100, 125)), None, held)
    out = checking.judged(rows((101, 190)), None, first["rims"], held)
    check("a finer check keeps what the first found out", abs(out["safety"] - 200 / 111.1) < 1e-9, out["safety"])
    # the study shows no safety factor above 15: that comes last, after the tenth at the rim (2026-12-24: 15 / 1.1 = 13.64 was shown)
    for own, wanted in ((16.0, 16.0 / 1.1), (16.6, 15.0), (400.0, 15.0)):
        strong = [dict(row, away=dict(row["away"], safety=own)) for row in rows((100, 200))]
        strong[0]["rims"]["Face1"]["safety"] = own / 2.0
        out = checking.judged(strong, [dict(strong[0], rims={"Face1": dict(strong[0]["rims"]["Face1"], mean=100.0)})], None, held)
        check("a true safety factor of %g beside a rim: %.4g" % (own, wanted), abs(out["safety"] - wanted) < 1e-6 and abs(out["cases"][0]["surely"] - wanted) < 1e-6, out)
    check("a rim far below the rest needs no second mesh", not checking.may_matter(rows((100, 60))) and checking.may_matter(rows((100, 70))))


def hole_of(body, radius):
    return next("Face%d" % i for i, f in enumerate(body.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCylinder"
                and abs(f.Surface.Radius - radius) < 1e-6)


def held_part(doc, shape, held, loaded, force, name="Plate", element_size=0.0):
    """The check's answer for a steel part: held(body) and loaded(body) are the names of a face, force a vector in N."""
    from fission180 import material, shape_setup, shape_study_check as checking, simulation as sim

    body = make_body(doc, shape, name)
    material.assign(body, "steel")
    study = sim.create_study(doc, "static_stress", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, held(body))])
    size = sum(c * c for c in force) ** 0.5
    sim.add_item(study, "load", "force", [(body, loaded(body))], {"magnitude": size, "direction": "vector", "vector": [c / size for c in force]})
    found = checking.check_part(body.Shape, shape_setup.setup_of(study), element_size, timeout=600)
    print("   %s: safety %.4g, %.4g MPa at %s, %s nodes, %s s; rims %s" % (name, found["safety"], found["stress"], found["at"], found["nodes"], found["seconds"], [
        (r["face"], round(r["stress"], 1), "x %.3f" % r["times"], "share %.2f" % r["share"]) for r in found["rims"]]), found["notes"], flush=True)
    return found


def the_hold():
    """The stress at the rim of what is held: where it grows with every finer mesh it does not count, where it settles it does.
    A plate held by a hole, pulled in its plane and pushed across it; a plate pulled over a second hole (Peterson); bars held by
    an end (the beam formula where the band ends); a rib that is too weak right at the hold, and an arm in the middle of one."""
    import FreeCAD as App
    import Part

    doc = new_doc("ShapeHold")
    end = lambda x: lambda b: one_face(b, at("x", x))  # noqa: E731
    plate = Part.makeBox(120, 60, 10).cut(Part.makeCylinder(4, 10, App.Vector(30, 30, 0)))
    found = held_part(doc, plate, lambda b: hole_of(b, 4.0), end(120.0), (0, 1100, 0), "Aside")
    rim = max(found["rims"], key=lambda r: r["stress"])
    check("pulled in its plane: the rim is real, it counts, the plate is too weak", rim["share"] == 1.0 and rim["stress"] <= found["stress"] < 1.02 * rim["stress"]
          and found["safety"] < 2.0 and not found["notes"], (found["safety"], found["stress"], rim["stress"], rim["times"], found["notes"]))
    # (the same on five meshes elsewhere, aluminium, 500 N: 80.8 MPa; generative-3.md)
    near("... the stress another program run found, in proportion to the load", found["stress"], 80.77 * 1100 / 500, 0.03)
    # (a hole half as big: aluminium, 500 N came to safety factor 0.87 there; steel, 375 N is the same)
    small = Part.makeBox(120, 60, 10).cut(Part.makeCylinder(2, 10, App.Vector(30, 30, 0)))
    found = held_part(doc, small, lambda b: hole_of(b, 2.0), end(120.0), (0, 375, 0), "Aside, radius 2")
    near("a hole of 2 mm radius, pulled in its plane: far too weak", found["safety"], 0.87, 0.05)
    found = held_part(doc, plate, lambda b: hole_of(b, 4.0), end(120.0), (0, 0, -500), "Across")
    rim = max(found["rims"], key=lambda r: r["stress"])
    check("pushed across: the rim grows, it counts with a tenth more than beside it, and it is said", not rim["share"] and found["stress"] < rim["stress"]
          and "depends on the mesh" in " ".join(found["notes"]), (found["stress"], rim["stress"], rim["times"]))
    # (outside a quarter of the radius from the EDGE, 90 degrees, 500 N, the finest of three meshes: held-rim-nodes.npz)
    near("... a tenth more than the finest mesh's stress away from it", found["stress"], 1.1 * 119.8, 0.05)

    width, thick, bore, grip, force = 40.0, 10.0, 10.0, 4.5, 8000.0
    strip = Part.makeBox(180, width, thick)
    for radius, x in ((grip, 30.0), (bore / 2, 120.0)):
        strip = strip.cut(Part.makeCylinder(radius, thick, App.Vector(x, width / 2, 0)))
    found = held_part(doc, strip, lambda b: hole_of(b, grip), end(180.0), (force, 0, 0), "Strip", 2.0)
    # Peterson, a hole in the middle of a strip, on the net section (Heywood's formula for its chart 4.1)
    peterson = (2.0 + (1.0 - bore / width) ** 3) * force / ((width - bore) * thick)
    rim = found["rims"][0]
    check("a strip pulled over its second hole: at least Peterson's hole counts, at most the rim or a tenth more", 0.0 <= rim["share"] <= 1.0
          and 0.97 * peterson < found["stress"] <= max(rim["stress"], 1.13 * peterson), (rim, found["stress"], peterson))

    # (a held end cannot shrink sideways: a little less than the beam formula. The finest of five meshes, 0.2 of the smaller side away
    # from the hold: generative-3.md, for 200 N. The smaller side is right for both: bent over it and over the bigger one)
    for name, (b, h, finest) in {"Bar, 20 high": (10.0, 20.0, 28.19), "Bar, 10 high": (20.0, 10.0, 2 * 28.03)}.items():
        found = held_part(doc, Part.makeBox(100, b, h), end(0.0), end(100.0), (0, 0, -200), name)
        near("%s, held by its end: a tenth more than the finest mesh beside the edge" % name, found["stress"], 1.1 * finest, 0.03)
        near("%s: the beam formula where the band ends" % name, found["stress"] / 1.1, 6 * 200.0 * (100 - found["rims"][0]["band"]) / (b * h * h), 0.06)

    rib = Part.makeBox(40, 5, 5).fuse(Part.makeBox(20, 30, 30, App.Vector(40, -12.5, -12.5))).removeSplitter()
    found = held_part(doc, rib, end(0.0), end(60.0), (0, 0, -60), "Rib")
    by_hand = 6 * 60.0 * 60.0 / 5**3
    check("a rib that is too weak right at the hold is still too weak", found["safety"] < 1.3 and 0.95 * by_hand < found["stress"] < 1.45 * by_hand,
          (found["safety"], found["stress"], by_hand))

    # a tube held by its whole bore, with a flat arm half way along that is thinnest where it meets the tube: far from both edges
    points = [App.Vector(4.5, -2, 13.5), App.Vector(20, -8, 13.5), App.Vector(60, -8, 13.5), App.Vector(60, 8, 13.5), App.Vector(20, 8, 13.5), App.Vector(4.5, 2, 13.5)]
    arm = Part.Face(Part.makePolygon(points + points[:1])).extrude(App.Vector(0, 0, 3))
    tube = Part.makeCylinder(5, 30).fuse(arm).cut(Part.makeCylinder(4, 30)).removeSplitter()
    found = held_part(doc, tube, lambda b: hole_of(b, 4.0), end(60.0), (2000, 0, 0), "Middle")
    by_hand = 2000.0 / (4.4 * 3)  # (the neck's section where the round tube begins)
    check("a section too weak in the middle of a hold is found: the band goes round the edges only", found["safety"] < 1.5 and found["stress"] > by_hand
          and 12 < found["at"][2] < 18 and found["at"][0] < 7 and found["stress"] == max(found["stress"], *(r["stress"] for r in found["rims"])),
          (found["safety"], found["stress"], by_hand, found["at"]))
    App.closeDocument(doc.Name)


def the_stepped():
    """Nothing but its own weight, 20 % to stay, the far end kept: a bar in two steps, drawn by hand, is the measure (the engine's
    review, 2026-12-24: it had passed a shape that sagged 4.6 times as much as good). CalculiX checks both."""
    import FreeCAD as App
    import Part

    from fission180 import material, shape_setup, shape_study, shape_study_check, shape_study_core as score, simulation as sim

    doc = new_doc("ShapeStepped")
    body = make_body(doc, Part.makeBox(400, 60, 100), "Shelf")
    material.assign(body, "steel")
    study = sim.create_study(doc, "shape_optimization", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, one_face(body, at("x", 0.0)))])
    sim.set_case_gravity(study, sim.load_cases(study)[0]["id"], {"on": True, "direction": [0, 0, -1], "g": 9806.65})
    shape_study.add_region(study, [(body, one_face(body, at("x", 400.0)))])
    shape_study.set_criteria(study, {"percent": 20.0, "cube": 10.0, "keep_loaded": False})
    steps = [((380, 0, 0), (20, 60, 100)), ((0, 20, 10), (200, 20, 70)), ((200, 20, 30), (180, 20, 30))]
    steps = [Part.makeBox(*sizes, App.Vector(*place)) for place, sizes in steps]
    hand = steps[0].fuse(steps[1:]).removeSplitter()
    near("the bar in two steps weighs about as much", hand.Volume, 0.2 * 400 * 60 * 100, 0.08)
    drawn = shape_study_check.check_part(hand, shape_setup.setup_of(study), timeout=200)
    print("   by hand", drawn["movement"], drawn["mass"], flush=True)
    # Known (2026-12-24): with cubes of 10 mm the shape is a truss that sags 1.4 times as much as this bar, and 3 times as much as two
    # straight ribs of 20 x 20 mm from the wall to the end's middle. So it must be called poor; finer cubes, as it advises, do it.
    for cube in (10.0, 20.0 / 3.0):
        shape_study.set_criteria(study, {"percent": 20.0, "cube": cube, "keep_loaded": False})
        done = solve(study)
        if not done:
            continue
        moved = done["new"]["movement"]
        good, said = moved < 1.2 * drawn["movement"], done["text"].startswith("This shape is poor")
        check("own weight, 20 %%, cubes of %.3g mm: as good as the bar drawn by hand, or called poor" % cube, good or (said and score.tone(done) == "amber"),
              (moved, drawn["movement"], done["text"], done["met"]))
        check("own weight, 20 %%, cubes of %.3g mm: the check and the estimate" % cube, 1 / 1.5 < moved / done["estimate"]["movement"] < 1.5, (moved, done["estimate"]))
    check("own weight, 20 %: with the finer cubes it is as good", bool(done) and good, moved)
    App.closeDocument(doc.Name)


def slot_round(height):
    """How round the corners of the stand-in's slot are, mm."""
    return min(2.0, 0.4 * height)


class StandIns:
    """A shape worked out in no time: a slot through the bar's middle, `width` mm high (a list: one for each try)."""

    def __init__(self, widths=(5.5,), length=60.0, movement=0.0, notes=(), met=True):
        from fission180 import shape_study, shape_study_make

        self.notes, self.met = list(notes), met
        self.movement = movement  # what it estimates, mm (0: nothing, so the check has nothing to disagree with)
        self.widths, self.length, self.asked = list(widths), length, []
        self.places = [(shape_study, "optimize", self.optimize), (shape_study_make, "made", self.made)]
        self.now = None

    def __enter__(self):
        self.old = [(m, n, getattr(m, n)) for m, n, _f in self.places]
        for module, name, fn in self.places:
            setattr(module, name, fn)
        return self

    def __exit__(self, *_exc):
        for module, name, fn in self.old:
            setattr(module, name, fn)

    def optimize(self, problem, options, progress):
        import numpy as np

        from fission180 import voxel_core

        self.asked.append(options)
        self.now = self.widths.pop(0) if len(self.widths) > 1 else self.widths[0]
        solid = problem.design | problem.keep
        middle = problem.grid.centers() - (problem.grid.origin + problem.grid.step * np.array(problem.grid.shape) / 2.0)
        slot = (np.abs(middle[..., 0]) < self.length / 2) & (np.abs(middle[..., 2]) < self.now / 2) & ~problem.keep
        density = (solid & ~slot).astype(np.float32)
        for i in range(5):
            if progress(i / 5.0, "Round %d" % i, density) is False:
                raise voxel_core.Stopped("stopped")
        return voxel_core.Result(density, part=float(density.sum() / solid.sum()), stress=density * 10.0, movement=self.movement,
                                 notes=self.notes, met=self.met)

    def made(self, folder, grid, density, shape, keep=(), volume=None, known=None, tell=None, **_more):
        import FreeCAD as App
        import numpy as np
        import Part

        whole = Part.Shape()
        whole.importBrepFromString(shape)
        box = whole.BoundBox
        slot = Part.makeBox(self.length, box.YLength + 2, self.now)
        slot = slot.makeFillet(slot_round(self.now), [e for e in slot.Edges if e.BoundBox.YLength > box.YLength])  # (sharp corners would be a true weakness)
        slot.translate(box.Center - App.Vector(self.length / 2, box.YLength / 2 + 1, self.now / 2))
        cut = whole.cut(slot)
        cut.exportBrep(os.path.join(folder, "solid.brep"))
        points, triangles = cut.tessellate(0.1)
        return {"solid": os.path.join(folder, "solid.brep"), "points": np.array([tuple(p) for p in points]),
                "triangles": np.array(triangles), "facts": {"valid": True, "watertight": True}}


def the_study():
    """The study from its criteria to its kept result; undo, copy, save and reopen."""
    import tempfile

    import FreeCAD as App

    from fission180 import shape_study, shape_study_check as checking, shape_study_core as score, simulation as sim, simulation_core as core

    doc = new_doc()
    doc.UndoMode = 1
    body, study = cantilever(doc, kind="shape_optimization")
    check("a new study: the stiffest at 30 %, nothing missing", shape_study.criteria(study)["percent"] == 30.0
          and sim.precheck(study) == [], sim.precheck(study))
    shape_study.set_criteria(study, {"percent": 60.0, "safety": 1.5})
    edge = next("Edge%d" % i for i, e in enumerate(body.Shape.Edges, 1) if e.CenterOfMass.z > 9.9 and e.CenterOfMass.x == 50)
    try:
        shape_study.add_region(study, [(body, edge)])
        check("faces deep on an edge are refused", False)
    except sim.SimulationError as exc:
        check("faces deep on an edge are refused", "Box, Cylinder or Sphere" in str(exc), exc)
    region = shape_study.add_region(study, [(body, edge)], {"shape": "sphere", "radius": 5.0})
    check("a region is of the study, not of a load case", sim.items(study, "preserve", "7") == [region]
          and sim.item_data(region).get("case") is None, sim.item_data(region))
    with StandIns() as fake:
        job = sim.Job(study)
        seen = set()
        while job.poll() == "running":
            seen.add(job.stage)
        check("it solves in its stages", job.state == "done" and seen >= {"model", "shape", "body", "check"}, (job.state, job.message, seen))
        check("no scratch design is left", list(App.listDocuments()) == [doc.Name] and App.ActiveDocument is doc)
        done = shape_study.found(study)
        near("part that stays", done["part"], 1 - (60 * 5.5 - (4 - math.pi) * slot_round(5.5) ** 2) / 1000.0, 1e-6)
        check("the original, the target and the new part", done["original"]["safety"] > done["new"]["safety"] > 1
              and abs(done["target"]["mass"] - 0.6 * 0.158) < 1e-9 and done["state"] == "good", done)
        check("what the engine was asked", fake.asked[0].part == 0.6 and fake.asked[0].goal == "stiff")
        check("not out of date", not sim.out_of_date(study))
        shape_study.set_criteria(study, {"safety": 14.0})
        check("another criterion: out of date", sim.out_of_date(study))
        sim.solve(study)
        done = shape_study.found(study)
        check("weaker than asked for is weak, and says what to do", done["state"] == "weak" and "too weak as it is" in done["advice"]["text"], done["text"])
        # (widths far from 1.5 on every machine's mesh, and from twice that, where one mesh is enough: 9 mm has 0.14, 8.6 0.25, 7.4 0.83, 7 1.12,
        # 4 3.76 on the first mesh and 2.93 on the third, 2 4.76. The body of 4 mm had 2.92 on Windows where 3 was asked)
        shape_study.set_criteria(study, {"goal": "light", "safety": 1.5})
        fake.widths, fake.asked = [9.0, 8.6, 4.0], []
        sim.solve(study)
        done = shape_study.found(study)
        check("the lightest: tried again, stronger, until the check agrees", done["state"] == "good" and abs(done["part"] - 0.762) < 0.002
              and fake.asked[2].safety > fake.asked[1].safety > fake.asked[0].safety == 1.5, (done["tries"], done["text"]))
        # one that holds with half as much again to spare is no end: once more, between it and the one that just failed
        fake.widths, fake.asked = [9.0, 8.6, 2.0, 4.0], []  # (and 4 mm again, the same body: the end)
        sim.solve(study)
        done = shape_study.found(study)
        check("... and lighter again when it came out much too strong", done["tries"] == 5 and done["state"] == "good" and len(fake.asked) == 5
              and fake.asked[1].safety < fake.asked[3].safety < fake.asked[2].safety and abs(done["part"] - 0.762) < 0.002, (done["tries"], done["part"], done["text"]))
        fake.widths, fake.asked = [9.0, 8.6, 2.0, 7.4, 7.0], []  # (both of the lighter ones are too weak)
        sim.solve(study)
        done = shape_study.found(study)
        check("... twice at most, and the one that holds is kept", done["tries"] == 5 and done["state"] == "good" and len(fake.asked) == 5
              and abs(done["part"] - 0.881) < 0.002, (done["tries"], done["part"], done["text"]))
        # a try that comes out as a body that was checked already is not checked again, and ends the search
        fake.widths, fake.asked, checked, keep = [9.0, 8.6, 2.0], [], [], checking.Check
        checking.Check = lambda shape, setup, size=0.0, *more: checked.append((round(shape.Volume, 3), size)) or keep(shape, setup, size, *more)
        try:
            sim.solve(study)
        finally:
            checking.Check = keep
        done = shape_study.found(study)
        check("... the same body once more: no second check, and no more tries", (done["tries"], len(fake.asked), done["state"]) == (4, 4, "good")
              and len(checked) == len(set(checked)) and len({volume for volume, _size in checked}) == 3 and abs(done["part"] - 0.881) < 0.002,
              (done["tries"], checked, done["text"]))
        # a new shape is not always a stronger one: five tries, and the best of them stays, not the last
        shape_study.set_criteria(study, {"safety": 1.0})
        fake.widths = [8.0]
        sim.solve(study)
        best = shape_study.found(study)
        shape_study.set_criteria(study, {"safety": round(1.1 * best["new"]["safety"], 3)})
        fake.widths, fake.asked = [8.6, 8.0, 8.8, 8.5, 8.7], []
        sim.solve(study)
        done = shape_study.found(study)
        check("none is strong enough: the best of five tries is kept", (done["tries"], len(fake.asked), done["state"]) == (5, 5, "weak")
              and abs(done["part"] - best["part"]) < 1e-6 and abs(done["new"]["safety"] / best["new"]["safety"] - 1.0) < 1e-6,
              (done["tries"], done["part"], best["part"], done["new"]["safety"], best["new"]["safety"]))
        check("... and it says what most likely does", "best of 5 tries. Most likely enough: the stiffest part at" in done["text"]
              and "typed in Shape Criteria" in done["text"], done["text"])
        check("... its body is the kept one", abs(shape_study.solid_of(study).Volume / body.Shape.Volume - best["part"]) < 1e-6)
        job = sim.Job(study)
        while job.poll() == "running":
            if job.stage == "check":
                job.cancel()
        check("cancelled in the check: the last result stays, nothing else does", job.state == "cancelled"
              and shape_study.found(study) == done and list(App.listDocuments()) == [doc.Name], job.message)
        two = sim.clone_study(study)
        check("Clone Study takes the criteria and regions", shape_study.criteria(two) == shape_study.criteria(study)
              and len(shape_study.regions(two)) == 1 and not sim.summary(two))
        check("a solve is no undo step", doc.UndoCount == 0, doc.UndoNames)
    # the check moves farther than the estimate said: tried again with a tighter limit, until it keeps to the real one
    limit = 1.4 * done["original"]["movement"]
    shape_study.set_criteria(study, {"goal": "light", "safety": 1.0, "movement": limit})
    with StandIns(widths=(6.0, 0.5)) as fake:
        sim.solve(study)
    done = shape_study.found(study)
    check("the lightest within a movement: tried again, stiffer", done["tries"] == 2 and done["state"] == "good"
          and fake.asked[1].movement < fake.asked[0].movement == limit and fake.asked[1].safety == 1.0,
          (done["tries"], done["text"], [a.movement for a in fake.asked], done["original"]["movement"], done["new"]["movement"]))
    shape_study.set_criteria(study, {"movement": 0.0})
    # a narrow pass whose second check, on a finer mesh, gives no answer: no green
    from fission180 import shape_study_check

    real, old = shape_study_check.Check, shape_study.criteria(study)

    class NoFiner(real):
        def poll(self):
            if self.element_size and self.state == "running":
                self._end("failed", "The mesher refused.")
            return super().poll()

    shape_study.set_criteria(study, {"goal": "stiff", "percent": 60.0, "safety": 1.8})
    shape_study_check.Check = NoFiner
    try:
        with StandIns():
            sim.solve(study)
    finally:
        shape_study_check.Check = real
    done = shape_study.found(study)
    check("no green without the second answer, with the first number and the reason", done["state"] == "unknown"
          and "safety factor %.3g, wanted 1.8" % done["new"]["safety"] in done["text"] and done["text"].endswith("The mesher refused."), done["text"])
    # a narrow pass that gets worse with a finer mesh by more than what is left: a third mesh; settled there it is green, else amber

    def meshes(*numbers):
        """The solve with a check whose safety factor is numbers[n] on the n-th mesh of the new body: (result, how many it asked for)."""
        asked = []

        class Said(real):
            def _done(self, rows, job):
                super()._done(rows, job)
                if self.like is not None or self.shape.Volume < 0.95 * body.Shape.Volume:
                    asked.append(self.element_size)
                    self.result["safety"] = numbers[len(asked) - 1]

        shape_study_check.Check = Said
        try:
            with StandIns():
                sim.solve(study)
        finally:
            shape_study_check.Check = real
        return shape_study.found(study), len(asked)

    shape_study.set_criteria(study, {"safety": 1.5})
    done, count = meshes(1.80, 1.75)
    check("with it, green, and both are said", count == 2 and done["state"] == "good"
          and any("made twice" in n for n in sim.summary(study)["notes"]), (count, done["text"], sim.summary(study)["notes"]))
    done, count = meshes(1.80, 1.62, 1.61)
    check("... it settles on the third mesh: green, all three are said", count == 3 and done["state"] == "good" and done["new"]["safety"] == 1.61
          and any("1.8, 1.62 and 1.61" in n for n in sim.summary(study)["notes"]), (count, done["text"]))
    done, count = meshes(1.80, 1.62, 1.51)
    check("... it goes on getting worse: no pass, amber, a heavier part is offered", count == 3 and done["state"] == "unknown" and score.tone(done) == "amber"
          and "still got worse with every finer mesh (the last time by 7.3 %)" in done["text"] and (done["advice"] or {}).get("percent"),
          (count, done["text"], done["advice"]))
    # a part that was too weak and one stronger than it has to be: the weight between them is offered
    shape_study.set_criteria(study, {"goal": "stiff", "percent": 30.0, "safety": 2.5})
    with StandIns(widths=(9.0,)):
        sim.solve(study)
    weak = shape_study.found(study)
    shape_study.set_criteria(study, {"percent": 80.0})
    with StandIns(widths=(2.0,)):
        sim.solve(study)
    done = shape_study.found(study)
    check("the weight between a weak and a much too strong try is offered", weak["state"] == "weak" and done["state"] == "good"
          and 100 * weak["part"] < (done["advice"] or {}).get("percent", 0) < 100 * done["part"], (weak["text"], weak["part"], done["text"], done["part"], done["advice"]))
    # an inch design reads inches, in every sentence of the result and before it
    metric, doc.UnitSystem = doc.UnitSystem, doc.getEnumerationsOfProperty("UnitSystem")[3]
    try:
        shape_study.set_criteria(study, {"goal": "light", "safety": 1.5, "movement": 0.001, "cube": 9.0})
        with StandIns():
            sim.solve(study)
        done = shape_study.found(study)
        words = [done["text"], done["doubt"], (done["advice"] or {}).get("text")] + sim.summary(study)["notes"] + [
            t for _level, t in shape_study.precheck(study)]
        check("an inch design: no sentence in mm", "It moves too far" in done["text"] and " in, allowed 3.94e-5 in." in done["text"]
              and any("for cubes of 0.197 in" in w for w in words if w) and not any(" mm" in w for w in words if w), words)
    finally:
        doc.UnitSystem = metric
    shape_study.set_criteria(study, old)
    with StandIns(movement=0.1):
        old = shape_study.criteria(study)
        shape_study.set_criteria(study, {"goal": "stiff", "percent": 60.0, "safety": 1.5, "detail": "coarse"})
        sim.solve(study)
        off = shape_study.found(study)
        check("an estimate far from the check: not said to be strong, with the reason, a finer detail offered",
              off["state"] == "unknown" and "estimated 0.1 mm" in off["doubt"] and off["advice"]["detail"] == "medium", (off["text"], off["doubt"]))
        shape_study.set_criteria(study, {"percent": 5.0})
        job = sim.Job(study)
        job.wait(100)
        check("too little for the cubes: said before anything is worked out", job.state == "failed" and "at least" in job.message,
              (job.state, job.message))
        shape_study.set_criteria(study, old)
    with StandIns():
        sim.solve(study)
        done = shape_study.found(study)
    points, triangles, stress = shape_study.mesh_of(study)
    check("its surface is kept", len(points) > 10 and len(triangles) > 10 and stress.max() == 10.0)
    path = os.path.join(tempfile.mkdtemp(), "shape.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    study = sim.studies(doc)[0]
    check("save and reopen: the result", shape_study.found(study) == done)
    near("save and reopen: the body", shape_study.solid_of(study).Volume, done["new"]["volume"], 1e-6)
    check("save and reopen: not out of date, the region there", not sim.out_of_date(study) and len(shape_study.regions(study)) == 1)
    item = sim.items(study, "constraint")[0]
    sim.delete_item(item)
    said = [t for _l, t in sim.precheck(study)]
    check("nothing holds it: said before the solve", any("Nothing holds" in t for t in said), said)
    body = sim.study_bodies(study)[0]
    sim.add_item(study, "constraint", "remote", [(body, one_face(body, at("x", 0.0)))], {"point": [0, 0, 0]})
    said = [t for _l, t in sim.precheck(study)]
    check("what cannot be used is refused with the reason", any("Remote constraint" in t and "Suppress" in t for t in said), said)
    check("refused in other study types", bool(core.kind_info("preserve", "region")["family"]))
    App.closeDocument(doc.Name)


def the_body():
    """Create Body: a step in the design, the original kept, the check beside it, one Undo; later steps go on it; mesh."""
    import tempfile

    import FreeCAD as App
    import Part

    from fission180 import bodies, shape_study, shape_study_body, shape_study_check, simulation as sim, simulation_core as core

    doc = new_doc("ShapeBody")
    doc.UndoMode = 1
    body, study = cantilever(doc, kind="shape_optimization")
    shape_study.set_criteria(study, {"percent": 60.0, "safety": 1.5})
    with StandIns(widths=(4.0,)):  # (over twice what is asked on every machine: one mesh, like the study's own)
        sim.solve(study)
    done = shape_study.found(study)
    names = {o.Name for o in doc.Objects}
    made, checked = shape_study_body.create(study)
    made_name, volume = made.Name, made.Shape.Volume
    near("the body is the shape found", made.Shape.Volume, done["new"]["volume"], 1e-6)
    check("one undo step", doc.UndoNames[:1] == ["Create Optimized Body"], doc.UndoNames)
    check("its own step in the timeline", getattr(made.Tip, "Fission180Type", "") == shape_study_body.TYPE, made.Tip.Label)
    check("the original is as it was", abs(body.Shape.Volume - 20000) < 1e-6)
    check("a second study, of the new body", len(sim.studies(doc)) == 2 and sim.study_bodies(checked) == [made], checked.Label)
    sim.solve(checked)
    stats = sim.summary(checked)["stats"]
    from fission180 import appearance, simulation_results

    said = simulation_results.verdict(checked)
    check("green in the study, green in its check", done["state"] == "good" and said[0] != "below", (done["text"], said))
    check("other studies keep the usual target", simulation_results.targets_of(study) == (3.0, 6.0))
    check("it looks like the original", appearance.shown_look(made) == appearance.shown_look(body), appearance.shown_look(made))
    # (the card may say up to a tenth less: a held edge counts more there, and its mesh is finer)
    check("it says what the check said: safety", 0.98 < stats["safety"]["min"] / done["new"]["safety"] < 1.12, (stats["safety"]["min"], done["new"]["safety"]))
    # (the study's usual mesh is stiffer than the check's: 0.1896 mm, 0.1945 mm, and 0.2001 mm on a fine one)
    near("it says what the check said: movement", stats["displacement"]["max"], done["new"]["movement"], 0.04)
    check("making the body does not make the study out of date", not sim.out_of_date(study))
    doc.openTransaction("Cut")
    cut = made.newObject("PartDesign::SubtractiveBox", "Cut")
    cut.Length, cut.Width, cut.Height = 5, 30, 2
    doc.recompute()
    doc.commitTransaction()
    check("later steps go on it", made.Shape.isValid() and made.Shape.Volume < done["new"]["volume"] - 10, made.Shape.Volume)
    while doc.UndoCount:
        doc.undo()
    # (what a solve wrote is not in the undo history, of any study: the next solve sweeps it out, as sim._orphans finds it)
    left = {o.Name for o in doc.Objects} - names - {o.Name for o in sim._orphans(doc)}
    check("Undo takes all of it back", not left and bodies.alive(body) and len(sim.studies(doc)) == 1, left)
    doc.redo()
    check("Redo brings it again", len(sim.studies(doc)) == 2 and any(o.Label == "Bar, optimized" for o in doc.Objects), doc.RedoNames)
    old, text = shape_study_check.make_study, shape_study.found(study)

    def no_study(d, new, *_args, **_more):
        sim.create_study(d, "static_stress", "Half", [new])
        raise core.SimulationError("The face of Force 1 is gone.")

    # the check could not run: the person can still take the body, it is called what it is
    was = sim.summary(study)
    sim._save(study, sim.RESULT_PROP, dict(was, shape=dict(text, state="unknown", new={"mass": 0.1, "volume": 12800.0})))
    shape_study_check.make_study = no_study
    try:
        unsure, none = shape_study_body.create(study)
    finally:
        shape_study_check.make_study = old
        sim._save(study, sim.RESULT_PROP, was)
    check("a body without a check is called so, with no half study", none is None and unsure.Label == "Bar, optimized (not checked)"
          and len(sim.studies(doc)) == 2, (unsure.Label, [s.Label for s in sim.studies(doc)]))
    doc.undo()
    mesh, none = shape_study_body.create(study, "mesh")
    check("a mesh body, closed", none is None and any(o.isDerivedFrom("Mesh::Feature") for o in doc.Objects), mesh.Label)
    path = os.path.join(tempfile.mkdtemp(), "made.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    made = doc.getObject(made_name)
    made.Tip.touch()
    doc.recompute()
    near("saved, opened and worked out again: the same body", made.Shape.Volume, volume, 1e-9)
    check("still a step of its own, valid", getattr(made.Tip, "Fission180Type", "") == shape_study_body.TYPE and made.isValid(), made.Tip.Label)
    check("its check is still there", len(sim.studies(doc)) == 2 and any(sim.study_bodies(s) == [made] for s in sim.studies(doc)))
    # out to files, by the program's own export
    import Mesh

    from fission180 import export

    folder = tempfile.mkdtemp()
    back = os.path.join(folder, "made.step")
    export.export_step([made], back)
    near("its STEP is the body", Part.read(back).Volume, volume, 1e-6)
    printed = next(o for o in doc.Objects if o.isDerivedFrom("Mesh::Feature"))
    for words, thing in (("the body", made), ("the mesh body", printed)):
        for fmt in [f[0] for f in export.FORMATS if f[1] in (".stl", ".3mf")]:
            path = os.path.join(folder, "%s %s%s" % (thing.Name, len(os.listdir(folder)), export.extension_of(fmt)))
            export.export_mesh_files(doc, [thing], fmt, path)
            mesh = Mesh.Mesh(path)
            check("%s as %s: closed" % (words, fmt), mesh.isSolid() and mesh.countComponents() == 1, mesh.CountFacets)
            near("%s as %s: as big" % (words, fmt), mesh.Volume, volume, 1e-4)
    App.closeDocument(doc.Name)


def the_tools():
    """The AI tools from an empty study to the checked body."""
    import FreeCAD as App

    from fission180 import simulation as sim
    from fission180.ai import executor, headless

    host = headless.HeadlessHost()

    def call(tool, _bad=False, **args):
        answer = executor.run(tool, args, host)
        text = answer["text"]
        check("%s %s" % (tool, "is refused" if _bad else "answers"), bool(answer.get("is_error")) == _bad, text[:260])
        return text

    import Part

    from fission180 import material

    doc = new_doc("ShapeTools")
    doc.UndoMode = 1
    body = make_body(doc, Part.makeBox(100, 20, 10), "Bar")
    material.assign(body, "steel")
    call("create_study", type="shape_optimization")
    call("add_constraint", kind="fixed", on=[{"face": {"normal": [-1, 0, 0], "count": 1}}])
    call("add_load", kind="force", magnitude=100, vector=[0, 0, -1], on=[{"face": {"normal": [1, 0, 0], "count": 1}}])
    call("study_settings", shape={"percent": 60, "mirror": ["y"], "safety": 1.5})
    call("study_settings", True, shape={"mass_g": 5000})
    call("study_settings", True, mesh_size=5)
    call("preserve_region", on=[{"face": {"normal": [0, 0, 1], "count": 1}}], depth=2)
    call("create_optimized_body", True)
    said = call("study_setup")
    check("study_setup has the criteria", "mirror" in said)
    call("precheck_study")
    with StandIns():
        said = call("solve_study")
        check("it says how strong it is", "safety factor" in said and "% of the weight" in said, said[:300])
        said = call("study_results")
        check("the three columns", all(w in said for w in ("original", "target", "strong_enough")))
        call("create_optimized_body")
        check("the check is solved", len(sim.studies(doc)) == 2 and bool(sim.summary(sim.studies(doc)[1])))
        call("study_settings", shape={"safety": 14.0}, study=sim.studies(doc)[0].Name)
        call("solve_study", study=sim.studies(doc)[0].Name)
        call("create_optimized_body", True, study=sim.studies(doc)[0].Name)
    App.closeDocument(doc.Name)


def the_whole():
    """The real engine, the real body and the real check, on coarse cubes: a bar held at one end, 35 % and even in Y and Z."""
    import tempfile

    import FreeCAD as App
    import Mesh
    import MeshPart

    from fission180 import shape_setup, shape_study, shape_study_body, simulation as sim

    doc = new_doc("ShapeWhole")
    doc.UndoMode = 1
    body, study = cantilever(doc, (100.0, 20.0, 40.0), 500.0, "shape_optimization")
    shape_study.set_criteria(study, {"percent": 35.0, "cube": 2.5, "mirror": [False, True, True], "depth": 3.0})
    job = sim.Job(study)
    seen = []

    def look():
        if job.density is not None and (not seen or seen[-1] is not job.density):
            seen.append(job.density)

    job.wait(1500, idle=look)
    check("the real thing solves", job.state == "done", (job.state, job.message, job.timings))
    if job.state != "done":
        return
    done = shape_study.found(study)
    check("the shape was seen growing", len(seen) > 3, len(seen))
    near("the weight asked for", done["part"], 0.35, 0.02)
    near("the check agrees with the estimate on the cubes: movement", done["new"]["movement"], done["estimate"]["movement"], 0.1)
    # beam: F L^3 / 3 E I + shear F L / (5/6 G A)
    e = shape_setup.setup_of(study).material["youngs_mpa"]
    by_hand = 500 * 100.0**3 / (3 * e * 20 * 40**3 / 12.0) + 500 * 100.0 / (5 / 6.0 * e / 2.6 * 800)
    near("the original by the beam formula", done["original"]["movement"], by_hand, 0.03)
    solid = shape_study.solid_of(study)
    check("one closed body", solid.isValid() and len(solid.Solids) == 1 and solid.isClosed(), len(solid.Faces))
    near("the held face is whole", sum(f.Area for f in solid.Faces if at("x", 0.0, 0.02)(f)), 800.0, 1e-4)
    near("the loaded face is whole", sum(f.Area for f in solid.Faces if at("x", 100.0, 0.02)(f)), 800.0, 1e-4)
    box, middle = solid.BoundBox, solid.CenterOfMass
    check("nothing sticks out", box.XMin > -1e-3 and box.XMax < 100.001 and box.YMin > -1e-3 and box.YMax < 20.001
          and box.ZMin > -1e-3 and box.ZMax < 40.001, box)
    check("even in Y and Z", abs(middle.y - 10) < 0.05 and abs(middle.z - 20) < 0.05, middle)
    stiffer = 20.0 * 40**3 / 12 * 0.35  # (a solid bar as light as this one: 35 % as wide)
    light = 500 * 100.0**3 / (3 * e * stiffer) + 500 * 100.0 / (5 / 6.0 * e / 2.6 * 280)
    check("stiffer than a plain bar of that weight", done["new"]["movement"] < light, "%.4f, plain bar %.4f mm" % (done["new"]["movement"], light))
    made, checked = shape_study_body.create(study)
    path = os.path.join(tempfile.mkdtemp(), "part.stl")
    MeshPart.meshFromShape(Shape=made.Shape, LinearDeflection=0.05, AngularDeflection=0.3).write(path)
    back = Mesh.Mesh(path)
    back.harmonizeNormals()
    check("its STL is closed", back.isSolid() and back.countComponents() == 1, back.CountFacets)
    near("its STL is the body", back.Volume, solid.Volume, 0.005)
    App.closeDocument(doc.Name)


def l_bracket(doc, down, sideways, sharp=False):
    """A steel L of 80 x 40 x 80 mm, 20 mm thick, on four bolts; a hole at its end is pushed down, and in a second load case
    sideways: (body, study, bolt holes, load hole)."""
    import FreeCAD as App
    import Part

    from fission180 import material, simulation as sim

    shape = Part.makeBox(80, 40, 20).fuse(Part.makeBox(20, 40, 80)).removeSplitter()
    inside = [e for e in shape.Edges if (e.CenterOfMass - App.Vector(20, 20, 20)).Length < 1e-6]
    shape = shape if sharp else shape.makeFillet(8, inside)  # (a sharp inside corner has no true highest stress: every mesh finds another)
    for y, z in ((10, 35), (30, 35), (10, 68), (30, 68)):
        shape = shape.cut(Part.makeCylinder(3.5, 20, App.Vector(0, y, z), App.Vector(1, 0, 0)))
    shape = shape.cut(Part.makeCylinder(6, 20, App.Vector(65, 20, 0)))
    body = make_body(doc, shape, "Bracket")
    material.assign(body, "steel")
    round_ = [("Face%d" % i, f) for i, f in enumerate(body.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCylinder"]
    bolts = [n for n, f in round_ if f.Surface.Radius < 4]
    hole = next(n for n, f in round_ if abs(f.Surface.Radius - 6) < 1e-6)  # (the fillet is round too)
    study = sim.create_study(doc, "shape_optimization", None, [body])
    loads = []
    for force, way in ((down, [0, 0, -1]), (sideways, [0, 1, 0])):
        if loads:
            sim.add_load_case(study, "Sideways")
        sim.add_item(study, "constraint", "fixed", [(body, n) for n in bolts])
        loads.append(sim.add_item(study, "load", "force", [(body, hole)], {"magnitude": force, "direction": "vector", "vector": way}))
    return body, study, loads


def the_thin():
    """Little material: ribs hardly thicker than the cubes. The body must still be the shape that was worked out (2026-12-23: the
    check found 0.23 and 1.25 mm where today it finds 1.2 and 0.10 mm), and what is too weak is said to be."""
    import FreeCAD as App

    from fission180 import shape_study, shape_study_core as score

    doc = new_doc("ShapeThin")
    body, study = cantilever(doc, (100.0, 20.0, 40.0), 500.0, "shape_optimization")
    shape_study.set_criteria(study, {"percent": 12.0, "detail": "coarse", "mirror": [False, True, True], "depth": 2.0})
    done = solve(study)
    new, guess = done["new"], done["estimate"]
    near("the weight asked for", done["part"], 0.12, 0.02)
    apart = max(new["movement"] / guess["movement"], guess["movement"] / new["movement"])
    check("movement: the check and the estimate", apart < score.MOVEMENT_APART, "%.4g and %.4g mm" % (new["movement"], guess["movement"]))
    plain = max(new["safety"], new.get("surely") or 0.0)  # (the estimate knows no crease, and nothing of its careful bound)
    apart = max(plain / guess["safety"], guess["safety"] / plain)
    check("safety: the check and the estimate", apart < score.SAFETY_APART and not done["doubt"], "%.3g (with its bound %.3g) and %.3g" % (plain, new["safety"], guess["safety"]))
    # a shape the optimizer stopped at too early agrees with its check as well (2026-12-23: 1.02 mm): so against a plain solid bar
    # of that weight, 12 % as wide
    e = 210000.0
    plain = 500 * 100.0**3 / (3 * e * 0.12 * 20 * 40**3 / 12.0) + 500 * 100.0 / (5 / 6.0 * e / 2.6 * 0.12 * 800)
    check("as stiff as its weight allows, about", done["efficiency"] > 0.5, done["efficiency"])
    check("not much softer than a plain bar of that weight", new["movement"] < 2.0 * plain, "%.4f, plain bar %.4f mm" % (new["movement"], plain))
    check("the verdict is the check's", (done["state"] == "good") == (new["safety"] >= 2.0), done["text"])
    solid = shape_study.solid_of(study)
    check("one closed body", solid.isValid() and len(solid.Solids) == 1 and solid.isClosed(), len(solid.Faces))
    App.closeDocument(doc.Name)


def the_slot():
    """A pass on one mesh alone, 1.25 times what was asked: the corners of the slot, 1.6 mm round, are hardly seen by the first mesh (3.76, then
    3.05 and 2.93). It was green for 3 on Linux and red on Windows, whose first mesh was another one (2026-12-24)."""
    from fission180 import shape_study, simulation as sim

    doc = new_doc("ShapeSlot")
    _body, study = cantilever(doc, kind="shape_optimization")
    shape_study.set_criteria(study, {"percent": 60.0, "safety": 3.0})
    with StandIns(widths=(4.0,)):
        sim.solve(study)
    done = shape_study.found(study)
    said = " ".join((done.get("notes") or []) + (done["new"].get("notes") or []))
    check("a pass on one coarse mesh is looked at again, and is none", done["state"] != "good" and done["new"]["safety"] < 3.1, (done["text"], done["new"]["safety"]))
    check("... the card says how often it was checked", "The check was made" in said, said)


def the_light():
    """"Lightest with a safety factor": CalculiX has the last word, and it is lighter than the stiffest at 35 %."""
    import FreeCAD as App

    from fission180 import shape_study

    doc = new_doc("ShapeLight")
    body, study = cantilever(doc, (100.0, 20.0, 40.0), 1000.0, "shape_optimization")
    shape_study.set_criteria(study, {"goal": "light", "safety": 2.0, "cube": 2.5, "mirror": [False, True, True], "depth": 2.0})
    done = solve(study)
    check("strong enough by CalculiX", done["state"] == "good" and done["new"]["safety"] >= 2.0, (done["text"], done["tries"]))
    check("and not much more than asked for", done["new"]["safety"] < 3.5, done["new"]["safety"])
    check("lighter than the 35 % of the_whole", done["part"] < 0.35, done["part"])
    App.closeDocument(doc.Name)


def the_ways():
    """Printed without supports, milled, cut through: the cubes and the finished body keep to it, and the check still runs."""
    import FreeCAD as App
    import numpy as np
    import Part

    from fission180 import shape_study, simulation as sim

    doc = new_doc("ShapeWays")
    body, study = cantilever(doc, (100.0, 20.0, 40.0), 500.0, "shape_optimization")
    for more in ({"make": "cut", "along": "y"}, {"make": "mill", "ways": ["+y", "-y"]}, {"make": "print", "up": "+z", "overhang": 45.0}):
        kind = more["make"]
        shape_study.set_criteria(study, dict({"percent": 40.0, "cube": 2.5, "depth": 2.5}, **more))
        job = sim.Job(study)
        job.wait(1500)
        check("%s: solves" % kind, job.state == "done", (job.message, job.timings))
        if job.state != "done":
            continue
        done, solid = shape_study.found(study), shape_study.solid_of(study)
        near("%s: the weight asked for" % kind, done["part"], 0.40, 0.03)
        apart = done["new"]["movement"] / done["estimate"]["movement"]
        check("%s: movement, the check and the estimate" % kind, 1 / 1.5 < apart < 1.5, (done["new"]["movement"], done["estimate"]))
        full = job.found.density >= 0.5
        if kind == "cut":
            cuts = [solid.common(Part.makeBox(100, 0.02, 40, App.Vector(0, y, 0))) for y in (3.0, 10.0, 17.0)]
            both = cuts[0].translated(App.Vector(0, 7.0, 0)).common(cuts[1]).Volume
            check("cut: the same all the way through", both > 0.97 * max(c.Volume for c in cuts) and (full.all(1) | ~full.any(1)).all(),
                  [c.Volume / 0.02 for c in cuts])
        elif kind == "mill":
            line = np.pad(full, ((0, 0), (1, 1), (0, 0))).astype(int)
            check("mill: no hollow the cutter cannot reach", ((np.diff(line, axis=1) > 0).sum(1) <= 1).all())
        else:
            down = [(f.normalAt(0, 0) if not f.Surface.TypeId.endswith("Plane") else f.normalAt(*f.Surface.parameter(f.CenterOfMass)), f)
                    for f in solid.Faces]
            steep = sum(f.Area for n, f in down if n.z < -math.cos(math.radians(35.0)) and f.CenterOfMass.z > 2.5)
            check("print: hardly an underside flatter than the printer can do", steep < 0.05 * solid.Area,
                  "%.0f of %.0f mm2" % (steep, solid.Area))
    App.closeDocument(doc.Name)


CUBE = 2.5  # mm: about 7000 cubes for the bracket
MORE = 2.4  # times the load of the_bracket: with 35 % of the weight it then holds, but not as safely as wanted


def the_bracket():
    """The real thing on a harder part: bolt holes, two load cases; the check again on a much finer mesh."""
    import FreeCAD as App

    from fission180 import shape_setup, shape_study, shape_study_check, shape_study_core as score

    doc = new_doc("ShapeBracket")
    body, study, loads = l_bracket(doc, 500.0, 175.0)
    shape_study.set_criteria(study, {"percent": 35.0, "cube": CUBE, "mirror": [False, True, False]})
    first = solve(study)
    near("the weight asked for", first["part"], 0.35, 0.02)
    check("both load cases are checked", len(first["new"]["cases"]) == 2, first["new"]["cases"])
    check("as stiff as its weight allows, about", first["efficiency"] > 0.8, first["efficiency"])
    near("movement: the check and the estimate", first["new"]["movement"], first["estimate"]["movement"], 0.15)
    # (the estimate is mostly too kind, cubes cannot show a fillet: a hot spot is the check's to find, and the person is told; it knows
    # nothing of a crease's careful bound: compared without that)
    apart = first["estimate"]["safety"] / max(first["new"]["safety"], first["new"].get("surely") or 0.0)
    check("an estimate that is far kinder than the check is said", (apart > 2.0) == bool(first["doubt"]), (apart, first["doubt"]))
    solid = shape_study.solid_of(study)
    rounds = [f for f in solid.Faces if f.Surface.TypeId == "Part::GeomCylinder"]
    near("the bolt holes are whole", sum(f.Area for f in rounds if f.Surface.Radius < 4), 4 * 2 * math.pi * 3.5 * 20, 0.002)
    near("the loaded hole is whole", sum(f.Area for f in rounds if abs(f.Surface.Radius - 6) < 1e-6), 2 * math.pi * 6 * 20, 0.002)
    check("one closed body", solid.isValid() and len(solid.Solids) == 1 and solid.isClosed(), len(solid.Faces))
    setup = shape_setup.setup_of(study)
    fine = shape_study_check.Check(solid, setup, element_size=first["cube"])
    fine.wait(900)
    check("a finer mesh solves", fine.state == "done", fine.message)
    # (that is what the band is for: a pass above it holds on any mesh. Measured: 1.00 to 1.19 times)
    kinder = first["new"]["safety"] / fine.result["safety"]
    check("safety: a much finer mesh (%s nodes, was %s) stays inside the band that is checked twice" % (
        fine.result["nodes"], first["new"]["nodes"]), 1 / 1.25 < kinder < score.NEAR, (first["new"]["safety"], fine.result["safety"], kinder))
    check("green only when the finer mesh says so too", first["state"] != "good" or fine.result["safety"] >= 2.0,
          (first["text"], fine.result["safety"]))
    App.closeDocument(doc.Name)


def the_sharp():
    """The same bracket with a sharp inside corner, as people draw them: no fault of the body, and the person is told what to do."""
    import FreeCAD as App

    from fission180 import shape_study, shape_study_check

    doc = new_doc("ShapeSharp")
    body, study, loads = l_bracket(doc, 500.0, 175.0, sharp=True)
    shape_study.set_criteria(study, {"percent": 35.0, "cube": CUBE, "mirror": [False, True, False]})
    done = solve(study)
    near("movement: the check and the estimate", done["new"]["movement"], done["estimate"]["movement"], 0.15)
    inside = shape_study_check.inside_corner(body.Shape, done["new"]["at"])
    said = [n for n in sim_notes(study) + [done["text"]] if "sharp inside corner of the part itself" in n]
    check("the highest stress is at the corner, and that is said once", inside and len(said) == 1 and "fillet" in said[0], (done["new"]["at"], said))
    check("the body is not blamed", "cut through" not in done["doubt"] and "do not rely" not in done["text"], (done["text"], done["doubt"]))
    App.closeDocument(doc.Name)


def sim_notes(study):
    from fission180 import simulation as sim

    return sim.summary(study)["notes"]


def the_limit():
    """The same bracket under a load it cannot take at that weight: said, a heavier part offered, and that one holds. There the
    check counts most, so it is made again on a much finer mesh."""
    import FreeCAD as App

    from fission180 import shape_study, shape_study_core as score

    doc = new_doc("ShapeLimit")
    body, study, loads = l_bracket(doc, 500.0 * MORE, 175.0 * MORE)
    shape_study.set_criteria(study, {"percent": 35.0, "cube": CUBE, "mirror": [False, True, False]})
    weak = solve(study)
    # ("surely": without the careful bound of a place nobody can judge)
    check("near its limit", 1.0 < weak["new"]["surely"] < 2.0, (weak["new"], weak["estimate"]))
    near("near its limit: movement, the check and the estimate", weak["new"]["movement"], weak["estimate"]["movement"], 0.15)
    check("said to be too weak", weak["state"] == "weak" and "Weaker" in weak["text"] and score.fmt(weak["new"]["surely"], 3) in weak["text"], weak["text"])
    percent = (weak["advice"] or {}).get("percent")
    check("a heavier part is offered", bool(percent) and 35 < percent < 100, weak["advice"])
    shape_study.set_criteria(study, {"percent": float(percent or 60)})
    done = solve(study)
    check("and that one is strong enough", done["state"] == "good", "%s %% : %s" % (percent, done["text"]))
    App.closeDocument(doc.Name)


def what_is_there(shape, at, reach=1.5):
    """The edges of a body within `reach` mm of a place, nearest first: [(mm away, degrees between its faces, "inside" or "outside"
    corner, its length, the faces' areas and kinds)]."""
    import FreeCAD as App
    import Part

    spot = App.Vector(*at)
    corner, out = Part.Vertex(spot), []
    for edge in shape.Edges:
        box = edge.BoundBox
        box.enlarge(reach)
        if edge.Degenerated or not box.isInside(spot):
            continue
        far, pairs, _info = edge.distToShape(corner)
        if far > reach:
            continue
        faces = [f for f in shape.Faces if f.BoundBox.isInside(edge.CenterOfMass) or f.BoundBox.intersect(box)]
        faces = [f for f in faces if any(e.isSame(edge) for e in f.Edges)]
        if len(faces) != 2:
            continue
        middle, mid = pairs[0][0], edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
        middle = middle + (mid - middle) * 0.02  # (not in the corner itself)
        normals = [f.normalAt(*f.Surface.parameter(middle)) for f in faces]
        u, v = faces[1].Surface.parameter(faces[1].CenterOfMass)
        way = faces[1].Surface.value(u, v) - middle
        beside = faces[1].Surface.value(*faces[1].Surface.parameter(middle + way * min(1.0, 0.1 / max(way.Length, 1e-9))))
        out.append((round(far, 3), round(math.degrees(normals[0].getAngle(normals[1])), 1),
                    "inside" if (beside - middle).dot(normals[0]) > 0 else "outside", round(edge.Length, 3),
                    [(round(f.Area, 3), f.Surface.TypeId[10:]) for f in faces]))
    return sorted(out, key=lambda row: row[0])


def settles(name, more=3):
    """No test: the first body that part `name` makes, checked on ever finer meshes (each half as long at the places that decide), and
    what those places are. For a look at a stress that does not settle:

        freecadcmd -c "from Fission180Tests.headless import shape_study_check as s; s.settles('light')" """
    from fission180 import shape_setup, shape_study, shape_study_check as checking, shape_study_core as score

    switch_on()
    keep, made = shape_study._keep, {}

    def kept(study, shape, *rest, **named):
        made.update(shape=shape.copy(), setup=shape_setup.setup_of(study))
        return keep(study, shape, *rest, **named)

    class Enough(Exception):
        pass

    def once(study, solve=solve):
        solve(study)
        raise Enough()

    shape_study._keep, globals()["solve"] = kept, once
    try:
        PARTS[name]()
    except Enough:
        pass
    shape, setup, found, size = made["shape"], made["setup"], None, 0.0
    try:
        for number in range(more + 1):
            found = checking.check_part(shape, setup, size, timeout=1500, like=found)
            size = score.FINER * (found["element"] or found["usual"])
            print("@@ mesh %d: %s nodes, %s s, safety factor %.4g" % (number + 1, found["nodes"], found["seconds"], found["safety"]), flush=True)
            for case in found["cases"]:
                print("@@   %s: %.5g MPa at %s, %s, elements %.3g mm, evenness %.2g" % (
                    case["label"], case["stress"], case["at"], case["where"], case["edge"], case["even"]), flush=True)
                for at, _edge in case["places"]:
                    print("@@      %s: %s" % (at, what_is_there(shape, at)[:6]), flush=True)
    except Exception:
        traceback.print_exc()
    out = os.environ.get("FISSION180_HEADLESS_OUT")
    if out:
        shape.exportBrep(os.path.join(out, "settles-%s.brep" % name))
    print("@@ done", flush=True)
    os._exit(0)


PARTS = {"cubes": forces_on_cubes, "frames": frames, "check": the_check, "study": the_study, "body": the_body, "tools": the_tools, "odd": odd, "review": the_review, "gravity": the_gravity, "stepped": the_stepped, "rims": the_rims, "creases": the_creases, "corner": the_sharp_corner, "hidden": the_hidden, "hold": the_hold,
         "whole": the_whole, "bracket": the_bracket, "sharp": the_sharp,
         "limit": the_limit, "thin": the_thin, "slot": the_slot, "light": the_light, "ways": the_ways}


def switch_on():
    """The study's card and its AI tools on in this program, whichever way they stand for people. Call it before the AI tools are
    first loaded."""
    from fission180 import shape_study_core, simulation_core

    os.environ["FISSION180_TRY_SHAPE"] = "1"
    simulation_core.STUDY_TYPES = tuple((k, title, on or k == shape_study_core.KIND) for k, title, on in simulation_core.STUDY_TYPES)


def main(*names):
    switch_on()
    only = list(names) or [w for w in os.environ.get("FISSION180_SHAPE_ONLY", "").split(",") if w]
    unknown = set(only) - set(PARTS)
    check("the parts asked for are there", not unknown, sorted(unknown)) if unknown else None
    for name, part in PARTS.items():
        if only and name not in only:
            continue
        started = time.time()
        try:
            part()
        except Exception:
            check(name, False, traceback.format_exc())
        print("-- %s: %.1f s" % (name, time.time() - started), flush=True)
    bad = [c for c in CHECKS if not c["ok"]]
    out = os.environ.get("FISSION180_HEADLESS_OUT")
    if out:
        with open(os.path.join(out, "shape-study.json"), "w", encoding="utf-8") as handle:
            json.dump(CHECKS, handle, indent=1)
    print("SHAPE STUDY: %d checks, %d failed" % (len(CHECKS), len(bad)), flush=True)
    os._exit(1 if bad else 0)
