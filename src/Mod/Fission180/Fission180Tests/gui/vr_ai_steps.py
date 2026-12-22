# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI panel in VR (fission180/vr_ai.py; Luca, 2026-12-14: "Another thing missing is the AI
tab. I'd like to be able to open the AI tab and see the AI working in real time in VR"): steps
vr_app_steps runs while VR shows the 400 x 200 x 100 mm design, in the GUI scenario vr_app (a
pretend headset) and in xr_check.sh's stage 3b (the real module, Monado's simulated headset).
The laser is aimed by the pretend right controller (vr_app_steps._aimed_at), so the clicks go
through the real panels layer.

AI1 ≡ opens the menu; the laser + trigger on its AI entry open the desktop's AI panel, and VR
    shows it: a live picture of the AI dock (its title bar with the X, AI control, Your AIs, the
    Chat and Activity tabs) on the LEFT controller, on its left side where the dialogs go, at
    most AI_MAX_H tall; the ≡ entry is ticked.
AI2 The laser + trigger on its Activity tab: the desktop's panel turns to Activity (clicks go
    through) and the picture follows. The laser taken away and nothing changing: no new picture
    is taken (one only when the widget repainted).
AI3 An AI call (the chat's own path: ai.bridge.call): its line comes on top of the desktop's
    Activity list, and the VR picture changes within a second of the headset's time.
AI4 Forty more calls: the list scrolls; the right stick pushed down on it scrolls it down (a
    mouse wheel).
AI5 The laser + trigger on the Chat tab, then on the message box: it has the keyboard, VR's text
    keyboard (vr_keyboard; the round 4's pad ABC page was merged into it) comes for it, not the
    number pad, and no "type on the keyboard" note is shown (review, round 4: the note said the
    opposite of what VR does). The Activity tab again: the keyboard goes.
AI6 The laser + trigger on the panel's X: the desktop's AI panel closes and VR's goes.
AI7 The ≡ entry opens it again, and the same entry closes it (desktop and VR).
AI8 UTILITIES > AI from the Y palette (the ribbon's own command, as the palette runs it): VR shows
    the panel; UTILITIES > AI again closes it. The ribbon back on SOLID, every panel closed.
AI9 (between AI4 and AI5, on the Chat tab) The laser + trigger on the chat's AI drop-down: its list
    shows as a panel ON the AI panel, where it is on the desktop (as menus over the X panel do),
    and the AI panel does not move (the list is no dialog on the left controller). The Home tab in
    front: A near the transcript's left edge (right next to the Home page on the desktop) opens
    its right-click menu (vr_windows.ANCHOR_REACH made 60 px meanwhile: the menu is within reach of
    the Home page too, as with Windows' thinner frames), and it too sits on the AI panel, not on
    the Home screen. The design's tab in front again.
"""

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_app_steps as a

S = {}
FILL = 40  # AI calls that make the Activity list scroll


def _ai():
    """VR's AI layer (vr_ai), or None."""
    found = [slot.layer for slot in a.ctx().slots if slot.name == "ai" and slot.on]
    return found[0] if found else None


def _panel():
    layer = _ai()
    return layer.panel if layer is not None else None


def _page():
    from fission180 import ai_panel_ui

    return ai_panel_ui.panel()


def _dock():
    from fission180 import ai_panel_ui

    return ai_panel_ui.dock()


def _shown():
    from fission180 import ai_panel_ui

    return ai_panel_ui.is_shown()


def _digest():
    panel = _panel()
    return panel._digest if panel is not None else None


def _menu_ticked():
    """The ≡ menu's AI entry ticked (None: the menu does not show it)."""
    for action, _label, checked in a._palette().get("menu", []):
        if action == ("ai_panel",):
            return checked
    return None


def _spot_of(widget, point=None):
    """(panel, x_px, y_px) of a point of a widget on the AI panel's picture (its middle)."""
    panel = _panel()
    point = point if point is not None else widget.rect().center()
    x, y = panel.panel_pixel(widget.mapTo(panel.widget, point))
    return panel, x, y


def _click(spot, what):
    """The right laser on spot, the trigger pressed and let go there, then the laser taken away."""
    aimed = a._aimed_at(spot) if spot is not None and spot[0] is not None else None
    if not h.check("AI the laser can be aimed at %s" % what, aimed is not None, spot):
        return
    a.hands().then(3, right=aimed).then(3, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


def _away():
    a.hands().then(3, right={"active": False})


def _tab(index):
    bar = _page().tabs.tabBar()
    return _spot_of(bar, bar.tabRect(index).center())


def _call():
    """One AI call, as the chat makes it (no "Allow this AI app?" question): a quick one that
    only reads the design."""
    from fission180.ai import bridge

    return bridge.call("get_design", {}, from_chat=True)


def _ribbon_tab():
    """The desktop ribbon's active tab (what the Y palette shows)."""
    from fission180 import vr_menus

    ribbon = vr_menus._ribbon()
    return ribbon.current_tab() if ribbon is not None else None


def _in_plane(panel, x):
    """A point of a panel on the left controller (x metres right of its middle) in the left
    hand's plane: x to the controller's right."""
    from fission180 import vr_math as vm
    from fission180 import vr_panels

    frame = vr_panels.hand_frame()
    return vm.pose_apply(vm.pose_inverse(frame), vm.pose_apply(panel.pose, (x, 0.0, 0.0)))


# -- AI1 ------------------------------------------------------------------------------------------
def ai_menu():
    from fission180 import ai_panel_ui

    if ai_panel_ui.is_shown():  # (a test before left it open)
        ai_panel_ui.toggle()
    h.check("AI VR has its AI layer", _ai() is not None, [slot.name for slot in a.ctx().slots])
    a.hands().then(2, left=dict(at=a.LEFT))
    a.press("menu", 4)


ai_menu.done = lambda: a.hands().done() and a.ctx().open_panel == "menu" and _menu_ticked() is False
ai_menu.done_what = "≡ opened the menu (its AI entry not ticked)"


def ai_open():
    h.check("AI nothing of the AI panel in VR while the desktop's is closed", _panel() is None and not _shown(),
            (_panel(), _shown()))
    _click(a._menus().menu.spot(("ai_panel",)), "the ≡ menu's AI entry")


ai_open.done = lambda: a.hands().done() and _shown() and _digest() is not None and _menu_ticked() is True
ai_open.done_what = "the AI panel shown on the desktop and in VR, the ≡ entry ticked"


def ai_shown():
    from fission180 import vr_ai_core, vr_panels_core

    panel, dock = _panel(), _dock()
    h.check("AI1 the ≡ menu's AI entry opens the desktop's AI panel", _shown())
    h.check("AI1 VR shows a live picture of the AI dock (title bar and X, AI control, Your AIs, Chat, Activity)",
            panel is not None and panel.widget is dock, (panel, dock))
    h.check("AI1 ... anchored to the left controller", panel.parent == a.ctx().room.left)
    right_edge = _in_plane(panel, panel.width_m / 2.0)[0]
    h.check("AI1 ... on its left side, where the dialogs go", right_edge <= -vr_panels_core.LEFT_GAP + 1e-6,
            right_edge)
    h.check("AI1 ... at most AI_MAX_H tall", panel.height_m <= vr_ai_core.AI_MAX_H + 1e-6,
            "%.3f x %.3f m, %d px a metre" % (panel.width_m, panel.height_m, panel.px_per_m))
    h.shot("ai-panel-desktop")
    h.check("AI1 ... the whole dock", panel.region_size() == (dock.width(), dock.height()),
            (panel.region_size(), dock.size()))
    _click(_tab(1), "the Activity tab")
    S["digest"] = _digest()


ai_shown.done = lambda: a.hands().done() and _page().tabs.currentWidget() is _page().activity \
    and _digest() != S.get("digest")
ai_shown.done_what = "the Activity tab chosen with the laser, and the VR picture following"


def ai_still():
    h.check("AI2 the laser + trigger on the Activity tab turned the desktop's panel to it",
            _page().tabs.currentWidget() is _page().activity)
    _away()


ai_still.done = lambda: a.hands().done()
ai_still.done_what = "the laser taken away"


def ai_idle():
    from fission180 import vr_panels

    S["grabs"] = vr_panels.STATE["grabs"]
    a.mark()


ai_idle.ready = lambda: _panel() is not None and not _panel()._dirty
ai_idle.done = a.frames_since(40)
ai_idle.done_what = "40 frames with nothing changing"


def _can_grab_at_once():
    """The AI panel's next repaint is grabbed at the next frame (its last picture is older than
    its own wait between pictures, which a slow grab makes longer: vr_panels.MirrorPanel)."""
    panel = _panel()
    if panel is None or panel._dirty:
        return False
    now = a.ctx().frame.time
    return panel._grabbed_at is None or now - panel._grabbed_at >= panel._every


def ai_live():
    from fission180 import vr_panels

    taken = vr_panels.STATE["grabs"] - S["grabs"]
    h.check("AI2 nothing changing: no new picture (one only when the widget repainted)", taken == 0, taken)
    S["t0"] = a.ctx().frame.time
    S["lines"] = _page().activity.list.count()
    answer = _call()
    h.check("AI3 an AI call (as the chat makes it) answers", not answer.get("is_error"), answer.get("text", "")[:200])


ai_live.ready = _can_grab_at_once
ai_live.done = lambda: _page().activity.list.count() > S["lines"] and (_ai().changed_at or -1.0) > S["t0"]
ai_live.done_what = "the AI call's line on the desktop's Activity list and a new VR picture"


def ai_fill():
    top = _page().activity.list.item(0).text()
    h.check("AI3 the AI's line comes on top of the desktop's Activity list", "get_design" in top, top)
    late = _ai().changed_at - S["t0"]
    h.check("AI3 ... and the VR picture changes within a second (the headset's time)", 0.0 < late <= 1.0, late)
    for _ in range(FILL):
        _call()
    S["bar"] = _page().activity.list.verticalScrollBar()


ai_fill.done = lambda: S["bar"].maximum() > 0  # (the list lays its rows out a moment later)
ai_fill.done_what = "the Activity list long enough to scroll"


def ai_scroll():
    bar = S["bar"]
    bar.setValue(0)
    h.check("AI4 forty more calls: the Activity list scrolls, shown from its top", bar.value() == 0, bar.value())
    aimed = a._aimed_at(_spot_of(_page().activity.list))
    if h.check("AI the laser can be aimed at the Activity list", aimed is not None):
        a.hands().then(3, right=aimed).then(6, right={"stick": (0.0, -1.0)}).then(3, right={"stick": (0.0, 0.0)})


ai_scroll.done = lambda: a.hands().done() and S["bar"].value() > 0
ai_scroll.done_what = "the right stick scrolling the Activity list down"


def ai_chat():
    h.check("AI4 the right stick pushed down on the list scrolls it down (a mouse wheel)", S["bar"].value() > 0,
            S["bar"].value())
    a.hands().then(3, right={"stick": (0.0, 0.0)})
    _click(_tab(0), "the Chat tab")


ai_chat.done = lambda: a.hands().done() and _page().tabs.currentWidget() is _page().chat
ai_chat.done_what = "the Chat tab chosen with the laser"


# -- AI9: a drop-down and a right-click menu of the AI panel sit on it -----------------------------
def _popups():
    found = [slot.layer for slot in a.ctx().slots if slot.name == "panels" and slot.on]
    return found[0].windows.popups if found else None


def _popup_panel(popup):
    popups = _popups()
    return popups.panel_for(popup) if popups is not None and popup is not None else None


def _right_menu():
    """The right-click menu open now (a pop-up QMenu), or None."""
    from PySide import QtWidgets

    menu = QtWidgets.QApplication.activePopupWidget()
    return menu if isinstance(menu, QtWidgets.QMenu) and menu.isVisible() else None


def _on_ai_panel(popup, what):
    """Checks: the pop-up's VR panel lies on the AI panel (its plane, just in front of it) where
    the pop-up is on the desktop (measured from the dock's corner, in the panel's pixels a metre);
    the AI panel did not move (vr_ai.dialog_sizes counts no pop-up of its own)."""
    from fission180 import vr_ai
    from fission180 import vr_math as vm
    from fission180.compat import QtCore

    panel, dock, shown = _panel(), _dock(), _popup_panel(popup)
    h.check("AI9 %s: VR shows it as a panel" % what, shown is not None)
    if shown is None:
        return
    per_m = dock.width() / panel.width_m
    corner = popup.mapToGlobal(QtCore.QPoint(0, 0)) - dock.mapToGlobal(QtCore.QPoint(0, 0))
    want = ((corner.x() + popup.width() / 2.0 - dock.width() / 2.0) / per_m,
            -(corner.y() + popup.height() / 2.0 - dock.height() / 2.0) / per_m)
    inverse = vm.pose_inverse(panel.pose)
    middle = vm.pose_apply(inverse, shown.pose[0])
    edge = vm.pose_apply(inverse, vm.pose_apply(shown.pose, (shown.width_m / 2.0, shown.height_m / 2.0, 0.0)))
    h.check("AI9 %s: ... on the AI panel, where it is on the desktop" % what,
            shown.parent == panel.parent and abs(middle[0] - want[0]) < 0.002 and abs(middle[1] - want[1]) < 0.002,
            (shown.parent == panel.parent, middle, want))
    h.check("AI9 %s: ... in its plane, just in front of it" % what,
            0.0 < middle[2] < 0.05 and abs(edge[2] - middle[2]) < 1e-4, (middle, edge))
    h.check("AI9 %s: ... and the AI panel did not move" % what,
            a.close(panel.pose[0], S["ai_pose"][0]) and a.close(panel.pose[1], S["ai_pose"][1]),
            (panel.pose, S["ai_pose"]))
    h.check("AI9 %s: ... nor counts it as a dialog on the controller" % what, vr_ai.dialog_sizes(a.ctx()) == [],
            vr_ai.dialog_sizes(a.ctx()))


def ai_drop():
    from fission180 import vr_ai

    h.check("AI9 no dialog on the left controller before (the AI panel nearest it)",
            vr_ai.dialog_sizes(a.ctx()) == [], vr_ai.dialog_sizes(a.ctx()))
    S["ai_pose"] = _panel().pose
    _click(_spot_of(_page().chat.provider), "the chat's AI drop-down")


ai_drop.done = lambda: a.hands().done() and _page().chat.provider.view().isVisible() \
    and _popup_panel(_page().chat.provider.view().window()) is not None
ai_drop.done_what = "the chat's AI drop-down open, as a panel in VR"


def ai_dropped():
    combo = _page().chat.provider
    _on_ai_panel(combo.view().window(), "the chat's AI drop-down (a click in VR opens it)")
    combo.hidePopup()


ai_dropped.done = lambda: not _page().chat.provider.view().isVisible()
ai_dropped.done_what = "the drop-down closed"


def ai_home():
    from fission180 import home_ui

    import FreeCAD as App

    S["design_doc"] = App.ActiveDocument.Name
    _away()
    home_ui.show()


def _home_panel():
    from Fission180Tests.gui import vr_home_steps

    return vr_home_steps.home_panel()


def _as_on_desktop():
    """The AI panel has the dock's size of now and stands where that size puts it. (The dock
    gets another size as Home comes to the front; the panel follows with its next picture, which
    comes later the slower a picture is: a laser aimed before that missed the transcript.)"""
    from fission180 import vr_ai, vr_ai_core, vr_panels

    panel = _panel()
    if panel is None or panel._region() != panel._rect:
        return False
    where = vr_ai_core.panel_pose(vr_ai.dialog_sizes(a.ctx()), (panel.width_m, panel.height_m), vr_panels.hand_frame())
    return all(abs(p - q) < 1e-6 for p, q in zip(where[0], panel.pose[0]))


ai_home.done = lambda: a.hands().done() and _home_panel() is not None and _home_panel().visible and _as_on_desktop()
ai_home.done_what = "the Home tab in front: VR shows the Home screen, the AI panel too, in the dock's new size"


def _menu_spot():
    """A point of the chat's transcript 2 px from the left edge of its text (inside its frame:
    a right-click on a scroll area's frame opens no menu), near the dock's left edge, right next
    to the Home page on the desktop."""
    from fission180.compat import QtCore

    inner = _page().chat.transcript.viewport()
    return _spot_of(inner, QtCore.QPoint(2, inner.height() // 2))


def _reach_back():
    from fission180 import vr_windows

    if "reach" in S:
        vr_windows.ANCHOR_REACH = S.pop("reach")


def ai_menu_over_home():
    from fission180 import vr_windows

    h.check("AI9 the Home tab in front: VR shows the Home screen and the AI panel", _home_panel() is not None
            and _panel() is not None)
    # Here the transcript's text starts 26 px right of the Home page (xvfb's frames), just beyond
    # ANCHOR_REACH; thinner frames (Windows) put it within. The reach made 60 px while the menu
    # opens: it is within reach of the Home page AND the AI panel, as it can be on Luca's desktop.
    S["reach"] = vr_windows.ANCHOR_REACH
    vr_windows.ANCHOR_REACH = 60
    S["ai_pose"] = _panel().pose  # (the dock's size, so the panel's, can change with Home in front)
    spot = _menu_spot()
    aimed = a._aimed_at(spot) if spot[0] is not None else None
    if h.check("AI the laser can be aimed at the chat's transcript", aimed is not None, spot):
        a.hands().then(3, right=aimed).then(3, right={"primary": True}).then(3, right={"primary": False})


ai_menu_over_home.done = lambda: a.hands().done() and _right_menu() is not None \
    and _popup_panel(_right_menu()) is not None
ai_menu_over_home.done_what = "A on the chat's transcript: its right-click menu, as a panel in VR"


def ai_menu_shown():
    from fission180 import vr_windows
    from fission180.compat import QtCore

    menu = _right_menu()
    reach = vr_windows.ANCHOR_REACH
    _reach_back()
    place = QtCore.QRect(menu.mapToGlobal(QtCore.QPoint(0, 0)), menu.size())
    home = _home_panel().global_rect().adjusted(-reach, -reach, reach, reach)
    h.check("AI9 the transcript's right-click menu opened within reach of the Home page too (the test means "
            "something)", home.intersects(place), (place, _home_panel().global_rect(), reach))
    _on_ai_panel(menu, "A on the chat's transcript with Home in front: its right-click menu")
    menu.close()


ai_menu_shown.done = lambda: _right_menu() is None
ai_menu_shown.done_what = "the right-click menu closed"


def ai_design_back():
    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide import QtWidgets

    _reach_back()  # (also when the menu's step did not run to its end)
    doc = App.getDocument(S["design_doc"])
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in area.subWindowList():
        if doc.Label in sub.windowTitle():
            area.setActiveSubWindow(sub)
            break


def _design_back():
    from Fission180Tests.gui import vr_home_steps

    import FreeCAD as App

    return _home_panel() is None and vr_home_steps.shows(App.getDocument(S["design_doc"])) \
        and _as_on_desktop()


ai_design_back.done = _design_back
ai_design_back.done_what = "the design's tab in front again: VR shows it"


def ai_type():
    _click(_spot_of(_page().chat.input), "the chat's message box")


def _layer(name):
    """VR's layer `name` ("keyboard": VR's text keyboard, "keypad": the number pad), or None."""
    found = [slot.layer for slot in a.ctx().slots if slot.name == name and slot.on]
    return found[0] if found else None


def _keyboard_on(widget, name="keyboard"):
    layer = _layer(name)
    return layer is not None and layer.visible() and layer.field is widget


ai_type.done = lambda: a.hands().done() and _keyboard_on(_page().chat.input)
ai_type.done_what = "VR's keyboard come for the chat's message box"


def ai_typed():
    layer, page, keyboard = _ai(), _page(), _layer("keyboard")
    focus = page.chat.input.window().focusWidget()
    h.check("AI5 the laser + trigger on the message box give it the keyboard",
            focus is page.chat.input or page.chat.input.isAncestorOf(focus), focus)
    h.check("AI5 VR's text keyboard comes for it", _keyboard_on(page.chat.input), keyboard and keyboard.field)
    h.check("AI5 ... and not the number pad (one way to type words)", not _keyboard_on(page.chat.input, "keypad"))
    h.check("AI5 ... and VR shows no 'type on the keyboard' note", layer.note_text is None and layer.note is None,
            (layer.note_text, layer.note))
    _click(_tab(1), "the Activity tab")


def _keyboard_gone():
    """VR's keyboard off the message box AND put away: it stays GRACE_S of the frame's time after
    its field goes (the laser on it never falls through), and it sits below the left controller
    where the ≡ menu's lower rows are, 8 mm in front of them: a click on the ≡ menu meanwhile lands
    on the keyboard (the merge's vr_app run failed once on that, ai_again)."""
    layer = _layer("keyboard")
    return not _keyboard_on(_page().chat.input) and (layer is None or not layer.visible())


ai_typed.done = lambda: a.hands().done() and _page().tabs.currentWidget() is _page().activity \
    and _keyboard_gone() and _ai().note_text is None
ai_typed.done_what = "the Activity tab again and VR's keyboard gone (put away)"


# -- AI6: the panel's X -----------------------------------------------------------------------------
def ai_x():
    h.check("AI5 the message box hidden behind another tab: VR's keyboard goes from it, still no note",
            not _keyboard_on(_page().chat.input) and (_ai().note is None or not _ai().note.visible), _ai().note)
    close = _dock().titleBarWidget().close_button
    _click(_spot_of(close), "the AI panel's X")


ai_x.done = lambda: a.hands().done() and not _shown() and _panel() is None
ai_x.done_what = "the AI panel closed by its X"


def ai_again():
    h.check("AI6 the panel's X closes the desktop's AI panel", not _shown())
    h.check("AI6 ... and VR's", _panel() is None and (_ai().note is None), (_panel(), _ai().note))
    _click(a._menus().menu.spot(("ai_panel",)), "the ≡ menu's AI entry")


ai_again.done = lambda: a.hands().done() and _shown() and _panel() is not None
ai_again.done_what = "the ≡ entry opening the AI panel again"


def ai_entry_closes():
    h.check("AI7 the ≡ entry opens it again", _shown() and _panel() is not None)
    _click(a._menus().menu.spot(("ai_panel",)), "the ≡ menu's AI entry")


ai_entry_closes.done = lambda: a.hands().done() and not _shown() and _panel() is None and _menu_ticked() is False
ai_entry_closes.done_what = "the same ≡ entry closing it"


# -- AI8: UTILITIES > AI from the Y palette --------------------------------------------------------
def ai_utilities():
    h.check("AI7 the same ≡ entry closes it, on the desktop and in VR", not _shown() and _panel() is None)
    S["tab"] = _ribbon_tab() or "solid"
    _click(a._menus().menu.spot(("tab", "utilities")), "the ≡ menu's UTILITIES")


ai_utilities.done = lambda: a.hands().done() and _ribbon_tab() == "utilities"
ai_utilities.done_what = "the ribbon on UTILITIES"


def ai_palette():
    _away()
    a.press("secondary")  # Y


ai_palette.done = lambda: a.hands().done() and a.ctx().open_panel == "y" and "AI" in (a._palette().get("tools") or [])
ai_palette.done_what = "Y opened the palette with UTILITIES' AI"


def ai_run():
    tools = a._palette().get("tools") or []
    _click(a._menus().palette.spot(("tool", tools.index("AI"))), "UTILITIES > AI on the palette")


ai_run.done = lambda: a.hands().done() and _shown() and _panel() is not None and _digest() is not None
ai_run.done_what = "UTILITIES > AI run from the palette, the panel in VR"


def ai_run_again():
    h.check("AI8 UTILITIES > AI from the Y palette: VR shows the AI panel", _shown() and _panel() is not None)
    _away()
    a.press("secondary")


ai_run_again.done = lambda: a.hands().done() and a.ctx().open_panel == "y"
ai_run_again.done_what = "Y opened the palette again"


def ai_run_closes():
    tools = a._palette().get("tools") or []
    _click(a._menus().palette.spot(("tool", tools.index("AI"))), "UTILITIES > AI on the palette")


ai_run_closes.done = lambda: a.hands().done() and not _shown() and _panel() is None
ai_run_closes.done_what = "UTILITIES > AI again closing it"


def ai_back():
    h.check("AI8 UTILITIES > AI again closes it (desktop and VR)", not _shown() and _panel() is None)
    from fission180 import vr_menus

    vr_menus._choose_tab(S.get("tab") or "solid")
    _away()


ai_back.done = lambda: a.hands().done() and _ribbon_tab() == S.get("tab")
ai_back.done_what = "the ribbon back on its tab"


def ai_done():
    a.ctx().open_panel.close()


ai_done.done = lambda: not a.ctx().open_panel
ai_done.done_what = "every left-hand panel closed"


STEPS = [
    ai_menu, ai_open, ai_shown, ai_still, ai_idle, ai_live, ai_fill, ai_scroll, ai_chat, ai_drop, ai_dropped, ai_home,
    ai_menu_over_home, ai_menu_shown, ai_design_back, ai_type, ai_typed, ai_x,
    ai_again, ai_entry_closes, ai_utilities, ai_palette, ai_run, ai_run_again, ai_run_closes, ai_back, ai_done,
]
