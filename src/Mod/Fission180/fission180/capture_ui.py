# SPDX-License-Identifier: LGPL-2.1-or-later
"""Capture Image (File > Capture Image), Fusion-style: the Image Options window (the image's
size: the view's own or a chosen one, Lock aspect ratio; a transparent background), then
where to save it (PNG, JPEG, TIFF, BMP). It replaces FreeCAD's own screenshot dialog in the
File menu. Sources: docs/fission180/parity/misc.md.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, ui_icon, ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .number_box import WholeBox
from .i18n import tfmt, tr

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
# Tests put a function(title, start, filter) -> path here instead of the save dialog.
SAVE_DIALOG = None
PRESETS = [
    ("view", tr("Current view size")),
    ((1280, 720), "1280 x 720 (HD)"),
    ((1920, 1080), "1920 x 1080 (Full HD)"),
    ((3840, 2160), "3840 x 2160 (4K)"),
    ("custom", tr("Custom")),
]
_state = {"dialog": None}


def view_size():
    try:
        view = Gui.ActiveDocument.ActiveView
        size = view.getSize()
        return int(size[0]), int(size[1])
    except Exception:
        return 1600, 1200


class ImageOptions(QtWidgets.QDialog):
    last = None

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        ImageOptions.last = self
        self.setObjectName("Fission180ImageOptions")
        self.setWindowTitle(tr("Image Options"))
        self.setWindowIcon(ui_icon("canvas"))
        form = QtWidgets.QFormLayout(self)
        self.preset = QtWidgets.QComboBox()
        self.preset.setObjectName("Fission180ImagePreset")
        for value, label in PRESETS:
            if value == "view":
                w, h = view_size()
                label = tfmt("{size} ({width} x {height})", size=label, width=w, height=h)
            self.preset.addItem(label, value)
        self.preset.currentIndexChanged.connect(lambda *_: _safely(self._preset_changed))
        form.addRow(tr("Image Resolution"), self.preset)
        self.width = WholeBox()
        self.width.setObjectName("Fission180ImageWidth")
        self.height = WholeBox()
        self.height.setObjectName("Fission180ImageHeight")
        for box in (self.width, self.height):
            box.setRange(16, 8192)
            box.setSuffix(" px")
            box.setKeyboardTracking(False)
        w, h = view_size()
        self.width.setValue(w)
        self.height.setValue(h)
        self.width.valueChanged.connect(lambda v: _safely(self._locked, "w", v))
        self.height.valueChanged.connect(lambda v: _safely(self._locked, "h", v))
        form.addRow(tr("Width"), self.width)
        form.addRow(tr("Height"), self.height)
        self.lock = QtWidgets.QCheckBox(tr("Lock aspect ratio"))
        self.lock.setObjectName("Fission180ImageLock")
        self.lock.setChecked(True)
        form.addRow("", self.lock)
        self.transparent = QtWidgets.QCheckBox(tr("Transparent background"))
        self.transparent.setObjectName("Fission180ImageTransparent")
        form.addRow("", self.transparent)
        self.antialias = QtWidgets.QCheckBox(tr("Anti-alias"))
        self.antialias.setChecked(True)
        self.antialias.setEnabled(False)
        self.antialias.setToolTip(
            tr("Images use the 3D view's anti-aliasing (Preferences > Graphics). (Not available "
            "in Fission 180 yet as a separate choice.)")
        )
        form.addRow("", self.antialias)
        self.normal = None
        if _neon():
            # Neon Lights only (Dark and Light keep their dialog exactly): the picture shows
            # the neon screen, Hologram included, unless this is ticked (design 6.6).
            self.normal = QtWidgets.QCheckBox(tr("Normal look"))
            self.normal.setObjectName("Fission180ImageNormalLook")
            self.normal.setToolTip(
                tr("Take the picture in the normal look (dark background, plain bodies) "
                "instead of Neon Lights")
            )
            form.addRow("", self.normal)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        form.addRow(self.message)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._ratio = w / float(max(1, h))
        self._quiet = False
        self.saved = None
        self._preset_changed()

    def _preset_changed(self):
        value = self.preset.currentData()
        custom = value == "custom"
        for box in (self.width, self.height):
            box.setEnabled(custom)
        self.lock.setEnabled(custom)
        if value == "view":
            w, h = view_size()
        elif isinstance(value, tuple):
            w, h = value
        else:
            return
        self._quiet = True
        try:
            self.width.setValue(w)
            self.height.setValue(h)
        finally:
            self._quiet = False
        self._ratio = w / float(max(1, h))

    def _locked(self, which, value):
        if self._quiet:
            return
        if not self.lock.isChecked():
            self._ratio = self.width.value() / float(max(1, self.height.value()))
            return
        self._quiet = True
        try:
            if which == "w":
                self.height.setValue(max(16, int(round(value / self._ratio))))
            else:
                self.width.setValue(max(16, int(round(value * self._ratio))))
        finally:
            self._quiet = False

    def accept(self):
        doc = App.ActiveDocument
        if doc is None or Gui.ActiveDocument is None:
            self.message.setText(tr("⚠ Open a design first."))
            return
        start = App.ParamGet(PREFS).GetString("LastImageFolder", "")
        if not start:
            try:  # (wave 7, shell) the design's folder, then the Data Panel's: never "home"
                from . import versions_ui

                start = versions_ui.start_folder(doc)
            except Exception:
                start = os.path.expanduser("~")
        start = os.path.join(start, (doc.Label or "Design") + ".png")
        filters = "PNG (*.png);;JPEG (*.jpg *.jpeg);;TIFF (*.tif *.tiff);;BMP (*.bmp)"
        if SAVE_DIALOG is not None:
            path = SAVE_DIALOG(tr("Capture Image"), start, filters)
        else:
            path, _f = QtWidgets.QFileDialog.getSaveFileName(self, tr("Capture Image"), start, filters)
        if not path:
            return  # back to the options, like Fusion's Cancel in the save dialog
        if not os.path.splitext(path)[1]:
            path += ".png"
        try:
            save(
                path,
                self.width.value(),
                self.height.value(),
                self.transparent.isChecked(),
                normal=self.normal is not None and self.normal.isChecked(),
            )
        except Exception as exc:
            self.message.setText(tr("⚠ The image could not be saved: {error}", error=exc))
            return
        App.ParamGet(PREFS).SetString("LastImageFolder", os.path.dirname(path))
        self.saved = path
        commands.tell(
            tr(
                "Saved {file} ({width} x {height}).",
                file=os.path.basename(path),
                width=self.width.value(),
                height=self.height.value(),
            )
        )
        super().accept()


def _safely(fn, *args):
    try:
        fn(*args)
    except Exception as exc:
        warn("Capture Image: %s" % exc)


def _neon():
    try:
        from . import theme

        return theme.is_neon()
    except Exception:
        return False


def save(path, width, height, transparent=False, normal=False, view=None):
    """The 3D view as an image file of width x height pixels; `normal`: in the normal look
    while Neon Lights is on (otherwise what is on screen). view: the 3D view to picture (the
    AI's design may not be the active one; default: the active design's)."""
    if view is None:
        view = Gui.ActiveDocument.ActiveView
    background = "Transparent" if transparent else "Current"
    if os.path.isfile(path):
        os.remove(path)  # the save dialog asked about replacing it: a failure must show
    if normal and _neon():
        from . import neon_view

        with neon_view.normal_look(App.ActiveDocument):
            view.saveImage(path, int(width), int(height), background)
    else:
        from . import view_effects

        with view_effects.in_pictures(view):  # the environment's light, shadows, reflection
            view.saveImage(path, int(width), int(height), background)
    if not os.path.isfile(path):
        raise IOError(tr("nothing was written"))
    log(
        "image %s saved (%d x %d%s)" % (path, width, height, ", transparent" if transparent else "")
    )
    return path


def show():
    if App.ActiveDocument is None or Gui.ActiveDocument is None:
        commands.tell(tr("Open a design first: Capture Image saves a picture of the 3D view."))
        return None
    dialog = ImageOptions()
    _state["dialog"] = dialog

    def closed(*_):
        from . import preferences_ui

        QtCore.QTimer.singleShot(0, preferences_ui.refocus_main)

    dialog.finished.connect(closed)
    dialog.setModal(False)
    dialog.show()
    return dialog


class CaptureImageCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Capture Image"),
            "ToolTip": tr("Save a picture of the 3D view (size, transparent background)"),
            "Pixmap": ui_icon_path("canvas"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            show()
        except Exception as exc:
            warn("Capture Image: %s" % exc)


COMMANDS = {"Fission180_CaptureImage": CaptureImageCommand}
