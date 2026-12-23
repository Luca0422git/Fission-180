# Track A: a timeline you can trust

For Luca. Branch `track/a-reliability` (nothing is merged; `develop` and `Release` are untouched).

## In one paragraph

In a parametric program every step stands on something an earlier step made: this fillet on *that*
edge, this sketch on *that* face. Change something early and the program must find "that edge" again
in the new part. When it cannot, it should say so. The worst thing it can do is to pick another edge
and say nothing: you print the part and find out then. This track attacked exactly that, with
@PARTS@ parts of 15 to 40 steps and @EDITS@ big early edits, and repaired what broke.

## The numbers

| | before | now |
|---|---:|---:|
| @TABLE@ | | |

How to read it: after every edit the changed part is compared with the same part **built fresh** with
the new sizes. The fresh part never went through the repair code, so it is a fair judge.

- **Lost**: a step says it lost its face or edge, although the face is there. Costs you a click.
- **Silently wrong**: a step quietly sits on another face, or the part has another shape. Costs you a part.

## What works now, and did not before

The silent ones, worst first (each was a wrong part without a word):

1. **Rounds that moved to another edge.** Cut a corner off the first sketch, and a Fillet that stood on
   another corner went to a different edge without a word.
2. **Sizes that jumped to the other side.** A sketch size to an edge of the part (Project) changed sides when
   the part changed a lot, and with a whole face projected, a hole added before it moved the sizes to
   other edges.
3. **Joints that jumped.** Round a crank's corners and the joint sat on another circle; a pin in a
   linked design (Insert, linked; then Get Latest) went from the top of its hole to the bottom, 30 mm off,
   and a sketch on it 33 mm off.
4. **Suppressed steps that left their bodies behind.** Suppress a Split Body, a Move with Create Copy, a
   pattern or mirror of bodies, an Unstitch: the bodies they had made stayed in the lists, in the mass
   and in the export, so the material was there twice. The other way round, suppressing the last step
   of a *surface* body made the whole body vanish.
5. **Milling on the wrong edge.** Behind a Press Pull, add a hole to the first sketch: the 2D Contour round a hole
   was now on the plate's straight edge, the circle of patterned parts turned about that edge, and
   the selection set held it. (Manufacture, component patterns, sections, analyses, selection sets.)
6. **A reference copied to another component** took whatever face had the old number.
7. **A sketch switched on again** (Unsuppress) could land on another face.
8. **Undo of several drags in one step** left the later drags in place.

And the loud ones (a step was red or switched off although its face was there):

- Sketches, bevels, planes and holes on: a shelled floor, a copy made by a pattern, a face whose rim was
  bevelled, a cover made in place, a body from another design (Derive, Insert linked), an extruded
  face. Construction planes standing on a face were not looked after at all.
- More than six steps in a row that keep no names (Press Pull, Delete Face, Move, Scale...): the seventh was
  switched off.
- **Imported bodies (STEP)**: a fillet, sketch, hole, Press Pull, shell or joint on one keeps its place when a
  Press Pull, Delete Face, Move, Split, Combine or Scale before it changes, is suppressed or dragged.
- A sketch's projected outline did not come back when the step it came from was switched on again.
- **A hang**: Shell of a tapered box with rounded corners never ended; it takes 1.2 s now (its inside is
  80 877.0 mm3; the formula says 80 877.5).

## What a lost face looks like now

The step stays in the timeline, yellow or red, and its tooltip says in plain words what it lost, where
that was, and what to do ("... Edit this step and pick it again"). Before, some of these said
`Lost a reference to Face3.` or just `Error`. Words such as `Invalid edge link: ?Edge59` are now a
fault the tests look for.

## What does not work

@NOT@

## What is next

@NEXT@

## Decisions I took without asking

@DECISIONS@

## Look at it in five minutes

@LOOK@
