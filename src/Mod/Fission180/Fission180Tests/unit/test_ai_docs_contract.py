# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contract tests that keep the documentation for AI models from drifting
(docs/fission180/dev/cadcraft-lessons.md idea 3, "docs that cannot drift"), and the MCP
resources and prompts (fission180/ai/mcp_resources.py) honest:

  * the tool table of docs/ai/tools.md lists exactly what tools/list answers, in order;
  * every tool of the catalogue has its reference page (reference/<tool>.md) with an example,
    and every generated file (tools.md, reference/, examples/golden-models.md, the user/
    copies of docs/fission180) is exactly what tools/fission180/make_ai_docs.py writes now, with
    no stale page left over;
  * every resource resources/list names can be read, every document is listed, every
    fission180:// link in the documents points to something that exists;
  * every prompt can be fetched and names only tools that exist;
  * the checking tools (catalog/verify_tools.py) are offered and described.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, ROOT)

from fission180.ai import (  # noqa: E402
    catalog,
    docs_core,
    installers,
    mcp_core,
    mcp_resources,
    tool_docs,
)

DOCS = os.path.join(ROOT, "docs", "ai")
REPO = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))
LINK = re.compile(r"fission180://[A-Za-z0-9_./{}<>#-]+")
IN_SOURCE_TREE = os.path.isdir(os.path.join(REPO, "docs", "fission180"))


def rpc(method, params=None, call_tool=None, request_id=1):
    message = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    return mcp_core.handle(message, call_tool or FakeFission180(), version="1.0")


class FakeFission180:
    """call_tool for the design resources: answers like Fission 180 does (a sentence, then
    JSON)."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, name, args):
        self.calls.append((name, args))
        if self.fail:
            return {"text": "Fission 180 is not running.", "image_png_base64": None, "is_error": True}
        body = json.dumps({"tool": name, "args": args})
        return {"text": "Done.\n" + body, "image_png_base64": None, "is_error": False}


def read_doc(name):
    with open(os.path.join(DOCS, name), encoding="utf-8") as handle:
        return handle.read()


class ToolReference(unittest.TestCase):
    def test_table_equals_tools_list(self):
        listed = [t["name"] for t in rpc("tools/list")["result"]["tools"]]
        self.assertEqual(tool_docs.table_names(read_doc(tool_docs.FILE)), listed)

    def test_every_tool_has_a_reference_page_with_an_example(self):
        for name in catalog.TOOL_NAMES:
            text = read_doc(tool_docs.page_path(name))
            self.assertIn("# `%s`:" % name, text, name)
            self.assertIn("## Arguments", text, name)
            self.assertIn("## Errors", text, name)
            self.assertIn("## Example 1:", text, name)
            self.assertIn("The answer:", text, name)
            self.assertIn(
                "fission180://docs/%s" % tool_docs.page_path(name), read_doc(tool_docs.FILE)
            )

    def test_file_is_what_the_catalogue_writes(self):
        self.assertEqual(
            read_doc(tool_docs.FILE),
            tool_docs.render(),
            "docs/ai/tools.md is out of date: run tools/fission180/make_ai_docs.py",
        )

    def test_every_generated_file_is_current(self):
        files = tool_docs.generated(REPO if IN_SOURCE_TREE else None)
        for rel, text in files.items():
            if rel.startswith(tool_docs.USER + "/") and not IN_SOURCE_TREE:
                continue
            path = os.path.join(DOCS, rel)
            self.assertTrue(os.path.isfile(path), "%s is missing: run make_ai_docs.py" % rel)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(
                    handle.read(),
                    text,
                    "docs/ai/%s is out of date: run " "tools/fission180/make_ai_docs.py" % rel,
                )
        for folder in tool_docs.generated_folders():
            if folder == tool_docs.USER and not IN_SOURCE_TREE:
                continue
            for root, _dirs, names in os.walk(os.path.join(DOCS, folder)):
                for name in names:
                    rel = os.path.relpath(os.path.join(root, name), DOCS).replace(os.sep, "/")
                    self.assertIn(rel, files, "%s is stale: run make_ai_docs.py" % rel)

    def test_user_copies_cover_the_persons_documentation(self):
        if not IN_SOURCE_TREE:
            self.skipTest("not in the source tree")
        files = tool_docs.generated(REPO)
        for name in (
            "cheat-sheet.md",
            "known-issues.md",
            "feature-outline.md",
            "parity/fillet.md",
            "parity/ai.md",
            "dev/feature-guide.md",
        ):
            self.assertIn("user/" + name, files, name)
        self.assertFalse([r for r in files if r.startswith("user/sessions/")])
        self.assertFalse([r for r in files if r.startswith("user/dev/briefs/")])

    def test_generator_script_agrees(self):
        script = os.path.join(REPO, "tools", "fission180", "make_ai_docs.py")
        if not os.path.isfile(script):
            self.skipTest("not in the source tree")
        done = subprocess.run([sys.executable, script, "--check"], capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_every_help_topic_is_written_once(self):
        text = read_doc(tool_docs.FILE)
        for topic in catalog.HELP:
            self.assertEqual(text.count('<a id="help-%s"></a>' % topic), 1, topic)
        for match in re.findall(r"\(#(help-[a-z_]+)\)", text):
            self.assertIn('<a id="%s"></a>' % match, text)
        for match in re.findall(r"\]\(#([a-z_0-9-]+)\)", text):
            self.assertIn('<a id="%s"></a>' % match, text, match)


class Resources(unittest.TestCase):
    def test_initialize_offers_resources_and_prompts(self):
        caps = rpc("initialize", {"protocolVersion": "2025-11-25"})["result"]["capabilities"]
        self.assertIn("resources", caps)
        self.assertIn("prompts", caps)

    def test_every_listed_resource_can_be_read(self):
        listed = rpc("resources/list")["result"]["resources"]
        uris = [r["uri"] for r in listed]
        self.assertEqual(len(uris), len(set(uris)))
        for row in listed:
            self.assertTrue(row["uri"].startswith("fission180://"))
            self.assertTrue(row["name"] and row.get("mimeType"), row)
            reply = rpc("resources/read", {"uri": row["uri"]})
            self.assertIn("result", reply, (row["uri"], reply))
            contents = reply["result"]["contents"]
            self.assertEqual(len(contents), 1)
            self.assertEqual(contents[0]["uri"], row["uri"])
            self.assertTrue(contents[0]["text"].strip(), row["uri"])
            if contents[0]["mimeType"] == "application/json":
                json.loads(contents[0]["text"])

    def test_every_document_is_listed(self):
        uris = {r["uri"] for r in mcp_resources.resources()}
        files = mcp_resources.doc_files(DOCS)
        self.assertIn(tool_docs.FILE, [rel for rel, _full in files])
        self.assertIn("README.md", [rel for rel, _full in files])
        for rel, _full in files:
            self.assertIn("fission180://docs/%s" % rel, uris)
            self.assertIn("fission180://docs/%s" % rel, mcp_resources.docs_index(DOCS))

    def test_links_in_the_documents_exist(self):
        listed = {r["uri"] for r in mcp_resources.resources()}
        lib = docs_core.library(DOCS)
        golden = {m["id"] for m in docs_core.golden_models()}
        for rel, full in mcp_resources.doc_files(DOCS):
            if rel.startswith("user/") and not rel.endswith(".md"):
                continue
            with open(full, encoding="utf-8") as handle:
                text = handle.read()
            if rel.startswith(tool_docs.REFERENCE + "/"):
                # (the recorded answers in their code blocks quote whatever the documents
                # said when they were recorded)
                text = docs_core.split_code(text)[0]
            for link in LINK.findall(text):
                link = link.rstrip(".")
                if "{" in link or "<" in link:
                    continue  # a template written out (fission180://docs/{path}, .../<path>)
                if link.startswith("fission180://step/"):
                    continue
                where = "%s in %s" % (link, rel)
                if link.startswith("fission180://tools/"):
                    self.assertIn(link[len("fission180://tools/") :], catalog.TOOL_NAMES, where)
                    continue
                if link.startswith(docs_core.GOLDEN_URI):
                    self.assertIn(link[len(docs_core.GOLDEN_URI) :], golden, where)
                    continue
                uri, _sep, anchor = link.partition("#")
                self.assertIn(uri, listed, where)
                if anchor:
                    self.assertTrue(uri.startswith(docs_core.DOCS_URI), where)
                    self.assertIn(anchor, lib.anchors(uri[len(docs_core.DOCS_URI) :]), where)

    def test_section_resources(self):
        reply = rpc("resources/read", {"uri": "fission180://docs/handbook.md#units-and-coordinates"})
        text = reply["result"]["contents"][0]["text"]
        self.assertTrue(text.startswith("## Units and coordinates"), text[:80])
        self.assertNotIn("## Fusion's ideas in Fission 180", text)
        reply = rpc("resources/read", {"uri": "fission180://docs/handbook.md#no-such-section"})
        self.assertEqual(reply["error"]["code"], mcp_resources.RESOURCE_NOT_FOUND)

    def test_golden_and_handbook_resources(self):
        reply = rpc("resources/read", {"uri": "fission180://examples/golden/box_basic"})
        data = json.loads(reply["result"]["contents"][0]["text"])
        self.assertEqual(data["id"], "box_basic")
        reply = rpc("resources/read", {"uri": "fission180://examples/golden/nope"})
        self.assertEqual(reply["error"]["code"], mcp_resources.RESOURCE_NOT_FOUND)
        sizes = {}
        for uri in (
            "fission180://handbook/compact",
            "fission180://handbook",
            "fission180://handbook/full",
        ):
            text = rpc("resources/read", {"uri": uri})["result"]["contents"][0]["text"]
            self.assertTrue(text.startswith("# " + docs_core.EXPORT_TITLE), uri)
            self.assertIn("File: handbook.md", text, uri)
            sizes[uri] = len(text)
        self.assertLess(sizes["fission180://handbook/compact"], sizes["fission180://handbook"])
        self.assertLess(sizes["fission180://handbook"], sizes["fission180://handbook/full"])
        self.assertLess(sizes["fission180://handbook/compact"], 400000)

    def test_design_resources_ask_fission180(self):
        fake = FakeFission180()
        for uri, tool in (
            ("fission180://design", "inspect_design"),
            ("fission180://design/check", "check_design"),
            ("fission180://design/timeline", "get_timeline"),
        ):
            contents = rpc("resources/read", {"uri": uri}, fake)["result"]["contents"]
            self.assertEqual(contents[0]["mimeType"], "application/json")
            self.assertEqual(json.loads(contents[0]["text"])["tool"], tool)
        contents = rpc("resources/read", {"uri": "fission180://step/Extrude1"}, fake)["result"]
        self.assertEqual(json.loads(contents["contents"][0]["text"])["args"], {"step": "Extrude1"})
        self.assertEqual([c[0] for c in fake.calls][-1], "get_step")

    def test_design_resource_when_fission180_is_not_there(self):
        answer = rpc("resources/read", {"uri": "fission180://design"}, FakeFission180(True))
        self.assertNotIn("result", answer)  # (an error, not contents that read as the design)
        self.assertEqual(answer["error"]["code"], -32603)
        self.assertIn("not running", answer["error"]["message"])
        self.assertEqual(answer["error"]["data"]["uri"], "fission180://design")

    def test_unknown_step_is_resource_not_found(self):
        def no_step(name, args):
            return {"text": "There is no step called 'Nope'.", "is_error": True}

        answer = rpc("resources/read", {"uri": "fission180://step/Nope"}, no_step)
        self.assertEqual(answer["error"]["code"], -32002)
        self.assertEqual(answer["error"]["data"]["uri"], "fission180://step/Nope")
        self.assertIn("no step called", answer["error"]["data"]["reason"])

    def test_design_json_found_after_a_sentence_with_braces(self):
        def braces(name, args):
            body = json.dumps({"design": "Bracket {v2}", "args": args})
            return {"text": "Bracket {v2}: 1 body.\n" + body, "is_error": False}

        content = rpc("resources/read", {"uri": "fission180://design"}, braces)["result"]
        content = content["contents"][0]
        self.assertEqual(content["mimeType"], "application/json")
        self.assertEqual(json.loads(content["text"])["design"], "Bracket {v2}")
        # the resource keeps no snapshot (it would push out the AI's snapshot ids)
        self.assertEqual(json.loads(content["text"])["args"], {"snapshot": False})

    def test_templates(self):
        templates = rpc("resources/templates/list")["result"]["resourceTemplates"]
        names = {t["uriTemplate"] for t in templates}
        self.assertEqual(
            names,
            {
                "fission180://step/{id}",
                "fission180://tools/{name}",
                "fission180://help/{topic}",
                "fission180://docs/{path}",
                "fission180://examples/golden/{id}",
            },
        )
        tool = rpc("resources/read", {"uri": "fission180://tools/render"})["result"]["contents"]
        self.assertEqual(json.loads(tool[0]["text"])["name"], "render")
        catalogue = rpc("resources/read", {"uri": "fission180://tools"})["result"]["contents"]
        self.assertEqual(len(json.loads(catalogue[0]["text"])["tools"]), len(catalog.TOOLS))

    def test_unknown_and_unsafe_uris(self):
        for uri in (
            "fission180://nothing",
            "fission180://tools/no_such_tool",
            "fission180://help/nope",
            "fission180://docs/../fission180/__init__.py",
            "fission180://docs//etc/passwd",
            "fission180://docs/.hidden.md",
            "fission180://docs/missing.md",
            "file:///etc/passwd",
        ):
            reply = rpc("resources/read", {"uri": uri})
            self.assertEqual(reply["error"]["code"], mcp_resources.RESOURCE_NOT_FOUND, uri)
            self.assertEqual(reply["error"]["data"], {"uri": uri})
        self.assertEqual(rpc("resources/read", {})["error"]["code"], mcp_core.INVALID_PARAMS)

    def test_docs_root_from_the_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "guides"))
            with open(os.path.join(tmp, "guides", "first.md"), "w", encoding="utf-8") as handle:
                handle.write("# First steps\n\nHello.\n")
            with open(os.path.join(tmp, "skip.bin"), "wb") as handle:
                handle.write(b"\0")
            os.environ[mcp_resources.ENV_DOCS] = tmp
            try:
                listed = {r["uri"]: r for r in mcp_resources.resources()}
                self.assertIn("fission180://docs/guides/first.md", listed)
                self.assertEqual(listed["fission180://docs/guides/first.md"]["title"], "First steps")
                self.assertNotIn("fission180://docs/skip.bin", listed)
                text = rpc("resources/read", {"uri": "fission180://docs/guides/first.md"})
                self.assertIn("Hello.", text["result"]["contents"][0]["text"])
            finally:
                os.environ.pop(mcp_resources.ENV_DOCS, None)


class Prompts(unittest.TestCase):
    def test_every_prompt_names_real_tools(self):
        for prompt in mcp_resources.PROMPTS:
            for tool in prompt["tools"]:
                self.assertIn(tool, catalog.TOOL_NAMES, (prompt["name"], tool))
            args = {a["name"]: "x" for a in prompt["arguments"] if a.get("required")}
            text = mcp_resources.get_prompt(prompt["name"], args)["messages"][0]["content"]["text"]
            for tool in prompt["tools"]:
                self.assertIn(tool, text, (prompt["name"], tool))
            self.assertNotIn("{", text.replace('{"', ""), prompt["name"])  # all filled in

    def test_list_and_get(self):
        listed = rpc("prompts/list")["result"]["prompts"]
        names = [p["name"] for p in listed]
        for name in ("model_part", "fix_failed_step", "prepare_for_3d_printing"):
            self.assertIn(name, names)
        reply = rpc(
            "prompts/get",
            {
                "name": "model_part",
                "arguments": {"description": "a 40 x 30 x 10 box", "material": "PLA"},
            },
        )
        message = reply["result"]["messages"][0]
        self.assertEqual(message["role"], "user")
        self.assertIn("a 40 x 30 x 10 box", message["content"]["text"])
        self.assertIn("physical_material", message["content"]["text"])
        reply = rpc(
            "prompts/get", {"name": "prepare_for_3d_printing", "arguments": {"format": "stl"}}
        )
        self.assertIn("format stl", reply["result"]["messages"][0]["content"]["text"])

    def test_bad_requests(self):
        self.assertEqual(rpc("prompts/get", {"name": "nope"})["error"]["code"], -32602)
        self.assertEqual(rpc("prompts/get", {"name": "model_part"})["error"]["code"], -32602)
        reply = rpc("prompts/get", {"name": "review_design", "arguments": {"extra": "1"}})
        self.assertEqual(reply["error"]["code"], -32602)
        self.assertEqual(rpc("prompts/get", {})["error"]["code"], -32602)


class CheckingTools(unittest.TestCase):
    NAMES = ("inspect_design", "query_geometry", "check_design", "render", "diff_design")

    def test_offered_read_only_and_early_for_small_providers(self):
        for name in self.NAMES:
            entry = catalog.tool(name)
            self.assertIsNotNone(entry, name)
            self.assertTrue(catalog.is_read_only(name), name)
            self.assertIn(name, [t["name"] for t in catalog.chat_tools(48)], name)
        self.assertIn("checking", catalog.HELP)
        for name in self.NAMES:
            self.assertIn(name, catalog.HELP["checking"])

    def test_rules(self):
        self.assertIn(
            "give view or direction, not both",
            catalog.validate("render", {"view": "top", "direction": [1, 1, 1]}),
        )
        self.assertTrue(catalog.validate("render", {"highlight": {"of": "Body"}}))
        self.assertTrue(catalog.validate("render", {"highlight": {"faces": {"normal": 1}}}))
        self.assertEqual(catalog.validate("render", {"highlight": {"edges": {"type": "line"}}}), [])
        self.assertTrue(
            catalog.validate(
                "query_geometry", {"element": "edges", "select": {"normal": [0, 0, 1]}}
            )
        )
        self.assertEqual(
            catalog.validate(
                "query_geometry",
                {
                    "element": "vertices",
                    "select": {"at": {"axis": "z", "value": "max"}, "count": 4},
                },
            ),
            [],
        )
        self.assertTrue(catalog.validate("diff_design", {}))
        self.assertEqual(catalog.validate("measure", {"a": {"origin": True}}), [])

    def test_mcp_marks_them_read_only(self):
        tools = {t["name"]: t for t in rpc("tools/list")["result"]["tools"]}
        for name in self.NAMES:
            self.assertTrue(tools[name]["annotations"]["readOnlyHint"], name)


class CompactAnswers(unittest.TestCase):
    def test_short_parts_on_one_line_and_same_data(self):
        from fission180.ai import bridge_core

        data = {
            "bodies": [{"id": "Body", "bbox_mm": {"min": [0, 0, 0], "max": [60, 40, 10]}}],
            "ref": {"type": "plane", "normal": [0, 0, 1], "count": 1},
            "long": ["x" * 30] * 5,
            "empty": [],
        }
        text = bridge_core.compact_json(data)
        self.assertEqual(json.loads(text), data)
        self.assertIn('"ref":{"type":"plane","normal":[0,0,1],"count":1}', text)
        self.assertIn('"bbox_mm":{"min":[0,0,0],"max":[60,40,10]}', text)
        self.assertTrue(all(len(line) <= 200 for line in text.splitlines()), text)
        self.assertEqual(bridge_core.compact_json([]), "[]")
        self.assertEqual(bridge_core.compact_json("é"), '"é"')


class CommandLine(unittest.TestCase):
    def test_render_size_and_new_commands(self):
        from fission180.ai import cli

        self.assertEqual(cli.parse_size("800x600"), (800, 600))
        self.assertEqual(cli.parse_size("64X2048"), (64, 2048))
        for bad in ("", "800", "8x6", "800x600x2", "axb", "5000x100"):
            with self.assertRaises(ValueError):
                cli.parse_size(bad)
        options = cli._parser().parse_args(["render", "a.FCStd", "a.png", "--view", "top"])
        self.assertEqual(
            (options.command, options.view, options.size), ("render", "top", "800x600")
        )
        options = cli._parser().parse_args(["check", "a.FCStd", "--no-interference"])
        self.assertTrue(options.no_interference)


class ClaudeExtension(unittest.TestCase):
    def test_the_extension_carries_the_documents_and_serves_them(self):
        files = installers.mcpb_files(ROOT)
        self.assertIn("server/fission180/ai/mcp_resources.py", files)
        self.assertIn("server/fission180/ai/docs_core.py", files)
        self.assertIn("server/docs/ai/%s" % tool_docs.FILE, files)
        self.assertIn("server/docs/ai/reference/extrude.md", files)
        self.assertIn("server/Fission180Tests/golden/models/box_basic.json", files)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "Fission180.mcpb")
            installers.build_mcpb(out, files, installers.manifest("1.0.0", sys.executable))
            with zipfile.ZipFile(out) as archive:
                archive.extractall(os.path.join(tmp, "x"))
            script = os.path.join(tmp, "x", *installers.ENTRY_POINT.split("/"))
            lines = "".join(
                json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n"
                for i, (m, p) in enumerate(
                    (
                        ("resources/read", {"uri": "fission180://docs/tools.md"}),
                        ("prompts/list", {}),
                        (
                            "tools/call",
                            {"name": "docs_search", "arguments": {"query": "bolt flange"}},
                        ),
                        (
                            "tools/call",
                            {"name": "examples_search", "arguments": {"op": "sf_revolve"}},
                        ),
                    ),
                    start=1,
                )
            )
            env = dict(os.environ)
            env.pop(mcp_resources.ENV_DOCS, None)
            server = subprocess.Popen(
                [sys.executable, script, "--bridge-file", os.path.join(tmp, "none.json")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=tmp,
                env=env,
            )
            stop = threading.Timer(30.0, server.kill)
            stop.start()
            try:  # (what is quick is answered beside the rest: in any order, before it is closed)
                server.stdin.write(lines.encode("utf-8"))
                server.stdin.flush()
                replies = [json.loads(server.stdout.readline() or "{}") for _i in range(4)]
                server.stdin.close()
                self.assertEqual(server.wait(), 0)
            finally:
                stop.cancel()
                server.kill()
                server.stdout.close()
            replies.sort(key=lambda reply: reply["id"])
            self.assertEqual(replies[0]["result"]["contents"][0]["text"], tool_docs.render())
            self.assertTrue(replies[1]["result"]["prompts"])
            # the documentation tools answer from the extension, with Fission 180 closed
            self.assertFalse(replies[2]["result"]["isError"], replies[2])
            self.assertIn("flange-bolt-pattern", replies[2]["result"]["content"][0]["text"])
            self.assertFalse(replies[3]["result"]["isError"], replies[3])
            self.assertIn("golden", replies[3]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
