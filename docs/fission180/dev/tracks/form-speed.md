# Steps after a finished form are faster (branch `track/b2-sculpt`, on top of `track/all`)

A hole, a boss, a rounding, a cut or a shell on a sculpted body took seconds each, and changing an early size did all of it
again. **They now take a bit more than half the time**: 40 seconds for what took 71, over five real parts. The aim was half:
roundings are 3 to 4 times as fast and most knob and bottle steps about twice; the shell and the flat cut of the
small parts hardly changed. Every volume, area and number of faces is the same as before.

## Where the time went

Hardly any of it was the geometry kernel making the step (0.1 to 0.7 s). It was our own looking afterwards: after every
step all patches were measured again (volume, area, exact size, which lines not to draw), though a hole touches three of 42.

## What changed

1. **What was measured of a patch is kept while that patch stays the same** (`face_facts.py`). A patch is known by its own
   numbers, to a billionth of a mm, so a changed one is always measured anew.
2. **The hidden lines between the patches of a form** are looked for only where something changed. This was three quarters
   of the time of a preview while you type.
3. **Exact size of a body**: patches that cannot reach the outside are left out (2 to 5 times as fast, same numbers).
4. **Shell** asks the kernel only about patches that can be the nearest (`near_faces.py`), and prepares its picture for
   dragging from the drawing it already has.
5. The question "does the form run into itself" compares neighbours only (30 times as fast on 6,000 small faces).

## Times

Processor seconds without a window, old -> new, each the average of two runs, both versions running side by side:

| part | shell | hole | boss | rounding | flat cut | hole size changed |
|---|---|---|---|---|---|---|
| knob, 42 patches | 11.4 -> 6.9 | 1.9 -> 0.9 | 4.7 -> 3.0 | 2.5 -> 0.9 | 3.1 -> 1.3 | 3.7 -> 1.9 |
| mouse | 1.8 -> 1.5 | 0.6 -> 0.4 | 0.8 -> 0.5 | 0.6 -> 0.2 | 1.0 -> 0.9 | 0.8 -> 0.6 |
| bottle | is hollow | 3.3 -> 1.9 | 4.1 -> 2.0 | 3.3 -> 0.9 | 4.5 -> 2.2 | 4.8 -> 2.5 |
| grip | 2.2 -> 2.1 | 1.0 -> 0.7 | 1.0 -> 0.6 | 0.7 -> 0.2 | 1.5 -> 1.4 | 1.3 -> 0.9 |
| mask | is hollow | 1.8 -> 0.7 | 2.8 -> 1.6 | 1.6 -> 0.5 | 2.4 -> 1.7 | 1.8 -> 1.4 |

In the window, on the knob, for each number typed (one run): Fillet 2.8 -> 1.5 s, Extrude 3.1 -> 1.5 s, Shell 14 -> 9.6 s;
opening Shell 21 -> 14 s.

## What cannot be had, and what was not done

- **The kernel's own time**: making and joining the step (knob: 0.3 s for a boss, 0.7 s for a changed size). In the knob's
  shell it is over two fifths: 0.4 s to move the skin, 2.4 s for 2,300 distances that prove the wall is even.
- A boss on top of the knob really touches 18 patches; those must be measured anew.
- **Joining smooth neighbours into larger patches: not tried.** The kernel measures long patches badly (that is why they are
  cut at 8 faces), and with the above it would save little.
- **Parallel or fuzzy kernel options: not tried.** The boolean is a small part now, and fuzzy ones move edges.

## Checked

Old and new code side by side on the five parts: the same volume (6 digits after the point), area, faces and validity after
each of the 28 steps, and "no solid changed" said in the same cases. 727 golden models as before (2 known exceptions), the form, shell and
after-check tests (ten forms), 1,321 AI tool calls, about 1,800 unit tests, 36 window scenarios. Two test expectations that
were already out of date on `track/all` were corrected (a count, a reworded refusal).

My shortcuts made two mistakes on the way, both found by the existing tests and repaired: Extrude to a form went through to
the bottom, and a Shell with every face taken away passed as a wall. `form_kept_check` now guards the second kind.

Known, not from here: `exact_volume_check` "a coil" misses by a millionth of its volume, on `track/all` as well.
