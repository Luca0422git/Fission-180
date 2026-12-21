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

Steps that remember their picks in their own code (Sweep, Loft, Press Pull, the
constructions: curves.MEMORY) are left to it. No GUI code: the golden-model builder installs
the watcher too.
"""

import FreeCAD as App

from . import curves, log, pattern_copies

PICKS = "Fission180Picks"
PROJECTED = "Fission180PickedCurves"  # a sketch's projected curves: their FreeCAD references
_PAUSED = [0]  # > 0 while a timeline operation that keeps references itself runs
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


def _in_body(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return False
    return parent is not None and parent.TypeId == "PartDesign::Body"


def _link_props(obj):
    """Link properties of `obj` that can name elements of other objects."""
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
        value = getattr(obj, prop)
    except Exception:
        return out
    for linked, subs in curves._items(value):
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


def watched(obj):
    """True for a step or sketch of a body whose picks this module keeps."""
    try:
        if not _in_body(obj) or curves.MEMORY in obj.PropertiesList or _off(obj):
            return False
        return obj.isDerivedFrom("PartDesign::Feature") or curves.is_sketch(obj)
    except Exception:
        return False


def remember(obj):
    """After a good compute: where the elements `obj` picked are now."""
    during = _DURING.get(obj.Document.Name)
    if during is not None:
        during[1].add(obj.Name)  # (once the operation has settled: remember_now)
        return
    _remember_picks(obj)


def _remember_picks(obj):
    if not watched(obj):
        return
    state = list(getattr(obj, "State", []))
    if "Invalid" in state or "Error" in state:
        return
    props = [p for p in _link_props(obj) if _picks(obj, p)]
    if not props or any(_lost(_picks(obj, p)) for p in props):
        return  # nothing picked, or a pick is lost (its old place must stay remembered)
    curves.remember(obj, props, memory=PICKS)
    if curves.is_sketch(obj) and "ExternalGeometry" in props:
        _remember_projected(obj)


def _remember_projected(sketch):
    """{"object.EdgeN": [FreeCAD's references of the curves projected from it]}: which
    curves of the sketch a projected element made (to find them when its name is lost)."""
    import json

    try:
        import Sketcher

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
                data.setdefault("%s.%s" % (owner, plain), []).append(ref)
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
                refs = {r: key for key, rows in saved.items() for r in rows}
            except Exception:
                refs = {}
        name = "a projected curve"
        key = refs.get(ref)
        if key and "." in key:
            owner, plain = key.split(".", 1)
            linked = sketch.Document.getObject(owner)
            name = "%s of %s" % (plain, linked.Label if linked is not None else owner)
        if name not in names:
            names.append(name)
    return names


# {design name: ({step name: {property: [record of each pick]}}, {steps computed meanwhile})}
# during a timeline operation: what each step had picked when it began. What a step rests on half
# way through is not remembered as picked (remember); recompute_kept settles it first.
_DURING = {}


def operation_begins(doc):
    """A timeline operation starts (timeline_ops): the picks of every step as they are now."""
    before = {}
    for obj in _steps_of_bodies(doc):
        try:
            if watched(obj) and PICKS in obj.PropertiesList:
                records = _records(obj)
                if records:
                    before[obj.Name] = records
        except Exception:
            continue
    _DURING[doc.Name] = (before, set())


def operating(doc):
    """True in the middle of a timeline operation."""
    return doc.Name in _DURING


def operation_ends(doc_name):
    _DURING.pop(doc_name, None)


def _steps_of_bodies(doc):
    return [o for b in doc.Objects if b.TypeId == "PartDesign::Body" for o in b.Group]


def _records(obj):
    """{property: [record of each pick, in order]} where the memory of `obj` is of the picks it
    has now (a pick changed while the step was red is not in it)."""
    import json

    found = {}
    for prop, rows in json.loads(getattr(obj, PICKS, "") or "{}").items():
        picks = _picks(obj, prop)
        names = [sub.startswith("?") or curves._element(sub) for _linked, sub in picks]
        if rows and names == [row[1] for row in rows]:
            found[prop] = [row[2] for row in rows]
    return found


def remember_now(doc):
    """The operation has settled which elements its steps rest on: remembered now."""
    _before, computed = _DURING.get(doc.Name) or ({}, set())
    names = sorted(computed)
    computed.clear()
    for name in names:
        obj = doc.getObject(name)
        if obj is not None:
            _remember_picks(obj)


def _put_right(obj, prop, records):
    """The picks of `prop` that are lost, or are another element than the one they were when the
    operation began (refind.another_now), pointed at that one. True when one changed."""
    from . import refind as finder

    entries = curves._items(getattr(obj, prop, None))
    flat = [
        (e, k, linked, curves._element(sub), sub)
        for e, (linked, subs) in enumerate(entries)
        for k, sub in enumerate(subs)
        if linked is not None and not curves.is_sketch(linked) and curves._element(sub)
    ]
    if len(flat) != len(records):
        return False
    fixed = [(linked, list(subs)) for linked, subs in entries]
    taken, wrong = {}, []
    for (e, k, linked, short, sub), rec in zip(flat, records):
        lost = sub.startswith("?") or not curves._exists(linked, short)
        if lost or finder.another_now(finder.pool_of(linked.Shape), short, rec):
            wrong.append((e, k, linked, short, rec, lost))
        else:
            taken.setdefault(linked.Name, set()).add(short)
    changed = False
    for e, k, linked, short, rec, lost in wrong:
        used = taken.setdefault(linked.Name, set())
        result = finder.find_again(finder.pool_of(linked.Shape), rec, used)
        # (a lost one whose own step went stays lost, whatever is near: the timeline says so)
        if result.name is None or (lost and result.why not in (finder.SAME, finder.TOGETHER)):
            continue
        finder.tell(obj, linked, short, result)
        used.add(result.name)
        fixed[e][1][k] = result.name
        changed = True
    if changed:
        single = curves._single(getattr(obj, prop, None))
        setattr(obj, prop, fixed[0] if single else fixed)
    return changed


def put_back(doc):
    """After a timeline operation (its own rules decide which steps break: _PAUSED): the lost
    picks whose element is still there, at the very same place and of the same size, are
    pointed at it. FreeCAD names an element by the steps that made it: with a hole cut in early
    deleted or suppressed again, a sketch on a side face the hole never touched lost the face
    and stayed red for good. Picks that are another element now go back too (_put_right). True
    when a pick changed (the caller recomputes)."""
    before = (_DURING.get(doc.Name) or ({}, None))[0]
    changed = False
    for obj in _steps_of_bodies(doc):
        try:
            if watched(obj):
                for prop, records in before.get(obj.Name, {}).items():
                    if prop != "ExternalGeometry":  # (read-only: refind projects it again)
                        changed = _put_right(obj, prop, records) or changed
            changed = refind(obj, exact=True) or changed
        except Exception as exc:
            log("%s: its picks stay as they are: %s" % (obj.Label, exc))
    return changed


def refind(obj, props=None, exact=False):
    """Point `obj`'s lost picks at the elements found again; True if any changed. `exact`: only
    at the very same place (put_back)."""
    if _PAUSED[0] > 0 and not exact:
        return False
    if not watched(obj) or PICKS not in obj.PropertiesList:
        return False
    props = props or _link_props(obj)
    lost = [p for p in props if _lost(_picks(obj, p))]
    if not lost:
        return False
    projected = False
    if curves.is_sketch(obj) and "ExternalGeometry" in lost:
        lost.remove("ExternalGeometry")  # (read-only: projected again instead)
        projected = _refind_projected(obj, exact)
    changed = curves.refind(obj, lost, memory=PICKS, exact=exact) if lost else {}
    return bool(changed) or projected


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
                found = finder.find_again(finder.pool_of(linked.Shape), rec) if rec else None
                there = there and found is not None and found.why == "in the same place"
            if there and curves.refind(sketch, [prop], memory=PICKS):
                changed = True
        except Exception as exc:
            log("%s: could not look for its face: %s" % (sketch.Label, exc))
    return changed


def _refind_projected(sketch, exact=False):
    """The projected curves of `sketch` whose element FreeCAD lost, projected again from the
    element found again (refind.find_again); the constraints on each lost curve move to its
    new copy and the lost curve goes. True when one was."""
    import json

    from . import refind as finder

    try:
        import Sketcher

        memory = json.loads(getattr(sketch, PICKS, "") or "{}").get("ExternalGeometry") or []
        refs = json.loads(getattr(sketch, PROJECTED, "") or "{}")
        geos = list(sketch.ExternalGeo)
        types = list(getattr(sketch, "ExternalTypes", []) or [])
        entries = curves._items(sketch.ExternalGeometry)
    except Exception:
        return False
    done = False
    k = -1
    for linked, subs in entries:
        taken = {curves._element(s) for s in subs if not s.startswith("?")}
        for sub in subs:
            k += 1
            if not sub.startswith("?") or linked is None:
                continue
            short = curves._element(sub)
            rec = next((r for n, s, r in memory if n == linked.Name and s == short), None)
            if rec is None:
                continue
            result = finder.find_again(finder.pool_of(linked.Shape), rec, taken)
            if exact and result.why != finder.SAME:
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
                intersection = k < len(types) and types[k] == 1
                before = len(sketch.ExternalGeo)
                sketch.addExternal(linked.Name, result.name, defining, bool(intersection))
                made = len(sketch.ExternalGeo) - before
                if made <= 0:
                    continue
                remap = {g: -(before + j + 1) for j, g in enumerate(old[:made])}
                moved = []
                for constraint in sketch.Constraints:
                    for attr in ("First", "Second", "Third"):
                        value = getattr(constraint, attr)
                        if value in remap:
                            setattr(constraint, attr, remap[value])
                    moved.append(constraint)
                sketch.Constraints = moved
                sketch.delExternal(max(old))  # (FreeCAD deletes every curve of the link)
                taken.add(result.name)
                geos = list(sketch.ExternalGeo)
                done = True
            except Exception as exc:
                log(
                    "%s: %s of %s not projected again: %s"
                    % (sketch.Label, short, linked.Label, exc)
                )
    return done


class Keeper:
    """Document observer: remembers picks after each good compute and repairs a lost one
    as soon as the step that made it lost has been computed (before the step itself)."""

    def __init__(self):
        self._pending = set()  # (document, object, property) marked lost
        self._patterned = set()  # documents a pattern was computed in, in this recompute

    def slotBeforeChangeObject(self, obj, prop):
        if prop == "Shape":
            pattern_copies.shape_changes(obj)

    def slotChangedObject(self, obj, prop):
        if prop == "Shape":
            pattern_copies.shape_changed(obj)
        if prop in NOT_PICKS:
            return
        try:
            if not obj.getTypeIdOfProperty(prop).startswith("App::PropertyLinkSub"):
                return
            pattern_copies.pick_changed(obj, prop)
            if _busy(obj.Document) or PICKS not in obj.PropertiesList:
                return
            if _lost(_picks(obj, prop)):
                self._pending.add((obj.Document.Name, obj.Name, prop))
        except Exception:
            pass

    def slotRecomputedObject(self, obj):
        try:
            doc = obj.Document
            if self._pending:
                self._fix(doc, obj)
            if pattern_copies.repeats(obj):
                self._patterned.add(doc.Name)
            if doc.Name in self._patterned:
                self._follow(doc, obj)
            remember(obj)
        except Exception as exc:
            from . import _remember

            _remember("info", "picks: %s" % exc)

    def slotRecomputedDocument(self, doc):
        try:
            self._pending = {p for p in self._pending if p[0] != doc.Name}
            self._patterned.discard(doc.Name)
            pattern_copies.settled(doc.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.slotRecomputedDocument(doc)
            from . import refind as finder

            finder.forget(doc.Name)
            pattern_copies.forget(doc.Name)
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


_keeper = {"observer": None}


def install():
    """Watch every document (once)."""
    if _keeper["observer"] is None:
        _keeper["observer"] = Keeper()
        App.addDocumentObserver(_keeper["observer"])
