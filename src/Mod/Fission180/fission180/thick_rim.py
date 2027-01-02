# SPDX-License-Identifier: LGPL-2.1-or-later
"""The solid between faces that hang together and their sharp offset (Thicken).

FreeCAD's makeOffsetShape(fill=True) makes the walls round it with a loft, and that looks for the edges that belong
together by their direction from the middle as soon as it counts fewer in one rim than in the other, as when some of the
faces are reversed and some not. Three sides of a plain box thickened 2 mm inwards never came back, or were refused, by
the order they were picked in (2026-12-30). Here each edge of the rim is joined to the one OpenCASCADE says it became:
where that loft has an answer the faces are the same ones in the same order.

Two more faults of it are not made here:
- Where two faces do not meet the rim squarely (the top and a side of a hexagon) their moved rims end beside each other.
  OpenCASCADE puts one corner half way between and widens its tolerance over the gap, up to several mm, and calls the
  solid valid. Here both ends stay where they are, and the small triangle between the two walls is closed.
- Where a rim turns back beside a neighbour (a side with a slot in it) two walls lie in one plane, one over the other.
  The part they have in common is taken out of both."""

from . import kernel_offset, tries_outside

APART = 1e-5  # mm: ends farther than this from each other are two corners
LOOSE = 1e-3  # mm: a corner with a tolerance over this was put between two ends
ALONG = 1.0 - 1e-6


class Unlike(Exception):
    """Not a rim that can be made here."""


class Gone(ValueError):
    """An edge of the rim is not there any more after the offset: no way makes a solid of it."""


def between(piece, depth, own=True):
    """The solid between `piece` (two or more faces that hang together) and its offset by `depth`. `own`: made here, and
    by FreeCAD's way where that is not possible. Else the other way round, for a step of a design from before: the
    steps after it know its faces by the names FreeCAD gave them. Fatal: neither, and OpenCASCADE never ends on it."""
    first, then = (solid, by_freecad) if own else (by_freecad, solid)
    try:
        return first(piece, depth)
    except (Gone, tries_outside.Later):
        raise
    except Exception as exc:
        try:
            return then(piece, depth)
        except (tries_outside.Fatal, Gone):
            raise
        except Exception:
            raise exc


def by_freecad(piece, depth):
    """makeOffsetShape with the walls; tried in the program beside this one first where it might not come back."""

    def work():
        return kernel_offset.offset(piece, depth, 1e-6, False, False, 0, 2, True)

    if not risky(piece):
        return work()
    question = ["fission180.thick_rim", "freecad_made", [piece], [depth]]
    key = "thicken " + kernel_offset.named(piece, depth)
    return tries_outside.vetted(key, question, work, kernel_offset.SOON_S[0])


def freecad_made(shapes, depth):
    """Makes it in the program beside this one, only to see that OpenCASCADE comes back from it."""
    try:
        kernel_offset.offset(shapes[0], depth, 1e-6, False, False, 0, 2, True)
    except Exception:
        pass


def risky(piece):
    """Might OpenCASCADE's loft look for the edges of the rims by their direction (BRepFill_CompatibleWires: they count
    unlike, or no rim has a sharp corner)?"""
    import Part

    for wire in Part.ShapeFix.FreeBounds(piece, 1e-7, False, False).closedWires().Wires:
        edges = wire.OrderedEdges
        if len({piece.ancestorsOfType(edge, Part.Face)[0].Orientation for edge in edges}) > 1:
            return True
        ways = [(edge.tangentAt(edge.FirstParameter), edge.tangentAt(edge.LastParameter)) for edge in edges]
        if len(edges) > 1 and all(
            max(abs(a.dot(b)) for a in one for b in other) > ALONG for one, other in zip(ways, ways[1:] + ways[:1])
        ):
            return True
    return False


def solid(piece, depth):
    """The solid with its rim made here. Unlike: it cannot be."""
    import Part

    piece = Part.Shape(piece.copy())
    piece.ElementMap = {}  # (the names of what was made are then the places in piece.Edges)
    moved = kernel_offset.sharp(piece, depth)
    rings = _rings(piece, moved)
    if not rings:
        raise Gone("no closed bounds")  # no-tr
    faces, corners, folded = _exact(piece, moved, rings)
    parts = [piece] + [_wall(a, b) for ring in rings for a, b in ring] + corners + faces
    found = _sewn(_once(parts) if folded else parts)
    if not found.Solids or not found.isValid() or any(v.Tolerance > LOOSE for v in found.Vertexes):
        raise Unlike("the walls do not close")  # no-tr
    return found


def opened(piece, depth):
    """The sharp offset of `piece` alone, open at the rim, its corners where its edges end. Unlike, Gone: it cannot be."""
    import Part

    piece = Part.Shape(piece.copy())
    piece.ElementMap = {}
    moved = kernel_offset.sharp(piece, depth)
    faces = _exact(piece, moved, _rings(piece, moved))[0]
    found = Part.makeCompound(faces).copy()
    if len(moved.Faces) > 1:
        found.sewShape()
    if len(found.Faces) != len(moved.Faces) or len(found.Shells) > 1 or not found.isValid() or loose(found, piece):
        raise Unlike("the moved faces do not hang together")  # no-tr
    return found


def loose(shape, before=None):
    """How far (mm) a corner of `shape` may be from where its edges end, or 0.0 where that is nothing: a corner between
    two ends has a tolerance over the gap. `before`: what it was made from may have had loose ones itself."""
    most = max((vertex.Tolerance for vertex in shape.Vertexes), default=0.0)
    had = max((vertex.Tolerance for vertex in before.Vertexes), default=0.0) if before is not None else 0.0
    return most if most > max(LOOSE, 1.5 * had) else 0.0


# -- which edge became which ------------------------------------------------------------------------------
def _rings(piece, moved):
    """[[[edge, the edge it became]]] of each closed rim of `piece`, in the order OpenCASCADE's loft takes them."""
    import Part

    became = {}
    for name, now in moved.ElementMap.items():
        if now.startswith("Edge"):
            became.setdefault(name.split(";")[0], []).append(int(now[4:]) - 1)
    places, edges = {}, moved.Edges
    for i, edge in enumerate(piece.Edges):
        places.setdefault(edge.hashCode(), []).append((i, edge))
    out = []
    for wire in Part.ShapeFix.FreeBounds(piece, 1e-7, False, False).closedWires().Wires:
        ring = []
        for edge in wire.Edges:
            place = next(i for i, own in places[edge.hashCode()] if own.isSame(edge))
            images = became.get("Edge%d" % (place + 1), ())
            if len(images) != 1:
                raise Gone("an edge of the rim is gone or parted there")  # no-tr
            ring.append([edge, edges[images[0]]])
        out.append(ring)
    return out


# -- corners where the moved edges do not end in one point ----------------------------------------------
def _exact(piece, moved, rings):
    """(the moved faces, the triangles between walls, do walls lie over each other): each moved edge ends where its
    curve does. The edges in `rings` become those of the faces."""
    corners = {}
    for ring in rings:
        for pair in ring:
            if len(pair[0].Vertexes) != 2:
                continue  # (all the way round: no corner)
            for vertex, point, there in _ends_of(*pair):
                corners.setdefault(vertex.hashCode(), []).append((vertex, pair, point, there))
    apart, folded = [], False
    for found in corners.values():
        if len(found) != 2 or not found[0][0].isSame(found[1][0]):
            raise Unlike("a corner of more than two edges")  # no-tr
        gap = (found[0][2] - found[1][2]).Length > APART
        if gap:
            apart.append(found)
        folded = folded or _over(found, gap)
    if not apart:
        return [moved], [], folded
    triangles, cuts, loose = [], {}, []
    for found in apart:
        triangles.append(_between(moved, found, cuts))
        loose.append(found[0][3])
    faces = []
    for face in moved.Faces:
        if any(vertex.isSame(v) for vertex in face.Vertexes for v in loose):
            face = _trimmed(face, cuts)
        faces.append(face)
    for ring in rings:
        for pair in ring:
            if any(vertex.isSame(v) for vertex in pair[1].Vertexes for v in loose):
                pair[1] = _fresh(pair[1])
    return faces, triangles, folded


def _tips(edge):
    return [edge.Curve.value(t) for t in (edge.FirstParameter, edge.LastParameter)]


def _ends_of(edge, other):
    """[(corner of `edge`, where the curve of the edge it became ends for it, the corner there)]."""
    here, there = _tips(edge), _tips(other)
    same = (here[0] - there[0]).Length + (here[1] - there[1]).Length
    if same > (here[0] - there[1]).Length + (here[1] - there[0]).Length:
        there.reverse()
    out = []
    for point, moved in zip(here, there):
        vertex = min(edge.Vertexes, key=lambda v: (v.Point - point).Length)
        out.append((vertex, moved, min(other.Vertexes, key=lambda v: (v.Point - moved).Length)))
    if out[0][0].isSame(out[1][0]) or out[0][2].isSame(out[1][2]):
        raise Unlike("an edge as short as its corner")  # no-tr
    return out


def _leaves(edge, point):
    """The direction in which `edge` leaves its end at `point`."""
    first, last = edge.FirstParameter, edge.LastParameter
    begins = (edge.Curve.value(first) - point).Length <= (edge.Curve.value(last) - point).Length
    direction = edge.tangentAt(first if begins else last)
    inner = edge.valueAt(first + 0.01 * (last - first) if begins else last - 0.01 * (last - first))
    return direction if direction.dot(inner - point) >= 0 else -direction


def _beside(direction, line):
    """What of `direction` goes away from the line, or None."""
    if line.Length <= APART:
        return None
    line = line.normalize()
    away = direction - line * direction.dot(line)
    return away.normalize() if away.Length > 1e-6 else None


def _over(found, gap):
    """Do the two walls that meet in this corner (or one and the triangle between them) lie on the same side of it?"""
    at = found[0][0].Point
    away = [_beside(_leaves(pair[0], at), point - at) for _v, pair, point, _t in found]
    if not gap:
        return None not in away and away[0].dot(away[1]) > ALONG
    for own, one, other in ((away[0], found[0], found[1]), (away[1], found[1], found[0])):
        between = _beside(other[2] - one[2], one[2] - at)
        if own is not None and between is not None and own.dot(between) > ALONG:
            return True
    return False


def _between(moved, found, cuts):
    """The triangle from a corner of the rim to the two ends there. The edge their faces share runs to the farther
    end; the face of the nearer one stops there: noted in `cuts`, [(edge, parameter, the nearer rim edge)]."""
    import Part

    (vertex, one, a, corner), (_v, other, b, _c) = found
    shared = [
        edge
        for edge in moved.ancestorsOfType(corner, Part.Edge)
        if not edge.isSame(one[1]) and not edge.isSame(other[1])
    ]
    if len(shared) != 1 or len(shared[0].Vertexes) != 2:
        raise Unlike("a corner of more than two faces")  # no-tr
    shared = shared[0]
    tips = _tips(shared)
    far = min((min((tip - a).Length, (tip - b).Length), i) for i, tip in enumerate(tips))[1]
    if (tips[far] - a).Length <= APART:
        near, short = b, other[1]
    elif (tips[far] - b).Length <= APART:
        near, short = a, one[1]
    else:
        raise Unlike("the shared edge ends elsewhere")  # no-tr
    first, last = shared.FirstParameter, shared.LastParameter
    t = shared.Curve.parameter(near)
    if shared.Curve.isPeriodic():
        t = first + (t - first) % shared.Curve.period()
    if (shared.Curve.value(t) - near).Length > APART or not first < t < last:
        raise Unlike("the nearer end is not on the shared edge")  # no-tr
    cuts.setdefault(shared.hashCode(), []).append((shared, t, far, short))
    rest = shared.Curve.toShape(*((first, t) if far == 0 else (t, last)))
    sides = [Part.makeLine(vertex.Point, tips[far]), rest, Part.makeLine(near, vertex.Point)]
    try:
        flat = Part.Face(Part.Wire(Part.__sortEdges__(sides)))
        if flat.isValid():
            return flat
    except Exception:
        pass
    return Part.makeLoft([Part.Vertex(vertex.Point), Part.Wire([rest])], False, True).Faces[0]  # (a bent edge)


def _fresh(edge):
    """The edge on its own curve, its corners where that ends."""
    return edge.Curve.toShape(edge.FirstParameter, edge.LastParameter)


def _trimmed(face, cuts):
    """The moved face with its corners where its edges end."""
    import Part

    wires = []
    for wire in face.Wires:
        edges = []
        for edge in wire.Edges:
            if edge.isSeam(face):
                raise Unlike("a face closed in itself")  # no-tr
            first, last = edge.FirstParameter, edge.LastParameter
            stops = [first, last]
            for shared, t, far, short in cuts.get(edge.hashCode(), ()):
                if not shared.isSame(edge):
                    continue
                if any(short.isSame(own) for own in face.Edges):
                    stops = [s for s in stops if s != (first, last)[far]]
                stops.append(t)
            stops.sort()
            edges += [edge.Curve.toShape(a, b) for a, b in zip(stops, stops[1:])]
        wires.append(Part.Wire(Part.__sortEdges__(edges)))
    wires.sort(key=lambda w: -w.BoundBox.DiagonalLength)
    made = Part.Face(face.Surface, wires if len(wires) > 1 else wires[0])
    made.validate()
    if not made.isValid() or abs(made.Length - sum(w.Length for w in wires)) > APART * len(made.Edges):
        raise Unlike("the moved face runs over itself")  # no-tr (validate() cuts such a loop off)
    return made


# -- the walls ----------------------------------------------------------------------------------------------
def _wall(one, other):
    """The face between two edges: flat where it can be, else as the loft makes it."""
    import Part

    if all(edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment") for edge in (one, other)):
        flat = _flat(_tips(one), _tips(other))
        if flat is not None:
            return flat
    try:
        return Part.makeLoft([Part.Wire([one]), Part.Wire([other])], False, True).Faces[0]
    except Exception:  # (a flat ring round a hole)
        (p, q), (r, s) = _way(one), _way(other)
        turned = (p - r).Length + (q - s).Length > (p - s).Length + (q - r).Length
        return Part.makeRuledSurface(one, other, 2 if turned else 1).Faces[0]


def _flat(here, there):
    """The flat face with these four corners, or None (the loft made it of a free-form surface when one of the edges
    is shorter: no sketch could be put on it)."""
    import Part

    (p, q), (r, s) = here, there
    if (q - p).dot(s - r) < 0:
        r, s = s, r
    normal = (q - p).cross(s - p)
    if normal.Length < 1e-9 or abs((r - p).dot(normal.normalize())) > 1e-7:
        return None
    try:
        found = Part.Face(Part.makePolygon([p, q, s, r, p]))
        return found if found.isValid() else None
    except Exception:
        return None


def _way(edge):
    """Two points of the edge, in its direction."""
    first, last = edge.FirstParameter, edge.LastParameter
    a, b = (edge.valueAt(first + k * (last - first)) for k in (0.1, 0.9))
    return (b, a) if edge.Orientation == "Reversed" else (a, b)


# -- put together -------------------------------------------------------------------------------------------
def _sewn(parts):
    """The parts sewn: a solid when they close, else as they are."""
    import Part

    found = Part.makeCompound(parts).copy()
    found.sewShape()
    if len(found.Shells) == 1 and found.Shells[0].isClosed():
        return Part.Solid(found.Shells[0])
    return found


def _once(parts):
    """The faces of `parts` without what two of them have in common, one facing up and one down there."""
    faces = [face for part in _sewn(parts).Shells for face in part.Faces]
    _whole, pieces = faces[0].generalFuse(faces[1:])
    kinds = {}
    for face, own in zip(faces, pieces):
        for piece in [f for shape in own for f in shape.Faces] or [face]:  # (none: it is as it was)
            alike = kinds.setdefault(piece.hashCode(), [])
            for kind in alike:
                if kind[0].isSame(piece):
                    kind.append(piece)
                    break
            else:
                alike.append([piece])
    keep = []
    for kind in (kind for alike in kinds.values() for kind in alike):
        normal = _normal(kind[0])
        if sum(1 if _normal(piece).dot(normal) > 0 else -1 for piece in kind):
            keep.append(kind[0])
    return keep


def _normal(face):
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
