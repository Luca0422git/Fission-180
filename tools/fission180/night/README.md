# Random parts, made twice (night runs)

Luca's idea (2026-12-31): make a random part in Fission 180, calculate the same part with plain maths, and compare the
two. Nobody has to look at the parts: a difference is a bug. It runs at night on the home server, three nights after a big
update or after the parts are made up another way, and then stops by itself.

## What happens to one part

1. **A recipe is made up** (`make.py`): a base, then a few pockets, bosses, holes, patterns, rounds, chamfers and a
   Shell, in a random order with random sizes, and after that a few changes: a size, a step switched off and on, one
   deleted, Undo, Redo, close and open again. The same seed and number always give the same recipe. It is between lifelike
   and wild: the steps go together, the sizes are anybody's.
2. **It is made in Fission 180**, step by step:
   - by the tools the AI uses, without a window (`lane_tools.py`): a part takes seconds, so this is most of them;
   - or by hand in the real window (`lane_clicks.py`, `window.py`): ribbon, sketch, typed sizes, picked faces.
3. **It is calculated** (`recipe.py`, `sums.py`): for each point in space, plain maths says how far it is inside or outside
   of the part. This does not use Fission 180, FreeCAD or OpenCASCADE at all.
4. **The two are compared after every step and every change** (`judge.py`): volume, points inside and outside, every face
   of the part against the calculated surface and the calculated surface against the part. And the steps before the new one
   must still be what they were (`one.py`).

What the maths cannot say (two rounds that run into each other, for one) is skipped, not guessed. What Fission 180 says no
to is written down by itself: it may be right (a wall that hangs on nothing) or not.

A part that comes out wrong, crashes or hangs never stops the run: it is written down and the next one is played. In the
end one of each kind of failure is cut down to the few steps that matter.

## Is the tester itself right?

- `known.py`: parts whose volume anybody can work out by hand. Every run starts with it, and nothing is tried when one is
  off.
- `sees.py`: plants mistakes in good parts (a hole a little off, a wall a little thin) and checks that each is noticed.

## Running it

    tools/fission180/get_freecad.sh                                     # or: night/get_release.sh DIR
    export FISSION180_FC_DIR=DIR                                        # the folder with squashfs-root
    tools/fission180/night/night.py --out OUT --seed 5 --minutes 10 --workers 2 --hands 1

`OUT/report.txt` says what came of it, `OUT/small-*.json` are the failures cut down, `OUT/failed.jsonl` the whole recipes.
To play them again: `night.py --out OUT2 --recipes OUT/failed.jsonl`. A file `OUT/stop` ends a run at once.

## A night on the home server

Actions > Fission 180 night (`fission180-night.yml`), or:

    gh api -X POST repos/Luca0422git/Fission-180/actions/workflows/fission180-night.yml/dispatches -f ref=develop

- **Three nights and no more.** Each leaves an artifact `night-<update>-g<KIND>-<1, 2, 3>`; a fourth one says so and ends
  (`nights.py`). `<update>` is 7.2 for 0.1.0-beta.7.2 and also for its patches (7.2.1): a patch starts no new nights. After a change
  in how parts are made up (`make.py`), raise `KIND` there: that gives three new ones. A run of less than four hours is a
  try and does not count.
- **It steps aside** within about two minutes when a build waits for the server: releases come first. No release waits for
  it or depends on it.
- It is green also when it finds bugs: that is what it is for.
- It tries the newest published program (`get_release.sh`) with the Fission 180 files of the branch it is started on.

## When it found something

1. Read the report; play the small one again (`--recipes`) and find out who is wrong. If it is the maths, add the part to
   `known.py`.
2. Fix Fission 180, and add the small recipe to `fixed.jsonl` with a line that says what it was. The unit tests play all of
   these (`test_random_parts_freecad.py`): they stay fixed.
3. The fix goes out with the next bigger update.
