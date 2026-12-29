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

An error is a state FreeCAD sets without telling anyone: which objects are in error is looked
up at each question. As a last safety a reader drops a part of what it keeps now and then
(Kept.some_again), so that nothing stays wrong should FreeCAD ever change something silently.

Kept holds a value per object and forgets those a change reached. Without the watch
(doc_epoch.installed() false) nothing is kept and every read is a whole one, as before.
"""

import itertools

HOLDERS = ("App::Part", "PartDesign::Body", "App::Origin", "Assembly::AssemblyObject")
# FreeCAD's mark on a component when something in it was shown or hidden: no one shows it
SILENT = frozenset(("_GroupTouched",))
# These of a component or body say nothing about what is in it (an Origin's eye does: its planes)
OWN = frozenset(
    ("Shape", "Placement", "AddSubShape", "SuppressedShape", "_ElementMapVersion", "Tip", "Visibility")
)
TYPE = "Fission180Type"  # what Fission 180 calls the step (bodies.mark)
# The design's own switch that each of its bodies reads (direct.is_direct)
WIDE = frozenset(("CaptureHistory",))

# One count for all designs, never started again: a design closed and another opened under its
# name cannot be taken for the first one
_NUMBERS = itertools.count(1)


class Log:
    """The changes of one design, numbered."""

    def __init__(self):
        self.number = self.whole = next(_NUMBERS)  # whole: the last change that reached everything
        self.new = {}  # {object: whether what it holds is reached too} not spread yet
        self.at = {}  # {object: number of the last change that reached it}
        self.wrong = {}  # {the objects in error when last asked: what FreeCAD says of each}
        self.used = None  # {object: the objects it used when last looked at}; None: read them all
        self.typed = None  # the objects with a Fission180Type (typed), until one comes or goes
        self.going = set()  # objects FreeCAD said it deletes: still there while it says so

    def changed(self, name, deep=False):
        self.number = next(_NUMBERS)
        self.new[name] = deep or self.new.get(name, False)

    def everything(self):
        self.number = self.whole = next(_NUMBERS)
        self.new.clear()
        self.at.clear()
        self.used = self.typed = None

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
        if not self.new:
            return
        new, self.new = self.new, {}
        for name in _reached(doc, new, self.used):
            self.at[name] = self.number

    def since(self, number):
        """The objects a change after `number` reached, or None: all."""
        if number is None or number < self.whole:
            return None
        return [name for name, at in self.at.items() if at > number]


_LOGS = {}  # design -> Log
_KEEPERS = []  # every Kept and Once: they let go of a design that is closed


# -- told by doc_epoch's watch ----------------------------------------------------------------
def changed(obj, prop=None):
    if prop in SILENT:
        return
    try:
        doc = obj.Document
        if doc.Restoring:
            return  # (being opened: opened() says so once)
        if prop in WIDE:
            _log(doc.Name).everything()
            return
        if prop in (None, TYPE):  # (made, deleted, a property added or taken away)
            _log(doc.Name).typed = None
        deep = prop not in OWN or (prop == "Visibility" and obj.TypeId == "App::Origin")
        _log(doc.Name).changed(obj.Name, deep)
    except Exception:
        pass


def created(obj=None, *_args):
    try:
        _log(obj.Document.Name).going.discard(obj.Name)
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
    changed(obj, "Shape")  # (what it holds is as it was: an object that changes says so)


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
        _log(doc.Name).number = next(_NUMBERS)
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
    up, down = [], []
    for name, deep in new.items():
        found.update(used.get(name, ()))
        obj = doc.getObject(name)
        if obj is None:
            used.pop(name, None)
            continue
        before = used.get(name, ())
        used[name] = now = _names(obj.OutList)
        found.update(now)
        up.append(obj)
        if deep and obj.TypeId in HOLDERS:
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
    seen = set()
    while down:
        for inside in _held(down.pop()):
            if inside.Name not in seen:
                seen.add(inside.Name)
                down.append(inside)
    return found | seen


# -- asked by the readers ---------------------------------------------------------------------
def number(doc, errors=True):
    """The number of the design's last change; None without the watch, or while the design is
    being opened. errors: the objects in error looked up now (no signal tells of them)."""
    from . import doc_epoch

    if not doc_epoch.installed() or doc.Restoring:
        return None
    log = _log(doc.Name)
    for name in list(log.going):  # (what was read while it was still there is read again)
        log.changed(name)
        log.typed = None
        if doc.getObject(name) is None:
            log.going.discard(name)
    if errors:
        log.in_error({o.Name: o.getStatusString() for o in doc.Objects if not o.isValid()})
    return log.number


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


def typed(doc):
    """The objects with a Fission180Type, in the design's order: a look for "every combine",
    "every joint origin"... need not ask all the origins and planes of an assembly each time."""
    if number(doc, errors=False) is None:
        return [o for o in doc.Objects if getattr(o, TYPE, "")]
    log = _log(doc.Name)
    if log.typed is None:
        log.typed = [o for o in doc.Objects if getattr(o, TYPE, "")]
    return list(log.typed)


class Kept:
    """What one reader keeps of each object: values(doc) is the dictionary {name: value} without
    those a change has reached since; the reader fills in what is missing. errors False: for
    values that do not depend on whether a step failed."""

    def __init__(self, errors=True):
        self.errors = errors
        self._of = {}  # design -> [number, {name: value}, the longest kept first]
        _KEEPERS.append(self)

    def values(self, doc):
        now = number(doc, self.errors)
        if now is None:
            return {}
        entry = self._of.setdefault(doc.Name, [None, {}])
        if entry[0] != now:
            log = _log(doc.Name)
            log.spread(doc)
            names = log.since(entry[0])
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

    def some_again(self, doc, count):
        """Read `count` of the objects anew the next time, whatever the log says: a few at every
        look while nothing happens, so all of them in turn."""
        entry = self._of.get(doc.Name)
        if entry is None:
            return
        for name in list(entry[1])[:count]:  # (read again they go to the end)
            del entry[1][name]

    def forget(self, doc_name=None, names=None):
        """Nothing kept any more: of `names` in a design, of the design, of all."""
        if doc_name is None:
            self._of.clear()
        elif names is None:
            self._of.pop(doc_name, None)
        else:
            for name in names:
                self._of.get(doc_name, [None, {}])[1].pop(name, None)


class Once:
    """What was worked out about a whole design, kept until anything in it changes. The answer is
    shared: who asks for it only reads it."""

    def __init__(self, errors=True):
        self.errors = errors
        self._of = {}  # design -> (number, {question: answer})
        _KEEPERS.append(self)

    def ask(self, doc, work, question=None):
        now = number(doc, self.errors)
        if now is None:
            return work()
        held = self._of.get(doc.Name)
        if held is None or held[0] != now:
            held = self._of[doc.Name] = (now, {})
        if question not in held[1]:
            answer = work()
            if number(doc, self.errors) != now:
                return answer  # (it changed the design itself: true now, not kept)
            held[1][question] = answer
        return held[1][question]

    def forget(self, doc_name=None):
        if doc_name is None:
            self._of.clear()
        else:
            self._of.pop(doc_name, None)


class Chosen:
    """The objects of a design a test says yes to, in the design's order; the test is asked
    again only of those a change reached (it may not depend on whether a step failed)."""

    def __init__(self, test):
        self.test = test
        self._kept = Kept(errors=False)
        self._list = Once(errors=False)

    def of(self, doc):
        return list(self._list.ask(doc, lambda: self._look(doc)))

    def _look(self, doc):
        kept = self._kept.values(doc)
        found = []
        for obj in doc.Objects:
            name = obj.Name
            yes = kept.get(name)
            if yes is None:
                yes = kept[name] = bool(self.test(obj))
            if yes:
                found.append(obj)
        return found
