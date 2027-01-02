# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > My Library...: the window of the person's own parts, mechanical and electronic (the rules: my_library_core.py; the
mechanical parts: my_library.py; the electronic ones: electronics_my_library.py). Guide: docs/fission180/my-library.md.

    search      words, a size or a part number; every word must be somewhere in what is known about the part
    left        the categories, mechanical and electronic
    middle      a card with a picture for each part; double-click (or Enter) inserts it
    right       what is known about the part, Insert, Edit, Remove (to the library's trash folder)
    Add File    a STEP or IGES file, a design, a KiCad or EAGLE part; files dropped on the window go in the same way
    ...         Change Folder, Open the Folder

Looking at the folder and reading pictures is done by a worker thread: the folder may be on a NAS. The window asks it for
answers with a timer; tests wait for busy() to be False."""

import os
import queue
import threading

import FreeCAD as App
import FreeCADGui as Gui

from . import busy, commands, layout_items, log, my_library, ui_icon, ui_icon_path, warn
from . import my_library_core as core
from .compat import QtCore, QtGui, QtWidgets
from .my_library_core import LibraryError
from .i18n import tfmt, tjoin, tr, trn

TITLE = tr("My Library")
CARD = 112  # px, a card's picture
BIG = 200  # the picture of the part chosen
MOST_CARDS = 300
ROLE = QtCore.Qt.UserRole  # the entry's key
FILE_PICKER = None  # tests: a function returning the paths Add File picks
FOLDER_PICKER = None  # tests: a function returning the folder Change Folder picks
ASK = None  # tests: a function(text) -> bool instead of the question before Remove
FACT_LINES = (("supplier", tr("Supplier")), ("number", tr("Part number", about="the supplier's number of a bought part")), ("license", tr("License")), ("source", tr("Made from")), ("added", tr("Added", about="when it was added")), ("words", tr("Search words")))


def _safe(method):
    """No exception leaves a Qt handler: it is said in the window (LibraryError) or logged."""

    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except LibraryError as exc:
            self.say(str(exc), True)
        except Exception as exc:
            warn("My Library: %s" % exc)
            try:
                self.say(str(exc), True)
            except Exception:
                pass
        return None

    wrapper.__name__ = method.__name__
    wrapper.__doc__ = method.__doc__
    return wrapper


# -- inserting ------------------------------------------------------------------------------------
def insert(entry, doc=None, place=True):
    """A mechanical part into the design in front (or `doc`) as a component of the active one, one undo step, then Move, as Insert
    Component does. Returns the component, or None: the person was told why not."""
    from . import components, exchange_ui, transactions, versions_ui

    doc = doc or App.ActiveDocument or App.newDocument("Design")
    if versions_ui.version_of(doc):
        commands.tell(tr("This is an older version opened read-only: nothing can be inserted here."))
        return None
    if not commands.finish_open_dialog():
        return None
    App.setActiveDocument(doc.Name)
    parent = components.active_component(doc)
    opened = []

    def change():
        App.setActiveDocument(doc.Name)
        doc.openTransaction(tr("Insert from My Library"))
        opened.append(True)

    try:
        comp = my_library.bring(entry, doc, parent, change)
        transactions.close(doc)
        doc.recompute()
    except Exception as exc:
        if opened:
            transactions.close(doc, abort=True)
            doc.recompute()
        if not isinstance(exc, LibraryError):
            warn("My Library: %s was not inserted: %s" % (entry.name, exc))
        commands.tell(tr("{part} was not inserted: {error}", part=entry.name, error=str(exc)))
        return None
    _show_looks(comp)
    log("My Library: inserted %s into %s" % (entry.name, doc.Label))
    commands.tell(tr("Inserted {part} from My Library: place it, then OK.", part=entry.name))
    if place:
        exchange_ui.place_after(doc.Name, comp.Name)
    return comp


def _show_looks(comp):
    try:
        from . import appearance, components

        for body in components.bodies_in(comp.Document, comp, recursive=True):
            appearance.apply(body)
    except Exception as exc:
        warn("My Library: looks not shown (%s)" % exc)


def open_hardware(row):
    """INSERT > Hardware... with the part that was searched for."""
    from . import hardware_ui

    if App.ActiveDocument is None:
        App.newDocument("Design")
    if not commands.finish_open_dialog():
        return None
    panel = hardware_ui.HardwarePanel(App.ActiveDocument)
    Gui.Control.showDialog(panel)
    panel._take_result(row)
    return panel


def insert_entry(entry, doc=None):
    """Whatever it is, by who has it."""
    return core.provider_of(entry).insert(entry, doc or App.ActiveDocument)


# -- the facts of a part, typed ------------------------------------------------------------------------
class FactsDialog(QtWidgets.QDialog):
    """Name, Category and what else is known. `done(name, category, facts)` is called by OK; a LibraryError it raises is shown and the
    form stays open."""

    last = None

    def __init__(self, title, button, name, category, facts, done, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        FactsDialog.last = self
        self.setObjectName("Fission180MyLibraryForm")
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        self.done_ = done
        form = QtWidgets.QFormLayout(self)
        self.fields = {}
        self.name = self._line(form, tr("Name"), "name", name, "")
        self.category = QtWidgets.QComboBox()
        self.category.setObjectName("Fission180MyLibrary_category")
        self.category.setEditable(True)
        self.category.setToolTip(tr("Choose one or type a new one. A / makes one inside another: Fasteners/Metric"))
        self.category.addItems(category_names())
        self.category.setCurrentText(core.category_text(category or core.OTHER))
        form.addRow(tr("Category"), self.category)
        for key, label, hint in (
            ("supplier", tr("Supplier"), tr("Who sells it (optional)")),
            ("number", tr("Part number", about="the supplier's number of a bought part"), tr("The supplier's part number (optional)")),
            ("link", tr("Web page"), tr("https://... (optional)")),
            ("license", tr("License"), tr("What its maker allows, if you know it (optional)")),
            ("words", tr("Search words"), tr("More words to find it by (optional)")),
        ):
            self.fields[key] = self._line(form, label, key, facts.get(key, ""), hint)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180MyLibrary_factsMessage")
        self.message.setWordWrap(True)
        form.addRow(self.message)
        buttons = QtWidgets.QDialogButtonBox()
        self.ok = buttons.addButton(button, QtWidgets.QDialogButtonBox.AcceptRole)
        self.ok.setObjectName("Fission180MyLibrary_factsOK")
        self.cancel = buttons.addButton(tr("Cancel"), QtWidgets.QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        from . import dialog_enter

        dialog_enter.enter_button(self.ok)

    def _line(self, form, label, key, text, hint):
        line = QtWidgets.QLineEdit(text or "")
        line.setObjectName("Fission180MyLibrary_" + key)
        line.setPlaceholderText(hint)
        line.setMaxLength(core.MOST_FACT)
        form.addRow(label, line)
        return line

    def say(self, text, problem=False):
        self.message.setText(("⚠ " if problem else "") + text)

    @_safe
    def accept(self):
        name = self.name.text().strip()
        if not core.clean_name(name):
            raise LibraryError(tr("Give the part a name."))
        facts = {key: line.text().strip() for key, line in self.fields.items()}
        if facts["link"] and not core.clean_fact("link", facts["link"]):
            raise LibraryError(tr("A web page starts with https:// (or leave it empty)."))
        self.done_(name, self.category.currentText(), facts)
        super().accept()


def category_names():
    """The categories offered: the usual ones and the person's own."""
    own = [e for e in my_library.PROVIDER.categories()]
    return sorted(set(core.CATEGORIES) | set(own), key=lambda n: (n == core.OTHER, n.lower()))


def add_component(part=None):
    """The browser's "Add to My Library": the form, then the copy of the component (or body)."""
    from . import components, versions_ui

    part = part or _selected()
    if part is None:
        commands.tell(tr("Select a component or a body first: Add to My Library keeps a copy of it."))
        return None
    if not commands.finish_open_dialog():
        return None
    doc_name, name = part.Document.Name, part.Name
    facts = my_library.facts_of(part) if components.is_component(part) else {}

    def done(label, category, typed):
        doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
        again = doc.getObject(name) if doc is not None else None
        if again is None:
            raise LibraryError(tr("It was deleted before it could be added."))
        entry, notes = _waiting(lambda: my_library.add_component(again, label, category, **typed))
        commands.tell(tjoin(" ", [tr("{part} is in My Library.", part=entry.name), *notes]))

    dialog = FactsDialog(tr("Add to My Library"), tr("Add"), part.Label, core.OTHER, facts, done)
    versions_ui._show(dialog, "my-library-add")
    return dialog


def _selected():
    from . import components

    for one in Gui.Selection.getSelection():
        if components.is_component(one) or components.is_body(one):
            return one
        found = components.component_of(one)
        if found is not None:
            return found
    return None


@busy.says(tr("Reading the library"))
def _waiting(work):
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        return work()
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()


# -- the worker ------------------------------------------------------------------------------------------
class _Worker:
    """One background thread that looks at the folders and reads the pictures. Its answers wait in a queue."""

    def __init__(self):
        self.jobs, self.answers = queue.Queue(), queue.Queue()
        self.waiting = 0  # jobs whose answer the window has not taken yet
        self.thread = None

    def ask(self, name, work):
        self.waiting += 1
        self.jobs.put((name, work))
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._run, name="Fission180MyLibrary", daemon=True)
            self.thread.start()

    def _run(self):
        while True:
            name, work = self.jobs.get()
            try:
                self.answers.put((name, work(), None))
            except Exception as exc:  # (told on the window's thread)
                self.answers.put((name, None, exc))

    def take(self):
        """[(name, answer, exception)] that came since the last time."""
        found = []
        while True:
            try:
                found.append(self.answers.get_nowait())
                self.waiting -= 1
            except queue.Empty:
                return found


def _looks():
    """What to call to look at every provider's files (asked for here, called by the worker)."""
    found = []
    for provider in core.providers():
        index = getattr(provider, "index", None)
        look = index().refresh if index is not None else getattr(provider, "refresh", None)
        if look is not None:
            found.append(look)
    return found


def _refresh(looks):
    """True when one of them has something new."""
    new = False
    for look in looks:
        try:
            new = bool(look()) or new
        except Exception as exc:
            warn("My Library: %s" % exc)
    return new


# -- the window --------------------------------------------------------------------------------------------
class _Cards(QtWidgets.QListWidget):
    """The cards; Enter inserts, Delete removes."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.setObjectName("Fission180MyLibraryCards")
        self.setViewMode(QtWidgets.QListView.IconMode)
        self.setResizeMode(QtWidgets.QListView.Adjust)
        self.setMovement(QtWidgets.QListView.Static)
        self.setIconSize(QtCore.QSize(CARD, CARD))
        self.setGridSize(QtCore.QSize(CARD + 28, CARD + 52))
        self.setWordWrap(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)

    def keyPressEvent(self, event):
        try:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                self.window_.insert_chosen()
                return
            if event.key() == QtCore.Qt.Key_Delete:
                self.window_.remove_chosen()
                return
        except Exception as exc:
            warn("My Library: %s" % exc)
            return
        super().keyPressEvent(event)


class MyLibraryWindow(QtWidgets.QDialog):
    last = None

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        MyLibraryWindow.last = self
        self.setObjectName("Fission180MyLibrary")
        self.setWindowTitle(TITLE)
        self.setModal(False)
        self.setAcceptDrops(True)
        self.setMinimumSize(560, 380)
        self.resize(980, 620)
        self.worker = _Worker()
        self.entries = {}  # key -> entry, the ones shown
        self.pictures = {}  # (key, path, added) -> QPixmap or None
        self._asked = set()
        self._later = []  # entries whose picture is drawn on this thread, one at a time
        self._problem = ""
        self._build()
        self.poll = QtCore.QTimer(self)
        self.poll.setInterval(60)
        self.poll.timeout.connect(self._answers)
        self.soon = QtCore.QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(150)
        self.soon.timeout.connect(self.fill)
        my_library.on_changed(self._changed)

    # -- how it is built
    def _build(self):
        outer = QtWidgets.QVBoxLayout(self)
        bar = QtWidgets.QHBoxLayout()
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180MyLibrarySearch")
        self.search.setPlaceholderText(tr("Search: a name, a size, a part number ..."))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self.soon.start())
        self.search.installEventFilter(self)
        bar.addWidget(self.search, 1)
        self.add = QtWidgets.QPushButton(tr("Add File..."))
        self.add.setObjectName("Fission180MyLibraryAdd")
        self.add.setToolTip(tr("Keep a STEP or IGES file you downloaded, a design, or a KiCad or EAGLE part. You can also drop files on this window"))
        self.add.setAutoDefault(False)
        self.add.clicked.connect(lambda *_: self.add_file())
        bar.addWidget(self.add)
        self.more = QtWidgets.QToolButton()
        self.more.setObjectName("Fission180MyLibraryMore")
        self.more.setText(tr("Folder"))
        self.more.setToolTip(tr("Where My Library is kept"))
        self.more.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        menu = QtWidgets.QMenu(self.more)
        menu.addAction(tr("Change Folder...")).triggered.connect(lambda *_: self.change_folder())
        menu.addAction(tr("Use the Standard Folder")).triggered.connect(lambda *_: self.change_folder(""))
        menu.addAction(tr("Open the Folder")).triggered.connect(lambda *_: self.show_folder())
        libraries = _more_libraries()
        if libraries is not None:
            menu.addSeparator()
            menu.addAction(tr("Libraries on This Computer...")).triggered.connect(lambda *_: _said(lambda: libraries(self)))
        self.more.setMenu(menu)
        bar.addWidget(self.more)
        layout_items.add_layout(outer, bar)
        self.split = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.categories = QtWidgets.QTreeWidget()
        self.categories.setObjectName("Fission180MyLibraryCategories")
        self.categories.setHeaderHidden(True)
        self.categories.setRootIsDecorated(False)
        self.categories.setIndentation(14)
        self.categories.setMinimumWidth(150)
        self.categories.currentItemChanged.connect(lambda *_: self.fill())
        self.split.addWidget(self.categories)
        middle = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(middle)
        column.setContentsMargins(0, 0, 0, 0)
        self.empty = QtWidgets.QLabel("")
        self.empty.setObjectName("Fission180MyLibraryEmpty")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(QtCore.Qt.AlignCenter)
        self.empty.setMargin(24)
        column.addWidget(self.empty, 1)
        self.cards = _Cards(self)
        self.cards.itemSelectionChanged.connect(self._chosen)
        self.cards.itemDoubleClicked.connect(lambda *_: self.insert_chosen())
        column.addWidget(self.cards, 1)
        self.split.addWidget(middle)
        self.split.addWidget(self._details())
        for part, stretch in ((0, 0), (1, 1), (2, 0)):
            self.split.setStretchFactor(part, stretch)
        self.split.setSizes([180, 540, 240])
        outer.addWidget(self.split, 1)
        self.status = QtWidgets.QLabel("")
        self.status.setObjectName("Fission180MyLibraryStatus")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)

    def _details(self):
        side = QtWidgets.QWidget()
        side.setMinimumWidth(BIG + 32)
        whole = QtWidgets.QVBoxLayout(side)
        whole.setContentsMargins(6, 0, 0, 0)
        known = QtWidgets.QWidget()  # (scrolls in a low window: the buttons below always show)
        column = QtWidgets.QVBoxLayout(known)
        column.setContentsMargins(0, 0, 0, 0)
        self.picture = QtWidgets.QLabel()
        self.picture.setObjectName("Fission180MyLibraryPicture")
        self.picture.setAlignment(QtCore.Qt.AlignCenter)
        self.picture.setMinimumHeight(BIG)
        column.addWidget(self.picture)
        self.title = QtWidgets.QLabel("")
        self.title.setObjectName("Fission180MyLibraryName")
        self.title.setWordWrap(True)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        column.addWidget(self.title)
        self.facts = QtWidgets.QLabel("")
        self.facts.setObjectName("Fission180MyLibraryFactLines")
        self.facts.setWordWrap(True)
        self.facts.setTextFormat(QtCore.Qt.PlainText)
        self.facts.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        column.addWidget(self.facts)
        self.page = self._button(tr("Open Web Page"), tr("The supplier's page, in your own web browser"), self.open_page)
        column.addWidget(self.page)
        column.addStretch(1)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setObjectName("Fission180MyLibraryFacts")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(known)
        for one in (self.scroll.viewport(), known):  # (the window's own background, in every look)
            one.setAutoFillBackground(False)
        whole.addWidget(self.scroll, 1)
        self.insert = self._button(tr("Insert"), tr("Put a copy into the design; then place it with the arrows (or double-click the card)"), self.insert_chosen)
        self.insert.setDefault(True)
        whole.addWidget(self.insert)
        row = QtWidgets.QHBoxLayout()
        self.edit = self._button(tr("Edit..."), tr("Its name, category, supplier, part number ..."), self.edit_chosen)
        row.addWidget(self.edit)
        self.remove = self._button(tr("Remove"), tr("Take it out of My Library. It goes to the library's trash folder; designs that use it keep their copy"), self.remove_chosen)
        row.addWidget(self.remove)
        layout_items.add_layout(whole, row)
        return side

    def _button(self, text, tip, slot):
        button = QtWidgets.QPushButton(text)
        button.setObjectName("Fission180MyLibrary" + text.replace(".", "").replace(" ", ""))
        button.setToolTip(tip)
        button.setAutoDefault(False)
        button.clicked.connect(lambda *_: slot())
        return button

    # -- what it shows
    def say(self, text, problem=False):
        self._problem = text if problem else ""
        self.status.setText(("⚠ " if problem else "") + text)

    def busy(self):
        """Something is still being looked at, read or drawn (tests wait for this to end)."""
        return bool(self.worker.waiting or self._later or self.soon.isActive())

    def showEvent(self, event):
        super().showEvent(event)
        try:
            self.poll.start()
            self.fill_categories()
            self.fill()
            self.look()
            self.search.setFocus()
            self.search.selectAll()
        except Exception as exc:
            warn("My Library: %s" % exc)

    def hideEvent(self, event):
        super().hideEvent(event)
        try:
            self.poll.stop()
        except Exception as exc:
            warn("My Library: %s" % exc)

    def look(self):
        """The folder is looked at again, in the background."""
        looks = _looks()
        self.worker.ask("look", lambda: _refresh(looks))

    def _changed(self):
        """Something was added or removed (also from elsewhere)."""
        try:
            if self.isVisible():
                self.fill_categories()
                self.fill()
        except RuntimeError:  # (the window is gone)
            my_library.forget(self._changed)

    @_safe
    def _answers(self):
        for name, answer, problem in self.worker.take():
            if name == "look":
                if answer:
                    self.fill_categories()
                    self.fill()
                elif not self.entries:
                    self._empty_words()
                self._count()
            elif problem is None:
                self._picture_came(name, answer)
        if self._later:
            entry = self._later.pop(0)
            try:
                self._picture_came(_mark(entry), core.provider_of(entry).picture(entry, BIG))
            except Exception as exc:
                log("My Library: no picture of %s (%s)" % (entry.name, exc))
                self._picture_came(_mark(entry), None)

    def chosen_category(self):
        """(kind or None, category or "")."""
        item = self.categories.currentItem()
        return item.data(0, ROLE) if item is not None else (None, "")

    def fill_categories(self):
        before = tuple(self.chosen_category())
        self.categories.blockSignals(True)
        try:
            self.categories.clear()
            chosen = self._category(None, tr("All parts"), (None, ""))
            for kind, label in (("mechanical", tr("Mechanical")), ("electronic", tr("Electronic"))):
                if not core.providers(kind):
                    continue
                top = self._category(None, label, (kind, ""))
                top.setExpanded(True)
                chosen = top if before == (kind, "") else chosen
                for name, count in core.categories(kind).items():
                    shown = core.category_text(name, " / " if count else "/", kind)
                    if count:
                        shown = tfmt("{category}  ({count})", category=shown, count=count)
                    item = self._category(top, shown, (kind, name))
                    chosen = item if before == (kind, name) else chosen
            self.categories.setCurrentItem(chosen)
        finally:
            self.categories.blockSignals(False)

    def _category(self, parent, text, data):
        item = QtWidgets.QTreeWidgetItem([text])
        item.setData(0, ROLE, data)
        item.setToolTip(0, text)
        item.setSizeHint(0, QtCore.QSize(0, self.fontMetrics().height() + 8))
        if parent is None:
            self.categories.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    @_safe
    def fill(self):
        """The cards of what is searched for."""
        self.soon.stop()
        kind, category = self.chosen_category()
        words = self.search.text().strip()
        found = core.search(words, category, kind, MOST_CARDS)
        if not words and kind is None:  # (Fission 180's own and other libraries' thousands: when searched for, or in their category)
            found = [e for e in found if e.origin == core.MINE]
        before = self.chosen()
        self.entries = {e.key: e for e in found}
        self._later = []
        self.cards.blockSignals(True)
        try:
            self.cards.clear()
            for entry in found:
                item = QtWidgets.QListWidgetItem(self._icon(entry), entry.name)
                item.setData(ROLE, entry.key)
                item.setToolTip(tjoin(" - ", [t for t in (entry.name, entry.supplier, entry.number, entry.note) if t]))
                item.setTextAlignment(QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop)
                self.cards.addItem(item)
                if before is not None and entry.key == before.key:
                    self.cards.setCurrentItem(item)
        finally:
            self.cards.blockSignals(False)
        self.cards.setVisible(bool(found))
        self.empty.setVisible(not found)
        self._empty_words()
        self._chosen()
        if not self._problem:
            self._count()

    def _count(self):
        if self._problem:
            return
        mine = len([e for e in self.entries.values() if e.origin == core.MINE])
        count = len(self.entries)
        text = trn("{n} part", "{n} parts", count) if count else ""
        if count >= MOST_CARDS:
            text = trn(
                "The first {n} part: type a word to find the others",
                "The first {n} parts: type a word to find the others",
                count,
            )
        elif count == mine and self.chosen_category()[0] is None and not self.search.text().strip():
            text = (
                trn(
                    "{n} part of your own (a search finds the standard ones too)",
                    "{n} parts of your own (a search finds the standard ones too)",
                    count,
                )
                if count
                else tr(
                    "of your own (a search finds the standard ones too)",
                    about="said about the parts of a library that is still empty",
                )
            )
        elif 0 < mine < count:
            text = trn("{n} part, {mine} of them yours", "{n} parts, {mine} of them yours", count, mine=mine)
        kept = tr("Kept in {folder}", folder=my_library.root())
        self.status.setText(tjoin("  -  ", [text, kept]) if text else kept)

    def _empty_words(self):
        if self.search.text().strip():
            self.empty.setText(tr("Nothing found for “{search}”. Try fewer words, a size (M5) or a part number.", search=self.search.text().strip()))
        elif self.worker.waiting:
            self.empty.setText(tr("Looking ..."))
        else:
            self.empty.setText(
                tr("There is nothing here yet.\n\nDrop a STEP file from a supplier on this window, or click Add File. "
                "In a design, right-click a component in the browser and choose Add to My Library.")
            )

    # -- pictures
    def _icon(self, entry):
        mark = _mark(entry)
        if mark not in self.pictures:
            self._ask_picture(entry)
        picture = self.pictures.get(mark)
        return QtGui.QIcon(_card(picture or _standard_picture(entry, CARD // 2)))

    def _ask_picture(self, entry):
        mark = _mark(entry)
        try:
            provider = core.provider_of(entry)
        except LibraryError:
            return
        if getattr(provider, "picture", None) is None:
            self.pictures[mark] = None
        elif entry.kind == "mechanical":
            if mark not in self._asked:
                self._asked.add(mark)
                self.worker.ask(mark, lambda: provider.picture(entry, BIG))
        else:  # (drawn with Qt: here, one at each tick)
            self._later.append(entry)

    def _picture_came(self, mark, picture):
        self._asked.discard(mark)
        pixmap = None
        if isinstance(picture, (bytes, bytearray)):
            pixmap = QtGui.QPixmap()
            if not pixmap.loadFromData(QtCore.QByteArray(bytes(picture))):
                pixmap = None
        elif isinstance(picture, QtGui.QImage) and not picture.isNull():
            pixmap = QtGui.QPixmap.fromImage(picture)
        self.pictures[mark] = pixmap
        if pixmap is None:
            return
        for row in range(self.cards.count()):
            item = self.cards.item(row)
            entry = self.entries.get(item.data(ROLE))
            if entry is not None and _mark(entry) == mark:
                item.setIcon(QtGui.QIcon(_card(pixmap)))
        chosen = self.chosen()
        if chosen is not None and _mark(chosen) == mark:
            self._show_big(chosen)

    def _show_big(self, entry):
        picture = self.pictures.get(_mark(entry))
        if picture is None:
            self.picture.setPixmap(_standard_picture(entry, BIG // 2))
        else:
            self.picture.setPixmap(picture.scaled(BIG, BIG, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))

    # -- the part chosen
    def chosen(self):
        found = self.cards.selectedItems()
        return self.entries.get(found[0].data(ROLE)) if found else None

    def choose(self, key):
        """The card of a key is chosen (tests, and a part just added)."""
        for row in range(self.cards.count()):
            if self.cards.item(row).data(ROLE) == key:
                self.cards.setCurrentRow(row)
                self.cards.scrollToItem(self.cards.item(row))
                return True
        return False

    @_safe
    def _chosen(self):
        entry = self.chosen()
        mine = entry is not None and entry.origin == core.MINE
        editable = mine and entry.kind == "mechanical"
        self.insert.setEnabled(entry is not None and not entry.note)
        for button, shown in ((self.edit, editable), (self.remove, mine), (self.page, bool(entry and entry.link))):
            button.setVisible(shown)
        if entry is None:
            self.picture.setPixmap(QtGui.QPixmap())
            self.title.setText("")
            self.facts.setText(tr("Choose a part to see what is known about it.") if self.entries else "")
            return
        self._show_big(entry)
        self.title.setText(entry.name)
        lines = [tr("Fission 180's own part")] if entry.origin == core.FISSION else [] if mine else [tr("From the library {library}", library=entry.origin)]
        lines.append(tr("Category: {category}", category=core.category_text(entry.category, " / ", entry.kind)))
        for name, label in FACT_LINES:
            value = getattr(entry, name)
            if value and not (name == "words" and entry.origin == core.FISSION):
                lines.append(tfmt("{name}: {value}", name=label, value=value))
            elif name in ("supplier", "license") and mine:
                lines.append(tr("{name}: not stated", name=label))
        if entry.note:
            lines.append("⚠ " + entry.note)
        self.facts.setText(tjoin("\n", lines))

    @_safe
    def insert_chosen(self):
        entry = self.chosen()
        if entry is None:
            raise LibraryError(tr("Choose a part first."))
        if entry.note:
            raise LibraryError(entry.note)
        self.say("")
        self.close()  # (its place is the design's now: Move, or the pointer on the schematic)
        try:
            return insert_entry(entry)
        except Exception:
            open_window()
            raise

    @_safe
    def open_page(self):
        entry = self.chosen()
        if entry is not None and entry.link:
            from . import hardware_catalog_ui

            hardware_catalog_ui.open_address(entry.link)

    @_safe
    def edit_chosen(self):
        entry = self.chosen()
        if entry is None:
            return None
        facts = {name: getattr(entry, name) for name in core.EDITABLE}

        def done(name, category, typed):
            new = my_library.change(entry, name, category, **typed)
            self.choose(new.key)

        dialog = FactsDialog(tr("Edit {name}", name=entry.name), tr("OK"), entry.name, entry.category, facts, done, self)
        return _show_over(dialog)

    @_safe
    def remove_chosen(self):
        entry = self.chosen()
        if entry is None or entry.origin != core.MINE:
            return
        text = tr("Take {part} out of My Library?\n\nIt goes to the library's trash folder. Designs that use it keep their own copy.", part=entry.name)
        if ASK is not None:
            yes = ASK(text)
        else:
            yes = QtWidgets.QMessageBox.question(self, TITLE, text) == QtWidgets.QMessageBox.Yes
        if yes:
            core.provider_of(entry).remove(entry)
            my_library.changed()
            self.say(tr("{part} was removed: it is in the library's trash folder.", part=entry.name))

    # -- adding
    @_safe
    def add_file(self):
        if FILE_PICKER is not None:
            paths = FILE_PICKER()
        else:
            paths, _filter = QtWidgets.QFileDialog.getOpenFileNames(
                self, tr("Add to My Library"), _downloads(),
                tr("Parts (*.step *.stp *.iges *.igs *.FCStd *.kicad_sym *.kicad_mod *.lbr *.zip *.STEP *.STP *.IGES *.IGS *.ZIP);;All files (*)"),
            )
        if paths:
            self.add_paths(list(paths))

    @_safe
    def add_paths(self, paths):
        """The files into the library, in the category chosen on the left; what each became is said below."""
        kind, category = self.chosen_category()
        facts = {"category": category} if category and kind == "mechanical" and category != my_library.Hardware.CATEGORY else {}
        self.say(tr("Adding ..."))
        report = _waiting(lambda: core.add_files(paths, **facts))
        my_library.changed()
        if report.added:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.fill_categories()
            self.fill()
            if not self.choose(report.added[-1].key):
                self.categories.setCurrentItem(self.categories.topLevelItem(0))
                self.choose(report.added[-1].key)
        self.say(report.text(), bool(report.refused))
        return report

    def _files_of(self, event):
        mime = event.mimeData()
        return [u.toLocalFile() for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []

    def dragEnterEvent(self, event):
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event):
        if self._files_of(event):
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = self._files_of(event)
        if not paths:
            event.ignore()
            return
        event.setDropAction(QtCore.Qt.CopyAction)
        event.accept()
        QtCore.QTimer.singleShot(0, lambda: self.add_paths(paths))

    # -- the folder
    @_safe
    def change_folder(self, folder=None):
        if folder is None:
            if FOLDER_PICKER is not None:
                folder = FOLDER_PICKER()
            else:
                folder = QtWidgets.QFileDialog.getExistingDirectory(self, tr("The folder My Library is kept in"), my_library.root())
            if not folder:
                return
        my_library.set_root(folder)
        self.pictures.clear()
        self.say("")
        self.look()

    @_safe
    def show_folder(self):
        folder = my_library.root()
        os.makedirs(folder, exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))

    def eventFilter(self, obj, event):
        """Down and Enter in the search go to the cards."""
        try:
            if obj is self.search and event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Down, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter
            ):
                if self.soon.isActive():
                    self.fill()
                if self.cards.count():
                    if not self.cards.selectedItems():
                        self.cards.setCurrentRow(0)
                    self.cards.setFocus()
                return True
        except Exception as exc:
            warn("My Library: %s" % exc)
        return False


def _mark(entry):
    """A part's picture is the one of this state of it."""
    return (entry.key, entry.path, entry.added, entry.source)


def _standard_picture(entry, size):
    name = "elec_library" if entry.kind == "electronic" else "hardware" if entry.origin == core.FISSION else "my_library"
    return ui_icon(name).pixmap(size, size)


def _card(picture):
    """A picture in the middle of a card's square, so that the names below stand in line."""
    if picture.width() > CARD or picture.height() > CARD:
        picture = picture.scaled(CARD, CARD, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
    card = QtGui.QPixmap(CARD, CARD)
    card.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(card)
    try:
        painter.drawPixmap((CARD - picture.width()) // 2, (CARD - picture.height()) // 2, picture)
    finally:
        painter.end()
    return card


def _more_libraries():
    """What opens the list of further electronic libraries (a KiCad's on this computer: read only), or None."""
    try:
        from . import electronics_my_library_ui

        return electronics_my_library_ui.show_libraries
    except Exception:
        return None


def _said(work):
    try:
        return work()
    except Exception as exc:
        warn("My Library: %s" % exc)
        return None


def _downloads():
    try:
        from . import hardware_catalog_ui

        return hardware_catalog_ui.downloads_folder()
    except Exception:
        return os.path.expanduser("~")


def _show_over(dialog):
    from . import versions_ui

    versions_ui._show(dialog, "my-library-facts")
    return dialog


def open_window(words=None, category=None):
    """The window, made once; it keeps what was searched for."""
    from . import versions_ui

    window = MyLibraryWindow.last
    try:
        window.objectName()
    except (AttributeError, RuntimeError):
        window = MyLibraryWindow()
    if words is not None:
        window.search.setText(words)
    versions_ui._show(window, "my-library")
    return window


class MyLibraryCommand:
    def GetResources(self):
        return {
            "MenuText": tr("My Library..."),
            "ToolTip": tr("Your own parts, for every design: keep the STEP files you download and the components you make, "
            "find them by name, size or part number, and insert a copy"),
            "Pixmap": ui_icon_path("my_library"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            open_window()
        except Exception as exc:
            warn("My Library failed to open: %s" % exc)


class AddToMyLibraryCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Add to My Library"),
            "ToolTip": tr("Keep a copy of the selected component or body in My Library, for other designs"),
            "Pixmap": ui_icon_path("my_library"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            add_component()
        except Exception as exc:
            warn("Add to My Library: %s" % exc)


COMMANDS = {"Fission180_MyLibrary": MyLibraryCommand, "Fission180_AddToMyLibrary": AddToMyLibraryCommand}
