# Track A, the second judge: a timeline you can trust

For Luca. Branch `track/a-check`: the builder's branch (`track/a-reliability`) plus what is below. Nothing is merged. The
builder tried random parts; this page is about parts as people make them.

29 everyday designs (an enclosure and its lid, a shelf bracket, half a gearbox, a phone stand, a hinge, a pipe clamp, a folded box...)
had their first sketch changed the way you would do it: a line dragged, a corner deleted, a hole drawn in, a side swapped for an
arc, the plane changed, the Extrude turned round, another count in a pattern, a step put in in the middle. Eight of them carried
colours, pictures, loads, milling, joints and a drawing. Each was compared with the same design built fresh. The timeline
itself was wrong in four ways; most of what was wrong hung *beside* the timeline.

## What was wrong and is right now (worst first; each said nothing before)

1. **The screw that changed holes.** A screw jointed into the fourth hole of a row; make the row three holes: the screw sat in the
   third, 24 mm off, and stayed there after Ctrl+Z. Now it stays put, its joint says that the edge is gone, and Ctrl+Z puts all
   in order. (Proof: `person_assembly_window.py`, real clicks, fails on the builder's code.)
2. **Loads, fixed faces and pictures on the wrong wall.** Swap an enclosure's side for an arc: the force, the fixed face and the
   decal on it were on the *inside of the opposite wall*, 88 mm away. Now each says that its face is gone.
3. **A joint on the front that went underneath** when a bevel was put in earlier with the history marker. It stays on the front.
4. **An Extrude turned round and back.** Rounds and sketches on a plate's top went to its bottom and stayed there. They stay on their end.
5. **A slot on another face.** Delete the line under a bracket's shelf: the slot on the shelf went on to the slope. It says so now.
6. **A sawn-off imported bracket.** Switch Split Body off and on: about one time in three a sketch on the sawn end was
   at the part's other end, 68 mm away (12 runs since: never).
7. **A colour that spread** to the round beside its wall; **a selection set that said "gone"** and still handed out another edge.

Loud, but needless, and gone: a corner's round given up when its side became an arc; a plate's top "gone" when the plate got longer.

## The numbers

| Check (all in `Fission180Tests/`) | Tried | Wrong |
|---|---|---|
| 29 designs, 193 edits, each with Undo and Redo (`person_edits.py`) | 801 looks | 0 |
| ...the first sketch on another plane | 60 looks | 0 |
| ...the Extrude turned round, and back | 26 designs | 0 silent; 1 stays red after turning back (below) |
| What hangs on eight of them (`hanging_check.py`) | 10,202 looks | 0 |
| An assembly of ten, and configurations (`whole_design_check.py`) | 83 | 0 |
| By real clicks (two `person_..._window.py`) | 129 | 0 |
| The builder's own 27 parts, quick set; the golden models | 171 looks; 731 | 0; 2 known ones |

Held without repair: configurations (42 switches), drawing dimensions, driven sizes; in the window Esc half way, Cancel, saving and
opening again. Not tried: links to parts exported to another design file, Measure results kept on screen.

## Speed (a part of 100 steps, against `develop`, side by side)

The first sketch wider 40.5 s and 40.6 s; thicker 44.8 and 41.7; a pocket in the middle 28.3 and 30.1; a round switched off 196 and
132; a boss switched off 159 and 118. **At the limit you set (a fifth):** Redo of that middle pocket, 18 to 22 % slower (22 s, now 27).
Undo and Redo that need no building take up to 0.4 s longer, about 1 s at most.

## What is still not as you might want it (all of it says so)

- **An Extrude turned round mirrors the sketches on its end** (the builder's decision, with a yellow note). A cut drawn off centre
  can miss the part then, and a Full Round on such a part (`gadget`) stays red after turning back until its faces are picked again.
- **A side deleted and drawn anew at more than 30 degrees, its corner moved too,** loses the round there. The Fillet says which.
- **What needs a flat face** (a decal, a load, a section) does not follow a side that became an arc; a colour, a set, a joint do.

## What I decided

- **A face made by another sketch line is another face**, however alike it is: better a yellow step than a wrong part.
- No changes to FreeCAD's own files, no new command. Old designs open as before.

## Look at it in five minutes

1. Sketch a rectangle 100 x 40 on the ground plane, Extrude 10. On the top a circle of 5 mm near the left end, Extrude it down
   through. Rectangular Pattern of that Extrude along the long side: 4, spacing 24.
2. INSERT > Hardware: a screw on the rim of the *fourth* hole, "Rigid joint to what it is placed on" ticked.
3. Double-click the pattern in the timeline, 3, OK. The screw stays and its joint turns yellow; hold the mouse on it. Ctrl+Z: all well.
4. Fillet the plate's top front edge. Double-click Extrude 1, type -10, OK; again, 10, OK. The round is on the top edge.
