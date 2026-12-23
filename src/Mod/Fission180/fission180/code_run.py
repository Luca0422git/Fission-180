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
import json
import os
import subprocess
import tempfile
import time

from . import log

SECONDS = [60.0]  # a program's time (a list: the tests set it)
GRACE_S = 4.0  # longer than that past its time it hangs in one calculation: the program is ended
STOP_S = 0.6  # asked to stop, it may take this long before it is ended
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


def run_here(text, values=None, seconds=None, stop=None, told=None, design=None):
    """The run itself, in this process. design(kind, name): what it may look at (code_lang.Walker)."""
    from . import code_lang, code_shapes

    started = time.monotonic()
    walker, shape, error = None, None, None
    try:
        limits = code_lang.Limits(seconds=SECONDS[0] if seconds is None else seconds)
        walker = code_lang.Walker(code_lang.parse(text, limits), code_shapes.Shapes(), values, limits, stop, told,
                                  design)
        shape = walker.run()
    except code_lang.CodeError as exc:
        error = {"text": exc.text, "line": exc.line, "calls": list(exc.calls),
                 "stopped": isinstance(exc, code_lang.Stopped)}
    except Exception as exc:  # (a hole in our own code: never past here)
        error = {"text": "The program could not be run (%s)." % " ".join(str(exc).split())[:200],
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


def write(path, text):
    """A small file that is whole when it is there."""
    with open(path + ".part", "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(path + ".part", path)


class Job:
    """One run that is not waited for. poll() gives its Result once it is there."""

    def __init__(self, text, values=None, seconds=None, design=None):
        self.text, self.values = text, dict(values or {})
        self.design, self.given = design, 0
        self.seconds = SECONDS[0] if seconds is None else seconds
        self.result = None
        self.started = time.monotonic()
        self.asked = None  # when it was asked to stop
        self.number = None
        if HERE[0]:
            self._here()
            return
        if OUTSIDE.busy is not None and not OUTSIDE.busy.over():
            OUTSIDE.busy.cancel(wait=True)
        if not OUTSIDE.ready():
            self._here()
            return
        try:
            OUTSIDE.number += 1
            self.number = OUTSIDE.number
            write(OUTSIDE.path("job-%d.json" % self.number), json.dumps(
                {"text": self.text, "values": self.values, "seconds": self.seconds,
                 "design": self.design is not None}))
            OUTSIDE.busy = self
            STATE["outside"] += 1
        except Exception as exc:
            log("code: could not hand the program over (%s)" % exc)
            OUTSIDE.end()
            self._here()

    def _here(self):
        STATE["here"] += 1
        self.number = None
        self.result = run_here(self.text, self.values, self.seconds, design=asked_here(self.design))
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
                asked = json.load(handle)
            os.remove(ask)
            kind, shape, frame = self.design.give(str(asked["kind"]), str(asked["name"]))
            shape.exportBinary(OUTSIDE.path(name + "bin"))
            said = {"kind": kind, "frame": list(frame.toMatrix().A) if frame is not None else None}
        except NotThere as exc:
            said = {"error": str(exc)}
        except Exception as exc:
            log("code: could not hand over a part of the design (%s)" % exc)
            said = {"error": "This part of the design could not be read (%s)." % str(exc)[:120]}
        write(OUTSIDE.path(name + "json"), json.dumps(said))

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
            return self._failed("Stopped.", stopped=True)
        now = time.monotonic()
        answer = OUTSIDE.path("answer-%d.json" % self.number)
        if os.path.isfile(answer):
            return self._read(answer)
        self._give()
        if OUTSIDE.process.poll() is not None:
            line = self.line()
            log("code: the command-line program ended in the middle of a run (line %d)" % line)
            return self._gone("The geometry kernel crashed on this line. Change its values a little, or build the shape "
                              "another way.", line)
        if self.asked is not None and now - self.asked > STOP_S:
            return self._gone("Stopped.", self.line(), stopped=True)
        if now - self.started > self.seconds + GRACE_S:
            return self._gone("This line takes longer than %d seconds. Use fewer or simpler shapes."
                              % self.seconds, self.line())
        return None

    def _read(self, answer):
        import Part

        try:
            with open(answer, "r", encoding="utf-8") as handle:
                said = json.load(handle)
            shape = None
            if said.get("error") is None:
                shape = Part.Shape()
                shape.importBinary(OUTSIDE.path("result-%d.bin" % self.number))
                if not shape.Solids:
                    raise ValueError("no solid came back")
                if len(shape.Solids) == 1:
                    shape = shape.Solids[0]
            self.result = Result(shape, said.get("error"), said["params"], said["printed"], said["unit"],
                                 said["seconds"], said["line"], self.design)
        except Exception as exc:
            log("code: the answer could not be read (%s)" % exc)
            return self._gone("The result could not be read (%s)." % exc, 0)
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


def _window():
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return None
        from .compat import QtWidgets
        from .progress_window import ProgressWindow

        if QtWidgets.QApplication.instance() is None:
            return None
        return ProgressWindow("Code", name="Fission180CodeProgress", after_ms=700)
    except Exception as exc:
        log("code: no progress window (%s)" % exc)
        return None


def run(text, values=None, seconds=None, design=None):
    """Runs the program and waits for it. In the window a progress window with Cancel shows when it takes long;
    in an AI call its own Stop works."""
    from .ai import progress

    job = Job(text, values, seconds, design)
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
                progress.step("running the program (line %d)" % job.line())
            elif window is not None:
                window.tell("Working out the program: line %d\n%d s (it stops by itself after %d s)" % (
                    job.line(), int(time.monotonic() - job.started), job.seconds))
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
