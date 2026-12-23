# SPDX-License-Identifier: LGPL-2.1-or-later
"""The text box the Code step's program is typed in (code_ui.py): line numbers, colours, the line with the
mistake marked. Qt only."""

import re

from . import code_words, theme
from .compat import QtCore, QtGui, QtWidgets

# back, plain: the box and what has no colour of its own; gutter, lines: the line numbers; here, wrong: the line the
# keyboard is at, and the one with the mistake
DARK = {
    "back": "#1b1f24", "plain": "#dfe6ee", "gutter": "#23282f", "lines": "#7f8b98", "here": "#252b33",
    "wrong": "#5a2327", "keyword": "#c792ea", "word": "#82aaff", "number": "#f7a072", "text": "#a5d6a7",
    "comment": "#8b98a5",
}
LIGHT = {
    "back": "#fdfdfe", "plain": "#1d232b", "gutter": "#eceff3", "lines": "#626d79", "here": "#f1f4f8",
    "wrong": "#ffd3d6", "keyword": "#8a39b0", "word": "#1c5bb8", "number": "#a0430c", "text": "#276b2d",
    "comment": "#626d79",
}
KINDS = ("keyword", "word", "number", "text", "comment")
KEYWORDS = "def return if elif else for while in and or not True False None break continue pass".split()
INDENT = 4
LINES, COLUMNS = 16, 40  # what shows at least

_TOKEN = re.compile(
    r"(?P<comment>#.*)|(?P<text>f?(\"([^\"\\]|\\.)*(\"|$)|'([^'\\]|\\.)*('|$)))"
    r"|(?P<number>\b\d+\.?\d*(e[+-]?\d+)?\b|(?<![\w.])\.\d+)|(?P<name>[A-Za-z_]\w*)")


def coloured(line):
    """[(start, length, kind)] of what has a colour in a line."""
    out = []
    for found in _TOKEN.finditer(line):
        kind = found.lastgroup
        if kind == "name":
            name = found.group()
            before = line[:found.start()].rstrip()
            if name in KEYWORDS:
                kind = "keyword"
            elif name in (code_words.METHOD_OF if before.endswith(".") else code_words.BY_NAME):
                kind = "word"
            elif name in code_words.PLAIN and not before.endswith("."):
                kind = "word"
            else:
                continue
        elif kind is None:
            kind = "text"
        out.append((found.start(), found.end() - found.start(), kind))
    return out


class Colours(QtGui.QSyntaxHighlighter):
    def __init__(self, document, look):
        super().__init__(document)
        self.formats = {}
        for kind in KINDS:
            form = QtGui.QTextCharFormat()
            form.setForeground(QtGui.QColor(look[kind]))
            self.formats[kind] = form

    def highlightBlock(self, line):
        try:
            for start, length, kind in coloured(line):
                self.setFormat(start, length, self.formats[kind])
        except Exception:
            pass  # (a line without colours)


class _Numbers(QtWidgets.QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QtCore.QSize(self.editor.numbers_width(), 0)

    def paintEvent(self, event):
        try:
            self.editor.paint_numbers(event)
        except Exception:
            pass


class Editor(QtWidgets.QPlainTextEdit):
    """Tab and Enter do what a program needs: four spaces, and the next line starts below this one's start."""

    left = QtCore.Signal()  # Esc: the keyboard goes back to the dialog

    def __init__(self, text=""):
        super().__init__()
        self.setObjectName("Fission180Code_text")
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont)
        font.setPointSizeF(max(9.0, font.pointSizeF()))
        self.setFont(font)
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.look = LIGHT if theme.is_light() else DARK
        self.setStyleSheet("QPlainTextEdit { background: %(back)s; color: %(plain)s; }" % self.look)
        self.wrong = 0
        self.gutter = _Numbers(self)
        self.colours = Colours(self.document(), self.look)
        measure = self.fontMetrics()
        self.setMinimumHeight(measure.lineSpacing() * LINES + 12)
        self.setMinimumWidth(measure.horizontalAdvance("0") * COLUMNS)
        self.setTabStopDistance(measure.horizontalAdvance(" ") * INDENT)
        self.blockCountChanged.connect(self._widen)
        self.updateRequest.connect(self._scrolled)
        self.cursorPositionChanged.connect(self._mark)
        self.setPlainText(text)
        self._widen()
        self._mark()

    # -- the numbers ------------------------------------------------------------------
    def numbers_width(self):
        digits = max(2, len(str(self.blockCount())))
        return 10 + self.fontMetrics().horizontalAdvance("9") * digits

    def _widen(self, *_):
        self.setViewportMargins(self.numbers_width(), 0, 0, 0)

    def _scrolled(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.gutter.setGeometry(rect.left(), rect.top(), self.numbers_width(), rect.height())

    def paint_numbers(self, event):
        painter = QtGui.QPainter(self.gutter)
        painter.fillRect(event.rect(), QtGui.QColor(self.look["gutter"]))
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top <= event.rect().bottom():
            height = self.blockBoundingRect(block).height()
            number = block.blockNumber() + 1
            if number == self.wrong:
                painter.fillRect(QtCore.QRectF(0, top, self.gutter.width(), height), QtGui.QColor(self.look["wrong"]))
            painter.setPen(QtGui.QColor(self.look["plain" if number == self.wrong else "lines"]))
            painter.drawText(QtCore.QRectF(0, top, self.gutter.width() - 5, height),
                             QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, str(number))
            block, top = block.next(), top + height
        painter.end()

    # -- marks ------------------------------------------------------------------------
    def set_wrong(self, line):
        """Marks the line with the mistake (0: none)."""
        if line != self.wrong:
            self.wrong = line
            self._mark()
            self.gutter.update()

    def _mark(self):
        marks = []
        for block, colour in ((self.textCursor().block(), self.look["here"]),
                              (self.document().findBlockByNumber(self.wrong - 1) if self.wrong else None,
                               self.look["wrong"])):
            if block is None or not block.isValid():
                continue
            mark = QtWidgets.QTextEdit.ExtraSelection()
            mark.format.setBackground(QtGui.QColor(colour))
            mark.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)
            mark.cursor = QtGui.QTextCursor(block)
            marks.append(mark)
        self.setExtraSelections(marks)

    def show_line(self, line):
        """The keyboard goes to the end of this line (it stays where it is on it already)."""
        block = self.document().findBlockByNumber(line - 1)
        if block.isValid():
            if self.textCursor().block() != block:
                cursor = QtGui.QTextCursor(block)
                cursor.movePosition(QtGui.QTextCursor.EndOfBlock)
                self.setTextCursor(cursor)
            self.ensureCursorVisible()
            self.setFocus()

    # -- typing -----------------------------------------------------------------------
    def replace_all(self, text):
        """Another program in the box; Ctrl+Z there brings the old one back."""
        cursor = QtGui.QTextCursor(self.document())
        cursor.select(QtGui.QTextCursor.Document)
        cursor.insertText(text)
        self.moveCursor(QtGui.QTextCursor.Start)

    def insert_word(self, text):
        self.textCursor().insertText(text)
        self.setFocus()

    def event(self, event):
        try:
            if event.type() == QtCore.QEvent.ShortcutOverride:
                redo = event.key() == QtCore.Qt.Key_Y and event.modifiers() == QtCore.Qt.ControlModifier
                if redo or event.key() == QtCore.Qt.Key_Escape:
                    event.accept()  # (a real Esc went to the dialog's shortcut first, which cancels it: the typing was lost)
                    return True
        except Exception:
            pass
        return super().event(event)

    def keyPressEvent(self, event):
        try:
            if self._typed(event):
                event.accept()
                return
        except Exception:
            pass
        super().keyPressEvent(event)

    def _typed(self, event):
        key = event.key()
        if key == QtCore.Qt.Key_Escape:
            self.left.emit()
            return True
        if key == QtCore.Qt.Key_Y and event.modifiers() == QtCore.Qt.ControlModifier:
            self.redo()  # (Qt knows it on Windows only)
            return True
        cursor = self.textCursor()
        if key in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab):
            if cursor.hasSelection() or key == QtCore.Qt.Key_Backtab:
                self._shift_lines(cursor, key == QtCore.Qt.Key_Tab)
            else:
                cursor.insertText(" " * (INDENT - cursor.positionInBlock() % INDENT))
            return True
        if key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            before = cursor.block().text()[:cursor.positionInBlock()]
            spaces = len(before) - len(before.lstrip(" "))
            if before.split("#")[0].rstrip().endswith(":"):
                spaces += INDENT
            cursor.insertText("\n" + " " * spaces)
            self.ensureCursorVisible()
            return True
        if key == QtCore.Qt.Key_Backspace and not cursor.hasSelection() and not event.modifiers():
            before = cursor.block().text()[:cursor.positionInBlock()]
            if before and not before.strip(" "):
                back = (len(before) - 1) % INDENT + 1
                cursor.movePosition(QtGui.QTextCursor.Left, QtGui.QTextCursor.KeepAnchor, back)
                cursor.removeSelectedText()
                return True
        return False

    def _shift_lines(self, cursor, right):
        """The picked lines four spaces to the right or back."""
        first = self.document().findBlock(cursor.selectionStart())
        last = self.document().findBlock(cursor.selectionEnd())
        if last != first and cursor.selectionEnd() == last.position():
            last = last.previous()
        cursor.beginEditBlock()
        try:
            block = first
            while block.isValid():
                start = QtGui.QTextCursor(block)
                if right:
                    start.insertText(" " * INDENT)
                else:
                    text = block.text()
                    for _ in range(min(INDENT, len(text) - len(text.lstrip(" ")))):
                        start.deleteChar()
                if block == last:
                    break
                block = block.next()
        finally:
            cursor.endEditBlock()
