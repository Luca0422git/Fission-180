# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION workspace in VR (Luca, 2026-12-31, in the Quest 3: "animation does not work in the
headset"): steps run in the GUI scenario vr_animation (a PC's VR, a pretend headset) and in
quest_mode_gui.py (Quest mode). A made-up assembly of six boxes (animation_steps.PARTS). Everything
is done as in the headset: the right laser (pretend controllers, vr_drive) on the real panels, the
trigger, A, X, Y and ≡.

W1 ≡ > Animation (the laser): the workspace is on; the message line says where the timeline is (X).
W2 X: the ANIMATION TIMELINE is on the panel in the design's timeline's place, 40 cm wide or less,
   every button at least 15 mm, every row 13 mm, on a background of its own (white on white before);
   the browser under it. Nothing of the view is recorded in the headset: no "View: recording".
W3 The playhead dragged along the ruler with the laser: 2 s.
W4 Y > Auto Explode: All Levels, OK (the laser): a bar for each part that moves.
W5 The laser on Play: the parts VR draws move at nearly every picture (not 30 a second), pictures go
   on, the timeline's picture follows; Play again (Pause) half-way: they stay between; Play: to the
   end, exploded.
W6 The playhead dragged back: the parts follow it. A click on an empty row: it goes there.
W7 A on a bar: its right-click menu, on the timeline's panel; Edit Start/End: the dialog, an end
   typed on the number pad, OK. A bar's end dragged with the laser: longer. ≡ > Undo: as before.
W8 + : New Storyboard, OK: a second tab, in front; its tab renamed with VR's keyboard, A on it:
   Duplicate; the first tab clicked: its bars again. More rows than room: the right stick scrolls them.
W9 A part clicked in the design with the laser, Y > Transform Components, X typed on the number pad,
   OK: it moves. Show/Hide (Y > TRANSFORM's list): it fades out and is not drawn at the playhead.
   Create Callout: a point clicked, a word typed on VR's keyboard, OK: the callout stands there.
   Manual Explode: one of the arrows on the part with the laser, 9 mm on the number pad, OK; Restore
   Home: it is back.
W10 View (a PC's VR): says that the head is the view; the 3D view's camera moved (as ≡ > Display &
   grid's named views do): no View action. On the Quest View and Publish Video are not offered (the
   palette, A's marking menu).
W11 ≡ > Design: every part drawn where the design has it, the design's timeline on the X panel again.
W12 (a PC) VR off: the ANIMATION TIMELINE as the window has it.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import animation_steps as anim
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_journey_steps as qj
from Fission180Tests.gui import vr_app_steps as a
from Fission180Tests.gui import vr_drive
from Fission180Tests.gui import vr_home_steps as home

V = App.Vector
N = {"quest": False, "xr": None, "told": [], "still": {}}
NAME = "VrAnim"
ANIM = "anim_animation"


def ui():
    from fission180 import animation_ui

    return animation_ui


def tl():
    from fission180 import animation_timeline_ui

    return animation_timeline_ui


def panel_of(widget):
    from fission180 import vr_panels

    for panel in vr_panels.live():
        if widget is not None and getattr(panel, "widget", None) is widget and panel.visible:
            return panel
    return None


def timeline_panel():
    return panel_of(tl().widget())


def seen(panel):
    """The panel's picture is the widget as it is now."""
    return panel is not None and panel.digest is not None and panel.digest == panel.desktop_digest()


def on_timeline(widget, point=None):
    return home.spot_on(timeline_panel(), widget, point)


def click(spot, button="trigger", double=False):
    home.laser_click(spot, button, double)


def click_timeline(widget, point=None, button="trigger", double=False):
    if h.check("W the timeline is on a VR panel", timeline_panel() is not None):
        click(on_timeline(widget, point), button, double)


def drag(start, end):
    """The laser on the canvas' pixel `start`, the trigger held, moved in steps to `end`, let go."""
    canvas = tl().canvas()
    hands = a.hands()
    first = a._aimed_at(on_timeline(canvas, start))
    hands.then(3, right=first).then(2, right={"trigger": 1.0})
    for i in range(1, 9):
        point = QtCore.QPoint(start.x() + (end.x() - start.x()) * i // 8, start.y() + (end.y() - start.y()) * i // 8)
        hands.then(1, right=a._aimed_at(on_timeline(canvas, point)))
    hands.then(3).then(3, right={"trigger": 0.0})


def ruler(t):
    """The ruler's pixel at a time (0: in the scratch zone)."""
    canvas = tl().canvas()
    return QtCore.QPoint(int(round(canvas.time_x(t))) if t > 0 else canvas.zero_x() - 20, 11)


def popup():
    """The open right-click menu (Quest mode's windows are not Qt's active pop-up)."""
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, QtWidgets.QMenu) and widget.isVisible() and widget.objectName().startswith("Fission180Anim"):
            return widget
    return None


def menu_seen():
    return popup() is not None and panel_of(popup()) is not None


def click_entry(text):
    menu = popup()
    found = [x for x in menu.actions() if x.text().replace("&", "") == text] if menu is not None else []
    if h.check("W the menu has %s" % text, bool(found), [x.text() for x in menu.actions()] if menu else None):
        click(home.spot_on(panel_of(menu), menu, menu.actionGeometry(found[0]).center()))


def still(name, value):
    """True once `value` was the same for six of the headset's pictures (the laser is aimed, then pulls: a dialog that is
    still being laid out, or a part on its way, would be somewhere else by then)."""
    was = N["still"].get(name)
    if was is None or was[0] != value:
        N["still"][name] = was = (value, a.frames())
    return value is not None and a.frames() - was[1] >= 6


def dialog_still():
    """The open command's dialog is laid out: it, and all in it, stands still."""
    form = qj.ok_button().window()
    panel = qj.mirrored(qj.ok_button())
    places = [(id(w), w.x(), w.y(), w.width(), w.height()) for w in form.findChildren(QtWidgets.QWidget) if w.isVisible()]
    return still("dialog", (panel.w_px, panel.h_px, panel.width_m, places))


def dialog_ready(kind=None):
    def ready():
        return (kind is None or qj.task_name() == kind) and qj.ok_button() is not None \
            and qj.mirrored(qj.ok_button()) is not None and dialog_still()

    return ready


def part_still(label, *off):
    """The part stands still, `off` (mm) from where the design has it when given, and nothing is in the laser's way: the
    number pad stays on the left hand for half a second after its field has gone (vr_keypad.GRACE_S), and a pull of the
    trigger is the pad's until then."""
    at = anim.offsets_now().get(label)
    if any(pad is not None and pad.visible() for pad in (qj.keypad(), qj.keyboard())):
        return False
    return still(label, at) and (not off or max(abs(x - y) for x, y in zip(at, off)) < 1e-3)


def click_dialog(widget):
    """The laser on a widget of the open command's dialog."""
    panel = qj.mirrored(widget)
    if h.check("W the dialog is on a VR panel", panel is not None):
        click(home.spot_on(panel, widget))


def ok_step(name, done, what):
    def step():
        click_dialog(qj.ok_button())

    step.__name__ = name
    step.ready, step.ready_what = dialog_ready(), "the dialog on its VR panel, laid out"
    step.done = lambda: a.hands().done() and qj.task_panel() is None and done()
    step.done_what = what
    return step


def in_room(label):
    """(mm) How far a part is drawn from where the design has it, read from the scene VR draws (the
    path from the room's root to the part's own node)."""
    from pivy import coin

    part = anim.comp(label)
    search = coin.SoSearchAction()
    search.setNode(part.ViewObject.RootNode)
    search.apply(a.ctx().room.root)
    path = search.getPath()
    if path is None:
        return None  # (VR does not draw it)
    place = anim.view_module().shown_placement(anim.doc(), part.Name)
    base = place.Base - part.Placement.Base
    return tuple(round(c, 2) for c in base)


def at_home():
    return anim.view_module().untouched(anim.doc())


# -- W1: into the workspace --------------------------------------------------------------------------
def w_design():
    if not N["quest"]:
        anim.new_assembly(NAME)()
        return
    doc = App.newDocument(NAME)  # (Quest mode: the window's 3D view draws nothing, a fit is never at rest)
    anim.assembly(doc)
    h.view().viewIsometric()
    h.view().fitAll()


def w_vr():
    from fission180 import vr_input, vr_settings

    a.S["xr"] = N["xr"]
    a.vv().XR_MODULE = N["xr"]
    a.S["hands"] = vr_drive.Hands()
    vr_input.TEST = a.S["hands"]
    vr_settings.set_smoothing("off")
    Gui.runCommand("Fission180_VR")


w_vr.done = lambda: a.vv().running() and a.frames() >= 20 and a.ctx().room.placed
w_vr.done_what = "VR running"


def w_ready():
    """The clock of the playback is the headset's pictures (72 a second), whatever this machine does."""
    from fission180 import commands, vr_settings

    if N["quest"]:
        N["smoothing"] = vr_settings.smoothing()
        vr_settings.set_smoothing("off")
        a.ctx().apply_settings()
        a.S["hands"] = qj.hands()
    else:
        qj.J["hands"] = a.S["hands"]
    N["clock"], N["stopwatch"] = ui().STATE["clock"], ui().STATE["stopwatch"]
    ui().STATE["clock"] = lambda: a.frames() / 72.0
    ui().STATE["stopwatch"] = lambda: 0.0  # (drawing a moment takes no time: _pace on its own below)
    N["tell"] = commands.tell

    def tell(text):
        N["told"].append(text)
        return N["tell"](text)

    commands.tell = tell
    a.hands().then(2, left=dict(at=a.LEFT))
    a.mark()


w_ready.done = lambda: a.hands().done() and a.frames_since(5)() and a.vv().STATE.get("doc") == App.ActiveDocument.Name
w_ready.done_what = "the design in front in VR"


def w1_menu():
    if a.ctx().open_panel != "menu":
        a.press("menu", 4)


w1_menu.done = lambda: a.hands().done() and home.menu_open()
w1_menu.done_what = "≡ open"


def w1_enter():
    click(home.menu().spot(("workspace", "animation")))


w1_enter.done = lambda: a.hands().done() and ui().active()
w1_enter.done_what = "≡ > Animation: the workspace on"


def w1_told():
    h.check("W1 the message line says where the timeline is", ui().HEADSET_TIMELINE in N["told"], N["told"][-3:])
    a.press("primary", 4)


# -- W2: the timeline on the X panel --------------------------------------------------------------------
w1_told.done = lambda: a.hands().done() and a.ctx().open_panel == "x" and seen(timeline_panel())
w1_told.done_what = "X: the ANIMATION TIMELINE on its panel"


def w2_panel():
    from fission180 import timeline_ui, vr_panels_core as core

    panel, line = timeline_panel(), tl().widget()
    h.check("W2 X shows the ANIMATION TIMELINE", panel is not None)
    h.check("W2 ... not the design's", panel_of(timeline_ui.widget()) is None)
    x = home.x_panel()
    h.check("W2 ... the browser under it", x.browser is not None and x.browser.digest is not None)
    h.check("W2 it is at most %.0f cm wide" % (100 * core.X_WIDTH), 0.35 <= panel.width_m <= core.X_WIDTH + 1e-6,
            (panel.width_m, panel.height_m))
    mm = 1000.0 * panel.width_m / panel.region_size()[0]
    sizes = {k: (round(b.width() * mm, 1), round(b.height() * mm, 1)) for k, b in line.buttons.items()}
    h.check("W2 a laser hits its buttons: 15 mm or more", min(min(s) for s in sizes.values()) >= 15.0, sizes)
    h.check("W2 ... and its rows: 13 mm or more", tl().ROW_H * mm >= 13.0, tl().ROW_H * mm)
    inside = all(panel._rect.contains(QtCore.QRect(w.mapTo(line, QtCore.QPoint(0, 0)), w.size()))
                 for w in list(line.buttons.values()) + [line.loop, line.speed, line.time, line.scroll, line.tabs, line.add])
    h.check("W2 all of it is on the panel", inside, (panel._rect, line.size()))
    picture = panel.picture()
    from PySide import QtGui

    dpr = picture.devicePixelRatio()
    spot = line.filler.geometry().center()
    back = QtGui.QColor.fromRgba(picture.pixel(int(spot.x() * dpr), int(spot.y() * dpr)))
    chrome = QtGui.QColor(tl()._palette()["chrome"])
    h.check("W2 it has a background of its own (white words stood on white)", back.alpha() == 255
            and back.name() == chrome.name(), (back.name(), chrome.name()))
    h.check("W2 nothing of the view is recorded in the headset, and it does not say so", not ui().recording()
            and not line.view_state.isVisible())
    picture.save(os.path.join(h.OUT_DIR, "vr-animation-empty.png"))


# -- W3: the playhead ---------------------------------------------------------------------------------------
def w3_drag():
    drag(ruler(0), ruler(2.0))


w3_drag.done = lambda: a.hands().done()
w3_drag.done_what = "the playhead dragged"


def w3_checked():
    h.check("W3 the laser drags the playhead along the ruler", abs(anim.playhead() - 2.0) < 0.11, anim.playhead())
    ui().set_playhead(2.0)


# -- W4: Auto Explode ----------------------------------------------------------------------------------------
def w4_opened():
    pass


w4_opened.ready = dialog_ready("ExplodePanel")
w4_opened.ready_what = "Auto Explode's dialog on a VR panel"

w4_ok = ok_step("w4_ok", lambda: len(anim.actions("transform")) == 5, "OK: the parts' bars")


def w4_bars():
    h.check("W4 a bar for each part that moves, 0 to 2 s", anim.spans("transform") == [(0.0, 2.0)] * 5,
            anim.spans("transform"))
    h.check("W4 they are drawn apart", anim.offsets_now() == {k: tuple(map(float, v)) for k, v in anim.EXPLODED.items()},
            anim.offsets_now())
    if a.ctx().open_panel != "x":
        a.press("primary", 4)


w4_bars.done = lambda: a.hands().done() and seen(timeline_panel())
w4_bars.done_what = "X: the timeline with the bars"


# -- W5: Play ---------------------------------------------------------------------------------------------------
def _sample():
    if ui().playing():
        N["places"][a.frames()] = in_room("Knob")
        N["digests"].add(timeline_panel().digest)
    return ui().playhead(anim.doc())


def w5_play():
    N["places"], N["digests"] = {}, set()
    if _eye_draws():
        a.ctx().world.scale = 3.0  # (the simulated headset's eyes have 128 x 128 pixels)
        a.vv().snapshot(os.path.join(h.OUT_DIR, "vr-animation-eye.ppm"))  # (asks for the next pictures to be kept)
    click_timeline(tl().widget().buttons["play"])


w5_play.done = lambda: _sample() is not None and a.hands().done() and ui().playing() and 0.9 <= ui().playhead() < 1.6
w5_play.done_what = "playing, half-way"


def _eye_draws():
    """True with the real VR module (Monado): there is an eye's picture to look at."""
    from Fission180Tests.gui import fake_xr

    return not isinstance(a.vv().XR_MODULE, fake_xr.FakeXR)


def w5_eye():
    """(the real module) The left eye's picture of the parts on their way."""
    if _eye_draws():
        facts = a.eye_picture("vr-animation-eye")
        h.check("W5 the eye sees the parts", facts is not None and facts["middle_other"] > 150, facts)
        a.ctx().reset_world()


def w5_pause():
    timeline_panel().picture().save(os.path.join(h.OUT_DIR, "vr-animation-playing.png"))
    click_timeline(tl().widget().buttons["play"])


w5_pause.done = lambda: a.hands().done() and not ui().playing() and seen(timeline_panel())
w5_pause.done_what = "Pause"


def w5_paused():
    places = N["places"]
    seen_at = sorted(places)
    moves = sum(places[f] != places[g] for f, g in zip(seen_at, seen_at[1:]))
    h.note("vranim", "%d pictures looked at, the part moved between %d of them; %d pictures of the timeline"
           % (len(seen_at), moves, len(N["digests"])))
    h.check("W5 Play: the parts the headset draws move", None not in places.values() and moves >= 10, places)
    h.check("W5 ... at nearly every picture (30 a second is seen double)", moves >= 0.7 * (len(seen_at) - 1),
            (moves, len(seen_at)))
    h.check("W5 ... the playhead moves on the timeline's picture", len(N["digests"]) >= 3, len(N["digests"]))
    at = ui().playhead()
    up = in_room("Knob")[2]
    waits = []
    for spent in (0.0, 20.0, 500.0):
        ui()._pace(spent)
        waits.append(ui().STATE["play_timer"].interval())
    h.check("W5 a design that takes long to draw leaves the headset two thirds of its time, and moves 10 times"
            " a second at worst", waits == [11, 60, 100], waits)
    h.check("W5 Pause: they stay where they are", 0.0 < at < 2.0 and abs(up - 25.0 * at) < 0.1, (at, up))
    click_timeline(tl().widget().buttons["play"])


w5_paused.done = lambda: a.hands().done() and not ui().playing() and abs(ui().playhead() - 2.0) < 1e-6
w5_paused.done_what = "played to the end"


def w5_end():
    h.check("W5 ... and to the end: exploded", in_room("Knob") == (0.0, 0.0, 50.0), in_room("Knob"))
    drag(ruler(2.0), ruler(1.0))


# -- W6: scrubbing ----------------------------------------------------------------------------------------------
w5_end.done = lambda: a.hands().done()
w5_end.done_what = "the playhead dragged back"


def w6_scrubbed():
    at = ui().playhead()
    h.check("W6 the parts follow the playhead the laser drags", abs(at - 1.0) < 0.11
            and abs(in_room("Knob")[2] - 25.0 * at) < 0.05, (at, in_room("Knob")))
    canvas = tl().canvas()
    click_timeline(canvas, QtCore.QPoint(int(canvas.time_x(4.0)), canvas.row_y(canvas.rows[0]) + tl().ROW_H // 2))


w6_scrubbed.done = lambda: a.hands().done()
w6_scrubbed.done_what = "a click on an empty part of a row"


# -- W7: the bars ---------------------------------------------------------------------------------------------------
def w7_menu():
    h.check("W6 a click on an empty part of a row: the playhead goes there", abs(ui().playhead() - 4.0) < 0.11,
            ui().playhead())
    N["bar"] = [act["id"] for act in anim.actions("transform", "Lid")][0]
    click_timeline(tl().canvas(), tl().canvas().bar_rect(N["bar"]).center(), "primary")


w7_menu.done = lambda: a.hands().done() and menu_seen()
w7_menu.done_what = "A on a bar: its menu on a VR panel"


def w7_edit():
    panel = panel_of(popup())
    h.check("W7 the menu sits on the timeline's panel", panel.parent == timeline_panel().parent, panel.name)
    click_entry("Edit Start/End")


w7_edit.done = lambda: a.hands().done() and dialog_ready("EditActionPanel")() and anim.field("end") is not None
w7_edit.done_what = "Edit Start/End's dialog on a VR panel"


def w7_field():
    N["field"] = anim.field("end")
    click_dialog(N["field"])


def _pad_on(field):
    pad = qj.keypad()
    node = pad.field if pad is not None and pad.visible() else None
    while node is not None and node is not field:
        node = node.parentWidget()
    return node is not None


w7_field.done = lambda: a.hands().done() and _pad_on(N["field"])
w7_field.done_what = "the number pad for the end"


def w7_type():
    line = qj.keypad().field
    getattr(line, "selectAll", lambda: None)()
    qj.press_keys(qj.keypad(), ["3"])


w7_type.done = lambda: anim.field("end").text().startswith("3")
w7_type.done_what = "3 typed"

w7_ok = ok_step("w7_ok", lambda: anim.spans("transform", "Lid") == [(0.0, 3.0)], "OK: the bar ends at 3 s")


def w7_x():
    h.check("W7 the end typed on the number pad: 3 s", anim.spans("transform", "Lid") == [(0.0, 3.0)],
            anim.spans("transform", "Lid"))
    if a.ctx().open_panel != "x":
        a.press("primary", 4)


w7_x.done = lambda: a.hands().done() and seen(timeline_panel())
w7_x.done_what = "the timeline on its panel"


def w7_stretch():
    canvas = tl().canvas()
    rect = canvas.bar_rect(N["bar"])
    start = QtCore.QPoint(rect.right() - 6, rect.center().y())  # (6 px inside: a laser is no mouse)
    drag(start, QtCore.QPoint(start.x() + int(round(canvas.pixels_per_second())), start.y()))


w7_stretch.done = lambda: a.hands().done() and anim.spans("transform", "Lid") != [(0.0, 3.0)]
w7_stretch.done_what = "the bar's end dragged"


def w7_stretched():
    spans = anim.spans("transform", "Lid")
    h.check("W7 the laser drags a bar's end: 1 s longer", spans[0][0] == 0.0 and abs(spans[0][1] - 4.0) < 0.11, spans)
    a.press("menu", 4)


w7_stretched.done = lambda: a.hands().done() and home.menu_open()
w7_stretched.done_what = "≡ open"


def w7_undo():
    click(home.menu().spot(("quick", "Undo")))


w7_undo.done = lambda: a.hands().done() and anim.spans("transform", "Lid") == [(0.0, 3.0)]
w7_undo.done_what = "≡ > Undo: the bar as before"


# -- W8: storyboards ----------------------------------------------------------------------------------------------------
def w8_x():
    a.press("primary", 4)


w8_x.done = lambda: a.hands().done() and a.ctx().open_panel == "x" and seen(timeline_panel())
w8_x.done_what = "X"


def w8_new():
    click_timeline(tl().widget().add)


w8_new.done = lambda: a.hands().done() and dialog_ready("NewStoryboardPanel")()
w8_new.done_what = "+: New Storyboard's dialog on a VR panel"

w8_ok = ok_step("w8_ok", lambda: len(tl().widget().tab_names()) == 2, "OK: a second tab")


def w8_rename():
    h.check("W8 the new storyboard is in front", anim.current() == "Storyboard2", anim.current())
    tabs = tl().widget().tabs
    click_timeline(tabs, tabs.tabRect(1).center(), double=True)


def _rename_field():
    return tl().widget().tabs.findChild(QtWidgets.QLineEdit, "Fission180AnimationRename")


w8_rename.ready = lambda: seen(timeline_panel()) and tl().widget().tabs.tabRect(1).isValid()
w8_rename.ready_what = "the second tab on the panel"
w8_rename.done = lambda: a.hands().done() and _rename_field() is not None and qj.keyboard() is not None \
    and qj.keyboard().visible() and qj.keyboard().field is _rename_field()
w8_rename.done_what = "two trigger pulls on a tab: its name on VR's keyboard"


def w8_type():
    from fission180 import vr_keyboard_core

    _rename_field().selectAll()
    qj.type_word("open")
    qj.press_keys(qj.keyboard(), [vr_keyboard_core.ENTER])


w8_type.done = lambda: tl().widget().tab_names() == ["Storyboard1", "open"]
w8_type.done_what = "the tab renamed"


def w8_tab_menu():
    h.check("W8 a storyboard renamed with VR's keyboard", tl().widget().tab_names() == ["Storyboard1", "open"],
            tl().widget().tab_names())
    tabs = tl().widget().tabs
    click_timeline(tabs, tabs.tabRect(1).center(), "primary")


w8_tab_menu.ready = lambda: seen(timeline_panel())
w8_tab_menu.ready_what = "the timeline as it is on its panel"
w8_tab_menu.done = lambda: a.hands().done() and menu_seen()
w8_tab_menu.done_what = "A on a tab: its menu on a VR panel"


def w8_duplicate():
    click_entry("Duplicate")


w8_duplicate.done = lambda: a.hands().done() and len(tl().widget().tab_names()) == 3 and popup() is None
w8_duplicate.done_what = "Duplicate: a third tab"


def w8_first():
    tabs = tl().widget().tabs
    click_timeline(tabs, tabs.tabRect(0).center())


w8_first.ready = lambda: seen(timeline_panel())
w8_first.ready_what = "the timeline as it is on its panel"
w8_first.done = lambda: a.hands().done() and anim.current() == "Storyboard1" and seen(timeline_panel())
w8_first.done_what = "the first tab clicked: its bars again"


def w8_stick():
    """Fewer rows in sight than there are: the right stick, over the bars, scrolls them."""
    line = tl().widget()
    N["rows"], tl().VR_ROWS = tl().VR_ROWS, 3
    line._fit()


w8_stick.done = lambda: seen(timeline_panel()) and _bar().maximum() > 0
w8_stick.done_what = "three of the five rows in sight"


def _bar():
    return tl().widget().scroll.verticalScrollBar()


def w8_scroll():
    h.check("W8 with more rows than room it begins at the top", _bar().value() == 0, _bar().value())
    middle = tl().widget().scroll.viewport().rect().center()
    aimed = a._aimed_at(on_timeline(tl().widget().scroll.viewport(), middle))
    a.hands().then(3, right=aimed).then(12, right={"stick": (0.0, -1.0)}).then(3, right={"stick": (0.0, 0.0)})


w8_scroll.done = lambda: a.hands().done() and _bar().value() > 0
w8_scroll.done_what = "the right stick scrolls the rows"


def w8_whole():
    tl().VR_ROWS = N["rows"]
    tl().widget()._fit()


w8_whole.done = lambda: seen(timeline_panel()) and _bar().maximum() == 0
w8_whole.done_what = "all rows in sight again"


# -- W9: Transform, Show/Hide, Callout ---------------------------------------------------------------------------------------
def _corner(label, dx=2.0, dy=2.0):
    """A point on the top of a part as it is drawn now (mm), near its corner."""
    size = [s for name, s, _at in anim.PARTS if name == label][0]
    x, y, z = [at for name, _s, at in anim.PARTS if name == label][0]
    off = anim.offsets_now()[label]
    return V(x + off[0] + dx, y + off[1] + dy, z + off[2] + size[2])


def click_part(label):
    """The laser from above onto the part, the trigger."""
    world = a.ctx().world
    p = _corner(label)
    aimed = qj._right_ray(world.to_room(tuple(p + V(-10.0, -60.0, 160.0))), world.to_room(tuple(p)))
    a.hands().then(4, right=aimed).then(3, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


def w9_pick():
    ui().set_playhead(4.0)
    if a.ctx().open_panel.name:
        a.ctx().open_panel.close()
    click_part("Lid")


w9_pick.done = lambda: a.hands().done() and [c.Label for c in ui().selected_components()] == ["Lid"]
w9_pick.done_what = "a part clicked in the design with the laser"


def w9_field():
    N["field"] = anim.field("dz")
    click_dialog(N["field"])


w9_field.ready = lambda: dialog_ready("TransformPanel")() and anim.field("dz") is not None
w9_field.ready_what = "Transform Components' dialog on a VR panel"
w9_field.done = lambda: a.hands().done() and _pad_on(N["field"])
w9_field.done_what = "the number pad for Z"


def w9_type():
    getattr(qj.keypad().field, "selectAll", lambda: None)()
    qj.press_keys(qj.keypad(), ["7"])


w9_type.done = lambda: abs(anim.offsets_now()["Lid"][2] - 32.0) < 1e-3
w9_type.done_what = "7 typed: the part 7 mm higher"

w9_ok = ok_step("w9_ok", lambda: len(anim.actions("transform", "Lid")) == 2, "OK: a second bar")


def w9_moved():
    h.check("W9 Transform Components: 7 mm up, recorded", in_room("Lid") == (0.0, 0.0, 32.0), in_room("Lid"))
    click_part("Lid")


w9_moved.ready = lambda: part_still("Lid", 0.0, 0.0, 32.0)
w9_moved.ready_what = "the part where Transform Components sent it"
w9_moved.done = w9_pick.done
w9_moved.done_what = "the part clicked again"


def in_list(tab, group, label, done=None, done_what=None):
    """Steps: Y, the laser + trigger on a group's name (TRANSFORM), then on `label` in its list."""

    def fan():
        groups = qj.palette_state().get("groups") or []
        if h.check("W the palette has %s" % group, group in groups, groups):
            qj.palette_click(("group", groups.index(group)))

    fan.__name__ = "fan_for_%s" % qj._slug(label)
    fan.done = lambda: label in (qj.palette_state().get("fan") or [])
    fan.done_what = "%s fanned out" % group
    return [qj.open_y(tab, label), fan, qj.choose(label, done=done, done_what=done_what)]


def in_transform(label, done=None, done_what=None):
    return in_list(ANIM, "TRANSFORM", label, done, done_what)


def w9_hidden():
    fades = [(act["start"], act["end"]) for act in anim.actions("visibility", "Lid")]
    h.check("W9 Show/Hide: it is not drawn at the playhead any more", anim.drawn_hidden("Lid"), fades)


def w9_point():
    click_part("Base")


w9_point.ready = dialog_ready("CalloutPanel")
w9_point.ready_what = "Create Callout's dialog on a VR panel"
w9_point.done = lambda: a.hands().done() and qj.task_panel().point is not None
w9_point.done_what = "a point of the model clicked"


def w9_text():
    N["field"] = anim.field("text")
    click_dialog(N["field"])


w9_text.done = lambda: a.hands().done() and qj.keyboard().visible() and qj.keyboard().field is N["field"]
w9_text.done_what = "VR's keyboard for the callout's words"


def w9_word():
    qj.type_word("base")


w9_word.done = lambda: anim.field("text").text() == "base"
w9_word.done_what = "the callout's word typed"

w9_callout = ok_step("w9_callout", lambda: bool(anim.view_module().drawn_callouts(anim.doc())), "OK: the callout drawn")


def w9_left():
    if a.ctx().open_panel.name:
        a.ctx().open_panel.close()
    click_part("Left")


w9_left.ready = lambda: part_still("Left")
w9_left.ready_what = "the part at rest"
w9_left.done = lambda: a.hands().done() and [c.Label for c in ui().selected_components()] == ["Left"]
w9_left.done_what = "another part clicked in the design"


def w9_arrow():
    """The laser onto the arrow to -Y that Manual Explode drew on the part."""
    p = qj.task_panel()
    h.check("W9 Manual Explode took the part", [c.Label for c in p.picks] == ["Left"], [c.Label for c in p.picks])
    world, tip = a.ctx().world, p.arrow_points()[0]["Y-"]
    aimed = qj._right_ray(world.to_room(tuple(tip + V(-10.0, -60.0, 160.0))), world.to_room(tuple(tip)))
    a.hands().then(4, right=aimed).then(3, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


w9_arrow.ready = lambda: dialog_ready("ManualExplodePanel")() and qj.task_panel().arrows is not None
w9_arrow.ready_what = "Manual Explode's dialog on a VR panel, its arrows on the part"
w9_arrow.done = lambda: a.hands().done() and list(qj.task_panel().axes.values()) == ["Y-"]
w9_arrow.done_what = "the arrow clicked with the laser"


def w9_along():
    N["field"] = anim.field("distance")
    click_dialog(N["field"])


w9_along.done = lambda: a.hands().done() and _pad_on(N["field"])
w9_along.done_what = "the number pad for the distance"


def w9_manual():
    getattr(qj.keypad().field, "selectAll", lambda: None)()
    qj.press_keys(qj.keypad(), ["9"])


w9_manual.done = lambda: abs(anim.offsets_now()["Left"][1] + 9.0) < 1e-3
w9_manual.done_what = "9 typed: the part 9 mm to the front"

w9_sideways = ok_step("w9_sideways", lambda: len(anim.actions("transform", "Left")) == 2, "OK: a second bar")


def w9_left_again():
    w9_left()


w9_left_again.ready = lambda: part_still("Left") and abs(anim.offsets_now()["Left"][1] + 9.0) < 1e-3
w9_left_again.ready_what = "the part where Manual Explode sent it"
w9_left_again.done, w9_left_again.done_what = w9_left.done, w9_left.done_what


# -- W10: the view -----------------------------------------------------------------------------------------------------------------
def w10_palette():
    tools = qj.palette_state().get("tools") or []
    if N["quest"]:
        h.check("W10 the Quest offers no View and no Publish Video", "View" not in tools and "Publish Video" not in tools
                and "VIEW" not in qj.palette_state().get("groups"), tools)
        return
    h.check("W10 a PC's VR offers View and Publish Video", "View" in tools and "Publish Video" in tools, tools)
    del N["told"][:]
    qj.palette_click(qj.tool_target("View"))


w10_palette.done = lambda: N["quest"] or ui().HEADSET_VIEW in N["told"]
w10_palette.done_what = "View: said that the head is the view"


def w10_camera():
    view = anim.view_module().view_of(anim.doc())
    camera = dict(anim.view_module().camera_of(view))
    camera["position"] = [c + 40.0 for c in camera["position"]]
    anim.view_module().set_camera(view, camera)
    N["ticks"] = 0
    tick = ui()._tick
    N["tick"] = tick

    def counted():
        N["ticks"] += 1
        tick()

    ui().STATE["timer"].timeout.connect(counted)
    N["counted"] = counted


w10_camera.done = lambda: N["ticks"] >= 4
w10_camera.done_what = "the workspace looked at the view four times"


def w10_checked():
    ui().STATE["timer"].timeout.disconnect(N["counted"])
    h.check("W10 the 3D view's own camera moved: no View action recorded", not anim.actions("view"), anim.actions("view"))
    a.press("primary", 4)


w10_checked.done = lambda: a.hands().done() and a.ctx().open_panel == "x" and seen(timeline_panel())
w10_checked.done_what = "X: the timeline with everything on it"


def w10_ring():
    from fission180 import marking_menu

    ui().open_marking_menu(QtCore.QPoint(600, 500))
    menu = marking_menu._last_menu["widget"]
    ring = [slot.text() for slot in menu.slots]
    menu.close()
    wanted = ["Transform Components", "Show/Hide", "Undo", "Auto Explode: One Level", "Restore Home", "Create Callout"]
    if not N["quest"]:
        wanted.append("Publish Video")
    h.check("W10 A's marking menu: the workspace's commands%s" % (", without Publish Video" if N["quest"] else ""),
            ring[1:] == wanted, ring)


def w10_picture():
    timeline_panel().picture().save(os.path.join(h.OUT_DIR, "vr-animation-full.png"))


# -- W11: back to Design --------------------------------------------------------------------------------------------------------------
def w11_menu():
    a.press("menu", 4)


w11_menu.done = lambda: a.hands().done() and home.menu_open()
w11_menu.done_what = "≡ open"


def w11_leave():
    click(home.menu().spot(("workspace", "design")))


w11_leave.done = lambda: a.hands().done() and not ui().active()
w11_leave.done_what = "≡ > Design"


def w11_x():
    h.check("W11 every part is drawn where the design has it", at_home() and in_room("Knob") == (0.0, 0.0, 0.0),
            (at_home(), in_room("Knob")))
    a.press("primary", 4)


def _design_line():
    from fission180 import timeline_ui

    return seen(panel_of(timeline_ui.widget()))


w11_x.done = lambda: a.hands().done() and a.ctx().open_panel == "x" and _design_line()
w11_x.done_what = "X: the design's timeline again"


def w11_left():
    h.check("W11 the ANIMATION TIMELINE is off the panel, and as the window has it", timeline_panel() is None
            and not tl().widget().headset)
    ui().enter_workspace()


w11_left.done = lambda: seen(timeline_panel())
w11_left.done_what = "the workspace entered another way with X open: its timeline in the design's place"


def w_put_back():
    from fission180 import commands, vr_input, vr_settings

    commands.tell = N["tell"]
    ui().STATE["clock"], ui().STATE["stopwatch"] = N["clock"], N["stopwatch"]
    if N["quest"]:
        vr_settings.set_smoothing(N["smoothing"])
        a.ctx().apply_settings()
        a.hands().clear()
        qj.J["hands"] = a.S["hands"] = vr_input.TEST = None
        if a.ctx().open_panel.name:
            a.ctx().open_panel.close()
        N["name"] = App.ActiveDocument.Name
        App.closeDocument(N["name"])


def w_closed():
    h.check("W the Quest: VR still on, the design closed", a.vv().running())


w_closed.ready = lambda: N["name"] not in App.listDocuments()
w_closed.ready_what = "the design closed"


# -- W12: VR off (a PC) -------------------------------------------------------------------------------------------------------------------
def w12_stop():
    w_put_back()
    Gui.runCommand("Fission180_VR")


w12_stop.done = lambda: not a.vv().running()
w12_stop.done_what = "VR ended"


def w12_window():
    line = tl().widget()
    ui().refresh()
    h.check("W12 VR off: the timeline fills the window's bar again", not line.headset and line.title.isVisible()
            and line.canvas.width() > tl().VR_W, (line.width(), line.canvas.width()))
    h.check("W12 ... and says that the view is recorded", line.view_state.text() == "View: recording"
            and line.view_state.isVisible(), line.view_state.text())


ANIMATE = (
    [w1_menu, w1_enter, w1_told, w2_panel, w3_drag, w3_checked]
    + qj.palette_tool("Auto Explode: All Levels", ANIM)
    + [w4_opened, w4_ok, w4_bars, w5_play, w5_eye, w5_pause, w5_paused, w5_end, w6_scrubbed]
    + [w7_menu, w7_edit, w7_field, w7_type, w7_ok, w7_x, w7_stretch, w7_stretched, w7_undo]
    + [w8_x, w8_new, w8_ok, w8_rename, w8_type, w8_tab_menu, w8_duplicate, w8_first, w8_stick, w8_scroll, w8_whole, w9_pick]
    + qj.palette_tool("Transform Components", ANIM)
    + [w9_field, w9_type, w9_ok, w9_moved]
    + in_transform("Show/Hide", lambda: bool(anim.actions("visibility", "Lid")), "a visibility bar")
    + [w9_hidden]
    + qj.palette_tool("Create Callout", ANIM)
    + [w9_point, w9_text, w9_word, w9_callout, w9_left]
    + in_transform("Manual Explode")
    + [w9_arrow, w9_along, w9_manual, w9_sideways, w9_left_again]
    + in_transform("Restore Home", lambda: in_room("Left") == (0.0, 0.0, 0.0), "the part back where the design has it")
    + [qj.open_y(ANIM, "view"), w10_palette, w10_camera, w10_checked, w10_ring, w10_picture]
    + [w11_menu, w11_leave, w11_x, w11_left]
)


def steps(xr=None, quest=False):
    """xr: a pretend headset (fake_xr.FakeXR): a PC's VR, started and ended here; quest: VR runs
    already, in Quest mode."""
    N["xr"], N["quest"] = xr, bool(quest)
    if quest:
        return [w_design, w_ready] + ANIMATE + [w_put_back, w_closed]
    return [w_design, w_vr, w_ready] + ANIMATE + [w12_stop, w12_window]
