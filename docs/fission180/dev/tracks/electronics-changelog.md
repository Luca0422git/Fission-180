# Electronics: words for the changelog

For the release that takes `next/electronics` in. Its version number is not decided here, so `CHANGELOG.md` is unchanged.

**Electronics: draw a circuit, see whether it works, lay out its board, and build the box round it, all in one design.**

### Try this first

- Workspace button > **ELECTRONICS** > **New Electronics Design**. Press `A`, type `led`, place it; add a resistor and a connector; `R` joins their pins.
- **Simulate** says in a sentence whether it works: "D1 blinks: 1.4 times a second", or which part gets too much.
- `Ctrl+2` opens the board: **Autorouter** lays the traces, **Push to 3D PCB** makes the board a part of your design.
- **Create Enclosure from Board** makes a box with a lid. Move a connector and its opening moves too.

### Added

- **Schematic:** parts, wires, named wires, supplies, buses, several sheets, and a check that says in words what is wrong.
- **Simulation:** at rest, over time and by frequency, with a verdict in words and warnings for too much current, voltage or heat.
- **Board:** 2 and 4 layers, an outline from a sketch, traces that go round others or push them aside, pairs, ground areas, a check that
  runs while you draw, and an autorouter.
- **Board and box in 3D**, linked both ways with the flat drawing. The board shows its traces and names, also in Render.
- **Files for a board maker:** Gerber, drill, parts list, placing list and a drawing. It looks for mistakes that would make a dead board first.
- **My Library:** one place for your own electronic and mechanical parts: STEP files, zips from part websites, KiCad and EAGLE libraries.
- **KiCad** designs open and save (versions 5 to 10 read, 9 and 10 written), **EAGLE** designs open. What is not understood is kept and told.
- **AI:** Claude and other AI apps can do all of it too.

### Fixed

- **Paste New** of a component followed a hidden second set of parameters instead of Change Parameters. (Copies made before stay as they are.)
- Editing an extrude in a pasted component changed the sketch and the bodies of the original.
- An Undo in Manufacture, Render, View or a drawing, or with the timeline hidden, left the design half tidied: opened again, it counted as changed.
