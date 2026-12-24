# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tool for INSERT > My Library: `my_library` finds, inserts and adds the person's own parts. The work is in
fission180/ai/actions/library_actions.py, on the steps the window uses (fission180/my_library.py). Pure Python (the MCP server
imports it)."""

from .kit import array, enum, number, schema, string
from .registry import define, example

ONLY = {
    "search": ("search", "category"),
    "insert": ("part", "at"),
    "edit": ("part", "name", "category", "supplier", "number", "link", "license", "words"),
    "add": ("path", "component", "name", "category", "supplier", "number", "link", "license", "words"),
}


def _extra(args, problems):
    action = args.get("action")
    allowed = ONLY.get(action, ())
    for name in sorted(set(args) - {"action"} - set(allowed)):
        if name in {n for names in ONLY.values() for n in names}:
            problems.append("%s is not used by %s" % (name, action))
    if action in ("insert", "edit") and not args.get("part"):
        problems.append("%s needs part: the name of a part that search answered" % action)
    if action == "edit" and not set(args) - {"action", "part"}:
        problems.append("edit needs what changes: name, category, supplier, number, link, license or words")
    if action == "add" and bool(args.get("path")) == bool(args.get("component")):
        problems.append("add needs path (a STEP, IGES or FCStd file) or component (one of this design), one of them")


define(
    "my_library",
    "My Library",
    "import_export",
    "INSERT > My Library, and Add to My Library in the browser",
    "The person's own parts, kept for every design (a folder of theirs). search: by name, size, supplier or part number (empty: all "
    "of them). Look here before drawing a bought part. insert: a copy of a part as a component of the active design, at a point; the "
    "same part again is another occurrence of the first. add: a STEP, IGES or FCStd file, or a component or body of the design, into "
    "the library. edit: another name, category or facts for a part of theirs (taking one out is the person's: the window asks first). supplier, number, link and license: only what the person or the file says, never a guess (left out: 'not stated'). "
    "Fission 180 downloads nothing: the person gets a supplier's file in their own browser. Standard screws, nuts and bearings that "
    "search answers are made by insert_hardware.",
    schema(
        {
            "action": enum(("search", "insert", "add", "edit"), "what to do"),
            "search": string("search: the words, a size or a part number"),
            "part": string("insert, edit: the part's name, or the key search answered"),
            "at": array(number("mm"), "insert: where its origin goes [x, y, z] (default: the design's origin)", 3, 3),
            "path": string("add: the file (a full path)"),
            "component": string("add: a component or a body of this design (its id or name)"),
            "name": string("add: the part's name (default: the file's or the component's)"),
            "category": string("search: only in this one; add: where it goes, as Fasteners or Fasteners/Metric (default: Other)"),
            "supplier": string("add: who sells it"),
            "number": string("add: the supplier's part number"),
            "link": string("add: its web page"),
            "license": string("add: as its maker states it"),
            "words": string("add: more words to find it by"),
        },
        ["action"],
    ),
    needs=(),
    extra=_extra,
    own_id=False,
    title_fn=lambda a: "AI: Insert %s from My Library" % a.get("part", "") if a.get("action") == "insert" else "AI: My Library",
    examples=[
        example({"action": "search", "search": "m5 cap screw"}, "is there one already?"),
        example({"action": "insert", "part": "91290A228", "at": [10, 20, 5]}, "a copy, there"),
    ],
)
