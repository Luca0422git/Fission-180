# SPDX-License-Identifier: LGPL-2.1-or-later
"""The numpy side of drawing big mesh bodies (mesh_fast): the triangles put in an order where
neighbours lie together and cut into small pieces, their corners and flat normals laid out the
way a graphics card reads them, face colours, and the check behind the browser's warning beside
a mesh body. No FreeCAD, no Coin: it can run in a background thread.

`points` is (n, 3) float32, `faces` (m, 3) whole numbers.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from .i18n import tjoin, tr, trn

LEAF = 4096  # triangles in one piece at most: what a pick looks at, what is skipped off screen
SMALL = 256  # and at least
PIECES = 500  # about this many of them, in between
GROUP = 16  # pieces under one shared box
BLOCK = 1 << 17  # triangles worked on at a time (numpy lets other threads run in between)


def _np():
    import numpy

    return numpy


def on_threads(work, jobs, threads=None):
    """[work(job)] on a few threads (numpy lets them run side by side)."""
    jobs = list(jobs)
    threads = threads or min(4, os.cpu_count() or 1, len(jobs) or 1)
    if threads <= 1:
        return [work(job) for job in jobs]
    with ThreadPoolExecutor(threads) as pool:
        return list(pool.map(work, jobs))


def _blocks(count, work, threads=None, step=BLOCK):
    """work(first, last) for every block of `count` triangles, on a few threads."""
    spans = [(k, min(count, k + step)) for k in range(0, count, step)]
    on_threads(lambda span: work(*span), spans, threads)


MANY_KEYS = 1 << 19  # numbers: more of them are sorted on a few threads


def order_of(key):
    """numpy's argsort(key, kind="stable"); millions of numbers in four parts side by side."""
    np = _np()
    if len(key) < MANY_KEYS:
        return np.argsort(key, kind="stable")
    some = np.sort(key[:: len(key) // 4096])
    cuts = some[[len(some) // 4, len(some) // 2, 3 * len(some) // 4]]
    part = np.zeros(len(key), dtype=np.uint8)
    for cut in cuts:
        part += key >= cut

    def one(k):
        which = np.flatnonzero(part == k)
        return which[np.argsort(key[which], kind="stable")]

    return np.concatenate(on_threads(one, range(4)))


# -- the order and the pieces ---------------------------------------------------------------------
def _spread(v):
    """The ten low bits of v, two empty bits after each."""
    v = (v | (v << 16)) & 0x030000FF
    v = (v | (v << 8)) & 0x0300F00F
    v = (v | (v << 4)) & 0x030C30C3
    return (v | (v << 2)) & 0x09249249


def cell_codes(points):
    """A number for each point: points with near numbers lie near each other (the box around
    all points cut 1024 times each way, its cells counted in Z order)."""
    np = _np()
    p = np.asarray(points, dtype=np.float32).reshape(-1, 3)
    if not len(p):
        return np.zeros(0, dtype=np.uint32)
    low, high = p.min(axis=0), p.max(axis=0)
    size = float((high - low).max()) or 1.0
    if not np.isfinite(size):
        return np.zeros(len(p), dtype=np.uint32)
    cells = np.clip((p - low) * (1023.0 / size), 0, 1023).astype(np.uint32)
    return _spread(cells[:, 0]) | (_spread(cells[:, 1]) << 1) | (_spread(cells[:, 2]) << 2)


def near_order(points, faces):
    """The triangles' numbers in an order where neighbours lie together."""
    np = _np()
    if not len(faces):
        return np.zeros(0, dtype=np.int64)
    code = cell_codes(points)[faces[:, 0]]
    # two passes over 16 bits each: numpy counts those instead of comparing, 5 times faster
    first = np.argsort((code & 0xFFFF).astype(np.uint16), kind="stable")
    second = np.argsort((code >> 16).astype(np.uint16)[first], kind="stable")
    return first[second]


def pieces(count, leaf=None, group=GROUP):
    """[[(first triangle, triangles), ...], ...]: the pieces, `group` of them together."""
    leaf = leaf or min(LEAF, max(SMALL, count // PIECES))
    spans = [(k, min(leaf, count - k)) for k in range(0, count, leaf)]
    return [spans[k : k + group] for k in range(0, len(spans), group)]


# -- what the card gets ---------------------------------------------------------------------------
def fill_corners(points, faces, order, corners, normals, threads=None):
    """Writes the three corners of every triangle, in `order`, to `corners` and its flat
    normal, once for each corner, to `normals` (both (m, 3, 3) float32)."""
    np = _np()

    def block(first, last):
        tri = points[faces[order[first:last]]]
        corners[first:last] = tri
        a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        n = np.empty_like(a)
        n[:, 0] = a[:, 1] * b[:, 2] - a[:, 2] * b[:, 1]
        n[:, 1] = a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]
        n[:, 2] = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        length = np.sqrt(np.einsum("ij,ij->i", n, n))
        length[~(length > 0)] = 1.0
        n /= length[:, None]
        normals[first:last] = n[:, None, :]

    _blocks(len(order), block, threads)


def packed_colours(rgb, transparency=0.0):
    """(k, 3) colours of 0 to 1 as Coin's packed ones (0xRRGGBBAA)."""
    np = _np()
    c = (np.clip(np.asarray(rgb, dtype=np.float32).reshape(-1, 3), 0, 1) * 255.0 + 0.5).astype(
        np.uint32
    )
    alpha = int(min(1.0, max(0.0, 1.0 - float(transparency))) * 255.0 + 0.5)
    return (c[:, 0] << 24) | (c[:, 1] << 16) | (c[:, 2] << 8) | np.uint32(alpha)


def fill_colours(packed, faces, order, out, by_corner=False):
    """Writes each corner's packed colour to `out` (3 m whole numbers): its face's, or with
    `by_corner` its point's."""
    np = _np()
    if by_corner:
        out[:] = packed[faces[order]].reshape(-1)
    else:
        out[:] = np.repeat(packed[order], 3)


# -- a selection box on the screen ----------------------------------------------------------------
def on_screen(points, matrix, width, height):
    """(n, 2) pixels of points: `matrix` is the camera's (Coin's order: the point times the
    matrix), its square from -1 to 1 the view of width by height pixels. A point behind the
    eye is nowhere: not a number, which is inside no box."""
    np = _np()
    p, m = np.asarray(points, dtype=np.float64), np.asarray(matrix, dtype=np.float64)
    out = p @ m[:3, :2] + m[3, :2]
    depth = p @ m[:3, 3] + m[3, 3]
    depth[depth < 1e-12] = np.nan
    out /= depth[:, None]
    return (out + 1.0) * 0.5 * np.array([width, height], dtype=np.float64)


def corners(points):
    """The eight corners of the box round some points."""
    np = _np()
    ends = (points.min(axis=0), points.max(axis=0))
    return np.array([[ends[i][0], ends[j][1], ends[k][2]]
                     for i in (0, 1) for j in (0, 1) for k in (0, 1)], dtype=np.float64)


def _outer(p, ways=16):
    """The points that can be corners of the shape around all of them: those outside the
    polygon of the farthest points in `ways` directions (nearly all lie inside it)."""
    np = _np()
    x, y = p[:, 0], p[:, 1]
    far = []
    for turn in np.arange(ways) * (2 * np.pi / ways):
        far.append(int(np.argmax(x * np.cos(turn) + y * np.sin(turn))))
    ring = p[far]
    out = np.zeros(len(p), dtype=bool)
    out[far] = True
    for (x0, y0), (x1, y1) in zip(ring, np.roll(ring, -1, axis=0)):
        if x0 != x1 or y0 != y1:
            out |= (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0) < 0
    return p[out]


def rim(screen):
    """The corners of the smallest polygon without dents around screen points, in order."""
    np = _np()
    p = np.asarray(screen, dtype=np.float64)
    if len(p) > 1000:
        p = _outer(p)
    if len(p) > 5000:
        p = _outer(p, 128)
    points = sorted(set(map(tuple, p.tolist())))
    if len(points) < 3:
        return points

    def half(run):
        out = []
        for q in run:
            while len(out) > 1 and (
                (out[-1][0] - out[-2][0]) * (q[1] - out[-2][1])
                <= (out[-1][1] - out[-2][1]) * (q[0] - out[-2][0])
            ):
                out.pop()
            out.append(q)
        return out[:-1]

    return half(points) + half(points[::-1])


def _inside(screen, poly):
    """Which screen points lie inside the polygon."""
    np = _np()
    x, y = screen[:, 0], screen[:, 1]
    inside = np.zeros(len(screen), dtype=bool)
    for (x0, y0), (x1, y1) in zip(poly, list(poly[1:]) + [poly[0]]):
        if y0 != y1:
            inside ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return inside


def _upright(poly):
    """A plain box (a lasso is not one)."""
    return len(poly) == 4 and len({p[0] for p in poly}) == 2 == len({p[1] for p in poly})


def boxed_early(screen, poly):
    """What the corners of the box round a body tell about a selection box: True (it holds
    the whole body), False (it is nowhere near), None (look at the body itself)."""
    from . import selection_core

    np = _np()
    if not np.isfinite(screen).all():
        return None
    square = np.asarray(poly, dtype=np.float64)
    low, high = square.min(axis=0), square.max(axis=0)
    least, most = screen.min(axis=0), screen.max(axis=0)
    if (least > high).any() or (most < low).any():
        return False
    if selection_core.element_selected(rim(screen), [], poly, "window"):
        return True
    return None


def boxed(screen, faces, poly, crossing):
    """Whether a selection box (a polygon of screen points) takes a mesh: it holds all of it,
    or, `crossing`, touches any triangle."""
    from . import selection_core

    np = _np()
    if not len(faces):
        return False
    square = np.asarray(poly, dtype=np.float64)
    low, high = square.min(axis=0), square.max(axis=0)
    if not crossing:
        if not ((screen.min(axis=0) >= low).all() and (screen.max(axis=0) <= high).all()):
            return False
        if _upright(poly):
            return True
        return selection_core.element_selected(rim(screen), [], poly, "window")
    near = screen[((screen >= low) & (screen <= high)).all(axis=1)]
    if len(near) and _upright(poly):
        return True
    if _inside(near[:: max(1, len(near) // 5000)], poly).any() or _inside(near, poly).any():
        return True
    # no corner in the box: a triangle's side through it, or the box inside one triangle
    f = np.asarray(faces)
    a, b, c = (screen[f[:, k]] for k in range(3))
    over = np.flatnonzero(
        ((np.minimum(np.minimum(a, b), c) <= high) & (np.maximum(np.maximum(a, b), c) >= low))
        .all(axis=1)
    )
    for k in over[:20000]:
        tri = [tuple(a[k]), tuple(b[k]), tuple(c[k])]
        sides = list(zip(tri, tri[1:] + tri[:1]))
        if selection_core.element_selected(tri, sides, poly, "crossing", tri):
            return True
    return False


# -- is the body closed? (the browser's warning) --------------------------------------------------
def labels(count, a, b):
    """For `count` things joined in pairs a[i] - b[i]: each one's group, named by the lowest
    number in it."""
    np = _np()
    lab = np.arange(count, dtype=np.int64)
    a, b = np.asarray(a, dtype=np.int64), np.asarray(b, dtype=np.int64)
    while len(a):
        la, lb = lab[a], lab[b]
        apart = la != lb
        if not apart.any():
            break
        a, b, la, lb = a[apart], b[apart], la[apart], lb[apart]
        # a group always joins a lower one: no circles, whichever pair is written last
        lab[np.maximum(la, lb)] = np.minimum(la, lb)
        while True:
            up = lab[lab]
            if np.array_equal(up, lab):
                break
            lab = up
    return lab


def parts(count, faces):
    """For the triangles of a mesh of `count` points: (which separate part each is of, how many parts there are),
    the parts numbered by their lowest point. The same as labels() of their sides, several times quicker for a big
    mesh whose neighbours have numbers near each other: block by block, then what the blocks share."""
    np = _np()
    lab = np.arange(count, dtype=np.int64)
    if not len(faces):
        return np.zeros(0, dtype=np.int64), 0

    def block(span):
        f = np.asarray(faces[span[0] : span[1]], dtype=np.int64)
        low = int(f.min())
        f = f - low
        return low, labels(int(f.max()) + 1, np.concatenate((f[:, 0], f[:, 1])), np.concatenate((f[:, 1], f[:, 2])))

    spans = [(k, min(len(faces), k + BLOCK)) for k in range(0, len(faces), BLOCK)]
    one, two = [], []
    for k in range(0, len(spans), 8):  # (not all at a time: that would be a second copy of everything)
        for low, new in on_threads(block, spans[k : k + 8]):
            own = np.arange(low, low + len(new))
            old, new = lab[low : low + len(new)], new + low
            both = (old != own) & (new != own) & (old != new)
            if both.any():
                pair = np.unique(old[both] * count + new[both])
                one.append(pair // count)
                two.append(pair % count)
            # (always to a lower number, so no circles: old names stay, and lead on to lower ones)
            fresh = np.where(old == own, new, old)
            lab[low : low + len(new)] = fresh
            lab[low : low + len(new)] = lab[fresh]

    def to_the_end(lab):
        while True:
            up = lab[lab]
            if np.array_equal(up, lab):
                return lab
            lab = up

    lab = to_the_end(lab)
    if one:
        a, b = np.concatenate(one), np.concatenate(two)
        while True:
            la, lb = lab[a], lab[b]
            apart = la != lb
            if not apart.any():
                break
            a, b, la, lb = a[apart], b[apart], la[apart], lb[apart]
            lab[np.maximum(la, lb)] = np.minimum(la, lb)
            lab = to_the_end(lab)
    of = lab[np.asarray(faces)[:, 0]]
    there = np.zeros(count, dtype=bool)
    there[of] = True
    number = np.cumsum(there) - 1
    return number[of], int(number[-1]) + 1


AT_A_TIME = 1 << 13  # triangles whose numbers fit in the processor's own memory: four times quicker


def six_volumes(points, faces, middle):
    """Six times the volume between each triangle and the point `middle` (less than 0: it faces it)."""
    np = _np()
    p, six = np.asarray(points).astype(float) - middle, np.empty(len(faces))

    def work(first, last):
        a, b, c, cross = (np.empty((AT_A_TIME, 3)) for _ in range(4))
        for k in range(first, last, AT_A_TIME):
            f = faces[k : min(k + AT_A_TIME, last)]
            n = len(f)
            for corner, out in enumerate((a, b, c)):
                np.take(p, f[:, corner], axis=0, out=out[:n], mode="clip")  # (clip: without a copy in between)
            for x in range(3):
                y, z = (x + 1) % 3, (x + 2) % 3
                cross[:n, x] = b[:n, y] * c[:n, z] - b[:n, z] * c[:n, y]
            np.einsum("ij,ij->i", a[:n], cross[:n], out=six[k : k + n])

    _blocks(len(faces), work)
    return six


def _edges(faces, count):
    """Every triangle's three edges as one number each: as it runs, and the other way."""
    np = _np()
    f = np.asarray(faces, dtype=np.int64)
    start = f.reshape(-1)
    end = f[:, (1, 2, 0)].reshape(-1)
    return start * count + end, end * count + start


def check(points, faces):
    """What the browser's warning needs:

    closed      every edge has two triangles, running opposite ways
    holes       loops of open edges, and `open_edges`, the number of those edges
    flipped     some triangles face the other way than their neighbours
    crowded     the number of edges with more than two triangles
    inside_out  the number of separate parts whose faces point inward (a hollow's inside
                wall rightly does), and `parts`, the number of separate parts
    """
    np = _np()
    p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    f = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    n = max(1, len(p))
    ahead, back = _edges(f, n)
    ahead.sort()
    back.sort()
    twice = bool(np.any(ahead[1:] == ahead[:-1]))
    found = {"closed": False, "holes": 0, "open_edges": 0, "flipped": False, "crowded": 0}
    found.update({"parts": 0, "inside_out": 0})
    if not twice and np.array_equal(ahead, back):
        found["closed"] = True
        del ahead, back
        found["parts"], found["inside_out"] = _inside_out(p, f)
        return found
    del ahead, back
    low, high = np.minimum(f, f[:, (1, 2, 0)]), np.maximum(f, f[:, (1, 2, 0)])
    both = (low * n + high).reshape(-1)
    order = np.argsort(both, kind="stable")
    line = both[order]
    fresh = np.flatnonzero(np.concatenate(([True], line[1:] != line[:-1])))
    uses = np.diff(np.append(fresh, len(line)))
    found["crowded"] = int(np.count_nonzero(uses > 2))
    open_edges = line[fresh[uses == 1]]
    found["open_edges"] = len(open_edges)
    if len(open_edges):
        ends = np.unique(np.concatenate((open_edges // n, open_edges % n)))
        a = np.searchsorted(ends, open_edges // n)
        b = np.searchsorted(ends, open_edges % n)
        found["holes"] = int(len(np.unique(labels(len(ends), a, b))))
    pairs = fresh[uses == 2]
    forward = (f <= f[:, (1, 2, 0)]).reshape(-1)[order]
    found["flipped"] = bool(np.any(forward[pairs] == forward[pairs + 1]))
    return found


def _inside_out(p, f):
    """(separate parts, how many of them must be turned over) of a closed mesh: an outermost
    part that faces in, with everything inside it."""
    np = _np()
    if not len(f):
        return 0, 0
    middle = p.mean(axis=0)
    part, many = parts(len(p), f)
    volumes = np.bincount(part, weights=six_volumes(p, f, middle), minlength=many) / 6.0
    if many == 1 or np.all(volumes >= 0):
        return many, int(np.count_nonzero(volumes < 0)) if many == 1 else 0
    if many > MANY_PARTS:  # (each part's place takes a look at every triangle)
        return many, 0 if volumes[np.argmax(np.abs(volumes))] > 0 else many
    a, b, c = (p[f[:, k]] - middle for k in range(3))
    first = np.full(many, -1, dtype=np.int64)
    first[part[::-1]] = f[::-1, 0]
    turn = 0
    for i in range(many):
        around = _around(p[first[i]], a, b, c, part, many, middle)
        around = [j for j in around if j != i and abs(volumes[j]) >= abs(volumes[i])]
        outermost = max(around, key=lambda j: abs(volumes[j])) if around else i
        turn += bool(volumes[outermost] < 0)
    return many, turn


MANY_PARTS = 40


def _around(probe, a, b, c, part, count, middle):
    """The parts the point `probe` lies inside of: a line from it leaves them through an odd
    number of triangles."""
    np = _np()
    line = np.array([0.5773, 0.7071, 0.4082])  # (no flat face of a part runs along it)
    s = probe - middle
    e1, e2 = b - a, c - a
    h = np.cross(line, e2)
    det = np.einsum("ij,ij->i", e1, h)
    with np.errstate(divide="ignore", invalid="ignore"):
        d = s - a
        u = np.einsum("ij,ij->i", d, h) / det
        q = np.cross(d, e1)
        v = q @ line / det
        t = np.einsum("ij,ij->i", e2, q) / det
        hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
    times = np.bincount(part[hit], minlength=count)
    return [int(j) for j in np.flatnonzero(times % 2)]


def look_closer(found, points, faces):
    """Puts in check()'s answer what a dialog says about a body too: faces of no area
    (`degenerate`), second copies of a face (`duplicated`), `parts` also of an open body."""
    from . import mesh_core

    np = _np()
    p, f = np.asarray(points, dtype=np.float64), np.asarray(faces, dtype=np.int64)
    twice = (f[:, 0] == f[:, 1]) | (f[:, 1] == f[:, 2]) | (f[:, 0] == f[:, 2])
    a, b, c = (p[f[:, k]] for k in range(3))
    areas = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    found["degenerate"] = int(np.count_nonzero(areas <= 1e-12))
    found["duplicated"] = int(len(f) - np.count_nonzero(twice) - len(mesh_core._good_facets(f)))
    if not found["parts"]:
        ends = np.concatenate((f[:, 0], f[:, 1])), np.concatenate((f[:, 1], f[:, 2]))
        found["parts"] = int(len(np.unique(labels(len(p), *ends)[f[:, 0]])))


def analysis(found):
    """check()'s answer after look_closer in the words of mesh.analyze."""
    turned, parts = found["inside_out"], found["parts"]
    return {
        "closed": found["closed"],
        "holes": found["holes"],
        "open_edges": found["open_edges"],
        "non_manifold": found["crowded"],
        "flipped": found["flipped"],
        "shells": parts,
        "degenerate": found["degenerate"],
        "duplicated": found["duplicated"],
        "inside_out": bool(turned) and turned == parts,
        "inside_out_parts": turned if turned != parts else 0,
    }


def note(found):
    """The browser's words for check()'s answer, or None when the body is fine."""
    if found["closed"]:
        if not found["inside_out"]:
            return None
        if found["inside_out"] == found["parts"]:
            return tr("Inside out (all the faces point inward): MESH > Reverse Normal, or Repair.")
        turned = found["inside_out"]
        return (
            trn("{n} of its separate parts is inside out (the faces point inward): MESH > Repair.", "{n} of its separate parts are inside out (the faces point inward): MESH > Repair.", turned)
        )
    parts = []
    if found["holes"]:
        parts.append(trn("{n} hole", "{n} holes", found["holes"]))
    if found["flipped"]:
        parts.append(tr("flipped faces"))
    if found["crowded"]:
        parts.append(tr("edges with more than two faces"))
    return tr(
        "Not closed ({problems}): right-click > Repair, or MESH > Repair.",
        problems=tjoin(", ", parts or [tr("open edges")]),
    )
