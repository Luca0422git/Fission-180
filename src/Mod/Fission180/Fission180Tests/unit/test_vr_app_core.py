# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR app's pure rules (fission180/vr_app_core.py): which left-hand panel is open (X, Y, a
SHORT press of ≡, the left trigger backs out: the open panel's owner steps back first, else it
closes), which hands hold the world, the frame-rate meter.
Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_app_core as core  # noqa: E402
from fission180 import vr_input as vi  # noqa: E402
from fission180 import vr_math as m  # noqa: E402

GRIP = (0.1, 1.0, -0.3, 0, 0, 0, 1)


def run(*lefts, step=0.1):
    """Frames of the left hand (hand_dict keyword dicts), step seconds apart."""
    out, prev = [], None
    for i, left in enumerate(lefts):
        prev = vi.read(vi.frame_dict(i * step, left=vi.hand_dict(grip=GRIP, **left)), prev)
        out.append(prev)
    return out


def panels(*lefts, start=None, step=0.1, back=None):
    current = start
    seen = []
    for f in run(*lefts, step=step):
        current = core.next_panel(current, f.hands[0]) if back is None else \
            core.next_panel(current, f.hands[0], back=back)
        seen.append(current)
    return seen


class LeftHandPanels(unittest.TestCase):
    def test_x_and_y_toggle_and_replace_each_other(self):
        seen = panels({}, {"primary": True}, {}, {"secondary": True}, {}, {"secondary": True}, {})
        self.assertEqual(seen, [None, "x", "x", "y", "y", None, None])

    def test_x_again_closes_it(self):
        self.assertEqual(panels({"primary": True}, {}, {"primary": True}), ["x", "x", None])

    def test_held_button_acts_once(self):
        self.assertEqual(panels({"primary": True}, {"primary": True}, {"primary": True}), ["x", "x", "x"])

    def test_menu_short_press_acts_on_release(self):
        seen = panels({}, {"menu": True}, {"menu": True}, {})
        self.assertEqual(seen, [None, None, None, "menu"])  # 0.2 s: a tap

    def test_menu_long_hold_is_virtual_desktops(self):
        held = [{"menu": True}] * 8  # 0.8 s
        seen = panels({}, *held, {})
        self.assertEqual(seen[-1], None)
        self.assertTrue(all(s is None for s in seen))

    def test_menu_just_under_and_over_the_limit(self):
        self.assertEqual(panels({}, *([{"menu": True}] * 5), {}, step=0.11)[-1], "menu")  # 0.55 s
        self.assertIsNone(panels({}, *([{"menu": True}] * 7), {}, step=0.1)[-1])  # 0.7 s

    def test_menu_tap_toggles_and_replaces(self):
        seen = panels({"primary": True}, {}, {"menu": True}, {}, {"menu": True}, {})
        self.assertEqual(seen, ["x", "x", "x", "menu", "menu", None])

    def test_left_trigger_closes_whatever_is_open(self):
        seen = panels({"secondary": True}, {}, {"trigger": 1.0}, {}, {"trigger": 1.0})
        self.assertEqual(seen, ["y", "y", None, None, None])

    def test_right_hand_buttons_do_nothing_here(self):
        f = vi.read(vi.frame_dict(0.0, right=vi.hand_dict(grip=GRIP, primary=True, secondary=True)))
        self.assertIsNone(core.next_panel(None, f.hands[0]))

    def test_no_hand_keeps_the_panel(self):
        self.assertEqual(core.next_panel("x", None), "x")

    def test_only_a_controller_switches_panels(self):
        # Luca (2026-12-11): bare hands (hand tracking) only move and zoom the world
        hand = vi.Hand(0)
        hand.source = "hand"
        hand._down = {"primary": True, "secondary": True, "trigger": True}
        self.assertEqual(core.next_panel(None, hand), None)
        self.assertEqual(core.next_panel("y", hand), "y")
        hand.source = "controller"
        self.assertEqual(core.next_panel(None, hand), None)  # (the trigger closes)
        hand._down = {"primary": True}
        self.assertEqual(core.next_panel(None, hand), "x")


class LeftTriggerBacksOut(unittest.TestCase):
    """The left trigger backs out (Luca's drafts): the layer that owns the open panel steps back
    inside it first (the Y palette folds a fanned-out group back); only when it has nothing to
    step back from does the panel close."""

    def owner(self, steps):
        """A back(name) that steps back `steps` times, then has nothing left."""
        asked = []

        def back(name):
            asked.append(name)
            if len(asked) <= steps:
                return True
            return False

        return back, asked

    def test_a_fanned_group_folds_back_then_the_palette_closes(self):
        back, asked = self.owner(1)
        seen = panels({"secondary": True}, {}, {"trigger": 1.0}, {}, {"trigger": 1.0}, {}, back=back)
        self.assertEqual(seen, ["y", "y", "y", "y", None, None])
        self.assertEqual(asked, ["y", "y"])

    def test_a_held_trigger_backs_out_once(self):
        back, asked = self.owner(5)
        seen = panels({"secondary": True}, {}, {"trigger": 1.0}, {"trigger": 1.0}, {"trigger": 1.0}, back=back)
        self.assertEqual(seen, ["y", "y", "y", "y", "y"])
        self.assertEqual(asked, ["y"])

    def test_nothing_open_asks_nobody(self):
        back, asked = self.owner(5)
        self.assertEqual(panels({"trigger": 1.0}, {}, back=back), [None, None])
        self.assertEqual(asked, [])

    def test_a_failing_owner_lets_the_panel_close(self):
        def back(name):
            raise RuntimeError("a pretend bug")

        self.assertEqual(panels({"primary": True}, {}, {"trigger": 1.0}, back=back), ["x", "x", None])

    def test_x_y_and_menu_otherwise_unchanged(self):
        back, asked = self.owner(0)
        seen = panels({}, {"primary": True}, {}, {"secondary": True}, {}, {"menu": True}, {}, back=back)
        self.assertEqual(seen, [None, "x", "x", "y", "y", "y", "menu"])
        self.assertEqual(asked, [])


class LeftTriggerIsShift(unittest.TestCase):
    """The audit of 2026-12-14, item 7: no Shift in VR, so no multi-select outside a tool. The LEFT
    trigger held while no left-hand panel is open (X, Y and ≡ closed) is Shift held for the right
    trigger's clicks on the design. With a panel open the left trigger backs out of it (next_panel):
    that pull is never Shift, also once the panel has closed under it."""

    def shift(self, *lefts, panel=None):
        """Shift after each frame of the left hand; `panel`: the left-hand panel open before the
        first frame (next_panel runs after shift_held each frame, as in vr_view)."""
        held, current, seen = False, panel, []
        for f in run(*lefts):
            held = core.shift_held(held, current is not None, f.hands[0])
            current = core.next_panel(current, f.hands[0])
            seen.append(held)
        return seen

    def test_held_with_no_panel_open(self):
        self.assertEqual(self.shift({}, {"trigger": 1.0}, {"trigger": 1.0}, {}), [False, True, True, False])

    def test_the_pull_that_closes_a_panel_is_not_shift(self):
        self.assertEqual(self.shift({"trigger": 1.0}, {"trigger": 1.0}, {}, {"trigger": 1.0}, {}, panel="x"),
                         [False, False, False, True, False])

    def test_a_panel_opened_while_held_keeps_it_until_let_go(self):
        self.assertEqual(self.shift({"trigger": 1.0}, {"trigger": 1.0, "primary": True}, {"trigger": 1.0}, {}),
                         [True, True, True, False])

    def test_the_trigger_name_is_in_one_place(self):
        self.assertEqual(vi.SHIFT, "trigger")

    def test_no_left_controller_no_shift(self):
        f = vi.read(vi.frame_dict(0.0, left=vi.hand_dict()))
        self.assertFalse(core.shift_held(True, False, f.hands[0]))
        self.assertFalse(core.shift_held(True, False, None))


class EscapeRoute(unittest.TestCase):
    """The audit of 2026-12-14, item 4, and Luca's B (2026-12-14: a TAP is Esc, vr_buttons): sent
    where a real keyboard's Esc would go: an open pop-up (a menu, the marking menu, Select Other)
    first, then the field VR types into (the keyboard's or the number pad's), then a modal dialog,
    else the 3D view (the tool running, the sketch). Never in the View workspace on a PC: Esc there
    leaves View and ends VR (on the Quest VR stays on: it goes to the view). (The round 4's order,
    dialog before field, was merged into this one: the field VR types into is in the dialog.)"""

    def test_where_esc_goes(self):
        route = core.escape_route
        self.assertEqual(route(popup=True, field=True, dialog=True, view_workspace=True), "popup")
        self.assertEqual(route(popup=False, field=True, dialog=True, view_workspace=True), "field")
        self.assertEqual(route(popup=False, field=False, dialog=True, view_workspace=True), "dialog")
        self.assertEqual(route(popup=False, field=False, dialog=False, view_workspace=False), "view")

    def test_never_ends_vr_from_the_view_workspace(self):
        self.assertIsNone(core.escape_route(popup=False, field=False, dialog=False, view_workspace=True))

    def test_on_the_quest_it_goes_to_the_view_in_view_too(self):
        self.assertEqual(core.escape_route(False, False, False, view_workspace=True, quest=True), "view")

    def test_b_is_esc_a_stays_the_right_click(self):
        self.assertEqual(vi.ESC_SHIFT, "secondary")
        self.assertEqual(vi.RIGHT_CLICK, "primary")


class BWithAPanelOpen(unittest.TestCase):
    """The review of round 4: B (Esc) with a left-hand panel open (X, the Y palette and its pin
    menu, the ≡ menu) steps back out of it as the left trigger does (step_back: its owner first,
    else it closes) and sends no Esc: on the desktop Esc with a menu open only closes the menu (a
    tool running stays, the selection stays)."""

    def test_no_panel_open_esc_goes_out(self):
        asked = []
        self.assertEqual(core.b_press(None, back=lambda name: asked.append(name) or True), (None, True))
        self.assertEqual(asked, [])

    def test_the_panel_closes_no_esc(self):
        for name in core.PANELS:
            self.assertEqual(core.b_press(name, back=lambda n: False), (None, False), name)
            self.assertEqual(core.b_press(name), (None, False), name)

    def test_its_owner_steps_back_first(self):
        asked = []
        self.assertEqual(core.b_press("y", back=lambda n: asked.append(n) or True), ("y", False))
        self.assertEqual(asked, ["y"])

    def test_a_failing_owner_closes_it(self):
        def back(name):
            raise RuntimeError("a pretend bug")

        self.assertEqual(core.b_press("menu", back=back), (None, False))

    def test_a_qt_pop_up_over_it_closes_first(self):
        """A menu Qt opened (A on a row of the X panel: its right-click menu, shown on the left
        controller) is on top of the panel: Esc goes to it, the panel stays."""
        asked = []
        self.assertEqual(core.b_press("x", back=lambda n: asked.append(n) or False, popup=True), ("x", True))
        self.assertEqual(asked, [])
        self.assertEqual(core.b_press(None, popup=True), (None, True))

    def test_the_same_step_as_the_left_trigger(self):
        for steps in (True, False):
            trigger = panels({"secondary": True}, {}, {"trigger": 1.0}, back=lambda n: steps)[-1]
            self.assertEqual(core.b_press("y", back=lambda n: steps)[0], trigger)


class Laser(unittest.TestCase):
    def test_only_a_right_controller_has_a_laser(self):
        aim = (0.2, 1.3, -0.3, 0.0, 0.0, 0.0, 1.0)
        f = vi.read(vi.frame_dict(0.0, right=vi.hand_dict(grip=aim, aim=aim)))
        self.assertEqual(core.laser_pose(f), m.pose_from7(aim))
        joints = [(0.2, 1.3, -0.3, 0, 0, 0, 1, 0.01)] * 26
        f = vi.read(vi.frame_dict(0.0, right={"active": False, "joints": joints}))
        self.assertEqual(f.hands[1].source, "hand")
        self.assertIsNone(core.laser_pose(f))  # a bare hand: no laser
        f = vi.read(vi.frame_dict(0.0, left=vi.hand_dict(grip=aim, aim=aim)))
        self.assertIsNone(core.laser_pose(f))  # the left controller has none
        self.assertIsNone(core.laser_pose(None))


class GrabHands(unittest.TestCase):
    def test_squeeze_or_pinch_holds(self):
        f = vi.read(vi.frame_dict(0.0, left=vi.hand_dict(grip=GRIP, squeeze=1.0), right=vi.hand_dict(grip=GRIP)))
        hands = core.grab_hands(f)
        self.assertEqual(hands[0][0], True)
        self.assertEqual(hands[1][0], False)
        self.assertEqual(hands[0][1], f.hands[0].grip)

    def test_tracked_hand_pinch(self):
        joints = [(0.0, 1.0, -0.3, 0, 0, 0, 1, 0.01)] * 26
        f = vi.read(vi.frame_dict(0.0, right={"active": False, "joints": joints}))
        hands = core.grab_hands(f)
        self.assertEqual(hands[1][0], True)  # thumb and index tips together: a pinch
        self.assertEqual(hands[0], (False, None))


class FrameRate(unittest.TestCase):
    def test_frames_per_second_over_the_last_seconds(self):
        meter = core.FrameRate(window=2.0)
        self.assertEqual(meter.per_second(), 0.0)
        for i in range(145):  # 72 a second for 2 s
            meter.tick(i / 72.0)
        self.assertAlmostEqual(meter.per_second(), 72.0, delta=0.6)

    def test_a_pause_forgets_old_frames(self):
        meter = core.FrameRate(window=1.0)
        for i in range(10):
            meter.tick(i * 0.1)
        meter.tick(10.0)
        self.assertEqual(meter.per_second(), 0.0)  # one frame alone: no rate yet


class Module:
    """A pretend Fission180XR: wait() gives the frames listed (None: no frame yet)."""

    def __init__(self, frames, alive=True, render_alive=True):
        self.frames = list(frames)
        self.alive = alive
        self.render_alive = render_alive
        self.calls = []

    def call(self, name):
        self.calls.append(name)
        if name == "wait":
            frame = self.frames.pop(0) if self.frames else None
            return self.alive, "" if self.alive else "the headset left", frame
        if name == "render":
            return self.render_alive, ""
        raise AssertionError(name)


class FrameStep(unittest.TestCase):
    def test_a_frame_is_worked_on_then_rendered(self):
        xr, seen = Module([{"time": 1.0}]), []
        alive, begun, _message = core.frame_step(xr.call, seen.append, lambda exc: None)
        self.assertEqual((alive, begun), (True, True))
        self.assertEqual(seen, [{"time": 1.0}])
        self.assertEqual(xr.calls, ["wait", "render"])

    def test_no_frame_no_render(self):
        xr, seen = Module([None]), []
        alive, begun, _message = core.frame_step(xr.call, seen.append, lambda exc: None)
        self.assertEqual((alive, begun), (True, False))
        self.assertEqual(seen, [])
        self.assertEqual(xr.calls, ["wait"])

    def test_render_follows_even_when_the_work_raises(self):
        xr, errors = Module([{"time": 1.0}]), []

        def broken(frame):
            raise ValueError("a bug")

        alive, begun, _message = core.frame_step(xr.call, broken, errors.append)
        self.assertEqual(xr.calls, ["wait", "render"])
        self.assertEqual((alive, begun), (True, True))
        self.assertEqual([str(e) for e in errors], ["a bug"])

    def test_render_follows_even_when_the_error_report_raises(self):
        xr = Module([{"time": 1.0}])

        def broken(_frame):
            raise ValueError("a bug")

        def report(_exc):
            raise RuntimeError("the report too")

        core.frame_step(xr.call, broken, report)
        self.assertEqual(xr.calls, ["wait", "render"])

    def test_ended_session(self):
        xr, seen = Module([None], alive=False), []
        alive, begun, message = core.frame_step(xr.call, seen.append, lambda exc: None)
        self.assertEqual((alive, begun), (False, False))
        self.assertEqual(message, "the headset left")
        self.assertEqual(xr.calls, ["wait"])

    def test_a_frame_from_an_ending_session_is_still_ended(self):
        xr, seen = Module([{"time": 1.0}], alive=False), []
        alive, begun, _message = core.frame_step(xr.call, seen.append, lambda exc: None)
        self.assertEqual((alive, begun), (False, True))
        self.assertEqual(seen, [])  # no work for a session that ends
        self.assertEqual(xr.calls, ["wait", "render"])

    def test_render_says_it_ended(self):
        xr = Module([{"time": 1.0}], render_alive=False)
        alive, begun, _message = core.frame_step(xr.call, lambda f: None, lambda exc: None)
        self.assertEqual((alive, begun), (False, True))


class Layer:
    def __init__(self, name, fail=False):
        self.name = name
        self.fail = fail
        self.updates = 0
        self.closed = 0

    def update(self, ctx):
        self.updates += 1
        if self.fail:
            raise RuntimeError("%s broke" % self.name)

    def close(self):
        self.closed += 1


class Layers(unittest.TestCase):
    def test_in_order_and_a_broken_one_is_switched_off_once(self):
        order = []
        good, bad, last = Layer("menus"), Layer("panels", fail=True), Layer("pointer")
        for layer in (good, bad, last):
            layer.update = (lambda f, n: (lambda ctx: (order.append(n), f(ctx))))(layer.update, layer.name)
        slots = [core.Slot(x.name, x) for x in (good, bad, last)]
        told = []
        for _ in range(3):
            core.update_layers(slots, "ctx", lambda slot, exc: told.append((slot.name, str(exc))))
        self.assertEqual(order, ["menus", "panels", "pointer", "menus", "pointer", "menus", "pointer"])
        self.assertEqual(told, [("panels", "panels broke")])
        self.assertEqual([s.on for s in slots], [True, False, True])
        self.assertEqual(bad.closed, 1)  # it cleans up once
        self.assertEqual(good.closed, 0)

    def test_stops_when_vr_was_closed_meanwhile(self):
        # a modal dialog's event loop inside a layer can end VR: the later layers are left alone
        state = {"on": True}
        first, second = Layer("menus"), Layer("pointer")

        def closes(ctx):
            first.updates += 1
            state["on"] = False

        first.update = closes
        slots = [core.Slot("menus", first), core.Slot("pointer", second)]
        core.update_layers(slots, "ctx", lambda slot, exc: None, alive=lambda: state["on"])
        self.assertEqual((first.updates, second.updates), (1, 0))
        self.assertTrue(all(s.on for s in slots))

    def test_a_broken_close_or_report_changes_nothing(self):
        bad = Layer("keypad", fail=True)

        def close():
            raise RuntimeError("close broke")

        bad.close = close
        slots = [core.Slot("keypad", bad)]

        def report(slot, exc):
            raise RuntimeError("report broke")

        core.update_layers(slots, None, report)
        self.assertFalse(slots[0].on)


if __name__ == "__main__":
    unittest.main()


class HangWatch(unittest.TestCase):
    """Luca's report of 2026-12-13: a VR session ended badly and its crash log was empty (a
    freeze closed by force writes nothing). While VR runs, a dump of every thread's place is
    armed for HANG_S from now, again about once a second: a frame stuck that long writes it."""

    def test_long_enough_for_a_slow_recompute(self):
        self.assertGreaterEqual(core.HANG_S, 20.0)
        self.assertLessEqual(core.HANG_S, 60.0)

    def test_armed_again_about_once_a_second(self):
        self.assertTrue(core.watch_due(100.0, None))  # (the first frame)
        self.assertFalse(core.watch_due(100.5, 100.0))
        self.assertTrue(core.watch_due(101.0, 100.0))
        self.assertTrue(core.watch_due(99.0, 100.0))  # (a clock that went back: arm again)


class StartProblem(unittest.TestCase):
    def test_a_vr_program_that_does_not_run_is_said_in_plain_words(self):
        said = core.start_problem("starting OpenXR (xrCreateInstance) failed: XrResult -2")
        self.assertTrue(said.startswith("your headset's program did not answer (XrResult -2). Start "), said)
        self.assertNotIn("xrCreateInstance", said)

    def test_what_is_plain_already_stays(self):
        for text in ("no VR runtime found (XrResult -51). Start SteamVR first.", "", None):
            self.assertEqual(core.start_problem(text), text or "")
