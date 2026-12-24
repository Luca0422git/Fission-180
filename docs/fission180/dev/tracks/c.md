# Track C: lattices inside your parts

Branches `track/c-lattices` (first round) and `track/c2-lattices` (second round, on top of it: the blend at the skin and the
drain holes), 2026-12-23. Nothing of it is in `develop`. Spec: [briefs/track-c.md](../briefs/track-c.md). The page
for people who use it: [lattices.md](../../lattices.md).

**In one line:** SOLID > MODIFY > **Volumetric Lattice** fills a body with a gyroid, a honeycomb or a grid of struts, as
dense as you say, and makes one watertight body of it that goes to your printer as 3MF or STL.

A *lattice* is what a slicer calls infill, but here you design it: you choose where it is dense, how thick its walls are,
and you can leave it open to look at. A part gets much lighter and keeps its outside exactly.

## Look at it in five minutes

1. New design. CREATE > Box: 60 x 40 x 20 mm, OK.
2. MODIFY > **Volumetric Lattice** (under Combine). Click the box. It turns to glass and shows the gyroid inside.
3. Cell Size `8 mm`, Solidity (%) `20`. The grey text at the bottom says how thick the walls come out, and warns when that is
   thinner than a 0.4 mm nozzle can print. Press OK.
4. The box looks solid again: its skin is closed. INSPECT > **Section Analysis**, click one of the coloured squares at the
   origin (the faces of a mesh cannot be picked for it), type `20` or `-20`: there is the lattice, with its cut filled in. Cancel.
5. Double-click the last step in the timeline. Skin: **With Open Faces**. Click in the Open Faces box, then the top face. OK: now you look into it.
6. Double-click again. Skin **None**: the whole box is lattice, cut off sharp at its faces. Cell Shape **Octet** gives struts.
7. Double-click the Box step at the left and make it 80 long: the lattice follows. Ctrl+Z.
8. UTILITIES > 3D Print, or File > Export: 3MF or STL.

New in the second round:

9. Double-click the lattice step again. Skin: **All Faces**, Cell Shape **Gyroid**. The grey text now says "2 separate empty spaces,
   closed all round": a gyroid's wall has two sides that never meet.
10. **Blend Distance** `1 mm`. Tick **Drain Holes**. Two short tubes show at the bottom: where the holes will be. The text says
    "2 drain holes of 3 mm". Want them elsewhere? Click in the Drain Faces box, then a side of the box.
11. OK. Look at the bottom: two round holes. Section Analysis as in step 4 shows the walls flowing into the skin.

With Claude connected: "Make this bracket 40 % lighter with a gyroid inside, denser at the bottom, and save it as 3MF."

## What works, with the proof

"By hand" is a formula from a textbook, worked out without the program. About 160 of these checks run by themselves with
the other tests (`lattice_check`, `test_lattice_core`), and 121 more with real clicks in the window (`lattice_dialog`).

| What | Proof |
|---|---|
| Seven cells: Gyroid, Schwarz P, Schwarz D, Cross, X-Cell, 2.5D X-Cell (Fusion's six) and Octet | The gyroid's and Schwarz walls against the known formula for such surfaces; round struts that cross, by hand |
| **Solidity** in percent: what you ask is what you get | 30 x 24 x 18 mm block: 6442 mm3, by hand 6450 (0.1 % off). A dome: 0.5 % off. Asked for in the task: within 2 % |
| Or the **wall / strut thickness** in mm | Measured in the finished mesh with another program's distance tool. Walls, 0.80 asked: 0.79 in the middle of the range, from 0.76 to 0.87 at Medium, 0.77 to 0.85 at High. Struts, 1.20 asked: 1.15 at Medium, 1.17 at High |
| **Graded**: along X, Y or Z, from the skin inward, or between two faces you click | Slices cut out and measured: asked 45 / 35 / 25 %, found 45.0 / 35.1 / 25.2 % |
| **Skin** all round, with open faces, or none | The outside stays the body's own, to the last digit; sharp edges stay sharp without a skin too |
| The **closed hollow** of a shelled body (Shell with no face picked) filled: a row "Fill" shows up | 12,788 mm3, by hand 12,768; the wall Shell made is untouched |
| **Blend Distance**: walls and struts run into the skin (or the wall of a hollow) in a round | Struts that end square on a skin: every point in the 16 corners against the ball that would roll there. 1.0 asked: 0.98 to 1.02 mm at High. On a 400 x 300 mm plate with seven holes, 1.5 asked: 1.43 to 1.55 at Low |
| ... and the Solidity stays | 34 mm cube of 30 %, 1 mm blend: volume within 1 % of the sum by hand; the walls get thinner for it |
| ... and 0 is as before | 35 meshes with and without the new code: the same to the last digit |
| **Drain Holes**: one into each closed empty space | Another program floods the finished mesh from outside: nothing stays dry, for all seven cells, boxes, a dome, a hollow, a turned component, a plate with holes. The 2.5D X-Cell is the exception, below |
| **The skin holds** with both of them, on a big flat plate with holes | 400 x 300 x 20 mm, 1.2 mm asked: thinnest place 1.09 to 1.13 mm at Low, by the formulas of the plate's planes and cylinders. On plates of 90 to 160 mm: 0.93 to 0.99 of what was asked. (Until the check of 2026-12-23 it was 0.10 to 0.18 there: see `track/c-check`) |
| **3MF and STL** | Read back by a second reader: same triangles, volume and size |
| **Watertight, and nothing crosses itself** | Looked for by separate code, exact to the last digit: 463 random simple shapes and 212 random CAD bodies (boxes, balls, rings, cones and wedges joined, cut and filleted). 2 of the 212 were refused in words, all others came out closed; in 1 some triangles cross, and they do so already in what FreeCAD makes of the body itself |
| **Linked copies** of a component have them too | Three copies: the same volume, nothing dry in any, two round holes of 2.5 mm in the picked side of each: 9.82 mm2, by hand 9.82. The original deleted: the copy that takes over keeps them |
| **Faces picked in a component that was moved** (open faces, drain faces, dense from face to face) | The same as at the origin. Until 2026-12-23 they were not found there, or looked for in the wrong place: an error of the first round |
| **The count told before OK** | Within 1.5 times what it comes to, in 79 of 81 lattices with a blend (the two others 1.6 and 1.7 times). It was up to 5 times too low with a big blend |
| **Random bodies** with random cells, blends and holes | 221 of them (boxes, balls, hollows, plates with a hole, turned ones): 7 were refused in words, the others are closed and nothing crosses itself. What the step says is closed is what the flood finds, but for two plates of 2.5D X-Cell with 177 and 404 pipes: there three holes had left walls as thin as paper. Repaired since: such holes are not made and count as closed ([c-check.md](c-check.md)); the two plates themselves were not run again, but others like them were (cells of 6.1 mm: 3 mm holes 66 of 82, 5.5 mm holes none) |
| Undo, redo, save and open, suppress, the body changed, a moved and turned component, inches, two bodies, a parameter as cell size | `lattice_check` |
| After it: the MESH tools (Plane Cut, Combine, Reduce, Repair, Move), Section Analysis, its weight | `lattice_check`, part `after` |
| The AI connector: a new tool `lattice` | Called in the headless run, with an example in the AI docs |

It works with numpy alone, so on the Quest too (tried here without the other libraries, not on a headset). No new library.

## How fast (a busy computer, each measured twice)

A block of 100 x 100 x 60 mm, 6 mm gyroid cells, 20 %:

| | Time |
|---|---|
| Quick look while you type | 0.2 to 1.3 s (from about 400,000 triangles on, it shows one slice through the middle, and says so) |
| OK, with a skin | 10 to 14 s, 5 million triangles, 1.4 GB of memory |
| OK, without a skin | 28 to 33 s, 6.6 million triangles, 2.2 GB |
| Save the design / open it (with a skin) | 16 to 20 s (65 MB) / 6 to 7 s |
| Write STL / 3MF (with a skin) | 3 s (239 MB) / 10 s (55 MB) |

Second round, a cube of 100 mm with 6 mm gyroid cells of 20 % and a skin (8.5 million triangles): 18 s of computing before, 14 s now,
the same mesh to the last digit. The largest part was sorting out and weighing the separate empty spaces. Waiting for it took 22 to
26 s on this busy computer, 24 to 40 s before.

Drain holes add 11 s of computing to that cube (it looks for the empty spaces before and after), and under one second to a part of
100,000 triangles. Each hole costs 0.2 s: a 50 mm cube of 2.5D X-Cell with its 128 holes takes 26 s more (44 before the last
change, the same mesh).

A window shows the progress; Esc stops it and leaves the dialog as it was. Above 12 million triangles it refuses, and
says what to change. For most parts a cell of 8 mm or more is kinder to your slicer.

## What does not work

- **The result is a mesh, not a solid.** Fillet, Shell, Press Pull, Hole and drawings do not work on it. Do them first, then the
  lattice: the step stays in the timeline, so you can still change the solid under it. The dialog says so, and the tools
  refuse in a sentence. (Fusion's lattice is not a solid either.)
- **Convert Mesh** can make a solid of a small lattice, but slowly (25,000 triangles took 86 s) and of thousands of tiny faces.
- **No strength of its walls.** A Static Stress study says how far a part with a lattice bends (since track/together), not whether the
  lattice's own walls hold.
- **The blend is a true round only up to about an eighth of the cell** (1 mm for a cell of 8 mm). Above that, and where a wall meets the
  skin at a very flat angle (under about 37 degrees), it comes out smaller than typed. It rounds the lattice into the skin, not the
  lattice's own corners, nor the skin's inner edges.
- **One drain hole for each empty space, not two**: air has to come in where the resin goes out. Leave a face open for a part full of resin.
- **The 2.5D X-Cell** has a separate pipe for every opening, dozens of them. Those too slim for the hole stay closed at the
  sides; the dialog says how many (in a 40 x 30 x 20 mm box 17 of 75, with holes of 3 mm). A hole never takes from the skin beside
  it, nor from the wall to the next pipe, so close to a side there may be none (measured: 80 x 60 x 12 mm, 283 pipes, 247 holes of 2 mm).
- **A wide hole in a gyroid or its kin can cut into the wall between its two empty spaces** (3 mm in cells of 7 mm). Both spaces are drained
  all the same; the dialog says so.
- **A blend costs triangles**: the round needs a finer grid, up to four times the triangles (the 400 x 300 mm plate: 4.6 million for 1.5) and
  three times the time. The dialog says how many it will be; Refinement Low or a bigger cell brings it down.
- **Tiny closed pockets are not counted**: less than a fiftieth of a cell, with a blend a tenth. In a box they are filled in; in a hollow a few
  cubic millimetres can stay.
- **A rare body cannot be filled** (2 of 212 random ones): where faces meet at a very flat angle FreeCAD itself makes faulty triangles.
  Finer ones are tried and small gaps closed; if that does not help it refuses, and says why.
- **Walls are not exactly even**: a few hundredths of a millimetre up and down (above); at Low a tenth.
- Cells that bend with the shape of the part, and cells you draw yourself: not there.
- Never tried: a real print, Windows, a real headset.

## Decided without asking

- **Where our numbers come from.** Fusion's help pages are blocked from here; I had only what a search shows of them. The place, the name, the
  six shapes and "Solidity" are Fusion's. The start values (Gyroid, 6 mm, 30 %, skin 1.2 mm) and how thick each cell's
  struts are drawn are guesses. If you have Fusion open, compare one.
- **A skin all round is the normal case**, because that prints. Fusion starts from the bare lattice.
- **Octet, open faces, wall thickness and Fill are our own**; Fusion has them differently or not at all.
- **Crumbs are left out.** Without a skin the faces cut off bits that hang on nothing. Bits smaller than half a cell's
  material are dropped, and the text says how many.
- **Drain holes: 3 mm, off at first**, and by themselves they go in from below. "Below" is the design's own down, not the component's.
  Fusion's Volumetric Lattice has nothing like it that I could find; the rows and words are ours.
- **"Blend Distance" is Fusion's name.** That it means the radius of the round is a guess.
- **A blend takes its material from the walls**, so the Solidity stays what you typed. With a wall thickness typed, the
  thickness stays instead and the part gets heavier. When the blend alone would take most of it, it refuses.

## Changed outside the lattice (look at these before it goes in)

- **Section Analysis** on any mesh with many holes: 57 s before, under one now (`section_mesh.py`).
- **MESH > Separate** no longer takes the hollow inside a closed mesh for a body of its own (`mesh.py`).
- A mesh made of a solid (Tessellate too) **keeps its Physical Material**, so it has a weight (`material.py`).
- AI connector: a name shared by a mesh and the solid it was made of now means the mesh; the solid tools say "is a mesh body" and what to use.
- The ribbon's MODIFY menu has one more entry: the **look pictures** of the ribbon differ and have to be taken again.
- `mesh_fast_core.py` (the check of every mesh body) finds separate pieces block by block, and `mesh_boolean_core.py` can cut a small part
  of a mesh alone (for the drain holes). Both give what they gave before.
- `remaining-gaps.md`: row G-96. Track E changed the row above it; keep both.

## Next

1. Print one: a 40 mm cube, 8 mm gyroid, 20 %, in PLA. Nothing here has met a printer yet.
2. The stiffness of each cell at each density from the published tables, so SIMULATION can treat a lattice as a softer solid.
