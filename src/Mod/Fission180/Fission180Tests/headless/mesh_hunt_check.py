# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH workspace bugs found in the 2026-12-18 hunt, in real FreeCAD without a window; run in a
FreeCAD process of its own by Fission180Tests/unit/test_mesh_hunt_freecad.py. Prints "mesh hunt
start <case>", "mesh hunt ok|BAD <what>" and "mesh hunt done <n>".

1. Reduce > Tolerance on a big mesh: FreeCAD's decimation took the tolerance but stopped on its
   reduction factor alone: a 179,400-face sphere "within 0.05 mm" came back 2.1 mm off, a
   fifth of its volume gone (and within 0.01 mm the same). Now measured, fewer faces taken off.
2. Convert Mesh of a closed body that cuts itself (two crossing spheres in one body, as an STL of
   parts pushed into each other): an invalid solid; of an open body: an invalid solid instead
   of the plain "not watertight" refusal.
3. Shell of a body with an inside crease (two spheres joined): every wall refused ("its inside
   wall would cross itself", even 0.2 mm), where Fusion shells it."""

import math
import time

import Mesh

from fission180 import insert, mesh
from fission180.mesh_core import MeshError

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("mesh hunt %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _two_spheres():
    a = Mesh.createSphere(10, 40)
    b = Mesh.createSphere(10, 40)
    b.translate(8, 0.7, 0.3)
    return a, b


def _centre(points):
    """Distance of a facet's centre from the origin (the spheres' centre)."""
    x = sum(p[0] for p in points) / 3.0
    y = sum(p[1] for p in points) / 3.0
    z = sum(p[2] for p in points) / 3.0
    return math.sqrt(x * x + y * y + z * z)


def check_reduce():
    print("mesh hunt start reduce", flush=True)
    sphere = Mesh.createSphere(10, 300)  # 179,400 faces
    for tol in (0.05, 0.01):
        start = time.monotonic()
        r = mesh.reduce_mesh(sphere, tolerance=tol)
        took = time.monotonic() - start
        corners = max(abs(p.Length - 10.0) for p in r.Topology[0])
        centres = max(10.0 - _centre(f.Points) for f in r.Facets)
        _print(
            corners <= tol + 1e-6 and centres <= tol + 1e-6 and r.CountFacets < sphere.CountFacets,
            "Reduce within %.2f mm of a 179,400-face sphere: %d faces, corners %.4f, face "
            "centres %.4f mm off" % (tol, r.CountFacets, corners, centres),
        )
        _print(took < 120.0, "  in %.1f s (limit 120)" % took)


def check_convert():
    print("mesh hunt start convert", flush=True)
    a, b = _two_spheres()
    body = a.copy()
    body.addMesh(b)
    union = mesh.combine_meshes(a, [b], "Join")
    for method in ("Prismatic", "Faceted"):
        try:
            solid = insert.solid_from_mesh(body, method)
            ok = (
                solid.isValid()
                and len(solid.Solids) == 1
                and abs(solid.Volume - union.Volume) <= 0.005 * union.Volume
            )
            got = (solid.isValid(), len(solid.Solids), round(solid.Volume, 2))
        except Exception as exc:
            ok, got = False, str(exc)
        _print(ok, "Convert Mesh (%s) of a body that cuts itself: %r, want one valid solid of "
               "%.2f" % (method, got, union.Volume))
    holed = a.copy()
    holed.removeFacets([0, 1, 2])
    try:
        solid = insert.solid_from_mesh(holed, "Prismatic")
        _print(False, "Convert Mesh of an open body is refused (gave valid=%s)" % solid.isValid())
    except insert.InsertError as exc:
        _print("watertight" in str(exc) and "Repair" in str(exc),
               "Convert Mesh of an open body is refused in plain words: %s" % exc)


def check_shell():
    print("mesh hunt start shell", flush=True)
    a, b = _two_spheres()
    joined = mesh.combine_meshes(a, [b], "Join")
    area = joined.Area
    for t in (0.2, 1.0, 3.0):
        try:
            r = mesh.shell_mesh(joined, t)
            parts = r.getSeparateComponents()
            wall = abs(joined.Volume) - min(abs(p.Volume) for p in parts)
            ok = r.isSolid() and len(parts) == 2 and 0.8 * area * t * (1 - t / 10.0) ** 2 < wall < area * t
            got = (r.isSolid(), len(parts), round(wall, 1))
        except MeshError as exc:
            ok, got = False, str(exc)
        _print(ok, "Shell %.1f mm of two joined spheres (an inside crease): %r" % (t, got))


def main():
    check_reduce()
    check_convert()
    check_shell()
    print("mesh hunt done %d" % _count[0], flush=True)
