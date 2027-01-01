# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode, the flat pages as big screens in the room (fission180/vr_home.py; Luca, 2026-12-31: "id LIKE
a home page", "add drawings and electronics", "have the screen start off in front of you, but allow the user
to move and resize the screen just as they would with the objects and workspace"), driven through VR's own
layers: the pretend controllers' laser, trigger, A, B, sticks and grips. Steps for quest_mode_gui.py (after
the bug hunt); on their own, in about a minute:

    FISSION180_QUEST_ONLY=pages tools/fission180/android/quest_mode_check.sh

QP1  Every design closed: the Home page is a screen in front of you, without the start card; nothing on it
     that cannot work on the Quest. The laser on its search box: VR's keyboard comes and types there. Home's
     tab closed too: the start card; ≡ > Home: the page again.
QP2  A schematic: a screen in front of you, the design's world empty. The laser takes a part and its pin; with
     the left trigger held (Shift) one more; A on a part is the right click (its menu on the screen, a click on
     an entry of it runs it); Y > Net draws a wire from pin to pin, B (Esc) ends it; the right stick zooms the
     page about the laser, the left one moves it.
QP3  The grips: one carries the screen to the side with the hand, both make it larger; the page's picture gets
     finer, the design's world stays. There, a small button of the page and a pin of the schematic are still
     hit with the laser. Its size is kept for the next time.
QP4  The board: the same screen, where it is. A trace is taken with the laser. The 3D board: the ordinary 3D view.
QP5  A design: its world, as it was. ≡ > File > New Drawing: its dialog in VR, the sheet on the screen, in
     front of you at the size chosen last. The base view placed with the laser, a dimension put on an edge.
     A drag with the left stick and the wheel on the sheet as on the schematic.
QP6  ≡ > Reset to true size: the screen straight ahead at its normal size; the design's world untouched.
     The design in front again: the world as it was.
QP7  A save in Quest mode puts the design's picture into its file (fission180/save_picture.py): its body in its colour, seen
     from its Home side, nothing of what is hidden; no OpenGL context made for it. When none can be made, the picture the
     file had stays. ≡ > Home: the design's tile shows it.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import drawing_fixtures
from Fission180Tests.gui import drawing_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_hunt_steps as qh
from Fission180Tests.gui import quest_journey_steps as qj

P = {}


# -- the screen -------------------------------------------------------------------------------------
def screen():
    return qj.ctx().screen


def panel():
    found = screen()
    return found.panel if found is not None and found.shown() else None


def kind():
    return screen().kind if panel() is not None else None


def up_to_date():
    """The screen's picture is the page as it is now."""
    shown = panel()
    return shown is not None and shown.digest is not None and shown.digest == shown.desktop_digest()


def shows(widget):
    """Wait for this page on the screen, its picture up to date."""
    h.wait_for(lambda: panel() is not None and up_to_date() and (
        panel().widget is widget or panel().widget.isAncestorOf(widget)), "the page on the big screen")
    qh.rest()


def textures():
    """The screen's textures as they are now (copies)."""
    return [tile.texture.copy() for tile in panel()._tiles]


def page_spot(widget, point):
    """The panel pixel of a point (in pixels, not rounded) of a widget of the page."""
    corner = widget.mapTo(panel().widget, QtCore.QPoint(0, 0))
    x, y = panel().panel_pixel(corner)
    x1, y1 = panel().panel_pixel(corner + QtCore.QPoint(100, 100))
    return x + (x1 - x) / 100.0 * point[0], y + (y1 - y) / 100.0 * point[1]


def laser(widget, point, button="trigger", wait=True):
    """The laser onto a point of the page, a look, then the button pressed and let go (not waited for when it
    opens a menu that waits for its answer: the step's `done` does)."""
    shown = panel()
    x, y = page_spot(widget, point)
    aimed = qj._right_on_panel(shown, x / float(shown.w_px), y / float(shown.h_px))
    qj.hands().then(4, right=aimed)
    qh.rest()
    qj.right_press(aimed, button)
    if wait:
        qh.rest()


def point_at(widget, point):
    shown = panel()
    x, y = page_spot(widget, point)
    qj.hands().then(4, right=qj._right_on_panel(shown, x / float(shown.w_px), y / float(shown.h_px)))
    qh.rest()


def grip(*moves):
    """The grips closed, moved (a (left, right) pair of places from the head, None: that hand is open), let go;
    a rest until the screen is where the hands put it."""
    def hand(place, squeeze):
        return dict(squeeze=0.0) if place is None else dict(at=place, turn=(0.0, 0.0, 0.0, 1.0), squeeze=squeeze)

    first, last = moves[0], moves[-1]
    qj.hands().then(3, left=hand(first[0], 0.0), right=hand(first[1], 0.0))
    for left, right in moves:
        qj.hands().then(6, left=hand(left, 1.0), right=hand(right, 1.0))
    qj.hands().then(3, left=hand(last[0], 0.0), right=hand(last[1], 0.0))
    qh.rest()
    h.wait_for(lambda: not screen().holding() and screen().place.grab.settled(), "the screen where the hands put it")


def world():
    return qj.ctx().world.state()


def same_world(one, other):
    """The design's world (its place, turn and scale) is the same."""
    def flat(state):
        return [n for part in state for n in (part if isinstance(part, (tuple, list)) else (part,))]

    return len(flat(one)) == len(flat(other)) and all(abs(a - b) < 1e-6 for a, b in zip(flat(one), flat(other)))


def menu(action):
    """≡, then the laser + trigger on an entry."""
    if qj.open_panel() != "menu":
        qj.left_tap("menu")
    h.wait_for(lambda: qj.open_panel() == "menu" and qj.menus().menu.shown and qj.menus().menu.model is not None,
               "≡ opened the menu")
    qh.rest()
    qj.menu_click(action)


def menu_closed():
    if qj.open_panel() == "menu":
        qj.left_tap("menu")
    h.wait_for(lambda: qj.hands().done() and qj.open_panel() is None, "≡ closed")


# -- QP1: Home ----------------------------------------------------------------------------------------
def qp1_home():
    from fission180 import home_ui

    qj.hands()
    qh.rest()
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    h.wait_for(lambda: kind() == "home" and up_to_date(), "every design closed: Home on the big screen")
    qh.rest()
    shown = panel()
    h.check("QP1 every design closed: the Home page is a screen in the room", shown.widget is home_ui.view())
    h.check("QP1 ... and no start card", not qj.slot("start card").visible())
    away = [p - e for p, e in zip(shown.pose[0], qj.ctx().frame.head[0])]
    h.check("QP1 ... in front of you", math.hypot(away[0], away[2]) > 0.3 and away[2] < 0.0, away)


def qp1_what_works():
    from fission180 import home_ui
    from fission180 import quest_shell_core as core

    view = home_ui.view()
    for name in core.HOME_LEFT_OUT:
        part = view.findChild(QtWidgets.QWidget, name)
        h.check("QP1 Home does not show what cannot work on the Quest (%s)" % name,
                part is not None and not part.isVisible())
    titles = [row.title.text() for row in view.rows.values()]
    h.check("QP1 ... the designs here are on This headset, not on a computer",
            "This headset" in titles and not any("computer" in title for title in titles), titles)
    h.check("QP1 ... New design, Open, Preferences and the AI panel are there",
            all(b.isVisible() for b in (view.new_button, view.open_button, view.preferences_button,
                                        view.ai_panel_button)))


def qp1_type():
    from fission180 import home_ui

    view = home_ui.view()
    qh.on_widget(view.search)
    keyboard = qj.keyboard()
    h.wait_for(lambda: keyboard.visible() and keyboard.field is view.search, "VR's keyboard for Home's search box")
    qj.type_word("lamp")
    h.check("QP1 Home's search box is typed into on VR's keyboard", view.search.text() == "lamp", view.search.text())
    view.search.clear()
    view.setFocus()
    h.wait_for(lambda: not keyboard.visible(), "VR's keyboard away")


def qp1_closed():
    from fission180 import home_ui

    home_ui.subwindow().close()
    card = qj.slot("start card")
    h.wait_for(lambda: panel() is None and card.visible(), "Home's tab closed: the start card")
    h.check("QP1 Home's tab closed too: the start card says where to start", qj.ctx().screen is None)
    menu(("quick", "Home"))
    h.wait_for(lambda: kind() == "home" and up_to_date(), "≡ > Home: the page again")
    qh.rest()
    h.check("QP1 ≡ > Home brings the page, the card goes", not card.visible())
    menu_closed()


# -- QP2: a schematic --------------------------------------------------------------------------------
def editor():
    from fission180 import electronics_ui

    return electronics_ui.editor()


def pin_px(name, number):
    """A pin's connecting end in the canvas's pixels."""
    from fission180.ecad import sch_ops

    page = editor()
    return page.canvas.view.to_px(*sch_ops.pin_place(page.design, name, number)[1:])


def part_px(name):
    """The middle of a part."""
    (x0, y0), (x1, y1) = pin_px(name, "1"), pin_px(name, "2")
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def chosen():
    """The names of the parts that are chosen."""
    page = editor()
    return sorted(next(iter(page.thing(uid).instances.values()))[0] for uid in page.uids()
                  if hasattr(page.thing(uid), "instances"))


def wires():
    page = editor()
    return len(page.sheet_things().wires)


def qp2_open():
    from fission180 import electronics, electronics_ui
    from Fission180Tests import ecad_lamp

    doc = App.newDocument("QuestLamp")
    P["circuit"] = doc.Name
    P["board"] = electronics.create(doc, "Lamp", design=ecad_lamp.lamp())
    doc.recompute()
    electronics_ui.open_editor("elec_schematic", P["board"])
    shows(editor())
    h.check("QP2 a schematic is a big screen in the room", kind() == "page")
    h.check("QP2 ... the design's world is empty meanwhile", qj.ctx().view is None)
    P["start_pose"], P["start_width"] = panel().pose, panel().width_m


def qp2_pick():
    page = editor()
    laser(page.canvas, part_px("R1"))
    h.check("QP2 the laser takes a part", chosen() == ["R1"], chosen())
    qj.hands().then(2, left=dict(trigger=1.0))
    laser(page.canvas, part_px("D1"))
    qj.hands().then(2, left=dict(trigger=0.0))
    qh.rest()
    h.check("QP2 with the left trigger held (Shift) one more", chosen() == ["D1", "R1"], chosen())


def qp2_right_click():
    laser(editor().canvas, part_px("R1"), "primary", wait=False)


qp2_right_click.done = lambda: qj.hands().done() and qh._menu_seen()
qp2_right_click.done_what = "A on a part: its menu on the screen"


def qp2_menu():
    from fission180 import vr_math as m

    box = qj.mirrored(qh._menu())
    P["menu"] = qh._menu()
    words = [a.text() for a in qh._menu().actions() if a.text()]
    h.check("QP2 A on a part opens its right-click menu", len(words) > 2, words)
    local = m.pose_apply(m.pose_inverse(panel().pose), box.pose[0])
    h.check("QP2 ... on the screen, just in front of the page", 0.0 < local[2] < 0.05
            and abs(local[0]) < panel().width_m / 2.0 + box.width_m, local)
    qh.tap_b()


qp2_menu.done = lambda: qh._menu() is None
qp2_menu.done_what = "B closed the menu"


def qp2_again():
    laser(editor().canvas, part_px("R1"), "primary", wait=False)


qp2_again.done = qp2_right_click.done
qp2_again.done_what = qp2_right_click.done_what


def qp2_beside():
    past = qj._right_on_panel(panel(), 0.5, -0.6)  # (above the screen: nothing is there)
    qj.hands().then(4, right=past)
    qj.right_press(past, "trigger")


qp2_beside.done = qp2_menu.done
qp2_beside.done_what = "a press at nothing closed the menu"


def qp2_wire():
    page = editor()
    h.check("QP2 B closes the menu, the part stays chosen", bool(page.uids()), page.uids())
    before = wires()
    qh.tool("Net")
    a, b = pin_px("J1", "2"), pin_px("D1", "1")
    P["tool"] = page.canvas.tool
    h.check("QP2 Y > Net starts the wire tool", page.canvas.tool is not page.canvas.idle, page.canvas.tool)
    if qj.open_panel() == "y":
        qj.left_tap("secondary")
        h.wait_for(lambda: qj.hands().done() and qj.open_panel() is None, "Y closed")
    laser(page.canvas, a)
    laser(page.canvas, b)
    h.check("QP2 the laser draws a wire from pin to pin", wires() > before, (before, wires()))
    qh.tap_b()
    h.check("QP2 B (Esc) ends the tool", page.canvas.tool is page.canvas.idle, page.canvas.tool)


def qp2_sticks():
    page = editor()
    spot = part_px("R1")
    point_at(page.canvas, spot)
    scale = page.canvas.view.scale
    qj.hands().then(8, right=dict(stick=(0.0, 1.0))).then(2, right=dict(stick=(0.0, 0.0)))
    qh.rest()
    now = part_px("R1")
    h.check("QP2 the right stick zooms the schematic", page.canvas.view.scale > scale * 1.05,
            (scale, page.canvas.view.scale))
    h.check("QP2 ... about the laser's spot", math.dist(now, spot) < 12.0, (spot, now))
    qj.hands().then(8, left=dict(stick=(1.0, 0.0))).then(2, left=dict(stick=(0.0, 0.0)))
    qh.rest()
    moved = part_px("R1")
    h.check("QP2 the left stick moves the page inside the screen", moved[0] < now[0] - 20.0 and
            abs(moved[1] - now[1]) < 2.0, (now, moved))
    h.check("QP2 ... the screen itself stays", panel().pose == P["start_pose"])
    page.canvas.fit()
    qh.rest()


# -- QP3: the grips --------------------------------------------------------------------------------------
LEFT, RIGHT = (-0.15, -0.3, -0.4), (0.15, -0.3, -0.4)


def qp3_move():
    from fission180 import vr_math as m

    before, P["world"] = panel().pose, world()
    grip((None, RIGHT), (None, (0.75, -0.2, -0.4)))
    by = m.sub(panel().pose[0], before[0])
    h.check("QP3 the right grip carries the screen with the hand", m.length(m.sub(by, (0.6, 0.1, 0.0))) < 2e-3, by)
    h.check("QP3 ... at the same size", abs(panel().width_m - P["start_width"]) < 1e-6, panel().width_m)


def qp3_resize():
    from fission180 import vr_settings

    away = panel().eye_m
    grip((LEFT, RIGHT), ((-0.33, -0.3, -0.4), (0.33, -0.3, -0.4)))
    h.check("QP3 both grips make it larger, as far apart as the hands went",
            abs(panel().width_m / P["start_width"] - 2.2) < 0.02, panel().width_m / P["start_width"])
    h.check("QP3 ... no further away: its buttons look larger", panel().eye_m < away + 0.05, (away, panel().eye_m))
    h.wait_for(up_to_date, "the larger screen's picture")
    fine = panel().fine
    h.check("QP3 ... its picture finer, so the text stays sharp", fine > 1.0, fine)
    h.check("QP3 ... the design's world stays", world() == P["world"], (world(), P["world"]))
    h.check("QP3 ... the size is kept for the next time", vr_settings.screen_size().startswith("2.2"),
            vr_settings.screen_size())
    P["pose"], P["width"] = panel().pose, panel().width_m


def qp3_hit():
    """A small button and a pin, at the new size and place."""
    page = editor()
    tabs = page.panels.tabBar()
    index = next(i for i in range(tabs.count()) if tabs.tabText(i) == "Errors")
    qh.on_widget(tabs, tabs.tabRect(index).center())
    h.check("QP3 a small button of the page is hit there (the tab Errors)", page.panels.currentIndex() == index,
            page.panels.currentIndex())
    button = page.grid_button.rect().center()
    laser(page.grid_button, (button.x(), button.y()), wait=False)  # (a drop-down runs a loop of its own)


qp3_hit.done = lambda: qj.hands().done() and qh._menu_seen()
qp3_hit.done_what = "the grid's drop-down on the screen"


def qp3_drop_down():
    page, box = editor(), qh._menu()
    shown = qj.mirrored(box)
    h.check("QP3 a drop-down grows with the screen", abs(shown.px_per_m / panel().px_per_m - 1.0) < 0.02,
            (shown.px_per_m, panel().px_per_m))
    entry = next(a for a in box.actions() if a.isEnabled() and not a.isSeparator() and a.menu() is None
                 and not a.isChecked())
    P["grid"] = page.canvas.grid.fine
    x, y = shown.panel_pixel(box.actionGeometry(entry).center())
    qj.right_press(qj._right_on_panel(shown, x / float(shown.w_px), y / float(shown.h_px)), "trigger")


qp3_drop_down.done = lambda: qj.hands().done() and qh._menu() is None
qp3_drop_down.done_what = "the entry chosen, the drop-down gone"


def qp3_pins():
    page = editor()
    h.check("QP3 ... and its entries are hit", page.canvas.grid.fine != P["grid"], page.canvas.grid.fine)
    canvas = page.canvas
    for name, number in (("J1", "1"), ("R1", "2"), ("D1", "2")):
        point_at(canvas, pin_px(name, number))
        off = math.dist(canvas.view.to_px(*canvas.at), pin_px(name, number))
        h.check("QP3 the laser points at the pin %s of %s to the pixel" % (number, name), off <= 1.0, off)
    point_at(canvas, part_px("R1"))  # (it lights up under the laser)
    h.wait_for(up_to_date, "the screen's picture")
    sent, pieces = panel().pieces
    h.check("QP3 only the pieces of the picture that changed are sent", 0 < sent < pieces / 2.0, (sent, pieces))
    now = textures()
    panel()._alpha = None  # (as if nothing had been sent yet)
    panel().refresh(panel()._now, force=True)
    same = [bool(one.image == two.image) for one, two in zip(now, textures())]
    h.check("QP3 ... and they make up the page", all(same) and len(same) == pieces and now[0].image != now[-1].image,
            same)
    laser(canvas, part_px("D1"))
    h.check("QP3 ... and takes the part it points at", chosen() == ["D1"], chosen())


# -- QP4: the board -------------------------------------------------------------------------------------
def qp4_board():
    from fission180 import electronics_ui

    electronics_ui.open_editor("elec_pcb", P["board"])
    shows(editor())
    h.check("QP4 the board is on the same screen, where it is", panel().pose == P["pose"]
            and abs(panel().scale - screen().place.scale) < 1e-9, (panel().pose, P["pose"]))


def qp4_trace():
    page = editor()
    canvas = page.canvas
    trace = next(one for one in page.design.board.tracks if one.mid is None)
    laser(canvas, canvas.view.to_px((trace.x1 + trace.x2) / 2.0, (trace.y1 + trace.y2) / 2.0))
    h.check("QP4 the laser takes a trace of the board", trace.uid in canvas.selection, canvas.selection)


def qp5_design():
    doc = App.newDocument("QuestPlate")
    P["plate"] = doc.Name
    drawing_fixtures.block(doc)
    doc.recompute()


qp5_design.done = lambda: qj.ctx().view is not None and qj.vv().STATE.get("doc") == P["plate"] and panel() is None
qp5_design.done_what = "a design in front: the screen gone, VR shows the design"


def qp5_new_drawing():
    P["world"] = world()
    menu(("file_menu",))
    h.wait_for(lambda: qj.menus().menu.page == "file" and qj.menus().state().get("file_enabled"), "the File page")
    labels = list(qj.menus().state()["file_enabled"])
    h.check("QP5 ≡ > File offers New Drawing", "New Drawing" in labels, labels)
    qj.menu_click(("file", labels.index("New Drawing")))


qp5_new_drawing.done = lambda: di.panel_of("CreateDrawingPanel") is not None
qp5_new_drawing.done_what = "the Create Drawing dialog"


def press_ok():
    button = qj.ok_button()
    if h.check("QP5 the dialog's OK is in VR", button is not None and qj.mirrored(button) is not None, button):
        qh.on_widget(button)


def on_sheet(x, y):
    """The laser + trigger on a point of the sheet (page millimetres)."""
    view = di.gv()
    spot = di.widget_point(x, y)
    laser(view.viewport(), (spot.x(), spot.y()))


def qp5_dialog():
    dialog = di.panel_of("CreateDrawingPanel")
    for combo, label in ((dialog.standard, "ISO"), (dialog.sheet, "A3")):
        combo.setCurrentIndex(combo.findText(label))
    menu_closed()
    press_ok()


qp5_dialog.done = lambda: di.page() is not None and di.panel_of("BaseViewPanel") is not None and up_to_date()
qp5_dialog.done_what = "the sheet on the big screen, the base view on the laser"


def qp5_place():
    h.check("QP5 the drawing's sheet is on the big screen", panel().widget.isAncestorOf(di.gv()), panel().widget)
    h.check("QP5 ... at the size chosen last", abs(screen().place.scale - 2.2) < 0.02, screen().place.scale)
    P["sheet_pose"] = panel().pose
    shot("drawing_empty")
    on_sheet(150.0, 180.0)
    h.check("QP5 the laser places the base view", len(di.bases()) == 1, di.bases())
    press_ok()


qp5_place.done = lambda: di.panel() is None and up_to_date()
qp5_place.done_what = "the base view placed, its panel gone"


def dimensions():
    from fission180 import drawing

    return [o for o in drawing.annotations(di.page()) if o.TypeId == drawing.DIMENSION]


def qp5_dimension():
    from fission180 import drawing

    di.wait_geometry()
    qh.tool("Dimension")
    if qj.open_panel() == "y":
        qj.left_tap("secondary")
        h.wait_for(lambda: qj.hands().done() and qj.open_panel() is None, "Y closed")
    base = di.bases()[0]
    on_sheet(*drawing.local_to_page(base, (5.0, -10.0)))  # the front's bottom edge: 50 mm between the corners' roundings
    on_sheet(*drawing.local_to_page(base, (5.0, -20.0)))
    values = [drawing.dimension_value(d) for d in dimensions()]
    h.check("QP5 the laser puts a dimension on an edge", len(values) == 1 and abs(values[0] - 50.0) < 1e-6, values)
    qh.tap_b()
    h.check("QP5 B (Esc) ends Dimension", di.panel() is None, di.panel())
    shot("drawing")


def qp5_sticks():
    view = di.gv()
    middle = view.viewport().rect().center()
    spot = (middle.x() + 60, middle.y() - 40)
    point_at(view.viewport(), spot)
    under, scale = view.mapToScene(*spot), view.transform().m11()
    P["sheet"] = (spot, under, scale)
    qj.hands().then(8, right=dict(stick=(0.0, 1.0))).then(2, right=dict(stick=(0.0, 0.0)))


qp5_sticks.done = lambda: qj.hands().done() and di.gv().transform().m11() > P["sheet"][2] * 1.05
qp5_sticks.done_what = "the right stick zooms the sheet"


def qp5_pan():
    view = di.gv()
    (x, y), under, _scale = P["sheet"]
    now = view.mapToScene(x, y)
    slip = math.hypot(now.x() - under.x(), now.y() - under.y()) * view.transform().m11()
    h.check("QP5 the right stick zooms the sheet about the laser's spot", slip <= 6.0, slip)
    P["corner"] = view.mapToScene(0, 0)
    qj.hands().then(20, left=dict(stick=(1.0, 0.0))).then(2, left=dict(stick=(0.0, 0.0)))


qp5_pan.done = lambda: qj.hands().done() and abs(di.gv().mapToScene(0, 0).x() - P["corner"].x()) > 1.0
qp5_pan.done_what = "the left stick moves the sheet inside the screen"


def qp6_reset():
    h.check("QP6 the world of the design was left alone while its drawing showed", same_world(P["world"], world()),
            (P["world"], world()))
    menu(("reset",))


qp6_reset.done = lambda: abs(screen().place.scale - 1.0) < 1e-6 and up_to_date()
qp6_reset.done_what = "the screen at its normal size"


def qp6_design():
    from fission180 import vr_home_core as core
    from fission180 import vr_math as m

    eye = qj.ctx().frame.head[0]
    off = m.length(m.sub(panel().pose[0], eye))
    h.check("QP6 Reset to true size puts the screen back in front", 0.9 * core.HOME_DISTANCE < off < 1.2 * core.HOME_DISTANCE, off)
    h.check("QP6 ... not the design's world", same_world(P["world"], world()), (P["world"], world()))
    if qj.open_panel() != "menu":
        qj.left_tap("menu")
        h.wait_for(lambda: qj.open_panel() == "menu" and qj.menus().menu.model is not None, "≡ opened the menu")
    rows = [(b.action, b.label) for b in qj.menus().menu.model.buttons if b.action[0] == "doc"]
    h.note("≡ rows", rows)
    menu(next(action for action, label in rows if label.startswith("QuestPlate") and "Drawing" not in label))


qp6_design.done = lambda: panel() is None and qj.ctx().view is not None and qj.vv().STATE.get("doc") == P["plate"]
qp6_design.done_what = "≡ > the design's tab: the design in the room, no screen"


def qp6_world():
    h.check("QP6 the design stands where it stood, at its scale", same_world(P["world"], world()), (P["world"], world()))
    menu_closed()


# -- QP7: the designs' pictures -----------------------------------------------------------------------
ORANGE = (0.9, 0.4, 0.1)


def pixels(png):
    import numpy as np

    from fission180.ai import render_core

    return np.array(render_core.png_pixels(png), dtype=int)


def qp7_save():
    import tempfile

    import Part
    from fission180 import quest_gl, save_picture, versions, versions_ui

    doc = App.getDocument(P["plate"])
    doc.getObject("Body").ViewObject.ShapeColor = ORANGE
    cover = doc.addObject("Part::Feature", "Cover")  # (as big as a house, and hidden)
    cover.Shape = Part.makeBox(5000, 5000, 5000)
    doc.recompute()
    cover.ViewObject.Visibility = False
    P["file"] = os.path.join(tempfile.mkdtemp(prefix="fission180-quest-picture-"), "Orange plate.FCStd")
    before, made = quest_gl.status()["renders_outside_vr"], save_picture.STATE["made"]
    versions_ui._write_design(doc, P["file"])
    png = P["picture"] = versions.thumbnail_bytes(P["file"])
    if not h.check("QP7 a design saved in Quest mode has its picture in its file", bool(png)
                   and save_picture.STATE["made"] == made + 1, save_picture.STATE):
        return
    h.check("QP7 ... drawn without the graphics card", quest_gl.status()["renders_outside_vr"] == before, quest_gl.status())
    seen = pixels(png)
    red, green, blue = (seen[:, :, i] for i in range(3))
    body = (red > 90) & (red > green + 30) & (green > blue)
    h.check("QP7 ... the body in its colour, filling the picture; what is hidden is not in it",
            0.15 < body.mean() < 0.8, round(float(body.mean()), 3))
    h.check("QP7 ... on the 3D view's dark grey", tuple(seen[2, 2]) == (42, 42, 42), tuple(seen[2, 2]))
    h.note("the picture", "%.0f ms to read the view, %.0f ms to draw, %d triangles" % save_picture.STATE["costs"])


def qp7_kept():
    from unittest import mock

    from fission180 import save_picture, versions, versions_ui

    doc = App.getDocument(P["plate"])
    kept = save_picture.STATE["kept"]
    with mock.patch.object(save_picture, "_read", side_effect=RuntimeError("no picture can be made")), \
            mock.patch.object(save_picture, "warn") as warned:
        versions_ui._write_design(doc)
    h.check("QP7 no new picture can be made: the save goes through, the picture before stays",
            versions.thumbnail_bytes(P["file"]) == P["picture"] and save_picture.STATE["kept"] == kept + 1, save_picture.STATE)
    h.check("QP7 ... with one line in the report", warned.call_count == 1, warned.call_args_list)
    menu(("quick", "Home"))


qp7_kept.done = lambda: kind() == "home" and up_to_date()
qp7_kept.done_what = "≡ > Home: the page on the screen"


def tile():
    """The saved design's tile in Home's Recent row, or None."""
    from fission180 import home_ui

    for tiles in home_ui.view().findChildren(QtWidgets.QListWidget):
        for i in range(tiles.count()):
            data = tiles.item(i).data(home_ui._KIND)
            if data and data[0] == "recent" and os.path.basename(data[2]) == os.path.basename(P["file"]):
                return tiles.item(i)
    return None


def orange_tile():
    """How much of the tile's picture has the body's colour."""
    found = tile()
    if found is None:
        return 0.0
    image = found.icon().pixmap(QtCore.QSize(160, 160)).toImage()
    spots = [image.pixelColor(x, y) for x in range(0, image.width(), 4) for y in range(0, image.height(), 4)]
    return sum(c.red() > 90 and c.red() > c.green() + 30 for c in spots) / float(max(1, len(spots)))


def qp7_home():
    h.wait_for(lambda: orange_tile() > 0.1 and up_to_date(), "the design's picture on its tile")
    h.check("QP7 Home shows the picture of the design saved in Quest mode", orange_tile() > 0.1, orange_tile())
    menu_closed()
    shot("qp7_home")


def shot(name, **how):
    """(While looking at it: FISSION180_VR_SHOTS=folder; not in a test run: it draws in a context of its own.)"""
    folder = os.environ.get("FISSION180_VR_SHOTS")
    if folder:
        from Fission180Tests.gui import vr_shot

        h.note("picture", vr_shot.shoot(os.path.join(folder, name + ".png"), **how))


STEPS = [qp1_home, qp1_what_works, qp1_type, qp1_closed, qp2_open, qp2_pick, qp2_right_click, qp2_menu, qp2_again,
         qp2_beside, qp2_wire, qp2_sticks,
         qp3_move, qp3_resize, qp3_hit, qp3_drop_down, qp3_pins, qp4_board, qp4_trace, qp5_design, qp5_new_drawing, qp5_dialog,
         qp5_place, qp5_dimension, qp5_sticks, qp5_pan, qp6_reset, qp6_design, qp6_world,
         qp7_save, qp7_kept, qp7_home]
