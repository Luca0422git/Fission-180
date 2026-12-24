<!-- A copy of docs/fission180/dev/next-release-notes.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Draft of the next release's CHANGELOG section

(Everything up to 0.1.0-beta.6.0.2, 2026-12-24, is in `CHANGELOG.md`. What is merged after that goes here, one line
each, in plain words; at the release it moves to the top of `CHANGELOG.md`.)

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
