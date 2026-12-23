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


def handles(obj):
    return getattr(obj, "TypeId", "") in STEPS and bool(obj.Base) and obj.Base[0] is not None


def _missing(obj, prop=MISSING):
    try:
        return json.loads(getattr(obj, prop, "") or "[]")
    except Exception:
        return []


def _note(obj, rows, now, whole=None):
    """Remember the missing picks and say so (or stop saying so). `whole`: the records of all of
    them, when these are the first ones missing."""
    whole = json.dumps(whole) if whole else getattr(obj, WHOLE, "")
    for prop, text in (
        (MISSING, json.dumps(rows) if rows else ""),
        (WHOLE, whole if rows else ""),
        (WARNING, None),
    ):
        if prop not in obj.PropertiesList:
            if not rows:
                continue
            # hidden, output, no recompute (as picks' own memory: curves.remember)
            obj.addProperty("App::PropertyString", prop, "Fission180", "Picks that are gone", 28)
        if text is None:
            was = getattr(obj, WARNING)
            if not rows and SAID not in was:
                continue  # (another warning)
            text = ""
            if rows:
                what = STEPS[obj.TypeId] + ("s" if len(rows) + now > 1 else "")
                text = "%d of its %d %s %s %s%s: it goes on with the others. Edit it to pick again." % (
                    len(rows), len(rows) + now, what, "is" if len(rows) == 1 else "are", SAID,
                    _last_at(rows),
                )  # fmt: skip
        if getattr(obj, prop) != text:
            setattr(obj, prop, text)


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


def _remembered(obj, count):
    """The records of all its picks as they were before this compute moved any, or None."""
    from . import picks

    try:
        rows = json.loads(getattr(obj, picks.PICKS, "") or "{}").get("Base") or []
    except Exception:
        return None
    records = [row[2] for row in rows]
    return records if len(records) == count and all(records) else None


def go_on_without(obj, records):
    """Leave out the picks of `obj` that are gone, when others are there. `records`: what is
    remembered of each pick, in order (picks._records), or None. True when some were left out."""
    if not handles(obj) or not records:
        return False
    linked, subs = obj.Base[0], list(obj.Base[1])
    if len(records) != len(subs):
        return False
    lost = [_is_lost(linked, sub) for sub in subs]
    if not any(lost) or all(lost) or any(gone and not rec for gone, rec in zip(lost, records)):
        return False
    kept = [sub for sub, gone in zip(subs, lost) if not gone]
    before = _missing(obj)
    rows = before + [
        [curves._element(sub), rec] for sub, gone, rec in zip(subs, lost, records) if gone
    ]
    obj.Base = (linked, kept)
    _note(obj, rows, len(kept), whole=None if before else _remembered(obj, len(subs)))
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
    linked, subs = obj.Base[0], list(obj.Base[1])
    pool = refind.pool_of(linked.Shape, linked)
    left, back = [], []
    for short, rec in rows:
        found = refind.find_again(pool, rec, {curves._element(s) for s in subs + back})
        if found.name is not None and found.why in (refind.SAME, refind.MADE):
            back.append(found.name)
        else:
            left.append([short, rec])
    if left or any(_is_lost(linked, sub) for sub in subs):
        whole = _all_there(pool, _missing(obj, WHOLE))
        if whole:
            subs, back, left = [], whole, []
    if not back:
        return False
    obj.Base = (linked, subs + back)
    _note(obj, left, len(subs + back))
    return True


def _all_there(pool, records):
    """The names of the elements remembered in `records`, when every one is there for sure."""
    from . import refind

    names = []
    for rec in records:
        found = refind.find_again(pool, rec, names)
        if found.name is None or found.why not in (refind.SAME, refind.MADE):
            return []
        names.append(found.name)
    return names


def take_pieces(obj, records):
    """A pick of `obj` that is several pieces now: all of them, when it had every piece there was.
    True when some were added."""
    from . import refind

    if not handles(obj) or not records:
        return False
    linked, subs = obj.Base[0], list(obj.Base[1])
    names = [curves._element(sub) for sub in subs]
    pool = refind.pool_of(linked.Shape, linked)
    more = []
    for name, rec in zip(names, records):
        if not (rec and refind.origins_of(rec) and rec.get("mc")) or not name.startswith(rec["k"]):
            continue
        if pool.origins(rec["k"], int(name[len(rec["k"]) :])) != refind.origins_of(rec):
            continue  # (another element by now)
        there = refind.pieces(pool, rec, name)
        if sum(one in there for one in names) != rec["mc"]:
            continue  # (it had only some of the pieces: the others were left out on purpose)
        more += [one for one in there if one not in names and one not in more]
    if not more:
        return False
    obj.Base = (linked, subs + more)
    log("%s: %s too (cut in pieces by an earlier step)" % (obj.Label, ", ".join(more)))
    return True
