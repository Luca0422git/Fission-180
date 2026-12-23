# Injection Molding: will the plastic fill the mold?

On branch `next/simulation-molding`, 2026-12-23. For Luca. **In one line:** click where the plastic comes in, press Solve, and
see how it flows through the part. It is an **estimate**, and the program says so next to every number. The study is
still greyed in the list until somebody else has tried to break it.

## What it does

- Tells you whether the part fills, how long that takes, the pressure and clamp force it needs, how long it cools and what it weighs.
- Colours on the part: when each place fills, the pressure, weld lines (where two streams of plastic meet: weak and
  often visible), where air can be shut in, the wall thickness. The time slider plays the filling.
- Says what to try when it is hard to fill. Compares the configurations of a design. The AI can do all of it.

## How sure is it?

- Against textbook formulas it is a few per cent off (the table: [../../parity/simulation.md](../../parity/simulation.md)).
- With the plastic cooling in the mold no formula exists. I compared it with a slower, complete calculation of my own: 13 % too
  low to 6 % too high at normal filling speeds. If you type a filling time much longer than Automatic it can be up to 25 % too
  low; the program then says "at least" in front of the pressure.
- **It was never compared with a real molded part.** A real pressure can easily be 30 % off. Ask the molder before paying for a mold.

## What it does not do

- Only ABS, polypropylene and polystyrene: for the other plastics I found no published flow data. Those are greyed.
- The three plastics' numbers were read in search results, not in the papers themselves.
- No channels from the machine to the part, no packing, no shrinking or warping (greyed, with the reason).
- One body at a time. Very thick parts are only rough, and it says so.
- Weld lines are told where plastic goes round an opening or comes from two places. A line behind a thick rim without an opening
  is not told: I chose a missing line over a wrong one.

## Look at it in five minutes (once it is switched on)

1. A flat box 100 x 60 x 25 mm with 2 mm walls (Shell) and a hole in its floor; material ABS.
2. SIMULATION > New Simulation Study > Injection Molding. LOADS > Injection Locations: click the middle of the floor.
3. SOLVE, then drag the time slider. Weld Lines in the legend: one line, behind the hole.
4. MANAGE > Process Settings: Injection Time, Specified, 10 s. Solve again: the pressure now says "at least".
