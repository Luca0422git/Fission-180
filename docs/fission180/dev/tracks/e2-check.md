# Track E2, checked: simulation, second round

Pushed to `track/e-check` (the only branch this session may push to), on top of `track/all`.

## New

1. **A mesh too coarse for thin walls is said before the solve**, with the size to choose: "Lid's walls are about 2 mm thick and its mesh
   elements about 12 mm long: too coarse for them, so it seems stiffer than it is ... Set the Average Element Size to 4.1 mm or less".
   Measured on eleven shapes first: a housing at 12 mm is 22 % too stiff, at the proposed 4.1 mm within 5 %. Ribbed plates, angles and
   strips held at one end stay within 4 % whatever the size, and get no warning in Static Stress. With "Size elements to thin walls" on, as
   it is at first, none of the shapes tried gets one. Table: `parity/simulation.md`, "Coarse meshes on thin walls".
2. **Heat goes through a bolt** in Thermal Stress: 19.63 W for a 10 mm steel bolt, 20 mm long, 100 degrees between its ends; the formula k A / L says the
   same to 0.01 %. A part that only a bolt cools can now be solved. A note says how much flows, and from which end.

## Not in it

- One thickness is taken for a whole body: a thin wall on a thick block gets no warning.
- A Thermal study still takes no connectors, so its bolts carry no heat; Thermal Stress does.
- A real bolted joint resists heat where the faces meet; here it does not, so a real bolt carries less.

## See it

SIMULATION, a study on any thin box; Study Settings > Mesh: "Size elements to thin walls" off, Average Element Size 12 mm; the Pre-check light
turns amber: click it.
