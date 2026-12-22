# Parity report: sketch (branch `parity/sketch`, 2026-12-22)

## Next

The list is done. What could follow (none is half built):

1. AutoConstrain on splines: their middle stays free (the panel says so). Sizes on the fit points
   would do it; whether Fusion does that was not found.
2. A sketch on the very face a Press Pull moved still goes off with that Press Pull.
3. For the merge: run `tools/fission180/parity.py`, THEN `tools/fission180/make_ai_docs.py` (a new AI tool, new
   menu entries; their output is not committed here, so `test_ai_docs_contract` and `test_parity`
   say "out of date" on this branch).

## Built

**AutoConstrain** (G-87). CONSTRAINTS > AutoConstrain, FINISH SKETCH > Finish with AutoConstrain, Command
Search, the AI tool `sketch_autoconstrain`. To try it: draw a rectangle and a circle without any
sizes, CONSTRAINTS > AutoConstrain. The panel offers one to three results; each says how many
constraints and dimensions it adds and whether the sketch is fully constrained then. The lit one is
drawn on the sketch. Nothing is in the sketch until OK; one Ctrl+Z takes all of it. A click on a point
measures from it. Modify Geometry puts crooked lines and open corners right, up to the tolerance.
Checks: scenario `sketch_autoconstrain` (71), headless `sketch_autoconstrain_check` (130), unit
`test_sketch_autoconstrain_core` (22). Beside them about 750 random sketches: without Modify Geometry no
problem; with it, up to 1 mm, some results leave a curve free, and say so.

**Intersection Curve** (G-87). CREATE > Project / Include > Intersection Curve, Command Search, the AI's
`sketch_project` (kind `intersection_curve`). To try it: a side view and a top view of a bent wire in
two sketches, a third sketch, the command, click one, Enter, click the other, OK: the wire, ready as a
path. Faces work as the second pick. It follows both sketches; a double-click in the browser opens it
again with what was picked. Checks: scenario `sketch_intersection_curve` (33), headless
`sketch_intersection_check` (26: a line of 30 mm, half an ellipse and a cylinder worked out by hand).

**Suppressing a Move keeps the sketch on its face** (G-44), and what is built on that sketch. The same
for any step when the face is there without it (a fillet beside the sketch). Undo, redo, save and
reopen, unsuppress. Check: headless `suppress_sketch_check` (30); 14 of them fail on the code before.

**A size between two parallel projected edges** (G-02): a driven dimension, as Fusion; it was refused.
Check: headless `projected_dimensions_check` (22); 2 failed before.

## Fixed

- The sketch's kept curves (Project to Surface, Isoparametric) did nothing on a double-click in the
  browser: their sketch opens now, and Edit Feature is in their right-click menu.

## Closed already

- **G-02** Break Link on projected curves (`sketch_external.take_curves`, 2026-12-17); a size from the
  sketch's own curve to a projected edge (`sketch_reference.py`, wave 7); projections found again when
  their edge moves (`picks._refind_projected`, 2026-12-18; scenario `lost_references_edit`).
- **G-09** Centerline (`sketch_centerline.py`, wave 7; scenario `book_sketch_a_centerline`).
- **G-12** Every other body, component and sketch goes back to how it was while an older sketch is
  open (`sketch_external.rolled_away`, 2026-12-18; scenario `sketch3d_include_more`).
- **G-30** is no gap: Fusion's API says that a non-uniform scale cannot contain sketches. Fission 180
  refuses it with that reason (`modify2_scale`). Left as it is.

## Not done, not confirmed

- Autodesk's help pages could not be opened from the sandbox (the network does not allow the
  site); what they say was read as search excerpts. Not confirmed: how Fusion chooses its results, what it does with
  splines, the exact look of its dialog, how an Intersection Curve is edited.
- Fusion closes the sketch and then runs Finish with AutoConstrain; here the results are chosen while
  the sketch is still open, since they are drawn in it. OK closes it.
- AutoConstrain looks for 9 seconds at most; 480 lines took about 7 s here. A bigger sketch can get a
  result that is not complete; the panel says so.
- An ellipse without its axes (only imported ones; Fission 180's tools draw them) stays free.

## Tests run

On this branch; `origin/develop` had nothing new to merge at the end (deb9993d).

- 227 scenarios (sketch, timeline, browser, tooltips, AI in a sketch): 227 PASS, "all passed", none flaky.
- The two new scenarios with `--stress --repeat 3`: "sketch_autoconstrain: 3 of 3",
  "sketch_intersection_curve: 3 of 3".
- Golden: "golden summary: {'pass': 720, 'xfail': 2}", "all passed" (after the change to Suppress).
- Headless: "headless summary: 1112 calls, 0 failed, 225 tools called, 0 missing"; "docs summary: 262 items,
  0 failed"; "agent summary: 81 checks, 0 failed"; "all passed".
- Unit: "Ran 7066 tests", 8 failed. One was a gap still named in core-workflows.md: fixed. Seven say that
  generated pages are out of date (`test_ai_docs_contract` 6, `test_parity` 1); with the pages
  generated here (not committed) both modules pass.

## Change list

- New: AutoConstrain finds the constraints and dimensions a sketch still misses, shows them, and
  adds them with OK.
- New: Finish with AutoConstrain does that and closes the sketch.
- New: Intersection Curve makes a 3D curve from a side view and a top view, or from a curve and a face.
- Suppressing a Move no longer switches off the sketch on the moved part and what was built on it.
- Sketch Dimension measures between two parallel projected edges.
- A double-click on a sketch's 3D curves in the browser opens their sketch.
- For the AI: the tool sketch_autoconstrain, and intersection_curve in sketch_project.
