# SPDX-License-Identifier: LGPL-2.1-or-later
"""The smooth body of voxel_body_core as something to go on with (Shape Optimization, Generative Design): a solid with
the original's own faces where the two meet. Needs FreeCAD (Part). The plan:
docs/fission180/dev/briefs/next-common.md. Test: headless/voxel_body_check.py.

The free surface (the part that grew between the original's faces) becomes flat facets, evenly big, a few thousand at
most; it runs on past the original's faces, so what OpenCASCADE finds in common between it and the original has the
original's planes and cylinders as single faces, cut off where the material ends: a bolt hole is still one round face to
pin or to put a bearing load on, and Gmsh meshes it as such."""

import math

import FreeCAD as App
import Part

from . import mesh_distance_core, mesh_region_core
from . import voxel_body_core as core
from .voxel_core import VoxelError

FACES = 2500  # facets of the free surface, about


class Solid:
    """What came out: `shape` (Part.Shape, one solid), `points`, `triangles` (the smooth closed mesh, finer: what to
    print and to show) and `facts` (voxel_body_core.body's, and: valid, faces, solid_volume, solid_deviation (mm: how
    far the solid's surface is from the mesh, at the worst place), solid_pieces)."""

    def __init__(self, shape, points, triangles, facts):
        self.shape, self.points, self.triangles, self.facts = shape, points, triangles, facts


def solid(grid, density, shape, keep=(), volume=None, known=None, faces=FACES, smooth=core.SMOOTH, progress=None):
    """The material of `density` as a Solid. `shape`: the original (one solid); `keep`: Part shapes: faces of the
    original that stay, or solids that are part of the result whatever the density says. The rest as in
    voxel_body_core.body. Raises VoxelError with a sentence for the person, or Stopped."""
    volumes = [k for k in keep if k.Solids]
    # (a kept volume that sticks out of the original belongs to it from here on: walls they share become one)
    out_of_it = [k for k in volumes if k.cut(shape).Volume > 1e-6 * k.Volume]
    if out_of_it:
        shape = shape.fuse(out_of_it).removeSplitter()
    inside = mesh_of(shape, grid.step)
    kept = [mesh_of(k, grid.step) for k in keep]

    def tell(fraction, words):
        return progress(0.7 * fraction, words) if progress is not None else None

    work = core.Work(grid, density, inside, kept, smooth, known, None, tell)
    points, triangles, facts = work.run(volume)

    def say(fraction, words="Making the solid"):
        if progress is not None and progress(fraction, words) is False:
            raise core.Stopped()

    say(0.7)
    # (the first try is off by what the bigger, flat facets cut away: the second one makes up for it)
    out, off = None, 0.0
    if facts["pieces"] == 1 and abs(facts["volume"] / core._volume(*core._closed(*inside, "The part")) - 1.0) < 1e-9:
        out = shape.Solids[0] if len(shape.Solids) == 1 else shape  # (nothing is taken away)
    for turn in range(0 if out is not None else 2):
        made = _common(_facetted(*coarse(work, faces, off)), shape, volumes, facts["pieces"])
        say(0.8 + 0.05 * turn)
        if out is None or abs(made.Volume - facts["volume"]) < abs(out.Volume - facts["volume"]):
            out = made
        if abs(made.Volume - facts["volume"]) < 0.003 * facts["volume"]:
            break
        off = (facts["volume"] - made.Volume) / max(work.free_area, 1e-9)
    facts.update(
        valid=bool(out.isValid()), faces=len(out.Faces), solid_volume=out.Volume, solid_pieces=len(out.Solids),
        solid_deviation=_apart(out, points, triangles, grid.step))
    if not facts["valid"]:
        raise VoxelError("The body could not be made into a clean solid. Try smaller or bigger cubes.")
    say(1.0, "Done")
    return Solid(out, points, triangles, facts)


def mesh_of(shape, step):
    """(points, triangles) of a shape, near enough for cubes of `step`: round faces within a 200th of a cube."""
    fine = max(1e-3, min(0.005 * step, 1e-3 * max(shape.BoundBox.DiagonalLength, 1e-6)))
    points, triangles = shape.tessellate(fine)
    if not triangles:
        raise VoxelError("A shape has no faces.")
    return [tuple(p) for p in points], triangles


def coarse(work, faces, off=0.0):
    """The free surface with about `faces` even triangles (in mm), moved out by `off` mm."""
    import numpy as np

    p, t = work.free
    corners = p[t]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    middle = corners.mean(axis=1)
    inner = ((middle > 0) & (middle < np.array(work.grid.shape))).all(axis=1)  # (what the original will cut off is free)
    work.free_area = float(area[inner].sum()) * work.step**2
    # (a body that nearly fills its original has little of its surface in there: then the rest must not cost the time)
    enough = max(float(area[inner].sum()), float(area.sum()) / 3.0)
    edge = max(0.6, math.sqrt(enough / (0.433 * max(faces, 50))))
    whole = np.ones(len(t), dtype=bool)
    q, f = mesh_region_core.remesh_region(p, t, whole, edge=edge, uniform=True)[:2]
    if off:
        q = q + off / work.step * core.normals(q, f)
    original = work.around()
    q = core.clear_of(q, f, original, 0.2 * edge)
    return work.in_mm(core.clear_of_edges(q, f, original, 0.12 * edge)), f


def _facetted(p, f):
    """A closed mesh as a solid of flat triangles."""
    shape = Part.Shape()
    shape.makeShapeFromMesh(([App.Vector(*q) for q in p.tolist()], [tuple(t) for t in f.tolist()]), 1e-5, False)
    out = Part.makeSolid(shape if shape.ShapeType == "Shell" else Part.makeShell(shape.Faces))
    if out.Volume < 0:
        out.reverse()
    return out


def _common(free, shape, volumes, pieces):
    """What the free body and the original have in common, with the kept volumes, without crumbs."""
    out = free.common(shape)
    if volumes:
        out = out.fuse(volumes) if out.Solids else volumes[0].fuse(volumes[1:]) if volumes[1:] else volumes[0].copy()
        # (a hole that a kept volume and the original share is one round face again, not a piece from each)
        whole = out.removeSplitter()
        if whole.isValid() and abs(whole.Volume - out.Volume) < 1e-6 * abs(out.Volume):
            out = whole
    solids = sorted(out.Solids, key=lambda s: -s.Volume)[: max(1, pieces)]
    if not solids:
        raise VoxelError("Nothing is left of the body.")
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def _apart(shape, points, triangles, step):
    """The farthest the solid's surface (its corners and the middles of its triangles) is from the mesh, in mm."""
    import numpy as np

    p, t = shape.tessellate(0.01 * step)
    p, t = np.array([tuple(q) for q in p]), np.array(t)
    at = np.vstack([p, p[t].mean(axis=1)])
    near = mesh_distance_core.nearest(at, points[triangles], 3.0 * step)
    return float(np.linalg.norm(near - at, axis=1).max())
