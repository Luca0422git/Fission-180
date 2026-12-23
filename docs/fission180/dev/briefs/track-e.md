# Track E: Modal Frequencies, Structural Buckling, Thermal, Thermal Stress

Written before the code (2026-12-23). Outline 7.18. Solver: the CalculiX 2.23 and Gmsh already in the program; no new
library. Fusion's behaviour: public help and tutorials (`docs/fission180/dev/research/fusion-simulation.md`). "Guess" marks
what those do not say.

## What a person does

1. **New Study**: Modal Frequencies, Structural Buckling, Thermal and Thermal Stress are no longer grey. The gear (and
   Study Settings later) has what the type needs: Number of Modes, Frequency Range, Compute Preloaded Modes, Stress-free
   Temperature.
2. **Setup** as in Static Stress: materials, constraints, loads, contacts, mesh. The menus offer only what the type can use;
   the rest is greyed with the reason. Thermal and Thermal Stress get **Thermal Loads**: Applied Temperature, Heat Source,
   Convection, Radiation, Internal Heat.
3. **Pre-check**, **Solve**, **Results** as before. The AI connector does each of these steps too.

## What they get

| Study | Results | Said in words |
|---|---|---|
| Modal | One shape per mode, chosen in the legend ("Mode 1: 209.1 Hz"), animated; no unit, largest movement 1; list of frequencies with the share of the mass that moves in X, Y, Z | Which modes are the free part moving as a whole (0 Hz); with preload: that it buckles under these loads |
| Buckling | One shape per mode ("Mode 1: 3.25 x Load"); list of load factors | Below 1: it buckles under these loads. It holds that many times the loads. Only reversed loads buckle it. The material yields first |
| Thermal | Temperature, Heat Flux, Thermal Gradient; heat in and out per load | What each load gives or takes (W), and whether heat in equals heat out |
| Thermal Stress | Everything of Static Stress, and Temperature and Heat Flux | The stress-free temperature it was worked out from |

## How it works inside

- `simulation_studies_core.py` (no FreeCAD, no Qt): what each type offers, the solver's tables read, the rules below.
  `simulation_studies.py`: the document side, called from `simulation.Job` where the types part. Static Stress keeps its path.
- A mode is a result set, like a load case today: same object, same drop-down in the legend, one shared result mesh.
- **Modal**: `*FREQUENCY`. A mode is "rigid" when its shape is one (movement plus turning, piece by piece), not because its
  number is small. They are listed first and do not use up the Number of Modes (own choice). Preload: a static step first,
  then the frequencies on its stresses. Point masses are real masses here (a `*MASS` node tied to its faces).
- **Buckling**: static first (held? balanced? largest stress), then `*BUCKLE`. CalculiX only finds factors above 1 of the
  loads written and silently skips lower ones, so Fission 180 writes the loads very small, finds the first factor, then
  writes them so that this factor is 1.5 and solves again; the two must agree. The same with the loads reversed.
- **Thermal**: `*HEAT TRANSFER, STEADY STATE`, kelvin inside, °C / K / °F outside. Bodies that touch pass heat freely.
- **Thermal Stress**: the temperatures first, then the static solve with them on every node.
- Conductivity and expansion come from the physical material. Where the material has none the study says so and does not
  solve; a value of a material Fission 180 only *based* on another card (lead on copper) is never taken over silently.

## Left out, and said so in the program

- Load cases, adaptive refinement and safety factor for the types they do not fit; Separation and Rough contacts and bolt
  preload in Modal and Buckling (they open or slide: no single stiffness); time-dependent (transient) heat; radiation between
  parts; conductivity that changes with temperature; thermal contact resistance.
- Outside pressure on a round wall: the solver keeps the pressure's direction, the true factor can be a quarter lower: a note.

## How it is proven

Headless, against formulas, within a few percent, and better with a finer mesh: cantilever and free-free beam frequencies;
a mass on a beam; a pulled and a pushed beam; Euler's column held four ways, and loads 5 times too large; conduction through
a wall and three layers; a fin; radiation alone; a bar held at both ends and heated; a two-metal strip. Then: an inch design,
two bodies, a component, undo, save and reopen, Clone Study, an older static study (must not turn out of date), and today's
static benchmarks unchanged.

## Guesses

Number of Modes starts at 8 (Fusion's help does not say; 3 for buckling, which it does). Stress-free temperature 25 °C.
