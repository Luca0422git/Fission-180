# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI calls that hang (fission180/ai/journal.py says why it is done like this): what is done again
from a journal, the server that answers while a call runs, and the nurse beside the window, with
stand-ins for Fission 180. The real programs: Fission180Tests/headless/hang_check.py and the
scenario ai_call_hangs. Pure Python."""

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180.ai import bridge_core, fission180_mcp, journal, leash, nurse  # noqa: E402


def call(n, tool="extrude", s=0.1, ok=True, args=None):
    return [
        {"k": "begin", "n": n, "tool": tool, "args": args or {}},
        {"k": "end", "n": n, "ok": ok, "s": s},
    ]


class Plan(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(journal.drop, self.folder)
        self.copy = os.path.join(self.folder, "A.FCStd")
        open(self.copy, "w").close()

    def base(self, n, **more):
        return dict({"k": "base", "n": n, "copies": [{"copy": self.copy}], "active": "A"}, **more)

    def test_finished_calls_are_done_again(self):
        rows = call(1) + call(2, ok=False) + call(3, "run_steps", ok=False) + call(4)[:1]
        base, calls, undo = journal.plan(rows)
        self.assertIsNone(base)
        self.assertEqual([c["n"] for c in calls], [1, 3])  # (3: the steps before the bad one)
        self.assertTrue(undo)

    def test_a_copy_saves_long_work(self):
        rows = call(1, s=30) + [self.base(1)] + call(2, s=15) + [self.base(2)] + call(3)
        base, calls, undo = journal.plan(rows)
        self.assertEqual((base["n"], [c["n"] for c in calls], undo), (1, [2, 3], False))
        os.remove(self.copy)  # (a copy that is gone: everything again)
        self.assertEqual([c["n"] for c in journal.plan(rows)[1]], [1, 2, 3])

    def test_what_the_person_did_is_in_the_copy_or_nothing_comes_back(self):
        rows = call(1) + [self.base(1, must=True)] + call(2)
        base, calls, _undo = journal.plan(rows)
        self.assertEqual((base["n"], [c["n"] for c in calls]), (1, [2]))
        self.assertEqual(journal.plan(rows + [{"k": "gap", "n": 2}] + call(3))[:2], (None, []))

    def test_a_stopped_call_that_had_just_finished(self):
        self.assertEqual(journal.plan(call(1) + [{"k": "void", "n": 1}])[1], [])

    def test_a_file_that_was_saved_over(self):
        book = journal.Journal(self.folder)
        path = os.path.join(self.folder, "Mine.FCStd")
        with open(path, "w") as handle:
            handle.write("as it was opened")
        n = book.begin("open_design", {"path": path})
        book.end(n, True, 0.1)
        n = book.begin("save", {})
        book.keep(path)
        with open(path, "w") as handle:
            handle.write("as it was saved")
        book.end(n, True, 0.1)
        opened = journal.plan(journal.rows(self.folder))[1][0]
        self.assertEqual(opened["asked"]["path"], path)
        self.assertEqual(os.path.basename(opened["args"]["path"]), "Mine.FCStd")
        with open(opened["args"]["path"]) as handle:
            self.assertEqual(handle.read(), "as it was opened")

    def test_a_line_cut_off_by_a_kill(self):
        with open(os.path.join(self.folder, journal.FILE), "w") as handle:
            handle.write(json.dumps(call(1)[0]) + '\n{"k": "end", "n')
        self.assertEqual(journal.unfinished(journal.rows(self.folder))["n"], 1)

    def test_what_a_dead_session_left(self):
        with mock.patch.dict(os.environ, {journal.ENVIRONMENT: self.folder}):
            mine, theirs = journal.new_folder(), journal.new_folder()
            dead = subprocess.Popen([sys.executable, "-c", ""])
            dead.wait()
            for folder, pid in ((mine, dead.pid), (theirs, os.getpid())):
                book = journal.Journal(folder)
                book.start(pid, 0, "headless")
                book.end(book.begin("extrude", {}), True, 0.1)
            self.assertEqual(journal.left_behind(), mine)
            old = time.time() - 2 * journal.OLD
            os.utime(os.path.join(mine, journal.FILE), (old, old))
            self.assertIsNone(journal.left_behind())
            self.assertFalse(os.path.exists(mine))


class Slow:
    """Stands in for Fission 180: a call runs until it is let go, or stopped."""

    def __init__(self):
        self.go, self.stopped, self.ran = threading.Event(), None, []

    def call_tool(self, name, args, call_id=None):
        self.ran.append(name)
        if name in ("extrude", "interference"):
            self.go.wait(20)
        if self.stopped and name != "undo":
            return bridge_core.error_result("Stopped after 1 s: %s did not finish." % name)
        return bridge_core.result("Done: %s." % name)

    def status(self):
        return {"working": True, "design": "Tag", "what": "faces", "done": 1, "total": 3}

    def stop(self, _call_id, reason):
        self.stopped = reason
        self.go.set()


class Answers(unittest.TestCase):
    def setUp(self):
        self.slow, self.out = Slow(), io.BytesIO()
        for name, value in (("BUSY_WAIT", 0.3), ("UNDO_STOPS", 0.1), ("EARLY", 0.6)):
            patch = mock.patch.object(fission180_mcp, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.server = fission180_mcp.Server(
            self.slow.call_tool, None, self.out, "1", self.slow.status, self.slow.stop, True
        )
        self.server.worker.start()
        self.addCleanup(self.slow.go.set)
        self.addCleanup(self.server.jobs.put, None)

    def ask(self, ident, name, args=None):
        params = {"name": name, "arguments": args or {}}
        self.server.arrived(
            {"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": params}
        )

    def answer(self, ident, seconds=5.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for line in self.out.getvalue().splitlines():
                message = json.loads(line)
                if message.get("id") == ident:
                    return message["result"]["content"][0]["text"]
            time.sleep(0.01)
        return None

    def begin(self, tool="extrude", args=None):
        self.ask(1, tool, args or {"profile": "Sketch1", "distance": 5})
        end = time.monotonic() + 5
        while not self.slow.ran and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.35)

    def test_another_call_hears_what_runs(self):
        self.begin()
        self.ask(2, "inspect_design")
        text = self.answer(2, 1.0)
        self.assertIn("extrude has been calculating for", text)
        self.assertIn("on 'Tag' (faces 1 of 3)", text)
        self.slow.go.set()
        self.answer(1)
        self.assertEqual(self.slow.ran, ["extrude"])  # (it is not run later either)

    def test_help_does_not_wait(self):
        self.begin()
        self.ask(2, "get_help", {"topic": "hole"})
        self.assertIn("Drill", self.answer(2, 1.0))

    def test_a_short_call_is_waited_for(self):
        self.ask(1, "extrude", {"profile": "Sketch1", "distance": 5})
        self.ask(2, "inspect_design")
        self.slow.go.set()
        self.assertEqual(self.answer(2), "Done: inspect_design.")

    def test_undo_stops_it(self):
        self.begin()
        self.ask(2, "undo")
        self.assertIn("Stopped extrude", self.answer(2))
        self.assertEqual(self.slow.ran, ["extrude"])

    def test_undo_of_a_check_stops_it_then_undoes(self):
        """A collision check changes nothing: undo only stopped it, and the last change stayed
        (2026-12-28)."""
        self.begin("interference", {"include_coincident": False})
        self.ask(2, "inspect_design")
        self.assertIn(
            "call undo: it stops interference, then takes back the last change", self.answer(2, 1.0)
        )
        self.ask(3, "undo")
        self.assertRegex(
            self.answer(3), r"^Stopped interference after \d s \(it had changed nothing\)\. Done: undo"
        )
        self.assertIn("Stopped after", self.answer(1))
        self.assertEqual(self.slow.ran, ["interference", "undo"])

    def test_undo_waits_for_the_end_of_a_long_calculation(self):
        """It said "not stopped" after ten seconds; the call was over a moment later."""
        self.begin()

        def stop(_id, reason):
            self.slow.stopped = reason
            threading.Timer(0.5, self.slow.go.set).start()

        self.server.stop = stop
        with mock.patch.object(fission180_mcp, "STOP_WAIT", 0.1):
            self.ask(2, "undo")
            self.assertIn("Stopped extrude", self.answer(2))

    def test_undo_says_when_nothing_was_undone(self):
        self.begin()
        self.server.stop = lambda _id, _why: None
        with mock.patch.object(fission180_mcp, "UNDO_WAIT", 0.1):
            self.ask(2, "undo")
            self.assertIn("Nothing was undone yet: extrude was asked to stop", self.answer(2))

    def test_undo_of_a_call_that_just_finished_undoes_it(self):
        self.begin()
        self.server.stop = lambda _id, _why: self.slow.go.set()
        self.ask(2, "undo")
        self.assertEqual(self.answer(2), "Done: undo.")

    def test_a_long_call_is_answered_early_and_its_result_comes_later(self):
        self.begin()
        self.assertIn("Not finished yet: extrude", self.answer(1))
        self.ask(2, "extrude", {"profile": "Sketch1", "distance": 5})
        self.slow.go.set()
        self.assertEqual(self.answer(2), "Done: extrude.")
        self.assertEqual(self.slow.ran, ["extrude"])

    def test_another_call_after_the_early_answer_hears_how_to_wait(self):
        """It said "Ask again later", and an AI asked its other question again and again."""
        self.begin()
        self.ask(2, "inspect_design")
        self.assertIn("Ask again later, or call undo", self.answer(2, 1.0))
        self.assertIn("Not finished yet", self.answer(1))
        self.ask(3, "inspect_design")
        self.assertIn("Call extrude again with the same arguments to wait", self.answer(3, 1.0))

    def test_the_connection_closes(self):
        """What reads the documentation is still answered (a script that sent all it had), a
        change that waits is not run, the one that runs is ended."""
        self.begin()
        self.ask(2, "primitive")
        self.server.jobs.put(  # (as if it had come before the first call began)
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_help", "arguments": {"topic": "hole"}},
            }
        )
        began = time.monotonic()
        self.server._closed()
        self.assertLess(time.monotonic() - began, 2.0)
        self.assertIn("closed the connection", self.slow.stopped)
        self.assertNotIn("primitive", self.slow.ran)
        self.assertIsNotNone(self.answer(3, 1.0))

    def test_or_with_the_next_answer(self):
        self.begin()
        self.assertIn("Not finished yet", self.answer(1))
        self.slow.go.set()
        end = time.monotonic() + 5
        while self.server.kept is None and time.monotonic() < end:
            time.sleep(0.01)
        self.ask(2, "inspect_design")
        text = self.answer(2)
        self.assertIn("extrude finished after", text)
        self.assertIn("Done: inspect_design.", text)


WINDOW = """
import json, os, sys, time
folder = os.environ.get("FISSION180_AI_RESTORE")
if folder:
    with open(os.path.join(folder, "ready.part"), "w") as handle:
        json.dump({"pid": os.getpid()}, handle)
    os.replace(os.path.join(folder, "ready.part"), os.path.join(folder, "ready.json"))
time.sleep(60)
"""


@unittest.skipIf(os.name == "nt", "the stand-in window is a script")
class Nurse(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(journal.drop, self.folder)
        self.program = os.path.join(self.folder, "window")
        with open(self.program, "w") as handle:
            handle.write("#!%s\n%s" % (sys.executable, WINDOW))
        os.chmod(self.program, 0o700)
        self.window = subprocess.Popen([self.program])
        self.addCleanup(self.window.wait)
        self.addCleanup(self.window.kill)
        nurse.write(self.folder, "window.json", {"pid": self.window.pid, "program": self.program})
        self.nurse = nurse.Nurse(self.folder)

    def runs(self, covered=True, reads=False):
        call = {"tool": "press_pull", "id": "a-1", "at": time.time(), "covered": covered}
        call["reads"] = reads
        nurse.write(self.folder, "running.json", call)
        open(os.path.join(self.folder, "alive"), "w").close()

    def look(self, until, seconds=10.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.nurse.look()
            if until():
                return True
            time.sleep(0.02)
        return False

    def started_again(self):
        window = nurse.read(self.folder, "window.json")
        if self.nurse.new is not None or window["pid"] == self.window.pid:
            return False
        self.addCleanup(self.nurse_ends, window["pid"])
        return True

    def nurse_ends(self, pid):
        try:
            os.kill(pid, 9)
        except OSError:
            pass

    def stop(self, ident="a-1", ago=0.0):
        nurse.write(self.folder, "stop.json", {"id": ident, "at": time.time() - ago})

    def test_a_stop_that_is_not_heard_ends_the_window_and_starts_another(self):
        self.runs()
        self.stop()
        self.nurse.look()
        self.assertIsNone(self.window.poll())  # (it gets a moment to stop by itself)
        self.assertTrue(self.look(self.started_again))
        self.assertIn("press_pull was stopped", nurse.read(self.folder, "again.json")["words"])
        self.assertIsNone(nurse.read(self.folder, "stop.json"))

    def test_a_check_gets_longer_to_stop_by_itself(self):
        """It changes nothing, and a new window needs half a minute for a big design."""
        self.runs(reads=True)
        self.stop(ago=2.0)
        self.nurse.look()
        self.assertIsNone(self.window.poll())
        self.stop(ago=60)
        self.assertTrue(self.look(self.started_again))

    def test_nothing_is_ended_when_it_could_not_come_back(self):
        self.runs(covered=False)
        self.stop(ago=60)
        self.nurse.look()
        self.assertIsNone(self.window.poll())

    def test_nor_for_another_call_or_one_that_is_over(self):
        self.runs()
        self.stop("a-0", ago=60)
        self.nurse.look()
        self.assertIsNone(self.window.poll())
        os.remove(os.path.join(self.folder, "running.json"))
        self.stop(ago=60)
        self.nurse.look()
        self.assertIsNone(self.window.poll())
        self.assertIsNone(nurse.read(self.folder, "stop.json"))

    def test_a_window_that_broke_in_a_call_is_started_again(self):
        self.runs()
        self.window.kill()
        self.assertTrue(self.look(self.started_again))
        self.assertIn("ended by itself", nurse.read(self.folder, "again.json")["words"])

    def test_a_window_that_does_not_come_up_is_started_once_more(self):
        """The screen refused the new window right after the old one was ended (one in ten on a
        slow computer): it quit at once, and the design was gone for the AI."""
        first = os.path.join(self.folder, "first")
        with open(self.program, "w") as handle:
            handle.write("#!%s\nimport os\n" % sys.executable)
            handle.write("if not os.path.exists(%r):\n" % first)
            handle.write("    open(%r, 'w').close()\n    os._exit(6)\n%s" % (first, WINDOW))
        self.runs()
        self.window.kill()
        with mock.patch.object(nurse, "AGAIN", 0.05):
            self.assertTrue(self.look(self.started_again))
        self.assertTrue(os.path.exists(first))
        self.assertIn("ended by itself", nurse.read(self.folder, "again.json")["words"])

    def test_nor_for_ever(self):
        with open(self.program, "w") as handle:
            handle.write("#!/bin/sh\nexit 6\n")
        self.runs()
        self.window.kill()
        with mock.patch.object(nurse, "AGAIN", 0.05):
            self.assertTrue(
                self.look(lambda: "failed" in (nurse.read(self.folder, "again.json") or {}))
            )

    def test_what_the_new_window_wrote_of_itself_stays(self):
        """Its own crash marker and recovery copies, not the ended window's: the next end would
        leave the wrong ones, and its window ask about unsaved work with nobody there."""
        ended = nurse.read(self.folder, "window.json")
        own = dict(ended, pid=os.getpid(), marker="its own")
        nurse.write(self.folder, "window.json", own)
        nurse.write(self.folder, "ready.json", {"pid": os.getpid()})
        self.nurse.new = (None, time.time(), 1)
        with mock.patch.object(nurse, "write") as write:
            self.assertTrue(self.nurse.look())
        write.assert_not_called()
        self.assertIsNone(self.nurse.new)

    def test_the_app_is_not_told_of_an_earlier_end(self):
        """The window broke, and its nurse has not looked yet: what it wrote the last time is
        still there (the window's own pid too, on a busy computer)."""
        client = fission180_mcp.BridgeClient()
        client.session = self.folder
        client._bridge = lambda: {"pid": 1}
        old = {"words": "rename was stopped", "at": time.time() - 60}
        nurse.write(self.folder, "again.json", old)
        nurse.write(self.folder, "ready.json", {"pid": self.window.pid})
        self.runs()
        said = []
        waiting = threading.Thread(target=lambda: said.append(client._come_back(time.time() - 1)))
        waiting.start()
        waiting.join(0.5)
        self.assertEqual(said, [])
        self.window.kill()
        self.assertTrue(self.look(self.started_again))
        waiting.join(10)
        self.assertIn("ended by itself", said[0])

    def test_a_call_refused_by_a_window_that_is_just_ending_goes_to_the_new_one(self):
        import socket

        with socket.socket() as nobody:
            nobody.bind(("127.0.0.1", 0))
            port = nobody.getsockname()[1]
        client = fission180_mcp.BridgeClient()
        client.session = self.folder
        old = {"port": port, "key": "k", "pid": 1}
        window = [old, old, old, None]  # (still there for the system, then gone)
        client._bridge = lambda: window.pop(0) if window else dict(old, pid=2)
        client._come_back = lambda since=0.0: "it was started again"
        real = client._send

        def send(info, *rest):
            return {"text": "one body"} if info["pid"] == 2 else real(info, *rest)

        client._send = send
        self.assertEqual(client.call_tool("primitive", {})["text"], "one body")

    def test_a_refused_call_waits_until_the_new_window_has_the_designs(self):
        """The old window was gone when it was looked for again: "none" was taken for the old one,
        and the call went to the new one as soon as that had a line, before it had taken over: it
        asked whether this AI may control it, with nobody there (seen 1 time in 90)."""
        client = fission180_mcp.BridgeClient()
        client.session = self.folder
        said, line = [], [{"port": 1, "key": "k", "pid": 1}]  # (the first look finds the old one)
        nurse.write(self.folder, "again.json", {"words": "it was stopped", "at": time.time()})
        new = {"port": 2, "key": "k", "pid": 2}
        ready = os.path.join(self.folder, "ready.json")

        def bridge():
            if line:
                return line.pop()
            looks.append(1)
            return new if len(looks) > 6 else None  # (it has a line before it is ready)

        def send(info, *_rest):
            if info["pid"] == 1:
                raise fission180_mcp._Refused("refused")
            said.append(os.path.exists(ready))
            return {"text": "one body"}

        looks = []
        client._bridge, client._send = bridge, send
        later = threading.Timer(1.0, nurse.write, (self.folder, "ready.json", {"pid": 2}))
        later.start()
        self.assertEqual(client.call_tool("primitive", {})["text"], "one body")
        self.assertEqual(said, [True])

    def test_a_question_asked_while_it_ends_is_answered_by_the_new_window(self):
        client = fission180_mcp.BridgeClient()
        client.session = self.folder
        client._bridge = lambda: {"pid": 1}
        nurse.write(self.folder, "ready.json", {"pid": 1})
        for tool, name, ok in (
            ("rename", "inspect_design", True),  # (somebody else's call ended it)
            ("inspect_design", "inspect_design", False),  # (it breaks the window itself)
            ("rename", "primitive", False),  # (a change is never done twice)
        ):
            answers = [fission180_mcp._LostReply("gone"), {"text": "one body", "is_error": False}]

            def call(*_args):
                end = {"words": "%s was stopped" % tool, "tool": tool, "at": time.time() + 1}
                nurse.write(self.folder, "again.json", end)
                answer = answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer

            client._call = call
            text = client.call_tool(name, {})["text"]
            self.assertEqual("one body" in text, ok, text)
            self.assertEqual("was stopped" in text, not ok, text)

    def test_the_app_misses_no_end_written_while_it_looks(self):
        client = fission180_mcp.BridgeClient()
        client.session = self.folder
        client._bridge = lambda: {"pid": 1}
        self.runs()
        look, looks = client._session_file, []

        def between(name):  # (the nurse is done right after the first look)
            found = look(name)
            if not looks:
                end = {"words": "rename was stopped", "tool": "rename", "at": time.time()}
                nurse.write(self.folder, "again.json", end)
                nurse.write(self.folder, "ready.json", {"pid": 1})
                nurse.forget(self.folder, "running.json")
            looks.append(name)
            return found

        client._session_file = between
        self.assertIn("rename was stopped", client._come_back())

    def test_one_that_was_closed_is_not(self):
        self.window.kill()
        self.window.wait()
        self.assertFalse(self.nurse.look())
        self.assertFalse(os.path.isdir(self.folder))

    def test_the_person_hears_of_it(self):
        self.runs()
        old = time.time() - nurse.SILENT - 1
        os.utime(os.path.join(self.folder, "alive"), (old, old))
        with mock.patch.object(nurse, "_box") as box:
            self.nurse.look()
            words, stop = box.call_args[0]
            self.assertIn("press_pull has been calculating", words)
            stop()
        self.assertIsNotNone(nurse.read(self.folder, "stop.json"))


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux's way")
class Leash(unittest.TestCase):
    def test_the_program_ends_with_its_starter(self):
        code = (
            "import sys; sys.path.insert(0, %r)\n"
            "from fission180.ai import leash\n"
            "leash.take(); print('up', flush=True)\n"
            "import ctypes; ctypes.PyDLL(None).sleep(60)" % ROOT  # (holds Python as OCC does)
        )
        process = leash.start([sys.executable, "-c", code], dict(os.environ), stdout=-1)
        self.addCleanup(process.stdout.close)
        self.assertEqual(process.stdout.readline(), b"up\n")
        self.assertIsNone(process.poll())
        process.leash.close()
        self.assertEqual(process.wait(5), -9)


if __name__ == "__main__":
    unittest.main()
