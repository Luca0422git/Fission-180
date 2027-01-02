# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace's dialogs: Render (a picture file) and Scene Settings (saved in the
design), and the window that shows a finished picture. The work is in render.py; what is read
and typed here goes through its checks. Never lets an exception out of a timer or a handler."""

import copy
import json
import os
import tempfile
import time

import FreeCADGui as Gui

from . import busy, commands, layout_items, log, os_files, render, render_configurations, render_surroundings
from . import screens, taskui, ui_icon, warn
from . import render_core as core
from . import render_images as images
from .bodypick import ERROR_STYLE
from .compat import QtCore, QtGui, QtWidgets
from .number_box import NumberBox, WholeBox
from .i18n import english, tfmt, tjoin, tr, trn

PREFIX = "Fission180Render_"
HINT_STYLE = "color: #b8c4d0;"
POLL_MS = 40
SAVE_PICKER = [None]  # tests: a function(proposed path) -> path, instead of the file dialog
PICTURE_KINDS = tr("PNG picture (*.png);;JPEG picture (*.jpg *.jpeg)")
OPEN_PICKER = [None]  # tests: a function() -> path of a picture to open
LONG_SIDES = (  # Picture Size: (name, pixels of the longer side; None: as the 3D view)
    (tr("As the 3D View"), None),
    (tr("Small"), 800),
    (tr("Medium", about="size of a picture"), 1280),
    (tr("Large"), 1920),
    (tr("Very Large (4K)"), 3840),
    (tr("Custom"), "custom"),
)
ENVIRONMENT_NAMES = {key: row[0] for key, row in images.ENVIRONMENTS.items()}
CAMERA_NAMES = {
    "view": tr("As the 3D View"),
    "orthographic": tr("Orthographic"),
    "perspective": tr("Perspective"),
}
BACKGROUND_NAMES = {"color": tr("Solid Color"), "environment": tr("Environment")}
SHAPE_NAMES = {"view": tr("As the 3D View"), "1:1": tr("Square 1:1")}
PREVIEW_SIZE = (300, 200)  # the most the little picture fills, in points
GENERATE_TIP = tr("Make a small picture of the design with these settings. A big design takes a while; you can go on meanwhile")
STOP_TIP = tr("Stop making the small picture")
_LAST = {  # this session's choices
    "size": "Medium",
    "pixels": None,  # Custom: its width and height
    "quality": "standard",
    "transparent": False,
    "scale": render_configurations.SAME,
}
_GOING = {"jobs": [], "timer": None}  # pictures whose dialog went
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


def ask_where(start):
    """The file dialog for a picture; "" when it was cancelled. A name typed without an ending gets the
    one of the kind chosen."""
    chosen, kind = QtWidgets.QFileDialog.getSaveFileName(
        Gui.getMainWindow(), tr("Save the Picture"), start, PICTURE_KINDS
    )
    if chosen and "*.jpg" in kind and not os.path.splitext(chosen)[1]:
        chosen += ".jpg"
    return chosen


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


def _so_far(doing, seconds):
    return tfmt("{doing}... {time}", doing=doing, time="%d:%02d" % (seconds // 60, seconds % 60))


# -- Render ----------------------------------------------------------------------------------------
class RenderPanel(_Dialog):
    title = tr("Render")
    icon = "render_picture"
    TURNING = False  # (the turntable's dialog is made of this one)

    def __init__(self, doc):
        super().__init__(doc, self.title)
        self.job = None
        self._replace = None  # the file that is there already and may be replaced
        self._first = True
        self.scene = render.scene_settings(doc)
        self._threads = None  # the bodies with a thread the picture does not show
        self.size = self.choice("size", [(english(n), n, "") for n, _side in LONG_SIDES], _LAST["size"])
        self.size.currentIndexChanged.connect(lambda *_a: self._size_changed())
        self.layout.addRow(tr("Picture Size"), self.size)
        self.width, self.height = self._pixels("width"), self._pixels("height")
        self.layout.addRow(tr("Width"), self.width)
        self.layout.addRow(tr("Height"), self.height)
        self.lock = self.named(QtWidgets.QCheckBox(), "lock")
        self.lock.setChecked(True)
        self.layout.addRow(tr("Lock Aspect Ratio"), self.lock)
        self.width.valueChanged.connect(lambda *_a: self._side_changed("width"))
        self.height.valueChanged.connect(lambda *_a: self._side_changed("height"))
        self.quality = self.choice(
            "quality", [(key, name, tip) for key, name, _n, tip in core.QUALITIES], _LAST["quality"]
        )
        self.layout.addRow(tr("Quality"), self.quality)
        self.transparent = self.named(QtWidgets.QCheckBox(), "transparent")
        self.transparent.setChecked(_LAST["transparent"])
        self.transparent.setToolTip(tr("The background is left out: the picture can be laid on another one"))
        self.layout.addRow(tr("Transparent Background"), self.transparent)
        self.picked_rows = []  # the configurations to render, [] for the design as it is
        self._add_configurations()
        self.more_fields = self._more_rows() or []
        self.path = self.named(QtWidgets.QLineEdit(self._default_path()), "path")
        browse = self.named(QtWidgets.QPushButton(tr("Browse...")), "browse")
        browse.clicked.connect(lambda *_a: self._safely(self._browse))
        row = QtWidgets.QWidget()
        box = QtWidgets.QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        self.path.setToolTip(self.path.text())  # (longer than the box: its end shows, this the whole)
        self.path.textChanged.connect(self.path.setToolTip)
        box.addWidget(self.path, 1)
        box.addWidget(browse)
        self.layout.addRow(tr("Save As"), row)
        self.info = self.named(QtWidgets.QLabel(""), "info")
        self.info.setWordWrap(True)
        self.info.setStyleSheet(HINT_STYLE)
        self.layout.addRow(self.info)
        self.progress = self.named(QtWidgets.QProgressBar(), "progress")
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)  # (white on white in the dark theme)
        self.stop_button = self.named(QtWidgets.QPushButton(tr("Stop")), "stop")
        self.stop_button.setToolTip(tr("Stop making the picture: nothing is saved"))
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
        self.fields += self.more_fields
        self.poller = QtCore.QTimer()
        self.poller.setInterval(POLL_MS)
        self.poller.timeout.connect(lambda: self._safely(self._poll))
        self.finish_layout()
        self._size_changed()
        going = _taken_back(doc, self.TURNING)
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

    def _more_rows(self):
        """Rows of a dialog made of this one (render_turntable_ui), before the file; their fields."""

    def _default_path(self):
        return render.default_path(self.doc)

    # -- which configurations
    def _add_configurations(self):
        """Configurations and their scale: rows of a configured design only."""
        self.configurations = self.choice("configurations", [], None)
        self.scale = self.choice("scale", render_configurations.SCALES, _LAST["scale"])
        self.table = None if self.TURNING else self._table()
        if self.table is None:
            return
        active = [r["name"] for r in self.table["rows"] if r["id"] == self.table["active"]][0]
        for value, name, tip in (
            ("active", tr("Active Only ({active})", active=active), tr("One picture: the design as it is now")),
            ("all", tr("All ({count})", count="%d" % len(self.table["rows"])), tr("A picture for each row of the table")),
            ("choose", tr("Choose..."), tr("Tick the rows a picture is made of")),
        ):
            self.configurations.addItem(name, value)
            self.configurations.setItemData(self.configurations.count() - 1, tip, QtCore.Qt.ToolTipRole)
        # (activated: choosing "Choose..." again opens the table again)
        self.configurations.activated.connect(lambda *_a: self._safely(self._chosen))
        self.layout.addRow(tr("Configurations"), self.configurations)
        self.layout.addRow(tr("Size in the Pictures"), self.scale)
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
            title=tr("Configurations to Render"),
            many=True,
        )
        for row in dialog.rows():
            if self.picked_rows and row.data(0, configurations_ui.ROW) not in self.picked_rows:
                row.setCheckState(0, QtCore.Qt.Unchecked)
        dialog.rejected.connect(lambda: self._safely(self._show_choice))
        configurations_ui._open["select"] = dialog
        dialog.open()

    def _take(self, rows):
        self.picked_rows = list(rows)
        self._replace = None
        self._show_choice()
        self._say()

    def _show_choice(self):
        """The list says what is chosen: "2 of 5" stands on the entry that chooses."""
        many, every = len(self.picked_rows), len(self.table["rows"])
        some = 0 < many < every
        self.configurations.setItemText(
            2, tr("{n} of {count}...", n="%d" % many, count="%d" % every) if some else tr("Choose...")
        )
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
        self.message.setText("")  # (what was wrong with the number before)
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
        if self.picked_rows:
            base = os.path.splitext(os.path.basename(self.path.text().strip()))[0]
            scale, n = self.scale.currentData(), len(self.picked_rows)
            if scale == render_configurations.SAME:
                how = trn(
                    "{n} picture, {base}-<configuration>.png: from the side the 3D view shows now; the camera "
                    "stands where all of them fit in, so a longer part is longer in its picture.",
                    "{n} pictures, {base}-<configuration>.png: from the side the 3D view shows now; the camera "
                    "stands where all of them fit in, so a longer part is longer in its picture.",
                    n,
                    base=base,
                )
            elif scale == render_configurations.EACH:
                how = trn(
                    "{n} picture, {base}-<configuration>.png: from the side the 3D view shows now; the camera "
                    "moves until each fills its picture.",
                    "{n} pictures, {base}-<configuration>.png: from the side the 3D view shows now; the camera "
                    "moves until each fills its picture.",
                    n,
                    base=base,
                )
            else:
                how = trn(
                    "{n} picture, {base}-<configuration>.png: exactly as the 3D view stands now.",
                    "{n} pictures, {base}-<configuration>.png: exactly as the 3D view stands now.",
                    n,
                    base=base,
                )
            self.info.setText(tjoin(" ", [how, tr("The design stays on its configuration.")]))
            return
        text = (
            tr("The picture shows the bodies as the 3D view shows them now, with the light and "
            "background of Scene Settings ({scene}).", scene=ENVIRONMENT_NAMES.get(self.scene["environment"], ""))
        )
        if self._threads is None:
            self._threads = render.plain_threads(render.visible(self.doc))
        if self._threads:
            names = ", ".join(self._threads[:3]) + ("..." if len(self._threads) > 3 else "")
            text = tjoin(" ", [text, (
                tr("A thread that is not modeled looks smooth in it ({names}): to see the thread, edit its "
                "step and tick Modeled.", names=names)
            )])
        self.info.setText(text)

    def _browse(self):
        start = self.path.text().strip() or render.default_path(self.doc)
        picker = SAVE_PICKER[0]
        if picker is not None:
            chosen = picker(start)
        else:
            chosen = ask_where(start)
        if chosen:
            path = render.checked_path(chosen)
            self.path.setText(path)
            self._replace = path  # (the file dialog asked about a file of that name)

    # -- the picture
    def options(self):
        view = view_of(self.doc)
        if view is None:
            raise render.RenderError(tr("The design's 3D view is not open."))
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
            if self.picked_rows:
                there = render_configurations.replaced(self.doc, self.picked_rows, path)
            else:
                there = path if os.path.exists(path) else None
            if there and self._replace != there:
                self._replace = there
                self.message.setText(
                    trn(
                        "⚠ {n} file with this name is there already. Click OK again to replace it.",
                        "⚠ {n} files with these names are there already. Click OK again to replace them.",
                        len(there),
                    )
                    if self.picked_rows and len(there) > 1
                    else tr("⚠ There is a file with this name already. Click OK again to replace it.")
                )
                return False
            if self.picked_rows:
                job = render_configurations.Run(self.doc, options, self.picked_rows, self.scale.currentData())
            else:
                job = render.Job(self.doc, options)
        except (render.RenderError, OSError, ValueError) as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))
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
        self.info.setText(_so_far(job.message, seconds))
        if done:
            self._finished(job)

    def _finished(self, job):
        self.job = None
        self.poller.stop()
        if self._closed:
            return
        if job.state == "done":
            super().reject()  # (nothing of the design changed: the undo step is dropped)
            show_result(job)
            return
        self._limit_ok(True)
        self.working.setVisible(False)
        for widget in self.fields:
            widget.setEnabled(True)
        self.scale.setEnabled(bool(self.picked_rows))
        self._size_changed()
        self.message.setText("⚠ %s" % job.message if job.state == "failed" else job.message)

    def stop(self):
        """The Stop button: the picture is given up, the dialog stays."""
        if self.job is not None:
            self.job.let_go()
            self._finished(self.job)

    def reject(self):
        job, self.job = self.job, None
        self.poller.stop()
        if job is not None:
            job.let_go()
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
            job.let_go()
            super().reject()
            commands.tell(tr("The pictures were stopped before the first was made: another command was started."))
            return True
        with busy.doing(tr("Reading the design for the picture")):
            while job.stage == "model" and not job.poll():  # (the design is read before it can change)
                if job.elsewhere:
                    time.sleep(0.005)  # on purpose: the pace of looking whether the other program is done
        _go_on(job)
        super().reject()
        commands.tell(tr("The picture goes on being made; you are told when it is saved."))
        return True

    def undo_inside(self):
        """Ctrl+Z while a picture is made: the dialog goes, the picture is finished and shown (it was
        given up without a question). True: that was it, nothing else is undone."""
        return self.keep_rendering()

    def finish(self):
        if not self.keep_rendering():
            self.reject()

    def cleanup(self):
        """The design is being closed (hole_common.abandon), or something was undone under the dialog
        (the Undo button): its picture is finished when the design
        was read already, and given up when not. (It went on with nobody looking: no picture,
        no word, the renderer busy until its end, its files left.)"""
        super().cleanup()
        job, self.job = self.job, None
        self.poller.stop()
        if job is None or job.finished:
            return
        if job.stage == "model":
            job.cancel()
        _go_on(job)
        if job.stage != "model":
            commands.tell(tr("The picture goes on being made and is shown when it is saved."))


def _go_on(job):
    _GOING["jobs"].append(job)
    if _GOING["timer"] is None:
        _GOING["timer"] = QtCore.QTimer()
        _GOING["timer"].setInterval(100)
        _GOING["timer"].timeout.connect(_going_poll)
    _GOING["timer"].start()


def _taken_back(doc, turning=False):
    """This design's job whose dialog went, for the dialog opened now (None: there is none).
    Another design's goes on by itself, and so does a turntable when Render is opened (turning: it is
    the turntable's dialog)."""
    for job in _GOING["jobs"]:
        if job.doc_name == doc.Name and job.made_of is doc and not job.finished and hasattr(job, "frames") == turning:
            _GOING["jobs"].remove(job)
            return job
    return None


def _going_poll():
    try:
        if not _GOING["jobs"]:
            _GOING["timer"].stop()
        for job in list(_GOING["jobs"]):
            if not job.poll():
                continue
            _GOING["jobs"].remove(job)
            if job.state == "done":
                show_result(job)
            else:
                commands.tell(tr("The picture was not made: {message}", message=job.message))
    except Exception as exc:
        warn("Render: %s" % exc)


def show_result(job):
    """What a job made: a picture's window (one picture, or those of the configurations), or a turntable's."""
    if hasattr(job, "frames"):
        from . import render_turntable_ui

        return render_turntable_ui.show_turntable(job)
    if isinstance(job, render_configurations.Run):
        window = show_picture(job.files[0][1], job.files, job.failed)
    else:
        window = show_picture(job.path)
    if job.note:  # (it is not where it was asked for)
        commands.tell(job.note)
    return window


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
            top.addWidget(QtWidgets.QLabel(tr("Configuration")))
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
        folder = QtWidgets.QPushButton(tr("Show in Folder"))
        folder.setObjectName(PREFIX + "folder")
        folder.clicked.connect(lambda *_a: self._folder())
        close = QtWidgets.QPushButton(tr("Close"))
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
            room = screens.of(self.parentWidget() or self).availableGeometry().size() * 0.7
            sharp = self.devicePixelRatioF()
            fits = picture.size().scaled(room * sharp, QtCore.Qt.KeepAspectRatio)
            if fits.width() < picture.width():
                picture = picture.scaled(
                    fits, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
                )
            picture.setDevicePixelRatio(sharp)
        self.picture.setPixmap(picture)
        self.words.setText(tr("{path}\n{width} x {height} pixels", path=path, width="%d" % (size[0],), height="%d" % (size[1],)))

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
        commands.tell(tr("Picture saved: {path}", path=path))
        return None


# -- Scene Settings --------------------------------------------------------------------------------
class ScenePanel(_Dialog):
    title = tr("Scene Settings")
    icon = "render_scene"

    def __init__(self, doc):
        super().__init__(doc, tr("Scene Settings"))
        self.values = render.scene_settings(doc)
        v = self.values
        self._head(tr("Environment"))
        self.environment = self.choice(
            "environment",
            [(key, row[0], row[1]) for key, row in images.ENVIRONMENTS.items()]
            + [(core.OWN_PICTURE, tr("Own Picture"), tr("Light and surroundings from a picture of yours"))],
            v["environment"],
        )
        self.layout.addRow(tr("Environment"), self.environment)
        self.choose = self.named(QtWidgets.QPushButton(tr("Choose Picture...")), "choose_picture")
        self.choose.setToolTip(
            tr("A picture of all that is around (.hdr, .exr), a panorama or a photo. It is kept in the design")
        )
        self.choose.clicked.connect(lambda *_a: self._safely(self._choose_picture))
        self.layout.addRow(tr("Picture"), self.choose)
        self.strip = render_surroundings.Strip(self._turned_by_hand)
        self.strip.setObjectName(PREFIX + "strip")
        self.layout.addRow(self.strip)
        self.picture_chosen = None  # the file of a picture chosen here, not in the design yet
        self._folder = None  # where such files are until OK
        self._environment_before = v["environment"]
        self.rotation = self._number("rotation", " deg", 1, 15.0)
        self.layout.addRow(tr("Rotation"), self.rotation)
        self.brightness = self._number("brightness", " %", 0, 10.0)
        self.layout.addRow(tr("Brightness"), self.brightness)
        self.background = self.choice(
            "background", [(k, n, "") for k, n in BACKGROUND_NAMES.items()], v["background"]
        )
        self.layout.addRow(tr("Background"), self.background)
        self.color = self.named(QtWidgets.QPushButton(), "color")
        self.color.setToolTip(tr("The background's color"))
        self.color.clicked.connect(lambda *_a: self._safely(self._pick_color))
        self.layout.addRow(tr("Color"), self.color)
        self.ground = self._switch("ground", tr("The design stands on a floor that shows its shadow"))
        self.layout.addRow(tr("Ground Plane"), self.ground)
        self.reflections = self._switch("reflections", tr("The floor is polished: it mirrors the design"))
        self.layout.addRow(tr("Reflections"), self.reflections)
        self.relief = self._switch(
            "relief", tr("Wood, knurls, carbon, leather and brushed metal have real heights, not only colors")
        )
        self.layout.addRow(tr("Surface Relief"), self.relief)
        self._head(tr("Camera"))
        self.camera = self.choice(
            "camera", [(k, n, "") for k, n in CAMERA_NAMES.items()], v["camera"]
        )
        self.layout.addRow(tr("Camera"), self.camera)
        self.focal_length = self._number("focal_length", " mm", 1, 5.0)
        self.focal_length.setToolTip(tr("Short: a wide angle, strong perspective. Long: a flat, calm picture"))
        self.layout.addRow(tr("Focal Length"), self.focal_length)
        self.exposure = self._number("exposure", " EV", 2, 0.25)
        self.exposure.setToolTip(tr("One more: the picture is twice as bright"))
        self.layout.addRow(tr("Exposure"), self.exposure)
        self.blur = self._switch("blur", tr("Only what is as far away as the point in focus is sharp"))
        self.layout.addRow(tr("Depth of Field"), self.blur)
        self.focus = self.named(QtWidgets.QLabel(""), "focus")
        self.focus.setWordWrap(True)
        self.focus.setStyleSheet(HINT_STYLE)
        self.layout.addRow(tr("Focus"), self.focus)
        self.f_number = self._number("f_number", "", 1, 1.0)
        self.f_number.setToolTip(
            tr("The lens' opening: 2 blurs much, 16 little. A real lens: near and small things blur more")
        )
        self.layout.addRow(tr("F-Number"), self.f_number)
        self.shape = self.choice(
            "shape", [(k, SHAPE_NAMES.get(k, k), "") for k in core.SHAPES], v["shape"]
        )
        self.layout.addRow(tr("Aspect Ratio"), self.shape)
        self._picture_row()
        self.defaults = self.named(QtWidgets.QPushButton(tr("Reset to Default")), "reset")
        self.defaults.clicked.connect(lambda *_a: self._safely(self._reset))
        self.layout.addRow(self.defaults)
        for box in (self.environment, self.background, self.camera, self.shape):
            box.currentIndexChanged.connect(lambda *_a: self._safely(self._changed))
        for box in (self.rotation, self.brightness, self.focal_length, self.exposure, self.f_number):
            box.valueChanged.connect(lambda *_a: self._safely(self._changed))
        for box in (self.ground, self.reflections, self.relief, self.blur):
            box.toggled.connect(lambda *_a: self._safely(self._changed))
        self._start_preview()

    def _picture_row(self):
        self.picture = self.named(QtWidgets.QLabel(""), "preview")
        self.picture.setAlignment(QtCore.Qt.AlignCenter)
        self.picture.setWordWrap(True)
        self.picture.setMinimumHeight(PREVIEW_SIZE[1])
        self.picture.setStyleSheet(HINT_STYLE)
        self.generate = self.named(QtWidgets.QPushButton(tr("Generate Preview")), "generate")
        self.generate.setToolTip(GENERATE_TIP)
        self.generate.setAutoDefault(False)
        self.generate.clicked.connect(lambda *_a: self._safely(self._generate))
        self.preview_words = self.named(QtWidgets.QLabel(""), "preview_words")
        self.preview_words.setWordWrap(True)
        self.preview_words.setStyleSheet(HINT_STYLE)
        # (first in the dialog: on a low window it was below the edge)
        self.layout.insertRow(0, self.picture)
        self.layout.insertRow(1, self.generate)
        self.layout.insertRow(2, self.preview_words)

    def _start_preview(self):
        self.job = None
        self.parts = None  # the bodies, read by the first little picture
        self._marks, self._epoch = None, None  # what of the design they show
        self._shapes = []  # the bodies' shapes then, kept so that their numbers in the marks stay theirs
        self.shown = None  # what the little picture shows (_key)
        self.old = False  # something was changed since
        self.image = None
        self._draw_picture()
        self._say_preview()
        self.poller = QtCore.QTimer()
        self.poller.setInterval(POLL_MS)
        self.poller.timeout.connect(lambda: self._safely(self._tick))
        self.finish_layout()
        self._show()
        self._observe()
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
        own = self.environment.currentData() == core.OWN_PICTURE
        name = self.values["picture"].get("name", "")
        self.choose.setText(name if own and name else tr("Choose Picture..."))
        self.strip.show_light(
            self.environment.currentData(),
            self._picture_file(),
            self.rotation.value(),
            self.values["picture"].get("show", 1.0) if own else 1.0,
        )
        self.color.setEnabled(self.background.currentData() == "color")
        self.reflections.setEnabled(self.ground.isChecked())
        self.focal_length.setEnabled(self.camera.currentData() == "perspective")
        blur, point = self.blur.isChecked(), self.values["focus"]
        self.f_number.setEnabled(blur)
        from . import design_units

        if not blur:
            self.focus.setText(tr("Everything is sharp."))
        elif point:
            where = ", ".join(design_units.length_text(c, self.doc) for c in point)
            self.focus.setText(tr("{point}. Click a point of the design to focus on it.", point=where))
        else:
            self.focus.setText(tr("The design's middle. Click a point of the design to focus on it."))
        swatch = QtGui.QPixmap(48, 16)
        swatch.fill(QtGui.QColor.fromRgbF(*self.values["color"]))
        self.color.setIcon(QtGui.QIcon(swatch))
        self.color.setIconSize(QtCore.QSize(48, 16))
        self.color.setText(QtGui.QColor.fromRgbF(*self.values["color"]).name())

    # -- a picture of one's own
    def _picture_file(self):
        return self.picture_chosen or render.picture_file(self.doc)

    def _choose_picture(self):
        """The file dialog, then the picture made ready; the design gets it with OK."""
        picker = OPEN_PICKER[0]
        if picker is not None:
            chosen = picker()
        else:
            chosen, _filter = QtWidgets.QFileDialog.getOpenFileName(
                Gui.getMainWindow(), tr("The Design's Surroundings"), "", render_surroundings.FILTER
            )
        if not chosen:
            return False
        if self._folder is None:
            self._folder = tempfile.mkdtemp(prefix=render.TEMPORARY + "surroundings-")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            made, facts = render.read_picture(chosen, self._folder)
        except render.RenderError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.picture_chosen, self.values["picture"] = made, facts
        self.environment.blockSignals(True)
        self.environment.setCurrentIndex(self.environment.findData(core.OWN_PICTURE))
        self.environment.blockSignals(False)
        self._changed()
        return True

    def _turned_by_hand(self, degrees):
        """The strip was dragged: the light turns with it."""
        turned = (self.rotation.value() + degrees + 180.0) % 360.0 - 180.0
        self.rotation.setValue(round(turned, 1))

    def _changed(self):
        if self.environment.currentData() == core.OWN_PICTURE and self._picture_file() is None:
            if not self._choose_picture():  # (nothing chosen: the light from before)
                self.environment.setCurrentIndex(self.environment.findData(self._environment_before))
            return
        self._environment_before = self.environment.currentData()
        self.values.update(
            environment=self.environment.currentData(),
            rotation=self.rotation.value(),
            brightness=self.brightness.value(),
            background=self.background.currentData(),
            ground=self.ground.isChecked(),
            reflections=self.reflections.isChecked(),
            relief=self.relief.isChecked(),
            blur=self.blur.isChecked(),
            f_number=self.f_number.value(),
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
        for box in (self.rotation, self.brightness, self.focal_length, self.exposure, self.f_number):
            box.setValue(values[box.objectName()[len(PREFIX) :]])
        self.ground.setChecked(values["ground"])
        self.reflections.setChecked(values["reflections"])
        self.relief.setChecked(values["relief"])
        self.blur.setChecked(values["blur"])
        self.values["focus"] = values["focus"]
        self.values["color"] = values["color"]
        self._changed()  # (the lamps stay: they have a dialog of their own)

    # -- a click on the design
    def _observe(self):
        panel, name = self, self.doc.Name  # (the name: the design may be closed under the window)

        class Observer:
            def addSelection(self, doc, _obj, _sub, pnt):
                point = tuple(float(c) for c in pnt) if pnt is not None else None
                if doc == name and point is not None:
                    QtCore.QTimer.singleShot(0, lambda: panel._safely(panel._clicked, point))

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)

    def _clicked(self, point):
        if not self._closed:
            Gui.Selection.clearSelection()
            self.clicked_point(point)

    def clicked_point(self, point):
        """A click on the design: the point that is sharp."""
        if self.blur.isChecked():
            self.values["focus"] = [round(float(c), 4) for c in point]
            self._show()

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
        picker.setWindowTitle(tr("Background Color"))
        picker.currentColorChanged.connect(lambda c: self._safely(self.set_color, c.name()))

        def done(result):
            if result != QtWidgets.QDialog.Accepted:
                self.values["color"] = before
                self._show()

        picker.finished.connect(lambda result: self._safely(done, result))
        self._picker = picker
        picker.open()

    # -- the little picture: made when the person asks for it, never by itself (Luca, 2026-12-28: it was
    # made anew after every change, and each one read and rendered a big design again)
    def _key(self, camera):
        place = [camera.kind, camera.extent, list(camera.position), list(camera.forward), list(camera.up)]
        chosen = getattr(self, "picture_chosen", None)
        return json.dumps([self.values, chosen, self._marks, place, view_size(self.doc)], sort_keys=True)

    def _tick(self):
        """Every turn: the little picture's job goes on, and the words beside it say what it shows."""
        if self._closed:
            return
        if self._in_canvas():
            return
        if self.job is not None:
            if self.job.poll():
                self._picture_made(self.job)
            else:
                self._say_preview()
            return
        if self.shown is not None:
            self._look_whether_old()

    def _look_whether_old(self):
        """The picture that shows is from before a change (a field, the 3D view turned, the design)."""
        view = view_of(self.doc)
        if view is None:
            return
        self._design_changed()
        old = self._key(render.camera_of_view(view)) != self.shown
        if old != self.old:
            self.old = old
            self._draw_picture()
            self._say_preview()

    def _design_changed(self):
        """A body shown, hidden, moved or colored while the dialog is open: read again."""
        from . import doc_epoch, render_live

        doc_epoch.install()
        epoch = doc_epoch.value()
        if epoch == self._epoch or getattr(self.doc, "Recomputing", False):
            return
        self._epoch, marks = epoch, render_live.marks(self.doc)
        if marks != self._marks:
            self._marks, self.parts = marks, None
            self._shapes = [render_live._held(body) for body in render.visible(self.doc)]

    def _in_canvas(self):
        """In-canvas Render shows these settings already, big: no small picture beside it."""
        from . import render_canvas

        if render_canvas.canvas(self.doc) is None:
            if self.shown == "canvas":
                self.shown = None
                self.generate.setEnabled(True)
                self._say_preview()
            return False
        self._stop_preview()
        if self.shown != "canvas":
            self.shown, self.old, self.image = "canvas", False, None
            self.generate.setEnabled(False)
            self._draw_picture()
            self._say_preview()
        return True

    def _generate(self):
        """Generate Preview; while one is made the button is Stop."""
        if self.job is not None:
            self._stop_preview()
            self._say_preview(first=tr("Stopped."))
            return
        view = view_of(self.doc)
        if view is None or self._in_canvas():
            return
        self._design_changed()
        camera = render.camera_of_view(view)
        shape = core.SHAPES[self.values["shape"]] or view_size(self.doc)
        sharp = self.form.devicePixelRatioF()
        scale = min(PREVIEW_SIZE[0] / float(shape[0]), PREVIEW_SIZE[1] / float(shape[1])) * sharp
        self.asked, self._read_of = self._key(camera), self._marks
        try:
            self.job = render.Job(
                self.doc,
                {
                    "preview": True,
                    "parts": self.parts,
                    "scene": copy.deepcopy(self.values),
                    "picture": getattr(self, "picture_chosen", None),
                    "camera": camera,
                    "width": max(core.MIN_PIXELS, shape[0] * scale),
                    "height": max(core.MIN_PIXELS, shape[1] * scale),
                },
            )
        except render.RenderError as exc:
            self._say_preview("⚠ %s" % str(exc))
            return
        self._say_preview()

    def _stop_preview(self):
        """The picture under way is given up; the window waits for nothing."""
        job, self.job = self.job, None
        if job is not None:
            job.let_go()

    def _picture_made(self, job):
        self.job = None
        if job.parts and self._read_of == self._marks:  # (else: read before the design changed)
            self.parts = job.parts
        if job.state != "done":
            self._say_preview("⚠ %s" % job.message if job.state == "failed" else job.message)
            return
        self.shown, self.old = self.asked, False
        pixels = job.pixels
        height, width = pixels.shape[:2]
        self.image = QtGui.QImage(
            pixels.tobytes(), width, height, 3 * width, QtGui.QImage.Format_RGB888
        ).copy()
        self.image.setDevicePixelRatio(self.form.devicePixelRatioF())
        self._draw_picture()
        self._say_preview()

    def _draw_picture(self):
        """The little picture, pale when it is out of date; the place is empty when there is none."""
        if self.image is None:
            self.picture.setPixmap(QtGui.QPixmap())
            if self.shown == "canvas":
                self.picture.setText(tr("The 3D view shows these settings (In-canvas Render)."))
            else:
                self.picture.setText(tr("No preview yet"))
            return
        whole = QtGui.QPixmap.fromImage(self.image)
        if self.old:
            pale = QtGui.QPixmap(whole.size())
            pale.setDevicePixelRatio(whole.devicePixelRatio())
            pale.fill(QtCore.Qt.transparent)
            painter = QtGui.QPainter(pale)
            painter.setOpacity(0.4)
            painter.drawPixmap(0, 0, whole)
            painter.end()
            whole = pale
        self.picture.setPixmap(whole)

    def _say_preview(self, words=None, first=""):
        """The line under the little picture, and what its button does now. words: said until something
        changes; first: said before the usual ones."""
        going = self.job is not None
        text = tr("Stop") if going else tr("Generate Preview")
        if self.generate.text() != text:
            self.generate.setText(text)
            self.generate.setToolTip(STOP_TIP if going else GENERATE_TIP)
        if going:
            seconds = int(self.job.elapsed)
            words = _so_far(self.job.message, seconds)
        elif words is None:
            words = ""
            if self.shown == "canvas":
                pass
            elif self.old:
                words = tr("⚠ Out of date: something was changed since. Click Generate Preview for a new one.")
            elif self.shown is None:
                words = tr("Click Generate Preview to see these settings on the design.")
            words = tjoin(" ", [said for said in (first, words) if said])
        if self.preview_words.text() != words:
            self.preview_words.setText(words)

    def cleanup(self):
        super().cleanup()
        self._end_preview()

    # -- OK / Cancel
    def _end_preview(self):
        self.poller.stop()
        self._stop_preview()
        observer, self.observer = getattr(self, "observer", None), None
        if observer is not None:
            Gui.Selection.removeObserver(observer)
        folder, self._folder = getattr(self, "_folder", None), None
        if folder is not None:
            os_files.drop_folder(folder)

    def accept(self):
        self._changed()
        try:
            render.change_scene(self.doc, self.values, step=None, picture=self.picture_chosen)
        except render.RenderError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        self._end_preview()
        return super().accept()

    def reject(self):
        self._end_preview()
        return super().reject()

