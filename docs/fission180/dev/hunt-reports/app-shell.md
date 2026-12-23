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
| Every tool started in a new, empty design (95 tried) | the tool opens and waits (not confirmed for Fusion: no page describes it) | 30 dialogs asked for clicks where there is nothing to click (a new design has an empty body: `nothing_to_use()` said "there is something"); drawing and study commands: "needs something selected first, or another kind of design" | fixed: the dialog opens, waits, and its message line says what to make first ("Create a sketch first (Create Sketch)."): `search_core.NEEDS_FIRST`, `commands.first_words` (`mistakes_said` A). About 26 older tools (Fillet, Chamfer, Shell, Draft, Mirror, patterns, Boss, Emboss, sheet metal's bends and corners, joints...) still say it next to the mouse and open nothing: open |
| Extrude -50 into a plate 10 high, OK | refused, or the body goes and is said | the window was empty, "Body1" stayed with nothing in it, not a word | fixed: "This cut would remove the whole body..." (B) |
| Fillet, Chamfer, Shell, Press Pull, Offset Face: 80 typed and OK at once | the largest that fits (decided in October), and said | made with 10 mm, not a word: the note came as the dialog closed | fixed: said next to the pointer (C) |
| Delete a sketch that an Extrude is made of | a warning | the whole part gone, one small red step in the timeline | fixed: "Extrude 1 cannot be built without Sketch 1 ... Ctrl+Z brings it back." (D) |
| Fillet with abc, -5, 2+, 3 apples, 0; 5 in; 1,5 | words; inches and a comma are taken | "There is no parameter named 'abc'...", "'2+' is not a value: it ends too early.", "The radius must be more than 0 mm."; 5 in = 127 mm; 1,5 = 1.5 | ok |
| No closed area, an empty sketch, a hole beside the part, a thread on a flat face, Combine with one body or bodies apart (Intersect), pattern with no direction or 0, Mirror with no plane, Split with no tool, Loft with one profile, Sweep with no path, Scale 0, Draft with no direction | one sentence, the dialog stays | each has one | ok |
| Combine > Join of bodies that do not touch | - | one body of two pieces, no word (what Fusion does: not confirmed) | left |
| File > Open: damaged, empty, text, picture, F3D, SolidWorks, no file ending | says what it is | each has its sentence; a design that is gone was called "damaged", a bad STEP file said "Cannot read STEP file" twice over | fixed (`drop_files` B, D) |
| Files dragged from the file manager onto the window | open | FreeCAD's "STEP Import Settings" with a "CodePage", or "Select Module"; a STEP file's parts loose in the design in front | fixed: as File > Open, a tab each, one message for the others (`drop_files`) |
| Right click on a face, an edge or a curve with nothing selected, then Press Pull, Create Sketch, Look At, Fillet, Hide, Delete | on that thing (Autodesk's API page of the menu: its context is what was clicked over) | the menu was about nothing: "select a face first" | fixed: `right_click.py`, scenario `right_click_takes`. Something selected already stays selected (which of the two Fusion takes: not confirmed); Esc, Undo and Fit let the thing go |
| The list under the ring | every row | the window was 640 px high whatever was in it: on a part the last four rows (Reset Orbit Center, Edit Feature, Rebuild with Timeline, Create Selection Set) were cut off at every window size | fixed (A) |
| The right-click menus of the browser (design, units, views, origin, bodies, a body, sketches, a sketch) and of the timeline | each its own | each has its own | ok |
| The ribbon at 1366, 1200, 1024, 900 and 809 px (the smallest), every tab | nothing lost | icons leave one by one down to one a panel, no panel is lost; under about 1000 px the longest names (CONFIGURE, CONSTRUCT) are cut by a few letters | ok, the cut names left |
| The workspace list | the workspaces, a tick at the open one | Design, Animation, Simulation, Manufacture, Drawing, View | ok |
| Save As | v1 of its own, the open design is that file, a place that refuses is said | covered by `versions_save` 8 and `files_save_safe` 4 | ok |
| A command's dialog over the part | can be dragged away (Fusion) | fixed at the right of the 3D view (G-68); at 768 px height Extrude's lower end only by scrolling | fixed: dragged by its title anywhere over the 3D view, the next dialogs open there, Reset to Default Layout puts it back (`dialog_place.py`, scenario `dialog_drag`; Dark, Light, Neon Lights and the headset's picture of it looked at) |
| Look changed while the program runs | every icon in the new look | the Home tab's icon and the browser's x kept the old one: nearly white on white in Light, pink after Neon Lights | fixed (`look_switch_icons`: every button of the window has to stand out from its ground) |
| The ground grid in Light | thin grey lines | the lines have Dark's colours: almost black on white | left: the owner said Dark and Light must not change |
| `home_tab_panels` failed once ("nor on its list Model,") | - | the test read FreeCAD's list before FreeCAD had looked at it (100 ms) | test fixed: it waits for the name to leave the list |
| 13 settings (decimals 4, inches, SolidWorks mouse, Light, 85 %, the system's title bar...) saved, the program killed at once, started again | all kept | all kept; inches with four decimals in Extrude, Fillet, Chamfer, Shell, Hole, Press Pull, Move, Draft, Offset Face, Pattern, Box, Cylinder, Scale, Coil and the boxes at the arrows | ok (`prefs_restart` A) |
| A design in inches, what stands beside the value boxes | inches, pounds | Physical Material: grams (Properties: pounds); a decal's size, the flat pattern's size and thickness, a joint's "slide", Convert to Sheet Metal's thickness and a 3D sketch's drag: mm | fixed (`prefs_restart` B, `test_design_units_core`) |
| Preferences > Network > Proxy, its tooltip | true | "Fission 180 itself never goes online" (the check for updates does) | fixed |
| Save with the names (nothing), a/b, a:b?, CON, 300 letters, "..", "name.", "name.FCStd"; folders that are not there or cannot be written | a sentence, or the name as typed | "1/2 plate" was saved as "12 plate" and "Bracket.FCStd" as Bracket.FCStd.FCStd, without a word; the others said or put right | fixed: "A name cannot hold < > : ...", the ending is dropped; also for Rename in the Data Panel (`test_versions_core`) |
| OK with nothing picked in Joint, Rigid Group, Unstitch, Stitch, Thicken, Patch, Rib, Web, Emboss, Replace Face, Flange, Boss, Snap Fit, Align, Coil, Interference; mesh tools without a mesh; New Drawing of an empty design | what is missing, the dialog stays | so it is | ok |
| Start after a crash: Home | once | two lines said "did not close properly" and "closed unexpectedly" | fixed: the first is only about the unsaved work then |
| Select Other in the right-click list, in the headset | what the laser is on | nothing: it looked with the desktop's camera (this branch's own bug, found by `test_quest_shell_core`) | fixed (`vr_pointer` a_row) |
| The ring of the right-click menu when its list is long | round the pointer | pushed up to make room for the list (this branch's own bug, found by `vr_pointer`) | fixed: the list scrolls where there is no room under the ring (`right_click_takes` A) |
| `touch_screen` failed once, a right-click menu open after a tap in a sketch | - | the test: over half a second of real time between two of its touch events made a tap a long press (made slow on purpose: the same failure) | test fixed: a gesture is one moment for the fingers' clock (one CPU and two busy loops: 0 of 3 before, 5 of 5 now) |
| Shift+H (Autodesk Assistant), Ctrl+Alt+A (comments) | need Autodesk's cloud | nothing | left out |
| Ctrl+W | not in Autodesk's list | nothing | left as it is |
| `drawing_deleted_hole`: "said in one plain sentence []" (GitHub, run 51024792666) | - | the test: the sentence comes with the sheet's later look (up to 1.5 s after the hole went), the check did not wait for it | fixed: the step waits for the sentence |
| Own mistakes the full run found (same day) | - | every row of the sketch's right-click list did nothing (`asked_at` missing, `00804cd38f`); Unstitch on a solid refused as "a cut that takes the whole body" (`ca5256d382`); a tint like the mouse's on the browser's current row in every look (`027d19cd68`: FreeCAD's hidden tree no longer took the keyboard away, so Qt drew its focus frame there); Home's tab icon up to 0.7 s late after a change of look | fixed (`sketch_spline_tools`, `surface_stitch`, `neon_shell`, `look_switch_icons`) |

## Next

(kept up to date, for whoever goes on)

- A dialog outside the program's window (on a second screen): not done; see G-68 below the gap table.
- Mistakes with clicks in a drawing sheet and in SIMULATION and MANUFACTURE (their own hunts have some).
- `live_past_limit` is flaky and its cause is not found: once in `x_dragged` here (the taper never went past 45), and under stress
  2 of 3 in `prism_drag` before this branch. A guess, not checked: on a busy machine the pause between two moves is long enough
  for the dialog to look for the exact limit in the middle of the drag.
- `look_unchanged` and the end of `neon_switch` fail before this branch too (0.65 %: the CONFIGURE panel, the window's own buttons and
  Press Pull's icon are not in the pictures of the look): new pictures are the owner's call.

## Change list

- Ctrl+Tab goes through the open tabs in order; V, Shift+J, Ctrl+[, Ctrl+], Ctrl++ and Ctrl+- do what they do in Fusion.
- L, C, R and the other drawing keys start a sketch first when none is open.
- With Home in front, no key changes the design behind it, and Ctrl+N, Ctrl+O, Ctrl+S always work there.
- A dialog or an open sketch stays with its own design when you change tabs, and is there when you come back.
- An opened design stays in front; closing another tab leaves Home where it is; tabs show plain names.
- S: tools are found by what they do ("round", "subtract", "weight").
- Right click on a face, an edge or a curve: the menu is about that thing, and its list shows every row, with Select Other.
- A dialog can be dragged by its title anywhere over the 3D view; Reset to Default Layout puts it back.
- Files dropped on the window open as with File > Open, several at once, each in its own tab.
- Tools started too early say what to do first; a cut that would remove the whole part, a size made smaller to fit and a deleted
  sketch that something needs are said in plain words.
- A design's name is saved as typed; a letter no file name can hold is said, not left out.
- Designs in inches: masses in pounds, and sizes in inches in the sentences of the dialogs too.
- Home's icon and the browser's x can be seen after a change of look; after a crash Home says it once.
