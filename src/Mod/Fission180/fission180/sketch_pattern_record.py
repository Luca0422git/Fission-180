# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch pattern stays a pattern after OK (Fusion: double-click a copy, or right-click >
Edit Pattern, and the Rectangular / Circular Pattern dialog opens again with its objects,
quantities, distances or angle and left-out copies; OK updates the copies).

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

PROPERTY = "Fission180SketchPatterns"
VERSION = 1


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
            raise ValueError("projected curve %d not found" % geo)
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
                if isinstance(record, dict) and record.get("kind") in ("rectangular", "circular"):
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
        for index, record in enumerate(records(sketch)):
            if any(ident in [int(i) for i in found] for _k, found in record.get("instances", [])):
                by_id = index_by_id(sketch) if by_id is None else by_id
                if not any(by_id.get(int(i)) is not None for i in record.get("objects", [])):
                    return None
                return index, record
    except Exception as exc:
        warn("sketch pattern: %s" % exc)
    return None
