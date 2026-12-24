# SPDX-License-Identifier: LGPL-2.1-or-later
"""What people ask an AI, and what plan_approach must (and must never) answer to it: the test
data of test_ai_approach_requests.py, written before the rules were changed for it
(2026-12-22, after blind round 1: 7 of 10 readers were misled by the plan). The rules before
that got 26 of the 64 REQUESTS and 7 of the 24 HELD right.

A row: (the request, what is open, tools the route needs, tools that must not be in it, more)
  what is open   a key of OPEN (the design's facts, as approach_actions reads them)
  needs          "a b|c": a, and b or c
  never          tools that would send the AI the wrong way ("a b")
  more           {"asks": ids of questions that must be asked, "said": ids that must not be
                 (the person said it), "here": True when "Fission 180 has no ..." would be wrong,
                 "not_here": True when it must be said}
"""

NEW = "new_design extrude|revolve|loft|sweep|coil|gear|pipe"  # (a part made from nothing)
EDIT = "get_timeline|inspect_design edit_step"
MAKES = "extrude revolve loft new_design"  # (what an edit, a drawing or a question never makes)


def _solid(label, faces, steps, **more):
    return dict(
        {"id": label.replace(" ", ""), "label": label, "kind": "solid", "faces": faces,
         "steps": steps, "base": "features", "sheet_metal": False, "thin": False,
         "size_mm": [80.0, 60.0, 20.0]}, **more)  # fmt: skip


def _open(**more):
    return dict({"design": True, "gui": False, "name": "Design", "units": "mm"}, **more)


OPEN = {
    "nothing": {"design": False, "gui": False},
    "empty": _open(),
    "block": _open(solids=[_solid("Mounting block", 14, 6)], parameters=2),
    "red": _open(solids=[_solid("Cover plate", 11, 5)], red=[
        {"id": "Fillet1", "name": "Fillet 1", "message": "The edges it rounded are gone."}]),
    "sheet": _open(solids=[_solid("Bracket", 22, 4, sheet_metal=True)]),
    "parts": _open(solids=[_solid("Base", 30, 7), _solid("Arm", 18, 5), _solid("Pin", 5, 2)],
                   components=3),
    "bodies": _open(solids=[_solid("Box", 20, 5), _solid("Lid", 12, 3)]),
    "import": _open(solids=[_solid("Housing", 120, 0, base="import")]),
    "mesh": _open(meshes=[{"id": "Relic", "label": "Relic", "kind": "mesh", "triangles": 8486,
                           "closed": True}]),
}  # fmt: skip

REQUESTS = [
    # -- the ten tasks of blind round 1 (tools/fission180/ai_tasks/tasks.py)
    ("Make me a flat plate, 80 mm long, 50 mm wide and 6 mm thick. It needs a 5 mm hole in every "
     "corner, 8 mm in from both edges.", "nothing", NEW + " create_sketch",
     "sheet_metal_rule flat_pattern", {"said": "main_sizes"}),
    ("I want to laser cut a link. Please draw only its flat outline, no 3D: two holes of 10 mm, "
     "100 mm apart from middle to middle, and around each hole a round end with a radius of 15 "
     "mm, the two ends joined by straight sides. Lock every size, so that nothing can move when "
     "I drag on it by accident.", "nothing", "new_design create_sketch get_sketch",
     "extrude revolve flat_pattern sheet_metal_rule flange", {"said": "main_sizes sheet"}),
    ("Make me an open box for my screws: on the outside 100 mm long, 60 mm wide and 30 mm high, "
     "with walls and a floor of 2 mm. Later I want to change the length, the width and the wall "
     "by only typing a new number, so call those three Length, Width and Wall.", "nothing",
     NEW + " set_parameter shell", "insert_hardware start_rebuild",
     {"said": "main_sizes"}),
    ("This is my mounting block. It has to be 10 mm longer, and M6 screws have to fit through the "
     "two holes now, so make them 6.5 mm. Both holes stay as far from their end as they are, and "
     "everything else stays too. Please change what is there instead of making it new.", "block",
     EDIT + " set_sketch_dimension", MAKES + " insert_hardware", {"said": "main_sizes"}),
    ("I would like something for my desk to put my pens in, about ten normal pens. I will print "
     "it on my 3D printer.", "nothing", NEW + " shell|extrude print_part", "",
     {"asks": "main_sizes"}),
    ("I need a drawing of this part on an A4 sheet that I can give to a workshop: seen from the "
     "front, from above and from the side, one 3D picture of it, and all the sizes they need to "
     "make it. The part itself must not change.", "block",
     "create_drawing add_drawing_view add_drawing_dimension", MAKES + " edit_step",
     {"said": "views", "pdf": True}),
    ("I made this part narrower, from 60 mm to 40 mm, and since then it shows an error and its "
     "round corners are gone. Can you repair it? It has to stay 80 mm long, 40 mm wide and 15 mm "
     "thick, with four nicely round corners, and the 12 mm hole belongs exactly in the middle.",
     "red", "check_design|get_timeline edit_step", MAKES, {}),
    ("Can you design a bracket for a small shelf in my workshop, folded from one piece of sheet "
     "metal? It gets screwed to the wall and to the shelf. I also want to see the flat piece as "
     "it is before folding, because that is what I have to order.", "nothing",
     "new_design sheet_metal_rule flange flat_pattern", "boss lip",
     {"asks": "main_sizes sheet"}),
    ("I need a plastic cover for a small circuit board, to be made in a mould. At the bottom it is "
     "90 x 60 mm on the outside, it is 25 mm high and open underneath, and the walls and the top "
     "are 2 mm thick. The four sides lean in towards the top by 2 degrees, so that it comes out "
     "of the mould. Inside, near each corner, it needs a post hanging down from the top with a "
     "hole of 2.5 mm from below that a screw can bite into, but the holes must not come out at "
     "the top.", "nothing", "new_design extrude shell plastic_rule design_advice",
     "lip snap_fit new_component", {"here": True, "said": "main_sizes walls"}),
    ("Make me a small box for spare batteries, with a lid that swings open on a hinge at the back. "
     "The box and the lid are separate parts, and I want to be able to open and close the lid on "
     "the screen.", "nothing", NEW + " new_component as_built_joint|joint drive_joint", "",
     {"asks": "main_sizes"}),
    # -- changes of what is open
    ("The two holes are too small, make them 8 mm", "block", EDIT, MAKES, {}),
    ("can you make the plate 5 mm thicker please", "block", EDIT, MAKES, {}),
    ("Move the slot 3 mm to the left", "block", EDIT + " set_sketch_dimension", MAKES, {}),
    ("my part is too long, it should be 95 instead of 100", "block", EDIT, MAKES, {}),
    ("Remove the chamfer on top, I don't like it.", "block", "delete_step|suppress_step",
     MAKES, {}),
    ("Same part, but with 4 holes instead of 2.", "block", EDIT, "new_design",
     {}),
    ("round off the sharp edges on the top so I don't cut myself", "block", "fillet",
     "new_design extrude", {}),
    ("Add a 10 mm hole right through the middle", "block", "hole", "new_design", {}),
    ("Change the wall thickness of my box from 2 to 3 mm, the outside stays.", "block", EDIT,
     MAKES, {}),
    ("the lid doesn't fit, it's half a millimetre too wide", "bodies", EDIT, MAKES, {}),
    ("Put a groove around the outside for a rubber band", "block", "", "new_design", {}),
    ("Please engrave my name on the front face", "block", "", "new_design", {}),
    ("Make a copy of this bracket but mirrored", "block", "mirror", "new_design extrude", {}),
    # -- repairs
    ("There are red steps in my timeline, please help", "red", "check_design edit_step", MAKES, {}),
    ("Something broke after I changed the width. Fix it.", "red", "check_design edit_step",
     MAKES, {}),
    ("Why does this say the fillet failed?", "red", "check_design", MAKES, {}),
    ("My STL has holes in it and won't slice, repair it", "mesh", "mesh_prepare|repair_mesh",
     "convert_mesh extrude", {}),
    # -- new parts, in all kinds of words
    ("a phone stand", "nothing", NEW, "", {"asks": "main_sizes"}),
    ("I need a spacer, 20 mm outside, 8.2 inside, 12 high", "nothing", NEW, "",
     {"said": "main_sizes"}),
    ("design a hook I can screw on the wall to hang my bike helmet on", "nothing", NEW,
     "insert_hardware", {"asks": "main_sizes"}),
    ("Can you make a replacement knob for my oven? The shaft is 6 mm with a flat side.", "nothing",
     NEW, "", {}),
    ("Ich brauche eine Halterung 50 x 30 x 5 mm mit zwei Loechern 4 mm", "nothing", "", "", {}),
    ("cable clip for a 7mm cable, stuck under my desk with tape", "nothing", NEW, "", {}),
    ("Make a coaster 100 mm across with a rim, and then a set of six next to each other",
     "nothing", NEW, "", {"said": "main_sizes"}),
    ("a rounded box 60x40x25 with 3 mm walls and a slot in the long side for a cable", "nothing",
     NEW + " shell", "", {"said": "main_sizes"}),
    ("New design please: a 1/4 in thick plate 6 in x 4 in with four 0.25 in holes", "block",
     NEW, "edit_step", {"said": "main_sizes units"}),
    ("I want to make an adapter from a 32 mm hose to a 40 mm hose", "nothing", NEW, "", {}),
    ("Build a gear with 24 teeth, module 1.5, 8 mm thick, for a 6 mm shaft", "nothing",
     "new_design gear", "", {"said": "main_sizes"}),
    ("a planter for my window sill that waters itself", "nothing", NEW, "",
     {"asks": "main_sizes"}),
    # -- drawings
    ("Make a drawing of this with all dimensions so my friend can mill it", "block",
     "create_drawing add_drawing_dimension", MAKES + " cam_setup", {}),
    ("I need the plans for this part on paper", "block", "create_drawing add_drawing_view",
     MAKES, {}),
    ("Technical drawing A3, three views and an isometric, title block with my company name",
     "parts", "create_drawing edit_title_block", MAKES, {"said": "views"}),
    ("exploded drawing with a parts list and balloons", "parts",
     "create_drawing add_drawing_annotation|add_drawing_table", MAKES + " anim_publish_video", {}),
    # -- sheet metal
    ("Sheet metal box 200 x 120 x 60, 1 mm steel, open at the top, corners closed", "nothing",
     "new_design sheet_metal_rule flange", "boss lip", {"said": "main_sizes sheet"}),
    ("Give me the DXF of the unfolded bracket for the laser", "sheet",
     "flat_pattern export_flat_pattern", MAKES, {}),
    ("Add a 15 mm flange on the back edge with two 5 mm holes", "sheet", "flange", "new_design",
     {}),
    ("I have to fold a cover for my fuse box out of 1.5 mm aluminium", "nothing",
     "new_design sheet_metal_rule flange", "boss lip", {"asks": "main_sizes", "here": True}),
    # -- plastic
    ("Housing for my Raspberry Pi, two halves that snap together, injection moulded", "nothing",
     "new_design shell snap_fit plastic_rule", "", {"here": True}),
    ("Is this part ready to be moulded? Check draft and wall thickness.", "block",
     "design_advice", MAKES + " shell", {}),
    ("Add four screw bosses for M3 inside the box", "block", "boss", "new_design", {}),
    # -- assemblies
    ("Let the arm turn around the pin, from 0 to 90 degrees", "parts", "joint|as_built_joint",
     MAKES + " new_component", {"said": "motion"}),
    ("How do I make the lid open and close?", "bodies", "components_from_bodies joint|as_built_joint",
     "new_design", {}),
    ("Do the parts touch each other when it moves?", "parts", "interference", MAKES, {}),
    ("make a door hinge with two leaves and a pin that can turn", "nothing",
     NEW + " new_component as_built_joint|joint", "", {}),
    # -- questions only
    ("How heavy is this in aluminium?", "block", "physical_properties", MAKES + " edit_step", {}),
    ("What is the distance between the two holes?", "block", "measure", MAKES + " edit_step", {}),
    ("What did I do in this design? Explain it to me.", "block",
     "inspect_design|get_timeline|get_design", MAKES, {}),
    ("Will the shelf bracket hold 15 kg?", "block", "create_study solve_study", MAKES, {}),
    ("Can Fission make a circuit board layout?", "nothing", "electronics_design electronics_schematic electronics_board",
     "create_sketch", {"here": True}),
    ("Design a small PCB with an LED and a resistor, 5 V from a 2 pin connector", "nothing",
     "electronics_design electronics_schematic electronics_board electronics_export", "create_sketch", {"here": True}),
    ("open my kicad project and make the gerbers", "nothing", "electronics_design electronics_export", "create_sketch",
     {"here": True}),
    # -- making it
    ("Print this for me in PETG", "block", "print_part", MAKES, {}),
    ("Save it as STEP for the workshop", "block", "export", MAKES, {}),
    ("Mill this out of a block of aluminium on my Shapeoko", "block",
     "cam_setup cam_operation", MAKES, {"said": "machine"}),
    ("turn this scan into something I can edit", "mesh", "convert_mesh|start_rebuild", "", {}),
    ("Make a video of how it goes together", "parts", "anim_storyboard anim_publish_video",
     MAKES, {}),
]  # fmt: skip

HELD = [
    ("Could you stretch my block to 120 mm? Leave the holes alone.", "block", EDIT, MAKES, {}),
    ("The hole should be a bit bigger, 5.5 would be good", "block", EDIT, MAKES, {}),
    ("swap the fillet for a chamfer of the same size", "block", "get_timeline|query_geometry",
     "new_design extrude", {}),
    ("I accidentally deleted the round corners, bring them back with 4 mm", "block", "fillet",
     "new_design extrude", {}),
    ("Everything turned red after I typed a new width, what now?", "red",
     "check_design edit_step", MAKES, {}),
    ("Get rid of the error and keep the size", "red", "check_design edit_step", MAKES, {}),
    ("I'd like a soap dish with drain holes", "nothing", NEW, "", {"asks": "main_sizes"}),
    ("Tube clamp for a 25 mm pipe, two M4 screws, printed", "nothing", NEW, "", {}),
    ("We need a dust cover for the electronics on the robot, 140 by 90 by 40, screwed on with "
     "four M3 screws", "nothing", NEW + " shell", "", {"here": True, "said": "main_sizes"}),
    ("Something to keep my headphones on, for the edge of the table. Table is 28 mm thick.",
     "nothing", NEW, "", {"asks": "main_sizes"}),
    ("a wedge 100 long 30 wide, 20 high at one end and 5 at the other", "nothing", NEW, "",
     {"said": "main_sizes"}),
    ("Just the contour of a gasket, 2D only: 70 x 70 outside, a 45 hole and four 6.5 holes at 52 "
     "mm spacing", "nothing", "new_design create_sketch", "extrude flat_pattern",
     {"said": "main_sizes"}),
    ("Front, top and side view with sizes, as PDF please", "block",
     "create_drawing add_drawing_view", MAKES, {"said": "views", "pdf": True}),
    ("drawing for the welder, all three parts and how they fit", "parts", "create_drawing",
     MAKES, {}),
    ("U-shaped bracket bent from 2 mm stainless, 80 wide, legs 40, 60 between them", "nothing",
     "new_design sheet_metal_rule flange", "boss lip", {"said": "main_sizes sheet"}),
    ("how large is the blank of this part before bending?", "sheet", "flat_pattern", MAKES, {}),
    ("A two-part moulded case for a remote control, 120 x 45 x 22, with room for two AA cells",
     "nothing", "new_design shell plastic_rule", "", {"said": "main_sizes"}),
    ("The drawer should slide out of the cabinet by 300 mm", "parts", "joint|as_built_joint",
     MAKES, {"said": "motion"}),
    ("folding table model: a top and four legs that fold in", "nothing",
     NEW + " new_component as_built_joint|joint", "", {}),
    ("which part is the heaviest", "parts", "physical_properties|inspect_design",
     MAKES + " edit_step", {}),
    ("Is there enough space between the arm and the base?", "parts", "measure|interference",
     MAKES + " edit_step", {}),
    ("can this carry a person of 90 kg", "block", "create_study", MAKES, {}),
    ("Send it to my slicer", "block", "print_part", MAKES, {}),
    ("I got this STEP from the supplier and need the holes 1 mm bigger", "import",
     "press_pull|edit_step|query_geometry", "new_design extrude", {}),
]  # fmt: skip

# Written after the rules were changed, with other words, and measured once before anything was
# done about it: 14 of 22, 6 with the old rules (HELD: 23 of 24, but its author knew what the rules looked for).
AFTER = [
    ("The pocket needs to go 2 mm deeper", "block", EDIT, MAKES, {}),
    ("Reduce the height to 18", "block", EDIT, MAKES, {}),
    ("center the hole on the plate", "block", "get_timeline|set_sketch_dimension", MAKES, {}),
    ("double the thickness of the base", "block", EDIT, MAKES, {}),
    ("take out the two small holes", "block", "delete_step|suppress_step|edit_step", MAKES, {}),
    ("undo my last change", "block", "undo", MAKES, {}),
    ("a dice tower", "nothing", NEW, "", {"asks": "main_sizes"}),
    ("I'm looking for a wall mount for a tablet that is 250 x 175 x 8", "nothing", NEW, "", {}),
    ("Lampshade, 200 mm across at the bottom, 120 at the top, 180 tall, thin wall", "nothing",
     NEW, "", {"said": "main_sizes"}),
    ("can you do a door stop in TPU", "nothing", NEW, "", {"asks": "main_sizes"}),
    ("bearing holder for a 608 bearing with two M5 holes 50 mm apart", "nothing", NEW, "", {}),
    ("a shim, 40 x 40 with a 20 hole, 0.5 mm steel, laser cut", "nothing", "new_design", "",
     {"said": "main_sizes"}),
    ("Document this part for the machinist", "block", "create_drawing", MAKES, {}),
    ("dimensioned sheet of the whole assembly with item numbers", "parts", "create_drawing",
     MAKES, {}),
    ("the wheels need to spin on their axles", "parts", "joint|as_built_joint", MAKES, {}),
    ("Show me the mechanism running through its full range", "parts",
     "drive_joint|anim_storyboard|motion_study", MAKES, {}),
    ("weight and centre of gravity please", "parts", "physical_properties", MAKES, {}),
    ("is anything wrong with my model?", "red", "check_design", MAKES, {}),
    ("half of my timeline is yellow", "red", "check_design", MAKES, {}),
    ("fold line drawing and DXF for this bracket", "sheet", "flat_pattern", "extrude", {}),
    ("bend up a drip tray from 0.8 mm galvanised, 400 x 300, 20 mm sides", "nothing",
     "new_design sheet_metal_rule flange", "boss", {"said": "main_sizes"}),
    ("make the enclosure ready for injection moulding", "block", "design_advice draft",
     "new_design", {}),
]  # fmt: skip

# Longer ones, as a person describes a whole job (the five harder tasks of tools/fission180/ai_try.py
# and ten more). Written after the rules above: those got 1 of the first five right; after they
# were changed for these five, 7 of the other ten at the first try.
LONG = [
    ("My jar has a screw thread on its neck, M64 x 4, and 12 mm of the neck goes into the "
     "lid. Make me a lid for it that I can 3D print and really screw on: closed at the "
     "top, 3 mm thick there, and with walls that are nowhere thinner than 2.5 mm. On the "
     "outside it needs grooves or ribs all around, so that wet hands can turn it.",
     "nothing", NEW + " thread", "ground joint insert_hardware", {}),
    ("I got this hinge from a shop as a STEP file: two leaves and a pin. Put it in a new "
     "design and let me open and close it there: one leaf stays where it is, together with "
     "the pin, and the other leaf turns around the pin, from lying open flat to closed, "
     "but no further at either end. And the four screw holes are too small: make them 5 mm "
     "instead of 4 mm.",
     "nothing", "import_file ground joint|as_built_joint", "create_sketch extrude", {}),
    ("I measured an old plate and drew it on paper. Please make it, everything in inches: "
     "4 long, 2 1/2 wide and 3/8 thick. Seen from above, the top right corner is cut off "
     "at 45 degrees, 1/2 along both sides, and the bottom right corner is round with a "
     "radius of 1/2. On the left are two holes of 17/64 right through, both 1/2 from the "
     "left side, one 3/4 from the bottom and one 3/4 from the top. On the right is a slot "
     "right through, lying along the length, 1 1/4 long from end to end and 5/16 wide, its "
     "middle 1 1/4 from the right side and halfway up. When I look up a size later, I want "
     "to read inches.",
     "nothing", NEW + " hole", "inspect_design revolve", {}),
    ("I want to fold a box with a lid from sheet steel of 1 mm. The box is 120 mm long, 80 "
     "mm wide and 40 mm high on the outside and open at the top, and its corners may stay "
     "open. The lid goes over it as on a shoe box: a flat top with a side of 12 mm hanging "
     "down all around, and at most half a millimetre of room between the lid and the box "
     "on each side. Box and lid are two parts, the lid in its place on the box. For the "
     "laser cutter I need the flat shape of both, as they are before folding.",
     "nothing", "new_design flange flat_pattern", "plastic_rule", {"said": "main_sizes sheet"}),
    ("Make me a model of a small winch: a base plate of 120 x 80 mm, 8 mm thick; two "
     "uprights, 8 mm thick, standing on it with 60 mm between them; a round shaft of 10 mm "
     "that goes through both, with its middle 50 mm above the base plate; a round drum of "
     "40 mm across on the shaft, between the uprights; and a crank at one end of the "
     "shaft, outside. That makes six parts. When I turn the crank, the shaft and the drum "
     "have to turn with it, and everything else stands still. I also need a drawing on A4 "
     "with a list of all the parts.",
     "nothing", NEW + " new_component as_built_joint|joint create_drawing", "", {}),
    ("I have a wooden drawer that is 412 mm wide inside and 300 mm deep. Please design a "
     "divider that I can 3D print in two pieces, 60 mm high and 3 mm thick, with a notch "
     "in the middle so that the two pieces cross each other.",
     "nothing", NEW, "", {}),
    ("My neighbour gave me the STEP file of his lamp foot. Bring it into Fission 180 and "
     "tell me how heavy it would be in aluminium.",
     "nothing", "import_file physical_properties", MAKES.replace(" new_design", ""), {}),
    ("We are building a robot at school. We need a motor mount: a plate of 60 x 60 x 5 "
     "with a hole of 22 mm in the middle and four M3 holes on a circle of 31 mm, and at "
     "one side it goes up as an L, 40 mm high, with two slots of 4 mm for adjusting.",
     "nothing", NEW + " hole", "revolve", {}),
    ("Can you make a small wheel for my trolley? Outside 80 mm, 24 mm wide, with a hub of "
     "30 mm and a hole of 8 mm in it, five spokes, and the rim should be 6 mm thick.",
     "nothing", NEW, "", {}),
    ("I would like a folded tray from 1.5 mm aluminium for my workbench, 300 long, 200 "
     "wide, the sides 30 high, with holes of 5 mm in the back side to hang it on the wall. "
     "Please also give me the DXF for the laser cutter.",
     "nothing", "new_design flange hole flat_pattern export_flat_pattern", "plastic_rule", {}),
    ("Please make a model of a scissor: two equal blades with a hole of 5 mm, a pin "
     "through both, and when I pull on one handle it should turn around the pin.",
     "nothing", NEW + " new_component as_built_joint|joint", "", {}),
    ("I want a lid for a food box, made in a mould from plastic, 150 x 100 mm with round "
     "corners of 15 mm, 12 mm high and 1.8 mm thick, with a rim inside that goes into the "
     "box.",
     "nothing", "new_design extrude shell draft", "flange", {}),
    ("Draw me a flat sheet for a workshop, A3, of a shaft that is 200 mm long: 30 mm "
     "across for the first 80 mm, 25 mm for the next 70 and 20 mm for the rest. The part "
     "does not exist yet, so make that first.",
     "nothing", NEW + " create_drawing", "", {}),
    ("I need a hose nozzle: it starts at 25 mm outside and gets narrower to 12 mm over a "
     "length of 70 mm, the wall is 2 mm everywhere, and at the wide end there is a collar "
     "of 35 mm and 5 mm thick.",
     "nothing", "new_design revolve|loft", "pipe", {}),
    ("Could you make a picture frame for a photo of 10 x 15 cm? The frame is 20 mm wide "
     "and 12 mm deep, and at the back there is a step so that the glass and the photo can "
     "lie in it.",
     "nothing", NEW, "", {}),
]  # fmt: skip


def wrong(row, plan):
    """What is wrong with a plan (approach_core.plan's answer) for a row: [words], [] when
    nothing is."""
    text, _facts, needs, never, more = row
    route = plan.get("route") or []
    named = {r["tool"] for r in route} | set(plan.get("also_consider") or [])
    sure = {r["tool"] for r in route if not r.get("when")}
    found = ["needs %s" % n for n in needs.split() if not named & set(n.split("|"))]
    found += ["must not name %s" % n for n in never.split() if n in sure]
    asked = {q["id"] for q in plan.get("ask_first") or []}
    if asked & {"held", "shaft", "across", "inside", "size", "fit"}:
        asked.add("main_sizes")  # (everyday.THINGS: the same question in words of the thing itself)
    found += ["must ask %s" % q for q in more.get("asks", "").split() if q not in asked]
    found += ["asks %s, which was said" % q for q in more.get("said", "").split() if q in asked]
    not_here = bool(plan.get("not_here"))
    if more.get("here") and not_here:
        found.append("says Fission 180 cannot do it: %s" % plan["not_here"])
    if more.get("not_here") and not not_here:
        found.append("does not say Fission 180 cannot do it")
    if more.get("pdf"):  # (made without the window too: drawing_pdf_plain.py)
        formats = [
            (r.get("args") or {}).get("format") for r in route if r["tool"] == "export_drawing"
        ]
        if "pdf" not in formats:
            found.append("no PDF for the workshop")
    return found
