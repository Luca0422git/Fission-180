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
SIZES = (1.0, 0.88, 1.13, 0.76, 0.66, 0.55, 0.45)  # of the facets, one after the other, until the solid is sound
FOLD = -0.94  # the cosine between two facets side by side: less than 20 degrees between them is a fold
NEEDLE = 0.02  # cubes: a shorter edge or a lower face is one
MOST = 2500  # faces of a form (form_wrap.MOST: more is no pleasure to edit)


class Solid:
    """What came out: `shape` (Part.Shape, one solid), `points`, `triangles` (the smooth closed mesh, finer: what to
    print and to show) and `facts` (voxel_body_core.body's, and: valid, faces, solid_volume, solid_deviation (mm: how
    far the solid's surface is from the mesh, at the worst place), solid_pieces)."""

    def __init__(self, shape, points, triangles, facts, work=None, original=None, volumes=()):
        self.shape, self.points, self.triangles, self.facts = shape, points, triangles, facts
        self.work, self.original, self.volumes = work, original, list(volumes)  # (what form() goes on from)


def solid(grid, density, shape, keep=(), volume=None, known=None, faces=FACES, smooth=core.SMOOTH, progress=None, rule=None):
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

    work = core.Work(grid, density, inside, kept, smooth, known, None, tell, rule)
    points, triangles, facts = work.run(volume)

    def say(fraction, words="Making the solid"):
        if progress is not None and progress(fraction, words) is False:
            raise core.Stopped()

    say(0.7)
    # Big flat facets round a narrow neck can fold through one another, and OpenCASCADE calls that valid: no program can mesh
    # it for a strength check. So facets and solid are looked at, and made anew with facets of another size where that is so.
    out, tries, needles = None, 0, ""
    if facts["pieces"] == 1 and abs(facts["volume"] / core._volume(*core._closed(*inside, "The part")) - 1.0) < 1e-9:
        out = shape.Solids[0] if len(shape.Solids) == 1 else shape  # (nothing is taken away)
    worst = ""
    for size in SIZES if out is None else ():
        tries += 1
        made, left = _one_solid(work, shape, volumes, facts, faces, size, lambda: say(0.7 + 0.28 * tries / (tries + 2.0)))
        if made is None:
            worst = left
        elif out is None or not left:
            out, needles = made, left
        # (tiny edges alone can be meshed, with a few poor elements: better than nothing where none of three sizes is without)
        if out is not None and (not needles or tries >= 3):
            break
    if out is None:
        raise VoxelError("The body could not be made into a clean solid (%s). Try cubes of another size." % worst)
    facts.update(
        valid=bool(out.isValid()), faces=len(out.Faces), solid_volume=out.Volume, solid_pieces=len(out.Solids),
        solid_deviation=_apart(out, points, triangles, grid.step), tries=max(tries, 1), needles=needles)
    say(1.0, "Done")
    return Solid(out, points, triangles, facts, work, shape, volumes)


def _one_solid(work, shape, volumes, facts, faces, size, tell):
    """(the solid with facets `size` times as long as usual, or None; what is wrong with it: "" or a few words)."""
    tell()
    p, t = coarse(work, faces, 0.0, size)
    best, last, off = None, "", 0.0
    for turn in range(6):
        if folded(p, t):
            return best[:2] if best else (None, "it goes through itself")
        tell()
        try:
            made = _common(_facetted(p, t), shape, volumes, facts["pieces"])
        except (VoxelError, Part.OCCError):
            return best[:2] if best else (None, "it could not be cut to the original")
        if turn == 0 and abs(made.Volume - facts["volume"]) > 0.003 * facts["volume"]:
            # (off by what the flat facets cut away: made up for once)
            off = (facts["volume"] - made.Volume) / max(work.free_area, 1e-9)
            p, t = coarse(work, faces, off, size)
            continue
        last, places = _looked_at(made, work.step)
        if last and not places:
            return best[:2] if best else (None, last)
        if best is None or len(places) < best[2]:
            best = made, last, len(places)
        if not places or len(places) > 60:
            break
        # only there: elsewhere it is good, and each new surface all over would have needles of its own
        p = core.nudged(p, t, places, 0.12 * work.edge * work.step, turn)
    return best[:2]


def folded(p, t):
    """Whether triangles of a closed mesh go through one another, or two with a side in common lie folded flat."""
    import numpy as np

    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
    a, b = t.reshape(-1), np.roll(t, -1, axis=1).reshape(-1)
    order = np.argsort(np.minimum(a, b) * len(p) + np.maximum(a, b), kind="stable").reshape(-1, 2) // 3
    return bool((np.einsum("ij,ij->i", n[order[:, 0]], n[order[:, 1]]) < FOLD).any()) or core.crosses(p, t)


def flaw(shape, step):
    """What keeps a solid from being meshed well for a strength check, in a few words, or "". OpenCASCADE's isValid() does not
    see a body that goes through itself; here its own triangles are held against one another, fine ones and rough ones."""
    return _looked_at(shape, step)[0]


def _looked_at(shape, step):
    """(flaw's words, [the places of tiny edges and slivers]): no places with words: the body is broken."""
    if not shape.isValid() or not shape.Solids:
        return "not valid", []
    for solid in shape.Solids:
        for near in (0.01, 0.1):
            p, t = solid.tessellate(near * step)
            p, t = core._whole([tuple(q) for q in p], t)
            if not core.mesh_boolean_core.is_closed(t):
                return "a gap", []
            if core.crosses(p, t):
                return "it goes through itself", []
    places = [tuple(e.CenterOfMass) for e in shape.Edges if e.Length < NEEDLE * step]
    words = "a tiny edge" if places else ""
    for face in shape.Faces:
        if 2.0 * face.Area / max(e.Length for e in face.Edges) < NEEDLE * step:
            places.append(tuple(face.CenterOfMass))
            words = words or "a sliver of a face"
    return words, places


def mesh_of(shape, step):
    """(points, triangles) of a shape, near enough for cubes of `step`: round faces within a 200th of a cube."""
    fine = max(1e-3, min(0.005 * step, 1e-3 * max(shape.BoundBox.DiagonalLength, 1e-6)))
    points, triangles = shape.tessellate(fine)
    if not triangles:
        raise VoxelError("A shape has no faces.")
    return [tuple(p) for p in points], triangles


def coarse(work, faces, off=0.0, size=1.0):
    """The free surface with about `faces` even triangles (in mm), or with sides `size` times as long, moved out by `off` mm."""
    import numpy as np

    p, t = work.free
    corners = p[t]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    middle = corners.mean(axis=1)
    inner = ((middle > 0) & (middle < np.array(work.grid.shape))).all(axis=1)  # (what the original will cut off is free)
    work.free_area = float(area[inner].sum()) * work.step**2
    # (a body that nearly fills its original has little of its surface in there: then the rest must not cost the time)
    enough = max(float(area[inner].sum()), float(area.sum()) / 3.0)
    edge = size * max(0.6, math.sqrt(enough / (0.433 * max(faces, 50))))
    whole = np.ones(len(t), dtype=bool)
    q, f = mesh_region_core.remesh_region(p, t, whole, edge=edge, uniform=True)[:2]
    if off:
        q = q + off / work.step * core.normals(q, f)
    original = work.around()
    work.edge = edge
    many = len(work.inside[1])
    q = core.flush(core.flush(q, f, original[many:], -1), f, original[:many], 1)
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
    free, shape = _nameless(free), _nameless(shape)
    volumes = [_nameless(v) for v in volumes]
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


def _nameless(shape):
    """A copy without FreeCAD's names of faces and edges: thousands of facets make it warn of each name twice."""
    out = shape.copy()
    out.ElementMap = {}
    out.Tag = 0
    return out


def _apart(shape, points, triangles, step):
    """The farthest the solid's surface (its corners and the middles of its triangles) is from the mesh, in mm."""
    import numpy as np

    p, t = shape.tessellate(0.01 * step)
    p, t = np.array([tuple(q) for q in p]), np.array(t)
    at = np.vstack([p, p[t].mean(axis=1)])
    near = mesh_distance_core.nearest(at, points[triangles], 3.0 * step)
    return float(np.linalg.norm(near - at, axis=1).max())


# ------------------------------------------------------------------ as a form
class Form:
    """What came out: `cage` (form_cage.Cage: what the FORM workspace edits), `clay` (what Finish Form makes of it: it
    goes on past the original's faces), `shape` (the part: the clay cut to the original, with the kept volumes: cut())
    and `facts`: cage_faces, faces, volume, valid, pieces, average and largest (mm from the part to the smooth mesh)."""

    def __init__(self, cage, clay, shape, facts, original=None, volumes=()):
        self.cage, self.clay, self.shape, self.facts = cage, clay, shape, facts
        self.original, self.volumes = original, list(volumes)  # (what voxel_form's second step cuts it with)


def form(made, faces=800, progress=None):
    """What solid() made, as a Form of about `faces` faces (more where that is needed for its holes or its shape).
    Raises VoxelError where no sound form of at most MOST faces comes out: the solid is there all the same."""
    import numpy as np

    from . import form_brep, form_cage, form_check

    def say(fraction, words="Laying the form on"):
        if progress is not None and progress(fraction, words) is False:
            raise core.Stopped()

    points, triangles = made.work.in_mm(made.work.free[0]), made.work.free[1]
    want, step, tried = made.facts["volume"], made.work.step, set()
    for turn, many in enumerate((faces, 1.6 * faces, 2.5 * faces)):
        say(0.3 * turn)
        cage = start_cage(points, triangles, min(many, MOST))
        if cage is None or len(cage.faces) in tried or len(cage.faces) > 1.3 * MOST:
            continue
        tried.add(len(cage.faces))
        try:
            cage, _far = laid_on(cage, points, triangles, tick=lambda t=turn: say(0.3 * t + 0.1))
            if form_check.note(cage):
                continue  # (it crosses itself: finer faces may not)
            clay = form_brep.shape(cage)
            if not (clay.isValid() and clay.Solids):
                continue
            say(0.3 * turn + 0.2, "Cutting the form to the part")
            shape = cut(clay, made.original, made.volumes, made.facts["pieces"])
        except (form_cage.FormError, Part.OCCError, VoxelError):
            continue
        if not shape.isValid() or len(shape.Solids) != made.facts["pieces"] or abs(shape.Volume / want - 1.0) > 0.02:
            continue
        p, t = shape.tessellate(0.02 * step)
        p, t = np.array([tuple(q) for q in p]), np.array(t)
        off = np.linalg.norm(mesh_distance_core.nearest(p, made.points[made.triangles], 5.0 * step) - p, axis=1)
        say(1.0, "Done")
        return Form(cage, clay, shape, {
            "cage_faces": len(cage.faces), "faces": len(shape.Faces), "volume": shape.Volume, "valid": True,
            "pieces": len(shape.Solids), "average": float(off.mean()), "largest": float(off.max())}, made.original, made.volumes)
    raise VoxelError("This body could not be made into a form that can be edited: it has thin or crowded places. "
                     "Take the solid, or a body with a larger smallest thickness.")


def cut(clay, original, volumes=(), pieces=1):
    """The part from the finished (and perhaps edited) form: cut to the original's own faces, with the kept volumes."""
    return _common(clay, original, list(volumes), pieces)


def start_cage(points, triangles, faces):
    """A cage of about `faces` four-cornered faces round a closed mesh, with as many pieces and holes as the mesh, or
    None. (Cubes at least half full; how big and where they lie is tried out: a rib thinner than a cube is easily lost,
    and with it a hole.)"""
    import numpy as np

    from . import form_wrap, voxelize_core

    p, t = np.asarray(points, dtype=float), np.asarray(triangles)
    want = _holes(len(np.unique(t)), 3 * len(t) // 2, len(t)), len(np.unique(core.shells(p, t)[0]))
    area = 0.5 * np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1).sum()
    low = p.min(axis=0)
    first = math.sqrt(1.4 * area / faces)  # (the outside of cubes has about 1.4 times the area)
    for size in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5):
        edge = first * size
        for shift in ((0, 0, 0), (0.5, 0.5, 0.5), (0.5, 0, 0), (0, 0.5, 0), (0, 0, 0.5)):
            origin = low - edge * (1.0 + np.array(shift))
            counts = np.ceil((p.max(axis=0) - origin) / edge).astype(int) + 1
            if counts.prod() > 4_000_000:
                return None
            share = voxelize_core.fill(core.Grid(origin, edge, counts), p, t)
            for least in (0.5, 0.35):
                full = form_wrap._joined_well(share >= least)
                if not full.any():
                    continue
                cage = form_wrap._outside_of(full, origin, edge)
                if (_holes(len(cage.points), len(cage.edges()), len(cage.faces)), _pieces(cage)) == want:
                    return cage
    return None


def _holes(corners, edges, faces):
    return corners - edges + faces  # (Euler: 2 for each piece, less 2 for each hole through it)


def _pieces(cage):
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    pairs = np.array(list(cage.edges()))
    many = len(cage.points)
    return connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), (many, many)), False)[0]


def laid_on(cage, points, triangles, rounds=10, tick=None):
    """(the cage pulled onto the mesh, form_wrap.Distance). Each point keeps to the side of a rib it is on: it only goes
    to places that look the same way."""
    from . import form_wrap

    scan = form_wrap.Scan(points, triangles)
    net = form_wrap._Net(cage)
    at, tick = cage.points, tick or (lambda: None)
    for turn in range(rounds):
        tick()
        # (evenly first: the steps of the cubes go, then nearer and nearer)
        at = at - 0.6 * net.uneven(at)
        fine = net.surface(at)
        spots, looks = fine[: net.count], net.normals(fine)[: net.count]
        mine = form_wrap.nearest_of(scan.spots, spots, looks, scan.ways)
        goal = scan.nearest(spots)
        ok = mine >= 0
        goal[ok] = scan.spots[mine[ok]]
        for _ in range(3):
            at = at + 0.8 * (goal - net.surface(at)[: net.count])
    at = form_wrap._fit(net, scan, at, form_wrap.FITS, tick)
    cage = cage.copy(at)
    return cage, form_wrap.Distance(cage, scan)
