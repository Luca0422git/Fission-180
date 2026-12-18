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
        key = (base.hashCode(), tuple(f.hashCode() for f in faces), bucket)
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
    return result.removeSplitter()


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
        key = (base.hashCode(), tuple(f.hashCode() for f in faces), "outside")
        kept = _KEPT.get("outside")
        boxes = [box for _p, box in new_pieces]
        where = tuple(
            tuple(round(x, 9) for x in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax))
            for b in boxes
        )
        if kept is not None and kept[0] == key and kept[1].isSame(base) and kept[2] == where:
            outside = kept[3]
        else:
            outside = _outside(base, boxes)
            _KEPT["outside"] = (key, base, where, outside)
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
        solid = solid.removeSplitter()
        if len(solid.Solids) != 1:
            return None
        return solid  # (presspull_core.check_result checks it is valid; refused, the boolean)
    except Exception:
        return None
