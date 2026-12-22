# SPDX-License-Identifier: LGPL-2.1-or-later
"""The short tool list for AI apps that put every listed tool into the model's context.

Claude Code and Claude Desktop load tools on demand (tool search: the model sees the names and
fetches the definitions it needs), so they get all the tools. Most other apps hand the model
everything tools/list answers, in every message: 200 definitions cost tens of thousands of
tokens and make a model pick worse. Those apps get CORE, the tools nearly every job uses, and
two more: find_tools answers the full definitions for a goal in plain words, call_tool runs any
tool by its name. Nothing is lost, one step is added.

Which list an app gets (choose()): the setting first (fission180_mcp.py --tools all | core, or
the FISSION180_AI_TOOLS environment variable), else the name the app gives at initialize.
MCP up to 2025-11-25, the newest version Fission 180 speaks, lets a server decide this per
client; the revision after it (2026-07-28) wants one list per server, whoever asks: when it is
taken up, the setting alone must decide (docs/fission180/parity/ai.md, "The short tool list").
Pure Python: no FreeCAD, no Qt.
"""

import difflib
import json

from . import registry, wire

SETTINGS = ("auto", "all", "core")
ENVIRONMENT = "FISSION180_AI_TOOLS"
# How the apps that load tools on demand name themselves (clientInfo.name at initialize):
# Claude Code "claude-code", Claude Desktop "claude-ai", Cowork "local-agent-mode-...".
ON_DEMAND = ("claude", "anthropic", "local-agent-mode")

# The ones that cut a server's instructions after 4,096 characters: they get the essentials
# only (the rest ended in the middle of a sentence: blind round 2).
CUTS = ("claude-code", "local-agent-mode")

CORE = (
    "plan_approach",
    "get_help",
    "inspect_design",
    "query_geometry",
    "check_design",
    "render",
    "measure",
    "create_sketch",
    "extrude",
    "revolve",
    "hole",
    "fillet",
    "chamfer",
    "shell",
    "primitive",
    "rectangular_pattern",
    "circular_pattern",
    "mirror",
    "combine",
    "move_copy",
    "set_parameter",
    "get_step",
    "edit_step",
    "delete_step",
    "rename",
    "undo",
    "run_steps",
    "new_design",
    "open_design",
    "save",
    "import_file",
    "export",
)


def core():
    """The names of CORE this Fission 180 has."""
    return [name for name in CORE if name in registry.BY_NAME]


FIND = "find_tools"
CALL = "call_tool"
FOUND_LIMIT = 3  # definitions find_tools answers for a goal; the next ones by name

INSTRUCTION = (
    "This list has the most used tools. Fission 180 has over 200: find_tools (goal in plain "
    'words, or names) answers the definitions of the others, and call_tool {"tool": name, '
    '"arguments": {...}} runs any of them. '
)


def choose(setting, client_name):
    """ "all" or "core" for this AI app."""
    if setting in ("all", "core"):
        return setting
    name = str(client_name or "").strip().lower()
    if not name or any(word in name for word in ON_DEMAND):
        return "all"  # (an app that gives no name: nothing is held back from it)
    return "core"


def on_demand(client_name):
    """Whether this AI app shows the model the tools' names and loads a definition when asked."""
    name = str(client_name or "").strip().lower()
    return any(word in name for word in ON_DEMAND)


def cuts_instructions(client_name):
    name = str(client_name or "").strip().lower()
    return any(word in name for word in CUTS)


def extra_tools():
    """find_tools and call_tool, in tools/list shape."""
    return [
        {
            "name": FIND,
            "title": "Find tools",
            "description": "Find Fission 180's other tools and get their definitions: sheet "
            "metal, plastic, surface, mesh, loft, sweep, thread, gear, hardware, assembly, "
            "joints, drawings, stress simulation, milling, animation, sketch constraints, 3D "
            "print... Then run them with call_tool.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "goal": {
                        "type": "string",
                        "description": 'what to do, in plain words ("bend a flange")',
                    },
                    "names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "or the tools' names",
                    },
                },
            },
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        },
        {
            "name": CALL,
            "title": "Call a tool by name",
            "description": "Run any Fission 180 tool by its name, with the arguments its "
            "definition (find_tools) takes.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tool": {"type": "string", "description": "the tool's name"},
                    "arguments": {"type": "object", "description": "that tool's arguments"},
                },
                "required": ["tool"],
            },
            "annotations": {"destructiveHint": True, "openWorldHint": False},
        },
    ]


def _definition(entry):
    return json.dumps(
        {
            "name": entry["name"],
            "description": wire.short(entry),
            "arguments": wire.schema(entry),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def close_names(name, n=4):
    return difflib.get_close_matches(str(name), list(registry.BY_NAME), n=n, cutoff=0.5)


def unknown(name):
    """The sentence for a tool that does not exist."""
    close = close_names(name)
    return "There is no tool called %r%s. find_tools finds tools by what they do." % (
        name,
        " (close: %s)" % ", ".join(close) if close else "",
    )


def find(args):
    """find_tools' answer: (text, is_error)."""
    from .. import approach_core

    args = args if isinstance(args, dict) else {}
    names = args.get("names")
    names = [names] if isinstance(names, str) else names
    names = [registry.bare(str(n)) for n in names] if isinstance(names, list) else []
    goal = args.get("goal")
    if names:
        found = [registry.BY_NAME[n] for n in names if n in registry.BY_NAME]
        lines = [_definition(e) for e in found]
        lines += [unknown(n) for n in names if n not in registry.BY_NAME]
        return "\n".join(lines), not found
    if not isinstance(goal, str) or not goal.strip():
        groups = []
        for key, title in registry.CATEGORIES:
            some = [t["name"] for t in registry.TOOLS if t["category"] == key]
            if some:
                groups.append("%s: %s" % (title, ", ".join(some)))
        return "Give goal or names. Every tool:\n" + "\n".join(groups), False
    ranked = [n for n, _score in approach_core.find_tools(goal, registry.BY_NAME, limit=12)]
    if not ranked:
        return "No tool matches %r: try other words, or call find_tools without arguments " \
            "for every name." % goal, False  # fmt: skip
    listed = [n for n in ranked if n in CORE]
    others = [n for n in ranked if n not in CORE]
    lines = [_definition(registry.BY_NAME[n]) for n in others[:FOUND_LIMIT]]
    if listed:
        lines.append("Also for this, in your list already: %s." % ", ".join(listed[:4]))
    if others[FOUND_LIMIT:]:
        lines.append(
            "Less likely (find_tools names gives their definitions): %s."
            % ", ".join(others[FOUND_LIMIT:])
        )
    return "\n".join(lines), False
