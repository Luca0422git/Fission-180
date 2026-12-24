# Beyond Fusion: what works, what does not, what is next (0.1.0-beta.6.0)

For Luca. Written on the night of 23 December 2026, while the release was being built. One report for each track lies beside this file, with the measurements.

## What works now

| | What you can do | Checked by |
|---|---|---|
| **Changes you can trust** ([a](a.md), [a-check](a-check.md)) | Change an early step a lot: rounds, sizes, joints, milling paths, colours and selection sets stay on their faces and edges. What is really gone says so. | 27 hard parts with 349 big edits, each compared with the same part built fresh; and 29 everyday designs with 193 edits, each with Undo and Redo |
| **Sculpting** ([b2](b2-sculpt.md)) | Create Form: box, plane, cylinder, ball and more, pull it into shape, brushes, creases, bridge, symmetry, wrap a scan. Finish makes a real solid that takes holes, fillets and a shell. | 250 forms changed at random: 190 became sound solids of the right volume, 60 went through themselves and said so, none was wrong; a second helper that tried to break it |
| **Lattices** ([c](c.md), [c-check](c-check.md)) | SOLID > MODIFY > Volumetric Lattice: seven cells, thicker toward a face, a closed skin, rounded joints, holes that let resin and powder out. STL and 3MF. | 221 random bodies: 7 refused in words, the others closed; walls and holes measured on the finished mesh |
| **Configurations** ([d2](d2-configurations.md)) | One design, many sizes: numbers, switched off steps, materials, joints, holes, threads, text. Excel and CSV both ways. Check All builds every row. | LibreOffice; a second helper that tried to break it |
| **Simulation** ([e2](e2-simulation.md)) | How it shakes, when it buckles, how hot it gets, what the heat does to it, heating up over time, what breaks first. Printed plastic counts as printed plastic. | 31 published benchmarks and textbook formulas |
| **Render** ([f2](f2-render.md)) | Pictures like photos, in the view or as a file, lamps, surroundings, blur, a turning video. | light, shadows and blur worked out by formula |
| **Code** ([g2](g2-code.md)) | A part made by a short program that stays in the timeline and follows the design. Reads OpenSCAD files. | OpenSCAD's own examples |
| **Together** ([together](together.md)) | Solve every size of a table and compare them, a picture of every size, a lattice in a strength study. | 82 lattice blocks worked out wall by wall: every number within 15 %. What cannot be worked out that well is refused, with the reason |

All of it can be used by Claude and other AI apps too, can be undone, and survives save and reopen.

**Your old designs are safe:** 395 designs made in the real 0.1.0-beta.5.0 open the same in the new version ([upgrade](upgrade.md)).

## Pictures

All made by the program itself, during its own tests.

| | |
|---|---|
| ![A rounded block in Edit Form, a point picked, with the arrows to pull it](pictures/form-edit.jpg) | ![A chair shell: a sculpted sheet made 4 mm thick, with a rounded rim and a hole for the hand](pictures/form-solid.jpg) |
| **Edit Form:** pull a point, the whole shape follows | A finished form is an ordinary solid: here with a thickness, a fillet and a hole cut in it |
| ![A hollow block, its inside filled with a gyroid](pictures/lattice.jpg) | ![A chrome knob on a wooden board](pictures/render.jpg) |
| **Volumetric Lattice:** a gyroid in the hollow of a shelled block | **Render:** chrome and wood |
| ![A plate with a honeycomb of holes beside the short program that makes it](pictures/code.jpg) | ![The configuration table with two sizes of a bracket](pictures/configurations.jpg) |
| **Code:** a honeycomb plate from a short program | **Configurations:** two sizes in one table |
| ![A beam that buckles, coloured by how far it moves](pictures/buckling.jpg) | ![A bar hot at one end and cooler at the other](pictures/thermal.jpg) |
| **Structural Buckling:** this beam folds at half its load, and is told so in red | **Thermal:** 120 degrees at one end, 76 at the other |

## What does not work, or not fully

- **Nobody has tried it by hand yet** on Windows, with a real headset, with a graphics card, with real Excel, or with a 3D printer.
  All of that was checked by programs, on Linux and on GitHub's Windows computers.
- **A lattice is a mesh, not a solid** (in Fusion too): do holes, fillets and shells first. Its walls' own strength is not worked out.
- **Lattice cells do not bend with the part,** and you cannot draw a cell of your own.
- **Forms are made with the mouse only,** not in the headset. Wrap Mesh rounds sharp corners off.
- **Render uses the processor,** not the graphics card, and shows the ordinary view while you turn it.
- **OpenSCAD:** hull, minkowski and a few others are listed as not known, never guessed.
- **Bolts in the heat studies** carry no heat between two plates.
- **The gloss on a finished form looks a little jagged** on the screen. The solid itself is smooth; only its drawing is coarse.
- **One crash without a known cause.** On 23 December FreeCAD stopped once in a test that changes the parameters of a configured
  design, in a version of that afternoon. It did not come back in 48 more runs, nor under a program that watches every memory access.
- **An Extrude turned to its other side** mirrors the sketches on its end. It says so.

## One thing I left out on purpose

**Greyed buttons in the Dark and Light looks** are hard to tell from the live ones. A repair lies ready
([all-window-dark-light.patch](all-window-dark-light.patch)), but you said on 20 November that Dark and Light must not change. If you want it, just say so.

## What is next, in this order

1. Your own hands on it: the "Try this first" list in the changelog.
2. Print one lattice: a 40 mm cube, 8 mm gyroid, 20 %, in PLA.
3. The Partdown importer (branch `track/partdown`).
4. The last gaps against Fusion: [remaining-gaps.md](../remaining-gaps.md).
5. Lattice cells that follow the shape of the part; brushes in the headset; rendering on the graphics card.
