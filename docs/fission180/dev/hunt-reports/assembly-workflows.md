# Assemblies, built the way people do it (2026-12-22, branch `parity/components`)

A stranger's test: four assemblies built carelessly, with Undo and Redo, renames, moved and deleted files,
save / close / open after each. Then the speed of assemblies of 60, 200 and 500 components.

## Next

Nothing open; what is left, and why, is below. For the merge: run `tools/fission180/make_ai_docs.py`.

## What was built

| Assembly | What was done to it | Checks |
|---|---|---|
| Robot gripper, 12 parts in files of their own | linked, 10 joints, 3 parts changed in their files, Get Latest, renamed; the project folder moved, one part's file moved, one deleted, Break Link | `headless/assembly_workflows_check.py` (gripper); scenario `assembly_from_files` (real input, 3 parts) |
| Desk lamp, top-down | a post drawn on the base's own face, two hinges; an early step and a parameter changed, 5 Undo and 5 Redo, all put into one component, Paste New, a part deleted | same file (lamp) |
| Drawer unit | a slide, a Hardware screw, 4 then 6 drawers by a parameter, the first drawer deleted, Undo | same file (drawer) |
| Machine frame, 60 components | a module with a sub-assembly and screws, pasted three times and joined; a parameter, a rename, a copy made inside the original, the original deleted, Undo, scaled | same file (frame) |

Clicks for the gripper's first three parts with the mouse: 3 for each part (right-click its card, Insert into
Current Design, OK) and 3 for each joint, 15 in all, 14 s with the test's own waiting. Several designs cannot be
inserted in one go (several STEP files can); Fusion inserts one at a time too.

The lamp, the drawer unit and the frame were built through the same functions the dialogs call, not with
the mouse: their clicks were not counted.

## Fixed

1. **A joint on a copied sub-assembly was tied to the original.** An as-built joint or Rigid Group on a pasted
   sub-assembly named a body of the original. The next component made anywhere moved the joint onto a wrong
   part ("the joints cannot be satisfied"). `joints.any_element_ref`; a design saved that way is put right
   (`joints._own_reference`).
2. **A copy made inside a sub-assembly did not show in the sub-assembly's other copies** when it had
   components of its own. `instances._nested_copy`.
3. **Deleting an original that was jointed to one of its copies** left the copies frozen: no copy took the
   component over ("invalid container"; it showed once 1 was fixed). `handover.retie`.
4. **A linked part whose file was moved or deleted was a dead end**: Get Latest said "or Break Link", Break Link
   said no. A file moved to another folder of the project is now found by itself (when the design opens, and
   on Get Latest). A deleted one: Break Link keeps the solid, without features, and says so.
   `design_insert.find_moved`, `_keep_solids`. The scenario `exchange2_link` expected the refusal; it now
   expects this.
5. **Get Latest opened a tab nobody asked for** (the part's own design). `design_insert.reread`.
6. **A paste into another design could land outside the picture**, in an empty design always.
   `view_fit.bring_into_view`.
7. **A plain 4.4 mm hole got an M2 screw** from Hardware (4.4 is also an M2's counterbore); now M4.
   `hardware_core.size_for_hole(head=)`.

8. **The history marker could be taken out of the hand** (the timeline redrawn while it was dragged), and a drop
   that also ended an open command could land beside the spot aimed at. `timeline_ui`. Found when
   `timeline_hunt_fixes` failed twice in the big run; the exact cause of that failure was not caught in the act (it
   passed 6 times slowed down afterwards, old code and new). The first half has its own check now.

## Speed

Seconds from the input until the program has settled, before (`develop`, deb9993d) and after, on 4 cores
without a graphics card:

| | 200 before | 200 after | 500 before | 500 after |
|---|---:|---:|---:|---:|
| Open | 11.3 | 10.0 | 42.7 | 21.3 |
| Undo | 1.3 | 0.8 | 6.2 | 2.2 |
| Activate the design again | 1.6 | 0.8 | 7.5 | 1.8 |
| Activate a component | 0.7 | 0.6 | 2.2 | 1.3 |
| Move: open / OK | 1.1 / 1.3 | 0.9 / 1.3 | 2.6 / 3.4 | 2.0 / 2.7 |
| A step changed | 0.8 | 0.9 | 2.4 | 1.8 |
| Save | 1.3 | 1.0 | 3.4 | 2.1 |

One run each, so differences under a quarter say little. Before and after ran side by side, except "500 after":
that one ran alone, which flatters it. An earlier "500 after", side by side and before the timeline fix, gave 26.2
for Open and 2.7 for Undo. 60 components were quick before (Open 3.7, now 2.9; the rest under a second).

What was slow, and is not any more:

- every component that moved while a design opened looked through all objects for drawings;
- after each change every component asked every other whether it is its copy, every joint and pattern looked at
  every component, and every joint measured its faces again though nothing had changed;
- the hidden seam lines were looked for node by node from Python;
- merging the timeline looked at every body for every step (also at each new component);
- the timeline's row was laid out again for every single button (400 steps: 110,000 events).

**Needs a full build.** About half of what is left of opening is FreeCAD painting the letters X, Y and Z of every
component's and body's hidden axes (12 of 24 samples of the running program were in
`Gui::SoFrameLabel::drawImage`, under `SoFCPlacementIndicatorKit` and `ViewProviderLine`). Painting them when
the axes are first shown would nearly halve it.

Scenario `assembly_speed` (60 components; `FISSION180_ASSEMBLY_PARTS`, `FISSION180_ASSEMBLY_PROFILE`).

## What is left, and why

- The letters X, Y and Z of hidden axes painted on opening (above): core patch 34 paints each once; needs a full build.
- Clicks and seconds of the lamp, the drawer unit and the frame were not counted: a measurement, no fault.

Closed in the closing round (2026-12-22):

- **Inserting several designs at once**: with several cards selected, Insert into Current Design put in only the
  one clicked. All go in, side by side, in one undo step (`versions_ui.insert_designs`; scenario
  `insert_designs_together`).
- "The browser reads every object twice after a click": measured again, it reads once; the other read was the
  test's own (`timeline_input` refreshes the browser before it looks for a row).
- **A nested mirrored part whose original stays outside** a pasted assembly comes with its steps now.
- Found on the way: **a mirrored component that was moved afterwards** was pasted where the mirror had first put
  it (`component_parity_check`, "mirrored, then moved").

## Tests run

`develop` of 2026-12-22 15:32 (release 4.5.3 and 343 newer commits) is merged in. On the merged code (1cbc193c):

```
golden summary: {'pass': 726, 'xfail': 2}          (the 2 expected failures are older)
Ran 7497 tests in 557 files: 4 files failed, 1 of them fixed since (below)
232 window scenarios of the area: 231 PASS, rebuild_qa_joints FAILED (below)
assembly_speed with 500 parts: PASS
rebuild 178, rebuild-mcp 15, recognize 71: 0 failed
assembly_workflows_check 62, component_parity_check 81, insert_export_check 16: none BAD
```

**Fixed: importing a SAT file with Insert stopped with an error on `develop`** (not in a release). The body names of
STEP files and the new SAT import had met there. `step_import._read_sat`; `exchange_formats_check` 39 of 39 after.
This is the one code change since the round above.

**Fail in the same way on plain `develop` (f314a62a), run beside it; not mine, not touched:**

- `rebuild_qa_joints`: the scenario's helper `r.tool(name, ...)` gets a tool argument called `name`.
- `test_left_geometry_freecad`: lofted sheet metal bends, 3 checks (volume, faces).
- `test_advice_readings_freecad`: 32 checks run, the test expects 26 (`CHECKS`).
- AI documentation examples: 28 answers differ from the recorded pages (record again).
- AI agent end to end: 5 checks, about a construction plane half way along a sketched line, and one long answer.
- The headless tool list: 3 calls of `sketch_autoconstrain` (the sketch is fully constrained already).

`test_ai_docs_contract`: `make_ai_docs.py` must be run at the merge (two parity pages changed here).

`test_big_part_speed` went over once (25.2 s, 25 allowed) with two window lanes beside it; alone and in the round
above it passes.

## Change list

- Joints on a copied sub-assembly stay where they are.
- A copy made inside a sub-assembly shows in all its copies.
- A linked part whose file was moved is found again; one whose file is gone can be kept as it is.
- Get Latest no longer opens an extra tab.
- What is pasted into another design can be seen at once.
- Hardware picks an M4 screw for a 4.4 mm hole.
- Large assemblies open, undo and rebuild faster.
- Break Link of an inserted configuration works when its file was moved or deleted.
- Importing a SAT file with Insert works again (`develop` only, never released).
- The history marker is not taken out of your hand while you drag it.
