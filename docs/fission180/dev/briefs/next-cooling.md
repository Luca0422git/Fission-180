# Electronics Cooling: how hot the parts get, with air moving around them (piece E, 2026-12-23)

Plan: [next-common.md](next-common.md). Outline 7.18. The air and heat solver is piece D (`air_*.py`).

## What a person does

1. SIMULATION > New Study > **Electronics Cooling**. The study takes the design's bodies as they are: a case, its lid, a
   board, chips, a heat sink. No air is drawn.
2. SETUP > **COOLING**, one dialog with a Type, each a row in the study's tree that can be edited, suppressed, deleted:
   - **Heat Source**: click the chips, type the watts each makes, and if known the highest temperature it may have.
   - **Fan**: click a hole, a flat face or the body of a drawn fan; the airflow (m³/h or CFM), or its free flow and its highest
     pressure from the data sheet; into the box or out of it (an arrow shows it).
   - **Vent**: click a hole or face that is a grille or a filter, with the open part of its area. A hole that is simply open
     needs nothing: it is open in the study too.
   - **Circuit Board**: click the board, type its copper layers; it then conducts well along itself and badly through.
   - **Temperature Limit** (a battery, a plastic part) and **Surface** (bare metal or painted: how much heat it radiates).
   - **Airflow**: room temperature, which way is down, standing on a table or free in the air, height above the sea.
3. Pre-check says in sentences what cannot work. SOLVE runs in the usual window: stages, a bar, Cancel.

## What they get

The parts coloured by temperature with the ordinary RESULTS tools (legend, probes, slice, report); a **Cooling** window: each
part's hottest temperature against its limit in words and colour, every fan's and vent's airflow, where the heat goes, and how
sure the numbers are; in the view a movable cut through the air (its speed or temperature), arrows, and lines the air follows.
Not settled: said first, in red, and nothing is called fine.

## How it works inside

- `cooling_core.py` (rules, no FreeCAD): the kinds and their options, sentences, copper to conductivity, emissivities, the
  verdict, the openings from picks. `cooling.py`: study to `air_grid_core.Case`, pre-check, the job, the results kept.
  `cooling_ui.py`: dialogs. `cooling_view.py`: the air drawn with Coin, the Cooling window.
- The study is an ordinary simulation study with items of a new family; `simulation_own.py` is the one hook for study types
  with a solver of our own (Shape Optimization uses it too).
- Each body's closed mesh goes to the solver, big bodies first, so a chip that sinks into its board wins. The space is the box
  and the air around it, open on all sides; a table is a wall below. So the inside of a case is found by itself: it is the air
  the case encloses, and air passes wherever there is a hole. A design that stands turned is worked out along its own faces.
- The temperatures are put on a mesh of the parts (Gmsh, each body by itself), so every results tool there is works; the air
  is kept beside it in the design file (compressed), or left out with "Keep results in the file" off.
- Out of date, clone, undo, save and reopen: as every study, from the study's data and items.

## Left out, and said in the program

Changes over time (warming up); water; parts radiating to each other (each radiates to the room only); heat paste and gaps
between parts that touch (perfect contact); traces and vias one by one (the board is even); a fan's swirl; dust. Several
load cases in one study (Clone Study does it).

## How it is proven

The solver's own benchmarks are piece D's. Here, end to end from a design with the study's own items (`cooling_check.py`): the
heat that goes in comes out (energy balance); a wall with heat through it and a board's conductivity against the formulas; a
fan's airflow warms the air by P / (rho c Q); a vented and a fanned box are cooler than a closed one, in that order; heated
upright plates against the published channel correlation (Bar-Cohen and Rohsenow 1984); save, reopen, undo, inches.

## Fusion, and what is a guess

From its public help (read through a search: the pages themselves could not be opened here): the study asks for heat inside the
components, a temperature threshold per component, a fan made from a drawn fan body with a fixed airflow and a Flip, an air
space made by itself, gravity on, 25 °C, natural airflow without a fan. **Fission 180's own**: vents with an open share, fan
curves, the Circuit Board and Surface items, the table, the words. **Guesses**: Fusion's exact dialog fields, and that a
simple hole needs nothing there either. Fusion's idealised heat sink is not copied: the sink is solved as it is drawn.
