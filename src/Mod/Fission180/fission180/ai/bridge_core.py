# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure parts of the AI bridge: how Fission 180 and the MCP server an AI app starts find
and trust each other (docs/fission180/dev/briefs/home-cloud-ai.md, section 4.3).

When "Allow AI apps to control Fission 180" is on, Fission 180 (fission180/ai/bridge.py) listens on
127.0.0.1 at a random port and writes <user data>/Fission180/ai/bridge.json with that port, a
random key and its process id. The MCP server (fission180_mcp.py) reads the file on every
call, because Fission 180 may start after the AI app, and sends

    POST /call   header X-Fission180-Key: <key>   body {"tool": name, "args": {...}}

and gets back {"text": ..., "image_png_base64": ... or null, "is_error": ...}.

The key keeps other programs and web pages on the computer out: only someone who can read
the file (owner-only permissions) can control Fission 180. It is compared in constant time and
never logged. Also here: when a changing call must wait for what the person is doing in the
window (busy_decision: a sketch open for editing is not "busy", a tool running in it is).
Pure Python: no FreeCAD, no Qt.
"""

import hmac
import json
import os
import secrets
import tempfile
import time

from . import reply
from ..i18n import tjoin, tr

BRIDGE_FILE = "bridge.json"
FOLDER = ("Fission180", "ai")  # under FreeCAD's user data folder (App.getUserAppDataDir())
CALL_PATH = "/call"
# (wave 8, ai-speed) while a call runs: what it is doing (POST {} -> status_answer) and a stop
# of one call by its call_id (POST {"call_id", "reason"} -> {"stopped": bool}). Both are
# answered on the bridge's own thread, never queued behind the call.
STATUS_PATH = "/status"
STOP_PATH = "/stop"
PATHS = (CALL_PATH, STATUS_PATH, STOP_PATH)
KEY_HEADER = "X-Fission180-Key"
MAX_REQUEST_BYTES = 1024 * 1024  # a tool call's arguments; answers (screenshots) can be bigger
FORMAT = 1

# no-tr: begin (an AI's answers)
NOT_RUNNING = (
    "Fission 180 is not running, or 'Allow AI apps to control Fission 180' is off in "
    "Preferences > AI."
)
BAD_KEY = (
    "Fission 180 refused the request: the connection key did not match. Turn 'Allow AI apps "
    "to control Fission 180' off and on again in Preferences > AI, then try again."
)


UNREADABLE = "Fission 180 sent an answer that could not be read."


class BridgeError(ValueError):
    """A request or answer that is not in the bridge's format (the message says why)."""


BUSY_AFTER = 20.0  # seconds a call may run before new calls are told at once that it is busy


# no-tr: end
def duration_words(seconds):
    """'40 s', '3 min 40 s'."""
    seconds = max(0, int(round(seconds)))
    if seconds < 60:
        return tr("{seconds} s", seconds=seconds)
    minutes, rest = divmod(seconds, 60)
    if rest:
        return tr("{minutes} min {seconds} s", minutes=minutes, seconds=rest)
    return tr("{minutes} min", minutes=minutes)


# no-tr: begin (an AI's answers)
def busy_text(tool, current, seconds, doing=""):
    """A new call while `current` has run for `seconds`: it is not run (Fission 180 works on one
    call at a time on its window's thread). Waiting here and asking again only queued more
    work behind the long one (Luca's Relic design, 2026-11-13: ten minutes frozen, then laggy
    and frozen again). doing: what the long call says it is doing (progress.doing_words)."""
    return (
        "Not done: Fission 180 is still working on %s (for %s%s); it does one call at a time, "
        "so %s was not run and nothing was changed. Wait a minute, then try again; asking "
        "again at once only adds to the wait (the person can press Stop in Fission 180)."
        % (current, duration_words(seconds), ("; now " + doing) if doing else "", tool)
    )


# no-tr: end
def _runs(facts):
    """ "press_pull has been calculating for 3 min 20 s on 'Bottle' (comparing faces 3 of 9)"."""
    tool, seconds, design = facts["tool"], duration_words(facts["seconds"]), facts.get("design")
    if design:
        text = tr("{tool} has been calculating for {time} on '{design}'", tool=tool, time=seconds, design=design)
    else:
        text = tr("{tool} has been calculating for {time}", tool=tool, time=seconds)
    return text + (" (%s)" % facts["doing"] if facts.get("doing") else "")


def person_text(facts, stops):
    """The nurse's small window: what runs, for a person."""
    text = tr("An AI's step is still being calculated: {what}.", what=_runs(facts))
    if stops:
        then = tr(
            "Fission 180's window cannot answer until it is done. Stop it: Fission 180 starts "
            "again with your designs as before this step."
        )
    else:
        then = tr("Fission 180's window answers again when it is done.")
    return tjoin(" ", [text, then])


# no-tr: begin (an AI's answers)
def calculating_text(tool, facts):
    """(The MCP server) A call that came while another one runs: what runs, and what can be
    done. `told`: that one was answered "not finished yet", so asking for it again waits for it."""
    then = "Ask again later"
    if facts.get("told"):
        then = "Call %s again with the same arguments to wait for its result first" % facts["tool"]
    return "%s was not done: %s, and Fission 180 does one thing at a time. %s, or call undo: it stops %s%s." % (
        tool, _runs(facts), then, facts["tool"], _undo_then(facts))  # fmt: skip


def _undo_then(facts):
    """What an undo does once it has stopped the call that runs. A check has changed nothing: then
    undo does what it always does (until 2026-12-28 it only said "Stopped")."""
    if facts.get("reads"):
        return ", then takes back the last change of the design (redo brings that back)"
    return " and leaves the design as it was before it"


def still_text(facts):
    """(The MCP server) The answer of a call that is not finished, before the AI app gives up."""
    return (
        "Not finished yet: %s, and it goes on. Call it again with the same arguments to wait for "
        "its result (it is not done twice), or call undo: it stops %s%s. Tell the person when it "
        "takes minutes." % (_runs(facts), facts["tool"], _undo_then(facts))
    )


def not_stopped_text(facts):
    return (
        "Nothing was undone yet: %s was asked to stop but sits in one long geometry calculation, "
        "and stops when that is over. Call undo again then. (The person can also end Fission 180 "
        "there.)" % facts["tool"]
    )


def dropped_text(tool, current, seconds):
    """A call that waited its whole time in the queue (behind `current`) and was then dropped,
    not run later when nobody waits for its answer."""
    if current:
        why = "Fission 180 was busy with %s for %s" % (current, duration_words(seconds))
    else:
        why = "Fission 180 was busy"
    return (
        "Not done: %s, so %s was not run (it is not run later either) and nothing was changed. "
        "Wait until Fission 180 responds again, then try again." % (why, tool)
    )


# (Luca, 2026-11-23: an AI screenshot froze Fission 180 for good, and the AI app only gave up
# after 15 minutes) The tools that work Fission 180's window alone: they take well under a
# second, so the MCP server watches that Fission 180 still answers at all while it waits for one
# (fission180_mcp.BridgeClient), and the bridge answers one stuck in its window work at once
# (progress.window_work, progress.WINDOW_LIMIT).
WINDOW_TOOLS = ("screenshot", "set_view", "render")
_FROZEN_HELP = (
    "Do not keep asking: tell the person that Fission 180's window seems frozen. If it does "
    "not respond, it has to be closed and started again; where it stopped is written in "
    "Fission 180's crash log."
)


def stuck_text(tool, what, seconds):
    """The answer of a call stuck in its window work (`what`, for `seconds`)."""
    return (
        "Not done: Fission 180's window got stuck in %s (%s, for %s; it normally takes well "
        "under a second), so there is no answer, and nothing in the design was changed. %s"
        % (
            tool,
            what or "turning the 3D view and taking its picture",
            duration_words(seconds),
            _FROZEN_HELP,
        )
    )


def stuck_busy_text(tool, current, seconds):
    """A new call while `current` is stuck in its window work for `seconds`."""
    return (
        "Not done: Fission 180's window is stuck in %s (for %s), so %s was not run and "
        "nothing was changed. %s" % (current, duration_words(seconds), tool, _FROZEN_HELP)
    )


def frozen_text(tool, seconds, sent=True):
    """(The MCP server) Fission 180 has answered nothing, not even a status check, for
    `seconds`: its window's thread is stuck, or inside one very long step. sent: the call
    `tool` went to it (it may still finish there; a window tool changes no design)."""
    if sent:
        what = "%s gave no answer" % tool
    else:
        what = "%s was not sent to it, so nothing was changed" % tool
    return (
        "Fission 180 is not responding: it has answered nothing for %s, not even a status "
        "check, so its window is stuck (or inside one very long step); %s. %s"
        % (duration_words(seconds), what, _FROZEN_HELP)
    )


# -- busy: what a changing call waits for in the window ------------------------------------------
# (Luca, 2026-12-15: every changing call was refused with "a command dialog is open" while a
# sketch was open for editing, nothing running in it: FreeCAD's sketch edit panel, where the
# SKETCH PALETTE sits, counted as a command's dialog.) A sketch open for editing is not a
# command: in Fusion the person (and its API) works in it for as long as they like. What
# blocks a changing call is what is in progress: a command's dialog, a tool running inside
# the sketch (Line, Trim, a dimension's value box...), a window waiting for an answer.
#
# The tools that work INSIDE the open sketch and leave it open: the SKETCH tab's own tools on
# an existing sketch (Fusion: drawing, constraining and editing in the sketch being edited).
# Every other call that changes the design or writes a file finishes the open sketch first,
# as clicking that command in Fission 180 does (commands.finish_open_dialog: Extrude, Save,
# Create Sketch... in a sketch finish it, as in Fusion). FreeCAD agrees: its sketch panel
# does not allow other changes to the design while it is open (isAllowedAlterDocument).
# create_sketch and create_curve_sketch make a new sketch: Fusion's Create Sketch finishes
# the open one first, so they do too.
IN_SKETCH_TOOLS = frozenset(
    (
        "add_to_sketch",
        "get_sketch",
        "sketch_constraint",
        "sketch_autoconstrain",
        "sketch_dimension",
        "set_sketch_dimension",
        "sketch_delete",
        "sketch_break_link",
        "sketch_in_space",
        "sketch_polygon",
        "sketch_trim",
        "sketch_text",
        "sketch_draw",
        "sketch_modify",
        "sketch_pattern",
        "sketch_project",
    )
)

BUSY_MODAL = "Fission 180 is busy: a window is waiting for an answer. Close it first."
BUSY_DIALOG = "Fission 180 is busy: a command dialog is open. Finish or cancel it first."
BUSY_EDIT = "Fission 180 is busy: something is being edited. Finish it first."
BUSY_SKETCH_TOOL = (
    "Fission 180 is busy: %s is running in the sketch %s. Finish it first (Esc ends it, or "
    "Done in its panel); the sketch can stay open: calls work in it as soon as no sketch "
    "tool runs."
)
BUSY_OTHER_DESIGN = (
    "Fission 180 is busy: the sketch %s is open for editing in another design (%s). Finish "
    "it first (Finish Sketch in that design)."
)
SKETCH_NOT_FINISHED = (
    "Fission 180 is busy: the sketch %s is open for editing and could not be finished. "
    "Finish it first (Finish Sketch)."
)
SKETCH_FINISHED = (
    "(The sketch %s was open for editing: Fission 180 finished it first, as Finish Sketch "
    "does and as clicking this command in a sketch does. Edit the sketch to change it again.)"
)


def busy_decision(tool, facts):
    """Whether a call may run now, from what is open in Fission 180's window: (reason,
    finish). reason: why it is refused ("" when it may run); finish: True when the sketch
    open for editing must be finished first (the call changes something outside it).

    tool: the tool's name; None for a tool that asks before it takes the window elsewhere
    (show_workspace, show_study_results: their own code finishes a sketch, as the workspace
    menu does). facts (gathered on the window's thread: bridge._busy_facts):
      modal         a window waits for an answer (a question, a message box);
      dialog        "" none, "sketch" FreeCAD's sketch edit panel (the SKETCH PALETTE's),
                    "command" any other task dialog (Extrude, Fillet, a datum plane...);
      edit          "" nothing in edit, "sketch" a sketch open for editing, "other";
      sketch        the open sketch's name; sketch_design its design's;
      sketch_here   it is in the active design (the one the tools change);
      sketch_tool   what runs inside it ("Trim", "Line", "a sketch tool (Rectangle)"), "".
    """
    facts = facts or {}
    if facts.get("modal"):
        return BUSY_MODAL, False
    dialog = facts.get("dialog") or ""
    edit = facts.get("edit") or ""
    if dialog and dialog != "sketch":
        return BUSY_DIALOG, False
    if edit == "other":
        return BUSY_EDIT, False
    if edit != "sketch":
        # (the sketch's panel with no sketch in edit: it is opening or closing)
        return (BUSY_EDIT if dialog == "sketch" else ""), False
    name = facts.get("sketch") or "?"
    running = facts.get("sketch_tool") or ""
    if running:
        return BUSY_SKETCH_TOOL % (running, name), False
    if tool is None or tool in IN_SKETCH_TOOLS:
        return "", False
    if not facts.get("sketch_here"):
        return BUSY_OTHER_DESIGN % (name, facts.get("sketch_design") or "?"), False
    return "", True


def with_note(answer, note):
    """The answer with a sentence added at its end (a copy: answers are dicts)."""
    if not note:
        return answer
    answer = dict(answer)
    answer["text"] = (str(answer.get("text") or "").rstrip() + "\n" + note).lstrip("\n")
    return answer


def bridge_path(user_data_dir):
    """<user data>/Fission180/ai/bridge.json."""
    return os.path.join(user_data_dir, *FOLDER, BRIDGE_FILE)


def make_key():
    return secrets.token_urlsafe(32)


def bridge_info(port, key, pid=None, session=""):
    return {
        "session": session,  # (the journal's folder: fission180/ai/window_safe.py)
        "format": FORMAT,
        "port": int(port),
        "key": key,
        "pid": os.getpid() if pid is None else int(pid),
        "started": int(time.time()),
    }


def write_bridge_file(path, info):
    """Write the file atomically (a temporary file in the same folder, then os.replace) so
    the MCP server never reads half a file; owner-only on POSIX (Windows: the user's own
    profile folder already keeps other accounts out)."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    handle, tmp = tempfile.mkstemp(prefix=".bridge-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(info, stream)
        if os.name == "posix":
            os.chmod(tmp, 0o600)
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: a reader has the old file open for a moment
                if attempt == 4:
                    raise
                time.sleep(0.05)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def read_bridge_file(path):
    """{"port", "key", "pid", "session"} from the file, or None when it is missing or not usable.
    Never raises."""
    try:
        with open(path, encoding="utf-8-sig") as stream:
            info = json.load(stream)
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(info, dict):
        return None
    port, key, pid = info.get("port"), info.get("key"), info.get("pid")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
        return None
    if not isinstance(key, str) or not key:
        return None
    if pid is not None and (isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0):
        pid = None
    session = info.get("session")
    return {
        "port": port,
        "key": key,
        "pid": pid,
        "session": session if isinstance(session, str) else "",
    }


def remove_bridge_file(path, pid=None):
    """Delete the file when the bridge stops; with pid, only if that process wrote it (a
    second Fission 180 may have taken over). Returns True when it was removed."""
    try:
        if pid is not None:
            info = read_bridge_file(path)
            if info is not None and info["pid"] not in (None, pid):
                return False
        os.remove(path)
        return True
    except OSError:
        return False


def key_ok(header_value, key):
    """Whether the request's X-Fission180-Key matches (constant-time comparison)."""
    if not isinstance(header_value, str) or not isinstance(key, str) or not key:
        return False
    return hmac.compare_digest(header_value.encode("utf-8"), key.encode("utf-8"))


def origin_ok(origin_header):
    """Browsers send an Origin header; the MCP server and Fission 180's own code do not. A
    request with one is a web page trying to reach the bridge: refuse it."""
    return not origin_header


def check_request(method, path, key_header, key, origin_header=None, length=0):
    """(HTTP status, plain reason) for a request before reading its body; 200 = go on."""
    if method != "POST" or path.split("?", 1)[0] not in PATHS:
        return 404, "not found"
    if not origin_ok(origin_header):
        return 403, "requests from web pages are refused"
    if not key_ok(key_header, key):
        return 403, BAD_KEY
    if length is None or length < 0 or length > MAX_REQUEST_BYTES:
        return 413, "the request is too big"
    return 200, ""


# -- envelope ---------------------------------------------------------------------------
def encode_request(tool, args, call_id=None):
    """A /call body. call_id (the MCP server's own id for the call, a string): a later /stop
    (the AI app cancelled it) names the call by it."""
    data = {"tool": tool, "args": args or {}}
    if call_id is not None:
        data["call_id"] = str(call_id)
    return json.dumps(data).encode("utf-8")


def decode_call(body):
    """(tool, args, call_id or None) from a /call body; BridgeError otherwise."""
    tool, args = decode_request(body)
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
        call_id = data.get("call_id")
    except Exception:
        call_id = None
    return tool, args, call_id if isinstance(call_id, str) and call_id else None


def decode_request(body):
    """(tool, args) from a request body; BridgeError with a plain reason otherwise."""
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BridgeError("the request is not JSON: %s" % exc)
    if not isinstance(data, dict) or not isinstance(data.get("tool"), str):
        raise BridgeError('the request must be {"tool": name, "args": {...}}')
    args = data.get("args", {})
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise BridgeError("the request's args must be an object")
    return data["tool"], args


def result(text, image_png_base64=None, is_error=False, earlier_images=None):
    """earlier_images: the pictures before the last one (run_steps with several renders)."""
    out = {
        "text": str(text),
        "image_png_base64": image_png_base64 or None,
        "is_error": bool(is_error),
    }
    earlier = [i for i in earlier_images or [] if i and isinstance(i, str)]
    if earlier:
        out["earlier_images"] = earlier
    return out


def error_result(text):
    return result(text, is_error=True)


def encode_result(answer):
    """Bytes for a result dict (as made by result())."""
    answer = answer if isinstance(answer, dict) else {}
    return json.dumps(
        result(
            answer.get("text", ""),
            answer.get("image_png_base64"),
            answer.get("is_error"),
            answer.get("earlier_images"),
        )
    ).encode("utf-8")


def status_answer(status, line=""):
    """The /status answer for progress.current() (None: no call runs): {"working", "tool",
    "call_id", "seconds", "what", "done", "total", "stopping", "window", "window_seconds",
    "line"} (window: the window work going on, progress.window_work)."""
    out = {"working": bool(status)}
    if status:
        keys = ("tool", "call_id", "seconds", "what", "done", "total", "stopping", "window",
                "window_seconds")  # fmt: skip
        for key in keys:
            out[key] = status.get(key)
        out["line"] = line
    return out


def decode_status(body):
    """A /status answer as a dict ({"working": False} when it cannot be read)."""
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except (ValueError, UnicodeDecodeError, AttributeError, TypeError):
        return {"working": False}
    if not isinstance(data, dict):
        return {"working": False}
    data["working"] = bool(data.get("working"))
    return data


def decode_stop(body):
    """(call_id, reason) of a /stop body; BridgeError when it names no call."""
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except (ValueError, UnicodeDecodeError, AttributeError, TypeError) as exc:
        raise BridgeError("the request is not JSON: %s" % exc)
    call_id = data.get("call_id") if isinstance(data, dict) else None
    if not isinstance(call_id, str) or not call_id:
        raise BridgeError('a stop must be {"call_id": the call\'s id}')
    reason = data.get("reason")
    return call_id, reason if isinstance(reason, str) and reason else "the AI app cancelled it"


def decode_result(body):
    """A result dict from the bridge's answer; a plain error result when it is not one."""
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except (ValueError, UnicodeDecodeError, AttributeError, TypeError):
        return error_result(UNREADABLE)
    if not isinstance(data, dict) or "text" not in data:
        return error_result(UNREADABLE)
    image = data.get("image_png_base64")
    earlier = data.get("earlier_images")
    return result(
        data.get("text"),
        image if isinstance(image, str) else None,
        data.get("is_error"),
        earlier if isinstance(earlier, list) else None,
    )


# -- is Fission 180 still running? ---------------------------------------------------------
def pid_alive(pid):
    """Best effort: False only when the process surely does not exist (a bridge file left
    behind by a crash). Unknown cases answer True and the connection attempt decides."""
    if pid is None:
        return True
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return True
    if pid <= 0:
        return False
    if os.name == "nt":
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # it exists, it belongs to someone else
    except OSError:
        return True
    return True


def _pid_alive_windows(pid):
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        process_query_limited_information = 0x1000
        still_active = 259
        error_access_denied = 5
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return ctypes.get_last_error() == error_access_denied
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return True


# -- answers ------------------------------------------------------------------------------
def compact_json(value):
    """JSON as an AI is given it: no spaces, a long list's rows on lines of their own, whole
    numbers written whole (reply.py)."""
    return reply.compact(reply.tidy(value))
