# Electronics Cooling: does the chip get too hot?

On branch `next/gen-e`, 2026-12-23. For Luca. **In one line:** draw a case, a board and a chip, type the chip's watts, and
Fission 180 says how hot every part gets with the air moving round it, by itself or with a fan. It is in no release yet.

## What works, and how it was proven

| What | Proof |
|---|---|
| New Study > Electronics Cooling, COOLING > Cooling (Heat Source, Fan, Vent, Circuit Board, Temperature Limit, Surface), Airflow Settings, Solve, the results | `sim_cooling`: real clicks in the real program from the ribbon to the results, 38 checks; its pictures looked at |
| The air is found from the drawn parts: nobody draws air | open, closed and turned designs in `cooling_setup_check` (9 cases) |
| The numbers | two warm plates: 5 % above the published formula; the air behind a fan: 26.5 °C, 26.7 by hand; the solver's own comparisons with published measurements are in `parity/electronics-cooling.md` |
| The heat that goes in comes out | within 0.03 % |
| Undo, save and reopen, out of date, clone, Cancel, inches (°F, BTU/h, CFM) | `cooling_setup_check` |
| Claude sets it up, solves it and reads it alone | `cooling_check`, case `by_ai`, and a recipe in the AI docs |

## What does not work, or not well

- **Open: a fault in the solver when air makes eddies** (behind a chip or a step, so mostly with a fan). The air stays restless
  where it should stand still, and the average is called settled. It is found and being repaired; until then the numbers with a
  fan, also the ones here, may move.
- **Fast air (a strong fan) is rough.** A chip or fins in it came out too hot next to measurements. By how much is open until
  that fault is repaired. The results say when the air is that fast.
- **Narrow slots and fins need the Normal or Fine grid.** On the Fast one parts beside them look cooler than they are. The results
  say so, and such a part is not called fine when it is near its limit.
- **The closed case is only roughly confirmed**: its walls get 10.7 °C warmer than the room, 7.6 by a simple sum by hand.
- The checks here ran on small grids (12,000 cells) because the computer was shared. Normal has about 200,000 and took 2 min 20 s.
- Not there: heat that comes and goes over time, paste and gaps between a chip and its cooler, a fan's swirl, water, sunshine.
- The program was only run on Linux, not on Windows.

## Decided without asking

- **Radiation is on**, as in real life. In a closed plastic box it carries more than half of the heat.
- **A part is amber when it has less than 10 °C to go**, or less than the calculation can be sure of.
- **Not settled = red**, whatever the numbers say, and no part is called fine.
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
7. SOLVE > Solve. (FIVE)
8. In the results window choose On a Cut > **Air Speed** and tick **Airflow lines**: the warm air rises off the board.
9. Change the chip to `3 W` (double-click Heat Source 1 in the browser) and solve again.

## Next

- Fast air over chips and fins: closer to the measurements.
- Contact between a chip and its cooler (paste), and heat that comes and goes over time.
- A run on Windows, and a real case measured with a thermometer against the study.
