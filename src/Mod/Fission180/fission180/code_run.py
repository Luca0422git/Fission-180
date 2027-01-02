# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs the program of a Code step: in a command-line FreeCAD of its own (code_worker.py), so that a
program that hangs, crashes OpenCASCADE or eats memory never takes the window along; here, where there is no
such program (the Quest, Android).

The other program is started at the first need and kept for the next runs (starting it takes half a second to
two seconds, a run of a small program a few hundredths). It goes away by itself after IDLE_S without work.
They talk through files in a folder: job-N.json (the text, the values, the limits), line-N (the line it is
at), stop-N (stop, please), result-N.bin and answer-N.json, which comes last, so an answer that is there is whole.

  run(text, values)     waits for the answer: the step's own computing, the AI tools. A progress window with
                        Cancel comes up in the window when it takes long.
  Job(text, values)     does not wait: the dialog's preview asks poll() now and then, and cancel()s it when
                        the text has changed meanwhile.

Both give a Result. What the program looks at in the design (body("Lid")) it asks for while it runs: ask-N-K.json with
a name, and `design` (code_design.View) answers with give-N-K.json, the shape itself in give-N-K.bin. It gets nothing it
did not ask for by name.
No Qt but the progress window.
"""

import atexit
import hashlib
import json
import os
import subprocess
import tempfile
import time

from . import log
from .i18n import language, pair, shown, tr

SECONDS = [60.0]  # a program's time (a list: the tests set it)
INSIDE_S = 20.0  # where the program runs in the window's own process, which stands still meanwhile: after this long it
# ends at its next step (one long calculation of the kernel is not broken off)
GRACE_S = 4.0  # longer than that past its time it hangs in one calculation: the program is ended
STOP_S = 0.6  # asked to stop, it may take this long before it is ended
FULL = 28  # what the other program ends with when it cannot write its answer
IDLE_S = 180.0
HERE = [False]  # (tests: True runs everything in this process)
STATE = {"started": 0, "outside": 0, "here": 0, "ended": 0, "last_s": 0.0}  # for the tests


class Result:
    """How a run went. `shape`: the solid (a compound: several pieces), made by `line`; or None and `error` =
    {"text", "line", "calls", "stopped"}."""

    def __init__(self, shape=None, error=None, params=(), printed=(), unit="mm", seconds=0.0, line=0, design=None):
        self.shape, self.error, self.line = shape, error, line
        self.params, self.printed = list(params), [tuple(one) for one in printed]
        self.unit, self.seconds = unit, seconds
        self.seen = design.records() if design is not None else []  # what it looked at (code_design.keep)
        self.where = design.where if design is not None else None

    @property
    def message(self):
        """The error as one line: "line 7: ...", or ""."""
        if not self.error:
            return ""
        from .code_lang import CodeError

        return str(CodeError(self.error["text"], self.error["line"], self.error["calls"]))


def asked_here(design):
    """How a program that runs in this process asks for what it looks at."""
    def ask(kind, name):
        from .code_design import NotThere

        try:
            made, shape, frame = design.give(kind, name)
            return made, shape.copy(), frame
        except NotThere as exc:
            return str(exc)

    return ask if design is not None else None


def run_here(text, values=None, seconds=None, stop=None, told=None, design=None, learn=()):
    """The run itself, in this process. design(kind, name): what it may look at; learn: see run (code_lang.Walker)."""
    from . import code_lang, code_shapes

    inside = not os.environ.get("FISSION180_CODE_JOBS")  # (set in the other program)
    started = time.monotonic()
    walker, shape, error = None, None, None
    try:
        seconds = SECONDS[0] if seconds is None else seconds
        limits = code_lang.Limits(seconds=min(seconds, INSIDE_S) if inside else seconds)
        shapes = code_shapes.Shapes(inside)
        walker = code_lang.Walker(code_lang.parse(text, limits), shapes, values, limits, stop, told, design,
                                  learn)
        shape = walker.run()
    except code_lang.CodeError as exc:
        error = {"text": exc.text, "line": exc.line, "calls": list(exc.calls),
                 "stopped": isinstance(exc, code_lang.Stopped)}
    except Exception as exc:  # (a hole in our own code: never past here)
        error = {"text": tr("The program could not be run ({error}).", error=" ".join(str(exc).split())[:200]),
                 "line": walker.line if walker is not None else 0, "calls": [], "stopped": False}
    return Result(shape, error, [one.record() for one in walker.params] if walker else [],
                  walker.printed if walker else [], walker.unit_name if walker else "mm",
                  time.monotonic() - started, walker.line if walker else 0)


class _Outside:
    """The other program, and the folder they talk through."""

    def __init__(self):
        self.process = self.folder = self.out = None
        self.number = 0
        self.busy = None  # the job it works on

    def ready(self):
        """Starts it when it is not there. False: there is none on this computer."""
        if self.process is not None and self.process.poll() is None and os.path.isdir(self.folder):
            return True
        self.end()
        from . import kernel_outside, os_files

        command = kernel_outside._command()
        if command is None:
            return False
        self.folder = tempfile.mkdtemp(prefix="fission180_code_")
        env = dict(os.environ)
        env["FISSION180_CODE_JOBS"] = self.folder
        env["FISSION180_CODE_IDLE"] = str(IDLE_S)
        env["FISSION180_LANGUAGE"] = language()  # (what goes wrong comes back in the window's language too)
        self.out = open(os.path.join(self.folder, "worker.log"), "w")
        try:
            self.process = subprocess.Popen(
                [command, os.path.join(os.path.dirname(os.path.abspath(__file__)), "code_worker.py")],
                env=env, stdin=subprocess.DEVNULL, stdout=self.out, stderr=subprocess.STDOUT, cwd=self.folder,
                **os_files.no_window())
        except Exception as exc:
            log("code: could not start the command-line program (%s)" % exc)
            self.end()
            return False
        STATE["started"] += 1
        return True

    def end(self):
        """Ends the other program and takes the folder away."""
        from . import os_files

        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            try:
                process.kill()
                process.wait(5)
            except Exception:
                pass
        if self.out is not None:
            try:
                self.out.close()
            except Exception:
                pass
        if self.folder is not None:
            os_files.drop_folder(self.folder)
        self.folder = self.out = self.busy = None

    def path(self, name):
        return os.path.join(self.folder, name)


OUTSIDE = _Outside()


@atexit.register
def close():
    """Ends the other program (Fission 180 is closing)."""
    try:
        OUTSIDE.end()
    except Exception:
        pass


def busy():
    """A run that is not over has the other program."""
    return OUTSIDE.busy is not None and not OUTSIDE.busy.over()


def write(path, text):
    """A small file that is whole when it is there."""
    with open(path + ".part", "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(path + ".part", path)


def mark_of(path):
    """A mark of a file's whole content."""
    found = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            found.update(block)
    return found.hexdigest()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e300


def param_fits(p):
    """True when the record of a param (code_lang.Param.record) is whole: from the other program or a design's file."""
    from .code_lang import PARAM_NAME

    def one(value):
        kind = {"truth": bool, "text": str}.get(p["kind"])
        return number(value) if kind is None else isinstance(value, kind)

    try:
        return bool(
            isinstance(p["name"], str) and PARAM_NAME.match(p["name"]) and isinstance(p["note"], str)
            and p["kind"] in ("length", "angle", "number", "truth", "text") and isinstance(p["unit"], str)
            and one(p["start"]) and all(p[end] is None or number(p[end]) for end in ("low", "high"))
            and (p["choices"] is None or isinstance(p["choices"], list) and all(one(c) for c in p["choices"])))
    except (KeyError, TypeError, AttributeError):
        return False


def with_shown(said, key):
    """`said` with what `said[key]` reads like in the window's language beside it: a file holds English only."""
    return dict(said, shown=shown(said[key]))


def translated(said, key):
    """The text `said[key]` of an answer, with its translation (with_shown) again."""
    text, read = said[key], said.get("shown")
    return pair(text, read) if isinstance(read, str) and read != text else text


def checked(said):
    """The other program's answer when every part of it is what it must be; ValueError else."""
    try:
        error = said["error"]
        good = (
            (error is None and isinstance(said["mark"], str) or isinstance(error["text"], str) and number(
                error["line"]) and all(number(n) for n in error["calls"]) and isinstance(error["stopped"], bool))
            and all(param_fits(dict(p, start=p[which])) and number(p["line"]) for p in said["params"]
                    for which in ("start", "value")) and all(
                number(line) and isinstance(text, str) for line, text in said["printed"])
            and isinstance(said["unit"], str) and number(said["seconds"]) and number(said["line"]))
    except (KeyError, TypeError, ValueError, AttributeError):
        good = False
    if not good:
        raise ValueError(tr("the answer is damaged"))
    return said


MOST_ASKED, LONGEST_ASK = 100, 4000  # so often a program may ask for something of the design; letters of one request


def asked_for(asked, count):
    """(kind, name) of a request of the other program for a body or a sketch; ValueError when it is not one."""
    from .code_design import KINDS

    if not isinstance(asked, dict) or set(asked) != {"kind", "name"} or asked["kind"] not in KINDS \
            or not isinstance(asked["name"], str) or not asked["name"].strip() or count > MOST_ASKED:
        raise ValueError(tr("the request is damaged"))
    return asked["kind"], asked["name"]


def sizes_of(shape):
    return [len(shape.Solids), len(shape.Faces), len(shape.Edges)]


def given(said, path):
    """What the window handed over, (kind, shape, frame) or a text: why it did not. Every part of the answer and the shape's
    file must be what they must be; ValueError else."""
    import FreeCAD as App
    import Part

    if not isinstance(said, dict):
        raise ValueError(tr("the answer is damaged"))
    if "error" in said:
        if not isinstance(said["error"], str) or not said["error"].strip():
            raise ValueError(tr("the answer is damaged"))
        return translated(said, "error")
    kind, frame, size = said.get("kind"), said.get("frame"), said.get("size")
    good = kind in ("solid", "flat", "path") and isinstance(said.get("mark"), str) and isinstance(size, list) and (
        frame is None or isinstance(frame, list) and len(frame) == 16 and all(number(v) and abs(v) < 1e9 for v in frame))
    if good and frame is not None:
        rows = [frame[i:i + 3] for i in (0, 4, 8)]
        good = frame[12:] == [0, 0, 0, 1] and all(
            abs(sum(a * b for a, b in zip(rows[i], rows[j])) - (i == j)) < 1e-6 for i in range(3) for j in range(3))
    if not good or not os.path.isfile(path) or said["mark"] != mark_of(path):
        raise ValueError(tr("the answer is damaged"))
    shape = Part.Shape()
    shape.importBinary(path)
    if sizes_of(shape) != size or not size[{"solid": 0, "flat": 1, "path": 2}[kind]]:
        raise ValueError(tr("its shape is not whole"))
    return kind, shape, App.Placement(App.Matrix(*frame)) if frame is not None else None


class Job:
    """One run that is not waited for. poll() gives its Result once it is there."""

    def __init__(self, text, values=None, seconds=None, design=None, learn=()):
        self.text, self.values, self.learn = text, dict(values or {}), sorted(learn)
        self.design, self.given = design, 0
        self.seconds = SECONDS[0] if seconds is None else seconds
        self.result = None
        self.started = time.monotonic()
        self.asked = None  # when it was asked to stop
        self.displaced = False  # another run needed the program it ran in: nobody stopped it, it can begin again
        self.number = None
        if HERE[0]:
            self._here()
            return
        if OUTSIDE.busy is not None and not OUTSIDE.busy.over():
            OUTSIDE.busy.displaced = True
            OUTSIDE.busy.cancel(wait=True)
        if not OUTSIDE.ready():
            self._here()
            return
        try:
            OUTSIDE.number += 1
            self.number = OUTSIDE.number
            write(OUTSIDE.path("job-%d.json" % self.number), json.dumps(
                {"text": self.text, "values": self.values, "seconds": self.seconds,
                 "design": self.design is not None, "learn": self.learn}))
            OUTSIDE.busy = self
            STATE["outside"] += 1
        except Exception as exc:
            log("code: could not hand the program over (%s)" % exc)
            OUTSIDE.end()
            self._here()

    def _here(self):
        STATE["here"] += 1
        self.number = None
        with _Lives() as lives:
            self.result = run_here(self.text, self.values, self.seconds, stop=lives.stop, told=lives.at,
                                   design=asked_here(self.design), learn=self.learn)
        self._saw()
        STATE["last_s"] = self.result.seconds

    def _saw(self):
        if self.design is not None:
            self.result.seen, self.result.where = self.design.records(), self.design.where

    def _give(self):
        """Answers what the program asks for of the design, when it asked."""
        ask = OUTSIDE.path("ask-%d-%d.json" % (self.number, self.given + 1))
        if self.design is None or not os.path.isfile(ask):
            return
        from .code_design import NotThere

        self.given += 1
        name = "give-%d-%d." % (self.number, self.given)
        said = {}
        try:
            with open(ask, "r", encoding="utf-8") as handle:
                asked = asked_for(json.loads(handle.read(LONGEST_ASK)), self.given)
            os.remove(ask)
            kind, shape, frame = self.design.give(*asked)
            path = OUTSIDE.path(name + "bin")
            shape.exportBinary(path)
            said = {"kind": kind, "frame": list(frame.toMatrix().A) if frame is not None else None,
                    "mark": mark_of(path), "size": sizes_of(shape)}
        except NotThere as exc:
            said = with_shown({"error": str(exc)}, "error")
        except Exception as exc:
            log("code: could not hand over a part of the design (%s)" % exc)
            said = with_shown(
                {"error": tr("This part of the design could not be read ({error}).", error=str(exc)[:120])}, "error")
        try:
            write(OUTSIDE.path(name + "json"), json.dumps(said))
        except OSError as exc:  # (a full disk: the other program ends its run by its time, and this one is said)
            log("code: could not answer the program (%s)" % exc)

    def over(self):
        return self.result is not None

    def age(self):
        """Seconds since it began."""
        return time.monotonic() - self.started

    def line(self):
        """The line it was last seen at, or 0."""
        try:
            with open(OUTSIDE.path("line-%d" % self.number), "r") as handle:
                return int(handle.read().split()[0])
        except Exception:
            return 0

    def poll(self):
        if self.result is not None:
            return self.result
        if OUTSIDE.busy is not self:  # (ended with the program it ran in)
            self.displaced = True
            return self._failed(tr("Stopped."), stopped=True)
        now = time.monotonic()
        answer = OUTSIDE.path("answer-%d.json" % self.number)
        if os.path.isfile(answer):
            return self._read(answer)
        self._give()
        if OUTSIDE.process.poll() is not None:
            line = self.line()
            if OUTSIDE.process.poll() == FULL:
                return self._gone(tr("The part could not be written to the temporary folder ({folder}): the disk is "
                                     "full.", folder=tempfile.gettempdir()), 0)
            log("code: the command-line program ended in the middle of a run (line %d)" % line)
            return self._gone(tr("The geometry kernel crashed on this line. Change its values a little, or build the shape "
                              "another way."), line)
        if self.asked is not None and now - self.asked > STOP_S:
            return self._gone(tr("Stopped."), self.line(), stopped=True)
        if now - self.started > self.seconds + GRACE_S:
            return self._gone(tr("This line takes longer than {seconds} seconds. Use fewer or simpler shapes.",
                                 seconds="%d" % self.seconds), self.line())
        return None

    def _read(self, answer):
        import Part

        try:
            with open(answer, "r", encoding="utf-8") as handle:
                said = checked(json.load(handle))
            shape = None
            if said["error"] is None:
                path = OUTSIDE.path("result-%d.bin" % self.number)
                if said["mark"] != mark_of(path):  # (a full disk: half a file can be read as another shape, or crash)
                    raise ValueError(tr("its file is not whole; is the disk full?"))
                shape = Part.Shape()
                shape.importBinary(path)
                if not shape.Solids:
                    raise ValueError(tr("no solid came back"))
                if len(shape.Solids) == 1:
                    shape = shape.Solids[0]
            error = said["error"]
            if error is not None:
                error = dict(error, text=translated(error, "text"))
                error.pop("shown", None)
            self.result = Result(shape, error, said["params"], said["printed"], said["unit"],
                                 said["seconds"], said["line"], self.design)
        except Exception as exc:
            log("code: the answer could not be read (%s)" % exc)
            return self._gone(tr("The result could not be read ({error}).", error=str(exc)), 0)
        for name in ("job-%d.json", "result-%d.bin", "answer-%d.json", "line-%d", "stop-%d"):
            try:
                os.remove(OUTSIDE.path(name % self.number))
            except OSError:
                pass
        OUTSIDE.busy = None
        STATE["last_s"] = time.monotonic() - self.started
        return self.result

    def _gone(self, text, line, stopped=False):
        """Ends the other program: it hangs, or is gone already. The next run starts a new one."""
        STATE["ended"] += 1
        OUTSIDE.end()
        return self._failed(text, line, stopped)

    def _failed(self, text, line=0, stopped=False):
        self.result = Result(None, {"text": text, "line": line, "calls": [], "stopped": stopped})
        return self.result

    def cancel(self, wait=False):
        """Stops it: asked first (between two shapes it answers at once), ended when it does not answer."""
        if self.result is not None or self.number is None:
            return
        if self.asked is None:
            self.asked = time.monotonic()
            try:
                write(OUTSIDE.path("stop-%d" % self.number), "")
            except Exception:
                pass
        while wait and self.poll() is None:
            time.sleep(0.005)  # on purpose: at most STOP_S, then the other program is ended


class _Lives:
    """The window (in a headset: the picture) goes on while a program runs in its own process, between
    two shapes: 300 small blocks with round edges, each far under the limit of one calculation, held
    the headset's picture for 7 seconds (2026-12-23). From AFTER_S on there is the progress window
    with Cancel, which keeps clicks and keys from everything else; before that nothing is let in."""

    AFTER_S = 0.7
    EVERY_S = 0.05

    def __init__(self):
        self.began = self.looked = time.monotonic()
        self.window, self.line, self.inside_ai = None, 0, False

    def __enter__(self):
        try:
            from .ai import progress

            self.inside_ai = progress.can_pump()
        except Exception:
            pass
        return self

    def __exit__(self, *_exc):
        if self.window is not None:
            self.window.close()
        return False

    def at(self, line):
        self.line = line
        self._show()

    def stop(self):
        """True to end the program."""
        self._show()
        return self.window is not None and self.window.cancelled()

    def _show(self):
        now = time.monotonic()
        if now - self.looked < self.EVERY_S:
            return
        if self.inside_ai:
            from .ai import progress

            progress.step(tr("running the program (line {line})", line="%d" % self.line))
        elif now - self.began >= self.AFTER_S:
            if self.window is None:
                self.window = _window(0)
                if self.window is None:
                    self.looked = now + 3600.0  # (no window at all: the command line)
                    return
            self.window.tell(tr("Working out the program: line {line}\n{seconds} s (after {most} s it stops at the next "
                                "step)", line="%d" % self.line, seconds=int(now - self.began), most="%d" % INSIDE_S))
            self.window.pump()
        self.looked = time.monotonic()


def _window(after_ms=700):
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return None
        from .compat import QtWidgets
        from .progress_window import ProgressWindow

        if QtWidgets.QApplication.instance() is None:
            return None
        return ProgressWindow(tr("Code"), name="Fission180CodeProgress", after_ms=after_ms)
    except Exception as exc:
        log("code: no progress window (%s)" % exc)
        return None


def run(text, values=None, seconds=None, design=None, learn=()):
    """Runs the program and waits for it. In the window a progress window with Cancel shows when it takes long;
    in an AI call its own Stop works. `learn`: names of values: the run is only to tell what these are (Result.params)
    and ends, without a shape, as soon as the program has asked for all of them; one that it does not know has it run
    to its end."""
    from .ai import progress

    job = Job(text, values, seconds, design, learn)
    result = job.poll()
    if result is not None:
        return result
    inside_ai = progress.can_pump()
    window = None if inside_ai else _window()
    try:
        while True:
            result = job.poll()
            if result is not None:
                return result
            if inside_ai:
                progress.step(tr("running the program (line {line})", line=job.line()))
            elif window is not None:
                window.tell(tr("Working out the program: line {line}\n{seconds} s (it stops by itself after {most} s)",
                               line=job.line(), seconds=int(time.monotonic() - job.started), most="%d" % job.seconds))
                window.pump()
                if window.cancelled():
                    job.cancel()
            time.sleep(0.004 if time.monotonic() - job.started < 0.3 else 0.02)  # on purpose: the pace of looking
    except BaseException:
        job.cancel(wait=True)
        raise
    finally:
        if window is not None:
            window.close()
