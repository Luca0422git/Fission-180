# Track D checked: configurations

Branch `track/d-check` (on top of `track/d-configurations`), 2026-12-23. For Luca. How the table works: `d.md`.

**In one line:** the table itself was good; what hangs on it was not. Eight faults gave a wrong part or a wrong file
without a word. They are repaired, and a new test builds random designs and compares every row with the same design made new.
## Wrong before, right now (worst first)

1. **STEP files put moved components in the wrong place.** Every part of an assembly stood at its own origin: an arm on
   a 20 mm post lay on the ground. In Export Configurations, Export Everything and the AI's export of chosen bodies
   (File > Export was right). **Not only this branch: `develop` has it too.** Proof: the file read back, 0 before, 20 mm now.
2. **Bodies stayed when the step that made them was off.** With a Split Body, a Mirror, a Pattern, a Move/Copy of a body or an Extrude
   of two parts suppressed (in a row, or by hand in the timeline) the copies stayed, whole: seen, exported and weighed.
   Now they go and come back with the step, in the browser too.
3. **Jointed parts stayed behind in files, inserts and drawings of another row.** Post 28 mm high, arm still at 20 mm.
4. **A position of 0 in one row turned the others round.** After that row the first one stood from 60 to 180 mm instead of
   from -60 to 60. Each column remembers its side now, and "-60 mm", which the cell showed, may be typed again.
5. **A hole drilled in a boss stayed on without the boss** and failed; now it goes off with it and comes back.
6. **A boss at the old height.** After a step that failed, sketches on later faces were not computed again: the boss stood
   3 mm deep in a plate that had grown.
7. **Ticking Suppress in Configure... for a step that was off only because its boss was off** wrote Suppressed in every row.
8. **A configuration renamed in its design** kept its old name in assemblies after Get Latest.
9. The window: the empty tick boxes in Configure... could not be seen (black on black); a white bar stood beside the
   column titles; Export Configurations froze the window. It shows how far it is now, and Esc or Cancel stops it.

Points 2, 5 and 6 change **Suppress for every design**, with or without a table (`timeline_ops.py`, `made_bodies.py`).
## Tried, and it held

- The report's five minutes with real clicks (sketch and fillet were made by script): every step as written.
- **The judge** (`headless/configurations_judge_check.py`): random designs of 8 to 40 steps, random tables, Undo, Redo, Save,
  wrong values, columns and rows added and removed between. On the repaired code: 4 designs, 413 switches, no difference (longer runs are going).
- Each of the 30 or so sizes of a design as a column, five wrong values in each: refused or taken back exactly.
- Plastic halves with bosses (40 switches), sheet metal rules and materials (24): every row the same each time.
- A sketch or a step edited while row B is active: a size with a column changes row B only, everything else changes all
  rows. Autodesk's help says the same ("When you edit a non-configured aspect, the change affects all configurations").
- A deleted step or dimension with a column, saved, undone: column and values are back. A renamed parameter is followed.
  A circle of formulas is refused at the switch, with the reason, and nothing changes.
- Inserted design: a hole made in it stays through Switch Configuration; a row deleted in its design is said.
- Drawing views of rows with joints: the right height. Milling: after a switch the toolpaths are out of date, posting makes them
  again for this row, and a drill whose hole is off is refused by name.
## A table of 60 rows and 25 columns, a design of 37 steps (in the window, other programs running)

Opening 0.1 s, typing in a cell 0.03 s (0.9 s in the active row), **a switch 2 to 6 s**: that is computing the part, up to
three times when steps go off and come back. It shows the busy pointer. The names scroll away to the left; each cell's tip says its row.
## Still wrong, or not done

- **A part whose joint partner is off stays where it was**, so its place depends on the row shown before.
- A width of -20 mm is not refused, neither in the table nor in Change Parameters: the sketch turns inside out.
- Fusion has a third state for a step (help: "Unsuppressed", ...) and names, in the cell's tip, the step that switches this one off.
  Not here. Not confirmed: what Fusion does when the active row is deleted.
- Tick boxes in other lists (drawings, Derive) are as hard to see as these were. Not tried: Windows, a headset.
## Decided

- A body made by a suppressed step is not in the design (not listed, exported or weighed). Steps in it go off along.
- A split body keeps its own piece when sizes change, even when the other piece becomes the bigger one.
## See it in five minutes

1. New design: a box 60 x 40 x 10, then CREATE > **Mirror**, the body, across a side plane, New Body.
2. CONFIGURE > **Create Configured Design**, **Configure...**: tick "Mirror 1: Suppress", OK. **Add Configurations**.
3. In row 2 click the Suppress cell, then click in front of row 2: the second body goes, also in the browser. Row 1: it is back.
4. **Export...**, all ticked, OK: the file of row 2 holds one body.
