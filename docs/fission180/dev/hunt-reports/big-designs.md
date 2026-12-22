# Big designs: how the view behaves with many parts (branch parity/display, 2026-12-22)

## Next

- Nothing open that Python can do cheaply. The rest needs C++ (see "Not done").
- Worth a try on a real PC: open the biggest assembly at hand, turn it, hide a part, draw a box round everything.

## Built

| What | What it does |
|---|---|
| **Parts are kept by the graphics card** (`draw_cache.py`) | FreeCAD sends every triangle of every part again for each picture. Now each solid part is handed over once and only called up after that. Not for see-through or dimmed parts, nor while a section is shown: there it would cost time |
| **Opening** (`timeline_ui.py`, `seam_edges.py`, `seam_view.py`) | The timeline lays its row out once (it moved every step for every other step); seam lines are looked for once per shape, not for each copy |
| **Sections** (`section.py`) | Cut faces are worked out only for the parts the plane can meet |
| **Hiding and showing** (`doc_epoch.py`) | The timeline no longer reads the whole design when a part is only hidden |
| **Selection box** (`selection_ui.py`, `browser_ui.py`) | A part wholly inside or outside the box is told from its own outer box; the browser reads the selection once per box |
| **A very large box** | Over 4,000 faces and edges, parts wholly in the box are taken as whole bodies, and a sentence says so. FreeCAD's time grows with the square of the number: 1,500 parts froze the window for nearly five minutes. Not inside a command, not with the Bodies filter off. **My own rule, not taken from Fusion** |

## Before and after

Milliseconds, software drawing on 4 cores (no graphics card), window 1600 x 1000. "Before" is this branch before
the work on big designs. One run each unless said; times move by 10 to 20 % from run to run.

| | one part, 500 holes | 200 parts with threads and fillets | 100 parts | 500 parts | 2000 parts |
|---|---|---|---|---|---|
| open the file | 1996 -> 2005 | 17218 -> 12458 | 763 -> 799 | 4024 -> 3736 | 35192 -> 11421 |
| first picture after that | 66 -> 63 | 3557 -> 880 | 689 -> 329 | 2661 -> 791 | **979 -> 2451** |
| orbit, a picture | 52 -> 44 | 300 -> 175 | 37 -> 31 | 95 -> 71 | 322 -> 192 |
| zoom | 55 -> 38 | 293 -> 172 | 34 -> 25 | 90 -> 69 | 330 -> 189 |
| pan | 61 -> 40 | 331 -> 170 | 33 -> 25 | 93 -> 67 | 322 -> 188 |
| hover over parts | 39 -> 17 | 309 -> 208 | 2 -> 2 | 55 -> 14 | 334 -> 215 |
| click | 122 -> 84 | 595 -> 385 | 45 -> 33 | 123 -> 98 | 450 -> 330 |
| hide one | - | 271 -> 190 | 31 -> 30 | 100 -> 72 | 528 -> 368 |
| hide half | - | 201 -> 99 | 27 -> 23 | 75 -> 65 | 394 -> 402 |
| show half | - | 313 -> 269 | 42 -> 31 | 146 -> 173 | 697 -> 615 |
| section on | - | 6591 -> 5756 | 346 -> 188 | 1000 -> 489 | 3560 -> 1330 |
| orbit with a section | - | 60 -> 45 | 25 -> 22 | 59 -> 55 | 92 -> 76 |
| section off | - | 188 -> 101 | 40 -> 30 | 321 -> 165 | 1164 -> 518 |
| memory, MB | - | 1253 -> 1145 | 822 -> 838 | 1152 -> 1083 | 2188 -> 1809 |

Read with care:

- **The first picture of 2000 parts got slower** (1.0 -> 2.5 s): the parts are handed to the graphics card there.
  Opening and first picture together went from 36 s to 14 s.
- **The first picture after a section is switched off** hands the parts over again: about 0.1 s once at 500 parts.
  It shows as a slower "recompute, nothing changed" (130 -> 185 ms, mean of two; the second one is as before).
- **Selection box**: with 100, 500 and 2000 parts the old code took nothing at all (see Fixed), so its times mean
  nothing. Now: 500 parts 15.1 s and 2000 parts 288 s without the rule for very large boxes; with it 2000 parts
  take 2.2 s (500 parts were not timed again). 200 threads: 170 s -> 1.6 s (13.4 s without the rule).
- At 2000 parts a picture still takes 0.19 s here. A real graphics card should gain more from the same change, but nobody
  has measured it.

**Nothing looks different.** `draw_cache_pictures` compares pictures with and without the change, pixel by pixel:
opened, turned, a part selected, a colour, a longer part, see-through, dimmed, all effects, a section. The
whole-window pictures of the runs above agree in every part too; what differs is the file's name, the grid that was not yet
on in one, and the timeline of the 2000 parts, which now stands at its end, where the marker is.

## Fixed

- **A selection box missed imported parts inside a component**, looked for the parts of a moved component where
  they were before the move, and took bodies and sketches of a hidden component. (`selection_box_components`)
- **Section Analysis left imported parts inside a component whole** when the cut faces were made.
- **A picture saved with an effect on crashed Fission, or came without its shadow.** Made by this work itself: the light's
  pass used the window's stored parts in the picture's own OpenGL context. Found by the last full run, fixed before
  anybody got it. (`ai_display_settings`, `display_effects`)
- **Hiding a part of a component made the timeline read the design again.** Found by the new guard scenario.

## Closed already

- Nothing on this area's list was done before.

## Not done, not confirmed

- **Needs C++ (a full build):** about three quarters of what is left of opening is FreeCAD working out the triangles
  of each body again (`ViewProviderPartExt::setupCoinGeometry` throws the saved ones away), and equal parts do not
  share them. Selecting: FreeCAD looks through the whole selection for every face added.
- Section on threads stays slow (5.8 s for 200): the booleans themselves.
- Hiding or showing half of a big design did not get clearly faster.
- How Fusion behaves with a box over thousands of faces is not confirmed.
- Not measured: a real graphics card, Windows, VR with a big assembly.

## Tests run

On the code with all of `develop` merged in (f314a62aae: huge meshes, AI sheet metal, Selection Tools). In the selection box
both had mended the parts of a moved component; `develop`'s way was kept.

- Scenarios, all PASS: big_assembly_work (12), draw_cache_pictures (22), selection_box (47), selection_box_components (6),
  selection_filters (76), selection_dialogs (37), selection_other (30), selection_sketch (19), selection_tools (22),
  seam_lines (39), seam_point_picks (18), inspect_section (85), hunt_section_components (13), display_effects (57),
  display_effects_cut (8), display_effects_safe (48), ai_display_settings (15), ai_tools_gui (37), ai_bridge (44),
  misc_capture (25), navbar_display (72), navbar_viewports (58), mesh_big_steps (33), mesh_big_view (80),
  mesh_erase_section (56), mesh_curvature_map (21), mesh_region_groups (46), inspect_analysis_components (29),
  inspect_analysis_zebra (75), neon_bodies (68), neon_scene (71), neon_panels (68), book_components_active (95),
  components2_marker (209), components2_move (349), component_color_copies (20), browser_opacity_hover (46),
  browser_multi_select (86), polish2_timeline_groups (50), timeline_browser (92), timeline_hunt_gaps (75),
  layout_items_released (14), appearance_material_edit (34), configurations_assembly (26), configurations_table (37),
  perf_big_model (33), hunt_inspect_components (34), hunt_look_careless (324), hunt_undo (119), video_close_hunt (22),
  vr_app (439), vr_menus (311), vr_pointer (42).
- **Red, and just as red on plain `develop`, run here to compare** (not touched): `look_unchanged` and `neon_switch` ("looks as
  before", 0.60 to 0.65 % of the pixels: the pictures to compare with are older than a change on `develop`, it seems), and the unit
  files test_advice_readings_freecad, test_exchange_formats_freecad, test_left_geometry_freecad.
- Unit: `Ran 7508 tests in 1401 s (557 files, 4 at a time)`, failed: those three, test_ai_docs_contract, test_ai_wire. Since
  then test_ai_wire is mended (my tool's text was 251 characters too long).
- **For the parent after merging**: run `python3 tools/fission180/make_ai_docs.py` (6 checks of test_ai_docs_contract are red until
  then; tried here: 59 passed with test_parity; the pages are not committed) and `python3 tools/fission180/parity.py`.
- Two scenarios were flaky before the merge, both the test's fault, both mended: `display_effects_safe` (its three other
  Fissions covered each other on one screen; one after another now, 4 of 4) and `navbar_display` (did not wait for the camera).
- "The rims of 176 holes found again" (allowed 25 s) is missed on this machine now and then, on `develop` as well (31.8 and
  21.7 s; this branch 34.8 and 22.4 s, run in turns).
- The times in the table were measured before the merge. Measured again on the merged code, in turns, while the machine was
  about half as fast (2000 parts, plain `develop` -> this branch before the merge -> after it; mean of two, `develop` once):
  opening 51.5 -> 20.7 -> 22.8 s, orbit 560 -> 271 -> 277 ms, hover 585 -> 295 -> 310 ms, section on
  6.3 -> 2.0 -> 2.2 s. The merge cost nothing that can be told from the noise.
- Not run: golden and headless suites, `xr_check.sh`, the other scenarios.

New scenarios: `big_assembly_work` (counts the work instead of timing it), `draw_cache_pictures`, `selection_box_components`.
Changed: the harness and the Quest check compare the timeline with `doc_epoch.key(eyes=False)`, as the timeline does.

## For lessons.md

- Never watch `slotChangedObject` with `Gui.addDocumentObserver`: asking for the object of a view provider that is still being
  built crashes FreeCAD. Watch the App document instead.
- An object's own `Shape` is read-only: `shape.transformed(matrix)`, not `shape.Placement = ...`.
- `shape.Faces` builds a Python object for each face: to count, use `shape.countElement("Face")`.
- A design saved without the window opens with every part hidden: make test designs in the window.
- A `SoGLRenderAction` made inside a drawing takes its cache context from that drawing's state
  (`SoGLCacheContextElement.get(action.getState())`), never from the view: a saved picture has a context of its own.
- Test Fissions started side by side on one screen cover each other: one after another.
- A speed test must check that the thing was done: the first box timings were fast because nothing was picked.
- Guard speed by counting work (calls, reads, booleans), not with a clock.

## Change list

- Big assemblies turn, zoom and pan more smoothly.
- A design with 2000 parts opens in less than half the time.
- Pointing at, clicking and hiding parts is quicker in big designs.
- Section Analysis switches on and off about twice as fast in assemblies.
- A selection box finds imported parts inside components, and parts of components you moved.
- A selection box no longer picks things in hidden components.
- A box round very many parts selects them as whole bodies instead of freezing the window.
