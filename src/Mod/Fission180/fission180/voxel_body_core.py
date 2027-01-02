# SPDX-License-Identifier: LGPL-2.1-or-later
"""From cubes back to a body: a density per cube (Shape Optimization, Generative Design) as one smooth, closed mesh that
can be printed. No FreeCAD, no Qt: NumPy and SciPy (BSD; the callers are grey without it). The plan:
docs/fission180/dev/briefs/next-common.md. Tests: unit/test_voxel_body_core.py, headless/voxel_body_check.py.

How:

1. **The skin of what the solver kept** (where the density goes through a half) becomes a distance: how deep each cube's
   middle lies in the material, less than 0 outside it. Cubes the solver had no say in (outside the original body,
   inside a volume kept) take over what the nearest one it decided about says, so the material runs on past the
   original's faces instead of stopping on their steps.
2. **No stairs.** Cubes give steps, on a slanted face very long ones that no blurring takes out. So the smoothest field is
   looked for (the least bent one: the thin plate's energy) that stays within `smooth` of a cube of the first one
   everywhere. A slanted face's steps are half a cube off the plane between them: the plane fits. A thin rib cannot
   go, since its middle has to stay well inside. (The idea of a smoothest surface within bounds: V. Lempitsky, "Surface
   extraction from binary volumes with higher-order smoothness", CVPR 2010; the solver is Beck and Teboulle's fast
   projected gradient, 2009. Both written from the formulas.)
3. **The surface** of that field (lattice_core.Marcher: closed, no triangle through another), a little farther out or in
   so that the volume comes right, with as few triangles as it needs.
4. **The original's own faces.** The free surface runs past the original's faces, so what the two have in common
   (mesh_boolean_core: exact) has the original's faces, holes and sharp edges as they were, and the free surface
   between them. Volumes to keep are joined the same way. Nothing is fitted, so nothing is off there.
5. Loose crumbs go, needles are tidied away, and what came out is measured (`facts`)."""

import copy
import math

import numpy as np

from . import lattice_core, mesh_boolean_core, mesh_distance_core, mesh_region_core, voxelize_core
from .voxel_core import Grid, Stopped, VoxelError
from .i18n import tr, trn

SMOOTH = 0.5  # of a cube: how far the surface may go from the cubes' own to become smooth
PAST = 2.0  # cubes: how far the free surface goes on outside the original
ROOM = 1.5  # cubes: holes less than about 2 (PAST + ROOM) wide are filled out there
PAD = 4  # empty cubes round the grid, for the material to run past the body
ROUNDS = 300  # of the smoothing
THIN = 0.6  # of a rib's half width: how much of it may go at most
MATTERS = 0.03  # of the volume asked for: a body off by more says so (it said "1.68e+04 mm3 of 1.663e+04 mm3", 2026-12-24)
OFF = "The body came out with "  # no-tr (that note's beginning: generative.py says it in grams)
WITHIN = 0.003  # of the volume asked for: near enough to stop looking
SLIM = 0.25  # cubes: what a rib of up to two cubes may lose on each side
FAR = 4.0  # cubes: how far the surface moves in or out at most to meet the volume asked for
OPEN = 1.2  # cubes: half the width that an opening keeps when the body is made thicker (a narrower one keeps what it has), if the volume allows
REACH = 0.6  # cubes: how far past a ball in the material a cube may lie and still count to it (the steps of the cubes)
HOLD = 1.3  # cubes: how thick the material under a kept face is at least
SHALLOW = 0.25  # cubes: how far a calmer surface may be pushed in for the weight asked for (then it stays heavier, and says so)
EASED = 2.5  # cubes: how far round a place where facets go through one another the surface is rounded (Work.eased)
FILLET = 0.0  # cubes: inside corners of the free surface are filled up to this radius
SLANT = 0.04  # of that radius: how far behind a kept face the ball is that a filling follows
BUBBLE = 8  # cubes: a closed space in the material smaller than this is filled
FINE = 2.0**-17  # mm: the free surface's corners lie on multiples of this (keeps the exact cutting's numbers short)


def body(grid, density, inside, keep=(), volume=None, smooth=SMOOTH, known=None, faces=None, progress=None, rule=None):
    """(points, triangles, facts): the material of `density` (cubes of `grid`, 0..1, solid from 0.5 on) as one closed
    mesh.

    inside    (points, triangles): the original body, closed. Nothing sticks out of it but `keep`'s volumes
    keep      [(points, triangles), ...]: open: faces of the original that stay as they are; closed: volumes that are
              part of the body whatever the density says
    volume    mm3 the body shall have (within 1 %); None: what the density adds up to
    smooth    0..1 of a cube: how far the surface may leave the cubes' to be smooth (0: hardly, stairs show)
    known     bool cubes: the ones the density was worked out for (problem.solid); None: at least half in the original
    faces     about how many triangles the free surface may have; None: as many as it needs to be within 0.03 cubes
    progress  progress(fraction, words); it gives False to stop (Stopped is raised)
    rule      a way of making that must hold for the final surface: rule.apply(depth, grid, pad, held) -> depth. depth:
              cubes, how deep each cube's middle lies in the material, with `pad` cubes more on every side, already moved
              for the volume (so the volume is met with the rule in force); held: the kept volumes' share of the same cubes

    facts: see `measure`, and: asked (volume), pieces, dropped (mm3 of loose pieces left out), keep_deviation (mm),
    shift (mm: how far the surface was moved for the volume), notes [sentence, ...]."""
    work = Work(grid, density, inside, keep, smooth, known, faces, progress, rule)
    return work.run(volume)


class Work:
    """One body being made (`body`). After `run`: `free` (points in cubes, triangles) is the free surface before it was
    cut to the original, for voxel_solid's coarser one."""

    def __init__(self, grid, density, inside, keep, smooth, known, faces, progress, rule=None):
        self.grid, self.step = grid, grid.step
        self.rule = rule
        self.tell = progress
        self.older = False  # (the opening rule voxel_solid tries where the usual one gives no good solid)
        self.smoothed = None
        self.faces = faces
        density = np.asarray(density, dtype=float)
        if density.shape != grid.shape:
            raise VoxelError(tr("The density does not fit the grid."))
        self.inside = _closed(*inside, "original")
        self.patches, self.volumes = [], []
        for points, triangles in keep or ():
            p, f = _whole(points, triangles)
            if len(f):
                (self.volumes if mesh_boolean_core.is_closed(f) else self.patches).append((p, f))
        self.volumes = [_closed(p, f, "keep") for p, f in self.volumes]
        self.say(0.0, tr("Reading the cubes"))
        self.filled = voxelize_core.fill(grid, *self.inside)
        self.held = np.zeros(grid.shape)
        for p, f in self.volumes:
            self.held = np.maximum(self.held, voxelize_core.fill(grid, p, f))
        known = (self.filled >= 0.5) if known is None else np.asarray(known, dtype=bool)
        known = known & (self.held < 0.5)
        if not (density[known] >= 0.5).any() and not self.volumes:
            raise VoxelError(tr("Nothing is left of the body: no cube is at least half full."))
        self.smooth = float(np.clip(smooth, 0.02, 1.0))
        self.notes, self.dropped = [], 0.0
        self.grew = False  # whether a surface was moved outwards: only then does the opening rule matter
        self.calm = False  # whether the finer cubes keep to what is round them (calmer)
        self.soft = None  # how much each padded cube is rounded, 0..1 (eased)
        self.density, self.known = density, known
        self.asked = None
        self.room = _depth(np.pad(np.maximum(self.filled, self.held), PAD) - 0.5)  # how deep in the original
        self.halves = None  # the material there must be, and there may be, in cubes half as big, for against_density
        self.kept_depth = None  # (of _fillets)
        self.outside = None  # cubes from each padded cube to where the free surface ends outside the original

    def anew(self):
        """The same work once more with the older opening rule: another surface, where this one gives no good solid."""
        out = copy.copy(self)
        out.older, out.notes, out.dropped, out.halves, out.free = True, [], 0.0, None, None
        return out

    def calmer(self):
        """The same work once more, with no swinging between the cubes, and hardly pushed in. A body that cannot be made as light as asked is pushed
        in as far as it may be; there the depth jumps from +0.2 to -1.6 from one cube to the next, and the smooth curve through
        such numbers swings: slits and holes in a rib two cubes thick that the study has none in, and fins beside it."""
        out = copy.copy(self)
        out.calm, out.notes, out.dropped, out.halves, out.free = True, [], 0.0, None, None
        return out

    def eased(self, places):
        """The same work once more, rounded at these places (n, 3; in mm): a slit or a fin a fiftieth of a cube thin is gone
        there, which no solid of flat facets can have (they go through one another) and no printer or cutter can make."""
        out = copy.copy(self)
        out.notes, out.dropped, out.halves, out.free = [], 0.0, None, None
        middle = np.stack(np.meshgrid(*[np.arange(n + 2 * PAD) for n in self.grid.shape], indexing="ij"), axis=-1) - PAD + 0.5
        soft = np.zeros(middle.shape[:3]) if self.soft is None else self.soft.copy()
        for at in (np.asarray(places, dtype=float).reshape(-1, 3) - self.grid.origin) / self.step:
            soft = np.maximum(soft, np.clip(EASED - np.linalg.norm(middle - at, axis=-1), 0.0, 1.0))
        out.soft = soft
        return out

    def say(self, fraction, words):
        if self.tell is not None and self.tell(fraction, words) is False:
            raise Stopped()

    # -------------------------------------------------------------- 1 and 2: the field
    def field(self):
        """How deep each cube's middle lies in the material, in cubes: (nx + 2 PAD, ...), smooth."""
        rho = _run_on(np.pad(self.density, PAD), np.pad(self.known, PAD))
        first = _depth(rho - 0.5)
        # (in a thin rib, and in a thin gap, less may change: the middle of either stays what it is)
        free = self.smooth * _guessed(rho, first)
        within = np.minimum(first, self.room)
        # (a rib of up to two cubes loses at most a quarter of a cube on each side: the study counted on all of it)
        deep = _thickness(within)
        wide = np.clip((deep - 1.0) / 0.7, 0.0, 1.0)
        lower = first - np.minimum(_may_give(first, free, deep), SLIM + wide)
        upper = first + _may_give(-first, free, _thickness(-within))
        for p, f in self.patches:
            under = HOLD - self._far_from(p, f, HOLD)
            lower = np.maximum(lower, under)
            upper = np.maximum(upper, under)
        out = _smoothest(first, lower, upper, _bending(first), ROUNDS, lambda part: self.say(0.1 + 0.2 * part, tr("Smoothing the surface")))
        return np.clip(out + (1.0 - wide) * _lost(first, out), lower, upper)

    def _far_from(self, p, f, reach):
        """In cubes, from the middle of every padded cube to these triangles (inf beyond `reach`)."""
        shape = np.array(self.grid.shape) + 2 * PAD
        q = (p - self.grid.origin) / self.step + PAD
        t = q[f]
        lo = np.clip(np.floor(t.min(axis=(0, 1)) - reach - 0.5), 0, shape).astype(int)
        hi = np.clip(np.ceil(t.max(axis=(0, 1)) + reach + 0.5), 0, shape).astype(int)
        out = np.full(tuple(shape), np.inf)
        if (hi <= lo).any():
            return out
        lines = [np.arange(a, b) + 0.5 for a, b in zip(lo, hi)]
        at = np.stack(np.meshgrid(*lines, indexing="ij"), axis=-1).reshape(-1, 3) + np.array([1.1e-7, 1.3e-7, 1.7e-7])
        far = np.linalg.norm(mesh_distance_core.nearest(at, t, reach) - at, axis=1)
        far = np.where(far == 0, np.inf, far)
        out[lo[0] : hi[0], lo[1] : hi[1], lo[2] : hi[2]] = far.reshape(tuple(hi - lo))
        return out

    def without_crumbs(self, field):
        """The field without pieces that hold on to nothing, and without tiny bubbles in the material."""
        from scipy import ndimage

        n = tuple(slice(PAD, -PAD) for _ in range(3))
        there = np.zeros(field.shape, dtype=bool)
        there[n] = (np.maximum(self.filled, self.held) > 0.0) & (field[n] > 0) | (self.held > 0.0)
        label, many = ndimage.label(there, structure=np.ones((3, 3, 3)))
        if many > 1:
            size = np.bincount(label.reshape(-1), minlength=many + 1)
            size[0] = 0
            stay = size == size.max()
            for p, f in self.patches + self.volumes:
                near = np.floor((p[f].mean(axis=1) - self.grid.origin) / self.step).astype(int) + PAD
                stay[np.unique(label[tuple(np.clip(near, 0, np.array(field.shape) - 1).T)])] = True
            stay[0] = True
            gone = ~stay[label]
            self.dropped += float((self.filled * gone[n]).sum()) * self.grid.cell_volume
            field = np.where(ndimage.binary_dilation(gone, iterations=2) & ~(stay[label] & there), np.minimum(field, -0.3), field)
        label, many = ndimage.label(field <= 0)
        if many > 1:
            size = np.bincount(label.reshape(-1), minlength=many + 1)
            field = np.where((size[label] < BUBBLE) & (label > 0), 0.3, field)
        return field

    def against_density(self, p, t):
        """(ribs the density has and the body has not, webs the body has and the density has not): _joins' lists, in cubes
        half as big as the grid's."""
        from scipy import ndimage

        half = Grid(self.grid.origin, 0.5 * self.step, tuple(2 * n for n in self.grid.shape))
        if self.halves is None:
            rho = _run_on(np.pad(self.density, 1), np.pad(self.known, 1)).astype(np.float32)
            at = np.meshgrid(*[(np.arange(n) + 0.5) / 2 + 0.5 for n in half.shape], indexing="ij")
            rho = ndimage.map_coordinates(rho, at, order=1)
            room = voxelize_core.fill(half, *self.inside) >= 0.5
            held = np.zeros(half.shape, dtype=bool)
            for q, f in self.volumes:
                held |= voxelize_core.fill(half, q, f) >= 0.5
            there = (rho >= 0.5) & room | held
            self.halves = there, there
            if self.rule is not None:  # (what the way of making takes away is no rib lost, what it leaves is no web)
                full = _run_on(np.pad(self.density, PAD), np.pad(self.known, PAD))
                at = np.meshgrid(*[(np.arange(n) + 0.5) / 2 + PAD - 0.5 for n in half.shape], indexing="ij")
                made = ndimage.map_coordinates(self.ruled(_depth(full - 0.5)).astype(np.float32), at, order=1) > 0
                self.halves = there & made | held, there | made & room
        body_ = voxelize_core.fill(half, p, t) >= 0.5
        least, most = self.halves
        return _joins(body_, least & ~body_, 2 * 8), _joins(most, body_ & ~most, 2 * 8)

    # -------------------------------------------------------------- 3: the surface
    def surface(self, field, fillet=0.0):
        """The surface where the field is 0, in cubes of the grid: closed, seen from outside counter-clockwise. `fillet`
        (cubes): inside corners tighter than this are filled up to it (_fillets)."""
        from scipy import ndimage

        if self.outside is None:
            there = np.pad(np.maximum(self.filled, self.held) > 0, PAD)
            deep = ndimage.distance_transform_edt(~there) > PAST + ROOM
            self.outside = ndimage.distance_transform_edt(~deep) - ROOM if deep.any() else np.full(deep.shape, np.inf)
        # (past the original it only has to go far enough to be cut well: not across the empty space of an L. Narrow holes
        # are filled: a hair of a tunnel would be left in them, and it is the original that cuts them out)
        field = np.minimum(field, self.outside)
        fine = 2 if field.size < 150000 else 1
        f = np.pad(field, 1, mode="edge").astype(np.float32)
        if fine > 1:
            n = [2 * s - 1 for s in f.shape]
            coarse = f
            f = ndimage.zoom(coarse, [a / b for a, b in zip(n, coarse.shape)], order=3, mode="nearest", grid_mode=False)
            if self.calm:
                f = np.clip(f, *_between(coarse))
        if fillet:
            f = self._fillets(f, fine, fillet)
        for axis in range(3):  # (closed at the far ends, whatever is there)
            ends = np.moveaxis(f, axis, 0)
            ends[0] = np.minimum(ends[0], -0.5)
            ends[-1] = np.minimum(ends[-1], -0.5)
        march = lattice_core.Marcher(f.shape[0], f.shape[1])
        for k in range(f.shape[2]):
            march.layer(f[:, :, k].T)
        p, t = march.result()
        if not len(t):
            return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
        return p.astype(float) / fine - 1.0 - PAD + 0.5, t.astype(np.int64)

    def _fillets(self, f, fine, radius):
        """`f` (`fine` points to a cube) with every inside corner filled up to a ball of `radius` cubes, between the free surface
        and itself or a volume to keep: all that no such ball can touch from outside. Only ever more material, and nowhere
        where that would shut an opening or join two ribs."""
        from scipy import ndimage

        at = np.stack(np.meshgrid(*[np.arange(n) / fine - 0.5 for n in f.shape], indexing="ij"), axis=-1) - PAD  # (in cubes)
        there = _depth(f) / fine
        if self.kept_depth is None or self.kept_depth.shape != f.shape:
            self.kept_depth = np.full(f.shape, -np.inf, dtype=np.float32)
            for p, t in self.volumes:
                q = (p - self.grid.origin) / self.step
                here = ((at > q.min(axis=0) - 4.0) & (at < q.max(axis=0) + 4.0)).all(axis=-1)
                self.kept_depth[here] = np.maximum(self.kept_depth[here], _signed(at[here], q, t))
        # (it runs out on a kept face at some 30 degrees: along it, the cut would leave slivers without end)
        there = np.maximum(there, self.kept_depth - SLANT * radius)
        full = _depth(there * fine + radius * fine) / fine - radius
        room = ndimage.map_coordinates(self.room, (at + PAD - 0.5).reshape(-1, 3).T, order=1, mode="nearest").reshape(f.shape) > 0
        base = (there > 0) & room
        extra = (full > 0) & room & ~base
        # (where a filling would shut an opening or join two ribs it is made less deep, in steps, and none at last)
        most = np.full(f.shape, np.inf)
        left = extra
        for deep in (0.7, 0.55, 0.45, 0.35, 0.28, 0.21, 0.14, 0.07, 0.0):
            label, _many = ndimage.label(left, np.ones((3, 3, 3)))
            bad = np.zeros_like(extra)
            for k, box in enumerate(ndimage.find_objects(label), 1):
                box = tuple(slice(max(0, side.start - 2), side.stop + 2) for side in box)
                one = label[box] == k
                if _euler(base[box] | one) != _euler(base[box]):
                    bad[box] |= one
            if not bad.any():
                break
            # (deeper again little by little away from there: a step would be a new corner)
            away = np.maximum(0.0, ndimage.distance_transform_edt(~bad) - 2.0) / fine
            most = np.minimum(np.where(bad, deep * radius, most), deep * radius + 0.5 * away)
            left = bad & (there > -deep * radius)
        self.unfilled = int(bad.sum()) / fine**3
        full = np.minimum(full, there + most)
        near = ndimage.binary_dilation((full - there > 0.03) & (np.abs(there) < radius), np.ones((3, 3, 3)))
        return np.where(near, np.maximum(f, full), f).astype(np.float32)

    def around(self):
        """The triangles of the original and of the kept volumes, in cubes of the grid."""
        return np.vstack([((p - self.grid.origin) / self.step)[t] for p, t in [self.inside, *self.volumes]])

    def in_mm(self, p):
        return np.round((self.grid.origin + self.step * p) / FINE) * FINE

    def volume_of(self, p, t):
        """mm3 of what the free surface and the original have in common, with the kept volumes: cube by cube, exact
        but for the cubes that more than one of the surfaces run through (there: as if they did not know each other)."""
        if not len(t):
            return float(self.held.sum()) * self.grid.cell_volume
        own = voxelize_core.fill(Grid((0, 0, 0), 1.0, self.grid.shape), p, t)
        return float((1.0 - (1.0 - own * self.filled) * (1.0 - self.held)).sum()) * self.grid.cell_volume

    # -------------------------------------------------------------- 4: with the original
    def joined(self, free, tick):
        """The free surface's body cut to the original, with the kept volumes: (points, triangles)."""
        p, t = free
        # A kept volume mostly has walls in common with the original, but not the same triangles on them: cut the
        # original first, and the two walls run in and out of each other, a thousandth of a mm apart. So the volumes come
        # first, where they meet the free surface at real angles. That is only the same if none sticks out.
        within = bool((self.held <= self.filled + 0.02).all())
        steps = [("Join", *own) for own in self.volumes]
        steps.insert(0 if not within else len(steps), ("Intersect", *self.inside))
        try:
            for what, q, g in steps:
                if len(t):
                    p, t = mesh_boolean_core.boolean(p, t, q, g, what, tick)
                    p, t = _whole(p, t) if len(t) else (p, t)  # (new points in one place in floating point are one point)
                elif what == "Join":
                    p, t = q, g
        except mesh_boolean_core.BooleanError as exc:
            raise VoxelError(tr("The smooth surface could not be cut to the original body: {error}.", error=str(exc))) from exc
        return p, t

    def run(self, volume):
        from scipy import ndimage

        self.say(0.03, tr("Smoothing the surface"))
        if self.smoothed is None:
            self.smoothed = self.field()
        field = self.without_crumbs(self.smoothed.copy())
        cell = self.grid.cell_volume
        solid = np.where(self.known, self.density, 0.0) * self.filled
        most = float(np.maximum(self.filled, self.held).sum() * cell)
        self.asked = float(volume) if volume else float((np.maximum(solid, self.held)).sum() * cell)
        if not 0 < self.asked <= most * 1.01:
            raise VoxelError(tr("The volume asked for is more than the body has, or none at all."))
        # no rib of the density may be missing in the body, and no opening of it closed: where one is, the density's own
        # cubes count there and the surface is made anew
        for turn in range(3):
            del self.notes[:]
            p, t, facts = self.made(field)
            ribs, webs = self.against_density(p, t)
            if not ribs and (not webs or self.crowded):  # (crowded: the volume cannot be met with the openings open)
                break
            for sign, clumps in ((1, ribs), (-1, webs)):
                if not clumps:
                    continue
                there = np.zeros(field.shape, dtype=bool)
                there[tuple(np.vstack([at for _change, at in clumps]).T // 2 + PAD)] = True
                # (two cubes round the place too: beside a gap the rib was about to go)
                there = ndimage.binary_dilation(there, np.ones((3, 3, 3)), iterations=2) & np.pad(self.known, PAD)
                there &= sign * (np.pad(self.density, PAD) - 0.5) >= 0
                field = np.where(there, sign * np.maximum(sign * field, 0.6), field)
        if ribs:
            place = self.grid.origin + 0.5 * self.step * (ribs[0][1].mean(axis=0) + 0.5)
            raise VoxelError(tr("The shape could not be made into a smooth body: a thin rib would be cut near ({x}, {y}, {z}) mm. "
                                "Try smaller cubes, or let more material stay.", **{k: "%.4g" % v for k, v in zip("xyz", place)}))
        facts["closed"] = len(webs)
        if webs:  # (the volume asked for needs the room: said, and the solid is held against this body)
            least, most = self.halves
            half = Grid(self.grid.origin, 0.5 * self.step, least.shape)
            self.halves = least, most | (voxelize_core.fill(half, p, t) >= 0.5)
            self.notes.append(tr("An opening of the shape grew shut, because of the material asked for."))
        if turn:
            self.notes.append(tr("A thin place was held to its cubes, so that it stays as the study found it."))
        facts["mended"] = turn
        self.say(1.0, tr("Done"))
        return p, t, facts

    def made(self, field):
        """The body of this field with the volume asked for: (points, triangles, facts)."""
        from scipy import ndimage

        # how thick what is there is, and how wide what is not: in the original, not in what runs on past it
        within = np.minimum(field, self.room)
        half, gap = _half_width(within), _half_width(-within)

        last = []  # (the field of the newest surface)

        def at(shift):
            """The surface moved out by `shift` cubes, and the volume it gives."""
            self.say(min(0.55, 0.3 + 0.03 * len(tried)), tr("Finding the volume"))
            self.grew = self.grew or shift > 0
            if self.calm:
                shift = max(shift, -SHALLOW)
            moved = field + (np.maximum(shift, -0.5 * half) if shift < 0 else shift)
            moved = np.where((field > 0) & (half < 1.2), np.maximum(moved, 0.4 * field), moved)
            # (and an opening stays open: two walls that grow towards one another would leave a slit like a knife's cut. What
            # is missing for the volume grows where there is room)
            if self.older and keep_open is not None:  # (only the narrow ones, and they not at all)
                moved = np.where((field < 0) & (gap < 1.2), np.minimum(moved, 0.4 * field), moved)
            elif keep_open is not None:
                grow = np.where(gap < 5.0, gap - keep_open, np.inf)
                moved = np.where(field < 0, np.minimum(moved, np.maximum(field + grow, 0.4 * field)), moved)
            if self.soft is not None:
                # (only what is near the surface counts: how deep the empty beside it is would eat a rib away)
                near = np.clip(moved, -0.4, 0.4)
                moved += self.soft * (ndimage.gaussian_filter(near, 0.8, mode="nearest") - moved)
            last[:] = [self.ruled(moved)]
            free = self.surface(last[0])
            have = self.volume_of(*free)
            tried.append((shift, have))
            return free, have

        for keep_open in (OPEN, None) if self.older else (OPEN, 0.4 * OPEN, None):  # (less where the volume asked for cannot be met otherwise)
            tried = []
            at(0.0)
            if tried[0][1] >= 0.99 * self.asked:
                break
            at(FAR)
            if tried[1][1] >= 1.005 * self.asked:
                break
        self.crowded = keep_open is None
        best, off = None, 0.0  # (off: what the exact cutting gives more than volume_of)
        for turn in range(3):
            shift, free = _found(at, tried, self.asked - off, WITHIN * self.asked)
            if FILLET:
                free = self.surface(last[0], FILLET)
            lo = 0.55 + 0.12 * turn
            self.say(lo, tr("Making the surface"))
            p, t = _fewer(*free, self.faces, 0.03)
            p = clear_of(p, t, self.around(), 0.15)
            self.say(lo + 0.03, tr("Cutting it to the original body"))
            p, t = self.joined((self.in_mm(p), t), lambda part: self.say(
                lo + 0.03 + 0.09 * min(1.0, part), tr("Cutting it to the original body")))
            p, t, pieces, dropped = self.one_piece(p, t)
            have = _volume(p, t)
            if best is None or abs(have - self.asked) < abs(best[0] - self.asked):
                best, self.free = (have, p, t, pieces, dropped, shift), free
            if abs(have - self.asked) <= 2.0 * WITHIN * self.asked:
                break
            off += have - self.asked
        have, p, t, pieces, dropped, shift = best
        self.say(0.93, tr("Measuring it"))
        p, t = tidy(p, t, self.step)
        facts = measure(p, t, self.step)
        facts.update(
            asked=self.asked, pieces=pieces, dropped=dropped + self.dropped, shift=shift * self.step,
            keep_deviation=self.kept(p, t), notes=self.notes)
        if abs(facts["volume"] - self.asked) > MATTERS * self.asked:
            self.notes.append(tr("The body came out with {volume} cm3 of material, and {asked} cm3 were asked for.", volume="%.3g" % (1e-3 * facts["volume"]), asked="%.3g" % (1e-3 * self.asked)))
        if pieces > 1:
            self.notes.append(trn("The body is in {n} piece.", "The body is in {n} pieces.", pieces))
        return p, t, facts

    def ruled(self, depth):
        """The field as the way of making allows it."""
        if self.rule is None:
            return depth
        out = np.asarray(self.rule.apply(depth.copy(), self.grid, PAD, np.pad(self.held, PAD)), dtype=float)
        if out.shape != depth.shape or not np.isfinite(out).all():
            raise ValueError("The rule gave a field of another size, or one with holes in it.")  # no-tr
        return out

    def one_piece(self, p, t):
        """Without loose pieces: (points, triangles, how many pieces are left, mm3 left out). The biggest piece stays and
        each that holds something to keep; empty bubbles smaller than a few cubes are filled."""
        if not len(t):
            raise VoxelError(tr("Nothing is left of the body."))
        label, volumes = shells(p, t)
        solid = volumes > 0
        bubble = ~solid & (volumes > -BUBBLE * self.grid.cell_volume)
        stay = solid & (volumes == volumes.max())
        tri = p[t]
        for q, g in self.patches + self.volumes:
            places = q[g].mean(axis=1)
            places = places[:: max(1, len(places) // 200)]
            for shell in np.flatnonzero(solid & ~stay):
                if len(tri[label == shell]) and not _all_far(places, tri[label == shell], 1e-3 * self.step):
                    stay[shell] = True
        gone = solid & ~stay
        for shell in np.flatnonzero(~solid & ~bubble):  # (a hollow goes with the piece it is in)
            corner = p[t[label == shell][0]].mean(axis=0)
            round_ = [abs(_turns(corner, tri[label == s])) > 0.5 for s in np.flatnonzero(stay)]
            stay[shell] = any(round_)
        if stay.all():
            return p, t, int((stay & solid).sum()), 0.0
        p, t = _used(p, t[stay[label]])
        return p, t, int((stay & solid).sum()), float(volumes[gone].sum())

    def kept(self, p, t):
        """The farthest any place of the kept faces is from the body's surface, in mm; None without any. (Of a kept
        volume only the places on the outside count: inside the body there is no surface.)"""
        worst = None
        reach = 2.0 * self.step
        for q, g in self.patches:
            at = lattice_core.samples(q, g, 0.7 * self.step)[0]
            far = np.linalg.norm(mesh_distance_core.nearest(at, p[t], reach) - at, axis=1)
            worst = max(worst or 0.0, float(far.max()))
        return worst


# ------------------------------------------------------------------ against the density
def _between(coarse):
    """(least, most) of the cubes round each point of a grid twice as fine (2 n - 1 points each way)."""
    out = []
    for one in (np.minimum, np.maximum):
        a = coarse
        for axis in range(3):
            a = np.moveaxis(a, axis, 0)
            b = np.empty((2 * len(a) - 1,) + a.shape[1:], dtype=a.dtype)
            b[::2], b[1::2] = a, one(a[1:], a[:-1])
            a = np.moveaxis(b, 0, axis)
        out.append(a)
    return out


def _euler(there):
    """The Euler number of cubes joined face to face: pieces less loops plus closed hollows."""
    x = there.astype(np.int64)
    a, b, c = x[1:] * x[:-1], x[:, 1:] * x[:, :-1], x[:, :, 1:] * x[:, :, :-1]
    ab, bc, ca = a[:, 1:] * a[:, :-1], b[:, :, 1:] * b[:, :, :-1], c[1:] * c[:-1]
    return int(x.sum() - a.sum() - b.sum() - c.sum() + ab.sum() + bc.sum() + ca.sum() - (ab[:, :, 1:] * ab[:, :, :-1]).sum())


def _joins(base, extra, least):
    """The clumps of `extra` (at least `least` cubes) that join or close something when they are added to `base`: a rib
    between two places, a web across an opening. A layer on a surface does neither. [(change of Euler's number, cubes)]"""
    from scipy import ndimage

    label, many = ndimage.label(extra, structure=np.ones((3, 3, 3)))
    size, out = np.bincount(label.reshape(-1), minlength=many + 1), []
    for k, box_ in enumerate(ndimage.find_objects(label), 1):
        if size[k] < least:
            continue
        box_ = tuple(slice(max(0, b.start - 1), b.stop + 1) for b in box_)
        own, under = label[box_] == k, base[box_]
        change = _euler(under | own) - _euler(under)
        # (what touches nothing is a crumb by itself: those are counted as dropped)
        if change and (ndimage.binary_dilation(own) & under).any():
            at = np.argwhere(own) + [b.start for b in box_]
            out.append((change, at))
    return out


# ------------------------------------------------------------------ the field
def _run_on(rho, known):
    """The density where nobody worked it out: as at the nearest cube where somebody did."""
    from scipy import ndimage

    if known.all() or not known.any():
        return rho
    at = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    return rho[tuple(at)]


def _signed(at, p, t):
    """How deep each place `at` lies in the closed mesh (p, t): less than 0 outside."""
    import vtk
    from vtk.util import numpy_support

    body_ = vtk.vtkPolyData()
    points = vtk.vtkPoints()
    points.SetData(numpy_support.numpy_to_vtk(np.ascontiguousarray(p, dtype=float), deep=1))
    cells = vtk.vtkCellArray()
    cells.SetCells(len(t), numpy_support.numpy_to_vtkIdTypeArray(
        np.hstack([np.full((len(t), 1), 3), t]).astype(np.int64).reshape(-1), deep=1))
    body_.SetPoints(points)
    body_.SetPolys(cells)
    far = vtk.vtkImplicitPolyDataDistance()
    far.SetInput(body_)
    out = vtk.vtkDoubleArray()
    far.FunctionValue(numpy_support.numpy_to_vtk(np.ascontiguousarray(at, dtype=float), deep=1), out)
    return -numpy_support.vtk_to_numpy(out)


def _depth(f):
    """How far the middle of each cube is from the surface where f (straight between the middles) is 0, in cubes; more
    than 0 where f is."""
    from scipy.spatial import cKDTree

    g = np.pad(f.astype(np.float32), 1, constant_values=-0.5)
    march = lattice_core.Marcher(g.shape[0], g.shape[1])
    for k in range(g.shape[2]):
        march.layer(g[:, :, k].T)
    p, t = march.result()
    if not len(t):
        return np.where(f > 0, 1e3, -1e3)
    p = p.astype(float) - 1.0
    corners = p[t]
    places = np.concatenate([corners.mean(axis=1), p])
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    own = np.zeros_like(p)
    for k in range(3):
        for c in range(3):
            own[:, c] += np.bincount(t[:, k], normal[:, c], len(p))
    ways = np.concatenate([normal, own])
    ways /= np.maximum(np.linalg.norm(ways, axis=1), 1e-12)[:, None]
    at = np.stack(np.meshgrid(*[np.arange(n, dtype=float) for n in f.shape], indexing="ij"), axis=-1).reshape(-1, 3)
    far, who = cKDTree(places).query(at, workers=2)
    # (beside a place of the surface: as far as from the plane there, not from the place)
    flat = np.abs(np.einsum("ij,ij->i", at - places[who], ways[who]))
    along = np.sqrt(np.maximum(far**2 - flat**2, 0.0))
    far = np.where(along < 0.45, flat, far).reshape(f.shape)
    return np.where(f > 0, far, -far)


def _may_give(first, free, deep):
    """How much shallower each cube may get, at most `free`, `deep`: how thick it is there. Less in a thin rib, and in one of hardly more than two cubes
    no cube that is in it may leave it (a slanted rod of single cubes would come apart)."""
    give = np.minimum(free, THIN * np.maximum(deep, 0.3))
    thick = np.clip((deep - 0.9) / 0.6, 0.0, 1.0)
    return np.where(first > 0, np.minimum(give, 0.75 * first + thick), give)


def _guessed(rho, first):
    """How much of its place the surface near each cube owes to the cubes: 1 where the density goes from 0 to 1 at once
    (then all that is known is which side of a cube's middle it is on), 0.2 where it goes over a cube or more (then the
    half way between is a place that means something)."""
    from scipy import ndimage

    band = (np.abs(first) < 0.9).astype(float)
    soft = 4.0 * np.clip(rho, 0.0, 1.0) * (1.0 - np.clip(rho, 0.0, 1.0)) * band
    many = ndimage.uniform_filter(band, 5, mode="nearest")
    share = ndimage.uniform_filter(soft, 5, mode="nearest") / np.maximum(many, 1e-6)
    return np.clip(1.2 - 2.0 * share, 0.2, 1.0)


def _lost(first, out):
    """How much of its depth each place lost by smoothing, on average within two cubes: the least bending makes ribs thinner."""
    from scipy import ndimage

    band = (np.abs(first) < 1.0).astype(float)
    many = ndimage.uniform_filter(band, 5, mode="nearest")
    return np.where(many > 1e-6, ndimage.uniform_filter((first - out) * band, 5, mode="nearest") / np.maximum(many, 1e-6), 0.0)


def _bending(first):
    """How much bending counts: near the surface, but little in the middle of a rib or a gap, where the distance to
    the surface has a ridge that is no bend of the surface."""
    from scipy import ndimage

    steep = np.sqrt(sum(d * d for d in np.gradient(ndimage.gaussian_filter(first, 0.7))))
    return (np.abs(first) < 2.5) * (0.05 + 0.95 * np.clip((steep - 0.5) / 0.4, 0.0, 1.0)).astype(np.float32)


def _smoothest(first, lower, upper, where, rounds, tick=None, near=0.02):
    """The field with the least bending (the sum of its squared second differences, mixed ones too, weighted `where`)
    between `lower` and `upper`, drawn a little to `first`."""
    first, lower, upper = (a.astype(np.float32) for a in (first, lower, upper))
    x = np.clip(first, lower, upper)
    y, t = x.copy(), 1.0
    rate = 1.0 / (144.0 + near)  # (144: the most the second differences of a field can be of itself)
    for turn in range(rounds):
        pull = _unbend(y, where) + near * (y - first)
        new = np.clip(y - rate * pull, lower, upper)
        step = new - x
        if float((pull * step).sum()) > 0:  # (it went uphill: start the run-up anew)
            t = 1.0
        after = 0.5 * (1.0 + math.sqrt(1.0 + 4.0 * t * t))
        y = new + ((t - 1.0) / after) * step
        x, t = new, after
        if tick is not None and turn % 10 == 0:
            tick(turn / rounds)
    return x.astype(float)


def _unbend(a, where):
    """How the bending grows with each value (half of it)."""
    out = np.zeros_like(a)
    for axis in range(3):
        # (views with the axes in question first: what is added to them lands in `out`)
        v, w, o = np.moveaxis(a, axis, 0), np.moveaxis(where, axis, 0), np.moveaxis(out, axis, 0)
        d = np.diff(v, 2, axis=0) * w[1:-1]
        o[:-2] += d
        o[1:-1] -= 2.0 * d
        o[2:] += d
        other = (axis + 1) % 3
        v, w, o = (np.moveaxis(q, (axis, other), (0, 1)) for q in (a, where, out))
        d = 2.0 * np.diff(np.diff(v, axis=0), axis=1) * w[:-1, :-1]
        o[:-1, :-1] += d
        o[1:, :-1] -= d
        o[:-1, 1:] -= d
        o[1:, 1:] += d
    return out


def _thickness(field):
    """How thick the material is round each cube, as half its width in cubes: the radius of the biggest ball that lies in
    the material and holds the cube. (Not the deepest place near it: where a thin rib meets a thick bar that is the bar.)
    Outside the material as at its nearest cube."""
    from scipy import ndimage

    there = field > 0
    if not there.any():
        return np.full(field.shape, 0.05)
    out = np.minimum(np.where(there, field, 0.0), 0.5)
    for radius in (0.5, 0.7, 0.9, 1.1, 1.3, 1.6, 2.0, 3.0, 4.0, 5.5):
        middle = field >= radius
        if not middle.any():
            break
        out[there & (ndimage.distance_transform_edt(~middle) <= radius + REACH)] = radius
    near = ndimage.distance_transform_edt(~there, return_distances=False, return_indices=True)
    return np.maximum(out[tuple(near)], 0.05)


def _half_width(field):
    """The same, changing gently from place to place, but nowhere more than it is."""
    from scipy import ndimage

    thick = _thickness(field)
    return np.minimum(thick, ndimage.uniform_filter(thick, 3, mode="nearest"))


def _found(at, tried, want, near, reach=FAR):
    """(shift, surface) where the volume is `want`: at(shift) -> (surface, volume) grows with the shift. `tried`: what is
    known already [(shift, volume)], added to."""
    if not tried:
        at(0.0)
    for turn in range(8):
        known = sorted(tried)
        close = min(known, key=lambda k: abs(k[1] - want))
        if abs(close[1] - want) <= near:
            break
        under = [k for k in known if k[1] < want]
        over = [k for k in known if k[1] > want]
        if under and over:
            (a, va), (b, vb) = under[-1], over[0]
            shift = a + (b - a) * float(np.clip((want - va) / (vb - va), 0.05, 0.95))
        else:
            edge = known[-1] if under else known[0]
            shift = float(np.clip(edge[0] + (0.2 if under else -0.2) * 2**turn, -reach, reach))
            if shift == edge[0]:
                break
        at(shift)
    shift = min(tried, key=lambda k: abs(k[1] - want))[0]
    known = len(tried)
    free = at(shift)[0]
    del tried[known:]
    return shift, free


# ------------------------------------------------------------------ meshes
def _whole(points, triangles):
    p, f = voxelize_core._mesh(points, triangles)
    return _used(p, f)


# what a mesh handed over is -> what is said when it has a hole, and when nothing is in it
_REFUSED = {
    "original": (tr("The original body has a hole in its surface. Repair it first."), tr("The original body has no volume.")),
    "keep": (tr("A volume to keep has a hole in its surface. Repair it first."), tr("A volume to keep has no volume.")),
    "part": (tr("The part has a hole in its surface. Repair it first."), tr("The part has no volume.")),
}


def _closed(points, triangles, what):
    p, f = _whole(points, triangles)
    if not mesh_boolean_core.is_closed(f):
        raise VoxelError(_REFUSED[what][0])
    size = _volume(p, f)
    if size == 0:
        raise VoxelError(_REFUSED[what][1])
    return p, (f if size > 0 else f[:, ::-1].copy())


def _used(p, f):
    used, number = np.unique(f.reshape(-1), return_inverse=True)
    return p[used], number.reshape(-1, 3)


def _volume(p, f):
    a, b, c = (p[f[:, k]] - p[0] for k in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def _fewer(p, t, faces, tolerance):
    """The same surface with fewer triangles: about `faces` of them, or as few as stay about within `tolerance`."""
    whole = np.ones(len(t), dtype=bool)
    if faces is None:
        return mesh_region_core.reduce_region(p, t, whole, tolerance=0.4 * tolerance)[:2]
    return mesh_region_core.reduce_region(p, t, whole, target=int(faces))[:2] if faces < len(t) else (p, t)


def normals(p, f):
    """The unit normal at each corner (its faces' own, by their size)."""
    n = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    out = np.column_stack([sum(np.bincount(f[:, k], n[:, c], len(p)) for k in range(3)) for c in range(3)])
    return out / np.maximum(np.linalg.norm(out, axis=1), 1e-300)[:, None]


def clear_of(p, f, tri, distance):
    """The corners nearer than `distance` to the original's faces `tri` (n, 3, 3) slid along the free surface until they
    are that far from them. (A facet cut off just beside its corner leaves an edge a thousandth of a mm long: a needle in
    the printed mesh, and tiny elements in the check.)"""
    p = p.copy()
    for _ in range(2):
        gap = p - mesh_distance_core.nearest(p, tri, distance)
        far = np.linalg.norm(gap, axis=1)
        at = np.flatnonzero((far > 1e-9) & (far < distance))
        if not len(at):
            break
        away, normal = gap[at] / far[at][:, None], normals(p, f)[at]
        along = away - normal * _dot(away, normal)[:, None]
        steep = _dot(along, along)
        some = steep > 0.1  # (where the two surfaces meet at more than about 20 degrees)
        at, along, steep = at[some], along[some], steep[some]
        moved = p.copy()
        moved[at] += along * ((distance - far[at]) / steep)[:, None]
        p = _unturned(p, moved, f, 0.5)
    return p


def flush(p, f, tri, out, near=0.2, past=0.5):
    """Where the free surface runs along a face of `tri` (n, 3, 3), next to it, the two are nearly one surface: cut with one
    another they leave slivers without end. There it goes `past` cubes beyond that face, so the face itself is what stays.
    out: 1 for the original (out of it), -1 for a kept volume (into it). Farther behind the face than `near`: as it is."""
    from scipy.spatial import cKDTree

    if not len(tri) or not len(f):
        return p
    at, who = lattice_core.samples(tri.reshape(-1, 3), np.arange(3 * len(tri)).reshape(-1, 3), 0.3)
    ways = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ways /= np.maximum(np.linalg.norm(ways, axis=1), 1e-300)[:, None]
    far, k = cKDTree(at).query(p, distance_upper_bound=past + 0.3, workers=2)
    some = np.flatnonzero(np.isfinite(far))
    way = ways[who[k[some]]]
    gap = out * _dot(p[some] - at[k[some]], way)  # (more than 0: beyond the face already)
    along = _dot(normals(p, f)[some], way) > 0.94
    here = along & (gap > -near) & (gap < past)
    moved = p.copy()
    moved[some[here]] += (out * (past - gap[here]))[:, None] * way[here]
    return _unturned(p, moved, f)


def _unturned(p, moved, f, least=0.3, close=-0.7):
    """`moved`, but for the corners of triangles that would turn over, shrink to nothing, or shut like a book with the one
    beside them: they stay at `p`."""
    beside = _side_by_side(f)
    before = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    size, shut = _dot(before, before), _bend(before, beside)
    for _ in range(12):
        after = np.cross(moved[f[:, 1]] - moved[f[:, 0]], moved[f[:, 2]] - moved[f[:, 0]])
        bend = _bend(after, beside)
        bad = np.concatenate([
            np.flatnonzero(_dot(before, after) < least * size),
            beside[(bend < close) & (bend < shut - 1e-9)].reshape(-1)])
        held = np.unique(f[bad])
        if not len(held) or (moved[held] == p[held]).all():
            break
        moved[held] = p[held]
    return moved


def _side_by_side(f):
    """(n, 2): the two triangles at every side of a closed mesh."""
    a, b = f.reshape(-1), np.roll(f, -1, axis=1).reshape(-1)
    return np.argsort(np.minimum(a, b) * (int(f.max()) + 1) + np.maximum(a, b), kind="stable").reshape(-1, 2) // 3


def _bend(cross, beside):
    """The cosine between the triangles beside one another: -1 is shut."""
    n = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-300)[:, None]
    return _dot(n[beside[:, 0]], n[beside[:, 1]])


def nudged(p, f, places, by, turn):
    """The corners of the triangles nearest to each of `places` slid a little along the surface (each `turn` another way): a
    needle that a cut leaves there is gone after it, mostly."""
    places = np.asarray(places, dtype=float).reshape(-1, 3)
    near = np.linalg.norm(p[None] - places[:, None], axis=2)  # (few places)
    normal, moved, dice = normals(p, f), p.copy(), np.random.default_rng(turn)
    for row in near:
        for one in np.argsort(row)[:3]:
            way = dice.normal(size=3)
            way -= normal[one] * (way @ normal[one])
            moved[one] = p[one] + by * way / max(np.linalg.norm(way), 1e-9)
    return _unturned(p, moved, f)


def clear_of_edges(p, f, tri, distance, rounds=8):
    """Nowhere should a side of a triangle of the free surface pass nearer than `distance` to a sharp edge of the original
    (between two of its faces `tri`), whether that edge goes through the surface there or just misses it: the cut leaves an
    edge a thousandth of a mm long, or a strip of a face no wider. Such a side is pushed off until it is far enough."""
    a, b = _edges_of(tri)
    if not len(a) or not len(f):
        return p
    sides = np.unique(np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1), axis=0)
    for _ in range(rounds):
        side, part, away, far = _beside(p, sides, a, b, distance)
        if not len(side):
            break
        # each corner goes the way of the nearest edge beside one of its sides
        order = np.argsort(-far, kind="stable")
        side, part, away, far = side[order], part[order], away[order], far[order]
        push = ((1.05 * distance - far) / ((1.0 - part) ** 2 + part**2))[:, None] * away
        by = np.zeros_like(p)
        for end, share in ((0, 1.0 - part), (1, part)):
            by[sides[side, end]] = share[:, None] * push
        p = _unturned(p, p + by, f)
    return p


def _beside(p, sides, a, b, distance):
    """(side, where on it 0..1, the way off, how far) for the sides (corners of p) nearer than `distance` to a line a-b."""
    from scipy.spatial import cKDTree

    start, along = p[sides[:, 0]], p[sides[:, 1]] - p[sides[:, 0]]
    half = 0.5 * float(np.linalg.norm(along, axis=1).max())
    many = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / (2.0 * half))).astype(np.int64)
    line, turn = lattice_core._spread(many)
    way = (b - a)[line] / many[line][:, None]
    low = a[line] + turn[:, None] * way
    near = cKDTree(start + 0.5 * along).query_ball_point(low + 0.5 * way, 2.0 * half + distance)
    piece = np.repeat(np.arange(len(low)), [len(k) for k in near])
    if not len(piece):
        return np.zeros(0, dtype=np.int64), np.zeros(0), np.zeros((0, 3)), np.zeros(0)
    side = np.concatenate([np.asarray(k, dtype=np.int64) for k in near])
    # the nearest places of two pieces of lines: on the endless lines, then each held to its piece in turn
    u, v, w = along[side], way[piece], start[side] - low[piece]
    uu, vv, uv = np.maximum(_dot(u, u), 1e-300), np.maximum(_dot(v, v), 1e-300), _dot(u, v)
    det = uu * vv - uv * uv
    s = np.clip(np.where(det > 1e-9 * uu * vv, (uv * _dot(v, w) - vv * _dot(u, w)) / np.maximum(det, 1e-300), 0.5), 0.0, 1.0)
    t = np.clip((s * uv + _dot(v, w)) / vv, 0.0, 1.0)
    s = np.clip((t * uv - _dot(u, w)) / uu, 0.0, 1.0)
    gap = w + s[:, None] * u - t[:, None] * v
    far = np.linalg.norm(gap, axis=1)
    here = np.flatnonzero(far < distance)
    cross = np.cross(u[here], v[here])  # (they meet: off to one side then)
    cross /= np.maximum(np.linalg.norm(cross, axis=1), 1e-300)[:, None]
    off = np.where((far[here] > 1e-6)[:, None], gap[here] / np.maximum(far[here], 1e-300)[:, None], cross)
    return side[here], s[here], off, far[here]


def _edges_of(tri, least=0.94):
    """(ends a, ends b) of the edges between triangles that are more than about 20 degrees off one plane."""
    q, name = np.unique(np.round(tri.reshape(-1, 3), 9), axis=0, return_inverse=True)
    t = name.reshape(-1, 3)
    n = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
    a, b = t.reshape(-1), np.roll(t, -1, axis=1).reshape(-1)
    key = np.minimum(a, b) * len(q) + np.maximum(a, b)
    order = np.argsort(key, kind="stable")
    pair = np.flatnonzero(key[order][1:] == key[order][:-1])
    one, other = order[pair], order[pair + 1]
    one = one[_dot(n[one // 3], n[other // 3]) < least]
    return q[a[one]], q[b[one]]


def shells(p, t):
    """(which shell each triangle belongs to, the volume in each: less than 0 for a hollow)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    a, b = t.reshape(-1), np.roll(t, -1, axis=1).reshape(-1)
    many, label = connected_components(coo_matrix((np.ones(len(a), dtype=np.int8), (a, b)), (len(p), len(p))), False)
    label = label[t[:, 0]]
    q = p - p.mean(axis=0)
    six = np.einsum("ij,ij->i", q[t[:, 0]], np.cross(q[t[:, 1]], q[t[:, 2]]))
    volumes = np.bincount(label, six, many) / 6.0
    used, label = np.unique(label, return_inverse=True)
    return label, volumes[used]


def _all_far(places, tri, tolerance):
    far = np.linalg.norm(mesh_distance_core.nearest(places, tri, 1.0 + tolerance) - places, axis=1)
    on = mesh_distance_core.Surface(tri, tolerance)._closest_of(places)[1]
    del far
    return not on.any()


def _turns(q, tri):
    """How often a closed shell goes round the point q (Van Oosterom and Strackee's solid angles)."""
    a, b, c = (tri[:, k] - q for k in range(3))
    la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
    top = np.einsum("ij,ij->i", a, np.cross(b, c))
    under = la * lb * lc + _dot(a, b) * lc + _dot(b, c) * la + _dot(c, a) * lb
    return float(np.arctan2(top, under).sum() / (2.0 * math.pi))


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def tidy(p, t, step):
    """Without the needles that the cutting leaves (edges and heights down to a millionth of a mm, which vanish in the
    single precision of an STL file and leave triangles lying across one another there). Nothing moves by more than a
    thousandth of a mm, a twentieth of what a kept face may be off (0.02 mm)."""
    before, small = _volume(p, t), min(1e-3, 1e-3 * step)

    def right(f):
        return len(f) and mesh_boolean_core.is_closed(f)

    q, f = _welded(p, t, 0.5 * small)
    if not right(f):
        q, f = p, t
    for _ in range(3):
        many = len(f)
        region = mesh_region_core.Region(q, f, np.ones(len(f), dtype=bool))
        mesh_region_core.merge_edges(region, tolerance=0.4 * small, shorter=0.1 * step, longest=1e9)
        new = region.result()[:2]
        new = _without_needles(*new, small)
        if not right(new[1]) or abs(_volume(*new) - before) > 1e-4 * abs(before):
            break
        q, f = new
        if len(f) > 0.99 * many:
            break
    return (q, f) if abs(_volume(q, f) - before) < 1e-4 * abs(before) else (p, t)


def _welded(p, t, near):
    """Corners closer than `near` as one, and without the faces that then have no area or lie back to back."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    pairs = cKDTree(p).query_pairs(near, output_type="ndarray")
    if len(pairs):
        many, group = connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), (len(p), len(p))), False)
        first = np.full(many, len(p), dtype=np.int64)
        np.minimum.at(first, group, np.arange(len(p)))
        t = first[group][t]
    return _used(p, _without_flat(t))


def _without_flat(t):
    """Without faces that have a corner twice, and without pairs on the same three corners that look opposite ways."""
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])]
    if not len(t):
        return t
    turned = np.take_along_axis(t, (t.argmin(axis=1)[:, None] + np.arange(3)) % 3, axis=1)
    even = turned[:, 1] < turned[:, 2]
    corners = np.sort(t, axis=1)
    _same, group = np.unique(corners, axis=0, return_inverse=True)
    group = group.reshape(-1)
    total = np.bincount(group, np.where(even, 1.0, -1.0))
    # (of each kind as many stay as there are more of it than of the other)
    order = np.lexsort((even, group))
    out = np.zeros(len(t), dtype=bool)
    for side in (True, False):
        some = order[even[order] == side]
        g = group[some]
        start = np.r_[True, g[1:] != g[:-1]] if len(g) else np.zeros(0, dtype=bool)
        turn = np.arange(len(g)) - np.maximum.accumulate(np.where(start, np.arange(len(g)), 0)) if len(g) else g
        out[some] = turn < (total[g] if side else -total[g])
    return t[out]


def _without_needles(p, t, small, rounds=12):
    """Faces less than `small` high turned away: the edge along their longest side goes to the corner over it."""
    n = len(p)
    for _ in range(rounds):
        side = np.stack([np.linalg.norm(p[t[:, (k + 1) % 3]] - p[t[:, k]], axis=1) for k in range(3)], axis=1)
        k = side.argmax(axis=1)
        row = np.arange(len(t))
        area = np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)
        high = area / np.maximum(side[row, k], 1e-300)
        at = np.flatnonzero(high < small)
        if not len(at):
            break
        keys = t.reshape(-1) * n + np.roll(t, -1, axis=1).reshape(-1)  # (each side, the way its face goes)
        order = np.argsort(keys, kind="stable")
        ordered = keys[order]
        u, v, c = (t[at, (k[at] + j) % 3] for j in range(3))
        place = np.minimum(np.searchsorted(ordered, v * n + u), len(ordered) - 1)
        twice = np.searchsorted(ordered, v * n + u, side="right") - np.searchsorted(ordered, v * n + u)
        other = order[place]
        g, j = other // 3, other % 3
        d = t[g, (j + 2) % 3]

        def there(x, y):
            spot = np.minimum(np.searchsorted(ordered, x * n + y), len(ordered) - 1)
            return ordered[spot] == x * n + y

        ok = (twice == 1) & (c != d) & ~there(c, d) & ~there(d, c)
        # (the new faces must not turn over, but for the ones that are needles themselves)
        old = np.cross(p[u] - p[v], p[d] - p[v])
        m1, m2 = np.cross(p[d] - p[u], p[c] - p[u]), np.cross(p[v] - p[d], p[c] - p[d])
        for m in (m1, m2):
            ok &= (_dot(m, old) > 0) | (np.linalg.norm(m, axis=1) < small * np.linalg.norm(p[c] - p[d], axis=1))
        at, g, u, v, c, d = (x[ok] for x in (at, g, u, v, c, d))
        if not len(at):
            break
        # of flips that share a corner only the flattest one's
        rank = np.empty(len(at), dtype=np.int64)
        rank[np.argsort(high[at], kind="stable")] = np.arange(len(at))
        least = np.full(n, len(at), dtype=np.int64)
        quad = np.column_stack([u, v, c, d])
        np.minimum.at(least, quad.reshape(-1), np.repeat(rank, 4))
        win = (least[quad] == rank[:, None]).all(axis=1)
        t = t.copy()
        t[at[win]] = np.column_stack([u, d, c])[win]
        t[g[win]] = np.column_stack([d, v, c])[win]
    return p, t


def measure(p, t, step):
    """What there is to say about a closed mesh: volume (mm3), area (mm2), triangles, watertight, hollows (closed spaces
    inside: powder or support stays in there), thinnest (mm) and thinnest_at (the place), or None for both when nothing is
    thinner than 12 cubes."""
    volumes = shells(p, t)[1]
    thin, at = thinnest(p, t, step)
    area = 0.5 * float(np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1).sum())
    return {
        "volume": _volume(p, t), "area": area, "triangles": len(t), "watertight": mesh_boolean_core.is_closed(t),
        "hollows": int((volumes < 0).sum()), "thinnest": thin, "thinnest_at": at,
    }


def thinnest(p, t, step):
    """(mm, place): the smallest ball inside the body that touches two opposite walls: how thin the thinnest rib or wall
    is. A ball is grown at each of many places on the surface until it touches the surface elsewhere (Ma, Bae, Choi:
    "3D medial axis point approximation using nearest neighbors and the normal field", 2012: the shrinking ball).
    Where two faces meet in a sharp edge there is no wall: such places do not count, and a straight line through the body
    there has to say about the same. (None, None): nothing is thinner than THICK cubes."""
    from scipy.spatial import cKDTree

    area = 0.5 * np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)
    apart = max(0.25 * step, math.sqrt(float(area.sum()) / 400000.0))
    at, who = lattice_core.samples(p, t, apart)
    normal = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    normal = (normal / np.maximum(np.linalg.norm(normal, axis=1), 1e-300)[:, None])[who]
    tree = cKDTree(at)
    some = np.arange(0, len(at), max(1, len(at) // 60000))
    q, n = at[some], normal[some]
    r = np.full(len(q), 0.5 * THICK * step)
    lean = np.zeros(len(q))  # the tangent of half the angle between the two walls
    facing = np.ones(len(q))  # the cosine between the two places the ball touches, seen from its middle
    against = np.ones(len(q))  # and the one between the two walls themselves
    left = np.arange(len(q))
    for _ in range(40):
        middle = q[left] - r[left][:, None] * n[left]
        far, other = tree.query(middle, eps=1e-3, workers=2)
        gap = q[left] - at[other]
        toward = _dot(gap, n[left])
        smaller = (far < r[left] * (1.0 - 1e-4)) & (toward > 1e-9 * step)
        left, gap, toward, other = left[smaller], gap[smaller], toward[smaller], other[smaller]
        new = np.minimum(_dot(gap, gap) / (2.0 * toward), r[left])
        ways = at[other] - (q[left] - new[:, None] * n[left])
        cosine = _dot(n[left], ways) / np.maximum(np.linalg.norm(ways, axis=1), 1e-300)
        walls = cosine < 0.8  # (else it only touches beside where it stands: the surface's own bend or facets)
        left = left[walls]
        if not len(left):
            break
        r[left], facing[left] = new[walls], cosine[walls]
        same = np.clip(_dot(n[left], normal[other[walls]]), -1.0, 1.0)
        against[left] = same
        lean[left] = np.sqrt((1.0 + same) / np.maximum(1.0 - same, 1e-9))
    # (towards a sharp edge walls that are not parallel run together to nothing: that is the edge, not a thin wall)
    # (a small ball touches between the samples, so the way to the nearest one can be 20 degrees and more off: the two
    # walls have to be opposite too)
    wide = (facing < OPPOSITE) & (against < OPPOSITE)
    for most, rule in ((60.0, lambda r, far, lean: r > 1.7 * far * lean + 1e-3 * step),
                       (110.0, lambda r, far, lean: (far > apart) | (r > apart))):
        edge = _sharp(p, t, normal, who, apart, most)
        if len(edge) and wide.any():
            far = cKDTree(edge).query(q[wide], workers=2)[0]
            wide[wide] = rule(r[wide], far, lean[wide])
    wide = np.flatnonzero(wide)
    wide = wide[np.argsort(r[wide], kind="stable")][:4000]
    a, u, v = p[t[:, 0]], p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    for first in range(0, len(wide), 50):
        some = wide[first : first + 50]
        through = np.array([_through(q[k], -n[k], a, u, v) for k in some])
        same = np.flatnonzero((through > 1.2 * r[some]) & (through < 3.0 * r[some]))
        if len(same):
            k = some[same[0]]
            return float(min(2.0 * r[k], through[same[0]])), tuple(float(x) for x in q[k] - r[k] * n[k])
    return None, None


def _sharp(p, t, normal, who, apart, most):
    """Places along the edges where the material ends in an edge of less than `most` degrees."""
    of = np.zeros((len(t), 3))
    of[who] = normal  # (every face has a sample)
    a, b = t.reshape(-1), np.roll(t, -1, axis=1).reshape(-1)
    key = np.minimum(a, b) * len(p) + np.maximum(a, b)
    order = np.argsort(key, kind="stable")
    key = key[order]
    pair = np.flatnonzero(key[1:] == key[:-1])
    one, other = order[pair], order[pair + 1]
    f, g = one // 3, other // 3
    outside = _dot(of[f], p[t[g, (other % 3 + 2) % 3]] - p[a[one]]) < 0  # (the other face lies behind this one)
    sharp = one[(_dot(of[f], of[g]) < -math.cos(math.radians(most))) & outside]
    if not len(sharp):
        return np.zeros((0, 3))
    u, v = p[a[sharp]], p[b[sharp]]
    many = np.maximum(1, np.ceil(np.linalg.norm(v - u, axis=1) / (0.3 * apart))).astype(np.int64)
    which, turn = lattice_core._spread(many)
    return u[which] + ((turn + 0.5) / many[which])[:, None] * (v - u)[which]


def _through(q, way, a, u, v):
    """How far it is from q along `way` to the first triangle (corner a, sides u and v) beyond where q is."""
    h = np.cross(way, v)
    det = _dot(u, h)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = q - a
        x = _dot(s, h) / det
        k = np.cross(s, u)
        y = (k @ way) / det
        far = _dot(v, k) / det
        hit = (x >= -1e-9) & (y >= -1e-9) & (x + y <= 1.0 + 1e-9) & (far > 1e-6)
    return float(far[hit].min()) if hit.any() else math.inf


THICK = 12.0  # cubes: thicker than this is not measured
OPPOSITE = -0.7  # (the cosine: walls at less than about 45 degrees to each other are opposite walls)


def printable(p, t, up=(0.0, 0.0, 1.0), angle=45.0, wall=None, step=None):
    """What a 3D printer's owner asks of a mesh: a dict with
    closed      every edge has one face on each side
    crossing    faces go through one another
    pieces, hollows, thinnest (mm)
    overhang    0..1: the part of the surface that hangs flatter than `angle` degrees over the plate (support is needed)
    problems    [sentence, ...]: empty when it can be printed as it is (needing support is no problem)."""
    p, t = np.asarray(p, dtype=float), np.asarray(t, dtype=np.int64)
    up = np.asarray(up, dtype=float) / np.linalg.norm(up)
    normal = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    size = np.linalg.norm(normal, axis=1)
    down = _dot(normal, np.broadcast_to(up, normal.shape)) / np.maximum(size, 1e-300)
    high = p @ up
    tall = high.max() - high.min()
    on_plate = high[t].max(axis=1) < high.min() + 1e-3 * tall
    hanging = (down < -math.cos(math.radians(angle)) - 1e-6) & ~on_plate
    closed = bool(mesh_boolean_core.is_closed(t))
    volumes = shells(p, t)[1]
    step = step or 0.02 * float(np.linalg.norm(p.max(axis=0) - p.min(axis=0)))
    out = {
        "closed": closed, "crossing": crosses(p, t) if closed else None, "pieces": int((volumes > 0).sum()),
        "hollows": int((volumes < 0).sum()), "thinnest": thinnest(p, t, step)[0],
        "overhang": float(size[hanging].sum() / size.sum()),
    }
    problems = []
    if not closed:
        problems.append(tr("The surface has holes."))
    if out["crossing"]:
        problems.append(tr("Faces go through one another."))
    if out["pieces"] > 1:
        problems.append(trn("It is in {n} piece.", "It is in {n} pieces.", out["pieces"]))
    if wall and out["thinnest"] is not None and out["thinnest"] < wall:
        problems.append(tr("The thinnest place is {thickness} mm, less than {wall} mm.", thickness="%.2g" % out["thinnest"], wall="%.2g" % wall))
    out["problems"] = problems
    return out


def crosses(p, t):
    """Whether triangles of a closed mesh go through one another (exact: mesh_boolean_core's own numbers)."""
    return crossing(p, t) is not None


def crossings(p, t):
    """The middles (n, 3) of the triangles of a closed mesh that go through another one."""
    p, t = np.asarray(p, dtype=float), np.asarray(t, dtype=np.int64)
    low, high = p.min(axis=0), p.max(axis=0)
    step, out = 2.0 ** math.ceil(math.log2(float((high - low).max()) or 1.0)), []
    away = np.floor(high / step) * step + 4 * step + step * np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    try:
        engine = mesh_boolean_core._Engine(p, t, away, [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)], "Join", None)
        for one, other in zip(*(side.tolist() for side in engine._pairs())):
            engine.crossed[0] = False
            engine._intersect(one, other)
            if engine.crossed[0]:
                out += [engine.P[engine.F[one]].mean(axis=0), engine.P[engine.F[other]].mean(axis=0)]
    except mesh_boolean_core.BooleanError:
        pass
    return np.array(out).reshape(-1, 3)


def crossing(p, t, slack=0.0):
    """The middle of the first triangle of a closed mesh that goes through another one (three numbers), or None. The first
    step of mesh_boolean_core.untangle, which says so already: the rest of it would only build the mended body.
    `slack` (mm), for a body of curved faces: where two of them join smoothly, the flat triangles that stand for them scratch
    one another by a few thousandths. Triangles that look the same way and are not in one another by more do not count."""
    p, t = np.asarray(p, dtype=float), np.asarray(t, dtype=np.int64)
    low, high = p.min(axis=0), p.max(axis=0)
    step = 2.0 ** math.ceil(math.log2(float((high - low).max()) or 1.0))
    away = np.floor(high / step) * step + 4 * step + step * np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    try:
        engine = mesh_boolean_core._Engine(p, t, away, [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)], "Join", None)
        pairs = engine._pairs()
        if slack:
            pairs = [side[~_scratches(engine.P[engine.F[pairs[0]]], engine.P[engine.F[pairs[1]]], slack)] for side in pairs]
        for one, other in zip(*(side.tolist() for side in pairs)):
            engine._intersect(one, other)
            if engine.crossed[0]:
                return engine.P[engine.F[one]].mean(axis=0)
    except mesh_boolean_core.BooleanError:
        return low
    return None


def _scratches(a, b, slack):
    """For pairs of triangles (rows): whether they are in one another by less than `slack` and look the same way (or one is so
    narrow that it looks nowhere). Two sides of a wall that meet, or a surface folded back, look opposite ways: they count."""
    def faced(t):
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        size = np.linalg.norm(n, axis=1)
        longest = np.max([np.linalg.norm(t[:, i] - t[:, i - 1], axis=1) for i in range(3)], axis=0)
        return n / np.maximum(size, 1e-300)[:, None], size < slack * longest

    def into(t, n, other):
        d = np.einsum("ikj,ij->ik", other - t[:, :1], n)
        return np.minimum(d.max(axis=1), -d.min(axis=1))

    (na, thin_a), (nb, thin_b) = faced(a), faced(b)
    deep = np.minimum(np.where(thin_a, np.inf, into(a, na, b)), np.where(thin_b, np.inf, into(b, nb, a)))
    return (thin_a & thin_b) | (deep < slack) & (thin_a | thin_b | (np.einsum("ij,ij->i", na, nb) > 0.3))


