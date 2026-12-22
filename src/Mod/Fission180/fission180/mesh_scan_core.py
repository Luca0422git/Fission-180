# SPDX-License-Identifier: LGPL-2.1-or-later
"""The surfaces of a scanned part without its small rounded edges, for Convert Mesh (mesh_fit).
Numpy only.

A scan rounds every edge a little, and a true round of 1 mm is only four triangles wide on a
fine scan: too few to tell its radius (1.0 came out as 1.1 to 1.46) or where it ends, and a solid
with such faces does not close. So the way a person rebuilds a scanned part is taken: the big
surfaces and the holes first, each edge sharp where two of them meet, and the rounds put back
with a Fillet. `sharpened` gives each triangle of the narrow regions to the nearest big surface
and moves the points onto the surfaces (an edge's onto both)."""

import math

import numpy as np

from . import mesh_fit_core as fc

NARROW = 10.0  # triangle edges: a face less wide than this may be a strip of a round one, or a round
TALL = 4.0  # triangle edges: a hole or post (a full turn) at least this long is kept
REACH = 2.0  # triangle edges: a rounded edge's middle lies at most this far off the surfaces
OFF = 1.5  # triangle edges: the scan may lie this far off its faces (but for spikes)
HOPS = 14  # triangles: how far a surface may take in triangles beside it
FACING = 0.25  # (cosine) a triangle facing further away than this is not on the surface
SURE = 0.45  # a round surface fits within this share of the tolerance, typically
FEW = 40  # triangles: a leftover this small joins the face beside it
SURE_ROUND = 0.9  # the same for a whole hole or post
SCRAPS = 0.01  # of the area: what no face holds, joining the faces beside it
ROUNDS = 8
SEEDS = 20  # places in a leftover piece where a surface is tried
PATCHES = (80, 300)  # triangles round such a place
SAMPLE = 3000  # triangles a surface is tried on
LIKELY = {"plane": 1.4, "cylinder": 1.2, "sphere": 0.9, "cone": 0.8}
MOST_FACES = 200  # faces found that way: more is a free form


def sides(facets):
    """(f, g, a, b): the two triangles at every shared edge, and its points."""
    F = np.asarray(facets, dtype=np.int64)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    owner = np.tile(np.arange(len(F)), 3)
    key = np.minimum(e[:, 0], e[:, 1]) * (F.max() + 1) + np.maximum(e[:, 0], e[:, 1])
    order = np.argsort(key, kind="stable")
    same = key[order][1:] == key[order][:-1]
    i, j = order[:-1][same], order[1:][same]
    return owner[i], owner[j], e[i, 0], e[i, 1]


def pieces(label, f, g):
    """Each triangle's connected piece of one label (the lowest triangle in it)."""
    keep = label[f] == label[g]
    f, g = f[keep], g[keep]
    root = np.arange(len(label))
    while True:
        low = np.minimum(root[f], root[g])
        new = root.copy()
        np.minimum.at(new, root[f], low)
        np.minimum.at(new, root[g], low)
        new = new[new]
        if (new == root).all():
            return root
        root = new


def turn(model, X):
    """How much of a full turn (0..1) the points go round the model's axis."""
    line = fc.axis_of(model)
    if line is None or not len(X):
        return 0.0
    e1, e2 = fc._basis(line[1])
    v = X - line[0]
    at = np.unique(np.floor((np.arctan2(v @ e2, v @ e1) + math.pi) / (2 * math.pi) * 36).astype(int) % 36)
    return len(at) / 36.0


def _hardly_round(model, X):
    """Whether the surface turns less than 20 degrees from its middle to nearly all of X: on a
    noisy scan that is a flat face whose edges are rounded."""
    way = model.normal(X)
    middle = fc._unit(way.mean(axis=0))
    return float(np.quantile(way @ middle, 0.05)) > math.cos(math.radians(20.0))


def simplest(X, N, C, tol, kinds=("plane", "cylinder", "cone", "sphere")):
    """The first kind of surface that holds the points well (its model), or None. Some of them,
    3 in 10, may lie off it: a scan's 2 mm hole flares at both rims."""
    flat = None  # (a flat face that leaves many points out: taken when nothing round fits)
    for kind in kinds:
        near = np.ones(len(X), bool)
        for _round in range(8):
            model = fc.fit(kind, X[near], N, C)
            if model is None:
                break
            d = np.abs(model.distance(X))
            new = d <= max(2.5 * float(np.median(d)), 0.5 * tol)
            if (new == near).all():
                break
            near = new
        # (a flat face 8 mm high with 1 mm rounds along it: a third of its points turn away)
        if model is None or near.mean() < (0.6 if kind == "plane" else 0.7):
            continue
        # (a small hole's own noise cannot be cleaned off: its triangles turn too much from one
        # to the next. All the way round a cylinder, points no further off than noise are sure)
        round_ = kind == "cylinder" and turn(model, X[near]) > 0.95
        if math.sqrt(float(np.mean(d[near] ** 2))) > (SURE_ROUND if round_ else SURE) * tol:
            continue
        if kind == "plane" and near.mean() < 0.85:
            flat = model
            continue
        if flat is not None:
            if _hardly_round(model, X[near]):
                return flat
        return model
    return flat


def _points(m, facets):
    return m.P[np.unique(m.F[facets])]


def _sense(m, model, facets):
    s = float(((model.normal(m.centroid[facets]) * m.normal[facets]).sum(axis=1) * m.area[facets]).sum())
    return 1.0 if s >= 0 else -1.0


def sharpened(m, region, models, tol, tick=None):
    """(points, region, models, info) of the part with its narrow rounds given to the faces
    beside them, or None when a part of it belongs to no face. info: "radius" (typical, mm, or
    None) and "length" (mm) of the rounded edges, "area" (of what was rounded, mm2), "off" (mm: how far the
    scan lies off the faces: most at the rounds)."""
    edge = math.sqrt(4.0 * float(np.median(m.area)) / math.sqrt(3.0))
    f, g, a, b = sides(m.F)
    long = np.linalg.norm(m.P[a] - m.P[b], axis=1)
    label = np.asarray(region).copy()
    count = len(models)
    area = np.bincount(label, m.area, count)
    apart = label[f] != label[g]
    border = np.bincount(label[f[apart]], long[apart], count)
    border += np.bincount(label[g[apart]], long[apart], count)
    strong = {}
    for r, info in enumerate(models):
        if info is None:
            continue
        facets = np.flatnonzero(label == r)
        X = _points(m, facets)
        model = info["model"]
        whole = model.kind in ("cylinder", "cone") and turn(model, X) > 0.95
        wide = 2.0 * area[r] / max(border[r], 1e-9)
        if not whole and (model.kind not in ("plane", "torus") or wide < NARROW * edge):
            continue  # (looked for again below, with all the triangles that may be on it)
        if whole and wide < TALL * edge:
            continue
        if model.kind != "plane" and not (whole and model.kind == "cylinder"):
            flat = simplest(X, m.normal[facets], m.centroid[facets], tol, ("plane",))
            if flat is not None:  # (a cylinder of 680 mm radius is a flat face)
                model = flat
        strong[r] = {"model": model, "sense": _sense(m, model, facets), "kind": model.kind}
    if len(strong) < 2:
        return None
    _joined(m, label, strong, f, g, tol)
    keep = np.isin(label, sorted(strong))
    label[~keep] = -1
    given = label.copy()
    limit = REACH * edge
    late = set()  # the faces found that way
    beside = _beside(f, g, len(label))
    for turn_ in range(MOST_FACES):
        if tick is not None:
            tick(min(turn_ / 30.0, 0.9))
        label = _given(m, given, strong, f, g, limit)
        left = label < 0
        if not left.any():
            break
        # what is far from every face: a face of its own that came in strips
        root = pieces(np.where(left, -1, np.arange(len(label)) + 1), f, g)
        ids, sizes = np.unique(root[left], return_counts=True)
        if sizes.max() < FEW:
            label = _filled(label, f, g)
            break
        facets = np.flatnonzero(left & (root == ids[np.argmax(sizes)]))
        X = _points(m, facets)
        model = simplest(X, m.normal[facets], m.centroid[facets], tol)
        own = facets
        if model is None or model.kind != "cylinder" or turn(model, X) < 0.95:
            # (not a hole or a post: among all triangles that no face holds well, for the faces
            # beside a fillet reach over its edges, and the strip between them looks flat)
            loose = _given(m, given, strong, f, g, 0.7 * tol) < 0
            model, own = _most(m, np.flatnonzero(loose), facets, beside, f, g, tol, tick)
        if model is None and m.area[left].sum() <= SCRAPS * m.area.sum():
            label = _filled(label, f, g)
            break
        if model is None:
            return None  # (a part of it is on no face: a free form)
        r = count
        count += 1
        strong[r] = {"model": model, "sense": _sense(m, model, own), "kind": model.kind}
        given[own] = r
        late.add(r)
    else:
        return None
    before = set(strong)
    _joined(m, given, strong, f, g, tol)
    if set(strong) != before:
        label = _filled(_given(m, given, strong, f, g, limit), f, g)
        if (label < 0).any():
            return None
    for _round in range(ROUNDS):
        label = _smooth(m, label, f, g, beside)
        opened = _unpinched(m, label, f, g, a, b)
        if (opened == label).all():
            break
        label = opened
    names = np.unique(label)
    out = [strong[int(r)] for r in names]
    label = np.searchsorted(names, label)
    # (fitted again to its own points, those of the rounds left out)
    for r, info in enumerate(out):
        own = np.flatnonzero((label == r) & (given == names[r]))
        if int(names[r]) in late:  # (its middle only: as far as it holds, now)
            own = np.flatnonzero((label == r) & (np.abs(info["model"].distance(m.centroid)) <= 0.5 * tol))
        X = _points(m, own)
        model = fc.fit(info["kind"], X, m.normal[own], m.centroid[own])
        if model is not None and np.mean(np.abs(model.distance(X)) <= tol) > 0.95:
            out[r] = dict(info, model=model, sense=_sense(m, model, own))
    mine = np.where(given == names[label], label, len(out))
    out = fc.tidy(m, mine, out + [None], tol)[:-1]
    # (once more with the rounds given away: only now do the faces touch each other)
    fc._square(m, label, out, tol)
    _touching(m, label, mine, out, tol)
    fc._tangent(m, label, out, tol)
    P = moved(m, label, out)
    info = {"area": float(m.area[~keep].sum())}
    info["radius"], info["length"] = rounds(m, label, out, f, g, a, b, 2.0 * tol)
    far = np.zeros(len(m.F))
    for r, one in enumerate(out):
        i = np.flatnonzero(label == r)
        far[i] = np.abs(one["model"].distance(m.centroid[i]))
    # (of all but 1 in 500 triangles: strong noise leaves a few spikes)
    info["off"] = float(np.quantile(far, 0.998))
    if info["off"] > OFF * edge + 2.0 * tol:
        return None  # (a face far off the scan: better no solid than a wrong one)
    return P, label, out, info


def _touching(m, label, mine, models, tol):
    """A rounded corner between two flat faces touches both: its radius alone is fitted then.
    (A quarter of a turn, a few triangles high, tells radius and place badly: 5.7 and 0.15 mm
    off a face for a corner of 6.)"""
    near = fc._neighbour_regions(m, label)
    for r, info in enumerate(models):
        one = info["model"]
        facets = np.flatnonzero(mine == r)
        if one.kind != "cylinder" or not len(facets):
            continue
        X = _points(m, facets)
        if turn(one, X) > 0.6:
            continue
        found = []
        for q in sorted(near.get(r, ())):
            other = models[q]["model"]
            if other.kind != "plane" or abs(float(one.axis @ other.normal_)) > 1e-6:
                continue
            off = float((one.center - other.point) @ other.normal_)
            gap = abs(abs(off) - one.radius)
            if gap <= 4.0 * tol:
                found.append((gap, q, other, 1.0 if off >= 0 else -1.0))
        found.sort(key=lambda x: x[:2])
        pair = next(
            (
                (a, b)
                for i, a in enumerate(found)
                for b in found[i + 1 :]
                if abs(float(a[2].normal_ @ b[2].normal_)) < 0.94
            ),
            None,
        )
        if pair is None:
            continue
        # the axis at the radius from both: a straight line of places, one for each radius
        rows = np.array([pair[0][2].normal_, pair[1][2].normal_, one.axis])
        at = np.linalg.solve(
            rows,
            [
                float(pair[0][2].normal_ @ pair[0][2].point),
                float(pair[1][2].normal_ @ pair[1][2].point),
                float(one.axis @ one.center),
            ],
        )
        way = np.linalg.solve(rows, [pair[0][3], pair[1][3], 0.0])

        def off_by(radius):
            new = fc.Cylinder(at + radius * way, one.axis, radius)
            return float(np.median(np.abs(new.distance(X)))), new

        low, high = 0.6 * one.radius, 1.6 * one.radius
        for _round in range(4):
            tries = np.linspace(low, high, 25)
            k = int(np.argmin([off_by(t)[0] for t in tries]))
            low, high = tries[max(k - 1, 0)], tries[min(k + 1, 24)]
        off, new = off_by(0.5 * (low + high))
        if off <= max(SURE * tol, 1.3 * float(np.median(np.abs(one.distance(X))))):
            models[r] = dict(info, model=new)


def rounds(m, label, models, f, g, a, b, least):
    """(typical radius or None, total length) of the edges the scan has rounded: a round of
    radius r between two faces that turn by an angle t lies r (1 - cos(t / 2)) off both of them
    at its middle, where one face's triangles now meet the other's."""
    apart = label[f] != label[g]
    pair = np.minimum(label[f], label[g]) * len(models) + np.maximum(label[f], label[g])
    long = np.linalg.norm(m.P[a] - m.P[b], axis=1)
    found = []
    for k in np.unique(pair[apart]).tolist():
        i = np.flatnonzero(apart & (pair == k))
        if len(i) < 8:
            continue
        X = m.P[np.unique(np.r_[a[i], b[i]])]
        one, two = models[k // len(models)]["model"], models[k % len(models)]["model"]
        cosine = np.abs((one.normal(X) * two.normal(X)).sum(axis=1))
        half = 0.5 * math.acos(min(float(np.median(cosine)), 1.0))
        if half < math.radians(15.0):
            continue  # (they touch: no edge)
        depth = 0.5 * float(np.median(np.abs(one.distance(X))) + np.median(np.abs(two.distance(X))))
        if depth > least:
            # (the zigzag of the triangles' edges is about 1.2 times as long as the edge)
            found.append((depth / (1.0 - math.cos(half)), float(long[i].sum()) / 1.2))
    if not found:
        return None, 0.0
    found.sort()
    total = sum(x[1] for x in found)
    left = 0.5 * total
    for radius, size in found:
        left -= size
        if left <= 0:
            break
    return radius, total


def _joined(m, label, strong, f, g, tol):
    """Neighbouring pieces of one surface made one (label and strong are changed): a bore found
    as two halves would keep a jagged line between them."""
    apart = (label[f] != label[g]) & (label[f] >= 0) & (label[g] >= 0)
    pairs = np.unique(np.sort(np.column_stack([label[f[apart]], label[g[apart]]]), axis=1), axis=0)
    into = {r: r for r in strong}
    for r, q in pairs.tolist():
        if r not in into or q not in into:
            continue
        while into[r] != r:
            r = into[r]
        while into[q] != q:
            q = into[q]
        if r == q or strong[r]["kind"] != strong[q]["kind"] or strong[r]["sense"] != strong[q]["sense"]:
            continue
        kind = strong[r]["kind"]
        both = np.flatnonzero((label == r) | (label == q))
        X = _points(m, both)
        if np.mean(np.abs(strong[r]["model"].distance(X)) <= 4.0 * tol) < 0.9 and np.mean(
            np.abs(strong[q]["model"].distance(X)) <= 4.0 * tol
        ) < 0.9:
            continue  # (nowhere near one surface)
        model = fc.fit(kind, X, m.normal[both], m.centroid[both])
        if model is None or np.mean(np.abs(model.distance(X)) <= tol) < 0.95:
            continue
        strong[r] = {"model": model, "sense": _sense(m, model, both), "kind": kind}
        label[label == q] = r
        into[q] = r
        del strong[q]


def _most(m, facets, seeds, beside, f, g, tol, tick=None):
    """(model, its triangles) of the surface that holds the most of `facets`, tried from small
    patches at some of `seeds` (the RANSAC idea, places spread evenly); (None, None) when none
    holds FEW of them."""
    inside = np.zeros(len(m.F), bool)
    inside[facets] = True
    some = facets[:: max(1, len(facets) // SAMPLE)]  # (tried on these; the winner on all)

    def held(model, on, sense=None):
        way = (model.normal(m.centroid[on]) * m.normal[on]).sum(axis=1)
        if sense is None:
            sense = 1.0 if way.sum() >= 0 else -1.0
        # (within the tolerance for most of a noisy face, and facing its way)
        return (np.abs(model.distance(m.centroid[on])) <= 0.7 * tol) & (sense * way > 0.92)

    def fitted(kind, on):
        X = _points(m, on)
        return fc.fit(kind, X[:: max(1, len(X) // 400)], m.normal[on], m.centroid[on], 12)

    where = np.intersect1d(seeds, facets)
    if not len(where):
        return None, None
    where = where[np.unique(np.linspace(0, len(where) - 1, SEEDS).astype(int))]
    tried = []  # (at most this much area, weighed; kind; model)
    for seed in where.tolist():
        if tick is not None:
            tick(0.9)
        patch, seen, at = [seed], {seed}, 0
        for size in PATCHES:
            while at < len(patch) and len(patch) < size:
                for q in beside[patch[at]].tolist():
                    if q >= 0 and inside[q] and q not in seen:
                        seen.add(q)
                        patch.append(q)
                at += 1
            for kind in LIKELY:
                model = fitted(kind, np.array(patch))
                for _again in range(3):
                    on = some[held(model, some)] if model is not None else ()
                    if len(on) < 10:
                        model = None
                        break
                    model = fitted(kind, on)
                if model is not None:
                    share = len(facets) / float(len(some))
                    score = share * float(m.area[some[held(model, some)]].sum())
                    tried.append((LIKELY[kind] * score, len(tried), kind, model))
    both = inside[f] & inside[g]
    f, g = f[both], g[both]

    def piece(model):
        """(area, triangles) of the biggest connected piece the surface holds."""
        on = facets[held(model, facets)]
        if len(on) < FEW:
            return 0.0, on
        label = np.arange(len(m.F)) + 1
        label[on] = 0
        root = pieces(label, f, g)[on]
        size = np.bincount(root, m.area[on])
        on = on[root == int(np.argmax(size))]
        return float(size.max()) if len(on) >= FEW else 0.0, on

    # (a simpler surface wins unless another holds clearly more: of a round of 6 mm a flat
    # strip holds a third, of a flat face with rounds along it nearly as much as any)
    best = (0.0, None, None)
    for most, _n, kind, model in sorted(tried, key=lambda x: (-x[0], x[1])):
        if 1.1 * most <= best[0]:
            break
        size, on = piece(model)
        for _again in range(2):  # (fitted again to that piece alone)
            new = fitted(kind, on) if size else None
            size_, on_ = piece(new) if new is not None else (0.0, None)
            if size_ <= size:
                break
            size, on, model = size_, on_, new
        if size and kind != "plane" and _hardly_round(model, m.centroid[on]):
            continue
        if LIKELY[kind] * size > best[0]:
            best = (LIKELY[kind] * size, model, on)
    return best[1], best[2]


def _given(m, given, strong, f, g, limit):
    """Each triangle without a face gets the nearest of the faces a few triangles away (-1:
    none within the limit)."""
    label = given.copy()
    open_ = given < 0
    best = np.full(len(given), np.inf)
    for r, info in strong.items():
        near = given == r
        if not near.any():
            continue
        for _hop in range(HOPS):
            new = near.copy()
            new[f[near[g]]] = True
            new[g[near[f]]] = True
            near = near | (new & open_)
        i = np.flatnonzero(near & open_)
        if not len(i):
            continue
        d = np.abs(info["model"].distance(m.centroid[i]))
        facing = info["sense"] * (info["model"].normal(m.centroid[i]) * m.normal[i]).sum(axis=1)
        d = np.where((d > limit) | (facing < FACING), np.inf, d)
        better = d < best[i]
        best[i[better]] = d[better]
        label[i[better]] = r
    return label


def _filled(label, f, g):
    """The last loose triangles (-1) take a neighbour's face, from the outside in."""
    label = label.copy()
    while (label < 0).any():
        i = np.flatnonzero((label[f] < 0) & (label[g] >= 0))
        j = np.flatnonzero((label[g] < 0) & (label[f] >= 0))
        if not len(i) and not len(j):
            break
        old = label.copy()
        label[f[i]] = old[g[i]]
        label[g[j]] = old[f[j]]
    return label


def _beside(f, g, count):
    """The (at most) three triangles beside each one; -1 where there is none."""
    x, y = np.r_[f, g], np.r_[g, f]
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    step = np.arange(len(x)) - np.searchsorted(x, x)
    out = np.full((count, 3), -1)
    keep = step < 3
    out[x[keep], step[keep]] = y[keep]
    return out


def _smooth(m, label, f, g, beside):
    """Islands and single teeth of one face inside another join it."""
    for _round in range(12):
        new = label.copy()
        side = np.where(beside >= 0, label[beside], -1)
        for p, q in ((0, 1), (0, 2), (1, 2)):  # (a tooth: two sides on the same other face)
            same = (side[:, p] == side[:, q]) & (side[:, p] >= 0) & (side[:, p] != label)
            new[same] = side[same, p]
        root = pieces(label, f, g)
        size = np.bincount(root, m.area, len(label))[root]
        most = np.zeros(label.max() + 1)
        np.maximum.at(most, label, size)
        lone = size < most[label]
        if lone.any():  # (an island: the neighbour it has the longest border with)
            i = np.flatnonzero(lone)
            piece = np.repeat(root[i], 3)
            other = side[i].reshape(-1)
            keep = (other >= 0) & (other != np.repeat(label[i], 3))
            pair, many = np.unique(
                piece[keep] * (len(most) + 1) + other[keep], return_counts=True
            )
            into = label.copy()  # (by piece)
            for k in np.argsort(many, kind="stable").tolist():
                into[pair[k] // (len(most) + 1)] = pair[k] % (len(most) + 1)
            new[i] = into[root[i]]
        if (new == label).all():
            break
        label = new
    return label


def _unpinched(m, label, f, g, a, b):
    """Where a face touches itself at a point (its triangles round the point come in two
    runs), the narrower gap between them joins it: its outline would cross itself there."""
    label = label.copy()
    apart = np.flatnonzero(label[f] != label[g])
    seen = {}
    for e in apart.tolist():
        for p in (int(a[e]), int(b[e])):
            for r in (int(label[f[e]]), int(label[g[e]])):
                seen[p, r] = seen.get((p, r), 0) + 1
    bad = sorted({p for (p, _r), n in seen.items() if n > 2})
    if not bad:
        return label
    flat = m.F.reshape(-1)
    order = np.argsort(flat, kind="stable")
    start = np.searchsorted(flat[order], np.arange(len(m.P) + 1))
    for p in bad:
        fan = (order[start[p] : start[p + 1]] // 3).tolist()
        after = {}  # (round the point: from one triangle to the next)
        for i in fan:
            t = m.F[i].tolist()
            k = t.index(p)
            after[t[(k + 1) % 3]] = (i, t[(k + 2) % 3])
        ring, at = [], next(iter(after))
        while at in after and len(ring) < len(fan):
            i, at = after[at]
            ring.append(i)
        if len(ring) != len(fan):
            continue
        runs = []
        for i in ring:
            if runs and label[runs[-1][0]] == label[i]:
                runs[-1].append(i)
            else:
                runs.append([i])
        if len(runs) > 1 and label[runs[0][0]] == label[runs[-1][0]]:
            runs[0] = runs.pop() + runs[0]
        names = [int(label[run[0]]) for run in runs]
        gaps = [
            (float(m.area[run].sum()), k)
            for k, run in enumerate(runs)
            if names[k - 1] == names[(k + 1) % len(runs)] and names.count(names[k - 1]) > 1
        ]
        if gaps:
            k = min(gaps)[1]
            label[runs[k]] = names[k - 1]
    return label


def moved(m, label, models):
    """The points on their surfaces: one inside a face on it, an edge's on both, a corner's on
    all that meet there."""
    P = m.P.copy()
    key = np.unique(m.F.reshape(-1) * (len(models) + 1) + np.repeat(label, 3))
    point, r = key // (len(models) + 1), key % (len(models) + 1)
    groups = {}
    start = np.flatnonzero(np.r_[True, point[1:] != point[:-1]])
    for i, j in zip(start.tolist(), start[1:].tolist() + [len(point)]):
        groups.setdefault(tuple(r[i:j].tolist()), []).append(int(point[i]))
    for rs, ids in groups.items():
        ids = np.array(ids)
        P[ids] = fc.settle([models[k]["model"] for k in rs], m.P[ids])
    return P
