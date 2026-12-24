# Bug hunt 2026-12-21: assemblies

Branch `hunt/assemblies`. Every fix below has a check in
`Fission180Tests/headless/assembly_hunt_check.py` (run by `unit/test_assembly_hunt_freecad.py`, about
7 seconds) that failed before the fix, unless it says otherwise.

## Fixed

The commits, in order: be2d9eba (1-5), 7f1419df (6-12), 22cab359 (13-16), dc7a118e (17-20),
d542c2da, a1d59d5e and c0739b23 (follow-ups; 19 is in the last).

1. **Rigid Group: its first component deleted, the others came loose.** Every hidden lock was tied to
   the first member. The locks are made again between those that remain, in the same undo step.
2. **Rigid Group and Contact Set: a component listed twice** was locked to itself. Each counts once; one
   component twice is refused.
3. **A false "could not remove Motion Link" warning** when a jointed part was deleted: the link had
   already gone with its joint.
4. **A deleted joint stayed in its Motion Study**, and the next new joint got its name and was driven by
   the old keys (a slider moved 60 mm). The joint leaves every study in the same undo step.
5. **A joint on a loose solid (no component, no body) landed in the wrong place** after the solid had
   moved: the snap points kept for a shape were those of the place it was first looked at.
6. **A hinge on a turned loose solid always read 0 degrees**, so a four-bar linkage of loose solids could
   not be driven. A loose solid's shape is read without its placement now (`joints.geometry`).
7. **Pin-Slot after Undo and Redo: the pin no longer slid the whole way** (asked for 7 mm, got 4.4). The
   joint origins were worked out half way through the Redo.
8. **A new part got the place of a deleted one.** FreeCAD gives the name again: the new part counted as
   "moved since the last capture", and Revert threw it where the deleted one had stood. The same for a
   joint's counted turns.
9. **A component's own body jointed with a component inside it**, the outer one picked first: the whole
   assembly was thrown about and the joint could not be driven. The inner one moves now.
10. **Two grounded components and a joint that wants to move one**: both were turned at random, further
    at every rebuild, though grounded. A solve that cannot hold leaves everything where it stood, and
    the message names the two grounded components and what to click.
11. **Rigid Group: the only body of its first component deleted**: the others came loose (as 1).
12. **A Motion Link refused for its values** (0, no number) left a half-made link when made by a tool.
13. **Break Link deleted the component's joints**, rigid group locks and everything made on its faces.
    They go over to the bodies copied in, exactly where they were.
14. **Get Latest did not bring a body made in the other design since, nor take away one deleted there**
    (the component said "not found" for ever). It does both, as one undo step. (On opening a design
    it is done without an undo step, as before.)
15. **A body dragged into another component and back out**: its joint, switched off meanwhile, stayed off.
16. **Interference: a body listed twice** was compared with itself (all of it "interferes").
17. **A part changed size: what was jointed to it turned, stayed behind or broke.** A plate made longer
    than wide turned its jointed part by 90 degrees (a Rigid joint could not hold any more); a part
    turned 30 degrees ended at 69; a part on a slider stayed at its old height, inside the plate. Every
    joint keeps its value now (`joints.follow_geometry`, `_keep_stand`), also after Undo and Redo and
    in old designs. This is probably what a person meets first.
18. **A primitive box made much larger lost the joint on it** ("its face is gone").
19. **After Finish Rebuild a joint could be upside down inside** and not hold: the rim of the rebuilt part ran
    the other way round. Found by `rebuild_qa_joints` once the solver stopped hiding it (10).
20. **A joint's Type changed after it was put in a Motion Study**: its 60 degrees became 60 mm.

## Found then, closed since

- **Driving a linkage past its reach could flip it over**: it stops at the last place it reaches, on its own side
  (`joints_reach.py`, then `mechanism.py`; `joints_reach_check`).
- **A limit on a linked joint did not stop the joint that leads it**: it does, through any number of links
  (`joints.reach_limits`; `mechanisms_check`, the gear train with its rack).
- The message for several joints ("Rigid 1, Rigid 2 fights the others"): right now, and it names the joints they
  fight with (`fighting_check`).
- (2026-12-22) Change Parameters listed seven numbers of FreeCAD's joint, most of them 0 and without effect; now the
  limits that are switched on (`limits_as_parameters`).

## Not reproduced

- Joints of every type with offsets, Angle and Flip, Undo and Redo of each, every type changed into every
  other: right after 7. Limits the wrong way round, equal, huge; limits on a parameter.
- Save and open with links, limits, a study, a contact mode and counted turns: the same places and
  values. A copy's joint after its original was changed or deleted. Suppressed joints and groups.

## Tests run

On the final code (8b771c8521; `origin/develop` had nothing newer to merge):

- GUI scenarios, 70 of them, each `all passed`:

```
book_joints_edit: PASS (105 checks)
book_joints_survive: PASS (90 checks)
book_library2_joint_follows: PASS (73 checks)
exchange2_link: PASS (42 checks)
exchange_get_latest: PASS (65 checks)
joints2_modes: PASS (71 checks)
joints2_motion: PASS (101 checks)
joints2_nested: PASS (60 checks)
joints_asbuilt_group: PASS (135 checks)
joints_basic: PASS (86 checks)
joints_components: PASS (47 checks)
joints_delete: PASS (143 checks)
joints_drive: PASS (110 checks)
joints_hunt_context: PASS (120 checks)
joints_limits_parameter: PASS (66 checks)
joints_offset_parameter: PASS (71 checks)
joints_ok_during_preview: PASS (27 checks)
joints_types: PASS (230 checks)
assembly_three_levels: PASS (45 checks)
book_joints_ground: PASS (60 checks)
book_joints_limits: PASS (71 checks)
book_joints_motion: PASS (87 checks)
book_joints_snap: PASS (41 checks)
book_joints_study: PASS (57 checks)
component_copy_part_joint: PASS (15 checks)
components_handover: PASS (41 checks)
fixdecal_components: PASS (134 checks)
fixdecal_joints: PASS (89 checks)
inspect_interference_joint_move: PASS (25 checks)
joints2_drag: PASS (80 checks)
joints2_slider: PASS (87 checks)
joints_limits_drag: PASS (48 checks)
joints_motion_hunt: PASS (88 checks)
rebuild_qa_joints: PASS (81 checks)
replay_14_strandbeest: PASS (255 checks)
versions_link: PASS (25 checks)
book_components_nested: PASS (28 checks)
book_hardware_holes: PASS (56 checks)
book_hardware_joint: PASS (26 checks)
book_modifyc_mirror_assembly: PASS (40 checks)
browser_ghost: PASS (35 checks)
components2_pattern: PASS (278 checks)
drawing_driven_assembly: PASS (27 checks)
hardware_stack: PASS (76 checks)
modify_align_nested: PASS (20 checks)
replay_15_gear_train: PASS (158 checks)
timeline_hunt_gaps: PASS (75 checks)
timeline_hunt_round3: PASS (68 checks)
vex_duplicate: PASS (52 checks)
vex_insert_many: PASS (37 checks)
vex_joint_hole: PASS (51 checks)
vex_qa_real: PASS (74 checks)
vex_qa_shaft2: PASS (68 checks)
vex_shaft: PASS (41 checks)
book_components_move: PASS (38 checks)
book_modifyc_delete_component_steps: PASS (31 checks)
component_copy_part_move: PASS (20 checks)
components_move: PASS (219 checks)
modify_align: PASS (256 checks)
modify_align_points: PASS (224 checks)
modify_align_split: PASS (48 checks)
replay_16_robotic_hand: PASS (234 checks)
component_mirror_edit: PASS (26 checks)
components2_bodies: PASS (309 checks)
components2_marker: PASS (209 checks)
components2_move: PASS (349 checks)
insert_reopen: PASS (25 checks)
inspect_com_interference: PASS (79 checks)
journey_vex: PASS (322 checks)
vex_robot: PASS (13 checks)
```

- `--only headless`: `== [Fission 180] all passed`
- `check_waits`: `fixed waits 0 (allowed 0)`, `timer paced scenarios 0 (allowed 0)`
- `--only unit`: `Ran 6741 tests`, `FAILED (failures=3, skipped=16)`:
  - `test_every_generated_file_is_current` and `test_generator_script_agrees`: `docs/ai` has to be made again
    after this branch's changes to `parity/joints.md` and `parity/insert-export.md` (not committed, as the
    brief says). Tried in a copy: both pass after `make_ai_docs.py`.
  - `test_boilerplate_does_not_fill_the_results`: **fails on plain `origin/develop` (20ace31845) too**, not from
    this branch: the search answers `reference/align.md` where the test wants `troubleshooting.md`. For the parent.

Failures on the way, both fixed: `joints_asbuilt_group` (my own mistake in 10: an error when a rigid group
is what cannot hold) and `rebuild_qa_joints` (19).

## Change list

- Change the size of a part and whatever is jointed to it goes along, at the same angle and distance.
- Break Link keeps the component's joints, and the sketches made on its faces.
- Get Latest brings in bodies added to the other design, and takes away deleted ones.
- Deleting a component of a Rigid Group no longer frees the others.
- A deleted joint leaves its motion studies; a new joint no longer moves by the old one's keys.
- Revert Position no longer throws a new part to where a deleted one had been.
- Pin-Slot joints slide their whole way after Undo and Redo.
- Two grounded components are never moved by a joint, and the message says which to unground.
- A component's own body can be jointed to a component inside it, in either order.
