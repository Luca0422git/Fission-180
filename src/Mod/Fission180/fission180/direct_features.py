# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a design without history remembers of the steps it was made with (gap G-64). No Qt.

Fusion's direct designs have no timeline, but the browser lists each body's extrudes, fillets,
holes... ("pseudo features"): to pick their faces, to delete or dissolve them, and to edit the
fillets, chamfers and holes (Autodesk's help and an Autodesk engineering director's forum answer:
docs/fission180/parity/direct-modify.md, H4).

When direct.freeze() bakes a body's steps away, collect() writes a record of each one that left
faces of its own into the body's hidden property RECORDS (JSON, so Undo, Save and Open keep it):

  {"id": 3, "kind": "fillet", "title": "Fillet 1", "faces": [[surface, point, reach], ...], "edit": {...}}

`surface` is what the face lies on (surface_key: the type and its numbers, in the body's
coordinates), `point` a point of the face, `reach` its size. A face is found again by them, whatever its number is by
then. A record goes when none of its faces is left. "edit" (blends and holes) has the sizes and the
places (points of the edges, the holes' centres) to make the step again: prepare_edit() heals the
faces away and makes it as a real step, whose own dialog then edits it; the bake at OK puts the new
record in the old one's place.
"""

import json
import re

import FreeCAD as App

from . import bodies, warn
from .i18n import tr

RECORDS = "Fission180DirectFeatures"
DIGITS = 5  # mm (and for directions): surfaces equal to this many decimals are one surface
EDITABLE = ("fillet", "chamfer", "hole")


class FeatureError(ValueError):
    """The feature cannot be edited or deleted; the message says why."""


# -- a face known by where it lies ------------------------------------------------------------------
def _numbers(vector, sign=1.0):
    return [round(sign * c, DIGITS) + 0.0 for c in vector]


def _one_way(axis):
    """(axis, sign): a direction and its opposite are one axis."""
    for c in axis:
        if abs(c) > 10**-DIGITS:
            return axis * (1.0 if c > 0 else -1.0)
    return axis


def surface_key(face):
    """[type, numbers...] of the surface a face lies on (the same for every face on it), or a
    point of the face for a free-form surface."""
    s = face.Surface
    kind = s.TypeId.split("::Geom")[-1]
    if kind == "Plane":
        n = _one_way(App.Vector(s.Axis).normalize())
        return [kind] + _numbers(n) + [round(n.dot(s.Position), DIGITS) + 0.0]
    if kind == "Sphere":
        return [kind] + _numbers(s.Center) + [round(s.Radius, DIGITS)]
    if kind in ("Cylinder", "Cone", "Toroid"):
        axis = _one_way(App.Vector(s.Axis).normalize())
        at = s.Apex if kind == "Cone" else s.Center
        if kind == "Cylinder":
            at = at - axis * at.dot(axis)  # (any point of the axis: the one nearest the origin)
        sizes = {
            "Cylinder": lambda: [s.Radius],
            "Cone": lambda: [abs(s.SemiAngle)],
            "Toroid": lambda: [s.MajorRadius, s.MinorRadius],
        }[kind]()
        return [kind] + _numbers(axis) + _numbers(at) + [round(v, DIGITS) for v in sizes]
    return [kind] + _numbers(face.CenterOfMass)


def _inner(face):
    from . import drafting

    p = drafting._inner_point(face)
    return [p.x, p.y, p.z]


def _near(a, b):
    """Two surface keys that are one (rounding may differ in the last digit)."""
    return (
        a[0] == b[0]
        and len(a) == len(b)
        and all(abs(x - y) <= 2.1 * 10**-DIGITS for x, y in zip(a[1:], b[1:]))
    )


def _keys(shape):
    return {tuple(surface_key(f)) for f in shape.Faces}


def _sign(face):
    """What a record keeps of a face: [surface, a point of it, how far it reaches]."""
    return [surface_key(face), _inner(face), round(face.BoundBox.DiagonalLength, DIGITS)]


def faces_of(record, shape):
    """The names of the faces of `shape` (the body's end, its own coordinates) that are the
    record's: on its surfaces, where its faces were. A face that a later step cut where the
    kept point was is the nearest one within its old reach."""
    import Part

    faces = [(i, face, surface_key(face)) for i, face in enumerate(shape.Faces, start=1)]
    found = set()
    for key, point, reach in record.get("faces", []):
        alike = [(i, face) for i, face, other in faces if _near(other, key)]
        probe = Part.Vertex(App.Vector(*point))
        gaps = [(face.distToShape(probe)[0], i) for i, face in alike]
        on = [i for gap, i in gaps if gap < 1e-4]
        if on:
            found.update(on)
        elif gaps and min(gaps)[0] < reach:
            found.add(min(gaps)[1])
    return ["Face%d" % i for i in sorted(found)]


# -- the records of a body -----------------------------------------------------------------------------
def records(body):
    try:
        return list(json.loads(getattr(body, RECORDS, "") or "[]"))
    except Exception:
        return []


def _write(body, found):
    if RECORDS not in body.PropertiesList:
        if not found:
            return
        body.addProperty(
            "App::PropertyString", RECORDS, "Fission180", "The features made without history", 4
        )
    text = json.dumps(found, sort_keys=True)
    if getattr(body, RECORDS) != text:
        setattr(body, RECORDS, text)


def record(body, ident):
    return next((r for r in records(body) if r.get("id") == ident), None)


def clear(doc):
    """Capture Design History on: the bodies are base features now, their features are gone."""
    for body in bodies.list_bodies(doc):
        if records(body):
            _write(body, [])


# -- when steps are baked away ------------------------------------------------------------------------
def _blend_edit(step, base):
    """The "edit" part of a fillet's or chamfer's record, or None."""
    from . import blend, fillet_core, fillet_sets

    if fillet_sets.is_sets(step):
        _b, spec, refs, refs2, features, features2 = fillet_sets.read(step)
        if spec.get("mode", "fillet") != "fillet" or features or features2 or refs2:
            return None  # (a rule's or full round's faces do not come off to an edge)
    else:
        kind = "fillet" if step.TypeId == blend.FILLET else "chamfer"
        _b, refs = blend.refs_of(step)
        spec = fillet_core.default_spec(kind)
        spec["sets"][0].update(blend.read(step), count=len(refs))
    info = blend.ShapeInfo(base)
    groups = []
    for refs_ in fillet_core.split_refs(spec, refs):
        points = []
        for name in refs_:
            edges = [name] if name.startswith("Edge") else blend.base_subs(info, [name])
            for edge_name in edges:
                if not edge_name.startswith("Edge"):
                    face = base.getElement(edge_name)
                    names = ["Edge%d" % (i + 1) for i in _edge_indexes(base, face)]
                else:
                    names = [edge_name]
                for one in names:
                    if info.sharp(one):
                        edge = base.getElement(one)
                        a, b = edge.ParameterRange
                        p = edge.valueAt(a + (b - a) * 0.5)
                        points.append([p.x, p.y, p.z])
        groups.append(points)
    if not any(groups):
        return None
    return {"spec": spec, "edges": groups}


def _edge_indexes(shape, face):
    wanted = {e.hashCode() for e in face.Edges}
    return [i for i, e in enumerate(shape.Edges) if e.hashCode() in wanted]


def _hole_edit(step, body):
    from . import hole

    options = hole.read(step)
    if options.get("extent") == "to":
        options["extent"] = "distance"
    for key in ("to", "expressions", "user_flip"):
        options.pop(key, None)
    out = {"options": options, "centres": []}
    for centre, _direction in hole.centres(step):
        p = hole.to_local(body, centre)
        out["centres"].append([p.x, p.y, p.z])
    if options.get("placement") == "sketch":
        sketch, subs = hole.picked_targets(step)
        if sketch is None:
            return None
        out.update(sketch=sketch.Name, subs=list(subs))
    return out if out["centres"] else None


def _family(step):
    from . import blend, fillet_sets, hole

    if fillet_sets.is_sets(step):
        return fillet_sets.kind_of(step) or "fillet"
    if step.TypeId in (blend.FILLET, blend.CHAMFER):
        return "fillet" if step.TypeId == blend.FILLET else "chamfer"
    if hole.is_hole(step):
        return "hole"
    return ""


def _moved(record_, place):
    """The record of a body moved by `place` (body coordinates), or None (a surface key cannot
    be moved without its face)."""

    def at(p):
        q = place.multVec(App.Vector(*p))
        return [q.x, q.y, q.z]

    out = dict(record_, moved=True)
    out["faces"] = [[key, at(point), reach] for key, point, reach in record_["faces"]]
    edit = out.get("edit")
    if edit and "edges" in edit:
        out["edit"] = dict(edit, edges=[[at(p) for p in group] for group in edit["edges"]])
    elif edit and "sketch" in edit:
        out["edit"] = None  # (its sketch stayed where it was)
    elif edit and "centres" in edit:
        out["edit"] = dict(edit, centres=[at(p) for p in edit["centres"]])
    return out


def _settled(record_, shape):
    """The record with the faces of `shape` that are its own, or None when none is left."""
    import Part

    if record_.pop("moved", None):  # its surfaces are where its points are now
        kept = []
        for key, point, reach in record_["faces"]:
            probe = Part.Vertex(App.Vector(*point))
            for face in shape.Faces:
                if face.Surface.TypeId.endswith(key[0]) and face.distToShape(probe)[0] < 1e-4:
                    kept.append([surface_key(face), point, reach])
                    break
        record_["faces"] = kept
    names = faces_of(record_, shape)
    if not names:
        return None
    record_["faces"] = [_sign(shape.getElement(name)) for name in names]
    return record_


def _titles(doc, steps):
    try:
        from . import timeline_ops

        return timeline_ops.display_names(doc, steps)
    except Exception:
        return {}


def _numbered(title, taken):
    """`title` with the next number that no record has ("Fillet 1" again: "Fillet 2")."""
    if title not in taken:
        return title
    base = re.sub(r"\s*\d+$", "", title) or title
    used = [0]
    for other in taken:
        found = re.match(re.escape(base) + r"\s*(\d+)$", other)
        if found:
            used.append(int(found.group(1)))
    return "%s %d" % (base, max(used) + 1)


def collect(doc, plans):
    """direct.freeze() is about to take steps out: `plans` [(body, end step, names of the steps)].
    Writes the bodies' records. Never raises."""
    try:
        titles = _titles(doc, list(doc.Objects))
        taken = {r["title"] for b in bodies.list_bodies(doc) for r in records(b)}
        highest = max([r["id"] for b in bodies.list_bodies(doc) for r in records(b)] or [0])
        for body, end, names in plans:
            try:
                highest = _collect(doc, body, end, names, titles, taken, highest)
            except Exception as exc:
                warn("the features of %s are not listed: %s" % (body.Label, exc))
    except Exception as exc:
        warn("the features without history are not listed: %s" % exc)


def _collect(doc, body, end, names, titles, taken, highest):
    from . import move, timeline_core

    found = records(body)
    editing = next((r for r in found if r.get("editing")), None)
    for name in names:
        step = doc.getObject(name)
        if step is None or getattr(step, "Suppressed", False):
            continue
        base = getattr(step, "BaseFeature", None)
        shape = step.Shape
        if shape.isNull():
            continue
        if move.is_move(step) and not move.is_copy(step):
            place = move.local_movement(step.Movement, body.getGlobalPlacement())
            found = [_moved(r, place) for r in found]
            continue
        before = _keys(base.Shape) if base is not None and not base.Shape.isNull() else set()
        own = [f for f in shape.Faces if tuple(surface_key(f)) not in before]
        if not own:
            continue
        family = _family(step)
        edit = None
        try:
            if family in ("fillet", "chamfer"):
                edit = _blend_edit(step, base.Shape)
            elif family == "hole":
                edit = _hole_edit(step, body)
        except Exception as exc:
            warn("%s can be deleted later, not edited: %s" % (step.Label, exc))
        new = {"kind": family or "other", "faces": [_sign(f) for f in own]}
        new["edit"] = edit
        new["icon"] = _icon(timeline_core, step)
        if editing is not None and editing["kind"] in EDITABLE and family == editing["kind"]:
            new.update(id=editing["id"], title=editing["title"])
            found[found.index(editing)] = new
            editing = None
            continue
        highest += 1
        title = _numbered(titles.get(step.Name) or step.Label, taken)
        taken.add(title)
        new.update(id=highest, title=title)
        found.append(new)
    kept = []
    for one in found:
        one.pop("editing", None)
        settled = _settled(one, end.Shape)
        if settled is not None:
            kept.append(settled)
    _write(body, kept)
    return highest


def _icon(timeline_core, step):
    try:
        from . import timeline_ops

        return timeline_core.icon_for(timeline_core.classify(timeline_ops.type_key(step)))
    except Exception:
        return ""


# -- editing one ----------------------------------------------------------------------------------------
def _heal_step(body, names):
    from . import delete

    return delete.delete_faces(body.Tip, names)


def _own_faces(body, ident):
    found = record(body, ident)
    if found is None:
        raise FeatureError(tr("This feature is no longer in the design."))
    names = faces_of(found, body.Tip.Shape)
    if not names:
        raise FeatureError(tr("{feature}: none of its faces is left.", feature=found["title"]))
    return found, names


def prepare_edit(body, ident):
    """The fillet, chamfer or hole `ident` as a real step at the end of `body`, on the body with its
    faces healed away. In the undo step that is open. Returns the step; raises FeatureError."""
    from . import delete

    found, names = _own_faces(body, ident)
    if not found.get("edit"):
        raise FeatureError(
            tr("{feature} cannot be edited in a design without history (Fusion edits fillets, chamfers and "
            "holes there). Push its faces with Press Pull, or delete it.", feature=found["title"])
        )
    everyone = records(body)
    for one in everyone:
        one.pop("editing", None)
        if one["id"] == ident:
            one["editing"] = True
    _write(body, everyone)
    try:
        healed = _heal_step(body, names)
    except delete.DeleteError as exc:
        raise FeatureError(
            tr("{feature} cannot be taken off to edit it: a later change goes through it. ({error})", feature=found["title"], error=str(exc))
        )
    body.Document.recompute()
    if found["kind"] == "hole":
        step = _hole_again(body, healed, found)
    else:
        step = _blend_again(body, healed, found)
    body.Document.recompute()
    return step


def _edge_at(shape, point):
    import Part

    probe = Part.Vertex(App.Vector(*point))
    best = None
    for i, edge in enumerate(shape.Edges, start=1):
        box = edge.BoundBox
        box.enlarge(1e-3)
        if not box.isInside(App.Vector(*point)):
            continue
        gap = edge.distToShape(probe)[0]
        if gap < 1e-3 and (best is None or gap < best[0]):
            best = (gap, "Edge%d" % i)
    return best[1] if best else None


def _blend_again(body, base, found):
    from . import blend, fillet_core, fillet_sets

    spec = json.loads(json.dumps(found["edit"]["spec"]))
    groups = []
    for points in found["edit"]["edges"]:
        group = []
        for point in points:
            name = _edge_at(base.Shape, point)
            if name and name not in group:
                group.append(name)
        groups.append(group)
    if not any(groups):
        raise FeatureError(tr("The edges of {feature} did not come back.", feature=found["title"]))
    for row, group in zip(spec["sets"], groups):
        row["count"] = len(group)
        if len(row.get("here") or ()) != len(group):  # (some_picks: which of its edges it had)
            row.pop("was", None)
            row.pop("here", None)
    if fillet_core.needs_step(spec, groups):
        flat, _counts = fillet_core.join_refs(groups)
        return fillet_sets.make(body, base, spec, flat)
    row = next(r for r, g in zip(spec["sets"], groups) if g)
    return blend.make(body, base, next(g for g in groups if g), spec["kind"], row)


def _hole_again(body, base, found):
    from . import hole

    edit = found["edit"]
    options = dict(edit["options"])
    sketch = body.Document.getObject(edit.get("sketch", "")) if edit.get("sketch") else None
    if options.get("placement") == "sketch" and sketch is not None:
        return hole.make_from_sketch(body, sketch, edit.get("subs"), options)
    if options.get("placement") == "sketch":
        raise FeatureError(tr("The sketch of {feature} was deleted.", feature=found["title"]))
    point = App.Vector(*edit["centres"][0])
    face = _face_under(base.Shape, point)
    if face is None:
        raise FeatureError(tr("The face {feature} was drilled in did not come back.", feature=found["title"]))
    return hole.make_single(body, base, face, point, options)


def _face_under(shape, point):
    for i, face in enumerate(shape.Faces, start=1):
        if face.isInside(point, 1e-4, True):
            return "Face%d" % i
    return None


def remove(body, ident):
    """Fusion's Delete of a feature: its faces go and the body closes. In the open undo step."""
    from . import delete

    found, names = _own_faces(body, ident)
    try:
        return _heal_step(body, names)
    except delete.DeleteError as exc:
        raise FeatureError(tr("{feature} cannot be deleted: {error}", feature=found["title"], error=str(exc)))


def dissolve(body, ident):
    """Fusion's Dissolve: the feature leaves the browser, the body keeps its shape."""
    _write(body, [r for r in records(body) if r.get("id") != ident])


def rename(body, ident, title):
    found = records(body)
    for one in found:
        if one["id"] == ident:
            one["title"] = title
    _write(body, found)
