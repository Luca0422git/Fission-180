# Track A: a timeline you can trust

For Luca. Branch `track/a-reliability` (nothing is merged; `develop` and `Release` are untouched).

## In one paragraph

In a parametric program every step stands on something an earlier step made: this fillet on *that*
edge, this sketch on *that* face. Change something early and the program must find "that edge" again
in the new part. When it cannot, it should say so. The worst thing it can do is to pick another edge
and say nothing: you print the part and find out then. This track attacked exactly that, with
27 parts of 15 to 40 steps and 349 big early edits, and repaired what broke.

## The numbers

| | before | now |
|---|---:|---:|
| Four parts (bracket, box, pulley, plate) that ran on the old code and the new, 67 edits: lost | 7 | 0 |
| ... silently on another face | 6 | 0 |
| ... another shape than the part built fresh | 8 | 0 |
| All 27 parts, 349 edits: silently wrong | not run | 0 |
| ... lost, and says so | not run | 1 edit |
| Sizes to projected edges, 51 checks: wrong (63 checks now) | 36 | 0 |
| Things beside the timeline (milling, sections, component patterns...): wrong | 12 of 234 | 0 of 396 |
| Mechanisms, linkages, gears, limits: wrong | 16 of 150 | 0 of 174 |

How to read it: after every edit the changed part is compared with the same part **built fresh** with
the new sizes. The fresh part never went through the repair code, so it is a fair judge.

- **Lost**: a step says it lost its face or edge, although the face is there. Costs you a click.
- **Silently wrong**: a step quietly sits on another face, or the part has another shape. Costs you a part.
- **Not run**: on the old code one of the 27 parts hangs FreeCAD, and there was no time for the others one by one.
- **When**: the 349 edits ran in the afternoon of 23 December, part by part, and what they found was repaired and tried again.
  After the branches were joined, 72 of them (some of every part) ran at 17:39, and the plate and the base with all theirs
  at 20:00: nothing lost, nothing wrong. After the last repairs of the night, 73 of them and 28 of other kinds (steps
  switched off and on, deleted, put in between, the first sketch on another plane) ran again on the joined version: nothing lost, nothing wrong. The whole
  search of 349 has not run again on it.
- One more edit has no answer to compare with: a 2 mm wall of the machined part cannot be made fresh either.
- **Speed**: Suppress and Unsuppress compute 5 to 20 % longer than before the branches were joined (a part of 21 steps, each
  switched off and on: 40 s instead of 38; one of 20 steps: 18 s instead of 16). The whole test designs were quicker than
  on the old code (a sheet metal part 223 s, before 300).

## What works now, and did not before

The silent ones, worst first (each was a wrong part without a word):

1. **Rounds that moved to another edge.** Cut a corner off the first sketch, and a Fillet that stood on
   another corner went to a different edge without a word.
2. **Sizes that jumped to the other side.** A sketch size to an edge of the part (Project) changed sides when
   the part changed a lot, and with a whole face projected, a hole added before it moved the sizes to
   other edges. When the projected face lost a corner, the size on one of its edges was gone without a word.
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
9. **One red step in the middle.** After a step failed, a round or bevel behind it moved to another edge; a
   pattern of the failed step went on cutting its holes (now it is red as well and says why); and what
   stood on the red step from *another* body was not built again: split a clamp in two, delete the
   counterbores, and the lower half was right while the upper half still had them.
10. **Press Pull on one half of a split wall next to a round**: +2 mm did nothing, -2 mm moved the whole wall, both
    without a word.
11. **Unsuppress in another order.** Switch off three steps, switch them on again one by one, the last one
    first: a Press Pull took hold of a corner's round, a middle plane jumped to another part, and steps you
    had switched off by hand came on by themselves.
12. **A corner's round deleted**: a hole sized from the *other* edges of that face landed 9 mm outside the
    plate instead of 9 mm inside.
13. **A step put in earlier** (drag the history marker back, add a hole, drag it to the end): a sheet metal
    flange took another edge while the marker was back and folded the wrong way, and steps after it
    remembered that wrong shape: a corner lost its edges for good.
14. **A Shell turned from Inside to Outside or Both**: what stood on the outside of a wall was on the inside
    afterwards (a sketch 2 mm deep in the wall, a round on the inner corner instead of the outer one).
15. **An Extrude changed from One Side to Two Sides**: everything on its top went to its bottom, and the
    other way round. A round on the top edge was on the bottom edge, without a word.
16. **Redefine Sketch Plane of the first sketch**: sketches on the part's faces were turned by 90 or 180 degrees and
    rounds were lost. Now everything built on that sketch turns with it as one piece. (A step along an
    origin axis, a pattern along X and a sketch on an origin plane stay where they are: that is what they are for.)
17. **Undo that was not an undo.** After Ctrl+Z a sketch on the right side of a box could still lie on the left side,
    100 mm off, and the timeline said all was well.
18. **A mirrored hole.** Bevel the rim of the mirrored one, suppress the Mirror: the bevel went to the *first* hole
    without a word, and stayed there when the Mirror was switched on again. Now it goes off and comes back with the Mirror.
19. **Suppress a Split Body**: a Move, a Press Pull or a construction plane behind it went to another face and stayed there
    after Unsuppress.
20. **A slot put in right before a bevel**: only one of the two pieces of the edge was bevelled afterwards.
21. **Pins repeated by a pattern on a plate made thicker.** Bevel the pins' upper rims, then make the plate as much thicker
    as the pins are high: the bevels sat at the pins' *feet* from then on. Found by the last part of the big search
    (a gear with six pins); a bevel on a pattern's copy goes up and down with the pins now.
22. **A slot across an edge with a Variable round**: only one of the two pieces is round. That is still so (it is not clear which
    radii the pieces should have), but the step is yellow now and says it.
23. **A side of the part turned round one of its own edges** (Revolve, Join). A block of 40 x 30 x 15 with a groove and
    a round bar, its front turned a full circle round its bottom edge: the block came back as it was, or with a piece
    missing (33,829 or 19,990 mm³), and all was called well. It is 97,186 mm³ now. The mistake is OpenCASCADE's (the geometry
    kernel under FreeCAD). Every Revolve is checked as soon as it is computed, and a wrong one is done again
    in wedges. Proof: 510 Revolves (Join and Cut) of the sides of three parts, each compared with points thrown at it and
    with its eighths: OpenCASCADE had 12 of them wrong, now none is. When no way is right the part stays as it was and
    the step is yellow and says so.
24. **Undo of an early edit that switched something behind it**: the steps were right again but one: a sketch had lost its
    face and was yellow. Undo and Redo put back every face and edge a step stood on now, also after several in a row.
25. **A line of a sketch between two projected corners**, when those corners got a round and lost it again: the line's ends
    were loose afterwards. They follow their own corners now, there and back. A size from a projected edge that
    goes with its edge comes back with it too, with its formula (until you close the design: after opening
    it again you give the size anew, and the sketch says so).
26. **The other sizes of a sketch when one size loses its edge.** A circle 12 mm from a window in a plate and 9 mm from the
    plate's front edge; delete the window: the circle was 9 mm *outside* the front edge. The sketch said that a size was
    gone, but not that the other one had changed sides. And when the window came back somewhere else, the 12 mm could be
    on the wrong side of it, without a word: in a linked design a post stood 30 mm off. That last part was my own mistake of
    this evening (sizes come back with their edge since then), found by the check of mechanisms. A size brings its side along
    now, and one of which the side is not known stays away, and the sketch goes on saying so. Twelve checks watch it.
27. **A bevel on the rim of a duct that narrows upwards**: make the duct wider and narrow again, and the bevel was on the
    *inside* of its wall. The geometry kernel makes the slope a flat face at one width and a curved one at another, and the
    program took that slope for the top beside it. Found by the whole search, run once more in the night.

And the loud ones (a step was red or switched off although its face was there):

- Sketches, bevels, planes and holes on: a shelled floor, a copy made by a pattern, a face whose rim was
  bevelled, a cover made in place, a body from another design (Derive, Insert linked), an extruded
  face. Construction planes standing on a face were not looked after at all.
- **A Fillet or Chamfer with several sets** went red as a whole when one of its edges was cut off. It goes on with the
  others now, says which one is gone, and has it back, in its own set, when the edge is back. **Also a Variable or an
  Asymmetric set**: the other edges keep the radii they had, and the side that Distance 1 was on. Proof: three edges
  in a row round from 1 to 4 mm, the middle one gone: the same volume (50,748.768 mm³) as the two others rounded by hand
  with the radii worked out on paper. Opened in its dialog, the step shows the two pieces as two sets with those radii.
- **A slot across a bevelled edge that is made shorter again**: the edge is whole, but the bevel was red. A bevel that was
  on every piece of the edge is on the whole edge now, and on every piece again when the slot comes back. One that was
  on *one* of the pieces only is red while there is no such piece, and back on its own piece afterwards.
  (My first repair of this, at 20:40, took the whole edge in both cases, and the bevel came back on the *other* piece without
  a word: a silent fault that I had made myself. The big search found it the same evening; six checks watch it now.)
- **Six pins repeated by a pattern, the plate made thicker and thin again**: the bevel of the sixth pin was left out
  ("1 of its 6 edges is no longer there") although the pin was there. Each pin's rim is told by its place in the pattern now.
- More than six steps in a row that keep no names (Press Pull, Delete Face, Move, Scale...): the seventh was
  switched off.
- **Imported bodies (STEP)**: a fillet, sketch, hole, Press Pull, shell or joint on one keeps its place when a
  Press Pull, Delete Face, Move, Split, Combine or Scale before it changes, is suppressed or dragged.
- **Revolve** of a face about an upright edge never worked, and a Revolve "To" a corner lost the corner. Both
  hold their face, axis and corner now like every other step.
- Emboss on a wall that moved, a sketch on two flush faces that had become one, a round on an edge of an
  imported body when the step before it was *deleted* (not only suppressed).
- Delete a Split Body: the half it had made goes in the same step (it used to go a moment later as a step
  of its own, so Ctrl+Z took two presses, and through the AI's tools it stayed for good).
- A sketch's projected outline did not come back when the step it came from was switched on again.
- **An Extrude whose direction is reversed** turns the sketch on its end over with that face, which mirrors
  the drawing (a hole 25 mm up is 25 mm down). FreeCAD does that and it is a matter of taste what is
  right, so it stays, but the sketch has a yellow note now that says so.
- **Six rounded corners, the outline drawn with three, then with six again**: the Fillet had three of the six left.
  It has all six again now, by itself.
- **A step dragged to an earlier place in the timeline** was refused ("Chamfer 1 uses geometry made by a step it would
  move before") although nothing stood in its way: a keyway of a gear, dragged before the hub. It goes there now, and the
  part has the volume of the one built in that order (16,280.0785 mm³). Found on the last evening by the full run of the gear.
- **A hole dragged behind a Revolve that stands on a face of the part**: the move ended in an error, and nothing was moved.
  (My own mistake of the afternoon, found by the same search.)
- A sketch on a face that a Press Pull had moved: delete the Press Pull and the sketch goes back with the face (it was
  left hanging where the face had been).
- **A crash** of FreeCAD: a sketch sized from a projected face, when that face got an edge less.
- **A hang**: Shell of a tapered box with rounded corners never ended; it takes 1.2 s now (its inside is
  80 877.0 mm3; the formula says 80 877.5).

## What a lost face looks like now

The step stays in the timeline, yellow or red, and its tooltip says in plain words what it lost, often
where that was, and what to do ("... Edit this step and pick it again"). Before, some of these said
`Lost a reference to Face3.` or just `Error`. Words such as `Invalid edge link: ?Edge59` are now a
fault the tests look for.

## What does not work

All of these say so in words; none is silent.

- **A slot across an edge with a Variable round** (silent 22 above): one of the two pieces is round, and the step says so.

- **Two flush faces that had become one** (a plate with a pad exactly as high as the plate: one top). If one
  single edit pulls them apart *and* resizes them, a sketch on that top says it lost its face and asks.
  I decided against a guess: half of the guesses would be wrong ones.
- **A pattern of several steps, one of which failed**, goes red as a whole. Fusion does the same for a
  pattern of features; it could keep the good ones.
- **A Variable or Asymmetric fillet set made by picking a whole face** goes red when one of the face's edges is gone, and
  says so. Picked edge by edge it goes on with the others.
- **Faces of a form (sculpt) body** are found again by their place and size only, not by the patch of the cage
  they come from. Enough for the sizes and edits tried here; not for a form that is remodelled.
- **An imported STEP file cannot be swapped for a newer one.** Fission 180 has no such command (Derive + Update and
  Insert linked + Get Latest do that for designs, and their steps keep their faces). Nothing to repair,
  but something you may expect.
- **A size that went with a projected edge** comes back with the edge only while the design is open (silent 25 above).
- **A round that the geometry kernel cannot make** after a change (a 0.33 mm hole next to a bottle's neck round) goes
  red and says so. Edit the Fillet and press OK: that tries it in other ways and often works.
- **A Revolve whose axis ends up at right angles to its sketch** (the sketch moved to another plane, the axis an
  origin axis) goes red: there is no such shape.
- **FreeCAD crashed once** in a long check of configurations (two parameters changed, a chamfer switched off). The same check
  ran three times more without it. I did not find the cause.
- **One check failed once and passed in all of about 70 runs after it** (`picks_renumbered_check`: a design from before steps
  remembered their faces, where a body on another body's top stayed 2 mm too low). A likely cause was found and repaired
  since: FreeCAD tells the copies of a pattern apart by a *random* number, and that number was read as part of a face's
  name. I did not see the failure again, so I cannot prove that it was this.
- **Not run by me on the joined version**: the golden models as a whole set (only the two checks that switch their last step
  off and on and compare their answers, both green) and the whole set of window tests (only those that touch this work).
  The check of Code steps is green on it.
- FreeCAD's own naming of faces, in its compiled code, still has the faults it had. Everything here works
  around them in Python, so a step made by plain FreeCAD commands outside Fission 180 gets less help.

## What is next

1. **The other tracks' new steps** (forms, lattices, configurations) should each get a part in
   `Fission180Tests/headless/hard_parts_more.py`: ten lines, and the whole machine of edits runs on it.
2. Names for the faces of a form from the patches of its cage (that closes the last piece of G-04).
3. "Replace the file" for an imported STEP, if you want it: the finding again would work already.

## Decisions I took without asking

- **Redefine Sketch Plane takes along what is built on the sketch**, and a sketch on a side wall goes along when an
  Extrude's start moves. FreeCAD left them where they were.
- **When it is not sure, it asks.** Where two faces fit equally well, the step goes red and says so. The
  program guessed in several of those places before.
- **Steps you switched off by hand stay off** when another step they came with is switched on again.
- **A pattern of a step that failed is red too**, instead of going on with copies of something that is not
  there any more.
- **Deleting a Split Body or a Move with Create Copy** takes the bodies it made in the same undo step.
- **Two other tracks had repaired some of the same places** (steps switched off by hand and by a configuration). I
  joined the three versions: where two repairs did the same, one is left; their checks and mine all run on the result.
- **No new library, no new command, no change to FreeCAD's own files.** Old designs open as before; their steps
  learn their faces the first time they are computed.
- **The long search is not run on GitHub** (it takes over an hour). GitHub runs a part of it, under three
  minutes; the whole of it is one command, written at the top of `hard_edits.py`.

## Look at it in five minutes

**1. The hole that stays inside (2 minutes).**
SOLID > CREATE > Create Sketch, click the ground plane, draw a Rectangle 100 x 60, Finish Sketch. Press `E`
(Extrude), 10 mm, OK. Press `F` (Fillet), click *one* upright corner edge, 5 mm, OK. Create Sketch on the top
face; draw a circle of 6 mm near the corner *opposite* the round one; press `D` and give it 9 mm to the long
way's end edge and 8 mm to the side edge. Finish Sketch, `E`, click the circle, drag down through the plate, OK.
Now right-click the Fillet in the timeline > **Delete**. The hole stays where it is. (Before, it jumped 18 mm,
off the plate, and nothing was red.) One Ctrl+Z brings the round back.

**2. Any order (1 minute).**
In the same design right-click the Extrude of the hole > **Suppress Features**, then the Fillet > **Suppress
Features**. Switch them on again in the wrong order: the hole first, then the round. Everything is as it was.

**3. What a lost face looks like (1 minute).**
Put a Fillet of 1 mm on the hole's rim. Then right-click the Extrude of the hole > **Delete**. The Fillet turns
red; hold the mouse on it: it says that the edge it was on no longer exists, and to edit it and pick again. Ctrl+Z.
