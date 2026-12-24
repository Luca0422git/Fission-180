# Shape Optimization: take away what a part does not need

On branch `next/gen-c`, 2026-12-24. For Luca. **In one line:** say where a part is held, what pushes on it and how light it should get;
Fission 180 takes the rest away, makes a smooth closed body, and checks that body with an ordinary Static Stress study.
The study is **on**: its card can be clicked and Claude can use it. It still needs a build before you can try it.

## What works, and how it was proven

| What | Proof |
|---|---|
| A bar at 35 % of its weight | green, safety factor 8.29 of 2 wanted |
| A bracket at 35 % of its weight, two load cases | **yellow**: "somewhere between 1.71 and 3.94", 2 wanted. The plain number passes easily, one corner of 108 degrees between two faces of the new skin does not let the check promise it. It moves 0.0323 mm, the estimate was 0.0314. The five bolt and load holes are whole |
| A part that is too weak is said to be, and a heavier one is offered | the bracket with 2.4 times the load: red, "Try again with 50 % of the weight" (measured before the last, stricter rules) |
| Very little material (a bar at 12 %) | red, "between 0.932 and 1.82, wanted 2": both numbers miss. See "not well" |
| A sharp inside corner that a person drew: the stress there has no true number | yellow, 2.91 of 2 on this mesh, with the place of the corner and the advice to put a fillet there |
| Own weight, alone and with a load, on a part that stands askew; 2000 N and 1 N together | the part as it is agrees with the beam formula within 1 %; a limit on the movement that the full block breaks is kept by a lighter part |
| The lightest part for a safety factor | 26.9 % of the weight at a safety factor of 2.27 (2 wanted), green on three meshes |
| 3D printed without supports, milled, cut through | a block at 40 % of its weight each way, 2 wanted: cut 6.99, milled 9.53, printed 5.44, all green. Cut is the same all the way through; the cutter reaches every place; 184 of 13,480 mm2 of the print are flatter than the printer can do |
| STL, 3MF and STEP of the body are closed and have the right volume | written, read back and measured |
| At the edge of what is held rigidly a calculated stress can depend on the mesh. Two meshes are compared: where it settles it counts in full, elsewhere with at most a tenth more than the highest stress beside it | a plate pulled in its plane counts in full: 178.1 MPa (finest of five meshes: 177.7), too weak, red. A thin rib at a hold and an arm too weak in the middle of one still fail |
| The stress in the corners between the small flat faces of a new shape | notches, holes, rods and ribs with facets, against the same ones drawn round: 44 comparisons on the finer meshes. The number that counts was never more than 0.5 % below the round truth. Half of them were at most 13 % above it, the steepest 40 %, and one with very uneven faces twice as high |
| A narrow pass is never green on one mesh | it is checked again with elements half as long at the place that decides, and the lower number counts. If the mesh did not get finer there, the card says so, in amber |
| Real clicks from the ribbon to the body, undo, the window's pictures | `sim_shape_optimization` in the real program (32 checks); the pictures looked at. The shape itself is a stand-in there, to keep the test short: real shapes are made in the tests without a window |
| Undo, save and reopen, out of date, copy of a study, Cancel, inches, Claude's tools | `shape_study_check`: parts study, body, tools, odd, review |

## What does not work, or not well

- **The card is often yellow for a part that would hold.** The check rather says "I don't know" than call a weak part strong. Corners
  between the small flat faces of the new skin count up to 25 % too high, and more (up to twice in one test) where very different faces
  meet. A bit more material, another Detail or a fillet mostly turns it green.
- **The estimate is not the check.** With coarse cubes the shape can come out worse than a plain one: under its own weight alone it was
  three times softer than a simple V of the same weight, and a bar cut to 12 % softer than a plain thin bar. The card says "poor shape"
  where it sees that. Medium or Fine helps.
- **Big parts take long.** The check meshes a part up to four times. A bracket took 6 minutes for the first and 11 for the second mesh, and
  several GB of memory. More than 200,000 nodes are never solved; the card then says that the part is too big for an exact look.
  Medium and Fine were not timed from start to end.
- **"The lightest part" is slow.** It makes and checks several shapes, one after the other. For a small bar of 100 x 20 x 40 mm with
  2.5 mm cubes it had not finished after 20 minutes here, on a computer that other tests were using too. "Stiffest at a weight" makes
  one shape and is much quicker. Cancel works at any time and keeps the last result.
- **The back rim of the big bracket came out crumpled** at the bottom: closed and strong enough, but not pretty.
- The rule for held edges gives away up to a tenth of the strength where the edge's own number is not real, so a part can be a little
  heavier than needed. It was not measured for twisted parts or two bolts that share a load. The Static Stress study you get with the
  body does not use it, so it can show a lower safety factor right at such an edge than the card.
- One body, one material. No Remote constraint, no heat, no point masses in this study: greyed or refused, with the reason.
- The program was only run on Linux, not on Windows.

## Decided without asking

- **No slider** as in Fusion's Load Path Criticality: there is no honest scale between "material" and "none" here. Another weight is another solve.
- **The check is part of the solve**, not a step people can forget. The numbers in the table are the check's, never the estimate.
- **Green needs a second, finer check** when the part passes with less than twice what was asked. (It was less than a quarter more, until a test on
  Windows showed that one coarse mesh can be 1.3 times too kind.) Twice is backed by the bodies on record, whose number fell by up to 1.58 times,
  but only bodies near the limit ever got a second mesh, and the last mesh is not always a settled one.
- **A body from a result that is not green carries that in its name**: "(too weak)", "(moves too far)", "(poor shape)", "(not as asked)" or "(not checked)".
- **Lightest part** tries up to five shapes until the check agrees, and up to two more when the one that holds came out much too heavy.
  The same body once more is not checked again.
- **15 is the highest safety factor you can ask for**: a Static Stress study counts no further.
- **A largest movement ("May move") holds the check of both goals**, the stiffest and the lightest.
- **What is held or loaded stays**, two cubes deep, unless switched off.
- Fusion's help pages could not be opened from here (blocked); its behaviour was read from search extracts. Guesses are marked G in
  `parity/shape-optimization.md`.

## Look at it in five minutes

It needs a build of this branch (there is none yet).

1. New design. SOLID > CREATE > Box: 100 x 20 x 40 mm. MODIFY > Physical Material: Steel.
2. Workspace menu (top left) > SIMULATION. In New Study choose **Shape Optimization** > Create Study.
3. CONSTRAINTS > Structural Constraints, Fixed: click the small end face on the left, OK.
4. LOADS > Structural Loads, Force: click the small end face on the right, type `500 N`, downwards, OK.
5. Shape Criteria: Keep `35 %`, Detail **Coarse**, OK.
6. SOLVE > Solve. With Detail on Coarse it takes about a minute (57 s here). You see the bar turn into a truss.
7. Read the card: green or red, and the table with the original, your target and the new part.
8. **Create Body**. The block is hidden, the new body is in the timeline. Ctrl+Z takes it back.

## Next

1. The corners beside a round face are asked how steep they are at their middle only. Asking along the whole edge is written and tested;
   it comes in a later version (`parity/shape-optimization.md`, "Open").
2. Time Medium and Fine from start to end, and run the study once on Windows with a big part.
3. Fewer yellow cards: a smoother skin where two faces meet, so that its corners need no careful number.
