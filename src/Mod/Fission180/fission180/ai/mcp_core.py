# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Model Context Protocol (MCP) messages Fission 180 answers, without any sockets or
files, so it can be unit tested (docs/fission180/dev/briefs/home-cloud-ai.md, section 4.4).

An AI app (Claude Desktop, Gemini CLI, ...) starts fission180_mcp.py and talks JSON-RPC 2.0
to it over stdin / stdout. The stdio transport sends one JSON-RPC message per line: UTF-8
JSON with no newline inside it; anything else the server wants to say goes to stderr.
Fission 180 offers tools, resources and prompts: initialize, ping, tools/list and tools/call
(with text and PNG image results; the documentation tools docs_search, docs_read and
examples_search are answered here from docs_core.py, so they work while Fission 180 is closed),
resources/list, resources/templates/list and
resources/read (the open design, the tool catalogue, the help topics and the documents for
AI models: mcp_resources.py), prompts/list and prompts/get (workflow templates). The tools
come from the catalogue (fission180/ai/catalog). Arguments that break a tool's rules come
back as a tool result with isError and plain sentences (MCP 2025-11-25: input validation
errors are tool execution errors, so the model can correct itself); an unknown tool or
params that are not an object are protocol errors (-32602).

Checked against the MCP specification's text on GitHub
(modelcontextprotocol/modelcontextprotocol, docs/specification/2025-06-18/basic/transports
.mdx and lifecycle.mdx, and schema/2025-11-25/schema.ts) in October 2026:
  * version negotiation: answer the client's version when we support it, else our newest;
  * 2025-06-18 removed JSON-RPC batching, and 2025-11-25 has no batch type either, so a
    JSON array is refused with "Invalid Request";
  * tools carry a "title" (2025-06-18); older clients ignore fields they do not know.
The tools part did not change between the versions below, so one answer fits them all.
"""

import itertools
import json
import threading

from . import approach_core, catalog, docs_core, mcp_resources, tools_core
from .catalog import core_set, wire

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LATEST = PROTOCOL_VERSIONS[0]

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# What every AI app reads first (MCP "instructions"): what Fission 180 is, the workflow and the
# shared rules the tools' descriptions refer to (selectors, picks, sketch planes, curves). From
# the catalogue, like the tools. (wave 8: the essentials, plan_approach first, fit in the first
# 4,000 characters, where Claude Code cuts a server's instructions.)
INSTRUCTIONS = catalog.INSTRUCTIONS

# -- the session with the AI app (wave 8, ai-behaviour) -----------------------------------------
# One server process serves one AI app: what it said it can do at initialize, the way to send it
# a request of ours (MCP elicitation: ask_person's form), the answers we wait for, and the
# watch on its changing calls (the same small step again and again: approach_core.RepeatWatch).
ASK_TIMEOUT = 600.0  # seconds the person has to fill in ask_person's form
# "setting": which tools to list (core_set.SETTINGS; fission180_mcp.py --tools); "tools": the
# list this AI app gets, "all" or "core"; "told": the tools whose rules it was pointed to.
SESSION = {
    "client": {},
    "elicitation": False,
    "sender": None,
    "cancelled": None,
    "setting": "auto",
    "tools": "all",
    "told": set(),
}
_PENDING = {}  # our request id -> {"event", "answer"}
_LOCK = threading.Lock()
_IDS = itertools.count(1)
WATCH = approach_core.RepeatWatch()
# The tools this server answers itself, so they work while Fission 180 is closed.
LOCAL_TOOLS = tuple(docs_core.TOOLS) + ("ask_person",)


def set_sender(send, cancelled=None):
    """How this server sends a message to the AI app (fission180_mcp.Server.send), and the
    ids of the calls the AI app cancelled (a set the server keeps). Only a server that reads
    the AI app's messages while a tool call runs (on another thread) can ask the person
    through the app: the headless server, which runs each call on its reading thread, never
    sets one."""
    SESSION["sender"] = send
    SESSION["cancelled"] = cancelled


def reset_session():
    """Forget the AI app (tests; a new initialize)."""
    SESSION.update(client={}, elicitation=False, tools="all", told=set())
    WATCH.__init__()


def set_tools(setting):
    """Which tools to list: "auto" (by the AI app), "all" or "core" (catalog/core_set.py).
    Anything else counts as auto; answers what was taken."""
    word = str(setting or "").strip().lower()
    SESSION["setting"] = word if word in core_set.SETTINGS else "auto"
    return SESSION["setting"]


def listed_tools():
    """What tools/list answers this AI app."""
    if SESSION["tools"] != "core":
        return tools_core.mcp_tools()
    return tools_core.mcp_tools(core_set.core()) + core_set.extra_tools()


def instructions():
    """The instructions for this AI app: with the short list, how to reach the other tools."""
    if SESSION["tools"] != "core":
        cut = core_set.cuts_instructions(SESSION["client"].get("name"))
        return catalog.ESSENTIALS if cut else INSTRUCTIONS
    return core_set.INSTRUCTION + INSTRUCTIONS.replace(
        "list_tools with goal", "find_tools with goal"
    )


def called(params):
    """(tool, arguments) a tools/call is about: what call_tool carries, else the call's own."""
    name, args = params.get("name"), params.get("arguments", {})
    if name == core_set.CALL and isinstance(args, dict):
        inner = args.get("tool", args.get("name"))
        return catalog.registry.bare(inner), args.get("arguments", {})
    return catalog.registry.bare(name), args


def _client_elicits(capabilities):
    """Whether the AI app can show a form (MCP elicitation, form mode): it declared
    "elicitation" at initialize, as {} (form, MCP 2025-06-18) or with "form" (2025-11-25)."""
    found = (capabilities or {}).get("elicitation") if isinstance(capabilities, dict) else None
    if not isinstance(found, dict):
        return False
    return not found or "form" in found


def _deliver(message):
    """An answer of the AI app to a request of ours: hand it to the call waiting for it."""
    with _LOCK:
        waiting = _PENDING.get(message.get("id"))
    if waiting is None:
        return False
    waiting["answer"] = message
    waiting["event"].set()
    return True


def request_client(method, params, timeout=ASK_TIMEOUT, call_id=None, poll=0.25):
    """Send the AI app a request and wait for its answer: the response message, or None (no
    way to send, no answer in time, or the AI app cancelled the tool call `call_id` meanwhile:
    our request is then cancelled too). Called from the thread that runs a tool call."""
    send = SESSION.get("sender")
    if send is None:
        return None
    ident = "fission180-%d" % next(_IDS)
    waiting = {"event": threading.Event(), "answer": None}
    with _LOCK:
        _PENDING[ident] = waiting
    left = float(timeout)
    try:
        send({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
        while not waiting["event"].wait(min(poll, max(left, 0.0))):
            left -= poll
            cancelled = SESSION.get("cancelled")
            gone = call_id is not None and cancelled is not None and call_id in cancelled
            if gone or left <= 0:
                send(
                    {
                        "jsonrpc": "2.0",
                        "method": "notifications/cancelled",
                        "params": {
                            "requestId": ident,
                            "reason": "the tool call was cancelled" if gone else "no answer",
                        },
                    }
                )
                return None
        return waiting["answer"]
    finally:
        with _LOCK:
            _PENDING.pop(ident, None)


def ask_person(args, call_id=None):
    """ask_person, answered here: the AI app's own form where it can show one (MCP
    elicitation), else the sentence that says to ask in the reply. (text, is_error)"""
    questions = [q for q in args.get("questions") or [] if isinstance(q, dict)]
    if not SESSION.get("elicitation") or SESSION.get("sender") is None:
        return approach_core.NO_FORM_TEXT, False
    schema, order = approach_core.form_schema(questions)
    message = str(args.get("message") or "Fission 180 asks before it starts:")
    answer = request_client(
        "elicitation/create", {"message": message, "requestedSchema": schema}, call_id=call_id
    )
    if answer is None:
        return (
            "The AI app showed no answer in time (or could not show the questions): ask them "
            "in your reply instead.",
            False,
        )
    if "error" in answer:
        detail = (answer.get("error") or {}).get("message", "")
        return (
            "The AI app could not show the questions (%s): ask them in your reply instead."
            % (detail or "no reason given"),
            False,
        )
    return approach_core.answers_text(questions, order, answer.get("result") or {})


def error_response(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _result(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def parse_line(line):
    """One line from stdin -> (message, None), (None, error response) or (None, None) for a
    blank line. Batches (JSON arrays) get an error: MCP does not have them any more."""
    if isinstance(line, bytes):
        try:
            line = line.decode("utf-8")
        except UnicodeDecodeError:
            return None, error_response(None, PARSE_ERROR, "Parse error: the line is not UTF-8")
    text = line.strip().lstrip("﻿")
    if not text:
        return None, None
    try:
        message = json.loads(text)
    except ValueError as exc:
        return None, error_response(None, PARSE_ERROR, "Parse error: %s" % exc)
    if isinstance(message, list):
        return None, error_response(
            None, INVALID_REQUEST, "Invalid Request: JSON-RPC batches are not supported by MCP"
        )
    if not isinstance(message, dict):
        return None, error_response(None, INVALID_REQUEST, "Invalid Request: not a JSON object")
    return message, None


def encode(message):
    """A message as one line of UTF-8 JSON ending in a newline (json escapes the newlines
    inside strings, so the line never breaks)."""
    return (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def negotiate(client_version):
    return client_version if client_version in PROTOCOL_VERSIONS else LATEST


def tool_result(text, image_png_base64=None, is_error=False, earlier_images=None):
    """MCP CallToolResult from the bridge's answer."""
    content = [{"type": "text", "text": text if isinstance(text, str) else str(text)}]
    for image in list(earlier_images or []) + [image_png_base64]:
        if image:
            content.append({"type": "image", "data": image, "mimeType": "image/png"})
    return {"content": content, "isError": bool(is_error)}


def _valid_id(value):
    return isinstance(value, (str, int)) and not isinstance(value, bool)


def handle(message, call_tool, version="0", log=None):
    """Answer one JSON-RPC message (a dict). Returns the response dict, or None when no
    answer is due (notifications, and responses the client sends us).

    call_tool(name, args) -> {"text": str, "image_png_base64": str or None, "is_error": bool}
    version: Fission 180's version, for serverInfo. log: optional callable(str) for problems.
    Never raises."""
    request_id = message.get("id") if isinstance(message, dict) else None
    try:
        return _handle(message, call_tool, version, log)
    except Exception as exc:  # never let a bad message stop the server
        if log:
            log("[Fission 180] MCP: could not answer a message: %s" % exc)
        if isinstance(message, dict) and "id" in message and _valid_id(request_id):
            return error_response(request_id, INTERNAL_ERROR, "Internal error: %s" % exc)
        return None


def _handle(message, call_tool, version, log):
    if not isinstance(message, dict):
        return error_response(None, INVALID_REQUEST, "Invalid Request: not a JSON object")
    method = message.get("method")
    is_notification = "id" not in message
    if method is None:
        if "result" in message or "error" in message:
            _deliver(message)  # (an answer to ask_person's form; others: nothing we asked)
            return None
        if is_notification:
            return None
        return error_response(message.get("id"), INVALID_REQUEST, "Invalid Request: no method")
    if is_notification:
        return None  # notifications/initialized, notifications/cancelled, ...: no reply
    request_id = message["id"]
    if not _valid_id(request_id) or message.get("jsonrpc") != "2.0" or not isinstance(method, str):
        return error_response(
            request_id if _valid_id(request_id) else None,
            INVALID_REQUEST,
            'Invalid Request: needs jsonrpc "2.0", a string or number id and a method',
        )
    params = message.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return error_response(
            request_id, INVALID_PARAMS, "Invalid params: params must be an object"
        )

    if method == "initialize":
        client_version = params.get("protocolVersion")
        if not isinstance(client_version, str):
            return error_response(
                request_id, INVALID_PARAMS, "Invalid params: protocolVersion is missing"
            )
        reset_session()
        capabilities = params.get("capabilities")
        SESSION["client"] = (
            params.get("clientInfo") if isinstance(params.get("clientInfo"), dict) else {}
        )
        SESSION["elicitation"] = _client_elicits(capabilities)
        SESSION["tools"] = core_set.choose(SESSION["setting"], SESSION["client"].get("name"))
        if log and SESSION["tools"] == "core":
            log(
                "[Fission 180] MCP: %s gets the short tool list (--tools all lists every tool)"
                % SESSION["client"].get("name", "this AI app")
            )
        if log and SESSION["elicitation"]:
            log("[Fission 180] MCP: the AI app can show questions (elicitation)")
        return _result(
            request_id,
            {
                "protocolVersion": negotiate(client_version),
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "fission180",
                    "title": "Fission 180",
                    "version": str(version),
                },
                "instructions": instructions(),
            },
        )
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": listed_tools()})
    if method == "tools/call":
        return _call(request_id, params, call_tool, log)
    if method in ("resources/list", "resources/templates/list", "resources/read"):
        return _resources(request_id, method, params, call_tool)
    if method in ("prompts/list", "prompts/get"):
        return _prompts(request_id, method, params)
    return error_response(request_id, METHOD_NOT_FOUND, "Method not found: %s" % method)


def _with_loading(text):
    """plan_approach's answer for an app that knows most tools by name only: which of the
    route's to load, in one go (its "Next: new_design" was refused as not loaded, and each of
    them took a search of its own: blind round 2)."""
    if SESSION["tools"] == "core" or not core_set.on_demand(SESSION["client"].get("name")):
        return text
    try:
        found = approach_core.tools_to_load(
            json.loads(text[text.index("{") :]), {t["name"] for t in catalog.TOOLS}
        )
        names = [n for n in found if n not in catalog.ALWAYS_LOAD]
        if not names:
            return text
        words = (
            "Load what is not loaded yet in one search, before the first call: %s." % ", ".join(names)
        )
        at = text.find("\nNext: ")
        at = at if at >= 0 else text.index("\n{")
        return "%s\n%s%s" % (text[:at], words, text[at:])
    except Exception:
        return text


def _rules_hint(name):
    """After a tool's first refusal in a session: where its every rule is (the tool list has
    the short texts; catalog/wire.py)."""
    if name in SESSION["told"] or name == "get_help":
        return ""
    SESSION["told"].add(name)
    return " (Every rule and examples: get_help topic %s.)" % name


def _call(request_id, params, call_tool, log):
    wrapped = params.get("name") == core_set.CALL
    name, args = called(params)
    if args is None:
        args = {}
    if wrapped and not isinstance(name, str):
        text = 'call_tool needs {"tool": a tool\'s name, "arguments": {...}}.'
        return _result(request_id, tool_result(text, is_error=True))
    if not isinstance(name, str) or not isinstance(args, dict):
        return error_response(
            request_id, INVALID_PARAMS, "Invalid params: tools/call needs a name and arguments"
        )
    if name == core_set.FIND:
        text, is_error = core_set.find(args)
        return _result(request_id, tool_result(text, is_error=is_error))
    entry = tools_core.tool(name)
    if entry is None:
        if wrapped:  # (the call is right, what it asks for is not: the model can correct it)
            return _result(request_id, tool_result(core_set.unknown(name), is_error=True))
        return error_response(request_id, INVALID_PARAMS, "Unknown tool: %s" % name)
    read, problems = catalog.spellings.check(name, args, tools_core.validate)  # ("Top" is XY)
    if problems:
        text = "The %s arguments are not right: %s." % (name, "; ".join(problems))
        text += wire.rules_text(entry, problems) + _rules_hint(name)
        return _result(request_id, tool_result(text, is_error=True))
    if name in docs_core.TOOLS:  # the documentation is read here: works with Fission 180 closed
        text, is_error = docs_core.tool_answer(name, read)
        return _result(request_id, tool_result(text, is_error=is_error))
    if name == "ask_person":  # (wave 8: the AI app's own form, asked from here)
        text, is_error = ask_person(read, request_id)
        return _result(request_id, tool_result(text, is_error=is_error))
    try:
        answer = call_tool(name, args)
    except Exception as exc:
        if log:
            log("[Fission 180] MCP: %s failed: %s" % (name, exc))
        return _result(
            request_id, tool_result("Fission 180 could not run %s: %s" % (name, exc), is_error=True)
        )
    if not isinstance(answer, dict):
        return _result(
            request_id, tool_result("Fission 180 gave no answer for %s." % name, is_error=True)
        )
    text = answer.get("text", "")
    if answer.get("is_error") and str(text).startswith("Not done ("):  # (refused as it is asked)
        text = text.rstrip() + ("" if text.rstrip().endswith((".", ")")) else ".")
        text += _rules_hint(name)
    if name == "plan_approach" and not answer.get("is_error") and isinstance(text, str):
        text = _with_loading(text)
    if entry["changes_design"] and isinstance(text, str):  # (wave 8: the facet-copying guard)
        text += WATCH.note(name, args, True, not answer.get("is_error", False))
    return _result(
        request_id,
        tool_result(
            text,
            answer.get("image_png_base64"),
            answer.get("is_error", False),
            answer.get("earlier_images"),
        ),
    )


def _resources(request_id, method, params, call_tool):
    """resources/list (everything at once: no cursor), resources/templates/list and
    resources/read; an unknown URI is error -32002 (MCP's "Resource not found")."""
    if method == "resources/list":
        return _result(request_id, {"resources": mcp_resources.resources()})
    if method == "resources/templates/list":
        return _result(request_id, {"resourceTemplates": mcp_resources.templates()})
    uri = params.get("uri")
    if not isinstance(uri, str) or not uri:
        return error_response(
            request_id, INVALID_PARAMS, "Invalid params: resources/read needs a uri"
        )
    try:
        contents = mcp_resources.read(uri, call_tool)
    except mcp_resources.ResourceError as exc:
        answer = error_response(request_id, exc.code, str(exc))
        if exc.data is not None:
            answer["error"]["data"] = exc.data
        return answer
    return _result(request_id, {"contents": contents})


def _prompts(request_id, method, params):
    if method == "prompts/list":
        return _result(request_id, {"prompts": mcp_resources.prompts()})
    name = params.get("name")
    if not isinstance(name, str):
        return error_response(
            request_id, INVALID_PARAMS, "Invalid params: prompts/get needs a name"
        )
    try:
        return _result(request_id, mcp_resources.get_prompt(name, params.get("arguments")))
    except mcp_resources.ResourceError as exc:
        return error_response(request_id, exc.code, str(exc))
