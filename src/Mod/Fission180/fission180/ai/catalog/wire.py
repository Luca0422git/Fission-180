# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an AI is sent of each tool: tools/list over MCP and the tools of a chat request.

The catalogue's entries say everything (the documentation, get_help and the checks read
them). An AI pays for its copy in every conversation, so this module makes a small one: the
short description (brief.py), the arguments with their types, choices and defaults, and a
short line for each argument. What every tool shares is said once in the server's
instructions (catalog/__init__.py, SHARED_HELP): lengths may be texts with a unit, what a
selector and a pick look like, whose default is the active body or the newest study.

What is left out is met where it is needed: get_help with the tool's name, and rules_text(),
which a refused call's answer carries. The bounds a schema can say (above 0, exactly 3
items) are left to Fission 180's own checks, which answer in a sentence.

A new tool or argument needs nothing here: its full text is shortened by the rules below.
Pure Python: no FreeCAD, no Qt.
"""

import re

from . import brief, kit

ARG_LIMIT = 90  # characters an argument's shortened text may have
TOOL_LIMIT = 320  # the same for a tool that has no brief.py entry
AGAIN = 18  # an argument's text longer than this is said once in a tool

FACE = "face selector"
EDGE = "edge selector"
# The first selector of a tool shows one: an AI app that hides the instructions from its
# model still gives it the form.
FACE_FIRST = "face selector {normal: [0,0,1], count: 1}"
EDGE_FIRST = "edge selector {parallel: [0,0,1], count: 4}"
PICK = (
    '{"face" | "edge": selector}, {"vertex": [x, y, z]}, {"plane": "XY"}, '
    '{"axis": "X"}, {"origin": true} or {"construct": id}'
)
BODY_PICK = (
    '"XY", "X", {"face" | "edge": selector, "of": step id}, {"vertex": {"at": ...}} or '
    '{"body": step id}'
)
CURVES = '"<sketch id>", {"sketch": id, "at": [x, y]} or {"edge": selector}'

# (how the full text of an argument starts or what it has in it, the brief.ARGS entry)
_SAME = (
    (re.compile(r"replace a file that is already there"), "overwrite"),
    (re.compile(r"^a spline by its control points"), "control_spline"),
    (re.compile(r"^a closed chain: \{line"), "segments"),
    (re.compile(r"^the curve's index \(get_sketch\)"), "curve_index"),
    (re.compile(r"^projected \(purple\) curves by"), "projected"),
    (re.compile(r"^3D curves that follow the model"), "kept"),
    (re.compile(r"^auto \(default: what the dialog"), "operation"),
    (re.compile(r'^"auto": every body the feature'), "bodies_auto"),
    (re.compile(r"^\{field: formula\}"), "expressions"),
    (re.compile(r'^"XY" \| "XZ" \| "YZ" \(an origin plane of'), "plane_or_face"),
    (re.compile(r'^where it goes: "XY"'), "plane_face_construct"),
    (re.compile(r"^Pattern Type Bodies of several"), "pattern_bodies"),
    (re.compile(r"^which snap point of the element"), "snap"),
    (re.compile(r"^\[x, y\] in the view's own mm"), "near"),
    (re.compile(r"^the rebuild's reference"), "reference"),
    (re.compile(r"an edge selector that picks exactly one edge, or a point"), "sheet_edge"),
    (re.compile(r"an edge selector \(get_help topic selectors; give count\) or a list"),
     "sheet_edges"),
    (re.compile(r"expression in Thickness"), "plastic_value"),
    (re.compile(r"^the mesh body: its id"), "mesh_body"),
    (re.compile(r"Faces of a mesh are its triangles"), "mesh_faces"),
    (re.compile(r"^separation / rough: symmetric"), "penetration"),
    (re.compile(r"^\[x, y, z\] in the sketch's coordinates"), "sketch_xyz"),
    (re.compile(r"^the study's id or name \(default: the newest"), "study"),
    (re.compile(r"^the storyboard's name \(default: the active"), "storyboard"),
    (re.compile(r"^where the playhead stands \(seconds"), "playhead"),
)  # fmt: skip
_COMPACT = re.compile(
    r"\((a face|an edge) selector: filters [^;]*; see get_help topic selectors\)\. Give count\."
)
_NAME = re.compile(r"^a descriptive name for (.*?): an unnamed .*$", re.S)
# What the instructions say of every tool (SHARED_HELP), at the end of a text: lengths are mm,
# angles degrees, whose default is the newest or the active one
_SHARED = re.compile(
    r"[ ,;]*(?:\((?:mm|degrees)\)|\(?default: the (?:newest|active)(?: (?:drawing|setup|body|one"
    r"|design))?\)?)$"
)
_SMALL = frozenset("a an the of its or id ids name s this to for is".split())
_FORM = re.compile(r"\[[^\[\]]*\]")
_STOP = re.compile(r"(?<=[.;:)])\s+|,\s+")


def shorten(text, limit):
    """The start of `text`, cut where a sentence or a part of one ends."""
    text = text.strip()
    if len(text) <= limit:
        return text
    best = 0
    for found in _STOP.finditer(text):
        if found.start() > limit:
            break
        best = found.start()
    if not best:
        best = text.rfind(" ", 0, limit)
    out = text[:best].rstrip(" ,;:")
    # (a cut inside brackets or quotes: drop the opened part)
    for opened, closed in ("()", "[]", "{}"):
        if out.count(opened) > out.count(closed):
            out = out[: out.rfind(opened)].rstrip(" ,;:")
    if out.count('"') % 2:
        out = out[: out.rfind('"')].rstrip(" ,;:")
    return out or text[:limit]


def short(entry):
    """A tool's description for the list."""
    text = brief.BRIEF.get(entry["name"])
    return text if text is not None else shorten(entry["description"], TOOL_LIMIT)


# What an item of a list says about itself where the list's own text has said it.
_ONE_OF_THEM = re.compile(
    r"(id of an earlier step|a configuration's name|an action's id|one of them|a splitting tool|a rail \(curves\)"
    r"|a point|one selection set .*|an element of the view|a column's id or name)$"
)


# Texts that say no more than the argument's name and its list of values.
_EMPTY = {"what to do", "what to look at", "what to write", "the operation", "the operations, in order", "the files", "the outputs"}


def argument_text(tool_name, name, node, seen):
    """An argument's description for the list ("" when its name and type say it). seen: what
    this tool's list has shown already ("face", "edge", "pick"..., and its longer texts: the
    same one again is left out, but for the "[x, y, z]" it may begin with)."""
    text = _SHARED.sub("", _argument_text(tool_name, name, node, seen))
    words = set(re.findall(r"[a-z]+", text.lower()))
    if words and words - _SMALL <= set(name.replace("[]", "").split("_")):
        return ""  # ("the view" of the argument view says nothing)
    if text in _EMPTY:
        return ""
    if len(text) <= AGAIN:
        return text
    if ("text", text) in seen:
        form = _FORM.match(text)
        return form.group(0) if form else ""
    seen.add(("text", text))
    return text


def _argument_text(tool_name, name, node, seen):
    full = node.get("description") or ""
    text = brief.ARGS.get("%s.%s" % (tool_name, name))
    if text is not None:
        return text
    for pattern, key in _SAME:
        if pattern.search(full):
            return brief.ARGS[key]
    found = _NAME.match(full)
    if found:
        what = found.group(1).split(":")[0].split(" (")[0]
        # (the instructions ask for a descriptive name of every new body and sketch)
        return "" if what in ("the new body", "the new sketch") else "name for %s" % what

    def once(key, first, later):
        if key in seen:
            return later
        seen.add(key)
        return first

    text = full.replace(kit.LENGTH_TEXT, "").replace(kit.LENGTH_TEXT.strip(), "")
    pieces = (
        (kit.FULL_SELECTOR_SUMMARY, None),
        (kit.PICK_HELP, ("pick", PICK, "a pick")),
        (kit.BODY_PICK_HELP, ("body_pick", BODY_PICK, "a body pick")),
        (kit.CURVES_HELP, ("curves", CURVES, "curves")),
    )
    said = ""
    for piece, how in pieces:
        if piece in text:
            text = text.replace(piece, "")
            if how is None:
                edge = name.startswith("edge") or "straight edge" in text
                how = ("edge", EDGE_FIRST, EDGE) if edge else ("face", FACE_FIRST, FACE)
            said = once(*how)
    found = _COMPACT.search(text)
    if found:
        text = _COMPACT.sub("", text)
        edge = found.group(1) == "an edge"
        said = once(*(("edge", EDGE_FIRST, EDGE) if edge else ("face", FACE_FIRST, FACE)))
    text = shorten(text.strip().rstrip("."), ARG_LIMIT)
    if text in ("mm", "(mm)", "step ids", "ids of earlier steps"):
        text = "" if text.endswith("mm") or text == "(mm)" else "step ids"
    if said:
        text = "%s: %s" % (text.rstrip(": "), said) if text else said
    return text


def _node(tool_name, name, node, seen):
    out = {}
    said = argument_text(tool_name, name, node, seen)
    # a selector or a pick is explained by its text (and the instructions): not key by key
    full = node.get("description") or ""
    explained = kit.FULL_SELECTOR_SUMMARY in full or kit.PICK_HELP in full or _COMPACT.search(full)
    for key, value in node.items():
        if key in ("description", "additionalProperties", "exclusiveMinimum"):
            continue
        if key in ("minItems", "maxItems", "minimum", "maximum"):
            continue
        if key == "default" and value is False:
            continue
        if key == "required" and explained:
            continue
        if key == "properties":
            if not explained:
                out[key] = {k: _node(tool_name, k, v, seen) for k, v in value.items()}
        elif key == "items" and isinstance(value, dict):
            out[key] = _node(tool_name, name + "[]", value, seen)
            told = "%s.%s" % (tool_name, name) in brief.ARGS and "properties" not in out[key]
            if told or (said and _ONE_OF_THEM.match(out[key].get("description") or "")):
                out[key].pop("description", None)  # (the list's own line says it)
        else:
            out[key] = value
    if said:
        out["description"] = said
    return out


def _shape(node):
    """The keys of an argument that is an object or a list of objects (() for others)."""
    inside = node.get("properties") or (node.get("items") or {}).get("properties") or {}
    return tuple(inside)


def schema(entry):
    """A tool's arguments for the list: every name, type, choice and default, short texts. A
    second argument with the same keys as an earlier one (a joint's two sides) refers to it."""
    source = entry["input_schema"]
    seen = set()
    shapes = {}
    props = {}
    for name, node in source.get("properties", {}).items():
        shape = _shape(node)
        first = shapes.get(shape) if len(shape) >= 3 else None
        props[name] = _node(entry["name"], name, node, seen)
        if first is not None and "properties" in props[name]:
            del props[name]["properties"]
            props[name].pop("required", None)
            props[name]["description"] = "an object like %s's" % (
                first if "items" not in source["properties"][first] else "one of " + first
            )
        elif shape:
            shapes.setdefault(shape, name)
    out = {"type": "object", "properties": props}
    if source.get("required"):
        out["required"] = list(source["required"])
    return out


def chat_tool(entry):
    """The entry as a chat request's tool (providers read name, description, input_schema)."""
    return {
        "name": entry["name"],
        "title": entry["title"],
        "description": short(entry),
        "input_schema": schema(entry),
    }


# -- the rules a refused call needs -------------------------------------------------------------
RULES_LIMIT = 700  # characters of rules a refusal carries at most


def rules_text(entry, problems):
    """What a refusal adds: the names of the tool's arguments when one was not known, and the
    full rules of the arguments it names, where the list's text left something out."""
    props = entry["input_schema"].get("properties", {})
    out = []
    if props and any(
        "is not a known argument" in str(p) and "did you mean" not in str(p) for p in problems
    ):
        out.append("%s takes %s." % (entry["name"], ", ".join(props)))
    left = RULES_LIMIT
    for name, node in props.items():
        if not any(re.match(re.escape(name) + r"(?![\w])", str(p)) for p in problems):
            continue
        full = (node.get("description") or "").strip()
        if len(full) <= len(argument_text(entry["name"], name, node, set())) + 20:
            continue
        if len(full) > left:
            continue
        left -= len(full)
        out.append("%s: %s" % (name, full))
    return " " + " ".join(out) if out else ""
