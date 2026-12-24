# SPDX-License-Identifier: LGPL-2.1-or-later
"""The study types besides Static Stress against textbook formulas in real FreeCAD: runs
Fission180Tests/headless/sim_modes_check.py (vibration, buckling), sim_heat_check.py (heat and
the stress it causes), sim_published_check.py (published benchmarks) and sim_mistakes_check.py (what
people do wrong) without a window. Skipped when FreeCAD is not found (run_tests.sh gives
its command in FISSION180_FC_CMD)."""

import os
import re
import shlex
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))


def _command():
    cmd = os.environ.get("FISSION180_FC_CMD", "").strip()
    return shlex.split(cmd) if cmd else None


def _run(name, **env):
    code = (
        "import sys; sys.path.insert(0, %r); "
        "from Fission180Tests.headless import %s as c; c.main()" % (MODULE, name)
    )
    run = subprocess.run(
        _command() + ["-c", code],
        capture_output=True,
        text=True,
        timeout=900,
        errors="replace",
        env=dict(os.environ, **env),
    )
    return (run.stdout + run.stderr).replace("\r", "\n")


class EveryCaseIsRun(unittest.TestCase):
    """(needs no FreeCAD)"""

    def test_no_case_is_forgotten_here(self):
        with open(os.path.abspath(__file__), encoding="utf-8") as handle:
            here = handle.read()
        for module in ("sim_nonlinear_check", "sim_quasi_check", "sim_event_check"):
            path = os.path.join(MODULE, "Fission180Tests", "headless", module + ".py")
            with open(path, encoding="utf-8") as handle:
                cases = re.findall(r"^@case\ndef (\w+)", handle.read(), re.M)
            self.assertTrue(cases, module)
            calls = " ".join(re.findall(r'_steps\(\s*"%s"([^)]*)\)' % module, here))
            self.assertEqual([c for c in cases if '"%s"' % c not in calls], [], module)


@unittest.skipUnless(_command(), "FreeCAD not given (FISSION180_FC_CMD)")
class SimStudies(unittest.TestCase):
    def _check(self, module, word, least, **env):
        output = _run(module, **env)
        done = re.search(r"%s done (\d+)" % word, output)
        self.assertIsNotNone(done, output[-3000:])
        self.assertEqual(re.findall(r"%s BAD (.*)" % word, output), [])
        self.assertGreaterEqual(int(done.group(1)), least, output[-2000:])

    def test_vibration_and_buckling(self):
        self._check("sim_modes_check", "modes", 14)

    def test_heat_and_its_stress(self):
        self._check("sim_heat_check", "heat", 15)

    def test_load_cases_and_refinement(self):
        self._check("sim_cases_check", "cases", 8)

    def test_shaking_and_a_tightened_wire(self):
        self._check("sim_shake_check", "shake", 5)

    def _steps(self, module, word, *cases):
        self._check(module, word, len(cases), **{word.upper() + "_ONLY": " ".join(cases)})

    def test_large_bending(self):
        self._steps("sim_nonlinear_check", "nonlinear", "elastica", "rolled", "swings")

    def test_yielding_and_rubber(self):
        self._steps(
            "sim_nonlinear_check", "nonlinear", "bent_past_yield", "stretched", "ball_gives_way", "rubber"
        )

    def test_contacts_that_open_and_using_it(self):
        self._steps("sim_nonlinear_check", "nonlinear", "pressed", "leaves", "used", "loose")

    def test_parts_that_turn_and_slide(self):
        self._steps(
            "sim_nonlinear_check", "nonlinear", "shaft_turns", "leaves_slide", "slides_far", "stays_on_its_curve"
        )

    def test_a_shaft_in_a_ring(self):
        self._steps("sim_nonlinear_check", "nonlinear", "shaft_in_a_ring", "pin_in_a_ring", "round_faces_fit")

    def test_loads_on_what_is_held(self):
        self._steps("sim_nonlinear_check", "nonlinear", "pushed_where_held", "swings_unheld")

    def test_parts_that_meet_slowly(self):
        self._steps(
            "sim_quasi_check", "quasi", "friction", "pin_pushes", "turned", "rigid_slider"
        )
        self._steps("sim_quasi_check", "quasi", "glued", "used", "pressed", "edge_on")
        self._steps("sim_quasi_check", "quasi", "bent_onto", "moved_only", "thrown")
        self._steps("sim_quasi_check", "quasi", "leaves", "rounded_edges", "went_in", "misses", "stopped")
        self._steps("sim_quasi_check", "quasi", "press_fits_refused", "ring_fits")

    def test_what_the_solver_makes_of_an_event(self):
        self._check("sim_event_solver_check", "event solver", 4)

    def test_parts_that_fly_and_hit(self):
        self._steps("sim_event_check", "event", "throw", "wall", "spun", "sudden")

    def test_parts_that_yield_bounce_and_slide(self):
        self._steps("sim_event_check", "event", "crushed", "thin", "ball", "slides", "rough_slides", "flush")

    def test_a_drop_test(self):
        self._steps("sim_event_check", "event", "dropped", "used", "rubs", "on_a_beam")
        self._steps("sim_event_check", "event", "misses", "misses_alone", "starts")

    def test_an_ai_follows_a_part_step_by_step(self):
        self._check("sim_nonlinear_ai_check", "nonlinear ai", 50)

    def test_an_ai_pushes_parts_together(self):
        self._check("sim_quasi_ai_check", "quasi ai", 45)

    def test_an_ai_drops_a_part(self):
        self._check("sim_event_ai_check", "event ai", 35)

    def test_printed_bodies(self):
        self._check("sim_print_check", "print", 6)

    def test_heat_over_time(self):
        self._check("sim_time_check", "time", 7)

    def test_injection_molding(self):
        self._check("sim_molding_check", "molding", 18)

    def test_the_second_round(self):
        self._check("sim_second_check", "second", 14)

    def test_what_people_do_wrong(self):
        self._check("sim_mistakes_check", "mistakes", 14)

    def test_published_benchmarks(self):
        # (each on its finer mesh; by hand on both: the error against the mesh size)
        self._check("sim_published_check", "published", 31, PUBLISHED_MESHES="1")


if __name__ == "__main__":
    unittest.main()
