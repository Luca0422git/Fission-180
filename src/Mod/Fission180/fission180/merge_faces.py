# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faces (and edges) of one surface merged after a boolean, never anything else. No Qt.

FreeCAD's removeSplitter (Refine) merges the faces a boolean left split on one plane, one
cylinder, one surface. Now and then its result is broken and it does not say so: on the Tesla
Turbine's housing built clean, with the inlet's round added (fission180/fillet_runout.py), it
made a new edge 0.000035 mm long with no proper curve; OpenCASCADE's check of booleans then
found edges off their faces, and the next boolean with the part found no overlap at all.
OpenCASCADE's UnifySameDomain merged the same faces cleanly.

refined(shape) is removeSplitter's result when its merge is one (_kept), else UnifySameDomain's
under the same check, else the shape as it was (split faces, but the right solid). Where
removeSplitter was right (nearly always) nothing changes. A merge is one when it has the same
number of solids and shells, no more faces than before, makes no new edge shorter than
MICRO (a sliver like the one above) and no seam that lies off its wall (_bad_seam: such faces
stay apart), and keeps every crease (an edge between two faces on different surfaces: a merge
only takes away edges between faces on one surface), each found
by its middle point among the merged edges (a merge can join a crease with the next piece of
the same line into one edge), their boxes first. Only the edges whose middle is gone from the
merged shape are looked at, and each face's surface key is made once: about 13 ms a merge on
a plate with 100 rounded holes (206 faces), on top of removeSplitter's own 9 ms.

removeSplitter is only ever run on a copy (splitter()): it changes the edges its input shares
with its result, and the part it was asked about is often still in use.

Round walls with curves in them (a thread on a rod, a hole across it): _given() says how removeSplitter is made to get
them right, and _off_wall() looks at what it made.

`order` picks the mergers and their order ("splitter", "unify"): fillet_runout asks for
UnifySameDomain first.
"""

from . import shape_read

ON = 1e-5  # mm: a crease's middle lies on a merged edge within this (or the edge's tolerance)
DIGITS = 6  # a crease kept as it was has the same middle to this many decimals
OFF = 1e-4  # mm: a merged edge up to so far off its wall gets the tolerance it needs (_on_wall); further off it is wrong
PLACES = (0.3, 0.7)  # where an edge is held against its curve on a wall (_looks)
MICRO = 1e-3  # mm: a merge that makes a new edge shorter than this is not kept
_COUNTS = {"first": 0, "second": 0, "unmerged": 0}  # which merge refined() kept (tests read it)


def _log(text):
    try:
        import FreeCAD as App

        App.Console.PrintLog("[Fission 180] %s\n" % text)
    except Exception:
        pass


def _degenerated(edge):
    try:
        return bool(edge.Degenerated)
    except Exception:
        return False


def _middle(edge):
    first, last = shape_read.of("FirstParameter", "Edge")(edge), shape_read.of("LastParameter", "Edge")(edge)
    return shape_read.of("valueAt", "Edge")(edge, (first + last) / 2.0)


def _point_key(point):
    return (round(point.x, DIGITS), round(point.y, DIGITS), round(point.z, DIGITS))


def _faces_by_edge(shape):
    """{edge hash: [(edge, [faces it bounds])]}: faces found once for every edge."""
    table = {}
    for face in shape.Faces:
        for edge in face.Edges:
            bucket = table.setdefault(edge.hashCode(), [])
            for known, faces in bucket:
                if known.isSame(edge):
                    if not any(f.isSame(face) for f in faces):
                        faces.append(face)
                    break
            else:
                bucket.append((edge, [face]))
    return table


def _one_surface(a, b, keys=None):
    """True when faces `a` and `b` lie on one surface. `keys`: a cache of surface keys."""
    from . import fillet_robust

    try:
        key_a, key_b = _key_of(a, keys), _key_of(b, keys)
        if key_a is None or key_b is None:
            return False
        if key_a[0] != key_b[0]:
            return False
        if key_a == key_b and len(key_a) > 1:
            return True
        # (keys apart: the points of one on the other tell. Not the keys' numbers alone: on
        # the lofted sheet metal goldens that called merges wrong that removeSplitter had
        # right, 46 faces for 38)
        return fillet_robust._same_surface(a, b) and fillet_robust._same_surface(b, a)
    except Exception:
        return False


def _creases_among(shape, edges):
    """The creases among `edges` (of `shape`): their faces found in one pass over the part's
    faces, the surfaces compared only for those."""
    if not edges:
        return []
    wanted = {}
    for edge in edges:
        wanted.setdefault(edge.hashCode(), []).append([edge, []])
    edges_of, code = shape_read.of("Edges"), shape_read.of("hashCode")
    for face in shape.Faces:
        for edge in edges_of(face):
            for entry in wanted.get(code(edge), ()):
                if entry[0].isSame(edge) and not any(f.isSame(face) for f in entry[1]):
                    entry[1].append(face)
    found = []
    keys = {}  # face hash -> [(face, its surface key)]: each face's key made once
    for bucket in wanted.values():
        for edge, faces in bucket:
            if len(faces) == 2 and not _one_surface(faces[0], faces[1], keys):
                found.append(edge)
    return found


def _key_of(face, keys):
    from . import fillet_robust

    if keys is None:
        return fillet_robust._surface_key(face)
    bucket = keys.setdefault(face.hashCode(), [])
    for known, key in bucket:
        if known.isSame(face):
            return key
    key = fillet_robust._surface_key(face)
    bucket.append((face, key))
    return key


def _is_crease(shape, edge):
    """True when `edge` of `shape` lies between two faces on different surfaces."""
    import Part

    try:
        faces = []
        for face in shape.ancestorsOfType(edge, Part.Face):
            if not any(face.isSame(f) for f in faces):
                faces.append(face)
    except Exception:
        return True  # (not told: kept as one, so that the merge must keep it)
    return len(faces) == 2 and not _one_surface(faces[0], faces[1])


def creases(shape):
    """The edges of `shape` between two faces on different surfaces (what a merge must keep)."""
    found = []
    for bucket in _faces_by_edge(shape).values():
        for edge, faces in bucket:
            if len(faces) != 2:
                continue  # (a seam, a free edge)
            try:
                if edge.Degenerated:
                    continue
            except Exception:
                pass
            if not _one_surface(faces[0], faces[1]):
                found.append(edge)
    return found


def _box(edge, grow):
    box = edge.BoundBox
    return (
        box.XMin - grow,
        box.YMin - grow,
        box.ZMin - grow,
        box.XMax + grow,
        box.YMax + grow,
        box.ZMax + grow,
    )


def _inside(point, box):
    return (
        box[0] <= point.x <= box[3] and box[1] <= point.y <= box[4] and box[2] <= point.z <= box[5]
    )


def _kept(before, after, why=None):
    """True when `after` (a merge of `before`) took away nothing but edges between two faces
    on one surface."""
    import Part

    try:
        if after is None or after.isNull():
            return False
        if len(after.Solids) != len(before.Solids) or len(after.Shells) != len(before.Shells):
            return False
        if len(after.Faces) > len(before.Faces):
            return False
        old = {}
        for edge in before.Edges:
            try:
                old.setdefault(_point_key(_middle(edge)), []).append(edge)
            except Exception:
                continue
        edges = after.Edges
        middles = {}
        seen = {}
        for edge in edges:
            try:
                key = _point_key(_middle(edge))
            except Exception:
                key = None  # (an edge without a proper curve: never one the merge kept)
            if key not in old:
                try:
                    length = edge.Length
                except Exception:
                    length = 0.0 if _degenerated(edge) else -1.0
                # (a sphere's pole is degenerated and of no length; removeSplitter's sliver on
                # the Tesla housing was marked degenerated too, 0.000035 mm long)
                pole = _degenerated(edge) and 0.0 <= length < 1e-9
                if length < MICRO and not pole:
                    return False  # (a new sliver of an edge)
                if key is not None and _bad_seam(edge, before, edges, seen):
                    if why is not None:
                        why.append("seam")
                    return False
            if key is not None:
                middles.setdefault(key, []).append(edge)
        # only an edge whose middle is not a middle of the merged edges can be a crease that
        # went (or one joined with the next piece of its line): their faces are looked up,
        # not every edge's (that made a Press Pull on 100 rounded holes 0.25 s slower)
        gone = [
            edge
            for key, group in old.items()
            if key not in middles
            for edge in group
            if not _degenerated(edge)
        ]
        needed = _creases_among(before, gone)
        boxes = None
        for crease in needed:
            point = _middle(crease)
            if boxes is None:
                boxes = []
                for edge in edges:
                    try:
                        boxes.append((edge, _box(edge, max(ON, edge.Tolerance))))
                    except Exception:
                        continue
            reach = max(ON, crease.Tolerance)
            vertex = Part.Vertex(point)
            if not any(
                _inside(point, box) and edge.distToShape(vertex)[0] <= max(reach, edge.Tolerance)
                for edge, box in boxes
            ):
                return False
        return True
    except Exception:
        return False


def _bad_seam(edge, before, edges, seen):
    """True when `edge`, new in a merge of `before`, is a B-spline made of two straight seams of
    a round wall that ends slanted (a rod made longer, its end tilted): removeSplitter's comes
    out off the wall there, and OpenCASCADE's check of booleans fails on it. The faces
    then stay apart: UnifySameDomain made a straight line of the seams on some such parts and
    never came back on others (an endless loop in IntUnifyFaces, 2026-12-21). Between two
    circles removeSplitter's seam is right."""
    if type(edge.Curve).__name__ != "BSplineCurve":
        return False
    if not seen:  # read once for the whole merge
        seen["slanted"] = [
            v.Point for e in edges
            if not _degenerated(e)
            and type(e.Curve).__name__ not in ("Line", "Circle", "BSplineCurve")
            for v in e.Vertexes
        ]
    if not seen["slanted"]:
        return False
    if "splines" not in seen:
        seen["splines"] = [
            e.BoundBox for e in before.Edges
            if not _degenerated(e) and type(e.Curve).__name__ == "BSplineCurve"
        ]
    box = edge.BoundBox
    box.enlarge(1e-3)
    if any(box.isInside(b) for b in seen["splines"]):
        return False  # (a curve that was there)
    return any((v.Point - p).Length < 1e-6 for v in edge.Vertexes for p in seen["slanted"])


def splitter(shape):
    """FreeCAD's removeSplitter of a copy of `shape`: removeSplitter changes the edges its
    input shares with its result (on the Tesla housing's round the part itself failed
    OpenCASCADE's check of booleans afterwards, and UnifySameDomain could no longer merge it
    cleanly). A copy of the topology only, its curves and surfaces shared (copy(False)): a
    full copy (new curves and surfaces) made the merge of the overhang round on Luca's prism
    fail OpenCASCADE's check, where the merge of the part itself and of this copy pass.
    Callers that only count what it would merge use this too."""
    given = _given(shape)[0]
    merged = given.removeSplitter()
    return _unify(given) if _filled(given, merged) else merged


def _filled(given, merged):
    """True when removeSplitter filled a closed hollow of `given`: it turns every shell so that its volume is positive, the
    hollow's too, when faces of the hollow's own wall were merged. (A solid by itself; in the compound a cut gives, the
    hollow stays. Core patch 86 is the cure; found 2026-12-30.)"""
    if given.countElement("Shell") <= given.countElement("Solid"):
        return False  # (no solid has a second shell)
    volume = given.Volume
    return abs(merged.Volume - volume) > 1e-6 * abs(volume)


def _wall_key(surface):
    """A key that two walls on one surface share, for the two kinds of round wall that removeSplitter merges; None for
    any other surface."""
    kind = type(surface).__name__
    if kind == "Cylinder":
        axis, center = surface.Axis, surface.Center
        along = [round(x, 5) for x in axis]
        if next((x for x in along if x), 1.0) < 0:
            along = [-x for x in along]  # (one axis, whichever way it points)
        foot = center - axis * center.dot(axis)
        return (kind, round(surface.Radius, 5), *(x + 0.0 for x in along), *(round(x, 5) + 0.0 for x in foot))
    if kind == "BSplineSurface":
        u, v = surface.NbUPoles, surface.NbVPoles
        ends = (surface.getPole(1, 1), surface.getPole(u, v))
        return (kind, u, v, *(round(x, 4) + 0.0 for point in ends for x in point))
    return None


def _walls_in_pieces(shape, keys=None):
    """{key: [(a wall of `shape`, its edges that are neither lines nor circles round it)]} of the walls that lie in two
    pieces or more on one surface and have such edges: those removeSplitter makes anew, a thread's or a cross hole's
    edges in them. With `keys`: of the walls with these keys, in however many pieces."""
    by_key = {}
    surface_of, curve_of, edges_of = shape_read.of("Surface", "Face"), shape_read.of("Curve", "Edge"), shape_read.of("Edges")
    for face in shape.Faces:
        try:
            key = _wall_key(surface_of(face))
        except Exception:
            continue
        if key is not None and (keys is None or key in keys):
            by_key.setdefault(key, []).append(face)
    found = {}
    for key, faces in by_key.items():
        if keys is None and len(faces) < 2:
            continue
        own = ("Line", "Circle") if key[0] == "Cylinder" else ("Line",)
        walls = []
        for face in faces:
            edges = [e for e in edges_of(face) if not _degenerated(e) and type(curve_of(e)).__name__ not in own]
            if edges:
                walls.append((face, edges))
        if walls:
            found[key] = walls
    return found


def _given(shape):
    """(the copy of `shape` for removeSplitter, its walls in pieces with curves in them).

    A thread on a rod, or a hole across it that meets the seam: the wall's edges run over its seam line, and
    removeSplitter then wrote curves on the wall into these edges that do not fit it, also where it could not make one
    wall of the pieces and gave back the faces it was given (2026-12-30: a rod with a thread on it came out smaller than
    the bare rod; a pocket a fifth off that counted as valid). Where the wall lies in a place of its own, removeSplitter
    takes a copy of the surface and works the curves out. FreeCAD's parts always were in such a place, one that moves
    nothing, until our core patch 29 took these away. So a part with such walls is given one: the result is to the last
    bit that of core patch 81, the cure in the program itself. (Not every part: the place stays on each face the merge
    leaves alone, and each look at a face goes through it.)

    The copy has curves of its own: removeSplitter moves an edge's curve on a round wall a whole turn along where it must
    fit the next one, and the steps before this one stand on the same curves. (The round of a boss turned the Shell before
    it inside out in places, a fifth of its volume gone, and nothing said so until the next look at that step: random
    parts, 2026-12-31.) That costs a twentieth more than a copy that shares them."""
    import FreeCAD as App

    given = shape.copy(True)
    walls = _walls_in_pieces(given)
    if walls:
        given.transformShape(App.Matrix())  # (a place that moves nothing; patch 29 does not see this one)
    return given, walls


def _looks(curve, first, last):
    """The places at which an edge is held against `curve`, its curve on a wall: PLACES in each piece of that spline,
    for between its knots it is furthest off. (The Tesla housing's was off along a 50th of its length only.)"""
    knots = [first, last]
    try:
        knots += [k for k in curve.getKnots() if first < k < last]
    except Exception:
        pass  # (a line, an ellipse)
    knots.sort()
    return [a + (b - a) * p for a, b in zip(knots, knots[1:]) for p in PLACES]


def _off_wall(walls):
    """[(edge, how far in mm)] of the edges of `walls` (_walls_in_pieces) that lie off their own curve on the wall by more
    than their tolerance: the next boolean may not find the part then (the round of the Tesla housing: 0.000077 mm, the
    edge's tolerance 0.000041)."""
    found = []
    for face, edges in (wall for one in walls.values() for wall in one):
        value = face.Surface.value
        for edge in edges:
            try:
                curve, first, last = face.curveOnSurface(edge)[:3]
                there, start, end = edge.Curve, edge.FirstParameter, edge.LastParameter
                on_edge, on_wall, share, far = there.value, curve.value, (end - start) / (last - first), 0.0
                for place in _looks(curve, first, last):
                    at = on_wall(place)
                    far = max(far, value(at.x, at.y).distanceToPoint(on_edge(start + (place - first) * share)))
                if far > edge.Tolerance * 1.0001 + 1e-9:
                    found.append((edge, far))
            except Exception:
                continue  # (not told)
    return found


def _on_wall(shape, merged, walls):
    """`merged` (removeSplitter's, of a copy of `shape` with these walls in pieces) has its edges on its walls, or gets the
    tolerance they need. False: one is too far off.

    removeSplitter gives an edge it makes of several the smallest tolerance there is, 1e-7 mm, whatever the pieces had. In
    the bends of a mitred sheet metal corner the new edges lie up to 2e-6 mm off: OpenCASCADE's check of booleans failed
    on each such part, though nothing is wrong but that number (2026-12-30). On a drafted slot it is 2.3e-5 mm: with no more
    than 1e-5 allowed the walls stayed in pieces, and the draft built on them was refused."""
    off = _off_wall(_walls_in_pieces(merged, walls)) if walls else ()
    if not off or _off_wall(_walls_in_pieces(shape, walls)):
        return True  # (nothing, or it was so before)
    if max(far for _edge, far in off) > OFF:
        return False
    for edge, far in off:
        edge.limitTolerance(2 * far)  # (at least that; between the places looked at it may be a little further)
    return True


_LAST = {"untouched": None}  # what refined() gave back last, when nothing in it was merged


def untouched(shape):
    """True when `shape` is what the last refined() gave back and it holds the very solids it was given (a copy's):
    a caller that had checked those need not check it again."""
    return shape is not None and _LAST["untouched"] is shape


def _all_partners(before, after):
    return len(before) == len(after) and all(map(shape_read.of("isPartner"), before, after))


def _merged_nothing(before, after):
    """removeSplitter had nothing to merge: it gives back the very shells it was given. Half of all merges are that."""
    return len(before.Solids) == len(after.Solids) and _all_partners(before.Shells, after.Shells)


def cones_apart(shape):
    """Do two pieces of one cone in `shape` count the turn round it from different places? None: no cone is in pieces.
    OpenCASCADE's UnifySameDomain never came back from such pieces (2026-12-30, fixtures/least_cones.brep)."""
    import FreeCAD as App

    from . import fillet_robust

    surface_of = shape_read.of("Surface", "Face")
    starts, found = {}, None
    for face in shape.Faces:
        try:
            surface = surface_of(face)
        except Exception:
            continue
        if type(surface).__name__ == "Cone":
            start = surface.Rotation.multVec(App.Vector(1, 0, 0))
            first = starts.setdefault(fillet_robust._surface_key(face), start)
            if first is not start:
                if first.getAngle(start) > 1e-6:
                    return True
                found = False
    return found


def comes_back(shape, function, work):
    """work(), UnifySameDomain on `shape`; where it may never come back, the program beside this one tries it first.
    tries_outside.Fatal: it does not. `function`: [module, name] of what does the same there, given [shape]."""
    if not cones_apart(shape):
        return work()
    from . import kernel_offset, tries_outside

    return tries_outside.vetted("%s %s" % (function[1], kernel_offset.named(shape, 0)), function + [[shape], []], work)


def _unify(shape):
    return comes_back(shape, ["fission180.merge_faces", "unify_made"], lambda: unify_made([shape]))


def own_copy(shape):
    """A copy of `shape` for UnifySameDomain, with curves of its own: it too moves the curves of the part it is given (a
    sound Shell came out a quarter too large, and invalid, where the merge itself was refused: random parts, 2026-12-31).
    It joins the pieces of a free-form wall only when they lie on the very same surface, and copy(True) gives each piece
    one of its own (the turns of a thread stayed 49 faces, not 18): a part with such pieces goes through text and back,
    which keeps what they share."""
    import Part

    seen, surface_of = set(), shape_read.of("Surface", "Face")
    for face in shape.Faces:
        try:
            surface = surface_of(face)
        except Exception:
            continue
        kind = type(surface).__name__
        if kind in _BY_NUMBERS:
            continue
        key = _wall_key(surface) or kind
        if key in seen:
            copied = Part.Shape()
            copied.importBrepFromString(shape.exportBrepToString())
            return copied
        seen.add(key)
    return shape.copy(True)


# the surfaces UnifySameDomain compares by their numbers; any other must be the same one
_BY_NUMBERS = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")


def unify_made(shapes):
    """UnifySameDomain of own_copy."""
    import Part

    merge = Part.ShapeUpgrade.UnifySameDomain(own_copy(shapes[0]), True, True, False)
    merge.build()
    return merge.shape()


def refined(shape, order=("splitter", "unify"), what=""):
    """`shape` with the faces a boolean left split on one surface merged, by the first of
    `order` ("splitter": FreeCAD's removeSplitter; "unify": OpenCASCADE's UnifySameDomain)
    whose merge keeps every crease (_kept); else `shape` as it was. Never raises."""
    if shape is None:
        return shape
    try:
        if shape.isNull() or not shape.Faces:
            return shape
    except Exception:
        return shape
    why = []
    _LAST["untouched"] = None
    for how in order:
        if why and how == "unify":
            break  # (_bad_seam: UnifySameDomain can hang on such a part)
        try:
            given, walls = _given(shape) if how == "splitter" else (shape, ())  # (a copy: splitter() says why)
            merged = given.removeSplitter() if how == "splitter" else _unify(shape)
            if how == "splitter" and _filled(given, merged):
                continue
            same = how == "splitter" and bool(merged.Shells) and _merged_nothing(given, merged)
            if not _on_wall(shape, merged, walls):
                break  # (nor there: it gave a broken solid of two bends, and never came back from pieces of a drafted
                # boss, on one cone but each with its own start of the turn, 2026-12-30)
            if how != order[0] and not merged.isValid() and shape.isValid():
                continue  # (UnifySameDomain on two mitred bends: a broken solid, a cubic millimetre more)
        except Exception:
            continue
        if same or _kept(shape, merged, why):
            if same and merged.Solids and _all_partners(given.Solids, merged.Solids):
                _LAST["untouched"] = merged
            _COUNTS["first" if how == order[0] else "second"] += 1
            if how != order[0]:
                _log("refine%s: %s merged faces wrongly, %s used" % (_what(what), order[0], how))
            return merged
    _COUNTS["unmerged"] += 1
    _log("refine%s: no merge kept every edge between two surfaces; left as it was" % _what(what))
    return shape


def _what(what):
    return " (%s)" % what if what else ""
