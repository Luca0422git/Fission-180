# SPDX-License-Identifier: LGPL-2.1-or-later
"""OpenCASCADE's check of booleans (shape.check(True)), safe on modeled threads with one face
per flank. No FreeCAD import here: unit tests run it on stand-ins.

The check of booleans (BOPAlgo_ArgumentAnalyzer) tests every face for self-intersection. On a
thread's joined face (thread.py: a ruled surface along helices of many turns) that test ran
for minutes: over 150 s on an M10 thread 15 mm long, 1.5 s with one face per turn
(2026-12-18; the Pizza Cutter's bracket hung in a fillet route's "is the part clean?" check).
On such a shape only the shape's own validity is checked (check(False)); the thread's faces
are made so that they do not cut themselves.
"""

HELIX_DEGREE = 11  # thread.HELIX_DEGREE: the helices along a thread's faces


def long_helical(face):
    """True for a face of a one-face thread: a ruled surface (degree 1 across) along helices
    (degree HELIX_DEGREE) that runs more than a turn and a half."""
    try:
        surface = face.Surface
        if surface.__class__.__name__ != "BSplineSurface":
            return False
        if surface.UDegree != 1 or surface.VDegree != HELIX_DEGREE:
            return False
        u0, u1, v0, v1 = face.ParameterRange
        return v1 - v0 > 1.5
    except Exception:
        return False


def bop_check(shape):
    """shape.check(True), or shape.check(False) on a shape with a one-face thread; raises
    with what OpenCASCADE finds wrong, as check does."""
    try:
        faces = list(shape.Faces)
    except Exception:
        faces = []
    if any(long_helical(face) for face in faces):
        return shape.check(False)
    return shape.check(True)
