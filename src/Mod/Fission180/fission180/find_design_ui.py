# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window for designs that are not found any more (find_design.py does the work): it comes up
after a design opened whose inserted or derived designs are elsewhere now and could be found, and
from File/UTILITIES > Find Design, a component's or a Derive's right-click menu."""

import os

from . import commands, find_design, layout_items, warn
from .compat import QtCore, QtWidgets
from .i18n import tjoin, tr, trn

PICKER = None  # tests: a function returning the design file chosen
LEAVE = tr("Leave it for now")
CHOOSE = tr("Choose a file...")


class FindDesignDialog(QtWidgets.QDialog):
    """One row for each missing design: what it is called, where it was, and where it may be now.
    Connect takes the rows with a file chosen; the others stay as they are."""

    def __init__(self, doc, entries, found):
        from . import versions_ui

        super().__init__(versions_ui._main())
        self.doc_name = doc.Name
        self.entries = entries
        self.setObjectName("Fission180FindDesignDialog")
        self.setWindowTitle(tr("Designs not found"))
        self.setMinimumWidth(560)
        column = QtWidgets.QVBoxLayout(self)
        words = QtWidgets.QLabel(
            trn(
                "{design} uses a design that is not where it was. The parts keep their last shape. Say where it is now, "
                "and it is followed again.",
                "{design} uses {n} designs that are not where they were. The parts keep their last shape. Say where they "
                "are now, and they are followed again.",
                len(entries),
                design=doc.Label,
            )
        )
        words.setWordWrap(True)
        column.addWidget(words)
        self.boxes = []
        for entry, places in zip(entries, found):
            label = QtWidgets.QLabel(
                tr("{design}   (it was {path})", design=entry["name"], path=entry["path"])
            )
            label.setWordWrap(True)
            label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            column.addWidget(label)
            box = QtWidgets.QComboBox()
            box.setObjectName("Fission180FindDesign_%s" % entry["name"])
            for path, same in places:
                box.addItem(tr("{path}   (the same file)", path=path) if same else path, path)
            box.addItem(LEAVE, "")
            box.addItem(CHOOSE, None)
            sure = [path for path, same in places if same]
            pick = 0 if sure or len(places) == 1 else len(places)
            box.setCurrentIndex(pick)  # (two of that name and none the same: the person says which)
            box.activated.connect(lambda _i, b=box: self._chosen(b))
            box.kept = pick
            column.addWidget(box)
            self.boxes.append(box)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180FindDesignMessage")
        self.message.setWordWrap(True)
        column.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox()
        self.connect_button = buttons.addButton(tr("Connect", about="to a server"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.connect_button.setObjectName("Fission180FindDesignConnect")
        self.connect_button.setDefault(True)
        self.connect_button.clicked.connect(lambda _=False: self._connect())
        later = buttons.addButton(tr("Not Now"), QtWidgets.QDialogButtonBox.RejectRole)
        later.setObjectName("Fission180FindDesignLater")
        later.setAutoDefault(False)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)
        self._able()

    def _able(self):
        self.connect_button.setEnabled(any(box.currentData() for box in self.boxes))

    def _chosen(self, box):
        try:
            if box.currentIndex() == box.findText(CHOOSE):
                path = pick_file()
                if path:
                    at = box.findData(path)
                    if at < 0:
                        box.insertItem(0, path, path)
                        at = 0
                    box.setCurrentIndex(at)
                else:
                    box.setCurrentIndex(box.kept)
            box.kept = box.currentIndex()
            self.message.setText("")
            self._able()
        except Exception as exc:
            warn("find design: %s" % exc)

    def _connect(self):
        """Every row with a file; the window stays with the reason when one could not be."""
        from . import versions_ui

        try:
            doc = versions_ui._document(self.doc_name)
            if doc is None:
                self.reject()
                return
            if not commands.finish_open_dialog():
                return
            done, left, refused = [], [], []
            for entry, box in zip(self.entries, self.boxes):
                path = box.currentData()
                if not path or not box.isEnabled():
                    continue
                try:
                    find_design.connect(doc, entry, path)
                    done.append(entry["name"])
                    box.setEnabled(False)
                except Exception as exc:
                    refused.append(str(exc))
                    left.append(entry["name"])
            _refresh(doc)
            if done:
                commands.tell(
                    tr("{designs} found again and followed. Save {design} to keep it so.", designs=", ".join(done), design=doc.Label)
                )
            if refused:
                self.message.setText(tjoin("\n", refused))
                return
            self.accept()
        except Exception as exc:
            warn("find design: %s" % exc)
            self.message.setText(str(exc))


def pick_file():
    from . import versions_ui

    if PICKER is not None:
        return PICKER()
    path, _filter = QtWidgets.QFileDialog.getOpenFileName(
        versions_ui._main(), tr("Find Design"), versions_ui.project_folder(), tr("Designs (*.FCStd *.fcstd)")
    )
    return os.path.normpath(path) if path else None


def _refresh(doc):
    try:
        from . import derive_ui, exchange_ui

        derive_ui.check_doc(doc, tell=False)
        exchange_ui._refresh_browser()
    except Exception as exc:
        warn("find design: %s" % exc)


def offer(doc, always=False, only=None):
    """The window for `doc` when something of it is missing: after opening only when a file was
    found that it could be; `always` (the command): in every case. `only`: the object (component
    or Derive) that was right-clicked. The dialog, or None."""
    from . import versions_ui

    entries = find_design.missing(doc)
    if only is not None:
        entries = [e for e in entries if only.Name in e["links"] + e["derives"]]
    if not entries:
        if always:
            commands.tell(tr("Nothing is missing: every design {design} uses is found.", design=doc.Label))
        return None
    folders = find_design.folders(doc)
    found = [find_design.candidates(e, folders, doc.FileName) for e in entries]
    if not always and not any(found):
        return None
    return versions_ui._show(FindDesignDialog(doc, entries, found), "find:" + doc.Name)
