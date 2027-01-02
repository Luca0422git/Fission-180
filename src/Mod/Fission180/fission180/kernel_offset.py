# SPDX-License-Identifier: LGPL-2.1-or-later
"""OpenCASCADE's offset and thick solid, without the harm they do to the shape they are given.

Both work on the very corners and edges of the part. Where they get stuck (the cut of a sculpted body split in two, its
sides upright there) they widen the tolerance of some of them, up to several mm, and leave it so, also when they then
give up: the part looked and measured the same, but every mesh made of it afterwards (a 3MF, an STL, the picture in the
window) was allowed that much error: 0.6 mm where 0.05 was asked for.
"""

from . import shape_read, tries_outside

GROWN = 1e-3  # mm: less than this is what the kernel needs now and then


def tolerances(shape):
    """[(face, edge or corner, its tolerance, "Face" | "Edge" | "Vertex")] of `shape`."""
    read = shape_read.of("Tolerance", "Vertex"), shape_read.of("Tolerance", "Edge"), shape_read.of("Tolerance", "Face")
    kinds = (shape.Vertexes, "Vertex", read[0]), (shape.Edges, "Edge", read[1]), (shape.Faces, "Face", read[2])
    return [(part, tolerance(part), kind) for parts, kind, tolerance in kinds for part in parts]


def set_tolerance(part, value, kind):
    """The tolerance of this one face, edge or corner, not of what it is made of."""
    import Part

    part.fixTolerance(value, getattr(Part, kind))


def _put_back(before):
    for part, was, kind in before:
        if part.Tolerance > max(GROWN, 10.0 * was):
            set_tolerance(part, was, kind)


def thickness(shape, *args, **kwargs):
    """shape.makeThickness(...); `shape` keeps its tolerances."""
    before = tolerances(shape)
    try:
        return shape.makeThickness(*args, **kwargs)
    finally:
        _put_back(before)


def offset(shape, *args, **kwargs):
    """shape.makeOffsetShape(...); `shape` keeps its tolerances."""
    before = tolerances(shape)
    try:
        return shape.makeOffsetShape(*args, **kwargs)
    finally:
        _put_back(before)


def sharp(piece, depth):
    """The offset of faces that hang together, corners sharp, open at the rim.

    OpenCASCADE goes round and round, for ever or for 10 s to no use, where two flat sides, moved, come to lie in one
    plane (each by exactly half of what is between them) and free-form ones run between them: 5 mm of 10, while 4.99 and
    5.01 come back. The program beside this one tries that one first; tries_outside.Fatal when it does not come back
    there either, or there is no such program (what came of it was never of use)."""

    def work():
        return offset(piece, depth, 1e-6, False, False, 0, 2, False)

    if not any(abs(apart + 2.0 * depth) <= 1e-5 for apart in flats(piece)):
        return work()
    if not tries_outside.there_is():
        raise tries_outside.Fatal("no program to try it in")  # no-tr
    question = ["fission180.kernel_offset", "sharp_made", [piece], [depth]]
    return tries_outside.vetted("offset " + named(piece, depth), question, work, SOON_S[0])


SOON_S = [3.0]  # of work: more than this no offset takes that is of use (under a second, most of them)


def sharp_made(shapes, depth):
    """Makes it in the program beside this one, only to see that OpenCASCADE comes back from it."""
    try:
        offset(shapes[0], depth, 1e-6, False, False, 0, 2, False)
    except Exception:
        pass


def flats(piece):
    """How far apart the flat sides of `piece` that face away from each other are (below 0: towards each other), when
    it has a free-form side too; else ()."""
    faces = piece.Faces
    kinds = [face.Surface.TypeId for face in faces]
    if len(faces) < 3 or not any(kind.startswith(FREE) for kind in kinds):
        return ()
    planes = [(face.normalAt(0, 0), face.Surface.Position) for face, kind in zip(faces, kinds) if kind == FLAT]
    return [
        (at - there).dot(normal)
        for i, (normal, at) in enumerate(planes)
        for other, there in planes[i + 1 :]
        if normal.dot(other) < -1.0 + 1e-9
    ]


FLAT = "Part::GeomPlane"
FREE = ("Part::GeomBSpline", "Part::GeomBezier", "Part::GeomSurfaceOf", "Part::GeomOffset")


def named(piece, depth):
    """The same text for the same faces in the same order (OpenCASCADE may come back from one order and not from
    another), here and in the program beside this one."""
    faces = [(face.Orientation[0], face.Area) + tuple(face.CenterOfMass) for face in piece.Faces]
    return "%r %d %s" % (depth, len(piece.Edges), " ".join("%s%.8g,%.6g,%.6g,%.6g" % face for face in faces))
