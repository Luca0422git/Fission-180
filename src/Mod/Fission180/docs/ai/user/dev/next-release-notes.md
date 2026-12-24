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

### Added

- **Shape Optimization** (SIMULATION > New Simulation Study): say what pushes on a part, which areas must stay, how much weight may be left
  or how strong it must be, whether it is symmetric, and how you make it (any way, 3D print, milling, cutting). Fission 180 takes away what does
  not carry and makes a smooth, closed body you can print or go on working with.
- **Generative Design** (a workspace of its own): choose the bodies a part must keep and the ones it must stay clear of, the loads and the ways
  of making. You get several parts side by side with their weight and strength; the one you choose becomes a solid body, and often also a
  form you can push and pull.
- **Electronics Cooling** (SIMULATION > New Simulation Study): how hot chips, batteries and boards in a case get, with fans, vents and air that
  rises by itself; how the air flows, and what gets too hot.
- Every optimized part is checked again with an ordinary Static Stress study. Green: strong enough. Amber, "Close to the limit": the check
  cannot say for sure. Red: too weak. All three work through Claude (AI) too, with Undo, and are saved in the design.

Good to know:

- Light parts often end up "Close to the limit". Allow 5 to 10 % more weight, or round the corner that the program names.
- A search takes from 20 minutes to some hours, on your computer only. You can go on working.
- Not every part gets an editable form. The solid body is always there.
- These are calculations; no real part was broken and no real case measured to prove them. For anything that people rely on, test a real part.
- They are not on the phone and the headset, like the rest of Simulation.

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
