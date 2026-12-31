# Random designs

Small made-up designs, changed by chance, to find what no thought-out test does: a pick that quietly moves to another
edge, a step that Undo does not bring back. No test suite runs them and nothing of them is packaged. They are for a
person or a Claude session that has changed how picks, dialogs, Undo or the timeline work.

    tools/fission180/get_freecad.sh                                    # once
    tools/fission180/random_designs/run.sh timeline_jobs --seed 7 --designs 60
    tools/fission180/random_designs/run.sh all --designs 20            # every script, 3 to 4 minutes

`run.sh` ends with 0 when nothing differed, 1 when a difference was found and 2 when the run itself did not work out.
It takes a throw-away profile and the module of this checkout. Another program: `--freecad DIR` or
`FISSION180_FC_CMD`, as for `run_tests.sh`.

## What a random design is

A block with a hole and a boss and, by chance, up to nine or ten steps more: the hole in a row, a chamfer on a
straight edge, one on the hole's rim, a fillet on a corner, a sketch on a side with a pad, a second body that picks
faces of the first, one step in error. The block has no element names, as an imported part has none, so its edges and
faces get other numbers when its outline changes. Changed are the outline (four of them), the hole's depth (one goes
through) and place (at one it breaks through the side), the number of holes and the boss's height, one to three at a
time.

Two copies are made. The first goes the way that is tried, the second gets the same numbers in one go. Then these must
be the same: which edge or face every step is on (by its place, not its number), which steps are in error, what each
step remembers of its picks, the part's volume and its number of faces. Besides, a pick may never be on another edge
or face than the one it was made on, in either copy.

## The scripts

| Script | The way that is tried |
| --- | --- |
| `dialog_against_one_go` | a dialog with several values and OK, some after a Cancel; the next change, Undo, Redo |
| `marker_and_back` | the timeline's marker behind an early step and back, with and without a change meanwhile |
| `after_undo` | the next change after an Undo, a cancelled dialog and a Redo |
| `dialog_in_pieces` | a dialog computed in pieces: Stop, then OK, another value, Cancel, Undo; previews given up |
| `timeline_jobs` | suppress, delete, move, marker, compute all in pieces: whole, cancelled, stopped, undone |
| `jobs_with_endless_fillet` | the same with a fillet that counts as one FreeCAD's kernel never finishes |
| `reopened_pattern` | rims of a pattern's copies: other quantities at once, after opening the file again, after Undo |

`block_designs.py` has the generator and the comparison, `computing_in_pieces.py` what the program's window does
around a computation in pieces. The settings of each script are at its top (`WAYS`, `JOBS`, `MORE`, `OWN_PATTERN`,
...); they go by the environment: `OWN_PATTERN=1 WAYS=stop_first run.sh timeline_jobs`.

## A difference

`FAULT` says what it was and gives the case in brackets, its number first. Same seed, same number, same settings: same
design. So `run.sh timeline_jobs --seed 7 --only 43` makes that one alone again; `TELL=1` before it prints every step
of both copies, and `--log FILE` keeps all that FreeCAD said.

First ask whether the script did what the program does, then whether both copies really hold the same numbers.
`without a word` is the bad kind: another edge or another part, and no step in error. `in error` means that the step
asks for its edge to be picked again, where the second copy still had it; `in error in the second only` is the other
way round, so look whether the first is on the right edge. A few steps that stay in error are known and left so on
purpose, because nothing tells two edges apart (`docs/fission180/dev/lessons.md`, "Known: the rim of a hole"). A long
run therefore seldom ends with 0: go by what is new.

`FAULT=1` switches off what looks after the picks: the run must then find faults. Try it after changing a script. A
run that compares nothing ends with 2, not 0.

## Not covered yet

Sheet metal at large, assemblies, drawings, shells, drafts and surfaces; projected edges in sketches, revolutions,
lofts and sweeps, imported parts, more than two bodies. No window is open, so nothing is seen of what the 3D view
shows or of real clicks and timers.

**Some faults show only in the program with our own changes to FreeCAD's core** (`docs/fission180/core-patches.md`).
One wrong edge in the work on 7.2 was red only there, with every check clean in plain FreeCAD. So run them in both
before a release.
