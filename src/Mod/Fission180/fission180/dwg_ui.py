# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window that says what a DWG needs and helps to get it (gap G-32; dwg.py does the work)."""

import os

from . import commands, dwg, layout_items, warn
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tjoin, tr

PROGRAM_PICKER = None  # tests: a function returning the program's path


class ConverterDialog(QtWidgets.QDialog):
    """Why a DWG needs another program, where to get one, and Choose the Program for one that is
    not in its usual place. `after` runs once a converter is there."""

    def __init__(self, after=None):
        from . import versions_ui

        super().__init__(versions_ui._main())
        self.after = after
        self.setObjectName("Fission180DwgDialog")
        self.setWindowTitle(tr("DWG needs a free program"))
        self.setMinimumWidth(480)
        layout = QtWidgets.QVBoxLayout(self)
        words = QtWidgets.QLabel(
            tjoin(
                "\n\n",
                [
                    dwg.NEEDED,
                    tr(
                        "1. Get the ODA File Converter (free; Windows, Linux and Mac) and install it.\n"
                        "2. Come back here and click Try Again. Fission 180 finds it by itself."
                    ),
                    tr(
                        "LibreDWG (free, open source) works too: unpack it anywhere, then use Choose the "
                        "Program and pick dwg2dxf."
                    ),
                    tr(
                        "Without any of this: save the file as DXF in the program it comes from. DXF holds the "
                        "same drawing and needs nothing extra."
                    ),
                ],
            )
        )
        words.setObjectName("Fission180DwgWords")
        words.setWordWrap(True)
        layout.addWidget(words)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setObjectName("Fission180DwgMessage")
        layout.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        for text, name, slot in (
            (tr("Open ODA's Page"), "Fission180DwgOda", lambda: self._page(dwg.ODA_PAGE)),
            (tr("Open LibreDWG's Page"), "Fission180DwgLibre", lambda: self._page(dwg.LIBRE_PAGE)),
            (tr("Choose the Program..."), "Fission180DwgChoose", self._choose),
        ):
            button = QtWidgets.QPushButton(text)
            button.setObjectName(name)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, fn=slot: self._guarded(fn))
            row.addWidget(button)
        layout_items.add_layout(layout, row)
        buttons = QtWidgets.QDialogButtonBox()
        again = buttons.addButton(tr("Try Again"), QtWidgets.QDialogButtonBox.AcceptRole)
        again.setObjectName("Fission180DwgTry")
        again.setDefault(True)
        again.clicked.connect(lambda _=False: self._guarded(self._try))
        cancel = buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        cancel.setObjectName("Fission180DwgCancel")
        cancel.setAutoDefault(False)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _guarded(self, fn):
        try:
            fn()
        except Exception as exc:
            warn("DWG: %s" % exc)
            self.message.setText(str(exc))

    def _page(self, address):
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl(address)):
            self.message.setText(tr("The page could not be opened. Its address: {address}", address=address))

    def _choose(self):
        if PROGRAM_PICKER is not None:
            path = PROGRAM_PICKER()
        else:
            path, _f = QtWidgets.QFileDialog.getOpenFileName(
                self, tr("The DWG converter"), os.path.expanduser("~")
            )
        if not path:
            return
        if dwg.kind_of(path) is None:
            self.message.setText(
                tr("{file} is not one of the converters: pick ODAFileConverter, dwg2dxf (LibreDWG) or "
                "dwg2dwg (QCAD).", file=os.path.basename(path))
            )
            return
        dwg.set_program(path)
        self._try()

    def _try(self):
        if dwg.converter("dxf") is None and dwg.converter("dwg") is None:
            self.message.setText(
                tr("No converter was found yet. Is it installed? If you unpacked it into a folder of "
                "your own, use Choose the Program.")
            )
            return
        self.accept()
        commands.tell(
            tr("{program} is used for DWG files from now on.", program=os.path.basename((dwg.converter("dxf") or dwg.converter("dwg"))[1]))
        )
        if self.after is not None:
            QtCore.QTimer.singleShot(0, self.after)


def ask(after=None):
    from . import versions_ui

    dialog = ConverterDialog(after)
    versions_ui._show(dialog, "dwg")
    return dialog
