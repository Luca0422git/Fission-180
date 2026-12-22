# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/ai/fission180_mcp.py as an AI app runs it: a separate process spoken to over
stdin / stdout, first with Fission 180 not running, then with a fake bridge (http.server on
127.0.0.1) standing in for Fission 180. Runs without FreeCAD."""

import http.server
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180.ai import bridge_core, fission180_mcp, tools_core  # noqa: E402

SCRIPT = os.path.join(ROOT, "fission180", "ai", "fission180_mcp.py")
WAIT = 20  # seconds


class FakeBridge:
    """Answers POST /call like Fission 180's bridge, with a fixed key."""

    def __init__(self, key):
        self.key = key
        self.calls = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                status, reason = bridge_core.check_request(
                    "POST",
                    self.path,
                    self.headers.get(bridge_core.KEY_HEADER),
                    owner.key,
                    self.headers.get("Origin"),
                    length,
                )
                if status != 200:
                    self._send(status, bridge_core.encode_result(bridge_core.error_result(reason)))
                    return
                tool, args = bridge_core.decode_request(self.rfile.read(length))
                owner.calls.append((tool, args))
                if tool == "screenshot":
                    answer = bridge_core.result("the iso view", "iVBORw0KGgo=")
                elif tool == "undo":
                    answer = bridge_core.error_result("Fission 180 is busy: finish the open dialog")
                else:
                    answer = bridge_core.result("1 body, volume 8000 mm3")
                self._send(200, bridge_core.encode_result(answer))

            def _send(self, status, body):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class McpProcess:
    def __init__(self, bridge_file, *arguments, **environment):
        env = dict(os.environ, **environment)
        env[fission180_mcp.ENV_BRIDGE_FILE] = bridge_file
        env["PYTHONIOENCODING"] = "utf-8"
        self.process = subprocess.Popen(
            [sys.executable, SCRIPT, *arguments],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            cwd=tempfile.gettempdir(),
        )
        self.lines = queue.Queue()
        self.stderr = []
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()
        self.next_id = 0

    def _read(self):
        for line in iter(self.process.stdout.readline, b""):
            self.lines.put(line)
        self.lines.put(None)

    def _read_err(self):
        for line in iter(self.process.stderr.readline, b""):
            self.stderr.append(line.decode("utf-8", "replace"))

    def send(self, message):
        self.process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.process.stdin.flush()

    def receive(self):
        line = self.lines.get(timeout=WAIT)
        if line is None:
            raise AssertionError("the server stopped: %s" % "".join(self.stderr))
        return json.loads(line.decode("utf-8"))

    def request(self, method, params=None):
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        reply = self.receive()
        assert reply["id"] == self.next_id, reply
        return reply

    def close(self):
        try:
            self.process.stdin.close()
        except OSError:
            pass
        code = self.process.wait(timeout=WAIT)
        self.process.stdout.close()
        self.process.stderr.close()
        return code


class ServerProcess(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bridge_file = bridge_core.bridge_path(self.tmp.name)
        self.mcp = McpProcess(self.bridge_file)
        self.addCleanup(self.tmp.cleanup)

    def tearDown(self):
        if self.mcp.process.poll() is None:
            self.mcp.close()

    def start(self):
        reply = self.mcp.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "claude-code-test", "version": "1"},
            },
        )
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(reply["result"]["serverInfo"]["name"], "fission180")
        self.mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call(self, name, args=None):
        reply = self.mcp.request("tools/call", {"name": name, "arguments": args or {}})
        return reply["result"]

    def test_without_fission180(self):
        self.start()
        tools = self.mcp.request("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], list(tools_core.TOOL_NAMES))
        result = self.call("get_design")
        self.assertTrue(result["isError"])
        self.assertEqual(result["content"][0]["text"], bridge_core.NOT_RUNNING)
        self.assertEqual(self.mcp.request("ping")["result"], {})
        self.mcp.process.stdin.write(b"{broken\n")
        self.mcp.process.stdin.flush()
        self.assertEqual(self.mcp.receive()["error"]["code"], -32700)
        self.assertEqual(self.mcp.close(), 0)  # EOF: a clean exit
        self.assertTrue(any(line.startswith("[Fission 180]") for line in self.mcp.stderr))

    def test_the_setting_for_a_short_list(self):
        """--tools core, and FISSION180_AI_TOOLS (catalog/core_set.py): also for Claude."""
        listed = []
        for arguments, environment in (
            (("--tools", "core"), {}),
            ((), {"FISSION180_AI_TOOLS": "core"}),
        ):
            self.mcp.close()
            self.mcp = McpProcess(self.bridge_file, *arguments, **environment)
            self.start()
            tools = self.mcp.request("tools/list")["result"]["tools"]
            listed.append([t["name"] for t in tools])
            self.assertIn(
                '"name":"loft"', self.call("find_tools", {"names": ["loft"]})["content"][0]["text"]
            )
            answer = self.call("call_tool", {"tool": "get_design"})
            self.assertEqual(answer["content"][0]["text"], bridge_core.NOT_RUNNING)
        self.assertEqual(listed[0], listed[1])
        self.assertLess(len(listed[0]), 40)
        self.assertEqual(listed[0][-2:], ["find_tools", "call_tool"])

    def test_stale_bridge_file(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(1, "k", child.pid))
        self.start()
        result = self.call("get_design")
        self.assertEqual(result["content"][0]["text"], bridge_core.NOT_RUNNING)

    def test_with_a_fake_fission180(self):
        self.start()
        key = bridge_core.make_key()
        bridge = FakeBridge(key)
        self.addCleanup(bridge.close)
        # Fission 180 starts after the AI app: the file is read on each call
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(bridge.port, key))
        result = self.call("get_design")
        self.assertEqual(
            result,
            {"content": [{"type": "text", "text": "1 body, volume 8000 mm3"}], "isError": False},
        )
        result = self.call("screenshot", {"view": "iso"})
        self.assertEqual(
            result["content"][1], {"type": "image", "data": "iVBORw0KGgo=", "mimeType": "image/png"}
        )
        result = self.call("undo")
        self.assertTrue(result["isError"])
        self.assertIn("busy", result["content"][0]["text"])
        result = self.call("fillet", {"radius": 0, "edges": {"count": 1}})  # never sent
        self.assertTrue(result["isError"])
        self.assertEqual([c[0] for c in bridge.calls], ["get_design", "screenshot", "undo"])
        self.assertEqual(bridge.calls[1][1], {"view": "iso"})

        bridge_core.write_bridge_file(
            self.bridge_file, bridge_core.bridge_info(bridge.port, "wrong-key")
        )
        result = self.call("get_design")
        self.assertTrue(result["isError"])
        self.assertEqual(result["content"][0]["text"], bridge_core.BAD_KEY)
        self.assertEqual(len(bridge.calls), 3)
        self.assertEqual(self.mcp.close(), 0)
        log = "".join(self.mcp.stderr)
        self.assertNotIn(key, log)
        self.assertNotIn("wrong-key", log)


class FlakyBridge:
    """A bridge that reads each request and then hangs up without answering, the first
    `drops` times (a lost reply: Fission 180 may or may not have done the call)."""

    def __init__(self, key, drops):
        self.key = key
        self.drops = drops
        self.calls = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                tool, args = bridge_core.decode_request(self.rfile.read(length))
                owner.calls.append(tool)
                if owner.drops > 0:
                    owner.drops -= 1
                    self.close_connection = True
                    return  # no answer at all
                body = bridge_core.encode_result(bridge_core.result("answered %s" % tool))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class HonestRetries(unittest.TestCase):
    """After a lost reply only read-only tools are asked again; a change is never repeated
    blindly: the answer says it may or may not have been applied (CADCraft's rule)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bridge_file = bridge_core.bridge_path(self.tmp.name)

    def client(self, drops):
        key = bridge_core.make_key()
        bridge = FlakyBridge(key, drops)
        self.addCleanup(bridge.close)
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(bridge.port, key))
        return fission180_mcp.BridgeClient(self.bridge_file, timeout=10, retry_wait=0.01), bridge

    def test_read_only_tools_are_asked_again(self):
        client, bridge = self.client(drops=1)
        answer = client.call_tool("get_design", {})
        self.assertFalse(answer["is_error"], answer)
        self.assertEqual(answer["text"], "answered get_design")
        self.assertEqual(bridge.calls, ["get_design", "get_design"])

    def test_read_only_tools_give_up_after_the_retries(self):
        client, bridge = self.client(drops=10)
        answer = client.call_tool("get_timeline", {})
        self.assertTrue(answer["is_error"])
        self.assertIn("also when asked again", answer["text"])
        self.assertEqual(len(bridge.calls), 1 + fission180_mcp.RETRIES)

    def test_changes_are_never_repeated(self):
        for tool, args in (
            ("extrude", {"profile": "Sketch1", "distance": 5}),
            ("save", {}),
            ("delete_step", {"steps": ["Fillet1"]}),
        ):
            client, bridge = self.client(drops=1)
            answer = client.call_tool(tool, args)
            self.assertTrue(answer["is_error"])
            self.assertIn("may or may not have been applied", answer["text"])
            self.assertIn("inspect the design first", answer["text"])
            self.assertEqual(bridge.calls, [tool])

    def test_not_running_is_not_a_lost_reply(self):
        client = fission180_mcp.BridgeClient(self.bridge_file, timeout=5, retry_wait=0.01)
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(1, "k"))
        answer = client.call_tool("extrude", {"profile": "s", "distance": 1})
        self.assertEqual(answer["text"], bridge_core.NOT_RUNNING)  # refused: never sent


class SlowBridge:
    """A bridge that answers every call after `delay` seconds (Fission 180 busy with a long
    call, like describe_reference on Luca's 3,209-face Relic: 220 s)."""

    def __init__(self, key, delay):
        self.key = key
        self.delay = delay
        self.calls = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(length)
                if self.path.startswith(bridge_core.STATUS_PATH):  # (the bridge's own thread)
                    body = json.dumps(bridge_core.status_answer(None)).encode("utf-8")
                else:
                    tool, args = bridge_core.decode_request(data)
                    owner.calls.append(tool)
                    time.sleep(owner.delay)
                    body = bridge_core.encode_result(bridge_core.result("answered %s" % tool))
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class BusyFission180(unittest.TestCase):
    """While Fission 180 works on a long call, the connector does not pile more work behind
    it: a read-only call that timed out is not asked again, and a call the AI app cancelled
    before it was sent is never sent (Luca's Relic design froze Fission 180 for ten minutes, then
    again for the calls queued behind, 2026-11-13)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bridge_file = bridge_core.bridge_path(self.tmp.name)

    def bridge(self, delay):
        key = bridge_core.make_key()
        bridge = SlowBridge(key, delay)
        self.addCleanup(bridge.close)
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(bridge.port, key))
        return bridge

    def test_a_timed_out_read_only_call_is_not_asked_again(self):
        bridge = self.bridge(delay=2.0)
        client = fission180_mcp.BridgeClient(self.bridge_file, timeout=0.5, retry_wait=0.01)
        answer = client.call_tool("get_design", {})
        self.assertTrue(answer["is_error"])
        self.assertIn("not asked again", answer["text"])
        self.assertEqual(bridge.calls, ["get_design"])

    def test_a_cancelled_call_is_never_sent(self):
        bridge = self.bridge(delay=1.5)
        mcp = McpProcess(self.bridge_file)
        self.addCleanup(mcp.close)
        mcp.request(
            "initialize",
            {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t"}},
        )
        mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        call = {"name": "get_timeline", "arguments": {}}
        mcp.send({"jsonrpc": "2.0", "id": 101, "method": "tools/call", "params": call})
        mcp.send({"jsonrpc": "2.0", "id": 102, "method": "tools/call", "params": call})
        mcp.send(
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 102}}
        )
        mcp.send({"jsonrpc": "2.0", "id": 103, "method": "tools/call", "params": call})
        first, second = mcp.receive(), mcp.receive()
        self.assertEqual([first["id"], second["id"]], [101, 103])  # (no answer for 102)
        self.assertEqual(bridge.calls, ["get_timeline", "get_timeline"])


class LongCallBridge:
    """Fission 180 working on one long call (a 66 MB save: over 2 minutes, the 2026-12-20
    report): /call answers after `delay` seconds; meanwhile /status says it works on that
    call (its call_id) when `says_working`, else on nothing."""

    def __init__(self, key, delay, says_working=True):
        self.key = key
        self.calls = []
        self.current = None
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(length)
                if self.path.startswith(bridge_core.STATUS_PATH):
                    status = None
                    if says_working and owner.current is not None:
                        status = {"tool": owner.current[0], "call_id": owner.current[1]}
                    body = json.dumps(bridge_core.status_answer(status)).encode("utf-8")
                else:
                    tool, _args, call_id = bridge_core.decode_call(data)
                    owner.calls.append(tool)
                    owner.current = (tool, call_id)
                    time.sleep(delay)
                    owner.current = None
                    body = bridge_core.encode_result(bridge_core.result("answered %s" % tool))
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class LongCalls(unittest.TestCase):
    """A call that takes longer than the time-out is waited for while Fission 180 says it is
    still working on that very call (the 2026-12-20 report: "save of the 66 MB design took
    more than 120 s, so the tool reported 'answer lost' even though the save finished")."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bridge_file = bridge_core.bridge_path(self.tmp.name)

    def client(self, **kwargs):
        key = bridge_core.make_key()
        bridge = LongCallBridge(key, **kwargs)
        self.addCleanup(bridge.close)
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(bridge.port, key))
        client = fission180_mcp.BridgeClient(self.bridge_file, timeout=0.5, retry_wait=0.01)
        client.still_every = 0.2
        return client, bridge

    def test_a_long_call_still_worked_on_is_answered(self):
        client, bridge = self.client(delay=2.0)
        answer = client.call_tool("save", {}, call_id="s-1")
        self.assertFalse(answer["is_error"], answer)
        self.assertEqual(answer["text"], "answered save")
        self.assertEqual(bridge.calls, ["save"])

    def test_patience_has_an_end(self):
        client, bridge = self.client(delay=3.0)
        client.patience = 1.0
        answer = client.call_tool("save", {}, call_id="s-2")
        self.assertTrue(answer["is_error"])
        self.assertIn("may or may not have been applied", answer["text"])

    def test_without_word_from_fission180_it_is_lost_as_before(self):
        client, bridge = self.client(delay=2.0, says_working=False)
        answer = client.call_tool("save", {}, call_id="s-3")
        self.assertTrue(answer["is_error"])
        self.assertIn("may or may not have been applied", answer["text"])
        self.assertEqual(bridge.calls, ["save"])


class FrozenBridge:
    """Fission 180 with its window's thread stuck holding all of its Python (a hang inside a
    graphics driver: even the bridge's own thread cannot answer): requests are taken (the
    system accepts the connection) and never answered, /status neither. `status_lives`: the
    bridge's thread still answers /status (Fission 180 alive, only slow: a question waiting for
    the person); /call then answers after `delay` seconds."""

    def __init__(self, key, status_lives=False, delay=None):
        self.key = key
        self.calls = []
        self.release = threading.Event()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                if self.path.startswith(bridge_core.STATUS_PATH):
                    if not status_lives:
                        owner.release.wait(30)
                        return
                    answer = json.dumps(bridge_core.status_answer(None)).encode("utf-8")
                else:
                    tool, _args = bridge_core.decode_request(body)
                    owner.calls.append(tool)
                    if delay is None:
                        owner.release.wait(30)
                        return
                    owner.release.wait(delay)
                    answer = bridge_core.encode_result(bridge_core.result("answered %s" % tool))
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(answer)))
                    self.end_headers()
                    self.wfile.write(answer)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


class FrozenFission180(unittest.TestCase):
    """Luca, 2026-11-23: an AI screenshot froze Fission 180 for good and the AI app only gave
    up after 15 minutes. A window tool (screenshot, set_view, render: well under a second of
    work) whose Fission 180 answers nothing at all, not even a status check, is answered within
    seconds that its window seems stuck; the next call is not even sent while it stays so. A
    Fission 180 that still answers its status is waited for as before."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bridge_file = bridge_core.bridge_path(self.tmp.name)

    def bridge(self, **kwargs):
        key = bridge_core.make_key()
        bridge = FrozenBridge(key, **kwargs)
        self.addCleanup(bridge.close)
        bridge_core.write_bridge_file(self.bridge_file, bridge_core.bridge_info(bridge.port, key))
        return bridge

    def client(self):
        # (the waits made short; TIMEOUT stays long: the answer must not come from it)
        client = fission180_mcp.BridgeClient(self.bridge_file, timeout=60, retry_wait=0.01)
        client.watch_every = 0.1
        client.silent_after = 0.8
        client.status_timeout = 0.2
        return client

    def test_a_stuck_window_call_is_answered_within_seconds(self):
        bridge = self.bridge()
        client = self.client()
        began = time.monotonic()
        answer = client.call_tool("screenshot", {"view": "iso"})
        took = time.monotonic() - began
        self.assertLess(took, 5.0, answer)
        self.assertTrue(answer["is_error"])
        self.assertIn("Fission 180 is not responding", answer["text"])
        self.assertIn("screenshot gave no answer", answer["text"])
        self.assertIn("closed and started again", answer["text"])
        self.assertEqual(bridge.calls, ["screenshot"])  # (sent once, not asked again)
        # the next call is not sent while Fission 180 still answers nothing
        began = time.monotonic()
        answer = client.call_tool("get_design", {})
        self.assertLess(time.monotonic() - began, 5.0, answer)
        self.assertTrue(answer["is_error"])
        self.assertIn("get_design was not sent to it, so nothing was changed", answer["text"])
        self.assertEqual(bridge.calls, ["screenshot"])

    def test_a_living_fission180_is_waited_for(self):
        bridge = self.bridge(status_lives=True, delay=1.5)  # (longer than silent_after)
        answer = self.client().call_tool("screenshot", {})
        self.assertFalse(answer["is_error"], answer)
        self.assertEqual(answer["text"], "answered screenshot")
        self.assertEqual(bridge.calls, ["screenshot"])

    def test_other_tools_wait_as_before(self):
        bridge = self.bridge(status_lives=True, delay=1.0)
        answer = self.client().call_tool("get_design", {})
        self.assertEqual(answer["text"], "answered get_design")
        self.assertEqual(bridge.calls, ["get_design"])

    def test_after_a_time_out_with_no_status_the_next_call_looks_first(self):
        bridge = self.bridge()
        client = self.client()
        client.timeout = 0.5  # (a long non-window call that got no answer)
        answer = client.call_tool("get_timeline", {})
        self.assertIn("not asked again", answer["text"])
        answer = client.call_tool("get_design", {})
        self.assertIn("get_design was not sent to it", answer["text"])
        self.assertEqual(bridge.calls, ["get_timeline"])


class BusyTexts(unittest.TestCase):
    def test_durations(self):
        self.assertEqual(bridge_core.duration_words(4.4), "4 s")
        self.assertEqual(bridge_core.duration_words(220), "3 min 40 s")
        self.assertEqual(bridge_core.duration_words(120), "2 min")

    def test_busy_and_dropped(self):
        text = bridge_core.busy_text("inspect_design", "describe_reference", 95)
        self.assertIn("describe_reference (for 1 min 35 s)", text)
        self.assertIn("inspect_design was not run and nothing was changed", text)
        text = bridge_core.dropped_text("extrude", "describe_reference", 130)
        self.assertIn("busy with describe_reference for 2 min 10 s", text)
        self.assertIn("it is not run later either", text)
        self.assertIn("Fission 180 was busy, so", bridge_core.dropped_text("save", "", 0))

    def test_stuck_texts(self):
        text = bridge_core.stuck_text("screenshot", "taking the picture of the 3D view", 15.2)
        self.assertIn("window got stuck in screenshot (taking the picture of the 3D view", text)
        self.assertIn("for 15 s", text)
        self.assertIn("nothing in the design was changed", text)
        self.assertIn("Do not keep asking", text)
        text = bridge_core.stuck_busy_text("get_design", "screenshot", 75)
        self.assertIn("stuck in screenshot (for 1 min 15 s), so get_design was not run", text)
        self.assertIn("1 min 15 s", bridge_core.frozen_text("render", 75))
        self.assertIn("not sent", bridge_core.frozen_text("extrude", 3, sent=False))
        self.assertEqual(bridge_core.WINDOW_TOOLS, ("screenshot", "set_view", "render"))


class BridgeFileLocation(unittest.TestCase):
    def test_explicit_and_environment(self):
        self.assertEqual(fission180_mcp.find_bridge_file("/x/b.json", env={}), "/x/b.json")
        env = {fission180_mcp.ENV_BRIDGE_FILE: "/y/b.json"}
        self.assertEqual(fission180_mcp.find_bridge_file(None, env=env), "/y/b.json")

    def test_candidates(self):
        with tempfile.TemporaryDirectory() as home:
            share = os.path.join(home, ".local", "share")
            for folder in ("v1-0", "v1-1", "v1-10", "notes"):
                os.makedirs(os.path.join(share, "Fission180", folder))
            dirs = fission180_mcp.candidate_user_data_dirs({}, "linux", home)
            self.assertEqual(
                dirs[:4],
                [
                    os.path.join(share, "Fission180", "v1-10"),
                    os.path.join(share, "Fission180", "v1-1"),
                    os.path.join(share, "Fission180", "v1-0"),
                    os.path.join(share, "Fission180"),
                ],
            )
            self.assertEqual(dirs[-1], os.path.join(share, "FreeCAD"))
            win = fission180_mcp.candidate_user_data_dirs({"APPDATA": "C:/AD"}, "win32", home)
            self.assertEqual(
                win, [os.path.join("C:/AD", "Fission180"), os.path.join("C:/AD", "FreeCAD")]
            )
            mac = fission180_mcp.candidate_user_data_dirs({}, "darwin", home)
            self.assertEqual(
                mac[0], os.path.join(home, "Library", "Application Support", "Fission180")
            )
            custom = fission180_mcp.candidate_user_data_dirs(
                {"FREECAD_USER_DATA": "/data"}, "linux", home
            )
            self.assertEqual(custom[0], "/data")
            path = bridge_core.bridge_path(os.path.join(share, "Fission180", "v1-1"))
            bridge_core.write_bridge_file(path, bridge_core.bridge_info(1, "k"))
            files = fission180_mcp.candidate_bridge_files({}, "linux", home)
            self.assertIn(path, files)


# -- wave 8, ai-behaviour: ask_person's form through the real server (MCP elicitation) ---------
class AskThroughTheApp(unittest.TestCase):
    """The real server asks the AI app (elicitation/create) while its reading thread keeps
    reading, and hands the app's answer back to the waiting tool call; Fission 180 need not run."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mcp = McpProcess(bridge_core.bridge_path(self.tmp.name))
        self.addCleanup(self.tmp.cleanup)

    def tearDown(self):
        if self.mcp.process.poll() is None:
            self.mcp.close()

    def test_the_form_and_its_answer(self):
        reply = self.mcp.request(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {"elicitation": {"form": {}}},
                "clientInfo": {"name": "claude-code-test", "version": "1"},
            },
        )
        self.assertIn("plan_approach", reply["result"]["instructions"][:4096])
        self.mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.mcp.send(
            {
                "jsonrpc": "2.0",
                "id": 41,
                "method": "tools/call",
                "params": {
                    "name": "ask_person",
                    "arguments": {
                        "message": "Before I start:",
                        "questions": [
                            {
                                "id": "editable",
                                "question": "A solid or a timeline?",
                                "default": "solid",
                            }
                        ],
                    },
                },
            }
        )
        create = self.mcp.receive()
        self.assertEqual(create["method"], "elicitation/create")
        self.assertEqual(create["params"]["message"], "Before I start:")
        self.assertIn("editable", create["params"]["requestedSchema"]["properties"])
        self.assertEqual(self.mcp.request("ping")["result"], {})  # (still reading meanwhile)
        self.mcp.send(
            {
                "jsonrpc": "2.0",
                "id": create["id"],
                "result": {"action": "accept", "content": {"editable": "timeline"}},
            }
        )
        result = self.mcp.receive()
        self.assertEqual(result["id"], 41)
        text = result["result"]["content"][0]["text"]
        self.assertIn("A solid or a timeline? timeline", text)

    def test_an_app_without_forms(self):
        self.mcp.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        result = self.mcp.request(
            "tools/call",
            {"name": "ask_person", "arguments": {"questions": [{"question": "Which material?"}]}},
        )["result"]
        self.assertFalse(result["isError"])
        self.assertIn("ask the questions in your reply", result["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
