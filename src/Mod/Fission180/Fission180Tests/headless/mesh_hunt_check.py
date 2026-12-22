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
   wall would cross itself", even 0.2 mm), where Fusion shells it.
4. (second round) A body far from the origin: volumes read in single precision; Smooth shrank
   the body; Reduce's search when FreeCAD's decimation strays took 8 decimations."""

import math

import Mesh

from Fission180Tests.headless import work_clock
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
        start = work_clock.start()
        r = mesh.reduce_mesh(sphere, tolerance=tol)
        took = work_clock.since(start)
        corners = max(abs(p.Length - 10.0) for p in r.Topology[0])
        centres = max(10.0 - _centre(f.Points) for f in r.Facets)
        _print(
            corners <= tol + 1e-6 and centres <= tol + 1e-6 and r.CountFacets < sphere.CountFacets,
            "Reduce within %.2f mm of a 179,400-face sphere: %d faces, corners %.4f, face "
            "centres %.4f mm off" % (tol, r.CountFacets, corners, centres),
        )
        _print(took < 120.0, "  in %.1f s (limit 120)" % took)
        tries = getattr(mesh, "REDUCE_STATE", {}).get("tries", 99)
        _print(tries <= 6, "  in %d decimations (at most 6; a plain halving took 8)" % tries)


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


def check_far_from_origin():
    """A body 3 m from the origin: FreeCAD's Mesh.Volume (single precision about the origin)
    read 4,778 mm3 for a 4,165 mm3 sphere, so Convert Mesh's volume check refused its own
    right solid (and fell back to slow sewing)."""
    print("mesh hunt start far", flush=True)
    near = Mesh.createSphere(10, 40)
    far = near.copy()
    far.translate(1500, -2500, 800)
    want = mesh.volume(near) if hasattr(mesh, "volume") else near.Volume
    got = mesh.volume(far) if hasattr(mesh, "volume") else far.Volume
    _print(abs(got - want) <= 1e-6 * want, "the volume 3 m away: %.4f (near the origin %.4f)"
           % (got, want))
    try:
        solid = insert._solid_from_regions(far, False, 1e-4)
        _print(solid.isValid() and abs(solid.Volume - want) <= 1e-3 * want,
               "Convert Mesh's own faces 3 m away: %.2f mm3" % solid.Volume)
    except Exception as exc:
        _print(False, "Convert Mesh's own faces 3 m away (refused: %s)" % exc)


def check_smooth():
    """Smooth at 0.5 shrank a sphere by 13 % (FreeCAD's smoothing); a new Smooth keeps the
    volume. A Smooth step saved before keeps its old result (SmoothVersion 1)."""
    import os
    import tempfile

    import FreeCAD as App

    print("mesh hunt start smooth", flush=True)
    sphere = Mesh.createSphere(10, 40)
    want = abs(sphere.Volume)
    for amount in (0.5, 1.0):
        r = mesh.smooth_mesh(sphere, amount)
        _print(r.isSolid() and abs(r.Volume - want) <= 1e-3 * want,
               "Smooth %.1f keeps the volume: %.2f (was %.2f)" % (amount, r.Volume, want))
    doc = App.newDocument("SmoothHunt")
    try:
        body = doc.addObject("Mesh::Feature", "Ball")
        body.Mesh = sphere
        step = mesh.new_step(doc, "MeshSmooth", body)
        step.Smoothness = 0.5
        doc.recompute()
        _print(getattr(step, "SmoothVersion", None) == 2
               and abs(step.Mesh.Volume - want) <= 1e-3 * want,
               "a new Smooth step keeps the volume (%.2f)" % step.Mesh.Volume)
        step.SmoothVersion = 1  # as a step saved before it comes back
        step.touch()
        doc.recompute()
        old = step.Mesh.Volume
        _print(old < 0.9 * want, "a step saved before keeps its old result (%.2f)" % old)
        path = os.path.join(tempfile.mkdtemp(), "smooth.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        again = [o for o in doc.Objects if getattr(o, "SmoothVersion", None) is not None]
        if again:
            again[0].touch()
            doc.recompute()
        _print(bool(again) and again[0].SmoothVersion == 1 and abs(again[0].Mesh.Volume - old) < 1e-6,
               "saved and opened again: still the old result")
    finally:
        App.closeDocument(doc.Name)


def check_plane_cut_through_points():
    """Plane Cut where the plane runs exactly through a ring of the mesh's own points (a
    44,700-face ball cut at its equator): FreeCAD's trim leaves the cut's edge a little off the
    plane and the fill skipped it: the body stayed open, with no word."""
    print("mesh hunt start plane cut", flush=True)
    ball = Mesh.createSphere(20, 150)
    nets = []  # the Minimal net's message (logged quietly before 2026-12-18, a warning now)
    said = {name: getattr(mesh, name) for name in ("log", "warn")}

    def listening(real):
        def say(text, *args, **kwargs):
            if "filled the Minimal way" in str(text):
                nets.append(text)
            return real(text, *args, **kwargs)

        return say

    for name, real in said.items():
        setattr(mesh, name, listening(real))
    try:
        _cut_through_points(ball, nets)
    finally:
        for name, real in said.items():
            setattr(mesh, name, real)


def _cut_through_points(ball, nets):
    state = getattr(mesh, "CUT_STATE", {"minimal_fallbacks": 0})
    before = state["minimal_fallbacks"]
    for fill in ("Uniform", "Minimal"):
        for cut_type in ("Trim", "Split Body"):
            kept, other, _groups = mesh.plane_cut_mesh(ball, (0, 0, 0), (0, 0, 1), cut_type, fill)
            half = 0.5 * abs(ball.Volume)
            ok = kept.isSolid() and abs(abs(kept.Volume) - half) <= 0.01 * half
            if cut_type == "Split Body":
                ok = ok and other is not None and other.isSolid()
            _print(ok, "Plane Cut (%s) through a ring of points, %s fill: closed %s, %.1f mm3"
                   % (cut_type, fill, kept.isSolid(), abs(kept.Volume)))
    _print(state["minimal_fallbacks"] == before and not nets,
           "  the Uniform fill closed those cuts itself (no Minimal net needed: %d)" % len(nets))


def check_remesh():
    """Remesh moved a 20 mm ball's points up to 0.3 mm inside it and lost 2.7 % of its
    volume (FreeCAD's remesher and its smoothing); now the points are on the original
    surface and the volume kept. A Remesh step saved before keeps its old result."""
    import FreeCAD as App

    print("mesh hunt start remesh", flush=True)
    ball = Mesh.createSphere(20, 150)
    want = mesh.volume(ball) if hasattr(mesh, "volume") else abs(ball.Volume)
    for kind in ("Adaptive", "Uniform"):
        r = mesh.remesh_mesh(ball, kind)
        off = max(abs(p.Length - 20.0) for p in r.Topology[0])
        got = abs(r.Volume)
        _print(r.isSolid() and abs(got - want) <= 0.001 * want and off <= 0.05,
               "Remesh %s of a 20 mm ball: volume %.1f of %.1f, points within %.3f mm"
               % (kind, got, want, off))
    doc = App.newDocument("RemeshHunt")
    try:
        body = doc.addObject("Mesh::Feature", "Ball")
        body.Mesh = ball
        step = mesh.new_step(doc, "MeshRemesh", body)
        doc.recompute()
        _print(getattr(step, "RemeshVersion", None) == 2
               and abs(abs(step.Mesh.Volume) - want) <= 0.001 * want,
               "a new Remesh step keeps the volume (%.1f)" % abs(step.Mesh.Volume))
        step.RemeshVersion = 1
        step.touch()
        doc.recompute()
        _print(abs(step.Mesh.Volume) < 0.99 * want,
               "a Remesh step saved before keeps its old result (%.1f)" % abs(step.Mesh.Volume))
    finally:
        App.closeDocument(doc.Name)


def main():
    check_reduce()
    check_convert()
    check_shell()
    check_far_from_origin()
    check_smooth()
    check_plane_cut_through_points()
    check_remesh()
    print("mesh hunt done %d" % _count[0], flush=True)
