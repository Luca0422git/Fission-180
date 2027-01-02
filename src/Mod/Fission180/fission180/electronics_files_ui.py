# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import Electronics and Export KiCad Project: the commands and their dialogs (the work: electronics_files.py)."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, electronics, electronics_files, electronics_ui, ui_icon_path, warn
from .compat import QtWidgets
from .electronics_files import FileError, active
from .i18n import tr

# Tests put a function here instead of a dialog: () -> path; (start folder) -> folder; ([file names], folder) -> bool
IMPORT_PICKER = None
FOLDER_PICKER = None
ASK_REPLACE = None
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
IMPORT_FILTER = (
    tr("KiCad and EAGLE files (*.kicad_pro *.kicad_sch *.kicad_pcb *.pro *.sch *.brd *.kicad_sym *.kicad_mod *.lib *.lbr *.zip);;"
    "KiCad designs (*.kicad_pro *.kicad_sch *.kicad_pcb *.pro *.sch);;KiCad libraries (*.kicad_sym *.kicad_mod *.lib);;Parts of a website (*.zip);;"
    "EAGLE files (*.sch *.brd *.lbr);;All files (*)")
)


def _pick_folder(start):
    if FOLDER_PICKER is not None:
        return FOLDER_PICKER(start)
    from . import export_ui

    return export_ui._folder_dialog(tr("Export KiCad Project: choose a folder"), start)


def _may_replace(names, folder):
    if ASK_REPLACE is not None:
        return ASK_REPLACE(names, folder)
    shown = "\n".join(names[:12])
    if len(names) > 12:
        shown = tr("{names}\n... and {count} more", names=shown, count=len(names) - 12)
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, tr("Export KiCad Project"),
                                tr("These files are in {folder} already and would be replaced:\n\n{files}", folder=folder, files=shown),
                                parent=Gui.getMainWindow())  # fmt: skip
    replace = box.addButton(tr("Replace"), QtWidgets.QMessageBox.AcceptRole)
    box.setDefaultButton(box.addButton(QtWidgets.QMessageBox.Cancel))
    box.exec_() if hasattr(box, "exec_") else box.exec()
    return box.clickedButton() is replace


def export_kicad(obj):
    """Asks for the folder, then writes. The report, or None."""
    from .ecad.kicad import project

    name = project.safe_name(electronics.read(obj).name or obj.Label)
    prefs = App.ParamGet(PREFS)
    start = prefs.GetString("LastKiCadFolder", "") or os.path.dirname(obj.Document.FileName or "") or os.path.expanduser("~")
    picked = _pick_folder(start)
    if not picked:
        return None
    prefs.SetString("LastKiCadFolder", picked)
    return electronics_files.export_kicad(obj, electronics_files.export_folder(picked, name), _may_replace)


def pick_import():
    if IMPORT_PICKER is not None:
        return IMPORT_PICKER()
    prefs = App.ParamGet(PREFS)
    start = prefs.GetString("LastElectronicsFolder", "") or os.path.expanduser("~")
    path, _ = QtWidgets.QFileDialog.getOpenFileName(Gui.getMainWindow(), tr("Import Electronics"), start, IMPORT_FILTER)
    if path:
        prefs.SetString("LastElectronicsFolder", os.path.dirname(path))
    return path or None


class ImportCommand:
    def GetResources(self):
        return {"MenuText": tr("Import Electronics"), "Pixmap": ui_icon_path("elec_import"),
                "ToolTip": tr("Bring a KiCad or EAGLE design, or a library, into the design that is open")}  # fmt: skip

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if not commands.finish_open_dialog():
                return
            path = pick_import()
            if path:
                electronics_files.import_into(App.ActiveDocument, path)
        except FileError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("Import Electronics failed: %s" % exc)
            commands.tell(tr("The file could not be imported: {error}", error=str(exc)))


class ExportKiCadCommand:
    def GetResources(self):
        return {"MenuText": tr("Export KiCad Project"), "Pixmap": ui_icon_path("elec_export_kicad"),
                "ToolTip": tr("Write the electronics design as a KiCad project: schematic, board, rules and libraries")}  # fmt: skip

    def IsActive(self):
        try:
            return App.ActiveDocument is not None and active() is not None
        except Exception:
            return False

    def Activated(self):
        try:
            obj = active()
            if obj is None:
                commands.tell(electronics_ui.NO_DESIGN)
            elif commands.finish_open_dialog():
                export_kicad(obj)
        except FileError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("Export KiCad Project failed: %s" % exc)
            commands.tell(tr("The KiCad project was not written: {error}", error=str(exc)))


COMMANDS = {
    "Fission180_ElecImport": ImportCommand,
    "Fission180_ElecExportKiCad": ExportKiCadCommand,
}
