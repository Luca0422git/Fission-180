# Track A, the second judge: a timeline you can trust

For Luca. Branch `track/a-check`: the builder's branch (`track/a-reliability`) plus what is below. Nothing is merged;
`develop` and `Release` are untouched. The builder tried random parts; this page is about parts as people make them.

## In one paragraph

29 everyday designs (an enclosure and its lid, a shelf bracket, half a gearbox, a phone stand, a hinge, a pipe clamp, a folded box, a
plastic shell with bosses...) had their first sketch changed the way you would change it: a line dragged, a corner cut off or
deleted, a hole drawn in, a side swapped for an arc, the Extrude turned round, another count in a pattern, a step put in in the
middle. On eight of them hung colours, pictures, loads, milling, joints and a drawing. After each edit everything was compared
with the same design built fresh. The builder's repairs held for the steps of the timeline, with three exceptions; most of
what was wrong hung *beside* the timeline.

## What was wrong and is right now (worst first; each said nothing before)

1. **The screw that changed holes.** A screw jointed into the fourth hole of a row; make the row three holes: the screw sat in the
   third hole, 24 mm off, and stayed there after Ctrl+Z. Now it stays where it is, its joint says that the edge is gone, and Ctrl+Z puts
   all in order. (Proof: places worked out by hand; `person_assembly_window.py` with real clicks fails on the old code.)
2. **Loads, fixed faces and pictures on the wrong wall.** Swap the right side of an enclosure for an arc: the force, the fixed face and
   the decal on that side were on the *inside of the left wall*, 88 mm away. The simulation would have run with that. Now each says
   that its face is gone.
3. **An Extrude turned round, and turned back.** Rounds and sketches on a plate's top went to its bottom, because that faced up
   then, and stayed there when you turned the Extrude back. They stay on the end they were on, both ways.
4. **A slot on another face.** Delete the line under a bracket's shelf and pull the foot's end over to the wall: the slot on the shelf went on
   to the new slope. It says now that its face is gone.
5. **A colour that spread.** Colour a wall that has a rib on it, then draw a hole in the first sketch: the round beside the wall was
   coloured as well.
6. **A selection set that said "its edge is gone"** and still handed out another edge to whoever used it.

And two that were loud but need not have been: a corner's round was given up when one of its two sides became an arc *and* moved in
the same edit; a plate's top was "gone" after the plate was made longer round a wall that stands on it.

## The numbers

@NUMBERS@

## What was tried and held

- With the mouse and the keyboard (`person_edits_window.py`, 117 checks): Sketch 1 opened, its side dragged, a line begun and given up
  with Esc, a circle, a side deleted and drawn as an arc, a corner deleted; the pattern's count, OK and Cancel; the Extrude turned
  round; a bevel put in behind the post with the history marker; after each Ctrl+Z back to the start and Ctrl+Y; saved, closed, opened.
- An assembly of ten (a base, eight screws in a pattern's holes, a lid that turns): the base longer, a corner cut off, a hole
  before all others, an arc, thicker, three in a row, its rounds off, each undone and redone, and opened again.
- Configurations: 42 random switches between rows (sizes, steps switched off), each part as if built with that row's values.
- Drawings: lengths and diameters on plates, holes and copies of holes said the right size, or went when their edge was gone.
- Sections, 2D Contours, looks, sets, joints on eight designs; hardware screws (jointed ones follow; loose ones stay, as in Fusion).

## Speed

@SPEED@

## What is still not as you might want it (all of it says so)

- **An Extrude turned round mirrors the sketches on its end** (the builder's decision: a yellow note says it). A cut drawn off centre can
  miss the part then; it says that it cuts nothing.
- **A corner whose one side is deleted and drawn anew at more than 30 degrees** loses its round. The Fillet says which.
- **What needs a flat face** (a decal, a load, a section) does not follow a side that became an arc; a colour, a set and a joint's side do.
- Two flush faces that are one and are pulled apart: what was on them stays on the part that did not move.

## What I decided

- **A face made by a sketch line that was already there is another face**, however alike it is. Better a yellow step than a wrong part.
- **No changes to FreeCAD's own files, no new command, no new library.** Old designs open as before.

## Look at it in five minutes

1. SOLID > Create Sketch, ground plane, Rectangle 100 x 40, Finish. `E`, 10, OK. Create Sketch on the top: a circle of 5 mm near the left
   end. Finish, `E`, drag down through, OK. Rectangular Pattern of that Extrude along the long side: 4, spacing 24.
2. INSERT > Hardware: a screw on the rim of the *fourth* hole, with its joint.
3. Double-click the pattern in the timeline, 3, OK. The screw stays where it was and its joint turns yellow; hold the mouse on it.
   Ctrl+Z: the hole is back, the yellow is gone.
4. Fillet the plate's top front edge. Double-click Extrude 1, type -10, OK; again, 10, OK. The round is on the top edge.
