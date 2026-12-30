# SPDX-License-Identifier: LGPL-2.1-or-later
"""A mesh has triangles on every face (whole_mesh, 2026-12-30): OpenCASCADE's mesher leaves some valid flat faces out.
Real FreeCAD, no window; run by Fission180Tests/unit/test_whole_mesh_freecad.py. Made-up parts.

Prints "[Fission 180] whole mesh OK|BAD <what>" per check, then "[Fission 180] whole mesh done <n>".
"""

import math

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
DONE = []


def check(what, ok, more=""):
    DONE.append(what)
    print("[Fission 180] whole mesh %s %s %s" % ("OK" if ok else "BAD", what, more), flush=True)


def rod(radius, high, pocket, away, depth, size):
    """A rod with a round pocket in its side down from the top, one upright edge of the pocket rounded."""
    part = Part.makeCylinder(radius, high)
    part = part.cut(Part.makeCylinder(pocket, high, V(0, -away, high * (1 - depth)))).Solids[0]
    up = [
        edge
        for edge in part.Edges
        if type(edge.Curve).__name__ == "Line"
        and abs(edge.tangentAt(edge.FirstParameter).z) > 0.99
        and edge.Length < 0.9 * high
    ]
    return part.makeFillet(size, [up[0]])


def plain(shape, deviation, angle, **more):
    return MeshPart.meshFromShape(
        Shape=shape, LinearDeflection=deviation, AngularDeflection=angle, Relative=False, **more
    )


RODS = (
    (5, 30, 4, 3, 0.25, 2.0),
    (5, 30, 4, 3, 0.5, 1.0),
    (5, 30, 5, 3, 0.25, 0.5),
    (5, 30, 6, 3, 0.5, 1.0),
)


def rods():
    from fission180 import export, mesh as mesh_steps

    holes = 0
    for sizes in RODS:
        for deviation, angle in ((0.1, 0.5), (0.02, 0.17), (0.01, 0.1)):
            what = "rod %s at %g" % (sizes, deviation)
            part, turn = rod(*sizes), math.degrees(angle)
            angle = math.radians(
                turn
            )  # (the last digit of an angle changes the order of the triangles)
            first = plain(part.copy(True, False), deviation, angle)
            made = export.mesh_of(part.copy(True, False), deviation, turn, "Custom")
            right = abs(made.Volume - part.Volume) < 2.0 * deviation * part.Area
            volumes = "%.2f, %.2f" % (made.Volume, part.Volume)
            check(what + ": closed, the right volume", made.isSolid() and right, volumes)
            if first.isSolid():
                same = made.Topology == first.Topology
                check(what + ": a whole one stays as it is", same)
                continue
            holes += 1
            parted = export.mesh_of(part.copy(True, False), deviation, turn, "Custom", True)
            counts = [len(parted.getSegment(i)) for i in range(parted.countSegments())]
            each = len(counts) == len(part.Faces) and all(counts)
            check(what + ": each face has its triangles", each, counts)
            check(what + ": as many of them", parted.CountFacets == made.CountFacets)
            steps, groups = mesh_steps.tessellate_shape(part.copy(True, False), deviation, turn)
            every = len(set(groups)) == len(part.Faces)
            check(what + ": Tessellate", steps.isSolid() and every)
    check("the mesher does leave faces out here", holes >= 4, holes)


def cut_corner():
    """A prism of eight sides with a ball at a corner of its top, that side cut flat, and the short edge there rounded:
    one face loses a corner, a gap of four edges."""
    c = math.sqrt(0.5)
    flat = [(16, 0), (12 * c, 16 * c), (0, 20), (-20 * c, 12 * c), (-16, 0), (-12 * c, -16 * c)]
    flat += [(0, -12), (16 * c, -16 * c)]
    points = [V(x, y, 0) for x, y in flat]
    part = Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, 8))
    part = part.fuse(Part.makeSphere(3, V(0, 20, 8)))
    part = part.cut(Part.makeBox(34, 35, 13, V(-17, 19.5, -1))).removeSplitter().Solids[0]
    short = [e for e in part.Edges if (e.CenterOfMass - V(0.4884, 19.5, 2.5413)).Length < 1e-3]
    return part.makeFillet(0.5, short[:1])


def gaps():
    from fission180 import whole_mesh

    part, angle = cut_corner(), math.radians(30)
    first = plain(part.copy(True, False), 0.127, angle)
    ends = whole_mesh._gaps(first)
    check(
        "the mesher leaves a small gap here", not first.isSolid() and 0 < len(ends) < 10, len(ends)
    )
    made = whole_mesh.of(part.copy(True, False), 0.127, angle)
    right = abs(made.Volume - part.Volume) < 0.127 * part.Area
    check("it is closed, with the right volume", made.isSolid() and right, made.CountFacets)
    long_s, whole_mesh.LONG_S = whole_mesh.LONG_S, 0.0
    try:
        same = whole_mesh.of(part.copy(True, False), 0.127, angle)
        check("not when a mesh of it takes long", same.CountFacets == first.CountFacets)
    finally:
        whole_mesh.LONG_S = long_s
    # two blocks that touch along an edge: open to FreeCAD's test, but nothing is missing
    two = Part.makeCompound([Part.makeBox(5, 5, 5), Part.makeBox(5, 5, 5, V(5, 5, 0))])
    mesh = plain(two, 0.1, 0.5)
    ends = whole_mesh._gaps(mesh)
    check("touching solids", not mesh.isSolid() and not len(ends), (mesh.isSolid(), len(ends)))
    count, real = [], whole_mesh._made
    whole_mesh._made = lambda *args: count.append(1) or real(*args)
    try:
        whole_mesh.of(two, 0.1, 0.5)
        check("touching solids: made once", len(count) == 1, len(count))
    finally:
        whole_mesh._made = real


def once():
    """What is closed at once, or open by itself, is not made finer."""
    from fission180 import whole_mesh

    calls, made = [], whole_mesh._made

    def counted(shape, deviation, *more):
        calls.append(deviation)
        return made(shape, deviation, *more)

    whole_mesh._made = counted
    try:
        for name, shape, most in (
            ("a ball", Part.makeSphere(5), 1),
            ("an open face", Part.makePlane(10, 10), 2),
            ("an open tube", Part.makeCylinder(5, 10).Faces[0], 2),
        ):
            calls.clear()
            whole_mesh.of(shape, 0.05, 0.3)
            check("%s: not made finer" % name, len(calls) <= most and set(calls) == {0.05}, calls)
        # a face left out: the whole part is made once more at most, and the log says it once
        part = rod(*RODS[0])
        whole, said, log = [], [], whole_mesh.log
        whole_mesh.log = said.append

        def counted_whole(shape, deviation, *more):
            whole.append(len(shape.Faces) == len(part.Faces))
            return made(shape, deviation, *more)

        whole_mesh._made = counted_whole
        try:
            for _time in range(2):
                whole.clear()
                mesh = whole_mesh.of(part, 0.1, 0.5)
                check(
                    "mended with one more mesh of the part",
                    mesh.isSolid() and sum(whole) == 2,
                    whole,
                )
            check("said once", len(said) == 1, said)
            # no setting helps: tried a few times, never more, and the best one is taken
            left_out, whole_mesh._left_out = whole_mesh._left_out, lambda faces, *_more: faces
            try:
                whole.clear()
                mesh = whole_mesh.of(rod(*RODS[0]), 0.1, 0.5)
                check("nothing helps on the face alone", 1 < sum(whole) <= 4, whole)
            finally:
                whole_mesh._left_out = left_out
        finally:
            whole_mesh.log = log
    finally:
        whole_mesh._made = made


def main():
    rods()
    gaps()
    once()
    print("[Fission 180] whole mesh done %d" % len(DONE), flush=True)


if __name__ == "__main__":
    main()
