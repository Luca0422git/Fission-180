# Electronics Cooling: does the chip get too hot?

On branch `next/gen-e`, 2026-12-24. For Luca. **In one line:** draw a case, a board and a chip, type the chip's watts, and
Fission 180 says how hot every part gets with the air moving round it, by itself or with a fan. It is in no release yet. Its card
in New Study is switched on, on this branch.

## What works, and how it was proven

| What | Proof |
|---|---|
| New Study > Electronics Cooling, COOLING > Cooling (Heat Source, Fan, Vent, Circuit Board, Temperature Limit, Surface), Airflow Settings, Solve, the results | `sim_cooling`: real clicks in the real program from the ribbon to the results, 50 checks; its pictures looked at |
| The air is found from the drawn parts: nobody draws air | open, closed and turned designs in `cooling_setup_check` (28 cases) |
| The numbers | 19 cases, all pass: two warm plates 10 % above the published formula; the air behind a fan 26.6 °C, 26.7 by hand; the outside of a shut steel box 13.7 °C over the room, 13.9 by hand. All of them: `parity/electronics-cooling.md`. The solver against published measurements: `dev/bench/air-5.md` |
| The heat that goes in comes out | within 0.1 % in every case |
| The window stays quick while it solves: the airflow is worked out by a second, invisible Fission 180 (`own_process.py`) | `sim_cooling`: the airflow takes 22 s in the window and 21 s alone, the window never waited longer than 0.04 s; Cancel, a crash and closing Fission leave nothing behind (`test_own_process`, on Linux) |
| Numbers that do not add up are never judged | when more than 5 % of the heat is missing, no part is called fine or too hot, whatever the solver says of itself |
| A wall that is too thin for the calculation is never quietly left out | the study does not solve then and names the part; checked on grids made by hand (`lost_on_the_grid`) and on closed cases of 12 to 120 cm with 1, 2 and 3 mm walls |
| A grille clicked on a plain wall or lid opens only that wall, not the side walls, the floor or a rib behind it | `cooling_setup_check`, case `grille_not_drawn` |
| A grid that is too coarse is not trusted | when another grid changes a part a lot, the study does not call it cool enough but says "Not judged: use a finer grid" (over its limit: "Too hot (use a finer grid to be sure)"), in the table, on the model, in the report and in Claude's answer (`few_cells`) |
| What the words say may be much warmer is never green | grille holes of unknown size, fast air, a grid too coarse outside: amber, with how warm it may get (`no_green_past_a_doubt`) |
| A gap too narrow for the grid is counted | a chip, a spreader, 0.09 mm of air, a sink: 256 °C, and 267 with 0.11 mm, which the grid has. Before, 0.09 mm counted as touching and gave 139 °C (`through_a_part`, `across_the_air`) |
| A board on four posts, with empty holes, pins or screws | the chip gets as hot as without the posts, within 1 °C, and is judged (`board_on_posts`) |
| No heat gets lost | the heat in the calculation is compared with the heat typed in; if some is missing, nothing is judged. Heat on a body that is a fan or a grille is refused (`no_heat_gets_lost`) |
| An edit does not move the fan | a face that gets another number is found again by its shape, and the study says so; a hole that is gone is asked for (`after_an_edit`) |
| Holes that are drawn are measured | nobody has to type how open a drawn grille is, neither in the dialog nor Claude (`holes_as_drawn`) |
| A guard on a fan's hole | it brakes a fan that has a data sheet: 1.02 instead of 2.95 m³/h, the chip 76.4 instead of 68.9 °C (`guard`). Two fans in one hole are refused before Solve |
| Old results are never green | "Out of date: solve again" is the headline then (`out_of_date`) |
| Two studies can solve at the same time | each gets the same numbers as alone, to the last digit (`two_at_once`, with the real solver) |
| Undo, save and reopen, out of date, clone, Cancel, inches (°F, BTU/h, CFM) | `cooling_setup_check` |
| Claude sets it up, solves it and reads it alone | `cooling_check`, case `by_ai`, and a recipe in the AI docs |

## What does not work, or not well

- **With a fan the answer may be "did not settle".** Air behind a fan often keeps swinging. When it swings evenly
  that is fine: the study gives both numbers and judges by the higher one. When it does not come back to the same numbers it shows red,
  and no part is judged. In the test case the air came to rest on the small grid and kept swinging evenly on the
  Normal one.
- **Parts that stand alone in a fan's air come out too hot.** A measured heated bar warmed up to about 47 % less than calculated.
  The cause is not found. It errs on the safe side, and the results of every case with a fan say it.
- **Narrow slots and fins need the Normal or Fine grid.** On the Fast one parts beside them look cooler than they are. The results
  say so, and such a part is not called fine when it is near its limit.
- **The numbers are new.** On the last day a finer board and thinner first cells of air moved the chip in one test from 96.9 to
  88.5 °C, although the study had said "may be off by 1.9 °C". The main cause is known and mended: the board was
  only one cell thick on both grids, so comparing them could not show it. Tested since on four small cases against a very fine
  grid: right in 9 of 12, and in the other 3 the chip was shown up to 5 °C too hot, never too cool. The study now states a wider doubt, which
  would cover all 12, but it was set from these same runs, so that is no new proof. That only tests the grid, not
  the distance to a real box. Keep room below a limit.
- **The checks ran on small grids** because the computer was shared. Two cases also ran on Normal: with a fan (198,000 cells,
  5 and a half minutes) the chip came out at 64.7 °C there and 68.7 °C on the small grid; with two grilles (2 minutes) at 88.5
  and 91.2 °C. So use Normal for numbers.
- **Green needs a lot of room.** Everything that may make a part warmer counts against a green, and the doubts are added up. In the test case
  with a fixed-flow fan on Normal the chip shows 64.7 °C and is green against 85 °C, with all doubts it could reach 80. On the
  small grid, or with a fan from its data sheet, the same chip is amber: "Under its limit, but not surely". That is on purpose.
- **A fan with a fixed flow always moves that much air**, whatever is in its way. Look at its pressure in the results: a small fan
  makes some tens of Pa at most. With the numbers from its data sheet the study finds the real flow.
- **Short upright fins without a fan** (5 mm) come out up to 22 % too warm against the published numbers. Not explained.
- **Black paint in a closed cabinet** helps in reality by 22 °C, in the study by 16.
- **Fins in a fan's air need 4 cells between them**, or they read up to 30 % too hot.
- **A round or slanted part that is thin all over** (a sleeve, a wrapped foil) is not judged, nor what touches it: the grid makes it thicker than it is. Flat
  lids, trays, pads and foils are fine, and so are round cans and cases with round corners. Thin walls that stand slanted
  are worked out in steps: how much heat they spread is a rough guess. The results say so.
- **Fast, whirling air** takes up heat within about 20 % of what is calculated. Such a part is only green with that much to spare.
- **Fine holes in a grille that is not drawn**: give the Vent its Hole Size, or parts may get warmer than shown. The study asks for it,
  and without it most parts are amber.
- Not there: heat that comes and goes over time, paste and gaps between a chip and its cooler, a fan's swirl, water, sunshine.
- The program was only run on Linux, not on Windows.

**Five ways a part may be shown too cool** (the dangerous side):

1. Narrow gaps with few cells across: too much air goes through. The study says by how much; Normal or Fine helps.
2. A gap under 0.03 mm between round or slanted faces counts as touching. Wider ones, and every gap between flat faces, are counted as still air.
3. Fast, whirling air between plates: 5 to 9 % too much heat taken up.
4. A grille without its Hole Size: fine holes hold air back more than the study knows. It asks for the size.
5. A thin slanted or round sheet between a warm part and fins: too little heat may reach the fins, so parts beside them may be warmer. The results say so, and nothing is green there without a lot of room.

## Decided without asking

- **Radiation is on**, as in real life. In a closed plastic box it carries more than half of the heat.
- **A part is amber when it has less than 10 °C to go**, or less than the calculation can be sure of.
- **Not settled = red**, whatever the numbers say, and no part is judged.
- **A hole is a hole.** Vent is only for grilles and filters that are not drawn hole by hole.
- **The case stands on a table** (no air under it) until Airflow Settings says it is free in the air.
- Fusion's help pages could not be opened from here (blocked); its behaviour was read from search extracts. What is
  a guess is marked in `parity/electronics-cooling.md`.

## Look at it in five minutes

It needs a build of this branch (there is none yet).

1. New design. SOLID > CREATE > Box: 80 x 50 x 1.6 mm. This is the board.
2. Box again, on top of the board: 16 x 16 x 2 mm, Operation **New Body**. This is the chip.
3. Workspace menu (top left) > SIMULATION. In New Study choose **Electronics Cooling** > Create Study.
4. COOLING > Cooling. Type is Heat Source. Click the chip, type `1 W`, tick the limit, type `85`, OK.
5. COOLING > Cooling again, Type **Circuit Board**, click the board, OK.
6. COOLING > Airflow Settings, Grid **Fast**, OK.
7. SOLVE > Solve. It took 16 seconds here. The chip should get to about 61 °C, 24 °C under its limit, in green.
8. In the results window choose On a Cut > **Air Speed** and tick **Airflow lines**: the warm air rises off the board.
9. Change the chip to `3 W` (double-click Heat Source 1 in the browser) and solve again: now about 121 °C, too hot, in red.

## Next

- Fast air over chips and fins: closer to the measurements.
- Contact between a chip and its cooler (paste), and heat that comes and goes over time.
- A run on Windows, and a real case measured with a thermometer against the study.
