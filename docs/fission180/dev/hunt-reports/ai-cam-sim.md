# Report: ai-cam-sim (branch parity/ai-sheet-plastic)

I was the AI app in MANUFACTURE and SIMULATION: six jobs through `fission180-cli mcp --headless` (a real MCP session) with
nothing but the connector's own words. Then the causes were fixed and the jobs run again.

## Next

- [x] First run, fixes, checks, second run
- [x] Wide suites (see Tests run)

Third list from the parent (2026-12-22, 09:04):

- [ ] The window's Post Process compares with the part before it writes
- [ ] Curved open sides of pockets are run out
- [ ] Simulation benchmarks, smoke test and journeys once
- [ ] The danger hunt of every operation: its own report, `cam-safety.md`
- [ ] What a person asks after the part exists: its own report, `ai-papers.md`

## The six jobs, before and after

"Wrong, said fine": a result that was not right while the answer said Done or "no problem". "False alarm": a right result
reported as wrong. Seconds: the second run's calls on the old code and on the new, on a quiet machine.

| Job | Calls | Failed | Wrong, said fine | False alarms | Seconds |
|---|---|---|---|---|---|
| Bracket milled from two sides, NC programs | 40 -> 28 | 6 -> 0 | 2 -> 0 | 1 -> 0 | 13.1 -> 10.5 |
| Turned shaft (Fission 180 has no turning) | 3 -> 1 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0.1 -> 0.1 |
| Name plate, engraved, cut out with tabs | 27 -> 17 | 3 -> 0 | 2 -> 0 | 1 -> 0 | (note) -> 9.7 |
| Shelf bracket, 300 N, one improvement round | 15 -> 19 | 1 -> 0 | 1 -> 0 | 0 -> 0 | 2.7 -> 3.0 |
| Clip with contact | 15 -> 15 | 0 -> 0 | 0 -> 0 | 1 -> 0 | 1.2 -> 1.2 |
| Heat sink | 13 -> 12 | 0 -> 0 | 2 -> 0 | 0 -> 0 | 5.6 -> 10.5 |

How to read it honestly:

- The second run repeats calls I knew would work, so fewer calls and failures are partly my knowing better. Of the 10 failed
  calls, 5 had a cause that is fixed (tool numbers twice, a changed tool size, a tap's break-through, a text's id).
- Seconds: the old code refused one of the bracket's programs and a tool change, so it did a little less. On the name plate it left
  the letters out, so there is nothing to compare. The heat sink's extra time is FreeCAD's engine, on nine gaps that now reach the
  ends, and the search for those ends.
- The first run of the shelf bracket stopped before the improvement round; the second has it (4 calls more).

### By hand against the answers

- Shelf bracket: 300 N x 97.5 mm / (30 x 5 x 5 / 6) = 234 MPa, safety 276 / 234 = 1.18. The answer was 0.55 (the rim of a screw hole
  held perfectly stiff). Now it says that, and gives 259 MPa and 1.06 away from the screws.
- Improved (leg and arm 10 mm, fillet 8): about 27000 / 500 = 54 MPa; the answer 56 MPa, safety 4.9 away from the screws. The
  target of 3 is met there; at the rim itself it reads 2.1, and the answer says both.
- Clip: 3 E t d / (2 L^2) about 20 MPa; the answer 19.1.
- Plate pushed 2 mm at its end: 3 E I d / L^3 = 443 N; the answer 431 N.

## Fixed

1. **A face mill went straight down into the stock.** FreeCAD starts with the cutter's middle on the stock's edge. Now it goes
   down beside the stock, the cutter's radius + 2 mm outside it, and feeds in; the same between two depths. Saved Face
   toolpaths read "needs regenerating".
2. **A toolpath into the part was said by cam_simulate only.** cam_operation, cam_edit, cam_generate and cam_post now play the toolpath
   and say what it cuts into the part (area, depth, place), rapid moves into the stock and holder hits. cam_post counts
   them as problems ("do not run it as it is"). Engrave, Trace, 2D Chamfer, Slot and spot drills may mark a part on purpose: there it is
   said, not called a mistake.
3. **Pockets with open ends** left stock there (the heat sink's gaps: 20 mm high). The tool now runs out over a straight open
   side, when no part of the model stands within its reach. A closed end stays closed (checked).
4. **"Up to 8 mm of stock is left" after a perfect pocket**: the wall beside the floor was counted. Right now, in the
   window's Simulate too.
5. **False alarms**: a tap in its own hole was a gouge; a drill coming back up out of the stock's bottom was a crash.
6. **A tap whose hole is not drilled** is said (it would break). A break-through depth for a tap or drill was kept and did nothing; now
   it is done, and how far a drill goes below the stock is said.
7. **Tools described in a call were all number 1**, so the program was refused. Each gets its own number, the same tool keeps
   its number. `cam_edit` takes only the size that changes.
8. **One pass much deeper than the tool's stepdown** is said, unless earlier operations took the material already.
9. **cam_simulate's answer was no valid JSON** when nothing was left on the part (-Infinity).
10. **Simulation says what a result is worth**: the highest stress on the edge of a support or in a sharp inside corner (it climbs with
    every finer mesh) with the stress and safety factor away from it; a part held only in its holes; movements too large for a linear
    calculation; the force the supports carry (a load in the wrong unit shows there).
11. **"Nothing pushes on the model"** is not said any more when a constraint moves a face.
12. **plan_approach** says first what Fission 180 does not have (turning, thermal), and knows "will it stay under 70 degrees".
13. **The connector without a window worked the design's signature out again at every step** (42 times for one plate). It now keeps it until
    the design changes, as the window does.

## Decided (Fusion not confirmed)

- 2 mm between the face mill and the stock where it goes down, and half a millimetre past an open pocket end: my numbers.
- An open pocket side runs out by itself. I did not check how Fusion chooses this.
- Pocket toolpaths made before stay valid: they are safe, they only leave stock. Generate them again to clear the open ends.
- "Away from a support" is two mesh elements; "on it" is three quarters of one.

## Not done, not confirmed

- The window's Post Process does not compare with the part (Simulate does). Worth doing: it takes about a second.
- The comparison looks from above, column by column: an undercut is not seen, and marks narrower than a grid cell (0.2 to 0.5 mm)
  next to a wall are not either. Very long programs (over 60000 moves) are not compared in every answer; the answer says so.
- Curved open sides of a pocket are not run out; an adaptive clearing in a narrow open groove still goes straight down at
  the open end, half over the stock.
- Fusion's own behaviour was not looked up on the web for this list; what is above follows from the parts.

## Wishes for others

- A described tool has no holder, so holder hits are only found with library tools.

## For the parent

- `docs/ai` must be generated again: cam_edit, cam_operation (tool and options), and recorded answers of cam_*, solve_study and study_results.

## Tests run

- This list's own check, `Fission180Tests/headless/ai_cam_sim_check.py`: "ai cam sim check done 62", none BAD. On the code this
  branch started from: 35 lines BAD, 52 checks reached.
- golden, whole: "{'pass': 718, 'error': 2, 'xfail': 2}"; the two pinned the face mill's old way down (62 -> 69 and 104 -> 111 = 5 + 2 mm
  beside the stock). Corrected, then "cam_": "{'pass': 3}". After the last change to flat patterns: "sm" 79 pass, "flat" 37 pass.
- "headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing" (2 failed before their two numbers got the same + 7 mm);
  run again after the last code change, the same line
- "agent summary: 81 checks, 0 failed"; "rebuild summary: 6 parts, 178 checks, 0 failed"; "rebuild-mcp summary: 15 checks, 0 failed"
- "docs summary: 259 items, 18 failed": 17 are recorded answers that now say more (the parent records them again), 1 was a
  recipe looking for "the checker found no problem": the words are back in the answer, the docs run was not repeated.
- "leads check done 220", none BAD; the Manufacture hunt check, moves and Simulate view tests OK
- whole unit suite without FreeCAD, 7053 tests: 5 failed. 4 are docs/ai out of date (the parent generates it); 1 was a raw
  removeSplitter in two of my own lines of the first list, fixed and OK since.
- A mistake of mine, found in time: I first timed "old" against "new" with a profile that loaded the new code both times.
- windows: 39 simulation scenarios, 12 Manufacture scenarios and 5 flat pattern scenarios PASS. Three of the Manufacture ones
  (book_cam_operations, _orientation, _program) had the face mill's old place in them and were given the new one.
- Not run: the simulation benchmarks (`--only sim`; no solver code changed), the smoke test and the journeys.

## Change list

- A face mill goes down beside the stock instead of into it. Generate old Face toolpaths again.
- Pockets with open ends are cleared right to the end.
- Simulate no longer reports stock left beside a pocket's walls, a tap in its own hole, or a drill coming out of the bottom.
- AI: every toolpath is checked against the part at once, and a program that cuts into the part is never called fine.
- AI: tools get their own numbers, so a program with several tools can be written without extra steps.
- AI: stress results say when the highest value sits on a support or in a sharp corner, and what the stress is away from it.
- AI: plans say first when something is not possible (turning on a lathe, temperatures).
