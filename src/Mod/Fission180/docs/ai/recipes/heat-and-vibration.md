# Recipe: how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)

Tags: simulation, thermal, temperature, heat sink, cooling, convection, modal, frequency, vibration, resonance, buckling, thermal expansion, study

The same bar as four studies, each with an answer that can be checked on paper: a flat aluminium
strip with a 10 W chip at one end and air around it (**Thermal**), the frequencies it vibrates at
(**Modal Frequencies**), what the heat does to it when both ends are held (**Thermal Stress**),
and how much it carries end on before it folds away sideways (**Structural Buckling**). Every
call below was run by Fission 180's tests; the `expect` part of each call is what the answer
must contain, not a tool argument.

All four are Fusion's SIMULATION study types and work like a Static Stress study
([that recipe](fission180://docs/recipes/static-stress.md) has the parts they share: picking
where it is held, the pre-check, a finer mesh, a report). `create_study` takes the `type`; a
load that does not fit the type is refused with the reason.

## 1. The strip

100 x 20 x 4 mm of aluminium 6061. Its conductivity comes from the physical material; a material
that has none (carbon fibre: it conducts differently along and across its layers) is said by
`precheck_study`, never made up.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "WarmStrip"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "length": 100, "width": 20, "height": 4},
   "expect": {"contains": ["100"]}},
  {"tool": "physical_material", "args": {"body": "Body1", "material": "aluminium_6061"}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 2. How hot does it get?

Heat needs a way in and a way out. **In**: `heat_source` (watts on faces), `internal_heat`
(watts made inside a whole body) or a face kept hot. **Out**: `convection` (air or water that
touches the faces), `radiation` (a hot face glowing into the room) or a face kept at an
`applied_temperature`. Without something that sets a temperature there is no answer, and the
pre-check says so.

The film coefficient says how well the air takes heat away, in W/(m² K): still air 5 to 25, a
fan 25 to 250, water 100 to 10000. It is the roughest number in the whole study, so try a low and
a high one.

```json fission180-calls
[
  {"tool": "create_study", "args": {"type": "thermal", "label": "Warm"},
   "expect": {"contains": ["Thermal"]}},
  {"tool": "add_load", "args": {"kind": "heat_source", "magnitude": 10,
    "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]},
   "expect": {"contains": ["Heat Source 10 W"]}},
  {"tool": "precheck_study", "args": {},
   "expect": {"json": {"verdict": "cannot solve"}, "contains": ["Applied Temperature"]}},
  {"tool": "add_load", "args": {"kind": "convection", "options": {"film": 50, "ambient": 25},
    "on": [{"face": {"normal": [0, 0, 1], "count": 1}}, {"face": {"normal": [0, 0, -1], "count": 1}}]}},
  {"tool": "solve_study", "args": {"study": "Warm"},
   "expect": {"contains": ["temperatures go from"]}},
  {"tool": "study_results", "args": {"study": "Warm"},
   "expect": {"json": {"type": "thermal", "heat.adds_up": true, "heat.out_w": [10, 0.05],
     "results.temperature.max": [97.8, 0.5], "results.temperature.min": [64.4, 0.5]}}},
  {"tool": "study_probe", "args": {"study": "Warm", "points": [[50, 10, 2]], "results": ["temperature"]},
   "expect": {"json": {"points.0.inside": true}}}
]
```

The paper check: 10 W leave through 2 x 100 x 20 mm of face at 50 W/(m² K), so the strip is on
average 10 / (50 x 0.004) = 50 °C above the air: 75 °C, and hotter at the chip (98 °C) than at the
far end (64 °C), as the formula for a cooling fin says to a tenth of a degree. `heat` lists what every
load gives and takes in watts; `adds_up` false means the mesh is too coarse to trust.

## 3. At which frequencies does it vibrate?

Held at one end like a diving board. A Modal Frequencies study needs no load and tells no size:
only the shape and the frequency (Hz). Keep a motor or a fan away from them: turns per minute
/ 60 = Hz. A part that nothing holds has six modes at 0 Hz first: it moving as a whole.

```json fission180-calls
[
  {"tool": "create_study", "args": {"type": "modal", "label": "Hum"}},
  {"tool": "add_constraint", "args": {"kind": "fixed",
    "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "study_settings", "args": {"modes": 4}, "expect": {"json": {"type": "modal", "modes": 4}}},
  {"tool": "solve_study", "args": {"study": "Hum"}, "expect": {"contains": ["Hz"]}},
  {"tool": "study_results", "args": {"study": "Hum"},
   "expect": {"json": {"modes.#": 4, "modes.0.hz": [326, 12], "modes.0.moves_as_a_whole": false}}},
  {"tool": "study_results", "args": {"study": "Hum", "mode": 2}, "expect": {"json": {"mode": 2}}}
]
```

## 4. What does the heat do to it?

Thermal Stress finds the temperatures first, then what the part does as it grows from its
stress-free temperature (25 °C unless `study_settings` says another). Free to grow it only
gets longer; held at both ends it presses against them, with a stress that does not depend on its
size: E x expansion x degrees = about 69 GPa x 23.6 µm/(m K) x 50 = 81 MPa.

```json fission180-calls
[
  {"tool": "create_study", "args": {"type": "thermal_stress", "label": "Held and warm"}},
  {"tool": "add_load", "args": {"kind": "applied_temperature", "on": [{"body": "Body1"}],
    "options": {"temperature": 75}}},
  {"tool": "add_constraint", "args": {"kind": "frictionless",
    "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}, {"face": {"normal": [1, 0, 0], "count": 1}},
           {"face": {"normal": [0, -1, 0], "count": 1}}, {"face": {"normal": [0, 0, -1], "count": 1}}]}},
  {"tool": "solve_study", "args": {"study": "Held and warm"}, "expect": {"contains": ["Lowest safety factor"]}},
  {"tool": "study_results", "args": {"study": "Held and warm"},
   "expect": {"json": {"type": "thermal_stress", "results.temperature.max": [75, 0.01],
     "results.von_mises.max": [81, 3]}}}
]
```

## 5. How much does it carry end on?

A slim part under pressure along its length does not break, it suddenly bends away sideways, long
before the stress is high: a Static Stress study does not see that. The load factor says how many
times the load it carries: 2.5 means two and a half times, below 1 it buckles, below 0 it buckles
only when the load pulls the other way. Keep it at 3 or more: real parts are never quite straight.

```json fission180-calls
[
  {"tool": "create_study", "args": {"type": "buckling", "label": "End on"}},
  {"tool": "add_constraint", "args": {"kind": "fixed",
    "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"kind": "force", "magnitude": 1000, "direction": "vector", "vector": [-1, 0, 0],
    "on": [{"face": {"normal": [1, 0, 0], "count": 1}}]}},
  {"tool": "solve_study", "args": {"study": "End on"}},
  {"tool": "study_results", "args": {"study": "End on"},
   "expect": {"json": {"type": "buckling", "modes.0.load_factor": [1.8, 0.1]}}}
]
```

## Variations

- **Which cooler is enough?** `create_study {"copy_of": "Warm", "label": "With a fan"}`, then
  `edit_study_item {"item": "Convection 2", "options": {"film": 120}}` and compare the hottest place.
- **A chip on a heat sink**: two bodies that touch pass their heat on freely, whatever their
  contact; only `no_contact` (`study_settings` contacts) stops it. `internal_heat` on the chip's
  body, `convection` on the fins.
- **A string or a pressed strut**: `study_settings {"preload": true}` in a modal study: loads
  that pull make it hum higher, loads that press lower.
- **Show it**: `show_study_results {"study": "Hum", "mode": 2, "animate": true}` plays a mode in
  the window; `{"study": "Warm", "result": "heat_flux"}` shows where the heat goes.
