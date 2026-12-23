# SPDX-License-Identifier: LGPL-2.1-or-later
"""tools/fission180/ai_try.py, which measures how well an AI works with Fission 180
(docs/fission180/dev/ai-try.md): what it shows the one who plays the model, a whole session
against a stand-in for Fission 180, the log, the table, and the tasks themselves. The checks of
the finished designs are proved in real FreeCAD by `ai_try.py prove` (run_tests.sh --only
headless); test_change_an_opened_design runs one task of it when FreeCAD is given."""

import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
TOOLS = os.path.join(REPO, "tools", "fission180")
PROGRAM = os.path.join(TOOLS, "ai_try.py")
if os.path.exists(PROGRAM):
    sys.path.insert(0, TOOLS)
    import ai_try
    from ai_tasks import score, scripted, tasks

# A stand-in for `fission180-cli mcp --headless`: three tools, one picture, one refusal.
STAND_IN = r"""#!%s
import base64, json, os, struct, sys
png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 300, 200) + bytes(9)
tools = [
    {"name": "plan", "description": "First.", "inputSchema": {}, "_meta": {"anthropic/alwaysLoad": True}},
    {"name": "round_edges", "description": "Rounds. " + "x" * 20000, "inputSchema": {"type": "object"}},
    {"name": "look", "description": "A picture.", "inputSchema": {"type": "object"}},
    {"name": "save_as", "description": "Saves.", "inputSchema": {"type": "object"}},
]
for line in sys.stdin:
    ask = json.loads(line)
    what, given = ask.get("method"), ask.get("params") or {}
    if "id" not in ask:
        continue
    text, extra, bad = "Done: " + json.dumps(given.get("arguments")), [], False
    if what == "initialize":
        answer = {"instructions": "i" * 5000 + given["clientInfo"]["name"], "serverInfo": {"version": "9"}}
    elif what == "tools/list":
        answer = {"tools": tools}
    else:
        name = given["name"]
        if name == "look":
            extra = [{"type": "image", "mimeType": "image/png", "data": base64.b64encode(png).decode()}]
        elif name == "round_edges" and not given["arguments"]:
            text, bad = "Which edges?", True
        elif name == "list_designs":
            text = '{"designs":[{"id":"Old","active":false},{"id":"New","name":"New","active":true}]}'
        elif name == "save_as":
            open(given["arguments"]["path"], "w").close()
        answer = {"content": [{"type": "text", "text": text}] + extra, "isError": bad}
    print(json.dumps({"jsonrpc": "2.0", "id": ask["id"], "result": answer}), flush=True)
"""


@unittest.skipUnless(os.path.exists(PROGRAM), "tools/fission180 is not here (an installed module)")
class Shown(unittest.TestCase):
    TOOLS = [
        {"name": "fillet", "description": "Round edges.", "inputSchema": {}},
        {"name": "full_round_fillet", "description": "A rib's top.", "inputSchema": {}},
        {"name": "hole", "description": "Drill. " + "y" * 5000, "inputSchema": {}},
    ]

    def test_search_finds_names_before_texts(self):
        def names(query):
            return [t["name"] for t in ai_try.search(self.TOOLS, query)]

        self.assertEqual(names("fillet"), ["fillet", "full_round_fillet"])
        self.assertEqual(names("+full fillet"), ["full_round_fillet"])
        self.assertEqual(names("holes to drill"), ["hole"])
        self.assertEqual(names("the"), [])
        self.assertEqual(names("select:hole, mcp__fission180__fillet"), ["hole", "fillet"])
        self.assertEqual(len(ai_try.search(self.TOOLS * 5, "fillet")), ai_try.FOUND)

    def test_what_each_kind_of_app_shows(self):
        first = dict(self.TOOLS[2], _meta={"anthropic/alwaysLoad": True})
        long = "i" * 5000
        text = ai_try.shown_at_start("search", long, [first] + self.TOOLS[:2])
        self.assertIn("i" * 4096 + "... [cut]", text)  # (as Claude Code cuts them)
        self.assertNotIn("y" * 4097, text)
        self.assertIn("mcp__fission180__fillet\n", text)
        self.assertNotIn("Round edges.", text)  # (the name only)
        for kind in ("all", "core"):
            text = ai_try.shown_at_start(kind, long, self.TOOLS)
            self.assertIn(long, text)
            self.assertIn("y" * 5000, text)
            self.assertIn("Round edges.", text)


@unittest.skipUnless(os.path.exists(PROGRAM) and os.name == "posix", "needs a shell")
class WholeSession(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.sessions_gone)  # (before it: an ending session writes its files)
        self.code = os.path.join(self.tmp.name, "other")
        os.makedirs(os.path.join(self.code, "tools", "fission180"))
        program = os.path.join(self.code, "tools", "fission180", "fission180-cli")
        with open(program, "w") as handle:
            handle.write(STAND_IN % sys.executable)
        os.chmod(program, 0o755)
        self.round = os.path.join(self.tmp.name, "round")

    def sessions_gone(self):
        """Every session's program has ended: the folder may go."""
        for folder in ai_try.sessions_in([self.round]):
            pid = (ai_try.read_json(os.path.join(folder, "session.json")) or {}).get("pid")
            end = time.monotonic() + 20
            while pid and self.runs(pid) and time.monotonic() < end:
                time.sleep(0.02)

    @staticmethod
    def runs(pid):
        try:
            os.waitpid(pid, os.WNOHANG)  # (a child of this test that has ended is let go)
        except OSError:
            pass
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True

    def ai(self, folder, *words):
        run = subprocess.run(
            [os.path.join(folder, "ai"), *words], capture_output=True, text=True, timeout=60
        )
        return run.stdout.strip() or run.stderr.strip()

    def test_a_session_from_start_to_table(self):
        one = ai_try.begin(self.round, "plate", self.code, "search")
        two = ai_try.begin(self.round, "plate", self.code, "search")  # (two at once)
        self.assertNotEqual(one, two)
        shown = self.ai(one, "show")
        self.assertIn(tasks.BY_ID["plate"]["text"], shown)
        self.assertIn("mcp__fission180__look", shown)
        self.assertIn("not loaded", self.ai(one, "call", "look"))
        self.assertIn('"name":"look"', self.ai(one, "tools", "select:look,round_edges"))
        self.assertEqual(self.ai(one, "call", "round_edges"), "Error: Which edges?")
        self.assertEqual(
            self.ai(one, "call", "round_edges", '{"radius": 2}'), 'Done: {"radius": 2}'
        )
        self.assertIn("not JSON", self.ai(one, "call", "round_edges", "{radius: 2}"))
        said = self.ai(one, "call", "mcp__fission180__look", "{}")
        picture = re.search(r"\[picture, 300 x 200: (.*)\]", said).group(1)
        self.assertTrue(os.path.getsize(picture))
        self.assertEqual(self.ai(two, "call", "plan"), "Done: {}")
        self.assertIn(
            "2 designs kept", self.ai(one, "stop", "--status", "done", "--answer", "Ready.")
        )
        self.assertIn("ended", self.ai(one, "call", "plan"))
        stopped = [r for r in ai_try.read_log(one) if r["kind"] == "stop"][0]
        self.assertEqual(
            [d["name"] for d in stopped["designs"]], ["New", None]
        )  # (the active one first)
        self.assertEqual(sorted(ai_try.sessions_in([self.round])), sorted([one, two]))

        row = score.row_of(one)
        self.assertEqual((row["calls"], row["refused"], row["searches"]), (3, 1, 2))
        self.assertEqual(row["pictures"], 80)
        self.assertEqual(row["start"], os.path.getsize(os.path.join(one, "app.md")))
        read = sum(r.get("characters", 0) for r in ai_try.read_log(one))
        self.assertEqual(row["read"], read)
        self.assertGreater(read, 16384 + 4096)
        self.assertLess(read, 16384 + 4096 + 2000)  # (a found tool's text is cut too)

        with contextlib.redirect_stdout(io.StringIO()):
            ai_try.main(["end", self.round])
        self.assertEqual(score.row_of(two)["says"], "left")

    def test_a_round_starts_each_session_with_its_first_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            words = ["--in", self.round, "--code", self.code, "--repeat", "2"]
            ai_try.main(["round", "--task", "plate", "--task", "pens"] + words)
        folders = re.findall(r'^Run "(.*)/ai brief" in a shell', out.getvalue(), re.M)
        self.assertEqual(len(folders), 4)
        self.assertEqual({score.row_of(f)["says"] for f in folders}, {"waiting"})
        self.assertIn("%s/ai show" % folders[0], self.ai(folders[0], "brief"))
        self.assertFalse(os.path.exists(os.path.join(folders[0], "log.jsonl")))
        # (two commands at once start one Fission 180)
        two = [
            subprocess.Popen([os.path.join(folders[0], "ai"), "show"], stdout=subprocess.PIPE)
            for _ in range(2)
        ]
        self.assertTrue(all(b"flat plate" in p.communicate(timeout=60)[0] for p in two))
        self.assertEqual([r["kind"] for r in ai_try.read_log(folders[0])], ["start", "show"])
        os.kill(ai_try.read_json(os.path.join(folders[0], "session.json"))["pid"], 9)
        with contextlib.redirect_stdout(out):
            self.assertEqual(ai_try.main(["end", self.round]), 0)
        self.assertIn("does not answer", out.getvalue())

    def test_a_version_that_does_not_start_says_so(self):
        os.remove(os.path.join(self.code, "tools", "fission180", "fission180-cli"))
        with self.assertRaisesRegex(ai_try.Problem, "did not start"):
            ai_try.begin(self.round, None, self.code, "all")


@unittest.skipUnless(os.path.exists(PROGRAM), "tools/fission180 is not here (an installed module)")
class Table(unittest.TestCase):
    def test_wrong_but_reported_fine(self):
        with tempfile.TemporaryDirectory() as folder:
            for number, (status, passed) in enumerate(
                (("done", True), ("done", False), ("partly", False))
            ):
                place = os.path.join(folder, str(number))
                os.makedirs(place)
                ai_try.write_json(
                    os.path.join(place, "session.json"),
                    {"task": "plate", "version": "x", "tools": "all"},
                )
                ai_try.write_json(
                    os.path.join(place, "result.json"), {"checks": [["a hole", passed, ""]]}
                )
                rows = [{"kind": "start", "at": 1, "characters": 100}, {"kind": "show", "at": 5}]
                rows.append(
                    {"kind": "call", "at": 6, "refused": False, "characters": 20, "seconds": 0.5}
                )
                rows.append({"kind": "stop", "at": 65, "status": status})
                with open(os.path.join(place, "log.jsonl"), "w") as handle:
                    handle.write("\n".join(json.dumps(r) for r in rows))
            rows = [score.row_of(f) for f in ai_try.sessions_in([folder])]
        self.assertEqual([r["wrong_but_fine"] for r in rows], [False, True, False])
        self.assertEqual((rows[0]["read"], rows[0]["whole"], rows[0]["seconds"]), (120, 60, 0.5))
        idle = dict(rows[0], solved=None, says="waiting", read=0, whole=0)
        summed = score.sums(rows + [idle])
        self.assertEqual(summed[0]["read"], 120)  # (not 90: one that never began does not count)
        self.assertEqual((summed[0]["solved"], summed[0]["wrong_but_fine"]), ("1 of 3", "1"))
        self.assertIn("| YES ", score.table(rows))


@unittest.skipUnless(os.path.exists(PROGRAM), "tools/fission180 is not here (an installed module)")
class Tasks(unittest.TestCase):
    def test_fifteen_tasks_three_of_them_vague(self):
        self.assertEqual(len(tasks.TASKS), 15)
        vague = [t for t in tasks.TASKS if t.get("vague")]
        self.assertEqual(len(vague), 3)
        for task in vague:
            self.assertNotRegex(task["text"], r"\d+ ?(mm|cm)")
        for task in tasks.TASKS:
            for given in (task.get("design"), task.get("file")):
                if given:
                    self.assertTrue(
                        os.path.isfile(os.path.join(TOOLS, "ai_tasks", "data", given)), given
                    )

    def test_no_text_names_a_tool(self):
        from fission180.ai import catalog

        everyday = {"hole", "drawing", "save", "scale", "position", "measure", "thread"}
        names = {t["name"] for t in catalog.TOOLS} - everyday
        for task in tasks.TASKS:
            words = set(re.findall(r"[a-z_]+", task["text"].lower()))
            self.assertFalse(words & names, task["id"])

    def test_the_page_says_what_a_helper_is_told(self):
        with open(os.path.join(REPO, "docs", "fission180", "dev", "ai-try.md")) as handle:
            page = handle.read()
        quoted = re.sub(r"\s*\n> ", " ", page[page.index("> You are") + 2 :].split("\n\n")[0])
        self.assertEqual(quoted, ai_try.BRIEF)
        self.assertLessEqual(page.count("\n"), 40)

    def test_every_task_is_proved(self):
        for task in tasks.TASKS:
            self.assertIn(task["id"], scripted.SOLUTIONS)
            wrong = scripted.WRONG[task["id"]]
            self.assertTrue(all(w["caught"] for w in wrong))
            if task.get("vague"):  # (the sizes nobody asked for have to be said)
                self.assertIn(["says the sizes it chose"], [w["caught"] for w in wrong])


@unittest.skipUnless(
    os.path.exists(PROGRAM) and os.environ.get("FISSION180_FC_CMD", "").strip(),
    "FreeCAD not given (FISSION180_FC_CMD)",
)
class InFreeCAD(unittest.TestCase):
    def test_change_an_opened_design(self):
        """An opened design keeps its round corners when its first sketch gets longer, also
        without the window (headless.py starts the watches the window starts)."""
        program = shlex.split(os.environ["FISSION180_FC_CMD"])[0]
        env = dict(os.environ)
        root = os.path.dirname(os.path.dirname(os.path.abspath(program)))
        if os.path.isdir(os.path.join(root, "squashfs-root")):
            env["FISSION180_FREECAD"] = root
        run = subprocess.run(
            [sys.executable, PROGRAM, "prove", "change"],
            capture_output=True,
            text=True,
            timeout=600,
            env=env,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("2 runs, 0 wrong", run.stdout)


if __name__ == "__main__":
    unittest.main()
