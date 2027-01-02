# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Selection Sets: select things, right-click > Create Selection Set; the set is a row
in the browser's Selection Sets folder: a click selects its things again, Rename, Update (with
what is selected now) and Delete. The document side, no Qt (selection_sets_ui.py is the window
side). Spec: docs/fission180/parity/selection.md ("Selection sets").

A set is an App::FeaturePython (Fission180Type "SelectionSet", at the top of the design, not a
step of the timeline) holding:
  Objects     whole things (bodies, components, sketches, construction planes, joints...):
              App::PropertyLinkListGlobal
  Elements    faces, edges and corners, each on the object whose shape it is a part of (a
              body: the element of its solid as it stands): App::PropertyLinkSubListGlobal.
              FreeCAD keeps such a link on the same face when a later step renumbers the
              faces (its element map: Face6 becomes Face2 after a cut, the top face still)
  Fission180Signatures   what each element was (its kind, size and place: joints'
              element_signature), JSON: an element FreeCAD lost ("?Edge1", split or merged
              by a later step) is found again by likeness when the set is used.
Saved with the design; every change is one undo step (the caller's).
"""

import json

from . import bodies, log
from .i18n import tjoin, tr, trn

TYPE = "SelectionSet"
OBJECTS = "Objects"
ELEMENTS = "Elements"
SIGNATURES = "Fission180Signatures"
FOLDER = tr("Selection Sets")


class SetError(ValueError):
    """The set cannot be made or changed; the message says why."""


class SelectionSetFeature:
    """Saved as "fission180.selection_sets.SelectionSetFeature": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        bodies.mark(obj, TYPE)
        if OBJECTS not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkListGlobal", OBJECTS, "Selection Set", "Whole things")
        if ELEMENTS not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyLinkSubListGlobal", ELEMENTS, "Selection Set", "Faces, edges, corners"
            )
        if SIGNATURES not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", SIGNATURES, "Selection Set", "", 4)
        bodies.hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def is_selection_set(obj):
    try:
        return obj is not None and getattr(obj, "Fission180Type", "") == TYPE
    except Exception:
        return False


def selection_sets(doc):
    return [o for o in doc.Objects if is_selection_set(o)]


def next_label(doc):
    """ "Selection Set1", "Selection Set2"... (Fusion's names), the first one not taken."""
    taken = {o.Label for o in doc.Objects}
    n = 1
    while "Selection Set%d" % n in taken:  # no-tr
        n += 1
    return "Selection Set%d" % n  # no-tr (a name in the design)


# -- what a pick is ----------------------------------------------------------------------------
def owner_of(obj):
    """The object whose shape an element of `obj` is named on in a set: a body for one of its
    steps (the body's solid as it stands: a later step keeps it), else the object."""
    body = bodies.body_of(obj) if obj is not None else None
    if body is not None and obj is not body:
        try:
            if body.Tip is obj or obj.TypeId.startswith("PartDesign::"):
                return body
        except Exception:
            pass
    return obj


def _shape(obj):
    try:
        shape = obj.Shape
        return None if shape.isNull() else shape
    except Exception:
        return None


def _signature(obj, element):
    from . import joints

    shape = _shape(obj)
    if shape is None:
        return None
    try:
        return joints.made_signature(obj, shape, element)
    except Exception:
        return None


def _entries(picks):
    """[(object, element)] of picks (object, element or "") as the set stores them: each
    element on its owner (owner_of), no repeats, whole objects as (object, "")."""
    out = []
    for obj, element in picks:
        if obj is None:
            continue
        element = (element or "").split(".")[-1]
        if element:
            obj = owner_of(obj)
        key = (obj.Name, element)
        if key not in [(o.Name, e) for o, e in out]:
            out.append((obj, element))
    return out


def _store(obj, picks):
    entries = _entries(picks)
    if not entries:
        raise SetError(tr("Select something first (bodies, faces, edges, sketches...)."))
    whole = [o for o, e in entries if not e]
    grouped = {}
    order = []
    for o, e in entries:
        if not e:
            continue
        if o.Name not in grouped:
            grouped[o.Name] = (o, [])
            order.append(o.Name)
        grouped[o.Name][1].append(e)
    elements = [(grouped[n][0], list(grouped[n][1])) for n in order]
    signatures = {}
    for o, names in elements:
        for e in names:
            sig = _signature(o, e)
            if sig is not None:
                signatures.setdefault(o.Name, {})[e] = sig
    setattr(obj, OBJECTS, whole)
    setattr(obj, ELEMENTS, elements)
    setattr(obj, SIGNATURES, json.dumps(signatures, sort_keys=True))
    return entries


def create(doc, picks, label=None):
    """A new selection set of `picks` [(object, element or "")]. The caller holds the undo
    step. Returns it."""
    entries = _entries(picks)
    if not entries:
        raise SetError(tr("Select something first (bodies, faces, edges, sketches...)."))
    obj = doc.addObject("App::FeaturePython", TYPE)
    SelectionSetFeature(obj)
    obj.Label = label or next_label(doc)
    _store(obj, picks)
    log("selection set %s made (%d things)" % (obj.Label, len(entries)))
    return obj


def update(obj, picks):
    """The set holds `picks` from now on (Fusion: Update). Returns its entries."""
    entries = _store(obj, picks)
    log("selection set %s updated (%d things)" % (obj.Label, len(entries)))
    return entries


def _found_again(obj, name, sig):
    """The element of `obj`'s shape that is the one stored as `sig` (it was renumbered or
    split by a later step and FreeCAD lost it), or ""."""
    from . import joints

    shape = _shape(obj)
    if shape is None or not sig:
        return ""
    try:
        found = joints.find_element(shape, sig)
        if not found:
            found = joints.find_alike(shape, sig, obj)
        return found or ""
    except Exception:
        return ""


def _says_gone(obj):
    """True when the set says that something it held is gone."""
    from . import timeline_ops

    try:
        return timeline_ops.problem(obj)[0] != ""
    except Exception:
        return False


def members(obj):
    """[(object, element or "")] the set selects now: its whole things, then its elements by
    the names FreeCAD keeps them under (followed through later steps); an element FreeCAD lost
    is found again by likeness; one found nowhere is left out."""
    out = []
    for o in getattr(obj, OBJECTS, []) or []:
        if o is not None:
            out.append((o, ""))
    try:
        signatures = json.loads(getattr(obj, SIGNATURES, "") or "{}")
    except Exception:
        signatures = {}
    from . import picks

    watched = bool(getattr(obj, picks.PICKS, "")) and _says_gone(obj)
    stored = list(getattr(obj, ELEMENTS, []) or [])
    for o, names in stored:
        if o is None:
            continue
        shape = _shape(o)
        known = signatures.get(o.Name, {})
        old = list(known)
        for i, name in enumerate(names):
            short = name.split(".")[-1]
            lost = short.startswith("?") or shape is None
            if not lost:
                try:
                    shape.getElement(short)
                except Exception:
                    lost = True
            if lost:
                was = short.lstrip("?")
                sig = known.get(was) or (known.get(old[i]) if i < len(old) else None)
                # (picks.py watches the set: what it did not find is gone, and the set says so)
                short = _found_again(o, was, sig) if not watched else ""
                if not short:
                    _gone(obj, o, was)
                    continue
            out.append((o, short))
    return out


_TOLD_GONE = set()  # (document, set, object, element) already logged: the browser asks often


def _gone(obj, owner, element):
    key = (obj.Document.Name, obj.Name, owner.Name, element)
    if key not in _TOLD_GONE:
        _TOLD_GONE.add(key)
        log("selection set %s: %s of %s is gone" % (obj.Label, element, owner.Label))


def describe(obj):
    """ "3 faces, 1 body" (a row's tooltip)."""
    counts = {}
    for o, e in members(obj):
        kind = e.rstrip("0123456789").lower() if e else _kind_word(o)
        counts[kind] = counts.get(kind, 0) + 1
    parts = [_counted(kind, n) for kind, n in sorted(counts.items())]
    return tjoin(", ", parts) or tr("nothing (what it held is gone)")


_COUNTED = {
    "body": lambda n: trn("{n} body", "{n} bodies", n),
    "component": lambda n: trn("{n} component", "{n} components", n),
    "edge": lambda n: trn("{n} edge", "{n} edges", n),
    "face": lambda n: trn("{n} face", "{n} faces", n),
    "object": lambda n: trn("{n} object", "{n} objects", n),
    "sketch": lambda n: trn("{n} sketch", "{n} sketches", n),
    "vertex": lambda n: trn("{n} vertex", "{n} vertices", n),
}


def _counted(kind, n):
    if kind in _COUNTED:
        return _COUNTED[kind](n)
    return "%d %s" % (n, kind if n == 1 else kind + "s")  # no-tr


def _kind_word(obj):
    try:
        if obj.TypeId == "PartDesign::Body":
            return "body"
        if obj.TypeId == "App::Part":
            return "component"
        if obj.TypeId == "Sketcher::SketchObject":
            return "sketch"
    except Exception:
        pass
    return "object"
