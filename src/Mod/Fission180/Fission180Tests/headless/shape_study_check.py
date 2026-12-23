# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization in real FreeCAD without a window (shape_setup, shape_study_check, shape_study):

    freecadcmd -c "from Fission180Tests.headless import shape_study_check; shape_study_check.main()"

FISSION180_SHAPE_ONLY=setup,check,... runs some parts only. Writes shape-study.json to FISSION180_HEADLESS_OUT. The numbers
it compares with come from statics and the beam formulas, not from the code."""

import json
import math
import os
import time
import traceback

from .sim_benchmarks import faces, make_body, one_face

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print("%s %s %s" % ("ok  " if ok else "FAIL", name, detail), flush=True)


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

    from fission180 import shape_setup, shape_study_check, simulation as sim

    doc = new_doc()
    body, study = cantilever(doc)
    before = [o.Name for o in doc.Objects]
    setup = shape_setup.setup_of(study)
    found = shape_study_check.check_part(setup.shape, setup)
    e, inertia = setup.material["youngs_mpa"], 20 * 10**3 / 12.0
    near("bar: how far its end moves", found["movement"], 100 * 100**3 / (3 * e * inertia), 0.03)
    near("bar: its weight", found["mass"], 100 * 20 * 10 * 1e-9 * setup.material["density"], 1e-9)
    check("nothing is left behind", [o.Name for o in doc.Objects] == before and len(App.listDocuments()) == 1
          and App.ActiveDocument is doc, App.listDocuments().keys())
    by_hand = sim.solve(study)
    near("the check is the study made by hand", found["stress"], by_hand["stats"]["von_mises"]["max"], 1e-6)
    near("... and its safety factor", found["safety"], by_hand["stats"]["safety"]["min"], 1e-6)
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
    App.closeDocument(doc.Name)


PARTS = {"cubes": forces_on_cubes, "frames": frames, "check": the_check}


def main():
    only = [w for w in os.environ.get("FISSION180_SHAPE_ONLY", "").split(",") if w]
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
