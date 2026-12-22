# SPDX-License-Identifier: LGPL-2.1-or-later
"""run_steps: several tool calls in one (2026-12-22). A plain bracket took an AI 17 building
calls, each a round trip through its app; the steps themselves took 2 seconds. The steps are
the same tools with the same arguments, checked all together before the first one runs."""

import re

from . import kit, registry, spellings
from .kit import array, enum, schema, string
from .registry import define, example

MOST = 60
PICTURES = 4  # (each costs the AI some 1,000 tokens)
# A tool that destroys is asked for by itself (an AI app may ask the person first, by tool
# name); undo and redo would cut the group; the others are answered outside the program.
ALONE = ("run_steps", "undo", "redo", "ask_person", "close_design", "switch_design")
REFERENCE = re.compile(r"\$(\d+)$")


def not_inside(tool, args=None):
    """Why `tool` cannot be a step of run_steps, or ""."""
    entry = registry.BY_NAME.get(tool)
    if entry is None:
        return "there is no tool called %r" % tool
    if tool == "modify_drawing" and (args or {}).get("kind") in ("move", "rotate"):
        return ""  # (only its delete takes something away)
    if tool in ALONE or entry["destructive"] or entry["category"] == "help":
        why = ""
        if entry["destructive"]:
            why = " (it deletes: the person may be asked). Take it out, run the rest, then call it"
        return "%s is called by itself, not in run_steps%s" % (tool, why)
    return ""


def references(value):
    """The numbers of the steps a step's arguments name as "$3"."""
    if isinstance(value, dict):
        return [n for v in value.values() for n in references(v)]
    if isinstance(value, list):
        return [n for v in value for n in references(v)]
    found = REFERENCE.match(value) if isinstance(value, str) else None
    return [int(found.group(1))] if found else []


def _extra_run_steps(args, problems):
    steps = args.get("steps")
    if not isinstance(steps, list):
        return
    from . import validate  # (the whole catalogue's: this module is a part of it)

    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            continue  # (the schema says it)
        tool, given = step.get("tool"), step.get("args", {})
        where = "step %d (%s)" % (i, tool)
        why = not_inside(tool, given) if isinstance(tool, str) else ""
        if why:
            problems.append("step %d: %s" % (i, why))
            continue
        for key in step:
            if key not in ("tool", "args", "expect"):
                problems.append("%s: %s goes inside args" % (where, key))
        _read, wrong = spellings.check(tool, given, validate)
        problems.extend("%s: %s" % (where, text) for text in wrong)
        for n in references(given):
            if not 0 < n < i:
                problems.append("%s: $%d is no step before it" % (where, n))


define(
    "run_steps",
    "Run several steps",
    "timeline",
    "Several commands in a row, as one Undo step",
    "Run several tools in one call, in order, as one Undo step: the way to build a part you "
    "have planned (sketch, extrude, holes, fillets, then check_design and render). steps: "
    '[{"tool": "extrude", "args": {...}}, ...], the same tools and arguments as single calls. '
    'Refer to an earlier step by the name you gave it, by the id it will get, or by "$2" (what '
    "step 2 made). All arguments are checked before anything runs. A step that fails stops the "
    "run: the steps before it stand, and the answer says which one failed and why, so give "
    'only the rest again (on_error "undo": take everything back). Each step answers with its '
    "id and any warning; the bodies are told once, at the end. Not in it: tools that delete, "
    "undo, redo, questions and help. Several renders give several pictures (the last %d)."
    % PICTURES,
    schema(
        {
            "steps": array(
                {
                    "type": "object",
                    "properties": {
                        "tool": string("a tool's name"),
                        "args": {"type": "object", "description": "its arguments"},
                    },
                    "required": ["tool"],
                },
                "the calls, in order",
                1,
                MOST,
            ),
            "name": string("what this builds (the Undo step's name)"),
            "on_error": enum(["stop", "undo"], default="stop"),
        },
        ["steps"],
    ),
    needs=(),
    core=True,
    own_id=False,
    extra=_extra_run_steps,
    title_fn=lambda a: "AI: %s" % (a.get("name") or "Several steps"),
    examples=[
        example(
            {
                "name": "Plate with a hole",
                "steps": [
                    {
                        "tool": "create_sketch",
                        "args": {
                            "plane": "XY",
                            "geometry": [{"rect": [0, 0, 60, 40]}],
                            "name": "Plate outline",
                        },
                    },
                    {
                        "tool": "extrude",
                        "args": {"profile": "Plate outline", "distance": 8, "name": "Plate"},
                    },
                    {
                        "tool": "hole",
                        "args": {
                            "face": {"normal": [0, 0, 1], "count": 1},
                            "at": [30, 20, 8],
                            "diameter": 6,
                            "through_all": True,
                        },
                    },
                    {
                        "tool": "fillet",
                        "args": {"edges": {"parallel": [0, 0, 1], "count": 4}, "radius": 5},
                    },
                    {"tool": "render", "args": {}},
                ],
            },
            "a plate, its hole and rounded corners, with a picture, in one call",
        )
    ],
)
_ = kit
