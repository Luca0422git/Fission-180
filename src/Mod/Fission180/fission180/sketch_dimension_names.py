# SPDX-License-Identifier: LGPL-2.1-or-later
"""The names of sketch dimensions (d5, d6, ...) as Change Parameters lists them and formulas
use them, kept for good, as Fusion keeps its d-names.

Change Parameters named an unnamed dimension after its place in the sketch's constraint list
("d%d" % (index + 1)): when a constraint before it was deleted, d6 became d5 (2026-12-18).
FreeCAD has no lasting id for a constraint, so each dimension's name is kept in a hidden
property of the sketch (saved with it), against what the dimension is: its type and the
curves it holds, by the curves' own ids (which stay when curves before them go), the same
fingerprint Favorites use for a starred dimension.

- A dimension the person named (FreeCAD's constraint Name) keeps that name.
- A sketch of a design saved before names were kept (never kept, there as the design is
  opened: model_names.keep_all(opening=True)) gets the names it showed until then (d + its
  place + 1): nothing anyone saw, or a formula or a favourite used, is renamed. Two such
  sketches can both have a d5: Change Parameters then shows "d5 (Sketch 2)" and a formula
  must say which (parameters.dimension_entries).
- Every other new dimension gets the next number of the whole design (Fusion numbers its
  model parameters across the design), from the design's counter (COUNTER, shared with the
  sizes of its steps: model_names), so a deleted dimension's number is not given again.
- A dimension made again on the same curves (or brought back by undo) gets its old name
  back: it is found by what it is (Fusion would number it anew; **Guess** that this is
  fine, an undo must bring the old name back anyway).
- keep() writes the names of dimensions that have none yet. It runs when a sketch is opened
  for editing and after each change there (sketch_mode), when Change Parameters opens, and
  before the AI deletes constraints: so the names are kept before anything can renumber the
  constraints. Writing them never marks the design as changed when it was not (as
  hidden_helpers / opened_look do), and a sketch only looked at leaves the design as it was
  saved (sketch_ui.still_saved): a person who only looked is not asked to save. Names not
  saved then are worked out the same way the next time.
- A formula names a dimension by its name (d6 * 2, parameters.dimension_entries; FreeCAD
  holds Sketch.Constraints[5] and renumbers it); the design is written down in
  docs/fission180/parity/parameters.md.

Never raises; without FreeCAD's window too.
"""

import re

PROP = "Fission180DimensionNames"
DIMENSION_TYPES = {"Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"}
_NUMBERED = re.compile(r"^d(\d+)$")


def fingerprint(sketch, index, ids=None, c=None):
    """What constraint `index` of `sketch` is: its type and the curves it holds (by the
    curves' ids) and the points of them; None when it cannot be read. `c`: that constraint, for one who
    asks for all of them (FreeCAD makes the whole list again each time it is asked for)."""
    try:
        if c is None:
            c = sketch.Constraints[index]
        if ids is None:
            ids = [f.Id for f in sketch.GeometryFacadeList]
        parts = [c.Type]
        for geo, pos in ((c.First, c.FirstPos), (c.Second, c.SecondPos), (c.Third, c.ThirdPos)):
            parts.append("g%d" % ids[geo] if 0 <= geo < len(ids) else "x%d" % geo)
            parts.append(str(int(pos)))
        return "|".join(parts)
    except Exception:
        return None


def _keys(sketch):
    """[(index, key)] of the sketch's dimensions; two dimensions on the same curves (a
    driving one and its reference copy) are told apart by their order (key#2)."""
    out = []
    try:
        ids = [f.Id for f in sketch.GeometryFacadeList]
        seen = {}
        for i, c in enumerate(sketch.Constraints):
            if c.Type not in DIMENSION_TYPES:
                continue
            key = fingerprint(sketch, i, ids, c)
            if key is None:
                continue
            seen[key] = seen.get(key, 0) + 1
            out.append((i, key if seen[key] == 1 else "%s#%d" % (key, seen[key])))
    except Exception:
        return []
    return out


def _stored(sketch):
    """The names kept with the sketch ({key: name}), or None when it never kept any."""
    try:
        if PROP in sketch.PropertiesList:
            return dict(getattr(sketch, PROP))
    except Exception:
        pass
    return None


def _number(name):
    match = _NUMBERED.match(name or "")
    return int(match.group(1)) if match else 0


def _sketches(doc):
    try:
        return [o for o in doc.Objects if o.TypeId.startswith("Sketcher::SketchObject")]
    except Exception:
        return []


def _work_out(sketch, top=0, old=False):
    """({index: name} of every dimension of `sketch`, {key: name} to keep). `top`: the
    highest d-number the design's other sketches use (new dimensions go above it). `old`: a
    sketch of a design saved before names were kept, never kept since: its dimensions keep
    the names they showed (d + place)."""
    stored = _stored(sketch)
    try:
        constraints = list(sketch.Constraints)
    except Exception:
        return {}, stored or {}
    keys = _keys(sketch)
    named = {i: c.Name for i, c in enumerate(constraints) if c.Name}
    kept = dict(stored or {})
    used = set(kept.values()) | set(named.values())
    out, new, taken = {}, [], set()
    for i, key in keys:
        if i in named:
            out[i] = named[i]
            continue
        name = kept.get(key)
        if name and name not in taken:
            out[i] = name
            taken.add(name)
        else:
            new.append((i, key))
    old = old and stored is None and bool(keys)  # (the names it showed before)
    top = max([top] + [_number(n) for n in used])
    reserved = _reserved(sketch.Document) if new else set()
    for i, key in new:
        name = "d%d" % (i + 1)
        if not old or name in used or name in taken:
            top += 1
            name = "d%d" % top
            while name in used or name in taken or name in reserved:
                top += 1
                name = "d%d" % top
        else:
            top = max(top, i + 1)
        out[i] = name
        taken.add(name)
        kept[key] = name
    return out, kept


# -- the design's counter (Fusion gives every model parameter the next d-number, once) -------
# In the design's Meta: the highest d-number of a parameter deleted since (model_names.watch).
# The next number is one more than this and every number in use, so a deleted parameter's
# number is not given again. (Not raised as numbers are given: a name kept inside an undo
# step that is then cancelled goes with it, and is given the same way again.)
COUNTER = "Fission180DimensionTop"


def counter(doc):
    """The highest d-number of a deleted parameter of the design (0 when none)."""
    try:
        return int(doc.Meta.get(COUNTER, "0") or 0)
    except Exception:
        return 0


def bump(doc, top):
    """Raise the design's counter to `top` (never lowers it: a deleted parameter's number is
    not given out again)."""
    try:
        if top > counter(doc):
            meta = dict(doc.Meta)
            meta[COUNTER] = str(int(top))
            doc.Meta = meta
    except Exception:
        pass


def feature_numbers(doc):
    """The d-numbers kept on the design's steps (model_names: an Extrude's distance...)."""
    out = []
    try:
        for obj in doc.Objects:
            if obj.TypeId.startswith("Sketcher::SketchObject") or PROP not in obj.PropertiesList:
                continue
            out.extend(_number(n) for n in dict(getattr(obj, PROP)).values())
    except Exception:
        pass
    return out


def _reserved(doc):
    """The design's user parameter names (a new d-number skips them)."""
    try:
        from . import parameters

        return set(parameters.user_names(doc))
    except Exception:
        return set()


def doc_names(doc):
    """{sketch name: {constraint index: name}} for every sketch of the design: the names
    kept, and for dimensions not kept yet the numbers they will be kept under (the next ones
    of the design, in the timeline's order)."""
    sketches = _sketches(doc)
    top = max([counter(doc)] + feature_numbers(doc))
    for sketch in sketches:
        top = max([top] + [_number(n) for n in (_stored(sketch) or {}).values()])
    out = {}
    for sketch in sketches:
        found = _work_out(sketch, top)[0]
        out[sketch.Name] = found
        top = max([top] + [_number(n) for n in found.values()])
    return out


def _others_top(sketch):
    """The highest d-number the design gave out, or its other sketches and its steps keep."""
    top = 0
    try:
        top = max([counter(sketch.Document)] + feature_numbers(sketch.Document))
        for other in _sketches(sketch.Document):
            if other is not sketch:
                top = max([top] + [_number(n) for n in (_stored(other) or {}).values()])
    except Exception:
        pass
    return top


def _all_kept(sketch):
    """names(sketch) when every dimension has its name (the rest of the design has no say in it
    then), or None. Each curve drawn asked for the names of all 274 sketches of a design."""
    found, kept = _work_out(sketch)
    return found if kept == (_stored(sketch) or {}) else None


def names(sketch):
    """{constraint index: name} of the sketch's dimensions (named, kept, or the name each
    would be kept under now)."""
    try:
        found = _all_kept(sketch)
        if found is not None:
            return found
        return doc_names(sketch.Document).get(sketch.Name, {})
    except Exception:
        return _work_out(sketch)[0]


def name_of(sketch, index):
    """The name of dimension `index` (None for a constraint that is no dimension)."""
    return names(sketch).get(index)


def keep(sketch, old=False, top=None):
    """Keep the names of the dimensions that have none kept yet (see the module's text).
    `old`: the sketch was in the design as it was opened (model_names.keep_all): never kept,
    its dimensions keep the names they showed. `top`: the highest d-number of the rest of
    the design when the caller knows it (_others_top). True when something was written. The
    design is not marked as changed by it. Never raises."""
    try:
        stored = _stored(sketch)
        if stored is not None and _all_kept(sketch) is not None:
            return False
        if top is None:
            top = _others_top(sketch)
        _out, wanted = _work_out(sketch, top, old)
        if stored is not None and wanted == stored:
            return False
        gdoc = _gui_doc(sketch.Document)
        was = bool(gdoc.Modified) if gdoc is not None else True
        if PROP not in sketch.PropertiesList:
            # hidden (4) and an output (8): keeping a name never makes the sketch recompute
            sketch.addProperty("App::PropertyMap", PROP, "Fission180", "Dimension names", 12)
        setattr(sketch, PROP, wanted)
        if gdoc is not None and not was and gdoc.Modified:
            gdoc.Modified = False  # (only looked at: nothing of the design changed)
        return True
    except Exception as exc:
        from . import log

        log("sketch: dimension names not kept: %s" % exc)
        return False


def _gui_doc(doc):
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return None
        import FreeCADGui as Gui

        return Gui.getDocument(doc.Name)
    except Exception:
        return None
