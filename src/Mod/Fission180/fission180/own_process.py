# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long calculation of our own (airflow, the best shape) in a command-line FreeCAD beside this one.

In a thread of this program it would share Python's one lock with the window: the solve is slower and the view stutters.

    result = own_process.run(air_heat_core.solve, case, options, progress=tell, stopped=air_grid_core.Stopped)

Call it on a background thread: it waits. `function` is a function of a module of ours that takes `progress=` (not a lambda);
what goes in and comes out is pickled, so the numbers are the same to the last digit. No FreeCAD object can go in: a shape
goes as the text of its BREP.

progress(...) is called here, on the thread that waits, with what the function told its own `progress`; False means Cancel:
the other program is ended at once and `stopped` is raised. While nothing new is said it is called again with the last values
(None in the place of an array), so Cancel never waits for the calculation. Arrays come about once a second, not every time.

What the function raises is raised here, as itself. A program that dies is a SimulationError with a sentence for the person.
Where no other program can be started, or `function` cannot be found by its name (a test's stand-in), it runs here, as before.

The job's folder holds in.pkl; the other program writes `started`, progress.pkl, result.pkl and, last, done.json. It ends by
itself and takes the folder with it when this program is gone, also when it was killed."""

import atexit
import importlib
import json
import os
import pickle
import subprocess
import sys
import tempfile
import threading
import time

if __package__:
    from .i18n import known_text, tr
else:  # (the other program runs this file by its path: no package, and nobody reads its words there)

    def tr(text):
        return text


JOB = "FISSION180_OWN_PROCESS"
START_S = [90.0]  # (a cold start from a slow disk; after that it is done here)
PACE_S = 0.05  # how often this side looks
TELL_S = 0.1  # how often the other side says how far it is ...
ARRAY_S = 1.0  # ... and sends an array with it
ALONE_S = 1.0  # how often the other side looks whether this one is still there
COMMAND = [None]  # (tests: the program to use; False: none)
STATE = {"runs": 0, "here": 0, "crashed": 0, "cancelled": 0}  # for the tests
DIED = (
    tr("The calculation stopped before it was done, perhaps because this computer ran out of memory. Your design and the last "
    "results are unchanged. Close other programs or choose a coarser grid, then solve again.")
)
# (numpy's library gives the smallest matrices to a thread on every core, and those wait for the next one at full load, in the window's way:
# a small search for a shape took 17 s of the processor for 10, a larger one 178 s for 152, with the same numbers to the last digit.
# What is worth more threads has its own: voxel_fem_core.THREADS. Measured on Linux; numpy on Windows comes with another library)
ONE_THREAD = {"OPENBLAS_NUM_THREADS": "1"}
_RUNNING = {}  # process -> its folder
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Stopped(Exception):
    """progress() returned False: the person pressed Cancel."""


class _NotStarted(Exception):
    """It has to be done here."""


def _command():
    if COMMAND[0] is not None:
        return COMMAND[0] or None
    try:
        from . import simulation

        return simulation._freecad_cmd()
    except Exception:
        return None


def _name(function):
    """(module, name) the other program finds the function by, None when it cannot."""
    module, name = getattr(function, "__module__", None), getattr(function, "__qualname__", "")
    if module in (None, "__main__") or getattr(sys.modules.get(module), name, None) is not function:
        return None
    return module, name


def run(function, *args, progress=None, stopped=Stopped, **more):
    """function(*args, progress=..., **more) in the other program: see above."""
    from . import log

    name, command = _name(function), _command()
    if name is not None and command is not None:
        try:
            return _beside(command, name, args, more, progress, stopped)
        except _NotStarted as exc:
            log("own process: %s.%s runs in this program: %s" % (name + (exc,)))
    STATE["here"] += 1
    return function(*args, progress=progress, **more)


def _beside(command, name, args, more, progress, stopped):
    from . import os_files, warn
    from .simulation_core import SimulationError

    try:
        folder = tempfile.mkdtemp(prefix="fission180_own_")
    except OSError as exc:
        raise _NotStarted(exc)
    process = None
    try:
        try:
            with open(os.path.join(folder, "in.pkl"), "wb") as handle:
                job = {"module": name[0], "function": name[1], "args": args, "more": more, "parent": os.getpid()}
                pickle.dump(job, handle, 5)
            process = _start(command, folder)
        except (OSError, pickle.PicklingError, TypeError, AttributeError) as exc:
            raise _NotStarted(exc)
        _RUNNING[process] = folder
        STATE["runs"] += 1
        _watch(process, folder, progress, stopped)
        done = _done(folder)
        if done is None:
            if not os.path.exists(os.path.join(folder, "started")):
                raise _NotStarted("the other program did not start. %s" % _last(folder))  # no-tr
            _end(process)
            STATE["crashed"] += 1
            warn("own process: %s.%s ended with %s. %s" % (name + (process.returncode, _last(folder))))
            raise SimulationError(DIED)
        with open(os.path.join(folder, "result.pkl"), "rb") as handle:
            result = pickle.load(handle)
        if done["ok"]:
            return result
        if done["trace"]:
            warn("own process: %s" % done["trace"])
        result.args = tuple(known_text(a) for a in result.args)  # (it came as English)
        raise result
    finally:
        if process is not None:
            _end(process)
            _RUNNING.pop(process, None)
        os_files.drop_folder(folder)


def environment(**more):
    """What a program of ours that calculates beside this one is started with."""
    return {**ONE_THREAD, **os.environ, **more}


def _start(command, folder):
    from . import os_files

    flags = os_files.no_window().get("creationflags", 0)
    if flags:  # (Windows: no console window, and the window's own work comes first)
        flags |= getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    with open(os.path.join(folder, "worker.log"), "wb") as out:
        return subprocess.Popen(
            [command, os.path.abspath(__file__)], env=environment(**{JOB: folder}), cwd=folder,
            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=flags
        )


def _watch(process, folder, progress, stopped):
    """Until the other program has answered or is gone."""
    begun, seen, last = time.monotonic(), 0, (0.0, "")
    while _done(folder) is None and process.poll() is None:
        if progress is not None:
            told = _told(folder, seen)
            args = last
            if told is not None:
                seen, args = told
                last = _light(args)
            if progress(*args) is False:
                STATE["cancelled"] += 1
                raise stopped()
        if time.monotonic() - begun > START_S[0] and not os.path.exists(os.path.join(folder, "started")):
            return
        time.sleep(PACE_S)  # on purpose: the pace of looking, on a background thread
    told = _told(folder, seen) if progress is not None else None
    if told is not None:
        progress(*told[1])


def _light(args):
    """What progress was told, without its arrays."""
    return tuple(None if hasattr(a, "shape") else a for a in args)


def _told(folder, seen):
    try:
        with open(os.path.join(folder, "progress.pkl"), "rb") as handle:
            number, args = pickle.load(handle)
        return (number, tuple(known_text(a) for a in args)) if number > seen else None
    except (OSError, EOFError, pickle.UnpicklingError):
        return None  # (none yet, or Windows: just being written)


def _done(folder):
    try:
        with open(os.path.join(folder, "done.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _last(folder):
    try:
        with open(os.path.join(folder, "worker.log"), encoding="utf-8", errors="replace") as handle:
            return handle.read()[-800:].strip()
    except OSError:
        return ""


def _end(process):
    try:
        if process.poll() is None:
            process.kill()
        process.wait(5)
    except Exception:
        pass


@atexit.register
def stop_all():
    """Fission 180 closes: nothing goes on without it."""
    for process, folder in list(_RUNNING.items()):
        _end(process)
        try:
            from . import os_files

            os_files.drop_folder(folder)
        except Exception:
            pass


# -- in the other program ----------------------------------------------------------------------------
def _with_the_parent(folder, parent):
    """Ends this program when the one that started it is gone, or has dropped the job."""
    from fission180 import crashlog_core, os_files

    while crashlog_core.pid_alive(parent) and os.path.isdir(folder):
        time.sleep(ALONE_S)  # on purpose: the pace of looking
    nothing = os.open(os.devnull, os.O_WRONLY)  # (Windows deletes no file that is still open: worker.log)
    os.dup2(nothing, 1)
    os.dup2(nothing, 2)
    os_files.drop_folder(folder)
    os._exit(3)


def _put(folder, name, data):
    """A file whole or not at all."""
    part = os.path.join(folder, name + ".part")
    with open(part, "wb") as handle:
        handle.write(data)
    os.replace(part, os.path.join(folder, name))


def _sendable(exc):
    """The exception as it can be given back."""
    try:
        again = pickle.loads(pickle.dumps(exc))
        if type(again) is type(exc) and str(again) == str(exc):
            return exc
    except Exception:
        pass
    return RuntimeError("%s: %s" % (type(exc).__name__, exc))


def _teller(folder):
    state = {"number": 0, "at": 0.0, "array": 0.0}

    def progress(*args):
        now = time.monotonic()
        if now - state["at"] < TELL_S:
            return True
        state["at"] = now
        if any(hasattr(a, "shape") for a in args):
            if now - state["array"] < ARRAY_S:
                args = _light(args)
            else:
                state["array"] = now
        state["number"] += 1
        try:
            _put(folder, "progress.pkl", pickle.dumps((state["number"], args), 5))
        except OSError:
            pass  # (Windows: just being read; the next one comes)
        return True

    return progress


def _work(folder):
    os.chdir(_ROOT)  # (Windows deletes no folder a program stands in)
    # (this file's own folder is on the path: its modules would hide others of the same name)
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [_ROOT] + [p for p in sys.path if os.path.abspath(p or ".") not in (here, _ROOT)]
    trace, ok = "", False
    try:
        with open(os.path.join(folder, "in.pkl"), "rb") as handle:  # (closed before the work: Windows deletes no open file)
            _put(folder, "started", b"")
            job = pickle.load(handle)
        threading.Thread(target=_with_the_parent, args=(folder, job["parent"]), daemon=True).start()
        if hasattr(os, "nice"):
            os.nice(5)  # (the window comes first; Windows: _start says so)
        function = getattr(importlib.import_module(job["module"]), job["function"])
        result = pickle.dumps(function(*job["args"], progress=_teller(folder), **job["more"]), 5)
        ok = True
    except BaseException as exc:
        if not isinstance(exc, (ValueError, MemoryError)):  # (those have a sentence for the person)
            import traceback

            trace = traceback.format_exc()
        result = pickle.dumps(_sendable(exc), 5)
    _put(folder, "result.pkl", result)
    _put(folder, "done.json", json.dumps({"ok": ok, "trace": trace}).encode("utf-8"))


def _main():
    try:
        _work(os.environ.pop(JOB))
    except BaseException:
        import traceback

        print(traceback.format_exc())
    sys.stdout.flush()
    os._exit(0)  # (no slow shutdown of the application for a finished job)


if not __package__ and os.environ.get(JOB):
    _main()
