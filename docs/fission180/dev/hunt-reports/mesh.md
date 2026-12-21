# Mesh hunt (2026-12-21)

Every fix below had a check that failed first. The checks: `Fission180Tests/headless/mesh_hunt2_check.py`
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

## Speed

A ball of 1,001,112 faces (the sandbox, 4 cores, up to 3 runs side by side). Before / after, seconds:

| Action | before | after |
|---|---|---|
| Repair, Close Holes | 15.6 | 2.3 |
| Repair, Stitch and Remove | 25.7 | 2.1 |
| Smooth | 8.6 | 3.1 |
| Plane Cut, Split Body | 12.5 | 7.5 |
| Remesh, Adaptive | 94 | about 15 |
| Reduce, Tolerance 0.05 mm | 41 | about 15 |
| Shell | 14.7 | 11 |
| Insert a 3MF (reading, unit, report) | 19.5 | 5 |
| Insert an STL / OBJ | 0.4 / 1.2 | 0.4 / 3.4 (it looks for faces FreeCAD cannot read) |

At 99,904 faces everything but Convert Mesh and Combine takes under 5 s.
