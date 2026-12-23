# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the FORM tab (form_ui.py), in plain words. See fission180/tips/__init__.py."""


def _tip(picture, summary, what, steps, tips=()):
    return {"summary": summary, "what": what, "steps": list(steps), "tips": list(tips),
            "picture": "form_%s.png" % picture}  # fmt: skip


_SHAPE = ("Set how many faces lie along each side: few faces for soft shapes, more for detail.",
          "Click OK, then push and pull it with Edit Form.")  # fmt: skip
_CTRL = "Hold Ctrl to pick more, double-click an edge to take its whole loop."

TIPS = {
    # ---------------------------------------------------------------- CREATE
    "Fission180_FormBox": _tip(
        "box", "Makes a box of clay to push and pull into shape.",
        "The best start for most forms: a mouse, a handle, a case. The more faces along a side, the "
        "closer the clay stays to the box.",
        ["Select a plane and set the length, width and height.", *_SHAPE],
        ["Start with few faces: Insert Edge and Subdivide add more where you need them."]),
    "Fission180_FormPlane": _tip(
        "plane", "Makes a flat sheet of clay.",
        "Bend it into a seat, a cover or a leaf, then give it a wall with Thicken.",
        ["Select a plane and set the length and width.", *_SHAPE],
        ["An open form becomes a surface body; Thicken makes it a solid."]),
    "Fission180_FormCylinder": _tip(
        "cylinder", "Makes a cylinder of clay, open at both ends.",
        "Good for bottles, cups and grips. Fill Hole closes an end.",
        ["Select a plane and set the diameter and height.", *_SHAPE]),
    "Fission180_FormSphere": _tip(
        "sphere", "Makes a ball of clay with a pole at the top and the bottom.",
        "Its faces run like the lines on a globe. Quadball has no poles and is easier to shape evenly.",
        ["Select a plane and set the diameter.", *_SHAPE]),
    "Fission180_FormTorus": _tip(
        "torus", "Makes a ring of clay.",
        "Good for rings, tyres and curved handles.",
        ["Select a plane, set the ring's diameter and the tube's diameter.", *_SHAPE]),
    "Fission180_FormQuadball": _tip(
        "quadball", "Makes a ball of clay without poles: every face has four corners.",
        "It is smooth everywhere and takes shape evenly. Good for knobs and heads.",
        ["Select a plane and set the diameter.", *_SHAPE]),
    "Fission180_FormPipe": _tip(
        "pipe", "Makes tubes of clay along sketch lines and joins them where they meet.",
        "Draw a skeleton of lines; the pipe follows it. Good for frames, branches and handles.",
        ["Draw the lines in a sketch.", "Select them and set the diameter.", "Click OK."]),
    "Fission180_FormFace": _tip(
        "face", "Draws one clay face, corner by corner.",
        "Build a form face by face, or close a gap between corners that are there.",
        ["Click the corners one after the other.", "Click OK."]),
    "Fission180_FormExtrude": _tip(
        "extrude", "Pulls a sketch curve straight into a clay wall.",
        "Open at both ends. Use it for shells that follow an outline.",
        ["Select a sketch curve.", "Set the distance and the number of faces.", "Click OK."]),
    "Fission180_FormRevolve": _tip(
        "revolve", "Turns a sketch curve about an axis into clay.",
        "Good for vases, bottles and lamps that you want to bend afterwards.",
        ["Select the curve, then the axis.", "Set the angle and the number of faces.", "Click OK."]),
    "Fission180_FormSweep": _tip(
        "sweep", "Pulls a sketch curve along a path into clay.",
        "Good for handles and rails with a shape of their own.",
        ["Select the curve, then the path.", "Set the number of faces.", "Click OK."]),
    "Fission180_FormLoft": _tip(
        "loft", "Runs clay through two or more sketch curves.",
        "Draw the outline at several places; the clay joins them smoothly.",
        ["Select the curves in their order.", "Set the number of faces.", "Click OK."]),
    "Fission180_FormWrapMesh": _tip(
        "wrap_mesh", "Lays clay around a scan and pulls it onto it.",
        "Turns a scanned or downloaded mesh into a smooth form with few faces, which you can shape, hollow and print. "
        "It says how far the clay lies from the mesh.",
        ["Select the mesh body.", "Choose how to start and about how many faces.", "Click OK."],
        ["Faces over the Mesh follows holes through it; Box and Ball close them.",
         "Refine Where Far makes the faces smaller where the clay is further off than the tolerance."]),
    # ---------------------------------------------------------------- MODIFY
    "Fission180_FormEditForm": _tip(
        "edit_form", "Pushes, pulls, turns and scales faces, edges and points.",
        "The main tool of the FORM tab. Pick something and drag its handles; the clay round it follows "
        "smoothly.",
        ["Click a face, an edge or a point.",
         "Drag an arrow to move, a disc to turn, a cube to scale.", "Pick the next one, or click OK."],
        ["Hold Alt while you drag an arrow to pull new faces out.",
         "Ctrl+Z takes back the last drag; the dialog stays open.",
         "Soft Modification takes the clay round about along."]),
    "Fission180_FormSculpt": _tip(
        "sculpt", "Shapes the clay by hand, with brushes.",
        "Grab pulls it, Inflate makes it swell, Smooth takes bumps away, Flatten makes a level place, Pinch draws a "
        "sharper line.",
        ["Choose a brush, its size and strength.", "Press on the clay and drag.", "Click OK."],
        ["Ctrl presses in instead of out; Shift smooths meanwhile.", "A red ring: the faces are too wide there. Click "
         "Refine Here."]),
    "Fission180_FormInsertEdge": _tip(
        "insert_edge", "Adds an edge beside the picked one.",
        "More edges give more detail. An edge close to another one makes the bend there tighter.",
        ["Select one or more edges.", "Set how far away the new edge lies.", "Click OK."], [_CTRL]),
    "Fission180_FormSubdivide": _tip(
        "subdivide", "Cuts the picked faces into smaller ones.",
        "Use it where you want to shape something small.",
        ["Select the faces.", "Set how many faces each one becomes.", "Click OK."]),
    "Fission180_FormInsertPoint": _tip(
        "insert_point", "Draws a new edge across faces from point to point.",
        "Click places on edges; a new edge joins each two of them.",
        ["Click a place on an edge.", "Click a place on another edge of the same face.", "Click OK."]),
    "Fission180_FormMergeEdge": _tip(
        "merge_edge", "Joins two open edges into one.",
        "Closes the gap between two bodies, or between two sides of one.",
        ["Select the edges of the first side.", "Select the edges of the second side.", "Click OK."],
        [_CTRL]),
    "Fission180_FormBridge": _tip(
        "bridge", "Joins two openings, or two sets of faces, with new faces.",
        "Makes a handle on a cup or a hole right through a body.",
        ["Select the faces or edges of the first side.", "Select those of the second side.",
         "Set the number of faces and click OK."],
        ["Pick faces on opposite sides of one body to make a hole through it."]),
    "Fission180_FormFillHole": _tip(
        "fill_hole", "Closes an open rim with faces.",
        "Closes the end of a cylinder or a gap in a form, so that Finish Form makes a solid.",
        ["Select an edge of the rim.", "Choose how it is filled.", "Click OK."]),
    "Fission180_FormEraseFill": _tip(
        "erase_fill", "Takes faces away and closes the gap in one go.",
        "Use it to get rid of a messy or bumpy area.",
        ["Select the faces.", "Click OK."]),
    "Fission180_FormWeldVertices": _tip(
        "weld_vertices", "Makes one point out of two or more.",
        "Closes small gaps and takes out faces that are not needed.",
        ["Select the point that moves.", "Select the point it goes to.", "Click OK."],
        ["Midpoint joins them half way; Weld to Tolerance joins all that lie close together."]),
    "Fission180_FormUnweldEdges": _tip(
        "unweld_edges", "Opens the form along the picked edges.",
        "Cuts a slit, or takes a body apart when the edges run all the way round.",
        ["Select the edges.", "Click OK."], [_CTRL]),
    "Fission180_FormCrease": _tip(
        "crease", "Makes the picked edges sharp.",
        "The clay is smooth everywhere until you crease it. Use it for a flat base or a crisp rim.",
        ["Select the edges.", "Click OK."], [_CTRL, "UnCrease makes them smooth again."]),
    "Fission180_FormUnCrease": _tip(
        "un_crease", "Makes creased edges smooth again.",
        "The opposite of Crease.",
        ["Select the creased edges.", "Click OK."], [_CTRL]),
    "Fission180_FormBevelEdge": _tip(
        "bevel_edge", "Replaces an edge by two, with faces between them.",
        "Makes the bend along an edge wider or tighter, without a crease.",
        ["Select the edges.", "Set where the new edges lie.", "Click OK."], [_CTRL]),
    "Fission180_FormSlideEdge": _tip(
        "slide_edge", "Moves edges along the faces beside them.",
        "The shape stays nearly as it is; only the edges move. Use it to tidy up or to tighten a bend.",
        ["Select the edges.", "Set how far they slide.", "Click OK."], [_CTRL]),
    "Fission180_FormSmooth": _tip(
        "smooth", "Evens out bumps in the picked faces.",
        "Each point goes a little towards the middle of its neighbours.",
        ["Select the faces.", "Set the smoothing rate.", "Click OK."]),
    "Fission180_FormCylindrify": _tip(
        "cylindrify", "Makes the picked faces round, like a cylinder.",
        "Use it for a grip, or a hole that a pin has to fit.",
        ["Select the faces round the part.", "Click OK."]),
    "Fission180_FormPull": _tip(
        "pull", "Moves points onto the surface of another body.",
        "Fits a form to a scan or to a part that is there.",
        ["Select the points.", "Select the body to pull them to.", "Click OK."]),
    "Fission180_FormFlatten": _tip(
        "flatten", "Moves the picked points into one plane.",
        "Use it for a flat base or a flat side.",
        ["Select the points.", "Choose the plane, or let the best one be found.", "Click OK."]),
    "Fission180_FormStraighten": _tip(
        "straighten", "Moves the picked points into one line.",
        "Use it to tidy up an edge that should run straight.",
        ["Select the points.", "Choose the line, or let the best one be found.", "Click OK."]),
    "Fission180_FormMatch": _tip(
        "match", "Fits an open rim to a sketch curve or an edge.",
        "The form then meets another part exactly, if you like without a visible seam.",
        ["Select the rim's edges.", "Select the curve or edge they go to.", "Click OK."]),
    "Fission180_FormInterpolate": _tip(
        "interpolate", "Makes the surface go through the control points.",
        "The smooth clay lies inside its frame of points; this brings the two together.",
        ["Select the body.", "Choose which of the two moves.", "Click OK."]),
    "Fission180_FormThicken": _tip(
        "thicken", "Gives a sheet of clay a wall.",
        "Turns an open form into one with an inside and an outside.",
        ["Select the body.", "Set the thickness.", "Choose how the rim looks and click OK."]),
    "Fission180_FormFreeze": _tip(
        "freeze", "Holds edges and faces where they are.",
        "Nothing you do nearby moves them, until you unfreeze them.",
        ["Select the faces or edges.", "Click OK."]),
    "Fission180_FormUnFreeze": _tip(
        "un_freeze", "Lets frozen edges and faces move again.",
        "The opposite of Freeze.",
        ["Select the frozen faces or edges.", "Click OK."]),
    "Fission180_FormDelete": _tip(
        "delete", "Takes the picked faces, edges or points out.",
        "Faces leave a hole; an edge goes and its two faces become one.",
        ["Select what has to go.", "Press Del, or click OK."],
        ["Fill Hole closes the gap that faces leave."]),
    # ---------------------------------------------------------------- SYMMETRY
    "Fission180_FormMirrorInternal": _tip(
        "mirror_internal", "Makes the two sides of one body move alike.",
        "Shape one side and the other follows. A green line shows the middle.",
        ["Select a face on one side.", "Select the same face on the other side.", "Click OK."]),
    "Fission180_FormCircularInternal": _tip(
        "circular_internal", "Makes equal parts round an axis move alike.",
        "Shape one petal of a knob and all the others follow.",
        ["Select a face.", "Select the next face like it, round the axis.", "Click OK."]),
    "Fission180_FormMirrorDuplicate": _tip(
        "mirror_duplicate", "Makes a mirrored copy that moves along.",
        "Build half of something and get the other half with it.",
        ["Select the body.", "Select the mirror plane.", "Click OK."],
        ["Open edges on the mirror are joined."]),
    "Fission180_FormCircularDuplicate": _tip(
        "circular_duplicate", "Makes copies round an axis that all move alike.",
        "Build one part of a wheel or a flower and get them all.",
        ["Select the body.", "Select the axis and set the quantity.", "Click OK."]),
    "Fission180_FormClearSymmetry": _tip(
        "clear_symmetry", "Lets the sides of a body move on their own again.",
        "The shape stays as it is; only the link between the sides goes.",
        ["Select the body.", "Click OK."]),
    "Fission180_FormIsolateSymmetry": _tip(
        "isolate_symmetry", "Takes the picked faces out of the symmetry.",
        "Use it for a detail that is on one side only.",
        ["Select the faces, edges or points.", "Click OK."]),
    # ---------------------------------------------------------------- UTILITIES
    "Fission180_FormDisplayBox": _tip(
        "display_modes", "Shows the plain cage of the form, without smoothing.",
        "Quick to draw, and the control points are easy to pick.",
        ["Choose UTILITIES > Display Mode > Box, or press Alt+1.",
         "Press Alt+3 for the smooth body again."]),
    "Fission180_FormDisplayFrame": _tip(
        "display_modes", "Shows the smooth body with its cage round it.",
        "You see which control point does what, and pick the points outside the body.",
        ["Choose UTILITIES > Display Mode > Control Frame, or press Alt+2.",
         "Press Alt+3 for the smooth body again."]),
    "Fission180_FormDisplaySmooth": _tip(
        "display_modes", "Shows the smooth body, as it will be after Finish Form.",
        "The lines on it are the edges you pick.",
        ["Choose UTILITIES > Display Mode > Smooth, or press Alt+3.",
         "Press Alt+1 or Alt+2 to see the cage."]),
    "Fission180_FormAnalysis": _tip(
        "analysis", "Shows thin walls or tight bends in colours while you shape.",
        "See before you print where a wall is too thin (red), where the clay bends too tightly, or how far it lies from "
        "a mesh.",
        ["Choose what to show.", "Set the number from which it is red.", "Click OK: the colours stay on."],
        ["Set it to Nothing to have the clay's own colour back."]),
    "Fission180_FormRepairBody": _tip(
        "repair_body", "Finds places that make trouble, and puts them right.",
        "Shows star points and T points, and where the clay goes through itself.",
        ["Select the body.", "Look at what was found.", "Click OK to repair it."]),
    "Fission180_FormMakeUniform": _tip(
        "make_uniform", "Spreads the edges evenly over the body.",
        "The shape stays nearly the same; it is easier to shape on, and smoother.",
        ["Select the body.", "Click OK."]),
    "Fission180_FormConvert": _tip(
        "convert", "Turns faces or a mesh into clay, or clay into a body.",
        "Carry on shaping a scan or a solid you have already.",
        ["Choose what is turned into what.", "Select it.", "Click OK."]),
    "Fission180_FormBetterPerformance": _tip(
        "better_performance", "Draws the form quicker and a little less smooth.",
        "For forms with very many faces. The finished body is not changed by it.",
        ["Choose it to switch it on.", "Choose it again to switch it off."]),
    # ---------------------------------------------------------------- FINISH FORM
    "Fission180_FormFinish": _tip(
        "finish", "Turns the clay into ordinary bodies.",
        "A closed form becomes a solid, an open one a surface. It is one step in the timeline: "
        "double-click it to shape on.",
        ["Click Finish Form.", "Go on with Fillet, Hole or a sketch on it."],
        ["Fill Hole closes an open form first, if you want a solid."]),
    "Fission180_FormCancel": _tip(
        "finish", "Leaves the FORM tab without keeping what you did there.",
        "The design is as it was before this form was opened.",
        ["Choose FINISH FORM > Cancel Form.", "Press Ctrl+Z if you want it back after all."]),
}  # fmt: skip
