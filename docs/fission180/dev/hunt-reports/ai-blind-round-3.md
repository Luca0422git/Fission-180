# Blind round 3 of the AI connector (2026-12-22, commit 633133d63c, tool search)

Eight fresh readers, each with only the connector and one task (`tools/fission180/ai_try.py`,
`docs/fission180/dev/ai-try.md`): the tasks that cost most in round 2. All eight parts are right.

(The first score called the jar lid wrong. The lid is right, the check was not: FreeCAD's quick
bounding box is 17.7 mm high for this 15 mm lid, and the check looked for the opening there. The
checks take the exact box now.)

| calls | round 2 | round 3 |
|---|---:|---:|
| lid box | 91 | 32 |
| hinge | 70 | 27 |
| winch | 68 | 29 |
| inches | 36 | 22 |
| tin box | 32 | 21 |
| jar | blocked | 80 |

(One run each, so small differences say nothing. The jar's reader waited for Fission 180 for 812 of
its 1,000 seconds: turning the neck through the lid's modelled thread, twelve times.)

| task    | version    | tools  | solved | checks | says | wrong, said fine | calls | refused | searches | characters read | of it at the start | written | picture tokens | s in Fission 180 | s in all |
|---------|------------|--------|--------|--------|------|------------------|-------|---------|----------|-----------------|--------------------|---------|----------------|------------------|----------|
| drawing | 633133d63c | search | yes    | 8/8    | done |                  | 14    | 0       | 1        | 51314           | 13909              | 1013    | 9166           | 7.5              | 48       |
| hinge   | 633133d63c | search | yes    | 7/7    | done |                  | 27    | 1       | 2        | 47375           | 13909              | 2366    | 1229           | 8.2              | 55       |
| inches  | 633133d63c | search | yes    | 8/8    | done |                  | 22    | 1       | 2        | 51210           | 13909              | 3609    | 1229           | 8.8              | 73       |
| jar     | 633133d63c | search | yes    | 7/7    | done |                  | 80    | 4       | 8        | 127870          | 13909              | 26303   | 7173           | 812.5            | 1000     |
| lidbox  | 633133d63c | search | yes    | 8/8    | done |                  | 32    | 1       | 5        | 90258           | 13909              | 9905    | 1229           | 32.7             | 190      |
| shelf   | 633133d63c | search | yes    | 7/7    | done |                  | 16    | 1       | 1        | 71965           | 13909              | 3463    | 3078           | 28.7             | 118      |
| tinbox  | 633133d63c | search | yes    | 7/7    | done |                  | 21    | 0       | 3        | 63052           | 13909              | 3837    | 2189           | 63.5             | 137      |
| winch   | 633133d63c | search | yes    | 10/10  | done |                  | 29    | 2       | 4        | 103040          | 13909              | 8367    | 6246           | 24.9             | 171      |

What misled them or cost calls (the numbers of calls here are the readers' own, a batch counted
once). Being fixed on next/ai-slim (texts, answers, plan), parity/drawings (the sheets),
next/sheet-metal (the shelf's flat piece) and next/thread-fit (the jar's thread):

- hinge (27 calls, 2 loads, 1 error, said done; round 2: 70 calls): joint position on the pin
  refused: "position must be on one of the two components (Leaf B, Leaf A), not on Pin" (could name
  the fix: Leaf A's bore, same axis); plan_approach "None of the usual questions is open" though
  which leaf stays was open; driving back 180->0 says "turned 180 degrees about [0,1,0]" like
  closing; query_geometry at 0: "The body is moved: add body_placement" though the placement is
  zero; timeline shows "Angle Max 180", not the minimum 0; plan's load list leaves out activate (its
  press_pull line needs it), run_steps, query_geometry, check_design; import answer only "Its id is
  'Component'" + names: part ids + round faces (diameter, count, axis) would save 4 calls;
  as_built_joint schema: one line which way a positive angle turns; no advice for a second part that
  stays with the grounded one (rigid joint / group); nothing says how the person moves the joint in
  the window, or whether to save.
- tinbox (17 tool uses, 0 failed, done; round 2: 32 calls): inspect_design/get_step: "fixed 40.2 mm
  off XY (edit_step offset moves it)" though it follows ".AttachmentOffset.Base.z":"box_height +
  lid_lift" (3 calls lost; better "40.2 mm off XY = box_height + lid_lift"); query_geometry along
  [1,0,0] on planes returned the 10 faces that contain X, not those facing X (text does not say); no
  answer gives the smallest gap per body pair (check_design / interference): 3 calls; new_component
  "with its own body" + flange new_body: does an empty body stay? (no; one sentence); both flat
  patterns "Flat Pattern", no name argument; plan has no step for parameters, pictures, saving:
  design ended unsaved without a warning; "a side of 12 mm": plan's flange step should say datum
  outer when outside sizes are given. Good: the lift hint.
- lidbox (20 tool uses, done; 1 refused run_steps): create_sketch help "A number may be a parameter
  or formula as a text" does not exclude arcs; refused "segments[3].arc must be five numbers [cx,
  cy, r, a0, a1]" (accept formulas in arcs, or say plain numbers); polyline answer "arm.y1 34,
  arm.y2 31.5251" with no "(= box_h)" though rect and circle show it; inspect_design "fixed 34 mm
  off XY (edit_step offset moves it)" though the offset is box_h (same as tinbox: FIX);
  as_built_joint answer: one line "the person can drag Lid; it stops at its limits" (3 calls lost);
  plan's load list leaves out run_steps, set_parameter, fillet, shell and never names
  recipes/hinged-assembly.md; no recipe for a real hinge (knuckles, pin, clearance, opening
  direction); extrude "A join or cut acts on the shown bodies it reaches": say whether a join in the
  active component can merge with a touching body of another; which way the lid opens only told
  after the joint.
- drawing (13 calls, 0 errors, done): plan's route "create_drawing -> add_drawing_view ->
  add_drawing_dimension -> add_drawing_annotation", args {}: one call does it (automatic: true,
  dimensions: true, sheet A4 from the request): the route should give those arguments; type auto
  "every size a workshop needs" wrote "2x ⌀8" without THRU though the hole's extent is all; the
  automatic "2x ⌀8" text sat across the top view's outline and neither create_drawing's nor
  edit_drawing_dimension's answer said so (2 edits, 2 pictures): place it free, and say the text box
  / what it touches; automatic views without centre marks on holes; the answer of edit_drawing_view
  does not say marks were added; get_drawing picture: true always returns the whole JSON too
  (picture only?); plan's title block default "the design's name and material" against
  create_drawing's "MATERIAL stays empty" (the second is right); say whether the drawing is saved
  with the design; general tolerance / surface finish not mentioned anywhere.
- winch (done; six parts, crank turns shaft and drum, A4 1:2 with parts list): "fixed -38 mm off YZ
  (edit_step offset moves it)" again (third reader: FIX FIRST), and create_sketch's answer never
  mentions the offset's formula; run_steps "$4" of a joint: "step 4 made nothing to use as $4"
  though the answer says "Its id is 'Joint004'" (BUG); copy_component takes a formula for dx,
  answers "NOT following its parameter: dx (...) was worked out once", its hint "If list_parameters
  (model: true) lists that size" leads nowhere (only "Index (d5) 0"), and edit_step says "Fission
  180 cannot edit a Part step here." without another way: so changing upright_gap puts the second
  upright in the wrong place (BUG: a copy's move should follow its formula, or the answer names the
  way that does: a new component from the same sketch, a rectangular pattern, a joint offset); the
  plan never names the parts list though asked, nor copy_component for two equal parts, material,
  saving; no answer says which folder a design without a named folder goes to.
- (the drawing's three findings are with the drawings helper: automatic scale 1:4 where 1:2 fits,
  views outside the frame, balloons on the front view)
- inches (22 calls, right at call 3; done): "fixed 9.525 mm off XY (edit_step offset moves it)" for
  offset "plate_thickness": FOURTH reader; calls 9-22 were spent on it (check that it really
  follows; create_sketch's answer must say "offset 9.525 = plate_thickness"); edit_step flip: after
  the slot sketch's offset went to 0 the cut had turned itself round unannounced ("2. Edit
  Sketch3."), flip: true then turned it away ("Extrude2 cuts nothing now"), flip: false "No change:
  already has these values", stored value read "flip": false while the cut worked: flip should mean
  ONE thing (the direction, as in extrude), the answer says which way it goes now; measure with
  count 2 stopped run_steps "the selector must pick one element, got ['Face9','Face10']" (text: each
  pick one element; or take two); "1. Edit Sketch2." does not say what changed (old -> new); plan
  ignored "everything in inches": new_design args {} without units: in, no slot, no chamfer tool,
  recipe query "measured old plate drew paper"; in an inch design step answers, dimensions and
  "where" lines are mm only: give both; parameters read "0.265625 in", never 17/64 (what the person
  measured); nothing says the design is unsaved.
- shelf (done, 1 failed call; sheet metal's own findings are with the sheet-metal helper): base
  flange on XZ goes to -Y though the instructions say "XZ (Front, plus is +Y)", flange help "side1
  (up from the sketch, default)" and the sketch answer "an extrude goes +Y"; the failed edge point
  "no straight edge through [75, 2, 0]" could name the nearest sheet edges; inspect_design says a
  wall hole's x "0 to 150" where the hole's own answer said 0 to 2; the connector text gives the
  planes but not their sketch axes (XZ = X/Z, YZ = Y/Z); plan's load list leaves out run_steps,
  render, check_design, save_as; sheet_metal_rule prints the whole rule (20 fields) when two were
  set; the plan's sheet route ends at the DXF though the person asked to SEE the flat piece (render
  {"of": "FlatPattern1"}); plan's questions skip load, depth, number of pieces; its size default "a
  sensible size for what it is" has no numbers.
- jar (done; lid with ribs and M64x4 thread; thread fit's own findings are with the thread-fit
  helper): BUG: "geometry[0].polyline has no area: its points are all in one line" refused 3 times
  for a polyline whose every coordinate is a formula (the pre-check does not work formulas out);
  edit_step took thread_class "loosest" with "Done ... size and place are as before" and stored it
  (refuse, name the valid ones); check_print "needs support ... with its +Y side up" for a lid: the
  thread's own flanks (say it is a thread; say no wall is under min_wall); plan_approach did not
  take "screw on" / "ribs all around" (offered rectangular_pattern, hole, new_body); long run_steps:
  ~16 repeated calls only to wait ("Not finished yet ... Call it again with the same arguments"),
  often at "making a selector for each of the faces": interference needs a short answer without face
  refs, and a time warning before; run_steps "Not in it: deleting" overlooked: name delete_parameter
  in the refusal's fix before the run; press_pull took "-thread_play" but "NOT following its
  parameter"; get_timeline shows "Offset": 0 for Thread1.
