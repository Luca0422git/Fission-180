# From a scan to a real part (helper report, 2026-12-22, branch `parity/mesh-tools`)

## Next

Nothing half done. If someone goes on, best first:

1. Sizes read from a scan are its own (60.0007, 9.9998, 2.0066 mm). Offering the round ones (60, 10, 2) as the user's
   choice would save typing.
2. Convert Mesh leaves a scan's small rounded edges sharp and says so; it could offer the Fillet itself (one click on an
   edge already puts a whole chain back).
3. A noisy scan of a soft form (nothing flat or round) still becomes one flat face per triangle: Organic is offered.
4. A colour map of how far a rebuilt part is from the scan (now: a section through both).
5. For the parent, after merging, in this order: `python3 tools/fission180/parity.py`, then
   `python3 tools/fission180/make_ai_docs.py` (generated files, not committed here; the texts of `start_rebuild`,
   `describe_reference`, `inspect_mesh` changed). The recipe mesh-to-solid.md part 4 was left to the parent.

## Third list: scans as they come in real life

The scan tried: a bracket 60 x 40 x 35 mm with three 2 mm holes, a 10 mm bore, a fillet of 5, corners of 8 and edges
rounded by 1 mm; 170,775 triangles, 0.05 mm of noise, a 6 mm patch missing, standing askew. Made here, so its true
sizes are known. No scan of a real scanner was at hand.

| Step, by the connector or by clicks | before | now |
|---|---|---|
| inspect_mesh | "no big flat face, free-form all over" | says it is a noisy scan and that Convert Mesh finds its faces |
| Repair (closes the patch) | worked | the same |
| Convert Mesh | refused ("about 5 minutes"), or minutes and then triangles | 40 s: 15 true faces, the 2 mm holes at their size |
| start_rebuild | refused over 10,000 triangles | taken; 31 s; the plan has 10 steps, confidence 1: base, wall, bore, one 2 mm hole and its pattern, the fillets, a turn into place |
| the plan built and compared (a smaller such scan, 37,900 triangles) | | match 0.9997 with every face, then a size edited: every step rebuilds |

What Convert Mesh does with such a scan (from 8 degrees of tilt by noise, 5,000 triangles): takes the noise out while edges
stay sharp (bilateral normal filter, Zheng and others 2011), finds the big faces and the holes, leaves edges rounded by
only a few triangles sharp, as a person rebuilding a scan does, and says their radius and length. How Fusion treats noisy
scans is not confirmed.

| Also fixed | Cause | Check |
|---|---|---|
| The outside of a body was called a through hole (a lofted knob) | inside and outside were not told apart | `test_mesh_sides_core`: knob, cone, post, dome, bottle, ring, vase |
| "domes ... it cannot" in three tools | each had its own text; now one (`mesh_words.py`) | `test_mesh_ai` |
| Prismatic on 16,000 free-form triangles took 3.5 minutes, Cancel did nothing for long | sewing, and fitting where nothing fits | 9 s, and Organic is offered; Cancel within about a second, but for FreeCAD's last step (4 s): `mesh_convert_stop` |
| **Domes of any part standing askew came out as triangles** (clean files too) | the dome's rim crossed the ball's own seam | `mesh_fit_check` "askew domes" |
| **A clean plate came out 0.0006 degrees askew**, and no base was read from it at once | the holes' axes were averaged into the flat faces' direction | `rebuild_qa` "big mesh" |
| start_rebuild refused every mesh over 10,000 triangles | the limit was by count | a plate of 16,780 triangles: 2 s, a plan of 5 steps; a free form is refused in 1 s |
| Convert Mesh searched long for places where a mesh cuts itself (35 s for 16,780 thin triangles) | now the fitted solid is checked first | the same check |
| Specks of a scan's noise became bodies of their own | cut off where the noise folds over | 17 made-up scans (bracket, box, turned part, dome, step) |

How much noise it stands (made-up bracket 40 x 26 x 22 mm, triangles of 0.5 mm, four draws of the noise, three at 0.2):

| noise | what comes out | time |
|---|---|---|
| 0.05 and 0.1 mm | the right 14 faces every time; the 2 mm holes within 0.04 mm | about 20 s |
| 0.15 mm | right in 2 of 4; in the others one flat face per triangle, and it says so | 20 s, or 40 to 70 s |
| 0.2 mm | one flat face per triangle, and it says so | about 60 s |

Before the last round of work a scan of 0.15 mm once came out as a solid without its 7 mm hole, 3 mm off the scan, and
nothing said so. A solid whose faces lie far off the scan is now refused. The big scan above takes 40 s since then (it took
27 s): its faces are searched for more thoroughly.

New checks: `test_mesh_scan_core`, `test_mesh_sides_core`, `mesh_fit_check` (18 cases), `rebuild_e2e` "scan", scenarios
`scan_noisy_bracket` (Insert, Repair, Convert Mesh, Fillet, undo and redo) and `mesh_convert_stop`. `rebuild_qa` "big mesh"
asked for a refusal; it now asks for the 8 true faces, and for the refusal only of a free form.

Run on the code merged with `develop` (2026-12-22): 93 unit modules (mesh, insert, AI, recognize, rebuild) OK but
`test_ai_docs_contract`, which wants the generated pages of Next, 5; rebuild end to end 193 checks, 0 failed; mesh tools 83
calls, 0 failed; 21 window scenarios of this area PASS. `check_waits` names one, from `develop`: sketch_text_drag_lost.py line 48. Not run after this list: the full unit, golden and headless suites,
the other scenarios.

## How it was tried

Made-up scans of a bracket, a housing, a knob, a printed gear (24 teeth) and a face-like form, and the bracket
again noisy (0.05 mm), in inches, 50 m from the origin, inside out, with holes, with 39 specks beside it, as
STL, OBJ and PLY. Each went through the AI tools (section, fitted curves, extrude; Convert Mesh, then Press Pull
and Fillet on the solid); the steps a person does by hand through the real window.

## Built

| What | How to try it | The check |
|---|---|---|
| **Fit Curves to Mesh Section**: real lines, arcs, circles, ellipses and splines on the jagged line of a scan's section, joined end to end, smooth joints tangent. The section line becomes construction, so the new curves are what extrudes | MESH > Create Mesh Section Sketch, edit that sketch, CREATE > Fit Curves to Mesh Section, click a section line, OK | `test_mesh_section_fit_core` (radii known, noise, a notch, a hexagon stays one), scenario `scan_fit_section` (area 2231.97 mm2 worked out by hand) |
| **Move/Copy for mesh bodies**, a step in the timeline: triad, distances, angles, Create Copy, Center, Move to Ground, and for scans Flat Face (lies on the ground) and Side Face (turns to X or Y), both fitted through the noise | select a mesh body, M; or MESH > MODIFY > Move/Copy | `test_mesh_orient_core`, scenario `scan_stand_square` |
| **PLY files** in Insert Mesh, File > Open and the AI's import (Fusion takes none; scanner programs write them) | INSERT > Insert Mesh | `test_mesh_files_core` |
| **Section Analysis cuts mesh bodies** with a filled cut face, so scan and rebuilt part can be compared in one cut | INSPECT > Section Analysis | scenario `scan_section_compare` |
| **Copy and paste of a mesh body** (it did nothing) | Ctrl+C, Ctrl+V | `scan_section_compare` |
| AI connector: `fit_mesh_section`, `mesh_modify` kind `move`, `import_file` reads PLY and says size, odd units and far from the origin | | headless `mesh_tools` (83 calls) |

## Fixed

| What went wrong | Cause | Check |
|---|---|---|
| **Convert Mesh of a noisy scan gave one face per triangle**: the bracket 17,513 faces after 66 s | faces a few hundredths of a degree off square, so its fillet touched neither of them; its face was refused because the noise had given the border's triangles to the flat faces; folded triangles round the holes | `mesh_fit_check` "bracket scan": 14 faces in 3 s |
| **Convert Mesh of a knob: 3,226 faces, 39 s** | its flat top was taken for part of the round at its edge (all its corners lie there), and a flute with the seam of its cylinder across it came out inside out | `mesh_fit_check` "knob": 50 faces, 9 s |

After merging `develop`: its new reading of meshes with true round faces reads this branch's fitted domes too, but as 80
revolves (162 steps). `recognize.py` now folds equal turned bosses and cuts into one revolve and a pattern, as it does for
extrudes and holes: the plate of 80 domes is 5 steps, built and compared: match 1, all 86 faces. Two checks that
expected "no plan" ask for this plan now (`mesh_tools`, `ai_mesh_relic`).

## Convert Mesh, what comes out now (Prismatic)

| | faces | the volume against the true part's | Press Pull 2 mm, then Fillet 0.5 mm on the bottom |
|---|---|---|---|
| bracket | 14 | exact | both work |
| bracket, noisy | 14 | 0.03 % | both work |
| housing | 39 | exact | both work |
| gear | 207 | 0.1 % | both work, 2 s and 10 s |
| knob | 50 | 0.01 % | Press Pull works, 4 s; Fillet refused, in words, at 4 of 32 edges |
| face, Prismatic | 16,020 | the mesh's own | nothing flat to pick; 9 s (was 3.5 minutes); Organic is the one for it |
| face, Organic | 144 | 0.1 % off the mesh | nothing flat to pick; 64 s |

(Some small flat faces stay on the gear and the knob beside the round ones: 65 and 21.)

Faceted (bracket): 668 faces, Press Pull and Fillet both work.

## Closed already

Very small and very big files are asked about; inside out, holes and many shells are named with what to do.

## Not done, not confirmed

- help.autodesk.com does not open from here. Fit Curves to Mesh Section follows what search engines quote of it and
  productdesignonline.com: Fit Curve Type, closed spline / circle / ellipse, Spline Fit Tolerance, the largest deviation.
  How Fusion picks an open piece is not confirmed (here: two clicks). "Lines and Arcs" is ours. Fusion shows the command
  only when the sketch holds a section; here it is always in the menu and says what is missing.
- That Fusion's Move/Copy and Section Analysis take mesh bodies is from forum threads, not from its help.
- Measure on a mesh body's points: not built, and not confirmed for Fusion.
- The Fit Tolerance box shows small values in micrometres (FreeCAD's box, as in every dialog).
- Section Analysis draws no cut face on a mesh that is not closed.

## Tests run

- Unit: `Ran 7089 tests ... FAILED (failures=7, errors=1, skipped=24)`. One of them (a new example without its recorded
  answer) was put right after that run. The other seven are the generated files: made for a try, in the order above,
  `test_ai_docs_contract`, `test_ai_docs_library` and `test_parity` are all OK; then put back.
- Golden: `{'pass': 720, 'xfail': 2}`.
- Headless: `1118 calls, 0 failed, 225 tools called, 0 missing`; agent 81 checks, 0 failed; rebuild 15, 0 failed; recognize
  71 parts, 0 failed. Docs examples `260 items, 2 failed`: both this branch's (an answer worded anew, a new example);
  recorded, then those two run again: `2 items, 0 failed`.
- Window, 32 scenarios, all PASS: mesh_big_files, mesh_big_steps, mesh_careless, mesh_curvature_map, mesh_direct_tab,
  mesh_edit_reopen, mesh_in_component, mesh_plane_cut, mesh_print, mesh_reduce_remesh, mesh_region_groups, mesh_repair,
  mesh_scan_probes, mesh_scan_tools, mesh_separate_combine, progress_windows, scan_fit_section, scan_section_compare,
  scan_stand_square, sketch_move_dialog, sketch_scale_dialog, book_modifyc_section, components2_copy, export_formats,
  export_print, export_report, files_insert_3mf_unit, insert_mesh, insert_reopen, inspect_section, move_speed,
  surface4_move_faces. `check_waits` 0. The other scenarios were not run here.

After the last merge of `develop` (its FBX, USD, SAT and DWG beside this branch's PLY), on the merged code:

- Window: 23 scenarios of this area again, all PASS (the scan_*, mesh_*, insert, export, section, copy ones and
  ai_mesh_relic, ai_mesh_repair). Mesh conversion tests (5 modules) and 14 unit modules OK. The full unit and golden runs were
  before that merge and were not repeated.
- Headless: `1144 calls, 3 failed`, docs `272 items, 29 failed`, agent `212 checks, 5 failed`; recognize 71 parts and rebuild, 0
  failed. The same run on plain `develop`: `3 failed`, `28 failed`, `5 failed`, the same ones (sketch_autoconstrain, answers worded
  anew and not recorded, a construction plane on a sketched line). The one more is the recipe under Next, 5.

## Change list

- Convert Mesh turns noisy 3D scans into clean solids: flat faces and holes at their true sizes, small rounded edges left
  sharp for you to fillet, and it says so.
- Rebuild with Timeline takes scans and big meshes of parts (it refused more than 10,000 triangles).
- Convert Mesh keeps domes round on parts that stand at an angle.
- Convert Mesh is much faster on sculpted shapes, offers Organic for them, and Cancel stops it.
- An AI no longer calls the outside of a round part a hole.
- New: Fit Curves to Mesh Section turns the outline of a scan into lines, arcs, circles and splines you can extrude.
- New: Move/Copy works on mesh bodies, and can stand a scan square: click a flat face, then a side.
- New: Insert Mesh opens PLY files.
- New: Section Analysis cuts mesh bodies too.
- Copy and paste work on mesh bodies.
- Convert Mesh recognises the true faces of noisy scans, and of round parts with a flat top.
- Exporting big meshes is about three to five times faster and can be stopped.
- Esc and Cancel stop every progress window without FreeCAD's question.
- An AI reads a scanned plate of equal domes as one dome and a pattern, in five steps.
- Copying a mesh body into another design, or cutting it, is refused in words (not built).
