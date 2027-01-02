# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltips of the SOLID tab (builder tips-solid, wave 8).

One entry per ribbon command of the SOLID tab (CREATE, MODIFY, ASSEMBLE, CONSTRUCT, INSPECT,
INSERT, SELECT), keyed by the first command id of its ribbon item (ribbon_config.py). The
texts describe what Fission 180's own dialogs do (read from each command's *_ui.py and tried
in the app), in plain words; the format is checked by the loader (tips/__init__.py) and by
Fission180Tests/unit/test_tips.py:

  summary  one sentence, at most 110 characters (the small tooltip)
  what     what it does and when to use it, 1 to 3 sentences, at most 400 characters
  steps    2 to 6 short steps, each at most 120 characters
  tips     0 to 3 short hints
  picture  the file in fission180/icons/tips/ (640 x 400 PNG: see tips/__init__.py), made by
           tools/fission180/tip_pictures_solid.py

Pure data: no FreeCAD, no Qt.
"""

from ..i18n import tr

TIPS = {
    # ------------------------------------------------------------------ CREATE
    "Fission180_NewSketch": {
        "summary": tr("Starts a flat 2D sketch on a plane or a flat face: the drawing most solids "
        "start from."),
        "what": tr("Opens a sketch on one of the three origin planes or on a flat face of the part "
        "and shows the SKETCH tab. Draw lines, rectangles and circles there and give them sizes; "
        "after Finish Sketch, Extrude or Revolve turns the closed areas into solids."),
        "steps": [
            tr("Click Create Sketch."),
            tr("Click one of the big origin squares, or a flat face of the part."),
            tr("Draw with the SKETCH tools: L for a line, R for a rectangle, C for a circle."),
            tr("Give the curves sizes with Sketch Dimension (D)."),
            tr("Click Finish Sketch to go back to the SOLID tab."),
        ],
        "tips": [
            tr("A plane or flat face selected before Create Sketch is used at once."),
            tr("Closed areas of a sketch are shaded blue: Extrude (E) can pick them."),
        ],
        "picture": "solid_create_sketch.png",
    },
    "Fission180_CreateForm": {
        "summary": tr("Shapes a body like clay, by pushing and pulling its faces, edges and points."),
        "what": tr("Opens the FORM tab for soft shapes that sketches cannot make: a mouse, a grip, a "
        "figure. Finish Form turns the clay into an ordinary body."),
        "steps": [
            tr("Click Create Form: the FORM tab opens."),
            tr("Make a Box, a Cylinder or another start shape."),
            tr("Click Edit Form, pick a face and drag its arrows."),
            tr("Click Finish Form."),
        ],
        "tips": [tr("Double-click the Form step in the timeline to go on shaping it.")],
        "picture": "form_create.png",
    },
    "Fission180_Derive": {
        "summary": tr("Passes bodies, sketches, planes and parameters of this design on to another "
        "design, linked."),
        "what": tr("Copies what you tick into a new or an existing design and keeps it linked to this "
        "one. When this design is saved again the copy shows as out of date, and Update Derive "
        "brings the changes over. Use it to start a part from a shared layout or a skeleton."),
        "steps": [
            tr("Save this design first: the link is kept through its file."),
            tr("Select what to pass on (or nothing), then click Derive."),
            tr("Tick the bodies, sketches, planes and parameters to take along."),
            tr("Choose the Destination: New Design or Existing Design."),
            tr("Click OK: the other design gets one Derive step in its timeline."),
        ],
        "tips": [
            tr("In the other design, right-click the Derive step > Update Derive after a change here."),
            tr("Break Link in the Derive dialog keeps the objects but drops the link."),
        ],
        "picture": "solid_derive.png",
    },
    "Fission180_Extrude": {
        "summary": tr("Gives a closed sketch area or a flat face a depth: adds a solid, or cuts into "
        "the part."),
        "what": tr("The most used tool: it pushes sketch areas or flat faces out by a distance. It "
        "can add to the body (Join), take material away (Cut), keep the overlap (Intersect) or "
        "make a New Body; dragging into the part switches to Cut by itself. One Side, Two Sides "
        "or Symmetric, a Distance, To Object or All, and a taper angle."),
        "steps": [
            tr("Press E (or click Extrude)."),
            tr("Click inside the shaded sketch areas or on flat faces (click one again to drop it)."),
            tr("Drag the blue arrow, or type the Distance."),
            tr("Change Direction, Extent or Operation if the automatic choice is not what you want."),
            "Click OK.",
        ],
        "tips": [
            tr("A sketch just finished with one closed area is picked by itself."),
            tr("Type Thin Extrude makes a wall along the outline instead of a full solid."),
            tr("Double-click the Extrude in the timeline to change it later."),
        ],
        "picture": "solid_extrude.png",
    },
    "Fission180_Revolve": {
        "summary": tr("Turns a sketch area or a flat face around an axis: knobs, bottles, wheels, "
        "grooves."),
        "what": tr("Sweeps the profile round a line: a sketch line, a straight edge of the part or "
        "one of the coloured origin axes. A Partial angle, To an object or a Full turn; One Side, "
        "Two Sides or Symmetric; Join, Cut, Intersect or New Body (turning into the part switches "
        "to Cut)."),
        "steps": [
            tr("Sketch half of the shape's outline next to the line it turns about."),
            tr("Click Revolve and click inside the sketch area."),
            tr("Click the axis: a sketch line, an edge or one of the red, green or blue origin axes."),
            tr("Drag the blue handle or type the Angle (Type Full for a whole turn)."),
            "Click OK.",
        ],
        "tips": [
            tr("The profile must stay on one side of the axis."),
            tr("Profile and axis can be picked in either order."),
        ],
        "picture": "solid_revolve.png",
    },
    "Fission180_Sweep": {
        "summary": tr("Carries a profile along a path: handles, bent tubes, curved rails."),
        "what": tr("Moves a closed sketch area along a path of sketch curves or part edges and keeps "
        "everything it passes through. A guide rail or a guide surface can steer its size and "
        "angle; Distance, Taper Angle and Twist Angle shape it further. Join, Cut, Intersect or "
        "New Body."),
        "steps": [
            tr("Sketch the profile, and the path in a sketch that crosses the profile's plane."),
            tr("Click Sweep and click inside the profile."),
            tr("Click the path (Chain Selection takes the curves joined to it in one click)."),
            tr("Set Distance, Taper or Twist if needed, and the Operation."),
            "Click OK.",
        ],
        "tips": [
            tr("For a plain round tube along a path, Pipe is quicker."),
            tr("Type Path + Guide Rail lets a second curve stretch the profile."),
        ],
        "picture": "solid_sweep.png",
    },
    "Fission180_Loft": {
        "summary": tr("Blends smoothly through two or more profiles, for example from a square to a "
        "circle."),
        "what": tr("Joins profiles in the order you click them: sketch areas, flat faces, or a sketch "
        "point at either end for a dome or a cone. Rails or a centerline guide the sides, Closed "
        "loops back to the first profile, and the end conditions set how it leaves the first "
        "profile and meets the last."),
        "steps": [
            tr("Sketch each profile on its own plane (Offset Plane stacks planes)."),
            tr("Click Loft."),
            tr("Click the profiles in order, from first to last."),
            tr("Optionally click the Rails box and pick curves the sides must follow."),
            tr("Pick the Operation and click OK."),
        ],
        "tips": [
            tr("Move a profile up or down, or take it out, with the buttons beside the list."),
            tr("Profiles with the same number of corners give the cleanest sides."),
        ],
        "picture": "solid_loft.png",
    },
    "Fission180_Rib": {
        "summary": tr("Adds a thin supporting wall from an open sketch line to the part, like a "
        "corner gusset."),
        "what": tr("Turns an open sketch curve into a wall of the Thickness that fills, in the sketch "
        "plane, from the curve down to the part (To Next) or to a set Depth. Use it to stiffen "
        "corners, bosses and brackets."),
        "steps": [
            tr("Sketch an open line where the rib goes, on a plane through the part."),
            tr("Click Rib and click the line."),
            tr("Set the Thickness: Symmetric about the line, or One Side (Flip Side for the other "
            "side)."),
            tr("Choose Depth Options: To Next, or a Depth."),
            "Click OK.",
        ],
        "tips": [
            tr("The line must be open: a closed area is for Extrude."),
            tr("Flip Direction when the rib grows away from the part."),
        ],
        "picture": "solid_rib.png",
    },
    "Fission180_Web": {
        "summary": tr("Makes a grid of thin walls from open sketch lines, grown down to the part "
        "(ribs inside a box)."),
        "what": tr("Each open sketch curve becomes a wall of the Thickness that stands across the "
        "sketch plane and grows down to the next faces or to a Depth. Extend Curves carries loose "
        "ends on until they meet the part. Use it for the stiffening walls inside a case or under "
        "a plate."),
        "steps": [
            tr("Sketch open lines over the area to stiffen."),
            tr("Click Web and click the lines."),
            tr("Set the Thickness and the Depth Options (To Next or Depth)."),
            tr("Tick Extend Curves to carry short lines on to the walls."),
            "Click OK.",
        ],
        "tips": [
            tr("Flip Direction when the walls grow away from the part."),
            tr("Rib makes a single wall in the sketch plane instead."),
        ],
        "picture": "solid_web.png",
    },
    "Fission180_Emboss": {
        "summary": tr("Raises or sinks a sketch shape or text into faces, also wrapped round curved "
        "faces."),
        "what": tr("Pushes sketch profiles or a text out of faces of the part (Emboss) or into them "
        "(Deboss) by a Depth. On a cylinder or a cone the shape wraps round like a label. "
        "Horizontal and Vertical Distance and the Rotation Angle place it on the face."),
        "steps": [
            tr("Make a sketch with the shape or text on a plane near the face."),
            tr("Click Emboss and click the sketch areas or the text."),
            tr("Click the Faces box, then the faces to emboss on."),
            tr("Choose Effect Emboss or Deboss and set the Depth."),
            tr("Move or turn it with the handles, then click OK."),
        ],
        "tips": [
            tr("A negative Depth swaps Emboss and Deboss."),
            tr("Tangent Chain also takes the faces joined smoothly to the one clicked."),
        ],
        "picture": "solid_emboss.png",
    },
    "Fission180_FaceText": {
        "summary": tr("Writes text on a flat face or a plane, ready to raise or cut into the part."),
        "what": tr("Opens a sketch on the face or plane you click, with the Text dialog: type the "
        "words and choose the font, height, style and angle. After Finish Sketch, Extrude (E) or "
        "Emboss raises the letters or cuts them in."),
        "steps": [
            tr("Click Text, then a flat face or one of the origin squares."),
            tr("Click two corners for the text's frame."),
            tr("Type the text; set Font, Height, Bold or Italic."),
            tr("Click OK, then Finish Sketch."),
            tr("Press E (or click Emboss), pick the text and give it a depth."),
        ],
        "tips": [
            tr("Double-click a text in its sketch to change it later."),
            tr("Text On Path lays the letters along a sketch curve."),
        ],
        "picture": "solid_text.png",
    },
    "Fission180_Hole": {
        "summary": tr("Drills a hole where you click: simple, counterbore or countersink, plain or "
        "tapped."),
        "what": tr("Places a hole on a face at the point you click, or one at each point of a sketch. "
        "Choose the Hole Type, a clearance size for a screw or a tapped (threaded) size, the "
        "depth (Distance, To or All) and the drill point. The preview shows it before you click "
        "OK."),
        "steps": [
            tr("Press H (or click Hole)."),
            tr("Click the face where the hole goes; click elsewhere to move it."),
            tr("Optionally click one or two straight edges and type the distances from them."),
            tr("Choose Hole Type, Hole Tap Type and the size."),
            tr("Drag the arrow or type the depth, then click OK."),
        ],
        "tips": [
            tr("Placement From Sketch (Multiple Holes) drills one at every point of a sketch."),
            tr("Clearance with a Fastener Type sizes the counterbore for that screw's head."),
        ],
        "picture": "solid_hole.png",
    },
    "Fission180_Thread": {
        "summary": tr("Adds a screw thread to a round shaft or hole, as a light symbol or as real "
        "teeth."),
        "what": tr("Click a cylindrical face: a shaft gets an outside thread, a hole an inside one, "
        "sized from its diameter. ISO metric or Unified sizes with class and direction. Leave "
        "Modeled off for a light cosmetic thread; tick it to cut the real teeth (needed to 3D "
        "print a thread)."),
        "steps": [
            tr("Click Thread."),
            tr("Click the round face of the shaft or the hole."),
            tr("Check the Size and Designation it picked; change the Thread Type if needed."),
            tr("Untick Full Length to set a Thread Length and Offset."),
            tr("Tick Modeled for real teeth, then click OK."),
        ],
        "tips": [
            tr("A cosmetic thread is drawn as a dashed helix on the face."),
            tr("Modeled threads make big parts slower to compute."),
        ],
        "picture": "solid_thread.png",
    },
    "Fission180_Box": {
        "summary": tr("Makes a box without a sketch: pick a plane, click two corners, set the height."),
        "what": tr("A quick block placed with the mouse. It can join the part, cut it, intersect it "
        "or be a new body; dragging the height into the part switches to Cut by itself."),
        "steps": [
            tr("Click Box."),
            tr("Click one of the origin squares or a flat face."),
            tr("Click the first corner, then the opposite corner."),
            tr("Drag the blue arrows or type Length, Width and Height."),
            "Click OK.",
        ],
        "tips": [
            tr("A Join that touches nothing becomes a New Body."),
            tr("Double-click the step in the timeline to change its sizes."),
        ],
        "picture": "solid_box.png",
    },
    "Fission180_Cylinder": {
        "summary": tr("Makes a cylinder without a sketch: pick a plane, click the centre and the "
        "edge, set the height."),
        "what": tr("A quick round post or disc placed with the mouse. It can join the part, cut a "
        "round pocket, intersect or be a new body; dragging the height into the part switches to "
        "Cut."),
        "steps": [
            tr("Click Cylinder."),
            tr("Click one of the origin squares or a flat face."),
            tr("Click the centre, then a point on the circle."),
            tr("Drag the arrows or type Diameter and Height."),
            "Click OK.",
        ],
        "tips": [
            tr("Hole is better for a drilled hole: it keeps its size and type."),
        ],
        "picture": "solid_cylinder.png",
    },
    "Fission180_Sphere": {
        "summary": tr("Makes a ball: pick a plane, click its centre, set the diameter."),
        "what": tr("A quick sphere placed with the mouse. Join it to the part, cut a round dimple, "
        "intersect or make a new body."),
        "steps": [
            tr("Click Sphere."),
            tr("Click one of the origin squares or a flat face."),
            tr("Click the centre."),
            tr("Drag the arrow or type the Diameter."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_sphere.png",
    },
    "Fission180_Torus": {
        "summary": tr("Makes a ring shaped like a doughnut: pick a plane, click the centre and the "
        "size."),
        "what": tr("A quick torus placed with the mouse: its inner diameter, the thickness of the "
        "ring and where the ring sits. Join, Cut (a round groove), Intersect or New Body."),
        "steps": [
            tr("Click Torus."),
            tr("Click one of the origin squares or a flat face."),
            tr("Click the centre, then a point on the inner circle."),
            tr("Set Inner Diameter, Torus Diameter and Position, or drag the arrows."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_torus.png",
    },
    "Fission180_Coil": {
        "summary": tr("Makes a spring or a helical groove: diameter, turns, pitch and section shape."),
        "what": tr("Builds a helix with a round, square or triangular section on a plane. The Type "
        "says which values you give (Revolution and Height, Revolution and Pitch, Height and "
        "Pitch, or Spiral). A coil running into the part becomes a Cut, like a thread groove."),
        "steps": [
            tr("Click Coil."),
            tr("Click one of the origin squares or a flat face."),
            tr("Click the centre, then a point for the diameter."),
            tr("Set Revolutions, Height or Pitch, the Section and its Size."),
            "Click OK.",
        ],
        "tips": [
            tr("For a standard screw thread, Thread is easier."),
        ],
        "picture": "solid_coil.png",
    },
    "Fission180_Gear": {
        "summary": tr("Makes a spur, internal (ring) or rack gear from its module, teeth and "
        "thickness."),
        "what": tr("Click a plane and the centre: the teeth are worked out from Module (or Diametral "
        "Pitch), Number of Teeth and Pressure Angle, with Backlash, Root Fillet Radius, Thickness "
        "and a bore Hole Diameter. The preview redraws at every change."),
        "steps": [
            tr("Click Gear."),
            tr("Click one of the origin squares or a flat face, then the gear's centre."),
            tr("Choose Type: Spur, Internal or Rack."),
            tr("Set Module and Number of Teeth, then Thickness and Hole Diameter."),
            "Click OK.",
        ],
        "tips": [
            tr("Two gears that mesh need the same module and pressure angle."),
            tr("Pitch Diameter is shown so you can space two gears."),
        ],
        "picture": "solid_gear.png",
    },
    "Fission180_Pipe": {
        "summary": tr("Makes a round, square or triangular tube along sketch curves or edges, solid "
        "or hollow."),
        "what": tr("Follows a path of sketch curves or part edges with a section of the Section Size. "
        "Tick Hollow for a tube with a wall Section Thickness; Distance says how far along the "
        "path it goes. Handy for wires, frames and handles."),
        "steps": [
            tr("Sketch the path (or use edges of the part)."),
            tr("Click Pipe and click the path (Chain Selection takes joined curves)."),
            tr("Choose the Section shape and its Size."),
            tr("Tick Hollow and set the wall thickness if you need a tube."),
            "Click OK.",
        ],
        "tips": [
            tr("Sweep takes any profile shape along a path."),
        ],
        "picture": "solid_pipe.png",
    },
    "Fission180_RectangularPattern": {
        "summary": tr("Repeats bodies, features or faces in rows and columns."),
        "what": tr("Copies what you pick along one or two directions: a Quantity and a Distance each "
        "(Extent spreads the copies over the distance, Spacing puts that gap between them). "
        "Pattern Type Bodies copies whole bodies, Features repeats timeline steps such as a hole, "
        "Faces repeats faces."),
        "steps": [
            tr("Click Rectangular Pattern."),
            tr("Choose the Pattern Type and click what to copy."),
            tr("Click the Direction box, then an edge or an origin axis."),
            tr("Set Quantity and Distance, or drag the arrows."),
            tr("Add a second direction if you need rows and columns, then click OK."),
        ],
        "tips": [
            tr("Features: click the step in the timeline, or a face it made."),
            tr("Direction Type Symmetric spreads the copies both ways."),
        ],
        "picture": "solid_pattern_rect.png",
    },
    "Fission180_CircularPattern": {
        "summary": tr("Repeats bodies, features or faces around an axis, like holes on a flange."),
        "what": tr("Copies what you pick round an axis: a Quantity over a Full circle, a set Angle or "
        "Symmetric about the original. Pattern Type Bodies, Features (timeline steps) or Faces."),
        "steps": [
            tr("Click Circular Pattern."),
            tr("Choose the Pattern Type and click what to copy."),
            tr("Click the Axis box, then a round face, an edge or an origin axis."),
            tr("Set the Quantity (and the Total Angle if not Full)."),
            "Click OK.",
        ],
        "tips": [
            tr("A round face gives its own axis: click the bore of a flange."),
        ],
        "picture": "solid_pattern_circ.png",
    },
    "Fission180_PatternOnPath": {
        "summary": tr("Repeats bodies, features or faces along a curve or an edge."),
        "what": tr("Places copies along a path of sketch curves or edges: a Quantity, a Distance "
        "along the path and a Start Point. Orientation keeps the copies the same way round or "
        "turns them with the path."),
        "steps": [
            tr("Click Pattern on Path."),
            tr("Choose the Pattern Type and click what to copy."),
            tr("Click the Path box, then the curve or edge."),
            tr("Set Quantity and Distance, or drag the blue arrow."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_pattern_path.png",
    },
    "Fission180_Mirror": {
        "summary": tr("Copies bodies, features or faces to the other side of a plane."),
        "what": tr("Makes the mirror image of what you pick across an origin plane, a construction "
        "plane or a flat face. Model half a symmetric part and mirror it to finish it."),
        "steps": [
            tr("Click Mirror."),
            tr("Choose the Pattern Type and click what to mirror."),
            tr("Click the Mirror Plane box, then an origin square, a plane or a flat face."),
            "Click OK.",
        ],
        "tips": [
            tr("Mirrored features follow when you change the original."),
        ],
        "picture": "solid_mirror.png",
    },
    "Fission180_Thicken": {
        "summary": tr("Gives faces or a surface a thickness, making a solid wall from them."),
        "what": tr("Turns faces of a body or a surface body into a solid of the Thickness, on one "
        "side or both. Use it to make a thin shell part from a surface, or a plate that follows a "
        "curved face. Join, Cut, Intersect or New Body."),
        "steps": [
            tr("Click Thicken."),
            tr("Click the faces or the surface (Chain Selection takes joined faces)."),
            tr("Type the Thickness or drag the arrow."),
            tr("Choose the Direction (One Side or Symmetric) and the Operation."),
            "Click OK.",
        ],
        "tips": [
            tr("A thickness too big for a tight curve stops at the largest that works."),
        ],
        "picture": "solid_thicken.png",
    },
    "Fission180_BoundaryFill": {
        "summary": tr("Makes a solid from the closed spaces that bodies, surfaces and planes enclose."),
        "what": tr("Pick tools (bodies, surfaces, planes) that together close off spaces: the closed "
        "spaces (cells) they make light up under the mouse, and the ones you click turn blue and "
        "become a solid. Use it to fill the inside of surfaces or the room between parts."),
        "steps": [
            tr("Click Boundary Fill."),
            tr("Click the tools: bodies, surface bodies or planes."),
            tr("Click the Cells box, then the closed spaces to fill."),
            tr("Choose the Operation (and Remove Tools if they are used up)."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_boundary_fill.png",
    },
    "Fission180_CreateBaseFeature": {
        "summary": tr("Edits bodies directly without adding steps to the timeline, until Finish Base "
        "Feature."),
        "what": tr("Everything done between Create Base Feature and Finish Base Feature is kept as "
        "one base feature per body instead of single steps. Use it for quick direct changes on an "
        "imported part that has no history."),
        "steps": [
            tr("Click Create Base Feature."),
            tr("Make your changes with the usual tools."),
            tr("Click Finish Base Feature (in the bar over the 3D view)."),
        ],
        "tips": [
            tr("Double-click the base feature in the timeline to edit it again."),
        ],
        "picture": "solid_create_base_feature.png",
    },
    "Fission180_FinishBaseFeature": {
        "summary": tr("Ends the direct editing that Create Base Feature started and goes back to the "
        "history."),
        "what": tr("Closes the base feature: what you changed since Create Base Feature becomes one "
        "step per body in the timeline, and new work is recorded as steps again."),
        "steps": [
            tr("Finish your direct changes."),
            tr("Click Finish Base Feature (the bar over the 3D view, or SOLID > CREATE)."),
        ],
        "tips": [],
        "picture": "solid_finish_base_feature.png",
    },
    "Fission180_JointOrigin": {
        "summary": tr("Puts a joint origin on a component: a point and direction that joints can snap "
        "to."),
        "what": tr("Marks a place on a component (a face's centre, a corner, an edge's middle) with "
        "its own axes, moved by offsets and turned by an angle. Joints can then snap to it, also "
        "where the part has no point of its own."),
        "steps": [
            tr("Click Joint Origin."),
            tr("Hover the component: its snap points light up; click one."),
            tr("Set Offset X, Y, Z, the Angle, or Flip."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_joint_origin.png",
    },
    # ------------------------------------------------------------------ MODIFY
    "Fission180_PressPull": {
        "summary": tr("One smart tool: push or pull faces, round edges, or change a fillet, by "
        "dragging."),
        "what": tr("Looks at what you click. Faces move along their normal and the faces around them "
        "follow; edges get a fillet; a fillet's face changes its radius; sketch areas are "
        "extruded. Drag the arrow or type a distance."),
        "steps": [
            tr("Press Q (or click Press Pull)."),
            tr("Click the faces to move (or the edges to round)."),
            tr("Drag the blue arrow or type the distance (negative goes into the part)."),
            "Click OK.",
        ],
        "tips": [
            tr("Tangent Chain also takes the faces joined smoothly to the clicked one."),
            tr("A push stops before it would cut the body in two, and says so."),
        ],
        "picture": "solid_press_pull.png",
    },
    "Fission180_Fillet": {
        "summary": tr("Rounds sharp edges with a radius."),
        "what": tr("Rounds the edges you click (or every edge around a face you click). Each row of "
        "the list is a set with its own size; Type Rule Fillet and Full Round Fillet and Radius "
        "Types Chord Length and Variable are there for special cases."),
        "steps": [
            tr("Press F (or click Fillet)."),
            tr("Click the edges to round; click a face for all its edges."),
            tr("Drag the blue arrow or type the Radius."),
            tr("Click + for another set of edges with a different size."),
            "Click OK.",
        ],
        "tips": [
            tr("Tangent Chain takes the edges that continue the clicked one smoothly."),
            tr("A radius too big stops at the largest that fits, and the dialog says so."),
            tr("Press Pull on a fillet's face changes its radius later."),
        ],
        "picture": "solid_fillet.png",
    },
    "Fission180_Chamfer": {
        "summary": tr("Cuts sharp edges off at an angle (a bevel)."),
        "what": tr("Bevels the edges you click by a distance: Equal Distance, Two Distances, or a "
        "Distance and an Angle. Use it on edges that must not be sharp, or to help a part slide "
        "into a hole."),
        "steps": [
            tr("Click Chamfer."),
            tr("Click the edges (or a face for all its edges)."),
            tr("Choose the chamfer type and drag or type the distance."),
            "Click OK.",
        ],
        "tips": [
            tr("Click + to add a set of edges with another size."),
        ],
        "picture": "solid_chamfer.png",
    },
    "Fission180_Shell": {
        "summary": tr("Hollows out a part, leaving walls of a set thickness, optionally open on some "
        "faces."),
        "what": tr("Removes the inside of a body. The faces you click are taken away and become the "
        "opening; the rest becomes walls of the Inside Thickness (or Outside, or Both). Pick the "
        "body itself for a closed hollow part."),
        "steps": [
            tr("Click Shell."),
            tr("Click the faces to remove (the opening), or pick the body for a closed shell."),
            tr("Type the thickness or drag the arrow."),
            tr("Choose Direction: Inside, Outside or Both."),
            "Click OK.",
        ],
        "tips": [
            tr("Shell after the outside shape is finished, before the small details."),
            tr("A wall too thick for the part stops at the thickest that works."),
        ],
        "picture": "solid_shell.png",
    },
    "Fission180_Draft": {
        "summary": tr("Tilts faces by a small angle so a moulded part can be pulled out of its mould."),
        "what": tr("Turns side faces about a plane or a parting line by an angle, measured from the "
        "pull direction. Used for moulded and cast parts; One Side, Two Side or Symmetric."),
        "steps": [
            tr("Click Draft."),
            tr("Click a flat face or an origin square for the pull direction."),
            tr("Click the faces to tilt."),
            tr("Drag the curved handle or type the Angle."),
            "Click OK.",
        ],
        "tips": [
            tr("Type Parting Line tilts about a line (edges, a sketch) instead of a plane."),
            tr("Draft Analysis in INSPECT shows which faces still need draft."),
        ],
        "picture": "solid_draft.png",
    },
    "Fission180_Scale": {
        "summary": tr("Makes bodies or sketches bigger or smaller about a point."),
        "what": tr("Scales by one Scale Factor, or by a different factor for X, Y and Z (Non Uniform, "
        "bodies only). The point stays where it is: the origin by default, or a corner you click."),
        "steps": [
            tr("Click Scale."),
            tr("Click the bodies or sketches to scale."),
            tr("Click the Point box and a corner to scale about it (optional)."),
            tr("Type the Scale Factor or drag the arrow."),
            "Click OK.",
        ],
        "tips": [
            tr("A factor of 25.4 turns a part drawn in inches into millimetres."),
        ],
        "picture": "solid_scale.png",
    },
    "Fission180_Combine": {
        "summary": tr("Joins, cuts or intersects bodies: one body is the target, the others the "
        "tools."),
        "what": tr("Join merges the tool bodies into the target, Cut takes them away from it, "
        "Intersect keeps only what they share. Keep Tools leaves the tool bodies in place; New "
        "Body puts the result in a body of its own."),
        "steps": [
            tr("Click Combine."),
            tr("Click the target body."),
            tr("Click the tool bodies."),
            tr("Choose Join, Cut or Intersect."),
            "Click OK.",
        ],
        "tips": [
            tr("Keep Tools is handy to cut a mould cavity and keep the part."),
        ],
        "picture": "solid_combine.png",
    },
    "Fission180_VolumetricLattice": {
        "summary": tr("Fills a body with a lattice inside a solid skin, to make it light: for 3D printing."),
        "what": tr("The outside stays as it is; inside comes a skin of the thickness you type and a "
        "lattice of walls or struts. Solidity says how much of the inside is filled. The result is a "
        "mesh body, ready for 3D Print and Export; Fillet, Shell and the other solid tools cannot "
        "work on it, so do those first."),
        "steps": [
            tr("Click Volumetric Lattice, then the body."),
            tr("Pick a Cell Shape and type the Cell Size."),
            tr("Type the Solidity, or a wall or strut thickness (Density by)."),
            tr("Tick Preview for a quick, coarser look."),
            tr("Click OK. A big part takes a while; Esc stops it."),
        ],
        "tips": [
            tr("Walls thinner than your printer's nozzle do not print: 0.8 mm suits most. Distribution makes the "
            "lattice denser where it is needed."),
            tr("Blend Distance rounds the corner where the walls meet the skin (such parts crack there); Drain Holes "
            "let resin or powder out of each empty space."),
            tr("A Static Stress study says how far the light part bends (not how strong its walls are)."),
        ],
        "picture": "solid_lattice.png",
    },
    "Fission180_Code": {
        "summary": tr("Makes a part from a short program: Fission 180's own, Fusion has no such command."),
        "what": tr("Best for parts with rules: rows, rings and honeycombs of holes, shapes from formulas, one part "
        "in many sizes. The program stays in the timeline as one step: its param() values are shown as value "
        "boxes, and changing one rebuilds the part. Fillet, Hole and the other tools go on from it."),
        "steps": [
            tr("Click Code."),
            tr("Choose an example in the list \"Start from an example...\", or write your own."),
            tr("The part follows while you type; a mistake is marked at its line."),
            tr("Change the values below the program."),
            tr("Pick the Operation and click OK."),
        ],
        "tips": [
            tr("Words lists everything a program may say; a double click puts it into the program."),
            tr("A program cannot reach your files or the internet, so one from a stranger is safe to open."),
        ],
        "picture": "solid_code.png",
    },
    "Fission180_OffsetFace": {
        "summary": tr("Moves faces along their normals by a distance; the faces around them follow."),
        "what": tr("Pushes faces in or pulls them out without a sketch, for example to make a part "
        "thicker or a pocket deeper. It is the face part of Press Pull, kept as an Offset Face "
        "step."),
        "steps": [
            tr("Click Offset Face."),
            tr("Click the faces to move."),
            tr("Drag the arrow or type the distance (negative goes inwards)."),
            "Click OK.",
        ],
        "tips": [
            tr("Press Pull (Q) does the same and also rounds edges."),
        ],
        "picture": "solid_offset_face.png",
    },
    "Fission180_ReplaceFace": {
        "summary": tr("Moves faces of a body onto another face or plane; the faces around them "
        "follow."),
        "what": tr("The Source Faces are replaced by the Target: a face of any body, an origin plane "
        "or a construction plane, the faces around them stretched or trimmed to meet it. Use it "
        "to make a part end exactly at another part."),
        "steps": [
            tr("Click Replace Face."),
            tr("Click the faces to replace (Source Faces)."),
            tr("Click the Target Faces box, then the face or plane they go onto."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_replace_face.png",
    },
    "Fission180_SplitFace": {
        "summary": tr("Divides faces of a body along a sketch, a plane or a face; the body stays one "
        "piece."),
        "what": tr("Draws new edges across the faces you pick where the splitting tool crosses them. "
        "Use it to give part of a face its own colour, its own draft or its own Press Pull."),
        "steps": [
            tr("Click Split Face."),
            tr("Click the faces to split."),
            tr("Click the Splitting Tool box, then a sketch, a plane, a face or a body."),
            tr("Choose the Split Type if needed, then click OK."),
        ],
        "tips": [
            tr("Extend Splitting Tool carries a small tool on across the whole face."),
        ],
        "picture": "solid_split_face.png",
    },
    "Fission180_SplitBody": {
        "summary": tr("Cuts a body into two or more bodies with a plane, a face or another body."),
        "what": tr("Each piece becomes a body of its own. Use it to cut a part that is too big for "
        "the printer, or to make a lid and a box from one shape."),
        "steps": [
            tr("Click Split Body."),
            tr("Click the body to split."),
            tr("Click the splitting tool: an origin square, a plane, a face or a body."),
            "Click OK.",
        ],
        "tips": [
            tr("Extend Splitting Tool uses the whole plane or cylinder of a face."),
            tr("Several tools can split the body in one step."),
        ],
        "picture": "solid_split_body.png",
    },
    "Fission180_SilhouetteSplit": {
        "summary": tr("Splits a body (or only its faces) along its outline as seen from a direction."),
        "what": tr("Finds the body's outline seen along the View Direction and splits there: Split "
        "Faces Only adds edges, Split Solid Body cuts it into two bodies, Split Shelled Body does "
        "it for hollow parts. Used to find the parting line of a mould."),
        "steps": [
            tr("Click Silhouette Split."),
            tr("Click the View Direction: an axis, an edge, a flat face or an origin square."),
            tr("Click the Target Body."),
            tr("Choose the Operation and click OK."),
        ],
        "tips": [],
        "picture": "solid_silhouette_split.png",
    },
    "Fission180_Move": {
        "summary": tr("Moves, turns or copies bodies with arrows and turn handles, or point to point."),
        "what": tr("Drag the arrows to slide the bodies, the curved handles to turn them, or type "
        "distances and angles. Point to Point moves one point onto another; Create Copy leaves "
        "the original and moves a copy."),
        "steps": [
            tr("Press M (or click Move/Copy)."),
            tr("Click the bodies to move."),
            tr("Drag an arrow or a turn handle, or type X, Y, Z Distance and Angle."),
            tr("Tick Create Copy to keep the original."),
            "Click OK.",
        ],
        "tips": [
            tr("Align is easier when a face must sit exactly on another face."),
        ],
        "picture": "solid_move.png",
    },
    "Fission180_Align": {
        "summary": tr("Moves a body so that a face, edge or point of it lands on another one."),
        "what": tr("Click the From geometry on the body that moves, then the To geometry it goes "
        "onto. Two flat faces end up touching, facing each other; Flip turns the result over and "
        "Angle turns it 90 degrees at a time."),
        "steps": [
            tr("Click Align."),
            tr("Click a face, edge or corner of the body to move (From)."),
            tr("Click the face, edge or corner it goes onto (To)."),
            tr("Use Flip or Angle if it lands the wrong way round."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_align.png",
    },
    "Fission180_Delete": {
        "summary": tr("Deletes the selected bodies, steps, sketches or faces."),
        "what": tr("A step or sketch is deleted and the later steps keep working where they can. "
        "Faces clicked on a body are removed and the faces around them grow to close the gap."),
        "steps": [
            tr("Select what to delete: a timeline step, a body or sketch in the browser, or faces."),
            tr("Press Del (or click Delete)."),
        ],
        "tips": [
            tr("Steps that no longer work turn red or yellow in the timeline."),
            tr("Ctrl+Z brings everything back."),
        ],
        "picture": "solid_delete.png",
    },
    "Fission180_Remove": {
        "summary": tr("Takes bodies or components out of the design from this point in the timeline "
        "on."),
        "what": tr("Adds a Remove step: the body is gone after it but the steps that made it stay. "
        "Roll the marker back, suppress or delete the step to bring the body back. Delete, unlike "
        "Remove, deletes the steps themselves."),
        "steps": [
            tr("Select the bodies or components in the view or the browser."),
            tr("Click Remove: they go at once, as one Remove step."),
        ],
        "tips": [
            tr("With nothing selected, a small dialog waits: click the bodies, then OK."),
        ],
        "picture": "solid_remove.png",
    },
    "Fission180_PhysicalMaterial": {
        "summary": tr("Says what bodies are made of (steel, aluminium, PLA...), so their mass is "
        "right."),
        "what": tr("Pick a material from the library, then click bodies (or drag the material onto "
        "them). The bodies' mass and look follow, and Properties and Measure use it."),
        "steps": [
            tr("Click Physical Material."),
            tr("Find the material in the list (the search box helps)."),
            tr("Click the bodies, or drag the material onto them."),
            "Click OK.",
        ],
        "tips": [
            tr("Double-click a library material to make your own copy with another density."),
        ],
        "picture": "solid_physical_material.png",
    },
    "Fission180_Appearance": {
        "summary": tr("Gives bodies or faces a look: metal, plastic, wood, paint, glass or any "
        "colour."),
        "what": tr("Pick a look from the library, then click bodies, or faces with Apply To Faces. "
        "Only the look changes, not the material or the mass."),
        "steps": [
            tr("Press A (or click Appearance)."),
            tr("Choose Apply To: Bodies/Components or Faces."),
            tr("Click a look in the library (or set a Custom colour)."),
            tr("Click the bodies or faces, or drag the look onto them."),
            "Click OK.",
        ],
        "tips": [
            tr("Right-click a look to add it to Favorites."),
        ],
        "picture": "solid_appearance.png",
    },
    "Fission180_TextureMapControls": {
        "summary": tr("Places the pattern of a textured look (wood grain, carbon weave) on a body."),
        "what": tr("Sets how the pattern lies on the body: Projection (Automatic, Box, Planar, "
        "Cylindrical, Spherical), its Axis, Offset U and V, Rotation and Scale."),
        "steps": [
            tr("Give the body a textured look with Appearance first."),
            tr("Click Texture Map Controls and click the body."),
            tr("Drag the handles: the arrows slide the pattern, the ring turns it, the diagonal "
            "arrow sizes it."),
            tr("Click OK (Reset goes back to the start)."),
        ],
        "tips": [
            tr("A wood grain is one solid block of wood under Automatic: it meets itself at every edge."),
        ],
        "picture": "solid_texture_map.png",
    },
    "Fission180_ManageMaterials": {
        "summary": tr("Opens the material libraries: physical materials and appearances, favourites, "
        "your own."),
        "what": tr("Lists what the design uses, your favourites, the library and your own materials "
        "and looks, with their values. Assign to Selection gives the selected bodies the entry; "
        "New Material makes your own with its own density."),
        "steps": [
            tr("Click Manage Materials."),
            tr("Choose the Physical or Appearance tab."),
            tr("Click an entry to see its values."),
            tr("Select bodies and click Assign to Selection, or New Material."),
        ],
        "tips": [],
        "picture": "solid_manage_materials.png",
    },
    "Fission180_ChangeParameters": {
        "summary": tr("Every size of the design in one table, plus named parameters you can use in "
        "formulas."),
        "what": tr("Add user parameters (wall = 2 mm) and use their names in any dimension or field "
        "(wall * 2). Change a value here and every step that uses it updates."),
        "steps": [
            tr("Click Change Parameters."),
            tr("Click + User Parameter, type a Name, a Unit and an Expression."),
            tr("Change a value in the table: the design follows."),
            "Click OK.",
        ],
        "tips": [
            tr("Type a parameter's name in a dialog's field to use it there."),
            tr("The star in front of a row makes it a favourite at the top."),
        ],
        "picture": "solid_change_parameters.png",
    },
    "Fission180_CreateConfiguredDesign": {
        "summary": tr("Turns the design into one with several variants (configurations), kept in a "
        "table."),
        "what": tr("One design can be a short and a long bracket, with or without holes, in PLA or "
        "in steel. Each variant is a row of the table; the design shows the active row."),
        "steps": [
            tr("Click Create Configured Design: the Configuration Table opens."),
            tr("Click Configure... and tick what differs: a parameter, a feature, a material."),
            tr("Click Add Configurations and change the values in the new row."),
            tr("Click in front of a row to make it the active one."),
        ],
        "tips": [
            tr("What you change outside the table belongs to the active configuration only."),
        ],
        "picture": "solid_create_configured_design.png",
    },
    "Fission180_ConfigurationTable": {
        "summary": tr("The variants of this design: a row for each, a column for what differs."),
        "what": tr("Add, name, copy, reorder and delete configurations, change their values and "
        "switch between them. Materials and appearances have a theme table of their own below."),
        "steps": [
            tr("Click Configuration Table."),
            tr("Click in front of a row: the design becomes that configuration."),
            tr("Double-click a cell to change its value."),
            tr("Right-click a row or a column's title for more."),
        ],
        "tips": [
            tr("Create Configured Design makes the table first."),
            tr("Add Series makes many at once; Check All builds each one aside and says what fails."),
            tr("Spreadsheet writes the table for Excel or LibreOffice and reads it back; what will "
            "change is listed first."),
        ],
        "picture": "solid_configuration_table.png",
    },
    "Fission180_ExportConfigurations": {
        "summary": tr("Writes the configurations you tick, or all of them, to a file each."),
        "what": tr("Each file is named after the design and its configuration (Bracket-Long.step). "
        "The design stays on the configuration it shows."),
        "steps": [
            tr("Click Export Configurations."),
            tr("Untick the ones you do not need."),
            tr("Choose the Type and the Location, then OK."),
        ],
        "tips": [
            tr("FILE > Export writes the active configuration."),
        ],
        "picture": "solid_export_configurations.png",
    },
    "Fission180_ComputeAll": {
        "summary": tr("Computes every parameter and step of the design again and lists the ones that "
        "fail."),
        "what": tr("Rebuilds the whole design from the start. Use it when something looks out of "
        "date, or to find the steps that fail and why: click one in the list to find it in the "
        "timeline."),
        "steps": [
            tr("Press Ctrl+B (or click Compute All)."),
            tr("Wait for the summary; click a failed step to find it."),
        ],
        "tips": [
            tr("On a big design this can take a while."),
        ],
        "picture": "solid_compute_all.png",
    },
    # ------------------------------------------------------------------ ASSEMBLE
    "Fission180_NewComponent": {
        "summary": tr("Makes a new component: a part of an assembly with its own bodies and sketches."),
        "what": tr("A component holds bodies, sketches and more components, and can move and be "
        "jointed as one piece. With Activate on, everything you make next goes into it. From "
        "Bodies turns existing bodies into the component."),
        "steps": [
            tr("Click New Component."),
            tr("Type a Name and pick the Parent component."),
            tr("Leave Activate ticked to work in it, and click OK."),
        ],
        "tips": [
            tr("Right-click a component in the browser > Activate to work in it later."),
        ],
        "picture": "solid_new_component.png",
    },
    "Fission180_Joint": {
        "summary": tr("Connects two components so they move like the real thing: hinge, slider, ball."),
        "what": tr("Click a snap point on the part that moves, then one on the part it goes to: the "
        "first flies onto the second. The Motion tab sets the type (Rigid, Revolute, Slider, "
        "Cylindrical, Pin-Slot, Planar, Ball) and its limits; Animate plays it."),
        "steps": [
            tr("Press J (or click Joint)."),
            tr("Hover component 1: its snap points light up; click one."),
            tr("Click a snap point on component 2: component 1 moves onto it."),
            tr("On the Motion tab choose the Type; set offsets or Flip on the Position tab."),
            "Click OK.",
        ],
        "tips": [
            tr("Component 1 is the one that moves: click the loose part first."),
            tr("As-built Joint joins parts where they already stand."),
        ],
        "picture": "solid_joint.png",
    },
    "Fission180_AsBuiltJoint": {
        "summary": tr("Joins two components where they stand, without moving either."),
        "what": tr("For parts already in place: pick the two components and the joint type; for a "
        "moving joint, click where its axis goes."),
        "steps": [
            tr("Click As-built Joint."),
            tr("Click the two components."),
            tr("Choose the Type."),
            tr("For a moving joint, click a snap point for its axis."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_asbuilt_joint.png",
    },
    "Fission180_RigidGroup": {
        "summary": tr("Locks two or more components together where they stand, so they move as one."),
        "what": tr("Use it for parts bolted or glued together: dragging or driving one moves the "
        "others with it, without a joint between each pair."),
        "steps": [
            tr("Click Rigid Group."),
            tr("Click the components to lock together."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_rigid_group.png",
    },
    "Fission180_DuplicateWithJoints": {
        "summary": tr("Copies a jointed part (a screw, a screw and nut) to new places, jointed there "
        "too."),
        "what": tr("Click the jointed components to copy (screws put in with Hardware too), then click "
        "each new place (a hole's centre, a round edge): every click adds a copy joined there the "
        "same way as the original."),
        "steps": [
            tr("Click Duplicate With Joints."),
            tr("Click the jointed components to copy."),
            tr("Check the Joint it uses (picked by itself when there is one)."),
            tr("Click each place a copy goes."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_duplicate_joints.png",
    },
    "Fission180_DriveJoints": {
        "summary": tr("Moves a joint to an angle or a distance, with a slider and Animate."),
        "what": tr("Pick a joint and type or slide its value: the jointed parts move there. Use it to "
        "check that a mechanism moves freely or to put it in a position."),
        "steps": [
            tr("Click Drive Joints."),
            tr("Click the joint (in the browser or on the model)."),
            tr("Type the value or drag the slider; Animate plays it."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_drive_joints.png",
    },
    "Fission180_TangentRelationship": {
        "summary": tr("Keeps a face of one component touching a face of another while they move."),
        "what": tr("Pick a face on each of two components: the first comes to touch the second, and "
        "from then on they stay together: turn a cam and its follower goes up and down. Faces "
        "that run on smoothly from the picked one count too, so one click takes a whole cam."),
        "steps": [
            tr("Click Tangent Relationship."),
            tr("Click a face of the component that should move."),
            tr("Click the face it should touch."),
            tr("Tick Flip to put it on the other side, then click OK."),
        ],
        "tips": [tr("Give the cam a Revolute joint and the follower a Slider joint first.")],
        "picture": "solid_tangent.png",
    },
    "Fission180_MotionLink": {
        "summary": tr("Ties two joints together: when one moves, the other follows by a ratio (gear "
        "and rack)."),
        "what": tr("Pick two moving joints and give each its value: turning joint 1 by its value "
        "moves joint 2 by its own. Reverse turns joint 2 the other way; Animate plays it."),
        "steps": [
            tr("Click Motion Link."),
            tr("Click the two joints."),
            tr("Type the value of each (for example 360 deg and one circumference)."),
            tr("Tick Reverse if the second moves the wrong way, then click OK."),
        ],
        "tips": [],
        "picture": "solid_motion_link.png",
    },
    "Fission180_EnableContactSets": {
        "summary": tr("Switches contact sets on: the parts in each set stop where they touch."),
        "what": tr("While on, components in the same contact set no longer pass through each other "
        "when they are dragged or driven."),
        "steps": [
            tr("Make a contact set with New Contact Set."),
            tr("Click Enable Contact Sets (a tick shows it is on)."),
        ],
        "tips": [],
        "picture": "solid_contact_sets.png",
    },
    "Fission180_EnableAllContact": {
        "summary": tr("Every component stops where it touches another while it is moved."),
        "what": tr("Contact for all parts at once, without picking sets. Moving becomes slower on big "
        "assemblies."),
        "steps": [
            tr("Click Enable All Contact."),
            tr("Drag a component or drive a joint: it stops at the parts it touches."),
        ],
        "tips": [],
        "picture": "solid_all_contact.png",
    },
    "Fission180_DisableContact": {
        "summary": tr("Switches contact off: components move through each other (the normal setting)."),
        "what": tr("The fastest way to move parts; use it when contact is not needed."),
        "steps": [
            tr("Open the ASSEMBLE menu."),
            tr("Click Disable Contact (a tick shows it is the current choice)."),
        ],
        "tips": [],
        "picture": "solid_disable_contact.png",
    },
    "Fission180_NewContactSet": {
        "summary": tr("Groups components that must stop where they touch while contact sets are on."),
        "what": tr("Pick the components that collide in real life (a cam and its follower). The set "
        "is used while Enable Contact Sets is ticked."),
        "steps": [
            tr("Click New Contact Set."),
            tr("Click the components."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_new_contact_set.png",
    },
    "Fission180_MotionStudy": {
        "summary": tr("Sets joint values at steps from 0 to 100 and plays the motion back."),
        "what": tr("Add joints, then key points: a value for a joint at a step. Play runs the motion "
        "once, in a loop or back and forth. The study is kept in the browser's Motion Studies "
        "folder."),
        "steps": [
            tr("Click Motion Study."),
            tr("Add the joints that move."),
            tr("Add key points: a step and a value."),
            tr("Press Play."),
            tr("Click OK to keep the study."),
        ],
        "tips": [],
        "picture": "solid_motion_study.png",
    },
    "Fission180_CapturePosition": {
        "summary": tr("Keeps where the components stand now as a step in the timeline."),
        "what": tr("After dragging components around, Capture Position records their places so the "
        "design remembers them."),
        "steps": [
            tr("Move components by dragging them."),
            tr("Click Capture Position."),
        ],
        "tips": [
            tr("Revert Position throws the moves away instead."),
        ],
        "picture": "solid_capture_position.png",
    },
    "Fission180_RevertPosition": {
        "summary": tr("Puts moved components back where the last captured position or the joints left "
        "them."),
        "what": tr("Throws away the moves made by dragging since the last Capture Position."),
        "steps": [
            tr("Drag components to try other positions."),
            tr("Click Revert Position to put them back."),
        ],
        "tips": [],
        "picture": "solid_revert_position.png",
    },
    # ------------------------------------------------------------------ CONSTRUCT
    "Fission180_Construct_UCS": {
        "summary": tr("Adds a coordinate system of your own at a point of the part."),
        "what": tr("A small set of X, Y and Z axes placed on the model. Joints and measurements can "
        "use it as a reference. It follows the point it stands on when the part changes."),
        "steps": [
            tr("Click User Coordinate System."),
            tr("Click a corner, a point or a round edge: its origin goes there."),
            tr("Click an edge or a flat face for the Z axis and one for the X axis, if it should turn."),
            tr("Type offsets and angles, then OK."),
        ],
        "tips": [],
        "picture": "solid_ucs.png",
    },
    "Fission180_Construct_OffsetPlane": {
        "summary": tr("Makes a construction plane parallel to a face or plane, at a distance."),
        "what": tr("Use it to sketch above or beside the part, for example to stack the profiles of a "
        "Loft. Drag the arrow or type the Distance; Extent To Object puts it through a point."),
        "steps": [
            tr("Click Offset Plane."),
            tr("Click a flat face or an origin square."),
            tr("Drag the arrow or type the Distance."),
            "Click OK.",
        ],
        "tips": [
            tr("Type a parameter's name as the distance to drive it."),
        ],
        "picture": "solid_offset_plane.png",
    },
    "Fission180_Construct_PlaneAtAngle": {
        "summary": tr("Makes a construction plane through a line, turned by an angle."),
        "what": tr("Click a straight edge, a sketch line or an axis, then drag the ball or type the "
        "Angle. Use it to sketch on a slope."),
        "steps": [
            tr("Click Plane at Angle."),
            tr("Click a straight edge, a sketch line or an axis."),
            tr("Drag the ball or type the Angle."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_plane_angle.png",
    },
    "Fission180_Construct_TangentPlane": {
        "summary": tr("Makes a construction plane touching a round face (a cylinder, cone or sphere)."),
        "what": tr("The plane touches the face along a line; drag the ball or type an angle to turn "
        "it round. Use it to sketch on the side of a shaft."),
        "steps": [
            tr("Click Tangent Plane."),
            tr("Click the round face."),
            tr("Drag the ball or type the Angle."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_tangent_plane.png",
    },
    "Fission180_Construct_Midplane": {
        "summary": tr("Makes a construction plane halfway between two faces or planes."),
        "what": tr("Click two faces or planes: the plane goes midway between them (or bisects them if "
        "they meet at an angle). Handy as a Mirror plane."),
        "steps": [
            tr("Click Midplane."),
            tr("Click the first face or plane."),
            tr("Click the second one."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_midplane.png",
    },
    "Fission180_Construct_PlaneAtPoint": {
        "summary": tr("Makes a construction plane touching a face at a point."),
        "what": tr("Click a face, then a point on it: the plane touches the face there."),
        "steps": [
            tr("Click Plane Tangent to Face at Point."),
            tr("Click the face."),
            tr("Click the point."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_plane_at_point.png",
    },
    "Fission180_Construct_PlaneTwoEdges": {
        "summary": tr("Makes a construction plane through two straight edges that lie in one plane."),
        "what": tr("Click two lines, edges or axes that are parallel or meet: the plane runs through "
        "both, for example diagonally through a block."),
        "steps": [
            tr("Click Plane Through Two Edges."),
            tr("Click the first edge or line."),
            tr("Click the second one."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_plane_two_edges.png",
    },
    "Fission180_Construct_PlaneThreePoints": {
        "summary": tr("Makes a construction plane through three points."),
        "what": tr("Click three corners, sketch points or construction points: the plane runs through "
        "all three."),
        "steps": [
            tr("Click Plane Through Three Points."),
            tr("Click the three points."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_plane_three_points.png",
    },
    "Fission180_Construct_PlaneAlongPath": {
        "summary": tr("Makes a construction plane square to a curve, at a place along it."),
        "what": tr("Click an edge or a sketch curve, then slide the ball or type how far along it the "
        "plane sits (0 is the start, 1 the end). Use it to sketch a profile for a Sweep."),
        "steps": [
            tr("Click Plane Along Path."),
            tr("Click the edge or sketch curve."),
            tr("Drag the ball or type the distance (0 to 1)."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_plane_along_path.png",
    },
    "Fission180_Construct_AxisCylinder": {
        "summary": tr("Makes a construction axis through the middle of a cylinder, cone or torus."),
        "what": tr("Click a round face or a circular edge: the axis runs through its centre. Use it "
        "for a Circular Pattern or a Revolve."),
        "steps": [
            tr("Click Axis Through Cylinder/Cone/Torus."),
            tr("Click the round face or circular edge."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_axis_cylinder.png",
    },
    "Fission180_Construct_AxisNormal": {
        "summary": tr("Makes a construction axis standing square on a face at a point."),
        "what": tr("Click a face where the axis should go (or then a point to go through): the axis "
        "stands square to the face there."),
        "steps": [
            tr("Click Axis Perpendicular to Face at Point."),
            tr("Click the face where the axis goes."),
            tr("Optionally click a point it must pass through."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_axis_normal.png",
    },
    "Fission180_Construct_AxisTwoPlanes": {
        "summary": tr("Makes a construction axis where two faces or planes meet."),
        "what": tr("Click two flat faces or planes that are not parallel: the axis is the line where "
        "they cross."),
        "steps": [
            tr("Click Axis Through Two Planes."),
            tr("Click the first face or plane."),
            tr("Click the second one."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_axis_two_planes.png",
    },
    "Fission180_Construct_AxisTwoPoints": {
        "summary": tr("Makes a construction axis through two points."),
        "what": tr("Click two corners, sketch points or construction points: the axis runs through "
        "both."),
        "steps": [
            tr("Click Axis Through Two Points."),
            tr("Click the two points."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_axis_two_points.png",
    },
    "Fission180_Construct_AxisEdge": {
        "summary": tr("Makes a construction axis along a straight edge or a sketch line."),
        "what": tr("Click a straight edge or line: the axis lies along it, ready for a pattern, a "
        "revolve or a joint."),
        "steps": [
            tr("Click Axis Through Edge."),
            tr("Click the straight edge or sketch line."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_axis_edge.png",
    },
    "Fission180_Construct_PointVertex": {
        "summary": tr("Makes a construction point on a corner or a sketch point."),
        "what": tr("A point that stays on that corner, for measuring, planes and axes."),
        "steps": [
            tr("Click Point at Vertex."),
            tr("Click the corner or sketch point."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_point_vertex.png",
    },
    "Fission180_Construct_PointTwoEdges": {
        "summary": tr("Makes a construction point where two edges or lines cross."),
        "what": tr("Click two edges or sketch lines that cross (or would cross if carried on): the "
        "point goes where they meet."),
        "steps": [
            tr("Click Point Through Two Edges."),
            tr("Click the first edge."),
            tr("Click the second edge."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_point_two_edges.png",
    },
    "Fission180_Construct_PointThreePlanes": {
        "summary": tr("Makes a construction point where three faces or planes meet."),
        "what": tr("Click three flat faces or planes: the point is where all three cross."),
        "steps": [
            tr("Click Point Through Three Planes."),
            tr("Click the three faces or planes."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_point_three_planes.png",
    },
    "Fission180_Construct_PointCenter": {
        "summary": tr("Makes a construction point at the centre of a circle, a sphere or a torus."),
        "what": tr("Click a circular edge or a ball: the point sits at its centre, for example the "
        "middle of a hole."),
        "steps": [
            tr("Click Point at Center of Circle/Sphere/Torus."),
            tr("Click the circular edge or round face."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_point_center.png",
    },
    "Fission180_Construct_PointEdgePlane": {
        "summary": tr("Makes a construction point where an edge passes through a plane."),
        "what": tr("Click an edge, a sketch line or an axis, then a face or plane it crosses: the "
        "point is where they meet."),
        "steps": [
            tr("Click Point at Edge and Plane."),
            tr("Click the edge."),
            tr("Click the face or plane."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_point_edge_plane.png",
    },
    "Fission180_Construct_PointAlongPath": {
        "summary": tr("Makes a construction point at a place along a curve or edge."),
        "what": tr("Click an edge or a sketch curve, then slide the ball or type how far along it the "
        "point sits (0 is the start, 1 the end)."),
        "steps": [
            tr("Click Point Along Path."),
            tr("Click the edge or curve."),
            tr("Drag the ball or type the distance (0 to 1)."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_point_along_path.png",
    },
    # ------------------------------------------------------------------ INSPECT
    "Fission180_Measure": {
        "summary": tr("Measures lengths, areas, volumes, distances and angles of what you click."),
        "what": tr("Click one thing to see its size; click a second to see the distance between them, "
        "the angle and the X, Y, Z parts. Measure changes nothing in the design."),
        "steps": [
            tr("Press I (or click Measure)."),
            tr("Click a face, edge, corner or body."),
            tr("Click a second one for the distance and angle between them."),
            tr("Click a value to copy it; Close when done."),
        ],
        "tips": [
            tr("Show Snap Points lets you measure centre to centre of two holes."),
            tr("Selection Filter Bodies measures whole bodies."),
        ],
        "picture": "solid_measure.png",
    },
    "Fission180_Interference": {
        "summary": tr("Finds where bodies overlap and shows the shared volume in red."),
        "what": tr("Pick two or more bodies and press Compute: every overlapping pair is listed with "
        "the volume they share. Use it to check that parts of an assembly do not collide."),
        "steps": [
            tr("Click Interference."),
            tr("Click the bodies to check."),
            tr("Tick Include Coincident Faces to also list parts that only touch."),
            tr("Press Compute, then OK to keep the result."),
        ],
        "tips": [],
        "picture": "solid_interference.png",
    },
    "Fission180_CurvatureCombAnalysis": {
        "summary": tr("Draws curvature combs on edges: long teeth curve strongly, smooth combs mean "
        "smooth edges."),
        "what": tr("Shows how an edge bends along its length. A jump in the comb is a kink you can "
        "feel in the part. Density and scale set the teeth."),
        "steps": [
            tr("Click Curvature Comb Analysis."),
            tr("Click the edges."),
            tr("Set Density and Scale."),
            tr("Click OK to keep it in the browser's Analysis folder."),
        ],
        "tips": [],
        "picture": "solid_curvature_comb.png",
    },
    "Fission180_ZebraAnalysis": {
        "summary": tr("Reflects stripes on bodies: smooth, unbroken stripes mean smooth surfaces."),
        "what": tr("Stripes that jump or bend sharply where two faces meet show that the joint is not "
        "smooth. Choose stripe Direction and Repeats; Lock Stripes keeps them still while you "
        "turn the view."),
        "steps": [
            tr("Click Zebra Analysis."),
            tr("Click the bodies."),
            tr("Set Direction and Repeats."),
            tr("Click OK to keep it (its eye in the browser hides it)."),
        ],
        "tips": [],
        "picture": "solid_zebra.png",
    },
    "Fission180_DraftAnalysis": {
        "summary": tr("Colours faces by their draft angle, so you see what a mould could not release."),
        "what": tr("Pick a pull direction: faces steep enough are green or blue, faces without enough "
        "draft red. Set the angles that count as enough."),
        "steps": [
            tr("Click Draft Analysis."),
            tr("Click the bodies."),
            tr("Click the pull direction: a plane, flat face, edge or axis."),
            tr("Set the angle limits, then click OK."),
        ],
        "tips": [
            tr("Draft in MODIFY tilts the red faces."),
        ],
        "picture": "solid_draft_analysis.png",
    },
    "Fission180_CurvatureMapAnalysis": {
        "summary": tr("Colours surfaces by how strongly they curve."),
        "what": tr("Flat areas and strong curves get different colours: Gaussian, Principal Minimum "
        "or Principal Maximum curvature, smooth or in bands."),
        "steps": [
            tr("Click Curvature Map Analysis."),
            tr("Click the bodies."),
            tr("Choose the Type and the Display."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_curvature_map.png",
    },
    "Fission180_IsocurveAnalysis": {
        "summary": tr("Draws lines of constant U and V across faces, with curvature combs if you "
        "like."),
        "what": tr("Shows the flow of a surface's own grid lines, to judge how smoothly it is built."),
        "steps": [
            tr("Click Isocurve Analysis."),
            tr("Click the faces."),
            tr("Set U, V or both and the number of lines; tick Curvature Combs."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_isocurve.png",
    },
    "Fission180_AccessibilityAnalysis": {
        "summary": tr("Colours where a tool coming from a direction can reach the bodies."),
        "what": tr("Pick a direction: faces a tool from that side can reach are coloured apart from "
        "those it cannot, for machining or mould checks."),
        "steps": [
            tr("Click Accessibility Analysis."),
            tr("Click the bodies."),
            tr("Click a direction: a plane, flat face, edge or axis."),
            tr("Choose Direction 1, 2 or both, then click OK."),
        ],
        "tips": [],
        "picture": "solid_accessibility.png",
    },
    "Fission180_MinimumRadiusAnalysis": {
        "summary": tr("Colours inside rounds by whether a cutting tool of a given radius fits in "
        "them."),
        "what": tr("Rounds tighter than the Minimum Radius are red, those the tool fits green. Use it "
        "before milling a pocket."),
        "steps": [
            tr("Click Minimum Radius Analysis."),
            tr("Click the bodies."),
            tr("Set Minimum Radius and Maximum Tool Radius."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_min_radius.png",
    },
    "Fission180_EnvironmentMapAnalysis": {
        "summary": tr("Reflects a studio in the surfaces: smooth reflections mean smooth surfaces."),
        "what": tr("Like a polished car body under lights: kinks and bumps show as breaks in the "
        "reflection. Choose Studio or Horizon and the reflection strength."),
        "steps": [
            tr("Click Environmental Map Analysis."),
            tr("Click the bodies."),
            tr("Choose the Environment and Reflection Strength."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_environment_map.png",
    },
    "Fission180_SectionAnalysis": {
        "summary": tr("Shows the design cut open along a plane, to look inside it."),
        "what": tr("Click a plane or a flat face: the part is shown cut there with the cut faces "
        "hatched. Drag the arrow to move the cut, the balls to tilt it. The bodies themselves do "
        "not change."),
        "steps": [
            tr("Click Section Analysis."),
            tr("Click an origin square, a plane or a flat face."),
            tr("Drag the arrow or type the Distance; Flip shows the other half."),
            tr("Click OK to keep it (its eye in the browser hides it)."),
        ],
        "tips": [],
        "picture": "solid_section.png",
    },
    "Fission180_CenterOfMass": {
        "summary": tr("Marks the centre of mass of the bodies you pick, with its X, Y, Z."),
        "what": tr("Useful to see where a part balances. With no body picked, every visible body "
        "counts."),
        "steps": [
            tr("Click Center of Mass."),
            tr("Click the bodies (or none for all)."),
            tr("Read X, Y, Z; click OK to keep the mark."),
        ],
        "tips": [
            tr("Give the bodies a Physical Material first for a true balance."),
        ],
        "picture": "solid_center_of_mass.png",
    },
    "Fission180_ComponentColors": {
        "summary": tr("Draws every component in a colour of its own; again to go back."),
        "what": tr("Tells the parts of an assembly apart at a glance. Only the display changes."),
        "steps": [
            tr("Press Shift+N (or click Display Component Colors)."),
            tr("Press it again to see the normal looks."),
        ],
        "tips": [],
        "picture": "solid_component_colors.png",
    },
    "Fission180_ComponentColorSwatch": {
        "summary": tr("Shows each component's colour as a mark on its browser row and timeline steps."),
        "what": tr("Helps find which steps belong to which component. Click again to hide the marks."),
        "steps": [
            tr("Click Component Color Swatch."),
            tr("Click it again to hide the marks."),
        ],
        "tips": [],
        "picture": "solid_component_swatch.png",
    },
    "Fission180_MeshShowFaceGroups": {
        "summary": tr("Shows the face groups of mesh bodies in colours; again to hide the colours."),
        "what": tr("Face groups are areas of a mesh picked as one. Only the display changes."),
        "steps": [
            tr("Press Shift+F (or click Display Mesh Face Groups)."),
            tr("Press it again to see the body's own look."),
        ],
        "tips": [tr("No colours yet? Run PREPARE > Generate Face Groups first.")],
        "picture": "mesh_face_groups.png",
    },
    "Fission180_Properties": {
        "summary": tr("Shows mass, volume, area, centre of mass and size of the selected bodies."),
        "what": tr("Lists the physical values of what is selected (the whole design when nothing is): "
        "material, density, mass, volume, area, bounding box, centre of mass and moments of "
        "inertia. Part Number and Description can be typed for the drawing's parts list."),
        "steps": [
            tr("Select bodies or components (or nothing)."),
            tr("Click Properties."),
            tr("Click other bodies while it is open; Copy to Clipboard copies the list."),
        ],
        "tips": [],
        "picture": "solid_properties.png",
    },
    # ------------------------------------------------------------------ INSERT
    "Fission180_Decal": {
        "summary": tr("Puts a picture on a face of a body, flat or curved: a label, a logo, a "
        "marking."),
        "what": tr("Pick an image, click a face, then move, turn and scale it with the handles or "
        "values. Chain Faces wraps it over the faces next to it."),
        "steps": [
            tr("Click Decal and choose the picture file."),
            tr("Click the face it goes on."),
            tr("Move, turn and scale it with the handles or the values."),
            tr("Set the Opacity, then click OK."),
        ],
        "tips": [],
        "picture": "solid_decal.png",
    },
    "Fission180_InsertCanvas": {
        "summary": tr("Puts a reference picture on a plane, to trace over it in a sketch."),
        "what": tr("Pick an image and a plane or flat face. Set its opacity, position and size; "
        "Calibrate sizes it from two points and their real distance."),
        "steps": [
            tr("Click Canvas and choose the picture file."),
            tr("Click an origin square or a flat face."),
            tr("Move, turn and scale it with the handles; set the Canvas Opacity."),
            tr("Click OK, then sketch over it."),
        ],
        "tips": [
            tr("Right-click the canvas in the browser > Calibrate to make it true size."),
        ],
        "picture": "solid_canvas.png",
    },
    "Fission180_InsertSVG": {
        "summary": tr("Brings the curves of an SVG file into a sketch."),
        "what": tr("Pick a plane (or use the open sketch) and the file: its curves become sketch "
        "curves you can extrude. Move, turn, scale or flip them before OK."),
        "steps": [
            tr("Click Insert SVG."),
            tr("Click a plane or flat face (or open a sketch first)."),
            tr("Choose the SVG file."),
            tr("Move, turn or scale it with the handles, then click OK."),
        ],
        "tips": [],
        "picture": "solid_insert_svg.png",
    },
    "Fission180_InsertDXF": {
        "summary": tr("Brings the curves of a DXF drawing into a sketch, one sketch or one per layer."),
        "what": tr("Pick a plane and the file: its lines and arcs become sketch curves. Set the "
        "Units; Insert Mode puts each layer in a sketch of its own."),
        "steps": [
            tr("Click Insert DXF."),
            tr("Click a plane or flat face."),
            tr("Choose the DXF file and its Units."),
            tr("Move or turn it, then click OK."),
        ],
        "tips": [],
        "picture": "solid_insert_dxf.png",
    },
    "Fission180_InsertMesh": {
        "summary": tr("Brings an STL, OBJ, 3MF, PLY, FBX or USD file in as a mesh body."),
        "what": tr("Set the Unit Type the file was made in, place it (Center, Move to Ground, the "
        "arrows), then OK. A mesh is triangles: use Convert Mesh (MESH tab) to make it a solid "
        "you can model on."),
        "steps": [
            tr("Click Insert Mesh and choose the file."),
            tr("Check the Unit Type (the size shown tells if it is right)."),
            tr("Place it with the arrows, Center or Move to Ground."),
            "Click OK.",
        ],
        "tips": [],
        "picture": "solid_insert_mesh.png",
    },
    "Fission180_InsertDesign": {
        "summary": tr("Inserts another saved design as a component, linked to its file."),
        "what": tr("The other design comes in as one component; when it changes, this design follows. "
        "The Move dialog then places it."),
        "steps": [
            tr("Save this design first."),
            tr("Click Insert Component and choose the design file."),
            tr("Place it with the Move dialog and click OK."),
        ],
        "tips": [],
        "picture": "solid_insert_component.png",
    },
    "Fission180_InsertDerive": {
        "summary": tr("Brings bodies, sketches, planes and parameters of a saved design in, linked."),
        "what": tr("Pick a design and tick what to take: it comes in as one Derive step and can be "
        "updated when the source changes."),
        "steps": [
            tr("Click Insert Derive and choose the saved design."),
            tr("Tick the items to bring in."),
            "Click OK.",
        ],
        "tips": [
            tr("Right-click the Derive step > Update Derive after the source changed."),
        ],
        "picture": "solid_insert_derive.png",
    },
    "Fission180_InsertSTEP": {
        "summary": tr("Brings STEP or IGES files in as components, with their parts, names and "
        "colours."),
        "what": tr("The usual way to bring in parts from other CAD programs or suppliers. Several "
        "files can be picked at once; the Move dialog then places them."),
        "steps": [
            tr("Click Insert STEP."),
            tr("Choose one or more STEP or IGES files."),
            tr("Place them with the Move dialog and click OK."),
        ],
        "tips": [],
        "picture": "solid_insert_step.png",
    },
    "Fission180_Hardware": {
        "summary": tr("Inserts a standard part (screw, nut, washer, bearing...) and makes the hole it "
        "needs."),
        "what": tr("Search or pick the part and size, metric or inch, then click a hole, a round edge, "
        "a face or a sketch point: the part sits there, holes like it are filled too, and the "
        "matching hole can be drilled in the same step. A see-through part under the mouse shows "
        "where a click puts it."),
        "steps": [
            tr("Click Hardware."),
            tr('Type what you need in Search ("m3 cap screw") or choose Type and Size.'),
            tr("Click a hole, a round edge, a flat face or a sketch point to place it."),
            tr("Tick Make the hole too if there is no hole yet."),
            "Click OK.",
        ],
        "tips": [
            tr("For a nut or a washer, click the screw: it goes on past the parts the screw holds. "
            "Click the screw's head to put a washer under the head (the screw moves out)."),
            tr("On a sketch point the part follows the point when you move it."),
        ],
        "picture": "solid_hardware.png",
    },
    "Fission180_InsertCataloguePart": {
        "summary": tr("Opens a supplier's catalogue in your browser and inserts the STEP file you "
        "download."),
        "what": tr("Pick a supplier and a part number: the page opens in your own web browser. "
        "Download the STEP model there; the dialog finds it in Downloads and inserts it."),
        "steps": [
            tr("Click Insert Catalogue Part."),
            tr("Pick the supplier, type the part number, Open in my web browser."),
            tr("Download the part's STEP model on the website."),
            tr("Check the Downloaded file and click OK."),
        ],
        "tips": [
            tr("Keep in My Library keeps the part for your other designs, with its supplier and part "
            "number."),
        ],
        "picture": "solid_catalogue_part.png",
    },
    "Fission180_MyLibrary": {
        "summary": tr("Your own parts, kept for every design: find one by name, size or part number and "
        "insert a copy."),
        "what": tr("Keep the STEP files you download and the components you make in one folder, sorted "
        "by category, with the supplier and the part number. A design keeps its own copy, so it also "
        "opens on a computer without the library."),
        "steps": [
            tr("Click My Library."),
            tr("Type a name, a size or a part number in Search, or choose a category."),
            tr("Double-click a part, or choose it and click Insert."),
            tr("Place it with the arrows and click OK."),
        ],
        "tips": [
            tr("Drop STEP files on the window to keep them, or click Add File."),
            tr("To keep a component of a design, right-click it in the browser: Add to My Library."),
        ],
        "picture": "solid_my_library.png",
    },
    # ------------------------------------------------------------------ SELECT
    "Fission180_Select": {
        "summary": tr("The selection tool: click to select, drag a box, or hold the button for Select "
        "Other."),
        "what": tr("Ends the command that runs and goes back to selecting. Drag left to right to take "
        "what is fully inside the box, right to left for what it touches."),
        "steps": [
            tr("Click Select: the command that runs ends."),
            tr("Click things to select them; Shift adds, Ctrl toggles."),
            tr("Drag a box to select several."),
        ],
        "tips": [],
        "picture": "solid_select.png",
    },
    "Fission180_SelectWindow": {
        "summary": tr("A dragged box selects: left to right what is fully inside, right to left what "
        "it touches."),
        "what": tr("The usual box selection mode."),
        "steps": [
            tr("Press 1 (or click Window Selection)."),
            tr("Drag a box over the model."),
        ],
        "tips": [],
        "picture": "solid_select_window.png",
    },
    "Fission180_SelectFreeform": {
        "summary": tr("Draw a free shape around things to select them."),
        "what": tr("Like the box, but any shape: handy around odd groups of faces. The drag direction "
        "works like the box."),
        "steps": [
            tr("Press 2 (or click Freeform Selection)."),
            tr("Hold the button and draw round what to select."),
        ],
        "tips": [],
        "picture": "solid_select_freeform.png",
    },
    "Fission180_SelectPaint": {
        "summary": tr("Drag over things: everything the pointer passes is selected."),
        "what": tr("Paint across many faces or edges in one stroke."),
        "steps": [
            tr("Press 3 (or click Paint Selection)."),
            tr("Hold the button and drag over what to select."),
        ],
        "tips": [],
        "picture": "solid_select_paint.png",
    },
    "Fission180_SelectThrough": {
        "summary": tr("A box also takes what is hidden behind other faces."),
        "what": tr("Off, a box takes only what the view shows; on, it reaches through the model."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Select Through (a tick shows it is on)."),
        ],
        "tips": [],
        "picture": "solid_select_through.png",
    },
    "Fission180_SelectFilterBodies": {
        "summary": tr("Whole bodies can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, clicks and boxes skip bodies."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Bodies to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_bodies.png",
    },
    "Fission180_SelectFilterFaces": {
        "summary": tr("Faces of bodies can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, faces do not light up or get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Body Faces to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_faces.png",
    },
    "Fission180_SelectFilterEdges": {
        "summary": tr("Edges of bodies can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, edges do not light up or get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Body Edges to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_edges.png",
    },
    "Fission180_SelectFilterVertices": {
        "summary": tr("Corner points of bodies can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, corners do not light up or get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Body Vertices to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_vertices.png",
    },
    "Fission180_SelectFilterSketchCurves": {
        "summary": tr("Lines and curves of sketches can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, sketch curves do not light up or get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Sketch Curves to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_sketch_curves.png",
    },
    "Fission180_SelectFilterSketchPoints": {
        "summary": tr("Points of sketches can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, sketch points do not light up or get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Sketch Points to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_sketch_points.png",
    },
    "Fission180_SelectFilterWorkGeometry": {
        "summary": tr("Construction planes, axes and points can be selected (untick to leave them "
        "out)."),
        "what": tr("A selection filter: with it off, construction geometry does not get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Work Geometry to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_filter_work.png",
    },
    "Fission180_SelectFilterComponents": {
        "summary": tr("Whole components can be selected in the 3D view."),
        "what": tr("A selection filter: with Bodies, Body Faces, Body Edges and Body Vertices off, a click takes the whole component."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Components to tick or untick it."),
        ],
        "tips": [tr("Select Component Priority sets this in one click.")],
        "picture": "solid_new_component.png",
    },
    "Fission180_SelectFilterJointOrigins": {
        "summary": tr("Joint origins can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, a click does not take a joint origin that is in the way."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Joint Origins to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_joint_origin.png",
    },
    "Fission180_SelectFilterCanvases": {
        "summary": tr("Canvases can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, the picture you draw over does not get picked."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Canvases to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_canvas.png",
    },
    "Fission180_SelectFilterDecals": {
        "summary": tr("Decals can be selected (untick to leave them out)."),
        "what": tr("A selection filter: with it off, a click on a decal does not take it."),
        "steps": [
            tr("Open SELECT > Selection Filters."),
            tr("Click Decals to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_decal.png",
    },
    "Fission180_SelectPriorityComponent": {
        "summary": tr("Only whole components: a click on a body selects its component (again: every "
        "filter on)."),
        "what": tr("Use it before Move, Joint or Appearance on whole components."),
        "steps": [
            tr("Open SELECT > Selection Priority."),
            tr("Click Select Component Priority; click it again to go back."),
        ],
        "tips": [tr("A body that is in no component is not taken: its row in the browser is.")],
        "picture": "solid_new_component.png",
    },
    "Fission180_InvertSelection": {
        "summary": tr("Everything of the same kind that is not selected, instead of what is."),
        "what": tr("Faster than picking nearly everything: select the few you do not want."),
        "steps": [
            tr("Select one or more bodies, components, faces, edges or sketch curves."),
            tr("Open SELECT > Selection Tools > Invert Selection."),
        ],
        "tips": [tr("Hidden bodies are left alone.")],
        "picture": "solid_priority_body.png",
    },
    "Fission180_SelectBySize": {
        "summary": tr("The bodies between a smallest and a largest size."),
        "what": tr("Finds the screws and washers of a big design to hide or remove them at once."),
        "steps": [
            tr("Open SELECT > Selection Tools > Select By Size."),
            tr("Set Minimum Size and Maximum Size: the bodies found light up."),
            tr("OK keeps them selected."),
        ],
        "tips": [tr("The size is from one corner of a body's bounding box to the opposite one.")],
        "picture": "solid_filter_bodies.png",
    },
    "Fission180_SelectByBoundary": {
        "summary": tr("The bodies inside or outside a box, a cylinder or a sphere."),
        "what": tr("Takes one area of a big design without picking its parts one by one."),
        "steps": [
            tr("Open SELECT > Selection Tools > Select By Boundary."),
            tr("Choose the shape, its centre and its size."),
            tr("Choose Inside or Outside; OK keeps the selection."),
        ],
        "tips": [tr("Tick Intersected for bodies that lie partly in the shape too.")],
        "picture": "solid_select_window.png",
    },
    "Fission180_SelectPriorityBody": {
        "summary": tr("Only whole bodies: a click on a face selects its body (again: every filter "
        "on)."),
        "what": tr("Use it before Move, Combine or Appearance on many bodies."),
        "steps": [
            tr("Open SELECT > Selection Priority."),
            tr("Click Select Body Priority; click it again to go back."),
        ],
        "tips": [],
        "picture": "solid_priority_body.png",
    },
    "Fission180_SelectPriorityFace": {
        "summary": tr("Only faces of bodies can be selected (again: every filter on)."),
        "what": tr("Use it when edges keep getting picked instead of faces."),
        "steps": [
            tr("Open SELECT > Selection Priority."),
            tr("Click Select Face Priority; click it again to go back."),
        ],
        "tips": [],
        "picture": "solid_priority_face.png",
    },
    "Fission180_SelectPriorityEdge": {
        "summary": tr("Only edges of bodies can be selected (again: every filter on)."),
        "what": tr("Use it to box-select many edges for a fillet without catching faces."),
        "steps": [
            tr("Open SELECT > Selection Priority."),
            tr("Click Select Edge Priority; click it again to go back."),
        ],
        "tips": [],
        "picture": "solid_priority_edge.png",
    },
    "Fission180_SelectOther": {
        "summary": tr("Lists everything under the pointer, front to back, to pick a hidden one."),
        "what": tr("Picks a face, edge or body that something else covers. Holding the left button "
        "still on the model for about a second opens the same list."),
        "steps": [
            tr("Point at the spot and hold the left button (or click Select Other)."),
            tr("Hover a row to see it on the model; click it to select it."),
        ],
        "tips": [],
        "picture": "solid_select_other.png",
    },
    "Std_SelectAll": {
        "summary": tr("Selects every object of the design."),
        "what": tr("Selects all bodies, sketches and other objects at once, for example to hide or "
        "move them all."),
        "steps": [
            tr("Open the SELECT menu."),
            tr("Click Select All."),
        ],
        "tips": [
            tr("Esc clears the selection."),
        ],
        "picture": "solid_select_all.png",
    },
    "Fission180_ComponentDrag": {
        "summary": tr("When ticked, dragging a component moves it along its joints."),
        "what": tr("Untick it to draw a selection box when you start a drag on a component."),
        "steps": [
            tr("Open the SELECT menu."),
            tr("Click Component Drag to tick or untick it."),
        ],
        "tips": [],
        "picture": "solid_component_drag.png",
    },
    "Fission180_ElecAssociativePCB": {
        "summary": tr("Make a circuit board whose outline follows a sketch."),
        "what": tr("For a board that has to fit a case: draw its outline as a sketch, or click a flat face. "
        "Change the sketch and the board changes with it, in 2D and in 3D. Closed curves inside the "
        "outline become cut-outs."),
        "steps": [
            tr("Draw the board's outline as a sketch."),
            tr("Click Create Associative PCB and choose the sketch or a flat face."),
            tr("Type the thickness and click OK."),
        ],
        "tips": [
            tr("Break Link in Link to 2D PCB (3D PCB tab) lets the board go its own way."),
        ],
        "picture": "elec_pcb_associative.png",
    },
    "Fission180_ElecIndependentPCB": {
        "summary": tr("Make a circuit board with a copy of a sketch's outline."),
        "what": tr("The board gets the shape the sketch or flat face has now. Later changes of the sketch do "
        "not reach it: its outline is then changed on the 2D board."),
        "steps": [
            tr("Draw the board's outline as a sketch, or have a body with a flat face of that shape."),
            tr("Click Create Independent PCB and choose the sketch or the face."),
            tr("Type the thickness and click OK."),
        ],
        "tips": [
            tr("Use Create Associative PCB when the board has to follow the case."),
        ],
        "picture": "elec_pcb_independent.png",
    },
}
