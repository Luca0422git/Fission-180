# Hunt: the application around the modelling (2026-12-22)

A stranger who knows Fusion, in the first hour: Home, tabs, saving, keys, menus, preferences,
messages. Driven with the X server's own mouse and keyboard in the real window (1366x768,
1920x1080), in Neon, Dark and Light. Base: `next/merge2`; branch: `next/shell`.

"Autodesk" in the table: Autodesk's "Fusion keyboard shortcuts reference" and its blog on keyboard
shortcuts, read through web search on 2026-12-22 (the pages themselves cannot be opened here).

## What was tried

| What | Expected | What happened | State |
|---|---|---|---|
| First start: Home, New design, Create Sketch, R, E, 10, Enter, Ctrl+S, a name | works | works; the Save dialog names the folder, the version is v1 | ok |
| A second design with a name that is taken | says so | "There is already a design called Bracket in this folder. Choose another name." | ok |
| Ctrl+Tab | next open tab, in order (Autodesk) | went to and fro between the last two designs | fixed (`keys_fusion_list` G) |
| E, M, I, Q, Ctrl+Z, F6... with Home in front, a design open behind | nothing, or a word | Extrude's dialog opened over Home; Ctrl+Z took back a step of the design nobody saw | fixed: "Extrude works in a design: open one, or click New design." (A) |
| Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Tab right after Home was shown | work | nothing: Home's search box had the keyboard, and FreeCAD drops every shortcut while a one-line text box has it | fixed: Home's page has the keyboard, and the keys with Ctrl a text box has no use for run (A) |
| L, C, R... in a design with no sketch open | a new sketch, then the tool (Autodesk's blog) | "cannot start here (it needs something selected or another kind of design)" | fixed: Create Sketch asks for the plane (a flat face that is selected is taken), then the tool draws (C) |
| V, Shift+J, Ctrl+[, Ctrl+], Ctrl++, Ctrl+- | Toggle Visibility, As-built Joint, workspace up / down, zoom (Autodesk) | nothing | fixed (D, E, F) |
| T, O, P outside a sketch; J with one body | says what is missing | "it needs something selected or another kind of design" | fixed: "Trim works inside a sketch: ...", "Joint cannot start now. Needs two bodies or components in the design." (C, F) |
| Delete right after New design | "select what to delete" | FreeCAD had left the new, empty body selected: Delete took it away | fixed (B) |
| Close a design with changes (tab's x, the window's x) | asks, by name | "Untitled has never been saved. Save it before it closes?" with Save..., Don't Save, Cancel; one question a design; Cancel keeps the rest open | ok |
| Extrude open, a click on the Home tab | the dialog goes with its design | it stayed over Home, on the AI panel; a number typed on Home went into it and brought its design back; Esc cancelled it | fixed (`tabs_left_behind` A) |
| Extrude open, a click on another design's tab | the dialog waits in its design (as decided for `revolve_qa_more` P12) | it stood over the other design: numbers and Esc went to it, a number brought its design back | fixed: it goes and comes back with its design; a command started in the other design finishes it first (B). What Fusion does here is not confirmed |
| A sketch open, another design's tab | the sketch waits in its design | the Sketch Palette and the SKETCH tab stood over the design with no sketch | fixed: they go and come back with it (C) |
| The tab's text | the design's name | "Untitled : 1" (FreeCAD's window number) | fixed: the number only when a design has two windows |
| Right-click menu's list | Select Other (G-90) | missing | added: what is under the spot that was right-clicked |
| Open, a tab or Home right after something was selected | it stays in front | within 0.1 s of a selection the old design came back (FreeCAD's hidden tree; `exchange_get_latest` flaky in CI) | fixed (`tab_after_selection`) |
| The x of a tab that is not in front | the one in front stays | on Home, the last design came to the front | fixed (`tabs_left_behind` D) |
| Recent files: one that is gone | says so, with a way on | "Not found" on its tile; a double-click says where it was and to Locate or Remove it | ok |
| Headset scenario `vr_app`, `ai_menu_over_home` and `ai_type` | | the AI panel takes the dock's new size with its next picture; the test aimed before that | test fixed: it waits for the panel to have the dock's size (made slow on purpose: failed at both steps, passes now, 439 checks) |
| S, then what a command does: round, bevel, subtract, weight, cube, screw, hexagon... (100 words tried) | the command | only names were searched: nothing, or names that happen to hold the letters ("weight": Warm Light); "cube" ran FreeCAD's own Cube | fixed: `search_words.py`; Fission 180's commands before FreeCAD's own (`search_by_use`) |
| Shift+H (Autodesk Assistant), Ctrl+Alt+A (comments) | need Autodesk's cloud | nothing | left out |
| Ctrl+W | not in Autodesk's list | nothing | left as it is |
| `drawing_deleted_hole`: "said in one plain sentence []" (GitHub, run 51024792666) | - | the test: the sentence comes with the sheet's later look (up to 1.5 s after the hole went), the check did not wait for it | fixed: the step waits for the sentence |

## Next

(kept up to date, for whoever goes on)

- Save As, live; the ribbon at narrow widths; the marking menu on every kind of thing.
- Gap rows G-11, G-23, G-35, G-88, G-90, G-91, G-92 against the code; G-68 (floating dialogs): what it takes.
- Preferences: what each setting does, after a restart too. The 40 mistakes and their messages.
- `look_unchanged` fails before this branch too (0.65 %: the CONFIGURE panel, the window's own buttons and
  Press Pull's icon are not in the pictures of the look): new pictures are the owner's call.

