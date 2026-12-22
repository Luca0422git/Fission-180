# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI bridge's file, key and message format, and when a changing call waits for the person
(fission180/ai/bridge_core.py). Runs without FreeCAD."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ai import bridge_core  # noqa: E402


class BridgeFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = bridge_core.bridge_path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_path(self):
        self.assertEqual(self.path, os.path.join(self.tmp.name, "Fission180", "ai", "bridge.json"))

    def test_round_trip(self):
        key = bridge_core.make_key()
        self.assertGreaterEqual(len(key), 40)
        self.assertNotEqual(key, bridge_core.make_key())
        info = bridge_core.bridge_info(50123, key, 4242)
        bridge_core.write_bridge_file(self.path, info)
        self.assertEqual(
            bridge_core.read_bridge_file(self.path),
            {"port": 50123, "key": key, "pid": 4242, "session": ""},
        )
        bridge_core.write_bridge_file(self.path, bridge_core.bridge_info(50124, key, 4242))
        self.assertEqual(bridge_core.read_bridge_file(self.path)["port"], 50124)
        leftovers = [n for n in os.listdir(os.path.dirname(self.path)) if n != "bridge.json"]
        self.assertEqual(leftovers, [])

    def test_default_pid_is_this_process(self):
        self.assertEqual(bridge_core.bridge_info(1, "k")["pid"], os.getpid())

    @unittest.skipUnless(os.name == "posix", "owner-only file modes are POSIX")
    def test_owner_only(self):
        bridge_core.write_bridge_file(self.path, bridge_core.bridge_info(1, "k", 1))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_tolerant_read(self):
        self.assertIsNone(bridge_core.read_bridge_file(self.path))  # missing
        os.makedirs(os.path.dirname(self.path))
        bad = [
            "{broken",
            "[]",
            json.dumps({"port": "80", "key": "k"}),
            json.dumps({"port": 0, "key": "k"}),
            json.dumps({"port": 70000, "key": "k"}),
            json.dumps({"port": True, "key": "k"}),
            json.dumps({"port": 80, "key": ""}),
            json.dumps({"port": 80}),
        ]
        for text in bad:
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write(text)
            self.assertIsNone(bridge_core.read_bridge_file(self.path), text)
        with open(self.path, "w", encoding="utf-8-sig") as handle:  # a BOM, a bad pid
            handle.write(json.dumps({"port": 80, "key": "k", "pid": "x"}))
        self.assertEqual(
            bridge_core.read_bridge_file(self.path),
            {"port": 80, "key": "k", "pid": None, "session": ""},
        )
        self.assertIsNone(bridge_core.read_bridge_file(self.tmp.name))  # a folder

    def test_remove_only_our_own(self):
        bridge_core.write_bridge_file(self.path, bridge_core.bridge_info(1, "k", 111))
        self.assertFalse(bridge_core.remove_bridge_file(self.path, pid=222))
        self.assertTrue(os.path.exists(self.path))
        self.assertTrue(bridge_core.remove_bridge_file(self.path, pid=111))
        self.assertFalse(os.path.exists(self.path))
        self.assertFalse(bridge_core.remove_bridge_file(self.path))


class Keys(unittest.TestCase):
    def test_key_ok(self):
        self.assertTrue(bridge_core.key_ok("abc", "abc"))
        self.assertFalse(bridge_core.key_ok("abd", "abc"))
        self.assertFalse(bridge_core.key_ok(None, "abc"))
        self.assertFalse(bridge_core.key_ok("", ""))
        self.assertFalse(bridge_core.key_ok("é", "e"))

    def test_check_request(self):
        check = bridge_core.check_request
        self.assertEqual(check("POST", "/call", "k", "k", None, 10), (200, ""))
        self.assertEqual(check("GET", "/call", "k", "k")[0], 404)
        self.assertEqual(check("POST", "/other", "k", "k")[0], 404)
        self.assertEqual(check("POST", "/call", "x", "k")[0], 403)
        self.assertEqual(check("POST", "/call", "k", "k", "https://evil.example")[0], 403)
        self.assertEqual(check("POST", "/call", "k", "k", None, 10**9)[0], 413)


class Envelope(unittest.TestCase):
    def test_request_round_trip(self):
        body = bridge_core.encode_request("extrude", {"distance": 10})
        self.assertEqual(bridge_core.decode_request(body), ("extrude", {"distance": 10}))
        self.assertEqual(
            bridge_core.decode_request(b'{"tool": "undo", "args": null}'), ("undo", {})
        )
        for bad in (b"nope", b"[]", b'{"args": {}}', b'{"tool": "x", "args": [1]}', b"\xff"):
            with self.assertRaises(bridge_core.BridgeError):
                bridge_core.decode_request(bad)

    def test_result_round_trip(self):
        answer = bridge_core.result("ok", "iVBOR", False)
        self.assertEqual(bridge_core.decode_result(bridge_core.encode_result(answer)), answer)
        error = bridge_core.error_result("busy")
        self.assertEqual(
            bridge_core.decode_result(bridge_core.encode_result(error)),
            {"text": "busy", "image_png_base64": None, "is_error": True},
        )

    def test_unreadable_answers(self):
        for body in (b"<html>", b"[]", b'{"is_error": false}', None):
            answer = bridge_core.decode_result(body)
            self.assertTrue(answer["is_error"])
            self.assertEqual(answer["text"], bridge_core.UNREADABLE)

    def test_not_running_sentence(self):
        self.assertIn("Preferences > AI", bridge_core.NOT_RUNNING)
        self.assertTrue(bridge_core.NOT_RUNNING.endswith("."))


class Busy(unittest.TestCase):
    """When a changing call waits for what the person does in the window (Luca, 2026-12-15:
    every call was refused "a command dialog is open" while a sketch was open, nothing
    running in it)."""

    SKETCH = {
        "dialog": "sketch",
        "edit": "sketch",
        "sketch": "Sketch2",
        "sketch_design": "Bracket",
        "sketch_here": True,
        "sketch_tool": "",
    }

    def decide(self, tool, **facts):
        return bridge_core.busy_decision(tool, facts)

    def sketch(self, tool, **more):
        facts = dict(self.SKETCH)
        facts.update(more)
        return bridge_core.busy_decision(tool, facts)

    def test_nothing_open(self):
        self.assertEqual(self.decide("extrude"), ("", False))
        self.assertEqual(bridge_core.busy_decision("extrude", None), ("", False))
        self.assertEqual(self.decide(None), ("", False))

    def test_open_sketch_nothing_running_sketch_tools_run_in_it(self):
        for tool in ("add_to_sketch", "sketch_constraint", "sketch_trim", "sketch_dimension"):
            self.assertEqual(self.sketch(tool), ("", False), tool)

    def test_open_sketch_other_changes_finish_it_first(self):
        for tool in ("extrude", "fillet", "create_sketch", "save", "export", "undo"):
            self.assertEqual(self.sketch(tool), ("", True), tool)

    def test_open_sketch_window_may_be_taken_elsewhere(self):
        # (show_workspace / show_study_results: their workspace code finishes the sketch)
        self.assertEqual(self.sketch(None), ("", False))

    def test_tool_running_in_the_sketch_blocks_everything(self):
        for running in ("Line", "Trim", "Fillet", "a sketch tool (Rectangle)", "Sketch Dimension"):
            for tool in ("add_to_sketch", "sketch_constraint", "extrude", None):
                reason, finish = self.sketch(tool, sketch_tool=running)
                self.assertFalse(finish)
                self.assertTrue(reason.startswith("Fission 180 is busy"), reason)
                self.assertIn(running, reason)
                self.assertIn("Sketch2", reason)
                self.assertIn("Esc", reason)

    def test_command_dialog_blocks(self):
        reason, finish = self.decide("extrude", dialog="command")
        self.assertEqual(reason, bridge_core.BUSY_DIALOG)
        self.assertFalse(finish)
        self.assertEqual(self.decide(None, dialog="command")[0], bridge_core.BUSY_DIALOG)
        self.assertIn("a command dialog is open", bridge_core.BUSY_DIALOG)
        # (a command's dialog cannot be open with a sketch, but if FreeCAD says so: busy)
        self.assertEqual(self.sketch("add_to_sketch", dialog="command")[0], bridge_core.BUSY_DIALOG)

    def test_question_blocks_first(self):
        reason, finish = self.sketch("add_to_sketch", modal=True)
        self.assertEqual((reason, finish), (bridge_core.BUSY_MODAL, False))
        self.assertEqual(self.decide("extrude", modal=True)[0], bridge_core.BUSY_MODAL)

    def test_other_edit_blocks(self):
        self.assertEqual(self.decide("extrude", edit="other")[0], bridge_core.BUSY_EDIT)
        # the sketch's panel with no sketch in edit (opening or closing)
        self.assertEqual(self.decide("add_to_sketch", dialog="sketch")[0], bridge_core.BUSY_EDIT)

    def test_sketch_open_in_another_design(self):
        self.assertEqual(self.sketch("add_to_sketch", sketch_here=False), ("", False))
        reason, finish = self.sketch("extrude", sketch_here=False)
        self.assertFalse(finish)
        self.assertIn("Sketch2", reason)
        self.assertIn("Bracket", reason)

    def test_every_refusal_is_a_sentence(self):
        for text in (
            bridge_core.BUSY_MODAL,
            bridge_core.BUSY_DIALOG,
            bridge_core.BUSY_EDIT,
            bridge_core.BUSY_SKETCH_TOOL % ("Trim", "Sketch1"),
            bridge_core.BUSY_OTHER_DESIGN % ("Sketch1", "Bracket"),
            bridge_core.SKETCH_NOT_FINISHED % "Sketch1",
        ):
            self.assertTrue(text.startswith("Fission 180 is busy: "), text)
            self.assertTrue(text.endswith("."), text)
            self.assertNotIn("%", text)

    def test_note_of_the_finished_sketch(self):
        answer = bridge_core.result("Done: AI: Extrude 5 mm.")
        noted = bridge_core.with_note(answer, bridge_core.SKETCH_FINISHED % "Sketch2")
        self.assertEqual(answer["text"], "Done: AI: Extrude 5 mm.")  # (a copy)
        self.assertTrue(noted["text"].startswith("Done: AI: Extrude 5 mm.\n(The sketch Sketch2"))
        self.assertIn("finished it first", noted["text"])
        self.assertFalse(noted["is_error"])
        failed = bridge_core.with_note(bridge_core.error_result("Not done."), "(note)")
        self.assertTrue(failed["is_error"])
        self.assertEqual(failed["text"], "Not done.\n(note)")
        self.assertIs(bridge_core.with_note(answer, ""), answer)

    def test_in_sketch_tools_are_the_sketch_tabs_tools_on_a_sketch(self):
        """Every SKETCH tool of the catalogue that works on an existing sketch runs in the open
        sketch; the two that make a new sketch finish it first (Fusion's Create Sketch). A new
        sketch tool must be put on one side or the other."""
        from fission180.ai import catalog

        names = {t["name"] for t in catalog.registry.TOOLS}
        sketch_tab = {t["name"] for t in catalog.registry.TOOLS if t["category"] == "sketch"}
        self.assertEqual(bridge_core.IN_SKETCH_TOOLS - names, set())
        self.assertEqual(
            sketch_tab - bridge_core.IN_SKETCH_TOOLS, {"create_sketch", "create_curve_sketch"}
        )
        self.assertEqual(bridge_core.IN_SKETCH_TOOLS - sketch_tab, set())
        for name in bridge_core.IN_SKETCH_TOOLS:
            self.assertIn("sketch", catalog.tool(name)["input_schema"]["required"], name)


class Processes(unittest.TestCase):
    def test_pid_alive(self):
        self.assertTrue(bridge_core.pid_alive(os.getpid()))
        self.assertTrue(bridge_core.pid_alive(None))
        self.assertFalse(bridge_core.pid_alive(0))
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        self.assertFalse(bridge_core.pid_alive(child.pid))


if __name__ == "__main__":
    unittest.main()
