# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reading Partdown text: words, statements, numbers, units, formulas, and what a stranger's file
may not do to the reader (fission180.partdown text, grammar, values)."""

import math
import time
import unittest

from fission180.partdown import grammar, plan, text, values


def part(body, name="peg.part", more=None):
    """The plan of one made-up part with these lines."""
    files = {name: 'partdown 2\npart "Peg" {\n%s\n}\n' % body}
    files.update(more or {})
    return plan.make(files, name)


def param(result, name):
    return next(p for p in result["parts"][-1]["params"] if p["id"] == name)


def worth(formula, *lines):
    """The value of a let with this formula."""
    result = part("\n".join(lines + ("let wanted = %s" % formula,)))
    if result["findings"]:
        raise AssertionError(result["findings"][0]["reason"])
    return param(result, "wanted")["value"]


class Words(unittest.TestCase):
    def test_the_first_line_says_the_version(self):
        self.assertEqual(text.version('partdown 2\npart "A" {}'), "2")
        self.assertEqual(text.version("\ufeff// A note\n\n  partdown 3 \n"), "3")
        self.assertIsNone(text.version("solid cube\nfacet normal 0 0 1"))
        self.assertIsNone(text.version(""))

    def test_another_version_is_refused_in_plain_words(self):
        file = grammar.parse("a.part", 'partdown 1\npart "A" {\n}\n')
        self.assertIsNotNone(file.error)
        self.assertIn("1", file.error.reason)
        self.assertIn("2", file.error.reason)

    def test_words_that_are_near(self):
        self.assertEqual(text.near("chamfr", ["extrude", "chamfer", "cut"]), "chamfer")
        self.assertIsNone(text.near("zebra", ["extrude", "chamfer", "cut"]))

    def test_notes_above_a_line_belong_to_it(self):
        file = grammar.parse(
            "a.part",
            'partdown 2\n// The whole thing.\npart "A" {\n// one\n// two\nlet a = 1\n\n// far away\n\nlet b = 2 // beside\n}',
        )
        self.assertEqual(file.note, "The whole thing.")
        self.assertEqual(file.statements[0].note, "one\ntwo")
        self.assertEqual([s.line for s in file.statements], [6, 10])

    def test_a_note_above_a_sketch_is_not_the_note_of_its_shapes(self):
        result = part("// Where it stands.\nsketch s on xy { a = circle(d: 3) }")
        sketch = result["parts"][0]["steps"][0]
        self.assertEqual((sketch["note"], sketch["shapes"][0].get("note")), ("Where it stands.", None))

    def test_a_statement_goes_on_inside_brackets(self):
        file = grammar.parse("a.part", 'partdown 2\npart "A" {\nlet a = [\n  1,\n  2\n]\nlet b = 3\n}')
        self.assertIsNone(file.error)
        self.assertEqual([(s.name, s.line, s.error) for s in file.statements], [("a", 3, None), ("b", 7, None)])

    def test_a_missing_bracket_costs_one_line_only(self):
        result = part("let a = max(1, 2\nlet b = 3\nlet c = a + 1")
        reasons = [(f["line"], f["level"]) for f in result["findings"]]
        self.assertIn((3, "stop"), reasons)
        self.assertEqual(param(result, "b")["value"], 3)

    def test_a_line_that_is_switched_off(self):
        result = part("sketch s on xy { a = rect(4, 5) }\nblock = extrude(s, 2)\n//off soft = fillet(edges(block.top), 1)")
        step = result["parts"][0]["steps"][-1]
        self.assertTrue(step["off"])
        self.assertEqual((step["op"], step["size"]), ("fillet", 1))
        self.assertIsNone(result["parts"][0]["stop_at"])


class Numbers(unittest.TestCase):
    def test_arithmetic(self):
        self.assertEqual(worth("2 + 3 * 4 - 6 / 4"), 12.5)
        self.assertEqual(worth("-(2 - 5) * 2"), 6)
        self.assertEqual(worth("min(4, 2, 9) + max(1, 3)"), 5)
        self.assertAlmostEqual(worth("sin(30 deg) + cos(60 deg)"), 1.0, 12)
        self.assertAlmostEqual(worth("atan2(1, 1) / 1 deg"), 45.0, 12)
        self.assertEqual(worth("floor(2.7) + ceil(2.1) + round(2.5)"), 8)
        self.assertEqual(worth("[4, 5, 6][1]"), 5)

    def test_units_are_converted_as_they_are_read(self):
        self.assertEqual(worth("5/8 inch"), 15.875)
        self.assertEqual(worth("2 cm + 1"), 21)
        self.assertAlmostEqual(worth("0.5 m"), 500)
        self.assertAlmostEqual(worth("cos(0.5 rad)"), math.cos(0.5), 12)

    def test_an_unknown_unit_names_the_near_one(self):
        result = part("let a = 3 inc")
        self.assertEqual(result["findings"][0]["level"], "stop")
        self.assertIn("inc", result["findings"][0]["reason"])

    def test_a_param_has_a_kind_a_range_and_a_label(self):
        result = part('param wide: length = 1 inch in 0.5..2 inch "Width"\nparam tilt: angle = 12 in 0..45')
        wide, tilt = result["parts"][0]["params"]
        self.assertEqual((wide["value"], wide["min"], wide["max"], wide["label"]), (25.4, 12.7, 50.8, "Width"))
        self.assertEqual((tilt["value"], tilt["unit"], tilt["max"]), (12, "deg", 45))

    def test_a_count_is_whole(self):
        self.assertIn("whole", part("param n: count = 2.5")["findings"][0]["reason"])

    def test_outside_its_own_range_is_told_and_built(self):
        result = part("param a: length = 9 in 1..5")
        self.assertEqual([f["level"] for f in result["findings"]], ["note"])
        self.assertEqual(param(result, "a")["value"], 9)

    def test_formulas_stay_formulas(self):
        result = part("param a: length = 8\nparam n: count = 3\nlet b = 30 - a\nlet c = b / n")
        self.assertEqual(param(result, "b")["formula"], "30 - a")
        self.assertEqual((param(result, "c")["formula"], param(result, "c")["let"]), ("b / n", True))
        self.assertAlmostEqual(param(result, "c")["value"], 22 / 3.0, 12)

    def test_the_kind_of_a_let_is_told_from_what_it_is_made_of(self):
        result = part(
            "param a: length = 8\nparam tilt: angle = 20\nlet far = a * 2\nlet part_of = a / far\n"
            "let half_tilt = tilt / 2\nlet across = a * a"
        )
        kinds = {p["id"]: p["kind"] for p in result["parts"][0]["params"]}
        self.assertEqual(
            (kinds["far"], kinds["part_of"], kinds["half_tilt"], kinds["across"]),
            ("length", "ratio", "angle", "area"),
        )

    def test_a_length_plus_an_angle_is_refused(self):
        self.assertEqual(part("let a = 3 + 20 deg")["findings"][0]["level"], "stop")

    def test_division_by_nothing(self):
        for formula in ("1 / 0", "sqrt(-1)", "asin(2)", "1e300 * 1e300"):
            self.assertEqual(part("let a = %s" % formula)["findings"][0]["level"], "stop", formula)


class ForFission(unittest.TestCase):
    """The same formulas as Fission's parameters take them: with units."""

    def say(self, formula, unit="mm", **units):
        value = {"value": 1.0, "formula": formula}
        return values.expression(value, unit, {n: "p_" + n for n in units}, units)

    def test_units_are_put_in(self):
        self.assertEqual(self.say("30 - a", a="mm"), "30 mm - p_a")
        self.assertEqual(self.say("a / 2", a="mm"), "p_a / 2")
        self.assertEqual(self.say("a * b / 10", a="mm", b="mm"), "p_a * p_b / 10 / (1 mm)")

    def test_a_plain_number_stays_one(self):
        self.assertIsNone(values.formula(4))
        self.assertEqual(values.number({"value": 4, "formula": "a"}), 4)


class Hostile(unittest.TestCase):
    """Each is answered at once and with a sentence."""

    def quick(self, body, **more):
        start = time.monotonic()
        result = part(body, **more)
        self.assertLess(time.monotonic() - start, 30.0)  # (seconds: a slow machine; 2 here)
        self.assertTrue(result["findings"], body[:60])
        self.assertTrue(all(f["reason"] for f in result["findings"]))
        return result

    def test_deep_nesting(self):
        self.quick("let a = " + "(" * 20000 + "1" + ")" * 20000)
        self.quick("let a = " + "[" * 5000 + "]" * 5000)
        self.quick("let a = " + "-" * 50000 + "1")
        self.quick("let a = " + "max(" * 3000 + "1" + ")" * 3000)

    def test_a_count_without_end(self):
        self.quick("sketch s on xy { a = spin(circle(d: 1, center: [5, 0]), count: 1e9) }")
        self.quick("let a = row(from: [0, 0], to: [1, 0], count: 1e9)")
        self.quick("let a = grid(center: [0, 0], count: [60000, 60000], step: [1, 1])")

    def test_plots_in_plots(self):
        body = "0"
        for name in "abcdefg":
            body = "plot(%s, from: 0, to: 1, count: 900, at: %s)" % (name, body)
        self.quick("let x = " + body)

    def test_formulas_that_double_each_time(self):
        lines = ["let f0 = formula(x, is: x + x)"]
        lines += ["let f%d = formula(x, is: f%d(x) + f%d(x))" % (i, i - 1, i - 1) for i in range(1, 60)]
        self.quick("\n".join(lines + ["let boom = f59(1)"]))
        doubled = ["let a0 = [1, 1]"] + ["let a%d = [a%d, a%d]" % (i, i - 1, i - 1) for i in range(1, 40)]
        self.quick("\n".join(doubled + ["let b = scaled(a39, by: 2)"]))

    def test_a_formula_that_calls_itself(self):
        self.quick("let f = formula(x, is: f(x))\nlet a = f(1)")

    def test_long_formulas(self):
        self.quick("\n".join(["param a: length = 1", "let b0 = a"] + ["let b = " + "+".join(["a"] * 300000)]))

    def test_strange_bytes(self):
        self.quick("let a = 1\0")
        self.quick('let a = "never closed')
        self.quick("let \u0430 = 1")  # (a letter of another alphabet that looks like an a)

    def test_the_text_is_never_run(self):
        for said in ("__import__('os')", "().__class__", 'open("x")', "exec(1)", "a.__dict__"):
            result = part("param a: length = 1\nlet b = %s" % said)
            self.assertIn(result["findings"][0]["level"], ("stop", "refused"), said)

    def test_a_formula_that_doubles_in_one_line(self):
        nested = "f(" * 40 + "a" + ")" * 40
        self.quick("param a: length = 1\nlet f = formula(x, is: x + x)\nlet b = %s" % nested)

    def test_the_work_is_counted_over_all_files(self):
        more = {}
        for i in range(40):
            use = "" if i == 39 else 'use u = part("p%d.part")\n' % (i + 1)
            slow = "let a = plot(t, from: 2, to: 6, count: 5000, at: [t * t, 1, t])\n"
            more["p%d.part" % i] = 'partdown 2\npart "P" {\n%s%s}\n' % (use, slow)
        self.quick('use u = part("p0.part")', more=more)


if __name__ == "__main__":
    unittest.main()
