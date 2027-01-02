# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronics editors as tabs of their design ("Lamp Schematic", "Lamp PCB"), next to its 3D view.

    page = open_tab(obj, "Schematic", make)     make() -> the QWidget; the tab comes to the front if it is there already
    page_of(obj, "Schematic")                   the open one, or None
    in_front()                                  (obj, kind, page) of the tab in front, or None

Each is a real FreeCAD view of the design's document (MainWindow.addWindow), so everything goes as with a drawing's sheet: the
design is the active one while its tab is in front, Ctrl+Z and Save are the design's, closing the design closes its tabs, and closing the
last tab of a changed design asks first (versions_ui). A tab whose electronics design is deleted (or whose making is
undone) closes itself. A page may have closing() (called once, before it goes) and front(bool)."""

import FreeCAD as App
import FreeCADGui as Gui

from . import log, main_window, warn
from .compat import QtCore, QtWidgets
from .i18n import known_text, tfmt

PROPERTY = "fission180Electronics"  # on FreeCAD's view: "<document>|<object>|<kind>"
_open = {}  # (document name, object name, kind) -> _Tab
_state = {"area": None, "observer": None, "front": None}
LISTENERS = []  # functions (obj, kind, page) or (None, "", None): another tab is in front


def _valid(widget):
    from .electronics_canvas import _alive

    return widget is not None and _alive(widget)


class _Tab:
    """What MainWindow.addWindow asks for: widget() and `document`."""

    def __init__(self, obj, kind, page):
        self.document = Gui.getDocument(obj.Document.Name)
        self.key = (obj.Document.Name, obj.Name, kind)
        self.kind, self.page, self.sub = kind, page, None

    def widget(self):
        return self.page

    def onMsg(self, message):
        """FreeCAD's words to the view in front ("ViewFit", "CanPan"...)."""
        try:
            canvas = getattr(self.page, "canvas", None)
            if message == "ViewFit" and canvas is not None:
                canvas.fit()
                return True
            if message in ("Undo", "Redo"):  # (a tool first: a wire's last corner)
                if canvas is None or not canvas.tool.key("Ctrl+Z" if message == "Undo" else "Ctrl+Y"):
                    doc = self.document.Document
                    (doc.undo if message == "Undo" else doc.redo)()
                return True
            if message == "Save":
                from . import versions_ui

                versions_ui.save_design(self.document.Document)
                return True
            if message == "SaveAs":
                Gui.runCommand("Fission180_SaveAs")
                return True
        except Exception as exc:
            warn("electronics tab: %s" % exc)
        return False

    def onHasMsg(self, message):
        """What the program's commands ask before they are offered."""
        try:
            doc = self.document.Document
            if message == "Undo":
                return doc.UndoCount > 0 or self._half_done()
            if message == "Redo":
                return doc.RedoCount > 0
            return message in ("ViewFit", "Save", "SaveAs")
        except Exception:
            return False

    def _half_done(self):
        return bool(getattr(getattr(self.page, "canvas", None), "tool", None) and self.page.canvas.tool.half_done())


def _area():
    try:
        return main_window().findChild(QtWidgets.QMdiArea)
    except Exception:
        return None


def _title(obj, kind):
    return tfmt("{design} {editor}", design=obj.Label, editor=known_text(kind))


def page_of(obj, kind):
    tab = _open.get((obj.Document.Name, obj.Name, kind))
    if tab is None:
        return None
    if not _valid(tab.page):
        _forget(tab)
        return None
    return tab.page


def pages(doc=None):
    """[(obj, kind, page)] of the open tabs (of one document)."""
    found = []
    for tab in list(_open.values()):
        obj = _object(tab.key)
        if obj is not None and _valid(tab.page) and (doc is None or obj.Document is doc):
            found.append((obj, tab.kind, tab.page))
    return found


def count(doc):
    """How many tabs of the document are open."""
    return sum(1 for tab in _open.values() if tab.key[0] == doc.Name and _valid(tab.page))


def _object(key):
    try:
        return App.getDocument(key[0]).getObject(key[1])
    except Exception:
        return None


def open_tab(obj, kind, make, icon=None):
    """The tab `kind` of the electronics design `obj`, in front; `make()` builds its page the first time."""
    _watch()
    key = (obj.Document.Name, obj.Name, kind)
    if page_of(obj, kind) is None:
        page = make()
        page.setWindowTitle(_title(obj, kind) + "[*]")
        tab = _Tab(obj, kind, page)
        _open[key] = tab
        main_window().addWindow(tab)
        view = page.parentWidget()
        while view is not None and not isinstance(view.parentWidget(), QtWidgets.QMdiSubWindow):
            view = view.parentWidget()
        if view is None:
            raise RuntimeError("the tab has no window")  # no-tr
        tab.view, tab.sub = view, view.parentWidget()
        view.setProperty(PROPERTY, "|".join(key))
        view.windowTitleChanged.connect(lambda *_: QtCore.QTimer.singleShot(0, lambda: _name(tab)))
        if icon is not None:
            view.setWindowIcon(icon)
            tab.sub.setWindowIcon(icon)
        page.destroyed.connect(lambda *_: (_closing(tab), _forget(tab)))
        _name(tab)
        try:
            from . import versions_ui

            versions_ui._watch_closes()
        except Exception as exc:
            warn("electronics tab, close watch: %s" % exc)
        log("electronics: %s opened" % _title(obj, kind))
    tab = _open[key]
    _bring(tab)
    return tab.page


def _bring(tab):
    area = _area()
    if area is not None and tab.sub is not None and _valid(tab.sub):
        if tab.sub.isHidden():
            tab.sub.show()
        area.setActiveSubWindow(tab.sub)
    (getattr(tab.page, "canvas", None) or tab.page).setFocus()


def _name(tab):
    """The tab's title: the electronics design's name (FreeCAD gives a view the document's name when that is renamed)."""
    try:
        obj = _object(tab.key)
        if obj is None or not _valid(tab.view):
            return
        want = _title(obj, tab.kind) + "[*]"
        if tab.view.windowTitle() != want:
            tab.view.setWindowTitle(want)
        if tab.sub.windowTitle() != want:
            tab.sub.setWindowTitle(want)
    except RuntimeError:
        pass
    except Exception as exc:
        warn("electronics tab's name: %s" % exc)


def in_front():
    """(obj, kind, page) of the electronics tab in front, or None."""
    area = _area()
    sub = area.activeSubWindow() if area is not None else None
    if sub is None:
        return None
    for tab in list(_open.values()):
        if tab.sub is sub and _valid(tab.page):
            obj = _object(tab.key)
            return None if obj is None else (obj, tab.kind, tab.page)
    return None


def document_of(view):
    """The document of FreeCAD's view `view` when it is one of these tabs (versions_ui asks before the last one closes)."""
    try:
        text = view.property(PROPERTY)
        return App.getDocument(text.split("|")[0]) if text else None
    except Exception:
        return None


def close_tab(obj_or_key, kind=None):
    key = obj_or_key if kind is None else (obj_or_key.Document.Name, obj_or_key.Name, kind)
    tab = _open.get(key)
    if tab is None:
        return
    try:
        if _valid(tab.sub):
            tab.sub.close()
    except RuntimeError:
        pass


def _forget(tab):
    if _open.get(tab.key) is tab:
        del _open[tab.key]


# -- following the documents -----------------------------------------------------------------------------------
class _Observer:
    def slotDeletedObject(self, obj):
        try:
            name, inner = obj.Document.Name, obj.Name
            keys = [key for key in _open if key[:2] == (name, inner)]
            for key in keys:
                QtCore.QTimer.singleShot(0, lambda key=key: _close_orphan(key))
        except Exception as exc:
            warn("electronics tabs: %s" % exc)

    def slotUndoDocument(self, doc):
        try:
            for key in [key for key in _open if key[0] == doc.Name]:
                QtCore.QTimer.singleShot(0, lambda key=key: _close_orphan(key))
        except Exception as exc:
            warn("electronics tabs: %s" % exc)

    slotRedoDocument = slotUndoDocument

    slotChangedObjectProperties = ("Label",)

    def slotChangedObject(self, obj, prop):
        try:
            if prop == "Label":
                for key, tab in list(_open.items()):
                    if key[:2] == (obj.Document.Name, obj.Name):
                        _name(tab)
        except Exception as exc:
            warn("electronics tabs: %s" % exc)

    def slotDeletedDocument(self, doc):
        try:
            from . import electronics, electronics_probe

            name = doc.Name
            for key in [key for key in _open if key[0] == name]:
                tab = _open.pop(key)
                _closing(tab)
            electronics_probe.forget(name)
            for key in [key for key in electronics._CACHE if key[0] == name]:
                electronics._CACHE.pop(key, None)
        except Exception as exc:
            warn("electronics tabs: %s" % exc)


def _close_orphan(key):
    """Its electronics design is gone (unless an undo already brought it back)."""
    try:
        if key in _open and _object(key) is None:
            tab = _open[key]
            _closing(tab)
            close_tab(key)
            _forget(tab)
    except Exception as exc:
        warn("electronics tabs: %s" % exc)


def _closing(tab):
    closing = getattr(tab.page, "closing", None)
    if closing is not None and not getattr(tab, "closed", False):
        tab.closed = True
        try:
            closing()
        except RuntimeError:
            pass
        except Exception as exc:
            warn("electronics tab: %s" % exc)
        for window in QtWidgets.QApplication.topLevelWidgets():  # (its own windows go with it: OK there would change what is gone)
            try:
                if getattr(window, "editor", None) is tab.page:
                    window.leave()
            except Exception as exc:
                warn("electronics tab, a window of it: %s" % exc)


def _activated(sub):
    """Another tab is in front: the pages and whoever listens are told."""
    try:
        now = in_front()
        page = now[2] if now else None
        before = _state["front"]
        if before is page:
            return
        _state["front"] = page
        for one, front in ((before, False), (page, True)):
            tell = getattr(one, "front", None) if one is not None and _valid(one) else None
            if tell is not None:
                tell(front)
        for listener in list(LISTENERS):
            listener(*(now or (None, "", None)))
    except Exception as exc:
        warn("electronics tabs: %s" % exc)


def _watch():
    if _state["observer"] is None:
        _state["observer"] = _Observer()
        App.addDocumentObserver(_state["observer"])
    area = _area()
    if area is not None and _state["area"] is not area:
        area.subWindowActivated.connect(_activated)
        _state["area"] = area
    try:
        from . import electronics_ui

        electronics_ui._connect()  # (the ribbon follows the tab in front, whoever opened it)
    except Exception as exc:
        warn("electronics tabs, workspace: %s" % exc)
