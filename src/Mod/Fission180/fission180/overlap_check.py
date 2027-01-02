# SPDX-License-Identifier: LGPL-2.1-or-later
"""The work of an interference check (analysis.interference): which pairs of the bodies overlap, and by
how much. Most pairs are answered without the kernel, or were compared before (overlap_look.py); the
rest go to a few command-line FreeCADs (overlap_pool.py), so that the window lives, Cancel, the AI's Stop
and Undo end the check at once, and more than one core works. A small rest is compared here."""

from . import body_gap, log
from . import overlap_look as look
from .i18n import known_text, tr

HEAVY = 700  # faces of all bodies of the pairs left (each pair counts): from here on they go outside
FREE = 150  # a free-form body counts as at least so many faces ...
WINDS = 3000  # ... and one with a thread or a coil as so many (the kernel can stay away for minutes)
OUTSIDE = [True]  # (tests: False compares everything here)
WHAT = tr("comparing the bodies pair by pair")


def _step(done, whole, what=WHAT):
    from .ai import progress

    if body_gap.STEP[0] is not None:
        body_gap.STEP[0](*((done, whole) if what == WHAT else (0, whole * (whole - 1) // 2)))
    progress.step(what, done, whole)


def _weight(known):
    faces = known.shape.countElement("Face")
    if known.winding:
        return faces + WINDS
    if any(f.Surface.TypeId not in ("Part::GeomPlane", "Part::GeomCylinder") for f in known.shape.Faces):
        return max(faces, FREE)
    return faces


def _named(label_a, label_b, exc):
    from .analysis import AnalysisError

    return AnalysisError(tr("Could not compare {first} and {second}: {error}", first=label_a, second=label_b, error=known_text(str(exc))))


def run(named, touching=False, threads=None, wanted=None):
    """See analysis.interference."""
    from .analysis import VOLUME_EPS

    threads = threads or {}
    labels = [label for label, _shape in named]
    placed = [shape if isinstance(shape, tuple) else look.known(shape) for _label, shape in named]
    if len(placed) < 2:
        return []
    ends = []
    for k, (known, place) in enumerate(placed):
        _step(k, len(placed), tr("reading the shapes of the bodies"))
        ends.append(known.ends(place))
    pairs = [pair for pair in _near(ends) if wanted is None or wanted(*pair)]
    found, jobs, failed = {}, [], []
    begun, same = {}, {}  # {(Known's number, Known's number): [(matrix, options, n)]}, {n: [those with the same answer]}
    pool = None
    weights = {}

    def weight(k):
        if k not in weights:
            weights[k] = _weight(placed[k][0])
        return weights[k]

    def keep(n, volume, shape):
        i, j = pairs[n]
        (a, at_a), (b, at_b) = placed[i], placed[j]
        found[n] = volume, shape
        own = None
        if shape is not None:  # (kept as it stands to the first body: they may move together)
            own = shape.copy(False, False)
            own.Placement = at_a.inverse().multiply(own.Placement)
        look.keep(a, b, at_a.inverse().multiply(at_b), (volume, own), (touching, threads.get((i, j))))
        for m in same.pop(n, ()):  # (copies of this pair that stand the same way: they waited for it)
            found[m] = volume, _stood(own, placed[pairs[m][0]][1])
            look.COUNTS["kept"] += 1

    def waits(n, a, b, way, options):
        """Is the same pair, standing the same way, being compared already? Then this one takes its answer."""
        now = look._numbers(way)
        ways = begun.setdefault((a.number, b.number), [])
        for matrix, had, first in ways:
            if had == options and first not in found and look.same_way(matrix, now):
                same.setdefault(first, []).append(n)
                return True
        ways.append((now, options, n))
        return False

    def collect(wait):
        for n, volume, shape, wrong in pool.answers(wait):
            if wrong:  # (said at the end: what the others share is remembered then)
                failed.append(_named(labels[pairs[n][0]], labels[pairs[n][1]], wrong))
                for m in [n] + same.pop(n, []):
                    found[m] = 0.0, None
            else:
                keep(n, volume, shape)

    def give(n):
        i, j = pairs[n]
        winding = placed[i][0].winding or placed[j][0].winding
        pool.give(n, placed[i] + placed[j] + (touching, threads.get((i, j))), winding and weight(i) + weight(j) > WINDS + FREE)

    try:
        total = 0
        for n, (i, j) in enumerate(pairs):
            _step(len(found), len(pairs))
            (a, at_a), (b, at_b) = placed[i], placed[j]
            way = at_a.inverse().multiply(at_b)
            before = look.recall(a, b, way, (touching, threads.get((i, j))))
            if before is not None:
                found[n] = before[0], _stood(before[1], at_a)
                continue
            said = look.relation(a, b, way)
            if said == look.APART:
                look.COUNTS["apart"] += 1
                keep(n, 0.0, None)
            elif said is not None:
                look.COUNTS["inside"] += 1
                inner, place = (a, at_a) if said == look.FIRST else (b, at_b)
                keep(n, inner.volume, look.standing(inner, place))
            elif not waits(n, a, b, way, (touching, threads.get((i, j)))):
                jobs.append(n)
                total += weight(i) + weight(j)
                if pool is None and OUTSIDE[0] and total >= HEAVY:
                    from . import overlap_pool

                    pool = overlap_pool.take()
                    if pool is None:
                        total = float("-inf")
                    else:
                        for job in jobs:
                            give(job)
                elif pool is not None:
                    give(n)
            if pool is not None:
                collect(0.0)
        if pool is not None:
            while pool.busy():
                _step(len(found), len(pairs))
                collect(0.03)
        else:
            for n in jobs:
                _step(len(found), len(pairs))
                i, j = pairs[n]
                try:
                    keep(n, *look.pair(*placed[i], *placed[j], touching, threads.get((i, j))))
                except Exception as exc:
                    raise _named(labels[i], labels[j], exc)
    except BaseException:
        if pool is not None:
            pool.drop()
        raise
    finally:
        if pool is not None:
            pool.rest()
    if failed:
        raise failed[0]
    out = []
    for n, (i, j) in enumerate(pairs):
        volume, shape = found[n]
        if volume > VOLUME_EPS or shape is not None:
            out.append((labels[i], labels[j], volume, shape))
    if len(pairs) > 200:
        log("interference: %d pairs of %d bodies: %s" % (len(pairs), len(placed), look.COUNTS))
    return out


def _stood(shape, place):
    if shape is None:
        return None
    shape = shape.copy(False, False)
    shape.Placement = place.multiply(shape.Placement)
    return shape


def _near(ends):
    """[(i, j)], i below j, in order: the pairs whose boxes meet."""
    import numpy as np

    low, high = np.array([e[0] for e in ends]), np.array([e[1] for e in ends])
    out = []
    for i in range(len(ends) - 1):
        meets = (low[i + 1 :] <= high[i] + 1e-6) & (high[i + 1 :] >= low[i] - 1e-6)
        out += [(i, i + 1 + int(k)) for k in np.flatnonzero(meets.all(axis=1))]
    return out
