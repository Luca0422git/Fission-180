# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion-style right-click marking menu in the 3D view.

A short right click (press and release without dragging) on the 3D view
opens a ring of 8 commands around the cursor plus a list underneath, instead
of FreeCAD's context menu. Slot 1 repeats the last command. The layout is
data in ribbon_config.MARKING_MENU / MARKING_LIST.

While a command is open, the ring offers OK at 3 o'clock and Cancel at 9 o'clock, where
Fusion has them (Autodesk's marking menu help: the gesture for OK is a quick drag to the
right; a forum answer: "in an active command 3 o'clock is OK, 9 o'clock is Cancel"), so a
right click finishes the command without going to the panel.
"""

import math

import FreeCADGui as Gui

from . import neon_qss_panels, pointer, recent, registry, ribbon_config as cfg, right_click, taskui, theme
from . import mirror, ui_icon, warn
from .compat import QtCore, QtGui, QtWidgets
from .ribbon_ui import build_menu, resolve, run
from .i18n import tr

RADIUS = 110
CLICK_SLOP = 6  # pixels the mouse may move and still count as a click
OK_SLOT = 2  # 3 o'clock: OK while a command is open (Fusion)
CANCEL_SLOT = 6  # 9 o'clock: Cancel while a command is open (Fusion)

_filters = []
_last_menu = {"widget": None}
# Entries for what is under the mouse, added under the list by other areas: fn(global QPoint)
# -> [ribbon_config items] (rebuild_ui: a body's "Rebuild with Timeline (AI)...", beta 3)
CONTEXT_ITEMS = []
# QUEST HOOK (fission180/quest_shell.py sets it; None on a PC): what the ring and the list leave out
# (what only moves the 3D view's camera: nobody in the headset sees it; what is on the PC)
LEAVE_OUT = None


_state = {"asked_at": None, "asked_spot": None}


def asked_at():
    """Where the menu was opened (a point of the screen) while a row of its list runs, else
    None: a command about what is under the pointer means that spot, not the row's."""
    return _state["asked_at"]


def asked_spot():
    """What that spot was seen with (pointer.spot(): the headset's laser; None: the mouse). The
    desktop's camera looks somewhere else in VR, and the row runs after the click is over."""
    return _state["asked_spot"]


class MarkingMenu(QtWidgets.QWidget):
    taken = None  # what the right click itself selected (right_click.take)
    asked_at = asked_spot = None  # (remember_spot)

    def __init__(self, center, parent=None, taken=None):
        super().__init__(parent, window_flags())
        self.taken = taken
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.setObjectName("Fission180MarkingMenu")
        # before building, so buttons size themselves with it
        neon_qss_panels.style(self, STYLE, "marking")
        self.ensurePolished()
        self.remember_spot(center)
        available = registry.available_commands()
        size = 2 * RADIUS + 200
        self.resize(size, size + 220)
        place(self, center, size)
        mid = QtCore.QPoint(size // 2, size // 2)
        self.slots = []
        ring = list(cfg.MARKING_MENU)
        if self.in_command():
            ring[OK_SLOT] = cfg.item(tr("OK"), "__ok__", "finish_sketch")
            ring[CANCEL_SLOT] = cfg.item(tr("Cancel"), "__cancel__", "cancel")
        for i, entry in enumerate(ring):
            if LEAVE_OUT is not None and LEAVE_OUT.left_out_entry(entry):
                continue  # (its place on the ring stays free: the others keep theirs)
            angle = math.radians(90 - 45 * i)  # N first, clockwise (in a window from right to left: the other way)
            aside = mirror.across(0, int(RADIUS * math.cos(angle)))
            pos = mid + QtCore.QPoint(aside, int(-RADIUS * math.sin(angle)))
            self.slots.append(self._slot(entry, pos, available))
        entries = list(cfg.MARKING_LIST)
        for extra in list(CONTEXT_ITEMS):
            try:
                entries += extra(center) or []
            except Exception as exc:
                warn("marking menu: %s" % exc)
        if LEAVE_OUT is not None:
            entries = LEAVE_OUT.keep_items(entries, cfg.SEP)
        listing = build_menu(self, entries, available)
        self.list = QtWidgets.QListWidget(self)
        self.list.setObjectName("Fission180MarkingList")
        self.list.setFixedWidth(200)
        for action in listing.actions():
            if action.isSeparator():
                continue
            row = QtWidgets.QListWidgetItem(action.icon(), action.text().replace("\t", "    "))
            row.setData(QtCore.Qt.UserRole, action)
            if not action.isEnabled():
                row.setFlags(QtCore.Qt.NoItemFlags)
            self.list.addItem(row)
        fit_list(self, mid)
        self.list.itemClicked.connect(self._list_clicked)
        self._listing = listing
        self._shape(mid)
        _last_menu["widget"] = self

    def remember_spot(self, center):
        """Where it was opened (asked_at, asked_spot). The sketch's menu, which builds itself,
        calls it too."""
        self.asked_at = QtCore.QPoint(center)
        self.asked_spot = pointer.spot()

    def _shape(self, mid):
        """Cut the window to the ring, the buttons and the list: no rectangle behind
        them, without needing a compositor for transparency."""
        region = QtGui.QRegion(
            QtCore.QRect(
                mid.x() - RADIUS - 2, mid.y() - RADIUS - 2, 2 * RADIUS + 4, 2 * RADIUS + 4
            ),
            QtGui.QRegion.Ellipse,
        )
        for child in self.slots + [self.list]:
            region = region.united(QtGui.QRegion(child.geometry().adjusted(-1, -1, 1, 1)))
        self.setMask(region)

    def _slot(self, entry, pos, available):
        button = QtWidgets.QToolButton(self)
        button.setObjectName("Fission180MarkingSlot")
        label = entry["label"]
        if entry["command"] in ("__ok__", "__cancel__"):
            role = "accept" if entry["command"] == "__ok__" else "reject"
            enabled = self.can_press(role)
            button.clicked.connect(lambda *_, r=role: self._press(r))
        else:
            if entry["command"] == "__repeat__":
                last = recent.last()
                label = tr("Repeat {command}", command=last[2]) if last else tr("Repeat")
                resolved = (last[0], last[1]) if last else None
                # (the command is remembered under its own name: run as "Repeat Measure", the
                # next menu said "Repeat Repeat Measure", Luca's Quest photo 2026-12-21)
                run_label = last[2] if last else label
            else:
                resolved = resolve(entry["command"], available)
                run_label = label
            enabled = resolved is not None
            button.clicked.connect(lambda _=False, r=resolved, l=run_label: self._run(r, l))
        button.setText(label)
        button.setIcon(ui_icon(entry["icon"]))
        button.setIconSize(QtCore.QSize(20, 20))
        button.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        button.ensurePolished()
        button.setFixedSize(button.sizeHint())
        button.move(pos.x() - button.width() // 2, pos.y() - button.height() // 2)
        button.setEnabled(enabled)
        return button

    def in_command(self):
        """A command is open: the ring shows OK and Cancel (a dialog here; the sketch menu
        also counts a running drawing tool)."""
        return _dialog_open()

    def can_press(self, role):
        """OK ("accept") / Cancel ("reject") can be pressed: the dialog has the button."""
        return taskui.dialog_button(role) is not None

    def _press(self, role):
        self.close()
        QtCore.QTimer.singleShot(0, lambda: taskui.press_dialog_button(role))

    def _run(self, resolved, label):
        self._keep_taken(resolved[0] if resolved else "")
        self.close()
        QtCore.QTimer.singleShot(0, lambda: run(resolved, label))

    def _list_clicked(self, row):
        action = row.data(QtCore.Qt.UserRole)
        if action is None or not action.isEnabled():
            self.close()
            return
        self._keep_taken(str(action.property("fission180Command") or ""))
        # Hidden, not closed: closing deletes the menu and the row's action with it, and
        # Qt then silently drops the delayed action.trigger (no list row ever ran).
        self.hide()

        def go():
            # (Select Other: what is under that spot)
            _state.update(asked_at=self.asked_at, asked_spot=self.asked_spot)
            try:
                action.trigger()
            except Exception as exc:
                warn("marking menu: %s" % exc)
            finally:
                _state.update(asked_at=None, asked_spot=None)
            try:
                self.close()
            except RuntimeError:
                pass

        QtCore.QTimer.singleShot(0, go)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        mid = QtCore.QPointF(self.width() / 2, self.width() / 2)  # (as in __init__)
        if theme.is_neon():
            try:
                _paint_neon_ring(painter, mid)
            except Exception as exc:  # never an exception out of a paint
                warn("marking menu: Neon Lights ring: %s" % exc)
            finally:
                painter.end()
            return
        painter.setPen(QtGui.QPen(QtGui.QColor("#56606f"), 1.5))
        painter.setBrush(QtGui.QColor("#30363f"))
        painter.drawEllipse(mid, RADIUS, RADIUS)
        painter.setBrush(QtGui.QColor("#3b4453"))
        painter.drawEllipse(mid, 6, 6)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def _keep_taken(self, command):
        """The row chosen works on what was right-clicked, unless it is not about a thing."""
        if command not in right_click.NOT_ABOUT:
            self.taken = None

    def hideEvent(self, event):
        _stop_outside(self)  # (an overlay: clicks outside no longer looked at)
        taken, self.taken = self.taken, None
        right_click.let_go(taken)
        super().hideEvent(event)


def _paint_neon_ring(painter, mid):
    """Neon Lights' ring: dark glass, a glowing rim, a dashed inner orbit, tick marks
    between the slots and a crosshair at the centre (colours of the look's palette)."""
    primary = QtGui.QColor(theme.neon("primary", "#56606f"))
    hot = QtGui.QColor(theme.neon("primary_hot", "#f5f5f5"))
    second = QtGui.QColor(theme.neon("secondary", "#3fa9f5"))
    ground = QtGui.QColor(theme.neon("background", "#30363f"))
    ground.setAlpha(236)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(ground)
    painter.drawEllipse(mid, RADIUS, RADIUS)
    glow = QtGui.QColor(primary)
    glow.setAlpha(70)
    painter.setBrush(QtCore.Qt.NoBrush)
    painter.setPen(QtGui.QPen(glow, 5.0))
    painter.drawEllipse(mid, RADIUS - 3.5, RADIUS - 3.5)
    painter.setPen(QtGui.QPen(primary, 1.6))
    painter.drawEllipse(mid, RADIUS - 1.5, RADIUS - 1.5)
    dim = QtGui.QColor(primary)
    dim.setAlpha(120)
    orbit = QtGui.QPen(dim, 1.0)
    orbit.setDashPattern([3.0, 4.0])
    painter.setPen(orbit)
    painter.drawEllipse(mid, RADIUS * 0.55, RADIUS * 0.55)
    painter.setPen(QtGui.QPen(second, 1.6))
    for i in range(8):
        angle = math.radians(90 - 45 * i - 22.5)  # between two slots
        cos, sin = math.cos(angle), -math.sin(angle)
        painter.drawLine(
            QtCore.QPointF(mid.x() + (RADIUS - 12) * cos, mid.y() + (RADIUS - 12) * sin),
            QtCore.QPointF(mid.x() + (RADIUS - 4) * cos, mid.y() + (RADIUS - 4) * sin),
        )
    painter.setPen(QtGui.QPen(dim, 1.0))
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        painter.drawLine(
            QtCore.QPointF(mid.x() + 10 * dx, mid.y() + 10 * dy),
            QtCore.QPointF(mid.x() + 22 * dx, mid.y() + 22 * dy),
        )
    diamond = QtGui.QPolygonF(
        [
            QtCore.QPointF(mid.x(), mid.y() - 6),
            QtCore.QPointF(mid.x() + 6, mid.y()),
            QtCore.QPointF(mid.x(), mid.y() + 6),
            QtCore.QPointF(mid.x() - 6, mid.y()),
        ]
    )
    painter.setPen(QtGui.QPen(hot, 1.4))
    painter.setBrush(QtGui.QColor(primary))
    painter.drawPolygon(diamond)


STYLE = """
#Fission180MarkingMenu QToolButton#Fission180MarkingSlot { background: #454f61; color: #f5f5f5;
    border: 1px solid #56606f; border-radius: 3px; padding: 4px 8px; }
#Fission180MarkingMenu QToolButton#Fission180MarkingSlot:hover { background: #56647a; }
#Fission180MarkingMenu QToolButton#Fission180MarkingSlot:disabled { color: #7d8593; }
#Fission180MarkingMenu QListWidget#Fission180MarkingList { background: #454f61; color: #f5f5f5;
    border: 1px solid #56606f; }
#Fission180MarkingMenu QListWidget#Fission180MarkingList::item { height: 24px; padding-left: 4px; }
#Fission180MarkingMenu QListWidget#Fission180MarkingList::item:hover { background: #56647a; }
"""


def _dialog_open():
    """A command's dialog is open. Not the Sketcher's own task panel: FreeCAD keeps one
    open for the whole sketch session (its Close button would leave the sketch), so inside
    a sketch only one of Fission 180's dialogs counts."""
    try:
        if not Gui.Control.activeDialog():
            return False
        if taskui.current() is not None:
            return True
        from . import sketch_mode

        return not sketch_mode.sketch_edited_anywhere()
    except Exception:
        return False


def close_open():
    """Closes the marking menu open now, if any: one menu at a time, a new one never stacks on
    an open one (Luca's Quest, 0.1.0-beta.4.5.2: A pressed again and again opened a fan of a
    dozen). Every ring opens through here (this module's open_at, sketch_marking's). Never
    raises."""
    menu = _last_menu.get("widget")
    try:
        if menu is not None and menu.isVisible():
            menu.close()
    except RuntimeError:  # (deleted when it closed: WA_DeleteOnClose)
        pass
    except Exception as exc:
        warn("marking menu: %s" % exc)


def open_at(global_pos, clicked=False):
    """The part menu's ring at a point of the screen. clicked: by a right click there, so it is
    about the thing under the pointer (right_click.py)."""
    close_open()
    main = Gui.getMainWindow()
    menu = MarkingMenu(global_pos, main, right_click.take() if clicked else None)
    keep_inside(menu, main)
    menu.show()
    menu.raise_()
    started(menu)
    return menu


# -- on a phone or tablet: the menu inside the main window -------------------------------------------
# The menu is a window of its own cut to the ring, its buttons and its list (setMask), so nothing is
# drawn behind them. Android has no window masks (and no see-through windows of their own): Luca's
# phone showed a blue-grey rectangle as wide as the ring over the design (2026-12-15). In flat mode
# the menu is a child of the main window instead (a child's mask is Qt's own, on every system, and
# it is drawn over the 3D view), and acts as a popup: a click or touch outside closes it (and does
# nothing else, as a popup's), Esc closes it, Android's Back closes it (flat_mode.back_pressed).


def overlay():
    """True when the menus are children of the main window (flat mode: a phone or tablet)."""
    try:
        from . import flat_mode

        return bool(flat_mode.active())
    except Exception:
        return False


def window_flags():
    """The menu's window flags: a frameless popup window, or (overlay) a frameless child."""
    if overlay():
        return QtCore.Qt.FramelessWindowHint
    return QtCore.Qt.Popup | QtCore.Qt.FramelessWindowHint


def place(menu, center, size):
    """The menu's ring centred on `center` (a point of the screen), in its parent's coordinates
    when it is a child (overlay)."""
    top_left = QtCore.QPoint(center.x() - size // 2, center.y() - size // 2)
    if not menu.isWindow() and menu.parentWidget() is not None:
        top_left = menu.parentWidget().mapFromGlobal(top_left)
    menu.move(top_left)


def screen_rect(menu):
    """Where the menu is on the screen (a window or a child)."""
    if menu.isWindow():
        return menu.frameGeometry()
    return QtCore.QRect(menu.mapToGlobal(QtCore.QPoint(0, 0)), menu.size())


def fit_list(menu, mid):
    """The list under the ring with every row to be reached: the menu is as high as it needs (it
    was 640 pixels whatever the list held, so a right click on a part never showed its last four
    rows, Edit Feature among them). The ring stays where the click was: where the window has less
    room under it, the list is as high as fits (as the 640 pixels at least) and scrolls."""
    listing = menu.list
    rows = listing.count()
    row_height = max(listing.sizeHintForRow(0), 24) if rows else 24
    top, height = mid.y() + RADIUS + 34, rows * row_height + 8
    main = Gui.getMainWindow()
    bottom = main.frameGeometry().bottom() if menu.isWindow() else menu.parentWidget().height()
    least = min(menu.height(), main.height()) - top - 4
    room = max(bottom - menu.y() - top - 4, least)
    fits = height <= room
    if not fits:
        height = max(room, 3 * row_height + 8)
    listing.setVerticalScrollBarPolicy(
        QtCore.Qt.ScrollBarAlwaysOff if fits else QtCore.Qt.ScrollBarAsNeeded
    )
    listing.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    width = max(200, min(listing.sizeHintForColumn(0) + 14, menu.width()))  # (the longest name)
    listing.setFixedSize(width, height)
    listing.move(mid.x() - width // 2, top)
    menu.resize(menu.width(), max(menu.height(), top + height + 4))


def keep_inside(menu, main):
    """A right click near the window's edge: the menu (420 x 640, centred on the click) moved
    the least so that all of it shows, as the sketch's own menu does (sketch_marking). On a
    phone's 686-pixel-high window a click in the lower half put the bottom rows off the screen
    (2026-12-14). Never raises."""
    try:
        from . import dialog_fit

        if menu.isWindow():
            area, rect = main.frameGeometry(), menu.frameGeometry()
        else:  # (a child: in its parent's coordinates)
            area, rect = menu.parentWidget().rect(), menu.geometry()
        x, y, _w, _h = dialog_fit.fitted((rect.x(), rect.y(), rect.width(), rect.height()),
                                         (area.x(), area.y(), area.width(), area.height()))
        if (x, y) != (rect.x(), rect.y()):
            menu.move(x, y)
    except Exception as exc:
        warn("marking menu: %s" % exc)


def started(menu):
    """After show: a child menu (overlay) takes the keyboard (Esc) and watches clicks and touches
    outside it. Never raises."""
    try:
        if menu.isWindow():
            return
        menu.setFocusPolicy(QtCore.Qt.StrongFocus)
        menu.setFocus()
        watcher = _Outside.make(menu)
        _outside["watcher"] = watcher
        QtWidgets.QApplication.instance().installEventFilter(watcher)
    except Exception as exc:
        warn("marking menu: %s" % exc)


_outside = {"watcher": None}


def _stop_outside(menu):
    watcher = _outside.get("watcher")
    if watcher is None or getattr(watcher, "menu", None) is not menu:
        return
    _outside["watcher"] = None
    try:
        QtWidgets.QApplication.instance().removeEventFilter(watcher)
    except Exception:
        pass


def open_overlay():
    """The menu shown as a child of the main window (overlay), or None (flat_mode's Back key)."""
    menu = _last_menu.get("widget")
    try:
        if menu is not None and not menu.isWindow() and menu.isVisible():
            return menu
    except RuntimeError:  # (deleted)
        pass
    return None


class _Outside:
    cls = None

    @classmethod
    def make(cls, menu):
        if cls.cls is None:

            class OutsideClicks(QtCore.QObject):
                """A press (mouse, or a finger: its first touch) outside the menu's ring, buttons
                and list closes the menu and goes no further, as a popup's does."""

                def eventFilter(self, obj, event):
                    try:
                        return _outside_press(self.menu, event)
                    except Exception as exc:
                        warn("marking menu: %s" % exc)
                    return False

            cls.cls = OutsideClicks
        watcher = cls.cls(menu)
        watcher.menu = menu
        return watcher


def _outside_press(menu, event):
    E = QtCore.QEvent
    kind = event.type()
    if kind in (E.MouseButtonPress, E.MouseButtonDblClick):
        at = event.globalPosition().toPoint()
    elif kind == E.TouchBegin:
        points = event.points()
        if not points:
            return False
        at = points[0].globalPosition().toPoint()
    else:
        return False
    if not menu.isVisible():
        return False
    local = menu.mapFromGlobal(at)
    shape = menu.mask()
    inside = shape.contains(local) if not shape.isEmpty() else menu.rect().contains(local)
    if inside:
        return False
    menu.close()
    return True


def _open_for_state(global_pos, view_widget=None):
    """Fusion: inside a sketch the right click offers the sketch's own tools. Decided here,
    at the click, so it does not depend on which of the two right-click filters on the 3D
    view runs first: Qt runs the filter installed last first, and this part filter was
    installed again after switching to another program and back while a sketch was open
    (Luca saw the part menu in a sketch). Only in the view of the open sketch: another
    design's view keeps the part menu."""
    try:
        from . import sketch_mode

        session = sketch_mode.current()
        if (
            session is not None
            and session.gl is not None
            and (view_widget is None or sketch_mode._same(view_widget, session.gl))
        ):
            from . import sketch_marking

            return sketch_marking.open_at(global_pos)
    except Exception as exc:
        warn("marking menu: %s" % exc)
    try:  # the VIEW workspace shows nothing but the bodies: no ring (view_ui)
        from . import view_ui

        if view_ui.active():
            return None
    except Exception as exc:
        warn("marking menu: %s" % exc)
    try:  # the GENERATIVE DESIGN workspace's own ring (generative_ui)
        from . import generative_ui

        if generative_ui.active():
            return generative_ui.open_marking_menu(global_pos)
    except Exception as exc:
        warn("generative marking menu: %s" % exc)
    try:  # the RENDER workspace's own ring (render_ui, track F)
        from . import render_ui

        if render_ui.active():
            return render_ui.open_marking_menu(global_pos)
    except Exception as exc:
        warn("render marking menu: %s" % exc)
    try:  # the ANIMATION workspace's own ring (animation_ui, wave 7 animation)
        from . import animation_ui

        if animation_ui.active():
            return animation_ui.open_marking_menu(global_pos)
    except Exception as exc:
        warn("marking menu: %s" % exc)
    try:  # the MANUFACTURE workspace's own ring (manufacture_ui, wave 7 cam)
        from . import manufacture_ui

        if manufacture_ui.active():
            return manufacture_ui.open_marking_menu(global_pos)
    except Exception as exc:
        warn("marking menu: %s" % exc)
    try:  # the SIMULATION workspace's own ring (simulation_ui, beta 3 sim-ui)
        from . import simulation_ui

        if simulation_ui.active():
            return simulation_ui.open_marking_menu(global_pos)
    except Exception as exc:
        warn("marking menu: %s" % exc)
    try:  # the FORM workspace's own ring (form_ui)
        from . import form_ui

        if form_ui.is_open():
            return form_ui.open_marking_menu(global_pos)
    except Exception as exc:
        warn("marking menu: %s" % exc)
    return open_at(global_pos, clicked=True)


def _type_number(kind):
    return int(getattr(kind, "value", kind))


def _type_numbers(*names):
    """Qt's event types of these names as plain numbers (None each when they cannot be read
    as numbers: a test's stand-in for Qt, where the module must still load)."""
    try:
        return tuple(_type_number(getattr(QtCore.QEvent, name)) for name in names)
    except Exception:
        return (None,) * len(names)


# The three kinds of event the filter acts on, as plain numbers made once: a 3D view hands its
# filters every event (each mouse move, paint and timer; every frame in VR), and the test that
# lets almost all of them through untouched should not build Qt's enum members each time
# (S08-20).
_PRESS, _RELEASE, _CONTEXT_MENU = _type_numbers(
    "MouseButtonPress", "MouseButtonRelease", "ContextMenu"
)
_WANTED = frozenset((_PRESS, _RELEASE, _CONTEXT_MENU))


class _RightClickFilter(QtCore.QObject):
    """Turns a short right click on the 3D view into the marking menu."""

    def __init__(self):
        super().__init__()
        self.pressed_at = None

    def eventFilter(self, obj, event):
        try:
            kind = _type_number(event.type())
            if kind not in _WANTED:
                return False
            if kind == _PRESS and event.button() == QtCore.Qt.RightButton:
                self.pressed_at = event.globalPosition().toPoint()
                return True
            if kind == _RELEASE and event.button() == QtCore.Qt.RightButton:
                start, self.pressed_at = self.pressed_at, None
                pos = event.globalPosition().toPoint()
                if event.buttons() & QtCore.Qt.LeftButton:
                    # in the middle of a selection box: the menu took the left button's
                    # release, and the next box selected nothing
                    return True
                if start is not None and (pos - start).manhattanLength() <= CLICK_SLOP:
                    _open_for_state(pos, obj)
                return True
            if kind == _CONTEXT_MENU:
                return True  # FreeCAD's own context menu is replaced
        except Exception as exc:
            warn("marking menu: %s" % exc)
        return False


def _view_widgets():
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if area is None:
        return []
    found = []
    for sub in area.subWindowList():
        found.extend(
            w
            for w in sub.findChildren(QtWidgets.QWidget)
            if w.metaObject().className() == "QOpenGLWidget"
        )
    return found


_watch = {"area": None, "filter": None}


def enable():
    """Install on every 3D view, now and for views opened later."""
    if _watch["filter"] is None:
        _watch["filter"] = _RightClickFilter()
    _install()
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if area is not None and _watch["area"] is None:
        area.subWindowActivated.connect(lambda *_: _install())
        _watch["area"] = area


def _alive(widget):
    """False only for a widget Qt has deleted (when it cannot be told: kept, as before)."""
    try:
        import shiboken6

        return bool(shiboken6.isValid(widget))
    except Exception:
        return True


def _install():
    if _watch["filter"] is None:
        return
    try:
        widgets = _view_widgets()
    except RuntimeError:
        return
    # the views of closed designs: Qt has deleted them, only their Python wrappers were left
    # here, one more for every design opened (E5-09)
    _filters[:] = [w for w in _filters if _alive(w)]
    for widget in widgets:
        try:
            if widget not in _filters:
                widget.installEventFilter(_watch["filter"])
                _filters.append(widget)
        except RuntimeError:
            # The view of a design that is being closed (Qt deletes it while the next view
            # becomes active): a traceback was printed when a design was closed and another
            # opened.
            pass
    # An open sketch keeps its own filter in front (it closes the dimension box on a press):
    # installing this one again above moved it behind.
    try:
        from . import sketch_mode

        session = sketch_mode.current()
        if session is not None and session.gl is not None and session.filter is not None:
            session.gl.installEventFilter(session.filter)
    except Exception as exc:
        warn("marking menu: %s" % exc)


def disable():
    for widget in _filters:
        try:
            widget.removeEventFilter(_watch["filter"])
        except RuntimeError:
            pass
    _filters.clear()
    _watch["filter"] = None
