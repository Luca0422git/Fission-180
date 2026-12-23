# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tools of the GENERATIVE DESIGN workspace: a study is made and set (generative_study), its outcomes worked out
(generate_outcomes), read (list_outcomes) and one of them put into the design (make_outcome). What holds and loads the
part is set with the simulation's own add_constraint, add_load and load_case. The work is in
fission180/ai/actions/generative_actions.py, on the engine of the workspace (fission180/generative.py). Pure Python."""

from .kit import angle, array, boolean, enum, length, number, obj, positive, schema, step_ids, string
from .registry import define, example

SIDES = ("+x", "-x", "+y", "-y", "+z", "-z")
AXES = ("x", "y", "z")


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


define(
    "generative_study",
    "Generative Study",
    "simulate",
    "GENERATIVE DESIGN > STUDY > New Study",
    "Make a generative study, or change one (study). keep: the bodies the part must have, untouched, such as the bosses round its "
    "bolts; draw them first as separate bodies. avoid: bodies it must stay out of (other parts, the room a tool needs). start: "
    "optional, a body the part is made out of; without it the part may be anywhere in a box round the kept bodies with room mm "
    "more (default a fifth of their size). Then hold and load the kept bodies with add_constraint and add_load (load_case: "
    "several cases), giving study. Every way of making x objective x material is an outcome of its own: ways print with several "
    "build directions gives one each. Next: generate_outcomes.",
    schema(
        {
            "study": _study("give it to change that one; left out: a new study"),
            "copy_of": string("a study to copy, with its constraints and loads, without its outcomes"),
            "name": string("its name"),
            "keep": step_ids("the bodies to keep"),
            "avoid": array(string(), "the bodies to stay out of; [] none"),
            "start": string("the body the part is made out of; \"none\" for none"),
            "lightest": obj(
                {
                    "on": boolean(default=True),
                    "safety_factor": positive("against yield, in every load case", default=2),
                    "max_movement": {"type": ["number", "null"], "description": "mm; null: no limit"},
                },
                [],
                "objective: the lightest part that is strong enough (on at first)",
            ),
            "stiffest": obj(
                {
                    "on": boolean(default=True),
                    "mass": {"type": ["number", "null"], "description": "kg; null: about a third of the space"},
                },
                [],
                "objective: the stiffest part of a given mass",
            ),
            "ways": obj(
                {
                    "unrestricted": boolean("any shape"),
                    "print": obj(
                        {
                            "up": array(enum(SIDES), "build directions, an outcome for each", 1),
                            "angle": angle("the flattest overhang that prints without support", default=45, minimum=20, maximum=70),
                        },
                        [],
                        "3D print without support inside the part",
                    ),
                    "mill": obj(
                        {
                            "from": array(enum(SIDES), "the sides the tool comes from, all used on one part", 1),
                            "tool": positive("its diameter (mm)", default=10),
                            "reach": {"type": ["number", "null"], "description": "mm the cutter reaches; null: as deep as needed"},
                        },
                        [],
                        "milling: nothing is hidden from the tool",
                    ),
                    "cut": obj({"along": array(enum(AXES), "cutting directions, an outcome for each", 1)}, [],
                               "laser or waterjet: the same outline all the way through"),
                },
                [],
                "how it may be made; replaces what was chosen before",
            ),
            "materials": array(string(), "materials by name; an outcome for each; [] the kept bodies' own"),
            "symmetry": array(enum(AXES), "the same on both sides across these axes; [] none"),
            "symmetry_at": array({"type": ["number", "null"]}, "[x, y, z] where those planes are (mm); null: the middle", 3, 3),
            "room": {"type": ["number", "null"], "description": "mm of room round the kept bodies when there is no start; null: a fifth of their size"},
            "clearance": length("mm that also stays free round the avoided bodies"),
            "keep_holes_open": boolean("the round holes of the kept bodies stay free all the way (a bolt goes through)", default=True),
            "thinnest": {"type": ["number", "null"], "description": "no wall thinner than this (mm); null: as fine as the detail allows"},
            "detail": enum(("draft", "standard", "fine"), "finer takes longer: minutes, not seconds", default="standard"),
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

define(
    "generate_outcomes",
    "Generate",
    "simulate",
    "GENERATIVE DESIGN > GENERATE > Generate",
    "Work out the outcomes of a generative study on this computer: one for each way of making, objective and material. Each is "
    "checked at the end with an ordinary Static Stress study of the finished body, and made again a little stronger or lighter "
    "when that check says so. Takes minutes; it goes on after timeout (list_outcomes says how far). check true only says what is "
    "missing and which outcomes there would be. cancel true stops it. An outcome that was there for the same choices is "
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

define(
    "list_outcomes",
    "Explore",
    "simulate",
    "GENERATIVE DESIGN > EXPLORE > Explore",
    "The outcomes of a generative study: mass, safety factor, largest movement and stress of its Static Stress check, how well "
    "it can be made, whether it meets what was asked, and the recommended one with the reason. One that fails is listed but "
    "never recommended; out_of_date: the study or a body was changed since. show: outcomes to show side by side in the 3D view.",
    schema(
        {
            "study": _study(),
            "way": enum(("unrestricted", "print", "mill", "cut"), "only this way of making"),
            "material": string("only this material"),
            "meets": boolean("only those that meet what was asked", default=False),
            "show": array(string(), "up to four outcomes (names) to show side by side; [] the design again", max_items=4),
        }
    ),
    changes=False,
    title_fn=lambda a: "AI: Explore",
    examples=[example({}, "all of them, the recommended first"), example({"show": ["Outcome 1", "Outcome 3"]}, "two side by side")],
)

define(
    "make_outcome",
    "Make a Body of an Outcome",
    "simulate",
    "GENERATIVE DESIGN > EXPLORE > Make a Body of It",
    "Put an outcome into the design. as solid: a body with flat and round faces where the kept bodies are, to go on with (holes, "
    "fillets, drawing, export). as form: a smooth form that can be pushed and pulled (edit_form), the kept bodies' faces exact on "
    "top. The kept and avoided bodies stay as they are. One undo step.",
    schema(
        {
            "study": _study(),
            "outcome": string("its name, such as Outcome 2 (default: the recommended one)"),
            "as": enum(("solid", "form"), default="solid"),
            "hide_kept": boolean("hide the kept bodies: the new body has them in it", default=True),
        }
    ),
    needs=("design", "solid"),
    id_base="Generated",
    title_fn=lambda a: "AI: Make a body of an outcome",
    examples=[example({"outcome": "Outcome 2"}, "a solid body"), example({"as": "form"}, "the recommended one as a form")],
)
