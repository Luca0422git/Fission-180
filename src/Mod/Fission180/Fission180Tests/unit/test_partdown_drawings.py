# SPDX-License-Identifier: LGPL-2.1-or-later
"""What import() of an SVG or DXF in a Partdown sketch reads, tells and refuses (no FreeCAD: drawings whose curves do not
meet; those that do: Fission180Tests/headless/partdown_drawings_check.py)."""

import math
import os
import tempfile
import unittest
import zipfile

from fission180.partdown import drawn, files, intake, plan, shapes, svg_colors, svg_shapes

SHEET = 'width="60mm" height="40mm" viewBox="0 0 60 40"'
PAGE = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"%s %s>%s</svg>'
INK = ' xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"'
PART = 'partdown 2\npart "A" {\nparam w: length = 20\nsketch s on xy {\na = %s\n}\nbody = extrude(s, 5)\n}\n'
SQUARE = '<path d="M0 0h10v10h-10z"%s/>'


def svg(inside, sheet=SHEET):
    return PAGE % (INK, sheet, inside)


def dxf(entities, head=""):
    return "0\nSECTION\n2\nHEADER\n%s0\nENDSEC\n0\nSECTION\n2\nENTITIES\n%s0\nENDSEC\n0\nEOF\n" % (head, entities)


def line(x0, y0, x1, y1):
    return "0\nLINE\n8\n0\n10\n%s\n20\n%s\n11\n%s\n21\n%s\n" % (x0, y0, x1, y1)


def planned(call, **along):
    """(the sketch or None, what is told, what is refused)"""
    texts = {name.replace("_", "."): text for name, text in along.items()}
    result = plan.make(files.read(dict(texts, **{"a.part": PART % call})))
    notes = [f["reason"] for f in result["findings"] if f["level"] == "note"]
    stops = [f for f in result["findings"] if f["level"] != "note"]
    steps = [s for s in result["parts"][0]["steps"] if s["op"] == "sketch"]
    return steps[0] if steps and not stops else None, " ".join(notes), stops


class Case(unittest.TestCase):
    def area(self, call, wanted, box=None, **along):
        step, told, stops = planned(call, **along)
        self.assertEqual(stops, [])
        self.assertAlmostEqual(shapes.area(step), wanted, places=3)
        if box is not None:
            for got, want in zip(shapes.area_of(step).box(), box):
                self.assertAlmostEqual(got, want, places=6)
        return told

    def stops(self, call, why, **along):
        _step, _told, stops = planned(call, **along)
        self.assertTrue(stops, call)
        self.assertRegex(stops[0]["reason"], why)
        self.assertEqual((stops[0]["file"], stops[0]["line"]), ("a.part", 5))


class Places(Case):
    def test_the_page_stands_on_the_origin(self):
        self.area('import("x.svg")', 100, (0, 30, 10, 40), x_svg=svg(SQUARE % ""))
        self.area('import("x.svg")', 25, (0, 45, 5, 50), x_svg=svg(SQUARE % "", 'width="30mm" height="50mm" viewBox="0 0 60 100"'))
        self.area('import("x.svg")', 6.4516, (0, 0, 2.54, 2.54), x_svg=svg(SQUARE % "", 'width="1in" height=".1in" viewBox="0 0 100 10"'))
        # (the drawing keeps its form, in the middle of a page of another form)
        self.area('import("x.svg")', 100, (10, 0, 20, 10), x_svg=svg(SQUARE % "", 'width="30mm" height="10mm" viewBox="0 0 10 10"'))

    def test_size_and_middle(self):
        told = svg('<path d="M10 10h20v10h-20z"/>')
        self.area('import("x.svg", width: w)', 200, (10, 20, 30, 30), x_svg=told)
        self.area('import("x.svg", width: w / 2, at: [1, 2])', 50, (-4, -0.5, 6, 4.5), x_svg=told)
        self.area('import("x.svg", height: 5, at: [0, 0])', 50, (-5, -2.5, 5, 2.5), x_svg=told)
        self.area('import("x.svg", scale: 2)', 800, (20, 40, 60, 60), x_svg=told)
        self.stops('import("x.svg", width: 3, height: 3)', "one of width:, height: and scale:", x_svg=told)
        self.stops('import("x.svg", scale: 0)', "larger than 0", x_svg=told)

    def test_a_file_without_a_size(self):
        told = self.area('import("x.svg")', 100 * svg_shapes.PIXEL**2, x_svg=svg(SQUARE % "", 'viewBox="0 0 60 40"'))
        self.assertIn("1/96 inch", told)
        self.assertNotIn("1/96", self.area('import("x.svg", width: 10)', 100, x_svg=svg(SQUARE % "", 'viewBox="0 0 60 40"')))
        self.stops('import("x.svg")', "how large its page is", x_svg=svg(SQUARE % "", ""))
        self.area('import("x.svg", width: 10, at: [0, 0])', 100, (-5, -5, 5, 5), x_svg=svg(SQUARE % "", ""))

    def test_a_dxf_and_its_unit(self):
        box = line(5, 5, 15, 5) + line(15, 5, 15, 25) + line(15, 25, 5, 25) + line(5, 25, 5, 5)
        self.assertIn("unit", self.area('import("x.dxf")', 200, (5, 5, 15, 25), x_dxf=dxf(box)))
        told = self.area('import("x.dxf")', 20000, (50, 50, 150, 250), x_dxf=dxf(box, "9\n$INSUNITS\n70\n5\n"))
        self.assertNotIn("unit", told)


class Looks(Case):
    def test_fills_that_are_handed_on(self):
        whole = '<g fill="none">%s<g fill="#f00">%s</g></g>' % (SQUARE % ' stroke="blue"', '<circle cx="30" cy="20" r="5"/>')
        told = self.area('import("x.svg")', 25 * math.pi, x_svg=svg(whole))
        self.assertIn("1 line without a fill", told)
        self.assertIn("#ff0000", told)

    def test_a_used_symbol_keeps_its_looks(self):
        used = '<symbol id="s" viewBox="0 0 10 10" fill="none" stroke="red">%s</symbol><use xlink:href="#s" width="10" height="10"/>'
        self.assertIn("closed line", self.area('import("x.svg")', 100, x_svg=svg(used % (SQUARE % ""))))
        red = '<defs>%s</defs><use xlink:href="#q" fill="red"/>' % (SQUARE % ' id="q"')
        self.area('import("x.svg", color: "red")', 100, x_svg=svg(red))

    def test_style_sheets(self):
        sheet = "<style>%s</style>" + '<g class="a"><path id="q" class="b c" d="M0 0h10v10h-10z"/></g>'
        for rules, color in (
            (".b{fill:red}", "#ff0000"), ("path{fill:red}.b{fill:blue}", "#0000ff"), (".b{fill:blue}path{fill:red}", "#0000ff"),
            (".a .c{fill:lime}.c{fill:red}", "#00ff00"), (".a>path{fill:tan}", "#d2b48c"), ("#q{fill:red}.b.c{fill:blue}", "#ff0000"),
            (".b{fill:red !important}#q{fill:blue}", "#ff0000"), ("/* .b{fill:red} */", "#000000"), (".a{fill:#abc}", "#aabbcc"),
            (".x .c{fill:red}", "#000000"), (".b:hover{fill:red}", "#000000"),
        ):  # fmt: skip
            self.assertIn("Its colors: %s." % color, self.area('import("x.svg")', 100, x_svg=svg(sheet % rules)), rules)
        self.assertIn("could not be read", self.area('import("x.svg")', 100, x_svg=svg(sheet % "path:nth-child(2){fill:red}")))
        self.assertIn("could not be read", self.area('import("x.svg")', 100, x_svg=svg(sheet % "@media print{path{fill:red}}")))
        self.stops('import("x.svg")', "nothing in it shows", x_svg=svg(sheet % ".a .c{display:none}"))

    def test_what_hardly_shows(self):
        three = "".join('<rect x="%d" width="10" height="10" %s/>' % (20 * k, said) for k, said in enumerate(
            ('fill="red"', 'opacity=".5" fill-opacity="50%"', 'fill="rgba(0, 0, 9, .8)"')))  # fmt: skip
        told = self.area('import("x.svg")', 200, x_svg=svg(three))
        self.assertIn("1 shape that hardly shows", told)
        self.assertIn("1 shape lets some", told)
        self.assertIn("1 hidden shape", self.area('import("x.svg")', 100, x_svg=svg(SQUARE % "" + SQUARE % ' visibility="hidden"')))

    def test_what_is_left_out_is_told(self):
        more = '<text>A</text><image href="b.png"/><image href="c.png"/><use href="other.svg#a"/><g clip-path="url(#c)">%s</g>'
        told = self.area('import("x.svg")', 100, x_svg=svg(more % (SQUARE % "")))
        for said in ("1 text", "2 images", "1 part of another file", "clipped"):
            self.assertIn(said, told)

    def test_colors(self):
        for said, value in (
            ("RED", ("#ff0000", 1)), ("#1234", ("#112233", 4 / 15)), ("rgb(100%, 0%, 50%)", ("#ff0080", 1)), ("none", (None, 0)),
            ("hsl(120, 100%, 25%)", ("#008000", 1)), ("rgb(1 2 3 / 0.5)", ("#010203", 0.5)), ("url(#a)", (svg_colors.MIXED, 1)),
            ("lab(3)", ("lab(3)", 1)),
        ):  # fmt: skip
            found, seen = svg_colors.color(said)
            self.assertEqual(found, value[0], said)
            self.assertAlmostEqual(seen, value[1], msg=said)

    def test_groups_and_labels(self):
        two = '<g inkscape:label="Big one" id="g1">%s</g><rect id="q" x="20" width="5" height="4"/>' % (SQUARE % "")
        for name, area in (("Big one", 100), ("g1", 100), ("q", 20)):
            told = self.area('import("x.svg", layer: "%s")' % name, area, x_svg=svg(two))
            self.assertIn("Its groups: Big one.", told)
        self.assertIn("of q alone", self.area('import("x.svg", layer: "q", width: 10)', 80, x_svg=svg(two)))
        self.stops('import("x.svg", layer: "Big")', "It has Big one and q", x_svg=svg(two))

    def test_white(self):
        self.stops('import("x.svg")', "white", x_svg=svg(SQUARE % ' fill="#fff"'))
        ring = SQUARE % "" + '<rect x="2" y="2" width="4" height="4" fill="rgb(255,255,255)"/>'
        self.area('import("x.svg")', 84, x_svg=svg(ring))
        self.area('import("x.svg")', 100, x_svg=svg(ring.replace("255,255,255", "255,255,254")))


class Lines(Case):
    LOOSE = '<g fill="none" stroke="#000"><path d="M0 0H10"/><path d="M10 0V10"/><path d="M0 10H10"/><path d="M0 10V0"/>%s</g>'

    def test_lines_that_meet(self):
        told = self.area('import("x.svg")', 100, x_svg=svg(self.LOOSE % ""))
        self.assertIn("1 closed line", told)
        told = self.area('import("x.svg")', 100, x_svg=svg(self.LOOSE % '<path d="M0 0H10M10 10h9M30 30h3"/>'))
        self.assertIn("1 line that is drawn twice", told)
        self.assertRegex(told, "[23] lines that are not closed")

    def test_a_line_across_is_not_guessed(self):
        self.stops('import("x.svg")', "3 of its lines meet at", x_svg=svg(self.LOOSE % '<path d="M0 0L10 10"/>'))

    def test_a_line_under_a_line(self):
        two = '<path fill="none" stroke="#000" d="M0 0H10V10H0Z"/><path fill="none" stroke="#fff" d="M.0004 0V10.0003H10V0Z"/>'
        self.assertIn("1 line that is drawn twice", self.area('import("x.svg")', 100, x_svg=svg(two)))

    def test_there_and_back(self):
        self.stops('import("x.svg")', "no closed line here", x_svg=svg('<path fill="none" stroke="#000" d="M0 0L9 9L20 3L9 9Z"/>'))

    def test_line_types_without_their_table(self):
        square = [(0, 0, 10, 0), (10, 0, 10, 10), (10, 10, 0, 10), (0, 10, 0, 0)]
        both = "".join(line(*row) for row in square) + line(0, 5, 10, 5).replace("0\nLINE\n", "0\nLINE\n6\nHIDDEN2\n")
        self.assertIn("1 line with gaps", self.area('import("x.dxf")', 100, x_dxf=dxf(both)))

    def test_a_gap(self):
        def box(gap):
            return dxf(line(0, 0, 10, 0) + line(10 + gap, 0, 10, 10) + line(10, 10, 0, 10) + line(0, 10, 0, 0))

        self.assertIn("0.0005 mm apart", self.area('import("x.dxf")', 100, x_dxf=box(0.0005)))
        self.stops('import("x.dxf")', "only 4 lines that are not closed", x_dxf=box(0.01))

    def test_the_colors_of_lines(self):
        two = '<g fill="none"><rect width="10" height="10" stroke="red"/><rect x="20" width="5" height="4" stroke="blue"/></g>'
        self.area('import("x.svg")', 120, x_svg=svg(two))
        self.area('import("x.svg", color: "blue")', 20, x_svg=svg(two))
        self.stops('import("x.svg", color: "lime")', "It has #ff0000 and #0000ff", x_svg=svg(two))
        self.stops('import("x.dxf", color: "red")', "for an SVG", x_dxf=dxf(line(0, 0, 1, 1)))

    def test_a_layer_of_a_dxf(self):
        both = "".join("0\nCIRCLE\n8\n%s\n10\n%d\n20\n0\n40\n2\n" % row for row in (("Cut", 0), ("Mark", 9)))
        self.area('import("x.dxf", layer: "cut")', 4 * math.pi, x_dxf=dxf(both))
        self.stops('import("x.dxf", layer: "Cuts")', "It has Cut and Mark", x_dxf=dxf(both))


class Refused(Case):
    def test_files_that_are_not_there(self):
        self.stops('import("y.svg")', '"y.svg" is not among')
        self.stops('import("../y.svg")', "outside the folder", y_svg=svg(SQUARE % ""))
        self.stops('import("y.png")', "an SVG or a DXF")

    def test_files_that_cannot_be_read(self):
        self.stops('import("x.svg")', "no SVG", x_svg="<svg><g></svg>")
        self.stops('import("x.svg")', "no SVG", x_svg="<html/>")
        self.stops('import("x.svg")', "nothing in it shows", x_svg=svg(""))
        self.stops('import("x.dxf")', "cannot be read", x_dxf="0\nSECTION\n2\nENTITIES\n")
        self.stops('import("x.svg")', "transform-origin", x_svg=svg(SQUARE % ' transform="rotate(9)" transform-origin="5 5"'))
        self.stops('import("x.svg")', "not read", x_svg=svg(SQUARE % ' transform="matrix3d(1)"'))
        self.assertIn("an error", self.area('import("x.svg")', 50, x_svg=svg('<path d="M0 0h10v10 lx"/>')))

    def test_names_for_texts(self):
        head = '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/x.dtd" [<!ENTITY %s>]>'
        self.area('import("x.svg")', 100, x_svg=head % 'ns_svg "http://www.w3.org/2000/svg"' + svg(SQUARE % ""))
        for entity in ('a "&b;&b;"', 'a SYSTEM "file:///etc/passwd"', '% a "b"', 'a PUBLIC "x" "y"'):
            self.stops('import("x.svg")', "other places|parts of itself|no SVG", x_svg=head % entity + svg("<text>&a;</text>" + SQUARE % ""))
        many = head % ('a "%s"' % ("x" * 5000)) + svg("<text>%s</text>" % ("&a;" * 9000))
        self.stops('import("x.svg")', "without end", x_svg=many)

    def test_too_many_curves(self):
        waves = "".join('<rect x="%d" y="%d" width=".5" height=".5"/>' % (k % 60, k // 60) for k in range(600))
        self.stops('import("x.svg")', "2400 lines and curves here, and 2000", x_svg=svg(waves))


class Curves(unittest.TestCase):
    def test_splines_in_cubic_pieces(self):
        knots, poles = [0, 0, 0, 1, 3, 3, 3], [(0, 0), (2, 5), (7, 4), (9, 0)]
        out = drawn.spline(2, knots, poles)
        self.assertEqual(len(out), 2)
        for t, piece, k in ((0.5, out[0], 0.5), (2.0, out[1], 0.5)):
            spot, _speed = drawn._at(2, knots, poles, 2 if t < 1 else 3, t)
            self.assertLess(math.dist(piece.at(k), spot), 1e-12)
        half = math.sqrt(0.5)  # (a quarter of a circle: no cubic piece is one, but some lie on it)
        arc = drawn.spline(2, [0, 0, 0, 1, 1, 1], [(5, 0), (5, 5), (0, 5)], [1, half, 1])
        self.assertLess(max(abs(math.hypot(*p.at(k / 9)) - 5) for p in arc for k in range(10)), 2e-6)

    def test_packed_curves_are_the_same(self):
        row = [shapes.Line((0, 0), (4, 0)), *drawn.conic((4, 2), (0, -2), (2, 0), 0, math.pi / 2), shapes.Cubic((6, 2), (6, 5), (1, 7), (0, 0))]
        again = drawn.unpacked(drawn.packed(row))
        self.assertEqual([type(p) for p in again], [type(p) for p in row])
        self.assertAlmostEqual(drawn.size(again), drawn.size(row), places=9)
        self.assertEqual(again[-1].b, again[0].a)


class Files(unittest.TestCase):
    def setUp(self):
        self.made = tempfile.TemporaryDirectory()
        self.addCleanup(self.made.cleanup)
        self.top = os.path.join(self.made.name, "design")
        os.makedirs(os.path.join(self.top, "art"))
        self.put("a.part.txt", PART % 'import("art/x.svg")')
        self.put("art/x.svg", svg('<title>\u00e4\u20ac</title>' + SQUARE % ' id="\u00e9"'))
        self.put("other.svg", "x" * (files.MAX_DRAWING + 5))  # (nothing names it: it is not even read)

    def put(self, name, text):
        with open(os.path.join(self.top, name), "w", encoding="utf-8") as out:
            out.write(text)

    def check(self, source):
        found = files.read(source)
        self.assertEqual(sorted(found["files"]), ["a.part", "art/x.svg"])
        result = plan.make(found)
        self.assertEqual([f for f in result["findings"] if f["level"] != "note"], [])
        self.assertIn("\u00e9", result["findings"][0]["reason"])
        self.assertEqual(result["drawings"], ["art/x.svg"])
        return found

    def test_ways_in(self):
        self.check(self.top)
        self.check(os.path.join(self.top, "a.part.txt"))
        packed = os.path.join(self.made.name, "a.zip")
        with zipfile.ZipFile(packed, "w") as out:
            for name in ("a.part.txt", "art/x.svg", "other.svg"):
                out.write(os.path.join(self.top, name), "design/" + name)
        self.check(packed)
        again = intake.pack(self.top, self.made.name)
        self.check(again)

    def test_in_portions(self):
        with open(os.path.join(self.top, "art/x.svg"), encoding="utf-8") as opened:
            text = opened.read()
        portions = files.Portions()
        portions.add({"a.part": PART % 'import("art/x.svg")', "art/x.svg": text[:90]})
        portions.add({"art/x.svg": text[90:]})
        self.assertEqual(plan.make(portions.read())["drawings"], ["art/x.svg"])
        portions.add({"art/x.svg": text})
        self.assertEqual(portions.texts["art/x.svg"], text)

    def test_beside_the_part_or_from_the_top(self):
        for name, found in (("p/x.svg", ["x.svg"]), ("x.svg", ["x.svg"]), ("q/x.svg", [])):  # (all in p/: that is the top)
            source = {"p/a.part": PART % 'import("x.svg")', name: svg(SQUARE % "")}
            self.assertEqual(plan.make(files.read(source))["drawings"], found, name)

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "links need a right on Windows")
    def test_links_are_not_followed(self):
        os.rename(os.path.join(self.top, "art/x.svg"), os.path.join(self.made.name, "x.svg"))
        os.symlink(os.path.join(self.made.name, "x.svg"), os.path.join(self.top, "art/x.svg"))
        for source in (self.top, os.path.join(self.top, "a.part.txt")):
            found = files.read(source)
            self.assertEqual(list(found["files"]), ["a.part"])
            self.assertIn("links are not followed", found["left_out"][0]["reason"])

    def test_too_large(self):
        self.put("art/x.svg", svg("<!-- %s -->" % ("x" * files.MAX_DRAWING)))
        found = files.read(self.top)
        self.assertIn("too large", found["left_out"][0]["reason"])
        stops = [f["reason"] for f in plan.make(found)["findings"] if f["level"] == "stop"]
        self.assertIn("not among the files", stops[0])

    def test_an_update_without_the_drawing(self):
        old = self.check(self.top)
        kept = {"files": old["files"], "main": "a.part", "title": "A"}
        source, result, notes = intake.laid_over({"files": {"a.part": PART % 'import("art/x.svg", scale: 2)'}}, kept)
        self.assertEqual(sorted(source["files"]), ["a.part", "art/x.svg"])
        self.assertEqual(result["parts"][0]["steps"][0]["shapes"][0]["scale"], 2)
        self.assertIn("art/x.svg", notes[0])
        source, _result, _notes = intake.laid_over({"files": {"a.part": PART % "rect(2, 2)"}}, kept)
        self.assertEqual(sorted(source["files"]), ["a.part"])
        with self.assertRaises(intake.Refused):
            intake.laid_over({"files": {"b.part": PART.replace('"A"', '"B"') % "rect(2, 2)", "art/x.svg": svg("")}}, kept)


if __name__ == "__main__":
    unittest.main()
