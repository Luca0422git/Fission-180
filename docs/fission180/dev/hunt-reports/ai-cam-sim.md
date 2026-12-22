# Report: ai-cam-sim (branch parity/ai-sheet-plastic)

I was the AI app in MANUFACTURE and SIMULATION: six jobs through `fission180-cli mcp --headless` (a real MCP session) with
nothing but the connector's own words. Then the causes were fixed and the jobs run again.

## Next

- [x] First run, fixes, checks, second run
- [ ] Wide suites on the final code (see Tests run)

## The six jobs, before and after

"Wrong, said fine": a result that was not right while the answer said Done or "no problem". "False alarm": a right result
reported as wrong. Seconds are the server's own time on the sandbox.

| Job | Calls | Failed | Wrong, said fine | False alarms | Seconds |
|---|---|---|---|---|---|
| Bracket milled from two sides, NC programs | 40 -> 28 | 6 -> 0 | 2 -> 0 | 1 -> 0 | 18.9 -> 28.3 |
| Turned shaft (Fission 180 has no turning) | 3 -> 1 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0.1 -> 0.1 |
| Name plate, engraved, cut out with tabs | 27 -> 17 | 3 -> 0 | 2 -> 0 | 1 -> 0 | 9.5 -> 30.7 |
| Shelf bracket, 300 N, one improvement round | 15 -> 19 | 1 -> 0 | 1 -> 0 | 0 -> 0 | 1.4 -> 4.8 |
| Clip with contact | 15 -> 15 | 0 -> 0 | 0 -> 0 | 1 -> 0 | 1.4 -> 3.6 |
| Heat sink | 13 -> 12 | 0 -> 0 | 2 -> 0 | 0 -> 0 | 5.3 -> 14.6 |

How to read it honestly:

- The second run repeats calls I knew would work, so fewer calls and failures are partly my knowing better. Of the 10 failed
  calls, 5 had a cause that is fixed (four times the tool numbers or a changed tool size, once the text's id).
- **The seconds went up.** Two reasons: every toolpath is now played against the part before the answer (measured alone: 0.3 to 0.9 s
  an operation for the bracket), and the second run shared the computer with test suites, so those numbers are too high.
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

(filled in below when the suites end)

## Change list

- A face mill goes down beside the stock instead of into it. Generate old Face toolpaths again.
- Pockets with open ends are cleared right to the end.
- Simulate no longer reports stock left beside a pocket's walls, a tap in its own hole, or a drill coming out of the bottom.
- AI: every toolpath is checked against the part at once, and a program that cuts into the part is never called fine.
- AI: tools get their own numbers, so a program with several tools can be written without extra steps.
- AI: stress results say when the highest value sits on a support or in a sharp corner, and what the stress is away from it.
- AI: plans say first when something is not possible (turning on a lathe, temperatures).
