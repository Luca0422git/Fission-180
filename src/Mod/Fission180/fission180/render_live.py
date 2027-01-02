# SPDX-License-Identifier: LGPL-2.1-or-later
"""The picture that gets finer while one looks (In-canvas Render), without a window:
docs/fission180/dev/briefs/track-f2.md, 1. render_canvas.py lays it over the 3D view.

    live = Live(doc)
    live.show(camera, size, scene)      the view and the light it is to show (again whenever they
                                        change: the picture starts anew)
    live.design_changed()               a body, a color changed: what changed is read again
    live.poll()                         one turn of work; True when `pixels` is a new picture
    live.pause(True/False), close()

The renderer gives a picture only when it ends, so it is started again and again: two small, rough
pictures first, then passes of the whole size with a few light paths each, every one with other
random numbers. Their light is averaged by the number of paths: after 160 paths the picture is as
fine as one made with 160 at once, and nothing is thrown away. The bodies stand in a file of their
own (model.xml) that every pass includes: they are read once, and again only when they change.
"""

import json
import os
import tempfile
import threading
import time

import FreeCAD as App

from . import appearance, bodies, os_files, render, render_ahead, warn
from . import render_core as core
from . import render_images as images
from .i18n import tr

# the first pictures: (how many times smaller, light paths, the size of the light's map)
ROUGH = ((3, 8, 512), (2, 8, 1024))
LIGHT_MAP = 1024
READ_TURN = 0.03  # seconds of reading bodies in one turn
MODEL, SCENE, PICTURE = "model.xml", "scene.xml", "picture.exr"


def marks(doc):
    """What the design's picture depends on besides view and light: another list, another picture."""
    shown = render.visible(doc) + render.shown_decals(doc)
    return [(body.Name, fingerprint(body)) for body in shown] + [("", repr(cut)) for cut in render.shown_cuts(doc)]


def fingerprint(body):
    """What the picture of a body depends on: another one, and it is read again."""
    from . import decal, mesh

    if decal.is_decal(body):
        own = [str(decal.drawn_place(body)), [str(p) for p in decal.copy_places(body)], body.ImageFile]
        own += [int(body.Opacity), len(body.MeshPoints), str(body.MeshPoints[:3]), str(body.MeshUV[:3])]
        own += [str(body.MeshPoints[-1:]), bool(bodies.on_screen(body.Body))]
        return json.dumps(own)
    if render._is_mesh(body):
        whole = body.Mesh  # (not a copy in the design's place: a big one takes seconds)
        look, _faces = render.looks_of(body, None, 0)
        own = [whole.CountFacets, str(whole.BoundBox), repr(whole.Area), repr(whole.Volume)]
        # (a hole that went to the other side of the middle keeps all four)
        own.append(mesh.mesh_stamp(body))
        return json.dumps(own + [list(body.getGlobalPlacement().toMatrix().A), look, render._opacity(body)])
    step = render._step_of(body)
    shape = step.Shape if step is not None else body.Shape
    place = body.getGlobalPlacement().toMatrix().A
    look = [appearance.get(body), appearance.default_look(body.Document), render._opacity(body)]
    from . import electronics_board3d_look

    return json.dumps([shape.hashCode(), list(place), look, electronics_board3d_look.mark_of(body)], sort_keys=True, default=str)


def _held(body):
    """The shape a body was read from, kept while its triangles are: its number (hashCode) is its place in
    the memory, and a shape made after this one was let go could get the same."""
    if render._is_mesh(body):
        return None
    step = render._step_of(body)
    return step.Shape if step is not None else getattr(body, "Shape", None)


class _Work(render.Job):
    """One turn of the renderer (or of writing the bodies) in the picture's folder: a Job's way to
    write bodies and to run the program, without its stages."""

    def __init__(self, folder, program=None, quality=1):
        self.folder, self.program, self.quality = folder, program, quality
        self.preview = True
        self.parts, self.made = [], None
        self.done, self.failure = 0.0, None
        self.seconds = 0.0
        self._cancel, self._process, self._output = False, None, ""
        self._worker = None

    def begin(self, work):
        began = time.monotonic()

        def run():
            try:
                work(self)
            except Exception as exc:
                self.failure = exc
            finally:
                self.seconds = time.monotonic() - began

        self._worker = threading.Thread(target=run, name="Fission 180 live render", daemon=True)  # no-tr
        self._worker.start()
        return self

    def alive(self):
        return self._worker is not None and self._worker.is_alive()

    def poll(self):  # (stop_all asks every job of the list)
        return not self.alive()

    def ended(self, timeout=None):
        self._worker.join(timeout)


class Live:
    """The design's picture, finer from turn to turn. `state`: "reading", "rendering", "paused",
    "done" or "failed" (then `message` says why)."""

    preview = True  # (not one of the pictures a person waits for)
    path = None

    def __init__(self, doc, limit=core.LIVE_PATHS, denoise=True):
        reason = render.problem()
        if reason is not None:
            raise core.RenderError(reason)
        self.doc_name, self.made_of = doc.Name, doc
        self.program = render.program()
        render._runnable(self.program)
        self.limit, self.denoise = int(limit), bool(denoise)
        self.folder = tempfile.mkdtemp(prefix=render.TEMPORARY + "live-")
        self.state, self.message = "reading", ""
        self.pixels = self.light = None  # the picture: screen colors; the mean light
        self.small = True  # it is the first, rough one
        self.paths = 0
        self.passes = 0
        self.finished = False
        self.reads = 0  # bodies read so far (tests)
        self._spent, self._since = 0.0, None  # seconds of this picture
        self._surroundings = None
        self._view = None  # (camera, size, scene) asked for
        self._stale = True  # the design is to be looked at again
        self._waiting = None  # bodies still to be read
        self._ahead = None  # (render_ahead: the triangles of many of them, made by another program)
        self._parts = {}  # name -> (fingerprint, tolerance, part)
        self._order = []
        self._cuts, self._marks = [], None
        self._written = None  # the core.Scene that stands in MODEL
        self._fresh = True  # the view's picture has not begun
        self._total = None  # the sum of light x paths
        self._work = None
        self._kind = ""
        self._setup, self._per_path = 0.5, 0.0
        self._sky_key = self._sky_light = None
        self._behind = {}
        self._paused = False
        render._LIVE.append(self)

    # -- what it is to show
    def show(self, camera, size, scene, picture=None):
        """Another view, size or light: the picture starts anew. picture: the file of the design's
        own surroundings (render.picture_file)."""
        self._surroundings = picture
        before, scene = self._view, core.settings(scene)
        self._view = (camera, core.live_size(*size), scene)
        if before is not None and before[2]["relief"] != scene["relief"]:
            self._written = None  # (it stands in the looks)
        self._anew()

    def design_changed(self):
        """Something of the design changed: what of it the picture shows is read again. (The
        picture that shows stays until there is a new one.) Nothing it shows changed: it goes on."""
        if self.finished:
            return
        if not self._stale and self._waiting is None and self.state != "failed":
            if App.listDocuments().get(self.doc_name) is self.made_of and marks(self.made_of) == self._marks:
                return
        self._stale, self._waiting = True, None
        self._not_ahead()
        self._stop_work()

    def _not_ahead(self):
        ahead, self._ahead = self._ahead, None
        if ahead is not None:
            ahead.cancel()

    def _anew(self):
        self._fresh = True
        self._stop_work()
        self.paths, self.passes, self._total = 0, 0, None
        self._behind = {}
        self._spent, self._since = 0.0, None if self._paused else time.monotonic()
        if not self.finished:
            self.state, self.message = ("paused" if self._paused else "reading"), ""

    def pause(self, on):
        """Pause: the processor is free at once; the passes made stay."""
        on = bool(on)
        if on == self._paused or self.finished:
            return
        self._paused = on
        if on:
            self._stop_work()
            if self._since is not None:
                self._spent, self._since = self.seconds, None
            if self.state not in ("done", "failed"):
                self.state = "paused"
        else:
            self._since = time.monotonic()
            if self.state == "paused":
                self.state = "rendering"

    @property
    def paused(self):
        return self._paused

    @property
    def stale(self):
        """The design changed and what shows is from before."""
        return self._stale or self._waiting is not None or self._written is None

    @property
    def seconds(self):
        """How long this picture has been worked on."""
        return self._spent + (time.monotonic() - self._since if self._since is not None else 0.0)

    @property
    def progress(self):
        """0..1 of the light paths, with what the pass under way has done."""
        going = self._work
        now = going.done * going.quality if going is not None and self._kind == "pass" and not self.small else 0
        return min(1.0, (self.paths + now) / float(self.limit))

    # -- its end
    def _stop_work(self):
        if self._work is not None:
            render.Job.cancel(self._work)

    def cancel(self):
        self.close()

    def wait(self, timeout=None):
        """For stop_all (the program closes): nothing of it is left."""
        self.close()

    def close(self):
        if self.finished:
            return
        self.finished = True
        self._not_ahead()
        self._stop_work()
        work, self._work = self._work, None
        if work is not None:
            work.ended(1.0)
        if work is not None and work.alive():
            # (writing a big design cannot be stopped in the middle: the window does not wait for it)
            threading.Thread(target=self._clear_later, args=(work,), daemon=True).start()
        else:
            os_files.drop_folder(self.folder)
        self._parts, self._written, self._total = {}, None, None
        if self in render._LIVE:
            render._LIVE.remove(self)

    def _clear_later(self, work):
        work.ended()
        os_files.drop_folder(self.folder)

    def _fail(self, words):
        self.state, self.message = "failed", str(words)
        if self._since is not None:
            self._spent, self._since = self.seconds, None
        warn("render in the 3D view: %s" % words)

    # -- one turn
    def poll(self):
        """One turn on the caller's thread; True when `pixels` is a new picture."""
        if self.finished or self._view is None:
            return False
        try:
            return self._turn()
        except core.RenderError as exc:
            self._fail(exc)
        except OSError as exc:
            self._fail(os_files.problem(exc))
        except Exception as exc:
            self._fail(tr("The picture could not be made ({error}).", error=str(exc)))
        return False

    def _turn(self):
        if self._work is not None:
            if self._work.alive():
                return False
            work, self._work = self._work, None
            work.ended()
            if work._cancel:
                pass  # (something changed meanwhile)
            elif work.failure is not None:
                raise work.failure
            elif self._kind == "model":
                self._written, self._fresh = work.made, True
                self._forget_picture()
            else:
                self._take(work)
                return True
        if self._paused or self.state in ("done", "failed") and not self._stale and not self._fresh:
            return False
        if self._stale or self._waiting is not None:
            return self._read()
        if self._written is None:
            return self._write_model()
        return self._next_pass()

    def _forget_picture(self):
        """The passes made show the design before the change: the next one begins anew."""
        self.paths, self.passes, self._total, self._behind = 0, 0, None, {}
        self._spent, self._since = 0.0, time.monotonic()

    # -- the design
    def _tolerance(self, made):
        camera, size, scene = self._view
        pixel = self._camera(made).seen(made.middle) / float(min(size))
        return max(made.reach / 20000.0, min(made.reach / 100.0, 0.35 * pixel))

    def _camera(self, made):
        camera, size, scene = self._view
        return camera.changed(
            scene["camera"], scene["focal_length"], made.middle, (made.low, made.high), size
        )

    def _read(self):
        """The bodies that changed, for a moment; the rest at the next turn."""
        doc = self.made_of
        if App.listDocuments().get(self.doc_name) is not doc:
            self.close()
            return False
        if self._stale:
            shown = render.visible(doc)
            box = render.box_of(shown)
            if box is None:
                self._stale, self._order = False, []  # (what is shown again is a change)
                raise core.RenderError(tr("There is nothing to render: no body of the design is visible."))
            self._box = box
            tolerance = self._tolerance(core.Scene(*box))
            self._waiting, self._changed = [], False
            self._cuts, self._marks = render.shown_cuts(doc), marks(doc)
            cut, prints = repr(self._cuts), dict(self._marks)
            order = []
            for body in shown + render.shown_decals(doc):
                order.append(body.Name)
                mark, had = prints.get(body.Name, "") + cut, self._parts.get(body.Name)
                if had is None or had[0] != mark or not 0.1 * tolerance <= had[1] <= 2.5 * tolerance:
                    self._waiting.append((body, mark, tolerance, _held(body)))
            if order != self._order or self._waiting:
                self._changed = True
            self._order = order
            self._parts = {k: v for k, v in self._parts.items() if k in set(order)}
            self._stale = False
            self._not_ahead()
            self._ahead = render_ahead.Ahead([row[0] for row in self._waiting], tolerance)
            if self.state in ("failed", "done") and (self._changed or self._fresh):
                self.state, self.message = "rendering", ""
        if self._ahead is not None and self._ahead.busy():
            return False
        began = time.monotonic()
        while self._waiting and time.monotonic() - began < READ_TURN:
            body, mark, tolerance, held = self._waiting.pop(0)
            from . import decal

            if bodies.alive(body):
                kind = render.Decal_ if decal.is_decal(body) else render.Part_
                self._parts[body.Name] = (mark, tolerance, kind(body, tolerance, self._cuts), held)
                self.reads += 1
        if not self._waiting:
            self._waiting = None
            self._not_ahead()
            if sum(p[2].triangles for p in self._parts.values()) > render.MAX_TRIANGLES:
                raise core.RenderError(
                    tr("The visible bodies have more than {count} million triangles: hide some, or reduce "
                    "the mesh bodies (MESH > Reduce).", count="%d" % ((render.MAX_TRIANGLES // 1000000,)))
                )
            if self._changed:
                self._written = None
        return False

    def _write_model(self):
        work = _Work(self.folder)
        work.made, work.scene = core.Scene(*self._box), self._view[2]
        work.parts = [self._parts[name][2] for name in self._order if name in self._parts]

        def write(work):
            if work._fill():
                with open(work._file(MODEL), "w", encoding="utf-8") as handle:
                    handle.write(work.made.model_text())
                work.made.meshes = []

        self._kind, self.state = "model", "reading"
        self._work = work.begin(write)
        return False

    # -- the picture
    def _next_pass(self):
        camera, size, scene = self._view
        if self._fresh:
            tolerance = self._tolerance(self._written)
            if any(not 0.1 * tolerance <= p[1] <= 2.5 * tolerance for p in self._parts.values()):
                self._stale = True  # (zoomed far in or out: finer or coarser triangles)
                self._fresh = False
                return False
        first, light_map = self._total is None and self.passes < len(ROUGH), LIGHT_MAP
        if first:
            less, paths, light_map = ROUGH[self.passes]
            size = [max(core.MIN_PIXELS, side // less) for side in size]
        else:
            paths = core.next_pass(self.paths, self._setup, self._per_path, self.limit)
        if not paths:
            self.state = "done"
            if self._since is not None:
                self._spent, self._since = self.seconds, None
            return False
        self._fresh = False
        work = _Work(self.folder, self.program, paths)
        work.first, work.size, work.seed, work.light_map = first, tuple(size), self.passes, light_map
        work.asked, work.scene = self._camera(self._written), scene
        work.made, work.picture = self._written, self._surroundings
        self._kind, self.state, self.small = "pass", "rendering", first
        self._work = work.begin(self._render)
        return False

    def _sky(self, work, scene):
        """The light around the design, in the renderer's file once."""
        picture = work.picture if scene["environment"] == core.OWN_PICTURE else None
        key = json.dumps([scene["environment"], scene["rotation"], picture])
        if key != self._sky_key:
            light = render.light_around(scene, picture)
            images.write_exr(os.path.join(self.folder, "environment.exr"), light)
            self._sky_key, self._sky_light = key, light
        return self._sky_light

    def _render(self, work):
        """In the background: one pass, averaged with those before, as a picture."""
        import numpy as np

        sky = self._sky(work, work.scene)
        text = work.made.text(
            work.asked, work.size, work.scene, work.quality, open_background=True,
            denoise=self.denoise, seed=work.seed, model_file=MODEL, quick=work.light_map,
        )  # fmt: skip
        with open(work._file(SCENE), "w", encoding="utf-8") as handle:
            handle.write(text)
        if work._cancel:
            return
        began = time.monotonic()
        work._run()
        if work._cancel:
            return
        work.took = time.monotonic() - began
        light = images.read_exr(work._file(PICTURE)).astype(np.float32) * float(work.quality)
        width, height = work.size
        if not work.first and self._total is not None:
            light += self._total
        work.total, work.count = light, work.quality + (0 if work.first else self.paths)
        key = (work.size, json.dumps([work.scene[k] for k in ("background", "brightness")]))
        behind = self._behind.get(key)
        if behind is None and work.scene["background"] != "color":
            far = core.far_blur(work.asked, work.scene, work.made.middle, work.size)
            behind = images.behind(sky, work.asked, work.size, far) * core.shown_light(work.scene)
            self._behind = {key: behind.astype(np.float32)}
        if work.scene["background"] == "color":
            behind = work.scene["color"]
        mean = light / float(work.count)
        work.pixels = images.developed(mean, work.scene["exposure"], behind)
        work.mean = mean

    def _take(self, work):
        self.pixels, self.light = work.pixels, work.mean
        self.passes += 1
        self.small = work.first
        if work.first:
            # (what one path of the whole size will cost, by this small one)
            whole = self._view[1][0] * self._view[1][1] / float(work.size[0] * work.size[1])
            self._per_path = max(0.0, work.took - 0.8) / work.quality * whole * 0.6
            return
        self.paths, self._total = work.count, work.total
        # took = setup + paths x per_path: the setup is what the renderer spent before its first path
        known = getattr(self, "_seen_pass", None)
        if known is not None and known[0] != work.quality:
            slope = (work.took - known[1]) / (work.quality - known[0])
            if slope > 0.0:
                self._per_path = slope
                self._setup = max(0.1, work.took - slope * work.quality)
        self._seen_pass = (work.quality, work.took)
