# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files dragged from the file manager onto the window: each opens as File > Open opens it (a
design, a STEP / IGES / SAT, a mesh or a Partdown file, a KiCad project or its folder: a tab each); what cannot be opened is said in one
message. FreeCAD's own drop asked for a "CodePage" and a "Module", and put a STEP file's parts
loose into the design in front. (What Fusion does with a file dropped on its canvas is not in
its public help: not confirmed.)"""

import os

from . import data_panel_core, log, warn
from .compat import QtCore, QtWidgets
from .ecad import files as electronics_files
from .i18n import tfmt, tjoin, tr

IMAGES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp")
# files that go into a design, not open as one: where
INTO = {ext: tr("INSERT > Canvas") for ext in IMAGES}
INTO.update(
    {".svg": tr("INSERT > Insert SVG"), ".dxf": tr("INSERT > Insert DXF"), ".dwg": tr("INSERT > Insert DXF")}
)
_state = {"filter": None, "area": None}


def paths_of(mime):
    """The files on this computer a drag brings (not web addresses, not folders)."""
    if mime is None or not mime.hasUrls():
        return []
    paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
    return [p for p in paths if p]


def why_not(path):
    """Why this file cannot be opened, before trying, or ""."""
    name = os.path.basename(path.rstrip("/\\"))
    from . import partdown_ui

    if partdown_ui.mine(path):  # (also a folder of them)
        return ""
    if os.path.isdir(path) and not path.rstrip("/\\").lower().endswith(".pretty"):
        return tr("{name} is a folder: drop the files in it.", name=name)
    ext = os.path.splitext(path)[1].lower()
    if ext in INTO:
        return tr("{file} goes into a design: open one, then {command}.", file=name, command=INTO[ext])
    from . import exchange_core

    try:
        exchange_core.file_kind(path)
    except exchange_core.ExchangeError as exc:
        return tfmt("{file}: {error}", file=name, error=str(exc))
    return ""


def open_all(paths):
    """Open the files one after the other; the ones that cannot be opened are said together."""
    from . import commands, exchange_ui

    refused = []
    try:
        wanted = []
        for path in electronics_files.one_each([electronics_files.project_in(p) or p for p in paths]):
            why = why_not(path)
            refused.append(why) if why else wanted.append(path)
        if wanted and not commands.finish_open_dialog():
            return
        for path in wanted:
            why = exchange_ui.try_open(path)
            if why:
                refused.append(why)
    except Exception as exc:
        warn("dropped files: %s" % exc)
        refused.append(tr("The files could not be opened: {error}", error=str(exc)))
    if refused:
        more = [tr("... and {count} more.", count=len(refused) - 4)] if len(refused) > 4 else []
        commands.tell(tjoin("\n", refused[:4] + more))


class _DropFilter(QtCore.QObject):
    def eventFilter(self, _widget, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove, QtCore.QEvent.Drop):
                return False
            mime = event.mimeData()
            paths = paths_of(mime)
            if not paths or mime.hasFormat(data_panel_core.MIME):  # (a card: data_panel_ui's)
                return False
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            if kind == QtCore.QEvent.Drop:
                log("%d file(s) dropped on the window" % len(paths))
                # (after the drop: the file manager waits for its end, and opening may ask)
                QtCore.QTimer.singleShot(0, lambda: open_all(paths))
            return True
        except Exception as exc:
            warn("dropped files: %s" % exc)
            return False


def _targets():
    """The widgets of FreeCAD that take a drop themselves: its window, each design's tab and the
    picture in it (which takes it first)."""
    import FreeCADGui as Gui

    from . import marking_menu

    main = Gui.getMainWindow()
    area = main.findChild(QtWidgets.QMdiArea)
    tabs = [sub.widget() for sub in area.subWindowList()] if area is not None else []
    return [main] + [w for w in tabs if w is not None and w.acceptDrops()] + marking_menu._view_widgets()


def _install(*_):
    if _state["filter"] is None:
        return
    try:
        for widget in _targets():
            widget.installEventFilter(_state["filter"])  # (again: only moved to the front)
    except RuntimeError:
        pass  # (the view of a design that is being closed)
    except Exception as exc:
        warn("dropped files: %s" % exc)


def enable():
    import FreeCADGui as Gui

    if _state["filter"] is None:
        _state["filter"] = _DropFilter(Gui.getMainWindow())
    _install()
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    if area is not None and _state["area"] is None:
        area.subWindowActivated.connect(_install)
        _state["area"] = area


def disable():
    watcher, area = _state["filter"], _state["area"]
    _state.update(filter=None, area=None)
    try:
        if area is not None:
            area.subWindowActivated.disconnect(_install)
        if watcher is not None:
            for widget in _targets():
                widget.removeEventFilter(watcher)
            watcher.deleteLater()
    except Exception as exc:
        warn("dropped files: %s" % exc)
