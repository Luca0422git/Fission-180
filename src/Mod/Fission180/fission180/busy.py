# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 says when it is working, and at what: "Opening Drone (12 s): reading the file, 40 %".

    from . import busy

    with busy.doing("Exporting %s" % name):      # from its first line to its last
        for i, body in enumerate(bodies):
            busy.step("writing bodies", i, len(bodies))   # cheap; optional
            ...

    @busy.says("Finishing the sketch")
    def finish_sketch(): ...

Nothing shows for work under 0.7 s, so it may be put round anything a person starts, quick or not.
Say it in the person's words, without a full stop. Neither lets the window's events run: no click
and no timer can change the design under the work. doing() inside doing(): the outer one stays the
line's text, the inner one says what of it is being done.

Why a second program. The work runs on the window's thread, mostly inside one call of
OpenCASCADE's or FreeCAD's that also holds Python's lock: until it returns nothing of this program
can draw, whatever thread it is on. So the line is drawn by a small program beside this one
(busy_box.py, with this build's own Python and Qt). A timer here writes the time into a piece of
memory both see, five times a second: when that stops, or when a doing() goes on for long, the
other program shows the line over our 3D view, with a ring that turns and seconds that count; as
soon as the window's thread is back it goes. That also covers a freeze nobody thought of, with
"Fission 180 is working". It never takes the focus, a click or a key, never shows over another
program, and ends with this one however this one ends (busy_box.py). There is no Stop in it: one
call of the kernel cannot be stopped. What can be has a window with Cancel (progress_window.py) or
the AI's line with Stop (ai/alive.py), and then this line keeps away; only when the AI's line itself
stands still is it drawn over that one, up to its Stop button.

Where no such program can be (the Quest and Android, Linux with Wayland, it did not start) the
same line is a part of our own window and is drawn at the points where this program still can:
when a step of the design is done, when FreeCAD's progress moves on, at busy.step(). Then a single
long call shows no line, unless it was said to be long (doing(..., long=True)).

What is known without anybody saying so: a design being opened, saved or rebuilt ("step 14 of 120,
Fillet3"), FreeCAD's own progress in per cent, an AI's call from its first moment.

Preferences > General > Show when Fission 180 is working switches it off."""

import contextlib
import functools
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

from . import busy_core as core, busy_look, in_pieces, log, warn
from .i18n import Text, english, language, pair, tr

GROUP = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"  # no-tr
KEY = "ShowWorking"
ASK = "FISSION180_BUSY_LINE"  # "1": also in a GUI test, "0": never
BEAT_MS = 200
START_MS = 2000  # the other program is started so long after our window is up (or by the first long work)
PLAN_S = 0.4  # a rebuild takes this long: its steps are counted (it costs a look at every object)
THERE_S = 3.0  # the other program did not look for so long: it is not there
STARTS = 3  # times it is started before it is given up
SHOWING = tr("getting it ready to show")
GONE_S = 20.0  # how long one start may take

_main = threading.get_ident()
_jobs = []  # what is going on, the outermost first
TELL = []  # functions told True when work begins and False when all of it is done (vr_speed)
_asides = []  # ... beside the window, which lives meanwhile: work in another program
LONG_S = 1.0  # work that took so long: when it ends, those in _ENDED are told
_ENDED = []  # functions without arguments (on_long_end)
_state = {
    "on": False, "memory": None, "process": None, "starts": 0, "begun": 0.0, "number": 0, "last": None, "timer": None,
    "observer": None, "bar": None, "hint": "", "hint_weak": False, "area": None, "sequencer": None, "path": "", "own": False,
}  # fmt: skip


class _Job(dict):
    """One piece of work: text, detail, since, quiet_name, loose (what must be still going on for it
    to count: nobody promised to end it), level (the event loops it began in)."""


# -- saying it -----------------------------------------------------------------------------------
@contextlib.contextmanager
def doing(text, detail="", long=False):
    """Around a piece of work a person waits for. `long`: known to take more than a second."""
    job = _begin(text, detail, long=long)
    try:
        yield job
    finally:
        _end(job)


def says(text, long=False):
    """The same for a whole function; `text` may be a function of its arguments."""

    def wrap(function):
        @functools.wraps(function)
        def wrapped(*args, **kwargs):
            with doing(_text(text, args, kwargs), long=long):
                return function(*args, **kwargs)

        return wrapped

    return wrap


def _text(text, args, kwargs):
    try:
        return text(*args, **kwargs) if callable(text) else text
    except Exception:  # (a design just closed: the work itself says what is wrong)
        return ""


@contextlib.contextmanager
def command(label):
    """Around a command: its name, until something inside says it in better words."""
    job = _begin(str(label).rstrip(".\u2026"), weak=True)
    try:
        yield job
    finally:
        _end(job)


def step(what, done=None, total=None):
    """How far the innermost work is: "writing bodies", 3, 20. Costs a few microseconds."""
    if _jobs and threading.get_ident() == _main:
        from .ai.progress import doing_words

        _jobs[-1]["detail"] = doing_words(what, done, total)
        _changed(point=True)


def hint(text):
    """What the person has just started: the words for a freeze right after it."""
    _state["hint"], _state["hint_weak"] = str(text or ""), False
    if not _jobs:
        _changed()


def alive():
    """The window's thread answers (a mouse move is being handled): on Windows timers wait as long
    as the mouse keeps moving, and nobody is waiting for the program then."""
    memory = _state["memory"]
    if memory is not None:
        core.put_beat(memory, time.monotonic())


def begin(text):
    """For work without one place for a `with`: end(begin("Making the pattern")) in a finally."""
    return _begin(_plain(text))


def aside(text):
    """For work another program does for the person while the window lives: end(aside("Measuring")).
    It is said while nothing else is going on."""
    job = _Job(text=text, detail="", since=time.monotonic(), loose=None, long=False)
    _asides.append(job)
    _changed()
    return job


def end(job):
    for i, other in enumerate(_asides):
        if other is job:
            del _asides[i]
            if not (_jobs or _asides):
                _hide_bar()
            _changed()
            return
    _end(job)


def reword(job, text):
    text = _plain(text)
    if job is not None and job["text"] != text:
        job["text"] = text
        _changed(point=True)


def _plain(text):
    """A window's words as the line's: the first line, no dots at the end."""
    if not str(text or "").strip():
        return core.WORKING
    said = _first_line(english(text))
    return pair(said, _first_line(text.shown)) if isinstance(text, Text) else said


def _first_line(text):
    return "".join(str(text).strip().splitlines()[:1]).rstrip(" .:\u2026\u3002\uff1a")


def refresh():
    """Another line or window that says it came or went (the AI's, a ProgressWindow)."""
    if _state["on"]:
        _changed()


def on_long_end(fn):
    """fn() whenever something a person waited for (LONG_S and more) is over; it only makes a note or asks for a turn."""
    if fn not in _ENDED:
        _ENDED.append(fn)


def jobs():
    """[(text, detail)] of what is going on (tests)."""
    return [(job["text"], job["detail"]) for job in _jobs]


def _begin(text, detail="", quiet_name=False, loose=None, long=False, since=None, weak=False):
    if threading.get_ident() != _main:
        return None
    job = _Job(
        text=str(text or core.WORKING), detail=detail, since=since or time.monotonic(), quiet_name=quiet_name,
        loose=loose, long=long, level=_level(), idle=0, plan=None, done=0, weak=weak,
    )  # fmt: skip
    _jobs.append(job)
    if len(_jobs) == 1:
        _tell(True)
    if _state["on"]:
        if long:
            _start_now()
        _changed(point=long)
    return job


def _end(job):
    if job is None:
        return
    for i, other in enumerate(_jobs):
        if other is job:
            del _jobs[i]
            if not _jobs:
                _tell(False)
            break
    if not _jobs:
        if time.monotonic() - job["since"] >= LONG_S:
            for told in _ENDED:
                try:
                    told()
                except Exception as exc:
                    _trouble("after long work: %s" % exc)  # no-tr
        _state["hint"] = job["text"]  # (what follows in the same breath: the picture, the browser)
        _state["hint_weak"] = bool(job.get("weak"))
        _hide_bar()
    _changed()


def _tell(working):
    for function in list(TELL):
        try:
            function(working)
        except Exception as exc:
            _trouble("the working line: %s" % exc)  # no-tr


def _level():
    try:
        return _QtCore().QThread.currentThread().loopLevel() if _state["on"] else 0
    except Exception:
        return 0


def _QtCore():
    from .compat import QtCore

    return QtCore


# -- hands off while a design is read or written -----------------------------------------------------
HELD = (
    "MouseButtonPress", "MouseButtonRelease", "MouseButtonDblClick", "MouseMove", "Wheel", "KeyPress", "KeyRelease",
    "ShortcutOverride", "Shortcut", "ContextMenu", "TabletPress", "TabletMove", "TabletRelease", "TouchBegin",
    "TouchUpdate", "TouchEnd", "DragEnter", "DragMove", "Drop", "NativeGesture", "Gesture", "Close",
)  # fmt: skip


def hold_input():
    """No click and no key reaches Fission 180 until let_input(this): FreeCAD lets the window live for a
    moment here and there while it reads a design. A question the work asks is answered as always."""
    from .compat import QtWidgets

    app = QtWidgets.QApplication.instance()
    if app is None:
        return None
    hold = _hold_class()()
    app.installEventFilter(hold)
    return hold


def let_input(hold):
    from .compat import QtWidgets

    if hold is not None:
        QtWidgets.QApplication.instance().removeEventFilter(hold)


@functools.lru_cache(maxsize=1)
def _hold_class():
    from .compat import QtCore, QtWidgets

    class Hold(QtCore.QObject):
        def __init__(self):
            super().__init__()
            self.close, self.shortcut = QtCore.QEvent.Close, QtCore.QEvent.Shortcut
            self.held = frozenset(getattr(QtCore.QEvent, name) for name in HELD)

        def eventFilter(self, _obj, event):
            try:
                if event.type() not in self.held:
                    return False
                # (only what a person does: a design's own view may close. Qt says of a key's command, which it
                # runs before a filter sees the key, that it is not spontaneous)
                if event.type() != self.shortcut and not event.spontaneous():
                    return False
                if QtWidgets.QApplication.activeModalWidget() is not None:
                    return False
                if event.type() == self.close:
                    event.ignore()
                return True
            except Exception:
                return False

    return Hold


# -- told to the other program -----------------------------------------------------------------------
def _facts():
    text, detail, since = core.words_of(_jobs or _asides[-1:])
    facts = dict(_state["area"] or {}, text=text, detail=detail, since=since, hint=_state["hint"], **_others())
    # (a command that says no more than its name, and what follows it in the same breath)
    weak = core.only_a_command(_jobs) if _jobs else not _asides and _state["hint_weak"] and bool(_state["hint"])
    if weak or (_jobs and _jobs[0].get("weak")):
        facts.update(command=True, own_since=core.said_since(_jobs))
    if _jobs and _jobs[-1].get("then"):
        facts.update(then=_jobs[-1]["then"], said=_jobs[-1]["said"])
    return facts


def _others():
    """What else says it: {"window": a ProgressWindow is up, "bar": the AI's line, "asks": a question
    is open that the work itself asked}."""
    found = {"window": False, "bar": None, "asks": False, "nurse": ""}
    window = sys.modules.get(__package__ + ".progress_window")
    if window is not None:
        found["window"] = any(_visible(w.dialog) for w in window._UP)
    alive_ = sys.modules.get(__package__ + ".ai.alive")
    bar = alive_._state["bar"] if alive_ is not None else None
    if bar is not None and _visible(bar):
        corner = bar.mapToGlobal(_QtCore().QPoint(0, 0))
        stop = bar.stop_button.x() if _visible(bar.stop_button) else bar.width()
        found["bar"] = [corner.x(), corner.y(), bar.width(), bar.height(), stop]
    if _jobs and _jobs[0]["loose"] == "ai":
        found["nurse"] = _nurse_file()
    if _level() > _jobs[-1]["level"] if _jobs else _asides:
        from .compat import QtWidgets

        app = QtWidgets.QApplication
        found["asks"] = app.activeModalWidget() is not None or app.activePopupWidget() is not None
    return found


def _visible(widget):
    try:
        return widget is not None and widget.isVisible()
    except RuntimeError:
        return False


def _nurse_file():
    try:
        from .ai import recorder

        folder = recorder.folder()
        return os.path.join(folder, "telling") if folder else ""
    except Exception:
        return ""


def _changed(point=False):
    """The words anew for the other program; `point`: where our own line may be drawn too."""
    if not _state["on"] or threading.get_ident() != _main:
        return
    try:
        facts = _facts()
        if facts != _state["last"] and _state["memory"] is not None:
            _state["number"] = (_state["number"] + 1) % 1000000
            if core.put(_state["memory"], facts, _state["number"]):
                _state["last"] = facts
        if point:
            _draw_here(facts)
    except Exception as exc:
        _trouble("the working line: %s" % exc)  # no-tr


def _trouble(words):
    if _state.get("said") != words:  # (once: it may come at every step)
        _state["said"] = words
        warn(words)


def _look_round():
    """Where the line belongs and how it looks: read while the window lives."""
    from . import theme
    from .compat import QtCore, QtWidgets

    import FreeCADGui as Gui

    main = Gui.getMainWindow()
    area = _state.get("mdi")
    if area is None or not _visible(area):
        area = _state["mdi"] = main.findChild(QtWidgets.QMdiArea)
    over, down = (area, 0) if _visible(area) else (main, 60)
    corner = over.mapToGlobal(QtCore.QPoint(0, down))
    font = main.font()
    _state["area"] = {
        "place": [corner.x(), corner.y(), over.width()],
        "front": QtWidgets.QApplication.applicationState() == QtCore.Qt.ApplicationActive and main.isVisible(),
        "look": {
            "back": theme.CHROME, "line": theme.ACCENT, "text": theme.TEXT, "family": font.family(),
            "pixels": main.fontInfo().pixelSize(),
        },
    }  # fmt: skip


def _tick():
    """The window's thread came round."""
    try:
        now = time.monotonic()
        if _state["memory"] is not None:
            core.put_beat(_state["memory"], now)
        if _jobs:
            _drop_loose()
        _state["hint"] = ""
        _look_round()
        _changed(point=bool(_jobs or _asides))
        _keep_it_there(now)
    except Exception as exc:
        _trouble("the working line: %s" % exc)  # no-tr


def _drop_loose():
    """What FreeCAD told the beginning of and never the end (a design that would not open): it is
    over when the window came round twice and nothing of the kind goes on."""
    import FreeCAD as App

    going = None
    for job in list(_jobs):
        if job["loose"] in (None, "ai"):
            continue
        if going is None:
            going = any(d.Restoring or d.Recomputing for d in App.listDocuments().values())
        job["idle"] = 0 if going else job["idle"] + 1
        if job["idle"] >= 2:
            _end(job)


# -- the other program ---------------------------------------------------------------------------
def _python():
    """This build's own Python: it has the same Qt."""
    import FreeCAD as App

    own = os.path.join(App.getHomePath(), "bin", "python.exe" if os.name == "nt" else "python")
    return own if os.path.isfile(own) else None


def _platform():
    from .compat import QtGui

    return QtGui.QGuiApplication.platformName()


def box_there():
    """The other program runs and looks."""
    memory = _state["memory"]
    return memory is not None and time.monotonic() - core.there(memory) < THERE_S


def _start_now():
    if _state["process"] is None and _state["starts"] < STARTS and _state["own"]:
        _start()


def _start():
    from . import os_files
    from .compat import QtGui

    began = time.monotonic()
    _state["starts"] += 1
    _state["begun"] = began
    try:
        memory, name = _new_memory()
        rounding = QtGui.QGuiApplication.highDpiScaleFactorRoundingPolicy()
        job = {
            "memory": name, "pid": os.getpid(), "platform": _platform(), "rounding": getattr(rounding, "value", 0),
        }  # fmt: skip
        environment = dict(os.environ)  # (with the interface's size: places mean the same in both)
        environment.pop("QT_QPA_PLATFORMTHEME", None)
        environment["FISSION180_LANGUAGE"] = language()  # (its own words too: "3 min 40 s")
        _state["process"] = subprocess.Popen(
            [_python(), "-s", os.path.join(os.path.dirname(os.path.abspath(__file__)), "busy_box.py"), json.dumps(job)],
            env=environment, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=_error_file(),
            cwd=tempfile.gettempdir(), start_new_session=os.name != "nt", **os_files.no_window(),
        )  # fmt: skip
        _state["memory"], _state["last"] = memory, None
        core.put_beat(memory, began)
        _changed()
        log("the working line's program started (%.0f ms)" % ((time.monotonic() - began) * 1000.0))
    except Exception as exc:
        _state["starts"] = STARTS
        _stop()
        warn("the line that says Fission 180 is working cannot be a program of its own: %s" % exc)


def _error_file():
    path = os.environ.get("FISSION180_BUSY_LOG")  # (tests)
    return open(path, "ab") if path else subprocess.DEVNULL


def _new_memory():
    import mmap

    if os.name == "nt":
        name = "Fission180Busy-%d-%d" % (os.getpid(), time.time_ns())
        return mmap.mmap(-1, core.SIZE, tagname=name), name
    handle, path = tempfile.mkstemp(prefix="fission180_busy_")
    try:
        os.ftruncate(handle, core.SIZE)
        memory = mmap.mmap(handle, core.SIZE)
    finally:
        os.close(handle)
    _state["path"] = path  # (the other program takes the name away once it has it)
    return memory, path


def _keep_it_there(now):
    process = _state["process"]
    if process is None:
        return
    if process.poll() is not None or (now - _state["begun"] > GONE_S and not box_there()):
        _stop()
        if _state["starts"] < STARTS:
            _start()
        else:
            warn("the working line's program does not run here: the line is drawn in the window when it can be")


def _stop():
    process, _state["process"] = _state["process"], None
    memory, _state["memory"] = _state["memory"], None
    _state["last"] = None
    if process is not None:
        try:
            process.stdin.close()  # (its sign that nobody needs it any more)
        except Exception:
            pass
        try:
            if process.poll() is None:
                process.kill()
            process.wait(2)
        except Exception:
            pass
    if memory is not None:
        try:
            memory.close()
        except Exception:
            pass
    path, _state["path"] = _state["path"], ""
    if path and os.path.exists(path):
        try:
            os.unlink(path)
        except OSError:
            pass


# -- the same line in our own window -------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _bar_class():
    from .compat import QtCore, QtGui, QtWidgets

    class Bar(QtWidgets.QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.setObjectName("Fission180BusyLine")
            self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
            self.setAttribute(QtCore.Qt.WA_OpaquePaintEvent, True)  # (or Qt draws the 3D view under it each time)
            self.words, self.look = "", busy_look.DARK

        def tell(self, facts, words):
            self.look, self.words = facts["look"], words
            left, top, room = facts["place"]
            wide, high = busy_look.size(QtGui, self.look, words, room - busy_look.MOST)
            if self.isVisible():
                wide = max(wide, self.width())
            corner = self.parentWidget().mapFromGlobal(QtCore.QPoint(left + (room - wide) // 2, top + busy_look.TOP))
            self.setGeometry(corner.x(), corner.y(), wide, high)

        def paintEvent(self, _event):
            painter = QtGui.QPainter(self)
            size = self.width(), self.height()
            painter.fillRect(self.rect(), QtGui.QColor(self.look["back"]))
            busy_look.paint(QtCore, QtGui, painter, self.look, *size, self.words, time.monotonic())
            painter.end()

    return Bar


def _draw_here(facts):
    """Our own line, now, without letting any event run (repaint draws this one widget)."""
    if box_there() or (_state["process"] is not None and time.monotonic() - _state["begun"] < 1.0):
        _hide_bar()
        return
    if not (_jobs or _asides) or facts["window"] or facts["bar"] or facts["asks"] or not facts.get("place"):
        _hide_bar()
        return
    waited = time.monotonic() - facts["since"]
    if not core.long_enough(facts, time.monotonic()) and not any(job["long"] for job in _jobs):
        return
    import FreeCADGui as Gui

    main = Gui.getMainWindow()
    if not main.isVisible() or _platform() == "android" and _headset():
        return
    bar = _state["bar"]
    try:
        bar.isVisible()
    except (RuntimeError, AttributeError):
        bar = _state["bar"] = _bar_class()(main)
    if bar.isVisible() and time.monotonic() - bar.drawn < 0.05:
        return
    bar.tell(facts, core.line(facts["text"], waited, facts["detail"]))
    bar.show()
    bar.raise_()
    bar.repaint()
    bar.drawn = time.monotonic()


def _headset():
    try:
        from . import quest_mode

        return quest_mode.active()
    except Exception:
        return False


def _hide_bar():
    if _visible(_state["bar"]):
        _state["bar"].hide()


# -- what FreeCAD tells by itself ---------------------------------------------------------------------
def _find(kind, name):
    return next((job for job in _jobs if job["loose"] == (kind, name)), None)


class _Watch:
    """Designs opened, saved and rebuilt."""

    def slotCreatedDocument(self, doc):
        try:  # (a new design, or the beginning of an opening: which, FreeCAD says a moment later)
            _begin(tr("Opening a design"), loose=("open", doc.Name))
        except Exception as exc:
            _trouble("the working line: %s" % exc)  # no-tr

    def slotRelabelDocument(self, doc):
        job = _find("open", doc.Name)
        if job is not None:
            job["text"] = tr("Opening {design}", design=doc.Label)
            _changed()

    def slotActivateDocument(self, doc):
        _end(_find("open", doc.Name))

    def slotDeletedDocument(self, doc):
        for job in [job for job in _jobs if isinstance(job["loose"], tuple) and job["loose"][1] == doc.Name]:
            _end(job)

    def slotStartSaveDocument(self, doc, _path):
        try:
            _begin(tr("Saving {design}", design=doc.Label), quiet_name=True, loose=("save", doc.Name))
        except Exception as exc:
            _trouble("the working line: %s" % exc)  # no-tr

    def slotFinishSaveDocument(self, doc, _path):
        _end(_find("save", doc.Name))

    def slotBeforeRecomputeDocument(self, doc):
        if in_pieces.unfinished(doc) and in_pieces.going():
            return  # (a few steps of many: the words are "Finishing the sketch: 8 of 40 steps")
        try:
            _begin(tr("Rebuilding the design"), quiet_name=True, loose=("rebuild", doc.Name))
        except Exception as exc:
            _trouble("the working line: %s" % exc)  # no-tr

    def slotRecomputedObject(self, obj):
        job = _jobs[-1] if _jobs else None
        if job is None or not isinstance(job["loose"], tuple) or job["loose"][0] != "rebuild":
            return
        try:
            _step_done(job, obj)
        except Exception as exc:
            _trouble("the working line: %s" % exc)  # no-tr

    def slotRecomputedDocument(self, doc):
        _end(_find("rebuild", doc.Name))


def _step_done(job, obj):
    job["done"] += 1
    job.setdefault("names", set()).add(obj.Name)
    plan = job["plan"]
    if plan is None:
        if time.monotonic() - job["since"] < PLAN_S:
            return
        plan = job["plan"] = _plan(obj.Document, job["names"])
    else:
        plan.pop(obj.Name, None)
    if not plan:
        job["detail"] = ""
    else:
        name = next(iter(plan))
        coming = obj.Document.getObject(name)
        total = max(job["done"] + len(plan), job["done"] + 1)
        number = job["done"] + 1
        if coming is not None:
            job["detail"] = tr("step {number} of {total}, {name}", number=number, total=total, name=coming.Label)
        else:
            job["detail"] = tr("step {number} of {total}", number=number, total=total)
    _changed(point=True)


def _plan(doc, done):
    """{name: None} of the steps this rebuild still has to do, in FreeCAD's order: what is marked as
    changed and all that uses it (Document::recompute). done: the names it has worked out."""
    import FreeCAD as App

    found, look = set(), [o for o in doc.Objects if "Touched" in o.State]
    for name in done:
        obj = doc.getObject(name)
        look.extend(obj.InList if obj is not None else ())
    while look:
        obj = look.pop()
        if obj.Name in found or obj.Document is not doc:
            continue
        found.add(obj.Name)
        look.extend(obj.InList)
    found -= done
    order = [o.Name for o in App.getDependentObjects(doc.Objects, 1) if o.Document is doc]  # (1: DepSort)
    return dict.fromkeys(name for name in order if name in found)


def _progressed(value):
    """FreeCAD's own progress bar moved (at most ten times a second, during its C++ work too)."""
    try:
        bar = _state["sequencer"]
        job = _jobs[-1] if _jobs else None
        if job is None or job["plan"] is not None or job["loose"] == "ai":
            return
        kind = job["loose"][0] if isinstance(job["loose"], tuple) else ""
        if kind == "rebuild":
            return
        part = 100.0 * value / bar.maximum() if value >= 0 and bar.maximum() > 0 else None
        job["detail"] = "%d %%" % part if part is not None else ""
        if kind == "open":  # (at the end of the bar the design is still not on the screen for a while)
            job["detail"] = tr("reading the file, {percent} %", percent=int(part)) if part is not None else SHOWING
            job["then"], job["said"] = SHOWING if (part or 0) > 90 else "", time.monotonic()
        _changed(point=True)
    except Exception as exc:
        _trouble("the working line: %s" % exc)  # no-tr


def _ai_call(event, call):
    """An AI's call, from its first moment: the line in the window comes only at its first safe
    point, and a call that is one long calculation has none."""
    if event == "begin":
        tool = call.get("tool")
        text = tr("AI: working on {tool}", tool=tool) if tool else tr("AI: working on a call")
        _begin(text, loose="ai", since=call["started"])
    elif event == "end":
        _end(next((job for job in _jobs if job["loose"] == "ai"), None))


def ai_line(status):
    """alive.py: the AI's line says `status` now."""
    from .ai import progress

    job = next((job for job in _jobs if job["loose"] == "ai"), None)
    if job is not None:
        job["detail"] = progress.doing_words(status.get("what"), status.get("done"), status.get("total"))
        if status.get("stopping"):
            tool = status.get("tool")
            job["text"] = tr("AI: stopping {tool}", tool=tool) if tool else tr("AI: stopping a call")
    alive()
    _changed()


# -- on and off --------------------------------------------------------------------------------------
def wanted():
    """Preferences; never in a GUI test that does not ask for it."""
    asked = os.environ.get(ASK)
    if asked is not None:
        return asked == "1"
    if os.environ.get("FISSION180_SCENARIO_FILE") or os.environ.get("FISSION180_AI_WORKER"):
        return False
    import FreeCAD as App

    return App.ParamGet(GROUP).GetBool(KEY, True)


def install():
    """Fission 180's window is up (shell.enable), or the setting changed."""
    import FreeCAD as App

    if not wanted():
        uninstall()
        return
    if _state["on"] or not App.GuiUp:
        return
    from .ai import progress
    from .compat import QtCore, QtWidgets

    import FreeCADGui as Gui

    global _main
    _main = threading.get_ident()
    _state["on"] = True
    # (Wayland lets no program say where its window goes, nor tells which one is in front)
    _state["own"] = _platform() in ("windows", "xcb") and _python() is not None
    _state["starts"] = 0
    timer = _state["timer"] = QtCore.QTimer()
    timer.setInterval(BEAT_MS)
    timer.timeout.connect(_tick)
    timer.start()
    _state["observer"] = _Watch()
    App.addDocumentObserver(_state["observer"])
    progress.add_listener(_ai_call)
    bar = _state["sequencer"] = Gui.getMainWindow().statusBar().findChild(QtWidgets.QProgressBar)
    if bar is not None:
        bar.valueChanged.connect(_progressed)
    _look_round()
    QtCore.QTimer.singleShot(START_MS, _start_later)


def _start_later():
    if _state["on"]:
        _start_now()


def uninstall():
    if not _state["on"]:
        return
    import FreeCAD as App

    from .ai import progress

    _state["on"] = False
    del _jobs[:], _asides[:]
    for step_ in (
        _state["timer"].stop,
        lambda: App.removeDocumentObserver(_state["observer"]),
        lambda: progress.remove_listener(_ai_call),
        lambda: _state["sequencer"] is not None and _state["sequencer"].valueChanged.disconnect(_progressed),
        _hide_bar,
        _stop,
    ):
        try:
            step_()
        except Exception as exc:
            log("the working line, off: %s" % exc)
    _state["timer"] = _state["observer"] = _state["sequencer"] = None
