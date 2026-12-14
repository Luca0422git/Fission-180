# SPDX-License-Identifier: LGPL-2.1-or-later
"""extrude._whole_sketch_faces (a whole sketch as a profile) keeps the faces it made per
sketch shape (E6-07): asked again for the same sketch it gives the same faces (as copies: a
caller that moves them changes nothing kept), and a sketch that changed gets new ones. In
real FreeCAD without a window.

Run by Fission180Tests/unit/test_whole_faces_freecad.py; prints "whole faces BAD ..." lines
and "whole faces done <checks>"."""

import FreeCAD as App


def _summary(faces):
    return [
        (round(f.Area, 9), len(f.Wires), len(f.Edges), tuple(round(c, 9) for c in f.CenterOfMass))
        for f in faces
    ]


def main():
    import Part

    from fission180 import extrude

    count = [0]

    def check(name, ok, detail=""):
        count[0] += 1
        if not ok:
            print("whole faces BAD %s %s" % (name, detail))

    doc = App.newDocument("WholeFaces")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    V = App.Vector
    corners = [V(0, 0, 0), V(100, 0, 0), V(100, 60, 0), V(0, 60, 0)]
    sketch.addGeometry([Part.LineSegment(corners[i], corners[(i + 1) % 4]) for i in range(4)])
    sketch.addGeometry([Part.Circle(V(15 + 20 * i, 30, 0), V(0, 0, 1), 4.0) for i in range(4)])
    sketch.addGeometry(Part.Circle(V(150, 30, 0), V(0, 0, 1), 10.0))  # a second area
    doc.recompute()

    def fresh():
        wires = [w for w in sketch.Shape.Wires if w.isClosed()]
        return list(Part.makeFace(wires, "Part::FaceMakerBullseye").Faces)

    first = extrude._whole_sketch_faces(sketch)
    again = extrude._whole_sketch_faces(sketch)
    check("two faces (the plate with 4 holes, the disc)", len(first) == 2, len(first))
    check("the same faces as made fresh", _summary(first) == _summary(fresh()))
    check("the same faces when asked again", _summary(again) == _summary(first))
    check("handed out as new shapes", not any(a.isSame(b) for a in again for b in first))
    first[0].Placement = App.Placement(V(0, 0, 50), App.Rotation(V(1, 0, 0), 30))
    third = extrude._whole_sketch_faces(sketch)
    check("moving a face handed out changes nothing kept", _summary(third) == _summary(fresh()))
    check("local_faces of the whole sketch", _summary(extrude.local_faces(sketch, "")) == _summary(fresh()))
    sketch.delGeometry(4)  # a hole moves
    sketch.addGeometry(Part.Circle(V(30, 45, 0), V(0, 0, 1), 4.0))
    doc.recompute()
    moved = extrude._whole_sketch_faces(sketch)
    check("a changed sketch gets new faces", _summary(moved) == _summary(fresh()))
    check("...that differ from the old ones", _summary(moved) != _summary(third))
    sketch.Placement = App.Placement(V(5, 6, 7), App.Rotation(V(0, 1, 0), 20))
    doc.recompute()
    check("a sketch moved in space gets faces where it is", _summary(extrude._whole_sketch_faces(sketch)) == _summary(fresh()))
    empty = doc.addObject("Sketcher::SketchObject", "Open")
    empty.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
    doc.recompute()
    check("a sketch with no closed wire has no faces", extrude._whole_sketch_faces(empty) == [])
    App.closeDocument(doc.Name)
    print("whole faces done %d" % count[0])
