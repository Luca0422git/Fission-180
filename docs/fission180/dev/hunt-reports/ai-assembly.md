# Report: the AI connector building assemblies and drawings (branch parity/ai-assembly)

I was the AI app: a real MCP session (`fission180-cli mcp --headless`), and nothing but what the
connector says (instructions, tools/list, docs tools). Five mechanisms, built on develop (deb9993d)
and again on this branch: a toggle clamp, a 9:1 two-stage gear reduction, a drawer slide, a desk
lamp arm, a gripper with mirrored fingers on one motor.

## Next

- Everything planned is done; what is left is under "Not done" and "Wishes".

## Merged with the combined next version (1c51313345)

Both sides had given joints their limits. There is one way now, for `joint`, `as_built_joint`,
`edit_joint` and `edit_step`: a limit left out stays as it was, null switches one off, `{}` takes all of
that motion's off (my first version switched off what was left out). get_design and get_step show the
same row for a joint: components by id, angle / slide, limits, and in `limits_follow` the parameter a
limit follows.

Put right on the way (these failed on 1c51313345 alone too):
- The tool list was 259 characters over its limit: shorter texts for drawing_sheet, create_drawing and
  mine; the limit is as it was, the full rules are in get_help.
- `construct_plane` PlaneAlongPath on a sketch line picked at its end took the end point and was refused.
- The examples and tests of sketch_autoconstrain used a sketch that dimensions itself now
  (`dimensions: "none"` leaves it free), and nothing called tangent_relationship, find_bodies and
  move_to_component.

- The rebuild scenarios' helper took a step's `name` for its own argument.

Then `origin/develop` (f314a62a) was merged too, which contains that version. Two things of it met: check_design
listed the places and faces of every screw's own thread, which is meant to overlap (2,607 characters for one block
with two screws, limit 1,300): without them now.

## Before and after

One session each, one after the other, nothing else running. "Failed" = the connector answered with an error.

| Mechanism | Calls before | after | Failed before | after | Seconds before | after | Before | After |
|---|---|---|---|---|---|---|---|---|
| Toggle clamp | 113 | 43 | 3 | 0 | 28.5 | 15.0 | stood still once its nuts were on; no limits | moves, stops at its limits, drawing and 4 part sheets |
| Gear reduction 9:1 | 52 | 49 | 0 | 0 | 61.1 + a drawing stopped after 5 min | 186.2 | no drawing | turns 9:1, drawing and part sheets |
| Drawer slide | 33 | 32 | 1 | 0 | 6.9 | 9.4 | slid out of its rail | stops at 225 and 300 mm, drawing and part sheets |
| Desk lamp arm | 58 | 46 | 1 | 0 | 18.9 | 17.1 | screws from the wrong side; no limits | right, drawing and 3 part sheets |
| Gripper | 63 | 40 | 1 | 0 | 79.4, not finished | 176.4 | right finger did not turn, no drawing | both fingers 30 degrees on one motor, drawing, part sheet |

Read it with care: the calls "before" include finding out how things work, the calls "after" were made
knowing that, so fewer calls is only partly the tools' doing. What the tools did: no failed calls, the
wrong results gone, and five finished mechanisms where none was finished. The time of the last two is
drawings that did not exist before (`create_drawing` 91 s for the gearbox, 118 s for the gripper).
The gearbox's was 44 to 60 s in a fresh session: with other designs open everything is a little slower.

After it, in all five: motion right, limits hold, nothing overlaps along the travel, `check_design` OK.

## What went wrong before (each was an answer that said "Done")

1. **A mechanism stopped moving once a nut was on a bolt in it** ("the other joints let it go no
   further than 0 degrees"). A person building it in the window gets the same.
2. **No way to limit a joint.** `set_model_parameter` "Angle Max = 0" said Done and the joint turned on.
   The drawer slid out of its rail.
3. **A screw went in from the wrong side**: a selector looked at a part as it was drawn, everything
   else is in the design's coordinates. On an arm its joint had turned over, "lowest y" was the other side.
4. **A mirrored finger was the same component as the finger it came from**: "revolute joint between
   Finger left and Palm" for the right one, "it holds", and then nothing moved. Made a component of its
   own it turned 31 degrees where -30 was tied.
5. **Members of a slide shifted when their length changed** (300 to 400 mm: 50 mm to the left).
6. **The gearbox drawing never came** (stopped after more than five minutes).
7. **Four equal screws were four rows** with Qty 1, "(2)", "(3)" in the part number.
8. **drive_joint listed every body's volume and not one word on what moved**; motion_study gave only
   origins, so an arm turning about its own origin "stood still".
9. **insert_hardware said "Hardware iso4017"**: not the size, the place, the side, nor what holds it.
10. get_design's boxes were those of the part as drawn, not where it stands.
11. Two gears in contact were "overlaps by 0.00004 mm3" and the design NOT OK.
12. `drawing_sheet` add dropped the name without a word; a drawing with its scale given said "too big
    even at 1:200"; a parts list put on top of a view said nothing.

## Built

- **`edit_joint`** (new tool), and `limits` on `joint` and `as_built_joint`: how far a joint turns or
  slides, a number or a parameter; also offset, angle and flip of a joint.
- **A part's workshop sheet in one call**: `drawing_sheet` add with `bodies` and `dimensions`: four views,
  name, material and quantity, every step and hole position from one corner, each hole and round once
  with its count (`4x ⌀6.6`). The sheet shows the part level however it stands in the assembly, and stays so
  when it moves. `add_drawing_dimension` type `auto` does the sizes of one view.
- **`create_drawing` with `parts_list`** leaves room for the table; `dimensions` does the sizes.
- **`interference: true`** on `drive_joint` and `motion_study`: what overlaps at each step of a travel.
- `components_from_bodies` takes the mirror's own id and `parent` ("top" for the top of the design).

Checks: `Fission180Tests/headless/ai_assembly_check.py` (52, worked out by hand; run by
`unit/test_ai_assembly_freecad.py`), `unit/test_drawing_auto.py` (7). On develop 26 of the
first are BAD (a case that cannot run counts once).

## Fixed, for a person in the window too

- Joints: 1, 4 (second half) and 5 above (`joints.py`: `_riding_groups`, `_held_inside`, `_stays_as_built`).
  For 5 I chose: an As-built Joint keeps the parts where they were modelled and its origin follows the
  geometry. I could not confirm on Autodesk's pages what Fusion does when that geometry grows.
- Parts lists: equal hardware is one row with its Qty (a renamed screw keeps a row of its own).
- Balloons no longer run on into a parts list or another view when there are more than fit a side.
- Drawings are drawn once, not two or three times, when they are made (`drawing_holenote`, `just_drawn`);
  views of parts with many edges are drawn the quick way.
- Balloons: looking for the part under a balloon measured whole gears; now only the faces on the line of
  sight. A gearbox's parts list: 41 to 8 s. The same answer on 7,673 random lines, old against new.
- Without the window: joints follow a changed design (nothing did that), and FreeCAD's own solver no
  longer runs after Fission's.

## Fixed, for the AI only

Answers of the ASSEMBLE tools (what moved and how far, other joints, axis, twin joints, a body that shares
its component, a joint that puts one part into the other), get_design / inspect_design (what each joint
joins, limits, links, grounded, where each component stands), check_design (joints that do not hold, loose
parts), insert_hardware (what, where, which side, held by what, what it runs into).

## Not done, not confirmed

- Drawings of gears still take 1 to 2 minutes: what is left is mostly FreeCAD's own hidden-line work (C++; needs
  a full build). An AI app that gives up after a minute would not see the answer.
- Interference between two gears takes 3 to 5 s each time; a study of a gearbox with three steps 15 to 19 s.
- Dimension texts of short vertical sizes stand on their line in the DXF picture (as before).
- The parts list of a sheet that is too small covers a view; the answer says so, it does not pick a
  bigger sheet by itself.
- Change Parameters in the window still lists a joint's switched-off limits as 0 (hiding them would
  renumber d1, d2 of designs that exist).

## Wishes for the shared parts

- **Executor**: every build answer ends with the volume and size of every body. With 13 bodies that is
  most of the answer, call after call; only the bodies that changed would do.
- **plan_approach**: "build a toggle clamp ... and a drawing" in an empty design planned the drawing only;
  "two-stage gear reduction" too. It should start with the parts, components, joints, limits.
- **Instructions**: say that numbers are design coordinates; that every moving part is a component;
  name edit_joint, motion_study with interference, and drawing_sheet with bodies and dimensions.
- **Catalogue**: `gear` has no rotation and no offset along its axis: each gear in a train needs a
  move_copy more. `get_help` has no topic for assemblies. A recipe for limits and for part sheets.
- **list_tools** "set joint limits" answered `joint`; it should answer `edit_joint` now (its words do).

## Tests run

After both merges (dee8274b; the headless and docs runs once more after the check_design change):

- GUI scenarios of joints, components, hardware, drawings, rebuild and the AI: 121 of 121 passed.
- Golden: `{'pass': 726, 'xfail': 2}`.
- Unit files of drawings, joints, components, hardware and the AI: 600 + 520 tests, no failure. (The whole
  unit suite was not run again after the merges.)
- Headless: all passed: `1149 calls, 0 failed, 234 tools called, 0 missing`; docs `272 items, 0 failed`; agent
  `212 checks, 0 failed`; rebuild `6 parts, 178 checks, 0 failed`; rebuild-mcp `15 checks, 0 failed`; recognize
  `71 parts, 0 failed`.

Before the merge, on the final code of that time unless it says otherwise:

- `ai_assembly_check`: `done 52`, no BAD (on develop: `done 33`, 26 BAD).
- `assembly_hunt_check` `done 74`, `hardware_stack_check` `done 19`: no BAD.
- Headless: `1104 calls, 0 failed, 225 tools called, 0 missing`; agent `81 checks, 0 failed`; rebuild
  `6 parts, 178 checks, 0 failed`; rebuild-mcp `15 checks, 0 failed`; recognize `71 parts, 0 failed`.
- Docs, before the merge, not green: `260 items, 12 failed`: recorded answers whose words changed on purpose (insert_hardware,
  joint, drive_joint, as_built_joint, joint_origin, rigid_group, motion_link, contact, position,
  duplicate_with_joints, motion_study) and edit_joint, which has no record yet.
- Golden: `{'pass': 720, 'xfail': 2}`.
- GUI scenarios of joints, components, hardware, drawings and the AI: 106 of 106 passed (before the balloon
  speed-up); the drawing ones once more after it: 56 of 56.
- `check_waits.py`: 0 and 0.
- Unit suite, all 490 files in four parts (before the balloon speed-up): 7045 tests, 8 failures. Seven are the AI docs that
  must be made again (`test_ai_docs_contract` 6, `test_ai_docs_library` 1). One is
  `test_fillet_asymmetric_corners_freecad` ("the largest that fits 100.31", part 100.38): the machine was
  overloaded; alone it is `done 133` with no BAD, on this branch and on develop.
- The unit files of drawings, joints, components, hardware and the AI once more after it: 1016 tests, only the
  same 7 AI docs ones fail.

## Change list

- Joints: a nut on a bolt inside a moving part no longer stops the whole mechanism.
- Joints: a part inside another part, on a hinge of its own, turns by the angle it should.
- Joints: parts joined where they stand stay together when their length changes.
- Parts lists: equal screws, nuts and bearings are one line with their quantity.
- Drawings: balloons keep off the parts list; drawings are made faster, those with gears in one
  to two minutes instead of never.
- AI: joints can have limits.
- AI: one call draws a part with all the sizes a workshop needs, on a sheet of its own.
- AI: it is told what moved, what overlaps along the way, and where each screw went.
- AI: screws go in from the side it asked for, also on a part a joint has turned over.
