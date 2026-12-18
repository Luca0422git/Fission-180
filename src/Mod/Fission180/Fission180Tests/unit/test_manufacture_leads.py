# SPDX-License-Identifier: LGPL-2.1-or-later
"""2D Contour's lead-in / lead-out with holding tabs, cutter compensation in the control
(G41 / G42 / G40) and Stock From preceding setup's material left (manufacture_leads,
manufacture_core, manufacture_sim), without FreeCAD. The G-code is read back the way a
controller reads it; every lead and every pass is checked against the part (no gouge)."""

import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import manufacture_core as core  # noqa: E402
from fission180 import manufacture_leads as leads  # noqa: E402

try:
    import numpy  # noqa: F401

    from fission180 import manufacture_sim as sim  # noqa: E402
except Exception:  # pragma: no cover
    sim = None

# FreeCAD 1.1.4's own 2D Contour (Profile + Tags) round a 60 x 40 block (setup coordinates:
# the part is X 5..65, Y 5..45, Z -11..-1), 6 mm tool, two depths (-4, -8) and the last at
# -11 with three tabs 2 mm high: copied from the engine's output (mm, mm/s)
TABS = """G0 Z15.000000
G0 F0.000000 Z5.000000
G0 F0.000000 X67.121320 Y47.121320 Z5.000000
G1 F5.666667 X67.121320 Y47.121320 Z-4.000000
G2 F17.000000 I-2.121320 J-2.121320 K0.000000 X68.000000 Y45.000000 Z-4.000000
G1 F17.000000 X68.000000 Y5.000000 Z-4.000000
G2 F17.000000 I-3.000000 J0.000000 K0.000000 X65.000000 Y2.000000 Z-4.000000
G1 F17.000000 X5.000000 Y2.000000 Z-4.000000
G2 F17.000000 I0.000000 J3.000000 K0.000000 X2.000000 Y5.000000 Z-4.000000
G1 F17.000000 X2.000000 Y45.000000 Z-4.000000
G2 F17.000000 I3.000000 J0.000000 K0.000000 X5.000000 Y48.000000 Z-4.000000
G1 F17.000000 X65.000000 Y48.000000 Z-4.000000
G2 F17.000000 I0.000000 J-3.000000 K0.000000 X67.121320 Y47.121320 Z-4.000000
G1 F5.666667 X67.121320 Y47.121320 Z-8.000000
G2 F17.000000 I-2.121320 J-2.121320 K0.000000 X68.000000 Y45.000000 Z-8.000000
G1 F17.000000 X68.000000 Y5.000000 Z-8.000000
G2 F17.000000 I-3.000000 J0.000000 K0.000000 X65.000000 Y2.000000 Z-8.000000
G1 F17.000000 X5.000000 Y2.000000 Z-8.000000
G2 F17.000000 I0.000000 J3.000000 K0.000000 X2.000000 Y5.000000 Z-8.000000
G1 F17.000000 X2.000000 Y45.000000 Z-8.000000
G2 F17.000000 I3.000000 J0.000000 K0.000000 X5.000000 Y48.000000 Z-8.000000
G1 F17.000000 X65.000000 Y48.000000 Z-8.000000
G2 F17.000000 I0.000000 J-3.000000 K0.000000 X67.121320 Y47.121320 Z-8.000000
G1 F5.666667 X67.121320 Y47.121320 Z-10.999999
G2 F17.000000 I-2.121320 J-2.121320 K0.000000 X68.000000 Y45.000000 Z-10.999999
G1 F17.000000 X68.000000 Y31.000000 Z-10.999999
G1 F5.666667 X68.000000 Y31.000000 Z-8.999999
G1 F17.000000 X68.000000 Y19.000000 Z-8.999999
G1 F5.666667 X68.000000 Y19.000000 Z-10.999999
G1 F17.000000 X68.000000 Y5.000000 Z-10.999999
G2 F17.000000 I-3.000000 J0.000000 K0.000000 X65.000000 Y2.000000 Z-10.999999
G1 F17.000000 X41.000000 Y2.000000 Z-10.999999
G1 F5.666667 X41.000000 Y2.000000 Z-8.999999
G1 F17.000000 X29.000000 Y2.000000 Z-8.999999
G1 F5.666667 X29.000000 Y2.000000 Z-10.999999
G1 F17.000000 X5.000000 Y2.000000 Z-10.999999
G2 F17.000000 I0.000000 J3.000000 K0.000000 X2.000000 Y5.000000 Z-10.999999
G1 F17.000000 X2.000000 Y19.000000 Z-10.999999
G1 F5.666667 X2.000000 Y19.000000 Z-8.999999
G1 F17.000000 X2.000000 Y31.000000 Z-8.999999
G1 F5.666667 X2.000000 Y31.000000 Z-10.999999
G1 F17.000000 X2.000000 Y45.000000 Z-10.999999
G2 F17.000000 I3.000000 J0.000000 K0.000000 X5.000000 Y48.000000 Z-10.999999
G1 F17.000000 X65.000000 Y48.000000 Z-10.999999
G2 F17.000000 I0.000000 J-3.000000 K0.000000 X67.121320 Y47.121320 Z-10.999999
G0 F0.000000 X67.121320 Y47.121320 Z5.000000
G0 Z15.000000"""
PART = (5.0, 5.0, 65.0, 45.0)  # the block's outline, setup coordinates
RT = 3.0  # the tool's radius
LIFT = 5.0  # the Feed Height
CHORD = 0.021  # how far inside an arc the reader's points may be (manufacture_core.moves: 0.02)


def hole(radius_path, centre=(35.0, 25.0), z=-6.0):
    """A contour inside a round hole as FreeCAD writes it: plunge on the circle, one turn
    anticlockwise (climb inside), up."""
    cx, cy = centre
    x0 = cx + radius_path
    return "\n".join(
        [
            "G0 Z15.000000",
            "G0 F0.000000 X%.6f Y%.6f Z5.000000" % (x0, cy),
            "G1 F5.666667 X%.6f Y%.6f Z%.6f" % (x0, cy, z),
            "G3 F17.000000 I%.6f J0.000000 K0.000000 X%.6f Y%.6f Z%.6f"
            % (-radius_path, cx - radius_path, cy, z),
            "G3 F17.000000 I%.6f J0.000000 K0.000000 X%.6f Y%.6f Z%.6f" % (radius_path, x0, cy, z),
            "G0 F0.000000 X%.6f Y%.6f Z5.000000" % (x0, cy),
            "G0 Z15.000000",
        ]
    )


def spec(**over):
    out = {
        "inside": False,
        "lead_in": True,
        "lead_out": True,
        "radius": 3.0,
        "sweep": 90.0,
        "linear": 0.0,
        "lift": LIFT,
        "comp": "computer",
        "tool_radius": RT,
        "lead_feed": 8.0,
        "register": 2,
    }
    out.update(over)
    return out


def segments(text):
    return core.moves(core.iter_gcode(text), feed_scale=60.0)


def dist_to_rect(x, y, rect=PART):
    """How far (x, y) is from the rectangle (0 inside it)."""
    dx = max(rect[0] - x, 0.0, x - rect[2])
    dy = max(rect[1] - y, 0.0, y - rect[3])
    return math.hypot(dx, dy)


def cutting_points(text, below=0.0):
    """Every point the tool's centre passes below Z `below` (arcs as polygons, lines cut
    into 0.2 mm steps)."""
    out = []
    for seg in segments(text):
        pts = seg["points"]
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.dist(a, b) / 0.2))
            for i in range(n + 1):
                p = [a[k] + (b[k] - a[k]) * i / float(n) for k in range(3)]
                if p[2] < below:
                    out.append(p)
    return out


class LeadsWithTabs(unittest.TestCase):
    """Before: with tabs the leads were left out (FreeCAD cannot make both). Now every depth
    pass, the tab pass too, comes onto the contour along an arc and leaves along one."""

    def setUp(self):
        self.path, self.program, self.warnings = leads.add_leads(TABS, spec())

    def test_the_plan_asks_for_leads_with_tabs(self):
        options = core.op_options(
            "contour2d",
            {
                "tool": core.tool({"diameter": 6.0}),
                "geometry": {"tabs": {"on": True, "positioning": "count", "count": 3}},
            },
        )
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 5.0, "top": 0.0, "bottom": -11.0}
        plan = core.engine_plan(
            "contour2d", options, {"heights": heights, "parts": [{"base": [], "side": "outside"}]}
        )
        self.assertEqual([d["module"] for d in plan[0]["dressups"]], ["Tags"])
        self.assertTrue(plan[0]["leads"]["lead_in"] and plan[0]["leads"]["lead_out"])
        self.assertTrue(core.has_lead_in("contour2d", options))

    def test_every_pass_has_its_lead_arcs(self):
        moves = [m for m in leads.read(self.path) if isinstance(m, leads.Move)]
        found = leads.passes(moves)
        self.assertEqual(len(found), 3)
        for first, last in found:
            lead_in, lead_out = moves[first], moves[last]
            self.assertIn(lead_in.cmd, ("G2", "G3"))
            self.assertIn(lead_out.cmd, ("G2", "G3"))
            self.assertAlmostEqual(lead_in.radius(), 3.0, places=5)
            # tangent: the lead-in ends going the way the contour goes on
            t_in = lead_in.tangent(at_end=True)
            t_next = moves[first + 1].tangent()
            self.assertAlmostEqual(t_in[0] * t_next[0] + t_in[1] * t_next[1], 1.0, places=6)
            t_out = lead_out.tangent()
            t_before = moves[last - 1].tangent(at_end=True)
            self.assertAlmostEqual(t_out[0] * t_before[0] + t_out[1] * t_before[1], 1.0, places=6)
        self.assertEqual(self.warnings, [])

    def test_the_tabs_are_still_lifted_over(self):
        ups = [
            s
            for s in segments(self.path)
            if s["kind"] == "lead" and abs(s["points"][-1][2] + 9.0) < 1e-3
        ]
        self.assertEqual(len(ups), 3)  # (three tabs, each climbed onto once)
        tops = [round(p[2], 3) for p in cutting_points(self.path) if p[2] > -10.5]
        self.assertTrue(tops)

    def test_no_lead_or_pass_comes_nearer_the_part_than_the_tool_radius(self):
        points = cutting_points(self.path)
        self.assertTrue(points)
        nearest = min(dist_to_rect(p[0], p[1]) for p in points)
        self.assertGreaterEqual(nearest, RT - CHORD)

    def test_lead_in_feed_and_lifts(self):
        moves = [m for m in leads.read(self.path) if isinstance(m, leads.Move)]
        arcs_in = [moves[f] for f, _l in leads.passes(moves)]
        self.assertTrue(all(abs(m.feed - 8.0) < 1e-9 for m in arcs_in))
        # nothing moves sideways at rapid speed below the Feed Height
        for seg in segments(self.path):
            if seg["kind"] != "rapid":
                continue
            a, b = seg["points"][0], seg["points"][-1]
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-6:
                self.assertGreaterEqual(min(a[2], b[2]), LIFT - 1e-6, seg)

    def test_the_lead_starts_on_a_straight_side_not_a_corner(self):
        moves = [m for m in leads.read(self.path) if isinstance(m, leads.Move)]
        first, _last = leads.passes(moves)[0]
        p0 = moves[first].end
        self.assertTrue(abs(p0[1] - 2.0) < 1e-6 or abs(p0[1] - 48.0) < 1e-6, p0)
        self.assertAlmostEqual(p0[0], 35.0, places=5)

    def test_leads_off_leave_the_path_alone(self):
        path, program, said = leads.add_leads(TABS, spec(lead_in=False, lead_out=False))
        self.assertEqual(path, TABS)
        self.assertIsNone(program)


class LeadsInHoles(unittest.TestCase):
    def test_a_lead_inside_a_hole_stays_in_it(self):
        path, _p, said = leads.add_leads(hole(5.0), spec(inside=True, radius=3.0))
        self.assertEqual(said, [])
        for p in cutting_points(path):
            self.assertLessEqual(math.hypot(p[0] - 35.0, p[1] - 25.0), 5.0 + 1e-6)

    def test_a_lead_too_big_for_the_hole_is_made_smaller(self):
        path, _p, said = leads.add_leads(hole(2.0), spec(inside=True, radius=3.0))
        self.assertIn("made smaller", " ".join(said))
        for p in cutting_points(path):
            self.assertLessEqual(math.hypot(p[0] - 35.0, p[1] - 25.0), 2.0 + 1e-6)

    def test_in_control_a_lead_that_does_not_fit_is_an_error(self):
        with self.assertRaises(leads.LeadError):
            leads.add_leads(hole(2.0), spec(inside=True, radius=6.0, linear=6.0, comp="control"))


class Compensation(unittest.TestCase):
    """Before: In control and Wear were greyed (FreeCAD writes no G41 / G42)."""

    def test_the_types_are_offered(self):
        offered = {k: built for k, _t, built in core.COMPENSATIONS}
        self.assertEqual(
            offered,
            {"computer": True, "control": True, "wear": True, "inverse_wear": True, "off": True},
        )
        options = core.op_options(
            "contour2d",
            {"tool": core.tool({"diameter": 6.0}), "passes": {"compensation": "control"}},
        )
        self.assertEqual(core.op_problems("contour2d", options, {"faces": 1}), [])
        radius, _sweep, linear = core.lead_values(options, 6.0)
        self.assertGreater(radius, 3.0)  # (the default lead is wider than the tool)
        self.assertGreaterEqual(linear, 3.0)

    def test_what_stops_it(self):
        def problems(**given):
            opts = core.op_options(
                "contour2d", dict({"tool": core.tool({"diameter": 6.0})}, **given)
            )
            return " ".join(core.op_problems("contour2d", opts, {"faces": 1}))

        self.assertIn(
            "Lead-In and Lead-Out",
            problems(passes={"compensation": "wear"}, linking={"lead_out": False}),
        )
        self.assertIn(
            "larger than the tool's radius",
            problems(passes={"compensation": "control"}, linking={"lead_radius": 3.0}),
        )
        self.assertIn(
            "Linear Lead-In Distance",
            problems(passes={"compensation": "wear"}, linking={"lead_linear": 1.0}),
        )
        self.assertIn(
            "Ramp Type Plunge",
            problems(passes={"compensation": "control"}, linking={"ramp": "helix"}),
        )
        self.assertIn(
            "Finishing Passes",
            problems(passes={"compensation": "control", "finishing_passes": 1}),
        )
        self.assertIn(
            "for 2D Contour",
            " ".join(
                core.op_problems(
                    "pocket2d",
                    core.op_options(
                        "pocket2d",
                        {
                            "tool": core.tool({"diameter": 6.0}),
                            "passes": {"compensation": "control"},
                        },
                    ),
                    {"faces": 1},
                )
            ),
        )

    def control(self):
        return leads.add_leads(TABS, spec(comp="control", radius=6.0, linear=6.0))

    def test_in_control_the_program_follows_the_part(self):
        path, program, _said = self.control()
        self.assertIsNotNone(program)
        # between G41 and G40 the program is on the part's own edge (or on its leads)
        on = False
        edge_points = 0
        for command, params, _n in core.iter_gcode(program):
            if command == "G41":
                on = True
                continue
            if command == "G40":
                on = False
                continue
            if on and command == "G1" and "X" in params and "Y" in params:
                if dist_to_rect(params["X"], params["Y"]) < 1e-6:
                    edge_points += 1
        self.assertGreater(edge_points, 10)
        # the part's corners are sharp again (the tool's centre went round them)
        corners = {(5.0, 5.0), (5.0, 45.0), (65.0, 45.0), (65.0, 5.0)}
        seen = set()
        for command, params, _n in core.iter_gcode(program):
            if command == "G1" and "X" in params:
                seen.add((round(params["X"], 6), round(params["Y"], 6)))
        self.assertTrue(corners <= seen, seen)
        # the toolpath (Simulate, the picture) is still where the tool's centre goes
        nearest = min(dist_to_rect(p[0], p[1]) for p in cutting_points(path))
        self.assertGreaterEqual(nearest, RT - CHORD)

    def test_the_machine_turns_it_on_and_off_on_straight_moves(self):
        _path, program, _said = self.control()
        lines = program.splitlines()
        on = [ln for ln in lines if ln.startswith("G41")]
        off = [ln for ln in lines if ln.startswith("G40")]
        self.assertEqual(len(on), 3)  # (each pass)
        self.assertEqual(len(off), 3)
        self.assertTrue(all("D2" in ln for ln in on))
        # what a post makes of it (the G41 / G40 word as the line's command) and Fission 180's
        # fix: G1 put back, so the move is not taken as the arc before it
        posted = "G21\nM6 T2\nM3 S10000\n" + program.replace("F17.000000", "F1020") + "\nM5\nM2\n"
        fixed = leads.fix_posted(posted)
        check = core.check_gcode(fixed, {"units": "mm"})
        self.assertEqual(check["problems"], [])
        self.assertTrue(all(ln.startswith("G1 G41") for ln in fixed.splitlines() if "G41" in ln))
        self.assertTrue(
            all(
                ln.startswith("G1 G40")
                for ln in fixed.splitlines()
                if "G40" in ln.split()[1:2] or ln.startswith("G1 G40")
            )
        )

    def test_the_lead_in_is_long_enough_for_the_machine(self):
        _path, program, _said = self.control()
        pos = None
        for line_a, line_b in zip(program.splitlines(), program.splitlines()[1:]):
            if line_b.startswith("G41"):
                a = dict(core.iter_gcode(line_a).__next__()[1])
                b = dict(core.iter_gcode(line_b).__next__()[1])
                pos = math.hypot(b["X"] - a["X"], b["Y"] - a["Y"])
                self.assertGreaterEqual(pos, RT)
        self.assertIsNotNone(pos)

    def test_wear_programs_the_centre_path_and_inverse_wear_swaps_the_side(self):
        _p, wear, _s = leads.add_leads(TABS, spec(comp="wear", linear=6.0))
        _p, inverse, _s = leads.add_leads(TABS, spec(comp="inverse_wear", linear=6.0))
        word = lambda text: {
            ln.split()[0] for ln in text.splitlines() if ln[:3] in ("G41", "G42")
        }  # noqa: E731
        self.assertEqual(word(wear), {"G41"})  # (climb outside: the tool left of the path)
        self.assertEqual(word(inverse), {"G42"})
        nearest = min(
            dist_to_rect(p[0], p[1])
            for p in cutting_points(wear.replace("G41 D2", "G1").replace("G40", "G1"))
        )
        self.assertGreaterEqual(nearest, RT - CHORD)

    def test_compensation_needs_both_leads(self):
        with self.assertRaises(leads.LeadError):
            leads.add_leads(TABS, spec(comp="control", lead_out=False, radius=6.0, linear=6.0))
        with self.assertRaises(leads.LeadError):
            leads.add_leads(TABS, spec(comp="wear", linear=0.0))

    def test_posts_without_compensation_are_refused(self):
        for post in ("grbl", "marlin", "smoothie", "rrf", "centroid", "refactored_masso_g3"):
            self.assertTrue(leads.post_refusal(post), post)
        for post in leads.COMP_POSTS:
            self.assertIsNone(leads.post_refusal(post))
            self.assertIn(post, core.POSTS)


class CheckerReadsCompensation(unittest.TestCase):
    """check_gcode reads G41 / G42 / G40 the way a controller would."""

    HEAD = "G21\nG90\nM6 T2\nM3 S10000\nG0 X0 Y-10 Z5\nG1 Z-2 F200\n"

    def problems(self, body):
        return core.check_gcode(self.HEAD + body + "\nM5\nM2\n", {"units": "mm"})["problems"]

    def test_a_good_one(self):
        self.assertEqual(
            self.problems("G1 G41 D2 X0 Y-4 F600\nG3 X6 Y2 I6 J0\nG1 X20 Y2\nG1 G40 X20 Y-6"),
            [],
        )

    def test_the_mistakes(self):
        self.assertIn(
            "without a D register", " ".join(self.problems("G1 G41 X0 Y-4\nG1 G40 X1 Y-6"))
        )
        self.assertIn(
            "without a straight move",
            " ".join(self.problems("G3 G41 D2 X6 Y2 I6 J0\nG1 G40 X1 Y-6")),
        )
        self.assertIn(
            "ends the program with cutter compensation on",
            " ".join(self.problems("G1 G41 D2 X0 Y-4\nG1 X5 Y-4")),
        )
        never = core.check_gcode(self.HEAD + "G1 G41 D2 X0 Y-4\nG1 X5 Y-4\n", {})
        self.assertIn("never turned off", " ".join(never["problems"]))
        self.assertIn(
            "rapid speed with cutter compensation on",
            " ".join(self.problems("G1 G41 D2 X0 Y-4\nG0 X5 Y-4\nG1 G40 X6 Y-6")),
        )
        self.assertIn(
            "turns cutter compensation off without a straight move",
            " ".join(self.problems("G1 G41 D2 X0 Y-4\nG40\nG1 X6 Y-6")),
        )

    def test_the_posts_own_g40_in_the_preamble_is_fine(self):
        self.assertEqual(self.problems("G17 G54 G40 G49 G80 G90\nG1 X3 Y-10"), [])

    def test_fix_posted(self):
        posted = "M6 T3\nG41 X10.000 Y-5.000 F300.000\nG3 X15 Y0 I5 J0\nN40 G40 X40.000 Y10.000\nG17 G40\n"
        fixed = leads.fix_posted(posted).splitlines()
        self.assertEqual(fixed[1], "G1 G41 X10.000 Y-5.000 F300.000 D3")
        self.assertEqual(fixed[3], "N40 G1 G40 X40.000 Y10.000")
        self.assertEqual(fixed[4], "G17 G40")


@unittest.skipIf(sim is None, "numpy is not here")
class RestStock(unittest.TestCase):
    """Before: Stock From preceding setup was the whole block."""

    def stock_after_a_slot(self):
        stock = sim.Stock([0, 0, -10, 40, 30, 0], cell=0.5)
        tool = {"diameter": 6.0, "type": "flat"}
        stock.set_tool(tool)
        stock.cut((5, 15, -10), (35, 15, -10))  # a slot right through
        stock.cut((5, 5, -3), (35, 5, -3))  # a step 3 deep
        return stock

    def test_the_boxes_hold_every_bit_of_material_left(self):
        stock = self.stock_after_a_slot()
        boxes = sim.rest_boxes(stock)
        self.assertTrue(boxes)
        volume = sum((b[3] - b[0]) * (b[4] - b[1]) * (b[5] - b[2]) for b in boxes)
        self.assertGreaterEqual(volume, stock.volume() - 1e-6)
        self.assertLess(volume, stock.start_volume())  # (less than the whole block)
        for iy in range(stock.ny):
            for ix in range(stock.nx):
                x = stock.box[0] + (ix + 0.5) * stock.cell
                y = stock.box[1] + (iy + 0.5) * stock.cell
                top = max(
                    [
                        b[5]
                        for b in boxes
                        if b[0] - 1e-9 <= x <= b[3] + 1e-9 and b[1] - 1e-9 <= y <= b[4] + 1e-9
                    ]
                    or [stock.bottom]
                )
                self.assertGreaterEqual(top, stock.heights[iy, ix] - 1e-9, (x, y))
        # the slot through the stock is open somewhere in the middle of it
        middle = [b for b in boxes if b[0] <= 20 <= b[3] and b[1] <= 15 <= b[4]]
        self.assertEqual(middle, [])

    def test_the_next_simulation_starts_from_it(self):
        stock = self.stock_after_a_slot()
        boxes = sim.rest_boxes(stock)
        points, tris = [], []
        for b in boxes:  # (each box's top as two triangles)
            i = len(points)
            points += [
                (b[0], b[1], b[5]),
                (b[3], b[1], b[5]),
                (b[3], b[4], b[5]),
                (b[0], b[4], b[5]),
            ]
            tris += [(i, i + 1, i + 2), (i, i + 2, i + 3)]
        play = sim.Playback(stock.box, [], cell=0.5, surface=(points, tris))
        self.assertLess(play.stock.start_volume(), sim.Stock(stock.box, cell=0.5).start_volume())
        self.assertGreaterEqual(play.stock.start_volume(), stock.volume() - 1e-6)


class ExperimentalSaysSo(unittest.TestCase):
    def test_3d_adaptive_points_at_simulate(self):
        self.assertIn("Simulate", core.EXPERIMENTAL["adaptive3d"])
        self.assertIn("experimental", core.EXPERIMENTAL["adaptive3d"])


if __name__ == "__main__":
    unittest.main()
