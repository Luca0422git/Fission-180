# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser's Features folder of a design without history (direct_features.py): a click picks a
feature's faces, a double-click or Edit Feature opens the fillet's, chamfer's or hole's own dialog,
Delete closes the body over it, Dissolve takes it off the list only. Never raises."""

import FreeCADGui as Gui

from . import commands, direct, direct_features, log, preview, taskui, warn
from . import transactions
from .i18n import tr


def rows(body):
    """What browser_core lists for a body: [{"id", "title", "icon", "editable"}]; [] with history."""
    try:
        if not direct.is_direct(body.Document):
            return []
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "icon": r.get("icon") or "box",
                "editable": bool(r.get("edit")),
            }
            for r in direct_features.records(body)
        ]
    except Exception:
        return []


def select(body, ident):
    """The feature's faces are picked in the 3D view (Fusion's reason for listing them)."""
    try:
        found = direct_features.record(body, ident)
        if found is None:
            return
        names = direct_features.faces_of(found, body.Tip.Shape)
        for name in names:
            Gui.Selection.addSelection(body.Tip, name)
    except Exception as exc:
        warn("feature faces: %s" % exc)


def edit(body, ident):
    """Edit Feature: the dialog of the fillet, chamfer or hole, on the body without it. One undo
    step; Cancel leaves the body as it was."""
    if body is None or not commands.finish_open_dialog():
        return
    doc = body.Document
    found = direct_features.record(body, ident)
    if found is None:
        return
    Gui.Selection.clearSelection()
    if not doc.UndoMode:
        doc.UndoMode = 1
    doc.openTransaction("Edit %s" % found["title"])  # no-tr
    try:
        step = direct_features.prepare_edit(body, ident)
        with taskui.in_open_step(doc):  # (the dialog works in this undo step)
            _open(step, found["kind"])
        opened = taskui.current() is not None
        problem = "" if opened else tr("{feature} could not be opened.", feature=found["title"])
    except direct_features.FeatureError as exc:
        opened, problem = False, str(exc)
    except Exception as exc:
        warn("edit %s: %s" % (found["title"], exc))
        opened, problem = False, tr("{feature} cannot be edited here: {error}", feature=found["title"], error=str(exc))
    if opened:
        log("editing %s without history" % found["title"])
        return
    preview.end_transaction(doc, abort=True)
    preview.recompute(doc)
    commands.tell(problem)


def _open(step, kind):
    if kind == "hole":
        from . import hole_ui

        hole_ui.edit(step)
    else:
        from . import fillet_ui

        (fillet_ui.edit_fillet if kind == "fillet" else fillet_ui.edit_chamfer)(step)


def _change(body, title, work):
    """work() as one undo step, baked. Returns True when it worked."""
    doc = body.Document
    if not commands.finish_open_dialog():
        return False
    Gui.Selection.clearSelection()
    if not doc.UndoMode:
        doc.UndoMode = 1
    doc.openTransaction(title)
    try:
        work()
        doc.recompute()
        direct.bake_before_commit(doc)
    except Exception as exc:
        transactions.close(doc, abort=True)
        preview.recompute(doc)
        if not isinstance(exc, direct_features.FeatureError):
            warn("%s: %s" % (title, exc))
        commands.tell(str(exc))
        return False
    transactions.close(doc)
    log(title.lower())
    return True


def _title(body, ident):
    return (direct_features.record(body, ident) or {}).get("title", "Feature")


def delete(body, idents):
    """Delete: the features' faces go and the body closes over them, one undo step."""

    def work():
        for ident in idents:
            direct_features.remove(body, ident)
            body.Document.recompute()

    titles = ", ".join(_title(body, i) for i in idents[:3])
    return _change(body, "Delete %s" % titles, work)  # no-tr


def dissolve(body, idents):
    def work():
        for ident in idents:
            direct_features.dissolve(body, ident)

    return _change(body, "Dissolve %s" % ", ".join(_title(body, i) for i in idents[:3]), work)  # no-tr


def rename(body, ident, title):
    return _change(body, "Rename", lambda: direct_features.rename(body, ident, title))
