# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests for what an AI is sent of the tools (fission180/ai/catalog/wire.py, brief.py and
core_set.py): it stays small, and nothing the AI needs is lost on the way.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_ai_wire

When a size here fails: a new tool or argument came with a long text. Give the tool a line in
brief.BRIEF (or a long argument one in brief.ARGS); its full text stays in its define() call,
where get_help reads it. Do not raise a limit for it.
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180.ai import catalog, mcp_core  # noqa: E402
from fission180.ai.catalog import brief, core_set, kit, wire  # noqa: E402

# Characters of compact JSON, as mcp_core.encode sends it (an AI's token is about 4 of them).
# Before 2026-12-22: 454,461 for 224 tools (2,029 a tool), the largest 10,118.
PER_TOOL = 1055  # (1030 until the ELECTRONICS workspace: nine tools with lists of operations)
# tools/list, on average (234,000 for 233 tools on 2026-12-22)
LARGEST = 4600  # (4300 until Shape Optimization, Electronics Cooling and Injection Molding: study_settings has the settings of all three)
CORE_LIST = 40000
BRIEF_LIMIT = 600
UPFRONT = 5000  # the tools Claude Code loads at the start, together


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def request(method, params=None, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}}


def start(name):
    """initialize as the AI app `name`: (instructions, listed tools)."""
    params = {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": name}}
    if name is None:
        del params["clientInfo"]
    begun = mcp_core.handle(request("initialize", params), None)
    listed = mcp_core.handle(request("tools/list"), None)
    return begun["result"]["instructions"], listed["result"]["tools"]


class Sizes(unittest.TestCase):
    def test_the_tool_list_stays_small(self):
        tools = catalog.mcp_tools()
        self.assertLess(size(tools), PER_TOOL * len(tools))
        for item in tools:
            self.assertLess(size(item), LARGEST, item["name"])
            self.assertLessEqual(len(item["description"]), BRIEF_LIMIT, item["name"])

    def test_it_stays_small_with_every_study_type_switched_on(self):
        """The studies that wait for their switch (simulation_core.STUDY_TYPES) have room already."""
        code = (
            "import json, sys\n"
            "sys.path.insert(0, %r)\n"
            "from fission180 import simulation_core as core\n"
            "waiting = ('event', 'quasi_static', 'injection_molding')\n"
            "core.STUDY_TYPES = tuple((k, t, ok or k in waiting) for k, t, ok in core.STUDY_TYPES)\n"
            "from fission180.ai import catalog\n"
            "print(json.dumps(catalog.mcp_tools()))\n" % ROOT
        )
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=120)
        tools = json.loads(done.stdout.decode("utf-8").splitlines()[-1])
        self.assertIn("drop_test", [t["name"] for t in tools])
        self.assertLess(size(tools), PER_TOOL * len(tools))
        for item in tools:
            self.assertLess(size(item), LARGEST, item["name"])
            self.assertLessEqual(len(item["description"]), BRIEF_LIMIT, item["name"])

    def test_a_tool_says_each_thing_once(self):
        """The same explanation of two arguments of one tool, and a text that is only the
        argument's name, are left out (wire.argument_text)."""

        def texts(name, node):
            if node.get("description"):
                yield name, node["description"]
            for key, inner in (node.get("properties") or {}).items():
                yield from texts(key, inner)
            if isinstance(node.get("items"), dict):
                yield from texts(name, node["items"])

        for item in catalog.mcp_tools():
            said = list(texts("", item["inputSchema"]))
            long = [t for _n, t in said if len(t) > 18 and not t.startswith("name for")]
            twice = {t for t in long if long.count(t) > 1 and not (t[0], t[-1]) == ("[", "]")}
            self.assertEqual(twice, set(), item["name"])
            empty = [n for n, t in said if t.lower() == "the " + n.replace("_", " ")]
            self.assertEqual(empty, [], item["name"])

    def test_the_tools_loaded_upfront_stay_small(self):
        upfront = [t for t in catalog.mcp_tools() if "_meta" in t]
        self.assertEqual(len(upfront), len(catalog.ALWAYS_LOAD))
        self.assertLess(size(upfront), UPFRONT)

    def test_the_instructions_stay_small(self):
        self.assertLessEqual(len(catalog.ESSENTIALS), 3600)
        self.assertLess(len(catalog.INSTRUCTIONS), 7300)


def shape(node, path=""):
    """{path: (type, choices)} of every argument in a full schema."""
    out = {}
    for name, sub in (node.get("properties") or {}).items():
        where = path + "." + name if path else name
        out[where] = (sub.get("type"), sub.get("enum"))
        out.update(shape(sub, where))
        if isinstance(sub.get("items"), dict):
            out.update(shape(sub["items"], where + "[]"))
    return out


class NothingLost(unittest.TestCase):
    def test_every_argument_is_there(self):
        for entry in catalog.TOOLS:
            full, small = shape(entry["input_schema"]), shape(wire.schema(entry))
            schema = wire.schema(entry)
            self.assertEqual(
                schema.get("required", []), entry["input_schema"].get("required", []), entry["name"]
            )
            for where, facts in full.items():
                if where in small:
                    self.assertEqual(small[where], facts, "%s %s" % (entry["name"], where))
                    continue
                # left out: a selector's or a pick's own keys, and the keys of an argument
                # like an earlier one; the argument itself says so
                top = where.split(".")[0].split("[")[0]
                self.assertNotEqual(where, top, "%s lost %s" % (entry["name"], where))
                said = json.dumps(schema["properties"][top])
                self.assertTrue(
                    "selector" in said
                    or "like" in said
                    or "a pick" in said
                    or '\\"construct\\"' in said,
                    "%s: %s is not explained: %s" % (entry["name"], where, said[:300]),
                )

    def test_every_tool_and_argument_text_belongs_to_one(self):
        self.assertEqual(set(brief.BRIEF) - set(catalog.TOOL_NAMES), set())
        for key in brief.ARGS:
            if "." in key:
                name, arg = key.split(".", 1)
                known = shape(catalog.tool(name)["input_schema"])
                self.assertTrue(any(w.split(".")[-1].replace("[]", "") == arg for w in known), key)

    def test_a_tool_without_a_brief_text_is_shortened(self):
        full = "Make a wing. " + "It takes a profile, a span and a twist (degrees). " * 20
        text = wire.short({"name": "wing", "description": full})
        self.assertTrue(text.startswith("Make a wing. It takes"))
        self.assertLessEqual(len(text), wire.TOOL_LIMIT)
        self.assertEqual(wire.shorten("a face (of the part, picked) and more words", 24), "a face")

    def test_the_full_rules_are_in_get_help(self):
        for name in ("extrude", "flange", "cam_operation", "insert_hardware"):
            text = catalog.help_text(name)
            words = catalog.tool(name)["description"].split(kit.UNITS)[0].strip()
            self.assertIn(words[:2000], text, name)

    def test_a_refusal_brings_the_rules(self):
        def refused(name, args):
            return mcp_core.handle(
                request("tools/call", {"name": name, "arguments": args}),
                lambda _n, _a: {"text": "fine", "is_error": False},
            )["result"]["content"][0]["text"]

        start("claude-code")
        first = refused("extrude", {"profile": "Sketch1", "distance": 5, "bodies": 7})
        full = catalog.tool("extrude")["input_schema"]["properties"]["bodies"]["description"]
        self.assertIn("bodies: " + full, first)
        self.assertIn("get_help topic extrude", first)
        again = refused("extrude", {"profile": "Sketch1", "distance": 5, "bodies": 7})
        self.assertNotIn("get_help topic", again)  # (said once in a session)
        self.assertIn("hole takes sketch, diameter", refused("hole", {"spots": [[1, 2]]}))
        mcp_core.reset_session()

    def test_the_chat_gets_the_short_texts(self):
        from fission180.ai import chat_core
        from fission180.ai.providers import anthropic

        chat = chat_core.Chat(anthropic.Adapter(), "m", "k")
        extrude = next(t for t in chat.tools if t["name"] == "extrude")
        self.assertEqual(extrude["description"], brief.BRIEF["extrude"])
        self.assertLess(size(chat.tools), PER_TOOL * len(chat.tools))


class ShortList(unittest.TestCase):
    def tearDown(self):
        mcp_core.set_tools("auto")
        mcp_core.reset_session()

    def call(self, name, args, runs=None):
        def tool(called, given):
            if runs is not None:
                runs.append((called, given))
            return {"text": "done", "is_error": False}

        return mcp_core.handle(request("tools/call", {"name": name, "arguments": args}), tool)

    def test_which_app_gets_which_list(self):
        for name in ("claude-code", "claude-ai", "local-agent-mode-fission180", None, ""):
            instructions, tools = start(name)
            self.assertEqual(len(tools), len(catalog.TOOLS), name)
            cut = name in ("claude-code", "local-agent-mode-fission180")  # (after 4,096 characters)
            self.assertEqual(instructions, catalog.ESSENTIALS if cut else catalog.INSTRUCTIONS)
            self.assertLess(len(instructions), 4096 if cut else 7300)
        for name in ("gemini-cli-mcp-client", "codex-mcp-client", "Cursor"):
            instructions, tools = start(name)
            names = [t["name"] for t in tools]
            self.assertEqual(set(names), set(core_set.core()) | {core_set.FIND, core_set.CALL})
            self.assertLess(size(tools), CORE_LIST)
            self.assertIn("call_tool", instructions[:300])
            self.assertNotIn("list_tools", instructions)
        self.assertGreaterEqual(len(core_set.core()), len(core_set.CORE) - 1)

    def test_the_setting_wins(self):
        self.assertEqual(mcp_core.set_tools("core"), "core")
        self.assertEqual(len(start("claude-code")[1]), len(core_set.core()) + 2)
        self.assertEqual(mcp_core.set_tools("all"), "all")
        self.assertEqual(len(start("Cursor")[1]), len(catalog.TOOLS))
        self.assertEqual(mcp_core.set_tools("nonsense"), "auto")

    def test_a_route_says_what_to_load(self):
        """(blind round 2) "Next: new_design" was refused as not loaded, and each tool of the
        route took a search of its own."""
        text = 'Plan: x.\nRoute: a -> b.\nNext: new_design.\n{"route":[%s]}' % ",".join(
            '{"tool":"%s"}' % name for name in ("new_design", "extrude", "extrude", "shell")
        )
        tool = {"name": "plan_approach", "arguments": {"request": "a box"}}

        def answer(app):
            start(app)
            got = mcp_core.handle(
                request("tools/call", tool), lambda _n, _a: {"text": text, "is_error": False}
            )
            return got["result"]["content"][0]["text"]

        told = answer("claude-code")
        self.assertEqual(told.count("Load what is not loaded yet in one search"), 1)
        line = next(li for li in told.split("\n") if li.startswith("Load what"))
        self.assertIn("extrude, shell", line)
        self.assertLess(told.index(line), told.index("Next: new_design"))
        self.assertEqual(answer("Cursor"), text)
        mcp_core.reset_session()

    def test_nothing_is_cut_where_an_app_cuts(self):
        """(blind round 2) "The full rules..." ended in the middle of a sentence."""
        for app in core_set.CUTS:
            words = start(app)[0]
            self.assertLessEqual(len(words), 4096, app)
            self.assertTrue(words.rstrip().endswith("."), words[-60:])
        mcp_core.reset_session()

    def test_find_tools(self):
        start("Cursor")
        answer = self.call("find_tools", {"goal": "round the edges"})["result"]
        text = answer["content"][0]["text"]
        self.assertFalse(answer["isError"])
        self.assertIn('"name":"fillet_sets"', text)
        self.assertIn("in your list already: fillet", text)
        text = self.call("find_tools", {"names": ["loft", "swep"]})["result"]["content"][0]["text"]
        found = json.loads(text.splitlines()[0])
        self.assertEqual(found["arguments"], wire.schema(catalog.tool("loft")))
        self.assertIn("close: sweep", text)
        every = self.call("find_tools", {})["result"]["content"][0]["text"]
        for name in catalog.TOOL_NAMES:
            self.assertIn(name, every)

    def test_call_tool_runs_any_tool(self):
        start("Cursor")
        runs = []
        args = {"kind": "chamfer", "sets": [{"edges": {"all": True}, "distance": 1}]}
        self.call("call_tool", {"tool": "fillet_sets", "arguments": args}, runs)
        self.call("list_designs", {}, runs)  # (a tool that is not listed runs by its name too)
        self.assertEqual(runs, [("fillet_sets", args), ("list_designs", {})])
        wrong = self.call("call_tool", {"tool": "lofft"}, runs)["result"]
        self.assertTrue(wrong["isError"])
        self.assertIn("close: loft", wrong["content"][0]["text"])
        self.assertTrue(self.call("call_tool", {}, runs)["result"]["isError"])
        bad = self.call("call_tool", {"tool": "loft", "arguments": {}}, runs)["result"]
        self.assertIn("profiles is missing", bad["content"][0]["text"])
        self.assertEqual(len(runs), 2)
        self.assertEqual(mcp_core.called({"name": "call_tool", "arguments": {"tool": "loft"}}),
                         ("loft", {}))  # fmt: skip


if __name__ == "__main__":
    unittest.main()
