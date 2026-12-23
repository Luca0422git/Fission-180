# SPDX-License-Identifier: LGPL-2.1-or-later
"""The part turning on a turntable (docs/fission180/dev/briefs/track-f2.md, 4): a row of pictures or a
video, without a window (render_turntable_ui.py has the dialog).

    Turntable(doc, options)     a render.Job of many pictures: poll() until it is finished
    Timing(doc, options)        how long that will take, measured with a few light paths of the first
                                picture: poll() until it is finished, then `seconds`

The camera, the lamps and the light stand still and the part turns, counter-clockwise from above, about
the upright line through its middle. For the renderer it is the other way round: the bodies stay as
they are (one file, read once) and all the rest goes round them, which is the same picture."""

import copy
import math
import os
import tempfile
import time

from . import animation_video_core as video
from . import os_files, render
from . import render_core as core
from . import render_images as images

RenderError = core.RenderError
FEWEST, MOST = 2, 1000
KINDS = {"pictures": "Pictures (PNG)", "video": "Video (MP4)"}
FRAME_RATES = (12, 24, 30)
SHOWN, SHOWN_SIDE = 120, 640  # pictures kept, and their longer side at most, for the window


def turned(camera, scene, middle, degrees):
    """(camera, scene) as the part sees them after it was turned by `degrees`: gone round the other
    way about the upright line through `middle`."""
    a = math.radians(-degrees)
    c, s = math.cos(a), math.sin(a)

    def way(v):
        return (c * v[0] - s * v[1], s * v[0] + c * v[1], v[2])

    def place(p):
        x, y, z = way([float(p[i]) - float(middle[i]) for i in range(3)])
        return [x + float(middle[0]), y + float(middle[1]), z + float(middle[2])]

    out = core.Camera(camera.kind, place(camera.position), way(camera.forward), way(camera.up), camera.extent)
    scene = copy.deepcopy(scene)
    scene["rotation"] = scene["rotation"] - degrees
    scene["focus"] = place(scene["focus"]) if scene["focus"] else []
    for lamp in scene["lamps"]:
        lamp["at"], lamp["azimuth"] = place(lamp["at"]), lamp["azimuth"] - degrees
    return out, scene


def swept(box):
    """Points round all that the design covers while it turns: the rims of the cylinder it stays in."""
    low, high = box
    middle = [(a + b) / 2.0 for a, b in zip(low, high)]
    wide = math.hypot(high[0] - low[0], high[1] - low[1]) / 2.0
    ring = [k * math.pi / 18.0 for k in range(36)]
    return [
        (middle[0] + wide * math.cos(a), middle[1] + wide * math.sin(a), z) for z in (low[2], high[2]) for a in ring
    ]


def in_sight(camera, box, size):
    """The camera, moved back or aside when the turning design would leave the picture."""
    points = swept(box)
    if camera.kind == "perspective" and min(camera.depth(p) for p in points) <= 0.0:
        return camera.fitted(points, size)
    at = camera.project(points, *size)
    if at.min() >= 0.0 and at[:, 0].max() <= size[0] and at[:, 1].max() <= size[1]:
        return camera
    return camera.fitted(points, size)


def checked(options):
    """The options of a turntable made safe: {"kind", "count", "fps", "path"}."""
    kind = options.get("kind") or "pictures"
    if kind not in KINDS:
        raise RenderError("A turntable is one of: %s." % ", ".join(KINDS))
    try:
        count, fps = int(options.get("count") or 36), int(options.get("fps") or 12)
    except (TypeError, ValueError):
        raise RenderError("The number of pictures is a whole number.")
    if not FEWEST <= count <= MOST:
        raise RenderError("A turntable has %d to %d pictures." % (FEWEST, MOST))
    if not 1 <= fps <= 120:
        raise RenderError("A video shows 1 to 120 pictures a second.")
    return {"kind": kind, "count": count, "fps": fps}


def checked_path(path, kind):
    """Where it goes: a folder for pictures, an .mp4 file for a video."""
    path = str(path or "").strip()
    if not path:
        raise RenderError("Say where to save the turntable.")
    path = video.without_ending(os.path.abspath(os.path.expanduser(path)))
    if kind == "video":
        path += ".mp4"
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise RenderError('The folder "%s" does not exist.' % folder)
    if not os.access(folder, os.W_OK):
        raise RenderError('The folder "%s" cannot be written to.' % folder)
    if kind == "pictures" and os.path.isfile(path):
        raise RenderError('There is a file called "%s": the pictures need a folder. Give another name.' % path)
    return path


def default_path(doc, kind):
    base = os.path.splitext(render.default_path(doc))[0] + " turntable"
    path = base + (".mp4" if kind == "video" else "")
    number = 2
    while os.path.exists(path):
        path = "%s %d%s" % (base, number, ".mp4" if kind == "video" else "")
        number += 1
    return path


class Turntable(render.Job):
    """options: as render.Job's ("width", "height", "quality", "transparent", "camera", "scene",
    "picture") and "kind" ("pictures" or "video"), "count", "fps", "path"."""

    def __init__(self, doc, options):
        self.plan = checked(options)
        self.kind, self.count, self.fps = (self.plan[k] for k in ("kind", "count", "fps"))
        options = dict(options)
        if self.kind == "video":
            from . import animation_video, mp4_h264_core

            if animation_video.mp4_problem() is not None:
                raise RenderError(animation_video.mp4_problem())
            width, height = (video.even(options.get(k) or n) for k, n in (("width", 1280), ("height", 720)))
            if width > mp4_h264_core.MAX_WIDTH or height > mp4_h264_core.MAX_HEIGHT:
                raise RenderError(
                    "A video can be at most %d x %d pixels (larger ones do not play in Windows' players)."
                    % (mp4_h264_core.MAX_WIDTH, mp4_h264_core.MAX_HEIGHT)
                )
            options.update(width=width, height=height, transparent=False)
        self.target = self._where(options)
        super().__init__(doc, dict(options, preview=True, path=None, fit=None))
        self.preview = False
        self.quality = options.get("quality") or "standard"
        core.samples(self.quality)
        self.path = self.target
        try:
            self._begin()
        except Exception:
            self._end("failed", "The turntable could not be started.")
            raise

    def _where(self, options):
        return checked_path(options.get("path"), self.kind)

    def _begin(self):
        self.camera = in_sight(self.camera, (self.made.low, self.made.high), self.size)
        self.tolerance = self._tolerance()
        self.still = (self.camera, self.scene)
        self.index = 0
        self.frame_seconds = []
        self._frame_began = None
        self._writer = None
        self.frames = []  # small copies of some of the pictures, for the window that shows it turning
        # (made beside the place it goes to: the last step is then a renaming)
        folder = os.path.dirname(self.target)
        if self.kind == "video":
            self._part = self.target + ".part"
        else:
            self._part = tempfile.mkdtemp(prefix=".turntable-", dir=folder)
        self.message_of = "Rendering picture %d of %d"

    # -- how far
    @property
    def progress(self):
        if self.finished:
            return 1.0 if self.state == "done" else 0.0
        if self.stage == "model":
            return 0.01 * (1.0 - len(self.waiting) / float(max(1, self.total)))
        now = {"scene": 0.0, "render": self.done, "picture": 1.0}[self.stage]
        return 0.01 + 0.99 * min(1.0, (self.index + now) / float(self.count))

    @property
    def left(self):
        """The seconds it still takes, by the pictures made; None before the first is done."""
        if not self.frame_seconds:
            return None
        mean = sum(self.frame_seconds) / len(self.frame_seconds)
        return max(0.0, mean * (self.count - self.index) - (time.time() - (self._frame_began or time.time())))

    # -- its stages, picture after picture
    def _start(self, stage, work, message):
        if stage == "scene":
            self._frame_began = time.time()
        if stage in ("scene", "render", "picture"):
            message = self.message_of % (self.index + 1, self.count)
        return super()._start(stage, work, message)

    def _next(self):
        if self._cancel:
            return self._end("cancelled", "Stopped: nothing was saved.")
        if self.stage == "scene":
            return self._start("render", self._run, "")
        if self.stage == "render":
            return self._start("picture", self._develop, "")
        self.frame_seconds.append(time.time() - self._frame_began)
        self.index += 1
        self.done = 0.0
        if self.index < self.count:
            return self._start("scene", self._write_scene, "")
        self._put_away()
        return self._end("done", "Saved %s" % self.target)

    def _write_scene(self):
        if self.index == 0:
            if not self._fill():
                return
            with open(self._file("model.xml"), "w", encoding="utf-8") as handle:
                handle.write(self.made.model_text())
            self.triangles, self.made.meshes, self.parts = self.made.triangles, [], []
        camera, scene = turned(*self.still, self.made.middle, 360.0 * self.index / self.count)
        self.camera, self.scene = camera, scene
        sky = render.light_around(scene, self.surroundings)
        images.write_exr(self._file("environment.exr"), sky)
        self._sky = sky * core.shown_light(scene)
        if self._cancel:
            return
        text = self.made.text(
            camera, self.size, scene, self.quality, open_background=True, denoise=self.denoise, model_file="model.xml"
        )
        with open(self._file("scene.xml"), "w", encoding="utf-8") as handle:
            handle.write(text)

    def _develop(self):
        self.preview = True  # (the pixels alone: this class says where they go)
        try:
            super()._develop()
        finally:
            self.preview = False
        if self._cancel:
            return
        if self.index % max(1, self.count // SHOWN) == 0:
            less = max(1, -(-max(self.size) // SHOWN_SIDE))
            self.frames.append(self.pixels[::less, ::less, :3].copy())
        if self.kind == "video":
            from . import mp4_h264_core

            if self._writer is None:
                self._writer = mp4_h264_core.Mp4Writer(self._part, self.size[0], self.size[1], self.fps)
            self._writer.add(self.pixels)
        else:
            with open(video.numbered(self._part, self.index, "png"), "wb") as handle:
                handle.write(images.png_bytes(self.pixels))

    def _put_away(self):
        if self.kind == "video":
            self._writer.close()
            self._writer = None
            os_files.move_path(self._part, self.target)
        else:
            os.chmod(self._part, 0o755)  # (a temporary folder is for its maker alone)
            video.put_pictures(self._part, self.target, os_files.move_path)

    def _end(self, state, message):
        writer, self._writer = getattr(self, "_writer", None), None
        if writer is not None:
            writer.abort()
        part = getattr(self, "_part", None)
        if part is not None and state != "done":
            if os.path.isdir(part):
                os_files.drop_folder(part)
            elif os.path.isfile(part):
                os.remove(part)
        return super()._end(state, message)


class Timing(Turntable):
    """The first picture twice, small and smaller, as fine as it will be: what starting costs, and what
    each pixel does. `each`: the seconds of one picture, `seconds`: of the whole turntable, when it is
    finished. (A picture's light paths end where it is clean already: only making it tells how soon.)"""

    FIRST, SECOND = 0.12, 0.34  # of the picture's sides
    PATIENCE = 8.0  # seconds the second one may take

    def __init__(self, doc, options):
        self.seconds = self.each = None
        self.runs = []  # (pixels, seconds)
        super().__init__(doc, options)
        self.preview = True  # (nothing said in the report)
        self.whole = self.size
        self.size = self._smaller(self.FIRST)

    def _smaller(self, share):
        return tuple(max(core.MIN_PIXELS, video.even(side * share)) for side in self.whole)

    def _where(self, options):
        return os.path.join(tempfile.gettempdir(), "fission180-turntable")  # (never written)

    def _begin(self):
        kind, self.kind = self.kind, "video"  # (no folder is made)
        super()._begin()
        self.kind, self._part = kind, None

    def _next(self):
        if self._cancel:
            return self._end("cancelled", "Stopped")
        if self.stage == "scene":
            return self._start("render", self._run, "")
        if self.stage == "render":
            self.runs.append((self.size[0] * self.size[1], self.timings["render"]))
            if len(self.runs) == 1:
                pixels, took = self.runs[0]
                whole = max(1e-3, took - 0.3) / pixels * self.whole[0] * self.whole[1]
                self.size = self._smaller(max(1.6 * self.FIRST, min(self.SECOND, math.sqrt(self.PATIENCE / whole))))
                return self._start("scene", self._write_scene, "")
            return self._start("picture", self._develop, "")
        self._work_out()
        return self._end("done", "")

    def _fill(self):
        return True if self.runs else super()._fill()

    def _write_scene(self):
        if self.runs:  # (the bodies are written: only the picture's size is another)
            camera, scene = self.still
            text = self.made.text(camera, self.size, scene, self.quality, open_background=True,
                                  denoise=self.denoise, model_file="model.xml")  # fmt: skip
            with open(self._file("scene.xml"), "w", encoding="utf-8") as handle:
                handle.write(text)
        else:
            super()._write_scene()
            self.writing = time.time() - self._frame_began

    def _develop(self):
        render.Job._develop(self)
        if self.kind == "video":  # (the encoder is ours too, and not quick)
            from . import mp4_h264_core

            mp4_h264_core.H264Encoder(self.size[0], self.size[1], self.fps).encode(self.pixels)
        else:
            images.png_bytes(self.pixels)

    def _work_out(self):
        (few, a), (many, b) = self.runs
        whole = self.whole[0] * self.whole[1]
        per_pixel = max(0.0, b - a) / max(1, many - few)
        setup = max(0.0, a - few * per_pixel)
        self.each = setup + per_pixel * whole + self.writing + self.timings["picture"] * whole / float(many)
        self.seconds = self.timings.get("model", 0.0) + self.count * self.each


def in_words(seconds):
    """A time as a person says it: "40 seconds", "12 minutes", "2 hours 10 minutes"."""
    if seconds < 90:
        return "%d seconds" % max(1, int(round(seconds / 5.0) * 5) if seconds > 20 else round(seconds))
    minutes = int(round(seconds / 60.0))
    if minutes < 90:
        return "%d minutes" % minutes
    hours, minutes = divmod(int(round(seconds / 600.0)) * 10, 60)
    return "%d hour%s%s" % (hours, "" if hours == 1 else "s", " %d minutes" % minutes if minutes else "")
