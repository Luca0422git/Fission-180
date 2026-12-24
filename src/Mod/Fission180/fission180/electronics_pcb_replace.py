# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window of Replace in the 2D PCB: another footprint with the same pins for the chosen parts (ecad/swap_footprint.py)."""

from .compat import QtCore, QtWidgets
from .ecad import swap_footprint
from .ecad.model import Fact
from .electronics_pcb_dialogs import Window

ROLE = QtCore.Qt.UserRole


class ReplaceWindow(Window):
    def __init__(self, editor, uids):
        super().__init__(editor, "Fission180ElecPcbReplace", "Replace", ok="Replace")
        from .electronics_sch_panels import Picture

        self.uids = uids
        those = [editor.thing(uid) for uid in uids]
        names = ", ".join(one.reference or one.name for one in those[:6]) + (" and %d more" % (len(those) - 6) if len(those) > 6 else "")
        now = sorted({one.name for one in those})
        head = QtWidgets.QLabel("%s: %s" % (names, ", ".join(now)))
        head.setWordWrap(True)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180ElecPcbReplaceSearch")
        self.search.setPlaceholderText("Search footprints with the same pins")
        self.search.setClearButtonEnabled(True)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180ElecPcbReplaceList")
        self.list.setTextElideMode(QtCore.Qt.ElideRight)
        self.picture = Picture(high=150, limit=4e-5)
        self.words = QtWidgets.QLabel("")
        self.words.setWordWrap(True)
        for one, stretch in ((head, 0), (self.search, 0), (self.list, 3), (self.picture, 2), (self.words, 0)):
            self.over.addWidget(one, stretch)
        self.finish()
        self.many = [one for one in swap_footprint.choices(editor.design, uids) if [one.name] != now]
        self.search.textChanged.connect(lambda *_: self.fill())
        self.list.currentItemChanged.connect(lambda item, _old: self._show(item))
        self.list.itemDoubleClicked.connect(lambda *_: self._take())
        self.fill()
        self.resize(420, 560)

    def fill(self):
        words = self.search.text().lower().split()
        self.list.clear()
        for one in self.many:
            if all(word in ("%s %s" % (one.id, one.description)).lower() for word in words):
                item = QtWidgets.QListWidgetItem(one.name)
                item.setData(ROLE, one)
                item.setToolTip(one.description or one.name)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        else:
            self._show(None)

    def _show(self, item):
        from .electronics_sch_panels import footprint_scene

        one = item.data(ROLE) if item is not None else None
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(one is not None)
        if one is None:
            self.picture.show_scene(None)
            self.words.setText("No other footprint has the same pins." if not self.many else "Nothing found.")
            return
        self.picture.show_scene(footprint_scene(one))
        self.words.setText(one.description or one.name)

    def choose(self, name):
        for row in range(self.list.count()):
            if self.list.item(row).text() == name:
                self.list.setCurrentRow(row)
                return True
        return False

    def take(self):
        item = self.list.currentItem()
        if item is None:
            raise ValueError("Choose a footprint.")
        found, before = item.data(ROLE), self.editor.open_count
        self.change("Replace", lambda design: swap_footprint.replace(design, self.uids, found))
        more = self.editor.open_count - before
        words = "%s is there now." % found.name
        self.editor.say(Fact(words) if more <= 0 else words + " %d connection%s to route again: the airwires show them." % (more, "" if more == 1 else "s"))
