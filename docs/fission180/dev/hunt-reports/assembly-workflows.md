# Assemblies, built the way people do it (2026-12-22, branch `parity/components`)

A stranger's test: four assemblies built carelessly, with Undo and Redo, renames, moved and deleted files,
save / close / open after each. Then the speed of assemblies of 60, 200 and 500 components.

## Next

Done, except what is under "Not done". For the merge: run `tools/fission180/make_ai_docs.py`.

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

The three assemblies marked "headless" were built through the same functions the dialogs call, not with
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

## Speed

SPEED_TABLE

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

## Not done, not confirmed

- Counting clicks and seconds of the lamp, the drawer unit and the frame with the mouse.
- Inserting several designs at once.
- The browser reads every object twice after a click (0.3 s at 200 components): not touched, it is the local
  helper's area.
- A nested mirrored part whose original stays outside a pasted assembly comes along as a plain solid.

## Tests run

TESTS

## Change list

- Joints on a copied sub-assembly stay where they are.
- A copy made inside a sub-assembly shows in all its copies.
- A linked part whose file was moved is found again; one whose file is gone can be kept as it is.
- Get Latest no longer opens an extra tab.
- What is pasted into another design can be seen at once.
- Hardware picks an M4 screw for a 4.4 mm hole.
- Large assemblies open, undo and rebuild faster.
