# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tools of the GENERATIVE DESIGN workspace: a study is made and set (generative_study), its outcomes worked out
(generate_outcomes), read (list_outcomes) and one of them put into the design (make_outcome). What holds and loads the
part is set with the simulation's own add_constraint, add_load and load_case. The work is in
fission180/ai/actions/generative_actions.py, on the engine of the workspace (fission180/generative.py). Pure Python.
Nothing is offered with READY False (the workspace grey, generative_ui.NOT_YET); the tests switch it on with switch_on()."""

from .kit import angle, array, boolean, enum, length, number, obj, positive, schema, step_ids, string
from .registry import define, example

SIDES = ("+x", "-x", "+y", "-y", "+z", "-z")
AXES = ("x", "y", "z")
READY = False  # (as generative_ui.NOT_YET, which the Claude extension's server does not carry)
_WAITING = []


def _offer(*tool, **more):
    define(*tool, **more) if READY else _WAITING.append((tool, more))


def switch_on():
    """The tools are there although the workspace is grey: for the checks."""
    while _WAITING:
        tool, more = _WAITING.pop(0)
        define(*tool, **more)


def _study(more="default: the newest one"):
    return string("the generative study's id or name (%s)" % more)


def _extra_study(args, problems):
    if "study" in args and "copy_of" in args:
        problems.append("copy_of makes a new study: leave study out")
    if "symmetry_at" in args and not args.get("symmetry"):
        problems.append("symmetry_at says where the planes are: give symmetry too")
    ways = args.get("ways")
    if isinstance(ways, dict) and not ways:
        problems.append("ways: name at least one of unrestricted, print, mill, cut")


_offer(
    "generative_study",
    "Generative Study",
    "simulate",
    "GENERATIVE DESIGN > STUDY > New Study",
    "Make a generative study, or change one (study): parts found between the bodies to keep, drawn first as separate bodies (a "
    "boss round each bolt). Then hold and load the kept bodies with add_constraint and add_load (load_case for more cases), "
    "giving study and, in on, of: the kept body. Each way of making x objective x material becomes an outcome. Next: "
    "generate_outcomes.",
    schema(
        {
            "study": _study("to change; left out: a new one"),
            "copy_of": string("a study to copy, without its outcomes"),
            "name": string("its name"),
            "keep": step_ids("bodies the part must have, untouched"),
            "avoid": array(string(), "bodies to stay out of, such as a tool's room; [] none"),
            "start": string("a body the part is made out of; \"none\": a box round the kept bodies"),
            "lightest": obj(
                {
                    "on": boolean(default=True),
                    "safety_factor": positive("1 to 10, against yield, in every load case; for the stiffest too", default=2),
                    "max_movement": {"type": ["number", "null"], "description": "mm; null: no limit"},
                },
                [],
                "a light part that is strong enough: the lightest of the weights tried (on at first)",
            ),
            "stiffest": obj(
                {
                    "on": boolean(default=True),
                    "mass": {"type": ["number", "null"], "description": "kg; null: 30 % of the space, more if too weak"},
                },
                [],
                "the stiffest part",
            ),
            "ways": obj(
                {
                    "unrestricted": boolean("any shape"),
                    "print": obj(
                        {
                            "up": array(enum(SIDES), "build directions, an outcome each", 1),
                            "angle": angle("flattest overhang printed without support", default=45, minimum=20, maximum=70),
                        },
                        [],
                        "3D print without support inside the part",
                    ),
                    "mill": obj(
                        {
                            "from": array(enum(SIDES), "sides the tool comes from, together", 1),
                            "tool": positive("diameter, mm", default=10),
                            "reach": {"type": ["number", "null"], "description": "mm deep; null: any"},
                        },
                        [],
                        "the tool reaches everything",
                    ),
                    "cut": obj({"along": array(enum(AXES), "an outcome each", 1)}, [],
                               "laser or waterjet: one outline right through"),
                },
                [],
                "how it may be made; replaces the earlier choice",
            ),
            "materials": array(string(), "names; an outcome each; [] the kept bodies' own"),
            "symmetry": array(enum(AXES), "same on both sides across these axes; [] none"),
            "symmetry_at": array({"type": ["number", "null"]}, "[x, y, z] of those planes, mm; null: the middle", 3, 3),
            "room": {"type": ["number", "null"], "description": "mm round the kept bodies without start; null: a fifth of their size"},
            "clearance": length("mm kept free round the avoided bodies"),
            "keep_holes_open": boolean("bolts still go through the kept bodies", default=True),
            "thinnest": {"type": ["number", "null"], "description": "thinnest wall, mm; null: as the detail allows"},
            "detail": enum(("draft", "standard", "fine"), "finer takes many minutes", default="standard"),
        }
    ),
    extra=_extra_study,
    id_base="GenerativeStudy",
    own_id=False,
    title_fn=lambda a: "AI: Generative Study",
    examples=[
        example(
            {"keep": ["Body", "Body001"], "avoid": ["Body002"], "ways": {"unrestricted": True, "print": {"up": ["+z"]}},
             "materials": ["Aluminium 6061"], "lightest": {"safety_factor": 2}},
            "two bosses to join round an obstacle, free and as a 3D print",
        ),
        example({"study": "Generative Study 1", "ways": {"mill": {"from": ["+z", "-z"], "tool": 8}}, "symmetry": ["y"]},
                "the same study for milling from two sides, symmetric"),
    ],
)  # fmt: skip

_offer(
    "generate_outcomes",
    "Generate",
    "simulate",
    "GENERATIVE DESIGN > GENERATE > Generate",
    "Work out the outcomes of a generative study on this computer: one for each way of making, objective and material. Each is "
    "checked at the end with an ordinary Static Stress study of the finished body, and made again a little stronger or lighter "
    "when that check says so. Takes minutes; it goes on after timeout (list_outcomes says how far). It answers when every "
    "outcome's solid is there and can be used; the editable forms follow by themselves (list_outcomes with wait waits for them). check true only says what is "
    "missing and which outcomes there would be. cancel true stops it (during the forms: only them). An outcome that was there for the same choices is "
    "replaced. Not an undo step until an outcome is there.",
    schema(
        {
            "study": _study(),
            "check": boolean("only what is missing and what would be made", default=False),
            "cancel": boolean("stop what is being worked out", default=False),
            "timeout": number("seconds to wait for it", default=900, minimum=0),
        }
    ),
    needs=("design", "solid"),
    title_fn=lambda a: "AI: Generate",
    examples=[example({"check": True}, "is everything there?"), example({"study": "Generative Study 1"}, "all its outcomes")],
)

_offer(
    "list_outcomes",
    "Explore",
    "simulate",
    "GENERATIVE DESIGN > EXPLORE > Explore",
    "The outcomes of a generative study: mass, safety factor, largest movement and stress of its Static Stress check, how well "
    "it can be made, whether it meets today's limits, and the recommended one with the reason. take: which of its two bodies keeps "
    "the limits, the solid or the editable form (each is checked by itself). One that fails is listed but "
    "never recommended; out_of_date: why another part would come out now (generate again). show: outcomes to show side by side in the 3D view.",
    schema(
        {
            "study": _study(),
            "way": enum(("unrestricted", "print", "mill", "cut"), "only this way of making"),
            "material": string("only this material"),
            "meets": boolean("only those that meet what was asked", default=False),
            "wait": number("seconds to wait first for what is still being made, such as the editable forms", default=0, minimum=0),
            "show": array(string(), "up to four outcomes (names) to show side by side; [] the design again", max_items=4),
        }
    ),
    changes=False,
    title_fn=lambda a: "AI: Explore",
    examples=[example({}, "all of them, the recommended first"), example({"show": ["Outcome 1", "Outcome 3"]}, "two side by side")],
)

_offer(
    "make_outcome",
    "Make a Body of an Outcome",
    "simulate",
    "GENERATIVE DESIGN > EXPLORE > Make a Body of It",
    "Put an outcome into the design. as solid: a body with flat and round faces where the kept bodies are, to go on with (holes, "
    "fillets, drawing, export). as form: one to push and pull (edit_form), checked by itself. Never promise a form: only about half of the parts tried so far "
    "gave one, ones with thin or crowded ribs mostly do not, and it is refused with the reason then (list_outcomes says which have one). The solid is always there. "
    "The kept and avoided bodies stay as they are. One undo step.",
    schema(
        {
            "study": _study(),
            "outcome": string("its name, such as Outcome 2 (default: the recommended one)"),
            "as": enum(("solid", "form"), "default: the one that keeps the limits, which list_outcomes calls take; the solid when both do"),
            "hide_kept": boolean("hide the kept bodies: the new body has them in it", default=True),
        }
    ),
    needs=("design", "solid"),
    id_base="Generated",
    title_fn=lambda a: "AI: Make a body of an outcome",
    examples=[example({"outcome": "Outcome 2"}, "a solid body"), example({}, "the recommended one")],
)
