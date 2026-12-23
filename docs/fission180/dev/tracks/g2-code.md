# Track G, second version: programs that see the design

Branch `track/g2-code`, 2026-12-23, on top of `track/g-code`. Nothing of it is in `develop`. Spec: [briefs/track-g2.md](../briefs/track-g2.md).
The rules held: the program is never given to Python, and opening a design runs nothing. No new library.

## Look at it in five minutes

1. New design, CREATE > Box, 30 x 20 x 10, OK. Rename the body to `Lid` in the browser.
2. SOLID > CREATE > **Code**. Ctrl+A in the box, then type `lid = body("`: the bodies pop up. Enter, `)`, Enter.
3. Type `w, d, h = lid.size()`, Enter, then `make(box(w + 4, d + 4, 3).move(x=lid.center()[0], y=lid.center()[1], z=h))`. OK.
4. Double-click the Box in the timeline, make it longer: the cap follows. Rename `Lid`: the program says the new name.
   Delete the body: the step is red, with line and name. Ctrl+Z.
5. Code again, **Start from** > **Bolt and nut**: a real M10 thread; tick `nut` for the nut.
6. **Programs** > Save as... keeps the program under a name; it is then in "Start from". **Import** reads an OpenSCAD file.

## What is new, with the proof

| What | Proof |
|---|---|
| `body("Lid")`, `sketch("Outline")`: read as they are just before the step | 70 checks by hand: timeline order, marker, Combine, suppress, moved and turned components, two bodies of one name, inches, paste, undo, save and open |
| It runs again only when what it looked at changed | Runs counted: none on opening or on a full rebuild, one per change |
| `thread`, `screw_hole`, `nut_pocket`, `gear`, `snap` | Volume, surface and sections beside Thread, Hole and Gear, and Snap Fit's own hook; ISO 965, 273 and 4032 numbers typed in by hand |
| Help while typing: words that fit, the bracket's partner, a line of help | Real keys in the window (`code_typing`); every word of the table; places all through five examples |
| Own programs, text files, OpenSCAD files | 73 small files with volume, box and middle beside **OpenSCAD 2021.01 itself**; 1500 broken files: read or refused in words |
| The AI tool: `saved`, `scad`, `save_as`; `get_step` says what a program looks at | Called in the headless run |

## A fault of the first version, found here

**Joining many shapes could lose some without a word.** A rounded box from 23 pieces came out 2,880 mm3 too small: the geometry kernel had
dropped 12. Points of each piece are now looked for in the result; when one is missing the join is made again piece by piece, or
refused. Very large joins are only checked at a few points. `track/all` with `track/g-check` is joined in here: both sides' repairs are kept,
there is one way to join and cut, and what the two programs say to each other about the design is checked as well (50 checks).

## What does not work

- **Threads take seconds the first time** (M6 x 12 about 3 s, M3 x 60 half a minute on the busy test machine), as in Thread. Then they are kept.
- **OpenSCAD**: no hull, minkowski, polyhedron, projection, resize, matrices, included files, `$` names of one's own. Each is listed
  with its line and stands as a comment in the program. Letters are of another font. Of OpenSCAD's own 48 example files, 13 gave its volume
  within 1 %; the others use something from this list, are flat, were too slow for one side, or differ by its coarser circles or
  its letters. A loop from 0 to -1 runs twice in OpenSCAD 2021 and not at all here.
- **A program cannot name a face or an edge** of a body, only the whole body.
- A step pasted into a design without the body it looks at is red until there is one of that name.
- Never tried: Windows, a Mac, a headset, the light look of the list.

## Decided without asking

- A renamed body is renamed in the program; one found through a value (`body(name)`) stays the same body.
- A sketch stands where it was drawn; `flat=True` lays it down. An area inside another is a hole.
- A gear's module is always in mm, also in an inch program. `room` is per side.
- OpenSCAD's circles become round; only `$fn` from 3 to 8 is meant as a polygon.
- **OpenSCAD's documentation could not be opened from here** (its sites are blocked), only pieces of it through a web search. The rest was
  written from general knowledge of the language and checked against the program itself, which was installed here for the tests only.

## Changed outside the new files

`timeline_ops.py` (what a Code step looks at is followed before a recompute, as for Combine), `design_paste.py` (links to what stays behind),
`remaining-gaps.md`, the AI documents. The compact AI file is near its limit.
**The whole unit set on the joined code**: the Code tests pass. Eight other files fail, just as on `track/all` (`fed4e638`) without this
branch: configurations, exact_volume, form_ai, form_entries, form_shell, lattice, same_answers_quicker, sim_studies. Not repaired here.
