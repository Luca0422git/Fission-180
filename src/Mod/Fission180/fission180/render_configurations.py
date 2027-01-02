# SPDX-License-Identifier: LGPL-2.1-or-later
"""Render every configuration (track/together, part 3; spec:
docs/fission180/dev/briefs/track-together.md): one picture for each chosen row of the Configuration
Table, all with the same light and from the same side. No Qt: RENDER > Render, the AI tool
render_picture and the tests use this.

    plan(doc, row_ids, path)           [(row id, name, file)]: "<picture>-<configuration>.png"
    Run(doc, options, row_ids, scale)  the pictures: poll() until it is finished, as render.Job

The rows are made one after the other in a hidden copy of the design (configurations.Variants), so
the design stays on its configuration. Each is read (its triangles) before the first picture is
begun: only then is it known how far back the one camera has to stand to show them all."""

import os
import time

import FreeCAD as App

from . import configurations as conf
from . import configurations_core, export, log, render, warn
from . import render_core as core
from .i18n import pair, shown, tfmt, tjoin, tr, trn

# How big the configurations are in their pictures: (key, name, tip)
SAME, EACH, VIEW = "same", "each", "view"
SCALES = (
    (SAME, tr("The Same in All"), tr("One camera for all: a part twice as long is twice as long in its picture")),
    (EACH, tr("Each Fills Its Picture"), tr("A camera for each: the small ones are shown as big as the big ones")),
    (VIEW, tr("As the 3D View"), tr("What the 3D view shows now, for all: what stands out of it is cut off")),
)
MANY = 2 * render.MAX_TRIANGLES  # of all rows together: more would be too much memory at once
READING = 0.15  # how much of the whole the reading counts for, in the progress


def plan(doc, row_ids, path):
    """[(row id, name, file)] of the pictures Run makes."""
    table = conf.need(doc)
    names = [configurations_core.row(table, row_id)["name"] for row_id in row_ids]
    folder, base = os.path.split(os.path.splitext(path)[0])
    return list(zip(row_ids, names, export.body_file_names(names, folder, base, ".png")))


def replaced(doc, row_ids, path):
    """The files of `plan` that are there already."""
    return [file for _id, _name, file in plan(doc, row_ids, path) if os.path.exists(file)]


def told(failed):
    """[(name, why)] of rows that were not made, as one sentence."""
    rows = [
        why if why.startswith(name + " ") else tfmt("{name} ({reason})", name=name, reason=why)
        for name, why in failed
    ]
    return tr("Not made: {configurations}", configurations=tjoin("; ", rows))


def _corners(box):
    low, high = box
    return [(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]


class _Row:
    def __init__(self, row_id, name, path):
        self.id, self.name, self.path = row_id, name, path
        self.job = None


class Run:
    """The pictures of some configurations. Make it, then poll() (a timer, or wait()) until
    `finished`: the same as render.Job, whose options it takes ("path": the name the pictures'
    names begin with; "fit": how many times closer than what fills the picture)."""

    preview = False

    def __init__(self, doc, options, row_ids, scale=SAME):
        if doc is None:
            raise core.RenderError(tr("Open a design first."))
        reason = render.problem()
        if reason is not None:
            raise core.RenderError(reason)
        if scale not in [s[0] for s in SCALES]:
            raise core.RenderError(tr("There is no scale called {scale}.", scale=scale))
        if not row_ids:
            raise core.RenderError(tr("Choose at least one configuration to render."))
        if options.get("camera") is None:
            raise core.RenderError(tr("Say where the picture is taken from."))
        self.doc, self.made_of, self.doc_name, self.scale = doc, doc, doc.Name, scale
        self.path = render.checked_path(options.get("path"))
        self.options = dict(options, scene=core.settings(options.get("scene") or render.scene_settings(doc)))
        self.options.setdefault("picture", render.picture_file(doc))  # (its own surroundings)
        self.zoom = float(self.options.pop("fit", None) or 1.0)
        self.size = core.picture_size(options.get("width", 1280), options.get("height", 720))
        self.quality = options.get("quality") or "standard"
        core.samples(self.quality)
        self.rows = [_Row(*one) for one in plan(doc, row_ids, self.path)]
        self.count = len(self.rows)
        self.camera = None  # the one for all rows (not for EACH)
        if scale == VIEW:  # (as the design is now: the same for all, whatever their size)
            box = render.box_of(render.visible(doc))
            if box is None:
                raise core.RenderError(tr("There is nothing to render: no body of the design is visible."))
            scene = self.options["scene"]
            middle = [(a + b) / 2.0 for a, b in zip(*box)]
            self.camera = options["camera"].changed(
                scene["camera"], scene["focal_length"], middle, box, self.size
            )
            if self.zoom != 1.0:
                self.camera = self.camera.zoomed(self.zoom, middle)
        self.state, self.stage, self.message = "running", "model", tr("Making a copy of the design")
        self.started = time.time()
        self.finished, self.error = False, None
        self.files, self.failed = [], []  # [(name, file)], [(name, reason)]
        self.pictures = []  # [(name, a small copy of the picture)]
        self.note = ""  # what else the person has to know about the finished pictures
        self._read, self._ready = 0, []  # rows looked at; those with a job
        self._reading = None
        self._now = None
        self._let_go = []  # stopped pictures whose thread was still at work
        self._variants = None
        self._cancel = False
        render._LIVE.append(self)

    # -- from outside
    def cancel(self):
        self._cancel = True
        if self._now is not None:
            self._now.job.cancel()

    def let_go(self):
        """Stopped now, without waiting for what a thread still does (render.Job.let_go)."""
        self.cancel()
        self.poll()

    @property
    def elsewhere(self):
        """See render.Job."""
        return self._reading is not None and self._reading.job.elsewhere

    @property
    def elapsed(self):
        return time.time() - self.started

    @property
    def result(self):
        return self.files[0][1] if self.files else None

    @property
    def progress(self):
        if self.finished:
            return 1.0 if self.state == "done" else 0.0
        if self.stage == "model":
            return READING * self._read / float(self.count)
        done = len(self.files) + len(self.failed) + (self._now.job.progress if self._now else 0.0)
        return min(1.0, READING + (1.0 - READING) * done / float(self.count))

    def wait(self, timeout=None, tick=None):
        """poll() until it is finished; returns its state. tick(run): called between."""
        while not self.poll():
            if timeout is not None and self.elapsed > timeout:
                self.cancel()
            if tick is not None:
                tick(self)
            if self.stage != "model" or self.elsewhere:
                time.sleep(0.03)
        for job in self._let_go:  # (until nothing of a stopped picture is left)
            job.wait(10.0)
        return self.state

    def poll(self):
        """One turn of work on the caller's thread; True when all is done."""
        if self.finished:
            return True
        front = App.ActiveDocument.Name if App.ActiveDocument else None
        try:
            if self._cancel:
                return self._end("cancelled", self._stopped())
            if self.stage == "model":
                self._read_on()
            else:
                self._render_on()
        except (core.RenderError, configurations_core.ConfigurationError) as exc:
            return self._end("failed", str(exc))
        except Exception as exc:
            warn("render, configurations: %s" % exc)
            return self._end("failed", tr("The pictures could not be made ({error}).", error=str(exc)))
        finally:
            self._in_front(front)
        return self.finished

    def _in_front(self, name):
        """(The hidden copy must not become the active design between two turns.)"""
        now = App.ActiveDocument.Name if App.ActiveDocument else None
        if name and name != now and name in App.listDocuments():
            App.setActiveDocument(name)

    def _stopped(self, closed=False):
        n, count = len(self.files), "%d" % self.count
        if not n:
            return tr("The design was closed: no picture was saved.") if closed else tr("Stopped: no picture was saved.")
        if closed:
            return trn(
                "The design was closed: {n} of {count} pictures was saved.",
                "The design was closed: {n} of {count} pictures were saved.",
                n,
                count=count,
            )
        return trn(
            "Stopped: {n} of {count} pictures was saved.",
            "Stopped: {n} of {count} pictures were saved.",
            n,
            count=count,
        )

    # -- the rows, read one after the other
    def _read_on(self):
        if self._variants is None:
            if self.doc_name not in App.listDocuments():
                raise core.RenderError(tr("The design was closed: no picture was saved."))
            variants = conf.Variants(doc=self.doc)
            variants.__enter__()
            self._variants = variants
            self._say_reading()
            return
        if self._reading is not None:
            job = self._reading.job
            if job.waiting and not job.poll():
                return
            for part in job.parts:  # (what a Section Analysis cuts away is in no picture)
                part.cut()
            if job.finished:  # (too many triangles in this one)
                self._fails(self._reading, job.message)
            else:
                self._ready.append(self._reading)
                if sum(p.triangles for r in self._ready for p in r.job.parts) > MANY:
                    raise core.RenderError(
                        tr("These configurations have more than {count} million triangles together: render "
                        "fewer of them at a time.", count="%d" % ((MANY // 1000000,)))
                    )
            self._reading = None
            self._read += 1
            self._say_reading()
            return
        if self._read < self.count:
            row = self.rows[self._read]
            try:
                self._variants.use(row.id)
                row.job = self._job(self._variants.doc, row)
                self._reading = row
            except (core.RenderError, configurations_core.ConfigurationError) as exc:
                self._fails(row, str(exc))
                self._read += 1
                self._say_reading()
            return
        self._close()
        self._place_cameras()
        self.stage = "render"

    def _say_reading(self):
        if self._read < self.count:
            self.message = tr("Reading {configuration}", configuration=self.rows[self._read].name)

    def _fails(self, row, why):
        self.failed.append((row.name, why))
        log("render, configuration %s: %s" % (row.name, why))

    def _job(self, copy, row):
        # (what the table hides is said by the table: without a window an eye says little)
        without = conf.hidden_by_table(copy)
        options = dict(self.options, path=row.path, without=without)
        if self.scale != VIEW:
            # (from here the triangles are made as fine as this picture needs them; the camera
            # finds its last place when every row has been read)
            box = render.box_of(render.visible(copy, without))
            if box is not None:
                options["camera"] = options["camera"].fitted(_corners(box), self.size)
        return render.Job(copy, options)

    def _place_cameras(self):
        if self.scale == SAME and self._ready:
            self.camera = self._fitted(self._ready)
        for row in self._ready:
            row.job.camera = self.camera if self.camera is not None else self._fitted([row])
            row.job.doc_name, row.job.made_of = self.doc_name, self.doc  # (its copy is closed)

    def _fitted(self, rows):
        """The camera of the first one's kind, moved until it shows what `rows` show together."""
        import numpy as np

        points = np.concatenate(
            [p[0][np.unique(p[1])] for row in rows for part in row.job.parts for p in part.cut()]
        )
        found = rows[0].job.camera.fitted(points, self.size)
        return found if self.zoom == 1.0 else found.zoomed(self.zoom, points.mean(axis=0))

    # -- the pictures, one after the other
    def _render_on(self):
        if self._now is None:
            if not self._ready:
                if self.files:
                    return self._end("done", self._said())
                return self._end("failed", told(self.failed))
            self._now = self._ready.pop(0)
            self._now.job.started = time.time()  # (its own time: it waited for the others)
        row, job = self._now, self._now.job
        done = job.poll()
        doing = pair(job.message[:1].lower() + job.message[1:], shown(job.message))
        self.message = tfmt("{name}: {doing}", name=row.name, doing=doing)
        if not done:
            return None
        self._now = None
        if job.state == "done":
            self.files.append((row.name, job.path))
            if job.note:  # (it is not where it was asked for)
                self.note = tjoin("\n", [note for note in (self.note, job.note) if note])
            self.pictures.append((row.name, render.images.shrunk(job.pixels, 768)))
        elif job.state == "failed":
            self._fails(row, job.message)
        else:  # (stopped, or the design was closed)
            return self._end("cancelled", self._stopped(closed=job.message != job.STOPPED))
        row.job = None
        return None

    def _said(self):
        text = trn("Saved {n} picture", "Saved {n} pictures", len(self.files))
        if self.failed:
            return tjoin(". ", [text, told(self.failed)])
        return text

    def _close(self):
        variants, self._variants = self._variants, None
        if variants is not None:
            try:
                variants.__exit__(None, None, None)
            except Exception as exc:
                warn("render, configurations: closing the copy: %s" % exc)

    def _end(self, state, message):
        self.finished = True
        self.state, self.message = state, message
        self.error = None if state == "done" else message
        for row in self.rows:
            job, row.job = row.job, None
            if job is not None:
                job.let_go()
                self._let_go.append(job)
        self._ready, self._reading, self._now = [], None, None
        self._close()
        if self in render._LIVE:
            render._LIVE.remove(self)
        (warn if state == "failed" else log)(
            "render, configurations: %s after %.1f s: %s" % (state, self.elapsed, message)  # no-tr
        )
        return True
