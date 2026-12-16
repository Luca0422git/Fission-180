# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure-logic parts of fission180/fillet_robust.py (the other routes for fillets and
chamfers the kernel refuses in one run) and of the gear's component names. Runs without
FreeCAD: shapes are small fakes. The routes themselves run in real FreeCAD: the golden models
book_chamfer_after_modeled_thread / book_thread_dragged_before_chamfer, the scenario
book_modify_thread_chamfer and Fission180Tests/headless/blend_benchmark.py."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import blend, fillet_robust, gear_core  # noqa: E402


class Vec:
    def __init__(self, x, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z

    def __sub__(self, other):
        return Vec(self.x - other.x, self.y - other.y, self.z - other.z)

    @property
    def Length(self):
        return (self.x**2 + self.y**2 + self.z**2) ** 0.5


class Vertex:
    def __init__(self, point):
        self.Point = point


class Edge:
    def __init__(self, a, b):
        self.Vertexes = [Vertex(Vec(*a)), Vertex(Vec(*b))]
        self.Length = (Vec(*a) - Vec(*b)).Length


class Shape:
    """Edges by 1-based index, as a part's: Edge1 - Edge2 - Edge3 in a row, Edge4 apart."""

    def __init__(self, edges):
        self.Edges = edges

    def getElement(self, name):
        return self.Edges[int(name[4:]) - 1]


def part():
    return Shape(
        [
            Edge((0, 0, 0), (10, 0, 0)),
            Edge((10, 0, 0), (10, 5, 0)),
            Edge((10, 5, 0), (0, 5, 0)),
            Edge((50, 0, 0), (50.0004, 0, 0)),
            Edge((80, 0, 0), (90, 0, 0)),
        ]
    )


class GroupTests(unittest.TestCase):
    def test_edges_that_touch_are_one_group(self):
        shape = part()
        items = [(1, 1.0, 1.0), (4, 1.0, 1.0), (2, 1.0, 1.0), (5, 1.0, 1.0), (3, 1.0, 1.0)]
        groups = fillet_robust.groups(shape, items)
        self.assertEqual([sorted(i for i, _a, _b in g) for g in groups], [[1, 2, 3], [4], [5]])

    def test_a_late_edge_joins_two_groups(self):
        shape = part()
        # Edge1 and Edge3 do not touch until Edge2 comes
        groups = fillet_robust.groups(shape, [(1, 1, 1), (3, 1, 1), (2, 1, 1)])
        self.assertEqual(len(groups), 1)
        self.assertEqual(sorted(i for i, _a, _b in groups[0]), [1, 2, 3])

    def test_one_item_per_edge(self):
        merged = fillet_robust._merge([(3, 1, 1), (3, 1, 1), (7, 2, 2), (3, 1, 1)])
        self.assertEqual(merged, [(3, 1, 1), (7, 2, 2)])


class RefusalTests(unittest.TestCase):
    def test_says_how_many_edges_are_in_the_way(self):
        text = fillet_robust.in_the_way(part(), ["Edge4"], 5, "chamfer")
        self.assertIn("1 of the 5 edges cannot be bevelled", text)
        self.assertIn("0.0004 mm long", text)
        self.assertIn("the other 4 can", text)
        self.assertIn("rounded", fillet_robust.in_the_way(part(), ["Edge4"], 5, "fillet"))
        # a long edge in the way: its length is no hint
        long_one = fillet_robust.in_the_way(part(), ["Edge1"], 5, "chamfer")
        self.assertIn("1 of the 5 edges", long_one)
        self.assertNotIn("mm long", long_one)

    def test_nothing_to_say_when_every_edge_fails_or_none_was_found(self):
        self.assertEqual(fillet_robust.in_the_way(part(), [], 5, "fillet"), "")
        names = ["Edge%d" % i for i in range(1, 6)]
        self.assertEqual(fillet_robust.in_the_way(part(), names, 5, "fillet"), "")

    def test_refused_is_a_blend_error_that_names_the_edges(self):
        error = fillet_robust.Refused("too big", ["Edge4"])
        self.assertIsInstance(error, blend.BlendError)
        self.assertEqual(error.blockers, ["Edge4"])
        self.assertEqual(str(error), "too big")

    def test_state_is_cleared(self):
        fillet_robust._STATE["used"] = "thread"
        fillet_robust._STATE["blockers"] = ["Edge1"]
        fillet_robust.reset()
        self.assertIsNone(fillet_robust.used())
        self.assertEqual(fillet_robust.blockers(), [])


class PlainItemTests(unittest.TestCase):
    def test_fillet_and_chamfer_items(self):
        names = ["Edge3", "Edge12"]
        self.assertEqual(
            blend.plain_items("fillet", None, names, {"radius": 2}), [(3, 2.0, 2.0), (12, 2.0, 2.0)]
        )
        equal = {"chamfer_type": "equal", "distance": 1.5}
        self.assertEqual(blend.plain_items("chamfer", None, names[:1], equal), [(3, 1.5, 1.5)])
        two = {"chamfer_type": "two", "distance": 1, "distance2": 3}
        self.assertEqual(blend.plain_items("chamfer", None, names[:1], two), [(3, 1.0, 3.0)])
        flipped = dict(two, flip=True)
        self.assertEqual(blend.plain_items("chamfer", None, names[:1], flipped), [(3, 3.0, 1.0)])
        angle = {"chamfer_type": "angle", "distance": 1, "angle": 30}
        self.assertIsNone(blend.plain_items("chamfer", None, names, angle))


class CheckPlainTests(unittest.TestCase):
    """blend.check_plain (fix-1): FreeCAD's own Fillet / Chamfer step holds only what the
    kernel builds in one run; Press Pull's search for the largest radius asks it."""

    def setUp(self):
        self.saved = blend.check_build
        self.route = None

        def check_build(kind, info, refs, options):
            fillet_robust._STATE["used"] = self.route

        blend.check_build = check_build

    def tearDown(self):
        blend.check_build = self.saved
        fillet_robust.reset()

    def test_one_run_is_plain(self):
        blend.check_plain("fillet", None, ["Edge7"], {"radius": 2.0})  # no error

    def test_another_route_is_too_big_for_the_plain_step(self):
        self.route = "sections"  # the 10 mm round that uses up the 10 mm face
        with self.assertRaises(blend.BlendError) as caught:
            blend.check_plain("fillet", None, ["Edge7"], {"radius": 10.0})
        self.assertTrue(str(caught.exception).startswith("Radius 10 mm is too big here"))
        self.route = "thread"
        with self.assertRaises(blend.BlendError) as caught:
            blend.check_plain("chamfer", None, ["Edge7"], {"distance": 1.0})
        self.assertTrue(str(caught.exception).startswith("Distance 1 mm is too big here"))


class GearNameTests(unittest.TestCase):
    """Fusion's SpurGear sample names its component "Spur Gear (20 teeth)"."""

    def test_names(self):
        self.assertEqual(
            gear_core.component_name({"type": "spur", "teeth": 20}), "Spur Gear (20 teeth)"
        )
        self.assertEqual(
            gear_core.component_name({"type": "internal", "teeth": 48}), "Internal Gear (48 teeth)"
        )
        rack = gear_core.with_defaults({"type": "rack", "teeth": 12})
        self.assertEqual(gear_core.component_name(rack), "Rack (12 teeth)")

    def test_a_name_of_ours_follows_the_gear_and_a_users_name_stays(self):
        self.assertTrue(gear_core.is_component_name("Spur Gear (20 teeth)"))
        self.assertTrue(gear_core.is_component_name("Spur Gear (20 teeth) (1)"))
        self.assertTrue(gear_core.is_component_name("Rack (7 teeth)"))
        self.assertFalse(gear_core.is_component_name("Drive gear"))
        self.assertFalse(gear_core.is_component_name("Component3"))
        self.assertFalse(gear_core.is_component_name(""))


class RefusalWordsTests(unittest.TestCase):
    """What a refusal says about the edges in the way (wave 7, second builder)."""

    def test_nowhere_to_land(self):
        text = fillet_robust.in_the_way(part(), ["Edge1", "Edge2"], 5, "chamfer", "lands")
        self.assertIn("On 2 of the 5 edges the bevel would run past the end of a face", text)
        self.assertIn("the other 3 have room", text)
        every = fillet_robust.in_the_way(part(), ["Edge1"], 1, "fillet", "lands")
        self.assertIn("It would run past the end of a face", every)
        self.assertIn("smaller size", every)

    def test_nowhere_at_any_size_is_not_too_big(self):
        # (the face next to the edge ends right at it: no smaller size helps, and the words
        # must not say "use a smaller size": the independent verifier, 2026-12-16)
        from fission180 import value_limits

        refused = fillet_robust.Refused("command not done", ["Edge1"], "nowhere")
        text = fillet_robust.refusal_text(part(), refused, 1, "fillet", "Radius 0.5 mm is too big.")
        self.assertTrue(text.startswith("This edge cannot be rounded at any size"), text)
        self.assertNotIn("too big", text)
        self.assertNotIn("smaller size", text)
        self.assertFalse(value_limits.is_limit_error(text))  # (no search for a limit starts)
        text = fillet_robust.in_the_way(part(), ["Edge1"], 3, "chamfer", "nowhere")
        self.assertTrue(text.startswith("1 of the 3 edges cannot be bevelled at any size"), text)
        self.assertIn("Leave it out: the other 2 have room.", text)
        text = fillet_robust.in_the_way(part(), ["Edge1"], 2, "fillet", "nowhere")
        self.assertIn("the other one has room", text)
        self.assertFalse(value_limits.is_limit_error(text))

    def test_tangent_end_is_not_too_big(self):
        refused = fillet_robust.Refused("command not done", ["Edge5"], "tangent")
        text = fillet_robust.refusal_text(
            part(), refused, 1, "fillet", "Radius 6.35 mm is too big here"
        )
        # no size would do: it must not read as a limit (a search for one would start)
        self.assertNotIn("too big", text)
        self.assertIn("This edge cannot be rounded at any size", text)
        self.assertIn("run into each other smoothly", text)
        some = fillet_robust.Refused("command not done", ["Edge5"], "tangent")
        text = fillet_robust.refusal_text(part(), some, 3, "chamfer", "x")
        self.assertIn("1 of the 3 edges cannot be bevelled at any size", text)
        self.assertIn("the other 2 can", text)

    def test_other_refusals_keep_the_reason(self):
        refused = fillet_robust.Refused("command not done", ["Edge4"])
        text = fillet_robust.refusal_text(
            part(), refused, 5, "chamfer", "Distance 1 mm is too big here."
        )
        self.assertTrue(text.startswith("Distance 1 mm is too big here."))
        self.assertIn("1 of the 5 edges cannot be bevelled at this size", text)

    def test_covered_groups_order(self):
        # (pure helper of the group builder) one item per edge, the first one kept
        self.assertEqual(
            fillet_robust._merge([(1, 1.0, 1.0), (2, 1.0, 1.0), (1, 2.0, 2.0)]),
            [(1, 1.0, 1.0), (2, 1.0, 1.0)],
        )


class CornerTests(unittest.TestCase):
    """Two picked edges meeting at a corner (Luca, 2026-12-15: a prism's vertical edge and its
    foot on a cylinder's top; 3.59 mm each alone, 1.97 mm together)."""

    def setUp(self):
        self.saved = {
            name: getattr(fillet_robust, name)
            for name in ("_mixed_open_corner", "sound", "_in_turn", "_shape_key")
        }
        self.saved_build = fillet_robust.fillet_section.build
        fillet_robust._mixed_open_corner = lambda shape, items: True
        fillet_robust.sound = lambda result, shape: result is not None
        fillet_robust._shape_key = lambda shape: ("part", id(shape))
        self.turns = []
        fillet_robust._in_turn = lambda *args: self.turns.append(args) or "two runs"
        fillet_robust._STATE["corners"].clear()
        fillet_robust._STATE["why"] = ""

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(fillet_robust, name, value)
        fillet_robust.fillet_section.build = self.saved_build
        fillet_robust._STATE["corners"].clear()
        fillet_robust._STATE["why"] = ""

    def once_up_to(self, edge, calls):
        """The kernel's one run: builds both edges up to `edge`, counting its runs."""

        def once(kind, shape, items, tag):
            calls.append(max(max(a, b) for _i, a, b in items))
            if max(max(a, b) for _i, a, b in items) > edge:
                raise blend.BlendError("command not done")
            return "one run"

        return once

    def test_two_runs_are_not_taken_where_one_run_fits_a_smaller_size(self):
        calls, shape = [], part()
        items = [(1, 3.59, 3.59), (2, 3.59, 3.59)]
        once = self.once_up_to(1.97, calls)
        self.assertIsNone(fillet_robust._turns("fillet", shape, items, None, once))
        self.assertEqual(self.turns, [])  # never the rounds built one after the other
        self.assertEqual(fillet_robust._STATE["why"], "corner")
        self.assertEqual(calls, [0.1])  # (asked at a small size, once)
        fillet_robust._turns("fillet", shape, [(1, 5.0, 5.0), (2, 5.0, 5.0)], None, once)
        self.assertEqual(calls, [0.1])  # the same part and edges: remembered

    def test_two_runs_where_one_run_fits_no_size(self):
        # (the Tensegrity: OpenCASCADE gives up there at every size)
        calls, shape = [], part()
        items = [(1, 0.5, 0.5), (2, 0.5, 0.5)]
        result = fillet_robust._turns("fillet", shape, items, None, self.once_up_to(0.0, calls))
        self.assertEqual(result, "two runs")
        self.assertEqual(fillet_robust._STATE["why"], "")

    def test_the_group_is_refused_as_a_corner(self):
        calls, shape = [], part()
        fillet_robust.fillet_section.build = lambda kind, shape, items: None
        items = [(1, 3.59, 3.59), (2, 3.59, 3.59)]
        once = self.once_up_to(1.97, calls)
        self.assertIsNone(fillet_robust._group("fillet", shape, shape, items, None, once, True))
        self.assertEqual(fillet_robust._STATE["why"], "corner")
        small = [(1, 1.97, 1.97), (2, 1.97, 1.97)]
        built = fillet_robust._group("fillet", shape, shape, small, None, once, False)
        self.assertEqual(built, "one run")  # the one fillet of both, not two runs
        self.assertTrue(fillet_robust._STATE["plain"])
        self.assertEqual(self.turns, [])

    def test_each_alone_fits_by_its_own_route(self):
        # the foot's round runs past the narrowing top face: its swept section builds it
        # alone, the kernel's one run does not; it is not "in the way"
        class Solid:
            Solids = [1]

            def isNull(self):
                return False

        def once(kind, shape, items, tag):
            if items[0][0] == 2:
                raise blend.BlendError("command not done")
            return Solid()

        fillet_robust.fillet_section.build = lambda kind, shape, items: "swept"
        blocked, every = fillet_robust._alone(
            "fillet", part(), [(1, 3.59, 3.59), (2, 3.59, 3.59)], None, once
        )
        self.assertEqual((blocked, every), ([], True))
        fillet_robust.fillet_section.build = lambda kind, shape, items: None
        blocked, every = fillet_robust._alone(
            "fillet", part(), [(1, 3.59, 3.59), (2, 3.59, 3.59)], None, once
        )
        self.assertEqual((blocked, every), (["Edge2"], False))

    def test_the_words(self):
        refused = fillet_robust.Refused("command not done", [], "corner")
        text = fillet_robust.refusal_text(
            part(), refused, 2, "fillet", "Radius 3.59 mm is too big here."
        )
        self.assertTrue(text.startswith("Radius 3.59 mm is too big here."))  # a limit
        self.assertIn("These edges meet at a corner where rounds of this size do not fit", text)
        self.assertIn("each edge takes one on its own", text)
        self.assertNotIn("cannot be rounded", text)
        bevel = fillet_robust.in_the_way(part(), [], 2, "chamfer", "corner")
        self.assertIn("bevels of this size do not fit together", bevel)


class FailedSizesTests(unittest.TestCase):
    """A group refused at one size is not refused at a larger one without being built: a
    round just past the rim of a ledge, cut flush by the wall, builds where a smaller one did
    not (Luca's prism's foot: 3.59 mm refused once, then every size up to 4 mm, which all
    build; the independent verifier, 2026-12-16)."""

    def setUp(self):
        self.saved = {name: getattr(fillet_robust, name) for name in ("_group", "_shape_key")}
        fillet_robust._shape_key = lambda shape: ("part", id(shape))
        fillet_robust._STATE["fails"].clear()
        fillet_robust._STATE["suspects"] = []
        self.calls = []

        def group(kind, shape, work, part, tag, once, alone):
            size = max(max(a, b) for _i, a, b in part)
            self.calls.append(size)
            return None if 3.585 < size < 3.6 else "built %g" % size

        fillet_robust._group = group

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(fillet_robust, name, value)
        fillet_robust._STATE["fails"].clear()
        fillet_robust._STATE["suspects"] = []

    def test_a_larger_size_is_built(self):
        shape = part()
        result, _blocked = fillet_robust._by_groups("fillet", shape, [(5, 3.59, 3.59)], None, None)
        self.assertIsNone(result)
        for size in (3.8, 3.61, 4.0):
            result, _blocked = fillet_robust._by_groups(
                "fillet", shape, [(5, size, size)], None, None
            )
            self.assertEqual(result, "built %g" % size)
        self.assertEqual(self.calls, [3.59, 3.8, 3.61, 4.0])

    def test_the_same_sizes_are_not_built_again(self):
        shape = part()
        fillet_robust._by_groups("fillet", shape, [(5, 3.59, 3.59)], None, None)
        result, _blocked = fillet_robust._by_groups("fillet", shape, [(5, 3.59, 3.59)], None, None)
        self.assertIsNone(result)
        self.assertEqual(self.calls, [3.59])  # remembered at that very size
        # another part (another hash) is built
        fillet_robust._by_groups("fillet", part(), [(5, 3.59, 3.59)], None, None)
        self.assertEqual(self.calls, [3.59, 3.59])


class Checked:
    """A part that counts how often OpenCASCADE's (slow) check runs on it."""

    def __init__(self, code, clean=True):
        self.code, self.clean, self.checks, self.Edges = code, clean, 0, []

    def hashCode(self):
        return self.code

    def isSame(self, other):
        return other is self

    def check(self, _bop=False):
        self.checks += 1
        if not self.clean:
            raise ValueError("an edge does not lie on its face")


class CleanIsKept(unittest.TestCase):
    def setUp(self):
        fillet_robust._STATE["tables"] = []
        fillet_robust._STATE["clean"] = []

    def test_the_check_runs_once_for_a_part(self):
        # the book replay (Fire Piston): the check takes seconds on a part with a modeled
        # thread, and it ran again whenever the tables of other solids had pushed the
        # part's table out (every second trial of a chamfer size)
        piston, dirty = Checked(1), Checked(2, clean=False)
        self.assertTrue(fillet_robust._clean(piston))
        self.assertFalse(fillet_robust._clean(dirty))
        for code in range(10, 10 + fillet_robust._KEEP_TABLES + 2):
            fillet_robust._table(Checked(code))  # the part-way solids of other routes
        self.assertTrue(fillet_robust._clean(piston))
        self.assertFalse(fillet_robust._clean(dirty))
        self.assertEqual((piston.checks, dirty.checks), (1, 1))

    def test_another_part_with_the_same_hash_is_checked_itself(self):
        one, other = Checked(7), Checked(7, clean=False)
        self.assertTrue(fillet_robust._clean(one))
        self.assertFalse(fillet_robust._clean(other))
        self.assertEqual(other.checks, 1)


class Tolerant:
    """A shape whose largest edge / corner tolerance is `worst` (mm)."""

    def __init__(self, worst):
        self.worst = worst

    def getTolerance(self, mode):
        assert mode == 1  # the largest
        return self.worst


class BlownTests(unittest.TestCase):
    """A blend's result that counts as valid but needs millimetre tolerances is not one (the
    three feet of Luca's prism on a 2 mm ledge: edges at 14 mm, the part common with it
    empty). The real case: Fission180Tests/headless/fillet_overhang_check.py."""

    def test_millimetre_tolerances_are_blown(self):
        self.assertTrue(fillet_robust.blown(Tolerant(14.36), Tolerant(1e-7)))
        self.assertTrue(fillet_robust.blown(Tolerant(0.2), Tolerant(1e-5)))

    def test_a_blends_usual_tolerances_are_not(self):
        self.assertFalse(fillet_robust.blown(Tolerant(1e-4), Tolerant(1e-7)))
        self.assertFalse(fillet_robust.blown(Tolerant(0.05), Tolerant(1e-7)))

    def test_a_part_that_was_loose_already_may_stay_so(self):
        # (ten times the part's own: a part with 0.02 mm edges keeps 0.15 mm ones)
        self.assertFalse(fillet_robust.blown(Tolerant(0.15), Tolerant(0.02)))
        self.assertTrue(fillet_robust.blown(Tolerant(0.25), Tolerant(0.02)))

    def test_unknown_is_not_blown(self):
        self.assertFalse(fillet_robust.blown(object(), Tolerant(1e-7)))


class _Shell:
    def isClosed(self):
        return True


class _Solid:
    Shells = [_Shell()]


class _Part:
    """A valid one-solid shape; isSame only to itself."""

    def __init__(self):
        self.Solids = [_Solid()]

    def isNull(self):
        return False

    def isValid(self):
        return True

    def isSame(self, other):
        return other is self


class Vec3:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z

    def __mul__(self, k):
        return Vec3(self.x * k, self.y * k, self.z * k)


class StraysTests(unittest.TestCase):
    """A result that leaves the room a blend of its edges has (fillet_robust.strays: a face
    that touches no blended edge cut into, a new face out of the changed faces' box or the
    part's) is no result: sound() asks it for the blend first() / retry() are building. The
    geometry runs in real FreeCAD: Fission180Tests/headless/blend_outside_check.py."""

    def setUp(self):
        fillet_robust.reset()
        self.saved = fillet_robust.strays, fillet_robust._STATE["pick"]

    def tearDown(self):
        fillet_robust.strays, fillet_robust._STATE["pick"] = self.saved
        fillet_robust.reset()

    def test_sound_asks_strays_for_the_blend_being_built(self):
        base, other = _Part(), _Part()
        asked = []

        def strays(kind, result, part, items):
            asked.append((kind, part, items))
            return "runs off"

        fillet_robust.strays = strays
        with fillet_robust._picking("fillet", base, [(3, 10.0, 1.0)]):
            self.assertFalse(fillet_robust.sound(_Part(), base))
            self.assertEqual(asked, [("fillet", base, [(3, 10.0, 1.0)])])
            # another part (a route's wider copy): not this blend's, not asked
            self.assertTrue(fillet_robust.sound(_Part(), other))
            self.assertEqual(len(asked), 1)
        # the blend is over: a check of a solid of the caller's own is not this blend's
        self.assertTrue(fillet_robust.sound(_Part(), base))
        self.assertEqual(len(asked), 1)
        # the blend said outright (fillet_sets.kernel's check of the kernel's one run)
        self.assertFalse(fillet_robust.sound(_Part(), base, "chamfer", [(4, 2.0, 2.0)]))
        self.assertEqual(asked[-1], ("chamfer", base, [(4, 2.0, 2.0)]))
        fillet_robust.strays = lambda *a: ""
        self.assertTrue(fillet_robust.sound(_Part(), base, "chamfer", [(4, 2.0, 2.0)]))

    def test_nothing_picked_nothing_asked(self):
        fillet_robust.strays = lambda *a: "too far"
        base = _Part()
        with fillet_robust._picking("fillet", base, []):
            self.assertTrue(fillet_robust.sound(_Part(), base))
        self.assertTrue(fillet_robust.sound(_Part(), base, "fillet", []))

    def test_what_cannot_be_told_is_not_wrong(self):
        self.assertEqual(fillet_robust.strays("fillet", object(), object(), [(1, 1.0, 1.0)]), "")

    def test_a_lines_direction_one_way(self):
        flipped = fillet_robust._canonical(Vec3(-1.0, 0.0, 0.0))
        self.assertEqual((flipped.x, flipped.y, flipped.z), (1.0, -0.0, -0.0))
        up = fillet_robust._canonical(Vec3(1e-12, -1.0, 0.0))
        self.assertEqual(round(up.y, 9), 1.0)

    def test_rounded_numbers_of_one_surface_are_one_key(self):
        self.assertEqual(fillet_robust._rounded(-0.0, 5.0000000001), (0.0, 5.0))
        self.assertEqual(hash(fillet_robust._rounded(-0.0)), hash(fillet_robust._rounded(0.0)))


if __name__ == "__main__":
    unittest.main()
