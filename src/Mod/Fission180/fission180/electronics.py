# SPDX-License-Identifier: LGPL-2.1-or-later
"""An electronics design inside a design: the document side, without a window (feature-outline.md 7.28).

An **electronics design** is an App::FeaturePython (Fission180Type "ElecDesign"): one hidden text property for each
section of ecad/store.py. It is no step of the timeline and no row of the browser's folders (the browser has an
Electronics node of its own: electronics_browser.py). What it holds is an ecad.model.Design; the editors, the 3D
board and the AI tools all go through here:

    obj = create(doc, "Lamp")            a new one, one undo step (or part of the step that is open)
    found = designs(doc)                 every one of a document
    design = read(obj)                   the Design: the one in memory. Look, do not change it outside edit(). Unreadable:
                                         the file is damaged; readable(doc) goes past such a one
    with edit(obj, "Route") as design:   change it: one undo step, only the changed sections are written; an exception
        ...                              takes everything back
    watch(callback)                      callback(obj, sections) after every change, undo and redo too

- read() can give another object after an edit was refused, an Undo or a Redo: ask it each time, keep uids, not Things.
- edit() inside an undo step somebody has open (an AI tool, a command) joins it. edit() inside edit() of the same
  design joins the outer one; an exception that leaves the inner one takes the outer one back too, even when it was
  caught in between (what it had changed cannot be told apart).
- A watcher hears of an Undo or Redo once, when all of it is done.
- follow(callback): callback(obj, design, sections) INSIDE the undo step, after the sections were written: what must
  change with the design in the same step (the 3D board).

Undo and redo give the property texts back; the Design in memory is made anew from them when somebody reads it.
Saved documents store "fission180.electronics.ElecDesignProxy": keep the name stable.
"""

import contextlib

import FreeCAD as App

from . import bodies, change_log, transactions, warn
from .ecad import model, store
from .i18n import tr

TYPE = "ElecDesign"
PREFIX = "Elec_"  # Elec_board_tracks ...
GROUP = "Electronics"
_CACHE = {}  # (document name, object name) -> [Design, {section: text}]
_BEFORE = {}  # as _CACHE: what was in memory before the document changed under it (see _outdated)
_WATCHERS = []
_FOLLOWERS = []
_LATER = {}  # document name -> {object name: [sections]}: changed by the Undo / Redo / abort that is running
_OBSERVER = []


class ElectronicsError(ValueError):
    """A refusal: its text is for the person."""


class Unreadable(ElectronicsError):
    """What a design's file holds of it cannot be read. It is left as it is: an earlier version can bring it back."""


def _prop(section):
    return PREFIX + section


class ElecDesignProxy:
    """The document object's own class: nothing to compute, it only passes on that its texts changed."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        try:
            if prop.startswith(PREFIX) and not getattr(self, "_writing", False):
                _changed_outside(obj, prop[len(PREFIX) :])
        except Exception as exc:
            warn("electronics: %s" % exc)

    def onDocumentRestored(self, obj):
        _CACHE.pop(_key(obj), None)
        _BEFORE.pop(_key(obj), None)
        _observe()

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Observer:
    """Undo, Redo and a step taken back, once they are done; documents and designs that go."""

    def slotUndoDocument(self, doc):
        _tell_later(doc)

    def slotRedoDocument(self, doc):
        _tell_later(doc)

    def slotAbortTransaction(self, doc):
        _tell_later(doc)

    def slotDeletedDocument(self, doc):
        try:
            name = doc.Name
            _LATER.pop(name, None)
            for held in (_CACHE, _BEFORE):
                for key in [k for k in held if k[0] == name]:
                    del held[key]
        except Exception as exc:
            warn("electronics, a design closed: %s" % exc)

    def slotDeletedObject(self, obj):
        try:
            if is_design(obj):
                _CACHE.pop(_key(obj), None)
                _BEFORE.pop(_key(obj), None)
        except Exception as exc:
            warn("electronics, a design deleted: %s" % exc)


def _observe():
    if not _OBSERVER:
        _OBSERVER.append(_Observer())
        App.addDocumentObserver(_OBSERVER[0])


def _key(obj):
    return obj.Document.Name, obj.Name


def is_design(obj):
    return getattr(obj, "Fission180Type", "") == TYPE


def designs(doc):
    """The electronics designs of a document, the oldest first."""
    return change_log.of_kind(doc, TYPE) if doc is not None else []


def add_text(obj, name, value=""):
    obj.addProperty("App::PropertyString", name, GROUP, "", 4 | 8)  # hidden; changing it asks for no recompute
    if value:
        setattr(obj, name, value)


_CLOSING = set()  # documents whose undo step is being closed: what is edited now still belongs to it


@contextlib.contextmanager
def closing(doc):
    """For a slotBeforeCloseTransaction: edits inside belong to the step that is being closed (FreeCAD says there that no
    step is open, though it still takes changes)."""
    _CLOSING.add(doc.Name)
    try:
        yield
    finally:
        _CLOSING.discard(doc.Name)


@contextlib.contextmanager
def _step(doc, name):
    """An undo step of its own, or part of the one that is open (an AI tool's, a command's) or just being closed."""
    if App.getActiveTransaction() is not None or doc.Name in _CLOSING:
        yield
        return
    with transactions.undo_step(doc, name):
        yield


def _named(design, name):
    design.name = name
    return design


def create(doc, name="Electronics", copper=2, design=None, texts=None):
    """A new electronics design in `doc`, with `design` or an empty one in it: one undo step, or part of the open one.
    `texts`: store.dump(design) made before (a big design read beside the window)."""
    name = store.whole(name)
    design = design or model.new_design(name, copper)
    if texts is not None and design.name != name:
        texts = dict(texts, **store.dump(_named(design, name), ["design"]))
    design.name = name
    _observe()
    with _step(doc, tr("New Electronics Design")):
        obj = doc.addObject("App::FeaturePython", "Electronics")
        obj.addProperty("App::PropertyString", "Fission180Type", GROUP, "", 4).Fission180Type = TYPE
        proxy = ElecDesignProxy(obj)
        bodies.hide_from_timeline(obj)
        obj.Label = name
        texts = texts or store.dump(design)
        proxy._writing = True
        try:
            for section in store.NAMES:
                add_text(obj, _prop(section), texts[section])
        finally:
            proxy._writing = False
        if App.GuiUp:
            obj.ViewObject.Proxy = 0
        obj.purgeTouched()
        _CACHE[_key(obj)] = [design, texts]
    _tell(obj, list(store.NAMES))
    return obj


def remove(obj, name=tr("Delete Electronics Design")):
    """The electronics design goes, with its 3D board: one undo step."""
    doc = obj.Document
    with _step(doc, name):
        from . import electronics_board3d

        try:
            part = electronics_board3d.component(obj)
        except Unreadable:  # (the board says itself whose it is)
            part = next((one for one in doc.findObjects("App::Part") if getattr(one, electronics_board3d.OWNER, "") == obj.Name), None)
        if part is not None:
            from . import components, timeline_ops

            with timeline_ops.inside(doc):  # (else it is an undo step of its own, and one Undo brings the design back without its board)
                components.remove(doc, part)
        doc.removeObject(obj.Name)


def rename(obj, name):
    """Its name in the browser and on its tabs: one undo step."""
    with edit(obj, tr("Rename {name}", name=obj.Label), ["design"]) as design:
        design.name = store.whole(name)



def readable(doc):
    """[(electronics design, its Design)] of a document: one that is damaged does not stop the others."""
    found = []
    for obj in designs(doc):
        try:
            found.append((obj, read(obj)))
        except ElectronicsError:
            pass  # (its row in the browser and its editors say why)
    return found


def texts_of(obj):
    return {name: getattr(obj, _prop(name), "") for name in store.NAMES}


class Gone(ElectronicsError):
    """The electronics design was deleted, or its document closed."""


def there(obj):
    """It is still in its document. (Writing into one that is not crashes FreeCAD.)"""
    try:
        return obj.Document is not None and bool(obj.Name) and obj.Document.getObject(obj.Name) is not None
    except (ReferenceError, RuntimeError, AttributeError):
        return False


def read(obj):
    """The design's Design, read from the document when it is not in memory. Never change it outside edit()."""
    held = _CACHE.get(_key(obj))
    if held is None:
        _observe()
        texts = texts_of(obj)
        try:
            design = store.load(texts, _BEFORE.pop(_key(obj), None))
        except store.Damaged as exc:
            raise Unreadable(tr("{design} is damaged in this file: {what}. Nothing of it was changed: open an earlier version of this design (File > Version History), or delete it.",
                                design=obj.Label, what=str(exc)))  # fmt: skip
        except ValueError as exc:
            raise Unreadable(str(exc))
        held = _CACHE[_key(obj)] = [design, texts]
        _companions(obj, design)
    return held[0]


def _companions(obj, design):
    """What a design is joined to in 3D is watched from the moment it is read."""
    if design.link.component:
        from . import electronics_board3d

        electronics_board3d.watch()
    if design.link.outline:
        from . import electronics_sketch

        electronics_sketch.know(obj, design)
    if design.link.options.get("enclosures"):
        from . import electronics_enclosure

        electronics_enclosure.watch()


@contextlib.contextmanager
def edit(obj, name, sections=None):
    """Change the Design as one undo step `name`. `sections`: the ones that can have changed (store.NAMES), to spare
    the writing of a big board's others; None: all are compared. See the module's text for steps inside steps."""
    if not there(obj):
        raise Gone(tr("This electronics design is not there any more: nothing was changed."))
    proxy = obj.Proxy
    if getattr(proxy, "_editing", False):
        proxy._sections = None if sections is None or proxy._sections is None else set(proxy._sections) | set(sections)
        try:
            yield read(obj)
        except BaseException as exc:
            proxy._failed = proxy._failed or exc
            raise
        return
    design = read(obj)
    held = _CACHE[_key(obj)]
    proxy._editing, proxy._sections, proxy._failed = True, None if sections is None else set(sections), None
    changed = []
    try:
        proxy._own_step = App.getActiveTransaction() is None and obj.Document.Name not in _CLOSING
        with _step(obj.Document, name):
            yield design
            if proxy._failed is not None:
                raise proxy._failed
            _CACHE[_key(obj)] = held
            changed = _write(obj, design, proxy._sections)
            if changed:
                changed = _follow(obj, design, changed)
    except BaseException:
        _CACHE.pop(_key(obj), None)  # (half changed: read again from the document, all of it)
        _BEFORE.pop(_key(obj), None)
        raise
    finally:
        proxy._editing, proxy._failed = False, None
    if changed:
        _tell(obj, changed)


def undoes(obj):
    """Inside edit(): whether an error takes back everything (the undo step is edit's own, not a dialog's that stays open)."""
    return bool(getattr(obj.Proxy, "_own_step", False))


def editing(obj):
    """True inside edit() of this design."""
    return bool(getattr(getattr(obj, "Proxy", None), "_editing", False))


def _write(obj, design, sections):
    held, changed = _CACHE[_key(obj)][1], []
    proxy = obj.Proxy
    proxy._writing = True
    try:
        for section, text in store.dump(design, sections).items():
            if held.get(section) != text:
                if not hasattr(obj, _prop(section)):
                    add_text(obj, _prop(section))
                setattr(obj, _prop(section), text)
                held[section] = text
                changed.append(section)
        if "design" in changed and design.name and obj.Label != design.name:
            obj.Label = design.name
    finally:
        proxy._writing = False
    return changed


def _follow(obj, design, changed):
    """The followers, each in the same undo step; what they change in the design is written too."""
    _companions(obj, design)
    everything = list(changed)
    for callback in list(_FOLLOWERS):
        more = callback(obj, design, list(everything))
        if more:
            everything += [s for s in _write(obj, design, more) if s not in everything]
    return everything


def _outdated(obj):
    """What is in memory is no longer what the document says. It is kept for read(), which takes over the sections that did not
    change; not while an edit runs: then what is in memory is half changed."""
    held = _CACHE.pop(_key(obj), None)
    if editing(obj):
        _BEFORE.pop(_key(obj), None)
    elif held is not None:
        _BEFORE[_key(obj)] = held


def _changed_outside(obj, section):
    """An undo, a redo or a file being opened put another text there."""
    held = _CACHE.get(_key(obj))
    if held is None or held[1].get(section) != getattr(obj, _prop(section), ""):
        _outdated(obj)
        doc = obj.Document
        if doc.Restoring:
            return
        if doc.Transacting:
            found = _LATER.setdefault(doc.Name, {}).setdefault(obj.Name, [])
            if section not in found:
                found.append(section)
        else:
            _tell(obj, [section])


def _tell_later(doc):
    try:
        for name, sections in _LATER.pop(doc.Name, {}).items():
            obj = doc.getObject(name)
            if obj is not None and is_design(obj):
                _outdated(obj)
                _tell(obj, sections)
    except Exception as exc:
        warn("electronics after an undo: %s" % exc)


def watch(callback):
    """callback(obj, [sections]) after every change. It must be quick (set a flag, start a timer) and must not raise."""
    if callback not in _WATCHERS:
        _WATCHERS.append(callback)


def unwatch(callback):
    if callback in _WATCHERS:
        _WATCHERS.remove(callback)


def follow(callback):
    """callback(obj, design, [sections]) inside the undo step, right after the sections were written. It may change the
    document and the design; it returns the names of the sections it changed (or None). What it raises refuses the
    whole edit."""
    if callback not in _FOLLOWERS:
        _FOLLOWERS.append(callback)


def follow_first(callback):
    """As follow(), before the others: what it changes is news to them (the outline's sketch, then the 3D board)."""
    if callback not in _FOLLOWERS:
        _FOLLOWERS.insert(0, callback)


def unfollow(callback):
    if callback in _FOLLOWERS:
        _FOLLOWERS.remove(callback)


def _tell(obj, sections):
    for callback in list(_WATCHERS):
        try:
            callback(obj, sections)
        except Exception as exc:
            warn("electronics watcher: %s" % exc)


def forget(obj=None):
    """Drops what is in memory (tests)."""
    if obj is None:
        _CACHE.clear()
        _BEFORE.clear()
    else:
        _CACHE.pop(_key(obj), None)
        _BEFORE.pop(_key(obj), None)
