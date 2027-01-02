# SPDX-License-Identifier: LGPL-2.1-or-later
"""A note on the sheet while FreeCAD works out the lines of a view for longer than a moment: what takes the time, how
long already, and what draws at once instead. FreeCAD does this beside the window, which can be used meanwhile; it has no
way to be stopped, so the note offers none."""

import time

import FreeCAD as App

from . import drawing, drawing_light, log
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr, trn

AFTER = 2.0  # seconds: shorter waits say nothing
NAME = "Fission180DrawingWait"
clock = time.monotonic  # (tests set their own)
_state = {"since": None, "doc": None}


def words(doc, seconds):
    """What the note says."""
    threads = 0
    for page in drawing.all_pages(doc):
        names = {s.Name for v in drawing.all_views(page) for s in getattr(v, "Source", []) or [] if drawing_light.is_copy(s)}
        threads = max(threads, len(names))
    text = tr("Working out the lines of this drawing, {seconds} s so far. You can go on meanwhile.", seconds="%d" % seconds)
    if threads:
        text += "\n" + trn(
            "What takes long: the modeled thread of a part. With Modeled off (double-click the Thread step) a thread is "
            "drawn at once, as thin lines.",
            "What takes long: the modeled threads of {n} parts. With Modeled off (double-click the Thread step) a thread is "
            "drawn at once, as thin lines.",
            threads,
        )  # fmt: skip
    return text


def look(doc_name, busy, viewport):
    """Asked again and again while a drawing is worked out (drawing_ui). viewport: the sheet's widget, or None."""
    try:
        if not busy:
            clear()
            return
        if _state["since"] is None or _state["doc"] != doc_name:
            clear()
            _state.update(since=clock(), doc=doc_name)
        seconds = clock() - _state["since"]
        doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
        if seconds < AFTER or doc is None or viewport is None or not viewport.isVisible():
            return
        note = viewport.findChild(QtWidgets.QLabel, NAME) or _make(viewport)
        text = words(doc, seconds)
        if note.text() != text:
            note.setText(text)
            note.adjustSize()
        note.move(12, viewport.height() - note.height() - 12)
        note.show()
        note.raise_()
        _state["note"] = note
    except Exception as exc:
        log("drawing's note: %s" % exc)


def _make(viewport):
    note = QtWidgets.QLabel(viewport)
    note.setObjectName(NAME)
    note.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
    look = QtWidgets.QToolTip.palette()
    note.setStyleSheet("background-color: %s; color: %s; border: 1px solid %s; padding: 6px;" % tuple(
        look.color(role).name() for role in (QtGui.QPalette.ToolTipBase, QtGui.QPalette.ToolTipText, QtGui.QPalette.ToolTipText)
    ))  # fmt: skip
    return note


def clear():
    note = _state.pop("note", None)
    _state.update(since=None, doc=None)
    try:
        if note is not None:
            note.hide()
            note.deleteLater()
    except Exception:
        pass  # (its sheet was closed)
