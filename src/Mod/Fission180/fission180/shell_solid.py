# SPDX-License-Identifier: LGPL-2.1-or-later
"""A solid from a closed shell, its faces facing out (the SURFACE bug hunt, 2026-12-18).

Many tools sew faces into a closed shell and make a solid of it (Stitch, STEP import, a mesh
made solid, Insert, Draft's walls, Press Pull, sheet metal). Sewing makes the faces of a shell
face one way, but not always out: the faces of Patch steps stitched into a box came out facing
in. FreeCAD's Part.Solid of such a shell marks the shell inside the solid Reversed, so the
solid's Volume reads positive (+6000 for a 30 x 20 x 10 box) and the old guard
`if solid.Volume < 0: solid.reverse()` never fired; but OpenCASCADE's later work on it goes
wrong: a 2 mm fillet on an edge of that box came back invalid with a volume of -5496.58
instead of 5974.25 (measured, FreeCAD 1.1.4), and Fission 180's Fillet kept it.

The shell's own volume is signed (-6000 when its faces face in), so the shell is turned over
before the solid is made of it.

No FreeCAD import at module level (Part is imported where it is used).
"""


def solid_of(shell):
    """A solid of the closed `shell` with its faces facing out."""
    import Part

    try:
        if shell.Volume < 0:
            shell = shell.reversed()
    except Exception:
        pass
    solid = Part.Solid(shell)
    try:
        if solid.Volume < 0:  # (a guard; FreeCAD reports it positive)
            solid.reverse()
    except Exception:
        pass
    return solid
