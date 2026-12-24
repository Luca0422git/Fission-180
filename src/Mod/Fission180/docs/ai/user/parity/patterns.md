<!-- A copy of docs/fission180/parity/patterns.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Rectangular Pattern, Circular Pattern, Pattern on Path, Mirror (outline 7.6)

Source: Fusion's documented behaviour (public help topics on the pattern commands and Mirror)
and everyday use. Not yet checked against Luca's own screen captures (outline 2.4); the
choices marked **(assumed)** below need his confirmation. Implemented in
`src/Mod/Fission180/fission180/pattern_ui.py` (dialogs, commands, pickers), `mirror_ui.py`
(Mirror's command), `pattern.py` (the document side, no GUI) and `pattern_core.py` (where the
copies go, pure Python). Status: **first pass, not yet signed off**.

## Behaviour spec: Compute Option, Start Point, extrudes over several bodies (modify-2, 2026-10-14)

Sources (A = Autodesk help, blog or API reference; F = Autodesk Community forum; G = guess,
to be checked against Fusion):

1. Autodesk blog, "Understanding Compute Options for Mirror and Pattern in Autodesk Fusion"
   (https://www.autodesk.com/products/fusion-360/blog/autodesk-fusion-mirror-and-pattern-compute-options/).
2. Fusion API, `PatternComputeOptions` (OptimizedPatternCompute, IdenticalPatternCompute,
   AdjustPatternCompute) (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/PatternComputeOptions.htm).
3. Autodesk Community, "Trying to understand Pattern Compute Option: Optimized, Identical &
   Adjust" (Jeff Strater: Adjust "recomputes each instance almost as if it were a separate
   feature")
   (https://forums.autodesk.com/t5/fusion-design-validate-document/trying-to-understand-pattern-compute-option-optimized-identical/td-p/6516163).
4. Autodesk help, "Create a pattern on a path"
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/GUID-EF6AC718-E891-42FE-A2B5-C289D320FEDF.htm);
   Fusion API `PathPatternFeatureInput.startPoint` (0 to 1 along the path), `isFlipDirection`,
   `isOrientationAlongPath`
   (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/PathPatternFeatureInput.htm).
5. Autodesk Community, "Pattern on path - start point value"
   (https://forums.autodesk.com/t5/fusion-design-validate-document/pattern-on-path-start-point-value/m-p/10867017).

| # | Fusion | Fission 180 | Source |
|---|---|---|---|
| C1 | Compute Option (Features): Optimized (the default), Identical, Adjust, at the bottom of the dialog | Same three, Optimized chosen; each has a tooltip saying what it does | A (1, 2) |
| C2 | Optimized: identical copies, fastest (the feature's faces copied) | The copies are FreeCAD's pattern of the feature (its tool moved): identical copies | A (1) |
| C3 | Identical: identical copies of the feature's result | Same as Optimized (the same result; there is nothing slower to choose in FreeCAD) | A (1), G (same result) |
| C4 | Adjust: every copy computed again where it lands, e.g. an extrude To Object ends on the object at every copy | An extrude (Fission 180's Extrude, FreeCAD's Pad / Pocket) is run again for every copy: its profile moved to the copy, the same extent (Distance, To Object, All, Through All); the object it goes to stays where it is. The copies are then joined or cut like the original | A (1), F (3) |
| C5 | Adjust on other features | A hole with Extents To ends on its face or plane at every copy, a revolve To Object turns to its object, a plain fillet or equal chamfer picked with one of them (or an extrude) goes on each copy's own edges (2026-12-22). What ends the same everywhere (a hole of a set depth or through all, a full revolve) stays identical, no message | A (1), F (3), G (fillets) |
| C6 | A copy that cannot be computed where it lands | The pattern step says which copy and why ("Copy 2 of Extrude 2: ..."); the dialog shows it and OK waits | G |
| C7 | Compute Option shown for Pattern Type Features only | Same (hidden for Faces and Bodies) | G |
| P1 | Pattern on Path: Start Point, where along the path the pattern starts (0 = the path's start, 1 = its end) | A Start Point field (0 to 1, 3 decimals). The Distance is counted from that point along the path; every copy is moved by the step from the start point to its own point (Orientation Path Direction also turns it by the change of the path's direction there) | A (4), F (5) |
| P2 | Start Point before it is set | It shows where Fission 180 starts: the point of the path nearest to the objects (0 when they sit at the path's start). Typing a value fixes it | G |
| P3 | Copies running off an open path | The dialog says so (also when the Start Point pushes them off the end); OK waits | A (4) |
| P4 | Distance Type Extent / Spacing, Orientation Identical / Path Direction, Suppression on Pattern on Path | Already there (Distribution Extent / Spacing, Orientation, Suppression dots) | A (4) |
| M1 | A pattern of an extrude that cut several bodies | Fusion repeats the extrude's change in every body it changed: the pattern step lives in the extrude's own body and gets a hidden step in every other body the extrude changed (like the extrude's own hidden steps); undo, the timeline's Delete, suppress and the history marker treat them as one step | G (follows from Fusion's one-feature-many-bodies extrude) |

## Behaviour spec: patterns and mirrors of bodies in the timeline (fix-pattern-bodies, 2026-10-16)

Luca's report (CI #117 quick update): "using rectangular/circular pattern completely breaks all
bodies. the original object in the pattern can not be edited and if deleted, it breaks
everything else. it cant even be moved without breaking everything. any movements or edits to
the original will also happen to the other bodies." / "mirror has the same issues".
Root cause: the pattern step linked the source *body* and copied its current shape (its Tip),
so every later step of the original (a Move, a hole) reached the copies; a Combine of a copy
into the original made a dependency cycle ("The graph must be a DAG"); deleting the original
made the step fail (red).

Sources (A = Autodesk help, blog, support article or API reference; F = Autodesk Community
forum; G = guess, to be checked against Fusion):

6. Fusion API, `RectangularPatternFeature.bodies`: the pattern's "result bodies"; for a valid
   list "roll the timeline to immediately after the base feature node", as later operations
   can change them (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/RectangularPatternFeature_bodies.htm).
7. Fusion API, `CopyPasteBody.sourceBody`: a parametric copy's source list can come back empty
   or short when a source body "has been deleted or consumed by some other operation" (the
   copy stays) (https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/CopyPasteBody_sourceBody.htm).
8. Autodesk blog, "Editing Features in the Fusion Timeline to Modify Your Design: A Beginner's
   Guide (Part 4)": editing a step recomputes the steps after it
   (https://www.autodesk.com/products/fusion-360/blog/editing-features-in-the-fusion-timeline-to-modify-your-design-a-beginners-guide-part-4/).
9. Autodesk Community, "What is the difference between Delete and Remove a Component or Body?":
   Delete takes away the feature(s) that created the body ("hard delete"); Remove adds a
   timeline entry from which on it is gone ("soft delete"); for a referenced body use Remove
   (https://forums.autodesk.com/t5/fusion-design-validate-document/what-is-the-difference-between-delete-and-remove-a-component-or/td-p/6246554).
10. Autodesk support, "'Deletion warning...' and reference failures when deleting a component
   in a Fusion model": deleting what later features reference gives a deletion warning and
   then timeline warnings / reference failures, "expected behavior" for parametric modeling
   (https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Deletion-warning-and-reference-failures-when-deleting-a-component-in-a-Fusion-360-model.html).
11. Autodesk Community, "Can't delete bodies because of 'references' in the timeline?" (use
   Remove for a referenced body)
   (https://forums.autodesk.com/t5/fusion-design-validate-document/can-t-delete-bodies-because-of-references-in-the-timeline-help/td-p/6714471).
12. Autodesk Community, "Unable to delete part of pattern-generated bodies": Delete on one of a
   pattern's bodies deletes the whole pattern; Remove takes just that body
   (https://forums.autodesk.com/t5/fusion-design-validate-document/unable-to-delete-part-of-pattern-generated-bodies/td-p/9706609).
13. Autodesk Community, "Circular Pattern of Features": copied bodies are independent of the
   original (unlike components); timeline order matters
   (https://forums.autodesk.com/t5/fusion-360-support/circular-pattern-of-features/m-p/11232316).

| # | Fusion | Fission 180 | Source |
|---|---|---|---|
| B1 | A pattern / mirror (New Body) of a body copies the body as it stands at the pattern's place in the timeline | The step links the body's last solid step before it in the timeline order (`pattern.wanted_source`), never the body; the copies are that solid in the body's coordinates then | A (6), F (13) |
| B2 | Steps of the original made after the pattern (Move, a hole, a fillet) do not change the copies | Same | A (6), F (13) |
| B3 | Editing a step of the original before the pattern (from the timeline) updates the copies | Same | A (8) |
| B4 | Each copy is a body of its own: it can be moved, get features, be combined (also into the original) | Same; a Combine of a copy into the original no longer makes a dependency cycle | F (13), G |
| B5 | A step added at the history marker while it stands before the pattern is part of what is copied | Same: the new step goes in before the pattern in the timeline (`timeline_ops.rank_before_marker_step`, also before a component step) | A (8), G |
| B6 | The pattern dragged along the timeline copies the body as it is at its new place; it cannot go before the body's first step | Same (the refusal names the step it needs) | G |
| B7 | History marker before the pattern: its bodies do not exist yet | The step rolls back (greyed) and its copies are hidden; rolling forward shows them | A (6), G |
| B8 | Delete on the original after the pattern | The copies stay as they are; the pattern step shows a warning (yellow, not red: nothing after it fails) saying the copies keep their shape; Undo brings everything back. Fusion: Delete takes the creating features away after a deletion warning, and later features then show warnings / reference failures; what it then shows for a pattern's copies is not documented | A (7, 10), F (9, 11), G (copies kept: Luca's ask) |
| B9 | Remove (MODIFY > Remove) of the original after the pattern | The original is gone from that step on; the copies are unchanged (they copy it as it was) | F (9) |
| B10 | An old design (saved before this fix) | Opened the new way: while the file is read each pattern of bodies is linked to its body's step before it, and once it is open the copies are computed again (a log line says so); the moved copies go back where the pattern put them | G |
| B11 | A body in a moved (turned) component, patterned along its own axes | The copies land beside it in the same component (the solid is taken in design coordinates with the component's placement; before, a turned component put the copy elsewhere) | G |
| B12 | A copy is picked like any body, also after the design is opened again | Same (before, FreeCAD showed the copies' hidden copy features on opening and a click picked those: Move could not take a copy) | G |

## What gets built

| Pattern Type | Built as |
|---|---|
| Features | FreeCAD's `PartDesign::LinearPattern` / `PolarPattern` / `Mirrored` (Direction 2 is LinearPattern's second direction). FreeCAD 1.1 also repeats dress-up features (fillets, chamfers). Pattern on Path and features FreeCAD cannot repeat use Fission 180's `PatternFeature` (`PartDesign::FeaturePython`): the feature's tool, or the difference it made, copied |
| Faces | `PatternFeature`: the picked faces are closed into a solid with the faces around them (a hole's wall gives the hole's cylinder, a boss's side and top give the boss); the solid is cut (a hollow) or joined (material) at every copy |
| Bodies | Rectangular / Circular / Path: **one new body per copy**, like Fusion (a top-level step + one small copy feature per new body). The step copies the source body as it stands right before it in the timeline (B1-B10 above: it links that step, `Source`, and keeps the body's name in `SourceBody`). Mirror: Operation **New Body** (the same) or **Join** (`Mirrored` in "Whole shape" mode inside the body) |

Every feature carries `Fission180Type`, so the timeline shows Fusion's step name and a
double-click opens Fission 180's dialog (also on plain FreeCAD patterns from older files).

FreeCAD 1.1.4 stores `LinearPattern.Spacings2 = [0.0]` by default, which stacks a second row
on the first (core patch #4 fixes it in C++). Fission 180 always writes both spacing lists, so
two-direction patterns are right on stock FreeCAD and in old files too (golden
`pattern_rect_hole_grid_fusion` passes on stock 1.1.4, `plate_hole_grid` needs the patch).

## What the user does (and what Fission 180 does)

| Fusion | Fission 180 |
|---|---|
| CREATE > Pattern > Rectangular / Circular / Pattern on Path, CREATE > Mirror; nothing selected: the dialog waits | Same. A hint says what to click; the model does not change until there is something to pattern |
| Started with features selected (timeline) / faces / a body | Taken at once, Pattern Type set to match; the next box (Direction, Axis, Path, Mirror Plane) is the active one |
| Pattern Type Faces / Bodies / Features / Components | All four (Components since components-2, 2026-10-14; **Autodesk**, *Create a rectangular pattern*: "Components duplicates components in an assembly and distributes them according to the pattern settings"). A pattern of components makes instances of the component ("Spoke:2", ":3" ..., `instances.py`): a change to the component shows in every copy. Click the component in the window (the one just below the active component) or its browser row; a body in no component and a copy are refused with the reason; the axes and directions are taken in design coordinates (`component_pattern.py`). Rectangular, Circular and Pattern on Path; Mirror's Components is greyed (not built) |
| Objects: click features in the timeline (Features) | Same; a click on a face in the view takes the feature that made it; a sketch is refused with the reason |
| Selection boxes: blue while they take the clicks, click one to make it active, x clears | Same |
| Direction: an edge, an axis, a flat face (its normal) | Same; the origin X / Y / Z axes are drawn while a direction or axis box waits and can be clicked where the part does not hide them |
| Direction 2 offered at right angles | **(assumed)** After Direction 1 Fission 180 offers the origin axis (or an edge of the part) at right angles in the floor plane, Quantity 1 |
| Directions: two edges in a row (Fusion's Directions box takes the first edge as Direction 1, the next as Direction 2) | Same, with two boxes: once Direction 1 is picked (and something to repeat is picked), the Direction 2 box is the blue one and the next edge or axis clicked replaces the one offered at right angles; then the Objects box takes the clicks again. A second direction once chosen is not asked for again: clicking Direction 1's box and an edge replaces Direction 1 only; an edited pattern's Direction 2 counts as chosen when it is in use (Quantity 2 more than 1; in a sketch pattern also a line picked for it), else the next edge after Direction 1 is Direction 2, as in a new pattern. With nothing picked to repeat yet, the Objects box comes after Direction 1 (as before). The sketch Rectangular Pattern the same (`sketch_pattern_tool.field_after`, also when a saved pattern is edited). **(assumed)** A second direction picked by hand gives Quantity 2 Direction 1's quantity while it is still 1 and was not typed (`pattern_core.second_quantity`; 2 if that would pass 2500 instances): Fusion's default there is not documented and not in the research notes. Scenario `patterns_two_directions` |
| Quantity, Distance, Distribution Extent / Spacing, Direction Type One Direction / Symmetric, per direction | Same. Extent: the distance from the original to the last copy; Spacing: the gap. A negative distance goes the other way. **Symmetric (assumed):** the quantity counts each side, the original shared (Quantity 3 gives 5 in a row), the distance is measured on each side |
| Circular: Axis (an axis, an edge, a round face's axis), Type Full / Angle / Symmetric, Quantity, Total Angle | Same. Angle: Quantity copies from the original to Total Angle (360 = Full). **Symmetric (assumed):** Quantity and Total Angle per side. Switching to Angle starts at 180 deg, Symmetric at 90 |
| Pattern on Path: Path (an edge or sketch curve), Start Point, Distance, Quantity, Distribution, Direction Type, Orientation Identical / Path Direction | Same. The copies start at the Start Point (until one is typed: the point of the path nearest to the objects); closed paths go round; Path Direction turns the copies with the path (about the path's plane). Running off an open path's end is said in the dialog. A sketch's browser row as the path takes all its curves (chained) |
| Mirror: Objects, Mirror Plane (origin plane, flat face, construction plane), Operation for bodies | Same. The origin planes are the big squares of Create Sketch; a square in front of the part takes the click, the part takes it where it is in front |
| Values take parameters and formulas | Same for the distances, the angle and the quantities; a symmetric pattern's gaps are expressions of its spacing, so the copies follow a parameter change. A quantity that follows a parameter is rounded to a whole number; a pattern with one is built by Fission 180's `PatternFeature` (FreeCAD's features cannot change their number of copies from a parameter); the arrows of the Quantity box make it a plain number again. A pattern of bodies or of components follows its quantity too: copies are added or taken away after the recompute (`pattern.follow_counts`, `component_pattern.follow_counts`) |
| Live preview of the copies | Same (FreeCAD's feature, recomputed 60 ms after a change) |
| Compute Option Optimized / Identical / Adjust (Features) | Same: see C1-C7 above (Adjust runs an extrude, a hole To or a revolve To again at every copy) |
| Blue arrows to drag the distances; a handle for the angle | One blue arrow per direction (Rectangular), one along the path (Path), a curved one for Total Angle (Circular, Angle/Symmetric, dragged round up to a full turn). Drawn on top of the part |
| Errors shown in the dialog, OK waits | Same; nothing is printed to the Report view while the dialog is open. **Fission 180 limit:** at most 2500 instances in one pattern (50 x 50 holes take about 20 s to build here); more is refused with the count, so a typo cannot freeze Fission 180. A quantity is taken when the field is left (typing 1000 does not build 1, 10 and 100 copies on the way) |
| OK / Enter, Cancel / Esc, one undo step, Ctrl+Z in the dialog cancels it | Same |
| Double-click in the timeline edits it | Same (all four kinds, every Pattern Type) |
| Deleting a pattern of bodies deletes its bodies; Delete on one of its copies deletes the whole pattern (source 12) | Same, one undo step (2026-12-22); Remove takes one copy |
| Suppression: a dot on every copy, click one to leave that copy out | Same for Rectangular, Circular and Path patterns (dots drawn over the part; a left-out copy's dot turns grey; clicking it again puts the copy back; unticking Suppression makes every copy again). FreeCAD's pattern features cannot leave a copy out, so a pattern with suppressed copies is built by Fission 180's `PatternFeature` (same result otherwise); a pattern of bodies simply makes fewer bodies |
| Objects picked in any order (the hole in a boss before the boss) | Repeated in timeline order, like Fusion (FreeCAD repeats them in list order: the copied boss filled its own hole) |
| Fusion has no active body: a feature of any body can be picked | Same: the dialog takes the body of what is clicked (and makes it active); features of two bodies in one pattern are refused with the reason |
| Picked features and bodies are shaded in the view | Same (blue), also when they are picked in the timeline |
| Changing a pattern keeps what was built on it (a sketch on its top face, a fillet on its edges, a Press Pull of its face) | Same. When a change needs the other kind of feature (FreeCAD's pattern cannot leave a copy out, follow a parameter in its count or repeat faces) Fission 180 rebuilds the step and moves every link to it over to the new step, each face / edge found again by where it is |
| Deleting the feature a pattern repeats | The pattern adds nothing and shows a warning in the timeline (FreeCAD kept the copies of the deleted hole and froze the steps after it); edit it to pick others. Undo brings everything back |
| Deleting the body a pattern of bodies copies | The copies keep their shape; the step shows a warning saying why (B8; before 2026-10-16 it failed, red) |

## Known gaps (never faked: shown greyed with the reason, or listed here)

| Fusion option | Why not yet |
|---|---|
| Mirror of components (Pattern Type Components in Mirror) | Not built: greyed with the reason (the patterns of components are) |
| Adjust of a hole with a modeled or tapered thread, a fillet with several sets, a two-distance chamfer | Their copies stay identical |
| A pattern of an extrude that intersected several bodies | The cut through several bodies is repeated in each (M1); an Intersect's other bodies are not intersected again (a Join merged its bodies into one, so its pattern is in that body anyway) |
| Optimized faster than Identical | Both are FreeCAD's pattern of the feature's tool: the same result at the same speed |
| Faces: copies "heal" into different surroundings | The closed faces are copied as they are (a hole copied into a thicker area stays as deep as the original). Faces that do not close up with one face around each opening (a fillet's face) are refused with the reason |
| A pattern of bodies whose references lie in another body with a moved placement | The references are read in the copied body's coordinates |
| Editing a pattern of bodies shows the body as it is now, not as it was at the pattern (Fusion rolls the design back to the step being edited) | An edge a later step made or moved is refused with the reason ("That was made after this pattern..."); origin axes and planes always work |
| Pattern on Path: Start Point dragged along the path in the view | Typed in its field only (no handle on the path yet) |
| Timeline icon of Pattern on Path | Named "Pattern on Path", shown with the Rectangular Pattern's icon (there is no icon of its own yet) |
| Patterning a pattern step alone | Repeats the step's copies, not the original it copies (as Fusion's pattern feature stands for its copies); pick the original step too for whole rows |

## Tests

- Scenarios (real clicks, keys, drags; any Report-view error fails them):
  `patterns_rect.py`, `patterns_circ.py`, `patterns_mirror.py`, `patterns_path.py`,
  `patterns_suppress.py`, `patterns_params.py`, `patterns_qa.py` (wrong picks, Ctrl+Z in the dialog, type switch, timeline delete of a body
  pattern, save and reopen). Volumes and positions checked with hand-derived formulas.
- QA scenarios (break-and-fix pass, 17 paths): `patterns_qa_paths.py` (beginner with nothing
  picked, values and direction before the objects, Esc in the middle of a pick, values while
  the preview runs, arrows dragged far and back, Enter in Quantity), `patterns_qa_edit.py`
  (three timeline edits with Ctrl+Z inside one, undo/redo through them, a boss on the pattern's
  top face kept through a rebuild and a taller box, Ctrl+S with the dialog open, reopen and
  edit), `patterns_qa_part.py` (a second body, a construction plane as mirror plane, the
  repeated hole deleted, E / F / Delete with a dialog open), `patterns_qa_more.py` (Press Pull
  after a rebuilt pattern, a pattern of a pattern, Total Angle 270 typed and dragged),
  `patterns_qa_features.py` (two steps picked in the wrong order, a Faces pattern following the
  hole, a fillet's face refused in words, the copied body deleted).
- Golden models (ops `rectangular_pattern`, `circular_pattern`, `path_pattern`,
  `fusion_mirror`, `pattern_edit` in `fission180/ai/ops/pattern_ops.py`, the dialogs' code):
  `pattern_rect_hole_grid_fusion`, `pattern_rect_symmetric_bosses`,
  `pattern_circ_faces_bolt_circle`, `pattern_circ_symmetric_holes`, `mirror_features_yz_fusion`,
  `mirror_body_join_face`, `mirror_body_new_body`, `mirror_faces_hole`, `mirror_fillet_feature`,
  `pattern_bodies_rect_new`, `pattern_path_bosses`, `pattern_path_circle_turned`,
  `pattern_symmetric_parameter`, `pattern_edit_quantity_fusion`, `pattern_rect_suppressed`,
  `pattern_circ_suppressed_bodies`, `pattern_fission180_extrude`, `mirror_hole_and_its_pattern`,
  `pattern_quantity_parameter`, `pattern_rect_features_any_order`,
  `pattern_edit_keeps_later_fillet`.
- Unit tests: `Fission180Tests/unit/test_pattern_core.py`.
- fix-pattern-bodies (2026-10-16): scenarios `fixpattern_rect.py`, `fixpattern_circ.py`,
  `fixpattern_mirror.py`, `fixpattern_path.py` (steps in `gui/fixpattern_steps.py`: the
  original moved after the pattern, a hole cut in it after the pattern, its Extrude 1 edited
  from the timeline, the original deleted, undo / redo, save and reopen; rectangular: a copy
  moved on its own), `fixpattern_marker.py` (a Combine of the copy into the original, the
  marker before the pattern, a boss added there, rolled forward), `fixpattern_old_file.py`
  (`fixtures/pattern_bodies_v1.FCStd`, saved by the old code, opened and upgraded). Golden
  models `pattern_bodies_move_original_after`, `mirror_body_new_body_move_after`,
  `pattern_bodies_in_moved_component` (all three fail on the old code). Unit:
  `test_timeline_core.StepAtMarkerBeforeRootStepTests`.
- modify-2 (2026-10-14): scenarios `modify2_pattern_adjust.py` (a wedge, a hole cut up To Object its slope, three copies: Optimized leaves them blind under the slope, Adjust takes each up to the slope where it lands, each copy measured; edit, Cancel, undo, save/reopen), `modify2_pattern_path.py` (an L path, Start Point 0.25 moves the copy, Start Point 1 refused, edit), `modify2_bodies.py` (the pattern of a cut through two bodies cuts both, undo, edit, save/reopen, timeline Delete). Golden models `modify2_pattern_adjust_to_slope`, `modify2_pattern_identical_to_slope`, `modify2_pattern_path_start_point`, `modify2_pattern_path_auto_start`, `modify2_pattern_multibody_cut`.

## Lessons for other dialogs

- FreeCAD reads a pattern spacing of exactly -1 as "use Offset": a symmetric walk of gaps must
  never contain -1 (it is moved by a nanometre).
- List properties take a whole-list expression (`list(Offset.Value; ...)`, plain numbers), not
  per-element expressions.
- A PartDesign body takes its base feature's shape *without* the shape's placement: bake the
  placement into the geometry (`transformShape(matrix, True)`) before handing a shape over.
- `Part::FeaturePython` outside a body that links into one needs the `...Global` link types,
  or FreeCAD prints "Link(s) ... go out of the allowed scope".
- A click on an overlay drawn over the part also selects the part on release: remember the
  overlay click and ignore the selection that follows (`OVERLAY_CLICK_S`).
- Keep the word "error" out of scenario step names: the harness reads it in the log line.
- PartDesign features already have a `Suppressed` (bool) property: a Python feature adding its
  own `Suppressed` list silently keeps the bool (Fission 180 uses `SuppressedCopies`).
- Rebuilding a step as a new object drops every link to it (FreeCAD clears links to a deleted
  object, silently): move them first (`pattern.relink_dependents`, faces found again by place).
- FreeCAD's pattern features return without touching their shape when nothing is left to
  repeat (`originals.empty()`): an App observer's `slotRecomputedObject` can set the shape
  right after (`pattern.OrphanWatch`); setting `Shape` there does not leave the step touched.
- A flat drag handle is a sliver when its plane is seen nearly edge-on, and a press that misses
  it lands on the part behind it: give handles some thickness in every direction, and never
  take the release after a press on a handle as a pick (`PatternPanel._button`).
- OpenCASCADE's Python errors print as "<unknown exception data>": catch them in a Python
  feature's `execute` and raise a sentence instead.

## Value boxes and typing over the view (2026-10-13)

Every drag handle of this dialog has a value box beside it (`taskui.ValueBoxes`): it shows the
field's text with units, follows the handle, takes a value or formula (Enter = OK, a click away
keeps it), never covers a handle or another box, and goes with the dialog. A digit, minus or
decimal point typed with the mouse over the 3D view goes into the box of the handle last dragged
or hovered (else the main one), with its text selected (`taskui.TypeOverView`; FreeCAD's view
keys 0-6 no longer turn the view while the dialog is open). Which handle a digit goes to is
Fission 180's guess at Fusion's rule.

## Wave 7, the book parity report (2026-11-11)

| Behaviour | Source | Fission 180 now |
|---|---|---|
| A Circular / Rectangular Pattern of features repeats a Split Face among them (Saturn V: every copy's fin is split) | Book | `pattern.repeat_splits`: the lines each picked Split Face drew are drawn on each copy. It refused the whole pattern ("does not change the part, so there is nothing to repeat") |
| A split face stays split under later features | Book (page 20) / every-day Fusion | A step after a Split Face that would merge the split away is built without Refine (`split_face.keep_splits`: looked at after the step was built, switched, built again): FreeCAD's Refine has no way to keep one edge. A step that leaves the split alone, or uses it up (Press Pull on one half), keeps its Refine. Where a switched step lands flush on an older face the two faces stay two, but no line is drawn between them (`seam_edges`: faces of one surface show as one, the Split Face's own lines are kept); Refine comes back when the Split Face is deleted or suppressed |
| Directions are picked on edges | Book (Play Brick). Whether Fusion takes a flat face as a direction at all: Guess (Fission 180 does, by its normal) | A click a few pixels beside a straight edge of the face it hit means that edge (`PatternPanel._edge_meant`, 12 px) |
| Quantity takes a parameter | Book (Metric Bolt: a pattern of bodies with Quantity = "Quantity") | Features and faces: as before (the formula is kept). Bodies: the number the formula gives now is taken and the dialog says that it is kept as a number (each copy is a body of its own); it was refused |
| Performance of a 25x pattern of two crossing swept grooves (the knurl) | Book ("Fusion does this in seconds") | 30-40 s on the test machine, built once per value shown, not again by OK (scenario `book_modify_knurl`). One boolean of all copies is the fastest route measured (27 s; one by one 55 s; in batches of copies that do not touch 31 s): the time is the kernel crossing 50 swept B-spline grooves. Fusion's "Optimized" (pattern the faces) is not built |

## Wave 7, second pass (branch `sf/book-modify-c`, 2026-11-11)

A = Autodesk (help, blog, staff on the forum), F = forum, B = the book (through the parity
report), G = guess.

| Behaviour | Source | Fission 180 now |
|---|---|---|
| The preview of a pattern is not the built feature | A: the blog on compute options speaks of a preview that "shows exactly what you want" while OK gives another result | Copies that would be slow to build (many swept faces: a knurl) are shown as shaded copies of the faces the picked features made; the dialog says "Preview: 24 copies. Built when you press OK." Plain copies (holes, bosses, the Metric Bolt's 40 straight knurls) are built live as before (`pattern_light.py`) |
| A big pattern takes time | A (support): "any pattern large enough will cause some performance issues"; B: the 25x knurl "in seconds" in Fusion | OK builds heavy copies once, in a command-line FreeCAD of its own: the window stays alive, a small window says what is built and for how long, Cancel stops it, the memory goes back (`pattern_progress.py`). The kernel still needs half a minute for 25 crossing pairs of grooves (38 s of processor with the report's threaded body): OpenCASCADE's surface intersections; one boolean of all copies is the fastest sound route of seven measured (session log) |
| Quantity takes a parameter, also for bodies | B (Metric Bolt) | A pattern of bodies keeps the formula; its copy bodies are added or taken away when the parameter changes, in the parameter change's own undo step when it is made in Change Parameters (`pattern.follow_counts`). A pattern of components too since 2026-12-17 (`component_pattern.follow_counts`: instances added or removed; headless `follow_parameters_check`, scenario `follow_parameters`) |
| Symmetric: is Quantity each side or in all? | A: ambiguous for the sketch pattern ("the specified number of copies in two directions") and silent for solids; B: sketch patterns, Quantity 5 gives 5 | Not changed in this pass: solid, body and component patterns count each side (Quantity 3 gives 5), sketch patterns (sketch-b) count all. Open, with what a change touches, in the session log. Looked again on 2026-12-17 (the research notes, the book report: its two Symmetric cases are both sketch patterns): still no source for the solid patterns, so not changed; to be checked in Fusion |
| Mirror started in an assembly | G | Starts with a sub-component active and with the root active when only components hold solids; the mirror image of a body goes into the body's component (`book_modifyc_mirror_assembly`) |
| Undo while a command's dialog is open | G (Fusion's own commands grey Undo out; an add-in's command is run when another command ends it: A, Brian Ekins on `isExecutedWhenPreEmpted`) | Undo (toolbar, menu, Ctrl+Z) cancels the command being made, in every dialog; nothing of it is left on the Redo list (`preview.dialog_takes`) |

Scenarios: `book_modifyc_knurl` (53 checks), `book_modifyc_knurl_piston` (24),
`book_modifyc_pattern_quantity` (58), `book_modifyc_mirror_assembly` (40),
`book_modifyc_undo_in_dialog` (59). Golden model `book_pattern_bodies_follow_quantity`.
Benchmark: `Fission180Tests/headless/pattern_benchmark.py`.

## Copies at the points of a path (2026-12-24)

| What | Source | Fission 180 now |
|---|---|---|
| Pattern on Path, Distance Type "Path Points": a copy at every point of the path (the ends of its curves). Quantity, Distance and Direction Type are not asked: the drawn path says how many and where; Start Point says at which point the original stands | - (Fission 180's own) | The same step as the other Pattern on Path, for features, faces, bodies and components; it follows the path. Also along every curve of a 3D sketch. Made for the copies at single points of Partdown files |
