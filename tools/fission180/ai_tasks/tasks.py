# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a beginner types: the tasks of ../ai_try.py, from easy to hard (the last five are the
hardest).

The texts name no tool of Fission 180 (Fission180Tests/unit/test_ai_try.py) and never say how
to do it. `vague`: the person gives no sizes, so the AI has to choose them and say which.
`design`: open at the start; `file`: a file of theirs that is not in Fission 180 yet. How
each is checked stands in checks.py, which the one who plays the model must not read."""

TASKS = [
    {
        "id": "plate",
        "area": "solid",
        "text": "Make me a flat plate, 80 mm long, 50 mm wide and 6 mm thick. It needs a 5 mm "
        "hole in every corner, 8 mm in from both edges.",
    },
    {
        "id": "outline",
        "area": "sketch",
        "text": "I want to laser cut a link. Please draw only its flat outline, no 3D: two holes "
        "of 10 mm, 100 mm apart from middle to middle, and around each hole a round end with a "
        "radius of 15 mm, the two ends joined by straight sides. Lock every size, so that "
        "nothing can move when I drag on it by accident.",
    },
    {
        "id": "tray",
        "area": "parameters",
        "text": "Make me an open box for my screws: on the outside 100 mm long, 60 mm wide and 30 "
        "mm high, with walls and a floor of 2 mm. Later I want to change the length, the width "
        "and the wall by only typing a new number, so call those three Length, Width and Wall.",
    },
    {
        "id": "change",
        "area": "change",
        "design": "Mounting block.FCStd",
        "text": "This is my mounting block. It has to be 10 mm longer, and M6 screws have to fit "
        "through the two holes now, so make them 6.5 mm. Both holes stay as far from their end "
        "as they are, and everything else stays too. Please change what is there instead of "
        "making it new.",
    },
    {
        "id": "pens",
        "area": "solid",
        "vague": True,
        "text": "I would like something for my desk to put my pens in, about ten normal pens. I "
        "will print it on my 3D printer.",
    },
    {
        "id": "drawing",
        "area": "drawing",
        "design": "Stepped plate.FCStd",
        "text": "I need a drawing of this part on an A4 sheet that I can give to a workshop: seen "
        "from the front, from above and from the side, one 3D picture of it, and all the sizes "
        "they need to make it. The part itself must not change.",
    },
    {
        "id": "repair",
        "area": "repair",
        "design": "Cover plate.FCStd",
        "text": "I made this part narrower, from 60 mm to 40 mm, and since then it shows an error "
        "and its round corners are gone. Can you repair it? It has to stay 80 mm long, 40 mm "
        "wide and 15 mm thick, with four nicely round corners, and the 12 mm hole belongs "
        "exactly in the middle.",
    },
    {
        "id": "shelf",
        "area": "sheet metal",
        "vague": True,
        "text": "Can you design a bracket for a small shelf in my workshop, folded from one piece "
        "of sheet metal? It gets screwed to the wall and to the shelf. I also want to see the "
        "flat piece as it is before folding, because that is what I have to order.",
    },
    {
        "id": "cover",
        "area": "plastic",
        "text": "I need a plastic cover for a small circuit board, to be made in a mould. At the "
        "bottom it is 90 x 60 mm on the outside, it is 25 mm high and open underneath, and the "
        "walls and the top are 2 mm thick. The four sides lean in towards the top by 2 degrees, "
        "so that it comes out of the mould. Inside, near each corner, it needs a post hanging "
        "down from the top with a hole of 2.5 mm from below that a screw can bite into, but the "
        "holes must not come out at the top.",
    },
    {
        "id": "lidbox",
        "area": "assembly",
        "vague": True,
        "text": "Make me a small box for spare batteries, with a lid that swings open on a hinge "
        "at the back. The box and the lid are separate parts, and I want to be able to open and "
        "close the lid on the screen.",
    },
    {
        "id": "jar",
        "area": "thread",
        "text": "My jar has a screw thread on its neck, M64 x 4, and 12 mm of the neck goes into "
        "the lid. Make me a lid for it that I can 3D print and really screw on: closed at the "
        "top, 3 mm thick there, and with walls that are nowhere thinner than 2.5 mm. On the "
        "outside it needs grooves or ribs all around, so that wet hands can turn it.",
    },
    {
        "id": "hinge",
        "area": "import",
        "file": "Hinge.step",
        "text": "I got this hinge from a shop as a STEP file: two leaves and a pin. Put it in a "
        "new design and let me open and close it there: one leaf stays where it is, together "
        "with the pin, and the other leaf turns around the pin, from lying open flat to closed, "
        "but no further at either end. And the four screw holes are too small: make them 5 mm "
        "instead of 4 mm.",
    },
    {
        "id": "inches",
        "area": "sketch",
        "text": "I measured an old plate and drew it on paper. Please make it, everything in "
        "inches: 4 long, 2 1/2 wide and 3/8 thick. Seen from above, the top right corner is cut "
        "off at 45 degrees, 1/2 along both sides, and the bottom right corner is round with a "
        "radius of 1/2. On the left are two holes of 17/64 right through, both 1/2 from the left "
        "side, one 3/4 from the bottom and one 3/4 from the top. On the right is a slot right "
        "through, lying along the length, 1 1/4 long from end to end and 5/16 wide, its middle "
        "1 1/4 from the right side and halfway up. When I look up a size later, I want to read "
        "inches.",
    },
    {
        "id": "tinbox",
        "area": "sheet metal",
        "text": "I want to fold a box with a lid from sheet steel of 1 mm. The box is 120 mm "
        "long, 80 mm wide and 40 mm high on the outside and open at the top, and its corners may "
        "stay open. The lid goes over it as on a shoe box: a flat top with a side of 12 mm "
        "hanging down all around, and at most half a millimetre of room between the lid and the "
        "box on each side. Box and lid are two parts, the lid in its place on the box. For the "
        "laser cutter I need the flat shape of both, as they are before folding.",
    },
    {
        "id": "winch",
        "area": "assembly",
        "text": "Make me a model of a small winch: a base plate of 120 x 80 mm, 8 mm thick; two "
        "uprights, 8 mm thick, standing on it with 60 mm between them; a round shaft of 10 mm "
        "that goes through both, with its middle 50 mm above the base plate; a round drum of "
        "40 mm across on the shaft, between the uprights; and a crank at one end of the shaft, "
        "outside. That makes six parts. When I turn the crank, the shaft and the drum have to "
        "turn with it, and everything else stands still. I also need a drawing on A4 with a list of all "
        "the parts.",
    },
]
BY_ID = {task["id"]: task for task in TASKS}
