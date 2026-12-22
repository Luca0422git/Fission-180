# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH > Combine on big bodies, in real FreeCAD without a window; run in a FreeCAD process
of its own by Fission180Tests/unit/test_mesh_big_combine_freecad.py. Prints "mesh big start
<case>" before each case, "mesh big ok|BAD <what>" for each check, "mesh big time <case>
<seconds>" and "mesh big done <n>" at the end.

The known issue it closes (docs/fission180/known-issues.md, before 2026-12-18): Combine
refused big bodies (more than 5,000 faces in all) that share a flat face, and FreeCAD's mesh
booleans gave a body with holes on two crossing spheres of 10,000 faces each, so Combine
refused those too. Fusion combines both. Now the exact co-refinement
(fission180/mesh_boolean_core.py) does.

Volumes: spheres of radius R whose centres are D apart meet in a lens of volume
pi (4R + D) (2R - D)^2 / 12; the meshes are polyhedra inside the spheres (0.2 % less at
10,000 faces), so they are compared within 0.5 %. Boxes are exact. Times are read from a
clock (time.monotonic) and only have to stay under generous limits (TIME_LIMIT_S); they are
printed so a slow-down shows."""

import math
import time

import FreeCAD as App
import Mesh
import Part

from Fission180Tests.headless import work_clock
from fission180 import mesh
from fission180 import mesh_boolean_core
from fission180.mesh_core import MeshError

R = 10.0
OFFSET = (8.0, 0.7, 0.3)  # the tool sphere's centre: crossing, off the axis
D = math.sqrt(sum(c * c for c in OFFSET))  # 8.036
SPHERE = 4.0 / 3.0 * math.pi * R**3
LENS = math.pi * (4 * R + D) * (2 * R - D) ** 2 / 12.0
TIME_LIMIT_S = 60.0  # per Combine (about 1 s here); the old refusals came at once
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("mesh big %s %s" % ("ok" if ok else "BAD", what), flush=True)


def spheres():
    a = Mesh.createSphere(R, 72)  # 10,224 faces
    b = Mesh.createSphere(R, 72)
    b.translate(*OFFSET)
    return a, b


def boxes():
    """Two 20 mm boxes side by side, sharing the face x = 20, about 4,800 faces each."""
    a = mesh.tessellate_shape(Part.makeBox(20, 20, 20), 0.08, 12.0, max_edge=1.0)[0]
    b = mesh.tessellate_shape(
        Part.makeBox(20, 20, 20, App.Vector(20, 0, 0)), 0.08, 12.0, max_edge=1.0
    )[0]
    return a, b


def _watertight(result):
    """(closed, no edge of more than two faces, one body, no faces crossing)"""
    return (
        result.CountFacets > 0
        and result.isSolid()
        and not result.hasNonManifolds()
        and result.countComponents() == 1
    )


def _combine(name, target, tool, operation):
    print("mesh big start %s %s" % (name, operation), flush=True)
    start = work_clock.start()
    try:
        result = mesh.combine_meshes(target, [tool], operation)
    except MeshError as exc:
        result = exc
    took = work_clock.since(start)
    print("mesh big time %s %s %.2f" % (name, operation, took), flush=True)
    _print(took < TIME_LIMIT_S, "%s %s within %.0f s (%.2f s)" % (name, operation, TIME_LIMIT_S, took))
    return result


def check_spheres():
    a, b = spheres()
    _print(
        a.CountFacets >= 10000 and b.CountFacets >= 10000,
        "the spheres have 10,000 faces each (%d, %d)" % (a.CountFacets, b.CountFacets),
    )
    for operation, want in (
        ("Join", 2 * SPHERE - LENS),
        ("Cut", SPHERE - LENS),
        ("Intersect", LENS),
    ):
        r = _combine("spheres", a, b, operation)
        if isinstance(r, Exception):
            _print(False, "spheres %s gives a body (refused: %s)" % (operation, r))
            continue
        _print(_watertight(r), "spheres %s is one watertight body" % operation)
        _print(
            not r.hasSelfIntersections(),
            "spheres %s has no faces crossing each other" % operation,
        )
        err = abs(r.Volume - want) / want
        _print(
            err <= 0.005,
            "spheres %s volume %.2f within 0.5 %% of %.2f (%.3f %%)"
            % (operation, r.Volume, want, 100 * err),
        )
        # the surface away from the cut keeps its points exactly
        far = [p for p in r.Topology[0] if p.x < -5.0]
        mine = {(p.x, p.y, p.z) for p in a.Topology[0]}
        if operation != "Intersect":
            _print(
                far and all((p.x, p.y, p.z) in mine for p in far),
                "spheres %s keeps the target's points away from the cut (%d)"
                % (operation, len(far)),
            )


def check_boxes():
    a, b = boxes()
    count = a.CountFacets + b.CountFacets
    _print(count > 5000, "the boxes have more than 5,000 faces in all (%d)" % count)
    r = _combine("boxes", a, b, "Join")
    if isinstance(r, Exception):
        _print(False, "boxes Join gives a body (refused: %s)" % r)
    else:
        _print(_watertight(r), "boxes Join is one watertight body")
        _print(abs(r.Volume - 16000.0) < 1e-3, "boxes Join volume %.4f is 16000" % r.Volume)
        inner = [p for p in r.Topology[0] if 0.01 < p.x - 0.0 and abs(p.x - 20.0) < 1e-6
                 and 0.01 < p.y < 19.99 and 0.01 < p.z < 19.99]
        _print(not inner, "boxes Join has no wall left inside (%d points on it)" % len(inner))
    r = _combine("boxes", a, b, "Cut")
    if isinstance(r, Exception):
        _print(False, "boxes Cut gives a body (refused: %s)" % r)
    else:
        _print(r.isSolid() and abs(r.Volume - 8000.0) < 1e-3, "boxes Cut leaves the box whole")
    r = _combine("boxes", a, b, "Intersect")
    _print(
        isinstance(r, MeshError) and "nothing" in str(r),
        "boxes Intersect says nothing is left (%s)" % r,
    )


def check_progress_and_cancel():
    a, b = spheres()
    seen = []
    mesh.PROGRESS = lambda: seen.append  # (one function a Combine)
    try:
        mesh.combine_meshes(a, [b], "Join")
    finally:
        mesh.PROGRESS = None
    _print(
        len(seen) >= 3 and seen == sorted(seen) and seen[-1] >= 0.9,
        "a big Combine says how far it is (%d steps, last %.2f)" % (len(seen), seen[-1] if seen else -1),
    )

    calls = []

    def cancel(fraction):
        calls.append(fraction)
        if len(calls) >= 2:
            raise mesh_boolean_core.Cancelled()

    mesh.PROGRESS = lambda: cancel
    start = time.monotonic()
    try:
        mesh.combine_meshes(a, [b], "Cut")
        _print(False, "Cancel stops a big Combine (it finished)")
    except MeshError as exc:
        _print(
            str(exc) == mesh.CANCELLED_WORDS and len(calls) == 2,
            "Cancel stops a big Combine at once, no other way tried (%s, %d calls, %.2f s)"
            % (exc, len(calls), time.monotonic() - start),
        )
    finally:
        mesh.PROGRESS = None


def check_self_crossing():
    """One body made of two crossing spheres (as an STL of two overlapping parts often is):
    joined with a small box far away it is the spheres' union (the old exact way kept both
    spheres whole: the overlap counted twice, inner walls left)."""
    a, b = spheres()
    body = a.copy()
    body.addMesh(b)
    far = Mesh.createBox(1, 1, 1)
    far.translate(100, 0, 0)
    print("mesh big start a body that cuts itself", flush=True)
    r = mesh._corefined(body, far, "Join")
    _print(r is not None, "a body that cuts itself is combined the exact way")
    if r is None:
        return
    want = 2 * SPHERE - LENS + 1.0
    err = abs(_volume(r) - want) / want
    _print(err <= 0.005, "its Join volume %.2f within 0.5 %% of %.2f" % (_volume(r), want))
    _print(
        r.isSolid() and not r.hasNonManifolds() and r.countComponents() == 2,
        "its Join is closed, two bodies (the spheres as one, the box)",
    )
    _print(not r.hasSelfIntersections(), "no faces crossing each other any more")


def check_flat_facet():
    """A cube with a facet of no area (its corners in a line) on the face the bar goes
    through: the old exact way stepped aside for it."""
    import FreeCAD as App

    cube = Mesh.createBox(10, 10, 10)  # centred on the origin
    cube.translate(5, 5, 5)
    points = [App.Vector(p) for p in cube.Topology[0]]
    facets = [tuple(f) for f in cube.Topology[1]]
    k = min(range(len(facets)), key=lambda i: (sum(
        (points[c] for c in facets[i]), App.Vector()) * (1.0 / 3) - App.Vector(10, 5, 5)).Length)
    target = App.Vector(10, 5, 5)
    a, b, c = facets[k]
    # the edge of that facet nearest the middle of the face: the diagonal the bar crosses
    u, v, w = min(((a, b, c), (b, c, a), (c, a, b)),
                  key=lambda e: ((points[e[0]] + points[e[1]]) * 0.5 - target).Length)
    points.append((points[u] + points[v]) * 0.5)
    m = len(points) - 1
    facets[k:k + 1] = [(u, m, w), (m, v, w), (u, v, m)]
    flat = Mesh.Mesh((points, facets))
    _print(flat.CountFacets == 14 and flat.isSolid(), "the cube keeps its flat facet (%d)" % flat.CountFacets)
    bar = Mesh.createBox(10, 6, 6)
    bar.translate(10, 5, 5)  # 5..15, 2..8, 2..8
    print("mesh big start a facet of no area", flush=True)
    for operation, want in (("Join", 1180.0), ("Cut", 820.0), ("Intersect", 180.0)):
        r = mesh._corefined(flat, bar, operation)
        _print(
            r is not None and r.isSolid() and abs(r.Volume - want) < 1e-3,
            "a facet of no area: %s %s (want %.0f)" % (operation, r and round(r.Volume, 4), want),
        )


def _volume(m):
    m = m.copy()
    centre = m.BoundBox.Center
    m.translate(-centre.x, -centre.y, -centre.z)
    return m.Volume


def main():
    check_spheres()
    check_boxes()
    check_progress_and_cancel()
    check_self_crossing()
    check_flat_facet()
    print("mesh big done %d" % _count[0], flush=True)
