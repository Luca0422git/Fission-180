# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull on many faces in separate places, done piece by piece (outline 9.1, speed).

Picking the 100 rounded holes of a plate moves 100 small, separate things, yet every boolean
of the plain way works on the whole plate (each fuse 0.6 s, the rounds taken off and put back
over all 206 faces): 4.8 s for the first exact preview. Here the faces are grouped by place;
the part is cut into a small piece around each group (one boolean); each piece gets the Press
Pull of its faces (presspull_core.press_pull, rounds and all); pieces of the same shape with
their faces in the same places (the 100 holes) are done once and the result moved to the
others; the rest of the part and the new pieces are put back together (one boolean).

Safety: a piece is only used when everything that changed in it stays clear of the cut it was
made with (a neighbour extended far, at a grazing slope, would reach it): otherwise, or when
the faces are not in separate small places, None is returned and the whole part is used, as
before. What does not depend on the distance (the pieces, the rest) is kept for the drag.
"""

from . import shape_id

TOL = 1e-6
MIN_FACES = 4  # fewer faces: the whole part is as quick
_KEPT = {}


def _union_groups(boxes):
    """Groups (lists of indices) of boxes that overlap, directly or through others."""
    parent = list(range(len(boxes)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if boxes[i].intersect(boxes[j]):
                parent[root(i)] = root(j)
    groups = {}
    for i in range(len(boxes)):
        groups.setdefault(root(i), []).append(i)
    return list(groups.values())


def _margin(base, faces, distance):
    """How far around the faces a change can reach: the distance twice over, and the rounds
    along them (taken off and made again). A piece whose change still reaches its cut is
    refused afterwards (_inside): the whole part is used then."""
    rounds = _rounds(base, faces)
    return 2.0 * abs(distance) + 2.0 * rounds + 0.5


def _rounds(base, faces):
    """The largest radius of the rounds along the faces (0: none)."""
    from . import presspull_blends

    rounds = 0.0
    try:
        index = presspull_blends._Index(base)
        moved = [index.which(f) for f in faces]
        if None not in moved:
            for i in presspull_blends.blends_next_to(index, moved) or ():
                rounds = max(rounds, presspull_blends.radius(index.faces[i]))
    except Exception:
        pass
    return rounds


def _prepare(base, faces, margin):
    """[(piece, its region box, its faces, its shape key)] or None."""
    import FreeCAD as App
    import Part

    whole = base.BoundBox
    boxes = []
    for face in faces:
        box = App.BoundBox(face.BoundBox)
        box.enlarge(margin)
        boxes.append(box)
    groups = _union_groups(boxes)
    if len(groups) < 2:
        return None
    regions = []
    for group in groups:
        box = App.BoundBox(boxes[group[0]])
        for i in group[1:]:
            box.add(boxes[i])
        # a group as big as the part is no small place: the whole part it is
        if (
            box.XLength > 0.6 * whole.XLength
            and box.YLength > 0.6 * whole.YLength
            and box.ZLength > 0.6 * whole.ZLength
        ):
            return None
        regions.append((box, [faces[i] for i in group]))
    # the groups' boxes may have grown into each other: merged once more
    merged = _union_groups([r[0] for r in regions])
    if len(merged) != len(regions):
        return None
    alike = _alike_pieces(base, regions)
    if alike is not None:
        return alike
    solids = [
        Part.makeBox(b.XLength, b.YLength, b.ZLength, App.Vector(b.XMin, b.YMin, b.ZMin))
        for b, _f in regions
    ]
    region = solids[0].multiFuse(solids[1:]) if len(solids) > 1 else solids[0]
    cut_out = base.common(region)
    solids = [(s, s.BoundBox.Center) for s in cut_out.Solids]  # (read once: 1.2 s for 100)
    pieces = []
    for box, group in regions:
        inside = [s for s, centre in solids if box.isInside(centre)]
        if len(inside) != 1:
            return None  # the box holds two separate bits of the part: not handled here
        piece = inside[0]
        found = []
        for face in group:
            twin = _twin(piece, face)
            if twin is None:
                return None
            found.append(twin)
        pieces.append((piece, box, found, _shape_key(piece, found)))
    return pieces


def _local(base_faces, box):
    """What of the part lies in `box`, measured from its corner: the faces inside it and the
    flat faces crossing it (their planes), or None when a crossing face is not flat or has an
    edge inside the box that is not an inside face's (then the piece is not told by these)."""
    corner = _corner(box)
    inside, crossing = [], []
    for entry in base_faces:
        face, fbox, kind = entry[0], entry[1], entry[2]
        if not box.intersect(fbox):
            continue
        if box.isInside(fbox):
            inside.append(face)
        else:
            if kind != "Plane":
                return None
            crossing.append(entry)
    inner_edges = [e for f in inside for e in f.Edges]
    planes = []
    for entry in crossing:
        face = entry[0]
        if len(entry) == 3:  # the face's edges and their boxes, read once for all boxes
            entry.append([(e, e.BoundBox) for e in face.Edges])
        for edge, ebox in entry[3]:
            if not box.intersect(ebox):
                continue
            if not any(edge.isSame(e) for e in inner_edges):
                return None  # an edge of its own inside the box (a corner, a step)
        n = face.Surface.Axis
        planes.append((_key(n, 9), round((face.Surface.Position - corner).dot(n), 9)))
    key = (
        round(box.XLength, 9),
        round(box.YLength, 9),
        round(box.ZLength, 9),
        tuple(sorted(planes)),
        tuple(
            sorted(
                (type(f.Surface).__name__, _key(f.CenterOfMass - corner), round(f.Area, 6))
                for f in inside
            )
        ),
    )
    return key, inside


def _alike_pieces(base, regions):
    """The pieces when every region holds the same thing (the same faces inside, moved, the
    same flat faces crossing it and nothing else): one piece is cut out and moved to the
    others (cutting 100 out of a plate was 0.5 s of the first preview). None otherwise."""
    import FreeCAD as App
    import Part

    base_faces = [[f, f.BoundBox, type(f.Surface).__name__] for f in base.Faces]
    keys = []
    for box, _group in regions:
        found = _local(base_faces, box)
        if found is None:
            return None
        keys.append(found[0])
    if len(set(keys)) != 1:
        return None
    ref_box = regions[0][0]
    tool = Part.makeBox(
        ref_box.XLength,
        ref_box.YLength,
        ref_box.ZLength,
        App.Vector(ref_box.XMin, ref_box.YMin, ref_box.ZMin),
    )
    ref = base.common(tool)
    if len(ref.Solids) != 1:
        return None
    ref = ref.Solids[0]
    ref_faces = ref.Faces
    pieces = []
    ref_key = None
    ref_where = None
    for box, group in regions:
        shift = _corner(box) - _corner(ref_box)
        piece = ref.copy()
        piece.translate(shift)
        if ref_where is None:  # the first: its faces found as usual, their places kept
            found = []
            for face in group:
                twin = _twin(piece, face)
                if twin is None:
                    return None
                found.append(twin)
            ref_where = [next(i for i, f in enumerate(piece.Faces) if f.isSame(t)) for t in found]
            ref_key = _shape_key(piece, found)
        else:  # the same faces of a moved copy (its faces come in the same order)
            moved_faces = piece.Faces
            found = [moved_faces[i] for i in ref_where]
            for face, twin in zip(group, found):
                if (face.CenterOfMass - twin.CenterOfMass).Length > 1e-6:
                    return None  # not where they should be: not alike after all
        pieces.append((piece, box, found, ref_key))
    del ref_faces
    return pieces


def _twin(piece, face):
    """The face of `piece` that is (the part inside the piece of) `face`."""
    from . import presspull_core as core

    point = core._inner_point(face)
    for candidate in piece.Faces:
        if type(candidate.Surface) is not type(face.Surface):
            continue
        if core.same_face(candidate, face):
            return candidate
        try:
            if candidate.isInside(point, 1e-5, True) and candidate.Area <= face.Area + 1e-6:
                u, v = candidate.Surface.parameter(point)
                fu, fv = face.Surface.parameter(point)
                if candidate.normalAt(u, v).dot(face.normalAt(fu, fv)) > 0.999:
                    return candidate
        except Exception:
            continue
    return None


def _corner(box):
    import FreeCAD as App

    return App.Vector(box.XMin, box.YMin, box.ZMin)


def _key(vector, digits=5):
    return (round(vector.x, digits), round(vector.y, digits), round(vector.z, digits))


def _shape_key(piece, faces):
    """What two pieces share when they are the same shape with their faces in the same
    places, moved: their corners and faces measured from their box's corner."""
    corner = _corner(piece.BoundBox)
    return (
        tuple(sorted(_key(v.Point - corner) for v in piece.Vertexes)),
        tuple(
            sorted((type(f.Surface).__name__, _key(f.CenterOfMass - corner)) for f in piece.Faces)
        ),
        tuple(sorted(_key(f.CenterOfMass - corner) for f in faces)),
    )


def _inside(changed, box):
    """True if `changed` stays inside `box`, clear of its sides (the cut the piece was made
    with): a neighbour extended far, at a grazing slope, would reach it."""
    import FreeCAD as App

    inner = App.BoundBox(box)
    inner.enlarge(-1e-3 * max(1.0, box.DiagonalLength))
    return inner.isInside(changed.BoundBox)


def _bucket(distance):
    """The distance rounded up to a power of two (at least 0.5 mm): the pieces cut for it serve
    every distance of a drag up to there."""
    import math

    return 2.0 ** math.ceil(math.log(max(abs(distance), 0.5), 2))


def _prepared(base, faces, distance):
    bucket = _bucket(distance)
    try:
        key = (shape_id.of(base), tuple(shape_id.of(f) for f in faces), bucket)
    except Exception:
        key = None
    kept = _KEPT.get("last")
    if key is not None and kept is not None and kept[0] == key and kept[1].isSame(base):
        return kept[2]
    # only where rounds are next to the faces: there the whole part is slow (taking 100 rounds
    # off and putting them back); plain faces are as quick on the whole part
    made = None
    if _rounds(base, faces) > 0.0:
        made = _prepare(base, faces, _margin(base, faces, bucket))
    if key is not None:
        _KEPT["last"] = (key, base, made)
    return made


def forget():
    _KEPT.clear()


def press_pull(base, faces, distance, move):
    """`base` with `faces` moved by `distance`, piece by piece; `move(shape, faces, distance)`
    moves faces of one piece (presspull_core.press_pull). None when this does not apply or a
    piece's change reaches its cut (the caller then works on the whole part)."""
    if len(faces) < MIN_FACES:
        return None
    pieces = _prepared(base, faces, distance)
    if pieces is None:
        return None
    done = {}
    added, removed, new_pieces = [], [], []
    for piece, box, found, key in pieces:
        if key not in done:
            new = move(piece, found, distance)
            grown, shrunk = new.cut(piece), piece.cut(new)
            for changed in (grown, shrunk):
                if changed.isNull() or not changed.Solids or changed.Volume < TOL:
                    continue
                if not _inside(changed, box):
                    return None  # the change reaches the cut: the whole part it is
            done[key] = (
                piece,
                new,
                grown if grown.Solids and grown.Volume >= TOL else None,
                shrunk if shrunk.Solids and shrunk.Volume >= TOL else None,
            )
        ref, new, grown, shrunk = done[key]
        shift = _corner(piece.BoundBox) - _corner(ref.BoundBox)
        moved = new.copy()
        moved.translate(shift)
        new_pieces.append((moved, box))
        for changed, out in ((grown, added), (shrunk, removed)):
            if changed is not None:
                bit = changed.copy()
                bit.translate(shift)
                out.append(bit)
    sewn = _sewn(base, faces, distance, new_pieces)
    if sewn is not None:
        return sewn
    result = base
    if added:
        result = result.fuse(added)
    if removed:
        result = result.cut(removed)
    from . import merge_faces

    return merge_faces.refined(result)


def _outside(base, boxes):
    """The faces of `base` outside every piece's box, and the parts outside the boxes of the
    faces that cross one (a plate's top and bottom round 100 holes): kept for the drag (the
    cut of those big faces was 0.7 s of each step)."""
    import FreeCAD as App
    import Part

    keep, cross = [], []
    for face in base.Faces:
        fb = face.BoundBox
        hits = [b for b in boxes if b.intersect(fb)]
        if not hits:
            keep.append(face)
        elif any(b.isInside(fb) for b in hits):
            continue  # inside a piece: the piece's own faces stand for it
        else:
            cross.append(face)
    left = []
    plans = []
    for face in cross:
        _PLANS.clear()
        quick = _flat_outside(face, boxes)
        if quick is None:
            left.append(face)
        else:
            keep.append(quick)
            plans.append((quick, _PLANS.get(id(face))))
    _PLANS.clear()
    _LAST_PLANS[:] = plans
    cross = left
    if cross:
        region = Part.Compound(
            [
                Part.makeBox(b.XLength, b.YLength, b.ZLength, App.Vector(b.XMin, b.YMin, b.ZMin))
                for b in boxes
            ]
        )
        for face in cross:
            keep += face.cut(region).Faces
    return keep


_PLANS = {}  # the face _flat_outside worked on -> (outline, holes kept, axis, level, normal)
_LAST_PLANS = []  # [(the face built round the boxes, its plan)] of the last _outside


def _flat_outside(face, boxes):
    """A flat face square to an axis, crossed by boxes: the part of it outside them, built from
    its own outline and the boxes' rectangles (no boolean: the cut of a plate's top round 100
    boxes was 0.3 s). Only when each box's rectangle lies inside the outline and each of the
    face's holes is inside a box or clear of all of them; None otherwise."""
    import FreeCAD as App
    import Part

    if type(face.Surface).__name__ != "Plane":
        return None
    n = face.Surface.Axis
    axis = None
    for i, c in enumerate((n.x, n.y, n.z)):
        if abs(abs(c) - 1.0) < 1e-12:
            axis = i
    if axis is None:
        return None
    level = (face.Surface.Position.x, face.Surface.Position.y, face.Surface.Position.z)[axis]
    outer = face.OuterWire
    outline = Part.Face(outer)
    obox = outer.BoundBox
    # an outline that is its own box (a plate's rectangle): a corner is inside it when it is
    # inside the box, clear of its sides (no classification of every corner)
    square = abs(outline.Area - _area_across(obox, axis)) < 1e-9 * max(1.0, outline.Area)
    holes = [w for w in face.Wires if not w.isSame(outer)]
    rects = []
    for box in boxes:
        low = (box.XMin, box.YMin, box.ZMin)
        high = (box.XMax, box.YMax, box.ZMax)
        if not (low[axis] < level < high[axis]):
            continue
        a, b = [i for i in range(3) if i != axis]
        corners = []
        for u, v in ((low[a], low[b]), (high[a], low[b]), (high[a], high[b]), (low[a], high[b])):
            p = [0.0, 0.0, 0.0]
            p[axis], p[a], p[b] = level, u, v
            corners.append(App.Vector(*p))
        for c in corners:
            if square:
                xyz = (c.x, c.y, c.z)
                lo, hi = (obox.XMin, obox.YMin, obox.ZMin), (obox.XMax, obox.YMax, obox.ZMax)
                if not all(lo[i] + 1e-6 < xyz[i] < hi[i] - 1e-6 for i in (a, b)):
                    return None  # the box reaches the face's outline
            elif not outline.isInside(c, 1e-7, True) or outer.distToShape(Part.Vertex(c))[0] < 1e-6:
                return None
        rects.append(Part.makePolygon(corners + [corners[0]]))
    kept_holes = []
    for hole in holes:
        hb = hole.BoundBox
        inside = [b for b in boxes if b.isInside(hb)]
        touching = [b for b in boxes if b.intersect(hb)]
        if inside:
            continue
        if touching:
            return None
        kept_holes.append(hole)
    _PLANS[id(face)] = (outer, kept_holes, axis, level, n if face.Orientation != "Reversed" else -n)
    made = _with_holes(outer, kept_holes + rects)
    if made is None:
        try:
            made = Part.Face([outer] + kept_holes + rects, "Part::FaceMakerBullseye")
        except Exception:
            return None
        if made.isNull() or not made.isValid() or len(made.Faces) != 1:
            return None
    made = made.Faces[0]
    u, v = made.Surface.parameter(made.CenterOfMass)
    if made.normalAt(u, v).dot(n if face.Orientation != "Reversed" else -n) < 0:
        made.reverse()
    return made


def _with_holes(outer, holes):
    """The face of `outer` with `holes`, each running the other way round to the outline (what
    makes it a hole); no face maker sorting wires out (Bullseye: 0.2 s for a plate's top with
    100 rectangles). Which way a hole runs is tried on the outline alone (the turn its edges
    carry inside the wire is not what Part.Face(wire) reads). None when the area is not the
    outline's less the holes' (the caller uses Bullseye)."""
    import Part

    try:
        whole = Part.Face(outer).Area
        turned = []
        for wire in holes:
            hole = Part.Face(wire).Area
            trial = Part.Face(outer)
            trial.cutHoles([wire])
            if abs(trial.Area - (whole - hole)) > 1e-6 * max(1.0, whole):
                wire = Part.Wire([e.reversed() for e in reversed(wire.OrderedEdges)])
            turned.append((wire, hole))
        face = Part.Face(outer)
        face.cutHoles([w for w, _a in turned])
        area = whole - sum(a for _w, a in turned)
        if abs(face.Area - area) > 1e-6 * max(1.0, area):
            return None
        # (no isValid here: 0.07 s for a face with 100 holes; the whole solid is checked once,
        # presspull_core.check_result, and a refused solid sends the part the boolean way)
        return face
    except Exception:
        return None


def _area_across(box, axis):
    sides = [box.XLength, box.YLength, box.ZLength]
    del sides[axis]
    return sides[0] * sides[1]


def _on_box_side(face, box, tol=1e-7):
    """True if `face` lies flat on a side of `box` (a face the piece was cut with)."""
    fb = face.BoundBox
    for low, high, side_low, side_high in (
        (fb.XMin, fb.XMax, box.XMin, box.XMax),
        (fb.YMin, fb.YMax, box.YMin, box.YMax),
        (fb.ZMin, fb.ZMax, box.ZMin, box.ZMax),
    ):
        if high - low < tol and (abs(low - side_low) < tol or abs(low - side_high) < tol):
            return True
    return False


def _sewn(base, faces, distance, new_pieces):
    """The part made again from its faces instead of a boolean: the faces outside the pieces
    (kept for the drag) and the new pieces' own faces (not those they were cut with), sewn
    into one closed shell. A fuse of the plate with 100 changed bits was 1.6 s; this is about
    0.6 s. None when the faces do not close (then the boolean is used)."""
    import Part

    try:
        key = (shape_id.of(base), tuple(shape_id.of(f) for f in faces), "outside")
        kept = _KEPT.get("outside")
        boxes = [box for _p, box in new_pieces]
        where = tuple(
            tuple(round(x, 9) for x in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax))
            for b in boxes
        )
        if kept is not None and kept[0] == key and kept[1].isSame(base) and kept[2] == where:
            outside, plans = kept[3], kept[4]
        else:
            outside = _outside(base, boxes)
            plans = [p for p in _LAST_PLANS if p[1] is not None]
            _KEPT["outside"] = (key, base, where, outside, plans)
        joined = _joined(outside, plans, new_pieces)
        if joined is not None:
            return joined
        own = []
        for piece, box in new_pieces:
            own += [f for f in piece.Faces if not _on_box_side(f, box)]
        shell = Part.Shell(outside + own)
        shell.sewShape()
        shells = [shell] if shell.ShapeType == "Shell" else shell.Shells
        if len(shells) != 1 or not shells[0].isClosed():
            return None
        solid = Part.Solid(shells[0])
        if solid.Volume < 0:
            solid.reverse()
        from . import merge_faces

        solid = merge_faces.refined(solid)
        if len(solid.Solids) != 1:
            return None
        return solid  # (presspull_core.check_result checks it is valid; refused, the boolean)
    except Exception:
        return None


def _on_plan(face, plan, tol=1e-7):
    """True if `face` is flat and lies on the plan's plane, facing the same way."""
    if type(face.Surface).__name__ != "Plane":
        return False
    _outer, _holes, axis, level, normal = plan
    box = face.BoundBox
    low = (box.XMin, box.YMin, box.ZMin)[axis]
    high = (box.XMax, box.YMax, box.ZMax)[axis]
    if abs(low - level) > tol or abs(high - level) > tol:
        return False
    n = face.Surface.Axis
    if face.Orientation == "Reversed":
        n = -n
    return n.dot(normal) > 0.5


def _joined(outside, plans, new_pieces):
    """The part made again with the flat faces that cross the pieces made whole at once: their
    outline, the holes they keep, and the new holes of the pieces' faces on the same plane
    (instead of a face cut round the boxes and the pieces' bits of it merged back with
    removeSplitter: 0.24 s). So nothing is split, and no removeSplitter is needed. None when a
    piece's face on such a plane does not reach its box all round (then the general way)."""
    import Part

    if not plans:
        return None
    prebuilt = [p[0] for p in plans]
    keep = [f for f in outside if not any(f is q for q in prebuilt)]
    holes = [[] for _p in plans]
    own = []
    for piece, box in new_pieces:
        for face in piece.Faces:
            if _on_box_side(face, box):
                continue
            target = None
            for k, (_made, plan) in enumerate(plans):
                if _on_plan(face, plan):
                    target = k
                    break
            if target is None:
                own.append(face)
                continue
            outer = face.OuterWire
            if not all(_edge_on_box_side(e, box) for e in outer.Edges):
                return None  # an island on the plane: not a piece of the crossing face
            holes[target] += [w for w in face.Wires if not w.isSame(outer)]
    whole = []
    for (_made, plan), new_holes in zip(plans, holes):
        outer, kept_holes, _axis, _level, normal = plan
        face = _with_holes(outer, kept_holes + new_holes)
        if face is None:
            return None
        u, v = face.Surface.parameter(face.CenterOfMass)
        if face.normalAt(u, v).dot(normal) < 0:
            face.reverse()
        whole.append(face)
    shell = Part.Shell(keep + whole + own)
    shell.sewShape()
    shells = [shell] if shell.ShapeType == "Shell" else shell.Shells
    if len(shells) != 1 or not shells[0].isClosed():
        return None
    solid = Part.Solid(shells[0])
    if solid.Volume < 0:
        solid.reverse()
    return solid


def _edge_on_box_side(edge, box, tol=1e-7):
    eb = edge.BoundBox
    for low, high, side_low, side_high in (
        (eb.XMin, eb.XMax, box.XMin, box.XMax),
        (eb.YMin, eb.YMax, box.YMin, box.YMax),
        (eb.ZMin, eb.ZMax, box.ZMin, box.ZMax),
    ):
        if high - low < tol and (abs(low - side_low) < tol or abs(low - side_high) < tol):
            return True
    return False
