# SPDX-License-Identifier: LGPL-2.1-or-later
"""mesh_boolean_core._box_pairs as it is to be (for bytes.py)."""
import numpy as np

PAIRS_AT_ONCE = 2000000


def _box_pairs(lo, hi, sa, sb, same):
    """Pairs (i, j) of triangles (from sa and sb; i < j when both are from one set) whose
    boxes meet, found on a grid of cells about one triangle big."""
    empty = (np.zeros(0, np.int64), np.zeros(0, np.int64))
    if not len(sa) or not len(sb):
        return empty
    la, ha, lb, hb = lo[sa], hi[sa], lo[sb], hi[sb]
    glo = np.maximum(la.min(axis=0), lb.min(axis=0))
    ghi = np.minimum(ha.max(axis=0), hb.max(axis=0))
    if np.any(glo > ghi):
        return empty
    ka_ = np.nonzero(np.all(la <= ghi, axis=1) & np.all(ha >= glo, axis=1))[0]
    kb_ = np.nonzero(np.all(lb <= ghi, axis=1) & np.all(hb >= glo, axis=1))[0]
    sa, sb = sa[ka_], sb[kb_]
    if not len(sa) or not len(sb):
        return empty
    ext = np.concatenate([(hi[sa] - lo[sa]).max(axis=1), (hi[sb] - lo[sb]).max(axis=1)])
    size = float(np.median(ext))
    span = float((ghi - glo).max())
    if size <= 0:
        size = span if span > 0 else 1.0
    size = max(size, span / 512.0) if span > 0 else size
    found_a, found_b = [], []
    # A triangle over many cells is looked for on a grid of bigger cells, and so on. (Each against every other one, as before
    # 2026-12-24, took five of the eight minutes of an optimized part with big flat faces beside a fine smooth surface.)
    todo, at_once = [(sa, sb, size, same)], PAIRS_AT_ONCE
    while todo:
        one, two, size, alike = todo.pop()
        big_one, big_two = _grid_pairs(lo, hi, one, two, glo, ghi, size, alike, at_once, found_a, found_b)
        at_once = max(1, PAIRS_AT_ONCE // 10)  # (many small ones in each bigger cell: no more memory for them than before)
        if big_one.any():
            todo.append((one[big_one], two, 4.0 * size, False))
        if big_two.any() and not alike:  # (alike: the same triangles again)
            todo.append((one[~big_one], two[big_two], 4.0 * size, False))
    if not found_a:
        return empty
    ia = np.concatenate(found_a).astype(np.int64)
    ib = np.concatenate(found_b).astype(np.int64)
    if same:
        ia, ib = np.minimum(ia, ib), np.maximum(ia, ib)
        keep = ia != ib
        ia, ib = ia[keep], ib[keep]
    big = int(len(lo)) + 1
    code = np.unique(ia * big + ib)
    ia, ib = code // big, code % big
    keep = np.all(lo[ia] <= hi[ib], axis=1) & np.all(lo[ib] <= hi[ia], axis=1)
    return ia[keep], ib[keep]


def _grid_pairs(lo, hi, sa, sb, glo, ghi, size, same, at_once, found_a, found_b):
    """Put the pairs whose boxes meet into found_a and found_b, but for triangles over more than 64 cells of `size`: which
    ones of sa and of sb those are comes back."""
    dims = np.maximum(1, np.floor((ghi - glo) / size).astype(np.int64) + 1)

    def cells(ids):
        c0 = np.clip(np.floor((lo[ids] - glo) / size).astype(np.int64), 0, dims - 1)
        c1 = np.clip(np.floor((hi[ids] - glo) / size).astype(np.int64), 0, dims - 1)
        return c0, c1 - c0 + 1

    def expand(ids, c0, n):
        count = n[:, 0] * n[:, 1] * n[:, 2]
        owner = np.repeat(np.arange(len(ids)), count)
        start = np.repeat(np.cumsum(count) - count, count)
        local = np.arange(int(count.sum())) - start
        nx, ny = n[owner, 0], n[owner, 1]
        dx = local % nx
        dy = (local // nx) % ny
        dz = local // (nx * ny)
        cx, cy, cz = c0[owner, 0] + dx, c0[owner, 1] + dy, c0[owner, 2] + dz
        return (cx + dims[0] * (cy + dims[1] * cz)), ids[owner]

    c0a, na = cells(sa)
    c0b, nb = cells(sb)
    big_a = na.prod(axis=1) > 64
    big_b = nb.prod(axis=1) > 64
    ka, ta = expand(sa[~big_a], c0a[~big_a], na[~big_a])
    kb, tb = expand(sb[~big_b], c0b[~big_b], nb[~big_b])
    if len(ka) and len(kb):
        order = np.argsort(kb, kind="stable")
        kb, tb = kb[order], tb[order]
        first = np.searchsorted(kb, ka, side="left")
        last = np.searchsorted(kb, ka, side="right")
        count = last - first
        # (in portions, only the pairs whose boxes meet kept of each: all at once took 6 GB for
        # a mesh of a million triangles)
        total = np.cumsum(count)
        cuts = np.searchsorted(total, np.arange(0, int(total[-1]), at_once)[1:], "right")
        for begin, end in zip([0] + cuts.tolist(), cuts.tolist() + [len(ka)]):
            many = count[begin:end]
            if not many.sum():
                continue
            one = np.repeat(ta[begin:end], many)
            two = tb[
                np.repeat(first[begin:end], many)
                + np.arange(int(many.sum()))
                - np.repeat(np.cumsum(many) - many, many)
            ]
            if same:  # (both ways round here: once is enough)
                once = one < two
                one, two = one[once], two[once]
            meet = np.all(lo[one] <= hi[two], axis=1) & np.all(lo[two] <= hi[one], axis=1)
            found_a.append(one[meet])
            found_b.append(two[meet])
    return big_a, big_b
