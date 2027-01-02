# SPDX-License-Identifier: LGPL-2.1-or-later
"""The words Qt puts into Fission 180's windows by itself (the buttons OK and Cancel, the menu of a field that is
typed into, the windows for files and colours), so that they are in the window's language too, whether or not Qt has
that language. The texts are Qt's own, letter by letter (that is how they are found); & stands before the key that
works with Alt. {the part of Qt: its texts}. i18n_qt.py hands them to Qt."""

from .i18n import tr

_FIELD = [
    tr("&Undo"), tr("&Redo"), tr("Cu&t"), tr("&Copy"), tr("&Paste"), tr("Delete"), tr("Select All"),
]  # fmt: skip

WORDS = {
    "QPlatformTheme": [
        tr("OK"), tr("Save"), tr("Save All"), tr("Open"), tr("&Yes"), tr("Yes to &All"), tr("&No"),
        tr("N&o to All"), tr("Abort"), tr("Retry"), tr("Ignore"), tr("Close"), tr("Cancel"), tr("Discard"),
        tr("Help"), tr("Apply"), tr("Reset"), tr("Restore Defaults"),
    ],
    "QWidgetTextControl": _FIELD + [tr("Copy &Link Location")],
    "QLineEdit": _FIELD,
    "QAbstractSpinBox": [tr("&Select All"), tr("&Step up"), tr("Step &down")],
    "QMessageBox": [tr("Show Details..."), tr("Hide Details...")],
    "QProgressDialog": [tr("Cancel")],
    "QInputDialog": [tr("Enter a value:")],
    "QMdiSubWindow": [
        tr("&Restore"), tr("&Move"), tr("&Size"), tr("Mi&nimize"), tr("Ma&ximize"), tr("Stay on &Top"), tr("&Close"),
    ],
    "QDockWidget": [tr("Close"), tr("Float")],
    "QFileDialog": [
        tr("Look in:"), tr("File &name:"), tr("Files of type:"), tr("&Open"), tr("&Save"), tr("&Choose"), tr("Back"),
        tr("Forward"), tr("Parent Directory"), tr("Create New Folder"), tr("Create a New Folder"), tr("&New Folder"),
        tr("New Folder"), tr("List View"), tr("Detail View", about="file window: names, sizes and dates in columns"), tr("Directory:"), tr("&Delete"), tr("&Rename"),
        tr("Show &hidden files"), tr("All Files (*)"), tr("Save As"), tr("Find Directory"), tr("Delete"),
    ],
    "QFileSystemModel": [
        tr("Name"), tr("Size", about="of a file, in bytes"), tr("Type"), tr("Kind"), tr("Date Modified"), tr("My Computer"), tr("Computer"),
    ],
    "QColorDialog": [
        tr("&Basic colors"), tr("&Custom colors"), tr("&Add to Custom Colors"), tr("&Pick Screen Color"),
        tr("Select Color"), tr("Hu&e:"), tr("&Sat:"), tr("&Val:"), tr("&Red:"), tr("&Green:"), tr("Bl&ue:"),
        tr("A&lpha channel:"), tr("&HTML:"),
    ],
    "QKeySequenceEdit": [tr("Press shortcut")],
}  # fmt: skip
