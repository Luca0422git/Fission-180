# Second check of Code, and the volumes shown

Branch `track/g-check` (this session may push to no other), 2026-12-23, on top of `track/all`.

## 1. The volume shown for round bodies that cut into each other

**What was wrong.** Two rings that cut into each other showed 0.14 % too much, and it took 1 to 11 seconds. The part itself was right. Two causes:

- FreeCAD's own measuring looks at a fixed number of places on each face. On a curved face with a free cut line it is up to 0.3 % off here (2 % for
  a thin lens between a ball and a ring), and the area of a single face up to 4 %.
- The exact way (`volume_exact.py`, from track B) threw its right answer away: where a cut leaves a face on one side only of the line where a ring or
  a cylinder closes on itself, it took the face for both sides, saw that the solid did not close, and left it to the slow way.

**Now.** One place is changed: `volume_exact.py`. Rings, balls, cones and cylinders are measured by a formula of their own.

| Tried | Result |
|---|---|
| 43 random pairs of ball, ring, cone, cylinder: what both share plus the rest against the textbook volume | the same to a billionth; every solid read the quick way |
| 309 random pairs, also swept and lofted, joined, cut, shared, some rounded or shelled, against slices added up and very fine meshes | within 0.01 % for sound solids, as far as those two can tell |
| Time | 0.06 s on average, 1 s at most (it was up to 11 s); a plain body as before |
| Area of one face (Measure, Properties) | the faces of a solid now add up to its own area |

**Not covered:** a solid the geometry kernel itself built wrong (a swept body shelled so that it folds into itself) has no right volume, and 2 of 296
such odd shells still take the slow way (5 to 10 s). Very small rounded pieces whose edges the kernel left open by some thousandths of a mm are only
as sure as those edges.

Three answers of the AI connector showed FreeCAD's plain number (diff of a step, flat pattern, Derive): the exact one now.

## 2. Code, second round (`track/g2-code`)

**Tried, and it held**
- A stranger's OpenSCAD file: deep nesting, huge numbers, includes and paths, endless loops, names with tags, 1,500 files with a piece cut out. No
  file is opened because another one names it; everything else is read or refused in words.
- 405 random OpenSCAD files, each also made by OpenSCAD itself: 377 the same part, none different, 28 refused in words.
- A body's name with quotes, tags, emoji, a line's end: found, and followed when it is renamed and back. Circles of steps (forged ones too) are
  refused or red; a body that is changed, renamed, deleted, suppressed or configured while the program looks is answered in words.
- Saved programs called `../x`, `CON` or with tags are refused. Forged and damaged messages between the two programs: refused.
- All 205 tricks again beside a real design, and 51 new ones with the new words. The new words give the same part in inches and in mm, and the same
  in the headset's way of running (in one program).

**Found and repaired**

| What | Now |
|---|---|
| An OpenSCAD file with 1,500 modules that call each other froze the window for minutes, a list of 60,000 numbers for 10 s | under 2 s, and after 10 s any file is given up in words |
| After an emoji in the program the list of words wrote over the wrong letters, and the brackets were marked beside their place | right |
| The list put a body called `It's` in between single quotes as a broken text | written so that it is that name |
| Joining a stretched ball to a cut plate was refused as damaged: merging its faces broke a sound part | the unmerged part is kept |
| `thread("1/4-0")` made a plain 1/4 thread; a size with 400 digits was "Minf"; a snap with less than no room was refused in the wrong words | refused in the right words |
| A gear with 10,000 teeth was refused after 5 s | at once |
| The word list and the simulation's table of results asked a window for its screen, which can crash FreeCAD later (`screens.py`; `test_screens` was red) | asked the safe way |
| "Nothing in this file could be read" said no reason | names the first three lines and why |
| Importing a device or a pipe never ended; half an emoji could not be saved and nothing said so; a full disk could throw an error in the window's timer | said in words |

**Still so**

- OpenSCAD goes on when two things that share nothing are intersected; here the file is refused, with the line. A drawing that touches itself in a
  spike without width is refused too.
- `hull`, `minkowski` and files a file includes are not read (as the builder said); the lines are listed.
- Reading an OpenSCAD file happens in the window: at worst it stands still for 10 s. Not tried: the window on Windows, a real headset.
