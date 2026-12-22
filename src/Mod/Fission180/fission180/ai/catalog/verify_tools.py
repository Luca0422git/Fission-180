# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools that let an agent check its own work with numbers before it trusts a picture
(docs/fission180/dev/cadcraft-lessons.md idea 3, "checking tools"): inspect_design (every body,
step, parameter, component and the selection at once), query_geometry (the faces, edges or
corners a selector picks, with facts and a stable reference for each), check_design (is the
design sound: valid solids, failed steps, overlapping bodies), render (a picture returned
as an image, also without the window) and diff_design (what changed since a snapshot, the
last change or a step). Fusion shows the same facts in its browser, timeline, Measure,
Properties and Interference; here they come back as JSON. Pure Python (the work is in
fission180/ai/actions/verify_actions.py)."""

from . import kit
from .kit import (
    array,
    boolean,
    enum,
    integer,
    number,
    obj,
    schema,
    selector,
    step_id,
    step_ids,
    string,
)
from .registry import define, example

VIEWS = ("iso", "front", "back", "top", "bottom", "left", "right")
ELEMENTS = ("faces", "edges", "vertices")

define(
    "inspect_design",
    "Inspect design",
    "inspect",
    "BROWSER + TIMELINE + Properties (everything at once)",
    "Read the whole design as numbers, to check work before trusting a picture: every body "
    "(valid solid or not, volume mm3, area mm2, bounding box and size mm, centre of mass, "
    "number of solids, faces, edges and corners, material and mass, shown or hidden); every "
    "timeline step in order (id, name, kind, body, done or rolled back, suppressed, status "
    "and the error message when it failed, its main values; detail full adds every option as "
    "get_step shows them); user parameters; components and joints; construction geometry; "
    "sketches (closed areas, fully constrained); drawings; and what is selected in Fission 180 "
    "(window only). The answer has a snapshot id: diff_design since it shows what changed "
    "later. bodies: only these (step ids). The summary leaves out what is as usual (a body of "
    "one valid, closed solid, shown; a step that is done and ok; a name or kind its id says) "
    "and what physical_properties tells (area, centre of mass); a "
    "big design answers its first 30 bodies and 60 steps, and says how to get the others.",
    schema(
        {
            "detail": enum(
                ("summary", "full"), "full adds every step's definition", default="summary"
            ),
            "bodies": step_ids("only these bodies (default: all)"),
            "snapshot": boolean(
                "false: keep no snapshot (the resource fission180://design reads this way, so "
                "reading it does not push out the snapshot ids you hold)",
                default=True,
            ),
        }
    ),
    changes=False,
    needs=(),
    examples=[
        example({}, "everything about the open design, with a snapshot id"),
        example({"detail": "full"}, "also every step's options"),
    ],
)


def _extra_query(args, problems):
    element = args.get("element", "faces")
    spec = args.get("select")
    if spec is None:
        return
    if element == "vertices":
        if not isinstance(spec, dict):
            problems.append("select must be a selector object")
            return
        extra = set(spec) - {"at", "all", "count"}
        if extra:
            problems.append(
                "select for vertices takes only at, all and count (not %s)"
                % ", ".join(sorted(extra))
            )
        if "at" in spec:
            kit.check_at(spec["at"], "select", problems)
    else:
        kit.check_selector(spec, "select", element, problems)


define(
    "query_geometry",
    "Query geometry",
    "inspect",
    "Selection filters + INSPECT > Measure (on what a selector picks)",
    "List the faces, edges or corners (vertices) of a body or step that a selector picks, with "
    "facts about each: type (plane, cylinder... / line, circle...), area mm2 or length mm, "
    "centre, normal of flat faces, axis and radius of round ones, start / end and direction "
    "of edges, bounding box. Each comes with ref: a selector that picks exactly that one "
    "element by its geometry (stable when FreeCAD renumbers faces). Where a tool takes a pick "
    '(measure, construct_plane...), it is {"face": ref} or {"edge": ref}; a corner comes '
    "with its pick. Pass ref straight to fillet, chamfer, "
    "shell, draft (edges / faces) to change exactly that element; ref names its body "
    '("body"), and those tools work on the active body, so activate that body first (a '
    "tool working on another body refuses the ref). of: a body or step id "
    "(default the body being worked on; a step: the solid as it was after that step). "
    "element: faces (default), edges or vertices. select: a selector (default all; for "
    "vertices only at / all / count). limit: at most this many (default 40). Edges: "
    "degenerated ones (points with no length, at a pole or a cone's tip) are left out and "
    "listed under skipped with why; an edge whose curve FreeCAD cannot name has a note and "
    "its type from points along it.",
    schema(
        {
            "of": step_id("the body or step (default: the body being worked on)"),
            "element": enum(ELEMENTS, default="faces"),
            "select": {
                "type": "object",
                "description": "a selector (see get_help topic selectors); vertices take only "
                "at / all / count. Default: all",
            },
            "limit": integer("at most this many elements", default=40, minimum=1, maximum=500),
            "refs": boolean("give each element its stable reference", default=True),
        }
    ),
    changes=False,
    needs=("design",),
    extra=_extra_query,
    examples=[
        example({"select": {"type": "cylinder"}}, "every round face: the holes and bosses"),
        example(
            {"element": "edges", "select": {"at": {"axis": "z", "value": "max"}}},
            "the edges at the top, each with a selector fillet can take",
        ),
        example({"of": "Extrude1", "element": "vertices"}, "the corners after Extrude1"),
    ],
)
define(
    "check_design",
    "Check design",
    "inspect",
    "INSPECT > Interference + the timeline's warnings",
    "Check that the design is sound, before saving or exporting it: every body is one valid, "
    "closed solid (invalid or open shapes, bodies made of several pieces, empty bodies), closed "
    "spaces inside a body (a hole or cut that does not come out), "
    "timeline steps that failed or warn (with the reason), steps left after the history "
    "marker, suppressed steps, sketches with conflicting constraints, and bodies that overlap "
    "(Fusion's Interference; interference: false skips it, it takes longest). Answers ok "
    "(true when there are no problems), the problems and warnings in plain sentences, and "
    "the facts behind them (sketches: how many are fully constrained, and the others). bodies: "
    "only these (step ids).",
    schema(
        {
            "interference": boolean("look for bodies that overlap", default=True),
            "bodies": step_ids("only these bodies (default: all)"),
        }
    ),
    changes=False,
    needs=("design",),
    examples=[example({}, "is everything valid and nothing broken or overlapping?")],
)


define(
    "check_print",
    "Check for 3D printing",
    "inspect",
    "Fission 180's own check (Fusion shows overhangs when it slices)",
    "Can the bodies be 3D printed as they stand: which faces need support (they look down and "
    "lie flatter than angle from upright), which way up needs the least, how much stands on the "
    "bed, walls thinner than min_wall, separate pieces and closed hollows. up: the direction "
    "that points up on the printer. Small round holes on their side print by themselves and are "
    "not counted. Changes nothing.",
    schema(
        {
            "bodies": step_ids("only these bodies (default: all)"),
            "up": kit.vector3("what points up on the printer (default [0, 0, 1])"),
            "angle": kit.number(
                "degrees from upright that print without support", default=45, minimum=0, maximum=80
            ),
            "min_wall": kit.positive("mm", default=0.8),
        }
    ),
    changes=False,
    needs=("solid",),
    examples=[example({}, "what needs support, and which way up is best")],
)


def _extra_render(args, problems):
    if "view" in args and "direction" in args:
        problems.append("give view or direction, not both")
    high = args.get("highlight")
    if isinstance(high, dict):
        if "faces" not in high and "edges" not in high:
            problems.append("highlight needs faces and / or edges (selectors)")


def _extra_look(args, problems):
    """look's names, from display_settings' own lists."""
    from .history_tools import LOOK

    look = args.get("look") or {}
    lists = {"visual_style": LOOK["visual_style"]["enum"], "environment": LOOK["environment"]["enum"]}
    for key, names in lists.items():
        if look.get(key) and look[key] not in names:
            problems.append("look.%s must be one of: %s" % (key, ", ".join(names)))
    names = LOOK["effects"]["items"]["enum"]
    for name in look.get("effects") or ():
        if name not in names:
            problems.append("look.effects takes: %s (not %s)" % (", ".join(names), name))


define(
    "render",
    "Render",
    "view",
    "File > Capture Image (returned to the AI as a picture)",
    "Take a picture of the design and get the image itself (PNG), to look at what was "
    "built. view: iso (default: from front, right and top, as Fusion's Home view), front, "
    "back, top, bottom, left or right; or direction [x, y, z]: where the camera looks from. "
    "fit (default true) frames the whole design. highlight: {faces: selector, edges: "
    "selector, of: step id} marks those faces / edges in orange (check what a selector "
    "picks before using it). renderer: window (Fission 180's own 3D view, as the person sees "
    "it), software (a simple picture of the solids drawn by Fission 180 itself: works without "
    "the window), auto (default: the window when there is one). of: draw one body, step or "
    "rebuild reference alone, also a hidden one. section {plane, offset}: cut the solids open "
    "there and look inside (walls, bores, pockets). Numbers from "
    "inspect_design / query_geometry are more exact than a picture: use both.",
    schema(
        {
            "view": enum(VIEWS, default="iso"),
            "direction": dict(kit.vector3("where the camera looks from")),
            "width": integer("pixels", default=640, minimum=64, maximum=2048),
            "height": integer("pixels", default=480, minimum=64, maximum=2048),
            "fit": boolean("frame the whole design", default=True),
            "highlight": obj(
                {
                    "faces": selector("the faces to mark", "faces"),
                    "edges": selector("the edges to mark", "edges"),
                    "of": step_id("the body or step they belong to (default: the body worked on)"),
                },
                description="faces / edges to mark in orange",
            ),
            "edges": boolean("draw the edges (software renderer)", default=True),
            "section": obj(
                {
                    "plane": enum(("XY", "XZ", "YZ")),
                    "offset": number("where along z / y / x (mm); default 0"),
                },
                ["plane"],
                description="cut open by this plane: the half toward the camera is left out",
            ),
            "of": step_id("draw only this body, step or rebuild reference, hidden or not"),
            "renderer": enum(("auto", "window", "software"), default="auto"),
            "look": obj(  # (names checked by _extra_look: their lists are in one schema only)
                {
                    "visual_style": string(),
                    "environment": string(),
                    "effects": array(string()),
                },
                description="as display_settings, this picture only",
            ),
        }
    ),
    changes=False,
    needs=("design",),
    extra=lambda args, problems: (_extra_render(args, problems), _extra_look(args, problems)),
    examples=[
        example({}, "an iso picture of the whole design, 640 x 480"),
        example(
            {"view": "top", "highlight": {"faces": {"type": "cylinder"}}},
            "from the top, the round faces (holes) in orange",
        ),
        example({"renderer": "software", "width": 400, "height": 300}, "a quick small picture"),
    ],
)
define(
    "diff_design",
    "Diff design",
    "inspect",
    "TIMELINE (compare before and after)",
    'What changed in the design since: a snapshot id that inspect_design answered ("S3"), '
    '"last_change" (just before the latest change an AI made: what that change did), or a '
    "step id (the solid as it was right after that step, compared with now: what the later "
    "steps did). Answers the bodies added, removed and changed (volume, area, size, faces, "
    "edges before and after), the timeline steps added, removed or changed (values, state, "
    "status) and the parameters changed.",
    schema(
        {"since": string('a snapshot id ("S1"), "last_change" or a step id')},
        ["since"],
    ),
    changes=False,
    needs=("design",),
    examples=[
        example({"since": "last_change"}, "what the last change did"),
        example({"since": "S1"}, "everything that changed since inspect_design gave S1"),
        example({"since": "Extrude1"}, "what the steps after Extrude1 did to the solid"),
    ],
)
