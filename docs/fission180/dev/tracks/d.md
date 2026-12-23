# Track D: configurations, checked and repaired

Branch `track/d-configurations`, 2026-12-23. For Luca, to decide whether the branch goes in.

**In one line:** the table was real, but it went wrong in places nobody had looked; thirteen faults are repaired, and
three new checks (about 1,100 measurements) now compare every configuration with the same part built fresh.

A *configuration* is one row of the table: one design, several variants (short / long, with / without holes, PLA /
steel). The design always *is* the row that is marked.

## What works, and how it is proved

"Proved" means: compared with a second design built from the same numbers without any table, or with a volume
worked out by hand. Never with what the table itself said before.

| What | Proof |
|---|---|
| Random switches (50 in every test run, 150 in the long ones) between 7 rows of a real housing (plate, boss, hole, rounds, a lid in its own component), Undo and Redo in between, saved and opened in the middle: every size, volume, weight, material and eye as in the fresh part | `configurations_search_check`, part `fifty_switches` |
| Random tables: any steps off in any row, other sizes in each; 2 tables in every test run, 57 more in the long ones, up to 75 switches each. The six tables that once went wrong are in every run | same, `random_tables`, `trails_found` |
| Steps turned off and on **by hand** in any order, no table: with all of them on again it is the part it was | same, `by_hand_and_back`, `its_own_edge_or_none` |
| Every kind of column (12), each one switched, undone, redone, typed into, saved, opened | `configurations_matrix_check` |
| Rows and columns added, copied, renamed, moved, deleted; theme tables; each with Undo, Redo, Save | same, `rows_and_columns`, `theme_tables` |
| A parameter renamed, deleted, or worked out from another one; "1/2 in" typed in a mm design | search, `parameters_changed` |
| A step deleted, moved in the timeline, or turned off by hand although a column switches it | search, `deleted_and_taken_back`, `moved_and_rolled_back`, `changed_by_hand` |
| A row that cannot be built (a 35 mm round): it says which step and why, and the other rows stay right | search, `cannot_be_built` |
| Two designs open, a whole component off or hidden, a design from before the table | search, `two_designs`, `a_component`, `older_designs` |
| A **form body** (sculpted): a hole in it, the hole off, the form itself off, its material, its eye | `configurations_later_check`, part `form` |
| A **simulation**: the study keeps its supports and loads in every row. A beam 10 mm and 20 mm deep bends as the hand formula says, within 3 % | same, `simulation` |
| A **drawing**: a view follows the design, or stays on the row you pick for it | same, `drawing` |

All of them run by themselves with the other tests (`test_configurations_freecad.py`), without a window.

## Repaired (each was wrong before, most of them without a word)

1. **A row that cannot be built was exported, inserted and drawn anyway.** You would have got a file without its
   rounds and no message. Now it is refused, with the step and the reason; the other rows are still exported.
2. **A broken row after another broken row said nothing.** Now it always says it.
3. **Steps that need each other.** A round on a boss that is off in one row failed, or came back by itself although
   its cell said Suppressed. The same happened by hand in the timeline, without any table.
4. **A block that should not be there.** With a boss off, the steps after its hole were not computed again: a
   turned-off cut stood in the part as a solid block.
5. **Deleting a step, saving, then Undo** brought the step back, but its column and every row's values were lost.
6. **A new step took over the column** of a deleted step that FreeCAD had given the same inner name.
7. **The plastic rule column did nothing** to a part an AI had shelled or ribbed. Such walls follow the rule now, as
   the ones made in the dialogs do.
8. **Undo of a switch left bodies hidden** (only without a window: an AI working by itself, the command line).
9. **A table made by a newer Fission 180, or a damaged one, was taken for "no table"** and Create Configured Design
   would have written over it. It is said now, and left alone.
10. **"Boss Sketch: Error"** was all the message said for a step built on one that failed. It names that one now.
11. **A parameter that holds a text** (S, M, L, engraved on the part) could be ticked in Configure..., but answered
    "could not convert string to float". It is a column like the others now.
12. **A drawing's view kept an old picture without a word** when its row broke later, or was deleted. It is written under
    the view now: "(Long cannot be built)".
13. **A round moved to another edge, by itself.** After a few switches a round came back on a corner of the plate and
    not on the boss, a boss stood at the height of another row, or a row had its bevel or not, by the row before it. The
    same by hand, without any table: some steps off, then all on again, gave **another part in 14 of 60 random tries**,
    without a word. Now in none of those 60, nor of 300 others. Each step remembers where on the part its edges were, not only their numbers.

New for Claude and other AI apps: theme tables (`edit_theme_tables`; they could not even see them) and moving a column.
The cheat sheet has a section on configurations, and no longer says that sheet metal, plastic and simulation are missing.

## How fast (a table of 100 rows and 20 columns, a housing of about 10 steps, measured twice on a busy machine)

| | Time |
|---|---|
| Making the 20 columns / the 99 rows | 0.13 s / 0.01 s |
| Opening the table in the window | 0.25 s the first time, 0.1 s after that |
| A switch | 0.2 s; in the window 0.4 to 1.2 s until it is drawn |
| A switch between rows with other steps off (a part of 13 steps) | 0.4 s, as before the repair of point 13; the slowest 1.3 s |
| Exporting all 100 as STEP | 22 to 25 s, a quarter of a second each |
| Saving | 0.03 s |

A switch costs what computing the part costs. A design with hundreds of steps takes that long for each row, in an export too.

## What does not work, or not fully

- **A form's own size is no column.** You can switch the form step, its material and eye, and everything built on it.
  A form's shape is pulled by hand, so it has no "length" to put in a cell.
- **A study keeps one set of results.** After a switch it says *out of date* until you solve again, or go back to the
  row it was solved in. Two rows cannot be compared side by side in one study.
- **A damaged table cannot be repaired from inside the program.** It is said and left alone; an older version of the
  file is the way back.
- Steps turned off **by hand**: checked is that all on again gives the part it was. What the part is half way, with some
  steps off, is not compared with anything (the rows of a table are).
- No columns for joint limits or thread sizes. Never tried: Windows and a real headset.

## Decided without asking

- A broken row is **refused** for a file, an insert, Switch Configuration, Break Link and a drawing's view. The other way
  was a warning after the fact, which is easy to miss with 20 files.
- A step whose cell says *Unsuppressed* but whose base is off **stays off**, and comes back with its base. The row is then not broken.
- A cut with nothing before it to cut **goes off along**: FreeCAD would show the cut itself as a block.
- A bevel on a corner that a Press Pull made taller **stays on the shorter corner** when the Press Pull is off (before: it
  stayed or went along, by what had been switched before).
- A step you turn on whose edge is not there (a round without its boss) **turns red and says so**; before, it could take
  the edge that happened to have the same number.
- Points 3, 4 and 13 change **Suppress and Unsuppress in the timeline for every design**, with or without a table
  (`timeline_ops.py`, `picks.py`, `refind.py`). That is the part to look at most closely before the branch goes in.

## Next

1. Results per configuration in a study, and a table that compares them (which size is strong enough?).
2. The lattice steps of track C as columns (cell size, density), once both branches are in.

## Look at it in five minutes

1. New design. MODIFY > **Change Parameters**: add `width` = 60 mm and `corner` = 3 mm.
2. **Create Sketch** on the ground, a rectangle `width` x 40, Finish Sketch, **Extrude** 10 mm. **Fillet** the four
   upright edges, radius `corner`.
3. CONFIGURE > **Create Configured Design**. The table opens. **Configure...**: tick `width`, `corner` and
   "Fillet 1: Suppress", OK.
4. **Add Configurations** three times. Row 2: `width` 90. Row 3: click the Suppress cell. Row 4: `corner` 35.
5. Click in front of each row. Row 2 is longer, row 3 has sharp corners, row 4 says in red **"... has a step that fails.
   Fillet 1: ..."**.
6. Click row 1: the first part is back. Ctrl+Z a few times: the rows go back one by one.
7. CONFIGURE > **Export Configurations**, all ticked, OK: three files, and row 4 is named with the reason.
8. In the timeline, delete the fillet: its column goes. Save. Ctrl+Z: the fillet and its column are back, and row 3 still
   has sharp corners.

## Every kind of column, and the test that proves it

M = `headless/configurations_matrix_check.py`, H = `headless/configurations_check.py`, C = `headless/configuration_tools.py`,
S = the search. "All of it" = switched, undone, redone, typed into, undone, redone, saved, opened, switched again, through
the AI connector's own tools, and measured each time.

| Column | In the table | AI, undo and redo, save and open |
|---|---|---|
| Parameter (also "3 in" in a mm design) | H `table_and_sizes`, S | M `parameter`: all of it |
| Parameter that holds a text (new) | M `text_formulas` | M `text_parameter`: all of it, against two parts with the letter typed in |
| Size of a step or sketch | H `table_and_sizes`, `sketch_sizes_and_counts` | M `step_size`: all of it |
| Suppress | H `suppression`, S `random_tables` | M `suppress`: all of it |
| Visibility | H `looks`, S `a_component` | M `visibility`: all of it |
| Physical material | H `looks`, `material_of_a_component` | M `physical_material`: all of it, by weight |
| Appearance | H `looks` | M `look`: all of it |
| Configuration of an inserted design | H `assembly_rows` | M `inserted`: all of it |
| Sheet metal rule | H `rules` | M `sheet_metal`: all of it, by the sheet's thickness |
| Plastic rule | H `rules` | M `plastic_part`: all of it, by the wall's thickness |
| Part number, description | H `assembly_rows` | M `words`: all of it |

| Of the table itself | In the table | AI, undo and redo, save and open |
|---|---|---|
| Rows and columns: add, copy, rename, move, delete | H, `test_configurations_core` | M `rows_and_columns` |
| Theme tables | H `themes` | M `theme_tables`, C |
| Export of all | H `exported`, S `cannot_be_built` | C; it changes nothing, so there is nothing to undo |
| A row that cannot be built, in the window | scenario `configurations_broken` (real clicks) | S `cannot_be_built` |

Documents: the tips of the three commands, the AI reference (made from the program), the cheat sheet. The older report on how
the table was built: `../hunt-reports/configurations.md`.
