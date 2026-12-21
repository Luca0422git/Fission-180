# Hunt report: timeline and Undo/Redo (2026-12-21, branch hunt/timeline-undo)

Method: a fuzzer in the real window (`timeline-undo-window-fuzz.py`) builds four kinds of design (one
part, many bodies, components, draft / shell / thread), does random timeline actions, edits and new
steps, walks up and down the Undo list after them, and compares every step's volume, faces,
centre, place, visibility, name, group and state with what it was; then saves, opens and rebuilds.
A second script (`timeline-undo-edits.py`) edits early steps there and back. Permanent checks:
`Fission180Tests/headless/timeline_undo_hunt_check.py` (61 checks, run by
`unit/test_timeline_undo_hunt_freecad.py`) and the GUI scenario `timeline_undo_hunt` (80 checks).

## Fixed

1. **A refused AI edit left an open, empty undo step** ("AI: trying a value"): the next change was
   filed under it. `timeline_actions._largest_edit` closes it.
2. **After an early step turned red, AI edits did nothing to the body**, and
3. **the AI could add no step after a red one** ("failed to compute: ['Touched']"). The executor and the
   builder use Fission's settled recompute (a red step adds nothing, the later ones build).
4. **A Shell opened on the wrong side after Undo.** Box open at the top, a pin joined before the
   Shell, the pin dragged up the timeline, Ctrl+Z: the box was open at the bottom. While a step moves,
   the Shell is built once on a wrong face; that face was remembered as the picked one.
   `timeline_ops._REFS_HELD`: nothing is remembered in the middle of a timeline operation.
5. **One Delete was two undo steps**: a Mirror or pattern of bodies ("Delete pattern copies" came as a
   step of its own; without a window the copies stayed for good), several components, a component
   with other steps, several rows in the browser. `timeline_ops.joined`: one step.
6. **A new sketch disappeared behind the history marker.** Two bodies, Roll History Marker Here on the
   first one's extrude, Create Sketch: it went in after the second body's steps, rolled back and
   hidden, and its extrude showed after steps that were not there yet. Every new step now goes in at
   the marker, whatever comes after it (`steps_after_marker`, `rank_before`).
7. **Rolled back to before the active component was made, a new sketch went into that hidden
   component.** At the marker the design (or the component around it) takes new work; rolled
   forward, the component is active again (`components._at_marker`). The check N of
   `timeline_hunt_fixes` expected the old behaviour and now looks with the marker at the end.
8. **A person's sketch after the AI's was called "Sketch 1"** and the AI's own were renumbered
   (`timeline_core._ai_named`).
9. **A construction plane or sketch suppressed while rolled back stayed hidden for good** after
   Unsuppress; unsuppressed while rolled back it showed at once (`_set_suppressed`, `unsuppress`).
10. **Undo went back 20 steps only** (FreeCAD's setting): 100 now (`theme.DOCUMENT_SETTINGS`).
11. **A step that turned red and was repaired came back turned on its side** when the step before it
    lies on another plane (an Intersect on XY after an extrude on XZ): it took the place of the
    step before it. `timeline_ops._shape_at`.
12. **Deleting an early step left later sketches red for good.** Plate, bevel, a pin sketched on the
    side face; a hole cut in early, then deleted: the sketch lost a face the hole never touched, and
    the pin no longer followed the plate. Suppressing the hole switched the sketch and pin off too.
    `picks.put_back`: what is still at the same place, of the same size, is kept.
13. **A bevel at a hole's mouth jumped to the bottom of the hole**, without a word, when the plate was
    made thicker (12 to 30 mm). `refind._moved_together`: when all the lost edges moved the same way,
    that move says which is which.
14. **A taper on the first extrude turned the rounds on its corners red**, and the sketches after them;
    taking the taper away did not repair them. The kernel makes a tapered corner a straight
    B-spline, which was not taken for a line (`refind._straight`).
15. **Undo of an edit that broke a later step left the sketch after it red, on another face** (the
    clean-up after the edit ran after its undo step had closed). The AI's edits do it inside the
    step; after Undo / Redo a pick that is lost goes back where it was last good.
16. **The hidden steps of component copies came on when a design was opened** and stayed in view with
    the copy's body switched off (`hidden_helpers`).
17. **Switching a Press Pull (or a Shell) off and on again moved a bevel to other edges**, without a
    word, and it stayed there. A tray with three holes bevelled underneath: with Press Pull off, the
    bevel was on one rim inside and two straight edges. FreeCAD keeps the plain names of the edges
    when the step before has none of its own. During a timeline operation what each step had picked
    is written down first; a pick that is another element afterwards goes back to the right one
    (`picks.operation_begins`, `_put_right`, `refind.another_now`).
18. **Fillet and Chamfer ended by Ctrl+Z left their undo step open**: the next change was filed under
    "Fillet". Refused or empty moves to a component, face deletes and AI derives close theirs too.
19. **A hole cut before a Shell and deleted again left the Shell open at the side** (a new Shell step):
    the watch that switches a broken shell to Fission's own came in the middle of the delete
    (`shell_rescue`: it waits until the operation has settled).
20. **The sketch of a deleted, rolled-back step showed at once**, although it is after the marker itself
    (`timeline_ops.delete`).
21. Tests: two `run_tests.sh` started together no longer trip over each other's start script.

Each was seen failing first: the headless and scenario checks named above; 11 by
`extrude_keeps_profile_check` E; 8 by a test in `unit/test_timeline_core.py`.

## Found, not fixed

- FreeCAD keeps the shape of a component (`App::Part`) in a cache that Undo does not clear
  (`PartFeature.cpp`, `PropertyShapeCache`): `component.Shape` can be stale. In Fission only
  `joints.part_size` (how far a joint's demo swings) and `drawing_exploded` read it. Needs a full build.
- Dragging a sketch in the timeline rebuilds everything after it although no shape changes
  (5.5 s on 102 steps). Fission rebuilds each step once, so it is only slow, not wrong.
- The AI's answer "Bodies now:" also lists a pattern's copies that the marker hides.
- `sketch_mode.py` "Cancel Spline" takes an undo step back without closing it when removing the points
  fails; it always has changes by then, so it does not stay open. The other places the first session
  listed close theirs (looked at one by one) or are fixed (18).

## Not reproduced

- The first session's leads (undo of a no-op roll, of a refused move, of a delete that turned a step
  red): gone with fixes 2 and 4; no seed shows them.

## Speed (102 steps, one body with 50 joined bosses; four test runs side by side on 4 cores)

Timeline read 12 ms, refresh 19 to 22 ms, browser 24 ms, settling with nothing to do 9 ms. Undo and
Redo 0.3 to 0.5 s; roll to the middle 0.2 s; rename 0.02 s. Editing the first step 9.3 s, rebuilding
everything 10.6 s: the kernel's own time (0.2 s for each join). Counted on 42 steps: every action
rebuilds each step it changes exactly once.

## Tests run

On 57afea4d (this branch merged into develop), three to five runs side by side on 4 cores:

- Unit suite in three parts: `Ran 6592 tests ... FAILED (failures=1, skipped=24)`, `Ran 169 tests ...
  FAILED (failures=1)`, `Ran 158 tests ... OK`. The two failures:
  - `test_theme_identity`: caused by fix 10 (the Undo limit stood in the theme's settings table).
    Fixed in fdcfe006: `Ran 2 tests ... OK`.
  - `test_presspull_complex_freecad`, a time limit: "100 rounded holes +0.45 (next step): 0.92 s (under
    0.9 s)" with nothing else running. Before the merges, develop missed the same limit under load
    (1.27 s) and this branch too (0.97 s). Not run on develop alone, so not proven to be only the
    sandbox's speed.
- 159 window scenarios around the timeline, Undo, components, patterns, fillets, shells, drafts,
  bodies and sketches: 158 passed. `draft_live` failed once and passed on its retry ("Two Side: no
  exact rebuild between the moves [3]"); on fdcfe006 with nothing else running it passed twice
  (125 checks). The cause of the one failure was not looked for.

On fdcfe006 (develop up to 2a028ac6): `tl-undo check done 61`, none bad; `timeline_undo_hunt: PASS (80
checks)`, `timeline_hunt_fixes: PASS (63 checks)`, `undo_fast: PASS (116 checks)`,
`viewer_settings_restart: PASS (9 checks)`; `test_timeline_core` 88 and `test_refind` 16 tests OK.

Headless AI tools and golden models on fdcfe006:

    [Fission 180] golden summary: {'pass': 719, 'error': 1, 'xfail': 2}
    == [Fission 180] FAILED: golden
    [Fission 180] headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing
    [Fission 180] docs FAIL example get_sketch#1 the answer differs from its reference page (line 101 was '    },', is now '    }'): record again with FISSION180_DOCS_RECORD=1, then run tools/fission180/make_ai_docs.py
    [Fission 180] docs FAIL example sketch_constraint#1 the answer differs from its reference page (line 1 was 'Done: AI: Horizontal constraint, constraint 0 of Sketch1. No solid body yet.', is now 'Done: AI: Horizontal constraint, constraint 3 of Sketch
    [Fission 180] docs FAIL example sketch_dimension#1 the answer differs from its reference page (line 1 was 'Done: AI: Distance dimension, constraint 0 of Sketch1 = 50.00 mm. No solid body yet.', is now 'Done: AI: Distance dimension, constraint 3 of Sk
    [Fission 180] docs FAIL example set_parameter#1 the answer differs from its reference page (line 1 was 'Done: AI: Parameter thickness = 12. Bodies now: Body1: 24000 mm3, 60 x 40 x 10 mm.', is now 'Done: AI: Parameter thickness = 12. Bodies now: Body1
    [Fission 180] docs FAIL example cam_post#1 the answer differs from its reference page (the number 106 is now 108): record again with FISSION180_DOCS_RECORD=1, then run tools/fission180/make_ai_docs.py
    [Fission 180] docs FAIL doc sketches.md line 112, sketch_dimension: the answer lacks 'constraint 1 of Sketch1 = 50.00 mm': Done: AI: Distance dimension, constraint 2 of Sketch1 = 50.00 mm. Sketch1 is fully constrained now. No solid body yet.; line 11
    [Fission 180] docs summary: 259 items, 6 failed, 1964 calls
    [Fission 180] agent summary: 81 checks, 0 failed
    [Fission 180] rebuild summary: 6 parts, 178 checks, 0 failed
    [Fission 180] rebuild-mcp summary: 15 checks, 0 failed
    [Fission 180] recognize summary: 71 parts, 0 failed
    == [Fission 180] FAILED: docs examples

The red ones are in areas other hunts changed, not this one (not looked into further; both suites
passed on this branch before develop was merged in):

- golden `export_report_imports`: "import_report_expect tetra_micron.3mf: got {}, expected {'unit':
  1}" (3MF import).
- documentation: the reference answers of `get_sketch`, `sketch_constraint`, `sketch_dimension`,
  `set_parameter`, `cam_post` and `sketches.md` line 112 differ from what the tools say now: to be
  recorded again if the new answers are meant (a constraint's number in them went from 0 to 3).

The random runs: 0 differences on the last seeds, but for the sketch of fix 20 (seed 11), fixed after.

## Change list

- Undo goes back 100 steps instead of 20.
- With the timeline rolled back, a new sketch or feature goes in at the marker, also in designs with
  several bodies or components.
- Deleting a mirror, a pattern of bodies, or several things at once is one Undo step.
- Later steps keep the right edges and faces when an early step is edited, tapered, suppressed or
  deleted, or switched off and on: a bevel stays at the mouth of its hole, a sketch on its face.
- Undo after an edit that broke later steps brings them all back.
- Undo after moving a step no longer turns a Shell upside down.
- A step that failed and is repaired is built where it was.
- Planes and sketches suppressed while the timeline is rolled back show again when they should.
- Your own sketches no longer renumber the ones the AI made.
- Copies of a component no longer show a second, hidden solid after a design is opened.
- With a red step early in the timeline, AI changes to later steps show at once, and the AI can add
  steps after it. A refused AI edit no longer leaves an empty Undo step.
