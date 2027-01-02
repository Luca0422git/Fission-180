# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the FORM tab (form_ui.py), in plain words. See fission180/tips/__init__.py."""

from ..i18n import tr


def _tip(picture, summary, what, steps, tips=()):
    return {"summary": summary, "what": what, "steps": list(steps), "tips": list(tips),
            "picture": "form_%s.png" % picture}  # fmt: skip


_SHAPE = (tr("Set how many faces lie along each side: few faces for soft shapes, more for detail."),
          tr("Click OK, then push and pull it with Edit Form."))  # fmt: skip
_CTRL = tr("Hold Ctrl to pick more, double-click an edge to take its whole loop.")

TIPS = {
    # ---------------------------------------------------------------- CREATE
    "Fission180_FormBox": _tip(
        "box", tr("Makes a box of clay to push and pull into shape."),
        tr("The best start for most forms: a mouse, a handle, a case. The more faces along a side, the "
        "closer the clay stays to the box."),
        [tr("Select a plane and set the length, width and height."), *_SHAPE],
        [tr("Start with few faces: Insert Edge and Subdivide add more where you need them.")]),
    "Fission180_FormPlane": _tip(
        "plane", tr("Makes a flat sheet of clay."),
        tr("Bend it into a seat, a cover or a leaf, then give it a wall with Thicken."),
        [tr("Select a plane and set the length and width."), *_SHAPE],
        [tr("An open form becomes a surface body; Thicken makes it a solid.")]),
    "Fission180_FormCylinder": _tip(
        "cylinder", tr("Makes a cylinder of clay, open at both ends."),
        tr("Good for bottles, cups and grips. Fill Hole closes an end."),
        [tr("Select a plane and set the diameter and height."), *_SHAPE]),
    "Fission180_FormSphere": _tip(
        "sphere", tr("Makes a ball of clay with a pole at the top and the bottom."),
        tr("Its faces run like the lines on a globe. Quadball has no poles and is easier to shape evenly."),
        [tr("Select a plane and set the diameter."), *_SHAPE]),
    "Fission180_FormTorus": _tip(
        "torus", tr("Makes a ring of clay."),
        tr("Good for rings, tyres and curved handles."),
        [tr("Select a plane, set the ring's diameter and the tube's diameter."), *_SHAPE]),
    "Fission180_FormQuadball": _tip(
        "quadball", tr("Makes a ball of clay without poles: every face has four corners."),
        tr("It is smooth everywhere and takes shape evenly. Good for knobs and heads."),
        [tr("Select a plane and set the diameter."), *_SHAPE]),
    "Fission180_FormPipe": _tip(
        "pipe", tr("Makes tubes of clay along sketch lines and joins them where they meet."),
        tr("Draw a skeleton of lines; the pipe follows it. Good for frames, branches and handles."),
        [tr("Draw the lines in a sketch."), tr("Select them and set the diameter."), "Click OK."]),
    "Fission180_FormFace": _tip(
        "face", tr("Draws one clay face, corner by corner."),
        tr("Build a form face by face, or close a gap between corners that are there."),
        [tr("Click the corners one after the other."), "Click OK."]),
    "Fission180_FormExtrude": _tip(
        "extrude", tr("Pulls a sketch curve straight into a clay wall."),
        tr("Open at both ends. Use it for shells that follow an outline."),
        [tr("Select a sketch curve."), tr("Set the distance and the number of faces."), "Click OK."]),
    "Fission180_FormRevolve": _tip(
        "revolve", tr("Turns a sketch curve about an axis into clay."),
        tr("Good for vases, bottles and lamps that you want to bend afterwards."),
        [tr("Select the curve, then the axis."), tr("Set the angle and the number of faces."), "Click OK."]),
    "Fission180_FormSweep": _tip(
        "sweep", tr("Pulls a sketch curve along a path into clay."),
        tr("Good for handles and rails with a shape of their own."),
        [tr("Select the curve, then the path."), tr("Set the number of faces."), "Click OK."]),
    "Fission180_FormLoft": _tip(
        "loft", tr("Runs clay through two or more sketch curves."),
        tr("Draw the outline at several places; the clay joins them smoothly."),
        [tr("Select the curves in their order."), tr("Set the number of faces."), "Click OK."]),
    "Fission180_FormWrapMesh": _tip(
        "wrap_mesh", tr("Lays clay around a scan and pulls it onto it."),
        tr("Turns a scanned or downloaded mesh into a smooth form with few faces, which you can shape, hollow and print. "
        "It says how far the clay lies from the mesh."),
        [tr("Select the mesh body."), tr("Choose how to start and about how many faces."), "Click OK."],
        [tr("Faces over the Mesh follows holes through it; Box and Ball close them."),
         tr("Refine Where Far makes the faces smaller where the clay is further off than the tolerance.")]),
    # ---------------------------------------------------------------- MODIFY
    "Fission180_FormEditForm": _tip(
        "edit_form", tr("Pushes, pulls, turns and scales faces, edges and points."),
        tr("The main tool of the FORM tab. Pick something and drag its handles; the clay round it follows "
        "smoothly."),
        [tr("Click a face, an edge or a point."),
         tr("Drag an arrow to move, a disc to turn, a cube to scale."), tr("Pick the next one, or click OK.")],
        [tr("Hold Alt while you drag an arrow to pull new faces out."),
         tr("Ctrl+Z takes back the last drag; the dialog stays open."),
         tr("Soft Modification takes the clay round about along.")]),
    "Fission180_FormSculpt": _tip(
        "sculpt", tr("Shapes the clay by hand, with brushes."),
        tr("Grab pulls it, Inflate makes it swell, Smooth takes bumps away, Flatten makes a level place, Pinch draws a "
        "sharper line."),
        [tr("Choose a brush, its size and strength."), tr("Press on the clay and drag."), "Click OK."],
        [tr("Ctrl presses in instead of out; Shift smooths meanwhile."), tr("A red ring: the faces are too wide there. Click "
         "Refine Here.")]),
    "Fission180_FormInsertEdge": _tip(
        "insert_edge", tr("Adds an edge beside the picked one."),
        tr("More edges give more detail. An edge close to another one makes the bend there tighter."),
        [tr("Select one or more edges."), tr("Set how far away the new edge lies."), "Click OK."], [_CTRL]),
    "Fission180_FormSubdivide": _tip(
        "subdivide", tr("Cuts the picked faces into smaller ones."),
        tr("Use it where you want to shape something small."),
        [tr("Select the faces."), tr("Set how many faces each one becomes."), "Click OK."]),
    "Fission180_FormInsertPoint": _tip(
        "insert_point", tr("Draws a new edge across faces from point to point."),
        tr("Click places on edges; a new edge joins each two of them."),
        [tr("Click a place on an edge."), tr("Click a place on another edge of the same face."), "Click OK."]),
    "Fission180_FormMergeEdge": _tip(
        "merge_edge", tr("Joins two open edges into one."),
        tr("Closes the gap between two bodies, or between two sides of one."),
        [tr("Select the edges of the first side."), tr("Select the edges of the second side."), "Click OK."],
        [_CTRL]),
    "Fission180_FormBridge": _tip(
        "bridge", tr("Joins two openings, or two sets of faces, with new faces."),
        tr("Makes a handle on a cup or a hole right through a body."),
        [tr("Select the faces or edges of the first side."), tr("Select those of the second side."),
         tr("Set the number of faces and click OK.")],
        [tr("Pick faces on opposite sides of one body to make a hole through it.")]),
    "Fission180_FormFillHole": _tip(
        "fill_hole", tr("Closes an open rim with faces."),
        tr("Closes the end of a cylinder or a gap in a form, so that Finish Form makes a solid."),
        [tr("Select an edge of the rim."), tr("Choose how it is filled."), "Click OK."]),
    "Fission180_FormEraseFill": _tip(
        "erase_fill", tr("Takes faces away and closes the gap in one go."),
        tr("Use it to get rid of a messy or bumpy area."),
        [tr("Select the faces."), "Click OK."]),
    "Fission180_FormWeldVertices": _tip(
        "weld_vertices", tr("Makes one point out of two or more."),
        tr("Closes small gaps and takes out faces that are not needed."),
        [tr("Select the point that moves."), tr("Select the point it goes to."), "Click OK."],
        [tr("Midpoint joins them half way; Weld to Tolerance joins all that lie close together.")]),
    "Fission180_FormUnweldEdges": _tip(
        "unweld_edges", tr("Opens the form along the picked edges."),
        tr("Cuts a slit, or takes a body apart when the edges run all the way round."),
        [tr("Select the edges."), "Click OK."], [_CTRL]),
    "Fission180_FormCrease": _tip(
        "crease", tr("Makes the picked edges sharp."),
        tr("The clay is smooth everywhere until you crease it. Use it for a flat base or a crisp rim."),
        [tr("Select the edges."), "Click OK."], [_CTRL, tr("UnCrease makes them smooth again.")]),
    "Fission180_FormUnCrease": _tip(
        "un_crease", tr("Makes creased edges smooth again."),
        tr("The opposite of Crease."),
        [tr("Select the creased edges."), "Click OK."], [_CTRL]),
    "Fission180_FormBevelEdge": _tip(
        "bevel_edge", tr("Replaces an edge by two, with faces between them."),
        tr("Makes the bend along an edge wider or tighter, without a crease."),
        [tr("Select the edges."), tr("Set where the new edges lie."), "Click OK."], [_CTRL]),
    "Fission180_FormSlideEdge": _tip(
        "slide_edge", tr("Moves edges along the faces beside them."),
        tr("The shape stays nearly as it is; only the edges move. Use it to tidy up or to tighten a bend."),
        [tr("Select the edges."), tr("Set how far they slide."), "Click OK."], [_CTRL]),
    "Fission180_FormSmooth": _tip(
        "smooth", tr("Evens out bumps in the picked faces."),
        tr("Each point goes a little towards the middle of its neighbours."),
        [tr("Select the faces."), tr("Set the smoothing rate."), "Click OK."]),
    "Fission180_FormCylindrify": _tip(
        "cylindrify", tr("Makes the picked faces round, like a cylinder."),
        tr("Use it for a grip, or a hole that a pin has to fit."),
        [tr("Select the faces round the part."), "Click OK."]),
    "Fission180_FormPull": _tip(
        "pull", tr("Moves points onto the surface of another body."),
        tr("Fits a form to a scan or to a part that is there."),
        [tr("Select the points."), tr("Select the body to pull them to."), "Click OK."]),
    "Fission180_FormFlatten": _tip(
        "flatten", tr("Moves the picked points into one plane."),
        tr("Use it for a flat base or a flat side."),
        [tr("Select the points."), tr("Choose the plane, or let the best one be found."), "Click OK."]),
    "Fission180_FormStraighten": _tip(
        "straighten", tr("Moves the picked points into one line."),
        tr("Use it to tidy up an edge that should run straight."),
        [tr("Select the points."), tr("Choose the line, or let the best one be found."), "Click OK."]),
    "Fission180_FormMatch": _tip(
        "match", tr("Fits an open rim to a sketch curve or an edge."),
        tr("The form then meets another part exactly, if you like without a visible seam."),
        [tr("Select the rim's edges."), tr("Select the curve or edge they go to."), "Click OK."]),
    "Fission180_FormInterpolate": _tip(
        "interpolate", tr("Makes the surface go through the control points."),
        tr("The smooth clay lies inside its frame of points; this brings the two together."),
        [tr("Select the body."), tr("Choose which of the two moves."), "Click OK."]),
    "Fission180_FormThicken": _tip(
        "thicken", tr("Gives a sheet of clay a wall."),
        tr("Turns an open form into one with an inside and an outside."),
        [tr("Select the body."), tr("Set the thickness."), tr("Choose how the rim looks and click OK.")]),
    "Fission180_FormFreeze": _tip(
        "freeze", tr("Holds edges and faces where they are."),
        tr("Nothing you do nearby moves them, until you unfreeze them."),
        [tr("Select the faces or edges."), "Click OK."]),
    "Fission180_FormUnFreeze": _tip(
        "un_freeze", tr("Lets frozen edges and faces move again."),
        tr("The opposite of Freeze."),
        [tr("Select the frozen faces or edges."), "Click OK."]),
    "Fission180_FormDelete": _tip(
        "delete", tr("Takes the picked faces, edges or points out."),
        tr("Faces leave a hole; an edge goes and its two faces become one."),
        [tr("Select what has to go."), tr("Press Del, or click OK.")],
        [tr("Fill Hole closes the gap that faces leave.")]),
    # ---------------------------------------------------------------- SYMMETRY
    "Fission180_FormMirrorInternal": _tip(
        "mirror_internal", tr("Makes the two sides of one body move alike."),
        tr("Shape one side and the other follows. A green line shows the middle."),
        [tr("Select a face on one side."), tr("Select the same face on the other side."), "Click OK."]),
    "Fission180_FormCircularInternal": _tip(
        "circular_internal", tr("Makes equal parts round an axis move alike."),
        tr("Shape one petal of a knob and all the others follow."),
        [tr("Select a face."), tr("Select the next face like it, round the axis."), "Click OK."]),
    "Fission180_FormMirrorDuplicate": _tip(
        "mirror_duplicate", tr("Makes a mirrored copy that moves along."),
        tr("Build half of something and get the other half with it."),
        [tr("Select the body."), tr("Select the mirror plane."), "Click OK."],
        [tr("Open edges on the mirror are joined.")]),
    "Fission180_FormCircularDuplicate": _tip(
        "circular_duplicate", tr("Makes copies round an axis that all move alike."),
        tr("Build one part of a wheel or a flower and get them all."),
        [tr("Select the body."), tr("Select the axis and set the quantity."), "Click OK."]),
    "Fission180_FormClearSymmetry": _tip(
        "clear_symmetry", tr("Lets the sides of a body move on their own again."),
        tr("The shape stays as it is; only the link between the sides goes."),
        [tr("Select the body."), "Click OK."]),
    "Fission180_FormIsolateSymmetry": _tip(
        "isolate_symmetry", tr("Takes the picked faces out of the symmetry."),
        tr("Use it for a detail that is on one side only."),
        [tr("Select the faces, edges or points."), "Click OK."]),
    # ---------------------------------------------------------------- UTILITIES
    "Fission180_FormDisplayBox": _tip(
        "display_modes", tr("Shows the plain cage of the form, without smoothing."),
        tr("Quick to draw, and the control points are easy to pick."),
        [tr("Choose UTILITIES > Display Mode > Box, or press Alt+1."),
         tr("Press Alt+3 for the smooth body again.")]),
    "Fission180_FormDisplayFrame": _tip(
        "display_modes", tr("Shows the smooth body with its cage round it."),
        tr("You see which control point does what, and pick the points outside the body."),
        [tr("Choose UTILITIES > Display Mode > Control Frame, or press Alt+2."),
         tr("Press Alt+3 for the smooth body again.")]),
    "Fission180_FormDisplaySmooth": _tip(
        "display_modes", tr("Shows the smooth body, as it will be after Finish Form."),
        tr("The lines on it are the edges you pick."),
        [tr("Choose UTILITIES > Display Mode > Smooth, or press Alt+3."),
         tr("Press Alt+1 or Alt+2 to see the cage.")]),
    "Fission180_FormAnalysis": _tip(
        "analysis", tr("Shows thin walls or tight bends in colours while you shape."),
        tr("See before you print where a wall is too thin (red), where the clay bends too tightly, or how far it lies from "
        "a mesh."),
        [tr("Choose what to show."), tr("Set the number from which it is red."), tr("Click OK: the colours stay on.")],
        [tr("Set it to Nothing to have the clay's own colour back.")]),
    "Fission180_FormRepairBody": _tip(
        "repair_body", tr("Finds places that make trouble, and puts them right."),
        tr("Shows star points and T points, and where the clay goes through itself."),
        [tr("Select the body."), tr("Look at what was found."), tr("Click OK to repair it.")]),
    "Fission180_FormMakeUniform": _tip(
        "make_uniform", tr("Spreads the edges evenly over the body."),
        tr("The shape stays nearly the same; it is easier to shape on, and smoother."),
        [tr("Select the body."), "Click OK."]),
    "Fission180_FormConvert": _tip(
        "convert", tr("Turns faces or a mesh into clay, or clay into a body."),
        tr("Carry on shaping a scan or a solid you have already."),
        [tr("Choose what is turned into what."), tr("Select it."), "Click OK."]),
    "Fission180_FormBetterPerformance": _tip(
        "better_performance", tr("Draws the form quicker and a little less smooth."),
        tr("For forms with very many faces. The finished body is not changed by it."),
        [tr("Choose it to switch it on."), tr("Choose it again to switch it off.")]),
    # ---------------------------------------------------------------- FINISH FORM
    "Fission180_FormFinish": _tip(
        "finish", tr("Turns the clay into ordinary bodies."),
        tr("A closed form becomes a solid, an open one a surface. It is one step in the timeline: "
        "double-click it to shape on."),
        [tr("Click Finish Form."), tr("Go on with Fillet, Hole or a sketch on it.")],
        [tr("Fill Hole closes an open form first, if you want a solid.")]),
    "Fission180_FormCancel": _tip(
        "finish", tr("Leaves the FORM tab without keeping what you did there."),
        tr("The design is as it was before this form was opened."),
        [tr("Choose FINISH FORM > Cancel Form."), tr("Press Ctrl+Z if you want it back after all.")]),
}  # fmt: skip
