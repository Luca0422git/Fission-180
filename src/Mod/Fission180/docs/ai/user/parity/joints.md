<!-- A copy of docs/fission180/parity/joints.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Assemble > Joints (outline 7.10; plan.md "Next" item 3)

Implemented in `src/Mod/Fission180/fission180/`: `joints_core.py` (pure maths, unit tested),
`joints.py` (the document side, no Qt: joints, grounds, rigid groups, joint origins,
positions, the solver check, the delete / component watch), `joints_ui.py` (the dialogs,
the snap hover, the animation, the commands), plus the browser (`browser_core.py`,
`browser_ui.py`), the timeline kinds (`timeline_core.py`), the ribbon (`ribbon_config.py`),
the J key (`config.py`) and the icons (`tools/fission180/make_icons.py`).
Wave 4 (branch `sf/joints-2`) added `motion_core.py` (pure maths of dragging, motion links,
contact and motion studies, unit tested), `joints_drag.py` (Component Drag in the canvas,
reached through `selection_ui`'s view filter) and `joints_motion_ui.py` (Motion Link, Contact
Sets, Motion Study, the SELECT menu's Component Drag tick), the position modes (Between Two
Faces, Two Edge Intersection) in the Joint, As-built Joint and Joint Origin dialogs, nested
components that move on their own, and joints that need no ground.
Tests: `Fission180Tests/unit/test_joints_core.py` (28 tests), `test_motion_core.py` (31 tests)
and ten GUI scenarios with real clicks (see **Tests** at the end).

Status: **built and tested with real clicks, not yet signed off by Luca.** Everything marked
**(assumed)** is a guess at a Fusion detail no source settled; everything marked
**(Fission 180)** is a deliberate difference, explained.

## Sources (read before building; nothing copied from them but the behaviour)

Autodesk's own help and learning pages (reached through search-result excerpts: the help site
itself is not reachable from the build sandbox), forum answers by Autodesk staff, and one
third-party guide:

1. Autodesk Fusion help, *Create a joint* (ASM-CREATE-JOINT): the Position tab's Mode
   (Simple = "Select a Snap point to place the joint origin"; Between Two Faces = "Select
   Plane 1 and Plane 2 to center the joint origin between them, then select a Snap point";
   Two Edge Intersection), Angle ("Drag the rotation manipulator handle or enter an exact
   angle"), Offset X/Y/Z ("Drag the move manipulator handle or enter an exact distance"),
   Flip ("Click to flip Component 1 over the Joint Origin"); the Motion tab: Type, a Rotate
   axis for Revolute, a Slide axis for Slider, both for Cylindrical / Pin-Slot, Pitch and Yaw
   axes for Ball ("a gimbal with three nested rotations").
2. Autodesk Fusion help, *Create an as-built joint* (ASM-CREATE-AS-BUILT-JOINT): components
   stay where they are; for any type but Rigid a Position (Simple / Between Two Faces / Two
   Edge Intersection); Maximum ("Specify the maximum limit on the range of motion"), Rest
   ("Specify the resting position for components within the range of motion"), Preview Motion.
3. Autodesk Fusion help, *Create a joint origin* (ASM-CREATE-JOINT-ORIGIN) and Autodesk's
   assemblies course: Simple mode "Select a Snap point"; on a face the snap icons mark
   "endpoints, edge or arc midpoints, the face centroid, and arc centers".
4. Autodesk Fusion help, *Ground and unground components* (ASM-GROUND-TO-PARENT-COMMAND):
   right-click the component in the Browser; Ground To Parent / Unground From Parent; a
   grounded component is "marked with an anchor icon" (Autodesk blog); grounding "prevents
   that component from moving and provides a stable reference point".
5. Autodesk Fusion help, *Create a rigid group of components* (ASM-CREATE-RIGID-GROUP): pick
   two or more components in the canvas or Browser, "Include Child Components", OK; "the group
   is locked in place and appears as a feature in the Timeline"; right-click the feature >
   Edit Rigid Group to add or remove components.
6. Autodesk Fusion help, *Capture or revert position of components* (ASM-CAPTURE-POSITION) and
   the blog *How To Use Capture or Revert*: after a component is moved the POSITION panel
   appears in the toolbar; Capture Position records the moved components' positions "stored on
   the timeline as a featured position"; Revert returns them "to their most recently captured
   position", no dialog; a command that depends on positions (Joint Origin, Joint) asks
   whether to capture or revert first.
7. Autodesk Learn, *Create realistic motion in assemblies* and *Define joints for component
   relationships*: right-click a joint in the Joints folder: Drive Joints ("giving it a very
   specific position"), Edit Joint, Edit Motion Limits (Minimum, Maximum, Rest; "Flags show on
   the canvas"; limits "only affect the specified joint"), Lock Motion, Suppress, Animate
   Joint ("the movement of the joint only"), Animate Joint Relationships; "Drag the gear to
   preview its circular motion".
8. Autodesk blog *Joints vs. Mates, and Moving Things Around in Autodesk Fusion* and an
   Autodesk engineering director on the forum (*rigid joint discrepancy in maintaining spatial
   relationships*): "The entire difference between Joint and As-Built Joint is that the latter
   does not require you to select geometry"; an as-built joint cannot follow later geometry
   changes.
9. Autodesk blog *Joints and constraints in Autodesk Fusion* and the Noble Desktop guide
   *Understanding Joints in Fusion 360*: the seven types and their degrees of freedom; "hit
   Animate to continue the animation"; Fusion animates the two parts after the second pick;
   Esc stops an animation.
10. Fusion API reference: `JointTypes` (Rigid 0, Revolute 1, Slider 2, Cylindrical 3,
    PinSlot 4, Planar 5, Ball 6), `JointLimits` (isMinimumValueEnabled / isMaximumValueEnabled
    / isRestValueEnabled), `RigidGroups.add(occurrences, includeChildren)`.

Wave 4 (drag, motion, positions; read 2026-10-14 through search excerpts, the Autodesk sites
themselves were not reachable from the sandbox):

11. Autodesk blog *How to Select Multiple Components in Fusion 360* and Autodesk Community
    threads *Accidentally moving objects without selecting move*, *Turn off dragable
    components*, *Moving Bodies/Components by Mouse*: "Component Drag" is a tick in the Select
    menu; "click-and-drag over an object is intended as component drag so that joint-based
    mechanisms can be tested by dragging" (an Autodesk engineering director), which is why a
    window selection cannot start on a component; with the timeline (parametric design) a
    drag moves components, in a direct design the Select menu's Component Drag must be on;
    "dragging only works on components, not bodies".
12. Noble Desktop, *Applying Joints and As-Built Joints*: a grounded part "cannot move,
    whether it is acted upon by a joint or a click and drag".
13. Autodesk Fusion help *Capture or revert position of components* (ASM-CAPTURE-POSITION),
    Autodesk Community *Capturing position* (Autodesk support: "Fusion 360 is just warning
    you that it will create a snapshot if you select Continue or revert to the original
    position if you select Revert") and the Autodesk blog *How To Use Capture or Revert*:
    after components moved, a command that depends on their position (Joint Origin) shows a
    message that components moved and asks to capture or revert; capture and revert act on
    all moved components together.
14. Autodesk Fusion help *Create a joint*, *Create an as-built joint*, *Create a joint
    origin* (ASM-CREATE-JOINT, -AS-BUILT-JOINT, -JOINT-ORIGIN): Between Two Faces "Select
    Plane 1 and Plane 2 to center the joint origin between them, then select a Snap point";
    Two Edge Intersection "Select Edge 1 and a non-parallel Edge 2 to locate the joint
    origin at the extended intersection".
15. Autodesk blog *Quick tip: Adding joints between two faces*: works with every joint
    type; for faces at an angle "Fusion 360 will find a midplane between the two angled
    faces"; Autodesk Community *Can't select specific faces with Joint "between two faces"*:
    two faces in one plane give nothing between them. Autodesk blog *2 Ways To Upgrade Your
    Autodesk Fusion Models*: Two Edge Intersection is for where (curved) edges would meet.
16. Autodesk Learn *Create realistic motion in assemblies* / *Mechanical assemblies
    fundamentals*: ASSEMBLE > Motion Link, "prompted to select the joints"; a slider gets a
    distance and a revolute an angle ("0.394 in" of slide per "360 deg"); gears by angles
    (720 / 360); "a Motion Link image is added to the timeline and to the Joints folder in
    the browser". Autodesk Community (Jeff Strater, Autodesk): the Reverse check box shows
    once the second joint is picked and only sets how the two joints move relative to each
    other. Fusion API `MotionLinkInput.isReversed` (default False).
17. Autodesk Fusion help *Create contact sets* (ASM-NEW-CONTACT-SET) and Autodesk Learn:
    ASSEMBLE > Enable Contact Sets; New Contact Set: two or more components; "contact sets
    enable the assembly to move freely until selected components come in contact"; a
    Contacts folder in the browser; a set can be suppressed; Autodesk Community: once on,
    moving joints stops bodies passing through each other.
18. Autodesk Learn *Joints and motion studies* / *Create realistic motion in assemblies* and
    Autodesk Community threads on motion studies: ASSEMBLE > Motion Study, pick joints; a
    value at step 0, another at step 100 (720 deg = two turns); Play / Restart, a Speed
    slider, Mode Loop (plays until paused); "a motion study folder is created at the top of
    the browser"; motion studies take all related joints (links) into account.

## What Fusion does (the behaviour copied)

### Joint (J; ASSEMBLE > Joint)

1. The dialog opens with the Component 1 snap box waiting (blue). Hover a component: snap
   points light up on the element under the mouse: a face's centre, its corners, the midpoints
   of its straight edges and the centres of its round edges; an edge's ends, middle and (for
   an arc) centre; a corner itself. The nearest snap is highlighted and a small triad shows
   where the joint origin would be and how it points (Z along the face normal / edge / axis).
2. Click: component 1's joint origin is set; the triad stays. The Component 2 box waits.
3. Click a snap on **another** component: component 1 moves so that its joint origin sits on
   component 2's (faces mate: the two Z axes point against each other), then the motion is
   previewed: the joint animates through its freedom and comes back.
4. Position tab: Mode (Simple; Between Two Faces and Two Edge Intersection), Offset X / Y / Z
   (along component 2's joint origin axes), Angle (about its Z), Flip (component 1 turned over
   the joint origin). Offsets and Angle take a parameter or formula and follow it later
   (Fission 180 since 2026-12-18, `joints.OFFSET_FORMULAS`; the dialog lists the formulas; a
   parameter change puts the part where the offsets now take it, as an edit does; Joint
   Origin's offsets the same). Motion tab: Type (Rigid, Revolute, Slider, Cylindrical, Pin-Slot, Planar,
   Ball) with the axis choices of (1), Animate, and the motion limits (Minimum / Maximum /
   Rest). OK / Enter keeps it, Cancel / Esc puts component 1 back.
5. The joint appears in the browser's **Joints** folder and as a step in the timeline;
   double-click (Edit Joint) reopens the dialog. Right-click: Edit Joint, Edit Joint Limits,
   Drive Joints, Animate Joint, Suppress, Delete.
6. Picking a new Type plays the new motion once (the same preview as after the second
   pick); the Animate button plays it until it is pressed again.
7. A pick can be cleared (the box's clear button): the component that moved goes back and
   the box waits again **(Fission 180: the whole dialog's change is taken back and a fresh undo
   step starts, so a ground the joint added goes too)**.
8. A joint origin made with Joint Origin can be picked in the 3D view or on its browser row
   (the snap is the joint origin itself).

### A part under a joint changes size

The joint keeps its value: the free component goes along with the joint origin, at the same angle
and slide (`joints.follow_geometry`, run after every rebuild before the solver; closed loops are the
solver's). Each side also keeps the X direction, and a round edge's Z, it was made with
(`joints._keep_stand`): a plate made longer than it is wide does not turn its jointed part. Since
2026-12-21; `Fission180Tests/headless/assembly_hunt_check.py`.

### As-Built Joint (ASSEMBLE > As-built Joint)

Pick two components (click anywhere on each, or in the browser), choose the Type; for any type
but Rigid pick a Position (a snap point: the axis / origin of the motion). Nothing moves. The
joint does not follow later geometry changes of the picked position's part (as-built = "where
they are now").

### Joint Origin (ASSEMBLE > Joint Origin)

One snap pick with the same hover, plus Offset X / Y / Z, Angle, Flip: a joint origin (a small
triad) stored in the component, listed in the browser (Fusion: a Joint Origins folder in the
component) and in the timeline. It can be clicked as a snap by Joint and As-Built Joint.

### Ground / Unground

Right-click a component (browser): Ground; it cannot move (not by a joint, not by a drag);
the row shows an anchor. Unground frees it. Fusion needs no grounded component for a joint to
work, and neither does Fission 180 since wave 4: FreeCAD's solver needs one fixed part, so while
it solves Fission 180 holds each group of jointed parts that nothing grounds by one of its parts
(component 2 of its oldest joint, the part the first joint put the other onto) with a hidden
helper that is pointed at nothing again right after (`joints.free_anchors`,
`_hold_free_groups`). Nothing is grounded in the design, nothing shows in the browser.

### Pin / Unpin

Autodesk (blog *Introducing Ground to Parent*): the old Ground is Pin since 2024; Ground to Parent
ties a component to the one it is in, Pin "fixes the component in place in the design itself".
Here: right-click a component > Pin (or Command Search "Pin"). A nested component that is grounded
to its parent goes along when the parent is dragged; one that is pinned does not, so the components
around it are held too, and say which one is pinned (`joints.pin`, the reasons on the Ground:
`Fission180Holds`). The rows of pinned components have a drawing pin. The AI: `ground` with `pin`.

### Save Copy As of a component

The joints between its parts go along with their limits, lock, motion links and rigid groups
(`joints_copy.py`); those to something outside it stay behind and are named.

### Rigid Group

Pick two or more components, Include Child Components, OK: a Rigid Group step; the components
keep their relative places (as-built) and move as one. Edit Rigid Group (double-click) adds or
removes members. Suppress / Delete free them.

### Joint limits (Edit Joint Limits; also in the Joint dialog's Motion tab)

Minimum, Maximum, Rest, each with a check box and a value (an angle for Revolute, a distance
for Slider, both for Cylindrical); each takes a parameter or formula and follows it later
(Fission 180 since 2026-12-18; a joint outside limits a parameter moved goes to the nearest
one: **Guess**). The motion stops at the limits (Drive Joints and Animate
stay inside them); Rest is where the component is put when the dialog closes with OK
**(assumed: Fusion's component returns to its rest after a drag)**; a Rest outside the
limits is refused with a message. A limit switched on starts at the joint's value now, so
switching it on moves nothing; a joint standing outside new limits goes to the nearest one.
Changing only limits never re-places the component (it stays where it was driven).
Fusion also lets you set a limit by dragging in the canvas: the limit being edited takes
the position the joint is dragged to, and flags show where the limits are (source 7, "Flags
show on the canvas").
**(Fission 180)** Edit Joint Limits opens the joint's own dialog on its Motion tab (an
as-built joint's one page) instead of Fusion's separate small dialog.

**Dragging to set a limit** (0.1.0-beta.2.2, Luca: "I should be able to drag it where i want
it to max and min. simple as that"). While a joint dialog shows its limits (the Joint
dialog's Motion tab, Edit Joint Limits, As-Built Joint), a handle stands on the joint's
motion: the angle disc round the joint's axis for Revolute and Cylindrical, a blue arrow along
the slide for Slider. Dragging the handle, or the moving part itself, drives the joint live.
Of the two ways the brief offered, Fission 180 takes the one closest to Fusion: **the row whose
box is the current one follows the drag** (ticking Minimum, Maximum or Rest, or clicking into
its value, makes it the current row); there is no "use position" button. With no current row
the drag only moves the part and stops at the limits. A faint amber ghost of the moving part
(and what hangs on it; hidden bodies left out) stands at Minimum and at Maximum while they are on (Fission 180's stand-in
for Fusion's flags). It all happens in the dialog's own undo step: OK is one step, Cancel puts
the part and the limits back. FreeCAD's selection also sees the press on the handle or the part
as a click; the dialog ignores it (it is not a new pick).

### Drive Joints

(Not a timeline step, in Fusion either: a drive moves the components; Capture Position keeps
the place. Its value is taken once.)

Pick a joint (browser row, timeline step or a jointed component); a value box (Rotation in
degrees, Distance in mm; Cylindrical has both) with a slider over the joint's range; the
components follow live; Animate plays through the range and back; OK keeps the position (the
POSITION panel then offers Capture Position / Revert), Cancel puts everything back.
**(Fission 180)** A value typed past a limit stops at it, and the dialog says which limit
stopped it ("120 degrees is past the joint's Maximum limit (45 degrees)"); the AI's drive_joint
answers the same sentence (`joints.past_limits`). With no limits a joint turns on and keeps its
whole turns (720 degrees is two turns on: a gear linked to it follows), in the dialog and the AI.

### Capture Position / Revert

After components were moved (Drive Joints), Fusion shows a POSITION panel: Capture Position
records the new positions as a step in the timeline ("Position N"; made with a component
active, it is that component's step, like every feature: before 2026-12-18 it went to the
design's timeline only, so the active component's showed nothing after the click); Revert returns the
components to the last captured position (or, without one, to where the joints had put them).
A command that depends on positions (Joint, As-built Joint, Joint Origin, Rigid Group, Tangent Relationship, Duplicate With Joints; since
2026-12-22 also Create Sketch, every CONSTRUCT command, Combine and Split Body: tutorials show Fusion
asking for a sketch on a component's face, the others are a **Guess**) first
asks: Fission 180 shows a question "Some components were moved since the last captured position"
with Capture Position (records it, then the command opens), Revert (puts them back, then the
command opens) and Cancel (**Fission180**: Fusion's buttons are Capture Position / Continue,
whose exact meaning forum users found unclear; the meaning is kept, the words are plain). Only
in a design that keeps its history (Capture Design History on); a direct design never asks.
**(Fission 180)** the panel cannot appear and disappear in the ribbon yet: both entries live in
the ASSEMBLE menu and are greyed while nothing was moved. An Align of components (MODIFY >
Align, a timeline step) is not a pending move: on OK its components' places become the ones
Capture Position / Revert keep, so the next Joint does not ask and Revert does not take the
Align back (VEX journey, beta 3: G, as Fusion's Align is a timeline step).

### Dragging components (Component Drag; wave 4)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Press on a component in the canvas and drag: it moves within the freedom its joints leave it | Autodesk (blog 11), Forum (11) | Same (`joints_drag.py`): the drag holds the point that was pressed; a Revolute turns by the angle the pointer goes round its axis (seen edge-on: to the point of the circle under the pointer), a Slider slides to the point of its line nearest the pointer, Cylindrical / Pin-Slot do both, Planar slides in its plane, Ball turns about its centre, all live |
| A component held by nothing moves freely | Forum (11) | It moves in the plane facing you through the pressed point (**Guess**: the plane) |
| Grounded parts stay; parts rigidly held to them stay | Noble (12) | Same; a note says why ("grounded: it does not move"); the drag makes no undo step and draws no box |
| A part chained to the ground through several joints, or in a closed loop | Autodesk (11: "so that joint-based mechanisms can be tested by dragging") | The whole mechanism moves so that the pressed point stays under the pointer ("Dragging a mechanism"); a part on one joint turns or slides on it as above |
| A group of jointed parts with nothing grounded | **Guess** | Dragging the part the group hangs on (component 2 of its oldest joint) moves the whole group in the view plane; dragging any other part moves it on its joint |
| Joint limits stop a drag | Autodesk (7) | Same (the joint is clamped to its limits) |
| Contact sets stop a drag where parts touch | Autodesk (17) | Same while Enable Contact Sets (or All Contact) is on: see "Contact" |
| Motion links make the linked joint follow | Autodesk (16) | Same |
| Only components drag; a drag on a body draws a window box | Forum (11) | Components (`App::Part`) always drag; a body at the root drags only when it stands in for a component in the assembly (jointed, grounded, in a rigid group or a contact set) (**Fission180**: Fission 180's joints take root bodies as components); a plain body: the window box as before |
| SELECT > Component Drag | Autodesk (11) | A tick in the SELECT menu (on by default, remembered); off, a drag that starts on a component draws a window box. **(Fission 180)**: shown in every design; Fusion shows it for direct designs |
| One undo step per drag; the POSITION panel then offers Capture / Revert | Autodesk (6, 13) | Same: one step "Drag <component>"; Esc during the drag puts everything back; Capture Position / Revert get enabled |
| Shift / Ctrl + drag | **Guess** | A selection box (adds / toggles) as before |
| Moving components computes nothing | Fusion feels like that; no source found | Letting go of a drag, Drive Joints, an animation, a motion study, Capture / Revert Position, Ground and their Undo recompute the design only when something is built from where a moved component stands: a copy of the subassembly it is in, its mirror image or pattern, a formula that reads its place, a projection of it (`moved_parts.py`, 2026-12-28; each cost 7 to 20 seconds in a design of 90 components). The browser and the timeline look at the design once the components stand |
| Inside a command | **Guess** | No component drag (a drag there is the command's box) |

### Dragging a mechanism (2026-12-22, G-05)

`mechanism_core.py` (numpy only) and `mechanism.py` (reads the design, writes it back). Everything
the pressed part can take along is one mechanism: chained by joints, tied by motion links or tangent
relationships, or one component inside another. Parts that rigid joints or a rigid group hold together
are one body; the grounded ones are the fixed body (a group nothing grounds hangs on the part named
under "Ground / Unground").

- The unknowns are the joints' own motions along a tree from the fixed body, so these joints cannot
  come apart; the joints left over (closed loops), motion links and locked joints are equations, limits
  are bounds.
- The pressed point goes as near the pointer as it can, in steps in which no body turns more than 8
  degrees, each corrected until everything holds again. So nothing jumps into its mirrored place; past
  its reach the mechanism stops, and comes back the way it went.
- What the pointer leaves open (an arm has more joints than it needs) stays as near as it can to how
  it stood when the button went down: back at the start, everything stands as it did.
- Where two ways meet (the arms of a parallelogram in line) it goes on as it came; a piston at the end
  of its stroke can be pulled back in, to the side it came from.
- Limits stop a joint and the others go on; a motion link's follower at its limit stops its leader.
- **Guess**: how Fusion shares a pull between several joints. Fission 180 takes the smallest motion.

FreeCAD's solver is not asked while the mouse moves; when the button comes up the joints are
checked as after every command. Checks: `mechanism_check.py` (a four-bar linkage, a crank and
slider, a parallelogram, a six-joint arm, gears on a carrier), `test_mechanism_core.py`,
scenario `joints_chain_lock`.

### Lock (2026-12-22, G-40)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Right-click a joint > Lock: "locks the current position and settings of the joint" | Autodesk (21) | Lock in the joint's browser menu (not for a Rigid joint); it says Unlock while it is locked, the row shows a padlock and its tooltip says "(locked)". One undo step, saved with the design |
| "You can still edit the joint and its limits, but you can not move the joint until you unlock" | Autodesk (21) | Same: drags, Drive Joints, animations, motion links, motion studies and Rest leave it; the rest of the mechanism moves round it. Drive Joints, Animate Joint and a drag that could only move it say that it is locked |

### Tangent Relationship (ASSEMBLE; 2026-12-22, G-89)

26. Autodesk Fusion help, *Create a tangent relationship* (ASM-TANGENT-RELATIONSHIP) and *Constrain
    components* (CONSTRAIN-COMPONENTS), read through search excerpts: Design > Solid > Assemble >
    Tangent Relationship; pick a face on component 1, then a face on component 2; "the components move
    to display a preview of the tangent relationship"; newer versions call it a Tangent constraint, with
    All Faces for the old behaviour and Flip. Autodesk Community, *How to assemble/animate barrel cam*:
    one face each; "if all the faces are tangent, it will normally bridge from the one you select".

| Fusion | Evidence | Fission 180 |
|---|---|---|
| A face on component 1, a face on component 2, a preview | Autodesk (26) | Same (`tangent_ui.py`, `tangent.py`): component 1 comes to component 2, which stays; where its joints do not let component 1 come all the way, both move. A free component turns so that the faces look at each other |
| Faces that run on tangentially are taken too | Forum (26) | Same |
| Flip | Autodesk (26) | Component 1 touches the other side: both faces then look the same way |
| It holds while the parts move | Autodesk (26) | In drags, Drive Joints, Animate, motion studies and after every rebuild; a follower also stays down on its cam when it is pulled (**Guess**) |
| A free component on a face | **Guess** | It slides on it, facing the same way (it does not roll or tip) |
| In the timeline and the browser | **Guess** at the folder | A step "Tangent Relationship 1", listed in the Joints folder: Edit, Suppress, Find in Timeline, Rename, Delete; it goes with its component |

The touching point is followed on the faces themselves (`tangent.Touch`), so it is exact: a flat
follower on a disc 4 mm off its centre stands at 10 + 4 sin(angle) to 0.002 mm.

### Position modes (Joint, As-built Joint, Joint Origin; wave 4)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Mode Simple / Between Two Faces / Two Edge Intersection for each joint origin | Autodesk (14) | Same: each component of the Joint dialog has its own Mode (and the As-built Joint's Position and the Joint Origin) |
| Between Two Faces: Plane 1, Plane 2, then a snap point; the origin on the plane halfway between | Autodesk (14, 15) | Same: two flat faces of one body (a curved face is refused: "needs a flat face"); the snap points shown under the mouse are those of the face under the mouse brought onto the halfway plane; Z along plane 1's normal (**Guess**). Faces at an angle: the bisecting plane that has them on opposite sides; faces in one plane are refused |
| Two Edge Intersection: Edge 1 and a non-parallel Edge 2, the origin where they meet when extended | Autodesk (14, 15) | Same: straight edges and arcs (an arc gives its tangent at the end nearer the other edge); parallel edges are refused; skew edges give the middle of their closest points; Z normal to both edges, turned to point out of a face they share; no snap step |
| The origin is previewed | Autodesk (1) | The triad shows where it lands once the mode's picks are made |
| The joint follows later geometry changes | Autodesk (8) | Same: the faces / edges are stored (`Fission180Snap1/2` "twofaces" / "twoedges" records) and the place is worked out again on today's geometry |

### Hole centres, Ctrl, Duplicate With Joints (beta 3, builder vex)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| No snap at the centre of a square (any non-round) hole | Autodesk; Forum (research/fusion-vex-assembly.md) | **(Fission 180)** the centre of every closed inner outline of a flat face is a snap (Joint, Joint Origin, As-built Joint, Duplicate With Joints): lit while the pointer is around the hole, on its edge or in it; a flat wall of a hole gives the hole's ends and middle; the joint keeps the hole after edits (parity/vex-assembly.md, section 1) |
| Ctrl held keeps the face's snaps | Autodesk; Forum | Same in the joint dialogs (Align had it) |
| The dots shown are those of what the click takes | Autodesk (1) | Same: the hover takes what FreeCAD's selection takes (an edge right at the face under the pointer wins, as a click) |
| Duplicate With Joints | Autodesk (22) | Same (ASSEMBLE > Duplicate With Joints; parity/vex-assembly.md, section 3) |

### Motion Link (ASSEMBLE > Motion Link; wave 4)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Pick two joints | Autodesk (16) | Click their rows in the browser or the timeline, or a jointed component (its first joint with a motion); a click on a picked joint drops it |
| A value per joint: an angle for a turning joint, a distance for a sliding one ("0.394 in" per "360 deg") | Autodesk (16) | Same (Joint 1 360 deg, Joint 2 360 deg or 10 mm to start); a joint with both (Cylindrical, Pin-Slot) gets a Motion choice (Rotate / Slide) (**Guess**) |
| Reverse (shown once the second joint is picked) | Forum (16), API (16) | Same |
| Animate | Autodesk (16) | Plays joint 1 through its range; joint 2 follows |
| When either joint moves (drag, Drive Joints, Animate, a motion study) the other follows | Autodesk (16) | Same, both ways; the joints keep where they stand when the link is made (value 2 = ratio x value 1 + what it was) |
| A linked joint at its Minimum or Maximum | **Guess** | It stops the joint that leads it too, through any number of links and from either end (`joints.reach_limits`, 2026-12-21); Drive Joints names the joint whose limit it is |
| A step in the timeline and in the Joints folder | Autodesk (16) | Same ("Motion Link 1"); double-click edits it; deleting one of its joints deletes it (same undo step) |
| A pinion turned once moves its rack one circumference | Autodesk (16) | Same; a turning joint counts whole turns (`Fission180Angle`: a joint driven to 360 reads 360, not 0) |
| The values take a parameter ("0.394 in" from a lead, a ratio from a gear's teeth) | Forum (a gear ratio worked out in a parameter); **Guess** that Fusion's link follows it | The values take a parameter or formula and follow it (2026-12-18, `joints.LINK_FORMULAS`; the dialog lists them); after a change the link is redefined with both joints where they stand, so the new ratio counts from there (**Guess**) |

### Contact Sets (ASSEMBLE; wave 4)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Disable Contact / Enable Contact Sets / Enable All Contact, one of them on | Autodesk (17) | Three ticked entries of the ASSEMBLE menu, saved with the design (one undo step each); off at first |
| New Contact Set: two or more components | Autodesk (17) | Same; "Contact Set 1" in the browser's Contacts folder (not in the timeline, **Guess**); Edit, Suppress, Rename, Delete from its menu |
| The components of an active set stop where they touch | Autodesk (17) | While dragging, in Drive Joints, in every animation that plays more than the joint alone (the dialogs' Animate, Preview Motion with All Limits, Animate Joint Relationships) and in motion studies; it says which parts touch. Parts that already overlap when the move starts do not stop it |
| Nothing is jumped over | **Guess** | The way is looked at in pieces thinner than the thinnest part (`contact.py`), so a fast drag or a big value typed does not carry a part through a thin wall. Parts that move against each other stop each other too, and so does what a motion link takes along |
| A motion study with contact | Autodesk Community: *Enabling Contact Sets locks motion study* | A joint is held where its parts touch and goes on once its line leads away again (`contact.StudyRun`) |

### Motion Study (ASSEMBLE > Motion Study; wave 4)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Pick the joints | Autodesk (18) | Same (rows or jointed components); each gets a point at step 0 where it stands |
| Values at steps 0 to 100 | Autodesk (18) | Joint, Step, Value and Set Point (Delete Point removes the one picked in the list); straight lines between the points (**Guess**: Fusion draws a graph) |
| A playhead to look at any step | Autodesk (18) | A slider 0..100 |
| Play, Speed, Mode Loop | Autodesk (18) | Play / Stop, Speed 0.25x..4x, Mode Play Once / Loop / Ping-Pong (**Guess**: the other mode names) |
| Kept in a Motion Studies folder at the top of the browser | Autodesk (18) | Same (not in the timeline); the parts go back where they were when the dialog closes |
| A motion study rendered to a video | Autodesk blog *Quick tip: Rendering Motion Studies* (2016) and courses: the Render workspace renders a motion study (cloud rendering, Rendering Gallery); Autodesk forum: no direct export from the study itself | **Save Video...** in the Motion Study dialog writes the study played once at its speed (24 frames a second, the 3D view's size) as MP4, or AVI by the file's name, with Publish Video's writer (no cloud, no rendering: the 3D view as drawn); the parts go back to the playhead's step (2026-12-18) |

### Nested components (wave 4)

A component inside another component is a part of its own: it can be jointed to its parent or
to anything else and moves on its own (its Placement is written in its parent's frame); a
component without joints moves with its parent. FreeCAD's solver takes every part's
Placement as a place in one frame, so for each solve the nested parts in the assembly hold
their place in design coordinates and get their own back after (`joints._run_solver`).

### Delete, Suppress, Undo, save

Deleting a component deletes its joints (Fusion); deleting a joint leaves the components where
they are. Suppress turns a joint off (the component is free) and Unsuppress puts it back. Every
command is one undo step. Joints, grounds, rigid groups, joint origins and captured positions
are saved with the design and work again after reopening.

Fission 180 does the deleting inside the delete itself (whoever deletes: the browser, the
timeline, a component's Delete, a script), so **one Ctrl+Z brings the body and its joints
back**: the joints, Pin-Slot helpers and rigid-group links on the part, its ground, a rigid
group left with one member, and the joint origins inside it. Deleting a body that sits
inside a component removes the joints on that body only. Deleting a joint or a rigid group
from the timeline or the browser takes its hidden helpers with it.

A joint keeps its faces when a later step renumbers them (0.1.0-beta.2.2, from Luca's "the
joint gets deleted, the body stays, but cant be edited (tested with fillet)"): a fillet on a
jointed body made FreeCAD number its faces anew, the joint's "Face6" was lost ("?Face6"), the
joint went red and its part could jump. Fusion's joints follow the geometry. Fission 180 keeps a
small record of each picked face, edge or point (its kind of surface or curve, a point on it,
its normal or axis) next to the snap, and after each recompute (no dialog open) a lost or
changed reference is found again by that record on the same body and renamed
(`joints.repair_references`, logged). Deleting the joint itself never touched the bodies: the
browser (right-click and the Delete key), the timeline and Del in the 3D view all leave both
bodies with their solids, places and Tips (`joints_delete`).

### When the joints fight each other

FreeCAD's solver can report success on an arrangement that breaks a joint (its equations
also accept a half turn, so it may flip a part rather than fail). After every solve Fission 180
checks each active joint itself (origins on top of each other, axes the same way, as the
type demands) and treats a broken one as a failure: the dialog says **"The joints cannot all
be satisfied together: <joint> fights the others"** (several: "Rigid 1 and Rigid 2 fight the
others"), OK is refused, Cancel puts everything
back. (Fusion shows a similar warning and leaves the joint red.)

**With which joints** (2026-12-22, `mechanism.rivals`): the message names them: "Rigid 3 fights
Revolute 1 and Revolute 2". Named are the joints of which each one, left out, lets the rest hold;
a joint that hangs on one of the parts but has no share in it is not named, a locked joint is
marked "(locked)". When no single one is to blame, the joints on the shortest way between the two
components are named. When the joint would hold turned over, the message says so ("Flip
Cylindrical 1 and it holds"). FreeCAD's solver needed 6 to 12 s for 40 to 60 parts, and
minutes for 150, to give up, with the window standing still: with more than 16 joints our own
solver goes first, and FreeCAD's is asked only when that one cannot tell. Checks:
`headless/fighting_check.py`, scenarios `joints_asbuilt_group`, `four_bar_clicks`.

## Wave 7: the book parity report (0.1.0-beta.4.0.0, branch `sf/book-joints`)

Opus 5.5 worked through *Mastering Autodesk Fusion, 2nd ed.* in 0.1.0-beta.3.3.9
(`docs/fission180/dev/research/book-parity-report.txt`). Its joint items were reproduced in
real FreeCAD 1.1.4 first; several of its diagnoses were wrong (session log:
`docs/fission180/sessions/book-joints.md`). Sources read 2026-11-11 through search excerpts
(Autodesk's sites are not reachable from the sandbox):

19. Autodesk Fusion help, *Joint Motion Limits* (GUID-543C82D9-F1E8-42B3-9C34-31BB108AFAA3):
    limits "can be defined in the Joint and As-Built Joint dialogs when creating a joint, or
    edited afterward" (Edit Joint, Edit Motion Limits); "the Flip icon swaps the minimum and
    maximum motion limit values, and it is available when minimum or maximum is checked";
    Rest "specifies the resting position for components within the range of motion";
    **Preview Motion** "animates only that degree of motion without the influence of any
    other component relationships"; **With All Limits** "the preview shows the joint motion
    with all degrees of motion and limits applied". (The book calls the button "Preview
    Limits"; Autodesk's help calls it Preview Motion.)
20. Autodesk's assemblies video (*Edit Motion Limits*): Rest "sets the joint to a specified
    position whenever you aren't actively moving that component"; a cover with Rest -90
    "snaps to its rest position once it is released after being moved".
21. Autodesk Fusion help, *Edit joints* (GUID-C0DCB65B-87F6-43AC-8A62-CC68B27EEB6E): the
    joint's menu has Drive Joints, Edit Joint, Edit Motion Limits, Lock Motion, Suppress,
    **Animate Joint** ("animates the joint only, and does not take into account other joints
    or any other component relationships") and **Animate Joint Relationships** ("animates
    the joint in context with any additional relationships that affect the components
    involved in the joint, including other joints, grounded components, and contact sets").
22. Fusion API, *MotionLink*: "the second joint can be null when both linked motions come
    from the same joint"; Autodesk Community, *How to Motion Link a Threaded Nut and Bolt*
    and *Screw motion simulation*: "a single cylindrical joint and a single motion link:
    while establishing the motion link, check the box Link to Same Joint, and it will let
    you relate the rotation to the travel"; "Pitch of 1.75 = 360 deg turn, the nut travels
    1.75 mm".
23. Autodesk Fusion help, *Motion studies* (GUID-1B0EEBBF-3923-47E3-BB58-E5955D9EA738) and
    Autodesk's tutorial: "click in the Motion Study dialog to place a keyframe at a time
    setting, then enter an angle and press Enter, and the model updates"; the points are on
    a graph of the joint over the steps.
24. Autodesk Fusion help, *Create an as-built joint* / *Joint Origin reference*, and Autodesk
    Community (*Joint referenced from center of hole*, *Can't get joint origins to snap to
    center of hole*): the snap candidates are "edge midpoints, circular centers, vertices,
    and face centers"; "hover over a face, then hold Ctrl to snap to points on that face";
    "if snap points along the axis of a hole are obscured by other features, hover over the
    hole, hold Ctrl, then click a snap point"; a circular edge offers its centre.

### Joints follow the history marker

| Fusion | Evidence | Fission 180 |
|---|---|---|
| A joint is a feature of the timeline; everything after the history marker is rolled back and does nothing | Autodesk (the timeline; "Under the Hood of Fusion 360") | Joints, as-built joints, rigid groups and motion links roll back with the marker (`Fission180Rolls`: greyed in the timeline). A rolled-back joint is left out of the solver, the checks, drags and animations (`joints.rolled_back`, `active_links`, `_only_active`), and says nothing in the Report view |
| A step made while the marker is rolled back goes in at the marker | Autodesk | Same for joints, rigid groups and motion links (`joints.place_step`) |
| OK of an edit rolls forward; what the later joints hold follows | Autodesk | Same, inside the edit's undo step (`_JointsPanel.roll_forward`): a wheel held on a shaft whose joint was edited follows the shaft on OK |
| A component inside a subassembly is picked by its browser row | Autodesk | Same (`components.whole_pick` in `joints_ui._selection_entries`, by the components builder; the report's bug 15: the row took the outer component) |
| Editing a joint rolls the marker to it; the later components and joints are not there meanwhile | Autodesk | Same. **This was the report's bugs 11, 12 and part of 14**: the joints after the marker were still solved while their components were hidden ("Broken link in Reference1", "cannot all be satisfied together"), OK was refused in the dialog of the joint being edited, and the next command dropped the edit without a word |
| Rolled back before a joint, its components stand where they were before it | Autodesk | **Gap**: they stay where the joint put them (they are right again once the marker passes the joint) |

The report's own diagnosis ("the dialog's transaction stays open after OK") was not what
happened: OK had been refused (the message was in the dialog's last line) and the dialog was
still open. A refused OK is now also said next to the mouse, and a dialog that another
command cancels says so ("As-Built Joint was cancelled: ...").

### A grounded first component

25. Autodesk Fusion help, *Joint* (ASM-JOINT-COMMAND) and *Ground and unground components*:
    the joint command "moves the first component you select to the second"; "if necessary,
    Fusion relaxes existing relationships or grounded component status to allow the first
    component to move"; "when you create a joint with a component that is grounded to
    parent, if it is the first component that you select, it is automatically ungrounded
    from parent. The second component you select maintains its current ground to parent
    status."

| Fusion | Evidence | Fission 180 |
|---|---|---|
| The first component picked is grounded: it is ungrounded and moves | Autodesk (25) | Same in the Joint dialog, inside its undo step (Cancel and Ctrl+Z ground it again); the dialog's note says so. Before, the second component moved instead |
| The second component keeps its ground | Autodesk (25) | Same |
| As-built Joint: nothing moves | Autodesk (2) | Nothing is ungrounded |
| A grounded component dragged | Noble (12) | It stays, and a note says why and how to free it ("Unground From Parent") |

### As-built joints keep their place on the component

An as-built joint (and a rigid group's hidden links) used to keep the joint origin as a place
in the design and work it out again against the component's place at every recompute. Once a
component had moved (a drag, a Move, another joint), the next recompute silently gave the
joint a new zero and a rigid group let go of its members. The origin is now kept relative to
its component (`as_built_record(..., ref)`, key `local`; files saved before take the stored
`Placement1/2` once: `freeze_as_built`). Fusion: an as-built joint keeps "where they are now".

### References that survive edits (report bug 14)

| What happens to the jointed part | Fission 180 |
|---|---|
| A later step numbers its faces and edges anew (a fillet, a hole) | found again exactly by where it is (`repair_side`, as before) |
| The face or edge itself changes (shortened by a fillet, moved by a dimension) | found again by likeness: the same kind of surface or curve, facing the same way, about the same size, nearest to where it was within a quarter of the part's size (`find_alike`, the rule of `picks.py`); what it looks like now is remembered for the next edit |
| The snap sat on an edge or corner of a face and the face's edges are numbered anew | the snap of its kind at the same place is taken (`"p"` in the snap record), not the face's centre |
| An as-built side's "any element" is gone | it names another element of the same body (`_repair_as_built`) |
| The body moves to another component | `reroot` (as before) |
| The face is really gone | the joint keeps its components where they are (its joint origin stays where it last was), is left out of the solver, shows a yellow note on its step and says once next to the mouse: "... lost the face or edge it was made on ... Right-click it > Edit Joint and pick that side again" (`note_lost`); no "Broken link" traceback at every recompute |

The repair also runs while another dialog is open (its own joint is left to it).

### Snap points (report: Fire Piston, Hot End, Pizza Cutter)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| A round edge offers its centre | Autodesk, Forum (24) | Same, from anywhere on the edge: the only dot of a full circle is its centre (the kernel's seam "corner" and the point opposite it are not offered); an arc keeps its ends and middle and offers its centre unless the pointer is right on one of those |
| A cylinder's face offers points on its axis | Autodesk (24) | Its middle and the centres of its end circles (the seam line's middle and ends are not offered) |
| The centre of a threaded hole is on its axis | **Guess** (Fusion snaps to circles) | A hole whose outline is round but for a thread's run-out snaps on the hole's axis, not at the outline's centre of area (`joints._true_loop`) |
| Click and hold lists what is under the pointer (Select Other) | Autodesk (selection) | Works in the joint dialogs: the part behind is taken from the list (`book_joints_snap` E) |
| A construction plane or axis drawn in front of a part is not a snap: the hover and the click go through it to the face, edge or corner behind | **Guess** (Fusion's Joint snaps on faces, edges, corners and joint origins; Autodesk's sites cannot be read from here to confirm a plane is never taken) | Joint and Joint Origin make every construction and origin plane and axis unpickable in the 3D view while they are open (`planes_aside`, `JointPanel.planes_aside`; As-Built Joint's Components box already did); a joint origin's own planes and axes stay clickable. Before: J took the plane as the joint origin and the component flew to the plane's origin (known issue "Construction geometry can be in the way"). Scenario `construction_click_through` A |

### Joint limits (wave 7)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Flip (there when Minimum or Maximum is on) | Autodesk (19) | A Flip button per limits group. **(Guess at the detail)**: Autodesk says it "swaps" the two values; a plain swap changes nothing when both are on, so Fission 180 puts the limits on the other side of the joint's zero (Minimum 0 becomes Maximum 0; 0 .. 60 becomes -60 .. 0; a Rest goes with them), which is what the book needs ("Maximum vs Minimum decides the direction") |
| Preview Motion: that motion alone | Autodesk (19) | A Preview Motion button per group (Joint, Edit Joint Limits, As-built Joint): the motion plays between its limits, only the joint's own component moves, nothing else is asked |
| With All Limits | Autodesk (19) | A tick beside it: the joint plays with all its motions and everything tied to it |
| Rest: the joint returns to it once its component is let go | Autodesk (20) | Same after a Component Drag (only the joints the drag moved: `joints.settle_rest`); OK of the limits dialog puts it there as before |
| A limit ticked starts at ... | **Guess** | the joint's value now (so ticking moves nothing) |

### Animate Joint, Animate Joint Relationships

| Fusion | Evidence | Fission 180 |
|---|---|---|
| Animate Joint: the joint only | Autodesk (21) | The joint's own component swings alone; nothing else moves (`Animator(alone=True)`) |
| Animate Joint Relationships: with the other joints, grounds and contact sets | Autodesk (21) | A second menu entry: everything tied to the joint follows, contact sets stop it where parts touch (`drive_until_contact`) |
| Esc stops; the components stand where they were | Autodesk (9) | Same |

### Contact that pushes (2026-12-22)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| With contact on, a component that is driven into another moves it when its joints allow it | **Guess**: no source found for how Fusion pushes (its forum advice found is to use motion links and motion studies) | Same, in drags, Drive Joints, animations that play more than the joint alone and motion studies. A part no joint lets go further stops the move, and the dialog says which parts touch |
| A cam's follower comes back | **Guess** | A joint with a Rest value acts as a spring while contact is on: it goes back as far as what it touches lets it |
| Parts drawn into each other | **Guess** | Contact cannot count between them: the move says so once ("... already overlap, so contact does not count between them") instead of showing a wrong motion |
| A big design (its close parts have thousands of faces) | **Guess** | Contact goes by triangles there: each part is read once as triangles no more than 0.025 mm from its faces, and every pair is measured by them, so every pair counts (but those already drawn into each other, which the move names). Parts stop up to 0.054 mm before they touch, never in each other. The same drag ends at the same place, whether the button is held or let go early: no clock decides what touches. On a slow computer places the pointer only passed are left out, and the parts may then stop a few hundredths of a mm nearer or farther, within what the triangles leave open. The window stays alive while that is found out, and the busy line tells it ("Moving the parts: reading the shapes of the parts 3 of 48", then "finding out which parts are in the way 12 of 90"): the parts come after the pointer when it is done, Esc calls the drag off at once, and when the button is let go before that, it is finished first, with a window with Cancel. The shapes are read once, from when contact is switched on (or a design with contact on is opened) a moment at a time while nobody uses the mouse and no dialog is open (`contact_ahead.py`), and which parts stand in each other's way there is found out too; a drag that comes before that is done does the rest itself and ends at the same place. Later drags keep what was found about parts that did not move against each other. Drive Joints and studies find it out at their first step |

How (`contact.Bumpers`, asked by `mechanism_core`): where two parts are near each other, the
places of nearest approach and the way between them are kept as limits that push but never pull;
after each small step they are looked at again. When all joints move in one plane (most linkages,
Geneva drives, ratchets, cams on parallel axes) the parts' outlines are compared
(`outline_core.py`: lines and arcs, exact), which takes milliseconds; otherwise the geometry
kernel measures face against face. Parts that push stand within about 0.01 mm of each other. It is
shape only: no weight, no friction, no bounce; a part that is pushed stays where it was pushed to.
In a big design (`Watcher.later`, more than `contact.MANY` faces in parts that stand close) the kernel
is not asked at all, since nobody can say beforehand how long it takes for two sculpted faces
(`contact_mesh.py`). A tree of boxes over each part's triangles says which triangles are near each
other, those are measured, and the way out and how deep parts are in each other come from a skin
0.15 mm inside each part. Which way a design goes follows from its faces alone.
Checks: `headless/pushing_check.py` (the same places in a design taken for a big one, the same end
however the button is held, and a pushed block, a Geneva drive's quarter turn for each turn of its crank, a ratchet both
ways, a cam against its lift, a study), `unit/test_contact_mesh_core.py`, scenario `pushing_contact`.

### Motion Link > Link with Same Joint

| Fusion | Evidence | Fission 180 |
|---|---|---|
| One joint that turns and slides, its rotation tied to its travel (a screw) | API, Forum (22) | A tick "Link with Same Joint" (Autodesk's own name could not be read; the forum says both "Link to Same Joint" and "link with same joint", the book the latter): the one picked joint gets an Angle and a Distance (360 deg, the pitch); Reverse; Animate. The link holds `Joint1 = Joint2` |
| The joint then screws wherever it is moved | Forum (22) | Drive Joints, drags (the pointer leads with the motion it asks more of), animations, limits (a limit reached by one motion stops the other) all go through `joints.clamp_values` / `tie_own_motions` |
| A joint with one motion | **Guess** | The tick is refused and says why |

### Closed loops

A joint driven or dragged in a closed loop (a four-bar linkage) is held at its value for that
solve (it counts as rigid there: `joints._holding`), so the rest of the loop follows. Before,
FreeCAD's solver was free to turn the driven joint back, and did (the report: "the rocker
stayed put").

A loop asked for more than its other joints let it (2026-12-21, `joints_reach.py`) stops at the
last place it reaches, on its own side: before, the solver closed it wherever it could, often in
the mirrored place. Drive Joints, a drag, the limits handle, the animations and a motion study all
go there in steps small enough that no component turns more than 15 degrees in one; Drive Joints
then says "The other joints let Revolute 3 go no further than 33.1 degrees". The limit of another
joint of the loop, and with contact sets on two parts that touch, end the way too. A drag past the
end and back goes back the way it came; the arms of a parallelogram stay parallel when they pass
the place where they lie in line (0 and 180 degrees). Checks: `joints_reach_check.py`,
`book_joints_motion` (D2).

### Motion Study (wave 7)

| Fusion | Evidence | Fission 180 |
|---|---|---|
| A graph of each joint over the steps; click a joint's line at a step to place a point | Autodesk (23) | The graph (`StudyGraph`): a line per joint (each scaled to its own values), dots at the key points, the playhead; a click on a line picks that joint and step and puts the keyboard in the value box. The table of points stays under it (**Fission 180**: Fusion has no table) |
| Moving a point | no source found; **Guess** | A dot dragged on the graph moves to another step (between its neighbours) and value (within the joint's limits), and the model follows; right-click it > Delete Point |
| Type the value, press Enter: the model updates | Autodesk (23) | Enter in the Step or value box sets the point and shows the model at that step; it no longer presses OK (which lost a half-made study) |

## How it is built (FreeCAD 1.1.4's Assembly solver underneath)

| Fusion | Fission 180 / FreeCAD |
|---|---|
| Joint | an `App::FeaturePython` in the hidden assembly's `Assembly::JointGroup`, proxy `fission180.joints.JointProxy` (a subclass of FreeCAD's `JointObject.Joint`, so FreeCAD's solver understands it); `Fission180Type` Joint / AsBuiltJoint |
| Rigid, Revolute, Slider, Cylindrical, Ball | FreeCAD's Fixed, Revolute, Slider, Cylindrical, Ball joint types |
| Planar | FreeCAD's Distance joint between two flat faces at distance 0 (the solver's planar constraint: slide in the plane, turn about the normal) |
| Pin-Slot | that planar joint plus a hidden helper joint (Distance 0 between a point and a plane whose normal is the slot's side: the pin stays on the slot's line); the helper follows the joint (`Fission180Parent`) and goes with it |
| Joint origin's place | computed by Fission 180 from the picked element and snap (`Fission180Snap1/2`), as `Placement1/2` relative to the component (FreeCAD's convention), so it follows geometry changes; as-built places are stored once |
| Offsets, Angle, Flip | folded into joint origin 1 as stored for the solver (`joints_core.stored_offset`): the solver makes the two stored origins coincide, which is where Fusion puts component 1; Fission 180 first moves the free component there exactly (`joints.align`, `joints_core.mate_transform`, `keep_heading` so it keeps its heading), then solves. FreeCAD's `preSolve` is not used (it keeps the closest of mated / un-mated, Fusion always mates unless flipped) |
| Solver check | `joints.satisfied` / `broken_joints` after every `solve` (code -2 = "cannot all be satisfied") |
| Limits | FreeCAD's `EnableAngleMin/Max`, `AngleMin/Max`, `EnableLengthMin/Max`, `LengthMin/Max`; the solver only honours them while dragging, so Drive / Animate clamp to them themselves; Rest is Fission 180's (`Fission180Rest`) |
| Ground | FreeCAD's `GroundedJoint` (`ObjectToGround`), in the JointGroup, drawn by Fission 180 (no lock pad in the 3D view; an anchor on the browser row; the row's menu says Ground / Unground) |
| Delete with its part | `joints._DeleteWatch` (a document observer): `remove_joints_of(part)` runs while the part is being deleted, inside the same undo step; never during undo / redo or while a file closes |
| Rigid Group | a `RigidGroup` FeaturePython step (members, Include Child Components) whose hidden helper Fixed joints (as-built placements) sit in the JointGroup |
| Joint Origin | a `PartDesign::CoordinateSystem` datum in the body (or an `App::LocalCoordinateSystem` in a component), `MapMode Deactivated`, placed by Fission 180; FreeCAD's joints take an LCS as a reference |
| Capture Position | a `Position` FeaturePython step holding every part's placement; Revert re-applies the newest one (or the positions after the last joint) |
| Drive / Animate | the moving side's placement is set from the joint value (`joints_core.driven_frame`) and the assembly is solved so the rest of the chain follows; a QTimer plays the animation |
| Joints folder, timeline steps | `browser_core` folder "Joints" (kind `joint`, and `motion_link`) and "Joint Origins", "Contacts", "Motion Studies"; `timeline_core` kinds `joint`, `as_built_joint`, `joint_origin`, `rigid_group`, `position`, `motion_link` |
| No ground needed | hidden `AutoGround` GroundedJoint helpers (role `AutoGround`) pointed at the anchor of each free group only inside `joints.solve`, at nothing between solves |
| FreeCAD's own solve on recompute | switched off while Fission 180 is on (`theme.VIEWER_SETTINGS`: `Mod/Assembly/SolveOnRecompute` False, given back when Fission 180 is off); Fission 180 solves after every recompute when a joint is no longer satisfied (`joints_ui.Watch`, `joints.needs_solve`) |
| Component Drag | `selection_ui`'s view filter hands a plain left drag that starts on a draggable component to `joints_drag.start`; `joints.drag_plan` says what moves, `motion_core` turns the pointer's ray into joint values, `joints.place_joint` / `follow_links` / `solve` move the parts |
| Motion Link, Contact Set, Motion Study | FeaturePython steps (`MotionLinkProxy` with `Joint1`, `Joint2`, `Fission180Link`; `ContactSetProxy` with `Members`; `MotionStudyProxy` with `Fission180Study`); the contact mode is `Fission180Contact` on the hidden assembly |

### The component contract (agreed with the Components work)

- A Fusion **component** is an `App::Part` at the document root (nested components are
  nested `App::Part`s); its bodies are `PartDesign::Body` objects inside it. The **root
  component is the document itself**: bodies with no component sit at the document root.
- Joints work on **parts**: the nearest component of what was clicked (an `App::Part`,
  nested ones too since wave 4), else a root `PartDesign::Body` (a `Part::Feature` solid at
  the root, e.g. an imported part, counts too). A body inside a component moves with its
  component; a nested component is a part of its own (Fusion), and moves with its parent
  only when no joint moves it (see "Nested components").
- The solver needs one `Assembly::AssemblyObject`. Fission 180 makes **one hidden root
  assembly** (`Fission180Assembly`, Label "Assembly", `Placement` identity, never shown in the
  browser or the timeline) on the first joint, ground or rigid group. It **owns only the
  joints** (its `Joints` group); bodies and components stay where they are in the document
  (FreeCAD's solver reads a part's `Placement` from the joint references, not from the
  assembly's group: checked in the probes `scratchpad/joints/probe1-3.py`). So a design with
  two plain bodies and no component is jointed by `J`, pick, pick, OK; a design with
  components joints the components by the same code path. The Components work must not move
  bodies into the assembly object nor make a second `Assembly::AssemblyObject`.
- Motion is a change of the part's `Placement` (the body's or the component's), never of the
  solids inside: later modelling steps keep working, and a `Move/Copy` step inside a body
  composes with it.
- A joint reference is `[part, ["<body>.<element>", ...]]`: the part the solver moves, then
  the path to the body (or joint-origin datum) holding the element. Bodies inside one
  component are one part: a joint between two of them is refused ("Both picks are on
  Component1").
- **Bodies moving between components** (the components work's Create Components from Bodies,
  Move to Component, a drag in the browser): `joints.reroot` (run by the same observer on
  every component's `Group` change, inside the same undo step) points the joints, the grounds
  and the rigid groups at the part that now holds the body; a joint whose two sides end up in
  one component is switched off (Suppressed) with a warning. Tested headless with components
  made the way `components.py` makes them, and in `joints_components`.
- **Extrude > New Body from another body's sketch** (how the test designs are made): the
  hidden profile binder (`extrude._binder`) no longer follows the sketch's *global* place
  (FreeCAD's relative binding moved the new body's own geometry each time a joint moved one
  of the two bodies): it copies the profile in the sketch body's frame, frozen where that
  body stood when the extrude was made (`Fission180Frame` on the binder).

Merge notes for the Components work (both branches touch `browser_core.py`,
`browser_ui.py`, `timeline_core.py`, `ribbon_config.py`, `config.py`, `bodies_gui.py`,
`extrude.py`):

- Add **Ground** to the component row's menu (`MENUS["component"]`, handled like the body
  row's: `_joint_action("toggle_ground", obj)`, text Unground when `node["grounded"]`) and
  set `"grounded"` on component rows (`_grounded_names` already collects component names).
- `components.place()` / `from_bodies()` move bodies without keeping their global place. A
  joint moves a whole component, so its `Placement` stops being identity: a body dragged into
  or out of a moved component then jumps. Fusion keeps the body where it is; the fix belongs
  in `components.place()` (`body.Placement = new_container_global⁻¹ * old_global`).
- With the components work's "allow duplicate labels" on, FreeCAD stops renaming a new
  "Rigid 1" to "Rigid 002" after an undo left the old label registered (seen once in
  `joints_asbuilt_group`, cosmetic).

## Known gaps (never faked: listed here)

| Fusion | Why not (yet) |
|---|---|
| Between Two Faces with faces of two bodies of one component | the two faces (and the snap) must be on one body |
| Contact in Animate Joint (alone) | Animate Joint is the joint alone by definition; everything else stops where parts touch |
| Contact with friction, weight or a bounce | contact pushes by shape alone ("Contact that pushes"): nothing falls, slips or keeps going |
| Limit flags (Fusion's own flag look) | a faint ghost of the part at Minimum and Maximum; the Rest has no ghost |
| Cylindrical: drag its slide limits | the handle and the part drag set the angle; the slide limits are typed |
| Pin-Slot and Ball limits; Planar (no limits in Fusion either) | FreeCAD limits exist for Revolute, Slider and Cylindrical only |
| Ball: Pitch / Yaw axis choices, Pin-Slot custom axes | a Ball turns about its origin whatever the axes; Pin-Slot takes Slide X or Y of the joint origin |
| The POSITION toolbar panel that appears after a move | Capture Position / Revert are menu entries, greyed while nothing moved |
| Components back where they were before a joint while the marker is rolled back before it | they stay where the joint put them; the joint itself is rolled back (does nothing) |
| A joint origin on an imported solid that is not in a component | Joint Origin needs a body or a component to hold it; the Joint dialog snaps to such a solid directly |
| Motion Link with more than two joints, links to a Motion Study's own drivers | two joints per link (Fusion's too); links chain |
| Joint names "Rigid1", "Rev1"... | Fission 180 names them "Rigid 1", "Revolute 1", ... **(assumed)** |
| Joint origins listed inside the component | the browser has a document-level "Joint Origins" folder (bodies have no child rows yet) |
| Files opened in plain FreeCAD | the joints' proxy classes are Fission 180's: plain FreeCAD shows the parts where they are and warns about the missing module |
| Edit Joint Limits as its own small dialog | the joint's dialog opens on its Motion tab (an as-built joint's one page), with Fusion's Flip, Preview Motion and With All Limits |
| Drive Joints / Animate Joint greyed for a Rigid joint in the menu | the entries are there and say "rigid: it has no motion" |
| A joint in error stays (red) when its geometry goes | a joint whose face is gone stays, with a yellow note, and keeps its components in place (wave 7); a joint whose whole body or component is deleted goes with it (one undo step) |
| Two joints fighting: Fusion leaves the newest red but keeps it | Fission 180 refuses OK until it is changed or cancelled |

## Tests (real FreeCAD 1.1.4, real clicks: `tools/fission180/run_tests.sh --scenario ...`)

| Scenario | Paths (checks) |
|---|---|
| `joints_basic` | J, hover snaps, two picks, Revolute, OK, undo / redo; edit from the timeline (Angle, Offset Z, Flip, one-step undo); timeline Delete; same component twice refused; corner snap; Cancel; Esc; J with one body (85) |
| `joints_types` | every type on two boxes: Rigid, Slider (axis X, limits), Cylindrical, Pin-Slot, Planar, Ball, Revolute (limits, a refused Rest, Rest 10 on OK); the Animate button's motion is watched sample by sample (what turns, what slides, inside the limits); OK; one-step undo with the ground and the Pin-Slot helper (229) |
| `joints_asbuilt_group` | Ground / Unground from the browser with undo / redo; Joint Origin (hover, corner, Offset Z) picked by J from its browser row; As-Built Revolute (nothing moves, the axis where picked); Animate Joint + Esc; Edit Joint Limits; Rigid Group (the pin follows a drive, clamped at the limit); suppress / unsuppress the group; a joint the solver cannot satisfy (message, OK refused, Cancel); deleting a body takes its group and joint origin in one undo step (133) |
| `joints_drive` | Drive Joints (box, slider PageUp), undo / redo; Capture Position, drive, Revert Position; Edit Joint Limits (limit starts at the value, then clamps); Drive clamped at the limit, Cancel; Animate Joint + Esc; Suppress / Unsuppress from the timeline; save, close, reopen, drive again; deleting the jointed body, one undo step (107) |
| `joints_components` | a body inside an `App::Part` component (made like `components.from_bodies`): J picks through the component, the component moves (the body keeps its placement); Drive; the body leaves the component (the joint follows it), undo; the component deleted with its joint in one step, undo (46) |
| `joints2_drag` | a Revolute dragged +90 in the top view (angle measured), one undo step, Ctrl+Z / Ctrl+Y; Esc during a drag; the free pair dragged by its anchor (both move); the plate grounded: no move, a note, the block still turns; Capture Position prompt (Capture, then Revert); SELECT > Component Drag off draws a box; save / reopen / drag (78) |
| `joints2_slider` | a Slider dragged to its limit; New Contact Set (Contacts folder); contact off: through the wall; Enable Contact Sets: the drag stops where the block touches the wall; Drive Joints stops there too and says so; a free component dragged on the view plane; Disable Contact (75) |
| `joints2_modes` | Joint Origin Between Two Faces (a rounded face refused, top and bottom faces, the hover's snaps on the halfway plane, origin at z = 5); J with component 2 on Two Edge Intersection (the corner a fillet took away); edit from the timeline (mode and edges shown, Offset Z, undo / redo); parallel edges refused; save / reopen (70) |
| `joints2_motion` | a pinion (Revolute) and its rack (Slider) tied by a Motion Link (360 deg : 2 pi r); one turn slides the rack 2 pi r and reads 360; a canvas drag carries the rack; Reverse; the Slider drives the pinion back; Motion Study (point at step 100, playhead, Play Once to one turn, Motion Studies folder); save / reopen (99) |
| `joints2_nested` | a component nested in another (New Component, Parent): jointed, it moves on its own (its parent stays), turns when dragged, comes along when its parent is dragged; Drive Joints (55) |
| `joints_delete` | a filleted block, Revolute at 90; the joint deleted from the browser row: both bodies keep solid, volume, place and Tip, nothing in error; the fillet still edits (r 3, undo); Ctrl+Z / Ctrl+Y; the same from the timeline; a fillet after the joint (the joint finds its face again, the block stays); Delete key on the row, Del in the 3D view (143) |
| `book_joints_edit` | the report's bugs 11, 12, 13: an as-built joint edited while later components and joints exist (they roll back with the marker), its type kept through Edit Joint Limits, a Rigid Group cancelled, Capture Position refused and Ctrl+S; Cancel of the limits dialog takes only its own change; undo / redo; an as-built Slider without a position refused in the dialog and next to the mouse, cancelled by another command with a message; the design closed under a dialog; reopen; no undo step left open after any of it (105) |
| `book_joints_snap` | a round edge's centre from anywhere on it, a cylinder's axis points, the hole of a notched (threaded) rim on its axis, Select Other for the part behind, undo / redo, reopen (41) |
| `book_joints_limits` | Flip, Preview Motion, With All Limits, Rest after a drag (twice, and after reopening), undo / redo; an animation stopped at any moment of its swing puts the part back exactly (the cause of CI's `vex_shaft` flake) (71) |
| `book_joints_motion` | Link with Same Joint (a screw: animate, drive, reverse), a four-bar loop dragged, Animate Joint and Animate Joint Relationships, a refusal, reopen (87) |
| `book_joints_survive` | two joints made by clicks, then the part edited: a fillet, a higher block, the hole widened and moved, a chamfer and a rename, the body moved to another component, the marker rolled back and forward (a joint made meanwhile goes in at the marker), the hole deleted (the joint says it is lost, nothing jumps), Edit Joint picks the side again, undo / redo, reopen (90) |
| `book_joints_ground` | with "First component Ground to Parent" on: the first component is grounded; a drag of it is refused with the reason; J with it picked first ungrounds it and moves it (Cancel and Ctrl+Z ground it again); a grounded second component keeps its ground; As-built Joint ungrounds nothing (60) |
| `book_joints_study` | Motion Study's graph, Enter setting a point (value box, Step box), a click on a joint's line, Play; the browser rows of components inside a subassembly in As-built Joint and Rigid Group (57) |
| `joints_chain_lock` | a chain of three arms dragged by its end (it stays under the mouse, one undo step), Lock / Unlock, what a locked joint refuses, reopen (43) |
| `tangent_cam` | Tangent Relationship by clicks: a follower on a cam driven, dragged, pulled, flipped, suppressed, reopened, deleted (65) |
| `pushing_contact` | two blocks on one wall: without contact one goes through the other; Enable All Contact: dragged and driven, it pushes the other along; dragged back, the other stays; undo, Cancel (20) |
| `four_bar_clicks` | a four-bar linkage put together by clicks from bars lying about, pulled aside, a last joint that cannot hold (the names, OK refused, Cylindrical, the Flip hint), dragged, a longer rod, reopened, driven (61) |
| `position_question` | the question before Create Sketch, Offset Plane and Combine: Cancel, Revert, Capture Position (23) |
| `joints_limits_drag` | Edit Joint Limits: the angle handle on the axis; tick Maximum, drag the disc to 90 (the block turns, Maximum follows, a ghost); tick Minimum, drag to -45 (two ghosts); OK keeps both, no ghost left, Ctrl+Z; again: drag the block itself to 60 (Maximum and the handle follow, not a new pick), Cancel puts it all back (48) |

