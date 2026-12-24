<!-- A copy of docs/fission180/lattices.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Lattices: light parts for 3D printing

SOLID > MODIFY > **Volumetric Lattice** fills a body with a pattern of thin walls or struts, inside a solid skin. The
outside stays exactly as it is; the part gets lighter. The result is one watertight mesh body for UTILITIES > 3D Print, or
File > Export as 3MF or STL.

## Make one

1. Finish the solid first: Fillet, Shell and Hole do not work on a lattice. (You can still change the solid later: the
   lattice follows.)
2. MODIFY > Volumetric Lattice, click the body. It turns to glass and shows the lattice inside.
3. **Cell Shape**: Gyroid is a good first choice. It is strong every way and prints without supports.
4. **Cell Size** and **Solidity (%)**: how big one repeat of the pattern is, and how much of the inside is filled. The grey
   text says how thick the walls come out, and warns when a printer cannot make them.
5. OK. A big part takes a while; Esc stops it.

Double-click the step in the timeline to change it.

## The skin

**Skin** says which faces keep a solid wall round the lattice: all of them, all but the ones you click (With Open
Faces), or None. **Skin Thickness** is how thick it is. When the body has a closed hollow (Shell with no face picked), the row
**Fill** offers to fill just that; the wall Shell made is then the skin.

## Blend Distance: no sharp corner at the skin

Where a thin wall meets the skin in a sharp corner, a part cracks first. **Blend Distance** rounds that corner, as a
fillet does: type the radius, for example `1 mm`. 0 leaves it sharp.

- Up to about an eighth of the cell size it comes out as typed: 1 mm for a cell of 8 mm.
- The Solidity stays as you typed it. The rounding uses some of the material, so the walls in the middle get a little
  thinner. If you typed a wall thickness instead, that stays, and the part gets a little heavier.
- Asked for too much, it says so and makes nothing.
- The round needs finer triangles: up to four times as many, so OK takes longer. Try it at the end.

## Drain Holes: let resin and powder out

A skin that is closed all round keeps liquid resin or loose powder inside. (With filament there is nothing to let out.) The
dialog counts the empty spaces that are closed. A gyroid has **two** that never meet, one on each side of its wall; struts
have one; the 2.5D X-Cell has a separate pipe for every opening.

Tick **Drain Holes** and each of them gets one:

- **Hole Diameter**: 3 mm to start with. Bigger holes drain better. A hole goes straight in through the skin, and is not made where
  it would leave the skin, or the wall to the next pipe, thinner than asked.
- **Drain Faces**: nothing picked, the holes go into the lowest places, from below, as the part stands when you tick the box. Or click the faces they may go through;
  they come as near as they can to where you clicked.
- The text says how many holes there are, and how many empty spaces stay closed and why: "there is no room for a hole of that
  size that leaves the walls and the skin beside it whole" (try a smaller one), or "no straight way leads in from the picked faces" (pick others).

One hole for each space lets resin out slowly, because air has to come in through the same hole. Turn the part while it
drains, or leave a whole face open (Skin: With Open Faces).

## How far does it bend?

SIMULATION > a **Static Stress** study takes a body with a lattice: hold and load the faces of the solid you made it in. The
skin is solid, the inside as soft and as light as the lattice. How far it moves is right to about 15 %. Whether the thin
walls themselves hold is **not** worked out: they are grey in the results. Print a piece and break it.

Some lattices cannot be in a study, and it says why. What helps most often: a skin on all faces, smaller cells (the body
should be a few cells thick; 2 for Cross, 3 for X-Cell), a smaller Blend Distance, or Gyroid as the shape.

## With Claude connected

"Fill this handle with a gyroid of 25 %, round it into the skin with 1 mm and add 3 mm drain holes in the back."
