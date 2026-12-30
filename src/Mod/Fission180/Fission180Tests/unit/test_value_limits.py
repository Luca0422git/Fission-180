# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value past what fits stops at the largest value that works (fission180/value_limits.py,
Luca 2026-10-21): the search, the rounding toward the safe side, the check that the rounded
value really builds, and the cache that keeps drags from running a search on every step.
Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import value_limits as vl  # noqa: E402


class Counter:
    """works(value): True up to `edge` (a fillet that fits up to 3.4789 mm), counting builds."""

    def __init__(self, edge, lower=None, bad=()):
        self.edge = edge
        self.lower = lower
        self.bad = set(bad)  # values that fail although under the edge (a jumpy kernel)
        self.calls = []

    def __call__(self, value):
        self.calls.append(value)
        if round(value, 6) in self.bad:
            return False
        if self.lower is not None and value < self.lower:
            return False
        return value <= self.edge


class Tidy(unittest.TestCase):
    def test_rounds_toward_the_safe_side(self):
        self.assertEqual(vl.tidy(3.4789, 0.01, 0.0), 3.47)
        self.assertEqual(vl.tidy(-3.4789, 0.01, 0.0), -3.47)
        self.assertEqual(vl.tidy(3.4711, 0.01, 9.0), 3.48)
        self.assertEqual(vl.tidy(12.38, 0.1, 0.0), 12.3)
        self.assertEqual(vl.tidy(-12.38, 0.1, 0.0), -12.3)

    def test_a_tidy_value_stays(self):
        # 3.47 / 0.01 is 346.999... in floating point: it must not drop to 3.46
        self.assertEqual(vl.tidy(3.47, 0.01, 0.0), 3.47)
        self.assertEqual(vl.tidy(0.3, 0.1, 0.0), 0.3)
        self.assertEqual(vl.tidy(-0.3, 0.1, 0.0), -0.3)

    def test_steps(self):
        self.assertEqual(vl.step_for("deg"), 0.1)
        self.assertAlmostEqual(vl.step_for("mm"), 0.01)  # FreeCAD's default 2 decimals


class Notes(unittest.TestCase):
    def test_words(self):
        self.assertEqual(vl.note_reached(3.47, "hi"), "Largest that fits here: 3.47 mm")
        self.assertEqual(vl.note_reached(-3.2, "lo"), "Furthest that fits here: -3.20 mm")
        # review finding L6: a lower limit on a positive value, and a count without a unit
        self.assertEqual(vl.note_reached(2.5, "lo"), "Smallest that fits here: 2.50 mm")
        self.assertEqual(vl.note_typed(20.0, 9.99, ""), "20 does not fit: limited to 9.99")
        self.assertEqual(vl.note_reached(9.99, "hi", ""), "Largest that fits here: 9.99")
        limiter = vl.Limiter()
        limiter.cache.store(vl.make_key("coil"), "hi", 9.99, 20.0)
        self.assertEqual(limiter.clamp(vl.make_key("coil"), 20.0, typed=True, unit=""), 9.99)
        self.assertEqual(limiter.note, "20 does not fit: limited to 9.99")
        self.assertEqual(vl.note_reached(12.3, "hi", "deg"), "Largest that fits here: 12.3°")
        self.assertEqual(vl.note_typed(5, 3.47), "5 mm does not fit: limited to 3.47 mm")
        self.assertEqual(vl.note_typed(40, 12.3, "deg"), "40° does not fit: limited to 12.3°")

    def test_limit_errors(self):
        for text in (
            "Radius 50 mm is too big here: the round does not fit on the faces next to it.",
            "A 12 mm inside wall is too thick for this part: the walls run into each other.",
            "The faces cannot be tilted this far: try a smaller angle, or draft fewer faces.",
            "Pushing by -40 mm would remove the whole body. Use a smaller distance.",
            "At 60° the bevel never reaches the face on the other side of the edge.",
        ):
            self.assertTrue(vl.is_limit_error(text), text)
        for text in ("Select the edges or faces to fillet.", "Pick the faces to draft.", ""):
            self.assertFalse(vl.is_limit_error(text), text)


class Search(unittest.TestCase):
    def test_finds_the_tidy_limit(self):
        works = Counter(3.4789)
        limit, exact = vl.search(works, 1.0, 50.0, 0.01)
        self.assertEqual(limit, 3.47)
        self.assertTrue(exact)
        self.assertTrue(works(limit))

    def test_lower_limit(self):
        # a push into the part: -3.2 works, -3.3 removes the whole body
        works = Counter(1e9, lower=-3.2345)
        limit, _exact = vl.search(works, 0.5, -40.0, 0.01)
        self.assertEqual(limit, -3.23)

    def test_negative_angle(self):
        works = Counter(1e9, lower=-17.77)
        limit, _exact = vl.search(works, -0.1, -80.0, 0.1)
        self.assertEqual(limit, -17.7)

    def test_rounded_value_is_built_again(self):
        # 3.47 is on the failing edge (a jumpy kernel): the next tidy value toward safety
        works = Counter(3.4789, bad=[3.47])
        limit, _exact = vl.search(works, 1.0, 50.0, 0.01)
        self.assertEqual(limit, 3.46)
        self.assertIn(3.47, [round(c, 6) for c in works.calls])

    def test_not_a_limit(self):
        # nothing works (the good value itself fails): no limit, the refusal stays
        works = Counter(-1.0)
        self.assertEqual(vl.search(works, 1.0, 50.0, 0.01), (None, False))

    def test_not_a_limit_after_a_short_scan(self):
        # nothing works: the start value and SCAN_TRIES values between, then no limit
        works = Counter(-1.0)
        self.assertEqual(vl.search(works, 0.1, 1.0, 0.01), (None, False))
        self.assertEqual(len(works.calls), 1 + vl.SCAN_TRIES)

    def test_the_smallest_size_refused_a_bigger_one_built(self):
        # a fillet on a lofted skin (wave 7, fix-8): OpenCASCADE refuses 0.1 mm and builds
        # 0.15 to 0.49 mm; 1 mm typed is held at 0.49 (it ended with "no limit", no note)
        works = Counter(0.4999, lower=0.12)
        limit, exact = vl.search(works, 0.1, 1.0, 0.01)
        self.assertEqual(limit, 0.49)
        self.assertTrue(exact)
        self.assertLess(len(works.calls), 20)
        limiter = vl.Limiter()
        key = vl.make_key("skin")
        self.assertEqual(limiter.find(key, Counter(0.4999, lower=0.12), 1.0, 0.1), 0.49)
        self.assertEqual(limiter.clamp(key, 1.0, typed=True), 0.49)
        self.assertEqual(limiter.note, "1 mm does not fit: limited to 0.49 mm")

    def test_scan_values(self):
        self.assertEqual(
            [round(v, 4) for v in vl._between(0.1, 1.0, 4)], [0.1585, 0.2512, 0.3981, 0.631]
        )
        self.assertEqual(vl._between(1.0, 3.0, 3), [1.5, 2.0, 2.5])
        self.assertEqual(vl._between(-0.5, 2.0, 4), [0.0, 0.5, 1.0, 1.5])
        self.assertEqual(vl._between(1.0, 1.0, 4), [])

    def test_good_known_is_not_built(self):
        works = Counter(3.4789)
        vl.search(works, 1.0, 50.0, 0.01, good_known=True)
        self.assertNotIn(1.0, works.calls)

    def test_exception_counts_as_failure(self):
        def works(value):
            if value > 2.5:
                raise RuntimeError("kernel gave up")
            return True

        self.assertEqual(vl.search(works, 0.5, 9.0, 0.01)[0], 2.5)

    def test_tidy_trials(self):
        # the trials are tidy values when one lies between: the last one that works is the
        # answer, no build of the tidy value under an untidy one (Draft on a part of 180
        # faces: 11 trial drafts of ~0.3 s became 8)
        works = Counter(7.95)
        self.assertEqual(vl.search(works, 3.0, 15.0, 0.1), (7.9, True))
        self.assertLessEqual(len(works.calls), 8)
        self.assertTrue(all(abs(v * 10 - round(v * 10)) < 1e-9 for v in works.calls))

    def test_time_budget(self):
        # a slow part: the clock jumps 1 s a build; the search stops after MIN_TRIALS and
        # still returns a value that works (safe side)
        now = [0.0]

        def clock():
            return now[0]

        def works(value):
            now[0] += 1.0
            return value <= 3.4789

        limit, exact = vl.search(works, 0.01, 100.0, 0.01, budget=1.5, clock=clock)
        self.assertFalse(exact)
        self.assertIsNotNone(limit)
        self.assertLessEqual(limit, 3.4789)
        self.assertLessEqual(now[0], vl.MIN_TRIALS + vl.VERIFY_TRIES + 1)


class Cache(unittest.TestCase):
    def test_key_freezes_inputs(self):
        a = vl.make_key("Edge1", ["Edge1", "Edge2"], {"type": "equal", "d2": 1.0})
        b = vl.make_key("Edge1", ["Edge1", "Edge2"], {"d2": 1.0000000000001, "type": "equal"})
        self.assertEqual(a, b)
        self.assertNotEqual(a, vl.make_key("Edge1", ["Edge1"], {"type": "equal", "d2": 1.0}))
        hash(a)

    def test_clamp_both_sides(self):
        cache = vl.LimitCache()
        key = vl.make_key("x")
        cache.store(key, "hi", 3.47, 3.48)
        cache.store(key, "lo", -2.0, -2.01)
        self.assertEqual(cache.clamp(key, 9.0), (3.47, 3.47, "hi"))
        self.assertEqual(cache.clamp(key, -9.0), (-2.0, -2.0, "lo"))
        self.assertEqual(cache.clamp(key, 1.0), (1.0, None, None))
        self.assertEqual(cache.clamp(vl.make_key("other"), 9.0), (9.0, None, None))

    def test_a_limit_holds_its_own_side_of_zero(self):
        # a coil's height may not get under 10.01 going down, yet dragged through zero it is
        # a coil the other way (-20 works): the limit must not hold it at +10.01
        limiter = vl.Limiter()
        key = vl.make_key("coil")

        def works(value):
            return abs(value) >= 10.0 or value == 0.0

        self.assertEqual(limiter.find(key, works, 5.0, 12.0, good_known=True), 10.0)
        self.assertEqual(limiter.clamp(key, 7.0), 10.0)
        self.assertEqual(limiter.clamp(key, -20.0), -20.0)  # the other side: as it is
        # the negative side gets its own limit, kept apart
        self.assertEqual(limiter.find(key, works, -5.0, -12.0, good_known=True), -10.0)
        self.assertEqual(limiter.clamp(key, -7.0), -10.0)
        self.assertEqual(limiter.clamp(key, 7.0), 10.0)

    def test_size_bound(self):
        cache = vl.LimitCache(size=3)
        for i in range(5):
            cache.store(vl.make_key(i), "hi", 1.0, 2.0)
        self.assertEqual(len(cache.entries), 3)
        self.assertIsNone(cache.get(vl.make_key(0), "hi"))


class LimiterFlow(unittest.TestCase):
    """What a dialog does while an arrow is dragged far past the limit and back."""

    def test_one_search_for_a_whole_drag(self):
        limiter = vl.Limiter()
        works = Counter(3.4789)
        key = vl.make_key("shape", ("Edge1",), {"kind": "fillet"})
        # first step past the limit: refused by the preview, the limit is searched once
        self.assertEqual(limiter.clamp(key, 4.0), 4.0)
        limit = limiter.find(key, works, 4.0, 1.0, good_known=True)
        self.assertEqual(limit, 3.47)
        builds = len(works.calls)
        # every further drag step reuses it: no build, no search
        for value in (5.0, 8.0, 20.0, 50.0):
            self.assertEqual(limiter.clamp(key, value), 3.47)
            self.assertEqual(limiter.note, "Largest that fits here: 3.47 mm")
        self.assertEqual(len(works.calls), builds)
        self.assertEqual(limiter.searches, 1)
        # let go right on the limit: still said
        self.assertEqual(limiter.clamp(key, 3.47), 3.47)
        self.assertEqual(limiter.note, "Largest that fits here: 3.47 mm")
        # back below the limit: the value is used as it is, the note goes
        self.assertEqual(limiter.clamp(key, 2.0), 2.0)
        self.assertEqual(limiter.note, "")

    def test_typed_note(self):
        limiter = vl.Limiter()
        key = vl.make_key("k")
        limiter.cache.store(key, "hi", 3.47, 3.48)
        self.assertEqual(limiter.clamp(key, 5.0, typed=True), 3.47)
        self.assertEqual(limiter.note, "5 mm does not fit: limited to 3.47 mm")

    def test_other_inputs_search_again(self):
        limiter = vl.Limiter()
        one = vl.make_key("shape", ("Edge1",))
        two = vl.make_key("shape", ("Edge1", "Edge5"))
        self.assertEqual(limiter.find(one, Counter(3.4789), 9.0, 1.0), 3.47)
        self.assertEqual(limiter.find(two, Counter(2.2), 9.0, 1.0), 2.2)
        self.assertEqual(limiter.searches, 2)
        self.assertEqual(limiter.clamp(one, 9.0), 3.47)
        self.assertEqual(limiter.clamp(two, 9.0), 2.2)

    def test_no_limit_is_remembered(self):
        limiter = vl.Limiter()
        key = vl.make_key("k")
        works = Counter(-1.0)  # nothing works: not a limit
        self.assertIsNone(limiter.find(key, works, 9.0, 1.0))
        calls = len(works.calls)
        self.assertIsNone(limiter.find(key, works, 12.0, 1.0))
        self.assertEqual(len(works.calls), calls)
        self.assertEqual(limiter.searches, 1)

    def test_a_search_cut_short_is_not_a_wall(self):
        # review finding L2: on a slow part the time budget stops the bisection after
        # MIN_TRIALS builds (50 -> 10, 4.47, 3.24 all refused): 2.0 (the value that worked) is
        # used for the 50 typed, but values between 2.0 and 3.24 were never tried: they must
        # be built, not held at 2.0 ("2.5 mm does not fit" while it does)
        now = [0.0]

        def clock():
            return now[0]

        works = Counter(3.0)

        def slow(value):
            now[0] += 2.0
            return works(value)

        # (the guard is 30 s since wave 7; 1.5 s here, to have it stop the search)
        limiter = vl.Limiter(budget=1.5)
        limiter.search_clock = clock
        key = vl.make_key("plate", "61 edges")
        limit = limiter.find(key, slow, 50.0, 2.0, good_known=True)
        self.assertEqual(limit, 2.0)
        self.assertEqual(len(works.calls), vl.MIN_TRIALS)
        refused = min(works.calls)
        self.assertGreater(refused, 3.0)
        # 2.5 and 3.0 were never tried: used as they are (the preview tries them)
        self.assertEqual(limiter.clamp(key, 2.5, typed=True), 2.5)
        self.assertEqual(limiter.note, "")
        self.assertEqual(limiter.clamp(key, 3.0, typed=True), 3.0)
        # past the nearest refused value: held without a build, and said
        self.assertEqual(limiter.clamp(key, 9.0, typed=True), 2.0)
        # (the guard stopped that search: the value is not presented as the exact limit)
        self.assertEqual(limiter.note, "9 mm does not fit: limited to about 2.00 mm")
        # 3.1 (under the nearest refused value) refused by its preview: the gap 2.0 .. 3.1 is
        # searched, a better limit found
        calls = len(works.calls)
        limit = limiter.find(key, slow, 3.1, 2.0, good_known=True)
        self.assertGreater(len(works.calls), calls)
        self.assertGreater(limit, 2.0)
        self.assertLessEqual(limit, 3.0)
        # and 9 is still held, at the better limit
        self.assertEqual(limiter.clamp(key, 9.0), limit)

    def test_far_apart_the_search_stays_near_the_good_value(self):
        # review finding L3: a shell wall of 0.01 works, 50 is refused, 2.9 is the limit and
        # walls of 8 to 30 crashed OpenCASCADE's validity check: the first build is not 25
        works = Counter(2.9)
        self.assertEqual(vl.search(works, 0.01, 50.0, 0.01)[0], 2.9)
        self.assertLess(works.calls[0], 1.0)
        self.assertLess(max(works.calls), 8.0)
        # the same on the negative side (a taper of -0.1 works, -50 does not)
        self.assertAlmostEqual(vl._middle(-0.1, -50.0), -(5.0**0.5))
        # close together, or across zero: the middle
        self.assertEqual(vl._middle(2.0, 4.0), 3.0)
        self.assertEqual(vl._middle(0.0, 40.0), 20.0)
        self.assertEqual(vl._middle(-1.0, 7.0), 3.0)

    def test_an_exact_limit_is_a_wall(self):
        limiter = vl.Limiter()
        key = vl.make_key("k")
        self.assertEqual(limiter.find(key, Counter(3.4789), 50.0, 1.0, good_known=True), 3.47)
        self.assertEqual(limiter.clamp(key, 3.6, typed=True), 3.47)

    def test_lower_side(self):
        limiter = vl.Limiter()
        key = vl.make_key("face")
        limit = limiter.find(key, Counter(1e9, lower=-3.2345), -40.0, 0.0)
        self.assertEqual(limit, -3.23)
        self.assertEqual(limiter.clamp(key, -50.0), -3.23)
        self.assertEqual(limiter.note, "Furthest that fits here: -3.23 mm")
        self.assertEqual(limiter.clamp(key, 10.0), 10.0)  # the other side has no limit


class Gaps(Counter):
    """works(value): True up to `edge`, and again from `again` up to `far` (a round just past
    the rim of a ledge, cut flush by the wall: the independent verifier, 2026-12-16)."""

    def __init__(self, edge, again, far):
        Counter.__init__(self, edge)
        self.again, self.far = again, far

    def __call__(self, value):
        self.calls.append(value)
        return value <= self.edge or self.again <= value <= self.far


class NoSmaller(unittest.TestCase):
    """A refusal when not even the smallest value builds: its advice to use a smaller value is
    taken out (the independent verifier, 2026-12-16: a modeled thread's end, refused at every
    size, the greyed OK's tooltip said "use a smaller size")."""

    LANDS = (
        "Radius 0.5 mm is too big here: the round does not fit on the faces next to it. It "
        "would run past the end of a face next to its edge (or over a hole in that face): use "
        "a smaller size."
    )

    def test_the_advice_goes_and_it_says_nothing_smaller_fits(self):
        text = vl.no_smaller(self.LANDS, "radius", 0.1)
        self.assertEqual(
            text,
            "Radius 0.5 mm does not fit here: the round has no room on the faces next to it. It "
            "would run past the end of a face next to its edge (or over a hole in that face). "
            "No smaller radius fits either: Fission 180 tried down to 0.1 mm.",
        )
        self.assertNotIn("too big", text)
        self.assertNotIn("use a smaller", text.lower())
        self.assertEqual(vl.no_smaller(text, "radius", 0.1), text)  # (said once)

    def test_other_advice_stays(self):
        corner = vl.no_smaller(
            "Radius 5 mm is too big here: the round does not fit on the faces next to it. These "
            "edges meet at a corner where rounds of this size do not fit together, although "
            "each edge takes one on its own: use a smaller size, or leave an edge out.",
            "radius",
        )
        self.assertIn("each edge takes one on its own: leave an edge out.", corner)
        self.assertTrue(corner.endswith("No smaller radius fits either."))
        lands = vl.no_smaller(
            "Distance 2 mm is too big here: the bevel does not fit on the faces next to it. On 2 "
            "of the 4 edges the bevel would run past the end of a face next to the edge (or over "
            "a hole in that face); the other 2 have room. Leave those 2 out, or use a smaller "
            "size.",
            "distance",
            0.01,
        )
        self.assertIn("the bevel has no room on the faces next to it", lands)
        self.assertIn("Leave those 2 out. No smaller distance fits either", lands)
        sets = vl.no_smaller(
            "The sets do not fit together where they meet: make one of them smaller.", "size"
        )
        self.assertEqual(
            sets, "The sets do not fit together where they meet. No smaller size " "fits either."
        )
        for text in (
            "This fillet would cut the part into pieces. Use a smaller radius.",
            "The result is not a valid solid. Try a smaller size or fewer edges.",
            "Distances 1 mm and 2 mm are too big here: the round does not fit on the faces next "
            "to it.",
        ):
            out = vl.no_smaller(text, "size").lower()
            self.assertNotIn("use a smaller", out)
            self.assertNotIn("try a smaller", out)
            self.assertNotIn("too big", out)


class TypedPastTheRefusedValue(unittest.TestCase):
    """A fillet's sizes that build need not be one interval: 3.59 refused, 3.6 to 14.9 built
    (Luca's prism's foot on a cylinder's top, the independent verifier, 2026-12-16). In the
    Fillet dialog (build_typed_past) a number typed past the size whose refusal found the
    limit is built, not held at a limit found for a smaller size; a drag still stops there."""

    def setUp(self):
        self.limiter = vl.Limiter()
        self.limiter.build_typed_past = True
        self.key = vl.make_key("prism", ("Edge5",))
        self.works = Gaps(3.58, 3.6, 14.9)
        # 3.59 typed, refused by its preview: the limit for it is 3.58
        self.assertEqual(self.limiter.find(self.key, self.works, 3.59, 0.01), 3.58)

    def test_typed_past_it_is_built(self):
        self.assertEqual(self.limiter.clamp(self.key, 3.8, typed=True), 3.8)
        self.assertEqual(self.limiter.note, "")
        self.assertEqual(self.limiter.clamp(self.key, 7.5, typed=True), 7.5)

    def test_typed_up_to_it_is_held(self):
        self.assertEqual(self.limiter.clamp(self.key, 3.59, typed=True), 3.58)
        self.assertEqual(self.limiter.note, "3.59 mm does not fit: limited to 3.58 mm")

    def test_dragged_past_it_stops_at_the_limit(self):
        self.assertEqual(self.limiter.clamp(self.key, 3.8), 3.58)
        self.assertEqual(self.limiter.note, "Largest that fits here: 3.58 mm")

    def test_a_refusal_past_it_searches_the_gap_and_finds_the_real_limit(self):
        self.assertEqual(self.limiter.cached(self.key, 16.0, 0.01), (False, None))
        self.assertEqual(self.limiter.find(self.key, self.works, 16.0, 0.01), 14.9)
        self.assertEqual(self.limiter.searches, 2)
        self.assertEqual(self.limiter.clamp(self.key, 20.0), 14.9)
        self.assertEqual(self.limiter.clamp(self.key, 10.0, typed=True), 10.0)

    def test_nothing_better_in_the_gap_keeps_the_limit(self):
        works = Counter(3.58)
        self.assertEqual(self.limiter.find(self.key, works, 9.0, 0.01), 3.58)
        # 9 is the refused value now: a number up to it is held at once, a drag too
        self.assertEqual(self.limiter.cached(self.key, 8.0, 0.01), (True, 3.58))
        self.assertEqual(self.limiter.clamp(self.key, 8.0, typed=True), 3.58)
        self.assertEqual(self.limiter.clamp(self.key, 12.0), 3.58)

    def test_off_by_default(self):
        limiter = vl.Limiter()
        self.assertFalse(limiter.build_typed_past)
        limiter.cache.store(self.key, "hi", 3.58, 3.59)
        self.assertEqual(limiter.clamp(self.key, 3.8, typed=True), 3.58)
        self.assertEqual(limiter.cached(self.key, 3.8, 0.01), (True, 3.58))

    def test_the_gap_is_found_exactly_with_few_refusals(self):
        # (the Fillet dialog bounds a search past a known limit by its refusals: 14.9 is
        # found with two, as without the bound)
        self.limiter.gap_refusals = vl.GAP_REFUSALS
        self.assertEqual(self.limiter.find(self.key, self.works, 16.0, 0.01), 14.9)
        self.assertNotIn(self.key, self.limiter.rough)


class TeslaInlet(Counter):
    """works(value): the round where the Tesla Turbine's inlet tube leaves its housing, as
    OpenCASCADE builds it (replay_13_tesla_turbine, 2026-12-16): 0.1585 to 0.2 mm and 1.13 to
    2.68 mm build, every other size tried is refused, each refusal near 2.68 after seconds."""

    def __call__(self, value):
        self.calls.append(value)
        return 0.1585 <= value <= 0.2 or 1.13 <= value <= 2.68


class GapRefusals(unittest.TestCase):
    """A search past a known limit stops at its GAP_REFUSALS-th refusal (the Fillet dialog):
    the Tesla Turbine's 0.25 in (6.35 mm) typed after the default 1 mm found a limit of 0.2 mm
    was refused, and the exact search of the gap from 0.2 to 6.35 then refused 2.69 to 4.51 mm,
    nine sizes at up to 5 s each: the preview took 27 s more than before the gap was searched
    at all, and CI's 30 s wait ran out (run 49790461439). Counted, so the same on any computer."""

    def setUp(self):
        self.limiter = vl.Limiter()
        self.limiter.build_typed_past = True
        self.limiter.gap_refusals = vl.GAP_REFUSALS
        self.key = vl.make_key("housing", ("Edge12",))
        self.works = TeslaInlet(None)
        # the default 1 mm refused: its limit, searched from the smallest size
        self.assertEqual(self.limiter.find(self.key, self.works, 1.0, 0.1), 0.2)
        self.first = list(self.works.calls)
        self.works.calls.clear()

    def test_typed_past_the_refused_size_is_built_and_its_gap_searched_briefly(self):
        self.assertEqual(self.limiter.clamp(self.key, 6.35, typed=True), 6.35)
        limit = self.limiter.find(self.key, self.works, 6.35, 0.1)
        self.assertEqual(limit, 2.68)
        refused = [v for v in self.works.calls if not (1.13 <= v <= 2.68)]
        self.assertEqual(len(refused), vl.GAP_REFUSALS, self.works.calls)
        self.assertLessEqual(len(self.works.calls), vl.GAP_REFUSALS + 2, self.works.calls)
        # stopped short of the box's step: not said as the exact limit
        self.limiter.limited(self.key, 6.35, limit, True)
        self.assertEqual(self.limiter.note, "6.35 mm does not fit: limited to about 2.68 mm")
        # its wall is the refusal nearest it: a number between them is built, one past it held
        wall = min(refused)
        self.assertEqual(wall, 3.14)
        self.assertEqual(self.limiter.clamp(self.key, 2.91, typed=True), 2.91)
        self.assertEqual(self.limiter.clamp(self.key, 1.5, typed=True), 1.5)
        self.assertEqual(self.limiter.clamp(self.key, wall + 0.5, typed=True), 2.68)
        self.assertEqual(self.limiter.clamp(self.key, 5.0), 2.68)  # a drag stops there

    def test_the_wall_of_the_limit_before_does_not_hold_sizes_under_the_new_one(self):
        # (the wall kept from the 0.2 mm limit lay below 2.68: 1.5, which builds, was held at
        # 2.68, a larger size than the person typed)
        self.limiter.find(self.key, self.works, 6.35, 0.1)
        for value in (0.5, 1.5, 2.5):
            self.assertEqual(self.limiter.clamp(self.key, value, typed=True), value)
            self.assertEqual(self.limiter.clamp(self.key, value), value)

    def test_without_the_bound_the_gap_is_searched_to_the_step(self):
        # (every other dialog: no bound, as before)
        self.limiter.gap_refusals = None
        self.assertEqual(self.limiter.find(self.key, self.works, 6.35, 0.1), 2.68)
        refused = [v for v in self.works.calls if not (1.13 <= v <= 2.68)]
        self.assertEqual(len(refused), 9, self.works.calls)
        self.assertNotIn(self.key, self.limiter.rough)

    def test_the_first_search_is_not_bounded(self):
        self.assertEqual(self.first, [0.1, 0.1585, 0.4, 0.28, 0.22, 0.19, 0.2, 0.21])
        self.assertNotIn(self.key, self.limiter.rough)

    def test_nothing_better_in_the_gap_keeps_the_exact_limit(self):
        works = Counter(0.2)
        self.assertEqual(self.limiter.find(self.key, works, 6.35, 0.1), 0.2)
        self.assertLessEqual(len(works.calls), vl.GAP_REFUSALS)
        self.assertNotIn(self.key, self.limiter.rough)
        # 6.35 is the refused value now: anything up to it is held at once, without a build
        self.assertEqual(self.limiter.cached(self.key, 3.0, 0.1), (True, 0.2))
        self.assertEqual(self.limiter.clamp(self.key, 3.0, typed=True), 0.2)


class FakePanel(vl.LimitedValues):
    """A dialog with one value ("wall") that fits up to `edge` for the picks it has."""

    def __init__(self, edge=3.4789):
        self.limit_init()
        self.edge = edge
        self.picks = ("Face6",)
        self.value = 1.0
        self.builds = 0

    def limit_key(self, what):
        return vl.make_key("fake", self.picks, what)

    def limit_works(self, what):
        def works(value):
            self.builds += 1
            if value > self.edge:
                raise ValueError("A %g mm wall is too thick for this part." % value)
            return True

        return works

    def limit_value(self, what):
        return self.value

    def limit_set(self, what, value):
        self.value = value

    def edit(self, value, source):
        """What the dialog does with a new value: hold it, then 'preview' it."""
        self.value = self.limit_edit("wall", value, source)
        if self.value > self.edge:
            reason = "A %g mm wall is too thick for this part." % self.value
            if self.limit_refused(reason):
                return "held"
            return "error: " + self.limit_hint(reason)
        self.limit_good()
        return "ok"


class LimitedValuesFlow(unittest.TestCase):
    def test_drag_past_the_limit_and_back(self):
        p = FakePanel()
        self.assertEqual(p.edit(2.0, "dragged"), "ok")
        self.assertEqual(p.edit(6.0, "dragged"), "held")  # searched once, from 2.0 (known)
        self.assertEqual(p.value, 3.47)
        self.assertEqual(p.limits.note, "Largest that fits here: 3.47 mm")
        builds = p.builds
        for value in (8.0, 12.0, 30.0):  # further drag steps: the cache, nothing built
            self.assertEqual(p.edit(value, "dragged"), "ok")
            self.assertEqual(p.value, 3.47)
        self.assertEqual(p.builds, builds)
        self.assertEqual(p.limits.searches, 1)
        self.assertEqual(p.edit(2.5, "dragged"), "ok")  # back below: used as it is
        self.assertEqual(p.limits.note, "")

    def test_typed(self):
        p = FakePanel()
        p.edit(1.0, "typed")
        self.assertEqual(p.edit(5.0, "typed"), "held")
        self.assertEqual(p.value, 3.47)
        self.assertEqual(p.limits.note, "5 mm does not fit: limited to 3.47 mm")

    def test_formula_is_not_rewritten(self):
        p = FakePanel()
        p.edit(1.0, "typed")
        result = p.edit(5.0, "formula")
        self.assertTrue(result.startswith("error: "), result)
        self.assertIn("Largest that fits here: 3.47 mm.", result)
        self.assertEqual(p.value, 5.0)

    def test_other_picks_other_limit(self):
        p = FakePanel()
        p.edit(1.0, "typed")
        p.edit(9.0, "dragged")
        p.picks, p.edge = ("Face6", "Face2"), 2.0  # a face added: another limit
        self.assertEqual(p.edit(9.0, "dragged"), "held")
        self.assertEqual(p.value, 2.0)
        self.assertEqual(p.limits.searches, 2)

    def test_the_note_goes_when_another_input_changes(self):
        # review finding L5: Draft held at 71.5 ("80° does not fit"), then Flip clicked: the
        # note was still shown although 80 now fits
        p = FakePanel()
        p.edit(1.0, "typed")
        self.assertEqual(p.edit(5.0, "typed"), "held")
        self.assertEqual(p.limits.note, "5 mm does not fit: limited to 3.47 mm")
        p.picks = ("Face6", "flipped")  # an input in the limit's key
        self.assertEqual(p.limits.note, "")
        p.picks = ("Face6",)  # back: the note stays gone (it was about that edit)
        self.assertEqual(p.limits.note, "")
        # a note set by the dialog itself is kept as it is
        p.limits.note = "something"
        p.picks = ("Face1",)
        self.assertEqual(p.limits.note, "something")

    def test_forget(self):
        p = FakePanel()
        p.edit(1.0, "typed")
        p.limit_forget()
        self.assertFalse(p.limit_refused("A 9 mm wall is too thick for this part."))
        self.assertEqual(p.limit_hint("too thick"), "too thick")


class FakeField:
    """A DistanceField as ShowWhenLeft sees it: a value, the text being typed, the box."""

    class Widget:
        def __init__(self):
            self.slots = []
            self.editingFinished = self

        def connect(self, slot):
            self.slots.append(slot)

        def leave(self):
            for slot in self.slots:
                slot()

    def __init__(self, value):
        self._value = value
        self._typed = None
        self.widget = FakeField.Widget()

    def value(self):
        return self._value

    def set_value(self, value):
        self._value = value


class ShowLater(unittest.TestCase):
    def test_the_limit_shows_when_the_box_is_left(self):
        field = FakeField(5.0)
        field._typed = "5"  # being typed
        shower = vl.ShowWhenLeft()
        vl.show_held(shower, "wall", field, 5.0, 3.47)
        self.assertEqual(field.value(), 5.0)  # not rewritten under the cursor
        field._typed = None
        field.widget.leave()
        self.assertEqual(field.value(), 3.47)

    def test_something_else_typed_meanwhile(self):
        field = FakeField(5.0)
        field._typed = "5"
        shower = vl.ShowWhenLeft()
        shower.hold("wall", field, 5.0, 3.47)
        field._typed, field._value = None, 2.0  # the user typed 2 instead
        field.widget.leave()
        self.assertEqual(field.value(), 2.0)

    def test_not_typing_shows_at_once(self):
        field = FakeField(5.0)
        vl.show_held(vl.ShowWhenLeft(), "wall", field, 5.0, 3.47)
        self.assertEqual(field.value(), 3.47)


class FakeTimer:
    """What Background asks of its QTimer, run by hand (tick())."""

    def __init__(self):
        self.interval = 0
        self.running = False

    def setInterval(self, ms):
        self.interval = ms

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


def start_by_hand(job):
    """Background.start() without Qt: the test runs job._tick() itself."""
    job.timer = FakeTimer()
    vl.busy(job)
    job.timer.start()


class SoonPanel(FakePanel):
    """FakePanel whose refused values are looked for in the background (Draft's way)."""

    def __init__(self, edge=3.4789):
        super().__init__(edge)
        self.dragging = False
        self.ended = []

    def edit_soon(self, value, source="dragged"):
        self.value = self.limit_edit("wall", value, source)
        if self.limit_searching():
            return "waits"
        if self.value > self.edge:
            reason = "A %g mm wall is too thick for this part." % self.value
            return self.limit_refused_soon(reason, self.ended.append, lambda: self.dragging)
        self.limit_good()
        return "ok"

    def run(self, ticks=1):
        for _ in range(ticks):
            job = self._limit_job
            if job is None or job.done:
                return
            job._tick()


class BackgroundSearch(unittest.TestCase):
    def setUp(self):
        self._start = vl.Background.start
        vl.Background.start = start_by_hand  # no Qt: the tests tick the job by hand

    def tearDown(self):
        vl.Background.start = self._start

    def test_no_build_while_the_handle_is_dragged(self):
        # review finding DRAFT-2-F1: a trial build froze the dragged handle for its length
        p = SoonPanel()
        self.assertEqual(p.edit_soon(2.0), "ok")
        self.assertEqual(p.edit_soon(20.0), "later")
        p.dragging = True
        builds = p.builds
        p.run(5)
        self.assertEqual(p.builds, builds)
        self.assertEqual(p._limit_job.timer.interval, vl.Background.PAUSE_POLL_MS)
        p.dragging = False
        p.run(40)
        self.assertGreater(p.builds, builds)
        self.assertEqual(p.ended, [3.47])
        self.assertEqual(p.value, 3.47)  # held at the limit at the end

    def test_no_build_while_the_person_types(self):
        # the book replay (Fire Piston): a size typed right after a pick waited behind one
        # trial build per key; the search rests for INPUT_REST_S after a key or a press
        import time

        p = SoonPanel()
        self.assertEqual(p.edit_soon(2.0), "ok")
        self.assertEqual(p.edit_soon(20.0), "later")
        job = p._limit_job
        pressed = [time.perf_counter()]
        job.last_input = lambda: pressed[0]
        builds = p.builds
        for _ in range(5):
            pressed[0] = time.perf_counter()  # a key every tick
            p.run(1)
        self.assertEqual(p.builds, builds)
        self.assertEqual(job.timer.interval, vl.Background.PAUSE_POLL_MS)
        pressed[0] = time.perf_counter() - vl.Background.INPUT_REST_S - 0.01  # the hands rest
        p.run(40)
        self.assertGreater(p.builds, builds)
        self.assertEqual(p.ended, [3.47])
        job.last_input = lambda: None  # nothing pressed since the search started: no wait
        self.assertFalse(job._typing())

    def in_pieces(self, wrong=None):
        """A panel whose builds are made in three pieces before the search asks for them, and what was done."""
        p, done = SoonPanel(), []
        build = p.limit_works("wall")

        def pieces(value):
            for i in range(3):
                if wrong is not None:
                    raise wrong
                done.append((value, i))
                yield

        def works(value):
            done.append((value, "asked"))
            return build(value)

        p.limit_pieces = lambda what: pieces
        p.edit_soon(2.0)
        p.limit_works = lambda what: works
        self.assertEqual(p.edit_soon(20.0), "later")
        return p, done

    def test_a_build_in_pieces_is_there_before_it_is_asked_for(self):
        p, done = self.in_pieces()
        p.run(1)  # which value comes first
        p.run(1)
        self.assertEqual(len(done), 1)  # one piece in a turn
        p.run(200)
        self.assertEqual(p.ended, [3.47])
        self.assertEqual(p.value, 3.47)
        values = [value for value, what in done if what == "asked"]
        self.assertGreater(len(values), 3)
        self.assertEqual(done, [(v, what) for v in values for what in (0, 1, 2, "asked")])

    def test_no_piece_while_the_handle_is_dragged_and_none_after_cancel(self):
        p, done = self.in_pieces()
        p.run(2)
        p.dragging = True
        before = list(done)
        p.run(5)
        self.assertEqual(done, before)
        p.dragging = False
        p.limit_cancel()
        p.run(5)
        self.assertEqual(done, before)
        self.assertFalse(vl.working())

    def test_finish_ends_the_build_that_was_begun(self):
        p, done = self.in_pieces()
        p.run(2)
        p.limit_finish()
        self.assertEqual(p.value, 3.47)
        self.assertEqual(len(done), len(set(done)))  # nothing twice

    def test_pieces_that_go_wrong_leave_the_build_to_the_search(self):
        p, done = self.in_pieces(wrong=ValueError("no"))
        p.run(200)
        self.assertEqual(p.ended, [3.47])
        self.assertTrue(all(what == "asked" for _value, what in done))

    def test_finish_does_not_wait_for_the_drag(self):
        p = SoonPanel()
        p.edit_soon(2.0)
        p.edit_soon(20.0)
        p.dragging = True
        p.limit_finish()  # OK pressed
        self.assertEqual(p.value, 3.47)
        self.assertFalse(vl.working())

    def test_back_below_what_failed_cuts_the_search_off(self):
        # review finding DRAFT-1-F2: the preview of a value that fits waited for the search
        p = SoonPanel()
        p.edit_soon(2.0)
        p.edit_soon(20.0)
        p.run(3)  # a few trials: 20 fails, something nearer is known to fail
        job = p._limit_job
        fails, works = job.progress["fails"], job.progress["works"]
        self.assertLess(fails, 20.0)
        self.assertEqual(p.edit_soon(fails + 1.0), "waits")  # still past what failed: goes on
        self.assertIs(p._limit_job, job)
        self.assertEqual(p.edit_soon(2.5), "ok")  # fits: no search, no wait
        self.assertTrue(job.done)
        self.assertIsNone(p._limit_job)
        self.assertEqual(p.ended, [])  # a search cut off says nothing
        self.assertEqual(p.value, 2.5)
        self.assertFalse(vl.working())
        # what it learnt is kept: refused again, the next search starts from there
        good, known, bad = p._limit_bracket("wall", p.limit_key("wall"), 20.0, 2.5, True)
        self.assertEqual((good, known, bad), (max(2.5, works), True, fails))

    def test_the_next_search_starts_where_the_cut_off_one_was(self):
        p = SoonPanel()
        p.edit_soon(1.0)
        p.edit_soon(50.0)
        p.run(4)
        fails = p._limit_job.progress["fails"]
        p.edit_soon(1.0)  # back: cut off
        before = p.builds
        self.assertEqual(p.edit_soon(50.0), "later")
        p.run(60)
        self.assertEqual(p.value, 3.47)
        again = p.builds - before
        q = SoonPanel()  # the same without the cut-off search
        q.edit_soon(1.0)
        q.edit_soon(50.0)
        q.run(60)
        self.assertLess(again, q.builds - 1)
        self.assertLess(fails, 50.0)

    def test_the_other_side_of_zero_cuts_off_too(self):
        p = SoonPanel()
        p.edit_soon(2.0)
        p.edit_soon(20.0)
        p.limit_edit("wall", -2.0, "dragged")
        self.assertIsNone(p._limit_job)


class PanelTimer(FakeTimer):
    """The dialog's preview timer (taskui.Panel._timer), fired by hand."""


class GenericPanel(FakePanel):
    """A dialog wired the generic way (Shell, Pipe, primitives, Thicken, Press Pull, 2026-10-23):
    limit_refuse() where it called limit_refused(), limit_waits() first in its preview,
    limit_accept() / limit_accepted() around OK; the preview timer and the rest test of
    taskui.Panel are faked."""

    PAUSE_MS = 200

    def __init__(self, edge=3.4789):
        super().__init__(edge)
        self._timer = PanelTimer()
        self._closed = False
        self.error = None
        self.shown = []  # what show_status saw: (error, note)
        self.previews = 0
        self.scheduled = []
        self.moved = -1e9

    def last_moved(self):
        return self.moved

    def _rest_needed(self):
        return 0.2

    def schedule(self, settle=False):
        self.scheduled.append(settle)
        self._timer.start()

    def show_status(self):
        self.shown.append((self.error, self.limits.note))

    def preview(self):
        """The dialog's preview (what the timer runs)."""
        if self.limit_waits():
            return "waits"
        self.previews += 1
        if self.value > self.edge:
            held = self.limit_refuse("A %g mm wall is too thick for this part." % self.value)
            if held == "again":
                return self.preview()
            if held == "later":
                return "later"
            self.error = "refused"
            return "error"
        self.error = None
        self.limit_good()
        return "ok"

    def run(self, ticks=1):
        for _ in range(ticks):
            job = self._limit_job
            if job is None or job.done:
                return
            job._tick()

    def accept(self):
        self.limit_accept()
        try:
            return self.preview()
        finally:
            self.limit_accepted()


class GenericBackground(unittest.TestCase):
    def setUp(self):
        self._start = vl.Background.start
        vl.Background.start = start_by_hand

    def tearDown(self):
        vl.Background.start = self._start
        vl._WORKING.clear()

    def test_held_value_is_the_at_once_search_s(self):
        # the same limits as the search run at once (limit_refused), on many edges
        import random

        rnd = random.Random(7)
        for _ in range(300):
            edge = rnd.uniform(0.05, 40.0)
            value = edge * rnd.uniform(1.01, 30.0)
            start = rnd.uniform(0.01, edge * 0.99)
            old = FakePanel(edge)
            old.edit(start, "dragged")
            old.edit(value, "dragged")
            new = GenericPanel(edge)
            new.value = new.limit_edit("wall", start, "dragged")
            self.assertEqual(new.preview(), "ok")
            new.value = new.limit_edit("wall", value, "dragged")
            self.assertEqual(new.preview(), "later")
            self.assertEqual(new.limits.note, vl.SEARCHING_VALUE)
            self.assertEqual(new.preview(), "waits")  # never a second search beside it
            new.run(200)
            self.assertFalse(new.limit_searching())
            self.assertTrue(new._timer.running)  # the end asks for a preview
            self.assertTrue(vl.working())  # ... counted until it ran
            self.assertEqual(new.preview(), "ok")
            self.assertFalse(vl.working())
            self.assertAlmostEqual(new.value, old.value, places=12)
            self.assertLessEqual(new.value, edge)  # never a value that does not work

    def test_ok_during_the_search_waits_for_it(self):
        p = GenericPanel()
        p.value = p.limit_edit("wall", 1.0, "dragged")
        p.preview()
        p.value = p.limit_edit("wall", 30.0, "dragged")
        self.assertEqual(p.preview(), "later")
        p.run(1)
        self.assertEqual(p.accept(), "ok")
        self.assertEqual(p.value, 3.47)
        self.assertFalse(p.limit_searching())
        self.assertFalse(p._timer.running)  # OK ran the preview itself
        self.assertFalse(p._limit_accepting)

    def test_ok_on_a_new_refused_value_searches_at_once(self):
        p = GenericPanel()
        p.value = p.limit_edit("wall", 1.0, "typed")
        p.preview()
        p.value = p.limit_edit("wall", 9.0, "typed")
        self.assertEqual(p.accept(), "ok")  # one press: held and previewed
        self.assertEqual(p.value, 3.47)
        self.assertIsNone(p._limit_job)

    def test_the_handle_dragged_meanwhile_builds_nothing(self):
        import time

        if True:
            p = GenericPanel()
            p._limit_button_held = lambda: True
            p.value = p.limit_edit("wall", 1.0, "dragged")
            p.preview()
            p.value = p.limit_edit("wall", 30.0, "dragged")
            p.preview()
            builds = p.builds
            p.moved = time.perf_counter()
            p.run(5)
            self.assertEqual(p.builds, builds)
            p.moved = -1e9  # the mouse rests
            p.run(200)
            self.assertFalse(p.limit_searching())

    def test_back_below_cancels_and_previews_normally(self):
        p = GenericPanel()
        p.value = p.limit_edit("wall", 1.0, "dragged")
        p.preview()
        p.value = p.limit_edit("wall", 30.0, "dragged")
        p.preview()
        p.value = p.limit_edit("wall", 2.0, "dragged")
        self.assertFalse(p.limit_searching())
        self.assertEqual(p.preview(), "ok")
        self.assertEqual(p.value, 2.0)

    def test_hint_never_searches_beside_a_running_search(self):
        p = GenericPanel()
        p.value = p.limit_edit("wall", 1.0, "dragged")
        p.preview()
        p.value = p.limit_edit("wall", 30.0, "dragged")
        p.preview()
        builds = p.builds
        self.assertEqual(p.limit_hint("too thick"), "too thick")
        self.assertEqual(p.builds, builds)

    def test_closing_cancels(self):
        p = GenericPanel()
        p.value = p.limit_edit("wall", 1.0, "dragged")
        p.preview()
        p.value = p.limit_edit("wall", 30.0, "dragged")
        p.preview()
        p._closed = True
        p.limit_cancel()
        vl.busy(p, False)
        self.assertFalse(vl.working())
        self.assertEqual(p.value, 30.0)  # nothing set after close


class SlowComputer(unittest.TestCase):
    """A slow computer finds the same limit and says the same sentence as a fast one (wave
    7: under load the same fillet answered "19.98 mm" where it answers "19.99 mm"). The
    search ends when its gap is under the step; seconds are a far guard only."""

    def search(self, seconds_per_build):
        now = [0.0]

        def works(value):
            now[0] += seconds_per_build
            return value <= 19.9951

        return vl.search(works, 0.01, 30.0, 0.01, clock=lambda: now[0])

    def test_the_same_number_whatever_a_build_takes(self):
        fast = self.search(0.001)
        self.assertEqual(fast, (19.99, True))
        for seconds in (0.05, 0.5, 1.5):  # (1.5 s a build: far past the old 1.5 s budget)
            self.assertEqual(self.search(seconds), fast)

    def test_a_dozen_builds_not_seconds_end_it(self):
        calls = []

        def works(value):
            calls.append(value)
            return value <= 19.9951

        self.assertEqual(vl.search(works, 0.01, 30.0, 0.01), (19.99, True))
        self.assertLessEqual(len(calls), 16)

    def test_the_limiter_says_the_same_sentence(self):
        def sentence(seconds_per_build):
            now = [0.0]
            limiter = vl.Limiter()
            limiter.search_clock = lambda: now[0]

            def works(value):
                now[0] += seconds_per_build
                return value <= 19.9951

            key = vl.make_key("fillet", "edges")
            limit = limiter.find(key, works, 30.0, 0.01)
            limiter.limited(key, 30.0, limit, True)
            return limit, limiter.note

        fast = sentence(0.001)
        self.assertEqual(fast, (19.99, "30 mm does not fit: limited to 19.99 mm"))
        self.assertEqual(sentence(1.5), fast)

    def test_the_guard_says_about(self):
        # a part on which one build takes a minute: the guard stops the search after
        # MIN_TRIALS builds, and the note does not present its value as the exact limit
        now = [0.0]
        limiter = vl.Limiter()
        limiter.search_clock = lambda: now[0]

        def works(value):
            now[0] += 60.0
            return value <= 19.9951

        key = vl.make_key("fillet", "edges")
        limit = limiter.find(key, works, 30.0, 0.01)
        self.assertIsNotNone(limit)
        self.assertLessEqual(limit, 19.9951)
        limiter.limited(key, 30.0, limit, True)
        self.assertIn("limited to about ", limiter.note)
        self.assertEqual(
            vl.note_reached(3.47, "hi", rough=True), "Largest found that fits here: about 3.47 mm"
        )


class StepDown(unittest.TestCase):
    """Luca's screenshot (2026-12-15): the dialog showed 4.03 mm as the largest radius that
    fits, OK refused it. The search builds a model of the step; when the step itself refuses
    the limit found, the value is held a step below it, built again, and so on (a few times),
    instead of refusing a value the dialog showed as fitting."""

    def test_values_below_a_limit(self):
        self.assertEqual(
            vl.step_down_values(4.03, 0.01, 0.1),
            [4.02, 4.01, 4.0, 3.99, 3.98, 3.93, 3.83, 3.53],
        )

    def test_never_at_or_past_the_safe_side(self):
        self.assertEqual(vl.step_down_values(0.14, 0.01, 0.1), [0.13, 0.12, 0.11])
        self.assertEqual(vl.step_down_values(0.1, 0.01, 0.1), [])

    def test_a_push_into_the_part(self):
        # a limit below (Press Pull's -9.99 mm): toward zero
        self.assertEqual(vl.step_down_values(-9.99, 0.01, -0.01)[:3], [-9.98, -9.97, -9.96])

    def test_an_untidy_limit_starts_at_its_tidy_value(self):
        self.assertEqual(vl.step_down_values(4.0345, 0.01, 0.1)[:3], [4.03, 4.02, 4.01])

    def test_angle_steps(self):
        self.assertEqual(vl.step_down_values(71.5, 0.1, 1.0)[:2], [71.4, 71.3])

    def test_lower_holds_below_and_runs_out(self):
        limiter = vl.Limiter()
        key = vl.make_key("fillet", "Edge7")
        self.assertEqual(limiter.find(key, Counter(4.0389), 4.39, 0.1), 4.03)
        self.assertEqual(limiter.lower(key, 4.03, 0.1), 4.02)
        # a value past it is held at the new limit, without a build
        self.assertEqual(limiter.clamp(key, 4.39), 4.02)
        self.assertEqual(limiter.cache.on_limit(key, 4.02), (4.02, "hi"))
        # refused there too: the next one, from the limit the search found
        self.assertEqual(limiter.lower(key, 4.02, 0.1), 4.01)
        self.assertEqual(limiter.lower(key, 4.01, 0.1), 4.0)
        tried = [4.0]
        while True:
            lower = limiter.lower(key, tried[-1], 0.1)
            if lower is None:
                break
            tried.append(lower)
        self.assertEqual(tried, [4.0, 3.99, 3.98, 3.93, 3.83, 3.53])
        self.assertEqual(limiter.searches, 1)  # no search again for any of it

    def test_a_new_limit_found_starts_over(self):
        limiter = vl.Limiter()
        key = vl.make_key("fillet", "Edge7")
        limiter.find(key, Counter(4.0389), 4.39, 0.1)
        self.assertEqual(limiter.lower(key, 4.03, 0.1), 4.02)
        # (another limit refused: its own steps, not the next of the old one's)
        self.assertEqual(limiter.lower(key, 6.5, 0.1), 6.49)


class StepPanel(FakePanel):
    """A dialog whose own build fits up to `real` while its model (limit_works) fits up to
    `edge`: the search finds the model's limit, the build refuses it (Luca's 4.03 mm)."""

    LIMIT_STEPS_DOWN = True

    def __init__(self, edge=4.0389, real=4.0099):
        super().__init__(edge)
        self.real = real
        self.real_builds = 0

    def build(self):
        """The dialog's preview as Press Pull's runs it (_recompute_exact): build, and while
        the value held at the limit is refused by the build, the value a step below."""
        held = None
        for _ in range(len(vl.STEP_DOWN) + 2):
            self.real_builds += 1
            if self.value <= self.real:
                self.limit_good()
                return "ok"
            reason = "A %g mm wall is too thick for this part." % self.value
            self._limit_accepting = True  # OK: the search runs at once
            try:
                held = self.limit_refuse(reason)
            finally:
                self._limit_accepting = False
            if held != "again":
                break
        return "refused"


class StepDownFlow(unittest.TestCase):
    def test_typed_past_the_limit_then_ok(self):
        p = StepPanel()
        p.value = p.limit_edit("wall", 1.0, "typed")
        self.assertEqual(p.build(), "ok")
        p.value = p.limit_edit("wall", 4.39, "typed")
        self.assertEqual(p.build(), "ok")
        self.assertEqual(p.value, 4.0)  # the model said 4.03; the build makes 4.00
        self.assertEqual(p.limits.note, "4.39 mm does not fit: limited to 4.00 mm")
        self.assertEqual(p.limits.searches, 1)

    def test_dragged_says_largest(self):
        p = StepPanel()
        p.value = p.limit_edit("wall", 1.0, "dragged")
        p.build()
        p.value = p.limit_edit("wall", 9.0, "dragged")
        self.assertEqual(p.build(), "ok")
        self.assertEqual(p.limits.note, "Largest that fits here: 4.00 mm")
        # dragged on: held at what builds, no build at all
        builds = p.real_builds
        self.assertEqual(p.limit_edit("wall", 12.0, "dragged"), 4.0)
        self.assertEqual(p.real_builds, builds)

    def test_a_build_far_from_the_model_is_still_refused(self):
        p = StepPanel(real=2.0)
        p.value = p.limit_edit("wall", 1.0, "typed")
        p.build()
        p.value = p.limit_edit("wall", 4.39, "typed")
        self.assertEqual(p.build(), "refused")  # no endless stepping: the error stays

    def test_off_by_default(self):
        p = StepPanel()
        p.LIMIT_STEPS_DOWN = False
        p.value = p.limit_edit("wall", 1.0, "typed")
        p.build()
        p.value = p.limit_edit("wall", 4.39, "typed")
        self.assertEqual(p.build(), "refused")

    def test_a_formula_is_not_stepped(self):
        p = StepPanel()
        p.value = p.limit_edit("wall", 1.0, "typed")
        p.build()
        p.value = p.limit_edit("wall", 4.39, "typed")
        p.build()
        p.limit_edit("wall", 4.0, "formula")
        self.assertFalse(p.limit_step_down("A 4 mm wall is too thick for this part."))


class NoClash(unittest.TestCase):
    def test_limit_init_names_are_no_dialog_methods(self):
        """An attribute limit_init() sets must not hide a method of a dialog that mixes
        LimitedValues in (an attribute _limit_typed made Draft's own method of that name a
        dict: "'dict' object is not callable", every angle typed refused)."""
        import ast
        import glob

        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        source = open(os.path.join(here, "fission180", "value_limits.py"), encoding="utf-8").read()
        names = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef) and node.name == "limit_init":
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Attribute) and isinstance(sub.ctx, ast.Store):
                        names.add(sub.attr)
        self.assertIn("limit_shower", names)
        classes = []
        for path in glob.glob(os.path.join(here, "fission180", "**", "*.py"), recursive=True):
            tree = ast.parse(open(path, encoding="utf-8").read())
            classes += [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]

        def base_names(cls):
            return {getattr(b, "attr", getattr(b, "id", "")) for b in cls.bases}

        limited, grew = {"LimitedValues"}, True
        while grew:  # the dialogs that mix it in, and their subclasses
            known = len(limited)
            limited |= {c.name for c in classes if base_names(c) & limited}
            grew = len(limited) > known
        clashes = [
            "%s.%s" % (cls.name, item.name)
            for cls in classes
            if cls.name != "LimitedValues" and base_names(cls) & limited
            for item in cls.body
            if isinstance(item, ast.FunctionDef) and item.name in names
        ]
        self.assertGreater(len(limited), 5)
        self.assertEqual(clashes, [])

    def test_dialog_attributes_hide_no_mixin_method(self):
        """An attribute a dialog that mixes LimitedValues in (or one of its bases) sets must
        not hide a method of LimitedValues (2026-12-16: Pipe's own `_limit_next`, the value
        its next _collect() holds, hid the mixin's new method of that name: "'NoneType'
        object is not callable", every refused wall in Pipe left red)."""
        import ast
        import glob

        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        source = open(os.path.join(here, "fission180", "value_limits.py"), encoding="utf-8").read()
        methods = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ClassDef) and node.name == "LimitedValues":
                methods = {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("limit_refused_soon", methods)
        classes = []
        for path in glob.glob(os.path.join(here, "fission180", "**", "*.py"), recursive=True):
            tree = ast.parse(open(path, encoding="utf-8").read())
            classes += [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        by_name = {}
        for cls in classes:
            by_name.setdefault(cls.name, []).append(cls)

        def base_names(cls):
            return {getattr(b, "attr", getattr(b, "id", "")) for b in cls.bases}

        limited, grew = {"LimitedValues"}, True
        while grew:  # the dialogs that mix it in, and their subclasses
            known = len(limited)
            limited |= {c.name for c in classes if base_names(c) & limited}
            grew = len(limited) > known
        family, todo = set(), list(limited)
        while todo:  # ... and every class they are made of (Panel, PickPanel...)
            name = todo.pop()
            if name in family:
                continue
            family.add(name)
            for cls in by_name.get(name, []):
                todo.extend(base_names(cls))
        family.discard("LimitedValues")
        clashes = sorted(
            {
                "%s.%s" % (cls.name, node.attr)
                for cls in classes
                if cls.name in family
                for node in ast.walk(cls)
                if isinstance(node, ast.Attribute)
                and isinstance(node.ctx, ast.Store)
                and isinstance(node.value, ast.Name)
                and node.value.id == "self"
                and node.attr in methods
            }
        )
        self.assertIn("PipePanel", family)
        self.assertIn("Panel", family)
        self.assertEqual(clashes, [])


class ShowNow(unittest.TestCase):
    def test_ok_while_typing_shows_the_value_used(self):
        field = FakeField(4.39)
        field._typed = "4.39"  # still being typed when OK is pressed
        shower = vl.ShowWhenLeft()
        vl.show_held(shower, "radius", field, 4.39, 4.03)
        self.assertEqual(field.value(), 4.39)
        shower.show_now()
        self.assertEqual(field.value(), 4.03)
        self.assertEqual(shower.pending, {})

    def test_something_else_typed_meanwhile_stays(self):
        field = FakeField(4.39)
        shower = vl.ShowWhenLeft()
        shower.hold("radius", field, 4.39, 4.03)
        field._value = 2.0
        shower.show_now()
        self.assertEqual(field.value(), 2.0)

    def test_limit_accepted_shows_it(self):
        p = FakePanel()
        field = FakeField(5.0)
        p.limit_shower.hold("wall", field, 5.0, 3.47)
        p.limit_accept()
        p.limit_accepted()
        self.assertEqual(field.value(), 3.47)


class SlowPanel(SoonPanel):
    """A part of which one build takes long: its search asks a program beside this one (tries_outside, faked here)."""

    limit_slow = True

    def limit_outside(self, what):
        return lambda value: ("module", "fits", ["the part"], [value])


class FakeQuestion:
    def __init__(self, beside, value):
        self.beside, self.value, self.dropped = beside, value, False

    def answer(self):
        from fission180 import tries_outside

        if self.beside.works:
            return None
        if self.beside.gone:
            return tries_outside.NOT_THERE
        return tries_outside.Answer(self.value <= self.beside.edge, "", 1.0)

    def drop(self):
        self.dropped = True


class Beside:
    """The other program: `works` True while it works on the value it was asked for last."""

    def __init__(self, edge):
        self.edge, self.works, self.gone, self.asked = edge, False, False, []

    def ask(self, _module, _function, _shapes, arguments):
        self.asked.append(FakeQuestion(self, arguments[0]))
        return self.asked[-1]


class TriesBeside(unittest.TestCase):
    def setUp(self):
        from unittest import mock

        from fission180 import tries_outside

        self._start = vl.Background.start
        vl.Background.start = start_by_hand
        self.beside = Beside(3.4789)
        patch = mock.patch.object(tries_outside, "ask", self.beside.ask)
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        vl.Background.start = self._start
        vl._WORKING.clear()

    def search(self, kind=SlowPanel):
        p = kind()
        self.assertEqual(p.edit_soon(2.0), "ok")
        self.assertEqual(p.edit_soon(20.0), "later")
        return p

    def test_nothing_is_built_here_and_the_limit_is_the_same(self):
        here, p = self.search(SoonPanel), self.search()
        here.run(80)
        builds = p.builds
        p.run(80)
        self.assertEqual((p.ended, p.value), (here.ended, here.value))
        self.assertEqual(p.ended, [3.47])
        self.assertEqual(p.builds, builds)
        self.assertGreater(len(self.beside.asked), 3)
        self.assertEqual(len({q.value for q in self.beside.asked}), len(self.beside.asked))  # none twice

    def test_the_window_lives_while_it_works(self):
        p = self.search()
        self.beside.works = True
        p.run(50)
        self.assertEqual((p.builds, len(self.beside.asked), p.ended), (0, 1, []))
        self.assertTrue(vl.working())
        self.beside.works = False
        p.dragging = True  # (no build stops the handle now: nothing waits for it)
        p.run(80)
        self.assertEqual(p.ended, [3.47])

    def test_closing_the_dialog_stops_it(self):
        p = self.search()
        self.beside.works = True
        p.run(3)
        p.limit_cancel()
        self.assertTrue(self.beside.asked[-1].dropped)
        self.assertFalse(vl.working())

    def test_ok_does_not_wait_for_it(self):
        p = self.search()
        self.beside.works = True
        p.run(3)
        p.limit_finish()
        self.assertTrue(self.beside.asked[-1].dropped)
        self.assertEqual((p.value, len(self.beside.asked)), (3.47, 1))
        self.assertGreater(p.builds, 0)

    def test_without_the_program_it_is_tried_here(self):
        p = self.search()
        self.beside.gone = True
        p.run(80)
        self.assertEqual((p.ended, len(self.beside.asked)), ([3.47], 1))
        self.assertGreater(p.builds, 3)

    def test_a_quick_part_is_tried_here(self):
        class Quick(SlowPanel):
            limit_slow = False

        p = self.search(Quick)
        p.run(80)
        self.assertEqual((p.ended, self.beside.asked), ([3.47], []))

    def test_its_work_counts_for_the_time_guard(self):
        p = self.search()
        p.limits.budget = 2.5  # (each answer took a second)
        p.run(80)
        self.assertLessEqual(len(self.beside.asked), vl.MIN_TRIALS + 1)
        self.assertLess(p.ended[0], 3.47)

    def test_the_hint_of_a_formula_comes_when_it_is_known(self):
        p = SlowPanel()
        p.edit_soon(2.0)
        p.value = p.limit_edit("wall", 20.0, "formula")
        said, builds = [], p.builds
        p.limit_hint_soon("20 mm is too thick.", said.append)
        self.assertEqual(said, [])
        for _ in range(80):
            if p._limit_hint_job is not None:
                p._limit_hint_job._tick()
        self.assertEqual(said, ["20 mm is too thick.\n" + vl.hint(3.47, "hi", "mm")])
        self.assertEqual((p.builds, p.value), (builds, 20.0))  # (a formula is never held)
        p.limits.cache = type(p.limits.cache)()
        p.limit_hint_soon("20 mm is too thick.", said.append)
        p.limit_waits()  # the next preview
        self.assertIsNone(p._limit_hint_job)
        self.assertEqual(len(said), 1)


if __name__ == "__main__":
    unittest.main()
