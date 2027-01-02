# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a value fit? Asked in a command-line FreeCAD beside this one, for a dialog's search (value_limits.Background).

A wall too thick for a part of a big design is looked for in some ten tries, and a try is one long piece of work in
OpenCASCADE that can be neither split nor stopped: the window stood still ten times. Out there a try is ended when the
dialog closes or its values change, and the window lives meanwhile. A size on which OpenCASCADE crashes or never comes
back takes the other program with it, not this one: it does not fit.

    question = tries_outside.ask("fission180.shelling", "fits", shapes, [names, options])   None: no such program here
    question.answer()     None while it is worked out, then an Answer: fits, why, seconds
    question.drop()
    vetted(key, [module, function, shapes, arguments], work)     work(), made there first: see there
    with no_wait() as asked: ...     for a dialog: vetted() asks and does not wait; the block ends there (Later)
    made(key, [module, function, shapes, arguments])     in such a block: the shape itself comes from there

The function gets (shapes, *arguments) and raises when it does not fit; made() brings the shape it gives. The program
stays IDLE_S for the next question: its start takes longer than most tries (warm() begins it before there is one).

This file is also what that program runs (main(), at the end): a JSON object per line on its input and output, the shapes
as files in one folder."""

import collections
import contextlib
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
    from .i18n import known_text

LIMIT_S = [60.0]  # of the program's own work for one try: longer, and it does not fit
RISK_S = [10.0]  # for one call OpenCASCADE may not come back from (vetted; those that do take under a second)
START_S = 60.0
IDLE_S = 90.0
SHAPES = 6  # the parts it keeps
ENVIRONMENT = "FISSION180_TRIES_WORKER"
STATE = {"programs": 0, "asked": 0, "dropped": 0, "crashed": 0, "too_long": 0, "again": 0}  # for the tests
FORCE = [None]  # (tests: True asks there however quick the part is, False never)
_NOW = {"program": None, "timer": None, "none": False}
_LOCK = threading.RLock()
_FATE = {}  # {key: does OpenCASCADE come back from that call?}, newest last
FATES = 500
_MADE = {}  # {key: the shape made() brought from there, or why there is none}, newest last
MADE = "made: "  # (its keys begin with this)
KEPT = 4
MADE_S = 1800.0  # (a dialog waits with its window alive, and Cancel ends it)
_WAITS = []  # the lists of no_wait(), the innermost last
_SENT = []  # [(number, shape)] of the parts that program has, newest first
_THERE = {}  # in the other program: {"say": tells this one, "fatal": the keys of calls not to be made}

Answer = collections.namedtuple("Answer", "fits why seconds shape", defaults=(None,))
NOT_THERE = Answer(None, "", 0.0)  # it has to be tried here


class Fatal(Exception):
    """OpenCASCADE crashes on this call, or never comes back from it: it was not made."""


class CannotSay(BaseException):
    """In the program beside: it lacks what it takes to tell. The question is answered with "nobody could say"."""


class NotMade(Exception):
    """What was asked for with made() cannot be made: the words it was refused with there."""


class Later(BaseException):
    """It is being tried in the program beside this one, and a dialog waits for that (no_wait()). No Exception: what is
    built from several calls takes one of those for a call that does not work, does it another way and keeps in mind
    that it failed, all before anything is known."""


class _Waits(list):
    instead = None


@contextlib.contextmanager
def no_wait(instead=None):
    """In this block vetted() does not stand still for the program beside this one. The block ends there (Later; what
    is computed by FreeCAD in between fails), and the list it gives has (key, Question), for a dialog to wait for with
    its window alive (value_limits.Heard) and build again after heard(). `instead`: a function that gives the question
    of all that is built in the block, (key, ask()'s arguments), or None: one wait instead of one for each call."""
    asked = _Waits()
    asked.instead = instead
    _WAITS.append(asked)
    try:
        yield asked
    except Later:
        pass
    finally:
        _WAITS.pop()


def heard(key, answer):
    """What a Question of no_wait()'s said: vetted() and made() go by it. False: it could not say, they have to."""
    if key.startswith(MADE) and (answer.shape is not None or answer.why):
        _keep(key, answer.shape if answer.shape is not None else answer.why)
        return True  # (refused in words: it is no call that never comes back)
    if answer.fits is not None:
        _know(key, answer.fits)
    return answer.fits is not None


def end_if_later():
    """In a block of no_wait(): it ends here when something in between caught Later (FreeCAD computes a step to its end,
    in error)."""
    if _WAITS and _WAITS[-1]:
        raise Later(_WAITS[-1][-1][0])


def there_is():
    """Is there a program beside this one (or is this it)? On a headset there is none."""
    return bool(_THERE) or warm() is not None


def _know(key, comes_back):
    _FATE.pop(key, None)
    _FATE[key] = comes_back
    for old in list(_FATE)[:-FATES]:
        del _FATE[old]


def _keep(key, made):
    _MADE.pop(key, None)
    _MADE[key] = made
    for old in list(_MADE)[:-KEPT]:
        del _MADE[old]


def made(key, question):
    """The shape `question`'s function gives, made in the program beside this one while a dialog waits for it (no_wait())
    with its window alive. None: make it here. Raises NotMade with that function's words when it raised, and Fatal."""
    if _THERE:
        return None
    key = MADE + key
    if key not in _MADE and _WAITS and _FATE.get(key) is not False:
        _put_off(_WAITS[-1], key, question, MADE_S, True)
    found = _MADE.get(key)
    if isinstance(found, str):
        raise NotMade(found)
    if found is None:
        if _FATE.get(key) is False:
            raise Fatal(key)
        return None
    names = found.ElementMap
    found = found.copy()
    found.ElementMap = names
    return found


def _put_off(asked, key, question, limit, bring=False):
    """A dialog waits: the question of `key` is asked and the block of no_wait() ends. Back when nobody can say."""
    if not asked:
        instead, asked.instead = asked.instead, None
        # (what that question needs may have to be tried itself first, a round between a thread and this one: on its own)
        whole = instead() if instead is not None else None
        if whole is not None:
            key, wanted = whole
            waits_for = ask(*wanted)
        else:
            waits_for = ask(*question, limit=limit, **({"bring": True} if bring else {}))
        if waits_for is None:
            return
        asked.append((key, waits_for))
    raise Later(key)


def vetted(key, question, work, limit=None):
    """work(), a call on which OpenCASCADE may crash or never come back, and FreeCAD with it: it is made in the program
    beside this one first (`question`: ask()'s arguments, a function that raises nothing), and here only when it came
    back there. Fatal when it did not. `key` (a text) says the same call in both programs, each is made there once.
    Without such a program (a headset) it is made here, as before there was one. `limit`: seconds of work, for a call
    that is worth more than RISK_S, or less: what came back there is made here once more, and the window stands still as
    long."""
    limit = limit or RISK_S[0]
    if _THERE:  # (this is that program: whoever asked learns what it was at, and asks again without it)
        if key in _THERE["fatal"]:
            raise Fatal(key)
        _THERE["say"]({"risk": key, "limit": limit})
        try:
            return work()
        finally:
            _THERE["say"]({"safe": key})
    if key not in _FATE:
        if _WAITS:
            _put_off(_WAITS[-1], key, question, limit)
        asked = ask(*question, limit=limit)
        while asked is not None and asked.answer() is None:
            time.sleep(0.002)
        if asked is not None and asked.answer().fits is not None:
            _know(key, asked.answer().fits)
    if _FATE.get(key) is False:
        raise Fatal(key)
    return work()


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
        _SENT.clear()
        self.said, self.shapes, self.count = queue.Queue(), _SENT, 0
        self.ready = self.gone = False
        self.question = self.risk = None  # (risk: (key, what it had worked when that call began, what it may work))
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
    def __init__(self, program, what, limit=None, bring=False):
        self.what, self.limit, self.found, self.spent, self.ended = what, limit, None, 0.0, 0
        self.bring = bring  # (the shape it makes comes back with the answer)
        self._give(program)

    def _give(self, program):
        STATE["asked"] += 1
        module, function, shapes, arguments = self.what
        self.program, self.n = program, STATE["asked"]
        # not sent yet: only once it is there, it cannot be told to leave one out
        self.job = {"n": self.n, "module": module, "function": function, "arguments": arguments, "bring": self.bring}
        self.job["shapes"] = [program.number(shape) for shape in shapes]
        program.question, program.risk = self, None
        if program.ready:
            self._send()

    def _send(self):
        job, self.job = self.job, None
        job["fatal"] = [key for key, comes_back in _FATE.items() if not comes_back]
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
                if program.risk is not None:
                    return self._without(program.risk[0])
                log("tries: OpenCASCADE gave up on a size; it does not fit")
                return Answer(False, "", self.spent + program.spent())
            if "risk" in message:
                # (the first that never ends gets its time; the other ways to do it, tried after it, no more than any)
                program.risk = message["risk"], program.spent(), message["limit"] if not self.ended else RISK_S[0]
            elif "safe" in message:
                program.risk = None
                _know(message["safe"], True)
            elif message.get("ready"):  # (its start does not count)
                program.ready = True
                if self.job is not None:
                    self._send()
            elif message.get("n") == self.n:
                return self._answer_of(message)
        if program.gone:
            return NOT_THERE
        spent, limit = program.spent(), self.limit or LIMIT_S[0]
        if program.risk is not None and spent - program.risk[1] > program.risk[2]:
            _forget(program)
            STATE["too_long"] += 1
            return self._without(program.risk[0])
        if spent <= (limit if program.ready else START_S):
            return None
        _forget(program)
        if not program.ready:
            return NOT_THERE
        STATE["too_long"] += 1
        log("tries: OpenCASCADE did not come back within %d s; that size does not fit" % limit)
        return Answer(False, "", self.spent + limit)

    def _answer_of(self, message):
        shape = None
        if "made" in message:
            import Part

            try:
                file = os.path.join(self.program.folder, message["made"])
                shape = Part.Shape()
                shape.importBinary(file)
                os.remove(file)
                shape.ElementMap = message["names"]  # (the names of its faces and edges are not in the file)
            except Exception as exc:
                log("tries: what was made there could not be read (%s); it is made here" % exc)
                return NOT_THERE
        return Answer(message["fits"], known_text(message.get("why", "")), self.spent + message["seconds"], shape)

    def _without(self, key):
        """The same question once more, in a new program that does not make the call this one ended on: what it is one
        way of several to do may be done another way."""
        _know(key, False)
        self.ended += 1
        self.spent += self.program.spent()
        log("tries: OpenCASCADE gave up on one way to make a size; the others are tried")
        program = warm()
        if program is None:
            return NOT_THERE
        STATE["again"] += 1
        self._give(program)
        return None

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


def ask(module, function, shapes, arguments, limit=None, bring=False):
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
            Question(program, (module, function, shapes, arguments), limit, bring)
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

    from fission180 import tries_outside  # (not this file as it runs here, but what the function asked for imports)

    tries_outside._THERE.update(say=say, fatal=())
    say({"ready": True})
    for line in iter(stdin.readline, b""):
        job = json.loads(line.decode("utf-8"))
        tries_outside._THERE["fatal"] = frozenset(job["fatal"])
        said, began = {"n": job["n"], "fits": True}, time.process_time()
        try:
            function = getattr(importlib.import_module(job["module"]), job["function"])
            shape = function([part(n) for n in job["shapes"]], *job["arguments"])
            if job["bring"]:
                name = "made%d.bin" % job["n"]
                shape.exportBinary(os.path.join(folder, name))
                said.update(made=name, names=dict(shape.ElementMap))
        except Exception as exc:
            said.update(fits=False, why=str(exc) or type(exc).__name__)
        except tries_outside.CannotSay:
            said.update(fits=None)
        said["seconds"] = time.process_time() - began
        say(said)
    os._exit(0)


if __package__:
    import atexit

    atexit.register(close)
elif os.environ.get(ENVIRONMENT):
    main()
