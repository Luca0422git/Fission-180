# The second round of the tracks: a machine of your own (2026-12-23, afternoon)

Read `briefs/tracks.md` first: Luca's rules, how to work, what counts as proof. This page adds what is different for you,
and your first message says which part is yours. Where the two differ, this page counts.

The tracks A to G have a first version each (`docs/fission180/dev/tracks/<letter>.md` on `origin/track/all`, which holds them
all joined). This round has two kinds of helpers:

- **Checkers** try to break one track as a hostile user would, and repair what they find. Judge by numbers from outside
  (a formula, a published value, the same part made another way, a second program reading the file), never by what the code
  said before. Read the code for the places where it would go wrong silently, then prove it. First the promises in the track's
  report: follow its "five minutes" steps click by click in the real window (with xvfb), and read every word a person sees.
  Wrong without a word is the worst kind of bug, then lost work, then a crash or a freeze, then a refusal that need not be,
  then unclear words.
- **Builders** make the next version of one track, from a bounded list, in its order. Each item whole (window, AI tool, docs,
  undo, save and reopen, headless tests) before the next one is begun. Three items finished are worth more than six begun.

## Your machine

- It is yours alone: 4 cores. `tools/fission180/get_freecad.sh` first (it unpacks FreeCAD into `.fission180-cache/freecad`), then as in
  `docs/fission180/dev/lessons.md`. Up to three FreeCADs side by side are fine; watch the disk.
- The container goes away when nothing happens for a while: commit and push every working step, at least once an hour.
- `python3 tools/fission180/make_ai_docs.py` until "0 written" before a push that touches docs or AI tools.

## Your branch

- Push only to the branch your first message names. Never to `develop`, `Release` or another track's branch. No pull request, no
  tag, no workflow start, no force-push. **Every commit message has `[skip ci]` on a line of its own**: twenty full runs at once
  would block GitHub for everybody; the coordinator starts them.
- Small commits, each about one thing, each working: they are joined with a dozen other branches. Change as little as you can in
  shared files and in code of another track; what must change there goes into a commit of its own.
- Do not merge other branches unless your first message says so.
- Commit trailer (two lines, nothing else about the tool that wrote it):
  the one git gives you, or the one in your first message.
- Not yours: `MEMORY.md`, `CHANGELOG.md`, `VERSION`, `CLAUDE.md`, `fixtures/look_baseline/`.

## No questions

Luca sleeps or works, and nobody answers. Decide as Fusion does it, else as the simplest thing that is honest, and write the
decision into your report. Something that needs a compiled build, money, an account or real hardware: leave it, and say so.
No helpers of your own.

## The report

`docs/fission180/dev/tracks/<your branch's name>.md`, at most 60 lines, plain language, kept up to date with every push:
what was wrong and is right now (worst first, each with its proof), what is new and how to see it in five minutes, what is still
wrong, what you decided. A checker also says plainly what was tried and held.

Send the coordinating session (your parent) a message of at most 120 words when you are done, and in between only when
something is so broken that it changes what others do. Times: checkers are done by 2026-12-23 23:30 UTC, builders by 2026-12-24
13:00 UTC. Stop earlier when what you find is no longer worth Luca's time; a short list that is right beats a long one.
