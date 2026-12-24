<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section (Beta 7)

(Everything up to 0.1.0-beta.6.0.2, 2026-12-24, is in `CHANGELOG.md`. What is merged after that goes here, in plain words;
at the release it moves to the top of `CHANGELOG.md`. Merged so far: `next/simulation`, `next/electronics`. Still to
come, Beta 7 waits for both: `track/partdown`, `next/generative`.)

### Try this first

- **Electronics.** Workspace button > **ELECTRONICS** > **New Electronics Design**. Press `A`, type `led`, place it; add a resistor and a
  connector; `R` joins their pins. **Simulate** says in a sentence whether it works. `Ctrl+2` opens the board: **Autorouter** lays the
  traces, **Push to 3D PCB** makes the board a part of your design, and **Create Enclosure from Board** makes a box with a lid.
- **Drops and snap fits.** SIMULATION > New Simulation Study > **Event Simulation**, then LOADS > **Drop Test** and a height; or
  **Quasi-Static Event Simulation** for a snap fit that goes in and out. Start with a coarse mesh: they can take many minutes.

### Added

- **Four new simulation studies.** **Nonlinear Static Stress**: large bending, yielding, rubber and contact. **Quasi-Static Event
  Simulation**: snap fits, and parts that push, slide and turn slowly. **Event Simulation**: drops and impacts, with a Drop Test.
  **Injection Molding**: a quick estimate of whether a part fills, where it ends and roughly what pressure it takes. All work with
  Claude, undo and save. Guide: [docs/fission180/nonlinear.md](docs/fission180/nonlinear.md).
- **Schematic:** parts, wires, named wires, supplies, buses, several sheets, and a check that says in words what is wrong.
- **Circuit simulation:** at rest, over time and by frequency, with a verdict in words and warnings for too much current, voltage or heat.
- **Board:** 2 and 4 layers, an outline from a sketch, traces that go round others or push them aside, pairs, ground areas, a check that
  runs while you draw, and an autorouter.
- **Board and box in 3D**, linked both ways with the flat drawing. The board shows its traces and names, also in Render.
- **Files for a board maker:** Gerber, drill, parts list, placing list and a drawing. It looks for mistakes that would make a dead board first.
- **My Library:** one place for your own electronic and mechanical parts: STEP files, zips from part websites, KiCad and EAGLE libraries.
- **KiCad** designs open and save (versions 5 to 10 read, 9 and 10 written), **EAGLE** designs open. What is not understood is kept and told.
- **AI:** Claude and other AI apps can do all of Electronics too.

### Fixed

- **"Damaged design" about a design that is fine.** It could appear while a new design was saved for the first time to a network
  drive (a NAS, for example), mostly when an AI app made and saved it in one go, or when you saved a design right after opening it
  in a folder that does not allow files to be renamed. The file was good, but the next Save could ask for a new name. A file that
  really is damaged is still said, and never saved over.
- **FreeCAD could crash** when the gap to a stretched ball or an egg shape was measured while it was on the screen.
- **Static Stress with three or more touching parts** and different contact types could show no force on a part that carries one.
- Some old study results still looked up to date, and the word that two parts touch only along a line could disappear.
- **Paste New** of a component followed a hidden second set of parameters instead of Change Parameters. (Copies made before stay as they are.)
- Editing an extrude in a pasted component changed the sketch and the bodies of the original.
- An Undo in Manufacture, Render, View or a drawing, or with the timeline hidden, left the design half tidied: opened again, it counted as changed.
