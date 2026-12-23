# Track C: lattices (implicit modeling), the short spec

Outline: `docs/fission180/feature-outline.md` 7.24. Rules: `docs/fission180/dev/briefs/tracks.md`.

## What a person does

SOLID > MODIFY > **Volumetric Lattice** (Fusion's name and place). Click a solid body (or a closed mesh body), choose
a cell shape, its size, how solid it is, how thick the outer skin is; a quick preview shows it; OK. The body is then a
mesh body with the lattice inside: one step in the timeline, a double click edits it, and it is worked out again when the
body changes. 3D Print and Export write it as 3MF or STL. The AI connector has the same as `lattice`.

## What they get

One watertight mesh for printing. It is a mesh, not a solid: the MESH tools, Export and 3D Print go on from it, Fillet,
Extrude and drawings of its edges do not (the dialog says so). The solid is used up (hidden), as Tessellate does it.

- **Cell Shape** (Fusion's: Gyroid, Schwarz P, Schwarz D, Cross, X-Cell, 2.5D X-Cell): these six, and Octet as our own.
- **Cell Size**: one number, or one for X, Y and Z (Fusion: Uniform / Non Uniform). Position and turn of the cells.
- **Solidity** in percent (Fusion's word), or, our own, the wall / strut thickness. Uniform, or graded: along a direction,
  by the distance from the skin, between two faces.
- **Skin**: how thick the solid wall round the lattice is (Fusion does it with an Offset region); 0: no skin, the lattice
  is cut off at the body's faces. A body with a closed hollow (Shell with no face picked) can have the hollow filled.
- **Refinement**: Low, Medium, High: how fine the triangles are.

Fusion's help pages could only be read as search results (the site is blocked here). Known from them: the place, the six
shapes, Uniform / Non Uniform, solidity in percent, the Offset region with a Blend Distance, one body per lattice, and
"Create Mesh" for use outside Fusion's additive setups. **Guesses**: that Fusion's Gyroid is walls (not one side
filled), that Cross is three struts along the axes and X-Cell the four diagonals, and all defaults (ours: Gyroid, 6 mm,
30 %, skin 1.2 mm).

## How it works inside

`fission180/lattice_core.py` (numpy alone: so also on the Quest), `lattice.py` (the step), `lattice_ui.py` (the dialog).

1. The body's own triangles are the outer skin and stay **exactly as they are**: sharp edges stay sharp.
2. The empty space inside is a formula: "deeper inside than the skin is thick" and "not lattice". Its surface is taken on a
   regular grid of points (marching cubes, table of our own), turned inside out and put into the skin. It lies wholly inside,
   so both together are one watertight mesh without any mesh boolean. A wall cell has two empty spaces, one on each side of
   the wall, each taken by itself: so a wall thinner than the grid is still there.
3. Solidity: the level of the formula for a percentage is measured on the cell itself, at the grid used.
4. Without a skin the empty space goes out through the faces: there the body is cut with the program's exact mesh
   boolean (`mesh_boolean_core`), so its edges stay sharp there too. If that is too slow for real parts, it says so.

No new library.

## Order

Thin: gyroid, one wall thickness, one cell size, a box and a curved body, ribbon and AI to a 3MF and an STL read back.
Then solidity in percent and graded, the other cells, no skin, hollow bodies, preview, speed and Esc, drain holes.

## Left out

A lattice as a B-rep solid; cells drawn by the person; lattices that follow the shape of the body (conformal); different
cell shapes in one body; a stress analysis of the lattice. A second lattice in the same body (as in Fusion: one).

## Proof

- Closed, each edge on two triangles, one direction; no crossing triangles, looked for by code that is not the lattice's.
- Volume against formulas from outside: a wall of thickness w on a minimal surface fills S w/a - (4 pi/3)(-chi/8) (w/a)^3
  of the cell (S: 3.0915 gyroid, 2.3451 Schwarz P, 3.8377 diamond; chi: -8, -4, -16); the cubic strut cell by hand
  (Steinmetz: 3 pi r^2 a - 8 sqrt(2) r^3).
- 3MF and STL read by another reader, same volume and size; wall and strut thickness measured in sections.
- The step: undo, save and reopen, suppress, the body changed, its component moved, inches, two bodies.
