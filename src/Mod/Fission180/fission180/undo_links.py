# SPDX-License-Identifier: LGPL-2.1-or-later
"""After Undo / Redo, re-link the formulas FreeCAD forgot.

FreeCAD 1.1 bug (found 2026-10-11, primitives work): undo a step that put a formula on a
value (a parameter typed in a dialog field, "=width"), then redo it: the formula is back
on the property, but its link to the parameter is not (the object's OutList lacks the
parameters object). Changing the parameter then changes nothing until the file is
reopened. It happens to PartDesign features (Pad, the primitives) and to Fission 180's 2D
helper objects; plain App::FeaturePython keeps its link.

Setting the same expression again rebuilds the link. That change is made outside any undo
step (FreeCAD records nothing, the undo/redo lists stay as they are), only for objects
whose links are really missing. The value is what its formula says, as when the step was undone:
nothing is to be computed for it, and it is no change of the design (undo_fast: each Undo of a
deleted component computed 130 steps for this, 9 s, 2026-12-29). Only when it is another one,
the design is recomputed.
install() is called once when the Fission 180 commands load.
"""
import re
from math import isclose

import FreeCAD as App

_STATE = {"observer": None}
_NAME = re.compile(r"(?:<<([^>]+)>>|\b([A-Za-z_][A-Za-z0-9_]*))\s*\.")


def referenced(doc, expression):
    """The document objects a FreeCAD expression reads (by name or <<label>>)."""
    found = []
    for label, name in _NAME.findall(expression or ""):
        obj = None
        if name:
            obj = doc.getObject(name)
        elif label:
            matches = doc.getObjectsByLabel(label)
            obj = matches[0] if matches else None
        if obj is not None and obj not in found:
            found.append(obj)
    return found


def broken(obj):
    """[(path, expression)] of obj's formulas whose objects are missing from its links."""
    out = []
    try:
        engine = list(obj.ExpressionEngine)
        if not engine:
            return out  # (most objects of a design: what they link to need not be put together)
        links = {o.Name for o in obj.OutList}
    except Exception:
        return out
    for path, expression in engine:
        needed = [o for o in referenced(obj.Document, expression) if o is not obj]
        if any(o.Name not in links for o in needed):
            out.append((path, expression))
    return out


def _by_place(obj, path):
    """A named sketch dimension's path by its place: FreeCAD refuses its own path of a name
    with a dot ("Invalid constraint path .Constraints.g0.width": the dimensions an AI's
    sketches carry), so those stayed unlinked, in the window too (2026-12-22)."""
    from . import parameters

    return parameters._index_path(obj, path) if "Constraints" in path else path


def _value(obj, path):
    """What stands at `path` now (Length, Placement.Base.x, Constraints[3]), as a number."""
    row = re.fullmatch(r"\.?Constraints\[(\d+)\]", path)
    if row:
        found = obj.getDatum(int(row.group(1)))
    else:
        found = obj
        for name in path.strip(".").split("."):
            found = getattr(found, name)
    return float(getattr(found, "Value", found))


def _as_it_says(obj, path, expression):
    """True when the value at `path` is what its formula says."""
    try:
        says = obj.evalExpression(expression)
        return isclose(_value(obj, path), float(getattr(says, "Value", says)), rel_tol=1e-9, abs_tol=1e-9)
    except Exception:
        return False  # (a text, a list: not known)


def _link_again(obj, forgotten):
    """(set at all, True when no value is another one now)."""
    done, same, touched = False, True, "Touched" in obj.State
    for path, expression in forgotten:
        try:
            path = _by_place(obj, path)
            obj.setExpression(path, None)
            obj.setExpression(path, expression)
            done = True
            same = same and _as_it_says(obj, path, expression)
        except Exception:
            pass
    if done and same and not touched:
        obj.purgeTouched()
    return done, same


def relink(doc):
    """Set the forgotten formulas again; returns the objects that were fixed."""
    from . import undo_fast

    fixed, others = [], False
    for obj in list(doc.Objects):
        forgotten = broken(obj)
        if not forgotten:
            continue
        with undo_fast.uncounted(obj):
            done, same = _link_again(obj, forgotten)
        if done:
            fixed.append(obj)
            others = others or not same
    if others:
        undo_fast.ledger(doc.Name).outside_change()
        try:
            from . import preview

            preview.recompute(doc)
        except Exception:
            pass
    return fixed


def _later(doc):
    try:
        from .compat import QtCore

        name = doc.Name
        QtCore.QTimer.singleShot(0, lambda: _run(name))
    except Exception:
        pass


def _run(name):
    try:
        doc = App.getDocument(name)
    except Exception:
        return
    try:
        if doc is None or doc.Recomputing:
            return
        fixed = relink(doc)
        if fixed:
            from . import log

            log("formulas re-linked after undo/redo: %s" % ", ".join(o.Label for o in fixed))
    except Exception as exc:
        from . import warn

        warn("could not re-link formulas: %s" % exc)


class _Observer:
    def slotUndoDocument(self, doc):
        _later(doc)

    def slotRedoDocument(self, doc):
        _later(doc)


def install():
    if _STATE["observer"] is not None:
        return
    _STATE["observer"] = _Observer()
    App.addDocumentObserver(_STATE["observer"])
