# Track B checked: sculpting (branch `track/b-check`)

**My advice: take it in, with these repairs.** The clay itself is good: nothing I did to it lost work or gave a wrong
solid without a word. What was wrong lay mostly just behind it, in the steps people do next.

## What was wrong and is right now (worst first)
1. **An extrude up to a sculpted body could run right through it**: a post on a knob came out 48 mm under the bottom, and
   nothing said so. A finished form looks like one skin and is many patches; only the clicked patch counted. Now the skin
   counts. Proof: the post's volume against the height of the form's surface, on nine forms (`form_after_check`, "post").
2. **An AI app without a window lost an open form**: an extrude made after a sheet took the sheet's place. In the window it
   was right. It also put a form beside a new component, not into it, and refused lengths like `"2 in"`.
3. **A hollow knob or jar became a faulty part by saving and opening it.** Same shape, but later steps could fail on it.
   And FreeCAD's strict check found fault with nearly every hollow form (the track had taken that as unavoidable): edges
   claimed smaller gaps than they had. Now they say the real ones, at most 0.0005 mm, and all pass (`form_shell_check`). For
   every Shell made or worked out again from now on; a STEP file read back still shows the strict fault, as a valid solid.
   Found last, by an outside reader: where a form bends more tightly than its wall is thick (a knob, the roots of a bottle's
   handle), the inside **folded over itself** unseen, also in the track's own test. Now it is made another way or refused.
4. **Shell after a rounding** searched for 40 to over 100 seconds and then said "too thick". Now it says within seconds what
   helps: make the Shell before the rounding, and how. I followed the sentence on two bodies: it works.
5. **Shell refused a face mask** (a thick sheet with leaning edges) at every useful wall. 1 mm goes now. In a few places it is
   0.95 to 1.03 mm thick; the timeline says that.
6. **Bridge between two spouts on one side** (the plain way to make a handle) was flat and crossed itself. With 3 faces or
   more it bends round like a cup's handle now; with fewer the dialog says why not.
7. **Simulation, Animation or a drawing with a form open**: you came back and the clay was invisible. Now they wait, with a
   sentence.
8. **Finish Form did not say that a form is open** (so a surface, no solid), though the manual promised it. It does now.
9. **What you see**: no black dots on a finished ball; whole sentences instead of "+ 1 more"; Bridge says to go on to Side
   Two; no warning before you have done anything; "T-Spline", Autodesk's word, is out of the dialogs.

## See it in five minutes
1. **SOLID > CREATE > Create Form**, **CREATE > Cylinder**, **XY** plane, Diameter `70`, Height `160`, Height Faces `6`, **OK**.
2. **MODIFY > Edit Form**, Coordinate Space *Selection Space*. Click a face high on the side. Hold **Alt** and pull its blue
   arrow out by about 25. Do the same with the face low down on the same side. **OK**.
3. **MODIFY > Bridge**: click the end of the upper spout; click the box *Side Two* (the dialog says it), then the end of the
   lower spout. Read the sentence, then type Faces `4`: a handle. **OK**.
4. Try the workspace button > **Simulation**: it says to finish the form first. **Finish Form**: it says the body is open.
5. Double-click the form in the timeline, **MODIFY > Fill Hole** at top and bottom, **Finish Form**: a solid, no dots.

## Tried, and it held
- **Eight things, AI connector:** mouse, bottle with handle, grip, car mirror, spoon, chair, knob, mask: hollowed, a boss, a hole, a
  fillet, cut by a plane, the form edited under all that, saved, opened, sent out as STEP and 3MF. **In the window** with real
  clicks: the same eight (four by the track's own tests, four by mine), shorter: no boss, and no cut by a plane.
- **Other programs read the files:** lib3mf finds every 3MF closed; CGAL, which calculates exactly, finds no crossing in any;
  another build of the STEP reader finds every solid sound.
- **Joined with `track/all`** (23 Dec): 276 checks of later steps, 23 of Shell, 22 window tests, 4 brushed shapes: all pass. All 688 unit
  test files run: `lattice`, `sim_studies`, `configurations`, `screens`, `exact_volume` fail, without my work too.
- **Volumes** of the eight against the smooth surface: at most 2 millionths off. Gaps in a finished form: 0.0000001 mm.
- **14 long sessions** of 8 to 25 tools with symmetry, creases, stars and holes: every state back by Undo and again by Redo, the
  same after saving in the middle, after Finish and its Undo, and after Cancel.
- Esc in a drag, Cancel, a second design, inches, symmetry cleared next to creases, copy, suppress, delete.

## Still wrong
- The spoon (2.5 mm, round rim) cannot be hollowed: the rim bends too tightly for any useful wall. That is said.
- A chair's boss that hung over its edge failed when the edge moved away; the timeline says only "could not be computed".
- Later steps on a form of many patches are slow: 5 to 26 seconds each on the knob here.
- Where sharp lines cross the foot of a pulled-out arm, Shell may refuse a wall that would fit (it says how uneven it would be).

## Decided without asking
- Other workspaces wait for Finish Form; a bridge between two faces that look the same way bends (Fusion's help says
  neither). A wall up to a tenth off somewhere is made and said; before, more than 2 hundredths was refused.
