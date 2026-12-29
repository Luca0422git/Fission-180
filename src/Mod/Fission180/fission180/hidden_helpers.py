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

Here: once a design has been opened or reverted (doc_opened: at the end of opening, and once
more a moment later), the helpers a step hid that show again are hidden. A helper is
recognised by what primitives.hide left on it: a Fission 180 role (Fission180Role) and no
row in the browser (ShowInTree off), which the restore keeps. A design that was not marked
as changed stays unmarked.
"""

import FreeCAD as App

from . import log, warn

ROLE = "Fission180Role"  # primitives.ROLE (not imported: primitives pulls in Part)


def is_hidden_helper(obj):
    """True for a helper a step hid on purpose (primitives.hide). Not a body's end (its Tip):
    the hidden steps a step drives in a body (a multi-body Join's merge, a Snap Fit's or a
    Lip's groove in the other body: Fission180Role, no browser row) are often the last step of
    that body, the one the body draws; hiding it hid the whole body after the design was
    opened again (CI, modeling2_bodies)."""
    try:
        if getattr(obj, "Fission180Type", "") == "InstanceCopy":
            # the hidden step a component's copy is built from (instances._add_copy), beside
            # the body that shows it: shown again, it stayed in view with that body's eye off
            return obj.ViewObject is not None
        if not getattr(obj, ROLE, ""):
            return False
        vobj = obj.ViewObject
        if vobj is None or "ShowInTree" not in vobj.PropertiesList:
            return False
        if vobj.ShowInTree:
            return False
        return not _ends_a_body(obj)
    except Exception:
        return False


def _ends_a_body(obj):
    """True when `obj` is the Tip of the PartDesign body it is in (what the body shows)."""
    try:
        for parent in obj.InList:
            if getattr(parent, "TypeId", "") == "PartDesign::Body" and parent.Tip is obj:
                return True
    except Exception:
        pass
    return False


def showing(doc, among=None):
    """The hidden helpers of `doc` that show now (among: only these are looked at)."""
    out = []
    for obj in list(getattr(doc, "Objects", []) or []) if among is None else among:
        try:
            if is_hidden_helper(obj) and (obj.Visibility or obj.ViewObject.Visibility):
                out.append(obj)
        except Exception:
            continue
    return out


def hide_again(doc, among=None):
    """Hide the helpers of `doc` that show (among: of these alone); returns how many. A design that was not marked
    as changed is not marked by it (nothing of the design changes). Never raises."""
    count = 0
    try:
        found = showing(doc, among)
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


def install():
    """Hide them again in every design opened or reverted (once). Never raises."""
    try:
        if App.GuiUp:
            from . import doc_opened

            doc_opened.on_opened(hide_again)  # (adds it once)
            doc_opened.on_copied(hide_again)  # (FreeCAD reads copies in as it reads a file)
    except Exception as exc:
        warn("hidden helpers: %s" % exc)
