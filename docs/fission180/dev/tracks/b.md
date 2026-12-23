# Track B: sculpting (branch `track/b-sculpt`)

You asked for: "Sculpt workspace: box/plane/cylinder/sphere forms, edit form, insert edge, crease, bridge, symmetry,
convert to a valid B-rep solid". The workspace was already on `develop`. This branch proves that each of these works, and
repairs what did not. No new library, no change to FreeCAD's own files.

**My advice: take it in.** Nearly everything is a repair, and most of them also help parts that were never clay.

## What works, and how that is known

| You asked for | Works | How it is known |
|---|---|---|
| Box, Plane, Cylinder, Sphere | yes | finished, measured and compared with the size typed or a school formula |
| Edit Form, Insert Edge, Crease, Bridge, Symmetry | yes | each one used as its dialog uses it, undone, redone, saved in the middle, opened again, finished |
| Convert to a valid solid | yes | 250 forms changed at random, with the finished code: 190 sound, closed solids of the right volume, 60 that went through themselves and were told so, none wrong. 29 difficult ones are in every test run |
| The AI app (MCP) | yes | `create_form`, `edit_form`, `get_form` make the same shapes |
| Undo, save and open | yes | for every tool in the table, also in the middle of the clay |

A form pushed right through itself cannot be a solid. It is kept as a surface, the timeline says why, and it becomes a
solid again when you pull the parts away from each other.

**What you do next with it.** Ten finished forms (a mouse, a knob, a chair, a pebble, a ball, a ring, a box, a jar, a fish, a bent
rod) were each hollowed, drilled, rounded, joined to a box, cut in two, pushed and pulled, sent out as STEP and 3MF and
read back, weighed, and then changed again with all those steps after them: 319 checks, none wrong.

**Speed**, on one core, measured twice:

| Faces | Finish Form | You had asked for |
|---|---|---|
| 120 | 0.3 to 0.9 s | below 1 s |
| 1,044 | 0.9 to 1.2 s | below 5 s |
| 2,052 | 0.8 to 1.3 s | |

Pulling at a form of 2,052 faces takes 4 to 7 thousandths of a second a picture for our own part of the work; 30
pictures a second leave 33. Drawing them on a real graphics card cannot be measured here: that is for you to feel.

## What was wrong and is repaired

- **Shell** refused every thickness on a form with one sharp line that runs out into a smooth face, and gave a wrong reason.
  Now the wall is made from the clay itself. Of 61 random rough forms the old way alone makes 26 hollow, now it is 32. The other
  29 bend more tightly than the wall is thick: no wall goes there, and you are told so in seconds, mostly with the thickest that does.
- **Shell on a bottle** with a handle and a rounded bottom took 10 seconds, now 3.
- **Cutting a form in half** along its middle, **Press Pull** and **Delete Face** on a flat end between smooth sides: the
  program hung for good. Now they take seconds. Delete Face may say after a minute that it cannot; Cancel works.
- **Weight and volume** of some smooth parts were up to 0.3 % wrong in FreeCAD: enough for a Join to be refused as impossible.
  Now they are right.
- An AI app working in a component you had moved got its places wrong; it is now told where the component stands.
- The mouse in the beginner's page `docs/fission180/sculpting.md` was made step by step, and the page corrected.

## What does not work

- **Shell after a hole or a rounding** on such a rough form. Do the Shell first; the message says so. Or drag the marker at
  the end of the timeline back to just after the form, make the Shell there, and drag it to the end again. On ordinary
  forms both ways round work, but not with a wall thicker than the rounding.
- A curved face cannot be taken away by Shell on such a form, only a flat one with sharp edges.
- Rounding the rim of an opened mouse goes up to 0.7 mm on a 1.5 mm wall: there is no more room.
- Display Mode and Enable Better Performance have no AI tool. They change only how the clay is drawn.
- Forms are made on a computer. In the headset, Create Form says so.

## What is next

1. The same kind of wall after holes and roundings.
2. Wrap a form round a scanned mesh (Fusion's Pull does it point by point; ours too).
3. Sculpting by hand in the headset, once you say so.

## Decided without asking

- A form that crosses itself is kept as a surface with a sentence, and never made a broken solid.
- Press Pull on the flat end of a form or a loft goes straight on; its rounding, if it had one there, is said to be lost.
- Halves are cut exactly on the plane; only where the program cannot, up to 0.001 mm beside it, and the log says so.
- Shell asks the old way first, so that designs you have keep their walls and the names of their faces.
- A wall made from the clay may be off by a hundredth of its thickness (two at worst): 0.015 mm on 1.5 mm. A printer cannot show it.

## Look at it in five minutes

1. **SOLID > CREATE > Create Form**, then **CREATE > Sphere**, click the **XY** plane, Diameter `60`, **OK**.
2. **MODIFY > Crease**, click **one** edge at the top, **OK**. The ball has one sharp line that fades out.
3. **MODIFY > Edit Form**, set Coordinate Space to *Selection Space*, click a face on the side, pull the blue arrow (it points
   away from the ball) out by `15`. **OK**. **Finish Form**.
4. **MODIFY > Shell**, click the body in the browser, type `40`: it says that this does not go, and how thick would.
   Type `2`, wait some seconds, **OK**. Before, every thickness was refused here, with a reason that was wrong.
5. **INSPECT > Section Analysis**, click the **XZ** plane: look at the wall. It is even, under the sharp line too.
6. Double-click the form in the timeline, pull something, **Finish Form**: the wall follows.

The window test `form_body_ball` does nearly the same with clicks of its own.
