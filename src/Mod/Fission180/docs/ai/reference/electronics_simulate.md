# `electronics_simulate`: Simulate Circuit

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: ELECTRONICS > SIMULATION > Simulate. Category: Electronics. Read-only. Needs an open design.

## What it does

Calculate what the drawn circuit does (SPICE), before a board is made: voltages of all nets against GND and the parts' currents. analysis: "op" (at rest), "tran 10u 5m" (over time: step, end), "dc +5V 0 12 0.1" (a supply net swept: from, to, step), "ac dec 20 10 1meg" (over frequency: points each decade, from, to Hz). A net called +5V or 3V3 is supplied with that voltage by itself; supplies says the others: a number of volts, or a source in SPICE's words (PULSE(0 5 0 1n 1n 1u 2u), SIN(0 1 1k), DC 0 AC 1: ac needs one with AC). Answers op with every value; the others with min, max, last, period or corner frequency of each curve, and with points for the curves you name. What it leaves out for want of a model it says in left_out: judge the result with that. Changes nothing.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `analysis` | string |  | `"op"` |  | op, or tran, dc, ac with their values |
| `supplies` | object |  |  |  | net to its source, {"VIN": 12}; null: none for this net |
| `curves` | array of strings |  |  | at least 1 item(s), at most 12 item(s) | only these, with points: ["V(OUT)", "I(R1)"] |
| `points` | integer |  | `40` | >= 2, <= 60 | points of each curve at most |
| `design` | string |  |  |  | which electronics design (its name); only needed with several |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## More argument examples

- every voltage and current at rest:
  `{}`
- a curve over two seconds:
  `{"analysis": "tran 1m 2", "curves": ["V(OUT)"]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
