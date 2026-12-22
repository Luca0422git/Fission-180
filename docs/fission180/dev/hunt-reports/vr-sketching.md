# Hunt report: vr-sketching (branch parity/sketch-3d, 2026-12-22)

Sketching in VR with a hand that shakes. There is no headset here: the pretend one was used, with a right hand that
trembles (0.3 degrees and 0.4 mm, 8 to 12 times a second), sways slowly, and jumps 0.8 degrees as the finger pulls
the trigger (`Fission180Tests/gui/vr_shake.py`, with its sources). VR's Smoothing at its default, Strong.

## Next

- Luca tries it on the Quest: see "Only a real headset can show".
- After that, the numbers to turn if it still feels wrong: `vr_math.PullHold` (how long the laser waits for the
  trigger), `vr_math.SteadyPoint.LIMIT`, `sketch_infer_core.HOLD_SHARE`, and the Smoothing levels.

## Measured, before and after

The laser about 27 cm from the sketch, held "still" for two seconds; the same steps on the code before and after.

| | Before | After |
|---|---|---|
| The laser's end trembles (within a fifth of a second) | 0.90 to 0.95 mm | 0.25 to 0.28 mm |
| The laser's end wanders in two seconds (the arm's slow sway, which is real aiming) | 1.8 to 1.9 mm | 1.0 mm |
| The snapped end of the line being drawn | holds still | holds still |
| No grid: a click lands beside where it was seen, on average | 0.60 mm | 0.08 mm |
| ... at worst (of 6) | 2.3 mm | 0.23 mm |

## Fixed

1. **The laser trembled although it is smoothed.** Only its direction was; the hand's own small to and fro went
   straight through. Now the ray starts from the hand's place without the tremor. It is never more than 1.5 mm from the
   controller, so a moving hand is followed at once. Checks: VS1, `test_vr_math.SteadyHand`.
2. **A click landed beside the spot** because pulling the trigger turns the controller first. Now the laser stays where
   it was from the first touch of the trigger until the click. A finger resting on the trigger does not stop it, nor
   does a hand on its way somewhere. This holds for menus, the number pad and dialogs too. Checks: VS2, `SteadyHand`.
3. **The last click of slots and the 3-Point Rectangle ignored the grid** (on the PC too): 3-Point Rectangle meant 30
   wide came out 29.58 with a steady hand and 29.24 with a shaking one; a slot 18.59 and 16.95 instead of 20. Now the
   width snaps like every other click. Check: VS3, five tools failed before.
4. **A point stuck to the wrong grid line:** 9 mm from a line and 1 mm from the next, it stayed on the first. Now it
   lets go 1.6 mm past half way (on a 10 mm grid). Check: VS1 "near a grid line".
5. **3D Sketch in VR:** the signs, dimensions and the coloured plane squares took their size and direction from the
   desktop's camera or the laser's, which nobody sees; now from the headset. The laser's reach while drawing in space is
   the small one of the flat tools. Check: VS7 (the squares are 22 mm wide).

6. **A 3D point landed at the hand** (30, -160, 220 instead of 30, 0, 40): the click took a plane square seen exactly
   from its side, and the laser then ran along that plane. Such a square is not taken any more and nothing is drawn on a
   plane seen under less than 3 degrees (on the PC too). Checks: VS7, `test_sketch3d_core.EdgeOn`.
7. **An arc in space could not start at the end of the last line:** the click took the plane square beginning there. A
   point under the pointer goes first now (on the PC too). Check: VS7.
8. **2-Tangent Circle's radius ignored the grid**, as in 3. Check: VS3.

9. **A point at the edge of a dashed guide's reach went 5 mm to and fro.** Snap points and grid lines held on, guides,
   directions, curves and the grid line beside a guide did not: every tremble caught them and let them go again (in 2 of
   10 runs the click landed 5 mm off). Now what placed the point holds until the laser is 1.8 times its reach away, and
   another takes over only when it is clearly nearer (`sketch_infer_core.Options.held`). The mouse is as before. Checks:
   VS2 "never to and fro", `test_sketch_infer_core.HeldGuides`.

## What was tried with the shaking hand, and works

`Fission180Tests/gui/quest_shaky_steps.py`, part of `quest_mode_check.sh`; alone:
`FISSION180_QUEST_ONLY=shaky tools/fission180/android/quest_mode_check.sh`

- 26 drawing tools (lines, rectangles, circles, arcs, polygons, slots, ellipse, splines, conic, point), each once with a steady hand and once with the shaking one: the same shape both times (VS3).
- A rectangle's sizes typed on the number pad (VS4); Finish Sketch, Extrude 15, a sketch on the new top face, a circle
  there, extruded 10 (VS5); A opens and closes the marking menu, ten presses, ten times right (VS6); lines in space on
  two planes and an arc there (VS7).

## Decided

- The width snap also changes the PC, on purpose: Fusion snaps there too (**Guess**, from its other clicks). Where the
  snapped point would give no width, the pointer itself counts.

## Not done

- Not drawn with the shaking hand: Text, the sketch patterns and Mirror, the Project / Include tools, a spline in space.
- A conic's fullness still comes from the pointer itself (about 1 mm apart between the two hands).
- In space a point that lies on one of the coloured plane squares cannot be clicked: the square is taken. The same on
  the PC; whether Fusion does so too is not known.
- 3D Sketch was switched on by the test, not with the laser on the palette's box.

## Only a real headset can show

- How large Luca's own tremble and trigger jump are; the numbers above come from papers and the task.
- Whether the laser waiting for the trigger feels right, or like it sticks.
- Whether 0.25 mm of tremble is still seen, and tracking errors of the headset itself (bright light, covered cameras).
- The colours, sizes and readability of the 3D signs in the lenses.

## Tests run

(see the end of `sketch-3d.md` for the suites both share)

## Change list

- VR: the laser is much steadier, and a click lands where you saw it.
- VR: the laser no longer jumps when you pull the trigger.
- Slots, 3-Point Rectangles and 2-Tangent Circles: the size snaps to the grid, like the other clicks.
- 3D Sketch: a click no longer lands far away when a plane is seen from its side, and an arc can start at a line's end.
- VR: 3D Sketch's plane squares, dimensions and signs have a size you can see.
