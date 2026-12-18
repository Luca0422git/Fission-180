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
MICRO (a sliver like the one above), and keeps every crease (an edge between two faces on
different surfaces: a merge only takes away edges between faces on one surface), each found
by its middle point among the merged edges (a merge can join a crease with the next piece of
the same line into one edge), their boxes first, so that it stays quick on big parts.

removeSplitter is only ever run on a copy (splitter()): it changes the edges its input shares
with its result, and the part it was asked about is often still in use.

`order` picks the mergers and their order ("splitter", "unify"): fillet_runout asks for
UnifySameDomain first.
"""

ON = 1e-5  # mm: a crease's middle lies on a merged edge within this (or the edge's tolerance)
DIGITS = 6  # a crease kept as it was has the same middle to this many decimals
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
    first, last = edge.FirstParameter, edge.LastParameter
    return edge.valueAt((first + last) / 2.0)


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


def _one_surface(a, b):
    """True when faces `a` and `b` lie on one surface."""
    from . import fillet_robust

    try:
        key_a, key_b = fillet_robust._surface_key(a), fillet_robust._surface_key(b)
        if key_a is None or key_b is None:
            return False
        if key_a == key_b and len(key_a) > 1:
            return True
        if key_a[0] != key_b[0]:
            return False
        # (numbers a hair apart past the key's rounding, or a surface the key does not say)
        return fillet_robust._same_surface(a, b) and fillet_robust._same_surface(b, a)
    except Exception:
        return False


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


def _kept(before, after):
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
        old = set()
        for edge in before.Edges:
            try:
                old.add(_point_key(_middle(edge)))
            except Exception:
                continue
        edges = after.Edges
        middles = {}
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
            if key is not None:
                middles.setdefault(key, []).append(edge)
        needed = creases(before)
        boxes = None
        for crease in needed:
            point = _middle(crease)
            if _point_key(point) in middles:
                continue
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


def splitter(shape):
    """FreeCAD's removeSplitter of a copy of `shape`: removeSplitter changes the edges its
    input shares with its result (on the Tesla housing's round the part itself failed
    OpenCASCADE's check of booleans afterwards, and UnifySameDomain could no longer merge it
    cleanly). A copy of the topology only, its curves and surfaces shared (copy(False)): a
    full copy (new curves and surfaces) made the merge of the overhang round on Luca's prism
    fail OpenCASCADE's check, where the merge of the part itself and of this copy pass.
    Callers that only count what it would merge use this too."""
    return shape.copy(False).removeSplitter()


def _unify(shape):
    import Part

    merge = Part.ShapeUpgrade.UnifySameDomain(shape, True, True, False)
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
    for how in order:
        try:
            merged = splitter(shape) if how == "splitter" else _unify(shape)
        except Exception:
            continue
        if _kept(shape, merged):
            _COUNTS["first" if how == order[0] else "second"] += 1
            if how != order[0]:
                _log("refine%s: %s merged faces wrongly, %s used" % (_what(what), order[0], how))
            return merged
    _COUNTS["unmerged"] += 1
    _log("refine%s: no merge kept every edge between two surfaces; left as it was" % _what(what))
    return shape


def _what(what):
    return " (%s)" % what if what else ""
