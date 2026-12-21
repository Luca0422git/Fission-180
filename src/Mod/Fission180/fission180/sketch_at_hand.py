# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long "the one right-clicked" stays the one a sketch command means.

The right-click menu's Tangent Handle, Toggle Curvature Display, Edit Pattern and Toggle Driven
work on what was under the pointer when the menu opened: by the time the entry is clicked the
pointer is over the menu. That was kept by the sketch's name alone (Toggle Driven's for a
minute), so with the menu closed again and another curve clicked, the command chosen from the
ribbon, the search or a key still changed the first one; also in another design whose sketch
has the same name.

`mark(sketch)` is taken as the menu opens and kept with what was found; what was found counts
only while mark(sketch) is still the same: the same design and sketch, nothing drawn or deleted
in it, and the same selection.
"""


def _selected(sketch):
    try:
        import FreeCADGui as Gui

        names = []
        for sel in Gui.Selection.getSelectionEx():
            names.append((sel.DocumentName, sel.ObjectName, tuple(sel.SubElementNames)))
        return tuple(names)
    except Exception:
        return ()  # (no window)


def mark(sketch):
    """What must stay as it is for a right-click's find to count. None without a sketch."""
    try:
        return (
            sketch.Document.Name,
            sketch.Name,
            len(sketch.Geometry),
            len(sketch.Constraints),
            _selected(sketch),
        )
    except Exception:
        return None


def holds(kept, sketch):
    """True while `kept` (a mark) still describes `sketch`."""
    return kept is not None and kept == mark(sketch)
