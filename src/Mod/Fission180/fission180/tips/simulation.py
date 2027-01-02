# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the SIMULATION workspace: its SETUP and RESULTS tabs (wave 8, builder
tips-workspaces).

One entry per ribbon command id: "summary" (the small tooltip), "what", "steps", "tips" and
"picture" (a file in fission180/icons/tips/, made by
tools/fission180/tip_pictures_simulation.py). The texts describe what Fission 180's own dialogs
do (simulation_ui.py, simulation_dialogs.py, simulation_panels.py, simulation_solve_dialog.py,
simulation_results_ui.py, simulation_results_panels.py). Manage Physical Materials and Measure
are on the SOLID tab too, so their entries live in tips/solid.py.
"""

from ..i18n import tr

TIPS = {
    # ------------------------------------------------------------------ SETUP
    "Fission180_SimNewStudy": {
        "summary": tr("Start a new simulation study of the design: stress, vibration, buckling, heat."),
        "what": (
            tr("A study holds one simulation. "
            "Static Stress shows how a part bends and where it is stressed; Modal Frequencies how "
            "fast it vibrates; Structural Buckling when it suddenly gives way; "
            "Thermal how hot it gets; Thermal Stress what heat does to it; Nonlinear Static Stress "
            "follows parts that bend far or yield; Quasi-Static snap fits; Event drops and blows. Greyed: not there yet.")
        ),
        "steps": [
            tr("Click New Simulation Study."),
            tr("Click the tile of the study type, for example Static Stress."),
            tr("Optionally click the gear to change the Study Settings."),
            tr("Click Create Study: it shows in the browser as Study 1 - Static Stress."),
        ],
        "tips": [
            tr("The first visit to SIMULATION opens this dialog by itself."),
            tr("Right-click a study in the browser > Clone Study to try a change side by side."),
        ],
        "picture": "sim_new_study.png",
    },
    "Fission180_SimStudyMaterials": {
        "summary": tr("Choose each body's material for this study, without changing the design."),
        "what": (
            tr("Lists every body with its Model Material and its Study Material, (Same as Model) "
            "at first. Pick another material to try it in this study only, leave a body out "
            "with In Study, and choose whether the safety factor compares the stress with the "
            "Yield Strength or the Ultimate Tensile Strength.")
        ),
        "steps": [
            tr("Click Study Materials."),
            tr("In a body's row, pick a Study Material."),
            tr("Click a row to read the values used (stiffness, density, strength)."),
            tr("Set the Safety Factor basis and click OK."),
        ],
        "tips": [
            tr("A body without a physical material gets one in DESIGN > Physical Material."),
            tr("3D-printed takes its infill, walls and layers into account: an estimate. Brown lines on the "
            "part show the layers."),
        ],
        "picture": "sim_study_materials.png",
    },
    "Fission180_SimConstraints": {
        "summary": tr("Hold the part where it is fixed, pinned or resting on something."),
        "what": (
            tr("A simulation needs to know where the part is held, like the bolted foot of a "
            "bracket. Fixed holds faces, edges or corners still; Pin lets a round hole turn; "
            "Frictionless lets a face slide along itself; Prescribed Displacement moves faces "
            "by a set distance.")
        ),
        "steps": [
            tr("Click Structural Constraints."),
            tr("Pick the Type: Fixed, Pin, Frictionless or Prescribed Displacement."),
            tr("Click the faces to hold (only what the type takes lights up)."),
            tr("For Fixed, untick Ux, Uy or Uz to let it move that way; click OK."),
        ],
        "tips": [
            tr("Cones show a Fixed constraint on the model."),
            tr("Not held enough? DISPLAY > DOF View shows how the part can still move."),
        ],
        "picture": "sim_constraints.png",
    },
    "Fission180_SimLoads": {
        "summary": tr("Push, pull or twist the part: a force, a pressure, a moment or a bearing load."),
        "what": (
            tr("Adds what acts on the part. Force pushes faces, edges or points; Pressure presses "
            "evenly on faces; Moment twists; Bearing Load presses across a hole like a shaft; "
            "Remote Force acts from a point off the part. Values take units: 100 N, 2 MPa, "
            "10 lbf.")
        ),
        "steps": [
            tr("Click Structural Loads and pick the Type, for example Force."),
            tr("Click the faces the load acts on."),
            tr("Type the Magnitude."),
            tr("Set the direction (Normal to the faces, an Angle or a Vector); Flip Direction "
            "turns it round."),
            tr("Click OK: arrows show the load on the model."),
        ],
        "tips": [
            tr("Force Per Entity puts the full force on each picked face instead of sharing it."),
        ],
        "picture": "sim_loads.png",
    },
    "Fission180_SimThermalLoads": {
        "summary": tr("Heat or cool the part: a temperature, a heat source, air that cools it."),
        "what": (
            tr("What heats and cools the part, for Thermal and Thermal Stress studies. Applied "
            "Temperature keeps faces at a temperature; Heat Source puts heat in (watts); "
            "Convection lets air or water take it away; Radiation lets hot faces glow it away; "
            "Internal Heat warms a whole body from inside.")
        ),
        "steps": [
            tr("Click Thermal Loads and pick the Type, for example Heat Source."),
            tr("Click the faces it acts on (Internal Heat: the body)."),
            tr("Type the values: 60 °C, 25 W, 10 W/(m² K); units like °F or BTU/h work too."),
            "Click OK.",
        ],
        "tips": [
            tr("Heat needs a way out: add a temperature, Convection or Radiation somewhere."),
            tr("Convection in still air is about 5 to 10 W/(m² K), with a fan 25 to 100."),
        ],
        "picture": "sim_thermal_loads.png",
    },
    "Fission180_SimCooling": {
        "picture": "sim_cooling.png",
        "summary": tr("Tell an Electronics Cooling study what makes heat and what moves air."),
        "what": (
            tr("Chips, coils and batteries with the watts they make and the highest temperature they may have, fans and "
            "vents by a click in their hole, and the circuit board, whose copper spreads the heat. "
            "The air itself is found from the design: nothing to draw.")
        ),
        "steps": [
            tr("Click Cooling. Type is Heat Source: click the chips and type their watts."),
            tr("Tick Has a highest temperature and type what the data sheet allows."),
            tr("For a fan or a grille choose Fan or Vent and click inside the hole. The arrow shows which way it blows."),
            tr("Click OK, then Solve."),
        ],
        "tips": [
            tr("A hole that is simply open needs no Vent: air passes there by itself."),
            tr("20 m³/h is a small 60 mm fan; CFM works too."),
        ],
    },
    "Fission180_SimAirflow": {
        "picture": "sim_airflow.png",
        "summary": tr("The room around the case, which way is down, and how fine the airflow is worked out."),
        "what": (
            tr("The room temperature, natural airflow (warm air rises), which way is down, whether the case stands on a "
            "table, heat radiation, the height above the sea and how fine the grid is.")
        ),
        "steps": [
            tr("Click Airflow Settings and type the warmest room the case has to work in."),
            tr("Choose which way is down when the case hangs on a wall or stands on its side."),
            "Click OK.",
        ],
        "tips": [tr("Use the Fast grid while you try things and Normal or Fine for the answer.")],
    },
    "Fission180_SimResultsCooling": {
        "picture": "simr_cooling.png",
        "summary": tr("Is every part cool enough, and where does the air go?"),
        "what": (
            tr("Every part's hottest place against what it may have, what each fan and vent moves, how sure the numbers "
            "are, and the air itself: its speed or temperature on a cut, arrows, and lines along its way.")
        ),
        "steps": [
            tr("Solve an Electronics Cooling study: the window opens with the results."),
            tr("Choose Air Speed or Air Temperature and drag the slider to move the cut."),
            tr("Tick Airflow lines to see the way the air takes past the hot parts."),
        ],
        "tips": [tr("Colours mean the same on the parts and in the air when Air Temperature is shown.")],
    },
    "Fission180_SimInjectionLocations": {
        "summary": tr("Click where the molten plastic comes into the mold."),
        "what": (
            tr("For Injection Molding studies. Every place you click is a gate: the melt starts there and "
            "runs through the part. Where it is decides how far the plastic has to go, how hard the "
            "machine must push, and where fronts meet.")
        ),
        "steps": [
            tr("Click Injection Locations."),
            tr("Click on the part; click again elsewhere for a second place."),
            tr("For an exact place, choose it in the list and type its X, Y and Z."),
            "Click OK.",
        ],
        "tips": [
            tr("Start with one near the middle, on a thick wall and on a side nobody looks at."),
            tr("Two locations need less pressure, but leave a weld line where they meet."),
        ],
        "picture": "sim_injection_locations.png",
    },
    "Fission180_SimProcessSettings": {
        "summary": tr("How hot, how fast and how hard the plastic is injected."),
        "what": (
            tr("For Injection Molding studies. Left alone, the temperatures are the usual ones of the "
            "plastic and the time is the one that needs the least pressure. Change them to try what "
            "your molder's machine does.")
        ),
        "steps": [
            tr("Click Process Settings (under MANAGE)."),
            tr("Injection Time: Automatic, or Specified and a time."),
            tr("Change a temperature or the machine's highest pressure if you know them. Click OK."),
        ],
        "tips": [
            tr("Hotter melt flows more easily, but the part cools for longer."),
            tr("Reset to Default brings the plastic's own values back."),
        ],
        "picture": "sim_process_settings.png",
    },
    "Fission180_SimSetupSummary": {
        "summary": tr("Everything an Injection Molding study needs, in one list."),
        "what": (
            tr("Shows the part, its plastic, the injection locations and the settings, with a mark on what "
            "is missing. It opens by itself for a new study.")
        ),
        "steps": [
            tr("Click Setup Summary (under SOLVE)."),
            tr("A red mark stops the study, a yellow one is a warning: read the line under it."),
            tr("Edit takes you to the right dialog. Solve when nothing is red."),
        ],
        "tips": [
            tr("The results are an estimate, not a full mold simulation."),
        ],
        "picture": "sim_setup_summary.png",
    },
    "Fission180_SimSimplify": {
        "summary": tr("Leave small features, faces or bodies out of a study."),
        "what": (
            tr("Small rounds and holes far from where the part is loaded cost thousands of "
            "elements and change nothing. The study does without them; the design keeps them, "
            "and later design changes still reach the study.")
        ),
        "steps": [
            tr("Click Simplify (under SIMPLIFY). Untick the bodies the study can do without."),
            tr("Tick the steps to leave out, or click faces. Find adds every small hole and round."),
            tr("What goes is red. Click OK."),
        ],
        "tips": [
            tr("Keep a round in an inside corner that is loaded: the stress is highest there."),
            tr("Suppress the Simplify row in the browser to solve with everything again."),
        ],
        "picture": "sim_simplify.png",
    },
    "Fission180_SimReplacePrimitives": {
        "summary": tr("A plain box, cylinder or sphere instead of bodies, in the study only."),
        "what": (
            tr("For parts whose own stress does not matter: a motor, a bolt with its nut. The "
            "study solves much faster, and the primitive still pushes on what it touches. The "
            "design keeps the bodies.")
        ),
        "steps": [
            tr("Click Replace with Primitives (under SIMPLIFY), then the bodies."),
            tr("Choose the Shape. Its sizes come from the bodies; type another one to change it."),
            tr("Click OK. The Simplify dialog lists it: untick it to have the bodies back."),
        ],
        "tips": [
            tr("The message says how much bigger the shape is than the bodies: it is that much "
            "heavier too."),
            tr("Several bodies become one shape, made of the first one's study material."),
        ],
        "picture": "sim_primitives.png",
    },
    "Fission180_SimLinearLoad": {
        "summary": tr("The whole model speeds up in a straight line, and its own mass pushes on it."),
        "what": (
            tr("Acts on every body of the study by its mass, like gravity in any direction and "
            "size: a part in a car that brakes, a shaker, a lift that starts. The arrow is the "
            "way the material is pushed.")
        ),
        "steps": [
            tr("Click Linear Global Load (under LOADS)."),
            tr("Type the direction, or choose Normal and click a flat face or a straight edge."),
            tr("Type the Magnitude: 20 m/s^2, or 5 g. Click OK."),
        ],
        "tips": [tr("It adds to gravity when both are on."), tr("Every body needs a material with a density.")],
        "picture": "sim_linear_load.png",
    },
    "Fission180_SimAngularLoad": {
        "summary": tr("The whole model turns about an axis: a wheel, a rotor, a fan."),
        "what": (
            tr("Velocity pulls every bit of the part outwards, the more the further it is from the "
            "axis. Acceleration leaves the material behind while the part speeds up. Use one or "
            "both.")
        ),
        "steps": [
            tr("Click Angular Global Load (under LOADS)."),
            tr("Choose Pick and click a round face for the axis, or type a point and a direction."),
            tr("Type the Velocity: 3000 rpm. Click OK."),
        ],
        "tips": [tr("Hold the part where its shaft holds it."), tr("Twice the speed is four times the stress.")],
        "picture": "sim_angular_load.png",
    },
    "Fission180_SimPointMassAuto": {
        "summary": tr("Replace a heavy body by its mass, so it need not be meshed."),
        "what": (
            tr("The bodies you pick leave the study. Their mass, at their centre of mass, pulls on "
            "the faces that carry them: a motor on a bracket, for example.")
        ),
        "steps": [
            tr("Click Point Mass (Auto) (under LOADS)."),
            tr("Click the bodies to replace, then click the Faces box and the faces that carry them."),
            tr("Click OK, and switch Gravity on (or add a global load): without one it weighs nothing."),
        ],
        "tips": [
            tr("The mass comes from the body's material in Study Materials."),
            tr("In a Modal Frequencies study it swings along: it needs no gravity there."),
        ],
        "picture": "sim_point_mass_auto.png",
    },
    "Fission180_SimPointMassManual": {
        "summary": tr("Add the mass of a part you did not model."),
        "what": (
            tr("A mass at a point, carried by the faces you pick. It pulls on them with its lever "
            "arm when Gravity or a global load is on.")
        ),
        "steps": [
            tr("Click Point Mass (Manual) (under LOADS)."),
            tr("Click the faces that carry it and type the Mass."),
            tr("Type where its centre is (Point X, Y, Z). Click OK."),
        ],
        "tips": [
            tr("The point starts in the middle of the faces."),
            tr("In a Modal Frequencies study it swings along: it needs no gravity there."),
        ],
        "picture": "sim_point_mass_manual.png",
    },
    "Fission180_SimRigidConnector": {
        "summary": tr("Make faces, edges or corners move together as one stiff piece."),
        "what": (
            tr("Joins what you pick to an anchor point without modelling what is between them. "
            "Rigid Body keeps the picks in shape; Interpolation lets them bend and moves the "
            "anchor (a corner) by their average.")
        ),
        "steps": [
            tr("Click Rigid Body Connector (under CONSTRAINTS)."),
            tr("Click the Anchor Point: a corner, a round edge (its middle) or a face."),
            tr("Click the faces, edges or corners to join. Click OK."),
        ],
        "tips": [tr("It holds nothing in place: the model still needs a constraint.")],
        "picture": "sim_rigid_connector.png",
    },
    "Fission180_SimBoltConnector": {
        "summary": tr("Join parts with a bolt you did not model."),
        "what": (
            tr("A bolt from the hole's edge under its head to the edge (or face) under its nut, or "
            "to the round face of a threaded hole. With a preload it is tightened before the "
            "loads act. RESULTS > Reaction Force lists what each bolt carries.")
        ),
        "steps": [
            tr("Click Bolt Connector (under CONSTRAINTS)."),
            tr("Click the hole's edge under the head, then the edge on the nut's side."),
            tr("Set the Preload: an axial force, or the tightening torque. Click OK."),
        ],
        "tips": [
            tr("Give the parts a Separation contact (Contact Manager), so the joint can open."),
            tr("The bolt's diameter is the hole's until you type one."),
        ],
        "picture": "sim_bolt_connector.png",
    },
    "Fission180_SimRigidBodies": {
        "summary": tr("Choose the bodies that do not bend in an event study."),
        "what": (
            tr("A rigid body moves and turns but keeps its shape: a tool, a table, a part far stiffer than "
            "the others. It still touches them. It has no stress of its own, and the study solves faster.")
        ),
        "steps": [
            tr("Click Rigid Bodies (under CONSTRAINTS)."),
            tr("Click the bodies, or tick them in the list. Click OK."),
        ],
        "tips": [
            tr("A Fixed on any face of a rigid body holds the whole body."),
            tr("Only rigid bodies can be turned with Prescribed Rotation."),
        ],
        "picture": "sim_rigid_bodies.png",
    },
    "Fission180_SimPrescribedTranslation": {
        "summary": tr("Move a part by a distance, step by step."),
        "what": (
            tr("Drives faces, edges, corners or a whole body along X, Y and Z: how a snap fit is pushed in, "
            "or a tool is pressed on a part. An axis with 0 is held, an axis that is off is free. The "
            "results tell the force it takes at every step.")
        ),
        "steps": [
            tr("Click Prescribed Translation (under CONSTRAINTS)."),
            tr("Click what moves (a rigid body is taken whole)."),
            tr("Type how far it goes along each axis."),
            tr("To push it in and pull it out, choose Own table for the Multiplier Curve: "
            "0, 0; 1, 1; 2, 0. Click OK."),
        ],
        "tips": [
            tr("The study has as many steps as its longest curve."),
            tr("RESULTS > Step Curve > Force of Prescribed Translation 1 draws the push-in force."),
        ],
        "picture": "sim_prescribed_translation.png",
    },
    "Fission180_SimPrescribedRotation": {
        "summary": tr("Turn a rigid body by an angle, step by step."),
        "what": (
            tr("Drives a rigid body about an axis: X, Y or Z through its middle, an edge, or the axis of a "
            "round face. A value below 0 turns it the other way.")
        ),
        "steps": [
            tr("Make the body rigid first (Rigid Bodies)."),
            tr("Click Prescribed Rotation (under CONSTRAINTS) and click the body."),
            tr("Type the Angle and choose the Axis. Click OK."),
        ],
        "tips": [tr("The Multiplier Curve turns it there and back.")],
        "picture": "sim_prescribed_rotation.png",
    },
    "Fission180_SimLinearVelocity": {
        "summary": tr("Give bodies a speed at the start of an event."),
        "what": (
            tr("The bodies move at this speed when the event starts; nothing keeps it up afterwards. For "
            "Event Simulation: in the other studies nothing has a speed.")
        ),
        "steps": [
            tr("Click Initial Linear Velocity (under LOADS)."),
            tr("Click the bodies and type the speed along X, Y and Z. Click OK."),
        ],
        "tips": [tr("Another unit can be typed with the number: 4.4 m/s.")],
        "picture": "sim_linear_velocity.png",
    },
    "Fission180_SimAngularVelocity": {
        "summary": tr("Give bodies a turn at the start of an event."),
        "what": (
            tr("The bodies turn this fast when the event starts; nothing keeps it up afterwards. For Event "
            "Simulation: in the other studies nothing has a speed.")
        ),
        "steps": [
            tr("Click Initial Angular Velocity (under LOADS)."),
            tr("Click the bodies, type how fast they turn and choose the Axis. Click OK."),
        ],
        "tips": [tr("Another unit can be typed with the number: 3000 rpm.")],
        "picture": "sim_angular_velocity.png",
    },
    "Fission180_SimDropTest": {
        "summary": tr("See what a fall from a height does to a part."),
        "what": (
            tr("Works out how fast the parts hit the floor, puts a stiff floor under them and switches the "
            "gravity on. Only the hit is followed, not the fall. For Event Simulation.")
        ),
        "steps": [
            tr("Click Drop Test (under LOADS)."),
            tr("Type the Height. Click a body to use it as the floor, or let a plate be made. Click OK."),
            tr("Click Solve."),
        ],
        "tips": [
            tr("A hit is short: 1 ms is often enough for a small part."),
            tr("Click Drop Test again to change the height."),
        ],
        "picture": "sim_drop_test.png",
    },
    "Fission180_SimGravity": {
        "summary": tr("Switch the weight of the bodies on or off for this study."),
        "what": (
            tr("Adds the bodies' own weight as a load (off in a new study). Use it for heavy "
            "parts or where the weight matters next to the other loads. A tick in the menu "
            "shows when it is on.")
        ),
        "steps": [
            tr("Click Toggle Gravity On/Off."),
            tr("To change its direction or size, right-click Gravity in the browser > Edit "
            "Gravity."),
        ],
        "tips": [
            tr("Gravity needs a material with a density on every body."),
        ],
        "picture": "sim_gravity.png",
    },
    "Fission180_SimAutoContacts": {
        "summary": tr("Find the bodies that touch and choose how they act on each other."),
        "what": (
            tr("The solver must know which bodies touch. Automatic Contacts finds faces within "
            "the tolerance of each other and gives each pair the type chosen here: Bonded "
            "(glued, the usual choice), Separation (may open and slide), Sliding (slides, never "
            "opens), Rough (may open, never slides) or No Contact. The study does this by "
            "itself at solve time; this dialog shows the pairs first.")
        ),
        "steps": [
            tr("Click Automatic Contacts."),
            tr("Check the tolerance (how close faces must be) and the contact type."),
            tr("Click Generate and read the list of pairs with their gap and type."),
            "Click OK.",
        ],
        "tips": [
            tr("Contact Manager gives one pair a type of its own."),
            tr("Separation and Rough take longer to solve: the solver works in steps."),
        ],
        "picture": "sim_auto_contacts.png",
    },
    "Fission180_SimManualContacts": {
        "summary": tr("Click two bodies and choose how they act on each other."),
        "what": (
            tr("Gives one pair of bodies a contact type of its own: glued, free to slide, free to "
            "open, or none. The contact acts wherever the two bodies meet. Bodies with a gap "
            "between them can only be glued across it (Offset Bonded); any other type is refused, "
            "because it would do nothing.")
        ),
        "steps": [
            tr("Click Manual Contacts and choose the Contact Type."),
            tr("Click a face of the first body, then a face of the second."),
            tr("Click OK. Contact Manager lists the pair with the others."),
        ],
        "tips": [
            tr("Set a pair back to Automatic in Contact Manager."),
        ],
        "picture": "sim_manual_contacts.png",
    },
    "Fission180_SimContactManager": {
        "summary": tr("See every pair of touching bodies and change how each pair acts."),
        "what": (
            tr("Shows every contact of the study: the two bodies, their contact type and their "
            "gap. Pick another type for a pair (Automatic follows Automatic Contacts' choice). "
            "Separation also takes a friction coefficient (0 = no friction).")
        ),
        "steps": [
            tr("Click Contact Manager."),
            tr("Choose a type for a pair (and a friction for Separation)."),
            tr("Click OK (Cancel changes nothing)."),
        ],
        "tips": [
            tr("Bodies that should not touch? Check their gap with Automatic Contacts' tolerance."),
        ],
        "picture": "sim_contact_manager.png",
    },
    "Fission180_SimDOFView": {
        "summary": tr("Show arrows for the ways a part that is not held enough could still move."),
        "what": (
            tr("A part must be held so it cannot float away, or the solve fails. DOF View draws "
            "arrows on each body that can still slide or turn, and names them with how they "
            "can move. The arrows follow the setup until you switch it off.")
        ),
        "steps": [
            tr("Click DOF View (on)."),
            tr("Read the arrows: each is a way the part can still move."),
            tr("Add a Structural Constraint that stops it, then click DOF View again (off)."),
        ],
        "tips": [
            tr("No arrows means every body is held."),
        ],
        "picture": "sim_dof_view.png",
    },
    "Fission180_SimShowMesh": {
        "summary": tr("Show or hide the mesh made by Generate Mesh on the model."),
        "what": (
            tr("Switches the drawing of the study's mesh (the small elements the solver uses) on "
            "the model on and off. The mesh must have been made by Generate Mesh or a solve.")
        ),
        "steps": [
            tr("Click Generate Mesh first if there is no mesh yet."),
            tr("Click Show Mesh to switch the mesh lines on or off."),
        ],
        "tips": [],
        "picture": "sim_show_mesh.png",
    },
    "Fission180_SimSettings": {
        "summary": tr("Change the study's settings: mesh size, adaptive refinement, contacts."),
        "what": (
            tr("Opens Study Settings: General (rigid body modes, keeping the results in the "
            "file), Mesh (Average Element Size and quality), Adaptive Mesh Refinement (solve "
            "again with a finer mesh where it matters) and Contacts (the tolerance).")
        ),
        "steps": [
            tr("Click Settings."),
            tr("Pick a tab: General, Mesh, Adaptive Mesh Refinement or Contacts."),
            tr("Change the values (a smaller element size is more exact but slower)."),
            "Click OK.",
        ],
        "tips": [
            tr("Adaptive Mesh Refinement unlocks the Convergence Plot in RESULTS."),
        ],
        "picture": "sim_settings.png",
    },
    "Fission180_SimLocalMesh": {
        "summary": tr("Use smaller mesh elements on the faces or edges where the stress matters."),
        "what": (
            tr("A finer mesh gives more exact results but takes longer to solve. Local Mesh Control "
            "makes it finer only where you pick, such as a round corner or a hole, and keeps "
            "the rest of the part coarse. Green dots mark it on the model.")
        ),
        "steps": [
            tr("Click Local Mesh Control."),
            tr("Click the faces or edges (or tick Body Selection for whole bodies)."),
            tr("Move the slider toward Fine, or type a Length."),
            "Click OK.",
        ],
        "tips": [
            tr("Generate Mesh shows the result before you solve."),
        ],
        "picture": "sim_local_mesh.png",
    },
    "Fission180_SimPreserveRegion": {
        "summary": tr("Mark material that Shape Optimization must leave as it is."),
        "what": (
            tr("Shape Optimization takes away what a part does not need. Preserve Region keeps an area out of that: "
            "picked faces with some depth, or a box, cylinder or sphere about a hole, an edge or a corner. What is "
            "held or loaded stays by itself.")
        ),
        "steps": [
            tr("Click Preserve Region."),
            tr("Choose a shape: Faces, Box, Cylinder or Sphere."),
            tr("Click the faces, or the one hole, edge or corner it goes round."),
            tr("Type its size, or leave the fields empty to take it from the pick."),
            "Click OK.",
        ],
        "tips": [
            tr("Keep a ring round every bolt hole with Cylinder."),
        ],
        "picture": "sim_shape_preserve.png",
    },
    "Fission180_SimShapeSymmetry": {
        "summary": tr("Make the optimized shape the same on both sides of a middle plane."),
        "what": (
            tr("Choose one, two or three planes through the middle of the part. They are drawn on the part. The new "
            "shape then has the same material on both sides, also when the load is not even.")
        ),
        "steps": [
            tr("Click Symmetry."),
            tr("Tick the planes."),
            "Click OK.",
        ],
        "tips": [
            tr("Use it when the part may be mounted either way round."),
        ],
        "picture": "sim_shape_symmetry.png",
    },
    "Fission180_SimShapeCriteria": {
        "summary": tr("Say how light and how strong the optimized part shall be."),
        "what": (
            tr("The goal of a Shape Optimization study: the stiffest part at a weight you choose, or the lightest that is "
            "still strong enough. Also the thinnest rib, how fine the shape is worked out, and how it will be made.")
        ),
        "steps": [
            tr("Click Shape Criteria."),
            tr("Choose the goal and type the weight (percent or grams) or the safety factor."),
            tr("Choose how it will be made."),
            tr("Click OK, then Solve."),
        ],
        "tips": [
            tr("Start with Detail: Coarse. It is several times quicker than Medium."),
            tr("Too weak afterwards? The result offers a heavier part."),
        ],
        "picture": "sim_shape_criteria.png",
    },
    "Fission180_SimShapeCreate": {
        "summary": tr("Put the optimized shape into the design as a body."),
        "what": (
            tr("Makes a body of the shape a Shape Optimization study found, as one step in the timeline, and the Static "
            "Stress study that checks it. The original body is hidden, not changed.")
        ),
        "steps": [
            tr("Solve a Shape Optimization study."),
            tr("Click Create Body."),
            tr("Go on with the body in DESIGN, or export it to print."),
        ],
        "tips": [
            tr("Undo takes the body and its study away again."),
        ],
        "picture": "sim_shape_result.png",
    },
    "Fission180_SimShapeCreateMesh": {
        "summary": tr("Put the optimized shape into the design as a smooth mesh body."),
        "what": (
            tr("The same shape as Create Body, as the fine smooth surface the program worked out: right for a 3D "
            "printer. A mesh body has no flat faces to sketch on; use Create Body for that.")
        ),
        "steps": [
            tr("Solve a Shape Optimization study."),
            tr("Open the SHAPE OPTIMIZATION menu and click Create Mesh Body."),
            tr("Export it as 3MF or STL."),
        ],
        "tips": [
            tr("The original body is hidden, not changed."),
        ],
        "picture": "sim_shape_result.png",
    },
    "Fission180_SimAttributes": {
        "summary": tr("List every constraint and load of the study, with where it is and how big."),
        "what": (
            tr("Shows a table of the study's constraints and loads: their type, the faces they are "
            "on, their size and direction and their status (OK, lost its faces, suppressed). "
            "Use it to check the setup at a glance before solving.")
        ),
        "steps": [
            tr("Click Load Case Attributes."),
            tr("Read the table; a lost item must be edited in the browser and picked again."),
            tr("Click Close."),
        ],
        "tips": [],
        "picture": "sim_attributes.png",
    },
    "Fission180_SimPrecheck": {
        "summary": tr("Check the study before solving: what is missing or may be wrong."),
        "what": (
            tr("Looks at the study and lists what stops a solve or may give wrong results: no "
            "constraint, a body without material, a load that lost its faces. The button's "
            "light turns green (ready), yellow (warnings) or red (cannot solve).")
        ),
        "steps": [
            tr("Click Pre-check."),
            tr("Read the messages."),
            tr("Click Repair to go to the first thing to fix, or Solve when it is ready."),
        ],
        "tips": [
            tr("Hover the Pre-check button to see its last result."),
        ],
        "picture": "sim_precheck.png",
    },
    "Fission180_SimSolve": {
        "summary": tr("Solve the study on this computer and show the results."),
        "what": (
            tr("Meshes the part and runs the solver (CalculiX) on this computer; the window "
            "shows each stage and the time taken, and Cancel stops it. When it ends the "
            "RESULTS tab opens with the safety factor. A big part with a fine mesh can take "
            "minutes.")
        ),
        "steps": [
            tr("Click Solve."),
            tr("Tick the studies to solve (a red one says what to fix, with Repair)."),
            tr("Click Solve N Studies and wait for the stages to finish."),
            tr("The results open by themselves."),
        ],
        "tips": [
            tr("You can keep working in DESIGN while it solves."),
            tr("Results go out of date when the design changes: solve again."),
        ],
        "picture": "sim_solve.png",
    },
    "Fission180_SimSolveConfigurations": {
        "summary": tr("Solve the study for every configuration: which size is strong enough?"),
        "what": (
            tr("For a design with configurations (sizes or variants in a table). Solves the study "
            "for each one you tick and shows them in one table: mass, safety factor, largest "
            "stress and movement (or the frequency, load factor or temperature, by the study's "
            "type), and says which ones are good enough and which of those is the lightest.")
        ),
        "steps": [
            tr("Make the configurations first: DESIGN > SOLID > CONFIGURE."),
            tr("Set the study up and click Solve Configurations."),
            tr("Type what the part must reach, for example a safety factor of 2."),
            tr("Tick the configurations and click Solve N Configurations."),
            tr("Select a row and click Show to see its coloured results."),
        ],
        "tips": [
            tr("Your design stays on the configuration it shows, and there is nothing to undo."),
            tr("A size that cannot be built or solved keeps its row and says why."),
            tr("The table is saved with the design; a row that is no longer true says Out of date."),
        ],
        "picture": "sim_solve_configurations.png",
    },
    "Fission180_SimGenerateMesh": {
        "summary": tr("Make the mesh now and show it on the model, before solving."),
        "what": (
            tr("Splits the part into the small elements the solver uses and draws them, so you "
            "can check the mesh is fine enough at holes and corners. The node and element "
            "counts show in the browser. A solve makes the mesh by itself otherwise.")
        ),
        "steps": [
            tr("Click Generate Mesh."),
            tr("Look at the mesh on the model; DISPLAY > Show Mesh hides it."),
            tr("Too coarse? Use Settings or Local Mesh Control and generate again."),
        ],
        "tips": [],
        "picture": "sim_generate_mesh.png",
    },
    "Fission180_SimJobStatus": {
        "summary": tr("See the solve running now, and this session's earlier solves and meshes."),
        "what": (
            tr("Shows the progress of a running solve with its stages and a Cancel button, and "
            "lists the solves and meshes made in this session with how they ended.")
        ),
        "steps": [
            tr("Click Job Status."),
            tr("Double-click a solved study to see its results."),
            tr("Click Close."),
        ],
        "tips": [],
        "picture": "sim_job_status.png",
    },
    # ------------------------------------------------------------------ RESULTS
    "Fission180_SimResultsAnimate": {
        "summary": tr("Play the part bending from its unloaded shape to its loaded one."),
        "what": (
            tr("Shows a bar at the bottom of the view that plays the bend over and over, to see "
            "how the part moves under the load. Set the speed, the number of steps and the "
            "loop; Save writes an animated GIF or WebP.")
        ),
        "steps": [
            tr("Click Animate: the bar appears and the part moves."),
            tr("Change the speed or Play Once / Loop / Mirror Loop."),
            tr("Click Save... to keep it as a picture file, or Close."),
        ],
        "tips": [
            tr("Click Animate again to stop."),
        ],
        "picture": "simr_animate.png",
    },
    "Fission180_SimResultsDetails": {
        "summary": tr("What the results mean: the lowest safety factor against your target."),
        "what": (
            tr("Explains the result in a sentence: whether the lowest safety factor is below, "
            "within or above your Lower and Upper targets (3 and 6 at first), with advice. "
            "It also lists per body the material, the highest stress and the largest "
            "movement.")
        ),
        "steps": [
            tr("Click Results Details (or the i button in the legend)."),
            tr("Read the sentence and the table."),
            tr("Change the targets or tick Show the target bands on the model."),
            tr("Click Close."),
        ],
        "tips": [
            tr("A safety factor below 1 means the part would yield."),
        ],
        "picture": "simr_details.png",
    },
    "Fission180_SimResultsConvergence": {
        "summary": tr("See how the result settled as adaptive refinement made the mesh finer."),
        "what": (
            tr("For a study solved with Adaptive Mesh Refinement, a chart and a table show the "
            "watched result at each solve and how much it changed. If it settled within the "
            "tolerance, the mesh was fine enough. Greyed for other studies.")
        ),
        "steps": [
            tr("Switch on Adaptive Mesh Refinement in Settings and solve."),
            tr("Click Convergence Plot."),
            tr("Read the sentence: converged, or allow more refinements; click Close."),
        ],
        "tips": [],
        "picture": "simr_convergence.png",
    },
    "Fission180_SimResultsRange": {
        "summary": tr("Set the values the legend's colours run between."),
        "what": (
            tr("Narrows the colour scale to the values you care about, so small differences show. "
            "Values beyond the range take the end colours, or grey (the legend's menu). It is "
            "not offered for the safety factor.")
        ),
        "steps": [
            tr("Pick a result other than Safety Factor in the legend."),
            tr("Click Legend Min/Max."),
            tr("Type Min and Max (in the legend's unit); Reset goes back; click OK."),
        ],
        "tips": [
            tr("You can also drag the two ends of the colour bar."),
        ],
        "picture": "simr_range.png",
    },
    "Fission180_SimResultsCompare": {
        "summary": tr("Show two to four studies side by side on one colour scale."),
        "what": (
            tr("Splits the view into panes, one study in each, turning together, so you can "
            "compare designs, materials or loads. One colour scale for all: the same colour is "
            "the same value.")
        ),
        "steps": [
            tr("Click Compare."),
            tr("Tick two to four studies that have results."),
            tr("Click Compare; turn or zoom any pane, the others follow."),
            tr("Click Finish Compare (or Compare again) to end."),
        ],
        "tips": [],
        "picture": "simr_compare.png",
    },
    "Fission180_SimResultsReport": {
        "summary": tr("Write the study's setup, results and pictures to an HTML report."),
        "what": (
            tr("Makes a web page report: the cover, materials, constraints, loads, mesh, the "
            "results with pictures and the reaction forces. One report can cover several "
            "studies. Preview opens it in the web browser without saving.")
        ),
        "steps": [
            tr("Click Report."),
            tr("Fill in the title, author and the other General fields."),
            tr("Tick the studies to include and pick the file."),
            tr("Click Preview to look, then Save or Save and Open."),
        ],
        "tips": [],
        "picture": "simr_report.png",
    },
    "Fission180_SimResultsUndeformed": {
        "summary": tr("Show the results on the part's unloaded shape."),
        "what": (
            tr("Draws the colours on the part as it is without the loads, so its shape is not "
            "bent. One of the DEFORMATION choices; the ticked one is shown.")
        ),
        "steps": [
            tr("Open DEFORMATION and click Undeformed."),
            tr("Pick Adjusted again to see the bend."),
        ],
        "tips": [],
        "picture": "simr_undeformed.png",
    },
    "Fission180_SimResultsActual": {
        "summary": tr("Show the bend of the part at its true size."),
        "what": (
            tr("Draws the part bent by exactly as much as the solve found. Real bends are often "
            "too small to see; Adjusted makes them visible.")
        ),
        "steps": [
            tr("Open DEFORMATION and click Actual."),
            tr("Read the true movement in the legend (Displacement)."),
        ],
        "tips": [],
        "picture": "simr_actual.png",
    },
    "Fission180_SimResultsAdjustedHalf": {
        "summary": tr("Exaggerate the bend half as much as Adjusted."),
        "what": (
            tr("Draws the bend enlarged, at half of the Adjusted scale, when Adjusted looks too "
            "strong. The colours and values do not change, only the drawn shape.")
        ),
        "steps": [
            tr("Open DEFORMATION and click Adjusted x 0.5."),
            tr("Compare with Adjusted to see where it bends."),
        ],
        "tips": [],
        "picture": "simr_adjusted_half.png",
    },
    "Fission180_SimResultsAdjusted": {
        "summary": tr("Exaggerate the bend so it is easy to see (the default)."),
        "what": (
            tr("Draws the bend enlarged so the largest movement is 5 % of the model's size, "
            "whatever the true size. It shows how the part bends; the values in the legend "
            "stay the true ones.")
        ),
        "steps": [
            tr("Open DEFORMATION and click Adjusted."),
            tr("Read the scale used at the bottom of Results Details."),
        ],
        "tips": [],
        "picture": "simr_adjusted.png",
    },
    "Fission180_SimResultsAdjusted2": {
        "summary": tr("Exaggerate the bend twice as much as Adjusted."),
        "what": (
            tr("Draws the bend at twice the Adjusted scale, to make a small movement plain. The "
            "colours and values do not change, only the drawn shape.")
        ),
        "steps": [
            tr("Open DEFORMATION and click Adjusted x 2."),
            tr("Pick Adjusted again for the usual view."),
        ],
        "tips": [],
        "picture": "simr_adjusted_2.png",
    },
    "Fission180_SimResultsAdjusted5": {
        "summary": tr("Exaggerate the bend five times as much as Adjusted."),
        "what": (
            tr("Draws the bend at five times the Adjusted scale, for a part that hardly moves. "
            "The colours and values do not change, only the drawn shape.")
        ),
        "steps": [
            tr("Open DEFORMATION and click Adjusted x 5."),
            tr("Pick Adjusted again for the usual view."),
        ],
        "tips": [],
        "picture": "simr_adjusted_5.png",
    },
    "Fission180_SimResultsMesh": {
        "summary": tr("Show the mesh's element edges on the result."),
        "what": (
            tr("Draws the edges of the mesh elements over the coloured result, to check that "
            "the mesh is fine enough where the stress changes fast.")
        ),
        "steps": [
            tr("Click Show Mesh (on)."),
            tr("Click it again to hide the lines."),
        ],
        "tips": [
            tr("Too coarse at a hot spot? SETUP > Local Mesh Control, then solve again."),
        ],
        "picture": "simr_show_mesh.png",
    },
    "Fission180_SimResultsWire": {
        "summary": tr("Draw the result as lines, to see through the part."),
        "what": (
            tr("The faces go and the edges of the mesh stay, in the result's colours: the far "
            "side and the holes inside show too.")
        ),
        "steps": [
            tr("Click Wireframe (on)."),
            tr("Click it again for the solid result."),
        ],
        "tips": [tr("For the values inside the part, use Slice Plane or Point Probes.")],
        "picture": "simr_wireframe.png",
    },
    "Fission180_SimResultsGhost": {
        "summary": tr("Show the part's unloaded shape, see-through, around the bent result."),
        "what": (
            tr("Draws the part as it is without loads as a see-through ghost, so you can see how "
            "far and which way the loaded part moved.")
        ),
        "steps": [
            tr("Click Undeformed Model (on)."),
            tr("Click it again to hide the ghost."),
        ],
        "tips": [],
        "picture": "simr_ghost.png",
    },
    "Fission180_SimResultsLoads": {
        "summary": tr("Show the loads and constraints on the result."),
        "what": (
            tr("Draws the setup's arrows, cones and pins over the result, to read the colours "
            "against where the part is held and pushed. Off at first.")
        ),
        "steps": [
            tr("Click Loads and Constraints (on)."),
            tr("Click it again to hide them."),
        ],
        "tips": [],
        "picture": "simr_loads.png",
    },
    "Fission180_SimResultsProbes": {
        "summary": tr("Click on the result to read its value there."),
        "what": (
            tr("Shows the value under the mouse as it moves over the part; a click leaves a tag "
            "with that value. Place as many as you like. They read the result chosen in the "
            "legend.")
        ),
        "steps": [
            tr("Click Surface Probes."),
            tr("Move over the part to read values; click to place a tag."),
            tr("Remove deletes the chosen tag, Clear All every tag; Close keeps them."),
        ],
        "tips": [
            tr("For values inside the part, use Point Probes."),
        ],
        "picture": "simr_probes.png",
    },
    "Fission180_SimResultsMinMax": {
        "summary": tr("Show tags at the places of the lowest and the highest value."),
        "what": (
            tr("Marks where the result shown is lowest and highest, with their values. On by "
            "default; switch it off for a clean picture.")
        ),
        "steps": [
            tr("Click Show Min/Max to switch the tags on or off."),
            tr("Pick another result in the legend: the tags follow it."),
        ],
        "tips": [],
        "picture": "simr_minmax.png",
    },
    "Fission180_SimResultsReactions": {
        "summary": tr("See the force each constraint takes to hold the part."),
        "what": (
            tr("Lists for each constraint the force it holds the part with (X, Y, Z and total) "
            "and tags it on the model. The total should balance the loads; use it to size "
            "bolts or supports.")
        ),
        "steps": [
            tr("Click Reaction Force."),
            tr("Read the table and the tags on the model."),
            tr("Click Close."),
        ],
        "tips": [],
        "picture": "simr_reactions.png",
    },
    "Fission180_SimResultsSlice": {
        "summary": tr("Cut the result with a plane to see the values inside the part."),
        "what": (
            tr("Slices the result along a plane across X, Y or Z, a construction plane, or "
            "parallel to a face you click. Cut the result away shows the values on the cut "
            "face; Slice alone draws only the cut, the rest see-through.")
        ),
        "steps": [
            tr("Click Slice Plane."),
            tr("Pick the direction, or click a face of the result."),
            tr("Drag the arrow, the slider or type the position; Flip turns it."),
            tr("Click OK to keep it, or Remove Slice."),
        ],
        "tips": [
            tr("Tick Mesh lines on the cut to see the elements inside."),
        ],
        "picture": "simr_slice.png",
    },
    "Fission180_SimResultsPointProbes": {
        "summary": tr("Read the result at points inside the part."),
        "what": (
            tr("Places probes that can sit inside the part: click the result, a slice's cut face or "
            "an iso-surface, then move a probe with its three arrows or by typing X, Y, Z. A "
            "table lists every probe with its value.")
        ),
        "steps": [
            tr("Click Point Probes."),
            tr("Click on the result (or a slice) to place a probe."),
            tr("Drag its arrows or type X, Y, Z in the table to move it."),
            tr("Remove or Clear All; Close keeps them."),
        ],
        "tips": [],
        "picture": "simr_point_probes.png",
    },
    "Fission180_SimResultsIso": {
        "summary": tr("Show the surface inside the part where the result has one value."),
        "what": (
            tr("Draws, inside the see-through part, the surface where the shown result equals "
            "a value, like a contour line in 3D. Use it to see how far a high stress reaches "
            "into the part.")
        ),
        "steps": [
            tr("Click Iso-surface."),
            tr("Move the slider or type the value (in the legend's unit)."),
            tr("Click OK to keep it, or Remove Iso-surface."),
        ],
        "tips": [],
        "picture": "simr_iso.png",
    },
    "Fission180_SimResultsHeatCurve": {
        "summary": tr("Draw the temperature of picked points over the time."),
        "what": (
            tr("For a Thermal study solved with Heat over Time (Study Settings): every point you click "
            "gets a line from the start to the end, over a grey area from the part's coldest to its "
            "hottest place. Type a temperature to read when each point, and the whole part, "
            "reaches it.")
        ),
        "steps": [
            tr("Click Heat Curve."),
            tr("Click on the part, as many points as you like."),
            tr("Type a temperature beside When does it reach."),
            tr("Move the mouse over the chart to read every line at one time. Close keeps the points."),
        ],
        "tips": [
            tr("Points inside the part made with Point Probes are drawn too."),
        ],
        "picture": "simr_heat_curve.png",
    },
    "Fission180_SimResultsShakeCurve": {
        "summary": tr("Draw how far picked points swing at every frequency."),
        "what": (
            tr("For a Modal Frequencies study solved with Shake at a Frequency (Study Settings): every "
            "point you click gets a line over the frequency. The peaks are the part's own "
            "vibrations. Type a frequency to read how far each point, and the whole part, swings "
            "there, without solving again.")
        ),
        "steps": [
            tr("Click Shake Curve."),
            tr("Click on the part, as many points as you like."),
            tr("Type a frequency beside How far at."),
            tr("Move the mouse over the chart to read every line at one frequency."),
        ],
        "tips": [
            tr("The upright scale goes in steps of ten: a peak is often a hundred times as high as the "
            "rest."),
        ],
        "picture": "simr_shake_curve.png",
    },
    "Fission180_SimResultsStepCurve": {
        "summary": tr("Draw a result, or the force that holds the part, over the steps."),
        "what": (
            tr("For a study that is solved step by step, such as Nonlinear Static Stress: every point you "
            "click gets a line from the first step to the last, for the result chosen in the legend. "
            "The grey area goes from the part's lowest to its highest value. Or choose a constraint "
            "to see how the force that holds it changes.")
        ),
        "steps": [
            tr("Click Step Curve."),
            tr("Click on the part, as many points as you like."),
            tr("Choose another result in the legend, or a constraint in the list at the top."),
            tr("Move the mouse over the chart to read every line at one step. Close keeps the points."),
        ],
        "tips": [
            tr("A line that goes flat while the load still grows often means that the part yields there."),
        ],
        "picture": "simr_step_curve.png",
    },
    "Fission180_SimResultsSolverData": {
        "summary": tr("See how the study was solved: time taken, mesh size and quality, messages."),
        "what": (
            tr("Lists when the study was solved, how long each stage took, the mesh's nodes, "
            "elements and quality, and the solver's messages. Useful when a result looks "
            "wrong or a solve is slow.")
        ),
        "steps": [
            tr("Click Solver Data."),
            tr("Read the rows; Copy puts them on the clipboard as text."),
            tr("Click Close."),
        ],
        "tips": [],
        "picture": "simr_solver_data.png",
    },
    "Fission180_SimResultsFinish": {
        "summary": tr("Leave the results and go back to the study's setup."),
        "what": (
            tr("Closes the RESULTS tab: the SETUP tab and the model show again. The results are "
            "kept; double-click Results in the browser to see them again.")
        ),
        "steps": [
            tr("Click Finish Results."),
            tr("Change the setup and Solve again, or switch back to DESIGN."),
        ],
        "tips": [],
        "picture": "simr_finish.png",
    },
}
