# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which texts are not translated? A run in the made-up language shows every translated text in brackets
("[Éxtrüdé··]"): what has none was not marked, or was glued together so that its translation got lost.

    FISSION180_UNSHOWN=/path/list.txt tools/fission180/run_tests.sh --language xx --scenario NAME

adds them, one per line and each only once: how it was found (set: given to a widget, seen: on the screen, set by
nobody of ours), where from (the last places in Fission 180's code), the scenario, the text. i18n_qt.py tells every plain
string that goes to Qt; the harness looks at the windows after every step."""

import os
import re
import sys

_known = set()  # (texts looked at in this run)
_written = set()  # (where from, the text)
_BRACKETS = re.compile(r"\[[^\[\]]*(?:·+\]|…)")  # (a text cut short ends in …)
_MARKUP = re.compile(r"<[^<>]*>|&\w+;|\b\w+_\w+\b|\[\*\]|https?://\S+|[\w.-]*[/\\][\w./\\ -]*|\S+\.\w{2,5}\b")
_WORD = re.compile(r"[^\W\d_]{3,}")
_NO_WORDS = {
    "mm", "Ctrl", "Shift", "Alt", "Enter", "Esc", "Fission", "FreeCAD", "Quest", "STEP", "STL", "DXF", "SVG", "PDF", "OBJ", "IGES",
    "Del", "Tab", "Space", "Home", "End", "min", "deg", "rpm", "MPa", "GPa", "kPa", "psi", "RGB",
}  # fmt: skip


def words(text):
    """The words of a text that stand outside the made-up language's brackets."""
    rest = text
    while _BRACKETS.search(rest):
        rest = _BRACKETS.sub(" ", rest)
    return [w for w in _WORD.findall(_MARKUP.sub(" ", rest)) if w not in _NO_WORDS]


def _named(text):
    """Is it what a person called something (a design, a body)?"""
    import FreeCAD as App

    text = re.sub(r" : \d+(\[\*\])?$|^\[\*\] | - FreeCAD [\d.]+$|\*$|  ●$", "", text.strip())  # (a window's title, a tab)
    for doc in App.listDocuments().values():
        if text in (doc.Label, doc.Name) or doc.getObjectsByLabel(text) or doc.getObject(text) is not None:
            return True
    return False


def _places():
    """The last three places in Fission 180's code, the nearest first."""
    found, frame = [], sys._getframe(2)
    while frame is not None and len(found) < 3:
        name = frame.f_code.co_filename.replace("\\", "/")
        if "/fission180/" in name and "/i18n" not in name:
            found.append("%s:%d" % (name.rsplit("/fission180/", 1)[1], frame.f_lineno))
        elif "/Fission180Tests/" in name and not found:
            return None  # (a test's own)
        frame = frame.f_back
    return found  # (none: FreeCAD's own Python, which FreeCAD translates itself)


def _write(how, places, text):
    path = os.environ.get("FISSION180_UNSHOWN")
    if not _written and os.path.exists(path):  # (by the runs before)
        with open(path, encoding="utf-8") as stream:
            for line in stream:
                parts = line.rstrip("\n").split("\t")
                _written.add((parts[1], parts[-1]))
    row = (" < ".join(places), repr(str(text)[:300]))
    if row not in _written:
        _written.add(row)
        with open(path, "a", encoding="utf-8") as stream:
            stream.write("\t".join((how, row[0], os.environ.get("FISSION180_SCENARIO", "-"), row[1])) + "\n")


def noticed(text, how="set"):
    try:
        if text in _known or not text:
            return
        _known.add(text)
        if not words(text) or _named(text):
            return
        places = _places() if how == "set" else ["FreeCAD or Qt"]
        if places:
            _write(how, places, text)
    except Exception as exc:
        print("[Fission 180] unshown: %s" % exc, flush=True)


def look():
    """Every text of the windows as they are now (what FreeCAD and Qt put there by themselves too)."""
    from PySide import QtCore, QtWidgets

    def of(widget):
        for name in ("text", "title", "windowTitle", "placeholderText", "toolTip", "suffix", "specialValueText", "description"):
            value = widget.property(name)
            if isinstance(value, str):
                yield value
        if isinstance(widget, QtWidgets.QTabBar):
            for i in range(widget.count()):
                yield QtWidgets.QTabBar.tabText.fission180_old(widget, i)
        elif isinstance(widget, QtWidgets.QAbstractItemView) and widget.model() is not None:
            yield from cells(widget.model(), QtCore.QModelIndex(), 0)
        for action in widget.actions() if isinstance(widget, QtWidgets.QMenu) else ():
            yield action.property("text")

    def cells(model, parent, depth):
        for row in range(min(model.rowCount(parent), 80)):
            for column in range(12):
                index = model.index(row, column, parent)
                if not index.isValid():
                    break
                value = index.data()
                if isinstance(value, str):
                    yield value
            if depth < 4:
                yield from cells(model, model.index(row, 0, parent), depth + 1)

    def freecads(widget):
        """In a toolbar of FreeCAD's (shown for a moment at the start)."""
        while widget is not None and not widget.isWindow():
            if widget.metaObject().className().startswith("Gui::ToolBar"):
                return True
            widget = widget.parentWidget()
        return False

    not_ours = (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QMenuBar)
    for window in QtWidgets.QApplication.topLevelWidgets():
        if window.isVisible():
            for widget in [window] + window.findChildren(QtWidgets.QWidget):
                if widget.isVisible() and not isinstance(widget, not_ours) and not freecads(widget):
                    for value in of(widget):
                        noticed(value, "seen")
