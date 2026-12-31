# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which objects of a design may read differently now than they did a moment ago.

The browser, the timeline, the cosmetic threads... each show something of every object. After
any change they read the whole design again: 0.3 s each on a large assembly, five
to ten times after each click, though one body had changed (2026-12-28). With this log they
keep what they read of each object and read again only what the change can reach.

FreeCAD tells of every property it sets, every object it makes, deletes or recomputes
(doc_epoch's watch passes that on). What an object shows can hang on more than itself, so a
change reaches:

- the object itself and everything built on it, at any depth (InList);
- what it uses directly, now and when last looked at (a row that names what uses it);
- with a component, a body or an origin: everything in it (which component a thing is in).

A new shape, a body's other last step, an eye, a number or a sketch's curve (NEAR) reaches less: the object, what it
uses, the bodies and components it is in, and what uses one of these directly. Whatever is computed from the new
shape says so itself as it is computed, and as long as it is not (a dialog holds the steps after the marker, a sketch
is open) it reads as it did. With
them reaching everything built on them, the marker going to an early step to edit it made both panels read
hundreds of steps five times over (2026-12-29). An eye (EYES) says nothing of a step at all: readers that say
`eyes=False` do not hear of it. What a step is called, its place in the order, the names of its sizes hang on no
shape: readers that say `shapes=False` hear neither of an eye nor of a SHAPE. (The dialog of one step closed: few
objects had another value, but the shapes and eyes the marker had changed there and back reached most of a design.)

An error is a state FreeCAD sets without telling anyone: which objects are in error is looked
up at each question. As a last safety a reader drops a part of what it keeps now and then
(Kept.some_again), so that nothing stays wrong should FreeCAD ever change something silently.

Kept holds a value per object and forgets those a change reached. Without the watch
(doc_epoch.installed() false) nothing is kept and every read is a whole one, as before.
"""

import itertools
import sys
import time

HOLDERS = ("App::Part", "PartDesign::Body", "App::Origin", "Assembly::AssemblyObject")
# FreeCAD's mark on a component when something in it was shown or hidden: no one shows it
SILENT = frozenset(("_GroupTouched",))
# These of a component or body say nothing about what is in it (an Origin's eye does: its planes)
OWN = frozenset(
    ("Shape", "Placement", "AddSubShape", "SuppressedShape", "_ElementMapVersion", "Tip", "Visibility")
)
# What is shown: an object's eye, and the marker's notes that it hid the object (timeline_ops.ROLLED_HIDDEN, _SHOWN)
EYES = frozenset(("Visibility", "Fission180RolledHidden", "Fission180RolledShown"))
# These change nothing about what is built on the object until that is computed itself
NEAR = EYES | {"Shape", "AddSubShape", "SuppressedShape", "PreviewShape", "_ElementMapVersion", "Tip"}
# Those of them that are what was built, or which step a body ends with
SHAPE = NEAR - EYES
# Nor do the curves and the constraints of a sketch, drawn or solved (of its links, the External Geometry, all that is
# built on it hears): a click with the Line tool in an early sketch made both panels read each step built on it
CURVES = frozenset(("Geometry", "Constraints", "ExternalGeo", "FullyConstrained", "InternalShape"))
# Nor does a plain number of a step: a distance typed in a dialog, for each value typed
NUMBERS = frozenset(
    "App::Property" + kind
    for kind in ("Length", "Distance", "Angle", "Float", "FloatConstraint", "Quantity", "QuantityConstraint",
                 "Integer", "IntegerConstraint", "Percent")  # fmt: skip
)
_NEAR, _FAR, _DEEP = 0, 1, 2  # how far a change reaches: NEAR; all that is built on it; and all that is in it
TYPE = "Fission180Type"  # what Fission 180 calls the step (bodies.mark)
# The design's own switch that each of its bodies reads (direct.is_direct). Its object is made with the first note
# in it, such as the marker's as a step is opened, and says then what was so without it: the answer is compared
WIDE = frozenset(("CaptureHistory",))
WIDE_ON = "App::FeaturePython"  # what the object with the switch is

# One count for all designs, never started again: a design closed and another opened under its
# name cannot be taken for the first one
_NUMBERS = itertools.count(1)


class Log:
    """The changes of one design, numbered."""

    def __init__(self):
        self.number = self.whole = next(_NUMBERS)  # whole: the last change that reached everything
        self.worked = self.number  # ... and the last one that was more than an eye
        self.built = self.number  # ... and more than where something stands (a Placement)
        self.said = self.number  # ... and the last one that was more than an eye or a SHAPE
        # {object: how far its change reaches} not spread yet; an eye alone; a SHAPE alone
        self.new, self.eyes, self.shapes = {}, {}, {}
        # {object: number of the last change that reached it; more than an eye; more than an eye or a SHAPE}
        self.at, self.at_work, self.at_said = {}, {}, {}
        self.wrong = {}  # {the objects in error when last asked: what FreeCAD says of each}
        self.used = None  # {object: the objects it used when last looked at}; None: read them all
        self.lists = {}  # {question: objects} (listed), until an object comes or goes or gets its Fission180Type
        self.direct, self.ask_direct = None, True  # the design's switch as last asked; ask it again
        self.arranged = self.number  # the last change of which objects there are, or of what is in a body or component
        self.computed = True  # something was computed since the errors were looked up
        self.going = set()  # objects FreeCAD said it deletes: still there while it says so

    def changed(self, name, far=_FAR, eye=False, place=False, shape=False):
        self.number = next(_NUMBERS)
        new = self.eyes if eye else self.shapes if shape else self.new
        new[name] = max(far, new.get(name, _NEAR))
        if not eye:
            self.worked = self.number
            if not place:
                self.built = self.number
            if not shape:
                self.said = self.number

    def everything(self):
        self.number = self.whole = self.worked = self.built = self.said = self.arranged = next(_NUMBERS)
        self.computed = True
        for told in (self.new, self.eyes, self.shapes, self.at, self.at_work, self.at_said):
            told.clear()
        self.used = None
        self.lists = {}

    def in_error(self, now):
        """now: {object in error: what FreeCAD says of it}. Those that were not before, are not
        any more or say something else changed."""
        for name in set(now) | set(self.wrong):
            if now.get(name) != self.wrong.get(name):
                self.changed(name)
        self.wrong = now

    def spread(self, doc):
        """Mark all the objects the changes since the last time reach."""
        if self.used is None:
            self.used = {o.Name: _names(o.OutList) for o in doc.Objects}
        if self.new:
            new, self.new = self.new, {}
            for name in _reached(doc, new, self.used):
                self.at[name], self.at_work[name], self.at_said[name] = self.number, self.worked, self.said
        if self.shapes:
            shapes, self.shapes = self.shapes, {}
            for name in _reached(doc, shapes, self.used):
                self.at[name], self.at_work[name] = self.number, self.worked
        if self.eyes:
            eyes, self.eyes = self.eyes, {}
            for name in _reached(doc, eyes, self.used):
                self.at[name] = self.number

    def since(self, number, eyes=True, shapes=True):
        """The objects a change after `number` reached, or None: all."""
        if number is None or number < self.whole:
            return None
        told = self.at_said if not shapes else self.at if eyes else self.at_work
        return [name for name, at in told.items() if at > number]


_LOGS = {}  # design -> Log
_KEEPERS = []  # every Kept and Once: they let go of a design that is closed


# -- told by doc_epoch's watch ----------------------------------------------------------------
def changed(obj, prop=None):
    if prop in SILENT:
        return
    try:
        doc = obj.Document
        if doc.Restoring and not getattr(doc, "Importing", False):
            return  # (being opened: opened() says so once. Copies are read in too, but the design is not)
        if prop in WIDE or (prop is None and obj.TypeId == WIDE_ON):
            _log(doc.Name).ask_direct = True
        if prop in (None, TYPE, "Proxy"):  # (made, deleted, a property added or taken away; what computes it)
            _log(doc.Name).lists = {}
        if prop in (None, "Group"):
            _log(doc.Name).arranged = next(_NUMBERS)
        if prop == "Visibility" and obj.TypeId == "App::Origin":
            far = _DEEP
        elif prop in NEAR or (prop is not None and (_a_curve(obj, prop) or _a_number(obj, prop))):
            far = _NEAR
        else:
            far = _FAR if prop in OWN else _DEEP
        _log(doc.Name).changed(obj.Name, far, eye=prop in EYES, place=prop == "Placement", shape=prop in SHAPE)
    except Exception:
        pass


def _a_curve(obj, prop):
    return prop in CURVES and obj.isDerivedFrom("Sketcher::SketchObject")


def _a_number(obj, prop):
    try:
        return obj.TypeId not in HOLDERS and obj.getTypeIdOfProperty(prop) in NUMBERS
    except Exception:
        return False  # (taken away)


def created(obj=None, *_args):
    try:
        log = _log(obj.Document.Name)
        log.going.discard(obj.Name)
        log.computed = True  # (an Undo puts back an object with the error it had)
    except Exception:
        pass
    changed(obj)


def deleted(obj=None, *_args):
    changed(obj)
    try:
        _log(obj.Document.Name).going.add(obj.Name)
    except Exception:
        pass


def recomputed(obj=None, *_args):
    recomputed_design(getattr(obj, "Document", None))
    changed(obj, "Shape")  # (what it holds is as it was: an object that changes says so)


def recomputed_design(doc=None, *_args):
    """FreeCAD puts an object in error, or right again, as it computes it and at no other time (App/Document.cpp:
    _recomputeFeature). Of one that failed only the end of the design's recompute tells."""
    try:
        _log(doc.Name).computed = True
    except Exception:
        for log in _LOGS.values():
            log.computed = True


def everything(doc=None, *_args):
    """All of `doc` may read differently (all designs when it cannot be told which)."""
    try:
        _log(doc.Name).everything()
    except Exception:
        for log in _LOGS.values():
            log.everything()


# (a design's own properties that say nothing about an object: when it was last changed...)
_NOT_SHOWN = ("Label", "LastModifiedDate", "LastModifiedBy", "FileName", "TransientDir", "Uid", "Comment")


# (notes kept with the design: a named view, the highest number of a deleted dimension, which every
# Undo of a step writes. What is said of a whole design may differ, what is said of an object does not)
_NOTES = "Meta"


def document_changed(doc=None, prop=None):
    if prop == _NOTES and hasattr(doc, "Name"):
        log = _log(doc.Name)
        log.number = log.worked = log.built = log.said = next(_NUMBERS)
    elif prop not in _NOT_SHOWN:
        everything(doc)


def closed(doc=None, *_args):
    try:
        name = doc.Name
        _LOGS.pop(name, None)
        for keeper in _KEEPERS:
            keeper.forget(name)
    except Exception:
        _LOGS.clear()


def _log(name):
    log = _LOGS.get(name)
    if log is None:
        log = _LOGS[name] = Log()
    return log


# -- what a change reaches --------------------------------------------------------------------
def _names(objs):
    return tuple(o.Name for o in objs)


def _held(obj):
    found = []
    for prop in ("Group", "OriginFeatures"):
        found += getattr(obj, prop, None) or []
    origin = getattr(obj, "Origin", None)
    if hasattr(origin, "Name"):
        found.append(origin)
    return found


def _reached(doc, new, used):
    found = set(new)
    up, down, near = [], [], []
    for name, far in new.items():
        obj = doc.getObject(name)
        if obj is not None and far == _NEAR:
            near.append(obj)
            if obj.TypeId not in HOLDERS:  # (a body is made from its last step; it uses all that is in it)
                found.update(used.get(name, ()))
            continue
        found.update(used.get(name, ()))
        if obj is None:
            used.pop(name, None)
            continue
        before = used.get(name, ())
        used[name] = now = _names(obj.OutList)
        found.update(now)
        up.append(obj)
        if far == _DEEP and obj.TypeId in HOLDERS:
            down.append(obj)
            # (what was taken out of it: an Undo puts a body back at the root and says so of the component alone)
            down += filter(None, map(doc.getObject, set(before) - set(now)))
    seen = set(new)
    while up:
        for user in up.pop().InList:
            if user.Name not in seen:
                seen.add(user.Name)
                up.append(user)
    found |= seen
    seen = {obj.Name for obj in near}
    while near:
        obj = near.pop()
        # (a body's own steps name it, and say nothing of its last step, its shape or its eye)
        own = set(_names(obj.Group)) if obj.TypeId == "PartDesign::Body" else ()
        for user in obj.InList:
            if user.Name in own and user.TypeId not in HOLDERS:
                continue
            found.add(user.Name)
            if user.TypeId in HOLDERS and user.Name not in seen:
                seen.add(user.Name)
                near.append(user)
    seen = set()
    while down:
        for inside in _held(down.pop()):
            if inside.Name not in seen:
                seen.add(inside.Name)
                down.append(inside)
    return found | seen


# -- asked by the readers ---------------------------------------------------------------------
def number(doc, errors=True, eyes=True, places=True, shapes=True):
    """The number of the design's last change; None without the watch, or while the design is
    being opened. errors: the objects in error looked up now (no signal tells of them). eyes False: of
    the last change that was more than something shown or hidden. places False: more than that and more
    than where something stands (for what a drag or an animation does not change; no eyes either).
    shapes False: more than an eye or a SHAPE."""
    from . import doc_epoch, failed_steps

    if not doc_epoch.installed() or doc.Restoring:
        return None
    log = _log(doc.Name)
    if log.ask_direct:
        from . import direct

        was, log.direct, log.ask_direct = log.direct, direct.is_direct(doc), False
        if was is not None and was != log.direct:
            log.everything()
    for name in list(log.going):  # (what was read while it was still there is read again)
        log.changed(name)
        log.lists, log.computed, log.arranged = {}, True, next(_NUMBERS)
        if doc.getObject(name) is None:
            log.going.discard(name)
    if errors and (log.computed or doc.Recomputing):
        log.computed = doc.Recomputing
        log.in_error({o.Name: failed_steps.why(o) for o in doc.Objects if not o.isValid()})
    if not places:
        return log.built
    if not shapes:
        return log.said
    return log.number if eyes else log.worked


def mark(doc):
    """A number to ask since() with later; None: any object may have changed by then."""
    now = number(doc, errors=False)
    if now is not None:
        _log(doc.Name).spread(doc)  # (what changed until here is stamped with this number)
    return now


def since(doc, number_then):
    """The names of the objects the changes after `number_then` (from mark) reached,
    or None: any may have changed."""
    if number(doc, errors=False) is None:
        return None
    log = _log(doc.Name)
    log.spread(doc)
    return log.since(number_then)


def listed(doc, question, look):
    """look(): objects of the design, chosen by nothing but what they are (their class, their Fission180Type). Kept
    until an object comes or goes or gets its type. (A watcher asks for such a list at each move of each component.)"""
    if number(doc, errors=False) is None:
        return look()
    lists = _log(doc.Name).lists
    if question not in lists:
        lists[question] = look()
    return list(lists[question])


def typed(doc):
    """The objects with a Fission180Type, in the design's order: a look for "every combine",
    "every joint origin"... need not ask all the origins and planes of an assembly each time."""
    return listed(doc, TYPE, lambda: [o for o in doc.Objects if getattr(o, TYPE, "")])


def of_kind(doc, kind, among="App::FeaturePython"):
    """The objects of this Fission180Type (and of the class `among`), in the design's order."""
    return listed(
        doc, (among, kind), lambda: [o for o in doc.findObjects(among) if getattr(o, TYPE, "") == kind]
    )


LOOK_S = 0.002  # one look at a few of the kept values (Kept.look): not felt between two pictures


def look_time():
    """How long one look may take: half as long with the headset on or on Android, where 72 to 120 pictures a second
    have to be ready in time."""
    headset = sys.modules.get(__package__ + ".vr_view")  # (loaded with the first look through one)
    held = hasattr(sys, "getandroidapilevel") or (headset is not None and headset.running())
    return LOOK_S / 2 if held else LOOK_S


class Kept:
    """What one reader keeps of each object: values(doc) is the dictionary {name: value} without
    those a change has reached since; the reader fills in what is missing. errors False: for
    values that do not depend on whether a step failed; eyes False: nor on what is shown; shapes False:
    nor on any shape or a body's last step."""

    def __init__(self, errors=True, eyes=True, shapes=True):
        self.errors, self.eyes, self.shapes = errors, eyes, shapes
        self._of = {}  # design -> [number, {name: value}, the longest kept first]
        _KEEPERS.append(self)

    def values(self, doc, errors=None):
        """errors False: as far as FreeCAD told of it (which objects are in error is not looked up now)."""
        now = number(doc, self.errors if errors is None else errors, self.eyes, shapes=self.shapes)
        if now is None:
            return {}
        entry = self._of.setdefault(doc.Name, [None, {}])
        if entry[0] != now:
            log = _log(doc.Name)
            log.spread(doc)
            names = log.since(entry[0], self.eyes, self.shapes)
            if names is None:
                entry[1] = {}
            else:
                for name in names:
                    entry[1].pop(name, None)
            entry[0] = now
        return entry[1]

    def due(self, doc, objs):
        """Those of `objs` a change reached since they were last asked for here."""
        seen = self.values(doc)
        found = [o for o in objs if o.Name not in seen]
        for obj in found:
            seen[obj.Name] = True
        return found

    def look(self, doc, read, seconds=None, clock=time.perf_counter):
        """Read a few of the objects again, whatever the log says, in case FreeCAD changed one without
        a word: read(name), the longest kept first, for `seconds` (look_time). True when one of them says something
        else now (it is put right here). Asked while nothing happens, all of them get their turn; a
        long look every few seconds was a hitch in an orbit and in VR (2026-12-29). Which objects are in error is not
        asked of all of them here, twice a second with the hands still: what is read again of a step says it of that
        one, and the whole read that follows then asks them all."""
        end, before = clock() + (look_time() if seconds is None else seconds), self._of.get(doc.Name, (None,))[0]
        kept = self.values(doc, False)
        # (another reader asked for the errors meanwhile: what that reached is no longer kept, and not shown yet)
        other = before is not None and self._of[doc.Name][0] != before
        for name in list(kept):
            was = kept.pop(name)
            try:
                value = read(name)
            except Exception:
                value = None  # (read with the whole design, which knows what to do with it)
            if value is not None:  # (None: no longer one of them)
                kept[name] = value  # (at the end)
            if value != was:
                other = True
            if clock() >= end:
                break
        return other

    def forget(self, doc_name=None, names=None):
        """Nothing kept any more: of `names` in a design, of the design, of all."""
        if doc_name is None:
            self._of.clear()
        elif names is None:
            self._of.pop(doc_name, None)
        else:
            for name in names:
                self._of.get(doc_name, [None, {}])[1].pop(name, None)


class Same:
    """The last answer to a question about a design, given again as long as it is worked out from the same."""

    def __init__(self):
        self._of = {}  # design -> {question: (what it was worked out from, the answer)}
        _KEEPERS.append(self)

    def ask(self, doc, what, work, question=None):
        held = self._of.setdefault(doc.Name, {})
        if question not in held or held[question][0] != what:
            held[question] = what, work()
        return held[question][1]

    def forget(self, doc_name=None):
        if doc_name is None:
            self._of.clear()
        else:
            self._of.pop(doc_name, None)


class Once:
    """What was worked out about a whole design, kept until anything in it changes (errors, eyes, shapes: as
    in Kept). The answer is shared: who asks for it only reads it."""

    def __init__(self, errors=True, eyes=True, shapes=True):
        self.errors, self.eyes, self.shapes = errors, eyes, shapes
        self._of = {}  # design -> (number, {question: answer})
        _KEEPERS.append(self)

    def ask(self, doc, work, question=None):
        now = number(doc, self.errors, self.eyes, shapes=self.shapes)
        if now is None:
            return work()
        held = self._of.get(doc.Name)
        if held is None or held[0] != now:
            held = self._of[doc.Name] = (now, {})
        if question not in held[1]:
            answer = work()
            if number(doc, self.errors, self.eyes, shapes=self.shapes) != now:
                return answer  # (it changed the design itself: true now, not kept)
            held[1][question] = answer
        return held[1][question]

    def forget(self, doc_name=None):
        if doc_name is None:
            self._of.clear()
        else:
            self._of.pop(doc_name, None)


def arranged(doc):
    """The number of the last change of which objects there are or of what is in a body or a component, or None."""
    return None if number(doc, errors=False) is None else _log(doc.Name).arranged


class Answers:
    """A test asked of every object of a design, again only of those a change reached (as Kept)."""

    def __init__(self, test, **kept):
        self.test = test
        self._kept = Kept(errors=False, **kept)
        self._of = {}  # design -> ({name: answer} in the design's order, a number)
        _KEEPERS.append(self)

    def of(self, doc):
        """({name: the answer} in the design's order, a number that is another one once an answer is)."""
        kept, now = self._kept.values(doc), {}
        for name in listed(doc, "names", lambda: [o.Name for o in doc.Objects]):
            if name not in kept:
                kept[name] = self.test(doc.getObject(name))
            now[name] = kept[name]
        held = self._of.get(doc.Name)
        if held is None or held[0] != now or list(held[0]) != list(now):
            held = self._of[doc.Name] = now, next(_NUMBERS)
        return held

    def forget(self, doc_name=None):
        if doc_name is None:
            self._of.clear()
        else:
            self._of.pop(doc_name, None)


class Chosen:
    """The objects of a design a test says yes to, in the design's order; the test is asked
    again only of those a change reached (it may not depend on whether a step failed). shapes: as in Kept."""

    def __init__(self, test, shapes=True):
        self.test = test
        self._kept = Kept(errors=False, shapes=shapes)
        self._list = Once(errors=False, shapes=shapes)

    def of(self, doc):
        return list(self._list.ask(doc, lambda: self._look(doc)))

    def _look(self, doc):
        kept = self._kept.values(doc)
        # (the names, not the objects: each is a new Python object, one list asked again took 10 ms on a large design)
        names = listed(doc, "names", lambda: [o.Name for o in doc.Objects])
        for name in names:
            if name not in kept:
                kept[name] = bool(self.test(doc.getObject(name)))
        return [doc.getObject(name) for name in names if kept[name]]
