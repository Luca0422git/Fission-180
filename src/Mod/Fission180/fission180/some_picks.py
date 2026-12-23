# SPDX-License-Identifier: LGPL-2.1-or-later
"""A fillet, chamfer, shell or draft of several edges or faces when an earlier step changes how
many of them there are, as Fusion does it. No GUI code (picks.py calls it).

  * One of several is gone (its corner was cut off the sketch): the step goes on with the others
    and warns, in yellow. FreeCAD failed the whole step over it, and what was built on its rounds
    went red too. Autodesk (Debugging Your Fusion 360 Design): a warning is a failure "not severe
    enough to prevent that feature from computing some result". The missing one is remembered:
    when it is back (Undo of nothing: the sketch put back, a step switched on again), it is picked
    again. A step whose every pick is gone stays red. When every pick it had before the first one
    went is there again, it has those: on the way there and back (six corners, three, six again)
    the others had moved to other corners (2026-12-23).
  * One was cut in pieces (a slot across a bevelled edge): the step takes all of them, when it
    had all of it before (Design.findEntityByToken: a split face is all its pieces).

The same for Fission 180's own fillets and chamfers with sets (fillet_sets.py), set by set: a set
that lost every edge stays, empty, until one is back. Not for a set whose edges depend on each other
(a Variable or Asymmetric one: its radius points and its Distance 1 count from the first edge) unless
all of that set went, nor for a Rule or Full Round Fillet: those are red, as before.
"""

import json

from . import curves, log

MISSING = "Fission180MissingPicks"
WHOLE = "Fission180WholePicks"  # the records of all its picks before the first one went
WARNING = "Fission180Warning"  # (timeline_ops.WARNING)
SAID = "no longer there"
STEPS = {
    "PartDesign::Fillet": "edge",
    "PartDesign::Chamfer": "edge",
    "PartDesign::Draft": "face",
    "PartDesign::Thickness": "face",
}


def prop(obj):
    """The property with the picks of a step that goes on without some of them, else None."""
    if getattr(obj, "TypeId", "") in STEPS:
        return "Base"
    from . import fillet_sets

    if not fillet_sets.is_sets(obj) or _settings(obj).get("mode", "fillet") != "fillet":
        return None
    return "Picks"


def handles(obj):
    name = prop(obj)
    link = getattr(obj, name) if name else None
    return bool(link) and link[0] is not None


def _settings(obj):
    """The settings of a fillet or chamfer with sets, or None for FreeCAD's own steps."""
    from . import fillet_core, fillet_sets

    if not fillet_sets.is_sets(obj):
        return None
    return fillet_core.loads(getattr(obj, fillet_sets.SPEC, ""), fillet_sets.kind_of(obj))


def _groups(obj):
    """Its picks, set by set (FreeCAD's own steps have one)."""
    from . import fillet_core

    subs, spec = list(getattr(obj, prop(obj))[1]), _settings(obj)
    return [subs] if spec is None else fillet_core.split_refs(spec, subs)


def _put(obj, groups):
    """Its picks are these now, set by set."""
    from . import fillet_core, fillet_sets

    subs, counts = fillet_core.join_refs(groups)
    spec = _settings(obj)
    if spec is not None:
        for row, count in zip(spec["sets"], counts):
            row["count"] = count
        setattr(obj, fillet_sets.SPEC, fillet_core.dumps(spec))
    setattr(obj, prop(obj), (getattr(obj, prop(obj))[0], subs))


def _whole_only(obj):
    """The numbers of the sets that go or come back with all their picks: the first of them says how
    the others are meant."""
    spec = _settings(obj)
    return {
        i
        for i, row in enumerate(spec["sets"] if spec else ())
        if row.get("radius_type") in ("variable", "asymmetric")
    }


def _missing(obj):
    """[[name it had, record, number of its set]] of the picks that are gone."""
    try:
        rows = json.loads(getattr(obj, MISSING, "") or "[]")
        return [[row[0], row[1], row[2] if len(row) > 2 else 0] for row in rows]
    except Exception:
        return []


def _note(obj, rows, now, whole=None):
    """Remember the missing picks and say so (or stop saying so). `whole`: the records of all of
    them, set by set, when these are the first ones missing."""
    whole = json.dumps(whole) if whole else getattr(obj, WHOLE, "")
    for name, text in (
        (MISSING, json.dumps(rows) if rows else ""),
        (WHOLE, whole if rows else ""),
        (WARNING, None),
    ):
        if name not in obj.PropertiesList:
            if not rows:
                continue
            # hidden, output, no recompute (as picks' own memory: curves.remember)
            obj.addProperty("App::PropertyString", name, "Fission180", "Picks that are gone", 28)
        if text is None:
            was = getattr(obj, WARNING)
            if not rows and SAID not in was:
                continue  # (another warning)
            text = ""
            if rows:
                what = STEPS.get(obj.TypeId, "edge") + ("s" if len(rows) + now > 1 else "")
                text = "%d of its %d %s %s %s%s: it goes on with the others. Edit it to pick again." % (
                    len(rows), len(rows) + now, what, "is" if len(rows) == 1 else "are", SAID,
                    _last_at(rows),
                )  # fmt: skip
        if getattr(obj, name) != text:
            setattr(obj, name, text)


def _last_at(rows):
    """ " (last at (0, 50, 5))": where the missing picks were, up to three."""
    try:
        spots = ["(%s)" % ", ".join("%.6g" % (round(v, 3) + 0.0) for v in r[1]["c"]) for r in rows]
        return " (last at %s)" % " and ".join(spots[:3])
    except Exception:
        return ""


def forget(obj):
    """The person picked anew (blend.set_refs): what was missing no longer counts."""
    if getattr(obj, MISSING, ""):
        _note(obj, [], 0)


def _is_lost(linked, sub):
    return sub.startswith("?") or not curves._exists(linked, curves._element(sub))


def taken_over(new, old):
    """`new` was put in the place of `old`, with the picks `old` had: what those miss too."""
    rows = _missing(old)
    if rows and handles(new):
        _note(new, rows, len(getattr(new, prop(new))[1]), whole=_whole(old))


def _whole(obj):
    """The records of all its picks before the first one went, set by set, or []."""
    try:
        whole = json.loads(getattr(obj, WHOLE, "") or "[]")
        return whole if all(isinstance(group, list) for group in whole) else []
    except Exception:
        return []


def _remembered(obj, groups):
    """The records of all its picks as they were before this compute moved any, set by set, or None."""
    from . import picks

    try:
        rows = json.loads(getattr(obj, picks.PICKS, "") or "{}").get(prop(obj)) or []
    except Exception:
        return None
    records = [row[2] for row in rows]
    return _like(groups, records) if all(records) else None


def _like(groups, flat):
    """`flat` cut into groups as long as `groups`, or None when it has another length."""
    if len(flat) != sum(len(group) for group in groups):
        return None
    rest = iter(flat)
    return [[next(rest) for _ in group] for group in groups]


def go_on_without(obj, records):
    """Leave out the picks of `obj` that are gone, when others are there. `records`: what is
    remembered of each pick, in order (picks._records), or None. True when some were left out."""
    if not handles(obj) or not records:
        return False
    linked, groups = getattr(obj, prop(obj))[0], _groups(obj)
    known = _like(groups, records)
    if known is None or len(records) != len(getattr(obj, prop(obj))[1]):
        return False
    before = _missing(obj)
    rows, kept, whole_only = list(before), [], _whole_only(obj)
    for i, (subs, recs) in enumerate(zip(groups, known)):
        lost = [_is_lost(linked, sub) for sub in subs]
        if any(gone and not rec for gone, rec in zip(lost, recs)):
            return False
        if i in whole_only and any(lost) and not all(lost):
            return False
        kept.append([sub for sub, gone in zip(subs, lost) if not gone])
        rows += [[curves._element(s), rec, i] for s, gone, rec in zip(subs, lost, recs) if gone]
    count = sum(len(group) for group in kept)
    if len(rows) == len(before) or not count:
        return False
    whole = None if before else _remembered(obj, groups)
    _put(obj, kept)
    _note(obj, rows, count, whole=whole)
    log("%s: %s" % (obj.Label, getattr(obj, WARNING)))
    return True


def bring_back(obj):
    """Pick the missing ones again that are there again. True when one was."""
    from . import refind

    if not handles(obj):
        return False
    rows = _missing(obj)
    if not rows:
        return False
    (linked, now), groups = getattr(obj, prop(obj)), _groups(obj)
    subs = [sub for group in groups for sub in group]
    if max(row[2] for row in rows) >= len(groups) or len(subs) != len(now):
        return False
    pool = refind.pool_of(linked.Shape, linked)
    left, back = [], []
    for short, rec, at in rows:
        found = refind.find_again(pool, rec, {curves._element(s) for s in subs + [b[0] for b in back]})
        if found.name is not None and found.why in (refind.SAME, refind.MADE):
            back.append((found.name, short, rec, at))
        else:
            left.append([short, rec, at])
    whole_only = _whole_only(obj) & {row[2] for row in left}  # (not all of such a set are there)
    left += [[short, rec, at] for _name, short, rec, at in back if at in whole_only]
    back = [one for one in back if one[3] not in whole_only]
    if left or any(_is_lost(linked, sub) for sub in subs):
        whole = _all_there(pool, _whole(obj))
        if len(whole) == len(groups):
            _put(obj, whole)
            _note(obj, [], 0)
            return True
    if not back:
        return False
    for name, _short, _rec, at in back:
        groups[at].append(name)
    _put(obj, groups)
    _note(obj, left, len(subs + back))
    return True


def _all_there(pool, groups):
    """The names of the elements remembered in `groups`, set by set, when every one is there for sure,
    else []."""
    from . import refind

    names = []
    for rec in (rec for group in groups for rec in group):
        found = refind.find_again(pool, rec, names)
        if found.name is None or found.why not in (refind.SAME, refind.MADE):
            return []
        names.append(found.name)
    return _like(groups, names) if names else []


def take_pieces(obj, records):
    """A pick of `obj` that is several pieces now: all of them, when it had every piece there was.
    True when some were added. (Not for a Variable set: its radius points are on the one edge.)"""
    from . import refind

    if not handles(obj) or not records:
        return False
    linked, groups = getattr(obj, prop(obj))[0], _groups(obj)
    known, spec = _like(groups, records), _settings(obj)
    if known is None:
        return False
    names = [curves._element(sub) for group in groups for sub in group]
    pool = refind.pool_of(linked.Shape, linked)
    more = []
    for i, (group, recs) in enumerate(zip(groups, known)):
        if spec and spec["sets"][i].get("radius_type") == "variable":
            continue
        for name, rec in zip([curves._element(sub) for sub in group], recs):
            if not (rec and refind.origins_of(rec) and rec.get("mc")):
                continue
            if not name.startswith(rec["k"]):
                continue
            if pool.origins(rec["k"], int(name[len(rec["k"]) :])) != refind.origins_of(rec):
                continue  # (another element by now)
            there = refind.pieces(pool, rec, name)
            if sum(one in there for one in names) != rec["mc"]:
                continue  # (it had only some of the pieces: the others were left out on purpose)
            new = [one for one in there if one not in names and one not in more]
            more += new
            group += new
    if not more:
        return False
    _put(obj, groups)
    log("%s: %s too (cut in pieces by an earlier step)" % (obj.Label, ", ".join(more)))
    return True
