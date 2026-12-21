# SPDX-License-Identifier: LGPL-2.1-or-later
"""A mesh body changed without a face more or less is seen as changed: Smooth moves its
points, Reverse Normal turns its faces (real FreeCAD, no window; run by
Fission180Tests/unit/test_mesh_stamp_freecad.py). Prints "mesh stamp BAD <what>" for every
failed check and "mesh stamp done <n>" at the end.

  the browser's ghost of a hidden mesh body was kept by its number of faces: after Smooth the
  old shape showed; a surface analysis (its colours follow the faces' directions) and the
  kept state of Direct Edit by numbers and area: after Reverse Normal they stayed.
"""

import FreeCAD as App
import Mesh

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nmesh stamp %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def main():
    from fission180 import hover_ghost, mesh, surface_analysis

    doc = App.newDocument("MeshStamp")
    try:
        obj = doc.addObject("Mesh::Feature", "Blob")
        ball = Mesh.createSphere(10.0, 20)
        smooth = ball.copy()
        smooth.smooth(Method="Taubin", Iteration=5)
        turned = ball.copy()
        turned.flipNormals()
        _print(
            ball.CountFacets == smooth.CountFacets == turned.CountFacets,
            "the three have the same number of faces",
        )
        for what, ask in (
            ("the browser's ghost", lambda: hover_ghost._placed(obj, copied=False)[1]),
            ("a surface analysis", lambda: surface_analysis.stamp(obj)),
            ("Direct Edit's kept state", lambda: mesh._stamp(obj.Mesh, [])),
        ):
            obj.Mesh = ball
            before = ask()
            _print(ask() == before, "%s: the same mesh is the same" % what)
            changes = [("Smooth", smooth), ("Reverse Normal", turned)]
            if "ghost" in what:
                changes.pop()  # (a ghost has one colour whichever way the faces point)
            for change, other in changes:
                obj.Mesh = other
                _print(ask() != before, "%s sees %s" % (what, change), before)
    finally:
        App.closeDocument(doc.Name)
    print("\nmesh stamp done %d" % _count[0], flush=True)
