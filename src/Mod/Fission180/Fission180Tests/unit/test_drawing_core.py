# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings without FreeCAD: sheets, scales, the title block template, projected and
section view maths, dimension inference, the parts list and the DXF writer."""

import math
import os
import sys
import unittest
import xml.dom.minidom

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import drawing_core as core  # noqa: E402


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def vclose(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class DxfTexts(unittest.TestCase):
    """An R12 DXF holds plain ASCII: other programs read it in a code page of their own, and
    showed a diameter sign written as UTF-8 as three strange letters (2026-12-21)."""

    WORDS = ["\u230010", "90\u00b0", "20 \u00b10.1", "Pi\u00e8ce \u6f22", "50 % off", "C:\\U+0041"]

    def test_signs_and_letters_are_written_so_that_every_program_reads_them(self):
        dxf = core.DxfWriter()
        for word in self.WORDS:
            dxf.text(0, 0, 3.5, word)
        dxf.text(0, 0, 3.5, "a\rb\tc\u2028d")
        text = dxf.to_text()
        text.encode("ascii")
        for want in ("%%c10", "90%%d", "20 %%p0.1", "Pi\\U+00E8ce \\U+6F22"):
            self.assertIn(want, text)
        said = [codes[1][0] for kind, codes in core.read_dxf_entities(text)]
        self.assertEqual(said[:5], self.WORDS[:5])  # (read back as they were)
        self.assertEqual(said[-1], "a b c d")


class NewScaleAndAngles(unittest.TestCase):
    """Drawings bug hunt 2026-12-21."""

    def test_a_dimension_keeps_its_distance_from_the_part(self):
        self.assertEqual(core.at_new_scale((0.0, -50.0), (40.0, 25.0), 2.0), (0.0, -75.0))
        self.assertEqual(core.at_new_scale((10.0, 30.0), (40.0, 25.0), 0.5), (5.0, 17.5))

    def test_the_arc_runs_between_the_edges(self):
        found = core.angle_drawing((0, 0), (10, 0), (0, 40), (20, 20))
        self.assertAlmostEqual(found["radius"], 20 * 2**0.5)
        self.assertEqual((found["start"], found["end"]), (0.0, 90.0))
        self.assertEqual(len(found["lines"]), 1)  # (only the 10 mm edge ends before the arc)
        self.assertAlmostEqual(found["arrows"][0][1][1], -1.0)

    def test_the_other_side_of_the_corner_and_beside(self):
        found = core.angle_drawing((0, 0), (10, 0), (0, 10), (-5, -5))
        self.assertEqual((found["start"], found["end"]), (180.0, 270.0))
        found = core.angle_drawing((0, 0), (10, 0), (0, 10), (-1, 20))
        self.assertGreater(found["end"], 90.0)
        self.assertIsNone(core.angle_drawing((0, 0), (10, 0), (20, 0), (5, 5)))


class SheetTests(unittest.TestCase):
    def test_sizes_follow_the_standard(self):
        self.assertEqual(core.sheet_names("ISO"), ["A4", "A3", "A2", "A1", "A0"])
        self.assertEqual(core.sheet_names("ASME"), ["A", "B", "C", "D", "E"])
        self.assertEqual(core.sheet_size("ISO", "A3"), (420.0, 297.0))
        self.assertEqual(core.sheet_size("ASME", "B"), (431.8, 279.4))
        # an unknown size falls back to the standard's default sheet
        self.assertEqual(core.sheet_size("ISO", "B"), (420.0, 297.0))

    def test_projection_angle(self):
        self.assertEqual(core.projection_of("ISO"), "First angle")
        self.assertEqual(core.projection_of("ASME"), "Third angle")
        self.assertEqual(core.default_standard("in"), "ASME")
        self.assertEqual(core.default_standard("mm"), "ISO")

    def test_drawing_area_is_above_the_title_block(self):
        x0, y0, x1, y1 = core.drawing_area("ISO", "A3")
        tx0, ty0, tx1, ty1 = core.title_block_rect("ISO", "A3")
        self.assertGreater(y0, ty1)
        self.assertEqual(tx1, 410.0)
        self.assertEqual(ty0, 10.0)
        self.assertEqual(tx1 - tx0, core.TITLE_W)
        self.assertLess(x1, 410.0)
        self.assertLess(y1, 287.0)
        self.assertGreater(x0, 20.0)


class ScaleTests(unittest.TestCase):
    def test_format_and_parse(self):
        self.assertEqual(core.format_scale(0.5), "1:2")
        self.assertEqual(core.format_scale(2.0), "2:1")
        self.assertEqual(core.format_scale(1.0), "1:1")
        self.assertEqual(core.format_scale(0.4), "1:2.5")
        self.assertEqual(core.parse_scale("1:2"), 0.5)
        self.assertEqual(core.parse_scale("2:1"), 2.0)
        self.assertEqual(core.parse_scale("1/4"), 0.25)
        self.assertEqual(core.parse_scale("0,5"), 0.5)
        self.assertIsNone(core.parse_scale("1:0"))
        self.assertIsNone(core.parse_scale("abc"))
        self.assertIsNone(core.parse_scale("-2"))

    def test_fit_scale_takes_the_largest_standard_scale_that_fits(self):
        self.assertEqual(core.fit_scale(100, 50, 300, 200), 2.0)
        self.assertEqual(core.fit_scale(100, 50, 99, 200), 0.5)
        self.assertEqual(core.fit_scale(1000, 50, 300, 200), 0.25)
        self.assertEqual(core.fit_scale(10, 10, 300, 200), 20.0)
        self.assertEqual(core.fit_scale(1e6, 1, 300, 200), 1.0 / 200)

    def test_choices_are_unique(self):
        choices = core.scale_choices()
        self.assertEqual(len(choices), len(set(choices)))
        self.assertIn("1:1", choices)


class TemplateTests(unittest.TestCase):
    def values(self):
        return core.title_values(
            design="Bracket",
            author="Luca",
            date="2026-10-14",
            scale="1:2",
            standard="ISO",
            sheet="A3",
            material="Steel",
        )

    def test_title_values(self):
        values = self.values()
        self.assertEqual(values["Title"], "Bracket")
        self.assertEqual(values["PartNumber"], "Bracket")
        self.assertEqual(values["Scale"], "1:2")
        self.assertEqual(values["Sheet"], "1 / 1")
        self.assertEqual(values["Size"], "A3")
        self.assertEqual(set(values), set(core.TITLE_KEYS))

    def test_svg_is_valid_and_has_every_editable_field(self):
        text = core.template_svg("ISO", "A3", self.values())
        doc = xml.dom.minidom.parseString(text.encode("utf-8"))
        svg = doc.documentElement
        self.assertEqual(svg.getAttribute("width"), "420mm")
        self.assertEqual(svg.getAttribute("height"), "297mm")
        fields = {}
        for node in doc.getElementsByTagName("text"):
            key = node.getAttribute("freecad:editable")
            if key:
                spans = node.getElementsByTagName("tspan")
                self.assertEqual(len(spans), 1, key)  # TechDraw replaces the tspan's text
                fields[key] = "".join(n.data for n in spans[0].childNodes)
        self.assertEqual(set(fields), set(core.TITLE_KEYS))
        self.assertEqual(fields["Title"], "Bracket")
        self.assertEqual(fields["Scale"], "1:2")

    def test_title_block_cells_tile_the_block(self):
        area = sum(c[4] * c[5] for c in core.TITLE_CELLS)
        area += core.PROJECTION_CELL[2] * core.PROJECTION_CELL[3]
        area += core.BRAND_CELL[2] * core.BRAND_CELL[3]
        self.assertTrue(close(area, core.TITLE_W * core.TITLE_H))

    def test_special_characters_are_escaped(self):
        text = core.template_svg("ASME", "A", {"Title": "A & B <1>"})
        xml.dom.minidom.parseString(text.encode("utf-8"))
        self.assertIn("A &amp; B &lt;1&gt;", text)

    def test_projection_symbol_sides(self):
        first = core.projection_symbol("First angle", 0.0, 0.0)
        third = core.projection_symbol("Third angle", 0.0, 0.0)
        circle_first = [p for p in first if p[0] == "circle"][0][1]
        circle_third = [p for p in third if p[0] == "circle"][0][1]
        self.assertGreater(circle_first, 0.0)  # first angle: circles on the right
        self.assertLess(circle_third, 0.0)

    def test_no_title_block_leaves_only_the_frame(self):
        prims = core.template_primitives("ISO", "A4", {}, title_block=False)
        self.assertFalse([p for p in prims if p[0] == "text" and p[5]])


class LabelTests(unittest.TestCase):
    def test_next_label_skips_used_and_confusing_letters(self):
        self.assertEqual(core.next_label([]), "A")
        self.assertEqual(core.next_label(["A", "B"]), "C")
        self.assertEqual(core.next_label(list("ABCDEFGH")), "J")  # no I
        self.assertEqual(core.next_label(core.LABEL_LETTERS), "AA")


class ProjectedViewTests(unittest.TestCase):
    def test_third_angle_directions(self):
        p = "Third angle"
        self.assertEqual(core.projected_kind(50, 0, p), "Right")
        self.assertEqual(core.projected_kind(0, 50, p), "Top")
        self.assertEqual(core.projected_kind(-50, 3, p), "Left")
        self.assertEqual(core.projected_kind(0, -50, p), "Bottom")
        self.assertEqual(core.projected_kind(40, 40, p), "FrontTopRight")
        self.assertEqual(core.projected_kind(-40, -40, p), "FrontBottomLeft")

    def test_first_angle_mirrors(self):
        p = "First angle"
        self.assertEqual(core.projected_kind(50, 0, p), "Left")
        self.assertEqual(core.projected_kind(0, 50, p), "Bottom")
        self.assertEqual(core.projected_kind(0, -50, p), "Top")
        self.assertEqual(core.projected_kind(40, 40, p), "FrontBottomLeft")

    def test_orthographic_views_stay_lined_up(self):
        self.assertEqual(core.projected_offset("Right", 60, 7), (60, 0.0))
        self.assertEqual(core.projected_offset("Top", 3, -50), (0.0, -50))
        self.assertEqual(core.projected_offset("FrontTopRight", 40, 30), (40, 30))

    def test_projected_axes_match_techdraw(self):
        front = core.view_axes((0, -1, 0), (1, 0, 0))
        r3 = 1 / math.sqrt(3)
        r2 = 1 / math.sqrt(2)
        cases = {
            "Top": ((0, 0, 1), (1, 0, 0)),
            "Bottom": ((0, 0, -1), (1, 0, 0)),
            "Right": ((1, 0, 0), (0, 1, 0)),
            "Left": ((-1, 0, 0), (0, -1, 0)),
            "FrontTopRight": ((r3, -r3, r3), (r2, r2, 0)),
        }
        for kind, (direction, xdir) in cases.items():
            got = core.projected_axes(front, kind)
            self.assertTrue(vclose(got[0], direction), (kind, got))
            self.assertTrue(vclose(got[1], xdir), (kind, got))

    def test_outside_the_parent(self):
        self.assertFalse(core.outside(10, 10, 30, 20))
        self.assertTrue(core.outside(40, 0, 30, 20))


class FrameTests(unittest.TestCase):
    def test_view_axes(self):
        x, y, d = core.view_axes((0, -1, 0), (1, 0, 0))
        self.assertTrue(vclose(x, (1, 0, 0)))
        self.assertTrue(vclose(y, (0, 0, 1)))  # front view: up is +Z
        self.assertTrue(vclose(d, (0, -1, 0)))

    def test_round_trip(self):
        axes = core.view_axes((0, 0, 1), (1, 0, 0))
        point = core.to_model(axes, (30, 20, 10), -10, 5)
        self.assertTrue(vclose(point, (20, 25, 10)))
        self.assertTrue(vclose(core.to_view(axes, (30, 20, 10), point), (-10, 5)))


class SectionTests(unittest.TestCase):
    FRONT = core.view_axes((0, -1, 0), (1, 0, 0))

    def test_vertical_cut_view_on_the_right_third_angle(self):
        line = core.section_line((0, -20), (0, 20), (50, 0), "Third angle")
        direction, xdir, normal = core.section_axes(self.FRONT, line)
        # like TechDraw's Right view: looking from +X, paper x = +Y
        self.assertTrue(vclose(direction, (1, 0, 0)))
        self.assertTrue(vclose(xdir, (0, 1, 0)))
        self.assertTrue(vclose(normal, direction))

    def test_vertical_cut_view_on_the_right_first_angle(self):
        line = core.section_line((0, -20), (0, 20), (50, 0), "First angle")
        direction, xdir, normal = core.section_axes(self.FRONT, line)
        # first angle: the view on the right is seen from the left (TechDraw's Left view)
        self.assertTrue(vclose(direction, (-1, 0, 0)))
        self.assertTrue(vclose(xdir, (0, -1, 0)))
        self.assertTrue(vclose(normal, direction))

    def test_horizontal_cut_view_above(self):
        line = core.section_line((-30, 0), (30, 0), (0, 40), "Third angle")
        direction, xdir, _normal = core.section_axes(self.FRONT, line)
        self.assertTrue(vclose(direction, (0, 0, 1)))  # the Top view
        self.assertTrue(vclose(xdir, (1, 0, 0)))

    def test_line_drawn_the_other_way_gives_the_same_view(self):
        a = core.section_axes(
            self.FRONT, core.section_line((0, 20), (0, -20), (50, 0), "Third angle")
        )
        b = core.section_axes(
            self.FRONT, core.section_line((0, -20), (0, 20), (50, 0), "Third angle")
        )
        self.assertTrue(vclose(a[0], b[0]))

    def test_slanted_line_is_a_right_handed_frame(self):
        line = core.section_line((0, 0), (10, 10), (10, -10), "Third angle")
        direction, xdir, normal = core.section_axes(self.FRONT, line)
        self.assertTrue(close(core.v_dot(direction, xdir), 0.0))
        self.assertTrue(close(math.sqrt(core.v_dot(direction, direction)), 1.0))
        self.assertTrue(vclose(normal, direction))

    def test_no_length(self):
        self.assertIsNone(core.section_line((1, 1), (1, 1), (5, 5), "Third angle"))

    def test_offset_moves_along_the_side_only(self):
        line = core.section_line((0, -20), (0, 20), (50, 0), "Third angle")
        self.assertTrue(vclose(core.section_offset(line, 60, 13) + (0,), (60, 0, 0)))
        # the view follows the pointer along its viewing side, wherever the cut line is on
        # the parent (a cut 80 mm left of a long part's middle, the pointer left of the part)
        at = core.section_position((190.0, 110.0), line, (46.0, 123.0))
        self.assertTrue(vclose(at + (0,), (46.0, 110.0, 0)))


class DimensionTests(unittest.TestCase):
    def line(self, p1, p2):
        return {"kind": "line", "p1": p1, "p2": p2}

    def test_one_line(self):
        self.assertEqual(core.infer_dimension([self.line((0, 0), (40, 0))])["type"], "DistanceX")
        self.assertEqual(core.infer_dimension([self.line((0, 0), (0, 20))])["type"], "DistanceY")
        slanted = [self.line((0, 0), (30, 40))]
        self.assertEqual(core.infer_dimension(slanted)["type"], "Distance")
        self.assertEqual(core.infer_dimension(slanted, (15, 60))["type"], "DistanceX")
        self.assertEqual(core.infer_dimension(slanted, (50, 20))["type"], "DistanceY")

    def test_circles_and_arcs(self):
        circle = {"kind": "circle", "center": (0, 0), "radius": 6}
        arc = {"kind": "arc", "center": (0, 0), "radius": 5}
        self.assertEqual(core.infer_dimension([circle])["type"], "Diameter")
        self.assertEqual(core.infer_dimension([arc])["type"], "Radius")

    def test_two_lines(self):
        a = self.line((0, 0), (40, 0))
        b = self.line((0, 20), (40, 20))
        self.assertEqual(core.infer_dimension([a, b])["type"], "DistanceY")
        c = self.line((0, 0), (0, 20))
        d = self.line((40, 0), (40, 20))
        self.assertEqual(core.infer_dimension([c, d])["type"], "DistanceX")
        self.assertEqual(core.infer_dimension([a, c])["type"], "Angle")
        e = self.line((0, 0), (10, 10))
        self.assertEqual(core.infer_dimension([a, e])["type"], "Angle")

    def test_points(self):
        v1 = {"kind": "vertex", "point": (0, 0)}
        v2 = {"kind": "vertex", "point": (30, 10)}
        self.assertEqual(core.infer_dimension([v1]), {"need": "more"})
        self.assertEqual(core.infer_dimension([v1, v2])["type"], "Distance")
        self.assertEqual(core.infer_dimension([v1, v2], (15, 40))["type"], "DistanceX")
        self.assertIn("error", core.infer_dimension([v1, v1]))

    def test_circle_centres(self):
        c1 = {"kind": "circle", "center": (0, 0), "radius": 3}
        c2 = {"kind": "circle", "center": (40, 0), "radius": 3}
        result = core.infer_dimension([c1, c2])
        self.assertEqual(result["type"], "DistanceX")
        self.assertEqual(result["use_centers"], [0, 1])
        edge = self.line((-10, 20), (50, 20))
        result = core.infer_dimension([c1, edge])
        self.assertEqual(result["type"], "DistanceY")
        self.assertEqual(result["use_centers"], [0])

    def test_refusals(self):
        spline = {"kind": "curve"}
        self.assertIn("error", core.infer_dimension([spline]))
        three = [self.line((0, 0), (1, 0))] * 3
        self.assertIn("error", core.infer_dimension(three))

    def test_value_format(self):
        self.assertEqual(core.format_value(60.0, "mm"), "60")
        self.assertEqual(core.format_value(12.5, "mm"), "12.5")
        self.assertEqual(core.format_value(60.0, "in"), "2.362")
        self.assertEqual(core.dimension_format("mm", "ISO"), "%.2w")
        self.assertEqual(core.dimension_format("in", "ASME"), "%.3w")
        self.assertEqual(core.dimension_format("mm", "ISO", "Diameter"), "\u2300%.2w")
        self.assertEqual(core.dimension_format("mm", "ISO", "Radius"), "R%.2w")


class PartsListTests(unittest.TestCase):
    def test_rows_count_identical_parts(self):
        rows = core.parts_rows(
            [
                {"name": "Plate", "material": "Aluminum"},
                {"name": "Pin", "material": "Steel"},
                {"name": "Pin", "material": "Steel"},
            ]
        )
        self.assertEqual(
            [(r["Item"], r["PartNumber"], r["Qty"]) for r in rows], [(1, "Plate", 1), (2, "Pin", 2)]
        )

    def test_table_column_grows_for_a_long_part_number(self):
        # replay of the book's final project: "M3 x 10 Socket Head Cap Screw" ran over the
        # DESCRIPTION column
        name = "M3 x 10 Socket Head Cap Screw"
        rows = core.parts_rows([{"name": "Grip"}, {"name": name, "description": "ISO 4762"}])
        widths = {key: w for key, _caption, w in core.fitted_columns(rows)}
        standard = {key: w for key, _caption, w in core.PARTS_COLUMNS}
        self.assertGreaterEqual(widths["PartNumber"], len(name) * core.TABLE_TEXT * 0.6 + 3.0)
        for key in ("Item", "Qty", "Description", "Material"):
            self.assertEqual(widths[key], standard[key])
        layout = core.table_layout(rows)
        self.assertEqual(layout["width"], sum(widths.values()))
        # the DESCRIPTION text starts right of the grown column
        x_description = [t[0] for t in layout["texts"] if t[3] == "ISO 4762"][0]
        self.assertGreater(x_description, 24.0 + widths["PartNumber"])
        # short names: the standard widths
        short = core.parts_rows([{"name": "Grip"}])
        self.assertEqual(core.fitted_columns(short), core.PARTS_COLUMNS)

    def test_a_column_is_as_wide_as_its_caption(self):
        # (a bend table's BEND ID and K-FACTOR ran over their columns' lines)
        columns = (("Item", "BEND ID", 14.0), ("K", "K-FACTOR", 10.0))
        fitted = core.fitted_columns([{"Item": "1", "K": "0.44"}], columns, 3.5)
        for (_key, caption, width), (_k, _c, was) in zip(fitted, columns):
            self.assertGreaterEqual(width, len(caption) * 3.5 * core.TABLE_CHAR + 2.0)
            self.assertGreaterEqual(width, was)

    def test_a_table_stays_inside_the_frame(self):
        frame = (20.0, 10.0, 410.0, 287.0)
        # room: the corner stays where it was clicked
        self.assertEqual(core.corner_inside(frame, (100.0, 200.0), (80.0, 60.0)), (100.0, 200.0))
        # past the right and the bottom: pulled in (410 - 80, 10 + 60)
        self.assertEqual(core.corner_inside(frame, (390.0, 30.0), (80.0, 60.0)), (330.0, 70.0))
        self.assertEqual(core.corner_inside(frame, (0.0, 300.0), (80.0, 60.0)), (20.0, 287.0))
        # too big for the sheet: its top left corner shows
        self.assertEqual(core.corner_inside(frame, (50.0, 50.0), (500.0, 400.0)), (20.0, 287.0))

    def test_table_layout(self):
        rows = core.parts_rows([{"name": "Plate"}, {"name": "Pin"}])
        layout = core.table_layout(rows)
        self.assertEqual(layout["height"], 3 * core.ROW_H)
        self.assertEqual(layout["width"], sum(c[2] for c in core.PARTS_COLUMNS))
        header = [t for t in layout["texts"] if t[3] == "ITEM"][0]
        first = [t for t in layout["texts"] if t[3] == "Plate"][0]
        self.assertGreater(header[1], first[1])  # header on top
        flipped = core.table_layout(rows, header_at_bottom=True)
        header = [t for t in flipped["texts"] if t[3] == "ITEM"][0]
        first = [t for t in flipped["texts"] if t[3] == "Plate"][0]
        second = [t for t in flipped["texts"] if t[3] == "Pin"][0]
        self.assertLess(header[1], first[1])  # header at the bottom
        self.assertLess(first[1], second[1])  # item 1 just above it

    def test_table_svg_parses(self):
        svg = core.table_svg(core.table_layout(core.parts_rows([{"name": "A&B"}])))
        xml.dom.minidom.parseString(svg.encode("utf-8"))

    def test_balloon_spot_is_outside_the_view(self):
        x, y = core.balloon_spot((100, 100), (110, 100), 30, 20, 0)
        self.assertGreater(x, 130)


class BalloonFollowTests(unittest.TestCase):
    """A balloon's arrow follows its part (drawing.follow_balloons): the pure pieces."""

    def test_box_gap(self):
        box = (0.0, 0.0, 10.0, 4.0)
        self.assertEqual(core.box_gap(box, (5.0, 2.0)), 0.0)  # inside
        self.assertEqual(core.box_gap(box, (13.0, 2.0)), 3.0)  # beside
        self.assertTrue(close(core.box_gap(box, (13.0, 8.0)), 5.0))  # past a corner

    def test_nearest_first_measures_only_what_can_be_nearer(self):
        # four "edges" whose distance is their number; their boxes say how near they can be
        boxes = [((d, 0.0, d + 1.0, 1.0), d) for d in (40.0, 2.0, 30.0, 1.0)]
        measured = []

        def measure(item):
            measured.append(item)
            return item

        found = core.nearest_first(boxes, (0.0, 0.0), measure, count=2)
        self.assertEqual(found, [(1.0, 1.0), (2.0, 2.0)])
        self.assertNotIn(40.0, measured)  # (its box is further than the two found)
        self.assertNotIn(30.0, measured)
        self.assertEqual(core.nearest_first([], (0.0, 0.0), measure), [])

    def test_moved_by_hand(self):
        self.assertFalse(core.moved_by_hand([1.0, 2.0], [1.0, 2.0]))
        self.assertFalse(core.moved_by_hand([1.0, 2.0], [1.0, 2.0 + 1e-9]))
        self.assertTrue(core.moved_by_hand([1.0, 2.0], [1.5, 2.0]))
        self.assertFalse(core.moved_by_hand(None, [1.5, 2.0]))  # (never written: not moved)


class SheetSettingsTests(unittest.TestCase):
    """A sheet's standard and size changed after the drawing was made (2026-12-18)."""

    def test_same_size_in_the_other_standard(self):
        self.assertEqual(core.same_size_in("ISO", "A3", "ASME"), "B")
        self.assertEqual(core.same_size_in("ISO", "A4", "ASME"), "A")
        self.assertEqual(core.same_size_in("ASME", "E", "ISO"), "A0")
        self.assertEqual(core.same_size_in("ISO", "A3", "ISO"), "A3")
        self.assertEqual(core.same_size_in("ISO", "nonsense", "ASME"), "B")  # the default

    def test_what_is_off_a_smaller_sheet(self):
        left, bottom, right, top = core.frame_rect("ISO", "A4")
        inside = (left + 10, bottom + 10, left + 50, bottom + 50)
        beyond = (right - 20, bottom + 10, right + 30, bottom + 50)
        self.assertEqual(core.off_sheet([inside, beyond], "ISO", "A4"), [1])
        self.assertEqual(core.off_sheet([inside, beyond], "ISO", "A2"), [])


class HoleTableTests(unittest.TestCase):
    """Fusion's Hole Table (drawing_holetable.py, 2026-12-18): tags and rows."""

    def test_tags_by_size_read_from_the_top_left(self):
        holes = [(20.0, 15.0, "6.6"), (60.0, 35.0, "11"), (10.0, 40.0, "6.6"), (40.0, 40.0, "M6")]
        tags = core.hole_tags(holes)
        self.assertEqual(
            [(t, u, v) for t, u, v, _s in tags],
            [("A1", 10.0, 40.0), ("B1", 40.0, 40.0), ("C1", 60.0, 35.0), ("A2", 20.0, 15.0)],
        )

    def test_many_sizes_go_on_to_aa(self):
        tags = core.hole_tags([(float(i), 0.0, str(i)) for i in range(28)])
        self.assertEqual(tags[26][0], "AA1")
        self.assertEqual(tags[27][0], "AB1")

    def test_rows_from_the_origin(self):
        rows = core.hole_rows([("A1", 10.0, 40.0, "6.6")], (2.0, 5.0), lambda v: "%.2f" % v)
        self.assertEqual(rows, [{"Tag": "A1", "X": "8.00", "Y": "35.00", "Size": "6.6"}])


class TitleLayoutTests(unittest.TestCase):
    """Title block layouts a person edits (drawing_templates.py, 2026-12-18)."""

    def test_the_default_layout_draws_the_same_title_block(self):
        values = {"Title": "PLATE", "Scale": "1:1"}
        for standard, sheet in (("ISO", "A3"), ("ASME", "B")):
            ours = core.template_primitives(standard, sheet, values)
            laid = core.template_primitives(standard, sheet, values, True, core.default_layout())
            self.assertEqual(ours, laid)

    def test_an_own_field_and_size(self):
        layout = core.default_layout()
        layout["height"] = 45.0
        layout["cells"].append(["Project", "PROJECT", 0.0, 36.0, 180.0, 9.0, 3.5])
        layout = core.clean_layout(layout)
        prims = core.template_primitives("ISO", "A3", {"Project": "P-42"}, True, layout)
        texts = [(p[4], p[5]) for p in prims if p[0] == "text"]
        self.assertIn(("PROJECT", None), texts)
        self.assertIn(("P-42", "Project"), texts)  # (an editable field of the template)
        rect = core.title_block_rect("ISO", "A3", layout)
        self.assertAlmostEqual(rect[3] - rect[1], 45.0)
        self.assertGreater(core.drawing_area("ISO", "A3", layout=layout)[1], rect[3])
        self.assertEqual(core.layout_keys(layout)[-1], "Project")
        svg = core.template_svg("ISO", "A3", {}, True, layout)
        self.assertIn('freecad:editable="Project"', svg)

    def test_what_a_layout_refuses(self):
        layout = core.default_layout()
        layout["cells"].append(["Project", "PROJECT", 170.0, 0.0, 30.0, 9.0, 3.5])
        with self.assertRaises(ValueError) as caught:
            core.clean_layout(layout)
        self.assertIn("outside the title block", str(caught.exception))
        layout = core.default_layout()
        layout["cells"].append(["Title", "AGAIN", 0.0, 0.0, 10.0, 9.0, 3.5])
        with self.assertRaises(ValueError):
            core.clean_layout(layout)
        layout = core.default_layout()
        layout["cells"].append(["two words", "X", 0.0, 0.0, 10.0, 9.0, 3.5])
        with self.assertRaises(ValueError):
            core.clean_layout(layout)


class RevisionTests(unittest.TestCase):
    """A drawing's revision table (drawing_revisions.py, 2026-12-18): the next letter."""

    def test_letters_skip_those_that_read_like_numbers(self):
        self.assertEqual(core.next_revision([]), "A")
        self.assertEqual(core.next_revision(["A"]), "B")
        self.assertEqual(core.next_revision(["A", "B", "H"]), "J")  # no I
        self.assertEqual(core.next_revision(["N"]), "P")  # no O
        self.assertEqual(core.next_revision(["R"]), "T")  # no S
        self.assertEqual(core.next_revision(["Y"]), "AA")  # no Z
        self.assertEqual(core.next_revision(["AA", "C"]), "AB")
        self.assertEqual(core.next_revision([" b "]), "C")

    def test_numbered_revisions_count_on(self):
        self.assertEqual(core.next_revision(["1", "2"]), "3")


class HatchTests(unittest.TestCase):
    def test_lines_cross_the_box_at_45_degrees_evenly_spaced(self):
        lines = core.hatch_lines((0.0, 0.0, 20.0, 10.0), 4.0)
        self.assertGreater(len(lines), 5)
        offsets = []
        for a, b in lines:
            self.assertTrue(close(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])), 45.0, 1e-9))
            offsets.append((a[1] - a[0]) / math.sqrt(2.0))  # distance square to the lines
        offsets.sort()
        for o1, o2 in zip(offsets, offsets[1:]):
            self.assertTrue(close(o2 - o1, 4.0, 1e-9))
        # every point of the box is within half a spacing of one of the lines
        for u, v in ((0, 0), (20, 10), (20, 0), (0, 10), (7.3, 4.1)):
            nearest = min(abs((v - u) / math.sqrt(2.0) - o) for o in offsets)
            self.assertLessEqual(nearest, 2.0 + 1e-9)
        # and the lines are long enough: neither end is inside the box
        for line in lines:
            for u, v in line:
                self.assertFalse(0.0 < u < 20.0 and 0.0 < v < 10.0, (u, v))

    def test_nothing_to_hatch(self):
        self.assertEqual(core.hatch_lines((0, 0, 10, 10), 0.0), [])
        self.assertEqual(core.hatch_lines((5, 5, 1, 1), 2.0), [])


class DxfTests(unittest.TestCase):
    def test_round_trip(self):
        dxf = core.DxfWriter()
        dxf.layer("HIDDEN", 8, "HIDDEN")
        dxf.line(0, 0, 10, 0, "OUTLINE")
        dxf.circle(5, 5, 2, "OUTLINE")
        dxf.arc(0, 0, 3, 0, 90, "HIDDEN")
        dxf.text(1, 2, 3.5, "60", "DIMENSIONS", align="center")
        dxf.solid([(0, 0), (1, 0), (0, 1)], "DIMENSIONS")
        text = dxf.to_text()
        self.assertTrue(text.startswith("999\n"))  # (the units comment, then the sections)
        self.assertIn("  0\nSECTION\n  2\nHEADER\n", text)
        self.assertTrue(text.rstrip().endswith("EOF"))
        entities = core.read_dxf_entities(text)
        kinds = [e[0] for e in entities]
        self.assertEqual(kinds, ["LINE", "CIRCLE", "ARC", "TEXT", "SOLID"])
        self.assertEqual(entities[3][1][1], ["60"])
        self.assertEqual(entities[0][1][8], ["OUTLINE"])
        self.assertIn("HIDDEN", text)

    @staticmethod
    def _header(text):
        """{name: [values]} of a DXF's HEADER section."""
        lines = [line.strip() for line in text.splitlines()]
        pairs = [(int(lines[i]), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
        found, name, inside = {}, None, False
        for code, value in pairs:
            if (code, value) == (2, "HEADER"):
                inside = True
            elif inside and (code, value) == (0, "ENDSEC"):
                break
            elif inside and code == 9:
                name = value
                found[name] = []
            elif inside and name:
                found[name].append(float(value) if code in (10, 20, 30) else value)
        return found

    def test_header_extents_limits_and_units(self):
        """The header gives the drawing's extents and the sheet (R12 allows $EXTMIN /
        $EXTMAX / $LIMMIN / $LIMMAX); the units, which R12 has no variable for, are in a
        comment (drawings bug hunt 2, 2026-12-18: the header had $ACADVER only)."""
        dxf = core.DxfWriter(limits=(420.0, 297.0))
        dxf.line(10, 20, 110, 20)
        dxf.circle(50, 60, 5)
        dxf.arc(200, 100, 10, 0, 90)  # (its extents: a quarter, up to (210, 110))
        dxf.text(5, 7, 3.5, "A")
        text = dxf.to_text()
        header = self._header(text)
        self.assertEqual(header["$ACADVER"], ["AC1009"])
        self.assertEqual(header["$EXTMIN"], [5.0, 7.0, 0.0])
        self.assertEqual(header["$EXTMAX"], [210.0, 110.0, 0.0])
        self.assertEqual(header["$LIMMIN"], [0.0, 0.0])
        self.assertEqual(header["$LIMMAX"], [420.0, 297.0])
        # ($MEASUREMENT and $INSUNITS came with AC1015: not in an R12 file)
        self.assertNotIn("$MEASUREMENT", header)
        self.assertNotIn("$INSUNITS", header)
        self.assertTrue(text.startswith("999\nFission 180 DXF: units millimetres"))

    def test_an_inch_drawing_is_written_in_inches(self):
        """Everything is given in mm; the file of an inch drawing says inches and holds them
        (Fusion: ASME = inch scaling). It was millimetres: a shop read 2 in as 50.8 in."""
        dxf = core.DxfWriter(limits=(431.8, 279.4), unit="in")
        dxf.line(25.4, 0, 76.2, 12.7)
        dxf.circle(50.8, 25.4, 3.175)
        dxf.arc(0, 0, 25.4, 0, 90)
        dxf.text(25.4, 25.4, 3.048, "A", rotation=90.0)
        text = dxf.to_text()
        self.assertTrue(text.startswith("999\nFission 180 DXF: units inches"))
        self.assertIn("$EXTMAX\n 10\n3\n 20\n1.125\n", text)
        self.assertIn("$LIMMAX\n 10\n17\n 20\n11\n", text)
        line, circle, arc, words = core.read_dxf_entities(text)
        self.assertEqual([line[1][c][0] for c in (10, 20, 11, 21)], ["1", "0", "3", "0.5"])
        self.assertEqual([circle[1][c][0] for c in (10, 20, 40)], ["2", "1", "0.125"])
        self.assertEqual([arc[1][c][0] for c in (40, 50, 51)], ["1", "0", "90"])
        self.assertEqual([words[1][c][0] for c in (10, 40, 50)], ["1", "0.12", "90"])

    def test_arc_extents_across_zero_degrees(self):
        dxf = core.DxfWriter()
        dxf.arc(0, 0, 10, 300, 60)  # (through 0 degrees: reaches x = 10)
        box = dxf.extents()
        self.assertAlmostEqual(box[2], 10.0)
        self.assertAlmostEqual(box[0], 5.0)
        self.assertAlmostEqual(box[1], -10 * math.sin(math.radians(60)))
        self.assertIsNone(core.DxfWriter().extents())


class SectionKindTests(unittest.TestCase):
    """Fusion's section type follows the cut line: Full, Half, Offset, Aligned."""

    def test_kinds(self):
        self.assertEqual(core.section_kind([(0, 30), (0, -30)]), "Full")
        self.assertEqual(core.section_kind([(0, 30), (0, 0), (40, 0)]), "Half")
        self.assertEqual(core.section_kind([(-20, -35), (-20, 0), (20, 0), (20, 35)]), "Offset")
        self.assertEqual(core.section_kind([(-20, -10), (0, 0), (20, 0)]), "Aligned")
        # a click on the way along a straight run is no bend
        self.assertEqual(core.section_kind([(0, 30), (0, 0), (0, -10)]), "Full")
        self.assertEqual(core.simplify_line([(0, 30), (0, 0), (0, -10)]), [(0, 30), (0, -10)])

    def test_nearly_square_counts_as_square(self):
        self.assertEqual(core.section_kind([(0, 30), (0, 0), (40, 0.3)]), "Half")
        self.assertEqual(core.section_kind([(0, 30), (0, 0), (40, 3.0)]), "Aligned")

    def test_bad_lines(self):
        self.assertIsNone(core.section_kind([(0, 0)]))
        self.assertIsNone(core.section_kind([(0, 0), (0, 0)]))
        # a point clicked twice is one point
        self.assertEqual(core.section_kind([(0, 0), (1, 0), (1, 0)]), "Full")


class BreakoutBoundaryTests(unittest.TestCase):
    """A breakout's boundary: clicked corners of a closed polygon."""

    SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]
    L_SHAPE = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]

    def test_area(self):
        self.assertAlmostEqual(core.polygon_area(self.SQUARE), 100.0)
        self.assertAlmostEqual(core.polygon_area(list(reversed(self.SQUARE))), -100.0)
        self.assertAlmostEqual(core.polygon_area(self.L_SHAPE), 64.0)
        # three points on a line enclose nothing
        self.assertAlmostEqual(core.polygon_area([(0, 0), (5, 5), (10, 10)]), 0.0)

    def test_inside(self):
        self.assertTrue(core.point_in_polygon(self.SQUARE, (5, 5)))
        self.assertFalse(core.point_in_polygon(self.SQUARE, (15, 5)))
        self.assertFalse(core.point_in_polygon(self.SQUARE, (5, -1)))
        self.assertTrue(core.point_in_polygon(self.L_SHAPE, (2, 8)))
        self.assertTrue(core.point_in_polygon(self.L_SHAPE, (8, 2)))
        self.assertFalse(core.point_in_polygon(self.L_SHAPE, (8, 8)))  # the notch

    def test_isometric_kinds(self):
        self.assertTrue(core.is_iso_kind("FrontTopRight"))
        self.assertTrue(core.is_iso_kind("FrontBottomLeft"))
        self.assertFalse(core.is_iso_kind("Right"))
        self.assertFalse(core.is_iso_kind("Bottom"))


class SameColor(unittest.TestCase):
    """FreeCAD keeps a colour as 0-255 a channel: 0.13 saved comes back 33/255 = 0.1294. Compared
    at 3 decimals, the reopened section's hatching looked "different", was set again and marked
    the design as changed (drawing_reopen, flaky on CI 2026-12-13)."""

    def test_as_freecad_keeps_it(self):
        self.assertTrue(
            core.same_color((33 / 255, 37 / 255, 41 / 255, 1.0), (0.13, 0.145, 0.16, 1.0))
        )
        self.assertTrue(core.same_color((209 / 255, 219 / 255, 230 / 255), (0.82, 0.86, 0.9)))

    def test_different(self):
        self.assertFalse(core.same_color((0.0, 1.0, 0.0, 0.0), (0.13, 0.145, 0.16, 1.0)))
        self.assertFalse(
            core.same_color((34 / 255, 37 / 255, 41 / 255, 1.0), (0.13, 0.145, 0.16, 1.0))
        )
        self.assertFalse(
            core.same_color((33 / 255, 37 / 255, 41 / 255, 0.0), (0.13, 0.145, 0.16, 1.0))
        )

    def test_channels_both_have(self):
        self.assertTrue(core.same_color((0.82, 0.86, 0.9, 0.0), (0.82, 0.86, 0.9)))
        self.assertFalse(core.same_color(None, (0.82, 0.86, 0.9)))


if __name__ == "__main__":
    unittest.main()
