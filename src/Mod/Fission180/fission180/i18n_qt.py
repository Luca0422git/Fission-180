# SPDX-License-Identifier: LGPL-2.1-or-later
"""The one place where Fission 180's texts turn into the window's language (i18n.py, docs/fission180/languages.md).

Every method of Qt that takes a text for the screen is taught to show a Text's translation, and every one that gives
a text back (combo.currentText(), button.text()) to give the English back with it: `combo.currentText() == "Join"`
is true in every language. Nothing of this happens in English: install() does nothing then.

A thing's English is kept with the thing: a widget's or action's in a property of it, a table's, tree's or list's
entry in a data role of its own (so it goes along when the entry is moved). A text that somebody typed or that the
program set as a plain string has none, and is given back as it is."""

import os
import re
import weakref
from functools import lru_cache

from . import i18n, language_fonts
from .i18n import Text, english, language, pair, right_to_left, shown

_KEEP = "fission180Said_"  # (the dynamic property a widget keeps its English in)
# the data roles an entry of a list, table, tree or combo box keeps its English in (Qt.UserRole + ours)
_ROLES = {"text": 0x0100 + 0x7180, "toolTip": 0x0100 + 0x7181, "statusTip": 0x0100 + 0x7182}
_ROLE = _ROLES["text"]
_SHOWS = {0: "text", 2: "text", 3: "toolTip", 4: "statusTip", 5: ""}  # Qt's own roles that people read
# "watch": a function told every plain string that goes to the screen (tests: what is not translated)
_state = {"on": False, "watch": None, "translators": []}

# class: its methods that take texts for the screen, wherever they stand among the arguments
TAKES = {
    "QtWidgets": {
        "QWidget": "setToolTip setStatusTip setWhatsThis setWindowTitle setAccessibleName setAccessibleDescription",
        "QLabel": "setText",
        "QAbstractButton": "setText",
        "QCommandLinkButton": "setDescription",
        "QGroupBox": "setTitle",
        "QMenu": "setTitle addSection insertSection",
        "QMenuBar": "",
        "QLineEdit": "setText setPlaceholderText insert",
        "QTextEdit": "setText setPlainText setHtml setMarkdown append setPlaceholderText insertPlainText insertHtml",
        "QPlainTextEdit": "setPlainText appendPlainText appendHtml setPlaceholderText insertPlainText",
        "QTabWidget": "addTab insertTab setTabText setTabToolTip setTabWhatsThis",
        "QTabBar": "addTab insertTab setTabText setTabToolTip setTabWhatsThis",
        "QToolBox": "addItem insertItem setItemText setItemToolTip",
        "QSpinBox": "setSuffix setPrefix",
        "QDoubleSpinBox": "setSuffix setPrefix",
        "QAbstractSpinBox": "setSpecialValueText",
        "QProgressBar": "setFormat",
        "QProgressDialog": "setLabelText setCancelButtonText",
        "QFormLayout": "addRow insertRow",
        "QStatusBar": "showMessage",
        "QMessageBox": "setText setInformativeText setDetailedText setWindowTitle addButton setButtonText",
        "QDialogButtonBox": "addButton",
        "QInputDialog": "setLabelText setOkButtonText setCancelButtonText setComboBoxItems setTextValue",
        "QFileDialog": "setLabelText",
        "QTreeWidgetItem": "setText setToolTip setStatusTip setWhatsThis",
        "QTableWidgetItem": "setText setToolTip setStatusTip setWhatsThis",
        "QListWidgetItem": "setText setToolTip setStatusTip setWhatsThis",
        "QComboBox": "setItemText setPlaceholderText setEditText",
        "QStylePainter": "drawItemText",
        "QGraphicsTextItem": "setPlainText setHtml",
        "QGraphicsSimpleTextItem": "setText",
        "QGraphicsItem": "setToolTip",
        "QSystemTrayIcon": "setToolTip showMessage",
        "QWizard": "setButtonText",
        "QWizardPage": "setTitle setSubTitle setButtonText",
        "QSplashScreen": "showMessage",
        "QStyle": "drawItemText itemTextRect",
    },
    "QtGui": {
        "QAction": "setText setIconText setToolTip setStatusTip setWhatsThis",
        "QPainter": "drawText boundingRect drawStaticText",
        "QPainterPath": "addText",
        "QFontMetrics": "horizontalAdvance boundingRect tightBoundingRect size",
        "QFontMetricsF": "horizontalAdvance boundingRect tightBoundingRect size",
        "QStaticText": "setText",
        "QTextDocument": "setPlainText setHtml setMarkdown",
        "QTextCursor": "insertText insertHtml",
        "QTextLayout": "setText",
        "QStandardItem": "setText setToolTip setStatusTip setWhatsThis",
        "QWindow": "setTitle",
    },
}
# classes whose text can be given while they are made: QLabel("..."), QMenu("...", parent)
MADE_WITH = {
    "QtWidgets": "QLabel QPushButton QToolButton QCheckBox QRadioButton QCommandLinkButton QGroupBox QMenu QDockWidget "
    "QToolBar QLineEdit QTextEdit QPlainTextEdit QTextBrowser QMessageBox QProgressDialog QFileDialog QInputDialog "
    "QTreeWidgetItem QTableWidgetItem QListWidgetItem QGraphicsTextItem QGraphicsSimpleTextItem",
    "QtGui": "QAction QStandardItem QStaticText QTextDocument QTextLayout",
}
# class functions: QMessageBox.question(parent, "title", "text")
CALLED_ALONE = {
    "QtWidgets": {
        "QMessageBox": "about aboutQt critical information question warning",
        "QToolTip": "showText",
        "QWhatsThis": "showText",
        "QInputDialog": "getInt getDouble",
        "QColorDialog": "getColor",
    }
}
# class: {the method that gives a text back: the methods that set that text}
GIVES = {
    "QtWidgets": {
        "QLabel": {"text": "setText"},
        "QAbstractButton": {"text": "setText"},
        "QCommandLinkButton": {"description": "setDescription"},
        "QLineEdit": {"text": "setText", "placeholderText": "setPlaceholderText"},
        "QGroupBox": {"title": "setTitle"},
        "QMenu": {"title": "setTitle"},
        "QWidget": {"toolTip": "setToolTip", "windowTitle": "setWindowTitle", "accessibleName": "setAccessibleName",
                    "statusTip": "setStatusTip", "whatsThis": "setWhatsThis"},
        "QMessageBox": {"text": "setText", "informativeText": "setInformativeText", "detailedText": "setDetailedText"},
        "QTextEdit": {"placeholderText": "setPlaceholderText"},
        "QPlainTextEdit": {"placeholderText": "setPlaceholderText"},
        "QComboBox": {"placeholderText": "setPlaceholderText"},
        "QProgressDialog": {"labelText": "setLabelText"},
        "QInputDialog": {"labelText": "setLabelText", "textValue": "setTextValue"},
        "QProgressBar": {"format": "setFormat"},
        "QStatusBar": {"currentMessage": "showMessage"},
        "QSpinBox": {"suffix": "setSuffix", "prefix": "setPrefix"},
        "QDoubleSpinBox": {"suffix": "setSuffix", "prefix": "setPrefix"},
        "QAbstractSpinBox": {"specialValueText": "setSpecialValueText"},
        "QToolBox": {"itemText": "setItemText addItem insertItem"},
        "QWizardPage": {"title": "setTitle", "subTitle": "setSubTitle"},
        "QGraphicsTextItem": {"toPlainText": "setPlainText"},
        "QGraphicsSimpleTextItem": {"text": "setText"},
        "QTabBar": {"tabText": "setTabText addTab insertTab"},
        "QTabWidget": {"tabText": "setTabText addTab insertTab"},
        "QTreeWidgetItem": {"text": "setText", "toolTip": "setToolTip"},
        "QTableWidgetItem": {"text": "setText", "toolTip": "setToolTip"},
        "QListWidgetItem": {"text": "setText", "toolTip": "setToolTip"},
    },
    "QtGui": {
        "QAction": {"text": "setText", "iconText": "setIconText", "toolTip": "setToolTip", "statusTip": "setStatusTip"},
        "QStandardItem": {"text": "setText", "toolTip": "setToolTip"},
        "QWindow": {"title": "setTitle"},
    },
}
# which of those the texts given while the thing is made set, in their order ("text" when nothing is said here)
_FIRST = {
    "QGroupBox": ("title",),
    "QMenu": ("title",),
    "QDockWidget": ("windowTitle",),
    "QToolBar": ("windowTitle",),
    "QMessageBox": ("windowTitle", "text"),
    "QCommandLinkButton": ("text", "description"),
    "QProgressDialog": ("labelText",),
    "QFileDialog": ("windowTitle",),
    "QInputDialog": (),
    "QTextEdit": (),
    "QTextBrowser": (),
    "QPlainTextEdit": (),
    "QTextDocument": (),
    "QTextLayout": (),
    "QStaticText": (),
    "QGraphicsTextItem": ("toPlainText",),
}


def _say(value):
    """`value` as Qt gets it: a Text's translation, also inside a list."""
    if isinstance(value, Text):
        return shown(value)
    if isinstance(value, (list, tuple)) and any(isinstance(v, Text) for v in value):
        return type(value)(shown(v) for v in value)
    return value


def _texts(args):
    """The Texts among the arguments, those inside a list too (a tree row's columns; None: a plain one there)."""
    out = []
    for value in args:
        if isinstance(value, Text):
            out.append(value)
        elif isinstance(value, (list, tuple)):
            out += [v if isinstance(v, Text) else None for v in value]
    return out


def _tell(args):
    """Tests: the plain strings among the arguments."""
    for value in args:
        if isinstance(value, (list, tuple)):
            _tell(value)
        elif type(value) is str:
            _state["watch"](value)


# -- what a thing's text was in English ------------------------------------------------------------
_items = {}  # {item class: its own data(), setData(), the widget or model it is in}, by _teach_items()


def _kind(item):
    for cls in type(item).__mro__:
        if cls in _items:
            return _items[cls]
    return None


def _kept(thing, name, place=0):
    """[English, translation] kept with `thing`, or None."""
    if hasattr(thing, "setProperty"):
        return thing.property("%s%s_%s" % (_KEEP, name, place))
    kind = _kind(thing)
    if kind is not None:
        return kind[0](thing, place, _ROLES[name]) if name in _ROLES else None
    return (getattr(thing, "_fission180_said", None) or {}).get((name, place))


def _keep(thing, name, said, place=0):
    if hasattr(thing, "setProperty"):
        thing.setProperty("%s%s_%s" % (_KEEP, name, place), said)
        return
    kind = _kind(thing)
    if kind is not None:
        if name in _ROLES:
            home = kind[2](thing)  # (nobody is told of a change: what people see is the same)
            was = home.blockSignals(True) if home is not None else None
            try:
                kind[1](thing, place, _ROLES[name], said)
            finally:
                if home is not None:
                    home.blockSignals(was)
        return
    try:
        if getattr(thing, "_fission180_said", None) is None:
            thing._fission180_said = {}
        thing._fission180_said[(name, place)] = said
    except AttributeError:
        pass


def _remember(thing, name, text, place=0):
    """Keep the English of what `thing` shows now; a plain text (typed, a name) ends the keeping."""
    if isinstance(text, Text):
        _keep(thing, name, [english(text), shown(text)], place)
    elif _kept(thing, name, place) is not None:
        _keep(thing, name, None, place)


def _remembered(thing, name, now, place=0):
    """`now` with its English, or as it is."""
    said = _kept(thing, name, place)
    return pair(said[0], said[1]) if said and len(said) == 2 and said[1] == now else now


# -- teaching --------------------------------------------------------------------------------------
def _own(cls, name):
    """The method as the class has it itself, or None (the parent's is taught where it is)."""
    return cls.__dict__.get(name)


def _put(cls, name, method, old):
    method.__name__ = name
    method.fission180_old = old
    setattr(cls, name, method)


def _taught_setter(cls, name, gives):
    old = getattr(cls, name)
    measures = cls.__name__.startswith("QFontMetrics")  # (not shown yet)

    def method(self, *args, **kwargs):
        if _state["watch"] is not None and not measures:
            _tell(args)
        found = _texts(args)
        if found:
            args = [_say(a) for a in args]
        if kwargs:
            found += [v for v in kwargs.values() if isinstance(v, Text)]
            kwargs = {k: _say(v) for k, v in kwargs.items()}
        text = found[-1] if found else None
        if gives and gives != "tabText" and name not in ("addItem", "insertItem"):
            # (before Qt gets it: whoever hears of the change may read it, or throw the thing away)
            _remember(self, gives, text, args[0] if len(args) > 1 and isinstance(args[0], int) else 0)
            if gives == "title" and hasattr(self, "menuAction"):
                _remember(self.menuAction(), "text", text)
            return old(self, *args, **kwargs)
        if gives == "tabText":
            _remember_tab(self, text, args[-1])
        result = old(self, *args, **kwargs)
        if gives and gives != "tabText":  # (a tool box's page: its place is what comes back)
            _remember(self, gives, text, result)
        elif name.endswith("Row") and text is not None:  # (a form's row: Qt makes a label of the text)
            row = args[0] if isinstance(args[0], int) else self.rowCount() - 1
            item = self.itemAt(row, self.ItemRole.LabelRole)
            if item is not None and hasattr(item.widget(), "setText"):
                _remember(item.widget(), "text", text)
        elif text is not None and hasattr(result, "setText"):  # (addButton("..."), addSection("...") give it back)
            _remember(result, "text", found[0])
        return result

    _put(cls, name, method, old)


def _taught_getter(cls, name):
    old = getattr(cls, name)
    more = _ELSEWHERE.get((cls.__name__, name))

    def method(self, *args):
        now = old(self, *args)
        if not now:
            return now
        said = _remembered(self, name, now, args[0] if args and isinstance(args[0], int) else 0)
        return more(self, now) if more is not None and said is now else said

    _put(cls, name, method, old)


def _taught_maker(cls, names):
    old = cls.__init__

    def __init__(self, *args, **kwargs):
        if _state["watch"] is not None:
            _tell(args)
        found = _texts(args)
        given = {k: v for k, v in kwargs.items() if isinstance(v, Text)} if kwargs else None
        if not given and not any(t is not None for t in found):
            old(self, *args, **kwargs)
            return
        old(self, *[_say(a) for a in args], **{k: _say(v) for k, v in kwargs.items()})
        if any(isinstance(a, (list, tuple)) for a in args):  # (a tree's row: one text for each column)
            for place, text in enumerate(found):
                if text is not None:
                    _remember(self, "text", text, place)
            found = []
        for name, text in list(zip(names, [t for t in found if t is not None])) + list((given or {}).items()):
            _remember(self, name, text)
            if name == "title" and hasattr(self, "menuAction"):
                _remember(self.menuAction(), "text", text)

    __init__.fission180_old = old
    cls.__init__ = __init__


_asked_with = {}  # {what a window that Qt makes itself shows: its Text}


def _ask_with(args, kwargs):
    """The texts a ready-made window is asked for with (QMessageBox.question, a file window): who finds that window
    on the screen reads its title and its question in English too."""
    if len(_asked_with) > 100:
        _asked_with.clear()
    _asked_with.update({shown(t): t for t in (*args, *kwargs.values()) if isinstance(t, Text)})


def _taught_alone(cls, name):
    old = getattr(cls, name)

    def function(*args, **kwargs):
        if _state["watch"] is not None:
            _tell(args)
        _ask_with(args, kwargs)
        return old(*[_say(a) for a in args], **{k: _say(v) for k, v in kwargs.items()})

    function.fission180_old = old
    setattr(cls, name, staticmethod(function))


# -- a text that Qt or FreeCAD took from somewhere else ----------------------------------------------
def _bare(text):
    """A menu text as Qt makes a button's or a tip of it: without the & of its key and without "..."."""
    return text.replace("...", "").replace("&&", "\0").replace("&", "").replace("\0", "&").strip()


def _action_text(action, now):
    """A FreeCAD menu's entry: its command's own name; the entry that shows a menu or a panel: that one's."""
    given = _menu_texts.get(action.objectName())
    if given is not None and shown(given) == now:
        return given
    parent = action.parent()
    if parent is not None and hasattr(parent, "toggleViewAction"):
        title = parent.windowTitle()
        if isinstance(title, Text) and shown(title) == now:
            return title
    return now


def _from_action_text(action, now):
    text = action.text()
    if isinstance(text, Text) and _bare(shown(text)) == now:
        return pair(_bare(text.english), now)
    return now


def _button_text(button, now):
    """A tool button that shows its action's text; the buttons Qt names itself (OK, Cancel)."""
    if hasattr(button, "defaultAction"):
        action = button.defaultAction()
        for name in ("iconText", "text") if action is not None else ():
            text = getattr(action, name)()
            if isinstance(text, Text) and shown(text) == now:
                return text
        return now
    return _qt_words().get(now, now)


def _widget_tip(widget, now):
    action = widget.defaultAction() if hasattr(widget, "defaultAction") else None
    tip = action.toolTip() if action is not None else None
    return tip if isinstance(tip, Text) and shown(tip) == now else now


def _line_text(line, now):
    """The line of a combo box that can be typed into."""
    box = line.parent()
    text = box.currentText() if box is not None and hasattr(box, "currentText") else None
    return text if isinstance(text, Text) and shown(text) == now else now


def _remember_tab(tabs, text, plain):
    """Tabs are moved, and closed before others: their English is kept by what they show, not by their place."""
    said = {shows: ours for ours, shows in tabs.property(_KEEP + "tabs") or ()}
    if isinstance(text, Text):
        said[shown(text)] = text.english
    elif said.pop(plain, None) is None:
        return
    tabs.setProperty(_KEEP + "tabs", [[ours, shows] for shows, ours in said.items()])


def _tab_text(tabs, now):
    """A tab's text, also asked of the bar of a tab widget."""
    for ours, shows in tabs.property(_KEEP + "tabs") or ():
        if shows == now:
            return pair(ours, now)
    parent = tabs.parent()
    return _tab_text(parent, now) if parent is not None and hasattr(parent, "tabBar") else now


_ELSEWHERE = {
    ("QWidget", "windowTitle"): lambda _window, now: _asked_with.get(now, now),
    ("QMessageBox", "text"): lambda _window, now: _asked_with.get(now, now),
    ("QAction", "text"): _action_text,
    ("QAction", "iconText"): _from_action_text,
    ("QAction", "toolTip"): _from_action_text,
    ("QAbstractButton", "text"): _button_text,
    ("QWidget", "toolTip"): _widget_tip,
    ("QLineEdit", "text"): _line_text,
    ("QTabBar", "tabText"): _tab_text,
    ("QTabWidget", "tabText"): _tab_text,
}


def install():
    """Teach Qt. Once per start, before the first widget of Fission 180 is made."""
    if _state["on"] or language() == "en":
        return
    # (FISSION180_ANY_FONT: a test, whose screen has one font)
    if not language_fonts.apply(language()) and not os.environ.get("FISSION180_ANY_FONT"):  # (boxes help nobody: English, and Home says why)
        language_fonts.stay_english()
        return
    from PySide import QtCore, QtGui, QtWidgets

    modules = {"QtWidgets": QtWidgets, "QtGui": QtGui}
    _teach_items(QtWidgets, QtGui)
    for module, classes in TAKES.items():
        for class_name, names in classes.items():
            cls = getattr(modules[module], class_name, None)
            gives = {s: g for g, all_of in GIVES[module].get(class_name, {}).items() for s in all_of.split()}
            gives.setdefault("setWindowTitle", "windowTitle")  # (a message box has its own way to set it)
            for name in names.split():
                if cls is not None and hasattr(cls, name):
                    _taught_setter(cls, name, gives.get(name))
    for module, classes in GIVES.items():
        for class_name, names in classes.items():
            cls = getattr(modules[module], class_name, None)
            for name in names:
                if cls is not None and hasattr(cls, name):
                    _taught_getter(cls, name)
    for module, names in MADE_WITH.items():
        for class_name in names.split():
            cls = getattr(modules[module], class_name, None)
            if cls is not None:
                _taught_maker(cls, _FIRST.get(class_name, ("text",)))
    for module, classes in CALLED_ALONE.items():
        for class_name, names in classes.items():
            cls = getattr(modules[module], class_name)
            for name in names.split():
                _taught_alone(cls, name)
    _menus(QtWidgets, QtGui)
    _entries(QtWidgets, QtGui, QtCore)
    _combo_boxes(QtWidgets)
    _editors(QtWidgets, QtGui)
    _measures(QtGui)
    _choosers(QtWidgets)
    _commands()
    _freecads_windows()
    _in_3d()
    app = QtWidgets.QApplication.instance()
    if app is not None:
        _qts_own_words(QtCore, app)
        if right_to_left():
            app.setLayoutDirection(QtCore.Qt.RightToLeft)
    if right_to_left():
        from . import mirror

        mirror.install()
    _state["on"] = True


def _teach_items(QtWidgets, QtGui):
    """How the entries of lists, tables, trees and models keep their English (their own data(), whatever a class
    of ours makes of it)."""

    def plain(cls, home, turned=False):
        data, put = cls.data, cls.setData

        def keep(item, _column, role, value):
            put(item, value, role) if turned else put(item, role, value)

        _items[cls] = (lambda item, _column, role: data(item, role), keep, home)

    tree = QtWidgets.QTreeWidgetItem
    _items[tree] = (tree.data, tree.setData, lambda item: item.treeWidget())
    plain(QtWidgets.QTableWidgetItem, lambda item: item.tableWidget())
    plain(QtWidgets.QListWidgetItem, lambda item: item.listWidget())
    plain(QtGui.QStandardItem, lambda item: item.model(), turned=True)


def _menus(QtWidgets, QtGui):
    """addAction("...") and addMenu("...") give the entry back: it knows its English too."""
    for cls in (QtWidgets.QWidget, QtWidgets.QMenu, QtWidgets.QToolBar, QtWidgets.QMenuBar):
        for name in ("addAction", "addMenu", "insertMenu"):
            if _own(cls, name) is None and not (cls is not QtWidgets.QWidget and hasattr(cls, name)):
                continue
            old = getattr(cls, name)
            if hasattr(old, "fission180_old"):  # (its parent's, taught already)
                continue

            def method(self, *args, _old=old, **kwargs):
                if _state["watch"] is not None:
                    _tell(args)
                found = [t for t in _texts(args) if t is not None]
                if not found:
                    return _old(self, *args, **kwargs)
                made = _old(self, *[_say(a) for a in args], **kwargs)
                if isinstance(made, QtGui.QAction):
                    _remember(made, "text", found[0])
                elif isinstance(made, QtWidgets.QMenu):
                    _remember(made, "title", found[0])
                    _remember(made.menuAction(), "text", found[0])
                return made

            _put(cls, name, method, old)


def _entries(QtWidgets, QtGui, QtCore):
    """Lists: an entry made from a text; tables and trees: their headings; setData() with a text for people."""
    List, Row = QtWidgets.QListWidget, QtWidgets.QListWidgetItem
    add, add_all, insert, insert_all = List.addItem, List.addItems, List.insertItem, List.insertItems

    def addItem(self, item):
        if _state["watch"] is not None:
            _tell((item,))
        add(self, Row(item) if isinstance(item, Text) else item)

    def addItems(self, texts):
        for text in texts:
            addItem(self, text)

    def insertItem(self, row, item):
        if _state["watch"] is not None:
            _tell((item,))
        insert(self, row, Row(item) if isinstance(item, Text) else item)

    def insertItems(self, row, texts):
        for i, text in enumerate(texts):
            insertItem(self, row + i, text)

    for method, old in ((addItem, add), (addItems, add_all), (insertItem, insert), (insertItems, insert_all)):
        _put(List, method.__name__, method, old)

    def headings(cls, name, item_of):
        old = getattr(cls, name)

        def method(self, labels):
            if _state["watch"] is not None:
                _tell((labels,))
            labels = labels if isinstance(labels, str) else list(labels)
            old(self, _say(labels))
            for i, text in enumerate([labels] if isinstance(labels, str) else labels):
                item, place = item_of(self, i)
                if item is not None:
                    _remember(item, "text", text, place)

        _put(cls, name, method, old)

    headings(QtWidgets.QTreeWidget, "setHeaderLabel", lambda tree, i: (tree.headerItem(), i))
    headings(QtWidgets.QTreeWidget, "setHeaderLabels", lambda tree, i: (tree.headerItem(), i))
    for cls in (QtWidgets.QTableWidget, QtGui.QStandardItemModel):
        headings(cls, "setHorizontalHeaderLabels", lambda table, i: (table.horizontalHeaderItem(i), 0))
        headings(cls, "setVerticalHeaderLabels", lambda table, i: (table.verticalHeaderItem(i), 0))

    def data(cls, turned=False, columns=False):
        old = cls.setData

        def setData(self, *args):
            at = 0 if turned else len(args) - 1
            if not isinstance(args[at], Text):
                return old(self, *args)
            text, role = args[at], 0x0100 if turned and len(args) == 1 else args[1 if turned or columns else 0]
            name = _SHOWS.get(int(getattr(role, "value", role)))
            args = list(args)
            args[at] = english(text) if name is None else shown(text)
            if name:
                _remember(self, name, text, args[0] if columns else 0)
            return old(self, *args)

        _put(cls, "setData", setData, old)

    data(QtWidgets.QTreeWidgetItem, columns=True)
    data(QtWidgets.QTableWidgetItem)
    data(QtWidgets.QListWidgetItem)
    data(QtGui.QStandardItem, turned=True)

    flag = QtCore.Qt.MatchFlag

    def finder(cls):
        """findItems("Join", ...) looks for what people see too."""
        old = cls.findItems

        def findItems(self, text, *args):
            found = old(self, shown(text), *args)
            if found or isinstance(text, Text):
                return found
            column = list(args[1:2]) or [0] if cls is QtWidgets.QTreeWidget else []
            every = old(self, "*", flag.MatchWildcard | (args[0] & flag.MatchRecursive), *args[1:])
            return [item for item in every if item.text(*column) == text]

        _put(cls, "findItems", findItems, old)

    for cls in (QtWidgets.QTreeWidget, QtWidgets.QTableWidget, List):
        finder(cls)


# -- combo boxes -------------------------------------------------------------------------------------
class _SaidSignal:
    """box.currentTextChanged and its like: what is connected gets the entry's English."""

    def __init__(self, box, name):
        self._box, self._name, self._signal = weakref.ref(box), name, getattr(box, name)
        self._made = box.__dict__.setdefault("_fission180_slots", [])

    def _english(self, text):
        box = self._box()
        return _entry_text(box, text) if box is not None else text

    def connect(self, slot, *args, **kwargs):
        if not _takes_text(slot):
            return self._signal.connect(slot, *args, **kwargs)
        owner, function = getattr(slot, "__self__", None), getattr(slot, "__func__", None)
        if owner is not None and function is not None:  # (as Qt does: a method does not keep its object alive)
            owner, slot = weakref.ref(owner), weakref.WeakMethod(slot)

            def call(text):
                it = owner()
                if it is not None and _alive(it):
                    function(it, self._english(text))

        else:

            def call(text):
                slot(self._english(text))

        self._made.append((self._name, slot, call))
        return self._signal.connect(call, *args, **kwargs)

    def disconnect(self, slot=None):
        if slot is None:
            return self._signal.disconnect()
        for row in self._made:
            known = row[1]() if isinstance(row[1], weakref.WeakMethod) else row[1]
            if known == slot and row[0] == self._name:
                self._made.remove(row)
                return self._signal.disconnect(row[2])
        return self._signal.disconnect(slot)

    def emit(self, text):
        self._signal.emit(shown(text))

    def __getitem__(self, _kind):
        return self

    def __getattr__(self, name):
        return getattr(self._signal, name)


def _takes_text(slot):
    """Will the signal's text be handed to this slot (Qt gives a function as many values as it takes)?"""
    code = getattr(getattr(slot, "__func__", slot), "__code__", None)
    if code is None:
        ours = getattr(slot, "__self__", None)
        return callable(slot) and not hasattr(slot, "emit") and not hasattr(ours, "metaObject")  # (Qt's own slot)
    return code.co_argcount - (1 if hasattr(slot, "__func__") else 0) > 0 or bool(code.co_flags & 0x04)


def _alive(thing):
    try:
        import shiboken6

        return shiboken6.isValid(thing)
    except Exception:
        return True


def _entry_text(box, text):
    """The entry of a combo box that shows `text`, with its English; `text` when none does."""
    whole = box.itemText(box.currentIndex()) if box.currentIndex() >= 0 else None
    if isinstance(whole, Text) and shown(whole) == text:
        return whole
    for i in range(box.count()):
        said = box.itemData(i, _ROLE)
        if said and said[1] == text:
            return pair(said[0], said[1])
    return text


def _combo_boxes(QtWidgets):
    """A combo box's entries keep their English beside them, one by one."""
    Box = QtWidgets.QComboBox
    add, add_all = Box.addItem, Box.addItems
    insert = Box.insertItem
    now, at, find, choose = Box.currentText, Box.itemText, Box.findText, Box.setCurrentText
    data, change = Box.setItemData, Box.setItemText.fission180_old
    from . import wide_lists

    def note(box, index, text, name="text"):
        """(The box's model tells of every change: nobody needs to hear of this one.)"""
        if isinstance(text, Text):
            data(box, index, [english(text), shown(text)], _ROLES[name])
            wide_lists.soon(box)
        elif box.itemData(index, _ROLES[name]) is not None:
            data(box, index, None, _ROLES[name])

    def entry(args, kwargs):
        """addItem([icon,] text[, userData]) as Qt gets it, and the text. Data stay English: they are compared."""
        if _state["watch"] is not None:
            _tell([a for a in args[:2] if isinstance(a, str)][:1])
        place = next((i for i, a in enumerate(args[:2]) if isinstance(a, str)), None)
        text = args[place] if place is not None else kwargs.get("text")
        args = [shown(a) if i == place else english(a) for i, a in enumerate(args)]
        return args, {k: shown(v) if k == "text" else english(v) for k, v in kwargs.items()}, text

    def put(box, text, really, index):
        """An entry and its English. (The first entry is chosen at once: who hears of that finds its English there.)"""
        first = box.count() == 0 and isinstance(text, Text)
        was = box.blockSignals(True) if first else None
        really()
        note(box, index, text)
        if first:
            box.blockSignals(was)
            if box.currentIndex() == 0:
                box.currentIndexChanged.emit(0)
                box.currentTextChanged.emit(text)

    def addItem(self, *args, **kwargs):
        args, kwargs, text = entry(args, kwargs)
        put(self, text, lambda: add(self, *args, **kwargs), self.count())

    def addItems(self, texts):
        texts = list(texts)
        if not any(isinstance(t, Text) for t in texts):
            if _state["watch"] is not None:
                _tell(texts)
            add_all(self, texts)
            return
        for text in texts:
            addItem(self, text)

    def insertItem(self, index, *args, **kwargs):
        args, kwargs, text = entry(args, kwargs)
        index = max(0, min(index, self.count()))
        put(self, text, lambda: insert(self, index, *args, **kwargs), index)

    def insertItems(self, index, texts):
        for i, text in enumerate(list(texts)):
            insertItem(self, index + i, text)

    def itemText(self, index):
        text = at(self, index)
        said = self.itemData(index, _ROLE) if text else None
        return pair(said[0], said[1]) if said and said[1] == text else text

    def currentText(self):
        text = now(self)
        if not text:
            return text
        if self.isEditable():
            return _entry_text(self, text)
        whole = itemText(self, self.currentIndex()) if self.currentIndex() >= 0 else text
        return whole if isinstance(whole, Text) and shown(whole) == text else text

    def setItemText(self, index, text):
        if _state["watch"] is not None:
            _tell((text,))
        note(self, index, text)
        change(self, index, shown(text))

    def setItemData(self, index, value, role=0x0100):
        name = _SHOWS.get(int(getattr(role, "value", role))) if isinstance(value, Text) else None
        if name:
            note(self, index, value, name)
        data(self, index, english(value) if name is None else shown(value), role)

    def _place(self, text):
        """The entry whose English is `text`, or -1."""
        for i in range(self.count()):
            said = self.itemData(i, _ROLE)
            if said and said[0] == text:
                return i
        return -1

    def findText(self, text, *flags):
        found = _place(self, english(text))
        return found if found >= 0 else find(self, shown(text), *flags)

    def setCurrentText(self, text):
        found = _place(self, english(text))
        if found >= 0:
            self.setCurrentIndex(found)
            if self.isEditable():
                choose(self, at(self, found))
        else:
            choose(self, shown(text))

    for method in (
        addItem,
        addItems,
        insertItem,
        insertItems,
        itemText,
        currentText,
        setItemText,
        setItemData,
        findText,
        setCurrentText,
    ):
        _put(Box, method.__name__, method, getattr(Box, method.__name__))
    for name in ("currentTextChanged", "textActivated", "textHighlighted"):
        plain = "fission180_" + name  # (PySide binds a signal to a box by finding it in the class)
        setattr(Box, plain, Box.__dict__[name])
        setattr(Box, name, property(lambda self, _plain=plain: _SaidSignal(self, _plain)))


# -- texts that can be edited, measured, chosen --------------------------------------------------------
def _editors(QtWidgets, QtGui):
    """toPlainText() of a box nobody has typed in since a Text went into it: the English."""

    def plain(text, name):
        if name in ("setPlainText", "insertPlainText", "appendPlainText"):
            return text
        document = QtGui.QTextDocument()
        document.setMarkdown(text) if name == "setMarkdown" else document.setHtml(text)
        return document.toPlainText()

    def teach(cls, names):
        read = cls.toPlainText

        def setter(name):
            old = getattr(cls, name)
            joins = name.startswith("append")

            def method(self, text, *args):
                known = _kept(self, "toPlainText") is not None
                if not known and not isinstance(text, Text):
                    old(self, text, *args)
                    return
                before = toPlainText(self) if joins else ""
                old(self, text, *args)
                if not isinstance(text, Text) and not isinstance(before, Text):
                    _keep(self, "toPlainText", None)
                    return
                now, said = read(self), english(text)
                rich = name not in ("setPlainText", "appendPlainText") and "<" in said or name == "setMarkdown"
                said = plain(said, name) if rich else said
                _keep(self, "toPlainText", [english(before) + "\n" + said if before else said, now])

            _put(cls, name, method, old)

        def toPlainText(self):
            now = read(self)
            return _remembered(self, "toPlainText", now) if now else now

        for name in names.split():
            setter(name)
        _put(cls, "toPlainText", toPlainText, read)

    teach(QtWidgets.QTextEdit, "setText setPlainText setHtml setMarkdown append")
    teach(QtWidgets.QPlainTextEdit, "setPlainText appendPlainText appendHtml")


def _measures(QtGui):
    """A text shortened to fit ("Thickness of the wa…") keeps its English, shortened too."""
    for cls in (QtGui.QFontMetrics, QtGui.QFontMetricsF):
        old = cls.elidedText

        def elidedText(self, text, *args, _old=old, **kwargs):
            if not isinstance(text, Text):
                return _old(self, text, *args, **kwargs)
            said = _old(self, shown(text), *args, **kwargs)
            return pair(text.english if said == shown(text) else _old(self, text.english, *args, **kwargs), said)

        _put(cls, "elidedText", elidedText, old)


_ENDING = re.compile(r"\s*[(\uff08][^()\uff08\uff09]*\*[^()\uff08\uff09]*[)\uff09]")


def _filters(text):
    """"Images (*.png);;All files (*)" for a file window: its words translated, the endings the English's own, where
    Qt looks for them (another bracket, a word or a sign for the direction after them, and it offers no file at all)."""
    if not isinstance(text, Text) or "*" not in text.english:
        return text
    ours, theirs = text.english.split(";;"), text.shown.split(";;")
    if len(ours) != len(theirs):
        return pair(text.english, text.english)
    said = []
    for one, other in zip(ours, theirs):
        ending = _ENDING.search(one)
        said.append(_ENDING.sub("", other) + " " + ending.group().strip() if ending else one)
    return pair(text.english, ";;".join(said))


def _say_filters(text):
    return _filters(text).shown if isinstance(text, Text) and "*" in text.english else _say(text)


def _choosers(QtWidgets):
    """The windows that ask for something: what comes back is English, or what the person typed."""
    Ask = QtWidgets.QInputDialog
    ask = Ask.getItem

    def getItem(parent, title, label, items, *args, **kwargs):
        items = list(items)
        _ask_with((title, label), {})
        text, ok = ask(parent, shown(title), shown(label), [shown(i) for i in items], *args, **kwargs)
        for item in items:
            if isinstance(item, Text) and shown(item) == text:
                return item, ok
        return text, ok

    getItem.fission180_old = ask
    Ask.getItem = staticmethod(getItem)
    for name in ("getText", "getMultiLineText"):
        old = getattr(Ask, name)

        def getText(*args, _old=old, **kwargs):
            _ask_with(args, kwargs)
            text, ok = _old(*[_say(a) for a in args], **{k: _say(v) for k, v in kwargs.items()})
            for given in list(args[3:]) + list(kwargs.values()):
                if isinstance(given, Text) and shown(given) == text:  # (left as it was proposed)
                    return given.english, ok
            return text, ok

        getText.fission180_old = old
        setattr(Ask, name, staticmethod(getText))

    def as_shown(args, kwargs):
        """(The folder or file name proposed stays as it is: a translated one is another file.)"""
        _ask_with(args, kwargs)
        args = [english(a) if i == 2 else _say_filters(a) for i, a in enumerate(args)]
        return args, {
            k: english(v) if k in ("dir", "directory") else _say_filters(v) for k, v in kwargs.items()
        }

    folder = QtWidgets.QFileDialog.getExistingDirectory

    def getExistingDirectory(*args, **kwargs):
        args, kwargs = as_shown(args, kwargs)
        return folder(*args, **kwargs)

    getExistingDirectory.fission180_old = folder
    QtWidgets.QFileDialog.getExistingDirectory = staticmethod(getExistingDirectory)
    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName"):
        old = getattr(QtWidgets.QFileDialog, name)

        def chooser(*args, _old=old, **kwargs):
            given = [_filters(a) for a in list(args) + list(kwargs.values()) if isinstance(a, Text)]
            args, kwargs = as_shown(args, kwargs)
            path, kind = _old(*args, **kwargs)
            for text in given:
                ours, theirs = english(text).split(";;"), text.shown.split(";;")
                if kind in theirs and len(ours) == len(theirs):
                    return path, pair(ours[theirs.index(kind)], kind)
            return path, kind

        chooser.fission180_old = old
        setattr(QtWidgets.QFileDialog, name, staticmethod(chooser))
    for name in ("setNameFilter", "setNameFilters"):
        put = getattr(QtWidgets.QFileDialog, name)

        def setter(self, given, _old=put):
            _old(self, _say_filters(given) if isinstance(given, str) else [_say_filters(t) for t in given])

        _put(QtWidgets.QFileDialog, name, setter, put)


# -- Qt's own words ------------------------------------------------------------------------------------
def _qt_words():
    """{what a button Qt names itself shows: its Text} (OK, Cancel, Close ...)."""
    if _state.get("words") is None:
        from . import qt_words

        _state["words"] = {}
        for text in qt_words.WORDS["QPlatformTheme"]:
            for said in (shown(text), _in_qt("QPlatformTheme", text.english)):
                _state["words"][said] = pair(text.english, said)
    return _state["words"]


def _in_qt(context, text):
    from PySide import QtCore

    return QtCore.QCoreApplication.translate(context, text)


def _qm_file(data):
    """Qt reads its words from a file: one in the program's cache, named after what is in it."""
    import tempfile
    import zlib

    try:
        import FreeCAD

        folder = FreeCAD.getUserCachePath()
        os.makedirs(folder, exist_ok=True)
    except Exception:
        folder = tempfile.gettempdir()
    path = os.path.join(folder, "fission180_qt_%s_%08x.qm" % (language(), zlib.crc32(data)))
    if not os.path.isfile(path) or os.path.getsize(path) != len(data):
        with open(path + ".new", "wb") as stream:
            stream.write(data)
        os.replace(path + ".new", path)
    return path


def _qt_rows():
    """[(the part of Qt, its English, our translation)], without what has none yet: Qt's own may have it. "Workbench": the
    menus FreeCAD makes for us (workbench.py)."""
    from . import config, qt_words

    words = {**qt_words.WORDS, "Workbench": [group["title"] for group in config.GROUPS.values()]}

    rows = [
        (context, text.english, shown(text))
        for context, texts in words.items()
        for text in texts
        if isinstance(text, Text) and i18n._found(text.english, "") != text.english  # (shown() puts marks for the direction round it in Arabic)
    ]
    buttons = {name: said for context, name, said in rows if context == "QPlatformTheme"}
    names = ("OK", "Save", "Cancel", "Close")  # (Qt writes these in its own way on a GNOME desktop)
    return rows + [("QGnomeTheme", "&" + name, buttons[name]) for name in names if name in buttons]


def _qts_own_words(QtCore, app):
    """OK, Cancel, Copy, Paste and the other words Qt puts into windows by itself: Qt's own translation where it is
    installed, over it ours (qt_words.py), which every language has."""
    from . import i18n_qm

    try:
        own = QtCore.QTranslator(app)
        name = "qtbase_%s" % language().replace("-", "_")
        if own.load(name, QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath)):
            app.installTranslator(own)
            _state["translators"].append(own)
        rows = _qt_rows()
        ours = QtCore.QTranslator(app)
        if rows and ours.load(_qm_file(i18n_qm.pack(rows))):
            app.installTranslator(ours)
            _state["translators"].append(ours)
    except Exception as exc:
        i18n._log("languages: Qt's own words: %s" % exc)


def _freecads_windows():
    """FISSION180_LANGUAGE=de (tests, a look at a language): FreeCAD's own windows in it as well, for this run only.
    (The language chosen in Preferences reaches FreeCAD by its own setting: language_choice.py.)"""
    from . import language_choice

    name = language_choice.FREECAD_NAMES.get(os.environ.get("FISSION180_LANGUAGE"))
    if name and name != "English":
        try:
            import FreeCADGui as Gui

            Gui.setLocale(name)
        except Exception as exc:
            i18n._log("languages: FreeCAD's own windows: %s" % exc)


# -- words in the 3D view ------------------------------------------------------


def _in_3d():
    """A label of the 3D view (label.string = ..., .setValue(...)) shows the translation."""
    try:
        from pivy import coin
    except ImportError:
        return
    for name in ("setValue", "set1Value", "setValues", "__setitem__"):
        old = getattr(coin.SoMFString, name)

        def method(self, *args, old=old):
            return old(self, *[_say(shown(a) if isinstance(a, (list, tuple)) else a) for a in args])

        _put(coin.SoMFString, name, method, old)


# -- FreeCAD's commands ----------------------------------------------------------------------------
_COMMAND_TEXTS = ("MenuText", "ToolTip", "StatusTip", "WhatsThis")
_menu_texts = {}


def _commands():
    """A command's name and tip go through FreeCAD's own code to the menus: it gets the translation. FreeCAD asks
    for them once, while it takes the command; afterwards the command answers in English again."""
    try:
        import FreeCADGui as Gui
    except ImportError:
        return
    old = getattr(Gui, "addCommand", None)
    if old is None:
        return

    def addCommand(name, command, *args):
        resources = getattr(command, "GetResources", None)
        if resources is None:
            return old(name, command, *args)

        def GetResources():
            given = dict(resources())
            if isinstance(given.get("MenuText"), Text):
                _menu_texts[name] = given["MenuText"]
            return {k: shown(v) if k in _COMMAND_TEXTS else v for k, v in given.items()}

        own = getattr(command, "__dict__", None)
        if own is None or "GetResources" in own:
            return old(name, command, *args)
        command.GetResources = GetResources
        try:
            return old(name, command, *args)
        finally:
            del command.GetResources

    addCommand.fission180_old = old
    Gui.addCommand = addCommand


def menu_text(name, given):
    """A command's name as Fission 180 gave it (the Text, with its English). One of FreeCAD's own: `given`, its English,
    with the translation FreeCAD has of it."""
    if name in _menu_texts or not _state["on"]:
        return _menu_texts.get(name) or _program_named(given)
    return _freecad_text(name, given)


def _program_named(text):
    """FreeCAD's "About %1" with the program's name, as its own menu says it."""
    if "%1" not in str(text):
        return text
    import FreeCAD as App

    return text.replace("%1", App.ConfigGet("ExeName") or "FreeCAD")


@lru_cache(maxsize=None)
def _freecad_text(name, given):
    from PySide import QtCore

    rest = name.partition("_")[2]
    joined = name.replace("_", "")
    # (FreeCAD keeps it under the name of the command's C++ class, or under the command's own)
    places = (name, "Cmd" + joined, "StdCmd" + rest, "Cmd" + rest, "CmdFem" + rest, "PartCmd" + rest)
    for place in places if given else ():
        said = QtCore.QCoreApplication.translate(place, given)
        if said and said != given:
            return pair(_program_named(given), _program_named(re.sub(r"\s*\(&\w\)", "", said)))  # (Japanese's "(&X)" is only the menu's key)
    return _program_named(given)


def watch(function):
    """Tests: `function` is told every plain string that goes to the screen (None: no more)."""
    _state["watch"] = function
