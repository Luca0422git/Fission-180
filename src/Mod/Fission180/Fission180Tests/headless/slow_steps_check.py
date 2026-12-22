# SPDX-License-Identifier: LGPL-2.1-or-later
"""The slow steps of known-issues.md (fix/ki-slow-steps), in real FreeCAD without a window
(Fission180Tests/unit/test_slow_steps_freecad.py runs it):

- a decal on a face with 400 holes: the face's surface is read once per face, not once for
  every corner of the decal's mesh (54,000 corners: five minutes); the face is meshed once
  and that mesh is kept for the next change; the picture covers what it covered;
- the book's knurl (Geocache's Coil groove and its Mirror, 25 around): the heavy boolean with
  the kernel's oriented boxes gives the same solid as Part's own cut (volume, faces, edges);
  what FreeCAD's Mirror removed is worked out once and kept, and its "added" boolean is not
  run (a Mirror of a cut adds nothing).

Times are printed and checked with wide margins (they read the clock; the counts are what
must hold on every machine). Prints "slow steps check BAD <what>" for a failure and
"slow steps check done <n>" at the end."""

import math
import os
import struct
import tempfile
import time
import zlib

import FreeCAD as App

from Fission180Tests.headless import work_clock

V = App.Vector
COUNT = [0]
HOLES = 20  # 20 x 20 holes


def check(name, ok, detail=""):
    COUNT[0] += 1
    if not ok:
        print("[Fission 180] slow steps check BAD %s %s" % (name, detail), flush=True)


def note(text):
    print("[Fission 180] slow steps %s" % text, flush=True)


# -- the decal -----------------------------------------------------------------------------------
def _png(folder):
    def chunk(kind, data):
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    path = os.path.join(folder, "picture.png")
    with open(path, "wb") as handle:
        handle.write(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0" + b"\xff\0\0" * 2))
            + chunk(b"IEND", b"")
        )
    return path


def _plate(doc):
    """A body: a plate HOLES*10 mm square, 5 mm thick, with HOLES x HOLES holes d4."""
    from Fission180Tests.golden.builder import Builder

    n = HOLES
    circles = [{"circle": [5 + i * 10, 5 + j * 10, 2]} for i in range(n) for j in range(n)]
    steps = [
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, n * 10, n * 10]}]},
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5},
        {"op": "sketch", "id": "s2", "plane": "XY", "offset": 5, "geometry": circles},
        {"op": "extrude", "id": "g1", "profile": "s2", "distance": -5, "operation": "cut"},
    ]
    builder = Builder(doc)
    for step in steps:
        builder.run(step)
        doc.recompute()
    return builder.body


def decal_case(folder):
    from fission180 import decal

    doc = App.newDocument("SlowDecal")
    try:
        body = _plate(doc)
        shape = body.Shape
        top = [
            i
            for i, f in enumerate(shape.Faces)
            if type(f.Surface).__name__ == "Plane"
            and abs(f.CenterOfMass.z - 5) < 1e-6
            and f.Area > 100
        ]
        check("the plate's top face", len(top) == 1, top)
        if len(top) != 1:
            return
        face = shape.Faces[top[0]]
        check("the top has 400 holes", len(face.Wires) == HOLES * HOLES + 1, len(face.Wires))

        # the outward normal from the surface, read once, is the face's own
        for f in shape.Faces[:6] + [f for f in shape.Faces if "Cylinder" in str(f.Surface)][:2]:
            point = f.CenterOfMass
            u, v = f.Surface.parameter(point)
            got = decal.normal_function(f)(point)
            check(
                "the normal of a %s %s face" % (f.Orientation, type(f.Surface).__name__),
                (got - f.normalAt(u, v)).Length < 1e-9,
                (got, f.normalAt(u, v)),
            )

        reads = [0]
        made = decal.normal_function

        def counted(f):
            reads[0] += 1
            return made(f)

        decal.normal_function = counted
        meshes = [0]
        mesher = decal._face_mesh

        def counted_mesh(f, tolerance, angle):
            meshes[0] += 1
            return mesher(f, tolerance, angle)

        decal._face_mesh = counted_mesh
        try:
            middle = V(HOLES * 5 + 2.5, HOLES * 5 + 2.5, 5)
            start = time.time()
            obj = decal.make(body, "Face%d" % (top[0] + 1), middle, _png(folder), (400, 200))
            laid = time.time() - start
            first = (reads[0], meshes[0])
            start = time.time()
            obj.XDistance = 1.0
            doc.recompute()
            changed = time.time() - start
        finally:
            decal.normal_function = made
            decal._face_mesh = mesher
        note("decal on a face with 400 holes: laid in %.2f s, changed in %.2f s" % (laid, changed))
        check("the decal is drawn", len(obj.MeshTriangles) > 300, len(obj.MeshTriangles))
        check("not red", "Invalid" not in obj.State, obj.State)
        # one surface read for each face Chain Faces looks at (the top and its 400 hole walls),
        # not one for each corner of the mesh (54,000 before)
        check(
            "the faces' surfaces read once each, not per corner",
            first[0] <= 2 * len(shape.Faces),
            (first, len(shape.Faces)),
        )
        check("the face meshed once", first[1] == 1, first)
        check("a change does not mesh the face again", meshes[0] == 1, meshes[0])
        # wide margins: 310 s and 308 s before, about 2 s and 0.5 s here
        check("laid within 60 s", laid < 60.0, laid)
        check("changed within 30 s", changed < 30.0, changed)

        # the picture covers its rectangle of the face (the holes under it are not covered;
        # they are 13-sided in the mesh, the 3D view's angle: within 1 %)
        import Part

        width = obj.BaseWidth * obj.ScaleX
        height = obj.BaseHeight * obj.ScaleY
        corner = V(middle.x + obj.XDistance - width / 2.0, middle.y - height / 2.0, 5)
        expected = face.common(Part.makePlane(width, height, corner)).Area
        covered = decal.covered_area(obj)
        check(
            "the picture covers its rectangle of the face",
            abs(covered - expected) < 0.01 * expected,
            (covered, expected),
        )
        normals = obj.MeshNormals
        check(
            "every normal points up",
            all(abs(n.z - 1.0) < 1e-6 for n in normals),
            [n for n in normals if abs(n.z - 1.0) >= 1e-6][:3],
        )
    finally:
        App.closeDocument(doc.Name)


# -- the knurl -----------------------------------------------------------------------------------
def knurl_case():
    from fission180 import pattern, pattern_worker
    from Fission180Tests.golden.builder import Builder
    from Fission180Tests.headless import pattern_benchmark as bench

    steps, _pattern = bench.CASES["geocache_no_thread"]()
    doc = App.newDocument("SlowKnurl")
    try:
        builder = Builder(doc)
        for step in steps:
            builder.run(step)
            doc.recompute()
        mirror = builder.objects["m1"]
        check("the Mirror is FreeCAD's", mirror.TypeId == "PartDesign::Mirrored", mirror.TypeId)
        check("a Mirror of a cut adds nothing", pattern._only_cuts(mirror))
        check("a Coil is not a pattern step", not pattern._only_cuts(builder.objects["c1"]))

        del pattern._DIFFERENCES[:]
        start = work_clock.start()
        first = pattern.feature_tools(mirror)
        once = work_clock.since(start)
        start = work_clock.start()
        again = pattern.feature_tools(mirror)
        twice = work_clock.since(start)
        note("what the Mirror removed: %.2f s, again %.3f s" % (once, twice))
        check("the Mirror removes one solid", [h for _t, h in first] == ["cut"], first)
        check("kept", len(pattern._DIFFERENCES) == 1, len(pattern._DIFFERENCES))
        check(
            "kept: the same solid again",
            [h for _t, h in again] == ["cut"]
            and abs(again[0][0].Volume - first[0][0].Volume) < 1e-12,
            again,
        )
        check("kept: a copy, not the kept solid", again[0][0] is not first[0][0])
        check("kept: much quicker the second time", twice < max(0.05, once / 4.0), (once, twice))

        # the copies of the book's knurl: Part's cut and the kernel's with oriented boxes
        base = builder.body.Shape
        tools = pattern.engine_tools(
            _Pattern(builder), {"pattern_type": "features"}, builder.body.Tip
        )
        moves = []
        for k in range(1, 25):
            move = App.Placement(V(), App.Rotation(V(0, 0, 1), 360.0 * k / 25))
            moves.append(move)
        cuts = [pattern._moved(tool, move) for tool, _how in tools for move in moves]
        check(
            "the kernel's own boolean is there",
            _occ() == (pattern_worker._kernel_boolean("cut", base, cuts[:1]) is not None),
        )
        start = time.time()
        plain = pattern.combine(base, [], cuts, True, heavy=False)
        plain_s = time.time() - start
        start = time.time()
        fast = pattern.combine(base, [], cuts, True, heavy=True)
        fast_s = time.time() - start
        note("knurl 25 around: Part's cut %.2f s, oriented boxes %.2f s" % (plain_s, fast_s))
        for name, shape in (("Part", plain), ("oriented boxes", fast)):
            check("%s: one valid solid" % name, shape.isValid() and len(shape.Solids) == 1)
        check(
            "the same volume",
            abs(plain.Volume - fast.Volume) < 1e-6,
            (repr(plain.Volume), repr(fast.Volume)),
        )
        check(
            "the same faces",
            len(plain.Faces) == len(fast.Faces),
            (len(plain.Faces), len(fast.Faces)),
        )
        check(
            "the same edges",
            len(plain.Edges) == len(fast.Edges),
            (len(plain.Edges), len(fast.Edges)),
        )
        check("the same area", abs(plain.Area - fast.Area) < 1e-6, (plain.Area, fast.Area))
        # the numbers of the code before (2026-12-17, the same copies, Part's cut)
        check("530 faces, as before", len(fast.Faces) == 530, len(fast.Faces))
        check("1105 edges, as before", len(fast.Edges) == 1105, len(fast.Edges))
        check(
            "143.146 mm3 taken, as before",
            abs((base.Volume - fast.Volume) - 143.146) < 0.01,
            base.Volume - fast.Volume,
        )
    finally:
        App.closeDocument(doc.Name)


# -- the AI checks ---------------------------------------------------------------------------------
def _holey_plate(n=12):
    import Part

    plate = Part.makeBox(n * 10, n * 10, 5)
    holes = [
        Part.makeCylinder(2, 5, V(5 + i * 10, 5 + j * 10, 0)) for i in range(n) for j in range(n)
    ]
    shape = plate.cut(holes)
    top = [e for e in shape.Edges if "Circle" in str(e.Curve) and e.BoundBox.ZMin > 4.9]
    return shape.makeFillet(0.5, top)


def edges_case():
    """EdgeFaces answers as ancestorsOfType; Design Advice's knife edges as they were."""
    import Part

    from fission180 import edge_faces, plastic_advice

    shape = _holey_plate(6)
    # a prism whose tip is 9.5 degrees: a knife edge
    tip = Part.Face(Part.makePolygon([V(0, 0, 0), V(30, 0, 0), V(0, 5, 0), V(0, 0, 0)]))
    sharp = tip.extrude(V(0, 0, 10))
    for name, part in (("holey plate", shape), ("a box with a wedge cut", sharp)):
        faces = edge_faces.EdgeFaces(part).faces
        same = True
        for edge in part.Edges:
            mine = faces(edge)
            theirs = part.ancestorsOfType(edge, Part.Face)
            if len(mine) != len(theirs) or not all(
                any(m.isSame(t) and m.Orientation == t.Orientation for t in theirs) for m in mine
            ):
                same = False
                break
        check("%s: the faces of each edge as ancestorsOfType gives them" % name, same)
        for face in part.Faces[:12]:
            point = face.CenterOfMass
            u, v = face.Surface.parameter(point)
            check(
                "%s: the normal of a %s face" % (name, face.Orientation),
                (edge_faces.normal_function(face)(point) - face.normalAt(u, v)).Length < 1e-9,
            )
        for face in part.Faces[:12]:
            point = face.CenterOfMass + V(0.01, 0.02, 0.03)
            got, on = plastic_advice._normal(face, point)
            check(
                "%s: Design Advice's normal of a %s face" % (name, face.Orientation),
                got is not None and (got - _normal_before(face, point)).Length < 1e-9,
                (got, _normal_before(face, point)),
            )
        eps = 1e-3
        if part is sharp:
            check("the prism has a knife edge", bool(plastic_advice.knife_edges(part, eps)))
        check(
            "%s: the knife edges as before" % name,
            plastic_advice.knife_edges(part, eps) == _knife_edges_before(part, eps),
            (plastic_advice.knife_edges(part, eps), _knife_edges_before(part, eps)),
        )


def _normal_before(face, point):
    try:
        u, v = face.Surface.parameter(point)
        n = face.normalAt(u, v)
        return V(n.x, n.y, n.z)
    except Exception:
        return None


def _knife_edges_before(shape, eps):
    """plastic_advice.knife_edges as it was (ancestorsOfType and face.normalAt each time)."""
    import Part

    from fission180 import plastic_advice_core as core

    found = {}
    for i, edge in enumerate(shape.Edges):
        try:
            if edge.Length < eps * 10:
                continue
            owners = shape.ancestorsOfType(edge, Part.Face)
            if len(owners) != 2 or owners[0].isSame(owners[1]):
                continue
            mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
            n1, n2 = (_normal_before(owners[0], mid), _normal_before(owners[1], mid))
            if n1 is None or n2 is None:
                continue
            n1.normalize()
            n2.normalize()
            between = math.degrees(math.acos(max(-1.0, min(1.0, n1.dot(n2)))))
            if between < 1.0:
                continue
            angle = 180.0 - between
            if not core.knife_issue(angle):
                continue
            into = (n1 + n2) * -1.0
            if into.Length < 1e-9:
                continue
            into.normalize()
            if not shape.isInside(mid + into * (eps * 20), eps, False):
                continue
            found["Edge%d" % (i + 1)] = angle
        except Exception:
            continue
    return found


def kernel_case():
    """A check and a split run by a command-line FreeCAD give what they give here."""
    import Part

    from fission180 import kernel_outside, rebuild

    plate = _holey_plate(8)
    other = Part.makeBox(40, 40, 8, V(10, 10, -2))
    kernel_outside.FORCE[0] = True
    try:
        runs = kernel_outside.STATE["runs"]
        outside = kernel_outside.is_valid(plate)
        split = kernel_outside.general_fuse(plate, other)
        went = kernel_outside.STATE["runs"] - runs
    finally:
        kernel_outside.FORCE[0] = False
    check("both ran in a command-line FreeCAD", went == 2, kernel_outside.STATE)
    check("the check gives isValid's answer", outside is True and plate.isValid())
    here, _map = plate.generalFuse([other])
    check(
        "the split gives the same pieces",
        sorted(round(x.Volume, 6) for x in split.Solids)
        == sorted(round(x.Volume, 6) for x in here.Solids),
        (len(split.Solids), len(here.Solids)),
    )
    here_runs = kernel_outside.STATE["here"]
    kernel_outside.is_valid(plate)
    check(
        "without a window it runs here",
        kernel_outside.STATE["here"] == here_runs + 1 and kernel_outside.STATE["runs"] == runs + 2,
    )

    # the split of a compare is kept for an unchanged pair
    del rebuild._PIECES[:]
    volumes = (plate.Volume, other.Volume)
    start = work_clock.start()
    first = rebuild._kept_pieces(plate, other, None, volumes)
    once = work_clock.since(start)
    start = work_clock.start()
    again = rebuild._kept_pieces(plate.copy(), other.copy(), None, volumes)
    twice = work_clock.since(start)
    note("a compare's split: %.2f s, again %.3f s" % (once, twice))
    check("the split kept", len(rebuild._PIECES) == 1, len(rebuild._PIECES))
    check("the same answer again", first[:3] == again[:3] and first[5] == again[5], (first, again))
    check("much quicker again", twice < max(0.05, once / 4.0), (once, twice))
    moved = other.copy()
    moved.translate(V(1, 0, 0))
    rebuild._kept_pieces(plate, moved, None, (plate.Volume, moved.Volume))
    check("a changed solid is split anew", len(rebuild._PIECES) == 2, len(rebuild._PIECES))


class _Pattern:
    """What engine_tools reads of a pattern step: its Originals."""

    def __init__(self, builder):
        self.Originals = [builder.objects["c1"], builder.objects["m1"]]


def _occ():
    try:
        import OCC.Core.BRepAlgoAPI  # noqa: F401

        return True
    except Exception:
        return False


def main():
    folder = tempfile.mkdtemp(prefix="fission180_slow_")
    for case in (lambda: decal_case(folder), edges_case, kernel_case, knurl_case):
        try:
            case()
        except Exception as exc:
            import traceback

            print(
                "[Fission 180] slow steps check BAD exception %s %s"
                % (exc, traceback.format_exc()),
                flush=True,
            )
    print("[Fission 180] slow steps check done %d" % COUNT[0], flush=True)


if __name__ == "__main__":
    main()
