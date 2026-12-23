# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tool for SOLID > CREATE > Code: `code_part` makes a Code step or changes one. The work is in
fission180/ai/actions/code_actions.py, on the step the dialog makes (fission180/code_step.py). Pure Python (the MCP
server imports it)."""

from ...code_examples import HONEYCOMB, KNOB
from ...code_words import help_text
from .kit import boolean, enum, free_object, schema, string
from .registry import define, example

HELP = help_text() + "\n## Two programs\n\n```\n%s```\n\n```\n%s```\n" % (KNOB, HONEYCOMB)

PLATE = '''w = param("width", 60, "mm")
n = param("holes", 4, min=1, max=20)
part = rectangle(w, 40, round=5).extrude(6)
part -= cylinder(4, 6).move(x=-w / 2 + 6).repeat(n, x=(w - 12) / max(n - 1, 1))
make(part.fillet(1, "top"))'''


def _extra(args, problems):
    texts = [one for one in ("code", "saved", "scad") if one in args]
    if len(texts) > 1:
        problems.append("give one of code, saved and scad")
    if not texts and "step" not in args:
        problems.append("give code (a new step) or step (one to change)")
    elif not texts and "save_as" not in args and not {"values", "operation", "body", "name"} & set(args):
        problems.append("say what to change: code, values, operation, body or name (get_step shows the program)")
    if "code" in args and not args["code"].strip():
        problems.append("code is empty")
    if "body" in args and args.get("operation") in ("new_body", "new_component"):
        problems.append("body is for join, cut and intersect: a new body needs none")
    if args.get("check") and "step" in args and not texts and "values" not in args:
        problems.append("check needs code or values to try")


define(
    "code_part",
    "Code",
    "create",
    "SOLID > CREATE > Code",
    "Make a part from a short program, kept as one step of the timeline: best for parts with rules (rows, rings and "
    "honeycombs of features, shapes from formulas, families of sizes), where sketches would take many calls. The "
    "language looks like Python and is a small one of its own (no import, no files): READ get_help topic code ONCE "
    "before the first program; it has every word. In short: box(w, d, h) and cylinder(diameter, h) stand centred on "
    "z = 0, rectangle(w, d).extrude(h), a + b, a - b, .move(x=, y=, z=), .turn(angle, \"x\"), .repeat(n, x=), "
    ".fillet(r, \"top\"), thread(\"M6\", 12), screw_hole(\"M4\", 6, \"flat\"), nut_pocket(\"M4\"), gear(24, 2), snap(12, 6), "
    "and at the end make(part). Numbers are mm (units(\"in\") changes that) and degrees. "
    "param(\"width\", 60, \"mm\") makes a value that the person, values and set_model_parameter can change later without "
    "touching the code; use it for every size that matters. body(\"Lid\") and sketch(\"Outline\") look at a body or sketch of "
    "the design as it is before this step (its .size(), .high()...; or cut it, join it); the step follows when that changes. "
    "The result is an ordinary solid: fillet, hole, pattern "
    "and the rest go on from it. A mistake answers with its line; nothing is made then.",
    schema(
        {
            "code": string("the whole program, lines separated by \\n"),
            "step": string("change this Code step (its id) instead of making one; what you leave out stays "
                           "(get_step shows its program)"),
            "values": free_object(
                '{name: value} of the program\'s params: a number (in the unit the program gives it), a formula of '
                'user parameters ("wall * 2"), true / false or a text'
            ),
            "operation": enum(
                ("new_body", "join", "cut", "intersect", "new_component"),
                "what it does with the bodies it touches",
                default="new_body",
            ),
            "body": string("join, cut, intersect: only this body (default: every body it reaches)"),
            "name": string("the name of the new body (join, cut, intersect: of the step)"),
            "saved": string("instead of code: the name of one of the person's own saved programs"),
            "scad": string("instead of code: the text of an OpenSCAD file; it is translated as far as it goes, and the answer "
                           "lists what could not be read"),
            "save_as": string("also keep the program under this name among the person's own programs (Start from in the "
                              "dialog); only when they ask for it"),
            "check": boolean("true: only run it and say what it gives; the design stays as it is", default=False),
        }
    ),
    extra=_extra,
    needs=(),
    title_fn=lambda a: "AI: Code",
    examples=[
        example({"code": PLATE, "name": "Hole strip"}, "a rounded plate with a row of holes"),
        example({"step": "Code1", "values": {"width": 90, "holes": 6}}, "the same plate, longer, six holes"),
        example(
            {"code": "make(cylinder(3.4, 40).move(x=15).repeat_round(6))", "operation": "cut", "body": "Lid"},
            "a ring of six holes cut into the body Lid",
        ),
    ],
)
