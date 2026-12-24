# Opening EAGLE designs: what is read, how it was checked, what differs

`fission180/ecad/eagle.py` (with `eagle_xml`, `eagle_draw`, `eagle_lib`, `eagle_sch`, `eagle_brd`) reads `.sch`, `.brd` and
`.lbr` of EAGLE 6 and newer into our model. It was written from the published `eagle.dtd`, EAGLE's help and the files
themselves; no other importer's code was read. KiCad (10.0.9) was only run beside it, to compare.

- `eagle.open_design(path)`: a `.sch` or `.brd` with its partner of the same name beside it, pours filled. The AI tool
  `electronics_design` uses it. `eagle.read_design(sch, brd)` and `eagle.read_library(lbr)` are the parts below.
- `report.notes` says in words, with counts, everything that is shown otherwise or not at all.
- Refused with a sentence: EAGLE 5 (binary), KiCad's `.brd`, files that declare entities, damaged or huge files.

## The check

`tools/fission180/ecad/compare_eagle.py` (`--fetch` gets the designs into `.fission180-cache/ecad/eagle`) prints a line for
each design. On 2026-12-23, for 83 pairs of `.sch` and `.brd` out of 30 projects (4 to 1004 parts):

| What | Result |
|---|---|
| nets of our schematic against the `<contactref>`s of the board | same in all but one design (2 of 359 pads, below) |
| "Update board from schematic" after opening | nothing to change, in all but that design |
| parts, pad places, pad nets, track length, vias, drills against KiCad's import of the `.brd` | the same in all |
| our design written as a KiCad project: does KiCad open it, and which nets does it find | opens, same nets, but for that design |
| connections open after pouring | none that EAGLE does not have too, but for the cases below |
| copper, mask and paste as areas, layer by layer (`--copper`), against KiCad's import | the same but for the reasons below |

## Differences, and why

Against KiCad's import (ours follows EAGLE):

- **Rings of pads and vias.** The design rules ask for a smallest ring; KiCad keeps the drawn diameter where that is smaller
  (Pro Micro's castellated pads: 1.75 mm drawn, drill 1.7 mm, ring at least 25 % of the drill). In inner layers EAGLE's
  pads are round, with a ring of their own; KiCad keeps the outer shape there.
- **Mask over vias.** Vias with a drill over `mlViaStopLimit` are open in EAGLE; KiCad's import covers all.
- **Four layers.** KiCad's command-line import puts EAGLE's layer 2 on `B.Cu` or `In1.Cu` (BigEasyDriver, SAMD51 Thing Plus); in the file they
  are the layers 2 and 15 of `(1*2*15*16)`, so `In1.Cu` and `In2.Cu`.
- KiCad drops filled areas on mask, paste and copper in some packages and boards (RFID reader: 949 mm2 of open mask).
- Names and values of parts stand in the same places (834 of 834 on four boards); KiCad makes the letters lower by the
  width of their line, ours keep EAGLE's size.
- KiCad renames parts without a number (`PWR` is `PWR0`, `3V1` is `UNK3V1`). We keep EAGLE's names.

The findings our own check has after pouring are the design's own, as far as they were looked at: silk over pads (most of them), tracks closer
than the board's rules, tracks that close a solder jumper (Metro Mini) and four-wire resistors (sapog), reported as shorts.

Two of them were opened in the window and looked at (2026-12-24): RedBoard (65 parts, 8 s) and FreeSoC2 (110 parts, 4 sheets, 4
copper layers, 5 s). Findings that look like mistakes of ours and are not: FreeSoC2's three shorts are lone vias (N$9 to N$11) inside the shield
pads of the USB sockets; RedBoard's six vias do lie in an area where its designer allows none (vRestrict); its header pads do run over the
board's edge.

Against EAGLE:

- open-ephys' extension board: two pins lie on a net's line without being joined to it. We join them, as KiCad does; the
  report names them.
- A pad thinner than the line of its pour gets no spokes here (EAGLE's are wider than the pad): it is joined whole.
- A pin with several pads and no net (USB shields: Pro Micro, SAMD51 Thing Plus; RedBoard's JP10): our check asks to join the pads, EAGLE
  does not.
- In two places a pour does not join what EAGLE's joins: MicroMod Artemis (R4 pad 1, no room for a spoke) and PyPortal Pynt
  (C3 pad 2 and C13 pad 2 hang on a small piece of the pour that is cut off). KiCad 10 fills the same boards with the same
  two connections open. The notes after opening name these pads; a track or a via closes them.
- `nc` pins that a net joins become passive, and a bus that ends on a pin goes on 0.6 mm: KiCad would read other nets.
- Square and octagonal vias are round. The milling layer is only drawn. Distances inside one net and the autorouter's
  settings are kept in `extra`, not used. EAGLE's drawing frame lies over our own sheet's frame.
- Several sheets become boxes on a first sheet; a module used several times is one sheet used several times.

## The designs and their licenses

None of them is in this repository; the unit tests use a small design written by hand.

- CC BY-SA 4.0: sparkfun/ RedBoard, ESP32_Thing, Pro_Micro, OpenLog, SAMD51_Thing_Plus, MicroMod_Artemis_Processor,
  Qwiic_Relay, Simultaneous_RFID_Tag_Reader, Teensy_Arduino_Shield_Adapter, FreeSoC2, MPU-9250_Breakout;
  watterott/SilentStepStick
- CC BY-SA 3.0: sparkfun/BigEasyDriver, PX4/Hardware, openenergymonitor/emonPi, and adafruit/ Adafruit-Circuit-Playground-Express-PCB,
  -Feather-M0-Basic-Proto-PCB, -Feather-RP2040-PCB, -GEMMA-M0-PCB, -Grand-Central-PCB, -ItsyBitsy-RP2040-PCB, -MPR121-PCB,
  -Metro-328-PCB, -Metro-ESP32-S2-PCB, -PyGamer-PCB, -PyPortal-PCB, -RGB-Matrix-HAT-PCB (two of them say only "Creative Commons
  Attribution, Share-Alike" in the README)
- MIT: sparkfun/MicroView. CERN OHL 1.1: pinoccio/hardware-pinoccio.
- CC BY-NC-SA: open-ephys/acquisition-board (not commercial: used for this check only).
