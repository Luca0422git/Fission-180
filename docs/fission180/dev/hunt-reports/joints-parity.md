# joints-parity: the assembly motion tools (parity round of 2026-12-22)

Branch `parity/joints`. List: G-05, G-89, G-17, G-39, G-40, G-29. The spec with sources:
`docs/fission180/parity/joints.md`.

## Next

Both lists are done. Round 2's mechanisms, drag speed and "which joints fight" are in `mechanisms.md`.

## Built

- **G-05, a drag moves the whole mechanism.** `mechanism_core.py` (the maths, numpy), `mechanism.py`
  (reads the joints, writes the places back), used by `joints_drag.DragSession` when the pressed part
  hangs on several joints or in a closed loop; a part on one joint is dragged as before. Try it: any chain
  of Revolute joints, drag its end. Checks: `Fission180Tests/headless/mechanism_check.py` (four-bar
  linkage by its crank, rod and rocker, parallelogram through two turns, crank and slider against the
  formula, six-joint arm, arm with limits, gears on a carrier tied by a motion link, components inside
  components, one undo step, Esc, Revert), `unit/test_mechanism_core.py`, scenario `joints_chain_lock`.
- **G-89, ASSEMBLE > Tangent Relationship.** `tangent.py`, `tangent_ui.py`; ribbon, Command Search,
  timeline, browser (Joints folder), tooltip with picture, AI tool `tangent_relationship`. Try it: a disc on
  a Revolute joint, a block on a Slider, a face of each; drag the disc. Checks: `mechanism_check.py`
  (`round_cam`, `flipped_cam`, `oval_cam`, `free_component_touches`, `refusals`: heights worked out by
  hand), scenario `tangent_cam`.
- **G-17, contact.** `contact.py`: contact sets now also stop motion studies, parts that move against each
  other, and what a motion link takes along; a fast drag or a large value no longer carries a part through
  a thin wall (it did: only the end of each move was looked at). Checks: `mechanism_check.py` (`thin_wall`,
  `study_with_contact`, `linked_part_touches`, `contact_stops_the_arm`), scenario `joints2_slider`.
- **Contact that pushes** (round 2). A part driven into another moves it when its joints allow it: Geneva drive,
  ratchet and pawl, cam and follower with a Rest as its spring, a pushed block; in drags, Drive Joints, animations
  and motion studies. `contact.Bumpers`, `outline_core.py`. Try it: two blocks on sliders, ASSEMBLE > Enable All
  Contact, drag one into the other. Checks: `headless/pushing_check.py`, `unit/test_outline_core.py`, scenario
  `pushing_contact`.
- **G-39, the Motion Study graph.** The graph was there since wave 7; new: a point is dragged to another
  step and value, right-click > Delete Point. Checks: `test_motion_core.DraggedPointTests`, scenario
  `book_joints_study`.
- **G-40, Lock / Unlock** in a joint's browser menu, padlock on its row; AI: `drive_joint` with `lock`.
  Checks: `mechanism_check.py` (`locked`), scenario `joints_chain_lock`.
- **G-29, the question about moved components** also before Create Sketch, every CONSTRUCT command,
  Combine, Split Body, Duplicate With Joints and Tangent Relationship. Check: scenario `position_question`.

## Fixed

- Revert Position after a drag of a chain put back only the parts beyond the first joint: the places of
  all parts the drag moves are remembered now.
- Two free groups tied only by a motion link follow each other in a drag.

## Closed already

- G-40's Animate Joint Relationships and G-39's graph: wave 7 (`joints_ui.animate_relationships`,
  `joints_motion_ui.StudyGraph`).
- G-29 for Joint, As-built Joint, Joint Origin and Rigid Group: wave 4 (`joints_ui.position_prompt`).

## Not done, not confirmed

- Autodesk's sites cannot be opened from here; what is known comes from search excerpts. Not confirmed, so
  marked **Guess** in the spec: how Fusion shares a pull between joints; which commands beside the joint
  commands and Create Sketch ask about moved components; dragging points on the study's graph; where a
  tangent relationship is listed; that a free component slides without turning.
- Contact pushes by shape alone: no weight, friction or bounce. Parts drawn into each other cannot be minded; the
  move says so. How exactly Fusion pushes was not found.
- `docs/ai` has to be made again (`make_ai_docs.py`): new tool `tangent_relationship`, `drive_joint`'s `lock`,
  changed `parity/joints.md`. The parity checklist too.
- Nothing here needs a full build.

## Tests run

Round 2: see `mechanisms.md`. Round 1:

On FreeCAD 1.1.4, `origin/develop` merged (nothing new had come in):

- Unit: `Ran 7057 tests in 2791.781s`, `FAILED (failures=6, errors=1, skipped=24)`: all seven are the
  generated files that are not committed (`test_ai_docs_contract` six, `test_parity`'s committed checklist).
  In a copy with `parity.py`, then `make_ai_docs.py` run, those two files: `Ran 59 tests`, `OK`.
- `mechanism_check`: `mechanism done 97`, `joints_reach_check`: `joints reach done 24`,
  `assembly_hunt_check`: `assembly hunt done 74`, none BAD.
- Window scenarios: 215 different ones that touch joints, components, sketches on faces or replays, all PASS
  (among them `tangent_cam` 65 checks, `joints_chain_lock` 43, `position_question` 23, `book_joints_study` 64,
  `joints2_drag` 80, `replay_14_strandbeest`, `replay_15_gear_train`, `replay_16_robotic_hand`, `vex_robot`).
  Not run: the other scenarios (drawings, simulation, VR, most sketch ones).
- `check_waits`: 0 fixed waits.
- `--only headless`: `1121 calls, 0 failed, 225 tools called, 0 missing`; documentation examples `260 items, 0 failed, 1985 calls`; agent, Auto Timeline and recognition 0 failed.

## Change list

- Drag any part of a mechanism and everything joined to it moves along: linkages, cranks, robot arms.
- New in ASSEMBLE: Tangent Relationship keeps a face touching another one, for cams and followers.
- Right-click a joint > Lock holds it where it is; Unlock frees it.
- With contact on, a part pushes the next one along when its joints allow it: Geneva drives, ratchets, cams.
- With contact on, parts also stop where they touch in motion studies, and nothing slips through thin walls.
- Points on the Motion Study graph can be dragged, and deleted with a right-click.
- After moving components, Create Sketch, construction planes, Combine and Split Body ask first whether to
  keep the new position.
- Claude can lock joints and make tangent relationships.
