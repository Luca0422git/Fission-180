# Report: ai-other-peoples-designs (branch parity/ai-solid)

Claude mostly gets a design a person made, untidy. Can it find the right step, change it, and leave the rest alone?

## Next

- [x] Ten untidy designs, three requests each, measured before and after.
- [x] Ten broken designs: the cause read from the answers alone, mended with few calls.
- [ ] After the merge: `make_ai_docs.py` (edit_step `also`; answers with new sentences).
- [ ] Merge note: `next/ai-slim` shortens the same lists. The key `where` belongs in its short rows too: one line
  in `get_timeline` and one in `verify_actions._steps`.
- [ ] Not done, below.

## How it was tried

A script made the designs with random sizes: default names (Sketch1, Extrude1...), no dimensions, no parameters,
holes drawn as circles, early fillets, sketches on faces. One is a STEP part with no steps, one a mesh, one an
assembly of two parts. The script also worked out the right solid for each request, so a result is right only when
nothing else in the part changed either.

They were made by script through Fission's own code, **not clicked together in the window**. The same model wrote
them and made the changes, so it knew what kind of part to expect. One run each.

## Untidy designs

| | Before | Now |
|---|---|---|
| Requests tried | 27 | 30 |
| Right, nothing else changed | 20 | 30 |
| Part destroyed (and said so) | 4: a side of a free outline moved | 0 |
| Holes stop inside the thicker part (and said so) | 3: one more call for each hole | 0, one call (`keep_through`) |

The three mesh requests: two were first tried on the new code, the third was unfinished before.
To find the right step Claude had to read every sketch, 45,600 characters for the ten designs; `where` answers
it in the list of steps for 1,550.

Fixed:

1. **Which step is the front right hole?** get_timeline and inspect_design say where each step is: "7 across at x 77,
   y 9, z 0 to 7".
2. **Moving one side of an outline tore it open.** sketch_pattern's move takes the neighbouring lines along. A side
   whose dimension follows a formula is refused, naming the formula. The window's Move/Copy still lets go of them:
   what Fusion does there I could not confirm (its help does not say).
3. **edit_step takes several steps** (`also`), one undo: all holes through again in one call.
4. Moving a side of a sketch now also says which holes stop going through.
5. **`keep_through`** (edit_step, set_parameter, set_sketch_dimension): holes and cuts that went through still do after
   the change, in the same call and the same undo. A dent of a fixed depth stays a dent.
6. If a sentence of an answer cannot be made, the answer is still "Done": it said "Not done" of a step that was made.

## Broken designs

| Broken by | What the answer said | Says now | Calls to mend |
|---|---|---|---|
| A corner cut off before its fillet | some edges no longer exist | 1 of its 4 edges is gone, last at (0, 50, 5) | 1 |
| Two dimensions that fight | constraints 9 and 13 (**wrong**: counted from 1) | names both, constraints 8 and 12 | 1 |
| A side of the outline deleted | an open curve | open at (80, 0) and (80, 50) | 1 |
| Plate thinner than its round | too big | the same | 1 |
| Loft without its end | Invalid Section shape... | its section Sketch 2 is empty | 1 |
| Hole without its circle | Linked shape object is empty | its sketch Sketch 2 is empty | 1 |
| Shell thicker than the part (not red) | the body is not valid | ...since step Shell1 | 1 |
| Parameter gone | Property 'thick' not found in... | its Distance follows thick, which is gone | 1 |
| Pipe without its path | pick the path again (**no tool could**) | the same, and edit_step takes `path` | 1 |
| Cut moved off the part | cuts nothing; its chamfer lost an edge | the same, with the edge's place | 1 |

Also quiet until now: a pattern whose hole was deleted kept its copies and was called fine; it warns now, in the
timeline too. (A piece left floating was reported already, by check_design.)

The first call was made from the answer alone, on the new texts. I did not mend all ten on the old ones.
A person sees the same sentences in the timeline. The second row went wrong only in a design opened from a file.

## Not done, not confirmed

- Designs clicked together in the window, and a second person's eyes on the requests.
- get_sketch is long (about 3,400 characters for eight lines). Left to the helper who shortens answers.

## Tests run

- AI solid check: 502 checks, 0 BAD; ai agent check 213, ai sketch check 207, 0 BAD
- golden summary: {'pass': 720, 'xfail': 2}
- headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing; docs summary: 259 items, 0 failed; agent 81,
  rebuild 178, rebuild-mcp 15 checks, 0 failed; recognize summary: 71 parts, 0 failed
- unit without FreeCAD: 7051 tests, 4 failures, all "the generated AI docs are not current" (after the merge)
- unit with FreeCAD (AI, sketch, hole, timeline, pattern, pipe...): 52 files, 114 tests OK
- 34 more headless checks that draw through the AI or read messages: 0 BAD
- GUI scenarios, PASS: ai_design_sketch, ai_sketch_open, ai_undo_steps, fillet, hole_sketch, sweep_menu_timeline,
  timeline_browser, timeline_hunt_fixes, timeline_hunt_gaps, lost_references_edit, patterns_two_directions. The
  others were not run. (timeline_hunt_gaps, ai_undo_steps, ai_sketch_open, lost_references_edit and
  patterns_two_directions on the final code, the rest before `keep_through`.)
- Old check changed: `lost_references_edit` expected "pick them again"; it now expects the edge's place and "pick it
  again". `tool_results.json` recorded again.

## Change list

- AI: it finds "the front right hole" in a design with no names, and changes only that.
- AI: moving a side of a sketch keeps the outline closed.
- AI: one edit for several steps; thicker parts keep their holes through (`keep_through`).
- Timeline: a pattern whose original was deleted says so.
- Timeline: a red step says which edge is gone, where an outline is open, which sketch is empty, which parameter is missing.
- Timeline: after opening a file, a sketch conflict names the right constraints.
- AI: a pipe's path can be picked again.
- AI: check_design says from which step on a body is wrong.
