# AI calls that hang: the connector always answers, and a call can be stopped (2026-12-22)

A reader's AI app called `press_pull` on a modelled thread. OpenCASCADE calculated for over 40
minutes; the app gave up after 15, and every other call then waited too. The design was lost to it.
Area ai-solid, branch `parity/ai-solid`.

## Next

1. **Not proven on Windows.** The check runs there (`tools/fission180/windows_hang.sh --stock DIR OUT`:
   without a window and in the window), but it was never started: its job, "tests (Windows AI
   calls)", is not in `fission180-tests.yml` yet. Read again for Windows: how a program is found and
   ended, the job object, and files another program is just reading, which Windows refuses to
   delete or open (tried again now).
2. A window that was ended and started again has the design and the AI's steps back, but not the
   camera, and Undo does not reach what the person did before that moment.
3. In the window: a changed design over 40 MB, or one whose copy takes over 3 s, is not copied before
   each call. A call on it cannot be ended; the answer says so, and the person has Stop and Save.
4. Stopping while an export writes its file can leave a half written file next to the design.
5. A fillet of 400 edges is calculated twice by OpenCASCADE (a trial, then the step): 184 s. Its time
   grows with the square of the number of edges.
6. Making a component costs 0.3 s and grows with the design (60 parts: 53 s).

## What was chosen, and why

While OpenCASCADE calculates, no other Python in that program runs (measured), and FreeCAD's own
Cancel is only looked at between two pieces of work. So the only thing that really stops a boolean
is **ending the program that calculates it**. That needs three things:

| | Without a window | With the window |
|---|---|---|
| Who always answers | the server is two processes: a front that only reads and answers, and a worker with the design (`worker.py`, `keeper.py`) | the MCP server, which is a process of its own already |
| Who ends it | the front | a small helper process (`nurse.py`); it also shows the person a little window with Stop when Fission 180 is silent for 10 s in an AI call |
| How the design comes back | the finished calls are written down (`journal.py`) and done again, so Undo works too; a copy is used where doing them again would take over 20 s | a copy made before the call when the design changed (`window_safe.py`) |

Not chosen: a boolean in a process of its own (`kernel_outside.py`). It covers one operation, not
the fillets, offsets, imports and meshes that hang as well. A Python loop stops by a flag, at once.

- **Another call** gets its answer at once: which tool, how long, on which design, and what can be
  done (ask later, or `undo` to stop it).
- **Stopping**: the app's cancel, a closed connection, `undo` while a call runs (no new tool and no
  argument: nothing more to read), or Stop in the window.
- **Long calls**: progress notifications where the app asks for them; without them, "not finished yet"
  after 50 s, before the 60 s after which some apps give up. The same call again waits for the
  result; it is not done twice.
- **A crash**: the next call says so in one sentence and goes on from the last finished step.

Measured: a stop in a boolean takes 1.0 to 1.2 s, in a Python loop 0.05 s. The window is back in 5 to
6 s with the design, a box the person made by hand included.

## Ten long jobs

Without a window, through the real server. "Another call" was `inspect_design`, 6 s into the job. A
dash: the job was over before anything could be asked.

| Job | Before | Now | Another call | Stop |
|---|---|---|---|---|
| Gear pattern, 200 teeth | | 12 s | at once | not tried |
| Shell of a threaded bottle | | 12 s, refused with the reason | at once | not tried |
| 500 holes | | 5 s | - | - |
| Loft through 12 sections | | 2 s | - | - |
| `convert_mesh`, 99,856 triangles | | over 250 s: one face per triangle | at once | 1.1 s |
| STEP import, 300 parts | 61 s | **16 s** | at once | not tried |
| Drawing of an assembly of 60, with parts list | 67 s | **27 s** | at once | not tried |
| Press Pull on a modelled thread (the case above) | | over 150 s | at once | 1.2 s |
| Fillet of 400 edges | | 184 s (Next, 5) | at once | not tried |
| Stress study of a plate with 80 holes | | over 200 s: the mesh | at once | 0.04 s |

Making the assembly of 60 took over 110 s and now takes 53 s.

## Made faster

- A STEP file of many parts: each part read the whole timeline again. It is read once.
- Balloons of a parts list: every part behind the front one was measured. Now only the front one
  (480 random points give the same part and depth as before).
- 100 rectangles in one sketch took minutes: the constraints now go in together (2.3 s).
- Many small bodies: their measurements are kept by shape.

## Found on the way, fixed

- A hole from a rebuild's plan was drilled into the **original** part while the rebuilt body was still
  empty. It is refused now: build the base first.
- Right after a window was ended, a call could hear "Fission 180 is not running", or the reason of an
  earlier end. It waits for the new window now. On a computer slowed down three times the check failed
  about once in three runs; then it passed 20 times in a row.
- A new window that quits at once is started again, up to three times.
- Documentation and help are answered at once, also while a call runs or when the app closes its input.
- `inspect_design` said a ball has 3 edges; it has none.
- The golden button head still had the height from before the ISO 7380 correction on `develop`.

## Tests

- `unit/test_ai_hang.py`: the front, the journal and the stop, with pretend programs.
- `headless/hang_check.py`: the real server. A call that sleeps, a loop and a long real boolean;
  cancel, `undo`, closed connection and `kill -9` in them.
- `gui/scenarios/ai_call_hangs.py`: the same with the window.

Run on 2026-12-22: headless tools 1204 calls, documentation examples 278, agent 212, hanging calls 32,
rebuild 178, recognition 71 parts, golden 726, AI solid / agent / sketch 584 / 222 / 207: none failed.
52 window scenarios passed (`ai_call_hangs` after the fix above; `ai_speed_alive` see below). Unit tests: what failed there was mine and is fixed, except these, which
fail on `develop` here too: `slow_steps` (the decal is not drawn), and time limits a few tenths too
tight for this machine (`mechanism`, `fighting`, `presspull_complex`, scenario `ai_speed_alive`).
