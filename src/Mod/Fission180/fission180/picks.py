# SPDX-License-Identifier: LGPL-2.1-or-later
"""Picked edges, faces and corners of the part kept through edits, saving and reopening.

A fillet, chamfer, shell, draft, hole, thread, pattern, split, a sketch on a face... names
what it picked on the part ("Edge4", "Face6"). FreeCAD 1.1 marks such a name lost after some
edits of an earlier step ("?Edge4", "missing element reference"; seen: a taper added to the
extrude under a fillet turned the fillet red, after a save and reopen too). Fusion keeps the
step on its edge. So does Fission 180: where each picked element is gets remembered after every
good compute of the step (the hidden property Fission180Picks, saved in the file), and the
moment FreeCAD marks a name lost, the step is pointed at the element found again there
(curves.refind with refind.py's rule: the same kind of edge or face, facing about the same
way, with the same kind of faces beside it, and only when there is no doubt which one it is),
before the step itself is computed in that same recompute (nothing new to undo). Only a name
lost by that recompute is looked for: a step whose edge was really removed (its step
deleted or suppressed: the timeline decides those, picks are paused meanwhile; a hole taken
away from the sketch: no new edge like it) stays red, like in Fusion, and so does one whose
element cannot be told from another (the timeline says to pick it again).

A sketch's projected curves (ExternalGeometry) cannot be renamed from Python (FreeCAD 1.1.4:
read-only); when one is lost, the edge found again is projected anew, the constraints on the
lost curve move to the new one and the lost (frozen) curve goes (_refind_projected). Until
2026-12-18 a lost projected curve stayed frozen where it was, silently: a hole constrained to
the edge of a part made wider stayed behind.

FreeCAD can also follow a name to an element that is not the one picked, and says nothing: the
corner of an outline cut off, and the round on its upright edge stood on the near end of the cut.
Each pick on a step just computed is compared with the faces it lay between (refind.strayed): one
that lies between others goes back, or is lost, and the step says so.

A step whose shape has no element names at all (a modeled thread, a coil, a loft, a sweep, a
fillet built another way than by FreeCAD's one run...) loses nothing: FreeCAD keeps "Edge12" of
it by the number, which is another edge once an edit numbers them anew. A corner cut off the
first sketch moved a chamfer behind a thread to another edge, and a sketch to another face,
without a word. The later steps' picks on such a step are compared with what is remembered as
soon as it was computed, and one that is another element now goes back (_renumbered). A step
that names its elements after such a step's numbers (a hole in a bent sheet) is no better off:
when the numbers under it are new, the picks on it are compared too (Keeper._numbers_below).

The hidden helpers that carry a picked face into a step are watched too: the copy (FreeCAD's
SubShapeBinder) an Extrude of a face makes, and a reference to another component's face
(components.ReferenceCopy). FreeCAD empties a binder's lost pick ("", not "?Face14"), and the
binder copies the whole part instead of the face: a gasket extruded from a housing's face was
gone after an edit of the housing (_entries).

Steps that remember their picks in their own code (Sweep, Loft, Press Pull, the
constructions: curves.MEMORY) find what is lost there; what was numbered anew, here. No GUI
code: the golden-model builder installs the watcher too.
"""

import contextlib
import re

import FreeCAD as App

from . import change_log, curves, doc_epoch, failed_steps, in_pieces, lineage, log, params_recompute, pattern_copies
from . import coil_touch, projected_curves, revolve_guard, sketch_kept, sketch_lies, sketch_sides, some_picks, turned_faces
from .i18n import tr

PICKS = "Fission180Picks"
BINDER = "PartDesign::SubShapeBinder"
PROJECTED = "Fission180PickedCurves"  # a sketch's projected curves: their FreeCAD references
CROSSING = "cut"  # in there: the elements that are cut by the sketch's plane, not projected
_PAUSED = [0]  # > 0 while a timeline operation that keeps references itself runs
_EARLIER = {}  # (document, object) -> what it remembered of its picks before, the last first
EARLIER = 8  # (so many: one edit computes a step several times)
CHAIN = {"BaseFeature", "_Body", "Origin", "Tip", "Group", "ExpressionEngine"}
# Properties that change on every recompute and never hold picks: skipped at once.
NOT_PICKS = {"Shape", "Placement", "Label", "Label2", "Visibility", "State", PICKS}


class paused:
    """Context manager: the timeline's suppress, delete and move decide themselves which
    steps break (and put references back afterwards); nothing is found again meanwhile."""

    def __enter__(self):
        _PAUSED[0] += 1
        return self

    def __exit__(self, *exc):
        _PAUSED[0] -= 1
        return False


def _busy(doc):
    if _PAUSED[0] > 0:
        return True
    try:
        return bool(doc.Restoring or doc.Transacting)  # opening a file, undo / redo
    except Exception:
        return True


def _set_by_us(doc):
    """A pick that changes now is put right by the timeline or by what settles a recompute: no person chose it."""
    from . import timeline_ops

    return _busy(doc) or operating(doc) or doc.Name in timeline_ops._settling


_PASSING = set()  # designs whose steps after a failed one are computed one by one just now


class passing:
    """Context manager: the steps after a failed one are computed one by one on the shape before it
    (timeline_ops): a recompute as any other, though FreeCAD does not say so."""

    def __init__(self, doc):
        self._doc = doc

    def __enter__(self):
        _PASSING.add(self._doc.Name)
        return self

    def __exit__(self, *exc):
        _PASSING.discard(self._doc.Name)
        if _keeper["observer"] is not None:
            _keeper["observer"].recomputed(self._doc, passed=True)
        return False


@contextlib.contextmanager
def by_itself(doc):
    """In this block a body is computed alone (edit_marker.body_alone): what changes in the picks on it is FreeCAD's
    doing, though no design is recomputed."""
    mine = doc.Name not in _PASSING
    _PASSING.add(doc.Name)
    try:
        yield
    finally:
        if mine:
            _PASSING.discard(doc.Name)


def computing(doc):
    """True while the design is recomputed: a pick that changes now is FreeCAD's doing."""
    return bool(doc.Recomputing) or doc.Name in _PASSING


def _in_body(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return False
    return parent is not None and parent.TypeId == "PartDesign::Body"


# What stands on faces and edges of a body without being a step of one (the modules of their
# proxies): a milling setup and its operations, analyses, patterns of components, tangent
# relationships, selection sets. (Joints and a simulation's loads look after their own.)
OUTSIDE = tuple(
    "fission180." + name
    for name in (
        "manufacture", "section", "surface_analysis", "plastic_advice", "component_pattern", "tangent",
        "selection_sets",
    )
)  # fmt: skip


def _stands_outside(obj):
    return type(getattr(obj, "Proxy", None)).__module__ in OUTSIDE


def half_built(obj):
    """True for a body, or a step of one, while the history marker is dragged back in it: what stands on the
    finished part from outside is not looked for on the unfinished one, and nothing it finds there is remembered.
    (A bevel put in earlier: the milling lost its edges, and a joint on the front was on the underside.)
    """
    from . import timeline_ops

    try:
        body = obj if obj.TypeId == "PartDesign::Body" else obj.getParentGeoFeatureGroup()
        if body is None or body.TypeId != "PartDesign::Body" or body.Tip is None:
            return False
        group = list(body.Group)
        later = group[group.index(body.Tip) + 1 :]
        return any(
            timeline_ops._is_solid_step(o) and not timeline_ops.is_suppressed(o) for o in later
        )
    except Exception:
        return False


def _waits(obj):
    """True for what stands on a body from outside while that is half built."""
    if not _stands_outside(obj):
        return False
    on = {linked.Name: linked for p in _link_props(obj) for linked, _sub in _picks(obj, p)}
    return any(half_built(linked) for linked in on.values())


def _is_binder(obj):
    return obj.TypeId == BINDER


def _is_helper(obj):
    """A hidden copy of a picked face or edge that a step of the body is made from."""
    from . import components

    if _is_binder(obj):
        return True
    if getattr(obj, components.ROLE_PROP, "") == components.REF_ROLE:
        return True
    return type(getattr(obj, "Proxy", None)).__module__ == "fission180.revolve"


_CHOSEN = set()  # {(document, binder)}: linked to a whole object on purpose since its last compute


def _entries(obj, prop):
    """curves._items of a link property; a binder's picks FreeCAD emptied as "?Face14" again
    (what is remembered at that place of its list)."""
    entries = curves._items(getattr(obj, prop, None))
    if prop != "Support" or not _is_binder(obj):
        return entries
    if any("." in sub for _linked, subs in entries for sub in subs):
        return []  # (named by its way through components: not one of the step's own names)
    if not any(sub == "" for linked, subs in entries if linked is not None for sub in subs):
        return entries
    if (obj.Document.Name, obj.Name) in _CHOSEN:
        return entries
    import json

    try:
        rows = json.loads(getattr(obj, PICKS, "") or "{}").get(prop) or []
    except Exception:
        return entries
    mine = [
        linked.Name
        for linked, subs in entries
        if linked is not None and not curves.is_sketch(linked)
        for _sub in subs
    ]
    if [row[0] for row in rows] != mine:
        return entries
    out, k = [], 0
    for linked, subs in entries:
        if linked is None or curves.is_sketch(linked):
            out.append((linked, subs))
            continue
        named = []
        for sub in subs:
            named.append(sub or "?" + rows[k][1])
            k += 1
        out.append((linked, named))
    return out


def _link_props(obj):
    """Link properties of `obj` that can name elements of other objects."""
    if _is_binder(obj):
        return ["Support"]
    props = []
    for prop in obj.PropertiesList:
        if prop in CHAIN or prop in NOT_PICKS:
            continue
        try:
            kind = obj.getTypeIdOfProperty(prop)
        except Exception:
            continue
        if kind.startswith("App::PropertyLinkSub"):
            props.append(prop)
    return props


def _picks(obj, prop):
    """[(linked object, element name as stored)] of the part elements `prop` names (not
    sketches' own curves: a sketch keeps its own names)."""
    out = []
    try:
        entries = _entries(obj, prop)
    except Exception:
        return out
    for linked, subs in entries:
        if linked is None or curves.is_sketch(linked):
            continue
        for sub in subs:
            if curves._element(sub):
                out.append((linked, sub))
    return out


def _lost(picks):
    return any(
        sub.startswith("?") or not curves._exists(linked, curves._element(sub))
        for linked, sub in picks
    )


def _off(obj):
    """Suppressed (FreeCAD's Suppressed, or Fission 180's for sketches): what it picked may be
    gone while it is off; the timeline puts its picks back when it is switched on again."""
    return getattr(obj, "Suppressed", False) is True or bool(
        getattr(obj, "Fission180Suppressed", False)
    )


def watched(obj, also_off=False):
    """True for a step, a sketch or a hidden helper of a body whose picks this module keeps
    (`also_off`: a suppressed one too)."""
    try:
        if _stands_outside(obj):
            return also_off or not _off(obj)
        if not _in_body(obj) or curves.MEMORY in obj.PropertiesList:
            return False
        if _off(obj) and not also_off:
            return False
        if obj.isDerivedFrom("PartDesign::Feature") or curves.is_sketch(obj) or _is_helper(obj):
            return True
        return obj.isDerivedFrom("Part::Datum")  # (a plane, axis or point standing on a face)
    except Exception:
        return False


def _own(obj):
    """A step that finds its picks itself while it is computed (curves.refind, curves.remember)."""
    return curves.MEMORY in obj.PropertiesList


def later(obj, memory):
    """In the middle of a timeline operation, a step with its own memory (Move, Press Pull, a plane on
    a face) was computed: True when what it stands on now is not to be remembered yet. FreeCAD had
    gone by the number: the split of a clamp switched off, and the face its Move pushed was another
    one from then on, without a word (2026-12-23). Once all has settled: remember_now."""
    during = _DURING.get(obj.Document.Name)
    if memory != curves.MEMORY or during is None or obj.Name not in during[0]:
        return False
    during[1].add(obj.Name)
    return True


def remember(obj):
    """After a good compute: where the elements `obj` picked are now."""
    during = _DURING.get(obj.Document.Name)
    if during is not None:
        during[1].add(obj.Name)  # (once the operation has settled: remember_now)
        return
    _remember_picks(obj)


def _remember_picks(obj, failed=False):
    """`failed`: also of a step in error."""
    if not watched(obj):
        return
    if _waits(obj):  # (only what its picks are called meanwhile)
        for prop in _link_props(obj):
            if _picks(obj, prop) and PICKS in obj.PropertiesList and not _lost(_picks(obj, prop)):
                _call_as_now(obj, prop)
        return
    state = list(getattr(obj, "State", []))
    if ("Invalid" in state or "Error" in state) and not failed:
        return
    props = [p for p in _link_props(obj) if _picks(obj, p)]
    if _is_binder(obj):
        _CHOSEN.discard((obj.Document.Name, obj.Name))
        if not props and getattr(obj, PICKS, ""):
            setattr(obj, PICKS, "")  # (linked to something else on purpose: nothing to find)
    if not props or any(_lost(_picks(obj, p)) for p in props):
        return  # nothing picked, or a pick is lost (its old place must stay remembered)
    if curves.is_sketch(obj) and lost_projected(obj):
        return  # (so must the place of an edge FreeCAD took out of the sketch's links)
    if not curves.is_sketch(obj):
        curves.remember(obj, props, memory=PICKS)
        if some_picks.CUT in getattr(obj, some_picks.WARNING, ""):
            some_picks.say_cut(obj, _in_order(obj, some_picks.prop(obj)))  # (still so?)
        return
    was = turned_faces.record(obj, PICKS)
    curves.remember(obj, props, memory=PICKS)
    turned_faces.compare(obj, was, PICKS)
    if "ExternalGeometry" in props:
        _remember_projected(obj)
        projected_curves.remember(obj)


def _noted_late(obj):
    """The picks of `obj` were noted when the edit had begun: the part is still the one of before, the
    sketch and the Extrude under it are not. What the notes say of those two is taken out (its newest
    curve was the one just drawn, so the plate's top was taken for another face that had been there).
    """
    import json

    kept = json.loads(getattr(obj, PICKS, "") or "{}")
    late = [
        row[2] for rows in kept.values() for row in rows if row[2] and {"mi", "way"} & set(row[2])
    ]
    for rec in late:
        rec.pop("mi", None)
        rec.pop("way", None)
    if late:
        setattr(obj, PICKS, json.dumps(kept, sort_keys=True))


def _remember_projected(sketch):
    """{"object.EdgeN": [FreeCAD's references of the curves projected from it]}: which
    curves of the sketch a projected element made (to find them when its name is lost)."""
    import json

    try:
        import Sketcher

        types = list(getattr(sketch, "ExternalTypes", []) or [])
        flat = [
            "%s.%s" % (o.Name, curves._element(s))
            for o, subs in curves._items(sketch.ExternalGeometry)
            for s in subs
        ]
        crossing = {key for key, cut in zip(flat, types) if cut == 1}
        data = {}
        shapes = {}  # (one shape per part, not one per curve)
        for geo in list(sketch.ExternalGeo)[2:]:
            ref = Sketcher.ExternalGeometryFacade(geo).Ref
            if not ref or "." not in ref:
                continue
            owner, sub = ref.split(".", 1)
            if owner not in shapes:
                linked = sketch.Document.getObject(owner)
                shapes[owner] = linked.Shape if linked is not None else None
            if shapes[owner] is None:
                continue
            if sub.startswith(";") or ":" in sub:
                sub = shapes[owner].getElementName(sub, 0)  # the mapped name: "Edge4" now
            plain = curves._element(sub)
            if plain and plain == sub:
                key = "%s.%s" % (owner, plain)
                data.setdefault(key, []).append(ref)
                if key in crossing and key not in data.setdefault(CROSSING, []):
                    data[CROSSING].append(key)
        text = json.dumps(data, sort_keys=True)
        if PROJECTED not in sketch.PropertiesList:
            sketch.addProperty("App::PropertyString", PROJECTED, "Fission180", "Projected", 28)
        if getattr(sketch, PROJECTED) != text:
            setattr(sketch, PROJECTED, text)
    except Exception as exc:
        log("%s: projected curves not remembered: %s" % (sketch.Label, exc))


def _resolves(doc, ref):
    """True when FreeCAD's reference of a projected curve ("Pad.;#14:5;...,E") names an
    element of its object's shape now."""
    if not ref or "." not in ref:
        return False
    owner, sub = ref.split(".", 1)
    obj = doc.getObject(owner)
    if obj is None:
        return False
    try:
        shape = obj.Shape
        name = shape.getElementName(sub, 0) if (sub.startswith(";") or ":" in sub) else sub
        if not curves._element(name) or name != curves._element(name):
            return False
        element = shape.getElement(name)
        return element is not None and not element.isNull()
    except Exception:
        return False


def lost_projected(sketch):
    """["Edge15 of Pad"] for the projected curves of `sketch` FreeCAD keeps frozen where they
    were because their element is lost and was not found again for sure (their "Missing"
    flag; FreeCAD drops the reference itself, so no "?" name tells it): the timeline's
    warning on the sketch ("project it again"). [] when there are none.

    A curve whose reference names an element now is not lost: Undo can bring back a
    "Missing" flag set during the undone edit with the part as it was (seen after an Extrude
    edited from the timeline and Ctrl+Z: the references name their elements, the sketch's
    next compute clears the flag; lost_references_edit, L2)."""
    import json

    try:
        import Sketcher

        geos = list(sketch.ExternalGeo)[2:]
    except Exception:
        return []
    names = []
    refs = None
    for geo in geos:
        try:
            facade = Sketcher.ExternalGeometryFacade(geo)
            if not facade.testFlag("Missing"):
                continue
            ref = facade.Ref
        except Exception:
            continue
        if _resolves(sketch.Document, ref):
            continue
        if refs is None:
            try:
                saved = json.loads(getattr(sketch, PROJECTED, "") or "{}")
                refs = {r: key for key, rows in saved.items() if key != CROSSING for r in rows}
            except Exception:
                refs = {}
        name = tr("a projected curve")
        key = refs.get(ref)
        if key and "." in key:
            owner, plain = key.split(".", 1)
            linked = sketch.Document.getObject(owner)
            name = tr("{element} of {name}", element=plain, name=linked.Label if linked is not None else owner)
        if name not in names:
            names.append(name)
    return names


# {design name: ({step name: {property: [record of each pick]}}, {steps computed meanwhile},
# {(step, property) the operation itself pointed at the same edges on another step: placed})}
# during a timeline operation: what each step had picked when it began. What a step rests on half
# way through is not remembered as picked (remember); recompute_kept settles it first.
_DURING = {}
_NUMBERED = re.compile(r"Face\d+;:H[0-9a-f]*,F$")  # (a name FreeCAD made up from the number)


def operation_begins(doc):
    """A timeline operation starts (timeline_ops), or the second half of one: the picks of every
    step as they are now."""
    before = {}
    for obj in _steps_of_bodies(doc):
        try:
            if not _off(obj) and some_picks.name_by_number(obj):
                _remember_picks(obj)
            # (one that is off too: it may come back on in the middle of the operation)
            own = _own(obj)
            if own or (watched(obj, also_off=True) and PICKS in obj.PropertiesList):
                # (a lost one too: a step switched on again had its lost face taken by FreeCAD for
                # another one of the same number, and nothing knew which it had been)
                records = _records(obj, curves.MEMORY if own else PICKS, each=True)
                records = {p: r for p, r in records.items() if None not in r}
                if not own and not _off(obj) and "Invalid" not in obj.State:
                    records = dict(_renamed_since(obj, records), **records)
                if records:
                    before[obj.Name] = records
        except Exception:
            continue
    _DURING[doc.Name] = (before, set(), set())


def moved_along(sketch, turn):
    """`sketch` was moved to another plane by the Placement `turn`, and what is built on it goes there:
    what the later steps picked on that is remembered at its new place. Not an element that only
    another sketch made, nor one between the two: the plate stays when the boss on it goes."""
    import json

    from . import refind as finder

    doc = sketch.Document
    along = {o.Name for o in sketch.InListRecursive} | {sketch.Name}
    whole = {}

    def goes(linked, rec):
        made = {part.split(".", 1)[0] for name in rec.get("m") or () for part in name.split("|")}
        if made and made <= {sketch.Name}:
            return True
        if linked.Name not in whole:
            whole[linked.Name] = linked.Name in along and all(
                o.Name in along for o in linked.OutListRecursive if curves.is_sketch(o)
            )
        return whole[linked.Name]

    for name in sorted(along):
        obj = doc.getObject(name)
        for memory in (PICKS, curves.MEMORY):
            if memory not in obj.PropertiesList:
                continue
            kept, changed = json.loads(getattr(obj, memory) or "{}"), False
            for prop, rows in kept.items():
                for row in rows if prop in obj.PropertiesList else ():
                    linked = doc.getObject(row[0]) if row[2] else None
                    if linked is not None and goes(linked, row[2]):
                        row[2], changed = finder.turned(row[2], turn), True
            if changed:
                setattr(obj, memory, json.dumps(kept, sort_keys=True))
        stands = [o for prop in _link_props(obj) for o, _sub in _picks(obj, prop)]
        stands = stands or [getattr(obj, "BaseFeature", None)]
        if all(o is not None and goes(o, {}) for o in stands):
            _points_along(obj, turn)


# (where a step was clicked: the side of a Bend that stays, a hole's spot on a round wall, a
# construction on a round face, the two edges of a closed corner)
_CLICKED = ("StationaryPoint", "Last", "Seat", "PickedLines")


def _points_along(obj, turn):
    """The points a step remembers of the part it was picked on, moved with that part."""
    import json

    from . import surfmod

    for prop in _CLICKED + (("Points",) if "Seat" in obj.PropertiesList else ()):
        if prop in obj.PropertiesList:
            now = getattr(obj, prop)
            one = isinstance(now, App.Vector)
            setattr(obj, prop, turn.multVec(now) if one else [turn.multVec(p) for p in now])
    rows = json.loads(getattr(obj, surfmod.MEMORY, "") or "[]")
    if rows:
        rows = [[kind, *turn.multVec(App.Vector(*point))] for kind, *point in rows]
        setattr(obj, surfmod.MEMORY, json.dumps(rows))


def placed(obj, prop):
    """The running operation has just found the picks of `prop` itself, by their geometry (a chamfer
    that now stands on a thread, the rim a little narrower): they are not lost for being another."""
    during = _DURING.get(obj.Document.Name)
    if during is not None:
        during[2].add((obj.Name, prop))


def _renamed_since(obj, records):
    """{property: records} of the picks that are remembered by another name than they have now, and are
    still what is remembered. The operation before this one gave them that name after they were noted;
    unguarded, a chamfer went to another edge without a word when a fillet was off and on again (Edge102,
    Edge90, Edge170; beta.5.0's too, 2026-12-23)."""
    from . import refind as finder

    found = {}
    for prop in _link_props(obj):
        if prop in records or prop == "ExternalGeometry" or _lost(_picks(obj, prop)):
            continue
        kept = _in_order(obj, prop)
        picks = [(linked, curves._element(sub)) for linked, sub in _picks(obj, prop)]
        if kept and all(
            rec is not None
            and curves._exists(linked, short)
            and not finder.another_now(finder.pool_of(linked.Shape, linked), short, rec)
            for (linked, short), rec in zip(picks, kept)
        ):
            found[prop] = kept
    return found


def operating(doc):
    """True in the middle of a timeline operation."""
    return doc.Name in _DURING


def operation_ends(doc_name):
    _DURING.pop(doc_name, None)
    _CUT.difference_update([key for key in _CUT if key[0] == doc_name])
    sketch_sides.forget(doc_name)


def _steps_of_bodies(doc):
    """...and what stands on the bodies (_stands_outside), after them."""
    steps = [o for b in doc.Objects if b.TypeId == "PartDesign::Body" for o in b.Group]
    return steps + [o for o in doc.Objects if _stands_outside(o)]


def _records(obj, memory=PICKS, each=False):
    """{property: [record of each pick, in order]} where the memory of `obj` is of the picks it
    has now (a pick changed while the step was red is not in it). `each`: pick by pick, None
    for one that is not in it."""
    import json

    found = {}
    for prop, rows in json.loads(getattr(obj, memory, "") or "{}").items():
        picks = _picks(obj, prop)
        if each:
            if rows and len(rows) == len(picks):
                found[prop] = [
                    row[2] if curves._element(sub) == row[1] else None
                    for (_linked, sub), row in zip(picks, rows)
                ]
            continue
        names = [sub.startswith("?") or curves._element(sub) for _linked, sub in picks]
        if rows and names == [row[1] for row in rows]:
            found[prop] = [row[2] for row in rows]
    return found


def remember_now(doc):
    """The operation has settled which elements its steps rest on: remembered now."""
    before, computed, _found = _DURING.get(doc.Name) or ({}, set(), set())
    names = sorted(computed | {step for design, step in _CUT if design == doc.Name})
    computed.clear()
    for name in names:
        obj = doc.getObject(name)
        if obj is None:
            continue
        if not _own(obj):
            _remember_picks(obj, failed=(doc.Name, name) in _CUT)
        elif not {"Invalid", "Error"} & set(obj.State):
            _note_again(obj, curves.MEMORY, now=True)
    for name, props in before.items():
        obj = doc.getObject(name)
        if obj is not None and name not in names and {"Invalid", "Error"} & set(obj.State):
            # (one in error keeps what it remembers, by its names of now: after a Delete before it, the next
            # change that made FreeCAD lose its edge found nothing remembered under that name)
            for prop in props:
                if not _lost(_picks(obj, prop)):
                    _call_as_now(obj, prop, curves.MEMORY if _own(obj) else PICKS)


_RIGHT = change_log.Kept(errors=False, eyes=False)  # {step: {property: the records its picks were found right by}}


def _whole(only=None, skip=None, strays=False, **_how):
    """Are all the picks looked at, against all that is remembered of them (_wrong)?"""
    return only is None and skip is None and not strays


def _known_right(obj, prop, records):
    """All the picks of `prop` were found to be the elements of `records`, and nothing changed since, neither the
    step nor a shape it stands on. (After each timeline operation the picks of all steps are looked at, and in a
    big design it reaches few of them. The first look at a shape reads what made each of its faces.)"""
    return _RIGHT.values(obj.Document).get(obj.Name, {}).get(prop) == records


def _note_right(obj, prop, records):
    _RIGHT.values(obj.Document).setdefault(obj.Name, {})[prop] = records


def _wrong(
    obj, prop, records, only=None, skip=None, strict=False, near=False, gone=None, strays=False
):
    """[(entry, place in it, linked object, name now, name it should be)] of the picks of
    `prop` that are lost, or are another element than the one remembered (`records`), and
    whose own element is found (refind.another_now, find_again). `only`: picks on this object;
    `skip(record)`: left alone; `strict`: only an element that is where it was, or that moved
    with all the others like it; `near`: a lost one also where only one like it is near.
    `gone`: a list that takes the picks that are another element now while their own is nowhere
    [(entry, place in it, linked object, name)]: never kept in silence (_put_right); with `strict`
    only those that surely are (refind.surely_another). `strays`: FreeCAD followed the names: only
    picks between other faces than before (refind.strayed)."""
    from . import refind as finder

    whole = _whole(only, skip, strays)
    if whole and _known_right(obj, prop, records):
        return []
    entries = _entries(obj, prop)
    flat = [
        (e, k, linked, curves._element(sub), sub)
        for e, (linked, subs) in enumerate(entries)
        for k, sub in enumerate(subs)
        if linked is not None and not curves.is_sketch(linked) and curves._element(sub)
    ]
    if len(flat) != len(records):
        return []
    taken, wrong, found = {}, [], []
    for (e, k, linked, short, sub), rec in zip(flat, records):
        if only is not None and linked is not only:
            continue
        if rec is None or (skip is not None and skip(rec)):
            if not sub.startswith("?"):
                taken.setdefault(linked.Name, set()).add(short)
            continue
        there = curves._exists(linked, short)
        # (in a shape without names a number past the last one went to another element, as the rest)
        lost = sub.startswith("?") or (not there and (gone is None or strays))
        another = finder.strayed if strays else finder.another_now
        if (lost and not strays) or (
            not lost and (not there or another(finder.pool_of(linked.Shape, linked), short, rec))
        ):
            wrong.append((e, k, linked, short, rec, lost))
        else:
            taken.setdefault(linked.Name, set()).add(short)
    if whole and not wrong:
        _note_right(obj, prop, records)
    for e, k, linked, short, rec, lost in wrong:
        used = taken.setdefault(linked.Name, set())
        pool = finder.pool_of(linked.Shape, linked)
        result = pattern_copies.find_again(linked, pool, rec, used)
        result = finder.on_its_plane(result, prop, pool, rec)
        # (a lost one whose own step went stays lost, whatever is near: the timeline says so)
        sure = result.why in finder.SURE + (finder.TOGETHER,)
        if result.name is None or ((strict or (lost and not near)) and not sure):
            if gone is not None and not lost:
                there = curves._exists(linked, short)
                pool = finder.pool_of(linked.Shape, linked)
                if (
                    not there
                    or (result.name is None and not strict)
                    or finder.surely_another(pool, short, rec)
                ):
                    finder.tell(obj, linked, short, finder.Found(None, result.why))
                    gone.append((e, k, linked, short))
            continue
        if result.name == short and not lost:
            used.add(short)
            continue
        finder.tell(obj, linked, short, result)
        used.add(result.name)
        found.append((e, k, linked, short, result.name))
    return found


def ahead(doc):
    """What the first timeline operation in a design just opened would read of all steps with picks, a little at a time
    while nobody waits for it (ahead.py): what made the faces and edges they stand on, and so that all is right.
    What is not right is left to the operation."""
    for name in [o.Name for o in doc.Objects]:
        yield
        obj = doc.getObject(name)
        if obj is None or not (_own(obj) or (PICKS in obj.PropertiesList and watched(obj, also_off=True))):
            continue
        for prop, records in _records(obj, curves.MEMORY if _own(obj) else PICKS, each=True).items():
            if prop != "ExternalGeometry" and doc.getObject(name) is obj:
                yield from _right_ahead(doc, obj, prop, records)


def _right_ahead(doc, obj, prop, records):
    """_known_right found out piece by piece."""
    from . import refind as finder

    now, picked = change_log.number(doc, errors=False, eyes=False), _picks(obj, prop)
    if None in records or len(picked) != len(records) or _lost(picked):
        return
    for (linked, sub), rec in zip(picked, records):
        pool = finder.pool_of(linked.Shape, linked)
        yield from pool.reading(finder.kind_of(sub), rec)
        if change_log.number(doc, errors=False, eyes=False) != now:
            return
        if finder.another_now(pool, curves._element(sub), rec):
            return
    _note_right(obj, prop, records)


def _put_right(obj, prop, records, say=True, **how):
    """The picks of `prop` that are lost, or are another element than the one they were when the
    operation began (_wrong), pointed at that one; one whose own is nowhere is lost from now on (not
    without `say`: the step is off). True when one changed."""
    during = _DURING.get(obj.Document.Name)
    gone = [] if say and not (during is not None and (obj.Name, prop) in during[2]) else None
    found = _wrong(obj, prop, records, gone=gone, **how)
    if not found and not gone:
        return False
    fixed = [(linked, list(subs)) for linked, subs in _entries(obj, prop)]
    for e, k, _linked, short in gone or ():
        fixed[e][1][k] = "?" + short  # (FreeCAD's own way to say that a pick is lost)
    for e, k, _linked, _short, name in found:
        fixed[e][1][k] = name
    if _is_binder(obj):
        # (one still lost stays emptied, as FreeCAD has it)
        fixed = [(o, tuple("" if s.startswith("?") else s for s in subs)) for o, subs in fixed]
    single = curves._single(getattr(obj, prop, None))
    setattr(obj, prop, fixed[0] if single else fixed)
    _call_as_now(obj, prop, curves.MEMORY if curves.MEMORY in obj.PropertiesList else PICKS)
    return True


def noted_before(obj, text):
    """`obj` is about to remember its picks anew: what it remembered until now (`text`) is kept for the
    next Undo. What settles after an edit is computed when its undo step is closed, so an Undo brings
    the part of before back and not what was remembered of it."""
    if text:
        kept = _EARLIER.setdefault((obj.Document.Name, obj.Name), [])
        if text in kept:
            kept.remove(text)
        kept.insert(0, text)
        del kept[EARLIER:]


def _as_it_was(obj, prop):
    """After an Undo or Redo: lost picks of `prop` by what the step remembered before. (A plate drawn
    round, and that undone: a sketch on its top looked for the top of the round one, and stayed
    off its face.) True when all of them are there."""
    import json

    memory = curves.MEMORY if curves.MEMORY in obj.PropertiesList else PICKS
    for text in list(_EARLIER.get((obj.Document.Name, obj.Name), ())):
        rows = json.loads(text).get(prop) or []
        picked = _picks(obj, prop)
        if not rows or len(rows) != len(picked):
            continue
        data = json.loads(getattr(obj, memory, "") or "{}")
        data[prop] = [[o.Name, curves._element(s), row[2]] for (o, s), row in zip(picked, rows)]
        text = json.dumps(data, sort_keys=True)
        if prop == "ExternalGeometry":  # (read-only: projected again)
            now = getattr(obj, memory)
            setattr(obj, memory, text)
            if not _refind_projected(obj, exact=True):
                setattr(obj, memory, now)
        elif _put_right(obj, prop, [row[2] for row in rows], say=False):
            setattr(obj, memory, text)
            _call_as_now(obj, prop, memory)
        if not _lost(_picks(obj, prop)):
            return True
    return False


def memories(doc):
    """{name: what it remembers of its picks} of the steps, sketches and helpers that are on."""
    found = {}
    for obj in _steps_of_bodies(doc):
        memory = curves.MEMORY if _own(obj) else PICKS
        if memory in obj.PropertiesList and not _off(obj):
            found[obj.Name] = getattr(obj, memory)
    return found


def remember_as(objs, remembered):
    """`objs` went off in a timeline operation: they remember their picks as they were on the whole
    part, before it (`remembered`: memories()), not as they were half way through; by their names of now, which
    FreeCAD may have followed."""
    for obj in objs:
        memory = curves.MEMORY if _own(obj) else PICKS
        text = remembered.get(obj.Name)
        if text and memory in obj.PropertiesList and getattr(obj, memory) != text:
            setattr(obj, memory, text)
            for prop in (_DURING.get(obj.Document.Name) or ({},))[0].get(obj.Name, ()):
                _call_as_now(obj, prop, memory)


def lost(obj):
    """True when FreeCAD lost one of the edges or faces `obj` picked."""
    try:
        return any(_lost(_picks(obj, p)) for p in _link_props(obj))
    except Exception:
        return False


def switched_on(obj, restored=()):
    """A suppressed step comes back (timeline_ops.unsuppress), its links as they were: a name can be
    another element's by now. (A Press Pull of one half of a split wall switched on before the split
    was: "Face7" was a round of the plate's corner, and that was pulled.) `restored`: the properties
    given the names of then just now, which what is remembered need not have. True when one changed.
    """
    changed = False
    memory = curves.MEMORY if curves.MEMORY in obj.PropertiesList else PICKS
    if memory not in obj.PropertiesList or (memory == PICKS and not watched(obj, also_off=True)):
        return False
    for prop, records in _records(obj, memory, each=True).items():
        try:
            if prop in restored:
                records = _in_order(obj, prop, memory) or records
            if prop != "ExternalGeometry":  # (read-only: refind projects it again)
                changed = _put_right(obj, prop, records) or changed
        except Exception as exc:
            log("%s: its picks stay as they are: %s" % (obj.Label, exc))
    if memory == PICKS and some_picks.handles(obj):
        # (all the pieces of an edge that was cut meanwhile. how_many asks only when the step before is computed: the
        # rim of a hole that was off while a slot was drawn across it had its chamfer on a third of it, without a word)
        prop = some_picks.prop(obj)
        if not _lost(_picks(obj, prop)):
            changed = _take_pieces(obj, prop) or changed
    return changed


def _of_before(obj):
    """Its picks were remembered by an older Fission 180, that read their origins otherwise
    (refind.VERSION)."""
    from . import refind as finder

    text = getattr(obj, PICKS, "")
    return bool(text) and '"v": %d' % finder.VERSION not in text


def _numbering(shape):
    """(has element names, faces, edges, outlines) of a shape, None for no shape. (A tunnel through a block that a lower
    top opens all along: its ceiling is gone and the top is in two, so as many faces and edges as before. The outlines of
    the two sides are fewer: random parts, 2026-12-31, a Shell that left one half of the top closed.)"""
    if shape is None or shape.isNull():
        return None
    faces = shape.countElement("Face")
    named = shape.ElementMapSize > 0
    for i in range(1, min(faces, 40) + 1) if named else ():
        # (a shape whose names were taken off, sheetmetal_relief.unnamed, has a map of empty names;
        # a Press Pull names the faces it pushed and numbers the others: "Face7;:H,F")
        name = shape.getElementMappedName("Face%d" % i)
        if not name or _NUMBERED.match(name):
            named = False
            break
    return (named, faces, shape.countElement("Edge"), shape.countElement("Wire"))


def _renumbered(obj, before, skip=None, below=None, renamed=()):
    """`obj` was computed: the later steps' picks on it that FreeCAD took to an element between other
    faces go back to their own (refind.strayed), or are lost when that is nowhere. And where FreeCAD
    could not follow its elements by name (its shape has none
    now, or had none `before`: _numbering; or a step under it has none: `below`, True when that
    one has as many as before): all the picks on it that are another element now go back to the
    one they were on (_wrong). `renamed`: (document, step, property) of the picks
    FreeCAD itself gave another name in this recompute, after such numbers: maybe a wrong one."""
    now = _numbering(obj.Shape)
    if now is None:
        return
    named = below is None and before is not None and before[0] and now[0]
    # (as many faces and edges as before: most likely numbered as before, so what moved and
    # turned is still what it was; only one like it standing in its very place says otherwise)
    strict = before is not None and before[1:] == now[1:] and below is not False and not named
    how = {"only": obj, "skip": skip, "strict": strict, "strays": named}
    for user in {user.Name: user for user in obj.InList}.values():
        own = curves.MEMORY in user.PropertiesList
        memory = curves.MEMORY if own else PICKS
        if memory not in user.PropertiesList or not (own or watched(user, also_off=True)):
            continue
        off = _off(user)
        if off:
            if _off(obj):
                continue
            how["strict"] = True  # (what it picked may be gone with a step that is off too)
        changed = False
        for prop, records in _records(user, memory, each=True).items():
            if (user.Document.Name, user.Name, prop) in renamed:
                records = _in_order(user, prop, memory) or records
            try:
                if prop != "ExternalGeometry":
                    changed = _put_right(user, prop, records, say=not off, **how) or changed
                elif curves.is_sketch(user):
                    _projected_again(user, obj, _wrong(user, prop, records, **how))
            except Exception as exc:
                log("%s: its picks stay as they are: %s" % (user.Label, exc))
        if off:
            how["strict"] = strict
            if changed:  # (it is not computed while it is off, so nothing else notes it)
                _note_again(user, memory)


def _call_as_now(obj, prop, memory=PICKS):
    """The picks of `prop` were given other names (found again, or followed by FreeCAD) and the step
    may fail for another reason: what is remembered is known by the names of now. Else the next edit
    that loses one of them finds nothing remembered under its name, and it is lost for good."""
    import json

    try:
        data = json.loads(getattr(obj, memory, "") or "{}")
        rows, picked = data.get(prop) or [], _picks(obj, prop)
        if not rows or len(rows) != len(picked):
            return
        named = [[o.Name, curves._element(sub), row[2]] for (o, sub), row in zip(picked, rows)]
        if named != rows:
            data[prop] = named
            setattr(obj, memory, json.dumps(data, sort_keys=True))
    except Exception as exc:
        log("%s: its picks are remembered by their old names: %s" % (obj.Label, exc))


def went_over(obj, prop):
    """The picks of `prop` were moved to a step that took the place of another one (shelling._repoint): what is remembered
    of them goes there as well. Else FreeCAD's next word on their names loses them for good."""
    if watched(obj, also_off=True) and PICKS in obj.PropertiesList and not _lost(_picks(obj, prop)):
        _call_as_now(obj, prop)


def _note_again(obj, memory, now=False):
    """The places of the picks `memory` holds, as they are now."""
    import json

    props = list(json.loads(getattr(obj, memory, "") or "{}"))
    if props and not any(_lost(_picks(obj, p)) for p in props):
        curves.remember(obj, props, memory=memory, now=now)


def put_back(doc):
    """After a timeline operation (its own rules decide which steps break: _PAUSED): the lost
    picks whose element is still there, at the very same place and of the same size, are
    pointed at it. FreeCAD names an element by the steps that made it: with a hole cut in early
    deleted or suppressed again, a sketch on a side face the hole never touched lost the face
    and stayed red for good. Picks that are another element now go back too (_put_right). True
    when a pick changed (the caller recomputes)."""
    from . import in_pieces_ui

    changed = False
    for obj in _steps_of_bodies(doc):
        in_pieces_ui.look()  # (the window of a timeline operation: this takes up to half a second on a big design)
        changed = _put_back(obj) or changed
    return changed


def _put_back(obj):
    before, changed = (_DURING.get(obj.Document.Name) or ({},))[0], False
    try:
        own = _own(obj) and not _off(obj)
        for prop, records in before.get(obj.Name, {}).items() if own or watched(obj) else ():
            if prop != "ExternalGeometry":  # (read-only: refind projects it again)
                changed = _put_right(obj, prop, records) or changed
        if watched(obj):
            changed = some_picks.bring_back(obj) or changed
        changed = refind(obj, exact=True) or changed
        changed = _link_again(obj) or changed
        changed = sketch_kept.back(obj) or changed
        if curves.is_sketch(obj) and watched(obj):
            changed = projected_curves.check(obj) or changed
    except Exception as exc:
        log("%s: its picks stay as they are: %s" % (obj.Label, exc))
    return changed


def found_on(obj, prop, base):
    """The names on `base` (a step that was put in before `obj`) of what `obj` had picked on the step
    before that one, in order; None when one of them cannot be told for sure."""
    from . import refind as finder

    own = curves.MEMORY in obj.PropertiesList
    records = _in_order(obj, prop, curves.MEMORY if own else PICKS)
    if not records or None in records:
        return None
    pool, names = finder.pool_of(base.Shape, base), []
    for rec in records:
        found = finder.find_again(pool, rec, names)
        if found.name is None or found.why not in finder.SURE:
            return None
        names.append(found.name)
    return names


def _put_in_before(step):
    """`step` was computed: a step put in before others with the history marker. The one right after
    it stands on it now, but its edges and faces were still linked to the step before, and their
    numbers read on this one: a flange went down instead of up, and the steps after it held on to
    edges of that for good."""
    under = getattr(step, "BaseFeature", None)
    if under is None:
        return
    from . import timeline_ops

    after = {
        user.Name for user in step.InList
        if getattr(user, "BaseFeature", None) is step
        and any(o is under for prop in _link_props(user) for o, _sub in _picks(user, prop))
    }  # fmt: skip
    if after:
        timeline_ops.repair_references(step.Document, only=after)


def _link_again(obj):
    """A fillet, chamfer or draft that FreeCAD cannot compute although its edges are there under the
    same numbers: with the step before it deleted, the link goes to the one before that and keeps
    the inner names of the deleted one ("Invalid edge link"). Written again, it has the new ones."""
    if "Invalid" not in obj.State or not re.match(r"Invalid \w+ link: ", failed_steps.why(obj)):
        return False
    if not watched(obj) or not _picks(obj, "Base") or _lost(_picks(obj, "Base")):
        return False
    obj.Base = obj.Base
    return True


def state_of(doc):
    """Which elements the steps of `doc` have picked now, to tell a state seen before. (With the sketches that were
    taken off a face that is gone: the same picks, and yet another state, that wants computing. Without it a hole
    went off with a step it had nothing to do with; the night runs, 2026-12-31.)"""
    steps = _steps_of_bodies(doc)
    return tuple(
        (obj.Name, prop, tuple((o.Name, sub) for o, sub in _picks(obj, prop)))
        for obj in steps
        if watched(obj) or (_own(obj) and not _off(obj))
        for prop in _link_props(obj)
    ) + tuple(obj.Name for obj in steps if sketch_kept.kept(obj))


def refind(obj, props=None, exact=False):
    """Point `obj`'s lost picks at the elements found again; True if any changed. `exact`: only
    at the very same place (put_back)."""
    if _PAUSED[0] > 0 and not exact:
        return False
    if not watched(obj) or PICKS not in obj.PropertiesList or _waits(obj):
        return False
    props = props or _link_props(obj)
    lost = [p for p in props if _lost(_picks(obj, p))]
    if curves.is_sketch(obj) and "ExternalGeometry" not in lost and lost_projected(obj):
        lost.append("ExternalGeometry")  # (FreeCAD took it out of the links)
    if not lost:
        return False
    if _is_binder(obj):
        records = _records(obj, each=True).get("Support")
        return bool(records) and _put_right(obj, "Support", records, strict=exact, near=True)
    projected = False
    if curves.is_sketch(obj) and "ExternalGeometry" in lost:
        lost.remove("ExternalGeometry")  # (read-only: projected again instead)
        projected = _refind_projected(obj, exact)
    changed = curves.refind(obj, lost, memory=PICKS, exact=exact) if lost else {}
    for prop in lost if changed else ():
        _call_as_now(obj, prop)
    return bool(changed) or projected


def found_projected(sketch):
    """The projected faces and edges FreeCAD lost, projected again where they are found for sure."""
    return watched(sketch) and PICKS in sketch.PropertiesList and _refind_projected(sketch, True)


def _in_order(obj, prop, memory=PICKS):
    """The records of the picks of `prop`, whatever they are called by now (one found again in
    this recompute has another name than the one remembered), or None."""
    import json

    rows = json.loads(getattr(obj, memory, "") or "{}").get(prop) or []
    return [row[2] for row in rows] if len(rows) == len(_picks(obj, prop)) else None


_CUT = set()  # (design, step) that took more pieces in the timeline operation that runs: remember_now


def _take_pieces(obj, prop):
    """All the pieces of what `obj` has picked, when it was cut (some_picks.take_pieces). They are noted also when the
    step cannot be computed with them: what is remembered of the one edge says nothing about its pieces, and it was red
    for good, whole again or not. In a timeline operation that is done at its end. True when some were added."""
    if not some_picks.take_pieces(obj, _in_order(obj, prop)):
        return False
    _pieces_taken(obj)
    return True


def _pieces_taken(obj):
    if obj.Document.Name in _DURING:
        _CUT.add((obj.Document.Name, obj.Name))
    else:
        _remember_picks(obj, failed=True)


def how_many(doc, base, more):
    """`base` was computed: the fillets, chamfers, shells and drafts right behind it take back a
    pick that is there again, and (`more`: it has another number of faces or edges now) all the pieces of one
    that was cut (some_picks.py)."""
    for user in {user.Name: user for user in base.InList}.values():
        if sketch_kept.kept(user):
            refind(user, ["AttachmentSupport"])
            sketch_kept.back(user)
            continue
        if not some_picks.handles(user) or not watched(user):
            continue
        prop = some_picks.prop(user)
        if getattr(user, prop)[0] is not base:
            continue
        some_picks.bring_back(user)
        if not _lost(_picks(user, prop)):
            some_picks.say_cut(user, _in_order(user, prop))
            if more:
                _take_pieces(user, prop)


def waiting(doc):
    """A step goes on without a face or edge it lost: after an Undo / Redo that is looked for again
    even when nothing is left to compute (put_back)."""
    try:
        return bool(_WAITS.of(doc))
    except Exception:
        return False


_WAITS = change_log.Chosen(lambda obj: sketch_kept.kept(obj) or getattr(obj, some_picks.MISSING, ""), shapes=False)


def go_on_without(doc):
    """After a timeline operation: steps that lost some of their picks go on with the others."""
    changed = False
    for obj in _steps_of_bodies(doc):
        changed = _go_on_without(obj) or changed
    return changed


def _go_on_without(obj):
    changed = False
    if watched(obj) and curves.is_sketch(obj):
        changed = sketch_kept.keep(obj)
        changed = projected_curves.check(obj, drop=True) or changed
    if some_picks.handles(obj) and watched(obj):
        prop = some_picks.prop(obj)
        before = ((_DURING.get(obj.Document.Name) or ({},))[0].get(obj.Name) or {}).get(prop)
        records = _records(obj, each=True).get(prop)
        if not records or not all(records):
            records = before
        changed = _all_or_some(obj, records) or changed
    return changed


def _all_or_some(obj, records):
    """A pick of `obj` is gone: every piece there is now of the face it was a piece of, else the picks that are left."""
    if some_picks.every_piece(obj, records):
        _pieces_taken(obj)
        return True
    return some_picks.go_on_without(obj, records)


def failed_behind(obj):
    """put_back and go_on_without for one step, or sketch, that stands behind a step in error and failed too, before
    what is built on it is computed. True when its picks changed (the caller computes it again). FreeCAD had left it
    out, so it fails only when all of the design is computed without that step: a sketch on a face of a deleted boss
    kept its plane only after that, and all behind it was computed a second time."""
    if not (_in_body(obj) or _stands_outside(obj)):
        return False
    passes = obj.Document.Name in _PASSING
    _PASSING.discard(obj.Document.Name)  # (a pick written here is no doing of FreeCAD's: computing())
    try:
        return _put_back(obj) or _go_on_without(obj)
    except Exception as exc:
        log("%s: its picks stay as they are: %s" % (obj.Label, exc))
        return False
    finally:
        if passes:
            _PASSING.add(obj.Document.Name)


def follow_copies(obj):
    """A pattern before `obj` was computed: its picks on that pattern's copies stay with their
    copy, or are lost with it (pattern_copies.py), before `obj` itself is computed. FreeCAD
    names another copy's face in their place without marking anything lost. (A sketch's
    projected curves cannot be renamed: what is lost of them is projected again, refind.)"""
    if _PAUSED[0] > 0 or not watched(obj):
        return False
    props = [p for p in _link_props(obj) if p != "ExternalGeometry" and _picks(obj, p)]
    return bool(props and curves.refind(obj, props, memory=PICKS, copies=True))


def reattach(doc):
    """Sketches (a Hole's own point sketch too) that lost the face they lie on though it is
    still there, in the very same place: put on it again. True when one was. A Delete or a
    Suppress pauses the finding again (what they take away must stay lost), but it also renames
    faces it does not touch: a plate joined to a pipe, the pipe deleted, and the plate's screw
    holes hung on a name that was gone: the holes and the deleted pipe stayed in the part and
    nothing said why (2026-12-21)."""
    import json

    from . import refind as finder

    changed = False
    for sketch in doc.findObjects("Sketcher::SketchObject"):
        prop = "AttachmentSupport"
        try:
            picked = _picks(sketch, prop)
            if not picked or PICKS not in sketch.PropertiesList or not _lost(picked):
                continue
            if not watched(sketch):
                continue
            rows = json.loads(getattr(sketch, PICKS, "") or "{}").get(prop) or []
            there = True
            for linked, sub in picked:
                short = curves._element(sub)
                if not (sub.startswith("?") or not curves._exists(linked, short)):
                    continue
                rec = next((r for n, s, r in rows if n == linked.Name and s == short), None)
                pool = finder.pool_of(linked.Shape, linked)
                found = finder.on_its_plane(finder.find_again(pool, rec), prop, pool, rec) if rec else None
                there = there and found is not None and found.why in finder.SURE
            if there and curves.refind(sketch, [prop], memory=PICKS):
                changed = True
        except Exception as exc:
            log("%s: could not look for its face: %s" % (sketch.Label, exc))
    return changed


def _projections(sketch):
    """[(object, element as the link has it, "?Edge3" for a lost one)] of what a sketch has projected."""
    return [
        (o.Name, s)
        for o, subs in curves._items(sketch.ExternalGeometry)
        for s in subs
        if o is not None
    ]


def _note_new_order(sketch, before, names):
    """Edges were projected again: they stand last in the sketch's list now, or two of them changed
    places. What is remembered of each is put in that order (`before`: _projections() then, `names`: {(object,
    element as it was called): its name now}); else the next look takes each for the one beside it, and a sketch
    on a folded wall lost two of its edges when the sheet got thicker."""
    import json

    data = json.loads(getattr(sketch, PICKS, "") or "{}")
    rows = data.get("ExternalGeometry") or []
    if len(rows) != len(before):
        return
    known = {(one[0], names.get(one, one[1])): row[2] for one, row in zip(before, rows)}
    after = _projections(sketch)
    if len(known) != len(rows) or set(after) != set(known):
        return
    data["ExternalGeometry"] = [[o, curves._element(sub), known[(o, sub)]] for o, sub in after]
    setattr(sketch, PICKS, json.dumps(data, sort_keys=True))


def _projected_again(sketch, linked, wrong):
    """The curves of `sketch` projected from elements of `linked` that are other elements now
    (`wrong`: _wrong's): the right elements projected, the constraints on each curve moved to
    the right one's, and the curves of the wrong ones taken out."""
    import json

    import Sketcher

    names = {short: name for _e, _k, _linked, short, name in wrong}
    if not names:
        return
    before = _projections(sketch)
    refs = json.loads(getattr(sketch, PROJECTED, "") or "{}")
    types = list(getattr(sketch, "ExternalTypes", []) or [])
    rows = [s for o, subs in curves._items(sketch.ExternalGeometry) for s in subs if o is linked]
    places = {}
    k = -1
    for _owner, subs in curves._items(sketch.ExternalGeometry):
        for sub in subs:
            k += 1
            if _owner is linked:
                places[curves._element(sub)] = k

    def ids(short):
        """The curves projected from the element that was `short`, by their references."""
        mine = set(refs.get("%s.%s" % (linked.Name, short)) or [])
        geos = list(sketch.ExternalGeo)
        return [
            -(i + 1)
            for i, geo in enumerate(geos)
            if i >= 2 and Sketcher.ExternalGeometryFacade(geo).Ref in mine
        ]

    there = {curves._element(s) for s in rows}
    old = {short: ids(short) for short in names}
    if not all(old.values()):
        return  # (its curves cannot be told: they stay as they are)
    remap = {}
    for short, name in names.items():
        if name in there:
            new = ids(name)  # (projected already: two of them changed places)
        else:
            facade = Sketcher.ExternalGeometryFacade(sketch.ExternalGeo[-old[short][0] - 1])
            place = places.get(short, -1)
            crossing = 0 <= place < len(types) and types[place] == 1
            had = len(sketch.ExternalGeo)
            sketch.addExternal(linked.Name, name, bool(facade.testFlag("Defining")), crossing)
            new = [-(i + 1) for i in range(had, len(sketch.ExternalGeo))]
        remap.update(zip(old[short], new))
    moved = []
    for constraint in sketch.Constraints:
        for attr in ("First", "Second", "Third"):
            value = getattr(constraint, attr)
            if value in remap:
                setattr(constraint, attr, remap[value])
        moved.append(constraint)
    sketch.Constraints = moved
    kept = {names.get(short, short) for short in there}
    for short in names:
        if short not in kept:
            gone = ids(short)
            if gone:
                sketch.delExternal(max(gone))  # (FreeCAD deletes every curve of the link)
    _note_new_order(sketch, before, {
        (o, sub): names[curves._element(sub)] for o, sub in before
        if o == linked.Name and curves._element(sub) in names
    })  # fmt: skip


def _dropped(sketch, memory, refs, geos, lost):
    """[(part, element, record, cut by the sketch's plane)] of the projected elements FreeCAD took
    out of the sketch's links when it computed the sketch without them (their curves stay, marked
    missing). `lost`: those still in the links."""
    import Sketcher

    missing = set()
    for geo in geos[2:]:
        facade = Sketcher.ExternalGeometryFacade(geo)
        if facade.testFlag("Missing") and not _resolves(sketch.Document, facade.Ref):
            missing.add(facade.Ref)
    found = []
    for name, short, rec in memory if missing else ():
        key = "%s.%s" % (name, short)
        linked = sketch.Document.getObject(name)
        if linked is None or (name, short) in lost or not missing & set(refs.get(key) or []):
            continue
        found.append((linked, short, rec, key in (refs.get(CROSSING) or [])))
    return found


def _refind_projected(sketch, exact=False):
    """The projected curves of `sketch` whose element FreeCAD lost, projected again from the
    element found again (refind.find_again); the constraints on each lost curve move to its
    new copy and the lost curve goes. True when one was."""
    import json

    from . import refind as finder, sketch_auto_project

    try:
        import Sketcher

        memory = json.loads(getattr(sketch, PICKS, "") or "{}").get("ExternalGeometry") or []
        refs = json.loads(getattr(sketch, PROJECTED, "") or "{}")
        geos = list(sketch.ExternalGeo)
        types = list(getattr(sketch, "ExternalTypes", []) or [])
        entries = curves._items(sketch.ExternalGeometry)
    except Exception:
        return False
    done, before, names = False, _projections(sketch), {}
    lost = []  # (part, element, record, cut by the sketch's plane rather than projected)
    k = -1
    for linked, subs in entries:
        for sub in subs:
            k += 1
            if sub.startswith("?") and linked is not None:
                short = curves._element(sub)
                rec = next((r for n, s, r in memory if n == linked.Name and s == short), None)
                lost.append((linked, short, rec, k < len(types) and types[k] == 1))
    lost += _dropped(sketch, memory, refs, geos, [(o.Name, s) for o, s, _r, _c in lost])
    for linked, short, rec, crossing in lost:
        if rec is not None:
            taken = {
                curves._element(s)
                for o, subs in curves._items(sketch.ExternalGeometry)
                for s in subs
                if o is linked and not s.startswith("?")
            }
            result = finder.find_again(finder.pool_of(linked.Shape, linked), rec, taken)
            if exact and result.why not in finder.SURE:
                continue
            finder.tell(sketch, linked, short, result)
            if result.name is None:
                continue
            mine = set(refs.get("%s.%s" % (linked.Name, short)) or [])
            old = [
                -(i + 1)
                for i, geo in enumerate(geos)
                if i >= 2 and Sketcher.ExternalGeometryFacade(geo).Ref in mine
            ]
            if not old:
                continue  # (its curves cannot be told: they stay as they are)
            try:
                facade = Sketcher.ExternalGeometryFacade(geos[-old[0] - 1])
                defining = bool(facade.testFlag("Defining"))
                if (
                    sketch_auto_project.put_in_place(
                        sketch, old, linked, result.name, defining, crossing
                    )
                    is None
                ):
                    continue
                geos = list(sketch.ExternalGeo)
                done = True
                names[(linked.Name, "?" + short)] = result.name
            except Exception as exc:
                log(
                    "%s: %s of %s not projected again: %s"
                    % (sketch.Label, short, linked.Label, exc)
                )
    if done:
        _note_new_order(sketch, before, names)
    return done


def _surface_goes_on(obj):
    """A suppressed step gives the body as it was before it; FreeCAD does so only for a solid. On a
    surface body a Scale, a Move Face or a Split came out empty, and the whole body was gone."""
    if not getattr(obj, "Suppressed", False) or not obj.Shape.isNull():
        return
    if obj.Document.Restoring or obj.Document.Transacting:
        return  # (the file, or the undo step, brings its own shape)
    base = getattr(obj, "BaseFeature", None)
    if base is not None and not base.Shape.isNull() and base.Shape.Faces:
        obj.Shape = base.Shape.copy()


class Keeper:
    """Document observer: remembers picks after each good compute and repairs a lost one
    as soon as the step that made it lost has been computed (before the step itself)."""

    quietWhileRestoring = True  # (core patch 88: FreeCAD does not even call it for each value read from a file)

    def __init__(self):
        self._pending = set()  # (document, object, property) marked lost
        self._patterned = set()  # documents a pattern was computed in, in this recompute
        self._before = {}  # (document, object) -> _numbering of its shape before this recompute
        self._numbered = {}  # (document, object without element names) -> as many as before?
        self._since = {}  # (document, object) -> _numbering of its shape when no step after it waited yet
        self._renamed = set()  # (document, object, property) of picks renamed in this recompute
        self._were_lost = {}  # (document, object) -> {(object, property)} of lost picks on it
        self._undone = set()  # documents whose last change was an Undo or a Redo
        self._whole = set()  # (document, body) whose _never_noted were gone through in this recompute
        self._hushed = {}  # (document, object) -> timeline_ops.quiet, while its Shape is set
        self._stopped = _Stopped(self)  # what was noted when a person stopped a recompute
        self._computed = set()  # (document, object) computed in this recompute
        self._aside = {}  # (document, body) -> _Aside, while a dialog shows the body as it was at the marker
        self._going_back = set()  # documents whose dialog closes with OK just now (marker_back)

    def _hush(self, obj):
        """The Shape of `obj` is set next: FreeCAD writes a red "missing element reference" about each
        pick on it that it does not find by its name, a moment before it is found again here. What
        stays lost is said in the timeline."""
        key = (obj.Document.Name, obj.Name)
        if key in self._hushed or not computing(obj.Document):
            return
        if any(PICKS in user.PropertiesList for user in obj.InList):
            from . import timeline_ops

            self._hushed[key] = timeline_ops.quiet().__enter__()

    def _speak(self, doc_name, name=None):
        for key in [k for k in self._hushed if k[0] == doc_name and name in (None, k[1])]:
            self._hushed.pop(key).__exit__()

    def slotUndoDocument(self, doc):
        from . import preview

        self._undone.add(doc.Name)
        if not preview.holding(doc):
            pattern_copies.taken_back(doc.Name)
        self._stopped.taken_back(doc)

    slotRedoDocument = slotUndoDocument

    def slotAbortTransaction(self, doc):
        """A dialog was cancelled: every step has the shape again that it had before the first preview."""
        from . import preview

        if preview.holding(doc):
            self._stopped.put_back(doc.Name)
            return  # (an undo step within a dialog that stays open)
        pattern_copies.taken_back(doc.Name)
        self._all_computed(doc.Name)
        self.whole(doc.Name)
        self._stopped.taken_back(doc)

    def slotOpenTransaction(self, doc, _name):
        self._undone.discard(doc.Name)

    def slotStartSaveDocument(self, doc, _filename):
        try:
            self._stopped.saving(doc)
        except Exception as exc:
            log("the steps that wait: what they need to know is not in the file: %s" % exc)

    def slotCreatedObject(self, obj):
        if doc_epoch.reading(obj):
            pattern_copies.being_read(obj.Document.Name)
        elif not _busy(obj.Document):
            _EARLIER.pop((obj.Document.Name, obj.Name), None)  # (one of that name that was deleted)
            self._stopped.another(obj)

    def slotBeforeChangeObject(self, obj, prop):
        if doc_epoch.reading(obj):
            return
        if prop == "Shape":
            self._stopped.shape_changes(obj)
            pattern_copies.shape_changes(obj)
            self._shape_changes(obj)
            try:
                self._hush(obj)
            except Exception:
                pass
        else:
            self._name_changes(obj, prop)
            try:
                if prop == "ExternalGeo" and "Recompute" in obj.State and computing(obj.Document):
                    projected_curves.changes(obj)
                sketch_sides.note(obj, prop)
            except Exception:
                pass

    def _name_changes(self, obj, prop):
        """FreeCAD is about to rename picks of `obj`: noted when they are the remembered ones."""
        try:
            if prop in NOT_PICKS or not computing(obj.Document):
                return
            if (obj.Document.Name, obj.Name, prop) in self._renamed:
                return
            memory = curves.MEMORY if curves.MEMORY in obj.PropertiesList else PICKS
            if memory not in obj.PropertiesList:
                return
            if not obj.getTypeIdOfProperty(prop).startswith("App::PropertyLinkSub"):
                if prop != "Support" or not _is_binder(obj):
                    return
            if None not in _records(obj, memory, each=True).get(prop, [None]):
                self._renamed.add((obj.Document.Name, obj.Name, prop))
        except Exception:
            pass

    def _shape_changes(self, obj):
        try:
            key = (obj.Document.Name, obj.Name)
            if key in self._before or _busy(obj.Document) or curves.is_sketch(obj):
                return
            self._never_noted(obj)
            self._before[key] = _numbering(obj.Shape)
            self._were_lost[key] = {
                (user.Name, prop)
                for user in {user.Name: user for user in obj.InList}.values()
                if PICKS in user.PropertiesList
                for prop in _link_props(user)
                if any(o is obj and s.startswith("?") for o, s in _picks(user, prop))
            }
            if self._before[key] is not None:
                # (a design made before its steps were watched: their picks are still right now)
                for user in {user.Name: user for user in obj.InList}.values():
                    named = some_picks.name_by_number(user)
                    if operating(obj.Document) and not named:
                        continue
                    if named or PICKS not in user.PropertiesList or _of_before(user):
                        _remember_picks(user)
                        _noted_late(user)
        except Exception:
            pass

    def _never_noted(self, step):
        """What stands on the finished part from outside and was never noted (a milling contour of a design made
        before operations noted their edges) is, while no step of the part is computed yet: when the part itself
        gets its new shape its last step has it already, and what is on a pattern's copy cannot be told."""
        body = step.getParentGeoFeatureGroup()
        if body is None or body.TypeId != "PartDesign::Body" or operating(step.Document):
            return
        key = (step.Document.Name, body.Name)
        if key in self._whole:
            return
        self._whole.add(key)
        for user in {user.Name: user for user in body.InList}.values():
            if _stands_outside(user) and (PICKS not in user.PropertiesList or _of_before(user)):
                _remember_picks(user)
                _noted_late(user)

    def slotChangedObject(self, obj, prop):
        if doc_epoch.reading(obj):
            return  # (the picks come with what was remembered of them: pattern_copies.being_read)
        if prop == "Shape":
            if self._hushed:
                self._speak(obj.Document.Name, obj.Name)
            pattern_copies.shape_changed(obj)
        if prop in NOT_PICKS:
            return
        if prop == "ExternalGeo" and computing(obj.Document):
            if "Recompute" not in obj.State:
                return  # (a curve is added or taken out by its number: no computing of the sketch)
            try:  # (FreeCAD has projected it again and solves it next)
                if projected_curves.took_away(obj):
                    return
                between = _busy(obj.Document) or operating(obj.Document)
                projected_curves.check(obj, drop=not between)
            except Exception as exc:
                log("%s: its sizes stay as they are: %s" % (obj.Label, exc))
            return
        try:
            if prop == "Support" and _is_binder(obj):
                if _busy(obj.Document) or PICKS not in obj.PropertiesList:
                    return
                key = (obj.Document.Name, obj.Name)
                if not computing(obj.Document):  # (FreeCAD empties a lost pick in a recompute)
                    _CHOSEN.add(key)
                    return
            elif not obj.getTypeIdOfProperty(prop).startswith("App::PropertyLinkSub"):
                return
            else:
                pattern_copies.pick_changed(obj, prop, by_person=not _set_by_us(obj.Document))
            if _busy(obj.Document) or PICKS not in obj.PropertiesList:
                return
            if obj.Document.HasPendingTransaction:
                if not (computing(obj.Document) or operating(obj.Document)):
                    _EARLIER.pop((obj.Document.Name, obj.Name), None)  # (picked anew, by a person)
                    self._renamed.discard((obj.Document.Name, obj.Name, prop))
            if prop == "AttachmentSupport" and not operating(obj.Document):
                sketch_kept.picked(obj)
            if _lost(_picks(obj, prop)):
                self._pending.add((obj.Document.Name, obj.Name, prop))
        except Exception:
            pass

    def slotRecomputedObject(self, obj):
        if obj.Document.Recomputing:  # (not one computed by itself)
            self._computed.add((obj.Document.Name, obj.Name))
        if self._hushed:
            self._speak(obj.Document.Name)
        try:
            if curves.is_sketch(obj) and (sketch_lies.settle(obj) or sketch_sides.settle(obj)):
                return  # (computed again from there: this was called for that already)
            _surface_goes_on(obj)
            revolve_guard.put_right(obj)
            coil_touch.put_right(obj)
            self.has_shape(obj)
            remember(obj)
        except Exception as exc:
            from . import _remember

            _remember("info", "picks: %s" % exc)  # no-tr

    def has_shape(self, obj):
        """`obj` was computed, or got the shape of the step before it because it failed
        (timeline_ops): the picks of the steps on it are put right before they are computed."""
        doc = obj.Document
        aside = None
        if doc.Name in self._going_back and not _busy(doc):
            aside = self._aside.pop((doc.Name, obj.Name), None)
            if aside is not None:
                aside.give_back(self, obj)
        if not (_busy(doc) or operating(doc)):
            _put_in_before(obj)
        self._look_again(obj)
        if self._pending:
            self._fix(doc, obj)
        if pattern_copies.repeats(obj):
            self._patterned.add(doc.Name)
        if doc.Name in self._patterned:
            self._follow(doc, obj)
        key = (doc.Name, obj.Name)
        if key not in self._before:
            return
        before = self._before.pop(key)
        if aside is not None:
            before = aside.numbering
        self._still_that_one(obj, self._were_lost.pop(key, ()))
        # (a timeline operation puts them right once it has settled: put_back)
        if _busy(doc) or operating(doc):
            return
        on_copy = None
        if doc.Name in self._patterned:
            on_copy = lambda rec: "p" in rec  # noqa: E731  (_follow's)
        now = self._numbered_now(obj, before)
        _renumbered(obj, before, on_copy, self._numbers_below(obj), self._renamed)
        if self._pending:  # (lost now, by our own word: the step goes on without)
            self._fix(doc, obj)
        # (a step just put in, before a chamfer, has no numbers of before: it can have cut its edge too;
        # a slot opened to the side cuts the edge there and leaves the part with fewer edges than before)
        how_many(doc, obj, bool(now and (before is None or now[1:] != before[1:])))

    def _numbered_now(self, obj, before):
        """`obj` has another shape than the one numbered so `before`: noted for the steps to come."""
        key, now = (obj.Document.Name, obj.Name), _numbering(obj.Shape)
        since = self._since.setdefault(key, before)
        if now is not None and not (now[0] and since is not None and since[0]):
            self._numbered[key] = since is not None and since[1:] == now[1:]
        else:
            self._numbered.pop(key, None)
        return now

    def _still_that_one(self, obj, lost):
        """The picks on `obj` that were lost until now (`lost`) and that FreeCAD found by their old
        names: a name can be another element's by now."""
        if _busy(obj.Document) or operating(obj.Document):
            return
        for name, prop in lost:
            user = obj.Document.getObject(name)
            if user is None or not watched(user) or prop == "ExternalGeometry":
                continue
            records = _in_order(user, prop)
            if records and not _lost(_picks(user, prop)):
                _put_right(user, prop, records, only=obj)

    def _look_again(self, obj):
        """Steps that stayed red because every pick of theirs was gone: looked for again on what
        was computed now (the rim drawn again, the hole back in the sketch)."""
        if _busy(obj.Document):
            return
        for user in {user.Name: user for user in obj.InList}.values():
            if PICKS not in user.PropertiesList:
                continue
            red = "Invalid" in user.State or _stands_outside(user)
            for prop in _link_props(user):
                if not red and not some_picks.by_number(user, prop):
                    continue
                if any(linked is obj and sub.startswith("?") for linked, sub in _picks(user, prop)):
                    self._pending.add((user.Document.Name, user.Name, prop))

    def _numbers_below(self, obj):
        """None: no step under `obj` without element names was computed in this recompute; True:
        each has as many elements as before; False: one does not."""
        if not self._numbered:
            return None
        found, seen = None, 0
        while obj is not None and seen < 10000:
            below = "Tip" if obj.TypeId == "PartDesign::Body" else "BaseFeature"
            obj, seen = getattr(obj, below, None), seen + 1
            if obj is not None:
                same = self._numbered.get((obj.Document.Name, obj.Name))
                if same is not None:
                    found = same and found is not False
                    if not found:
                        return False
        return found

    def slotRecomputedDocument(self, doc):
        from . import blend_beside

        blend_beside.give_back(doc)  # (the edges of steps it did not let FreeCAD compute)
        self.recomputed(doc)

    def recomputed(self, doc, passed=False, pieces=False):
        """`passed`: the steps behind one in error are computed too. `pieces`: it went in pieces, maybe not to the end."""
        if self._hushed:
            self._speak(doc.Name)
        if doc.Name in _ONE:
            _ONE[doc.Name] = True  # (what was noted is for the pieces to come: one_recompute)
            return
        try:
            for kept in (self._before, self._were_lost):
                for key in [key for key in kept if key[0] == doc.Name]:
                    del kept[key]
            sketch_lies.computed(doc)
            pattern_copies.settled(doc.Name)
            lineage.recomputed(doc.Name)
            computed = {key[1] for key in self._computed if key[0] == doc.Name}
            self._computed = {key for key in self._computed if key[0] != doc.Name}
            if self._since and not passed and _broken_off(doc, computed):
                self._stopped.waiting.add(doc.Name)
            if self._stopped.goes_on(doc, pieces):
                # (in the undo step of the picks themselves: an Undo and a Redo bring back the names and what is
                # remembered under them together. Left out, a chamfer went to another edge after both, 2026-12-31)
                self._called_as_now(doc)
                return
            wait = _wait_for_ok(doc) | (_behind_red(doc) if self._since and not passed else set())
            if not wait:
                self._all_computed(doc.Name)
            self._called_as_now(doc, wait)
            self._renamed = {key for key in self._renamed if key[0] != doc.Name}
            self._pending = {p for p in self._pending if p[0] != doc.Name}
            self._whole = {key for key in self._whole if key[0] != doc.Name}
            for name in () if operating(doc) else pattern_copies.picked_again(doc.Name):
                obj = doc.getObject(name)
                if obj is not None and "Invalid" in obj.State:
                    # (what it remembers is of the picks before: with these it would go to another copy)
                    _remember_picks(obj, failed=True)
        except Exception:
            pass

    def _called_as_now(self, doc, wait=None):
        """What is remembered of the picks FreeCAD gave other names is known by these: of the steps that failed, wait
        (`wait`; None: any may) or are suppressed, nothing else notes them."""
        for name, prop in [key[1:] for key in self._renamed if key[0] == doc.Name]:
            obj = doc.getObject(name)
            if obj is None or not watched(obj, also_off=True):
                continue
            if wait is None or "Invalid" in obj.State or name in wait or _off(obj):
                _call_as_now(obj, prop, curves.MEMORY if curves.MEMORY in obj.PropertiesList else PICKS)

    def _all_computed(self, name):
        """No step of the design waits: what was noted for the steps to come is over."""
        for kept in (self._numbered, self._since):
            for key in [key for key in kept if key[0] == name]:
                del kept[key]
        self._patterned.discard(name)

    def whole(self, name):
        """No body of the design is shown as it was at the marker."""
        self._going_back.discard(name)
        for key in [key for key in self._aside if key[0] == name]:
            del self._aside[key]

    def slotDeletedDocument(self, doc):
        try:
            _ONE.pop(doc.Name, None)
            in_pieces.forget_stop(doc)  # (its own watch may hear of it after this one)
            self._stopped.forget(doc.Name)
            self._all_computed(doc.Name)
            self.whole(doc.Name)
            self.slotRecomputedDocument(doc)
            from . import refind as finder, sketch_auto_project, timeline_ops

            finder.forget(doc.Name)
            lineage.forget(doc.Name)
            projected_curves.forget(doc.Name)
            sketch_sides.forget(doc.Name)
            sketch_lies.forget(doc.Name)
            for known in (_CHOSEN, some_picks.LOOKED):
                known.difference_update([key for key in known if key[0] == doc.Name])
            for key in [key for key in _EARLIER if key[0] == doc.Name]:
                del _EARLIER[key]
            self._undone.discard(doc.Name)
            pattern_copies.forget(doc.Name)
            # (without a window nothing else does it, and the next design of the same name took over
            # what the closed one's steps stood on)
            timeline_ops.forget(doc.Name)
            sketch_auto_project.forget(doc.Name)
        except Exception:
            pass

    @staticmethod
    def _follow(doc, just_computed):
        if _busy(doc):
            return
        for user in {user.Name: user for user in just_computed.InList}.values():
            if '"p":' in getattr(user, PICKS, ""):
                follow_copies(user)

    def _fix(self, doc, just_computed=None):
        mine = [p for p in self._pending if p[0] == doc.Name]
        for item in mine:
            self._pending.discard(item)
            target = doc.getObject(item[1])
            if target is not None and target is not just_computed:
                refind(target, [item[2]])
                if doc.Name in self._undone and _lost(_picks(target, item[2])):
                    if _PAUSED[0] == 0 and watched(target):
                        _as_it_was(target, item[2])
                if just_computed is not None and _to_come(target, item[2], just_computed):
                    self._pending.add(item)  # (its face may be there once that is computed)
                    continue
                if item[2] == "AttachmentSupport" and _PAUSED[0] == 0 and watched(target):
                    sketch_kept.keep(target)
                if item[2] == some_picks.prop(target) and _PAUSED[0] == 0 and watched(target):
                    _all_or_some(target, _records(target, each=True).get(item[2]))


def _to_come(target, prop, just_computed):
    """A step the picks of `target` are on is still to be computed in this recompute (after an
    Undo the steps come back one by one: a face looked for too early was taken for gone)."""
    steps = {linked for linked, _subs in curves._items(getattr(target, prop, None))}
    return any(o is not just_computed and "Touched" in o.State for o in steps if o is not None)


def _wait_for_ok(doc):
    """The names of the steps after the one whose dialog is open that are out of date by now: its previews leave them
    alone, and OK computes them (preview.hold). To them the previews and OK are ONE recompute."""
    from . import preview

    return preview.held_back(doc)


def _broken_off(doc, computed):
    """A recompute has ended before it came to all that waits: Esc in FreeCAD's own progress bar and "Abort the
    operation?", or only some steps were asked for. Its other steps wait as after a Stop, and nobody else says so.
    (Built later, a fillet among them went to the edge that had its number by then, without a word; 2026-12-31.)"""
    from . import timeline_ops

    left = [
        obj
        for obj in doc.Objects
        if "Touched" in obj.State and obj.isValid() and obj.Name not in computed and obj.getStatusString() != "Freezed"
        if PICKS in obj.PropertiesList or timeline_ops._is_solid_step(obj)
    ]
    if not left:
        return False
    # (what stands on a step in error is _behind_red's)
    others = {user.Name for red in doc.Objects if not red.isValid() for user in red.InListRecursive}
    return not {obj.Name for obj in left} <= others | _wait_for_ok(doc)


def _behind_red(doc):
    """The names of what FreeCAD left out because a step before it failed. It is computed as soon as the recompute is
    over (timeline_ops.settle), and what was noted is for it too. (With one step in error in a design, what stood on
    the steps and the bodies behind it went to other edges and faces without a word.) So is the step in error itself
    until it has the shape before it. (After a Stop that can be all that is left to do, and nothing is marked: a fillet
    behind it stayed on the number of its edge, another edge by then; 2026-12-31.)"""
    from . import timeline_ops as ops

    left, red = set(), False
    for obj in doc.Objects:
        if not obj.isValid():
            red = True
            if not ops._is_solid_step(obj) or ops.is_suppressed(obj) or ops.passed_on(obj):
                continue
        elif "Touched" not in obj.State:
            continue
        left.add(obj.Name)
    return left if red else set()


class _Stopped:
    """A person stopped a recompute that went in pieces (in_pieces.stopped): the steps that were not computed wait, and
    what was noted while the others were is what these need to know, whenever they are computed: with the next change
    or with Compute All. (Forgotten at the Stop, a chamfer computed later went to another edge without a word.)

    A dialog that is cancelled then, and Undo and Redo, can bring the design back as it was at a Stop. It is when the
    steps noted, those that waited and those just put back have the very shapes they had: what was noted then holds
    again. Else (what a Stop had left was computed after an Undo, and then came a Redo) the steps that were put back
    count as computed just now for those that wait and were not.

    A design saved with steps that wait keeps what was noted in its file (what waits is computed once it is open)."""

    MOST = 8  # so many Stops of a design are kept
    KEY = "Fission180WaitingSteps"  # (in Document.Meta: it is no step of Undo)

    def __init__(self, keeper):
        self.keeper = keeper
        self.waiting = set()  # designs with steps that wait since a Stop, and with what was noted for them
        self._at = {}  # design -> [(what was noted, {step: its shape})] at its last Stops
        self._last = {}  # design -> the last Stop that is in there (in_pieces.asked_to_stop)
        self._before = {}  # design -> {step: its shape before the Undo, Redo or Cancel that is going on}

    def goes_on(self, doc, pieces=False):
        """A recompute has ended (`pieces`: those of one, which a person can have stopped, or typed the next value in
        between). True: steps wait for what is noted."""
        name = doc.Name
        if not (pieces or name in self.waiting or in_pieces.asked_to_stop(doc)):
            return False
        failed_steps.recomputed(doc)  # (which steps failed just now: timeline_ops' observer hears of it after this one)
        left, stop = in_pieces.waiting(doc), in_pieces.asked_to_stop(doc)
        if not stop:  # (what waits for the OK of a dialog is _wait_for_ok's)
            left = set(left) - _wait_for_ok(doc)
        if not left:
            self.waiting.discard(name)
            return False
        self.waiting.add(name)
        if stop and stop != self._last.get(name):
            self._as_now(doc, left)
        return True

    def _as_now(self, doc, left=None):
        """What is noted now holds again whenever the design is as it is now."""
        name, noted = doc.Name, self._noted(doc.Name)
        steps = {key[1] for key in noted[0]}.union(in_pieces.waiting(doc) if left is None else left)
        shapes = {o.Name: o.Shape for o in doc.Objects if hasattr(o, "Shape")}
        self.waiting.add(name)
        self._last[name] = in_pieces.asked_to_stop(doc)
        self._at[name] = self._at.get(name, [])[1 - self.MOST :] + [(noted, steps, shapes)]

    def shape_changes(self, obj):
        """The shape of `obj` is about to change."""
        name = obj.Document.Name
        if (name in self._at or name in self.waiting) and obj.Document.Transacting and not curves.is_sketch(obj):
            self._before.setdefault(name, {}).setdefault(obj.Name, obj.Shape)

    def put_back(self, name):
        """{step: its shape before} of those an Undo, a Redo or a Cancel gave another one just now."""
        return self._before.pop(name, {})

    def taken_back(self, doc):
        """A dialog was cancelled, or Undo, or Redo."""
        name, before = doc.Name, self.put_back(doc.Name)
        if name not in self._at and name not in self.waiting:
            return
        try:
            for noted, steps, shapes in reversed(self._at.get(name, [])):
                if self._is_as_then(doc, steps.union(before), shapes):
                    self._note(name, noted)
                    self.waiting.add(name)
                    return
            wait = set(in_pieces.waiting(doc)).difference(before)
            under = _under(doc, wait) if before else set()
            if under.isdisjoint(before):
                self._note(name, ({}, {}, set(), set(), set(), set()))
                self.waiting.discard(name)
                return
            for step in under.intersection(before):
                obj = doc.getObject(step)
                self.keeper._numbered_now(obj, _numbering(before[step]))
                if pattern_copies.repeats(obj):
                    self.keeper._patterned.add(name)
            self.waiting.add(name)
        except Exception as exc:
            log("the picks after a stop: %s" % exc)

    def another(self, obj):
        """`obj` is new, and may have the name of one that was deleted."""
        key = (obj.Document.Name, obj.Name)
        if key[0] in self.waiting:
            self.keeper._numbered.pop(key, None)
            self.keeper._since.pop(key, None)
            self.keeper._renamed = {pick for pick in self.keeper._renamed if pick[:2] != key}

    def forget(self, name):
        self.waiting.discard(name)
        self._at.pop(name, None)
        self._last.pop(name, None)
        self.put_back(name)

    def saving(self, doc):
        import json

        before = dict(doc.Meta)
        kept = {key: text for key, text in before.items() if key != self.KEY}
        if doc.Name in self.waiting:
            numbered, since, renamed, pending, whole, patterned = self._noted(doc.Name)
            noted = [
                *([[key[1], known] for key, known in kept.items()] for kept in (numbered, since)),
                *map(_unnamed, (renamed, pending, whole)),
            ]
            kept[self.KEY] = json.dumps([*noted, bool(patterned)])
        if kept != before:
            doc.Meta = kept

    def opened(self, doc):
        """A design was opened, or read again from its file. (Told twice: by then nothing waits any more, or all.)"""
        import json

        name, text = doc.Name, doc.Meta.get(self.KEY)
        if not text or not in_pieces.waiting(doc):
            return
        numbered, since, renamed, pending, whole, patterned = json.loads(text)
        picks = [{(name, *key) for key in kept} for kept in (renamed, pending, whole)]
        numbered = {(name, step): same for step, same in numbered}
        since = {(name, step): known and tuple(known) for step, known in since}
        self._note(name, (numbered, since, *picks, {name} if patterned else set()))
        self._as_now(doc)

    def _noted(self, name):
        keeper = self.keeper
        numbered, since = (
            {key: known for key, known in kept.items() if key[0] == name} for kept in (keeper._numbered, keeper._since)
        )
        picks = [{key for key in kept if key[0] == name} for kept in (keeper._renamed, keeper._pending, keeper._whole)]
        return (numbered, since, *picks, keeper._patterned & {name})

    def _note(self, name, noted):
        keeper, (numbered, since, renamed, pending, whole, patterned) = self.keeper, noted
        keeper._numbered = {**{key: same for key, same in keeper._numbered.items() if key[0] != name}, **numbered}
        keeper._since = {**{key: known for key, known in keeper._since.items() if key[0] != name}, **since}
        keeper._renamed = {key for key in keeper._renamed if key[0] != name} | renamed
        keeper._pending = {key for key in keeper._pending if key[0] != name} | pending
        keeper._whole = {key for key in keeper._whole if key[0] != name} | whole
        keeper._patterned = keeper._patterned - {name} | patterned

    @staticmethod
    def _is_as_then(doc, steps, shapes):
        for name in steps:
            then = shapes.get(name)
            now = getattr(doc.getObject(name), "Shape", None)
            if (now is None) != (then is None):
                return False
            # (not isSame(): an Undo that sets a body's place may leave the same shape at the same place, given anew)
            if now is not None and not (now.isPartner(then) and now.Placement.isSame(then.Placement, 1e-9)):
                return False
        return True


def _under(doc, names):
    """The names of all that these steps are made from."""
    found, left = set(), [doc.getObject(name) for name in names]
    while left:
        for obj in left.pop().OutList:
            if obj.Name not in found and obj.Document.Name == doc.Name:
                found.add(obj.Name)
                left.append(obj)
    return found


def _unnamed(keys):
    """...without the name of the design, which it has only while it is open."""
    return sorted(list(key[1:]) for key in keys)


_ONE = {}  # design whose recompute goes in several pieces -> True once one of them has ended


@contextlib.contextmanager
def one_recompute(doc):
    """The calls of doc.recompute() in this block are the pieces of ONE recompute. A step is told what happened to the
    ones before it by what was noted while these were computed (that their edges were numbered anew, which picks were
    given another name); all of it was forgotten at the end of a piece, and a chamfer computed in the next piece went to
    another edge without a word. Nested blocks: the outer one counts. It ends however the block is left; when a person
    stopped it, or the next value came before all steps were computed (a preview in turns, rest_in_turns.py), what was
    noted stays for the steps that wait (_Stopped)."""
    name = doc.Name
    if name in _ONE:
        yield
        return
    _ONE[name] = False
    try:
        yield
    finally:
        if _ONE.pop(name, False) and _keeper["observer"] is not None and name in App.listDocuments():
            _keeper["observer"].recomputed(doc, pieces=True)


_keeper = {"observer": None}


class _Aside:
    """What stands on the faces and edges of a whole body from outside, while the body is shown as it was at the marker
    for as long as a dialog is open (edit_marker). FreeCAD takes these picks along to the body as it is shown, and
    empties those that are not there. They follow from the whole body of before to the whole one after OK instead."""

    def __init__(self, body):
        shape = self.shape = body.Shape
        self.numbering = _numbering(shape)
        self.picks = []  # [(object, property, its entries, the names FreeCAD follows them by, are they remembered)]
        for user in {user.Name: user for user in body.InList}.values():
            if user is body or not (_is_binder(user) or watched(user, also_off=True)):
                continue
            memory = curves.MEMORY if curves.MEMORY in user.PropertiesList else PICKS
            for prop in _link_props(user):
                if prop == "ExternalGeometry":  # (read-only: found by its curves, projected_curves)
                    continue
                entries = [(linked, list(subs)) for linked, subs in _entries(user, prop)]
                known = [
                    [shape.getElementMappedName(s) if linked is body and curves._element(s) == s else "" for s in subs]
                    for linked, subs in entries
                ]
                if any(map(any, known)):
                    noted = _records(user, memory, each=True).get(prop) if memory in user.PropertiesList else None
                    self.picks.append((user.Name, prop, entries, known, bool(noted) and None not in noted))

    def give_back(self, keeper, body):
        """The body is whole again."""
        doc, shape = body.Document, body.Shape
        for name, prop, entries, known, noted in self.picks:
            user = doc.getObject(name)
            now = curves._items(getattr(user, prop, None)) if user is not None else ()
            if [(linked, len(subs)) for linked, subs in now] != [(linked, len(subs)) for linked, subs in entries]:
                continue
            of_now = [
                (linked, [k and shape.getElementIndexedName(k) or (k and "?" + sub or sub) for sub, k in zip(subs, ks)])
                for (linked, subs), ks in zip(entries, known)
            ]
            if _is_binder(user):  # (it has no name for a lost one)
                of_now = [(linked, ["" if sub.startswith("?") else sub for sub in subs]) for linked, subs in of_now]
            if of_now != [(linked, list(subs)) for linked, subs in now]:
                setattr(user, prop, of_now[0] if curves._single(getattr(user, prop)) else of_now)
            if noted and of_now != entries:
                keeper._renamed.add((doc.Name, name, prop))
            if _lost(_picks(user, prop)):
                keeper._pending.add((doc.Name, name, prop))


def put_aside(body):
    """`body` is about to be shown as it was at the marker, for as long as a dialog is open."""
    keeper, key = _keeper["observer"], (body.Document.Name, body.Name)
    if keeper is None or key in keeper._aside:
        return
    try:
        keeper._aside[key] = _Aside(body)
    except Exception as exc:
        log("%s: what stands on it: %s" % (body.Label, exc))


def not_aside(doc):
    """The dialog was cancelled: its undo step gives everything back."""
    if _keeper["observer"] is not None:
        _keeper["observer"].whole(doc.Name)


@contextlib.contextmanager
def marker_back(doc):
    """In this block the bodies are made whole again after a dialog: the marker goes back to where it was before."""
    keeper = _keeper["observer"]
    if keeper is not None:
        keeper._going_back.add(doc.Name)
    try:
        yield
    finally:
        if keeper is not None:
            keeper._going_back.discard(doc.Name)


@contextlib.contextmanager
def at_last(doc):
    """In this block what waited for the OK of a dialog is computed (preview.catch_up), after which nothing noted is
    for a step to come. (All of it can be computed already, as the marker went back.)"""
    keeper = _keeper["observer"]
    for key, aside in list(keeper._aside.items()) if keeper is not None else ():
        body = doc.getObject(key[1]) if key[0] == doc.Name else None
        if body is not None and not body.Shape.isPartner(aside.shape):
            # (the marker stood at that step already: nothing else computes the body once more, and what stands on it
            # is as FreeCAD left it)
            body.touch()
    try:
        with marker_back(doc):
            yield
    finally:
        if keeper is not None:
            keeper.whole(doc.Name)
            keeper.recomputed(doc)


def passed_through(obj):
    """`obj` failed and has the shape of the step before it now (timeline_ops): the steps after it
    find what they picked on that."""
    if _keeper["observer"] is not None:
        try:
            _keeper["observer"].has_shape(obj)
        except Exception as exc:
            log("%s: the picks on it stay as they are: %s" % (obj.Label, exc))


def install():
    """Watch every document (once)."""
    params_recompute.install()  # (only the steps a changed parameter reaches are computed)
    if _keeper["observer"] is None:
        from . import blend_beside, doc_opened

        _keeper["observer"] = Keeper()
        App.addDocumentObserver(_keeper["observer"])
        doc_opened.on_opened(_keeper["observer"]._stopped.opened)
        blend_beside.install()  # (after the Keeper: it looks at picks that are put right)
