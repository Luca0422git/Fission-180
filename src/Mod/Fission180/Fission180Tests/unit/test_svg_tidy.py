# SPDX-License-Identifier: LGPL-2.1-or-later
"""svg_tidy: an SVG put right before FreeCAD reads it (the sizes of what comes in are checked in
FreeCAD by Fission180Tests/headless/insert_svg_check.py)."""

import unittest

from fission180 import svg_tidy

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm" viewBox="0 0 10 10">'


def tidied(body, head=HEAD):
    out = svg_tidy.tidy((head + body + "</svg>").encode("utf-8"))
    return None if out is None else out.decode("utf-8")


class SvgTidy(unittest.TestCase):
    def test_a_file_that_is_fine_is_left_alone(self):
        for body in (
            '<rect width="4" height="2" rx="1"/>',
            '<defs><linearGradient id="a"/></defs><path d="M0 0 a2 2 0 0 1 4 0"/>',
            '<metadata/><!-- a comment --><g><circle r="3"/></g>',
        ):
            self.assertIsNone(tidied(body), body)

    def test_arc_flags_written_together(self):
        self.assertEqual(svg_tidy.path_apart("M1 5a2 2 0 014 0"), "M 1 5 a 2 2 0 0 1 4 0")
        self.assertEqual(svg_tidy.path_apart("M0 0A5 5 0 10.5.5z"), "M 0 0 A 5 5 0 1 0 .5 .5 z")
        self.assertEqual(
            svg_tidy.path_apart("M0 0a1 1 0 013-3 1 1 0 102 2"),
            "M 0 0 a 1 1 0 0 1 3 -3 1 1 0 1 0 2 2",
        )
        for fine in ("M0 0L5 5", "M0 0A5 5 0 0 1 3 3", "M0,0a5,5,0,0,1,3,3", "M0 0A5 5 0 7 1 3 3"):
            self.assertIsNone(svg_tidy.path_apart(fine), fine)

    def test_what_is_never_drawn_goes(self):
        for name in ("clipPath", "mask", "pattern", "marker", "symbol"):
            out = tidied(
                '<%s id="a"><rect width="9" height="9"/></%s><circle r="1"/>' % (name, name)
            )
            self.assertNotIn("<rect", out)
            self.assertIn("<circle", out)

    def test_what_is_used_keeps_the_looks_of_its_use(self):
        for name in ("symbol", "g"):
            out = tidied('<%s id="a" stroke="red"><path d="M0 0h9v9"/></%s><use href="#a" x="2" fill="none"/>' % (name, name))
            self.assertIn('<g fill="none"><g transform="translate(2.0,0.0)">', out)
            self.assertIn('stroke="red"', out)

    def test_a_file_that_uses_itself_ends(self):
        out = tidied('<g id="g"><use href="#g"/><circle r="1"/></g>')
        self.assertEqual(out.count("<circle"), 1)
        links = ['<g id="a0"><circle r="1"/></g>']
        for i in range(1, 25):  # each twice the one before: 16 million circles
            links.append('<g id="a%d"><use href="#a%d"/><use href="#a%d"/></g>' % (i, i - 1, i - 1))
        with self.assertRaises(svg_tidy.TooMuch):
            tidied("".join(links))

    def test_names_and_texts_stay_whole(self):
        out = tidied('<a><text id="x&amp;y">1 &lt; 2 \u00e9</text></a>')
        self.assertIn('id="x&amp;y"', out)
        self.assertIn("1 &lt; 2 \u00e9", out)

    def test_fit(self):
        self.assertEqual(svg_tidy.fit((0, 0, 10, 10), (40, 20)), (2, 2, 10, 0))
        self.assertEqual(svg_tidy.fit((0, 0, 10, 10), (40, 20), "none"), (4, 2, 0, 0))
        self.assertEqual(svg_tidy.fit((5, 0, 10, 10), (40, 20), "xMinYMin slice"), (4, 4, -20, 0))


if __name__ == "__main__":
    unittest.main()
