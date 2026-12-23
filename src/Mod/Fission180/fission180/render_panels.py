# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace's dialogs: Render (a picture file) and Scene Settings (saved in the
design), and the window that shows a finished picture. The work is in render.py; what is read
and typed here goes through its checks. Never lets an exception out of a timer or a handler."""

import json
import os
import time

import FreeCADGui as Gui

from . import commands, layout_items, log, render, render_configurations, taskui, ui_icon, warn
from . import render_core as core
from . import render_images as images
from .bodypick import ERROR_STYLE
from .compat import QtCore, QtGui, QtWidgets
from .number_box import NumberBox, WholeBox

PREFIX = "Fission180Render_"
HINT_STYLE = "color: #b8c4d0;"
POLL_MS = 40
SAVE_PICKER = [None]  # tests: a function(proposed path) -> path, instead of the file dialog
LONG_SIDES = (  # Picture Size: (name, pixels of the longer side; None: as the 3D view)
    ("As the 3D View", None),
    ("Small", 800),
    ("Medium", 1280),
    ("Large", 1920),
    ("Very Large (4K)", 3840),
    ("Custom", "custom"),
)
ENVIRONMENT_NAMES = {key: row[0] for key, row in images.ENVIRONMENTS.items()}
CAMERA_NAMES = {
    "view": "As the 3D View",
    "orthographic": "Orthographic",
    "perspective": "Perspective",
}
BACKGROUND_NAMES = {"color": "Solid Color", "environment": "Environment"}
SHAPE_NAMES = {"view": "As the 3D View", "1:1": "Square 1:1"}
PREVIEW_WAIT = 0.35  # seconds without a change before the little picture is made again
PREVIEW_TRIANGLES = 600000  # more: no little picture (it would take too long each time)
PREVIEW_SIZE = (300, 200)  # the most it fills, in points
_LAST = {  # this session's choices
    "size": "Medium",
    "pixels": None,  # Custom: its width and height
    "quality": "standard",
    "transparent": False,
    "scale": render_configurations.SAME,
}
_GOING = {"job": None, "timer": None}  # a picture whose dialog went
_WINDOW = [None]  # the finished picture's window


def view_of(doc):
    """The design's 3D view, or None."""
    try:
        gdoc = Gui.getDocument(doc.Name)
        view = gdoc.ActiveView
        if hasattr(view, "getCameraNode"):
            return view
        found = gdoc.mdiViewsOfType("Gui::View3DInventor")
        return found[0] if found else None
    except Exception:
        return None


def view_size(doc):
    try:
        width, height = view_of(doc).getSize()
        return max(16, int(width)), max(16, int(height))
    except Exception:
        return 1280, 720


def current_panel(kind=None):
    """The workspace's dialog open now (of a class, when given), or None."""
    panel = taskui.current()
    if panel is None or getattr(panel, "_closed", True) or not getattr(panel, "render_dialog", False):
        return None
    return panel if kind is None or isinstance(panel, kind) else None


def _open(panel_class, doc):
    from . import bodies_panel

    if not commands.finish_open_dialog():
        return None
    try:
        return bodies_panel._open(panel_class, doc)
    except render.RenderError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        warn("%s could not open: %s" % (panel_class.title, exc))
    return None


def open_render(doc):
    return _open(RenderPanel, doc)


def open_scene(doc):
    return _open(ScenePanel, doc)


class _Dialog(taskui.Panel):
    render_dialog = True
    DESIGN_UNIT_TEXTS = False  # (pixels, a lens in mm: nothing here is a length of the design)

    def named(self, widget, key):
        widget.setObjectName(PREFIX + key)
        return widget

    def feature(self):
        return None

    def choice(self, key, rows, current):
        """A list to choose from: rows of (value, name, tip)."""
        box = self.named(QtWidgets.QComboBox(), key)
        for value, name, tip in rows:
            box.addItem(name, value)
            if tip:
                box.setItemData(box.count() - 1, tip, QtCore.Qt.ToolTipRole)
        box.setCurrentIndex(max(0, box.findData(current)))
        return box


# -- Render ----------------------------------------------------------------------------------------
class RenderPanel(_Dialog):
    title = "Render"
    icon = "render_picture"

    def __init__(self, doc):
        super().__init__(doc, "Render")
        self.job = None
        self._replace = None  # the file that is there already and may be replaced
        self._first = True
        self.scene = render.scene_settings(doc)
        self.size = self.choice("size", [(n, n, "") for n, _side in LONG_SIDES], _LAST["size"])
        self.size.currentIndexChanged.connect(lambda *_a: self._size_changed())
        self.layout.addRow("Picture Size", self.size)
        self.width, self.height = self._pixels("width"), self._pixels("height")
        self.layout.addRow("Width", self.width)
        self.layout.addRow("Height", self.height)
        self.lock = self.named(QtWidgets.QCheckBox(), "lock")
        self.lock.setChecked(True)
        self.layout.addRow("Lock Aspect Ratio", self.lock)
        self.width.valueChanged.connect(lambda *_a: self._side_changed("width"))
        self.height.valueChanged.connect(lambda *_a: self._side_changed("height"))
        self.quality = self.choice(
            "quality", [(key, name, tip) for key, name, _n, tip in core.QUALITIES], _LAST["quality"]
        )
        self.layout.addRow("Quality", self.quality)
        self.transparent = self.named(QtWidgets.QCheckBox(), "transparent")
        self.transparent.setChecked(_LAST["transparent"])
        self.transparent.setToolTip("The background is left out: the picture can be laid on another one")
        self.layout.addRow("Transparent Background", self.transparent)
        self.rows = []  # the configurations to render, [] for the design as it is
        self._add_configurations()
        self.path = self.named(QtWidgets.QLineEdit(render.default_path(doc)), "path")
        browse = self.named(QtWidgets.QPushButton("Browse..."), "browse")
        browse.clicked.connect(lambda *_a: self._safely(self._browse))
        row = QtWidgets.QWidget()
        box = QtWidgets.QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.path, 1)
        box.addWidget(browse)
        self.layout.addRow("Save As", row)
        self.info = self.named(QtWidgets.QLabel(""), "info")
        self.info.setWordWrap(True)
        self.info.setStyleSheet(HINT_STYLE)
        self.layout.addRow(self.info)
        self.progress = self.named(QtWidgets.QProgressBar(), "progress")
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)  # (white on white in the dark theme)
        self.stop_button = self.named(QtWidgets.QPushButton("Stop"), "stop")
        self.stop_button.setToolTip("Stop making the picture: nothing is saved")
        self.stop_button.clicked.connect(lambda *_a: self._safely(self.stop))
        self.working = QtWidgets.QWidget()
        box = QtWidgets.QHBoxLayout(self.working)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.progress, 1)
        box.addWidget(self.stop_button)
        self.layout.addRow(self.working)
        self.working.setVisible(False)
        self.fields = [self.size, self.width, self.height, self.lock, self.quality]
        self.fields += [self.transparent, self.path, browse, self.configurations, self.scale]
        self.poller = QtCore.QTimer()
        self.poller.setInterval(POLL_MS)
        self.poller.timeout.connect(lambda: self._safely(self._poll))
        self.finish_layout()
        self._size_changed()
        going = _taken_back()
        if going is not None:  # (the picture whose dialog went is shown again, with its Stop)
            self.path.setText(going.path)
            self._watch(going)

    def _safely(self, work, *args):
        try:
            return work(*args)
        except RuntimeError:
            return None  # (the dialog is gone)
        except Exception as exc:
            warn("Render: %s" % exc)
            return None

    # -- which configurations
    def _add_configurations(self):
        """Configurations and their scale: rows of a configured design only."""
        self.configurations = self.choice("configurations", [], None)
        self.scale = self.choice("scale", render_configurations.SCALES, _LAST["scale"])
        self.table = self._table()
        if self.table is None:
            return
        active = [r["name"] for r in self.table["rows"] if r["id"] == self.table["active"]][0]
        for value, name, tip in (
            ("active", "Active Only (%s)" % active, "One picture: the design as it is now"),
            ("all", "All (%d)" % len(self.table["rows"]), "A picture for each row of the table"),
            ("choose", "Choose...", "Tick the rows a picture is made of"),
        ):
            self.configurations.addItem(name, value)
            self.configurations.setItemData(self.configurations.count() - 1, tip, QtCore.Qt.ToolTipRole)
        # (activated: choosing "Choose..." again opens the table again)
        self.configurations.activated.connect(lambda *_a: self._safely(self._chosen))
        self.layout.addRow("Configurations", self.configurations)
        self.layout.addRow("Size in the Pictures", self.scale)
        self.scale.currentIndexChanged.connect(lambda *_a: self._say())
        self.scale.setEnabled(False)

    def _table(self):
        from . import configurations as conf

        try:
            return conf.load(self.doc) if conf.is_configured(self.doc) else None
        except Exception as exc:
            warn("Render: the configurations could not be read: %s" % exc)
            return None

    def _chosen(self):
        what = self.configurations.currentData()
        if what == "choose":
            self._choose()
        else:
            self._take([] if what == "active" else [r["id"] for r in self.table["rows"]])

    def _choose(self):
        """The table with a tick for each row; Cancel leaves what was chosen."""
        from . import configurations_ui

        dialog = configurations_ui.SelectDialog(
            self.doc,
            lambda rows: self._safely(self._take, rows),
            title="Configurations to Render",
            many=True,
        )
        for row in dialog.rows():
            if self.rows and row.data(0, configurations_ui.ROW) not in self.rows:
                row.setCheckState(0, QtCore.Qt.Unchecked)
        dialog.rejected.connect(lambda: self._safely(self._show_choice))
        configurations_ui._open["select"] = dialog
        dialog.open()

    def _take(self, rows):
        self.rows = list(rows)
        self._replace = None
        self._show_choice()
        self._say()

    def _show_choice(self):
        """The list says what is chosen: "2 of 5" stands on the entry that chooses."""
        many, every = len(self.rows), len(self.table["rows"])
        some = 0 < many < every
        self.configurations.setItemText(2, "%d of %d..." % (many, every) if some else "Choose...")
        self.configurations.setCurrentIndex(2 if some else 1 if many else 0)
        self.scale.setEnabled(bool(many))

    def _pixels(self, key):
        box = self.named(WholeBox(), key)
        box.setRange(core.MIN_PIXELS, core.MAX_PIXELS)
        box.setSuffix(" px")
        box.setKeyboardTracking(False)
        return box

    # -- its size
    def _set_sides(self, width, height):
        for box, value in ((self.width, width), (self.height, height)):
            box.blockSignals(True)
            box.setValue(max(core.MIN_PIXELS, min(core.MAX_PIXELS, int(round(value)))))
            box.blockSignals(False)
        self._ratio = float(width) / max(1.0, float(height))

    def _size_changed(self):
        long_side = dict(LONG_SIDES)[self.size.currentData()]
        custom = long_side == "custom"
        for box in (self.width, self.height, self.lock):
            box.setEnabled(custom)
        if not custom:
            view = view_size(self.doc)
            shape = core.SHAPES[self.scene["shape"]] or view
            if long_side is None:  # as big as the view shows it
                long_side = max(view)
            scale = long_side / float(max(shape))
            self._set_sides(shape[0] * scale, shape[1] * scale)
        elif self._first and _LAST["pixels"]:  # (else the boxes start at their smallest number)
            self._set_sides(*_LAST["pixels"])
        self._first = False
        self._ratio = self.width.value() / float(max(1, self.height.value()))
        self._say()

    def _side_changed(self, which):
        if self.lock.isChecked():
            ratio = self._ratio
            if which == "width":
                self._set_sides(self.width.value(), self.width.value() / ratio)
            else:
                self._set_sides(self.height.value() * ratio, self.height.value())
            self._ratio = ratio
        else:
            self._ratio = self.width.value() / float(max(1, self.height.value()))
        self._say()

    def _say(self):
        if self.rows:
            base = os.path.splitext(os.path.basename(self.path.text().strip()))[0]
            how = {
                render_configurations.SAME: "from the side the 3D view shows now; the camera stands where "
                "all of them fit in, so a longer part is longer in its picture",
                render_configurations.EACH: "from the side the 3D view shows now; the camera moves until "
                "each fills its picture",
                render_configurations.VIEW: "exactly as the 3D view stands now",
            }[self.scale.currentData()]
            self.info.setText(
                "%d picture%s, %s-<configuration>.png: %s. The design stays on its configuration."
                % (len(self.rows), "" if len(self.rows) == 1 else "s", base, how)
            )
            return
        self.info.setText(
            "The picture shows what the 3D view shows now, with the light and background of "
            "Scene Settings (%s)." % ENVIRONMENT_NAMES.get(self.scene["environment"], "")
        )

    def _browse(self):
        start = self.path.text().strip() or render.default_path(self.doc)
        picker = SAVE_PICKER[0]
        if picker is not None:
            chosen = picker(start)
        else:
            chosen, _filter = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), "Save the Picture", start, "PNG picture (*.png)"
            )
        if chosen:
            path = render.checked_path(chosen)
            self.path.setText(path)
            self._replace = path  # (the file dialog asked about a file of that name)

    # -- the picture
    def options(self):
        view = view_of(self.doc)
        if view is None:
            raise render.RenderError("The design's 3D view is not open.")
        return {
            "path": self.path.text().strip(),
            "width": self.width.value(),
            "height": self.height.value(),
            "quality": self.quality.currentData(),
            "transparent": self.transparent.isChecked(),
            "camera": render.camera_of_view(view),
        }

    def accept(self):
        """OK starts the picture; the dialog closes when it is saved."""
        if self.job is not None:
            return False
        try:
            options = self.options()
            path = render.checked_path(options["path"])
            if self.rows:
                there = render_configurations.replaced(self.doc, self.rows, path)
            else:
                there = path if os.path.exists(path) else None
            if there and self._replace != there:
                self._replace = there
                self.message.setText(
                    "⚠ %d files with these names are there already. Click OK again to replace them."
                    % len(there)
                    if self.rows and len(there) > 1
                    else "⚠ There is a file with this name already. Click OK again to replace it."
                )
                return False
            if self.rows:
                job = render_configurations.Run(self.doc, options, self.rows, self.scale.currentData())
            else:
                job = render.Job(self.doc, options)
        except (render.RenderError, OSError, ValueError) as exc:
            self.message.setText("⚠ %s" % exc)
            return False
        except Exception as exc:
            self.message.setText("⚠ %s" % exc)
            warn("Render: %s" % exc)
            return False
        _LAST.update(
            size=self.size.currentData(),
            pixels=(options["width"], options["height"]),
            quality=options["quality"],
            transparent=options["transparent"],
            scale=self.scale.currentData(),
        )
        self._watch(job)
        return False

    def _watch(self, job):
        self.job = job
        self.message.setText("")
        self.progress.setValue(0)
        self.working.setVisible(True)
        for widget in self.fields:
            widget.setEnabled(False)
        self._limit_ok(False)
        self.poller.start()

    def _limit_ok(self, allow):
        """OK greyed while a picture is being made."""
        try:
            button = taskui.dialog_button("accept", enabled_only=False)
            if button is not None:
                button.setEnabled(bool(allow))
        except Exception as exc:
            warn("Render: %s" % exc)

    def _poll(self):
        job = self.job
        if job is None:
            self.poller.stop()
            return
        done = job.poll()
        self.progress.setValue(int(round(job.progress * 1000)))
        seconds = int(job.elapsed)
        self.info.setText("%s... %d:%02d" % (job.message, seconds // 60, seconds % 60))
        if done:
            self._finished(job)

    def _finished(self, job):
        self.job = None
        self.poller.stop()
        if self._closed:
            return
        if job.state == "done":
            super().reject()  # (nothing of the design changed: the undo step is dropped)
            _show(job)
            return
        self._limit_ok(True)
        self.working.setVisible(False)
        for widget in self.fields:
            widget.setEnabled(True)
        self.scale.setEnabled(bool(self.rows))
        self._size_changed()
        self.message.setText("⚠ %s" % job.message if job.state == "failed" else job.message)

    def stop(self):
        """The Stop button: the picture is given up, the dialog stays."""
        if self.job is not None:
            self.job.cancel()
            self.job.wait(10.0)
            self._finished(self.job)

    def reject(self):
        job, self.job = self.job, None
        self.poller.stop()
        if job is not None:
            job.cancel()
            job.wait(10.0)
        return super().reject()

    def keep_rendering(self):
        """Another design or command takes the dialog's place: it goes, its picture goes on
        being made and says when it is saved. True when one was being made."""
        job, self.job = self.job, None
        self.poller.stop()
        if job is None or job.finished:
            return False
        if isinstance(job, render_configurations.Run) and job.stage == "model":
            # (the rows are made beside the design: not while another command changes it)
            job.cancel()
            job.wait(10.0)
            super().reject()
            commands.tell("The pictures were stopped before the first was made: another command was started.")
            return True
        while job.stage == "model" and not job.poll():  # (the design is read before it can change)
            pass
        _go_on(job)
        super().reject()
        commands.tell("The picture goes on being made; you are told when it is saved.")
        return True

    def finish(self):
        if not self.keep_rendering():
            self.reject()


def _go_on(job):
    _GOING["job"] = job
    if _GOING["timer"] is None:
        _GOING["timer"] = QtCore.QTimer()
        _GOING["timer"].setInterval(100)
        _GOING["timer"].timeout.connect(_going_poll)
    _GOING["timer"].start()


def _taken_back():
    """The job whose dialog went, for the dialog opened now (None: there is none)."""
    job, _GOING["job"] = _GOING["job"], None
    return job if job is not None and not job.finished else None


def _going_poll():
    try:
        job = _GOING["job"]
        if job is None:
            _GOING["timer"].stop()
            return
        if not job.poll():
            return
        _GOING["job"] = None
        _GOING["timer"].stop()
        if job.state == "done":
            _show(job)
        elif job.state == "failed":
            commands.tell("The picture was not made: %s" % job.message)
    except Exception as exc:
        warn("Render: %s" % exc)


def _show(job):
    """The window with what a finished job made: one picture, or those of the configurations."""
    if isinstance(job, render_configurations.Run):
        show_picture(job.files[0][1], job.files, job.failed)
    else:
        show_picture(job.path)


# -- the finished picture -------------------------------------------------------------------------
class PictureWindow(QtWidgets.QDialog):
    """A finished picture, as big as the screen allows (never bigger than it is). files: those of
    configurations, [(name, path)], to choose from; failed: [(name, why)] of those not made."""

    def __init__(self, path, files=(), failed=()):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180RenderPicture")
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setWindowIcon(ui_icon("workspace_render"))
        self.finished.connect(lambda *_a: _keys_back())
        outer = QtWidgets.QVBoxLayout(self)
        self.which = None
        if files:
            self.which = QtWidgets.QComboBox()
            self.which.setObjectName(PREFIX + "which")
            for name, file in files:
                self.which.addItem(name, file)
            self.which.currentIndexChanged.connect(lambda *_a: self._other())
            top = QtWidgets.QHBoxLayout()
            top.addWidget(QtWidgets.QLabel("Configuration"))
            top.addWidget(self.which)
            top.addStretch(1)
            layout_items.add_layout(outer, top)
        self.picture = QtWidgets.QLabel()
        self.picture.setObjectName(PREFIX + "picture")
        self.picture.setAlignment(QtCore.Qt.AlignCenter)
        outer.addWidget(self.picture, 1)
        self.words = QtWidgets.QLabel()
        self.words.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.words.setWordWrap(True)
        outer.addWidget(self.words)
        if failed:
            self.failed = QtWidgets.QLabel("⚠ " + render_configurations.told(failed))
            self.failed.setObjectName(PREFIX + "failed")
            self.failed.setWordWrap(True)
            self.failed.setStyleSheet(ERROR_STYLE)
            outer.addWidget(self.failed)
        self._load(path)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        folder = QtWidgets.QPushButton("Show in Folder")
        folder.setObjectName(PREFIX + "folder")
        folder.clicked.connect(lambda *_a: self._folder())
        close = QtWidgets.QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(lambda *_a: self.close())
        row.addWidget(folder)
        row.addWidget(close)
        layout_items.add_layout(outer, row)

    def _other(self):
        try:
            self._load(self.which.currentData())
        except Exception as exc:
            warn("Render: %s" % exc)

    def _load(self, path):
        self.path = path
        self.setWindowTitle(os.path.basename(path))
        picture = QtGui.QPixmap(path)
        size = (picture.width(), picture.height())
        if not picture.isNull():
            screen = self.screen() or QtWidgets.QApplication.primaryScreen()
            room = screen.availableGeometry().size() * 0.7
            sharp = self.devicePixelRatioF()
            fits = picture.size().scaled(room * sharp, QtCore.Qt.KeepAspectRatio)
            if fits.width() < picture.width():
                picture = picture.scaled(
                    fits, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
                )
            picture.setDevicePixelRatio(sharp)
        self.picture.setPixmap(picture)
        self.words.setText("%s\n%d x %d pixels" % (path, size[0], size[1]))

    def _folder(self):
        try:
            from . import versions_ui

            versions_ui._show_in_folder(self.path)
        except Exception as exc:
            warn("Render: %s" % exc)


def _keys_back():
    """The main window has the keyboard again. (Without this no window had it where the desktop does
    not see to it: a typed picture size was not taken, and Esc did nothing: 2026-12-23.)"""
    from .simulation_dialogs import give_back_focus

    give_back_focus()


def show_picture(path, files=(), failed=()):
    """The window with a finished picture (one: a new picture takes the place of the last), or
    with those of the configurations (PictureWindow)."""
    for file in [f for _name, f in files] or [path]:
        log("picture saved: %s" % file)
    try:
        old, _WINDOW[0] = _WINDOW[0], None
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass  # (closed by the person)
        window = PictureWindow(path, files, failed)
        _WINDOW[0] = window
        window.show()
        window.raise_()
        window.activateWindow()
        return window
    except Exception as exc:
        warn("Render: the picture's window: %s" % exc)
        commands.tell("Picture saved: %s" % path)
        return None


# -- Scene Settings --------------------------------------------------------------------------------
class ScenePanel(_Dialog):
    title = "Scene Settings"
    icon = "render_scene"

    def __init__(self, doc):
        super().__init__(doc, "Scene Settings")
        self.values = render.scene_settings(doc)
        v = self.values
        self._head("Environment")
        self.environment = self.choice(
            "environment",
            [(key, row[0], row[1]) for key, row in images.ENVIRONMENTS.items()],
            v["environment"],
        )
        self.layout.addRow("Environment", self.environment)
        self.rotation = self._number("rotation", " deg", 1, 15.0)
        self.layout.addRow("Rotation", self.rotation)
        self.brightness = self._number("brightness", " %", 0, 10.0)
        self.layout.addRow("Brightness", self.brightness)
        self.background = self.choice(
            "background", [(k, n, "") for k, n in BACKGROUND_NAMES.items()], v["background"]
        )
        self.layout.addRow("Background", self.background)
        self.color = self.named(QtWidgets.QPushButton(), "color")
        self.color.setToolTip("The background's color")
        self.color.clicked.connect(lambda *_a: self._safely(self._pick_color))
        self.layout.addRow("Color", self.color)
        self.ground = self._switch("ground", "The design stands on a floor that shows its shadow")
        self.layout.addRow("Ground Plane", self.ground)
        self.reflections = self._switch("reflections", "The floor is polished: it mirrors the design")
        self.layout.addRow("Reflections", self.reflections)
        self._head("Camera")
        self.camera = self.choice(
            "camera", [(k, n, "") for k, n in CAMERA_NAMES.items()], v["camera"]
        )
        self.layout.addRow("Camera", self.camera)
        self.focal_length = self._number("focal_length", " mm", 1, 5.0)
        self.focal_length.setToolTip("Short: a wide angle, strong perspective. Long: a flat, calm picture")
        self.layout.addRow("Focal Length", self.focal_length)
        self.exposure = self._number("exposure", " EV", 2, 0.25)
        self.exposure.setToolTip("One more: the picture is twice as bright")
        self.layout.addRow("Exposure", self.exposure)
        self.shape = self.choice(
            "shape", [(k, SHAPE_NAMES.get(k, k), "") for k in core.SHAPES], v["shape"]
        )
        self.layout.addRow("Aspect Ratio", self.shape)
        self.picture = self.named(QtWidgets.QLabel(""), "preview")
        self.picture.setAlignment(QtCore.Qt.AlignCenter)
        self.picture.setWordWrap(True)
        self.picture.setMinimumHeight(PREVIEW_SIZE[1])
        self.picture.setStyleSheet(HINT_STYLE)
        self.layout.addRow(self.picture)
        self.defaults = self.named(QtWidgets.QPushButton("Reset to Default"), "reset")
        self.defaults.clicked.connect(lambda *_a: self._safely(self._reset))
        self.layout.addRow(self.defaults)
        for box in (self.environment, self.background, self.camera, self.shape):
            box.currentIndexChanged.connect(lambda *_a: self._safely(self._changed))
        for box in (self.rotation, self.brightness, self.focal_length, self.exposure):
            box.valueChanged.connect(lambda *_a: self._safely(self._changed))
        for box in (self.ground, self.reflections):
            box.toggled.connect(lambda *_a: self._safely(self._changed))
        self.job = None
        self.parts = None  # the bodies, read by the first little picture
        self.shown = None  # what the little picture shows (_key)
        self._seen, self._since = None, 0.0
        self.no_preview = ""
        self.poller = QtCore.QTimer()
        self.poller.setInterval(POLL_MS)
        self.poller.timeout.connect(lambda: self._safely(self._tick))
        self.finish_layout()
        self._show()
        self.poller.start()

    # -- its fields
    def _safely(self, work, *args):
        try:
            return work(*args)
        except RuntimeError:
            return None  # (the dialog is gone)
        except Exception as exc:
            warn("Scene Settings: %s" % exc)
            return None

    def _head(self, text):
        label = QtWidgets.QLabel("<b>%s</b>" % text)
        self.layout.addRow(label)

    def _number(self, key, suffix, decimals, step):
        box = self.named(NumberBox(), key)
        box.setRange(*core.LIMITS[key])
        box.setDecimals(decimals)
        box.setSingleStep(step)
        box.setSuffix(suffix)
        box.setKeyboardTracking(False)
        box.setValue(self.values[key])
        return box

    def _switch(self, key, tip):
        box = self.named(QtWidgets.QCheckBox(), key)
        box.setToolTip(tip)
        box.setChecked(self.values[key])
        return box

    def _show(self):
        """The fields that mean something now, and the color on its button."""
        self.color.setEnabled(self.background.currentData() == "color")
        self.reflections.setEnabled(self.ground.isChecked())
        self.focal_length.setEnabled(self.camera.currentData() == "perspective")
        swatch = QtGui.QPixmap(48, 16)
        swatch.fill(QtGui.QColor.fromRgbF(*self.values["color"]))
        self.color.setIcon(QtGui.QIcon(swatch))
        self.color.setIconSize(QtCore.QSize(48, 16))
        self.color.setText(QtGui.QColor.fromRgbF(*self.values["color"]).name())

    def _changed(self):
        self.values.update(
            environment=self.environment.currentData(),
            rotation=self.rotation.value(),
            brightness=self.brightness.value(),
            background=self.background.currentData(),
            ground=self.ground.isChecked(),
            reflections=self.reflections.isChecked(),
            camera=self.camera.currentData(),
            focal_length=self.focal_length.value(),
            exposure=self.exposure.value(),
            shape=self.shape.currentData(),
        )
        self.message.setText("")
        self._show()

    def _reset(self):
        values = core.settings()
        for box in (self.environment, self.background, self.camera, self.shape):
            key = box.objectName()[len(PREFIX) :]
            box.setCurrentIndex(max(0, box.findData(values[key])))
        for box in (self.rotation, self.brightness, self.focal_length, self.exposure):
            box.setValue(values[box.objectName()[len(PREFIX) :]])
        self.ground.setChecked(values["ground"])
        self.reflections.setChecked(values["reflections"])
        self.values["color"] = values["color"]
        self._changed()

    def set_color(self, name):
        color = QtGui.QColor(name)
        if color.isValid():
            self.values["color"] = [round(c, 4) for c in (color.redF(), color.greenF(), color.blueF())]
            self._show()

    def _pick_color(self):
        before = list(self.values["color"])
        picker = QtWidgets.QColorDialog(QtGui.QColor.fromRgbF(*before), self.form)
        picker.setObjectName(PREFIX + "picker")
        picker.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        picker.setOption(QtWidgets.QColorDialog.DontUseNativeDialog, True)
        picker.setWindowTitle("Background Color")
        picker.currentColorChanged.connect(lambda c: self._safely(self.set_color, c.name()))

        def done(result):
            if result != QtWidgets.QDialog.Accepted:
                self.values["color"] = before
                self._show()

        picker.finished.connect(lambda result: self._safely(done, result))
        self._picker = picker
        picker.open()

    # -- the little picture
    def _key(self, camera):
        place = [camera.kind, camera.extent, list(camera.position), list(camera.forward), list(camera.up)]
        return json.dumps([self.values, place, view_size(self.doc)], sort_keys=True)

    def _tick(self):
        """Every turn: the little picture's job goes on; a change (a field, the 3D view turned)
        that has rested makes a new one."""
        if self._closed:
            return
        if self.no_preview:
            return
        view = view_of(self.doc)
        if view is None:
            return
        now = time.monotonic()
        key = self._key(render.camera_of_view(view))
        if key != self._seen:
            self._seen, self._since = key, now
            if self.job is not None and self.job.stage != "model":
                self.job.cancel()
        if self.job is not None:
            if self.job.poll():
                self._picture_made(self.job)
            return
        if key != self.shown and now - self._since >= PREVIEW_WAIT:
            self._start(key, render.camera_of_view(view))

    def _start(self, key, camera):
        reason = render.problem()
        if reason is not None:
            self._no_picture(reason)
            return
        shape = core.SHAPES[self.values["shape"]] or view_size(self.doc)
        sharp = self.form.devicePixelRatioF()
        scale = min(PREVIEW_SIZE[0] / float(shape[0]), PREVIEW_SIZE[1] / float(shape[1])) * sharp
        self.asked = key
        try:
            self.job = render.Job(
                self.doc,
                {
                    "preview": True,
                    "parts": self.parts,
                    "scene": dict(self.values),
                    "camera": camera,
                    "width": max(core.MIN_PIXELS, shape[0] * scale),
                    "height": max(core.MIN_PIXELS, shape[1] * scale),
                },
            )
        except render.RenderError as exc:
            self._no_picture(str(exc))
            return
        if self.picture.pixmap().isNull():
            self.picture.setText("Making a small picture...")

    def _picture_made(self, job):
        self.job = None
        if job.parts:
            self.parts = job.parts
            if sum(p.triangles for p in self.parts) > PREVIEW_TRIANGLES:
                self.parts = None
                self._no_picture(
                    "This design is too detailed for a small picture here: Render shows the settings."
                )
                return
        if job.state == "failed":
            self._no_picture(job.message)
            return
        if job.state != "done":
            return  # (a newer one is asked for)
        self.shown = self.asked
        pixels = job.pixels
        height, width = pixels.shape[:2]
        image = QtGui.QImage(
            pixels.tobytes(), width, height, 3 * width, QtGui.QImage.Format_RGB888
        ).copy()
        image.setDevicePixelRatio(self.form.devicePixelRatioF())
        self.picture.setPixmap(QtGui.QPixmap.fromImage(image))

    def _no_picture(self, why):
        self.no_preview = why
        self.picture.setPixmap(QtGui.QPixmap())
        self.picture.setText(why)

    # -- OK / Cancel
    def _end_preview(self):
        self.poller.stop()
        job, self.job = self.job, None
        if job is not None:
            job.cancel()
            job.wait(10.0)

    def accept(self):
        self._changed()
        try:
            render.change_scene(self.doc, self.values, step=None)
        except render.RenderError as exc:
            self.message.setText("⚠ %s" % exc)
            return False
        self._end_preview()
        return super().accept()

    def reject(self):
        self._end_preview()
        return super().reject()

