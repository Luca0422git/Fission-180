# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shell or an offset that OpenCASCADE cannot make at any thickness says so (report
2026-12-20, issue 4), in real FreeCAD without a window: run by
Fission180Tests/unit/test_shell_kernel_freecad.py. Each check prints "shell kernel OK|BAD
<what>", the last line "shell kernel done <n> checks, <m> bad".

A display-stack envelope (spline sides, cut by the flat faces of an Intersect) was refused
"A 0.2 mm inside wall is too thick for this part: the walls run into each other" at every
thickness, closed or opened, inside or outside, and the AI was told "Fission 180 tried down to
0.01 mm". The walls did not run into each other: OpenCASCADE's offset gives up on the part
whatever the thickness (measured: a cylinder whose end a slanted plane cuts part way, so two
flat faces meet the round side at one corner, gives "Null shape" at 0.01 mm). The refusal now
says that, and it is no "too thick" refusal (no thinner value is looked for). A wall really
too thick for a box is still refused as too thick.

Since the bug hunt of 2026-12-21 the cut cylinder's inside walls are built (its round side split
in two: shelling._by_splitting, shell_corners_check.py); a post with two flats that meet in an
edge still gets no outside wall at any thickness, and stands here for the parts the kernel
cannot offset."""

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell kernel %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _cut_cylinder():
    """A cylinder (r 10, 40 long along Y) whose y = 0 end a slanted plane cuts part way."""
    cylinder = Part.makeCylinder(10, 40, V(0, 0, 0), V(0, 1, 0))
    normal = V(0.3, -1, 0)
    normal.normalize()
    half = Part.makeBox(200, 200, 200, V(-100, -100, 0))
    half.Placement = App.Placement(V(0, 1, 0), App.Rotation(V(0, 0, 1), normal))
    return cylinder.cut(half).Solids[0]


def _two_flats():
    """A post (r 10, 40 high) whose upper half has two flats, square to each other."""
    post = Part.makeCylinder(10, 40)
    post = post.cut(Part.makeBox(40, 40, 30, V(6, -20, 20)))
    return post.cut(Part.makeBox(40, 40, 30, V(-20, 6, 20))).Solids[0]


def _refusal(shape, names, options):
    from fission180 import shelling

    try:
        shelling.build(shape, names, options)
        return None
    except shelling.ShellError as exc:
        return str(exc)


def torn():
    """Pieces beside the part in OpenCASCADE's wall, turned outward as the part is: refused without its own check of
    them, which crashed FreeCAD on the pieces it had torn itself. A hollow is no such piece."""
    from OCC.Core.BRep import BRep_Builder
    from OCC.Core.TopoDS import TopoDS_Solid

    from fission180 import shelling

    class Asked:
        """A solid that counts how often OpenCASCADE's check is asked."""

        def __init__(self, solid):
            self.solid, self.Shells, self.Solids, self.asked = solid, solid.Shells, solid.Solids, 0
            self.Faces = solid.Faces

        def isSame(self, other):
            return other is self

        def isValid(self):
            self.asked += 1
            return self.solid.isValid()

    def solid_of_shells(*shells):
        made, build = TopoDS_Solid(), BRep_Builder()
        build.MakeSolid(made)
        for shell in shells:
            build.Add(made, Part.__toPythonOCC__(shell))
        return Part.__fromPythonOCC__(made).Solids[0]

    block = Part.makeBox(20, 20, 20)
    small = Part.makeBox(5, 5, 5, V(5, 5, 5))
    away = Part.makeBox(5, 5, 5, V(50, 5, 5))
    for what, solid, valid in (
        ("a block with a hollow", block.cut(small).Solids[0], True),
        ("a block with a piece inside", solid_of_shells(block.Shells[0], small.Shells[0]), False),
        ("a block with a piece beside it", solid_of_shells(block.Shells[0], away.Shells[0]), False),
    ):
        shelling._VALID[:] = []
        asked = Asked(solid)
        answer = shelling._valid(asked)
        _print(answer is valid and solid.isValid() is valid, "%s: valid %s" % (what, answer))
        _print(asked.asked == int(valid), "%s: OpenCASCADE's check asked %d times" % (what, asked.asked))
    shelling._VALID[:] = []


def main():
    from fission180 import shelling, surface_geom, value_limits

    torn()

    part = _cut_cylinder()
    _print(part.isValid() and len(part.Faces) == 4, "the cut cylinder: a valid part of 4 faces")
    post = _two_flats()
    _print(post.isValid() and len(post.Faces) == 8, "the post with two flats: a valid part of 8 faces")
    foot = [i for i, f in enumerate(post.Faces) if f.Surface.TypeId == "Part::GeomPlane"
            and abs(f.CenterOfMass.z) < 1e-6]
    for what, names, options in (
        ("closed, 1 mm outside", [], {"outside": 1.0, "direction": "outside"}),
        ("closed, 0.2 mm outside", [], {"outside": 0.2, "direction": "outside"}),
        ("its foot open, 1 mm outside", ["Face%d" % (foot[0] + 1)], {"outside": 1.0, "direction": "outside"}),
        ("closed, 0.5 mm outside, rounded", [], {"outside": 0.5, "direction": "outside", "shell_type": "rounded"}),
    ):
        why = _refusal(post, names, options) or ""
        _print("kernel cannot offset" in why and "run into each other" not in why,
               "%s: refused in words that say the kernel gives up at any thickness: %s" % (what, why))
        _print(why and not value_limits.is_limit_error(why),
               "%s: no too-thick refusal (no thinner wall is looked for)" % what)
    why = _refusal(part, [], {"inside": 1.0, "direction": "inside"})
    _print(why is None, "the cut cylinder, 1 mm inside: hollowed (%s)" % why)
    box = Part.makeBox(10, 10, 10)
    why = _refusal(box, [], {"inside": 6.0, "direction": "inside"}) or ""
    _print("run into each other" in why and value_limits.is_limit_error(why),
           "a box, 6 mm inside: still too thick (%s)" % why)
    shelled = shelling.build(box, [], {"inside": 2.0, "direction": "inside"})
    _print(abs(shelled.Volume - (1000 - 216)) < 1e-6, "a box, 2 mm inside: hollowed (%.3f)" % shelled.Volume)
    moved = surface_geom.offset_faces(list(part.Faces), -0.5)
    inner = Part.Solid(Part.Shell(moved.Faces))
    walls = shelling.build(part, [], {"inside": 0.5, "direction": "inside"}).Volume
    _print(
        abs(part.Volume - abs(inner.Volume) - walls) < 1e-3 * walls,
        "Offset surface of every face of the cut cylinder, 0.5 mm in: what Shell leaves inside",
    )
    try:
        surface_geom.offset_faces(list(post.Faces), 0.5)
        why = ""
    except Exception as exc:
        why = str(exc)
    _print("kernel cannot offset these faces" in why,
           "Offset surface of every face of the post with two flats: says the kernel gives up (%s)" % why)
    print("shell kernel done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
