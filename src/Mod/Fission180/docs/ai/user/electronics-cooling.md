<!-- A copy of docs/fission180/electronics-cooling.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Electronics Cooling: does it get too hot?

SIMULATION > New Simulation Study > **Electronics Cooling** finds out how hot the parts of a box with electronics get, with
the air moving around them: by itself (warm air rises) or pushed by a fan. You do not draw any air. Fission 180 finds it: it is
the space your parts leave free.

## In five minutes

You need a design with a case (and its lid), a board, and a block for every chip that gets warm. A chip can be a plain box of
the right size. Give each body its material first (MODIFY > Physical Material): plastic keeps heat in, aluminium carries it away.

1. SIMULATION > **New Simulation Study**, choose Electronics Cooling.
2. COOLING > **Cooling**. Type: **Heat Source**. Click the chip and type its heat in watts. Tick Limit and type the highest
   temperature its data sheet allows (85 °C is usual).
3. The same dialog, Type **Circuit Board**: click the board. Its copper spreads the heat; without this the board counts as
   plain material and the chip comes out too hot.
4. A fan? Type **Fan**: click the hole it blows through and type its airflow (m³/h, CFM and l/s all work). The arrow shows
   which way the air goes; Flip turns it round.
5. A grille? Cut the slots and you are done: a hole is a hole. Use **Vent** only for a grille you did not draw, or for a filter.
6. **Solve**. The results open by themselves.

## What you see

- Your parts in colours, blue (as cool as the room) to red (the hottest place).
- The **Cooling Results** window: every part, its hottest place, what it may have, and whether that is fine. Green: cool enough.
  Amber: less than 10 °C to go, or less than the calculation can be sure of. Red: too hot.
- How much air every fan and vent moves, and how warm it leaves.
- **The air**: a cut through it in colours (its speed or its temperature), arrows, and lines that show the way the air takes. The
  slider moves the cut.
- **How sure**: Fission 180 calculates on two grids and tells you how much the finer one changed. "Did not settle" in red means:
  do not use these numbers.
- **Not judged: use a finer grid**: the part is shown under its limit, but the coarse grid leaves too much doubt: more than a quarter
  of the part's rise over the room, or more than its way to the limit. Do not read it as fine. Choose Normal or Fine in Airflow
  Settings and solve again.
- **Too hot (use a finer grid to be sure)**: over its limit, with as much doubt. Take it as too hot until a finer grid says otherwise.
- **Under its limit, but not surely**: something the results name (narrow gaps, fast air, grille holes of unknown size) may make the
  part so much warmer that it could pass its limit. The headline says how warm it may get.
- **"... are drawn with a little air between them"**: a gap too narrow for the grid's cells (a tenth of a millimetre, or a pin or a screw
  with some play in its hole). It is counted as still air that holds the heat back, as wide as your drawing has it, on every
  grid. If the parts really touch, draw them together: they are cooler then.
- **Not judged: a part in the heat's way is too thin for the grid**: a thin sleeve or a curved layer was made as thick as a cell, or is
  too small to have a temperature of its own. The number is a rough guess. A finer Grid may have it; else draw it thicker.
- **Not judged: it is a fan or a vent**: a body you clicked as a fan or a grille has no temperature of its own.
- **Out of date: solve again**: the design or the study changed after the solve. Nothing is green then.

When an edit moves or renumbers the face a Fan or Vent sits on, Fission 180 finds it again by its shape and says so. Look whether it is
the right place. When the hole is gone, the study asks you to pick again and does not solve.

The other RESULTS tools work as in every study: probes, slice, min / max, report.

## The kinds of items

| Type | Click | Type in |
|---|---|---|
| Heat Source | chips, coils, batteries | the watts each one makes; the highest temperature it may have |
| Fan | the hole, the flat face it sits on, or a fan drawn as a body | its airflow, or from its data sheet the free airflow and the highest pressure |
| Vent | the holes of a grille, the flat face it is in, or a filter drawn as a body | nothing where the holes are drawn: Fission 180 measures them. Else how much of it is open and the **Hole Size**; what a filter takes |
| Circuit Board | the board | copper layers, their thickness, how much is copper |
| Temperature Limit | a battery, a plastic clip | the highest temperature it may have |
| Surface | a part whose surface you know | how much it radiates: paint and plastic 0.9, bare metal 0.1 |

A Vent or Fan on a flat wall that has no hole drawn takes the whole wall between its side walls. For a smaller grille, draw the
hole first, or a thin plate where the grille is, and click that.

A body that is a fan or a grille cannot make heat in the study: put the heat on another body.

**Airflow Settings** has the room temperature, which way is down, whether the case stands on a table or hangs free, heat
radiation, the height above the sea, and the grid. Fast is a first look; Fine takes longer.

A fan's data sheet names two numbers: the free airflow (nothing in its way) and the highest static pressure (nothing gets
through). A real case is in between. Choose **Data sheet** in the Fan's dialog and Fission 180 finds where.

## If it is too hot

- Holes low on one side and high on the other let warm air out by itself. One hole does little.
- Lay the fan's way over the hot part, and give the air a way out that is as big as the fan.
- Aluminium that touches the chip and is big spreads the heat. More copper in the board does the same.
- Copy the study (Clone Study in the browser), change one thing, solve again, compare.

## What it does not know

In five ways a part may really be **warmer** than shown, the dangerous side:

- **Narrow gaps with few cells across** (slots, fins, parts close together): too much air goes through. The results say by how much;
  a finer grid helps, and a part is amber then, not green, when it could pass its limit.
- **A hairline gap under 0.03 mm between round or slanted faces** counts as touching: round parts are calculated with small flat sides, so
  such a gap cannot be told from a part that fits. Wider ones, and gaps between flat faces, are counted as still
  air. That was tried with pins (round, square, leaning, with a thread), small feet, a foil and slightly tilted blocks, and came within about 15 % of a
  calculation by hand on a fine enough grid. On a coarse one the gap round a pin can hold back twice what it really does (the warm side).
- **A thin slanted or round sheet between two parts** (a sleeve, a leaning pad): the grid makes it thicker than it is, so too little heat may
  get to the part behind it, fins for example, and what is beside them may really be warmer than shown. The results say so, and no part is green
  then unless it has as much room again as its rise over the room. Is it a touching pad that leans only a little (2 to 8 degrees), then it can also pass
  up to 1.4 times too much heat, which made a chip 3 °C too cool. Draw pads flat to the sides of the case where you can.
- **Fast, whirling air between plates**: it takes up 5 to 9 % more heat than in reality.
- **A grille without its Hole Size**: fine holes (a few mm) hold slow air back much more than their open share says. Holes you drew
  are measured; for a grille you did not draw, type the size. Solve and the results remind you.

And the rest:

- It is the state after a long time. How fast something warms up is not in it.
- Parts that touch pass heat perfectly. Real chips sit on solder, paste or a thin gap, which makes them a little hotter.
- The board is one even plate: no single traces.
- A fan blows straight. Real ones swirl.
- A part that stands alone in a fan's air may really be cooler than shown: a measured bar warmed up to about 47 % less.
- Fins in a fan's air need 4 cells or more between them (Normal or Fine grid): with fewer they can read 30 % too hot.
- A fan is taken as half open to heat radiation, a Vent as open as you say. Its bars get as warm as the case.
- Air behind a fan can keep swinging. When it swings evenly, the study gives both numbers ("81.7 °C, up to 82.4 °C") and
  judges a part by the higher one. When it does not come back to the same numbers, the study says it did not settle and calls no part cool enough or too hot.
  Even swings are a good sign, not a promise that the numbers are right.
- The air is worked out in small boxes. Should a wall be too thin for them, Fission 180 does not solve and names the part:
  choose a finer Grid (Airflow Settings), or draw the wall thicker. Thin walls that stand slanted are worked out in steps,
  and how much heat they spread is a rough guess.
- Dust, water and phase change are not in it.

A real case differs from the best calculation by several degrees. If a part comes out close to its limit, measure it.

## With Claude connected

"The chip makes 3 W and may have 85 °C. Is this box cool enough without a fan? If not, where should I put slots?" Claude can set
the study up, solve it, read every number, change the design and try again.
