# Electronics Cooling: does the chip get too hot?

On branch `next/gen-e`, 2026-12-23. For Luca. **In one line:** draw a case, a board and a chip, type the chip's watts, and
Fission 180 says how hot every part gets with the air moving round it, by itself or with a fan. (DRAFT)

## What works, and how it was proven

| What | Proof |
|---|---|
| New Study > Electronics Cooling, COOLING > Cooling (Heat Source, Fan, Vent, Circuit Board, Temperature Limit, Surface), Airflow Settings | (GUI) |
| The air is found by itself from the drawn parts | turned designs, open and closed cases, `cooling_setup_check` (9 cases) |
| The numbers | (TABLE) |
| All the heat that goes in comes out | within 0.01 % in every case |
| Undo, save and reopen, out of date, clone, Cancel, inches (°F, BTU/h, CFM) | `cooling_setup_check` |
| Claude sets it up, solves it and reads it alone | `cooling_check`, case `by_ai`; a recipe in the AI docs |

## What does not work, or not well

## Decided without asking

- **Radiation is on**, as in real life. In a closed plastic box it carries more than half of the heat.
- **A part is amber when it has less than 10 °C to go**, or less than the calculation can be sure of.
- **Not settled = red**, whatever the numbers say, and no part is called fine.
- **A hole is a hole.** Vent is only for grilles and filters that are not drawn hole by hole.
- **The case stands on a table** (no air under it) until Airflow Settings says it is free in the air.
- Fusion's help pages could not be opened from here (blocked); its behaviour was read from search extracts. What is
  a guess is marked in `parity/electronics-cooling.md`.

## Look at it in five minutes

## Next
