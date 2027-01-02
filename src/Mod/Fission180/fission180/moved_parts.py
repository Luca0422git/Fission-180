# SPDX-License-Identifier: LGPL-2.1-or-later
"""Components that only moved (a drag, a driven joint, a motion study, the Undo of one): is
anything built from where they stand?

FreeCAD marks a component whose Placement changed "touched", and a recompute then computes it,
everything that links to it (its joints, the copies made of it) and everything after those, and
Fission 180 looks the whole design over once a recompute is done. In a design of 90 components
one drag of a hinge took 20 seconds that way as the mouse button came up, to build the very
same solids again (found 2026-12-28). In Fusion moving a component computes nothing.

A Step watches one document while components move and then answers for it:

    step = moved_parts.Step(doc)
    ... components are moved ...
    if not step.settle():
        preview.recompute(doc)

settle() is True when nothing but places and joints changed (what goes with them too: the places
kept for Revert) and nothing is built from where the moved components stand. A joint that was made
or changed is worked out by itself then (nothing is built from a joint), the marks of the move are
cleared, and what is drawn beside the solids (joint origins, thread lines) is told. Anything it
cannot vouch for: False, and the caller recomputes as ever. What was out of date before the move is
left as it was, for the next recompute.

What is built from a component's place: whatever links to it, but for what only holds places
(groups, joints, grounds, motion links...) and the linked copies of it that come out the same; and a
pattern of components by a plane or an axis in it (no link says so: component_pattern.mark_moved_off).
A copy's solid is its original's as seen from the copied component (instances.InstanceCopy), so
it changes only when something inside that component moved in it, or for the copies of a pattern
of components."""

import contextlib

import FreeCAD as App

from . import undo_fast, warn

PLACE = "Placement"
HOLDS = "App::Part"
# hold places, compute nothing (joints.py's proxies): by Fission180Type
ONLY_TIES = ("MotionLink", "ContactSet", "MotionStudy", "Position", "RigidGroup")
GROUPS = ("App::DocumentObjectGroup", "App::Origin")
HOLD_JOINTS = ("Assembly::AssemblyObject", "Assembly::JointGroup")
SAME = 1e-9  # mm and shares: two places nearer than this are one

stats = {"settled": 0, "why": ""}  # moves that needed no recompute; why the last one did (tests)


def _same(a, b):
    """The same value, or two places so near each other that they are one."""
    if isinstance(a, App.Placement) and isinstance(b, App.Placement):
        return all(abs(x - y) <= SAME for x, y in zip(a.toMatrix().A, b.toMatrix().A))
    return a == b


class Step:
    """What changes in `doc` from now until settle() (or drop())."""

    def __init__(self, doc):
        self.doc = doc
        self.name = doc.Name
        self.old = {}  # (object, property) -> its value before
        self.joined = {}  # the same of the joints
        self.made = set()  # other objects made since
        self.gone = False  # one of them that was there before was deleted
        self.stale = {entry[0] for entry in undo_fast.touched(doc)}
        self._watching = True
        App.addDocumentObserver(self)

    # -- the observer ---------------------------------------------------------------------
    def slotBeforeChangeObject(self, obj, prop):
        try:
            if prop in undo_fast.NOT_GEOMETRY or obj.Document.Name != self.name:
                return
            if _ties(obj):
                if _worked_out(obj) and not _kept(prop):
                    self.joined.setdefault((obj.Name, prop), getattr(obj, prop))
                return
            if prop != PLACE and (self.name, obj.Name) in undo_fast._quiet:
                return  # (a sketch laid on its face again after an Undo: its place says it all)
            key = (obj.Name, prop)
            if key not in self.old:
                # (a shape is not kept to be compared: changed is changed)
                self.old[key] = None if prop in undo_fast.SHAPES else getattr(obj, prop)
        except Exception:
            pass

    def slotCreatedObject(self, obj):
        try:
            if obj.Document.Name == self.name:
                self.made.add(obj.Name)  # (what it is is known once its properties are there)
        except Exception:
            pass

    def slotDeletedObject(self, obj):
        try:
            if obj.Document.Name == self.name:
                if obj.Name in self.made:
                    self.made.discard(obj.Name)
                elif not _ties(obj):
                    self.gone = True
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        """Everything until now is computed: only what changes after it counts."""
        try:
            if doc.Name == self.name:
                self._start_again()
                self.stale = {entry[0] for entry in undo_fast.touched(doc)}
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            if doc.Name == self.name:
                self.name = None  # (another design may get the name)
                self._start_again()
        except Exception:
            pass

    def _start_again(self):
        self.old, self.joined, self.made, self.gone = {}, {}, set(), False

    def drop(self):
        if self._watching:
            self._watching = False
            try:
                App.removeDocumentObserver(self)
            except Exception:
                pass

    # -- the answer -----------------------------------------------------------------------
    # no-tr: begin (why a recompute is needed: only counted and read by the tests)
    def settle(self, more=False):
        """True when the design is up to date without a recompute (see the module). `more`: the
        step goes on watching, from here on (a dialog's preview)."""
        why = "it could not be told"
        try:
            why, moved, fresh, linked = self._look()
            # (FreeCAD leaves its mark on what is computed by itself, also when it had none)
            unmarked = [joint for joint in linked if "Touched" not in joint.State]
            for joint in linked if not why else ():
                joint.recompute()  # (this object only)
                if "Invalid" in joint.State:
                    why = "%s could not be worked out" % joint.Name
            if not why:
                ledger = undo_fast.ledger(self.name)
                for obj in fresh + unmarked:
                    obj.purgeTouched()
                    ledger.component_computed(obj.Name)
                stats["settled"] += 1
                if moved or linked:
                    tell(self.doc, moved, linked)
        except Exception as exc:
            why = "%s" % exc
        stats["why"] = why
        if more:
            self._start_again()
        else:
            self.drop()
        return not why

    def _look(self):
        """(why a recompute is needed or "", {name: Placement before} of the components that
        moved, the objects this touched, the joints to work out)."""
        doc, moved = self.doc, {}
        for (name, prop), was in self.old.items():
            obj = doc.getObject(name)
            if obj is None or name in self.made:
                continue  # (gone: self.gone says so, unless it was made on the way)
            if prop == PLACE and obj.TypeId == HOLDS:
                if not _same(was, obj.Placement):
                    moved[name] = was
            elif prop in undo_fast.SHAPES or not (_kept(prop) or _same(was, getattr(obj, prop))):
                return "%s.%s changed" % (name, prop), {}, [], []
        made = [doc.getObject(name) for name in self.made]
        if self.gone or not all(_ties(obj) for obj in made):
            return "something was made or deleted", {}, [], []
        linked = {obj.Name: obj for obj in made if _worked_out(obj)}
        for (name, prop), was in self.joined.items():
            obj = doc.getObject(name)
            # (a solve switches joints off and on again: they are what they were)
            if obj is not None and not _same(was, getattr(obj, prop)):
                linked[name] = obj
        linked = list(linked.values())
        if any(obj.ExpressionEngine for obj in linked):
            return "a formula of a joint", {}, [], []  # (followed after a recompute: pattern.py)
        fresh = []
        for name, _shape, broken in undo_fast.touched(doc):
            if name in self.stale:
                continue
            obj = doc.getObject(name)
            if broken or not (undo_fast.only_values(obj) or _ties(obj)):
                return "%s is to be computed" % name, {}, [], []
            fresh.append(obj)
        from . import joints

        linked.sort(key=lambda obj: (joints.is_helper(obj), obj.ID))  # (a helper asks its joint)
        why = self._built_from(moved)
        if moved and not why:
            from . import component_pattern

            why = "".join("%s stands by it" % name for name in component_pattern.mark_moved_off(doc)[:1])
        return why, moved, fresh, linked

    def _built_from(self, moved):
        """What is built from where the `moved` components stand, in words; "": nothing."""
        doc = self.doc
        waiting = [doc.getObject(name) for name in moved]
        if any(part.ExpressionEngine for part in waiting):
            return "a formula places a moved component"
        seen = set(moved)
        while waiting:
            for user in waiting.pop().InList:
                if user.Document is not doc:
                    return "%s of another design uses it" % user.Name
                if user.Name in seen:
                    continue
                seen.add(user.Name)
                if user.ExpressionEngine and not undo_fast.derived(user):
                    return "a formula of %s may read it" % user.Name
                if user.TypeId == HOLDS:
                    waiting.append(user)  # (what repeats the component it is in)
                elif not _computes_nothing(user) and not self._carried(user, moved):
                    return "%s is built from it" % user.Name
        return ""

    # no-tr: end
    def _carried(self, copy, moved):
        """True for a linked copy whose original looks the same from the copied component."""
        from . import instances

        if not instances.is_copy_feature(copy) or copy.Pattern is not None:
            return False
        if copy.Source is None or copy.Root is None:
            return False
        holder = copy.Source.getParentGeoFeatureGroup()
        now = _place(copy.Root, {}).inverse() * _place(holder, {})
        was = _place(copy.Root, moved).inverse() * _place(holder, moved)
        return _same(now, was)


@contextlib.contextmanager
def recomputed(doc):
    """After this block the design is up to date: recomputed when what the block did needs it. (A
    command that moves components, grounds one or keeps where they stand.)"""
    step = Step(doc)
    try:
        yield
        if not step.settle():
            from . import preview

            preview.recompute(doc)
    finally:
        step.drop()


def _place(part, moved):
    """Where a component stands in the design (`moved`: with these components where they were)."""
    out, seen = App.Placement(), 0
    while part is not None and seen < 100:
        out = moved.get(part.Name, part.Placement) * out
        part = part.getParentGeoFeatureGroup()
        seen += 1
    return out


def _kept(prop):
    """A value that goes with the places of the components and builds nothing."""
    from . import joints

    return prop in (joints.ANGLE_PROP, joints.PROPS["baseline"], joints.SEATED_PROP)


def _worked_out(obj):
    """A joint (or what helps one): it works out where its two sides meet, from its own values."""
    from . import joints

    return obj.TypeId == "App::FeaturePython" and (
        joints.is_joint(obj)
        or joints.is_helper(obj)
        or getattr(obj, joints.TYPE_PROP, "") == "Tangent"
    )


def _ties(obj):
    """What only ties components to each other or to a place: nothing is built from it."""
    from . import joints

    return (
        obj.TypeId in HOLD_JOINTS
        or _worked_out(obj)
        or obj.TypeId == "App::FeaturePython"
        and (
            "ObjectToGround" in obj.PropertiesList
            or getattr(obj, joints.TYPE_PROP, "") in ONLY_TIES
        )
    )


def ties_alone(doc):
    """What waits to be computed among the joints and what goes with them is worked out by itself, a few
    thousandths of a second: an Undo or Redo of a joint left it marked until the next compute, and the
    history marker then took the long way, for something no shape is built from (2026-12-29). What waits
    for something else as well (a part, a parameter), is in error, or is read by a formula, goes on waiting."""
    waits = {name: broken for name, _shape, broken in undo_fast.touched(doc)}
    waits = {n: broken for n, broken in waits.items() if not undo_fast._only_shown(doc.getObject(n))}
    mine = [obj for obj in map(doc.getObject, waits) if not waits[obj.Name] and _ties(obj)]
    if not mine:
        return
    from . import joints

    ledger = undo_fast.ledger(doc.Name)
    # (a helper asks its joint; the assembly holds them all)
    mine.sort(key=lambda obj: (obj.TypeId in HOLD_JOINTS, joints.is_helper(obj), obj.ID))
    for obj in mine:
        if any(used.Name in waits for used in obj.OutList):
            continue
        if any(user.ExpressionEngine and not undo_fast.derived(user) for user in obj.InList):
            continue
        if obj.TypeId not in HOLD_JOINTS:
            obj.recompute()  # (this object only)
            if "Invalid" in obj.State:
                continue
        obj.purgeTouched()
        ledger.component_computed(obj.Name)
        del waits[obj.Name]


def _computes_nothing(obj):
    return obj.TypeId in GROUPS or _ties(obj) or undo_fast.derived(obj)


# -- what is drawn beside the solids -----------------------------------------------------------
def tell(doc, moved, linked=()):
    """The components `moved` (names) stand elsewhere, the joints `linked` are new or changed,
    and no recompute says so: what shows where they are follows. (A Section Analysis, a drawing,
    the display extras and the component colours listen to the places themselves.)"""
    follow_origins(doc, moved, again=bool(linked))
    if not App.GuiUp:
        return
    import sys

    def loaded(name):
        return sys.modules.get(__package__ + "." + name)

    for name, call in (
        ("thread_ui", lambda m: m.CosmeticThreads.count(doc.Name) and m.CosmeticThreads.schedule()),
        ("com_ui", lambda m: m._follow_later(doc)),
        ("simulation_results_ui", lambda m: m._later(doc, "status")),
    ):
        module = loaded(name)
        if module is None:
            continue
        try:
            call(module)
        except Exception as exc:
            warn("after a move, %s: %s" % (name, exc))


def follow_origins(doc, moved, again=False):
    """The marks of the joints (two small coordinate systems, drawn in the design's own place)
    on the components `moved` go along with them; joint origins do too. `again`: the joints are
    looked over as well."""
    from . import joints

    try:
        for link in joints.joints(doc):
            for part in (joints.part1(link), joints.part2(link)):
                if part is not None and (
                    part.Name in moved or any(p.Name in moved for p in joints.ancestors(part))
                ):
                    link.Proxy.redrawJointPlacements(link)
                    break
        # (one in a body goes with it; one made on a component itself is placed beside it)
        again = again or any(
            getattr(joints.joint_origin_owner(o), "Name", "") in moved
            for o in joints.joint_origins(doc)
        )
        if App.GuiUp and again:
            from . import joints_ui

            joints_ui.look_again(doc)
    except Exception as exc:
        warn("joint origins after a move: %s" % exc)


# -- Undo and Redo -----------------------------------------------------------------------------
class _History:
    """Watches the Undo / Redo of a design in which components were moved: the Undo of a drag
    has as little to compute as the drag had."""

    def __init__(self):
        self.steps = {}  # document name -> the Step of its last Undo / Redo

    def slotBeforeChangeObject(self, obj, prop):
        try:
            doc = obj.Document
            if not doc.Transacting or doc.Restoring or doc.Name in self.steps:
                return
            step = self.steps[doc.Name] = Step(doc)
            step.slotBeforeChangeObject(obj, prop)
        except Exception:
            pass

    def slotOpenTransaction(self, doc, _name):
        self.forget(doc)  # (its Undo was looked at, or never will be)

    def slotAbortTransaction(self, doc):
        self.forget(doc)  # (who aborted it settles it)

    def slotRecomputedDocument(self, doc):
        self.forget(doc)

    def slotDeletedDocument(self, doc):
        self.forget(doc)

    def forget(self, doc):
        try:
            step = self.steps.pop(doc.Name, None)
            if step is not None:
                step.drop()
        except Exception:
            pass


_HISTORY = [None]


def watch_history():
    """From the first move on (a design nothing moves in pays nothing)."""
    if _HISTORY[0] is None:
        _HISTORY[0] = _History()
        App.addDocumentObserver(_HISTORY[0])


def settle_history(doc):
    """After an Undo / Redo: True when it only put components back and nothing is to be
    computed (undo_fast)."""
    if _HISTORY[0] is None:
        return False
    step = _HISTORY[0].steps.pop(doc.Name, None)
    return step is not None and step.settle()
