# SPDX-License-Identifier: LGPL-2.1-or-later
"""move.seam_circle (a vertex pick of Move / Set Pivot / Move Components: the round edge a
lone circle vertex stands for, None at a real corner) gives the same answer as the rule it
had before S08-06 (every edge of the shape and every face's edges listed per pick), on every
vertex of shapes with holes, fillets, seams, poles and apexes. In real FreeCAD without a
window.

Run by Fission180Tests/unit/test_seam_circle_freecad.py; prints "seam circle BAD ..." lines
for a difference and "seam circle done <vertices> <circles>". Where the old rule raised (a
sphere's pole: a degenerate edge has no curve), the new one must raise the same."""

import FreeCAD as App


def old_seam_circle(shape, vertex):
    """move.seam_circle as it was before S08-06."""
    found = None
    for edge in shape.Edges:
        if not any(v.isSame(vertex) for v in edge.Vertexes):
            continue
        if edge.isClosed():
            if found is None and hasattr(edge.Curve, "Center"):
                found = edge
            continue
        faces = [f for f in shape.Faces if any(e.isSame(edge) for e in f.Edges)]
        if not any(edge.isSeam(f) for f in faces):
            return None
    return found


def shapes():
    import Part

    V = App.Vector
    plate = Part.makeBox(120, 80, 6)
    for i in range(6):
        for j in range(4):
            plate = plate.cut(Part.makeCylinder(2.5, 6, V(10 + 20 * i, 10 + 20 * j, 0)))
    upright = [e for e in plate.Edges if abs(e.BoundBox.ZLength - 6) < 1e-6]
    yield "plate with 24 holes and filleted corners", plate.makeFillet(1.0, upright[:4])
    yield "box", Part.makeBox(10, 20, 30)
    box = Part.makeBox(20, 20, 20)
    yield "box with every edge filleted", box.makeFillet(2.0, box.Edges)
    yield "cylinder", Part.makeCylinder(5, 10)
    yield "cone with an apex", Part.makeCone(5, 0, 10)
    yield "sphere with poles", Part.makeSphere(7)
    yield "torus", Part.makeTorus(10, 2)
    tube = Part.makeCylinder(8, 20).cut(Part.makeCylinder(5, 20))
    yield "tube", tube
    yield "boss on a plate", Part.makeBox(40, 40, 5).fuse(Part.makeCylinder(6, 10, V(20, 20, 5)))
    yield "turned and moved cylinder", Part.makeCylinder(3, 12, V(5, -4, 2), V(1, 1, 0.3))
    ellipse = Part.Face(Part.Wire(Part.Ellipse(V(0, 0, 0), 9, 4).toShape())).extrude(V(0, 0, 6))
    yield "elliptic prism", ellipse
    yield "open shell (the cylinder's side)", Part.makeCylinder(4, 8).Faces[0]


def main():
    vertices = circles = 0
    for label, shape in shapes():
        from fission180 import move

        for index, vertex in enumerate(shape.Vertexes, start=1):
            vertices += 1
            # (a degenerate edge, at a sphere's pole, has no curve: both raise there, and
            # point_of takes that as no circle)
            answers = []
            for rule in (old_seam_circle, move.seam_circle):
                try:
                    answers.append(("found", rule(shape, vertex)))
                except Exception as exc:
                    answers.append(("raised", str(exc)))
            (old_kind, old), (new_kind, new) = answers
            if old_kind == "found" and new_kind == "found":
                same = (old is None) == (new is None) and (old is None or old.isSame(new))
            else:
                same = answers[0] == answers[1]
            if not same:
                print(
                    "seam circle BAD %s Vertex%d: before %s, now %s"
                    % (label, index, answers[0], answers[1])
                )
            if new_kind == "found" and new is not None:
                circles += 1
    print("seam circle done %d %d" % (vertices, circles))
