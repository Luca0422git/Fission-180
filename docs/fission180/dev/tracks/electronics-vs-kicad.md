# Electronics beside KiCad: every difference found

KiCad runs as a separate program; its reports and files are the measure. Each part has its section: what was compared,
with what command, and what is not the same (and why that is so, or what is still to do).

## Fabrication files (`ecad/gerber.py`, `drill.py`, `positions.py`, `bom.py`, `stroke_font.py`)

What was compared, for KiCad's demo boards and the open-source boards of `corpus.json`:

- **Drill, position and parts lists**: `python3 tools/fission180/ecad/fab_vs_kicad.py [--version 9|10] board.kicad_pcb ...`
  holds every hole, slot and tool, every part's place, angle and side, and every line of the parts list against
  `kicad-cli pcb export drill`, `pcb export pos` and `sch export bom`. Not rounded, not sampled: every one.
- **Gerber files**: both programs' files are turned into areas and subtracted from each other. "Thick" is what is left after
  0.01 mm is taken off all round: a place where one has copper (or an opening) and the other has not. The rest is a hair's
  breadth along the edges, because the two follow round shapes with other small steps. Letters are left out of the subtraction
  (they have to differ, see below); instead the box each text fills is compared. (The table further down compares pictures, with
  letters and all, and with a program that shares nothing with this one.)
- **Assembly, comment, courtyard and the other drawing layers** were held against KiCad the same way on six boards (glasgow, splitflap,
  orangecrab, esp32-c3, feeder, video), because the picture comparison below had spots there that nobody had looked into: at most
  0.035 mm² different on a layer beside the letters, and every text in its place. (Cyrillic writing on esp32-c3 is 3% wider in ours.)
- **An independent reader**: gerbonara (Apache 2.0; a check here, not part of Fission 180) opens our Gerber and drill files, and finds
  the same outer sizes as in KiCad's.

Result with KiCad 10, all with the same state of our code (24 December 2026):

| | Board files | What was held against each other | Different |
| --- | --- | --- | --- |
| Drill files | 55 | 31,370 holes and slots, their tools, the layers they join | 0 |
| Position files | 55 | 9,490 parts | 0 |
| Parts lists | 44 | 1,864 lines | 0 |
| Gerber files: copper, paste, outline | 40 | every layer (432 with mask and silkscreen) | no thick difference beyond the ones below |
| Gerber files: solder mask, silkscreen | the same | every layer | see below |

### What was wrong in ours and is fixed

| Found on | What it was |
| --- | --- |
| kopflos, launch, solo | Mask webs thinner than the smallest allowed one stayed when they ran at an angle or beside round openings (up to 4.9 mm² on a board) |
| a test board | A text ending in a line end stood 0.8 of a letter's height off |
| custom-pads | A pad of a shape of its own without any drawing in it got no paste opening |
| castor, cynthion, hackrf-one | The parts list missed parts whose own text field "DNP" says that they are not fitted |
| One-Air-Max, tinytapeout | Fitted and not fitted parts of one value stood in one line of the parts list |
| jetson-agx-thor-baseboard | Names of parts that would stand on their head were turned round together with the side they hang on, so about 100 of 1,190 names stood on the other side of their place. Settled with a test board of 96 texts (every angle of part and text, three ways to hang), KiCad 9 and 10. The rule check sees the names in the new place too |
| vme-wren | Vias that leave out their unused rings and overlap each other lost the ring that joins them (6-25 mm² on each of 10 inner layers). Settled with a test board: a via counts for every neighbour, a pad only when it keeps its ring in any case or its neighbour is a via; two rings that only meet in a point do not count |

### What is still different, and why

| Where | How much | Why |
| --- | --- | --- |
| Letters in silkscreen, comment and assembly layers | the letters' own shapes; same place, height and width of line | KiCad's stroke font is its own work. Ours is drawn anew (`stroke_font.py`), so an "a" looks a little different. Widths are the same for all 108 characters held against each other; `# $ ( ) , / [ ] _ { } |` and the raised 2 and 3 reach up to a quarter of the letter's height more or less up or down, and with them the box they are cut out of (jetson, 0.85 mm²). No copper is touched unless someone writes in copper |
| Texts in a font of the computer (royalblue54L, tinytapeout, ESP32-C3) | up to 100 mm² of silkscreen | The font is not on the machine that made the comparison, and KiCad then takes another one. When the board file has the letters' outlines in it, ours uses them; else ours writes in its own letters and says so in a note |
| Letters cut out of a filled box (ESP32-C3, back) | 0.2 mm² | The letters' shapes again |
| Copper near letters written in copper (launch) | 0.017 mm² on each layer | The ends of those letters |
| Solder mask with a smallest web (kopflos, solo, cover, launch, fomu, pico-ice) | rims of 0.001-0.005 mm, which add up to 11.7 mm² on a board as full as launch; thicker than 0.01 mm: up to 0.74 mm² (solo-A, front), mostly rounded corners | KiCad joins the openings with rounder corners and coarser steps. Nothing that opens or closes a pad |
| Tracks with arcs (glasgow, orangecrab) | 0.004-0.009 mm² on a layer | Steps along an arc |
| Measurements written at an angle of 30° or 45° | 0.13 mm², drawing layer | The letters' shapes |
| Two vias of **different** nets that overlap, both without their unused rings (no real board has it) | the inner rings | KiCad draws them; ours leaves them out. The rule check says that the two vias short |
| Tool list of a blind via without a drill size | a tool of 0 mm | KiCad writes `T1C0.000`; ours leaves a hole of no size out and says so |
| Boards of KiCad 9 that say "vias not covered" | all vias | KiCad 10 loses `(tenting none)` when it reads a KiCad 9 file. Ours does what the file says |
| Mask openings of rounded pads, beside KiCad 9 (castor, cynthion) | 0.003 mm² at each corner, up to 2.7 mm² on a layer | KiCad 9 keeps the corner tighter, KiCad 10 lets it grow with the opening. Ours does as KiCad 10 |

### What was not compared

- **Parts lists without a schematic** beside the board: microwave, multichannel_mixer-unrouted, fomu, neapolitan, OrangeCrab, solo-A,
  solo-C, cover-a, cover-c, chainlinkDriver.
- **KiCad 9:** drill and position files of bitaxe, castor, cynthion, custom-pads, ecc83, mixer, pads-inside-pads and RoyalBlue54L (all the
  same) and the Gerber files of bitaxe, castor, cynthion and kopflos. It cannot open 7 demo boards, glasgow and macropad, which
  KiCad 10 wrote; the other boards were held against KiCad 10 only.
- **Bar codes and pictures** on a board are not drawn into the Gerber files (KiCad leaves out pictures too). The export names the bar codes.
- **ODB++ and IPC-2581** are not written.

## All real designs, all checks

29 designs of other people (19 open-source projects and 10 of KiCad's own examples; `tools/fission180/ecad/corpus.json` says
which, from where and under what license) go through KiCad 10 and through Fission 180, and the answers are laid side by side.
The tables are written by `python3 tools/fission180/ecad/compare_all.py`; the numbers for each design stand in
`tools/fission180/ecad/compare_all.json`, the causes in `compare_causes.json` beside it.

How to read them:

- "The same" counts only what both programs were asked and both answered in the same way. What was left out stands under
  "Not compared", with the reason. A blank cause with "not looked into" means just that.
- An ERC finding is the same when rule, severity and sheet are the same and it is about the same pins, labels or wires (by
  their ids). Where a rule is about names, not things (two names on one net and the like), the place has to be one of those
  that KiCad gives, too; if it is not, it stands below as "KiCad names another place".
- A DRC finding is the same when the rule is the same and it is about the same things (by their ids). Missing connections
  are weaker: only their number for each net is compared, because each program draws the missing line where it likes.
  KiCad lists at most 199 findings of some rules; what we find beyond that is not counted as a difference.
- The boards are taken as they are stored: no pour is filled anew before the checks and the Gerber files. (That comparison is
  the section "Copper pours". `drc --refill-zones` of KiCad 10 hangs on the board of neapolitan, 2 s of work in 7 minutes, so it is
  left out there.)
- Boards of KiCad 5: its tracks have no ids, so KiCad 10's own save of the board is checked by both programs, with the rules
  that stood in the old file. neapolitan's board is of KiCad 4, which we do not open: there all board checks use KiCad 10's save,
  with the rules of a new design.
- Schematics of KiCad 5: kicad-cli does not open them. KiCad gets what Fission 180 made of them; whether that was read rightly is
  checked with the project's own board, whose nets KiCad 5 took from the same schematic (the row "The schematic saved by us").
- Gerber files are compared as pictures with points of 0.01 mm: a place counts as different when one side has something
  there that is more than 0.02 mm away from anything on the other side. A difference within a text and a little room round
  it counts as "the shape of a letter"; that each text is there, as big and in the same place, is checked apart. The limit of
  this: a thing under a text that only KiCad draws would be taken for a letter (one that only we draw is found on copper, mask,
  paste and outline).
- "The board saved by us": when the lines of a Gerber file differ, the pictures are compared, to 0.01 mm.
- KiCad's checks that we do not do at all, and why, are listed in `drc.NOT_CHECKED` and `erc.NOT_CHECKED`; how often KiCad
  found something with them is in the JSON file ("aside"): about 3,150 findings of its ERC and 2,030 of its DRC. All but one say that
  a part differs from KiCad's own library or that the library is not there.

What this comparison found wrong in Fission 180, repaired since (so it no longer stands in the tables): dimensions of KiCad 5
boards were missing in the Gerber files; Cyrillic letters were printed as boxes with a question mark (and nobody was told when a
letter is missing: now a sentence says so); texts of height 0 left a dot; a blank after a value split a line of the parts list;
several rules of the ERC, the DRC and the netlist (in the sections below).

<!-- compare_all.py writes from here -->

| What is compared | Designs | without any difference | The same | Different | our bug | on purpose | KiCad's oddity | the comparison | not looked into |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Netlist: which pins are joined, and the parts | 29 of 29 | 29 | 4810 nets | 0 | 0 | 0 | 0 | 0 | 0 |
| ERC: the check of the schematic | 29 of 29 | 15 | 2612 findings | 29 | 0 | 25 | 4 | 0 | 0 |
| DRC: the check of the board | 29 of 29 | 10 | 4486 findings | 133 | 0 | 50 | 83 | 0 | 0 |
| Gerber files: the picture of each layer | 29 of 29 | 19 | 523 layers | 638 | 0 | 73 | 3 | 562 | 0 |
| Drill files: every hole | 29 of 29 | 29 | 12425 holes | 0 | 0 | 0 | 0 | 0 | 0 |
| Position file: where each part goes | 29 of 29 | 29 | 3970 parts | 0 | 0 | 0 | 0 | 0 | 0 |
| Parts list (BOM) | 29 of 29 | 29 | 1243 lines | 0 | 0 | 0 | 0 | 0 | 0 |
| The board saved by us: KiCad sees the same board | 29 of 29 | 23 | 23 boards | 6 | 0 | 1 | 5 | 0 | 0 |
| The schematic saved by us: KiCad sees the same schematic | 29 of 29 | 22 | 22 schematics | 45 | 0 | 20 | 21 | 4 | 0 |

Left out of the table: 33389 places in the Gerber files where a letter has another shape (see below: on purpose).

### Not compared

Nothing.
### Every kind of difference

**Netlist: which pins are joined, and the parts**

No difference found in what was compared.

**ERC: the check of the schematic**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| endpoint_off_grid: KiCad names another place | 4 | 2 | feeder at (60.325, 39.370): Pin 1 (VDD) of U3 is off the grid: wires will not meet it. (warning) on / | The same part. KiCad tells of one of its pins that are off the grid, we of another one. | on purpose |
| label_dangling: only ours | 3 | 1 | solo at (227.330, 77.470): The net name "CHARGE2" is on nothing. (error) on /solo/Sheet5DDC9C58/, 00f15510-8040-0080-0000-000000000225 | 24 labels of that sheet are on nothing and lead to the sheet above. KiCad tells of 21 of them and leaves out CHARGE2, CHARGE3 and R, which stand there in the same way. Why it does so is not known; we tell of all of them. | KiCad's own oddity |
| label_multiple_wires: only KiCad | 1 | 1 | tt-demo at (289.560, 210.820): Label connects more than one wire at 2895599, 2108200 ["Label 'IREF'", 'Horizontal Wire, length 2.54 mm'] (warning) on /, fd30f78e-84a7-40f7-87f6-0... | The label is 0.1 micrometre beside the corner of one wire; KiCad takes that for two wires. | KiCad's own oddity |
| multiple_net_names: KiCad names another place | 6 | 4 | solo at (245.110, 33.020): "GNDREF" and "GND" are names of one net; it is called GNDREF. (warning) on /solo/Sheet5DDC9C58/ | The same two names on the same net. Such names meet in several places, and each program points at one of them. | on purpose |
| multiple_net_names: only ours | 1 | 1 | castor at (238.125, 132.715): "GND" and "SLD" are names of one net; it is called GND. (warning) on /MCU/, GND SLD | One net with three names: we tell of each pair of names, KiCad once for the net. | on purpose |
| net_not_bus_member: KiCad names another place | 4 | 2 | glasgow at (143.510, 87.630): The net "Y6" leaves a bus that has no net of that name. (warning) on /IO Banks/Bank A/ | The same net, which leaves the bus in several places. Each program points at one of them. | on purpose |
| same_local_global_label: KiCad names another place | 10 | 9 | fomu at (27.940, 22.860): "+5V" is there as a name for this sheet only and as one for the whole design. (warning) on  | The same two names on the same net. Such names meet in several places, and each program points at one of them. | on purpose |

**DRC: the check of the board**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| annular_width: only KiCad | 2 | 1 | demo-royalblue at (143.230, 94.820): Annular width (board setup constraints min annular width 0.0500 mm; actual 0.0000 mm) / PTH pad 1 [+BATT] of J2 0748ed42-5622-4acc-8f34-ac8f04299fcf | Pad 1 of J2 is there twice in one place; KiCad then says that no ring is left. By hand: (1.7 mm - 1.0 mm) / 2 = 0.35 mm. | KiCad's own oddity |
| clearance: only KiCad, by less than 0.0005 mm | 21 | 2 | orangecrab at (156.952, 103.175): Clearance violation (zone clearance 0.15 mm; actual 0.149999 mm) / Rule Area on F.Cu, B.Cu and 4 more 00000000-0000-0000-0000-000000000000 / Rule A... | KiCad complains about a gap that is short by a rounding of its own (0.099999 instead of 0.1 mm). We let half a micrometre pass. | on purpose |
| clearance: only ours | 2 | 2 | demo-pic-programmer at (137.376, 133.513): Zone (GND) and text "PIC PROGRAMMER V03" are 0.475 mm apart; 0.508 mm is needed. B.Cu 00000000-0000-0000-0000-00005b22134f c6208add-4302-44fa-95a7-... | The distance of a pour from a text in copper. Fission 180 prints text with letters of its own, which are a little wider or higher here and there. The check looks at what we print. | on purpose |
| connection_width: only ours | 15 | 1 | demo-mixer at (100.170, 75.075): Zone (GND) is only 0.249 mm wide here; 0.3 mm is needed. B.Cu 2a2e83ed-a77d-476f-8432-6de9bc7f83ed | The pour runs as a strip of 0.249 mm past the same pads of every channel, 19 times (one of them looked at in the picture of the layer). KiCad tells of 4 of them, without saying where; we tell of all. | KiCad's own oddity |
| hole_clearance: only ours | 12 | 1 | demo-cm5 at (82.570, 50.700): The hole of J101 is 0 mm from zone (GND); 0.2 mm is needed. In1.Cu b3599290-d714-43cb-a811-670de758f5eb 6639aad9-23df-4a45-9cb9-f9efd7cc4ef0 | Holes without copper whose pad is on the outer layers only: KiCad looks no further, but the drill goes through the inner layers too, and there the ground pour lies over the hole (0 mm). | KiCad's own oddity |
| shorting_items: only ours | 4 | 1 | cynthion at (108.100, 83.000): A short: pad 4 of R1 (CONTROL_VBUS_IN) touches track (CONTROL_SENSE-). B.Cu eb2b552b-dd20-4169-99ce-e15249b08877 7d93bcec-aaa0-472d-a9af-d65edfb7d387 | The sense tracks reach 0.0115 mm into both pads of each current-measuring resistor. KiCad reports one of the two pads, we report both. | KiCad's own oddity |
| silk_edge_clearance: only KiCad | 1 | 1 | solo at (126.600, 63.700): Silkscreen clipped by board edge / Segment on Margin c6a238b3-7018-4e92-965b-0cf19e7c55d0 / Reference field of C17 3487c0af-415c-4755-b22d-3a0cc5de... | Fission 180 prints text with letters of its own, which are a little wider or higher here and there. The check looks at what we print. | on purpose |
| silk_edge_clearance: only ours | 2 | 1 | demo-cm5 at (127.243, 81.138): Drawing of Module301 runs over the board's edge. B.SilkS e0b3cc82-3993-496f-81a4-a231d9611576 0f7959ba-0c1e-45ea-824c-45e2e4a3aaf3 | The same places are reported by both, each program names one of the pieces of the edge that are too near. These two are reported at one arc more. | KiCad's own oddity |
| silk_over_copper: only KiCad | 11 | 1 | pico-ice at (63.536, 101.862): Silkscreen clipped by solder mask / PCB text '~{SS}' on B.Silkscreen 233cf132-4d1c-46e8-84db-70c6c6f144c6 | KiCad names no second thing here. It does so only on boards with a smallest mask width, where it looks at its own picture of the mask; here that is larger than the openings. By hand: the lines of J4 are 0.165 mm from the nearest opening, the texts 0.001 to 0.33 mm. | KiCad's own oddity |
| silk_over_copper: only KiCad | 2 | 1 | feeder at (104.300, 57.000): Silkscreen clipped by solder mask / Arc of U2 on F.Silkscreen acc197c2-f23f-486f-89b0-225eed2740bd / Pad 1 [+3V3] of U2 on F.Cu e8b7daef-8580-4a10-... | The arc of U2 and the pads meet in one point, they share nothing: 0.000 mm. KiCad counts that as over the pad. | KiCad's own oddity |
| silk_over_copper: only KiCad | 1 | 1 | neapolitan at (95.160, 164.114): Silkscreen clipped by solder mask / Reference field of T1 be099efc-eafa-4be5-841e-87afe6775540 / Pad 3 [Net-(L1-Pad2)] of T1 on C1F 3ed9d9cc-5954-4... | Fission 180 prints text with letters of its own, which are a little narrower or lower here and there. The check looks at what we print. | on purpose |
| silk_over_copper: only KiCad | 1 | 1 | solo at (140.300, 59.725): Silkscreen clipped by solder mask / Reference field of CY1 73660bda-ca02-46f8-9133-6f43962514c3 | Fission 180 prints text with letters of its own, which are a little wider or higher here and there. The check looks at what we print. | on purpose |
| silk_over_copper: only ours | 5 | 1 | esp32-c3 at (134.356, 104.370): Text "IO5" runs over pad 2 of BAT1 (GND), where nothing is printed. B.SilkS 00000000-0000-0000-0000-000062b49b24 14ce9cf5-c71b-42ba-980e-78f17b954214 | Fission 180 prints text with letters of its own, which are a little wider or higher here and there. The check looks at what we print. | on purpose |
| silk_over_copper: only ours | 1 | 1 | macropad at (171.982, 91.450): Drawing of U1 runs over pad 1 of U1 (unconnected-(U1-PA02_A0_D0-Pad1)), where nothing is printed. B.SilkS 59920cfb-f2e9-4749-a370-c2c6381ab7b0 2aef... | KiCad forgets the line width of a drawn circle or arc in this check. By hand: the line reaches half its width further than its middle, and that is over the other thing. | KiCad's own oddity |
| silk_overlap: only KiCad | 3 | 1 | neapolitan at (62.159, 117.088): Silkscreen clearance / Segment of R75 on F.Silkscreen 4163a315-17f5-435c-a400-acc1d4e2e096 / Reference field of D7 a934a013-ef78-4f28-9619-e42648db... | Fission 180 prints text with letters of its own, which are a little narrower or lower here and there. The check looks at what we print. | on purpose |
| silk_overlap: only ours | 13 | 4 | esp32-c3 at (132.157, 88.255): Drawing of EXT1 and text "GND" are printed over each other. B.SilkS 782a3cc1-89e3-400e-b201-bdf521a920e1 00000000-0000-0000-0000-000062b49af9 | Fission 180 prints text with letters of its own, which are a little wider or higher here and there. The check looks at what we print. | on purpose |
| silk_overlap: only ours | 1 | 1 | feeder at (115.151, 75.322): Drawing of TP4 and drawing are printed over each other. F.SilkS 0c13d13a-2536-481f-a3c9-363752f71d42 1e17d4b2-fd69-4f82-b5ef-1c2a39374565 | KiCad forgets the line width of a drawn circle or arc in this check. By hand: the line reaches half its width further than its middle, and that is over the other thing. | KiCad's own oddity |
| silk_overlap: only ours | 1 | 1 | glasgow at (153.616, 86.910): Drawing of TP21 and drawing of U37 are printed over each other. B.SilkS 5a810c09-2551-4c10-974f-2bb6d426e484 9a8130bc-df0a-4bc6-86c6-f4c1238a4dfd | KiCad forgets the line width of a drawn circle or arc in this check. By hand: the line reaches half its width further than its middle, and that is over the other thing. | KiCad's own oddity |
| solder_mask_bridge: only KiCad | 6 | 1 | orangecrab at (137.427, 97.425): Rear solder mask aperture bridges items with different nets / Pad [<no net>] of FID1 on B.Cu 5b8f5693-2da9-4a24-90e5-3fa50df65478 / Zone [GND] on B... | The mask's opening round the fiducial mark has exactly the size of the gap in the pour (0.375 mm all round): they meet, but share nothing. | KiCad's own oddity |
| starved_thermal: only KiCad | 1 | 1 | pico-ice at (83.820, 134.620): Thermal relief connection to zone incomplete (layer In2.Cu; 2 spokes connected to isolated island) / Zone [+3V3] on In2.Cu, priority 0 4d5c07ab-95a... | KiCad counts a track on another layer as a spoke if it ends under the pour. We count what joins the pad to the pour on the layer itself. | on purpose |
| starved_thermal: only KiCad | 1 | 1 | castor at (111.500, 157.500): Thermal relief connection to zone incomplete (layer B.Cu; zone min spoke count 2; actual 1) / Zone [GND] on F.Cu and B.Cu, priority 0 080d1ca7-7dbf... | The pour in the file is 0.25 mm away from pad 5 of U6, so it has no spokes to count; a track joins it. | KiCad's own oddity |
| starved_thermal: only ours | 2 | 2 | kopflos at (111.665, 115.500): Pad 6 of PMOD1 (/PWR3V3) is held by 1 thermal spoke on In2.Cu; 2 are needed. In2.Cu 4ca92ab4-c53c-43f0-9994-74d209d37ed2 147fc891-f8a5-48ab-a446-af... | KiCad counts a track on another layer as a spoke if it ends under the pour. We count what joins the pad to the pour on the layer itself. | on purpose |
| track_dangling: only KiCad | 21 | 1 | castor at (58.122, 76.127): Track has unconnected end / Track (arc) [GND] on F.Cu, length 0.1223 mm 994a4c77-d277-42bd-9c1b-0c243465082b | Very short arcs that lie in a via or end exactly on a pad's edge: KiCad does not see them as joined. By hand: the end points are the same numbers in the file, or the copper overlaps by half the track's width. | KiCad's own oddity |
| track_dangling: only ours | 1 | 1 | neapolitan at (84.130, 128.010): Track (Net-(C105-Pad1)) has an end that leads nowhere. F.Cu 71df2d29-6d7d-4cca-8dc1-fe50d8d8556b | The track ends on a pad of another net. It joins nothing there, so its end is open (and the short is reported too). | KiCad's own oddity |
| unconnected_items: another number | 2 | 1 | castor: /LEDs/DATA: 0 ways missing here, KiCad says 1 | Very short arcs that lie in a via or end exactly on a pad's edge: KiCad does not see them as joined. By hand: the end points are the same numbers in the file, or the copper overlaps by half the track's width. | KiCad's own oddity |
| via_dangling: only ours | 1 | 1 | fomu at (21.030, 24.050): Via (+3V3) is connected on one layer only. 00000000-0000-0000-0000-00005be50f58 | The small via from In2 to the back joins nothing on the back. KiCad says nothing about it (another via stands beside it on In2). | KiCad's own oddity |

**Gerber files: the picture of each layer**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| another name of a file | 44 | 5 | fomu: tomu-fpga-B_Adhes.gba, ours: tomu-fpga-B_Adhesive.gba | Boards of KiCad 5: KiCad 10 keeps the short layer names of that time in the file names (B_SilkS), we use today's (B_Silkscreen). The contents are compared all the same. | on purpose |
| copper: the shape of a letter | 547 | 12 | demo-pic-programmer at (180.703, 44.996): F.Cu: 0.3465 mm2 in 1.113 x 2.316 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |
| drawing: the shape of a letter | 16684 | 25 | glasgow at (143.048, 87.388): B.Fab: 1.8540 mm2 in 22.084 x 3.586 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |
| other layers: a text at another place or size | 2 | 1 | splitflap at (124.470, 16.435): Cmts.User: a text 1.00 mm high, its edges off by up to 1.129 mm | Dimensions of KiCad 5: the file says "198.120 mm", KiCad 10 measures anew and writes "7.8000 in". We write what the file says. | KiCad's own oddity |
| other layers: only KiCad | 1 | 1 | orangecrab at (163.800, 114.903): Cmts.User: 0.0001 mm2 in 0.010 x 0.010 mm | Texts whose height is 0 in the file: KiCad draws them 0.001 mm high, we draw nothing. | KiCad's own oddity |
| other layers: the shape of a letter | 3984 | 18 | splitflap at (122.767, 16.434): Cmts.User: 1.5795 mm2 in 5.901 x 1.138 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |
| outline: the shape of a letter | 4 | 1 | macropad at (133.986, 55.755): Edge.Cuts: 0.0143 mm2 in 0.721 x 0.620 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |
| silkscreen: a font of the computer | 562 | 4 | tt-demo at (119.103, 83.846): F.SilkS: 8.9777 mm2 in 13.367 x 2.604 mm | A text in a font of the computer's (not KiCad's own letters). KiCad draws it anew with the fonts it finds, and our KiCad has none of them; we use the outlines that the file holds. | the comparison, not the design |
| silkscreen: the shape of a letter | 12094 | 27 | smartknob at (133.771, 64.700): F.SilkS: 0.6887 mm2 in 4.138 x 4.655 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |
| solder mask: only ours | 29 | 2 | solo at (128.584, 58.084): F.Mask: 0.0063 mm2 in 0.370 x 0.520 mm | Where too little mask would stand between two openings, both programs open the bridge as well. KiCad cuts the corners of such a bridge square, we round them: at most 0.05 mm, on bridges that are open anyway. | on purpose |
| solder mask: the shape of a letter | 76 | 2 | pico-ice at (69.180, 129.958): B.Mask: 0.0380 mm2 in 1.010 x 0.820 mm | Fission 180 draws text with letters of its own (KiCad's are KiCad's work). Each text is checked to be there, as big and in the same place. | on purpose |

**Drill files: every hole**

No difference found in what was compared.

**Position file: where each part goes**

No difference found in what was compared.

**Parts list (BOM)**

No difference found in what was compared.

**The board saved by us: KiCad sees the same board**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| DRC | 3 | 3 | solo: DRC: only before {'clearance': 7, 'shorting_items': 6, 'copper_edge_clearance': 58, 'silk_edge_clearance': 6}, only after {'shorting_items': 7, 'cl... | KiCad 5's file. Of several tracks of one net that are too near to a thing KiCad names the one it meets first, and calls one of them a short and the others a gap that is too small. That depends on the order in the file. The copper is the same (see the pictures of the layers). | KiCad's own oddity |
| DRC | 1 | 1 | neapolitan: DRC: only before {'clearance': 203}, only after {'clearance': 203} was ('findings', 'clearance', 'error', 'Clearance violation ( clearance 0.2000 m... | With the rules of a new design this board has more gaps that are too small than KiCad lists: it stops at 499 of them, and which ones they are depends on the order. The number and all layers are the same. | KiCad's own oddity |
| DRC | 1 | 1 | splitflap: DRC: only before {'clearance': 1}, only after {'clearance': 1} was ('findings', 'clearance', 'error', 'Clearance violation (zone clearance 0.5080 m... | The same gap, measured 0.0001 mm smaller: the round corners of KiCad 5's pours are rounded another way (at most 0.001 mm). | on purpose |
| DRC | 1 | 1 | demo-cm5: DRC: only before {'silk_over_copper': 2}, only after {'silk_over_copper': 2} was ('findings', 'silk_over_copper', 'warning', 'Silkscreen clipped by... | Two pads with the number 4 lie over each other (one with a hole, one flat); a printed line runs over both and KiCad names the one it meets first. | KiCad's own oddity |

**The schematic saved by us: KiCad sees the same schematic**

| Difference | How many | Designs | Example | Cause | Whose |
| --- | --- | --- | --- | --- | --- |
| KiCad's ERC: footprint_link_issues | 2 | 1 | hackrf-one: + footprint_link_issues warning / [('00000000-0000-0000-0000-00004f825d1b', 'Symbol U20 [W25Q80BV]', 248.92, 36.83)] | KiCad names one of several places or pins, or one of two parts that stand at mirrored places (x and y exchanged: it then tells of one of them only). Which one depends on the order in the file; the number of findings of the rule is the same. | KiCad's own oddity |
| KiCad's ERC: lib_symbol_issues | 1 | 1 | hackrf-one: + lib_symbol_issues warning / [('00000000-0000-0000-0000-00004f825d1b', 'Symbol U20 [W25Q80BV]', 248.92, 36.83)] | KiCad names one of several places or pins, or one of two parts that stand at mirrored places (x and y exchanged: it then tells of one of them only). Which one depends on the order in the file; the number of findings of the rule is the same. | KiCad's own oddity |
| KiCad's ERC: lib_symbol_mismatch | 14 | 2 | hackrf-one: + lib_symbol_mismatch warning / [('00000000-0000-0000-0000-00004f5bbd57', 'Symbol L7 [L]', 149.86, 114.3)] | Half circles in symbols of KiCad 6: opening an old file, KiCad changes them by 0.002 mm (0.508 becomes 0.5058), as they are in its library now. We keep what the file says, so KiCad finds the coil different from the one in its library. | KiCad's own oddity |
| KiCad's ERC: multiple_net_names | 2 | 1 | smartknob: + multiple_net_names warning / [('132f87af-fee0-4378-a134-77a68eb21f40', 'Symbol #PWR0118 Hidden pin 1 [GNDA, Power input, Line]', 163.83, 196.85),... | KiCad names one of several places or pins, or one of two parts that stand at mirrored places (x and y exchanged: it then tells of one of them only). Which one depends on the order in the file; the number of findings of the rule is the same. | KiCad's own oddity |
| KiCad's ERC: power_pin_not_driven | 1 | 1 | demo-mixer: power_pin_not_driven error / [('4fc8b0b1-dde7-47e8-aaa1-0b7e... ORIGINAL power_pin_not_driven error / [('4fc8b0b1-dde7-47e8-aaa1-0b7eb8f4a5e5', 'Sy... | KiCad names one of several places or pins, or one of two parts that stand at mirrored places (x and y exchanged: it then tells of one of them only). Which one depends on the order in the file; the number of findings of the rule is the same. | KiCad's own oddity |
| KiCad's netlist | 1 | 1 | kopflos: libparts ['libpart', ['lib', 'ld-connectors'], ['part', 'HR9... ORIGINAL libparts ['libpart', ['lib', 'ld-connectors'], ['part', 'HR911105A'], ['fi... | A field DESCRIPTION of the person's own: in a file of today's format KiCad takes it for its field Description, too. Nothing is lost. | KiCad's own oddity |
| a piece of the file added | 15 | 2 | glasgow: ram_lvds.kicad_sch: added: wire[d7be14f9-f4ba-497a-a544-9682544b5798]/pts/xy = 173.99 157.48 | A wire that runs on through a junction is written as two wires that end there: old files have such wires, and today's KiCad joins wires at their ends. The places, the netlist and the ERC are the same. | on purpose |
| a piece of the file lost | 3 | 2 | glasgow: ram_lvds.kicad_sch: lost: wire[d7be14f9-f4ba-497a-a544-9682544b5798]/pts/xy = 180.34 157.48 | A wire that runs on through a junction is written as two wires that end there: old files have such wires, and today's KiCad joins wires at their ends. The places, the netlist and the ERC are the same. | on purpose |
| another net than on the board | 4 | 1 | solo: +3V3 on the board is here {'+3V3': 25, '/solo/Sheet5DDC9C58/SCL': 1} | The board is older than the schematic: its N1 is wired like the part AS3956, the schematic has the AS3953 with other pin numbers. (Both are read as they are.) | the comparison, not the design |
| read again it is not the same | 2 | 2 | tt-demo: tinytapeout-demo.kicad_sch | A wire that runs on through a junction is written as two wires that end there: old files have such wires, and today's KiCad joins wires at their ends. The places, the netlist and the ERC are the same. | on purpose |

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
| a missing bracket before `filter_ratio` (some KiCad 9 wrote it, and KiCad reads over it) | written | it is what was meant |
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

## Schematic and symbol files (`ecad/kicad/sch.py`, `sym.py`, `project.py`)

Each file is read, written again and given to KiCad: its netlist and its ERC of our copy against those of the original
(`python3 tools/fission180/ecad/kicad_files.py FILE_OR_FOLDER...`). A whole way through the program (open, change, save as
`.FCStd`, open again, export) is `Fission180Tests/headless/elec_files_check.py`; with `FISSION180_ELEC_FILES` it takes real projects.

| What | Result |
|---|---|
| the examples of KiCad 9 and 10 (71 schematics, 59 symbol files) | netlist and ERC the same in all |
| the libraries of KiCad 9 and 10 (446 files) | the same symbols, all open in KiCad |
| the open-source projects as published (21 files) | 18 the same, 3 with the differences below; the nets are the same in all |
| the whole way: cynthion, glasgow, hackrf-one | 375, 598 and 379 nets, the same as KiCad's of the original |

What is different:

| Difference | Why |
|---|---|
| ERC: a coil "doesn't match copy in library" (hackrf-one 13 times, view_base once) | KiCad 6 drew its arcs through 0.635 mm, today's library through 0.6323 mm. We write what the file says; KiCad lets it pass only in a file of the old format. A warning, nothing is lost |
| ERC: of two findings about the same pair another one is reported (castor, cynthion, launch, pico-ice, hackrf-one, view_base) | KiCad drops the second of two findings that it takes for the same, and which one is second depends on the order in the file. Written in the original's order, castor, cynthion, launch and pico-ice are the same; the tool checks that by itself |
| netlist: a part has a description more (kopflos) | up to KiCad 7 it was a text beside the part, since KiCad 8 it is the part's own: the same words |
| power symbols are renamed in files of KiCad 6 and 7 ("ground" becomes GND on launch) | there the hidden pin's name decided the net, since KiCad 8 the name on the sheet does. Renamed, the nets stay as they were; the report says so |

### KiCad 5 and older (`ecad/kicad/old.py`)

`.sch` (version 1 to 4), `.lib` and `.dcm` are read, after the description in KiCad's own documentation source
(gitlab.com, kicad/services/kicad-dev-docs, "legacy"; the program's code was not looked at). kicad-cli cannot open such a
schematic, so the witness is the published project's own board: do the same pads hang together?
`python3 tools/fission180/ecad/compare_old.py FILE.pro...`, 2026-12-24:

| Design | Sheets | Parts | Pads | Nets the same |
|---|---|---|---|---|
| fomu | 1 | 52 | 143 | 31 of 31 |
| splitflap (chainlinkDriver) | 1 | 58 | 284 | 83 of 83 |
| orangecrab r0.2.1 | 7 | 150 | 778 | 170 of 170 |
| neapolitan (its KiCad 4 board saved by KiCad 10) | 4 | 289 | 753 | 167 of 167 |
| solo-C | 3 | 40 | 223 | 84 of 84 |
| solo-A | 3 | 48 | 231 | 77 of 81: N1 is an AS3953 on the sheet and an AS3956, with other pins, on the published board |

Exported and read by KiCad 9, each of the first five has the same nets there as here. That showed one thing about every
export: KiCad 6 and newer wants a wire to end at a junction and takes what hangs on the rest of it for not connected. Wires
are written that way now, also those drawn here.

`pico-ice` has a `.sch` too, but its board was changed later, so it says nothing.

### Tables, dimensions, alignment marks (`ecad/drawings.py`)

They are drawn on the board, on the sheet and in the Gerber files, and stay in the file as KiCad wrote them. A table can be moved,
copied and deleted here, but not made, turned or filled in.

- Tables, against the F.SilkS file of kicad-cli 9 (2026-12-24, seven small boards: with and without border, header line, row
  and column lines, joined cells, dashes): every line is the same. The letters start and end within 0.05 mm of KiCad's. No published board at hand has a
  table; `glasgow` has one on its schematic. A table that was turned in KiCad was not compared.
- A dimension on copper or silkscreen counts in the rule check, as in KiCad. An alignment mark on copper counts here too; KiCad
  9 says nothing when it lies across a track, although its Gerber file has it.

## Netlist (`ecad/netlist.py`)

Compared with `tools/fission180/ecad/compare_netlist.py --keep <folder> <folder or .kicad_sch>...`: kicad-cli 10.0.9 exports
the netlist in both its formats (`kicadsexpr` and `kicadxml`); every net with its name and its pins, the names and kinds of the
pins, and every part with its value, footprint, sheet and fields must be the same.

| Designs | Nets | Differences |
| --- | --- | --- |
| KiCad's own demos: 35 | 5361 | 0 |
| open boards in their original files (KiCad 6 to 10): 16 | 2553 | 0 |
| the corpus in KiCad 10's format: 27 | 6598 | 0, apart from the two damaged copies (283 pins, below) |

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
| a bus without a label of its own that begins at a sheet's pin `D[0..3]`: KiCad 10 joins it to a bus with the label `D[0..3]` elsewhere on the same sheet | not joined | KiCad 9 does not join them either, and nothing that is drawn says so. A label on the bus makes both say the same. In no design of the corpus |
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
| KiCad's own demos: 35 | 2048 | 0 |
| open boards in their original files: 11 | 2375 | 1 |
| the corpus in KiCad 10's format: 27 | 6431 | 300, of which 290 in the two copies that lost units |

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
| which of the places where a net leaves a bus, which pin of a part that is off the grid, which pin that a cross should keep open | may be another one | the comparison looks past it |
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
| a small pocket between pads that one spoke would just reach | sometimes left out | sometimes kept, or the other way round | a few thousandths of a millimetre decide |
| hatched pours, a via of the net | a ring and spokes | solid copper round it | connects at least as well |
| hatched pours, very small slits | kept | closed when smaller than the smallest hole | |
| texts in outline fonts without the shapes in the file | drawn with the font | our stroke letters | we do not read font files |
| hole of a footprint with a clearance of its own, and a custom rule for holes (launch) | the footprint's own counts | the custom rule counts, when it asks for more | the safe side |
| corners rounded where two pours of a net overlap | now and then a slit at the zone's edge stays | closed | less than the smallest width |

Custom rules for clearance, holes, the board's edge, thermal gap, spoke width and "zone_connection" are kept.

KiCad 10.0.9 does not finish filling `neapolitan` (it stands still for minutes): that board is **not compared**.

In mm2, on 2026-12-24. Measured by our own check, no pour of ours was nearer to anything than its clearance allows on any of
these 22 boards. "KiCad's DRC" says which of its counts differ between its pours and ours. The clearance findings on
custom_pads_test, pic_programmer, interf_u and coldfire are texts: KiCad measures its own letters, which are up to 0.09 mm wider there than
ours (our Gerbers draw ours). Three more were looked into; each is a tie of a few thousandths of a millimetre, not another rule:

- `isolated_copper` on view_base: four strips of 0.1 mm2 between U4's pads, just as wide as the pour's smallest width (0.254 to 0.262 mm).
  KiCad's round edges keep up to 0.005 mm more distance (measured there), which leaves such a strip too narrow.
- `connection_width` on multichannel_mixer: two spokes of C2 pad 2 that end within 0.003 mm of KiCad's limit for a spoke. We draw
  them, KiCad does not. No one limit fits all boards: on castor KiCad draws one that is nearer to it still.
- `starved_thermal` on castor: at U6 pad 5 KiCad's DRC counts spokes halfway across the gap. Our pour reaches 0.005 mm over that
  line and counts as one spoke of two, KiCad's own ends 0.002 mm before it and is not counted. Tried: with KiCad's pour moved
  over the line, KiCad reports its own too.

A pad with thermal spokes that no spoke reaches, and pads on a piece of pour that is cut off from the biggest one, are named in
the notes of `pour.fill`, so also when an EAGLE board is opened.

| Board | Copper poured | off | thick | time (processor) | KiCad's DRC |
| --- | --- | --- | --- | --- | --- |
| StickHub | 725 | 0.6 | 0.00 | 1.6 s | the same |
| ecc83-pp | 1254 | 0.3 | 0.00 | 0.2 s | the same |
| xy-limit | 3557 | 0.9 | 0.00 | 0.2 s | the same |
| solo-C | 1.25 | 0.0 | 0.00 | 0.1 s | the same |
| chainlinkDriver | 5211 | 0.6 | 0.00 | 0.6 s | the same |
| sonde xilinx | 2108 | 0.4 | 0.01 | 0.4 s | the same |
| feeder-mobo-ott | 8620 | 2.1 | 0.01 | 1.9 s | the same |
| complex_hierarchy | 5355 | 9.9 | 0.04 | 1.0 s | the same |
| video | 40955 | 17.8 | 0.08 | 7.1 s | the same |
| tomu-fpga (fomu) | 129 | 0.7 | 0.09 | 2.7 s | unconnected 27 to 26 |
| kit-dev-coldfire-xilinx_5213 | 30021 | 5.3 | 0.16 | 4.7 s | clearance 0 to 1 |
| ESP32-C3-DevKit-Lipo_Rev_D | 736 | 1.8 | 0.25 | 3.1 s | the same |
| pic_programmer | 10633 | 4.7 | 0.27 | 1.1 s | clearance 0 to 1 |
| One-Air-Max | 15237 | 5.4 | 0.29 | 13.0 s | copper_sliver 4 to 0 |
| view_base | 6180 | 3.0 | 0.40 | 1.7 s | isolated_copper 15 to 19 |
| bitaxeGamma | 9464 | 2.0 | 0.50 | 0.6 s | the same |
| custom_pads_test | 8716 | 3.4 | 0.51 | 0.3 s | clearance 0 to 1 |
| mainboard (castor) | 20976 | 8.4 | 0.68 | 12.7 s | starved_thermal 3 to 4 |
| kopflos | 9541 | 4.6 | 0.70 | 6.5 s | the same |
| pico-ice | 2264 | 4.3 | 0.90 | 4.4 s | the same |
| multichannel_mixer | 17775 | 4.1 | 1.02 | 2.3 s | connection_width 4 to 7 |
| interf_u | 5565 | 10.0 | 1.61 | 1.1 s | clearance 0 to 1 |

`launch` (385 parts, 370 zones, 98 644 mm2 on 4 layers), without KiCad's DRC: off 46.8, thick 12.6, none too near. It took 80 s of
the processor: boards of that size are slow to pour. (The machine was busy: the times above are longer than on a quiet one.)

