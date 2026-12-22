# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY, hammered: random cages (made with the tools themselves: T points, star points,
creases, open and closed, one body or two) and random picks and numbers. A tool gives a sound cage
or says in a sentence why not; never a wrong cage, never another exception.

FISSION180_FORM_HAMMER=200 python3 -m unittest Fission180Tests.unit.test_form_modify_hammer   (default 12
cases a tool; each case has its number as the seed, so a failure comes back)."""

import os
import unittest

import numpy as np

from fission180 import form_cage as fc, form_modify as fm, form_modify_base as fb, form_subdiv as fs

CASES = int(os.environ.get("FISSION180_FORM_HAMMER", "12"))


def tube(n=8, rows=4):
    P = [
        (10 * np.cos(2 * np.pi * i / n), 10 * np.sin(2 * np.pi * i / n), 5 * k)
        for k in range(rows + 1)
        for i in range(n)
    ]
    return fc.Cage(
        P,
        [
            (k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
            for k in range(rows)
            for i in range(n)
        ],
    )


def both(a, b):
    k = len(a.points)
    return fc.Cage(
        np.vstack([a.points, b.points]),
        a.faces + [tuple(i + k for i in f) for f in b.faces],
        {*a.creases, *((x + k, y + k) for x, y in b.creases)},
    )


def start(r):
    n = lambda: int(r.integers(1, 4))
    k = r.integers(5)
    if k == 0:
        c = fc.box(20, 15, 10, (n(), n(), n()))
    elif k == 1:
        c = fc.sheet(20, 20, (n() + 1, n() + 1))
    elif k == 2:
        c = tube(int(r.integers(3, 9)), n())
    elif k == 3:
        c = both(
            fc.box(10, 10, 10, (n(), n(), n())), fc.box(10, 10, 10, (n(), n(), n()), (20, 0, 0))
        )
    else:
        c = both(fc.sheet(10, 10, (2, 2)), tube(4, 2))
    if r.random() < 0.7:
        c.points += r.normal(size=c.points.shape) * 0.6
    return c


def some(r, items, most=5):
    items = list(items)
    if not items:
        return []
    return [
        items[i]
        for i in r.choice(len(items), min(len(items), int(r.integers(1, most + 1))), replace=False)
    ]


def lineof(r, c, edges, n):
    nb = {}
    for a, b in edges:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    if not nb:
        return []
    p = int(r.choice(list(nb)))
    out = []
    seen = {p}
    for _ in range(n):
        q = [x for x in nb[p] if x not in seen]
        if not q:
            break
        x = int(r.choice(q))
        out.append(fc.edge(p, x))
        seen.add(x)
        p = x
    return out


def edges(r, c):
    E = list(c.edges())
    if r.random() < 0.5:
        return lineof(r, c, E, int(r.integers(1, 8)))
    return some(r, E)


def rimside(r, c):
    R = c.rim()
    if not R:
        return []
    e = R[int(r.integers(len(R)))]
    if r.random() < 0.6:
        try:
            l = fb.rim_loop(c, e)
            return [fc.edge(a, b) for a, b in zip(l, l[1:] + l[:1])]
        except fc.FormError:
            pass
    return lineof(r, c, R, int(r.integers(1, 4)))


def side(r, c):
    return (
        {"faces": some(r, range(len(c.faces)), 1 if r.random() < 0.6 else 3)}
        if r.random() < 0.6 or not c.rim()
        else {"edges": rimside(r, c)}
    )


T = fm.Triangles([[-50, -50, 3], [50, -50, 3], [50, 50, 9], [-50, 50, 3]], [(0, 1, 2), (0, 2, 3)])
F = lambda r, c: some(r, range(len(c.faces)), 6)
P = lambda r, c: some(r, range(len(c.points)), 6)


def curve(r):
    t = np.linspace(0, 1, 40)
    if r.random() < 0.5:
        return np.stack([12 * np.cos(2 * np.pi * t), 12 * np.sin(2 * np.pi * t), 0 * t + 3], 1)
    return np.stack([20 * t, 5 * np.sin(3 * t), t * 0], 1)


pick = lambda r, *a: a[int(r.integers(len(a)))]


def rims(r, c):
    if not c.rim() or r.random() < 0.7:
        c = [
            lambda: tube(4, 2),
            lambda: both(tube(6, 2), tube(int(r.integers(1, 3)) * 3, 1)),
            lambda: both(fc.sheet(20, 20, (2, 2)), fc.sheet(20, 20, (int(r.integers(1, 5)), 2))),
        ][int(r.integers(3))]()
    B = c.bodies()
    E = c.edges()

    def one(b):
        R = [e for e in c.rim() if E[e][0] in b]
        if not R:
            return rimside(r, c)
        e = R[int(r.integers(len(R)))]
        l = fb.rim_loop(c, e)
        L = [fc.edge(a, b) for a, b in zip(l, l[1:] + l[:1])]
        return L if len(B[0]) > 4 or r.random() < 0.3 else lineof(r, c, R, int(r.integers(1, 4)))

    return c, one(B[0]), one(B[-1])


TOOLS = {
    "insert_edge": lambda r, c: fm.insert_edge(
        c,
        edges(r, c),
        float(r.uniform(-1, 1)) if r.random() < 0.6 else 0.5,
        pick(r, "single", "both"),
        pick(r, "simple", "simple", "exact"),
    ),
    "subdivide": lambda r, c: fm.subdivide(
        c,
        F(r, c) if r.random() < 0.8 else range(len(c.faces)),
        int(r.integers(1, 5)),
        int(r.integers(1, 5)),
        pick(r, "simple", "simple", "exact"),
    ),
    "insert_point": lambda r, c: (
        lambda f: fm.insert_point(
            c,
            [
                (fc.edge(f[i], f[(i + 1) % len(f)]), pick(r, 0.5, 0, 1, float(r.random())))
                for i in some(r, range(len(f)), 3)
            ]
            + ([(e, 0.5) for e in edges(r, c)[:1]] if r.random() < 0.3 else []),
            pick(r, "simple", "simple", "exact"),
        )
    )(c.faces[int(r.integers(len(c.faces)))]),
    "merge_edge": lambda r, c: fm.merge_edge(*rims(r, c), r.random() < 0.5),
    "bridge": lambda r, c: fm.bridge(
        c,
        side(r, c),
        side(r, c),
        int(r.integers(1, 5)),
        int(r.integers(-1, 2)),
        curve(r) if r.random() < 0.3 else None,
        int(r.integers(0, 3)),
        r.random() < 0.5,
    ),
    "fill_hole": lambda r, c: fm.fill_hole(
        c,
        (rimside(r, c) or [None])[0],
        pick(r, "reduced", "star", "collapse"),
        r.random() < 0.5,
        r.random() < 0.5,
    ),
    "erase_and_fill": lambda r, c: fm.erase_and_fill(
        c, F(r, c), pick(r, "reduced", "star", "collapse"), r.random() < 0.5, r.random() < 0.5
    ),
    "weld_vertices": lambda r, c: (
        lambda m: fm.weld_vertices(
            c,
            (
                some(r, range(len(c.points)), 2)
                if m != "tolerance" and r.random() < 0.5
                else (edges(r, c) or [(0, 1)])[0] if m != "tolerance" else range(len(c.points))
            ),
            m,
            float(r.uniform(0, 6)),
        )
    )(pick(r, "vertex", "midpoint", "tolerance")),
    "unweld_edges": lambda r, c: fm.unweld_edges(c, edges(r, c)),
    "delete": lambda r, c: fm.delete(
        c,
        F(r, c) if r.random() < 0.4 else (),
        edges(r, c) if r.random() < 0.6 else (),
        P(r, c) if r.random() < 0.3 else (),
    ),
    "crease": lambda r, c: fm.crease(c, edges(r, c), P(r, c) if r.random() < 0.2 else ()),
    "uncrease": lambda r, c: (lambda c: fm.uncrease(c, some(r, sorted(c.creases) or [(0, 1)])))(
        fm.crease(c, some(r, list(c.edges())))[0]
    ),
    "bevel_edge": lambda r, c: fm.bevel_edge(
        c,
        edges(r, c) if r.random() < 0.2 else [e for e in edges(r, c) if e not in set(c.rim())],
        pick(r, 0.5, float(r.uniform(0.01, 0.99)), 0.2),
        int(r.integers(1, 5)),
    ),
    "slide_edge": lambda r, c: fm.slide_edge(c, edges(r, c), float(r.uniform(-1, 1))),
    "smooth": lambda r, c: fm.smooth(c, F(r, c), float(r.random())),
    "cylindrify": lambda r, c: fm.cylindrify(
        c, F(r, c) if r.random() < 0.6 else range(len(c.faces)), r.random() < 0.5
    ),
    "pull": lambda r, c: fm.pull(c, P(r, c), T, pick(r, "control", "surface")),
    "flatten": lambda r, c: fm.flatten(
        c,
        P(r, c),
        pick(r, "fit", "plane", "parallel"),
        ((0, 0, 1), r.normal(size=3)),
        pick(r, "control", "surface"),
    ),
    "straighten": lambda r, c: fm.straighten(
        c,
        P(r, c),
        pick(r, "fit", "line", "parallel", "points"),
        ((0, 0, 1), r.normal(size=3)),
        pick(r, "control", "surface"),
    ),
    "match": lambda r, c: fm.match(
        c,
        rimside(r, c),
        curve(r),
        pick(r, "G0", "G1", "G2"),
        T,
        r.random() < 0.5,
        1.0,
        r.random() < 0.5,
        r.random() < 0.5,
    ),
    "interpolate": lambda r, c: fm.interpolate(c, pick(r, "control", "surface")),
    "thicken": lambda r, c: fm.thicken(
        c, float(r.uniform(-3, 3)), pick(r, "sharp", "soft", "none"), pick(r, None, None, (0, 0, 1))
    ),
    "freeze": lambda r, c: fm.freeze(c, (), edges(r, c), F(r, c)),
    "unfreeze": lambda r, c: (lambda c: fm.unfreeze(c, (), (), F(r, c), r.random() < 0.5))(
        fm.freeze(c, (), (), F(r, c))[0]
    ),
}
KEEP = {
    "insert_edge",
    "subdivide",
    "insert_point",
    "crease",
    "uncrease",
    "bevel_edge",
    "slide_edge",
    "smooth",
    "cylindrify",
    "pull",
    "flatten",
    "straighten",
    "interpolate",
    "thicken",
    "freeze",
    "unfreeze",
    "erase_and_fill",
    "weld_vertices",
}


def check(name, old, text, out, picks):
    bad = fb.unsound(out)
    if not bad and old.to_text() != text:
        bad = ["old cage changed"]
    if (
        not bad
        and name in KEEP
        and old.is_closed()
        and not out.is_closed()
        and not (name == "erase_and_fill")
    ):
        bad = ["closed became open"]
    if not bad:
        n = len(out.points)
        E = out.edges()
        if (
            any(p >= n for p in picks["points"])
            or any(e not in E for e in picks["edges"])
            or any(f >= len(out.faces) for f in picks["faces"])
        ):
            bad = ["picks not there"]
    if not bad and len(fc.Cage.from_text(out.to_text()).points) != len(out.points):
        bad = ["text"]
    if not bad and not out.tees:
        if not np.isfinite(fs.Refined(out, 1).points).all():
            bad = ["surface"]
    return bad


def cage(r):
    c = start(r)
    names = [n for n in TOOLS if n not in ("interpolate", "thicken", "cylindrify", "pull")]
    for _ in range(int(r.integers(0, 4))):
        try:
            d = TOOLS[pick(r, *names)](r, c)[0]
        except fc.FormError:
            continue
        except Exception:
            continue
        if len(d.faces) < 200 and not fb.unsound(d):
            c = d
    return c


class Hammer(unittest.TestCase):
    def test_every_tool(self):
        public = {n for n in dir(fm) if callable(getattr(fm, n)) and n[0].islower()}
        self.assertEqual(public, set(TOOLS))  # (a new tool gets its cases here)
        for number, name in enumerate(sorted(TOOLS)):
            made = 0
            for seed in range(CASES):
                with self.subTest(tool=name, seed=seed):
                    r = np.random.default_rng([seed, number])
                    c = cage(r)
                    text = c.to_text()
                    try:
                        out, picks = TOOLS[name](r, c)
                    except fc.FormError as err:
                        self.assertRegex(str(err), r"^[A-Z0-9].*[.]$")
                        continue
                    made += 1
                    self.assertEqual(check(name, c, text, out, picks), [])
            self.assertGreater(made, 0, name)


if __name__ == "__main__":
    unittest.main()
