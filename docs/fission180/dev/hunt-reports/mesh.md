# Mesh hunt (2026-12-21)

Every bug below was reproduced before it was fixed. Most had their check written first and seen to fail; the speed fixes, `scan` and
`once` were measured first and their checks written with the fix. The checks: `Fission180Tests/headless/mesh_hunt2_check.py`
(run by `unit/test_mesh_hunt2_freecad.py`, one FreeCAD process per case), `unit/test_mesh_files_core.py`,
and the window scenarios `mesh_careless` and `mesh_in_component`.

## Fixed

| What went wrong | How to see it | Cause | Commit | Check |
|---|---|---|---|---|
| A 3MF plate came in without its copies; parts made of components lost copies and their place; leftovers the file only keeps came in; a mirrored part came in inside out | A plate with one object placed twice: 1000 of 2000 mm3 | FreeCAD's 3MF reader. Fission reads 3MF itself now (`mesh_files_core.py`) | 3c25e8f3 | `files`, `test_mesh_files_core` |
| An OBJ face of more than four corners kept one triangle (the ends of every cylinder out of Blender); an OBJ with a fourth number per point was "no triangles" | A prism with eight-sided ends | FreeCAD's OBJ reader. Such files are read by Fission | 3c25e8f3 | same |
| A mesh body in a component that was moved: exported, printed, combined, cut, picked and converted as if the component had not moved | Move the component 50 mm up, export: the file has it at 0 | `mesh.global_mesh` left the component's place out | 3c4f2519 | `components`, scenario `mesh_in_component` |
| Insert Mesh ignored the active component, Convert Mesh put its solid in the design's root | Activate a component, insert | never asked | 3c4f2519 | `mesh_in_component` |
| Repair deleted a small part beside a detailed one without a word | A 3 mm cube beside a 44,700-face ball | "Tiny shell" counted faces only; it looks at the size too now, and says how many pieces went | b0736528 | `repair` |
| One part of two inside out: Repair left it so, and nothing said so | Two cubes, one flipped: volume 0 | Only the whole body's volume was looked at | b0736528 | `repair` |
| Convert Mesh of a file with several parts gave an invalid solid, without a word | Two cubes in one STL | All faces in one shell. Now one solid per part, with its hollows | b0736528 | `convert` |
| Smooth of a coarse box made it 750,000,000,000 mm3 | A 12-face cube, Smoothness 0.5 | Putting the volume back along the normals blows up on a collapsed body | b0736528 | `smooth` |
| Remesh of an inside-out ball: 14 times as big | Flip a ball, Remesh | The volume was put back with the wrong sign | b0736528 | `remesh` |
| Remesh / Reduce Uniform of a body with thin walls came back open, a third of it gone | A hollow ball, 1 mm walls | The even faces were bigger than the walls. The result is checked, finer faces tried, else the Adaptive way | b0736528 | `remesh` |
| Plane Cut of an inside-out body: the cut's face turned the other way | Flip a cube, cut it | The fill always faces out | b0736528 | `cut` |
| Reduce with a huge Tolerance did nothing | Tolerance 1e9 | Everything decimated away, so the original was kept | b0736528 | `remesh` |
| An STL with corners that are no numbers was taken in; later tools failed on it | one NaN | not looked at | b0736528 | `read` |
| An STL cut short (a broken download): "holds no triangles" | cut the file | FreeCAD reads none. The whole triangles come in now, and it is said | b0736528 | `read`, `mesh_careless` |
| Repair of faces of no area: a raw C++ error | one empty face | FreeCAD crashes on an empty mesh | b0736528 | `repair` |
| Split Body or Separate that can no longer be done kept showing the old halves; suppressed, two empty rows stayed in the browser | Split, then move the plane off the body | The pieces kept what they had | 0ace80df | `pieces`, `mesh_careless` |
| Generate Face Groups, Accurate: a hole in several strips, never a ball, and frozen for minutes on a fine ball | A 99,904-face ball | FreeCAD's cylinder search. New steps use Convert Mesh's fitting; saved steps keep their groups (`GroupsVersion`) | b26903d1 | `groups` |
| Convert Mesh fell back to the slow sewing because of one region that was not quite flat | A 19,800-face ball: 26 s of sewing | Now that region stays triangles | e6fb90c7 | timed |
| Insert Mesh said nothing about a mesh 0.02 mm or 20 m big | An STL made in metres | It now asks about the Unit Type | e6fb90c7 | `mesh_careless` |
| Convert Mesh of a noisy scan gave up a big flat face because of a sliver beside it | A 22,434-triangle plate with 0.01 mm of noise: 13,482 faces, 67 s; now 2,577 faces, 11 s | An edge that could not be made blamed both its faces; now the smaller one | af6b35c1 | `scan` |
| There was no Scale for mesh bodies, and Move/Copy ignored a click on one without a word | MESH > MODIFY | New step **Scale Mesh** (Uniform / Non Uniform, what stays in place); SOLID > Scale opens it for a mesh body; Move/Copy says where a mesh body is moved | 68b679d7 | `scale`, `mesh_careless` |
| OK after a Preview worked everything out a second time | Remesh of a million faces: 15 s again | Every touched step was computed again. Now only when its values or bodies changed | 5a5b2ef1 | `once` |
| Repair of a flat sheet said "it can be printed or converted" | Two triangles, Close Holes | A sheet closed on itself counts as closed. It is said now, and Convert refuses it plainly | bb072c52 | `repair` |
| **The whole program crashed** when a mesh tool was started with a Zebra (or another surface analysis) on the mesh body. In `develop` since 3b1c4160, not in a release | Zebra on a mesh, then Smooth | `mesh.facing` asked the empty mesh of a step just made for its first face | 991ebe10 | `empty`, scenario `meshinspect2_inspect` (crashed on `develop` too) |
| A 3MF in micrometres came in 1000 times too big (a note said to scale it by hand) | a 3MF with unit="micron" | Unit Type has no micrometres; turned into mm as it is read now. The golden model `export_report_imports` expected the note: changed | bb072c52 | `test_mesh_files_core` |
| Plane Cut a hair under the top made a second body of no volume | Split Body at 4.9999999 of 5 mm | The limit was finer than a mesh's own numbers | bb072c52 | `cut` |

## Speed

A ball of 1,001,112 faces (the sandbox, 4 cores, up to 3 runs side by side). Before / after, seconds:

| Action | before | after |
|---|---|---|
| Repair, Close Holes | 15.6 | 2.3 |
| Repair, Stitch and Remove | 25.7 | 2.1 |
| Smooth | 8.6 | 3.1 |
| Plane Cut, Split Body | 12.5 | 7.5 |
| Remesh, Adaptive | 94 | 17 |
| Reduce, Tolerance 0.05 mm | 41 | 15 |
| Shell | 14.7 | 11 |
| Erase and Fill | 20 | 9 |
| OK after a Preview | as long as the preview | no working out |
| Insert a 3MF (reading, unit, report) | 19.5 | 5 |
| Insert an STL / OBJ | 0.4 / 1.2 | 0.4 / 3.4 (it looks for faces FreeCAD cannot read) |

At 99,904 faces everything but Convert Mesh (Faceted: about 40 s) and Combine (about 10 s, with its
bar and Cancel) takes under 5 s. In the window a click on a million-face body takes 3 to 8 s; about
half of that is FreeCAD drawing it again (here without a graphics card).

## Found, not fixed

- **Convert Mesh, Faceted, of 100,000 triangles takes about 40 s**: OpenCASCADE making 100,000 faces. The
  dialog warns first. Not something Python can speed up.
- **Scans with heavy noise (0.03 mm at 0.7 mm triangles, 0.1 mm at 1.5 mm) still convert to flat
  triangles** after about 20 s of trying: the noise folds the surface over itself and the fitted solid is not
  valid. The result is right, only not smooth. Smooth or Remesh first helps.
- **Move/Copy does not move mesh bodies** (Fusion's does). The arrows are in the Insert Mesh dialog; Move/Copy
  now says so. A step of its own would be the next thing to build.
- **The AI tools have no Scale Mesh yet** (they can insert at another unit).
- Bambu / Prusa project files: modifier and "negative" parts come in as ordinary bodies (what they are is only in
  the slicer's own settings file inside the 3MF).
- Drawing a big mesh again (FreeCAD's C++): needs a full build.

## Not reproduced

- Nothing from the first hunter's list: all four bugs and the slowness were real and are fixed above.

## For the parent

- The documentation examples (headless) had 6 failures when last run here (2 merges of `develop` ago): `get_sketch`,
  `sketch_constraint`, `sketch_dimension`, `set_parameter`, `cam_post` and `sketches.md`. None is about meshes: their answers
  changed with other hunters' work and the pages want recording again.
- `docs/fission180/parity/mesh.md` has the new rows (Scale Mesh, face groups, Repair's small pieces).
- A lesson worth keeping: **FreeCAD's 3MF and OBJ readers drop things without a word** (copies, components, faces of more than
  four corners): count volume and faces against the file, not only "it opened".
- A lesson worth keeping: a mesh in a component needs `mesh.global_mesh` / `mesh.global_placement`; `obj.Placement` alone is
  its place in the component.

## Tests run

On the branch with `origin/develop` merged (the last merge brought 42 commits; what ran after it is marked *):

- * All unit tests that need no FreeCAD, 4 parts: `Ran 1417 / 1319 / 2198 / 1395 tests ... OK`.
- Unit tests with FreeCAD (`test_mesh*`, `test_insert*`, 24 modules): all OK. `test_mesh_hunt2_freecad`: 14 cases, 97 checks.
- `golden summary: {'pass': 720, 'xfail': 2}`, all passed (the first run failed on the micrometre note, see above).
- `headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing`; `agent summary: 81 checks, 0 failed`; `rebuild summary: 6 parts,
  178 checks, 0 failed`; `rebuild-mcp summary: 15 checks, 0 failed`; `recognize summary: 71 parts, 0 failed`.
- `docs summary: 259 items, 6 failed` (see "For the parent").
- Window scenarios, 32 of mesh, export, print and section: 31 passed and `meshinspect2_inspect` failed (the crash above); it passes
  since the fix (85 checks). * `mesh_careless` (110), `mesh_in_component` (24) and `meshinspect2_inspect` (85) once more after the last merge.
- Because Move and Scale were touched: `bodies_move`, `modify2_scale`, `move_pick_direction`, `components_move`, `shell_draft_scale`,
  `surface4_move_mirror`, `body_pick_hover`: all passed.
- `check_waits: fixed waits 0 (allowed 0)`.
- Not run: the simulation benchmarks, the smoke test, and scenarios outside this area.

## Change list

- 3MF files come in complete: every copy on the plate, parts made of parts, each in its place.
- OBJ files with many-sided faces (for example from Blender) come in without holes.
- A broken or cut short STL brings in what is there and says what was wrong.
- Insert Mesh asks about the Unit Type when a mesh is very small or very big, and puts the body into the active component.
- New: MESH > MODIFY > Scale Mesh.
- Mesh bodies in a moved component are cut, combined, converted, exported and printed where you see them.
- Repair no longer deletes small parts beside big ones, and turns each part of a body the right way round.
- Convert Mesh makes good solids of files with several parts, and keeps the big faces and holes of noisy scans.
- Smooth, Remesh, Reduce and Plane Cut keep a body's volume where they did not (coarse, thin-walled and inside-out bodies).
- A Split Body or Separate that no longer works shows the whole body instead of old pieces.
- Generate Face Groups (Accurate) makes one group of a hole or a ball, and no longer freezes.
- Meshes of a million triangles: Repair 7 to 12 times as fast, Remesh 5 times, Smooth and Reduce about 3 times; OK after a preview is
  at once.
