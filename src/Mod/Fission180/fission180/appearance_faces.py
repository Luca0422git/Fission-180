# SPDX-License-Identifier: LGPL-2.1-or-later
"""The faces a look was given to, found again on every step of the body (no Qt; appearance.py
draws and stores the looks).

A look used to be tied to one point of its face: a hole drilled there, or the part made taller,
and the face went back to the body's look (bug hunt 2026-12-21; Fusion keeps it). Now an entry
also remembers the step it was given on ("step"), FreeCAD's name of the face in that step's
history ("name": it stays the same when the step's sizes change) and what the face was like
("was": refind.describe). It is found on that step first, then followed from step to step, on
to the end of the body and back to its start: the faces of the next step that lie on it (both
halves of a face cut in two), or the one it became when a step moved it (refind.find_again:
only when there is no doubt). A step where none of that finds it is asked for the point, as
before; so is an entry stored before this (no "step").
"""

import FreeCAD as App

from . import refind, shape_id

NEAR = 1e-5  # mm: a point is on a face
SAME_WAY = 0.999
GRID = (0.5, 0.2, 0.8, 0.35, 0.65)  # where on a face its points are taken (of its u and v)
POINTS = 6
REMEMBERED = 60  # a face with more like it than this is remembered by its name and point only

_PARTS = []  # [Part_] of the shapes looked at last, newest last
_PARTS_KEPT = 120


class _Faces:
    """One shape's faces with their boxes and points, worked out when asked for."""

    def __init__(self, shape):
        self.shape = shape
        self.faces = list(shape.Faces)
        self.hashes = [f.hashCode() for f in self.faces]
        self._boxes = {}
        self._points = {}

    def box(self, i):
        if i not in self._boxes:
            box = self.faces[i].BoundBox
            box.enlarge(10 * NEAR)
            self._boxes[i] = box
        return self._boxes[i]

    def points(self, i):
        """[(point, outward normal)] inside the face."""
        if i not in self._points:
            self._points[i] = _inside_points(self.faces[i])
        return self._points[i]


def _inside_points(face):
    found = []
    try:
        u0, u1, v0, v1 = face.ParameterRange
        for a in GRID:
            for b in GRID:
                u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
                if face.isPartOfDomain(u, v):
                    found.append((face.valueAt(u, v), face.normalAt(u, v)))
                    if len(found) >= POINTS:
                        return found
    except Exception:
        pass
    if not found:
        from . import appearance

        try:
            found.append(appearance._probe(face))
        except Exception:
            pass
    return found


def _faces_of(shape):
    code = shape.hashCode()
    for kept_code, part in _PARTS:
        if kept_code == code and part.shape.isEqual(shape):
            return part
    part = _Faces(shape)
    _PARTS.append((code, part))
    del _PARTS[:-_PARTS_KEPT]
    return part


def _on(face, point, normal):
    """The face passes through `point`, looking along `normal` there."""
    import Part

    try:
        if face.distToShape(Part.Vertex(point))[0] > NEAR:
            return False
        u, v = face.Surface.parameter(point)
        return face.normalAt(u, v).dot(normal) > SAME_WAY
    except Exception:
        return False


def _next(here, found, there, way):
    """The faces of `there` that the faces `found` of `here` are or became. way: the movement
    from here to there (a Move step), or None."""
    out = set()
    for i in found:
        face = here.faces[i]
        if way is None:
            same = [
                j
                for j, code in enumerate(there.hashes)
                if code == here.hashes[i] and there.faces[j].isSame(face)
            ]
            if same:
                out.update(same)
                continue
        back = way.inverse() if way is not None else None
        mine = [
            (p, n) if way is None else (way.multVec(p), way.Rotation.multVec(n))
            for p, n in here.points(i)
        ]
        for j, other in enumerate(there.faces):
            if j in out:
                continue
            box = there.box(j)
            if any(box.isInside(p) and _on(other, p, n) for p, n in mine):
                out.add(j)
                continue
            # (a small piece left of the face: its own points lie on the face as it was)
            if way is None and not box.intersect(here.box(i)):
                continue
            for p, n in there.points(j):
                if back is not None:
                    p, n = back.multVec(p), back.Rotation.multVec(n)
                if here.box(i).isInside(p) and _on(face, p, n):
                    out.add(j)
                    break
    return out


def _became(here, found, there):
    """The one face of `there` that the one face `found` of `here` became when the step moved
    it (Press Pull, Draft), when there is no doubt."""
    if len(found) != 1:
        return set()
    try:
        rec = refind.describe(refind.pool_of(here.shape), "Face%d" % (next(iter(found)) + 1))
        name = refind.find_again(refind.pool_of(there.shape), rec).name if rec else None
        return {int(name[4:]) - 1} if name else set()
    except Exception:
        return set()


# -- remembering ------------------------------------------------------------------------------
def remember(step, name):
    """{"step", "name", "was"} of face `name` of a step, for an entry."""
    out = {"step": step.Name}
    try:
        note = refind.made_note(step, name)
        if note:
            out["made"] = note
    except Exception:
        pass
    shape = step.Shape
    mapped = _mapped_name(shape, name)
    if mapped:
        out["name"] = mapped
    try:
        was = refind.describe(refind.pool_of(shape), name)
        if was and "oc" not in was and len(was.get("o") or []) <= REMEMBERED:
            out["was"] = was
    except Exception:
        pass
    return out


def for_copy(source):
    """The entries for a copy of body `source` (Create Copy, an occurrence, a pattern): each
    face of it with a look of its own, by FreeCAD's name of it at the end of the body. The
    same face of the copy has that name with the copy's own ending, wherever the copy stands
    and whatever size the original gets ("copied"; the point is the original's)."""
    from . import appearance

    entries = appearance.get(source)["faces"]
    steps = solid_steps(source) if entries else []
    if not steps:
        return []
    last = steps[-1][0]
    for k, (step, _m, _f) in enumerate(steps):
        if step is source.Tip:
            last, steps = step, steps[: k + 1]
            break
    out = []
    for entry in entries:
        for i in sorted(covered(entry, steps)[-1]):
            name = "Face%d" % (i + 1)
            new = appearance.face_entry(last, name, entry.get("look"))
            for key in ("step", "name", "was", "made"):
                new.pop(key, None)
            new["copied"] = _mapped_name(last.Shape, name) or name
            out.append(new)
    return out


def for_piece(source):
    """The entries for a body that stands where body `source` stood (a piece split off it, a
    Combine's new body): the source's own, looked for on the source's steps first ("of")."""
    from . import appearance

    out = []
    for entry in appearance.get(source)["faces"]:
        new = {key: entry[key] for key in ("point", "normal", "frame", "look") if key in entry}
        new.update(of=source.Name, inner=entry)
        out.append(new)
    return out


def _of_copy(part, name):
    """The faces of the copy that are the original's face `name`."""
    found = set()
    for i in range(len(part.faces)):
        mapped = _mapped_name(part.shape, "Face%d" % (i + 1))
        if mapped == name or mapped.startswith(name + ";"):
            found.add(i)
    return found


def _mapped_name(shape, name):
    """FreeCAD's name of the face in the step's history, "" when it has none."""
    try:
        mapped = shape.getElementMappedName(name)
        if isinstance(mapped, (tuple, list)):
            mapped = mapped[0]
        return mapped if mapped and mapped != name else ""
    except Exception:
        return ""


def _at_point(part, entry, shift):
    """The faces the entry's point is on (looking the way its face did)."""
    from . import appearance

    point = App.Vector(*entry["point"])
    if shift is not None:
        point = shift.multVec(point)
    return {
        j
        for j, face in enumerate(part.faces)
        if part.box(j).isInside(point) and appearance._matches(face, entry, shift)
    }


def _at_home(part, entry, shift):
    """The entry's face on the step it was given on."""
    if entry.get("name"):
        try:
            index = part.shape.getElementIndexedName(entry["name"])
            if isinstance(index, (tuple, list)):
                index = index[0]
            if index and index.startswith("Face") and index[4:].isdigit():
                if refind._shape_alike(
                    entry.get("was") or {}, refind.pool_of(part.shape).shape_rec("Face", int(index[4:]))
                ) or not entry.get("was"):
                    return {int(index[4:]) - 1}
        except Exception:
            pass
    found = _at_point(part, entry, shift)
    if len(found) > 1 and entry.get("was"):  # (a corner remembered: the faces that meet there)
        pool = refind.pool_of(part.shape)
        kind = {i for i in found if refind._shape_alike(entry["was"], pool.shape_rec("Face", i + 1))}
        found = kind or found
    if found or not entry.get("was"):
        return found
    try:
        name = refind.find_again(refind.pool_of(part.shape), entry["was"]).name
        return {int(name[4:]) - 1} if name else set()
    except Exception:
        return set()


# -- finding ----------------------------------------------------------------------------------
def solid_steps(body):
    """[(step, movement or None, frame)] of the body's steps that have faces, in order:
    the movement a Move step made and how the Moves up to it have moved the solid."""
    from . import appearance

    out = []
    frame = App.Placement()
    place = body.getGlobalPlacement()
    for step in body.Group:
        try:
            movement = appearance._move_of(step, place)
        except Exception:
            movement = None
        if movement is not None:
            frame = movement.multiply(frame)
        try:
            if not step.isDerivedFrom("PartDesign::Feature") or not step.Shape.Faces:
                continue
        except Exception:
            continue
        out.append((step, movement, App.Placement(frame)))
    return out


def _onward(steps, parts, found, j):
    """The faces on step j of the ones `found` on the step before it."""
    way = steps[j][1]
    here = _next(parts[j - 1], found[j - 1], parts[j], way)
    if not here and way is None:
        here = _became(parts[j - 1], found[j - 1], parts[j])
    return here


def _of_source(entry, steps, part):
    """The faces of a piece's first step that lie on the entry's face as the body it came
    from had it, on the newest of that body's steps that still had it there."""
    from . import bodies

    source = steps[0][0].Document.getObject(entry["of"])
    if not bodies.is_body(source) or source is bodies.body_of(steps[0][0]):
        return set()
    theirs = solid_steps(source)
    there = covered(entry["inner"], theirs)
    for (step, _m, _f), faces in zip(reversed(theirs), reversed(there)):
        found = _next(_faces_of(step.Shape), faces, part, None) if faces else set()
        if found:
            return found
    return set()


def _covered_on_copy(entry, steps, parts):
    """covered() for an entry of for_copy(): found by name on the copy's first step."""
    found = [set() for _ in steps]
    if steps:
        found[0] = _of_copy(parts[0], entry["copied"])
    for j in range(1, len(steps)):
        found[j] = _onward(steps, parts, found, j)
    return found


def covered(entry, steps):
    """[set of face indices (0..)] of the entry on each of solid_steps()."""
    from . import appearance

    parts = [_faces_of(step.Shape) for step, _m, _f in steps]
    found = [None] * len(steps)

    def by_point(k):
        return _at_point(parts[k], entry, appearance._shift(steps[k][2], entry))

    if entry.get("copied"):
        return _covered_on_copy(entry, steps, parts)
    if entry.get("of") and steps:
        found[0] = _of_source(entry, steps, parts[0]) or by_point(0)
        for j in range(1, len(steps)):
            found[j] = _onward(steps, parts, found, j) or by_point(j)
        return found
    home = [k for k, (step, _m, _f) in enumerate(steps) if step.Name == entry.get("step")]
    if not home:  # an older entry, or its step was deleted
        return [by_point(k) for k in range(len(steps))]
    k = home[0]
    found[k] = {
        i
        for i in _at_home(parts[k], entry, appearance._shift(steps[k][2], entry))
        if not refind.made_otherwise(steps[k][0], "Face%d" % (i + 1), entry.get("made"))
    }
    for j in range(k + 1, len(steps)):
        found[j] = _onward(steps, parts, found, j) or by_point(j)
    for j in range(k - 1, -1, -1):
        way = steps[j + 1][1]
        found[j] = _next(parts[j + 1], found[j + 1], parts[j], way.inverse() if way else None)
        if not found[j]:
            found[j] = by_point(j)
    return found


_LOOKS = {}  # (document, body) -> (stamp, {step name: [look or None per face]})


def looks(body, entries, steps=None):
    """{step name: [look or None per face]} for every step with faces. Kept until a step's
    solid or the entries change."""
    import json

    steps = solid_steps(body) if steps is None else steps
    key = (body.Document.Name, body.Name)
    stamp = (
        json.dumps(entries, sort_keys=True),
        [(step.Name, shape_id.of(step.Shape), str(frame)) for step, _m, frame in steps],
    )
    kept = _LOOKS.get(key)
    if kept is not None and kept[0] == stamp:
        return kept[1]
    out = {step.Name: [None] * len(step.Shape.Faces) for step, _m, _f in steps}
    for entry in entries:
        for (step, _m, _f), faces in zip(steps, covered(entry, steps)):
            for i in faces:
                out[step.Name][i] = entry.get("look")  # (a later entry wins)
    _LOOKS[key] = (stamp, out)
    return out


def split_off(body, entries, step, names):
    """`entries` without the faces `names` of `step`: (the entries left, how many were
    touched). An entry whose look is on other faces of the step too (a face cut in two)
    keeps it on those."""
    from . import appearance

    steps = solid_steps(body)
    at = [k for k, (s, _m, _f) in enumerate(steps) if s.Name == step.Name]
    wanted = {int(n[4:]) - 1 for n in names if n.startswith("Face") and n[4:].isdigit()}
    left, touched = [], 0
    for entry in entries:
        here = covered(entry, steps)[at[0]] if at else set()
        if not here & wanted:
            left.append(entry)
            continue
        touched += 1
        for i in sorted(here - wanted):
            left.append(appearance.face_entry(step, "Face%d" % (i + 1), entry.get("look")))
    return left, touched


def forget(doc_name):
    for key in [k for k in _LOOKS if k[0] == doc_name]:
        _LOOKS.pop(key, None)
    _PARTS.clear()
