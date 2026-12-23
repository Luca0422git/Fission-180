# Electronics beside KiCad: every difference found

KiCad runs as a separate program; its reports and files are the measure. Each part has its section: what was compared,
with what command, and what is not the same (and why that is so, or what is still to do).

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
- KiCad 4 and older (before format 20171130): not read; a sentence says to save the board in a newer KiCad first.

Boards written for KiCad 9 that hold what only KiCad 10 knows (each is told in a sentence): rectangles with round corners become an outline of
the same shape, hatched drawings lose their hatching, crosses (`point`) and "same-numbered pads are joined" are left
out. A board read from a KiCad 10 file is written in KiCad 10's format and keeps all of them.

KiCad's order of findings and which of two equally near things an "unconnected" line names depend on the order in the
file: `multichannel_mixer-unrouted` (a KiCad 9 test version's file) names a track instead of the via on its end, 3 times.

## Netlist (`ecad/netlist.py`)

Compared with `tools/fission180/ecad/compare_netlist.py --keep <folder> <folder or .kicad_sch>...`: kicad-cli 10.0.9 exports
the netlist in both its formats (`kicadsexpr` and `kicadxml`); every net with its name and its pins, the names and kinds of the
pins, and every part with its value, footprint, sheet and fields must be the same.

| Designs | Nets | Differences |
| --- | --- | --- |
| KiCad's own demos: @DN@ | @DNN@ | @DND@ |
| the open boards of the corpus: @CN@ | @CNN@ | @CND@ |

How a net gets its members and its name is not written in KiCad's documentation in every detail. It was found by asking kicad-cli
about small sheets, one for each question; the unit tests (`test_ecad_netlist.py`) hold the answers. In short:

- Things touch at their ends. A wire that ends on the middle of another, a pin on the middle of a wire, wires that cross and
  wires that lie on one another without a common end are not joined; a junction joins them. A label counts on the middle, too.
  (Our own editor sets the junction by itself when a wire or a pin is put there: `sch_ops`.)
- The strongest name wins: global label, global supply symbol, local supply symbol, local label, sheet label, sheet pin, pin;
  among equals the sheet nearest to the top, then the alphabet. One exception: when a wire leaves by an entry a bus that has
  no label of its own, the name from the sheet below wins.
- A net without a name is called after a pin: `Net-(R1-Pad1)`, `Net-(U1-OUT)`; one pin alone: `unconnected-(U1-OUT-Pad3)`.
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
(`cynthion`, `CM5_MINIMA_3`, `ESP32-C3-DevKit`). The corpus' `kicad10` folders were made that way. Our own reader takes the units
and aliases of the originals as they are, and the comparison was made with the originals (`as-published`) as well.

## ERC (`ecad/erc.py`)

Compared with `tools/fission180/ecad/compare_erc.py --keep <folder> <folder or .kicad_sch>...`: every finding of
`kicad-cli sch erc` with its rule, how bad it is and what it is about.

| Designs | The same | Different |
| --- | --- | --- |
| test sheets, one case each (6 sheets, about 270 cases) | 394 | 5 |
| KiCad's own demos: @DE@ | @DES@ | @DED@ |
| the open boards of the corpus, KiCad 10 copies: @CE@ | @CES@ | @CED@ |
| the same boards as published, KiCad 6 to 9 files | @AES@ | @AED@ |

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

Rules that are not checked, with the reason, are in `erc.NOT_CHECKED` (shown to the user with the findings):
`lib_symbol_mismatch`, `overlapping_rule_areas`, `simulation_model_issue`, and four that kicad-cli 10 knows by name but gave
on none of the test sheets made for them (`bus_entry_needed`, `bus_label_syntax`, `bus_to_bus_conflict`, `conflicting_netclasses`).

Time (one core): netlist 0.28 s and ERC 0.36 s for 15 sheets with 1855 symbols (`jetson-agx-thor-baseboard`), 0.54 s and
0.62 s for 73 sheets with 2876 symbols (`vme-wren`), 0.01 to 0.03 s for one sheet: it can run after every edit.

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

Custom rules for clearance, holes, the board's edge, thermal gap, spoke width and "zone_connection" are kept.
