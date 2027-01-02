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

from . import merge_faces, mesh_distance_core, mesh_region_core
from . import voxel_body_core as core
from .ai import geometry_facts
from .voxel_core import VoxelError
from .i18n import tjoin, tr

FACES = 2500  # facets of the free surface, about
SIZES = (1.0, 0.88, 1.13, 0.76, 0.66, 0.55, 0.45)  # of the facets, one after the other, until the solid is sound
FOLD = -0.94  # the cosine between two facets side by side: less than 20 degrees between them is a fold
SHUT = -0.85  # and from here on the facets are made half as big there
INTO = 0.5  # cubes: how far the free surface goes into a kept body whose face it runs along
NEEDLE = 0.02  # cubes: a shorter edge or a lower face is one
NARROW = 0.05  # cubes: and up to here it is mended where that can be done
TURNS = 8  # tries to mend it
# for the person, when no try was without (the strength check looks after itself: it meshes again where such a place decides)
NARROW_PLACE = tr("The skin has a very narrow place. It prints and cuts as usual, but Fillet or Press Pull may not work there.")
FLAT = 0.001  # a tetrahedron as flat as this gives a false peak of stress: the solid is made another way
MESHED = (3.86, 2.57)  # cubes: the size of the elements in the trial meshes
CUTS = 3  # cages that got as far as the cut, before the form is refused
EASE = 2  # times at most that a surface is rounded off where its facets fold, before a body is refused
LONG = 120.0  # seconds: no other cage is begun after that
SPENT = 45000  # facets in all these tries together: about two minutes; then the best so far (_sizes), or a refusal
MOST = 2500  # faces of a form (form_wrap.MOST: more is no pleasure to edit)


# what is wrong with a solid (_looked_at's words, which the log has too) -> what the person is told
_NOT_CLEAN = {
    "it goes through itself": tr("The body could not be made into a clean solid (it goes through itself). Try cubes of another size."),
    "it could not be cut to the original": tr(
        "The body could not be made into a clean solid (it could not be cut to the original). Try cubes of another size."),
    "a thin rib would be cut": tr("The body could not be made into a clean solid (a thin rib would be cut). Try cubes of another size."),
    "an opening would be closed": tr(
        "The body could not be made into a clean solid (an opening would be closed). Try cubes of another size."),
    "not valid": tr("The body could not be made into a clean solid (not valid). Try cubes of another size."),
    "a gap": tr("The body could not be made into a clean solid (a gap). Try cubes of another size."),
}
# the same for a form (form_flaw's words)
NO_FORM = {
    "its surface is not sound": tr("This body could not be made into a form that can be edited: its surface is not sound."),
    "its surface has a gap": tr("This body could not be made into a form that can be edited: its surface has a gap."),
    "its surface goes through itself": tr(
        "This body could not be made into a form that can be edited: its surface goes through itself."),
    "a strength check could not be run on it": tr(
        "This body could not be made into a form that can be edited: a strength check could not be run on it."),
}


def _not_clean(words):
    return _NOT_CLEAN.get(words) or tr("The body could not be made into a clean solid ({reason}). Try cubes of another size.", reason=words)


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
        shape = merge_faces.refined(shape.fuse(out_of_it), what="shape to keep")  # no-tr
    inside = mesh_of(shape, grid.step)
    kept = [mesh_of(k, grid.step) for k in keep]

    def tell(fraction, words):
        return progress(0.7 * fraction, words) if progress is not None else None

    work = core.Work(grid, density, inside, kept, smooth, known, None, tell, rule)
    points, triangles, facts = work.run(volume)

    def say(fraction, words=tr("Making the solid")):
        if progress is not None and progress(fraction, words) is False:
            raise core.Stopped()

    say(0.7)
    if facts["pieces"] == 1 and abs(facts["volume"] / core._volume(*core._closed(*inside, "part")) - 1.0) < 1e-9:
        out = shape.Solids[0] if len(shape.Solids) == 1 else shape  # (nothing is taken away)
        best = Try(out, "", None, 1)
    else:
        best = _sizes(work, shape, volumes, facts, faces, say, 0.7)
    if not best.good:
        surfaces = [(facts, work)]
        if work.grew:
            # another surface altogether, with other small places: the better of the two is taken. (Where the body only had to
            # shrink the opening rule changes nothing: it would be the same one again)
            other = work.anew()
            other.tell = lambda fraction, words: say(0.85, words)
            try:
                q, u, more = other.run(volume)
                surfaces.append((more, other))
                second = _sizes(other, shape, volumes, more, faces, say, 0.88)
                second.tries += best.tries
                if second.rank < best.rank and abs(more["volume"] - work.asked) <= max(
                        abs(facts["volume"] - work.asked), 0.01 * work.asked):
                    best, work, points, triangles, facts = second, other, q, u, more
            except VoxelError:
                pass  # (the first one's words count)
        if best.shape is None:
            found = _without_folds(surfaces, volume, shape, volumes, faces, say)
            if found is not None:
                best, work, points, triangles, facts = found
    if best.shape is None:
        raise VoxelError(_not_clean(best.words))
    out = best.shape
    facts.update(
        valid=bool(out.isValid()), faces=len(out.Faces), solid_volume=out.Volume, solid_pieces=len(out.Solids),
        solid_deviation=_apart(out, points, triangles, grid.step), tries=best.tries, needles=best.words, quality=best.quality)
    if best.words or best.flat:
        facts["notes"].append(NARROW_PLACE)
    say(1.0, tr("Done"))
    return Solid(out, points, triangles, facts, work, shape, volumes)


def _without_folds(surfaces, volume, shape, volumes, faces, say):
    """For a body that would be refused: (Try, Work, points, triangles, facts), or None. A slit or a fin a fiftieth of a cube
    thin was there, and big facets on its two sides go through one another. So the surface is made anew, without the swinging
    between the cubes that was the reason so far (Work.calmer), and rounded just where facets fold (Work.eased).
    `surfaces`: [(facts, Work)] so far; the one nearest the volume asked for is taken."""
    import numpy as np

    facts, work = min(surfaces, key=lambda one: abs(one[0]["volume"] - one[1].asked))
    best, folds = None, work.folds
    work = work.calmer()
    for turn in range(EASE):
        places = np.vstack([_folds(p, t, work) for p, t in folds] + [np.zeros((0, 3))])
        if turn and not len(places):
            break
        work = work.eased(places)
        work.tell = lambda fraction, words: say(0.95, words)
        try:
            points, triangles, facts = work.run(volume)
        except VoxelError:
            break
        found = _sizes(work, shape, volumes, facts, faces, say, 0.95, 3)
        folds, facts["eased"] = work.folds, turn + 1
        facts["notes"].append(tr("A slit or a wall too thin to make was rounded off."))
        if found.shape is not None and (best is None or found.rank < best[0].rank):
            best = found, work, points, triangles, facts
        if found.good:
            break
    return best


class Try:
    """One solid that came out: what is still wrong with it (words), how flat its worst tetrahedron is, how many it took."""

    def __init__(self, shape, words, quality, tries):
        self.shape, self.words, self.quality, self.tries = shape, words, quality, tries

    @property
    def flat(self):  # (a strength check would have an element with nothing in it)
        return self.quality is not None and self.quality < FLAT

    @property
    def rank(self):  # (the less the better)
        return self.shape is None, bool(self.words) + self.flat, -(1.0 if self.quality is None else self.quality)

    @property
    def good(self):
        return self.rank[:2] == (False, 0)


def _sizes(work, shape, volumes, facts, faces, say, start, patience=1):
    """The best Try with facets of several sizes. Big flat facets round a narrow neck can fold through one another, and
    OpenCASCADE calls that valid: no program can mesh it for a strength check. So facets and solid are looked at and meshed for
    a trial, and made anew with facets of another size where that shows something. `patience`: so many times as long, and
    all the sizes, before the best so far is good enough."""
    best, tries, words, work.spent, work.folds, work.most = None, 0, "", 0, [], patience * SPENT
    for size in SIZES:
        tries += 1
        made, left = _one_solid(work, shape, volumes, facts, faces, size, lambda: say(start + 0.12 * tries / (tries + 2.0)))
        if made is None:
            words = left or words
        else:
            now = Try(made, left, None if left else worst_element(made, work.step), tries)
            if best is None or now.rank < best.rank:
                best = now
        # (tiny edges alone can be meshed, with a few poor elements: better than nothing where none of three sizes is without)
        if best is not None and best.flat and work.spent >= 0.9 * work.most and work.most == patience * SPENT:
            # (all spent on mending facets of one size, at places that are not the bad one: a skin that crosses an edge of the
            # original right beside its corner. Facets of another size cross it elsewhere: one more size)
            work.most += SPENT
            continue
        if work.spent >= 0.9 * work.most or best is not None and (best.good or tries >= 3 and patience == 1):
            break
    if best is None:
        return Try(None, words, None, tries)
    best.tries = tries
    return best


def worst_element(shape, step):
    """How flat the worst tetrahedron is (1: even, 0: flat) that Gmsh makes of the solid at the sizes a strength check uses,
    each with a second try at 0.85 of the size, as in that check. None: Gmsh is not there, so nothing can be said."""
    try:
        from .simulation import _binary

        gmsh = _binary("gmsh")
    except Exception:
        return None
    worst = 1.0
    for size in MESHED:
        found = 0.0
        for part in (1.0, 0.85):
            found = max(found, _meshed(shape, part * size * step, gmsh))
            if found >= FLAT:
                break
        worst = min(worst, found)
        if worst < FLAT:
            break
    return worst


def _meshed(shape, size, gmsh):
    """The worst tetrahedron's volume against that of an even one with the same longest side; 0.0 where there is no mesh."""
    import os
    import shutil
    import subprocess
    import tempfile

    import numpy as np

    from . import os_files

    folder = tempfile.mkdtemp(prefix="fission180-voxel-")
    try:
        shape.exportBrep(os.path.join(folder, "part.brep"))
        with open(os.path.join(folder, "part.geo"), "w", encoding="ascii") as handle:
            handle.write('Merge "part.brep";\nMesh.CharacteristicLengthMax=%r;\nMesh.Optimize=1;\nMesh.OptimizeNetgen=1;\n'
                         'Mesh.MshFileVersion=2.2;\nMesh 3;\nSave "part.msh";\n' % size)
        subprocess.run([gmsh, "-", "part.geo"], cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       stdin=subprocess.DEVNULL, timeout=120, **os_files.no_window())
        with open(os.path.join(folder, "part.msh"), encoding="ascii") as handle:
            lines = handle.read().split("\n")
        at = lines.index("$Nodes")
        rows = np.array([line.split() for line in lines[at + 2 : at + 2 + int(lines[at + 1])]], dtype=float)
        points = np.zeros((int(rows[:, 0].max()) + 1, 3))
        points[rows[:, 0].astype(int)] = rows[:, 1:4]
        at = lines.index("$Elements")
        rows = [line.split() for line in lines[at + 2 : at + 2 + int(lines[at + 1])]]
        corners = points[np.array([row[-4:] for row in rows if row[1] == "4"], dtype=int).reshape(-1, 4)]
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 0.0
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if not len(corners):
        return 0.0
    a, b, c = (corners[:, k] - corners[:, 0] for k in (1, 2, 3))
    longest = np.max([np.linalg.norm(corners[:, i] - corners[:, j], axis=1) for i in range(4) for j in range(i)], axis=0)
    return float((np.abs(np.einsum("ij,ij->i", a, np.cross(b, c))) * math.sqrt(2) / longest**3).min())


def _one_solid(work, shape, volumes, facts, faces, size, tell):
    """(the solid with facets `size` times as long as usual, or None; what is wrong with it: "" or a few words)."""
    tell()
    p, t = coarse(work, faces, 0.0, size)
    best, off, why = None, 0.0, ""
    for turn in range(TURNS):
        if work.spent + len(t) > work.most and (best or work.spent):
            break
        work.spent += len(t)
        why = "it goes through itself" if folded(p, t, work) else ""  # no-tr
        if why:
            work.folds.append((p, t))
        tell()
        try:
            made = None if why else _common(
                _facetted(p, t), shape, volumes, facts["pieces"], core.BUBBLE * work.grid.cell_volume)
        except (VoxelError, Part.OCCError):
            made, why = None, "it could not be cut to the original"  # no-tr
        if made is not None and turn == 0 and abs(made.Volume - facts["volume"]) > 0.003 * facts["volume"]:
            # (off by what the flat facets cut away: made up for once)
            off = (facts["volume"] - made.Volume) / max(work.free_area, 1e-9)
            p, t = coarse(work, faces, off, size)
            continue
        if made is not None:
            words, places = _looked_at(made, work.step)
            why = "" if places else words
            if not why and (best is None or (words != "", len(places)) < (best[1] != "", len(best[2]))):
                best = made, words, places, p
        if best is None:
            return None, why
        if not best[2]:
            break
        # only there, from the best so far: a new surface all over would have needles of its own
        p = core.nudged(best[3], t, best[2][:60], 0.12 * work.edge * work.step, turn)
    if best is None:
        return None, why
    # (big facets can cut through a thin rib, or shut a narrow opening, that the smooth body has)
    p, t = best[0].tessellate(0.02 * work.step)
    ribs, webs = work.against_density(*core._whole([tuple(q) for q in p], t))
    if ribs or webs:
        return None, "a thin rib would be cut" if ribs else "an opening would be closed"  # no-tr
    return best[:2]


def folded(p, t, work=None):
    """Whether triangles of a closed mesh go through one another, or two with a side in common lie folded flat (with
    `work`: only inside its original counts; a thin fin outside it is cut off with all the rest there)."""
    return bool(len(_shut(p, t, work))) or core.crosses(p, t)


def _folds(p, t, work):
    """The places (n, 3) that make a mesh `folded`."""
    import numpy as np

    return np.vstack([core.crossings(p, t), p[t[_shut(p, t, work)]].mean(axis=(1, 2)).reshape(-1, 3)])


def _shut(p, t, work=None):
    """The pairs of triangles with a side in common that lie folded flat."""
    import numpy as np

    beside = core._side_by_side(t)
    shut = beside[core._bend(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), beside) < FOLD]
    if work is not None and len(shut):
        cell = np.floor((p[t[shut]].mean(axis=(1, 2)) - work.grid.origin) / work.step).astype(int)
        there = ((cell >= 0) & (cell < work.grid.shape)).all(axis=1)
        there[there] = work.filled[tuple(cell[there].T)] > 0
        shut = shut[there]
    return shut


def flaw(shape, step):
    """What keeps a solid from being meshed well for a strength check, in a few words, or "". OpenCASCADE's isValid() does not
    see a body that goes through itself; here its own triangles are held against one another, fine ones and rough ones."""
    return _looked_at(shape, step)[0]


def _looked_at(shape, step):
    """(flaw's words, [the places of short edges and narrow faces]): words without places: the body is broken; places
    without words: narrow, but no needle yet (Gmsh makes poor elements there all the same)."""
    if not shape.isValid() or not shape.Solids:
        return "not valid", []  # no-tr
    for solid in shape.Solids:
        for near in (0.01, 0.1):
            p, t = solid.tessellate(near * step)
            p, t = core._whole([tuple(q) for q in p], t)
            if not core.mesh_boolean_core.is_closed(t):
                return "a gap", []
            if core.crosses(p, t):
                return "it goes through itself", []  # no-tr
    small = [(e.Length, "a tiny edge", e) for e in shape.Edges]  # no-tr
    small += [(2.0 * f.Area / max(e.Length for e in f.Edges), "a sliver of a face", f) for f in shape.Faces]  # no-tr
    small += _strips(shape, step)
    small = sorted((one for one in small if one[0] < NARROW * step), key=lambda one: one[0])
    words = next((said for size, said, _ in small if size < NEEDLE * step), "")
    places = [one if isinstance(one, tuple) else tuple(one.CenterOfMass) for _, _, one in small]
    return words, places


def _strips(shape, step):
    """[(width, words, place)] where the outline of a face nearly touches itself: a corner next to an edge it does not
    belong to. No edge is short there, but a mesh has to squeeze through."""
    import numpy as np

    out = []
    for face in shape.Faces:
        edges = face.Edges
        if len(edges) <= 3 and all(isinstance(e.Curve, Part.Line) for e in edges):
            continue  # (a triangle: its height says it)
        lines = [np.array([tuple(q) for q in (
            [v.Point for v in e.Vertexes] if isinstance(e.Curve, Part.Line) else e.discretize(Deflection=0.002 * step))])
            for e in edges if e.Length > 1e-9]
        lines = [line for line in lines if len(line) > 1]
        if not lines:
            continue
        a, b = np.vstack([line[:-1] for line in lines]), np.vstack([line[1:] for line in lines])
        ends = np.array([line[[0, -1]] for line in lines])[np.repeat(np.arange(len(lines)), [len(line) - 1 for line in lines])]
        at = np.array([tuple(v.Point) for v in face.Vertexes])
        way = b - a
        part = np.clip(np.einsum("vsk,sk->vs", at[:, None] - a, way) / np.maximum((way * way).sum(axis=1), 1e-300), 0.0, 1.0)
        far = np.linalg.norm(at[:, None] - a - part[..., None] * way, axis=2)
        own = np.linalg.norm(at[:, None, None] - ends, axis=3).min(axis=2) < 1e-6
        far[own] = np.inf
        near = far.min(axis=1)
        out += [(float(near[k]), "a strip of a face", tuple(at[k].tolist())) for k in np.flatnonzero(near < NARROW * step)]  # no-tr
    return out


def mesh_of(shape, step):
    """(points, triangles) of a shape, near enough for cubes of `step`: round faces within a 200th of a cube."""
    fine = max(1e-3, min(0.005 * step, 1e-3 * max(shape.BoundBox.DiagonalLength, 1e-6)))
    points, triangles = shape.tessellate(fine)
    if not triangles:
        raise VoxelError(tr("A shape has no faces."))
    return [tuple(p) for p in points], triangles


def coarse(work, faces, off=0.0, size=1.0):
    """The free surface with about `faces` even triangles (in mm), or with sides `size` times as long, moved out by `off` mm."""
    import numpy as np
    from scipy.spatial import cKDTree

    p, t = work.free
    corners = p[t]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    middle = corners.mean(axis=1)
    inner = ((middle > 0) & (middle < np.array(work.grid.shape))).all(axis=1)  # (what the original will cut off is free)
    work.free_area = float(area[inner].sum()) * work.step**2
    # (a body that nearly fills its original has little of its surface in there: then the rest must not cost the time)
    enough = max(float(area[inner].sum()), float(area.sum()) / 3.0)
    edge = size * max(0.6, math.sqrt(enough / (0.433 * max(faces, 50))))
    # Where the big facets shut like a book (a thin fin, a narrow neck) they are half as big.
    shut, reach = np.zeros((0, 3)), 2.5 * edge
    for _ in range(4):
        q, f = p, t
        if len(shut):
            q, f = mesh_region_core.remesh_region(q, f, cKDTree(shut).query(middle)[0] < reach, edge=0.5 * edge, uniform=True)[:2]
            far = cKDTree(shut).query(q[f].mean(axis=1))[0] >= reach
        else:
            far = np.ones(len(f), dtype=bool)
        if far.any():
            q, f = mesh_region_core.remesh_region(q, f, far, edge=edge, uniform=True)[:2]
        beside = core._side_by_side(f)
        there = beside[core._bend(np.cross(q[f[:, 1]] - q[f[:, 0]], q[f[:, 2]] - q[f[:, 0]]), beside) < SHUT]
        there = q[f[there]].mean(axis=(1, 2)) if len(there) else np.zeros((0, 3))
        if len(shut) and len(there):
            there = there[cKDTree(shut).query(there)[0] > 0.5 * reach]
        if not len(there):
            break
        shut = np.vstack([shut, there])
    if len(shut):
        # (the seams between the two sizes leave tiny ones)
        region = mesh_region_core.Region(q, f, np.ones(len(f), dtype=bool))
        mesh_region_core.merge_edges(region, tolerance=0.1 * edge, shorter=0.25 * edge, longest=2.0 * edge)
        new = core._without_needles(*region.result()[:2], 0.1 * edge)
        if core.mesh_boolean_core.is_closed(new[1]):
            q, f = new
    # (a crumb of two triangles back to back, left where the facets grew: nothing is in it)
    clean = core._without_flat(f)
    if len(clean) < len(f) and core.mesh_boolean_core.is_closed(clean):
        used, f = np.unique(clean, return_inverse=True)
        q, f = q[used], f.reshape(-1, 3)
    if off:
        q = q + off / work.step * core.normals(q, f)
    original = work.around()
    work.edge = edge
    many = len(work.inside[1])
    for past in (0.5, 0.3, 0.15):  # (less where that much would turn a triangle over)
        q = core.flush(core.flush(q, f, original[many:], -1, past=min(past, INTO)), f, original[:many], 1, past=past)
    q = core.clear_of(q, f, original, 0.2 * edge)
    return work.in_mm(core.clear_of_edges(q, f, original, 0.12 * edge)), f


def _facetted(p, f):
    """A closed mesh as a solid of flat triangles."""
    shape, level = Part.Shape(), App.getLogLevel("ElementMap")
    App.setLogLevel("ElementMap", "Error")  # (FreeCAD names every facet, and would warn of thousands of names)
    try:
        shape.makeShapeFromMesh(([App.Vector(*q) for q in p.tolist()], [tuple(t) for t in f.tolist()]), 1e-5, False)
        out = Part.makeSolid(shape if shape.ShapeType == "Shell" else Part.makeShell(shape.Faces))
    finally:
        App.setLogLevel("ElementMap", level)
    if out.Volume < 0:
        out.reverse()
    return out


def _common(free, shape, volumes, pieces, bubble=0.0):
    """What the free body and the original have in common, with the kept volumes, without crumbs, and without closed hollows
    smaller than `bubble` mm3 (left between a facet and a kept volume's face; the mesh has none of them)."""
    free, shape = _nameless(free), _nameless(shape)
    volumes = [_nameless(v) for v in volumes]
    out = free.common(shape)
    if volumes:
        out = out.fuse(volumes) if out.Solids else volumes[0].fuse(volumes[1:]) if volumes[1:] else volumes[0].copy()
        # (a hole that a kept volume and the original share is one round face again, not a piece from each)
        whole = merge_faces.refined(out, what="optimized body")  # no-tr
        if whole.isValid() and abs(_volume(whole) - out.Volume) < 1e-6 * abs(out.Volume):
            out = whole
    solids = [_without_bubbles(s, bubble) for s in _biggest_first(out)[: max(1, pieces)]]
    if not solids:
        raise VoxelError(tr("Nothing is left of the body."))
    return solids[0] if len(solids) == 1 else Part.makeCompound(solids)


def _volume(shape):
    """Its solids' volumes, kept: a form's takes FreeCAD a second."""
    return sum(geometry_facts.as_given(solid, "Volume") for solid in shape.Solids)


def _biggest_first(shape):
    """Its solids. (A form's volume takes FreeCAD a second: one alone needs none.)"""
    solids = shape.Solids
    return sorted(solids, key=lambda s: -geometry_facts.as_given(s, "Volume")) if len(solids) > 1 else solids


def _without_bubbles(solid, bubble):
    if bubble <= 0 or len(solid.Shells) < 2:
        return solid
    outer = solid.OuterShell
    inner = [s for s in solid.Shells if not s.isSame(outer)]
    stay = [s for s in inner if abs(Part.Solid(s).Volume) >= bubble]
    if len(stay) == len(inner):
        return solid
    out = Part.Solid(outer)
    if out.Volume < 0:
        out.reverse()
    if stay:
        hollows = [Part.Solid(s) for s in stay]
        for one in hollows:
            if one.Volume < 0:
                one.reverse()
        out = out.cut(hollows).Solids[0]
    return out if out.isValid() and 0 <= out.Volume - solid.Volume <= bubble * len(inner) * 1.001 else solid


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
    Raises VoxelError with the reason where none comes out that a strength check can mesh: after CUTS cages that got as far as
    the cut, or LONG seconds. The solid is there all the same."""
    import time

    import numpy as np

    from . import form_brep, form_cage, form_check

    def say(fraction, words=tr("Laying the form on")):
        if progress is not None and progress(fraction, words) is False:
            raise core.Stopped()

    points, triangles = made.work.in_mm(made.work.free[0]), made.work.free[1]
    want, step, begun = made.facts["volume"], made.work.step, time.monotonic()
    space, holes = mesh_of(made.original, step), _through(made.triangles)
    turn, cuts, why = 0, 0, tr("This body could not be made into a form that can be edited: it has thin or crowded places.")
    for cage in start_cages(points, triangles, space, holes, faces):
        done = max(turn / 8.0, cuts / CUTS)
        if turn == 8 or cuts == CUTS or time.monotonic() - begun > LONG:
            break
        turn += 1
        say(0.98 * done)
        try:
            cage = laid_on(cage, points, triangles, tick=lambda d=done: say(0.98 * (d + 0.03)))
            if form_check.note(cage):
                continue  # (it crosses itself: other cubes may not)
            clay = form_brep.shape(cage)
            if not (clay.isValid() and clay.Solids):
                continue
            cuts += 1
            say(0.98 * (done + 0.08), tr("Cutting the form to the part"))
            shape = cut(clay, made.original, made.volumes, made.facts["pieces"])
        except (form_cage.FormError, Part.OCCError, VoxelError):
            continue
        if not shape.isValid() or len(shape.Solids) != made.facts["pieces"] or abs(shape.Volume / want - 1.0) > 0.02:
            why = tr("This body could not be made into a form that can be edited: the smooth form comes out more than 2 % lighter or heavier.")
            continue
        p, t = shape.tessellate(0.02 * step)
        p, t = np.array([tuple(q) for q in p]), np.array(t)
        if core.mesh_boolean_core.is_closed(t) and _through(t) != holes:
            why = tr("This body could not be made into a form that can be edited: a rib or an opening is lost in the smooth form.")
            continue
        said, quality = form_flaw(shape, step)
        if said:
            why = NO_FORM[said]
            continue
        # (both ways: a web that is gone shows only from the body's side, a pocket filled up only from the form's)
        own = made.points[made.triangles]
        off, lost = _far_off(p[t], own, step), _far_off(own, p[t], step)
        far, where = max((float(off[0].max()), tuple(off[1][off[0].argmax()])), (float(lost[0].max()), tuple(lost[1][lost[0].argmax()])))
        if far > step:
            why = tr("This body could not be made into a form that can be edited: it would be {distance} mm away from the body "
                     "near ({x}, {y}, {z}).", distance="%.1f" % far, **{k: "%.4g" % v for k, v in zip("xyz", where)})
            continue
        say(1.0, tr("Done"))
        return Form(cage, clay, shape, {
            "cage_faces": len(cage.faces), "faces": len(shape.Faces), "volume": shape.Volume, "valid": True, "tries": turn,
            "cuts": cuts, "quality": quality, "pieces": len(shape.Solids), "average": float(off[0].mean()),
            "largest": far}, made.original, made.volumes)
    raise VoxelError(tjoin(" ", [why, tr("Take the solid instead, or a body with a larger smallest thickness.")]))


def _far_off(ours, theirs, step):
    """(how far, where) for points on the triangles `ours`, at most about half a cube apart, from the triangles `theirs`."""
    import numpy as np

    def thinned(points):  # (long narrow triangles side by side: one point in each quarter of a cube is enough)
        cell = np.floor((points - low) / (0.25 * step)).astype(np.int64) @ np.array([1, 1 << 20, 1 << 40])
        return points[np.unique(cell, return_index=True)[1]]

    low = ours.min(axis=(0, 1))
    longest = np.max([np.linalg.norm(ours[:, i] - ours[:, i - 1], axis=1) for i in range(3)], axis=0)
    count, at = np.ceil(longest / (0.5 * step)).astype(int), [thinned(ours.reshape(-1, 3))]
    for n in np.unique(count[count > 1]):
        i, j = np.array([(i, j) for i in range(n + 1) for j in range(n + 1 - i)]).T / n
        at.append(thinned(np.einsum("nk,tkc->tnc", np.stack([i, j, 1.0 - i - j], axis=1), ours[count == n]).reshape(-1, 3)))
    at = thinned(np.vstack(at))
    # (nearest gives the point itself back where nothing is within reach. Moved by a hair, a point that lies on the other
    # surface is not taken for one of those. No wider than 4 cubes: that is refused anyway, and a wide look costs far more)
    near = at + 1e-6 * step * np.array([0.57, 0.61, 0.55])
    far = np.linalg.norm(mesh_distance_core.nearest(near, theirs, 4.0 * step) - near, axis=1)
    far = np.where(far == 0.0, 4.0 * step, far)
    return far, at


def form_flaw(shape, step):
    """(what keeps a finished form's part from being checked or made, in a few words, or ""; its worst element, as
    worst_element() tells it). flaw() is for bodies of flat faces: short edges and strips count there, here the mesh does."""
    if not shape.isValid() or not shape.Solids:
        return "its surface is not sound", None  # no-tr
    for solid in shape.Solids:
        for near in (0.02, 0.1):
            p, t = solid.tessellate(near * step)
            p, t = core._whole([tuple(q) for q in p], t)
            if not core.mesh_boolean_core.is_closed(t):
                return "its surface has a gap", None  # no-tr
            if core.crossing(p, t, 0.01 * step) is not None:
                return "its surface goes through itself", None  # no-tr
    quality = worst_element(shape, step)
    return ("a strength check could not be run on it" if quality is not None and quality < FLAT else ""), quality  # no-tr


def cut(clay, original, volumes=(), pieces=1):
    """The part from the finished (and perhaps edited) form: cut to the original's own faces, with the kept volumes."""
    return _common(clay, original, list(volumes), pieces)


def start_cages(points, triangles, space, holes, faces):
    """Cages of about `faces` four-cornered faces and more round a closed mesh, one after the other, each with the part's
    `holes` (_through). Cubes at least half full; how big and where they lie is tried out: a rib thinner than a cube is
    easily lost, and with it a hole. Only what is in the `space` (the original's mesh) counts: past it the surface has
    pockets and skins of its own, which are cut away."""
    import numpy as np

    from . import form_wrap, voxelize_core

    p, t = np.asarray(points, dtype=float), np.asarray(triangles)
    area = 0.5 * np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1).sum()
    low, seen = p.min(axis=0), set()
    first = math.sqrt(1.4 * area / faces)  # (the outside of cubes has about 1.4 times the area)
    for size in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5):
        edge, given = first * size, 0
        for shift in ((0, 0, 0), (0.5, 0.5, 0.5), (0.5, 0, 0), (0, 0.5, 0), (0, 0, 0.5)):
            origin = low - edge * (1.0 + np.array(shift))
            counts = np.ceil((p.max(axis=0) - origin) / edge).astype(int) + 1
            if counts.prod() > 4_000_000 or given == 2:
                break
            grid = core.Grid(origin, edge, counts)
            share, room = voxelize_core.fill(grid, p, t), voxelize_core.fill(grid, *space) > 0.02
            for least in (0.5, 0.35):
                full = form_wrap._joined_well(share >= least)
                if not full.any() or 2 * core._euler(full & room) != holes:
                    continue
                cage = form_wrap._outside_of(full, origin, edge)
                if len(cage.faces) not in seen and len(cage.faces) <= 1.3 * MOST:
                    seen.add(len(cage.faces))
                    given += 1
                    yield cage
                break


def _through(triangles):
    """The Euler number of a closed surface: 2 for each piece, less 2 for each hole through it, and 2 for each hollow."""
    import numpy as np

    return len(np.unique(triangles)) - len(triangles) // 2


def laid_on(cage, points, triangles, rounds=10, tick=None):
    """The cage pulled onto the mesh. Each point keeps to the side of a rib it is on: it only goes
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
    return cage.copy(at)
