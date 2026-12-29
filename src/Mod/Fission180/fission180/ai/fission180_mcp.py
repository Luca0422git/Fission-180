# SPDX-License-Identifier: LGPL-2.1-or-later
"""The small MCP server an AI app (Claude Desktop, Gemini CLI, Claude Code ...) starts to
reach Fission 180 (docs/fission180/dev/briefs/home-cloud-ai.md, section 4.4):

    python fission180_mcp.py [--bridge] [--bridge-file PATH]
    freecadcmd fission180_mcp.py --pass --headless [--allow-overwrite]

It speaks MCP over stdin / stdout (one JSON message per line, mcp_core.py). By default it
passes each tool call on to the AI bridge inside the running Fission 180 (bridge_core.py) over
127.0.0.1 with the key from bridge.json; it runs with FreeCAD's own Python, so nothing has to
be installed, but it never imports FreeCAD: Fission 180 does the work, this process only carries
messages. When Fission 180 is not reachable a call says so: it never switches to running the
tools itself. With --headless (under FreeCAD's command-line program, which
tools/fission180/fission180-cli finds) the tools run in this process instead, on designs opened
here (fission180/ai/headless.py). Logs go to stderr (stdout is only for MCP messages) and never
contain a key.

A reply that gets lost (the connection breaks, or Fission 180 takes too long) is handled
honestly: a read-only tool is asked again; a tool that changes the design is not, and the
answer says the change may or may not have been applied, so the AI checks the design first
(an idea from CADCraft, docs/fission180/dev/cadcraft-lessons.md idea 3).

Where bridge.json is: --bridge-file, else the FISSION180_BRIDGE_FILE environment variable,
else the first one found of the places Fission 180's user data folder can be (see
candidate_bridge_files), looked up again on every call because Fission 180 may start later.
"""

import argparse
import http.client
import json
import os
import queue
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))  # <Mod>/Fission180, which holds fission180/
if sys.path and os.path.abspath(sys.path[0] or os.curdir) == _HERE:
    sys.path.pop(0)  # the script's own folder: its module names must not shadow others
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from fission180 import os_files  # noqa: E402
from fission180.ai import (
    bridge_core,
    catalog,
    journal,
    mcp_core,
    progress,
    tools_core,
)  # noqa: E402,F401
from fission180.ai.catalog import core_set  # noqa: E402

TIMEOUT = 120.0  # seconds; one design step can take a while to compute
# (wave 8, ai-speed) MCP progress notifications for a tools/call that asked for them (its
# params._meta.progressToken): the first after PROGRESS_FIRST seconds, then every
# PROGRESS_EVERY, with what Fission 180 says it is doing (the bridge's /status), until the
# answer goes out. The MCP specification (basic/utilities/progress, 2025-03-26 and later):
# progress must grow with every notification, total and message are optional, none after
# the answer. What AI apps do with them differs (docs/fission180/parity/ai.md, wave 8).
PROGRESS_FIRST = 1.0
PROGRESS_EVERY = 2.0
LOOK_TIMEOUT = 0.7  # the same, when somebody waits for what it says
BACK_WAIT = 90.0  # seconds a window that was ended has to be back with its designs
STATUS_TIMEOUT = 3.0  # seconds for /status and /stop (answered on the bridge's own thread)
# (Luca, 2026-11-23: an AI screenshot froze Fission 180 for good and the AI app gave up only
# after 15 minutes) While a window tool (bridge_core.WINDOW_TOOLS: well under a second of work)
# waits, its answer is watched: /status every WATCH_EVERY seconds. When Fission 180 has answered
# nothing, not even that, for SILENT_AFTER seconds, its window's thread is stuck holding all of
# Fission 180's Python (a hang inside a graphics driver does that: the bridge's own thread cannot
# answer either), and the AI app is told so at once. Once that happened, the next call first
# looks whether Fission 180 answers again (one /status) before it is sent.
WATCH_EVERY = 1.0
SILENT_AFTER = 10.0
# (the 2026-12-20 report: saving a 66 MB design took over 2 minutes, and the AI app was told
# the answer was lost although the save finished) A call with no answer after TIMEOUT is not
# given up while Fission 180 says (/status) that it is still working on that very call: its
# answer is waited for, up to PATIENCE seconds in all, looking every STILL_EVERY seconds.
PATIENCE = 1800.0
STILL_EVERY = 10.0
BUSY_WAIT = 5.0  # seconds a call may run before those that come after it are told
UNDO_STOPS = 1.0  # from here undo stops the call that runs; before, it waits its turn as ever
# a call without progress notifications is answered by then (AI apps give up at 60)
EARLY = float(os.environ.get("FISSION180_AI_EARLY") or 50.0)  # (tests: shorter)
TOLD_EARLY = 600.0  # and one with them (the one of 2026-12-22 was given up after 900)
STOP_WAIT = 10.0  # seconds for a stopped call to be over (it takes about one)
UNDO_WAIT = 45.0  # the same when undo waits for it (one long boolean; AI apps give up at 60)
CLOSE_WAIT = 0.5  # seconds a running call gets once the connection is closed
ENV_BRIDGE_FILE = "FISSION180_BRIDGE_FILE"
RETRIES = 2  # a read-only tool whose reply was lost is asked again this many times
RETRY_WAIT = 0.5  # seconds before asking again
MAYBE_APPLIED = (
    "The answer from Fission 180 was lost (%s), so the change %s may or may not have been "
    "applied. Do not repeat it blindly: inspect the design first (inspect_design, or "
    "diff_design since a snapshot you took before), then decide."
)


class _LostReply(Exception):
    """The request reached Fission 180 (or may have) but its answer never came back.
    timed_out: no answer in time (Fission 180 busy), which asking again does not help."""

    def __init__(self, text, timed_out=False):
        Exception.__init__(self, text)
        self.timed_out = timed_out


class _Refused(Exception):
    """Nobody takes the call: it was never sent."""


def log(text):
    try:
        sys.stderr.write(text + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def _version():
    try:
        import fission180

        return fission180.__version__
    except Exception:
        return "0"


def _versioned(base):
    """base/v<major>-<minor> folders, newest first, then base itself."""
    found = []
    try:
        for name in os.listdir(base):
            parts = name[1:].split("-") if name.startswith("v") else []
            if len(parts) == 2 and all(p.isdigit() for p in parts):
                found.append((int(parts[0]), int(parts[1]), name))
    except OSError:
        pass
    return [os.path.join(base, name) for _, _, name in sorted(found, reverse=True)] + [base]


def candidate_user_data_dirs(env=None, platform=None, home=None):
    """Where FreeCAD 1.1 puts the user data folder (App.getUserAppDataDir()), Fission 180's first.

    FreeCAD 1.1's layout (src/App/ApplicationDirectories.cpp, configurePaths lines 238-243,
    getStandardPaths lines 468-478, versionStringForPath lines 498-503,
    appendVersionIfPossible lines 163-191): <data home>/<ExeName>/v<major>-<minor>/ when that
    versioned folder exists, where data home is %APPDATA% on Windows, ~/Library/Application
    Support on macOS and $XDG_DATA_HOME or ~/.local/share on Linux; FREECAD_USER_DATA, when
    set, is used as it is (getCustomPaths). Fission 180's ExeName is "Fission180" with the vendor
    left out (src/Main/MainGui.cpp lines 189-193); stock FreeCAD's is "FreeCAD"."""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    home = os.path.expanduser("~") if home is None else home
    result = []
    if env.get("FREECAD_USER_DATA"):
        result.append(env["FREECAD_USER_DATA"])
    if platform.startswith("win"):
        base = env.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    elif platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
    else:
        base = env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    for app in ("Fission180", "FreeCAD"):
        result += _versioned(os.path.join(base, app))
    return result


def candidate_bridge_files(env=None, platform=None, home=None):
    return [bridge_core.bridge_path(d) for d in candidate_user_data_dirs(env, platform, home)]


def find_bridge_file(explicit=None, env=None):
    """The bridge file to use now: the given one, the environment's, or the first that
    exists (None when there is none yet)."""
    env = os.environ if env is None else env
    if explicit:
        return explicit
    if env.get(ENV_BRIDGE_FILE):
        return env[ENV_BRIDGE_FILE]
    for path in candidate_bridge_files(env):
        if os.path.isfile(path):
            return path
    return None


class BridgeClient:
    """Sends tool calls to Fission 180's bridge."""

    def __init__(self, bridge_file=None, timeout=TIMEOUT, retries=RETRIES, retry_wait=RETRY_WAIT):
        self.bridge_file = bridge_file
        self.timeout = timeout
        self.retries = retries
        self.retry_wait = retry_wait
        self.watch_every = WATCH_EVERY
        self.silent_after = SILENT_AFTER
        self.status_timeout = STATUS_TIMEOUT
        self.patience = PATIENCE
        self.still_every = STILL_EVERY
        self.session = ""  # the folder of the window's journal (bridge.json; window_safe.py)
        self.note = ""  # what the next answer has to say about a window that was started again
        self.broke = ""  # the tool the window was ended in, the last time it came back
        self.stopping = {}  # call_id -> why, of the calls that were asked to stop
        self.silent_since = None  # time.monotonic() since when Fission 180 answers nothing
        # 127.0.0.1 must never go through a proxy set in the environment (HTTP_PROXY ...)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call_tool(self, name, args, call_id=None):
        try:
            answer = self._call_honestly(name, args, call_id)
            if self.note and self.session and self._session_file("running.json") is None:
                note, self.note = self.note, ""
                answer = dict(answer, text=note + "\n" + str(answer.get("text") or ""))
            return answer
        except Exception as exc:
            log("[Fission 180] MCP: call %s failed: %s" % (name, exc))
            return bridge_core.error_result("Fission 180 could not run %s: %s" % (name, exc))

    def _bridge(self):
        path = find_bridge_file(self.bridge_file)
        info = bridge_core.read_bridge_file(path) if path else None
        if info is None or not journal.running(info["pid"]):
            return None
        self.session = info.get("session") or self.session
        return info

    def _session_file(self, name):
        """What the window or its nurse wrote (running.json, again.json...), or None."""
        return os_files.read_json(os.path.join(self.session, name))

    def _runs_there(self, call_id):
        """Whether the window works on this very call: its file says so also while it cannot."""
        call = self._session_file("running.json") if self.session else None
        return bool(call and call.get("id") == call_id and journal.running(call.get("pid")))

    def _come_back(self, since=0.0):
        """The window was ended with a call in it: wait for the new one. A sentence for the
        answer, or "" when there is none coming. since: when that call was sent; what the nurse
        wrote before is about an earlier end (on a busy computer the next one was told that)."""
        end = time.monotonic() + BACK_WAIT
        while self.session and time.monotonic() < end:
            # (in this order: the nurse writes again.json, then takes running.json away)
            runs = self._session_file("running.json") is not None
            again = self._session_file("again.json")
            if again is not None and again.get("at", 0) < since:
                again = None
            if again is None and not runs:
                return ""
            if again is not None and again.get("failed"):
                return ""
            ready = self._session_file("ready.json")
            if ready is not None and (again or not since) and self._bridge() is not None:
                self.broke = (again or {}).get("tool", "")
                if not ready.get("all", True):
                    self.note = (
                        "(Fission 180's window was started again: Undo goes back only to your "
                        "steps since the person's last change.)"
                    )
                if ready.get("stopped_at"):
                    return journal.not_back_text(ready["stopped_at"])
                return (
                    "%s, so Fission 180 was started again: the designs are as before that step."
                    % (again or {}).get("words", "It ended")
                )
            time.sleep(0.1)
        return ""

    def _post(self, info, path, payload, timeout):
        request = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (info["port"], path),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", bridge_core.KEY_HEADER: info["key"]},
            method="POST",
        )
        with self.opener.open(request, timeout=timeout) as response:
            return response.read()

    def status(self):
        """What Fission 180 is working on now (bridge_core.status_answer), or None when it
        cannot tell (not running, or a Fission 180 from before wave 8). Never raises."""
        try:
            info = self._bridge()
            if info is None:
                return None
            call = self._session_file("running.json") if self.session else None
            design = {"design": call["design"]} if call and call.get("design") else {}
            try:
                body = self._post(info, bridge_core.STATUS_PATH, {}, LOOK_TIMEOUT)
            except Exception:
                if not call:
                    return None
                # (it calculates and cannot say anything itself)
                seconds = time.time() - call.get("at", time.time())
                return dict(
                    design, working=True, tool=call["tool"], call_id=call["id"], seconds=seconds
                )
            return dict(bridge_core.decode_status(body), **design)
        except Exception:
            return None

    def stop(self, call_id, reason="the AI app cancelled it"):
        """Ask Fission 180 to stop the call `call_id` (bridge._stop), and its nurse to end the
        program when it does not (nurse.py). The answer ({"stopped", "running"}) or None. Never
        raises."""
        try:
            info = self._bridge()
            if info is None:
                return None
            self.stopping[call_id] = reason
            if self._runs_there(call_id):
                part = os.path.join(self.session, "stop.%d.part" % os.getpid())
                with open(part, "w", encoding="utf-8") as handle:
                    json.dump({"id": call_id, "why": reason, "at": time.time()}, handle)
                os_files.replace_file(part, os.path.join(self.session, "stop.json"))
            body = self._post(
                info, bridge_core.STOP_PATH, {"call_id": call_id, "reason": reason}, LOOK_TIMEOUT
            )
            return json.loads(body.decode("utf-8"))
        except Exception:
            return None

    def _call_honestly(self, name, args, call_id=None):
        """A lost reply: read-only tools are asked again, changing tools never are."""
        read_only = catalog.is_read_only(name)
        attempt = 0
        began = time.monotonic()
        sent = time.time()
        while True:
            try:
                return self._call(name, args, call_id)
            except _LostReply as lost:
                why = self.stopping.pop(call_id, None)
                if why is not None and not lost.timed_out:  # (its program was ended for it)
                    return bridge_core.error_result(
                        progress.stopped_text(name, why, time.monotonic() - began)
                    )
                if self.session and not lost.timed_out:
                    said = self._come_back(sent)
                    if said and read_only and self.broke != name and attempt < self.retries:
                        attempt += 1  # (another call broke it, or was stopped: a question
                        continue  # asked in that moment is answered by the new window)
                    if said:
                        return bridge_core.error_result(
                            "%s was not done. %s The same call may break it again: do it in "
                            "another way or in smaller steps." % (name, said)
                        )
                # (not after a time-out: Fission 180 is busy, and asking again only queued
                # more work behind the long call: Luca's Relic design, 2026-11-13)
                if read_only and attempt < self.retries and not lost.timed_out:
                    attempt += 1
                    log("[Fission 180] MCP: %s: reply lost (%s), asking again" % (name, lost))
                    time.sleep(self.retry_wait)
                    continue
                if read_only and lost.timed_out:
                    return bridge_core.error_result(
                        "Fission 180 did not answer %s (%s): it is busy with a long call (or a "
                        "question waits for the person in Fission 180). It was not asked again, "
                        "which would only add to the wait: wait until Fission 180 responds, then "
                        "try again." % (name, lost)
                    )
                if read_only:
                    return bridge_core.error_result(
                        "Fission 180 did not answer %s (%s), also when asked again. Check that "
                        "Fission 180 is not busy, then try again." % (name, lost)
                    )
                return bridge_core.error_result(MAYBE_APPLIED % (lost, name))

    def _silent(self, info):
        """True when Fission 180 took the /status request but answered nothing within
        STATUS_TIMEOUT: its Python is stuck. Any answer (an old Fission 180's 404 too) is
        False, and so is a refused or broken connection (the call itself then says what that
        means). Never raises."""
        try:
            self._post(info, bridge_core.STATUS_PATH, {}, self.status_timeout)
            return False
        except urllib.error.HTTPError:
            return False
        except (socket.timeout, TimeoutError):
            return True
        except urllib.error.URLError as exc:
            return isinstance(exc.reason, (socket.timeout, TimeoutError))
        except Exception:
            return False

    def _call(self, name, args, call_id=None):
        try:
            return self._call_once(name, args, call_id)
        except _Refused:
            pass
        # (a window that was just ended refuses calls a moment before its program is gone: the
        # call waits for the new one, "Fission 180 is not running" was the answer)
        info = self._bridge()
        end = time.monotonic() + STOP_WAIT
        # (gone already: _call_once waits until the new one is ready. "No window" was taken for the
        # old one here: the call went to the new window before it had taken over, which asked the
        # person whether this AI may control it, and waited: 2026-12-23)
        while info is not None and self._bridge() == info and time.monotonic() < end:
            time.sleep(0.05)
        try:
            return self._call_once(name, args, call_id)
        except _Refused:
            return bridge_core.error_result(bridge_core.NOT_RUNNING)

    def _call_once(self, name, args, call_id):
        info = self._bridge()
        if info is None and self.session:
            self._come_back()
            info = self._bridge()
        if info is None:
            return bridge_core.error_result(bridge_core.NOT_RUNNING)
        if self.silent_since is not None:  # (it answered nothing last time: look first)
            if self._silent(info):
                seconds = time.monotonic() - self.silent_since
                log("[Fission 180] MCP: %s not sent: Fission 180 still answers nothing" % name)
                return bridge_core.error_result(bridge_core.frozen_text(name, seconds, sent=False))
            self.silent_since = None
        if name in bridge_core.WINDOW_TOOLS:
            return self._watched(info, name, args, call_id)
        return self._send(info, name, args, call_id)

    def _watched(self, info, name, args, call_id):
        """A window tool's call: sent as any other (on a thread of its own), while this thread
        looks every watch_every seconds whether Fission 180 still answers at all (/status).
        Silent for silent_after seconds: the AI app is told now that Fission 180's window is
        stuck (WATCH_EVERY above), instead of after TIMEOUT. Raises what the call raised."""
        box = {}
        done = threading.Event()

        def send():
            try:
                box["answer"] = self._send(info, name, args, call_id)
            except BaseException as exc:  # (handed to the waiting thread, raised there)
                box["error"] = exc
            finally:
                done.set()

        threading.Thread(target=send, name="fission180-mcp-window-call", daemon=True).start()
        heard = time.monotonic()
        while not done.wait(self.watch_every):
            if not self._silent(info):
                heard = time.monotonic()
                continue
            if time.monotonic() - heard >= self.silent_after and not done.is_set():
                self.silent_since = heard
                seconds = time.monotonic() - heard
                log(
                    "[Fission 180] MCP: %s: Fission 180 has answered nothing for %d s, not even "
                    "a status check: its window seems stuck; the AI app was told" % (name, seconds)
                )
                return bridge_core.error_result(bridge_core.frozen_text(name, seconds))
        if "error" in box:
            raise box["error"]
        return box["answer"]

    def _note_silence(self, info):
        """A call got no answer in time: when Fission 180 does not even answer /status now,
        the next call looks first (silent_since) instead of waiting TIMEOUT again."""
        if self.silent_since is None and self._silent(info):
            self.silent_since = time.monotonic() - self.timeout

    def _send(self, info, name, args, call_id=None):
        """The call itself: POST /call, then its answer (_LostReply when it is lost). With no
        answer after `timeout` seconds it is waited for while Fission 180 says it is still
        working on this very call (PATIENCE above); otherwise it is lost as before."""
        if not call_id or self.patience <= self.timeout:
            return self._send_once(info, name, args, call_id, self.timeout)
        box = {}
        done = threading.Event()

        def send():
            try:
                box["answer"] = self._send_once(info, name, args, call_id, self.patience)
            except BaseException as exc:  # (handed to the waiting thread, raised there)
                box["error"] = exc
            finally:
                done.set()

        threading.Thread(target=send, name="fission180-mcp-call", daemon=True).start()
        began = time.monotonic()
        wait = self.timeout
        while not done.wait(wait):
            waited = time.monotonic() - began
            status = self.status()
            still = bool(status and status.get("working") and status.get("call_id") == call_id)
            still = still or self._runs_there(call_id)
            if still and waited < self.patience:
                if wait == self.timeout:
                    log(
                        "[Fission 180] MCP: %s: no answer after %d s, Fission 180 is still "
                        "working on it: waiting for its answer" % (name, waited)
                    )
                wait = min(self.timeout, self.still_every)
                continue
            if done.wait(min(2.0, self.timeout)):  # (it may have just finished)
                break
            self._note_silence(info)
            raise _LostReply("no answer within %d seconds; it may still be working" % waited, True)
        if "error" in box:
            raise box["error"]
        return box["answer"]

    def _send_once(self, info, name, args, call_id, timeout):
        """POST /call and its answer, waiting `timeout` seconds at most."""
        request = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (info["port"], bridge_core.CALL_PATH),
            data=bridge_core.encode_request(name, args, call_id),
            headers={"Content-Type": "application/json", bridge_core.KEY_HEADER: info["key"]},
            method="POST",
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            body = b""
            try:
                body = exc.read()
            except Exception:
                pass
            if exc.code == 403:
                return bridge_core.error_result(bridge_core.BAD_KEY)
            answer = bridge_core.decode_result(body)
            if answer["text"] == bridge_core.UNREADABLE:
                return bridge_core.error_result(
                    "Fission 180 answered with an error (HTTP %d)." % exc.code
                )
            answer["is_error"] = True
            return answer
        except (socket.timeout, TimeoutError):
            self._note_silence(info)
            raise _LostReply("no answer within %d seconds; it may still be working" % timeout, True)
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                self._note_silence(info)
                raise _LostReply("no answer within %d seconds" % timeout, True)
            if isinstance(reason, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                raise _LostReply("the connection broke")
            raise _Refused()
        except ConnectionRefusedError:
            raise _Refused()
        except (
            ConnectionResetError,
            ConnectionAbortedError,
            BrokenPipeError,
            http.client.RemoteDisconnected,
            http.client.IncompleteRead,
            http.client.BadStatusLine,
        ) as exc:
            raise _LostReply("the connection broke: %s" % (exc.__class__.__name__,))
        except ConnectionError:
            raise _Refused()
        answer = bridge_core.decode_result(body)
        if answer["text"] == bridge_core.UNREADABLE and not body:
            raise _LostReply("an empty answer")
        return answer


# help that needs no design and no FreeCAD: answered here while a call calculates
LOCAL = ("get_help", core_set.FIND) + tuple(mcp_core.docs_core.TOOLS)


def _local_tool(_name, args):
    topic = args.get("tool") or args.get("topic") or "overview"
    if topic != "tools" and topic not in catalog.HELP and catalog.tool(topic) is None:
        return bridge_core.error_result("There is no help topic or tool called %r." % topic)
    return bridge_core.result(catalog.help_text(topic))


def _reads_only(message):
    """A message that is answered from the documents, without Fission 180."""
    if message.get("method") == "resources/read":
        return True
    return (message.get("params") or {}).get("name") in LOCAL


def _call_key(message):
    """(tool, what tells a call from another one: its tool and arguments)."""
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    name, args = mcp_core.called(params)
    return name, json.dumps([name, args], sort_keys=True, default=str)


def progress_token(message):
    """The progressToken a request asked for (params._meta.progressToken: a string or an
    integer), or None."""
    params = message.get("params") if isinstance(message, dict) else None
    meta = params.get("_meta") if isinstance(params, dict) else None
    token = meta.get("progressToken") if isinstance(meta, dict) else None
    if isinstance(token, bool) or not isinstance(token, (str, int)):
        return None
    return token


def progress_message(name, seconds, status, call_id):
    """The words of one progress notification for the call `call_id` (tool `name`) after
    `seconds`, from Fission 180's /status answer (None: it cannot tell)."""
    if status and status.get("working") and status.get("call_id") == call_id:
        doing = progress.doing_words(status.get("what"), status.get("done"), status.get("total"))
        head = "Fission 180 is %s %s (%s)" % (
            "stopping" if status.get("stopping") else "working on",
            name,
            progress.seconds_words(seconds),
        )
        return head + (": " + doing if doing else "")
    if status and status.get("working"):
        return "Fission 180 is still busy with %s (%s); %s waits for it (%s)" % (
            status.get("tool") or "another call",
            progress.seconds_words(status.get("seconds") or 0),
            name,
            progress.seconds_words(seconds),
        )
    return "Fission 180: %s (%s)" % (name, progress.seconds_words(seconds))


class _Progress(threading.Thread):
    """Sends progress notifications for one tool call until finish() (never after it)."""

    def __init__(self, server, active):
        threading.Thread.__init__(self, name="fission180-mcp-progress", daemon=True)
        self.server = server
        self.active = active
        self.gate = threading.Lock()
        self.over = threading.Event()
        self.began = time.monotonic()
        self.sent = 0.0  # the progress value of the last notification (it must grow)
        self.count = 0

    def run(self):
        wait = PROGRESS_FIRST
        while not self.over.wait(wait):
            wait = PROGRESS_EVERY
            try:
                status = self.server.status() if self.server.status is not None else None
            except Exception:
                status = None
            seconds = time.monotonic() - self.began
            text = progress_message(self.active["name"], seconds, status, self.active["call_id"])
            with self.gate:
                if self.over.is_set():
                    return
                self.sent = max(round(seconds, 1), round(self.sent + 0.1, 1))
                self.count += 1
                self.server.send(
                    {
                        "jsonrpc": "2.0",
                        "method": "notifications/progress",
                        "params": {
                            "progressToken": self.active["token"],
                            "progress": self.sent,
                            "message": text,
                        },
                    }
                )

    def finish(self):
        with self.gate:
            self.over.set()


class Server:
    """Reads MCP messages from stdin and writes answers to stdout. This thread only reads, so an
    AI app always gets an answer; tool calls run one at a time on a worker thread (Fission 180
    does one step at a time anyway).

    status() -> what Fission 180 is doing and stop(call_id, reason) (BridgeClient's, or
    keeper.Keeper's), close() at the end. call_ids: call_tool takes call_id= (each call's own
    id, which a stop names).

    While a call calculates (2026-12-22, one of 40 minutes had left Claude with a dead program):
      * another call waits until the first has run for BUSY_WAIT, then hears what runs, on which
        design, for how long, and what can be done; the documentation is answered at once;
      * undo stops it and waits until it is over: "as before that call" is what undo gives in any
        case. After a call that changes nothing (a collision check) the last change is then taken
        back as ever. (No tool or argument of its own: nothing more for every AI to read);
      * a call still running after EARLY seconds is answered with that, before AI apps give up
        (TOLD_EARLY for one that gets progress notifications: it is not blind). It goes on. The
        same call again waits for its result, and any other later answer carries it."""

    def __init__(
        self, call_tool, stdin, stdout, version, status=None, stop=None, call_ids=False, close=None
    ):
        self.call_tool = call_tool
        self.stdin = stdin
        self.stdout = stdout
        self.version = version
        self.status = status
        self.stop = stop
        self.close = close
        self.call_ids = call_ids
        self.lock = threading.Lock()
        self.jobs = queue.Queue()
        self.cancelled = set()  # ids of tool calls the AI app cancelled (notifications/cancelled)
        self.answered = set()  # ids of waiting calls that were told Fission 180 is busy
        # the tools/call being worked on: {id, call_id, name, key, token, cancelled, began, told,
        # over}
        self.active = None
        self.kept = None  # the result of a call answered early: {key, name, seconds, reply}
        self.session = secrets.token_hex(4)  # (call ids unique across servers on one bridge)
        self.beside = []  # threads that answer from the documents while a call runs
        self.worker = threading.Thread(target=self._work, name="fission180-mcp-calls", daemon=True)

    def send(self, message):
        if message is None:
            return
        data = mcp_core.encode(message)
        with self.lock:
            try:
                self.stdout.write(data)
                self.stdout.flush()
            except Exception as exc:
                log("[Fission 180] MCP: could not write an answer: %s" % exc)

    def answer(self, message):
        self.send(mcp_core.handle(message, self.call_tool, self.version, log))

    def _say(self, ident, text, is_error=True):
        result = mcp_core.tool_result(text, is_error=is_error)
        self.send({"jsonrpc": "2.0", "id": ident, "result": result})

    # -- a call comes in (the reading thread) ----------------------------------------------------
    def arrived(self, message):
        """A tools/call: queued, or answered beside the one that runs."""
        name, key = _call_key(message)
        ident = message.get("id")
        with self.lock:
            active, kept = self.active, self.kept
            if kept is not None and active is None and kept["key"] == key:
                self.kept = None
            else:
                kept = None
        if kept is not None:  # (asked again for the result it was told would come)
            self.send(dict(kept["reply"], id=ident))
            return
        if active is not None and active["name"] != "ask_person":
            ran = time.monotonic() - active["began"]
            if name == "undo" and self.stop is not None and ran > UNDO_STOPS:
                self._aside(self._undo_stops, ident, active)
                return
            if active["told"] and active["key"] == key:
                self._aside(self._same_again, ident, active)
                return
            if name in LOCAL:
                beside = [t for t in self.beside if t.is_alive()]
                self.beside = beside + [self._aside(self.answer_here, message)]
                return
        self.jobs.put(message)
        if active is not None:
            self._aside(self._busy, ident, name)

    def _aside(self, work, *args):
        def run():
            try:
                work(*args)
            except Exception as exc:
                log("[Fission 180] MCP: %s" % exc)

        thread = threading.Thread(target=run, name="fission180-mcp-aside", daemon=True)
        thread.start()
        return thread

    def answer_here(self, message):
        self.send(mcp_core.handle(message, _local_tool, self.version, log))

    def _busy(self, ident, name):
        """A call waits in the queue: told so once the one before it runs for BUSY_WAIT."""
        while True:
            with self.lock:
                active = self.active
                waits = any(m is not None and m.get("id") == ident for m in self.jobs.queue)
                if not waits or ident in self.cancelled:
                    return
                ran = time.monotonic() - active["began"] if active is not None else 0.0
                late = active is not None and active["name"] != "ask_person" and ran >= BUSY_WAIT
                if late:
                    self.answered.add(ident)
            if late:
                break
            time.sleep(0.05)
        text = bridge_core.calculating_text(name, self._facts(active))
        self._say(ident, text)

    def _facts(self, active):
        """{tool, seconds, design, doing, reads, told} of the call that runs."""
        try:
            status = (self.status() if self.status is not None else None) or {}
        except Exception:
            status = {}
        mine = status.get("call_id") in (None, active["call_id"])
        if status.get("design"):
            self.design = status["design"]
        doing = progress.doing_words(status.get("what"), status.get("done"), status.get("total"))
        if status.get("restoring"):
            doing = "first the designs are brought back: step " + doing
        return {
            "tool": active["name"],
            "seconds": time.monotonic() - active["began"],
            "design": getattr(self, "design", ""),
            "doing": doing if mine else "",
            "reads": not catalog.changes_design(active["name"]),
            "told": bool(active.get("told")),
        }

    def _undo_stops(self, ident, active):
        name = active["name"]
        seconds = time.monotonic() - active["began"]
        self.stop(active["call_id"], progress.UNDO_CALLED)
        if active["over"].wait(UNDO_WAIT):
            with self.lock:
                self.kept = None
            stopped = "Stopped %s after %s" % (name, progress.seconds_words(seconds))
            reads = not catalog.changes_design(name)
            if active["cut"] and not reads:
                self._say(ident, stopped + ": the design is as it was before it.", is_error=False)
            else:  # (a check, or it finished in that very moment: undo has something to undo)
                lead = stopped + " (it had changed nothing). " if active["cut"] else ""
                self.jobs.put({"jsonrpc": "2.0", "id": ident, "method": "tools/call", "lead": lead,
                               "params": {"name": "undo", "arguments": {}}})  # fmt: skip
            return
        self._say(ident, bridge_core.not_stopped_text(self._facts(active)))

    def _same_again(self, ident, active):
        """The call that was answered early is asked for again: its result, when it comes."""
        if active["over"].wait(EARLY):
            with self.lock:
                kept, self.kept = self.kept, None
            if kept is not None:
                self.send(dict(kept["reply"], id=ident))
                return
        self._say(ident, bridge_core.still_text(self._facts(active)), is_error=False)

    # -- the calls, one by one (the worker thread) -----------------------------------------------
    def _work(self):
        while True:
            message = self.jobs.get()
            if message is None:
                return
            with self.lock:
                ident = message.get("id")
                told = ident in self.answered
                self.answered.discard(ident)
                skip = ident in self.cancelled
                self.cancelled.discard(ident)
            if told:
                continue
            if skip:  # (the AI app gave up on it: not sent to Fission 180, and not answered)
                log("[Fission 180] MCP: call %s cancelled by the AI app, not run" % (ident,))
                continue
            self.tool_call(message)

    def tool_call(self, message):
        """One tools/call: answered (with progress notifications while it runs when it asked
        for them), or not answered when the AI app cancelled it meanwhile (MCP: a cancelled
        request gets no answer)."""
        name, key = _call_key(message)
        ident = message.get("id")
        active = {
            "id": ident,
            "call_id": "%s-%s" % (self.session, ident),
            "name": name if isinstance(name, str) else "the call",
            "key": key,
            "reads": _reads_only(message),
            "token": progress_token(message),
            "cancelled": False,
            "began": time.monotonic(),
            "told": False,  # answered early: what comes now is kept
            "cut": False,  # stopped, its change taken back
            "over": threading.Event(),
        }
        with self.lock:
            self.active = active
        ticker = None
        if active["token"] is not None and self.status is not None:
            ticker = _Progress(self, active)
            ticker.start()
        early = threading.Timer(
            EARLY if active["token"] is None else TOLD_EARLY, self._tell_early, (active,)
        )
        early.daemon = True
        early.start()
        call_id = active["call_id"]

        def call(name, args):
            answer = (
                self.call_tool(name, args, call_id=call_id)
                if self.call_ids
                else self.call_tool(name, args)
            )
            text = answer.get("text") if isinstance(answer, dict) else ""
            active["cut"] = str(text).startswith("Stopped after")
            if message.get("lead") and isinstance(answer, dict):  # (what undo stopped first)
                answer = dict(answer, text=message["lead"] + str(text))
            return self._with_kept(answer)

        reply = None
        try:
            reply = mcp_core.handle(message, call, self.version, log)
        finally:
            early.cancel()
            if ticker is not None:
                ticker.finish()
            with self.lock:
                self.active = None
                cancelled = active["cancelled"]
                self.cancelled.discard(ident)
                told = active["told"]
                if told and not cancelled and reply is not None:
                    self.kept = {
                        "key": key,
                        "name": active["name"],
                        "seconds": time.monotonic() - active["began"],
                        "reply": reply,
                    }
            active["over"].set()
        if cancelled:
            log("[Fission 180] MCP: call %s was cancelled by the AI app: no answer" % (ident,))
        elif not told:
            self.send(reply)

    def _tell_early(self, active):
        if self.status is None or active["name"] == "ask_person":
            return
        text = bridge_core.still_text(self._facts(active))
        with self.lock:
            if self.active is not active or active["cancelled"]:
                return
            active["told"] = True
        self._say(active["id"], text, is_error=False)

    def _with_kept(self, answer):
        """The answer with the result of a call that was answered before it was finished."""
        with self.lock:
            kept, self.kept = self.kept, None
        if kept is None or not isinstance(answer, dict):
            return answer
        content = (kept["reply"].get("result") or {}).get("content") or []
        text = " ".join(c["text"] for c in content if c.get("type") == "text")
        lead = "%s finished after %s: %s" % (
            kept["name"], progress.seconds_words(kept["seconds"]), text)  # fmt: skip
        return dict(answer, text=lead.rstrip() + "\n\n" + str(answer.get("text") or ""))

    def cancel(self, message):
        """notifications/cancelled: a tool call still waiting here is not run (MCP: no answer
        is sent for it). The one Fission 180 is working on is stopped, its change taken back,
        and gets no answer either."""
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        ident = params.get("requestId")
        if ident is None:
            return
        with self.lock:
            if len(self.cancelled) > 1000:  # (ids of calls answered long ago)
                self.cancelled.clear()
            self.cancelled.add(ident)
            active = self.active if self.active is not None and self.active["id"] == ident else None
            if active is not None:
                active["cancelled"] = True
        if active is not None and self.stop is not None:
            reason = params.get("reason")
            why = "the AI app cancelled it" + (
                " (%s)" % reason if isinstance(reason, str) and reason else ""
            )
            self._aside(self._stop_there, active["call_id"], why)

    def _stop_there(self, call_id, why):
        answer = self.stop(call_id, why)
        log("[Fission 180] MCP: asked Fission 180 to stop %s: %s" % (call_id, answer))

    def run(self):
        # wave 8, ai-behaviour: a call on the worker may ask the AI app (ask_person's form)
        mcp_core.set_sender(self.send, self.cancelled)
        self.worker.start()
        while True:
            try:
                line = self.stdin.readline()
            except Exception as exc:
                log("[Fission 180] MCP: reading stdin failed: %s" % exc)
                break
            if not line:
                break  # EOF: the AI app closed the connection
            try:
                message, error = mcp_core.parse_line(line)
                method = message.get("method") if isinstance(message, dict) else None
                if error is not None:
                    self.send(error)
                elif method == "tools/call":
                    self.arrived(message)
                elif method == "resources/read" and _reads_design(message):  # (in its turn)
                    self.jobs.put(message)
                    self._aside(self._busy, message.get("id"), "resources/read")
                elif method == "notifications/cancelled":
                    self.cancel(message)
                elif message is not None:
                    self.answer(message)
            except Exception as exc:
                log("[Fission 180] MCP: could not handle a message: %s" % exc)
        self._closed()

    def _closed(self):
        """The AI app is gone, or a script that sent all it had: what reads the documentation is
        still answered, a change that waits is not run, a call that runs is given a moment, then
        ended."""
        waiting = []
        while True:
            try:
                waiting.append(self.jobs.get_nowait())
            except queue.Empty:
                break
        for message in waiting:
            if message.get("method") != "tools/call" or _reads_only(message):
                self.jobs.put(message)
        self.jobs.put(None)
        end, stopped = time.monotonic() + TIMEOUT + 5, None
        while self.worker.is_alive() and time.monotonic() < end:
            active = self.active
            if active is None or active is stopped or active["reads"] or not self.stop:
                self.worker.join(0.05)
            elif not active["over"].wait(CLOSE_WAIT):
                stopped = active
                self.stop(active["call_id"], "the AI app closed the connection")
                end = time.monotonic() + STOP_WAIT
        for thread in self.beside:  # (questions about the documents, asked while a call ran)
            thread.join(TIMEOUT)
        if self.close is not None:
            self.close()


def _reads_design(message):
    """Whether a resources/read needs Fission 180 (the documentation is read here, at once)."""
    params = message.get("params")
    uri = str(params.get("uri") if isinstance(params, dict) else "")
    return uri.startswith(("fission180://design", "fission180://step/"))


def _arguments(argv):
    """Our arguments (FreeCAD's command-line program passes them after --pass)."""
    return [a for a in argv if a != "--pass"]


def main(argv=None, stdin=None, stdout=None):
    parser = argparse.ArgumentParser(description="Fission 180's MCP server (stdio).")
    parser.add_argument("--bridge-file", help="path of Fission 180's bridge.json")
    parser.add_argument(
        "--bridge",
        action="store_true",
        help="forward the tools to the running Fission 180 (the default)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="run the tools in this process (needs FreeCAD's command-line program)",
    )
    parser.add_argument(
        "--allow-overwrite",
        action="store_true",
        help="headless: tools may replace files that exist",
    )
    parser.add_argument(
        "--tools",
        choices=core_set.SETTINGS,
        default=os.environ.get(core_set.ENVIRONMENT) or "auto",
        help="which tools to list: all; core, the most used ones with find_tools and "
        "call_tool for the others; auto (default): all for Claude's apps, which load tools on "
        "demand, core for the others",
    )
    raw = sys.argv[1:] if argv is None else argv
    if argv is None:
        for i, item in enumerate(sys.argv):  # under freecadcmd: what follows this file
            if os.path.abspath(item) == os.path.abspath(__file__):
                raw = sys.argv[i + 1 :]
                break
    options = parser.parse_args(_arguments(raw))
    mcp_core.set_tools(options.tools)
    if options.headless and (options.bridge or options.bridge_file):
        log("[Fission 180] MCP: --headless runs the tools here; it takes no bridge options")
        return 2
    if options.headless:
        return _main_headless(options, stdin, stdout)
    stdin = stdin if stdin is not None else sys.stdin.buffer
    stdout = stdout if stdout is not None else sys.stdout.buffer
    client = BridgeClient(options.bridge_file)
    log("[Fission 180] MCP server %s started" % _version())
    try:
        Server(
            client.call_tool,
            stdin,
            stdout,
            _version(),
            status=client.status,
            stop=client.stop,
            call_ids=True,
        ).run()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        log("[Fission 180] MCP server stopped: %s" % exc)
        return 1
    log("[Fission 180] MCP server stopped")
    return 0


def _main_headless(options, stdin=None, stdout=None):
    try:
        import FreeCAD  # noqa: F401
    except ImportError:
        log(
            "[Fission 180] MCP: --headless needs FreeCAD: start it with tools/fission180/fission180-cli "
            "mcp --headless (or freecadcmd fission180_mcp.py --pass --headless)"
        )
        return 2
    from fission180 import pattern_progress
    from fission180.ai import headless, keeper

    stdin = stdin if stdin is not None else sys.stdin.buffer
    stdout = stdout if stdout is not None else headless.take_stdout()
    program = pattern_progress._freecad_cmd()
    if program is None:
        log("[Fission 180] MCP: FreeCAD's command-line program was not found")
        return 2
    command = [program, os.path.join(_HERE, "worker.py")]
    client = keeper.Keeper(command, options.allow_overwrite, log)
    log("[Fission 180] MCP server %s started (headless: the tools run beside it)" % _version())
    try:
        Server(
            client.call_tool,
            stdin,
            stdout,
            _version(),
            status=client.status,
            stop=client.stop,
            call_ids=True,
            close=client.close,
        ).run()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        log("[Fission 180] MCP server stopped: %s" % exc)
        return 1
    finally:
        client.close()
    log("[Fission 180] MCP server stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
elif len(sys.argv) > 1 and os.path.abspath(sys.argv[1]) == os.path.abspath(__file__):
    _code = main()  # run as a script by FreeCAD's command-line program
    try:
        sys.stderr.flush()
    except Exception:
        pass
    os._exit(_code or 0)
