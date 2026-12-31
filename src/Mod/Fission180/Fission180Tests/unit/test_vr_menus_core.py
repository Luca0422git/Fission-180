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
        self.assertLess(tools.r0, tools.r1)
        self.assertLess(tools.r1, groups.r0)
        self.assertLess(groups.r0, groups.r1)
        self.assertTrue(near(self.layout.radius, groups.r1))

    def test_every_tab_gets_the_same_rings(self):
        """Luca (2026-12-12): UTILITIES' ring was much smaller than SOLID's: "make them as big as
        possible. Probably match the solid toolbar in size". Fixed radii, whatever the tab holds."""
        few = core.palette_layout([("UTILITY", ["a", "b"]), ("ADD-INS", ["c"])])
        for layout in (self.layout, few):
            self.assertTrue(near(layout.tools.r0, core.RING_INNER_M))
            self.assertTrue(near(layout.groups.r1, core.RING_OUTER_M))
            self.assertTrue(near(layout.radius, core.RING_OUTER_M))
        self.assertTrue(near(few.tools.r1, self.layout.tools.r1))
        self.assertTrue(near(few.groups.r0, self.layout.groups.r0))

    def test_fewer_items_spread_over_the_same_arc(self):
        few = core.palette_layout([("UTILITY", ["a", "b"]), ("ADD-INS", ["c"])])
        self.assertTrue(near(few.groups.slots[0].hi, HALF))
        self.assertTrue(near(few.groups.slots[-1].lo, -HALF))
        width = lambda layout: layout.tools.slots[0].hi - layout.tools.slots[0].lo  # noqa: E731
        self.assertGreater(width(few), width(self.layout))

    def test_create_form_is_not_on_the_ring(self):
        """29 tools do not fit SOLID's ring at full size, and a form cannot be shaped with VR hands yet:
        it stays in CREATE's drop-down. The palette itself gives (label, entry) pairs."""
        group = {"id": "create", "title": "CREATE"}
        for bigs in (["Extrude", "Create Form"], [("Extrude", {}), ("Create Form", {})]):
            place = core.with_guests([(group, bigs)])[0]
            self.assertEqual(place, [(group, bigs[:1])])

    def test_the_rings_are_solids(self):
        """The fixed rings hold SOLID's pinned tools (the biggest everyday tab) at full size."""
        from fission180 import ribbon_config as cfg

        solid = [t for t in cfg.TABS if t["id"] == "solid"][0]
        places = core.with_guests([(g, list(g["big"])) for g in solid["groups"]])
        layout = core.palette_layout([(p[0][0]["title"], sum((b for _g, b in p), [])) for p in places])
        self.assertTrue(near(layout.tools.r0, core.RING_INNER_M))
        slot = layout.tools.slots[0]
        self.assertGreaterEqual((slot.hi - slot.lo) * layout.tools.mid, core.SLOT_M - 1e-4)
        # a number pad fits in the hole (another workstream puts it there)
        self.assertGreater(core.RING_INNER_M, 0.12)
        self.assertLess(core.RING_OUTER_M, 0.25)

    def test_the_ring_is_the_size_luca_knows(self):
        self.assertEqual((core.RING_INNER_M, round(core.RING_OUTER_M, 6)), (0.163, 0.219))

    def test_configure_shares_assembles_place(self):
        """Every tool of every tab is on the ring once, in one place only."""
        from fission180 import ribbon_config as cfg

        for tab in cfg.TABS:
            groups = [(g, list(g["big"])) for g in tab["groups"]]
            places = core.with_guests(groups)
            self.assertEqual(
                sorted(id(g) for p in places for g, _b in p), sorted(id(g) for g, _b in groups)
            )
            for place in places:
                ids = [g["id"] for g, _b in place]
                self.assertIn(ids[1:], ([], ["configure"]), tab["id"])
        alone = core.with_guests([(cfg.CONFIGURE, ["x"])])
        self.assertEqual(alone, [[(cfg.CONFIGURE, ["x"])]])

    def test_many_tools_push_the_ring_out(self):
        many = core.palette_layout([("A", ["t%d" % i for i in range(40)])])
        slot = many.tools.slots[0]
        self.assertGreaterEqual((slot.hi - slot.lo) * many.tools.mid, core.MIN_SLOT_M - 1e-9)
        self.assertGreater(many.tools.r0, core.RING_INNER_M)
        self.assertGreater(many.radius, core.RING_OUTER_M)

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

    def test_a_drifting_stick_changes_nothing(self):
        """Luca's left stick drifts: the dead zone is big (0.45)."""
        self.assertGreaterEqual(core.DEAD_ZONE, 0.45)
        for drift in ((0.3, 0.3), (0.0, 0.44), (-0.4, 0.1)):
            self.palette.stick(drift)
            self.assertIsNone(self.palette.highlight, drift)
            self.assertIsNone(self.palette.pointer, drift)

    def test_angle_picks_the_tool(self):
        for i, s in enumerate(self.tools):
            self.palette.stick((0.0, 0.0))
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

    def test_the_stick_never_opens_a_group(self):
        """Luca: "Only with the pointer can you open the drop down": full tilt on a group, held,
        swept over every group: nothing fans out, the stick stays on the tools."""
        for group in self.palette.layout.groups.slots:
            for magnitude in (0.96, 1.0, 1.4):
                self.assertNotEqual(self.palette.stick(stick_at(group.centre, magnitude)), "fan")
                self.assertIsNone(self.palette.fanned)
                self.assertEqual(self.palette.highlight[0], "tool")

    def test_inside_a_group_the_laser_opened_the_stick_walks_its_tools(self):
        self.palette.choose_group(1)  # (the laser + trigger on MODIFY)
        fan = self.palette.fan()
        items = [s for s in fan.slots if s.kind == "item"]
        for slot in items:
            self.palette.stick((0.0, 0.0))
            self.palette.stick(stick_at(slot.centre, 0.7))
            self.assertEqual(self.palette.highlight, ("item", 1, slot.index), slot.label)
        self.palette.stick(stick_at(items[0].centre, 1.0))  # full tilt: still MODIFY's tools
        self.assertEqual(self.palette.fanned, 1)
        self.assertEqual(self.palette.highlight, ("item", 1, 0))

    def test_gaps_pick_the_nearest_item(self):
        self.palette.choose_group(0)
        gap = [s for s in self.palette.fan().slots if s.kind == "gap"][0]
        self.palette.stick(stick_at(gap.centre + 1e-4, 0.6))
        self.assertEqual(self.palette.highlight[0], "item")

    def test_sticky_against_a_wobble(self):
        """The highlight moves on only when the stick clearly points at another tool."""
        a, b = self.tools[0], self.tools[1]  # Sketch above Extrude, side by side
        self.palette.stick(stick_at(a.centre, 0.7))
        self.assertEqual(self.palette.highlight, ("tool", 0))
        width = a.hi - a.lo
        just_over = a.lo - 0.15 * width  # a hair into Extrude
        self.assertEqual(self.palette.stick(stick_at(just_over, 0.7)), "pointer")
        self.assertEqual(self.palette.highlight, ("tool", 0))
        self.assertEqual(self.palette.stick(stick_at(b.centre, 0.7)), "highlight")
        self.assertEqual(self.palette.highlight, ("tool", 1))
        # and back the other way the same
        self.palette.stick(stick_at(b.hi + 0.15 * width, 0.7))
        self.assertEqual(self.palette.highlight, ("tool", 1))
        self.palette.stick(stick_at(a.centre, 0.7))
        self.assertEqual(self.palette.highlight, ("tool", 0))

    def test_the_pointer_shows_where_the_stick_points(self):
        """Luca: "There has to be some sort of indication where the thumbstick is pointing"."""
        self.assertIsNone(self.palette.pointer)
        angle = self.tools[2].centre
        self.assertEqual(self.palette.stick(stick_at(angle, 0.8)), "highlight")
        self.assertTrue(near(self.palette.pointer, angle, core.POINTER_STEP))
        # a small move: the marker follows, the highlight stays
        self.assertEqual(self.palette.stick(stick_at(angle + 3 * core.POINTER_STEP, 0.8)), "pointer")
        self.assertTrue(near(self.palette.pointer, angle + 3 * core.POINTER_STEP, core.POINTER_STEP))
        # the same spot again: nothing to repaint
        self.assertIsNone(self.palette.stick(stick_at(angle + 3 * core.POINTER_STEP, 0.8)))
        # let go: the marker goes, the highlight stays
        self.assertEqual(self.palette.stick((0.0, 0.0)), "pointer")
        self.assertIsNone(self.palette.pointer)
        self.assertEqual(self.palette.highlight, ("tool", 2))
        self.assertIsNone(self.palette.stick((0.0, 0.0)))

    def test_the_pointer_ring(self):
        """The marker sits just inside the ring the stick walks."""
        ring = self.palette.pointer_ring()
        self.assertIs(ring, self.palette.layout.tools)
        self.palette.choose_group(1)
        self.assertIs(self.palette.pointer_ring(), self.palette.fan())

    def test_magnitude_and_angle(self):
        mag, angle = core.stick_angle((0.0, 0.5))
        self.assertTrue(near(mag, 0.5))
        self.assertTrue(near(angle, HALF))
        self.assertTrue(near(core.stick_angle((1.0, 0.0))[1], 0.0))
        self.assertTrue(near(core.stick_angle((-1.0, -0.01))[1], -HALF))

    def test_only_tools_are_chosen_by_the_stick(self):
        self.assertTrue(core.stick_can_choose(("tool", 0)))
        self.assertTrue(core.stick_can_choose(("item", 1, 2)))
        self.assertFalse(core.stick_can_choose(("group", 1)))
        self.assertFalse(core.stick_can_choose(None))


class ControllerSpace(unittest.TestCase):
    def test_arc_poses_on_a_half_circle(self):
        poses = core.arc_poses(5, 0.2)
        self.assertEqual(len(poses), 5)
        frame = core.PALETTE_FRAME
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

    def test_fixed_in_the_controllers_grip_space(self):
        """Luca: "static to wherever the controller is rotated. I don't want it to follow my
        gaze". OpenXR's grip space: x right, -z along the handle towards the thumb, +y from the
        handle towards you. The palette faces +y, leaned up by TILT; its top towards the thumb."""
        frame = core.PALETTE_FRAME
        self.assertTrue(near(m.qrot(frame[1], (1, 0, 0)), (1, 0, 0)))
        normal = m.qrot(frame[1], (0, 0, 1))
        self.assertTrue(near(normal, (0.0, math.cos(core.TILT), -math.sin(core.TILT))))
        top = m.qrot(frame[1], (0, 1, 0))
        self.assertLess(top[2], -0.8)  # along the handle, towards the thumbstick
        self.assertEqual(core.DEFAULT_FRAME, frame)  # (its old name)
        self.assertFalse(hasattr(core, "palette_frame"))  # (nothing faces the head any more)

    def test_held_normally_it_faces_the_eyes(self):
        """Holding the controller as you do to look at it (handle leaning forward), the palette
        faces your eyes closely enough to read, without ever turning to them."""
        head = (0.0, 1.6, 0.0)
        for lean in (20.0, 30.0, 45.0):
            grip = ((-0.15, 1.15, -0.35), m.axis_angle((1, 0, 0), math.radians(90.0 - lean)))
            room = m.pose_mul(grip, core.palette_panel_pose(core.PALETTE_FRAME, core.RING_OUTER_M))
            normal = m.qrot(room[1], (0, 0, 1))
            eyes = m.normalized(m.sub(head, room[0]))
            self.assertGreater(m.dot(normal, eyes), math.cos(math.radians(40.0)), lean)
            right = m.qrot(room[1], (1, 0, 0))
            self.assertGreater(right[0], 0.99)  # its writing level

    def test_panel_pose_in_the_plane(self):
        pose = core.panel_pose(core.PALETTE_FRAME, 0.1, -0.02)
        self.assertTrue(near(pose[0], core.in_controller(core.PALETTE_FRAME, 0.1, -0.02)))
        self.assertTrue(near(pose[1], core.PALETTE_FRAME[1]))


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


QUEST_WORKSPACES = [("design", "Design"), ("render", "Render"), ("animation", "Animation"), ("view", "View")]


def quest_menu(**kw):
    """The ≡ menu as the headset shows it: its own quick row, note, Passthrough and Quit."""
    from fission180 import quest_shell_core as qs

    args = dict(docs=["Untitled*"], current_doc=0, workspaces=QUEST_WORKSPACES, quick=qs.QUICK, note=qs.ON_THE_PC,
                passthrough=True)
    args.update(kw)
    before = core.QUIT_LABEL
    try:
        core.QUIT_LABEL = "Quit Fission 180"
        return menu(**args)
    finally:
        core.QUIT_LABEL = before


def letters_that_fit(button, beside=0.0):
    """How many letters a button has room for; beside: metres taken by an icon. A letter of the menus' names is 0.46 of
    the text's height on average (Roboto, the headset's font, measured on "Project and Recovery Settings")."""
    return ((button.rect[2] - beside) * core.PX_PER_M - 22) / (0.48 * core.TEXT_PX)


def centre(button):
    x, y, w, h = button.rect
    return x + w / 2, y + h / 2


# each group's context, as the desktop ribbon's GroupWidget.context(): (tab, group id, its own big icons)
CONTEXTS = [("solid", "create", ("Sketch", "Extrude", "Revolve")), ("solid", "modify", ("Fillet", "Chamfer")),
            ("solid", "construct", ("Offset Plane",))]


def groups_with(tools):
    """GROUPS with other inner-arc tools: {group index: [labels]}."""
    return [(title, tools.get(g, own), items) for g, (title, own, items) in enumerate(GROUPS)]


class PinToToolbar(unittest.TestCase):
    """Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in VR. I propose the A
    button to be the right click": A on a tool of the Y palette opens a small menu with the
    desktop's Pin to Toolbar / Unpin from Toolbar."""

    def setUp(self):
        self.palette = core.Palette(GROUPS)

    def test_the_tool_under_the_laser(self):
        p = self.palette
        tools = p.layout.tools
        fillet = [s for s in tools.slots if s.label == "Fillet"][0]
        self.assertEqual(p.pin_subject(p.hit(*core.at(tools.mid, fillet.centre))), (1, "Fillet"))
        p.choose_group(0)
        fan = p.fan()
        sweep = [s for s in fan.slots if s.label == "Sweep"][0]
        target = p.hit(*core.at(fan.mid, sweep.centre))
        self.assertEqual(target, ("item", 0, 3))  # (items counted without the separators)
        self.assertEqual(p.pin_subject(target), (0, "Sweep"))
        self.assertIsNone(p.pin_subject(("group", 0)))  # a group is no tool
        self.assertIsNone(p.pin_subject(None))
        self.assertIsNone(p.pin_subject(("item", 1, 99)))
        self.assertIsNone(p.pin_subject(("tool", 99)))

    def test_the_menu_offers_what_the_desktop_offers(self):
        from fission180 import ribbon_pins

        create = CONTEXTS[0]
        self.assertEqual(core.pin_option({}, create, "Sweep"), ("Pin to Toolbar", True))
        self.assertEqual(core.pin_option({}, create, "Extrude"), ("Unpin from Toolbar", False))  # its own icon
        pinned = ribbon_pins.pin({}, "solid", "create", "Sweep", create[2])
        self.assertEqual(core.pin_option(pinned, create, "Sweep"), ("Unpin from Toolbar", False))
        off = ribbon_pins.unpin({}, "solid", "create", "Extrude", create[2])
        self.assertEqual(core.pin_option(off, create, "Extrude"), ("Pin to Toolbar", True))
        for store in ({}, pinned, off):
            for label in ("Sweep", "Extrude", "Hole"):
                self.assertEqual(core.pin_option(store, create, label),
                                 ribbon_pins.option(store, "solid", "create", label, create[2]))

    def test_what_the_inner_arc_shows_after(self):
        create = CONTEXTS[0]
        self.assertEqual(core.pinned_after({}, create, "Sweep", True), ["Sketch", "Extrude", "Revolve", "Sweep"])
        self.assertEqual(core.pinned_after({}, create, "Extrude", False), ["Sketch", "Revolve"])
        from fission180 import ribbon_pins

        pinned = ribbon_pins.pin({}, "solid", "create", "Sweep", create[2])
        self.assertEqual(core.pinned_after(pinned, create, "Sweep", False), ["Sketch", "Extrude", "Revolve"])
        self.assertEqual(core.pinned_after(pinned, create, "Sweep", True), ["Sketch", "Extrude", "Revolve", "Sweep"])

    def test_after_a_pin_the_palette_keeps_its_place(self):
        # pinned from CREATE's drop-down: CREATE stays fanned out, the new inner-arc tool lit
        after = core.Palette(groups_with({0: core.pinned_after({}, CONTEXTS[0], "Sweep", True)}))
        after.after_pin(0, "Sweep", fanned=0)
        self.assertEqual(after.fanned, 0)
        self.assertEqual(after.label(after.highlight), "Sweep")
        self.assertEqual(after.highlight[0], "tool")
        # unpinned from the inner arc (nothing fanned out): nothing lit, nothing fanned out
        after = core.Palette(groups_with({0: core.pinned_after({}, CONTEXTS[0], "Extrude", False)}))
        after.after_pin(0, "Extrude", fanned=None)
        self.assertIsNone(after.fanned)
        self.assertIsNone(after.highlight)
        # unpinned from the drop-down: it stays open, the tool lit there
        after.after_pin(0, "Extrude", fanned=0)
        self.assertEqual((after.fanned, after.highlight), (0, ("item", 0, 1)))
        # a group that is no more (another tab): nothing fanned out
        after.after_pin(7, "Extrude", fanned=7)
        self.assertEqual((after.fanned, after.highlight), (None, None))

    def test_a_is_the_right_click(self):
        self.assertEqual(core.right_click(None, ("tool", 1)), "open")
        self.assertEqual(core.right_click(None, ("item", 0, 2)), "open")
        self.assertIsNone(core.right_click(None, ("group", 0)))  # a group has no pin
        self.assertIsNone(core.right_click(None, None))
        # with the menu open: A on the same tool, a group or nothing closes it (A again)...
        self.assertEqual(core.right_click(("tool", 1), ("tool", 1)), "close")
        self.assertEqual(core.right_click(("tool", 1), ("group", 0)), "close")
        self.assertEqual(core.right_click(("tool", 1), None), "close")
        # ... on another tool it is that tool's menu (as a right-click elsewhere on the desktop)
        self.assertEqual(core.right_click(("tool", 1), ("item", 0, 2)), "open")

    def test_the_menu(self):
        for text, on in (("Pin to Toolbar", True), ("Unpin from Toolbar", False)):
            spot = (0.17, -0.03)
            menu = core.PinMenu(text, on, spot)
            self.assertEqual(len(menu.buttons), 1)
            button = menu.buttons[0]
            self.assertEqual((button.action, button.label), (("pin", on), text))
            self.assertEqual(menu.hit(*centre(button)), button)
            self.assertIsNone(menu.hit(menu.width + 0.01, 0.0))
            self.assertEqual(menu.find(("pin", on)), button)
            # readable: the text fits its button (an average letter a little over half the text's height)
            x, y, w, h = button.rect
            self.assertLessEqual(len(text) * core.TEXT_PX * 0.62 / core.PX_PER_M, w - 2 * core.PAD)
            self.assertGreaterEqual(h, core.ROW_M)
            self.assertTrue(0 <= x and x + w <= menu.width and 0 <= y and y + h <= menu.height)
            # at the spot: the button's middle where the laser was (a trigger pull there chooses it)
            self.assertTrue(near(centre(button), (menu.width / 2, menu.height / 2)))
            self.assertEqual(menu.centre, spot)
            self.assertEqual((menu.headers, menu.scroll_limit), ([], 0))

    def test_the_menu_in_front_of_the_palette(self):
        frame = core.PALETTE_FRAME
        pose = core.pin_menu_pose(frame, (0.17, -0.03))
        normal = m.qrot(frame[1], (0, 0, 1))
        lift = m.sub(pose[0], core.in_controller(frame, 0.17, -0.03))
        self.assertTrue(near(lift, m.mul(normal, core.PIN_LIFT_M)))
        self.assertGreater(core.PIN_LIFT_M, 0.0)  # (towards the face: the laser meets it first)
        self.assertTrue(near(pose[1], frame[1]))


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
        self.assertFalse([a for a in actions if a[0] == "style"])  # (on the page behind Display & grid)
        self.assertIn(("view_page",), actions)
        self.assertIn(("vr_page",), actions)
        self.assertIn(("messages_page",), actions)
        self.assertFalse([a for a in actions if a[0] == "background"])

    def test_rows_in_order(self):
        for mm in (menu(), quest_menu(docs=DOCS)):
            y = lambda action: mm.find(action).rect[1]  # noqa: E731
            first = [b for b in mm.buttons if b.kind == "quick"][0]
            self.assertLess(y(("doc", 2)), first.rect[1])
            self.assertLess(first.rect[1], y(("workspace", "design")))
            self.assertLess(y(("workspace", "view")), y(("tab", "solid")))
            self.assertLess(y(("tab", "utilities")), y(("reset",)))
            self.assertEqual({y(a) for a in (("reset",), ("hologram",), ("ai_panel",))}, {y(("reset",))})
            self.assertLess(y(("reset",)), y(("vr_page",)))
            last = [("view_page",), ("vr_page",), ("messages_page",), ("close_vr",)]
            self.assertEqual({y(a) for a in last}, {max(b.rect[1] for b in mm.buttons)})  # the last row
            xs = [mm.find(a).rect[0] for a in last]
            self.assertEqual(xs, sorted(xs))

    def test_short_and_wide(self):
        """Luca, 2026-12-31, of the menu one narrow column 26 cm wide and 59 cm tall: "the menu button is getting a
        little too big [...] I feel like I'm looking at a scroll every time I open the menu"."""
        for mm in (quest_menu(), quest_menu(docs=DOCS), menu()):
            self.assertLess(mm.height, 0.28)
            self.assertLess(mm.height, 0.7 * mm.width)
            self.assertLessEqual(mm.width, 0.45)
        self.assertLess(quest_menu().height, 0.25)
        # a page behind it is never a scroll either
        self.assertLess(vr_page(passthrough=True, keep_moving=True).height, 0.35)

    def test_the_designs_side_by_side(self):
        """Luca's sketch 3: the open designs across the top."""
        mm = menu()
        rects = [mm.find(("doc", i)).rect for i in range(3)]
        self.assertEqual(len({r[1] for r in rects}), 1)  # one row
        self.assertEqual([r[0] for r in rects], sorted(r[0] for r in rects))
        for i, rect in enumerate(rects):  # each with its own x right beside it
            close = mm.find(("doc_close", i)).rect
            self.assertAlmostEqual(close[0], rect[0] + rect[2])
            self.assertEqual(close[1], rect[1])
        one = quest_menu()
        self.assertGreater(one.find(("doc", 0)).rect[2], rects[0][2])  # (a design alone: room for a longer name)
        quick = min(b.rect[1] for b in one.buttons if b.kind == "quick")
        self.assertLess(quick, core.PAD + core.ROW_M + 2 * core.PAD)  # no empty row under it

    def test_the_toolbar_tabs_on_one_row(self):
        for tabs in (TABS, TABS + [("sketch", "SKETCH")]):
            mm = menu(tabs=tabs)
            rects = [mm.find(("tab", t)).rect for t, _title in tabs]
            self.assertEqual(len({r[1] for r in rects}), 1, tabs[-1])
            self.assertAlmostEqual(rects[-1][0] + rects[-1][2], mm.width - core.PAD)  # the whole width used
            for (_t, title), rect in zip(tabs, rects):  # (capitals, bold where chosen: about 0.73 of the height)
                self.assertGreater(rect[2] * core.PX_PER_M, len(title) * 0.73 * core.TEXT_PX, title)
        many = TABS + [("mesh_edit", "DIRECT MESH EDITING"), ("sketch", "SKETCH")]  # more than fit: a second row
        mm = menu(tabs=many)
        rects = [mm.find(("tab", t)).rect for t, _title in many]
        self.assertEqual(len({r[1] for r in rects}), 2)
        self.assertAlmostEqual(mm.height, menu().height + core.ROW_M + core.GAP)

    def test_strip_rows(self):
        self.assertEqual(core.strip_rows([], 1.0), [[]])
        (first, second), = core.strip_rows([0.2, 0.4], 1.0)
        self.assertAlmostEqual(first[0], 0.0)
        self.assertAlmostEqual(first[1] + core.GAP + second[1], 1.0)
        self.assertAlmostEqual(second[1] - first[1], 0.2)  # (what is left is shared)
        rows = core.strip_rows([0.6, 0.6, 5.0], 1.0)
        self.assertEqual([len(row) for row in rows], [1, 1, 1])
        self.assertTrue(all(near(row[0], (0.0, 1.0)) for row in rows))  # (none wider than the room)

    def test_the_note_beside_workspace(self):
        """The Quest's line on what the PC has: beside the heading, whole (it was cut off at "Elec")."""
        self.assertEqual(menu().notes, [])
        mm = quest_menu()
        ((rect, text),) = mm.notes
        heading = [r for r, words in mm.headers if words == "WORKSPACE"][0]
        self.assertEqual(rect[1], heading[1])
        self.assertAlmostEqual(rect[0], heading[0] + heading[2])
        self.assertLessEqual(rect[0] + rect[2], mm.width)
        # (its bold capitals as wide as in the PC's font, which cut it to WORKSPAC)
        self.assertLessEqual(len("WORKSPACE") * 0.75 * core.SMALL_TEXT_PX, heading[2] * core.PX_PER_M - 4)
        self.assertGreater([r for r, words in menu().headers if words == "WORKSPACE"][0][2], 0.4)  # (no note: no limit)
        self.assertLessEqual(len(text) * 0.48 * core.SMALL_TEXT_PX, rect[2] * core.PX_PER_M)
        self.assertAlmostEqual(mm.height, quest_menu(note="").height)  # (no row of its own)

    def test_close_vr_is_quit_on_the_quest(self):
        # (QUEST HOOK: quest_mode sets QUIT_LABEL; None on a PC)
        self.assertIsNone(core.QUIT_LABEL)
        close = menu().find(("close_vr",))
        self.assertEqual(close.label, "Close VR")
        mm = quest_menu()
        quit_ = mm.find(("close_vr",))
        self.assertEqual((quit_.label, quit_.kind), ("Quit Fission 180", "action"))
        self.assertGreater(letters_that_fit(quit_), len(quit_.label))
        self.assertIs(mm.buttons[-1], quit_)  # (the last one)

    def test_passthrough_only_where_the_headset_can_show_the_room(self):
        """Luca, 2026-12-15 (Fission on the Quest itself): "the keying option is there, but there
        is no pass-through option". None: the headset cannot show the real room (no button)."""
        pc = menu()
        self.assertIsNone(pc.find(("passthrough",)))
        for shown in (False, True):
            quest = menu(passthrough=shown)
            button = quest.find(("passthrough",))
            self.assertIsNotNone(button)
            self.assertEqual((button.kind, button.label, button.checked), ("toggle", core.PASSTHROUGH_SHORT, shown))
            self.assertGreater(letters_that_fit(button), len(button.label) + 2)  # (its tick too)
            self.assertEqual(button.rect[1], quest.find(("reset",)).rect[1])
            self.assertAlmostEqual(quest.height, pc.height)
            self.assertEqual(len(quest.buttons), len(pc.buttons) + 1)

    def test_every_name_fits(self):
        for mm in (menu(docs=[]), quest_menu(docs=[])):
            for b in mm.buttons:
                if b.kind in ("choice", "quick") or b.label == "×":
                    continue  # (the tabs: test_the_toolbar_tabs_on_one_row; quick: an icon over a short word)
                extra = {"toggle": 2, "sub": 1, "page": 1}.get(b.kind, 0)  # (its tick or its arrow)
                self.assertGreaterEqual(letters_that_fit(b, 0.016 if b.action == ("view_page",) else 0.0),
                                        len(b.label) + extra, b.label)

    def test_the_ai_panel(self):
        """Luca, 2026-12-14: "I'd like to be able to open the AI tab and see the AI working in
        real time in VR": a button of its own under the toolbar tabs, ticked while the AI panel
        shows; the same button closes it."""
        mm = menu()
        button = mm.find(("ai_panel",))
        self.assertIsNotNone(button)
        self.assertEqual(button.kind, "toggle")
        self.assertEqual(button.label, core.AI_LABEL)
        self.assertFalse(button.checked)
        self.assertTrue(menu(ai=True).find(("ai_panel",)).checked)
        self.assertLess(mm.find(("tab", "utilities")).rect[1], button.rect[1])

    def test_hit_gives_the_button(self):
        mm = menu()
        for b in mm.buttons:
            self.assertIs(mm.hit(*centre(b)), b, b.action)
        self.assertIsNone(mm.hit(-0.01, 0.01))
        self.assertIsNone(mm.hit(mm.width / 2, mm.height + 0.01))

    def test_buttons_inside_and_apart(self):
        many = ["D%d" % i for i in range(9)]
        for mm in (menu(), quest_menu(), menu(docs=many), quest_menu(docs=many, tabs=TABS + [("sketch", "SKETCH")])):
            for b in mm.buttons:
                x, y, w, h = b.rect
                self.assertGreaterEqual(x, 0.0)
                self.assertGreaterEqual(y, 0.0)
                self.assertLessEqual(x + w, mm.width + 1e-9)
                self.assertLessEqual(y + h, mm.height + 1e-9)
            for a in mm.buttons:
                for other in [b.rect for b in mm.buttons if b is not a] + [r for r, _t in mm.headers + mm.notes]:
                    ax, ay, aw, ah = a.rect
                    bx, by, bw, bh = other
                    apart = (ax + aw <= bx + 1e-9 or bx + bw <= ax + 1e-9 or ay + ah <= by + 1e-9
                             or by + bh <= ay + 1e-9)
                    self.assertTrue(apart, (a.action, other))

    def test_what_is_ticked(self):
        mm = menu(current_workspace="simulation", current_tab="mesh", hologram=True, key=(0, 255, 0))
        ticked = sorted(b.action for b in mm.buttons if b.checked)
        self.assertEqual(
            ticked,
            sorted([("doc", 1), ("workspace", "simulation"), ("tab", "mesh"), ("hologram",)]),
        )
        self.assertEqual(mm.find(("vr_page",)).value, (0, 255, 0))  # (its swatch: the key)
        self.assertIsNone(menu(key=None).find(("vr_page",)).value)  # keying off

    def test_readable(self):
        self.assertGreaterEqual(core.TEXT_PX, 14)
        self.assertGreaterEqual(core.SMALL_TEXT_PX, 14)
        self.assertGreaterEqual(core.ROW_M * core.PX_PER_M, core.TEXT_PX * 1.5)

    def test_document_rows_and_scrolling(self):
        docs = ["D%d" % i for i in range(11)]  # four rows of three
        shown = lambda mm: sorted(b.action[1] for b in mm.buttons if b.action[0] == "doc")  # noqa: E731
        mm = menu(docs=docs, current_doc=0, doc_rows=2)
        self.assertEqual(shown(mm), list(range(6)))
        self.assertEqual(mm.scroll_limit, 2)
        later = menu(docs=docs, current_doc=0, doc_rows=2, scroll=1)
        self.assertEqual(shown(later), list(range(3, 9)))  # (a row at a time)
        self.assertEqual(later.height, mm.height)  # scrolling never changes the panel's size
        clamped = menu(docs=docs, current_doc=0, doc_rows=2, scroll=99)
        self.assertEqual((clamped.scroll, shown(clamped)), (2, list(range(6, 11))))
        self.assertGreater(mm.height, menu(docs=docs, doc_rows=1).height)

    def test_the_design_in_front_is_among_those_shown(self):
        docs = ["D%d" % i for i in range(11)]
        for start in range(3):
            for current in range(len(docs)):
                scroll = core.doc_scroll(current, start, 2)
                mm = menu(docs=docs, current_doc=current, doc_rows=2, scroll=scroll)
                self.assertEqual(mm.scroll, scroll)
                self.assertTrue(mm.find(("doc", current)).checked, (start, current))
        self.assertEqual(core.doc_scroll(4, 1, 2), 1)  # (shown already: stays where it is)
        self.assertEqual(core.doc_scroll(-1, 1, 2), 1)  # (no design in front)

    def test_default_room_for_documents(self):
        self.assertEqual([core.doc_rows_for(n) for n in (0, 1, 3)], [core.MIN_DOC_ROWS] * 3)
        self.assertEqual(core.doc_rows_for(4), 2)
        self.assertEqual(core.doc_rows_for(40), core.MAX_DOC_ROWS)

    def test_styles(self):
        self.assertEqual(dict((n, i) for n, _l, i in core.DRAW_STYLES),
                         {"as_is": 0, "shaded": 5, "wireframe": 2, "flat_lines": 6, "hidden_line": 3})

    def test_menu_pose(self):
        mm = menu()
        pose = core.menu_pose(core.PALETTE_FRAME, mm.width, mm.height)
        left_edge = core.in_controller(core.PALETTE_FRAME, core.MENU_GAP, 0.0)
        right = m.qrot(core.PALETTE_FRAME[1], (1, 0, 0))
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

    def test_a_part_of_the_menu_stays_together(self):
        """Each part between the desktop menu's separators is a list of its own, read downwards, never cut in two."""
        fm = core.FileMenu(FILE)
        rect = dict((b.label, b.rect) for b in file_entries(fm))
        for part in (["New Design", "New Drawing", "Open"], ["Save", "Save As", "Version History"]):
            self.assertEqual(len({rect[name][0] for name in part}), 1, part)  # one under the other
            for above, under in zip(part, part[1:]):
                self.assertAlmostEqual(rect[under][1] - rect[above][1], core.ROW_M + core.GAP)
        # the parts beside one another, in the menu's order
        places = [(rect[name][0], rect[name][1]) for name in ("Home", "New Design", "Save")]
        self.assertEqual(places, sorted(places))
        self.assertGreater(len({x for x, _y in places}), 1)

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
        self.assertLess(fm.height, 0.46)
        self.assertLess(fm.height, fm.width)  # (never a scroll)
        self.assertGreaterEqual(letters_that_fit(entries[0], 0.016), max(len(b.label) for b in entries))

    def test_its_pose_keeps_the_menus_corner(self):
        fm, mm = core.FileMenu(FILE), menu()
        a = core.menu_pose(core.PALETTE_FRAME, fm.width, fm.height)
        b = core.menu_pose(core.PALETTE_FRAME, mm.width, mm.height)
        corner = lambda pose, w, h: m.add(pose[0], m.qrot(pose[1], (-w / 2, h / 2, 0.0)))  # noqa: E731
        self.assertTrue(all(near(p, q) for p, q in zip(corner(a, fm.width, fm.height), corner(b, mm.width, mm.height))))


# -- the ≡ menu's Messages page: what VR's message line said, and Fission's report ---------------------

MESSAGES = [("12:00:03", "refusal", "Line cannot start here (it needs something selected or another kind of "
                                    "design)."),
            ("12:00:02", "info", "Midpoint Line: click the middle"),
            ("12:00:01", "error", "Fillet1 failed: The edges could not be rounded.")]


class MessagesPage(unittest.TestCase):
    """Messages (Luca's finish audit: in the headset the report view is never seen): the ≡ menu's
    last button opens a page with the last messages, newest first, Back at its top."""

    def test_the_menus_button(self):
        button = menu().find(("messages_page",))
        self.assertEqual(button.label, core.MESSAGES_LABEL)
        self.assertEqual(button.kind, "sub")  # (an arrow: it opens a page)

    def test_newest_first_time_beside_the_first_line(self):
        page = core.MessagesMenu(MESSAGES)
        texts = [text for _rect, _stamp, text, _kind in page.lines]
        stamps = [stamp for _rect, stamp, _text, _kind in page.lines]
        self.assertEqual(stamps[0], "12:00:03")
        self.assertTrue(texts[0].startswith("Line cannot start here"))
        joined = " ".join(texts)
        self.assertIn("Midpoint Line: click the middle", joined)
        self.assertLess(joined.index("Line cannot"), joined.index("Midpoint"))
        self.assertLess(joined.index("Midpoint"), joined.index("Fillet1"))
        kinds = [kind for _rect, _stamp, _text, kind in page.lines]
        self.assertEqual(kinds[0], "refusal")
        self.assertEqual(kinds[-1], "error")
        self.assertEqual(sorted(s for s in stamps if s), ["12:00:01", "12:00:02", "12:00:03"])

    def test_lines_fit_the_page(self):
        long = [("12:00:00", "info", " ".join(["word"] * 80))]
        page = core.MessagesMenu(long)
        chars = core.message_chars()
        self.assertGreaterEqual(chars, 60)
        self.assertEqual(len(page.lines), core.MESSAGE_LINES)  # (a message takes at most three lines)
        for (x, y, w, h), _stamp, text, _kind in page.lines:
            self.assertLessEqual(len(text), chars)
            self.assertLessEqual(x + w, page.width + 1e-9)
            self.assertLessEqual(y + h, page.height + 1e-9)
            # readable: the text fits beside the time column (an average letter a little over half
            # the text's height)
            self.assertLessEqual(len(text) * 0.55 * core.SMALL_TEXT_PX,
                                 (w - core.STAMP_M) * core.PX_PER_M - 22 + 1e-9)

    def test_scrolls_with_the_stick_and_never_changes_size(self):
        many = [("12:00:%02d" % (i % 60), "info", "message %d" % i) for i in range(40)]
        page = core.MessagesMenu(many)
        self.assertEqual(len(page.lines), core.MESSAGE_ROWS)
        self.assertEqual(page.scroll_limit, 40 - core.MESSAGE_ROWS)
        later = core.MessagesMenu(many, scroll=5)
        self.assertEqual(later.lines[0][2], "message 5")
        self.assertEqual(later.height, page.height)
        self.assertEqual(core.MessagesMenu(many, scroll=999).scroll, page.scroll_limit)
        self.assertEqual(core.MessagesMenu([]).height, page.height)  # (as tall empty: no new panel)

    def test_empty(self):
        page = core.MessagesMenu([])
        self.assertEqual([kind for _r, _s, _t, kind in page.lines], ["empty"])
        self.assertEqual(page.lines[0][2], core.EMPTY_MESSAGES)

    def test_back_at_the_top_and_hit(self):
        page = core.MessagesMenu(MESSAGES)
        back = page.find(("back",))
        self.assertIsNotNone(back)
        self.assertIs(page.hit(*centre(back)), back)
        self.assertTrue(all(back.rect[1] + back.rect[3] <= rect[1] + 1e-9 for rect, _s, _t, _k in page.lines))
        self.assertTrue(any(text == "MESSAGES" for _rect, text in page.headers))
        self.assertLess(page.height, 0.6)  # fits in front of you at arm's length


# -- the ≡ menu's View page: the desktop's navigation bar (ribbon_config.NAV_BAR) ---------------------


def nav_bar():
    from fission180 import ribbon_config as cfg

    return cfg.NAV_BAR


def nav_items(entries, path=(), names=()):
    """Every entry of the navigation bar (not separators or sub-menus): [(index path, label path,
    config entry)], depth first, as the desktop's bar and its drop-downs show them."""
    out = []
    for i, entry in enumerate(entries):
        if entry is None:
            continue
        if "submenu" in entry:
            out += nav_items(entry["submenu"], path + (i,), names + (entry["label"],))
        else:
            out.append((path + (i,), names + (entry["label"],), entry))
    return out


def view_entries(state=None, greyed=()):
    """The bar's entries as vr_menus hands them over: state {label: on} (ticks), greyed labels."""
    state = state or {}
    calls = []

    def read(entry, path):
        calls.append(path)
        spec = entry.get("checked") or entry.get("toggle")
        return entry["label"] not in greyed, (state.get(entry["label"], False) if spec else None)

    entries = core.nav_entries(nav_bar(), read)
    return entries, calls


def all_pages(entries, buttons=None):
    """Every View page (the top one and each sub-menu opened as a page), depth first; buttons: a
    list that gets every page's buttons, a sub-menu's page's in place of its button (the bar's
    order)."""
    pages = []

    def visit(path):
        page = core.ViewMenu(entries, path)
        pages.append(page)
        for b in page.buttons:
            if b.action[0] == "nav_open":
                visit(b.action[1])
            elif buttons is not None:
                buttons.append(b)

    visit(())
    return pages


def entry_at(entries, path):
    for i in path[:-1]:
        entries = entries[i]["submenu"]
    return entries[path[-1]]


class ViewPageModel(unittest.TestCase):
    """The navigation bar floats over the desktop's 3D view, so VR never shows it (the VR audit,
    item 8): the ≡ menu has a View page built from the same list (ribbon_config.NAV_BAR), as its
    File page is built from FILE_MENU, so it can never drift from the desktop."""

    def test_the_main_page_has_its_row(self):
        mm = menu()
        row = mm.find(("view_page",))
        self.assertIsNotNone(row)
        self.assertEqual(row.kind, "sub")
        self.assertEqual(row.label, core.VIEW_LABEL)
        self.assertLess(mm.find(("tab", "utilities")).rect[1], row.rect[1])

    def test_the_draw_styles(self):
        """VR's own draw style: chosen on the first of these pages, the one in use lit."""
        entries, _calls = view_entries()
        page = core.ViewMenu(entries, (), "wireframe")
        styles = [b for b in page.buttons if b.action[0] == "style"]
        self.assertEqual([(b.action[1], b.label) for b in styles], [(n, label) for n, label, _i in core.DRAW_STYLES])
        self.assertEqual([b.action[1] for b in styles if b.checked], ["wireframe"])
        self.assertTrue(all(b.enabled for b in styles))
        self.assertIn("DRAW STYLE", [text for _rect, text in page.headers])
        self.assertLess(page.height, 0.36)
        for other in (core.ViewMenu(entries), core.ViewMenu(entries, self.path("Display Settings"), "wireframe")):
            self.assertFalse([b for b in other.buttons if b.action[0] == "style"])

    def test_groups_in_rows_or_side_by_side(self):
        blocks = [("ONE", ["a", "b"]), ("", ["c"]), ("TWO", list("defgh"))]
        for make in (core.in_rows, core.in_columns):
            placed, headings, end = make(blocks, 0.1, 0.4, 3)
            self.assertEqual([what for _r, what in placed], list("abcdefgh"))  # once each, in order
            self.assertEqual([text for _r, text in headings], ["ONE", "TWO"])
            rects = [r for r, _what in placed]
            self.assertAlmostEqual(max(y + h for _x, y, _w, h in rects), end)
            self.assertTrue(all(x >= core.PAD - 1e-9 and x + w <= core.PAD + 0.4 + 1e-9 for x, _y, w, _h in rects))
        rows, columns = core.in_rows(blocks, 0.1, 0.4, 3), core.in_columns(blocks, 0.1, 0.4, 3)
        self.assertEqual(core.lower(blocks, 0.1, 0.4, 3)[2], min(rows[2], columns[2]))
        xs = [r[0] for r, _what in columns[0]]
        self.assertEqual(len(set(xs[3:])), 1)  # (TWO's five under one another)
        # shared out so that the longest column is as short as it can be
        blocks = [("", ["x"] * n) for n in (4, 1, 1, 4, 2, 2)]
        end = core.in_columns(blocks, 0.0, 0.4, 3)[2]
        self.assertAlmostEqual(end, core.in_rows([("", ["x"] * 4), ("", ["x"])], 0.0, 0.4, 1)[2])
        self.assertEqual(core.in_columns([], 0.2, 0.4, 3)[:2], ([], []))

    def test_nav_entries_from_the_bar(self):
        entries, calls = view_entries()
        self.assertEqual(len(entries), len(nav_bar()))
        for entry, conf in zip(entries, nav_bar()):
            self.assertEqual(entry[1], conf["label"])
            self.assertEqual(entry[0], "sub" if "submenu" in conf else "item")
        # read is asked about every entry, with its place in the bar (separators counted)
        self.assertEqual(sorted(calls), sorted(p for p, _n, _e in nav_items(nav_bar())))
        self.assertTrue(all(isinstance(p, tuple) for p in calls))
        # what kind of tick: one of a sub-menu's choices, on / off by itself, or none
        style = core.nav_level(entries, self.path("Display Settings", "Visual Style"))[1]
        self.assertEqual({e[4] for e in style}, {"choice"})
        grid = core.nav_level(entries, self.path("Grid and Snaps"))[1]
        marks = dict((e[1], e[4]) for e in grid if e is not None)
        self.assertEqual(marks["Snap to Grid"], "toggle")
        self.assertIsNone(marks["Grid Settings"])
        self.assertIsNone(marks["Set Increments"])

    def path(self, *names):
        """The index path of a sub-menu or an entry, from its labels."""
        entries, path = nav_bar(), ()
        for name in names:
            i = [k for k, e in enumerate(entries) if e is not None and e["label"] == name][0]
            path += (i,)
            entries = entries[i].get("submenu", [])
        return path

    def test_every_entry_of_the_bar_is_there(self):
        entries, _calls = view_entries()
        buttons = []
        pages = all_pages(entries, buttons)
        found = [b for b in buttons if b.action[0] == "nav"]
        want = nav_items(nav_bar())
        self.assertEqual([b.action[1] for b in found], [p for p, _n, _e in want])  # once each, in the bar's order
        for b in found:
            self.assertEqual(b.label, entry_at(nav_bar(), b.action[1])["label"])
        # every sub-menu: a section of its page (its name as the heading) or a page of its own
        subs = []

        def walk(level, path=()):
            for i, e in enumerate(level):
                if e is not None and "submenu" in e:
                    subs.append((path + (i,), e["label"]))
                    walk(e["submenu"], path + (i,))

        walk(nav_bar())
        opened = {b.action[1] for page in pages for b in page.buttons if b.action[0] == "nav_open"}
        headings = {text for page in pages for _rect, text in page.headers}
        for path, label in subs:
            self.assertTrue(path in opened or label.upper() in headings, label)

    def test_ticks_follow_the_state(self):
        for on in (True, False):
            entries, _ = view_entries({"Snap to Grid": on, "Wireframe": True, "Incremental Move": not on})
            top = core.ViewMenu(entries)
            snap = top.find(("nav", self.path("Grid and Snaps", "Snap to Grid")))
            self.assertIsNotNone(snap)  # (Grid and Snaps is shown on the View page itself)
            self.assertEqual((snap.checked, snap.value), (on, "toggle"))
            inc = top.find(("nav", self.path("Grid and Snaps", "Incremental Move")))
            self.assertEqual(inc.checked, not on)
            self.assertFalse(top.find(("nav", self.path("Grid and Snaps", "Grid Settings"))).checked)
        styles = [b for page in all_pages(entries) for b in page.buttons if b.action[0] == "nav"
                  and b.action[1][:-1] == self.path("Display Settings", "Visual Style")]
        self.assertEqual(len(styles), 6)
        self.assertEqual([b.label for b in styles if b.checked], ["Wireframe"])
        self.assertEqual({b.value for b in styles}, {"choice"})

    def test_greyed_as_the_desktop(self):
        entries, _ = view_entries(greyed=("Ambient Occlusion", "Look At"))
        buttons = {b.label: b for page in all_pages(entries) for b in page.buttons if b.action[0] == "nav"}
        self.assertFalse(buttons["Ambient Occlusion"].enabled)
        self.assertFalse(buttons["Look At"].enabled)
        self.assertTrue(buttons["Snap to Grid"].enabled)

    def test_back_and_the_title(self):
        entries, _ = view_entries()
        top = core.ViewMenu(entries)
        back = top.find(("back",))
        self.assertIsNotNone(back)
        self.assertTrue(all(back.rect[1] + back.rect[3] <= b.rect[1] + 1e-9 for b in top.buttons if b is not back))
        self.assertEqual(top.path, ())
        self.assertIn(core.VIEW_TITLE, [text for _rect, text in top.headers])
        deeper = core.ViewMenu(entries, self.path("Display Settings"))
        self.assertIn(core.VIEW_TITLE + " › DISPLAY SETTINGS", [text for _rect, text in deeper.headers])
        # the left trigger or Back: one page up, from the top page to the ≡ menu
        self.assertEqual(core.view_back(self.path("Display Settings", "Visual Style")),
                         ("view", self.path("Display Settings")))
        self.assertEqual(core.view_back(self.path("Display Settings")), ("view", ()))
        self.assertEqual(core.view_back(()), ("main", ()))

    def test_a_path_that_leads_nowhere_is_the_top(self):
        entries, _ = view_entries()
        for path in ((99,), (0, 99), self.path("Look At"), self.path("Grid and Snaps", "Snap to Grid")):
            self.assertEqual(core.ViewMenu(entries, path).path, ())
            self.assertEqual(core.nav_level(entries, path), ((), entries))

    def test_sections_on_the_page_and_pages_when_too_tall(self):
        entries, _ = view_entries()
        top = core.ViewMenu(entries)
        self.assertTrue(top.inline)
        headings = [text for _rect, text in top.headers]
        for name in ("ORBIT", "ZOOM", "GRID AND SNAPS", "VIEWPORTS"):
            self.assertIn(name, headings)
        # Display Settings holds sub-menus: a page of its own
        self.assertIsNotNone(top.find(("nav_open", self.path("Display Settings"))))
        # its six sub-menus in place would be too tall: each a page of its own
        display = core.ViewMenu(entries, self.path("Display Settings"))
        self.assertFalse(display.inline)
        for name in ("Visual Style", "Environment", "Effects", "Object Visibility", "Camera"):
            self.assertIsNotNone(display.find(("nav_open", self.path("Display Settings", name))), name)
        self.assertIsNotNone(display.find(("nav", self.path("Display Settings", "Ground Plane Offset"))))

    def test_inside_apart_hit_fits_and_reads(self):
        entries, _ = view_entries()
        for page in all_pages(entries):
            self.assertLessEqual(page.height, core.VIEW_MAX_H + 1e-9)
            self.assertEqual((page.scroll_limit, page.doc_rows), (0, 0))
            for b in page.buttons:
                x, y, w, h = b.rect
                self.assertTrue(0 <= x and x + w <= page.width + 1e-9 and 0 <= y and y + h <= page.height + 1e-9)
                self.assertIs(page.hit(*centre(b)), b, b.action)
            for a in page.buttons:
                for b in page.buttons:
                    if a is b:
                        continue
                    ax, ay, aw, ah = a.rect
                    bx, by, bw, bh = b.rect
                    apart = (ax + aw <= bx + 1e-9 or bx + bw <= ax + 1e-9 or ay + ah <= by + 1e-9
                             or by + bh <= ay + 1e-9)
                    self.assertTrue(apart, (a.action, b.action))
            for (hx, hy, hw, hh), text in page.headers:  # headings never under a button
                for b in page.buttons:
                    x, y, w, h = b.rect
                    self.assertTrue(x + w <= hx + 1e-9 or hx + hw <= x + 1e-9 or y + h <= hy + 1e-9
                                    or hy + hh <= y + 1e-9, (text, b.action))
            # room for the longest name beside its icon and the tick (about 0.55 of the text's height a letter)
            for b in page.buttons:
                if b.kind in ("nav", "sub"):
                    room = b.rect[2] * core.PX_PER_M - 0.016 * core.PX_PER_M - 22
                    letters = len(b.label) + (2 if b.value == "toggle" else 0) + (2 if b.kind == "sub" else 0)
                    self.assertGreaterEqual(room, 0.55 * core.TEXT_PX * letters, b.label)
        self.assertIsNone(core.ViewMenu(entries).hit(-0.01, 0.01))

    def test_its_pose_keeps_the_menus_corner(self):
        entries, _ = view_entries()
        vm_, mm = core.ViewMenu(entries), menu()
        a = core.menu_pose(core.PALETTE_FRAME, vm_.width, vm_.height)
        b = core.menu_pose(core.PALETTE_FRAME, mm.width, mm.height)
        corner = lambda pose, w, h: m.add(pose[0], m.qrot(pose[1], (-w / 2, h / 2, 0.0)))  # noqa: E731
        self.assertTrue(all(near(p, q) for p, q in zip(corner(a, vm_.width, vm_.height),
                                                        corner(b, mm.width, mm.height))))


# -- the ≡ menu's VR page: the green screen, the skybox, smoothing ------------------------------------


def vr_page(**kw):
    args = dict(rgb=(0, 255, 0), keying=True, skybox="off", smoothing="normal")
    args.update(kw)
    return core.VrMenu(**args)


class VrPage(unittest.TestCase):
    """Luca: "a color selection wheel or sliders to select the different amounts of red, green,
    and blue. That's technically how virtual desktop does it. So if we're able to match the
    values, then we would have a perfect green screen." The ≡ menu's VR section opens it."""

    def test_every_control(self):
        page = vr_page()
        actions = [b.action for b in page.buttons]
        self.assertIn(("back",), actions)
        self.assertIn(("keying",), actions)
        for name in ("green", "blue", "magenta", "black"):
            self.assertIn(("preset", name), actions)
        for i in range(3):
            self.assertIn(("rgb", i), actions)
        for name in ("off", "gradient", "vaporwave", "matrix", "city"):
            self.assertIn(("skybox", name), actions)
        for name in ("off", "normal", "strong"):
            self.assertIn(("smoothing", name), actions)
        self.assertTrue(any(text == core.VR_PAGE_LABEL.upper() for _rect, text in page.headers))

    def test_passthrough_beside_keying_only_where_offered(self):
        page = vr_page()
        self.assertIsNone(page.find(("passthrough",)))
        self.assertFalse(any(text == "YOUR ROOM" for _rect, text in page.headers))
        on = vr_page(keying=False, passthrough=True)
        switch = on.find(("passthrough",))
        self.assertEqual((switch.kind, switch.label, switch.checked), ("toggle", core.PASSTHROUGH_LABEL, True))
        self.assertGreater(letters_that_fit(switch), len(switch.label) + 2)
        self.assertTrue(any(text == "YOUR ROOM" for _rect, text in on.headers))
        self.assertEqual(on.note[1], core.NOTE_PASSTHROUGH_ON)  # (keying off: the room, not a dark void)
        self.assertLess(switch.rect[1], on.find(("keying",)).rect[1])  # (above GREEN SCREEN)
        self.assertAlmostEqual(on.find(("keying",)).rect[0], switch.rect[0])  # (in the same column as Keying)
        self.assertGreater(on.height, page.height)
        off = vr_page(keying=True, passthrough=False)
        self.assertFalse(off.find(("passthrough",)).checked)
        self.assertEqual(off.note[1], core.NOTE_MATCH)
        self.assertEqual(vr_page(keying=False, passthrough=False).note[1], core.NOTE_OFF)

    def test_keep_moving_only_where_the_module_can(self):
        self.assertEqual([b for b in vr_page().buttons if b.action == ("keep_moving",)], [])
        for on in (True, False):
            page = vr_page(keep_moving=on)
            row = next(b for b in page.buttons if b.action == ("keep_moving",))
            self.assertEqual((row.label, row.kind, row.checked), (core.KEEP_MOVING_LABEL, "toggle", on))
            self.assertGreater(letters_that_fit(row), len(row.label) + 2)
            self.assertGreater(page.height, vr_page().height)
            low = [b for b in page.buttons if b.rect[1] > row.rect[1] and b.rect[1] < row.rect[1] + core.ROW_M
                   and b.rect[0] + b.rect[2] > row.rect[0]]
            self.assertEqual(low, [], "nothing drawn over it")

    def test_controller_size_choices(self):
        # Luca (2026-12-13): the controllers are "a tad bit small" (vr_settings_core.CONTROLLER_SIZES)
        page = vr_page(controller_size=1.2)
        sizes = [b for b in page.buttons if b.action[0] == "controller_size"]
        self.assertEqual([b.action[1] for b in sizes], [s for s, _l in core.CONTROLLER_SIZES])
        self.assertEqual([b.action[1] for b in sizes if b.checked], [1.2])
        self.assertTrue(any(text == "CONTROLLER SIZE" for _rect, text in page.headers))
        default = vr_page()
        self.assertEqual([b.action[1] for b in default.buttons if b.action[0] == "controller_size" and b.checked],
                         [core.DEFAULT_CONTROLLER_SIZE])
        self.assertGreater(page.height, vr_page().height - 1e-9)  # (fits: the page grows with it)

    def test_controller_position(self):
        # Luca (2026-12-13): "their location in real space is definitely off": nudged here, half a
        # centimetre a press, on top of the runtime's own fix (vr_settings_core.controller_fit_m)
        page = vr_page(controller_fit=(1.5, -0.5))
        self.assertTrue(any(text == "CONTROLLER POSITION" for _rect, text in page.headers))
        actions = [b.action for b in page.buttons if b.action[0] == "controller_fit"]
        self.assertEqual(actions, [("controller_fit", "up", -1), ("controller_fit", "up", 0), ("controller_fit", "up", 1),
                                   ("controller_fit", "forward", -1), ("controller_fit", "forward", 0),
                                   ("controller_fit", "forward", 1)])
        labels = [b.label for b in page.buttons if b.action[0] == "controller_fit"]
        self.assertEqual(labels, ["Lower", "Up +1.5 cm", "Higher", "Back", "Fwd -0.5 cm", "Forward"])
        self.assertEqual(vr_page().find(("controller_fit", "up", 0)).label, "Up 0.0 cm")
        self.assertGreater(page.height, vr_page(controller_fit=None).height - 1e-9)

    def test_presets(self):
        self.assertEqual(dict((n, rgb) for n, _l, rgb in core.KEY_PRESETS),
                         {"green": (0, 255, 0), "blue": (0, 0, 255), "magenta": (255, 0, 255), "black": (0, 0, 0)})
        page = vr_page(rgb=(255, 0, 255))
        self.assertEqual([b.action for b in page.buttons if b.kind == "swatch" and b.checked], [("preset", "magenta")])
        self.assertEqual(page.find(("preset", "blue")).value, (0, 0, 255))
        self.assertFalse([b for b in vr_page(rgb=(1, 254, 0)).buttons if b.kind == "swatch" and b.checked])

    def test_sliders_show_their_numbers(self):
        page = vr_page(rgb=(12, 200, 255))
        sliders = [b for b in page.buttons if b.kind == "slider"]
        self.assertEqual([b.label for b in sliders], ["R", "G", "B"])
        self.assertEqual([b.value for b in sliders], [12, 200, 255])
        self.assertEqual([text for _rect, text in page.numbers], ["12", "200", "255"])
        self.assertEqual(page.rgb, (12, 200, 255))
        # one above the other, the swatch beside them
        ys = [b.rect[1] for b in sliders]
        self.assertEqual(ys, sorted(ys))
        sx, sy, sw, sh = page.swatch
        self.assertGreaterEqual(sx, max(b.rect[0] + b.rect[2] for b in sliders))
        self.assertLessEqual(sy, ys[0] + 1e-9)
        self.assertGreaterEqual(sy + sh, ys[-1] + sliders[-1].rect[3] - 1e-9)

    def test_a_slider_from_end_to_end(self):
        page = vr_page()
        red = page.find(("rgb", 0))
        x, y, w, h = red.rect
        self.assertEqual(page.slider_value(red, x), 0)
        self.assertEqual(page.slider_value(red, x + w), 255)
        self.assertEqual(page.slider_value(red, x + w / 2.0), 128)
        self.assertEqual(page.slider_value(red, x - 0.05), 0)  # (dragged past the end)
        self.assertEqual(page.slider_value(red, x + w + 0.05), 255)
        # where its knob is drawn and the value agree
        for value in (0, 77, 255):
            self.assertEqual(page.slider_value(red, core.knob_x(red, value)), value)

    def test_the_focused_slider_is_lit(self):
        page = vr_page(focus=1)
        self.assertEqual([b.action for b in page.buttons if b.kind == "slider" and b.checked], [("rgb", 1)])
        self.assertFalse([b for b in vr_page().buttons if b.kind == "slider" and b.checked])

    def test_what_is_ticked(self):
        page = vr_page(keying=True, skybox="matrix", smoothing="strong")
        ticked = sorted(b.action for b in page.buttons if b.checked)
        self.assertEqual(ticked, sorted([("keying",), ("preset", "green"), ("skybox", "matrix"),
                                         ("smoothing", "strong"), ("controller_size", core.DEFAULT_CONTROLLER_SIZE)]))
        self.assertFalse(vr_page(keying=False).find(("keying",)).checked)

    def test_the_note_line(self):
        warned = vr_page(warning="Near the key: accent")
        rect, text, is_warning = warned.note
        self.assertEqual(text, "Near the key: accent")
        self.assertTrue(is_warning)
        calm = vr_page()
        self.assertFalse(calm.note[2])
        self.assertIn("Virtual Desktop", calm.note[1])
        off = vr_page(keying=False, warning="Near the key: accent")
        self.assertFalse(off.note[2])  # keying off: nothing is keyed, nothing to warn about
        self.assertIn("dark", off.note[1])
        # the line is always there: a warning never changes the page's size (a drag goes on)
        self.assertEqual(warned.height, calm.height)
        self.assertEqual(warned.note[0], calm.note[0])

    def test_skyboxes_from_vr_settings(self):
        page = vr_page(skyboxes=core.choices(("off", "stars"), core.SKYBOXES), skybox="stars")
        self.assertEqual([b.label for b in page.buttons if b.action[0] == "skybox"], ["Off", "Stars"])
        self.assertTrue(page.find(("skybox", "stars")).checked)

    def test_inside_apart_hit_and_readable(self):
        page = vr_page(warning="x")
        for b in page.buttons:
            x, y, w, h = b.rect
            self.assertGreaterEqual(x, 0.0)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(x + w, page.width + 1e-9)
            self.assertLessEqual(y + h, page.height + 1e-9)
            self.assertIs(page.hit(*centre(b)), b, b.action)
        for a in page.buttons:
            for b in page.buttons:
                if a is b:
                    continue
                ax, ay, aw, ah = a.rect
                bx, by, bw, bh = b.rect
                apart = ax + aw <= bx + 1e-9 or bx + bw <= ax + 1e-9 or ay + ah <= by + 1e-9 or by + bh <= ay + 1e-9
                self.assertTrue(apart, (a.action, b.action))
        self.assertIsNone(page.hit(-0.01, 0.01))
        self.assertLess(page.height, 0.6)  # fits in front of you at arm's length
        self.assertGreaterEqual(page.find(("rgb", 0)).rect[3] * core.PX_PER_M, core.TEXT_PX * 1.5)

    def test_its_pose_keeps_the_menus_corner(self):
        page, mm = vr_page(), menu()
        a = core.menu_pose(core.PALETTE_FRAME, page.width, page.height)
        b = core.menu_pose(core.PALETTE_FRAME, mm.width, mm.height)
        corner = lambda pose, w, h: m.add(pose[0], m.qrot(pose[1], (-w / 2, h / 2, 0.0)))  # noqa: E731
        self.assertTrue(near(corner(a, page.width, page.height), corner(b, mm.width, mm.height)))


class Colours(unittest.TestCase):
    def test_clean_rgb(self):
        self.assertEqual(core.clean_rgb((0, 255, 0)), (0, 255, 0))
        self.assertEqual(core.clean_rgb([300, -4, 12.6]), (255, 0, 13))
        self.assertEqual(core.clean_rgb("#ff00ff"), (255, 0, 255))
        self.assertIsNone(core.clean_rgb(None))
        self.assertIsNone(core.clean_rgb("plaid"))
        self.assertIsNone(core.clean_rgb((1, 2)))
        self.assertIsNone(core.clean_rgb((float("nan"), 0, 0)))

    def test_nudge(self):
        self.assertEqual(core.nudge((10, 20, 30), 1, +1), (10, 21, 30))
        self.assertEqual(core.nudge((10, 255, 30), 1, +1), (10, 255, 30))
        self.assertEqual(core.nudge((0, 20, 30), 0, -1), (0, 20, 30))
        self.assertEqual(core.nudge((10, 20, 30), 2, -3), (10, 20, 27))

    def test_warning_text(self):
        self.assertEqual(core.warning_text([]), "")
        self.assertEqual(core.warning_text(None), "")
        text = core.warning_text(["accent", ("primary", "#00ff00"), "secondary", "grid"])
        self.assertIn("accent", text)
        self.assertIn("primary", text)
        self.assertIn("near", text.lower())

    def test_choices(self):
        self.assertEqual(core.choices(None, core.SMOOTHINGS), list(core.SMOOTHINGS))
        self.assertEqual(core.choices(("off", "city"), ()), [("off", "Off"), ("city", "City")])
        self.assertEqual(core.choices((("a", "Ay", 1), ("b", "Bee")), ()), [("a", "Ay"), ("b", "Bee")])
        self.assertEqual(core.choices({"x": 1}, core.SKYBOXES)[0][0], "x")
        self.assertEqual([n for n, _l in core.SKYBOXES], ["off", "gradient", "vaporwave", "matrix", "city"])
        self.assertEqual([n for n, _l in core.SMOOTHINGS], ["off", "normal", "strong"])


class StickNudges(unittest.TestCase):
    """The left stick left / right nudges the highlighted slider by 1 (held: again and again)."""

    def test_a_push_one_step(self):
        n = core.Nudger()
        self.assertEqual(n.update(0.2, 0.0), 0)
        self.assertEqual(n.update(0.8, 0.0), 1)
        self.assertEqual(n.update(0.9, 0.1), 0)  # held: not yet again
        self.assertEqual(n.update(0.1, 0.2), 0)  # let go
        self.assertEqual(n.update(-0.8, 0.3), -1)

    def test_held_it_repeats(self):
        n = core.Nudger()
        self.assertEqual(n.update(1.0, 0.0), 1)
        t = core.NUDGE_DELAY_S + 0.001
        self.assertEqual(n.update(1.0, t), 1)
        self.assertEqual(n.update(1.0, t + core.NUDGE_EVERY_S / 2), 0)
        self.assertEqual(n.update(1.0, t + core.NUDGE_EVERY_S + 0.001), 1)

    def test_a_drift_never_nudges(self):
        n = core.Nudger()
        for t, x in enumerate((0.3, 0.45, -0.4, 0.5)):
            self.assertEqual(n.update(x, t * 0.1), 0)


class NewSettings:
    """vr_settings as the round-2 plan's contracts say (another workstream writes it)."""

    SKYBOXES = ("off", "gradient", "vaporwave", "matrix", "city")

    def __init__(self):
        self.rgb, self.on, self.sky, self.smooth = (0, 255, 0), True, "off", "normal"

    def background_rgb(self):
        return self.rgb

    def set_background_rgb(self, rgb):
        self.rgb = tuple(rgb)

    def keying(self):
        return self.on

    def set_keying(self, on):
        self.on = bool(on)

    def skybox(self):
        return self.sky

    def set_skybox(self, name):
        self.sky = name

    def smoothing(self):
        return self.smooth

    def set_smoothing(self, level):
        self.smooth = level


class PassthroughSettings(NewSettings):
    """vr_settings with passthrough (2026-12-15): off here, to see it change."""

    def __init__(self):
        super().__init__()
        self.passthrough_on = False

    def passthrough(self):
        return self.passthrough_on

    def set_passthrough(self, on):
        self.passthrough_on = bool(on)


class OldSettings:
    """vr_settings before round 2: five named colours, 0..1."""

    def background(self):
        return "blue"

    def background_rgb(self, key=None):
        return (0.0, 0.0, 1.0)


class Broken:
    def __getattr__(self, name):
        def fail(*args):
            raise RuntimeError("broken %s" % name)

        return fail


class Ctx:
    def __init__(self, apply=True):
        self.calls = []
        if apply:
            self.apply_settings = lambda: self.calls.append(("apply_settings",))

    def set_background(self, rgb):
        self.calls.append(("set_background", tuple(rgb)))


class SettingsAdapter(unittest.TestCase):
    def test_the_contracts_api(self):
        module = NewSettings()
        st = core.Settings(module)
        self.assertEqual(st.rgb(), (0, 255, 0))
        st.set_rgb((255, 0, 255))
        self.assertEqual(module.rgb, (255, 0, 255))
        self.assertEqual(st.rgb(), (255, 0, 255))
        st.set_keying(False)
        self.assertFalse(module.on)
        self.assertFalse(st.keying())
        st.set_skybox("matrix")
        self.assertEqual((module.sky, st.skybox()), ("matrix", "matrix"))
        st.set_smoothing("strong")
        self.assertEqual((module.smooth, st.smoothing()), ("strong", "strong"))
        self.assertEqual([n for n, _l in st.skyboxes()], list(NewSettings.SKYBOXES))
        self.assertEqual([n for n, _l in st.smoothings()], ["off", "normal", "strong"])

    def test_passthrough_and_keying_exclude_each_other(self):
        module = NewSettings()  # (keying on; no passthrough of its own: kept here, on by default)
        st = core.Settings(module)
        self.assertTrue(st.passthrough())
        self.assertIsNone(st.passthrough_offer(False), "not offered where the headset cannot")
        self.assertIs(st.passthrough_offer(True), False, "keying wins")
        st.set_passthrough(True)
        self.assertFalse(module.on, "passthrough on turns keying off")
        self.assertIs(st.passthrough_offer(True), True)
        st.set_keying(True)
        self.assertTrue(module.on)
        self.assertFalse(st.passthrough(), "keying on turns passthrough off")
        self.assertIs(st.passthrough_offer(True), False)
        st.set_keying(False)
        self.assertFalse(st.passthrough(), "keying off leaves passthrough as it is")

    def test_passthrough_kept_by_vr_settings(self):
        module = PassthroughSettings()
        st = core.Settings(module)
        self.assertFalse(st.passthrough())
        st.set_passthrough(True)
        self.assertEqual((module.passthrough_on, module.on), (True, False))
        self.assertIs(st.passthrough_offer(True), True)
        st.set_passthrough(False)
        self.assertEqual((module.passthrough_on, module.on), (False, False))
        self.assertIs(st.passthrough_offer(True), False)

    def test_keeping_the_picture_moving(self):
        self.assertIsNone(core.Settings(PassthroughSettings()).keep_moving(), "settings that do not know it")
        self.assertIsNone(core.Settings(None).keep_moving())

        class Module:
            on = True

            def keep_moving(self):
                return self.on

            def set_keep_moving(self, on):
                self.on = on

        module = Module()
        st = core.Settings(module)
        self.assertIs(st.keep_moving(), True)
        st.set_keep_moving(False)
        self.assertEqual((module.on, st.keep_moving()), (False, False))

    def test_apply_asks_vr_to_read_them_again(self):
        ctx = Ctx(apply=True)
        core.Settings(NewSettings()).apply(ctx)
        self.assertEqual(ctx.calls, [("apply_settings",)])

    def test_apply_without_apply_settings_sets_the_background(self):
        ctx = Ctx(apply=False)
        st = core.Settings(NewSettings())
        st.set_rgb((255, 0, 255))
        st.apply(ctx)
        self.assertEqual(ctx.calls, [("set_background", (1.0, 0.0, 1.0))])
        st.set_keying(False)
        st.apply(ctx)
        self.assertEqual(ctx.calls[-1], ("set_background", core.DARK_VOID))

    def test_an_older_vr_settings(self):
        st = core.Settings(OldSettings())
        self.assertEqual(st.rgb(), (0, 0, 255))  # (0..1 there)
        self.assertTrue(st.keying())
        st.set_rgb((12, 34, 56))  # kept here, the room told through set_background
        self.assertEqual(st.rgb(), (12, 34, 56))
        st.set_skybox("city")
        self.assertEqual(st.skybox(), "city")
        self.assertEqual([n for n, _l in st.skyboxes()], [n for n, _l in core.SKYBOXES])
        ctx = Ctx(apply=False)
        st.apply(ctx)
        self.assertEqual(ctx.calls, [("set_background", (12 / 255.0, 34 / 255.0, 56 / 255.0))])

    def test_none_and_broken_never_raise(self):
        for module in (None, Broken()):
            st = core.Settings(module)
            self.assertEqual(st.rgb(), core.DEFAULT_KEY)
            self.assertTrue(st.keying())
            self.assertEqual(st.skybox(), "off")
            self.assertEqual(st.smoothing(), "strong")  # (the default, vr_settings_core's)
            self.assertTrue(st.passthrough())  # (the default, vr_settings_core's)
            st.set_rgb((1, 2, 3))
            st.set_keying(False)
            st.set_skybox("city")
            st.set_smoothing("off")
            self.assertEqual((st.rgb(), st.keying(), st.skybox(), st.smoothing()), ((1, 2, 3), False, "city", "off"))
            st.set_passthrough(False)
            self.assertFalse(st.passthrough())
            self.assertIs(st.passthrough_offer(True), False)
            st.apply(Ctx(apply=False))
            st.apply(Broken())
            st.apply(None)


if __name__ == "__main__":
    unittest.main()
