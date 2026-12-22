# Mesh bodies of millions of triangles (2026-12-22), branch `next/mesh-speed`

Two lists: drawing and picking (merged as 5a5322a649), then the mesh tools, Convert Mesh, undo and memory.

All numbers are **processor time of the window's thread in ms, before -> after**, unless they say otherwise: 4 cores shared
with six other helpers, a software renderer, so elapsed times wobble. "Before" of the second list is 5a5322a649. The mesh is a
ball with waves and noise, like a scan. Nothing here was measured on a real graphics card or on Windows.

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
| Window round everything | not done -> 884 | not reached |
| Delete / take the last edit back | 12186 -> 1006 / 9359 -> 1187 | 4042 / 4466 |
| Smooth the picked faces | 13336 -> 842 | 5392 |
| Create Face Group, in Direct Edit | 12771 -> 1648 | over 5.7 GB: stopped |
| Create Face Group, the command: opens / click / OK | 3214 -> 1394 / 7396 -> 2801 / not measured | 5781 / 7401 / 2160 |
| Expand to connected faces | 8101 -> 403 | not reached |
| Erase and Fill opens / first click / second | 3656 -> 1424 / 12810 -> 2498 / 17448 -> 2772 | 6044 / 11087 / 12772 |
| Generate/Combine Face Groups open / first click | 3666 -> 3045 / 2451 -> 1499 | 9968 / not reliable (that click may have been a lost one) |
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
| Uniform remesh, preview | 14619 | 2956, stuck 2.4 s | |

- **Combine** looked for touching faces in plain Python every time, even when the exact way had the answer.
- **What still blocks the window for more than 1 s is FreeCAD's or OpenCASCADE's own compiled code** (the table's last column). It holds
  Python's lock, so no thread helps; Cancel counts between two calls. Only a compiled patch could change it (a 4-hour build).

### Convert Mesh

One window over the whole conversion; Esc in it stops everything ("Stopped: nothing was converted"). Its numbers, a scan's
cleaning included, are worked out beside the window (`mesh_fit.beside`).

| | Before | After |
|---|---|---|
| Free form, 100k triangles (processor) | 220.7 s, stuck 180 s | 57 s, 3.3 GB |
| Free-form scan, 16,020 triangles (elapsed) | 299 s | 25.5 s |
| Cancel pressed at 1M | 18 s until it stops | under 4 s |
| Looking for crossing faces at 1M | 6.1 GB | 2.1 GB (looked at in portions; the same pairs in the same order) |
| Free form, 1M | out of memory (stopped at 5.7 GB) | refused after 198 s, 2.7 GB: "too many to work with", Reduce first |
| 4M | the same | refused at once, before anything is read |
| 1M reduced to 21,742 faces, then converted (elapsed) | over 4 minutes for the first of up to 10 tries | 37 s, valid |
| **4M reduced (32 s, 1.4 GB) to 77,174 faces, then converted** | refused: not watertight | 155 s, valid, 77,160 faces |

Refused with what to do: more than 1,000,000 triangles (`MOST_TRIANGLES`), more than 150,000 flat faces (`MOST_FLAT`; a face takes
about 32 KB, so a million of them over 30 GB).

**The way the refusal names has to work, and did not**: at 4M, Reduce left two faces lying back to back, so the body was not closed
and Convert Mesh refused it again. They are taken off now (`mesh_core.without_flaps`). And of a free form reduced to 21,742
triangles the fitting tried to sew 16,443 faces for 13 round ones that were chance; it now goes straight to flat faces
(`mesh_fit._hardly_round`: over 5,000 faces and under 0.5 % of the area round).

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

## 5. Bugs met on the way, fixed

- **A quick click on a busy window opened Select Other** or was lost: the timer of the long press fired before the waiting release
  was read. 18 of 24 clicks lost in the forced test, 0 now (`selection_core.look_again`).
- The AI's Direct Edit failed on bodies of 5,000 faces and more (`EditState.as_lists`).
- **Unstitch refused OK** with "This cut would remove the whole body" (since ca5256d382): a surface body left counted as nothing left.
- Unstitch, and the other SURFACE dialogs, meshed each picked face again from a copy: 14 s -> 2 s to open on a plate with 200 holes.

- **Reduce to a Face Count or a Proportion missed it on a big rough mesh**, and what it left was damaged: FreeCAD's decimation gives up.
  It takes the first nine tenths now, our own reducer the rest (`mesh._to_count`; the hidden `ReduceVersion` 2 of new steps).

  | Asked for 20,000 | Before | After |
  |---|---|---|
  | 1M | 21,742 faces, over 1.6 mm off, 4 % smaller, 18 s | 20,000, within 0.1 mm, 8 s |
  | 4M | 77,174, 32 s | 20,004, within 0.1 mm, 33 s |
- **Erase and Fill with Uniform made slivers, 10 to 20 times too many**: at 1M a patch of 157,755 faces is now 4,535 even ones (5.5 s,
  was 3.1), one of 1,282,870 is 16,642 (19 s, was 9). `FillVersion` 2 of new steps, `even` of new Direct Edit edits.
- A step or an edit saved before has none of these marks and rebuilds exactly as it did.

## 6. Memory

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
| `test_mesh_near_core`, `test_mesh_direct_paint_work`, scenario `mesh_big_pick` | faces looked at per move; the mesh read once | yes: 51 readings instead of 1 without the kept one |
| `test_mesh_big_work_freecad` (52 checks) | steps worked out on Undo/Redo, searches in Combine, faces made in Convert, Cancel in each part, a scan's parts, the AI's Direct Edit | yes: 14 checks fail or stop on 5a5322a649; Erase and Fill's two with its thread taken out |
| `test_mesh_boolean_core` `Portions` | pairs of faces looked at in one go | the portions are new code |
| `test_mesh_core` `Flaps` | which faces Reduce takes off | new code |
| scenario `mesh_big_steps` | a real Esc in Convert Mesh's window | the window over it all is new |
| scenario `selection_other`, part G | a click on a busy window stays a click | yes |
| scenario `big_part_dialogs` | Unstitch's OK; picked faces drawn from the view's own triangles | yes, both |

## Not measured, not done

- **The old code at 4M**, for the mesh tools: at 1M it was already minutes per window, and its Combine took 9.5 GB and was killed.
- Create Face Group inside Direct Edit at 4M went over 5.7 GB and was stopped by the bench's own limit: it may need 6 GB or more.
- Remesh, Repair, Smooth and Combine at 4M.
- Memory given back on Windows: nothing is done there, on the belief that it returns such blocks by itself.
