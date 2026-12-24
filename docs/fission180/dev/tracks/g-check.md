# Track G, checked: what was wrong with Code and is right now

Branch `track/g-check`, 2026-12-23, on top of `track/g-code`. The feature itself: [g.md](g.md).

**In one line:** the promise holds: a program cannot reach your files, and opening a design runs nothing. But parts could come out
wrong without a word in six ways. Those are repaired, each with a test that failed before.

## Was wrong, is right now (worst first)

| What went wrong | Now |
|---|---|
| **A sketch or fillet on a face that a value made disappear jumped to another face without a word**, and stayed there when the face came back | The sketch stays where it was, turns yellow and says so, and goes back by itself. The fillet turns red. 360 random changes: never on a wrong edge |
| **A thread written by hand pointed into the bolt**: on a coil, x ran towards the axis | x points away from the axis, y along it; the help says so. Volume as by hand to a thousandth |
| **A coil or a pipe that runs through itself came back as a good part**, with the volume counted twice | Refused, with what to change |
| **An outline crossed by an arc, or crossing itself with more than 1,500 points, was accepted** | Refused, with the place where it crosses |
| **Thick letters came out damaged**: "Anna" on the Name tag example gave an error (39 of 71 characters at 12 mm) | All 71, raised and engraved, by volume |
| **One Esc in the program's box threw the whole dialog away** (the test keys did not show it, real ones did) | The first Esc only leaves the box |
| A name or message in a stranger's design could make Fission 180 open a file when the mouse rested on the timeline. On Windows that can tell another computer your log-in name | Shown letter by letter |
| A changed design file could make the step lose its own program | The file's notes are checked first |
| `split` in a loop could fill the memory (it counted 8 steps for 0.4 MB) | It counts what it takes |
| Fission 180 killed in the middle of a run: the second program calculated on for ever | It ends itself 15 s after its time |
| A full disk could hand back half a part; a table with 5,000 entries was "a loop without an end"; the bracket failed at its smallest size | "The disk is full"; the others work |
| On a headset one calculation could hold the window for over a minute | Refused before it begins (500 faces), 20 s in all |
| What is wrong stood under all the values, out of sight | Right under the program |
| The window with Cancel came after 4 s, not 0.7 (in other long work too) | After 0.7 s |

**Help for what people and AIs write from habit**: about 60 other words (`cylinder(r=5)`, `.translate`, `.cut`, `cube`, `radians`, `5 mm`, curly
quotes, `10,5`) now say what to write here. `width: float = 5`, `["top", "bottom"]`, `"vertical"`, `.insert`, `.pop` are simply taken.

## Tried, and held

- **Getting out of the language**: 205 tricks, all refused in a sentence. No way found to a file, the network or Python.
- **The second program's answer**: 14 damaged or forged ones (half a file, another file, names with tags): all refused, and the next run works.
- **Opening runs nothing**, also when the file was changed so that program and part do not fit each other.
- **64 programs** as people write them (gears, threads, enclosures, hinges, vases, hooks, honeycombs, letters): all run; 30 volumes by hand, all right.
- **139 random pairs of round shapes** joined and cut both ways: every solid right.
- **Real mouse and keys**: your five minutes from g.md, 500 pasted lines (3 s), fast typing, undo and redo in the text, German and French
  keyboards, inches, Cancel and Esc while it runs, another command while the dialog is open.
- **After it**: fillet, holes, configurations, suppress, paste into another design, save and open, with volumes by hand; STEP, IGES, BREP, STL.

## See it in five minutes

1. CREATE > Code, click into the program, press Esc: the dialog stays.
2. **Start from an example...** > **Name tag**, type `Anna` for `name`.
3. Replace the program by `make(circle(5).sweep(helix(20, 3, 15)))`: it says why that is no part. Change the 3 to `6`: a spring.
   Then type `make(cylinder(r=5, h=10))`: it says what to write.

## Still wrong, or not tried

- **Windows, a Mac and a real headset were not tried.** The memory limit for Windows is new and written without a Windows to run it on (when it
  fails it says so in the log and goes on). A Mac has no memory limit.
- When the number of holes changes and all of them move, a fillet on one hole's rim turns red: nobody can tell which hole it was.
- Raised or engraved thick letters are slow (26 of them: 12 s). The volume shown for two rings that cut into each other was 0.14 % too large; it is exact since the sculpting track's new measuring (checked 2026-12-23).

## Decided without asking

- x of a swept shape points right, seen along the path (it pointed left): programs with a lopsided shape on a path come out mirrored now.
- A line whose last point is its first one is a closed path, rounded at that corner too.
- When a face is gone the later step says so, also behind other steps without names for their faces (a modeled thread, a loft).
- Changed outside the Code files, each a little: `picks.py` and `refind.py` (a commit of their own), `timeline_ui.py` with the new `plain_tip.py`, `progress_window.py`, `primitives.py` (one check).
