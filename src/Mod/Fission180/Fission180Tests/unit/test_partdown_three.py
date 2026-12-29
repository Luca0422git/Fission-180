# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown 3 beside Partdown 2 (fission180.partdown): numbers with units, curves that go on smoothly, holes and
sketches on a place written into their own line. The designs are made up here, the numbers worked out by hand."""

import math
import unittest

from fission180.partdown import files, plan, shapes, units

BLOCK = "  sketch base on xy { r = rect(70 mm, 44 mm) }\n  block = extrude(base, 18 mm)\n"  # (lines 3 and 4)


def read(body, main=None, **more):
    """The plan of a part of version 3 made of BLOCK and `body` (its first line is line 5)."""
    texts = {"t.part": 'partdown 3\npart "T" {\n%s%s\n}\n' % (BLOCK, body)}
    texts.update({"%s.part" % name: text for name, text in more.items()})
    if main:
        texts["m.asm"] = main
    return plan.make(files.read(texts))


def stops(result):
    return [(f["line"], f["reason"]) for f in result["findings"] if f["level"] != "note"]


class Numbers(unittest.TestCase):
    def params(self, lines):
        result = read(lines)
        self.assertEqual(stops(result), [])
        return {p["id"]: p for p in result["parts"][0]["params"]}

    def test_a_param_is_what_its_unit_says(self):
        found = self.params(
            'param wide = 3/4 inch in 1/2..1 inch "Width"\nparam lean = 15 deg in 0..30 deg\nparam load = 300 g\n'
            "param many: count = 4 in 2..8\nparam share = 1.5\nparam hot: temperature = 212 degF\n"
            "param cold: temperature = 263.15 K\nparam rise: temperatureChange = 18 degF\nparam yields: stress = 40 MPa"
        )
        said = {name: (p["kind"], p["value"], p["unit"]) for name, p in found.items()}
        self.assertEqual(said["wide"], ("length", 19.05, "mm"))
        self.assertEqual((found["wide"]["min"], found["wide"]["max"], found["wide"]["label"]), (12.7, 25.4, "Width"))
        self.assertEqual(said["lean"], ("angle", 15, "deg"))
        self.assertEqual(said["load"], ("mass", 300, "g"))
        self.assertEqual(said["many"], ("count", 4, ""))
        self.assertEqual(said["share"], ("ratio", 1.5, ""))
        self.assertEqual(said["cold"], ("temperature", -10, ""))
        self.assertAlmostEqual(said["hot"][1], 100, 9)
        self.assertEqual(said["rise"], ("temperatureChange", 10, ""))  # (18 / 1.8, not 18 degF as a place on the scale)
        self.assertEqual(said["yields"], ("stress", 40, "MPa"))

    def test_physics_without_factors(self):
        found = self.params(
            "param coat = 2 kg\nparam torque = 20 kgf-cm\nlet pull = coat * gravity\nlet power = 12 V * 2 A\n"
            "let run = 100 mm * 90 deg / 1 rad\nlet warm = 20 degC - absolute_zero\nlet rows = floor(70 mm / 20 mm)"
        )
        self.assertAlmostEqual(found["pull"]["value"], 2 * 9.80665, 9)  # N
        self.assertEqual(found["pull"]["kind"], "force")
        self.assertIn("coat", found["pull"]["formula"])
        self.assertAlmostEqual(found["torque"]["value"], 20 * 9.80665 * 10, 6)  # N mm
        self.assertAlmostEqual(found["run"]["value"], 100 * math.pi / 2, 9)
        self.assertAlmostEqual(found["warm"]["value"], 293.15, 9)
        self.assertEqual(found["rows"]["value"], 3)
        self.assertAlmostEqual(found["power"]["value"], 24000, 6)  # N mm/s

    def test_units_out_of_units(self):
        for text, value, dims in (
            ("8 mm/rev", 8 / 360, "mm/deg"), ("10 W/m2/K", 1e4 / 1e6, "W/mm2/K"), ("500 mm4", 500, "mm4"),
            ("23e-6 1/K", 23e-6, "1/K"), ("2200 mAh", 2.2 * 3600, "Ah"), ("7850 kg/m3", 0.00785, "g/mm3"),
        ):  # fmt: skip
            number, name = text.split(" ")
            unit = units.unit(name)
            self.assertAlmostEqual(unit.value(float(number)) / value, 1, 9, text)
            self.assertEqual(unit.dims, units.dims_of(dims), text)

    def test_what_does_not_add_up_is_said_at_its_line(self):
        for line, words in (
            ("let a = 4 mm + 0.4", ("length", "plain number", "unit")),
            ("h = hole(block.top, at: [4, 0], d: 5 mm)", ("length", "such as 5 mm")),
            ("h = hole(block.top, at: [4 mm, 0], d: 5)", ("length",)),
            ("let a = floor(70 mm)", ("floor", "plain number")),
            ("let a = 3 mm + 2 deg", ("length", "angle")),
            ("f = fillet(edges(block.top), 3 deg)", ("length",)),
            ("param a: count = 2.5", ("whole",)),
            ("param a: length = 4 deg", ("length",)),
        ):
            found = stops(read(line))
            self.assertEqual([n for n, _why in found[:1]], [5], line)
            for word in words:
                self.assertIn(word, found[0][1], line)

    def test_nothing_needs_no_unit(self):
        steps = read("h = hole(block.top, at: [0, -5 mm], d: 1/4 inch)")["parts"][0]["steps"]
        self.assertEqual((steps[-1]["at"], steps[-1]["d"]), ([[0, -5]], 6.35))

    def test_a_pitch_for_each_turn(self):
        text = "c = tube(along: helix(d: 14 mm, pitch: %s, turns: 3), d: 2 mm)"
        for pitch in ("6 mm", "6 mm/rev"):
            step = read(text % pitch)["parts"][0]["steps"][-1]
            self.assertEqual(step["along"]["helix"]["pitch"], 6, pitch)

    def test_version_2_stays_as_it_was(self):
        text = 'partdown 2\npart "T" {\n  param a: length = 5\n  sketch s on xy { r = rect(a + 0.4, 3) }\n  b = extrude(s, 4)\n}\n'
        result = plan.make(files.read({"t.part": text}))
        self.assertEqual(stops(result), [])
        self.assertEqual(result["parts"][0]["steps"][0]["shapes"][0]["width"]["value"], 5.4)

    def test_both_versions_in_one_design(self):
        old = 'partdown 2\npart "Old" {\n  param long: length = 40\n  sketch s on xy { r = rect(long, 9) }\n  b = extrude(s, 4)\n  frame o = place(origin: [0, 0, 0], z: [0, 0, 1])\n}\n'
        new = old.replace("partdown 2", "partdown 3").replace("long: length = 40", "long = 40 mm").replace(", 9)", ", 9 mm)")
        new = new.replace("(s, 4)", "(s, 4 mm)")
        main = (
            'partdown 3\nassembly "Both" {\n  use a = part("old.part", long: 2 inch)\n  use b = part("new.part", long: 2 inch)\n'
            "  joint j = fixed(a.o, b.o)\n}\n"
        )
        result = plan.make(files.read({"m.asm": main, "old.part": old, "new.part": new}))
        self.assertEqual(result["findings"], [])
        self.assertEqual([p["params"][0]["value"] for p in result["parts"]], [50.8, 50.8])
        wrong = plan.make(files.read({"m.asm": main.replace("2 inch)\n  joint", "30 deg)\n  joint"), "old.part": old, "new.part": new}))
        self.assertIn("angle", stops(wrong)[0][1])

    def test_joints(self):
        part = 'partdown 3\npart "P" {\n  sketch s on xy { r = rect(9 mm, 9 mm) }\n  b = extrude(s, 4 mm)\n  frame o = place(origin: [0, 0, 0], z: [0, 0, 1])\n}\n'
        main = (
            'partdown 3\nassembly "J" {\n  use a = part("p.part")\n  use b = part("p.part")\n  use c = part("p.part")\n'
            "  joint turn = revolute(a.o, b.o, limit: 0..90 deg, at: 20 deg)\n  joint slide = prismatic(a.o, c.o, %s)\n}\n"
        )
        for words, key, value in (
            ("limit: 0..2 inch", "limits", {"z": [0, 50.8]}),
            ("follows: turn, ratio: 0.5 mm/deg", "per_turn", 180),
            ("follows: turn, per_turn: 8 mm", "per_turn", 8),
        ):
            result = plan.make(files.read({"m.asm": main % words, "p.part": part}))
            self.assertEqual(result["findings"], [], words)
            self.assertEqual(result["assemblies"][-1]["joints"][-1][key], value, words)


class Curves(unittest.TestCase):
    def rows(self, path):
        result = read("sketch s on xy { a = %s }\nb = extrude(s, 5 mm)" % path)
        self.assertEqual(stops(result), [])
        self.assertTrue(any("smooth" in f["reason"] for f in result["findings"]))  # (what is a guess is said)
        return shapes.rows(result["parts"][0]["steps"][-2]["shapes"][0])

    def test_a_spline_goes_on_as_the_curve_beside_it_runs(self):
        line, arc, spline, _back = self.rows(
            "path([0, 0], line([20 mm, 0]), arc([20 mm, 10 mm], radius: 5 mm, way: ccw), spline([[10 mm, 14 mm], [0, 9 mm]], smooth: start))"
        )
        self.assertEqual(shapes.way(line[0], 1), (1.0, 0.0))
        self.assertAlmostEqual(shapes.way(arc[0], 1)[0], -1.0, 9)  # (half a turn: back the other way)
        self.assertAlmostEqual(shapes.way(spline[0], 0)[0], -1.0, 9)
        self.assertAlmostEqual(shapes.way(spline[0], 0)[1], 0.0, 9)
        self.assertEqual((spline[0].b, spline[-1].b), ((10.0, 14.0), (0.0, 9.0)))  # (it still runs through its points)

    def test_both_ends_and_one_point_between(self):
        first, spline, last = self.rows("path([0, 0], line([30 mm, 0]), spline([[30 mm, 20 mm]], smooth: both), line([0, 20 mm]))")[:3]
        (cubic,) = spline
        self.assertAlmostEqual(shapes.way(cubic, 0)[0], 1.0, 9)
        self.assertAlmostEqual(shapes.way(cubic, 1)[0], -1.0, 9)
        # as fast as without: a cubic whose handles are a third of the 20 mm between its ends
        self.assertAlmostEqual(cubic.poles[1][0] - 30.0, 20.0 / 3.0, 9)
        del first, last

    def test_it_changes_nothing_where_the_curve_runs_that_way_already(self):
        points = [(0.0, 0.0), (10.0, 6.0), (25.0, 4.0), (32.0, -3.0)]
        _u, free = shapes.slopes(points)
        _u, told = shapes.slopes(points, ends=(tuple(free[0]), None))
        for a, b in zip(free, told):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, 9)

    def test_the_first_piece_follows_the_line_that_closes_the_path(self):
        spline = self.rows("path([0, 0], spline([[10 mm, 5 mm], [20 mm, 0]], smooth: start), line([20 mm, -10 mm]), line([0, -10 mm]))")[0]
        self.assertAlmostEqual(shapes.way(spline[0], 0)[1], 1.0, 9)

    def test_two_that_wait_for_each_other_are_said(self):
        found = stops(read(
            "sketch s on xy { a = path([0, 0], spline([[10 mm, 3 mm], [20 mm, 0]], smooth: end), spline([[10 mm, 12 mm], [0, 10 mm]], smooth: start)) }"
        ))  # fmt: skip
        self.assertEqual(found[0][0], 5)
        self.assertIn("follow each other", found[0][1])

    def test_a_stroke(self):
        rows = self.rows("stroke([0, 0], line([20 mm, 0]), spline([[30 mm, 4 mm], [40 mm, 0]], smooth: start), width: 2 mm)")
        self.assertAlmostEqual(shapes.way(rows[1][0], 0)[0], 1.0, 9)


class Places(unittest.TestCase):
    def test_a_hole_on_a_place_of_its_own(self):
        result = read(
            "h = hole(place(origin: [0, 0, 25 mm], z: [0, 0, 1], x: [1, 0, 0]), at: [[4 mm, 5 mm], [-4 mm, 5 mm]], d: 3 mm)\n"
            "k = hole(axis(h, at: block.top), at: [0, 0], d: 8 mm, depth: 2 mm)\n"
            "sketch s on place(origin: [0, 0, 9 mm], z: [1, 1, 0]) { c = circle(d: 5 mm) }\np = extrude(s, 60 mm)"
        )
        self.assertEqual(result["findings"], [])
        steps = {s["id"]: s for s in result["parts"][0]["steps"]}
        self.assertEqual(steps[steps["h"]["frame"]]["place"]["origin"], [0, 0, 25])
        self.assertEqual(steps[steps["k"]["frame"]]["axis"], ["h"])
        self.assertEqual(steps[steps["s"]["plane"]["frame"]]["place"]["z"], [1, 1, 0])
        order = [s["id"] for s in result["parts"][0]["steps"]]
        self.assertLess(order.index(steps["h"]["frame"]), order.index("h"))
        self.assertEqual(len({s["key"] for s in result["parts"][0]["steps"]}), len(order))

    def test_a_named_frame(self):
        result = read("frame side = place(origin: [35 mm, 0, 7 mm], z: [1, 0, 0])\nh = hole(side, at: [0, 0], d: 5 mm, depth: 14 mm)")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["parts"][0]["steps"][-1]["frame"], "side")

    def test_a_place_that_is_wrong_is_said_at_its_line(self):
        found = stops(read("h = hole(place(origin: [0, 0, 9 mm], z: [0, 0, 0]), at: [0, 0], d: 3 mm)"))
        self.assertEqual(found[0][0], 5)


class Lists(unittest.TestCase):
    def spots(self, words):
        result = read("h = hole(block.top, at: spread(rect(20.5 mm, 20.5 mm), %s), d: 2 mm)" % words)
        self.assertEqual(stops(result), [])
        return result["parts"][0]["steps"][-1]["at"]

    def test_a_staggered_grid(self):
        found = self.spots("step: 10 mm, stagger: true")
        high = 10 * math.sqrt(3) / 2  # (each point has its neighbours at 10 mm)
        wanted = [[x, -high] for x in (-5, 5)] + [[x, 0] for x in (-10, 0, 10)] + [[x, high] for x in (-5, 5)]
        self.assertEqual(len(found), len(wanted))
        for a, b in zip(found, wanted):
            self.assertLess(math.dist(a, b), 1e-9)
        self.assertEqual(self.spots("step: [10 mm, 9 mm], stagger: true")[0], [-5, -9])

    def test_points_moved_about_by_chance_are_said(self):
        found = stops(read("h = hole(block.top, at: spread(rect(20 mm, 20 mm), step: 9 mm, jitter: 1 mm), d: 2 mm)"))
        self.assertEqual(found[0][0], 5)
        self.assertIn("jitter", found[0][1])

    def test_mirror_images_across_a_plane(self):
        steps = read("let p = mirrored([[10 mm, 5 mm, 18 mm]], across: yz(4 mm))\nh = hole(block.top, at: p, d: 3 mm)")["parts"][0]["steps"]
        self.assertEqual(steps[-1]["at"], [[10, 5, 18], [-2, 5, 18]])


class Sayings(unittest.TestCase):
    def test_how_a_part_is_made_stops_nothing(self):
        result = read(
            'made by print(walls: 4, infill: 60, layer: 0.12 mm)\nor made by print(process: "SLS"), material "PA12"\n'
            'or made by cut, material "Cork" (density: 200 kg/m3), warning "It crumbles"\n'
            'designation "Bar {long:mm} mm, {long:inch} in"\nparam long = 2 inch\nmaterial "Cork" (density: 200 kg/m3)'
        )
        self.assertEqual([f["level"] for f in result["findings"]], ["note"])
        self.assertIn("made by", result["findings"][0]["reason"])
        part = result["parts"][0]
        self.assertEqual(part["designation"], "Bar 50.8 mm, 2 in")
        self.assertAlmostEqual(part["material"]["density"], 0.0002, 12)  # g/mm3


if __name__ == "__main__":
    unittest.main()
