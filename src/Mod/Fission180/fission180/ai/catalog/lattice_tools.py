# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tool for SOLID > MODIFY > Volumetric Lattice: `lattice` makes one or changes one. The work
is in fission180/ai/actions/lattice_actions.py, on the step the dialog makes (fission180/lattice.py).
Pure Python (the MCP server imports it)."""

from .kit import angle, array, boolean, enum, length, number, obj, positive, schema, selector, string
from .registry import define, example

SHAPES = {
    "gyroid": "Gyroid",
    "schwarz_p": "Schwarz P",
    "schwarz_d": "Schwarz D",
    "cross": "Cross",
    "x_cell": "X-Cell",
    "x_cell_2_5d": "2.5D X-Cell",
    "octet": "Octet",
}
GRADES = ("along", "from_skin", "between_faces")


def _extra(args, problems):
    if "solidity" in args and "thickness" in args:
        problems.append("give solidity or thickness, not both")
    if "body" in args and "lattice" in args:
        problems.append("give body (a new lattice in it) or lattice (one to change), not both")
    if "open_faces" in args and args.get("skin") == 0:
        problems.append("open_faces needs a skin on the others: give skin more than 0, or leave open_faces out")
    if args.get("fill") == "hollow" and any(k in args for k in ("skin", "open_faces", "skin_on")):
        problems.append("fill hollow uses the body's own wall: leave skin, skin_on and open_faces out")
    if "cell_size" in args and "cell_sizes" in args:
        problems.append("give cell_size (one for all) or cell_sizes ([x, y, z]), not both")
    bare = args.get("skin") == 0 or args.get("skin_on") == "none"
    if bare and args.get("blend"):
        problems.append("blend rounds the lattice into the skin: give skin more than 0, or leave blend out")
    drain = args.get("drain")
    if isinstance(drain, dict):
        if bare and drain.get("diameter") != 0:
            problems.append("drain makes holes in the skin; without a skin the lattice is open: leave drain out")
        if drain.get("diameter") == 0 and len(drain) > 1:
            problems.append("drain diameter 0 means no holes: leave faces and at out")
    grade = args.get("grade")
    if isinstance(grade, dict):
        kind = grade.get("kind")
        if kind == "between_faces" and not ("start" in grade and "end" in grade) and "lattice" not in args:
            problems.append("grade between_faces needs start and end (face selectors)")
        if "to_solidity" in grade and "to_thickness" in grade:
            problems.append("grade: give to_solidity or to_thickness, not both")
        if "thickness" in args and "to_solidity" in grade:
            problems.append("grade: with thickness, say to_thickness (not to_solidity)")
        if "solidity" in args and "to_thickness" in grade:
            problems.append("grade: with solidity, say to_solidity (not to_thickness)")
        if kind != "none" and "lattice" not in args and "to_solidity" not in grade and "to_thickness" not in grade:
            problems.append("grade needs to_solidity or to_thickness: the density where the change ends")


define(
    "lattice",
    "Volumetric Lattice",
    "modify",
    "SOLID > MODIFY > Volumetric Lattice",
    "Fill a solid body (or a closed mesh body) with a lattice inside a solid skin: lighter parts for 3D "
    "printing. The outside stays exactly as it is. open_faces leaves the skin away on some faces, skin 0 "
    "everywhere: the lattice then ends in the body's own flat faces and sharp edges. cell_shape gyroid (default; strong every way, "
    "prints without supports), schwarz_p, schwarz_d (walls), cross, x_cell, octet (struts: cubic, body "
    "centred, octet truss) or x_cell_2_5d (standing walls). solidity (percent of the inside that is "
    "filled, met within 2 %) or thickness (mm of the walls or struts). grade changes the density "
    "through the body: along an axis, from_skin inward, or between_faces; to_solidity / to_thickness is "
    "where it ends. blend rounds the corners where the walls or struts meet the skin (such parts crack "
    "there). drain makes a hole into every empty space that is closed all round (resin and powder stay in "
    "otherwise; a gyroid or schwarz has two such spaces, struts one). The result is a MESH body "
    "(closed, for export and mesh_modify); the solid body is used up, so finish fillets, holes and the like first: solid tools refuse a mesh. lattice: the id "
    "of an existing one changes only what you give. estimate true: only says how many triangles it "
    "would have, changes nothing.",
    schema(
        {
            "body": string("the solid or mesh body to fill (default: the only one)"),
            "lattice": string("change this lattice (its id) instead of making one"),
            "fill": enum(("body", "hollow"), "hollow: fill the closed hollow of a shelled body (shell with no "
                         "open face); its own wall stays as it is and is the skin", default="body"),
            "cell_shape": enum(tuple(SHAPES), default="gyroid"),
            "cell_size": positive("the cell's size (mm)", default=6),
            "cell_sizes": array(positive("(mm)"), "the cell's size along x, y and z (mm)", 3, 3),
            "solidity": number("percent of the inside that is filled", default=30, above=0, maximum=99),
            "thickness": positive("instead of solidity: the walls' or struts' thickness (mm)"),
            "grade": obj(
                {
                    "kind": enum(GRADES + ("none",), "how the density changes; none: the same everywhere"),
                    "to_solidity": number("percent where the change ends", above=0, maximum=99),
                    "to_thickness": positive("mm where the change ends"),
                    "axis": enum(("x", "y", "z"), "along: from the body's low end to its high end"),
                    "within": positive("from_skin: how deep the change goes (mm)", default=10),
                    "start": selector("between_faces: where solidity / thickness is met"),
                    "end": selector("between_faces: where to_solidity / to_thickness is met"),
                },
                ["kind"],
                "a density that changes through the body",
            ),
            "skin": number("how thick the solid wall round the lattice is (mm); 0: none, the body's "
                           "faces cut the lattice off", default=1.2, minimum=0),
            "open_faces": selector("faces without that wall: the lattice reaches them and is open there "
                                   "(powder and resin can run out)"),
            "blend": number("the radius with which walls or struts run into the skin (mm); 0: a sharp corner. "
                            "Up to about an eighth of the cell", default=0, minimum=0),
            "drain": obj(
                {
                    "diameter": number("mm; 0: no drain holes (to take them away again)", default=3, minimum=0),
                    "faces": selector("the faces the holes go through (default: into the lowest places)"),
                    "at": array(length(), "a point [x, y, z] the holes should be near to (mm)", 3, 3),
                },
                [],
                "drain holes through the skin; {} for the usual ones. The answer says how many empty spaces there "
                "are and how many stay closed",
            ),
            "skin_on": enum(("all_faces", "open_faces", "none"),
                            "only to change a lattice back: which faces have the wall"),
            "move": array(length(), "the cells moved by [x, y, z] (mm)", 3, 3),
            "turn": array(angle(), "the cells turned about x, then y, then z (degrees)", 3, 3),
            "refinement": enum(("low", "medium", "high"), default="medium"),
            "name": string("the mesh body's name (default: the body's)"),
            "estimate": boolean("true: only how many triangles, nothing is made", default=False),
        },
    ),
    extra=_extra,
    needs=("design",),
    title_fn=lambda a: "AI: Lattice in %s" % (a.get("body") or a.get("lattice") or "the body"),
    examples=[
        example({"body": "Body", "solidity": 25}, "a gyroid filling a quarter of the inside"),
        example(
            {"body": "Body", "cell_shape": "octet", "cell_size": 10, "thickness": 1.5, "skin": 2},
            "a truss of 1.5 mm struts",
        ),
        example(
            {
                "body": "Body",
                "solidity": 40,
                "grade": {"kind": "along", "axis": "z", "to_solidity": 15},
            },
            "denser at the bottom",
        ),
        example(
            {"body": "Body", "solidity": 20, "skin": 2, "open_faces": {"type": "plane", "normal": [0, 0, -1]}},
            "open at the bottom, so that resin or powder runs out",
        ),
        example(
            {"body": "Body", "solidity": 25, "blend": 0.8, "drain": {"diameter": 3}},
            "rounded where the walls meet the skin, with a drain hole into each empty space",
        ),
        example({"lattice": "VolumetricLattice", "solidity": 35}, "change one that is there"),
    ],
)
