# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing dimension keeps its edge when an unrelated step is undone after a change of the
dimension was taken back (drawing_track's note of the references before an Undo): real
FreeCAD, no window; run by Fission180Tests/unit/test_drawing_track_undo_freecad.py. Prints
"track undo check BAD <what>" for every failed check and "track undo check done <n>" at the
end.

FreeCAD has the design's `Transacting` flag on for an Undo, a Redo and also when a step is
taken back (a cancelled dialog, a refused edit). Only an Undo or a Redo ends with the signal
that puts the noted references back, so a note made while a step was taken back waited there
and was put back by the next Undo of anything.
"""

import FreeCAD as App

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "\ntrack undo check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _design():
    from fission180 import drawing, drawing_track

    doc = App.newDocument("TrackUndo")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width = 40, 25
    doc.recompute()
    page = drawing.create_drawing(doc, [box], standard="ISO", sheet="A3", label="Block")
    doc.recompute()
    view = drawing.add_base_view(page, [box], 150.0, 170.0, orientation="Top", scale=1.0)
    doc.recompute()
    dim = drawing.add_dimension(view, ["Edge1"], "Distance", (0.0, 0.0))
    doc.recompute()
    if drawing_track.PROP not in dim.PropertiesList:
        dim.addProperty("App::PropertyStringList", drawing_track.PROP, "Fission 180", "")
    doc.clearUndos()
    return doc, view, dim


def _edge(dim):
    names = []
    for _view, subs in dim.References2D:
        names += [subs] if isinstance(subs, str) else list(subs)
    return names


def main():
    from fission180 import drawing_track

    drawing_track.enable()
    doc, view, dim = _design()
    try:
        # a change of the dimension taken back (Esc)
        doc.openTransaction("Edit Dimension")
        dim.References2D = [(view, "Edge2")]
        doc.abortTransaction()
        _print(_edge(dim) == ["Edge1"], "a change taken back leaves the edge", _edge(dim))
        # an unrelated step, undone and redone
        doc.openTransaction("Rename")
        doc.getObject("Box").Label = "Plate"
        doc.commitTransaction()
        doc.undo()
        _print(_edge(dim) == ["Edge1"], "Undo of another step leaves the edge", _edge(dim))
        doc.redo()
        _print(_edge(dim) == ["Edge1"], "Redo of another step leaves the edge", _edge(dim))
        # what the note is for still works: the references right before the Undo are noted
        doc.openTransaction("Edit Dimension")
        dim.References2D = [(view, "Edge3")]
        doc.commitTransaction()
        doc.undo()
        _print(not drawing_track._BEFORE, "no note waits after an Undo", drawing_track._BEFORE)
    finally:
        name = doc.Name
        App.closeDocument(name)
    left = [k for k in drawing_track._BEFORE if k[0] == name]
    _print(not left, "no note waits after the design closed", left)
    print("\ntrack undo check done %d" % _count[0], flush=True)
