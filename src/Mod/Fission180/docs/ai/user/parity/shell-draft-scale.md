<!-- A copy of docs/fission180/parity/shell-draft-scale.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Shell, Draft and Scale (outline 7.6)

Source: Fusion's documented behaviour (its Shell reference: Inside/Outside Thickness,
Direction Inside/Outside/Both, Shell Type sharp or rounded) and everyday use. Not yet checked
against Luca's own screen captures (outline 2.4). Implemented in
`src/Mod/Fission180/fission180/`: `shelling.py` + `shell_ui.py`, `drafting.py` + `draft_ui.py`,
`scale.py` + `scale_ui.py`, with the shared dialog base `pickpanel.py` and `follow.py` (later
steps keep their faces). Status: **first pass + QA pass (2026-10-11), not yet signed off**.

## Values past what fits stop at the limit (Luca's decision, 2026-10-21)

**This deliberately differs from Fusion.** Fusion refuses a value that does not fit (a
radius too big, a wall too thick, an angle too steep) with an error, and the dialog waits
until a smaller value is typed. Luca (2026-10-21): "limit edits to stop at that limit, so if
I want to chamfer something to the max I can quickly drag it without having to type
whatever obscure value the error spits out", and "add the functionality to any tool that
can give that sort of error". So in Fission 180 (shared helper `fission180/value_limits.py`):

- an arrow (or disc) dragged past the limit stops there, like the end of a slider; the
  preview shows that result and a blue note under the message says "Largest that fits
  here: 3.47 mm" ("Furthest that fits here" for a limit on the other side: a push into the
  part, a negative angle); OK works at once;
- a plain number typed past the limit is set to it and the note says so: "5 mm does not
  fit: limited to 3.47 mm" (the box keeps what is being typed and shows the limit once it
  is left);
- the limit is found once (a time-budgeted bisection), rounded toward the safe side to the
  box's precision (0.01 mm, 0.1 deg) and built once more to be sure; it is kept for the
  inputs it was found for (the part, the picks, the other values), so a drag never runs a
  search on every mouse move;
- several values typed one right after the other (Shell, Both: Inside Thickness 50, Tab, and
  Outside Thickness 2; Draft, Two Side: Angle 85, Tab, and Angle 2 5 before the preview
  caught up: the first box kept its number, the red text stayed and OK did nothing; the race
  the Fillet / Chamfer dialog had, 2026-12-16): every value edited since the last preview
  that worked is held at the largest that fits, one at a time in the order they were typed,
  each found with the other values as they are now (when none fits with the others as they
  are, the first is found with the others as they were in the last preview that worked, then
  the next with it held), whatever the time between the two; the blue note names each value
  held when it is not the one typed last ("Angle: 85° does not fit: limited to 80.5°");
- when no value typed fits at all, the refusal stays, naming what does not fit, and OK is
  greyed, with that reason as its tooltip, until something is changed (typing in a box gives
  it back at once; a value from a formula keeps OK, which says why it waits, below);
- a value from a formula or parameter ("width / 2") is never rewritten: the dialog keeps
  the explanation, with "Largest that fits here: ..." added, and OK waits.

In these dialogs: Shell (Inside and Outside Thickness, also with other bodies), Draft (Angle
and Angle 2; Draft's own 89.9 degree stop stays; the handle stops at the steepest angle
the faces take). Scale has no such limit. Scenario `limits_shell_draft`; `shell_draft`,
`shell_draft_qa_*`, `draft_curved` updated; `shell_typing_race` and `draft_typing_race`
(two values typed one right after the other; Shell also with a kernel that fits nothing).

## Behaviour spec: Parting Line, Two Side / Symmetric, several bodies, sketches (modify-2, 2026-10-14)

Sources (A = Autodesk help or API reference; F = Autodesk Community forum; G = guess, to be
checked against Fusion):

1. Autodesk help, Draft reference (`SLD-REF-DRAFT`)
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-REF-DRAFT.htm): Type Fixed
   Plane / Parting Line; Parting Line: Fix Parting Line with Draft Sides One Side / Two Side /
   Symmetric (Angle 1, Angle 2), Move Parting Line with Direction Angle Above / Below / Both
   and Fixed Edges.
2. Fusion API, `DraftFeatureInput` (`setSingleAngle`, `setTwoAngles`, `isTangentChain`,
   `isDirectionFlipped`; symmetric: "the faces are split along the parting plane and drafted
   independently using the same angle")
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_DraftFeatureInput.htm),
   `PartingLineTypes`
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_PartingLineTypes.htm).
3. Autodesk Community, "Closed parting line generation discussion"
   (https://forums.autodesk.com/t5/fusion-360-feedback-hub/closed-parting-line-generation-discussion/td-p/9067940).
4. Autodesk help, "Scale components, bodies, or sketches"
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/GUID-D3F6F79B-1498-48B3-B98C-7D57B620005A.htm)
   and the Scale reference (`SLD-REF-SCALE`); Fusion API `ScaleFeatureInput`
   (non-uniform scale is not allowed when sketches are among the input entities)
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/ScaleFeatureInput.htm).
5. Autodesk Community, "Scale an entire sketch?" (an Autodesk team member: select the sketch
   node in the browser as the object, a default point is given, Point select picks another)
   (https://forums.autodesk.com/t5/fusion-design-validate-document/scale-an-entire-sketch/m-p/9486135);
   "Non uniform scale missing"
   (https://forums.autodesk.com/t5/fusion-support/non-uniform-scale-missing/td-p/9331453).
6. Autodesk help, Shell reference (Faces/Body selection) and the Fusion part-modelling course
   (https://app.learn-one.autodesk.com/learn/ondemand/curated/part-modeling-fusion-360/1LuvJoGK6tGIzuv0tQrbBz);
   Autodesk Community "Hollowing / Shell a complex Body"
   (https://forums.autodesk.com/t5/fusion-design-validate-document/hollowing-shell-a-complex-body/m-p/10835233).

| # | Fusion | Fission 180 | Source |
|---|---|---|---|
| D1 | Draft Type: Fixed Plane or Parting Line | Same (a Type drop-down at the top) | A (1) |
| D2 | Parting Line: Pull Direction (a plane or flat face), Parting Tool (a plane, a flat face, edges, sketch curves), Faces | Same three boxes, in that order: after the pull direction the Parting Tool box takes the clicks, then the Faces box. A construction plane's or an origin plane's browser row works as the parting tool, and so does a plane of another component, moved or turned, for both boxes (2026-12-22; that Fusion takes one: **not confirmed**) | A (1, 2) |
| D3 | Fix Parting Line: the faces turn about the parting line, which stays where it is | Same: each picked face is split at the parting line; every piece turns about where it meets the line | A (1) |
| D4 | Move Parting Line (the line moves, Angle Above / Below / Both, Fixed Edges) | Listed but greyed, with the reason in its tooltip (the draft would have to add a step face where the line moved: OpenCASCADE's draft cannot) | A (1); limit: kernel |
| D5 | Draft Sides One Side: only the pull side of the parting line is drafted | Same | A (1) |
| D6 | Two Side: both sides, Angle 1 on the pull side, Angle 2 on the other, each leaning away from the line | Same (Angle 1 / Angle 2 fields; Angle 2 shows only for Two Side) | A (1, 2) |
| D7 | Symmetric: both sides, one angle | Same | A (1, 2) |
| D8 | Draft Sides also for Fixed Plane (the plane splits the faces) | Same: Two Side / Symmetric on a Fixed Plane split the faces at the plane | A (2) |
| D9 | OK without a parting tool | Refused, the dialog says the parting tool is missing | G |
| D10 | One Draft over faces of several bodies | Same: a face of another body joins the step; that body gets a hidden step (the Draft's follower) that drafts its faces with the same pull direction, parting tool and angles; undo, the timeline's Delete, suppress and the marker treat them as one step | G (Fusion features act on several bodies) |
| S1 | Shell: faces of several bodies (or several bodies) in one Shell | Same: clicking a face of another body adds that body to the step (its own hidden step, same thicknesses and type); clicking its last face again drops it. The selection box says "N faces + K other bodies" | G (6) |
| S2 | Scale: several bodies in the Entities box | Same: every clicked body is scaled by the same factor about the same point (one step, hidden steps in the other bodies). After the first body the Point box takes the next click (as before); click the Entities box again to add bodies | A (4) |
| S2b | Scale: a component (G-50, 2026-12-22). Fusion's help: "scale components, bodies, or sketches"; its forum: components only in a design without history; its API: not with non uniform factors | A component's browser row in the Entities box takes every body in it, nested components too, in every design (more than Fusion allows, on purpose); one Scale step about one point, so the assembly grows as it stands. Uniform only. A linked copy picked: its original is scaled. A linked copy inside keeps its distance (`modify_bodies.ScaleCopyFollower`); its original outside the picked component: refused with the reason. A component's own origin stays where it is; a part moved afterwards moves as it is | B |
| S3 | Scale: a sketch (its browser row, or the sketch selected before Scale) | Same: the sketch's curves are scaled about the point (the sketch's own origin until a point is picked) in its own plane; its driving dimensions are scaled with it, a dimension that follows a parameter keeps its value (the dialog says which). The step is a "Scale" item in the timeline; editing it scales from the sketch as drawn; deleting it puts the sketch back | A (4), F (5); point default G |
| S4 | Scale Type Non Uniform with a sketch | Refused with the reason (Fusion scales sketches uniformly) | A (4) |

## Shell (MODIFY > Shell)

| Fusion | Fission 180 |
|---|---|
| Shell with nothing selected: the dialog opens and waits for faces or a body | Same. (Before, FreeCAD's Thickness ran and printed "Base feature's TopoShape is invalid".) No solid in the design: a note next to the mouse says to make one first |
| Click faces to take them away, click one again to drop it; faces (or a body) selected before pressing Shell are taken at once | Same. The part before the shell is shown see-through with the picks highlighted, the result solid inside it |
| Pick the body: it becomes hollow (a closed wall, a void inside) | Same: click the body's row in the browser (or select it before Shell). The selection box says "Body" |
| Tangent Chain (on): faces that continue a picked face smoothly are taken too | Same (`shelling.tangent_faces`). Where it takes more faces than are left (the top of a box with rounded top edges takes the rounds and the sides: only the floor stays), the dialog says so and how to take only the clicked face |
| Inside Thickness / Outside Thickness, Direction Inside / Outside / Both (both fields for Both) | Same, default 1 mm each, Inside |
| Shell Type: sharp or rounded corners where walls meet outside the part | Same: Sharp / Rounded |
| Sharp where the kernel cannot build sharp walls | Inside walls on a part with no inside corner are the same with either join: when the sharp join gives up, the rounded one is built (the same solid; a half pipe open at its flat side, a drafted box with rounded top edges open at the bottom), by Fission 180's own shell step (2026-12-17 bug hunt). Otherwise the dialog says "Sharp corners cannot be built here ... Choose Shell Type Rounded" and OK waits; nothing wrong is made. FreeCAD's sharp join (Thickness, Join Intersection) gives some parts back unshelled, "valid" and without an error (found by plastic-1): `shelling.build` treats a wall that comes back as the part itself as a failure. Scenario `shell_draft_qa_sharp` |
| A box with rounded edges, open where a round meets the opening smoothly (rounded top edges, the flat top or the bottom taken away: the everyday enclosure) | Built, like Fusion. OpenCASCADE's thick solid gives up there (every wall was refused as "too thick", even 0.5 mm); Fission 180 cuts the same walls out of the part: the part shrunk by the wall, plus the slab between the opening and the shrunk face (exact when every edge of the opening meets a round smoothly or a side wall square and outward; `shelling._rim`), by its own shell step. A wall at least as thick as the rounds is built with sharp inside corners, as in Fusion (`shelling._without_rounds`: the shell of the part without those rounds, kept where the part is; OpenCASCADE is never asked to offset such a round, which froze or crashed FreeCAD); also a hollow body. Outside walls with sharp corners over rounds (where OpenCASCADE's sharp offset gives up) are the part grown without its rounds, the rounds put back at r + t (`_sharp_outward`), cut flush with the opening; a hollow body just under the rounds' size (2.99 mm under 3 mm) gets its 0.01 mm inside round the same way (`_inward_rerounded`) (2026-12-18). Tangent Chain (on, as in Fusion) also takes the rounds and the sides beyond them: the refusal then says so and to turn it off. Scenario `shell_rounded_box`, golden `shell_rounded_box_open_top/bottom`, `shell_drafted_rounded_open_bottom` (2026-12-17 bug hunt) |
| Blue arrows to drag the thicknesses | Same: on the rim of the first opening, on the side turned toward you (also on a round rim), or on the face turned toward you for a hollow body; drawn over the part and grabbed where they are seen (also inside the see-through part). Dragged through the surface: the thinnest wall; the arrow stays after a 0 or a typo |
| A cup (round part) with a 1 mm wall | Works. (Before the QA pass every wall of a round part drawn on screen was refused as "too thick": FreeCAD's box of a drawn cylinder is a little too small) |
| A wall too thick: the dialog says so and OK waits | **Differs (Luca, 2026-10-21):** dragged or typed, the wall stops at the thickest that fits (the arrow too) and the note says so; OK works. A wall from a formula is explained with the thickest that fits, and OK waits. Nothing in the Report view |
| A wall thicker than a round part's radius (a cup, a hollow cylinder) | **Differs (Luca, 2026-10-21), as above:** it stops at the thickest that fits, the radius (a cup of radius 10: "30 mm does not fit: limited to 9.99 mm"). Until 2026-12-16 OpenCASCADE's wall turned inside out passed as a valid solid (a 12 mm wall came back as a hole of radius 2 on the other side of the axis: walls 8 mm thick), so 30 was held at 19.99 mm, a side wall 0.01 mm thick. `shelling.thin_spot` now measures every new corner and edge of a wall against the part's surface: a wall thinner anywhere than asked is too thick. With Both each wall is checked on its own (an inside wall that filled the part was hidden by the outside one). Scenario `limits_shell_draft` (the cup) |
| A part whose curved side ends at a flat one (a half-round block, any curve closed by a line and extruded, a post with a flat, a slanted cut part way) | Built (2026-12-21): OpenCASCADE's offset gave up at every thickness, left half of a post solid without a word, or crashed FreeCAD (a half-round block, a wall too thick); the curved faces are split in two first, and every wall is measured (`shelling._by_splitting`, `misplaced`). Still refused: an outside wall on a post with two flats that meet in an edge, a cone with a flat opened at its foot |
| An outside wall with sharp corners on a tapered part (a drafted box, a cone) | Built (2026-12-21): it was refused at every thickness, because its corners reach further out than the wall is thick (`shelling._corner_reach`) |
| A wall too thick, asked by the AI (Fusion: an error) | Refused with the largest that fits ("Largest thickness that fits here: 9.99 mm"), the design left as it was. Until 2026-12-16 the AI's shell with faces and a thickness built FreeCAD's Thickness without the dialog's checks: 30 mm inside a block 60 x 40 x 10 open at the top answered "Done" and left a broken solid 30 mm high in the design. Headless `shell_walls` |
| Parameters and formulas in the fields | Same (`wall`, `wall * 2`): stored as an expression, the shell follows the parameter |
| Edit by double-clicking the timeline; Cancel / Esc / Ctrl+Z leave the part as it was; one undo step | Same; Esc while dragging an arrow too |
| Later steps survive an edit of the shell (a sketch on its floor, a boss, a Press Pull on its wall) | Same, also when the edit changes how the shell is made (Inside to Both, faces to body): the later steps keep their faces (`follow.py`, golden `sf_shell_swap_presspull_follows`, `sf_shell_both_edit_presspull`) |
| Change Parameters lists the shell's thicknesses | Same (also for Fission 180's own shell: the thicknesses its Direction uses) |

Which feature is made: faces taken away with Inside or Outside is FreeCAD's own
`PartDesign::Thickness` (Join "Intersection" = sharp, "Arc" = rounded, Reversed = inside). A
hollow body or Both is Fission 180's `ShellFeature` (a `PartDesign::FeaturePython`), because
FreeCAD's Thickness copies the part unchanged when no face is taken away and has only one
thickness. Editing switches between the two when needed; the step keeps its place and name and
later steps move over to the new one.

## Draft (MODIFY > Draft), type Fixed Plane (Parting Line: D1-D10 above)

| Fusion | Fission 180 |
|---|---|
| Draft with nothing selected waits for the Pull Direction: click an origin plane or a flat face | Same: the box is called Pull Direction; the big origin squares appear (like Create Sketch) while it is blue; origin planes from the browser work too. A flat face clicked first becomes the pull direction (its x clears it) |
| The pull direction is shown as an arrow; clicking it, or the flip button, flips it | Same (blue arrow beside the part, so it never covers a face to click; the ⇅ button). Out of a picked face, along an origin plane's normal |
| Then the Faces box takes the clicks; click a picked face again to drop it; Tangent Chain | Same. Faces that cannot be tilted (parallel to the plane, faces that do not run along the pull direction such as a sphere or a round face lying across it) do not light up |
| In the Faces box a construction or origin plane is not a face: a click on a face behind a plane drawn in front of the part takes the face; the Pull Direction box still takes planes | Same: `draft_ui.DraftPanel.allow` lets planes through only while Pull Direction is blue (the plane chosen stays shown selected); `selection_ui._behind_glyphs` gives the click to the face behind. Before, the plane became the pull direction (known issue "Construction geometry can be in the way"). Scenario `construction_click_through_draft` |
| Curved and free-form walls are drafted too: the side of an extruded spline or ellipse, round walls, and tangent chains mixing flat, round and spline walls (Luca confirmed in Fusion, 2026-10-20) | Same (2026-10-20, branch `experimental`): every face that runs along the pull direction lights up and is drafted. A tangent chain stays tangent (a rounded rectangle keeps its 10 faces); a free-form wall's corner with a face that is not drafted is finished like a flat one (that face is extended or trimmed to meet it) |
| Angle field and an angle handle; positive angles make the part narrower toward the pull direction | Same; the curved blue handle sits on the drafted face's continuation beyond the plane, outside the part, so it can always be grabbed |
| Any plane is the fixed plane: a face of the part, an origin plane, a construction plane; the faces turn about the line where they meet it, extended when the plane does not reach them | Same (2026-12-17, Luca: the XY plane "refuses to draft" a prism standing on a base, the base's top face worked): an origin or construction plane gives the same solid as a flat face in the same plane (the XY plane under a base = the base's bottom face with the pull flipped). Where a corner of the drafted faces sits on another face's edge (the prism's corner on the base's rim), turning about a line away from it moves the corner off the rim: OpenCASCADE's draft cannot add the edge that needs, so Fission 180 drafts the part slab by slab (cut across the pull at the faces' corners, each slab drafted, joined again) and the step is its `DraftFeature` |
| An impossible draft is explained in the dialog | Same ("cannot be tilted this far"); FreeCAD's Draft often fails without any text, or skips a face silently (both caught) |
| A round face drafted in so far that it would close to a point before its far end (a boss's side, a hole drawn closed) does not fit | Same (2026-12-17): refused like any angle that is too steep ("a round face would narrow to a point before its far end and open out again past it"), so a dragged or typed angle is held just short of the point, where the live picture stops too. OpenCASCADE went on through the point and made an hourglass (two cones meeting at a point) that it calls a valid solid; every way the draft is built (FreeCAD's Draft in the document, the throw-away trials of the limit search, the slab-by-slab draft, Two Side / Symmetric / Parting Line) is checked for a face running through its cone's point (`drafting.past_point`). Flat walls past where they meet were already refused by OpenCASCADE |
| A fixed plane the faces do not cross (XZ or YZ for upright walls) | Refused with why: the faces lie far off the pull direction (60 degrees for a hexagonal prism's slanted sides about YZ) and a draft sets each face's angle to the pull, so they would have to turn that far; pick a plane the faces cross. Not a limit (no smaller angle helps); before, "cannot be tilted this far: try a smaller angle" even at 1 degree. Where OpenCASCADE builds such a draft anyway (the triangle's front and right sides about YZ: the right side turned 62 degrees about where its plane meets YZ, its neighbours stretched to meet it, a wedge 11 times the part), it is no draft: refused with the same words when the volume changes more than 4 times the most a turn of those faces about their hinge lines can change it (2026-12-18). **Guess**: Fusion's own words for it are not known |
| A wall drafted so far that it runs past the chamfered or rounded rim at its end (a hole's chamfer) | Refused as too steep, saying why ("would run past the chamfered or rounded rim at its end, which cannot be rebuilt around the drafted face"); a smaller angle that stays inside the rim builds (the chamfer trimmed by the wall). **Gap**: Fusion probably swallows the rim (not measured). Cutting the region the wall sweeps gave the exact result for a round through hole, but no rule for where that region must stop (a blind hole's floor, a boss's top) is built, and draft_walls' and the slabs' corner rules both leave a lip |
| A prism's foot drafted out past the rim of the face it stands on (the walls turning about a plane below the foot) | Builds, the foot overhanging the rim (2026-12-17). FreeCAD's Draft refuses it (or gives a broken solid without a word); wherever it does, Fission 180's own draft is tried (`drafting.trial`, the preview, the step: the same choice) and the step becomes its `DraftFeature` when that builds. A part FreeCAD's Draft builds costs no extra build |
| A draft step stays right when an earlier step changes | Same (2026-12-17): a step made by FreeCAD's Draft that an earlier change breaks (it fails, or gives a broken solid: the base made thicker so the prism's foot now passes the rim) becomes Fission 180's own draft after the recompute where that builds it (`drafting.mend`, from `timeline_ops.settle`, a dialog's undo step, the AI's edits), keeping its name, label, place in the timeline, the steps on it and expressions naming it; in the edit's own undo step when there is one, else in an undo step "Draft" of its own right after the edit's. Ctrl+Z then gives the broken step back and it stays so (nothing is mended while Ctrl+Z has stepped back), Ctrl+Z again takes the edit back, Ctrl+Y gives both back. Where Fission 180's own draft cannot build it either and FreeCAD's step looks fine (a broken solid or an hourglass, "Up-to-date"), the step shows its error: red in the timeline with the reason, the part passed on undrafted (2026-12-18) |
| Works on any body | Same: the first click on another body moves the dialog there |
| Edit from the timeline, Cancel, Esc, Ctrl+Z | Same |

Built on FreeCAD's `PartDesign::Draft` (NeutralPlane = the picked plane, PullDirection empty,
Reversed worked out from the pull direction) for planes and round faces about the pull
direction. OpenCASCADE's draft (`BRepOffsetAPI_DraftAngle`) cannot tilt any other face ("Failed
to add some face for drafting, skip"), so curved walls go to Fission 180's `draft_walls.py`: the
wall's cross-section on the fixed plane stays where it is and the drafted wall is the ruled
surface through it whose rulings lean by the angle (a plane for a straight wall, a cone for a
round one, a ruled B-spline otherwise); the thin slab next to the wall is split by that surface,
the material between the old and the new wall is taken away or added (one cut, one fuse), and
the corners where a wall ends are finished against the next face (outside corner: filled up to
the next face as drafted; inside corner: trimmed at it). Walls touching such a wall are drafted
with it, so a tangent chain stays tangent. A draft with such a wall is Fission 180's `DraftFeature`
(Fixed Plane / One Side included). Parting Line, Two Side and Symmetric are
Fission 180's `DraftFeature` (`PartDesign::FeaturePython`, `drafting.py`): the picked faces are
split at the parting line (`generalFuse` with the plane or the parting curves swept along the
pull direction), and every group of pieces that turns about the same line is drafted by
FreeCAD's own Draft in a hidden throw-away document. Two Side and Symmetric (and a Parting Line
that is a plane) cut the part in two at the plane instead and draft each half on its own, the
halves joined again (`drafting._by_halves`): drafted one after the other on the whole part, the
second side's surface had to meet the first side's, and for a round face (two cones mirrored
about the plane) OpenCASCADE's intersection never came back (a cylinder drafted Symmetric about
its middle froze at 2.5, 13, 27, 40 degrees and more, 2026-12-17). Changing the Type or Draft Sides in an
edit switches between the two features; later steps and the hidden steps in other bodies
move over.

OpenCASCADE's draft only moves the edges a part has; it never adds one. When a corner of the
drafted faces that the draft moves (it is off the fixed plane) is shared by more than three
faces (a prism's corner on the rim of the base it stands on), `drafting._native_breaks` tries
OpenCASCADE's draft of the whole part once; if that fails or gives a broken solid, the step is a
`DraftFeature`, which drafts the part slab by slab (`drafting._sliced`): the part is cut across
the pull direction at the height of every corner of the drafted faces, each slab holding pieces
of them is drafted by OpenCASCADE about the same line (inside a slab no corner is left between
its two cuts), and the slabs are joined and refined; the join makes the edges the corners need
(the sliver of the base's top the prism no longer covers). It is used only where the slabs meet
as the whole part would: an edge of a drafted face at a cut must border a flat face across the
pull there (the base's top under the prism's foot) or another drafted face; a hole's wall under
its chamfered rim, drafted past the chamfer, got a lip undercutting the wall before (2026-12-17),
and is refused like FreeCAD's Draft refuses it. The same second try serves Two Side,
Symmetric and Parting Line, and every draft FreeCAD's Draft refuses or breaks (a prism's foot
past the rim of its base). The dialog's steepest-angle search builds each angle the way the
step will (`drafting.trial`).

## Scale (MODIFY > Scale)

| Fusion | Fission 180 |
|---|---|
| Scale with nothing selected waits for the entities | Same: click the part (any face) or its browser row |
| Point: the scale point | Starts at the body's origin; click a corner of the part (click it again to go back to the origin), or a point in the browser |
| Scale Type Uniform (Scale Factor) / Non Uniform (X / Y / Z Scale) | Same |
| Drag handle | Blue arrows on the part's far side that move with it (one for Uniform, three for Non Uniform); they can be grabbed again after shrinking the part (inside the see-through part); dragged through the scale point: the smallest factor |
| Later steps survive an edit of the scale (a sketch on the scaled top, a Press Pull), also Uniform to Non Uniform | Same (golden `sf_scale_non_uniform_keeps_faces`) |
| Change Parameters lists the factors | Same (the ones the Scale Type uses) |
| Edit from the timeline, Cancel, Esc, Ctrl+Z | Same |

Built as Fission 180's `ScaleFeature` (`PartDesign::FeaturePython`) in the body's timeline. A
corner used as the point follows edits of earlier steps.

## Known gaps

| Fusion | Why not yet |
|---|---|
| Draft Move Parting Line (Angle Above / Below / Both, Fixed Edges) | Greyed with the reason: the parting line moving needs a new step face along it, which OpenCASCADE's draft (BRepOffsetAPI_DraftAngle) does not make |
| Draft Parting Line that bends inside one face (a 3D curve, or a stepped line crossing one face) | Each piece of a face turns about one line (its longest edge on the parting line); a parting line that is not flat where it meets a face is refused with the reason |
| Draft, Shell, Scale handles for the new options | Angle 2 has no handle of its own (typed in its field); the Angle handle drives Angle 1 |
| Draft of a free-form wall that already leans (drafted before, a tapered extrude's B-spline side, a loft) | Refused with the reason ("only faces that run along the pull direction"): `draft_walls` needs the wall's rulings along the pull direction. Flat and conical leaning faces still work (OpenCASCADE). Fusion's behaviour on these is not documented; a guess would be re-leaning the rulings from the fixed plane |
| Draft of faces that do not run along the pull direction at all (a sphere, a fillet along a top edge, a round face lying across the pull) | Refused with the reason (OpenCASCADE cannot, and they are not walls) |
| A drafted curved wall meeting a sloped or curved top / bottom face | The new material ends square to the wall's own top / bottom edge, not on the sloped face extended: a sliver up to about (draft offset) x (slope) is left (0.2 mm on a 10 mm wall at 5 deg under a 15 deg slope). Flat tops and bottoms (the usual case) are exact |
| A free-form wall's corner with a face not drafted with it | The drafted surface goes on along its tangent past the wall's end (a small flat piece at the corner); Fusion extends the B-spline surface itself (the difference is second order, invisible at draft angles) |
| Rolling the history marker back before a sketch's Scale step | The sketch stays scaled (the step changed the sketch itself; Undo or deleting the step puts it back) |
| A sketch's Scale default point | The sketch's own origin (Fusion gives "a default point", not documented which) |
| Scale of a sketch with projected (external) curves | Its own curves and dimensions scale; constraints to projected curves keep those points on them (the projections follow the part, not the scale) |
| Non uniform scale of round faces | Exact shape, but the faces become NURBS: FreeCAD then measures their volume only to about 1 % and Refine cannot merge flat NURBS faces |
| Sharp shell walls on some parts (a narrow slot open at the side of the part) | OpenCASCADE's sharp (intersection) walls give up where rounded ones work: the dialog says so and suggests Shell Type Rounded (before modify-2 it said "too thick") |
| Sharp shell walls where the sharp join returns the part unshelled and the part has an inside corner | Refused in the dialog with the reason (fix-shell-sharp; a half pipe has no inside corner and is built since 2026-12-17). |
| A shell made with FreeCAD's own Thickness that an edit of an earlier step breaks (a fillet inserted before it by rolling the marker back, rounds edited smaller than the wall) | Like Fusion, the shell still builds: after the recompute the step becomes Fission 180's shell (`shell_rescue`; same label and place in the timeline, later steps moved over), in the edit's own undo step when a dialog is open (one Ctrl+Z takes both); never while Ctrl+Z has stepped back, never when FreeCAD lost the face (`?Face`), never a suppressed step. Before: in error, or the part shown unshelled. Scenario `shell_switch_after_insert`, golden `shell_switch_after_round_edit` (2026-12-18) |
| Per-face wall thickness (outline 7.6 mentions it) | Not in Fusion's Shell dialog; OpenCASCADE supports it but FreeCAD exposes no Python call |
| A corner whose name FreeCAD loses (a Pad's corner after its length changes) | Found again where it was relative to the part's bounding box (`picks.py`, 2026-10-14; before: the corner with the same number, right only while the topology stays) |
| A face of a later step that moved for good (a wall made thicker) | Found again by where it is (same kind, facing the same way, nearest): right for the usual edits; FreeCAD has no history of Fission 180's own features' faces to follow instead |

## Value boxes and typing over the view (2026-10-13)

Every drag handle of this dialog has a value box beside it (`taskui.ValueBoxes`): it shows the
field's text with units, follows the handle, takes a value or formula (Enter = OK, a click away
keeps it), never covers a handle or another box, and goes with the dialog. A digit, minus or
decimal point typed with the mouse over the 3D view goes into the box of the handle last dragged
or hovered (else the main one), with its text selected (`taskui.TypeOverView`; FreeCAD's view
keys 0-6 no longer turn the view while the dialog is open). Which handle a digit goes to is
Fission 180's guess at Fusion's rule.

## Wave 7, the book parity report: Draft's two boxes (branch `sf/book-modify-b`, 2026-11-11)

| What | Fusion (source) | Fission 180 now |
|---|---|---|
| A click on the pull direction's face while faces are being picked | Pull Direction and Faces are two selections of the dialog (**Autodesk**, Draft help: "Pull Direction ... Faces"); that a click for one never empties the other: **Guess** (it is how every Fusion dialog with two selection boxes behaves) | The pull direction stays and the reason is said next to the pointer. Before, the click dropped it and made Pull Direction the active box, so the next face clicked became the pull direction instead of a face to draft: the report's "a face sometimes did nothing" and "cleared the pull direction" (reproduced: `book_modifyb_draft` fails 7 checks without the fix) |
| A picked face clicked again | Deselected (**Autodesk**: clicking a selected entity deselects it) | Dropped: unchanged (the report's "some of my clicks toggled faces off" is this) |
| OK with no face picked | - | Refused with "Pick the faces to draft."; the pull direction stays (it did on 3.3.10 already; checked) |

