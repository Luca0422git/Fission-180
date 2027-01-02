# SPDX-License-Identifier: LGPL-2.1-or-later
"""A command's dialog dragged by its title to another place over the 3D view (G-68).

Fusion's dialogs stand at the right of the canvas and can be dragged where they do not cover the
part. FreeCAD shows every dialog in one panel over the right of the 3D view (its overlay, a plain
child of the main window), so here that panel moves: the dialogs, the headset's picture of them,
the looks and the arrow boxes that keep clear of it stay as they are.

It stays inside the 3D view's area. The next dialogs open where the last one was put (whether
Fusion does so is not confirmed) until the program is closed; let go near its usual place, or
Reset to Default Layout, puts it back there."""

from . import dialog_place_core as core, mirror, warn
from .compat import QtCore, QtWidgets

_state = {"at": None, "watch": None, "overlay": None}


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

    def need(self, overlay):
        """The width the dialog in the panel asks for (FreeCAD's panel does not ask it, and tells it 0.1 s later and a few
        pixels short: so the place the dialog lies in is asked too, which wide_lists.whole() keeps wide enough)."""
        found = [0]

        def ask(widget, width):
            x = widget.mapTo(overlay, QtCore.QPoint(0, 0)).x()
            found.append((max(0, overlay.width() - x - widget.width()) if mirror.on() else x) + width)

        for dock in overlay.findChildren(QtWidgets.QDockWidget):
            if dock.isVisible():
                ask(dock, dock.minimumSizeHint().width())
                for area in dock.findChildren(QtWidgets.QScrollArea):
                    if area.isVisible() and area.widget() is not None and area.widget().property("fission180Whole"):
                        ask(area, area.minimumWidth())
        return max(found)

    def usual(self, overlay):
        """Where the panel stands by itself: where FreeCAD puts it, at the right, as wide as its dialog asks; in a
        window from right to left at the other side of the 3D view (the browser is at the right there)."""
        area = self.area(overlay)
        x, y, w, h = core.wide_enough(self.home, area, self.need(overlay))
        if mirror.on():
            x = 2 * area[0] + area[2] - x - w
        return x, y, w, h

    def apply(self):
        overlay = _state["overlay"]
        if overlay is None or self.home is None:
            return
        rect = core.place(self.usual(overlay), self.area(overlay), _state["at"])
        self.mine = rect
        if overlay.geometry().getRect() != rect:
            overlay.setGeometry(*rect)

    def again(self):
        try:
            self.apply()
        except (AttributeError, RuntimeError):
            pass  # (the window closes)

    def eventFilter(self, obj, event):
        try:
            if not isinstance(event, QtCore.QEvent):
                return False
            kind = event.type()
            E = QtCore.QEvent
            if kind == E.LayoutRequest:  # (a longer text, another tab: the dialog asks for another width)
                QtCore.QTimer.singleShot(0, self.again)
                return False
            if isinstance(obj, QtWidgets.QDockWidget):
                return False
            if obj is _state["overlay"]:
                rect = obj.geometry().getRect() if kind in (E.Move, E.Resize) else self.mine
                if rect != self.mine:
                    self.home = rect
                    self.mine = None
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
                    if _state["overlay"].geometry().getRect() == self.usual(_state["overlay"]):
                        _state["at"] = None
                    if isinstance(obj, QtWidgets.QAbstractButton):
                        obj.setDown(False)
                    return True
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
    keeper.apply()  # (the dialog may ask for more width by now)
    for dock in overlay.findChildren(QtWidgets.QDockWidget):
        if not dock.property("fission180Moves"):
            dock.setProperty("fission180Moves", True)
            dock.installEventFilter(keeper)
    for title in titles:
        if not title.property("fission180Moves"):
            title.setProperty("fission180Moves", True)
            title.installEventFilter(keeper)


def titles_in(task_panel):
    """The title bars of the boxes in FreeCAD's task panel, and the title on each (a button of
    its own that lies over the bar)."""
    found = []
    for box in task_panel.children():
        if not isinstance(box, QtWidgets.QWidget):
            continue
        for bar in box.children():
            if isinstance(bar, QtWidgets.QFrame) and bar.property("class") == "header":
                found.append(bar)
                found += [w for w in bar.children() if isinstance(w, QtWidgets.QToolButton)]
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
