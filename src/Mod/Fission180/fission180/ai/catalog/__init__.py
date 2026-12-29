# SPDX-License-Identifier: LGPL-2.1-or-later
"""The catalogue of AI tools: the single source of truth for every tool an AI can call in
Fission 180 (docs/fission180/dev/cadcraft-lessons.md idea 3; brief home-cloud-ai.md section 4.2).

Each tool has an id (its name), a title, a description written for an AI model, the place
of the Fusion command it copies ("SOLID > CREATE > Extrude"), a category, the JSON Schema of
its arguments (units and defaults described), example calls, the design steps (ops) it
builds, whether it only reads or changes the design (or writes files), and what it needs
before it can run (availability() says why not, in a sentence). Everything that offers tools
reads this list: the MCP server's tools/list (mcp_core), the AI bridge and the headless
backend (fission180/ai/executor.py), the built-in chat panel's tool definitions (chat_core),
the Claude extension's manifest (installers) and the generated documentation.

The tools are defined in the modules below, grouped like Fusion's ribbon: core_tools (the
first sixteen, whose names and argument shapes never change), sketch_tools, create_tools,
modify_tools, more_tools (surface, construct, assemble, inspect), history_tools
(timeline, parameters, files, drawings, view, help), verify_tools (the tools an agent checks
its own work with: inspect_design, query_geometry, check_design, render, diff_design),
docs_tools (the documentation: docs_search, docs_read, examples_search), sheetmetal_tools and
plastic_tools (the SHEET METAL and PLASTIC tabs), manufacture_tools and animation_tools (the
MANUFACTURE and ANIMATION workspaces). There is no tool
that runs arbitrary code. Pure Python: no FreeCAD, no Qt (the MCP server an AI app starts
imports it).
"""

import copy
import re

from .. import approach_core
from . import kit, registry, spellings  # noqa: F401  (spellings: arguments as they are meant)
from . import core_tools  # noqa: F401  (the first sixteen first: tools/list keeps their order)

# wave 8, ai-behaviour: how an AI decides, asks and shows its work (right after the sixteen:
# an AI app reads tools/list top down)
from . import approach_tools  # noqa: F401  (plan_approach, ask_person, show_workspace)
from . import sketch_tools  # noqa: F401
from . import create_tools  # noqa: F401
from . import modify_tools  # noqa: F401
from . import more_tools  # noqa: F401
from . import history_tools  # noqa: F401
# wave 8, ai-drawing: every command of the DRAWING workspace (the six drawing tools of
# history_tools.py moved there, first, in their old order)
from . import drawing_tools  # noqa: F401
from . import verify_tools  # noqa: F401  (checking: inspect_design, query_geometry, render...)
from . import docs_tools  # noqa: F401  (documentation: docs_search, docs_read, examples_search)
from . import simulate_tools  # noqa: F401  (Static Stress simulation, beta 3)
from . import shape_tools  # noqa: F401  (Shape Optimization, a study type of simulate_tools)
from . import rebuild_tools  # noqa: F401  (Auto Timeline: rebuild with a timeline, beta 3)
from . import sheetmetal_tools  # noqa: F401  (the SHEET METAL tab)
from . import plastic_tools  # noqa: F401  (the PLASTIC tab)
from . import manufacture_tools  # noqa: F401  (the MANUFACTURE workspace, wave 7)
from . import wire  # noqa: F401  (what is sent of a tool: the short copy)
from . import animation_tools  # noqa: F401  (the ANIMATION workspace, wave 7)
from . import render_tools  # noqa: F401  (the RENDER workspace, track F)

# wave 8, ai-workspaces
from . import make_tools  # noqa: F401,E402  (UTILITIES > MAKE: 3D Print, Export Everything)
# wave 8, ai-design: the DESIGN workspace's commands that had no tool (ASSEMBLE, INSERT,
# CONSTRUCT's User Coordinate System, base features, Compute All, INSPECT's analyses)
from . import design2_tools  # noqa: F401,E402
# wave 8, ai-mesh: the MESH tab (inspect_mesh, convert_mesh, mesh_prepare, mesh_modify,
# tessellate, mesh_section_sketch); its own category "mesh" is entered by the module
from . import mesh_tools  # noqa: F401,E402
from . import form_tools  # noqa: F401,E402  (the FORM workspace: create_form, edit_form, get_form)
# gap G-66: the CONFIGURE panel (list / edit / export_configurations)
from . import configuration_tools  # noqa: F401,E402
from . import electronics_tools  # noqa: F401,E402  (the ELECTRONICS workspace)
from . import library_tools  # noqa: F401,E402  (INSERT > My Library)
from . import lattice_tools  # noqa: F401,E402  (SOLID > MODIFY > Volumetric Lattice)
from . import generative_tools  # noqa: F401,E402  (the GENERATIVE DESIGN workspace)
from . import code_tools  # noqa: F401,E402  (SOLID > CREATE > Code)
from . import partdown_tools  # noqa: F401,E402  (import_partdown: a design written as text)
from . import batch_tools  # noqa: F401,E402  (run_steps: several calls in one)
from .kit import (  # noqa: F401  (the shared texts, re-exported)
    BODY_PICK_HELP,
    CURVES_HELP,
    EDGE_TYPES,
    EXPRESSION_HELP,
    FACE_TYPES,
    GEOMETRY_HELP,
    MORE_GEOMETRY_HELP,
    PICK_HELP,
    SELECTOR_HELP,
    SELECTOR_KEYS,
    SKETCH_HELP,
    STEP_HELP,
    UNITS,
)

# The tools that make bodies or sketches take a "name" for them (ai/naming.py: an AI must name
# what it makes; this way it does in the same call): sketch tools name their sketch, the others
# their body (several bodies: "<name> 2", "<name> 3"...). Here, not in naming.py: the MCP
# server an AI app starts carries the catalogue without FreeCAD.
SKETCH_TOOLS = ("create_sketch", "create_curve_sketch")
NAMEABLE = SKETCH_TOOLS + (
    "extrude", "revolve", "sweep", "loft", "primitive", "coil", "pipe", "gear", "surface",
    "insert_hardware", "mirror", "combine", "split_body", "silhouette_split", "move_copy",
    "new_body", "pattern", "rectangular_pattern", "circular_pattern", "pattern_on_path",
    "import_file", "emboss", "rib", "web", "flange", "lofted_flange", "boss", "boss_fastener",
    "rest", "snap_fit", "code_part",
)  # fmt: skip
# Tools whose name goes to the sketch they draw for the step (and to the body they make, when
# they make one) rather than to a new body: how their "name" argument is described.
NAME_WHAT = {
    "boss": 'what this makes: its sketch of the boss points becomes "<name> sketch" (with '
    'fastener, the screws\' body "<name>")',
    "boss_fastener": "the screws' new body",
    "rest": 'what this makes: its sketch of the rest\'s rectangle becomes "<name> sketch"',
    "snap_fit": 'what this makes: its sketch of the hook points becomes "<name> sketch"',
    "flange": "the new body (base / contour with operation new_body or new_component)",
}


def _add_name_argument():
    for name in NAMEABLE:
        entry = registry.BY_NAME.get(name)
        if entry is None:
            continue
        props = entry["input_schema"].setdefault("properties", {})
        if "name" in props:
            continue
        what = "the new sketch" if name in SKETCH_TOOLS else "the new body (several: numbered; no new body: the step)"
        what = NAME_WHAT.get(name, what)
        props["name"] = {
            "type": "string",
            "description": "a descriptive name for %s: an unnamed body or sketch must be renamed "
            "before the next change" % what,
        }


_add_name_argument()


def _list_every_category():
    """list_tools' category takes every category, also those a tool module added to the
    registry after history_tools was read (rebuild, and any new one). (wave 8, ai-behaviour)"""
    entry = registry.BY_NAME.get("list_tools")
    if entry is not None:
        entry["input_schema"]["properties"]["category"]["enum"] = list(registry.CATEGORY_KEYS)


_list_every_category()


def _lengths_take_text():
    """(units hunt) every length of every tool also takes a text with its unit."""
    for entry in registry.TOOLS:
        kit.lengths_take_text(entry["input_schema"])


_lengths_take_text()
TOOLS = registry.TOOLS
TOOL_NAMES = tuple(t["name"] for t in TOOLS)
CATEGORIES = registry.CATEGORIES
NEEDS = registry.NEEDS
LEGACY_NAMES = (
    "get_design",
    "screenshot",
    "measure",
    "create_sketch",
    "extrude",
    "revolve",
    "fillet",
    "chamfer",
    "hole",
    "pattern",
    "shell",
    "set_parameter",
    "undo",
    "redo",
    "save",
    "export",
)
# Ops of the step language that are test helpers of the golden models, not things a person
# does in Fusion: no tool builds them (the unit tests check every other op has a tool).
TEST_ONLY_OPS = (
    "check",
    "reopen",
    "age",
    "measure_bodies",
    "measure_components",
    "construct_extrude",  # (create_sketch "on" + extrude does the same)
    "sf_path_sketch",  # (create_curve_sketch draws the same lines and arcs)
    "fillet",  # PartDesign's plain fillet (fillet builds Fission 180's, blend_fillet)
    "chamfer",
    "revolve",  # PartDesign's plain revolve (revolve builds Fission 180's, sf_revolve)
    "mirror",  # PartDesign's plain mirror (mirror builds Fusion's dialog, fusion_mirror)
)
# Ops a person can do that no tool builds YET, named in docs/fission180/known-issues.md. Remove
# an op here when its tool lands (a unit test fails while a tool lists an op that is still here).
# (Empty since the SHEET METAL, PLASTIC and SURFACE > MODIFY tools landed, and again since the
# MANUFACTURE and ANIMATION tools of wave 7: manufacture_tools.py, animation_tools.py.)
AI_TOOLS_TO_COME = ()


def tool(name):
    """The tool's entry for this name, or None."""
    return registry.BY_NAME.get(registry.bare(name))


def is_read_only(name):
    entry = tool(name)
    return entry is not None and registry.is_read_only(entry)


def changes_design(name):
    """Whether a call of this tool may leave a design changed (an unknown tool: yes)."""
    entry = tool(name) if isinstance(name, str) else None
    return entry is None or bool(entry["changes_design"])


def public(entry):
    """A tool as plain JSON (for `fission180-cli tools`, the documentation, list_tools)."""
    return {
        "name": entry["name"],
        "title": entry["title"],
        "category": entry["category"],
        "ribbon": entry["ribbon"],
        "description": entry["description"],
        "input_schema": copy.deepcopy(entry["input_schema"]),
        "examples": copy.deepcopy(entry["examples"]),
        "ops": list(entry["ops"]),
        "read_only": registry.is_read_only(entry),
        "changes_design": entry["changes_design"],
        "writes_files": entry["writes_files"],
        "destructive": entry["destructive"],
        "needs": list(entry["needs"]),
        "kind": entry["kind"],
    }


def catalogue():
    """The whole catalogue as plain JSON."""
    return {
        "format": 1,
        "units": UNITS,
        "categories": [{"key": k, "title": t} for k, t in CATEGORIES],
        "tools": [public(t) for t in TOOLS],
    }


# wave 8, ai-behaviour: the tools an AI app that loads tools on demand (Claude Code's tool
# search: only the names and the server's instructions load at the start) should have from the
# first turn, marked with _meta "anthropic/alwaysLoad" (code.claude.com/docs/en/mcp, "Mark a
# tool to load upfront"; other apps ignore _meta). Few on purpose: each costs context.
ALWAYS_LOAD = ("plan_approach", "ask_person", "list_tools", "get_help", "inspect_design")


def mcp_tool(item):
    """One tool in MCP "tools/list" shape: the short texts of catalog/wire.py. (A client takes
    a missing hint as its default: not read-only, destructive, open world. A tool that only reads
    needs no more than that said.)"""
    if registry.is_read_only(item):
        hints = {"readOnlyHint": True}
    else:
        hints = {"destructiveHint": bool(item["destructive"]), "openWorldHint": False}
    row = {
        "name": item["name"],
        "title": item["title"],
        "description": wire.short(item),
        "inputSchema": wire.schema(item),
        "annotations": hints,
    }
    if item["name"] in ALWAYS_LOAD:
        row["_meta"] = {"anthropic/alwaysLoad": True}
    return row


def mcp_tools(names=None):
    """The tools in MCP "tools/list" shape: all of them, or these (in catalogue order)."""
    return [mcp_tool(item) for item in TOOLS if names is None or item["name"] in names]


# After the first sixteen, the tools an AI app that takes only some tools gets first (the
# built-in chat with a provider that limits how many tools a request may carry).
CHAT_ORDER = (
    "plan_approach",  # (wave 8, ai-behaviour)
    "list_tools",
    "get_help",
    "docs_search",
    "docs_read",
    "examples_search",
    "inspect_design",
    "query_geometry",
    "check_design",
    "render",
    "diff_design",
    "show_workspace",  # (wave 8, ai-behaviour)
    # (beta 3, at-tools: Rebuild with Timeline (AI)... hands the chat a rebuild: its tools must
    # be there also for a local model that takes only 48)
    "start_rebuild",
    "describe_reference",
    "compare_to_reference",
    "finish_rebuild",
    "get_timeline",
    "get_step",
    "edit_step",
    "physical_properties",
    "get_sketch",
    "add_to_sketch",
    "set_sketch_dimension",
    "sketch_dimension",
    "sketch_constraint",
    "create_curve_sketch",
    "primitive",
    "press_pull",
    "sweep",
    "loft",
    "mirror",
    "rectangular_pattern",
    "circular_pattern",
    "draft",
    "fillet_sets",
    "move_copy",
    "combine",
    "construct_plane",
    "list_parameters",
    "set_model_parameter",
    "roll_timeline",
    "suppress_step",
    "delete_step",
    "new_design",
    "open_design",
    "save_as",
    "list_designs",
    "physical_material",
    "appearance",
    "thread",
    "emboss",
    "set_view",
)


def chat_tools(limit=None):
    """The tools for an AI provider's request; at most `limit` (OpenAI takes 128 tools, a
    small local model far fewer): the first sixteen, then CHAT_ORDER, then the rest in
    catalogue order."""
    order = list(LEGACY_NAMES) + [n for n in CHAT_ORDER if n not in LEGACY_NAMES]
    tools = [tool(n) for n in order if tool(n) is not None]
    tools += [t for t in TOOLS if t["name"] not in order]
    return tools if limit is None else tools[:limit]


# -- validation -------------------------------------------------------------------------------
def lengths_from_text(tool_name, args, read, given=None, other=None):
    """The arguments with every length given as a text ("1 1/2 in") made mm by `read`:
    (args, problems)."""
    item = tool(tool_name)
    if item is None or not isinstance(args, dict):
        return args, []
    return kit.lengths_from_text(item["input_schema"], args, read, given=given, other=other)


def validate(tool_name, args):
    """A list of plain-sentence problems with these arguments (empty: they are fine)."""
    item = tool(tool_name)
    if item is None:
        return [
            "there is no tool called %r (call list_tools for the %d tools)"
            % (tool_name, len(TOOLS))
        ]
    if args is None:
        args = {}
    problems = []
    kit.check(item["input_schema"], args, "", problems)
    if isinstance(args, dict) and not problems:
        for key, element in item["_selectors"].items():
            if key in args:
                kit.check_selector(args[key], key, element, problems)
        kit.check_marked(item["input_schema"], args, "", problems)
        if item["_extra"] is not None:
            item["_extra"](args, problems)
    unique = []
    for problem in problems:  # (a selector checked by its schema and by a tool's rule)
        if problem not in unique:
            unique.append(problem)
    return unique


def to_steps(tool_name, args, step_id):
    """The design steps (golden step language) a valid call makes; [] for the tools the
    executor does itself. Call validate() first: this assumes the arguments are valid."""
    item = tool(tool_name)
    if item is None:
        raise ValueError("there is no tool called %r" % tool_name)
    if item["_steps"] is None:
        return []
    return item["_steps"](args or {}, step_id)


def step_title(tool_name, args):
    """The undo / timeline title of a call, e.g. "AI: Extrude 10 mm"."""
    a = args if isinstance(args, dict) else {}
    item = tool(tool_name)
    if item is None:
        return "AI: %s" % tool_name
    if item["_title"] is not None:
        try:
            return item["_title"](a)
        except Exception:
            pass
    return "AI: " + item["title"]


def availability(tool_name, state):
    """(True, "") when the tool can run now, else (False, the reason in a sentence). state:
    {"design": a design is open, "solid": it has a solid body, "gui": the Fission 180 window is
    there, "drawing": it has a drawing, "lattice_refused": why its lattices cannot be in a study}."""
    item = tool(tool_name)
    if item is None:
        return False, "There is no tool called %r." % tool_name
    for need in item["needs"]:
        if need in ("solid", "study_body") and not state.get("design"):
            return False, NEEDS["design"]
        if not state.get(need):
            if need == "study_body" and state.get("lattice_refused"):
                return False, state.get("lattice_refused")
            if need in ("solid", "study_body") and state.get("mesh"):
                return False, NEEDS[need] + registry.ONLY_MESHES
            return False, NEEDS[need]
    return True, ""


def workspace_of(name_or_entry):
    """The workspace whose ribbon has a tool's command ("any": help, files, the view)."""
    entry = tool(name_or_entry) if isinstance(name_or_entry, str) else name_or_entry
    return approach_core.workspace_of(entry["category"]) if entry else None


def tool_list(state=None, category=None, workspace=None, goal=None, limit=12):
    """[{name, title, category, ribbon, read_only, available, why_not}] for list_tools; with a
    filter (category, workspace, goal) also each tool's workspace and its purpose (the first
    sentence of its description). goal: plain words ("round the edges"): the best tools for
    it first (approach_core.find_tools), at most `limit`."""
    items = TOOLS
    if goal:
        ranked = approach_core.find_tools(goal, registry.BY_NAME, limit=limit)
        items = [registry.BY_NAME[name] for name, _score in ranked]
    filtered = bool(category or workspace or goal)
    rows = []
    for item in items:
        if category and item["category"] != category:
            continue
        where = approach_core.workspace_of(item["category"])
        if workspace and where != workspace:
            continue
        row = {
            "name": item["name"],
            "title": item["title"],
            "category": item["category"],
            "ribbon": item["ribbon"],
            "read_only": registry.is_read_only(item),
        }
        if filtered:
            row["workspace"] = where
            row["purpose"] = approach_core.purpose(item["description"])
        if state is not None:
            ok, why = availability(item["name"], state)
            row["available"] = ok
            if not ok:
                row["why_not"] = why
        rows.append(row)
    return rows


def tool_list_words(args, rows):
    """The sentence before list_tools' JSON (wave 8, ai-behaviour)."""
    args = args if isinstance(args, dict) else {}
    goal, ws, cat = args.get("goal"), args.get("workspace"), args.get("category")
    if goal and not rows:
        return (
            "No tool matches %r: try other words, plan_approach for a whole job, or get_help "
            "topic tools for every tool." % goal
        )
    if goal:
        return "The tools for %r, best first: %s. Every tool works from any workspace." % (
            goal,
            ", ".join(r["name"] for r in rows[:6]),
        )
    if ws or cat:
        return "%d tools of %s. Every tool works from any workspace." % (
            len(rows),
            "the %s workspace" % ws if ws else "category %s" % cat,
        )
    return (
        "%d tools by category. Give goal (plain words), workspace or category to see what "
        "each one does." % len(rows)
    )


# -- help -------------------------------------------------------------------------------------
OVERVIEW = (
    "Fission 180 is a parametric CAD program (built on FreeCAD) that works like Autodesk Fusion. "
    "These tools build and change the design open in Fission 180 step by step in its timeline, "
    "with the same code as Fission 180's own dialogs; every change is one undo step (show_hide and "
    "activate are none). "
    + UNITS
    + " Faces and edges are picked with selectors that describe their geometry (get_help "
    "topic selectors), never by internal names. " + STEP_HELP + " Errors come back as plain "
    "sentences: read them, fix the arguments and try again; a size that does not fit (a "
    "fillet radius, a shell thickness, a draft angle...) is refused with the largest value "
    "that does, never built smaller in its place. Read-only tools (inspect_design, "
    "query_geometry, check_design, render, diff_design, get_design, get_timeline, get_step, "
    "measure, physical_properties...) never change anything. Before a job of more than one "
    "step, plan_approach gives the route, the questions to ask and the cost (get_help topic "
    "approach)."
)
# wave 8, ai-behaviour (Luca, 2026-11-13: "ask the right questions before starting ... decide
# what tools to use in a responsible and efficient way")
APPROACH_HELP = (
    "Before you build (any job bigger than one step): 1. Call plan_approach with the person's "
    "words and the body, mesh or drawing it is about: it reads the design and answers the "
    "route (the tools in order, the cheapest that does the job), the questions to ask first and "
    "what is slow. 2. Ask its open questions in one message, with their defaults (ask_person "
    "shows them as a form where the AI app can; otherwise ask in your reply), and wait. Never "
    "ask what you can measure or read (sizes, units, what the design has: inspect_design, "
    "measure). 3. Before a step that takes minutes (a big study, a big mesh), say how long it "
    "will take. Then build: run_steps takes the steps you already know in one call (one undo "
    "step; it says which one failed)."
)
CHEAPEST_HELP = (
    "Pick the cheapest tool that does the job: a mesh becomes a solid with convert_mesh in one "
    "call (never copy it facet by facet into sketches); repeated features are drawn in one "
    "sketch and made in one call, or made once and patterned; holes with hole, threads with "
    "thread, screws with insert_hardware; change what exists with edit_step or "
    "set_model_parameter instead of building it again; name the key sizes with set_parameter. "
    "On big parts each check takes seconds: read the numbers an answer gives first."
)
WORKSPACES_HELP = (
    "Workspaces, as in Fusion: DESIGN (the SOLID, SURFACE, MESH, SHEET METAL, PLASTIC and "
    "UTILITIES tabs), SIMULATION (stress, vibration, buckling and heat: create_study, "
    "add_constraint, add_load, solve_study), MANUFACTURE (milling: cam_setup, "
    "cam_operation, cam_post), ANIMATION (anim_storyboard, anim_explode, anim_publish_video), "
    "ELECTRONICS (electronics_design), "
    + ("GENERATIVE DESIGN (generative_study) and " if generative_tools.READY else "and ") +
    "DRAWING (create_drawing, add_drawing_view, export_drawing). Every "
    "tool works from any workspace: never switch first. show_workspace shows one to the "
    "person; inspect_design says which is shown. To find a tool: "
    'list_tools with goal in plain words ("round the edges", "make it hollow", "turn a mesh '
    'into a solid") or with workspace; get_help topic tools lists them all.'
)
WORKFLOW = (
    "0. A job of more than one step: plan_approach first, then ask its questions in one "
    "message. 1. inspect_design (or get_design, list_designs / new_design / open_design) to "
    "see what is there. 2. Build: create_sketch on a plane, then extrude / revolve / sweep / "
    "loft; primitive, coil, pipe, gear make solids directly; hole, thread, fillet, chamfer, "
    "shell, draft change the solid. 3. After every change check the numbers it answers "
    "(volumes, bounding boxes); diff_design since last_change says exactly what it did; "
    "query_geometry lists the faces / edges a selector picks (with a stable ref for each) "
    "before you fillet or chamfer them; check_design says whether the design is sound; render "
    "returns a picture (highlight shows what a selector picks). Trust the numbers first, the "
    "picture second. Every body and sketch you make must get a descriptive name (rename, right "
    'after the step that made it: "Base plate", "Bracket arm", "Hole sketch"): this is '
    "mandatory, and the next change is refused until they are named. "
    "4. Name things with set_parameter and expressions so the design stays easy to change; "
    "edit_step and set_model_parameter change what exists; get_timeline shows the history "
    "and roll_timeline / suppress_step / move_step / delete_step change it. 5. undo takes "
    "back the last change. 6. save / save_as / export / export_drawing write files."
)
ASSEMBLY_HELP = (
    "Assemblies. All numbers are design coordinates (mm, degrees), also inside a component that "
    "stands elsewhere. 1. Every part that moves is a component of its own: new_component, then "
    "its sketch and steps (it is the active one), or operation new_component; "
    "components_from_bodies for bodies that are there. 2. ground the part that stays still. 3. "
    "as_built_joint where the parts stand in place already, joint to bring two together (faces "
    "against each other; flip turns the first over); limits as {angle: {min, max, rest}, slide: "
    "{...}}, a number or a parameter's name. edit_joint changes limits, offset, angle or flip "
    "later. A joint that cannot hold says which joints it fights with. 4. motion_link ties two "
    "joints (gears: the teeth the other way round, reversed; a rack: pi x module x teeth a turn; a "
    "screw: its pitch). 5. drive_joint moves it and answers what else moved; with interference, "
    "or motion_study with interference, what touches on the way. get_design lists each joint "
    "with its limits and where it stands. Gears: centres half the sum of the teeth x module apart; "
    "rotation turns one so that a tooth faces a gap (180 / teeth when both have a tooth on the "
    "line between them), offset puts it along its axis. A drawing: drawing_sheet with bodies (one "
    "part to a sheet) and dimensions, and one of the whole with a parts list."
)
CHECKING_HELP = (
    "Check your work with numbers before trusting a picture. inspect_design: every body "
    "(valid?, volume, area, bounding box, centre of mass, faces / edges / corners), every "
    "step (state, error message, values), parameters, components, joints, the selection; it "
    "answers a snapshot id. diff_design since that id, since last_change or since a step id: "
    "what changed (bodies, steps, parameters). query_geometry: the faces / edges / corners a "
    "selector picks with their facts (type, area / length, normal, axis, radius, centre) and "
    "a ref, a selector that picks exactly that element: give it to fillet / chamfer / shell "
    '/ draft, or pick ({"face": ref}) to measure / create_sketch. check_design: invalid '
    "or open solids, bodies in several pieces, failed steps, overlapping bodies. measure: the "
    "distance / angle between two picks, or the size of one. render: a PNG picture (iso, "
    "front, top... or a direction), highlight marks faces / edges in orange; it works "
    "without the window too (renderer software)."
)
DOCS_HELP = (
    "Fission 180's documentation for AI models is searchable: docs_search finds the sections "
    "that match a few words (with a snippet and a path#anchor), docs_read reads a document or "
    "one section, examples_search finds tested recipes and golden models by words, tool, op "
    "or tag. Start with handbook.md (how Fission 180 works, Fusion's ideas mapped to it, "
    "coordinates, undo, checking, recovering from failures), selectors.md (the selector "
    "cookbook) and recipes/index.md (step-by-step parts); reference/<tool>.md has every "
    "argument of a tool with a real example; user/ has Fission 180's documentation for people. "
    "Over MCP the same documents are resources fission180://docs/<path>, and "
    "fission180://handbook is all of them in one file."
)
HELP = {
    "overview": OVERVIEW,
    "approach": APPROACH_HELP + " " + CHEAPEST_HELP,
    "workspaces": WORKSPACES_HELP,
    "selectors": SELECTOR_HELP,
    "picks": PICK_HELP,
    "body_picks": BODY_PICK_HELP,
    "sketches": SKETCH_HELP,
    "geometry": GEOMETRY_HELP + " " + MORE_GEOMETRY_HELP,
    "curves": CURVES_HELP,
    "steps": STEP_HELP,
    "assemblies": ASSEMBLY_HELP,
    "expressions": EXPRESSION_HELP
    + " User parameters are made with set_parameter; formulas use their names with + - * / "
    "( ) and mm / deg units.",
    "workflow": WORKFLOW,
    "checking": CHECKING_HELP,
    "docs": DOCS_HELP,
    "code": code_tools.HELP,
}


def help_text(topic="overview"):
    """The text of one help topic (get_help). "tools": every tool by workspace and category."""
    if topic == "tools":
        lines = []
        for ws in approach_core.WORKSPACE_KEYS + ("any",):
            blocks = []
            for key, title in CATEGORIES:
                if approach_core.workspace_of(key) != ws:
                    continue
                items = [t for t in TOOLS if t["category"] == key]
                if not items:
                    continue
                blocks.append("%s:" % title)
                for t in items:
                    blocks.append(
                        "  %s - %s (%s)%s"
                        % (
                            t["name"],
                            t["title"],
                            t["ribbon"],
                            "" if t["changes_design"] or t["writes_files"] else " [read-only]",
                        )
                    )
            if blocks:
                lines.append(
                    "== %s =="
                    % ("Any workspace" if ws == "any" else approach_core.WORKSPACE_TITLES[ws])
                )
                lines += blocks
        lines.append(
            "(Every tool works from any workspace; list_tools with goal finds tools by what "
            "they do.)"
        )
        return "\n".join(lines)
    if topic not in HELP and tool(topic) is not None:
        return tool_help(topic)
    return HELP.get(topic, HELP["overview"])


def tool_help(name):
    """One tool: what it does, its arguments and its examples (get_help with a tool's name)."""
    import json

    entry = tool(name)
    args = entry["input_schema"].get("properties") or {}
    needed = entry["input_schema"].get("required") or []
    lines = ["%s (%s): %s" % (name, entry["ribbon"], entry["description"]), "", "Arguments:"]
    lengths = any(kit.LENGTH_TEXT in str(s.get("description")) for s in args.values())
    if lengths and kit.UNITS not in entry["description"]:
        lines[0] += " " + kit.UNITS
    told = {}
    for key, spec in args.items():
        kind = spec.get("type", "")
        kind = " or ".join(kind) if isinstance(kind, list) else kind
        kind = "length" if kind == "number or string" else kind
        if "enum" in spec:
            kind = " | ".join(str(v) for v in spec["enum"])
        words = kit.without_unit_text(spec.get("description"))
        if len(words) > 60:  # (extrude's to, to2 and start_from took 430 characters each)
            words = "as %s" % told[words] if words in told else told.setdefault(words, key) and words
        lines.append(
            "  %s%s: %s%s%s"
            % (
                key,
                " (required)" if key in needed else "",
                kind,
                ", default %s" % json.dumps(spec["default"]) if "default" in spec else "",
                ". " + words if words else "",
            )
        )
    if entry["examples"]:
        lines += ["", "Examples:"]
        lines += ["  %s  (%s)" % (json.dumps(e["arguments"]), e["note"]) for e in entry["examples"]]
    page = "\n".join(lines).replace(kit.LENGTH_TEXT, "")
    for block in (kit.GEOMETRY_HELP, kit.MORE_GEOMETRY_HELP):  # (its pieces are no sentences)
        first, found, rest = page.partition(block)
        page = first + found + rest.replace(block, "The shapes are described above.")
    for long, short in _PAGE_SHORT:
        page = page.replace(long, short)
    return _said_once(page)


# what a tool's page says shorter than its documentation: the topics have the full rules
_PAGE_SHORT = (
    (kit.UNITS, kit.UNITS_SHORT),
    (kit.FULL_SELECTOR_SUMMARY, kit.SELECTOR_SHORT),
    (
        kit.CURVES_HELP,
        'Curves: "<sketch id>" (all of it), {"sketch": id, "at": [x, y]} (that curve and the ones '
        'joined smoothly to it) or {"edge": edge selector} (more: get_help curves)',
    ),
    (
        ": an unnamed body or sketch must be renamed before the next change",
        " (needed before the next change)",
    ),
)
_SENTENCE = re.compile(r"(?<=[.])[ ]+(?=[A-Z\[])")


def _said_once(page):
    """The page without the sentences it has said before: the units on every argument, the
    shapes of a sketch in its description and again at geometry (blind round 2)."""
    seen, lines = set(), []
    for line in page.split("\n"):
        kept, dropped = [], 0
        for sentence in _SENTENCE.split(line):
            known = sentence.strip()
            if len(known) >= 12 and known in seen:
                dropped += len(known)
                if not kept or kept[-1] != "(as above)":
                    kept.append("(as above)")
                continue
            seen.add(known)
            kept.append(sentence)
        # (an example stays whole; so does a short text, "[x, y, z] in design coordinates (mm)")
        lines.append(" ".join(kept) if dropped >= 60 and not line.startswith("  {") else line)
    return "\n".join(lines)


# What every AI app reads first (MCP "instructions"). Claude Code cuts a server's instructions
# after 4,096 characters (code.claude.com/docs/en/mcp, "Tool search for MCP server authors"):
# the essentials come first and fit in ESSENTIAL_LIMIT (a unit test holds it); the full rules
# for picking faces and for sketch planes follow for the apps that read them all, and are in
# get_help's topics for those that do not. What the tools share is said here, once, and not in
# every tool (catalog/wire.py).
ESSENTIAL_LIMIT = 4000
SHARED_HELP = (
    "What every tool shares. Lengths are mm, angles degrees; a length may also be a text with "
    'its unit ("1 1/2 in") or a parameter\'s name or formula ("width / 2"). Steps, '
    "sketches, bodies and components go by the ids the answers give (Sketch1, Extrude2) or "
    "the name you gave them; a body also by any step in it. A face or edge selector picks by geometry, never by names "
    'like "Edge7": {"type", "normal", "parallel", "along", "radius", "on_faces", '
    '"at": {"axis": "z", "value": "max"}, "near": [x, y, z], "count"}, always with count; query_geometry gives '
    "one (ref) for each face or edge. Origin planes: XY (Top, plus is +Z), XZ (Front, sketch "
    "x / y are X / Z, plus is +Y), YZ (Right, Y / Z, plus is +X). Left out: the body is the active one, bodies are all shown "
    "ones, a study, setup, storyboard or drawing is the newest; operation auto is what the "
    "dialog would pick. Files take a full path: the folder the person named, else beside "
    "the design or their Documents; an existing one is refused unless overwrite is true."
)
ESSENTIALS = (
    "Fission 180 is a parametric CAD program that works like Autodesk Fusion. These tools "
    "change the design open in it with the code of its own dialogs: each change is one undo "
    "step and an editable timeline step. "
    + APPROACH_HELP
    + " "
    + CHEAPEST_HELP
    + " Finding tools: Fission 180 has over 200 (sketch, solid, surface, mesh, sheet metal, "
    "plastic, assembly and joints, parameters, drawings, simulation (stress, heat), milling, "
    "animation, import and export): list_tools with goal in plain words, or search them by "
    "Fusion's command name. The list's texts are short: get_help with a tool's name as topic "
    "has its every rule, argument and examples. Every tool works from any workspace; "
    "show_workspace only shows one to the person. "
    + SHARED_HELP
    + " Checking: a change's answer has the new volumes and sizes, so read it instead of the "
    "design again; diff_design since last_change says what a change did; check_design at the "
    "end; render for a picture. Every body and sketch you make must get a descriptive name "
    "(the name argument, or rename right after); the next change is refused until they are "
    "named. An error says what to correct. More rules: get_help "
    "topics selectors, picks, sketches, geometry, curves, expressions; documentation and "
    "tested recipes: docs_search, docs_read, examples_search."
)
INSTRUCTIONS = (
    ESSENTIALS
    + "\n\nThe full rules (cut off? get_help selectors, get_help sketches). Selectors: "
    + SELECTOR_HELP.replace("\n", " ")
    + " Sketches: "
    + SKETCH_HELP
)
