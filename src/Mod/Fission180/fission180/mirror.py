# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window from right to left (Arabic; FISSION180_LANGUAGE=xr for tests): docs/fission180/languages.md.

Qt turns layouts, menus, tabs, lists and the text of a painter round by itself. Here is the rest, for code that says
where something is: each of these gives back exactly what it was handed in a window that runs from left to right.

    rect(widget, rect)        a part of a widget that paints itself, from the other side
    point(widget, at)         where a click was, as if in a window from left to right
    across(width, x, w)       the same for a plain x of something w wide
    side(area)                the dock area or the edge a panel belongs to
    below(button, menu)       where the menu of a button opens
    keep(widget)              this one stays from left to right: a number axis, a program's text, a video's times
    ui_icon_path              asks picture(): the pictures with a direction (undo, a step back)

install() (i18n_qt, only from right to left) teaches Qt two more things: margins and style sheets with a left and a right
side, and texts that keep their numbers, names and paths in order (i18n_bidi.py).

Not turned round, ever: the 3D view and what lies on it at the design's own places, the ViewCube, sketches, drawings,
graphs, code, G-code."""

import os
import re

from . import i18n_bidi as bidi
from .i18n import Text, pair, right_to_left

# no-tr: begin (names of Qt's functions and of icons)
# the icons whose picture has a direction of reading (pictures of a part or a tool have none)
TURNED = frozenset("qa_undo qa_redo tl_start tl_prev tl_play tl_next tl_end".split())
_state = {"on": False}


def on(widget=None):
    """This widget (without one: the window) runs from right to left."""
    if not right_to_left():
        return False
    return widget is None or widget.isRightToLeft()


# -- places ----------------------------------------------------------------------------------------
def across(width, x, w=0):
    """The left edge of something `w` wide that is `x` from the leading side of a room `width` wide."""
    return width - x - w if on() else x


def rect(widget, inner, outer=None):
    """`inner` (QRect or QRectF, given from left to right) where it is in this widget, or in `outer`."""
    if not on(widget):
        return inner
    room = outer if outer is not None else widget.rect()
    left = 2 * room.x() + room.width() - inner.x() - inner.width()
    return type(inner)(left, inner.y(), inner.width(), inner.height())


def point(widget, at, outer=None):
    """A place in the widget (a click) as if it ran from left to right."""
    if not on(widget):
        return at
    room = outer if outer is not None else widget.rect()
    return type(at)(2 * room.x() + room.width() - 1 - at.x(), at.y())


def side(area):
    """Left for Right and the other way round: Qt.LeftDockWidgetArea, Qt.AlignLeft, Qt.LeftEdge."""
    if not on():
        return area
    turned = {"Left": "Right", "Right": "Left"}
    name = re.sub("Left|Right", lambda m: turned[m.group()], area.name)
    return getattr(type(area), name)


def in_order(first, second):
    """Two things that stand side by side from the leading side on: from left to right as Qt wants them."""
    return (second, first) if on() else (first, second)


def below(button, menu=None, at=None):
    """The point a button's menu opens at: under it, from its leading edge on."""
    from .compat import QtCore

    y = button.height() if at is None else at
    if not on(button) or menu is None:
        return button.mapToGlobal(QtCore.QPoint(0, y))
    return button.mapToGlobal(QtCore.QPoint(button.width() - menu.sizeHint().width(), y))


def keep(widget):
    """This widget (and what is made in it) stays from left to right. Gives it back."""
    if right_to_left():
        from .compat import QtCore

        widget.setLayoutDirection(QtCore.Qt.LeftToRight)
    return widget


def docks_changed_sides():
    """True once after the window changed its direction since the last start: FreeCAD puts its panels back where they
    were, which is the other side now."""
    import FreeCAD

    group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180")
    if group.GetBool("RightToLeftLayout", False) == on():
        return False
    group.SetBool("RightToLeftLayout", True) if on() else group.RemBool("RightToLeftLayout")
    return True


# -- pictures --------------------------------------------------------------------------------------
_SVG = re.compile(r"(<svg\b[^>]*>)(.*)(</svg>)", re.S)
_VIEW = re.compile(r'viewBox="\s*([-\d.]+)[\s,]+[-\d.]+[\s,]+([\d.]+)')
_WIDTH = re.compile(r'\bwidth="([\d.]+)')


def turned_svg(text):
    """An SVG's text as seen in a mirror."""
    whole = _SVG.search(text)
    if whole is None:
        return text
    head = whole.group(1)
    view, width = _VIEW.search(head), _WIDTH.search(head)
    if view is None and width is None:
        return text
    total = 2 * float(view.group(1)) + float(view.group(2)) if view else float(width.group(1))
    inside = '<g transform="translate(%g 0) scale(-1 1)">%s</g>' % (total, whole.group(2))
    return text[: whole.start(2)] + inside + text[whole.end(2) :]


def picture(name, path):
    """The file of an icon: in a window from right to left a mirrored copy, for those with a direction."""
    if name not in TURNED or not on() or not path.endswith(".svg"):
        return path
    try:
        import zlib

        import FreeCAD

        with open(path, encoding="utf-8") as stream:
            text = turned_svg(stream.read())
        folder = os.path.join(FreeCAD.getUserAppDataDir(), "Fission180", "icons-mirrored")
        target = os.path.join(folder, "%s-%08x.svg" % (name, zlib.crc32(text.encode("utf-8"))))
        if not os.path.isfile(target):
            os.makedirs(folder, exist_ok=True)
            with open(target + ".new", "w", encoding="utf-8") as stream:
                stream.write(text)
            os.replace(target + ".new", target)
        return target
    except Exception:
        return path


# -- style sheets ----------------------------------------------------------------------------------
_SIDES = re.compile(r"\b((?:padding|margin|border)-)(left|right)\b")
_CORNERS = re.compile(r"\b(border-(?:top|bottom)-)(left|right)(-radius)\b")
_FOUR = re.compile(r"\b((?:padding|margin|border-width)\s*:\s*)(\S+)(\s+)([^\s;}]+)(\s+)([^\s;}]+)(\s+)([^\s;}]+)(\s*[;}]|\s*$)")
_OTHER = {"left": "right", "right": "left"}


def sheet(text):
    """A style sheet whose left and right sides are changed over (alignments: Qt does those itself)."""
    if not text or ("left" not in text and "right" not in text and not _FOUR.search(text)):
        return text
    text = _CORNERS.sub(lambda m: m.group(1) + _OTHER[m.group(2)] + m.group(3), text)
    text = _SIDES.sub(lambda m: m.group(1) + _OTHER[m.group(2)], text)
    return _FOUR.sub(lambda m: "".join(m.group(i) for i in (1, 2, 3, 8, 5, 6, 7, 4, 9)), text)


# -- what Qt is taught -----------------------------------------------------------------------------
_LABELS = "setText setHtml append setToolTip setInformativeText showText"  # (they choose the side by the text)
_NOT_ON_THE_SCREEN = set(
    "setWindowTitle setAccessibleName setAccessibleDescription setSuffix setPrefix setSpecialValueText setFormat "
    "setNameFilter setNameFilters setTextValue setEditText insert insertPlainText insertHtml insertText setMarkdown "
    "setDetailedText addText".split()
)
_TYPED_IN = ("QLineEdit", "QPlainTextEdit")
_MEASURING = ("QFontMetrics", "QFontMetricsF", "QTextLayout", "QTextCursor", "QTextDocument", "QPainterPath", "QStyle",
              "QStaticText", "QFileDialog", "QWindow", "QStylePainter")


def turned(value, label=False):
    """A text (or a list of them) with its numbers, names and paths in order; its English stays what it was."""
    if isinstance(value, Text):
        now = value.shown
        text = bidi.ordered(now, label)
        return value if text == now else pair(value.english, text)
    if isinstance(value, str):
        text = bidi.ordered(value, label)
        return value if text == value else pair(value, text)
    if type(value) in (list, tuple) and value and any(isinstance(v, str) for v in value):
        return type(value)(turned(v, label) for v in value)
    return value


def bare(value):
    """A text for a box that people type in: without the signs."""
    if isinstance(value, Text):
        text = bidi.plain(value.shown)
        return value if text == value.shown else pair(value.english, text)
    return value


def _wrap(cls, name, change):
    old = getattr(cls, name)

    def method(self, *args, **kwargs):
        try:
            args = [change(self, a) for a in args]
            kwargs = {k: change(self, v) for k, v in kwargs.items()} if kwargs else kwargs
        except Exception as exc:
            _warn("a text from right to left", exc)
        return old(self, *args, **kwargs)

    method.__name__ = name
    method.fission180_old = old
    setattr(cls, name, method)


def _wrap_alone(cls, name, change):
    old = getattr(cls, name)

    def function(*args, **kwargs):
        return old(*[change(a) for a in args], **{k: change(v) for k, v in kwargs.items()})

    function.fission180_old = old
    setattr(cls, name, staticmethod(function))


def _warn(what, exc):
    from . import warn

    warn("%s: %s" % (what, exc))


def _label(_self, value):
    return turned(value, True) if isinstance(value, (str, list, tuple)) else value


def _entry(_self, value):
    return turned(value) if isinstance(value, (str, list, tuple)) else value


def _typed(_self, value):
    return bare(value) if isinstance(value, Text) else value


def _page(self, value):
    """A box with formatted text: read (a report) or written in."""
    if not isinstance(value, str):
        return value
    return turned(value, True) if self.isReadOnly() else bare(value)


def _chosen(self, value):
    return (bare(value) if self.isEditable() else turned(value)) if isinstance(value, (str, list, tuple)) else value


def install():
    """After i18n_qt has taught Qt the texts: what comes here goes on to it."""
    if _state["on"] or not right_to_left():
        return
    from . import i18n_qt
    from .compat import QtCore, QtGui, QtWidgets

    modules = {"QtWidgets": QtWidgets, "QtGui": QtGui}

    def change_for(class_name, name):
        if name in _NOT_ON_THE_SCREEN or class_name in _TYPED_IN and name != "setPlaceholderText":
            return _typed
        if class_name in ("QTextEdit", "QTextBrowser"):
            return _page
        if name == "setToolTip" or class_name in ("QLabel", "QMessageBox") and name in _LABELS or class_name == "QFormLayout":
            return _label
        return _entry

    for module, classes in i18n_qt.TAKES.items():
        for class_name, names in classes.items():
            cls = getattr(modules[module], class_name, None)
            if cls is None or class_name in _MEASURING or class_name in ("QPainter", "QComboBox"):
                continue
            for name in names.split():
                if hasattr(cls, name):
                    _wrap(cls, name, change_for(class_name, name))
    for cls, names, change in (
        (QtWidgets.QListWidget, "addItem addItems insertItem insertItems", _entry),
        (QtWidgets.QComboBox, "addItem addItems insertItem insertItems setItemText", _chosen),
        (QtWidgets.QTreeWidget, "setHeaderLabel setHeaderLabels", _entry),
        (QtWidgets.QTableWidget, "setHorizontalHeaderLabels setVerticalHeaderLabels", _entry),
        (QtWidgets.QMenu, "addAction addMenu insertMenu", _entry),
        (QtWidgets.QToolBar, "addAction", _entry),
    ):
        for name in names.split():
            if not (cls is QtWidgets.QTreeWidget or cls is QtWidgets.QTableWidget) or "Header" in name:
                _wrap(cls, name, change)
    for module, names in i18n_qt.MADE_WITH.items():
        for class_name in names.split():
            cls = getattr(modules[module], class_name, None)
            if cls is None or class_name in _MEASURING or class_name == "QInputDialog":
                continue
            if class_name in _TYPED_IN + ("QTextEdit", "QTextBrowser", "QDockWidget", "QToolBar"):
                change = _typed
            else:
                change = _label if class_name in ("QLabel", "QMessageBox") else _entry
            _wrap(cls, "__init__", change)
    for name in "about critical information question warning".split():
        _wrap_alone(QtWidgets.QMessageBox, name, lambda v: turned(v, True))
    for cls in (QtWidgets.QToolTip, QtWidgets.QWhatsThis):
        _wrap_alone(cls, "showText", lambda v: turned(v, True) if isinstance(v, str) else v)
    for name in "getOpenFileName getOpenFileNames getSaveFileName getExistingDirectory".split():
        _wrap_alone(QtWidgets.QFileDialog, name, bare)
    for name in "getText getMultiLineText getInt getDouble getItem".split():
        _wrap_alone(QtWidgets.QInputDialog, name, bare)
    _painter(QtCore, QtGui)
    _boxes(QtWidgets)
    _sides(QtWidgets)
    _state["on"] = True


def _painter(QtCore, QtGui):
    old, right = QtGui.QPainter.drawText, QtCore.Qt.RightToLeft

    def drawText(self, *args):
        try:
            texts = [i for i, a in enumerate(args) if isinstance(a, str)]
            for i in texts:
                said = args[i].shown if isinstance(args[i], Text) else args[i]
                if self.layoutDirection() == right or bidi.runs_right(said):
                    args = args[:i] + (bidi.ordered(str.__str__(said)),) + args[i + 1 :]
        except Exception as exc:
            _warn("a painted text from right to left", exc)
        return old(self, *args)

    drawText.fission180_old = old
    QtGui.QPainter.drawText = drawText


def _boxes(QtWidgets):
    """What people typed next to a text of ours comes without the signs, wherever they came from (a copied text)."""
    for cls, name in (
        (QtWidgets.QLineEdit, "text"),
        (QtWidgets.QComboBox, "currentText"),
        (QtWidgets.QTreeWidgetItem, "text"),
        (QtWidgets.QTableWidgetItem, "text"),
        (QtWidgets.QListWidgetItem, "text"),
        (QtWidgets.QTextEdit, "toPlainText"),
        (QtWidgets.QPlainTextEdit, "toPlainText"),
    ):
        old = getattr(cls, name)

        def method(self, *args, _old=old):
            now = _old(self, *args)
            return now if isinstance(now, Text) or not bidi.SIGNS.search(now) else bidi.plain(now)

        method.__name__ = name
        method.fission180_old = old
        setattr(cls, name, method)


def _turns(thing):
    """Not what is kept from left to right."""
    if not hasattr(thing, "isRightToLeft"):  # (a layout: its widget; the application)
        thing = thing.parentWidget() if hasattr(thing, "parentWidget") else None
    return thing is None or thing.isRightToLeft()


def _sides(QtWidgets):
    """setContentsMargins(left, top, right, bottom) and setStyleSheet("... padding-left: 4px")."""
    for cls in (QtWidgets.QLayout, QtWidgets.QWidget):
        margins = cls.setContentsMargins

        def setContentsMargins(self, *args, _old=margins):
            if len(args) == 4 and _turns(self):
                args = (args[2], args[1], args[0], args[3])
            return _old(self, *args)

        setContentsMargins.fission180_old = margins
        cls.setContentsMargins = setContentsMargins
    for cls in (QtWidgets.QWidget, QtWidgets.QApplication):
        put, get = cls.setStyleSheet, cls.styleSheet

        def setStyleSheet(self, text, _old=put):
            other = sheet(text) if _turns(self) else text
            if other != text:
                self.setProperty("fission180Sheet", [text, other])
            return _old(self, other)

        def styleSheet(self, _old=get):
            now, said = _old(self), self.property("fission180Sheet")
            return said[0] if said and said[1] == now else now

        setStyleSheet.fission180_old, styleSheet.fission180_old = put, get
        cls.setStyleSheet, cls.styleSheet = setStyleSheet, styleSheet
# no-tr: end
