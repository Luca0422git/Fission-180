# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a long AI call says it is alive, and how it is stopped (wave 8, builder ai-speed; parity:
docs/fission180/parity/ai.md, "Wave 8: the AI works fast, and the window stays alive").

Every AI call runs on Fission 180's window thread (fission180/ai/bridge.py), so the window does
not answer while it runs. A long loop in a tool calls step() now and then; that is its *safe
point*:

    from fission180.ai import progress

    for i, face in enumerate(faces):
        progress.step("comparing faces", i, len(faces))   # cheap: about 0.1 microsecond
        ...                                               # (one face's work)

At a safe point Fission 180 may (at most every PUMP_EVERY seconds) let its window repaint and
show "AI: working on compare_to_reference (12 s): comparing faces 1,200 of 3,209" with a Stop
button (fission180/ai/alive.py does that; clicks elsewhere are refused and timers wait, so
nothing changes the design under the call). When the person pressed Stop, or the AI app
cancelled a read-only call, step() raises Stopped: let it go up (it is a BaseException, so
`except Exception` does not swallow it). The executor takes back the call's half-made change
and answers in words ("Stopped by the person in Fission 180 after 12 s; nothing was changed").

Rules for a tool that calls step():
  * call it where stopping is safe: between whole pieces of work, never inside a feature's
    execute() (a recompute: there it neither repaints nor stops, see set_guard);
  * a change made in the call goes in its one Undo step (Context.change / the step builder):
    a Stopped then takes all of it back;
  * one long OpenCASCADE call (a boolean, a defeaturing, isValid() of 3,000 faces) cannot be
    split: the window waits for it; call step() before and after it with what it is doing.
  * step(what) with no numbers is fine; done / total make the line say "12 of 40".

The MCP server an AI app starts reads the same line through the bridge (bridge_core
STATUS_PATH) and sends it as MCP progress notifications (fission180_mcp.py). Headless (the
command line, the MCP server's --headless mode) there is no window: step() only records the
line (and the headless MCP server sends it as a progress notification).

Pure Python (no FreeCAD, no Qt): the MCP server imports it too. Thread-safe where it says so.
"""

import contextlib
import threading
import time

from ..i18n import known_text, tfmt, tr

PUMP_EVERY = 0.1  # seconds between two looks at the window during a call (at most)
SHOW_AFTER = 0.4  # seconds a call runs before its working line shows (short calls never flash)
# Work on the window alone (turning the 3D view, taking its picture: window_work) takes well
# under a second (a 1024 x 768 picture: about 0.1 s). Past this it is stuck, and the AI app is
# answered at once instead of waiting (Luca, 2026-11-23: a screenshot froze Fission 180 for
# good and the AI app waited 15 minutes): bridge.py, fission180_mcp.py.
WINDOW_LIMIT = 15.0


# why a call is stopped, when Undo wants it out of its way (for_undo): the AI's own undo, and the
# person's Ctrl+Z in the window (alive.py)
UNDO_CALLED = "undo was called"  # no-tr: (told to an AI)
UNDO_PRESSED = "the person pressed Undo in Fission 180"  # no-tr


def for_undo(reason):
    """Is `reason` one of Undo's? Then nothing of the stopped call stays, also no finished step."""
    return str(reason) in (UNDO_CALLED, UNDO_PRESSED)


class Stopped(BaseException):
    """The call was asked to stop (the person's Stop, the AI app's cancel). A BaseException
    on purpose: the many `except Exception` of the tools' code must not swallow it."""

    def __init__(self, reason="stopped"):
        BaseException.__init__(self, reason)
        self.reason = reason


_lock = threading.Lock()
_state = {
    "call": None,  # the call running now (a dict, below), or None
    "depth": 0,  # begin() inside a call (a tool that runs other tools): one call
    "pump": None,  # function(call) -> None: lets the window live (alive.py), or None
    "guard": None,  # function() -> True when now is no safe point (inside a recompute)
    "listeners": [],  # functions(event, call) for "begin" / "end"
    "next_id": 0,
}


def _new_call(tool, call_id, read_only):
    _state["next_id"] += 1
    now = time.monotonic()
    return {
        "serial": _state["next_id"],
        "tool": tool,
        "call_id": call_id,
        "read_only": bool(read_only),
        "started": now,
        "wall_started": time.time(),
        "what": "",
        "done": None,
        "total": None,
        "steps": 0,  # step() calls so far
        "pumps": 0,  # times the window was let live
        "pump_seconds": 0.0,  # time spent letting it live
        "next_pump": now + min(PUMP_EVERY, SHOW_AFTER),
        "stop": None,  # the reason, once a stop was asked
        "stopped": False,  # Stopped was raised
        "window": None,  # (what, monotonic time it began) while in window_work()
    }


# -- the call's life (the bridge, the executor) -----------------------------------------------
def begin(tool, call_id=None, read_only=True):
    """A call starts: returns its token for end(). A begin() inside a call (a tool that runs
    other tools) belongs to that call: its token is None."""
    with _lock:
        if _state["call"] is not None:
            _state["depth"] += 1
            return None
        call = _state["call"] = _new_call(tool, call_id, read_only)
        _state["depth"] = 0
    _notify("begin", call)
    return call


def end(token):
    """The call `token` (from begin) is over. Returns its record (seconds, steps, pumps...)."""
    if token is None:
        with _lock:
            _state["depth"] = max(0, _state["depth"] - 1)
        return None
    with _lock:
        if _state["call"] is token:
            _state["call"] = None
            _state["depth"] = 0
    token["seconds"] = time.monotonic() - token["started"]
    _notify("end", token)
    return token


def _notify(event, call):
    for fn in list(_state["listeners"]):
        try:
            fn(event, call)
        except Exception:
            pass  # (a display that failed must never fail the call)


def add_listener(fn):
    """fn(event, call) at "begin" and "end" of every call (the working line)."""
    if fn not in _state["listeners"]:
        _state["listeners"].append(fn)


def remove_listener(fn):
    if fn in _state["listeners"]:
        _state["listeners"].remove(fn)


def set_pump(fn):
    """fn(call) lets the window live (repaint, the Stop button); None: no window."""
    _state["pump"] = fn


def set_guard(fn):
    """fn() -> True when now is not a safe point (a design recomputing): step() then neither
    pumps nor raises (it does as soon as the next safe point comes)."""
    _state["guard"] = fn


# -- work on the window alone ------------------------------------------------------------------
@contextlib.contextmanager
def window_work(what):
    """Marks the part of the call running now that only works Fission 180's window ("turning
    the 3D view and taking its picture"): it never takes long, so once it has gone on for
    WINDOW_LIMIT seconds (current()["window_seconds"]) the call is stuck there and the bridge
    answers the AI app at once. Listeners get "window" / "window_end" (the crash log's
    watch). Nested: the outer one counts. Does nothing outside a call. The call's own thread."""
    call = _state["call"]
    if call is None or call["window"] is not None:
        yield
        return
    with _lock:
        call["window"] = (str(what), time.monotonic())
    _notify("window", call)
    try:
        yield
    finally:
        with _lock:
            began = call["window"][1] if call["window"] else time.monotonic()
            call["window"] = None
            call["window_took"] = time.monotonic() - began
        _notify("window_end", call)


# -- the safe point (the tools' long loops) ----------------------------------------------------
def step(what=None, done=None, total=None):
    """A safe point of the call running now: records what it does (what: a few words, done /
    total: how far), lets the window live when it is time, and raises Stopped when a stop was
    asked. Does nothing outside a call. Call it on the call's own thread."""
    call = _state["call"]
    if call is None:
        return
    call["steps"] += 1
    if what is not None:
        call["what"] = what
        call["done"] = done
        call["total"] = total
    elif done is not None:
        call["done"] = done
        if total is not None:
            call["total"] = total
    if call["stop"] is None and time.monotonic() < call["next_pump"]:
        return
    _safe_point(call)


def look(what, done=None, total=None):
    """step() where the change is made and only its answer is still worked out: the window lives, a Stop pressed
    now changes nothing any more (the answer comes, so that the AI knows what the design is)."""
    call = _state["call"]
    if call is None:
        return
    was, asked, call["stop"] = call["stopped"], call["stop"], None
    try:
        step(what, done, total)
    except Stopped:
        pass
    finally:  # (what comes after may still stop at its own safe point)
        call["stopped"], call["stop"] = was, call["stop"] or asked


def _safe_point(call):
    guard = _state["guard"]
    if guard is not None:
        try:
            if guard():
                return
        except Exception:
            pass
    if call["stop"] is not None:
        call["stopped"] = True
        raise Stopped(call["stop"])
    pump = _state["pump"]
    began = time.monotonic()
    if pump is not None:
        try:
            pump(call)
        except Stopped:
            raise
        except Exception:
            pass
    now = time.monotonic()
    cost = now - began
    call["pumps"] += 1
    call["pump_seconds"] += cost
    # (a pump that took long, a big repaint: the next one waits longer, so letting the window
    # live never takes more than about a fifth of the call's time)
    call["next_pump"] = now + max(PUMP_EVERY, 4.0 * cost)
    if call["stop"] is not None:  # (Stop pressed during this very pump)
        call["stopped"] = True
        raise Stopped(call["stop"])


def check():
    """Raise Stopped when a stop was asked (no window look): for code that cannot report."""
    call = _state["call"]
    if call is not None and call["stop"] is not None:
        guard = _state["guard"]
        try:
            if guard is not None and guard():
                return
        except Exception:
            pass
        call["stopped"] = True
        raise Stopped(call["stop"])


# -- from anywhere (the Stop button, the bridge's other threads) ------------------------------
def request_stop(reason, call_id=None, only_read_only=False):
    """Ask the call running now to stop at its next safe point. call_id: only that call (the
    AI app cancelled it); only_read_only: only when it changes nothing (an answer nobody waits
    for any more). True when asked. Thread-safe."""
    with _lock:
        call = _state["call"]
        if call is None:
            return False
        if call_id is not None and call["call_id"] != call_id:
            return False
        if only_read_only and not call["read_only"]:
            return False
        if call["stop"] is None:
            call["stop"] = str(reason or "stopped")
        return True


def working():
    """True while an AI call runs. Thread-safe."""
    return _state["call"] is not None


def can_pump():
    """True while an AI call runs in the window (step() lets the window live) and now is a
    safe point (not inside a recompute): a long OpenCASCADE call can then run in another
    program while step() keeps the window answering (kernel_outside.py)."""
    if _state["call"] is None or _state["pump"] is None:
        return False
    guard = _state["guard"]
    try:
        return not (guard is not None and guard())
    except Exception:
        return False


def current():
    """The call running now as plain data, or None: {tool, call_id, seconds, what, done,
    total, read_only, stopping}. Thread-safe (a copy)."""
    with _lock:
        call = _state["call"]
        if call is None:
            return None
        window = call["window"]
        return {
            "tool": call["tool"],
            "call_id": call["call_id"],
            "seconds": round(time.monotonic() - call["started"], 3),
            "what": call["what"],
            "done": call["done"],
            "total": call["total"],
            "read_only": call["read_only"],
            "stopping": call["stop"] is not None,
            "reason": call["stop"],  # why it stops, or None
            "window": window[0] if window else None,  # window_work's words, or None
            "window_seconds": round(time.monotonic() - window[1], 3) if window else None,
        }


def stuck(status, limit=None):
    """True when the call `status` (current()) has been in its window work for the limit
    (default WINDOW_LIMIT) or longer: stuck there."""
    if not status or status.get("window_seconds") is None:
        return False
    return status["window_seconds"] >= (WINDOW_LIMIT if limit is None else limit)


# -- words ---------------------------------------------------------------------------------------
def seconds_words(seconds):
    """'12 s', '3 min 40 s'."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return tr("{seconds} s", seconds=seconds)
    minutes, rest = divmod(seconds, 60)
    if rest:
        return tr("{minutes} min {seconds} s", minutes=minutes, seconds=rest)
    return tr("{minutes} min", minutes=minutes)


def _count(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number == int(number):
        return "{:,}".format(int(number))
    return "%.3g" % number


def doing_words(what, done=None, total=None):
    """'comparing faces 1,200 of 3,209', 'comparing faces', ''."""
    words = known_text((what or "").strip())
    if done is not None and total:
        done, total = _count(done), _count(total)
        if words:
            return tr("{what} {done} of {total}", what=words, done=done, total=total)
        return tr("{done} of {total}", done=done, total=total)
    elif done is not None:
        words += (" " if words else "") + _count(done)
    return words


def line(status):
    """The working line of a status (current()): 'AI: working on compare_to_reference (12 s):
    comparing faces 1,200 of 3,209'; 'AI: stopping ...' once a stop was asked."""
    if not status:
        return ""
    tool, seconds = status.get("tool"), seconds_words(status.get("seconds") or 0)
    if for_undo(status.get("reason")):  # (a reason is there only once a stop was asked)
        if tool:
            head = tr("AI: stopping {tool} for Undo ({time})", tool=tool, time=seconds)
        else:
            head = tr("AI: stopping a call for Undo ({time})", time=seconds)
    elif status.get("stopping"):
        if tool:
            head = tr("AI: stopping {tool} ({time})", tool=tool, time=seconds)
        else:
            head = tr("AI: stopping a call ({time})", time=seconds)
    elif tool:
        head = tr("AI: working on {tool} ({time})", tool=tool, time=seconds)
    else:
        head = tr("AI: working on a call ({time})", time=seconds)
    doing = doing_words(status.get("what"), status.get("done"), status.get("total"))
    return tfmt("{line}: {doing}", line=head, doing=doing) if doing else head


def added_steps(now, before):
    """The Undo steps in `now` (a design's UndoNames, newest first) that `before` did not
    have, oldest first. FreeCAD keeps a limited Undo list: the oldest entries of `before` may
    be gone from `now`."""
    for k in range(0, len(now) + 1):
        if now[k:] == before[: len(now) - k]:
            return now[:k][::-1]
    return now[::-1]


# no-tr: begin (an AI's answer)
def stopped_text(tool, reason, seconds, done_steps=()):
    """The answer of a call that was stopped: what stopped it, and what was changed."""
    text = "Stopped after %s: %s did not finish (%s)." % (seconds_words(seconds), tool, reason)
    if done_steps:
        text += " Done before the stop, and kept: %s." % ", ".join(done_steps)
    else:
        text += " Nothing was changed."
    return text
