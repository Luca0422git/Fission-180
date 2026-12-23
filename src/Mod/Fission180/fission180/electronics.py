# SPDX-License-Identifier: LGPL-2.1-or-later
"""An electronics design inside a design: the document side, without a window (feature-outline.md 7.28).

An **electronics design** is an App::FeaturePython (Fission180Type "ElecDesign"): one hidden text property for each
section of ecad/store.py. It is no step of the timeline. What it holds is an ecad.model.Design; the editors, the 3D
board and the AI tools all go through here:

    obj = create(doc, "Lamp")            a new one (inside the caller's undo step)
    found = designs(doc)                 every one of a document
    design = read(obj)                   the Design: the one in memory. Look, do not change it outside edit()
    with edit(obj, "Route") as design:   change it: one undo step, only the changed sections are written; an exception
        ...                              takes everything back
    watch(callback)                      callback(obj, sections) after every change, undo and redo too

Undo and redo give the property texts back; the Design in memory is made anew from them when somebody reads it.
Saved documents store "fission180.electronics.ElecDesignProxy": keep the name stable.
"""

import contextlib

import FreeCAD as App

from . import transactions, warn
from .ecad import model, store

TYPE = "ElecDesign"
PREFIX = "Elec_"  # Elec_board_tracks ...
GROUP = "Electronics"
_CACHE = {}  # (document name, object name) -> [Design, {section: text}]
_WATCHERS = []


class ElectronicsError(ValueError):
    """A refusal: its text is for the person."""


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
                _changed_outside(obj, prop[len(PREFIX):])
        except Exception as exc:
            warn("electronics: %s" % exc)

    def onDocumentRestored(self, obj):
        _CACHE.pop(_key(obj), None)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _key(obj):
    return obj.Document.Name, obj.Name


def is_design(obj):
    return getattr(obj, "Fission180Type", "") == TYPE


def designs(doc):
    return [] if doc is None else [one for one in doc.Objects if is_design(one)]


def add_text(obj, name, value=""):
    obj.addProperty("App::PropertyString", name, GROUP, "", 4 | 16)  # hidden, no recompute
    if value:
        setattr(obj, name, value)


def create(doc, name="Electronics", copper=2, design=None):
    """A new electronics design in `doc` (the caller has the undo step open), with `design` or an empty one in it."""
    design = design or model.new_design(name, copper)
    design.name = name
    obj = doc.addObject("App::FeaturePython", "Electronics")
    obj.addProperty("App::PropertyString", "Fission180Type", GROUP, "", 4 | 1).Fission180Type = TYPE
    proxy = ElecDesignProxy(obj)
    obj.Label = name
    texts = store.dump(design)
    proxy._writing = True
    try:
        for section in store.NAMES:
            add_text(obj, _prop(section), texts[section])
    finally:
        proxy._writing = False
    if App.GuiUp:
        obj.ViewObject.Proxy = 0
    _CACHE[_key(obj)] = [design, texts]
    return obj


def texts_of(obj):
    return {name: getattr(obj, _prop(name), "") for name in store.NAMES}


def read(obj):
    """The design's Design, read from the document when it is not in memory. Never change it outside edit()."""
    held = _CACHE.get(_key(obj))
    if held is None:
        texts = texts_of(obj)
        try:
            design = store.load(texts)
        except ValueError as exc:
            raise ElectronicsError(str(exc))
        held = _CACHE[_key(obj)] = [design, texts]
    return held[0]


@contextlib.contextmanager
def edit(obj, name, sections=None):
    """Change the Design as one undo step `name`. `sections`: the ones that can have changed (store.NAMES), to spare
    the writing of a big board's others; None: all are compared. Nested: the inner one joins the outer one."""
    proxy = obj.Proxy
    if getattr(proxy, "_editing", False):
        yield read(obj)
        if sections is None or proxy._sections is None:
            proxy._sections = None
        else:
            proxy._sections = set(proxy._sections) | set(sections)
        return
    design = read(obj)
    proxy._editing, proxy._sections = True, sections
    try:
        with transactions.undo_step(obj.Document, name):
            yield design
            changed = _write(obj, design, proxy._sections)
    except BaseException:
        _CACHE.pop(_key(obj), None)  # (half changed: read again from the document)
        raise
    finally:
        proxy._editing = False
    if changed:
        _tell(obj, changed)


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
    finally:
        proxy._writing = False
    return changed


def _changed_outside(obj, section):
    """An undo, a redo or a file being opened put another text there."""
    held = _CACHE.get(_key(obj))
    if held is not None and held[1].get(section) != getattr(obj, _prop(section), ""):
        _CACHE.pop(_key(obj), None)
        _tell(obj, [section])


def watch(callback):
    """callback(obj, [sections]) after every change. It must be quick (set a flag, start a timer) and must not raise."""
    if callback not in _WATCHERS:
        _WATCHERS.append(callback)


def unwatch(callback):
    if callback in _WATCHERS:
        _WATCHERS.remove(callback)


def _tell(obj, sections):
    for callback in list(_WATCHERS):
        try:
            callback(obj, sections)
        except Exception as exc:
            warn("electronics watcher: %s" % exc)


def forget(obj=None):
    """Drops what is in memory (a closed document; tests)."""
    if obj is None:
        _CACHE.clear()
    else:
        _CACHE.pop(_key(obj), None)
