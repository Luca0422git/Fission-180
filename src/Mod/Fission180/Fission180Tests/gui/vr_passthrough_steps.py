# SPDX-License-Identifier: LGPL-2.1-or-later
"""Passthrough in VR (Luca, 2026-12-15, on Fission running on the Quest itself: "make sure that
pass-through on the Quest is working ... being able to see your surroundings while also
modeling"): steps vr_app_steps runs while VR shows the 400 x 200 x 100 mm design, in the GUI
scenario vr_app (a pretend headset) and in xr_check.sh's stage 3b (the real module with Monado's
simulated headset, which cannot show a real room: only PT1 applies there).

PT1 A headset that cannot show the real room (the pretend headset as made; Monado in xr_check):
    the module's info() says so ("passthrough": False), VR offers no Passthrough (no ≡ row), the
    void stays opaque (the module's background alpha 1), although passthrough is on by default
    in VR's settings.
PT2 (the pretend headset) It can show the room (FakeXR.passthrough, as the Quest's
    XR_FB_passthrough layer): VR notices within vr_view.PASSTHROUGH_CHECK_FRAMES frames and, with
    passthrough on by default, the void turns see-through (background alpha 0: the pretend cameras
    run); no skybox although one is chosen, no floor grid in the View workspace; the design, the
    controllers and the laser drawn as before; the ≡ menu's VR section starts with
    "Passthrough: see your room", ticked.
PT3 That row clicked with the laser and trigger: passthrough off (remembered), the void opaque, the
    cameras off, the chosen skybox back; clicked again: on again.
PT4 Keying and passthrough exclude each other: a green-screen colour (keying on) switches
    passthrough off; passthrough on again switches keying off.
PT5 The headset loses its cameras (the pretend headset stops offering passthrough): VR notices,
    says so on its message line, the void is opaque again, the row goes; the setting is kept for
    the next time.
"""

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_app_steps as a

S = {}


def _fake():
    """The pretend headset (None: the real module, Monado's headset)."""
    return a.S["xr"]


def _row():
    """The ≡ menu's Passthrough row: ticked (True / False), or None when the menu shows none."""
    for action, _label, checked in a._palette().get("menu", []):
        if action == ("passthrough",):
            return checked
    return None


def _menu_read():
    return a.ctx().open_panel == "menu" and bool(a._palette().get("menu"))


def _click(spot, what):
    """The right laser on spot, the trigger pressed and let go there, then the laser taken away."""
    aimed = a._aimed_at(spot) if spot is not None and spot[0] is not None else None
    if not h.check("PT the laser can be aimed at %s" % what, aimed is not None, spot):
        return
    a.hands().then(3, right=aimed).then(3, right={"trigger": 1.0}).then(3, right={"trigger": 0.0}).then(
        2, right={"active": False})


def _row_spot():
    return a._menus().menu.spot(("passthrough",))


def _alpha():
    return _fake().background[3]


# -- PT1 ------------------------------------------------------------------------------------------
def pt_not_offered():
    from fission180 import vr_settings

    # (the pretend hands as the steps before left them: put back at the end, pt_done)
    S["hands"] = [dict(state) for state in a.hands().state]
    c = a.ctx()
    info = c.info or {}
    # (C's green-screen colours switched passthrough off, as keying does: from a fresh install's
    #  setting here, with keying off as C and S left it)
    h.check("PT1 the earlier green-screen colours switched passthrough off (keying on does)",
            vr_settings.passthrough() is False and vr_settings.keying() is False,
            (vr_settings.passthrough(), vr_settings.keying()))
    a._params().RemBool(vr_settings.PASSTHROUGH_KEY)
    c.apply_settings()
    h.check("PT1 the module says whether the real room can show (info()['passthrough'])",
            isinstance(info.get("passthrough"), bool), info)
    h.check("PT1 this headset (%s) cannot show the real room: VR offers no passthrough" % info.get("runtime"),
            not c.passthrough_available and not c.passthrough, (c.passthrough_available, c.passthrough))
    h.check("PT1 ... although passthrough is on by default in VR's settings", vr_settings.passthrough() is True,
            vr_settings.passthrough())
    if _fake() is not None:
        h.check("PT1 ... the void stays opaque (alpha 1), no cameras", _alpha() == 1.0 and not _fake().room_shown,
                (_fake().background, _fake().room_shown))
    a.hands().then(2, left=dict(at=a.LEFT))
    a.press("menu", 4)


pt_not_offered.done = lambda: a.hands().done() and _menu_read()
pt_not_offered.done_what = "≡ opened the menu"


def pt_no_row():
    h.check("PT1 the ≡ menu has no Passthrough row", _row() is None,
            [action for action, _l, _c in a._palette().get("menu", [])][-8:])
    if _fake() is None:
        h.note("passthrough", "the real module on Monado: PT2 to PT5 need a headset that can show the room "
               "(the GUI scenario vr_app pretends one)")
        return
    S["noticed"] = None
    _fake().passthrough = True  # (the Quest: its runtime has XR_FB_passthrough)
    a.mark()


def _noticed():
    """VR offers passthrough now (the frame it was first seen so is kept)."""
    if not a.ctx().passthrough_available:
        return False
    if S.get("noticed") is None:
        S["noticed"] = a.frames()
    return _row() is not None


pt_no_row.done = lambda: _fake() is None or _noticed()
pt_no_row.done_what = "VR noticed the headset can show the room (the ≡ row there)"


# -- PT2 ------------------------------------------------------------------------------------------
def pt_offered():
    if _fake() is None:
        return
    from fission180 import vr_settings, vr_view

    c = a.ctx()
    late = (S.get("noticed") or a.frames()) - a.S["mark"]
    h.check("PT2 VR noticed within about a second of the headset's time (%d frames: it asks every %d)"
            % (late, vr_view.PASSTHROUGH_CHECK_FRAMES), late <= 2 * vr_view.PASSTHROUGH_CHECK_FRAMES, late)
    h.check("PT2 passthrough on by default: the real room shows", c.passthrough and not c.keying,
            (c.passthrough, c.keying))
    h.check("PT2 ... the void see-through (the module's background alpha 0)", _alpha() == 0.0, _fake().background)
    h.check("PT2 the ≡ menu's VR section starts with Passthrough, ticked", _row() is True, _row())
    labels = [label for action, label, _c in a._palette().get("menu", []) if action == ("passthrough",)]
    h.check("PT2 ... in plain words", labels == ["Passthrough: see your room"], labels)
    vr_settings.set_skybox("matrix")
    c.apply_settings()
    h.check("PT2 no skybox over the real room, although one is chosen",
            not c.room.skybox.shown() and c.room.skybox.kind is None, c.room.skybox.kind)
    a.mark()


pt_offered.done = lambda: _fake() is None or a.frames_since(3)()
pt_offered.done_what = "3 frames with passthrough"


def pt_drawn():
    if _fake() is None:
        return
    room = a.ctx().room
    h.check("PT2 the pretend cameras run (the room shows at each frame)", _fake().room_shown and _fake().room_frames >= 2,
            (_fake().room_shown, _fake().room_frames))
    h.check("PT2 the design is drawn as before", room.world_switch.whichChild.getValue() == -3,
            room.world_switch.whichChild.getValue())
    held = [hand.grip is not None for hand in a.ctx().frame.hands]
    drawn = [f.switch.whichChild.getValue() == -3 for f in room._follow]
    h.check("PT2 ... and the controllers, each while its hand is there", any(held) and drawn == held, (drawn, held))
    a.vu().enter_workspace()
    a.mark()


pt_drawn.done = lambda: _fake() is None or (a.vu().active() and a.frames_since(3)())
pt_drawn.done_what = "the VIEW workspace, 3 frames"


def pt_no_grid():
    if _fake() is None:
        return
    h.check("PT2 no floor grid over the real floor, even in View",
            a.ctx().room.floor_switch.whichChild.getValue() == -1, a.ctx().room.floor_switch.whichChild.getValue())
    a.vu().leave_workspace()


pt_no_grid.done = lambda: _fake() is None or not a.vu().active()
pt_no_grid.done_what = "the DESIGN workspace again"


def pt_menu_again():
    if _fake() is None:
        return
    if a.ctx().open_panel != "menu":  # (the ≡ menu open again, if leaving View closed it)
        a.hands().then(2, left=dict(at=a.LEFT))
        a.press("menu", 4)


pt_menu_again.done = lambda: _fake() is None or (a.hands().done() and _menu_read() and _row() is True)
pt_menu_again.done_what = "the ≡ menu open, its Passthrough row ticked"


# -- PT3 ------------------------------------------------------------------------------------------
def pt_click_off():
    if _fake() is None:
        return
    _click(_row_spot(), "the ≡ menu's Passthrough row")


pt_click_off.done = lambda: _fake() is None or (a.hands().done() and _row() is False)
pt_click_off.done_what = "the Passthrough row clicked: unticked"


def pt_off():
    if _fake() is None:
        return
    from fission180 import vr_settings

    c = a.ctx()
    h.check("PT3 the row switches passthrough off, remembered", not c.passthrough and vr_settings.passthrough() is False,
            (c.passthrough, vr_settings.passthrough()))
    h.check("PT3 ... the void opaque again (alpha 1)", _alpha() == 1.0, _fake().background)
    h.check("PT3 ... the chosen skybox back", c.room.skybox.shown() and c.room.skybox.kind == "matrix",
            c.room.skybox.kind)
    a.mark()


pt_off.done = lambda: _fake() is None or a.frames_since(3)()
pt_off.done_what = "3 frames without passthrough"


def pt_click_on():
    if _fake() is None:
        return
    h.check("PT3 ... the pretend cameras stop", not _fake().room_shown, _fake().room_shown)
    _click(_row_spot(), "the ≡ menu's Passthrough row")


pt_click_on.done = lambda: _fake() is None or (a.hands().done() and _row() is True)
pt_click_on.done_what = "the Passthrough row clicked again: ticked"


def pt_on():
    if _fake() is None:
        return
    from fission180 import vr_settings

    c = a.ctx()
    h.check("PT3 clicked again: passthrough on, remembered", c.passthrough and vr_settings.passthrough() is True,
            (c.passthrough, vr_settings.passthrough()))
    h.check("PT3 ... the void see-through again", _alpha() == 0.0, _fake().background)


# -- PT4 ------------------------------------------------------------------------------------------
def pt_keying():
    if _fake() is None:
        return
    from fission180 import vr_settings

    c = a.ctx()
    c.set_background((0, 255, 0))  # a green-screen colour: keying on
    h.check("PT4 a green-screen colour switches passthrough off", c.keying and not c.passthrough,
            (c.keying, c.passthrough))
    h.check("PT4 ... remembered so (keying on, passthrough off)",
            vr_settings.keying() is True and vr_settings.passthrough() is False,
            (vr_settings.keying(), vr_settings.passthrough()))
    h.check("PT4 ... the void the key colour, opaque", c.background == (0, 255, 0) and _alpha() == 1.0,
            (c.background, _fake().background))
    c.set_passthrough(True)
    h.check("PT4 passthrough on again switches keying off", c.passthrough and not c.keying,
            (c.passthrough, c.keying))
    h.check("PT4 ... remembered so", vr_settings.keying() is False and vr_settings.passthrough() is True,
            (vr_settings.keying(), vr_settings.passthrough()))
    h.check("PT4 ... the void see-through", _alpha() == 0.0, _fake().background)
    _fake().passthrough = False  # PT5: the headset loses its cameras
    a.mark()


pt_keying.done = lambda: _fake() is None or not a.ctx().passthrough_available
pt_keying.done_what = "VR noticed the headset cannot show the room any more"


# -- PT5 ------------------------------------------------------------------------------------------
def _said():
    from fission180 import vr_messages

    return [text for _when, _kind, text in vr_messages.history()]


def pt_lost():
    if _fake() is None:
        return
    from fission180 import vr_settings, vr_settings_core

    c = a.ctx()
    h.check("PT5 the headset lost its cameras: passthrough off", not c.passthrough and not c.passthrough_available,
            (c.passthrough, c.passthrough_available))
    h.check("PT5 ... said on VR's message line", vr_settings_core.PASSTHROUGH_LOST in _said(), _said()[:3])
    h.check("PT5 ... the void opaque again", _alpha() == 1.0, _fake().background)
    h.check("PT5 ... the setting kept for next time", vr_settings.passthrough() is True, vr_settings.passthrough())


pt_lost.done = lambda: a.hands().done() and (_fake() is None or (_menu_read() and _row() is None))
pt_lost.done_what = "the ≡ menu without its Passthrough row"


def pt_done():
    from fission180 import vr_settings

    if _fake() is not None:
        h.check("PT5 ... and the ≡ row is gone", _row() is None, _row())
        vr_settings.set_skybox("off")
        a.ctx().apply_settings()
    a.ctx().open_panel.close()
    # the pretend hands exactly as before PT (the laser's turn, the hands there or not): the steps
    # after these start from where the steps before left them
    a.hands().state = [dict(state) for state in S["hands"]]


pt_done.done = lambda: not a.ctx().open_panel
pt_done.done_what = "the ≡ menu closed"


STEPS = [pt_not_offered, pt_no_row, pt_offered, pt_drawn, pt_no_grid, pt_menu_again, pt_click_off, pt_off,
         pt_click_on, pt_on, pt_keying, pt_lost, pt_done]
