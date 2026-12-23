# Track G: a part written as a short program

Checked by a second session afterwards: [g-check.md](g-check.md).

Branch `track/g-code`, 2026-12-23. Nothing of it is in `develop`. Spec: [briefs/track-g.md](../briefs/track-g.md).

**In one line:** SOLID > CREATE > **Code** makes a real solid from a few lines of text, and keeps the text as one step of
the timeline: change a number, and the part and everything after it follows.

It is for parts with rules: a plate full of hexagon holes, a ring of slots, a vase from a formula, one bracket in ten
sizes. For everything else a sketch is still easier. Fusion has nothing like it in the timeline, so nothing here is copied.

## Look at it in five minutes

1. New design. SOLID > CREATE > **Code** (under Pipe). A block with a hole is there at once, with its program at the right.
2. In the line that starts with `width`, change `60` to `90`. The part follows when you stop typing.
3. Delete a bracket somewhere. The line turns red, and the text under the program says which line and what is wrong. The last
   good part stays in view. Ctrl+Z.
4. **Start from an example...** > **Honeycomb plate**. Below the program are its values: type `14` for `cell`, then Tab. OK.
5. MODIFY > Fillet, click the outer edge on top of the plate, 1 mm, OK.
6. Double-click the first step in the timeline, `cell` back to `10`, OK: other holes, and the fillet is still on the rim.
7. MODIFY > Change Parameters: `cell`, `wall` and the others are in the list, and take a formula of your own parameters.
8. Double-click it again and press **Words**: everything a program can say, with a line about each. A double click puts it in.
9. File > Export: STEP, STL or 3MF, as with any part.

With Claude connected: "Make a ventilation grille 120 x 80 with slots in a ring, as code, so that I can change the number of slots."

## What a program looks like

```
width = param("width", 60, "mm")        # a value you can change later without touching the program
part = box(width, 40, 10)
part = part.fillet(5, "upright")        # edges in words: top, bottom, upright, round, inside...
part -= cylinder(8, 10)
make(part)                              # this is the part
```

It looks like Python and is a small language of its own. Lengths are millimetres unless the program says `units("in")`, also
in an inch design: so a program means the same part everywhere. A new program in an inch design starts with that line.

## What works, with the proof

"By hand" is a formula worked out without the program. The checks run by themselves with the other tests
(`test_code_lang`, `test_code_freecad`: more than 360 checks in real FreeCAD), and in the window with real keys (`code_dialog`, `code_cut`).

| What | Proof |
|---|---|
| All the shapes: blocks, round bars, cones, balls, rings, outlines with round corners and arcs, letters; pulled up (also twisted or tapered), turned round an axis, swept along a line or a coil, blended; joined, cut, common part; fillet, chamfer, shell; moved, turned, mirrored, scaled, repeated in rows and rings | About 60 programs, the volume of each by hand |
| The same part as with the ordinary commands | 300 random parts made both ways: volume, surface and centre the same to a millionth. In the one pair that differed more (0.012 of 40064 mm3) a third calculation found the program's right |
| Ten examples you can use: box with a lid, bracket, knob, vase, jar, pulley, pipe bend, name tag... | Each made at its own sizes and at the smallest and largest its values allow; five of them by hand |
| **Safe with a stranger's design** | The program is never given to Python. About 190 tricks to get out of the language, to fill the memory or to never end: every one is refused in a sentence, in a moment |
| Opening a design **runs nothing**: the solid is stored with it | Counted: no run at opening, and none at a full rebuild |
| It runs beside Fission 180, not in it: a program that hangs or crashes the geometry kernel does not take your window along. Esc stops it; after 60 seconds it stops itself | Stopped with Esc in the window; the other program killed in the middle of a run, and the next run works |
| A fillet and a hole after it stay where they are when a value or the program changes. An edge that is gone turns the step red and says so | The honeycomb plate with a fillet round its rim, nine changes of its values (up to 352 faces): always the same eight edges |
| New body, join, cut, intersect, also through several bodies at once. A cut may be many separate pieces (a ring of holes) | By hand |
| Undo, redo, save and open, suppress, the timeline marker, a moved and turned component, Paste New, paste into another design, configurations, inches | `code_check` |
| STEP and STL | Written and read back: the same volume |
| Opened in a Fission 180 that does not know the step (an older one) | The solid stays, also after a rebuild. It cannot be changed there |
| The AI connector: a new tool `code_part`, and the language as a help topic | Called in the headless run, with an example in the AI docs; `get_step` shows the program of a step |

No new library, and no change of FreeCAD's own files.

## What does not work

- **It cannot see the rest of the design.** A program starts from nothing: it cannot ask where a face or a sketch is. Its values can be
  formulas of your parameters, and Cut and Join put it into other bodies.
- **One body for each step**, unless it only cuts or joins. A box and its lid are two steps (the example has a tick for it).
- **Not there**: threads, `hull` and `minkowski` as in OpenSCAD (no exact way in FreeCAD's kernel), own words shared between
  designs, sketches made by a program.
- **Many shapes that all run through each other are slow**: 100 holes one into the other took 7 s, 60
  crossing bars 5 s, and 600 such holes are refused after a minute. Shapes beside each other are fast: 900 holes in 8 s.
- **When you replace the program by quite another part**, a later fillet may lose its edge. It then says so. Where the new part has
  just one edge that looks like the old one, it takes that, as the other commands do, and writes it to the log.
- **No help while typing** (no list of words that pops up): use Words.
- Never tried: Windows, a Mac, a real headset. On a headset there is no second program to run in: it runs inside Fission 180, for at most
  20 s and with at most 500 faces in one calculation (tried here that way); a shape that crashes the kernel would take the window along there.

## Decided without asking

- **The place and the name**: CREATE > Code, after Pipe. The symbol is a small block between two angle brackets.
- **A bare number is a millimetre, always**, not the design's unit. Otherwise a program copied into an inch design would become 25
  times larger.
- **Sizes of round things are diameters**, as in Fusion's boxes, not radii.
- **Shapes stand on the ground plane, centred**: a hole in the middle of a block then needs no numbers.
- **Limits**: 60 seconds, 5,000 shapes, 3 million small steps, 60,000 characters, 3,000 sides in one outline.
- **Step names are not given to its faces inside FreeCAD.** With them, FreeCAD moved a fillet to another edge without a word when a
  value added holes; without them Fission 180's own search finds the edge again, or says it is gone.

## Changed outside the new files (look at these when it goes in)

- Lines added to lists: `ribbon_config.py`, `timeline_core.py`, `search_words.py`, `parameters.py`, `tips/solid.py`, `idle_steps.py` (a Code step
  that cuts nothing any more is marked, as other cuts are), the AI catalogue, `get_step` and `edit_step`, `installers.py` (the Claude
  extension carries two more files), `headless/runner.py`, `theme_identity.json`, the icon and picture scripts.
- The ribbon's CREATE menu has one more entry: the **look pictures** of the ribbon differ and have to be taken again.
- `remaining-gaps.md`: row G-98 and a line at the end.
- **A test that had stopped testing**: `ribbon_sweep` presses every command of the ribbon. Since Create Form is in the SOLID tab, that form
  stayed open and every command after it was only told "A form is open", which counted as passed. It cancels the form now; all commands
  of its three tabs open again without an error.

## Next

1. Let a program ask for things of the design: `body("Lid")`, the size of a face, a sketch's outline.
2. Threads and nut pockets as words, since most small prints need one.
3. A list of words that pops up while typing.
4. A folder of your own programs in "Start from an example...".
