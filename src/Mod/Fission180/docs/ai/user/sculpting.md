<!-- A copy of docs/fission180/sculpting.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Sculpting: shapes like clay

Some things have no straight sides: a computer mouse, a handle, a chair seat. For those there is the FORM
workspace. You start with a simple shape of a few faces, pull at it as if it were clay, and get an ordinary solid at
the end that you can hollow, round, cut and print.

It works the way Fusion's Create Form does. No headset, no AI and no internet are needed.

## Ten minutes: a computer mouse

1. **SOLID > CREATE > Create Form.** The tabs change to **FORM**: from here on you are working on clay.
2. **CREATE > Box**, click the **XY** plane. Type Length `110`, Width `62`, Height `38`; Length Faces `4`,
   Width Faces `2`, Height Faces `2`. Set **Symmetry** to *Mirror*, tick only **Width Symmetry**: now both sides do
   the same. **OK**.
   The form is round, though it was a box: every face is pulled smooth between its neighbours.
3. Look from the side: click **FRONT** on the ViewCube. **MODIFY > Edit Form**, and drag a box with the mouse around the
   upper points at the right end (that is where the fingers go). Pull the blue arrow that points up **down** by 14 mm, or
   type `-14`. The mouse gets its nose.
4. Click the point in the middle of the side that faces you and push it 5 mm in: that is where the thumb goes. The other
   side follows. **OK**.
5. Turn the view so that you see the underside. Double-click an edge of its rim: the line of edges on that side is
   picked. Hold **Ctrl** and do the same on the other three sides. **MODIFY > Crease**, **OK**. Creased edges are sharp, all
   others stay round: the mouse stands flat now.
6. **Finish Form.** In the timeline there is one step more, and in the browser an ordinary body.
7. **MODIFY > Shell**, click the bottom face, `2` mm: hollow and open below.

**You can always go back:** a double click on the form's step in the timeline opens the clay again. When you press Finish
Form, everything after it (the shell, holes, roundings) is worked out again.

## What is what

| You want to | Tool |
|---|---|
| start with a shape | CREATE: Box, Plane, Cylinder, Sphere, Torus, Quadball, Pipe, Face; or from sketch lines: Extrude, Revolve, Sweep, Loft |
| push, pull, turn, make bigger | **Edit Form**. Hold **Alt** while you pull a face: new faces grow out of it, like a spout |
| make clay of a scan | **Wrap Mesh**, see below |
| see where a wall gets too thin | **Clay Analysis**, see below |
| shape it by hand, as with real clay | **Sculpt**: five brushes, see below |
| more places to pull at | **Insert Edge** (a new line beside the picked one), **Subdivide**, **Insert Point** |
| a sharp edge | **Crease**; back to round: **UnCrease** |
| a tight rounding instead of a sharp edge | **Bevel Edge**, or **Slide Edge** to bring two lines closer together |
| a handle or a hole through | **Bridge**: a face here, a face there, and faces between them. Two ends that look the same way, with 3 faces or more between them: it bends round like a cup's handle |
| close an opening | **Fill Hole** |
| both sides alike | the **SYMMETRY** group, or Symmetry in the first shape's dialog |
| a sheet with a thickness | **Thicken** |
| a flat place, to stand on or to drill | **Flatten**, then Crease round it |

| Key | |
|---|---|
| `Alt` + `1`, `2`, `3` | see the box, both, or only the smooth shape |
| double click | on an edge: the whole line of edges; on a face: the whole body |
| `Shift` + `Up`, `Down` | the picked part grows, shrinks |
| `Ctrl` + `Z` | one tool back, inside the form too |

Start with **few faces**. A mouse needs about 40. With few faces every pull gives a calm, even surface; with hundreds it gets
bumpy, and each bump has to be smoothed by hand.

## Brushes: MODIFY > Sculpt

Press on the clay and drag. The ring under the mouse shows how wide the brush is.

| Brush | |
|---|---|
| **Grab** | takes hold of the clay and pulls it along |
| **Inflate** | makes it swell, by up to a tenth of the brush's size a stroke; with `Ctrl` it goes in |
| **Smooth** | evens out bumps; a ball stays a ball. `Shift` with any other brush does the same |
| **Flatten** | brings the clay to the level where you began |
| **Pinch** | draws the clay to the line you follow, for a crisper ridge; with `Ctrl` it spreads |

- **Size** is in mm, across. `[` and `]` make it smaller and larger. **Strength** is how much of it happens.
- `Ctrl` + `Z` takes the last stroke back. After **OK** each stroke is an undo step of its own.
- **A red ring** means that the faces there are too wide for so small a brush. Take a larger one, or click **Refine
  Here**: more faces, the same shape. Refine late: with few faces the clay stays calm.
- Both sides of a symmetry follow, sharp edges stay sharp, and what is frozen (MODIFY > Freeze) does not move.

## Clay around a scan: CREATE > Wrap Mesh

Bring the scan in (**INSERT > Insert Mesh**), then **Create Form**, **CREATE > Wrap Mesh**, and click the scan.

- **Faces over the Mesh** follows holes through the scan, like a mug's handle. **Box** and **Ball** close them.
- **Faces** is about how many the clay gets. 100 to 300 is right for most scans, and evens out their noise.
- The colours show how far the clay lies from the scan, and the dialog says it in mm: on average, and at most, with the place.
- **Refine Where Far** makes the faces smaller where it is further off than the **Tolerance**. This can take half a
  minute; Cancel in the small window stops it.
- After **OK** the scan is out of sight (it lies in the very same place): its eye in the browser brings it back.
- Sharp edges of the scan come out rounded. Pick the lines there and **Crease** them, or refine.

## See thin walls while you shape: UTILITIES > Clay Analysis

- **Thickness**: a wall thinner than your number is red, up to twice as thick orange to green. For a 0.4 mm nozzle `1.2` is a
  good number. The dialog says the thinnest wall in mm and where it is.
- **Curvature**: bends tighter than your radius are red where the clay bulges, blue in a hollow. A Shell cannot be thicker
  than the tightest bulge.
- **Distance to Mesh**: how far the clay is from the scan.
- Click **OK** and the colours stay on while you use Sculpt, Edit Form and all other tools; Sculpt says the thinnest wall
  after every stroke. Set it to *Nothing* to turn it off.

## When it says something

- **It says the form is open** when you finish it: there is a hole in the clay, and it becomes a surface body, not a solid. Fill Hole closes it; or
  leave it, if a surface is what you want.
- **"The form crosses itself ..."** One part was pushed right through another. That cannot be a solid thing, so it is kept
  as a surface body until you pull the parts away from each other. Steps after it wait, and are there again then.
- **"... has nothing to work on"** in the timeline: the form before that step crosses itself. Put the form right, not the step.
- **"Reduced Star does not come out the same on every side"** (Fill Hole on a round form with circular symmetry):
  choose *Fill Star* or *Collapse*.
- **Shell says the wall does not go here, and names the thickest that does**: somewhere the form bends more tightly than the
  wall is thick. Take a thinner wall, or make that bend wider. Holes, pockets and roundings made since the form are fine:
  the wall goes round them with the same thickness, also where it is thicker than the rounding. If Shell names a step it
  cannot follow (one that adds material, a rounding round the face you take away), drag the Shell in front of it.

## With an AI app

"Make a pebble 60 x 40 x 20 mm and hollow it" is enough. The app uses `create_form`, looks with `get_form` and changes with
`edit_form`, and what it makes is the same clay: you can open it by a double click and pull at it yourself.

## What it does not do

- Fusion's `.f3d` files with forms in them cannot be opened: the format is closed.
- Freeform edges that curve inside one face, as in some special T-spline files, are not there. Every form is made of faces
  with mostly four corners.
- In VR the FORM workspace does not open: forms are made with the mouse, on a computer. A finished form is an ordinary body
  there.

More detail, tool by tool, and where Fusion's behaviour had to be guessed: `parity/form-window.md`, `parity/form-create.md`,
`parity/form-modify.md`, `parity/form-solid.md`.
