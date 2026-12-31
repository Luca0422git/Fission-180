# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Home page in VR (fission180/vr_home.py; Luca, 2026-12-14, in the Quest 3: "There's no home
screen. So having a home tab is kind of useless. That also means I can't create a new sketch or
select a current one"): steps vr_app_steps runs with the 400 x 200 x 100 mm design, in the GUI
scenario vr_app (a pretend headset) and in xr_check.sh's stage 3b (the real module and Monado's
simulated headset). Everything is done as in the headset: the right laser (pretend controllers,
vr_drive) on the real panels, the trigger, A, X, Y and ≡ of the controllers.

Q1 The design saved (it is then in Home's Recent); closed with the ≡ menu's x on its tab, the last
   design: Home comes to the front and VR shows the Home page as a screen in front of you, in the
   room (not on a controller, not following the head), 1 m ahead, facing you, readable (at least
   HOME_PX_PER_M pixels a metre, at most HOME_MAX_W wide); the design's world is empty. The right
   grip held and moved: the screen goes with the hand, the design's world does not (Luca, 2026-12-31: "have
   the screen start off in front of you, but allow the user to move and resize the screen just as they
   would with the objects and workspace"). Both grips pulled apart: twice as big, its size kept for the next
   time; what follows is clicked at that size and place.
Q2 The screen's picture IS the desktop's Home page (its digest is that of the page grabbed now);
   the trigger on Home's search box gives it the keyboard and VR's text keyboard (vr_keyboard)
   comes for it, not the number pad, with no typing note (vr_home.NOTE_TEXT) over the screen;
   typed (on the real keyboard), the page changes and the screen's picture follows (live); the
   keyboard away: no note. ≡ > Reset to true size: the screen straight ahead again at its normal size.
Q3 Two trigger pulls on the design's tile in Recent (a double-click, as on the desktop) open it:
   the screen goes, VR shows the design at true size, centred on its middle.
Q4 The world zoomed and moved with the grips; ≡ > Home (quick access): the Home page in front
   again (placed afresh), the design open behind it, the world empty. The design's tab in the ≡
   menu: VR shows the design with its world as it was, not put in front afresh (the review of
   round 4: visiting Home reset it). ≡ > Home again; A on the design's tile: its right-click menu
   (Open, Pin...) shows as a panel on the Home screen, where it opened.
Q5 The trigger on New design: a new design, the screen goes, VR shows the new design. Y > Create
   Sketch (the palette's inner arc): the origin's plane squares; the laser on the XY square and
   the trigger: a sketch on the XY plane opens (Luca: "I can't create a new sketch").
Q6 Back on the saved design: X opens the browser and timeline; two trigger pulls on its sketch's
   row in the browser edit that sketch (Luca: "... or select a current one").
Q7 (before M) VR started while the Home tab is in front (the design open behind it): VR runs and
   shows the Home screen, the world empty; the design's tab in front: VR shows the design.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_app_steps as a

Q = {}
NAME = "VrHome"


def _layer(name):
    found = [slot.layer for slot in a.ctx().slots if slot.name == name and slot.on]
    return found[0] if found else None


def screens():
    panels = _layer("panels")
    return panels.windows.screens if panels is not None else None


def home_screen():
    """VR's big screen (one for every flat page)."""
    found = screens()
    return found.screen if found is not None else None


def home_panel():
    from fission180 import vr_home

    screen = home_screen()
    return screen.panel if screen is not None and screen.shown() and screen.kind == vr_home.HOME else None


def popups():
    panels = _layer("panels")
    return panels.windows.popups if panels is not None else None


def page():
    from fission180 import home_ui

    return home_ui.view()


def home_active():
    from fission180 import home_ui

    return home_ui.is_active()


def _close(p, q, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(p, q))


def spot_on(panel, widget, point=None):
    """(panel, x_px, y_px) of a point of a widget shown on a mirror panel (its middle by default)."""
    point = point if point is not None else widget.rect().center()
    x, y = panel.panel_pixel(widget.mapTo(panel.widget, point))
    return panel, x, y


def laser_click(spot, button="trigger", double=False):
    """The right laser onto spot, then `button` ("trigger": the left mouse button, "primary": A,
    the right one) pressed and let go; double: twice, quickly (a double-click: a few frames apart,
    well inside the double-click time also at xr_check's ~15 frames a second)."""
    aimed = a._aimed_at(spot)
    if not h.check("Q the laser can be aimed at %s" % (spot[0].name if spot[0] is not None else "a panel"),
                   aimed is not None, spot):
        return
    down, up = (1.0, 0.0) if button == "trigger" else (True, False)
    hands = a.hands()
    hands.then(3, right=aimed).then(2, right={button: down}).then(1, right={button: up})
    if double:
        hands.then(2, right={button: down}).then(1, right={button: up})
    hands.then(3, right={button: up})


def straight():
    """The right hand as vr_scene_steps.place wants it: its laser straight ahead (no turn)."""
    a.hands().state[1]["turn"] = (0.0, 0.0, 0.0, 1.0)


def same_picture():
    """The Home screen's picture is the desktop's Home page as it is now."""
    panel = home_panel()
    return panel is not None and panel.digest is not None and panel.digest == panel.desktop_digest()


def world_empty():
    c = a.ctx()
    return c.view is None and c.room.world_switch.whichChild.getValue() == -1


def doc_of(path):
    from fission180 import versions

    for doc in App.listDocuments().values():
        if doc.FileName and versions.same_path(doc.FileName, path):
            return doc
    return None


def view_of(doc):
    try:
        return Gui.getDocument(doc.Name).ActiveView if doc is not None else None
    except Exception:
        return None


def shows(doc):
    """VR shows this design's 3D view."""
    view = view_of(doc)
    c = a.ctx()
    return view is not None and c.view is not None and a._scene_of(c.view) == a._scene_of(view)


def menu():
    menus = _layer("menus")
    return menus.menu if menus is not None else None


def menu_open():
    return a.ctx().open_panel == "menu" and menu() is not None and menu().shown and menu().model is not None


# -- Q1: closing the last design shows Home -----------------------------------------------------------
def q_save():
    from fission180 import home_ui

    h.check("Q1 the Home tab is not in front (the design is)", not home_ui.is_active())
    path = Q["path"] = os.path.join(h.OUT_DIR, NAME + ".FCStd")
    if os.path.exists(path):
        os.remove(path)
    doc = App.ActiveDocument
    Q["doc"] = doc.Name
    doc.saveAs(path)


def _recorded():
    from fission180 import home_core, home_ui, versions

    return home_core.find(home_ui.load_state(), versions.path_key(Q["path"])) is not None


q_save.done = lambda: _recorded()
q_save.done_what = "the design saved and in Home's Recent"


def q_menu():
    a.press("menu", 4)


q_menu.done = lambda: a.hands().done() and menu_open()
q_menu.done_what = "≡ open"


def q_close():
    labels = [(b.action[1], b.label) for b in menu().model.buttons if b.action[0] == "doc"]
    mine = [i for i, label in labels if label.startswith(NAME)]
    h.check("Q1 the ≡ menu lists the design's tab", bool(mine), labels)
    if mine:
        laser_click(menu().spot(("doc_close", mine[0])))


q_close.done = lambda: a.hands().done() and Q["doc"] not in App.listDocuments() and home_active() \
    and home_panel() is not None and home_panel().digest is not None
q_close.done_what = "the design closed with the ≡ menu's x, the Home screen showing"


def q_home_shown():
    from fission180 import home_ui, vr_home_core as core
    from fission180 import vr_math as m

    c = a.ctx()
    screen, panel = home_screen(), home_panel()
    h.check("Q1 closing the last design (≡ x) brings Home to the front", home_ui.is_active())
    h.check("Q1 VR shows the desktop's Home page as a screen", panel is not None and panel.widget is page(),
            panel and panel.widget)
    h.check("Q1 ... in the room (not on a controller: it never follows the head)", panel.parent == c.room.overlay)
    h.check("Q1 the design's world is empty meanwhile", world_empty(),
            (c.view, c.room.world_switch.whichChild.getValue()))
    head = screen.placed_head
    placed = core.home_pose(head) if head is not None else None
    h.check("Q1 it was placed in front of you when it appeared", placed is not None
            and _close(panel.pose[0], placed[0]) and _close(panel.pose[1], placed[1]), (panel.pose, head))
    if head is not None:
        flat = m.sub(panel.pose[0], head[0])
        h.check("Q1 ... %.1f m ahead" % core.HOME_DISTANCE,
                abs((flat[0] ** 2 + flat[2] ** 2) ** 0.5 - core.HOME_DISTANCE) < 1e-6, flat)
        normal = m.qrot(panel.pose[1], (0.0, 0.0, 1.0))
        h.check("Q1 ... facing you", m.dot(normal, m.normalized(m.sub(head[0], panel.pose[0]))) > 0.999, normal)
    h.check("Q1 readable: at least %d pixels a metre, at most %.1f m wide" % (core.HOME_PX_PER_M, core.HOME_MAX_W),
            panel.px_per_m >= core.HOME_PX_PER_M - 1e-6 and panel.width_m <= core.HOME_MAX_W + 1e-6,
            (panel.px_per_m, panel.width_m))
    a.press("menu", 4)  # (≡ closed again)


q_home_shown.done = lambda: a.hands().done() and a.ctx().open_panel.name is None and same_picture()
q_home_shown.done_what = "≡ closed, the Home screen showing the page as it is"


def q_grip():
    """One grip moves the screen, as it moves a design; the design's world stays."""
    from fission180 import vr_settings

    screen, panel = home_screen(), home_panel()
    Q["pose"], Q["width"] = panel.pose, panel.width_m
    Q["world_before"], Q["size_before"] = a.ctx().world.state(), vr_settings.screen_size()
    h.note("vr", "the Home screen's picture is grabbed at most every %.3f s (a grab here: %.1f ms at most)"
           % (panel._every, 1000.0 * panel._every / 8.0))
    h.check("Q1 the screen starts at its normal size", screen.place.scale == 1.0, screen.place.scale)
    a.hands().then(3, right={"at": a.R0, "turn": (0.0, 0.0, 0.0, 1.0), "squeeze": 1.0}) \
        .then(8, right={"at": a.R1}).then(3, right={"squeeze": 0.0})


def _still_screen():
    return a.hands().done() and not home_screen().holding() and home_screen().place.grab.settled()


q_grip.done = lambda: _still_screen() and same_picture()
q_grip.done_what = "the right grip held and moved, let go (the screen's picture as the page is)"


def q_gripped():
    from fission180 import vr_math as m

    pose = home_panel().pose
    by = m.sub(pose[0], Q["pose"][0])
    h.check("Q1 the right grip moves the Home screen with the hand", _close(by, m.sub(a.R1, a.R0), 1e-3), by)
    h.check("Q1 ... it turns only with the hand", _close(pose[1], Q["pose"][1], 1e-6), pose[1])
    h.check("Q1 ... and keeps its size", abs(home_panel().width_m - Q["width"]) < 1e-9, home_panel().width_m)
    # both grips: twice as far apart
    a.hands().then(3, left={"at": (-0.15, -0.3, -0.4), "squeeze": 1.0}, right={"at": (0.15, -0.3, -0.4), "squeeze": 1.0}) \
        .then(5, left={"at": (-0.3, -0.3, -0.4)}, right={"at": (0.3, -0.3, -0.4)}) \
        .then(3, left={"squeeze": 0.0}, right={"squeeze": 0.0})


q_gripped.done = lambda: _still_screen() and same_picture()
q_gripped.done_what = "both grips pulled apart, let go"


def q_resized():
    from fission180 import vr_settings

    screen, panel = home_screen(), home_panel()
    h.check("Q1 both grips, twice as far apart: the screen is twice as big",
            abs(panel.width_m - 2.0 * Q["width"]) < 1e-3 and abs(screen.place.scale - 2.0) < 1e-3,
            (panel.width_m, Q["width"], screen.place.scale))
    h.check("Q1 the size is kept for the next time", vr_settings.screen_size() != Q["size_before"]
            and vr_settings.screen_size().startswith("2.0"), (Q["size_before"], vr_settings.screen_size()))
    h.check("Q1 the grips did not move the design's world", a.ctx().world.state() == Q["world_before"],
            (a.ctx().world.state(), Q["world_before"]))


# -- Q2: a live picture -------------------------------------------------------------------------------
def q_search():
    h.check("Q2 the screen's picture is the desktop's Home page", same_picture())
    Q["before"] = home_panel().digest
    Q.pop("typed_seen", None)
    laser_click(spot_on(home_panel(), page().search))


def typing_layer(name="keyboard"):
    """VR's layer `name` ("keyboard": VR's text keyboard, "keypad": the number pad), or None."""
    return next((slot.layer for slot in a.ctx().slots if slot.name == name), None)


def _on_search(name="keyboard"):
    layer = typing_layer(name)
    return layer is not None and layer.visible() and layer.field is page().search


q_search.done = lambda: a.hands().done() and page().search.hasFocus() and _on_search()
q_search.done_what = "the trigger on Home's search box: it has the keyboard, VR's keyboard comes for it"


def q_typed():
    from fission180 import vr_home

    keyboard = typing_layer()
    # (VR's keyboard types words: no "type on the keyboard" note over the screen; the round 4's pad
    # ABC page was merged into it)
    h.check("Q2 the search box has the keyboard: VR's text keyboard comes for it",
            _on_search(), keyboard and keyboard.field)
    h.check("Q2 ... not the number pad (one way to type words)", not _on_search("keypad"))
    h.check("Q2 ... and no typing note over the screen (%r is for boxes neither serves)" % vr_home.NOTE_TEXT,
            home_screen().note is None, home_screen().note)
    QtTest.QTest.keyClicks(page().search, "zzqq")  # (typed on the real keyboard)


def _typed_seen():
    """The typed search on the screen's picture (kept when seen: the search box's caret blinks,
    so the page changes again every half second)."""
    if not Q.get("typed_seen"):
        Q["typed_seen"] = page().search.text() == "zzqq" and same_picture() and home_panel().digest != Q["before"]
    return Q["typed_seen"]


q_typed.done = _typed_seen
q_typed.done_what = "the typed search on the Home screen's picture"


def q_typed_shown():
    h.check("Q2 the page changed on the desktop: the screen's picture followed (live)", Q.get("typed_seen"))
    page().search.clear()
    page().search.clearFocus()


def _keyboard_away():
    layer = typing_layer()
    return layer is None or not layer.visible()  # (VR's keyboard put away: GRACE_S after its field went)


q_typed_shown.done = lambda: home_screen().note is None and same_picture() and page().loading() == 0 \
    and page().item_for(Q["path"], "recent")[1] is not None and _keyboard_away()
q_typed_shown.done_what = "the search cleared, the keyboard away (VR's too), the design's tile in Recent"


def q_menu_reset():
    a.press("menu", 4)


q_menu_reset.done = lambda: a.hands().done() and menu_open()
q_menu_reset.done_what = "≡ open"


def q_reset():
    laser_click(menu().spot(("reset",)))


q_reset.done = lambda: a.hands().done() and home_screen().place.scale == 1.0 and same_picture()
q_reset.done_what = "≡ > Reset to true size: the screen at its normal size"


def q_reset_shown():
    from fission180 import vr_home_core as core
    from fission180 import vr_settings

    screen, panel = home_screen(), home_panel()
    placed = core.home_pose(screen.placed_head)
    h.check("Q2 ≡ > Reset to true size: the screen straight ahead again, at its normal size",
            _close(panel.pose[0], placed[0]) and _close(panel.pose[1], placed[1])
            and abs(panel.width_m - Q["width"]) < 1e-9, (panel.pose, placed, panel.width_m))
    h.check("Q2 ... and the design's world as it was", a.ctx().world.state() == Q["world_before"])
    h.check("Q2 ... which is what comes the next time", vr_settings.screen_size() == "1.000,1.000",
            vr_settings.screen_size())
    a.press("menu", 4)  # (≡ closed)


q_reset_shown.done = lambda: a.hands().done() and a.ctx().open_panel.name is None and same_picture()
q_reset_shown.done_what = "≡ closed"


# -- Q3: a double-click on a tile opens the design -------------------------------------------------
def tile_spot():
    tiles, item = page().item_for(Q["path"], "recent")
    point = tiles.visualItemRect(item).center()
    return spot_on(home_panel(), tiles.viewport(), point)


def q_tile():
    h.check("Q2 the keyboard away: the note goes", home_screen().note is None)
    laser_click(tile_spot(), double=True)


q_tile.done = lambda: a.hands().done() and doc_of(Q["path"]) is not None and not home_active() \
    and home_panel() is None and shows(doc_of(Q["path"]))
q_tile.done_what = "two trigger pulls on the tile: the design open, VR showing it"


def q_opened():
    c = a.ctx()
    doc = doc_of(Q["path"])
    h.check("Q3 a double-click (two trigger pulls) on its tile in Recent opens the design", doc is not None)
    h.check("Q3 the Home screen goes", home_panel() is None and not home_screen().shown())
    h.check("Q3 VR shows the design", shows(doc))
    h.check("Q3 ... at true size, centred on its middle", c.world.scale == 1.0
            and _close(c.world.centre_mm, (200.0, 100.0, 50.0), 1.0), (c.world.scale, c.world.centre_mm))
    Q["doc"] = doc.Name if doc is not None else None
    # both grips pulled apart and moved (twice the size, the world elsewhere), let go
    a.hands().then(3, left={"at": (-0.15, -0.3, -0.4), "squeeze": 1.0}, right={"at": (0.15, -0.3, -0.4), "squeeze": 1.0}) \
        .then(3, left={"at": (-0.3, -0.25, -0.45)}, right={"at": (0.3, -0.25, -0.45)}) \
        .then(3, left={"squeeze": 0.0}, right={"squeeze": 0.0})


q_opened.done = lambda: a.hands().done() and a.ctx().room.grab.settled()
q_opened.done_what = "the world zoomed and moved with the grips, let go, settled"


def q_zoomed():
    c = a.ctx()
    Q["world"] = c.world.state()
    h.check("Q4 (the world zoomed: twice the size)", abs(c.world.scale - 2.0) < 1e-6, c.world.scale)
    a.press("menu", 4)


def place_forgotten():
    """The screen has been gone for vr_home_core.KEEP_S, by VR's clock: it comes back placed afresh (sooner it keeps
    its place: a quick computer was back at Home before that)."""
    return not home_screen().shown() and home_screen().place.pose is None


q_zoomed.done = lambda: a.hands().done() and menu_open() and place_forgotten()
q_zoomed.done_what = "≡ open, the Home screen's place forgotten"


# -- Q4: ≡ > Home, a tile's right-click menu --------------------------------------------------------
def q_menu_home():
    Q["placed_before"] = home_screen().placements
    laser_click(menu().spot(("quick", "Home")))


q_menu_home.done = lambda: a.hands().done() and home_active() and home_panel() is not None and same_picture()
q_menu_home.done_what = "≡ > Home: the Home screen"


def q_home_again():
    h.check("Q4 ≡ > Home: the Home page in VR again", home_active() and home_panel() is not None)
    h.check("Q4 ... the design still open behind it", Q["doc"] in App.listDocuments(), list(App.listDocuments()))
    h.check("Q4 ... and the world empty (Home is in front, as on the desktop)", world_empty())
    h.check("Q4 ... placed afresh where you look", home_screen().placements == Q["placed_before"] + 1,
            (home_screen().placements, Q["placed_before"]))
    labels = [(b.action[1], b.label) for b in menu().model.buttons if b.action[0] == "doc"]
    mine = [i for i, label in labels if label.startswith(NAME)]
    h.check("Q4 the ≡ menu lists the design's tab", bool(mine), labels)
    if mine:
        laser_click(menu().spot(("doc", mine[0])))


q_home_again.done = lambda: a.hands().done() and not home_active() and shows(App.getDocument(Q["doc"]))
q_home_again.done_what = "the design's tab in the ≡ menu: VR on the design again"


def q_world_kept():
    """The review of round 4: visiting Home reset the design's world (VR showed it again at true
    size in front of you: the zoom and where the grips had put it were lost)."""
    state = a.ctx().world.state()
    h.check("Q4 back on the same design after Home: its world as it was (zoomed and moved), not put "
            "in front afresh", state == Q["world"], (state, Q["world"]))
    laser_click(menu().spot(("quick", "Home")))


q_world_kept.done = lambda: a.hands().done() and home_active() and home_panel() is not None and same_picture()
q_world_kept.done_what = "≡ > Home again: the Home screen"


def q_home_closed():
    a.press("menu", 4)  # (≡ closed)


q_home_closed.done = lambda: a.hands().done() and a.ctx().open_panel.name is None and page().loading() == 0
q_home_closed.done_what = "≡ closed"


def _home_menu():
    from PySide import QtWidgets

    menu_now = QtWidgets.QApplication.activePopupWidget()
    return menu_now if menu_now is not None and menu_now.objectName() == "Fission180HomeMenu" else None


def q_tile_menu():
    laser_click(tile_spot(), button="primary")


q_tile_menu.done = lambda: a.hands().done() and _home_menu() is not None \
    and popups().panel_for(_home_menu()) is not None
q_tile_menu.done_what = "A on the tile: its menu, as a panel"


def q_tile_menu_shown():
    from fission180 import vr_math as m

    menu_now = _home_menu()
    panel, screen = popups().panel_for(menu_now), home_panel()
    words = [action.text() for action in menu_now.actions() if action.text()]
    h.check("Q4 A on a tile opens its right-click menu (Open, Pin...)", "Open" in words and "Pin" in words, words)
    local = m.pose_apply(m.pose_inverse(screen.pose), panel.pose[0])
    h.check("Q4 ... shown on the Home screen, where it opened (just in front of it)",
            panel.parent == screen.parent and 0.0 < local[2] < 0.05 and abs(local[0]) < screen.width_m / 2.0
            and abs(local[1]) < screen.height_m / 2.0, local)
    menu_now.close()


q_tile_menu_shown.done = lambda: _home_menu() is None
q_tile_menu_shown.done_what = "the tile's menu closed"


# -- Q5: New design, Create Sketch on it ------------------------------------------------------------
def q_new():
    Q["docs"] = set(App.listDocuments())
    laser_click(spot_on(home_panel(), page().new_button))


def _new_doc():
    fresh = set(App.listDocuments()) - Q["docs"]
    return App.getDocument(sorted(fresh)[0]) if fresh else None


q_new.done = lambda: a.hands().done() and _new_doc() is not None and not home_active() and home_panel() is None \
    and shows(_new_doc())
q_new.done_what = "the trigger on New design: a new design, VR showing it"


def q_new_shown():
    doc = _new_doc()
    h.check("Q5 the trigger on Home's New design makes a new design", doc is not None)
    h.check("Q5 ... the Home screen goes, VR shows the new design", home_panel() is None and shows(doc))
    Q["new"] = doc.Name
    a.press("secondary")  # Y


q_new_shown.done = lambda: a.hands().done() and a.ctx().open_panel == "y" and "Create Sketch" in (
    a._palette().get("tools") or [])
q_new_shown.done_what = "the Y palette with Create Sketch"


def picker():
    from fission180 import sketch_ui

    return sketch_ui.PlanePicker.LIVE[-1] if sketch_ui.PlanePicker.LIVE else None


def q_create_sketch():
    tools = a._palette().get("tools") or []
    laser_click(_layer("menus").palette.spot(("tool", tools.index("Create Sketch"))))


q_create_sketch.done = lambda: a.hands().done() and picker() is not None
q_create_sketch.done_what = "Y > Create Sketch: the plane squares"


def _edited_sketch():
    gdoc = Gui.ActiveDocument
    edited = gdoc.getInEdit() if gdoc is not None else None
    sketch = edited.Object if edited is not None else None
    return sketch if sketch is not None and sketch.TypeId == "Sketcher::SketchObject" else None


def _sketch_on(plane):
    sketch = _edited_sketch()
    if sketch is None or not sketch.AttachmentSupport:
        return None
    return sketch if sketch.AttachmentSupport[0][0].Name.startswith(plane) else None


def q_plane():
    from Fission180Tests.gui import vr_scene_steps

    h.check("Q5 Y > Create Sketch on the new design: the origin's plane squares", picker() is not None)
    point = picker().spot("XY_Plane", 0.0, 0.0)
    straight()
    # looking down on the XY square (the others edge-on), the laser through its middle
    vr_scene_steps.place((point.x, point.y, point.z), dist=0.35, tilt=80.0, turn=20.0, laser=True)
    a.hands().then(4, right={}).then(3, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


q_plane.done = lambda: a.hands().done() and _sketch_on("XY_Plane") is not None
q_plane.done_what = "the laser + trigger on the XY square: a sketch on XY"
q_plane.while_busy = True  # (the laser on an open sketch: lessons.md)


def q_sketched():
    sketch = _sketch_on("XY_Plane")
    h.check("Q5 the laser + trigger on the XY square opens a sketch on the XY plane", sketch is not None)
    h.check("Q5 ... in the new design", sketch is not None and sketch.Document.Name == Q["new"],
            sketch and sketch.Document.Name)
    a.hands().state[1]["active"] = False  # (the laser off the sketch)
    Gui.ActiveDocument.resetEdit()


q_sketched.done = lambda: Gui.ActiveDocument is not None and Gui.ActiveDocument.getInEdit() is None
q_sketched.done_what = "the sketch closed"
q_sketched.while_busy = True


# -- Q6: an existing sketch from the X panel's browser ---------------------------------------------
def q_back():
    from PySide import QtWidgets

    Gui.getDocument(Q["new"]).Modified = False
    App.closeDocument(Q["new"])
    doc = App.getDocument(Q["doc"])
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in area.subWindowList():
        if doc.Label in sub.windowTitle():
            area.setActiveSubWindow(sub)
            break
    a.ctx().reset_world()


q_back.done = lambda: Q["new"] not in App.listDocuments() and shows(App.getDocument(Q["doc"]))
q_back.done_what = "the new design closed, VR on the saved design again"


def q_x():
    a.press("primary")  # X


def x_panel():
    panels = _layer("panels")
    return panels.windows.x if panels is not None else None


q_x.done = lambda: a.hands().done() and x_panel().browser is not None and x_panel().browser.digest is not None
q_x.done_what = "X: the browser and timeline"


def _sketch_row():
    from fission180 import browser_ui

    tree = browser_ui.widget()
    item = tree.row("Sketch") if tree is not None else None
    return tree, item


def q_row():
    tree, item = _sketch_row()
    h.check("Q6 the design's sketch is in the browser", item is not None, tree and tree.labels())
    parent = item.parent() if item is not None else None
    while parent is not None:  # (its folder opened: the X panel's own arrows are vr_panels' test)
        parent.setExpanded(True)
        parent = parent.parent()


def _row_point():
    tree, item = _sketch_row()
    if item is None or tree.visualItemRect(item).isEmpty():
        return None
    return tree.viewport().mapTo(tree, tree.label_point(item))


q_row.done = lambda: _row_point() is not None and x_panel().browser._rect.contains(_row_point())
q_row.done_what = "the sketch's row shown in the X panel"


def q_row_edit():
    panel = x_panel().browser
    x, y = panel.panel_pixel(_row_point())
    laser_click((panel, x, y), double=True)


q_row_edit.done = lambda: a.hands().done() and _edited_sketch() is not None and _edited_sketch().Name == "Sketch"
q_row_edit.done_what = "two trigger pulls on the sketch's row: the sketch edited"
q_row_edit.while_busy = True


def q_row_edited():
    sketch = _edited_sketch()
    h.check("Q6 two trigger pulls on a sketch's row in the X panel's browser edit that sketch",
            sketch is not None and sketch.Name == "Sketch" and sketch.Document.Name == Q["doc"], sketch)
    Gui.ActiveDocument.resetEdit()
    a.press("primary")  # X closes the panel


q_row_edited.done = lambda: a.hands().done() and Gui.ActiveDocument.getInEdit() is None \
    and a.ctx().open_panel.name is None
q_row_edited.done_what = "the sketch closed, the X panel closed"
q_row_edited.while_busy = True


def q_done():
    a.hands().state[1] = {}  # (no right hand: as the later steps expect)
    a.ctx().reset_world()


STEPS = [q_save, q_menu, q_close, q_home_shown, q_grip, q_gripped, q_resized, q_search, q_typed, q_typed_shown,
         q_menu_reset, q_reset, q_reset_shown, q_tile, q_opened, q_zoomed,
         q_menu_home, q_home_again, q_world_kept, q_home_closed, q_tile_menu, q_tile_menu_shown, q_new, q_new_shown, q_create_sketch, q_plane, q_sketched,
         q_back, q_x, q_row, q_row_edit, q_row_edited, q_done]


# -- Q7: VR started on Home (run before M's start) ---------------------------------------------------
def q_start_home():
    from fission180 import home_ui

    Q["design_doc"] = App.ActiveDocument.Name
    home_ui.show()


q_start_home.done = lambda: home_active() and not a.vv().running()
q_start_home.done_what = "the Home tab in front, VR off"


def q_started_home():
    c = a.ctx()
    h.check("Q7 VR starts while the Home tab is in front", a.vv().running() and c is not None)
    h.check("Q7 ... showing the Home screen", home_panel() is not None and home_panel().widget is page())
    h.check("Q7 ... the world empty (the design is behind Home)", world_empty())
    from PySide import QtWidgets

    doc = App.getDocument(Q["design_doc"])
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in area.subWindowList():
        if doc.Label in sub.windowTitle():
            area.setActiveSubWindow(sub)
            break


q_started_home.done = lambda: shows(App.getDocument(Q["design_doc"])) and home_panel() is None
q_started_home.done_what = "the design's tab in front: VR shows it, the Home screen gone"


def q_started_checked():
    h.check("Q7 the design's tab in front: the Home screen goes, VR shows the design",
            home_panel() is None and shows(App.getDocument(Q["design_doc"])))
