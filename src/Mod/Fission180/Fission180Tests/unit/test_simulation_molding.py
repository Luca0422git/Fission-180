# SPDX-License-Identifier: LGPL-2.1-or-later
"""Injection Molding without FreeCAD: the plastics, the rules, the sentences, and the flow on simple
meshes against the textbook and against a full numerical solution (molding_reference.py). The
textbook on real meshes and the study itself: headless/sim_molding_check.py."""

import importlib.util
import math
import unittest

from fission180 import simulation_core as core
from fission180 import simulation_molding_core as molding
from fission180 import simulation_studies_core as rules

HAS = all(importlib.util.find_spec(name) is not None for name in ("numpy", "scipy"))


class Rules(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(core.settings()["molding"], core.DEFAULT_SETTINGS["molding"])
        got = core.settings(
            {"molding": {"injection_time": -3, "opening": "w", "max_pressure": 9e9}}
        )
        self.assertEqual(got["molding"]["injection_time"], 0.0)
        self.assertEqual(got["molding"]["opening"], "auto")
        self.assertEqual(got["molding"]["max_pressure"], molding.MOST_PRESSURE)
        self.assertEqual(
            core.settings({"molding": {"melt_temperature": float("nan")}})["molding"][
                "melt_temperature"
            ],
            0.0,
        )
        self.assertIn("molding", rules.NEW_SETTINGS)

    def test_process_is_the_plastics_own(self):
        now = molding.process({}, molding.PLASTICS["abs"])
        self.assertEqual((now["melt"], now["mold"], now["seconds"]), (240.0, 45.0, 0.0))
        now = molding.process({"melt_temperature": 255.0}, molding.PLASTICS["abs"])
        self.assertEqual(now["melt"], 255.0)

    def test_checks(self):
        abs_ = molding.PLASTICS["abs"]
        levels = lambda *a, **k: [level for level, _t in molding.checks(*a, **k)]  # noqa: E731
        self.assertEqual(molding.checks({}, abs_, 1, 1), [])
        self.assertEqual(levels({}, abs_, 0, 1), ["error"])
        self.assertEqual(levels({}, abs_, 1, 2), ["error"])
        self.assertEqual(levels({"mold_temperature": 95.0}, abs_, 1, 1), ["error"])
        self.assertEqual(levels({"melt_temperature": 60.0}, abs_, 1, 1), ["error"])
        self.assertEqual(levels({"melt_temperature": 300.0}, abs_, 1, 1), ["warning"])
        self.assertEqual(levels({"mold_temperature": 5.0}, abs_, 1, 1), ["warning"])

    def test_what_is_refused(self):
        kind = molding.KIND
        self.assertTrue(rules.refused_item(kind, "constraint", None))
        self.assertTrue(rules.refused_item(kind, "load", "thermal"))
        self.assertFalse(rules.refused_item(kind, "load", "molding"))
        self.assertFalse(rules.refused_item(kind, "mesh", None))
        self.assertTrue(rules.refused_item("static_stress", "load", "molding"))
        self.assertTrue(rules.refuses(kind, "Fission180_SimLoads"))
        self.assertTrue(rules.refuses("modal", "Fission180_SimInjectionLocations"))
        self.assertFalse(rules.refuses(kind, "Fission180_SimInjectionLocations"))
        self.assertTrue(rules.no_adaptive(kind))

    def test_one_place_each(self):
        ok = core.check("load", molding.LOCATION, {"at": [0.5, 0.2]}, [("faces", "plane")])
        self.assertEqual(ok, [])
        self.assertTrue(core.check("load", molding.LOCATION, {}, []))
        self.assertTrue(
            core.check("load", molding.LOCATION, {}, [("faces", None), ("faces", None)])
        )
        self.assertTrue(core.check("load", molding.LOCATION, {"at": ["a"]}, [("faces", None)]))

    def test_verdicts(self):
        self.assertEqual(molding.verdict(0.7, 1.0, 0.1), "short")
        self.assertEqual(molding.verdict(1.0, 1.0, 0.1), "unlikely")
        self.assertEqual(molding.verdict(1.0, 0.7, 0.1), "hard")
        self.assertEqual(molding.verdict(1.0, 0.2, 0.3), "hard")
        self.assertEqual(molding.verdict(1.0, 0.2, 0.1), "easy")

    def test_every_sentence_says_estimate(self):
        for state in molding.VERDICTS:
            fill = _fill(verdict=state)
            self.assertTrue(molding.sentences(fill)[0].startswith("Estimate"))
            self.assertTrue(molding.short(fill)[1].startswith("Estimate"))
        self.assertIn("estimate", molding.LIMITS)
        self.assertIn("30 %", molding.LIMITS)

    def test_units_of_the_design(self):
        inch = lambda v: "%s in" % core.fmt(v / 25.4, 3)  # noqa: E731
        text = " ".join(
            molding.sentences(_fill(), lambda v: "%s psi" % core.fmt(v * 145.038, 3), inch)
        )
        self.assertIn("psi", text)
        self.assertNotIn(" mm", text)
        self.assertNotIn("MPa", text)


def _fill(**more):
    out = {
        "verdict": "easy", "filled": 1.0, "pressure": 40.0, "highest": 180.0, "seconds": 0.8,
        "plastic": "abs", "typed": None, "automatic": 0.8, "limited": None, "melt": 240.0, "mold": 45.0,
        "clamp": 73000.0, "opening": "z", "set": 0.1, "cooling": 8.0, "thickest": 2.0,
        "thickest_at": [1.0, 2.0, 0.0], "way": 90.0, "mass": 20.0, "locations": 1, "chunky": True,
        "welds": [{"length": 12.0, "angle": 90.0, "place": [3.0, 4.0, 0.0], "seconds": 0.5}],
        "traps": [{"place": [5.0, 5.0, 0.0], "seconds": 0.5}],
        "last": {"place": [9.0, 9.0, 0.0], "seconds": 0.8, "edge": True},
    }  # fmt: skip
    return dict(out, **more)


class Words(unittest.TestCase):
    """What the rest of the program says about a fill."""

    def test_a_short_shot_has_no_clamp_force(self):
        fill = _fill(verdict="short", filled=0.7, seen=4000.0)
        self.assertIsNone(molding.machine_force(fill))
        said, table = " ".join(molding.sentences(fill)), dict(molding.rows(fill))
        self.assertIn("As it does not fill, no clamp force can be told", said)
        self.assertNotIn("kN", said)
        self.assertNotIn("Machine's Clamp Force", table)
        self.assertEqual(table["Clamp Force"], "not known: the part does not fill")
        # Solve Configurations leaves the place empty
        from fission180 import simulation_configurations_core as sizes

        found, _case, note = sizes.numbers("injection_molding", [("", {"molding": fill})])
        self.assertEqual((found["clamp"], note), (None, "does not fill"))

    def test_the_grade_is_named(self):
        """Polypropylene follows a stiff grade (2 g/10 min), polystyrene an easy one (14): where the plastic is
        chosen, and beside the results, it says so and what an ordinary one needs. By hand: (2 / 15.81)^0.26 =
        0.584, (14 / 6.325)^0.372 = 1.344."""
        for key, times, words in (
            ("polypropylene", 0.584, "a stiff-flowing grade; an ordinary one needs roughly 0.6 times"),
            ("polystyrene", 1.344, "an easy-flowing grade; an ordinary one needs roughly 1.3 times"),
        ):
            self.assertAlmostEqual(molding.grade_times(molding.PLASTICS[key]), times, 3)
            self.assertIn(words, " ".join(molding.material_lines(key, key)))
            self.assertIn(words, " ".join(molding.sentences(_fill(plastic=key))))
        self.assertNotIn("ordinary", " ".join(molding.material_lines("abs", "ABS")))
        self.assertNotIn("ordinary", " ".join(molding.sentences(_fill())))

    def test_a_slow_fill_is_a_lower_bound(self):
        fast = _fill(typed=0.9, automatic=0.8, pressure=60.0, highest=180.0)
        slow = _fill(typed=4.0, automatic=0.8, pressure=60.0, highest=180.0)
        own = _fill(typed=0.0, automatic=0.8, pressure=60.0, highest=180.0)
        self.assertEqual([molding.is_slow(f) for f in (fast, slow, own)], [False, True, False])
        self.assertNotIn("at least 60", " ".join(molding.sentences(fast)))
        self.assertNotIn("at least", molding.short(fast)[1])
        said = " ".join(molding.sentences(slow))
        self.assertIn("5 times the Automatic one", said)
        self.assertIn("at least 60 MPa, and can be 110 MPa", said)
        self.assertIn("at least", molding.short(slow)[1])

    def test_no_weld_lines_says_what_is_not_told(self):
        self.assertIn("behind a thick rim", " ".join(molding.sentences(_fill(welds=[]))))
        self.assertNotIn("behind a thick rim", " ".join(molding.sentences(_fill())))

    def test_clamp_force(self):
        self.assertEqual(molding.force_text(24.0), "24 N")
        self.assertEqual(molding.force_text(46000.0), "46 kN (4.7 t)")
        # 2 to 5 US tons (8896 N) on each of 6.2 square inches (4000 mm2): 110 to 276 kN, never less than the fill
        fill = _fill(clamp=20000.0, seen=4000.0)
        least, most = molding.machine_force(fill)
        self.assertAlmostEqual(least / (2 * 8896.4 * 4000 / 645.16), 1.0, delta=0.005)
        self.assertAlmostEqual(most / (5 * 8896.4 * 4000 / 645.16), 1.0, delta=0.005)
        self.assertEqual(molding.machine_force(_fill(clamp=2e5, seen=4000.0))[0], 2e5)
        said = " ".join(molding.sentences(fill))
        self.assertIn("20 kN (2 t). The packing after that presses much harder", said)
        self.assertIn("110 kN (11 t) to 280 kN (28 t)", said)
        self.assertIn("while it fills", dict(molding.rows(fill))["Clamp Force"])

    def test_every_configuration(self):
        from fission180 import simulation_configurations_core as sizes

        def row(name, **fill):
            numbers, _case, note = sizes.numbers(molding.KIND, [("", {"molding": _fill(**fill)})])
            return {
                "id": name,
                "name": name,
                "state": "done",
                "numbers": numbers,
                "note": note,
                "mass": 1.0,
            }

        easy = row("Easy", pressure=60.0, filled=1.0)
        hard = row("Hard", pressure=120.0, filled=1.0)
        short = row("Short", pressure=80.0, filled=0.7, verdict="short")
        slow = row("Slow", pressure=80.0, filled=1.0, typed=4.0, automatic=0.8)
        self.assertEqual(short["note"], "does not fill")
        self.assertEqual(slow["note"], sizes.SLOW_FILL)
        good = [sizes.reaches(molding.KIND, r, 90.0) for r in (easy, hard, short, slow)]
        self.assertEqual(good, [True, False, False, False])  # (slow: 80 can be 152)


@unittest.skipUnless(HAS, "numpy and SciPy are not here")
class Flow(unittest.TestCase):
    def setUp(self):
        import numpy as np

        from fission180 import simulation_molding_flow as flow
        from Fission180Tests.unit import molding_shapes as shapes

        self.np, self.flow, self.shapes = np, flow, shapes

    def near(self, found, due, share):
        self.assertLess(abs(found / due - 1.0), share, "%.5g is not %.5g" % (found, due))

    def test_viscosity_as_published(self):
        # Pa s at 1000 1/s, of the published sets (research, C.1)
        for key, celsius, due in (
            ("abs", 240, 177),
            ("polystyrene", 220, 80.4),
            ("polypropylene", 230, 122),
        ):
            law = molding.viscosity(molding.PLASTICS[key], celsius)
            self.near(1e6 * float(law(1000.0)), due, 0.005)
        self.assertEqual(float(molding.thicker(molding.PLASTICS["abs"], 240.0)(240.0)), 1.0)

    def test_walls_and_bars(self):
        # a plate's ease is h²/12 and its wall h; a round bar's R²/8 and 2 R
        cave = self.flow.Cavity(*self.shapes.plate(80, 80, 2, 5))
        middle = (abs(cave.points[:, :2] - 40) < 20).all(axis=1)
        self.near(float(cave.thickness[middle].mean()), 2.0, 0.001)
        inside = middle[cave.tets].all(axis=1)
        self.near(float(cave.ease[inside].mean()), 4.0 / 12.0, 0.001)
        bar = self.flow.Cavity(*self.shapes.disc(3, 60, 3, 20))
        deep = abs(bar.points[bar.tets][:, :, 2].mean(axis=1) - 30) < 10
        weights = bar.volumes[deep]
        self.near(float(self.np.average(bar.ease[deep], weights=weights)), 9.0 / 8.0, 0.05)

    def test_a_thinning_melt_in_a_slot(self):
        # power law 7500 Pa s^0.38: 2 K L rate^n / h, the melt's table against the closed form
        n = 0.38
        melt = self.flow.Melt(lambda rate: 7500e-6 * rate ** (n - 1.0))
        rate = 500.0  # 1/s: 6 v / h
        due = 7500e-6 * ((2.0 * n + 1.0) / (3.0 * n) * rate) ** n
        self.near(float(melt.stress(rate, 1.0)[0]), due, 0.002)
        due = 7500e-6 * ((3.0 * n + 1.0) / (4.0 * n) * rate) ** n  # (a round bar, 4 v / R)
        self.near(float(melt.stress(rate, 2.0)[0]), due, 0.002)

    def test_cooling(self):
        from Fission180Tests.unit import molding_reference as reference

        for key in molding.PLASTICS:
            row = molding.PLASTICS[key]
            now = molding.process({}, row)
            t = float(
                self.flow.cooling(
                    1.0, 1.0, molding.cools(row), now["melt"], now["mold"], row["eject"]
                )
            )
            middle = reference.plate_middle(molding.cools(row), 2.0, t, now["melt"], now["mold"])
            self.assertAlmostEqual(middle, row["eject"], delta=0.05)

    def test_polypropylene_does_not_cool_faster_than_abs(self):
        """It crystallizes: published numbers (0.083 mm2/s, pushed out at 80 to 100 °C) give 8.2 s for 2 mm."""
        found = {}
        for key in ("abs", "polypropylene"):
            row = molding.PLASTICS[key]
            now = molding.process({}, row)
            found[key] = float(
                self.flow.cooling(
                    1.0, 1.0, molding.cools(row), now["melt"], now["mold"], row["eject"]
                )
            )
        self.near(found["polypropylene"], 8.2, 0.02)
        self.assertGreaterEqual(found["polypropylene"], found["abs"])

    def test_reference_keeps_the_heat(self):
        """The heat the melt brings and the shearing makes is what the walls took and what is still there."""
        from Fission180Tests.unit import molding_reference as reference

        for key, h, seconds in (("abs", 1.0, 0.2), ("polystyrene", 3.0, 1.6)):
            row = molding.PLASTICS[key]
            now = molding.process({}, row)
            for heated in (True, False):
                lost = reference.slot(
                    row, now["melt"], now["mold"], h, 150.0, seconds, heated=heated
                )[1]
                with self.subTest(plastic=key, heated=heated):
                    self.assertLess(abs(lost), 0.01)

    def test_reference_is_right_without_heat(self):
        from Fission180Tests.unit import molding_reference as reference

        plain = dict(
            molding.PLASTICS["abs"],
            viscosity=(0.999, 1e12, 100.0, 373.15, 0.0, 51.6),
            conducts=1e-9,
        )
        got = reference.slot_pressure(plain, 240.0, 45.0, 2.0, 100.0, 1.0, heated=False)
        # (Cross with n = 1 is half its viscosity at rest)
        self.near(got, reference.newton_slot(50e-6, 2.0, 100.0, 1.0), 0.02)

    def test_pressure_against_a_full_solution(self):
        """Walls of 1, 2 and 3 mm, 150 mm long, filled about as fast as Automatic: the estimate is within
        8 % (measured: -7 to +2 %) of the slot worked out in full with its heat."""
        from Fission180Tests.unit import molding_reference as reference

        for key, h, seconds in (
            ("abs", 1.0, 0.2),
            ("abs", 2.0, 0.8),
            ("polypropylene", 2.0, 0.8),
            ("polystyrene", 3.0, 1.6),
        ):
            row = molding.PLASTICS[key]
            now = molding.process({}, row)
            due = reference.slot_pressure(row, now["melt"], now["mold"], h, 150.0, seconds)
            points, tets = self.shapes.plate(150, 40, h, 5)
            cave = self.flow.Cavity(points, tets)
            gate = [self.np.flatnonzero(cave.points[:, 0] < 1e-6).tolist()]
            fill = self.flow.Fill(cave, molding.melt_of(row, now), gate, seconds, 1e4).run()
            with self.subTest(plastic=key, wall=h):
                self.near(fill.top, due, 0.08)

    def test_a_slow_fill_says_so(self):
        """Many times slower than Automatic the estimate is too low, by at most the share it names: against
        the slot worked out in full (measured: -29, -36 and -42 %)."""
        from Fission180Tests.unit import molding_reference as reference

        for key, h, seconds in (
            ("abs", 1.0, 3.2),
            ("polystyrene", 2.0, 6.4),
            ("polypropylene", 1.0, 3.2),
        ):
            row = molding.PLASTICS[key]
            now = molding.process({}, row)
            due = reference.slot_pressure(row, now["melt"], now["mold"], h, 150.0, seconds)
            points, tets = self.shapes.plate(150, 60, h, 5)
            opts = {"injection_time": seconds, "max_pressure": 500.0}
            places = [(0, y, 0) for y in range(0, 61, 5)]
            done = molding.estimate(points, tets, places, key, opts)[0]
            with self.subTest(plastic=key, wall=h):
                self.assertTrue(molding.is_slow(done))
                self.assertGreater(done["pressure"] / due, 1.0 - molding.too_low(done))
                self.assertLess(done["pressure"] / due, 1.0)
                words = " ".join(molding.sentences(done))
                self.assertIn("at least", words)
                self.assertIn("% too low", words)
                self.assertIn("at least", dict(molding.rows(done))["Injection Pressure"])
                self.assertIn("at least", molding.short(done)[1])

    def test_a_very_fast_fill(self):
        """A long way in 0.0133 s, where shearing thins the melt to a thirtieth: the pressure settles near the full
        solution (measured: +8 %). It used to swing until nothing was a number: a short shot, or an error."""
        from Fission180Tests.unit import molding_reference as reference

        row = molding.PLASTICS["polystyrene"]
        now = molding.process({"melt_temperature": 180.0, "mold_temperature": 20.0}, row)
        cave = self.flow.Cavity(*self.shapes.plate(350, 30, 1, 12))
        gate = [self.np.flatnonzero(cave.points[:, 0] < 1e-6).tolist()]
        for seconds in (0.0133, 0.017):
            due = reference.slot_pressure(row, now["melt"], now["mold"], 1.0, 350.0, seconds)
            fill = self.flow.Fill(cave, molding.melt_of(row, now), gate, seconds, 1e4).run()
            with self.subTest(seconds=seconds):
                self.assertGreater(fill.filled, 0.999)
                self.near(fill.top, due, 0.12)

    def test_how_far_it_flows(self):
        """The longest way over the wall at 100 to 150 MPa and 2 mm, against the ranges molders use (ABS 200
        to 250, polypropylene 250 to 350, polystyrene 250: research, C.3)."""
        for key, low, high in (
            ("abs", 200, 250),
            ("polypropylene", 250, 350),
            ("polystyrene", 250, 250),
        ):
            row = molding.PLASTICS[key]
            now = molding.process({}, row)

            def needs(way):
                cave = self.flow.Cavity(*self.shapes.plate(way, 20, 2, max(way / 50, 4)))
                return self.flow.easiest_seconds(
                    cave, molding.melt_of(row, now), cave.points[:, 0], row["rate"]
                )[1]

            with self.subTest(plastic=key):
                self.assertLess(needs(2.0 * low * 0.95), 160.0)
                self.assertGreater(needs(2.0 * high), 95.0)

    def test_estimate(self):
        points, tets = self.shapes.plate(120, 80, 2, 4)
        said = []
        done, columns, fields = molding.estimate(
            points,
            tets,
            [(60, 40, 2)],
            "abs",
            {},
            1060.0,
            None,
            lambda share, words: said.append(share),
        )
        self.assertEqual(done["verdict"], "easy")
        self.near(done["mass"], 20.35, 0.001)
        self.assertEqual(set(columns), set(molding.KEYS))
        self.assertEqual(done["welds"], [])
        self.assertEqual(done["traps"], [])
        self.assertTrue(done["last"]["edge"])
        self.assertEqual(said, sorted(said))
        self.assertGreater(len(fields), 20)
        # nothing is lost: what flowed in is what is there
        rows = done["history"]
        went = sum((b[0] - a[0]) * b[3] for a, b in zip(rows, rows[1:]) if b[1] < 0.97)
        there = max(b[1] for b in rows if b[1] < 0.97) * done["volume"]
        self.near(went, there, 0.002)

    def test_weld_lines(self):
        def of(keep, gates, size=4, long=120):
            points, tets = self.shapes.plate(long, 80, 2, size, 1, keep)
            return molding.estimate(points, tets, gates, "abs", {}, 1060.0)[0]["welds"]

        self.assertEqual(of(None, [(0, 0, 2)], 4, 200), [])
        # a wall that thins to a third, and one that turns: a ragged front, but nothing to go round
        self.assertEqual(of(lambda x, y, z: ~((x > 60) & (y > 40)), [(0, 0, 2)]), [])
        many = lambda x, y, z: ~((abs(x % 30 - 15) < 4) & (abs(y % 40 - 20) < 4))  # noqa: E731
        points, tets = self.shapes.plate(120, 80, 2, 4, 1, many)
        done = molding.estimate(points, tets, [(0, 40, 2)], "abs", {}, 1060.0)[0]
        self.assertGreaterEqual(done["weld_count"], 6)  # (eight holes)
        behind = of(lambda x, y, z: ~((abs(x - 50) < 10) & (abs(y - 40) < 10)), [(4, 40, 2)])
        self.assertEqual(len(behind), 1)
        self.assertGreater(behind[0]["place"][0], 60)
        small = of(lambda x, y, z: ~((abs(x - 44) < 4) & (abs(y - 40) < 4)), [(4, 40, 2)])
        self.assertEqual(len(small), 1)
        head_on = of(None, [(0, 40, 2), (120, 40, 2)])
        self.assertEqual(len(head_on), 1)
        self.assertAlmostEqual(head_on[0]["place"][0], 60.0, delta=4.0)
        self.assertGreater(head_on[0]["angle"], 150)

    def test_clamp_force_on_a_coarse_mesh(self):
        """The last corners to fill do not throw the clamp force up: over the pressure at the gate it is the
        same on a coarse and on a finer mesh (measured: +6 %; it was +64 %)."""
        row = molding.PLASTICS["abs"]
        melt = molding.melt_of(row, molding.process({}, row))
        felt = []
        for size in (8, 3):
            cave = self.flow.Cavity(*self.shapes.plate(120, 80, 2, size))
            fill = self.flow.Fill(cave, melt, [cave.gate((60, 40, 2))], 0.92, 1e4).run()
            felt.append(self.flow.most_force(cave, fill, (0, 0, 1)) / fill.top)
        self.near(felt[0], felt[1], 0.12)

    def test_air_shut_in(self):
        """A plate filled from its whole rim: the air ends up in the middle."""
        points, tets = self.shapes.plate(80, 80, 2, 4)
        x, y, _z = points.T
        rim = self.np.flatnonzero((x < 1) | (y < 1) | (x > 79) | (y > 79))
        done = molding.estimate(points, tets, points[rim][::3].tolist(), "abs", {})[0]
        self.assertFalse(done["last"]["edge"])
        self.assertTrue(done["traps"])
        for axis in (0, 1):
            self.assertAlmostEqual(done["last"]["place"][axis], 40.0, delta=8.0)

    def test_a_turned_part_needs_the_same_force(self):
        """Automatic: a component that is turned is not looked at slantwise (that gave 23 % less)."""
        np = self.np
        points, tets = self.shapes.plate(90, 60, 2, 5)
        a, b = np.radians(40.0), np.radians(30.0)
        turn = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        turn = turn @ np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
        found = []
        for spots, gate in (
            (points, np.array([45.0, 30.0, 2.0])),
            (points @ turn.T, turn @ np.array([45.0, 30.0, 2.0])),
        ):
            done = molding.estimate(spots, tets, [gate.tolist()], "abs", {})[0]
            found.append(done)
        self.assertEqual([d["opening"] for d in found], ["z", molding.FLAT])
        self.near(found[1]["clamp"], found[0]["clamp"], 0.02)
        self.assertIn("largest flat side", dict(molding.rows(found[1]))["Mold Opens Along"])

    def test_a_closed_hollow(self):
        """No mold makes one; a hole that goes through is none."""
        shell = lambda x, y, z: (abs(x - 20) > 10) | (abs(y - 20) > 10) | (abs(z - 5) > 2)  # noqa: E731
        for keep, layers, closed in (
            (shell, 5, True),
            (lambda x, y, z: (abs(x - 20) > 10) | (abs(y - 20) > 10), 5, False),
            (None, 1, False),
        ):
            cave = self.flow.Cavity(*self.shapes.plate(40, 40, 10, 5, layers, keep))
            self.assertEqual(self.flow.closed_hollow(cave), closed)
        self.assertIn("no mold can make", " ".join(molding.sentences(_fill(hollow=True))))

    def test_a_corner_is_no_trap(self):
        """The last place 3 mm beside a corner that was full 1 % earlier: air gets out at the corner."""
        points, tets = self.shapes.plate(60, 60, 2, 3)
        cave = self.flow.Cavity(points, tets)

        class Filled:
            times = self.np.hypot(points[:, 0], points[:, 1]) / 85.0
            filled = 1.0

        beside = self.np.hypot(points[:, 0] - 57, points[:, 1] - 57) < 1
        Filled.times[beside] = 1.01
        edge = self.flow.at_edge(cave, (0, 0, 1.0))
        self.assertFalse(edge[beside].any())
        traps, marks, last = molding._air(cave, Filled, self.flow, edge)
        self.assertEqual((traps, float(marks.max())), ([], 0.0))
        self.assertTrue(last["edge"])

    def test_a_short_shot(self):
        points, tets = self.shapes.plate(300, 20, 0.6, 5)
        done, columns, _f = molding.estimate(points, tets, [(0, 10, 0.6)], "abs", {})
        self.assertEqual(done["verdict"], "short")
        empty = self.np.isnan(columns["fill_time"])
        self.assertTrue(empty.any() and not empty.all())
        self.assertTrue(empty[points[:, 0] > 290].all())

    def test_pieces_that_do_not_touch(self):
        points, tets = self.shapes.plate(80, 20, 2, 4, 1, lambda x, y, z: abs(x - 40) > 10)
        with self.assertRaisesRegex(self.flow.FlowError, "do not touch"):
            molding.estimate(points, tets, [(0, 10, 2)], "abs", {})

    def test_it_stops(self):
        points, tets = self.shapes.plate(120, 80, 2, 4)
        with self.assertRaises(self.flow.Cancelled):
            molding.estimate(points, tets, [(0, 10, 2)], "abs", {}, None, lambda: True)

    def test_time_asked_for(self):
        points, tets = self.shapes.plate(100, 40, 2, 5)
        done = molding.estimate(points, tets, [(0, 20, 2)], "abs", {"injection_time": 2.0})[0]
        self.assertAlmostEqual(done["seconds"], 2.0, delta=0.05)
        self.assertEqual(done["typed"], 2.0)
        self.assertTrue(math.isfinite(done["clamp"]))


if __name__ == "__main__":
    unittest.main()
