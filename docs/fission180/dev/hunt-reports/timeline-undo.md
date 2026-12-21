# Hunt report: timeline and Undo/Redo (2026-12-21, branch hunt/timeline-undo)

Handed over part way (the parent session gave the area to a new session). Method: a headless
fuzzer (`timeline-undo-fuzz.py` next to this file; run it in freecadcmd with
`FISSION180_AI_NAMES=off FUZZ_SEED=n FUZZ_N=60`) builds a plate with a boss, a cut and a
chamfer through the AI tools, then does random timeline actions (move, suppress, delete,
roll, edit, group, rename) with Undo and Redo after them, and checks that Undo gives back the
state before, Redo the state after, and no undo step is left open. New checks are in
`Fission180Tests/headless/timeline_undo_hunt_check.py` (run by
`Fission180Tests/unit/test_timeline_undo_hunt_freecad.py`): 17 checks, all pass.

## Fixed

1. **A refused edit left a phantom undo step** (commit 1, "Refused AI step edit no longer
   leaves an open..."). Reproduce: plate + boss, chamfer the boss's two rims 1 mm, then ask the
   AI to edit the chamfer to 7 mm. It is refused (correct), but "AI: trying a value" stayed open
   as an undo step: the next change was filed under it and the Undo list had an empty extra step.
   Cause: FreeCAD keeps a transaction open after abort when nothing was recorded; edit_step's
   search for the largest value that fits did not close it (the executor's own search did).
   Fix: `timeline_actions._largest_edit` closes it (`executor._close_left_transaction`).
   CHANGELOG: "A refused AI edit no longer leaves an empty extra step in the Undo list."

2. **After an early step turned red, AI edits did nothing to the body** (commit 2, WIP: only the
   new checks ran, see below). Reproduce: plate + boss, delete the plate's sketch (Extrude1 goes
   red), ask the AI to make the boss 30 mm: "Done", but the body kept the 15 mm boss, and the
   answer's volume said so; it changed later when anything rebuilt everything (an Undo of a
   rename changed the part's volume). Without a window (CLI / MCP headless) it never changed.
   Cause: FreeCAD's plain recompute stops at a red step; Fission 180's settled recompute
   (`timeline_ops.recompute`: the red step adds nothing, the later ones still build) was only
   run by the window's guard, after the answer was written. Fix: `executor.settled_recompute`
   after every AI change and build.
   CHANGELOG: "With a red step early in the timeline, AI changes to later steps show at once."

3. **With an early red step, the AI could add no new feature** (same commit). Reproduce: as in 2,
   then sketch a circle on top and extrude it: "failed to compute: ['Touched']". Cause: the
   builder's check after each step used FreeCAD's plain recompute, which skipped the new step.
   Fix: `ai/ops/core.py` `_recompute` falls back on the settled recompute when the new step was
   skipped because of a red step before it (`_red_before`).
   CHANGELOG: "The AI can add steps after a step that turned red, as Fusion allows."

## Not yet run (the next session should)

- Fixes 2 and 3 change every AI call's final recompute: run `--only headless` (the AI tools
  runner, docs examples, rebuild_e2e) and the unit suite before merging. Only
  timeline_undo_hunt_check ran (17/17 ok).

## Seen, not fixed (to look at)

- Fuzzer: undo/redo of a no-op `roll_timeline {"to": "end"}` and a refused `move_step` changed
  the body volume, and an Undo of `delete_step` turned a rolled-back step red. All were on
  designs that already had red steps and were probably the stale state of fix 2; re-run the
  fuzzer (seeds 2, 4, 5) after the fixes to see what is left.
- Other places that `abortTransaction()` without closing the left-open step (same FreeCAD
  quirk as fix 1): `delete.py:503` (Delete face's failure path), `design2_actions.py:618`,
  `sketch_constrain_tools.py:110`, `manufacture_browser.py:59`, `parameters_ui.py:639`,
  `joints_ui.py:2904`, `animation.py:491`, `components_ui.py:143,222`,
  `sketch_project_across.py:247`, `components.py:984`, `joints_drag.py:177`, `hardware.py:890`,
  `sketch_mode.py:2335,2366`. Each needs a look (some close it a few lines later); a refusal
  before the first change there leaves the step open. `transactions.close(doc, abort=True)` is
  the fix.
- Not reached: GUI scenarios, groups in the window, refind.py after an early edit, undo across
  save and reopen (the fuzzer checks reopen only), speed on 100+ steps.
