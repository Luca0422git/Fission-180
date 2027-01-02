# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull next to fillets (outline 7.0, 9.1). Needs FreeCAD's Part module, no GUI.

Fusion keeps a fillet that runs along a moved face: pull the top of a part whose edges are
all rounded and the rounds are still there, with the same radius, at the new height. Moving
the face with the fillets in place cannot do that: a fillet is tangent to the face it rounds,
so once the face moves the fillet's surface no longer meets it, and the old code left a lip
of the old fillet and a step beside it (on a box with every edge rounded by 4 mm, the top
pulled 2 mm up gave 30 faces instead of 26).

What happens instead:
  1. the fillets (rolling-ball rounds: pieces of cylinders, rings and balls) touching the
     moved faces smoothly, and the rounds joined smoothly to those, are found;
  2. they are taken off, so that their neighbours meet in sharp edges again: OpenCASCADE's
     defeaturing, run on a small piece of the part around each group of rounds (on the
     whole part it took 0.18 s per round: 18 s for a plate with 100 rounded holes);
  3. the faces are moved on that sharp part (presspull_core's slabs and extension);
  4. every sharp edge that was a fillet is rounded again with its radius.
Steps 1 and 2 depend on the part and the faces only, not on the distance: they are kept for
the last part and faces, so a drag pays them once. If any step fails, None is returned and
Press Pull moves the faces as before.
"""

import math
from . import blend_beside, merge_faces, shape_id
from .i18n import tr

TOL = 1e-6
ANGLE = math.radians(2.0)  # two faces this close in direction meet smoothly
MAX_BLENDS = 400  # past this many rounds the part is not taken apart (slow; the old way)
_KEPT = {}  # "last": (key, base, the sharp part and what it needs) for the last part / faces


def _kind(face):
    return type(face.Surface).__name__


def _mid(edge):
    return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)


def _normal_at(face, point):
    u, v = face.Surface.parameter(point)
    return face.normalAt(u, v)


def smooth(a, b, edge):
    """True if faces a and b meet smoothly (tangent) along `edge`."""
    try:
        point = _mid(edge)
        return _normal_at(a, point).getAngle(_normal_at(b, point)) < ANGLE
    except Exception:
        return False


def is_blend(face, kind=None):
    """A rolling-ball round: part of a cylinder less than half way round (a whole half or more
    is a slot end or a boss, not a fillet), of a ring (a round along a curved edge), or of a
    ball less than a quarter of it (where three rounds meet at a corner)."""
    kind = kind or _kind(face)
    if kind == "Cylinder":
        u0, u1 = face.ParameterRange[:2]
        return (u1 - u0) < math.radians(179.0)
    if kind == "Toroid":
        v0, v1 = face.ParameterRange[2:]
        return (v1 - v0) < math.radians(179.0)
    if kind == "Sphere":
        return face.Area < math.pi * face.Surface.Radius**2
    return False


def radius(face):
    surf = face.Surface
    return surf.MinorRadius if type(surf).__name__ == "Toroid" else surf.Radius


class _Index:
    """The faces of a shape with what the search reads about them, each read once: kind,
    a point inside, bounding box; and the faces of each edge."""

    def __init__(self, shape):
        self.faces = shape.Faces
        self._kind = {}
        self._point = {}
        self._edges = {}
        self._boxes = None
        self._by_hash = None
        self._by_edge = None

    def kind(self, i):
        if i not in self._kind:
            self._kind[i] = _kind(self.faces[i])
        return self._kind[i]

    def point(self, i):
        if i not in self._point:
            from . import presspull_core as core

            self._point[i] = core._inner_point(self.faces[i])
        return self._point[i]

    def which(self, face):
        if self._by_hash is None:
            self._by_hash = {}
            for i, f in enumerate(self.faces):
                self._by_hash.setdefault(f.hashCode(), []).append(i)
        for i in self._by_hash.get(face.hashCode(), ()):
            if self.faces[i].isSame(face):
                return i
        for i, f in enumerate(self.faces):  # (a hash code read another time may differ)
            if f.isSame(face):
                return i
        return None

    def neighbours(self, i):
        """(index of a face sharing an edge with face i, that edge)."""
        self.edge_table()
        for edge in self.edges(i):
            for j in self._by_edge.get(edge.hashCode(), ()):
                if j != i and any(edge.isSame(e) for e in self.edges(j)):
                    yield j, edge

    def edge_table(self):
        """The faces of each edge, by the edge's hash code."""
        if self._by_edge is None:
            self._by_edge = {}
            for j in range(len(self.faces)):
                for e in self.edges(j):
                    self._by_edge.setdefault(e.hashCode(), []).append(j)
        return self._by_edge

    def edges(self, i):
        if i not in self._edges:
            self._edges[i] = self.faces[i].Edges
        return self._edges[i]

    def near(self, box):
        """Indices of the faces whose bounding box meets `box`."""
        if self._boxes is None:
            self._boxes = [f.BoundBox for f in self.faces]
        return [i for i, b in enumerate(self._boxes) if b.intersect(box)]


def blends_next_to(index, moved):
    """Indices of the rounds that run along the moved faces (smoothly), and of the rounds
    joined smoothly to those (a ball at a corner, the next round of a rounded box); never a
    moved face. None when there are too many."""
    found = []
    queue = list(moved)
    while queue:
        i = queue.pop()
        for j, edge in index.neighbours(i):
            if j in moved or j in found:
                continue
            if is_blend(index.faces[j], index.kind(j)) and smooth(
                index.faces[i], index.faces[j], edge
            ):
                found.append(j)
                if len(found) > MAX_BLENDS:
                    return None
                queue.append(j)
    return found


def _supports(index, blend, blends):
    """The faces a round rounds: its smooth neighbours that are not rounds themselves."""
    out = []
    for j, edge in index.neighbours(blend):
        if j in blends or j in out:
            continue
        if smooth(index.faces[blend], index.faces[j], edge):
            out.append(j)
    return out


def _on_surface(face, point, tol=1e-4):
    """True if `point` lies on `face`'s surface (not only inside its edges)."""
    try:
        u, v = face.Surface.parameter(point)
        return (face.Surface.value(u, v) - point).Length < tol
    except Exception:
        return False


def _facing(a, b, point):
    try:
        return _normal_at(a, point).getAngle(_normal_at(b, point)) < ANGLE
    except Exception:
        return False


def _find(index, face, point):
    """The face of the indexed shape that `face` (of the part before; `point` inside it)
    became: on the same surface over the same place (taking the rounds off made it larger)."""
    kind = _kind(face)
    box = face.BoundBox
    box.enlarge(1e-3)  # a flat face's box is flat: one at 0 thick did not meet its twin
    for i in index.near(box):
        candidate = index.faces[i]
        if index.kind(i) != kind:
            continue
        try:
            if candidate.isInside(point, 1e-4, True) and _facing(face, candidate, point):
                return candidate
        except Exception:
            continue
    return None


def _moved_place(face, point, distance, tol=1e-4):
    """True if `point` lies on `face`'s surface moved `distance` along its outward normal."""
    try:
        u, v = face.Surface.parameter(point)
        foot = face.Surface.value(u, v)
        normal = face.normalAt(u, v)
    except Exception:
        return False
    return (foot + normal * distance - point).Length < tol


def _became(index, candidates, face, is_moved, distance):
    """Of `candidates` (indices), those of the faces that `face` (of the sharp part) became:
    the same surface, or for a moved face its surface moved by `distance`."""
    out = []
    kind = None if is_moved else _kind(face)
    for i in candidates:
        point = index.point(i)
        if is_moved:
            if _moved_place(face, point, distance):
                out.append(i)
        elif index.kind(i) == kind and _on_surface(face, point):
            if _facing(index.faces[i], face, point):
                out.append(i)
    return out


def _edges_to_round(shape, records, moved, distance):
    """The edges of `shape` to round for these rounds: between the faces each round's two
    supports became (a moved support: its surface moved by `distance`), near the round.
    Edges are read once per face and found by their hash codes (a plate's top face has an
    edge for each of its 100 holes: reading them for every round cost 0.6 s)."""
    index = _Index(shape)
    index.edge_table()
    taken = {}  # hashCode -> edges taken
    out = []
    reach = abs(distance) * 3.0
    for rad, a, b, blend_box in records:
        box = blend_box.__class__(blend_box)
        box.enlarge(reach + rad * 3.0 + 1e-3)
        near = index.near(box)
        faces_a = _became(index, near, a, any(a.isSame(m) for m in moved), distance)
        faces_b = set(_became(index, near, b, any(b.isSame(m) for m in moved), distance))
        edges = []
        for ia in faces_a:
            for edge in index.edges(ia):
                if not edge.BoundBox.intersect(box):
                    continue
                key = edge.hashCode()
                ib = None
                for j in index._by_edge.get(key, ()):
                    if j in faces_b and j != ia and any(edge.isSame(e) for e in index.edges(j)):
                        ib = j
                        break
                if ib is None:
                    continue
                if any(edge.isSame(e) for e in taken.get(key, ())):
                    continue
                if smooth(index.faces[ia], index.faces[ib], edge):
                    continue  # already smooth: nothing to round
                edges.append(edge)
                taken.setdefault(key, []).append(edge)
        if not edges:
            return None
        out.extend(edges)
    return out


def _take_off(base, index, blends):
    """`base` with the rounds `blends` (indices) taken off, their neighbours meeting in sharp
    edges. Defeaturing runs on the piece of the part in a box around each group of rounds and
    the difference is added to (or taken from) the part: a round costs as much as on a small
    part, whatever the size of the whole."""
    import FreeCAD as App
    import Part

    faces = [index.faces[i] for i in blends]
    if len(faces) <= 2:
        return base.defeaturing(faces)
    boxes = []
    for face in faces:
        bb = face.BoundBox
        # far enough for the neighbours to meet in their sharp edge (0.41 r past the round
        # for a right angle), near enough to keep the pieces of separate rounds apart
        margin = 2.0 * radius(face) + 0.5
        boxes.append(
            Part.makeBox(
                bb.XLength + 2 * margin,
                bb.YLength + 2 * margin,
                bb.ZLength + 2 * margin,
                App.Vector(bb.XMin - margin, bb.YMin - margin, bb.ZMin - margin),
            )
        )
    region = boxes[0].multiFuse(boxes[1:])
    pieces = base.common(region)
    hashes = {f.hashCode() for f in faces}
    centres = [f.CenterOfMass for f in faces]
    add, remove = [], []
    done = {}  # the shape of a piece -> [(piece, its rounds' centres, grown, shrunk)]
    for piece in pieces.Solids:
        box = piece.BoundBox
        inside = sorted(
            (_key(c - _corner(box)) for c in centres if box.isInside(c)), key=lambda k: k
        )
        if not inside:
            continue
        # A piece with the same shape as one done already (the 100 holes of a plate, each
        # with its round, are one shape): the rounds come off the same way, moved there
        # (0.03 s a piece: 3 s of the 8 s the plate took)
        same = None
        for ref, ref_inside, grown, shrunk in done.get(_shape_key(piece), ()):
            if ref_inside == inside and _congruent(ref, piece):
                same = (ref, grown, shrunk)
                break
        if same is not None:
            ref, grown, shrunk = same
            shift = _corner(box) - _corner(ref.BoundBox)
            for solid, out in ((grown, add), (shrunk, remove)):
                if solid is not None:
                    moved = solid.copy()
                    moved.translate(shift)
                    out.append(moved)
            continue
        mine = [f for f in piece.Faces if _is_one_of(f, faces, hashes)]
        if not mine:
            continue
        sharp = piece.defeaturing(mine)
        if sharp.isNull() or not sharp.isValid():
            return None
        grown = sharp.cut(piece)
        grown_volume = 0.0 if grown.isNull() else grown.Volume
        grown = grown if grown_volume > TOL else None
        shrunk = None
        # a piece with only outside corners rounded only grows: no second boolean for it
        if abs(sharp.Volume - piece.Volume - grown_volume) > 1e-7 * max(1.0, piece.Volume):
            shrunk = piece.cut(sharp)
            if shrunk.isNull() or shrunk.Volume <= TOL:
                shrunk = None
        if grown is not None:
            add.append(grown)
        if shrunk is not None:
            remove.append(shrunk)
        done.setdefault(_shape_key(piece), []).append((piece, inside, grown, shrunk))
    out = base
    if add:
        out = out.fuse(add[0].multiFuse(add[1:]) if len(add) > 1 else add[0])
    if remove:
        out = out.cut(remove[0].multiFuse(remove[1:]) if len(remove) > 1 else remove[0])
    return merge_faces.refined(out)


def _corner(box):
    import FreeCAD as App

    return App.Vector(box.XMin, box.YMin, box.ZMin)


def _key(vector, digits=6):
    return (round(vector.x, digits), round(vector.y, digits), round(vector.z, digits))


def _shape_key(piece):
    box = piece.BoundBox
    return (
        len(piece.Faces),
        len(piece.Vertexes),
        round(piece.Volume, 6),
        round(box.XLength, 6),
        round(box.YLength, 6),
        round(box.ZLength, 6),
    )


def _congruent(a, b):
    """True if piece b is piece a moved (no turn): the same corners, the same faces' kinds."""
    ca, cb = _corner(a.BoundBox), _corner(b.BoundBox)
    va = sorted(_key(v.Point - ca, 5) for v in a.Vertexes)
    vb = sorted(_key(v.Point - cb, 5) for v in b.Vertexes)
    if va != vb:
        return False
    ka = sorted((_kind(f), _key(f.CenterOfMass - ca, 5)) for f in a.Faces)
    kb = sorted((_kind(f), _key(f.CenterOfMass - cb, 5)) for f in b.Faces)
    return ka == kb


def _is_one_of(face, faces, hashes):
    """True if `face` (of a piece cut out of the part) is one of `faces`, or the part of one of
    them inside the piece: the same surface over the same place."""
    if face.hashCode() in hashes and any(face.isSame(f) for f in faces):
        return True
    kind = _kind(face)
    from . import presspull_core as core

    point = core._inner_point(face)
    for f in faces:
        if _kind(f) != kind or not f.BoundBox.isInside(point):
            continue
        if _on_surface(f, point, 1e-5) and _facing(face, f, point):
            try:
                if f.isInside(point, 1e-4, True):
                    return True
            except Exception:
                continue
    return False


def _prepare(base, faces):
    """What does not depend on the distance: (the sharp part, its moved faces, the rounds as
    [(radius, support a, support b, bounding box)]) or None (no round, or it cannot be done)."""
    index = _Index(base)
    moved = []
    for face in faces:
        i = index.which(face)
        if i is None:
            return None
        moved.append(i)
    blends = blends_next_to(index, moved)
    if not blends:
        return None
    pairs = []
    for i in blends:
        if index.kind(i) == "Sphere":
            continue  # a corner ball comes back with the rounds of its edges
        supports = _supports(index, i, blends)
        if len(supports) != 2:
            return None  # a round on a round, a round that ends in the air: left as it is
        pairs.append((radius(index.faces[i]), supports[0], supports[1], index.faces[i].BoundBox))
    try:
        sharp = _take_off(base, index, blends)
    except Exception:
        sharp = None
    if sharp is None or sharp.isNull() or not sharp.isValid():
        try:  # the pieces did not work out (rounds cut by a piece's box): the whole part
            sharp = base.defeaturing([index.faces[i] for i in blends])
        except Exception:
            return None
    if sharp is None or sharp.isNull() or not sharp.isValid():
        return None
    if len(sharp.Solids) != len(base.Solids):
        return None
    lines = _split_lines(index, moved)
    if lines:
        sharp = _split_again(sharp, lines)
        if sharp is None:
            return None
    sharp_index = _Index(sharp)
    found = {}

    def find(i):
        if i not in found:
            found[i] = _find(sharp_index, index.faces[i], index.point(i))
        return found[i]

    moved_sharp = []
    for i in moved:
        face = find(i)
        if face is None:
            return None
        if not any(face.isSame(m) for m in moved_sharp):
            moved_sharp.append(face)
    for i in lines:  # (the other half is still on its own: only the picked one moves)
        face = find(i)
        if face is None or any(face.isSame(m) for m in moved_sharp):
            return None
    records = []
    for rad, a, b, box in pairs:
        sa, sb = find(a), find(b)
        if sa is None or sb is None:
            return None
        records.append((rad, sa, sb, box))
    if not _comes_back(base, sharp, records):
        return None
    return sharp, moved_sharp, records


def _split_lines(index, moved):
    """{index of a face that stays: the edges between it and a moved face on the same surface}: the
    lines of a Split Face."""
    lines = {}
    for i in moved:
        for j, edge in index.neighbours(i):
            if j in moved or index.kind(j) != index.kind(i):
                continue
            point = index.point(j)
            if _on_surface(index.faces[i], point) and _facing(index.faces[i], index.faces[j], point):
                lines.setdefault(j, []).append(edge)
    return lines


def _split_again(sharp, lines):
    """`sharp` with its faces split along `lines` (_split_lines) again, carried on to the sharp
    corner: taking the rounds off joins the halves of a split face, and Press Pull on one of them
    pushed both in. None when the lines cannot be drawn."""
    import Part

    size = sharp.BoundBox.DiagonalLength
    drawn = []
    for edge in (e for edges in lines.values() for e in edges):
        if type(edge.Curve).__name__ != "Line":
            drawn.append(edge)
            continue
        along = edge.tangentAt(edge.FirstParameter) * size
        first, last = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        drawn.append(Part.makeLine(first - along, last + along))
    try:
        solids = [s for s in sharp.generalFuse(drawn)[1][0] if s.ShapeType == "Solid"]
    except Exception:
        return None
    if len(solids) != 1 or not solids[0].isValid():
        return None
    return solids[0]


def _comes_back(base, sharp, records):
    """True if the rounds made again on the sharp part, nothing moved, give the part back.
    Rounds made one after the other can meet in a corner in a way that all of them made at
    once do not: a side of such a box pushed 0.01 mm in took 9 to 34 mm3 off its corners."""
    # (merging faces changes no volume: only needed between two radii)
    several = len({round(record[0], 9) for record in records}) > 1
    shape = _rounded(sharp, records, [], 0.0, several)
    if shape is None:
        return False
    return abs(shape.Volume - base.Volume) < 1e-5 * max(1.0, abs(base.Volume))


def _prepared(base, faces):
    try:
        key = (shape_id.of(base), tuple(shape_id.of(f) for f in faces))
    except Exception:
        key = None
    kept = _KEPT.get("last")
    if key is not None and kept is not None and kept[0] == key and kept[1].isSame(base):
        return kept[2]
    made = _prepare(base, faces)
    if key is not None:
        _KEPT["last"] = (key, base, made)
    return made


def forget():
    _KEPT.clear()


def _rounded(shape, records, moved, distance, refine):
    """`shape` with the sharp edges of `records` rounded again, or None."""
    # one makeFillet per radius: a part whose rounds share one radius is rounded in one go
    groups = {}
    for record in records:
        groups.setdefault(round(record[0], 9), []).append(record)
    for key in sorted(groups):
        edges = _edges_to_round(shape, groups[key], moved, distance)
        if not edges:
            return None
        try:
            shape = blend_beside.round_edges(shape, edges, groups[key][0][0])
        except Exception:
            return None
        if shape.isNull():
            return None
        if refine:
            shape = merge_faces.refined(shape)
    return shape


def press_pull(base, faces, distance, move, refine=True):
    """`base` with `faces` moved by `distance`, the rounds along them made again; `move` is
    presspull_core's move on a part (shape, faces, distance) -> shape. None when there is no
    round next to the faces, or when taking them off or making them again fails."""
    made = _prepared(base, faces)
    if made is None:
        return None
    sharp, moved, records = made
    shape = move(sharp, moved, distance)
    shape = _rounded(shape, records, moved, distance, refine)
    if shape is None:
        return None
    if len(shape.Solids) != len(base.Solids):
        return None
    return shape  # (presspull_core.check_result checks it is valid)


def picked_rounds(base, faces):
    """(the index of `base`, the picked faces' indices) when every picked face is a round:
    Press Pull then changes their radius, as Fusion does on a fillet face (moving a round
    along its normal leaves it no longer tangent to the faces it rounds: a crease and a
    step). None otherwise."""
    if not all(is_blend(face) for face in faces):
        return None  # (the usual case, told without reading the whole part)
    index = _Index(base)
    picked = []
    for face in faces:
        i = index.which(face)
        if i is None or not is_blend(index.faces[i], index.kind(i)):
            return None
        picked.append(i)
    return index, picked


def new_radius(face, distance):
    """A round pulled out by `distance` (material added) gets smaller when it rounds an
    outside corner (the part is on the inside of its curve) and larger in an inside corner."""
    from . import presspull_core as core

    surf = face.Surface
    u, v = core._middle(face)
    point = face.valueAt(u, v)
    if _kind(face) == "Toroid":
        axis = surf.Axis
        to_point = point - surf.Center
        radial = to_point - axis * axis.dot(to_point)
        radial.normalize()
        out = point - (surf.Center + radial * surf.MajorRadius)  # from the tube's centre
    elif _kind(face) == "Cylinder":
        axis = surf.Axis
        to_point = point - surf.Center
        out = to_point - axis * axis.dot(to_point)
    else:
        out = point - surf.Center
    outside = face.normalAt(u, v).dot(out) > 0
    return radius(face) - distance if outside else radius(face) + distance


def change_radius(base, faces, distance, refine=True):
    """`base` with the picked rounds made again with their new radius, or None when they are
    not all rounds; PressPullError when the radius would be nothing or the kernel fails."""
    from . import presspull_core as core

    found = picked_rounds(base, faces)
    if found is None:
        return None
    index, picked = found
    rounds = [i for i in picked if index.kind(i) != "Sphere"]
    if not rounds:
        # only the balls where rounds meet at corners: moved alone they leave steps around
        # them (and took seconds to fail); they follow the rounds next to them
        raise core.PressPullError(
            tr("This face is where rounds meet at a corner. Pick the rounds next to it to "
            "change their radius.")
        )
    radii = {round(new_radius(index.faces[i], distance), 9) for i in rounds}
    if len(radii) != 1:
        return None  # rounds of different radii: no one new radius (moved as faces)
    rad = radii.pop()
    if rad <= 1e-3:
        raise core.PressPullError(
            tr("Pulling this round by {distance} mm would make its radius {radius} mm: it would disappear. "
            "Use a smaller distance.", distance="%g" % (distance,), radius="%g" % (rad,))
        )
    # the corner balls and rounds joined smoothly to the picked ones go and come back too
    blends = list(picked)
    queue = list(picked)
    while queue:
        i = queue.pop()
        for j, edge in index.neighbours(i):
            if j in blends or not is_blend(index.faces[j], index.kind(j)):
                continue
            if smooth(index.faces[i], index.faces[j], edge):
                blends.append(j)
                queue.append(j)
    records = []
    for i in blends:
        if index.kind(i) == "Sphere":
            continue
        supports = _supports(index, i, blends)
        if len(supports) != 2:
            return None
        r = rad if i in picked else radius(index.faces[i])
        records.append(
            (r, index.faces[supports[0]], index.faces[supports[1]], index.faces[i].BoundBox)
        )
    try:
        sharp = _take_off(base, index, blends)
    except Exception:
        sharp = None
    if sharp is None or sharp.isNull() or not sharp.isValid():
        try:
            sharp = base.defeaturing([index.faces[i] for i in blends])
        except Exception:
            return None
    if sharp.isNull() or not sharp.isValid() or len(sharp.Solids) != len(base.Solids):
        return None
    shape = sharp
    groups = {}
    for record in records:
        groups.setdefault(round(record[0], 9), []).append(record)
    for key in sorted(groups):
        edges = _edges_to_round(shape, groups[key], [], 0.0)
        if not edges:
            return None
        try:
            shape = blend_beside.round_edges(shape, edges, groups[key][0][0])
        except Exception:
            raise core.PressPullError(
                tr("A round of {radius} mm does not fit here. Use a smaller distance.", radius="%g" % groups[key][0][0])
            )
        if shape.isNull() or not shape.isValid():
            return None
        if refine:
            shape = merge_faces.refined(shape)
    if len(shape.Solids) != len(base.Solids):
        return None
    return shape
