# Electronics beside KiCad: every difference found

KiCad runs as a separate program; its reports and files are the measure. Each part has its section: what was compared,
with what command, and what is not the same (and why that is so, or what is still to do).

## All real designs, all checks

29 designs of other people (19 open-source projects and 10 of KiCad's own examples; `tools/fission180/ecad/corpus.json` says
which, from where and under what license) go through KiCad 10 and through Fission 180, and the answers are laid side by side.
The tables are written by `python3 tools/fission180/ecad/compare_all.py`; the numbers for each design stand in
`tools/fission180/ecad/compare_all.json`, the causes in `compare_causes.json` beside it.

How to read them:

- "The same" counts only what both programs were asked and both answered in the same way. What was left out stands under
  "Not compared", with the reason. A blank cause with "not looked into" means just that.
- A finding of a check (ERC, DRC) is the same when the rule is the same and it is about the same things on the board.
- Gerber files are compared as pictures with points of 0.01 mm: a place counts as different when one side has something
  there that is more than 0.02 mm away from anything on the other side.
- KiCad's checks that we do not do at all, and why, are listed in `drc.NOT_CHECKED` and `erc.NOT_CHECKED`; how often KiCad
  found something with them is in the JSON file ("aside").

<!-- compare_all.py writes from here -->

| What is compared | Designs | without any difference | The same | Different | our bug | on purpose | KiCad's oddity | the comparison | not looked into |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Netlist: which pins are joined, and the parts | 1 of 29 | 1 | 13 nets | 0 | 0 | 0 | 0 | 0 | 0 |
| ERC: the check of the schematic | 6 of 29 | 2 | 399 findings | 166 | 0 | 0 | 0 | 0 | 166 |
| DRC: the check of the board | 7 of 29 | 3 | 334 findings | 1913 | 0 | 0 | 0 | 0 | 1913 |
| Gerber files: the picture of each layer | 1 of 29 | 0 | 18 layers | 215 | 0 | 215 | 0 | 0 | 0 |
| Drill files: every hole | 1 of 29 | 1 | 33 holes | 0 | 0 | 0 | 0 | 0 | 0 |
| Position file: where each part goes | 1 of 29 | 1 | 11 parts | 0 | 0 | 0 | 0 | 0 | 0 |
| Parts list (BOM) | 1 of 29 | 1 | 10 lines | 0 | 0 | 0 | 0 | 0 | 0 |
| The board saved by us: KiCad sees the same board | 1 of 29 | 1 | 1 boards | 0 | 0 | 0 | 0 | 0 | 0 |
| The schematic saved by us: KiCad sees the same schematic | 1 of 29 | 1 | 1 schematics | 0 | 0 | 0 | 0 | 0 | 0 |

20 answers are from before the latest change of the code they depend on.

### Not compared

- netlist, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- erc, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, cynthion, launch, pico-ice, castor, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- drc, not compared: not run yet (neapolitan, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, pico-ice, castor, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- gerbers, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- drill, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- positions, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- bom, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- board, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)
- schematic, not compared: not run yet (neapolitan, solo, fomu, splitflap, orangecrab, smartknob, hackrf-one, kopflos, esp32-c3, cynthion, launch, xy-limit, pico-ice, castor, bitaxe, feeder, macropad, tt-demo, glasgow, demo-pic-programmer, demo-complex-hierarchy, demo-video, demo-mixer, demo-coldfire, demo-royalblue, demo-cm5, demo-custom-pads, demo-pads-inside-pads)

### Every kind of difference

**Netlist: which pins are joined, and the parts**

No difference found in what was compared.

**ERC: the check of the schematic**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| endpoint_off_grid: only ours | 147 | 2 | feeder at (47625000.000, 52070000.000): Pin 44 (BOOT0) of U3 is off the grid: wires will not meet it. (warning) on /, U3.44 |  | not looked into |
| net_not_bus_member: only KiCad | 2 | 1 | esp32-c3 at (25.400, 248.920): Net /GPIO5\EXT_PWR_SENSE is graphically connected to bus /{Main-BUS} but is not a member of that bus ['Bus to wire entry', 'Vertical Bus, length 2.... |  | not looked into |
| net_not_bus_member: only ours | 6 | 1 | esp32-c3 at (25400000.000, 238760000.000): The net "GPIO1\BAT_MEASURE" leaves a bus that has no net of that name. (warning) on /, 00e1fc29-ee47-46e6-92d3-2f37d47b4887 ab370c63-4108-4b0c-9eb7... |  | not looked into |
| no_connect_dangling: only ours | 1 | 1 | macropad at (148590000.000, 64770000.000): This no-connect cross is on no pin. (warning) on /, 99684551-bf6c-48f6-8ab1-144987a90e98 |  | not looked into |
| pin_to_pin: only KiCad | 2 | 1 | bitaxe at (158.750, 116.840): Pins of type Unspecified and Passive are connected ['Symbol U8 Pin 21 [TEMP_N, Unspecified, Line]', 'Symbol TP36 Pin 1 [1, Passive, Line]'] (warnin... |  | not looked into |
| pin_to_pin: only ours | 2 | 1 | bitaxe at (158750000.000, 116840000.000): Pin 21 (TEMP_N) of U8 (unspecified) and Pin 2 of R22 (passive) should not be on one net (/Fan/TEMP_N). (warning) on /BM1370/, R22.2 U8.21 |  | not looked into |
| same_local_global_label: only KiCad | 1 | 1 | bitaxe at (120.650, 63.500): Local and global labels have same name ['Symbol #PWR03 Hidden pin 1 [GND, Power input, Line]', "Label 'GND'"] (warning) on /BM1370/, #PWR03.1 0176b... |  | not looked into |
| same_local_global_label: only ours | 5 | 1 | bitaxe at (81280000.000, 48260000.000): "GND" is there as a name for this sheet only and as one for the whole design. (warning) on /, 27bb2ca3-55b0-45e5-b073-865b18d251fd 3a9ec3dc-e8de-49... |  | not looked into |

**DRC: the check of the board**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| annular_width: only KiCad | 270 | 2 | fomu at (23.500, 18.425): Annular width (board setup constraints min annular width 0.1000 mm; actual 0.0500 mm) / Micro via [GND] on F.Cu - In1.Cu 5d892b41-9121-4825-a57b-68... |  | not looked into |
| annular_width: only ours | 270 | 2 | fomu at (17.250, 25.875): The ring round the hole of via (+5V): 0.05 mm; at least 0.1 mm is needed. 00000000-0000-0000-0000-00005befc9d4 |  | not looked into |
| clearance: only KiCad | 50 | 2 | fomu at (19.450, 25.475): Clearance violation ( clearance 0.1000 mm; actual 0.0981 mm) / Pad 1 [+1V2] of R10 on B.Cu 6f25ebe9-fd5f-40ad-95ed-e674690cd747 / Zone [GND] on B.C... |  | not looked into |
| clearance: only ours | 70 | 2 | solo at (128.682, 51.415): Drawing of caps1 touches track (/CAP1). B.Cu 7f6a0eac-34e2-5c87-ac8e-e521b4327840 826d6a13-3111-5ee7-a7f6-3875a3c37173 |  | not looked into |
| copper_edge_clearance: only KiCad | 368 | 2 | fomu at (17.025, 17.600): Board edge clearance violation (board setup constraints edge clearance 0.5000 mm; actual 0.3488 mm) / Segment on Edge.Cuts b5f9f53d-951b-41bb-bba7-... |  | not looked into |
| courtyards_overlap: only ours | 1 | 1 | fomu at (19.800, 22.895): C9 and R9 are in each other's way: their courtyards overlap. B.CrtYd 00000000-0000-0000-0000-00005bee666d 00000000-0000-0000-0000-00005be1750f |  | not looked into |
| hole_clearance: only KiCad | 265 | 2 | fomu at (18.570, 18.525): Hole clearance violation (board setup constraints hole clearance 0.2500 mm; actual 0.1882 mm) / Pad 3 [+5V] of U1 on B.Cu de50969a-6f5b-4f8e-8729-c... |  | not looked into |
| hole_clearance: only ours | 82 | 1 | solo at (131.825, 63.939): The hole of via (GNDREF) is 0.202 mm from track (/CAP2); 0.25 mm is needed. B.Cu dc948395-2ebc-5948-aa66-e957ca62a220 3631ec04-0338-5832-a5c4-a90aa... |  | not looked into |
| hole_to_hole: only KiCad | 47 | 1 | fomu at (20.025, 23.975): Drilled hole too close to other hole (board setup constraints min 0.2500 mm; actual 0.1204 mm) / Micro via [GND] on In2.Cu - B.Cu 1123a00a-2339-4a6... |  | not looked into |
| hole_to_hole: only ours | 172 | 1 | fomu at (17.275, 25.750): The holes of via (+5V) and via (+5V) are 0.155 mm apart; 0.25 mm is needed. 00000000-0000-0000-0000-00005befc9d4 00000000-0000-0000-0000-00005bf00f56 |  | not looked into |
| malformed_courtyard: only ours | 1 | 1 | fomu at (23.300, 23.183): The courtyard of U5: two closed lines cross. 00000000-0000-0000-0000-00005be22e2b |  | not looked into |
| shorting_items: only KiCad | 23 | 1 | solo at (145.855, 63.525): Items shorting two nets (nets <no net> and /CAP3) / Polygon [<no net>] of TOP1 on F.Cu 64c8766a-9758-4a94-a5f9-4190993f688b / Track [/CAP3] on F.Cu... |  | not looked into |
| silk_edge_clearance: only KiCad | 31 | 1 | solo at (123.200, 56.100): Silkscreen clipped by board edge / Segment on Margin 6f11f3eb-07da-46c3-813a-6bd984e1d7a8 / Segment on F.SilkS cac8e45b-864c-4aac-b52e-354bf0c38b31 |  | not looked into |
| silk_over_copper: only KiCad | 9 | 3 | solo at (141.775, 56.400): Silkscreen clipped by solder mask / Reference field of R9 39964f94-3974-4205-84c2-c3c6bc03b106 |  | not looked into |
| silk_over_copper: only ours | 8 | 3 | solo at (129.613, 55.487): Drawing of U1 runs over pad 10 of SW1 (/SEL), where nothing is printed. F.SilkS 55772409-2398-5293-a2a2-116b49c0902a 197ec00f-6aa6-5012-a341-20d9e6... |  | not looked into |
| silk_overlap: only KiCad | 3 | 1 | solo at (138.750, 57.110): Silkscreen clearance / Reference field of N1 a6f186f8-4099-4865-8143-cf76f48197eb / Segment of N1 on F.SilkS de52ed53-9ba3-43fe-97c3-7c5acc4fc568 |  | not looked into |
| silk_overlap: only ours | 5 | 2 | solo at (126.934, 58.298): Drawing of D5 and text "D5" of D5 are printed over each other. F.SilkS f2c498b0-d4d6-5a40-a99f-16b8ad875221 6d8f77b4-5c31-5cb3-aca7-42f85c1fc3a1 |  | not looked into |
| solder_mask_bridge: only KiCad | 23 | 2 | fomu at (28.800, 18.900): Front solder mask aperture bridges items with different nets / Pad [<no net>] of XX1 on F.Mask 87d87cab-fecb-492a-97fc-5cd8a6009c92 / Track [/TOUCH... |  | not looked into |
| solder_mask_bridge: only ours | 101 | 1 | fomu at (18.403, 23.375): The opening of the solder mask of pad of U2 lies over via (+5V): solder may join them. B.Mask 5336da3a-be62-56ec-a70c-0d89a2e89694 00000000-0000-00... |  | not looked into |
| text_height: only KiCad | 44 | 1 | solo at (133.675, 64.450): Text height out of range (board setup constraints silk text height min height 0.8000 mm; actual 0.5000 mm) / Reference field of C17 23333005-22fb-4... |  | not looked into |
| text_height: only ours | 44 | 1 | solo at (123.000, 56.450): The height of text "Z3" of Z3: 0.5 mm; at least 0.8 mm is needed. F.SilkS ecf77624-02b3-5758-ab04-46db4a8cdd16 |  | not looked into |
| text_on_edge_cuts: only KiCad | 1 | 1 | macropad at (174.456, 72.438): Text or graphic on Edge.Cuts layer / Dimension '80' on Edge.Cuts 4a4fb265-c4bf-4f42-a87d-cf7638bf9fbc |  | not looked into |
| track_dangling: only KiCad | 19 | 2 | fomu at (26.225, 25.100): Track has unconnected end / Track [/SPI_MISO] on In2.Cu, length 0.0750 mm 1e6a2901-5e06-4e9f-b8a8-04f377e50660 / Rule Area on B.Cu 00000000-0000-00... |  | not looked into |
| track_dangling: only ours | 3 | 1 | solo at (139.175, 60.025): Track (GNDREF) has an end that leads nowhere. B.Cu 18d6b3c0-8225-5942-a416-fb6c8c945ff0 |  | not looked into |
| via_dangling: only KiCad | 1 | 1 | solo at (127.213, 54.838): Via is not connected or connected on only one layer / Via [/TOP_D-] on F.Cu - B.Cu 97ac9ed7-b566-43db-b058-5749c94aa1b2 |  | not looked into |
| via_dangling: only ours | 2 | 2 | solo at (127.213, 54.838): Via (/TOP_D-) is connected on one layer only. 55db00f0-a4a4-5d06-ad8f-23b5cb51b5c3 |  | not looked into |

**Gerber files: the picture of each layer**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| drawing: the shape of a letter | 152 | 1 | demo-ecc83 at (148.776, 133.895): F.Fab: 0.1007 mm2 in 0.332 x 1.143 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |
| silkscreen: the shape of a letter | 63 | 1 | demo-ecc83 at (166.790, 120.850): F.SilkS: 0.0995 mm2 in 1.159 x 0.522 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |

**Drill files: every hole**

No difference found in what was compared.

**Position file: where each part goes**

No difference found in what was compared.

**Parts list (BOM)**

No difference found in what was compared.

**The board saved by us: KiCad sees the same board**

No difference found in what was compared.

**The schematic saved by us: KiCad sees the same schematic**

No difference found in what was compared.

<!-- compare_all.py writes to here -->

## Boards, footprints and project files (`ecad/kicad/pcb.py`, `mod.py`, `pro.py`)

Compared with:

- `tools/fission180/ecad/same_nodes.py board...`: read, written, and every piece of the file compared, order and
  spelling of numbers apart: nothing of the original may be missing.
- `tools/fission180/ecad/board_through.py board...`: KiCad 9 (KiCad 10 for its files) makes its DRC report, Gerber,
  drill and position files of the original and of our copy; they must be the same, dates apart.

What our copy says differently, on purpose:

| In the original | In ours | Why |
| --- | --- | --- |
| the same uuid on two things (demos RoyalBlue54L, One-Air-Max, CM5_MINIMA: copied pads and fields) | the second one gets a new uuid | selection, undo and DRC go by it; KiCad's report then names the other one of the two |
| `(layers "F&B.Cu")`, `(layers "F.Cu")` on zones | the layers by name, `(layer "F.Cu")` | the same meaning |
| `(version 20241030)` (a test version of KiCad 9) | `20241229` | the format of KiCad 9.0 |
| via `(tenting (front none) (back none))` | left out | it says "as the board" |
| a missing bracket before `filter_ratio` (some KiCad 9 wrote it; KiCad does not open the file) | repaired | otherwise nobody could open it |
| ids missing on zones of KiCad 10 | added | |

Boards of KiCad 5 to 8, against KiCad's own upgrade of the same file:

- Hidden texts of footprints stay in the model; KiCad 10 drops them when it saves.
- `ki_description` stays beside a field "Description" where a footprint has both; KiCad puts the first over the second.
- The field "Footprint" stays; KiCad 9 and later drop it.
- "locked" on single pads stays; KiCad 7 and later have it for whole footprints only.
- Filled areas of KiCad 5 were drawn with a line of the smallest width around them. Ours are made wider by it once,
  with round corners off by at most 0.001 mm; KiCad's corners differ in the points, not in the shape.
- A text with height 0 stays 0; KiCad makes 0.001 mm of it.
- Shapes of outline-font texts are those in the file (KiCad draws them anew with the fonts of the computer it runs on).
- The reference "in a box" (knockout) of a KiCad 7 part stays; KiCad 10 keeps it too, KiCad 9 forgets it (its DRC of the
  original therefore has one silkscreen overlap less: esp32-c3).
- Arcs of KiCad 5 (centre, start, angle) become three whole points: up to 0.00005 mm off in the Gerber files.
- KiCad 4 and older (before format 20171130): not read; a sentence says to save the board in a newer KiCad first.

Boards written for KiCad 9 that hold what only KiCad 10 knows (each is told in a sentence): rectangles with round corners become an outline of
the same shape, hatched drawings lose their hatching, crosses (`point`) and "same-numbered pads are joined" are left
out. A board read from a KiCad 10 file is written in KiCad 10's format and keeps all of them.

KiCad's order of findings and which of two equally near things an "unconnected" line names depend on the order in the
file: `multichannel_mixer-unrouted` (a KiCad 9 test version's file) names a track instead of the via on its end, 3 times.
`fomu` (KiCad 5): 200 instead of 207 edge findings, because of each net KiCad names the track it meets first; the original
itself gives 200 to 207 when only its tracks are put in another order, and its hole findings change by one from run to
run. Its zone gaps that KiCad calls 0.099999 mm (six) become 0.1 mm in ours. `orangecrab` (KiCad 5): 10 zone gaps
instead of 13 just under the limit of 0.1 mm; the original's are mostly 0.099999 mm, ours 0.0992 to 0.09997 mm (the round
corners above).

What a board cannot hold, told in a sentence when it is written: a hidden text that is not part of a footprint (left out),
and text boxes "in a box" for KiCad 9 (written without).

KiCad 9 does not open a file with a line of about a million characters (embedded 3D models): ours are written on short
lines, as KiCad's.

Footprints: all 30,887 of KiCad 9.0.9's and 10.0.9's libraries go through ours without a refusal; for 606 of them (300 of each,
chosen by chance, and the Raspberry Pi Picos) KiCad opened ours and saved the same footprint as from the original.

## Netlist (`ecad/netlist.py`)

Compared with `tools/fission180/ecad/compare_netlist.py --keep <folder> <folder or .kicad_sch>...`: kicad-cli 10.0.9 exports
the netlist in both its formats (`kicadsexpr` and `kicadxml`); every net with its name and its pins, the names and kinds of the
pins, and every part with its value, footprint, sheet and fields must be the same.

| Designs | Nets | Differences |
| --- | --- | --- |
| KiCad's own demos: 35 | 5361 | 0 |
| open boards in their original files (KiCad 6 to 9): 11 | 2193 | 0 |
| the corpus in KiCad 10's format: 26 without `vme-wren` | 4245 | 0, apart from the two damaged copies (283 pins, below) |

How a net gets its members and its name is not written in KiCad's documentation in every detail. It was found by asking kicad-cli
about small sheets, one for each question; the unit tests (`test_ecad_netlist.py`) hold the answers. In short:

- Things touch at their ends. A wire that ends on the middle of another, a pin on the middle of a wire, wires that cross and
  wires that lie on one another without a common end are not joined; a junction joins them. A label counts on the middle, too.
  (Our own editor sets the junction by itself when a wire or a pin is put there: `sch_ops`.)
- The strongest name wins: global label, global supply symbol, hidden supply pin of a part, local supply symbol, local label, sheet label, sheet pin, pin;
  among equals the sheet nearest to the top, then the alphabet. A net of a bus is called as the bus is; the labels on
  its wires count only where no bus has a name.
- A net without a name is called after a pin: `Net-(R1-Pad1)`, `Net-(U1-OUT)`; one pin alone: `unconnected-(U1-OUT-Pad3)`.
  It is the pin's own name, also when the pin was given another function.
- `~` as the name of a pin means "no name" in files older than version 20250318, and is a name since.
- A bus may be written `D[0..2]`, `D[2..0]` (the same) or `X{A B C}`. Two names on one bus are joined by the order of the
  members, two groups by the names of the members, and through a sheet pin `D[0..2]` and `D[1..3]` by position.
- A / in the name of a sheet or a label is written `{slash}` in the name of the net.

What differs, on purpose:

| KiCad | Ours | Why |
| --- | --- | --- |
| a part without a number: `unconnected-(R?-d112b990-Pad1)`, a checksum of its own | the first 8 characters of the symbol's uid | it only has to tell two such parts apart; the comparison looks past it |
| a vector `D[0..2]` that goes through a sheet pin to a group `X{P Q R}`: all nets of the group become D0 | joined by their order | KiCad's answer shorts three nets; nobody can mean that. In no design of the corpus |
| one part's unit placed twice (`kopflos`, `view_base` of the corpus in KiCad 10's format): the pin is on both nets, and which one the XML names is chance | the pin is on both nets; `Netlist.pads` names the last | the file is damaged: see below |

**`kicad-cli sch upgrade` damages old projects.** It turns one sheet at a time and loses what stands in the top sheet or the
project: the numbers and units of KiCad 6 files (all nine units of the FPGA of `kopflos` become unit A) and the bus aliases
(`cynthion`, `CM5_MINIMA_3`, `ESP32-C3-DevKit`). The corpus' `kicad10` folders were made that way; for these boards the
original file is the measure. Our own reader takes the units
and aliases of the originals as they are, and the comparison was made with the originals (`as-published`) as well.

## ERC (`ecad/erc.py`)

Compared with `tools/fission180/ecad/compare_erc.py --keep <folder> <folder or .kicad_sch>...`: every finding of
`kicad-cli sch erc` with its rule, how bad it is and what it is about.

| Designs | The same | Different |
| --- | --- | --- |
| test sheets, one case each (6 sheets, about 270 cases) | 394 | 5 |
| KiCad's own demos: 33 (`jetson-agx-thor-baseboard` and `vme-wren` not yet) | 965 | 0 |
| open boards in their original files: 11 | 2375 | 1 |
| the corpus in KiCad 10's format: 26 without `vme-wren` | 3234 | 300, of which 290 in the two damaged copies |

The rules have KiCad's names, its default severities and its table of pins that may meet (each pair of the 12 kinds was asked).
Severities, the table and accepted findings of a KiCad project are read from its `.kicad_pro` and used.

What differs, and why:

| KiCad | Ours | Why |
| --- | --- | --- |
| nothing about numbers: its window asks for them before the ERC starts, kicad-cli does not | `duplicate_reference`, `unannotated`, `extra_units`, `unit_value_mismatch` | ours has to say it, there is no such question before |
| silent about them | `line_on_pin`, `pin_on_wire`: a drawn line where a wire was meant, a pin on a wire that is not joined to it | the most common slips of a beginner; warnings |
| silent about a pin right on a bus | `pin_not_connected` | nothing is joined to it |
| a net with several second names: one finding for the net | one for each pair of names (`mainboard`: GND/SLD; test sheet: GND/SLY) | each is a slip of its own |
| a wire joined to a bus by a junction: `bus_to_net_conflict`, and the names of both mixed in more findings | `bus_to_net_conflict` | one slip, one finding (test sheet: 2 findings) |
| a named wire that leaves a bus which does not have it, and goes on to a sheet pin: also `label_dangling` | `net_not_bus_member` | the label is on a wire with pins (`cynthion` in the damaged copy: 8 findings) |
| a label 0.1 micrometre beside the corner of a wire: `label_multiple_wires` | nothing | `tinytapeout-demo`; the label is on one wire |
| the unit placed twice: `different_unit_net` for each pin and pair (283 in the damaged copy of `kopflos`) | `duplicate_reference`, `missing_unit` | that is what is wrong |
| a sheet used twice: what is about its drawing is told once, under "/" | told at each place, with the sheet's name | the comparison counts it once |
| which of the places where a net leaves a bus, which pin of a part that is off the grid | may be another one | the comparison looks past it |
| `lib_symbol_issues`, `footprint_link_issues`: against the libraries installed beside KiCad | the first: the drawing of a symbol is missing; the second: the footprint is in no library here and not on the board | there is no such installation; set apart in the comparison |

Rules that are not checked, with the reason, are in `erc.NOT_CHECKED` (for the user interface to show):
`lib_symbol_mismatch`, `overlapping_rule_areas`, `simulation_model_issue`, and four that kicad-cli 10 knows by name but gave
on none of the test sheets made for them (`bus_entry_needed`, `bus_label_syntax`, `bus_to_bus_conflict`, `conflicting_netclasses`).

Time (one core): netlist 0.28 s and ERC 0.36 s for 15 sheets with 1855 symbols (`jetson-agx-thor-baseboard`), 0.54 s and
0.62 s for 73 sheets with 2876 symbols (`vme-wren`), 0.01 to 0.03 s for one sheet: it can run after every edit.

## DRC (`ecad/drc.py`, `ecad/connect.py`, `ecad/netrules.py`, `ecad/dru.py`)

Compared with `tools/fission180/ecad/compare_drc.py [--parity] <board>...`: every finding of `kicad-cli pcb drc` with its rule
and the things it is about. The rules have KiCad's names and the severities of a new KiCad project; a project's own
severities, limits, net classes, accepted findings and custom rules (`.kicad_dru`) are read and used.

| Boards | The same | Different | Without a known cause |
| --- | --- | --- | --- |
| the 29 real designs (KiCad 10.0.9) | 4485 | 118 | 0 |
| 17 boards of KiCad's demos, with their schematics (some are in the 29 too) | 1569 | 63 | 0 |
| the demo `vme-wren` (1508 parts, 26650 tracks, 12 layers) | 397 | 82 | 1 |
| the demo `jetson-agx-thor-baseboard` (1125 parts, 22151 tracks) | 379 | 12 | 0 |

KiCad stops at 199 findings of a rule. Where it did, only its findings are looked for in ours; ours beyond that are not
counted. Small boards made for one question each (two things just inside and just outside of a limit) gave the rest.

Seen on real boards and changed in ours, because KiCad was right:

| What | Now |
| --- | --- |
| spokes of a thermal pad | a track of the same layer that leads from the pad into the pour counts as a spoke; a spoke to a loose scrap of the pour does not |
| silkscreen on pads | the pad itself counts, not the mask's margin; with a smallest mask width set, the mask as it is made |
| the smallest silkscreen distance | is between two prints, not between print and pad |
| courtyards | may share up to 0.01 mm; two outlines that cross are one area |
| the mask over tracks | an opening with no copper of its own is a mistake only if it bares two nets; solder jumpers may |
| laser holes (micro vias) | may be nearer to each other than drilled ones |
| a bare hole's own clearance | counts for the copper round it, in place of a custom rule |
| the layer Margin | is an edge too, from the side of its line |
| old packages with pads on the silkscreen | the pad counts as print |
| arcs in a drawn outline | are read to 0.0005 mm (they were 0.005 mm off: a wrong finding on `glasgow`) |
| a part's text that would stand on its head (`jetson-agx-thor-baseboard`) | is turned about its place and keeps its alignment. Ours swapped left and right, so such a label was printed on the wrong side of its place, in the Gerber files too. Checked in KiCad's Gerbers for all 57 mixes of side, turn and alignment on that board |
| narrow places of a pour (`vme-wren`) | a place counts also if the pour hangs together another way round, and if two sharp corners point at each other: KiCad named 33 places in pours that ours missed, down to 0.016 mm. All 33 are found now, with the same width |
| pairs of tracks (`vme-wren`) | two tracks are beside each other only if no other track, no via and nothing of another net is between them; the length apart is counted for each custom rule by itself |
| a free pin made of several pads (`jetson-agx-thor-baseboard`) | is one pin, although each pad has a net of its own: no short |
| a paste margin that is bigger than the pad (`vme-wren`) | is told: the pad gets no solder paste |

What still differs, and why:

| Where | KiCad | Fission 180 | Who is right, by hand |
| --- | --- | --- | --- |
| two pours (`fomu`, `orangecrab`: 21) | nearer than asked by 0.000001 to 0.0004 mm | lets 0.0005 mm pass, everywhere | no maker can see it |
| short arcs (`castor`: 21 open ends, 2 connections) | not joined | joined | ours: the ends are the same numbers in the file, or lie half a track's width inside the pad |
| holes without copper over an inner pour (`demo-cm5`: 12) | silent, the pad is on the outer layers only | `hole_clearance`, 0 mm | ours: the drill goes through all layers |
| four-pad resistors (`cynthion`: 4) | one short for each | both pads that the sense tracks touch | ours: each track reaches 0.0115 mm into the pad |
| one pad twice in one place (`demo-royalblue`: 2) | no ring left | nothing | ours: (1.7 - 1.0) / 2 = 0.35 mm |
| a drawn circle or arc (`macropad`, `glasgow`, `feeder`) | leaves out half its line's width | counts it | ours: on `macropad` the line ends at 8.44 mm, the pad at 8.47 mm |
| silkscreen near a pad (`pico-ice`: 11) | over the opening, names no second thing | nothing | ours: 0.165 mm from the opening for the lines of J4; why KiCad says so is not known |
| two things that meet but share nothing (`orangecrab`: 6, `feeder`: 2) | a finding | nothing | 0.000 mm: a matter of taste |
| spokes (`kopflos`, `pico-ice`: 3) | tracks on other layers count as spokes | only those of the layer | on purpose: it is about this layer's copper |
| a pad beside the pour (`castor`: 1) | one spoke of two | nothing | ours: the pour is 0.25 mm away, there are no spokes |
| a via that is open on one layer (`fomu`: 1), a track that ends on a foreign pad (`neapolitan`: 1) | silent | open end | ours: nothing of its net is there |
| the edge seen from an arc (`demo-cm5`: 2) | names one piece of the edge | names another one too | the same places |
| texts (26 in all) | its own letters | our letters, a little wider or narrower | each checks what it prints |
| a text cut out of a box, at the board's edge (demo `tinytapeout-demo`: 21) | looks at the letters | looks at the box | ours: the box is printed 0.15 mm wider than the letters, and they are 0.118 mm from the edge |
| texts in outline fonts (the same demo: 9) | drawn anew with the fonts of the computer it runs on | the shapes that the file holds | they change with the computer in KiCad |
| a part's field that is there twice, or with line ends round it (demos `One-Air-Max`, `tinytapeout-demo`: 2) | a missing field | nothing | the words are the same |

Two very large boards, which are in neither count above:

| Where | KiCad | Fission 180 | Who is right, by hand |
| --- | --- | --- | --- |
| lengths from part to part (`vme-wren`: 34) | `length_out_of_range` | the rules use `fromTo()`, which is not known here: they are left out, and the result says so | **KiCad: not built yet** |
| two vias that just touch (`vme-wren`: 16) | the join is 0.079 mm wide | only pours are measured | **KiCad: not built yet** |
| narrow places of pours that KiCad does not name (`vme-wren`: 11) | silent | 0.005 to 0.007 mm, 0.0949 and 0.0956 mm, where 0.1 is asked | ours: the corners in the file are (0.004, 0.095) mm apart, that is 0.0956 mm |
| the length that two pairs run apart (RS485 on `vme-wren`: 2) | 8.73 and 9.65 mm | 5.80 and 6.76 mm | the same finding with another number: the tracks are further apart there than the rule allows, and how KiCad counts such pieces is not known |
| one more pair (`vme-wren`, DDR4 CK) | silent | 5.51 mm apart where 5 are allowed | not settled |
| tracks of a pair further apart than allowed (`vme-wren`: 7) | silent | 1.16 to 2.29 mm, at most 1 mm | ours: for example two straight tracks with their middles 1.27 mm apart and 0.115 mm wide leave 1.155 mm |
| two printed arcs (`vme-wren`: 1) | overlap | nothing | they overlap by 0.0004 mm; 0.0005 mm passes everywhere |
| paste on fiducials (`vme-wren`: 6) | silent | the pad gets none | ours: 1.00 - 2 x 0.51 mm is less than nothing |
| a ring round a fiducial's pad (`vme-wren`: 6) | a bridge of solder | nothing | on purpose: both have no net and belong to one part |
| silkscreen (`jetson-agx-thor-baseboard`: 11) | silent | 7 texts cut out of a box, 1 line of a drawn circle, 3 of our letters | the causes of the table above |
| a narrow place (`jetson-agx-thor-baseboard`: 1) | silent | 0.0954 mm where 0.0969 is asked | ours, as on `vme-wren` |

Speed, under FreeCAD's Python 3.11 with other work on the machine: 782 parts (`glasgow`) 6.7 s, 7280 tracks (`orangecrab`) 5.6 s,
385 parts (`launch`) 3.2 s, 331 parts (`tt-demo`) 9.4 s, the longest of the 29; most others
under 2 s. The two very large boards take 90 and 137 s of computing time. While a part is dragged, `drc.live()` takes a few
milliseconds.

Not checked, with the reason for each: `drc.NOT_CHECKED` (thin slivers, creepage, comparison with libraries, back drilling,
tuning profiles, the angle between tracks). A custom rule that is not understood is named in the result (`Found.notes`); the
other rules still count, whereas KiCad drops the whole file.

## Copper pours (`ecad/pour.py`)

Compared with `tools/fission180/ecad/pour_check.py --drc board...`: KiCad 10 fills a copy anew, we fill the same board,
and the areas are laid over each other. "off" is the area only one of the two has, leaving out what lies under the net's
own pads, tracks and vias; "thick" is the part of it that is wider than 0.02 mm (the rest is how round edges are cut into
straight pieces). Then each pour is measured against everything of another net, and KiCad's DRC looks at our fill.

What is not the same:

| Where | KiCad | Fission 180 | Why |
| --- | --- | --- | --- |
| round texts on copper | a free rectangle, as wide as its letters | the same, as wide as our letters (up to 0.15 mm more or less) | our own stroke font |
| a text cut out of copper ("knockout") | pours over it, and its own DRC then reports it | keeps the clearance | a pour may not touch it |
| a spoke or strip that is only just wide enough | sometimes kept | sometimes left out (below 0.87 of the smallest width) | a few thousandths of a millimetre decide |
| hatched pours, a via of the net | a ring and spokes | solid copper round it | connects at least as well |
| hatched pours, very small slits | kept | closed when smaller than the smallest hole | |
| texts in outline fonts without the shapes in the file | drawn with the font | our stroke letters | we do not read font files |

| corners rounded where two pours of a net overlap | now and then a slit at the zone's edge stays | closed | less than the smallest width |
| a board whose edge crosses itself (view_base) | cuts at one of the arcs | cuts at the whole edge it can close, and says so | the edge is wrong |

Custom rules for clearance, holes, the board's edge, thermal gap, spoke width and "zone_connection" are kept.

KiCad 10.0.9 does not finish filling `neapolitan` (it stands still for minutes): that board is **not compared**.

In mm2, both sides filled on 2026-12-23. No pour of ours was nearer to anything than its clearance allows on any of them.

| Board | Copper poured | off | thick |
| --- | --- | --- | --- |
| StickHub | 725 | 0.5 | 0.00 |
| ecc83 | 1 254 | 0.3 | 0.00 |
| xy-limit | 3 558 | 0.5 | 0.01 |
| chainlinkDriver | 5 211 | 0.6 | 0.01 |
| sonde xilinx | 2 108 | 0.4 | 0.02 |
| complex_hierarchy | 5 353 | 9.9 | 0.04 |
| video | 40 955 | 17.8 | 0.08 |
| tomu-fpga | 129 | 0.7 | 0.09 |
| fomu | 129 | 0.7 | 0.09 |
| coldfire | 30 021 | 5.4 | 0.24 |
| bitaxeGamma | 9 496 | 1.5 | 0.26 |
| One-Air-Max | 15 238 | 4.2 | 0.28 |
| pic_programmer | 10 617 | 4.8 | 0.37 |
| custom_pads_test | 8 716 | 3.4 | 0.51 |
| kopflos | 9 539 | 3.6 | 0.70 |
| ESP32-C3-DevKit-Lipo | 738 | 2.4 | 0.75 |
| multichannel_mixer | 17 775 | 4.2 | 1.03 (two spokes KiCad leaves out) |
| view_base | 6 179 | 3.7 | 1.30 (its crossing edge) |
| pico-ice | 2 263 | 4.7 | 1.45 (pockets KiCad drops) |
| interf_u | 5 565 | 10.0 | 1.61 (widths of texts) |

