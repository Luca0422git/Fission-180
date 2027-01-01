# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR pointer layer (fission180/vr_pointer.Layer, the VR port's contract C6): each VR frame it
turns the right controller's laser into the design's millimetres and drives the 3D view's mouse
(a Pointer) with it: right trigger = left button, A = right button, the right stick zooms the VR
world about where the laser hits. Only while no panel has the laser. Runs without FreeCAD: the
Pointer is a fake that writes down what it was asked."""

import math
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_input as vi  # noqa: E402
from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_pointer as vp  # noqa: E402
from fission180 import vr_pointer_core as core  # noqa: E402

AIM = (0.0, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0)  # straight ahead (-Z) from 1.2 m up


class FakePointer:
    def __init__(self, view):
        self.view = view
        self.calls = []
        self.hit_mm = 400.0  # what move() answers: how far along the laser it hits
        self.target = None  # or a design point: move() answers how far along the laser it is
        self.fail = False
        self.hands = []  # the hand's own aims it was given (hand_ray), one a frame
        self.shifts = []  # (button, down, the Shift the layer gave the pointer then)

    def hand_ray(self, origin, direction):
        self.hands.append((origin, direction, len(self.calls)))

    def move(self, origin, direction, pick_mm):
        if self.fail:
            raise RuntimeError("the view is gone")
        self.calls.append(("move", origin, direction, pick_mm))
        if self.target is not None:
            return m.dot(m.sub(self.target, origin), direction)
        return self.hit_mm

    def button(self, name, down):
        self.calls.append(("button", name, down))
        self.shifts.append((name, down, getattr(self, "shift", None)))

    def wheel(self, steps):
        self.calls.append(("wheel", steps))

    def leave(self):
        self.calls.append(("leave",))

    def names(self):
        return [c[0] if c[0] != "button" else (c[1], c[2]) for c in self.calls]


class Laser:
    def __init__(self, origin, direction):
        self.origin = origin
        self.direction = direction
        self.distance = 3.0
        self.claimed = None

    def claim(self, name, distance):
        self.claimed = name
        self.distance = distance


class FakePopup:
    """An open pop-up window (a QMenu, the marking menu) as the pointer layer sees it."""

    def __init__(self, fail=False):
        self.open = True
        self.closes = 0
        self.fail = fail

    def close(self):
        self.closes += 1
        if self.fail:
            raise RuntimeError("the menu is gone")
        self.open = False

    def __call__(self):
        return self if self.open else None


class Driver:
    """A pretend VR app: frames from vr_input, a world at true size, one layer."""

    def __init__(self, view="view-1", popup=None):
        self.made = []
        # (popup: the open pop-up window, or None; none by default, without asking Qt)
        self.layer = vp.Layer(make_pointer=self._make, popup=popup or (lambda: None))
        self.world = m.World()
        self.world.position = (0.0, 1.0, -0.6)
        self.previous = None
        self.time = 0.0
        self.view = view
        self.warnings = []

    def _make(self, view):
        pointer = FakePointer(view)
        self.made.append(pointer)
        return pointer

    @property
    def pointer(self):
        return self.made[-1] if self.made else None

    def frame(self, aim=AIM, claimed=None, laser=True, **right):
        self.time += 1.0 / 72.0
        d = vi.frame_dict(self.time, right=vi.hand_dict(grip=aim, aim=aim, **right))
        self.previous = vi.read(d, self.previous)
        hand = self.previous.hands[1]
        beam = None
        if laser and hand.aim is not None:
            beam = Laser(hand.aim[0], m.forward(hand.aim[1]))
            beam.claimed = claimed
        ctx = types.SimpleNamespace(frame=self.previous, view=self.view, world=self.world, laser=beam)
        self.layer.update(ctx)
        return ctx


class Moves(unittest.TestCase):
    def test_laser_in_design_mm(self):
        drv = Driver()
        ctx = drv.frame()
        kind, origin, direction, pick_mm = drv.pointer.calls[0]
        self.assertEqual(kind, "move")
        want = drv.world.to_design((0.0, 1.2, -0.2))
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(origin, want)))
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(direction, drv.world.dir_to_design((0, 0, -1)))))
        self.assertAlmostEqual(pick_mm, vp.PICK_M * drv.world.mm_per_m())
        # the laser is drawn to where it hits: 400 mm of the design at true size = 0.4 m
        self.assertAlmostEqual(ctx.laser.distance, 0.4)

    def test_hits_nothing(self):
        drv = Driver()
        drv.frame()
        drv.pointer.hit_mm = None
        ctx = drv.frame(aim=(0.01, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0))  # moved off the design
        self.assertEqual(ctx.laser.distance, 3.0)  # left as it was

    def test_scaled_world(self):
        drv = Driver()
        drv.world.scale = 2.0  # twice true size: a metre of the room is 500 mm of the design
        ctx = drv.frame()
        self.assertAlmostEqual(drv.pointer.calls[0][3], vp.PICK_M * 500.0)
        self.assertAlmostEqual(ctx.laser.distance, 0.8)

    def test_claimed_by_a_panel(self):
        drv = Driver()
        drv.frame()
        drv.frame(claimed="panels")
        self.assertEqual(drv.pointer.names(), ["move", "leave"])
        drv.frame(claimed="panels")  # once
        self.assertEqual(drv.pointer.names(), ["move", "leave"])

    def test_no_laser(self):
        drv = Driver()
        drv.frame()
        drv.frame(laser=False)
        self.assertEqual(drv.pointer.names(), ["move", "leave"])

    def test_no_view(self):
        drv = Driver(view=None)
        drv.frame()
        self.assertEqual(drv.made, [])


class Buttons(unittest.TestCase):
    def test_trigger_is_the_left_button(self):
        drv = Driver()
        drv.frame()
        drv.frame(trigger=1.0)
        drv.frame(trigger=1.0)
        drv.frame(trigger=0.0)
        self.assertEqual(
            drv.pointer.names(),
            # (the held, still laser of the third frame sends nothing: see StillLaser)
            ["move", "move", ("left", True), "move", ("left", False)],
        )

    def test_a_is_the_right_button(self):
        # Luca, 2026-12-13: "I propose the A button to be the right click" (A: "primary" on the right)
        self.assertEqual(vi.RIGHT_CLICK, "primary")
        drv = Driver()
        drv.frame(primary=True)
        drv.frame(primary=False)
        self.assertEqual(drv.pointer.names(), ["move", ("right", True), "move", ("right", False)])

    def test_b_is_no_button(self):
        # (B is Shift while held, and its tap is Esc: vr_buttons; never a mouse button)
        drv = Driver()
        drv.frame(secondary=True)
        drv.frame(secondary=True)
        drv.frame(secondary=False)
        self.assertEqual([n for n in drv.pointer.names() if n != "move"], [])
        self.assertFalse(drv.layer.dragging())

    def test_b_held_is_shift(self):
        # Luca, 2026-12-14: B held while the trigger clicks is Shift (a Shift-click adds to the selection)
        drv = Driver()
        drv.frame()
        drv.frame(secondary=True)
        self.assertTrue(drv.pointer.shift, "the events carry Shift while B is held")
        drv.frame(secondary=True, trigger=1.0)
        drv.frame(secondary=True, trigger=0.0)
        drv.frame()
        self.assertFalse(drv.pointer.shift, "B let go: no Shift")
        self.assertEqual(drv.pointer.shifts, [("left", True, True), ("left", False, True)])

    def test_a_click_that_began_with_shift_ends_with_it(self):
        drv = Driver()
        drv.frame()
        drv.frame(secondary=True, trigger=1.0)
        drv.frame(trigger=1.0)  # B let go first
        drv.frame(trigger=0.0)
        self.assertEqual(drv.pointer.shifts, [("left", True, True), ("left", False, True)])
        drv.frame(trigger=1.0)
        drv.frame(trigger=0.0)
        self.assertEqual(drv.pointer.shifts[2:], [("left", True, False), ("left", False, False)],
                         "the next click without B is a plain one")

    def test_press_that_started_on_a_panel(self):
        # the trigger went down while a panel had the laser: no release of a press never sent
        drv = Driver()
        drv.frame(trigger=1.0, claimed="panels")
        drv.frame(trigger=1.0)
        drv.frame(trigger=0.0)  # (a still laser: nothing new to send)
        self.assertEqual(drv.pointer.names(), ["move"])

    def test_panel_takes_the_laser_mid_drag(self):
        drv = Driver()
        drv.frame()
        drv.frame(trigger=1.0)
        self.assertTrue(drv.layer.dragging())
        drv.frame(trigger=1.0, claimed="panels")
        self.assertEqual(drv.pointer.names()[-2:], [("left", False), "leave"])
        self.assertFalse(drv.layer.dragging())

    def test_close_lets_go(self):
        drv = Driver()
        drv.frame(trigger=1.0, primary=True)
        drv.layer.close()
        names = drv.pointer.names()
        self.assertIn(("left", False), names)
        self.assertIn(("right", False), names)
        self.assertEqual(names[-1], "leave")
        drv.layer.close()  # twice is fine
        self.assertEqual(drv.pointer.names(), names)

    def test_new_view(self):
        drv = Driver()
        drv.frame(trigger=1.0)
        first = drv.pointer
        drv.view = "view-2"
        drv.frame(trigger=1.0)
        self.assertEqual(first.names()[-2:], [("left", False), "leave"])
        self.assertIsNot(drv.pointer, first)
        self.assertEqual(drv.pointer.names(), ["move"])  # the held trigger is not pressed again


class PopUps(unittest.TestCase):
    """A press in the 3D scene while a pop-up window is open (a QMenu, Fission's marking menu)
    closes the pop-up and goes no further, as Qt does for a real mouse click outside it: the
    3D view gets neither that press nor its release."""

    def test_the_trigger_closes_the_popup_and_is_swallowed(self):
        popup = FakePopup()
        drv = Driver(popup=popup)
        drv.frame()
        drv.frame(trigger=1.0)
        self.assertEqual(popup.closes, 1)
        self.assertFalse(drv.layer.dragging())
        drv.frame(trigger=1.0, aim=(0.01, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0))  # (held and moved: no drag)
        drv.frame(trigger=0.0)
        self.assertEqual([n for n in drv.pointer.names() if n != "move"], [])  # (the laser still moves)
        # the pop-up gone, the next press goes to the 3D view as always
        drv.frame(trigger=1.0)
        drv.frame(trigger=0.0)
        self.assertEqual(drv.pointer.names()[-3:], [("left", True), "move", ("left", False)])
        self.assertEqual(popup.closes, 1)

    def test_a_closes_it_too(self):
        popup = FakePopup()
        drv = Driver(popup=popup)
        drv.frame(primary=True)
        drv.frame(primary=False)
        self.assertEqual(popup.closes, 1)
        self.assertNotIn(("right", True), drv.pointer.names())
        self.assertNotIn(("right", False), drv.pointer.names())

    def test_a_release_still_goes_out(self):
        # A let go opens the marking menu (on the release): the press it ends went to the view
        popup = FakePopup()
        popup.open = False
        drv = Driver(popup=popup)
        drv.frame(primary=True)
        popup.open = True  # (the release opens it; here it is open already)
        drv.frame(primary=False)
        self.assertEqual(drv.pointer.names(), ["move", ("right", True), "move", ("right", False)])
        self.assertEqual(popup.closes, 0)

    def test_not_when_a_panel_has_the_laser(self):
        # (a press on a panel is the panels' to handle: a click on the pop-up's own panel)
        popup = FakePopup()
        drv = Driver(popup=popup)
        drv.frame()
        drv.frame(trigger=1.0, claimed="panels")
        self.assertEqual(popup.closes, 0)

    def test_with_a_flat_page_in_front_a_press_at_nothing_closes_it_too(self):
        for press in (dict(trigger=1.0), dict(primary=True)):
            popup = FakePopup()
            drv = Driver(view=None, popup=popup)
            drv.frame()
            self.assertEqual(popup.closes, 0)
            drv.frame(**press)
            self.assertEqual(popup.closes, 1)
            drv.frame(**press)  # (held)
            self.assertEqual(popup.closes, 1)
        self.assertEqual(drv.made, [])

    def test_a_press_on_the_page_is_the_pages(self):
        popup = FakePopup()
        drv = Driver(view=None, popup=popup)
        drv.frame(trigger=1.0, claimed="panels")
        self.assertEqual(popup.closes, 0)

    def test_a_popup_that_will_not_close_never_raises(self):
        popup = FakePopup(fail=True)
        drv = Driver(popup=popup)
        logged = []
        old = vp.warn
        vp.warn = logged.append
        try:
            drv.frame()
            drv.frame(trigger=1.0)
            drv.frame(trigger=0.0)
        finally:
            vp.warn = old
        self.assertNotIn(("left", True), drv.pointer.names())
        self.assertEqual(len(logged), 1)
        self.assertIn("the menu is gone", logged[0])

    def test_the_question_failing_counts_as_no_popup(self):
        drv = Driver(popup=lambda: (_ for _ in ()).throw(RuntimeError("Qt is gone")))
        drv.frame(trigger=1.0)
        self.assertIn(("left", True), drv.pointer.names())


class ClickClock(unittest.TestCase):
    """A press is timed by the VR frame's time (vr_pointer_core.CLICK_S), not the wall clock: the
    frames are what the hand's input is about, and tests drive them without waiting."""

    def test_the_pointer_times_presses_by_the_frames(self):
        drv = Driver()
        drv.frame()
        self.assertEqual(drv.pointer.clock(), drv.time)
        for _ in range(5):
            drv.frame()
            self.assertEqual(drv.pointer.clock(), drv.time)

    def test_a_real_pointer_has_a_clock_before_vr_gives_it_one(self):
        pointer = vp.Pointer.__new__(vp.Pointer)  # (no 3D view: only the clock is looked at)
        vp.Pointer.__init__(pointer, None)
        self.assertGreater(pointer.clock(), 0.0)


class StillLaser(unittest.TestCase):
    """A laser held still sends the view nothing new each frame (a move and a full pick of the
    scene every frame made VR stutter): only when it moved, a button changed, or every
    REFRESH_S (the design may change under it). The drawn laser keeps the last hit."""

    def test_two_identical_frames_one_move(self):
        drv = Driver()
        drv.frame()
        ctx = drv.frame()
        self.assertEqual(drv.pointer.names(), ["move"])
        self.assertAlmostEqual(ctx.laser.distance, 0.4)  # the last hit, reused

    def test_a_press_on_a_still_laser_is_delivered(self):
        drv = Driver()
        drv.frame()
        drv.frame(trigger=1.0)
        self.assertEqual(drv.pointer.names(), ["move", "move", ("left", True)])
        drv.frame(trigger=0.0)
        self.assertEqual(drv.pointer.names()[-2:], ["move", ("left", False)])

    def test_tiny_shake_is_still_but_a_real_move_is_not(self):
        drv = Driver()
        drv.frame()
        drv.frame(aim=(0.0001, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0))  # 0.1 mm
        self.assertEqual(drv.pointer.names(), ["move"])
        drv.frame(aim=(0.001, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0))  # 1 mm
        self.assertEqual(drv.pointer.names(), ["move", "move"])
        turned = m.axis_angle((0.0, 1.0, 0.0), math.radians(0.2))
        drv.frame(aim=(0.001, 1.2, -0.2) + turned)  # turned 0.2 degrees
        self.assertEqual(drv.pointer.names(), ["move", "move", "move"])

    def test_refreshed_now_and_then(self):
        drv = Driver()
        for _ in range(int(vp.REFRESH_S * 72) + 2):  # a little over REFRESH_S at 72 a second
            drv.frame()
        self.assertEqual(drv.pointer.names(), ["move", "move"])

    def test_after_a_panel_had_the_laser(self):
        drv = Driver()
        drv.frame()
        drv.frame(claimed="panels")
        drv.frame()
        self.assertEqual(drv.pointer.names(), ["move", "leave", "move"])


class DearLooks(unittest.TestCase):
    """What is under the laser takes long to find (a lattice of a million triangles): the picture does not
    wait for it each time, a click still goes where the laser is."""

    def drive(self, cost):
        drv, clock = Driver(), [0.0]
        drv.layer.timer = lambda: clock[0]
        make = drv.layer._make

        def slow(view):
            pointer = make(view)
            move = pointer.move

            def moved(*args):
                clock[0] += cost[0]
                return move(*args)

            pointer.move = moved
            return pointer

        drv.layer._make = slow
        return drv

    def moves(self, drv, frames, start=0, **right):
        before = drv.pointer.names().count("move") if drv.pointer else 0
        for k in range(frames):
            drv.frame(aim=turned_aim(0.3 * (start + k)), **right)
        return drv.pointer.names().count("move") - before

    def assert_aimed(self, drv, move, degrees):
        wanted = drv.world.dir_to_design(m.forward(turned_aim(degrees)[3:]))
        for got, want in zip(move[2], wanted):
            self.assertAlmostEqual(got, want, places=9)

    def test_a_quick_look_every_frame(self):
        self.assertEqual(self.moves(self.drive([0.004]), 30), 30)

    def test_a_dear_look_now_and_then(self):
        drv = self.drive([0.028])
        made = self.moves(drv, 72)  # one second
        self.assertLess(made, 14)
        self.assertGreater(made, 5)
        self.assertAlmostEqual(drv.frame(aim=turned_aim(22)).laser.distance, 0.4)  # (the last hit stands)

    def test_one_slow_look_changes_nothing(self):
        cost = [0.004]
        drv = self.drive(cost)
        self.moves(drv, 5)
        cost[0] = 0.2
        self.moves(drv, 1, 5)
        cost[0] = 0.004
        self.assertEqual(self.moves(drv, 10, 6), 10)

    def test_a_press_and_a_drag_look_at_once(self):
        drv = self.drive([0.028])
        self.moves(drv, 10)
        drv.frame(aim=turned_aim(4), trigger=1.0)
        self.assertEqual(drv.pointer.names()[-2:], ["move", ("left", True)])
        self.assert_aimed(drv, drv.pointer.calls[-2], 4)
        self.assertEqual(self.moves(drv, 10, 20, trigger=1.0), 10)

    def test_the_laser_that_rests_gets_its_last_look(self):
        drv = self.drive([0.028])
        self.moves(drv, 10)
        for _ in range(12):
            drv.frame(aim=turned_aim(9))
        self.assert_aimed(drv, [c for c in drv.pointer.calls if c[0] == "move"][-1], 9)


def turned_aim(degrees):
    """AIM turned `degrees` to the left (about the room's up)."""
    return AIM[:3] + m.axis_angle((0.0, 1.0, 0.0), math.radians(degrees))


class CarriedDesign(unittest.TestCase):
    """The design goes along in a hand: what is under the laser is not looked for in every picture (a big
    design stuttered while it was moved), but at once when it rests, and for a press or a drag."""

    def carry(self, drv, frames, speed, **right):
        """Moved sideways at `speed` metres a second. How often the pointer looked."""
        before = drv.pointer.names().count("move")
        for _ in range(frames):
            x, y, z = drv.world.position
            drv.world.position = (x + speed / 72.0, y, z)
            self.last = drv.frame(**right)
        return drv.pointer.names().count("move") - before

    def driver(self):
        drv = Driver()
        drv.frame()
        return drv

    def test_no_look_on_the_way(self):
        drv = self.driver()
        self.assertEqual(self.carry(drv, 60, 0.4), 0)
        self.assertAlmostEqual(self.last.laser.distance, 0.4)  # (as long as at the last look)
        self.assertNotIn("leave", drv.pointer.names())

    def test_a_look_once_it_rests(self):
        drv = self.driver()
        self.carry(drv, 30, 0.4)
        self.assertEqual(self.carry(drv, 9, 0.0), 1)
        want = drv.world.to_design((0.0, 1.2, -0.2))
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(drv.pointer.calls[-1][1], want)))

    def test_a_hand_that_holds_it_nearly_still_points_as_ever(self):
        self.assertEqual(self.carry(self.driver(), 30, 0.05), 30)

    def test_a_press_and_a_drag_look_at_once(self):
        drv = self.driver()
        self.carry(drv, 20, 0.4)
        self.assertEqual(self.carry(drv, 10, 0.4, trigger=1.0), 10)
        self.assertEqual(drv.pointer.names().count(("left", True)), 1)

    def test_a_tool_that_places_points_looks_all_the_time(self):
        drv, saved = self.driver(), vp._placing_points
        vp._placing_points = lambda: True
        try:
            self.assertEqual(self.carry(drv, 10, 0.4), 10)
        finally:
            vp._placing_points = saved

    def test_turned_and_scaled_too(self):
        drv = self.driver()
        drv.world.orientation = m.axis_angle((1.0, 0.0, 0.0), math.radians(30))  # (all at once)
        drv.frame()
        self.assertEqual(drv.pointer.names(), ["move"])
        drv = self.driver()
        for _ in range(20):  # (about the spot the laser hits: that spot stays, the scale tells)
            m.zoom_about(drv.world, (0.0, 1.2, -0.6), 1.1)
            self.assertAlmostEqual(drv.frame().laser.distance, 0.4)
        self.assertEqual(drv.pointer.names(), ["move"])

    def test_nothing_hit_is_no_blind_laser(self):
        drv = self.driver()
        drv.pointer.hit_mm = None
        self.carry(drv, 30, 0.0)
        drv.layer._aimed_at_design = lambda *args: True
        self.carry(drv, 72 * 4, 0.3)
        self.assertFalse(drv.layer._blind["told"])


class BackWhereItRested(unittest.TestCase):
    """The laser swept quickly from the design onto a panel (the number pad on the left hand):
    the 3D view gets one more move, back where the laser rested, before it is told the laser
    left (Luca: the shape "follows the pointer while I use the pad")."""

    def sweep_onto_a_panel(self, drv, **buttons):
        for _ in range(8):
            drv.frame(**buttons)  # resting on the design
        for i in range(1, 15):
            drv.frame(aim=turned_aim(3.0 * i), **buttons)  # 3 degrees a frame: 216 a second
        before = len(drv.pointer.calls)
        drv.frame(aim=turned_aim(45.0), claimed="panels", **buttons)
        return before

    def test_back_where_it_rested(self):
        drv = Driver()
        self.sweep_onto_a_panel(drv)
        calls = drv.pointer.calls
        self.assertEqual([c[0] for c in calls[-2:]], ["move", "leave"])
        rested = m.forward(AIM[3:])
        self.assertTrue(near(calls[-2][2], m.normalized(drv.world.dir_to_design(rested))))

    def test_not_after_a_slow_move(self):
        drv = Driver()
        for _ in range(8):
            drv.frame()
        for i in range(1, 15):
            drv.frame(aim=turned_aim(0.2 * i))  # 14 degrees a second: pointing, not sweeping
        sent = len(drv.pointer.calls)
        drv.frame(aim=turned_aim(3.0), claimed="panels")
        self.assertEqual([c[0] for c in drv.pointer.calls[sent:]], ["leave"])

    def test_not_while_dragging(self):
        drv = Driver()
        drv.frame()
        before = self.sweep_onto_a_panel(drv, trigger=1.0)  # a drag ends where it was let go
        self.assertEqual(drv.pointer.names()[before:], [("left", False), "leave"])

    def test_once(self):
        drv = Driver()
        self.sweep_onto_a_panel(drv)
        count = len(drv.pointer.calls)
        drv.frame(aim=turned_aim(45.0), claimed="panels")
        drv.frame(aim=turned_aim(45.0), claimed="panels")
        self.assertEqual(len(drv.pointer.calls), count)

    def test_the_pointer_failing_never_raises(self):
        drv = Driver()
        for _ in range(8):
            drv.frame()
        for i in range(1, 15):
            drv.frame(aim=turned_aim(3.0 * i))
        drv.pointer.fail = True
        drv.frame(aim=turned_aim(45.0), claimed="panels")  # (no exception out of the layer)


class GetsOverAnError(unittest.TestCase):
    """2026-12-21: what the pointer remembered made every later frame fail; it is made again."""

    def test_a_failing_pointer_is_made_again(self):
        drv = Driver()
        drv.frame()
        broken = drv.pointer

        def fail(*_args):
            raise ValueError("cannot convert float NaN to integer")

        broken.move = fail
        with mock.patch.object(vp, "warn") as warn:
            drv.frame(aim=turned_aim(5.0))
            drv.frame(aim=turned_aim(10.0))
        self.assertIsNot(drv.pointer, broken)
        self.assertIn("move", drv.pointer.names())
        self.assertEqual(warn.call_count, 1)


class LitSquare(unittest.TestCase):
    def test_the_laser_ends_on_the_lit_plane_square(self):
        drv = Driver()
        drv.layer._square = lambda _view, _origin, _direction: 250.0
        laser = drv.frame().laser
        self.assertAlmostEqual(laser.distance, 0.25)


class PanelHoldsTheLaser(unittest.TestCase):
    def run_for(self, box, frames=8):
        drv = Driver()
        drv.layer._design_box = lambda: box
        with mock.patch.object(vp, "log") as log, mock.patch.object(vp, "blind_report", return_value=""):
            for _ in range(frames):
                drv.time += 0.5
                drv.frame(claimed="panels")
        return [call.args[0] for call in log.call_args_list]

    def test_said_once_when_the_design_begins_nearer(self):
        said = self.run_for((-1e5, -1e5, -1e5, 1e5, 1e5, 1e5), frames=16)
        self.assertEqual(len(said), 1)
        self.assertIn("'panels'", said[0])

    def test_quiet_without_a_design_there(self):
        self.assertEqual(self.run_for(None), [])


def near(a, b, tol=1e-6):
    return all(abs(x - y) < tol for x, y in zip(a, b))


class SameView:
    """A view as FreeCAD may hand it out: a new Python wrapper each time, equal to the last."""

    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return isinstance(other, SameView) and other.name == self.name

    def __hash__(self):
        return hash(self.name)


class Views(unittest.TestCase):
    def test_a_new_wrapper_of_the_same_view_keeps_the_drag(self):
        drv = Driver(view=SameView("v"))
        drv.frame(trigger=1.0)
        drv.view = SameView("v")
        drv.frame(trigger=1.0)
        drv.frame(trigger=0.0)
        self.assertEqual(len(drv.made), 1)
        self.assertEqual(drv.pointer.names(), ["move", ("left", True), "move", ("left", False)])


class SharedState(unittest.TestCase):
    """The held VR buttons other code sees (pointer.buttons()) never stay held after VR."""

    def test_close_clears_even_when_the_pointer_fails(self):
        shared = vp.shared  # (the copy vr_pointer uses: other test files swap fission180's modules)

        drv = Driver()
        drv.frame(trigger=1.0)
        shared.set_held(1)  # (as the real Pointer does while the trigger is down)
        drv.pointer.leave = lambda: (_ for _ in ()).throw(RuntimeError("the view is gone"))
        logged = []
        old = vp.warn
        vp.warn = logged.append
        try:
            drv.layer.close()
        finally:
            vp.warn = old
        self.assertIsNone(shared._STATE["buttons"])

    def test_close_forgets_the_last_event(self):
        """The drag handles look at the VR pointer's last event in a view (pointer.recent)
        only while the laser is on it: after VR, the real mouse again."""
        shared = vp.shared
        drv = Driver()
        drv.frame()
        shared.note_recent("view-1", ("spot", None))
        drv.pointer.leave = lambda: (_ for _ in ()).throw(RuntimeError("the view is gone"))
        old = vp.warn
        vp.warn = lambda *_: None
        try:
            drv.layer.close()
        finally:
            vp.warn = old
        self.assertIsNone(shared.recent("view-1"))


class Recent(unittest.TestCase):
    """pointer.recent(view): the VR pointer's last event in that 3D view, for the handles that
    look at the mouse on their own timer (Coin's arrows); None on the desktop."""

    def tearDown(self):
        vp.shared.note_recent(None, None)
        vp.shared.forget_last()

    def test_the_last_camera_stays_while_the_laser_is_on_a_panel(self):
        self.assertIsNone(vp.shared.last_spot())
        vp.shared.note_recent(SameView("v"), ("global point", "spot"))
        vp.shared.note_recent(None, None)  # (on the number pad)
        self.assertIsNone(vp.shared.recent(SameView("v")))
        self.assertEqual(vp.shared.last_spot(), "spot")
        vp.shared.forget_last()
        self.assertIsNone(vp.shared.last_spot())

    def test_none_without_vr(self):
        self.assertIsNone(vp.shared.recent("view-1"))

    def test_the_same_view_or_an_equal_wrapper(self):
        seen = ("global point", "spot")
        vp.shared.note_recent(SameView("v"), seen)
        self.assertIs(vp.shared.recent(SameView("v")), seen)
        self.assertIsNone(vp.shared.recent(SameView("w")))  # another 3D view
        self.assertIsNone(vp.shared.recent(None))

    def test_left_the_view(self):
        vp.shared.note_recent("view-1", ("global point", "spot"))
        vp.shared.note_recent("view-1", None)  # (the laser left: leave())
        self.assertIsNone(vp.shared.recent("view-1"))

    def test_as_seen_of_nothing_changes_nothing(self):
        with vp.shared.as_seen(None):
            self.assertFalse(vp.shared.in_event())


class FakeEvent:
    def __init__(self, kind="move", spontaneous=True, over=True):
        self.kind = kind
        self._spontaneous = spontaneous
        self.over = over  # (for the view's window: over the 3D view)

    def type(self):
        return self.kind

    def spontaneous(self):
        return self._spontaneous


class RealMouseKeptOut(unittest.TestCase):
    """While a VR button is held, the real mouse's events to the 3D view are dropped (they
    reached FreeCAD between two VR events, with the desktop's camera, and moved or ended the
    VR drag); vr_pointer's own events go through. RealMouseGuard.keeps_out decides."""

    KINDS = ("move", "press", "release", "double")

    def setUp(self):
        self.shared = vp.shared
        self.guard = vp.RealMouseGuard()
        self.gl = object()
        self.window = object()
        self.guard.widget = self.gl  # (hold() without Qt)
        self.guard.window = self.window
        self.guard.over = lambda event: event.over
        self.shared.set_held(1)

    def tearDown(self):
        self.shared.set_held(None)
        self.shared._STATE["pos"] = None

    def decide(self, event, obj=None):
        return self.guard.keeps_out(self.gl if obj is None else obj, event, self.KINDS)

    def test_a_real_move_during_a_vr_drag_is_dropped(self):
        self.assertTrue(self.decide(FakeEvent("move")))
        self.assertTrue(self.decide(FakeEvent("press", spontaneous=False)))  # sent by other code
        self.assertEqual(self.guard.eaten, 2)

    def test_the_vr_pointers_own_events_go_through(self):
        self.shared._STATE["pos"] = "the VR spot"  # (inside pointer.at: an event being sent)
        self.assertFalse(self.decide(FakeEvent("move", spontaneous=False)))
        # the real mouse while an event loop runs inside a VR event's handling: still dropped
        self.assertTrue(self.decide(FakeEvent("move", spontaneous=True)))

    def test_other_widgets_and_other_events_are_left_alone(self):
        self.assertFalse(self.decide(FakeEvent("move"), obj=object()))
        self.assertFalse(self.decide(FakeEvent("paint")))

    def test_the_views_window_over_the_view(self):
        """Qt hands the real mouse to the top-level window first (application filters, such
        as the Move tool's release watcher, see it there): kept out there too, over the view."""
        self.assertTrue(self.decide(FakeEvent("release"), obj=self.window))
        self.assertFalse(self.decide(FakeEvent("release", over=False), obj=self.window))  # a panel
        self.shared._STATE["pos"] = "the VR spot"
        self.assertFalse(self.decide(FakeEvent("move", spontaneous=False), obj=self.window))

    def test_a_failing_over_lets_the_event_through(self):
        def broken(event):
            raise RuntimeError("the widget is gone")

        self.guard.over = broken
        self.assertFalse(self.decide(FakeEvent("move"), obj=self.window))

    def test_lets_go_once_no_vr_button_is_held(self):
        self.shared.set_held(None)  # (VR ended without the guard being told)
        self.assertFalse(self.decide(FakeEvent("move")))
        self.assertIsNone(self.guard.widget)
        self.assertIsNone(self.guard.window)
        self.assertFalse(self.decide(FakeEvent("move")))

    def test_vr_closing_lets_the_real_mouse_in_even_when_the_pointer_fails(self):
        drv = Driver()
        drv.frame()
        drv.pointer.guard = self.guard
        drv.pointer.leave = lambda: (_ for _ in ()).throw(RuntimeError("the view is gone"))
        old = vp.warn
        vp.warn = lambda *_: None
        try:
            drv.layer.close()
        finally:
            vp.warn = old
        self.assertIsNone(self.guard.widget)
        self.assertFalse(self.decide(FakeEvent("move")))

    def test_not_guarding(self):
        self.guard.widget = None
        self.assertFalse(self.decide(FakeEvent("move")))


_HIDDEN = {}  # what PySide 6.8 keeps of each Qt object: its class, unseen by the collector


class HiddenClassQObject:
    """A stand-in for PySide's QObject: each instance holds a second reference to its class that
    Python's garbage collector does not see (efficiency/qt-ui.md E8-01's verification), so a loop
    of references that runs through a Qt class is never freed, as with PySide."""

    def __init__(self, *args):
        _HIDDEN[id(self)] = type(self)

    def __del__(self):
        _HIDDEN.pop(id(self), None)


class FilteringApp:
    def __init__(self):
        self.filters = []

    def installEventFilter(self, watcher):
        if watcher in self.filters:
            self.filters.remove(watcher)
        self.filters.append(watcher)

    def removeEventFilter(self, watcher):
        if watcher in self.filters:
            self.filters.remove(watcher)


class GuardFilterFreed(unittest.TestCase):
    """RealMouseGuard's Qt event filter (E8-01's VR site): one class made once, the guard an
    attribute of the filter that release() drops, so a guard is freed once its pointer goes; the
    filter still hands every event to its guard while a VR button is held."""

    KINDS = ("MouseMove", "MouseButtonPress", "MouseButtonRelease", "MouseButtonDblClick")

    def setUp(self):
        import gc

        self.app = FilteringApp()
        app = self.app
        core_qt = types.SimpleNamespace(QObject=HiddenClassQObject,
                                        QEvent=types.SimpleNamespace(**{k: k for k in self.KINDS}))
        widgets = types.SimpleNamespace(QApplication=types.SimpleNamespace(instance=lambda: app))
        self.saved = sys.modules.get("fission180.compat")
        sys.modules["fission180.compat"] = types.SimpleNamespace(QtCore=core_qt, QtWidgets=widgets)
        self.saved_class = list(vp._FILTER_CLASS), vp._KINDS
        del vp._FILTER_CLASS[:]
        vp.shared.set_held(1)
        gc.collect()

    def tearDown(self):
        if self.saved is None:
            sys.modules.pop("fission180.compat", None)
        else:
            sys.modules["fission180.compat"] = self.saved
        vp._FILTER_CLASS[:], vp._KINDS = self.saved_class
        vp.shared.set_held(None)

    def _freed(self, make):
        import gc
        import weakref

        ref = weakref.ref(make())
        gc.collect()
        return ref() is None

    def test_a_guard_is_freed_once_released(self):
        def used():
            guard = vp.RealMouseGuard()
            guard.hold("the view's drawing widget")
            self.assertEqual(self.app.filters, [guard.filter])
            guard.release()
            self.assertEqual(self.app.filters, [])
            self.assertIsNone(guard.filter.guard)
            return guard

        self.assertTrue(self._freed(used))

    def test_a_guard_still_holding_is_freed_with_its_pointer(self):
        def held():
            guard = vp.RealMouseGuard()
            guard.hold("the view's drawing widget")
            self.app.filters.remove(guard.filter)  # (VR ended: the app went first)
            return guard

        self.assertTrue(self._freed(held))

    def test_the_class_is_made_once(self):
        a, b = vp.RealMouseGuard(), vp.RealMouseGuard()
        a.hold("view a")
        b.hold("view b")
        self.assertIs(type(a.filter), type(b.filter))
        self.assertEqual(vp._KINDS, self.KINDS)
        a.release()
        b.release()

    def test_the_filter_hands_events_to_its_guard_while_held(self):
        guard = vp.RealMouseGuard()
        gl = "the view's drawing widget"
        guard.hold(gl)
        flt = guard.filter
        self.assertTrue(flt.eventFilter(gl, FakeEvent("MouseMove")))  # (the real mouse: kept out)
        self.assertFalse(flt.eventFilter(gl, FakeEvent("Paint")))
        self.assertFalse(flt.eventFilter("another widget", FakeEvent("MouseMove")))
        self.assertEqual(guard.eaten, 1)
        guard.release()
        self.assertFalse(flt.eventFilter(gl, FakeEvent("MouseMove")))  # (released: let through)
        guard.hold(gl)  # (the next VR drag: the same filter, its guard given back)
        self.assertIs(guard.filter, flt)
        self.assertIs(flt.guard, guard)
        self.assertTrue(flt.eventFilter(gl, FakeEvent("MouseMove")))
        guard.release()

    def test_a_failing_guard_lets_the_event_through(self):
        guard = vp.RealMouseGuard()
        guard.hold("view")

        def broken(obj, event, kinds):
            raise RuntimeError("the view is gone")

        guard.keeps_out = broken
        self.assertFalse(guard.filter.eventFilter("view", FakeEvent("MouseMove")))
        guard.release()

    def test_the_stand_in_keeps_the_old_shape(self):
        """(the stand-in does what PySide does: the class made per guard, closing over it, kept
        the guard for good; these tests would fail on that shape)"""
        def old_shape():
            guard = vp.RealMouseGuard()

            class Filter(HiddenClassQObject):
                def eventFilter(self, obj, event):
                    return guard.keeps_out(obj, event, ())

            guard.filter = Filter()
            return guard

        self.assertFalse(self._freed(old_shape))


class StickZoom(unittest.TestCase):
    """The right stick zooms the VR world about where the laser hits (never the desktop's
    camera); near true size it snaps to exactly 1:1, as the grips do."""

    def hold(self, drv, y, frames):
        for _ in range(frames):
            drv.frame(stick=(0.0, y))

    def test_pushed_away_zooms_in_about_the_hit(self):
        drv = Driver()
        drv.frame()
        hit_room = m.add((0.0, 1.2, -0.2), m.mul((0.0, 0.0, -1.0), 0.4))
        under = drv.world.to_design(hit_room)
        drv.pointer.target = under  # a real pick keeps hitting the same spot of the design
        self.hold(drv, 1.0, 30)  # 30 frames at 72 a second: e^(1.5 * 30/72) ~ 1.87
        self.assertAlmostEqual(drv.world.scale, math.exp(1.5 * 30 / 72.0), places=6)
        after = drv.world.to_room(under)
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(after, hit_room)), after)
        self.assertNotIn("wheel", drv.pointer.names())  # nothing to the desktop's camera

    def test_a_nudge_stays_at_true_size(self):
        drv = Driver()
        drv.frame()
        self.hold(drv, 1.0, 2)  # a few per cent: snapped back to exactly 1:1
        self.assertEqual(drv.world.scale, 1.0)

    def test_pulled_back_with_no_hit_zooms_out_about_a_metre_along(self):
        drv = Driver()
        drv.frame()
        drv.pointer.hit_mm = None
        for _ in range(int(vp.REFRESH_S * 72) + 2):
            drv.frame()  # (the still laser's refresh finds nothing hit now)
        point = m.add((0.0, 1.2, -0.2), (0.0, 0.0, -1.0))
        under = drv.world.to_design(point)
        self.hold(drv, -1.0, 20)
        self.assertLess(drv.world.scale, 0.94)
        after = drv.world.to_room(under)
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(after, point)), after)

    def test_grips_moved_the_world_meanwhile(self):
        drv = Driver()
        drv.frame()
        self.hold(drv, 1.0, 20)
        drv.world.scale = 3.0  # the grips zoomed it while the stick was still tilted
        self.hold(drv, 1.0, 2)
        self.assertGreater(drv.world.scale, 3.0)
        self.assertLess(drv.world.scale, 3.2)

    def test_small_tilt_does_nothing(self):
        drv = Driver()
        drv.frame()
        self.hold(drv, 0.25, 40)
        self.assertEqual(drv.world.scale, 1.0)

    def test_not_while_a_panel_has_the_laser(self):
        drv = Driver()
        drv.frame()
        for _ in range(30):
            drv.frame(stick=(0.0, 1.0), claimed="panels")
        self.assertEqual(drv.world.scale, 1.0)


class NeverRaises(unittest.TestCase):
    def test_failing_pointer(self):
        drv = Driver()
        drv.frame()
        drv.pointer.fail = True
        logged = []
        old = vp.warn
        vp.warn = logged.append
        try:
            drv.frame(aim=(0.01, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0))
            drv.frame(aim=(0.02, 1.2, -0.2, 0.0, 0.0, 0.0, 1.0))
        finally:
            vp.warn = old
        self.assertEqual(len(logged), 1)  # one line, not one a frame
        self.assertIn("the view is gone", logged[0])

    def test_broken_context(self):
        logged = []
        old = vp.warn
        vp.warn = logged.append
        try:
            vp.Layer(make_pointer=FakePointer).update(object())
        finally:
            vp.warn = old
        self.assertEqual(len(logged), 1)


class Loading(unittest.TestCase):
    """vr_view loads the pointer by vr_pointer.layer(ctx), like the other VR modules (C4)."""

    def test_layer_function(self):
        layer = vp.layer(None)
        self.assertIsInstance(layer, vp.Layer)
        self.assertEqual(layer.name, "pointer")


# -- click or drag: judged by the hand's own aim (the drawn laser has weight) --------------------
class DeskFreePointer(vp.Pointer):
    """The real Pointer (its press, its freeze, click or drag) with only what touches Qt and Coin
    stood in: an 800 x 600 view, a perspective pointer camera, every event written down as
    (kind, widget pixel) instead of sent."""

    def __init__(self, view):
        vp.Pointer.__init__(self, view)
        self.guard = types.SimpleNamespace(hold=lambda widget: None, release=lambda: None)
        self.events = []

    def widget(self):
        return "the view's drawing widget"

    def viewport(self, widget=None):
        return core.Viewport(800, 600)

    def _camera(self, vp_, origin, direction, pick_mm, depth, pixel):
        return core.camera_for("perspective", origin, direction, pick_mm, 5.0, depth, vp_, pixel, self.up, 800 / 600.0)

    def _qt_held(self):
        return None

    def _mouse_event(self, kind, name=None, steps=0):
        return kind if name in (None, "left") else "%s %s" % (kind, name)

    def _send(self, gl, camera, pixel, make, refit=None):
        if refit is not None:
            refit(None)  # (nothing picked)
        self.events.append((make, tuple(pixel)))
        return camera


LASER_WEIGHT = 0.3  # (Strong's, at rest: vr_settings_core.SMOOTHING_WEIGHTS)


class WeightedDriver(Driver):
    """Driver with the real Pointer (DeskFreePointer) and the laser as VR draws it: its origin on
    the controller, its direction following the hand's aim with weight (vr_view.Laser:
    vr_math.SteadyDirection)."""

    def __init__(self):
        Driver.__init__(self)
        self.swing = m.SteadyDirection()

    def _make(self, view):
        pointer = DeskFreePointer(view)
        self.made.append(pointer)
        return pointer

    def frame(self, aim=AIM, claimed=None, laser=True, **right):
        self.time += 1.0 / 72.0
        d = vi.frame_dict(self.time, right=vi.hand_dict(grip=aim, aim=aim, **right))
        self.previous = vi.read(d, self.previous)
        hand = self.previous.hands[1]
        beam = Laser(hand.aim[0], self.swing.update(m.forward(hand.aim[1]), self.previous.dt, LASER_WEIGHT))
        ctx = types.SimpleNamespace(frame=self.previous, view=self.view, world=self.world, laser=beam)
        self.layer.update(ctx)
        return ctx

    def drawn_behind(self, aim):
        """Degrees the drawn laser is behind the hand's aim now."""
        return math.degrees(math.acos(min(1.0, m.dot(self.swing.direction, m.forward(aim[3:])))))


def after_the_press(events):
    """The widget pixels of what the view got from the press on: (the press's, [the others'])."""
    kinds = [kind for kind, _pixel in events]
    at = kinds.index("press")
    return events[at][1], [pixel for _kind, pixel in events[at + 1:]]


class ClickOrDrag(unittest.TestCase):
    """The coordinator (2026-12-13): a press while the drawn laser is still catching up must stay
    a click. Click or drag is judged by the HAND's own aim (vr_pointer_core.press_holds); the
    press lands where the drawn laser is (what you see is what you click)."""

    def setUp(self):
        self._grabbed = vp.handle_grabbed
        vp.handle_grabbed = lambda: False

    def tearDown(self):
        vp.handle_grabbed = self._grabbed

    def sweep_and_stop(self, drv):
        """The hand sweeps to the left (60 degrees a second for a quarter of a second) and stops
        dead: the hand's aim then, the drawn laser still behind it."""
        for _ in range(5):
            drv.frame()
        for i in range(1, 19):
            drv.frame(aim=turned_aim(60.0 * i / 72.0))
        return turned_aim(60.0 * 18 / 72.0)

    def test_the_layer_gives_the_pointer_the_hands_own_aim(self):
        drv = Driver()
        drv.frame()
        aim = turned_aim(10.0)
        ctx = drv.frame(aim=aim)
        ctx.laser.direction = m.forward(AIM[3:])  # (the drawn laser, still behind the hand)
        drv.layer.update(ctx)
        origin, direction, before = drv.pointer.hands[-1]
        self.assertTrue(near(origin, drv.world.to_design(aim[:3])))
        hands = drv.world.dir_to_design(m.forward(aim[3:]))
        self.assertTrue(near(direction, hands), "the hand's, not the drawn laser's")
        move = drv.pointer.calls[-1]
        self.assertEqual(move[0], "move")
        self.assertTrue(near(move[2], drv.world.dir_to_design(m.forward(AIM[3:]))), "the move is the drawn laser's")
        self.assertEqual(before, len(drv.pointer.calls) - 1, "given before the move")

    def test_a_pointer_without_hand_ray_still_works(self):
        class Plain(FakePointer):
            hand_ray = None

        drv = Driver()
        drv._make = lambda view: drv.made.append(Plain(view)) or drv.made[-1]
        drv.layer = vp.Layer(make_pointer=drv._make, popup=lambda: None)
        drv.frame()
        drv.frame(trigger=1.0)
        self.assertEqual(drv.pointer.names(), ["move", "move", ("left", True)])
        self.assertIsNone(drv.layer._error)

    def test_the_hand_stops_dead_and_presses_while_the_drawn_laser_catches_up_a_click(self):
        drv = WeightedDriver()
        aim = self.sweep_and_stop(drv)
        self.assertGreater(drv.drawn_behind(aim), 1.5, "the drawn laser is well behind the hand")
        drv.frame(aim=aim, trigger=1.0)
        for _ in range(10):  # (0.14 s held: a click's length)
            drv.frame(aim=aim, trigger=1.0)
        moved = drv.drawn_behind(aim)
        drv.frame(aim=aim)
        pressed, after = after_the_press(drv.pointer.events)
        self.assertLess(moved, 1.5, "the drawn laser kept moving after the press")
        self.assertTrue(after and all(px == pressed for px in after), "a click: let go where it was pressed")
        self.assertEqual(drv.pointer.events[-1][0], "release")

    def test_held_still_past_a_clicks_time_while_the_laser_settles_no_drag(self):
        drv = WeightedDriver()
        aim = self.sweep_and_stop(drv)
        for _ in range(60):  # (0.83 s: a long press, Select Other's)
            drv.frame(aim=aim, trigger=1.0)
        pressed, after = after_the_press(drv.pointer.events)
        self.assertTrue(all(px == pressed for px in after), "the hand held still: no drag")

    def test_the_hand_turns_after_the_press_a_drag(self):
        drv = WeightedDriver()
        for _ in range(40):
            drv.frame()  # (the drawn laser on the aim)
        drv.frame(trigger=1.0)
        for i in range(1, 15):
            drv.frame(aim=turned_aim(min(i * 0.5, 4.0)), trigger=1.0)  # 4 degrees in 0.11 s
        pressed, after = after_the_press(drv.pointer.events)
        self.assertTrue(any(px != pressed for px in after), "a drag: the view follows the laser")

    def test_a_press_that_grabbed_a_handle_drags_at_once(self):
        vp.handle_grabbed = lambda: True
        drv = WeightedDriver()
        for _ in range(40):
            drv.frame()
        drv.frame(trigger=1.0)
        for i in range(1, 15):
            drv.frame(aim=turned_aim(min(i * 0.25, 1.0)), trigger=1.0)  # 1 degree: no click's turn
        pressed, after = after_the_press(drv.pointer.events)
        self.assertTrue(any(px != pressed for px in after), "a handle drags from the start")


class DoubleClickInTheView(unittest.TestCase):
    """A second trigger press within Qt's double-click time (0.4 s without Qt) and a few pixels of
    the first goes to the 3D view as a double click, as Qt sends a real mouse's (press, release,
    double-click, release): a placed sketch dimension is edited by double-clicking it. Timed by
    the VR frames' own clock (WeightedDriver: 72 frames a second), nothing waits. Two quick
    clicks of a shaky hand (its aim turned less than a degree: vr_pointer_core.hand_still) are
    one too (the VR round 4)."""

    def setUp(self):
        self._grabbed = vp.handle_grabbed
        vp.handle_grabbed = lambda: False

    def tearDown(self):
        vp.handle_grabbed = self._grabbed

    def click(self, drv, aim=AIM, frames_between=1):
        drv.frame(aim=aim, trigger=1.0)
        drv.frame(aim=aim, trigger=0.0)
        for _ in range(frames_between):
            drv.frame(aim=aim)

    def kinds(self, drv):
        return [kind for kind, _pixel in drv.pointer.events if kind != "move"]

    def test_two_quick_clicks_are_a_double_click(self):
        drv = WeightedDriver()
        for _ in range(3):
            drv.frame()
        self.click(drv)
        self.click(drv)
        self.assertEqual(self.kinds(drv), ["press", "release", "double", "release"])
        self.assertEqual(drv.pointer.doubles, 1)
        presses = [pixel for kind, pixel in drv.pointer.events if kind in ("press", "double")]
        self.assertEqual(presses[0], presses[1], "both where the laser rests")

    def test_slower_than_the_double_click_time_is_two_clicks(self):
        drv = WeightedDriver()
        for _ in range(3):
            drv.frame()
        self.click(drv, frames_between=int(0.45 * 72))
        self.click(drv)
        self.assertEqual(self.kinds(drv), ["press", "release", "press", "release"])

    def test_the_laser_moved_between_is_two_clicks(self):
        drv = WeightedDriver()
        for _ in range(3):
            drv.frame()
        self.click(drv)
        aim = turned_aim(4.0)  # (far more than a few pixels where it hits)
        for _ in range(40):
            drv.frame(aim=aim)  # (the drawn laser catches up)
        drv.pointer.clicks.last = (drv.time - 0.1,) + drv.pointer.clicks.last[1:]  # (still in time)
        self.click(drv, aim=aim)
        self.assertEqual(self.kinds(drv), ["press", "release", "press", "release"])

    def test_a_third_quick_click_is_a_single_click(self):
        drv = WeightedDriver()
        for _ in range(3):
            drv.frame()
        for _ in range(3):
            self.click(drv)
        self.assertEqual(self.kinds(drv), ["press", "release", "double", "release", "press", "release"])

    def test_the_laser_leaving_the_view_forgets_the_first_click(self):
        drv = WeightedDriver()
        for _ in range(3):
            drv.frame()
        self.click(drv)
        ctx = drv.frame()
        ctx.laser.claimed = "panels"  # (onto a panel and back)
        drv.layer.update(ctx)
        self.click(drv)
        self.assertEqual(self.kinds(drv)[-2:], ["press", "release"])

    def test_a_double_click_with_a_trigger_pulls_jerk(self):
        """The VR round 4: the hand's aim turned 0.7 degrees between the two pulls (more than
        DOUBLE_PX where the drawn laser lands); still one double click."""
        drv = WeightedDriver()
        for _ in range(40):
            drv.frame()  # (the drawn laser on the aim)
        self.click(drv)
        self.click(drv, aim=turned_aim(0.7))
        self.assertEqual(self.kinds(drv), ["press", "release", "double", "release"])

    def test_two_quick_clicks_on_two_spots_are_two_clicks(self):
        """The VR round 4: the hand turned 6 degrees between them (no shaky hand: two clicks)."""
        drv = WeightedDriver()
        for _ in range(40):
            drv.frame()
        self.click(drv)
        for i in range(1, 4):
            drv.frame(aim=turned_aim(2.0 * i))
        self.click(drv, aim=turned_aim(6.0))
        self.assertEqual(self.kinds(drv), ["press", "release", "press", "release"])

    def test_a_twice_is_the_right_buttons_double_click(self):
        """A is the right button (vr_input.RIGHT_CLICK): two quick presses make a right double
        click, as Qt makes one out of a real mouse's (the round 4's rule, "A is never doubled",
        was dropped in the merge: one double-click rule, Qt's)."""
        drv = WeightedDriver()
        for _ in range(40):
            drv.frame()
        for _ in range(2):
            drv.frame(primary=True)
            drv.frame(primary=False)
            drv.frame()
        self.assertEqual(self.kinds(drv), ["press right", "release right", "double right", "release right"])


class NoRightHand(unittest.TestCase):
    """vr_view's ctx.laser is always there; with no right controller seen its origin and direction
    are None (found by the vr_app scenario: the pointer raised "'NoneType' object is not
    subscriptable" and was switched off)."""

    def test_a_laser_with_no_ray_lets_go(self):
        drv = Driver()
        drv.frame(trigger=1.0)
        ctx = drv.frame(trigger=1.0)
        ctx.laser.origin = ctx.laser.direction = None
        drv.layer.update(ctx)  # (no exception)
        names = drv.pointer.names()
        self.assertIn(("left", False), names[names.index(("left", True)):], "the held button is let go")
        self.assertEqual(names[-1], "leave", "and the pointer left the 3D view")


class OffScreenPopUps(unittest.TestCase):
    """open_popup() finds a pop-up Qt does not list: Qt 6.8's activePopupWidget() holds only the
    pop-ups on a screen, and in Quest mode every window is off it (WA_DontShowOnScreen). On Luca's
    Quest the marking menu was never found open, so each A opened one more (0.1.0-beta.4.5.2).
    Qt is a stand-in here (fission180.compat)."""

    class Widget:
        def __init__(self, popup=True, visible=True, off=True, parent=None):
            self.popup, self.visible, self.off, self.parent = popup, visible, off, parent

        def isWindow(self):
            return True

        def windowType(self):
            return "popup" if self.popup else "window"

        def isVisible(self):
            return self.visible

        def testAttribute(self, attribute):
            return self.off if attribute == "off-screen" else False

        def parentWidget(self):
            return self.parent

    def found(self, widgets, active=None):
        qt = types.SimpleNamespace(Popup="popup", WA_DontShowOnScreen="off-screen")
        app = types.SimpleNamespace(instance=lambda: object(), activePopupWidget=lambda: active,
                                    topLevelWidgets=lambda: list(widgets))
        compat = types.ModuleType("fission180.compat")
        compat.QtCore = types.SimpleNamespace(Qt=qt)
        compat.QtWidgets = types.SimpleNamespace(QApplication=app)
        was = sys.modules.get("fission180.compat")
        sys.modules["fission180.compat"] = compat
        try:
            return vp.open_popup()
        finally:
            if was is None:
                del sys.modules["fission180.compat"]
            else:
                sys.modules["fission180.compat"] = was

    def test_qt_first(self):
        mine, other = self.Widget(), self.Widget()
        self.assertIs(self.found([other], active=mine), mine)

    def test_an_off_screen_popup(self):
        main, menu = self.Widget(popup=False), self.Widget(parent=None)
        self.assertIs(self.found([main, menu]), menu)

    def test_only_open_off_screen_popups(self):
        closed = self.Widget(visible=False)
        on_screen = self.Widget(off=False)  # (Qt lists those itself)
        window = self.Widget(popup=False)
        self.assertIsNone(self.found([closed, on_screen, window]))

    def test_a_submenu_over_its_menu(self):
        menu = self.Widget()
        submenu = self.Widget(parent=menu)
        self.assertIs(self.found([submenu, menu]), submenu)
        self.assertIs(self.found([menu, submenu]), submenu)


if __name__ == "__main__":
    unittest.main()


class BlindLaser(unittest.TestCase):
    """A laser on the design that finds nothing for BLIND_S is said once, with why (Luca on the
    Quest, 2026-12-21: "the pointer was going straight through" the faces and plane squares)."""

    BOX = (-1000.0, -1000.0, -1000.0, 1000.0, 1000.0, 1000.0)  # (everything the laser meets)

    def drive(self, blind, hit=None, box=BOX, seconds=3.0):
        drv = Driver()
        drv.layer = vp.Layer(make_pointer=drv._make, popup=lambda: None, design_box=lambda: box)
        said = []
        with mock.patch.object(vp, "warn", said.append), mock.patch.object(vp, "blind_report", lambda *a: "report"):
            drv.frame()
            drv.pointer.hit_mm = hit
            drv.pointer.blind = blind
            for k in range(int(seconds * 72)):
                drv.frame(aim=turned_aim(0.2 * (k % 7)))  # (moving a little: a move every frame)
        return drv, said

    def test_busy_is_said_once(self):
        drv, said = self.drive("busy")
        self.assertEqual(len(said), 1, said)
        self.assertIn("still handling a click", said[0])
        self.assertEqual(len(drv.made), 1)  # (a busy pointer is kept: its click is still running)

    def test_a_lost_view_is_said_and_the_pointer_made_again(self):
        drv, said = self.drive("no view")
        self.assertTrue(said and "lost the 3D view" in said[0], said)
        self.assertGreaterEqual(len(drv.made), 2)

    def test_nothing_picked_on_the_design_is_said(self):
        _drv, said = self.drive(None)
        self.assertTrue(said and "pick finds nothing" in said[0], said)

    def test_aimed_beside_the_design_is_quiet(self):
        _drv, said = self.drive(None, box=(5000.0, 5000.0, 5000.0, 5001.0, 5001.0, 5001.0))
        self.assertEqual(said, [])

    def test_a_hit_is_quiet(self):
        _drv, said = self.drive(None, hit=400.0)
        self.assertEqual(said, [])

    def test_short_blindness_is_quiet(self):
        _drv, said = self.drive("busy", seconds=1.0)
        self.assertEqual(said, [])


class DesignBox(unittest.TestCase):
    """The shown solids' box of a design of thousands of steps is read a little in each picture."""

    class Shape:
        def __init__(self, at, solid=True, reads=None):
            self.Solids, self.reads = [1] if solid else [], reads
            self.at = at

        def isNull(self):
            return False

        @property
        def BoundBox(self):
            self.reads.append(self.at)
            return types.SimpleNamespace(XMin=self.at, YMin=0.0, ZMin=0.0, XMax=self.at + 1.0, YMax=1.0, ZMax=1.0)

    class Gone:
        @property
        def Shape(self):
            raise ReferenceError("Cannot access attribute 'Shape' of deleted object")

    def test_a_little_in_each_picture(self):
        reads, epoch = [], [7]
        part = lambda at, shown, solid=True: types.SimpleNamespace(  # noqa: E731
            Shape=self.Shape(at, solid, reads), ViewObject=types.SimpleNamespace(Visibility=shown))
        parts = [types.SimpleNamespace() for _ in range(1000)] + [part(float(n), True) for n in range(12)]
        parts += [part(500.0, False), part(600.0, True, solid=False), self.Gone(), types.SimpleNamespace(Shape=None)]
        doc = types.SimpleNamespace(Name="big", Objects=parts)
        watch = types.ModuleType("fission180.doc_epoch")
        watch.installed, watch.value = lambda: True, lambda: epoch[0]
        import fission180

        with mock.patch.dict(sys.modules, {"FreeCAD": types.SimpleNamespace(ActiveDocument=doc),
                                           "fission180.doc_epoch": watch}), \
                mock.patch.object(fission180, "doc_epoch", watch, create=True), \
                mock.patch.dict(vp._BOX, {"key": None, "box": None, "left": None}):
            for want in ((0.0, 12.0), (0.0, 13.0)):
                pictures, most = 0, 0
                while True:
                    before, box = len(reads), vp._design_box()
                    pictures, most = pictures + 1, max(most, len(reads) - before)
                    if box is not vp.WAIT:
                        break
                    self.assertLess(pictures, 100)
                self.assertEqual((box[0], box[3]), want)
                self.assertGreater(pictures, 8)
                self.assertLessEqual(most, vp.BOX_STEP // vp.BOX_COST)
                before = len(reads)
                self.assertEqual(vp._design_box(), box)  # (nothing changed: nothing is read again)
                self.assertEqual(len(reads), before)
                parts.append(part(12.0, True))
                epoch[0] += 1

    def test_the_laser_waits_for_it(self):
        asked = [0]

        def box():
            asked[0] += 1
            return vp.WAIT if asked[0] % 5 else BlindLaser.BOX

        drv = Driver()
        drv.layer = vp.Layer(make_pointer=drv._make, popup=lambda: None, design_box=box)
        said = []
        with mock.patch.object(vp, "warn", said.append), mock.patch.object(vp, "blind_report", lambda *a: "report"):
            drv.frame()
            drv.pointer.hit_mm = drv.pointer.blind = None
            for k in range(300):
                drv.frame(aim=turned_aim(0.2 * (k % 7)))
        self.assertEqual(len(said), 1, said)
        self.assertLessEqual(asked[0], 5 * 6)  # (once it is known, once a second)


class RayMeetsBox(unittest.TestCase):
    def test_through_and_beside(self):
        box = (0.0, 0.0, 0.0, 10.0, 10.0, 10.0)
        self.assertTrue(core.ray_meets_box((5.0, 5.0, 50.0), (0.0, 0.0, -1.0), box))
        self.assertFalse(core.ray_meets_box((50.0, 5.0, 50.0), (0.0, 0.0, -1.0), box))
        self.assertFalse(core.ray_meets_box((5.0, 5.0, 50.0), (0.0, 0.0, 1.0), box))  # (behind)
        self.assertTrue(core.ray_meets_box((5.0, 5.0, 5.0), (1.0, 0.0, 0.0), box))  # (from inside)
