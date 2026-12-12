# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR menus' pure logic (fission180/vr_menus_core.py): the Y palette's arcs around the left
controller (tools, the ring of groups, a group fanned out), the thumbstick as a selection wheel,
and the ≡ menu's layout and what a spot on it does. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_menus_core as core  # noqa: E402

HALF = math.pi / 2

GROUPS = [
    ("CREATE", ["Sketch", "Extrude", "Revolve"], ["Sketch", None, "Extrude", "Revolve", "Sweep", None, "Hole"]),
    ("MODIFY", ["Fillet", "Chamfer"], ["Fillet", "Chamfer", None, "Shell"]),
    ("CONSTRUCT", ["Offset Plane"], ["Offset Plane", "Midplane"]),
]


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(abs(x - y) < tol for x, y in zip(a, b))
    return abs(a - b) < tol


def stick_at(angle, magnitude):
    """The stick pushed towards a palette angle (top = forward, right = 0)."""
    return (magnitude * math.cos(angle), magnitude * math.sin(angle))


class PaletteArcs(unittest.TestCase):
    def setUp(self):
        self.layout = core.palette_layout([(t, tools) for t, tools, _items in GROUPS])

    def test_tools_in_order_from_the_top(self):
        labels = [s.label for s in self.layout.tools.slots]
        self.assertEqual(labels, ["Sketch", "Extrude", "Revolve", "Fillet", "Chamfer", "Offset Plane"])
        centres = [s.centre for s in self.layout.tools.slots]
        self.assertEqual(centres, sorted(centres, reverse=True))  # top first, going down
        for s in self.layout.tools.slots:
            self.assertGreaterEqual(s.lo, -HALF - 1e-9)
            self.assertLessEqual(s.hi, HALF + 1e-9)

    def test_groups_make_one_half_circle(self):
        groups = self.layout.groups.slots
        self.assertEqual([g.label for g in groups], ["CREATE", "MODIFY", "CONSTRUCT"])
        self.assertTrue(near(groups[0].hi, HALF))
        self.assertTrue(near(groups[-1].lo, -HALF))
        for a, b in zip(groups, groups[1:]):
            self.assertTrue(near(a.lo, b.hi))  # side by side, no hole

    def test_each_group_spans_its_tools(self):
        for g, group in enumerate(self.layout.groups.slots):
            mine = [s for s in self.layout.tools.slots if s.group == g]
            self.assertEqual(len(mine), len(GROUPS[g][1]))
            for s in mine:
                self.assertGreaterEqual(s.lo, group.lo - 1e-9)
                self.assertLessEqual(s.hi, group.hi + 1e-9)
            # the tools sit in the middle of the group's span
            middle = (mine[0].hi + mine[-1].lo) / 2
            self.assertTrue(near(middle, group.centre))

    def test_a_long_title_gets_room(self):
        group = self.layout.groups.slots[2]  # CONSTRUCT: one tool, a long name
        arc = (group.hi - group.lo) * self.layout.groups.mid
        self.assertGreaterEqual(arc, len("CONSTRUCT") * core.TITLE_CHAR_M)

    def test_rings_outwards(self):
        tools, groups = self.layout.tools, self.layout.groups
        self.assertGreaterEqual(tools.r0, core.MIN_TOOL_RADIUS - 1e-9)
        self.assertLess(tools.r0, tools.r1)
        self.assertLess(tools.r1, groups.r0)
        self.assertLess(groups.r0, groups.r1)
        self.assertTrue(near(self.layout.radius, groups.r1))

    def test_many_tools_push_the_ring_out(self):
        many = core.palette_layout([("A", ["t%d" % i for i in range(30)])])
        slot = many.tools.slots[0]
        self.assertGreaterEqual((slot.hi - slot.lo) * many.tools.mid, core.SLOT_M - 1e-9)
        self.assertGreater(many.tools.r0, core.MIN_TOOL_RADIUS)

    def test_a_group_without_big_tools_still_has_its_place(self):
        layout = core.palette_layout([("A", ["x"]), ("EMPTY", []), ("B", ["y"])])
        self.assertEqual([g.label for g in layout.groups.slots], ["A", "EMPTY", "B"])
        self.assertEqual([s.label for s in layout.tools.slots], ["x", "y"])
        self.assertGreater(layout.groups.slots[1].hi, layout.groups.slots[1].lo)

    def test_nothing(self):
        layout = core.palette_layout([])
        self.assertEqual(layout.tools.slots, [])
        self.assertEqual(layout.groups.slots, [])


class FanOut(unittest.TestCase):
    def test_separators_are_gaps(self):
        ring = core.fan_ring([None, "a", "b", None, None, "c", None], 0.2)
        items = [s for s in ring.slots if s.kind == "item"]
        gaps = [s for s in ring.slots if s.kind == "gap"]
        self.assertEqual([s.label for s in items], ["a", "b", "c"])
        self.assertEqual([s.index for s in items], [0, 1, 2])
        self.assertEqual(len(gaps), 1)  # leading, trailing and doubled separators dropped
        step = items[0].hi - items[0].lo
        self.assertTrue(near(gaps[0].hi - gaps[0].lo, step * core.SEP_SLOTS))
        self.assertTrue(near(ring.slots[0].hi, HALF))
        self.assertTrue(near(ring.slots[-1].lo, -HALF))

    def test_outside_the_rings_and_roomy(self):
        ring = core.fan_ring(["x%d" % i for i in range(28)], 0.2)
        self.assertGreaterEqual(ring.r0, 0.2)
        slot = ring.slots[0]
        self.assertGreaterEqual((slot.hi - slot.lo) * ring.mid, core.SLOT_M - 1e-9)
        self.assertTrue(near(ring.reach, ring.r1 + core.FAN_LABEL_M))

    def test_empty(self):
        self.assertEqual(core.fan_ring([None, None], 0.2).slots, [])


class Hits(unittest.TestCase):
    def setUp(self):
        self.palette = core.Palette(GROUPS)

    def test_tools_and_groups(self):
        layout = self.palette.layout
        for i, s in enumerate(layout.tools.slots):
            x, y = core.at(layout.tools.mid, s.centre)
            self.assertEqual(self.palette.hit(x, y), ("tool", i))
        for g, s in enumerate(layout.groups.slots):
            x, y = core.at(layout.groups.mid, s.centre)
            self.assertEqual(self.palette.hit(x, y), ("group", g))

    def test_misses(self):
        self.assertIsNone(self.palette.hit(0.01, 0.0))  # the hole round the controller
        self.assertIsNone(self.palette.hit(-0.1, 0.0))  # behind it
        self.assertIsNone(self.palette.hit(*core.at(self.palette.layout.radius + 0.05, 0.0)))

    def test_fan_items_and_their_labels(self):
        self.palette.choose_group(1)
        fan = self.palette.fan()
        slot = [s for s in fan.slots if s.kind == "item"][2]
        self.assertEqual(slot.label, "Shell")
        self.assertEqual(self.palette.hit(*core.at(fan.mid, slot.centre)), ("item", 1, 2))
        self.assertEqual(self.palette.hit(*core.at(fan.r1 + 0.05, slot.centre)), ("item", 1, 2))
        self.assertEqual(self.palette.label(("item", 1, 2)), "Shell")

    def test_choose_group_toggles(self):
        self.assertIsNone(self.palette.fanned)
        self.palette.choose_group(0)
        self.assertEqual(self.palette.fanned, 0)
        self.palette.choose_group(2)
        self.assertEqual(self.palette.fanned, 2)
        self.palette.choose_group(2)
        self.assertIsNone(self.palette.fanned)

    def test_size_follows_the_fan(self):
        small = self.palette.radius()
        self.palette.choose_group(0)
        self.assertGreater(self.palette.radius(), small)
        self.assertGreaterEqual(self.palette.max_radius(), self.palette.radius())
        w, h = core.panel_size(small)
        self.assertTrue(near(h, 2 * w))

    def test_pixels_round_trip(self):
        x_px, y_px = core.to_px(0.1, -0.05, 0.4)
        self.assertTrue(near(core.to_plane(x_px, y_px, 0.4), (0.1, -0.05)))
        self.assertTrue(near(core.to_px(0.0, 0.0, 0.4), (0.0, 0.2 * core.PX_PER_M)))


class Wheel(unittest.TestCase):
    def setUp(self):
        self.palette = core.Palette(GROUPS)
        self.tools = self.palette.layout.tools.slots

    def test_dead_zone_keeps_the_highlight(self):
        self.assertIsNone(self.palette.stick((0.1, 0.1)))
        self.assertIsNone(self.palette.highlight)
        self.palette.stick(stick_at(self.tools[1].centre, 0.6))
        self.assertEqual(self.palette.highlight, ("tool", 1))
        self.palette.stick((0.0, 0.2))  # let go: back in the middle
        self.assertEqual(self.palette.highlight, ("tool", 1))

    def test_angle_picks_the_tool(self):
        for i, s in enumerate(self.tools):
            self.palette.stick(stick_at(s.centre, 0.7))
            self.assertEqual(self.palette.highlight, ("tool", i), s.label)

    def test_forward_is_the_top_and_back_the_bottom(self):
        self.palette.stick((0.0, 0.8))
        self.assertEqual(self.palette.highlight, ("tool", 0))
        self.palette.stick((0.0, -0.8))
        self.assertEqual(self.palette.highlight, ("tool", len(self.tools) - 1))

    def test_pushed_left_stays_on_the_nearer_end(self):
        self.palette.stick((-0.8, 0.2))
        self.assertEqual(self.palette.highlight, ("tool", 0))
        self.palette.stick((-0.8, -0.2))
        self.assertEqual(self.palette.highlight, ("tool", len(self.tools) - 1))

    def test_a_groups_stretch_picks_its_own_tool(self):
        group = self.palette.layout.groups.slots[2]  # CONSTRUCT: room for its title, one tool
        self.palette.stick(stick_at(group.hi - 1e-3, 0.7))  # (Chamfer is nearer, but MODIFY's)
        self.assertEqual(self.palette.highlight, ("tool", 5))

    def test_a_group_without_tools_picks_the_nearest(self):
        palette = core.Palette([("A", ["x"], ["x"]), ("EMPTY", [], ["e"]), ("B", ["y"], ["y"])])
        empty = palette.layout.groups.slots[1]
        palette.stick(stick_at(empty.hi - 1e-3, 0.7))
        self.assertEqual(palette.highlight, ("tool", 0))
        palette.stick(stick_at(empty.centre, 1.0))  # its drop-down still fans out
        self.assertEqual(palette.fanned, 1)

    def test_full_tilt_fans_the_group_out(self):
        modify = self.palette.layout.groups.slots[1]
        self.assertEqual(self.palette.stick(stick_at(modify.centre, 1.0)), "fan")
        self.assertEqual(self.palette.fanned, 1)
        fan = self.palette.fan()
        # the stick now walks the fanned-out tools
        target = [s for s in fan.slots if s.kind == "item"][0]
        self.palette.stick(stick_at(target.centre, 0.6))
        self.assertEqual(self.palette.highlight, ("item", 1, 0))
        self.palette.stick(stick_at(target.centre, 1.0))  # full tilt again: no other group
        self.assertEqual(self.palette.fanned, 1)
        self.assertEqual(self.palette.highlight, ("item", 1, 0))

    def test_gaps_pick_the_nearest_item(self):
        self.palette.choose_group(0)
        gap = [s for s in self.palette.fan().slots if s.kind == "gap"][0]
        self.palette.stick(stick_at(gap.centre + 1e-4, 0.6))
        self.assertEqual(self.palette.highlight[0], "item")

    def test_magnitude_and_angle(self):
        mag, angle = core.stick_angle((0.0, 0.5))
        self.assertTrue(near(mag, 0.5))
        self.assertTrue(near(angle, HALF))
        self.assertTrue(near(core.stick_angle((1.0, 0.0))[1], 0.0))
        self.assertTrue(near(core.stick_angle((-1.0, -0.01))[1], -HALF))


class ControllerSpace(unittest.TestCase):
    def test_arc_poses_on_a_half_circle(self):
        poses = core.arc_poses(5, 0.2)
        self.assertEqual(len(poses), 5)
        frame = core.DEFAULT_FRAME
        normal = m.qrot(frame[1], (0, 0, 1))
        for position, turn in poses:
            local = m.sub(position, frame[0])
            self.assertTrue(near(m.length(local), 0.2))
            self.assertTrue(near(m.dot(local, normal), 0.0))  # in the palette's plane
            # each item's up points away from the controller
            self.assertTrue(near(m.qrot(turn, (0, 1, 0)), m.normalized(local)))
        # the first at the top of the palette, the last at the bottom
        top = m.qrot(frame[1], (0, 1, 0))
        self.assertGreater(m.dot(m.sub(poses[0][0], frame[0]), top), 0.15)
        self.assertLess(m.dot(m.sub(poses[-1][0], frame[0]), top), -0.15)

    def test_default_frame_faces_up_and_back(self):
        normal = m.qrot(core.DEFAULT_FRAME[1], (0, 0, 1))
        self.assertGreater(normal[1], 0.5)  # up
        self.assertGreater(normal[2], 0.5)  # back, towards the eyes
        right = m.qrot(core.DEFAULT_FRAME[1], (1, 0, 0))
        self.assertTrue(near(right, (1, 0, 0)))

    def test_frame_faces_the_head(self):
        grip = ((0.2, 1.0, -0.4), m.axis_angle((1, 0, 0), -0.7))
        head = (0.0, 1.6, 0.0)
        frame = core.palette_frame(grip, head)
        room = m.pose_mul(grip, frame)
        normal = m.qrot(room[1], (0, 0, 1))
        self.assertTrue(near(normal, m.normalized(m.sub(head, room[0])), 1e-6))
        right = m.qrot(room[1], (1, 0, 0))
        self.assertTrue(near(right[1], 0.0))  # level: no roll
        self.assertEqual(core.palette_frame(grip, None), core.DEFAULT_FRAME)
        self.assertEqual(core.palette_frame(None, head), core.DEFAULT_FRAME)

    def test_panel_pose_in_the_plane(self):
        pose = core.panel_pose(core.DEFAULT_FRAME, 0.1, -0.02)
        self.assertTrue(near(pose[0], core.in_controller(core.DEFAULT_FRAME, 0.1, -0.02)))
        self.assertTrue(near(pose[1], core.DEFAULT_FRAME[1]))


DOCS = ["Home", "Untitled", "Bracket"]
WORKSPACES = [("design", "Design"), ("animation", "Animation"), ("simulation", "Simulation"),
              ("manufacture", "Manufacture"), ("view", "View")]
TABS = [("solid", "SOLID"), ("surface", "SURFACE"), ("mesh", "MESH"), ("sheet_metal", "SHEET METAL"),
        ("plastic", "PLASTIC"), ("utilities", "UTILITIES")]


def menu(**kw):
    args = dict(docs=DOCS, current_doc=1, workspaces=WORKSPACES, current_workspace="design", tabs=TABS,
                current_tab="solid")
    args.update(kw)
    return core.Menu(**args)


def centre(button):
    x, y, w, h = button.rect
    return x + w / 2, y + h / 2


class MenuModel(unittest.TestCase):
    def test_every_row(self):
        mm = menu()
        actions = [b.action for b in mm.buttons]
        for i in range(3):
            self.assertIn(("doc", i), actions)
            self.assertIn(("doc_close", i), actions)
        for label in ("Home", "New", "Open", "Save", "Undo", "Redo"):
            self.assertIn(("quick", label), actions)
        self.assertIn(("file_menu",), actions)
        for wid, _label in WORKSPACES:
            self.assertIn(("workspace", wid), actions)
        for tid, _title in TABS:
            self.assertIn(("tab", tid), actions)
        for action in [("reset",), ("hologram",), ("close_vr",)]:
            self.assertIn(action, actions)
        for name, _label, _index in core.DRAW_STYLES:
            self.assertIn(("style", name), actions)
        for name, _label, _rgb in core.BACKGROUNDS:
            self.assertIn(("background", name), actions)

    def test_rows_in_order(self):
        mm = menu()
        y = lambda action: mm.find(action).rect[1]  # noqa: E731
        self.assertLess(y(("doc", 2)), y(("quick", "Home")))
        self.assertLess(y(("quick", "Home")), y(("workspace", "design")))
        self.assertLess(y(("workspace", "view")), y(("tab", "solid")))
        self.assertLess(y(("tab", "utilities")), y(("reset",)))
        self.assertLessEqual(y(("reset",)), y(("style", "wireframe")))

    def test_hit_gives_the_button(self):
        mm = menu()
        for b in mm.buttons:
            self.assertIs(mm.hit(*centre(b)), b, b.action)
        self.assertIsNone(mm.hit(-0.01, 0.01))
        self.assertIsNone(mm.hit(mm.width / 2, mm.height + 0.01))

    def test_buttons_inside_and_apart(self):
        mm = menu()
        for b in mm.buttons:
            x, y, w, h = b.rect
            self.assertGreaterEqual(x, 0.0)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(x + w, mm.width + 1e-9)
            self.assertLessEqual(y + h, mm.height + 1e-9)
        for a in mm.buttons:
            for b in mm.buttons:
                if a is b:
                    continue
                ax, ay, aw, ah = a.rect
                bx, by, bw, bh = b.rect
                apart = ax + aw <= bx + 1e-9 or bx + bw <= ax + 1e-9 or ay + ah <= by + 1e-9 or by + bh <= ay + 1e-9
                self.assertTrue(apart, (a.action, b.action))

    def test_what_is_ticked(self):
        mm = menu(current_workspace="simulation", current_tab="mesh", hologram=True, style="wireframe",
                  background="green")
        ticked = sorted(b.action for b in mm.buttons if b.checked)
        self.assertEqual(
            ticked,
            sorted([("doc", 1), ("workspace", "simulation"), ("tab", "mesh"), ("hologram",),
                    ("style", "wireframe"), ("background", "green")]),
        )

    def test_readable(self):
        self.assertGreaterEqual(core.TEXT_PX, 14)
        self.assertGreaterEqual(core.SMALL_TEXT_PX, 14)
        self.assertGreaterEqual(core.ROW_M * core.PX_PER_M, core.TEXT_PX * 1.5)
        mm = menu()
        self.assertLess(mm.height, 0.6)  # fits in front of you at arm's length

    def test_document_rows_and_scrolling(self):
        docs = ["D%d" % i for i in range(9)]
        mm = menu(docs=docs, current_doc=0, doc_rows=4)
        shown = sorted(b.action[1] for b in mm.buttons if b.action[0] == "doc")
        self.assertEqual(shown, [0, 1, 2, 3])
        self.assertEqual(mm.scroll_limit, 5)
        later = menu(docs=docs, current_doc=0, doc_rows=4, scroll=3)
        self.assertEqual(sorted(b.action[1] for b in later.buttons if b.action[0] == "doc"), [3, 4, 5, 6])
        self.assertEqual(later.height, mm.height)  # scrolling never changes the panel's size
        clamped = menu(docs=docs, current_doc=0, doc_rows=4, scroll=99)
        self.assertEqual(clamped.scroll, 5)
        self.assertGreater(menu(docs=docs, doc_rows=5).height, mm.height)

    def test_default_room_for_documents(self):
        self.assertEqual(core.doc_rows_for(1), core.MIN_DOC_ROWS)
        self.assertEqual(core.doc_rows_for(3), 3)
        self.assertEqual(core.doc_rows_for(40), core.MAX_DOC_ROWS)

    def test_backgrounds_and_styles(self):
        self.assertEqual([b[0] for b in core.BACKGROUNDS], ["black", "green", "blue", "magenta", "white"])
        self.assertEqual(core.background_rgb("green"), (0.0, 1.0, 0.0))
        self.assertEqual(core.background_rgb("magenta"), (1.0, 0.0, 1.0))
        self.assertIsNone(core.background_rgb("plaid"))
        self.assertEqual(core.background_name((0.0, 0.0, 1.0)), "blue")
        self.assertEqual(core.background_name((0.3, 0.3, 0.3)), None)
        self.assertEqual(dict((n, i) for n, _l, i in core.DRAW_STYLES),
                         {"as_is": 0, "shaded": 5, "wireframe": 2, "flat_lines": 6, "hidden_line": 3})

    def test_menu_pose(self):
        mm = menu()
        pose = core.menu_pose(core.DEFAULT_FRAME, mm.width, mm.height)
        left_edge = core.in_controller(core.DEFAULT_FRAME, core.MENU_GAP, 0.0)
        right = m.qrot(core.DEFAULT_FRAME[1], (1, 0, 0))
        # its left edge just right of the controller
        self.assertTrue(near(m.dot(m.sub(pose[0], left_edge), right), mm.width / 2))


# the desktop's File menu as vr_menus hands it over: (label, enabled), None for a separator
FILE = [("Home", True), None, ("New Design", True), ("New Drawing", False), ("Open", True), None, None,
        ("Save", True), ("Save As", True), ("Version History", True), None]


def file_entries(fm):
    return [b for b in fm.buttons if b.action[0] == "file"]


class FileMenuModel(unittest.TestCase):
    """The ≡ menu's quick access has File (Luca's sketch 3: home, file, new, open, save, undo,
    redo): the desktop's File menu (ribbon_config.FILE_MENU), as a page of the ≡ menu."""

    def test_quick_access_has_file_after_home(self):
        mm = menu()
        quick = [b for b in mm.buttons if b.kind == "quick"]
        self.assertEqual([b.label for b in quick], ["Home", "File", "New", "Open", "Save", "Undo", "Redo"])
        self.assertEqual(quick[1].action, ("file_menu",))
        self.assertEqual(len({b.rect[1] for b in quick}), 1)  # one row
        xs = [b.rect[0] for b in quick]
        self.assertEqual(xs, sorted(xs))

    def test_every_entry_in_order(self):
        fm = core.FileMenu(FILE)
        entries = file_entries(fm)
        self.assertEqual([b.label for b in entries],
                         ["Home", "New Design", "New Drawing", "Open", "Save", "Save As", "Version History"])
        self.assertEqual([b.action for b in entries], [("file", i) for i in range(7)])
        self.assertEqual([b.enabled for b in entries], [True, True, False, True, True, True, True])
        self.assertEqual(fm.scroll_limit, 0)

    def test_back_at_the_top(self):
        fm = core.FileMenu(FILE)
        back = fm.find(("back",))
        self.assertIsNotNone(back)
        self.assertTrue(all(back.rect[1] + back.rect[3] <= b.rect[1] + 1e-9 for b in file_entries(fm)))
        self.assertTrue(any(text == "FILE" for _rect, text in fm.headers))

    def test_a_separator_starts_a_new_row(self):
        fm = core.FileMenu(FILE)
        rect = dict((b.label, b.rect) for b in file_entries(fm))
        self.assertLess(rect["Home"][1], rect["New Design"][1])  # Home alone on its row
        self.assertEqual(rect["New Design"][1], rect["New Drawing"][1])  # side by side
        self.assertLess(rect["New Drawing"][1], rect["Open"][1])
        self.assertEqual(rect["Open"][0], rect["Home"][0])
        self.assertLess(rect["Open"][1], rect["Save"][1])  # (the next part below a half row)
        self.assertEqual(rect["Save"][0], rect["Home"][0])

    def test_buttons_inside_apart_and_hit(self):
        fm = core.FileMenu(FILE)
        for b in fm.buttons:
            x, y, w, h = b.rect
            self.assertGreaterEqual(x, 0.0)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(x + w, fm.width + 1e-9)
            self.assertLessEqual(y + h, fm.height + 1e-9)
            self.assertIs(fm.hit(*centre(b)), b, b.action)
        for a in fm.buttons:
            for b in fm.buttons:
                if a is b:
                    continue
                ax, ay, aw, ah = a.rect
                bx, by, bw, bh = b.rect
                apart = ax + aw <= bx + 1e-9 or bx + bw <= ax + 1e-9 or ay + ah <= by + 1e-9 or by + bh <= ay + 1e-9
                self.assertTrue(apart, (a.action, b.action))
        self.assertIsNone(fm.hit(-0.01, 0.01))

    def test_the_desktops_file_menu_fits_and_reads(self):
        from fission180 import ribbon_config as cfg

        fm = core.FileMenu([None if e is cfg.SEP else (e["label"], True) for e in cfg.FILE_MENU])
        entries = file_entries(fm)
        self.assertEqual([b.label for b in entries], [e["label"] for e in cfg.FILE_MENU if e is not cfg.SEP])
        self.assertLess(fm.height, 0.6)  # fits in front of you at arm's length
        # room for the longest name beside its icon (about 0.55 of the text's height a letter)
        longest = max(len(b.label) for b in entries)
        room = entries[0].rect[2] * core.PX_PER_M - 0.016 * core.PX_PER_M - 22
        self.assertGreaterEqual(room, 0.55 * core.TEXT_PX * longest)

    def test_its_pose_keeps_the_menus_corner(self):
        fm, mm = core.FileMenu(FILE), menu()
        a = core.menu_pose(core.DEFAULT_FRAME, fm.width, fm.height)
        b = core.menu_pose(core.DEFAULT_FRAME, mm.width, mm.height)
        corner = lambda pose, w, h: m.add(pose[0], m.qrot(pose[1], (-w / 2, h / 2, 0.0)))  # noqa: E731
        self.assertTrue(all(near(p, q) for p, q in zip(corner(a, fm.width, fm.height), corner(b, mm.width, mm.height))))


if __name__ == "__main__":
    unittest.main()
