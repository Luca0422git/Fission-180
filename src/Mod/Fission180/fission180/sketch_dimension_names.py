# SPDX-License-Identifier: LGPL-2.1-or-later
"""The names of a sketch's dimensions (d5, d6, ...) as Change Parameters lists them, kept for
good, as Fusion keeps its d-names.

Change Parameters named an unnamed dimension after its place in the sketch's constraint list
("d%d" % (index + 1)): when a constraint before it was deleted, d6 became d5 (2026-12-18).
FreeCAD has no lasting id for a constraint, so each dimension's name is kept in a hidden
property of the sketch (saved with it), against what the dimension is: its type and the
curves it holds, by the curves' own ids (which stay when curves before them go), the same
fingerprint Favorites use for a starred dimension.

- A dimension the person named (FreeCAD's constraint Name, "Width = 12") keeps that name.
- A sketch whose names were never kept (made before this, or not looked at yet) gets the
  names it showed until now (d + its place + 1), so nothing anyone saw, or a formula and a
  favourite used, is renamed; from then on a new dimension gets the next number after the
  highest one used, and a deleted dimension's number is not given out again.
- A dimension made again on the same curves (or brought back by undo) gets its old name
  back: it is found by what it is (Fusion would number it anew; **Guess** that this is
  fine, an undo must bring the old name back anyway).
- keep() writes the names of dimensions that have none yet. It runs when a sketch is opened
  for editing and after each change there (sketch_mode), when Change Parameters lists the
  dimensions (parameters.model_parameters) and before the AI deletes constraints: so the
  names are kept before anything can renumber the constraints.

Never raises; without FreeCAD's window too.
"""

import re

PROP = "Fission180DimensionNames"
DIMENSION_TYPES = {"Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"}
_NUMBERED = re.compile(r"^d(\d+)$")


def fingerprint(sketch, index, ids=None):
    """What constraint `index` of `sketch` is: its type and the curves it holds (by the
    curves' ids) and the points of them; None when it cannot be read."""
    try:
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
            key = fingerprint(sketch, i, ids)
            if key is None:
                continue
            seen[key] = seen.get(key, 0) + 1
            out.append((i, key if seen[key] == 1 else "%s#%d" % (key, seen[key])))
    except Exception:
        return []
    return out


def _stored(sketch):
    try:
        if PROP in sketch.PropertiesList:
            return dict(getattr(sketch, PROP))
    except Exception:
        pass
    return {}


def _work_out(sketch):
    """({index: name} of every dimension, {key: name} to keep)."""
    stored = _stored(sketch)
    try:
        constraints = list(sketch.Constraints)
    except Exception:
        return {}, stored
    keys = _keys(sketch)
    named = {i: c.Name for i, c in enumerate(constraints) if c.Name}
    used = set(stored.values()) | set(named.values())
    out, keep, new = {}, dict(stored), []
    taken = set()
    for i, key in keys:
        if i in named:
            out[i] = named[i]
            continue
        name = stored.get(key)
        if name and name not in taken:
            out[i] = name
            taken.add(name)
        else:
            new.append((i, key))
    numbers = [int(m.group(1)) for m in (_NUMBERED.match(n or "") for n in used) if m]
    fresh = not stored  # (never kept: the names shown until now, by place)
    top = max(numbers) if numbers else 0
    for i, key in new:
        name = "d%d" % (i + 1)
        if not fresh or name in used or name in taken:
            top += 1
            name = "d%d" % top
            while name in used or name in taken:
                top += 1
                name = "d%d" % top
        else:
            top = max(top, i + 1)
        out[i] = name
        taken.add(name)
        keep[key] = name
    return out, keep


def names(sketch):
    """{constraint index: name} of the sketch's dimensions (named, kept, or the name each
    would be kept under now)."""
    return _work_out(sketch)[0]


def name_of(sketch, index):
    """The name of dimension `index` (None for a constraint that is no dimension)."""
    return names(sketch).get(index)


def keep(sketch):
    """Keep the names of the dimensions that have none kept yet (see the module's text).
    True when something was written. Never raises."""
    try:
        _out, wanted = _work_out(sketch)
        if wanted == _stored(sketch):
            return False
        if PROP not in sketch.PropertiesList:
            # hidden (4) and an output (8): keeping a name never makes the sketch recompute
            sketch.addProperty("App::PropertyMap", PROP, "Fission180", "Dimension names", 12)
        setattr(sketch, PROP, wanted)
        return True
    except Exception as exc:
        from . import log

        log("sketch: dimension names not kept: %s" % exc)
        return False
