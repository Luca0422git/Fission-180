# Report: ai-solid (branch parity/ai-solid)

An AI app making solid parts from what a person really gives it, through the real MCP server
(`fission180-cli mcp --headless`), using only what the connector itself says.

## Next

Round 3 (from the parent session, 2026-12-22):

- [x] 1. "10 longer" on the box and the pulley says what stayed; the spindle's thread made real.
- [x] 2. Other people's designs: own report, `ai-other-peoples-designs.md`.
- [x] 3. Broken designs: ten timelines, same report.

Round 2 (from the parent session, 2026-12-22):

- [x] 1. Outlines the AI draws come fully defined, measured ("Round 2, outlines" below).
- [x] 2. Five harder parts rebuilt from their drawings ("Round 2, five harder parts").
- [x] 3. Habit mistakes refused or said ("Round 2, habit mistakes").
- [ ] After the merge: `make_ai_docs.py` (new arguments: `dimensions`, `path`, picks of sketch lines).
- [ ] Ideas: "Not done" below.

Round 1:

- [x] Eight parts made, rebuilt and changed, on the code as it was and again on the fixed code.
- [x] The general causes fixed, each with a check (`Fission180Tests/headless/ai_solid_check.py`, 138
  checks in 9 s, volumes worked out by hand; `unit/test_ai_solid_freecad.py` runs it).
- [ ] The AI docs must be made again after the merge (`tools/fission180/make_ai_docs.py`): `render` has two
  new arguments. Not committed here, as the brief says.
- [ ] Ideas not started: "Not done" below, the first one first.

## Round 3, the open items

- A side that moves away from posts or a groove near it: "4 centres of Posts stay: 8 from the moved side before, 13
  now". Said only when an outermost side moves and the thing sat within a quarter of the sketch's size.
- The spindle's thread cut for real (`modeled`): 509 mm3 taken, about 500 by hand. A thread that is only drawn says so.
- Everything else of round 3 is in `ai-other-peoples-designs.md`.

## Round 2, outlines

A polyline, segments, lines, arcs, a path: what is plainly meant is held (level, upright, smooth, symmetric
about the origin, equal walls, on an axis) and the rest gets named dimensions (`side.width`, `side.w1`,
`side.r`), told in the answer. A coordinate may be a parameter ("wall"). `dimensions: origin` measures from the
axes (a profile to revolve), `none` leaves the sketch free. FreeCAD's solver confirms each outline; when it does
not agree, none of it is kept. A dimension asked for later takes the place of the outline's own.

The same eight parts and 24 requests, each sent as **one** call, on this code:

| | Round 1, after | Now |
|---|---|---|
| One call, right | 21 | 23 |
| One call, and the answer says what more is needed | 3 | 1 (the bracket's cut that no longer goes through) |

"Make it 10 longer" (new, one call for each part): right for the bracket, hook, bearing block and knob. The
handle and the lever: the outline is longer, and the answer names the foot / hole in another sketch that stayed
behind and the dimension that moves it. The box is longer but its posts stay, and the pulley is wider but its
groove deeper: said since round 3. An AI that uses one parameter for both has none of these.

Found by it and fixed, each with a check:

- A dimension moved its outline and left a hole drawn at the same spot in another sketch behind: "Done". Now said.
- "The sketch was free there" was said of sketches that are fully defined.
- A rebuilt part opened again without the window: "there is no solid yet" (the empty first body was taken).
- On a part begun on the Front plane, a buried hole was not noticed and copies "overlapped" that did not.
- A STEP's plan put a bearing block's holes at a height, not on the feet: 2 mm thicker buried them.

## Round 2, five harder parts

Again made by a script with random sizes nobody looked at, given only as a drawing (views and ordinate
dimensions; the casting with a section). The same model wrote the script, so it knew the kind of part.

| Part | First try | In the end | What was in the way |
|---|---|---|---|
| Spindle: M16 thread, relief, two grooves, cone, bore | exact | exact | the plan did not say revolve |
| Casting: 3 degree draft, hollow, 2.5 rounds on every edge | exact (one name refused) | exact | planned as "make a drawing" |
| Angle block: top leaning 7 and 8 degrees, hole square to it | not possible as Fusion does it | exact | no plane through a sketch line; which way it leans was not said |
| Fork: two arms, one 6 longer with a bigger hole | 0.3 % short: one fillet refused | exact | a selector left its outer filters out |
| Dial: 7 curved slots on an arc, engraved text | text refused, then in the wrong place and size | 0.01 % off, letters of the font | five things, below |

The fork's arms were drawn one by one; mirroring one and then changing the copy was not tried. The spindle's
thread is Fusion's cosmetic one, so "exact" says nothing of the thread's groove.

Causes fixed, each with a check that names the case:

1. **A selector with `any_of` and other filters beside it ignored those filters**, without a word: it could
   round the wrong edges whenever the count happened to fit. They count now.
2. "Spindle from the drawing: ..." was planned as making a drawing. Any thing described with "from the
   drawing" is a part now, also with "engraved"; spindle, axle, bushing plan a revolve; a flange 85 x 58 does not.
3. `construct_plane` / axis / point take a sketch's line or corner, as Fusion does; the answer says where the
   plane goes through and which way it faces. Extrude goes to a construction plane by `{"construct": id}`.
4. `circular_pattern` with an angle and no type means that angle.
5. Text: a sketch may start empty; the sketch itself can be the profile; text runs along a curve (`path`,
   Fusion's Text on Path, which only the window had); the answer says where the letters lie. The
   description said the corner was the top-left: it is the bottom-left, and said so now.

## Round 2, habit mistakes

| Habit | Before | Now |
|---|---|---|
| "Top" is the post's end, not the plate | hole asked at (30, 20) drilled at (10, 20), "Done" | refused: not on that face |
| "Top" finds two faces | "must select one face" | the refusal lists them with their places |
| Sketch or fillet on the wrong top | "Done" | says which face or edges, and that a bigger face lies elsewhere |
| Sketch sides on Front, Right or a face | "Done" | says where (0, 0) is, where x and y go, which way an extrude goes |
| Cut the wrong way | refused already when it hits nothing | the same, and every extrude and hole says what it adds or takes away: "takes away x 12 to 18, y 0 to 5, z 2 to 8" |
| Inches as plain numbers | a 3 x 2 x 0.25 mm plate, "OK" | the answer asks whether inches were meant; a plan for a request in inches says how to give them |

The inch notice is a guess (at most 24 mm long and 1 mm thick, with a sixteenth of an inch among the sizes):
a 3 x 2 x 1/2 inch block passes without it. A cut that hits something, but the wrong thing, is only described.
The part's checker (`check_design`) says nothing of inches.

## How it was tried

A script made eight parts with **random sizes** (nobody saw them), so every size had to be read. The
drawings were made by Fission itself (views, section, ordinate dimensions), the pictures by `render`.
The rebuilds were exported and compared outside the connector (volume, box, faces, shared volume).
The same model made the parts' script and rebuilt them, so it knew what kind of part to expect; the
second round repeated the first one's inputs, its two mistakes included, so its lower number of calls
is partly practice. The times and the wrong results are not.

| Part | Given | Calls (failed) before | after | Seconds before | after | First try before | First try after | In the end |
|---|---|---|---|---|---|---|---|---|
| L bracket, rib | drawing | 55 (7) | 24 (0) | 3.8 | 2.7 | exact | exact | exact |
| V pulley, keyway | drawing | 28 (0) | 24 (0) | 2.3 | 2.4 | 3.9 % short | 3.9 % short, seen in the section picture | exact |
| Electronics box | drawing | 40 (1) | 32 (0) | 7.2 | 5.8 | 1.1 % too much, "OK" | the answer says the slots overlap | exact |
| Bent handle | drawing | 19 (0) | 18 (0) | 0.9 | 1.0 | exact | exact | exact |
| Knob | pictures, 5 sizes | 23 (0) | 22 (0) | 3.3 | 2.7 | exact | exact | exact |
| Wall hook | a sentence | 23 (1) | 20 (0) | 1.2 | 1.5 | exact | exact | exact |
| Lever | STL | 32 (0) | 26 (0) | 118.4 | 4.8 | no plan, 118 invented chamfers | its plan is exact | exact |
| Bearing block | STEP | 46 (9) | 43 (4) | 6.0 | 11.6 | no base read; "fillet of 13" for a 1 mm bevel; never "done" | plan and compare's one call are exact | exact |

"Exact": the same volume (to 0.01 %), box and shape. The 7 failed bracket calls and the 4 of the
bearing block after were my own wrong ids. "Before" the lever also needed a detour the connector did
not suggest for a timeline (convert_mesh first, then start_rebuild on the solid).

The three requests for each part (24: "make the holes fit M5", "2 mm thicker", "round the outside"):

| | Before | After |
|---|---|---|
| Done right at the first call | 14 | 21 |
| Wrong and reported as "Done", with no word | 7: four parts' M5 / M3 holes that became M6, a wall hole that became blind, holes buried in a thicker floor (only check_design told), a foot that moved the whole block | 0 |
| Wrong or incomplete, and the answer says so with what to do | 0 | 3 (blind hole; holes buried in thicker floor; what else moved) |
| Refused | 3 (two selectors; an option the hole tool has) | 0 (one call failed on my own wrong name) |

The buried holes have a cause that was fixed after that round (Fixed 6): they follow now.

## Fixed

1. **"Make the holes fit M5" left them M6 and said Done.** edit_step ignored `size` and a short
   `designation`. Now as the hole tool: "M5", "5" or "M5x0.8"; the answer gives the size ("a clearance
   hole for M5x0.8 (normal fit), 5.5 mm across"); a size on a plain hole, or a diameter on a tapped one,
   is refused with what to set; `fastener_head` works here too.
2. **Opening a saved design and editing it first failed, and most tools stayed broken for the whole
   session** ("op 'rectangular_pattern' is not implemented by the builder yet"). An import order. Every
   AI user who carries on yesterday's part meets it. (`executor.run`)
3. **A join could make the whole part vanish, reported as done, for a person as well.** A boss whose
   round wall lies 0.000004 mm off the round end under it: OpenCASCADE gives nothing back and FreeCAD's
   Pad calls that valid. Extrude now notices and joins with the checked boolean
   (`extrude._lost_body`, `boolean_guard.FINE`). Any AI step that leaves a body without a solid is now
   taken back with a reason.
4. **An STL is rebuilt with true round faces.** start_rebuild uses what Convert Mesh can already fit; the
   plan is read from that. Lever: 115 s and no plan before, 1.5 s and an exact plan now. The STLs of the
   bracket, box and hook too: their plans, sent as they are, end in "Done". A mesh that
   cannot be fitted (the knob's) says so in 3 s instead of 80 s.
5. **A STEP with one odd face gets its base**: the main extrude, with how far off it is.
   compare_to_reference: a bevelled bore is a chamfer (it offered a 13 mm fillet); the same solid made of
   other faces is "Done" (finish_rebuild refused it); the plan's sketches have names (without, the next
   call was refused).
6. **A sketch on several faces in one plane** (four post tops) silently did not follow them. It does now;
   when a sketch cannot follow its face the answer says so.
7. **Convert Mesh moved a flat side by up to 0.0012 mm** when a fine round ran into it (a 60 mm plate came
   out 59.998): the flat face keeps its own plane now.
8. **Answers that say what went wrong**: a pattern's real spacing, and that its copies overlap; a cut or
   hole that no longer comes out of the part after an edit; what else a dimension moved in a free sketch.
9. `on_faces` and `not_on_faces` work together ("the edges round the face, not the holes").
10. **render**: `section {plane, offset}` cuts the part open (a wrong depth inside is seen at once); `of`
   draws one body, step or the hidden rebuild reference; round things of small parts are drawn round.
   query_geometry reads the reference too.
11. **plan_approach**: "make this part from the drawing", "here is a photo of a broken knob, make me a new
    one" planned a drawing and a repair; now a new part, with a picture to compare at the end. "Two screw
    holes" no longer starts the part with insert_hardware.

## Not done, not confirmed

- "10 longer" moves only what shares its dimension. A hole at the same spot is named; posts placed near an
  edge are not. Best next step: offer to tie such holes to the outline (Fusion users project the edge).
- Before 3, an existing design in which such a Pad already gave nothing is not repaired by opening it;
  editing the extrude repairs it. A parameter change that newly runs into it is not rebuilt either: for
  set_parameter through the AI it is refused, for a person the part goes empty as before.
- The knob's STL (bevels that run along scallops) and the pulley's (its V groove) are not fitted by Convert
  Mesh: 938 and 1,915 flat faces, so no plan.
- The window's own section picture is not used: `section` and `of` always use the software picture.
- Rebuilding takes no hint from the drawing's numbers; nothing reads a picture file for the AI.
- Counts in the first table are one run each, not averages.

## Wishes for the other areas

- Catalogue: say in create_sketch / extrude / hole that a sketch's **name** works wherever its id does (it
  does): then a whole part goes in one batch. Say that rectangular_pattern's distance is the whole row by
  default. Say that an open "photo" job wants the overall sizes from the person first.
- Drawings: ordinate values closer than their text are written over each other (Fusion spreads them);
  an R and a diameter text can land on the same spot; the title block's large text touches its label.

## Tests run

Round 2, on the final code unless said:

- AI solid check: 326 checks, 0 BAD; ai agent check 213, ai sketch check 207, 0 BAD.
- golden summary: {'pass': 720, 'xfail': 2}. Once more with every golden sketch's outline fully defined (a
  scratch copy, before the last changes): 719 pass, 1 error, which counts the dimensions of a DXF.
- headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing; docs summary: 259 items, 0 failed
  (14 answers have new sentences, recorded again); agent 81, rebuild 178, rebuild-mcp 15 checks, 0 failed
- recognize summary: 71 parts, 0 failed
- unit without FreeCAD: 7051 tests (those from h to z before the last small edits), 4 failures, all "the generated AI docs are not current" (after the merge);
  `test_flat_render` failed once in a batch that also had an import error of mine, and passed since.
- unit with FreeCAD (AI, sketch, hole, selectors, construct, pattern, text, recognition): 49 files, 107 tests OK
- GUI scenarios, PASS: ai_design_sketch, ai_sketch_open, ai_undo_steps, ai_plan_approach, ai_mesh_relic,
  ai_render_window, ai_tools_gui, ai_agent_e2e, ai_chat, rebuild_start, rebuild_compare_finish,
  rebuild_mesh_reopen, rebuild_chat, journey_rebuild, journey_rebuild_mesh, journey_rebuild_reopen,
  sketch_text_path, text_on_face, inspect_construct. The others were not run.
- Old checks changed: `ai_sketch_open` counted constraints; it now asks for the Horizontal on that line. Four
  checks assumed a free outline (`ai_agent_check`, `ai_sketch_hunt_check`, `sketch_fillet_tab_check`,
  `sketch_modify_hunt_check`): they draw with `dimensions: none`. The golden format knows the new keys.
- The other 27 checks that draw through the AI (`headless/*_check.py`): 0 BAD. By hand they need
  `FISSION180_AI_NAMES=off` and a UTF-8 locale, or they are refused by the naming rule.

Round 1:

- AI solid check: 138 checks, 0 BAD (the same check on the code before: 38 BAD of 106).
- golden summary: {'pass': 720, 'xfail': 2}
- headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing; agent summary: 81 checks, 0 failed;
  rebuild summary: 6 parts, 178 checks, 0 failed; rebuild-mcp summary: 15 checks, 0 failed
- docs summary: 259 items, 4 failed: the answers of 4 examples have new sentences; recorded again since
  (`tool_results.json`), their pages come with make_ai_docs.py after the merge
- recognize summary: 71 parts, 0 failed
- unit, the AI, rebuild, recognition and extrude ones without FreeCAD: 743 tests, 2 failures, both "the
  generated AI docs are not current" (to be made after the merge); 31 files of FreeCAD ones (AI, extrude,
  hole, pattern, combine, selectors): 75 tests OK; mesh fit and convert: 19 tests OK. The rest of the
  unit tests were not run.
- GUI scenarios, all PASS: rebuild_start, rebuild_compare_finish, rebuild_mesh_reopen, rebuild_chat,
  journey_rebuild, journey_rebuild_mesh, ai_render_window, ai_mesh_relic, ai_undo_steps, ai_design_sketch,
  ai_plan_approach, ai_sketch_open, limits_extrude, extrude_feel, extrude_multibody, extrude_multibody_edit,
  extrude_keeps_profile, extrude_separate_bodies. The other scenarios were not run.
- Changed in an old check: `journey_rebuild_mesh` expected "Match 99.99" (a mesh's holes were flat facets);
  it is exactly 100 % now and the check asks for that.

## Change list

Round 2:

- AI: outlines it draws are fully dimensioned, so "2 mm thicker" is one change; `dimensions: none` leaves them free.
- AI: the answer says what a changed dimension left behind in other sketches.
- AI: the answer says which face, which axes and which way, and from where to where an extrude or hole went.
- AI: a hole that is not on the face it was asked on is refused instead of drilled at the face's edge.
- AI: sizes that look like inches are noticed.
- AI: text along a curve; construction planes through a sketch line; extrude to a construction plane.
- AI: a selector with several alternatives keeps its other filters.
- AI: a rebuilt part can be edited straight after opening it again without the window.
- Auto Timeline: holes on the feet of a part drawn from the side follow the feet.

Round 1:

- AI: "make the holes fit M5" makes them fit M5, and the answer says the size.
- AI: a saved design can be edited straight after it is opened.
- Extrude: a join can no longer make the whole part disappear.
- Auto Timeline: STL files with round parts are read as real cylinders and holes, in seconds.
- Convert Mesh: flat sides beside fine rounds stay exactly in place.
- Auto Timeline: a STEP part with one odd face still gets a base to start from, and an identical
  rebuild counts as finished.
- AI: it can look inside a part (a picture cut open) and at the original while it rebuilds it.
- AI: answers warn when a hole stops going through, copies overlap, or a sketch moves more than asked.
- AI: holes sketched on several post tops follow the posts.
- AI: asked for a part from a drawing or a photo, it plans the part, not a drawing.
