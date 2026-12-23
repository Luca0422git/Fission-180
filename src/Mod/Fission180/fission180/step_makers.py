# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which step made the faces, edges and corners another step picked, and what happens to those
picks when a step between the two is deleted or moved. No GUI code (timeline_ops.py calls it).

FreeCAD links what was picked to the last step before it: a sketch on the side of a box with a
hole in its top is linked to the hole, an extrude up to a face too, the plane of a draft, the
edge a pattern goes along. Fusion links it to what made it: the hole can be suppressed, deleted
or dragged behind the sketch, and the sketch stays where it is. So

  * a step is built on the steps that MADE what it picked (makers): what is suppressed with it,
    and what the timeline refuses to move;
  * before a step goes, or moves behind the ones that picked something on it, their picks are
    handed over to the step before it, where that is still there (hand_over, move_over). What
    the step made itself is not there: that pick is lost, as in Fusion.

Until 2026-12-22 only the sheet metal steps were read this way: a sketch on a face went off with
any hole cut before it, an extrude up to a face turned red when that hole was deleted, and a
draft lost its fixed face without a word.
"""

from . import curves, lineage, log, shape_id

_MAKERS = {}  # {(design, step, property, linked step): (shape and names picked, their makers)}
_BOXES = {}  # {(design, step): (shape id, its shape, {kind: ([elements], [their boxes])})}
NOT_HANDED = ("PartDesign::Body", "App::Part", "App::Origin")


def is_step(obj):
    """A step of a body's history: it has the step before it, and a shape."""
    try:
        return obj.isDerivedFrom("PartDesign::Feature") and "BaseFeature" in obj.PropertiesList
    except Exception:
        return False


def _element(sub):
    return bool(curves._element(sub)) and "." not in sub


def forget(doc_name):
    for kept in (_MAKERS, _BOXES):
        for key in [k for k in kept if k[0] == doc_name]:
            del kept[key]


def _box(element):
    b = element.BoundBox
    return (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)


def _near(step, element, slack):
    """The elements of `step` of the same kind whose box touches that of `element`. The boxes are
    kept while the shape is the same: 1 ms instead of 0.1 s for each face asked for on a plate
    with 400 holes."""
    key, now = (step.Document.Name, step.Name), shape_id.of(step.Shape)
    kept = _BOXES.get(key)
    if kept is None or kept[0] != now:
        kept = _BOXES[key] = (now, step.Shape, {})
    kind = element.ShapeType
    if kind not in kept[2]:
        found = getattr(kept[1], {"Vertex": "Vertexes"}.get(kind, kind + "s"))
        kept[2][kind] = (found, [_box(e) for e in found])
    box, far = _box(element), slack + 1e-4
    for other, b in zip(*kept[2][kind]):
        if all(b[i] <= box[i + 3] + far and box[i] <= b[i + 3] + far for i in range(3)):
            yield other


def _has(step, element, slack=0.0):
    """The edge / face / corner `element` (or a part of it, or more of it) is there on `step`.
    `slack`: how far a modeled Thread moved the cylinders between the two."""
    from . import blend

    kind = element.ShapeType
    same = blend._same_edge if kind == "Edge" else blend._same_face
    for other in _near(step, element, slack):
        if kind == "Vertex":
            if (other.Point - element.Point).Length <= 1e-6:
                return True
        elif same(element, other, 1e-6):
            return True
        elif slack > 0.0 and same(element, other, slack + 1e-4):
            return True
    return False


def _by_name(linked, sub, element):
    """The step FreeCAD's name of the element says made it, when it is there: the walk back
    starts from it (a face through 100 steps), or `linked`."""
    try:
        steps, _curve = lineage.history(linked.Shape, sub)
        oldest = None
        for tag, did, kind in steps:
            if kind != sub[0]:
                break
            oldest = tag
            if not lineage._SAME.match(did):
                break
        step = linked
        while step is not None and is_step(step) and step.ID != oldest:
            step = getattr(step, "BaseFeature", None)
        if step is not None and is_step(step) and step is not linked and _has(step, element):
            return step
    except Exception:
        pass
    return linked


def makers(obj, prop, linked, subs):
    """Names of the steps that made the elements `subs` of `linked` that `obj` picked: from
    `linked` back, the first one without the element (or what is left of it) in the step before."""
    from . import timeline_ops as ops

    if not is_step(linked) or not subs or not all(_element(s) for s in subs):
        return {linked.Name}
    try:
        now = (shape_id.of(linked.Shape), tuple(subs))
        key = (obj.Document.Name, obj.Name, prop, linked.Name)
        kept = _MAKERS.get(key)
        if kept is not None and kept[0] == now:
            return kept[1]
        found = set()
        for sub in subs:
            element = linked.Shape.getElement(sub)
            step = _by_name(linked, sub, element)
            while True:
                before = getattr(step, "BaseFeature", None)
                if before is None or not is_step(before) or before.Shape.isNull():
                    break
                slack = max(ops._thread_slack(step), ops._thread_slack(before))
                if not _has(before, element, slack):
                    break
                step = before
            found.add(step.Name)
        _MAKERS[key] = (now, found)
        return found
    except Exception:
        return {linked.Name}  # (a lost pick: as a link to that step)


def rests_on(obj, prop, value):
    """Names of the steps (or sketches, planes) the link `prop` of `obj` rests on."""
    names = set()
    for linked, subs in curves._items(value):
        names |= makers(obj, prop, linked, [s for s in subs if s])
    return names


def soft(doc, links):
    """`links` {(sketch, step)} that may go without the sketch (timeline_ops._soft_links: a
    projected face that follows the design), with the steps that made those faces."""
    found = set(links)
    for user, step in links:
        sketch, linked = doc.getObject(user), doc.getObject(step)
        items = curves._items(sketch.ExternalGeometry)
        subs = [s for o, names in items if o is linked for s in names]
        rests = rests_on(sketch, "AttachmentSupport", sketch.AttachmentSupport)
        found |= {(user, n) for n in makers(sketch, "ExternalGeometry", linked, subs) - rests}
    return found


def stands(obj, prop, base):
    """What the link `prop` of `obj` picked is still there on the step it is on, and that step is
    `base` or one before it."""
    linked = curves._items(getattr(obj, prop, None))
    step = base
    while step is not None and is_step(step):
        if linked and step is linked[0][0]:
            return all(curves._exists(step, curves._element(s)) for s in linked[0][1])
        step = getattr(step, "BaseFeature", None)
    return False


# -- picks handed over to an earlier step -----------------------------------------------------
def _renamed(old, new, subs, one_each):
    """The names on `new` of the elements `subs` of `old`; "?Edge4" for one that is not there."""
    from . import timeline_ops as ops

    names = []
    for sub in subs:
        found = None
        if not sub.startswith("?"):
            element = old.Shape.getElement(sub)
            found = ops._names_on(new, [element], ops._thread_slack(old), one_each=one_each)
        if not found:
            names.append("?" + sub.lstrip("?"))
            continue
        names.extend(n for n in found if one_each or n not in names)
    return names


def _users(step):
    return [
        o
        for o in {o.Name: o for o in step.InList}.values()
        if o.TypeId not in NOT_HANDED and o.Document is step.Document
    ]


def hand_over(user, old, new):
    """The picks of `user` on the step `old` moved onto `new`, an earlier step of the same body,
    where the same edges and faces are. A link none of whose picks are there stays as it is.
    True when one changed. Never raises."""
    from . import sketch_external, timeline_ops as ops

    changed = False
    for prop, kind in ops._link_props(user):
        if "Sub" not in kind or prop in ops.CHAIN_PROPS:
            continue
        try:
            value = getattr(user, prop)
            items = curves._items(value)
            if not any(o is old and any(_element(s) for s in subs) for o, subs in items):
                continue
            if prop == "ExternalGeometry":  # (read-only: projected again)

                def there(name):
                    found = _renamed(old, new, [name], True)[0]
                    return None if found.startswith("?") else found

                changed = bool(sketch_external.relink(user, old, new, there)) or changed
                continue
            out, moved = [], False
            for linked, subs in items:
                if linked is old and subs and all(_element(s) for s in subs):
                    names = _renamed(old, new, subs, ops._one_each(user, prop))
                    if not all(n.startswith("?") for n in names):
                        linked, subs, moved = new, names, True
                out.append((linked, tuple(subs)))
            if not moved:
                continue
            setattr(user, prop, out[0] if curves._single(value) else out)
            changed = True
        except Exception as exc:
            log("%s: what it picked on %s stays there: %s" % (user.Label, old.Label, exc))
    return changed


def before_delete(doc, gone):
    """The steps `gone` are about to be deleted: what other steps picked on them is handed over
    to the step before, where it is there. What stands on a face a Press Pull moved goes back to
    where that face was, as when the Press Pull is suppressed."""
    from . import timeline_ops as ops

    for name, (step, _face, before) in ops._pressed(doc, set(gone)).items():
        source = doc.getObject(step).Faces[0]
        if source.Name not in gone and is_step(source):
            doc.getObject(name).AttachmentSupport = [(source, (before,))]
    for step in [doc.getObject(n) for n in gone]:
        if step is None or not is_step(step):
            continue
        new = _earlier(step, lambda s: s.Name not in gone)
        if new is None:
            continue
        for user in _users(step):
            if user.Name not in gone:
                hand_over(user, step, new)


def _earlier(step, fits):
    """The nearest step before `step` that `fits`, or None."""
    step = getattr(step, "BaseFeature", None)
    while step is not None and is_step(step):
        if fits(step):
            return None if step.Shape.isNull() else step
        step = getattr(step, "BaseFeature", None)
    return None


def _made_after(user, step, places, at):
    """`user` picked something on `step` that a step behind place `at` made."""
    from . import timeline_ops as ops

    for prop, kind in ops._link_props(user):
        if "Sub" not in kind or prop in ops.CHAIN_PROPS:
            continue
        for linked, subs in curves._items(getattr(user, prop, None)):
            if linked is step:
                made = makers(user, prop, step, [s for s in subs if s])
                if any(places.get(name, -1) > at for name in made):
                    return True
    return False


def before_move(doc, order, was):
    """The timeline `was` in one order and is about to be in the `order` (step names): picks on a step that comes behind
    the one that picked them then are handed over to the step before it. So are the picks of a
    sketch or a plane on a step that is dragged before the one that made what was picked: a sketch
    on a fin is linked to the bevel made last, and the bevel dragged before the fins has no fin.
    And so is what somebody picked on the part as it was then, on a step that is dragged before
    others: it is on the last of them (another component's sketch projects the finished top)."""
    places = {n: i for i, n in enumerate(order)}
    before = {n: i for i, n in enumerate(was)}

    def place(obj, depth=0, places=places):
        """Where `obj` is in the row; a hidden helper: where its first step is."""
        if obj.Name in places:
            return places[obj.Name]
        found = [place(o, depth + 1, places) for o in _users(obj)] if depth < 4 else []
        return min([p for p in found if p is not None], default=None)

    def was_last(step, user):
        """`user` picked on `step` when it was the newest step of its body."""
        at, mine = place(user, places=before), before.get(step.Name)
        if at is None or mine is None:
            return False
        body = step.getParentGeoFeatureGroup()
        return not any(
            is_step(o) and mine < before.get(o.Name, -1) < at for o in getattr(body, "Group", ())
        )

    for name in order:
        step = doc.getObject(name)
        if step is None or not is_step(step):
            continue
        for user in _users(step):
            at = place(user)
            if at is None:
                continue
            if at > places[name]:
                if is_step(user):
                    continue
                if _made_after(user, step, places, places[name]) or was_last(step, user):
                    new = _earlier(step, lambda s: places[name] < places.get(s.Name, -1) < at)
                    if new is not None:
                        hand_over(user, step, new)
                continue
            new = _earlier(step, lambda s: places.get(s.Name, at) < at)
            if new is not None:
                hand_over(user, step, new)
