# Beyond Fusion: what works, what does not, what is next (0.1.0-beta.6.0)

For Luca. Written 2026-12-23, while the release was being finished. One report for each track lies beside this file, with the measurements.

## What works now

| | What you can do | Checked by |
|---|---|---|
| **Changes you can trust** ([a](a.md), [a-check](a-check.md)) | Change an early step a lot: rounds, sizes, joints, milling paths, colours and selection sets stay on their faces and edges. What is really gone says so. | 29 everyday designs, 193 big edits, each with Undo and Redo: no silent mistake left |
| **Sculpting** ([b2](b2-sculpt.md)) | Create Form: box, plane, cylinder, ball and more, pull it into shape, brushes, creases, bridge, symmetry, wrap a scan. Finish makes a real solid that takes holes, fillets and a shell. | 250 forms changed at random, measured against the smooth surface; a second helper that tried to break it |
| **Lattices** ([c](c.md), [c-check](c-check.md)) | SOLID > MODIFY > Volumetric Lattice: seven cells, thicker toward a face, a closed skin, rounded joints, holes that let resin and powder out. STL and 3MF. | 221 random bodies; walls and holes measured on the finished mesh |
| **Configurations** ([d2](d2-configurations.md)) | One design, many sizes: numbers, switched off steps, materials, joints, holes, threads, text. Excel and CSV both ways. Check All builds every row. | LibreOffice; a second helper that tried to break it |
| **Simulation** ([e2](e2-simulation.md)) | How it shakes, when it buckles, how hot it gets, what the heat does to it, heating up over time, what breaks first. Printed plastic counts as printed plastic. | 31 published benchmarks and textbook formulas |
| **Render** ([f2](f2-render.md)) | Pictures like photos, in the view or as a file, lamps, surroundings, blur, a turning video. | light, shadows and blur worked out by formula |
| **Code** ([g2](g2-code.md)) | A part made by a short program that stays in the timeline and follows the design. Reads OpenSCAD files. | OpenSCAD's own examples |
| **Together** ([together](together.md)) | Solve every size of a table and compare them, a picture of every size, a lattice in a strength study. | 27 lattice blocks worked out wall by wall: right to about 15 % |

All of it can be used by Claude and other AI apps too, can be undone, and survives save and reopen.

## What does not work, or not fully

- **Nobody has tried it by hand yet** on Windows, with a real headset, with a graphics card, with real Excel, or with a 3D printer.
  All of that was checked by programs, on Linux and on GitHub's Windows computers.
- **A lattice is a mesh, not a solid** (in Fusion too): do holes, fillets and shells first. Its walls' own strength is not worked out.
- **Lattice cells do not bend with the part,** and you cannot draw a cell of your own.
- **Forms are made with the mouse only,** not in the headset. Wrap Mesh rounds sharp corners off.
- **Render uses the processor,** not the graphics card, and shows the ordinary view while you turn it.
- **OpenSCAD:** hull, minkowski and a few others are listed as not known, never guessed.
- **Bolts in the heat studies** carry no heat between two plates.
- **An Extrude turned to its other side** mirrors the sketches on its end. It says so.

## What is next, in this order

1. Your own hands on it: the "Try this first" list in the changelog.
2. Print one lattice: a 40 mm cube, 8 mm gyroid, 20 %, in PLA.
3. The Partdown importer (branch `track/partdown`).
4. The last gaps against Fusion: [remaining-gaps.md](../remaining-gaps.md).
5. Lattice cells that follow the shape of the part; brushes in the headset; rendering on the graphics card.
