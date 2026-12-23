# Track A: reliability, the timeline a person can trust

Gaps: G-01 (later steps keep their faces and edges), G-04 (steps on faces no sketch drew),
G-02 (sizes to projected edges), G-05 (mechanisms). All four were marked closed or nearly closed
on 2026-12-22 by the people who built them. This track does not believe it: it attacks them with
checks their authors did not write, and repairs what breaks.

## What a person does, and what they get

- They build a real part of 15 to 40 steps, then change something early: a size, the outline, a
  hole's place, a step switched off, a line deleted and drawn again, a step dragged. Every later
  step is on the face and edge it was made on, and the part is the one they would have had by
  building it with the new sizes from the start.
- When a face or edge is really gone, the step stays in the timeline, yellow or red, and says in
  plain words what it lost and where that was. They open it and pick again.
- **Never** a step that quietly sits on another face. That is the fault looked for first: a
  warning costs a click, a silent one costs a wrong part.
- The same for a body that was imported (STEP): a fillet, a sketch, a hole, a shell on it keep
  their places when a Press Pull, Delete Face, Move, Split, Combine or Scale is put before them.

## How it is attacked

`Fission180Tests/headless/hard_edits.py` (the tool) and `hard_parts.py` (the parts).

1. A part is a list of design steps written for its sizes `p`. Building it for the sizes `q` gives
   the part **built fresh**: every selector looks for its face by where it must be at `q`.
2. An edit takes the open design from `p` to `q` the way a person does (the size in the sketch, the
   distance of the extrude, the outline drawn again, the step switched off or dragged), then every
   pick of every step is compared with the same step's pick in the fresh part, and the volume, area
   and middle of every body with the fresh one.
3. Each difference is one of: **lost** (the step says so), **wrong** (it holds another face),
   **silent** (nothing on the face of the design tells it) and **shape** (the body is another one).
4. Each edit is also undone and redone, and gone back from; and random walks pile edits on edits,
   with a save and reopen in between. A walk prints its seed: the same seed, the same walk.

The proof is from outside: the fresh part never went through the repair code, and volumes of simple
parts are worked out with a formula too.

## How the repair works inside

The program's own files only (`src/Mod/Fission180`): `picks.py` remembers what each pick looked
like, `lineage.py` where it comes from, `refind.py` finds it again, `some_picks.py` and
`sketch_kept.py` keep a step alive that lost one. Faces of an imported body get an origin of their
own, so that they are found by what they are and not only by where they were.

## Left out

- FreeCAD's compiled naming (not changeable here): it is worked around, not repaired.
- An edge that a new shape really has two of (a corner cut in two): the step says so; guessing is
  what makes a silent wrong part.
- Curved form bodies: their faces are found again by the cage face they came from, not by shape.

## Proven by

- `test_hard_edits_freecad.py` in the tests GitHub runs (a bounded part, under 3 minutes), the long
  search by hand: `FISSION180_HARD_WALK=20:7`.
- Own checks for imported bodies, projected sizes (G-02) and mechanisms (G-05).
- `test_last_step_off_freecad.py`: the last step of every kind suppressed, or behind the history marker,
  leaves the bodies of the design without it (all golden models by hand, a third of them on GitHub).
- `test_outside_picks_freecad.py`: what stands on a face without being a step of the body (a milling
  setup and its operations, patterns of components, sections, selection sets, a study's loads).
- The numbers before and after, in `docs/fission180/dev/tracks/a.md`.
