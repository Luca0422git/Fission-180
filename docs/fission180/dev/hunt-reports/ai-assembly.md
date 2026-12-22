# Report: the AI connector building assemblies and drawings (branch parity/ai-assembly)

I was the AI app: a real MCP session (`fission180-cli mcp --headless`), and nothing but what the
connector says (instructions, tools/list, docs tools). Five mechanisms, built on develop (deb9993d)
and again on this branch: a toggle clamp, a 9:1 two-stage gear reduction, a drawer slide, a desk
lamp arm, a gripper with mirrored fingers on one motor.

## Next

- Everything planned is done; what is left is under "Not done" and "Wishes".
- The AI docs must be made again (`tools/fission180/make_ai_docs.py`): one new tool, new arguments.

## Before and after

BEFORE_AFTER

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

Checks: `Fission180Tests/headless/ai_assembly_check.py` (50, worked out by hand; run by
`unit/test_ai_assembly_freecad.py`), `unit/test_drawing_auto.py` (7). On develop 24 of the first fail or
cannot run.

## Fixed, for a person in the window too

- Joints: 1, 4 (second half) and 5 above (`joints.py`: `_riding_groups`, `_held_inside`, `_stays_as_built`).
  For 5 I chose: an As-built Joint keeps the parts where they were modelled and its origin follows the
  geometry. I could not confirm on Autodesk's pages what Fusion does when that geometry grows.
- Parts lists: equal hardware is one row with its Qty (a renamed screw keeps a row of its own).
- Balloons no longer run on into a parts list or another view when there are more than fit a side.
- Drawings are drawn once, not two or three times, when they are made (`drawing_holenote`, `just_drawn`);
  isometric views of parts with many edges are drawn the quick way.
- Without the window: joints follow a changed design (nothing did that), and FreeCAD's own solver no
  longer runs after Fission's.

## Fixed, for the AI only

Answers of the ASSEMBLE tools (what moved and how far, other joints, axis, twin joints, a body that shares
its component, a joint that puts one part into the other), get_design / inspect_design (what each joint
joins, limits, links, grounded, where each component stands), check_design (joints that do not hold, loose
parts), insert_hardware (what, where, which side, held by what, what it runs into).

## Not done, not confirmed

- interference between two gears takes 3 to 5 s each time; a study of a gearbox with three steps 15 to 19 s.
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

TESTS_RUN

## Change list

- Joints: a nut on a bolt inside a moving part no longer stops the whole mechanism.
- Joints: a part inside another part, on a hinge of its own, turns by the angle it should.
- Joints: parts joined where they stand stay together when their length changes.
- Parts lists: equal screws, nuts and bearings are one line with their quantity.
- Drawings: balloons keep off the parts list; drawings are made two to three times faster, those with
  gears in a minute instead of never.
- AI: joints can have limits.
- AI: one call draws a part with all the sizes a workshop needs, on a sheet of its own.
- AI: it is told what moved, what overlaps along the way, and where each screw went.
- AI: screws go in from the side it asked for, also on a part a joint has turned over.
