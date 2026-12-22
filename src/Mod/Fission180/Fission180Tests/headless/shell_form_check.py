# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shell of a finished form, in real FreeCAD without a window: run by
Fission180Tests/unit/test_shell_form_freecad.py. Each check prints "shell form OK|BAD <what>", the
last line "shell form done <n> checks, <m> bad".

A box of clay, creased round its bottom, the bottom's edge filleted and the bottom taken away.
OpenCASCADE's thick solid gave the part back whole, or turned inside out; the wall is made from the
part's skin now (shelling._skin). It is measured at random places in the part: wall where the skin is
nearer than the thickness, hollow elsewhere. A wall thicker than the fillet is refused in words."""

import random

import FreeCAD as App
import Part

from fission180 import form_brep, shelling
from fission180 import form_cage as fc

CHECKS = []
WALL, ROUND = 1.0, 1.5


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell form %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _mouse():
    cage = fc.box(100, 60, 30, (4, 2, 2))
    low = cage.points[:, 2].min()
    below = {n for n, face in enumerate(cage.faces) if all(cage.points[p][2] == low for p in face)}
    cage.creases = {e for e, on in cage.edges().items() if len(below & set(on)) == 1}
    solid = form_brep.build(cage).shape
    flat = min(solid.Faces, key=lambda f: f.CenterOfMass.z)
    return solid.makeFillet(ROUND, flat.Edges).Solids[0]


def main():
    try:
        solid = _mouse()
        number = min(range(len(solid.Faces)), key=lambda n: solid.Faces[n].CenterOfMass.z)
        opening = "Face%d" % (number + 1)
        kept = Part.Compound([f for n, f in enumerate(solid.Faces) if n != number])
        for kind in ("sharp", "rounded"):
            wall = shelling.build(solid, [opening], {"inside": WALL, "shell_type": kind})
            _print(wall.isValid() and len(wall.Solids) == 1, "%s: one good solid" % kind)
            pick, wrong, seen, box = random.Random(1), [], 0, solid.BoundBox
            while seen < 200:
                p = App.Vector(*(pick.uniform(*ends) for ends in (
                    (box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))))  # fmt: skip
                if not solid.isInside(p, 1e-6, False):
                    continue
                far = kept.distToShape(Part.Vertex(p))[0]
                if abs(far - WALL) < 0.1:
                    continue
                seen += 1
                if wall.isInside(p, 1e-6, False) != (far < WALL):
                    wrong.append((tuple(p), far))
            _print(not wrong, "%s: wall and hollow where they should be %s" % (kind, wrong[:3]))
        try:
            shelling.build(solid, [opening], {"inside": ROUND + 0.5})
            _print(False, "a wall thicker than the fillet is refused")
        except shelling.ShellError as exc:
            _print("too thick" in str(exc), "a wall thicker than the fillet is refused: %s" % exc)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "stopped: %s" % exc)
    print("shell form done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
