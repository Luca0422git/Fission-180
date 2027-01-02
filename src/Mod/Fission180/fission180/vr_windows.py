# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the panels layer shows of Fission's own windows in VR (plan Task 4; spec 6.2, 8b).

- The X panel: Fission's browser (the tree at the top left of the main window) and timeline
  (the history bar at its bottom; in the ANIMATION workspace the ANIMATION TIMELINE, which is there
  in its place: Play, the playhead, the bars, the storyboards) as the L of Luca's sketch 1 (docs/fission180/vr-ui-drafts/
  1-x-browser-timeline.png): the timeline along the top, the browser hanging under its left
  end, on the right of the LEFT controller, while ctx.open_panel is "x". It lies in the Y
  palette's plane and never turns to face the head. The widgets stay where they are on the
  desktop: VR shows a live picture of them and clicks through it.
- Pop-ups and dialogs: while VR runs, every visible window other than the main window (a
  question such as "Save changes?", a file dialog, a menu, Fission's right-click marking menu, a
  drop-down list) and the open command's dialog (FreeCAD's task panel, where Fission's dialogs
  are) is a panel. Round 2 (Luca: "I want all the dialog boxes and options to be anchored to
  the left controller ... I don't want it to follow my gaze"): they sit on the left side of the
  left controller, static to it, side by side (the newest nearest the controller), tilted for
  reading as the palette is; a tall one is shown at most DIALOG_MAX_H tall. A menu or list
  that opened over another panel (the browser's right-click menu, a drop-down of a dialog, the
  AI panel's drop-downs and menus) sits on that panel where it is on the desktop; of the panels
  it is over (or right next to), the one whose window holds the widget it opened from, else the
  newest. Other VR layers' panels count too (a layer's anchor_panels(): the AI panel, vr_ai).
  Names are typed on VR's text keyboard (vr_keyboard: it comes for the name field): Save As and
  questions asking for a text get the note "Type the name on the keyboard".
- The Home page and every other flat page (vr_home: a drawing, a schematic, a board): while its tab is
  in front, a big screen in the room that the grips move and make bigger or smaller. A menu that opens
  over it (a tile's right-click menu) sits on it where it opened, and goes and grows with it.
"""

import sys

import FreeCADGui as Gui

from . import layout_items, main_window
from . import vr_home
from . import vr_math as m
from . import vr_panels as vp
from . import vr_panels_core as core
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

DIALOG_PX_PER_M = 1800.0  # a 450 px dialog is 25 cm wide
SCAN_EVERY = 0.1  # seconds between looks for new windows
ANCHOR_REACH = 24  # pixels: a pop-up this close to a mirrored window belongs to it
SKIP_PROPERTY = "fission180_vr_skip"  # a window with this property set is never shown in VR
# QUEST HOOK (fission180/quest_mode.py sets it; False on a PC): on the Quest every window is
# WA_DontShowOnScreen (VR is the only screen), so that attribute no longer means "not shown".
OFF_SCREEN_SHOWN = False
# QUEST HOOK (quest_mode sets it; False on a PC, where the desktop shows them): the browser and
# the timeline are seen only in the X panel, so while it is closed they rest (no read of the
# design for rows nobody sees: efficiency/qt-ui.md E8-03) and read it once when it opens.
REST_WHILE_X_CLOSED = False
NOTE_TEXT = tr("Type the name on the keyboard")
NOTE_SIZE = (0.26, 0.032)


def open_panel_name(ctx):
    """"x", "y", "menu" or None: the left-hand panel open now (ctx.open_panel holds the name, or
    an object that knows it)."""
    value = getattr(ctx, "open_panel", None)
    if value is None or isinstance(value, str):
        return value
    for attr in ("name", "current", "value"):
        inner = getattr(value, attr, None)
        if inner is None or isinstance(inner, str):
            if hasattr(value, attr):
                return inner
    return None


def _look(role, alpha, fallback):
    """A colour of the look Fission uses (Dark, Light, Neon Lights: vr_look)."""
    try:
        from . import vr_look

        return vr_look.colour(role, alpha)
    except Exception:
        return QtGui.QColor(fallback[0], fallback[1], fallback[2], alpha)


def _note(panel_parent, text=NOTE_TEXT):
    """A small panel that says the window needs typing (`text`: by default, on the keyboard: VR's
    text keyboard, vr_keyboard)."""
    note = vp.Panel("note", NOTE_SIZE[0], NOTE_SIZE[1], panel_parent, px_per_m=2000)

    def draw(painter, w, h):
        painter.setBrush(_look("warn", 240, (255, 196, 64)))
        painter.setPen(QtCore.Qt.NoPen)
        painter.drawRoundedRect(QtCore.QRectF(0, 0, w, h), h * 0.3, h * 0.3)
        font = painter.font()
        font.setPixelSize(int(h * 0.5))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(_look("warn_text", 255, (30, 30, 30)))
        painter.drawText(QtCore.QRectF(0, 0, w, h), QtCore.Qt.AlignCenter, text)

    note.paint(draw)
    return note


def _place_note(note, panel):
    note.set_pose(m.pose_mul(panel.pose, ((0.0, panel.height_m / 2.0 + NOTE_SIZE[1] / 2.0 + 0.006, 0.002),
                                          core.NO_TURN)))
    note.visible = panel.visible


# -- the X panel ---------------------------------------------------------------------------------


def _browser_widget():
    try:
        from . import browser_ui

        return browser_ui.widget()
    except Exception:
        return None


def _animation_timeline():
    """The ANIMATION workspace's timeline module while that timeline shows, else None (never
    loaded for this: it is asked every frame)."""
    try:
        module = sys.modules.get(__package__ + ".animation_timeline_ui")
        return module if module is not None and module.visible() else None
    except Exception:
        return None


def _timeline_widget():
    """The timeline in front: the ANIMATION workspace's, or the design's."""
    animation = _animation_timeline()
    if animation is not None:
        return animation.widget()
    try:
        from . import timeline_ui

        return timeline_ui.widget()
    except Exception:
        return None


def _last_shown(parent_count, child_at):
    for i in range(parent_count - 1, -1, -1):
        item = child_at(i)
        if item is not None and not item.isHidden():
            return item
    return None


def last_row(tree):
    """The browser's last row on show: the last top row, then while it is open its last row,
    and so on (a few steps, never every row: review I4)."""
    item = _last_shown(tree.topLevelItemCount(), tree.topLevelItem)
    for _ in range(64):
        if item is None or not item.isExpanded():
            break
        child = _last_shown(item.childCount(), item.child)
        if child is None:
            break
        item = child
    return item


def browser_region(tree):
    """The browser down to its last row (its empty bottom is left out, so the L stays short)."""
    full = tree.rect()
    item = last_row(tree)
    bottom = tree.visualItemRect(item).bottom() if item is not None else 0
    bottom = tree.viewport().mapTo(tree, QtCore.QPoint(0, bottom)).y() + 10
    return QtCore.QRect(0, 0, full.width(), max(min(full.height(), bottom), min(full.height(), 160)))


TIMELINE_EDGE = 4  # pixels of the bar left above and below its row of steps


def timeline_region(timeline):
    """The timeline up to its last step, and only as tall as its row of steps: the empty rest of the bar is left out,
    beside the steps and above and below them (a bar stretched by the window round it, as on the Quest, showed a
    thin row in the middle of a big empty block: Luca, 2026-12-31)."""
    full = timeline.rect()
    if hasattr(timeline, "shown_rect"):  # (the ANIMATION TIMELINE knows)
        return timeline.shown_rect()
    inner = getattr(timeline, "_inner", None)
    scroll = getattr(timeline, "_scroll", None)
    if inner is None or scroll is None:
        return full
    row = scroll.geometry()
    top = max(row.top() - TIMELINE_EDGE, 0)
    height = min(row.bottom() + 1 + TIMELINE_EDGE, full.height()) - top
    if height < row.height():  # (not laid out yet)
        top, height = 0, full.height()
    kids = inner.childrenRect()
    viewport = scroll.viewport()
    end = viewport.mapTo(timeline, QtCore.QPoint(viewport.width(), 0)).x()
    if kids.isEmpty():
        right = viewport.mapTo(timeline, QtCore.QPoint(0, 0)).x()
    else:
        right = inner.mapTo(timeline, QtCore.QPoint(kids.right(), 0)).x()
    width = full.width() if right >= end - 4 else min(full.width(), max(right + 18, 260))
    return QtCore.QRect(0, top, width, height)


class XPanel:
    """The browser + timeline L on the left controller (see the module text)."""

    def __init__(self):
        self.browser = None
        self.timeline = None
        self.note = None
        self.corner = None  # the L's top-left corner, in the left controller's space
        self.resting = False  # the browser and timeline told to rest (REST_WHILE_X_CLOSED)
        self.laid_out = None  # the ANIMATION TIMELINE's module while it is laid out for this panel

    def panels(self):
        return [p for p in (self.timeline, self.browser) if p is not None and not p.destroyed]

    def is_open(self):
        return self.corner is not None

    def update(self, ctx):
        if open_panel_name(ctx) != "x":
            self.close()
            self.rest(True)
            return
        self.rest(False)  # (first: they read the design before VR mirrors them)
        left = ctx.room.left
        animation = _animation_timeline()
        self._lay_out(animation)
        tree, line = _browser_widget(), _timeline_widget()
        if self.timeline is not None and self.timeline.widget is not line:
            self.corner = None  # (the other timeline, of another height: the L is placed afresh)
        self.browser = self._keep(self.browser, tree, "X browser", left,
                                  dict(region=browser_region, px_per_m=core.BROWSER_PX_PER_M))
        self.timeline = self._keep(self.timeline, line, "X timeline", left,
                                   dict(region=timeline_region, px_per_m=core.BROWSER_PX_PER_M))
        if self.browser is None and self.timeline is None:
            if self.note is None:
                self.note = vp.Panel("X empty", 0.22, 0.05, left, px_per_m=2000)
                self.note.paint(_empty_note)
        elif self.note is not None:
            self.note.destroy()
            self.note = None
        tl_px = self.timeline.region_size() if self.timeline is not None else (1, 1)
        br_px = self.browser.region_size() if self.browser is not None else (1, 1)
        timeline_m, browser_m = core.x_sizes(
            tl_px, br_px, core.ANIMATION_PX_PER_M if animation is not None else None)
        if self.timeline is None:
            timeline_m = (0.0, 0.0)
        if self.browser is None:
            browser_m = (0.0, 0.0)
        if self.timeline is not None:
            self.timeline.set_size(timeline_m[0], timeline_m[1], px_per_m=tl_px[0] / max(timeline_m[0], 1e-6))
        if self.browser is not None:
            self.browser.set_size(browser_m[0], browser_m[1], px_per_m=br_px[0] / max(browser_m[0], 1e-6))
        if self.corner is None:  # (placed when it opens; it then grows downwards)
            height = timeline_m[1] + core.X_GAP + browser_m[1]
            self.corner = core.x_frame(max(height, 0.05), vp.hand_frame())
        tl_pose, br_pose = core.x_layout(self.corner, timeline_m, browser_m)
        for panel, pose in ((self.timeline, tl_pose), (self.browser, br_pose)):
            if panel is not None:
                panel.set_pose(pose)
                panel.visible = True
        if self.note is not None:
            self.note.set_pose(m.pose_mul(self.corner, ((0.11, -0.025, 0.0), core.NO_TURN)))
            self.note.visible = True

    def _lay_out(self, animation):
        """The ANIMATION TIMELINE (its module; None: not in front) laid out for this panel, and for
        the window again once the workspace was left or VR ended. (Not each time the X panel
        closes: another height of it is another size of the 3D view.)"""
        if animation is not None or self.laid_out is not None:
            for module, on in ((self.laid_out, False), (animation, True)):
                if module is not None and (on or module is not animation):
                    module.for_headset(on)
            self.laid_out = animation

    @staticmethod
    def _keep(panel, widget, name, parent, options):
        if panel is not None and (panel.destroyed or not panel.usable() or panel.widget is not widget
                                  or not widget.isVisible()):
            panel.destroy()
            panel = None
        if panel is None and vp.alive(widget) and widget.isVisible():
            panel = vp.MirrorPanel(name, widget, 0.2, parent, **options)
        return panel

    def close(self):
        for panel in self.panels() + ([self.note] if self.note is not None else []):
            panel.destroy()
        self.browser = self.timeline = self.note = None
        self.corner = None

    def end(self):
        """VR ended: the ANIMATION TIMELINE as the window has it, and nothing stays resting."""
        self._lay_out(None)
        self.rest(False)

    def rest(self, on):
        """QUEST HOOK: the browser and timeline rest (on) while the X panel is closed, or read
        the design again (off: it opened, or VR ended). Only on a change; never on a PC."""
        on = bool(on) and REST_WHILE_X_CLOSED
        if on == self.resting:
            return
        self.resting = on
        _rest_panels(on)


RESTING = {"on": False}  # (animation_timeline_ui asks it when its timeline is made: _rest_panels)


def _rest_panels(on):
    """browser_ui.rest and timeline_ui.rest, each on its own (one that fails is told once), and
    the ANIMATION TIMELINE's when its module is loaded (it is not loaded for this: a headset's
    start is slow enough; a timeline made later asks RESTING)."""
    import importlib

    RESTING["on"] = bool(on)
    for name in ("browser_ui", "timeline_ui", "animation_timeline_ui"):
        if name == "animation_timeline_ui" and __package__ + "." + name not in sys.modules:
            continue
        try:
            importlib.import_module("." + name, __package__).rest(on)
        except Exception as exc:
            vp._warn_once("the X panel's %s resting" % name.split("_")[0], exc)  # no-tr


def _empty_note(painter, w, h):
    painter.setBrush(_look("panel", 235, (38, 40, 46)))
    painter.setPen(QtCore.Qt.NoPen)
    painter.drawRoundedRect(QtCore.QRectF(0, 0, w, h), 12, 12)
    font = painter.font()
    font.setPixelSize(int(h * 0.3))
    painter.setFont(font)
    painter.setPen(_look("panel_text", 255, (230, 230, 230)))
    painter.drawText(QtCore.QRectF(0, 0, w, h), QtCore.Qt.AlignCenter, tr("Open a design to see\nits browser and timeline"))


# -- pop-ups, dialogs and the command's task panel -----------------------------------------------


def _key(widget):
    try:
        import shiboken6

        return shiboken6.getCppPointer(widget)[0]
    except Exception:
        return id(widget)


def _main_window():
    """FreeCAD's main window, its wrapper kept (fission180.main_window: Gui.getMainWindow()
    keeps 144 bytes in FreeCAD 1.1.4 each time it is called; asked ~14 times a second here,
    E5-06)."""
    try:
        return main_window()
    except Exception:
        return None


def window_kind(widget):
    """What a window is, for where it goes and for the typing note: "popup", "save_file",
    "open_file", "text_input", "message" or "window"."""
    if widget.windowType() == QtCore.Qt.Popup:
        return "popup"
    if isinstance(widget, QtWidgets.QFileDialog):
        return "save_file" if widget.acceptMode() == QtWidgets.QFileDialog.AcceptSave else "open_file"
    if isinstance(widget, QtWidgets.QInputDialog):
        return "text_input" if widget.inputMode() == QtWidgets.QInputDialog.TextInput else "window"
    if isinstance(widget, QtWidgets.QMessageBox):
        return "message"
    return "window"


def shown_windows(skip=()):
    """Every visible top-level window VR shows (not the main window, tooltips, splash screens,
    nor a window that asked not to be: the property fission180_vr_skip; nor one in skip, shown
    another way: a screen)."""
    main = _main_window()
    skip_types = (QtCore.Qt.ToolTip, QtCore.Qt.SplashScreen, QtCore.Qt.Desktop)
    found = []
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if widget is main or not layout_items.is_widget(widget):  # (layout_items.py)
                continue
            if not widget.isVisible() or not widget.isWindow():
                continue
            if any(widget is other for other in skip):
                continue
            if widget.windowType() in skip_types or widget.width() < 8 or widget.height() < 8:
                continue
            off_screen = widget.testAttribute(QtCore.Qt.WA_DontShowOnScreen) and not OFF_SCREEN_SHOWN  # (QUEST HOOK)
            if off_screen or widget.property(SKIP_PROPERTY):
                continue
            found.append(widget)
        except RuntimeError:
            continue
    return found


_TASK = {"view": None, "looked": -1e9}


def task_view(now):
    """The visible task panel of the open command (FreeCAD's Gui::TaskView::TaskView, where
    Fission's command dialogs are), or None."""
    try:
        if not Gui.Control.activeDialog():
            return None
    except Exception:
        return None
    view = _TASK["view"]
    if vp.alive(view) and view.isVisible():
        return view
    if 0.0 <= now - _TASK["looked"] < 1.0:
        return None
    _TASK["looked"] = now
    main = _main_window()
    best, area = None, 0
    if main is not None:
        for widget in main.findChildren(QtWidgets.QWidget):
            try:
                if widget.metaObject().className() == "Gui::TaskView::TaskView" and widget.isVisible():
                    if widget.width() * widget.height() > area:
                        best, area = widget, widget.width() * widget.height()
            except RuntimeError:
                continue
    _TASK["view"] = best
    return best


def task_region(view):
    """The task panel down to its last box (FreeCAD's panel is as tall as the window)."""
    full = view.rect()
    content = QtCore.QRect()
    for area in view.findChildren(QtWidgets.QScrollArea):
        inner = area.widget()
        if inner is not None and inner.isVisible():
            kids = inner.childrenRect()
            if not kids.isEmpty():
                content = content.united(QtCore.QRect(inner.mapTo(view, kids.topLeft()), kids.size()))
    for box in view.findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible():
            content = content.united(QtCore.QRect(box.mapTo(view, QtCore.QPoint(0, 0)), box.size()))
    if content.isEmpty():
        return full
    return QtCore.QRect(0, 0, full.width(), max(min(full.height(), content.bottom() + 10), 60))


def owner_panel(widget, panels):
    """The panel (of `panels`) whose widget holds the one the pop-up `widget` opened from: its
    parent, its parent's parent... (the nearest wins: a submenu's is its menu's), or None.
    Closeness alone picks the wrong panel where two mirrored windows touch on the desktop (the
    AI dock right next to the Home page)."""
    by_key = {}
    for panel in panels:
        by_key[_key(panel.widget)] = panel  # (the newest of two showing one widget)
    try:
        holder = widget.parentWidget()
        for _ in range(64):
            if holder is None:
                return None
            found = by_key.get(_key(holder))
            if found is not None:
                return found
            holder = holder.parentWidget()
    except RuntimeError:
        pass
    return None


def layer_anchors(ctx):
    """The other VR layers' panels a pop-up opened over sits on (a layer's anchor_panels(): the
    AI panel, vr_ai), in the layers' order."""
    found = []
    for layer in getattr(ctx, "layers", None) or []:
        fn = getattr(layer, "anchor_panels", None)
        if fn is None:
            continue
        try:
            found.extend(p for p in fn() if p is not None and not p.destroyed)
        except Exception as exc:
            vp._warn_once("the panels of the %s layer" % getattr(layer, "name", "?"), exc)  # no-tr
    return found


class Shown:
    def __init__(self, widget, kind, panel, note, anchor=None, local=None):
        self.widget = widget
        self.kind = kind
        self.panel = panel
        self.note = note
        self.anchor = anchor  # the panel a pop-up opened over (it stays on it), or None
        self.anchor_scale = anchor.scale if anchor is not None else 1.0  # (the big screen's, as it was then)
        self.local = local  # its pose relative to that panel's

    def stacked(self):
        """On the left side of the left controller with the other windows (not on a panel)."""
        return self.anchor is None

    def destroy(self):
        for panel in (self.panel, self.note):
            if panel is not None:
                panel.destroy()


class Popups:
    """Each pop-up window, dialog and the task panel as a panel (see the module text)."""

    def __init__(self):
        self.shown = {}  # key -> Shown
        self._scan_at = None

    def panel_for(self, widget):
        """The panel showing this window (tests), or None."""
        item = self.shown.get(_key(widget)) if vp.alive(widget) else None
        return item.panel if item is not None else None

    def update(self, ctx, now, anchors=(), skip=()):
        for key, item in list(self.shown.items()):
            gone = not vp.alive(item.widget) or not item.widget.isVisible() or item.panel.destroyed
            if not gone and item.kind == "task":
                gone = task_view(now) is not item.widget
            if gone:
                item.destroy()
                del self.shown[key]
        if self._scan_at is not None and 0.0 <= now - self._scan_at < SCAN_EVERY:
            self._follow()
            return
        self._scan_at = now
        wanted = [(w, window_kind(w)) for w in shown_windows(skip)]
        view = task_view(now)
        if view is not None:
            wanted.insert(0, (view, "task"))
        for widget, kind in wanted:
            if _key(widget) not in self.shown:
                try:
                    self._show(ctx, widget, kind, list(anchors))
                except RuntimeError:
                    pass
        self._follow()

    def _follow(self):
        """Each frame: the windows on the left controller side by side (the newest nearest it;
        their sizes change as their pictures do), a pop-up on its panel, each note on its
        window."""
        stack = [item for item in self.shown.values() if item.stacked()]
        stack.reverse()  # (newest first: nearest the controller)
        poses = core.left_stack([(i.panel.width_m, i.panel.height_m) for i in stack], vp.hand_frame())
        for item, pose in zip(stack, poses):
            item.panel.set_pose(pose)
        for item in self.shown.values():
            if not item.stacked() and item.anchor is not None and not item.anchor.destroyed:
                grown = item.anchor.scale / item.anchor_scale  # (the grips made the screen bigger meanwhile)
                (x, y, lift), turn = item.local
                item.panel.set_scale(grown)
                item.panel.set_fine(item.anchor.fine)
                item.panel.eye_m = item.anchor.eye_m
                item.panel.set_pose(m.pose_mul(item.anchor.pose, ((x * grown, y * grown, lift), turn)))
            if item.note is not None:
                _place_note(item.note, item.panel)

    def _show(self, ctx, widget, kind, anchors):
        options = dict(px_per_m=DIALOG_PX_PER_M, max_height=core.DIALOG_MAX_H)
        if kind == "task":
            options["region"] = task_region
        parent, anchor, local = ctx.room.left, None, None
        if kind == "popup":
            anchor = self._anchor(widget, anchors)
            if anchor is not None:
                rect = anchor.global_rect()
                top_left = widget.mapToGlobal(QtCore.QPoint(0, 0)) - rect.topLeft()
                pose = core.on_anchor(anchor.pose, (rect.width(), rect.height()), anchor.px_per_m,
                                      (top_left.x(), top_left.y()), (widget.width(), widget.height()))
                local = m.pose_mul(m.pose_inverse(anchor.pose), pose)
                parent = anchor.parent
                options = dict(px_per_m=anchor.px_per_m)
        panel = vp.MirrorPanel("VR " + kind, widget, 0.25, parent, **options)
        note = _note(parent) if core.needs_typed_name(kind) else None
        self.shown[_key(widget)] = Shown(widget, kind, panel, note, anchor, local)
        self._follow()

    @staticmethod
    def _anchor(widget, anchors):
        """The mirrored window the pop-up opened over (or right next to): of those, the one
        that holds the widget it opened from (a combo box's list, a widget's right-click menu:
        owner_panel), else the newest."""
        place = QtCore.QRect(widget.mapToGlobal(QtCore.QPoint(0, 0)), widget.size())
        near = []
        for panel in anchors:
            if panel.destroyed or not panel.usable() or panel.widget is widget:
                continue
            area = panel.global_rect().adjusted(-ANCHOR_REACH, -ANCHOR_REACH, ANCHOR_REACH, ANCHOR_REACH)
            if area.contains(place.topLeft()) or area.intersects(place):
                near.append(panel)
        owner = owner_panel(widget, near)
        if owner is not None:
            return owner
        return near[-1] if near else None

    def panels(self):
        return [i.panel for i in self.shown.values() if not i.panel.destroyed]

    def close(self):
        for item in self.shown.values():
            item.destroy()
        self.shown.clear()


class Windows:
    """The X panel, the Home screen and the pop-ups, run by the panels layer each frame (a pop-up
    also sits on another layer's panel: layer_anchors)."""

    def __init__(self):
        self.x = XPanel()
        self.screens = vr_home.Screens()
        self.popups = Popups()

    def update(self, ctx, now):
        try:
            self.x.update(ctx)
        except Exception as exc:
            vp._warn_once("the X panel", exc)  # no-tr
        try:
            self.screens.update(ctx, now)
        except Exception as exc:
            vp._warn_once("the screens", exc)  # no-tr
        try:
            anchors = self.x.panels() + self.screens.panels() + layer_anchors(ctx) + self.popups.panels()
            self.popups.update(ctx, now, anchors=anchors, skip=self.screens.widgets())
        except Exception as exc:
            vp._warn_once("pop-ups", exc)

    def close(self):
        for part in (self.x, self.screens, self.popups):
            try:
                part.close()
            except Exception as exc:
                vp._warn_once("closing", exc)
        try:
            self.x.end()
        except Exception as exc:
            vp._warn_once("closing", exc)
