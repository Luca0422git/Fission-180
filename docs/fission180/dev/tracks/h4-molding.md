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
- With the plastic cooling in the mold no formula exists. Compared with a slower, complete calculation it is 17 % too low to 14 % too
  high at the Automatic filling time, and up to 44 % too high at a tenth of it. If you type a longer time it comes out too low: up to
  about 27 % at twice the time, about half at five times. The program then says "at least", and how much it can be. (An independent
  review found the first comparison wrong and corrected it.)
- **The clamp force is only what the melt presses while it fills.** The machine also has to hold the packing after that, which is
  much more, so the range molders count with stands next to it.
- **The mesh plays a part.** The same tray, cut into small pieces in four different ways, gave 22, 23, 25 and 27 MPa, and smaller pieces
  did not make it surer. So if one version of a part needs 23 MPa and another 26, that is no difference you can rely on.
- **"Polypropylene" is not one plastic.** The numbers I found are for a stiff-flowing polypropylene and an easy-flowing polystyrene. The
  ones usually molded need roughly 0.6 times (polypropylene) and 1.3 times (polystyrene) the pressure shown. The program says so where
  you choose the plastic and next to the results.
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
