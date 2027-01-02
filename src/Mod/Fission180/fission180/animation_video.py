# SPDX-License-Identifier: LGPL-2.1-or-later
"""Publish Video (ANIMATION workspace): the storyboards rendered from the 3D view frame by
frame into a real video file on this computer. Spec: docs/fission180/parity/animation.md.

What is written (no encoder program, library or install needed: Fission 180 writes them itself):

    MP4 (H.264)         the default, as in Fusion: mp4_h264_core.Mp4Writer, plain Python and
                        numpy (both come with FreeCAD on Windows and Linux). Plays in
                        Windows' Media Player and Photos, phones, browsers, VLC.
    AVI (Motion JPEG)   every frame is a JPEG picture (Qt writes those) in an AVI container
                        written by animation_video_core.AviWriter. Plays in VLC, mpv,
                        Windows' players, ffmpeg.
    PNG images          one picture per frame in a folder.

(Until 0.1.0-beta.4.5 MP4 needed the ffmpeg program installed: FreeCAD's Windows build has no
FFmpeg library and no Qt Multimedia.)

The frames are rendered off screen (the view's saveImage) at the size asked, one per timer
tick, so the window stays alive, shows the progress and Cancel stops it. Nothing of the
design changes; when it ends the view shows the playhead's moment again.

A video file is written under a name of its own beside the one asked (PART_SUFFIX) and takes
that name only once it is complete: a video stopped half way (Cancel, an error, the design or
the program closed meanwhile) never leaves a half-written file under the name asked, nor takes
away a file of that name that was there before. A design closed while its video is written
ends the video at once (its 3D view is going: touching it would crash).
"""

import errno
import os
import shutil
import tempfile

import FreeCAD as App

from . import animation, animation_view, log, os_files, warn
from . import animation_core as core
from . import animation_video_core as video
from .compat import QtCore, QtGui
from .i18n import tjoin, tr

FRAME_RATES = (12, 24, 30, 60)
MAX_MP4_WIDTH, MAX_MP4_HEIGHT = 4096, 2304  # (mp4_h264_core: what Windows plays)
EXTENSIONS = {"avi": "avi", "mp4": "mp4", "png": "png"}
JPEG_QUALITY = 92
_JOB = [None]
PART_SUFFIX = ".part"  # the file being written: "Video.mp4.part" until it is complete
CLOSED = tr("the design was closed")
_LIVE = []  # the jobs not finished yet (Publish Video's, Motion Study's Save Video, the AI's)
_WATCH = [None]


def part_path(path):
    """Where the video asked at `path` is written until it is complete."""
    return path + PART_SUFFIX


class _Watch:
    """A design closed (also by quitting the program) ends its videos at once."""

    def slotDeletedDocument(self, doc):
        try:
            name = doc.Name
        except Exception:
            return
        for job in list(_LIVE):
            try:
                if not job.finished and job.doc_name == name:
                    job.design_closed()
            except Exception as exc:
                warn("publish video: %s" % exc)


def _watch():
    if _WATCH[0] is None:
        try:
            _WATCH[0] = _Watch()
            App.addDocumentObserver(_WATCH[0])
        except Exception as exc:
            _WATCH[0] = None
            warn("publish video: closed designs not watched (%s)" % exc)


def mp4_problem():
    """Why MP4 cannot be written here (None: it can). It needs numpy, which FreeCAD ships."""
    try:
        from . import mp4_h264_core  # noqa: F401  (imports numpy)
    except Exception as exc:
        return tr(
            "MP4 needs the numpy module of FreeCAD's Python, which is missing here ({error}).",
            error=str(exc),
        )
    return None


def formats():
    """[(key, text, enabled, tip)] of the file types the dialog offers (MP4 first: Fusion's)."""
    problem = mp4_problem()
    return [
        (
            "mp4",
            tr("MP4 video (H.264)"),
            problem is None,
            problem
            or (
                tr(
                    "Written by Fission 180 itself, nothing to install: plays in Windows' Media "
                    "Player and Photos, phones, browsers and VLC (at most {width} x {height} pixels)",
                    width=MAX_MP4_WIDTH,
                    height=MAX_MP4_HEIGHT,
                )
            ),
        ),
        (
            "avi",
            tr("AVI video (Motion JPEG)"),
            True,
            tr("Written by Fission 180 itself: plays in VLC, mpv and Windows' players"),
        ),
        ("png", tr("PNG images (one per frame)"), True, tr("A folder of numbered pictures")),
    ]


def default_format():
    return "mp4" if mp4_problem() is None else "avi"


def encoder_note():
    if mp4_problem() is None:
        return (
            tr("Fission 180 writes the video itself: MP4 (H.264) and AVI need nothing installed.")
        )
    return mp4_problem()


def window_size(doc):
    """The size of the design's 3D view in pixels (even numbers)."""
    view = animation_view.view_of(doc)
    try:
        w, h = view.getSize()
        return video.even(w), video.even(h)
    except Exception:
        return 1280, 720


def default_path(doc, name, extension="avi"):
    folder = ""
    try:
        if doc.FileName:
            folder = os.path.dirname(doc.FileName)
    except Exception:
        folder = ""
    if not folder or not os.path.isdir(folder):
        folder = os.path.expanduser("~")
    base = "%s %s" % (doc.Label, name)
    safe = "".join(c if c.isalnum() or c in " -_." else "_" for c in base).strip() or "animation"
    return os.path.join(folder, "%s.%s" % (safe, extension))


def frame_list(doc, names, fps):
    """[(storyboard name, time)] of every frame, storyboard after storyboard."""
    frames = []
    for name in names:
        length = animation.duration(doc, name)
        for t in core.frame_times(length, fps):
            frames.append((name, t))
    return frames


def check(doc, settings):
    """The settings made safe, or AnimationError saying what to change."""
    names = [n for n in settings.get("names") or [] if n in animation.storyboards(doc)]
    names = [n for n in names if animation.duration(doc, n) > 0]
    if not names:
        raise core.AnimationError(
            tr("There is nothing to publish: the storyboard has no action yet. Move the playhead "
            "past 0 and transform or explode a component first.")
        )
    kind = settings.get("format") or default_format()
    if kind not in EXTENSIONS:
        raise core.AnimationError(tr("Choose a file type."))
    if kind == "mp4" and mp4_problem() is not None:
        raise core.AnimationError(tjoin(" ", [mp4_problem(), tr("Choose AVI instead.")]))
    path = (settings.get("path") or "").strip()
    if not path:
        raise core.AnimationError(tr("Say where to save the video (Save As)."))
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.splitext(path)[1].lower() != "." + EXTENSIONS[kind]:
        # (a .avi name for an MP4: the name follows the type)
        path = video.without_ending(path) + "." + EXTENSIONS[kind]
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise core.AnimationError(tr('The folder "{folder}" does not exist.', folder=folder))
    if not os.access(folder, os.W_OK):
        raise core.AnimationError(tr('The folder "{folder}" cannot be written to.', folder=folder))
    fps = int(settings.get("fps") or 24)
    if fps < 1 or fps > 120:
        raise core.AnimationError(tr("Choose between 1 and 120 frames a second."))
    width, height = video.even(settings.get("width") or 0), video.even(settings.get("height") or 0)
    if width < 16 or height < 16 or width > 8192 or height > 8192:
        raise core.AnimationError(tr("The video's size must be between 16 and 8192 pixels a side."))
    if kind == "mp4" and (width > MAX_MP4_WIDTH or height > MAX_MP4_HEIGHT):
        raise core.AnimationError(
            tr(
                "An MP4 can be at most {width} x {height} pixels (larger ones do not play in Windows' "
                "players): make it smaller, or choose AVI or PNG.",
                width=MAX_MP4_WIDTH,
                height=MAX_MP4_HEIGHT,
            )
        )
    return {
        "names": names,
        "format": kind,
        "path": path,
        "fps": fps,
        "width": width,
        "height": height,
    }


class Job:
    """One Publish Video run: a frame per timer tick, then the file."""

    def __init__(self, doc, settings, on_progress=None, on_finished=None):
        self.doc = doc
        self.doc_name = doc.Name
        self.gone = False  # its design was closed
        self.settings = settings
        self.on_progress = on_progress
        self.on_finished = on_finished
        self.frames = frame_list(doc, settings["names"], settings["fps"])
        self.boards = {n: animation.storyboard(doc, n) for n in settings["names"]}
        self.view = animation_view.view_of(doc)
        self.done = 0
        self.error = None
        self.result = None
        self.finished = False
        self.cancelled = False
        self.camera = animation_view.camera_of(self.view) if self.view is not None else None
        self.folder = tempfile.mkdtemp(prefix="fission180-video-")
        self.writer = None
        self.out_folder = None
        self.part = None  # the file being written (it takes settings["path"] when complete)
        kind = settings["format"]
        # PNG pictures too go into a part folder that takes the name when every one is there
        # (an older folder of pictures of that name stays until then); a file or folder that
        # cannot be made (a full disk, a folder that cannot be written) is said in plain words
        self.final = settings["path"]
        if kind == "png":
            self.final = video.without_ending(self.final)
        self.part = part_path(self.final)
        try:
            if kind == "avi":
                self.writer = video.AviWriter(
                    self.part, settings["width"], settings["height"], settings["fps"]
                )
            elif kind == "mp4":
                from . import mp4_h264_core

                self.writer = mp4_h264_core.Mp4Writer(
                    self.part, settings["width"], settings["height"], settings["fps"]
                )
            elif kind == "png":
                shutil.rmtree(self.part, ignore_errors=True)
                os.makedirs(self.part, exist_ok=True)
                self.out_folder = self.part
        except OSError as exc:
            shutil.rmtree(self.folder, ignore_errors=True)
            _remove_part(self.part)
            raise core.AnimationError(plain_error(exc))
        self.timer = QtCore.QTimer()
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._tick)
        _LIVE.append(self)
        _watch()

    def _alive(self):
        """The design and its 3D view are still there (a design closed while its video is
        written: its view is gone, touching it would crash)."""
        if self.gone:
            return False
        try:
            return self.doc_name in App.listDocuments() and animation_view.view_of(self.doc) is not None
        except Exception:
            return False

    def design_closed(self):
        """Its design is being closed: the video ends now, nothing of it kept, the view not
        touched."""
        self.gone = True
        self._end(error=CLOSED)

    def start(self):
        if self.view is None:
            raise core.AnimationError(tr("The design's 3D view is not open."))
        log(
            "publishing %d frames (%s, %d x %d, %d fps) to %s"
            % (
                len(self.frames),
                self.settings["format"],
                self.settings["width"],
                self.settings["height"],
                self.settings["fps"],
                self.settings["path"],
            )
        )
        self.timer.start()

    def _tick(self):
        try:
            if self.finished:
                return
            if not self._alive():
                self.gone = True
                self._end(error=CLOSED)
                return
            if self.done >= len(self.frames):
                self._encode()
                return
            name, t = self.frames[self.done]
            self._render(self.boards[name], t, self.done)
            self.done += 1
            if self.on_progress is not None:
                self.on_progress(self.done, len(self.frames))
        except OSError as exc:
            self._end(error=plain_error(exc))  # (a full disk: said in plain words)
        except Exception as exc:
            self._end(error=str(exc))

    def _show_frame(self, board, t):
        """Put the design as it is at this frame (subclasses: another source of frames)."""
        animation_view.show(self.doc, board, t, camera=True)

    def _restore_view(self):
        """The view as it was: the playhead's moment and the person's camera."""
        if not self._alive():
            return
        if self.camera is not None and self.view is not None:
            animation_view.set_camera(self.view, self.camera)
        from . import animation_ui

        if animation_ui.active() and App.ActiveDocument is self.doc:
            animation_ui.refresh_view(force=True)
            animation_ui._remember_camera()
        else:  # (its design is not the one in front any more: drawn as the design has it)
            animation_view.restore(self.doc)

    def _render(self, board, t, index):
        self._show_frame(board, t)
        s = self.settings
        shot = os.path.join(self.folder, "shot.png")
        if os.path.isfile(shot):
            os.remove(shot)
        from . import view_effects

        with view_effects.in_pictures(self.view):  # the light and effects on the screen
            self.view.saveImage(shot, s["width"], s["height"], "Current")
        image = QtGui.QImage(shot)
        if image.isNull():
            raise IOError(tr("the 3D view gave no picture for frame {number}", number=index + 1))
        if image.width() != s["width"] or image.height() != s["height"]:
            image = image.scaled(
                s["width"], s["height"], QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation
            )
        if s["format"] == "png":
            if not image.save(video.numbered(self.out_folder, index, "png"), "PNG"):
                raise IOError(tr("frame {number} could not be written", number=index + 1))
            return
        if s["format"] == "mp4":
            flat = image.convertToFormat(QtGui.QImage.Format_RGB888)
            self.writer.add(_image_bytes(flat), flat.bytesPerLine())
            return
        data = QtCore.QByteArray()
        buffer = QtCore.QBuffer(data)
        buffer.open(QtCore.QIODevice.WriteOnly)
        flat = image.convertToFormat(QtGui.QImage.Format_RGB888)
        if not flat.save(buffer, "JPG", JPEG_QUALITY):
            raise IOError(tr("frame {number} could not be made a JPEG", number=index + 1))
        buffer.close()
        jpeg = bytes(data.data())
        self.writer.add(jpeg)

    def _encode(self):
        s = self.settings
        if s["format"] in ("avi", "mp4"):
            self.writer.close()
        try:
            if s["format"] == "png":
                video.put_pictures(self.part, self.final, os_files.move_path)
                self._end(path=self.final)
                return
            try:
                os_files.move_path(self.part, self.final)  # complete: it takes its name
            except PermissionError:
                # (the older video of that name plays in another program: a long recording is
                # not thrown away for it)
                if not os.path.isfile(self.final):
                    raise
                self.final = os_files.free_name(self.final)
                os_files.move_path(self.part, self.final)
        except OSError as exc:
            self._end(error=plain_error(exc))
            return
        self._end(path=self.final)

    def cancel(self):
        if self.finished:
            return
        self.cancelled = True
        self._end(error="cancelled", quiet=True)

    def _end(self, path=None, error=None, quiet=False):
        if self.finished:
            return
        self.finished = True
        self.timer.stop()
        self.error, self.result = error, path
        if self.writer is not None and not self.writer.closed:
            self.writer.abort()
        if self.part is not None:
            _remove_part(self.part)  # (stopped half way: only what was being written goes)
        shutil.rmtree(self.folder, ignore_errors=True)
        if _JOB[0] is self:
            _JOB[0] = None
        if self in _LIVE:
            _LIVE.remove(self)
        try:
            self._restore_view()
        except Exception as exc:
            warn("publish video: %s" % exc)
        if error == CLOSED or (error and not quiet):
            # (stopped, not a fault: a full disk or a closed design is said in the dialog)
            log("publish video stopped: %s" % error)
        if self.on_finished is not None and not (quiet and self.cancelled):
            try:
                self.on_finished(path, error)
            except Exception as exc:
                warn("publish video: %s" % exc)


def _remove_part(path):
    """The file or folder of pictures being written, when a run stopped half way."""
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        elif os.path.exists(path):
            os.remove(path)
    except Exception as exc:
        warn("publish video: %s not removed (%s)" % (path, exc))


def plain_error(exc):
    """Words for a person for a video file that could not be written."""
    code = getattr(exc, "errno", None)
    if code in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        return (
            tr("The disk is full: free some space, or save the video in another place, and try "
            "again. Nothing was saved.")
        )
    if code in (errno.EACCES, errno.EPERM, errno.EROFS):
        return tr("That folder cannot be written to: choose another place to save the video.")
    reason = getattr(exc, "strerror", None) or str(exc)
    return tr("The video could not be written ({reason}). Nothing was saved.", reason=reason)


def _image_bytes(image):
    """The pixel bytes of a QImage (PySide's bits() differs between versions)."""
    try:
        return bytes(image.constBits())
    except Exception:
        bits = image.bits()
        try:
            bits.setsize(image.sizeInBytes())
        except Exception:
            pass
        return bytes(bits)


def start(doc, settings, on_progress=None, on_finished=None):
    """Start publishing; returns the Job. AnimationError refuses with what to change."""
    if _JOB[0] is not None and not _JOB[0].finished:
        raise core.AnimationError(tr("A video is being published already: wait for it or cancel it."))
    job = Job(doc, check(doc, settings), on_progress, on_finished)
    _JOB[0] = job
    try:
        job.start()
    except Exception:
        job._end(error=tr("could not start"), quiet=True)
        raise
    return job


def running():
    job = _JOB[0]
    return job is not None and not job.finished


def cancel():
    job = _JOB[0]
    if job is not None and not job.finished:
        job.cancel()
        log("publish video cancelled")


def publish(doc, settings):
    """Publish without a window (golden models, AI tools, tests): renders every frame now and
    returns the path. Needs the design's 3D view (the program's window)."""
    if not App.GuiUp:
        raise core.AnimationError(
            tr("Publishing a video needs the program's window: it renders the 3D view.")
        )
    job = Job(doc, check(doc, settings))
    if job.view is None:
        job._end(error=tr("no view"), quiet=True)
        raise core.AnimationError(tr("The design's 3D view is not open."))
    while not job.finished:
        job._tick()
    if job.error:
        raise core.AnimationError(tr("The video could not be written: {error}", error=job.error))
    return job.result
