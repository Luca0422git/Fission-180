# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does every study type solve what Static Stress solves? Twelve ordinary shapes with holes, fillets
and tubes, each at three mesh sizes, in all five types (2026-12-23: a plain tube solved in Static
Stress only, its curved elements were not made straight for the others).

    freecadcmd -c "from Fission180Tests.headless import sim_shapes_check as c; c.main()"

About half an hour, so no test runs it all: sim_modes_check and sim_heat_check have the tube.
SHAPES_ONLY="tube bracket" / SHAPES_KINDS="modal thermal" run a part. Lines with "shapes BAD" are
what a type cannot do though Static Stress can; "shapes done N" is the last line."""

import math
import os
import time
import traceback

import FreeCAD as App
import Part

from fission180 import simulation as sim
from Fission180Tests.headless.sim_benchmarks import make_body

V = App.Vector
KINDS = ("static_stress", "modal", "buckling", "thermal", "thermal_stress")
SHARES = (0.10, 0.05, 0.03)  # element sizes, as a part of the shape's diagonal


def _round(shape, radius, keep=lambda e: True):
    return shape.makeFillet(radius, [e for e in shape.Edges if keep(e)])


def _drill(shape, holes, axis=V(0, 0, 1)):
    for x, y, z, r in holes:
        shape = shape.cut(Part.makeCylinder(r, 400, V(x, y, z) - axis * 200, axis))
    return shape


def tube():
    return Part.makeCylinder(30, 120).cut(Part.makeCylinder(10, 120))


def thin_tube():
    return Part.makeCylinder(12.5, 100).cut(Part.makeCylinder(11, 100))


def plate_with_holes():
    return _drill(Part.makeBox(80, 50, 5), [(10, 10, 0, 3.25), (70, 40, 0, 3.25), (40, 25, 0, 10)])


def bracket():
    shape = Part.makeBox(60, 40, 5).fuse(Part.makeBox(5, 40, 50)).removeSplitter()
    shape = _round(
        shape,
        5.0,
        lambda e: abs(e.CenterOfMass.x - 5) < 1e-6
        and abs(e.CenterOfMass.z - 5) < 1e-6
        and abs(e.CenterOfMass.y - 20) < 1e-6,
    )
    return _drill(shape, [(40, 10, 0, 3), (40, 30, 0, 3)])


def shaft():
    shape = Part.makeCylinder(15, 60).fuse(Part.makeCylinder(10, 60, V(0, 0, 60))).removeSplitter()
    return _round(shape, 2.0, lambda e: abs(e.CenterOfMass.z - 60) < 1e-6 and e.Length < 70)


def rounded_block():
    return _round(Part.makeBox(60, 40, 20), 3.0)


def elbow():
    whole = Part.makeTorus(40, 12, V(0, 0, 0), V(0, 1, 0)).cut(
        Part.makeTorus(40, 9, V(0, 0, 0), V(0, 1, 0))
    )
    return whole.common(Part.makeBox(100, 100, 100, V(0, -50, 0)))


def flange():
    holes = [
        (40 * math.cos(k * math.pi / 3), 40 * math.sin(k * math.pi / 3), 0, 4.25) for k in range(6)
    ]
    shape = Part.makeCylinder(52, 10).fuse(Part.makeCylinder(22, 45)).removeSplitter()
    return _drill(shape, holes + [(0, 0, 0, 15)])


def case_box():
    outer = _round(
        Part.makeBox(80, 60, 30), 5.0, lambda e: abs(e.tangentAt(e.FirstParameter).z) > 0.9
    )
    inner = _round(
        Part.makeBox(76, 56, 40, V(2, 2, 2)),
        3.0,
        lambda e: abs(e.tangentAt(e.FirstParameter).z) > 0.9,
    )
    return outer.cut(inner)


def funnel():
    return Part.makeCone(30, 12, 70).cut(Part.makeCone(27, 9, 70))


def dome():
    return (
        Part.makeSphere(30, V(0, 0, 0), V(0, 0, 1), 0, 90, 360)
        .cut(Part.makeSphere(24, V(0, 0, 0), V(0, 0, 1), 0, 90, 360))
        .cut(Part.makeCylinder(5, 100))
    )


def countersunk():
    shape = _drill(Part.makeBox(50, 50, 8), [(25, 25, 0, 2.75)])
    return shape.cut(Part.makeCone(2.75, 5.75, 3, V(25, 25, 5)))


SHAPES = (tube, thin_tube, plate_with_holes, bracket, shaft, rounded_block, elbow, flange, case_box)
SHAPES += (funnel, dome, countersunk)


def ends(shape):
    """(the lowest flat face, the face farthest from it) as sub-names."""
    flat = [k for k, f in enumerate(shape.Faces) if isinstance(f.Surface, Part.Plane)]
    low = min(flat, key=lambda k: (round(shape.Faces[k].CenterOfMass.z, 3), k))
    at = shape.Faces[low].CenterOfMass
    far = max(
        (k for k in range(len(shape.Faces)) if k != low),
        key=lambda k: (round((shape.Faces[k].CenterOfMass - at).Length, 3), shape.Faces[k].Area),
    )
    return "Face%d" % (low + 1), "Face%d" % (far + 1)


def solve(doc, body, kind, size):
    """(solved, a word) of one study."""
    held, far = ends(body.Shape)
    study = sim.create_study(doc, kind, study_bodies=[body])
    sim.set_settings(study, {"mesh": {"size_mm": size}})
    if kind != "thermal":
        sim.add_item(study, "constraint", "fixed", [(body, held)])
    if kind in ("static_stress", "buckling"):
        push = {"magnitude": 1000.0, "direction": "vector", "vector": [0.3, 0.2, -1.0]}
        sim.add_item(study, "load", "force", [(body, far)], push)
    if kind in ("thermal", "thermal_stress"):
        sim.add_item(study, "load", "applied_temperature", [(body, held)], {"temperature": 100.0})
        sim.add_item(study, "load", "convection", [(body, far)], {"film": 50.0})
    try:
        done = sim.solve(study, timeout=900)
    except sim.SimulationError as exc:
        return False, str(exc)
    finally:
        sim.delete_study(study)
    word = "%d nodes" % done["mesh"]["nodes"]
    if not (done.get("heat") or {"ok": True})["ok"]:
        return False, "%s, the heat does not add up: %s" % (word, done["heat"])
    if not (done.get("balance") or {"ok": True})["ok"]:
        return False, "%s, the forces do not add up: %s" % (word, done["balance"])
    return True, word + "".join("; " + n for n in done["notes"])


def main():
    done = 0
    only = os.environ.get("SHAPES_ONLY", "").split()
    kinds = os.environ.get("SHAPES_KINDS", "").split() or KINDS
    for make in [f for f in SHAPES if not only or f.__name__ in only]:
        doc = App.newDocument("Shapes")
        try:
            body = make_body(doc, make(), "Shape")
            for share in SHARES:
                size = round(body.Shape.BoundBox.DiagonalLength * share, 1)
                static = True
                for kind in kinds:
                    began = time.time()
                    solved, word = solve(doc, body, kind, size)
                    done += 1
                    if kind == "static_stress":
                        static = solved
                    print(
                        "\nshapes %s%s %.3g mm %s: %s (%.0f s)"
                        % (
                            "" if solved else "BAD " if static else "no ",
                            make.__name__,
                            size,
                            kind,
                            word,
                            time.time() - began,
                        ),
                        flush=True,
                    )
        except Exception:
            print("\nshapes BAD %s: %s" % (make.__name__, traceback.format_exc()), flush=True)
        App.closeDocument(doc.Name)
    print("\nshapes done %d" % done, flush=True)
    os._exit(0)
