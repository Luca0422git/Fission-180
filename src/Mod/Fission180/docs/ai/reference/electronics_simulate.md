# `electronics_simulate`: Simulate Circuit

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > SIMULATE > Simulate. Category: Electronics. Read-only. Needs an open design.

## What it does

Calculate what the drawn circuit does (SPICE), before a board is made: voltages of all nets against GND and the parts' currents. analysis: "op" (at rest), "tran 10u 5m" (over time: step, end), "dc +5V 0 12 0.1" (a supply net swept: from, to, step), "ac dec 20 10 1meg" (over frequency: points each decade, from, to Hz). A net called +5V or 3V3 is supplied with that voltage by itself; supplies says the others: a number of volts, or a source in SPICE's words (PULSE(0 5 0 1n 1n 1u 2u), SIN(0 1 1k), DC 0 AC 1: ac needs one with AC); sources the person set in the window count too. Answers op with every value; the others with min, max, last, period or corner frequency of each curve, and with points for the curves you name. verdict holds each part against what it stands: over_limit, look_at (an LED that stays dark, a regulator that gives too little), no_limit_known, and not_simulated with what the rule check finds about those parts' wiring. It is no proof that the circuit works: pass on what was left out. switches says how buttons and switches stand. Changes nothing.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `analysis` | string |  | `"op"` |  | op, or tran, dc, ac with their values |
| `supplies` | object |  |  |  | net to its source, {"VIN": 12}; null: none for this net |
| `switches` | object |  |  |  | switch to how it stands, {"SW1": "closed", "SW2": "3"} (a change-over switch: the pin its middle one joins); the others as the person set them, else open |
| `curves` | array of strings |  |  | at least 1 item(s), at most 12 item(s) | only these, with points: ["V(OUT)", "I(R1)"] |
| `points` | integer |  | `40` | >= 2, <= 60 | points of each curve at most |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence, then JSON with: `verdict`, `not_simulated`, `rest`, `supplies`, `notes`, `over`, `points_calculated`, `from`, `to`, `curves`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: at rest: the LED gets 9.5 mA

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}}
]
```

The call:

```json
{"tool": "electronics_simulate", "args": {}}
```

The answer:

```text
At rest, in V and A. Nothing exceeds a limit that is known. 1 part was not simulated.
{"verdict":"Nothing exceeds a limit that is known. 1 part was not simulated.",
"not_simulated":["J1 was not simulated: a connector or test point does nothing by itself; supply its nets. The rule check (Validate) finds nothing wrong with its wiring."],
"rest":{"I(D1)":0.009472,"I(R1)":0.009472,"I(supply +5V)":-0.009472,"V(+5V)":5,"V(GND)":0,"V(LED_A)":1.874},
"supplies":{"+5V":"DC 5"},
"notes":["+5V is supplied with 5 V, as its name says."]}
```

## Example 2: the current while the supply rises from 0 to 5 V

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}},
  {"tool": "electronics_schematic", "args": {"ops": [{"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}}, {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}}]}}
]
```

The call:

```json
{"tool": "electronics_simulate", "args": {"analysis": "dc +5V 0 5 0.1", "curves": ["I(R1)"], "points": 8}}
```

The answer:

```text
A supply swept. Nothing exceeds a limit that is known. 1 part was not simulated.
{"verdict":"Nothing exceeds a limit that is known. 1 part was not simulated.",
"not_simulated":["J1 was not simulated: a connector or test point does nothing by itself; supply its nets. The rule check (Validate) finds nothing wrong with its wiring."],
"over":"+5V, V",
"points_calculated":51,
"from":0,
"to":5,
"curves":{"I(R1)":{"min":0,"max":0.009472,"last":0.009472,"points":[[0,0],[1.5,1.046e-05],[1.6,5.685e-05],[1.7,0.0001822],[2,0.0008502],[2.6,0.002486],[3.6,0.005365],[5,0.009472]]}},
"supplies":{"+5V":"DC 5"},
"notes":["+5V is supplied with 5 V, as its name says."]}
```

## More argument examples

- every voltage and current at rest:
  `{}`
- a curve over two seconds:
  `{"analysis": "tran 1m 2", "curves": ["V(OUT)"]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
