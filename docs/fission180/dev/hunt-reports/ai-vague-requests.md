# Vague requests: twenty short wishes, each done by a fresh AI (2026-12-22)

Twenty requests as a person types them, each given to an AI that knew nothing but what the MCP
connector shows. Area ai-solid, branch `parity/ai-solid`. Nobody could answer questions, so the AI
had to choose, and had to say what it chose.

![The twenty parts of round 1](ai-vague-requests.jpg)

## Next

1. The ten requests that were not repeated (cable, cube, fan 40, headphones, pens, pipe, pot,
   spacer, tight, wobble) on the new version, and the no-support one, whose two causes were fixed
   after its second try.
2. A gear that meshes by itself (`gear` with the other gear named): now the answer gives the
   distance and the turn, and the AI still has to do both.
3. The middle of a face as a hole's place. "A hole in the middle" that stays in the middle when
   the cube grows took 12 calls.
4. `delete_step` and `delete_parameter` cannot be in `run_steps` (an AI app must be able to ask the
   person first). Eight parameters are eight calls: let `delete_parameter` take a list.
5. `query_geometry` lists every face in full: four AIs found it long. A short form.
6. The recipes for a knob and for snap hooks do not show a D-shaped hole or a box with a lid.
7. The mass is given in steel when nobody chose a material, also for a part to be printed.

## In short

- **All twenty were finished, and all twenty can be made**: every part is one sound solid, the walls
  are 1.5 mm or more, lids and gears do not overlap what they fit, and each can be printed without
  support or nearly so (some lying on another side, as the AI told the person). That was measured by
  a script on the finished files, and looked at in pictures; nothing was really printed.
- **The app did not help enough.** `plan_approach`, which the instructions say to call first, named
  a wrong or empty job for 11 of the 20: "hook for my headphones" was *shell*, "the holes are too
  tight" was *make a new hole*, "opens and closes" was *open a file*.
- **One real bug, from my own merge this morning**: rounding all eight corners of a ring failed with
  "did not expect these arguments". Fixed first (7eeb35e1).
- After the fixes, the ten requests with the most trouble were done again by ten new AIs:

| the same ten requests | before | after |
|---|---|---|
| calls | 218 | 146 |
| refused calls | 21 | 3 |
| characters to read | 429,000 | 370,000 |

One AI per request, so a single number can be luck; the refusals and the wrong plans are not. The
second round ran on commit ea6bdfeb; what it found was fixed after it and not tried again by an AI.

## Each request

Calls (refused) in round 1, then round 2.

| request | round 1 | round 2 | what the app did wrong |
|---|---|---|---|
| make me a phone stand | 25 (1) | 13 (2) | ten useless recipes; eight parameters that drove nothing |
| a box for my screws with a lid | 21 (3) | 13 (0) | the bug with eight corners; its recipe not named |
| this bracket but for a 40 mm fan | 12 (0) | | no plan; two holes both shown at "x 12" (one is at -12) |
| make it stronger | 36 (8) | 12 (0) | the plan only tested the strength; a face pick refused |
| change this so i can print it without supports | 11 (0) | 18 (0) | nothing could see an overhang (see below) |
| a clip that holds my charger cable ... | 14 (0) | | asked about millimetres, not about the cable |
| hook for my headphones to go on the wall | 9 (0) | | the plan was "shell" |
| i need a new knob for my oven ... | 12 (5) | 8 (0) | `through_all` with a distance refused, and four calls after it |
| something to put my pens and scissors in | 10 (0) | | "ask the person" and "nothing to ask" in one answer |
| the holes are too tight, my m4 screws dont go in | 8 (0) | | the plan was a new hole; M4 needs 4.5 not said |
| can you make this nicer to hold | 31 (1) | 11 (0) | a fillet by faces rounded the hole's rims too, unsaid |
| spacer 10mm high for m5 | 7 (1) | | asked "millimetres or inches?" |
| wall mount for a 25mm pipe | 17 (1) | | the plan was to model the pipe |
| small plant pot and the tray under it ... | 14 (0) | | no word of revolve or of two parts |
| make this half the size but keep the screw holes | 27 (0) | 27 (1) | "Done", and the block hung in the air in two pieces |
| make a second gear that goes with this one ... | 10 (0) | 9 (0) | nothing said how far apart, or that teeth met |
| i cant get my sensor in, make it so it opens ... | 34 (3) | 27 (0) | the plan was `open_design`; the lip's depth was told wrong |
| a 2 inch cube with a hole in the middle | 19 (0) | | the hole did not stay in the middle |
| put TOM on it | 11 (0) | 8 (0) | no plan |
| a foot for my table, one leg is 6 mm too short ... | 7 (0) | | nothing about a cap or its room |

**Guesses.** The AIs said their guesses well: sizes, screws or tape, raised or engraved, "3D printed".
Three things told to the person were not right: "Undo takes the name off again" (it took two, round
1); a knob's hole called 4.6 mm that is 4.7 (round 1); a caddy called 105 mm high that is 104.7. Not
every number in the thirty answers was checked against the part.

**No support, 18 calls instead of 11.** The first AI worked the overhang out by hand and stopped. The
second measured it with the new tool, which refused a slope of exactly 45 degrees by a rounding
error, and then mixed up the chamfer's two distances. Both are fixed.

## Fixed

| what | where |
|---|---|
| `plan_approach` knows nine wishes (stronger, too tight, without supports, nicer to hold, half the size, for another size, words on it, opens and closes, a gear that goes with it...) and ten kinds of things, asks the question that matters for each, names the recipe, and says the number nobody should have to remember (M4: 4.5 mm; a 40 mm fan: 32 mm between holes) | `ai/everyday.py` (new), `ai/approach_core.py` |
| **New tool `check_print`**: which faces need support, which way up is best, thin walls, loose pieces, closed hollows. Small holes on their side and flat ceilings up to 15 mm held on two sides need none | `ai/print_facts.py` (new), `ai/actions/verify_actions.py` |
| Eight corners of a ring | `ai/executor.py` |
| A run of steps says at its end what it did to other steps: "Extrude3 cuts nothing now", "Body1 fell into 2 pieces: ...". Before, it said half way that a blind pocket "went through", which was wrong and would have cut the floor | `ai/executor.py`, `ai/change_notes.py` |
| A size to the minus side says so ("minus side of (0, 0): g2.x"); a sketch that floats says "fixed 10 mm off XY", and `edit_step` takes `offset` to move it | `ai/where_words.py`, `ai/actions/timeline_actions.py` |
| A gear beside another says how far apart, how far turned, or why they cannot mesh | `ai/where_words.py` |
| A fillet by faces says how many edges, and that holes are among them; a chamfer with two distances says where it lies | `ai/step_words.py`, `ai/where_words.py` |
| A lip tells the groove it really cut (it said 1.1 deep for 1.7) | `ai/ops/plastic2_ops.py` |
| Read instead of refused: a bare face pick for a load or a support, `through_all` with a distance, parameters as a list, `docs_read` with `uri`, `all` beside other filters | `ai/catalog/spellings.py` |
| "The name was not used" no longer said when the body has that name already | `ai/naming.py` |

Decisions: a wish wins over a CAD word in it ("stronger" is no longer only a stress test; "is it
strong enough?" still is). `check_print` is Fission 180's own: Fusion shows overhangs only when it
slices. 45 degrees, 0.8 mm walls and 15 mm bridges are the usual rules for a printer with a 0.4 mm
nozzle; angle and wall can be given.

## How it was done

`ai_try.py` (branch next/ai-slim) gives each AI a folder with one program: show, tools, call, stop.
They got the text of `ai-try.md`, and one line more: tell me in five lines what was confusing.
Their app shows most tools by name only and cuts the long instructions, as real apps do. Nine
requests came with a design made for it (a bracket, a coat hook, a sealed case...).

## The merge before it

5a5322a649 is in (163db986, 0a4dc57c, 58a11900, 7eeb35e1). Settled besides the collisions: a
construction picked at the end of a sketch line means the line where only a line is of use, and asks
which when two meet; the overlap of a screw's thread is told in one line (2607 to under 1300
characters).

## Tests

On 87c7cdd6 and 5c6defbc: headless 1155 calls, 0 failed, 234 tools; documentation 268 items, 0
failed (recorded); AI agent 212; Auto Timeline 178 + 15; AI solid check 584, agent check 215, sketch
check 207, sheet and plastic 77; golden (on 58a11900) 726 passed, 2 known; 28 window scenarios of
this area, all passed. New: `unit/test_ai_everyday.py` (over 30 requests), ten cases in
`headless/ai_solid_check.py`.

Not from here: `unit/test_advice_readings_freecad.py` fails on 5a5322a649's own files. All 32 of its
checks pass, but its count still says 26.
