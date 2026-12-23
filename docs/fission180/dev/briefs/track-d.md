# Track D: Configurations, an audit with repairs (spec, 2026-12-23)

Gap G-66 was built on 2026-12-22 and released in 0.1.0-beta.5.0 (`../hunt-reports/configurations.md`). This track adds no
new window. It proves, aspect by aspect, that what the table offers is real, and repairs what is not.

## What a person does, and what they must get

CONFIGURE > Create Configured Design, tick what differs, add rows, click in front of a row. The design IS that row then:
its sizes, steps, eyes, materials, looks. Going to another row and back gives exactly the same part again, however
often, in whatever order, with Undo in between, and after Save and Open. A row that cannot be built says which step
fails and why, and the other rows stay right.

## What counts as proof

A design built fresh from the row's numbers, without any table, or a volume worked out by hand. Not what the table
itself said the time before.

## The parts of the audit

1. **The matrix below**: each aspect x (table's code, AI connector, docs, undo and redo, save and reopen), one test
   that does the same to every aspect: `headless/configurations_matrix_check.py`.
2. **The search** (`headless/configurations_search_check.py`): a seeded random walk over 5 to 10 rows on real parts, 50
   switches, with Undo and Redo between; every value, volume, mass, material and eye compared with the fresh design.
   Then what a person does to the design outside the table: rename, delete, move, suppress, a formula, "1/2 in" in a mm
   design, a row that cannot be built, two designs, a component, save in the middle, an older design, 100 rows x 20 columns.
3. **What came later**: a form body, a simulation study, a drawing.

## Left out

New aspects (joint limits, thread sizes), Fusion's own file format, a rewrite of the window.

## The matrix

The state before the track, read from the tests: a name is the test that proves it (H = a part of
`headless/configurations_check.py`), **hole** = nothing proved it. The state after it is in `../tracks/d.md`.

| Aspect | Table's code | AI connector | Undo, redo | Save, reopen |
|---|---|---|---|---|
| Parameter | H `table_and_sizes` | H `by_ai` | H `table_and_sizes`, `undo_across_switches` | H `table_and_sizes` |
| Size of a step or sketch | H `table_and_sizes`, `sketch_sizes_and_counts` | `configuration_tools` | H `table_and_sizes` | **hole** |
| Suppress | H `suppression` | H `by_ai` | H `undo_across_switches` | **hole** |
| Visibility | H `looks` | **hole** | **hole** | **hole** |
| Physical material | H `looks`, `material_of_a_component` | H `by_ai` | **hole** | **hole** |
| Appearance | H `looks` | **hole** | **hole** | H `looks` |
| Inserted design's configuration | H `assembly_rows` | H `by_ai` | H `assembly_rows` | **hole** |
| Sheet metal rule | H `rules` (the rule's name; not that the sheet gets thicker: **hole**) | **hole** | **hole** | **hole** |
| Plastic rule | H `rules` (the name only) | **hole** | **hole** | **hole** |
| Part number, description | H `assembly_rows` | H `by_ai` (number only) | **hole** | H `assembly_rows` (read by another design) |
| Theme tables | H `themes` | **hole**: no action and not listed | H `themes` (making one only) | **hole** |
| Rows: add, copy, rename, move, delete | H `table_and_sizes`, `test_configurations_core` | add and activate only | **hole** | **hole** |
| Columns: remove, move | `test_configurations_core` | **hole** (move: no action) | **hole** | **hole** |
| Switching | H, all of it | H `by_ai`, `configuration_tools` | H `undo_across_switches` | H `table_and_sizes` |
| Export of all | H `exported` | H `by_ai`, `configuration_tools` | (changes nothing) | H `exported` (unsaved values too) |

Docs: the tips of the three commands, the AI reference and this report exist; the cheat sheet, the one page a Fusion user
reads, does not name configurations: **hole**.
