# SPDX-License-Identifier: LGPL-2.1-or-later
"""How an AI should go about a job in Fission 180 (wave 8, builder ai-behaviour): the rules
behind the plan_approach tool, list_tools' search by goal, the guard against copying a mesh
facet by facet, and the questions form an AI app can show (MCP elicitation). Pure Python: no
FreeCAD, no Qt (the MCP server an AI app starts imports it), and fast: a plan is a handful of
regular expressions over the request and a look at the design's facts.

Luca (2026-11-13), after Claude first refused to turn an 8,486-triangle mesh into a solid and
then tried to copy every polygon as features, while MESH > Convert Mesh did it in seconds: "it
needs to be able to ask the right questions before starting, and it needs to be able to make
decisions on what tools to use in a responsible and efficient way."

plan(request, facts, target, tools) answers:
  * what the request is about (one or more goals: mesh to solid, make it editable, will it
    break, mill it, laser cut it, print it, draw it, animate it, a new part, one change...);
  * the route: the tools in order, the cheapest that does the job, each with why, the
    arguments known already and the seconds it should take on this design;
  * the questions to ask the person first: only the ones the request and the design leave open
    and that change the result, at most five, each with the default to use when the person
    has no preference;
  * the cost: the slow steps and the whole, and a sentence to say first when it takes minutes;
  * what to avoid (one feature per mesh facet, a feature per repeat, sizes typed as numbers).

facts (what the action read from the open design; every key optional):
  {"design": bool, "name": str, "units": "mm" | "in", "workspace": "design" | "simulation" |
   "manufacture" | "animation" | "render" | "generative" | "drawing" | "flat_pattern", "gui": bool,
   "meshes": [{"id", "label", "triangles", "closed": bool | None}],
   "solids": [{"id", "label", "faces", "steps": features in its timeline, "base": "features" |
               "import" | "mesh" | "empty", "sheet_metal": bool, "thin": bool,
               "material": str | None}],
   "components": int, "joints": int, "studies": [{"id", "label", "solved"}],
   "setups": [{"id", "label", "operations"}], "storyboards": int,
   "drawings": [{"id", "label", "views"}], "flat_patterns": int, "rebuild": {...} | None,
   "plastic_rules": bool, "parameters": int}
target: the fact row of what the request is about ({"id", "kind": "mesh" | "solid" |
  "component" | "drawing" | "study" | "setup", ...}), or None.
tools: {name: {"title", "category", "ribbon", "input_schema"}} of the tools that exist (the
  catalogue): steps naming a tool that is not there are left out with a note, argument hints
  keep only the keys the tool's schema has.
"""

import re

from .. import simulation_nonlinear_core as nl
from . import everyday, study_kinds

# -- workspaces -------------------------------------------------------------------------------
# (key, as the window names it, what is in it). Every tool works from any workspace: an AI never
# has to switch first; show_workspace only changes what the person sees.
WORKSPACES = (
    ("design", "DESIGN", "the SOLID, SURFACE, MESH, SHEET METAL, PLASTIC and UTILITIES tabs"),
    ("simulation", "SIMULATION", "stress, vibration, buckling and heat studies: SETUP and RESULTS"),
    ("manufacture", "MANUFACTURE", "milling: setups, 2D / 3D / drilling operations, posts"),
    ("animation", "ANIMATION", "storyboards, explode, transforms, callouts, video"),
    ("render", "RENDER", "photo-like pictures: light, background, camera"),
    ("generative", "GENERATIVE DESIGN", "parts grown between what must be there: bodies to keep and avoid, outcomes"),
    ("electronics", "ELECTRONICS", "circuits and boards: schematic, 2D PCB, 3D PCB, parts library, files for the maker"),
    ("drawing", "DRAWING", "drawings of the design: views, dimensions, tables, PDF / DXF"),
    ("view", "VIEW", "nothing but the visible bodies, full screen on black (see-through XR glasses)"),
)
WORKSPACE_KEYS = tuple(w[0] for w in WORKSPACES)
WORKSPACE_TITLES = {w[0]: w[1] for w in WORKSPACES}
WORKSPACE_TITLES["flat_pattern"] = "FLAT PATTERN"
WORKSPACE_TITLES["any"] = "any workspace"

# The catalogue's categories and the workspace (and tab) whose ribbon has their commands.
# "any": the tool is not a ribbon command of one workspace (help, files, the view).
CATEGORY_WORKSPACE = {
    "help": "any",
    "document": "any",
    "inspect": "design",
    "sketch": "design",
    "create": "design",
    "modify": "design",
    "surface": "design",
    "form": "design",
    "mesh": "design",
    "sheet_metal": "design",
    "plastic": "design",
    "construct": "design",
    "assemble": "design",
    "timeline": "design",
    "parameters": "design",
    "rebuild": "design",
    "import_export": "any",
    "make": "design",
    "drawing": "drawing",
    "view": "any",
    "simulate": "simulation",
    "manufacture": "manufacture",
    "animation": "animation",
    "render": "render",
    "electronics": "electronics",
}
# The design workspace's ribbon tabs (show_workspace's tab), as ribbon_config.TABS names them.
DESIGN_TABS = ("solid", "surface", "mesh", "sheet_metal", "plastic", "utilities")


def workspace_of(category):
    """The workspace whose ribbon has a category's commands ("any" for help, files, the view)."""
    return CATEGORY_WORKSPACE.get(category, "design")


def purpose(description, limit=170):
    """A tool's purpose in one line: the first sentence of its description (list_tools)."""
    text = " ".join(str(description or "").split())
    depth = 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch in ".:;" and depth == 0 and (i + 1 == len(text) or text[i + 1] == " "):
            if i >= 12:
                text = text[: i + (1 if ch == "." else 0)]
                break
    if len(text) > limit:
        cut = text[: limit - 3].rsplit(" ", 1)[0]
        text = cut.rstrip(",;:") + "..."
    return text


# -- words ------------------------------------------------------------------------------------
_SPELLINGS = (
    (r"\b3[\s-]d\b", "3d"),
    (r"\bb[\s-]rep\b", "brep"),
    (r"\bg[\s-]code\b", "gcode"),
    (r"\bsheet[\s-]metal\b", "sheet metal"),
    (r"\bsnap[\s-]fits?\b", "snap fit"),
    (r"\bwater[\s-]jet\b", "waterjet"),
    (r"\bre[\s-](model|build|create|make|design)", r"re\1"),
    (r"\baluminum\b", "aluminium"),
    (r"\bmold", "mould"),
    (r"\bcolor", "colour"),
    (r"\bcenter", "centre"),
    (r"(?<=\d) ?(?:mm|cm|in)? by (?=\d)", " x "),  # (140 by 90 by 40)
)


def normalise(text):
    """The request in lower case with spellings unified ("3-D" -> "3d", "aluminum" ->
    "aluminium", "molded" -> "moulded") and punctuation as spaces, numbers kept."""
    out = " " + str(text or "").lower().replace("×", " x ") + " "
    for pattern, repl in _SPELLINGS:
        out = re.sub(pattern, repl, out)
    out = re.sub(r"[^a-z0-9\"' .]+", " ", out)
    out = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", out)  # (a decimal point stays, a full stop goes)
    return " %s " % " ".join(out.split())


def has(text, *phrases):
    """Whether the normalised text contains one of the phrases (regular expressions, matched at
    word starts; a phrase ending in a letter must end a word unless it ends with '*')."""
    for phrase in phrases:
        if phrase.endswith("*"):
            pattern = r"(?<![a-z0-9])" + phrase[:-1]
        else:
            pattern = r"(?<![a-z0-9])" + phrase + r"(?![a-z0-9])"
        if re.search(pattern, text):
            return True
    return False


_NUMBER = r"\d+(?:\.\d+)?"
_LENGTH_UNITS = r"(?:mm|cm|m|in|inch|inches|millimet\w*|centimet\w*|\"|')"


def sizes_given(text):
    """Whether the request gives sizes (a number with a unit, or "40 x 30 x 10")."""
    if re.search(_NUMBER + r"\s?" + _LENGTH_UNITS + r"(?![a-z])", text):
        return True
    return bool(re.search(_NUMBER + r"\s?x\s?" + _NUMBER, text))


_DIM = (r"(?:long|wide|high|tall|deep|across|round|diameter|outside|inside|outer|inner|teeth|length|"
        r"width|height|legs?|sides?|between|spacing)")  # fmt: skip
_NOT_MAIN = re.compile(  # a wall, a hole, a sheet's thickness, a thing it has to fit
    r"\d+(?:\.\d+)?\s?(?:mm|cm|in)? (?:thick|walls?|holes?|screws?|bolts?|fillets?|rounded|radius|chamfers?|"
    r"(?:\w+ )?(?:steel|stainless|aluminium|brass|copper|sheet))\b|"
    r"\b(?:shaft|cable|pipe|tube|rod|table|desk|board|walls?|holes?) (?:\w+ )?(?:is|are|of) \d+(?:\.\d+)?|"
    r"\bfor (?:a|an|the|my) \d+(?:\.\d+)?\s?(?:mm|cm|in)?")


def main_sizes_given(text):
    """Whether the request says how big the thing is: "60 x 40", "20 mm outside, 12 high" (a
    wall, a hole or the cable it has to hold is not its size)."""
    if re.search(_NUMBER + r"\s?(?:mm|cm|in)?\s?x\s?" + _NUMBER, text):
        return True
    rest = _NOT_MAIN.sub(" ", text)
    sized = re.findall(_NUMBER + r"\s?" + _LENGTH_UNITS + r"(?![a-z])|" + _NUMBER + " " + _DIM, rest)
    named = has(rest, _DIM)
    bare = len(re.findall(r"(?<![a-z0-9.])" + _NUMBER, rest)) if named and sized else 0
    return max(len(sized), bare) >= (1 if has(rest, "across", "diameter") else 2)


def force_given(text):
    return bool(
        re.search(
            _NUMBER + r"\s?(?:n|kn|newtons?|kg|kilos?|kilograms?|lbs?|pounds?|psi|mpa)\b", text
        )
    )


MATERIAL_WORDS = (
    "steel", "stainless", "aluminium", "alu", "brass", "copper", "bronze", "titanium", "iron",
    "pla", "petg", "abs", "asa", "nylon", "pa12", "tpu", "resin", "polycarbonate", "pc",
    "acrylic", "pmma", "delrin", "pom", "hdpe", "wood", "plywood", "mdf", "6061", "7075",
    "304", "316", "plastic",
)  # fmt: skip


def material_given(text):
    return has(text, *MATERIAL_WORDS)


# -- the goals (list_tools' search, and plan_approach's single steps) ---------------------------
# (what a person says, the tools that do it, first the cheapest / most common). Matched by
# words; the tools that are not in the catalogue are skipped.
GOALS = (
    ("round the edges, rounded corners, fillet, radius on edges",
     ("fillet", "fillet_sets", "rule_fillet", "full_round_fillet")),
    ("bevel or chamfer the edges, break sharp edges", ("chamfer",)),
    ("make it hollow, shell, wall thickness, open box", ("shell",)),
    ("drill holes, counterbore, countersink, tapped hole, bolt holes", ("hole", "thread")),
    ("thread, screw thread, tapped", ("thread", "hole", "insert_hardware")),
    ("bolts, screws, nuts, washers, fasteners, hardware", ("insert_hardware", "boss_fastener")),
    ("repeat a feature in a row or grid, array, pattern",
     ("rectangular_pattern", "circular_pattern", "pattern_on_path", "pattern")),
    ("repeat around a circle, bolt circle, polar array", ("circular_pattern",)),
    ("mirror, symmetric copy", ("mirror",)),
    ("taper the sides, draft angle for moulding", ("draft",)),
    ("make a hole bigger, holes larger, enlarge, widen, holes too small or tight",
     ("press_pull", "edit_step", "set_sketch_dimension", "set_model_parameter")),
    ("turn together, parts that move as one, fixed to each other, held together",
     ("rigid_group", "motion_link", "joint")),
    ("make it bigger or smaller, resize, scale", ("set_model_parameter", "edit_step", "scale")),
    ("change a size, change a dimension, make it longer, change a parameter",
     ("set_model_parameter", "edit_step", "set_parameter", "set_sketch_dimension")),
    ("join, cut or intersect bodies, boolean, subtract", ("combine",)),
    ("split a body or face, cut in two", ("split_body", "split_face")),
    ("move, rotate, copy a body or component, align", ("move_copy", "align")),
    ("push or pull a face, offset a face, make thicker", ("press_pull", "replace_face")),
    ("engrave, emboss, text, letters, logo, name", ("sketch_text", "emboss")),
    ("change the limits of a joint, joint limits, edit a joint, how far a hinge opens",
     ("edit_step", "drive_joint", "joint")),
    ("posts, standoffs, pillars inside one part, for screws", ("extrude", "hole", "boss")),
    ("a box, cylinder, sphere, torus, simple shape", ("primitive",)),
    ("a gear, spur gear, gear pair", ("gear",)),
    ("a spring, helix, coil", ("coil",)),
    ("a pipe, tube along a path, wire", ("pipe", "sweep")),
    ("a program, script, code, formula, honeycomb, grille, family of sizes, spiral", ("code_part",)),
    ("a round part, turned part, knob, shaft, revolve around an axis", ("revolve",)),
    ("a shape along a path, sweep", ("sweep",)),
    ("blend between shapes, loft, transition", ("loft",)),
    ("a free, organic, sculpted, ergonomic shape, T-spline, form, push and pull like clay, computer mouse",
     ("create_form", "edit_form", "get_form")),
    ("ribs, webs, stiffeners", ("rib", "web")),
    ("sketch, draw a profile, outline", ("create_sketch", "add_to_sketch", "create_curve_sketch")),
    ("extrude a sketch, give it thickness, pocket, cut through", ("extrude", "press_pull")),
    ("surface, patch, thicken a surface, stitch", ("surface", "surface_modify")),
    ("turn a mesh, STL, OBJ or scan into a solid, convert mesh",
     ("convert_mesh", "inspect_mesh", "mesh_prepare", "start_rebuild")),
    ("repair a mesh, close holes in a mesh, fix an STL", ("mesh_prepare", "inspect_mesh")),
    ("reduce or remesh a mesh, fewer triangles", ("mesh_modify",)),
    ("make an imported part editable, rebuild with a timeline, reverse engineer, parametric",
     ("start_rebuild", "describe_reference", "compare_to_reference", "finish_rebuild")),
    ("sheet metal, laser cutting, bent plate, flange, bend, flat pattern, DXF for the cutter",
     ("sheet_metal_rule", "flange", "bend", "convert_to_sheet_metal", "flat_pattern",
      "export_flat_pattern")),
    ("plastic part, injection moulding, bosses, snap fits, lip, design advice",
     ("plastic_rule", "boss", "snap_fit", "lip", "design_advice")),
    ("will it break, strength, stress, load, force, safety factor, simulation, FEA, natural "
     "frequency, vibration, resonance, buckling, temperature, heat, cooling, large bending, yielding, "
     "rubber, nonlinear",
     ("create_study", "add_constraint", "add_load", "solve_study", "study_results")),
    ("drop test, dropped, fall, impact, hit, crash, collision", ("drop_test", "create_study")),
    ("which size is strong enough, compare variants by strength and weight, lightest configuration",
     ("edit_configurations", "create_study", "solve_configurations")),
    ("CNC, milling, machining, toolpaths, G-code, post process",
     ("cam_setup", "cam_operation", "cam_generate", "cam_simulate", "cam_post")),
    ("parts list, bill of materials, BOM, quantities, CSV",
     ("add_drawing_annotation", "export_drawing", "physical_properties")),
    ("a flat plate's file for the laser cutter, waterjet, DXF of a face", ("export",)),
    ("a file for a supplier or machine shop, STEP", ("export", "export_drawing")),
    ("revision of a drawing, what changed, revision table",
     ("add_drawing_annotation", "edit_title_block", "add_drawing_symbol")),
    ("tolerance, fit, GD&T, datum, surface finish on a drawing",
     ("edit_drawing_dimension", "add_drawing_symbol")),
    ("3D print, slicer, STL or 3MF for the printer", ("print_part", "export", "check_design")),
    ("export everything, every format at once", ("export_everything",)),
    ("stress at a point, probe the results, results report, show the results",
     ("study_probe", "study_report", "show_study_results")),
    ("setup sheet for the machinist, tool library", ("cam_setup_sheet", "cam_tool_library")),
    ("title block, balloons, renumber, drawing sheet", ("edit_title_block", "edit_balloons",
                                                        "drawing_sheet")),
    ("technical drawing, 2D drawing, dimensions on paper, PDF, title block, parts list",
     ("create_drawing", "add_drawing_view", "add_drawing_dimension", "export_drawing")),
    ("a photo-like picture, photorealistic render, product picture, for the web or a brochure",
     ("render_picture", "scene_settings", "appearance")),
    ("photo-like picture in the 3D view, live rendering, in-canvas render", ("canvas_render",)),
    ("lamps, soft box, spotlight, studio lighting for a picture, HDRI, environment picture",
     ("render_lamp", "scene_settings")),
    ("turntable, 360 degree view, spinning product video", ("render_turntable",)),
    ("animation, exploded view, assembly instructions video, storyboard",
     ("anim_storyboard", "anim_explode", "anim_publish_video")),
    ("assembly, joints, hinge, slider, make parts move together, components",
     ("components_from_bodies", "joint", "ground", "drive_joint")),
    ("set joint limits, how far a joint turns or slides, joint range, stop at an angle",
     ("edit_joint",)),
    ("open the lid, close the lid, turn the crank by degrees, try the travel",
     ("drive_joint", "joint")),
    ("collisions, parts that overlap, interference, clearance", ("interference", "check_design")),
    ("weight, mass, material, density", ("physical_material", "physical_properties")),
    ("colour, appearance, paint", ("appearance",)),
    ("measure a distance or angle, how big, size", ("measure", "inspect_design")),
    ("overhangs, supports, printable, print without support, thin walls", ("check_print",)),
    ("check the design for errors, broken steps, invalid solids", ("check_design",)),
    ("fix a failed step, red step in the timeline", ("check_design", "get_step", "edit_step")),
    ("undo a change, take back", ("undo", "redo")),
    ("timeline, history, reorder steps, roll back, suppress",
     ("get_timeline", "roll_timeline", "move_step", "suppress_step")),
    ("named parameters, user parameters, formulas", ("set_parameter", "list_parameters")),
    ("variants of one design, configurations, sizes S M L, a family of parts",
     ("list_configurations", "edit_configurations", "edit_theme_tables", "export_configurations")),
    ("many configurations at once, a range of sizes, every combination, size series",
     ("add_configuration_series",)),
    ("check every configuration, which variants can be built, mass of each size",
     ("check_configurations",)),
    ("the configuration table is damaged, cannot be read, repair it",
     ("repair_configuration_table",)),
    ("configurations in a spreadsheet, Excel, CSV, XLSX, design table",
     ("export_configuration_table", "import_configuration_table")),
    ("open, save, new design, file", ("open_design", "save", "save_as", "new_design")),
    ("design units, inches, millimetres, imperial, metric", ("design_units", "new_design")),
    ("export STEP, STL, 3MF, IGES, DXF file", ("export",)),
    ("import a file, insert STEP, STL, DXF, SVG", ("import_file",)),
    ("import Partdown, open a .part.txt / .asm.txt project, a CAD artifact written as text", ("import_partdown",)),
    ("picture, screenshot, render, look at the part", ("render", "screenshot", "set_view")),
    ("visual style, wireframe, hidden edges, environment, light, shadow, reflection, display",
     ("display_settings", "render")),
    ("generative design, grow a light part between bodies, topology, outcomes",
     ("generative_study", "generate_outcomes", "list_outcomes", "make_outcome")),
    ("show a workspace, switch workspace, simulation, manufacture, animation, drawing tab",
     ("show_workspace",)),
    ("construction plane, offset plane, axis, point", ("construct_plane", "construct_axis",
                                                       "construct_point")),
    ("electronics, circuit, circuit board, pcb, schematic, kicad, start an electronics design",
     ("electronics_design", "electronics_schematic", "electronics_board", "electronics_info")),
    ("draw a schematic, wire parts, connect pins, net label, resistor value",
     ("electronics_schematic", "electronics_library")),
    ("lay out a board, board outline, place parts, route tracks, traces, via, copper pour, ground plane, net class, layers",
     ("electronics_board", "electronics_picture")),
    ("find a resistor, capacitor, LED, connector, chip, footprint, make an electronic part",
     ("electronics_library",)),
    ("check a circuit, ERC, DRC, clearance errors, unrouted connections", ("electronics_check", "electronics_info")),
    ("simulate a circuit, SPICE, voltage and current, how fast does it blink, oscillator, filter, frequency response",
     ("electronics_simulate",)),
    ("order a board, gerber, drill files, parts list BOM, pick and place", ("electronics_export",)),
    ("plan the job, what tools to use, how to start", ("plan_approach",)),
    ("ask the person questions", ("ask_person",)),
    ("documentation, how does a tool work, examples, recipes",
     ("docs_search", "docs_read", "examples_search")),
)  # fmt: skip

# things to model from a sketch, whatever the material and the printer ("pen holder 3D printed"
# gave print_part, export, check_design and no tool that makes one)
_THINGS = (r"(?:holder|stand|cup|box|tray|bracket|plate|cover|hook|clip|clamp|case|lid|container|"
           r"mount|organi[sz]er|pot|planter|spacer|adapter|handle|frame|enclosure|housing)s?")  # fmt: skip
_A_NEW_THING = re.compile(r"(?<![a-z])" + _THINGS + r"(?![a-z])")
_ONE_THERE = re.compile(r"(?<![a-z])(?:the|this|that|my|its|these|in an?|on an?|to an?) (?:\w+ ){0,2}?"
                        + _THINGS + r"(?![a-z])")  # fmt: skip
_MAKES_ONE = ("create_sketch", "extrude", "shell")

_STOP = frozenset(
    "a an the to of and or in on it its this that my me i for with by is be make do can how "
    "what want need please some all".split()
)


def _stem(word):
    for suffix in ("ings", "ing", "ers", "ies", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            word = word[: -len(suffix)] + ("y" if suffix == "ies" else "")
            if (
                suffix in ("ings", "ing", "ers", "ed")
                and len(word) > 2
                and word[-1] == word[-2]
                and word[-1] not in "lsfz"
            ):
                word = word[:-1]  # (cutting -> cut, trimmed -> trim; milled stays mill)
            break
    return word


def _words(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if w not in _STOP]


# The words of the texts every search reads again (each GOALS phrase; each tool's name and
# title, ribbon place and description), worked out once per text instead of at every search
# (S01-08: 7-12 ms -> 0.1-0.3 ms a search, the same scores). Kept by the exact texts, so a
# changed text is worked out anew.
_GOAL_WORDS = {}  # phrase -> its words
_TOOL_WORDS = {}  # (name, title, ribbon, description) -> (own words, ribbon's, purpose's)
_MOST_KEPT = 4096  # (only the catalogue's texts in practice; a guard against endless growth)


def _goal_words(phrase):
    if type(phrase) is not str:
        return set(_words(phrase))
    words = _GOAL_WORDS.get(phrase)
    if words is None:
        if len(_GOAL_WORDS) >= _MOST_KEPT:
            _GOAL_WORDS.clear()
        words = _GOAL_WORDS[phrase] = frozenset(_words(phrase))
    return words


def _tool_words(name, entry):
    """(own, ribbon, about): the words find_tools scores a tool by."""
    texts = (name, entry.get("title", ""), entry.get("ribbon", ""), entry.get("description", ""))
    kept = _TOOL_WORDS.get(texts) if all(type(t) is str for t in texts) else None
    if kept is not None:
        return kept
    own = set(_words(name.replace("_", " ")))
    own |= set(_words(texts[1]))
    ribbon = set(_words(texts[2]))
    about = set(_words(purpose(texts[3], limit=400)))
    found = (frozenset(own), frozenset(ribbon), frozenset(about))
    if all(type(t) is str for t in texts):
        if len(_TOOL_WORDS) >= _MOST_KEPT:
            _TOOL_WORDS.clear()
        _TOOL_WORDS[texts] = found
    return found


def find_tools(query, tools, limit=10):
    """The tools for a goal in plain words ("round the edges", "make it hollow", "turn a mesh
    into a solid"), best first: [(name, score)]. tools: {name: {"title", "ribbon",
    "description", "category"}}. A goal of GOALS that the words match puts its tools first; the
    words of each tool's name, title, ribbon place and description rank the rest."""
    asked = set(_words(query))
    if not asked:
        return []
    scores = {}
    for phrase, names in GOALS:
        goal_words = _goal_words(phrase)
        hit = len(asked & goal_words)
        if not hit:
            continue
        weight = 3.0 * hit / max(1.0, len(asked)) ** 0.5
        first = _words(phrase.split(",")[0])[:1]  # (engrave, mirror, drill: the verb says most)
        if first and first[0] in asked:
            weight += 1.0
        for rank, name in enumerate(names):
            if name in tools:
                scores[name] = scores.get(name, 0.0) + weight / (1.0 + 0.25 * rank)
    for name, entry in tools.items():
        own, ribbon, about = _tool_words(name, entry)
        score = 1.5 * len(asked & own) + 0.8 * len(asked & ribbon) + 0.4 * len(asked & about)
        if score:
            scores[name] = scores.get(name, 0.0) + score / max(1.0, len(asked)) ** 0.5
    low = str(query).lower()
    if _A_NEW_THING.search(low) and not _ONE_THERE.search(low) and "sheet metal" not in low:
        top = max(scores.values()) if scores else 0.0
        for rank, name in enumerate(_MAKES_ONE):
            if name in tools:
                scores[name] = max(scores.get(name, 0.0), top) + 2.0 - 0.3 * rank
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    # (a tool with one word of the question somewhere in its text is no answer to it: "make the
    # screw holes bigger" also listed inspect_mesh and scale, blind round 2)
    least = max(0.5, 0.4 * ranked[0][1]) if ranked else 0.0
    return [(name, round(score, 2)) for name, score in ranked[:limit] if score >= least]


# -- cost -------------------------------------------------------------------------------------
# Seconds a tool takes: a + b per thousand faces of the part + c per thousand mesh triangles
# + d per item (operations of a setup, seconds of video). Measured where a source is named,
# else a guess from a similar measured tool (marked guess). The window is frozen while a call
# runs, so these are also how long the person waits.
#   4.0.3 = MEMORY.md 2026-11-13, Relic (a 3,209-face solid from an 8,486-triangle mesh), window up
#   runner = Fission180Tests/headless/runner.py on small parts (every tool under 1.1 s)
#   sim = docs/fission180/parity/simulation.md "Big parts" (366 faces, default mesh: 112 s)
COSTS = {
    "create_form": (4.0, 0, 0, 0),  # 2026-12-22: 1 to 6 s, the solid most of it
    "edit_form": (3.0, 0, 0, 0),
    "describe_reference": (1.0, 4.4, 0, 0),  # 4.0.3: 15 s at 3,209 faces
    "compare_to_reference": (0.5, 3.9, 0, 0),  # 4.0.3: 13 s
    "check_design": (0.2, 3.0, 0, 0),  # 4.0.3: 10 s
    "inspect_design": (0.2, 2.1, 0, 0),  # 4.0.3: 7 s
    "query_geometry": (0.1, 1.0, 0, 0),  # guess, half of inspect_design
    "start_rebuild": (0.5, 1.0, 0.3, 0),  # guess
    "finish_rebuild": (0.5, 1.0, 0, 0),  # guess
    "inspect_mesh": (0.1, 0, 0.05, 0),  # guess: mesh.analyze, linear in triangles
    "mesh_prepare": (0.3, 0, 0.15, 0),  # guess
    "mesh_modify": (0.5, 0, 0.3, 0),  # guess
    "convert_mesh": (0.5, 0, 0.7, 0),  # guess: about 6 s for 8,500 triangles
    "solve_study": (5.0, 293.0, 0, 0),  # sim: 112 s at 366 faces, a few s on a plain part
    "solve_configurations": (20.0, 1200.0, 0, 0),  # guess: solve_study four times
    "precheck_study": (0.3, 3.0, 0, 0),  # guess
    "study_results": (0.3, 2.0, 0, 0),  # guess
    "cam_generate": (0.6, 2.0, 0, 0.4),  # manufacture.md: 3 operations 1.1 s + 0.5 s start
    "cam_simulate": (1.0, 3.0, 0, 0.5),  # guess
    "cam_post": (0.3, 0, 0, 0.1),  # runner
    "anim_publish_video": (2.0, 0, 0, 1.0),  # guess: about a second per second of video
    # render.md: 1280 x 720, Standard, with the floor: 0.3 million light paths per second and core
    # (measured 2026-12-23), about 490 processor seconds, a minute on 8 cores
    "render_picture": (60.0, 2.0, 0.005, 0),
    "render_turntable": (2200.0, 2.0, 0.005, 0),  # 36 of those (it says its own time: only_time)
    "add_drawing_view": (0.5, 3.0, 0, 0),  # guess: TechDraw's projection is linear in edges
    "export_drawing": (0.5, 1.0, 0, 0),  # runner, guess per face
    "check_print": (1.0, 8.0, 0, 0),
    "design_advice": (0.5, 60.0, 0, 0),  # plastic-2.md: 1.5 s at 60 faces, 25 s at 406
    "render": (0.4, 0.6, 0, 0),  # runner, guess per face
    "fillet": (0.3, 2.0, 0, 0),  # runner, guess per face (big parts recompute)
    "chamfer": (0.3, 2.0, 0, 0),
    "shell": (0.3, 3.0, 0, 0),
    "flat_pattern": (1.0, 2.0, 0, 0),  # runner: 0.9 s
    "convert_to_sheet_metal": (1.0, 2.0, 0, 0),  # runner: 1.0 s
}
DEFAULT_COST = (0.3, 0.5, 0, 0)  # most steps: under a second on parts of a few hundred faces
SLOW = 5.0  # seconds: a step this slow is named in the plan's cost


def estimate(tool, faces=0, triangles=0, items=0):
    """About how many seconds `tool` takes on a part of `faces` faces (a mesh of `triangles`
    triangles; `items` operations or seconds of video)."""
    a, b, c, d = COSTS.get(tool, DEFAULT_COST)
    return a + b * (faces or 0) / 1000.0 + c * (triangles or 0) / 1000.0 + d * (items or 0)


def seconds_text(seconds):
    if seconds < 1.0:
        return "under a second"
    if seconds < 90:
        return "about %d s" % max(1, int(round(seconds)))
    return "about %d minutes" % max(2, int(round(seconds / 60.0)))


# -- the questions ----------------------------------------------------------------------------
# id -> (the question, worded for a beginner; the default to use when the person has none).
QUESTIONS = {
    "editable": (
        "Do you need an editable timeline (steps you can change later, many calls and much "
        "slower), or is a solid you can cut, fillet, measure and print enough?",
        "a solid now; a timeline can still be made from it later",
    ),
    "exact_or_main": (
        "Should it copy every detail exactly, or only the main shapes (simpler, the same "
        "function and sizes)?",
        "the main shapes, with the holes and the sizes that fit other parts",
    ),
    "sizes_that_matter": (
        "Which sizes matter (the ones you will change later or that must fit another part), "
        "and how exact must they be?",
        "the overall size and the holes, to 0.1 mm",
    ),
    "keep_original": (
        "Keep the original (hidden in the design) or replace it?",
        "keep it, hidden",
    ),
    "main_sizes": (
        "What are the main sizes (length x width x height, wall thickness, hole sizes)?",
        "a sensible size for what it is, said in the plan before building",
    ),
    "purpose": (
        "How will it be made (3D printed, CNC milled, laser cut, moulded)?",
        "3D printed",
    ),
    "units": ("Millimetres or inches?", "millimetres"),
    "material": ("Which material?", "aluminium 6061"),
    "fixed_where": (
        "Where is it held or bolted down (which faces or holes do not move)?",
        "the mounting holes or the face it is bolted to",
    ),
    "load": (
        "What load must it carry: how much (N, or a mass in kg), where and in which direction?",
        None,
    ),
    "safety": ("What safety factor is enough?", "2"),
    "movement": (
        "Which part moves, in which direction and how far?",
        "the smaller part, until it sits where the design has it",
    ),
    "fall": (
        "How far does it fall, onto what, and on which side, edge or corner (or what hits it, and how fast)?",
        "1 m onto a hard floor: as it stands, then on a corner",
    ),
    "heat": (
        "What heats it (how many watts, or which face is how hot), and what cools it (still air, "
        "a fan, water, and how warm that is)?",
        "still air at 20 °C over every open face",
    ),
    "chip_heat": (
        "How many watts does each chip turn into heat, how hot may it get, and how warm is the room?",
        "what the chip's data sheet says of its power, at most 85 °C, a room of 25 °C",
    ),
    "machine": (
        "Which machine and controller (for the G-code), and which cutters do you have?",
        "a 3-axis mill with a Fanuc-style post, 6 mm and 3 mm flat end mills",
    ),
    "stock": (
        "What stock (block size and material), and how is it held?",
        "a block 2 mm bigger than the part on each side, in a vise",
    ),
    "sheet": (
        "Which sheet: material and thickness, and the bend radius your shop uses?",
        "1.5 mm steel, bend radius equal to the thickness",
    ),
    "cutter_file": ("Which file does the cutter want (DXF in mm or inches)?", "DXF in mm"),
    "printer": (
        "Which printer and material, and STL or 3MF?",
        "PLA on a 220 x 220 x 250 mm bed, 3MF",
    ),
    "views": (
        "Which views and sheet size, and which dimensions (every size, or only the ones needed "
        "to make it)?",
        "front, top, right and an iso view on A3, the main sizes and the holes",
    ),
    "title_block": (
        "What goes in the title block (part name, your name, material)?",
        "the design's name and material",
    ),
    "video": (
        "What should the video show (exploded view, how it goes together, a motion), how "
        "long and how big?",
        "an exploded view, about 10 s, 1280 x 720",
    ),
    "motion": (
        "Which part stays still, and how does each other part move (turns, slides, fixed)?",
        "the biggest part is fixed",
    ),
    "walls": (
        "Wall thickness, and how do the halves close (screws into bosses, snap fits, a lip)?",
        "2 mm walls, a lip and four screw bosses",
    ),
    "edges_and_size": (
        "Which edges or faces, and how big (radius, distance or thickness in mm)?",
        "every outside edge, 2 mm",
    ),
    "format": ("Which file format?", "STEP"),
}
MAX_QUESTIONS = 5


def _answered(qid, text, facts):
    """Whether the request (or the design) already answers a question."""
    units = (facts or {}).get("units")
    if qid == "editable":
        return has(
            text,
            "editable",
            "parametric",
            "timeline",
            "history",
            "just a solid",
            "only a solid",
            "solid is fine",
            "solid is enough",
            "rebuild*",
            "reverse engineer*",
        )
    if qid == "keep_original":
        return has(text, "keep", "replace", "delete", "remove", "throw away")
    if qid == "main_sizes":
        return main_sizes_given(text)
    if qid == "sizes_that_matter":
        return sizes_given(text) or has(text, "every size", "all sizes", "exact copy")
    if qid == "exact_or_main":
        return has(text, "exact*", "every detail", "main shapes", "rough*", "simplif*")
    if qid == "units":
        return bool(units) or bool(re.search(r"\d ?(?:mm|cm|inch|in|\")(?![a-z])", text)) or has(text, "mm", "millimet*", "inch*", "metric", "imperial", "cm")
    if qid == "material":
        return material_given(text) or any(
            s.get("material") for s in (facts or {}).get("solids", []) if s.get("material")
        )
    if qid == "purpose":
        return has(
            text,
            "print*",
            "3d print*",
            "cnc",
            "mill*",
            "machin*",
            "laser",
            "mould*",
            "inject*",
            "cast*",
            "for display",
            "prototype",
        )
    if qid == "load":
        return force_given(text)
    if qid == "safety":
        return has(text, "safety factor", "factor of safety")
    if qid == "heat":
        warm = r"(?<![a-z0-9])\d+(?:\.\d+)? ?(?:w|watts?|°c|degrees|celsius|c)(?![a-z])"
        return bool(re.search(warm, text)) and has(
            text, "air", "fan", "water", "convection", "ambient", "room"
        )
    if qid == "chip_heat":
        return bool(re.search(r"(?<![a-z0-9])\d+(?:\.\d+)? ?(?:w|watts?)(?![a-z])", text))
    if qid == "movement":
        return bool(re.search(r"(?<![a-z0-9])(?:mov|push|press|slid)\w* [^.]{0,40}\d ?(?:mm|cm|in)(?![a-z])", text))
    if qid == "fall":
        return bool(_fall_height(text)) or bool(re.search(_NUMBER + r" ?(?:m/s|mm/s|km/h|mph)", text))
    if qid == "fixed_where":
        return has(text, "fixed", "bolted", "clamped", "held at", "mounted", "attached")
    if qid == "machine":
        return has(
            text,
            "haas",
            "fanuc",
            "grbl",
            "mach3",
            "mach4",
            "linuxcnc",
            "tormach",
            "shapeoko",
            "centroid",
            "heidenhain",
            "mazak",
            "post processor",
        )
    if qid == "stock":
        return has(text, "stock", "block", "billet", "bar")
    if qid == "sheet":
        return bool(
            re.search(_NUMBER + r"\s?mm\s?(thick|sheet|plate|steel|aluminium)", text)
            or re.search(_THIN_METAL, text)
            or sheet_thickness(text)
        ) or has(text, "gauge", "ga")
    if qid == "cutter_file":
        return has(text, "dxf", "dwg", "svg")
    if qid == "printer":
        return has(
            text, "prusa", "bambu", "ender", "creality", "voron", "stl", "3mf", "pla", "petg"
        )
    if qid == "views":
        return has(text, "front view", "top view", "views?", "a3", "a4", "a2", "ansi",
                   "from (?:the )?(?:front|above|top|side)")  # fmt: skip
    if qid == "video":
        return has(text, "seconds", "1080", "720", "mp4", "resolution")
    if qid == "motion":
        return has(text, "fixed", "ground*", "revolute", "slider", "hinge", "rotate*",
                   "slide*", "turn*", "swing*", "opens? and close", "\\d+ degrees")  # fmt: skip
    if qid == "walls":
        return has(text, "wall*", "thick*") and sizes_given(text)
    if qid == "edges_and_size":
        return sizes_given(text) or bool(re.search(_NUMBER, text))
    if qid == "format":
        return has(text, "step", "stp", "stl", "3mf", "iges", "igs", "obj", "dxf", "brep")
    return False


# -- route steps ------------------------------------------------------------------------------
def _step(tool, why, args=None, when=None, kind=None, alt=None):
    """One step of a route; alt: (tool, args) used instead where `tool` is not there."""
    out = {"tool": tool, "why": why}
    if alt:
        out["alt"] = alt
    if args:
        out["args"] = dict(args)
    if when:
        out["when"] = when
    if kind:
        out["kind"] = kind
    return out


def _first(rows, pred=None):
    for row in rows or []:
        if pred is None or pred(row):
            return row
    return None


def _target_or(facts, target, kind):
    """The target when it is of this kind, else the design's first (biggest) one."""
    if target and target.get("kind") == kind:
        return target
    rows = (facts or {}).get("meshes" if kind == "mesh" else "solids") or []
    if not rows:
        return None
    key = "triangles" if kind == "mesh" else "faces"
    return dict(max(rows, key=lambda r: r.get(key) or 0), kind=kind)


def _has_timeline(solid):
    return bool(solid) and (solid.get("steps") or 0) >= 1 and solid.get("base") == "features"


AVOID_FACETS = (
    "Never copy a mesh facet by facet (or triangle by triangle) into sketches and features: "
    "thousands of calls for a worse result. convert_mesh makes the solid in one call."
)
AVOID_REPEATS = (
    "Repeated features (rows of holes, ribs, dots): draw every shape in one sketch and make "
    "them in one call, or make one and pattern it; never one call per copy."
)
AVOID_NUMBERS = (
    "Name the sizes that matter with set_parameter and use them in the steps, so the person "
    "can change them later."
)
AVOID_SWITCH = (
    "Every tool works from any workspace: do not switch workspaces to use a tool "
    "(show_workspace only shows the person where you work)."
)


def _mesh_steps(mesh, then="solid"):
    """inspect, repair if needed, reduce if too big, then: "solid" convert_mesh, "rebuild"
    (start_rebuild comes after), "repair" nothing more."""
    then_solid = then == "solid"
    ident = (mesh or {}).get("id")
    args = {"body": ident} if ident else None
    steps = [
        _step(
            "inspect_mesh",
            "how many triangles, closed or open, flipped or loose triangles: what to repair first",
            args,
        )
    ]
    closed = (mesh or {}).get("closed")
    steps.append(
        _step(
            "mesh_prepare",
            "repair: close holes, turn flipped triangles, drop loose pieces",
            dict(args or {}, kind="repair"),
            when=None if closed is False else "only when inspect_mesh says it is open or broken",
        )
    )
    triangles = (mesh or {}).get("triangles") or 0
    if then != "repair" and triangles > (REBUILD_MAX_TRIANGLES if then == "rebuild" else 50000):
        steps.append(
            _step(
                "mesh_modify",
                "reduce the triangles first (%s now): every later step is slower per thousand "
                "triangles%s"
                % (
                    "{:,}".format(triangles),
                    (
                        "; start_rebuild takes at most %s" % "{:,}".format(REBUILD_MAX_TRIANGLES)
                        if then == "rebuild"
                        else ""
                    ),
                ),
                dict(args or {}, kind="reduce"),
                when=None if then == "rebuild" else "when a lighter solid is good enough",
            )
        )
    if then_solid:
        steps.append(
            _step(
                "convert_mesh",
                "one call: the closed mesh becomes a solid body (prismatic merges the "
                "triangles that lie in one plane into single faces; faceted keeps one face "
                "per triangle)",
                dict(args or {}, method="prismatic"),
            )
        )
    return steps


REBUILD_MAX_TRIANGLES = 10000  # (start_rebuild's limit for a mesh: docs/ai/handbook.md)


def _route_mesh_to_solid(text, facts, target):
    mesh = _target_or(facts, target, "mesh")
    part = {"goal": "turn the mesh into a solid", "workspace": "design", "tab": "mesh"}
    steps = []
    if mesh is None:
        steps.append(_step("import_file", "bring the STL / OBJ / 3MF in as a mesh body first"))
        part["notes"] = ["There is no mesh in this design yet: import it first (import_file)."]
    steps += _mesh_steps(mesh)
    steps.append(_step("check_design", "one valid, closed solid"))
    part["steps"] = steps
    part["questions"] = ["editable", "keep_original"]
    part["avoid"] = [AVOID_FACETS]
    part["size"] = {"triangles": (mesh or {}).get("triangles") or 0}
    return part


def _route_editable(text, facts, target):
    solid = target if target and target.get("kind") == "solid" else None
    mesh = target if target and target.get("kind") == "mesh" else None
    if solid is None and mesh is None:
        mesh = _target_or(facts, None, "mesh")
        solid = None if mesh else _target_or(facts, None, "solid")
    rebuild = (facts or {}).get("rebuild")
    if solid is not None and _has_timeline(solid) and mesh is None:
        return {
            "goal": "make the sizes of a part that already has a timeline easy to change",
            "workspace": "design",
            "steps": [
                _step("get_timeline", "the steps and their values"),
                _step("list_parameters", "every size the steps use, with its label"),
                _step("set_parameter", "a named user parameter for each size that matters"),
                _step("set_model_parameter", "the steps' values follow the parameters"),
                _step("diff_design", "the shape did not change", {"since": "last_change"}),
            ],
            "questions": ["sizes_that_matter"],
            "avoid": [AVOID_NUMBERS],
            "notes": [
                "%s already has a timeline of %d steps: change them (edit_step, "
                "set_model_parameter) rather than rebuild."
                % (solid.get("label") or "It", solid.get("steps") or 0)
            ],
            "size": {"faces": solid.get("faces") or 0},
        }
    steps = []
    notes = []
    faces = (solid or {}).get("faces") or 0
    if rebuild:
        steps.append(
            _step(
                "describe_reference",
                "a rebuild is already going on (%s): carry on from what it reads"
                % (rebuild.get("label") or rebuild.get("id") or "the reference"),
            )
        )
    else:
        if mesh is not None:
            steps += _mesh_steps(mesh, then="rebuild")
            # (start_rebuild makes a solid of the mesh's facets: about 0.4 face a triangle,
            # Relic's 8,486 triangles gave 3,209 faces, 4.0.3)
            faces = max(faces, int((mesh.get("triangles") or 0) * 0.38))
            notes.append(
                "A rebuild of a mesh is many calls and describe_reference may read no plan "
                "(round faces of a mesh stay facets). If the person only needs a solid, "
                "convert_mesh does it in one call; offer that first."
            )
        target_id = (solid or mesh or {}).get("id")
        args = {"body": target_id} if target_id else None
        steps.append(
            _step(
                "start_rebuild",
                "the part becomes the reference; a new empty body is made to rebuild into",
                args,
            )
        )
        steps.append(
            _step(
                "describe_reference",
                "the part read as features with a plan of tool calls, and a confidence",
            )
        )
    steps.append(
        _step(
            "compare_to_reference",
            "after each feature (not each sketch): what is still missing or extra, and the fix",
        )
    )
    steps.append(_step("finish_rebuild", "the rebuild takes the original's name and place"))
    notes.append(
        "If describe_reference reads no plan (low confidence, no base shape), say so plainly "
        "and offer the two honest routes: convert_mesh (a solid now, no timeline), or the main "
        "shapes by hand: the base sketch and extrude, holes with hole, repeats with a pattern, "
        "fillets last; compare_to_reference after each."
    )
    return {
        "goal": "make the part editable: rebuild it as timeline steps",
        "workspace": "design",
        "steps": steps,
        "questions": ["sizes_that_matter", "exact_or_main", "keep_original"],
        "avoid": [AVOID_FACETS, AVOID_REPEATS, AVOID_NUMBERS],
        "notes": notes,
        "size": {"faces": faces, "triangles": (mesh or {}).get("triangles") or 0},
    }


# "make / design / I need a ..." or "a ... ": something new, not a change of what is open
_NEW_THING = re.compile(
    r"^ (?:please |can you |could you )?"
    r"(?:(?:make|do|create|design|model|build|draw|(?:i|we) (?:need|want|have to (?:make|fold|build))|"
    r"i(?:'| woul)?d like)(?: me| us)? )?"
    r"(?:an?|one|two|three|\d+|something) (?P<what>[^.]*)"
)
_NOT_THE_THING = r"(?:with|for|of|in|on|that|to|and|from|along|through|at|which|i|we|you|can)"
_PART_OF_ONE = re.compile(
    r"^(?:(?!%s\b)\S+ ){0,3}?(?:holes?|pockets?|slots?|fillets?|chamfers?|rounds?|boss|bosses|ribs?|"
    r"grooves?|cuts?|threads?|patterns?|copy|copies|joints?|drawings?|stud(?:y|ies)|sketch|video|"
    r"animation|render|picture|section|setup|toolpaths?|planes?|parameters?|faces?|edges?|"
    r"stl|step|dxf|3mf|flat pattern|report|list)\b" % _NOT_THE_THING
)


def _a_feature(text):
    """ "make a 5 mm hole in the lid", "a drawing of it": something of a part, not a part."""
    found = _NEW_THING.match(text)
    return bool(found and _PART_OF_ONE.match(found.group("what")))


def _starts_new(text):
    """Whether the request asks for a new thing, also with another design open: "Make a
    bracket ...", "A sheet metal box ..." (not "make a hole in the lid", "a bracket like this")."""
    found = _NEW_THING.match(text)
    if not found or _a_feature(text):
        return False
    return not has(text, "this", "these", "the part", "the body", "existing", "the open design",
                   "the mesh", "my part", "my design", "my mesh")  # fmt: skip


_CHANGE = (
    r"(?:move|shift|change|suppress|unsuppress|turn off|delete|remove|thicken|widen|lengthen|"
    r"shorten|resize|enlarge|reduce|increase|decrease|raise|lower|rename|cent(?:re|er)|double|halve|"
    r"take (?:out|away|off)|get rid of)"
)
_ITS = r"(?:the|its?|my|this|that|these|those|all|every|both)"
_CHANGES = re.compile(r"(?<![a-z0-9])%s %s\b" % (_CHANGE, _ITS))
_MAKES = re.compile(
    r"(?<![a-z0-9])(?:make|set) %s\b(?=(?:(?! (?:make|and|then) ).){0,60}? (?:to \d|"
    r"(?:longer|shorter|wider|narrower|thicker|thinner|taller|higher|lower|deeper|bigger|larger|"
    r"smaller|thick|long|wide|high|tall|deep|in diameter)\b|"
    r"(?:walls?|holes?|plate|base|height|width|length|thickness|depth|radius|diameter) \d))" % _ITS
)


_MORE = (r"(?:longer|shorter|wider|narrower|thicker|thinner|taller|higher|lower|deeper|bigger|larger|"
         r"smaller)")  # fmt: skip
_TOO = re.compile(  # "the holes are too small", "10 mm longer", "4 holes instead of 2"
    r"(?<![a-z0-9])(?:too (?:long|short|wide|narrow|thick|thin|tall|high|low|deep|big|large|small|"
    r"tight|loose)|(?:should|has to|have to|must|needs? to) be (?:\w+ ){0,3}?(?:\d|" + _MORE + r")|"
    r"(?:\d|mm|bit|much|little) " + _MORE + r"|instead of|make (?:it|them|this|these) (?:\w+ )?\d|"
    r"(?:change|stretch|swap|replace) (?:\w+ ){1,4}(?:to|for|with|by|is there)|doesn'?t fit)"
)


def _edits(text):
    """How many changes of what is already there a request asks for ("move the hole 2 mm",
    "make the walls 3 mm thick", "suppress the slots", "the holes are too small")."""
    return len(_CHANGES.findall(text)) + len(_MAKES.findall(text)) + len(_TOO.findall(text))


def _route_edit(text, facts, target):
    """Changes of an existing design: find the step, change its value, look at the answer."""
    solid = _target_or(facts, target, "solid")
    if solid and solid.get("base") == "import" and not solid.get("steps"):
        return {
            "goal": "change the open design (an imported solid: it has no steps to change)",
            "workspace": "design",
            "tab": "solid",
            "steps": [
                _step("query_geometry", "the faces to change (cylinders by radius...)"),
                _step("press_pull", "push faces in or out: a hole's face changes its diameter"),
                _step("check_design", "valid solids, no failed step"),
            ],
            "questions": [],
            "avoid": ["Do not model it again: change its faces."],
            "size": {"faces": solid.get("faces") or 0},
        }
    steps = [
        _step("get_timeline", "the steps with their names: what was made how"),
        _step("get_step", "the step to change: its options and values"),
    ]
    if facts.get("parameters"):
        steps.append(_step("list_parameters", "a size may follow a parameter: change that one"))
        steps.append(_step("set_parameter", "a new value for it", when="when a size follows one"))
    if not has(text, "suppress", "delete", "remove") or _edits(text) > 1:
        steps.append(
            _step(
                "set_sketch_dimension",
                "what a sketch draws or places (an outline, a hole) changes with its dimension "
                "(get_sketch lists them); without one: sketch_pattern, kind move_copy",
                when="when a sketch has the size",
            )
        )
    if not has(text, "suppress", "delete", "remove") or _edits(text) > 1:
        steps.append(_step("edit_step", "the step's own values in set (distance, thickness, at...)"))
    if has(text, "suppress", "unsuppress", "turn off", "hide the feature"):
        steps.append(_step("suppress_step", "the step stays in the timeline and does nothing"))
    if has(text, "delete", "remove"):
        steps.append(_step("delete_step", "the step goes; what needs it is told first"))
    steps.append(_step("check_design", "valid solids, no failed step"))
    return {
        "goal": "change the open design",
        "workspace": "design",
        "tab": "solid",
        "steps": steps,
        "questions": [],
        "avoid": ["Change the step that made it; do not add a new feature over the old one."],
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


def _new_design_step(facts):
    """The step a new part's route starts with ([] with an empty design open, unless the person
    works in inches and it is not a design in inches)."""
    inches = (facts or {}).get("inches")
    units = {"units": "in"} if inches else None
    if facts is not None and not facts.get("design"):
        return [_step("new_design", "no design is open: a new one for the part", units)]
    if facts and facts.get("design") and (facts.get("solids") or facts.get("meshes")):
        why = "a design of its own, unless the person wants it in this one"
        return [_step("new_design", why, units, when="unless it belongs in the open design")]
    if inches and facts.get("units") != "in":
        why = "a design in inches: the person reads and types inches in it"
        return [_step("new_design", why, units)]
    return []


def _when_not(text, words, when):
    """A step's `when`: None (always) when the request names it."""
    return None if has(text, *words) else when


_HOLES = ("hole*", "drill*", "bore*", "counterbore*", "countersink*", "tapped")
_SCREWS = ("screw", "screws", "bolt", "bolts", "hardware", "nuts", "washers")


def _describes_a_part(text):
    """ "an L bracket with filleted corners", "60 x 40 mm plate": a thing, not an order."""
    if re.match(r"^\s*(?:please )?(?:an?|one|two|some|the)\b", text) or sizes_given(text):
        return True
    return any(has(text, *words) for words, _tool, _why in _SHAPE_HINTS[:-2])


_SHAPE_HINTS = (
    (("gear", "gears", "sprocket"), "gear", "a gear in one call"),
    (("spring", "helix", "coil"), "coil", "a spring or helix in one call"),
    (("bolt", "screw", "nut", "washer", "fastener*"), "insert_hardware", "standard hardware"),
    (("pipe", "tube", "hose", "wire"), "pipe", "a tube along a path"),
    (("knob", "shaft", "wheel", "pulley", "round", "cylindrical", "turned", "bottle", "cup",
      "spindle", "axle", "bushing", "sleeve", "lathe", "turn this", "turn a",
      "vase", "bowl", "plant pot", "flower pot", "ring", "disc", "disk", "flange", "nozzle", "funnel", "spacer"), "revolve",
     "a round part: revolve one half-profile around an axis"),
    (("enclosure", "housing", "case", "hollow", "container", "tray", "open box", "\\d ?mm walls?",
      "walls (?:are|of) \\d*", "walls and (?:a|the) (?:floor|top|bottom|base)", "dust cover",
      "pens?", "planter", "pot", "holder for", r"box(?= (?:for|to) |.* lid )"), "shell",
     "a hollow part: a solid block, then shell"),
    (("swept", "sweep", "along a path", "along an arc*", "along a curve*"), "sweep",
     "one profile along a path"),
    (("handle", "smooth", "transition", "loft*"), "loft",
     "a smooth shape: loft between profiles or sweep along a path"),
    (("shelled", "shell"), "shell", "hollow: shell, after the shape is whole"),
    (("thread", "threaded", "tapped"), "thread",
     "real threads (modeled: true); to print them, clearance 0.1 on both parts or 0.2 on one"),
)  # fmt: skip


_HARDWARE_ITSELF = re.compile(
    r"^ (?:\S+ ){0,3}?(?:an?|one|two|some|\d+|the) (?:(?!%s\b)\S+ ){0,3}?"
    r"(?:bolts?|screws?|nuts?|washers?|fasteners?)\b(?! holes?| pattern| circle| boss| threads?| on\b)"
    % _NOT_THE_THING
)


# ("wall mount for a 25 mm pipe", "a hook for a hose": the pipe is there already)
_HOLDS_A_PIPE = re.compile(
    r"\b(?:mounts?|holders?|clips?|clamps?|brackets?|stands?|hooks?|hangers?|racks?|caps?|plugs?|"
    r"adapt[eo]rs?|for|on|onto|around) (?:\S+ ){0,5}?(?:pipes?|tubes?|hoses?|wires?)\b"
)


_FILLER = frozenset(
    "would like something somebody have has had needs put puts about ten one two three four five "
    "six seven eight nine twelve could should will there then they them from into onto very "
    "small big large little normal nice good simple thing things later only just also and but "
    "long wide high thick deep resize change want need make design create draw mine our your "
    "each every exactly edges walls parameters size sizes".split()
)


_KNOWN = re.compile(
    r"^(?:%s|holes?|slots?|threads?|threaded|screws?|bolts?|chamfers?|fillets?|bends?|bent|sheet|"
    r"shaft|keyway|walls?|ribs?|grooves?|pattern|corners?|hinged?|snap|flange|spring|pocket)s?$"
    % everyday.NOUNS
)


def _query_words(text):
    """The request's words for examples_search (numbers and filler dropped: "would like
    something desk put pens about ten" found nothing, blind round 2)."""
    words = [w for w in re.findall(r"[a-z]+", text) if len(w) > 2]
    words = [w for w in dict.fromkeys(words) if w not in _STOP and w not in _FILLER]
    # ("measured old plate drew paper" found nothing: what is made and what is on it, first)
    known = [w for w in words if _KNOWN.match(w)]
    words = known if len(known) > 1 else words
    return " ".join(words[:5]) or "part"


def _route_wish(text, facts, target):
    """A wish about the open design in everyday words (everyday.CHANGES)."""
    row = everyday.change(text)
    if row is None:
        return None
    wish, _pattern, goal, steps, asks, notes = row
    solid = _target_or(facts, target, "solid")
    return {
        "goal": goal,
        "workspace": "design",
        "tab": "solid",
        "steps": [_step(tool, why, when=when) for tool, why, when in steps],
        "questions": [],
        "asks": asks,
        "avoid": [],
        "notes": list(notes),
        "wish": wish,
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


_CHAMFER = re.compile(r"\b(?:chamfer\w*|bevel\w*)\b|\bcorners? (?:is |are )?cut off\b|\b45 deg")
_LID_FOR = re.compile(r"\bmy (?:\w+ )?(?:jar|bottle|can|pot|tube|box|cup)\b.*\b(?:lid|cap|cover) for\b|"
                      r"\b(?:lid|cap|cover) for (?:my|a|an|the|this) \w+")  # fmt: skip
_RIBS = re.compile(r"\b(?:ribs?|grooves?|flutes?|knurl\w*|ridges?)\b.{0,30}\b(?:around|round)\b|\bknurled\b")


# A shape nobody draws with lines and arcs. Not what only holds one ("a mouse pad", "a stand for an
# ergonomic mouse"), nor a word that says how smooth a plain part feels.
_FREE = re.compile(
    r"\b(?:ergonomic|organic|sculpt\w*|sculptural|t ?splines?|free ?form|like clay|pebble|palm shaped|"
    r"(?:computer|pc|gaming|wireless|rounded|usb) mouse|mouse (?:shell|body|housing)|saddles?|"
    r"(?:bike|bicycle|tractor|motorbike) seats?|(?:chair|seat) shells?|(?:knife|dagger|chisel|tool) handles?|"
    r"(?:pistol|hand|controller) ?grips?|computer mice)\b"
)
_HOLDS_ONE = re.compile(
    r"\b(?:pads?|mats?|holders?|stands?|hooks?|racks?|brackets?|mounts?|clamps?|cable|bungee|post|blocks?|"
    r"stamps?|adapters?|plates?|clips?|bags?)\b"
)
_BY_FORM = re.compile(r"\b(?:t ?splines?|sculpt\w*|free ?form|like clay|form workspace)\b")


def _is_free(text):
    return bool(_BY_FORM.search(text) or _FREE.search(text) and not _HOLDS_ONE.search(text))


def _route_free_shape(text, facts):
    """A form: made in one call, then the ordinary steps the request has words for."""
    steps = [_step("docs_read", "how to shape one, with the calls of three like it",
                   {"path": "recipes/form-objects.md"})]  # fmt: skip
    steps += _new_design_step(facts)
    steps.append(_step("create_form", "the whole outside in one call: the nearest shape with few faces, its "
                       "symmetry, then the edits (reach for sizes that must be exact)"))  # fmt: skip
    if has(text, "hollow", "walls?", "wall", "shell", "shelled", "halves", "battery", "electronics"):
        steps.append(_step("shell", "hollow it: body true, shell_type rounded (an open sheet: thicken in the "
                           "form instead)"))  # fmt: skip
    if has(text, "halves", "half", "two parts", "two pieces", "split", "halved"):
        steps.append(_step("construct_plane", "the plane between the halves"))
        steps.append(_step("split_body", "two bodies, each with a name"))
    fits = has(text, "tang", "fits?", "fit", "slot", "socket", "shaft", "rod", "tube", "blade")
    steps.append(_step("primitive", "the room for what goes in, cut out (operation cut), with 0.2 mm of play",
                       when=None if fits else "when something goes into it"))  # fmt: skip
    if has(text, *_HOLES):
        steps.append(_step("hole", "holes as holes: they stay holes in drawings and CAM"))
    steps.append(_step("render", "look at it from the side and from above: a free shape is judged by eye"))
    steps.append(_step("check_design", "valid solids, no failed step"))
    asks = [("fits", "What goes into it: how wide, thick and long is it, and how far does it go in?",
             "a tang of 16 x 3 mm, 60 mm deep")] if fits else []  # fmt: skip
    return {
        "goal": "make a free shape (a form, pushed and pulled like clay)",
        "workspace": "design",
        "tab": "solid",
        "steps": steps,
        "questions": ["main_sizes", "units"],
        "asks": asks,
        "defaults": {},
        "avoid": ["Do not draw it with sketches and lofts: a form changes later by pulling it."],
        "size": {},
    }


def _route_new_part(text, facts, target):
    if _is_free(text):
        return _route_free_shape(text, facts)
    thing = everyday.thing(text)
    sized = main_sizes_given(text)
    lid_for = _LID_FOR.search(text)  # (a lid for a jar they have: the jar is not made)
    if thing and thing[2]:
        steps = [_step("docs_read", "a tested recipe of one like it", {"path": thing[2]})]
    else:
        steps = [
            _step(
                "examples_search",
                "a tested recipe of a similar part (its calls work as written)",
                {"query": _query_words(text)},
                when="when you do not see yet how to build it" if thing or sized else None,
            )
        ]
    steps += _new_design_step(facts)
    steps.append(
        _step("set_parameter", "the key sizes as named parameters, all in one call (parameters)")
    )
    hints = []
    # ("two screw holes" in a hook are holes, not a screw to insert as the part's body)
    shape_text = re.sub(r"(?:screw|bolt|nut)s? (?=holes?|posts?|boss|threads?|on\b)", "", text)
    if has(text, "wide"):  # (a plate with a round corner is no turned part)
        shape_text = re.sub(r"\bround\b", "", shape_text)
    if re.search(r"\d *(?:mm )?(?:x|by) *\d", text):  # (a flange 85 x 58 is no round one)
        shape_text = shape_text.replace("flange", "plate")
    for words, tool, why in _SHAPE_HINTS:
        if has(shape_text, *words) and tool not in [t for t, _w in hints]:
            hints.append((tool, why))
    if _HOLDS_A_PIPE.search(text):
        hints = [h for h in hints if h[0] != "pipe"]
    if not _HARDWARE_ITSELF.match(text):  # ("four bolt holes", "for an M8 bolt": not a bolt)
        hints = [h for h in hints if h[0] != "insert_hardware"]
    first = [t for t, _w in hints]
    if "gear" in first:  # (also "a gear on a shaft": the gear is not turned)
        steps.append(_step("gear", "a gear in one call (hole: its shaft's hole)"))
        if has(text, "key", "keys", "keyed", "keyway*", "key way*", "keyseat*"):
            steps.append(_step("create_sketch", "the keyway's rectangle at the edge of the hole"))
            steps.append(_step("extrude", "the keyway: operation cut, through_all"))
    elif "revolve" in first:
        steps.append(_step(
                "create_sketch",
                "the half profile on a plane through the axis",
                {"dimensions": "origin"},
            )
        )
        steps.append(_step("revolve", "the round body in one step"))
    elif first and first[0] in ("gear", "coil", "insert_hardware", "pipe"):
        steps.append(_step(first[0], hints[0][1]))
    elif "sweep" in first:
        steps.append(_step("create_curve_sketch", "the path, on a plane it lies in"))
        steps.append(_step("create_sketch", "the profile, on a plane across the path's start"))
        steps.append(_step("sweep", "the profile along the path"))
    elif has(text, "cube", "cuboid", "cylinder", "sphere", "ball") and not everyday.thing(text):
        steps.append(_step("primitive", "the whole block in one call"))
    else:
        steps.append(_step("create_sketch", "the base outline, every shape of it in one sketch"))
        steps.append(_step("extrude", "the base body"))
    for tool, why in sorted(hints, key=lambda h: h[0] == "shell"):  # (hollow it when it is whole)
        if tool in ("shell", "loft", "thread") and tool not in [s["tool"] for s in steps]:
            steps.append(_step(tool, why))
    if has(text, "slot", "slots", "slotted", "long hole*", "elongated"):
        steps.append(
            _step("extrude", "the slot, through all; in its sketch it is one shape: slot [x0, y0, "
                  "x1, y1, width], from middle to middle of its round ends (its length less its "
                  "width)", {"operation": "cut"})
        )  # fmt: skip
    around = _RIBS.search(text)
    if around:
        steps.append(
            _step("circular_pattern", "one rib or groove (a small sketch and an extrude, joined or "
                  "cut), then that one all around the axis")
        )  # fmt: skip
    holes = has(text, *_HOLES)
    steps.append(
        _step(
            "hole",
            "holes as holes, not cut circles: one sketch with a circle (or a point) at every "
            "centre, one call for all of them; the hole's own diameter counts",
            when=None if holes else "when it has holes",
        )
    )
    repeats = has(
        text,
        "row of",
        "rows",
        "grid",
        "pattern*",
        "array",
        "evenly",
        "spaced",
        "repeat*",
        "several",
    )
    steps.append(
        _step(
            "rectangular_pattern",
            "repeats: one feature and a pattern (circular_pattern around an axis)",
            when=None if repeats else "when features repeat",
        )
    )
    if around and not repeats:
        steps.pop()
    rounds = has(text, "round*", "fillet*", "smooth edges")
    steps.append(
        _step("fillet", "rounds, last", when=None if rounds else "when edges are rounded")
    )
    if _CHAMFER.search(text):
        steps.append(_step("chamfer", "a corner or edge cut off at an angle, last"))
    if material_given(text):
        steps.append(_step("physical_material", "the material the person said"))
    if everyday.has_two_parts(text) and not lid_for:
        steps.append(_step("new_body", "the lid or tray is a body of its own"))
    steps.append(_step("check_design", "valid solids, no failed step"))
    if thing and everyday.printed(text):
        steps.append(_step("check_print", "what needs support, which way up, thin walls"))
    source = _from_a_source(text)
    if source:
        steps.append(
            _step(
                "render",
                "the same views as the drawing or picture (section: a cut through the inside), "
                "compared with it line by line: a depth read from the wrong end looks right in "
                "the numbers",
            )
        )
    steps.append(_step("physical_properties", "size and mass to compare with what was asked"))
    return {
        "goal": "model a new part"
        + (" from the drawing or picture the person gave" if source else ""),
        "workspace": "design",
        "tab": "solid",
        "steps": steps,
        # (all sizes said: how a plate is made changes no step of this route, blind round 2)
        "questions": (
            [] if sized else ["purpose"] if thing else ["main_sizes", "purpose", "units", "material"]
        ),
        # (a size the request says is not asked again)
        "asks": [a for a in (thing[1] if thing else [])
                 if a[0] not in ("inside", "size", "across") or not sized],
        "defaults": {"material": "PLA (3D printed) or aluminium 6061 (machined)"},
        "avoid": [AVOID_REPEATS, AVOID_NUMBERS],
        "size": {},
    }


_SAVE_AS = re.compile(r"(?<![a-z])(?:save|export|send|give|write|store)\b(?: \w+){1,3} (?:step|stp|stl|3mf|iges|obj)\b")


_ONLY_FLAT = re.compile(
    r"(?<![a-z0-9])(?:(?:no|not|nothing in) 3d|2d only|only 2d|(?:only|just)(?: (?:a|an|its|the))?(?: flat| 2d)? "
    r"(?:outline|contour|sketch|profile))(?![a-z0-9])"
)


def _route_outline(text, facts, target):
    """Only a flat outline: one sketch, and nothing made from it."""
    return {
        "goal": "a flat outline: one sketch, no body",
        "workspace": "design",
        "tab": "solid",
        "steps": _new_design_step(facts) + [
            _step("create_sketch", "every shape of the outline in one sketch, with all its sizes"),
            _step("get_sketch", "its sizes, and whether everything is locked"),
        ],
        "questions": ["main_sizes", "units"],
        "avoid": [],
        "size": {},
    }  # fmt: skip


def _is_named(text, tool, score):
    """Whether the request's own words name this tool: its name, or a goal of GOALS whole."""
    asked = set(_words(text))
    own = set(_words(tool.replace("_", " ")))
    if score >= 4.0 or (own and own <= asked):
        return True
    return any(names[0] == tool and _goal_words(phrase) <= asked for phrase, names in GOALS)


def _route_single(text, facts, target, tools):
    """One change: the goal's first tool that exists; a single step needs no plan."""
    found = find_tools(text, tools or {}, limit=3)
    known = [name for name, _score in found if name not in ("plan_approach", "ask_person")]
    if not known:
        return None
    named = None
    order = re.match(r"^ (?:please )?(?:add|make|create|put|cut)(?: me)? ((?:(?!%s\b)\w+ ?){1,4})"
                     % _NOT_THE_THING, text)  # fmt: skip
    for word in (order.group(1).split() if order else ()):  # ("add four screw bosses for M3")
        named = next((w for w in (word, word[:-1], word[:-2]) if w in (tools or {})), named)
    if _SAVE_AS.search(text) and "export" in (tools or {}):
        named = "export"
    if named:
        known = [named] + [name for name in known if name != named][:2]
    tool = known[0]
    question = []
    if tool in ("fillet", "chamfer", "shell", "draft", "hole", "press_pull", "fillet_sets"):
        question = ["edges_and_size"]
    if tool == "export":
        question = ["format"]
    solid = _target_or(facts, target, "solid")
    if not named and not _is_named(text, tool, found[0][1]):
        # (a guess was given as "A single step: just call replace_face (no plan needed)")
        return {
            "goal": "not a job these rules know: look at the design, then pick the tool",
            "workspace": "any",
            "steps": [
                _step("inspect_design", "the bodies, their sizes and the steps that made them"),
                _step("get_timeline", "the steps to change, when something is there already",
                      when="when it changes what is there"),
            ],
            "questions": [],
            "avoid": [],
            "size": {"faces": (solid or {}).get("faces") or 0},
            "also": known,
        }  # fmt: skip
    return {
        "goal": "one change: %s" % tool,
        "workspace": workspace_of((tools or {}).get(tool, {}).get("category", "")),
        "steps": [
            _step(
                "query_geometry",
                "see what a selector picks (with a ref for each) before you change it",
                when="when it picks faces or edges",
            ),
            _step(tool, "the change itself, one call: the answer has the new volume and size"),
        ],
        "single": True,
        "questions": question,
        "avoid": [],
        "size": {"faces": (solid or {}).get("faces") or 0},
        "also": [name for name in known[1:]],
    }


# a question about temperature without the word: "will the heat sink stay under 70 degrees with a
# 10 W chip" (only "a heat sink 60 x 40" is a shape to model)
_HEAT = re.compile(r"(?<![a-z])(?:heat ?sinks?|cool\w*|heats?|hot|chip|overheat\w*)(?![a-z])")
_HEAT_ASKED = re.compile(
    r"(?<![a-z0-9])(?:\d+(?:\.\d+)? ?(?:w|watts?|degrees?|°c?|celsius|c)|too hot|how hot|overheat\w*|"
    r"cool enough)(?![a-z])"
)
_STUDIED = ("simulat*", "stud(?:y|ies)", "analys*", "analyz*", "what", "which", "how", "will", "does",
            "check", "find", "calculate")  # fmt: skip


def _generative_ready():
    """Whether the GENERATIVE DESIGN tools are offered (its workspace is not grey)."""
    from .catalog import generative_tools

    return generative_tools.READY


def study_type(text):
    """The simulation study a request asks for, "" when it names none of its own: a vibration
    damper or a temperature sensor's holder is a part to make, "how does it vibrate" is not."""
    from .catalog import cooling_tools

    asked = has(text, *_STUDIED)
    if cooling_tools.READY and (has(text, "electronics cooling", "air ?flow", "cfd") or (
        has(text, "fans?", "vents?", "vented", "ventilat*", "grilles?") and (_HEAT.search(text) or has(text, "temperatures?"))
        and (asked or _HEAT_ASKED.search(text) or has(text, "enough", "cool"))
    )):
        return "electronics_cooling"
    if has(text, "mou?ld ?flow", "mou?ld(?:ing)? fill\\w*", "fill (?:the|a|its) mou?ld", "weld lines?", "air traps?", "short shot",
           "injection (?:pressure|locations?|time)") or (
        asked and has(text, "injection mou?ld\\w*") and has(text, "simulat*", "stud(?:y|ies)", "fill*", "analys*", "analyz*")
    ):  # fmt: skip
        from .. import simulation_core

        if simulation_core.study_type_available("injection_molding"):
            return "injection_molding"
    heat = has(text, "thermal (?:study|analysis|simulation|behaviou?r|stress)", "heat transfer") or (
        asked and has(text, "thermal*", "temperatures?")
    )
    if heat or (_HEAT.search(text) and _HEAT_ASKED.search(text)):
        if has(text, "stress*", "expan*", "warp*", "crack*", "distort*", "bend*", "grows?"):
            return "thermal_stress"
        return "thermal"
    if has(text, "modal", "natural frequenc*", "resonan*", "resonat*", "eigenfrequenc*") or (
        asked and has(text, "vibrat*")
    ):
        return "modal"
    if has(text, "buckl(?:e|es|ed|ing)") and (
        asked or has(text, "buckling", "load*", "force*", "not buckle", "never buckle*", "kg", "kilos?", "newtons?")
    ):
        return "buckling"
    for kind, asks in ((nl.EVENT, _falls), (nl.QUASI, _snaps), (nl.NONLINEAR, _bends_far)):
        if study_kinds.available(kind) and asks(text):
            return kind
    return ""


def _falls(text):
    """A drop or an impact."""
    return has(
        text, "drop tests?", "impact (?:tests?|stud(?:y|ies)|analysis|simulations?|loads?|forces?)", "event simulations?"
    ) or bool(_DROPPED.search(text))


_HEIGHTS = (("mm|millimet(?:re|er)s?", 1.0), ("cm|centimet(?:re|er)s?", 10.0), ("m|met(?:re|er)s?", 1000.0),
            ("ft|feet|foot", 304.8), ("in|inch(?:es)?", 25.4))  # fmt: skip


def _drops(text):
    """A fall onto something (not something that flies in)."""
    return has(text, "drop tests?", "drop*", "falls?", "falling")


def _fall_height(text):
    """How far it falls (mm), 0.0 when the request does not say it."""
    if not _drops(text):
        return 0.0
    for unit, size in _HEIGHTS:
        found = re.search(r"(?<![a-z0-9.])(\d+(?:\.\d+)?) ?(?:%s)(?![a-z/])" % unit, text)
        if found and (has(text, "from", "drop tests?") or re.search(r"\bhigh\b", text)):
            return float(found.group(1)) * size
    return 0.0


def _snaps(text):
    """A slow movement with parts that snap or press together."""
    if has(text, "quasi.?static", "(?:push|snap|press|insertion|assembly|pull|retention)\\w*(?: in| out| on| off)? forces?"):
        return True
    joint = has(
        text, "snaps?.?(?:fits?|hooks?|ins?|into|on|onto|over|together|tabs?|joints?)", "clips? (?:in|on|over|together)", "(?:press|interference|shrink).?fit*",
        "(?:push|press)(?:es|ed|ing)?(?: \\w+){0,4} (?:in|into|onto|through)", "latch*", "cantilever hooks?",
    )  # fmt: skip
    asked = has(
        text, "forces?", "stress*", "strains?", "break*", "snaps? off", "crack*", "simulat*", "analys*", "analyz*",
        "how hard", "how much force", "survive*", "yield*", "strong enough", "too (?:stiff|tight)", "hold*",
    )  # fmt: skip
    return joint and asked


def _bends_far(text):
    """More than Static Stress can say: large movements, a material past its yield point, rubber."""
    if has(text, "nonlinear", "non linear", "large (?:deformations?|deflections?|displacements?|movements?)"):
        return True
    if has(text, "bends? for good", "permanent(?:ly)? (?:bend\\w*|bent|deform\\w*|set|strain)", "plastic(?:ally)? "
           "(?:deform\\w*|strain|hinge)", "past (?:its |the )?yield*", "stays? bent", "elasto.?plastic"):  # fmt: skip
        return True
    rubber = has(text, "rubber", "silicone", "hyperelastic*", "tpu", "elastomer*", "gasket", "o ring")
    asked = has(text, "simulat*", "analys*", "analyz*", "calculate", "stud(?:y|ies)", "how far", "how much")
    return rubber and asked and has(
        text, "squash*", "squeez*", "compress*", "stretch*", "force*", "stress*", "deform*", "load*"
    )


_DROPPED = re.compile(
    r"(?<![a-z])(?:surviv\w*|withstand|break\w*|crack\w*|happens|damag\w*|simulat\w*|test)(?![a-z]).{0,40}(?<![a-z])"
    r"(?:drops?|dropped|falls?|falling|hits?)(?![a-z])"
    r"|(?<![a-z])(?:drops?|dropped|falls?)(?![a-z]).{0,40}(?<![a-z])(?:surviv\w*|break\w*|crack\w*|metre|meter|m high)(?![a-z])"
)


_STUDY_GOALS = {  # study type: (goal, what the study finds, questions)
    "static_stress": (
        "find out whether it is strong enough (Static Stress)",
        "safety factor, stress and displacement with where they are",
        ["material", "fixed_where", "load", "safety"],
    ),
    "modal": (
        "find out at which frequencies it vibrates (Modal Frequencies)",
        "the frequencies (Hz): keep a motor's speed away from them",
        ["material", "fixed_where"],
    ),
    "buckling": (
        "find out how much load it carries before it suddenly gives way (Structural Buckling)",
        "the load factors: how many times the load it carries; below 1 it buckles",
        ["material", "fixed_where", "load"],
    ),
    "thermal": (
        "find out how hot it gets (Thermal)",
        "the temperatures, the heat flux and where the heat goes",
        ["material", "heat"],
    ),
    "electronics_cooling": (
        "find out how hot the electronics get with the air moving round them (Electronics Cooling)",
        "every part's hottest place against its limit, what the fans and vents move, how sure it is; "
        "settled false: the numbers are worth nothing",
        ["material", "chip_heat"],
    ),
    "thermal_stress": (
        "find out what the heat does to it (Thermal Stress)",
        "the temperatures, and the stress and movement they cause",
        ["material", "heat", "fixed_where", "safety"],
    ),
    "injection_molding": (
        "estimate how molten plastic fills it (Injection Molding)",
        "whether it fills, the pressure, clamp force, weld lines and air traps: an estimate, say so",
        ["material"],
    ),
    nl.NONLINEAR: (
        "find out how it bends far, yields or stretches (Nonlinear Static Stress)",
        "every moment: how far it moves, its stress, the strain that stays, how far it could be followed",
        ["material", "fixed_where", "load"],
    ),
    nl.QUASI: (
        "find out what a slow movement does to it (Quasi-Static Event Simulation)",
        "forces: the force it takes to push it in and pull it out, with its largest; every moment: its stress, "
        "the strain that stays, where it touches",
        ["material", "fixed_where", "movement"],
    ),
    nl.EVENT: (
        "find out what a fall or an impact does to it (Event Simulation)",
        "forces: how hard the hit is and when; contact: how long it lasts; every moment: its stress, speed and "
        "the strain that stays",
        ["material", "fall"],
    ),
}
# what a study cannot answer, and what to do about it (the types that cannot be solved are not promised)
_SMALL_ONLY = (
    "Static Stress takes small movements and a material that springs back. Past about a tenth of the "
    "part's length or half the thickness of a thin plate, or past the yield strength, "
)


_EVENT_NOTES = (  # (the ramp's rule: docs/fission180/dev/research/fusion-event.md, R9)
    "Follow only the hit, never the fall: drop_test starts the part just above the floor with its speed. A run "
    "takes minutes to hours. Keep it short: a coarse mesh first (half the element size is about eight times the "
    "work or more), event_duration 0.001 s, small details left out (study_settings simplify), what is far "
    "stiffer made rigid. study_results says when the parts still touch at the end: only then double "
    "event_duration (a soft or bending part touches for milliseconds).",
    "Static Stress is enough, in seconds, for a part that is stopped softly (foam, a damped mount) over a known "
    "way: add_load linear_global with the deceleration g x height / way. It holds when the force takes three or "
    "more periods of the part's lowest frequency (a modal study) to come on; one that is there at once counts "
    "double, and a hit on a hard floor needs the event study.",
    "It is a guide, never a promise that a part is safe to drop: nothing tears or cracks in it, and many "
    "plastics are more brittle when they are hit fast. Look at a corner and an edge too: they are stressed far "
    "more than a flat face.",
)


def _study_notes(kind):
    """What to know about a study before it is made, by its type and by the types there are."""
    if kind == nl.EVENT:
        return list(_EVENT_NOTES)
    if nl.stepped(kind):
        notes = [
            "It is solved step by step: tens of seconds to minutes, so start coarse (study_settings "
            "mesh_size, steps 10) and read followed_to: less than 1 means the solver could not follow the "
            "part further, often because it gave way there."
        ]
        if kind == nl.NONLINEAR:
            notes.append(
                "To see what stays bent, let the load off again (study_settings load_curve unload). Set how "
                "the material behaves with set_study_material behaviour when its data is known."
            )
        if kind == nl.QUASI:
            notes.append(
                "Put the parts where they start, just before they touch: they meet by themselves, no contact "
                "has to be set. Move one part by a distance (prescribed_translation), not by a force: past the "
                "tightest point a force would throw it. Every body needs a constraint; a stiff part made rigid "
                "saves time. A mesh of one element in a thin hook is too coarse: local_mesh_control on it."
            )
        return notes
    notes = []
    follow = study_kinds.available(nl.NONLINEAR)
    if kind == "static_stress":
        notes.append(
            _SMALL_ONLY
            + (
                "and for rubber or parts that open or slide a lot, make a nonlinear_static study instead%s."
                % (
                    study_kinds.when(nl.QUASI, " (a snap fit, a clip or a press fit: a quasi_static one)")
                    + study_kinds.when(nl.EVENT, "; for a fall or a blow an event one")
                )
                if follow
                else "its numbers are only a warning, and Fission 180 cannot follow the part further yet."
            )
        )
    else:
        notes.append(
            "Fission 180's study of this type is for small movements and a material that stays elastic."
        )
    if kind in ("thermal", "thermal_stress"):
        notes.append("Temperatures are those that have settled (over time: study_settings heat_over_time).")
    return notes


def _route_strength(text, facts, target):
    solid = _target_or(facts, target, "solid")
    studies = (facts or {}).get("studies") or []
    kind = study_type(text) or "static_stress"
    goal, found, questions = _STUDY_GOALS[kind]
    steps = []
    notes = _study_notes(kind)
    if kind == "injection_molding":
        notes = [
            "The fill is an estimate: a pressure is easily off by 30 %, and the runner, packing and "
            "warping are left out. Say that with every number."
        ]
    if kind == "electronics_cooling":
        notes = ["Electronics Cooling is for air and heat in and around a case, steady: a good guide, not a measurement."]
    if studies:
        notes.append(
            "The design has %d stud%s already (%s): check it with precheck_study before making "
            "another."
            % (
                len(studies),
                "y" if len(studies) == 1 else "ies",
                ", ".join(s.get("label") or s.get("id") or "?" for s in studies[:3]),
            )
        )
    elif kind != nl.EVENT or not _drops(text):  # (drop_test makes its own)
        name = goal[goal.rindex("(") + 1 : -1]
        args = None if kind == "static_stress" else {"type": kind}
        steps.append(_step("create_study", "a %s study of the design" % name, args))
    held = _step("add_constraint", "fixed where it is held or bolted", {"kind": "fixed"})
    pushed = _step("add_load", "the force or pressure, where and in which direction")
    heated = _step(
        "add_load",
        "applied_temperature, heat_source, convection, radiation or internal_heat: what heats "
        "it and, always, what cools it",
    )
    chips = _step(
        "add_load",
        "part_heat on each chip (power W, and limited with limit °C: the most it may have)",
        {"kind": "part_heat"},
    )
    openings = _step(
        "add_load",
        "circuit_board on the board, fan on its hole, vent on each grille (a plain hole needs none)",
    )
    room = _step("study_settings", "airflow: the room's temperature, which way is down, how fine")
    set_up = {
        "electronics_cooling": [chips, openings, room],
        "static_stress": [held, pushed],
        "buckling": [held, pushed],
        "modal": [held],
        "thermal": [heated],
        "thermal_stress": [heated, held],
        "injection_molding": [
            _step(
                "add_load",
                "where the melt comes in: near the middle, on a thick wall, on a side nobody sees",
                {"kind": "injection_location"},
            )
        ],
    }.get(kind, [held, pushed])
    if kind == nl.QUASI:
        set_up = [
            _step("add_constraint", "fixed where the still part is held", {"kind": "fixed"}),
            _step(
                "add_constraint",
                "on the moving part: how far it goes in x, y and z (mm; 0 where it is guided). curve [[0, 0], "
                "[1, 1], [2, 0]] pushes it in and pulls it out again",
                {"kind": "prescribed_translation"},
            ),
            _step("study_settings", "friction between the parts", {"friction": 0.2}),
        ]
    elif kind == nl.EVENT:
        height = _fall_height(text)
        set_up = [
            _step(
                "drop_test",
                "the fall (mm) onto a hard floor: it makes the study, the speeds and the floor. direction: "
                "which way it falls, for a corner or an edge",
                {"height": height or 1000.0},
            )
        ]
        if not _drops(text):
            set_up = [
                _step(
                    "add_load",
                    "the speed (mm/s) of what flies in; place it just before it hits",
                    {"kind": "linear_velocity"},
                ),
                held,
            ]
        set_up.append(
            _step("study_settings", "a coarse mesh first; finer when that works", {"mesh_size": 15})
        )
    elif nl.stepped(kind):
        set_up = set_up + [
            _step(
                "study_settings",
                "how the load comes on; unload lets go again, to see what stays bent",
                {"load_curve": "unload"},
                when="when the person wants to know what stays bent",
            )
        ]
    if kind == nl.EVENT and set_up[0]["tool"] == "drop_test":
        steps.append(set_up.pop(0))  # (the study is there from then on)
    steps += [
        _step(
            "set_study_material",
            "the material the part is made of (its stiffness and "
            "yield strength set the safety factor)"
            if kind == "static_stress"
            else (
                "abs, polypropylene or polystyrene: only their flow is known"
                if kind == "injection_molding"
                else "the material the part is made of"
            ),
        ),
        *set_up,
        _step("precheck_study", "everything the solve needs, before the long part"),
        _step(
            "solve_study",
            "mesh and estimate; the window waits meanwhile"
            if kind == "injection_molding"
            else "work out the air and the heat: some minutes"
            if kind == "electronics_cooling"
            else "mesh and solve (CalculiX); the window waits meanwhile",
        ),
        _step("study_results", found),
        _step(
            "study_probe",
            "the numbers at the places that matter (a hole's edge, a face)",
            when="when the person asks about a place",
        ),
    ]
    if facts and facts.get("gui"):  # (right after the study exists: SIMULATION needs one)
        steps.insert(
            1 if steps[0]["tool"] in ("create_study", "drop_test") else 0,
            _step(
                "show_workspace",
                "the person sees the study as you build it",
                {"workspace": "simulation"},
            ),
        )
        steps.append(
            _step(
                "show_study_results",
                "the results in the window, as the RESULTS tab shows them",
            )
        )
    return {
        "goal": goal,
        "workspace": "simulation",
        "steps": steps,
        "questions": list(questions),
        "avoid": [AVOID_SWITCH],
        "notes": notes,
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


def _route_cnc(text, facts, target):
    solid = _target_or(facts, target, "solid")
    setups = (facts or {}).get("setups") or []
    steps = [
        _step("cam_tools", "the cutters in the tool library (pick ones the person has)"),
        _step(
            "cam_setup",
            "stock, the work origin (WCS) and which side is up",
            when=None if not setups else "unless the existing setup fits",
        ),
        _step(
            "cam_operation",
            "facing, 2D pocket / contour / adaptive, 3D, drilling: one "
            "operation per kind of feature, not per feature",
        ),
        _step("cam_generate", "the toolpaths"),
        _step("cam_simulate", "the cut checked: collisions and what stock is left"),
        _step("cam_post", "the G-code for the machine's controller"),
        _step(
            "cam_setup_sheet",
            "the setup sheet for whoever runs the machine",
            when="when the person wants it",
        ),
    ]
    if facts and facts.get("gui"):
        steps.insert(
            0,
            _step(
                "show_workspace",
                "the person sees the setups and toolpaths",
                {"workspace": "manufacture"},
            ),
        )
    notes = [
        "MANUFACTURE mills (2D, 3D, drilling); it has no turning, additive or " "multi-axis yet."
    ]
    if setups:
        notes.append(
            "The design has %d setup%s already." % (len(setups), "" if len(setups) == 1 else "s")
        )
    ops = sum((s.get("operations") or 0) for s in setups) or 4
    return {
        "goal": "make it on a CNC mill (MANUFACTURE)",
        "workspace": "manufacture",
        "steps": steps,
        "questions": ["machine", "stock", "material"],
        "avoid": [AVOID_SWITCH],
        "notes": notes,
        "size": {"faces": (solid or {}).get("faces") or 0, "items": ops},
    }


def _refers_to_design(text):
    return has(text, "this", "it", "my", "the part", "the bracket", "the body", "existing")


_THIN_METAL = (
    r"(?<![0-9.])[0-6](?:\.\d+)?\s?mm (?:\w+ )?(?:steel|stainless|galvanised|galvanized|zinc|aluminium|brass|copper|"
    r"sheet)"
)


_SHEET = r"(?:steel|stainless|galvani[sz]ed|zinc|alumini?um|brass|copper|tin|metal|sheet)"
_THICK = r"(?<![0-9./x-])(\d+/\d+|\d+(?:\.\d+)?|\.\d+)\s?(mm|in|inch|inches|\")(?![a-z0-9])"
_THICKNESS = (  # "1 mm galvanised steel", "2 mm thick", "sheet steel of 1 mm", "thickness 1.5 mm"
    _THICK + r" ?(?:thick\b|(?:\w+ ){0,2}?" + _SHEET + r"\b)",
    r"\b" + _SHEET + r" (?:\w+ ){0,2}?(?:of |is |in |, ?)?" + _THICK
    + r"(?! ?(?:x|by|long|wide|high|tall|deep|holes?|slots?|screws?|radius|from|apart|flanges?|walls?|"
    r"sides?|hems?|gap)\b)",
    r"\bthickness (?:of |is |= ?|: ?)?" + _THICK,
)  # fmt: skip


def sheet_thickness(text):
    """The thickness of the sheet a request names ("1 mm"), or "": "sheet steel of 1 mm" was
    asked for its thickness again, with 1.5 mm as the default."""
    for pattern in _THICKNESS:
        for found in re.finditer(pattern, text):
            top, _bar, under = found.group(1).partition("/")
            size, unit = float(top) / float(under or 1), found.group(2)
            if 0 < size <= (6 if unit == "mm" else 0.25):
                return "%g %s" % (size, "mm" if unit == "mm" else "in")
    return ""


_A_THING = r"^\s*(?:please )?(?:make |create |design |model |build )?(?:me )?an? "


def _bent_from_sheet(text):
    """ "a U-channel of 2 mm aluminium with cut-outs across the bends": thin metal and a word
    for a bent part, without the words sheet metal (it was answered with "one change: bend")."""
    bent = has(text, "bend", "bends", "bent", "hem", "hems", "hemmed", "chassis", "u channel",
               "folds?", "folded")  # fmt: skip
    cut = has(text, "mill*", "machin*", "cnc", "turned", "3d print*")  # (from a block)
    return bool(bent and not cut and re.search(_THIN_METAL, text))


def _sheet_details(text):
    """The steps of a new sheet metal part after its base, in the order they are made: only
    what the request speaks of has no "when"."""

    def when(words, otherwise):
        return None if has(text, *words) else otherwise

    lines = ("along a line", "along lines", "bend line*")
    across = has(text, "across the bend*", "across its bend*", "across a bend*", "over the bend*")
    steps = [
        _step("bend", "bends along sketch lines", when=when(lines, "when it is bent along lines")),
        _step(
            "hem",
            "safe, stiff edges folded back (it curls over the side the picked edge is on)",
            when=when(("hem", "hems", "hemmed", "safe edge*"), "for safe or stiff edges"),
        ),
    ]
    holes = ("hole", "holes", "countersunk", "countersink*", "screw*", "tapped", "mounting")
    steps.append(
        _step(
            "hole",
            "screw holes, all from one sketch on the wall's face",
            when=when(holes, "for screw holes"),
        )
    )
    cuts = ("cut out*", "cutout*", "vent*", "slot", "slots", "opening*", "connector*", "window*")
    if across:
        steps += [
            _step(
                "unfold",
                "lay the bends flat (the answer says where each lies); the cuts across them "
                "are drawn there",
            ),
            _step("extrude", "cut them, through all, while it is flat", {"operation": "cut"}),
            _step("refold", "fold it back up with the cuts"),
        ]
    else:
        steps.append(
            _step(
                "extrude",
                "cut-outs and vents, each wall's from one sketch (rows with rectangular_pattern); "
                "a cut across a bend: unfold, cut, refold",
                {"operation": "cut"},
                when=when(cuts, "for cut-outs"),
            )
        )
    return steps


def _second_sheet(text):
    """The steps of a lid or cover beside the first part, when the request has one."""
    if not has(text, "lid", "lids", "cover", "covers", "two part*", "two halves"):
        return []
    return [
        _step(
            "new_component",
            "the lid, a part of its own (a component has one flat pattern)",
            {"label": "Lid"},
        ),
        _step(
            "flange",
            "the lid's plate from a sketch over the box, then its edges down: each side as much "
            "wider than the box as the sheet and the play. Its round bend (inside radius r) meets "
            "the box's sharp edge: with a play under r lift the lid by r - sqrt(r^2 - (r - play)^2) "
            "(0.2 mm for r 1, play 0.4)",
            {"kind": "base"},
        ),
        _step("check_design", "the lid and the box must not overlap (it says where)"),
    ]


def _route_sheet(text, facts, target):
    fresh = _starts_new(text)  # (from its outline, whatever is open)
    solids = [] if fresh else (facts or {}).get("solids") or []
    lid = []
    if fresh:
        target = None
    sheet = (
        target
        if target and target.get("sheet_metal")
        else _first(solids, lambda s: s.get("sheet_metal"))
    )
    thin = target if target and target.get("thin") else _first(solids, lambda s: s.get("thin"))
    existing = (
        target
        if target and target.get("kind") == "solid"
        else (_target_or(facts, None, "solid") if solids and _refers_to_design(text) else None)
    )
    if fresh:
        existing = None
    steps = []
    notes = []
    thing = everyday.thing(text)
    plate = thin or existing
    if sheet is not None:
        goal = "the flat pattern of the sheet metal part for the cutter"
    elif plate is not None:
        goal = "turn the part into sheet metal and flatten it for the cutter"
        if plate.get("id"):
            steps.append(
                _step(
                    "activate",
                    "the plate is the body the next steps work on",
                    {"target": plate["id"]},
                )
            )
        steps.append(
            _step(
                "convert_to_sheet_metal",
                "the plate becomes sheet metal (bends where it "
                "is bent); face: one flat face of a wall (query_geometry finds it)",
            )
        )
        notes.append(
            "A plate with no bends needs none of this: export format dxf with face (its large "
            "flat face) writes the cutter's file 1:1 in one call."
        )
        if not plate.get("thin"):
            notes.append(
                "%s does not look like a plate of one thickness: convert_to_sheet_metal says "
                "so if it is not; then model it as sheet metal from its outline "
                "(sheet_metal_rule, create_sketch, flange) with its sizes."
                % (plate.get("label") or "The part")
            )
    else:
        goal = "a sheet metal part and its flat pattern for the cutter"
        steps += _new_design_step(facts) if fresh or not solids else []
        said = sheet_thickness(text)
        steps.append(_step("set_parameter", "the sizes, all in one call (a corner can name them)"))
        steps += [
            _step(
                "sheet_metal_rule",
                "the sheet's thickness%s, bend radius and K-factor" % (said and " (%s)" % said),
            ),
            _step("create_sketch", "the outline of the base plate (or the side profile)"),
            _step(
                "flange",
                "the base plate from the sketch, then flanges on its edges, all in one call "
                "(kind edge%s); an open profile of a channel in one go: kind contour"
                % (", datum outer: heights to the outside" if has(text, "outside", "outer") else ""),
            ),
        ]
        steps += _sheet_details(text)
        lid = _second_sheet(text)
        steps += lid
    each = "each part" if lid else "the part"
    seen = has(text, "see", "show", "picture*", "look at")
    seen = [_step("render", "the flat piece, to show the person (of: the flat pattern's id)")] if seen else []
    steps += [
        _step(
            "flat_pattern",
            "%s unfolded, with its bend lines%s"
            % (each, " (the lid too: activate goes back to the first)" if lid else ""),
        ),
        *seen,
        _step(
            "export_flat_pattern",
            "the DXF the laser / waterjet cutter reads" + (", a file for each part" if lid else ""),
        ),
    ]
    return {
        "goal": goal,
        "workspace": "design",
        "tab": "sheet_metal",
        "steps": steps,
        "questions": ["sheet", "cutter_file"]
        + ([] if sheet or plate or (thing and thing[1]) else ["main_sizes"]),
        "asks": (
            list(thing[1]) if thing and not sheet and not plate and not main_sizes_given(text) else []
        ),
        "defaults": {"material": "1.5 mm steel"},
        "avoid": [],
        "notes": notes,
        "size": {"faces": ((sheet or plate or {}).get("faces") or 0)},
    }


_POSTS = r"\b(?:posts?|standoffs?|stand offs?|pillars?|boss(?:es)?)\b"
_POSTS_AT = re.compile(
    r"\b(?:in )?from (?:the|each|both|its|every) (?:edge|corner|side|wall|middle)|\bapart\b|"
    r"\bspac(?:ing|ed)\b|\bcent(?:re|er)s? at\b|%s\s?x\s?%s (?:apart|pattern|grid)" % (_NUMBER, _NUMBER)
)


def _posts_open(text):
    """The question where the posts stand, when the request names posts and no place ("near each
    corner": the plan said that no question was open, blind round 2)."""
    if not re.search(_POSTS, text) or _POSTS_AT.search(text):
        return []
    thick = "" if re.search(_POSTS + r"[^.]{0,30}" + _NUMBER + r"\s?(?:mm )?(?:thick|across|wide)", text) \
        else ", how thick are they"
    return [
        (
            "posts",
            "Where do the posts stand (from the outside edges to their middle)%s, and how far do "
            "they reach?" % thick,
            "clear of the walls, twice the screw hole's size across, short of what has to fit under",
        )
    ]


def _plastic_open(text):
    """Which plastic, when the request says only "plastic"."""
    named = [w for w in MATERIAL_WORDS if w != "plastic"]
    if not has(text, "plastic") or has(text, *named):
        return []
    return [("plastic", "Which plastic?", "ABS")]


def _route_plastic(text, facts, target):
    fresh = _starts_new(text)
    solid = None if fresh else _target_or(facts, target, "solid")
    halves = has(
        text, "lid", "lids", "cover", "enclosure*", "housing*", "case", "two part*", "two halves",
        "snap fit*", "battery box", "box",
    ) and not (solid is None and has(text, "cover") and not has(text, "box", "lid", "enclosure*"))

    def when(words, otherwise):
        return _when_not(text, words, otherwise)

    steps = _new_design_step(facts) if solid is None else []
    if solid is None:
        steps += [
            _step("create_sketch", "the outline of the part"),
            _step("extrude", "the solid block"),
        ]
    leans = ("draft*", "mould*", "injection", "taper*", "lean*")
    if not halves:
        steps.append(_step("plastic_rule", "wall thickness, draft and the plastic's rules"))
        if solid is None and has(text, *leans):
            steps.append(_step("draft", "the outside walls lean, before the shell copies them"))
    steps.append(_step("shell", "hollow it to the wall thickness, open where it opens"))
    if halves:
        steps += [
            _step(
                "new_component",
                "the other half, a part of its own, drawn on the parting plane and shelled from "
                "below the same way (a flat lid needs no shell)",
                {"label": "Lid"},
            ),
            _step(
                "plastic_rule",
                "wall thickness, draft and material, for both halves",
                {"component": "all"},
            ),
        ]
    posts = [
        _step(
            "extrude",
            "posts of one part: circles in one sketch on the inside face, joined; then a blind "
            "hole in each (boss is for the two halves of a case)",
            {"operation": "join"},
            when=when(("posts?", "standoffs?", "stand offs?", "pillars?", "screw*"), "when it has posts"),
        ),
        _step("hole", "the screw holes in the posts, blind",
              when=when(("posts?", "standoffs?", "screw*"), "when it has posts")),
    ]  # fmt: skip
    steps += [] if halves else posts
    joined = [
        _step(
            "lip",
            "where the two halves meet: the whole inside outline of the rim in one call",
            {"rim": "inner"},
            when=when(("lip", "groove"), "for a two-part enclosure"),
        ),
        _step(
            "boss",
            "screw bosses on the parting plane, both halves in one call",
            when=when(("boss", "bosses") + (("screw*",) if halves else ()),
                      "when it is screwed together"),  # fmt: skip
        ),
        _step(
            "snap_fit",
            "hooks on one half, their grooves in the other",
            when=when(("snap*", "click*", "clip*"), "when it snaps together"),
        ),
    ]
    if not halves:  # (nothing to close: only what the person named)
        joined = [step for step in joined if not step.get("when")]
    steps += joined
    steps += [
        _step(
            "web" if has(text, "web", "webs", "spoke*") else "rib",
            "ribs that stiffen the walls",
            when=when(("rib", "ribs", "web", "webs", "spoke*"), "for long flat walls"),
        ),
    ]
    openings = ("vent*", "cut out*", "cutout*", "port", "ports", "opening*", "slot", "slots")
    if has(text, *openings):
        steps.append(
            _step(
                "extrude",
                "openings and vents, each wall's from one sketch (rows with rectangular_pattern)",
                {"operation": "cut"},
            )
        )
    if "draft" not in [step["tool"] for step in steps]:
        steps.append(
            _step(
                "draft",
                "draft on the walls so it leaves the mould",
                when=when(leans, "when it is moulded"),
            )
        )
    if has(text, *_SCREWS) and (halves or has(text, "hardware", "with (?:\\w+ )?m\\d")):
        steps.append(_step("insert_hardware", "standard screws, on the bosses' holes"))
    steps += [
        _step("design_advice", "thin / thick walls, missing draft, sharp corners"),
    ]
    if halves:
        steps.append(_step("check_design", "the halves must not overlap (it says where)"))
    return {
        "goal": "a plastic (moulded) part" + (" in two halves" if halves else ""),
        "workspace": "design",
        "tab": "plastic",
        "steps": steps,
        "questions": ["walls", "material"] + ([] if solid else ["main_sizes"]),
        "asks": _posts_open(text) + _plastic_open(text),
        "defaults": {"material": "ABS"},
        "avoid": [AVOID_REPEATS],
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


def _each_part(text):
    return has(text, "each", "separate*", "separately", "on its own", "every part", "one by one")


def _route_print(text, facts, target):
    mesh = target if target and target.get("kind") == "mesh" else None
    solid = _target_or(facts, target, "solid")
    if mesh is not None:
        steps = [
            _step("inspect_mesh", "is it closed and clean", {"body": mesh.get("id")}),
            _step(
                "mesh_prepare",
                "repair holes and flipped triangles",
                {"body": mesh.get("id"), "kind": "repair"},
                when="only when inspect_mesh says it is open or broken",
            ),
            _step(
                "print_part",
                "the mesh prints as it is: no need to make it a solid (send_to slicer, or a "
                "3MF file)",
                {"bodies": [mesh.get("id")]} if mesh.get("id") else None,
                alt=("export", {"format": "3mf"}),
            ),
        ]
        size = {"triangles": mesh.get("triangles") or 0}
    else:
        steps = [
            _step("check_design", "every body one valid, closed solid; no overlaps"),
            _step("check_print", "what needs support, the best way up, thin walls"),
            _step("physical_properties", "size and mass in the print material"),
            _step(
                "print_part",
                "UTILITIES > MAKE > 3D Print: to the person's slicer (send_to slicer) or a 3MF "
                "file; it says whether every body is watertight",
                {"one_file_per_body": True} if _each_part(text) else None,
                alt=("export", {"format": "3mf"}),
            ),
        ]
        size = {"faces": (solid or {}).get("faces") or 0}
    return {
        "goal": "3D print it",
        "workspace": "design",
        "steps": steps,
        "questions": ["printer"],
        "defaults": {"material": "PLA"},
        "avoid": [],
        "notes": ["A body bigger than the printer's bed must be split (split_body) or scaled."],
        "size": size,
    }


def _route_drawing(text, facts, target):
    solid = _target_or(facts, target, "solid")
    drawings = (facts or {}).get("drawings") or []
    assembly = ((facts or {}).get("components") or 0) > 1
    steps = []
    if drawings and target and target.get("kind") == "drawing":
        steps.append(_step("get_drawing", "what the drawing has now", {"drawing": target["id"]}))
    else:
        listed = has(text, "parts list", "list of (?:all )?(?:the |its )?parts", "bill of materials", "bom")
        steps.append(
            _step("create_drawing", "a drawing of the design (sheet size, standard)",
                  {"contents": "full_assembly", "parts_list": True} if listed else None)
        )  # fmt: skip
    steps += [
        _step(
            "add_drawing_view",
            "the base view, then projected views and an iso view",
            {"kind": "base", "orientation": "Front"},
        ),
        _step("add_drawing_dimension", "the sizes needed to make it: overall, holes, " "positions"),
        _step(
            "add_drawing_annotation",
            "centre marks on holes, notes" + (", parts list and balloons" if assembly else ""),
        ),
        _step(
            "edit_title_block",
            "the title block's fields (name, material, drawn by)",
            when="when the person says what goes in it",
        ),
        _step("get_drawing", "every view, dimension and table, to check without a picture"),
        _step("export_drawing", "the PDF (or DXF)", {"format": "pdf"}),
    ]
    return {
        "goal": "a drawing of the design" + (" (an assembly drawing)" if assembly else ""),
        "workspace": "drawing",
        "steps": steps,
        "questions": ["views", "title_block"],
        "avoid": [],
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


_FILE_WORDS = (
    "file", "files", "export*", "supplier*", "vendor", "manufacturer", "machine shop", "send",
    "parts list", "bill of materials", "bom", "quote", "quotation", "step file", "dxf", "pdf",
    "laser cutter", "laser*", "waterjet",
)  # fmt: skip


def _hands_over(text, facts):
    """Whether the request asks for the papers and files of what is there, not for a part:
    "a parts list of this assembly and files for my printer, the laser cutter and a supplier"
    got a plan that built a sheet metal part and joints (ai-papers, 2026-12-22)."""
    return bool(
        (facts or {}).get("solids")
        and has(text, *_FILE_WORDS)
        and not _starts_new(text)
        and not _edits(text)
        and not sizes_given(text)
        and not has(text, "bend", "bends", "bent", "flange*", "unfold*", "fold*", "convert*")
        and not has(text, "joint*", "hinge*", "mechanism", "move together")
    )


def _route_files(text, facts, target):
    """Files of a finished design: the laser's, the supplier's, the parts list's."""
    solids = (facts or {}).get("solids") or []
    solid = _target_or(facts, target, "solid")
    steps, notes = [], []
    if has(text, "parts list", "bill of materials", "bom"):
        steps += [
            _step(
                "create_drawing",
                "a sheet for the parts list (every view laid out)",
                {"automatic": True},
                when="when the design has no drawing yet",
            ),
            _step(
                "add_drawing_annotation",
                "the parts list on empty paper, with its balloons",
                {"kind": "parts_list"},
            ),
            _step("export_drawing", "the parts list as a table", {"format": "csv"}),
        ]
    if has(text, "laser*", "waterjet", "plasma", "dxf"):
        bent = [s for s in solids if s.get("sheet_metal")]
        if bent:
            steps += [
                _step("flat_pattern", "the sheet metal part unfolded, with its bend lines"),
                _step("export_flat_pattern", "its DXF for the cutter"),
            ]
        if not bent or len(bent) < len(solids):
            steps.append(
                _step(
                    "export",
                    "a flat plate: the DXF of its large flat face (face: a selector), 1:1; no "
                    "flat pattern needed; one file per plate",
                    {"format": "dxf"},
                )
            )
        notes.append("Only parts that are flat plates (or sheet metal) can be laser cut: say which.")
    if has(text, "supplier*", "vendor", "manufacturer", "machine shop", "step file", "quote",
           "quotation") or not steps:  # fmt: skip
        steps.append(
            _step("export", "the exact shapes for another CAD program", {"format": "step"})
        )
        if not has(text, "3d print*", "printer"):
            notes.append("A shop also needs a drawing with sizes and tolerances (create_drawing).")
    return {
        "goal": "the files of the finished design",
        "workspace": "design",
        "steps": steps,
        "questions": [],
        "avoid": [],
        "notes": notes,
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


def _route_animation(text, facts, target):
    components = (facts or {}).get("components") or 0
    steps = []
    notes = []
    if components < 2:
        steps.append(
            _step(
                "components_from_bodies",
                "an animation moves components: each " "body becomes a component first",
            )
        )
        notes.append(
            "The design has %s component%s: an animation moves components."
            % (components or "no", "" if components == 1 else "s")
        )
    if facts and facts.get("gui"):
        steps.append(
            _step("show_workspace", "the person sees the storyboard", {"workspace": "animation"})
        )
    steps += [
        _step("anim_storyboard", "a storyboard for the animation"),
        _step("anim_explode", "the exploded view in one step (or anim_transform per part)"),
        _step("anim_callout", "labels on the parts", when="when parts need names"),
        _step("anim_publish_video", "the video file"),
    ]
    return {
        "goal": "an animation (ANIMATION workspace)",
        "workspace": "animation",
        "steps": steps,
        "questions": ["video"],
        "avoid": [AVOID_SWITCH],
        "notes": notes,
        "size": {"items": 10},
    }


def _their_file(text, facts):
    """Whether the request starts from a file of theirs that is not in the design yet."""
    return bool(
        facts is not None
        and not (facts.get("solids") or facts.get("meshes"))
        and _THEIR_FILE.search(text)
        and not _SAVE_AS.search(text)
    )


def _file_first(steps):
    """The route's steps with the file brought in instead of a first part made."""
    if any(s["tool"] in ("import_file", "open_design") for s in steps):
        return
    while steps and steps[0]["tool"] in ("examples_search", "set_parameter", "new_component",
                                         "create_sketch", "extrude", "new_design"):  # fmt: skip
        steps.pop(0)
    steps.insert(0, _step("import_file", "their file: its parts come in as components"))
    steps.insert(0, _step("new_design", "for it, unless it belongs in the open design"))


_TURNS_ALONG = re.compile(
    r"\b(?:turns?|rotates?|spins?|moves?|goes?)(?: \S+){0,4}? (?:together|along|with it|with them|as one)\b|"
    r"\b(?:turn|rotate|spin) with\b|\bturn the \S+ the \S+(?: \S+){0,6}? turn"
)


_HINGED = re.compile(r"\bhinge[sd]?\b|\bswings? (?:open|shut|up)\b|\bflips? (?:open|up)\b")
_EQUAL = re.compile(
    r"\b(?:identical|equal parts?|same parts?|pair of|both|two|three|four|six|[2-9]) (?!parts\b|"
    r"pieces\b|bodies\b|holes\b|screws?\b|bolts?\b|sides\b|corners\b|ends\b|mm\b|degrees\b)\w+s\b"
)


def _route_assembly(text, facts, target):
    fresh = _starts_new(text)
    components = 0 if fresh else (facts or {}).get("components") or 0
    solids = [] if fresh else (facts or {}).get("solids") or []
    theirs = _their_file(text, facts)
    hinged = _HINGED.search(text) and not theirs and not solids
    steps = []
    if hinged:
        steps.append(_step("docs_read", "a box and lid on a real hinge: knuckles, pin, play, which "
                           "way it opens", {"path": "recipes/hinge-with-pin.md"}))  # fmt: skip
    steps += _new_design_step(facts) if fresh or not solids else []
    if components < 2 and len(solids) > 1:
        steps.append(
            _step("components_from_bodies", "each body becomes a component that " "joints can move")
        )
    elif not components and not solids:  # nothing to join yet: the parts first
        if not theirs:
            steps.append(_step("set_parameter", "the sizes several parts share, all in one call"))
        steps += [
            _step("new_component", "one for each part, then its shape in it (activate goes back to "
                  "one)"),
            _step("create_sketch", "the part's outline"),
            _step("extrude", "the part's body (or revolve, primitive...)"),
        ]  # fmt: skip
        if has(text, "gear*"):
            steps.append(
                _step("gear", "each gear in one call: x, y half the sum of the teeth x module from "
                      "its partner, rotation so that a tooth faces a gap")  # fmt: skip
            )
        if has(text, "box", "boxes", "case", "housing", "enclosure", "container"):
            steps.append(_step("shell", "a box is a solid block, then hollow"))
        equal = _EQUAL.search(text)
        if not theirs:
            steps.append(
                _step("copy_component", "the second of two equal parts: it changes with the first "
                      "(dx may name a parameter)", when=None if equal else "when two are equal")
            )  # fmt: skip
        if material_given(text):
            steps.append(_step("physical_material", "the material the person said"))
    if has(text, *_HOLES):
        there = solids or _their_file(text, facts)
        bigger = there and has(text, "bigger", "larger", "wider", "small", "enlarge", "instead of")
        steps.append(
            _step("press_pull", "a hole's round face changes its size: a negative distance is wider "
                  "(in each part: activate it first)")  # fmt: skip
            if bigger
            else _step("hole", "the holes, in each part")
        )
    in_place = fresh or _their_file(text, facts)  # (a file's parts stand as they were saved)
    if _TURNS_ALONG.search(text):
        steps.append(
            _step("rigid_group", "the parts that turn or move as one, held to each other: then one "
                  "joint moves them all")  # fmt: skip
        )
    steps += [
        _step("ground", "the part that stays still"),
        _step(
            "as_built_joint" if in_place else "joint",
            "how each other part moves (rigid: it stays with the first, as a hinge's pin; revolute, "
            "slider, cylindrical...) and how far (limits: also a parameter's name)"
            + (": the parts are where they belong; joint brings two together" if in_place else ""),
        ),
        _step("drive_joint", "move it to check the motion (interference: also on the way)"),
        _step("interference", "parts that collide"),
    ]
    which = re.search(r"\bone (\w+) (?:stays|stands|is (?:fixed|held)).*\bthe other\b", text)
    return {
        "goal": "an assembly whose parts move together",
        "workspace": "design",
        "steps": steps,
        # ("one leaf stays ... the other turns": of two in a file, which?)
        "asks": [("which", "Which %s stays still, and which one moves?" % which.group(1),
                  "the first one in the file stays")] if which and theirs else [],
        "questions": ["motion"] if components or solids else ["main_sizes", "motion"],
        "avoid": [],
        "size": {"items": components},
    }


def _route_fix(text, facts, target):
    if (target and target.get("kind") == "mesh") or (
        has(text, "mesh", "stl", "triangles", "obj") and (facts or {}).get("meshes")
    ):
        mesh = _target_or(facts, target, "mesh")
        return {
            "goal": "repair the mesh",
            "workspace": "design",
            "tab": "mesh",
            "steps": _mesh_steps(mesh, then="repair"),
            "questions": [],
            "avoid": [],
            "size": {"triangles": (mesh or {}).get("triangles") or 0},
        }
    solid = _target_or(facts, target, "solid")
    return {
        "goal": "fix what is broken",
        "workspace": "design",
        "steps": [
            _step("check_design", "the failed steps with the reason, bad solids, overlaps"),
            _step("get_step", "the failed step's options and what it uses"),
            _step("query_geometry", "pick the faces or edges again where they moved"),
            _step("edit_step", "change it; never delete steps without asking the person"),
            _step("check_design", "ok again"),
        ],
        "questions": [],
        "avoid": [],
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


def _route_inspect(text, facts, target):
    solid = _target_or(facts, target, "solid")
    steps = [_step("inspect_design", "every body's size, volume, faces; the timeline")]
    if has(text, "did i do", "explain*", "how was", "history", "steps?"):
        steps.append(_step("get_timeline", "what was made how, step by step"))
    if has(text, "weigh*", "mass", "heavy", "heavi*", "light*"):
        steps.append(_step("physical_properties", "mass in the body's material"))
    if has(text, "interfer*", "collid*", "collision*", "overlap*", "clash*", "touch*", "hits?", "bump*"):
        steps.append(_step("interference", "the parts that collide"))
    if has(text, "distance", "measure", "angle", "gap", "between", "how far", "clearance",
           "enough (?:space|room)"):  # fmt: skip
        steps.append(_step("measure", "the distance or angle between two picks"))
    if has(text, "mould*", "draft", "undercut*", "wall thickness", "printable", "thin"):
        steps.append(_step("design_advice", "thin or thick walls, missing draft, sharp corners"))
    if has(text, "check", "valid", "broken", "error*", "review"):
        steps.append(_step("check_design", "failed steps, bad solids, overlaps"))
    return {
        "goal": "look at the design and answer with numbers",
        "workspace": "any",
        "steps": steps,
        "questions": [],
        "avoid": [],
        "size": {"faces": (solid or {}).get("faces") or 0},
    }


UNAVAILABLE = (
    (("lathe", "turning", "turned on a lathe"), "MANUFACTURE mills only (no turning): a round "
     "part can still be milled or its drawing made for a lathe."),
    ((".f3d", "f3d file", "fusion file"), "Fusion's .f3d files cannot be opened (a closed "
     "format): export STEP from Fusion and import_file it."),
)  # fmt: skip
# studies asked for: (their words, how a sentence calls them, the type that answers them)
_STUDIES_ASKED = (
    (("drop tests?", "drop simulations?"), "drop", nl.EVENT),
    (("impacts?",), "impact", nl.EVENT),
    (("fatigue",), "fatigue", None),
    (("nonlinear", "non linear"), "nonlinear", nl.NONLINEAR),
    (("cfd", "airflow", "fluid*"), "flow", None),
)


def _no_such_study(text):
    """The sentence about a study asked for that Fission 180 cannot solve, "" when there is none."""
    missing = [name for _w, name, kind in _STUDIES_ASKED if kind is None or not study_kinds.available(kind)]
    asked = [name for words, name, _k in _STUDIES_ASKED if name in missing and has(text, *words)]
    if "drop" in missing and _falls(text):
        asked.append("drop")
    if not asked:
        return ""
    rest = "%s or %s" % (", ".join(missing[:-1]), missing[-1])
    said = "Fission 180's SIMULATION has no %s studies (it has %s)." % (rest, study_kinds.names())
    if {"drop", "impact"} & set(asked):
        said += (
            " A static load worked out by hand (the weight times how hard it is stopped) is only a rough "
            "idea of a fall: say so, and do not call the part safe to drop."
        )
    return said


# (goal id, the words that mean it, the route). Order: the order a job's parts are done in.
def _is_mesh_words(text):
    return has(
        text,
        "mesh*",
        "stl",
        "obj",
        "scan*",
        "triangle*",
        "polygon*",
        "facet*",
        "point cloud",
        "tessellat*",
    )


_SOURCES = r"(?:drawings?|blueprints?|sketch|photos?|photographs?|pictures?|pics?|images?|screenshots?)"
_FROM_SOURCE = re.compile(
    r"(?<![a-z0-9])(?:(?:from|using|like|per|see|follow\w*|match\w*|copy|attached|uploaded|"
    r"here is|here s|this is|these are|based on|according to|i have|i ve got|i got|i took)"
    r"(?: (?:a|an|the|this|that|these|my|our|some|in|on|attached|uploaded)){0,3}(?: [a-z0-9]+){0,1} "
    + _SOURCES
    + r"|"
    + _SOURCES
    + r"(?: (?:i|we|is|that|which|you|below|above|here|attached|uploaded|sent|gave)){1,3})(?![a-z0-9])"
)
_WANTS_A_DRAWING = re.compile(
    r"(?<![a-z0-9])(?:make|create|give|need|want|export|do|get|prepare|produce)"
    r"(?: (?:me|us|a|an|the|2d|technical|dimensioned|shop|nice|good|proper|new|one|pdf)){0,5} "
    + _SOURCES
)


def _from_a_source(text):
    """Whether the person gives a drawing or a picture to model from ("make this from the
    drawing", "here is a photo of a broken knob, make me a new one"), rather than asking for a
    drawing. (Planned as "a drawing of the design" and "fix what is broken" until 2026-12-22.)"""
    return bool(
        _FROM_SOURCE.search(text)
        and not _WANTS_A_DRAWING.search(text)
        and (_describes_a_part(text)
             or has(text, "make*", "model*", "build*", "rebuild*", "create*", "recreate*",
                    "draw it", "i need", "i want", "copy", "design it", "turn*", "please"))
        and not has(text, "pdf", "dxf", "title block", "parts list", "balloon*", "print it out",
                    "decal", "canvas", "appearance", "logo")
        and not (has(text, "engrave*", "emboss*") and not sizes_given(text))
    )


# "what is the distance", "is there enough space": something to look up, not to change
_QUESTION = re.compile(
    r"^ (?:what|which|how (?:big|heavy|much|many|large|long|far|wide|tall|thick)|why|is|are|do|does|did|"
    r"where|has|have)\b(?! (?:i|we) (?:make|change|get|add))"
)
_HOLDS = re.compile(  # "will it hold 15 kg"
    r"(?<![a-z])(?:hold|holds|carry|carries|support|supports|bear|take|lift|hang)\b.{0,30}?"
    r"\d ?(?:kg|kilos?|n|newtons?|lbs?|pounds?|tons?)\b"
)
_MOVES = re.compile(  # "the lid swings open", "let the arm turn around the pin"
    r"(?<![a-z])(?:open(?:s|ing)? and (?:close|shut)\w*|swing(?:s|ing)?|pivot\w*|"
    r"(?:turn|rotate|spin|slide|fold)(?:s|ing)?(?: (?:it|them|freely|smoothly))? (?:around|about|out|in|open|up|down)|"
    r"(?:can|should|must|to|have to) (?:turn|rotate|slide|spin|move|swing)(?! (?:it|this|them)\b))"
    r"(?![a-z])"  # ("so that wet hands can turn it" is a grip, no joint)
)
# "I got this hinge as a STEP file": theirs to bring in, not to model (nor to save as one)
_THEIR_FILE = re.compile(
    r"(?<![a-z])(?:(?:as|from|have|got|downloaded|the|this|my|attached|supplier\w*|shop\w*) "
    r"(?:\w+ ){0,3}?(?:step|stp|iges|igs|sat|3mf|dwg|dxf|obj|stl) (?:file|model)|"
    r"import(?:s|ed|ing)?|bring(?:ing)? in)(?![a-z])"
)
_FOR_SOMEBODY = re.compile(r" (?:so|for) (?:that )?(?:(?:my|the|a|an|our) )?\w+ (?:can|could|to|who|needs?|will)\b.*")
_ORDERED = re.compile(  # "please make it", "I want to fold a box"
    r"(?<![a-z])(?:make|create|design|model|build|draw|fold)(?: me)? (?:it|an?|one|this|two|some)\b"
)
_OF_A_PART = ("strength", "print", "cnc", "drawing", "animation")  # (each needs a part first)
_TO_A_FILE = re.compile(r"^ (?:please )?(?:open|import|load|insert|export|save|show|sketch|undo) ")
_ASKS = re.compile(r"^ (?:is|will|would|does|do|can it|could it|how|what|where|why|which|check) ")
REPEATED = ("check_design", "compare_to_reference", "check_print")  # (before and after)
_READS = REPEATED + ("physical_properties", "render", "interference", "inspect_design")


def _checked_once(route):
    """The route without a check that comes again before anything has changed (a new part to
    print was checked twice in a row: blind round 2)."""
    out = []
    for i, row in enumerate(route):
        if row["tool"] in REPEATED:
            for later in route[i + 1 :]:
                if later["tool"] == row["tool"]:
                    row = None
                if row is None or later["tool"] not in _READS:
                    break
        if row is not None:
            out.append(dict(row, step=len(out) + 1))
    return out


_SAID_BY_A_WISH = ("fix", "edit", "new_part", "plastic", "assembly", "strength", "print")


# a circuit to draw or a board to make; not a case, holder or cut-out for a board that somebody has
_ELECTRONIC = re.compile(
    r"(?<![a-z])(?:schematics?|kicad|gerbers?|net ?list|solder mask|electronics (?:workspace|design)|"
    r"(?:pcb|circuit(?: board)?)s? (?:layouts?|design|traces?|routing|tracks)|"
    r"(?:design|lay out|route|make|create|draw|build|need|want)(?: me)?(?: an?| the| my)?(?: \w+){0,3}? (?:pcbs?|circuits?(?: boards?)?)"
    r"(?! (?:cover|case|box|holder|mount|housing|enclosure|bracket|stand|tray|standoff|clip|rack)s?))(?![a-z])"
)


def _detect(text, facts, target):
    """The goals the request names, in working order: [(goal id, why)]."""
    if _ELECTRONIC.search(text):
        return [("electronics", "a circuit or a circuit board")]
    if _from_a_source(text) and not _is_mesh_words(text):
        return [("new_part", "a part to model from a drawing or a picture")]
    kind = (target or {}).get("kind")
    meshes = (facts or {}).get("meshes") or []
    here = bool((facts or {}).get("solids") or meshes)  # something to change, draw or print
    if _ONLY_FLAT.search(text) and not (here and has(text, "this", "the part", "the body")):
        return [("outline", "only the outline is wanted")]
    question = bool(here and _QUESTION.match(text))
    wants_drawing = bool(_WANTS_A_DRAWING.search(text))
    made_by = _FOR_SOMEBODY.sub(" ", text) if wants_drawing else text  # (they mill it, not you)
    found = []

    def add(goal, why):
        if goal not in [g for g, _w in found]:
            found.append((goal, why))

    mesh_talk = _is_mesh_words(text) or kind == "mesh"
    editable = has(
        text,
        "editable",
        "parametric",
        "timeline",
        "history",
        "rebuild*",
        "reverse engineer*",
        "remodel*",
        "recreate",
        "re create",
        "feature tree",
        "change it later",
        "edit it later",
        "change the sizes",
        "modify it later",
    )
    solid_words = has(
        text,
        "solid",
        "solids",
        "brep",
        "body",
        "step",
        "regular",
        "usable",
        "convert*",
        "turn* it into",
        "turn* this into",
        "real part",
        "cad model",
        "cad part",
        "fillet it",
        "cut it",
    )
    fix = has(
        text,
        "fix*",
        "broken",
        "repair*",
        "error*",
        "fails",
        "failed",
        "failing",
        "not working",
        "red (?:step|mark|feature|thing)s?",
        "warning*",
        "broke",
    ) or bool((facts or {}).get("red") and has(text, "red", "yellow", "wrong"))
    if fix and (not editable or (facts or {}).get("red")):
        add("fix", "repair words")
    # (a design with a mesh in it: "make this a solid" is about the mesh, even unnamed)
    if (
        (mesh_talk or (meshes and solid_words and kind not in ("solid", "component")))
        and (solid_words or kind == "mesh" and not editable)
        and not has(text, "print*", "export*")
        and not fix
    ):
        add("mesh_to_solid", "a mesh and a solid")
    named = everyday.names_a_thing(text) and not _refers_to_design(text)
    fresh = (_starts_new(text) or named and not _a_feature(text)) and kind is None
    if (fresh and not mesh_talk) or (fix and found):
        pass  # ("a parametric bracket" is a new one, also with another design open)
    elif editable and (
        mesh_talk
        or kind in ("mesh", "solid")
        or meshes
        or (facts or {}).get("solids")
        or (facts or {}).get("rebuild")
    ):
        add("editable", "editable / timeline words")
    elif editable and has(text, "parameter*"):
        add("editable", "parameter words")
    strength = has(
        text,
        "strong*",
        "strength",
        "stress*",
        "break*",
        "crack*",
        "load*",
        "force*",
        "deflect*",
        "safety factor",
        "fea",
        "fem",
        "static stress",
        "simulat*",
        "survive",
        "withstand",
        "hold* up",
        "carry",
        "how much weight",
        "bend under",
        "will it fail",
        "fail under",
    ) or bool(_HOLDS.search(text))
    if strength and not has(
        text,
        "load the file",
        "load a file",
        "load design",
        "motion",
        "mechanism",
        "joint*",
        "animation",
    ):
        add("strength", "load / stress words")
    elif study_type(text):
        add("strength", "words of a %s study" % study_type(text).replace("_", " "))
    if has(
        made_by,
        "cnc",
        "mill",
        "milled",
        "milling",
        "machining",
        "machined",
        "toolpath*",
        "gcode",
        "cam",
        "router",
        "end mill*",
        "post process*",
        "nc program",
        "3 axis",
    ):
        add("cnc", "machining words")
    if has(
        text,
        "laser*",
        "waterjet",
        "plasma",
        "sheet metal",
        "press brake",
        "flat pattern",
        "unfold*",
        "bent sheet",
        "bend line*",
        "folded",
        "brake form*",
        "gauge",
    ) or (target and target.get("sheet_metal")) or _bent_from_sheet(text) or (
        any(s.get("sheet_metal") for s in (facts or {}).get("solids") or [])
        and has(text, "blank", "before (?:bending|folding)", "fold lines?", "unbent", "dxf")
    ):
        add("sheet", "sheet metal / cutting words")
    # (hunt of 2026-12-21: "a phone stand with a lip at the front" got the moulded part's route:
    # a word that other parts have too counts only together with another one)
    weak = (("plastic",), ("boss", "bosses"), ("lip",), ("enclosure", "housing"))
    if (
        has(
            text,
            "injection",
            "moulded",
            "moulding",
            "molded",
            "molding",
            "plastic part",
            "mould",
            "snap fit*",
            "snap hook*",
            "draft angle",
        )
        or sum(1 for words in weak if has(text, *words)) > 1
    ) and not question:
        add("plastic", "moulding words")
    drawing_words = has(
        text,
        "drawing",
        "drawings",
        "blueprint*",
        "technical drawing",
        "2d",
        "dimensioned",
        "title block",
        "orthographic",
        "shop drawing",
        "pdf",
        "parts list",
        "balloon*",
        "plans (?:for|of) (?:this|the|my|it)",
    )
    print_words = has(
        text, "3d print*", "printer", "printable", "slicer", "fdm", "sla", "resin print*", "3mf"
    ) or (
        has(made_by, "print*")
        and not drawing_words
        and not has(text, "print out", "printout", "paper", "fingerprint*")
    )
    if print_words and not question and not (drawing_words and not has(made_by, "3d print*")):
        add("print", "3D printing words")
    if drawing_words:
        add("drawing", "drawing words")
    if has(
        text,
        "animat*",
        "video",
        "storyboard",
        "explode*",
        "exploded",
        "assembly " "instructions",
        "how it goes together",
        "mp4",
        "movie",
    ) and not (has(text, "exploded*") and drawing_words and not has(text, "video", "animat*")):
        add("animation", "animation words")
    moves = has(
        text,
        "assembl*",
        "joint*",
        "hinge*",
        "mechanism",
        "linkage",
        "slider",
        "mate",
        "move together",
        "moves together",
        "rotate together",
        "turn together",
        "turns together",
        "components",
        "linkages",
        "toggle clamp",
        "gripper*",
        "gearbox*",
        "gear box*",
        "gear reduction",
        "gear train*",
        "drawer slide*",
        "scissor lift*",
        "desk lamp arm",
        "lamp arm",
    ) or _MOVES.search(text)
    if moves and not question and not has(text, "assembly instructions"):
        add("assembly", "assembly words")
    looking = has(
        text,
        "how big",
        "how heavy",
        "how much",
        "weigh*",
        "mass",
        "volume",
        "measure*",
        "what is this",
        "describe",
        "review",
        "interfer*",
        "collid*",
        "overlap*",
        "check",
        "dimensions of",
        "size of",
    )
    # (with nothing here, "make it ... when I look up a size later" is a part to make)
    asked_for = facts is not None and not here and (fresh or _describes_a_part(text))
    if (looking or question) and not found and not (asked_for and _ORDERED.search(text)):
        add("inspect", "questions about the design")
    if not found and not fresh and (facts or {}).get("solids") and _edits(text):
        add("edit", "changes of what is there")
    # "I will print it on my 3D printer", with nothing here to print: the part comes first
    if (
        found
        and not here
        and facts is not None
        and not facts.get("rebuild")
        and all(goal in _OF_A_PART for goal, _why in found)
        and (fresh or _describes_a_part(text))
        and kind is None
    ):
        found.insert(0, ("new_part", "nothing here yet: the part first"))
    new_part = has(
        text, "make", "create", "design", "model", "build", "draw", "i need", "i want", "new"
    )
    if (
        not found
        and (new_part or fresh)
        and (
            fresh
            or not (facts or {}).get("design")
            or not ((facts or {}).get("solids") or meshes)
            or has(text, "new (?:part|design|one|body|component)", "an? new", "another", "from scratch")
            or (sizes_given(text) and not _refers_to_design(text) and not _a_feature(text))
        )
    ):
        add("new_part", "a part to model")
    elif (
        not found
        and not ((facts or {}).get("solids") or meshes)
        and _describes_a_part(text)
    ):
        add("new_part", "a part described, and nothing here to change")
    elif not found and not looking and everyday.thing(text) and kind is None:
        if not ((facts or {}).get("solids") or meshes) and not _TO_A_FILE.match(text):
            add("new_part", "a thing to make, and nothing is open")
    # a wish in everyday words says more than a CAD word in it ("stronger", "print", "open")
    if (facts or {}).get("solids") and kind != "mesh" and not mesh_talk and not _ASKS.match(text):
        wish = everyday.change(text)
        if wish is not None and (not fresh or wish[0] == "second_gear"):
            found = [("wish", wish[0])] + [f for f in found if f[0] not in _SAID_BY_A_WISH]
    if facts is not None and not here:  # the parts first, then what is made of them
        found.sort(key=lambda row: row[0] in _OF_A_PART)
    return found


# -- what the newer tools do, beside the part itself ----------------------------------------------
_BY_CODE = re.compile(
    r"(?<![a-z])(?:by|as|in|with|from|through|using) (?:a |an |some |its )?(?!qr|bar|colou?r|zip|g )(?:\w+ )?"
    r"(?:code|program|script|formulas?|equation)(?![a-z])|(?<![a-z])(?:parametric|openscad) (?:code|script)"
)
_MANY = r"(?:two|three|four|five|six|seven|eight|nine|ten|several|\d+)"
_VARIANTS = re.compile(
    r"(?<![a-z])(?:configurations?|variants?|"
    r"(?:in|as) " + _MANY + r" (?:\w+ )?(?:sizes|lengths|widths|heights|diameters|thicknesses|colou?rs)|"
    + _MANY + r" (?:\w+ )?versions|small medium and large|s m (?:and )?l|"
    r"with (?:\d+ ?,? ){2,}(?:and |or )\d+ (?!mm|cm|x\b|in\b|deg)[a-z]+s)(?![a-z])"
)
_LATTICE = ("lattice*", "gyroid*", "schwarz", "honeycomb (?:inside|infill|core)", "octet", "infill")
_PHOTO = re.compile(
    r"(?<![a-z])(?:photoreal\w*|realistic render\w*|ray trac\w*|render workspace|rendering of|"
    r"render(?:ed)? (?:picture|image|photo)|(?:picture|image) (?:like|as) a photo|product (?:photo|picture|shot)|"
    r"(?:nice|good|beautiful|pretty|real) (?:photo|picture|image|render\w*)|(?:photo|picture|image) of it)(?![a-z])"
)
_GENERATIVE = ("generative*", "organic (?:shape|bracket|part|looking)", "(?:grow|grown|evolve) (?:a |the )?(?:shape|part|bracket)")
# a drawing, a STEP and most studies need the solid part, so the lattice comes after them
_IN_TURN = ("coded", "variants", "generative", "cnc", "strength", "drawing", "files", "animation", "lattice", "print", "picture")


def _beside(found, text, facts):
    """The goals of `found` with those a request names beside its part: made by a program, in several
    sizes, filled with a lattice, a photo of it, no buckling. (Planned as if nobody had said it: "a drone arm with a
    gyroid inside, in three lengths" came out as a sketch, an extrude and a drawing, 2026-12-23.)"""
    names = [g[0] for g in found]
    more = []
    if _BY_CODE.search(text) and "fix" not in names:
        more.append(("coded", "words for a part by a program"))
    if _VARIANTS.search(text):
        more.append(("variants", "words for variants of one design"))
    if has(text, *_LATTICE):
        more.append(("lattice", "lattice words"))
        if "print" not in names and has(text, "3mf", "printer", "3d print*"):
            more.append(("print", "3D printing words"))
    if _generative_ready() and has(text, *_GENERATIVE):
        found = [g for g in found if g[0] not in ("strength", "print", "cnc")]  # (part of the study itself)
        more.append(("generative", "generative design words"))
    if _PHOTO.search(text) and not _FROM_SOURCE.search(text):
        more.append(("picture", "words for a photo-like picture"))
    if study_type(text) == "buckling" and "strength" not in names:
        more.append(("strength", "it must not buckle"))
    if not more:
        return found
    if ("coded", "words for a part by a program") in more:
        found = [g for g in found if g[0] != "new_part"]  # (the program is the part)
    rank = {goal: i + 1 for i, goal in enumerate(_IN_TURN)}
    return sorted(found + more, key=lambda g: rank.get(g[0], 0))


def _route_coded(text, facts, target):
    part = not _HAS_A_PART(facts) and not has(text, "enclosure", "box", "case", "housing", "cover", "lid")
    steps = _new_design_step(facts) if part else []
    steps += [
        _step("get_help", "the program's language, once, before the first program", {"topic": "code"}),
        _step("code_part", "the program; param(...) for each value that changes later" + (
            "" if part else "; operation cut or join puts it into the part"), None if part else {"operation": "cut"}),
        _step("check_design", "valid solids, no failed step"),
    ]
    return {
        "goal": "a part made by a short program" if part else "the pattern made by a short program",
        "workspace": "design",
        "steps": steps,
        "questions": [],
        "avoid": ["A program for the whole of an ordinary part: sketches are easier to change. Code is for rules: "
                  "rows, rings, formulas."],
        "notes": ["Another number for a program's param: code_part with step and values (no new program)."],
    }


def _HAS_A_PART(facts):
    return bool((facts or {}).get("solids"))


def _route_variants(text, facts, target):
    return {
        "goal": "variants of one design (configurations)",
        "workspace": "design",
        "steps": [
            _step("edit_configurations", "the table in one call: the design as it is becomes the first variant, called "
                  "name; columns are what differs (a parameter, a step's size, suppress...)",
                  {"action": "create", "columns": [{"kind": "parameter", "target": "length"}]}),
            _step("edit_configurations", "each other variant with its values (several in one run_steps)",
                  {"action": "add"}),
            _step("export_configurations", "a file of every variant in one call", when="when files are wanted"),
        ],
        "questions": [],
        "avoid": ["A design for each size: one design with a table changes in one place."],
        "notes": ["Check each variant once: edit_configurations activate, then what its answer says."],
    }


def _route_lattice(text, facts, target):
    return {
        "goal": "a lattice inside the part (Volumetric Lattice)",
        "workspace": "design",
        "steps": [
            _step("lattice", "after every fillet and hole; solidity in percent or thickness, a skin of 0.8 to 1.6 mm"
                  + (", open_faces to look into it" if has(text, "look into", "see (?:into|inside)*", "open") else "")),
        ],
        "questions": [],
        "avoid": ["convert_mesh of a lattice: thousands of faces."],
        "notes": [
            "The lattice comes last: it makes a mesh body, and a drawing and a STEP file need the solid part. Do "
            "those first, or suppress_step the lattice for them. In a design with configurations: a "
            "column of kind suppress for the lattice and one variant without it, for the drawing and the STEP.",
            "A static_stress study takes the part with its lattice as a softer solid (a skin on all faces, one "
            "solidity): how far it moves, to about 15 %, but not whether the lattice's own walls hold. The "
            "other study types need the solid part: suppress_step the lattice.",
        ],
    }


def _route_generative(text, facts, target):
    return {
        "goal": "a light part grown between the places it is held and loaded (GENERATIVE DESIGN)",
        "workspace": "generative",
        "steps": [
            _step("extrude", "what must be there as separate bodies: a boss round each bolt or pin (operation new_body), and "
                  "bodies for the room that must stay free"),
            _step("generative_study", "keep, avoid, ways of making, materials, safety factor"),
            _step("add_constraint", "the bolt holes: fixed or pin, with study"),
            _step("add_load", "the force on the loaded boss, with study; load_case for each load of its own"),
            _step("generate_outcomes", "minutes; detail draft first", {"check": True}),
            _step("list_outcomes", "compare: mass, safety factor, how it is made"),
            _step("make_outcome", "the chosen one as a solid or a form", {"as": "solid"}),
        ],
        "questions": ["What holds it, what pushes on it and how hard, what must it stay clear of, and how will it be made?"],
        "avoid": ["Drawing the part between the bosses first: the study finds it. start is only for a shape it must stay inside of."],
    }


def _route_picture(text, facts, target):
    return {
        "goal": "a picture like a photo (RENDER workspace)",
        "workspace": "render",
        "steps": [
            _step("appearance", "what each body is made of to the eye", when="when the material's own look is not enough"),
            _step("scene_settings", "light, background, floor", when="when the studio light is not what is wanted"),
            _step("render_picture", "the picture file; draft first, to see whether the view is right", {"quality": "draft"}),
        ],
        "questions": [],
        "avoid": [],
    }


def _route_electronics(text, facts, target):
    """A circuit: drawn, laid out, checked, written for the maker, put into the 3D design."""
    order = has(text, "gerber*", "order", "manufactur*", "jlc*", "pcbway", "make it", "made", "production")
    in_3d = has(text, "enclosure", "case", "housing", "3d", "fits?", "box")
    steps = [_step("docs_read", "a whole small board, call by call", {"path": "recipes/first-circuit-board.md"})]
    if has(text, "kicad"):
        steps.append(_step("electronics_design", "the KiCad project comes in", {"action": "open"}))
    else:
        steps.append(_step("electronics_design", "an empty schematic and board", {"action": "new"}))
    steps += [
        _step("electronics_library", "the names of the parts (and their pins); make what is not there from its data sheet"),
        _step("electronics_schematic", "every part with its nets in one call: places and wires come by themselves"),
        _step("electronics_picture", "look at it", {"view": "schematic"}),
        _step("electronics_check", "the circuit's rules first", {"which": "erc"}),
        _step("electronics_board", "outline, arrange, a ground pour, tracks: one call; then place what should stand elsewhere"),
        _step("electronics_picture", "look at the board", {"view": "board"}),
        _step("electronics_check", "nothing open, no error"),
    ]
    if in_3d:
        steps.append(_step("electronics_to_design", "the board in the 3D design, for its case"))
    steps.append(_step("electronics_export", "the files for the board maker", when=None if order else "when it is to be ordered"))
    return {
        "goal": "a circuit and its board (ELECTRONICS workspace)",
        "workspace": "electronics",
        "steps": steps,
        "questions": [],
        "asks": [("supply", "What feeds it, and how many volts?", "5 V on a 2-pin connector")]
        if not re.search(r"\d ?v(?:olts?)?\b|usb|batter|lipo", text) and not has(text, "kicad") else [],
        "avoid": ["Values and pins from memory: a chip's pins and its footprint come from its data sheet."],
        "size": {},
    }


def _handed_over(found, text, facts):
    """The goals of a request for papers and files: no goal that would build something."""
    if not _hands_over(text, facts):
        return found
    if [g[0] for g in found] == ["sheet"] and not has(text, "supplier*", "vendor", "parts list",
                                                      "bill of materials", "bom"):  # fmt: skip
        return found  # (the cutter's file alone: _route_sheet, which names the short way too)
    kept = [g for g in found if g[0] in ("print", "drawing", "animation", "cnc", "strength")]
    lists = has(text, "parts list", "bill of materials", "bom")
    if lists and not has(text, "drawing", "drawings", "pdf", "dimension*", "views"):
        kept = [g for g in kept if g[0] != "drawing"]
    # (a file for the printer alone, a drawing for the shop alone: their own routes do)
    more = lists or has(text, "laser*", "waterjet", "plasma", "dxf", "supplier*", "vendor",
                        "manufacturer", "step file")  # fmt: skip
    if more or not kept:
        kept.append(("files", "words for files of what is there"))
    return kept


_ROUTES = {
    "fix": _route_fix,
    "mesh_to_solid": _route_mesh_to_solid,
    "editable": _route_editable,
    "edit": _route_edit,
    "outline": _route_outline,
    "wish": _route_wish,
    "new_part": _route_new_part,
    "plastic": _route_plastic,
    "sheet": _route_sheet,
    "assembly": _route_assembly,
    "strength": _route_strength,
    "generative": _route_generative,
    "print": _route_print,
    "cnc": _route_cnc,
    "drawing": _route_drawing,
    "files": _route_files,
    "animation": _route_animation,
    "inspect": _route_inspect,
    "coded": _route_coded,
    "variants": _route_variants,
    "lattice": _route_lattice,
    "picture": _route_picture,
    "electronics": _route_electronics,
}
ORDER = tuple(_ROUTES)
GOAL_IDS = ORDER + ("single",)


# -- the plan ---------------------------------------------------------------------------------
def _fit_args(tool, args, tools):
    """Only the argument keys the tool's schema has (hints never carry a key it refuses)."""
    if not args:
        return None
    if not tools or tool not in tools:
        return dict(args)
    props = (tools[tool].get("input_schema") or {}).get("properties")
    if props is None:
        return dict(args)
    kept = {}
    for key, value in args.items():
        if key not in props or value is None:
            continue
        allowed = props[key].get("enum") if isinstance(props[key], dict) else None
        if allowed is not None and value not in allowed:
            continue
        kept[key] = value
    return kept or None


def _sizes(facts, target):
    """faces / triangles of what the request is about (else the design's biggest)."""
    faces = triangles = 0
    if target:
        faces = target.get("faces") or 0
        triangles = target.get("triangles") or 0
    if not faces:
        faces = max([s.get("faces") or 0 for s in (facts or {}).get("solids") or []] or [0])
    if not triangles:
        triangles = max([m.get("triangles") or 0 for m in (facts or {}).get("meshes") or []] or [0])
    return faces, triangles


INCH_NOTE = (
    "The sizes are in inches, and a plain number in any tool call is millimetres: give each one "
    'as a text with its unit ("3 in", "1/4 in", also inside a rect or circle), or times 25.4.'
)


def in_inches(request):
    """Whether the request gives sizes in inches: 3 in, 1/4", 2 x 3 inches, "everything in
    inches: 4 long"."""
    return bool(
        re.search(
            r"\binches\b|\d *-? *(?:inch(?:es)?\b|\"|in\b(?=\.? *(?:$|[,;.)x]|by\b|and\b|with\b|thick|wide|long|"
            r"tall|high|deep|across|diameter|dia\b|radius|round|square|hole|bore|plate)))",
            str(request or "").lower(),
        )
    )


def red_words(facts):
    """ "1 step is red: Fillet1 (its edges are gone)..." or None."""
    red = (facts or {}).get("red") or []
    if not red:
        return None
    names = ", ".join(r.get("name") or r.get("id") or "?" for r in red[:4])
    return (
        "%d step%s red (%s): what comes after shows its last good shape, not the present one. "
        "Repair that first (get_step says why)."
        % (len(red), " is" if len(red) == 1 else "s are", names)
    )


def plan(request, facts=None, target=None, tools=None):
    """The approach for a request (module docstring). Never raises for odd input."""
    facts = dict(facts or {}, inches=in_inches(request))
    text = normalise(request)
    goals = _beside(_handed_over(_detect(text, facts, target), text, facts), text, facts)
    parts = []
    notes = []
    for goal, _why in goals:
        part = _ROUTES[goal](text, facts, target)
        if part is not None:
            part["id"] = goal
            parts.append(part)
    if parts and _their_file(text, facts):
        _file_first(parts[0]["steps"])
    if not parts:
        single = _route_single(text, facts, target, tools)
        if single is not None:
            single["id"] = "single"
            parts.append(single)
    if not parts:
        part = _route_inspect(text, facts, target)
        part["id"] = "inspect"
        part["goal"] = "look first, then ask what the person wants"
        notes.append(
            "The request does not name a job these rules know: look at the design "
            "(inspect_design), find tools by goal (list_tools with goal), and ask the person."
        )
        parts.append(part)
    unsure = not goals and parts[0]["id"] == "inspect"
    wish = next((p["wish"] for p in parts if p.get("wish")), "")
    if wish or any(p["id"] in _BUILDS + ("single",) for p in parts):
        notes += everyday.know(text, wish)
    not_here = [sentence for words, sentence in UNAVAILABLE if has(text, *words)]
    if not _generative_ready() and has(text, *_GENERATIVE):
        not_here.append("GENERATIVE DESIGN is not switched on yet: make the part with the ordinary tools and check it with a Static Stress study.")
    not_here += [_no_such_study(text)] if _no_such_study(text) else []
    notes += not_here
    # the route: every part's steps in order, a tool repeated only where a part needs it again
    route, seen = [], set()
    missing = []
    faces, triangles = _sizes(facts, target)
    for part in parts:
        size = part.get("size") or {}
        p_faces = size.get("faces") or faces
        p_tri = size.get("triangles") or (
            triangles if part["id"] in ("mesh_to_solid", "fix", "editable", "print") else 0
        )
        for step in part["steps"]:
            tool = step["tool"]
            if tools is not None and tool not in tools and step.get("alt"):
                step = dict(step, tool=step["alt"][0], args=step["alt"][1])
                tool = step["tool"]
            if tools is not None and tool not in tools:
                missing.append(tool)
                continue
            key = (tool, repr(sorted((step.get("args") or {}).items())))
            if key in seen and tool not in REPEATED:
                continue
            seen.add(key)
            row = {"step": len(route) + 1, "tool": tool, "why": step["why"]}
            args = _fit_args(tool, step.get("args"), tools)
            if args:
                row["args"] = args
            if step.get("when"):
                row["when"] = step["when"]
            where = (tools or {}).get(tool, {}).get("ribbon")
            if where:
                row["where"] = where
            row["seconds"] = round(estimate(tool, p_faces, p_tri, size.get("items") or 0), 1)
            row["for"] = part["id"]
            route.append(row)
    route = _checked_once(route)
    if missing:
        unique = []
        for name in missing:
            if name not in unique:
                unique.append(name)
        notes.append(
            "Not in this Fission 180's tools (left out of the route): %s. The person can use "
            "the ribbon command instead; tell them which." % ", ".join(unique)
        )
    questions = _questions(parts, text, facts)
    cost = _cost(route)
    avoid = []
    for part in parts:
        for line in part.get("avoid") or []:
            if line not in avoid:
                avoid.append(line)
    if faces >= 1500:
        avoid.append(
            "This part has %s faces: every inspect / check / compare call takes seconds. "
            "Read what each answer says instead of checking after every small step; "
            "query_geometry with a count, not all faces." % "{:,}".format(faces)
        )
    if in_inches(request):
        notes.append(INCH_NOTE)
    if red_words(facts):
        notes.insert(0, red_words(facts))
    for part in parts:
        for line in part.get("notes") or []:
            if line not in notes:
                notes.append(line)
    workspaces = []
    for part in parts:
        ws = part.get("workspace")
        if ws and ws != "any" and ws not in workspaces:
            workspaces.append(ws)
    if "run_steps" in (tools or {}) and any(p["id"] in _BUILDS for p in parts):
        notes.insert(0, TOGETHER)
        if "save" in (tools or {}):
            notes.append(AT_THE_END)
    single = len(parts) == 1 and parts[0].get("single")
    if facts.get("design") is False and parts[0]["id"] in _NEEDS_A_DESIGN and "open_design" in (tools or {}):
        notes.insert(0, NOT_OPEN)
    result = {
        "request": str(request or ""),
        "goals": [{"id": p["id"], "goal": p["goal"]} for p in parts],
        "workspaces": [
            {"workspace": w, "title": WORKSPACE_TITLES.get(w, w.upper()), "tab": _tab_of(parts, w)}
            for w in workspaces
        ],
        "route": route,
        "ask_first": questions,
        "cost": cost,
        "avoid": avoid,
        "notes": notes,
        **({"not_here": not_here} if not_here else {}),
        **({"unsure": True} if unsure else {}),
    }
    if single:
        result["single_step"] = True
    if len(parts) == 1 and parts[0].get("also"):
        result["also_consider"] = parts[0]["also"]
    if target:
        result["about"] = {
            k: target[k]
            for k in ("id", "label", "kind", "faces", "triangles", "closed")
            if k in target
        }
    first = _first(route, lambda r: not r.get("when")) or _first(route)
    if first is not None:
        result["next"] = {"tool": first["tool"], "args": dict(first.get("args") or {})}
    return result


_NEEDS_A_DESIGN = ("fix", "mesh_to_solid", "editable", "edit", "single", "print", "cnc", "drawing",
                   "animation", "inspect", "strength")  # fmt: skip
NOT_OPEN = "No design is open: open_design (or import_file) first, if this is about a file."
_BUILDS = ("new_part", "coded", "outline", "plastic", "sheet", "assembly", "edit", "wish")
TOGETHER = (
    "Send the steps you already know together: run_steps takes several tool calls in one call "
    "(one answer, one Undo; it says which step failed)."
)

AT_THE_END = (
    "At the end: check_design, render to see it as the person does, then save (a full path: ask "
    "where) or say that it is not saved yet."
)
# what a route's steps need beside the tools it names, by what it does
_ALSO_LOAD = ("run_steps", "query_geometry", "check_design", "render", "save")
_ONE_WORD = ("activate", "render", "save", "chamfer", "fillet", "shell")


def tools_to_load(result, known):
    """The tools an app has to load for a plan (its route, those its sentences name and those
    every such route needs): four readers of blind round 3 searched again for run_steps, activate,
    set_parameter or check_design. known: every tool's name."""
    route = [r["tool"] for r in result.get("route") or []]
    if len(route) < 2:
        return route
    said = " ".join(
        [str(r.get(k) or "") for r in result["route"] for k in ("why", "when")]
        + [str(n) for n in result.get("notes") or []]
    )
    names = [w for w in re.findall(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", said)
             if "_" in w or w in _ONE_WORD]  # fmt: skip
    beside = _ALSO_LOAD if any(t in _MODELS for t in route) else ()
    return [n for n in dict.fromkeys(route + names + list(beside)) if n in known]


_MODELS = ("create_sketch", "extrude", "revolve", "flange", "new_component", "import_file", "primitive")


def brief(result):
    """The plan as an answer carries it: without what the caller sent, what plan_text says
    before it, and rows that say nothing (each cost the agent characters in every call)."""
    out = {k: v for k, v in result.items() if k not in ("request", "unsure") and v not in ([], None)}
    goals = len(result.get("goals") or [])
    rows = []
    for row in result.get("route") or []:
        keep = ("step", "tool", "why", "args", "when") + (("for",) if goals > 1 else ())
        rows.append({k: row[k] for k in keep if k in row})
    if rows:
        out["route"] = rows
    cost = {k: v for k, v in (result.get("cost") or {}).items() if k in ("about", "slow_steps") and v}
    if cost:
        out["cost"] = cost
    return out


def _tab_of(parts, workspace):
    for part in parts:
        if part.get("workspace") == workspace and part.get("tab"):
            return part["tab"]
    return None


def _questions(parts, text, facts):
    """The questions the parts need that the request and the design leave open, in the parts'
    order, at most MAX_QUESTIONS; the design's units are a fact, never a question."""
    wanted = []
    for part in parts:
        for qid in part.get("questions") or []:
            if qid not in wanted:
                wanted.append(qid)
    out = [
        {"id": qid, "question": question, "default": default}
        for part in parts
        for qid, question, default in part.get("asks") or []
    ]
    for qid in wanted:
        if qid not in QUESTIONS or _answered(qid, text, facts):
            continue
        if qid == "material" and "purpose" in wanted and not _answered("purpose", text, facts):
            continue  # (asked with how it is made)
        question, default = QUESTIONS[qid]
        if qid == "units" and (facts or {}).get("units"):
            continue
        for part in parts:
            if qid in (part.get("defaults") or {}):
                default = part["defaults"][qid]
                break
        row = {"id": qid, "question": question}
        if default is not None:
            row["default"] = default
        out.append(row)
        if len(out) >= MAX_QUESTIONS:
            break
    return out


def _cost(route):
    total = sum(r["seconds"] for r in route if not r.get("when"))
    slow = [
        {"tool": r["tool"], "seconds": r["seconds"], "about": seconds_text(r["seconds"])}
        for r in route
        if r["seconds"] >= SLOW
    ]
    out = {"seconds": round(total, 1), "about": seconds_text(total), "slow_steps": slow}
    longest = max([r["seconds"] for r in route] or [0])
    if total >= 60 or longest >= 30:
        out["say_first"] = (
            "Tell the person before you start: this takes %s, and Fission 180's window does "
            "not respond while each long step runs%s."
            % (
                seconds_text(total),
                (
                    " (the longest, %s, %s)"
                    % (max(route, key=lambda r: r["seconds"])["tool"], seconds_text(longest))
                    if longest >= 30
                    else ""
                ),
            )
        )
    return out


def plan_text(result):
    """The answer's sentence before its JSON: the goals, the route, the questions, the cost."""
    goals = "; ".join(g["goal"] for g in result.get("goals") or [])
    about = result.get("about") or {}
    what = ""
    if about:
        bits = []
        if about.get("triangles"):
            bits.append("%s triangles" % "{:,}".format(about["triangles"]))
        if about.get("faces"):
            bits.append("%s faces" % "{:,}".format(about["faces"]))
        what = " (%s '%s'%s)" % (
            about.get("kind", "item"),
            about.get("label") or about.get("id"),
            (": " + ", ".join(bits)) if bits else "",
        )
    tools = []
    for row in result.get("route") or []:
        name = row["tool"]
        if row.get("when"):
            name += " (if needed)"
        tools.append(name)
    lines = ["Plan: %s%s." % (goals or "look at the design", what)]
    notes = result.get("notes") or []
    lines += [n for n in notes if n == NOT_OPEN or " red (" in n]  # (facts, before the advice)
    if result.get("not_here"):  # (before: only among the notes, after the whole route)
        lines.append("Say this to the person first: %s" % " ".join(result["not_here"]))
    if result.get("single_step"):
        lines.append(
            "A single step: just call %s (no plan needed)."
            % ((result.get("next") or {}).get("tool") or "the tool")
        )
    elif tools:
        lines.append("Route: %s; %s in all." % (" -> ".join(tools), result["cost"]["about"]))
        lines.append(
            "(Guessed from the request's words: where it does not fit them, follow the request.)"
        )
    if not result.get("single_step") and result.get("also_consider"):
        lines.append("Tools whose words fit: %s." % ", ".join(result["also_consider"]))
    asks = result.get("ask_first") or []
    if asks:
        lines.append(
            "Not said yet: ask the person in one message, or take the default and say so "
            "(%d question%s): %s"
            % (
                len(asks),
                "" if len(asks) == 1 else "s",
                " ".join("(%d) %s" % (i + 1, q["question"]) for i, q in enumerate(asks)),
            )
        )
    elif result.get("unsure"):
        lines.append("Ask what is meant when the design does not tell.")
    else:
        lines.append(
            "None of the usual questions is open; for a size or place the request leaves open, "
            "choose and say what you chose."
        )
    if result["cost"].get("say_first"):
        lines.append(result["cost"]["say_first"])
    nxt = result.get("next")
    if nxt:  # (no braces in the sentence: the JSON after it starts at the first one)
        lines.append(
            "Next: %s%s." % (nxt["tool"], " (its arguments: next.args)" if nxt.get("args") else "")
        )
    return "\n".join(lines)


# -- guard rails: the same small step again and again ---------------------------------------------
SMALL_STEPS = frozenset(
    (
        "create_sketch", "add_to_sketch", "create_curve_sketch", "extrude", "press_pull", "hole",
        "primitive", "revolve", "fillet", "chamfer", "sketch_polygon", "sketch_text", "emboss",
        "split_face", "delete_face", "move_copy", "combine", "rib", "web", "draft",
    )
)  # fmt: skip
REPEAT_RUN = 8  # changes in a row made of at most two kinds of the same small step
HEAVY_POINTS = 150  # one sketch with this many points or shapes: maybe a traced mesh


def _shape_kinds(args):
    kinds = []
    for item in (args or {}).get("geometry") or (args or {}).get("curves") or []:
        if isinstance(item, dict):
            kinds.append(",".join(sorted(k for k in item if k != "name")))
    return tuple(sorted(set(kinds)))


def _points_in(args):
    count = 0
    for item in (args or {}).get("geometry") or (args or {}).get("curves") or []:
        if not isinstance(item, dict):
            continue
        count += 1
        for key in ("polyline", "spline_loop", "points", "spline"):
            value = item.get(key)
            if isinstance(value, list):
                count += len(value)
        if isinstance(item.get("segments"), list):
            count += len(item["segments"])
    return count


def signature(tool, args):
    """What makes two calls 'the same step again': the tool, its argument names, the kinds of
    shapes it draws and its operation."""
    a = args if isinstance(args, dict) else {}
    return (tool, tuple(sorted(a)), _shape_kinds(a), str(a.get("operation", "")))


class RepeatWatch:
    """Watches the changing calls of one AI session (the MCP server, a chat). note() returns a
    sentence to add to a call's answer when the AI is making the same small step again and
    again (one sketch and one extrude per copy, the facet-copying pattern) or draws one sketch
    of hundreds of points; "" otherwise. Pure: no clock, no FreeCAD."""

    def __init__(self, run=REPEAT_RUN, heavy=HEAVY_POINTS):
        self.run = run
        self.heavy = heavy
        self.recent = []  # signatures of the latest successful changing calls
        self.since_note = None  # calls since the last note (None: never noted)

    def note(self, tool, args, changes, ok):
        if not ok or not changes:
            return ""
        sig = signature(tool, args)
        self.recent.append(sig)
        del self.recent[: -self.run * 2]
        if self.since_note is not None:
            self.since_note += 1
        points = (
            _points_in(args)
            if tool in ("create_sketch", "add_to_sketch", "create_curve_sketch")
            else 0
        )
        if points >= self.heavy:
            return (
                "\nNote: this sketch has %d points and shapes. If it traces a mesh or another "
                "part facet by facet, stop: convert_mesh makes a mesh a solid in one call, and "
                "plan_approach gives the cheapest route." % points
            )
        last = self.recent[-self.run :]
        if len(last) < self.run or any(s[0] not in SMALL_STEPS for s in last):
            return ""
        if len(set(last)) > 2:
            return ""
        if self.since_note is not None and self.since_note < 2 * self.run:  # (not too often)
            return ""
        self.since_note = 0
        kinds = []
        for s in last:
            if s[0] not in kinds:
                kinds.append(s[0])
        return (
            "\nNote: the last %d changes were the same small step again and again (%s). "
            "Faster, and easier to change later: draw every shape in one create_sketch and "
            "make them in one call, or make one and repeat it with rectangular_pattern / "
            "circular_pattern / pattern_on_path. If you are copying a mesh facet by facet, "
            "stop: convert_mesh makes the solid in one call (plan_approach gives the route)."
            % (self.run, " + ".join(kinds))
        )


# -- the questions as a form an AI app shows (MCP elicitation) ------------------------------------
MAX_FORM_QUESTIONS = 8


def form_schema(questions):
    """The MCP elicitation requestedSchema for ask_person's questions: a flat object of text
    fields (an enum where choices are given), each with its default."""
    props = {}
    order = []
    for i, q in enumerate(questions[:MAX_FORM_QUESTIONS]):
        key = _field_key(q, i, props)
        field = {"type": "string", "title": str(q.get("question", ""))[:300]}
        choices = [str(c) for c in q.get("choices") or [] if str(c).strip()]
        if choices:
            field["enum"] = choices[:20]
        if q.get("default") not in (None, ""):
            default = str(q["default"])
            if not choices or default in choices:
                field["default"] = default
            field["description"] = "If you have no preference: %s" % default
        props[key] = field
        order.append(key)
    return {"type": "object", "properties": props}, order


def _field_key(question, index, taken):
    base = re.sub(r"[^a-z0-9_]+", "_", str(question.get("id") or "").lower()).strip("_")
    base = base or "q%d" % (index + 1)
    key, n = base, 2
    while key in taken:
        key = "%s_%d" % (base, n)
        n += 1
    return key


def answers_text(questions, order, response):
    """ask_person's answer from the AI app's elicitation result."""
    action = (response or {}).get("action")
    if action != "accept":
        word = "declined" if action == "decline" else "closed the questions without answering"
        return (
            "The person %s in the AI app. Ask in your reply instead, or go on with the "
            "defaults and say so." % word,
            False,
        )
    content = (response or {}).get("content") or {}
    lines = ["The person answered:"]
    for q, key in zip(questions, order):
        value = content.get(key)
        if value in (None, ""):
            value = "(no answer: use the default%s)" % (
                ", %s" % q["default"] if q.get("default") else ""
            )
        lines.append("- %s %s" % (q.get("question", key), value))
    return "\n".join(lines), False


NO_FORM_TEXT = (
    "This AI app cannot show questions from Fission 180 itself (MCP elicitation is off or not "
    "supported here): ask the questions in your reply, all in one message with their defaults, "
    "and wait for the answer."
)
