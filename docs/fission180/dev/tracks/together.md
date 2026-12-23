# Together: what joins the tracks (configurations with simulation, lattices and rendering)

Branch `track/together`, made on top of `track/all` (simulation, lattices, rendering, sculpting, configurations). Nothing
of it is on `develop`. For Luca, to decide whether it goes in.

**In one sentence:** a design with several sizes (a Configuration Table) can now answer "which size is strong enough and
the lightest?" by itself, its lattices can differ from row to row, and it gives you one picture of every size.

Fusion has none of these three. So nothing here is copied; the words and the order of the dialogs are our own.

## Look at it in five minutes

1. Ask Claude for a **quick update of the branch `track/together`** and install it.
2. Make a block, with its length as a user parameter. SOLID > CONFIGURE > **Create Configured Design**, add the parameter as a
   column, add two rows with other lengths.
3. Workspace SIMULATION: a static study, one side **Fixed**, a **Force** on the other. SOLVE > **Solve Configurations**: type the
   safety factor you want, **Solve**. The table names the rows that are good enough and the lightest of them.
   **Show** makes a row the active one with its colors.
4. SOLID > MODIFY > **Volumetric Lattice** on the block. Right-click it in the timeline > **Configure**: tick *Solidity* and
   *Skin Thickness*, give each row its own. **Export Configurations** writes an STL or 3MF of each.
5. Workspace RENDER > **Render**: *Configurations: All*, Quality *Draft*, **OK** (needs the renderer, see `f.md`). The window has a
   list to go from one row's picture to the next: with *The Same in All* the longer block is longer in its picture.

## What works, and the proof

"Off" is the difference from a number that is known without us (a textbook formula, or another program reading the file).

### 1. Which size is strong enough?

| What | The proof |
|---|---|
| Static: how far it bends | Three depths of a cantilever: 0.3 to 1.2 % off Timoshenko's formula |
| Static: the largest stress | 0.1 to 5.4 % off 6FL / bh2 (the thinnest row is the 5.4) |
| Own frequency; buckling | 0.6 to 0.7 % off the formula; 0.3 to 0.4 % off Euler's |
| Heat; growth by warmth | 0.0 % off, with another material in one row too |
| Each row | The same as a design made afresh with that row's value and solved alone (0.05 %) |
| The design is left alone | Its active row, Undo and what is open: also after Cancel, after an error, and when it is closed in the middle |
| Out of date is noticed | After a change of the table, the design or the study; not after a change that does nothing to the part |

Checked: 164 checks without a window, a window scenario, the study tests that were there.

### 2. Lattices that differ from row to row

They followed the table already, all of them. But a row whose lattice **could not be made** (a skin thicker than half the part, a
solidity of 0 or 100 %) quietly became a **solid block**, was activated and exported without a word, and Change Parameters and
the AI took such a value too. Now it counts as a step that fails, everywhere, with its reason. The same holds for every other
step of the MESH tab.

| What | The proof |
|---|---|
| Skin, solidity | The volume is 0.0 to 0.14 % off the formula |
| Cell size, strut and wall thickness | 0.0 to 0.45 % off for struts; up to 1.3 % for gyroid walls (calculated from Medium and High) |
| The files | STL and 3MF of each row, read by a reader of our own: closed, the right size, at most 0.16 % off, both formats alike |

Checked: 356 checks without a window, a window scenario.

**Good to know**: at one setting of Refinement, thin struts weigh a little less than the formula says, because their triangles lie
inside the round strut: Low 8 to 12 %, Medium 5 to 8 %, High 2 to 4 %. (It was so before; Solidity in percent is not touched.)

### 3. A picture of every configuration

| What | The proof |
|---|---|
| One scale for all | Blocks of 40, 60 and 100 mm: their width in the picture is within 0.04 of a pixel of what it should be |
| Each fills its picture | All as wide, within 0.1 of a pixel |
| From a corner, both kinds of camera | The outline is where a calculation by hand has the block's corners, for each row |
| Each row's picture | Every pixel the same as that of a design made afresh with that row's value |
| What a row changes | A hole that is off, a hidden body, another color, a denser lattice (its covered area 1 to 2 % off its solidity) |
| A row that cannot be made | Named in the window with its reason; the others are made |
| **Stop** | At once, while reading and while rendering; finished pictures stay; no program and no temporary file is left |

Checked: 95 checks without a window with the real renderer, a window scenario of 71 checks, the RENDER scenario of
track F again (90 checks).
