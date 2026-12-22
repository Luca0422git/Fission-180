# Mesh bodies of millions of triangles (2026-12-22), branch `next/mesh-speed`

Two lists: drawing and picking (merged as 5a5322a649), then the mesh tools, Convert Mesh, undo and memory.

All numbers are **processor time of the window's thread in ms, before -> after**, unless they say otherwise: 4 cores shared
with six other helpers, a software renderer, so elapsed times wobble. "Before" of the second list is 5a5322a649. The mesh is a
ring with waves in it. Nothing here was measured on a real graphics card or on Windows.

## Where the code is

| File | What it does |
|---|---|
| `mesh_fast.py`, `mesh_fast_core.py` | A mesh body of 20,000 triangles or more is drawn from one buffer on the graphics card, in small pieces |
| `mesh_near.py`, `mesh_near_core.py` | Which faces a brush, a window or a click takes: only the pieces near it are looked at |
| `mesh_edit_core.py` | The state Direct Edit works on is numpy arrays from 5,000 faces up |
| `mesh_progress.py`, `mesh.aside` | A long step's own numbers are worked out beside its window: the bar moves, Cancel counts at once |
| `undo_fast.py`, `timeline_ops._note_suppressed` | Undo and Redo put a mesh step's result back without working it out again |
| `memory_back.py` | Hands freed memory back to the computer (Linux; Windows does it by itself for blocks this big) |

## 1. Drawing (first list)

| | 100k | 1M | 4M | 8M |
|---|---|---|---|---|
| First frame | 62 -> 110 | 4891 -> 318 | 23116 -> 1204 | 51295 -> 740 |
| Open the file and draw it | 559 -> 525 | 5923 -> 2099 | 30457 -> 6341 | 69150 -> 13194 |
| One frame while turning | 28 -> 24 | 274 -> 176 | 1160 -> 471 | 2511 -> 952 |
| Pointer moves over it | 13 -> 2 | 148 -> 4 | 917 -> 12 | 2251 -> 14 |
| Click | 107 -> 45 | 1311 -> 399 | 6462 -> 1178 | 13847 -> 1777 |
| Make see-through | 269 -> 23 | 3941 -> 231 | 17559 -> 476 | 54373 -> 973 |

## 2. Picking faces in the mesh tools

No Python list of every triangle is made for a move or a click any more. 4M has no "before": see "Not measured".

| | 1M | 4M, after |
|---|---|---|
| Direct Edit opens | 9243 -> 2207 | 9269 |
| First paint click / the next | 1108 -> 189 / 1089 -> 169 | 519 / 592 |
| Paint stroke of 10 moves | 10717 -> 1084 | 3139 |
| Grow / shrink | 2099 -> 195 / 1986 -> 201 | 815 / 717 |
| Window round a tenth of the view | not done after 8 minutes -> 550 | 1641 |
| Window round everything | not done -> 884 | @WALL4 |
| Delete / take the last edit back | 12186 -> 1006 / 9359 -> 1187 | 4042 / 4466 |
| Smooth the picked faces | 13336 -> 842 | 5392 |
| Create Face Group | 12771 -> 1648 | over 5.7 GB: stopped |
| Expand to connected faces | 8101 -> 403 | not reached |
| Erase and Fill opens / first click / second | 3656 -> 1346 / 12810 -> 3394 / 17448 -> 3835 | @ERASE4 |
| Generate/Combine Face Groups open / first click | 3666 -> 3045 / 2451 -> 1499 | @GROUP4 |
| Memory at the end | 3339 -> 850 MB | |

## 3. Steps, Convert Mesh, Cancel

At 1M. "Stuck" is the longest time the window did not answer (elapsed, on the busy machine).

| | Before | After | What is left |
|---|---|---|---|
| Reduce, preview | 21542 | 16763 | FreeCAD's `decimate`, six calls of up to 5 s |
| Remesh, preview | 12446 | 7011 | one `decimate`, 5 to 9 s |
| Smooth, preview | 5800, stuck 6.2 s | 1539, stuck 2.2 s | |
| Repair, preview | 9867, stuck 6.8 s | 7792, stuck 3.4 s | FreeCAD's `removeDuplicatedFacets`, `fixSelfIntersections` |
| Combine of two such bodies | never finished: 9.5 GB, killed | 13374, stuck 7.5 s; about 4.5 minutes beside the window, Cancel works | the exact combine itself |
| Convert Mesh, 100k faces | 220.7 s, stuck 180 s | 105.4 s, stuck 115 s, 4.1 GB | OpenCASCADE builds one solid of 100,000 faces in one call |

- **Combine** looked for touching faces in plain Python every time, even when the exact way had the answer.
- **Convert Mesh** checks the mesh in the background when its dialog opens, makes each flat face once (it made all of them again
  each round), and every part can be cancelled: "Cancelled: the mesh was not converted." More than 150,000 flat faces is refused
  with what to do (Reduce first): a face takes about 32 KB, a million of them more than 30 GB.
- **What still blocks the window for more than 1 s is FreeCAD's or OpenCASCADE's own compiled code** (the table's last column). It holds
  Python's lock, so no thread helps; Cancel counts between two calls. Only a compiled patch could change it (a 4-hour build).

## 4. Undo, redo, the timeline

Smooth > Scale > Reverse Normal on 1M faces.

| | Before | After | Steps worked out again |
|---|---|---|---|
| Edit the first step | 7945 | 2090 | 3 -> 3 (each once) |
| Undo / redo that edit | 4155 / 10160 | 833 / 813 | 3 -> 0 |
| Suppress the first step | 1516 | 1993 | 3 -> 3 |
| Undo / redo of Suppress | 4716 / 3981 | 856 / 2214 | 3 -> 0 |
| Unsuppress | 8053 | 6891 | 3 -> 3 |
| Redo of Reduce / Repair / Smooth alone | 21427 / 10075 / 4463 | 143 / 392 / 529 | 1 -> 0 |
| Save / open | 11765 / 5014 | 11645 / 6209 | not touched (FreeCAD's compression) |

Suppress, save and open differ by less than the runs do from each other.

## 5. Memory

- After closing that design: 2104 -> 900 MB (660 is the empty program). Six rounds of open and close do not grow: there was no
  leak, the C library kept the freed blocks.
- **FreeCAD's own copy for drawing stays.** It is 22 MB of the 1M body's memory: 6 for the points, 16 for the triangles. Emptying it
  would save 2 % and risks a wrong picture, because our drawing, picking and FreeCAD's own tools read it.
- Drawn and settled at 1M: about 1083 MB with our drawing, 904 with FreeCAD's. The difference is our buffer, which this software
  renderer keeps in ordinary memory; on a real card it should be in the card's. Not confirmed.

## Tests

| Test | What it bounds | Fails without the change |
|---|---|---|
| `test_mesh_fast_core`, scenario `mesh_big_view` | pieces a pick looks into, nothing rebuilt by a new colour | yes (each part switched off in turn) |
| `test_mesh_near_core`, `test_mesh_direct_paint_work`, scenario `mesh_big_pick` | faces looked at per move; no whole reading of the mesh | see the final report |
| `test_mesh_big_work_freecad` (27 checks) | steps worked out on Undo/Redo, searches in Combine, faces made in Convert, Cancel in each part, the AI's Direct Edit | yes: 14 of its checks fail or stop on 5a5322a649 |
| scenario `mesh_big_steps` | a real Esc in each of Convert Mesh's two windows | the second window: new check |

## Not measured, not done

- **The old code at 4M**, for the mesh tools: at 1M it was already minutes per window, and its Combine took 9.5 GB and was killed.
- Create Face Group at 4M went over 5.7 GB and was stopped by the bench's own limit: it may need 6 GB or more.
- Reduce, Remesh, Repair, Smooth, Combine and Convert Mesh at 4M.
- Memory given back on Windows: nothing is done there, on the belief that it returns such blocks by itself.
