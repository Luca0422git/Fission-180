# SPDX-License-Identifier: LGPL-2.1-or-later
"""The text box the Code step's program is typed in (code_ui.py): line numbers, colours, the line with the
mistake marked; the words that fit pop up while one types, a bracket's partner is marked, and a line below says what the
word at the keyboard does (code_help.py). Qt only."""

import html
import re

from . import code_help, code_words, i18n, mirror, screens, theme
from .compat import QtCore, QtGui, QtWidgets

# back, plain: the box and what has no colour of its own; gutter, lines: the line numbers; here, wrong: the line the
# keyboard is at, and the one with the mistake
DARK = {
    "back": "#1b1f24", "plain": "#dfe6ee", "gutter": "#23282f", "lines": "#7f8b98", "here": "#252b33",
    "wrong": "#5a2327", "pair": "#3d6a8f", "alone": "#b3363f", "keyword": "#c792ea", "word": "#82aaff", "number": "#f7a072", "text": "#a5d6a7",
    "comment": "#8b98a5",
}
LIGHT = {
    "back": "#fdfdfe", "plain": "#1d232b", "gutter": "#eceff3", "lines": "#626d79", "here": "#f1f4f8",
    "wrong": "#ffd3d6", "pair": "#b9dcf7", "alone": "#ff8f97", "keyword": "#8a39b0", "word": "#1c5bb8", "number": "#a0430c", "text": "#276b2d",
    "comment": "#626d79",
}
KINDS = ("keyword", "word", "number", "text", "comment")
KEYWORDS = "def return if elif else for while in and or not True False None break continue pass".split()
INDENT = 4
LINES, COLUMNS = 16, 40  # what shows at least
ROWS, WIDEST = 9, 560  # of the list of words that fit

_TOKEN = re.compile(
    r"(?P<comment>#.*)|(?P<text>f?(\"([^\"\\]|\\.)*(\"|$)|'([^'\\]|\\.)*('|$)))"
    r"|(?P<number>\b\d+\.?\d*(e[+-]?\d+)?\b|(?<![\w.])\.\d+)|(?P<name>[A-Za-z_]\w*)")


LIST_KEYS = (QtCore.Qt.Key_Escape, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter, QtCore.Qt.Key_Tab, QtCore.Qt.Key_Up,
             QtCore.Qt.Key_Down)
MODIFIERS = (QtCore.Qt.Key_Shift, QtCore.Qt.Key_Control, QtCore.Qt.Key_Alt, QtCore.Qt.Key_AltGr, QtCore.Qt.Key_Meta,
             QtCore.Qt.Key_CapsLock)


def _help_line(said, part, help):  # noqa: A002
    """The word with its values, the one that is next in bold, and what it does."""
    if part is None:
        shown = html.escape(said)
    else:
        shown = "%s<b><u>%s</u></b>%s" % tuple(html.escape(one) for one in (
            said[:part[0]], said[part[0]:part[1]], said[part[1]:]))
    return i18n.tfmt("<code>{call}</code>{help}", call=shown, help=" &nbsp;" + html.escape(help) if help else "")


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


# Qt counts an emoji (all beyond the first 65,536 letters) as two places, Python as one: after one in the program the
# list of words replaced the wrong letters.
def from_qt(text, at):
    """The place in the text for Qt's place in the document."""
    if text.isascii():
        return at
    seen = 0
    for i, one in enumerate(text):
        if seen >= at:
            return i
        seen += 2 if one > "\uffff" else 1
    return len(text)


def to_qt(text, at):
    """Qt's place for a place in the text."""
    return at if text.isascii() else at + sum(one > "\uffff" for one in text[:at])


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
                first = to_qt(line, start)
                self.setFormat(first, to_qt(line, start + length) - first, self.formats[kind])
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


class Fitting(QtWidgets.QListWidget):
    """The words that fit, under the keyboard's place. It never takes the keyboard: Editor hands it its keys."""

    def __init__(self, editor):
        super().__init__()
        self.editor, self.start = editor, 0
        self.setObjectName("Fission180Code_fitting")
        self.setWindowFlags(QtCore.Qt.ToolTip | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setTextElideMode(QtCore.Qt.ElideRight)
        self.setFont(editor.font())
        self.itemClicked.connect(self._clicked)
        self.currentItemChanged.connect(lambda *_: editor.tell())

    def _clicked(self, item):
        try:
            self.editor.take(item.data(QtCore.Qt.UserRole))
        except Exception:
            self.hide()

    def offer(self, start, rows):
        from .parameters_complete import LOOK, _look

        _look(self)
        self.start = start
        self.blockSignals(True)
        self.clear()
        for row in rows:
            item = QtWidgets.QListWidgetItem(row.shown + ("    " + row.detail if row.detail else ""))
            item.setData(QtCore.Qt.UserRole, row)
            self.addItem(item)
        self.setCurrentRow(0)
        self.blockSignals(False)
        high = max(18, self.sizeHintForRow(0)) * min(ROWS, len(rows)) + (
            4 if self.property("fission180Look") == LOOK else 14)
        wide = min(WIDEST, self.sizeHintForColumn(0) + 44)
        self.resize(wide, high)
        box = self.editor.cursorRect()
        view = self.editor.viewport()
        at = view.mapToGlobal(box.bottomLeft() + QtCore.QPoint(0, 3))
        screen = screens.of(self.editor)  # (never editor.screen(): Python's collector could delete it, screens.py)
        screen = screen.availableGeometry() if screen is not None else None
        if screen is not None:
            if at.y() + high > screen.bottom():
                at.setY(view.mapToGlobal(box.topLeft()).y() - high - 3)
            at.setX(max(screen.left(), min(at.x(), screen.right() - wide)))
        self.move(at)
        self.show()
        self.raise_()

    def row(self):
        item = self.currentItem()
        return item.data(QtCore.Qt.UserRole) if item is not None else None

    def step(self, by):
        self.setCurrentRow((self.currentRow() + by) % self.count())


class Editor(QtWidgets.QPlainTextEdit):
    """Tab and Enter do what a program needs: four spaces, and the next line starts below this one's start.

    names: {"body": f, "sketch": f}, functions that give the names the design has, for the list in their quotes."""

    left = QtCore.Signal()  # Esc: the keyboard goes back to the dialog
    told = QtCore.Signal(str)  # the line of help for the place the keyboard is at (rich text)

    def __init__(self, text=""):
        super().__init__()
        mirror.keep(self)  # (a program)
        self.setObjectName("Fission180Code_text")
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont)
        font.setPointSizeF(max(9.0, font.pointSizeF()))
        self.setFont(font)
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.look = LIGHT if theme.is_light() else DARK
        self.setStyleSheet("QPlainTextEdit { background: %(back)s; color: %(plain)s; }" % self.look)
        self.wrong = 0
        self.names = {}
        self.fitting = None
        self.said = ""
        self.gutter = _Numbers(self)
        self.colours = Colours(self.document(), self.look)
        measure = self.fontMetrics()
        self.setMinimumHeight(measure.lineSpacing() * LINES + 12)
        self.setMinimumWidth(measure.horizontalAdvance("0") * COLUMNS)
        self.setTabStopDistance(measure.horizontalAdvance(" ") * INDENT)
        self.blockCountChanged.connect(self._widen)
        self.updateRequest.connect(self._scrolled)
        self.cursorPositionChanged.connect(self._moved)
        self.verticalScrollBar().valueChanged.connect(self.close_list)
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

    def _moved(self):
        self._mark()
        self.tell()
        if self.list_open() and not self._typing:
            self.close_list()

    def _bracket_marks(self):
        text = self.toPlainText()
        pair, alone = code_help.marks(text, from_qt(text, self.textCursor().position()))
        for places, colour in ((pair, self.look["pair"]), (alone[:40], self.look["alone"])):
            for place in places:
                mark = QtWidgets.QTextEdit.ExtraSelection()
                mark.format.setBackground(QtGui.QColor(colour))
                mark.cursor = QtGui.QTextCursor(self.document())
                place = to_qt(text, place)
                mark.cursor.setPosition(place)
                mark.cursor.setPosition(place + 1, QtGui.QTextCursor.KeepAnchor)
                yield mark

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
        try:
            marks += list(self._bracket_marks())
        except Exception:
            pass  # (no brackets marked)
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

    # -- help while typing --------------------------------------------------------------
    _typing = False

    def list_open(self):
        return self.fitting is not None and self.fitting.isVisible()

    def close_list(self, *_):
        if self.list_open():
            self.fitting.hide()
            self.tell()

    def offer(self, asked=False):
        """Shows the words that fit here, or none."""
        try:
            text = self.toPlainText()
            start, rows = code_help.suggest(text, from_qt(text, self.textCursor().position()), self.names, asked)
            start = to_qt(text, start)
            if not rows or self.textCursor().hasSelection() or not self.isVisible():
                self.close_list()
                return
            if self.fitting is None:
                self.fitting = Fitting(self)
            self.fitting.offer(start, rows)
        except Exception as exc:
            from . import log

            log("code: no list of words (%s)" % exc)
            self.close_list()
        self.tell()

    def take(self, row):
        """Puts a row of the list in place of what was typed of it."""
        cursor = self.textCursor()
        cursor.setPosition(self.fitting.start, QtGui.QTextCursor.KeepAnchor)
        self.fitting.hide()
        cursor.insertText(row.put)
        self.setTextCursor(cursor)
        self.tell()
        if row.put.endswith(("(", "=")):
            self.offer()

    def tell(self):
        """Says what the lit row of the list does, else the word at the keyboard."""
        said = ""
        try:
            row = self.fitting.row() if self.list_open() else None
            if row is not None:
                said = _help_line(row.shown, None, row.help or row.detail)
            else:
                text = self.toPlainText()
                found = code_help.about(text, from_qt(text, self.textCursor().position()))
                said = _help_line(*found) if found else ""
        except Exception:
            pass
        if said != self.said:
            self.said = said
            self.told.emit(i18n.shown(said))  # (a signal hands over plain text)

    def focusOutEvent(self, event):
        self.close_list()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self.close_list()
        super().hideEvent(event)

    def event(self, event):
        try:
            if event.type() == QtCore.QEvent.ShortcutOverride:
                redo = event.key() == QtCore.Qt.Key_Y and event.modifiers() == QtCore.Qt.ControlModifier
                if redo or event.key() == QtCore.Qt.Key_Escape or self.list_open() and event.key() in LIST_KEYS:
                    event.accept()  # (a real Esc went to the dialog's shortcut first, which cancels it: the typing was lost)
                    return True
        except Exception:
            pass
        return super().event(event)

    def _list_key(self, event):
        """The keys of the open list. True: that was one."""
        key = event.key()
        if key == QtCore.Qt.Key_Escape:
            self.close_list()
        elif event.modifiers() & ~QtCore.Qt.KeypadModifier:
            return False
        elif key in (QtCore.Qt.Key_Up, QtCore.Qt.Key_Down):
            self.fitting.step(1 if key == QtCore.Qt.Key_Down else -1)
        elif key in (QtCore.Qt.Key_PageUp, QtCore.Qt.Key_PageDown):
            at = self.fitting.currentRow() + (ROWS - 1) * (1 if key == QtCore.Qt.Key_PageDown else -1)
            self.fitting.setCurrentRow(max(0, min(at, self.fitting.count() - 1)))
        elif key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter, QtCore.Qt.Key_Tab):
            self.take(self.fitting.row())
        else:
            return False
        return True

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

    def keyPressEvent(self, event):
        try:
            if self.list_open() and self._list_key(event) or self._typed(event):
                event.accept()
                return
        except Exception:
            pass
        self._typing = True
        try:
            super().keyPressEvent(event)
        finally:
            self._typing = False
        try:
            said = event.text()
            wrote = bool(said) and said.isprintable() and not event.modifiers() & QtCore.Qt.ControlModifier
            if wrote or event.key() == QtCore.Qt.Key_Backspace and self.list_open():
                self.offer()
            elif event.key() not in MODIFIERS:
                self.close_list()
        except Exception:
            pass

    def _typed(self, event):
        key = event.key()
        if key == QtCore.Qt.Key_Escape:
            self.left.emit()
            return True
        if key == QtCore.Qt.Key_Space and event.modifiers() == QtCore.Qt.ControlModifier:
            self.offer(asked=True)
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
            before = cursor.block().text()
            before = before[:from_qt(before, cursor.positionInBlock())]
            spaces = len(before) - len(before.lstrip(" "))
            if before.split("#")[0].rstrip().endswith(":"):
                spaces += INDENT
            cursor.insertText("\n" + " " * spaces)
            self.ensureCursorVisible()
            return True
        if key == QtCore.Qt.Key_Backspace and not cursor.hasSelection() and not event.modifiers():
            before = cursor.block().text()
            before = before[:from_qt(before, cursor.positionInBlock())]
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
