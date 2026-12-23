# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work Fission 180 now skips or does once, checked to give the very answers it gave before
(the Quest efficiency pass, group g08). Runs without FreeCAD: shapes and designs are small
fakes; the modules that import FreeCAD are loaded with a stand-in for it and dropped after.

- analysis_core: the Accessibility ray test in smaller batches on big parts (S02-02); Zebra
  stripes from numpy arrays as well as lists (S02-06).
- mesh_core: Repair > Rebuild keeps the rays' crossings only for Accurate and Preserve Sharp
  Edges (S08-17).
- derive_core: a source file's hash worked out once per version of the file (S04-08).
- fillet_robust: a solid the blend's own check passed is not checked again (S05-02).
- parameters: Change Parameters measures a step's volume only where it can give a new
  problem (S09-07).
- surface_iso: the face's surface read once per length (S14-19).
- hole_snaps: the Joint snap indexes let go when a design closes (S06-09).

The parts that need real FreeCAD shapes are checked by test_same_answers_freecad.py."""

import contextlib
import hashlib
import importlib
import itertools
import os
import random
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import analysis_core as ac  # noqa: E402
from fission180 import derive_core  # noqa: E402
from fission180 import fillet_robust  # noqa: E402
from fission180 import mesh_core as mc  # noqa: E402

try:
    import numpy

    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    numpy = None
    HAVE_NUMPY = False


@contextlib.contextmanager
def with_fake_freecad(fake):
    """Import modules that need FreeCAD with `fake` standing in for it; the modules imported
    meanwhile are dropped afterwards, so no other test meets them."""
    saved = sys.modules.get("FreeCAD")
    before = set(sys.modules)
    sys.modules["FreeCAD"] = fake
    try:
        yield
    finally:
        for name in set(sys.modules) - before:
            if name.startswith("fission180."):
                del sys.modules[name]
        if saved is None:
            sys.modules.pop("FreeCAD", None)
        else:
            sys.modules["FreeCAD"] = saved


def fake_freecad():
    fake = types.ModuleType("FreeCAD")
    fake.GuiUp = False
    fake.observers = []
    fake.addDocumentObserver = fake.observers.append
    fake.listDocuments = lambda: {}
    fake.ParamGet = lambda path: None
    fake.Console = types.SimpleNamespace(
        PrintMessage=lambda text: None,
        PrintWarning=lambda text: None,
        PrintError=lambda text: None,
        PrintLog=lambda text: None,
    )
    return fake


# -- analysis_core ---------------------------------------------------------------------------------
def _random_mesh(rng, triangles, points):
    tris = []
    for _ in range(triangles):
        cx, cy, cz = rng.uniform(-20, 20), rng.uniform(-20, 20), rng.uniform(-20, 20)
        tris.append(
            tuple(
                (cx + rng.uniform(-4, 4), cy + rng.uniform(-4, 4), cz + rng.uniform(-4, 4))
                for _k in range(3)
            )
        )
    pts = [
        (rng.uniform(-25, 25), rng.uniform(-25, 25), rng.uniform(-25, 25)) for _ in range(points)
    ]
    normals = [(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(points)]
    return pts, normals, tris


@unittest.skipUnless(HAVE_NUMPY, "numpy not installed")
class AccessibilityBatches(unittest.TestCase):
    """S02-02: the batch of points tested at once shrinks as the part's triangles grow."""

    def test_batch_follows_the_triangles(self):
        seen = []
        original = numpy.cross

        def spy(a, b, *args, **kwargs):
            if getattr(a, "ndim", 0) == 3:
                seen.append(a.shape[0] * a.shape[1])  # points x triangles of one batch
            return original(a, b, *args, **kwargs)

        rng = random.Random(7)
        pts, normals, tris = _random_mesh(rng, 3000, 400)
        numpy.cross = spy
        try:
            ac.reachable_points(pts, normals, [(0, 0, 1)], tris)
        finally:
            numpy.cross = original
        self.assertTrue(seen)
        self.assertLessEqual(max(seen), ac.REACH_PAIRS)  # 100 points x 3000, not 256 x 3000

    def test_same_answers_whatever_the_batch(self):
        rng = random.Random(42)
        lift = 1e-6
        for triangles, points in ((1, 30), (40, 300), (700, 500), (2500, 300)):
            pts, normals, tris = _random_mesh(rng, triangles, points)
            for pull in ((0, 0, 1), (0.3, -0.5, 0.8)):
                for mode in ("Direction 1", "Direction 2", "Both Directions"):
                    dirs = ac.access_directions(pull, mode)
                    now = ac.reachable_points(pts, normals, dirs, tris)
                    for chunk in (256, 1, 7):
                        before = ac._reachable_numpy(
                            numpy, pts, normals, dirs, tris, lift * ac._extent(pts), chunk
                        )
                        self.assertEqual(now, before, (triangles, mode, chunk))
                    # and the plain-Python answer
                    if triangles <= 40:
                        size = ac._extent(pts)
                        plain = [
                            any(ac.accessible(p, n, d, tris, max(1e-9, 1e-6 * size)) for d in dirs)
                            for p, n in zip(pts, normals)
                        ]
                        self.assertEqual(now, plain, (triangles, mode))

    def test_the_tools_own_batch_is_kept(self):
        rng = random.Random(3)
        pts, normals, tris = _random_mesh(rng, 50, 60)
        a = ac._reachable_numpy(numpy, pts, normals, [(0, 0, 1)], tris, 1e-6, chunk=64)
        b = ac._reachable_numpy(numpy, pts, normals, [(0, 0, 1)], tris, 1e-6)
        self.assertEqual(a, b)


@unittest.skipUnless(HAVE_NUMPY, "numpy not installed")
class ZebraFromArrays(unittest.TestCase):
    """S02-06: lists or float64 arrays in, the same Python floats out; arrays left as they were."""

    VIEW, RIGHT, UP = (0.2, -0.3, -1.0), (1, 0, 0), (0, 1, 0)

    def test_lists_and_arrays_give_the_same_floats(self):
        rng = random.Random(5)
        pts = [(rng.uniform(-30, 30), rng.uniform(-30, 30), rng.uniform(-5, 5)) for _ in range(500)]
        normals = [(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(500)]
        normals[3] = (0.0, 0.0, 0.0)  # a degenerate normal
        pts[4] = (1.0, 2.0, 3.0)  # on the sphere's centre
        P = numpy.asarray(pts, dtype=float)
        N = numpy.asarray(normals, dtype=float)
        P0, N0 = P.copy(), N.copy()
        for vertical in (False, True):
            args = (self.VIEW, self.RIGHT, self.UP, (1.0, 2.0, 3.0), 80.0, vertical)
            from_lists = ac.zebra_parameters(pts, normals, *args)
            from_arrays = ac.zebra_parameters(P, N, *args)
            self.assertEqual(from_lists, from_arrays)
            self.assertTrue(all(type(v) is float for v in from_lists))
            # what the old code returned: float() of each value
            old = [float(v) for v in numpy.asarray(from_lists)]
            self.assertEqual(from_lists, old)
            for k, (a, p, n) in enumerate(zip(from_lists, pts, normals)):
                if k == 3:
                    continue  # (the one-point version refuses a normal of length 0)
                one = ac.zebra_parameter(p, n, *args)
                self.assertAlmostEqual(a, one, places=9)
        self.assertTrue(numpy.array_equal(P, P0) and numpy.array_equal(N, N0))

    def test_no_points(self):
        self.assertEqual(
            ac.zebra_parameters([], [], self.VIEW, self.RIGHT, self.UP, (0, 0, 0), 5), []
        )


# -- mesh_core -------------------------------------------------------------------------------------
def _box(x1=20.0, y1=10.0, z1=5.0):
    pts = [
        (0, 0, 0),
        (x1, 0, 0),
        (x1, y1, 0),
        (0, y1, 0),
        (0, 0, z1),
        (x1, 0, z1),
        (x1, y1, z1),
        (0, y1, z1),
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    facets = []
    for a, b, c, d in quads:
        facets += [(a, b, c), (a, c, d)]
    return [tuple(map(float, p)) for p in pts], facets


def _ball(r=10.0, n=10):
    import math

    pts = [(0.0, 0.0, r)]
    m = 2 * n
    for i in range(1, n):
        th = math.pi * i / n
        for j in range(m):
            ph = 2 * math.pi * j / m
            pts.append(
                (r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th))
            )
    pts.append((0.0, 0.0, -r))
    facets = [(0, 1 + j, 1 + (j + 1) % m) for j in range(m)]
    for i in range(n - 2):
        for j in range(m):
            a, b = 1 + i * m + j, 1 + i * m + (j + 1) % m
            c, d = 1 + (i + 1) * m + j, 1 + (i + 1) * m + (j + 1) % m
            facets += [(a, c, d), (a, d, b)]
    last, base = len(pts) - 1, 1 + (n - 2) * m
    facets += [(last, base + (j + 1) % m, base + j) for j in range(m)]
    return pts, facets


class RebuildWithoutRays(unittest.TestCase):
    """S08-17: Fast and Blocky no longer keep the rays' crossings: the same cells, the same
    surface; Accurate and Preserve Sharp Edges still get them."""

    def setUp(self):
        self.asked = []
        self.original = mc.solid_cells

        def spy(points, facets, grid, keep_rays=False):
            self.asked.append(keep_rays)
            return self.original(points, facets, grid, keep_rays)

        mc.solid_cells = spy

    def tearDown(self):
        mc.solid_cells = self.original

    def _old_rebuild(self, points, facets, density, kind):
        """rebuild as it was: the rays always kept."""
        facets = mc.drop_degenerate(facets)
        lo, hi = mc.bounds(points)
        size = max(hi[a] - lo[a] for a in range(3))
        grid = mc.Grid(lo, hi, mc.rebuild_cell(size, density))
        inside, rays = self.original(points, facets, grid, keep_rays=True)
        if kind == "Blocky":
            return mc.blocky_surface(inside, grid)
        crossings, normals = ({}, {})
        if kind in ("Accurate", "Preserve Sharp Edges"):
            crossings, normals = mc.exact_crossings(points, facets, grid, inside, rays)
        return mc.dual_surface(
            inside, grid, crossings, normals, sharp=(kind == "Preserve Sharp Edges")
        )

    def test_same_surface_every_kind(self):
        for points, facets in (_box(), _ball()):
            for kind, keeps in (
                ("Fast", False),
                ("Blocky", False),
                ("Accurate", True),
                ("Preserve Sharp Edges", True),
            ):
                self.asked[:] = []
                new = mc.rebuild(points, facets, 24, kind)
                self.assertEqual(self.asked, [keeps], kind)
                self.assertEqual(new, self._old_rebuild(points, facets, 24, kind), kind)

    def test_same_cells(self):
        points, facets = _ball()
        lo, hi = mc.bounds(points)
        grid = mc.Grid(lo, hi, mc.rebuild_cell(max(hi[a] - lo[a] for a in range(3)), 20))
        inside = self.original(points, facets, grid)
        kept, rays = self.original(points, facets, grid, keep_rays=True)
        self.assertEqual(inside, kept)
        self.assertEqual(len(rays), 3)

    def test_the_same_refusals(self):
        flat = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0), (0.0, 10.0, 0.0)]
        with self.assertRaises(mc.MeshError) as ctx:
            mc.rebuild(flat, [(0, 1, 2), (0, 2, 3)], 32, "Fast")
        self.assertIn("no volume", str(ctx.exception))


# -- derive_core -----------------------------------------------------------------------------------
class DigestOncePerVersion(unittest.TestCase):
    """S04-08: the hash of a source file is worked out again only when its time or size
    changed (a source saved again stays "newer" and was hashed at every check)."""

    def setUp(self):
        derive_core._DIGESTS.clear()
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "source.FCStd")
        with open(self.path, "wb") as handle:
            handle.write(b"version one" * 1000)
        self.hashed = []
        self.original = derive_core.file_digest

        def spy(path, chunk=1 << 20):
            self.hashed.append(path)
            return self.original(path, chunk)

        derive_core.file_digest = spy

    def tearDown(self):
        derive_core.file_digest = self.original
        derive_core._DIGESTS.clear()
        for name in os.listdir(self.folder):
            os.remove(os.path.join(self.folder, name))
        os.rmdir(self.folder)

    def _check(self, stored):
        st = os.stat(self.path)
        return derive_core.compare_stamp(
            stored,
            st.st_mtime,
            st.st_size,
            lambda: derive_core.file_digest_cached(self.path, st.st_mtime, st.st_size),
        )

    def test_same_states_fewer_hashes(self):
        old = derive_core.stamp(1.0, 5, "0" * 40)  # read long ago, content different
        for _ in range(5):
            self.assertEqual(self._check(old), (derive_core.NEWER, None))
        self.assertEqual(len(self.hashed), 1)  # once, not five times
        # a copy with the same content: up to date, with a fresh stamp (as before)
        with open(self.path, "rb") as handle:
            digest = hashlib.sha1(handle.read()).hexdigest()
        copied = derive_core.stamp(1.0, 5, digest)
        state, fresh = self._check(copied)
        self.assertEqual(state, derive_core.UP_TO_DATE)
        st = os.stat(self.path)
        self.assertEqual(fresh, derive_core.stamp(st.st_mtime, st.st_size, digest))
        self.assertEqual(len(self.hashed), 1)

    def test_a_changed_file_is_read_again(self):
        st = os.stat(self.path)
        first = derive_core.file_digest_cached(self.path, st.st_mtime, st.st_size)
        with open(self.path, "wb") as handle:
            handle.write(b"version two, longer" * 1000)
        os.utime(self.path, (st.st_atime + 10, st.st_mtime + 10))
        st2 = os.stat(self.path)
        second = derive_core.file_digest_cached(self.path, st2.st_mtime, st2.st_size)
        self.assertNotEqual(first, second)
        self.assertEqual(second, self.original(self.path))
        self.assertEqual(len(self.hashed), 2)
        self.assertEqual(len(derive_core._DIGESTS), 1)  # one entry per file

    def test_an_unreadable_file_still_fails(self):
        missing = os.path.join(self.folder, "gone.FCStd")
        with self.assertRaises(OSError):
            derive_core.file_digest_cached(missing, 1.0, 5)
        self.assertNotIn(missing, derive_core._DIGESTS)


# -- fillet_robust ---------------------------------------------------------------------------------
class _Shell:
    def __init__(self, closed=True):
        self._closed = closed

    def isClosed(self):
        return self._closed


class _Solid:
    def __init__(self, closed=True):
        self.Shells = [_Shell(closed)]


class _Result:
    def __init__(self, valid=True, solids=1, closed=True):
        self.valid = valid
        self.Solids = [_Solid(closed) for _ in range(solids)]
        self.checks = 0

    def isNull(self):
        return False

    def isValid(self):
        self.checks += 1
        return self.valid


class CheckedOnce(unittest.TestCase):
    """S05-02: what sound() found valid during this blend is known to be valid."""

    def setUp(self):
        fillet_robust.reset()

    def tearDown(self):
        fillet_robust.reset()

    def test_only_what_sound_passed(self):
        base = _Result()
        good, bad, open_, pieces = (
            _Result(),
            _Result(valid=False),
            _Result(closed=False),
            _Result(solids=3),
        )
        self.assertTrue(fillet_robust.sound(good, base))
        for shape in (bad, open_, pieces, None):
            self.assertFalse(fillet_robust.sound(shape, base))
        self.assertTrue(fillet_robust.passed(good))
        for shape in (bad, open_, pieces, _Result(), base):
            self.assertFalse(fillet_robust.passed(shape))
        self.assertEqual(good.checks, 1)

    def test_a_new_blend_forgets(self):
        good = _Result()
        fillet_robust.sound(good, _Result())
        fillet_robust.reset()  # (kernel() and the routes call it at the start of a blend)
        self.assertFalse(fillet_robust.passed(good))

    def test_a_check_that_fails_is_not_remembered(self):
        class Broken(_Result):
            def isValid(self):
                raise RuntimeError("no")

        shape = Broken()
        self.assertFalse(fillet_robust.sound(shape, _Result()))
        self.assertFalse(fillet_robust.passed(shape))

    def test_few_are_held(self):
        shapes = [_Result() for _ in range(10)]
        for shape in shapes:
            fillet_robust.sound(shape, _Result())
        self.assertTrue(fillet_robust.passed(shapes[-1]))
        self.assertFalse(fillet_robust.passed(shapes[0]))
        self.assertLessEqual(len(fillet_robust._STATE["passed"]), fillet_robust._KEEP_PASSED)


# -- parameters ------------------------------------------------------------------------------------
class _Shape:
    """A solid step's shape: `token` names the OpenCASCADE shape it is a view of."""

    def __init__(self, token, volume=10.0, null=False, raises=False):
        self.token, self._volume, self._null, self._raises = token, volume, null, raises
        self.measured = 0

    def isNull(self):
        return self._null

    @property
    def Volume(self):
        self.measured += 1
        if self._raises:
            raise RuntimeError("cannot integrate")
        return self._volume

    def isEqual(self, other):
        return self.token == other.token


class _Step:
    TypeId = "PartDesign::Pad"

    def __init__(self, name, shape, reached=True):
        self.Name = name
        self.Shape = shape
        self.reached = reached

    @property
    def State(self):
        if not self.reached:
            raise RuntimeError("(stands for a step whose check stops before its volume)")
        return []


class _Doc:
    def __init__(self, steps):
        self.Objects = steps


class EmptyStepsLater(unittest.TestCase):
    """S09-07: the "would be empty" problems Change Parameters finds are the same with the
    volumes measured only where they can matter."""

    @classmethod
    def setUpClass(cls):
        # (for the whole class: broken_problems loads made_bodies, which needs FreeCAD, when it is called)
        fake = with_fake_freecad(fake_freecad())
        fake.__enter__()
        cls.addClassCleanup(fake.__exit__, None, None, None)
        cls.parameters = importlib.import_module("fission180.parameters")

    def _fresh(self, before, after):
        return sorted(
            (name, reason)
            for name, found in after.items()
            for key, reason in found.items()
            if key not in before.get(name, {})
        )

    def _shape(self, kind, token):
        return {
            "full": lambda: _Shape(token, 10.0),
            "empty": lambda: _Shape(token, 0.0),
            "null": lambda: _Shape(token, 0.0, null=True),
            "raises": lambda: _Shape(token, raises=True),
            "none": lambda: None,
        }[kind]()

    def test_every_case_as_before(self):
        p = self.parameters
        kinds = ("full", "empty", "null", "raises", "none")
        cases = list(itertools.product(kinds, kinds, (True, False), (True, False)))
        for k, (was, now, same, reached) in enumerate(cases):
            if same and (was != now):
                continue  # the very same shape has one state
            name = "Step%d" % k
            old_shape = self._shape(was, "a")
            new_shape = self._shape(now, "a" if same else "b")
            step = _Step(name, old_shape, reached)
            doc = _Doc([step])

            # as before: two full passes
            before = p.broken_problems(doc)
            step.Shape, step.reached = new_shape, True
            after = p.broken_problems(doc)
            expected = self._fresh(before, after)

            # now: the volume only where it matters
            step.Shape, step.reached = self._shape(was, "a"), reached
            later = p._EmptyLater()
            before = p.broken_problems(doc, empty=later.keep)
            step.Shape, step.reached = self._shape(now, "a" if same else "b"), True
            after = p.broken_problems(doc, empty=later.new_empty)
            self.assertEqual(self._fresh(before, after), expected, (was, now, same, reached))

    def test_unchanged_steps_are_not_measured(self):
        p = self.parameters
        shapes = [_Shape("s%d" % i, 10.0) for i in range(6)]
        steps = [_Step("Step%d" % i, shapes[i]) for i in range(6)]
        doc = _Doc(steps)
        later = p._EmptyLater()
        p.broken_problems(doc, empty=later.keep)
        # the change rebuilt the last two steps; the others kept their shapes
        steps[4].Shape = _Shape("new4", 10.0)
        steps[5].Shape = _Shape("new5", 0.0)  # now empty
        after = p.broken_problems(doc, empty=later.new_empty)
        self.assertEqual(sum(s.measured for s in shapes[:4]), 0)
        self.assertEqual(list(after), ["Step5"])
        self.assertEqual(shapes[5].measured, 1)  # (its old volume: only because it is empty now)
        self.assertEqual(shapes[4].measured, 0)


# -- surface_iso -----------------------------------------------------------------------------------
class _Vec:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z

    def __sub__(self, other):
        return _Vec(self.x - other.x, self.y - other.y, self.z - other.z)

    @property
    def Length(self):
        return (self.x * self.x + self.y * self.y + self.z * self.z) ** 0.5


class _Surface:
    def value(self, u, v):
        return _Vec(u * u, v + 0.5 * u, u * v)


class _Face:
    ParameterRange = (0.0, 3.0, -1.0, 2.0)

    def __init__(self):
        self.reads = 0

    @property
    def Surface(self):
        self.reads += 1  # FreeCAD hands out a new copy at each read
        return _Surface()


class IsoLengthsOneSurface(unittest.TestCase):
    """S14-19: the face's surface is read once for the whole list of lengths."""

    @classmethod
    def setUpClass(cls):
        with with_fake_freecad(fake_freecad()):
            cls.iso = importlib.import_module("fission180.surface_iso")

    def _old(self, face, direction, samples):
        (a, b), (c, d) = self.iso.ranges(face, direction)
        middle = 0.5 * (c + d)

        def point(across):
            s = face.Surface
            return s.value(across, middle) if direction == "U" else s.value(middle, across)

        out = [0.0]
        last = point(a)
        for i in range(1, samples + 1):
            here = point(a + (b - a) * i / float(samples))
            out.append(out[-1] + (here - last).Length)
            last = here
        return out

    def test_same_lengths_one_read(self):
        for direction in ("U", "V"):
            face = _Face()
            got = self.iso.lengths(face, direction)
            self.assertEqual(face.reads, 1)
            self.assertEqual(got, self._old(_Face(), direction, self.iso.SAMPLES))
            self.assertEqual(len(got), self.iso.SAMPLES + 1)


# -- hole_snaps ------------------------------------------------------------------------------------
class SnapIndexesLetGo(unittest.TestCase):
    """S06-09: closing a design drops the Joint snap indexes (made again on their next use)."""

    def test_closing_a_design_empties_the_cache(self):
        fake = fake_freecad()
        with with_fake_freecad(fake):
            hs = importlib.import_module("fission180.hole_snaps")

            class Index:
                def __init__(self, shape):
                    self.shape = shape

            class Shape:
                def isPartner(self, other):
                    return self is other

            hs.ShapeIndex = Index
            hs._base = lambda shape: shape
            first = Shape()
            idx = hs.index_for(first)
            self.assertIs(hs.index_for(first), idx)  # kept while open
            self.assertEqual(len(fake.observers), 1)
            hs.index_for(Shape())
            self.assertEqual(len(fake.observers), 1)  # watched once
            fake.observers[0].slotDeletedDocument(object())
            self.assertEqual(hs._CACHE, [])
            self.assertIsNot(hs.index_for(first), idx)  # made again


if __name__ == "__main__":
    unittest.main()
