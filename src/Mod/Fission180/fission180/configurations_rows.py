# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every configuration built and measured without touching the design (track D2): which can be built, which
step fails in the others and why, and the volume, mass and size of each. No Qt.

    check = Check(doc)            # every row, or the ids given
    while check.poll(): ...       # now and then (a timer): takes in what is new
    check.results                 # {row id: {"ok", "why", "volume", "mass", "size"}}
    check.stop()

The work is done by a second FreeCAD without a window (configurations_worker.py) on a copy of the design
as it is in memory, so the person goes on working. Where no second program can be started (Quest) a
hidden copy is used here, one row each poll. When the second program breaks off in a row, that row is
marked with it and the rest is done by a new one."""

import json
import os
import shutil
import subprocess
import tempfile

import FreeCAD as App

from . import bodies, configurations as conf, design_save, export, log, material, os_files, warn
from . import configurations_core as core
from .i18n import known_text, tr, trn

HERE = [False]  # (tests: True never starts a second program)
ENV = "FISSION180_ROWS_JOB"
BROKE_OFF = tr("The program broke off while it built this configuration.")


# -- one row -----------------------------------------------------------------------------------
def measured(doc, row_id):
    """{"id", "ok", "why", "volume" (mm3), "mass" (kg, None: a body has no known density), "size"
    ([x, y, z] mm), "bodies"} of a configuration; `doc`, a copy, becomes it. One that has a step that
    fails gets no numbers: they would be those of another part."""
    found = {"id": row_id, "ok": False, "why": ""}
    try:
        found["why"] = conf.activate(doc, row_id)
        if found["why"]:
            return found
        off = conf.hidden_by_table(doc)
        shown = [b for b in export.exportable_bodies(doc, meshes=False) if b.Name not in off]
        box = App.BoundBox()
        volume, mass = 0.0, 0.0
        for body in shown:
            volume += float(body.Shape.Volume)
            weight = material.mass(body)
            mass = None if mass is None or weight is None else mass + weight
            box.add(bodies.global_shape(body).optimalBoundingBox(False, False))
        found.update(
            ok=True,
            volume=volume,
            mass=mass,
            size=[box.XLength, box.YLength, box.ZLength] if shown else [0.0, 0.0, 0.0],
            bodies=len(shown),
        )
    except Exception as exc:
        found["why"] = str(exc) or exc.__class__.__name__
    return found


# -- has the design changed since --------------------------------------------------------------
_CHANGES = {}  # {design's name: how often something in it changed, but by a switch}
_ONLY_NAMES = ("Fission180DimensionNames", "Label")  # (written while a panel looks at the design)


class _Watch:
    def _count(self, doc):
        name = doc.Name
        if name in _CHANGES and name not in conf.ACTIVATING:
            _CHANGES[name] += 1

    def slotChangedObject(self, obj, prop):
        try:
            if obj.Name != conf.STORE and prop not in _ONLY_NAMES:  # (the table: compared row by row)
                self._count(obj.Document)
        except Exception:
            pass

    def slotCreatedObject(self, obj):
        self.slotChangedObject(obj, None)

    def slotDeletedObject(self, obj):
        self.slotChangedObject(obj, None)


_WATCH = [None]


def _watch(doc):
    if _WATCH[0] is None:
        _WATCH[0] = _Watch()
        App.addDocumentObserver(_WATCH[0])
    _CHANGES.setdefault(doc.Name, 0)
    return _CHANGES[doc.Name]


def _cells(table, row_id):
    return json.dumps(core.resolve(table, row_id), sort_keys=True)


# -- the check ---------------------------------------------------------------------------------
class Check:
    def __init__(self, doc, row_ids=None):
        from . import kernel_outside

        table = conf.need(doc)
        self.doc_name = doc.Name
        self.rows = list(row_ids) if row_ids is not None else [r["id"] for r in table["rows"]]
        self.names = {r["id"]: r["name"] for r in table["rows"]}
        self.results, self.now, self.error, self.running = {}, None, "", True
        self._cells = {row_id: _cells(table, row_id) for row_id in self.rows}
        self._process = self._out = None
        self._read_to = 0
        self._folder = tempfile.mkdtemp(prefix="fission180_rows_")
        self._copy = None
        self.outside = False
        try:
            command = None if HERE[0] else kernel_outside._command()
            self._write_copy(doc)
            if command is not None:
                self.outside = self._start(command, self.rows)
            self._changes = _watch(doc)
        except BaseException:
            self.stop()
            raise

    # -- in another program ---------------------------------------------------------------------
    def _write_copy(self, doc):
        """The design as it is in memory, beside its own file: the designs it links are found from
        there."""
        from . import derive_core

        where = os.path.dirname(os.path.abspath(doc.FileName)) if doc.FileName else self._folder
        for folder in (where, self._folder):
            self._copy = derive_core.copy_name(folder, os.path.basename(self._folder)[-8:])
            try:
                design_save.save_copy(doc, self._copy)
            except Exception:  # (a folder that cannot be written)
                pass
            if os.path.isfile(self._copy):
                return
        raise conf.Error(tr("A copy of the design could not be written to check it."))

    def _start(self, command, rows):
        self._command = command
        with open(os.path.join(self._folder, "job.json"), "w", encoding="utf-8") as handle:
            json.dump({"design": self._copy, "rows": rows}, handle)
        results = os.path.join(self._folder, "results.jsonl")
        open(results, "w").close()
        self._read_to = 0
        self._close_log()
        self._out = open(os.path.join(self._folder, "worker.log"), "a")
        worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "configurations_worker.py")
        try:
            self._process = subprocess.Popen(
                [command, worker],
                env=dict(os.environ, **{ENV: self._folder}),
                stdin=subprocess.DEVNULL,
                stdout=self._out,
                stderr=subprocess.STDOUT,
                cwd=self._folder,
                **os_files.no_window(),
            )
        except OSError as exc:
            log("configurations: no second program to check with (%s): checked here" % exc)
            self._process = None
            return False
        return True

    def _new_lines(self):
        with open(os.path.join(self._folder, "results.jsonl"), "rb") as handle:
            handle.seek(self._read_to)
            data = handle.read()
        whole = data.rfind(b"\n") + 1  # (a line being written waits for the next time)
        self._read_to += whole
        return [json.loads(line) for line in data[:whole].decode("utf-8").splitlines()]

    def _take(self, line):
        if "begin" in line:
            self.now = line["begin"]
        elif "id" in line:
            # (the other program tells the reason in English)
            self.results[line["id"]] = dict(line, why=known_text(line.get("why", "")))
            self.now = None
        elif "error" in line:
            self.error = known_text(line["error"])
            self.stop()
        elif line.get("end"):
            self.stop()

    def _poll_outside(self):
        over = self._process.poll() is not None  # (asked first: its last lines are read after it)
        for line in self._new_lines():
            self._take(line)
        if not over or not self.running:
            return
        if self.now is None and not self.results:
            self.error = tr("The check could not start ({error}).", error=self._last_words())
            self.stop()
            return
        if self.now is not None:  # the program itself broke in this one
            warn("configurations: the check broke off at %s" % self.names.get(self.now))
            self.results[self.now] = {"id": self.now, "ok": False, "why": BROKE_OFF}
            self.now = None
        left = [r for r in self.rows if r not in self.results]
        if not left or not self._start(self._command, left):
            self.stop()

    def _last_words(self):
        try:
            with open(os.path.join(self._folder, "worker.log"), "r", errors="replace") as handle:
                lines = [line.strip() for line in handle.read().splitlines() if line.strip()]
            return lines[-1][:200] if lines else tr("it said nothing")
        except OSError:
            return tr("it said nothing")

    # -- here ----------------------------------------------------------------------------------
    def _poll_here(self):
        """One row, in a hidden copy that is open only for that long: between two rows the person goes on
        working, and what they did went into the copy, which was the active design (2026-12-23)."""
        left = [r for r in self.rows if r not in self.results]
        if left:
            self.now = left[0]
            with conf.Variants(self._copy) as variants:
                self._take(measured(variants.doc, left[0]))
        if len(left) <= 1:
            self.stop()

    # -- for everybody -------------------------------------------------------------------------
    def poll(self):
        """Takes in what is done; False when nothing more will come."""
        if self.running:
            try:
                self._poll_outside() if self.outside else self._poll_here()
            except Exception as exc:
                self.error = str(exc) or exc.__class__.__name__
                self.stop()
        return self.running

    def stop(self):
        """Ends it, now; what is done stays. Nothing is left on the disk."""
        self.running, self.now = False, None
        process, self._process = self._process, None
        if process is not None and process.poll() is None:
            try:
                process.kill()
                process.wait(5)
            except Exception as exc:
                warn("configurations: the check's program did not end: %s" % exc)
        self._close_log()
        if self._copy is not None:
            os_files.remove_file(self._copy) if os.path.isfile(self._copy) else None
            self._copy = None
        if self._folder is not None:
            shutil.rmtree(self._folder, ignore_errors=True)
            self._folder = None

    def _close_log(self):
        out, self._out = self._out, None
        if out is not None:
            out.close()

    def outdated(self):
        """{row ids} whose result may not be right any more: the design or that row was changed (a
        switch to another row changes nothing)."""
        doc = App.listDocuments().get(self.doc_name)
        table = conf.load(doc) if doc is not None else None
        if table is None or _CHANGES.get(self.doc_name) != self._changes:
            return set(self.rows)
        have = {r["id"] for r in table["rows"]}
        return {r for r in self.rows if r not in have or _cells(table, r) != self._cells[r]}

    def words(self):
        done, bad = len(self.results), len([r for r in self.results.values() if not r["ok"]])
        if self.error:
            return tr("The check did not finish: {error}", error=self.error)
        if self.running:
            if self.now in self.names:
                name = self.names[self.now]
                return tr("{done} of {count} checked ({configuration})", done=done, count=len(self.rows), configuration=name)
            return tr("{done} of {count} checked", done=done, count=len(self.rows))
        said = tr("{good} of {count} configurations can be built.", good=done - bad, count=len(self.rows))
        if done < len(self.rows):
            left = len(self.rows) - done
            said += " " + trn("Stopped: {n} not checked.", "Stopped: {n} not checked.", left)
        return said
