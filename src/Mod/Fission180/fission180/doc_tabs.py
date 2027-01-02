# SPDX-License-Identifier: LGPL-2.1-or-later
"""The open documents as tabs at the top, in Fission 180's application bar, like Fusion's
document tabs (Luca, 2026-10-16: "the toolbar where open documents sit should be at the top.
like fusion"). FreeCAD keeps its own tab bar under the 3D view (QMdiArea in tabbed mode,
QTabWidget::South in MainWindow.cpp).

How it is built: FreeCAD's own tab bar keeps working but is hidden while Fission 180 is on, and
this bar mirrors it (same tabs, same order, same current one). A click here selects the tab
there (which activates its window); a tab's x selects it and closes the active window, as
FreeCAD's own x does. Code that moves FreeCAD's tabs (drawing sheets) keeps working.
"""

import re

from . import log, main_window, warn
from .compat import QtCore, QtWidgets
from .i18n import tr

_state = {"hidden": None, "filter": None}


def _area():
    try:
        return main_window().findChild(QtWidgets.QMdiArea)
    except Exception:
        return None


def mdi_tabs():
    """FreeCAD's own document tab bar (a direct child of the MDI area), or None."""
    area = _area()
    if area is None:
        return None
    # by FreeCAD's name for it (MainWindow.cpp): findChildren(QTabBar, "", FindDirectChildrenOnly)
    # returns nothing in FreeCAD 1.1.4's PySide (the "" name), only options= works
    bar = area.findChild(QtWidgets.QTabBar, "mdiAreaTabBar")
    if bar is not None:
        return bar
    for bar in area.findChildren(QtWidgets.QTabBar, options=QtCore.Qt.FindDirectChildrenOnly):
        return bar
    return None


def _clean(text):
    return (text or "").replace("[*]", "").strip()


_NUMBERED = re.compile(r"^(.*) : (\d+)(\*?)$")


def shown_names(texts):
    """What the tabs say: the design's name, with a * for changes not saved yet. FreeCAD numbers
    a design's windows ("Bracket : 1"): the number stays only while a design has two."""
    names = [_clean(text) for text in texts]
    parts = [_NUMBERED.match(name) for name in names]
    bases = [p.group(1) for p in parts if p]
    return [
        p.group(1) + p.group(3) if p and bases.count(p.group(1)) == 1 else name
        for name, p in zip(names, parts)
    ]


class _KeepHidden(QtCore.QObject):
    """FreeCAD (or Qt) shows the MDI tab bar again when the view mode changes: hide it."""

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Show and _state["hidden"] is obj:
                QtCore.QTimer.singleShot(0, obj.hide)
        except Exception:
            pass
        return False


def hide_mdi_tabs(on):
    """Fission 180 on: FreeCAD's tab bar under the 3D view hidden (the tabs are at the top);
    off: shown again."""
    try:
        bar = mdi_tabs()
        old = _state["hidden"]
        if old is not None and old is not bar:
            try:
                old.removeEventFilter(_state["filter"])
            except RuntimeError:
                pass
            _state["hidden"] = None
        if bar is None:
            return
        if on:
            if _state["filter"] is None:
                _state["filter"] = _KeepHidden()
            if _state["hidden"] is not bar:
                bar.installEventFilter(_state["filter"])
                _state["hidden"] = bar
            bar.hide()
        else:
            if _state["hidden"] is bar:
                bar.removeEventFilter(_state["filter"])
                _state["hidden"] = None
            bar.show()
    except Exception as exc:
        warn("document tabs: %s" % exc)


def step(by):
    """Ctrl+Tab (1) and Ctrl+Shift+Tab (-1): the next / previous tab, round and round in the
    order they stand in the bar, Home too. (Qt's own Ctrl+Tab went to the tab used last: with
    three designs open it only ever went to and fro between two of them.)"""
    bar = mdi_tabs()
    if bar is None or bar.count() < 2:
        return
    bar.setCurrentIndex((bar.currentIndex() + by) % bar.count())


class DocumentTabs(QtWidgets.QTabBar):
    """The mirror of FreeCAD's document tabs, in the application bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._front = None  # the tab to keep in front while another one closes
        self.setObjectName("Fission180DocumentTabs")
        self.setTabsClosable(True)
        self.setDocumentMode(True)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setUsesScrollButtons(True)
        self.setElideMode(QtCore.Qt.ElideRight)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        # as wide as its tabs: the "+" (a new design) sits right after the last one
        self.setSizePolicy(QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Preferred)
        self._syncing = False
        self._icons = []  # (each tab's icon, as QIcon.cacheKey)
        self.currentChanged.connect(self._clicked)
        self.tabCloseRequested.connect(self._close)

    def entries(self):
        """[(text, icon)] of FreeCAD's tabs, and its current index."""
        bar = mdi_tabs()
        if bar is None:
            return [], -1
        names = shown_names([bar.tabText(i) for i in range(bar.count())])
        return [(name, bar.tabIcon(i)) for i, name in enumerate(names)], bar.currentIndex()

    def sync(self):
        """Show FreeCAD's tabs here (names, icons, order, the current one)."""
        if self._syncing:
            return
        self._syncing = True
        try:
            hide_mdi_tabs(True)  # (a new tab bar after a view mode change)
            items, current = self.entries()
            # (each tab is kept and gets its new name: all were made anew when a title changed, a design marked as
            # changed or saved, and a press on an x just then was lost, as its button was another one when let go)
            for i, (text, icon) in enumerate(items):
                if i >= self.count():
                    self.setTabToolTip(self.addTab(icon, text), text)
                    continue
                if self.tabText(i) != text:
                    self.setTabText(i, text)
                    self.setTabToolTip(i, text)
                if self._icons[i : i + 1] != [icon.cacheKey()]:  # (Home's icon kept the old look's colour)
                    self.setTabIcon(i, icon)
            while self.count() > len(items):
                self.removeTab(self.count() - 1)
            self._icons = [icon.cacheKey() for _text, icon in items]
            if 0 <= current < self.count() and self.currentIndex() != current:
                self.setCurrentIndex(current)
            self.setVisible(bool(items))
        except Exception as exc:
            warn("document tabs: %s" % exc)
        finally:
            self._syncing = False

    def _clicked(self, index):
        if self._syncing or index < 0:
            return
        self._front = None  # (another tab is wanted now)
        try:
            bar = mdi_tabs()
            if bar is not None and bar.currentIndex() != index:
                bar.setCurrentIndex(index)  # FreeCAD's bar activates the window
        except Exception as exc:
            warn("document tab: %s" % exc)

    def contextMenuEvent(self, event):
        """Right-click a tab: Close, Close Others, Close All."""
        try:
            index = self.tabAt(event.pos())
            if index < 0:
                return
            event.accept()
            menu = QtWidgets.QMenu(self)
            menu.setObjectName("Fission180TabMenu")
            menu.addAction(tr("Close")).triggered.connect(lambda _=False: self._close(index))
            others = menu.addAction(tr("Close Others"))
            others.setEnabled(self.count() > 1)
            others.triggered.connect(lambda _=False: self._close_all(index))
            menu.addAction(tr("Close All")).triggered.connect(lambda _=False: self._close_all())
            menu.exec_(event.globalPos())
        except Exception as exc:
            warn("document tab menu: %s" % exc)

    def _close_all(self, keep=None):
        """Every tab's design closes; `keep`: the tab whose design stays (it comes to the
        front first)."""
        try:
            from . import versions_ui

            name = None
            if keep is not None:
                bar = mdi_tabs()
                if bar is None or not 0 <= keep < bar.count():
                    return
                bar.setCurrentIndex(keep)
                area = _area()
                shown = area.activeSubWindow() if area is not None else None
                home = shown is not None and (
                    shown.widget() is None
                    or shown.widget().objectName() == "Fission180Home"
                    or shown.widget().findChild(QtWidgets.QWidget, "Fission180Home") is not None
                )
                doc = None if home else versions_ui._active_doc()  # (Home shows no design)
                if doc is None and not home:
                    return
                name = doc.Name if doc is not None else None
            versions_ui.close_all(name)
            QtCore.QTimer.singleShot(0, self.sync)
        except Exception as exc:
            warn("close all: %s" % exc)

    def _keep_front(self, area, index):
        """The x of a tab that is not in front: the one in front stays there (FreeCAD brought
        the last design to the front, away from Home). The close may wait for an answer."""
        subs = area.subWindowList(QtWidgets.QMdiArea.CreationOrder)
        front = self._front = area.activeSubWindow()
        if not 0 <= index < len(subs) or front is None or subs[index] is front:
            self._front = None
            return

        def back():
            try:
                if self._front is front and front in area.subWindowList():
                    if area.activeSubWindow() is not front:
                        area.setActiveSubWindow(front)
            except RuntimeError:
                pass  # (that one is closed too)
            except Exception as exc:
                warn("document tab in front: %s" % exc)

        subs[index].destroyed.connect(lambda *_: QtCore.QTimer.singleShot(0, back))

    def _close(self, index):
        try:
            bar = mdi_tabs()
            area = _area()
            if bar is None or area is None or not 0 <= index < bar.count():
                return
            log("document tab closed: %s" % self.tabText(index))
            self._keep_front(area, index)
            # the same as FreeCAD's own x: its tab bar asks the MDI area to close that window
            bar.tabCloseRequested.emit(index)
            QtCore.QTimer.singleShot(0, self.sync)
        except Exception as exc:
            warn("document tab close: %s" % exc)
