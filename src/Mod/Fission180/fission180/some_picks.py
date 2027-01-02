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
    had all of it before (Design.findEntityByToken: a split face is all its pieces). Whole again (the
    slot was made shorter), it is one pick again. A Variable set
    does not (which radii would the pieces have?): it warns that it rounds only one of them.

The same for Fission 180's own shells and drafts, and for its fillets and chamfers with sets
(fillet_sets.py), set by set: a set that lost every edge stays, empty, until one is back. In a
Variable or Asymmetric set the first edge says how the others are meant (where the radii begin,
which side Distance 1 is on): the others keep what they had (`was` and `here` of the set:
fillet_core.py). Not when a face was picked for such a set, nor for a Rule or Full Round Fillet:
those are red, as before.
"""

import json

from . import curves, log
from .i18n import tjoin, tr, trn

MISSING = "Fission180MissingPicks"
WHOLE = "Fission180WholePicks"  # the records of all its picks before the first one went
WARNING = "Fission180Warning"  # (timeline_ops.WARNING)
# (what the warnings of _goes_on and CUT_EDGE are known by; a design keeps their English)
SAID = "no longer there"  # no-tr
CUT = "is cut in pieces by an earlier step"  # no-tr
CUT_START = "An edge of its"  # no-tr
STEPS = {
    "PartDesign::Fillet": "edge",
    "PartDesign::Chamfer": "edge",
    "PartDesign::Draft": "face",
    "PartDesign::Thickness": "face",
}
OWN = "PartDesign::FeaturePython"  # (Fission 180's own: a fillet or chamfer with sets, a shell, a draft)
OWN_FACES = ("Shell", "Draft")  # (shelling.KIND, drafting.KIND)
# {kind of a step of ours: its links that read a lost pick by the number it had, "?Face14"}
BY_NUMBER = {
    "Shell": ("Faces",),
    "Draft": ("Faces",),
    "ShellFollower": ("Faces",),  # (the same shell or draft in a second body)
    "DraftFollower": ("Faces",),
    "Rip": ("Face", "Edge", "Point1", "Point2"),
    "Lip": ("Edges", "RimFace"),
    "Unfold": ("Stationary", "Bends"),
    "Scale": ("Point",),
}
LOOKED = set()  # {(design, step of BY_NUMBER)} that lost a pick since the design was opened, which was looked for


def prop(obj):
    """The property with the picks of a step that goes on without some of them, else None."""
    if getattr(obj, "TypeId", "") in STEPS:
        return "Base"
    if getattr(obj, "TypeId", "") != OWN:
        return None
    from . import bodies, fillet_sets

    if bodies.kind(obj) in OWN_FACES:
        return "Faces"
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


def _put(obj, groups, here=()):
    """Its picks are these now, set by set. `here`: {number of a set: which of its picks those are, of
    the ones it was made with} of the sets that miss some; the others have all of theirs."""
    from . import fillet_core, fillet_sets

    subs, counts = fillet_core.join_refs(groups)
    spec = _settings(obj)
    if spec is not None:
        for i, (row, count) in enumerate(zip(spec["sets"], counts)):
            row["count"] = count
            was = row.pop("was", None) or _as_built(obj).get(str(i))
            row.pop("here", None)
            if was and i in here and i in _in_order_of_first(obj):
                row["was"], row["here"] = was, here[i]
        setattr(obj, fillet_sets.SPEC, fillet_core.dumps(spec))
    setattr(obj, prop(obj), (getattr(obj, prop(obj))[0], subs))


def _in_order_of_first(obj):
    """The numbers of the sets whose first edge says how the others are meant."""
    spec = _settings(obj)
    return {
        i
        for i, row in enumerate(spec["sets"] if spec else ())
        if row.get("radius_type") in ("variable", "asymmetric")
    }


def _as_built(obj):
    """What the sets of the step remember of themselves (fillet_sets.set_notes)."""
    from . import fillet_sets

    try:
        return json.loads(getattr(obj, fillet_sets.WHOLE_SETS, "") or "{}")
    except Exception:
        return {}


def _can_go_on(obj, i, count):
    """True when set `i`, of `count` picks now, can go on without some of them."""
    spec = _settings(obj)
    if spec is None or i not in _in_order_of_first(obj):
        return True
    row = spec["sets"][i]
    if row.get("was"):
        return len(row.get("here") or ()) == count
    note = _as_built(obj).get(str(i)) or {}
    return len(note.get("picks" if row["radius_type"] == "variable" else "sides") or ()) == count


def _places(obj, i, count, gone):
    """The places of the `count` picks set `i` has among those it was made with, `gone`: those missing."""
    spec = _settings(obj)
    here = (spec["sets"][i].get("here") if spec else None) or ()
    if len(here) == count and count:
        return list(here)
    return [k for k in range(count + len(gone)) if k not in gone][:count]


def _missing(obj):
    """[[name it had, record, number of its set, its place there]] of the picks that are gone."""
    try:
        rows = json.loads(getattr(obj, MISSING, "") or "[]")
        # (noted before sets and places were: they come back at the end)
        return [list(row[:4]) + [0, 10000 + k][len(row) - 2 :] for k, row in enumerate(rows)]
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
            obj.addProperty("App::PropertyString", name, "Fission180", "Picks that are gone", 28)  # no-tr
        if text is None:
            was = getattr(obj, WARNING)
            if not rows and SAID not in was:
                continue  # (another warning)
            text = was[was.rfind(CUT_START) :] if CUT in was else ""
            if rows:
                faces = prop(obj) == "Faces" or STEPS.get(obj.TypeId) == "face"
                said = _goes_on(faces, len(rows), len(rows) + now, _last_at(rows))
                text = tjoin(" ", [said, text]) if text else said
        if getattr(obj, name) != text:
            setattr(obj, name, text)


def _goes_on(faces, n, count, places):
    """The warning of a step that misses `n` of its `count` faces or edges (one is there at least)."""
    # fmt: off
    if faces and places:
        return trn("{n} of its {count} faces is no longer there (last at {places}): it goes on with the others. Edit it to pick again.",
                   "{n} of its {count} faces are no longer there (last at {places}): it goes on with the others. Edit it to pick again.",
                   n, count=count, places=places)
    if faces:
        return trn("{n} of its {count} faces is no longer there: it goes on with the others. Edit it to pick again.",
                   "{n} of its {count} faces are no longer there: it goes on with the others. Edit it to pick again.",
                   n, count=count)
    if places:
        return trn("{n} of its {count} edges is no longer there (last at {places}): it goes on with the others. Edit it to pick again.",
                   "{n} of its {count} edges are no longer there (last at {places}): it goes on with the others. Edit it to pick again.",
                   n, count=count, places=places)
    return trn("{n} of its {count} edges is no longer there: it goes on with the others. Edit it to pick again.",
               "{n} of its {count} edges are no longer there: it goes on with the others. Edit it to pick again.",
               n, count=count)
    # fmt: on


def _last_at(rows):
    """ "(0, 50, 5)": where the missing picks were, up to three."""
    try:
        spots = ["(%s)" % ", ".join("%.6g" % (round(v, 3) + 0.0) for v in r[1]["c"]) for r in rows]
        return tjoin(tr(" and ", about="between the names of a list"), spots[:3])
    except Exception:
        return ""


def by_number(obj, name):
    """These steps of ours went by the number of a pick FreeCAD had lost ("?Face14") until 0.1.0-beta.7.1: right where
    the sketch was drawn anew with as many curves, another face where not."""
    from . import bodies

    return getattr(obj, "TypeId", "") == OWN and name in BY_NUMBER.get(bodies.kind(obj), ())


def _lost_ones(obj, name):
    """[(place in the list, linked object, element)] of the picks `name` of `obj` that are lost."""
    subs = [(linked, sub) for linked, subs in curves._items(getattr(obj, name, None)) for sub in subs]
    return [(k, linked, curves._element(sub)) for k, (linked, sub) in enumerate(subs) if sub.startswith("?")]


def lost_picks(obj, name):
    """What the picks `name` of a step of BY_NUMBER were called that it has lost. One is by its number ("?Face14") only
    when that is surely it (refind.still_it), or when nothing was ever noted of it: a design of before that. Of two
    drawn anew that are both like it the number tells which only while that was so in the file (not LOOKED)."""
    from . import picks, refind

    lost = _lost_ones(obj, name)
    if not lost or not getattr(obj, picks.PICKS, ""):
        return []
    nearest = (obj.Document.Name, obj.Name) in LOOKED or "Invalid" in obj.State
    records = picks._records(obj, each=True).get(name) or []
    gone = []
    for k, linked, short in lost:
        rec = records[k] if k < len(records) else None
        if not rec or not refind.still_it(refind.pool_of(linked.Shape, linked), short, rec, nearest):
            gone.append(short)
    return gone


def lost_pick(obj, *names):
    """The first of lost_picks in the links `names` of `obj`, or None."""
    return next((gone for name in names for gone in lost_picks(obj, name)), None)


def name_by_number(obj):
    """The part under a step of BY_NUMBER is about to get a new shape. A lost pick ("?Face14") of a step that is all
    right came with a design of before 0.1.0-beta.7.2, and the part is still the one it was computed with by that
    number: it has its name again from now on, if that face is like the one noted. True when one has."""
    from . import bodies

    if getattr(obj, "TypeId", "") != OWN or "Invalid" in obj.State:
        return False
    named = False
    for name in BY_NUMBER.get(bodies.kind(obj), ()):
        lost = _lost_ones(obj, name)
        if not lost or not all(curves._exists(linked, short) for _k, linked, short in lost) or lost_picks(obj, name):
            continue
        rows = [(linked, [s.lstrip("?") for s in subs]) for linked, subs in curves._items(getattr(obj, name))]
        setattr(obj, name, rows[0] if curves._single(getattr(obj, name)) else rows)
        log("%s: what it had lost the name of has one again (%s)" % (obj.Label, name))
        named = True
    return named


def forget(obj):
    """The person picked anew (blend.set_refs): what was missing no longer counts."""
    LOOKED.discard((obj.Document.Name, obj.Name))
    if CUT in getattr(obj, WARNING, ""):
        setattr(obj, WARNING, "")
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


def note_every_piece(obj, name, rows, before=()):
    """`rows` ([[object, element, record], ...], what `obj` is about to remember of its picks `name`): "al" in
    the record of a piece of an edge or face that was cut, when the step (the set) has every piece of it.
    Only those go on to the whole one when it is whole again (refind._whole_again). A step on one of two
    pieces took the whole one too, without a word, and was on the other piece once it was cut again
    (2026-12-23). A Variable set that had the whole edge (`before`: the rows until now) and is on one piece
    of it since an earlier step cut it (say_cut) goes on to it as well."""
    from . import refind

    if not any(row[2] and (row[2].get("mc") or 1) > 1 for row in rows):
        return
    if not handles(obj) or prop(obj) != name:
        return

    def origin(rec):
        return rec["k"], refind.origins_of(rec)

    whole = []  # (what a Variable set had in one piece until an earlier step cut it)
    if CUT in getattr(obj, WARNING, ""):
        had = [row[2] for row in before if row[2]]
        whole = [origin(rec) for rec in had if rec.get("mc") == 1 or rec.get("al")]
    groups = _like(_groups(obj), [row[2] for row in rows]) or ()
    for row, recs in zip((_settings(obj) or {}).get("sets") or [{}] * len(groups), groups):
        made = [origin(rec) for rec in recs if rec]
        for rec in recs:
            if not rec or (rec.get("mc") or 1) < 2:
                continue
            kept = row.get("radius_type") == "variable" and origin(rec) in whole
            if kept or made.count(origin(rec)) == rec["mc"]:
                rec["al"] = 1


def _one_again(linked, groups, known):
    """The lost picks that are a part of another pick now: an edge that was cut in two is whole again."""
    from . import refind

    subs = [(s, r) for group, recs in zip(groups, known) for s, r in zip(group, recs)]
    names = {curves._element(s) for s, _rec in subs if not _is_lost(linked, s)}
    lost = [(s, r) for s, r in subs if r and (r.get("mc") or 1) > 1 and _is_lost(linked, s)]
    if not lost:
        return set()
    pool = refind.pool_of(linked.Shape, linked)
    scale = refind._scale(pool.box())
    return {s for s, rec in lost if refind._whole_again(pool, rec["k"], rec, scale) in names}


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
    rows, kept, here = list(before), [], {}
    one_again, every = _one_again(linked, groups, known), groups
    if one_again:  # (pieces that are part of another pick now)
        known = [
            [r for s, r in zip(subs, recs) if s not in one_again]
            for subs, recs in zip(groups, known)
        ]
        groups = [[s for s in subs if s not in one_again] for subs in groups]
    for i, (subs, recs) in enumerate(zip(groups, known)):
        lost = [_is_lost(linked, sub) for sub in subs]
        if any(gone and not rec for gone, rec in zip(lost, recs)):
            return False
        if any(lost) and not all(lost) and not _can_go_on(obj, i, len(subs)):
            return False
        places = _places(obj, i, len(subs), {row[3] for row in before if row[2] == i})
        kept.append([sub for sub, gone in zip(subs, lost) if not gone])
        rows += [
            [curves._element(sub), rec, i, place]
            for sub, gone, rec, place in zip(subs, lost, recs, places)
            if gone
        ]
        if any(row[2] == i for row in rows):
            here[i] = [place for place, gone in zip(places, lost) if not gone]
    count = sum(len(group) for group in kept)
    if not count or (len(rows) == len(before) and not one_again):
        return False
    whole = None if before else _remembered(obj, every)
    _put(obj, kept, here)
    if one_again:
        log("%s: %s in one piece again" % (obj.Label, ", ".join(sorted(one_again))))
    if len(rows) == len(before):
        return True
    _note(obj, rows, count, whole=whole)
    log("%s: %s" % (obj.Label, getattr(obj, WARNING)))
    return True


def bring_back(obj):
    """Pick the missing ones again that are there again. True when one was."""
    from . import pattern_copies, refind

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
    for row in rows:
        taken = {curves._element(s) for s in [s for s in subs if not _is_lost(linked, s)] + [b[0] for b in back]}
        found = pattern_copies.find_again(linked, pool, row[1], taken)
        if found.name is not None and found.why in (refind.SAME, refind.MADE):
            back.append((found.name, row))
        else:
            left.append(row)
    if left or any(_is_lost(linked, sub) for sub in subs):
        whole = _all_there(linked, pool, _whole(obj))
        if len(whole) == len(groups):
            _put(obj, whole)
            _note(obj, [], 0)
            return True
    if not back:
        return False
    here = {}
    for i, group in enumerate(groups):
        mine = [row for row in rows if row[2] == i]
        there = list(zip(_places(obj, i, len(group), {row[3] for row in mine}), group))
        there = sorted(there + [(row[3], name) for name, row in back if row[2] == i])
        groups[i] = [name for _place, name in there]
        if any(row[2] == i for row in left):
            here[i] = [place for place, _name in there]
    _put(obj, groups, here)
    _note(obj, left, len(subs + back))
    return True


def _all_there(linked, pool, groups):
    """The names of the elements remembered in `groups`, set by set, when every one is there for sure,
    else []."""
    from . import pattern_copies, refind

    names = []
    for rec in (rec for group in groups for rec in group):
        found = pattern_copies.find_again(linked, pool, rec, names)
        if found.name is None or found.why not in (refind.SAME, refind.MADE):
            return []
        names.append(found.name)
    return _like(groups, names) if names else []


def every_piece(obj, records):
    """A pick of `obj` is gone, and it had every piece there was of the face or edge that this was one of: it takes every
    piece there is now. True when there are others than before. (A block with a groove across its top, both halves of the
    top open in a Shell: made thinner until a hole through its sides broke out of the top, one half was in three pieces at
    another height, FreeCAD knew none of them by name, and the Shell kept only the other half open. Random parts,
    2026-12-31.) Not for a set whose first edge says how the others are meant."""
    from . import pattern_copies, refind

    if not handles(obj) or not records:
        return False
    linked, groups = getattr(obj, prop(obj))[0], _groups(obj)
    known, spec = _like(groups, records), _settings(obj)
    if known is None:
        return False
    pool, changed = refind.pool_of(linked.Shape, linked), False
    for i, (group, recs) in enumerate(zip(groups, known)):
        row = spec["sets"][i] if spec else {}
        if row.get("was") or row.get("radius_type") == "variable":
            continue
        for rec in [rec for sub, rec in zip(group, recs) if rec and _is_lost(linked, sub)]:
            made = refind.origins_of(rec)
            same = [at for at, one in enumerate(recs) if one and one["k"] == rec["k"] and refind.origins_of(one) == made]
            if not made or rec.get("cp") or not (rec.get("al") or len(same) == rec.get("mc")):
                continue
            there = refind.every_piece(pool, rec)
            if len(there) == 1 and rec.get("mc") == 1:
                continue  # (it never was in pieces: refind had this one before it, and said that it is another)
            if not all(pattern_copies.on_its_copy(linked, one, rec) for one in there):
                continue  # (a pattern's copies are made by the same curves: a chamfer went on to the next hole)
            # (a lost pick's number is no name: the top in one piece again had the number one of its halves had had, and
            # the Shell that opened both was red. Part 22/330, 2027-01-01)
            if not set(there) - {curves._element(sub) for sub in group if not _is_lost(linked, sub)}:
                continue
            group[:] = [
                sub
                for at, sub in enumerate(group)
                if at not in same and (_is_lost(linked, sub) or curves._element(sub) not in there)
            ] + there
            changed = True
            break  # (`recs` are no longer in the order of `group`; the next one is looked at in the next round)
    if not changed:
        return False
    _put(obj, groups)
    log("%s: every piece of what it had picked (cut in other pieces by an earlier step)" % obj.Label)
    return True


def _new_pieces(pool, name, rec, names):
    """The pieces of pick `name` (`rec`: what is remembered of it) that are not among the picks `names`;
    and whether the step had every piece before (else the others were left out on purpose)."""
    from . import refind

    if not (rec and refind.origins_of(rec) and rec.get("mc") and name.startswith(rec["k"])):
        return [], False
    if pool.origins(rec["k"], int(name[len(rec["k"]) :])) != refind.origins_of(rec):
        return [], False  # (another element by now)
    there = refind.pieces(pool, rec, name)
    had_all = sum(one in there for one in names) == rec["mc"]
    return [one for one in there if one not in names], had_all


def say_cut(obj, records):
    """Warn while an edge of a Variable set is in several pieces of which the set has only some, from
    when an earlier step cut it (not when they were picked that way)."""
    from . import refind

    spec = _settings(obj) if handles(obj) else None
    if spec is None or "variable" not in [row.get("radius_type") for row in spec["sets"]]:
        return
    linked, groups, was = getattr(obj, prop(obj))[0], _groups(obj), getattr(obj, WARNING, "")
    known = _like(groups, records or [])
    if known is None:
        return
    names = [curves._element(sub) for group in groups for sub in group]
    pool, cut = refind.pool_of(linked.Shape, linked), False
    for row, group, recs in zip(spec["sets"], groups, known):
        if row.get("radius_type") != "variable":
            continue
        for sub, rec in zip(group, recs):
            new, had_all = _new_pieces(pool, curves._element(sub), rec, names)
            cut = cut or bool(new and (had_all or CUT in was))
    if cut == (CUT in was) or (was and SAID not in was and CUT not in was):
        return  # (nothing new, or another warning is there)
    text = was[: was.rfind(CUT_START)].strip() if not cut else was
    if cut:
        told = tr(
            "An edge of its Variable set is cut in pieces by an earlier step: only one piece of it is round, with "
            "the radii of the whole edge along that piece. Edit it to pick the other pieces too."
        )
        text = (was + " " + told).strip()
        log("%s: %s" % (obj.Label, told))
    if WARNING not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", WARNING, "Fission180", "Picks that are gone", 28)  # no-tr
    setattr(obj, WARNING, text)


def take_pieces(obj, records):
    """A pick of `obj` that is several pieces now: all of them, when it had every piece there was.
    True when some were added. (Not for a Variable set: say_cut.)"""
    from . import refind

    if not handles(obj) or not records:
        return False
    linked, groups = getattr(obj, prop(obj))[0], _groups(obj)
    known, spec = _like(groups, records), _settings(obj)
    if known is None:
        return False
    names = [curves._element(sub) for group in groups for sub in group]
    pool = refind.pool_of(linked.Shape, linked)
    more, here = [], {}
    for i, (group, recs) in enumerate(zip(groups, known)):
        row = spec["sets"][i] if spec else {}
        if row.get("was"):
            here[i] = list(row["here"])
        if row.get("radius_type") == "variable":
            continue
        for at, (name, rec) in enumerate(list(zip([curves._element(sub) for sub in group], recs))):
            new, had_all = _new_pieces(pool, name, rec, names)
            new = [one for one in new if had_all and one not in more]
            more += new
            group += new
            if i in here:  # (each piece as the edge it was a piece of)
                here[i] += [here[i][at]] * len(new)
    if not more:
        return False
    _put(obj, groups, here)
    log("%s: %s too (cut in pieces by an earlier step)" % (obj.Label, ", ".join(more)))
    return True
