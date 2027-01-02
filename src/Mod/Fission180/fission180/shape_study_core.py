# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization, the rules (no FreeCAD, no Qt): what a study is asked for, how fine its cubes are, how forces
on the part's true faces become forces on the cubes' corners, which cubes stay, and what is said about the outcome.
Spec: docs/fission180/dev/briefs/next-shape.md.

Units: mm, N, MPa; a material's density in kg/m3 (as the studies keep it), a mass in kg."""

import json
import math
import os
import re

from . import simulation_core as core
from . import typed_number
from .i18n import Text, tjoin, tr, trn
from .saved_words import known_words

fmt = core.fmt
SimulationError = core.SimulationError

KIND = "shape_optimization"
CATEGORY = "preserve"  # (its Preserve Regions are study items of this category)

# -- what is asked for (Shape Criteria), as JSON in the study ----------------------------------------
GOALS = ("stiff", "light")  # the stiffest at a weight | the lightest with a safety factor
MAKES = ("any", "print", "mill", "cut")
MAKE_WORDS = {
    "any": tr("Any way (3D printed with supports)"),
    "print": tr("3D printed without supports"),
    "mill": tr("Milled"),
    "cut": tr("Cut through (laser, water jet, 2D milling)"),
}
MAKE_IN_LINE = {  # the same behind a comma
    "print": tr("3D printed without supports"),
    "mill": tr("milled"),
    "cut": tr("cut through (laser, water jet, 2D milling)"),
}
SIDES = ("+x", "-x", "+y", "-y", "+z", "-z")
DETAILS = {"coarse": 15000, "medium": 60000, "fine": 200000}  # about so many cubes of material
DETAIL_WORDS = {"coarse": tr("Coarse"), "medium": tr("Medium"), "fine": tr("Fine")}
MOST_CUBES = 1200000  # (of the box round the part: more does not fit a small computer)
LEAST_ACROSS = 3  # cubes: a rib is about this thick at least when no thickness is asked for
THIN_CUBES = 2  # cubes: the engine goes down to this when so little may stay that thicker ribs cannot carry it (and says so)
KEEP_CUBES = 2.0  # how deep a held or loaded face stays when nothing is said
DEFAULTS = {
    "goal": "stiff",
    "target": "percent",  # percent | mass
    "percent": 30.0,  # of the part as it is (Fusion's start value)
    "mass": 0.0,  # kg
    "safety": 2.0,  # the safety factor wanted: the goal of "light", the limit of the check for both
    "movement": 0.0,  # mm: the most it may move (0: no limit): "light" aims at it, the check holds both goals to it
    "thinnest": 0.0,  # mm: no rib thinner (0: as thin as the cubes allow)
    "detail": "medium",
    "cube": 0.0,  # mm: the side of a cube (0: from the detail)
    "keep_loaded": True,  # what is held or loaded stays
    "depth": 0.0,  # mm: how deep (0: by itself)
    "mirror": [False, False, False],  # the same on both sides of the middle in X, Y, Z
    "make": "any",
    "up": "+z",  # 3D printing: the build direction
    "overhang": 45.0,  # degrees from the plate that still print without support
    "ways": ["+z", "-z"],  # milling: the sides the cutter comes from
    "tool": 6.0,  # mm: the cutter's diameter
    "along": "z",  # cut through: the direction of the beam
}


def _clamp(value, low, high):
    return min(max(float(value), low), high)


def options(data=None):
    """The criteria with `data` (a dict or JSON) on top: unknown keys dropped, wrong ones replaced."""
    if isinstance(data, str):
        try:
            data = json.loads(data or "{}")
        except ValueError:
            data = {}
    out = json.loads(json.dumps(DEFAULTS))
    for key, value in (data if isinstance(data, dict) else {}).items():
        if key in out and value is not None and core._same_kind(value, DEFAULTS[key]):
            out[key] = value
    for key, known in (("goal", GOALS), ("target", ("percent", "mass")), ("make", MAKES), ("detail", tuple(DETAILS)),
                       ("up", SIDES), ("along", ("x", "y", "z"))):
        if out[key] not in known:
            out[key] = DEFAULTS[key]
    out["percent"] = _clamp(out["percent"], 1.0, 100.0)
    out["safety"] = _clamp(out["safety"], 0.01, core.SAFETY_CAP)  # (the check counts no further)
    out["overhang"] = _clamp(out["overhang"], 0.0, 89.0)
    for key in ("mass", "movement", "thinnest", "cube", "depth", "tool"):
        out[key] = max(float(out[key]), 0.0)
    mirror = list(out["mirror"])[:3]
    out["mirror"] = [bool(m) for m in mirror] + [False] * (3 - len(mirror))
    out["ways"] = [w for w in SIDES if w in out["ways"]] or list(DEFAULTS["ways"])
    return out


SAFETY_WISH = tr("The safety factor wanted: more than 0, {most} at most (a check counts no further).", most=fmt(core.SAFETY_CAP))


def problems(opts, part_mass=None, imperial=False):
    """Sentences for criteria that cannot be, before anything is solved. part_mass: kg of the part as it is."""
    out = []
    if opts["goal"] == "stiff" and opts["target"] == "mass":
        if opts["mass"] <= 0:
            out.append(tr("Type the target weight (Shape Criteria), or use a percentage."))
        elif part_mass and opts["mass"] >= part_mass:
            out.append(tr("The target weight is not less than the part weighs now ({weight}): make it smaller.", weight=weight_text(part_mass, imperial)))
    return out


def direction(side):
    """The unit vector of "+x" ... "-z" ("z": +z)."""
    sign = -1.0 if side.startswith("-") else 1.0
    return tuple(sign if axis == side[-1] else 0.0 for axis in "xyz")


def share(opts, part_mass):
    """0..1: how much of the part shall stay (goal "stiff")."""
    if opts["target"] == "mass" and part_mass:
        return _clamp(opts["mass"] / part_mass, 1e-4, 1.0)
    return opts["percent"] / 100.0


def middle_of(points):
    """The middle of a part's box ((n, 3) points of its surface): where its Symmetry planes stand."""
    import numpy as np

    points = np.asarray(points, float)
    return (points.min(0) + points.max(0)) / 2.0


def engine_options(opts, part_mass, safety=None, middle=None, movement=None):
    """voxel_core.Options for the criteria. safety, movement: others to aim at than the ones asked for; middle: middle_of() the
    part in the cubes' axes."""
    from . import voxel_core

    make = None
    if opts["make"] == "print":
        make = voxel_core.Print(direction(opts["up"]), opts["overhang"])
    elif opts["make"] == "mill":  # (the person says where the cutter comes from, the engine wants which way it goes)
        make = voxel_core.Mill([tuple(-c + 0.0 for c in direction(w)) for w in opts["ways"]], opts["tool"])
    elif opts["make"] == "cut":
        make = voxel_core.Cut(direction(opts["along"]))
    more = {"mirror": opts["mirror"], "thinnest": opts["thinnest"], "make": make}
    if middle is not None:
        more["planes"] = tuple(float(m) for m in middle)
    if opts["goal"] == "light":
        return voxel_core.Options(voxel_core.LIGHT, safety=safety or opts["safety"], movement=movement or opts["movement"], **more)
    return voxel_core.Options(voxel_core.STIFF, part=share(opts, part_mass), **more)


def words(opts, weight=None, length=None):
    """The criteria in a line, for the browser. weight(kg), length(mm): as the design shows them."""
    weight = weight or (lambda kg: "%s g" % fmt(kg * 1000.0, 3))
    length = length or (lambda mm: "%s mm" % fmt(mm, 3))
    if opts["goal"] == "light":
        out = tr("Lightest with a safety factor of {safety}", safety=fmt(opts["safety"], 3))
    elif opts["target"] == "mass":
        out = tr("Stiffest at {weight}", weight=weight(opts["mass"]))
    else:
        out = tr("Stiffest at {percent} % of the weight", percent=fmt(opts["percent"], 3))
    if opts["movement"] > 0:
        out = tjoin(", ", [out, tr("moving {length} at most", length=length(opts["movement"]))])
    if opts["make"] != "any":
        out = tjoin(", ", [out, MAKE_IN_LINE[opts["make"]]])
    planes = [a.upper() for a, on in zip("xyz", opts["mirror"]) if on]
    if planes:
        out = tjoin(", ", [out, tr("same on both sides in {axes}", axes=core.both(planes))])
    return out


# -- preserve regions ----------------------------------------------------------------------------------
SHAPES = ("faces", "box", "cylinder", "sphere")
# (their options are simulation_core.PRESERVE's)


def region_problems(opts, picks):
    """Sentences for a Preserve Region that cannot be. picks: [(element kind, surface)]."""
    if opts.get("shape") not in SHAPES:
        return [tr("Preserve Region: the shape is one of faces, box, cylinder, sphere.")]
    if opts["shape"] == "faces" and any(kind != "faces" for kind, _s in picks):
        return [tr("Preserve Region: pick faces, or choose Box, Cylinder or Sphere for an edge or a corner.")]
    sizes = [opts["depth"], opts["radius"], opts["length"]] + list(opts["sizes"])
    if any(not core._number_ok(s) or s < 0 for s in sizes):
        return [tr("Preserve Region: its sizes are numbers of 0 or more.")]
    return []


def describe_region(opts, length=None):
    length = length or (lambda mm: "%s mm" % fmt(mm, 3))
    if opts["shape"] == "faces":
        return tr("Stays: these faces, {depth} deep", depth=length(opts["depth"])) if opts["depth"] else tr("Stays: these faces, two cubes deep")
    if opts["shape"] == "box":
        sizes = [length(s) if s else tr("auto", about="a size nobody typed") for s in opts["sizes"]]
        return tr("Stays: a box of {sizes}", sizes=tjoin(" x ", sizes))
    out = [tr("Stays: a cylinder") if opts["shape"] == "cylinder" else tr("Stays: a sphere"),
           tr("radius {length}", length=length(opts["radius"])) if opts["radius"] else tr("radius from the pick")]
    if opts["shape"] == "cylinder" and opts["length"]:
        out.append(tr("{length} long", length=length(opts["length"])))
    return tjoin(", ", out)


# -- the cubes -----------------------------------------------------------------------------------------
def cube_size(volume, box, opts):
    """The side of a cube in mm: about DETAILS[detail] cubes of material, the part's box a whole number of cubes in its
    smallest direction. volume mm3, box (dx, dy, dz) mm."""
    box = [max(float(b), 1e-6) for b in box]
    if opts["cube"] > 0:
        h = opts["cube"]
    else:
        h = (max(float(volume), 1e-9) / DETAILS[opts["detail"]]) ** (1.0 / 3.0)
        if opts["thinnest"] > 0:
            h = min(h, opts["thinnest"] / LEAST_ACROSS)
    least = (box[0] * box[1] * box[2] / MOST_CUBES) ** (1.0 / 3.0)
    h = max(h, least)
    small = min(box)
    if h < small:
        h = small / math.ceil(small / h - 1e-9)
        if h < least:
            h = small / max(math.floor(small / least), 1)
    return h


def too_coarse(volume, area, h):
    """A sentence when the part's walls are too thin for the cubes ("" when they are not): twice the volume over the
    surface is how thick a plate is."""
    wall = 2.0 * volume / max(area, 1e-9)
    if wall >= 3.0 * h:
        return ""
    return (
        tr("The part is thin (about {wall} mm) for cubes of {size} mm: the shape may be rough or break up. Choose Fine, or a smaller "
        "cube, in Shape Criteria.", wall=fmt(wall, 2), size=fmt(h, 2))
    )


def least_share(problem, thinnest=0.0):
    """The share (0..1) under which cubes this big cannot carry anything: what stays anyway, and one rib of `thinnest` mm
    (0: THIN_CUBES cubes) square from what holds to the furthest load, the shortest way through the part. A real shape needs more: this is what is
    surely too little. (voxel_core.Problem; NumPy, SciPy)"""
    import numpy as np
    from scipy import ndimage

    solid = problem.design | problem.keep
    count = max(int(solid.sum()), 1)
    around = np.ones((3, 3, 3), bool)
    kept, _n = ndimage.label(problem.keep, around)
    grid, longest = problem.grid, 0

    def touching(nodes):
        flags = np.zeros(grid.node_count, bool)
        flags[nodes] = True
        flags = flags.reshape(grid.node_shape)
        out = np.zeros(solid.shape, bool)
        for i in (0, 1):
            for j in (0, 1):
                for k in (0, 1):
                    out |= flags[i:i + solid.shape[0], j:j + solid.shape[1], k:k + solid.shape[2]]
        return out & solid

    for case in problem.cases:
        if not len(case.nodes) or not len(case.held):
            continue
        reached, loaded, steps = touching(case.held), touching(case.nodes), 0
        while True:
            areas = np.unique(kept[reached])
            reached |= np.isin(kept, areas[areas > 0])  # (what stays is there anyway: no rib needed through it)
            if not (loaded & ~reached).any():
                break
            wider = ndimage.binary_dilation(reached, around) & solid
            if wider.sum() == reached.sum():
                break  # (a load on a piece of its own: the engine says so)
            reached, steps = wider, steps + 1
        longest = max(longest, steps)
    across = max(thinnest / grid.step, THIN_CUBES)
    return min((int((problem.keep & solid).sum()) + across**2 * longest) / count, 1.0)


def all_kept(depth, finer_=None):
    return tjoin(" ", [
        tr("Nothing is left to take away: the Preserve Regions and what is held or loaded ({depth} mm deep) cover the whole part.", depth=fmt(depth, 2)),
        tr("Make a region smaller, or choose Detail: {detail}.", detail=DETAIL_WORDS[finer_]) if finer_ else tr("Make a region smaller.")])


def too_little(asked, least, h, finer_=None, thinnest=0.0):
    """The sentence for a target under least_share()."""
    return tjoin(" ", [
        tr("{percent} % of the weight is too little for cubes of {size} mm: what has to stay and one rib of {thickness} mm to the loads take at "
           "least {least} %.", percent=fmt(asked * 100.0, 3), size=fmt(h, 2), thickness=fmt(max(thinnest, THIN_CUBES * h), 2), least="%d" % (math.ceil(least * 100.0),)),
        tr("Let more stay, keep less, or choose Detail: {detail}.", detail=DETAIL_WORDS[finer_]) if finer_ else tr("Let more stay or keep less.")])


# -- from the true faces to the cubes (NumPy, SciPy) -----------------------------------------------------
def split_triangles(points, triangles, size):
    """(middles (m, 3), areas (m,), normals (m, 3)) of the triangles cut into pieces no longer than about `size`."""
    import numpy as np

    p = np.asarray(points, float)
    t = np.asarray(triangles, int).reshape(-1, 3)
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    cross = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(cross, axis=1)
    good = area > 1e-14
    a, b, c, cross, area = a[good], b[good], c[good], cross[good], area[good]
    if not len(area):
        return np.zeros((0, 3)), np.zeros(0), np.zeros((0, 3))
    sides = np.stack([((c - b) ** 2).sum(1), ((a - c) ** 2).sum(1), ((b - a) ** 2).sum(1)], axis=1) ** 0.5
    far, corners, rows = sides.argmax(axis=1), np.stack([a, b, c], axis=1), np.arange(len(area))
    top, left, right = corners[rows, far], corners[rows, (far + 1) % 3], corners[rows, (far + 2) % 3]
    base = sides[rows, far]
    # rows along the longest side, each cut across: s is how far from the top (0..1), t how far along (0..1)
    layers = np.clip(np.ceil(2.0 * area / base / size), 1, 1000).astype(int)
    which = np.repeat(rows, layers)
    k = np.arange(len(which)) - np.repeat(np.cumsum(layers) - layers, layers)
    s0, s1 = k / layers[which], (k + 1.0) / layers[which]
    cuts = np.clip(np.ceil(base[which] * s1 / size), 1, 1000).astype(int)
    slab = np.repeat(np.arange(len(which)), cuts)
    t = (np.arange(len(slab)) - np.repeat(np.cumsum(cuts) - cuts, cuts) + 0.5) / cuts[slab]
    part = s1**2 - s0**2
    s = (2.0 / 3.0) * (s1**3 - s0**3) / part
    of, s, t = which[slab], s[slab][:, None], t[:, None]
    middles = top[of] + s * (left[of] - top[of] + t * (right[of] - left[of]))
    normals = cross / (2.0 * area)[:, None]
    return middles, area[of] * part[slab] / cuts[slab], normals[of]


def _outside_cells(solid):
    """The cells of `solid` (bool) with a side that is not covered."""
    import numpy as np

    pad = np.pad(solid, 1)
    inner = pad[1:-1, 1:-1, 1:-1]
    covered = (
        pad[2:, 1:-1, 1:-1] & pad[:-2, 1:-1, 1:-1] & pad[1:-1, 2:, 1:-1] & pad[1:-1, :-2, 1:-1]
        & pad[1:-1, 1:-1, 2:] & pad[1:-1, 1:-1, :-2]
    )
    return inner & ~covered


def surface_nodes(grid, solid):
    """Flat indices of the nodes on the outside of the cells `solid`."""
    import numpy as np

    pad = np.pad(solid, 1)
    count = np.zeros(grid.node_shape, int)
    nx, ny, nz = grid.node_shape
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                count += pad[i : i + nx, j : j + ny, k : k + nz]
    return np.flatnonzero(((count > 0) & (count < 8)).ravel())


class Snapper:
    """Carries what is on the part's true surface over to the cubes of `solid`."""

    NEAR = 0.75  # cubes: a surface node this close to a face is on it (a layer further in is a cube away)

    def __init__(self, grid, solid):
        import numpy as np
        from scipy.spatial import cKDTree

        self.grid = grid
        if not solid.any():
            raise SimulationError(tr("The part is thinner than the cubes: choose a finer detail in Shape Criteria."))
        self._cells = np.argwhere(_outside_cells(solid))
        self._cell_tree = cKDTree(grid.origin + grid.step * (self._cells + 0.5))
        self._nodes = surface_nodes(grid, solid)
        ijk = np.stack(np.unravel_index(self._nodes, grid.node_shape), axis=1)
        self._places = grid.origin + grid.step * ijk
        self._tree = None

    def forces(self, points, forces):
        """(nodes, forces) on the cubes' corners for forces at points of the surface: the same sum exactly, the same
        moment to rounding."""
        import numpy as np

        points, forces = np.asarray(points, float).reshape(-1, 3), np.asarray(forces, float).reshape(-1, 3)
        used = np.abs(forces).max(axis=1) > 0 if len(forces) else np.zeros(0, bool)
        points, forces = points[used], forces[used]
        if not len(points):
            return np.zeros(0, int), np.zeros((0, 3))
        grid = self.grid
        _d, nearest = self._cell_tree.query(points)
        cell = self._cells[nearest]
        at = np.clip((points - grid.origin) / grid.step - cell, 0.0, 1.0)
        nodes, parts = [], []
        for i in (0, 1):
            for j in (0, 1):
                for k in (0, 1):
                    w = np.ones(len(points))
                    for axis, end in enumerate((i, j, k)):
                        w = w * (at[:, axis] if end else 1.0 - at[:, axis])
                    nodes.append(grid.node_index(cell + np.array([i, j, k])))
                    parts.append(w[:, None] * forces)
        nodes, parts = np.concatenate(nodes), np.concatenate(parts)
        found, back = np.unique(nodes, return_inverse=True)
        out = np.zeros((len(found), 3))
        np.add.at(out, back.ravel(), parts)
        keep = np.abs(out).max(axis=1) > 0
        found, out = found[keep], out[keep]
        places = self.place(found)
        middle = points.mean(axis=0)
        short = np.cross(points - middle, forces).sum(0) - np.cross(places - middle, out).sum(0)
        weights = np.linalg.norm(out, axis=1)
        return found, out + turning(places, weights, short)

    def place(self, nodes):
        import numpy as np

        ijk = np.stack(np.unravel_index(nodes, self.grid.node_shape), axis=1)
        return self.grid.origin + self.grid.step * ijk

    def on(self, points):
        """(nodes of the outside that lie on what `points` sample, which point is nearest to each)."""
        import numpy as np
        from scipy.spatial import cKDTree

        points = np.asarray(points, float).reshape(-1, 3)
        if not len(points):
            return np.zeros(0, int), np.zeros(0, int)
        d, nearest = cKDTree(points).query(self._places)
        near = d <= self.NEAR * self.grid.step
        if near.sum() < 1:
            near = d <= d.min() + 1e-9
        return self._nodes[near], nearest[near]


def turning(places, weights, moment):
    """Forces (n, 3) that add up to nothing and turn with `moment` about any point, bigger further from the middle."""
    import numpy as np

    total = weights.sum()
    if not total > 0 or not np.abs(moment).max() > 0:
        return np.zeros_like(places)
    arms = places - (weights[:, None] * places).sum(0) / total
    inertia = (weights[:, None, None] * ((arms**2).sum(1)[:, None, None] * np.eye(3) - arms[:, :, None] * arms[:, None, :])).sum(0)
    turn = np.linalg.lstsq(inertia, moment, rcond=1e-9)[0]
    return weights[:, None] * np.cross(turn, arms)


def fill(text, **places):
    """One of the texts below with its {places} filled."""
    return tr(text, **places)  # no-tr (marked where it is written)


THIN_KEEP = tr("{item}: {depth} mm deep is less than a cube, so one layer of cubes stays: {cube} mm.")
SMALL_KEEP = tr("{item} is smaller than a cube, so it keeps whole cubes: about {cube} mm.")
EMPTY_KEEP = tr("{item} keeps nothing: there is no material of the part in it.")


def at_least_a_cube(region, step):
    """(a cells_in() region, no smaller than what always holds the middle of a cube; whether it had to grow)."""
    out = dict(region)

    def across(axis):
        return step * sum(abs(float(c)) for c in axis)  # (a cube's width along a slanted axis)

    if region["shape"] == "box":
        out["sizes"] = [max(float(s), across(a)) for s, a in zip(region["sizes"], region["axes"])]
    else:
        out["radius"] = max(float(region["radius"]), 0.9 * step)  # (half a cube's diagonal)
        if region["shape"] == "cylinder":
            out["length"] = max(float(region["length"]), across(region["axes"][2]))
    grown = any(out.get(k) != region.get(k) for k in ("radius", "length")) or any(
        a > float(b) for a, b in zip(out.get("sizes") or (), region.get("sizes") or ()))
    return out, grown


def cells_near(grid, solid, points, depth):
    """bool cells of `solid` whose middle is within `depth` mm of the sampled surface: one layer at least."""
    import numpy as np
    from scipy.spatial import cKDTree

    out = np.zeros(grid.shape, bool)
    points = np.asarray(points, float).reshape(-1, 3)
    if not len(points):
        return out
    cells, depth = np.argwhere(solid), max(depth, grid.step)
    d, _n = cKDTree(points).query(grid.origin + grid.step * (cells + 0.5), distance_upper_bound=depth * (1 + 1e-9))
    out[tuple(cells[np.isfinite(d)].T)] = True
    return out


def cells_in(grid, solid, region):
    """bool cells of `solid` inside a box, cylinder or sphere: {"shape", "centre", "axes" (3, 3) rows, "sizes" (box),
    "radius", "length"}."""
    import numpy as np

    rel = grid.centers() - np.asarray(region["centre"], float)
    if region["shape"] == "sphere":
        inside = (rel**2).sum(-1) <= region["radius"] ** 2
    else:
        local = rel @ np.asarray(region["axes"], float).T
        if region["shape"] == "box":
            inside = (np.abs(local) <= np.asarray(region["sizes"], float) / 2.0 + 1e-9).all(-1)
        else:  # (a cylinder along its third axis)
            inside = (local[..., 0] ** 2 + local[..., 1] ** 2 <= region["radius"] ** 2) & (
                np.abs(local[..., 2]) <= region["length"] / 2.0 + 1e-9)
    return inside & solid


# -- the verdict ---------------------------------------------------------------------------------------
GOOD, WEAK, UNKNOWN = "good", "weak", "unknown"
MOVEMENT_APART, SAFETY_APART = 1.5, 2.0  # times
NOT_MET = tr("The shape is not all it was to be, the notes say why.")
POOR_SHAPE = tr("This shape is poor: the same weight could do much more, the notes say how.")


def not_met(text, notes):
    """The verdict's text for a body that is strong enough but not what was asked of the engine (Result.met is False): that comes
    first. notes: the engine's."""
    return tjoin(" ", [POOR_SHAPE if any(n.startswith(POOR_SHAPE[:18]) for n in notes) else NOT_MET, text])


def shown(value, wanted):
    """A safety factor as text beside the one that is wanted, everywhere: 3 digits, and one that is too low cut down, never rounded up
    to what was asked for (1.996 of 2 is "1.99")."""
    return _missed(value, wanted) if value is not None and wanted and value < wanted * (1.0 - 1e-6) else fmt(value, 3)


def _missed(value, limit):
    """The number as text, so that it never reads like the limit it misses. Below the limit: cut down. Above it (a movement): with as
    many digits as it takes."""
    if 0.0 < value < limit:
        for digits in (3, 4, 5):
            unit = 10.0 ** (math.floor(math.log10(value)) - digits + 1)
            low = math.floor(value / unit + 1e-9) * unit
            if low < float(fmt(limit, 3)) * (1.0 - 1e-9):
                return fmt(low, digits)
    return next((fmt(value, n) for n in (3, 4, 5) if fmt(value, n) != fmt(limit, n)), fmt(value, 6))


def only_by_a_bound(found, wanted, movement=0.0):
    """True when the body misses the safety factor only because a crease nobody can judge counts with a careful bound (creases.BOUND).
    found["surely"]: the safety factor without that bound, found["open"]: why it cannot be judged; each load case has its own two."""
    safety, moved = found.get("safety"), found.get("movement")
    return (safety is not None and safety < wanted * (1.0 - 1e-6) <= (found.get("surely") or 0.0) and bool(found.get("open"))
            and not (movement and moved and moved > movement))


def verdict(found, wanted, movement=0.0):
    """(state, sentence) of the check of the new body. found: {"safety", "movement"} of the Static Stress study (or
    None: it could not be solved)."""
    if not found:
        return UNKNOWN, tr("The new body has not been checked: do not rely on it.")
    safety, moved = found.get("safety"), found.get("movement")
    if safety is None:
        return UNKNOWN, (
            tr("Its material has no strength to compare with, so nobody can say how strong the new body is. Choose another in Study "
            "Materials."))
    if only_by_a_bound(found, wanted, movement):
        return UNKNOWN, fill(DOUBT, safety=shown(safety, wanted), surely=shown(found["surely"], wanted), wanted=fmt(wanted, 3), reason=known_words(found["open"]))
    surely = max(safety, found.get("surely") or 0.0)  # (what is certain: without the careful bound of a place nobody can judge)
    if surely < 1.0:
        return WEAK, tr("Too weak: it bends for good or breaks under these loads (safety factor {surely}).", surely=_missed(surely, 1.0))
    if surely < wanted * (1.0 - 1e-6):
        if surely > safety * 1.001:
            return WEAK, tr("Weaker than you asked for: the safety factor is between {safety} and {surely}, wanted {wanted}.", safety=shown(safety, wanted), surely=_missed(surely, wanted), wanted=fmt(wanted, 3))
        return WEAK, tr("Weaker than you asked for: safety factor {safety}, wanted {wanted}.", safety=_missed(safety, wanted), wanted=fmt(wanted, 3))
    if movement and moved is not None and moved > movement * (1.0 + 1e-6):
        return WEAK, tr("It moves too far: {moved} mm, allowed {movement} mm.", moved=_missed(moved, movement), movement=fmt(movement, 3))
    unjudged = found.get("unjudged")  # ("safety": the least it can be, by the highest single point there)
    if unjudged and unjudged["safety"] < wanted:
        return UNKNOWN, fill(UNJUDGED, safety=shown(safety, wanted), wanted=fmt(wanted, 3), at=_place(unjudged["at"]))
    if found.get("unseen"):  # (together(): all the rest is settled; "once": why there was no finer look at that corner)
        return UNKNOWN, fill(UNSEEN, safety=shown(safety, wanted), wanted=fmt(wanted, 3), reason=": " + known_words(found["once"]) if found.get("once") else ".")
    if found.get("once") is not None:  # (a narrow pass whose second check failed: why it failed)
        return UNKNOWN, fill(ONCE, safety=shown(safety, wanted), wanted=fmt(wanted, 3), reason=": " + known_words(found["once"]) if found["once"] else ".")
    if found.get("coarse"):  # (mm, the thinnest rib of a part whose ribs came out thinner than usual: generative.py)
        return UNKNOWN, fill(COARSE, safety=shown(safety, wanted), wanted=fmt(wanted, 3), thickness=found["coarse"])
    if found.get("rising"):  # (it had not settled on the finest mesh: together())
        return UNKNOWN, fill(RISING, safety=shown(safety, wanted), wanted=fmt(wanted, 3), percent=found["rising"])
    sharp = found.get("sharp")
    if sharp and sharp["safety"] < ROUGH * wanted:  # (two meshes that agree there prove nothing: both were too coarse, 2.91, 2.88, then 2.21, 0.90)
        return UNKNOWN, fill(SHARP, safety=shown(sharp["safety"], wanted), wanted=fmt(wanted, 3), at=_place(sharp["at"]), reason=FILLET)
    own = found.get("own")
    if own and own["safety"] < ROUGH * wanted:  # (not the highest stress yet)
        return UNKNOWN, fill(OWN, at=_place(own["at"]), safety=shown(own["safety"], wanted), wanted=fmt(wanted, 3), reason=FILLET)
    cut = found.get("cut")
    if cut and cut["safety"] < ROUGH * wanted:
        return UNKNOWN, fill(CUT, at=_place(cut["at"]), safety=shown(cut["safety"], wanted), wanted=fmt(wanted, 3), reason=CUT_FILLET)
    met = found.get("round")  # (where the new skin runs into a round face)
    if met and met["safety"] < ROUGH * wanted:
        return UNKNOWN, fill(MET, at=_place(met["at"]), safety=shown(met["safety"], wanted), wanted=fmt(wanted, 3), reason=MET_FILLET)
    return GOOD, tr("Strong enough: safety factor {safety}, wanted {wanted}.", safety=fmt(safety, 3), wanted=fmt(wanted, 3))


NEAR = 1.25  # times the wanted safety factor: under it a pass is checked again with elements FINER times as big (2026-12-23, a
ROUGH = 1.5  # the same when the elements at the highest stress are too long for the crease it is at (2026-12-24, a body: 2.43, then 1.72)
ONE_PASS = 2.0  # times the wanted safety factor: only from there on a pass on one mesh counts, it cannot say how far it is off. (It was NEAR: a bar
# with a slot, its corners of 1.6 mm hardly seen by the first mesh, had 3.76, then 3.05, then 2.93 of 3: green on Linux, whose first mesh came
# out just over 3.75, red on Windows. The most a last mesh took off in the bodies of the records: 1.58 times, 2026-12-24)
SEEN = 1.9  # with elements longer than 0.3 of its narrower face a crease can show as little as 0.54 of its stress (128 pairs of meshes, 2026-12-24)
WATCH = 2.2  # ... and under it the next mesh gets shorter ones there: a crease beside SEEN is measured before it decides, not after (3.78, 3.81, 3.80 of 3.8)
FINER = 0.6  # bracket: 2.00 of 2 wanted, and 1.80 on the finer mesh)


# ({at}: "" or where, in brackets; {reason} of ONCE and UNSEEN: a full stop, or why behind a colon)
RISING = tr("Close to the limit: safety factor {safety}, wanted {wanted}, and it still got worse with every finer mesh (the last time by {percent} %).")
DOUBT = tr("Close to the limit: the safety factor is somewhere between {safety} and {surely}, wanted {wanted}. The stress there has no settled value: {reason}.")
UNJUDGED = tr("Safety factor {safety}, wanted {wanted}, but nobody can judge the stress in one inside corner of the new skin{at}: its faces are too different in size there.")
COARSE = tr("Safety factor {safety}, wanted {wanted}, but its thinnest rib, {thickness} mm, has less than two elements of the finest mesh across, so nobody can rely on it.")
SHARP = tr("Close to the limit: safety factor {safety}, wanted {wanted}, at a sharp inside corner of the part itself{at}: {reason}")
OWN = tr("Close to the limit: a sharp inside corner of the part itself{at} may be the weakest place (safety factor {safety} there with this mesh, wanted {wanted}): {reason}")
CUT = (
    tr("Close to the limit: a sharp inside corner{at}, cut into the part by a body to be kept free or by the edge of the space, may be the "
    "weakest place (safety factor {safety} there with this mesh, wanted {wanted}): {reason}"))
MET = (
    tr("Close to the limit: the sharp inside corner where the new skin runs into a round face{at} may be the weakest place (safety factor {safety} "
    "there with this mesh, wanted {wanted}): {reason}"))
NOT_FINER = "it could not be checked on a finer mesh"  # no-tr (by which ONCE is known again)
ONCE = tr("Close to the limit: safety factor {safety}, wanted {wanted}, and it could not be checked on a finer mesh{reason}")


PASSED, TOO_WEAK, MOVES, NOT_KNOWN, POOR, NOT_ASKED = "good", tr("too weak"), tr("moves too far"), tr("not known"), tr("poor shape"), tr("not as asked")


def outcome(shape):
    """The verdict in a word: one of the six above. shape: what is kept of a solve ("state", "text", "new", "wanted", "met")."""
    if shape["state"] == GOOD:
        if shape.get("met", True):
            return PASSED
        return POOR if shape.get("text", "").startswith(POOR_SHAPE[:18]) else NOT_ASKED  # (strong enough, but not what was to be found)
    if shape["state"] == UNKNOWN:
        return NOT_KNOWN
    safety, wanted = shape["new"].get("safety"), shape.get("wanted")
    if safety is not None:
        safety = max(safety, shape["new"].get("surely") or 0.0)  # (as in verdict())
    return MOVES if safety is not None and wanted and safety >= wanted * (1.0 - 1e-6) else TOO_WEAK


def tone(shape):
    """"green", "amber" or "red": the colour of the verdict."""
    if shape["state"] != GOOD:
        return "amber" if shape.get("text", "").startswith((ONCE[:19], UNSEEN[:20], UNJUDGED[:14])) else "red"
    return "green" if outcome(shape) == PASSED else "amber"


ORIGINAL_UNCHECKED = tr("The part as it is could not be checked, so there is nothing to compare the new one with: {reason}")


# How many times its mean a crease of the skin counts with (shape_study_creases): (degrees it turns, times), straight lines between. ROW: above
# every hole, notch, corner and groove of flat faces that was measured against the round one (docs/fission180/parity/shape-optimization.md; the
# points are in the unit test). A face wider than WIDE times the thickness of the part there adds WIDER for each thickness more, WIDEST at most.
# ALONE: a corner with no other inside crease beside it, the worst of 48 of them, wide ones too.
ROW = ((30.0, 1.0), (45.0, 1.2), (60.0, 1.45), (72.0, 2.0))
WIDE, WIDER, WIDEST = 0.5, 0.75, 0.3
ALONE = ((30.0, 1.0), (45.0, 1.5), (60.0, 1.5), (75.0, 1.55), (90.0, 1.75))


def times(turn, wide=0.0, alone=False):
    """How many times its mean a crease counts with that turns `turn` degrees, its wider facet `wide` times the thickness."""
    def on(line):
        at = line[0][1]
        for (low, one), (high, two) in zip(line, line[1:]):
            if turn > low:
                at = one + (two - one) * min((turn - low) / (high - low), 1.0)
        return at

    row = on(ROW) + min(max(wide - WIDE, 0.0) * WIDER, WIDEST)
    return min(row, on(ALONE)) if alone else row


def _too_long(found, key, wanted):
    """True when the elements are too long at a crease of a load case that could still decide. key: "rough", near its highest stress, or
    at any crease that came near enough ("least"); "long", at the place whose mean is its number."""
    cases = [c for c in found.get("cases") or () if key in c] or [found]
    return any(c.get(key) and c.get("safety") is not None and c["safety"] < ROUGH * wanted for c in cases) or key == "rough" and _unseen(found, wanted)


def _unseen(found, wanted):
    """True when a crease anywhere has elements too long to see its stress and could come under what is asked: it shows less than SEEN
    times that."""
    return any(c.get("least") is not None and c["least"] < SEEN * wanted for c in found.get("cases") or ())


def near_limit(found, wanted, movement=0.0):
    """True when the size of the mesh could decide it: a pass with less than ONE_PASS times what is wanted."""
    if verdict(found, wanted, movement)[0] != GOOD:
        return False
    return found["safety"] < ONE_PASS * wanted or _too_long(found, "rough", wanted) or bool(movement and found.get("movement") and found["movement"] > 0.95 * movement)


MESHES = 3  # a narrow pass is checked on so many meshes at most, and on one more when nothing but _only_unseen() is left


def _worse(one, two, movement):
    """How many times weaker (or, with a limit on it, further moving) the body is on the finer mesh of two: at least 1."""
    moved = two["movement"] / one["movement"] if movement and one.get("movement") and two.get("movement") else 1.0
    return max(one["safety"] / two["safety"] if two["safety"] else math.inf, moved, 1.0)


def _pairs(answers):
    """[(the numbers on the last but one mesh, those on the last)], each load case by itself: one that falls with every mesh may hide
    behind a steady one that is lower (2.20 and 3.40, then 2.19 and 2.20)."""
    one, two = answers[-2], answers[-1]
    cases = [{c.get("id", k): c for k, c in enumerate(a.get("cases") or ()) if c.get("safety") is not None} for a in (one, two)]
    return [(one, two)] + [(cases[0][k], c) for k, c in cases[1].items() if k in cases[0]]


def _unsettled(answers, wanted, movement):
    """True when the last finer mesh made the body worse by more than what is left to the limit: one more such step and it fails."""
    if len(answers) < 2:
        return False
    return any(_failing(one, two, wanted, movement) for one, two in _pairs(answers))


def _failing(one, two, wanted, movement):
    left = min(two["safety"] / wanted, movement / two["movement"] if movement and two.get("movement") else math.inf)
    return left < _worse(one, two, movement)


def _only_unseen(answers, wanted, movement):
    """True when the body would pass but for creases with elements too long to see their stress."""
    if not answers or not _unseen(answers[-1], wanted):
        return False
    seen = dict(answers[-1], cases=[dict(c, least=None) for c in answers[-1].get("cases") or ()])
    return verdict(together(list(answers[:-1]) + [seen], wanted, movement), wanted, movement)[0] == GOOD


def _still_rough(answers, wanted, movement):
    """True when the finer mesh's elements are still too long for the crease whose mean is the number, and the pass is narrow for that
    (ROUGH). A held edge or a point of its own that has settled is no reason."""
    return len(answers) > 1 and verdict(answers[-1], wanted, movement)[0] == GOOD and _too_long(answers[-1], "long", wanted)


UNSEEN = tr("The check is settled at safety factor {safety} (wanted {wanted}), but a small inside corner elsewhere is still measured too coarsely to rule it out{reason}")
STILL_ROUGH = tr("The elements at the highest stress stayed too long for the small faces there.")


OVER_NODES = 200000  # no bigger mesh is solved
TOO_MANY = trn(
    "a mesh with small enough elements would be bigger than this check makes ({n} node at most).",
    "a mesh with small enough elements would be bigger than this check makes ({n} nodes at most).",
    OVER_NODES, n=typed_number.counted(OVER_NODES),
)
NO_ROOM = tr("this computer hasn't enough free memory for a finer look (it needs about {needed} GB, {free} GB are free). Close other programs and solve again.")
RAN_OUT = tr("this computer hasn't enough free memory to solve it (it ran out with a mesh of {count} nodes). Close other programs and solve again.")


def memory_for(nodes):
    """GB that a mesh of so many nodes takes: the solver (measured 2026-12-24: 1.6 at 85,000, 2.1 at 107,000, 2.6 and 3.5 at 159,000 and 165,000, 5.6 at
    260,000) and one more to read its results."""
    return 2.1 * (nodes / 107000.0) ** 1.2 + 1.0


def free_memory():
    """GB of the computer's memory that programs can still take, or None where nobody knows."""
    try:
        if os.name == "nt":
            import ctypes

            class Memory(ctypes.Structure):  # MEMORYSTATUSEX
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32), ("total", ctypes.c_uint64), ("free", ctypes.c_uint64),
                            ("rest", ctypes.c_uint64 * 5)]

            there = Memory(length=ctypes.sizeof(Memory))
            return there.free / 1e9 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(there)) else None
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024 / 1e9
    except Exception:
        pass
    return None


def once_more(answers, wanted, movement=0.0):
    """True when the body has to be checked on another, finer mesh before its answer counts: a narrow pass on one mesh, one that
    could still fail (_unsettled, _still_rough), or "between this and that" from elements that are too long. answers: the results of its checks so far, each on a finer mesh than the one before."""
    state = verdict(answers[-1], wanted, movement)[0] if answers else WEAK
    if len(answers) == 1 and state == UNKNOWN and _too_long(answers[0], "rough", wanted):
        return True  # ("somewhere between 1.80 and 2.53", from elements too long to say so: 1.54 on finer ones, 2026-12-24)
    if 1 < len(answers) < MESHES and state == UNKNOWN and only_by_a_bound(answers[-1], wanted, movement) and _too_long(answers[-1], "long", wanted):
        return True  # (the same on the second mesh, whose highest place is a new one: a bracket, 1.10, then 0.88 to 1.11)
    if not answers or len(answers) > MESHES or state != GOOD:
        return False
    if len(answers) == MESHES:  # (the only reason for a fourth: finer at those creases alone, shape_study_check.finer_mesh())
        return _only_unseen(answers, wanted, movement)
    return near_limit(answers[0], wanted, movement) if len(answers) == 1 else (
        _unsettled(answers, wanted, movement) or _still_rough(answers, wanted, movement) or _unseen(answers[-1], wanted))


def together(answers, wanted, movement=0.0, failed=None):
    """One answer of all checks of a body (once_more()): the lowest safety factor and the largest movement count, and it is said.
    failed: why the check that was still needed gave no answer (None: none was). Then, and when the body is still getting worse on the
    finest mesh by more than what is left, it is no pass: verdict() says so."""
    out = dict(min(answers, key=lambda a: a["safety"]))
    out["movement"] = max(a["movement"] for a in answers)
    for key in ("sharp", "own", "cut", "round"):
        out[key] = min((a[key] for a in answers if a.get(key)), key=lambda s: s["safety"], default=None)
    out["unjudged"] = answers[-1].get("unjudged")
    if len(answers) > 1:
        numbers = [shown(a["safety"], wanted) for a in answers]
        said = tr("The check was made twice: safety factor {first}, and {second} with a finer mesh. The lower one counts.", first=numbers[0], second=numbers[1]) if len(
            answers) == 2 else trn(
                "The check was made {n} time, each time with a finer mesh: safety factor {numbers} and {last}. The lowest one counts.",
                "The check was made {n} times, each time with a finer mesh: safety factor {numbers} and {last}. The lowest one counts.",
                len(answers), numbers=", ".join(numbers[:-1]), last=numbers[-1],
            )
        out["notes"] = [said] + list(out.get("notes") or [])
    if len(answers) > 1 and _only_unseen(answers, wanted, movement):
        out["unseen"], out["once"] = True, failed or ""
    elif failed is not None:
        out["once"] = failed
    elif _unsettled(answers, wanted, movement):
        steps = [_worse(one, two, movement) for one, two in _pairs(answers) if _failing(one, two, wanted, movement)]
        out["rising"] = fmt(100.0 * (max(steps) - 1.0), 2)
    elif _still_rough(answers, wanted, movement):
        out["once"] = STILL_ROUGH
    return out


WORDS = ("notes",)  # of a check's answer: made anew from the numbers, or kept by who shows them


def kept(answer):
    """A check's answer as a file keeps it (plain numbers, texts, lists), so that together() and verdict() can judge it again by other
    limits. All of it but WORDS: a list of what is needed forgot the sharp corners, and 2.6 of 2 at one became a pass with the next
    change of a limit (2026-12-24)."""
    def plain(value):
        if isinstance(value, dict):
            return {str(k): plain(v) for k, v in value.items()}
        if value is None or isinstance(value, (bool, int, float, str)):
            return value
        if hasattr(value, "tolist"):  # (NumPy's numbers and rows)
            return plain(value.tolist())
        try:
            return [plain(v) for v in value]
        except TypeError:
            return str(value)

    return plain({k: v for k, v in answer.items() if k not in WORDS})


MUCH = 1.5  # times the safety factor asked for: a part that strong could be lighter


def between(tried, part, found, wanted, movement=0.0):
    """The advice (advice()) when the same study was solved with other weights before: a weight between a part that is too weak and one
    that is stronger than it has to be, or None. tried: [{"part" 0..1, "safety", "movement"}]; part, found: the new body."""
    def spare(row):
        """How many times stronger, and stiffer, than asked: the smaller."""
        far = movement / row["movement"] if movement and row.get("movement") else math.inf
        return min(row["safety"] / wanted, far)

    if not (found or {}).get("safety"):
        return None
    rows = [dict(found, part=part)] + [t for t in tried if t.get("safety")]
    weak, good = [r for r in rows if spare(r) < 1.0], [r for r in rows if spare(r) >= 1.0]
    if not weak or not good:
        return None
    low, high = max(weak, key=lambda r: r["part"]), min(good, key=lambda r: r["part"])
    if rows[0] is not low and rows[0] is not high or spare(high) < MUCH:
        return None
    percent = 5 * math.ceil((low["part"] + (1.1 - spare(low)) / (spare(high) - spare(low)) * (high["part"] - low["part"])) * 20.0 - 1e-6)
    if not low["part"] * 100.0 + 2.0 < percent < high["part"] * 100.0 - 2.0:
        return None
    return {"percent": percent, "text": tr("Try {percent} % of the weight: {less} % was too little, {more} % is stronger than it has to be.",
        percent="%d" % (percent,), less=fmt(low["part"] * 100.0, 2), more=fmt(high["part"] * 100.0, 2))}


def _apart(found, estimate, key, most):
    new, old = (found or {}).get(key), (estimate or {}).get(key)
    return bool(new and old and new > 0 and old > 0 and max(new / old, old / new) > most)


def damaged(found, estimate):
    """True when the body moves very differently from the shape it was made of: then it is not that shape."""
    return _apart(found, estimate, "movement", MOVEMENT_APART)


def _place(at):
    return " " + tr("(at {place} mm)", place=", ".join(fmt(v, 3) for v in at)) if at else ""


FILLET = tr("the stress there has no final value, every finer mesh finds a higher one. A fillet there makes the part stronger and gives a number to rely on.")


CUT_FILLET = tr("the stress there has no final value, every finer mesh finds a higher one. The part cannot fill that corner by itself: put a fillet on " \
    "the body to be kept free.")


MET_FILLET = tr("the stress there has no final value, every finer mesh finds a higher one. Let more material stay, or put a fillet on that corner " \
    "of the new body and check it again.")


def not_twice(notes, text):
    """The notes without what the text says already of a sharp corner."""
    return [n for n in notes if not any(said in n and said in text for said in (FILLET, CUT_FILLET, MET_FILLET))]


def at_cut(result):
    """[the note] about a sharp corner that a limit cut into the part, when it works about as hard as the place that decides."""
    cut = result.get("cut")
    if any(c.get("cut") and c["safety"] == result.get("safety") for c in result.get("cases") or ()):
        return []  # (at_crease() says it)
    if not cut or not result.get("safety") or cut["safety"] > ROUGH * result["safety"]:
        return []
    return [tr("A sharp inside corner{at} was cut into the part by a body to be kept free or by the edge of the space: {reason}", at=_place(cut["at"]), reason=CUT_FILLET)]


def at_met(result):
    """[the note] about a sharp corner between the new skin and a round face, when it works about as hard as the place that decides."""
    met = result.get("round")
    if not met or not result.get("safety") or met["safety"] > ROUGH * result["safety"]:
        return []
    return [tr("The new skin runs into a round face in a sharp inside corner{at}: {reason}", at=_place(met["at"]), reason=MET_FILLET)]


def at_corner(at):
    return tr("The highest stress is at a sharp inside corner of the part itself{at}: {reason}", at=_place(at), reason=FILLET)


def at_crease(result):
    """[sentence] when the number that counts comes from a crease between two flat faces of the new skin (shape_study_creases)."""
    top = next((c for c in result.get("cases") or () if c.get("peak") and c["safety"] == result.get("safety")), None)
    if top is None or result["safety"] >= core.SAFETY_CAP:
        return []
    if top.get("cut"):
        return [tr("The highest stress is in a sharp inside corner{at} that a body to be kept free, or the edge of the space, cut into the part: {reason}",
            at=_place(top["at"]), reason=CUT_FILLET)]
    if top.get("open"):
        return [tr("The highest stress{at} has no settled value: {reason}. So it counts with a careful number, {stress} MPa. A fillet there helps.",
            at=_place(top["at"]), reason=known_words(top["open"]), stress=fmt(top["stress"], 3))]
    return [tr("The highest stress is in a crease between two flat faces of the new skin{at}. One point there says {peak} MPa, but the finer the mesh, the higher that number: the shape is rounder than its flat faces. So the mean "
            "around that place counts, {stress} MPa. That is cautious: up to a quarter too high.", at=_place(top["at"]), peak=fmt(top["peak"], 3), stress=fmt(top["stress"], 3))]


def at_rims(rims, result, wanted=None):
    """[sentence] about the edges of what is held (shape_study_check.judged()["rims"]) where the safety factor there is lower than
    the one that counts, or could not be judged. result: the numbers that count."""
    lowest = result.get("safety")
    if lowest is None or not rims:
        return []
    worst = min(rims, key=lambda r: r["safety"])
    item, at = worst["label"], _place(worst["at"])
    if worst["share"] == 1.0:
        if worst["times"] or worst["safety"] > lowest * (1.0 + 1e-9) or lowest >= core.SAFETY_CAP:
            return []  # (it settled: a number like any other)
        return [tr("Right at the edge of what {item} holds{at} the stress is highest. It could not be compared with a second mesh, so it counts.", item=item, at=at)]
    if worst["safety"] >= 0.98 * lowest:
        return []
    counts, further = shown(lowest, wanted), worst["coarser"] > 1.01
    if worst["share"] == 0:
        so = (tr("So this edge is counted with up to a tenth on top of the highest stress beside it (further away than usual: the held edges are too long for finer elements): {safety}.", safety=counts)
              if further else tr("So this edge is counted with up to a tenth on top of the highest stress beside it: {safety}.", safety=counts))
    else:
        so = (tr("So this edge is counted only partly (further away than usual: the held edges are too long for finer elements): {safety}.", safety=counts)
              if further else tr("So this edge is counted only partly: {safety}.", safety=counts))
    return [tjoin(" ", [
        tr("Right at the edge of what {item} holds{at} the calculated safety factor is {safety}, but that number depends on the mesh: a real bolt or wall gives a little, the "
           "calculated one does not.", item=item, at=at, safety=shown(worst["safety"], wanted)),
        so, tr("Check the bolt and what it presses on separately.")])]


def disagree(found, estimate, corner=False):
    """A sentence when the check of the body and the estimate on the cubes do not tell the same story ("" when they do). The
    movement comes from the whole body: more than MOVEMENT_APART times apart, the body is not the shape that was worked out.
    The safety factor comes from one place: more than SAFETY_APART times apart with the same movement, that place is a sharp
    corner or a narrow spot the cubes are too big to see (corner: it is a sharp inside corner of the original). The careful bound of
    a crease is not in the estimate: the number without it is compared (0.93, without it 1.83, estimated 2.14, 2026-12-24)."""
    if damaged(found, estimate):
        return (tr("The check does not agree with the estimate the shape was worked out by (movement {found} mm, estimated {estimate} mm). Do not "
                "rely on this body: a rib may be nearly cut through.", found=fmt(found["movement"], 3), estimate=fmt(estimate["movement"], 3)))
    if (estimate or {}).get("safety"):  # (the check stops counting at 15)
        estimate = dict(estimate, safety=min(estimate["safety"], core.SAFETY_CAP))
    if found and found.get("safety"):
        found = dict(found, safety=max(found["safety"], found.get("surely") or 0.0))
    if not _apart(found, estimate, "safety", SAFETY_APART):
        return ""
    at = found.get("at")
    if found["safety"] > estimate["safety"]:
        return tr("The check finds the body stronger than estimated: safety factor {found}, estimated {estimate}. The check counts.", 
            found=fmt(found["safety"], 3), estimate=fmt(estimate["safety"], 3))
    numbers = {"found": fmt(found["safety"], 3), "estimate": fmt(estimate["safety"], 3)}
    if corner:
        return tr("The body as a whole is as stiff as worked out. The highest stress (safety factor {found}, estimated {estimate}) is at a sharp inside corner of the part itself{at}: {reason}",
                  at=_place(at), reason=FILLET, **numbers)
    return tr("The body as a whole is as stiff as worked out, but one small place{at} works much harder than estimated (safety factor {found}, estimated {estimate}). The check counts.",
              at=_place(at), **numbers)


def too_thin(thinnest, at, wanted):
    """A sentence when the body's thinnest place is much thinner than the ribs asked for or promised by the dialog."""
    if not thinnest or not wanted or thinnest >= 0.6 * wanted:
        return ""
    return tr("The thinnest place is only {thickness} mm (at {place} mm), the ribs were to be {wanted} mm: too little weight for cubes this big.",
        thickness=fmt(thinnest, 2), place=", ".join(fmt(v, 3) for v in at), wanted=fmt(wanted, 2))


def finer(opts):
    """The next finer detail, None when there is none (or the size of the cubes was given)."""
    names = list(DETAILS)
    at = names.index(opts["detail"])
    return names[at + 1] if at + 1 < len(names) and not opts["cube"] else None


def heavier(part, safety, wanted):
    """The percentage to try next when a body of `part` (0..1 of the first weight) came out at `safety`: the stress falls
    about as the material grows, with a tenth more to be sure; a multiple of 5, at most 100, at least 5 more."""
    if not safety or safety <= 0:
        factor = 2.0
    else:
        factor = min(max(wanted / safety, 1.0) * 1.1, 4.0)
    percent = part * 100.0
    return int(min(max(math.ceil(percent * factor / 5.0) * 5, math.ceil((percent + 5.0) / 5.0) * 5), 100))


def advice(part, found, original, wanted, goal="stiff", detail=None, movement=0.0):
    """What to do about a body that is too weak or (movement: mm, the most it may) moves too far: {"percent": to try (as the stiffest part at that weight), "text"}; with `detail` (the
    check and the estimate disagree) {"detail": to try, "text"}."""
    safety = (found or {}).get("safety")
    whole = (original or {}).get("safety")
    if whole is not None and whole < wanted:
        return {
            "percent": None,
            "text": tr("The part is too weak as it is (safety factor {safety}, wanted {wanted}): taking material away cannot help. Use a "
            "stronger material, make the part bigger, or ask for less.", safety=fmt(whole, 2), wanted=fmt(wanted, 3)),
        }
    moved, still = (found or {}).get("movement"), (original or {}).get("movement")
    far = bool(movement and moved and moved > movement)
    if far and still and still > movement:
        return {
            "percent": None,
            "text": tr("The part moves too far as it is ({moved} mm, allowed {movement} mm): make it bigger, use a stiffer material, or allow more "
            "movement.", moved=fmt(still, 3), movement=fmt(movement, 3)),
        }
    if detail:
        return {"percent": None, "detail": detail, "text": tr("Try again with Detail: {detail}.", detail=DETAIL_WORDS[detail])}

    def enough(have, want, all_):
        """The percentage for a strength (or 1 / movement): `have` now, `want`ed, `all_` with the whole part."""
        out = heavier(part, have, want)
        if out >= 100 and all_ and have and all_ > want > have:
            # (the rule of thumb runs past the whole part, but that is better than wanted: the way between the two known)
            out = 5 * math.ceil((part + (1.0 - part) * (want - have) / (all_ - have)) * 20.0 - 1e-6)
        return out

    percent = enough(safety, wanted, whole) if not far or (safety or wanted) < wanted else 0
    if far:
        percent = max(percent, enough(1.0 / moved, 1.0 / movement, 1.0 / still if still else 0.0))
    if percent >= 100:
        return {"percent": None, "text": tr("There is next to nothing to take away here: the part needs almost all its material.")}
    text = (tr("Try again with {percent} % of the weight.", percent="%d" % percent) if goal == "stiff"
            else tr("Try the stiffest part at {percent} % of the weight instead.", percent="%d" % percent))
    return {"percent": percent, "text": text}


# -- "Lightest": shapes until the check says one is strong enough
TRIES, SURE_TRIES = 5, 3  # so many at most; after SURE_TRIES only while little is missing (LITTLE)
EXTRA = (1.05, 1.1, 1.2, 1.2)  # times more than what was missing, for the second try, the third ...: every new shape has other facets,
HEAVY, GAP, GAP_TRIES = 1.5, 0.05, 2  # one that holds with more to spare, and that much of the whole heavier than one that does not, is no end:
# so many more tries between the two (2026-12-24: 27.9 % just missed, 39.4 % had 2.3 times what was asked, and that was it)
LITTLE = 0.8  # so its number jumps by more than 5 % (2026-12-24: 1.88 of 2 on the third)


def missed(found, original, opts):
    """(times too weak, times too far) of a body by its check; 0 where it is well or no shape could do it."""
    new, whole, weak, far = found or {}, original or {}, 0.0, 0.0
    wanted, movement = opts["safety"], opts["movement"]
    if new.get("safety") and (whole.get("safety") or 1e9) > wanted > new["safety"]:
        weak = wanted / new["safety"]
    elif new.get("rising"):  # (no pass either: as much stronger as it could still lose)
        weak = 1.0 + float(new["rising"]) / 100.0
    elif new.get("once") is not None:  # (nobody could check this shape on a finer mesh: another one)
        weak = 1.0
    if movement and new.get("movement") and (whole.get("movement") or 1e9) < movement < new["movement"]:
        far = new["movement"] / movement
    return weak, far


def _spare(found, opts):
    """How many times stronger, and stiffer, than asked: the smaller. 0 without an answer."""
    if not (found or {}).get("safety"):
        return 0.0
    moved = found.get("movement")
    return min(found["safety"] / opts["safety"], opts["movement"] / moved if opts["movement"] and moved else math.inf)


def next_try(rows, original, opts):
    """(times stronger, times stiffer) to ask the engine for than the last time, or None: no other try. rows: [{"part", "found", "asked",
    "allowed"}], the tries so far with their checks and what the engine was asked for; "same": its body was the one of an earlier try."""
    found = rows[-1]["found"]
    if len(rows) > 1 and rows[-1].get("same") and (rows[-2].get("same") or any(strong(r["found"], opts) for r in rows)):
        return None  # (another number between the same two, or a much stronger part asked for twice, gives the same body again)
    if any(strong(r["found"], opts) for r in rows):
        return _between(rows, opts)
    weak, far = missed(found, original, opts)
    if len(rows) >= TRIES or not (weak or far):
        return None
    if len(rows) >= SURE_TRIES and max(_spare(r["found"], opts) for r in rows) < LITTLE and not only_by_a_bound(found, opts["safety"], opts["movement"]):
        return None
    extra = EXTRA[0 if only_by_a_bound(found, opts["safety"], opts["movement"]) else len(rows) - 1]  # (it only misses its careful margin)
    return weak * extra if weak else 1.0, far * extra if far else 1.0


def strong(found, opts):
    return verdict(found, opts["safety"], opts["movement"])[0] == GOOD


def _between(rows, opts):
    """next_try() once a try holds: between it and the heaviest lighter one that does not, nearer to the one that is nearer to the limit."""
    good = [strong(r["found"], opts) for r in rows]
    best = rows[best_try(rows, opts)]
    weak = max((r for r, well in zip(rows, good) if not well and r["part"] < best["part"]), key=lambda r: r["part"], default=None)
    if weak is None or len(rows) - good.index(True) > GAP_TRIES or _spare(best["found"], opts) <= HEAVY or best["part"] - weak["part"] <= GAP:
        return None
    low, high = max(_spare(weak["found"], opts), 0.1), _spare(best["found"], opts)
    way = min(max(math.log(EXTRA[0] / low) / math.log(high / low), 0.25), 0.6) if low < EXTRA[0] else 0.25
    asked, allowed = (weak[key] * (best[key] / weak[key]) ** way if weak[key] else 0.0 for key in ("asked", "allowed"))  # (allowed: 0 = no limit)
    return asked / rows[-1]["asked"], rows[-1]["allowed"] / allowed if allowed else 1.0


def best_try(rows, opts):
    """The number of the try to keep: the lightest that is strong enough, otherwise the one that is nearest to it."""
    def rank(k):
        found = rows[k]["found"]
        good = strong(found, opts)
        return good, -rows[k]["part"] if good else _spare(found, opts)

    return max(range(len(rows)), key=rank)


def said_of(found):
    """Its safety factor in words, for the log."""
    sure = found.get("surely")
    if not found.get("safety"):
        return "unknown"
    return fmt(found["safety"], 3) + (" (%s without its careful bound)" % fmt(sure, 3) if sure and sure > found["safety"] * 1.001 else "")  # no-tr


def none_enough(tries, part, found, original, opts):
    """What most likely does when none of the tries was strong enough."""
    left = min(_spare(found, opts), 1.0) or 1.0
    percent = heavier(part, left * opts["safety"], opts["safety"])
    typed = math.ceil(opts["safety"] / left * 11.0 - 1e-9) / 10.0
    ways = [tr("the stiffest part at {percent} % of the weight", percent="%d" % (percent),)] if percent < 100 else []
    if left >= LITTLE and typed <= core.SAFETY_CAP and typed < ((original or {}).get("safety") or math.inf):
        ways.append(tr("a safety factor of {safety} typed in Shape Criteria", safety=fmt(typed, 3)))
    said = tr("This is the best of {count} tries.", count="%d" % (tries,))
    if not ways:
        return said
    return tjoin(" ", [said, tr("Most likely enough: {way}.", way=core.either(ways))])


def compare(original, target, new):
    """[(row, original, target, new)] numbers of the table: weight kg, share, safety factor, movement mm."""
    def of(d, key):
        return (d or {}).get(key)

    whole = of(original, "mass")
    rows = [("weight", whole, of(target, "mass"), of(new, "mass"))]
    share_of = (lambda m: m / whole * 100.0 if whole and m is not None else None)
    rows.append(("share", 100.0 if whole else None, share_of(of(target, "mass")), share_of(of(new, "mass"))))
    rows.append(("safety", of(original, "safety"), of(target, "safety"), of(new, "safety")))
    rows.append(("movement", of(original, "movement"), of(target, "movement") or None, of(new, "movement")))
    return rows


# -- keeping a grid of densities in the file ------------------------------------------------------------
def pack(density):
    """A density (0..1, nx x ny x nz) as text: a byte each, zipped."""
    import base64
    import zlib

    import numpy as np

    data = np.clip(np.rint(np.asarray(density, float) * 255.0), 0, 255).astype(np.uint8)
    return base64.b64encode(zlib.compress(data.tobytes(), 6)).decode("ascii")


def unpack(text, shape):
    import base64
    import zlib

    import numpy as np

    data = np.frombuffer(zlib.decompress(base64.b64decode(text)), np.uint8)
    return data.reshape(shape).astype(np.float32) / 255.0


GRAIN = 1e-4  # mm: a surface is kept on a raster this fine


def pack_mesh(points, triangles, stress=None):
    """A closed surface with a number at each point (MPa) as text."""
    import base64
    import zlib

    import numpy as np

    p = np.asarray(points, float).reshape(-1, 3)
    t = np.asarray(triangles, np.int64).reshape(-1, 3)
    values = np.zeros(len(p), np.float32) if stress is None else np.asarray(stress, np.float32)
    whole = np.round(p / GRAIN).astype(np.int64)
    first = whole.min(axis=0) if len(p) else np.zeros(3, np.int64)
    head = json.dumps({"p": len(p), "t": len(t), "o": first.tolist()}).encode()
    raw = b"".join(_planes(np.diff(a, prepend=0)) for a in list((whole - first).T) + list(t.T))
    raw += values.astype("<f2").tobytes()
    return "1:" + base64.b64encode(zlib.compress(head + b"\n" + raw, 6)).decode("ascii")


def _planes(values):
    """Whole numbers as four rows of bytes: small ones compress well."""
    import numpy as np

    v = values.astype("<i4")
    return ((v << 1) ^ (v >> 31)).astype("<u4").view(np.uint8).reshape(-1, 4).T.tobytes()


def unpack_mesh(text):
    """(points, triangles, stress) of pack_mesh's text; SimulationError when it is damaged."""
    import base64
    import zlib

    import numpy as np

    try:
        head, _, raw = zlib.decompress(base64.b64decode(text.partition(":")[2])).partition(b"\n")
        head = json.loads(head)
        n, m, at, columns = int(head["p"]), int(head["t"]), 0, []
        for count in (n, n, n, m, m, m):
            v = np.frombuffer(raw, np.uint8, 4 * count, at).reshape(4, count).T.copy().view("<u4").reshape(-1).astype(np.int64)
            columns.append(np.cumsum((v >> 1) ^ -(v & 1)))
            at += 4 * count
        points = (np.stack(columns[:3], axis=1) + np.asarray(head["o"])) * GRAIN
        return points, np.stack(columns[3:], axis=1), np.frombuffer(raw, "<f2", n, at).astype(np.float32)
    except Exception as exc:
        raise SimulationError(tr("The kept shape is damaged ({error}): solve again.", error=exc))


def at_points(grid, values, points):
    """The value of the cell with material nearest to each point (a surface point lies between cells)."""
    import numpy as np
    from scipy.spatial import cKDTree

    if values is None:
        return np.zeros(len(points), np.float32)
    cells = np.argwhere(np.asarray(values) > 0)
    if not len(cells):
        return np.zeros(len(points), np.float32)
    _d, nearest = cKDTree(grid.origin + grid.step * (cells + 0.5)).query(points)
    return np.asarray(values)[tuple(cells[nearest].T)].astype(np.float32)


# -- what the simulation's shared code asks (simulation_own.py) -------------------------------------------
FAMILIES = {CATEGORY: tr("Preserve Region is for a Shape Optimization study (New Simulation Study).")}
GROUPS = ("sim_shape", "simr_shape")
NO_ROWS = ("sim_contacts", "sim_mesh")
NO_GROUPS = ("sim_contacts", "simr_tools", "simr_deformation", "simr_display", "simr_inspect")
COMMANDS = {
    name: tr("For a Shape Optimization study (New Simulation Study).")
    for name in ("Fission180_SimPreserveRegion", "Fission180_SimShapeSymmetry", "Fission180_SimShapeCriteria",
                 "Fission180_SimShapeCreate", "Fission180_SimShapeCreateMesh")
}
_NOT_HERE = {
    "ThermalLoads": tr("A shape is worked out for forces, not for heat."),
    "BoltConnector": tr("Connectors join bodies, and a shape is worked out for one."),
    "RigidConnector": tr("Connectors join bodies, and a shape is worked out for one."),
    "AngularLoad": tr("A turning part loads itself by where its material is, which is not worked out yet."),
    "PointMassAuto": tr("Point masses are not worked out yet: use a Remote Force of their weight."),
    "PointMassManual": tr("Point masses are not worked out yet: use a Remote Force of their weight."),
    "AutoContacts": tr("One body: nothing touches."),
    "ManualContacts": tr("One body: nothing touches."),
    "ContactManager": tr("One body: nothing touches."),
    "LocalMesh": tr("This study has a grid of cubes: how fine is in Shape Criteria."),
    "GenerateMesh": tr("This study makes its own grid when it solves: use Solve."),
    "ShowMesh": tr("This study has a grid of cubes, not a mesh."),
    "SolveConfigurations": tr("Not for a Shape Optimization study yet: activate one configuration at a time and solve."),
    "Simplify": tr("The shape is worked out for the part as it is."),
    "Primitives": tr("The shape is worked out for the part as it is."),
    "ReplacePrimitives": tr("The shape is worked out for the part as it is."),
}


def refuses(command):
    """Why a SETUP command ("Fission180_SimLoads") is greyed in a Shape Optimization study."""
    return _NOT_HERE.get(str(command).replace("Fission180_Sim", "", 1), "")


def refused_item(category, family, item=""):
    if family == "thermal":
        return _NOT_HERE["ThermalLoads"]
    return ""


def no_adaptive(over_time=False):
    return tr("A Shape Optimization study makes the mesh of its check finer by itself where the stress decides.")


def next_step(held, pushed, heated=False):
    if not held:
        return tr("Next: CONSTRAINTS, to click where the part is held.")
    if not pushed:
        return tr("Next: LOADS, to click where it is pushed or pulled.")
    return tr("Next: Shape Criteria, for the weight you want, and Preserve Region for what must stay. Then SOLVE.")


def no_rigid():
    return tr("Every part of a Shape Optimization has to be held.")


def results_of():
    return ()


def default_result():
    return ""


_STATES = {GOOD: "above", WEAK: "below", UNKNOWN: "doubt"}


def _state(shape):
    return "meets" if tone(shape) == "amber" else _STATES[shape["state"]]  # (amber where this workspace shows it)


def headline(done):
    """(state, headline, [sentences]) of a solved study (as simulation_studies_core.headline)."""
    shape = done.get("shape") or {}
    if not shape:
        return "none", "", []
    new, old = (weight_text(shape[k]["mass"], shape.get("imperial", False)) for k in ("new", "original"))
    part = tr("The new body has {percent} % of the weight ({new} of {old}).", percent=fmt(shape["part"] * 100.0, 3), new=new, old=old)
    rest = [part] + ([known_words(shape["advice"]["text"])] if shape.get("advice") else [])
    return _state(shape), known_words(shape["text"]), rest


def short_headline(done):
    shape = done.get("shape") or {}
    if not shape:
        return "none", ""
    safety = shape["new"].get("safety")
    percent = fmt(shape["part"] * 100.0, 3)
    if safety is None:
        return _state(shape), tr("{percent} % of the weight, not checked", percent=percent)
    text = {
        PASSED: tr("{percent} % of the weight, safety factor {safety}"),
        POOR: tr("{percent} % of the weight, safety factor {safety}, but a poor shape"),
        NOT_ASKED: tr("{percent} % of the weight, safety factor {safety}, but not all that was asked"),
        TOO_WEAK: tr("{percent} % of the weight, safety factor {safety}: too weak"),
        MOVES: tr("{percent} % of the weight, safety factor {safety}, but it moves too far"),
        NOT_KNOWN: tr("{percent} % of the weight, safety factor {safety}: do not rely on it yet"),
    }[outcome(shape)]
    return _state(shape), fill(text, percent=percent, safety=shown(safety, shape.get("wanted")))


# -- a weight as people read it --------------------------------------------------------------------------
def weight_unit(kg, imperial=False):
    if imperial:
        return "lb" if kg >= 0.45359237 else "oz"
    return "kg" if kg >= 1.0 else "g"


_NUMBER = r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?"
_LENGTHS = re.compile(r"(%s(?:(?:, | and )%s)*) mm\b" % (_NUMBER, _NUMBER))


def in_units(text, unit, factor):
    """`text` with its lengths ("20 mm", "5, 3.3 mm") in the design's unit; `factor`: mm in one of it."""
    text = known_words(text)
    if not text or factor == 1.0:
        return text

    def changed(m):
        return "%s %s" % (re.sub(_NUMBER, lambda n: fmt(float(n[0]) / factor, 3), m[1]), unit)

    new = _LENGTHS.sub(changed, text)
    if not isinstance(text, Text):
        return new

    def shown():
        """The same numbers in the translation, whatever stands between them there."""
        out = text.shown
        for m in _LENGTHS.finditer(text.english):
            between = r"(\D{1,8}?)".join(re.escape(n) for n in re.findall(_NUMBER, m[1]))
            out = re.sub(r"(?<![\d.])%s(\s?)mm\b" % between, lambda one: re.sub(
                _NUMBER, lambda n: fmt(float(n[0]) / factor, 3), one[0][:-2]) + unit, out, count=1)
        return out

    return Text(new, shown)


def hollow(count):
    """The note for `count` closed hollows in the new body, "" for none."""
    if not count:
        return ""
    return trn("There is a closed hollow inside the part: a mill cannot reach it, and a resin or powder printer leaves its material in it. A smaller weight "
               "or a finer Detail often opens it.",
               "There are {n} closed hollows inside the part: a mill cannot reach them, and a resin or powder printer leaves its material in them. A smaller weight "
               "or a finer Detail often opens them.", count)


def weight_text(kg, imperial=False, digits=3):
    if kg is None:
        return "-"
    unit = weight_unit(kg, imperial)
    return "%s %s" % (fmt(kg / {"kg": 1.0, "g": 1e-3, "lb": 0.45359237, "oz": 0.028349523125}[unit], digits), unit)


# -- drawing -------------------------------------------------------------------------------------------
def skin(density, solid_from=0.5):
    """((n, 3) corner indices of the grid, (m, 4) quads) of the outside of the cells with material, seen from outside
    counter-clockwise: the shape while it is worked out."""
    import numpy as np

    on = np.pad(np.asarray(density) >= solid_from, 1)
    n = np.array(on.shape) - 1  # corners in each direction, the padding's inside ones
    quads = []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        low = np.take(on, range(0, on.shape[axis] - 1), axis)
        high = np.take(on, range(1, on.shape[axis]), axis)
        for wall, flip in ((low & ~high, False), (~low & high, True)):
            cells = np.argwhere(wall)
            if not len(cells):
                continue
            cells[:, axis] += 1  # (the wall between a cell and the next)
            corners = []
            for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                c = cells.copy()
                c[:, u] += du
                c[:, v] += dv
                corners.append((c[:, 0] * (n[1] + 1) + c[:, 1]) * (n[2] + 1) + c[:, 2])
            quads.append(np.stack(corners[::-1] if flip else corners, axis=1))
    if not quads:
        return np.zeros((0, 3), int), np.zeros((0, 4), int)
    used, back = np.unique(np.concatenate(quads), return_inverse=True)
    k = used % (n[2] + 1)
    rest = used // (n[2] + 1)
    corners = np.stack([rest // (n[1] + 1), rest % (n[1] + 1), k], axis=1) - 1
    return corners, back.reshape(-1, 4)
