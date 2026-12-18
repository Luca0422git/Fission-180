# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step's hidden helpers stay hidden when a saved design is opened.

Some steps sweep or cut with an object of their own that nobody should see: a Coil's small
section triangle (coil.CoilSection), a Gear's tooth profile, a Pipe's path. The step hides it
(primitives.hide: out of the 3D view and out of the browser) and the design is saved with it
hidden (Visibility false in both Document.xml and GuiDocument.xml). Yet right after the
design was opened again the coil's section showed at the coil's start: FreeCAD's own restore
switches it back on, inside App.openDocument with no Python involved (seen with a document
observer: Visibility false, then true; replay-d, known issue "Construction geometry can be
in the way"). Seen in GUI scenario construction_coil_reopen.

Here: once a design has been opened (made the active design at the end of opening, and once
more a moment later), the helpers a step hid that show again are hidden. A helper is
recognised by what primitives.hide left on it: a Fission 180 role (Fission180Role) and no
row in the browser (ShowInTree off), which the restore keeps. A design that was not marked
as changed stays unmarked.
"""

import FreeCAD as App

from . import log, warn

ROLE = "Fission180Role"  # primitives.ROLE (not imported: primitives pulls in Part)


def is_hidden_helper(obj):
    """True for a helper a step hid on purpose (primitives.hide)."""
    try:
        if not getattr(obj, ROLE, ""):
            return False
        vobj = obj.ViewObject
        if vobj is None or "ShowInTree" not in vobj.PropertiesList:
            return False
        return not vobj.ShowInTree
    except Exception:
        return False


def showing(doc):
    """The hidden helpers of `doc` that show now."""
    out = []
    for obj in list(getattr(doc, "Objects", []) or []):
        try:
            if is_hidden_helper(obj) and (obj.Visibility or obj.ViewObject.Visibility):
                out.append(obj)
        except Exception:
            continue
    return out


def hide_again(doc):
    """Hide the helpers of `doc` that show; returns how many. A design that was not marked
    as changed is not marked by it (nothing of the design changes). Never raises."""
    count = 0
    try:
        found = showing(doc)
        if not found:
            return 0
        gdoc = _gui_doc(doc)
        was = gdoc.Modified if gdoc is not None else True
        for obj in found:
            try:
                obj.ViewObject.Visibility = False
                obj.Visibility = False
                count += 1
            except Exception as exc:
                warn("hidden helpers: %s: %s" % (obj.Name, exc))
        if gdoc is not None and not was and gdoc.Modified:
            gdoc.Modified = False
        log("hid %d helper%s again in %s" % (count, "" if count == 1 else "s", doc.Label))
    except Exception as exc:
        warn("hidden helpers: %s" % exc)
    return count


def _gui_doc(doc):
    try:
        import FreeCADGui as Gui

        return Gui.getDocument(doc.Name)
    except Exception:
        return None


def _later(name):
    try:
        doc = App.listDocuments().get(name)
        if doc is not None:
            hide_again(doc)
    except Exception as exc:
        warn("hidden helpers: %s" % exc)


class _Watch:
    """An opened design is made (slotCreatedDocument), filled from its file, then made the
    active one (App/Application.cpp, openDocuments); Python observers have no "restore
    finished" call (legacy.py). Its helpers are hidden when it is activated, and once more
    a moment later (what FreeCAD's window side switches on after)."""

    def __init__(self):
        self.fresh = set()

    def slotCreatedDocument(self, doc):
        try:
            self.fresh.add(doc.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.fresh.discard(doc.Name)
        except Exception:
            pass

    def slotActivateDocument(self, doc):
        try:
            if not self.fresh:
                return
            names, self.fresh = list(self.fresh), set()
            from .compat import QtCore

            for name in names:
                _later(name)
                QtCore.QTimer.singleShot(0, lambda n=name: _later(n))
        except Exception as exc:
            warn("hidden helpers: %s" % exc)


_observer = {"app": None}


def install():
    """Watch every design that is opened (once). Never raises."""
    try:
        if _observer["app"] is None and App.GuiUp:
            _observer["app"] = _Watch()
            App.addDocumentObserver(_observer["app"])
    except Exception as exc:
        warn("hidden helpers: %s" % exc)
