# SPDX-License-Identifier: LGPL-2.1-or-later
"""A right click on a face, an edge or a sketch curve of the 3D view means that thing: its menu's
Press Pull, Create Sketch, Look At, Hide, Find in Browser... work on it (Fusion: Autodesk's API
page of the right-click menu says its context is what was clicked over, and nothing in an open
area). Before, every row worked on what had been selected earlier, so with nothing selected they
only said what to select.

What is taken is what is lit under the pointer: the very thing a left click would select, so the
selection filters and priorities hold. Something selected already stays selected and the menu is
about that (which of the two Fusion takes is not confirmed). Closing the menu, or a row that is
not about a thing (Undo, Fit...), lets the thing go again."""

import FreeCADGui as Gui

from . import warn

# rows that are not about one thing: they run with the selection as it was, empty
NOT_ABOUT = {
    "Std_Undo",
    "Std_Redo",
    "Std_ViewFitAll",
    "Std_ShowObjects",
    "Fission180_Fit",
    "Fission180_ShowAll",
    "Fission180_SelectOther",
    "Fission180_SetOrbitCenter",
    "Fission180_ResetOrbitCenter",
}


def _selected():
    return [
        (sel.DocumentName, sel.ObjectName, tuple(sel.SubElementNames))
        for sel in Gui.Selection.getSelectionEx("*", 0)
    ]


def take():
    """Select what is lit under the pointer, when nothing is selected and no command is open.
    -> what was taken (for let_go), or None. Never raises."""
    try:
        if Gui.Control.activeDialog() or _selected():
            return None
        lit = Gui.Selection.getPreselection()
        if not getattr(lit, "ObjectName", ""):
            return None
        names = list(getattr(lit, "SubElementNames", []) or [])
        points = list(getattr(lit, "PickedPoints", []) or [])
        where = tuple(points[0]) if points else ()
        Gui.Selection.addSelection(lit.DocumentName, lit.ObjectName, names[0] if names else "", *where)
        return _selected() or None
    except Exception as exc:
        warn("right click: %s" % exc)
        return None


def let_go(taken):
    """The selection is empty again, if it is still only what take() put there."""
    try:
        if taken and _selected() == taken:
            Gui.Selection.clearSelection()
    except Exception as exc:
        warn("right click: %s" % exc)
