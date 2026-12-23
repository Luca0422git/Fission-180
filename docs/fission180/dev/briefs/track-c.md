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
- **Skin**: a solid wall behind All Faces, With Open Faces (all but the picked ones: the lattice reaches those and is open
  there, so powder and resin run out), or None (the lattice is cut off by the body's faces). Fusion does a wall with an
  Offset region. A body with a closed hollow (Shell with no face picked) can have the hollow filled.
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
4. Where there is no skin the empty space goes out through the faces (`lattice_cut_core.py`). Each cube of the grid that a
   face goes through is taken as six tetrahedra, on which the formula is linear: so the body's triangles, cut into pieces
   along them, are cut by the lattice in straight lines, and the lattice's surface meets them in the same lines. Edges stay
   sharp and every point is exactly on both. The cubes inside go on with marching cubes, joined without a gap. (The
   exact mesh boolean of MESH > Combine is not used: on some hundred thousand triangles it needs gigabytes.)
5. The edges shorter than 1/300 of a grid step that such cuts leave are taken away again where nothing turns over or
   comes to cross; if two points would still fall together in a file, the whole is done again with the grid moved a little.
6. A closed hollow (Shell with no face picked) is filled the same way: the hollow's own surface takes the place of the
   body's faces in point 4, and the wall Shell made stays untouched.
7. While the dialog is open the lattice alone is shown, on a coarse grid, inside the see-through body. Of a big one
   (more than 400,000 triangles) only a slice through the middle, one cell thick, so that it stays quick.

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
- 3MF and STL read by another reader, same volume and size; wall and strut thickness measured in sections. The dialog
  and the AI connector say how thick the walls or struts came out, and when that is thinner than a 0.4 mm nozzle's line.
- The step: undo, save and reopen, suppress, the body changed, its component moved, inches, two bodies.

# Second round (branch `track/c2-lattices`): a blend at the skin, drain holes

## What a person does

- **Blend Distance** (Fusion's word), a row under Skin Thickness: the radius in mm with which walls and struts run into the
  skin, or into the wall of the hollow they fill. 0: a sharp corner, the same mesh as before. Not there with Skin: None.
- **Drain Holes**, a tick: Hole Diameter (3 mm) and, if wanted, Drain Faces. Each separate empty space gets one hole: on
  the picked faces, nearest to where they were clicked, else from below into its lowest places (of these the one nearest to
  the middle of the part). The dialog says how many
  empty spaces there are and how many stay closed, and why. Not there with Skin: None.
- The AI tool `lattice`: `blend`, and `drain` {diameter, faces, at}.

## How it works inside

- Blend: a ball of the asked radius rolled along the corner. The empty space was "deeper than the skin AND outside the
  lattice", the smaller of two distances. Within the radius of both it is now the distance from the ball's middle, worked
  out with the angle at which the two surfaces meet (their slopes on the grid), so the radius is right in slanted corners
  too. In corners sharper than about 37 degrees the radius gets smaller than asked, or thin gaps would be filled up.
- What the blend fills counts as filled: the walls get thinner until the solidity is the asked one. If the blend
  alone takes most of it, the step refuses and says so.
- Drain holes: made on the finished mesh, by the exact mesh boolean of MESH > Combine, on the few hundred triangles round
  the hole only. The rest of the mesh stays as it is, so it works the same for a skin all round, open faces and a hollow.
- How many empty spaces there are: the separate inner surfaces of the finished mesh. Pockets of less than a fiftieth of a
  cell are filled in, with a blend (which closes narrow ways into corners) less than a tenth.

## Proof

- Radius measured on the mesh; volume against a ball rolled through small cubes by other code;
  closed, nothing crossing; random bodies; blend 0 gives the meshes of the first round bit for bit.
- Drain: the finished mesh turned into small cubes and flooded from outside, by code that knows nothing of the holes: all
  empty cubes are reached. All seven cells, several bodies, the hollow fill.
