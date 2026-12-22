# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo leaves alone what it has nothing to do with (real FreeCAD, no window; run by
Fission180Tests/unit/test_picks_renumbered_freecad.py). Prints "undo check BAD <what>" for every
failed check and "undo check done <n>" at the end.

A command on a sketch was cancelled (its changes taken back); some time later a step was made
and undone. FreeCAD then solved that sketch again and left it out of date, and everything
built on it was built again: Ctrl+Z of a joint rebuilt a whole housing (found 2026-12-22).
"""

import FreeCAD as App
import Part

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nundo check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _touched(doc):
    return [o.Name for o in doc.Objects if "Touched" in o.State]


def main():
    from fission180 import undo_fast

    undo_fast.install()
    doc = App.newDocument("UndoSketch")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        points = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
        for a, b in zip(points, points[1:] + points[:1]):
            sketch.addGeometry(Part.LineSegment(a, b), False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10
        doc.recompute()

        def cancelled():
            doc.openTransaction("Cancelled")
            sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)
            doc.abortTransaction()

        def undo_of_a_new_step():
            doc.openTransaction("Another step")
            box = doc.addObject("Part::Box", "Box")
            doc.recompute()
            doc.commitTransaction()
            assert box is not None
            doc.undo()

        cancelled()
        doc.recompute()
        volume = pad.Shape.Volume
        _print(not _touched(doc), "up to date after the cancelled command", _touched(doc))
        undo_of_a_new_step()
        _print("Sketch" not in _touched(doc), "the sketch is left alone by another step's Undo", _touched(doc))
        _print(abs(volume - 12000) < 1e-6 and sketch.GeometryCount == 4, "nothing changed", volume)
        doc.redo()
        _print("Sketch" not in _touched(doc), "...and by its Redo", _touched(doc))
        doc.undo()

        doc.openTransaction("Hole")
        sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)
        doc.recompute()
        doc.commitTransaction()
        cancelled()
        doc.undo()
        _print(sketch.GeometryCount == 4, "the Undo of an edit of the sketch", sketch.GeometryCount)
        doc.recompute()
        _print(abs(pad.Shape.Volume - 12000) < 1e-6, "...gives the part back", pad.Shape.Volume)

        cancelled()
        sketch.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3), False)  # (not computed yet)
        undo_of_a_new_step()
        _print("Sketch" in _touched(doc), "a sketch out of date before the Undo stays so", _touched(doc))
        doc.recompute()
        _print(pad.Shape.Volume < 11990, "...and is computed", pad.Shape.Volume)
    finally:
        App.closeDocument(doc.Name)
    print("\nundo check done %d" % _count[0], flush=True)
