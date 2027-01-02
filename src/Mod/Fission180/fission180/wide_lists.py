# SPDX-License-Identifier: LGPL-2.1-or-later
"""Room for words that are longer than the English ones.

soon(box)     a combo box's list as wide as its words, where the box is narrower (Qt draws the list as wide as the box
              and cuts the rest: "Neue Kompo..."), and what the closed box cuts as its tip. Only for translated entries:
              i18n_qt asks for it as they are added, so English stays as it is.
tip(box)      the tip alone (a box whose English entries are too long as well)
narrow(box)   the same, and the box takes what its row has instead of its longest entry's width
whole(area)   a scroll area never narrower than what is in it (it scrolls up and down only)"""

from .compat import QtCore, QtWidgets

MOST = 600  # pixels
_waiting = set()


def width(box):
    """How wide the list of `box` has to be for its longest entry."""
    metrics = box.view().fontMetrics()
    words = [box.itemText(i) for i in range(box.count())]
    longest = max([metrics.horizontalAdvance(getattr(t, "shown", t)) for t in words] or [0])
    icon = box.iconSize().width() + 6 if any(not box.itemIcon(i).isNull() for i in range(box.count())) else 0
    bar = box.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent) if box.count() > box.maxVisibleItems() else 0
    return min(MOST, longest + icon + bar + 20)


def words(widget, text):
    """How wide `text` is as `widget` shows it."""
    return widget.fontMetrics().horizontalAdvance(str.__str__(getattr(text, "shown", text)))


def narrow(box, letters=12):
    """`box` no longer asks for the width of its longest entry: it takes what its row has."""
    box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(letters)
    box.setMinimumWidth(letters * box.fontMetrics().averageCharWidth() + 30)  # (Qt keeps the old hint of a box that was asked)
    tip(box)


def cut(box):
    """The words the closed box has no room for, or ""."""
    text = box.currentText()
    text = str.__str__(getattr(text, "shown", text))
    option = QtWidgets.QStyleOptionComboBox()
    box.initStyleOption(option)
    room = box.style().subControlRect(
        QtWidgets.QStyle.CC_ComboBox, option, QtWidgets.QStyle.SC_ComboBoxEditField, box
    ).width()
    icon = 0 if box.itemIcon(box.currentIndex()).isNull() else box.iconSize().width() + 4
    return text if box.fontMetrics().horizontalAdvance(text) + icon > room else ""


class _Tip(QtCore.QObject):
    def eventFilter(self, box, event):
        try:
            if event.type() == QtCore.QEvent.ToolTip:
                words = cut(box)
                if words:
                    own = box.toolTip()
                    own = str.__str__(getattr(own, "shown", own))
                    QtWidgets.QToolTip.showText(event.globalPos(), words + ("\n" + own if own else ""), box)
                    return True
        except (AttributeError, RuntimeError, TypeError):  # (the box goes)
            pass
        return False


def tip(box):
    """Hovering `box` says its words in full where they are cut off, above its own tip."""
    if box.property("fission180Tip") is None:
        box.setProperty("fission180Tip", True)
        box.installEventFilter(_Tip(box))


def soon(box):
    """Once its entries are in it and it has its place."""
    key = id(box)
    if key in _waiting:
        return
    _waiting.add(key)

    def widen():
        _waiting.discard(key)
        try:
            box.view().setMinimumWidth(width(box))  # (a wider box still gives its list its own width)
            tip(box)
        except RuntimeError:  # (its dialog closed meanwhile)
            pass

    QtCore.QTimer.singleShot(0, widen)


class _Whole(QtCore.QObject):
    def __init__(self, area, most):
        super().__init__(area)
        self.most = most

    def eventFilter(self, inner, event):
        try:
            if event.type() == QtCore.QEvent.LayoutRequest:
                _fit(self.parent(), inner, self.most)
        except (AttributeError, RuntimeError):
            pass
        return False


def _fit(area, inner, most):
    bar = area.verticalScrollBar().sizeHint().width() + 12  # (what the looks leave round it)
    need = min(most, inner.minimumSizeHint().width() + bar + 2 * area.frameWidth())
    if area.minimumWidth() != need:
        area.setMinimumWidth(need)


def whole(area, most=MOST):
    """`area` (a QScrollArea with its widget in it) is never narrower than what it holds: its right side was out of sight."""
    try:
        if area.widget().property("fission180Whole") is not None:
            return
    except (AttributeError, RuntimeError):  # (PySide gave back something else, or it is going)
        return
    area.widget().setProperty("fission180Whole", True)
    area.widget().installEventFilter(_Whole(area, most))
    _fit(area, area.widget(), most)
