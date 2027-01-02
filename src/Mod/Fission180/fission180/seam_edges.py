# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which edges of a solid are no edges in Fusion: seams (known issue "Seam lines").

OpenCASCADE closes a round face along a line: a cylinder's, a cone's or a revolved body's
side face meets itself along a straight "seam", a sphere along a half circle. FreeCAD draws
that seam like any edge, and it could be hovered, picked and, while sketching, projected
(Auto project edges on reference). The same goes for the line where two faces of ONE
surface meet: the Saturn V's thruster, a circle split in two by the rocket's rim and
extruded with a taper, is two half cones that FreeCAD's Refine cannot merge (it merges
planes and cylinders only), and steps after a Split Face are built without Refine
(split_face.keep_splits), so two faces of one plane or cylinder can lie side by side there.

Fusion has none of these: a round face is one face with no line on it, and faces of one
surface are merged into one. What Fusion does draw stays: a tangent edge between two
different surfaces (a fillet's boundary, a cylinder running into a cone) and the lines a
Split Face drew (they divide a face on purpose: the Saturn V's black band).

hidden(shape) is the set of edge numbers ("EdgeN": N) Fusion would not draw:
  * a seam: an edge of one face only, which that face uses twice (is_seam());
  * a smooth join: an edge between two faces that lie on one surface (each one's points on
    the other's surface) and turn the same way at the edge, unless a Split Face drew it.

Users: seam_view.py takes them out of the 3D view (not drawn, so they cannot be hovered or
picked: a click there is a click on the face), display_ui's hidden-edge styles leave them
out, and the sketch's Auto project edges on reference and Project / Include 3D Geometry
take the face instead (sketch_reference, sketch_project_across).

No FreeCAD import at module level (collapse() and polylines() are unit tested without it).
"""

TOL = 1e-6  # mm: a point this near a surface lies on it (OpenCASCADE's confusion is 1e-7)
ANGLE = 1e-6  # 1 - cos of the angle two normals may differ by at a smooth join
SAMPLES = (0.2, 0.5, 0.8)  # where in each face's parameter range its points are read
MANY_EDGES = 20000  # a solid with more edges keeps its joins (seams are still found)
SPLIT_LINES_TOL = 1e-6  # mm: a join this near a line a Split Face drew is that line

_CACHE = {}  # (document, object) -> (the shape, split key, hidden set)
_LAST = []  # [(a shape, its hidden set)]: the last ones worked out without split lines (a body
# has the very shape of its last step: both are asked for after a change)
LAST = 4


# -- the 3D view's line set (plain lists: unit tested) --------------------------------------------
def polylines(coord_index):
    """The polylines of a Coin line set's coordIndex: one list of point numbers per line
    (each ends at a -1; a last one without it counts too)."""
    out, current = [], []
    for value in coord_index:
        if value < 0:
            out.append(current)
            current = []
        else:
            current.append(value)
    if current:
        out.append(current)
    return out


def shrunk(line):
    """True for a line shrunk by collapse(): its points all in one spot (no length)."""
    return len(line) < 2 or all(p == line[0] for p in line)


def collapse(coord_index, hidden):
    """coordIndex with the lines numbered in `hidden` (0-based: line k is EdgeN, N = k + 1)
    shrunk to no length: twice their first point. Such a line draws nothing and every
    other line keeps its number (FreeCAD names a picked line "EdgeN" from Coin's count of
    the lines before it). Not one point: Coin does not count a line of one point, and every
    edge after it was named one too low (the Saturn V's top face clicked in the Extrude
    dialog came back as the seam of an earlier stage). A line of no length is picked only
    right on its point: the seam's end, where it meets a round edge. None when nothing
    changes (also for lines already shrunk)."""
    if not hidden:
        return None
    ends = _line_ends(coord_index)
    out, taken = [], 0
    for k in sorted(k for k in hidden if 0 <= k < len(ends)):  # (few of many: the rest is taken over as it is)
        start = ends[k - 1] + 1 if k else 0
        line = coord_index[start : ends[k]]
        if line and not shrunk(line):
            out += coord_index[taken:start]
            out += [line[0], line[0], -1]
            taken = ends[k] + 1
    if not taken:
        return None
    out += coord_index[taken:]
    if out[-1] >= 0:
        out.append(-1)
    return out


def _line_ends(coord_index):
    """The place of the -1 behind each line (of a last one without it: where it would be)."""
    ends, at, find = [], 0, coord_index.index
    try:
        while True:
            at = find(-1, at)
            ends.append(at)
            at += 1
    except ValueError:
        pass
    if at < len(coord_index):
        ends.append(len(coord_index))
    return ends


def count_lines(coord_index):
    return len(_line_ends(coord_index))


# -- reading the solid ----------------------------------------------------------------------------
def _surface(face):
    try:
        return face.Surface
    except Exception:  # (lessons.md: never read .Surface bare on faces not picked by hand)
        return None


def _type(surface):
    try:
        return surface.TypeId
    except Exception:
        return ""


def _middle(edge):
    try:
        return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    except Exception:
        return None


def _normal(face, point, way=None, t=0.0):
    """The face's outward normal (its orientation counted) at a point on it, or None. way, t: the
    point's place on an edge of the face (_way)."""
    try:
        u, v = way(t) if way else face.Surface.parameter(point)
        n = face.normalAt(u, v)
        if n.Length < 1e-12:
            return None
        return n.normalize()
    except Exception:
        return None


def _way(face, edge):
    """t -> the (u, v) of the edge's point on the face: the line OpenCASCADE keeps for it there. (Looking
    for the point on a free-form surface took ten times as long: half of a hollow form's time.) None: none."""
    try:
        line = face.curveOnSurface(edge)[0]
    except Exception:
        return None

    def way(t):
        place = line.value(t)
        return place.x, place.y

    return way


def _off(surface, point):
    """How far `point` lies from `surface` (its whole surface, not only the face)."""
    u, v = surface.parameter(point)
    return (surface.value(u, v) - point).Length


def _points(face):
    """A few points of the face's surface, spread over the face's parameter range."""
    try:
        u0, u1, v0, v1 = face.ParameterRange
    except Exception:
        return []
    out = []
    for a in SAMPLES:
        for b in SAMPLES:
            try:
                out.append(face.valueAt(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b))
            except Exception:
                return []
    return out


def _same_plane(sa, sb, tol):
    try:
        if abs(abs(sa.Axis.dot(sb.Axis)) - 1.0) > 1e-9:
            return False
        return abs((sb.Position - sa.Position).dot(sa.Axis)) <= tol
    except Exception:
        return False


def one_surface(fa, fb, edge, tol=TOL, sa=None, sb=None):
    """True when faces fa and fb (neighbours along `edge`) lie on one surface and go on into
    each other there: Fusion shows them as one face, with no line between. sa, sb: their
    surfaces when read already (reading a big face's surface takes a while)."""
    sa = _surface(fa) if sa is None else sa
    sb = _surface(fb) if sb is None else sb
    if sa is None or sb is None:
        return False
    kind = _type(sa)
    if not kind or kind != _type(sb):
        return False  # (a fillet's boundary, a cylinder into a cone: a line Fusion draws)
    if kind == "Part::GeomPlane" and not _same_plane(sa, sb, tol):
        return False  # (most edges of a part: two planes at an angle)
    middle = _middle(edge)
    if middle is None:
        return False
    if kind in FREE_FORM:
        half = (edge.FirstParameter + edge.LastParameter) / 2.0
        na, nb = _normal(fa, middle, _way(fa, edge), half), _normal(fb, middle, _way(fb, edge), half)
    else:
        na, nb = _normal(fa, middle), _normal(fb, middle)
    if na is None or nb is None or na.dot(nb) < 1.0 - ANGLE:
        return False  # a crease (or a fold back): a real edge
    if kind == "Part::GeomPlane":
        return True
    try:
        same = True
        for p in _points(fb) or [None]:
            if p is None or _off(sa, p) > tol:
                same = False
                break
        if same:
            for p in _points(fa) or [None]:
                if p is None or _off(sb, p) > tol:
                    same = False
                    break
    except Exception:
        same = False
    if same:
        return True
    if kind in FREE_FORM:
        return smooth_join(fa, fb, edge)
    return False


# Free-form surfaces: two faces of one loft or sweep are two patches (a centerline loft of
# two circles is two half tubes); their surfaces end at the join, so neither lies on the
# other's. They count as one face when they meet without a crease AND bend the same way on
# both sides all along the edge (curvature continuous): a round between two faces (a
# fillet's boundary, which Fusion draws) changes the bending at its edge.
FREE_FORM = (
    "Part::GeomBSplineSurface",
    "Part::GeomBezierSurface",
    "Part::GeomSurfaceOfRevolution",
    "Part::GeomSurfaceOfExtrusion",
    "Part::GeomOffsetSurface",
)
JOIN_SAMPLES = (0.1, 0.3, 0.5, 0.7, 0.9)  # where along the edge both sides are compared


def _bending(face, point, way, t):
    """(normal, sorted principal curvatures) of the face at a point on it, or None. way, t: see _normal."""
    u, v = way(t) if way else face.Surface.parameter(point)
    n = face.normalAt(u, v)
    if n.Length < 1e-12:
        return None
    k = sorted(float(c) for c in face.curvatureAt(u, v))
    return n.normalize(), k


def smooth_join(fa, fb, edge):
    """True when fa and fb go on into each other along all of `edge` with the same normal
    and the same bending (principal curvatures) on both sides."""
    try:
        t0, t1 = edge.FirstParameter, edge.LastParameter
        here, there = _way(fa, edge), _way(fb, edge)
        for a in JOIN_SAMPLES:
            t = t0 + (t1 - t0) * a
            p = edge.valueAt(t)
            one, two = _bending(fa, p, here, t), _bending(fb, p, there, t)
            if one is None or two is None or one[0].dot(two[0]) < 1.0 - ANGLE:
                return False
            for k1, k2 in zip(one[1], two[1]):
                if abs(k1 - k2) > max(1e-4, 0.02 * max(abs(k1), abs(k2))):
                    return False
        return True
    except Exception:
        return False


def _r(value, places=4):
    return round(float(value), places) + 0.0  # (+ 0.0: no "-0.0" apart from "0.0")


def _unit(v):
    """(x, y, z) of v's direction, turned so that its first clear component is positive
    (v and -v give the same), or None."""
    n = v.Length
    if n <= 0:
        return None
    c = [v.x / n, v.y / n, v.z / n]
    for value in c:
        if abs(value) > 1e-6:
            if value < 0:
                c = [-x for x in c]
            break
    return tuple(c)


def _key(values, places):
    return tuple(_r(x, places) for x in values)


def _point(v):
    return _key((v.x, v.y, v.z), 3)


def group_key(surface):
    """A coarse key: faces on one surface have the same key (two faces with different keys
    are on different surfaces; a value right on a rounding step can part two faces of one
    surface: their join is then drawn, as before). Exactness comes after (one_surface)."""
    kind = _type(surface)
    try:
        if kind == "Part::GeomPlane":
            axis = _unit(surface.Axis)
            p = surface.Position
            return (kind, _key(axis, 5), _r(axis[0] * p.x + axis[1] * p.y + axis[2] * p.z, 3))
        if kind == "Part::GeomCylinder":
            axis = _unit(surface.Axis)
            c = surface.Center
            along = axis[0] * c.x + axis[1] * c.y + axis[2] * c.z
            foot = (c.x - axis[0] * along, c.y - axis[1] * along, c.z - axis[2] * along)
            return (kind, _key(axis, 5), _r(surface.Radius), _key(foot, 3))
        if kind == "Part::GeomCone":
            return (kind, _key(_unit(surface.Axis), 5), _point(surface.Apex))
        if kind == "Part::GeomSphere":
            return (kind, _point(surface.Center), _r(surface.Radius))
        if kind == "Part::GeomToroid":
            return (
                kind,
                _key(_unit(surface.Axis), 5),
                _point(surface.Center),
                _r(surface.MajorRadius),
                _r(surface.MinorRadius),
            )
    except Exception:
        return (kind,)
    return (kind,)  # (B-splines, revolutions...: looked at pair by pair)


def _edge_numbers(shape):
    """{edge hash: [(N, edge)]} for the edges of shape.Edges ("EdgeN")."""
    numbers = {}
    for n, edge in enumerate(shape.Edges, start=1):
        numbers.setdefault(edge.hashCode(), []).append((n, edge))
    return numbers


def _number(numbers, edge):
    for n, known in numbers.get(edge.hashCode(), ()):
        if known.isSame(edge):
            return n
    return None


class _Numbers:
    """The edges' numbers, read when the first one is asked for: a part of flat faces only has
    no seam to number, and reading its edges was a third of the work (0.17 s of 5,000)."""

    def __init__(self, shape):
        self.shape = shape
        self.known = None

    def of(self, edge):
        if self.known is None:
            self.known = _edge_numbers(self.shape)
        return _number(self.known, edge)


def is_seam(edge, face):
    """True when `face` meets itself along `edge`: it has the edge twice. OpenCASCADE's own
    answer (edge.isSeam) only says that the edge was a seam of the face's surface once: a
    cylinder cut in half along its seam keeps that edge, a real one now with the cut's flat
    face behind it, and isSeam still says True (2026-12-21). Never raises."""
    try:
        if not edge.isSeam(face):
            return False
    except Exception:
        return False
    try:
        for wire in face.Wires:
            edges = wire.Edges
            if not any(edge.isSame(e) for e in edges):
                continue
            in_order = wire.OrderedEdges  # (a seam comes twice, there and back)
            if len({e.hashCode() for e in in_order}) < len({e.hashCode() for e in edges}):
                return True  # (the wire was not walked to its end: OpenCASCADE's answer stands)
            return sum(1 for e in in_order if e.isSame(edge)) > 1
    except Exception:
        pass
    return True


def _degenerate(edge):
    try:
        return bool(edge.Degenerated)
    except Exception:
        return False


class Lines:
    """Lines a Split Face drew (kept: Fusion shows them). `exact`: edges where they are;
    `anywhere`: (kind, length) of lines a pattern or mirror repeated somewhere else."""

    def __init__(self, exact=(), anywhere=()):
        self.exact = list(exact)
        self.anywhere = list(anywhere)
        self._compound = None

    def __bool__(self):
        return bool(self.exact or self.anywhere)

    def keeps(self, edge):
        if self.exact:
            import Part

            if self._compound is None:
                self._compound = Part.makeCompound(self.exact)
            middle = _middle(edge)
            try:
                if middle is not None:
                    if self._compound.distToShape(Part.Vertex(middle))[0] <= SPLIT_LINES_TOL:
                        return True
            except Exception:
                return True  # (cannot tell: drawn, as before)
        if self.anywhere:
            mine = _signature(edge)
            for kind, length in self.anywhere:
                if mine[0] == kind and abs(mine[1] - length) <= SPLIT_LINES_TOL * max(1.0, length):
                    return True
        return False


def _signature(edge):
    from . import edge_kind

    try:
        length = float(edge.Length)
    except Exception:
        length = -1.0
    return edge_kind.kind(edge), length


def _goes_on(a, b, edge, sa, sb):
    """one_surface, kept for the two faces while they stay as they are (face_facts): a step on a finished form
    leaves most of its patches alone, and asking all their edges again took 0.3 s."""
    from . import face_facts

    other = face_facts.print_of(b)
    middle = _middle(edge)
    if other is None or middle is None or _type(sa) not in FREE_FORM:
        return one_surface(a, b, edge, sa=sa, sb=sb)
    at = tuple(round(x, 6) for x in middle)
    return face_facts.kept(a, ("goes on", other, at), lambda: one_surface(a, b, edge, sa=sa, sb=sb))  # no-tr


def hidden(shape, keep=None, many=MANY_EDGES):
    """The numbers N of the edges ("EdgeN") of `shape` Fusion draws no line for: seams and
    smooth joins of faces on one surface, except the lines in `keep` (a Lines: what Split
    Faces drew). Never raises (an empty set when the shape cannot be read).

    Quick on big parts (a plate with 900 holes: 2,700 edges): each face's surface is read
    once; a seam is looked for on round faces only, a join only between faces that may lie
    on one surface (group_key), the rest of the edges is never looked at."""
    found = set()
    try:
        if shape is None or shape.isNull():
            return found
        faces = shape.Faces
        if not faces:
            return found
        joins = shape.countElement("Edge") <= many
    except Exception:
        return found
    numbers = _Numbers(shape)
    surfaces = [_surface(face) for face in faces]
    groups = {}
    for i, (face, surface) in enumerate(zip(faces, surfaces)):
        if surface is None:
            continue
        kind = _type(surface)
        if kind != "Part::GeomPlane":
            try:
                for edge in face.Edges:
                    if not _degenerate(edge) and is_seam(edge, face):
                        n = numbers.of(edge)
                        if n is not None:
                            found.add(n)
            except Exception:
                pass
        if joins:
            groups.setdefault(group_key(surface), []).append(i)
    for members in groups.values():
        if len(members) < 2:
            continue
        shared = {}  # edge hash -> [(face index, edge)]
        for i in members:
            try:
                for edge in faces[i].Edges:
                    shared.setdefault(edge.hashCode(), []).append((i, edge))
            except Exception:
                continue
        for pairs in shared.values():
            if len(pairs) != 2 or pairs[0][0] == pairs[1][0]:
                continue
            (i, edge), (j, other) = pairs
            try:
                if not edge.isSame(other) or _degenerate(edge):
                    continue
                n = numbers.of(edge)
                if n is None or n in found:
                    continue
                if not _goes_on(faces[i], faces[j], edge, surfaces[i], surfaces[j]):
                    continue
                if keep and keep.keeps(edge):
                    continue
                found.add(n)
            except Exception:
                continue
    return found


# -- the lines Split Faces drew -----------------------------------------------------------------
def split_lines(obj, shape=None):
    """Lines (in the space of `shape`, obj.Shape by default) that Split Face steps of obj's
    body drew and that must stay drawn. An empty Lines for anything not in a body with a
    Split Face."""
    try:
        from . import bodies, split_face

        body = bodies.body_of(obj)
        if body is None:
            return Lines()
        exact, anywhere = [], []
        here = (obj.Shape if shape is None else shape).Placement
        for step in body.Group:
            if getattr(step, "Suppressed", False):
                continue
            if split_face.is_split_face(step):
                made = _made(step)
                move = here.multiply(step.Shape.Placement.inverse())
                for line in made:
                    line = line.copy()
                    if not move.isIdentity():
                        line.transformShape(move.toMatrix())
                    exact.append(line)
            elif getattr(step, split_face.SPLITS, False):
                from . import pattern

                for original in pattern.split_originals(step):
                    anywhere += [_signature(line) for line in _made(original)]
        return Lines(exact, anywhere)
    except Exception:
        return Lines()


_MADE = {}  # (document, Split Face) -> (its shape's hash, the lines it drew)


def _made(step):
    from . import shape_id, split_face

    key = (step.Document.Name, step.Name)
    try:
        stamp = (shape_id.of(step.Shape), shape_id.of(step.BaseFeature.Shape))
    except Exception:
        stamp = None
    kept = _MADE.get(key)
    if kept is not None and stamp is not None and kept[0] == stamp:
        return kept[1]
    try:
        lines = split_face.made_edges(step)
    except Exception:
        lines = []
    _MADE[key] = (stamp, lines)
    return lines


def _split_stamp(obj):
    """What the split lines of obj's body depend on (cheap: names, shapes' hashes)."""
    try:
        from . import bodies, shape_id, split_face

        body = bodies.body_of(obj)
        if body is None:
            return ()
        out = []
        for step in body.Group:
            if split_face.is_split_face(step) or getattr(step, split_face.SPLITS, False):
                out.append(
                    (step.Name, bool(getattr(step, "Suppressed", False)), shape_id.of(step.Shape))
                )
        return tuple(out)
    except Exception:
        return ()


def hidden_of(obj, shape=None, lines=None):
    """hidden() for a document object's shape (a body, a step, a solid), Split Face lines kept,
    remembered while the shape and its body's Split Faces stay the same."""
    try:
        shape = obj.Shape if shape is None else shape
        key = (obj.Document.Name, obj.Name)
    except Exception:
        return set()
    splits = _split_stamp(obj)
    forms = _form_stamp(obj)
    kept = _CACHE.get(key)
    if kept is not None and kept[1] == splits + forms and _same(kept[0], shape):
        return kept[2]
    keep = split_lines(obj, shape) if splits else None
    found = hidden(shape, keep) if splits else _plain(shape, lines)
    if forms:
        found = found | _form_joins(obj, shape, keep)
    _CACHE[key] = (shape, splits + forms, found)
    return found


def _form_stamp(obj):
    try:
        from . import form_lines

        return form_lines.stamp(obj)
    except Exception:
        return ()


def _form_joins(obj, shape, keep=None):
    """The smooth inner lines of a finished form (form_lines), but for those a Split Face drew."""
    try:
        from . import form_lines

        found = form_lines.hidden(obj, shape)
        if keep and found:
            found = {n for n in found if not keep.keeps(shape.getElement("Edge%d" % n))}
        return found
    except Exception:
        return set()


_TWINS = {}  # what a part measures and how its edges are drawn -> its hidden lines
TWINS = 400


def _twin(shape, lines):
    """A key two parts share only when they are the same part twice (an assembly's screws are
    a few shapes hundreds of times, each read from the file as a shape of its own): the same
    faces, edges and corners, drawn with the very same lines, their edges as long together to
    nine digits. None: not told."""
    if lines is None:
        return None
    return (
        shape.countElement("Face"),
        shape.countElement("Edge"),
        shape.countElement("Vertex"),
        tuple(lines),
        "%.9g" % shape.Length,
    )


def _plain(shape, lines=None):
    """hidden(shape), taken from the last shapes looked at when it is one of them, or from a
    twin's."""
    twin = _twin(shape, lines)
    if twin is not None and twin in _TWINS:
        return _TWINS[twin]
    found = _alone(shape)
    if twin is not None:
        if len(_TWINS) >= TWINS:
            _TWINS.clear()
        _TWINS[twin] = found
    return found


def _alone(shape):
    for known_shape, found in _LAST:
        if _same(known_shape, shape):
            return found
    found = hidden(shape)
    _LAST.insert(0, (shape, found))
    del _LAST[LAST:]
    return found


def _same(kept, shape):
    """The very same shape in the same place. (The kept one is alive, so no other shape can
    have its address; its hash alone could come back, and counting its edges to be sure took
    10 ms each time on a part of 5,000 edges.)"""
    try:
        return bool(kept.isSame(shape))
    except Exception:
        return False


def known(obj, shape=None):
    """True when hidden_of(obj, shape) is remembered already (it answers at once)."""
    try:
        shape = obj.Shape if shape is None else shape
        kept = _CACHE.get((obj.Document.Name, obj.Name))
        return kept is not None and _same(kept[0], shape) and (
            kept[1] == _split_stamp(obj) + _form_stamp(obj)
        )
    except Exception:
        return False


def is_hidden(obj, sub):
    """True when `sub` ("EdgeN") of `obj` is an edge Fusion has no line for (a seam, a
    smooth join): nothing to pick or project there (the face is). Never raises."""
    if not sub or not str(sub).startswith("Edge"):
        return False
    try:
        number = int(str(sub)[4:])
    except ValueError:
        return False
    if known(obj) or _form_stamp(obj):
        return number in hidden_of(obj)
    return _edge_hidden(obj, number)  # (one edge: no need to look at the whole part)


def _edge_hidden(obj, number):
    """is_hidden for one edge, read from that edge and its faces only."""
    try:
        import Part

        shape = obj.Shape
        edge = shape.getElement("Edge%d" % number)
        if _degenerate(edge):
            return False
        faces = []
        for face in shape.ancestorsOfType(edge, Part.Face):
            if not any(face.isSame(f) for f in faces):
                faces.append(face)
        if len(faces) == 1:
            return is_seam(edge, faces[0])
        if len(faces) != 2 or not one_surface(faces[0], faces[1], edge):
            return False
        lines = split_lines(obj, shape) if _split_stamp(obj) else None
        return not (lines and lines.keeps(edge))
    except Exception:
        return False


def face_of(obj, sub):
    """("FaceN") of a face along hidden edge `sub` of `obj` (a click there is a click on that
    face), or None."""
    try:
        import Part

        shape = obj.Shape
        edge = shape.getElement(sub)
        faces = shape.ancestorsOfType(edge, Part.Face)
        if not faces:
            return None
        for i, candidate in enumerate(shape.Faces, start=1):
            if candidate.isSame(faces[0]):
                return "Face%d" % i
    except Exception:
        return None
    return None


def outline(obj, face_sub):
    """["EdgeN", ...] of the outline of the face Fusion shows at `face_sub` of `obj`: the
    face with the faces it meets along hidden joins (one surface, such as the Saturn V's two
    half cones), their seams and joins left out. None when the face meets no other face along
    a hidden line: it is one face as it is (FreeCAD projects it whole, without its seam)."""
    try:
        shape = obj.Shape
        hidden = hidden_of(obj, shape)
        if not hidden:
            return None
        faces = shape.Faces
        numbers = _edge_numbers(shape)
        index = int(str(face_sub)[4:]) - 1
        edges_of = []
        for face in faces:
            found = []
            for edge in face.Edges:
                n = _number(numbers, edge)
                if n is not None and n not in found:
                    found.append(n)
            edges_of.append(found)
        group, todo = {index}, [index]
        while todo:
            i = todo.pop()
            for n in edges_of[i]:
                if n not in hidden:
                    continue
                for j, others in enumerate(edges_of):
                    if j not in group and n in others:
                        group.add(j)
                        todo.append(j)
        if len(group) < 2:
            return None
        names = []
        for i in sorted(group):
            for n in edges_of[i]:
                if n not in hidden and "Edge%d" % n not in names:
                    names.append("Edge%d" % n)
        return names
    except Exception:
        return None


def forget_object(doc_name, name):
    """An object was deleted: its shape is not kept alive for it."""
    for store in (_CACHE, _MADE):
        store.pop((doc_name, name), None)
    _forget_forms(doc_name, name)
    del _LAST[:]


def _forget_forms(doc_name, name=None):
    from . import form_lines

    form_lines.forget(doc_name, name)


def forget(doc_name):
    del _LAST[:]
    _forget_forms(doc_name)
    for store in (_CACHE, _MADE):
        for key in [k for k in store if k[0] == doc_name]:
            store.pop(key, None)
