# SPDX-License-Identifier: LGPL-2.1-or-later
"""A few command-line FreeCADs that compare pairs of bodies (overlap_check.py), each a pair at a time.

One OpenCASCADE call can be neither split nor stopped, and a boolean of a coil with a freeform wall did
not come back in seven minutes (2026-12-28). Out there it is ended when Cancel, Stop or Undo says so, or
after LIMIT_S; the window lives meanwhile. The programs stay for IDLE_S after a check: the next position
of a joint asks again, and they hold the bodies' shapes already.

This file is also what those programs run (main(), at the end): one JSON object per line on their input
and output, shapes as files in one folder."""

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time

if __package__:
    from . import log, os_files

MOST = 6  # programs
LIMIT_S = [60.0]  # for one pair (a list: the tests set it) ...
SURE_S = 20.0  # ... less, but at least so long, where this computer is quick:
TIMES = 6.0  # so many times what the slowest pair took that was answered
RAYS_S = 120.0  # for one that is counted along rays, until its first answer
START_S = 120.0  # for a program to be there
NICER_S = 15.0  # ... and for a nicer shape of an overlap already known
IDLE_S = 90.0
PATIENT = 4.0  # (all of these are the program's own work: on a busy computer it gets so many times as long at most)
LOOK_AHEAD = 60  # jobs among which one is looked for whose bodies the program has already
ENVIRONMENT = "FISSION180_OVERLAP_WORKER"
STATE = {"programs": 0, "jobs": 0, "too_long": 0, "dropped": 0, "cpu_s": 0.0}  # for the tests
_POOL = {"pool": None, "timer": None, "none": False}
_LOCK = threading.RLock()


def take():
    """The pool, started when there is none; None when no command-line FreeCAD is there."""
    with _LOCK:
        if _POOL["timer"] is not None:
            _POOL["timer"].cancel()
            _POOL["timer"] = None
        if _POOL["pool"] is None and not _POOL["none"]:
            from . import kernel_outside

            command = kernel_outside._command()
            if command is None:
                _POOL["none"] = True
                log("interference: no command-line program found; the bodies are compared here")
                return None
            _POOL["pool"] = _Pool(command)
        return _POOL["pool"]


def close():
    with _LOCK:
        if _POOL["timer"] is not None:
            _POOL["timer"].cancel()
            _POOL["timer"] = None
        pool, _POOL["pool"] = _POOL["pool"], None
    if pool is not None:
        pool.end()


def _worked(process):
    """Seconds of processor time a program took so far; None when this computer does not say."""
    try:
        if os.name == "nt":
            import ctypes

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            times = [ctypes.c_uint64() for _ in range(4)]  # (made, ended, in Windows' own code, in its own: 100 ns)
            stamp = ctypes.POINTER(ctypes.c_uint64)
            kernel.GetProcessTimes.argtypes = [ctypes.c_void_p] + [stamp] * 4
            if not kernel.GetProcessTimes(int(process._handle), *(ctypes.byref(t) for t in times)):
                return None
            return (times[2].value + times[3].value) * 1e-7
        with open("/proc/%d/stat" % process.pid, "rb") as handle:
            words = handle.read().rsplit(b")", 1)[1].split()
        return (int(words[11]) + int(words[12])) / float(os.sysconf("SC_CLK_TCK"))
    except Exception:
        return None


class _Program:
    def __init__(self, command, folder, said):
        from .ai import leash

        self.log = open(os.path.join(folder, "log%d.txt" % STATE["programs"]), "w")
        self.process = leash.start(
            [command, os.path.abspath(__file__)],
            dict(os.environ, **{ENVIRONMENT: folder}),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            cwd=folder,
        )
        STATE["programs"] += 1
        self.has = set()  # numbers of the bodies it knows
        self.job = self.so_far = None
        self.ready = False
        self.begin()
        threading.Thread(target=self._read, args=(said,), daemon=True).start()

    def _read(self, said):
        for line in iter(self.process.stdout.readline, b""):
            try:
                said.put((self, json.loads(line.decode("utf-8"))))
            except ValueError:
                continue
        said.put((self, None))  # (it is gone)

    def begin(self):
        """What it does now begins here."""
        self.began, self.worked = time.monotonic(), _worked(self.process)

    def spent(self):
        """The seconds it worked on that. (Counted by the clock, a computer with much else to do gave up on pairs
        that need a few seconds, and said what rays make of them.)"""
        passed = time.monotonic() - self.began
        now = _worked(self.process) if self.worked is not None else None
        return passed if now is None else max(now - self.worked, passed / PATIENT)

    def send(self, message):
        self.process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def end(self):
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


class _Pool:
    def __init__(self, command):
        self.command = command
        self.folder = tempfile.mkdtemp(prefix="fission180_overlap_")
        self.said = queue.Queue()
        self.programs = []
        self.waiting = []  # [(n, job, "pair" or "rays")]
        self.hard = 0  # how many at its front are given out before the others
        self.written = set()
        self.failed = 0
        self.slowest = None  # seconds of the slowest pair answered
        self.most = max(1, min(MOST, (os.cpu_count() or 2) - 1))

    # -- what a check uses
    def give(self, n, job, hard=False):
        """job: (Known, its place, Known, its place, touching too, threads). hard: may take long: it goes first,
        so that the check does not end with everybody waiting for it."""
        from .overlap_look import HARD

        kind = "rays" if (job[0].number, job[2].number) in HARD else "pair"
        if hard:
            self.waiting.insert(0, (n, job, kind))
            self.hard += 1
        else:
            self.waiting.append((n, job, kind))
        self._hand_out()

    def busy(self):
        return bool(self.waiting) or any(p.job for p in self.programs)

    def answers(self, wait=0.0):
        """[(n, volume, shape, what went wrong or "")] of the pairs answered meanwhile."""
        out = []
        try:
            while True:
                program, message = self.said.get(timeout=wait) if wait else self.said.get_nowait()
                wait = 0.0
                self._hear(program, message, out)
        except queue.Empty:
            pass
        for program in list(self.programs):
            if program.job and program.spent() > self._limit(program):
                STATE["too_long"] += 1
                self._gone(program, out, "OpenCASCADE did not come back within %d s." % self._limit(program))  # no-tr
        self._hand_out()
        return out

    def rest(self):
        """The check is done: end after a while."""
        with _LOCK:
            if _POOL["pool"] is not self:
                return
            _POOL["timer"] = threading.Timer(IDLE_S, close)
            _POOL["timer"].daemon = True
            _POOL["timer"].start()

    def drop(self):
        """The check was stopped or failed: nothing of it goes on."""
        STATE["dropped"] += 1
        self.waiting, self.hard = [], 0
        for program in [p for p in self.programs if p.job]:
            self.programs.remove(program)
            program.end()

    def end(self):
        self.waiting = []
        for program in self.programs:
            program.end()
        self.programs = []
        os_files.drop_folder(self.folder)

    # -- its own
    def _limit(self, program):
        if not program.ready:
            return START_S
        if program.so_far is not None:
            return min(NICER_S, LIMIT_S[0])
        if program.job[2] != "pair":
            return RAYS_S
        if self.slowest is None:
            return LIMIT_S[0]
        return min(LIMIT_S[0], max(SURE_S, TIMES * self.slowest))

    def _write(self, known):
        """The body as a file, with its triangles when they are here (each program made them again)."""
        if known.number not in self.written:
            known.shape.exportBinary(os.path.join(self.folder, "body%d.bin" % known.number))
            if known.meshed is not None:
                import numpy as np

                np.save(os.path.join(self.folder, "mesh%d.npy" % known.number), known.meshed)
            self.written.add(known.number)

    def _hand_out(self):
        while self.waiting:
            idle = [p for p in self.programs if p.job is None]
            if not idle and len(self.programs) < self.most:
                try:
                    idle = [_Program(self.command, self.folder, self.said)]
                    self.programs += idle
                except Exception as exc:
                    log("interference: a program to compare with did not start (%s)" % exc)
                    if not self.programs:
                        raise
                    self.most = len(self.programs)
            if not idle:
                return
            program = idle[0]
            at = 0
            if self.hard:
                self.hard -= 1
            else:
                at = max(
                    range(min(LOOK_AHEAD, len(self.waiting))),
                    key=lambda k: (sum(self.waiting[k][1][m].number in program.has for m in (0, 2)), -k),
                )
            job = self.waiting.pop(at)
            n, (a, at_a, b, at_b, touching, threads), kind = job
            for known in (a, b):
                self._write(known)
                program.has.add(known.number)
            message = {
                "kind": kind,
                "n": n,
                "bodies": [a.number, b.number],
                "places": [list(at_a.toMatrix().A), list(at_b.toMatrix().A)],
                "touching": touching,
                "threads": threads,
            }
            program.job, program.so_far = job, None
            program.begin()
            STATE["jobs"] += 1
            try:
                program.send(message)
            except Exception:
                pass  # (it is gone: its reader says so)

    def _shape(self, name):
        import Part

        if not name:
            return None
        path = os.path.join(self.folder, name)
        shape = Part.Shape()
        shape.importBinary(path)
        try:
            os.remove(path)
        except OSError:
            pass
        return shape

    def _hear(self, program, message, out):
        if program not in self.programs:
            return
        if message is None:
            self.failed += program.job is not None
            self._gone(program, out, "OpenCASCADE gave up on them.")  # no-tr
            return
        if message.get("ready"):  # (its start does not count: some seconds on a busy computer)
            program.begin()
            program.ready = True
            return
        if program.job is None or message.get("n") != program.job[0]:
            return
        if "so_far" in message:
            program.so_far = message["so_far"], message["file"]
            program.begin()
            return
        if program.job[2] == "pair":
            self.slowest = max(self.slowest or 0.0, program.spent())
        program.job = None
        STATE["cpu_s"] += message.get("cpu", 0.0)
        if message.get("wrong"):
            out.append((message["n"], 0.0, None, message["wrong"]))
        else:
            out.append((message["n"], message["volume"], self._shape(message["file"]), ""))

    def _gone(self, program, out, why):
        """It took too long, or crashed: what it had found counts, else the pair is counted along rays
        (overlap_rays.py), which always comes back."""
        self.programs.remove(program)
        program.end()
        if program.job is None:
            return
        n, job, kind = program.job
        if program.so_far is not None:
            out.append((n, program.so_far[0], self._shape(program.so_far[1]), ""))
        elif kind == "pair":
            from .overlap_look import HARD

            log("interference: a pair is counted along rays instead (%s)" % why)
            HARD.add((job[0].number, job[2].number))  # (at its next place it is not tried again)
            self.waiting.insert(0, (n, job, "rays"))
            self.hard += 1
        else:
            out.append((n, 0.0, None, why))


# -- the other program ----------------------------------------------------------------------------------
def main():
    folder = os.environ.pop(ENVIRONMENT, "")
    if not folder:
        return
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    from fission180.ai import headless, leash

    leash.take()
    stdin, stdout = sys.stdin.buffer, headless.take_stdout()
    _behind()
    import FreeCAD as App
    import Part

    from fission180 import overlap_look as look

    known, count = {}, 0

    class Shared(look.Known):
        """A body whose facts the first program that needs them leaves in a file for the others."""

        def __init__(self, number):
            shape = Part.Shape()
            shape.importBinary(os.path.join(folder, "body%d.bin" % number))
            look.Known.__init__(self, shape)
            self.said = os.path.join(folder, "facts%d.json" % number)
            path = os.path.join(folder, "mesh%d.npy" % number)
            if os.path.exists(path):
                import numpy as np

                self.meshed = np.load(path)

        @property
        def facts(self):
            if self._facts is None:
                try:
                    with open(self.said) as file:
                        volumes, points, free, sound = json.load(file)
                    self._facts = volumes, [App.Vector(*p) for p in points], free, sound
                except (OSError, ValueError):
                    self._leave(*look.Known.facts.fget(self))
            return self._facts

        def _leave(self, volumes, points, free, sound):
            own = "%s.%d" % (self.said, os.getpid())
            try:
                with open(own, "w") as file:
                    json.dump([volumes, [tuple(p) for p in points], free, sound], file)
                os.replace(own, self.said)
            except OSError:  # (Windows: another program is reading it)
                pass

    def body(number):
        if number not in known:
            known[number] = Shared(number)
        return known[number]

    def place(numbers):
        return App.Placement(App.Matrix(*numbers))

    def answer(message, shape):
        nonlocal count
        message["file"] = None
        if shape is not None:
            count += 1
            message["file"] = "found%d_%d.bin" % (os.getpid(), count)
            shape.exportBinary(os.path.join(folder, message["file"]))
        stdout.write((json.dumps(message) + "\n").encode("utf-8"))
        stdout.flush()

    stdout.write(b'{"ready": true}\n')
    stdout.flush()
    for line in iter(stdin.readline, b""):
        job = json.loads(line.decode("utf-8"))
        n, began = job["n"], time.process_time()

        def so_far(volume, shape, n=n):
            answer({"n": n, "so_far": volume}, shape)

        try:
            a, b = (body(number) for number in job["bodies"])
            at_a, at_b = (place(numbers) for numbers in job["places"])
            if job["kind"] == "rays":
                volume, shape = look.by_rays(a, at_a, b, at_b, so_far)
            else:
                volume, shape = look.pair(a, at_a, b, at_b, job["touching"], job["threads"], so_far)
            answer({"n": n, "volume": volume, "cpu": time.process_time() - began}, shape)
        except Exception as exc:
            answer({"n": n, "wrong": str(exc) or type(exc).__name__}, None)
    os._exit(0)


def _behind():
    """The window goes first: this program works with what the others leave."""
    try:
        if hasattr(os, "nice"):
            os.nice(5)
        else:
            import ctypes

            kernel = ctypes.WinDLL("kernel32")
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


if __package__:
    import atexit

    atexit.register(close)
elif os.environ.get(ENVIRONMENT):
    main()
