# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks of a shape that several parts of a dialog ask for, done once per shape.

A preview asked `shape.isValid()` up to three times for the same result (is the step sound,
the status line, OK): 12-15 ms each on a filleted part. The answer is kept for the last few
shapes, keyed by the shape's identity (its hashCode and type); the shape itself is kept
with it so the key cannot be reused by another shape meanwhile.
"""

from itertools import chain

from .piecewise import in_pieces

_VALID = []  # [(key, shape, valid)], newest last
_KEEP = 8


def _key(shape):
    return (shape.hashCode(), shape.ShapeType)


def is_valid(shape):
    """shape.isValid(), remembered for the last few shapes."""
    try:
        key = _key(shape)
    except Exception:
        return shape.isValid()
    for k, kept, valid in _VALID:
        if k == key and kept.isSame(shape):
            return valid
    valid = shape.isValid()
    _VALID.append((key, shape, valid))
    del _VALID[:-_KEEP]
    return valid


BIG = 300  # faces: from here on a check takes long enough to look for a twin first


def is_valid_again(shape):
    """is_valid(shape) for a shape that a dialog's step built right after the dialog had built
    and checked the same thing itself: when it is the very same solid made a second time (see
    _twins), the first one's answer counts. The check of a plate of 1700 faces takes 5 s, and
    the Fillet dialog waited for it twice."""
    try:
        if shape.countElement("Face") >= BIG:
            for _k, kept, valid in reversed(_VALID):
                if valid and _twins(kept, shape):
                    _VALID.append((_key(shape), shape, True))  # (asked again by the status line)
                    del _VALID[:-_KEEP]
                    return True
    except Exception:
        pass
    return is_valid(shape)


def _twins(a, b):
    """The same solid built twice by the same steps: every corner, edge and face of one is, in
    order, exactly (to the last digit, tolerances too) that of the other."""
    for kind in ("Face", "Edge", "Vertex"):
        if a.countElement(kind) != b.countElement(kind):
            return False
    if a.ShapeType != b.ShapeType or a.Placement != b.Placement:
        return False
    for p, q in zip(a.Vertexes, b.Vertexes):
        if tuple(p.Point) != tuple(q.Point) or p.Tolerance != q.Tolerance:
            return False
    for p, q in zip(a.Edges, b.Edges):
        if (
            p.ParameterRange != q.ParameterRange
            or p.Tolerance != q.Tolerance
            or p.Orientation != q.Orientation
        ):
            return False
    for p, q in zip(a.Faces, b.Faces):
        if (
            p.Tolerance != q.Tolerance
            or p.Orientation != q.Orientation
            or p.ParameterRange != q.ParameterRange
            or p.countElement("Edge") != q.countElement("Edge")
        ):
            return False
    return True


_FACE_BOXES = {}  # {hashCode: (shape, [(face, its bounding box)])}, the oldest first
_KEEP_FACES = 250  # (a large assembly: the bodies an extrusion comes near)


def face_boxes(shape):
    """[(face, face.BoundBox)] of every face of `shape`, remembered for the last shapes
    (the extrude dialog asks on every preview whether the extrusion lies on a face of each
    body: listing a plate of 1700 faces with their boxes took 0.12 s each time). The list
    and its boxes are shared: callers only read them."""
    key = shape.hashCode()
    held = _FACE_BOXES.get(key)
    if held is not None and held[0].isSame(shape):
        return held[1]
    boxes = [(f, f.BoundBox) for f in shape.Faces]
    _FACE_BOXES.pop(key, None)
    while len(_FACE_BOXES) >= _KEEP_FACES:
        _FACE_BOXES.pop(next(iter(_FACE_BOXES)))
    _FACE_BOXES[key] = (shape, boxes)
    return boxes


_BOXES = {}  # {hashCode: (shape, its box)}, the oldest first
_KEEP_BOXES = 1000


def box(shape):
    """shape.BoundBox, remembered. Shared: callers only read it."""
    key = shape.hashCode()
    held = _BOXES.get(key)
    if held is not None and held[0].isSame(shape):
        return held[1]
    found = shape.BoundBox
    _BOXES.pop(key, None)
    while len(_BOXES) >= _KEEP_BOXES:
        _BOXES.pop(next(iter(_BOXES)))
    _BOXES[key] = (shape, found)
    return found


BULGE = 0.2  # of its size: more than a face can bulge out of the triangles it was drawn with, however roughly
_BARE = {}  # {hashCode: (shape, its box without triangles)}, the oldest first


def bare_box(shape):
    """The box of the shape itself, remembered. box() of a drawn one is the box of its triangles, and those lie
    inside a round face: a body cut 0.02 mm deep read as beside the cut."""
    key = shape.hashCode()
    held = _BARE.get(key)
    if held is not None and held[0].isSame(shape):
        return held[1]
    found = shape.copy(False).BoundBox
    _BARE.pop(key, None)
    while len(_BARE) >= _KEEP_BOXES:
        _BARE.pop(next(iter(_BARE)))
    _BARE[key] = (shape, found)
    return found


def changed_faces(before, after):
    """(the faces of `before` that `after` has not, those of `after` that `before` has not), without measuring any:
    what a step leaves alone is the very face of the step before, and mostly in its order. isPartner, not isSame:
    FreeCAD gives a shape another location object with each step. Each face of the one belongs to one of the other.

    In three rounds: every face is held against the few that come next in the step before, those not found against
    more, and only what is left then against all that is left. (Each new face used to be held against every old one:
    a second for thirty steps of a part.)"""
    from . import shape_read

    partner = shape_read.of("isPartner")
    old, new = before.Faces, after.Faces
    for ahead in (4, 64, len(old)):
        at, found, missed = 0, set(), []
        for face in new:
            near = range(at, min(at + ahead, len(old)))
            for i in chain(near, range(at)) if ahead >= len(old) else near:
                if i not in found and partner(face, old[i]):
                    found.add(i)
                    at = i + 1
                    break
            else:
                missed.append(face)
        old, new = [face for i, face in enumerate(old) if i not in found], missed
        if not old or not new:
            break
    return old, new


_VOLUMES = []  # [(key, shape, volume)], newest last
_KEEP_VOLUMES = 8


def volume(shape):
    """shape.Volume (exact where it has smooth faces), remembered for the last few shapes. The Hole dialog asks after every
    preview whether the hole misses the part: the part's volume and the result's, 28 ms each
    on a plate of 200 faces, 0.45 s on one of 3000, though the part does not change while the
    dialog is open; Hardware asked twice for each of its holes (sweep S06-02). Confirmed with
    isEqual (orientation too: a reversed solid's volume is negative)."""
    try:
        key = _key(shape)
    except Exception:
        return shape.Volume
    for k, kept, found in _VOLUMES:
        if k == key and kept.isEqual(shape):
            return found
    found = None
    try:  # (a finished form's many patches: exact, and only those that changed are summed)
        from . import mass_exact

        found = mass_exact.plain_numbers(shape, "Volume")
    except Exception:
        pass
    found = shape.Volume if found is None else found
    _VOLUMES.append((key, shape, found))
    del _VOLUMES[:-_KEEP_VOLUMES]
    return found


NEARLY = 1e-6  # of a volume: two nearer to one another than this are told apart by FreeCAD's own numbers


def grown(before, after):
    """How much more volume `after` has than `before`. Two copies of one solid whose faces were trimmed anew differ
    in volume() by some billionths, and "nothing was taken away" is a question of one: FreeCAD's own sums, which are
    the same for both to the last digit, answer that (2026-12-23: a Shell of a mouse with every face taken away came
    back as the whole mouse, and passed)."""
    was, now = volume(before), volume(after)
    if was != now and abs(now - was) <= NEARLY * abs(was):
        return after.Volume - before.Volume
    return now - was


_COMMONS = []  # [(prints of the faces of both, volume)], newest last
_KEEP_COMMONS = 16


@in_pieces
def common_volume(shape, tool):
    """shape.common(tool).Volume, remembered: which body a new shape goes into, whether it joins one and what it does
    there are asked one after another, each with a copy of the body of its own (a knob: 0.25 s each time). The copies are
    known by their faces (face_facts.print_of)."""
    key = None
    try:
        from . import face_facts

        if shape.countElement("Face") <= BIG:
            key = [], []
            for solid, prints in zip((shape, tool), key):
                for face in solid.Faces:
                    prints.append(face_facts.print_of(face))
                    yield  # (a millisecond each, the first time)
            key = None if None in key[0] or None in key[1] else key
    except Exception:
        key = None
    if key is not None:
        for known, found in _COMMONS:
            if known == key:
                return found
    found = shape.common(tool).Volume
    if key is not None:
        _COMMONS.append((key, found))
        del _COMMONS[:-_KEEP_COMMONS]
    return found
