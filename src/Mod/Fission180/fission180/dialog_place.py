# SPDX-License-Identifier: LGPL-2.1-or-later
"""A command's dialog dragged by its title to another place over the 3D view (G-68).

Fusion's dialogs stand at the right of the canvas and can be dragged where they do not cover the
part. FreeCAD shows every dialog in one panel over the right of the 3D view (its overlay, a plain
child of the main window), so here that panel moves: the dialogs, the headset's picture of them,
the looks and the arrow boxes that keep clear of it stay as they are.

It stays inside the 3D view's area. The next dialogs open where the last one was put (whether
Fusion does so is not confirmed) until the program is closed; let go near its usual place, a
double-click on the title, or Reset to Default Layout puts it back there."""

from . import warn
from .compat import QtCore, QtWidgets

NEAR = 24  # px from its usual place within which it goes back to it
LEAST_HEIGHT = 160  # px of the panel that always show (the title, OK, a first value)

_state = {"at": None, "watch": None, "overlay": None}


def place(home, area, at):
    """(x, y, width, height) for the panel put at `at` (x, y) in the 3D view's area. home: where
    FreeCAD puts it; area: (x, y, width, height). Pure numbers (unit tests)."""
    x, y, w, h = home
    if at is None or max(abs(at[0] - x), abs(at[1] - y)) <= NEAR:
        return home
    left, top, wide, high = area
    bottom = y + h
    new_x = max(left, min(at[0], left + wide - w))
    new_y = max(top, min(at[1], bottom - min(LEAST_HEIGHT, h)))
    return new_x, new_y, w, bottom - new_y


def _allowed():
    """Not in the headset (its laser would drag the panel it is looking at) nor on a phone."""
    try:
        from . import flat_mode, vr_view

        return not vr_view.running() and not flat_mode.active()
    except Exception:
        return False


class _Watch(QtCore.QObject):
    """Drags the panel by the titles in it, and keeps it in its place when FreeCAD lays its
    panels out again."""

    def __init__(self):
        super().__init__()
        self.home = None  # where FreeCAD puts the panel
        self.mine = None  # where it was put here (Qt tells a hidden panel's move later)
        self.grab = None  # (where the button went down, the panel's place then)
        self.moved = False

    def area(self, overlay):
        mdi = overlay.window().findChild(QtWidgets.QMdiArea)
        corner = mdi.mapTo(overlay.parentWidget(), QtCore.QPoint(0, 0))
        return corner.x(), corner.y(), mdi.width(), mdi.height()

    def apply(self):
        overlay = _state["overlay"]
        if overlay is None or self.home is None:
            return
        rect = place(self.home, self.area(overlay), _state["at"])
        self.mine = rect
        if overlay.geometry().getRect() != rect:
            overlay.setGeometry(*rect)

    def eventFilter(self, obj, event):
        try:
            if not isinstance(event, QtCore.QEvent):
                return False
            kind = event.type()
            E = QtCore.QEvent
            if obj is _state["overlay"]:
                rect = obj.geometry().getRect() if kind in (E.Move, E.Resize) else self.mine
                if rect != self.mine:
                    self.home = rect
                    self.mine = None
                    if _state["at"] is not None:
                        self.apply()
                return False
            if kind == E.MouseButtonPress and event.button() == QtCore.Qt.LeftButton:
                self.moved = False
                self.grab = None
                if _allowed():
                    self.grab = (
                        event.globalPosition().toPoint(), _state["overlay"].geometry().topLeft()
                    )
            elif kind == E.MouseMove and self.grab and event.buttons() & QtCore.Qt.LeftButton:
                step = event.globalPosition().toPoint() - self.grab[0]
                if self.moved or step.manhattanLength() >= QtWidgets.QApplication.startDragDistance():
                    self.moved = True
                    spot = self.grab[1] + step
                    _state["at"] = (spot.x(), spot.y())
                    self.apply()
                    return True
            elif kind == E.MouseButtonRelease and self.grab:
                self.grab = None
                if self.moved:  # (a click on the title folds the dialog; the end of a drag does not)
                    self.moved = False
                    if _state["overlay"].geometry().getRect() == self.home:
                        _state["at"] = None
                    return True
            elif kind == E.MouseButtonDblClick:
                reset()
        except Exception as exc:
            self.grab = None
            warn("moving a dialog: %s" % exc)
        return False


def watch(overlay, titles):
    """The panel and the titles of the dialog open in it (shell looks for them while one is
    open); each is watched once."""
    keeper = _state["watch"]
    if keeper is None:
        keeper = _state["watch"] = _Watch()
    if _state["overlay"] is not overlay:
        _state["overlay"] = overlay
        keeper.home = overlay.geometry().getRect()
        overlay.installEventFilter(keeper)
    for title in titles:
        if not title.property("fission180Moves"):
            title.setProperty("fission180Moves", True)
            title.installEventFilter(keeper)


def titles_in(task_panel):
    """The title bars of the boxes in FreeCAD's task panel."""
    found = []
    for box in task_panel.children():
        if isinstance(box, QtWidgets.QWidget):
            found += [w for w in box.children()
                      if isinstance(w, QtWidgets.QFrame) and w.property("class") == "header"]
    return found


def reset():
    """The panel is at its usual place again."""
    _state["at"] = None
    if _state["watch"] is not None:
        _state["watch"].apply()


def release():
    """Fission 180 is switched off: FreeCAD's panel is its own again."""
    reset()
    overlay, _state["overlay"] = _state["overlay"], None
    try:
        if overlay is not None:
            overlay.removeEventFilter(_state["watch"])
    except RuntimeError:
        pass
