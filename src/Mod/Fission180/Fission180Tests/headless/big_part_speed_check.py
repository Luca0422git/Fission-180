# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work on parts of 1,000 faces and more that froze or slowed Fission 180 (the performance hunt
of 2026-12-21), in real FreeCAD without a window (Fission180Tests/unit/
test_big_part_speed_freecad.py runs it). Each part of the check compares the quick answer with
the plain, slow way of finding it on small solids, then asks for it on a big plate:

- the faces joined to a face (Unstitch's Chain Selection, minutes on a plate of 1,700 faces);
- which corners of a part are inside corners (Shell, minutes on that plate);
- the faces and edges around an edge or a corner (Fillet's tangent chains);
- the edges Fusion draws no line for (after every change of a part);
- a point inside an area, and the areas of a whole sketch (the Extrude dialog, 3 s for 130);
- an area's triangles kept between two looks at a sketch;
- the edges a step picked found again after an earlier step was edited (minutes for 192 rounds);
- which edges of a face a sketch has already (Project, P: minutes on a face of 1,700 edges);
- whether a round or bevel has room on the face beside it (26 s before a chamfer of 320 edges);
- a solid built a second time is known as the one just checked, any other is not.

The limits on time are wide: the old ways took minutes. Prints "big part check BAD <what>" for a
failure and "big part check done <n>" at the end."""

import math
import time

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock

V = App.Vector
COUNT = [0]
COLS, ROWS = 16, 11  # 176 hexagon holes: 1,062 faces


def check(name, ok, detail=""):
    COUNT[0] += 1
    if not ok:
        print("[Fission 180] big part check BAD %s %s" % (name, detail), flush=True)


def timed(name, limit, fn):
    t0 = work_clock.start()
    out = fn()
    took = work_clock.since(t0)
    print("[Fission 180] big part %s: %.2f s" % (name, took), flush=True)
    check("%s in time" % name, took < limit, "%.1f s, allowed %g s" % (took, limit))
    return out


def hexagon(cx, cy, r):
    points = [V(cx + r * math.cos(math.pi / 3 * k), cy + r * math.sin(math.pi / 3 * k), 0) for k in range(7)]
    points[6] = points[0]
    return Part.makePolygon(points)


def plate():
    outer = Part.makePolygon([V(0, 0, 0), V(10 * COLS, 0, 0), V(10 * COLS, 10 * ROWS, 0), V(0, 10 * ROWS, 0), V(0, 0, 0)])
    holes = [hexagon(5 + 10 * i, 5 + 10 * j, 2.8) for i in range(COLS) for j in range(ROWS)]
    return Part.makeFace([outer] + holes, "Part::FaceMakerBullseye").Faces[0].extrude(V(0, 0, 8))


def solids():
    box = Part.makeBox(40, 30, 20)
    drilled = box.cut(Part.makeCylinder(5, 30, V(20, 15, -5)))
    parts = {
        "box": box,
        "mirrored box": box.mirror(V(0, 0, 0), V(1, 0, 0)),
        "drilled": drilled,
        "drilled, turned": drilled.rotated(V(1, 2, 3), V(1, 1, 0), 33),
        "drilled, mirrored": drilled.mirror(V(0, 0, 0), V(0, 1, 1)),
        "round hollow inside": box.cut(Part.makeSphere(6, V(20, 15, 10))),
        "square hollow inside": box.cut(Part.makeBox(5, 5, 5, V(10, 10, 10))),
        "boss": drilled.fuse(Part.makeCone(6, 2, 8, V(8, 8, 20))),
        "pocket": box.cut(Part.makeBox(20, 10, 10, V(10, 10, 12))),
        "rounded": box.makeFillet(3, box.Edges[:4]),
        "ring": Part.makeTorus(20, 5).cut(Part.makeBox(60, 60, 60, V(0, 0, -1))),
        "cup": Part.makeCylinder(5, 9).cut(Part.makeCylinder(3, 5, V(0, 0, 4))),
    }
    return {name: shape.Solids[0] for name, shape in parts.items()}


# -- joined faces ---------------------------------------------------------------------------------
def slow_connected(shape, start):
    faces, taken, todo = list(shape.Faces), {start}, [start]
    while todo:
        for edge in faces[todo.pop()].Edges:
            for other in shape.ancestorsOfType(edge, Part.Face):
                j = next((k for k, f in enumerate(faces) if f.isSame(other)), None)
                if j is not None and j not in taken:
                    taken.add(j)
                    todo.append(j)
    return ["Face%d" % (i + 1) for i in sorted(taken)]


def joined(parts, big):
    from fission180 import edge_faces

    for name, shape in parts.items():
        for start in (0, len(shape.Faces) - 1):
            check(
                "joined faces of %s" % name,
                edge_faces.connected(shape, "Face%d" % (start + 1)) == slow_connected(shape, start),
            )
    names = timed("joined faces", 15, lambda: edge_faces.connected(big, "Face1"))
    check("joined faces of the plate: all of them", len(names) == len(big.Faces), len(names))


# -- inside corners -------------------------------------------------------------------------------
def material(shape, edge):
    """How many of 24 points on a little circle round the edge's middle lie in the part."""
    middle = (edge.FirstParameter + edge.LastParameter) / 2.0
    p, t = edge.valueAt(middle), edge.tangentAt(middle)
    a = t.cross(V(1, 0, 0) if abs(t.x) < 0.9 else V(0, 1, 0)).normalize()
    b = t.cross(a).normalize()
    turn = [2.0 * math.pi * (k + 0.3) / 24.0 for k in range(24)]
    return sum(
        shape.isInside(p + (a * math.cos(w) + b * math.sin(w)) * 0.01, 1e-7, False) for w in turn
    )


def corners(parts, big):
    from fission180 import edge_faces, shelling

    for name, shape in parts.items():
        sides, found = edge_faces.EdgeFaces(shape), set()
        for edge in shape.Edges:
            faces = sides.faces(edge)
            if len(faces) != 2 or edge.Degenerated:
                continue
            for face, other in (faces, faces[::-1]):
                own = next(e for e in face.Edges if e.isSame(edge))
                if shelling.smooth_edge(face, other, own):
                    continue
                middle = own.valueAt((own.FirstParameter + own.LastParameter) / 2.0)
                inside = shelling._concave(shape, face, other, middle, own)
                found.add(inside)
                check("a corner of %s" % name, inside == (material(shape, edge) > 12), middle)
        for wanted in (True, False):
            check(
                "%s has %s corners" % (name, "inside" if wanted else "outside"),
                shelling._sharp_edges(shape, wanted) == (wanted in found),
            )
    check("the plate's hexagon holes have inside corners", shelling._sharp_edges(big, True))
    round_holes = Part.makeBox(200, 200, 8)
    round_holes = round_holes.cut(
        Part.makeCompound([Part.makeCylinder(2, 8, V(10 + 20 * i, 10 + 20 * j, 0)) for i in range(10) for j in range(10)])
    ).Solids[0]
    found = timed("inside corners, none there", 20, lambda: shelling._sharp_edges(round_holes, True))
    check("a plate with round holes has no inside corner", not found)
    top = max(big.Faces, key=lambda f: f.CenterOfMass.z)
    exact = timed("an opening's edges", 20, lambda: shelling._rim_exact(big, [top]))
    check("the plate's top can be an exact opening", exact is not None and len(exact) == 1, exact)


# -- around an element ----------------------------------------------------------------------------
def around(parts):
    from fission180 import edge_faces

    for name, shape in parts.items():
        del edge_faces._AROUND[:]
        for elements, big in ((shape.Edges, "Face"), (shape.Vertexes, "Face"), (shape.Vertexes, "Edge")):
            for element in elements:
                got = edge_faces.around(shape, element, big)
                want = shape.ancestorsOfType(element, getattr(Part, big))
                same = len(got) == len(want) and all(
                    a.isSame(b) and a.Orientation == b.Orientation for a, b in zip(got, want)
                )
                check("%ss around an element of %s" % (big, name), same)


# -- lines Fusion does not draw -------------------------------------------------------------------
def seams(parts, big):
    from fission180 import seam_edges

    for name, shape in parts.items():
        want = set()
        for number, edge in enumerate(shape.Edges, start=1):
            # (is_seam, not OpenCASCADE's isSeam: that one says yes to the ring's cut edges too)
            if not edge.Degenerated and any(
                seam_edges.is_seam(edge, f) for f in shape.ancestorsOfType(edge, Part.Face)
            ):
                want.add(number)
        got = seam_edges.hidden(shape)
        check("the seams of %s" % name, want <= got, (sorted(want), sorted(got)))
        if name == "ring":  # (a quarter cut away: two circles where it was cut stay edges)
            check("the cut edges of the ring stay", len(got) == 2, sorted(got))
        check("%s, asked again" % name, seam_edges._plain(shape) == got and seam_edges._plain(shape) == got)
    doc = App.newDocument("Seams")
    try:
        obj = doc.addObject("Part::Feature", "Part1")
        for name in ("drilled", "cup", "box", "drilled"):  # another shape: never the old answer
            obj.Shape = parts[name]
            check("not known before it is asked (%s)" % name, not seam_edges.known(obj))
            check("the seams of an object (%s)" % name, seam_edges.hidden_of(obj) == seam_edges.hidden(parts[name]))
            check("known after", seam_edges.known(obj))
        doc.removeObject("Part1")
        seam_edges.forget_object("Seams", "Part1")
        check("a deleted object's shape is let go", ("Seams", "Part1") not in seam_edges._CACHE)
    finally:
        App.closeDocument(doc.Name)
    check("no seam in a plate of flat faces", timed("seams", 15, lambda: seam_edges.hidden(big)) == set())


# -- sketch areas ---------------------------------------------------------------------------------
def slow_interior(face):
    """extrude.interior_point as it was: every sample of the 21 x 21 asked."""
    center = face.CenterOfMass
    if face.isInside(center, 1e-6, True):
        return center
    u0, u1, v0, v1 = face.ParameterRange
    points, inside = {}, set()
    for i in range(21):
        for j in range(21):
            p = points[(i, j)] = face.valueAt(u0 + (u1 - u0) * i / 20.0, v0 + (v1 - v0) * j / 20.0)
            if face.isInside(p, 1e-6, True):
                inside.add((i, j))
    around_ = ((1, 0), (-1, 0), (0, 1), (0, -1))
    deep = [k for k in inside if all((k[0] + a, k[1] + b) in inside for a, b in around_)]
    pool = deep or list(inside)
    return min((points[k] for k in pool), key=lambda p: (p - center).Length)


def rings():
    square = Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(20, 13, 0), V(0, 13, 0), V(0, 0, 0)])
    out = {}
    for name, wires in {
        "a square round a hole": [square, Part.Wire(Part.makeCircle(4, V(10, 6.5, 0)))],
        "a hole off the middle": [square, Part.Wire(Part.makeCircle(5, V(9, 6, 0)))],
        "a thin ring": [Part.Wire(Part.makeCircle(9)), Part.Wire(Part.makeCircle(8.6))],
        "a hair-thin ring": [Part.Wire(Part.makeCircle(9)), Part.Wire(Part.makeCircle(8.999))],
        "a plain square": [square],
    }.items():
        out[name] = Part.makeFace(wires, "Part::FaceMakerBullseye").Faces[0]
    return out


def areas():
    from fission180 import extrude, sketch_regions

    for name, face in rings().items():
        got, want = extrude.interior_point(face), slow_interior(face)
        center = face.CenterOfMass
        far = abs((got - center).Length - (want - center).Length)
        check("a point inside %s" % name, far < 1e-9, (got, want))
    doc = App.newDocument("Areas")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        lines = []
        for i in range(8):
            for j in range(8):
                x, y = 20 * i, 20 * j
                c = [V(x, y, 0), V(x + 10, y, 0), V(x + 10, y + 10, 0), V(x, y + 10, 0)]
                lines += [Part.LineSegment(c[k], c[(k + 1) % 4]) for k in range(4)]
                lines.append(Part.Circle(V(x + 5, y + 5, 0), V(0, 0, 1), 2.5))
        sketch.addGeometry(lines, False)
        doc.recompute()
        got = timed("a whole sketch's areas", 10, lambda: extrude.expand_whole([(sketch, "")]))
        whole = extrude._whole_sketch_faces(sketch)
        want = []
        for name, face in extrude.regions(sketch):
            point = slow_interior(face)
            if any(w.isInside(point, 1e-6, True) for w in whole):
                want.append((sketch, name))
        check("a whole sketch's areas: the 64 squares without their holes", len(got) == 64, len(got))
        check("the same areas as before", got == want)
        # triangles, kept: the same as made anew, and new ones once a curve moves
        first = sketch_regions.sketch_regions(sketch)
        kept = [sketch_regions.triangles(face, 0.05) for face in first]
        again = [sketch_regions.triangles(face, 0.05) for face in sketch_regions.sketch_regions(sketch)]
        check("an unchanged area's triangles are not made again", all(a is b for a, b in zip(kept, again)))
        for face, (points, triangles) in zip(first, again):
            plain = face.tessellate(0.05)
            same = triangles == plain[1] and all((p - q).Length == 0 for p, q in zip(points, plain[0]))
            check("an area's triangles", same and len(points) == len(plain[0]))
        sketch.delGeometry(4)
        sketch.addGeometry(Part.Circle(V(5, 5, 0), V(0, 0, 1), 3.0), False)
        doc.recompute()
        for face in sketch_regions.sketch_regions(sketch):
            points, triangles = sketch_regions.triangles(face, 0.05)
            size = sum(
                (points[b] - points[a]).cross(points[c] - points[a]).Length / 2.0 for a, b, c in triangles
            )
            check("the triangles cover the area", abs(size - face.Area) < 0.01 * face.Area, (size, face.Area))
    finally:
        App.closeDocument(doc.Name)


# -- picked elements found again after an edit -----------------------------------------------------
def drilled_plate(nx, ny, radius=2.0, height=8.0, skip=(), shift=0.0):
    box = Part.makeBox(12 * nx + 8, 12 * ny + 8, height)
    holes = [
        Part.makeCylinder(radius, height, V(10 + shift + 12 * i, 10 + 12 * j, 0))
        for i in range(nx)
        for j in range(ny)
        if (i, j) not in skip
    ]
    return box.cut(Part.makeCompound(holes)).Solids[0]


def slow_spot(pool, kind, rec, scale, among, but=()):
    """refind.Pool.spot by comparing with every element."""
    from fission180 import refind

    for i in sorted(among):
        if i not in but and refind._same_place(rec, pool.place_rec(kind, i), scale):
            return i
    return None


def slow_find(shape, element):
    """follow.find(fuzzy=False) by comparing with every element."""
    from fission180 import follow

    for i, other in enumerate(follow._elements(shape, element.ShapeType), start=1):
        if follow.same(element, other):
            return "%s%d" % (element.ShapeType, i)
    return None


def found_again():
    from fission180 import follow, refind

    before = drilled_plate(5, 4)
    edits = {
        "nothing": drilled_plate(5, 4),
        "taller": drilled_plate(5, 4, height=9.0),
        "wider holes": drilled_plate(5, 4, radius=2.5),
        "a hole less": drilled_plate(5, 4, skip={(2, 2)}),
        "moved holes": drilled_plate(5, 4, shift=1.0),
    }
    spot = refind.Pool.spot
    for name, after in edits.items():
        for kind, count in (("Edge", len(before.Edges)), ("Face", len(before.Faces))):
            for index in range(1, count + 1, 5):
                rec = refind.describe(refind.pool_of(before), "%s%d" % (kind, index))
                quick = refind.find_again(refind.Pool(after), rec)
                refind.Pool.spot = slow_spot
                try:
                    slow = refind.find_again(refind.Pool(after), rec)
                finally:
                    refind.Pool.spot = spot
                same = (quick.name, quick.why, quick.alike) == (slow.name, slow.why, slow.alike)
                check("%s%d after the edit %s" % (kind, index, name), same, (quick, slow))
                element = before.getElement("%s%d" % (kind, index)).copy()
                got, want = follow.find(after, element, fuzzy=False), slow_find(after, element)
                check("%s%d followed, %s" % (kind, index, name), got == want, (got, want))
    # every rim of 176 holes after the plate got thicker (a fillet of them all: minutes)
    old, new = drilled_plate(16, 11), drilled_plate(16, 11, height=9.0)
    rims = [i for i, e in enumerate(old.Edges, 1) if e.isClosed() and e.CenterOfMass.z > 7.9]
    pool = refind.pool_of(old)
    records = [refind.describe(pool, "Edge%d" % i) for i in rims]

    def again():
        taken = set()
        for rec in records:
            name = refind.find_again(refind.pool_of(new), rec, taken).name
            if name:
                taken.add(name)
        return taken

    timed("the rims of 176 holes found again", 25, again)
    copies = [old.getElement("Edge%d" % i).copy() for i in rims]
    names = timed("the same rims followed", 25, lambda: [follow.find(new, e) for e in copies])
    check("every rim followed", len(names) == 176 and None not in names, len(names))


# -- Project ---------------------------------------------------------------------------------------
def slow_missing(sketch, obj, sub):
    """sketch_auto_project.missing_edges, every edge compared with every edge."""
    from fission180 import sketch_auto_project as sap

    shape, names = obj.Shape, []
    wanted = shape.getElement(sub).Edges if sub.startswith("Face") else [shape.getElement(sub)]
    for edge in wanted:
        names.append("Edge%d" % next(i for i, e in enumerate(shape.Edges, 1) if e.isSame(edge)))
    known = []
    for ref, subs in sketch.ExternalGeometry:
        for name in subs:
            element = ref.Shape.getElement(name)
            known += list(element.Edges) if name.startswith("Face") else [element]
    missing = []
    for name in names:
        edge = shape.getElement(name)
        first, last = edge.ParameterRange
        points = [edge.valueAt(first + (last - first) * k) for k in (0.0, 0.5, 1.0)]
        if not all(sap._on(known, p) for p in points):
            missing.append(name)
    return missing, len(names) - len(missing)


def project(big):
    from fission180 import edge_faces, sketch_auto_project

    small = drilled_plate(3, 2)
    for index, edge in enumerate(small.Edges, start=1):
        check("the number of Edge%d" % index, edge_faces.edge_number(small, edge) == index)
    check("no number for another part's edge", edge_faces.edge_number(small, big.Edges[0]) is None)
    doc = App.newDocument("Project")
    try:
        part = doc.addObject("Part::Feature", "Plate")
        part.Shape = small
        earlier = doc.addObject("Part::Feature", "Earlier")  # the same plate before two holes
        earlier.Shape = drilled_plate(3, 2, skip={(1, 1), (2, 0)})
        doc.recompute()
        faces = [i for i, f in enumerate(small.Faces, 1) if len(f.Edges) > 4]
        for refs in ([], [(earlier, "Face")], [(part, "Edge1")]):
            sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
            for ref, name in refs:
                if name == "Face":
                    flat = max(range(len(ref.Shape.Faces)), key=lambda i: len(ref.Shape.Faces[i].Edges))
                    name = "Face%d" % (flat + 1)
                sketch.addExternal(ref.Name, name, True, False)
            doc.recompute()
            for sub in ["Face%d" % i for i in faces] + ["Edge%d" % i for i in range(1, 12)]:
                got = sketch_auto_project.missing_edges(sketch, part, sub)
                want = slow_missing(sketch, part, sub)
                check("%s: the edges still to project (%d links)" % (sub, len(refs)), got == want, (got, want))
        part.Shape = big
        doc.recompute()
        top = max(range(len(big.Faces)), key=lambda i: len(big.Faces[i].Edges)) + 1
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addExternal(part.Name, "Face%d" % top, True, False)
        doc.recompute()
        found = timed(
            "a face with 1,060 edges projected already",
            20,
            lambda: sketch_auto_project.missing_edges(sketch, part, "Face%d" % top),
        )
        check("all of them are there", found == ([], len(big.Faces[top - 1].Edges)), (len(found[0]), found[1]))
    finally:
        App.closeDocument(doc.Name)


# -- a blend with nowhere to land ------------------------------------------------------------------
def landing():
    from fission180 import fillet_section

    plate_ = drilled_plate(6, 5)  # (holes 12 mm apart, 4 mm wide: 8 mm between two rims)
    every = plate_.Edges
    quick = fillet_section._clearly_on
    for index in range(1, len(every) + 1, 3):
        for kind in ("fillet", "chamfer"):
            for size in (0.5, 3.9, 4.5, 7.9, 8.1, 9.0):
                got = fillet_section.misses(kind, plate_, (index, size, size), every)
                fillet_section._clearly_on = lambda *_: False
                try:
                    want = fillet_section.misses(kind, plate_, (index, size, size), every)
                finally:
                    fillet_section._clearly_on = quick
                check("a %s of %g mm on Edge%d" % (kind, size, index), got == want, (got, want))


# -- a solid made twice ---------------------------------------------------------------------------
def twins(parts):
    from fission180 import shape_checks

    box = parts["box"]
    one, two = box.makeFillet(1, box.Edges), box.makeFillet(1, box.Edges)
    check("the same round built twice", shape_checks._twins(one, two))
    check("another radius", not shape_checks._twins(one, box.makeFillet(1.0000001, box.Edges)))
    check("other edges", not shape_checks._twins(one, box.makeFillet(1, box.Edges[:4])))
    moved = two.copy()
    moved.Placement = App.Placement(V(1, 0, 0), App.Rotation())
    check("the same round somewhere else", not shape_checks._twins(one, moved))


def main():
    t0 = time.perf_counter()
    parts, big = solids(), plate()
    print("[Fission 180] big part solids made in %.1f s" % (time.perf_counter() - t0), flush=True)
    check("the plate has over 1,000 faces", len(big.Faces) > 1000, len(big.Faces))
    for name, fn in (
        ("joined", lambda: joined(parts, big)),
        ("corners", lambda: corners(parts, big)),
        ("around", lambda: around(parts)),
        ("seams", lambda: seams(parts, big)),
        ("areas", areas),
        ("found again", found_again),
        ("project", lambda: project(big)),
        ("landing", landing),
        ("twins", lambda: twins(parts)),
    ):
        t0 = time.perf_counter()
        try:
            fn()
            print("[Fission 180] big part %s checked in %.1f s" % (name, time.perf_counter() - t0), flush=True)
        except Exception as exc:
            import traceback

            check(name, False, "%s\n%s" % (exc, traceback.format_exc()))
    print("[Fission 180] big part check done %d" % COUNT[0], flush=True)


if __name__ == "__main__":
    main()
