# Track C checked: lattices, as a hostile user would try them

**Third round (2026-12-23, evening): Blend Distance and Drain Holes, checked with cases of my own. All of it is finished.**
- Checked: 125 lattices (ball, torus, cone, tilted cylinder, bent pipe, blade, text plate, hollow bodies, 3 mm to 200 mm). In 41 of them every
  triangle was checked: all closed, nothing crosses. In the other 84 the closed spaces, the walls and the skin beside each hole were measured.
- Drained: the closed spaces counted in the finished mesh are always as many as the text says. No hole broke out at its side.
- Blend: 1.5 mm asked on 2 mm struts; the median radius is within 0.02 mm of the formula, 0.08 at the very foot of the round. A blend too big is refused.
- Also held: undo, save/reopen, an older file, suppress, longer body, copies, 3MF/STL, the AI tool, the dialog. 100 x 100 x 60 mm: 11 to 50 s, Esc works.
- Repaired: a part turned in an assembly got its drain holes in another face at the next change. They stay now, until the box is unticked and ticked.
- Repaired: a moved part could get a hole 6 mm beside the old one, by rounding alone. It is the same part now, triangle for triangle.
- Repaired: in crowded plates of the 2.5D X-Cell, 37 of 80 holes left walls thinner than asked, down to nothing, and the skin 0.63 of 1.2 mm. Now
  every hole keeps both (80 x 60 x 12 mm, 283 pipes: 247 holes), or is not made, and the dialog says how many. It goes straight in through the skin.
- Repaired: one hole that could not be cut cleanly made the whole lattice fail. That hole is left out and counted now.
- Decided: a wide hole in a gyroid may still cut into the wall between its two spaces (both are drained); the dialog says so. Else such parts got none.
- Changed on purpose: one check of track C expected the holes to move when a part is turned over; it asks for them again now.
- Left: thin parts have many small closed spaces with no room for a hole (blade 22 of 24, pipe 23 of 27 stay shut). The text says so.
- Left: 190 to 250 drain holes in one plate take 50 to 90 s. Nothing printed. The whole test set was not run. Green on the last
  repair: all lattice and copy checks, 52 unit tests, `lattice_dialog` with 121.

Branch `track/c-check` (on top of `track/c-lattices`), 2026-12-23. What the lattice is: [c.md](c.md).

**In one line:** the lattices are sound now, but the first version had one fault that would have ruined prints: on plates with
holes the closed skin was far too thin, or had the lattice sticking out of it. Take this branch in together with track C.

## What was wrong and is right now, worst first

1. **The skin was too thin or pierced on big flat faces with a hole in them.** A plate of 120 x 90 x 12 mm with a 36 mm hole, skin 1.2 mm
   asked: 0.25 mm left at the thinnest spot. Skin 0.5: broken through. On 400 x 300 mm the lattice stood 0.17 mm out of the face and
   triangles crossed. Not a word was said. Now: at least 1.13 of 1.2 and 0.45 of 0.5, measured with the formulas of the planes and the hole.
2. **It could use up all the memory without a word**, which ends the program and loses the work. A 10 mm rod, 600 mm long and standing
   askew, asked for about 100 GB although it has few triangles. Now refused at once, in the dialog and to Claude, above about 6 GB.
3. **A lattice that could no longer be made became a solid block in the exported file, silently.** Example: the body is made too thin
   later. Only a yellow mark in the timeline told of it. Now the message after an export, 3D Print through Claude and Claude's own answers say it.
4. **Esc while the lattice was worked out again after a change of an earlier step** said "the body is as it was", but it had become solid. The
   words are right now, and say how to get the lattice back.
5. **A linked copy (Ctrl+C, Ctrl+V) of a component was empty where the original had a lattice** or another mesh body. Second round: it has them now,
   at its own place and turn, in patterns, mirrors and nested components too. It shows, exports, 3D prints and weighs them and follows every
   change, undo, configuration, save and reopen. What you do to a copy is done to the original (places and volumes by hand: `mesh_copies_check`, 32 checks).
6. **The red refusal in the dialog stood under the visible part**: OK seemed to do nothing. It now stands where the note was.
7. The triangle count told before OK could be half of the truth or less. Second round: within a factor of 1.5 for all 119 measured lattices of more
   than 15,000 triangles. The time is within 2 for 48 of 55, at worst 3: how often it must be worked through is not known before. Claude's `estimate` did not say that a size would be refused.
8. Round and slanted bodies without a skin were slow: a hollow ball 35 s, now 11, the same triangles. A body of two lumps is told as two.
9. A second lattice on the same body was refused in words that did not help. They now name the lattice that is there.

## What was tried and held

- **The five minutes of c.md**, all clicks, every text read: they work as written.
- **Parts:** bracket with holes and fillets, thin blade, hollow ball, text plate, bent pipe, a 0.4 mm slot, an imported STEP part, two bodies,
  a rounded cube of 3 mm, a plate and a frame of 400 mm, a moved and turned component, inches. All seven cells at 3 and 14 mm and 5 and 85 %,
  graded along Z and from the skin, both ways. About 110 lattices, up to 7.9 million triangles.
- **Meshes** read by another program (trimesh, manifold3d, MeshLab): closed, each edge on two triangles, one 3MF object in millimetres. Crossing
  triangles: only in fault 1. One 7.9 million triangle mesh was made but not read back.
- **Filling:** within 1 % of the asked where there is no skin. With a skin mostly within 2 %, worst 6.8 for 5 % (a 12 mm part, by hand).
- **Walls:** measured 0.53 to 0.55 mm where 0.58 was said, 0.34 where 0.37: a few hundredths thinner. Under 0.4 mm it warns.
- **A real slicer:** PrusaSlicer 2.7.2 calls all five files it was given sound. It sliced the bracket: 17.2 cm3 of filament, the mesh has 16.8.
- **Afterwards:** a changed body, a suppressed fillet, undo and redo, suppress, save and reopen, configurations with another solidity,
  export with and without the lattice, 3D Print. 20 million triangles and more: refused before it starts.

## Still wrong

- **Slow when a wall of the lattice runs exactly along a thin slanted body without a skin** (a 120 mm rod with 2.5D X-Cell: over a minute). Rare;
  Esc stops it. Left to `track/c2-lattices` (`_box_pairs`).
- Each linked copy keeps its own triangles: ten copies of a lattice of 5 million triangles make ten times the file and the memory.
- Components linked from another design file (Insert) do not bring mesh bodies: not looked into.
- Not tried: a real print, Windows, a headset.

## Decided without asking

- 6 GB is the limit for memory: a little more than 12 million triangles take. A computer with 8 GB may still get slow near it.
- A failed lattice still leaves the solid body in the design, as other failed mesh steps do; it is only said now.

## Tests

New: `Skin` and `TooMuch` in `test_lattice_core`, the case `told` in `lattice_check`. Green here: all 119 lattice checks, 32 of linked copies, `lattice_dialog`
(103), `export_report` (62), five scenarios that copy components, the unit tests of lattice, mesh and export report. The whole test set was not run. For whoever joins the
branches: `samples()` in `lattice_core.py` must be the one from here, also under track C's second version.

Look at it: a box of 120 x 90 x 12 with a 36 mm hole, Volumetric Lattice, Skin 0.5, OK, then Section Analysis: the skin is whole.
