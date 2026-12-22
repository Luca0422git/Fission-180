# Configurations (gap G-66, the CONFIGURE panel)

Branch `parity/configurations`, 2026-12-22.

## Next

The first list and the follow-up list are built. What could come after, in this order:

1. Materials per component (now per body).
2. A drawing's configuration table with a column order of its own (now the design table's order).
3. Joints of a body that a Switch Configuration removed and brings back (see "Choices").

For the parent session, when merging: run `make_ai_docs.py` and `parity.py` (new AI tools, new
arguments, four new commands; not committed here, as the brief says) and mark row 71 (G-66) of
`dev/remaining-gaps.md` closed. The Animation workspace has its own report, `animation-depth.md`.

## Built (closes G-66)

Code: `configurations_core.py` (the table, no FreeCAD), `configurations.py` (the table on the design),
`configurations_ui.py` (windows), `configurations_export.py`, `drawing_configuration.py`; the inserted
side is in `design_insert.py`. The CONFIGURE panel is in SOLID, SURFACE, SHEET METAL and PLASTIC.
Checks: H = `headless/configurations_check.py` (206 checks, volumes worked out by hand), G = a GUI
scenario with real clicks.

| What | Try it | Check |
|---|---|---|
| Table with parameters and sizes; switching | CONFIGURE > Create Configured Design; Configure..., tick a parameter; Add Configurations; type a value; click in front of the row | H `table_and_sizes`, G `configurations_table` |
| Add, name, copy, reorder, delete | right-click a row | H, G `configurations_table`, `test_configurations_core` |
| Suppressed features and components | Configure..., "Fillet 1: Suppress"; right-click its title for Suppress All, Unsuppress All, Invert | H `suppression`, G `configurations_table` |
| Visibility, material, appearance | Configure..., under the body's name | H `looks`, G `configurations_themes` |
| Insert with a chosen configuration; Switch Configuration | Data Panel > Insert into Current Design; right-click the component > Switch Configuration | H `inserted`, G `configurations_insert` |
| Export of some or all, a file each | CONFIGURE > Export Configurations | H `exported`, G `configurations_out` |
| Drawing of a configuration, active or not | New Drawing > Configuration; double-click a base view to change it | H `drawn`, G `configurations_out` |
| **Insert column**: each row of an assembly picks the configuration of a part inserted in it | Configure..., "Bracket: Insert"; pick from the list in the cell | H `assembly_rows`, G `configurations_assembly` A |
| **Part number and description** per configuration, also in the parts list and title block | Configure..., "This Configuration" | H, G `configurations_assembly` B |
| **Sheet metal and plastic rules** per configuration | Configure..., "Sheet Metal Rule", "Plastic Rule" | H `rules` |
| **Rows and columns dragged** (the first row and the name column stay) | drag a row's number or a column's title | G `configurations_assembly` C |
| **Configuration table on a drawing**, with the columns you tick; follows the design; in PDF, DXF, CSV | drawing: TABLES > Configuration Table; double-click it to edit | H `tabulated`, G `configurations_assembly` D |
| **Switch Configuration for a whole drawing** | double-click a base view, Scope: Drawing | H, G `configurations_assembly` D |
| Theme tables of your own | select cells, Create Theme Table; right-click a title to move columns in and out | H `themes`, G `configurations_themes` |
| AI | `list_configurations`, `edit_configurations`, `export_configurations`; `configuration` on `import_file`, `create_drawing`, `edit_drawing_view` | H `by_ai`, four recorded tool examples |

Also: right-click > Configure on a step, body or component of a configured design. Every change is one
undo step. A value that would break the active configuration is refused with the reason. A row that
cannot be built becomes active all the same and says which step fails, so it can be put right.

How it works, for whoever changes it: the design IS the active configuration, so the active row's cells
are read from the design each time (`configurations.load`) and written down on a switch and on a save.
An inserted, exported or drawn configuration that is not active is made in a hidden copy of the design
(`configurations.Variants`); the design itself is never switched for it.

## Fixed

- **A linked part weighed what steel weighs.** A design in PLA inserted into another counted as steel:
  7.27 g instead of 1.14 g. Older than this branch; new inserts and Get Latest now carry the material
  (H `linked_material`, failed before).
- **An edited step lost its column** (found in my own work before it was finished): an extrude given a
  taper, or a fillet made a set, becomes a new object inside. Its columns now go along with every
  value (H `edited_into_another_kind`, failed before).
- **The table's window did not really close and FreeCAD then could not quit** (my own bug; G
  `configurations_table` J, failed before).

- **A narrow window lost every ribbon icon.** With the eighth panel the names alone fill a 1000 px
  window, and the ribbon took all icons off although each is narrower than its panel's name. Every
  panel keeps one now where the icons fit (`ribbon_fit.py`; `test_ribbon_fit`, scenario
  `ribbon_luca_linux`, both failed before).

- **A drawing's dialog could close by itself, and crash Fission 180**, while a configuration was being
  made (`configurations_assembly` crashed once in three runs). The configuration is made in a hidden
  copy of the design, which holds the same drawing: a look at the tab in front then found the copy's
  page, took it for another tab, and closed the dialog in the middle of its own work
  (`drawing_ui.page_of_window` leaves hidden copies out; the check failed every time before, 3 of 3
  runs pass after).
- **Activating a row that swaps an inserted part lost its Undo step** (my own, H, failed before): the
  part's design was opened inside the step, which ended it.
- **A column of the second extrude was named "Extrude 1"** (my own, H, failed before).

## Closed already

Nothing: the panel, the table and the commands were all missing.

## Choices, and what to look at

- **VR palette.** The ring has the size Luca knows (16.3 cm inside, 21.9 cm outside). CONFIGURE has no
  place of its own there: its tool stands beside New Component under ASSEMBLE, and its commands come
  after ASSEMBLE's in the fanned-out list (`vr_menus_core.GUESTS`). The first version had widened the ring by 2 cm.
- `theme_identity.json` got the two new icons (added only, no existing entry changed).
- Deleting the active configuration makes the original one active first.
- An eye, a material or a suppression changed outside the table belongs to the active configuration.
  Fusion's help says so for parameters; for the others it is my reading.
- Switching an inserted component to a configuration without one of its bodies removes that body, and
  its joints with it. Undo brings them back; switching back should not bring the joints back (read
  in the code, not tried).
- The Export dialog of FILE still writes the active configuration only, as in Fusion.

## Not done, not confirmed

- Not done: what is under Next.
- Autodesk's help was blocked, so these are not confirmed: the words in the suppress and visibility
  cells, the name of the first configuration (here: the design's name), what happens when the active row
  is deleted, and the panel's exact command names (one summary calls them Configure and Display
  Configuration Table; the gap list's names are used here).
- Not tried: Windows, a real headset, a design with hundreds of steps (a switch recomputes it, and an
  export opens a copy and recomputes it once per configuration).

## Tests run

The follow-up list (Insert column to the VR ring):

- `configurations check done 206`, none BAD.
- `configurations_assembly`: 3 of 3 runs (26 checks). configurations_table, _themes, _insert, _out,
  vr_menus, vr_panels, drawing_hole_table, book_drawings_export, drawing_views, drawing2_views,
  book_drawings_exploded, drawing_new, drawing_reopen, drawing_update, ribbon_luca_linux,
  ribbon_customize, versions_link, insert_reopen: all PASS.
- `tools/fission180/xr_check.sh`: passed, with the pretend headset (the Android characters were
  skipped there: no Android Qt in the sandbox).

The first list, on its last code, unless it says otherwise:

- `configurations check done 173`, none BAD.
- Scenarios, the summary lines: `configurations_table: PASS (37 checks)`, `configurations_themes: PASS
  (16 checks)`, `configurations_insert: PASS (15 checks)`, `configurations_out: PASS (27 checks)`.
- Around it: exchange_get_latest, versions_link, exchange2_link, insert_reopen, sketch_on_linked_copy,
  book_params_dialog, parameters_trial, misc_materials, replay_00_basics, book_drawings_exploded,
  vr_app (439 checks), and after the ribbon fix ribbon_luca_linux, ribbon_customize, book_shell_ribbon:
  all PASS. Earlier in the work: drawing_new, drawing2_views, drawing_reopen, drawing_update, vr_menus,
  vr_panels: PASS.
- `--only gui-base`: `all passed`. `--only golden`: `golden summary: {'pass': 720, 'xfail': 2}`.
- `--only headless`: `all passed` (`headless summary: 1114 calls, 0 failed, 227 tools called, 0 missing`;
  docs 263 items, agent 81 checks, rebuild 178 checks, recognize 71 parts: 0 failed).
- Unit suite without FreeCAD: 7,053 tests, 6 not green, all because generated files are not committed
  here (`test_ai_docs_contract` 5, `test_parity` 1: the checklist). With the two generators run they
  passed; the generated files were then put back.
- Not run: the stress runs, the whole scenario list.

## Change list

- New: CONFIGURE panel. One design can have several variants (configurations) in a table: sizes,
  suppressed features, what is shown, materials and appearances. Click a row and the design becomes it.
- New: inserting a design with configurations asks which one; right-click > Switch Configuration changes it.
- New: Export Configurations writes the ones you tick, or all, to a file each.
- New: a drawing, or a single base view, can show any configuration, not only the active one.
- New: theme tables group columns (materials and appearances have theirs by themselves).
- New: Claude and other AI apps can list, make, change, insert, draw and export configurations.
- New: an assembly's table can pick the configuration of each inserted part, row by row.
- New: part number, description, and sheet metal and plastic rules can differ per configuration.
- New: rows and columns of the table can be dragged.
- New: a drawing can show the design's configuration table (TABLES > Configuration Table), and a whole
  drawing can be switched to another configuration at once.
- Fixed: a drawing's dialog no longer closes by itself while a configuration is being prepared.
- Fixed: a part inserted from another design now weighs what its own material weighs, not steel.
- VR: the CONFIGURE commands are in the palette under ASSEMBLE; the ring is as big as before.

## How Fusion does it (the plan I built from)

Autodesk's help site is blocked in the sandbox: this comes from web search summaries of the pages
named, not from reading them whole. What no summary said is under "not confirmed" below.

| Fusion | Source (help.autodesk.com, Fusion-Configurations) | Here |
|---|---|---|
| CONFIGURE panel: Configure turns the open design into a configured one and shows the table; Display Configuration Table opens it later | CFG-CREATE-CONVERT-CD, CFG-CONFIGURATIONS | Create Configured Design, Configuration Table |
| New rows are copies of the active one; Duplicate puts copies at the bottom; rename by slow double-click or right-click | CFG-ADD-CONFIGURATIONS | the same |
| The original configuration cannot be deleted or moved from the top row | CFG-ADD-CONFIGURATIONS; support article "Unable to delete the original configuration" | the same |
| A cell takes a value, name or expression; the design changes when the row is the active one | CFG-USER-PARAMETERS | the same |
| A configured parameter changed in Change Parameters changes the active configuration only | CFG-USER-PARAMETERS | the same, also for suppression, eyes, materials, appearances |
| Suppression: Suppress All, Unsuppress All, Invert on the column | CFG-SUPPRESSION | the same |
| Visibility: Show All, Hide All, Invert; what is inside follows its parent | CFG-VISIBILITY | the same |
| Materials and appearances go into theme tables by themselves; the top table has one theme column with a drop-down | CFG-APPEARANCE, CFG-CONFIGURATIONS | the same |
| Custom theme tables: columns moved out of the top table into a child table | CFG-CUSTOMIZE, API ConfigurationCustomThemeTables.add | the same |
| Insert asks for the configuration (Select Configuration, with a search); right-click the component > Switch Configuration | CFG-DESIGN-INSERT | the same |
| Create Drawing picks the configuration; right-click a view > Switch Configuration (scope View Set or Drawing) | CFG-DRAWING | the same, both scopes |
| Export takes the active configuration; no built-in "all of them" was found | CFG-EXPORT-CD, forum | Export Configurations: any or all rows, a file each |
