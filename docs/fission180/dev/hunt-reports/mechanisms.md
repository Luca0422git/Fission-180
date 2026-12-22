# mechanisms: ten mechanisms built as a person builds them (parity round of 2026-12-22, round 2)

Branch `parity/joints`. The check: `Fission180Tests/headless/mechanisms_check.py` (every part a component
with a sketch and an extrude, joints on picked holes and faces, in a careless order, from wherever the parts
lie; every place compared with one worked out by hand).

## Next

Nothing open (closing round, 2026-12-22).

## Built

| Mechanism | What is compared | Also |
|---|---|---|
| Four-bar linkage | the rocker, by the law of cosines | limit, longer rod, shorter base, Undo |
| Slider-crank | the piston, r cos + sqrt(L2 - r2 sin2) | a limit on the piston stops the crank |
| Scissor lift, two stages | height 2 L sin, level, straight above | offsets, Pin-Slot, four sizes changed |
| Parallel gripper | both jaws upright, geared, their places | two closed loops tied by a link |
| Gear train with a rack | 10 : 20 : 15 teeth, the rack's way | Reverse, the rack's end stops gear 1 |
| Worm drive | 30 turns for one, ten turns and more | axes square to each other |
| Oldham coupling | equal turning, the middle disc's circle | two sliders in a loop |
| Universal joint | tan(second) = tan(first) / cos(30) | As-built joints in space |
| Door hinge | the angle, 2 mm offset | limits, Rest after a drag, Flip, a wider door |
| Telescope, three stages | the sum of three slides | pulled past its end, linked, a study |
| Belt drive | 20 : 10 : 15 | Reverse and its Undo |

Each is driven, dragged by hand, undone, redone, saved, opened again and driven again. The four-bar is also built
with real clicks (scenario `four_bar_clicks`).

## Fixed

- **A loop could not be closed by picking**: the last joint of a linkage whose parts lay anywhere ended in "the
  joints cannot all be satisfied together". It is brought together step by step now (`mechanism.mend`).
- **A motion link into a closed loop was not followed** (the gripper's second jaw stood still in Drive Joints
  and animations). Closed loops are driven as one mechanism now (`mechanism.Path`).
- FreeCAD's solver giving up altogether (code -1, the Oldham coupling) is mended the same way.
- **Closing a loop stopped a hair short** (about 0.05 mm) from some places: what pulls the parts back to where
  they stood got in the way at the end. Found by the four-bar built with clicks.
- **An axis upside down to the last digit counted as right** inside the solver. It is as wrong as can be now, and
  when turning the joint over is all it takes, the dialog says "Flip Cylindrical 1 and it holds".
- **Big assemblies stood still on an impossible joint**: FreeCAD's solver took 6 to 12 s with 40 to 60 parts and
  more than 40 s with 150 to give up. The answer comes in 0.3 to 6 s now.
- **A failed joint says which joints it fights** ("Rigid 3 fights Revolute 1 and Revolute 2"), locked ones marked.

- **Two parts whose corners lie on each other held one another** with contact on (the robotic hand's finger on
  its palm, a lid on its box): it could not be swung open. It opens and shuts now; `pushing_check`'s
  `corner_on_corner`.
- Contact between parts with cones or other round faces, standing away from the origin, was measured in the wrong
  place when several parts took part (found while reading the code for the one above; no design was seen to fail).
- **The question about moved components came after placing a pasted component** (from round 1's G-29, also on
  develop: `replay_16_robotic_hand` failed there). Placing it is part of the Paste now.

## Speed

Milliseconds, before and after (a robot: six arms, everything else screwed on; `assembly_speed_check.py`; the
"before" of moves with contact: this branch before today's work on it):

| Parts | One move of a drag | A drive | A move with Enable All Contact |
|---|---|---|---|
| 20 | 5 | 7 | 62 -> 9 to 15 |
| 60 | 10 | 31 | 799 -> 46 to 54 |
| 150 | 20 | 2139 -> 65 | 4730 -> 284 to 361 |

A design whose joints already hold no longer runs FreeCAD's solver at all (it took 2 s for 150 parts, to move
nothing).

## What is left, and why

- Enable All Contact with 150 parts: 2 to 8 moves a second (fewer while something is in the way), 1.5 s to begin. 5,000 pairs of parts are watched;
  what was slow in our own code is gone, the rest is comparing outlines. Contact sets of the parts that matter are fast.
- Every place was compared with a formula, none with Fusion itself (it cannot be run here).
- Belts and chains are motion links: the belt itself is not a part (Fusion has none either).

Closed in the closing round: an impossible joint in a row of 150 hinges is explained in about 1 s (it was 6 s): only
the joints that hold its two parts to each other are looked at.

## Tests run

On FreeCAD 1.1.4 with `origin/develop` (0.1.0-beta.4.5.3) merged. "Also on develop" means: run on plain develop
too, with the same failure.

- Unit, in four parts side by side: `Ran 1893`, `Ran 1718`, `Ran 2053`, `Ran 1803 tests` = 7467; 15 not green:
  - mine, put right since: `test_pushing_freecad` (a time limit of the check on a busy machine; drags are timed by
    their own work now; run again: `pushing done 29`, none BAD);
  - generated files that are not committed: `test_ai_docs_contract` two;
  - `test_pc_pivy`: only the copy the tests ran in lacked `package/`; OK in the repository;
  - also on develop: `test_legacy_freecad` three, `test_exchange_formats_freecad` two, `test_sketch_corner_pins` two,
    `test_sketch_arc_fillet`, `test_sketch_dimension_flip`, `test_sketch_fillet_tab`, `test_sketch_loose_ends`,
    `test_advice_readings` one each.
- Headless: `mechanisms done` 17 + 45 + 16 + 12 + 12, `pushing done 29`, `fighting done 33`, `mechanism done 139`,
  `assembly speed done 60`, `joints reach done 24`, `assembly hunt done 74`: none BAD.
- Window scenarios: 76 different ones (joints, components, inserts, VEX, replays 13 to 18), all PASS at last; those
  that a later fix could touch were run again after it (`replay_16_robotic_hand` 234 checks, `four_bar_clicks` 61,
  `pushing_contact` 20, `joints2_slider` 87, `components2_copy` 286, `replay_14_strandbeest` 255).
- `--only headless`: AI tools `1156 calls, 5 failed`: two were this branch's own expectations about answers develop has
  reworded, put right and run again (0 failed); three `sketch_autoconstrain`, `docs` 20 and `agent` 4 fail on
  develop too. Rebuild and recognition: 0 failed.
- `check_waits`: 0 fixed waits.

Closing round (develop 09528dd1f5 merged): unit tests of the files touched 915, all green, and 717 AI ones, of which
only the generated documents differ; golden models 727 pass, 2 expected failures; 74 window scenarios PASS;
`--only headless` AI tools `1216 calls, 0 failed`, agent `212 checks, 0 failed`, documentation examples 280 of 281
(`thread#1`: develop's answer is worded anew, its recorded page is not); `check_waits` 0.

## Change list

Closing round:

- Select several designs in the Data Panel and insert them all at once, side by side.
- A part of a mirrored assembly can be copied into another design; a mirrored part you moved pastes where it stands.
- Simulation shows shear strains, saves the animation as an MP4 video, and says when one piece of a body is held
  only in part.
- Drawings from Claude: the number of a short size stands beside it, no longer across its lines.
- Change Parameters lists only the joint limits you switched on.
- Claude can turn gears so that they mesh, and plans moving assemblies part by part.
- Swinging a part open that rests flat on another works with contact on; big assemblies drag faster.

Before:

- The last joint of a linkage can be added wherever the parts lie: the loop closes by itself.
- A joint that cannot hold says which joints it fights, and when Flip would cure it.
- An impossible joint no longer freezes a big assembly; moving and driving 150 jointed parts is quick.
- Motion Links reach into closed loops: grippers and linkages driven by a gear follow.
