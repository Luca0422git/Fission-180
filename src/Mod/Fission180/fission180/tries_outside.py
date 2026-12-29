# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a value fit? Asked in a command-line FreeCAD beside this one, for a dialog's search (value_limits.Background).

A wall too thick for a part of a big design is looked for in some ten tries, and a try is one long piece of work in
OpenCASCADE that can be neither split nor stopped: the window stood still ten times. Out there a try is ended when the
dialog closes or its values change, and the window lives meanwhile. A size on which OpenCASCADE crashes or never comes
back takes the other program with it, not this one: it does not fit.

    question = tries_outside.ask("fission180.shelling", "fits", shapes, [names, options])   None: no such program here
    question.answer()     None while it is worked out, then an Answer: fits, why, seconds
    question.drop()

The function gets (shapes, *arguments) and raises when it does not fit. The program stays IDLE_S for the next question:
its start takes longer than most tries (warm() begins it before there is one).

This file is also what that program runs (main(), at the end): a JSON object per line on its input and output, the shapes
as files in one folder."""

import collections
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time

if __package__:
    from . import log, os_files, overlap_pool

LIMIT_S = [60.0]  # of the program's own work for one try: longer, and it does not fit
START_S = 60.0
IDLE_S = 90.0
SHAPES = 6  # the parts it keeps
ENVIRONMENT = "FISSION180_TRIES_WORKER"
STATE = {"programs": 0, "asked": 0, "dropped": 0, "crashed": 0, "too_long": 0}  # for the tests
FORCE = [None]  # (tests: True asks there however quick the part is, False never)
_NOW = {"program": None, "timer": None, "none": False}
_LOCK = threading.RLock()

Answer = collections.namedtuple("Answer", "fits why seconds")
NOT_THERE = Answer(None, "", 0.0)  # it has to be tried here


class _Program:
    def __init__(self, command):
        from .ai import leash

        self.folder = tempfile.mkdtemp(prefix="fission180_tries_")
        self.log = open(os.path.join(self.folder, "log.txt"), "w")
        self.process = leash.start(
            [command, os.path.abspath(__file__)],
            dict(os.environ, **{ENVIRONMENT: self.folder}),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            cwd=self.folder,
        )
        STATE["programs"] += 1
        self.said, self.shapes, self.count = queue.Queue(), [], 0
        self.ready = self.gone = False
        self.question = None
        self.begin()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in iter(self.process.stdout.readline, b""):
            try:
                self.said.put(json.loads(line.decode("utf-8")))
            except ValueError:
                continue
        self.said.put(None)  # (it is gone)

    def begin(self):
        self.began, self.worked = time.monotonic(), overlap_pool._worked(self.process)

    def spent(self):
        """The seconds it worked, not the clock's: this computer may have much else to do."""
        passed, now = time.monotonic() - self.began, overlap_pool._worked(self.process)
        if now is None or self.worked is None:
            return passed
        return max(now - self.worked, passed / overlap_pool.PATIENT)

    def number(self, shape):
        for n, known in self.shapes:
            if known.isEqual(shape):
                return n
        self.count += 1
        shape.exportBinary(os.path.join(self.folder, "part%d.bin" % self.count))
        self.shapes.insert(0, (self.count, shape))
        del self.shapes[SHAPES:]
        return self.count

    def send(self, message):
        self.process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def end(self):
        self.gone = True
        try:
            self.process.kill()
            self.process.wait(5)
        except Exception:
            pass
        for held in (self.process.stdin, self.process.stdout, self.process.leash, self.log):
            try:
                held.close()
            except Exception:
                pass
        os_files.drop_folder(self.folder)


class Question:
    def __init__(self, program, job):
        self.program, self.n, self.found = program, job["n"], None
        self.job = job  # not sent yet: only once it is there, it cannot be told to leave one out
        if program.ready:
            self._send()

    def _send(self):
        job, self.job = self.job, None
        self.program.begin()
        self.program.send(job)

    def answer(self):
        """None while it is worked out, then the Answer (its `fits` None: nobody can say there, try it here)."""
        if self.found is None:
            self.found = self._look()
            if self.found is not None and self.program.question is self:
                self.program.question = None
                _rest()
        return self.found

    def _look(self):
        try:
            return self._heard()
        except Exception as exc:
            log("tries: %s; that size is tried here" % exc)
            _forget(self.program)
            return NOT_THERE

    def _heard(self):
        program = self.program
        while True:
            try:
                message = program.said.get_nowait()
            except queue.Empty:
                break
            if message is None:
                killed = program.process.poll() in (-9, -15)  # (this computer had no memory left for it)
                _forget(program)
                if killed:
                    return NOT_THERE
                if not program.ready:
                    log("tries: the program beside this one did not start; the sizes are tried here")
                    _NOW["none"] = True
                    return NOT_THERE
                STATE["crashed"] += 1
                log("tries: OpenCASCADE gave up on a size; it does not fit")
                return Answer(False, "", program.spent())
            if message.get("ready"):  # (its start does not count)
                program.ready = True
                if self.job is not None:
                    self._send()
            elif message.get("n") == self.n:
                return Answer(message["fits"], message.get("why", ""), message["seconds"])
        if program.gone:
            return NOT_THERE
        if program.spent() <= (LIMIT_S[0] if program.ready else START_S):
            return None
        _forget(program)
        if not program.ready:
            return NOT_THERE
        STATE["too_long"] += 1
        log("tries: OpenCASCADE did not come back within %d s; that size does not fit" % LIMIT_S[0])
        return Answer(False, "", LIMIT_S[0])

    def drop(self):
        """Nobody waits for it any more."""
        if self.found is None:
            self.found = NOT_THERE
            STATE["dropped"] += 1
            if self.program.question is self:
                self.program.question = None
                if self.job is None:
                    _forget(self.program)  # (it cannot be told to stop)
                else:
                    _rest()


def _forget(program):
    with _LOCK:
        if _NOW["program"] is program:
            _NOW["program"] = None
    program.end()


def warm():
    """The program, started when there is none; None when there cannot be one."""
    with _LOCK:
        if _NOW["timer"] is not None:
            _NOW["timer"].cancel()
            _NOW["timer"] = None
        if _NOW["program"] is None and not _NOW["none"] and FORCE[0] is not False:
            from . import kernel_outside

            command = kernel_outside._command()
            try:
                _NOW["program"] = _Program(command) if command else None
            except Exception as exc:
                log("tries: the program beside this one did not start (%s); the sizes are tried here" % exc)
            _NOW["none"] = _NOW["program"] is None
        program = _NOW["program"]
        if program is not None and program.question is None:
            _rest()
        return program


def ask(module, function, shapes, arguments):
    """The Question, or None when it has to be tried here."""
    with _LOCK:
        program = warm()
        if program is None:
            return None
        if program.question is not None:  # (one at a time: the one before is not needed any more)
            program.question.drop()
            program = warm()
            if program is None:
                return None
        try:
            STATE["asked"] += 1
            n = STATE["asked"]
            job = {"n": n, "module": module, "function": function, "arguments": arguments}
            job["shapes"] = [program.number(shape) for shape in shapes]
            program.question = Question(program, job)
        except Exception as exc:
            log("tries: a size could not be asked for (%s); it is tried here" % exc)
            _forget(program)
            return None
        if _NOW["timer"] is not None:
            _NOW["timer"].cancel()
            _NOW["timer"] = None
        return program.question


def _rest():
    """Nothing is asked now: it ends after a while."""
    with _LOCK:
        if _NOW["timer"] is not None:
            _NOW["timer"].cancel()
        _NOW["timer"] = threading.Timer(IDLE_S, close)
        _NOW["timer"].daemon = True
        _NOW["timer"].start()


def close():
    with _LOCK:
        if _NOW["timer"] is not None:
            _NOW["timer"].cancel()
            _NOW["timer"] = None
        program, _NOW["program"] = _NOW["program"], None
    if program is not None:
        program.end()


# -- the other program ----------------------------------------------------------------------------------
def main():
    folder = os.environ.pop(ENVIRONMENT, "")
    if not folder:
        return
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    import importlib

    from fission180.ai import headless, leash

    leash.take()
    stdin, stdout = sys.stdin.buffer, headless.take_stdout()
    import Part  # (not at a lower rank than the window, which only waits for this)

    parts = {}

    def part(number):
        if number not in parts:
            for old in sorted(parts)[: max(0, len(parts) - SHAPES + 1)]:
                del parts[old]
            shape = Part.Shape()
            shape.importBinary(os.path.join(folder, "part%d.bin" % number))
            parts[number] = shape
        return parts[number]

    def say(message):
        stdout.write((json.dumps(message) + "\n").encode("utf-8"))
        stdout.flush()

    say({"ready": True})
    for line in iter(stdin.readline, b""):
        job = json.loads(line.decode("utf-8"))
        said, began = {"n": job["n"], "fits": True}, time.process_time()
        try:
            function = getattr(importlib.import_module(job["module"]), job["function"])
            function([part(n) for n in job["shapes"]], *job["arguments"])
        except Exception as exc:
            said.update(fits=False, why=str(exc) or type(exc).__name__)
        said["seconds"] = time.process_time() - began
        say(said)
    os._exit(0)


if __package__:
    import atexit

    atexit.register(close)
elif os.environ.get(ENVIRONMENT):
    main()
