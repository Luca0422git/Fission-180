# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which texts on the screen have not enough room, and which characters no font can draw: measured, not looked at
(language_walk.py, tools/fission180/language_pictures.sh).

    listen()            from now on texts painted by our own code are measured as they are painted
    rows(windows)       [{kind, widget, text, english, missing, unit, tip}] of everything visible in these windows
    tofu(windows)       {text: the characters no font here has}

A text's need comes from its widget's real font (QFontMetrics), its room from the widget's own contents: the style's
rectangle for a button's, a box's or a header's text. `missing` is in pixels, more than TOLERANCE."""

import os
import re
import sys

from PySide import QtCore, QtGui, QtWidgets

from fission180 import language_fonts as fonts

TOLERANCE = 1
_state = {"painted": {}, "english": {}, "on": False, "glyphs": {}, "families": {}}
Style = QtWidgets.QStyle
_ENTITY = re.compile(r"<[a-zA-Z/][^>]*>|&[a-z]+;")


# -- a text's English --------------------------------------------------------------------------------------------
def english(text):
    """The English of a text as it is shown, "" when it is none of ours (or the window is in English)."""
    text = str.__str__(text)
    known = _state["english"]
    for one in (text, text.replace("&&", "&"), text.replace("&", ""), text.rstrip(" ▾"), text.split("\t")[0], text.strip()):
        if one in known:
            return known[one]
    return ""


def listen():
    """Remember the English of every translation shown, and measure what our own code paints."""
    if _state["on"]:
        return
    _state["on"] = True
    from fission180 import i18n

    def shown(self):
        now = self._show()
        _state["english"][str.__str__(now)] = str.__str__(self)[:]
        return now

    i18n.Text.shown = property(shown)
    _painting(QtGui.QPainter)
    for cls in (QtGui.QFontMetrics, QtGui.QFontMetricsF):
        _shortening(cls)


def _where():
    """file:function of the code of ours that paints or shortens a text."""
    frame = sys._getframe(2)
    while frame is not None:
        name = frame.f_code.co_filename.replace(os.sep, "/")
        if "/fission180/" in name and not name.endswith(("i18n_qt.py", "i18n.py", "shown_names.py")):
            return "%s:%d %s" % (name.rsplit("/fission180/", 1)[1], frame.f_lineno, frame.f_code.co_name)
        if "/Fission180Tests/" in name:
            return ""
        frame = frame.f_back
    return ""


def _note(kind, text, missing, height=0):
    where = _where()
    if where:
        text = str.__str__(text)
        _state["painted"][(kind, where, text)] = _row(kind, where, text, missing, height)


def _painting(cls):
    old = cls.drawText

    def drawText(self, *args):
        try:
            _painted(self, args)
        except Exception as exc:
            print("[Fission 180] text room: a painted text: %s" % exc, flush=True)
        return old(self, *args)

    cls.drawText = drawText


def _painted(painter, args):
    from fission180.i18n import shown

    text = next((shown(a) for a in args if isinstance(a, str)), "")
    if not text.strip():
        return
    box = next((a for a in args if isinstance(a, (QtCore.QRect, QtCore.QRectF))), None)
    if box is None and len(args) >= 6:  # (x, y, w, h, flags, text)
        box = QtCore.QRectF(*args[:4])
    flags = next((_number(a) for a in args[1:] if not isinstance(a, (str, float, QtGui.QTextOption)) and _number(a) is not None), 0)
    if len(args) >= 6:
        flags = _number(args[4]) or 0
    option = next((a for a in args if isinstance(a, QtGui.QTextOption)), None)
    if option is not None and option.wrapMode() != QtGui.QTextOption.NoWrap:
        flags |= _number(QtCore.Qt.TextWordWrap)
    metrics = QtGui.QFontMetricsF(painter.font(), painter.device())
    squeezed = painter.transform().m11() / max(painter.transform().m22(), 1e-6)
    if box is None:
        _note("painted", text, 0)
        return
    if 0 < squeezed < 0.8:  # (drawn narrower than it is high to make it fit: hard to read below this)
        _note("squeezed", text, metrics.horizontalAdvance(text) * (1 - squeezed))
        return
    plain = text.replace("&", "") if flags & _number(QtCore.Qt.TextShowMnemonic) else text
    if flags & _number(QtCore.Qt.TextWordWrap):
        need = metrics.boundingRect(QtCore.QRectF(0, 0, box.width(), 1e6), flags & 0xFFFF, plain)
        _note("painted", text, need.width() - box.width(), need.height() - box.height())
    else:
        lines = plain.split("\n")
        high = metrics.lineSpacing() * (len(lines) - 1) + metrics.ascent() if len(lines) > 1 else 0
        _note("painted", text, max(metrics.horizontalAdvance(one) for one in lines) - box.width(), high - box.height())


def _number(flag):
    try:
        return int(getattr(flag, "value", flag))
    except (TypeError, ValueError):
        return None


def _shortening(cls):
    old = cls.elidedText

    def elidedText(self, text, *args):
        short = old(self, text, *args)
        from fission180.i18n import shown

        whole = shown(text)
        if short != whole:
            _note("shortened", whole, self.horizontalAdvance(whole) - args[1])
        return short

    cls.elidedText = elidedText


# -- what a widget's own text needs ------------------------------------------------------------------------------
def _row(kind, widget, text, missing, height=0, tip=False):
    line = 6  # (a line's leading, a descender's pixel: no letter is lost)
    down = height > line and height > missing
    return {
        "kind": kind,
        "widget": widget,
        "text": str.__str__(text),
        "english": english(text),
        "missing": int(round(height if down else missing)) if down or missing > TOLERANCE else 0,
        "unit": "high" if down else "wide",
        "tip": bool(tip),
    }


def name_of(widget):
    """A widget a programmer can find: its class, its name, the named things or classes of ours it is in."""
    parts, at = [], widget
    while at is not None and len(parts) < 3:
        name, kind = at.objectName(), type(at).__name__
        if at is widget or (name and not name.startswith("qt_")) or type(at).__module__.startswith("fission180"):
            parts.append(kind + ("#" + name if name else ""))
        at = at.parentWidget()
    return " in ".join(parts)


def _wide(metrics, text):
    return max([metrics.horizontalAdvance(line) for line in text.split("\n")] or [0])


def _label(w):
    text = w.text()
    if not text or not w.pixmap().isNull():
        return None
    text = getattr(text, "shown", text)
    room = w.contentsRect().adjusted(w.margin(), w.margin(), -w.margin(), -w.margin())
    metrics = w.fontMetrics()
    rich = w.textFormat() == QtCore.Qt.RichText or (
        w.textFormat() == QtCore.Qt.AutoText and QtGui.Qt.mightBeRichText(text)
    )
    if rich:
        page = QtGui.QTextDocument()
        page.setDocumentMargin(0)
        page.setDefaultFont(w.font())
        page.setHtml(text)
        if w.wordWrap():
            page.setTextWidth(room.width())
        return text, page.idealWidth() - room.width(), page.size().height() - room.height()
    if w.wordWrap():
        need = metrics.boundingRect(QtCore.QRect(0, 0, room.width(), 100000), int(QtCore.Qt.TextWordWrap), text)
        return text, need.width() - room.width(), need.height() - room.height()
    lines = text.count("\n") + 1
    return text, _wide(metrics, text) - room.width(), lines * metrics.lineSpacing() - room.height()


def _button(w):
    text = w.text()
    text = getattr(text, "shown", text)
    if not text:
        return None
    plain = text.replace("&&", "\0").replace("&", "").replace("\0", "&")
    need = _wide(w.fontMetrics(), plain)
    icon = 0 if w.icon().isNull() else w.iconSize().width() + 4
    if isinstance(w, QtWidgets.QToolButton):
        if type(w).__name__ == "_GroupLabel" or (icon and w.toolButtonStyle() == QtCore.Qt.ToolButtonIconOnly):
            return None  # (paints its name itself; shows none)
        # what the style sheet puts round the text is what the button asks for beyond it
        around = QtWidgets.QToolButton.sizeHint(w).width() - need - 2 * w.fontMetrics().horizontalAdvance(" ")
        return text, need + max(0, min(around, 40 + icon)) - w.width(), 0
    if isinstance(w, (QtWidgets.QCheckBox, QtWidgets.QRadioButton)):
        option = QtWidgets.QStyleOptionButton()
        w.initStyleOption(option)
        part = Style.SE_CheckBoxContents if isinstance(w, QtWidgets.QCheckBox) else Style.SE_RadioButtonContents
        return text, need + icon - w.style().subElementRect(part, option, w).width(), 0
    if isinstance(w, QtWidgets.QPushButton):
        option = QtWidgets.QStyleOptionButton()
        w.initStyleOption(option)
        room = w.style().subElementRect(Style.SE_PushButtonContents, option, w)
        return text, need + icon - room.width(), 0
    return text, need + icon - w.width(), 0


def _box(w):
    """A combo box: what it shows, and its list (as wide as the box, unless its view was told to be wider)."""
    option = QtWidgets.QStyleOptionComboBox()
    w.initStyleOption(option)
    field = w.style().subControlRect(Style.CC_ComboBox, option, Style.SC_ComboBoxEditField, w).width()
    metrics = w.fontMetrics()
    texts = [str.__str__(getattr(w.itemText(i), "shown", w.itemText(i))) for i in range(w.count())]
    icons = [0 if w.itemIcon(i).isNull() else w.iconSize().width() + 4 for i in range(w.count())]
    now = w.currentIndex()
    found = []
    text = texts[now] if 0 <= now < len(texts) else ""
    if text:
        found.append(("combo box", text, metrics.horizontalAdvance(text) + icons[now] - field))
    around = 12 + (18 if w.count() > w.maxVisibleItems() else 0)
    from fission180 import wide_lists

    room = max(w.width(), w.view().minimumWidth(), wide_lists.width(w)) - around
    for i, text in enumerate(texts):
        need = metrics.horizontalAdvance(text) + icons[i]
        if i != now or not found or need - room > found[0][2]:
            found.append(("combo box list", text, need - room))
    return found


def _tabs(w):
    found = []
    for i in range(w.count()):
        text = w.tabText(i)
        if not text or not w.isTabVisible(i) or not w.tabRect(i).intersects(w.rect()):
            continue
        text = str.__str__(getattr(text, "shown", text))
        option = QtWidgets.QStyleOptionTab()
        w.initStyleOption(option, i)
        room = w.style().subElementRect(Style.SE_TabBarTabText, option, w).width()
        found.append(("tab", text, w.fontMetrics().horizontalAdvance(text.replace("&", "")) - room, w.tabToolTip(i)))
    return found


def _header(w):
    found, model = [], w.model()
    if model is None or w.orientation() != QtCore.Qt.Horizontal:
        return found
    for i in range(w.count()):
        text = model.headerData(i, QtCore.Qt.Horizontal)
        if text and not w.isSectionHidden(i):
            need = w.sectionSizeFromContents(i).width()
            tip = model.headerData(i, QtCore.Qt.Horizontal, QtCore.Qt.ToolTipRole)
            found.append(("header", str(getattr(text, "shown", text)), need - w.sectionSize(i), tip))
    return found


def _view(w, limit=300):
    """A list, a tree or a table: its rows in sight."""
    found, seen = [], set()
    model = w.model()
    if model is None or not w.viewport().isVisible():
        return found
    high, wide = w.viewport().height(), w.viewport().width()
    y = 2
    while y < high and len(found) < limit:
        first = w.indexAt(QtCore.QPoint(4 if not w.isRightToLeft() else wide - 4, y))
        first = first if first.isValid() else w.indexAt(QtCore.QPoint(wide // 2, y))
        if not first.isValid():
            y += 12
            continue
        columns = 1 if isinstance(w, QtWidgets.QListView) else model.columnCount(first.parent())
        for column in range(columns):
            index = first.sibling(first.row(), column)
            key = (index.row(), index.column(), index.internalId())
            text = index.data()
            if key in seen or not isinstance(text, str) or not text or w.indexWidget(index) is not None:
                continue
            seen.add(key)
            place = w.visualRect(index)
            if place.width() <= 0:
                continue
            need = w.sizeHintForIndex(index)
            wraps = getattr(w, "wordWrap", lambda: False)()
            missing = 0 if wraps else need.width() - place.width()
            found.append(("row", text, missing, index.data(QtCore.Qt.ToolTipRole)))
        y = max(y + 8, w.visualRect(first).bottom() + 3)
    return found


def _field(w):
    """A box to type in: what it says while it is empty, or the words it only shows."""
    text = w.placeholderText() if not w.text() else (w.text() if w.isReadOnly() else "")
    if not text or isinstance(w.parentWidget(), QtWidgets.QAbstractSpinBox):
        return None
    text = getattr(text, "shown", text)
    option = QtWidgets.QStyleOptionFrame()
    w.initStyleOption(option)
    room = w.style().subElementRect(Style.SE_LineEditContents, option, w).width() - 4
    margins = w.textMargins()
    return text, w.fontMetrics().horizontalAdvance(text) - room + margins.left() + margins.right(), 0


def _spin(w):
    if not w.specialValueText() or QtWidgets.QAbstractSpinBox.text(w) != w.specialValueText():
        words = w.prefix() + w.suffix()
        if not words.strip():
            return None
    edit = w.lineEdit()
    return w.text(), edit.fontMetrics().horizontalAdvance(w.text()) - edit.contentsRect().width() + 4, 0


def _group(w):
    option = QtWidgets.QStyleOptionGroupBox()
    w.initStyleOption(option)
    text = getattr(w.title(), "shown", w.title())
    room = w.style().subControlRect(Style.CC_GroupBox, option, Style.SC_GroupBoxLabel, w)
    return (text, w.fontMetrics().horizontalAdvance(text.replace("&", "")) - min(room.width() + 2, w.width()), 0) if text else None


def _dock(w):
    if w.titleBarWidget() is not None or w.isFloating():
        return None
    option = QtWidgets.QStyleOptionDockWidget()
    w.initStyleOption(option)
    room = w.style().subElementRect(Style.SE_DockWidgetTitleBarText, option, w).width()
    text = getattr(w.windowTitle(), "shown", w.windowTitle())
    return (text, w.fontMetrics().horizontalAdvance(text) - room, 0) if text else None


SINGLE = (
    (QtWidgets.QLabel, "label", _label),
    (QtWidgets.QAbstractButton, "button", _button),
    (QtWidgets.QLineEdit, "box to type in", _field),
    (QtWidgets.QSpinBox, "number", _spin),
    (QtWidgets.QDoubleSpinBox, "number", _spin),
    (QtWidgets.QGroupBox, "group's title", _group),
    (QtWidgets.QDockWidget, "panel's title", _dock),
)
MANY = (
    (QtWidgets.QComboBox, _box),
    (QtWidgets.QTabBar, _tabs),
    (QtWidgets.QHeaderView, _header),
    (QtWidgets.QAbstractItemView, _view),
)


def _outside(w):
    """How many pixels of `w` lie outside the things it is in (that cannot be scrolled there): (wide, high)."""
    left, right, top, bottom = 0, 0, 0, 0
    at, child = w.parentWidget(), w
    size = QtWidgets.QWidget.size  # (a panel of ours may call a field of its own "width")
    place = QtCore.QRect(QtWidgets.QWidget.pos(w), size(w))
    while at is not None and not child.isWindow():
        area = at.parentWidget()
        if isinstance(area, QtWidgets.QAbstractScrollArea) and area.viewport() is at:
            return (max(left, right), max(top, bottom))
        left, right = max(left, -place.left()), max(right, place.right() - size(at).width() + 1)
        top, bottom = max(top, -place.top()), max(bottom, place.bottom() - size(at).height() + 1)
        place.translate(QtWidgets.QWidget.pos(at))
        child, at = at, at.parentWidget()
    return (max(left, right), max(top, bottom))


def _seen(window):
    for w in [window] + window.findChildren(QtWidgets.QWidget):
        try:
            size = QtWidgets.QWidget.size(w)
            if QtWidgets.QWidget.isVisible(w) and size.width() > 1 and size.height() > 1:
                yield w
        except RuntimeError:
            continue


def rows(windows):
    """Every text in sight in these windows (missing: 0 when it has its room), and those painted since the last call."""
    found = []
    for window in windows:
        found += _past_the_window(window)
        for w in _seen(window):
            try:
                found += _of(w)
            except (RuntimeError, TypeError, AttributeError) as exc:
                print("[Fission 180] text room: %s: %s" % (type(w).__name__, exc), flush=True)
    found += _state["painted"].values()
    _state["painted"] = {}
    return found


def _past_the_window(panel):
    """A panel at the window's side that asks for more width than there is pushes the window's contents over its edge:
    how much of it cannot be seen, and which of its things asks for that width."""
    window = panel.window()
    if panel is window or not isinstance(window, QtWidgets.QMainWindow) or not panel.isVisible():
        return []
    past, room = 0, panel
    while room is not window:  # (or over the edge of what it lies in)
        room = room.parentWidget()
        left = panel.mapTo(room, QtCore.QPoint(0, 0)).x()
        past = max(past, -left, left + QtWidgets.QWidget.width(panel) - QtWidgets.QWidget.width(room))
    return [_row("panel past the window's edge", name_of(panel), widest(panel), past)] if past > TOLERANCE else []


def grown(window, size):
    """The program's window had to grow wider than `size`: by how much, and for what."""
    more = QtWidgets.QWidget.width(window) - size
    return [_row("window grew wider", name_of(window), widest(window), more)]


def _asks(w):
    layout = w.layout()
    return max(w.minimumSizeHint().width(), QtWidgets.QWidget.minimumWidth(w), layout.minimumSize().width() if layout else 0)


def widest(panel):
    """The innermost thing in `panel` that needs its whole width, in words."""
    at, need = panel, _asks(panel)
    while True:
        inside = [at.widget()] if isinstance(at, QtWidgets.QScrollArea) and at.widget() is not None else at.children()
        asks = [(_asks(w), i, w) for i, w in enumerate(inside) if isinstance(w, QtWidgets.QWidget) and not w.isWindow()]
        if not asks or max(asks)[0] < max(need * 0.6, 120):
            break
        need, _i, at = max(asks)
    text = getattr(at, "text", lambda: "")()
    return "(for %d px of %s: %s)" % (need, name_of(at), str.__str__(getattr(text, "shown", text))[:60])


def _of(w):
    found = []
    if isinstance(w.window(), QtWidgets.QFileDialog):  # (Qt's own, with a folder's path in it)
        return found
    out = _outside(w)
    for cls, kind, measure in SINGLE:
        if isinstance(w, cls):
            said = measure(w)
            if said:
                text, wide, high = said
                if out[0] > 1:  # (what is past the edge is gone, less what the text leaves free)
                    kind, wide = kind + " past the edge", max(wide, wide + out[0])
                if out[1] > 6:
                    high = max(high, out[1])
                found.append(_row(kind, name_of(w), text, wide, high, w.toolTip()))
            break
    for cls, measure in MANY:
        if isinstance(w, cls):
            tip = w.toolTip() or w.property("fission180Tip")
            found += [_row(one[0], name_of(w), one[1], one[2], 0, one[3] if len(one) > 3 else tip) for one in measure(w)]
            break
    if isinstance(w, QtWidgets.QScrollArea) and w.widget() is not None:
        more = w.horizontalScrollBar().maximum()
        if more > 0 and w.horizontalScrollBarPolicy() != QtCore.Qt.ScrollBarAlwaysOff or more > 4:
            found.append(_row("panel wider than its place", name_of(w), "", more))
    return found


# -- characters no font has --------------------------------------------------------------------------------------
def tofu(text, font):
    """The characters of `text` drawn as an empty box, after Qt looked in every other font too."""
    font = QtGui.QFont(font)
    key = (font.key(), text)
    if key in _state["glyphs"]:
        return _state["glyphs"][key]
    plain = _ENTITY.sub(" ", text)
    found = "".join(sorted({c for c in plain if ord(c) > 32 and not _drawn(c, font)}))
    _state["glyphs"][key] = found
    return found


def _drawn(char, font):
    key = (font.key(), char, "drawn")
    if key not in _state["glyphs"]:
        layout = QtGui.QTextLayout(char, font)
        layout.beginLayout()
        layout.createLine()
        layout.endLayout()
        runs = layout.glyphRuns()
        _state["glyphs"][key] = not any(fonts.boxes(run) for run in runs)
        if ord(char) > 0x2FF:
            for run in runs:
                family = "none" if fonts.boxes(run) else run.rawFont().familyName()
                _state["families"].setdefault(family, set()).add(char)
    return _state["glyphs"][key]


def families():
    """{the font family that draws them: characters outside the Latin ones}."""
    return {k: "".join(sorted(v)) for k, v in _state["families"].items()}
