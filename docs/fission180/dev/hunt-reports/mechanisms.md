# mechanisms: ten mechanisms built as a person builds them (parity round of 2026-12-22, round 2)

Branch `parity/joints`. The check: `Fission180Tests/headless/mechanisms_check.py` (every part a component
with a sketch and an extrude, joints on picked holes and faces, in a careless order, from wherever the parts
lie; every place compared with one worked out by hand).

## Next

1. The same with real clicks for some of them: a window scenario. 2. Drag speed with 20, 60 and 150 parts.
3. Which joints fight, for joints that cannot be satisfied.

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

Each is driven, dragged by hand, undone, redone, saved, opened again and driven again.

## Fixed

- **A loop could not be closed by picking**: the last joint of a linkage whose parts lay anywhere ended in "the
  joints cannot all be satisfied together". It is brought together step by step now (`mechanism.mend`).
- **A motion link into a closed loop was not followed** (the gripper's second jaw stood still in Drive Joints
  and animations). Closed loops are driven as one mechanism now (`mechanism.Path`).
- FreeCAD's solver giving up altogether (code -1, the Oldham coupling) is mended the same way.
