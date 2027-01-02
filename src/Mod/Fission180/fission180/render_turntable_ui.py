# SPDX-License-Identifier: LGPL-2.1-or-later
"""RENDER > RENDER > Turntable: the dialog, which is Render's with a few rows more and the time it will
take, and the window that shows the design turning (docs/fission180/dev/briefs/track-f2.md, 4). The work:
render_turntable.py."""

import json
import os
import time

import FreeCADGui as Gui

from . import render, render_panels, render_turntable, render_turntable_core, warn
from . import render_core as core
from .compat import QtCore, QtGui, QtWidgets
from .number_box import WholeBox
from .i18n import tjoin, tr, trn

MEASURE_REST = 0.6  # seconds without a change before the time is measured
_LAST = {"kind": "pictures", "count": 36, "seconds": 6, "fps": 12}
_WINDOW = [None]


def open_turntable(doc):
    return render_panels._open(TurntablePanel, doc)


class TurntablePanel(render_panels.RenderPanel):
    title = tr("Turntable")
    icon = "render_turntable"
    TURNING = True

    def _more_rows(self):
        kinds = [(key, name, "") for key, name in render_turntable.KINDS.items()]
        self.kind = self.choice("kind", kinds, _LAST["kind"])
        self.layout.addRow(tr("Output"), self.kind)
        self.count = self._whole("count", render_turntable.FEWEST, render_turntable.MOST, "", _LAST["count"])
        self.length = self._whole("seconds", 1, 80, " s", _LAST["seconds"])
        rates = [(n, tr("{count} a second", count="%d" % n), "") for n in render_turntable.FRAME_RATES]
        self.fps = self.choice("fps", rates, _LAST["fps"])
        self.rows = {}
        for key, name, box in (("count", tr("Pictures"), self.count), ("seconds", tr("Length", about="how long it takes"), self.length), ("fps", tr("Pictures"), self.fps)):
            self.rows[key] = (QtWidgets.QLabel(name), box)
            self.layout.addRow(*self.rows[key])
        self.time = self.named(QtWidgets.QLabel(""), "time")
        self.time.setWordWrap(True)
        self.layout.addRow(tr("Time"), self.time)
        self.timing = self.measured = None
        self._asked, self._since = None, 0.0
        self.kind.currentIndexChanged.connect(lambda *_a: self._safely(self._kind_changed))
        self.clock = QtCore.QTimer()
        self.clock.setInterval(render_panels.POLL_MS)
        self.clock.timeout.connect(lambda: self._safely(self._measure))
        self.clock.start()
        QtCore.QTimer.singleShot(0, lambda: self._safely(self._show_rows))
        return [self.kind, self.count, self.length, self.fps]

    def _whole(self, key, low, high, suffix, value):
        box = self.named(WholeBox(), key)
        box.setRange(low, high)
        box.setSuffix(suffix)
        box.setKeyboardTracking(False)
        box.setValue(value)
        return box

    def _default_path(self):
        return render_turntable.default_path(self.doc, self.kind.currentData())

    def _is_video(self):
        return self.kind.currentData() == "video"

    def _show_rows(self):
        for key, (label, box) in self.rows.items():
            shown = (key == "count") != self._is_video()
            label.setVisible(shown)
            box.setVisible(shown)
        self.transparent.setEnabled(not self._is_video() and self.job is None)

    def _kind_changed(self):
        self._show_rows()
        path = self.path.text().strip()
        if path:  # (the same name, as a folder or as a video)
            path = render_turntable.video.without_ending(path)
            self.path.setText(path + (".mp4" if self._is_video() else ""))

    def _say(self):
        self.info.setText(
            tjoin(" ", [
                tr("The design turns once round; camera and light stand still, as the 3D view and Scene Settings "
                "have them."),
                tr("The video can be played round and round.") if self._is_video() else tr("The pictures go into a folder of this name."),
            ])
        )

    def _browse(self):
        start = self.path.text().strip() or self._default_path()
        picker = render_panels.SAVE_PICKER[0]
        if picker is not None:
            chosen = picker(start)
        elif self._is_video():
            chosen, _kind = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), tr("Save the Turntable"), start, tr("MP4 video (*.mp4)")
            )
        else:
            chosen = QtWidgets.QFileDialog.getExistingDirectory(
                Gui.getMainWindow(), tr("A Folder for the Pictures"), os.path.dirname(start)
            )
        if chosen:
            path = render_turntable.checked_path(chosen, self.kind.currentData())
            self.path.setText(path)
            if self._is_video():
                self._replace = path  # (the file dialog asked about a file of that name)

    # -- the time
    def options(self):
        options = super().options()
        options.update(kind=self.kind.currentData(), fps=self.fps.currentData(), count=self.count.value())
        if self._is_video():
            options.update(count=self.length.value() * self.fps.currentData(), transparent=False)
        return options

    def _key(self, options):
        camera = options["camera"]
        place = [camera.kind, camera.extent, *map(list, (camera.position, camera.forward, camera.up))]
        rest = {k: options[k] for k in ("width", "height", "quality", "transparent", "kind")}
        return json.dumps([place, rest], sort_keys=True)

    def _measure(self):
        """Every turn: the measuring goes on; other choices that have rested begin a new one."""
        if self._closed or self.job is not None:
            self._end_measuring()
            return
        options = self.options()
        key, now = self._key(options), time.monotonic()
        if key != self._asked:
            self._asked, self._since, self.measured = key, now, None
            self._end_measuring()
        if self.measured is None and self.timing is None and now - self._since >= MEASURE_REST:
            try:
                self.timing = render_turntable.Timing(self.doc, options)
            except core.RenderError as exc:
                self.measured, self.message_time = 0.0, str(exc)
        if self.timing is not None and self.timing.poll():
            timing, self.timing = self.timing, None
            self.measured = timing.each if timing.state == "done" else 0.0
            self.message_time = timing.message
        self.time.setText(self._time_text(options["count"]))

    def _time_text(self, count):
        if self.measured is None:
            return tr("Making a small piece to see how long it takes...")
        if not self.measured:
            return self.message_time
        whole = render_turntable_core.in_words(self.measured * count)
        return trn(
            "About {time}: {n} picture, {each} each",
            "About {time}: {n} pictures, {each} each",
            count,
            time=whole,
            each=render_turntable_core.in_words(self.measured),
        )

    def _end_measuring(self):
        timing, self.timing = self.timing, None
        if timing is not None:
            timing.let_go()

    # -- making it
    def accept(self):
        """OK starts the turntable; the dialog closes when it is saved."""
        if self.job is not None:
            return False
        self._end_measuring()
        try:
            options = self.options()
            path = render_turntable.checked_path(self.path.text(), options["kind"])
            if self._stands_there(path) and self._replace != path:
                self._replace = path
                self.message.setText(
                    tr("⚠ There is a file with this name already. Click OK again to replace it.")
                    if self._is_video()
                    else tr("⚠ There is a turntable's pictures in this folder already. Click OK again to replace it.")
                )
                return False
            job = render_turntable.Turntable(self.doc, dict(options, path=path))
        except (core.RenderError, OSError) as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))
            warn("Turntable: %s" % exc)
            return False
        _LAST.update(kind=options["kind"], count=self.count.value(), seconds=self.length.value(), fps=options["fps"])
        self._watch(job)
        return False

    @staticmethod
    def _stands_there(path):
        if os.path.isdir(path):
            return any(render_turntable.video._PICTURE.match(name) for name in os.listdir(path))
        return os.path.exists(path)

    def _poll(self):
        super()._poll()
        job = self.job
        if job is not None and getattr(job, "left", None) is not None:
            self.time.setText(tr("{time} left", time=render_turntable_core.in_words(job.left).capitalize()))

    def _finished(self, job):
        super()._finished(job)
        if not self._closed:
            self._show_rows()

    def reject(self):
        self.clock.stop()
        self._end_measuring()
        return super().reject()

    def cleanup(self):
        self.clock.stop()
        self._end_measuring()
        super().cleanup()


class TurntableWindow(render_panels.PictureWindow):
    """The design turning, a little smaller than it was made."""

    def __init__(self, job):
        height, width = job.frames[0].shape[:2]
        super().__init__(job.target)
        self.setObjectName("Fission180RenderTurntable")
        self.frames = [
            QtGui.QPixmap.fromImage(QtGui.QImage(f.tobytes(), width, height, 3 * width, QtGui.QImage.Format_RGB888))
            for f in job.frames
        ]
        self.picture.setPixmap(self.frames[0])
        self.words.setText(
            trn(
                "{path}\n{n} picture, {width} x {height} pixels",
                "{path}\n{n} pictures, {width} x {height} pixels",
                job.count,
                path=job.target,
                width="%d" % job.size[0],
                height="%d" % job.size[1],
            )
        )
        self.at = 0
        self.turning = QtCore.QTimer(self)
        turn = 1000.0 * job.count / job.fps if job.kind == "video" else 4000.0
        self.turning.setInterval(max(20, int(turn / len(self.frames))))
        self.turning.timeout.connect(self._next)
        self.turning.start()

    def _next(self):
        try:
            self.at = (self.at + 1) % len(self.frames)
            self.picture.setPixmap(self.frames[self.at])
        except RuntimeError:
            pass  # (closed)


def show_turntable(job):
    from . import commands

    try:
        old, _WINDOW[0] = _WINDOW[0], None
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass  # (closed by the person)
        _WINDOW[0] = window = TurntableWindow(job)
        window.show()
        return window
    except Exception as exc:
        warn("Turntable: %s" % exc)
        commands.tell(tr("Saved: {path}", path=job.target))
        return None
