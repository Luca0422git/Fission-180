# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless MCP server's side of the program that does the work (worker.py): starts it, hands
it the calls, and ends it when a call is stopped, hangs or breaks. It never calculates itself, so
it always answers. journal.py says why it is two programs. Pure Python."""

import json
import os
import subprocess
import threading
import time

from . import bridge_core, catalog, journal, leash, progress
# no-tr: begin (an AI reads what follows, always in English)

GRACE = 1.0  # seconds a stopped call has to end by itself (Python loops do) before its program is
GRACE_READS = 5.0  # the same for a check, which changes nothing: opening big designs again takes longer
READY = 180.0  # seconds a new program has to be ready, the designs brought back
ENDED = object()


class Keeper:
    """call_tool / status / stop, as fission180_mcp.BridgeClient has them."""

    def __init__(self, command, allow_overwrite=False, log=None):
        self.command = list(command)
        self.allow_overwrite = allow_overwrite
        self.log = log or (lambda text: None)
        self.lock = threading.RLock()
        self.process = None
        self.ready = threading.Event()
        self.answers = {}  # n -> {"event", "answer"}
        self.n = 0
        self.now = None  # {"n", "tool", "id", "started", "stop": reason or None}
        self.doing = None  # the worker's last {"doing"}
        self.restoring = None
        self.design = ""
        self.note = ""  # a sentence the next answer has to carry
        self.closed = False
        left = journal.left_behind()
        if left:
            was = journal.unfinished(journal.rows(left))
            self.note = (
                "The last session was cut off%s. Its designs are open again as after its last "
                "finished step (close_design when they are not wanted)."
                % (" while %s ran" % was["tool"] if was else "")
            )
        self.folder = left or journal.new_folder()
        self._start()

    # -- the program ---------------------------------------------------------------------------
    def _start(self):
        env = dict(
            os.environ,
            FISSION180_AI_WORKER=self.folder,
            FISSION180_AI_FRONT=str(os.getpid()),
            FISSION180_AI_OVERWRITE="1" if self.allow_overwrite else "",
        )
        env.pop("FISSION180_CLI_ARGFILE", None)
        self.ready = threading.Event()
        self.back = {}
        self.restoring = None
        self.began = time.monotonic()
        pipe = subprocess.PIPE
        self.process = leash.start(self.command, env, stdin=pipe, stdout=pipe)
        threading.Thread(
            target=self._listen, args=(self.process, self.ready), daemon=True
        ).start()

    def _listen(self, process, ready):
        """The program's answers, until it is gone."""
        for line in iter(process.stdout.readline, b""):
            try:
                message = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            if "answer" in message:
                self.design = message.get("design") or ""
                waiting = self.answers.get(message.get("n"))
                if waiting is not None:
                    waiting["answer"] = message["answer"]
                    waiting["event"].set()
            elif "doing" in message:
                self.doing = message["doing"]
            elif "restoring" in message:
                self.restoring = message["restoring"]
            elif "ready" in message:
                self.back = message["ready"]
                if self.back.get("designs"):
                    self.design = self.back["designs"][-1]
                ready.set()
        for waiting in list(self.answers.values()):
            if waiting["process"] is process and waiting["answer"] is None:
                waiting["answer"] = ENDED
                waiting["event"].set()

    def _end(self):
        """The program is gone when this returns, whatever it was doing."""
        try:
            self.process.kill()
            self.process.wait(10)
        except Exception as exc:
            self.log("[Fission 180] MCP: ending the program: %s" % exc)

    def _again(self, ran="", take_back=False):
        """A new program with the designs as after the last finished call. True when the call
        `ran` had finished after all, in the very last moment; take_back: it is not kept then."""
        with self.lock:
            if self.closed:
                return False
            self._end()
            found = journal.rows(self.folder)
            last = [r for r in found if r.get("k") == "begin"][-1:]
            finished = bool(last and last[0]["tool"] == ran and not journal.unfinished(found))
            if finished and take_back:
                journal.Journal(self.folder).void(last[0]["n"])
            self._start()
            return finished

    def _wait_ready(self):
        """"" when the program is there, else why not. A program that cannot bring the designs
        back is replaced by an empty one, and the journal is left for a person to look at."""
        for attempt in (0, 1):
            process = self.process
            end = time.monotonic() + READY
            while not self.ready.wait(0.1):
                if process.poll() is not None or time.monotonic() > end:
                    break
            else:
                return ""
            if self.closed:
                return "The connection is closed."
            if attempt == 0:
                self._again()
        lost, self.folder = self.folder, journal.new_folder()
        self._again()
        self.note = (
            "The designs of this session could not be brought back (what was done is written "
            "down in %s). Start with new_design or open_design." % lost
        )
        end = time.monotonic() + READY
        while not self.ready.wait(0.1):
            if self.process.poll() is not None or time.monotonic() > end:
                return "Fission 180's program does not start."
        return ""

    # -- the calls -----------------------------------------------------------------------------
    def call_tool(self, name, args, call_id=None):
        with self.lock:  # (not while stop() puts a new program in its place)
            if self.process.poll() is not None and self.ready.is_set():
                self._again()
                self.note = self.note or (
                    "Fission 180's program had ended by itself and was started again: the designs "
                    "are as after the last finished step."
                )
        why = self._wait_ready()
        if why:
            return bridge_core.error_result(why)
        with self.lock:
            self.n += 1
            n, process = self.n, self.process
            waiting = {"event": threading.Event(), "answer": None, "process": process}
            self.answers[n] = waiting
            self.doing = None
            self.now = {"tool": name, "id": call_id, "started": time.monotonic(), "stop": None}
        now = self.now
        try:
            try:
                self._send({"op": "call", "n": n, "tool": name, "args": args, "id": call_id})
            except OSError:
                waiting["answer"] = ENDED
                waiting["event"].set()
            waiting["event"].wait()
        finally:
            self.answers.pop(n, None)
            self.now = None
        answer = waiting["answer"]
        if answer is ENDED:
            answer = self._broken(name, now)
        return self._noted(answer)

    def _broken(self, name, now):
        seconds = time.monotonic() - now["started"]
        if now["stop"] is not None:  # (stop() ended the program)
            return bridge_core.error_result(progress.stopped_text(name, now["stop"], seconds))
        finished = self._again(name)
        self.log("[Fission 180] MCP: the program ended while it ran %s" % name)
        if finished:
            return bridge_core.error_result(
                "Fission 180 broke down just after %s and was started again. %s was finished, only "
                "its answer is lost: look at the design (inspect_design) before you go on."
                % (name, name)
            )
        return bridge_core.error_result(
            "Fission 180 broke down while it ran %s (after %s) and was started again: nothing of "
            "it was changed, the designs are as before it and Undo works. The same call may "
            "break it again: do it in another way or in smaller steps."
            % (name, progress.seconds_words(seconds))
        )

    def _noted(self, answer):
        if self.back and self.back.get("stopped_at"):
            self.note += " " + journal.not_back_text(self.back["stopped_at"])
        if self.back and not self.back.get("all", True):
            self.note += " Undo goes back %d steps, not further." % self.back.get("calls", 0)
        self.back = {}
        note, self.note = self.note.strip(), ""
        if not note or not isinstance(answer, dict):
            return answer
        return dict(answer, text=note + "\n" + str(answer.get("text") or ""))

    def _send(self, message):
        with self.lock:
            data = json.dumps(message, ensure_ascii=False, default=str) + "\n"
            self.process.stdin.write(data.encode("utf-8"))
            self.process.stdin.flush()

    # -- from the other threads ------------------------------------------------------------------
    def status(self):
        """What is being done now, also while the program itself cannot say."""
        now = self.now
        if now is None:
            if self.ready.is_set():
                return {"working": False, "design": self.design}
            status = {"working": True, "restoring": True, "call_id": None}
            if self.restoring:
                status.update(done=self.restoring[0], total=self.restoring[1])
            return dict(status, seconds=time.monotonic() - self.began, design=self.design)
        told = self.doing if (self.doing or {}).get("call_id") == now["id"] else {}
        return dict(
            told or {},
            working=True,
            tool=now["tool"],
            call_id=now["id"],
            seconds=time.monotonic() - now["started"],
            stopping=now["stop"] is not None,
            design=self.design,
        )

    def stop(self, call_id, reason="the AI app cancelled it"):
        """The call ends within GRACE (GRACE_READS) and a moment, its change taken back."""
        now = self.now
        if now is None or (call_id is not None and now["id"] != call_id):
            return {"stopped": False, "running": False}
        now["stop"] = str(reason)
        try:
            self._send({"op": "stop", "id": now["id"], "reason": now["stop"]})
        except OSError:
            pass
        changes = catalog.changes_design(now["tool"])
        end = time.monotonic() + (GRACE if changes else GRACE_READS)
        while time.monotonic() < end:
            if self.now is not now:
                return {"stopped": True, "running": False, "ended": False}
            time.sleep(0.02)
        self._again(now["tool"], take_back=True)
        return {"stopped": True, "running": False, "ended": True}

    def close(self):
        """The AI app is gone: so is the work, at once, and the journal."""
        self.closed = True
        self._end()
        journal.drop(self.folder)
