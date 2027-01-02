# SPDX-License-Identifier: LGPL-2.1-or-later
"""The big flat screens in VR: the Home page, and every other flat page that is a tab of the window (a
drawing's sheet, a schematic, a 2D board, the library editor, a spreadsheet).

Luca, 2026-12-14, in the Quest 3: "There's no home screen. So having a home tab is kind of useless. That
also means I can't create a new sketch or select a current one"; 2026-12-31, on the Quest's own app: "id
LIKE a home page"; "add drawings and electronics"; and "for any of the big flat screen scenarios, have the
screen start off in front of you, but allow the user to move and resize the screen just as they would with
the objects and workspace".

While such a page is the tab in front (the \u2261 menu's Home or its document tabs, New Drawing, closing the last
design, or VR started on Home), it is a SCREEN in the room, one for all of them: straight ahead when it
appears, then where the GRIPS put it: one grip moves and turns it, both make it bigger or smaller, as
they hold the design (vr_home_core.ScreenPlace; vr_room gives the grips to ctx.screen while there is one).
It never follows the head. The design's world is empty meanwhile (vr_view: nothing but the page is in
front, as on the desktop) and comes back as it was.

It is a vr_panels.MirrorPanel in the room (ctx.room.overlay): the widgets stay where they are on
the desktop; VR shows a live picture of them and the laser is the mouse on it. The trigger clicks and
drags; two trigger pulls are a double-click (vr_panels: timed by the VR frame's clock, forgiving the
laser's jerk of a trigger pull); A is the right click (the menu is shown on the screen where it opened:
vr_windows' pop-ups, which grow and move with the screen); the right stick is the mouse wheel (Home
scrolls, a drawing, a schematic and a board zoom about the laser's spot); the left stick moves the page
inside the screen while no left-hand panel uses it (pan_page). When a design comes to the front the
screen goes and VR shows the design.

What a laser in a hand needs is set while the page is in VR and put back after (_suit): pins, traces and a
sheet's edges are taken from as near as 0.6 degrees, whatever the screen's size, and a press whose laser only jerked
is a click, not a drag.

Its picture is grabbed only when the page repainted, at most vr_home_core.GRAB_EVERY apart (less
often when a grab is slow) and one panel per VR frame (the panels layer takes turns); it is as fine as
the eye can use at the screen's size and distance (vr_home_core.picture_ratio), only its pieces that changed are
sent, and while a stick moves the page it is as coarse as the page itself, so that it keeps up. A text box of the page
is typed into on VR's text keyboard (vr_keyboard), a value box on the number pad; one neither serves gets
the note "Type it on the keyboard" over the screen.

Run by the panels layer (vr_windows.Windows) every frame; nothing here lets an exception out.
"""

import sys

from . import log
from . import vr_panels as vp
from . import vr_home_core as core
from .compat import QtWidgets
from .i18n import tr

NOTE_TEXT = tr("Type it on the keyboard")
HOME = "home"
PAGE = "page"
VIEW_3D = "Gui::View3DInventor"  # the tabs that are a design's 3D view: VR shows the design itself


def _front_tab():
    """The window of the tab in front (Qt's own; also while no window of Fission is the active one: on the Quest
    none ever is), or None."""
    from . import home_ui

    area = home_ui._area()
    if area is None:
        return None
    return area.activeSubWindow() or area.currentSubWindow()


def page_in_front():
    """(kind, widget) of the flat page that is the tab in front: (HOME, the Home page), (PAGE, a drawing's
    sheet, a schematic...), or None (a design's 3D view, or nothing)."""
    try:
        from . import home_ui

        sub = _front_tab()
        if sub is None or not vp.alive(sub):
            return None
        if sub is home_ui.subwindow():
            page = home_ui.view()
            return (HOME, page) if vp.alive(page) and page.isVisible() else None
        page = sub.widget()
        if page is None or not page.isVisible() or page.inherits(VIEW_3D):
            return None
        return PAGE, page
    except Exception:
        return None


def home_page():
    """The desktop's Home page while the Home tab is the one in front, else None."""
    found = page_in_front()
    return found[1] if found is not None and found[0] == HOME else None


def key_target():
    """Where a key goes on the flat page in front (B's Esc: vr_buttons): what has the keyboard on it, else its
    drawing area, or None (no flat page is in front)."""
    found = page_in_front()
    if found is None:
        return None
    inside, focus = _focus_in(found[1])
    return focus if inside else _drawing_area(found[1]) or found[1]


def _circuits(page):
    """The schematic, board or library canvases seen on this page."""
    module = sys.modules.get("fission180.electronics_canvas")
    if module is None:
        return []
    return [c for c in module.canvases() if c.isVisible() and (c is page or page.isAncestorOf(c))]


def _drawing_area(page):
    """What the page is drawn on: its (largest) circuit canvas, else its largest scrolling area, or None."""
    found = _circuits(page) or [w for w in [page] + page.findChildren(QtWidgets.QAbstractScrollArea)
                                if isinstance(w, QtWidgets.QAbstractScrollArea) and w.isVisible()]
    return max(found, key=lambda w: w.width() * w.height(), default=None)


def pan_page(page, right, down):
    """What is on the page moves: what is `right` pixels to the right and `down` below comes into view."""
    area = _drawing_area(page)
    if area is None:
        return
    if isinstance(area, QtWidgets.QAbstractScrollArea):
        for bar, by in ((area.horizontalScrollBar(), right), (area.verticalScrollBar(), down)):
            if by:
                bar.setValue(bar.value() + int(by))
    else:
        area.pan(-right, -down)


def _sheet_under(panel):
    """(the drawing's sheet under the laser, the laser's spot in it), or (None, None)."""
    local = panel._last_local
    view = panel._target_at(local).parentWidget()
    if not isinstance(view, QtWidgets.QGraphicsView):
        return None, None
    return view, view.viewport().mapFrom(panel.widget, local.toPoint())


def _bring_under(view, spot, scene):
    """The sheet moves so that this place of it is at `spot` again."""
    if scene is None or not vp.alive(view):
        return
    now = view.mapFromScene(scene)
    for bar, by in ((view.horizontalScrollBar(), now.x() - spot.x()), (view.verticalScrollBar(), now.y() - spot.y())):
        if by:
            bar.setValue(bar.value() + by)


def text_kind(widget):
    """What kind of box a widget with the keyboard is: "number" (the number pad comes for it:
    vr_keypad.value_field), "keyboard" (VR's text keyboard comes for it: vr_keyboard.text_field),
    "text" (a line or a text box one types words into that neither serves), or None."""
    if widget is None or not vp.alive(widget):
        return None
    try:
        from . import vr_keyboard, vr_keypad

        if vr_keypad.value_field(widget) is not None:
            return "number"
        if vr_keyboard.text_field(widget) is not None:
            return "keyboard"
    except Exception:
        pass
    if isinstance(widget, QtWidgets.QLineEdit):
        return None if widget.isReadOnly() else "text"
    if isinstance(widget, (QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)):
        return None if widget.isReadOnly() else "text"
    return None


def _focus_in(widget):
    """(the keyboard is in widget or one of its children, that focus widget)."""
    focus = QtWidgets.QApplication.focusWidget()
    if focus is None or widget is None:
        return False, None
    try:
        return (focus is widget or widget.isAncestorOf(focus)), focus
    except RuntimeError:
        return False, None


class Screen:
    """The big screen: which page it shows (page_in_front), where it is (vr_home_core.ScreenPlace) and the
    panel with its picture. One for every flat page."""

    def __init__(self):
        from . import vr_settings

        self.kind = None  # HOME, PAGE or None (nothing)
        self.place = core.ScreenPlace(vr_settings.screen_size())
        self.panel = None
        self.note = None
        self.placed_head = None  # the head pose it was placed for (tests)
        self.placements = 0  # how often it was put in front (tests)
        self._suited = None  # what _suit set last
        self._rest = (0.0, 0.0)  # what the left stick's pan left over: whole pixels only
        self._now = 0.0
        self._moves_until = 0.0  # a stick moves the page (vr_home_core.MOVING_S)

    def widget(self):
        return self.panel.widget if self.panel is not None and self.panel.usable() else None

    def shown(self):
        return self.panel is not None and not self.panel.destroyed and self.panel.visible

    # -- the grips (vr_room.Room.update, before the layers) ------------------------------------------
    def hold(self, hands, dt, head, weight):
        """True when it just clicked into its normal size."""
        return self.place.hold(hands, dt, head, weight)

    def holding(self):
        return self.place.holding()

    def reset(self, head):
        """The \u2261 menu's Reset to true size while a screen is showing: its normal size, straight ahead."""
        self.place.reset(head)
        self.placed_head = head
        self.placements += 1
        log("VR: the screen is in front of you again, at its normal size")

    # -- each frame ----------------------------------------------------------------------------------
    def update(self, ctx, now):
        self._now = now
        found = page_in_front()
        head = vp.head_pose(ctx)
        pose = self.place.update(found is not None, head, now)
        if self.place.fresh:
            self.placed_head = head
            self.placements += 1
        self._keep_size()
        if found is None or pose is None:  # (not wanted, or no head seen yet: placed once it is)
            self._drop(ctx)
            return
        kind, widget = found
        if self.panel is not None and (self.panel.destroyed or not self.panel.usable()
                                       or self.panel.widget is not widget):
            self._drop(ctx)
        if self.panel is None:
            width, _height, _density = core.fit(widget.width(), widget.height(), core.HOME_PX_PER_M,
                                                core.HOME_MAX_W, core.HOME_MAX_H)
            self.panel = vp.MirrorPanel("VR %s screen" % kind, widget, width, ctx.room.overlay,  # no-tr
                                        px_per_m=core.HOME_PX_PER_M, max_height=core.HOME_MAX_H,
                                        max_width=core.HOME_MAX_W, grab_every=core.GRAB_EVERY,
                                        tile_px=core.PIECE_PX)
            self.panel.on_wheel = self._wheel
        self.kind = kind
        self.panel.set_scale(self.place.scale)
        self.panel.set_pose(pose)
        self.panel.visible = True
        ctx.screen = self
        if head is not None and (not self.place.holding() or self._suited is None):
            self._suit(head)
        if self._suited is not None:
            self.panel.set_fine(core.RATIOS[0] if now < self._moves_until else self._suited[0])
        self._follow_note(ctx)

    def _keep_size(self):
        chosen = self.place.chosen()
        if chosen is not None:
            from . import vr_settings

            vr_settings.set_screen_size(chosen)

    def _suit(self, head):
        """The page's picture and its reach, for the size the screen has and how far away it is."""
        panel = self.panel
        away = core.eye_distance(panel.pose, panel.width_m, panel.height_m, head[0])
        panel.eye_m = away
        page_px = panel.region_size()
        before = self._suited or (1.0, None)
        fine = core.picture_ratio(panel.px_per_m, away, page_px, before[0])
        reach = round(core.laser_reach_px(panel.px_per_m, away) * 2.0) / 2.0
        circuits = _circuits(panel.widget) if self.kind == PAGE else []
        suited = (fine, reach, [id(c) for c in circuits])
        if suited == self._suited:
            return
        if self._suited is None or fine != before[0]:
            self._say_costs()
            width, height = page_px
            log("VR: the screen is %.2f x %.2f m, %.2f m away; its page is %d x %d pixels, its picture %d x %d"
                % (panel.width_m, panel.height_m, away, width, height, round(width * fine), round(height * fine)))
        self._suited = suited
        panel.steady = reach
        for canvas in circuits:
            canvas.reach, canvas.slip, canvas.sharp = reach, reach, fine
            canvas.update()
        drawing = sys.modules.get("fission180.drawing_ui")
        if drawing is not None:
            drawing.PICK_PIXELS = max(reach, drawing.MOUSE_PICK_PIXELS)

    def _say_costs(self):
        """What the page's pictures took so far, into the log: only a real headset can say it."""
        count, total, most = self.panel.costs
        if count:
            log("VR: %d pictures of the screen took %.0f ms each, %.0f ms at most"
                % (count, total * 1000.0 / count, most * 1000.0))
        self.panel.costs = (0, 0.0, 0.0)

    @staticmethod
    def _unsuit():
        """The mouse's own reach again, on every page."""
        module = sys.modules.get("fission180.electronics_canvas")
        if module is not None:
            for canvas in module.canvases():
                if canvas.sharp != 1.0 or canvas.reach != module.REACH or canvas.slip != module.SLIP:
                    canvas.reach, canvas.slip, canvas.sharp = module.REACH, module.SLIP, 1.0
                    canvas.update()
        drawing = sys.modules.get("fission180.drawing_ui")
        if drawing is not None:
            drawing.PICK_PIXELS = drawing.MOUSE_PICK_PIXELS

    def _wheel(self, steps):
        """The right stick on the page. A drawing's sheet zooms by itself about the desktop's mouse, else its
        middle (TechDraw): its place under the laser is put back there."""
        panel = self.panel
        self._moves_until = self._now + core.MOVING_S
        view, spot = _sheet_under(panel) if panel.usable() else (None, None)
        if view is None:
            panel._wheel(steps)
            return
        seen = {}
        vp.call_later(lambda: seen.update(at=view.mapToScene(spot)))
        panel._wheel(steps)
        vp.call_later(lambda: _bring_under(view, spot, seen.get("at")))

    def pan(self, stick, dt):
        """The left stick, while no left-hand panel uses it: the page moves inside the screen."""
        by = core.pan_px(stick, dt)
        if by is None or self.widget() is None or self.panel.held():
            self._rest = (0.0, 0.0)
            return
        right, down = by[0] + self._rest[0], by[1] + self._rest[1]
        self._rest = (right - int(right), down - int(down))
        self._moves_until = self._now + core.MOVING_S
        pan_page(self.panel.widget, int(right), int(down))

    def _follow_note(self, ctx):
        from . import vr_windows

        inside, focus = _focus_in(self.panel.widget)
        if core.typing_note(inside, text_kind(focus)):
            if self.note is None:
                self.note = vr_windows._note(ctx.room.overlay, NOTE_TEXT)
            vr_windows._place_note(self.note, self.panel)
        elif self.note is not None:
            self.note.destroy()
            self.note = None

    def _drop(self, ctx=None):
        if self.panel is not None:
            self._say_costs()
        for panel in (self.panel, self.note):
            if panel is not None:
                panel.destroy()
        self.panel = self.note = self.kind = None
        if self._suited is not None:
            self._suited = None
            self._unsuit()
        if ctx is not None and getattr(ctx, "screen", None) is self:
            ctx.screen = None

    def close(self, ctx=None):
        self._keep_size()
        self._drop(ctx)
        self.place.forget()


class Screens:
    """The panels layer's big screen (see the module text), each frame."""

    def __init__(self):
        self.screen = Screen()

    def update(self, ctx, now):
        try:
            self.screen.update(ctx, now)
        except Exception as exc:
            vp._warn_once("the %s screen" % (self.screen.kind or "big"), exc)  # no-tr

    def sticks(self, ctx, frame):
        """The left stick on the page in front (vr_panels.Layer, after the panels)."""
        left = frame.hands[0] if frame is not None else None
        if left is None or left.source != "controller" or not self.screen.shown():
            return
        name = getattr(getattr(ctx, "open_panel", None), "name", None)
        if name in ("y", "menu"):  # (the palette's highlight, the VR page's sliders)
            return
        self.screen.pan(left.stick, frame.dt)

    def panels(self):
        panel = self.screen.panel
        return [panel] if panel is not None and not panel.destroyed else []

    def widgets(self):
        """The desktop windows the screens show (never a pop-up panel of their own too)."""
        return [w for w in (self.screen.widget(),) if w is not None]

    def state(self):
        """What the screen shows (tests): {"home": shown, "page": shown, "note": shown}."""
        note = self.screen.note
        return {kind: self.screen.shown() and self.screen.kind == kind for kind in (HOME, PAGE)} | {
            "note": note is not None and not note.destroyed}

    def close(self):
        try:
            self.screen.close()
        except Exception as exc:
            vp._warn_once("closing the big screen", exc)  # no-tr
