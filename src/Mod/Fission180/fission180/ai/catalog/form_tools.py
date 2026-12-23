# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for the FORM workspace (Create Form): free shapes pushed and pulled like clay, turned
into ordinary bodies. Three tools with much reach instead of one for each of the 48 commands: an edit
is one of the workspace's own tools by name, with its dialog's rows (fission180/form_script.py), and the
step made is the one Finish Form makes (fission180/form.py).

    create_form   a new form from a list of edits
    edit_form     more edits on one that is there; the steps after it follow
    get_form      what a form is like and where its faces, edges, points and rims lie; what an edit takes

The actions: fission180/ai/actions/form_actions.py. The recipe: docs/ai/recipes/form-shapes.md. Pure
Python (the MCP server imports it)."""

from . import registry
from .kit import array, enum, free_object, schema, string
from .registry import define, example

if "form" not in registry.CATEGORY_KEYS:
    _cats = list(registry.CATEGORIES)
    _at = [k for k, _t in _cats].index("surface") + 1
    _cats.insert(_at, ("form", "Form (free shapes)"))
    registry.CATEGORIES = tuple(_cats)
    registry.CATEGORY_KEYS = tuple(k for k, _t in _cats)

EDITS_HELP = (
    "Each edit is an object with do and the rows of that tool's dialog by name; they run in order, all "
    "or none. Shapes: box, plane, cylinder (open ends), sphere, torus, quadball (sizes are the smooth "
    "body's; *_faces how many faces; plane, x, y where; symmetry mirror | circular), pipe, extrude, "
    "revolve, sweep, loft (curves), face. Shaping: move (pick + by [x, y, z] | out mm | to {z: 12}, "
    "turn [degrees x 3], scale, about, soft mm: the faces round about follow), pull_out (the same, new "
    "faces drawn out of picked faces or rim edges), reach (through: [[place on the form, place its "
    "surface shall pass], ...]: exact), "
    "brush (kind: grab | inflate | smooth | flatten | pinch along path: places on the form; size mm across, strength %, "
    "by [x, y, z] for grab, invert, times, refine: true for finer faces where it needs them). Tools: insert_edge, subdivide, bridge, fill_hole, thicken, "
    "crease, uncrease, bevel_edge, slide_edge, weld_vertices, smooth, flatten, delete, match... "
    "wrap_mesh (clay round a scan: mesh: its id; start, faces, fit + tolerance), mirror_internal, mirror_duplicate, circular_duplicate, clear_symmetry, repair_body, make_uniform, "
    "convert. get_form with about: a tool's name lists its rows. "
)
PICKS_HELP = (
    "Things are picked by where they are on the smooth surface, never remembered by number (edits number "
    'them anew): pick {"faces": [[x, y, z], ...]} takes the face nearest to each place (edges, points '
    'the same); {"faces": {"box": [x0, y0, z0, x1, y1, z1], "facing": [x, y, z], "within": 45}} all '
    'there; {"edges": {"loop": [x, y, z]}} the line through the edge there, "ring" the edges beside it, '
    '"rim" the open rim there, {"around": {"facing": [0, 0, -1]}} the outline of those faces; {"bodies": [[x, y, z]]}; "all"; "last" what the edit before left picked. '
    "A tool with two boxes takes each by its name. Curves: a sketch's id, {sketch, near: [x, y, z]} for one of "
    "several, or a row of places [[x, y, z], ...]. Planes: XY, XZ, YZ, {origin, normal}, a plane's id; "
    "axes: X, Y, Z, {origin, direction}."
)
EDITS = array(free_object("one edit"), EDITS_HELP + PICKS_HELP, 1, 200)


def _extra(args, problems):
    for number, edit in enumerate(args.get("edits") or (), 1):
        if not isinstance(edit, dict) or not isinstance(edit.get("do"), str):
            problems.append(
                'edits: edit %d needs "do", the name of a tool, like {"do": "box"}' % number
            )


BOX = {"do": "box", "length": 110, "width": 62, "height": 36, "length_faces": 4, "width_faces": 4,
       "symmetry": "mirror", "length_symmetry": False, "width_symmetry": True}  # fmt: skip
define(
    "create_form",
    "Create Form",
    "form",
    "SOLID > CREATE > Create Form",
    "Make a free, smooth shape (Create Form, a T-spline-like body): a mouse, a handle, a bottle, a seat, "
    "anything that is pushed and pulled rather than drawn. A closed form becomes a solid, an open one a "
    "surface body; fillet, shell, holes, combine work on it as on any body, and edit_form changes it "
    "later. For flat, round and straight parts take sketches and extrude: they are exact and quicker. "
    "Start with few faces. " + EDITS_HELP + PICKS_HELP,
    schema({"edits": EDITS, "name": string("the new body's name")}, ["edits"]),
    needs=(),
    extra=_extra,
    title_fn=lambda a: "AI: Create Form",
    examples=[
        example({"name": "Pebble", "edits": [
            {"do": "box", "length": 60, "width": 40, "height": 20},
            {"do": "move", "pick": {"points": [[30, 0, 10]]}, "out": 10}]},
            "a rounded box, one end drawn out"),  # fmt: skip
        example({"name": "Mouse", "edits": [
            BOX, {"do": "move", "pick": {"points": {"box": [20, -40, 20, 60, 40, 40]}}, "by": [0, 0, -12]},
            {"do": "crease", "pick": {"edges": {"loop": [0, 0, 0]}}}]},
            "a mouse, the same on both sides, its front lower"),  # fmt: skip
    ],
)
define(
    "edit_form",
    "Edit Form",
    "form",
    "Timeline: double-click a Form step",
    "Change a form that create_form or a person made (the FORM workspace), by more edits on it; the steps "
    "after it follow. " + EDITS_HELP + PICKS_HELP,
    schema(
        {
            "form": string("the form: its step's or body's id (default: the only one)"),
            "edits": EDITS,
        },
        ["edits"],
    ),
    needs=("design",),
    extra=_extra,
    title_fn=lambda a: "AI: Edit Form",
    examples=[
        example({"edits": [{"do": "reach", "through": [[[0, 0, 20], [0, 0, 26]]]}]},
                "the top raised to exactly 26 mm"),  # fmt: skip
        example({"edits": [{"do": "brush", "kind": "inflate", "path": [[-10, 0, 20], [10, 0, 20]], "size": 60}]},
                "a stroke of the Inflate brush over the top"),  # fmt: skip
    ],
)
define(
    "get_form",
    "Look at a form",
    "form",
    "(the FORM workspace's view)",
    "What a form is like in numbers: size, volume, faces, thinnest wall, tightest bend, open rims, symmetry, what is wrong with it; "
    "with list, where its faces, edges or points lie on the smooth surface and which way they look (where: "
    "a rule as in a pick). about: a tool's name lists what an edit with it takes, without a form.",
    schema(
        {
            "form": string("the form: its step's or body's id (default: the only one)"),
            "list": enum(("faces", "edges", "points"), "list these with their places"),
            "where": free_object("only those: box, facing, within, loop, ring, rim, around, near, count"),
            "about": string('a tool, like "bridge": its picks and rows'),
        }
    ),
    changes=False,
    needs=(),
    examples=[
        example({"list": "faces", "where": {"facing": [0, 0, 1]}}, "the faces that look up"),
        example({"about": "bridge"}, "what a bridge edit takes"),
    ],
)
