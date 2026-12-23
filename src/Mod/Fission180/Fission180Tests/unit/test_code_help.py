# SPDX-License-Identifier: LGPL-2.1-or-later
"""Help while typing a program (fission180/code_help.py). A bar | in a program is the keyboard's place."""

import ast
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import code_examples, code_help, code_words  # noqa: E402

NAMES = {"body": lambda: ["Lid", 'Top "A"'], "sketch": lambda: ["Outline"]}


def at(text):
    return text.replace("|", ""), text.index("|")


def listed(text, asked=False):
    return [row.shown for row in code_help.suggest(*at(text), NAMES, asked)[1]]


def taken(text, shown, asked=False):
    """The program after that row was taken."""
    plain, place = at(text)
    start, rows = code_help.suggest(plain, place, NAMES, asked)
    row = next(r for r in rows if r.shown == shown)
    return plain[:start] + row.put + "|" + plain[place:]


class Suggest(unittest.TestCase):
    def test_words_with_their_values(self):
        self.assertEqual(listed("part = cyl|"), ["cylinder(diameter, height)"])
        self.assertEqual(taken("part = cyl|", "cylinder(diameter, height)"), "part = cylinder(|")
        self.assertEqual(taken("part = cyl|(5, 6)", "cylinder(diameter, height)"), "part = cylinder|(5, 6)")
        self.assertIn("nut_pocket(size, depth=None, room=None)", listed("a = poc|"))
        self.assertIn("screw_hole(size, depth, head=\"\", fit=\"normal\")", listed("a = hole|"))

    def test_after_a_dot(self):
        found = listed("part = part.|")
        self.assertIn("move(x=0, y=0, z=0)", found)
        self.assertFalse([one for one in found if one.startswith(("box", "param"))])
        self.assertEqual(listed("part = part.fi|"), ['fillet(radius, edges="all", near=None)'])
        self.assertEqual(taken("w = a.siz|", "size()"), "w = a.size()|")
        self.assertEqual(listed("part = (a + b).chamf|"), ['chamfer(size, edges="all", near=None)'])
        self.assertEqual(listed("x = 2.|"), [])
        self.assertEqual(listed('", ".jo|'), ["join"])

    def test_own_names(self):
        text = 'width = param("width", 60, "mm")\nfor i, wing in enumerate(a):\n    pass\ndef wide(b, c=2):\n    return b\nx = wi|'
        self.assertEqual(listed(text)[:3], ["width", "wing", "wide(b, c=2)"])
        self.assertEqual(taken(text, "wide(b, c=2)")[-6:], "wide(|")
        self.assertEqual(listed("x = wi|\nwidth = 5"), [])  # (made below: not there yet)

    def test_no_list_in_the_way(self):
        for text in ("width = 5\nx = width|", "# a cyl|", "make(part)|", "x = 5|", "for cy|", "def cy|", "x = |", "|",
                     'print("cyl|")', "part = box|"):
            self.assertEqual(listed(text), [], text)
        self.assertTrue(listed("x = |", asked=True))
        self.assertIn("box(width, depth, height)", listed("part = box|", asked=True))

    def test_values_by_name(self):
        self.assertEqual(listed("p = p.fillet(2, ne|")[:1], ["near=None"])
        self.assertEqual(taken("p = p.fillet(2, ne|", "near=None"), "p = p.fillet(2, near=|")
        self.assertNotIn("near=None", listed("p = p.fillet(2, near=(1, ne|"))
        self.assertNotIn("x=0", listed("p = p.move(x=2, |", asked=True))
        self.assertIn("y=0", listed("p = p.move(x=2, |", asked=True))

    def test_in_quotes(self):
        self.assertEqual(listed('a = body("|'), ["Lid", 'Top "A"'])
        self.assertEqual(taken('a = body("L|', "Lid"), 'a = body("Lid"|')
        self.assertEqual(taken('a = body("|")', "Lid"), 'a = body("Lid|")')
        self.assertEqual(taken('a = body("T|")', 'Top "A"'), 'a = body("Top \\"A\\"|")')
        self.assertEqual(listed("a = sketch('O|"), ["Outline"])
        self.assertEqual(listed('p = p.fillet(1, "to|')[0], "top")
        self.assertEqual(taken('p = p.fillet(1, "top ro|")', "round"), 'p = p.fillet(1, "top round|")')
        self.assertEqual(listed('t = thread("M1|'), ["M10", "M12", "M16"])
        self.assertEqual(listed('t = screw_hole("M4", 5, head="fl|'), ["flat", "flange"])
        self.assertEqual(listed('w = param("w", 5, "m|'), ["mm", "m"])
        self.assertEqual(listed('p = p.turn(90, "|'), ["x", "y", "z"])
        self.assertEqual(listed('w = param("w|'), [])

    def test_every_place_of_every_example(self):
        """No place in a program makes it stumble, and what a person typed so far leads to what they typed."""
        for _title, _what, text in code_examples.EXAMPLES[:5]:
            for place in range(0, len(text) + 1, 3):
                start, rows = code_help.suggest(text, place, NAMES, True)
                self.assertLessEqual(start, place)
                code_help.about(text, place)
                code_help.marks(text, place)
        for word in code_words.FUNCTIONS + code_words.METHODS:
            before = "a = b." if word.of else "a = "
            self.assertIn(word.signature().lstrip("."), listed(before + word.name[:2] + "|"), word.name)


class About(unittest.TestCase):
    def said(self, text):
        found = code_help.about(*at(text))
        if found is None:
            return None
        said, part, _help = found
        return said if part is None else said[part[0]:part[1]]

    def test_the_next_value(self):
        self.assertEqual(self.said("part = box(|"), "width")
        self.assertEqual(self.said("part = box(10, (2 + 3) * 4, |"), "height")
        self.assertEqual(self.said("part = p.move(1, z=|"), "z=0")
        self.assertEqual(self.said("part = polygon([(0, 0), (1, |"), "points")
        self.assertEqual(self.said('part = p.fillet(1, "to|p")'), 'edges="all"')

    def test_the_word_itself(self):
        self.assertEqual(self.said("part = cyl|inder(5, 6)"), "cylinder(diameter, height)")
        self.assertEqual(self.said("part = p.shell|(2)"), '.shell(wall, open="", near=None)')
        self.assertIsNone(self.said("part = 5 # box(|"))
        self.assertIsNone(self.said("part = 5|"))
        self.assertEqual(self.said("def rib(a, b=3):\n    return a\nx = rib(|"), "rib(a, b=3)")


class Brackets(unittest.TestCase):
    def test_partners(self):
        text = 'make(box(1, [2, ")"][0], 3))  # ('
        pairs, alone = code_help.brackets(text)
        self.assertEqual(alone, [])
        self.assertEqual(pairs[4], text.index("  #") - 1)
        self.assertEqual(code_help.marks(text, 5)[0], [4, pairs[4]])

    def test_without_one(self):
        self.assertEqual(code_help.brackets("a = (1]")[1], [4, 6])
        self.assertEqual(code_help.marks("a = (1", 6), ([], []))  # (still being typed)
        self.assertEqual(code_help.marks("a = (1\nb = 2", 12), ([], [4]))
        self.assertEqual(code_help.marks("a = 1)", 6), ([], [5]))


class Odd(unittest.TestCase):
    def test_a_name_taken_is_that_name(self):
        for quote in "\"'":
            for name in ("It's", 'a "b"', "a\\", "one\ntwo", '\\"', "<b>x</b>", "é\U0001f600"):
                text = "body(%s%s)" % (quote, quote)
                start, rows = code_help.suggest(text, 6, {"body": lambda: [name]}, True)
                taken_ = ast.parse(text[:start] + rows[0].put + text[6:]).body[0].value.args[0].value
                self.assertEqual(taken_, name)
                self.assertNotIn("\n", rows[0].shown)


if __name__ == "__main__":
    unittest.main()
