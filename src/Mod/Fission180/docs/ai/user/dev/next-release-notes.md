<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section (Beta 7)

(Everything up to 0.1.0-beta.6.0.2, 2026-12-24, is in `CHANGELOG.md`. What is merged after that goes here, in plain words;
at the release it moves to the top of `CHANGELOG.md`. Merged: `next/simulation`, `next/electronics`, `next/generative`,
`track/partdown`.)

### Try this first

- **Electronics.** Workspace button > **ELECTRONICS** > **New Electronics Design**. Press `A`, type `led`, place it; add a resistor and a
  connector; `R` joins their pins. **Simulate** says in a sentence whether it works. `Ctrl+2` opens the board: **Autorouter** lays the
  traces, **Push to 3D PCB** makes the board a part of your design, and **Create Enclosure from Board** makes a box with a lid.
- **Drops and snap fits.** SIMULATION > New Simulation Study > **Event Simulation**, then LOADS > **Drop Test** and a height; or
  **Quasi-Static Event Simulation** for a snap fit that goes in and out. Start with a coarse mesh: they can take many minutes.

- **Designs that Claude makes as text ("3D Builds", Partdown files).** Drop the folder or the `.zip` on the window. It comes in as a
  real design: a component for each part, sketches, a timeline you can edit, your parameters, joints and colours. When Claude has
  changed the files, right-click the design in the browser > **Update from Partdown**: it shows what will change first, and keeps
  what you changed by hand.

### Added

- **Import Partdown:** File > Open, INSERT > Insert STEP, the Data Panel or a drop on the window; Claude can do it straight from a
  chat. STEP, SVG and DXF files that the design uses come in with it. What cannot be converted is listed with file, line and reason, and the other parts still come in. With a STEP file in the
  same folder or zip, a part that cannot be built has its finished shape from there, without a timeline. One Undo takes it all out.
- **Threads of your own:** CREATE > Thread > Thread Type **Custom**: any pitch, and if you like the groove's depth, angle and root
  (a jar's lid, a coarse printed thread).
- **Pattern on Path** has the Distance Type **Path Points**: a copy at every point of the path.
- **Emboss** goes further round a cylinder than before.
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

- **Fillet** left a slit or failed where a round starts on its own seam (a round along a closed edge of curves).
- **Offset Face** can be kept inside a sketch's outline: only that patch of a face moves, its walls straight up from the outline.
- **Extrude** of areas whose lines lie on each other, that only touch, or with a line that ends inside: the solid has no fault in it
  any more, and no area gets lost.
- **A design made by an AI app without the window** opened with every used sketch lying over the parts, and formulas on named
  sketch dimensions were lost when it was opened without the window.
- **A design made by an AI app without the window** also opened with every hidden shape switched on. What was hidden stays hidden now.
- Changing the colour or material of many parts at once worked every step out a second time.
- **AI apps without the window:** changing one parameter worked out every step that uses any parameter. Now only the steps it
  reaches (a large design: 5 seconds in place of 2 minutes), as in the window.
- **Pipe** along a ring that is not flat gave a broken solid. **Volumes** of smooth parts with many faces were a few percent off.
- **Moving faces** could move one of them twice, and refused the sides of a tapered extrude as "not flat". Sketches with hundreds of lines (a gear) are many times faster to extrude and change.
- After **Cancel** on a command that had deleted a step, the step was back but no longer followed its parameters.
- Some large designs opened with a red step although nothing was wrong with it.
- Letters whose outlines lie over each other (ę in some bold fonts) had a gap in them.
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
