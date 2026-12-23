# Track A, the second judge: a timeline you can trust

For Luca. Branch `track/a-check`: the builder's branch (`track/a-reliability`) plus what is below. Nothing is merged into `develop`.
29 everyday designs (an enclosure and its lid, a shelf bracket, half a gearbox, a phone stand, a hinge, a pipe clamp, a folded box...)
had their first sketch changed the way you would do it: a line dragged, a corner deleted, a hole drawn in, a side swapped for an
arc, the plane changed, the Extrude turned round, another count in a pattern, a step put in in the middle. Eight of them carried
colours, pictures, loads, milling, joints and a drawing. Each was compared with the same design built fresh. The timeline
itself was wrong in a few ways; most of what was wrong hung *beside* it, or came from another design file.

## What was wrong and is right now (worst first; each said nothing before)

1. **The screw that changed holes.** A screw jointed into the fourth hole of a row; make the row three holes: the screw sat in the
   third, 24 mm off, also after Ctrl+Z. It stays put now, its joint says that the edge is gone, and Ctrl+Z puts all in order.
2. **Loads, fixed faces and pictures on the wrong wall.** Swap an enclosure's side for an arc: the force, the fixed face and the
   decal on it were on the *inside of the opposite wall*, 88 mm away. Now each says that its face is gone.
3. **A joint on the front that went underneath** when a bevel was put in earlier with the history marker. It stays on the front.
4. **An Extrude turned round and back.** Rounds and sketches on a plate's top went to its bottom and stayed there. They stay on their end.
5. **A slot on another face.** Delete the line under a bracket's shelf: the slot on the shelf went on to the slope. It says so now.
6. **A sawn-off imported bracket.** Switch Split Body off and on: about one time in three a sketch on the sawn end was
   at the part's other end, 68 mm away (12 runs since: never).
7. **A body from another design file (Derive).** Turn its Extrude round there and back: in 5 of 27 designs the sketches, rounds and
   holes here were on the wrong end (part of it said so). Delete a line there: a slot here went on to the slope, silently.
8. **A sketch on a folded wall** lost two of its projected edges when the sheet got thicker (`develop` does not have this fault).
9. **A colour that spread** to the round beside its wall; **a selection set that said "gone"** and still handed out another edge.

Loud, but needless, and gone: a corner's round given up when its side became an arc; a plate's top "gone" when the plate got
longer; a Full Round and what follows it red after an Extrude was turned round and back.

## The numbers

| Check (all in `Fission180Tests/`) | Tried | Wrong |
|---|---|---|
| 29 designs, 193 edits, each with Undo and Redo (`person_edits.py`) | 801 looks | 0 |
| ...on another plane; the Extrude turned round, and back | 60 and 104 looks | 0 silent, 0 after turning back |
| ...the first two steps in another file, Update pressed (`linked_edits.py`) | 27 designs, 602 looks | 0 |
| What hangs on eight of them (`hanging_check.py`) | 10,202 looks | 0 |
| An assembly of ten, configurations (`whole_design_check.py`); real clicks (`person_..._window.py`) | 83; 129 | 0 |
| The builder's own 27 parts, quick set; the golden models | 171 looks; 731 | 0; 2 known ones |

Held without repair: configurations (42 switches), drawing dimensions, driven sizes; in the window Esc half way, Cancel, saving and
opening again. Measure keeps nothing in a design, so nothing of it can go wrong. Not tried: linked components with later steps.

## Speed (a part of 100 steps, against `develop`, side by side)

No edit is more than 6 % slower: the first sketch wider 39 s and 39 s, thicker 43 and 40, a pocket in the middle 31 and 31. Switching
a round off: 181 and 118; a boss: 126 and 108. Redo of the middle pocket is 12 % slower (it was 34 %). An Undo or Redo that needs no
building takes up to 0.4 s longer, about 1 s at most.

## What is still not as you might want it (all of it says so)

- **An Extrude turned round mirrors the sketches on its end** (the builder's decision, with a yellow note). A cut drawn off centre
  can miss the part, and what stood on it is red, until you turn the Extrude back or move the sketch.
- **A side deleted and drawn anew at more than 30 degrees, its corner moved too,** loses the round there. The Fillet says which.
- **What needs a flat face** (a decal, a load, a section) does not follow a side that became an arc; a colour, a set, a joint do.
- Decided: **a face made by another sketch line is another face**, however alike it is: better a yellow step than a wrong part.

## Look at it in five minutes

1. Sketch a rectangle 100 x 40 on the ground plane, Extrude 10. On the top a circle of 5 mm near the left end, Extrude it down
   through. Rectangular Pattern of that Extrude along the long side: 4, spacing 24.
2. INSERT > Hardware: a screw on the rim of the *fourth* hole, "Rigid joint to what it is placed on" ticked.
3. Double-click the pattern in the timeline, 3, OK. The screw stays and its joint turns yellow; hold the mouse on it. Ctrl+Z: all well.
4. Fillet the plate's top front edge. Double-click Extrude 1, type -10, OK; again, 10, OK. The round is on the top edge.
