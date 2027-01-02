# SPDX-License-Identifier: LGPL-2.1-or-later
"""Selection Sets, the window side (selection_sets.py is the document side): Create Selection
Set from what is selected (the 3D view's right-click list, while something is selected), and
what the browser's Selection Sets rows do: a click selects the set's things again, Update puts
what is selected now into it (taken before the right-click selects the row), Rename and Delete
(the browser's own). Each change is one undo step."""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, selection_sets as sets, ui_icon_path, warn
from . import transactions
from .i18n import tfmt, tr

ICON = "select"


def current_picks(doc):
    """[(object, element or "")] of what is selected in `doc` (a face picked on a body is its
    body's; a body or a component picked in the browser is whole)."""
    from . import hole_common

    picks = []
    try:
        for sel in Gui.Selection.getSelectionEx(doc.Name):
            names = [n for n in (sel.SubElementNames or []) if n]
            if not names:
                picks.append((sel.Object, ""))
                continue
            for name in names:
                obj, short = hole_common.resolve(sel.Object, name)
                if obj is None:
                    continue
                if not short.startswith(("Face", "Edge", "Vertex")):
                    picks.append((obj, ""))  # a whole object picked by its path
                else:
                    picks.append((obj, short))
    except Exception as exc:
        warn("selection sets: %s" % exc)
    return picks


def _path(obj):
    """(the top object, the path from it down to `obj`, "A.B." or "") for FreeCAD's selection."""
    chain = [obj]
    try:
        parent = obj.getParentGeoFeatureGroup()
        while parent is not None and len(chain) < 50:
            chain.insert(0, parent)
            parent = parent.getParentGeoFeatureGroup()
    except Exception:
        pass
    top = chain[0]
    return top, "".join(o.Name + "." for o in chain[1:])


def reselect(obj):
    """Select the set's things again (in the 3D view and the browser). Returns how many."""
    doc = obj.Document
    found = sets.members(obj)
    Gui.Selection.clearSelection()
    count = 0
    for o, element in found:
        try:
            top, path = _path(o)
            Gui.Selection.addSelection(doc.Name, top.Name, path + element)
            count += 1
        except Exception as exc:
            warn("selection set %s: %s not selected (%s)" % (obj.Label, o.Label, exc))
    log("selection set %s selected (%d)" % (obj.Label, count))
    return count


def create(doc=None, picks=None):
    """Create Selection Set from `picks` (default: what is selected). One undo step."""
    doc = doc or App.ActiveDocument
    if doc is None:
        return None
    picks = current_picks(doc) if picks is None else picks
    if not picks:
        commands.tell(tr("Select something first (bodies, faces, edges, sketches...)."))
        return None
    doc.openTransaction(tr("Create Selection Set"))
    try:
        made = sets.create(doc, picks)
    except sets.SetError as exc:
        transactions.close(doc, abort=True)
        commands.tell(str(exc))
        return None
    except Exception as exc:
        transactions.close(doc, abort=True)
        warn("Create Selection Set failed: %s" % exc)
        return None
    transactions.close(doc)
    _refresh_browser()
    commands.tell(
        tr(
            "{name}: {contents}. Click it in the browser (Selection Sets) to select them again.",
            name=made.Label,
            contents=sets.describe(made),
        )
    )
    return made


def update(obj, picks):
    """Update: the set holds `picks` from now on. One undo step."""
    doc = obj.Document
    if not picks:
        commands.tell(tr("Select what the set should hold first, then Update."))
        return False
    doc.openTransaction(tr("Update {name}", name=obj.Label))
    try:
        sets.update(obj, picks)
    except sets.SetError as exc:
        transactions.close(doc, abort=True)
        commands.tell(str(exc))
        return False
    except Exception as exc:
        transactions.close(doc, abort=True)
        warn("Update selection set failed: %s" % exc)
        return False
    transactions.close(doc)
    _refresh_browser()
    commands.tell(tfmt("{name}: {contents}.", name=obj.Label, contents=sets.describe(obj)))
    return True


def _refresh_browser():
    try:
        from . import browser_ui

        widget = browser_ui.widget()
        if widget is not None:
            widget.refresh(force=True)
    except Exception:
        pass


# -- the 3D view's right-click list ----------------------------------------------------------------
def marking_entries(_center):
    """Create Selection Set under the right-click list while something is selected."""
    try:
        doc = App.ActiveDocument
        if doc is None or not Gui.Selection.getSelectionEx(doc.Name):
            return []
        if Gui.Control.activeDialog():
            return []  # (a command's picks: its list has OK and Cancel)
        from . import ribbon_config as cfg

        return [cfg.SEP, cfg.item(tr("Create Selection Set"), "Fission180_CreateSelectionSet", ICON)]
    except Exception:
        return []


def _install_marking():
    try:
        from . import marking_menu

        hooks = getattr(marking_menu, "CONTEXT_ITEMS", None)
        if hooks is not None and marking_entries not in hooks:
            hooks.append(marking_entries)
    except Exception as exc:
        warn("selection sets: no right-click entry in the 3D view (%s)" % exc)


class CreateSelectionSetCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Create Selection Set"),
            "ToolTip": tr("Keep what is selected as a set in the browser (Selection Sets): a click "
            "on it selects the same things again"),
            "Pixmap": ui_icon_path(ICON),
        }

    def IsActive(self):
        try:
            doc = App.ActiveDocument
            return doc is not None and bool(Gui.Selection.getSelectionEx(doc.Name))
        except Exception:
            return False

    def Activated(self):
        try:
            create()
        except Exception as exc:
            warn("Create Selection Set failed: %s" % exc)


COMMANDS = {"Fission180_CreateSelectionSet": CreateSelectionSetCommand}

_install_marking()
