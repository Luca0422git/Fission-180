# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch pattern stays a pattern after OK (Fusion: double-click the pattern's glyph, or
right-click > Edit Pattern, and the Rectangular / Circular Pattern dialog opens again with
its objects, quantities, distances or angle and left-out copies; OK updates the copies). A
sketch Mirror is kept the same way (kind "mirror": its Objects and Mirror Line).

FreeCAD's sketch has no pattern object: the copies are ordinary curves tied to their
originals (sketch_pattern_ties.py). What the pattern was is kept here, in a hidden property
of the sketch (saved in the file, undone with the step that changed it, like the
centerlines' list: sketch_centerline.py): one record per pattern, JSON, with

- kind ("rectangular" / "circular"), the dialog's values, the left-out copies (indices of
  the instances, as the dialog numbers them), the directions (rectangular) or the centre
  point (circular);
- the originals, each copy of each instance and the hidden spokes, by FreeCAD's geometry id
  (GeometryFacade.Id: it stays with a curve when curves before it are deleted, and in the
  file), never by index; a direction line or the centre the same way (a projected curve by
  its external geometry id, the sketch's axes and origin as themselves).

Designs saved before this have no records: their copies stay as they are (nothing to edit).
No Qt here; every function works inside the caller's undo step.
"""

import json

from . import warn
from .i18n import tr

PROPERTY = "Fission180SketchPatterns"
VERSION = 1
KINDS = ("rectangular", "circular", "mirror")  # (a Mirror is kept the same way: one instance)


# -- geometry ids -----------------------------------------------------------------------------
def geometry_ids(sketch):
    """[GeometryFacade.Id] of the sketch's curves, by index."""
    try:
        return [int(f.Id) for f in sketch.GeometryFacadeList]
    except Exception:
        return []


def index_by_id(sketch):
    """{geometry id: index} of the sketch's curves."""
    return {ident: i for i, ident in enumerate(geometry_ids(sketch))}


def _external_ids(sketch):
    """[(external geometry id, index -3, -4, ...)] of the projected / included curves."""
    try:
        import Sketcher

        out = []
        for k, g in enumerate(list(sketch.ExternalGeo)[2:]):
            out.append((int(Sketcher.ExternalGeometryFacade(g).Id), -3 - k))
        return out
    except Exception:
        return []


def ref_of(sketch, geo, pos=None, ids=None):
    """A geometry index (and point) as the record keeps it: by id, the axes as themselves."""
    geo = int(geo)
    out = {}
    if geo >= 0:
        ids = geometry_ids(sketch) if ids is None else ids
        out["id"] = ids[geo]
    elif geo in (-1, -2):
        out["axis"] = geo
    else:
        found = [ident for ident, index in _external_ids(sketch) if index == geo]
        if not found:
            raise ValueError(tr("projected curve {number} not found", number=geo))
        out["ext"] = found[0]
    if pos is not None:
        out["pos"] = int(pos)
    return out


def resolve_ref(sketch, ref, by_id=None):
    """The geometry index of a record's reference (None when that curve is gone)."""
    if not isinstance(ref, dict):
        return None
    if "axis" in ref:
        return int(ref["axis"])
    if "id" in ref:
        by_id = index_by_id(sketch) if by_id is None else by_id
        return by_id.get(int(ref["id"]))
    if "ext" in ref:
        for ident, index in _external_ids(sketch):
            if ident == int(ref["ext"]):
                return index
    return None


# -- the records --------------------------------------------------------------------------------
def records(sketch):
    """The sketch's pattern records (dicts), in the order they were made."""
    out = []
    try:
        for text in getattr(sketch, PROPERTY, None) or []:
            try:
                record = json.loads(text)
                if isinstance(record, dict) and record.get("kind") in KINDS:
                    out.append(record)
            except Exception:
                continue
    except Exception:
        return []
    return out


def _store(sketch, items):
    if PROPERTY not in sketch.PropertiesList:
        sketch.addProperty(
            "App::PropertyStringList",
            PROPERTY,
            "Fission180",
            "The sketch's Rectangular / Circular Patterns (to edit them after OK)",
        )
        sketch.setEditorMode(PROPERTY, 2)
    setattr(sketch, PROPERTY, [json.dumps(r, sort_keys=True) for r in items])


def _alive(sketch, record, by_id):
    """Is anything of the pattern left (an original and a copy)?"""
    objects = [by_id.get(int(i)) for i in record.get("objects", [])]
    copies = [by_id.get(int(i)) for _k, ids in record.get("instances", []) for i in ids]
    return any(g is not None for g in objects) and any(g is not None for g in copies)


def save(sketch, record, index=None):
    """Add `record` (index None) or put it in place of record `index`; records of patterns
    nothing is left of are dropped. Returns the record's index."""
    items = records(sketch)
    record = dict(record)
    record["v"] = VERSION
    if index is not None and 0 <= index < len(items):
        items[index] = record
    else:
        items.append(record)
        index = len(items) - 1
    by_id = index_by_id(sketch)
    kept, where = [], None
    for i, item in enumerate(items):
        if i == index or _alive(sketch, item, by_id):
            if i == index:
                where = len(kept)
            kept.append(item)
    _store(sketch, kept)
    return where


def make(sketch, kind, picked, values, suppressed, keys, mappings, spokes, extra=None):
    """A record of a pattern just made: picked (original indices), keys (the instances made,
    as the dialog numbers them), mappings ({original: copy} per instance), spokes (hidden
    lines), extra (the directions or the centre, as refs)."""
    ids = geometry_ids(sketch)
    record = {
        "kind": kind,
        "objects": [ids[g] for g in picked],
        "values": {k: v for k, v in dict(values).items() if isinstance(v, (int, float, str))},
        "suppressed": sorted(int(i) for i in suppressed),
        "instances": [
            [int(key), [ids[mapping[g]] for g in picked]] for key, mapping in zip(keys, mappings)
        ],
        "spokes": [ids[g] for g in spokes if 0 <= g < len(ids)],
    }
    record.update(extra or {})
    return record


def resolve(sketch, record):
    """The record's curves as they are now: {"objects": [index or None], "instances": {key:
    [index or None]}, "spokes": [index]}."""
    by_id = index_by_id(sketch)
    instances = {}
    for key, ids in record.get("instances", []):
        instances[int(key)] = [by_id.get(int(i)) for i in ids]
    return {
        "objects": [by_id.get(int(i)) for i in record.get("objects", [])],
        "instances": instances,
        "spokes": [
            g for g in (by_id.get(int(i)) for i in record.get("spokes", [])) if g is not None
        ],
    }


def copy_curves(sketch, record):
    """Indices of the record's copies now (their helper curves not included)."""
    out = set()
    for geos in resolve(sketch, record)["instances"].values():
        out.update(g for g in geos if g is not None)
    return out


def _owner(sketch, geo):
    """The curve a helper curve belongs to (a spline's control point), else geo itself."""
    try:
        for c in sketch.Constraints:
            if c.Type == "InternalAlignment" and c.First == geo and c.Second >= 0:
                return c.Second
    except Exception:
        pass
    return geo


def record_at(sketch, geo):
    """(index, record) of the pattern curve `geo` is a copy of (or a helper curve of a
    copy), or None. Patterns whose originals are all gone cannot be edited: None."""
    try:
        if geo is None or geo < 0:
            return None
        geo = _owner(sketch, geo)
        ids = geometry_ids(sketch)
        if geo >= len(ids):
            return None
        ident = ids[geo]
        by_id = None
        for index, record in editable(sketch):
            if any(ident in [int(i) for i in found] for _k, found in record.get("instances", [])):
                by_id = index_by_id(sketch) if by_id is None else by_id
                if not any(by_id.get(int(i)) is not None for i in record.get("objects", [])):
                    return None
                return index, record
    except Exception as exc:
        warn("sketch pattern: %s" % exc)
    return None


# -- patterns made before patterns were kept ----------------------------------------------------
# A sketch saved before 0.1.0-beta.4.5.1 has its patterns' copies and ties but no record. Such
# a pattern is recognised from its ties (hidden constraints only a pattern makes: X and Y
# distances between the same point of two curves of one kind; for a circular pattern the
# hidden spokes with their angles), checked against the geometry (every copy is exactly its
# original moved or turned) and against the dialog (sketch_pattern_core.recognise_rect /
# recognise_circular give exactly these places). Only then is it offered for editing; the
# record is kept when the edit is OK'd. Anything that does not fit exactly stays as it is.
_LEGACY = {"key": None, "found": []}
TOL = 1e-6


def _moved(g, move):
    import FreeCAD as App

    out = g.copy()
    if move[0] == "move":
        out.translate(App.Vector(move[1][0], move[1][1], 0.0))
    else:
        centre = App.Vector(move[1][0], move[1][1], 0.0)
        turn = App.Placement(App.Vector(), App.Rotation(App.Vector(0, 0, 1), move[2]), centre)
        out.transform(turn.toMatrix())
    return out


def _is_copy(geos, original, copy, move):
    from .sketch_pattern_tool import _same_curve

    try:
        return _same_curve(_moved(geos[original], move), geos[copy], TOL * 10)
    except Exception:
        return False


def _joined(constraints):
    """{curve: {curves joined to it by a Coincident of two ends}} (not hidden ties)."""
    out = {}
    for c in constraints:
        if c.Type == "Coincident" and c.First >= 0 and c.Second >= 0 and c.First != c.Second:
            out.setdefault(c.First, set()).add(c.Second)
            out.setdefault(c.Second, set()).add(c.First)
    return out


def _grow(geos, joined, originals, instances, taken):
    """Curves joined to an original whose copies are joined to its copies the same way (a
    triangle's third side: its corners are tied through the other two): added to the
    pattern. instances {offset key: (move, {original: copy})}."""
    grown = True
    while grown:
        grown = False
        for o in list(originals):
            for x in sorted(joined.get(o, ())):
                if x in taken:
                    continue
                found = {}
                for key, (move, copies) in instances.items():
                    hits = [y for y in joined.get(copies[o], ()) if y not in taken
                            and y != x and _is_copy(geos, x, y, move)]
                    if len(hits) != 1:
                        break
                    found[key] = hits[0]
                else:
                    if len(found) == len(instances):
                        originals.append(x)
                        taken.add(x)
                        for key, y in found.items():
                            instances[key][1][x] = y
                            taken.add(y)
                        grown = True


def _untied_twins(geos, instances, taken):
    """Is there a spline / ellipse / conic copied at a pattern's place but not tied (old
    patterns left those free)? Then the pattern is not recognised: editing it would leave
    them behind."""
    from . import sketch_pattern_core as core

    shaped = [i for i, g in enumerate(geos) if g.TypeId in core.HELPER_ROLES and i not in taken]
    for move, _copies in instances.values():
        for x in shaped:
            for y in shaped:
                if x != y and _is_copy(geos, x, y, move):
                    return True
    return False


_RECT_TIES = ("DistanceX", "DistanceY", "Horizontal", "Vertical")


def _legacy_rect(sketch, constraints, geos, ids, taken, joined):
    from . import sketch_pattern_core as core

    pairs = {}
    for c in constraints:
        if not c.InVirtualSpace or c.Type not in _RECT_TIES:
            continue
        a, b = c.First, c.Second
        if a < 0 or b < 0 or a == b or c.FirstPos != c.SecondPos or c.FirstPos == 0:
            continue
        if a in taken or b in taken or geos[a].TypeId != geos[b].TypeId:
            continue
        sign = 1.0 if a < b else -1.0
        d = pairs.setdefault((min(a, b), max(a, b)), {})
        if c.Type == "DistanceX":
            d.setdefault("dx", []).append(sign * c.Value)
        elif c.Type == "DistanceY":
            d.setdefault("dy", []).append(sign * c.Value)
        elif c.Type == "Vertical":
            d.setdefault("dx", []).append(0.0)
        else:
            d.setdefault("dy", []).append(0.0)
    copy_of = {}
    for (a, b), d in pairs.items():
        dxs, dys = d.get("dx", []), d.get("dy", [])
        if not dxs or not dys or max(dxs) - min(dxs) > TOL or max(dys) - min(dys) > TOL:
            continue
        move = ("move", (dxs[0], dys[0]))
        if b in copy_of or not _is_copy(geos, a, b, move):
            copy_of[b] = None
            continue
        copy_of[b] = (a, move)
    return _legacy_groups(sketch, geos, ids, taken, joined, copy_of, "rectangular")


def _legacy_circular(sketch, constraints, geos, ids, taken, joined):
    from . import sketch_helpers

    hidden = sketch_helpers.hidden(sketch)
    starts, ends = {}, {}
    for c in constraints:
        if c.Type != "Coincident" or c.First not in hidden:
            continue
        if c.FirstPos == 1:
            starts[c.First] = (c.Second, c.SecondPos)
        elif c.FirstPos == 2:
            ends[c.First] = (c.Second, c.SecondPos)
    copy_of = {}
    for c in constraints:
        if c.Type != "Angle" or c.First not in hidden or c.Second not in hidden:
            continue
        base, spoke = c.First, c.Second
        if base not in ends or spoke not in ends or starts.get(base) != starts.get(spoke):
            continue
        centre = starts.get(base)
        if centre is None:
            continue
        (o, opos), (k, kpos) = ends[base], ends[spoke]
        if o < 0 or k < 0 or o == k or opos != kpos or o in taken or k in taken:
            continue
        try:
            if centre[0] == -1 and centre[1] == 1:
                point = (0.0, 0.0)
            else:
                p = sketch.getPoint(centre[0], centre[1])
                point = (p.x, p.y)
        except Exception:
            continue
        import math

        move = ("turn", point, math.degrees(c.Value), centre, (base, spoke))
        if k in copy_of and copy_of[k] is not None and copy_of[k][0] == o:
            copy_of[k][2].update((base, spoke))
            continue
        if k in copy_of or not _is_copy(geos, o, k, move[:3]):
            copy_of[k] = None
            continue
        copy_of[k] = (o, move, {base, spoke})
    return _legacy_groups(sketch, geos, ids, taken, joined, copy_of, "circular")


def _legacy_groups(sketch, geos, ids, taken, joined, copy_of, kind):
    from . import sketch_pattern_core as core

    by_original = {}
    for copy, found in copy_of.items():
        if found is None or found[0] in copy_of:
            continue  # (a copy of a copy: not a pattern this recognises)
        original, move = found[0], found[1]
        key = (round(move[1][0], 6), round(move[1][1], 6)) if kind == "rectangular" else (
            round(move[2] % 360.0, 6), move[3])
        spokes = found[2] if len(found) > 2 else set()
        by_original.setdefault(original, {})[key] = (copy, move, spokes)
    groups = {}
    for original, places in by_original.items():
        groups.setdefault(frozenset(places), []).append(original)
    out = []
    for keys, originals in groups.items():
        originals = sorted(originals)
        instances = {}
        spokes = set()
        for key in keys:
            move = by_original[originals[0]][key][1]
            instances[key] = (move[:3], {o: by_original[o][key][0] for o in originals})
            for o in originals:
                spokes |= by_original[o][key][2]
        mine = set(originals) | {c for _m, cs in instances.values() for c in cs.values()}
        if mine & taken:
            continue
        taken |= mine
        _grow(geos, joined, originals, instances, taken)
        if _untied_twins(geos, instances, taken):
            continue
        order = sorted(instances)
        if kind == "rectangular":
            fit = core.recognise_rect([instances[k][0][1] for k in order])
        else:
            fit = core.recognise_circular([instances[k][0][2] for k in order])
        if fit is None:
            continue
        values, index_of, suppressed = fit
        record = {
            "kind": kind,
            "legacy": True,
            "objects": [ids[o] for o in originals],
            "values": values,
            "suppressed": suppressed,
            "instances": [
                [index_of[i], [ids[instances[k][1][o]] for o in originals]]
                for i, k in enumerate(order)
            ],
            "spokes": [ids[g] for g in sorted(spokes)],
        }
        if kind == "rectangular":
            record["directions"] = {"direction": {"axis": -1}, "direction2": {"axis": -2}}
        else:
            item = by_original[originals[0]][order[0]][1][3]
            try:
                record["center"] = ref_of(sketch, item[0], item[1], ids)
            except Exception:
                continue
        out.append(record)
    return out


def legacy(sketch):
    """The patterns of the sketch made before patterns were kept, recognised from their
    ties: [record] (not stored: an edit's OK stores it). Kept while the sketch is as it
    was."""
    try:
        # (the ties with their values, not only how many: a distance changed keeps the numbers)
        ties = tuple(
            (c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Third, round(c.Value, 9))
            for c in sketch.Constraints
        )
        key = (sketch.Document.Name, sketch.Name, len(sketch.Geometry), ties,
               tuple(getattr(sketch, PROPERTY, None) or ()))
    except Exception:
        return []
    if _LEGACY["key"] == key:
        return list(_LEGACY["found"])
    found = []
    try:
        constraints = sketch.Constraints
        geos = sketch.Geometry
        ids = geometry_ids(sketch)
        from .sketch_build import internal_geometry

        taken = set(internal_geometry(sketch))  # (spokes, control points: never a pattern's)
        for record in records(sketch):
            got = resolve(sketch, record)
            taken.update(g for g in got["objects"] if g is not None)
            taken.update(got["spokes"])
            for copies in got["instances"].values():
                taken.update(g for g in copies if g is not None)
        joined = _joined(constraints)
        found = _legacy_rect(sketch, constraints, geos, ids, taken, joined)
        found += _legacy_circular(sketch, constraints, geos, ids, taken, joined)
    except Exception as exc:
        warn("sketch pattern: an older pattern was not recognised: %s" % exc)
        found = []
    _LEGACY.update(key=key, found=found)
    return list(found)


def editable(sketch):
    """[(index or None, record)] of every pattern that can be edited: the kept ones (their
    index) and the older ones recognised (None)."""
    out = [(i, r) for i, r in enumerate(records(sketch))]
    out += [(None, r) for r in legacy(sketch)]
    return out
