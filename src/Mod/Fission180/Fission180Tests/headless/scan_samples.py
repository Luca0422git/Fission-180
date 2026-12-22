# SPDX-License-Identifier: LGPL-2.1-or-later
"""A scan as scanners give them, for the checks: a bracket with 2 mm holes and small rounded
edges, 0.05 mm of noise on triangles of half a millimetre, a patch the scanner did not
see, and standing askew in space. (Made here: the true part is known to the last digit.)"""


def scan_bracket(rounded=True):
    """The true part: a base 40 x 26 x 5 with a wall 5 thick and 22 high at x 0, a fillet of 4
    between them, corners of 6, the base's top edges rounded by 1, two holes of 2 mm through
    the base and one of 7 mm through the wall."""
    import FreeCAD as App
    import Part

    V = App.Vector
    s = Part.makeBox(40, 26, 5).fuse(Part.makeBox(5, 26, 22)).removeSplitter()
    s = s.makeFillet(
        4, [e for e in s.Edges if abs(e.CenterOfMass.x - 5) < 0.01 and abs(e.CenterOfMass.z - 5) < 0.01]
    )
    s = s.makeFillet(
        6,
        [
            e
            for e in s.Edges
            if abs(e.CenterOfMass.x - 40) < 0.01 and abs(e.tangentAt(e.FirstParameter).z) > 0.9
        ],
    )
    if rounded:
        s = s.makeFillet(
            1, [e for e in s.Edges if abs(e.CenterOfMass.z - 5) < 0.01 and e.CenterOfMass.x > 10]
        )
    for y in (7, 19):
        s = s.cut(Part.makeCylinder(1, 20, V(28, y, -5)))
    return s.cut(Part.makeCylinder(3.5, 20, V(-5, 13, 14), V(1, 0, 0)))


PLACE = ((70.0, -25.0, 40.0), (20.0, 35.0, -15.0))  # where the scan stands: base, yaw/pitch/roll


def scan_of(shape, noise=0.05, length=0.5, patch=None, place=None, seed=5):
    """The shape as a scan: a Mesh. patch: (centre, radius) of the triangles left out."""
    import FreeCAD as App
    import MeshPart
    import numpy as np

    from fission180 import mesh as mesh_steps

    points, facets = mesh_steps.topology(MeshPart.meshFromShape(Shape=shape, MaxLength=length))
    P, F = np.asarray(points, float), np.asarray(facets, int)
    P = P + np.random.default_rng(seed).normal(0.0, noise, P.shape)
    if patch is not None:
        gone = np.linalg.norm(P[F].mean(axis=1) - np.array(patch[0], float), axis=1) < patch[1]
        F = F[~gone]
    if place is not None:
        m = App.Placement(App.Vector(*place[0]), App.Rotation(*place[1])).toMatrix()
        turn = np.array([[getattr(m, "A%d%d" % (i, j)) for j in (1, 2, 3)] for i in (1, 2, 3)])
        P = P @ turn.T + np.array(place[0])
    used, back = np.unique(F, return_inverse=True)
    return mesh_steps.from_topology(P[used], back.reshape(-1, 3))


def bracket_scan(patch=True, place=True, noise=0.05):
    return scan_of(
        scan_bracket(), noise=noise, patch=((17.0, 13.0, 5.0), 2.5) if patch else None, place=PLACE if place else None
    )
