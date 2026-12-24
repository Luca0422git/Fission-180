# SPDX-License-Identifier: LGPL-2.1-or-later
"""Event Simulation's rules (fission180/simulation_event_core.py) without FreeCAD."""

import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import simulation_event_core as event  # noqa: E402
from fission180 import simulation_nonlinear_core as nl  # noqa: E402

STEEL = event.wave_speed(210000.0, 7850.0)


def bar(length=100.0, height=1.5):
    return [(length, STEEL, height, STEEL * 1.16)]


class Waves(unittest.TestCase):
    def test_speed_of_sound(self):
        self.assertAlmostEqual(STEEL / 5.172e6, 1.0, delta=1e-3)
        # (steel in the middle of a thick part: 6.0 km/s)
        self.assertAlmostEqual(event.wave_speed(210000.0, 7850.0, 0.3) / 6.001e6, 1.0, delta=1e-3)
        self.assertLess(event.wave_speed(1.0, 1000.0, 0.5), 1e7)  # (rubber: no endless speed)

    def test_there_and_back(self):
        self.assertAlmostEqual(event.crossing(100.0, STEEL) * 1e6, 38.67, delta=0.01)

    def test_smallest_height(self):
        one = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]  # (its big face is 1/sqrt(3) from the corner)
        flat = [[0, 0, 0], [5, 0, 0], [0, 5, 0], [1, 1, 0.1]]
        self.assertAlmostEqual(event.least_height([one]), 1 / math.sqrt(3))
        self.assertAlmostEqual(event.least_height([one, flat]), 0.1)


class Plans(unittest.TestCase):
    def test_a_throw_takes_long_steps(self):
        made = event.plan(0.2, 20, bar(20.0), 500, 1000, False, calm=True)
        self.assertEqual((made["way"], made["steps"]), (event.IMPLICIT, event.FEWEST_STEPS))
        self.assertAlmostEqual(made["step"], 0.004)
        self.assertFalse(made["coarse"])

    def test_turning_shortens_them(self):
        made = event.plan(0.2, 20, bar(20.0), 500, 1000, False, calm=True, spin=100.0)
        self.assertLessEqual(made["step"] * 100.0, event.TURN * 1.0001)

    def test_a_wave_is_followed(self):
        there = event.crossing(100.0, STEEL)
        made = event.plan(1.5 * there, 30, bar(), 500, 1000, True, way=event.IMPLICIT)
        self.assertGreaterEqual(made["per_crossing"], event.PER_CROSSING * 0.999)
        self.assertAlmostEqual(made["least"], made["step"] / 4)
        quick = event.plan(1.5 * there, 30, bar(), 500, 1000, True, way=event.EXPLICIT)
        self.assertLess(quick["step"], made["step"] / 5)

    def test_a_long_event_says_it_is_coarse(self):
        made = event.plan(0.1, 20, bar(20.0), 500, 1000, True, way=event.IMPLICIT)
        self.assertEqual(made["steps"], event.LONG_STEPS)
        self.assertTrue(made["coarse"])

    def test_the_way_follows_the_cost(self):
        # few steps per wave and a big mesh: the implicit way's equations are dear
        self.assertEqual(event.plan(1e-4, 20, bar(), 40000, 60000, True)["way"], event.EXPLICIT)
        # slow swinging of a small model: nothing is gained by a hundred thousand steps
        self.assertEqual(event.plan(5e-3, 20, bar(300.0, 0.2), 300, 700, False)["way"], event.IMPLICIT)

    def test_a_driven_part_that_meets_another(self):
        slow = (5e-3, 20, bar(300.0, 0.2), 300, 700)
        self.assertEqual(event.plan(*slow, True, driven=True)["way"], event.EXPLICIT)
        self.assertEqual(event.plan(*slow, False, driven=True)["way"], event.IMPLICIT)
        long = event.plan(1.0, 20, bar(300.0, 0.02), 300, 700, True, driven=True)
        self.assertEqual(long["way"], event.IMPLICIT)  # (too many steps for the explicit way)

    def test_only_rigid_bodies(self):
        made = event.plan(1e-3, 20, [], 500, 1000, False)
        self.assertGreaterEqual(made["steps"], event.FEWEST_STEPS)

    def test_the_step_the_solver_really_takes(self):
        self.assertAlmostEqual(event.real_step([1.2e-7, 2.4e-7, 3.6e-7]), 1.2e-8)
        self.assertIsNone(event.real_step([1.2e-7]))
        there = event.crossing(100.0, STEEL)
        thought = event.plan(1.5 * there, 30, bar(), 500, 1000, True, way=event.EXPLICIT)
        known = event.plan(
            1.5 * there, 30, bar(), 500, 1000, True, way=event.EXPLICIT, real=thought["step"] / 5
        )
        self.assertAlmostEqual(known["steps"] / thought["steps"], 5, delta=0.05)
        self.assertGreater(known["seconds"], 4.9 * thought["seconds"])

    def test_tries(self):
        made = event.plan(1e-3, 20, bar(), 500, 1000, True, way=event.IMPLICIT)
        self.assertTrue(made["even"])  # (steps of one length first, then ones the solver may cut)
        cut = event.shorter(made, 1)
        self.assertFalse(cut["even"])
        self.assertEqual(cut["step"], made["step"])
        self.assertAlmostEqual(cut["seconds"], 4 * made["seconds"])
        second = event.shorter(cut, 2)
        self.assertAlmostEqual(second["step"], made["step"] / 4)
        self.assertIsNone(event.shorter(second, 3))
        # (the explicit way comes before them, unless it takes for ever)
        quick = dict(made, way=event.EXPLICIT, steps=80000, seconds=1000.0)
        self.assertTrue(event.worth_it(quick, dict(made, seconds=60.0)))
        self.assertFalse(event.worth_it(dict(quick, seconds=1e5), dict(made, seconds=60.0)))
        self.assertFalse(event.worth_it(dict(quick, steps=10**7), dict(made, seconds=1e6)))
        self.assertIsNone(event.shorter(dict(made, way=event.EXPLICIT), 1))


class Cards(unittest.TestCase):
    def test_speeds(self):
        points = {1: (1.0, 0.0, 0.0), 2: (0.0, 2.0, 0.0)}
        found = event.start_speeds(
            [("linear", (0, 0, -5.0), [1, 2]), ("angular", (10.0, (0, 0, 1.0), (0, 0, 0)), [1, 2])], points
        )
        self.assertEqual(found, {1: (0.0, 10.0, -5.0), 2: (-20.0, 0.0, -5.0)})
        self.assertEqual(
            event.speed_cards(found),
            ["*INITIAL CONDITIONS,TYPE=VELOCITY", "1,2,10", "1,3,-5", "2,1,-20", "2,3,-5"],
        )
        self.assertEqual(event.speed_cards({1: (0, 0, 0)}), [])

    def test_damping(self):
        self.assertEqual(event.damping_cards(False, 1.0, 1.0, event.IMPLICIT), ("", ""))
        text, said = event.damping_cards(True, 2.0, 1e-7, event.IMPLICIT)
        self.assertEqual((text, said), ("*DAMPING,ALPHA=2,BETA=1e-07\n", ""))
        text, said = event.damping_cards(True, 2.0, 1e-7, event.EXPLICIT)
        self.assertEqual((text, said), ("*DAMPING,ALPHA=2,BETA=0\n", event.NO_BETA))

    def test_the_step(self):
        made = event.plan(1e-3, 20, bar(), 500, 1000, True, way=event.IMPLICIT)
        even = event.rounded(made, 80)
        self.assertEqual(even["steps"] % 80, 0)
        self.assertAlmostEqual(even["steps"] * even["step"], 1e-3)
        self.assertIn("*DYNAMIC,DIRECT\n", event.dynamic_step(even, 1e-3, "", "FREQUENCY=4"))
        made = event.shorter(made, 1)
        text = event.dynamic_step(made, 1e-3, "INNER\n", "TIME POINTS=T", contact=True)
        self.assertIn("*DYNAMIC\n", text)
        self.assertNotIn("DIRECT", text)
        self.assertIn("INNER\n*NODE FILE,TIME POINTS=T\nU,V,RF\n", text)
        # (no number of steps adds up to a result's time: the solver would miss it by a rounding error)
        step = float(text.split("*DYNAMIC\n")[1].split("\n")[0].split(",")[3])
        self.assertAlmostEqual(step / made["step"], 1.001)
        made = event.plan(1e-3, 20, bar(), 500, 1000, True, way=event.EXPLICIT)
        self.assertIn("INC=40\n", event.dynamic_step(made, 1e-3, "", "FREQUENCY=10", most=event.PROBE))
        self.assertIn("*DYNAMIC,EXPLICIT\n", event.dynamic_step(made, 1e-3, "", "FREQUENCY=7"))


SAID = """
 actual total time=1.000000e-03

 initial energy (at start of step) = 1.000000e+01

 since start of the step: 
 external work = 2.000000e+00
 work performed by the damping forces = 0.000000e+00
 netto work = 2.000000e+00

 actual energy: 
 internal energy = 4.000000e+00
 kinetic energy = 7.000000e+00
 elastic contact energy = 5.000000e-01
 energy lost due to friction = %s
 total energy  = 1.150000e+01
"""


class DropTest(unittest.TestCase):
    def test_height(self):
        self.assertEqual(event.drop_problem(1000), "")
        for height in (0, -1, float("nan"), None, "a", 1e9):
            self.assertIn("Drop Test", event.drop_problem(height))

    def test_floor(self):
        corner, size = event.floor_under([(0, 0, 10, 20, 10, 30), (0, 0, 12, 40, 10, 20)], 5.0)
        self.assertEqual(size, (60.0, 30.0, 6.0))
        self.assertEqual(corner[:2], (-10.0, -10.0))
        # (its top is just under the lowest point: they do not touch at the start)
        self.assertAlmostEqual(corner[2] + size[2], 10 - 0.1)


class Energies(unittest.TestCase):
    def test_read(self):
        text = SAID % "5.0e-01" + SAID.replace("=1.0", "=2.0") % "0.0"
        rows = event.energies(text)
        self.assertEqual([r["seconds"] for r in rows], [1e-3, 2e-3])
        self.assertEqual(rows[0]["work"], 2.0)
        self.assertEqual(rows[0]["contact"], 0.5)
        shares = event.drift(rows)
        self.assertAlmostEqual(shares[0], 0.0)
        self.assertAlmostEqual(shares[1], -0.5 / 11.5)
        self.assertEqual(event.losing(rows)[1], 2e-3)

    def test_a_few_mj_at_the_start_are_a_share_of_the_event(self):
        first = dict(seconds=1.0, start=0.0, work=10.0, internal=4.0, kinetic=5.0, contact=0.0, friction=0.0)
        later = dict(first, seconds=2.0, work=1000.0, internal=600.0, kinetic=398.0)
        self.assertEqual(event.losing([first, later]), (-0.002, 2.0))

    def test_a_step_tried_again_counts_once(self):
        rows = event.energies(SAID % "0.1" + SAID % "0.2")
        self.assertEqual([r["friction"] for r in rows], [0.2])

    def test_nothing_said(self):
        self.assertEqual(event.energies(""), [])
        self.assertEqual(event.losing([]), (0.0, 0.0))
        self.assertEqual(event.energies(SAID % "nan"), [])

    def test_words(self):
        self.assertEqual(event.energy_sentence(0.02, 1e-3), "")
        self.assertIn("5 % of the energy got lost", event.energy_sentence(-0.05, 1e-3))
        self.assertIn("Do not trust", event.energy_sentence(0.2, 1e-3))
        # (the heat of friction is told too low: that is no reason to call the result wrong, nor right)
        self.assertIn("only a part of the heat of friction", event.energy_sentence(-0.2, 1e-3, True))
        self.assertIn("Do not trust", event.energy_sentence(0.2, 1e-3, True))
        row = {"start": 98.0, "work": 0.0, "kinetic": 70.0, "friction": 6.6}
        self.assertTrue(event.rubbing([row]))
        self.assertFalse(event.rubbing([dict(row, friction=0.0)]))
        self.assertFalse(event.rubbing([]))

    def test_thinned(self):
        rows = list(range(1000))
        out = event.thinned(rows, 11)
        self.assertEqual((len(out), out[0], out[-1]), (11, 0, 999))


class OverTime(unittest.TestCase):
    def test_nearest(self):
        stamps = [0.9e-4, 2.1e-4, 2.9e-4, 4e-4]
        found = event.nearest(stamps, [0.0, 1e-4, 2e-4, 3e-4, 4e-4], 4e-4)
        self.assertEqual(found, [(0, 0.9e-4), (1, 2.1e-4), (2, 2.9e-4), (3, 4e-4)])

    def test_an_attempt_without_balance_is_no_result(self):
        # (as the solver left it: it came to 1.7068 ms, and wrote the step after that too)
        stamps, asked = [1.428e-3, 1.632e-3, 1.7136e-3], [0.0, 1.36e-3, 1.53e-3, 1.7e-3, 1.87e-3, 2.04e-3]
        found = event.nearest(stamps, asked, 2.04e-3, 1.7068e-3)
        self.assertEqual([t for _k, t in found], [1.428e-3, 1.632e-3])
        self.assertEqual(event.nearest(stamps, asked, 2.04e-3, 0.0), [])
        self.assertTrue(event.balanced(1.7068e-3, 1.706804e-3))
        self.assertFalse(event.balanced(1.7136e-3, 1.7068e-3))

    def test_acceleration(self):
        times = {0: 0.0, 1: 1.0, 2: 2.0}
        speeds = {k: np.array([[0.0, 0.0, -9.0 * t]]) for k, t in times.items()}
        self.assertEqual(event.acceleration(times, speeds, 1).tolist(), [[0.0, 0.0, -9.0]])
        self.assertEqual(event.acceleration(times, speeds, 2).tolist(), [[0.0, 0.0, -9.0]])

    def test_peak(self):
        self.assertEqual(event.peak([(1.0, (3.0, 4.0, 0.0)), (2.0, (1.0, 0.0, 0.0))]), (5.0, 1.0))

    def test_a_hit(self):
        rows = [(0, 0, 0, 0), (1, 0, 0, 0), (2, 0, 0, 100), (3, 0, 60, 80), (4, 0, 0, 0), (5, 0, 0, 0)]
        found = event.hit(rows)
        self.assertEqual((found["times"], found["ended"]), (1, True))
        self.assertAlmostEqual(found["from"], 1.01)
        self.assertAlmostEqual(found["to"], 3.99)
        self.assertFalse(event.hit(rows[:4])["ended"])
        self.assertIsNone(event.hit(rows[:2]))
        self.assertIsNone(event.hit([]))
        said = event.sentences({"hits": {"Fixed 1": event.hit(rows[:4])}})
        self.assertIn("still pushed on when the event ends", said[0])

    def test_a_big_mesh_writes_fewer_moments(self):
        self.assertEqual(event.finer(20, 5000), 5)
        self.assertEqual(event.finer(20, 500000), 1)

    def test_times_in_words(self):
        for seconds, said in ((0, "0 s"), (3.867e-5, "38.7 µs"), (1e-3, "1 ms"), (0.0123, "12.3 ms"), (0.2, "0.2 s")):
            self.assertEqual(event.time_text(seconds), said)
        self.assertEqual(nl.moment_label(nl.EVENT, {"seconds": 5e-4}), "500 µs")
        self.assertEqual(event.speed_text(1401.0), "1.4 m/s")

    def test_the_sticking_spring_of_each_way(self):
        lines = ["*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR", "50000,0.01", "*FRICTION", "0.3,5000", "X"]
        self.assertEqual(event.sticking(lines, event.EXPLICIT)[3], "0.3,50000")
        self.assertEqual(event.sticking(lines, event.IMPLICIT)[3], "0.3,500")
        self.assertEqual(event.sticking(lines, event.IMPLICIT)[4], "X")
        self.assertEqual(event.sticking(lines[:2], event.IMPLICIT), lines[:2])

    def test_the_mass_in_the_nodes(self):
        corners = [(0, 0, 0), (6.0, 0, 0), (0, 6.0, 0), (0, 0, 6.0)]
        middles = [(3.0, 0, 0), (3.0, 3.0, 0), (0, 3.0, 0), (0, 0, 3.0), (3.0, 0, 3.0), (0, 3.0, 3.0)]
        mass = event.node_masses(corners + middles, [list(range(10))], 2.0)
        self.assertAlmostEqual(sum(mass), 72.0)  # (36 mm3)
        self.assertAlmostEqual(mass[0], 2.0)
        self.assertAlmostEqual(mass[9], 72.0 * 4 / 27)
        self.assertAlmostEqual(sum(event.node_masses(corners, [[0, 1, 2, 3]], 2.0)), 72.0)

    def test_the_energies_with_that_mass(self):
        row = {"start": 9.0, "work": 0.0, "internal": 1.0, "kinetic": 8.5, "contact": 0.0, "friction": 0.0}
        rows = [dict(row, seconds=1e-6), dict(row, seconds=2e-6)]
        found = event.lumped(rows, [(2.01e-6, 9.0), (5e-6, 1.0)], 10.0, 1e-7)
        self.assertEqual([(r["seconds"], r["kinetic"]) for r in found], [(2e-6, 9.0)])
        self.assertAlmostEqual(event.losing(found)[0], 0.0)

    def test_rough_parts_that_slid(self):
        sticks, slides = [(10.0, 1.0, 0.0)], [(10.0, 4.0, 4.0), (2.0, 1.2, 0.0)]
        self.assertFalse(event.slid([sticks, []], 0.6))
        self.assertTrue(event.slid([sticks, slides], 0.6))
        said = event.sentences({"rough": {"bodies": "A and B", "friction": 0.6}})
        self.assertEqual(len(said), 1)
        self.assertIn("A and B slid on each other with a friction of 0.6", said[0])
        self.assertIn("at 0.6 its force came out up to about 4 % too low", said[0])
        rubber = event.rough_sentence({"bodies": "A and B", "friction": 1.0})
        self.assertIn("at 1 its force came out up to about 10 % too low", rubber)
        self.assertIn("friction of 0.8", event.TOO_ROUGH_SAID % ("A and B", "0.8"))
        self.assertEqual(event.rough_sentence({"bodies": "A and B", "friction": 0.3}), "")
        self.assertEqual(event.rough_sentence(None), "")

    def test_a_small_spot(self):
        ring = [(1.3 * math.cos(a), 1.3 * math.sin(a), 0.0) for a in np.linspace(0, 6, 13)]
        width, across = event.spot(ring, 0.5)
        self.assertGreater(across, 5)
        roller = [(x, y, 0.0) for x in np.linspace(0, 30, 11) for y in (-0.4, 0.0, 0.4)]
        self.assertAlmostEqual(event.spot(roller, 1.0)[1], 1.3)
        width, across = event.spot([(0, 0, 0)], 2.0)
        self.assertAlmostEqual(across, 0.5)
        found = {"bodies": "Ball and Floor", "across": across, "size": event.finer_spot(width, 2.0)}
        said = event.sentences({"spot": found}, lambda mm: "%.2g mm" % mm)
        self.assertIn("Ball and Floor touch on a spot only about 1 element wide", said[0])
        self.assertIn("about 0.33 mm", said[0])
        self.assertEqual(event.sentences({"spot": dict(found, across=3.0)}, str), [])

    def test_what_is_said_while_it_runs(self):
        made = {"seconds": 400.0}
        self.assertIn("a few steps first", event.progress_text(made, True, 0.0, 0))
        said = event.progress_text(made, False, 0.255, 0)
        self.assertEqual(
            said, "Following the event: 25 % of it done, about 7 minutes in all on a free processor"
        )
        self.assertTrue(event.progress_text(made, False, 0.0, 1).endswith("(try 2, with shorter steps)"))

    def test_sentences(self):
        done = {"peak": {"label": "Fixed 1", "force": 20300.0, "seconds": 2e-5}, "energy": {}, "coarse": True}
        said = event.sentences(done)
        self.assertIn("Fixed 1 is 20300 N, at 20 µs", said[0])
        self.assertEqual(said[1], event.COARSE_SAID)


class TestRefused(unittest.TestCase):
    def test_a_length_or_a_speed_past_the_limits(self):
        for seconds in (0, -1, 1e-9, 11, 1e9, float("nan"), None, "x"):
            self.assertIn("goes from 1", event.duration_problem(seconds))
        for seconds in (1e-6, 0.001, 10.0):
            self.assertEqual("", event.duration_problem(seconds))
        self.assertEqual("", event.speed_problem("Speed", -1e6))
        self.assertIn("2000 m/s", event.speed_problem("Speed", 2e6))

    def test_the_time_it_takes_goes_by_the_pace_once_that_is_known(self):
        plan = {"seconds": 71 * 60.0}
        self.assertIn("71 minutes in all on a free", event.progress_text(plan, False, 0.01, 0, 300.0))
        self.assertIn("about 8 hours in all at this pace", event.progress_text(plan, False, 0.03, 0, 880.0))
        # (a soft rubber cube: 28900 steps, the first 40 took 4.2 s; guessed at 6 minutes before)
        plan = {"way": event.EXPLICIT, "steps": 28900, "seconds": 380.0}
        said = event.progress_text(plan, False, 0.0, 1, 1.0, event.step_cost(4.2))
        self.assertIn("about 45 minutes in all", said)
        said = event.progress_text(plan, False, 0.0, 1, 1.0, event.step_cost(4.2, 1300))
        self.assertIn("about 2 hours in all", said)

    def test_a_long_flight_before_the_hit_is_told(self):
        self.assertTrue(event.flies_long(0.4515, 1.0, 4429.0, 20.0))  # (stopped at the hit: 15 mm per step)
        self.assertFalse(event.flies_long(1e-5, 0.001, 4429.0, 20.0))  # (a Drop Test)
        self.assertFalse(event.flies_long(1e-5, 1.0, 4429.0, 20.0))  # (long, but it hits at once)

    def test_the_first_time_told_names_the_other_way(self):
        plan = {"way": event.IMPLICIT, "seconds": 1200.0, "steps": 300}
        said = event.progress_text(plan, False, 0.0, 0, other=7200.0)
        self.assertIn("about 20 minutes in all on a free processor, or about 2 hours if this first way", said)
        self.assertNotIn("first way", event.progress_text(plan, False, 0.0, 0, other=1500.0))

    def test_the_moments_are_written_often_while_a_thin_part_hits(self):
        hit = event.shortest_hit(400.0, 880.0, 1.0, 5.0e6)  # (20 x 20 x 1 mm)
        self.assertAlmostEqual(0.3636e-6, hit, delta=1e-10)
        rows = event.windows(1e-3, 100, 20, 1e-8, hit, 20e-6)
        self.assertAlmostEqual(1e-3, sum(length for length, _n in rows))
        self.assertEqual(3, len(rows))
        self.assertLess(rows[0][0], 20e-6)
        self.assertGreater(rows[0][0] + rows[1][0], 20e-6 + 2 * hit)
        self.assertLessEqual(rows[1][1] * 1e-8, hit / 10)
        written = sum(length / 1e-8 / every for length, every in rows)
        self.assertLess(written, 155)
        # (not known when it comes, or often enough as it is: evenly)
        self.assertEqual([(1e-3, 1000)], event.windows(1e-3, 100, 20, 1e-8, hit, None))
        self.assertEqual([(1e-3, 1000)], event.windows(1e-3, 100, 20, 1e-8, 2e-4, 0.0))
        # (an event no longer than the hit)
        self.assertEqual(1, len(event.windows(1e-6, 20, 20, 1e-8, hit, 0.0)))
        # (a Drop Test starts just above the floor: 2 % of the event before the hit)
        rows = event.windows(2e-5, 50, 10, 1.1e-8, 3.2e-7, 4e-7)
        self.assertGreater(sum(length for length, _n in rows[:-1]), 4e-7 + 2.9 * 3.2e-7)

    def test_energies_over_several_steps_of_the_solver(self):
        keys = ("seconds", "start", "work", "damping", "internal", "kinetic", "contact", "friction")
        raw = [
            (1e-6, 10.0, 0.5, 0.0, 3.0, 7.0, 0.0, 0.4),
            (2e-6, 13.0, 0.1, 0.0, 6.5, 6.2, 0.0, 0.1),
            (3e-6, 13.0, 0.2, 0.0, 7.0, 5.6, 0.0, 0.2),
            (4e-6, 17.0, 0.1, 0.0, 11.4, 5.3, 0.0, 0.1),
        ]
        rows = event._joined([dict(zip(keys, r)) for r in raw])
        self.assertEqual([10.0] * 4, [r["start"] for r in rows])
        for key, wanted in (("internal", (3.0, 3.5, 4.0, 4.0)), ("work", (0.5, 0.6, 0.7, 0.8)),
                            ("friction", (0.4, 0.5, 0.6, 0.7)), ("kinetic", (7.0, 6.2, 5.6, 5.3))):  # fmt: skip
            for r, w in zip(rows, wanted):
                self.assertAlmostEqual(w, r[key], msg=key)

    def test_what_comes_back_after_the_hit_is_no_loss(self):
        def row(at, kinetic, internal, contact):
            return dict(seconds=at, start=10.0, work=0.0, friction=0.0, kinetic=kinetic, internal=internal, contact=contact)

        rows = [row(1, 10.0, 0.0, 0.0), row(2, 2.0, 6.2, 1.0), row(3, 8.9, 1.05, 0.0)]
        self.assertAlmostEqual(-0.005, event.losing(rows)[0])
        self.assertAlmostEqual(-0.08, event.losing(rows[:2])[0])  # (they never let go)
        rows.append(row(4, 1.0, 7.0, 1.0))
        self.assertAlmostEqual(-0.1, event.losing(rows)[0])

    def test_a_solve_cut_short_does_not_ask_for_a_longer_event(self):
        done = {"hits": {"Wall": {"ended": False, "from": 1e-6}}, "end": 8e-5, "reached": 8e-5}
        self.assertIn("still pushed on", " ".join(event.sentences(done)))
        for cut in ({"reached": 1.2e-5}, {"crushed": True}, {"went_in": ["A", "B"]}):
            self.assertNotIn("still pushed on", " ".join(event.sentences(dict(done, **cut))))

    def test_a_hit_seen_at_few_moments_and_when_it_is_shown(self):
        forces = [(k * 1e-6, (0.0, 0.0, f)) for k, f in enumerate((0, 0, 40, 100, 80, 60, 2, 0, 0))]
        self.assertEqual(3, event.caught(forces))
        self.assertEqual([2e-6, 3e-6, 4e-6, 5e-6], [round(t, 9) for t in event.in_hit(forces)])
        self.assertEqual([], event.in_hit([(0.0, (0.0, 0.0, 0.0))]))
        self.assertIn("0.4", event.may_miss(4e-7, 1e-4, 100))
        self.assertEqual("", event.may_miss(4e-7, 5e-6, 100))
        self.assertTrue(event.bent([{"internal": 0.3, "kinetic": 1.4}]))
        self.assertFalse(event.bent([{"internal": 1e-9, "kinetic": 1.4}]))
        said = " ".join(event.sentences({"hardly": "Floor", "peak": None}))
        self.assertIn("the highest stress", said)

    def test_how_far_a_part_reaches_from_the_axis_it_turns_about(self):
        points = [(0, 0, 0), (3, 4, 50), (-1, 0, 9)]
        self.assertAlmostEqual(5.0, event.reach(points, (0, 0, 7), (0, 0, 1)))

    def test_no_start_names_what_is_inside_what(self):
        self.assertIn("Part and Table are inside each other", event.no_start([("Part", "Table")]))
        self.assertNotIn("hold every body", event.no_start())


if __name__ == "__main__":
    unittest.main()
