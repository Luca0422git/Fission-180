# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Home page in VR (Luca, 2026-12-14, in the Quest 3: "There's no home screen. So having a
home tab is kind of useless. That also means I can't create a new sketch or select a current
one").

While the Home tab is the tab in front (the ≡ menu's Home or its document tabs, closing the last
design, or VR started on Home), the desktop's Home page (home_ui) is a SCREEN straight ahead of
you, put there once when it appears (vr_home_core: where, how big) and left there: it never
follows the head, and the grips move the design's world, never the screen. The design's world
is empty meanwhile (vr_view: nothing but Home is in front, as on the desktop).

It is a vr_panels.MirrorPanel in the room (ctx.room.overlay): the widgets stay where they are on
the desktop; VR shows a live picture of them and the laser clicks through it. The trigger clicks
New design, Open..., Preferences; two trigger pulls on a tile are a double-click and open the
design (vr_panels: timed by the VR frame's clock, forgiving the laser's jerk of a trigger pull,
the second press landing on the first's spot); A is the right click (the tile's menu, shown on
the screen where it opened: vr_windows' pop-ups); the right stick scrolls it. When a design comes
to the front (opened, made, its tab chosen) the screen goes and VR shows the design.

Its picture is grabbed only when the page repainted, at most vr_home_core.GRAB_EVERY apart (less
often when a grab is slow) and one panel per VR frame (the panels layer takes turns). Home's
search box (any text box of it) is typed into on VR's text keyboard (vr_keyboard), a value box on
the number pad; one neither serves gets the note "Type it on the keyboard" over the screen.

Run by the panels layer (vr_windows.Windows) every frame; nothing here lets an exception out.
"""

from . import vr_panels as vp
from . import vr_home_core as core
from .compat import QtWidgets

NOTE_TEXT = "Type it on the keyboard"
HOME = "home"


def home_page():
    """The desktop's Home page while the Home tab is the one in front, else None (always None on
    the Quest: vr_home_core.HOME_SCREEN, its shell's start card is the Quest's Home)."""
    if not core.HOME_SCREEN:
        return None
    try:
        from . import home_ui

        if not home_ui.is_active():
            return None
        page = home_ui.view()
        return page if vp.alive(page) and page.isVisible() else None
    except Exception:
        return None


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
    """One screen: find() gives the desktop widget it shows (None: not wanted now); place(head
    pose) where it goes when it appears (vr_home_core.Placement: once); px_per_m / max_w / max_h
    its size rule (vr_home_core.fit)."""

    def __init__(self, name, find, place, px_per_m, max_w, max_h):
        self.name = name
        self._find = find
        self.placement = core.Placement(place)
        self.px_per_m = float(px_per_m)
        self.max_w = float(max_w)
        self.max_h = float(max_h)
        self.panel = None
        self.note = None
        self.placed_head = None  # the head pose it was placed for (tests)
        self.placements = 0  # how often it was placed (tests)

    def widget(self):
        return self.panel.widget if self.panel is not None and self.panel.usable() else None

    def shown(self):
        return self.panel is not None and not self.panel.destroyed and self.panel.visible

    def update(self, ctx):
        widget = self._find()
        head = vp.head_pose(ctx)
        pose = self.placement.update(widget is not None, head)
        if widget is None or pose is None:  # (not wanted, or no head seen yet: placed once it is)
            self.close()
            return
        if self.panel is not None and (self.panel.destroyed or not self.panel.usable()
                                       or self.panel.widget is not widget):
            self._drop()
        if self.panel is None:
            width, _height, _density = core.fit(widget.width(), widget.height(), self.px_per_m, self.max_w,
                                                self.max_h)
            self.panel = vp.MirrorPanel("VR %s screen" % self.name, widget, width, ctx.room.overlay,
                                        px_per_m=self.px_per_m, max_height=self.max_h, max_width=self.max_w,
                                        grab_every=core.GRAB_EVERY)
        if self.placement.fresh:
            self.placed_head = head
            self.placements += 1
        self.panel.set_pose(pose)
        self.panel.visible = True
        self._follow_note(ctx)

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

    def _drop(self):
        for panel in (self.panel, self.note):
            if panel is not None:
                panel.destroy()
        self.panel = self.note = None

    def close(self):
        self._drop()
        self.placement.forget()


class Screens:
    """The screens of the panels layer (the Home page; see the module text), each frame."""

    def __init__(self):
        self.home = Screen(HOME, home_page, core.home_pose, core.HOME_PX_PER_M, core.HOME_MAX_W, core.HOME_MAX_H)
        self.all = [self.home]

    def update(self, ctx, now=None):
        for screen in self.all:
            try:
                screen.update(ctx)
            except Exception as exc:
                vp._warn_once("the %s screen" % screen.name, exc)

    def panels(self):
        return [s.panel for s in self.all if s.panel is not None and not s.panel.destroyed]

    def widgets(self):
        """The desktop windows the screens show (never a pop-up panel of their own too)."""
        return [w for w in (s.widget() for s in self.all) if w is not None]

    def state(self):
        """What the screens show (tests)."""
        out = {}
        for screen in self.all:
            out[screen.name] = screen.shown()
            out[screen.name + "_note"] = screen.note is not None and not screen.note.destroyed
        return out

    def close(self):
        for screen in self.all:
            try:
                screen.close()
            except Exception as exc:
                vp._warn_once("closing the %s screen" % screen.name, exc)
