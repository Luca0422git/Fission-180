# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for the timeline (history), parameters, design files, import, the view and help
(the drawing tools are in drawing_tools.py). Pure Python (the work is in fission180/ai/actions)."""

from . import kit
from .kit import (
    array,
    boolean,
    enum,
    integer,
    number,
    schema,
    step_id,
    step_ids,
    string,
)
from . import registry
from .registry import define, example

# -- TIMELINE -----------------------------------------------------------------------------------
define(
    "get_timeline",
    "Get timeline",
    "timeline",
    "TIMELINE (the bar at the bottom)",
    "List the timeline in order: every step with its id, its name as the timeline shows it "
    '("Extrude 2"), its kind, the body / component it belongs to, whether it is before the '
    "history marker (done) or after it (rolled_back), suppressed, its status (ok, warning, "
    "error, with the reason in plain words) and its main values (distance, radius, "
    "quantity...); plus where the history marker stands. A long timeline answers its first "
    "steps, and each step its first values (get_step has them all).",
    schema(
        {
            "start": integer("begin at this index", default=0, minimum=0),
            "limit": integer("at most this many steps", default=60, minimum=1),
            "values": integer("at most this many values of each step", default=8, minimum=0),
        }
    ),
    changes=False,
    examples=[example({}, "the steps, their state and the marker")],
)
define(
    "get_step",
    "Get step",
    "timeline",
    "TIMELINE > double-click a step (the dialog's fields)",
    "Read one step's definition, the way its dialog shows it when you double-click it: its "
    "kind and every option (distances, angles, operation, what it is built on), the "
    "formulas that drive values, its status and what it uses. The names of the options are "
    "the ones edit_step takes.",
    schema({"step": step_id("the step")}, ["step"]),
    changes=False,
    examples=[example({"step": "Extrude1"}, "Extrude1's options")],
)


def _extra_edit_step(args, problems):
    if not args.get("set") and not args.get("add_edges") and not args.get("add_faces"):
        problems.append("give set (the options to change) or add_edges / add_faces (fillets)")
    for key, element in (("add_edges", "edges"), ("add_faces", "faces")):
        if key in args:
            kit.check_selector(args[key], key, element, problems)


define(
    "edit_step",
    "Edit step",
    "timeline",
    "TIMELINE > double-click a step > change its fields > OK",
    "Change an existing step's options, as double-clicking it in the timeline: set {option: "
    "value} with the names get_step shows (extrude: distance, distance2, taper, direction, "
    "operation, through_all...; revolve: angle, type, direction, operation; fillet / chamfer: "
    "radius, distance...; hole: diameter, depth, extent, hole_type...; patterns: quantity, "
    "distance, angle...; shell, draft, scale, sweep, loft, rib, primitives, coil, pipe, gear, "
    "hardware, emboss, thread, surface, combine, split, move, align, construction planes...; "
    "sheet metal flange: height, angle, distance, position, datum, width_type...; bend, hem, "
    "corner closure, lofted flange, snap fit, lip, surface modify: the options get_step "
    "lists; flat pattern: face (a selector); joint: limits {angle: {min, max, rest}, slide: {...}}, offset, angle, flip). "
    "A fillet or chamfer also takes add_edges / add_faces (more edges); a sketch takes plane "
    "(XY, XZ, YZ, a construction plane's id or \"Extrude1.Face6\"), offset (mm off it, or a formula). The steps after it "
    "update and keep their faces and edges; steps that break are named in the answer. An "
    "option name the step does not have is refused with the names it has (get_step's values "
    "spellings, like Radius, are taken too; a shell takes thickness); an edit that changes "
    "nothing says so and adds no Undo step. A value may be a parameter or a formula. An "
    "extrude keeps the side it goes to; its flip means what it does in extrude: true goes against "
    "the sketch's plus side, false along it (the answer says which way it goes now).",
    schema(
        {
            "step": step_id("the step to change"),
            "keep_through": boolean("holes and cuts that went through still do", default=False),
            "also": array(step_id("a step"), "more steps of its kind that get the same set"),
            "set": kit.free_object("{option: value}"),
            "add_edges": kit.selector("fillet / chamfer: more edges", "edges"),
            "add_faces": kit.selector("fillet / chamfer: every edge around more faces"),
        },
        ["step"],
    ),
    extra=_extra_edit_step,
    own_id=False,
    ops=[
        "edit",
        "sf_revolve_edit",
        "pattern_edit",
        "sf_shell_edit",
        "sf_draft_edit",
        "sf_draft2_edit",
        "sf_scale_edit",
        "sf_scale_sketch_edit",
        "body_tool_edit",
        "blend_edit",
        "sf_primitive_edit",
        "sf_sweep_edit",
        "sf_loft_edit",
        "sf_rib_edit",
        "sf_surface_edit",
        "modify_edit",
        "move_face_edit",
        "sf_gear_edit",
        "sf_hardware_edit",
        "sf_flange_edit",
        "sf_sm_more_edit",
        "sf_snap_fit_edit",
        "sf_lip_edit",
        "sf_surface_modify_edit",
    ],
    title_fn=lambda a: "AI: Edit %s" % a.get("step", "step"),
    examples=[
        example({"step": "Extrude1", "set": {"distance": 15}}, "make the extrude 15 mm"),
        example({"step": "Fillet1", "set": {"radius": 2}}, "change the fillet to 2 mm"),
    ],
)


def _extra_roll(args, problems):
    kit.exactly_one(args, ("to", "after", "before"), problems, "where the marker goes")


define(
    "roll_timeline",
    "Move history marker",
    "timeline",
    "TIMELINE > drag the history marker (and the playback buttons)",
    "Move the timeline's history marker: to start (an empty design), end, previous / next "
    "(one step), or after / before a step. Steps after the marker are rolled back (not "
    "computed); a new feature goes in at the marker, as in Fusion. Move it back to the end "
    "when you are done.",
    schema(
        {
            "to": enum(["start", "end", "previous", "next"]),
            "after": step_id("put the marker right after this step"),
            "before": step_id("put the marker right before this step"),
        },
    ),
    ops=["roll"],
    extra=_extra_roll,
    own_id=False,
    title_fn=lambda a: "AI: Roll history marker",
    examples=[
        example({"after": "Extrude1"}, "roll back to just after Extrude1"),
        example({"to": "end"}, "roll forward to the end"),
    ],
)
define(
    "suppress_step",
    "Suppress / unsuppress",
    "timeline",
    "TIMELINE > right-click a step > Suppress Features",
    "Suppress steps (they stay in the timeline but are skipped, as if they were not there) "
    "or bring them back (suppress: false). Steps that depend on them are suppressed with "
    "them; the answer names them.",
    schema({"steps": step_ids("the steps"), "suppress": boolean(default=True)}, ["steps"]),
    ops=["suppress", "unsuppress"],
    own_id=False,
    title_fn=lambda a: "AI: %s" % ("Suppress" if a.get("suppress", True) else "Unsuppress"),
    examples=[example({"steps": ["Fillet1"]}, "try the part without the fillet")],
)
define(
    "delete_step",
    "Delete step",
    "timeline",
    "TIMELINE > right-click a step > Delete",
    "Delete steps from the timeline (Fusion asks the same: steps that depend on them may "
    "break and are named in the answer). Undo brings them back.",
    schema({"steps": step_ids("the steps")}, ["steps"]),
    ops=["delete"],
    own_id=False,
    destructive=True,
    title_fn=lambda a: "AI: Delete steps",
    examples=[example({"steps": ["Chamfer1"]}, "delete the chamfer")],
)


def _extra_move_step(args, problems):
    kit.exactly_one(args, ("before", "after"), problems)


define(
    "move_step",
    "Reorder step",
    "timeline",
    "TIMELINE > drag a step",
    "Move a step before or after another one in the timeline. A step can never move before "
    "what it is built on: the refusal says why.",
    schema({"step": step_id("the step"), "before": step_id(), "after": step_id()}, ["step"]),
    ops=["move"],
    extra=_extra_move_step,
    own_id=False,
    title_fn=lambda a: "AI: Move %s" % a.get("step", "step"),
    examples=[example({"step": "Fillet1", "after": "Extrude2"}, "fillet after the boss")],
)
define(
    "rename",
    "Rename",
    "timeline",
    "TIMELINE / BROWSER > right-click > Rename",
    "Rename a timeline step, a body, a component, a sketch or a drawing (what the timeline "
    "and browser show; the id stays the same), or a user parameter (its formulas follow).",
    schema(
        {"target": step_id("the thing to rename"), "name": string("the new name")},
        ["target", "name"],
    ),
    own_id=False,
    title_fn=lambda a: "AI: Rename %s" % a.get("target", ""),
    examples=[example({"target": "Extrude1", "name": "Base plate"}, "name the first extrude")],
)


def _extra_group(args, problems):
    if args.get("ungroup"):
        if "group" not in args:
            problems.append("ungroup needs group (the group's id from get_timeline)")
    elif len(args.get("steps") or []) < 2:
        problems.append("a group needs at least 2 steps next to each other")


define(
    "group_steps",
    "Group steps",
    "timeline",
    "TIMELINE > select steps > right-click > Group",
    "Group neighbouring timeline steps under one name (Fusion's timeline groups), or "
    "ungroup (ungroup: true with the group's id).",
    schema(
        {
            "steps": step_ids("the steps (next to each other)", 2),
            "name": string("the group's name"),
            "ungroup": boolean(default=False),
            "group": string("ungroup: the group's id (get_timeline)"),
        },
    ),
    extra=_extra_group,
    own_id=False,
    title_fn=lambda a: "AI: %s" % ("Ungroup" if a.get("ungroup") else "Group steps"),
    examples=[example({"steps": ["Sketch2", "Extrude2"], "name": "Boss"}, "group the boss")],
)

# -- PARAMETERS ---------------------------------------------------------------------------------
define(
    "list_parameters",
    "List parameters",
    "parameters",
    "MODIFY > Change Parameters",
    "List the design's parameters, as Change Parameters shows them: user parameters (name, "
    "formula, comment, value in mm or degrees; shown: what the person reads, for one in "
    "inches), parameters brought in by a Derive (read-only), and "
    "model parameters: every dimension in the design (each step's values and each sketch "
    "dimension: the step id, its label, its name when it is another (d7: a formula can use it), "
    "value, unit when it is not mm, and formula). A design with many answers the first ones; step gives one "
    "step's.",
    schema(
        {
            "model": boolean("include the model parameters", default=True),
            "step": kit.step_id("only the model parameters of this step or sketch"),
            "start": integer("begin at this model parameter", default=0, minimum=0),
            "limit": integer("at most this many model parameters", default=80, minimum=1),
        }
    ),
    changes=False,
    examples=[example({}, "every parameter and dimension")],
)
define(
    "delete_parameter",
    "Delete parameter",
    "parameters",
    "MODIFY > Change Parameters > a user parameter > Delete",
    "Delete a user parameter. Refused, with the names, while formulas still use it.",
    schema({"name": string("the parameter")}, ["name"]),
    own_id=False,
    destructive=True,
    title_fn=lambda a: "AI: Delete parameter %s" % a.get("name", ""),
    examples=[example({"name": "gap"}, "delete the unused parameter gap")],
)


def _extra_model_parameter(args, problems):
    if ("value" in args) == ("expression" in args):
        problems.append("give value or expression, one of them")


define(
    "set_model_parameter",
    "Set model parameter",
    "parameters",
    "MODIFY > Change Parameters > Model Parameters",
    "Change a model parameter: one value of a step (label as list_parameters shows it: "
    '"Distance", "Radius", "Set 1 Size", "Quantity"...) or a sketch dimension (its '
    "name or label). value (mm / degrees / a count) or expression (a formula with user "
    "parameters, kept as a link). Everything after it updates.",
    schema(
        {
            "step": step_id("the step or sketch"),
            "label": string("which of its values (from list_parameters)"),
            "value": number(),
            "expression": string("a formula"),
        },
        ["step", "label"],
    ),
    extra=_extra_model_parameter,
    own_id=False,
    title_fn=lambda a: "AI: %s %s" % (a.get("step", ""), a.get("label", "")),
    examples=[
        example(
            {"step": "Extrude1", "label": "Distance", "expression": "height"},
            "Extrude1's distance follows the parameter height",
        )
    ],
)

# -- DESIGNS AND FILES --------------------------------------------------------------------------
define(
    "new_design",
    "New design",
    "document",
    "File > New Design",
    "Start a new, empty design (with one body) and make it the active one. name: its name. "
    "units: its length units (mm, cm, m, in, ft; default: Preferences > Default Units), what "
    "the person sees and what a length given as a text without a unit means; numbers given "
    "to the tools are still millimetres.",
    schema(
        {
            "name": string("the design's name", default="Untitled"),
            "units": enum(("mm", "cm", "m", "in", "ft"), "the design's length units"),
        }
    ),
    needs=(),
    title_fn=lambda a: "AI: New design",
    examples=[
        example({"name": "Bracket"}, "a new design called Bracket"),
        example({"name": "Shelf", "units": "in"}, "a design in inches"),
    ],
)

define(
    "design_units",
    "Design units",
    "document",
    "Browser > Document Settings > Units > Change Active Units",
    "Change the units of the open design: what the person sees and types in every dialog, "
    "dimension and list, and what a length given as a text without a unit means. No size "
    "changes, and a number given to a tool stays millimetres. A new design: new_design's units.",
    schema({"units": enum(("mm", "cm", "m", "in", "ft"), "the design's length units")}, ["units"]),
    needs=("design",),
    title_fn=lambda a: "AI: Units %s" % a.get("units"),
    examples=[example({"units": "in"}, "the design in inches")],
)


def _extra_open(args, problems):
    path = args.get("path")
    if isinstance(path, str) and not path.lower().endswith(
        (".fcstd", ".step", ".stp", ".igs", ".iges", ".sat")
    ):
        problems.append("path must be a design (.FCStd) or a STEP / IGES / SAT file")


define(
    "open_design",
    "Open design",
    "document",
    "File > Open",
    "Open a design (.FCStd) or a STEP / IGES / SAT file as a new design (its components and bodies "
    "kept). A design that is already open comes to the front. It becomes the active design. "
    "For a STEP / IGES file the answer also lists what the file had that did not come in or "
    'came in changed ("Not brought in, or changed:" and one line each: loose faces, '
    "curves and points, surface bodies, bodies with geometry errors).",
    schema({"path": string("full path of the file")}, ["path"]),
    needs=(),
    changes=False,
    extra=_extra_open,
    examples=[example({"path": "/home/me/designs/bracket.FCStd"}, "open a saved design")],
)
define(
    "save_as",
    "Save as",
    "document",
    "File > Save As",
    "Save the design under a new name (a full path ending in .FCStd); the design then lives "
    "there. With component: a copy of that component as a design of its own (Save Copy As); the "
    "open design stays. Replacing an existing file must be confirmed by the person.",
    schema(
        {
            "path": string("full path ending in .FCStd"),
            "component": string("only this component, by its id"),
        },
        ["path"],
    ),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    extra=lambda a, p: (
        None
        if str(a.get("path", "")).lower().endswith(".fcstd")
        else p.append("path must end in .FCStd")
    ),
    examples=[example({"path": "/home/me/designs/bracket-v2.FCStd"}, "a copy under a new name")],
)


def _extra_close(args, problems):
    if "design" in args and not isinstance(args["design"], str):
        problems.append("design must be a design's name")


define(
    "close_design",
    "Close design",
    "document",
    "File > Close",
    "Close a design (default: the active one). Unsaved changes are refused unless "
    "discard_changes is true (the person in Fission 180 is asked first; no answer within 5 "
    "minutes counts as no). A design text that "
    "fits several open designs (one's id is another's name) is refused with their ids. "
    "Another open design becomes the active one.",
    schema(
        {
            "design": string("the design's id or name (list_designs)"),
            "discard_changes": boolean("close even with unsaved changes", default=False),
        }
    ),
    destructive=True,
    own_id=False,
    needs=(),  # (design names one: no active design needed)
    title_fn=lambda a: "AI: Close design",
    extra=_extra_close,
    examples=[example({}, "close the active design (it must be saved)")],
)
define(
    "list_designs",
    "List designs",
    "document",
    "the design tabs",
    "List the open designs: name, label, file, whether it has unsaved changes and which one "
    "is active.",
    schema({}),
    changes=False,
    needs=(),
    examples=[example({}, "which designs are open")],
)
define(
    "switch_design",
    "Switch design",
    "document",
    "click a design tab",
    "Make another open design the active one (the tools then work on it). A text that fits "
    "several open designs (one's id is another's name) is refused with their ids.",
    schema({"design": string("its id or name (list_designs)")}, ["design"]),
    changes=False,
    needs=(),
    examples=[example({"design": "Bracket"}, "work on Bracket")],
)
define(
    "find_design",
    "Find design",
    "document",
    "UTILITIES > Find Design (or right-click the component or the Derive)",
    "Designs the active one inserts or derives from whose file is not where it was (moved or "
    "renamed outside Fission 180; list_designs shows them as designs_not_found). Without path: "
    "lists them with the files each may be now (same_file: the very bytes it had). With path: "
    "the parts that used the missing design follow that file from now on, as one Undo step; a "
    "file that is another design is refused.",
    schema(
        {
            "missing": string("which one, when several are missing: its name or its old path"),
            "path": string("full path of the design file it is now"),
        }
    ),
    title_fn=lambda a: "AI: Find design",
    examples=[
        example({}, "what is missing, and where it may be"),
        example({"missing": "Wheel", "path": "/home/me/parts/Wheel.FCStd"}, "Wheel is there now"),
    ],
)


def _extra_import(args, problems):
    path = args.get("path")
    if isinstance(path, str) and not path.lower().endswith(
        (".step", ".stp", ".igs", ".iges", ".sat", ".stl", ".obj", ".3mf", ".ply", ".fbx", ".usdz")
        + (".usda", ".usdc", ".usd", ".dxf", ".dwg", ".fcstd")
    ):
        problems.append("path must be STEP, IGES, SAT, STL, OBJ, 3MF, PLY, FBX, USD, DXF, DWG or FCStd")
    if "sketch_plane" in args and not str(path).lower().endswith((".dxf", ".dwg")):
        problems.append("sketch_plane is only used for DXF and DWG files")


define(
    "import_file",
    "Insert file",
    "import_export",
    "INSERT > Insert Mesh / Insert DXF / Insert STEP, and Insert into Current Design",
    "Bring a file into the active design: STEP / IGES (one component with the file's "
    "structure, its bodies and colours), SAT (flat-faced bodies), STL / OBJ / 3MF / PLY / FBX / USD "
    "(a mesh body; unit: the file's "
    "unit; a 3MF, FBX or USD comes in at the unit it names), DXF or DWG (DWG with a free converter installed; its curves into a new sketch on sketch_plane XY | XZ | YZ, ready to "
    "extrude; a DXF that declares its unit keeps it, a unit-less one counts in unit, else "
    "in the design's unit), FCStd (another design's bodies as a component; configuration: which of its variants). label names what is made. "
    "The answer also lists what the file had that did not come in or came in changed "
    '("Not brought in, or changed:" and one line each, as INSERT\'s message says: an '
    "open mesh, a 3MF's unit or colours, DXF texts, hatches and points, loose faces of a "
    "STEP...); a mesh whose file says another unit can be inserted again with unit.",
    schema(
        {
            "path": string("full path of the file"),
            "unit": enum(
                ["mm", "cm", "m", "in", "ft"], "mesh / DXF files: the file's unit", default="mm"
            ),
            "sketch_plane": enum(["XY", "XZ", "YZ"], "DXF: the plane", default="XY"),
            "label": string("the name of what is made"),
            "configuration": string("FCStd with configurations: the one to insert (its name; default: the active one)"),
        },
        ["path"],
    ),
    extra=_extra_import,
    needs=(),
    id_base="Insert",
    title_fn=lambda a: "AI: Insert %s" % str(a.get("path", "")).replace("\\", "/").split("/")[-1],
    examples=[
        example({"path": "/home/me/parts/motor.step"}, "a motor model as a component"),
        example({"path": "/home/me/logo.dxf", "sketch_plane": "XY"}, "a DXF outline as a sketch"),
    ],
)

# -- DRAWINGS: drawing_tools.py (wave 8, ai-drawing: every command of the DRAWING workspace)

# -- VIEW ---------------------------------------------------------------------------------------
define(
    "set_view",
    "Set view",
    "view",
    "NAVIGATION BAR and VIEWCUBE (Home, Fit, Orbit, Look At)",
    "Turn the 3D view: orientation iso | home | front | back | top | bottom | left | right, "
    "fit (zoom so everything shows, default true), projection perspective | orthographic, "
    "or camera (a camera string get_view returned), or look_at: a face selector (the view "
    "looks straight at that face, Fusion's Look At).",
    schema(
        {
            "orientation": enum(["iso", "home", "front", "back", "top", "bottom", "left", "right"]),
            "fit": boolean(default=True),
            "projection": enum(["perspective", "orthographic"]),
            "camera": string("a camera description from get_view"),
            "look_at": kit.selector("look straight at this face"),
        },
    ),
    changes=False,
    needs=("design", "gui"),
    examples=[example({"orientation": "top"}, "look from the top, fitted")],
)
LOOK = {
    "visual_style": enum(
        [
            "Shaded",
            "Shaded with Hidden Edges",
            "Shaded with Visible Edges Only",
            "Wireframe",
            "Wireframe with Hidden Edges",
            "Wireframe with Visible Edges Only",
        ]
    ),
    "environment": enum(
        [
            "Theme",
            "Photo Booth",
            "River Rubicon",
            "Dark Sky",
            "Infinity Pool",
            "Grey Room",
            "Tranquility Blue",
            "Cool Light",
            "Rim Highlights",
            "Soft Light",
            "Sharp Highlights",
            "Warm Light",
        ],
    ),
    "effects": array(
        enum(
            [
                "ground_plane",
                "ground_shadow",
                "ground_reflection",
                "object_shadow",
                "ambient_occlusion",
                "anti_aliasing",
            ]
        ),
        description="the others off",
    ),
}
define(
    "display_settings",
    "Display settings",
    "view",
    "NAVIGATION BAR > Display Settings (Visual Style, Environment, Effects)",
    "How the 3D views look, remembered. Only what is given changes; {}: what is set, what this "
    "card cannot draw. One picture only: render's look.",
    schema(LOOK),
    changes=False,
    needs=("design", "gui"),
    examples=[
        example({"visual_style": "Shaded with Hidden Edges"}, "show the hidden edges dashed"),
        example({"environment": "Photo Booth", "effects": ["object_shadow", "anti_aliasing"]}, "a nicer view"),
    ],
)
define(
    "get_view",
    "Get view",
    "view",
    "(the 3D view's camera)",
    "The 3D view's camera now (a string set_view takes back), its projection, and the saved "
    "named views of the design.",
    schema({}),
    changes=False,
    needs=("design", "gui"),
    examples=[example({}, "the camera and the named views")],
)


def _extra_named_view(args, problems):
    if args.get("action") in ("save", "go", "delete") and not args.get("name"):
        problems.append("%s needs name" % args.get("action"))


define(
    "named_view",
    "Named view",
    "view",
    "BROWSER > Named Views (New Named View, go to, delete)",
    "Named views kept in the design (Fusion's Named Views): action save (the current camera "
    "under name), go (turn the view to it), delete, list. save as front, top or home: this view "
    "is the design's from now (pictures, drawings and the ViewCube follow); delete: as before.",
    schema(
        {
            "action": enum(["save", "go", "delete", "list"]),
            "name": string("the view's name"),
        },
        ["action"],
    ),
    extra=_extra_named_view,
    own_id=False,
    title_fn=lambda a: "AI: Named view %s" % a.get("name", ""),
    examples=[
        example({"action": "save", "name": "Assembly view"}, "remember this camera"),
        example({"action": "save", "name": "front"}, "what is seen now is the front"),
    ],
)
define(
    "show_hide",
    "Show / hide",
    "view",
    "BROWSER > the eye icon (Show / Hide)",
    "Show or hide bodies, components, sketches, construction geometry or drawings in the 3D "
    "view (they stay in the design). targets: ids; visible: true shows, false hides. Not an "
    "undo step: call it again to reverse it (undo would take back the step before it).",
    schema(
        {"targets": step_ids("what to show or hide"), "visible": boolean()}, ["targets", "visible"]
    ),
    own_id=False,
    title_fn=lambda a: "AI: %s" % ("Show" if a.get("visible") else "Hide"),
    examples=[example({"targets": ["Sketch1"], "visible": False}, "hide Sketch1")],
)

# -- HELP ---------------------------------------------------------------------------------------
HELP_TOPICS = (
    "overview",
    "approach",  # (wave 8, ai-behaviour: before you build, the cheapest tool)
    "workspaces",  # (wave 8, ai-behaviour)
    "selectors",
    "picks",
    "body_picks",
    "sketches",
    "geometry",
    "curves",
    "steps",
    "assemblies",
    "expressions",
    "workflow",
    "checking",
    "docs",
    "code",
    "tools",
)
define(
    "get_help",
    "Get help",
    "help",
    "(Fission 180's documentation for AI models)",
    "Read Fission 180's rules for AI tools: overview, approach (before you build: plan, ask, "
    "pick the cheapest tool), workspaces (where every workspace's tools are), selectors (how "
    "to pick faces and edges), "
    "picks (planes, axes, faces, edges, corners), body_picks, sketches (planes and "
    "coordinates), geometry (sketch shapes), curves (paths and rails), steps (ids), assemblies "
    "(components, joints, limits, gears), "
    "expressions (parameters in fields), workflow (how to build and check a part), checking "
    "(the tools that check your work with numbers and pictures), docs (where the documentation "
    "is and how to search it), code (the language of code_part), tools (every tool by category with its Fusion command). "
    "A tool's name as topic gives that tool's description, arguments and examples. Without "
    "topic: overview.",
    schema(
        {
            "topic": string(
                "one of %s, or a tool's name" % ", ".join(HELP_TOPICS), default="overview"
            ),
            "tool": string("a tool's name (the same as topic)"),
        }
    ),
    changes=False,
    needs=(),
    examples=[example({"topic": "selectors"}, "how selectors pick faces and edges")],
)
define(
    "list_tools",
    "List tools",
    "help",
    "(Fission 180's command list)",
    "Find tools: by goal in plain words (goal \"round the edges\", \"make it hollow\", \"turn a "
    "mesh into a solid\": the best tools first), by workspace (design, simulation, "
    "manufacture, animation, render, drawing; any: help, files, the view) or by category; each with its "
    "purpose, its Fusion command, whether it changes the design and whether it can run now "
    "(and why not). Every tool works from any workspace. Without arguments: every tool, by "
    "category (no purposes: filter for those).",
    schema(
        {
            # (wave 8, ai-behaviour: every category of the catalogue, also those added later)
            "category": enum(list(registry.CATEGORY_KEYS)),
            "workspace": enum(
                ["design", "simulation", "manufacture", "animation", "render", "drawing", "any"],
                "the workspace whose tools to list",
            ),
            "goal": string("what you want to do, in plain words"),
        }
    ),
    changes=False,
    needs=(),
    examples=[
        example({"goal": "make it hollow"}, "the tools that hollow a part, best first"),
        example({"category": "modify"}, "the Modify tools and which can run now"),
    ],
)
