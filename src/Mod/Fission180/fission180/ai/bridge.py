# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI bridge inside Fission 180 (brief home-cloud-ai.md section 4.3, milestone M3).

When Preferences > AI > "Allow AI apps to control Fission 180" is on (off by default), Fission 180
listens on 127.0.0.1 only, at a random port, and writes <user data>/Fission180/ai/bridge.json
with that port and a random key (bridge_core.py). The MCP server an AI app starts
(fission180_mcp.py) sends each tool call there.

A call arrives on the server's thread and waits; the work happens on Fission 180's own (GUI)
thread, where FreeCAD may be touched: a timer takes the calls one by one and hands each to
the executor (fission180/ai/executor.py, the same one the headless backend uses) with the GUI
host below. Every call that changes the design is one Undo step ("AI: Extrude 10 mm"), built
with the same code as the golden models and the dialogs (fission180/ai/ops, fission180/ai/actions).
The tools themselves are listed in the catalogue (fission180/ai/catalog). Safety:
  * the first call of a session asks the person in Fission 180: Allow / Deny (a question
    unanswered for ASK_WAIT counts as Deny: no call waits for ever);
  * while a command's dialog is open, a tool runs in a sketch (Line, Trim...) or a question
    waits, changing calls answer "Fission 180 is busy"; a sketch open for editing with
    nothing running is not busy: the sketch tools work in it, any other change finishes it
    first, as clicking that command does (bridge_core.busy_decision, Luca 2026-12-15);
  * a file that is there already is replaced only when the call says overwrite, else it is
    refused (until 0.1.0-beta.4.5.3 the person was asked: an unattended run waited all night,
    the 2026-12-20 report); there is no "run any code" tool;
  * every call is listed in the AI activity panel (with Undo and Stop).
A call stuck in work on the window alone (progress.window_work: turning the 3D view, taking
its picture, which takes well under a second) for progress.WINDOW_LIMIT seconds is answered at
once from this thread ("the window got stuck"), and so is every call after it while it stays
stuck; the crash log gets every thread's stack (crashlog.note, crashlog.watch). Luca,
2026-11-23: an AI screenshot froze Fission 180 for good and the AI app waited 15 minutes.
"""

import base64
import http.server
import json
import os
import queue
import tempfile
import threading
import time

import FreeCAD as App
import FreeCADGui as Gui

from .. import commands, crashlog, log, warn
from ..compat import QtCore, QtWidgets
from . import bridge_core, leash, progress
from ..i18n import tr
from ..i18n_qt import menu_text

# no-tr: begin (what an AI is answered stays English)

# The tool catalogue and the executor (and GuiHost, made on them) are imported when the bridge
# starts or the first call comes (_load), not with this module: ai_ui imports this module at
# every start, with AI control off by default, and the catalogue is 20+ modules.
catalog = executor = recorder = window_safe = None


def _load():
    """The catalogue and the executor, imported once (on Fission 180's own thread: start(),
    call(), host(); never first on the bridge's thread, which runs only after start())."""
    global catalog, executor, recorder, window_safe
    if executor is None:
        from . import catalog as _catalog
        from . import executor as _executor

        from . import recorder as _recorder
        from . import window_safe as _window_safe

        catalog, executor, recorder, window_safe = _catalog, _executor, _recorder, _window_safe
        leash.test_tools()


def __getattr__(name):
    # bridge.GuiHost (tests and the docs runner make their own): made on first use (PEP 562)
    if name == "GuiHost":
        return _gui_host_class()
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


OPTION = ("User parameter:BaseApp/Preferences/Mod/Fission180/AI", "AllowControl")
WAIT = 115.0  # seconds a call waits for Fission 180 (the MCP server waits 120)
LOOK_EVERY = 0.25  # seconds between two looks of a waiting call at whether its work is stuck
ASK = None  # tests: function(title, text) -> True / False (None: unanswered) instead of asking
ASK_WAIT = 300.0  # seconds a question waits for the person; unanswered counts as Deny
_state = {
    "server": None,
    "thread": None,
    "key": None,
    "file": None,
    "timer": None,
    "jobs": queue.Queue(),
    "consent": None,  # None: not asked this session; True / False: the person's answer
    "running": False,  # a call is being worked on (the questions open nested event loops)
    "current": None,  # (tool, time.time() it started, call_id) of the call being worked on
    "queued": {},  # call_id -> job while it waits (a /stop of a call not started yet drops it)
    "serial": 0,
    "activity": [],  # (time, tool, text, is_error)
    "last_used": None,
    "listeners": [],  # functions called after every call (the activity panel, Home)
    "notes": [],  # lines from the bridge's thread, logged when the window's thread runs again
    "stuck": set(),  # call ids answered as stuck (each one recorded once)
}


# -- on / off ----------------------------------------------------------------------------
def allowed():
    path, name = OPTION
    return App.ParamGet(path).GetBool(name, False)


def set_allowed(on):
    path, name = OPTION
    App.ParamGet(path).SetBool(name, bool(on))
    apply()


def running():
    return _state["server"] is not None


def apply():
    """Start or stop the bridge as the option says (Preferences, start-up, Stop)."""
    try:
        if allowed():
            start()
        else:
            stop()
    except Exception as exc:
        warn("AI bridge: %s" % exc)


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "Fission180"

    def log_message(self, *_args):
        pass  # (http.server prints every request to stderr; the activity panel lists them)

    def _send(self, status, answer):
        data = bridge_core.encode_result(answer)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            self._send(404, bridge_core.error_result("not found"))
        except Exception:
            pass

    def do_POST(self):
        try:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            status, reason = bridge_core.check_request(
                "POST",
                self.path,
                self.headers.get(bridge_core.KEY_HEADER),
                _state["key"],
                self.headers.get("Origin"),
                length,
            )
            if status != 200:
                self._send(status, bridge_core.error_result(reason))
                return
            path = self.path.split("?", 1)[0]
            body = self.rfile.read(length)
            if path == bridge_core.STATUS_PATH:
                self._send_json(200, _status())  # (this thread: never behind the call)
                return
            if path == bridge_core.STOP_PATH:
                try:
                    call_id, why = bridge_core.decode_stop(body)
                except bridge_core.BridgeError as exc:
                    self._send(400, bridge_core.error_result(str(exc)))
                    return
                self._send_json(200, _stop(call_id, why))
                return
            try:
                tool, args, call_id = bridge_core.decode_call(body)
            except bridge_core.BridgeError as exc:
                self._send(400, bridge_core.error_result(str(exc)))
                return
            live = progress.current()
            if progress.stuck(live):  # (the window is stuck: waiting only adds to the wait)
                self._send(
                    200,
                    bridge_core.error_result(
                        bridge_core.stuck_busy_text(tool, live["tool"], live["window_seconds"])
                    ),
                )
                return
            current = _state["current"]
            if current is not None and time.time() - current[1] > bridge_core.BUSY_AFTER:
                # (one call at a time on the window's thread: a long one is not queued behind)
                live = progress.current() or {}
                doing = progress.doing_words(live.get("what"), live.get("done"), live.get("total"))
                self._send(
                    200,
                    bridge_core.error_result(
                        bridge_core.busy_text(tool, current[0], time.time() - current[1], doing)
                    ),
                )
                return
            with _LOCK:
                _state["serial"] += 1
                call_id = call_id or "bridge-%d" % _state["serial"]
            job = {
                "tool": tool,
                "args": args,
                "call_id": call_id,
                "done": threading.Event(),
                "answer": None,
                "state": "queued",  # -> running -> done, or -> dropped (nobody waits any more)
                "lock": threading.Lock(),
            }
            with _LOCK:
                _state["queued"][call_id] = job
            _state["jobs"].put(job)
            waited = _await(job, call_id)
            if isinstance(waited, dict):  # (stuck in its window work: answered now)
                self._send(200, waited)
                return
            if not waited:
                with job["lock"]:
                    dropped = job["state"] == "queued"
                    if dropped:
                        job["state"] = "dropped"
                with _LOCK:
                    _state["queued"].pop(call_id, None)
                if dropped:  # (never started: it is not run later, when nobody waits for it)
                    current = _state["current"]  # (no log here: not the window's thread)
                    self._send(
                        200,
                        bridge_core.error_result(
                            bridge_core.dropped_text(
                                tool,
                                current[0] if current else "",
                                time.time() - current[1] if current else 0,
                            )
                        ),
                    )
                    return
                job["late"] = True
                text = (
                    "Fission 180 is still working on %s (or waiting for the person to answer a "
                    "question in Fission 180). Check Fission 180 before trying again." % tool
                )
                if catalog.is_read_only(tool):
                    # (its answer is lost: working on only keeps the window busy for nothing)
                    if progress.request_stop(
                        "nobody waits for its answer any more", call_id, only_read_only=True
                    ):
                        text += " It stops at its next safe point: nobody waits for it."
                else:  # (honest: it may still happen)
                    text += (
                        " The change may or may not be applied when it finishes: inspect the "
                        "design (get_design, get_timeline) before repeating it."
                    )
                self._send(200, bridge_core.error_result(text))
                return
            self._send(200, job["answer"])
        except Exception:
            pass  # (the connection went away: nothing to answer)

    def _send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


_LOCK = threading.Lock()


def _await(job, call_id):
    """The bridge's thread waits for `job` (the window's thread does it): True when it is done,
    False after WAIT seconds, or at once the answer to send (a dict) when its work got stuck
    on the window (progress.stuck: in window_work for WINDOW_LIMIT seconds)."""
    end = time.monotonic() + WAIT
    while True:
        left = end - time.monotonic()
        if job["done"].wait(max(0.0, min(LOOK_EVERY, left))):
            return True
        try:
            live = progress.current()
            if live is not None and live.get("call_id") == call_id and progress.stuck(live):
                return _stuck(job, live)
        except Exception:
            pass  # (only a look: waiting goes on)
        if left <= 0:
            return False


def _stuck(job, live):
    """The answer for a call stuck in its window work. On the bridge's thread (the window's
    thread is the stuck one, and FreeCAD's Report view must not be written from here): the
    crash log gets a line and every thread's stack, the recent messages a line, and the
    Report view the same line once the window's thread runs again (_pump). A read-only call
    is asked to stop at its next safe point (nobody waits for it any more)."""
    tool = job["tool"]
    seconds = live.get("window_seconds") or 0
    job["late"] = True
    text = "AI bridge: %s stuck in the window (%s) for %.0f s; the AI app was told at once" % (
        tool,
        live.get("window") or "window work",
        seconds,
    )
    call_id = live.get("call_id")
    with _LOCK:
        first = call_id not in _state["stuck"]
        if len(_state["stuck"]) > 100:
            _state["stuck"].clear()  # (calls of long ago)
        _state["stuck"].add(call_id)
        if first:
            _state["notes"].append(text)
    if first:
        crashlog.note(text + "; the stack of every thread follows", stacks=True)
        crashlog.watch(None)  # (its own dump would only repeat these stacks)
        progress.request_stop(
            "stuck in the window; the AI app was told", call_id, only_read_only=True
        )
    return bridge_core.error_result(bridge_core.stuck_text(tool, live.get("window"), seconds))


def _watch_window(kind, call):
    """progress listener (the window's thread): while a call works the window alone, the crash
    log is set to get every thread's stack if that work still goes on a moment after
    WINDOW_LIMIT, even a hang inside a graphics driver that keeps all Python code (this
    bridge's thread too) from running; once it ends late, the Report view says so."""
    try:
        if kind == "window":
            crashlog.watch(progress.WINDOW_LIMIT + 2.0)
        elif kind == "window_end":
            crashlog.watch(None)
            took = call.get("window_took") or 0.0
            if took >= progress.WINDOW_LIMIT:
                text = "AI: %s: its window work took %.0f s (stuck); see the crash log" % (
                    call.get("tool"),
                    took,
                )
                warn(text)
                crashlog.note(text)
    except Exception as exc:
        warn("AI bridge: %s" % exc)


progress.add_listener(_watch_window)


def _status():
    """The /status answer: what the call running now is doing (the bridge's own thread)."""
    live = progress.current()
    return bridge_core.status_answer(live, progress.line(live))


def _stop(call_id, why):
    """The AI app cancelled the call `call_id` (fission180_mcp.py: notifications/cancelled).
    Not started yet: it is not run. Running and read-only: it stops at its next safe point.
    Running and changing the design: the same, and its change is taken back (until 2026-12-22 it
    was left to finish; a call of 40 minutes was too). Inside one long calculation this thread
    does not even run: the nurse ends it (window_safe.py). The bridge's own thread."""
    with _LOCK:
        job = _state["queued"].pop(call_id, None)
    if job is not None:
        with job["lock"]:
            if job["state"] == "queued":
                job["state"] = "dropped"
                _answer(job, bridge_core.error_result("Not done: %s before it started." % why))
                return {"stopped": True, "running": False}
    live = progress.current()
    if live is None or live.get("call_id") != call_id:
        return {"stopped": False, "running": False}
    stopped = progress.request_stop(why, call_id)
    return {"stopped": bool(stopped), "running": True, "read_only": bool(live.get("read_only"))}


def _ignore_broken_pipes():
    """Linux / macOS: writing an answer to a connection the AI app already closed sends
    SIGPIPE, which ends a program that does not ignore it, and FreeCAD's embedded Python
    does not (ordinary Python does): Fission 180 was killed, unsaved work and all. Ignored, the
    write fails with an error the handler catches."""
    try:
        import signal

        if hasattr(signal, "SIGPIPE"):
            signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    except (ValueError, OSError) as exc:  # (not the main thread)
        warn("AI bridge: %s" % exc)


def start():
    if running():
        return
    _load()  # (here, on the window's thread: the bridge's thread uses the catalogue)
    _ignore_broken_pipes()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    _state["key"] = bridge_core.make_key()
    _state["server"] = server
    _state["thread"] = threading.Thread(
        target=server.serve_forever, name="Fission180AIBridge", daemon=True
    )
    _state["thread"].start()
    _state["file"] = bridge_core.bridge_path(App.getUserAppDataDir())
    _write_file()
    if _state["timer"] is None:
        _state["timer"] = QtCore.QTimer()
        _state["timer"].setInterval(50)
        _state["timer"].timeout.connect(_pump)
    _state["timer"].start()
    log("AI bridge on (127.0.0.1, port %d)" % server.server_address[1])


def _write_file():
    """bridge.json: where the MCP server finds this program, and its journal once there is one."""
    from . import recorder

    port = _state["server"].server_address[1]
    session = recorder.folder() or ""
    bridge_core.write_bridge_file(
        _state["file"], bridge_core.bridge_info(port, _state["key"], session=session)
    )
    _state["told_session"] = session


def took_over(consent):
    """This window goes on for one that was ended (window_safe.come_back): what the person had
    allowed there is allowed here."""
    if consent:
        _state["consent"] = True
    if running():
        _write_file()


def stop():
    if not running():
        return
    server = _state["server"]
    _state["server"] = None
    try:
        server.shutdown()
        server.server_close()
    except Exception as exc:
        warn("AI bridge: %s" % exc)
    bridge_core.remove_bridge_file(_state["file"], os.getpid())
    while True:  # calls still waiting: answered, not left hanging
        try:
            job = _state["jobs"].get_nowait()
        except queue.Empty:
            break
        _answer(job, bridge_core.error_result(bridge_core.NOT_RUNNING))
    _state["consent"] = None
    log("AI bridge off")


# -- the GUI thread -----------------------------------------------------------------------
def _answer(job, answer):
    job["answer"] = answer
    job["done"].set()


def _flush_notes():
    """What the bridge's thread noted while the window's thread was stuck, in the Report view."""
    try:
        with _LOCK:
            notes, _state["notes"] = _state["notes"], []
        for text in notes:
            warn(text)
    except Exception:
        pass  # (never one up into Qt's timer)


def computing():
    """True while a design is computed or read. FreeCAD lets timers run in the middle of that (its progress bar), and
    a call that closed or changed the design there ended the program, or left steps computed half: a call waits."""
    try:
        return any(d.Recomputing or d.Restoring for d in App.listDocuments().values())
    except Exception:
        return False


def _pump():
    """Takes the waiting calls one by one (on Fission 180's own thread)."""
    if _state["notes"]:
        _flush_notes()
    if _state["running"]:
        return  # (a question of this call is open: its own event loop calls the timer)
    if os.environ.get("FISSION180_AI_RESTORE"):
        return  # (window_safe.come_back first: the designs, and that the person allowed this AI)
    if computing():
        return
    while True:
        try:
            job = _state["jobs"].get_nowait()
        except queue.Empty:
            return
        lock = job.get("lock")
        if lock is None:
            break
        with lock:
            if job.get("state", "queued") == "queued":
                job["state"] = "running"
                break
        log("AI bridge: %s not run: the AI app stopped waiting for it" % job["tool"])
    with _LOCK:
        _state["queued"].pop(job.get("call_id"), None)
    _state["running"] = True
    _state["current"] = (job["tool"], time.time(), job.get("call_id"))
    try:
        answer = call(job["tool"], job["args"], call_id=job.get("call_id"))
    except BaseException as exc:  # (never one up into Qt's timer; executor.run answers a stop)
        warn("AI bridge: %s: %s" % (job["tool"], exc))
        answer = bridge_core.error_result("Fission 180 could not do %s: %s" % (job["tool"], exc))
    finally:
        _state["running"] = False
        _state["current"] = None
    job["state"] = "done"
    _answer(job, answer)


# no-tr: end
def ask(title, text, wait=None):
    """A yes / no question to the person in Fission 180: True = yes, False = no, None = nobody
    answered within `wait` seconds (ASK_WAIT), which counts as no. An AI run nobody watches
    must not wait for ever: in the 2026-12-20 report a question waited all night and Fission
    180 refused every other call meanwhile."""
    if ASK is not None:
        got = ASK(title, text)
        return None if got is None else bool(got)
    wait = ASK_WAIT if wait is None else float(wait)
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setObjectName("Fission180AIQuestion")
    box.setWindowTitle(title)
    box.setText(text)
    box.setInformativeText(tr("Not answered within {time}: Deny.", time=bridge_core.duration_words(wait)))
    yes = box.addButton(tr("Allow"), QtWidgets.QMessageBox.AcceptRole)
    no = box.addButton(tr("Deny"), QtWidgets.QMessageBox.RejectRole)
    yes.setObjectName("Fission180AIAllow")
    no.setObjectName("Fission180AIDeny")
    box.setDefaultButton(no)
    unanswered = []

    def give_up():
        unanswered.append(True)
        box.reject()

    timer = QtCore.QTimer(box)
    timer.setSingleShot(True)
    timer.timeout.connect(give_up)
    timer.start(int(wait * 1000))
    box.exec_()
    timer.stop()
    if unanswered:
        log("AI bridge: nobody answered %r within %d s: taken as Deny" % (title, wait))
        return None
    return box.clickedButton() is yes


# no-tr: begin (an AI's answers)
SKETCH_PANEL = "SketcherGui::TaskSketcherMessages"  # only in FreeCAD's sketch edit panel
SKETCH_TOOL_PANEL = "SketcherGui::TaskSketcherTool"  # shown only while a tool with values runs


def _busy_facts():
    """What is open in the window, for bridge_core.busy_decision (its docstring lists the
    facts). Never raises: a fact that cannot be read keeps its default, and a task dialog
    that cannot be told apart counts as a command's."""
    facts = {"modal": False, "dialog": "", "edit": "", "sketch": "", "sketch_tool": ""}
    try:
        facts["modal"] = QtWidgets.QApplication.activeModalWidget() is not None
    except Exception:
        pass
    widgets = []
    try:
        if Gui.Control.activeDialog():
            facts["dialog"] = "command"
            dialog = Gui.Control.activeTaskDialog()
            widgets = [w for w in (dialog.getDialogContent() if dialog is not None else []) if w]
            if any(w.metaObject().className() == SKETCH_PANEL for w in widgets):
                facts["dialog"] = "sketch"  # FreeCAD's sketch edit panel (the SKETCH PALETTE's)
    except Exception:
        pass
    sketch = None
    try:
        active = Gui.ActiveDocument
        gdocs = [active] + [Gui.getDocument(n) for n in App.listDocuments()]
        for gdoc in gdocs:
            edit = gdoc.getInEdit() if gdoc is not None else None
            if edit is None:
                continue
            obj = getattr(edit, "Object", None)
            if obj is None or obj.TypeId != "Sketcher::SketchObject":
                facts["edit"] = "other"
                break
            sketch = obj
            facts.update(
                edit="sketch",
                sketch=obj.Label,
                sketch_design=obj.Document.Label,
                sketch_here=obj.Document is App.ActiveDocument,
            )
            break
    except Exception:
        pass  # (an open task dialog still blocks: dialog "command", or "sketch" with no edit)
    if sketch is not None:
        facts["sketch_tool"] = _sketch_tool(sketch, widgets)
    return facts


def _sketch_tool(sketch, widgets):
    """What runs inside the open sketch, in words ("" when nothing does): Fission 180's own
    tool (Trim, Fillet, Offset...), its Line, a dimension's value box, FreeCAD's own pick
    tools with a Done panel (Project...), a command waiting for curves, FreeCAD's own drawing
    tool (its tool panel shows, or its pointer is on the 3D view: sketch_mode.tool_running)."""
    from .. import sketch_mode

    session = None
    try:
        session = sketch_mode.current()
        if session is not None and (session.closed or session.sketch is not sketch):
            session = None
        if session is not None:
            tool = getattr(session, "tool", None)
            if tool is not None and getattr(tool, "active", False):
                return getattr(tool, "title", "") or "a sketch tool"
            if session.line.active:
                return "Line"
            if session.editor is not None:
                return "Sketch Dimension"
    except Exception:
        pass
    try:
        from .. import sketch_pick_ui, sketch_tools_ui

        watched = sketch_tools_ui.watched_tool()
        if watched is not None:
            return watched.title
        waiter = sketch_pick_ui.waiting()
        if waiter is not None:
            return waiter.title
    except Exception:
        pass
    freecad = False
    try:
        for widget in widgets:
            if widget.metaObject().className() == SKETCH_TOOL_PANEL and not widget.isHidden():
                freecad = True
    except Exception:
        pass
    try:
        if not freecad and session is not None:
            freecad = bool(session.drawing_cursor())
    except Exception:
        pass
    return _freecad_tool_words() if freecad else ""


def _freecad_tool_words():
    """FreeCAD's own sketch tool that runs, in words: "a sketch tool (Rectangle)" by the
    command last run through Fission 180 (ribbon, key, marking menu), else "a sketch tool"."""
    try:
        from .. import recent

        name = recent.running_tool()
        if name:
            text = menu_text(name, Gui.Command.get(name).getInfo().get("menuText", ""))
            text = text.replace("&", "").strip()
            if text:
                return "a sketch tool (%s)" % text
    except Exception:
        pass
    return "a sketch tool"


def _busy(tool=None):
    """(why `tool` cannot run now or "", True when the open sketch must be finished first):
    bridge_core.busy_decision on what is open in the window. tool None: may the window be
    taken elsewhere (show_workspace)."""
    try:
        return bridge_core.busy_decision(tool, _busy_facts())
    except Exception as exc:  # (never one up into the call: the facts are read defensively)
        log("AI bridge: busy check: %s" % exc)
        return "", False


def _finish_sketch():
    """Finish the sketch open for editing before a call that changes something outside it,
    as Finish Sketch does (sketch_mode.finish_sketch: nothing runs in it, the busy check made
    sure). ("", its name) when it closed; (the refusal, "") when it is still open."""
    from .. import sketch_mode

    label = ""
    try:
        sketch = sketch_mode.editing_sketch()
        label = sketch.Label if sketch is not None else ""
        sketch_mode.finish_sketch()
    except Exception as exc:
        log("AI bridge: finishing the sketch %s: %s" % (label, exc))
    try:
        still = sketch_mode.editing_sketch() is not None or bool(Gui.Control.activeDialog())
    except Exception:
        still = True
    if still:
        log("AI bridge: the sketch %s could not be finished" % label)
        return bridge_core.SKETCH_NOT_FINISHED % (label or "?"), ""
    log("AI bridge: the sketch %s was finished for the call" % label)
    return "", label or "?"


def call(tool, args, from_chat=False, call_id=None):
    """One tool call: a result dict (bridge_core.result). from_chat: from Fission 180's own chat
    panel, where the person is the one asking (no "Allow this AI app?" question). call_id: the
    AI app's id for it (a cancel names it). A call that comes while another one runs (from a
    question box's own loop) is refused: one call at a time."""
    if progress.working():
        live = progress.current() or {}
        return bridge_core.error_result(
            bridge_core.busy_text(
                tool,
                live.get("tool", "another call"),
                live.get("seconds", 0),
                progress.doing_words(live.get("what"), live.get("done"), live.get("total")),
            )
        )
    _load()
    _read, problems = catalog.spellings.check(tool, args, catalog.validate)  # ("Top" is XY)
    if problems:
        return bridge_core.error_result("Not done: " + "; ".join(problems) + ".")
    # no-tr: end
    if not from_chat and _state["consent"] is None:
        answer = ask(
            tr("AI control"),
            tr("An AI app wants to control Fission 180 (build, change and save designs). Every step "
            "it makes can be undone and is listed in the AI activity panel.\n\nAllow it for "
            "this session?"),
        )
        # no-tr: begin (an AI's answers)
        if answer is None:  # (nobody there: asked again at the next call)
            return _record(
                tool,
                bridge_core.error_result(
                    "Nobody answered in Fission 180 whether an AI app may control it (asked "
                    "for %s): a person at Fission 180 has to allow it first."
                    % bridge_core.duration_words(ASK_WAIT)
                ),
            )
        _state["consent"] = answer
        log("AI bridge: the person %s AI control" % ("allowed" if _state["consent"] else "denied"))
    if not from_chat and not _state["consent"]:
        return _record(
            tool,
            bridge_core.error_result(
                "The person using Fission 180 did not allow AI control in this session."
            ),
        )
    entry = catalog.tool(tool)
    finished = ""
    if entry["changes_design"] or entry.get("writes_files"):
        # (Luca, 2026-12-15) A sketch open for editing does not block: the sketch tools work
        # in it; another change finishes it first, as clicking that command does. A command's
        # dialog, a tool running in the sketch or a question does block.
        reason, finish = _busy(tool)
        if not reason and finish:
            reason, finished = _finish_sketch()
        if reason:
            return _record(tool, bridge_core.error_result(reason))
    window_safe.before(tool, call_id, _state["consent"])
    if running() and _state.get("told_session") != (recorder.folder() or ""):
        _write_file()
    try:
        answer = recorder.run(tool, args, host(), call_id)
    finally:
        window_safe.after()
    if finished:
        answer = bridge_core.with_note(answer, bridge_core.SKETCH_FINISHED % finished)
    return _record(tool, answer)


class _GuiHost:
    """The executor's host inside the Fission 180 window: the 3D view's active body, the
    questions to the person, Fission 180's own saving (version history) and screenshots.
    GuiHost is this on executor.Host (_gui_host_class), made once the executor is loaded."""

    gui = True

    def find_body(self, doc):
        from .. import bodies

        if doc is App.ActiveDocument:
            return commands.find_body()
        return bodies.find_body(doc)

    def ensure_body(self, doc):
        if doc is not App.ActiveDocument:
            App.setActiveDocument(doc.Name)
        return commands.ensure_body()

    def set_active_body(self, body):
        from .. import components

        try:
            components.activate_body(body)
        except Exception as exc:
            warn("AI bridge: %s" % exc)

    def confirm_overwrite(self, path):
        # (never a question: one waited all night for the person in the 2026-12-20 report,
        # and Fission 180 refused every other call meanwhile; the call says overwrite)
        return False

    def refuse_overwrite_text(self, path):
        if isinstance(path, (list, tuple)):
            return "%s already exist: give overwrite true to replace them, or pick other paths." % (
                ", ".join(path)
            )
        return "%s already exists: give overwrite true to replace it, or pick another path." % (
            path
        )

    def save(self, doc, path=None):
        from .. import versions_ui

        if not path:
            why = versions_ui.must_ask(doc)
            if why:
                raise executor.UserError(
                    "%s was not saved: %s. Save it under another path." % (doc.Label, why)
                )
            saved = versions_ui._save_version(doc.Name, tr("Saved by an AI app"))
        else:
            saved = versions_ui._first_save(doc.Name, path, save_as=bool(doc.FileName))
        if not saved:
            raise executor.UserError(
                "The design was not saved (Fission 180's window says why). It is still open."
            )
        return path or doc.FileName

    def open_design(self, path):
        from .. import versions_ui

        doc = versions_ui.open_design(path)
        if doc is None:
            raise executor.UserError("The design %s could not be opened." % path)
        return doc

    def new_document(self, name):
        doc = App.newDocument(executor._doc_name(name))
        doc.Label = name
        return doc

    def ready(self, doc):
        pass  # (documents of the window have undo on)

    def show_document(self, doc):
        App.setActiveDocument(doc.Name)
        try:
            gdoc = Gui.getDocument(doc.Name)
            area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
            for window in area.subWindowList() if area is not None else []:
                if window.windowTitle().split(" : ")[0].rstrip("*") in (doc.Label, doc.Name):
                    area.setActiveSubWindow(window)
                    break
            if gdoc is not None:
                Gui.ActiveDocument = gdoc
        except Exception as exc:
            warn("AI bridge: %s" % exc)

    def busy(self):
        """Why the window cannot be taken elsewhere now (show_workspace, show_study_results),
        or "": a command's dialog, a tool running in a sketch, a question. A sketch open
        with nothing running is not busy: their workspace code finishes it, as the
        workspace menu does."""
        return _busy()[0]

    def ask(self, title, text):
        return ask(title, text)

    def view(self, doc):
        gui_doc = Gui.getDocument(doc.Name) if doc is not None else None
        view = gui_doc.ActiveView if gui_doc is not None else None
        return view if view is not None and hasattr(view, "saveImage") else None

    def selection(self, doc):
        from . import geometry_facts

        rows = []
        for sel in Gui.Selection.getSelectionEx(doc.Name):
            obj = sel.Object
            row = {"object": obj.Name, "label": obj.Label, "elements": []}
            subs = [n.split(".")[-1] for n in sel.SubElementNames if n]
            row["elements"] = subs
            try:
                shape = obj.Shape
                for element, prefix in (("faces", "Face"), ("edges", "Edge")):
                    wanted = {n for n in subs if n.startswith(prefix)}
                    if wanted:
                        refs = geometry_facts.stable_refs(shape, element, wanted)
                        from .. import bodies

                        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
                        if body is not None:
                            geometry_facts.tie_to_body(refs, body.Name)
                        row.setdefault("refs", {}).update(refs)
            except Exception:
                pass
            rows.append(row)
        return rows

    def push_highlight(self, doc, marked):
        """Before render takes a picture from the window: the person's selection taken off
        (saveImage draws a selected body tinted, and never draws selected faces or edges,
        so selecting them marked nothing) and the marked faces and edges added to the 3D
        view in orange (_highlight_node). pop_highlight puts everything back."""
        saved = {"selection": [], "node": None, "root": None, "drawn": None}
        try:
            for sel in Gui.Selection.getSelectionEx(doc.Name, 0):
                names = sel.SubElementNames or ("",)
                saved["selection"] += [(sel.Object.Name, n) for n in names]
            Gui.Selection.clearSelection(doc.Name)
            Gui.Selection.clearPreselection()
        except Exception as exc:
            warn("AI render: %s" % exc)
        if marked and marked.get("source") is not None:
            saved["drawn"] = False
            try:
                view = self.view(doc)
                node = _highlight_node(doc, marked)
                if view is not None and node is not None:
                    root = view.getSceneGraph()
                    root.addChild(node)
                    saved.update(node=node, root=root, drawn=True)
            except Exception as exc:
                warn("AI render: the highlight could not be drawn: %s" % exc)
        return saved

    def pop_highlight(self, doc, saved):
        if not saved:
            return None
        try:
            if saved["node"] is not None:
                saved["root"].removeChild(saved["node"])
        except Exception as exc:
            warn("AI render: %s" % exc)
        try:
            Gui.Selection.clearSelection(doc.Name)
            for name, sub in saved["selection"]:
                Gui.Selection.addSelection(doc.Name, name, sub)
        except Exception as exc:
            warn("AI render: %s" % exc)
        return saved["drawn"]

    def screenshot(self, doc, width, height):
        """The picture of `doc`'s 3D view (base64 PNG). Only on the window's thread: Qt and
        OpenGL must never be touched from another one (on Windows that hangs or crashes)."""
        from .. import capture_ui

        if threading.current_thread() is not threading.main_thread():
            raise executor.UserError(
                "Fission 180 takes pictures of its 3D view only on its window's thread, and "
                "this call came from another one; nothing was done."
            )
        view = self.view(doc)
        if view is None:
            raise executor.UserError("There is no 3D view of %s to take a picture of." % doc.Label)
        handle, path = tempfile.mkstemp(suffix=".png", prefix="fission180-ai-")
        os.close(handle)
        try:
            with progress.window_work("taking the picture of the 3D view"):
                capture_ui.save(path, width, height, view=view)
            with open(path, "rb") as stream:
                return base64.b64encode(stream.read()).decode("ascii")
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


HIGHLIGHT_RGB = (1.0, 136 / 255.0, 0.0)  # render_core.HIGHLIGHT: the same orange


def _highlight_node(doc, marked):
    """A Coin node drawing the marked faces and edges of marked["source"] in orange where
    that solid is in the design. The faces are tessellated on the very shape the window
    shows, with a deflection no finer than its own, so OpenCASCADE hands back the window's
    triangles and the orange lies exactly on them (pulled forward a little: the window's
    faces are pushed back by their own polygon offset). An earlier step's solid, not shown,
    is drawn alone and its edges on top."""
    from pivy import coin

    from .. import bodies

    source = marked["source"]
    shape = source.Shape
    parent = source.getParentGeoFeatureGroup()
    place = parent.getGlobalPlacement() if parent is not None else App.Placement()
    shown = any(
        b is source or getattr(b, "Tip", None) is source
        for b in bodies.list_bodies(doc)
        if bodies.is_shown(b)
    )
    try:
        deviation = float(source.ViewObject.Deviation)
    except Exception:
        deviation = 0.5
    box = shape.BoundBox
    deflection = max((box.XLength + box.YLength + box.ZLength) / 300.0 * deviation * 1.5, 1e-3)
    root = coin.SoSeparator()
    root.setName("Fission180AIHighlight")
    points, indexes = [], []
    for name in sorted(marked["faces"]):
        verts, tris = shape.getElement(name).tessellate(deflection)
        start = len(points)
        points += [tuple(place.multVec(v)) for v in verts]
        for a, b, c in tris:
            indexes += [a + start, b + start, c + start, -1]
    if indexes:
        faces = coin.SoSeparator()
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*HIGHLIGHT_RGB)
        material.emissiveColor.setValue(*[0.35 * c for c in HIGHLIGHT_RGB])
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING  # (lit on both sides)
        offset = coin.SoPolygonOffset()
        offset.factor.setValue(-1.0)
        offset.units.setValue(-1.0)
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        faceset = coin.SoIndexedFaceSet()
        faceset.coordIndex.setValues(0, len(indexes), indexes)
        for child in (material, hints, offset, coords, faceset):
            faces.addChild(child)
        root.addChild(faces)
    lines, counts = [], []
    for name in sorted(marked["edges"]):
        verts = shape.getElement(name).discretize(Deflection=deflection / 1.5)
        lines += [tuple(place.multVec(v)) for v in verts]
        counts.append(len(verts))
    if counts:
        edges = coin.SoSeparator()
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*HIGHLIGHT_RGB)
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        style = coin.SoDrawStyle()
        style.lineWidth.setValue(4.0)
        for child in (material, model, style):
            edges.addChild(child)
        if not shown:
            depth = coin.SoDepthBuffer()
            depth.test.setValue(False)
            edges.addChild(depth)
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(lines), lines)
        lineset = coin.SoLineSet()
        lineset.numVertices.setValues(0, len(counts), counts)
        edges.addChild(coords)
        edges.addChild(lineset)
        root.addChild(edges)
    return root if (indexes or counts) else None


_HOST = []
_GUI_HOST = []


def _gui_host_class():
    """GuiHost: the methods above on the executor's Host (as `class GuiHost(executor.Host)`)."""
    if not _GUI_HOST:
        _load()
        cls = type(
            "GuiHost",
            (_GuiHost, executor.Host),
            {"__module__": __name__, "__doc__": _GuiHost.__doc__, "__qualname__": "GuiHost"},
        )
        _GUI_HOST.append(cls)
        globals()["GuiHost"] = cls
    return _GUI_HOST[0]


def host():
    if not _HOST:
        _HOST.append(_gui_host_class()())
    return _HOST[0]


def _record(tool, answer):
    stamp = time.time()
    _state["activity"].append((stamp, tool, answer["text"], answer["is_error"]))
    del _state["activity"][:-200]
    _state["last_used"] = stamp
    for listener in list(_state["listeners"]):
        try:
            listener()
        except Exception as exc:
            warn("AI bridge: %s" % exc)
    return answer


def activity():
    return list(_state["activity"])


def last_used():
    return _state["last_used"]


def add_listener(fn):
    if fn not in _state["listeners"]:
        _state["listeners"].append(fn)
