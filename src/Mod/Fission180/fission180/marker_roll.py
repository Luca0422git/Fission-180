# SPDX-License-Identifier: LGPL-2.1-or-later
"""The history marker is moved (dragged, one step on or back, to the end, "Roll History Marker Here"): timeline_ops.roll.

No step is another one for that. Each body whose last step changes sides has the shape of its new last step, and of
what uses such a body only this can come out another way: its copies in linked components, the joints on it, and
what takes the body itself (a binder, a drawing) and not one of its steps. FreeCAD's recompute goes from a body to the
component around it and from there to everything that hangs on it, however little it asks of the part: all the joints
of a large design, all the copies, each built and drawn again though they came out as they were (2026-12-29).

So these are made one by one here, and the marks are taken from the rest; a copy that showed the same last step
before takes the shape it had then (edit_marker._copies_alone: compared with what it was built from, not remembered
by an event, so an Undo or a change in between is seen). The recompute that follows finds what is left: all else
that uses one of the bodies or takes a component as one shape, and whatever waited before. A design whose
components the marker moves (captured positions) is computed as ever."""

import contextlib

import FreeCAD as App

_BEFORE = {}  # design -> the last KEPT rolls: {(body, its last step): edit_marker._left(body) as the marker left it}
KEPT = 6
HOLDERS = ("App::Part", "App::DocumentObjectGroup", "Assembly::AssemblyObject", "Assembly::JointGroup")


@contextlib.contextmanager
def only_what_changes(doc):
    """The marker is moved in this block (the bodies' Tips, the marker's note): what follows from it is made at its
    end, and only what else has to be computed is left marked. The block gets the list of its names, filled then."""
    from . import edit_marker, joints
    from . import timeline_ops as ops

    stood = {o.Name for o in doc.Objects if "Touched" in o.State}
    waited = {o.Name for o in edit_marker._to_compute(doc)}
    was, rolled_back = ops.current_tips(doc), joints.rolled_back_names(doc)
    left = {}
    for body in filter(None, map(doc.getObject, was)):
        if body.Name not in waited:
            left[body.Name, was[body.Name]] = edit_marker._left(body)
    to_compute = []
    with edit_marker._Moves(doc) as moves:
        yield to_compute
    now = ops.current_tips(doc)
    rolled = [doc.getObject(name) for name in now if now[name] != was.get(name)]
    marked = [obj for obj in edit_marker._to_compute(doc) if obj.Name not in waited]
    if any(moves.of.get(obj.Name) and "CaptureHistory" not in obj.PropertiesList for obj in marked):
        to_compute += [obj.Name for obj in marked]
        return  # (the marker moved something: a component's captured position)
    _remember(doc, left)
    _follow(doc, rolled, marked, waited, stood, rolled_back)
    to_compute += [obj.Name for obj in edit_marker._to_compute(doc) if obj.Name not in waited]


def _remember(doc, left):
    for closed in set(_BEFORE) - set(App.listDocuments()):
        del _BEFORE[closed]
    _BEFORE[doc.Name] = ([left] + _BEFORE.get(doc.Name, []))[:KEPT]


def _known(doc, body):
    """What edit_marker._left told of `body` when it last had the last step it has now."""
    key = (body.Name, body.Tip.Name if body.Tip is not None else None)
    return next((left[key] for left in _BEFORE[doc.Name] if left.get(key)), None)


def _follow(doc, rolled, marked, waited, stood, rolled_back):
    """Make the bodies `rolled` and what stands on them; `marked`: what the marker's move marked as changed."""
    from . import edit_marker, joints
    from . import timeline_ops as ops

    names = {body.Name for body in rolled}
    for obj in marked:
        if obj.Name not in names:
            obj.purgeTouched()  # (something in it was hidden or shown)
    open_dialog = edit_marker._LEFT.get(doc.Name)
    edit_marker._LEFT[doc.Name] = {body.Name: _known(doc, body) for body in rolled}
    try:
        with ops.quiet(), ops.marker_stays(doc), _Made(doc) as made, joints.references_wait() as renamed:
            behind = edit_marker._bodies_alone(doc, rolled, waited, ())
    finally:
        if open_dialog is None:
            edit_marker._LEFT.pop(doc.Name, None)
        else:
            edit_marker._LEFT[doc.Name] = open_dialog
    changed = [obj for obj in map(doc.getObject, names | made.names) if obj is not None and obj.Name not in behind]
    _forget_whole_shapes(changed, stood)
    on, others = _users(changed)
    _on, readers = _users([obj for obj in marked if obj.TypeId == "App::Part"])
    now_back = joints.rolled_back_names(doc)
    passed = sorted(rolled_back - now_back)
    with ops.quiet(), ops.marker_stays(doc):
        for joint in filter(None, map(doc.getObject, dict.fromkeys([*on, *sorted(renamed), *passed]))):
            if joints.is_joint(joint) or joints.is_helper(joint):
                _joint_alone(joint, waited)
    for obj in list(others.values()) + list(readers.values()):
        obj.touch()


class _Made:
    """The names of what is computed in the block."""

    def __init__(self, doc):
        self.doc, self.names = doc, set()

    def __enter__(self):
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_exc):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        try:
            if obj.Document.Name == self.doc.Name:
                self.names.add(obj.Name)
        except Exception:
            pass


def _joint_alone(joint, waited):
    """Where the two sides of `joint` meet, worked out again. What hangs on a joint asks it when it needs it."""
    from . import joints

    if joint.Name in waited:
        return  # (computed with what it waits for)
    if not joints.rolled_back(joint):
        joint.recompute()
    if joint.isValid():
        joint.purgeTouched()


def _users(objs):
    """({name: a joint on one of `objs`}, {name: what else is built on one}), also through the components around them.
    Not the copies in linked components: those of a body are made with it, and of a component they take only its place."""
    from . import instances, undo_fast

    on, others = {}, {}
    seen, ways = {obj.Name for obj in objs}, list(objs)
    while ways:
        used = ways.pop()
        for user in used.InList:
            if user.Document.Name != used.Document.Name:
                others[user.Document.Name, user.Name] = user  # (another design that shows it: marked, as FreeCAD does)
                continue
            if user.Name in seen:
                continue
            seen.add(user.Name)
            if user.TypeId in HOLDERS:
                ways.append(user)
            elif undo_fast._joint(user):
                on[user.Name] = user
            elif not (instances.is_copy_feature(user) or _asks_its_place(user, used)):
                others[user.Name] = user
    return on, others


def _asks_its_place(user, part):
    """True when `user` only asks where the component `part` stands: a ground, a pattern of it (the bodies of its
    copies are copies of the bodies in it), and not for an edge or a face in it."""
    from . import component_pattern

    if "ObjectToGround" in user.PropertiesList:
        return True
    if not component_pattern.is_component_pattern(user) or component_pattern.source_of(user) is not part:
        return False
    return not any(link and link[0] is part for link in (getattr(user, p[0], None) for p in component_pattern.PROPS))


def _forget_whole_shapes(changed, stood):
    """FreeCAD keeps the shape a component has as a whole until something in the component is computed or hidden."""
    from . import undo_fast

    around = {up.Name: up for obj in changed if obj.TypeId == "PartDesign::Body" for up in obj.InListRecursive
              if "_Part_ShapeCache" in up.PropertiesList}  # fmt: skip
    for up in around.values():
        up.touch("_GroupTouched")
        if up.Name not in stood:
            up.purgeTouched()
            undo_fast.ledger(up.Document.Name).shown.discard(up.Name)
