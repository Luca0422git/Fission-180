# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design's arithmetic (fission180/generative_core.py): settings, the list of outcomes, how well a body can be
made against shapes whose answer is known, the recommendation, and a mesh packed for the file."""

import copy
import inspect
import json
import math
import re
import unittest

try:
    import numpy as np

    from fission180 import generative_core as core, shape_study_core
except ImportError:  # (NumPy comes with FreeCAD's Python)
    np = None

try:
    import scipy  # noqa: F401
except ImportError:
    scipy = None


def box(x0, y0, z0, x1, y1, z1):
    """(points, triangles) of a box, its triangles seen from outside counter-clockwise."""
    p = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    t = [(q[0], q[1], q[2]) for q in quads] + [(q[0], q[2], q[3]) for q in quads]
    return p, np.array(t)


def prism(outline, depth):
    """An outline [(x, z)], counter-clockwise, drawn out along y."""
    n = len(outline)
    p = np.array([[x, y, z] for y in (0.0, depth) for x, z in outline], float)
    t = []
    for i in range(n):
        j = (i + 1) % n
        t += [(i, j, n + j), (i, n + j, n + i)]
    for a, b, c in _ears(outline):
        t += [(a, c, b), (n + a, n + b, n + c)]
    t = np.array(t)
    ends = np.concatenate([t[: 2 * n], t[2 * n :][:, ::-1]])
    best = max((t, t[:, ::-1], ends, ends[:, ::-1]), key=lambda s: _closed(p, s))
    return p, best


def _closed(p, t):
    """The volume of a surface whose edges all run once each way, else -1."""
    edges = {(int(a), int(b)) for tri in t for a, b in zip(tri, np.roll(tri, -1))}
    return core.volume(p, t) if len(edges) == 3 * len(t) and all((b, a) in edges for a, b in edges) else -1.0


def _ears(outline):
    left, out = list(range(len(outline))), []
    q = np.array(outline, float)

    def turn(a, b, c):
        return (q[b][0] - q[a][0]) * (q[c][1] - q[a][1]) - (q[b][1] - q[a][1]) * (q[c][0] - q[a][0])

    while len(left) > 3:
        for k in range(len(left)):
            a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
            rest = [d for d in left if d not in (a, b, c)]
            if turn(a, b, c) > 0 and not any(
                turn(a, b, d) >= 0 and turn(b, c, d) >= 0 and turn(c, a, d) >= 0 for d in rest
            ):
                out.append((a, b, c))
                left.pop(k)
                break
        else:
            raise AssertionError("no ear")
    return out + [tuple(left)]


def refine(p, t, size):
    """The same shape in triangles no longer than `size` (the measures judge each triangle at its middle)."""
    p, t = np.asarray(p, float), np.asarray(t)
    while True:
        q = p[t]
        longest = np.sqrt(((q - np.roll(q, -1, axis=1)) ** 2).sum(axis=2))
        big = longest.max(axis=1) > size
        if not big.any():
            return q.reshape(-1, 3), np.arange(3 * len(t)).reshape(-1, 3)
        cut, side = q[big], longest[big].argmax(axis=1)
        rows = np.arange(len(cut))
        a, b, c = cut[rows, side], cut[rows, (side + 1) % 3], cut[rows, (side + 2) % 3]
        m = 0.5 * (a + b)
        new = np.concatenate([q[~big], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
        p, t = new.reshape(-1, 3), np.arange(3 * len(new)).reshape(-1, 3)


@unittest.skipIf(np is None, "NumPy needed")
class Settings(unittest.TestCase):
    def test_defaults_are_ready(self):
        self.assertEqual(core.missing(core.settings()), [])

    def test_changes_go_on_top_of_what_was_saved(self):
        first = core.settings(None, {"ways": {"print": {"on": True, "up": ["+x", "z"]}}})
        self.assertEqual(first["ways"]["print"]["up"], ["+x", "+z"])
        second = core.settings(first, {"light": {"safety": 3}})
        self.assertEqual((second["light"]["safety"], second["ways"]["print"]["up"]), (3.0, ["+x", "+z"]))

    def test_what_cannot_be_is_said_in_words(self):
        for bad in (
            {"light": {"safety": 0}},
            {"light": {"safety": float("nan")}},
            {"light": {"movement": -1}},
            {"stiff": {"mass": 0}},
            {"ways": {"print": {"up": ["up"]}}},
            {"ways": {"mill": {"tool": -5}}},
            {"margin": -2},
            {"thinnest": 0},
            {"detail": "enormous"},
            {"clearance": "much"},
        ):
            with self.assertRaises(core.GenerativeError, msg=str(bad)):
                core.settings(None, bad)

    def test_nothing_chosen_is_missing(self):
        none = core.settings(None, {"light": {"on": False}, "ways": {"free": {"on": False}}})
        self.assertEqual(len(core.missing(none)), 2)

    def test_the_plan(self):
        ways = {"print": {"on": True, "up": ["+z", "+x"]}, "mill": {"on": True}, "cut": {"on": True}}
        chosen = core.settings(None, {"stiff": {"on": True, "mass": 0.4}, "ways": ways})
        rows = core.plan(chosen, [{"key": "a", "name": "A"}, {"key": "b", "name": "B"}])
        self.assertEqual(len(rows), 2 * 5 * 2)  # two objectives, five ways (free, 2 prints, mill, cut), two materials
        self.assertEqual(len({r["key"] for r in rows}), len(rows))
        again = core.plan(core.settings(chosen), [{"key": "a", "name": "A"}])
        self.assertEqual(again[0]["key"], rows[0]["key"])


@unittest.skipIf(np is None, "NumPy needed")
class Measures(unittest.TestCase):
    def test_overhang_of_a_table(self):
        # a slab 100 x 60 x 10 on a middle leg 20 x 60 x 40: its underside right and left of the leg hangs
        p, t = prism([(40, 0), (60, 0), (60, 40), (100, 40), (100, 50), (0, 50), (0, 40), (40, 40)], 60)
        self.assertAlmostEqual(core.volume(p, t), 20 * 60 * 40 + 100 * 60 * 10, places=6)
        self.assertAlmostEqual(core.overhang(p, t, "+z", 45)[1], 80 * 60, places=6)
        self.assertAlmostEqual(core.overhang(p, t, "-z", 45)[1], 0.0, places=9)  # upside down: nothing hangs
        self.assertAlmostEqual(core.overhang(p, t, "+x", 45)[1], 40 * 60, places=6)  # on its side: the leg does

    def test_overhang_angle(self):
        # a wedge whose underside rises at 40 degrees from the plate
        h = 50 * math.tan(math.radians(40))
        p, t = prism([(0, 0), (10, 0), (60, h), (0, h)], 20)
        slope = 20 * 50 / math.cos(math.radians(40))
        self.assertAlmostEqual(core.overhang(p, t, "+z", 45)[1], slope, places=6)
        self.assertEqual(core.overhang(p, t, "+z", 40)[1], 0.0)  # drawn at exactly the angle: it stands
        self.assertEqual(core.overhang(p, t, "+z", 30)[1], 0.0)
        self.assertEqual(core.overhang(p, t, "+z", 0)[1], 0.0)

    @unittest.skipIf(scipy is None, "SciPy needed")
    def test_a_block_and_a_step_can_be_milled(self):
        p, t = box(0, 0, 0, 80, 60, 30)
        self.assertEqual(core.mill_misses(p, t, ["+z"], 10)[0], 0.0)
        p, t = refine(*prism([(0, 0), (80, 0), (80, 10), (30, 10), (30, 40), (0, 40)], 60), 5)
        self.assertLess(core.mill_misses(p, t, ["+z"], 10)[0], 0.01)

    @unittest.skipIf(scipy is None, "SciPy needed")
    def test_what_the_kept_bodies_have_is_counted_apart(self):
        p, t = refine(*prism([(30, 0), (50, 0), (50, 30), (80, 30), (80, 40), (0, 40), (0, 30), (30, 30)], 60), 4)
        making = {"way": "mill", "ways": ["+z"], "tool": 8}
        alone = core.makeability(p, t, making)
        self.assertEqual((alone["level"], alone["kept"]), (2, 0.0))
        self.assertIn("cannot be reached by a 8 mm cutter", alone["words"])
        half = core.makeability(p, t, making, [box(30, 0, -5, 50, 60, 30)])  # (the web is kept: its two sides are the person's)
        self.assertAlmostEqual(half["share"], alone["share"] / 2, delta=0.02)
        self.assertAlmostEqual(half["kept"] + half["share"], alone["share"], places=6)
        self.assertIn("The bodies you keep have places it cannot reach:", half["words"])

    @unittest.skipIf(scipy is None, "SciPy needed")
    def test_an_undercut_cannot(self):
        # a T: from above the two undersides (each 30 x 60) and the web's two sides (each 30 x 60) are out of reach
        p, t = refine(*prism([(30, 0), (50, 0), (50, 30), (80, 30), (80, 40), (0, 40), (0, 30), (30, 30)], 60), 4)
        self.assertAlmostEqual(core.mill_misses(p, t, ["+z"], 8)[1] / (4 * 30 * 60), 1.0, delta=0.05)
        self.assertLess(core.mill_misses(p, t, ["+z", "-z"], 8)[0], 0.01)  # from below too: everything is reached

    @unittest.skipIf(scipy is None, "SciPy needed")
    def test_a_slot_narrower_than_the_cutter(self):
        # a slot 6 wide and 20 deep in a block 60 x 40 x 30
        p, t = refine(*prism([(0, 0), (60, 0), (60, 30), (33, 30), (33, 10), (27, 10), (27, 30), (0, 30)], 40), 2)
        inside = 40 * (6 + 2 * 20)
        self.assertLess(core.mill_misses(p, t, ["+z"], 5)[0], 0.01)
        self.assertAlmostEqual(core.mill_misses(p, t, ["+z"], 10)[1] / inside, 1.0, delta=0.08)
        # a cutter that reaches only 10 mm deep leaves the lower half and the floor
        self.assertAlmostEqual(core.mill_misses(p, t, ["+z"], 5, depth=10)[1] / (40 * (6 + 20)), 1.0, delta=0.12)

    def test_cut_through(self):
        p, t = prism([(0, 0), (60, 0), (60, 30), (30, 50), (0, 30)], 12)
        self.assertEqual(core.cut_misses(p, t, "y")[1], 0.0)
        self.assertGreater(core.cut_misses(p, t, "z")[1], 0.0)


def outcome(title, mass, state="meets", way="free", level=0, goal=None, **more):
    row = {
        "title": title, "mass": mass, "state": state, "making": {"way": way}, "material": "Steel", "safety": 2.1,
        "movement": 0.1, "goal": goal or {"goal": "light", "safety": 2.0, "movement": None}, "stale": False,
        "make": {"level": level, "words": "Words."},
    }  # fmt: skip
    row.update(more)
    return row


@unittest.skipIf(np is None, "NumPy needed")
class Recommendation(unittest.TestCase):
    def test_the_lightest_that_holds(self):
        rows = [outcome("A", 0.5), outcome("B", 0.3), outcome("C", 0.1, state="below")]
        best, why = core.reasons(rows)
        self.assertEqual(best["title"], "B")
        self.assertIn("40 % less", why)
        self.assertIn("2.1", why)

    def test_what_cannot_be_made_is_not_recommended(self):
        best, why = core.reasons([outcome("A", 0.5), outcome("B", 0.3, "unmade", way="mill", level=2)])
        self.assertEqual(best["title"], "A")
        self.assertIn("B is lighter but harder to make", why)
        self.assertIsNone(core.reasons([outcome("B", 0.3, level=2)])[0])
        best, why = core.reasons([outcome("A", 0.5), outcome("B", 0.3, met=False)])
        self.assertEqual(best["title"], "A")  # (the search did not keep what was asked of B)
        best, why = core.reasons([outcome("B", 0.3, "unmade", met=False, why="Its ribs are thinner than asked.")])
        self.assertIsNone(best)
        self.assertIn("B: Its ribs are thinner than asked.", why)
        best, why = core.reasons([outcome("B", 0.3, "unmade", way="cut", level=2, why="8 % does not follow the cut.")])
        self.assertIsNone(best)
        self.assertIn("another way of making", why)

    def test_the_state_says_what_is_wrong(self):
        self.assertEqual(core.state_text(outcome("A", 0.5)), "Meets the limits")
        self.assertEqual(core.state_text(outcome("A", 0.5, "unmade", way="cut", level=2)), "Strong enough, but cannot be cut like this")
        self.assertEqual(core.state_text(outcome("A", 0.5, "unmade", way="mill", level=2)), "Strong enough, but cannot be milled like this")
        self.assertEqual(core.state_text(outcome("A", 0.5, "unmade", way="mill")), "Strong enough, but not as asked")
        self.assertEqual(core.filtered([outcome("A", 0.5, "unmade")], meets=True), [])

    def test_never_one_that_failed_or_is_out_of_date(self):
        for state in ("below", "unchecked", "failed", "cancelled"):
            self.assertIsNone(core.reasons([outcome("A", 0.5, state=state)])[0], state)
        best, why = core.reasons([outcome("A", 0.5, stale=True)])
        self.assertIsNone(best)
        self.assertIn("Generate again", why)
        self.assertIsNone(core.reasons([])[0])

    def test_filter(self):
        rows = [outcome("A", 1), outcome("B", 1, way="print"), outcome("C", 1, state="below", material="PLA")]
        self.assertEqual([r["title"] for r in core.filtered(rows, ways=["print"])], ["B"])
        self.assertEqual([r["title"] for r in core.filtered(rows, materials=["PLA"])], ["C"])
        self.assertEqual([r["title"] for r in core.filtered(rows, meets=True)], ["A", "B"])


@unittest.skipIf(np is None, "NumPy needed")
class Tries(unittest.TestCase):
    goal = {"goal": "light", "safety": 2.0, "movement": None}

    def tries(self, *rows, moved=0.1):
        return [{"shape": s, "mass": m, "found": f, "moved": moved, "good": f >= 2.0} for s, m, f in rows]

    def test_near_the_limit_the_same_shape_gets_thicker(self):
        new = core.next_try(self.goal, self.tries((1, 37.4, 1.93)), 18.9)
        self.assertEqual(new["shape"], 1)
        self.assertAlmostEqual(new["mass"], 37.4 * (core.CLOSE * 2.0 / 1.93) ** (1 / core.STEEP))
        self.assertTrue(38.5 < new["mass"] < 40.0)

    def test_far_from_it_another_shape_is_searched(self):
        new = core.next_try(self.goal, self.tries((1, 33.4, 0.6)), 18.9)
        self.assertIsNone(new["shape"])
        self.assertAlmostEqual(new["mass"], 33.4 * (core.CLOSE * 2.0 / 0.6) ** (1 / core.STEEP))
        new = core.next_try(self.goal, self.tries((1, 40.0, 9.0)), 30.0)
        self.assertIsNone(new["shape"])
        self.assertAlmostEqual(new["mass"], 34.0)  # (never near what the kept bodies weigh alone)

    def test_never_heavier_than_the_space(self):
        for rows in (self.tries((1, 1.0, 0.1)), self.tries((1, 1.0, 1.2)), self.tries((1, 1.0, 0.5), (1, 1.04, 0.52))):
            new = core.next_try(self.goal, rows, 0.4, 1.05)
            self.assertLessEqual(new["mass"], 1.05)
        self.assertIsNone(core.next_try(self.goal, self.tries((1, 1.05, 0.5)), 0.4, 1.05))

    def test_a_narrow_pass_needs_a_second_look(self):
        """A bracket (2026-12-23): 2.00 of 2 wanted, and 1.80 on a finer mesh."""
        def again(goal, *answers):
            return shape_study_core.once_more([dict({"movement": 0.1}, safety=a) for a in answers], *core.asked_of(goal))

        self.assertTrue(again(self.goal, 2.0015))
        self.assertFalse(again(self.goal, 1.9))  # (it fails anyway)
        self.assertTrue(again(self.goal, 2.0 * core.OVER))  # (where the first try aims: one mesh cannot say how far it is off)
        self.assertFalse(again(self.goal, 2.0 * core.OVER, 2.0 * core.OVER))
        self.assertFalse(again(self.goal, 4.1))
        self.assertTrue(again(self.goal, 2.45, 2.2))  # (another step like that, and it fails)
        self.assertFalse(again(self.goal, 2.45, 2.4))
        self.assertTrue(again({"goal": "stiff"}, 1.1))
        self.assertFalse(again({"goal": "stiff"}, 1.83, 1.8))
        self.assertFalse(core.good({"goal": "stiff"}, {"safety": None}))  # (no factor, no pass)
        self.assertFalse(core.good(self.goal, {"safety": 1.99}))

    def test_the_first_stride_is_short(self):
        """A milled part (2026-12-23): 1.13 at 33.67 g, 1.46 at 35.89 g, 1.73 at 38.27 g, all of one shape."""
        goal = dict(self.goal, safety=1.5)
        rows = self.tries((1, 33.67, 1.13))
        new = core.next_try(goal, rows, 18.9)
        self.assertEqual(new["shape"], 1)
        self.assertTrue(37.0 < new["mass"] <= 18.9 + 14.77 * 1.3, new)
        new = core.next_try(goal, rows + self.tries((1, 38.27, 1.6)), 18.9)
        self.assertEqual(new["shape"], 1)
        self.assertGreater(new["mass"], 18.9 + 14.77 * 1.3)
        new = core.next_try(dict(goal, safety=2.4), rows, 18.9)
        self.assertIsNone(new["shape"])  # (2.4 is too far for this shape)

    def test_a_part_that_holds_is_not_the_end(self):
        """The two bosses (2026-12-23): 2.79 of 2 at 49.93 g and nothing else tried; another run had held at 40 g."""
        rows = self.tries((1, 49.93, 2.79))
        new = core.next_try(self.goal, rows, 18.9)
        self.assertIsNone(new["shape"])  # (another search with less)
        self.assertAlmostEqual(new["mass"], core.LOWER * 49.93)
        rows += self.tries((2, 42.4, 2.2))  # (holds too)
        self.assertAlmostEqual(core.next_try(self.goal, rows, 18.9)["mass"], core.LOWER * 42.4)
        rows[-1].update(found=1.0, good=False)  # (does not, and would weigh more than the first one)
        self.assertIsNotNone(core.next_try(self.goal, rows, 18.9))
        self.assertLess(core.next_try(self.goal, rows, 18.9)["mass"], 0.98 * 49.93)

    def test_down_to_near_what_was_asked(self):
        """A milled part (2026-12-24): 2.63 at 72.41 g, 2.62 at 61.61, 2.54 at 52.4, where 2 was asked, and that was the end."""
        rows = self.tries((1, 72.41, 2.63), (2, 61.61, 2.62), (3, 52.4, 2.54))
        while (new := core.next_try(self.goal, rows, 18.9)) is not None:
            self.assertEqual(new["shape"], 3)
            rows += self.tries((3, new["mass"], 2.54 * (new["mass"] / 52.4) ** 2.5))
        best = min((r for r in rows if r["good"]), key=lambda r: r["mass"])
        self.assertTrue(4 <= len(rows) <= core.TRIES and 2.0 <= best["found"] < core.ENOUGH * 2, rows)
        self.assertEqual(core.no_lighter(self.goal, rows, best), "")

    def test_a_strength_that_does_not_answer_and_a_weight_that_cannot_be_made(self):
        """A sheet part (2026-12-24): 2.35 at 49.69, 48.84 and 46.84 g of its second shape, 43.82 g could not be made; it ended there."""
        rows = self.tries((1, 40.14, 1.53), (1, 45.33, 1.72), (2, 49.69, 2.35))
        first = core.next_try(self.goal, rows, 18.9)
        rows += self.tries((2, 48.84, 2.35))
        new = core.next_try(self.goal, rows, 18.9)
        self.assertEqual((first["shape"], new["shape"]), (2, 2))
        self.assertAlmostEqual(new["mass"], 48.84 * 0.9)  # (not 2 % less, as the safety factor alone would say)
        rows[-1].update(stuck=[new["mass"]], floor=True)  # (the same body came out)
        end = core.next_try(self.goal, rows, 18.9)
        self.assertTrue(end["shape"] is None and end["mass"] < 0.9 * 48.84, end)
        said = core.no_lighter(self.goal, rows, rows[-1], say=lambda kg: "%.1f g" % kg)
        self.assertIn("this shape gets no lighter at this Detail and another shape with 45.3 g did not hold", said)
        self.assertTrue(core.flat(rows[2:]) and not core.flat(rows[:2]) and not core.flat(self.tries((1, 50.0, 2.6), (1, 45.0, 2.2))))
        rows = self.tries((2, 49.69, 2.12), (2, 46.0, 2.12), (3, 40.0, 1.0))  # (below where it should come, and it holds all the same)
        self.assertLess(core.next_try(self.goal, rows, 18.9)["mass"], 0.95 * 46.0)

    def test_weight_that_can_still_go(self):
        """The real parts of round four (24 December 2026). The one of any shape stopped at 54.57 g, a fifth above the printed one."""
        free = self.tries((1, 75.75, 2.40), (2, 64.19, 2.37), (3, 54.57, 2.28))
        self.assertLess(core.to_win(self.goal, free), 0.7)
        new = core.next_try(self.goal, free, 18.9)
        self.assertEqual(new["shape"], 3)
        self.assertAlmostEqual(new["mass"], 0.95 * 54.57)
        # it goes on while that holds, and at most as far as the line says
        free.append(self.tries((3, 51.84, 2.26))[0])
        self.assertAlmostEqual(core.next_try(self.goal, free, 18.9)["mass"], 0.9 * 51.84)
        steeper = self.tries((1, 75.0, 2.6), (2, 64.0, 2.4), (3, 55.0, 2.18), (3, 52.0, 2.10))
        win = core.to_win(self.goal, steeper)
        self.assertTrue(0.9 < win < 0.95, win)
        self.assertAlmostEqual(core.next_try(self.goal, steeper, 18.9)["mass"], win * 52.0)
        # steep: nothing worth another study
        self.assertIsNone(core.next_try(self.goal, self.tries((1, 60.0, 2.9), (2, 52.0, 2.5), (3, 46.0, 2.05)), 18.9))
        # heavier and no stronger, two of one weight, one alone, one that is at its limit
        self.assertEqual(core.to_win(self.goal, self.tries((1, 60.0, 2.2), (2, 50.0, 2.3))), 0.0)
        for rows in (((1, 60.0, 2.4), (2, 59.0, 2.1)), ((1, 60.0, 2.4),), ((1, 60.0, 2.4), (2, 50.0, 2.0))):
            self.assertEqual(core.to_win(self.goal, self.tries(*rows)), 1.0)

    def test_a_shape_at_its_lightest(self):
        """The one of any shape again (24 December 2026): 47.15 g was the lightest body of its third shape, whatever was asked for."""
        rows = self.tries((1, 75.75, 2.40), (2, 64.19, 2.37), (3, 54.57, 2.28), (3, 47.15, 2.34))
        rows[-1].update(floor=True, stuck=[40.08])
        new = core.next_try(self.goal, rows, 18.9)
        self.assertIsNone(new["shape"])  # (not 43.47 g of it, then 45.28, then 46.21)
        self.assertTrue(36.0 < new["mass"] < 44.0, new)
        said = core.no_lighter(self.goal, rows, rows[-1], least=18.9, say=lambda kg: "%.1f g" % kg)
        self.assertIn("this shape gets no lighter at this Detail and no other shape was searched with less", said)
        # it did not hold: thicker ribs, and what was tried is said
        rows += self.tries((4, 40.1, 1.7))
        after = core.next_try(self.goal, rows, 18.9)
        self.assertTrue(after["shape"] == 4 and 40.1 < after["mass"] < 47.15, after)
        self.assertIn("another shape with 40.1 g did not hold", core.no_lighter(self.goal, rows, rows[3], least=18.9, say=lambda kg: "%.1f g" % kg))
        came = dict(self.tries((4, 48.0, 2.5))[0], searched=40.1)
        self.assertIn("another shape searched with less came out heavier", core.no_lighter(self.goal, rows[:4] + [came], rows[3], least=18.9))
        # near enough: it stays
        self.assertIsNone(core.next_try(self.goal, [dict(t) for t in self.tries((1, 60.0, 2.9), (2, 52.0, 2.5), (3, 46.0, 2.1))] , 18.9))

    def test_a_lighter_one_that_was_refused_is_said(self):
        """Any shape, 24 December 2026: one that held was left out for its thin ribs; 39.14 g fell from 2.13 to 1.68."""
        rows = self.tries((1, 52.86, 2.92), (2, 48.73, 2.52), (3, 43.05, 2.54), (4, 39.14, 1.68))
        rows[2].update(met=False, missed="12 cubes cannot be made the way asked for")
        rows[3].update(good=False, unsure=True)
        said = core.no_lighter(self.goal, rows, rows[1], least=18.9, say=lambda kg: "%.1f g" % kg)
        self.assertIn("one with 43.0 g held but is not what was asked (12 cubes cannot be made the way asked for)", said)
        self.assertIn("another shape with 39.1 g did not hold", said)
        rows[3].update(found=2.05)
        self.assertIn("39.1 g is too close to the limit to rely on", core.no_lighter(self.goal, rows, rows[1], least=18.9, say=lambda kg: "%.1f g" % kg))
        # (free4: 45.2 g stopped only by the bound of a crease nobody can judge, 1.74, and 2.48 without it)
        found = {"safety": 1.74, "surely": 2.48, "open": "a corner", "movement": 0.2}
        rows = self.tries((1, 52.86, 2.92), (2, 48.73, 2.52), (3, 45.2, 1.74))
        rows[2].update(good=core.good(self.goal, found), doubt=shape_study_core.only_by_a_bound(found, *core.asked_of(self.goal)), unsure=True)
        said = core.no_lighter(self.goal, rows, rows[1], least=18.9, say=lambda kg: "%.1f g" % kg)
        self.assertIn("another shape with 45.2 g is too close to the limit to rely on", said)
        self.assertNotIn("did not hold", said)
        # (free5: 46.4 g was left for its thin rib, 40.5 g for a corner and not named at all)
        rows = self.tries((1, 52.86, 2.92), (2, 48.73, 2.52), (3, 46.37, 2.56), (4, 39.14, 1.996), (4, 40.52, 2.31))
        for row, found in ((rows[2], {"safety": 2.56, "coarse": "2.46"}), (rows[4], {"safety": 2.31, "sharp": {"safety": 2.31, "at": (13, 13, -3)}})):
            row.update(good=core.good(self.goal, found), unsure=True, reason=core.unsure(found, self.goal))
        said = core.no_lighter(self.goal, rows, rows[1], least=18.9, say=lambda kg: "%.1f g" % kg)
        self.assertIn("another shape with 46.4 g has a rib too thin for the finest mesh to judge (2.46 mm)", said)
        self.assertIn("another shape with 40.5 g is stressed most at a sharp inside corner", said)
        self.assertNotIn("too close", said)

    def test_a_hole_nothing_gets_into(self):
        """A plate over the one end of a hole is no fault while the other is open; over both it is; what a kept body shuts is the person's."""
        def plate(z):
            return [(-20.0, -20.0, z), (20.0, -20.0, z), (20.0, 20.0, z), (-20.0, 20.0, z)], [(0, 1, 2), (0, 2, 3)]

        def both(*plates):
            p = [q for one in plates for q in one[0]]
            return p, [tuple(4 * i + k for k in tri) for i, one in enumerate(plates) for tri in one[1]]

        ends = [((0.0, 0.0, 0.0), (0.0, 0.0, -1.0)), ((0.0, 0.0, 10.0), (0.0, 0.0, 1.0))]
        bores = [("Bolt 1", 4.0, ends)]
        self.assertEqual(core.shut_holes(*plate(30.0), [], bores), [])
        self.assertEqual(core.shut_holes(*both(plate(30.0), plate(-20.0)), [], bores), ["Bolt 1"])
        self.assertEqual(core.shut_holes(*both(plate(30.0), plate(-20.0)), [plate(-20.0)], bores), ["Bolt 1"])  # (the other end was free)
        self.assertEqual(core.shut_holes(*both(plate(30.0), plate(-20.0)), [plate(-20.0), plate(30.0)], bores), [])
        aside = [(x + 23.0, y, z) for x, y, z in plate(30.0)[0]], plate(30.0)[1]  # (over a part of it: from 3 mm on)
        self.assertEqual(core.shut_holes(*aside, [], [("Bolt 1", 4.0, ends[1:])]), ["Bolt 1"])
        self.assertEqual(core.shut_holes(*aside, [], [("Bolt 1", 2.5, ends[1:])]), [])

    def test_a_print_much_heavier_than_any_shape(self):
        def row(way, mass, **more):
            return dict({"making": {"way": way}, "state": core.MEETS, "mass": mass, "material_key": "ti", "goal": {"goal": core.LIGHT, "safety": 1.5}, "notes": ["old"]}, **more)

        def said(*rows):
            core.say_heavy_prints(list(rows))
            return [len(r["notes"]) - 1 for r in rows]

        first = row(core.PRINT, 0.79)
        self.assertEqual(said(row(core.FREE, 0.47), first), [0, 1])
        self.assertTrue(first["notes"][0].startswith("It weighs 790 g, and the unrestricted part 470 g."), first["notes"])
        self.assertEqual(said(row(core.FREE, 0.47), row(core.PRINT, 0.58)), [0, 0])
        self.assertEqual(said(row(core.FREE, 0.47), row(core.MILL, 0.79)), [0, 0])
        for other in (dict(material_key="al"), dict(goal={"goal": core.LIGHT, "safety": 2.0}), dict(stale=True), dict(state=core.BELOW), dict(state=core.UNCHECKED)):
            self.assertEqual(said(row(core.FREE, 0.47, **other), row(core.PRINT, 0.79)), [0, 0], other)
        self.assertEqual(said(row(core.PRINT, 0.79)), [0])

    AMBER = {  # what verdict() calls unknown: the answers of the meshes, why the last check gave none, the thinnest rib without two elements
        "ONCE": ([{"safety": 2.1}], "no answer", ""),
        "STILL_ROUGH": ([{"safety": s, "rough": True, "long": True, "cases": [{"safety": s, "rough": True, "long": True}]} for s in (2.8, 2.7, 2.65)], None, ""),
        "UNSEEN": ([{"safety": 2.6, "cases": [{"safety": 2.6, "least": 3.7}]}] * 4, None, ""),
        "COARSE": ([{"safety": 4.1}], None, "1.2"),
        "RISING": ([{"safety": s} for s in (2.3, 2.2, 2.05)], None, ""),
        "SHARP": ([{"safety": 2.6, "sharp": {"safety": 2.6, "at": (0.0, 0.0, 0.0)}}], None, ""),
        "OWN": ([{"safety": 3.4, "own": {"safety": 2.6, "at": (0.0, 0.0, 0.0)}}], None, ""),
        "CUT": ([{"safety": 3.4, "cut": {"safety": 2.6, "at": (0.0, 0.0, 0.0)}}], None, ""),
        "MET": ([{"safety": 3.4, "round": {"safety": 2.6, "at": (0.0, 0.0, 0.0)}}], None, ""),
        "UNJUDGED": ([{"safety": 3.4, "unjudged": {"safety": 1.9, "at": (0.0, 0.0, 0.0)}}], None, ""),
        "DOUBT": ([{"safety": 1.74, "surely": 2.48, "open": "a corner"}], None, ""),
    }

    def test_what_is_not_settled_stays_so(self):
        """Every reason of the shared check for amber, kept in the file and judged again: as it was made, with a limit on the movement,
        with 1.95 instead of 2; the solid and the form. (2.6 of 2 at a sharp corner became a pass, 2026-12-24.)"""
        said = set(re.findall(r"return UNKNOWN, fill\(([A-Z]+),", inspect.getsource(shape_study_core.verdict)))
        self.assertEqual(said | {"STILL_ROUGH"}, set(self.AMBER), "a new reason of verdict(): add it to AMBER")
        chosen = copy.deepcopy(core.DEFAULTS)
        chosen["light"].update(on=True, safety=2.0, movement=0.0)
        goal, making = core.objectives(chosen)[0], core.makings(chosen)[0]
        for kind, (answers, failed, coarse) in self.AMBER.items():
            answers = [dict({"movement": 0.1, "notes": ["words"]}, **a) for a in answers]
            found = shape_study_core.together(answers, *core.asked_of(goal), failed)
            found["coarse"] = coarse
            words = max(re.split(r"\{\w+\}", getattr(shape_study_core, kind)), key=len)  # (the longest piece between its numbers)
            state, why = shape_study_core.verdict(found, *core.asked_of(goal))
            self.assertEqual(state, shape_study_core.UNKNOWN, kind)
            self.assertIn(words, why)
            short = {"STILL_ROUGH": "ONCE"}.get(kind, kind)
            self.assertTrue(core.unsure(found, goal).startswith(core.UNSURE_WORDS[short][len("{part} "):].partition("{")[0]), (kind, core.unsure(found, goal)))
            answers = json.loads(json.dumps([shape_study_core.kept(a) for a in answers]))
            body = {"safety": found["safety"], "movement": 0.1, "mass": 0.05, "answers": answers, "broke": found.get("once") or "", "coarse": coarse}
            row = dict(body, goal=goal, making=making, state=core.UNCHECKED, why=why, notes=[], make={"level": 0, "words": ""}, form=dict(body, make=None))
            for light in ({}, {"movement": 5.0}, {"safety": 1.95}):
                with self.subTest(kind=kind, light=light):
                    today = copy.deepcopy(chosen)
                    today["light"].update(light)
                    now = core.judged(row, today)
                    self.assertEqual(now["state"], core.UNCHECKED, now["why"])
                    self.assertIn(words, now["why"])
                    self.assertEqual(core.form_state(now)[0], core.UNCHECKED, core.form_state(now))
        self.assertEqual(shape_study_core.kept({"safety": 2, "a_new_kind": {"at": (1, 2)}, "notes": ["x"]}), {"safety": 2, "a_new_kind": {"at": [1, 2]}})

    def test_a_raised_limit_needs_a_new_check(self):
        """The checks look closer only at what could come under 1.5 times what they were made for: 3 times on three meshes that agree is no
        pass by 2.5 where 2 was asked; 3.8 is. The solid and the form. One mesh alone is no pass under twice what is asked today."""
        chosen = copy.deepcopy(core.DEFAULTS)
        chosen["light"].update(on=True, safety=2.0, movement=0.0)
        goal, making = core.objectives(chosen)[0], core.makings(chosen)[0]
        for safety, today, state in ((3.0, 2.0, core.MEETS), (3.0, 1.5, core.MEETS), (3.0, 2.5, core.UNCHECKED), (3.8, 2.5, core.MEETS), (3.0, 3.5, core.BELOW)):
            for meshes in (1, 2, 3):
                if meshes == 1 and today == 2.0:  # (no body is kept as a pass like that any more, and the same limits are not judged again)
                    continue
                with self.subTest(safety=safety, today=today, meshes=meshes):
                    body = {"safety": safety, "movement": 0.1, "mass": 0.05, "answers": [{"safety": safety, "movement": 0.1}] * meshes}
                    row = dict(body, goal=goal, making=making, state=core.MEETS, why="", notes=[], make={"level": 0, "words": ""}, form=dict(body, make=None))
                    chosen["light"]["safety"] = today
                    now = core.judged(row, chosen)
                    due = core.UNCHECKED if state == core.MEETS and meshes == 1 and safety < shape_study_core.ONE_PASS * today else state
                    self.assertEqual((now["state"], core.form_state(now)[0]), (due, due), now["why"])
                    self.assertEqual("Generate again" in now["why"], due == core.UNCHECKED, now["why"])

    def test_none_left_to_show(self):
        """"There is no outcome yet" was said of six that were hidden."""
        one, two = dict(making={"way": "free"}, material="Steel", state=core.BELOW), dict(making={"way": "mill"}, material="Steel", state=core.UNMADE)
        self.assertIn("no outcome yet", core.all_hidden([], []))
        self.assertEqual(core.filtered([one, two], None, None, True), [])
        self.assertEqual(core.all_hidden([one, two], [one, two]), "None of these 2 outcomes meets what is asked today, so all 2 are hidden.")
        self.assertIn("The only outcome of these does not meet", core.all_hidden([one, two], [two]))
        self.assertIn("None of the 2 outcomes is of this way of making", core.all_hidden([one, two], []))
        self.assertIn("another way of making", core.all_hidden([one], []))

    def test_which_of_the_two_to_take(self):
        """The solid when both hold, the form when only that does, neither when none does; the lightest is the lightest of those."""
        def row(title, state, mass, form=None, form_mass=None, **more):
            made = form and {"safety": form, "movement": 0.1, "mass": form_mass or mass, "answers": [{"safety": form, "movement": 0.1}] * 3, "make": None}
            return dict({"title": title, "name": title, "state": state, "why": "", "stale": False, "goal": self.goal, "make": {"level": 0, "words": "Yes."}, "making": {"way": "free"},
                         "material": "Steel", "mass": mass, "safety": 2.4, "movement": 0.1, "form": made}, **more)

        def take(one):
            return (core.taken(one) or {}).get("take")

        self.assertEqual(take(row("A", core.MEETS, 0.05, 2.6)), core.SOLID)
        self.assertEqual(take(row("A", core.MEETS, 0.05, 1.9)), core.SOLID)
        self.assertEqual(take(row("A", core.UNCHECKED, 0.05, 2.6)), core.FORM)
        for other in (row("A", core.UNCHECKED, 0.05, 1.9), row("A", core.UNCHECKED, 0.05), row("A", core.UNCHECKED, 0.05, 2.6, stale=True), row("A", core.UNCHECKED, 0.05, 2.6, met=False)):
            self.assertIsNone(take(other))
        heavy, light = row("Heavy", core.MEETS, 0.048, 2.5), row("Light", core.UNCHECKED, 0.0434, 2.59, 0.0433)
        best, why = core.reasons([heavy, light])
        self.assertIs(best, light)
        self.assertIn("The editable form of Light: the lightest of these at 43.3 g", why)
        self.assertIn("safety factor of 2.59", why)
        self.assertEqual(light["state"], core.UNCHECKED)  # (the solid borrows nothing)
        self.assertIn("Take the solid body; its editable form holds too", core.reasons([heavy])[1])
        self.assertIn("Take the solid body: its editable form is below the limits.", core.reasons([row("B", core.MEETS, 0.05, 1.9)])[1])
        self.assertNotIn("Take", core.reasons([row("B", core.MEETS, 0.05)])[1])
        stiff = dict(self.goal, goal=core.STIFF, mass=0.05)
        # a solid that its check left open and a form that is far too weak: nobody is sent to the solid, and it is never the lightest
        open_ = row("Open", core.UNCHECKED, 0.0428, 0.958, 0.0423)
        self.assertNotIn("take the solid", core.form_text(open_))
        self.assertIn("The solid body is not proven either", core.form_text(open_))
        self.assertIn("a higher safety factor", core.form_text(open_))
        self.assertIn("a larger target mass", core.form_text(dict(open_, goal=stiff)))
        self.assertIn("does not hold either", core.form_text(dict(open_, state=core.BELOW)))
        self.assertIn("take the solid body, or", core.form_text(row("B", core.MEETS, 0.05, 1.9)))
        self.assertEqual(core.neither(row("A", core.UNCHECKED, 0.05, 2.6)), "")
        best, why = core.reasons([open_, heavy, row("Heavier", core.MEETS, 0.052)])
        self.assertIs(best, heavy)
        self.assertIn("Heavy: the lightest of these at 48 g", why)
        self.assertNotIn("Open", why)
        self.assertEqual(core.filtered([open_, heavy], None, None, True), [heavy])
        best, why = core.reasons([open_])
        self.assertIsNone(best)
        self.assertIn("could not settle whether these outcomes hold", why)
        self.assertEqual(take(row("A", core.UNCHECKED, 0.05, 2.6, 0.0504, goal=stiff)), core.FORM)
        self.assertIsNone(take(row("A", core.UNCHECKED, 0.05, 2.6, 0.053, goal=stiff)), "heavier than the target mass")

    def test_what_is_wrong_with_the_form(self):
        row = {"title": "Outcome 1", "state": core.UNMADE, "stale": False, "goal": self.goal, "make": {"level": 2, "words": "No."}, "making": {"way": "mill"},
               "form": {"safety": 0.9, "movement": 0.1, "mass": 0.05, "answers": [{"safety": 0.9, "movement": 0.1}], "make": {"level": 0, "words": "x"}}}
        self.assertTrue(core.heading(row).endswith("Its editable form: below the limits"), core.heading(row))
        well = dict(row, state=core.MEETS, make={"level": 0, "words": "Yes."}, form=dict(row["form"], safety=2.6, answers=[{"safety": 2.6, "movement": 0.1}] * 2))
        self.assertEqual(core.form_state(well), (core.MEETS, ""))
        near = dict(well, form=dict(well["form"], near="It comes within 0.3 mm of Tool, and 2 mm were to stay free."))
        self.assertEqual(core.form_state(near), (core.UNMADE, near["form"]["near"]))
        self.assertIn("within 0.3 mm of Tool", core.form_text(near))

    def test_the_freest_way_came_out_heavier(self):
        def row(number, way, mass, **more):
            return dict({"title": "Outcome %d" % number, "name": "O%d" % number, "number": number, "making": way, "material": "Aluminium",
                         "goal": self.goal, "state": core.MEETS, "stale": False, "mass": mass, "safety": 2.2, "movement": 0.2,
                         "make": {"level": 0, "share": 0.0, "words": "Fine."}}, **more)

        free, printed = row(1, {"way": "free"}, 0.05457), row(2, {"way": "print", "up": "+z", "angle": 45.0}, 0.04422)
        best, why = core.reasons([free, printed])
        self.assertEqual(best["title"], "Outcome 2")
        self.assertIn("Outcome 1 had no printer or cutter to suit and still came out 23 % heavier than Outcome 2 (54.6 g and 44.2 g)", why)
        for other in (dict(printed, mass=0.0540), dict(printed, material="Steel"), dict(printed, goal=dict(self.goal, safety=1.5)), dict(printed, state=core.BELOW)):
            self.assertNotIn("no printer or cutter", core.reasons([free, other])[1])

    def test_a_kept_body_that_decides_is_no_reason_to_stop(self):
        """A milled part (2026-12-24): three searches, all decided at the hole of Left, and near enough to the limit by the number."""
        rows = [dict(t, decides="Left") for t in self.tries((1, 72.41, 2.40), (2, 61.61, 2.35), (3, 52.40, 2.28))]
        self.assertEqual(core.decided(rows), "Left")
        self.assertEqual(core.decided(rows[:2] + [dict(rows[2], decides="Right")]), "")  # (it is only said; the weight goes down in any case)
        new = core.next_try(self.goal, rows, 18.9)
        self.assertEqual(new["shape"], 3)
        self.assertAlmostEqual(new["mass"], 0.95 * 52.40)
        # the same body again: another shape. No sound body: the middle towards the lightest that holds
        self.assertIsNone(core.next_try(self.goal, rows[:2] + [dict(rows[2], stuck=[new["mass"]], floor=True)], 18.9)["shape"])
        middle = (new["mass"] * 52.40) ** 0.5
        self.assertAlmostEqual(core.next_try(self.goal, rows, 18.9, refused=[{"mass": new["mass"], "shape": 3}])["mass"], middle)
        # it goes on in longer steps while it holds ...
        rows.append(dict(self.tries((3, 49.78, 2.27))[0], decides="Left"))
        self.assertAlmostEqual(core.next_try(self.goal, rows, 18.9)["mass"], 0.9 * 49.78)
        # ... one that does not hold ends that, and the lightest that holds stays the best
        rows.append(dict(self.tries((3, 44.80, 1.20))[0], decides=""))
        self.assertEqual(core.decided(rows), "")
        after = core.next_try(self.goal, rows, 18.9)
        self.assertTrue(after is None or 44.80 < after["mass"] < 49.78, after)
        near = [dict(t, moved=0.095) for t in rows[:4]]  # (another limit would end it anyway)
        self.assertIsNone(core.next_try(dict(self.goal, movement=0.1), near, 18.9))

    def test_the_thinnest_wall_asked_for_is_kept(self):
        rows = self.tries((1, 52.0, 2.5), (2, 44.2, 1.0), (3, 45.0, 1.0))
        self.assertEqual(core.next_try(self.goal, rows, 18.9)["shape"], 1)
        new = core.next_try(self.goal, rows, 18.9, thinner=False)
        self.assertFalse(new and new["shape"] == 1 and new["mass"] < 52.0, new)
        self.assertIn("thinnest wall you asked for", core.no_lighter(self.goal, rows, rows[0], thinner=False))
        rows = [dict(self.tries((1, 60.0, 2.9))[0], searched=52.0), dict(self.tries((2, 44.2, 1.0))[0]), dict(self.tries((3, 45.0, 1.0))[0])]
        self.assertEqual(core.next_try(self.goal, rows, 18.9, thinner=False)["shape"], 1)  # (made thicker before: back to what was searched)

    def test_an_unsure_pass_gets_heavier(self):
        """Above the limit, but worse with every finer mesh: no pass, so the next one is not lighter."""
        rows = self.tries((1, 40.0, 2.3))
        rows[0].update(good=False, unsure=True)
        new = core.next_try(self.goal, rows, 18.9)
        self.assertEqual(new["shape"], 1)
        self.assertGreater(new["mass"], 40.5)
        self.assertIn("too close to the limit", core.no_lighter(self.goal, rows + self.tries((2, 50.0, 2.6)), self.tries((2, 50.0, 2.6))[0]))

    def test_no_try_is_left_unused(self):
        """A sheet part (2026-12-24): 1.44 at 43.2 g, 1.63 at 49.81, 1.71 at 54.26; none could be made heavier, and it ended after five."""
        rows = self.tries((1, 43.2, 1.44), (2, 49.81, 1.63), (3, 54.26, 1.71))
        rows[0]["stuck"], rows[2]["stuck"] = [49.81], [57.28]
        refused = [{"shape": 1, "mass": 40.0, "searched": 40.0}, {"shape": 2, "mass": 55.09, "searched": 49.81}]
        new = core.next_try(self.goal, rows, 18.9, 80.0, refused)
        self.assertIsNone(new["shape"])
        self.assertTrue(55.0 < new["mass"] < 62.0, new)
        self.assertIn("3 bodies were checked, 2 more did not come out sound", core.no_stronger(self.goal, rows, refused, 80.0))
        self.assertIn("All 6 tries are used up", core.no_stronger(self.goal, rows, refused * 3, 80.0))
        self.assertIn("All 6 tries are used up", core.no_stronger(self.goal, rows, [dict(r, made="a body no study took") for r in refused * 2], 80.0))
        self.assertIn("no room", core.no_stronger(self.goal, rows, refused, 56.0))
        self.assertIsNone(core.next_try(self.goal, rows, 18.9, 55.0, refused))
        self.assertEqual(core.no_stronger({"goal": "stiff", "safety": 2.0, "mass": 0.05}, rows), "")

    def test_a_heavier_and_weaker_one_does_not_drive_it_up(self):
        for rows in (self.tries((1, 43.2, 2.1), (2, 49.8, 1.95)), self.tries((2, 49.8, 1.95), (1, 43.2, 2.1))):
            self.assertLess(core.next_try(self.goal, rows, 18.9)["mass"], 43.2)
        new = core.next_try(self.goal, self.tries((1, 43.2, 1.95), (2, 49.8, 1.7)), 18.9)
        self.assertEqual(new["shape"], 1)
        self.assertLess(new["mass"], 49.0)

    def test_close_to_the_limit_or_not_checked(self):
        """A solid that two meshes put between 1.95 and 2.34 was called "Not checked" (2026-12-24)."""
        score, bound = core.shape_study_core, "the faces of the new skin are wide there"
        said = lambda found, **more: core.state_text({"state": core.UNCHECKED, "why": score.verdict(dict({"movement": 0.1}, **found), 2.0)[1]})
        self.assertEqual(said({"safety": 1.955, "surely": 2.338, "open": bound}), "Close to the limit: between 1.95 and 2.34")
        self.assertEqual(said({"safety": 1.9999, "surely": 2.4, "open": bound}), "Close to the limit: between 1.99 and 2.4")
        self.assertEqual(said({"safety": 2.1, "rising": "8"}), "Close to the limit")
        self.assertEqual(said({"safety": 3.4, "sharp": {"safety": 2.6, "at": (0, 0, 0)}}), "Close to the limit")
        for found in ({"safety": 2.1, "once": score.TOO_MANY}, {"safety": 2.1, "once": ""}, {"safety": 2.1, "coarse": "0.8"}, {"safety": 5.0, "unseen": True},
                      {"safety": 2.1, "unjudged": {"safety": 1.0, "at": (0, 0, 0)}}, {"safety": None}):
            self.assertEqual(said(found), "Not checked", found)
        self.assertEqual(core.state_text({"state": core.UNCHECKED}), "Not checked")
        making, goal = {"way": "free"}, self.goal
        doubt = [{"safety": 1.955, "surely": 2.338, "open": bound, "movement": 0.1}] * 3
        weak = {"safety": 0.958, "movement": 0.1, "mass": 0.0423, "answers": [{"safety": 0.958, "movement": 0.1}], "make": None}
        row = {"title": "Outcome 1", "name": "O", "state": core.UNCHECKED, "why": score.verdict(doubt[0], 2.0)[1], "stale": False, "goal": goal, "making": making, "material": "Steel",
               "make": {"level": 0, "words": "Yes."}, "mass": 0.0428, "safety": 1.955, "movement": 0.1, "form": weak}
        self.assertEqual(core.heading(row), "Outcome 1: Close to the limit: between 1.95 and 2.34. Its editable form: below the limits")
        self.assertIn("The solid body is not proven either, it is close to the limit, between 1.95 and 2.34: take another", core.form_text(row))
        self.assertIn("too close to the limit", core.reasons([row])[1])
        self.assertIsNone(core.taken(row))
        holds = dict(row, state=core.MEETS, why="", safety=2.5, form=dict(weak, **dict(doubt[0], answers=doubt)))  # (the form's words are its own)
        self.assertEqual(core.heading(holds), "Outcome 1: Meets the limits. Its editable form: close to the limit, between 1.95 and 2.34")
        self.assertIn("its editable form is close to the limit, between 1.95 and 2.34.", core.reasons([holds])[1])
        cancelled = dict(holds, form=dict(weak, broke=core.CANCELLED))
        self.assertEqual(core.form_line(cancelled), "editable form: not checked")

    def test_a_number_below_what_was_asked_never_reads_like_it(self):
        goal = {"goal": "light", "safety": 2.0, "movement": None}
        self.assertIn("between 1.99 and", core.below(goal, {"safety": 1.9996, "surely": 2.5, "movement": 0.1}))
        self.assertNotIn("of 2 was found", core.below(goal, {"safety": 1.9996, "movement": 0.1}))

    def test_how_long_it_may_take(self):
        light, typed = {"goal": self.goal}, {"goal": {"goal": "stiff", "mass": 0.1, "safety": 2.0}}
        self.assertIn("up to 6 weights", core.how_long([light], []))
        self.assertIn("up to about 20 minutes in all", core.how_long([light], []))
        self.assertIn("up to about 40 minutes in all", core.how_long([light, light], []))
        self.assertIn("takes one weight", core.how_long([typed], []))
        rows = [{"seconds": 3000.0, "tries": 5, "cube": 1.5}, {"seconds": 60.0, "tries": 6, "cube": 2.4}]
        said = core.how_long([light], rows, 1.5)
        self.assertTrue("10 minutes each on this computer" in said and "about 60 minutes in all" in said, said)
        self.assertIn("a small part took", core.how_long([light], rows, 5.0))  # (another Detail: not measured here)
        self.assertEqual(core.how_long([], []), "")
        self.assertIn("the editable forms, about 10 minutes each for a small part", core.how_long([light], []))
        formed = [dict(rows[0], form={"safety": 2.5}, form_seconds=1200.0)]
        self.assertIn("the editable forms, about 20 minutes each the last time", core.how_long([light], formed, 1.5))

    def test_why_it_got_no_lighter(self):
        rows = self.tries((1, 0.07, 2.9), (1, 0.06, 2.6))
        best = rows[1]
        self.assertIn("no lighter one was found", core.no_lighter(self.goal, rows, best, least=0.02))
        self.assertIn("2.6 for 2", core.no_lighter(self.goal, rows, best, least=0.02))
        self.assertIn("almost all of it is what you keep", core.no_lighter(self.goal, rows, best, least=0.058))
        self.assertIn("this shape gets no lighter at this Detail", core.no_lighter(self.goal, rows[:1] + [dict(best, stuck=[0.055], floor=True)], best, least=0.02))
        self.assertIn("did not come out sound", core.no_lighter(self.goal, rows, best, [{"mass": 0.05}], 0.02))
        self.assertIn("all 6 weights", core.no_lighter(self.goal, rows * 3, best, least=0.02))
        self.assertIn("another shape with 55 g did not hold", core.no_lighter(self.goal, rows + self.tries((2, 0.05, 1.0), (2, 0.055, 1.7)), best, least=0.02))
        self.assertEqual(core.no_lighter(self.goal, rows, dict(best, found=2.25)), "")
        self.assertEqual(core.no_lighter(dict(self.goal, movement=0.11), rows, best), "")  # (the movement is what stops it)
        self.assertEqual(core.no_lighter({"goal": "stiff", "safety": 2.0}, rows, best), "")

    def test_what_stands_in_a_cuts_way(self):
        design, keep = np.ones((4, 3, 6), bool), np.zeros((4, 3, 6), bool)
        design[:, :, 0] = design[:, :, 5] = False  # (above and under the sheet)
        design[1, 1, 2] = False  # (an avoided body in one layer)
        design[0], keep[0, :, 1:5] = False, True
        out = core.through(design, keep, 2)
        self.assertFalse(out[1, 1].any())
        self.assertEqual(int(out.sum()), int(design.sum()) - 3)

    def test_the_stiffest_without_a_mass_gets_heavier_until_it_holds(self):
        """2026-12-24: 30 % of the space gave 0.49 and 0.33, and that was the end of it."""
        goal = {"goal": "stiff", "mass": None, "safety": 2.0}
        rows = self.tries((1, 30.78, 0.489))
        self.assertGreater(core.next_try(goal, rows, 18.9)["mass"], 30.78)
        self.assertIsNone(core.next_try(dict(goal, mass=30.78), rows, 18.9))
        rows = self.tries((1, 30.78, 0.489), (2, 45.0, 2.4))
        self.assertIsNone(core.next_try(goal, rows, 18.9))  # (not lighter again)

    def test_the_mass_that_may_hold(self):
        goal = {"goal": "stiff", "mass": 30.78, "safety": 2.0}
        self.assertGreater(core.mass_for(goal, self.tries((1, 30.78, 0.489)), 18.9), 31.3)
        self.assertIsNone(core.mass_for(goal, self.tries((1, 30.78, 0.489)), 18.9, 31.0))  # (more than there is room for)
        self.assertIsNone(core.mass_for(goal, self.tries((1, 30.78, 3.5)), 18.9))
        self.assertIsNone(core.mass_for(goal, [{"mass": 1.0, "found": None, "shape": 1}]))

    def test_a_shape_that_gets_no_thicker_is_left(self):
        """2026-12-24, milled: 75.93 g of a shape came out as the same 71.49 g again, a window of it closes at once or not at all."""
        rows = self.tries((1, 71.49, 1.82))
        self.assertEqual(core.next_try(self.goal, rows, 18.9)["shape"], 1)
        rows[0]["stuck"] = [75.93]
        again = core.next_try(self.goal, rows, 18.9)
        self.assertIsNone(again["shape"])  # (a search of its own)
        self.assertGreater(again["mass"], 73)
        rows = self.tries((1, 71.49, 4.0), (2, 90.0, 1.0))
        rows[0]["stuck"] = [75.93]
        self.assertEqual(core.next_try(self.goal, rows, 18.9)["shape"], 1)  # (thinner may do)

    def test_a_refused_body_is_a_try_that_failed(self):
        def refused(*rows):
            return [{"shape": s, "mass": m, "searched": w, "density": "there"} for s, m, w in rows]

        new = core.after_refusal(self.goal, [], refused((1, 40.0, 40.0)), 18.9)
        self.assertEqual((new["shape"], round(new["mass"], 3)), (1, 43.2))
        new = core.after_refusal(self.goal, [], refused((1, 40.0, 40.0), (1, 43.2, 40.0)), 18.9)
        self.assertEqual((new["shape"], round(new["mass"], 3)), (None, 46.0))
        self.assertIsNone(core.after_refusal(self.goal, [], refused(*[(i, 40.0 + 5 * i, 40.0 + 5 * i) for i in range(core.TRIES + core.UNSOUND)]), 18.9))
        self.assertEqual(core.used([], refused((1, 40.0, 40.0), (2, 45.0, 45.0))), 0)  # (they cost no study)
        held = self.tries((1, 50.0, 3.0))  # (one that holds: nothing heavier is worth it)
        new = core.after_refusal(self.goal, held, refused((2, 47.0, 47.0)), 18.9)
        self.assertEqual((new["shape"], round(new["mass"], 2)), (None, 40.89))
        self.assertEqual(len(held), 1)
        for step in range(core.TRIES + core.UNSOUND):  # (never the same twice, never for ever)
            row = core.after_refusal(self.goal, held, rows := (rows if step else refused((2, 42.5, 42.5))), 18.9)
            if row is None:
                break
            self.assertTrue(18.9 < row["mass"] < 50.0)
            self.assertFalse(any(abs(row["mass"] / r["mass"] - 1) < 0.004 and r["shape"] == row["shape"] for r in rows))
            rows.append({"shape": row["shape"] or 3 + step, "mass": row["mass"], "searched": row["mass"], "density": "there"})
        self.assertIsNone(row)
        typed = dict(self.goal, goal=core.STIFF, mass=0.05)
        new = core.after_refusal(typed, [], refused((1, 50.0, 50.0), (1, 54.0, 50.0)), 18.9)
        self.assertEqual((new["shape"], round(new["mass"], 3)), (None, 52.0))
        self.assertIsNone(core.next_try(self.goal, self.tries((1, 37.4, 1.93)), 18.9, refused=refused(*[(2, 40.0, 40.0)] * 8)))

    def test_the_same_search_is_not_made_twice(self):
        """2026-12-24: 44.96 g gave no sound solid, 48.51 g of the same shape was too weak, and 44.96 g was searched again."""
        rows = self.tries((1, 52.9, 2.25), (2, 48.51, 1.33))
        self.assertAlmostEqual(core.next_try(self.goal, rows, 18.9)["mass"], 0.85 * 52.9)
        rows[1]["searched"] = 44.96
        again = core.next_try(self.goal, rows, 18.9)
        self.assertTrue(again is None or abs(again["mass"] / 44.96 - 1) > 0.02, again)

    def test_a_heavier_and_weaker_body_is_no_trend(self):
        """The two bosses with 6,000 cubes (2026-12-23): 1.84 at 35.31 g, 1.48 at 39.65 g; the next one was asked for 67.4 g."""
        new = core.next_try(self.goal, self.tries((1, 35.31, 1.84), (1, 39.65, 1.48)), 18.9)
        self.assertTrue(43.5 < new["mass"] < 50.0, new)

    def test_lighter_and_it_holds_all_the_same_takes_longer_steps(self):
        """2026-12-24: 2.81 at 79.2 g, 2.93 at 77.3, 2.91 at 74.3, 2.99 at 71.4: four of the six tries for 10 % of the weight."""
        two = core.next_try(self.goal, self.tries((1, 79.21, 2.81), (2, 90.0, 1.0), (1, 77.33, 2.93)), 18.9)["mass"] / 77.33
        three = core.next_try(self.goal, self.tries((1, 79.21, 2.81), (1, 77.33, 2.93), (1, 70.0, 2.95), (2, 90.0, 1.0)), 18.9)["mass"] / 70.0
        self.assertTrue(three < two < 0.93, (two, three))

    def test_much_too_strong_gets_thinner_when_a_search_failed(self):
        new = core.next_try(self.goal, self.tries((1, 40.0, 3.4), (2, 34.0, 0.9)), 18.9)
        self.assertEqual(new["shape"], 1)
        self.assertAlmostEqual(new["mass"], max(40.0 * (core.CLOSE * 2 / 3.4) ** (1 / core.STEEP), 18.9 + 21.1 * 0.7))

    def test_near_enough_is_the_end(self):
        """All three searches made, and no line promises 2 % less."""
        rows = self.tries((1, 1.0, 2.25), (2, 0.85, 0.9), (3, 0.9, 1.0))
        self.assertIsNone(core.next_try(self.goal, rows, 0.3))

    def test_strong_and_weak_of_one_shape(self):
        rows = self.tries((1, 1.0, 1.5), (1, 1.1, 3.6))
        for order in (rows, rows[::-1]):
            new = core.next_try(self.goal, order)
            self.assertEqual(new["shape"], 1)
            self.assertAlmostEqual(new["mass"], 1.1 ** (np.log(2 * core.CLOSE / 1.5) / np.log(3.6 / 1.5)))

    def test_another_shape_starts_its_own_line(self):
        rows = self.tries((1, 1.0, 1.0), (2, 1.2, 1.9))
        self.assertAlmostEqual(core.next_try(self.goal, rows)["mass"], 1.2 * (2.0 * core.CLOSE / 1.9) ** (1 / core.STEEP))

    def test_no_more_searches_than_three_then_the_edge_of_what_a_shape_may_gain(self):
        rows = self.tries((1, 1.0, 0.2), (2, 1.2, 0.2), (3, 1.4, 0.4))
        new = core.next_try(self.goal, rows, 0.4)
        self.assertEqual(new["shape"], 1)  # (the lightest at the limit, as far as is known)
        self.assertAlmostEqual(new["mass"], 0.4 + 0.6 * 1.3)

    def test_the_shape_that_gets_there_lightest(self):
        """A milled part (2026-12-23): its third shape was heavier and weaker than the second one."""
        rows = self.tries((1, 35.59, 0.893), (2, 44.16, 1.75), (2, 46.33, 1.89), (3, 49.74, 1.36))
        new = core.next_try(self.goal, rows, 18.9)
        self.assertEqual(new["shape"], 2)
        self.assertTrue(50.5 < new["mass"] < 58.0, new)

    def test_never_lighter_than_the_kept_bodies(self):
        self.assertIsNone(core.next_try(self.goal, self.tries((1, 1.0, 40.0)), 0.9999))
        new = core.next_try(self.goal, self.tries((1, 1.0, 40.0)), 0.9)
        self.assertGreater(new["mass"], 0.9)

    def test_movement_counts(self):
        goal = dict(self.goal, movement=0.5)
        new = core.next_try(goal, [{"shape": 1, "mass": 1.0, "found": 4.0, "moved": 0.52, "good": False}])
        self.assertAlmostEqual(new["mass"], (1.04 * core.UNDER) ** (1 / core.STEEP))
        self.assertFalse(core.good(goal, {"safety": 2.5, "movement": 1.0}))
        self.assertTrue(core.good(goal, {"safety": 2.0, "movement": 0.5}))

    def test_an_end(self):
        rows = self.tries(*((1, 1.0 + 0.03 * n, 1.0 + 0.1 * n) for n in range(core.TRIES)))
        self.assertIsNotNone(core.next_try(self.goal, rows[:-1]))
        self.assertIsNone(core.next_try(self.goal, rows))


@unittest.skipIf(np is None, "NumPy needed")
class Packing(unittest.TestCase):
    def test_there_and_back(self):
        p, t = refine(*box(-30, 10, 5, 70, 60.12345, 9), 3)
        p = p + np.random.default_rng(1).normal(0, 0.2, p.shape)
        q, s = core.unpack(core.pack(p, t))
        self.assertEqual((q.shape, s.shape), (p.shape, t.shape))
        self.assertAlmostEqual(core.volume(q, s) / core.volume(p, t), 1.0, places=5)
        a, b = p[t].reshape(-1, 9), q[s].reshape(-1, 9)  # the same triangles in another order
        a, b = a[np.argsort(a[:, 0])], b[np.argsort(b[:, 0])]
        self.assertLess(np.abs(np.sort(a, axis=0) - np.sort(b, axis=0)).max(), 1e-4)

    def test_damaged(self):
        text = core.pack(*box(0, 0, 0, 1, 2, 3))
        for bad in ("", "1:", text[:40], "2:" + text[2:]):
            with self.assertRaises(core.GenerativeError):
                core.unpack(bad)


@unittest.skipIf(np is None, "NumPy needed")
class Words(unittest.TestCase):
    def test_progress_says_how_much_once(self):
        self.assertEqual(core.short_words("Try 1, 31.0 % of the material: Round 53: 31.0 % of the material"), "Try 1, 31.0 % of the material, round 53")
        self.assertEqual(core.short_words("Round 3: 30 % of the material"), "Round 3: 30 % of the material")
        self.assertEqual(core.short_words(""), "")


if __name__ == "__main__":
    unittest.main()
