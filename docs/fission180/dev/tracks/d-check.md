# Track D checked: configurations

Branch `track/d-check`, 2026-12-23, two rounds. For Luca. How the table works: `d.md`, `d2.md`.

**In one line:** the table itself was good; what hangs on it was not. Sixteen faults gave a wrong part, a wrong file or lost
work without a word. They are repaired, and a test builds random designs and compares every row with the same design made new.
## Second round: wrong before, right now (worst first)

1. **A modeled thread stopped in the middle of a thicker plate**: 7.5 mm deep in 20 mm. In a row, and with Change Parameters in
   **every design**, with or without a table.
2. **A hole whose part comes back in the same switch** could not take its size: the row could not be shown at all.
3. **A joint came back at the angle of another row**, and that angle was written into the cell. With the body of one of its parts
   off, the row was refused. Now the cell counts, and rests while the part is off.
4. **Letters stayed without their sketch** when that was suppressed (every design).
5. **A longer word broke over two lines** ("XL" in the frame of "S"). A frame as wide as its word now follows the word of each
   row. One you drew wider, or gave a dimension, stays as it is.
6. **Check All on a headset**: what you changed between two rows went into its hidden copy and was lost.
7. **A damaged table that still reads as text** (a name that became a number) was used, and each command failed with an error of the
   program's own. Repair finds it now.
8. **A width of -20 mm** was taken by the table and by the AI connector (Change Parameters in the window did refuse it; the first
   report said otherwise). All three say no now. A position or an offset may still be negative.
9. Files: merged cells are told ("split the cells"); of two sheets with a table the one in front is read, and that is said;
   "77,5" in a German file with tabs; headings such as "width [mm]" or "width in mm".
## First round

STEP files put moved parts in the wrong place (Export Configurations, Export Everything). Bodies stayed when the Mirror, Split,
Pattern or Move that made them was off. Jointed parts stayed behind in files of another row. A position of 0 turned the other
rows round. A hole stayed without its boss. A boss stood at the old height after a failed step. Suppress was written into
every row. Renamed rows kept old names in assemblies. The window: invisible tick boxes, and an export that froze it.
## Decided

- **A part whose joint partner is off stands where the original configuration has it**, whatever row was shown before. Moved by
  hand in a row, it keeps that place in that row only. Its angle is back when the partner is.
- **"Off along"** stands in the Suppress cell of a step that is off only because another one is; the tip names that one. A row
  you have not shown yet is predicted (2 of 128 cells were wrong until the row was shown).
- A body made by a suppressed step is not in the design. A split body keeps its own piece when sizes change.
- Letters whose sketch lies free, not on a face, stay when the block under them goes off: they need only the sketch.
## Tried, and it held

- **The judge**: 881 switches on 6 designs in round one; 828 switches on 65 designs in round two, with holes, threads, texts, joint
  angles and limits as columns; Undo, Redo, Save, wrong values, rows and columns added and removed between. No difference left.
- 24 odd spreadsheets (German numbers, dates, formulas never worked out, empty rows, umlauts in the path, cut off, locked):
  read rightly or refused in words. 2000 rows: read in 1.5 s, in the table in 0.5 s, one Undo.
- 4,752 odd inputs in Add Series and 432 damaged tables in Repair: no error of the program's own.
- Check All while the design is changed, switched, a row deleted, the design closed: the right words, nothing left on the disk.
- 60 rows, 25 columns, 37 steps: opening 0.1 s, typing 0.03 s, **a switch 2 to 6 s** (computing the part).
## Still open

- Tick boxes in other lists (drawings, Derive) are hard to see. Not tried: Windows, a real headset, real Excel (LibreOffice was).
- Seven unit test files fail on `track/all` itself, before this round's work too: exact_volume (a coil), form_ai, form_entries,
  form_shell, lattice, screens, sim_studies. Not repaired here: they are other tracks'.
- Not confirmed: what Fusion does when the active row is deleted.
## See it in five minutes

1. A box 60 x 40 x 6, its height a parameter `thick`; a hole through it: Tapped, M10x1.5, Modeled.
2. CONFIGURE > **Create Configured Design**, **Configure...**: tick `thick` and the hole's Size, OK. **Add Configurations**.
3. Row 2: `thick` 20 mm, Size M8x1.25. Click in front of row 2: the thread runs through to the bottom. Row 1: as before.
4. **Configure...**: tick Suppress of the box and of the hole, OK. Suppress the box in row 2: the hole's cell says "Off along",
   and its tip names the box.
