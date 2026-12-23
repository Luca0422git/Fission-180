# SPDX-License-Identifier: LGPL-2.1-or-later
"""In-canvas Render (Fusion's name): the photo-like picture laid over the 3D view, finer from
second to second (docs/fission180/dev/briefs/track-f2.md, 1). The work is render_live.Live's; here
is what the window needs:

    toggle(), start(doc), stop(why)     the RENDER workspace's command
    canvas()                            the one that runs, or None
    Canvas.save(path)                   what shows, as a PNG file

While the 3D view turns, the ordinary view shows; the picture comes back a moment after it rests. A
change of a color, a body, Scene Settings (also while that dialog is open) or Undo makes it start
again. It waits while a dialog of a modeling command is open, while Render makes a picture file, and
while another design shows; it ends with the workspace. The mouse goes through the picture: turning,
zooming and clicking work as ever."""

import json
import os
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, os_files, render, render_live, warn
from . import render_core as core
from . import render_images as images
from .compat import QtCore, QtGui, QtWidgets

TICK_MS = 50
VIEW_REST = 0.15  # seconds the view stands still before its picture is begun
DESIGN_REST = 0.25  # seconds without a change of the design
NAME = "Fission180RenderCanvas"
BAR_NAME = "Fission180RenderBar"
PROGRESS_STYLE = """
#%(n)s QProgressBar { background: transparent; border: 1px solid palette(mid); border-radius: 3px; }
#%(n)s QProgressBar::chunk { background: palette(highlight); border-radius: 2px; }
#%(n)s QToolButton:disabled { color: gray; }
""" % {"n": BAR_NAME}
_NOW = [None]  # the Canvas that runs


def canvas(doc=None):
    """The picture in the view (of this design, when one is given), or None."""
    found = _NOW[0]
    if found is None or (doc is not None and found.live.doc_name != doc.Name):
        return None
    return found


def start(doc):
    """Begin (or go on with) the design's picture in its 3D view. RenderError says why not."""
    from . import render_panels

    now = canvas(doc)
    if now is not None:
        return now
    stop("")
    view = render_panels.view_of(doc)
    gl = _gl_of(view)
    if view is None or gl is None:
        raise core.RenderError("The design's 3D view is not open.")
    if render.box_of(render.visible(doc)) is None:
        raise core.RenderError("There is nothing to render: no body of the design is visible.")
    _NOW[0] = Canvas(doc, view, gl)
    log("render in the 3D view: on")
    return _NOW[0]


def stop(why="stopped"):
    now, _NOW[0] = _NOW[0], None
    if now is not None:
        now.remove()
        log("render in the 3D view: off%s" % (" (%s)" % why if why else ""))
    return now is not None


def toggle(doc):
    if canvas(doc) is not None:
        stop()
    else:
        start(doc)


def _gl_of(view):
    """The OpenGL widget this 3D view draws in."""
    from . import taskui

    try:
        widget = view.graphicsView()
        for child in widget.findChildren(QtWidgets.QWidget):
            if child.metaObject().className() == "QOpenGLWidget":
                return child
    except Exception:
        pass
    return taskui.view_widget()


def clock(seconds):
    seconds = int(seconds)
    return "%d:%02d" % (seconds // 60, seconds % 60)


class Picture(QtWidgets.QWidget):
    """The picture, exactly over the 3D view's OpenGL widget; the mouse goes through it."""

    def __init__(self, gl):
        from . import simulation_results_view as overlays

        super().__init__(overlays.overlay_parent(gl))
        self.setObjectName(NAME)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.gl, self.image = gl, None
        self.hide()

    def place(self):
        from . import simulation_results_view as overlays

        corner = overlays.in_parent(self.gl, 0, 0)
        area = QtCore.QRect(corner, self.gl.size())
        if self.geometry() != area:
            self.setGeometry(area)

    def show_pixels(self, pixels):
        height, width = pixels.shape[:2]
        self.image = QtGui.QImage(
            pixels.tobytes(), width, height, 3 * width, QtGui.QImage.Format_RGB888
        ).copy()
        self.place()
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            if self.image is not None:
                painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
                painter.drawImage(self.rect(), self.image)
        except Exception as exc:
            warn("render in the 3D view: %s" % exc)
        finally:
            painter.end()


class Bar(QtWidgets.QFrame):
    """Time, fineness and the buttons, at the bottom of the 3D view."""

    def __init__(self, gl, actions):
        from . import simulation_results_view as overlays

        super().__init__(overlays.overlay_parent(gl))
        self.setObjectName(BAR_NAME)
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        # (as the simulation's animation bar)
        self.setStyleSheet(overlays.BAR_STYLE.replace("Fission180SimAnimation", BAR_NAME) + PROGRESS_STYLE)
        self.gl = gl
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 4, 8, 4)
        row.setSpacing(6)
        self.words = QtWidgets.QLabel("")
        self.words.setObjectName(BAR_NAME + "Words")
        row.addWidget(self.words)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(90, 8)
        row.addWidget(self.progress)
        self.buttons = {}
        for key, text, tip in (
            ("pause", "Pause", "The processor is free; Resume goes on with the same picture"),
            ("save", "Save Picture...", "Save what the 3D view shows now as a PNG file"),
            ("stop", "Stop", "Back to the ordinary 3D view"),
        ):
            button = QtWidgets.QToolButton()
            button.setObjectName(BAR_NAME + "_" + key)
            button.setText(text)
            button.setToolTip(tip)
            button.setFocusPolicy(QtCore.Qt.NoFocus)
            button.clicked.connect(lambda *_a, act=actions[key]: act())
            row.addWidget(button)
            self.buttons[key] = button
        self.said = None

    def say(self, text, progress, paused, can_save):
        now = (text, int(progress * 1000), paused, can_save)
        if now == self.said:
            return
        longer = self.said is None or len(text) != len(self.said[0])
        self.said = now
        self.words.setText(text)
        self.progress.setValue(now[1])
        self.buttons["pause"].setText("Resume" if paused else "Pause")
        self.buttons["save"].setEnabled(can_save)
        if longer:
            self.place()

    def place(self):
        from . import simulation_results_view as overlays

        self.adjustSize()
        x = max(0, (self.gl.width() - self.width()) // 2)
        self.move(overlays.in_parent(self.gl, x, max(0, self.gl.height() - self.height() - 48)))
        self.raise_()


class _Watch:
    """A change of the design (App) or of how it is shown (Gui)."""

    def __init__(self, canvas):
        self.canvas = canvas

    def _touch(self, obj=None):
        try:
            canvas = self.canvas
            doc = getattr(getattr(obj, "Object", obj), "Document", None)
            if doc is None or doc.Name == canvas.live.doc_name:
                canvas.touched = time.monotonic()
        except Exception:
            pass

    def slotChangedObject(self, obj, _prop):
        self._touch(obj)

    def slotCreatedObject(self, obj):
        self._touch(obj)

    def slotDeletedObject(self, obj):
        self._touch(obj)

    def slotUndoDocument(self, _doc):
        self._touch()

    def slotRedoDocument(self, _doc):
        self._touch()


class Canvas:
    def __init__(self, doc, view, gl):
        self.view, self.gl = view, gl
        self.live = render_live.Live(doc)
        self.touched = None  # when the design changed last, until that was looked at
        self.waits = ""  # why it waits (a dialog, another design)
        self._seen = self._shown = None  # the view, size and light: seen last, being rendered
        self._place = None
        self._since = 0.0
        self._was_paused = False
        self.picture = Picture(gl)
        self.bar = Bar(gl, {"pause": self._pause, "save": self._save, "stop": self._stop})
        self.bar.show()
        self.watch = _Watch(self)
        App.addDocumentObserver(self.watch)
        Gui.addDocumentObserver(self.watch)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self.tick()

    # -- the buttons
    def _pause(self):
        try:
            self.live.pause(not self.live.paused)
            self.tick()
        except Exception as exc:
            warn("render in the 3D view: %s" % exc)

    def _stop(self):
        try:
            stop()
        except Exception as exc:
            warn("render in the 3D view: %s" % exc)

    def _save(self):
        """Save Picture: the picture as it is at the click, not the one after the file dialog."""
        try:
            from . import render_panels

            pixels = self.live.pixels
            if pixels is None:
                return
            start = render.default_path(App.getDocument(self.live.doc_name))
            picker = render_panels.SAVE_PICKER[0]
            if picker is not None:
                chosen = picker(start)
            else:
                chosen, _kind = QtWidgets.QFileDialog.getSaveFileName(
                    Gui.getMainWindow(), "Save the Picture", start, "PNG picture (*.png)"
                )
            if chosen:
                commands.tell("Picture saved: %s" % write(pixels, chosen))
        except core.RenderError as exc:
            commands.tell(str(exc))
        except OSError as exc:
            commands.tell(os_files.problem(exc))
        except Exception as exc:
            warn("render in the 3D view: %s" % exc)

    def save(self, path):
        """What shows now as a PNG file; its path. RenderError: there is no picture yet."""
        if self.live.pixels is None or not self.current:
            raise core.RenderError("There is no picture in the 3D view yet.")
        return write(self.live.pixels, path)

    @property
    def current(self):
        """The picture shows the view, the light and the design as they are now."""
        return (
            self.picture.image is not None
            and self._seen == self._shown
            and self.touched is None
            and self.live.passes > 0
            and not self.live.stale
            and self.live.state != "failed"
        )

    # -- every turn
    def _tick(self):
        try:
            self.tick()
        except RuntimeError:
            stop("the 3D view closed")
        except Exception as exc:
            warn("render in the 3D view: %s" % exc)
            stop("an error")

    def _why_wait(self, doc):
        """Why there is no picture now ("" when there is), and whether the last one stays."""
        from . import render_panels, taskui

        if App.ActiveDocument is not doc or not self.gl.isVisible():
            return "another design shows", False
        dialog = taskui.current()
        if isinstance(dialog, render_panels.RenderPanel):
            if getattr(dialog, "timing", None) is not None:  # (Turntable's: both at once would be slow)
                return "the time of a turntable is being measured", True
            return ("a picture is being made", True) if dialog.job is not None else ("", True)
        if dialog is None and not Gui.Control.activeDialog():
            return "", True
        if getattr(dialog, "render_dialog", False) or getattr(dialog, "title", "") == "Appearance":
            return "", True
        return "a dialog is open", False

    def scene(self, doc):
        """The Scene Settings: those of the open dialog, as they are on it now."""
        from . import render_panels

        panel = render_panels.current_panel(render_panels.ScenePanel)  # (or its Lamps)
        return dict(panel.values) if panel is not None and panel.doc is doc else render.scene_settings(doc)

    def surroundings(self, doc):
        """The file of the design's own surroundings, or the one just chosen in the open dialog."""
        from . import render_panels

        panel = render_panels.current_panel(render_panels.ScenePanel)
        chosen = getattr(panel, "picture_chosen", None) if panel is not None and panel.doc is doc else None
        return chosen or render.picture_file(doc)

    def tick(self):
        from . import render_ui

        if self is not _NOW[0] and _NOW[0] is not None:
            return
        if self.live.doc_name not in App.listDocuments():
            return stop("the design was closed")
        doc = App.getDocument(self.live.doc_name)
        if not render_ui.in_workspace(doc):
            return stop("the workspace was left")
        if self.live.finished:
            return stop("the renderer was stopped")
        if getattr(doc, "Recomputing", False):
            return  # (a long recompute lets timers run: the bodies are half made)
        now = time.monotonic()
        why, keep = self._why_wait(doc)
        if why != self.waits:
            if why and not self.waits:
                self._was_paused = self.live.paused
                self.live.pause(True)
            self.waits = why
            if not why and not self._was_paused:
                self.live.pause(False)
        if why:
            if not keep:
                self.picture.hide()
            self.bar.setVisible(App.ActiveDocument is doc)
            self._say()
            return
        self.bar.show()
        camera = render.camera_of_view(self.view)
        sharp = self.gl.devicePixelRatioF()
        size = (int(self.gl.width() * sharp), int(self.gl.height() * sharp))
        place = json.dumps([camera.kind, camera.extent, *map(list, (camera.position, camera.forward, camera.up)), size])
        scene = self.scene(doc)
        if place != self._place:  # (turning: the ordinary view shows, the processor is free)
            self._place = place
            self.picture.hide()
        key = place + json.dumps([scene, self.surroundings(doc)], sort_keys=True)
        if key != self._seen:
            if self._seen is not None:
                self.live._stop_work()
            self._seen, self._since = key, now
        if key != self._shown and now - self._since >= VIEW_REST:
            self._shown = key
            self.live.show(camera, size, scene, self.surroundings(doc))
        if self.touched is not None and now - self.touched >= DESIGN_REST:
            self.touched = None
            self.live.design_changed()
        if key == self._shown and self.touched is None:
            if self.live.poll():
                self.picture.show_pixels(self.live.pixels)
                self.bar.raise_()
            elif not self.picture.isVisible() and self.current:
                self.picture.show()
                self.bar.raise_()
        self.picture.place()
        if self.live.state == "failed":
            self.picture.hide()
        self._say()

    def words(self):
        live = self.live
        if self.waits:
            return "In-canvas Render waits: %s" % self.waits
        if live.state == "failed":
            return live.message
        if self._seen != self._shown:
            return "In-canvas Render: waits until the view rests"
        if not live.passes:
            return "In-canvas Render paused" if live.paused else "Starting... %s" % clock(live.seconds)
        head = {"done": "Finished", "paused": "Paused"}.get(live.state, "Rendering")
        less = ""
        if live.pixels is not None and not live.small:
            full = int(self.gl.width() * self.gl.devicePixelRatioF())
            if live.pixels.shape[1] < full - 1:
                less = ", made at %d x %d pixels" % (live.pixels.shape[1], live.pixels.shape[0])
        return "%s  %s   %d of %d light paths, %s%s" % (
            head, clock(live.seconds), live.paths, live.limit, core.fineness(live.paths), less,
        )  # fmt: skip

    def _say(self):
        self.bar.say(self.words(), self.live.progress, self.live.paused and not self.waits, self.current)
        self.bar.buttons["pause"].setEnabled(not self.waits and self.live.state not in ("done", "failed"))

    def remove(self):
        self.timer.stop()
        for module in (App, Gui):
            try:
                module.removeDocumentObserver(self.watch)
            except Exception:
                pass
        self.live.close()
        for widget in (self.picture, self.bar):
            try:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            except RuntimeError:
                pass  # (gone with its view)


def write(pixels, path):
    """Pixels as a PNG file, there only when it is whole; its path."""
    path = render.checked_path(path)
    part = path + ".part"
    try:
        with open(part, "wb") as handle:
            handle.write(images.png_bytes(pixels))
        os_files.move_path(part, path)
    finally:
        if os.path.isfile(part):
            os.remove(part)
    return path
