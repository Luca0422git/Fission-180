# Fission 180's own electronic parts: what is in it, and what was checked how

The library (`src/Mod/Fission180/fission180/ecad/parts/`) is made by our own code: 41 package families that draw 413
named footprints with a 3D shape each, 203 symbols, 412 parts. License: LGPL-2.1-or-later, as the rest of Fission 180.
**Nothing is copied from another library.** KiCad's, SparkFun's and Adafruit's libraries were read as numbers, to
compare; none of their files or drawings is in Fission 180.

- `packages.py`: lands by the sums of IPC-7351B (fillets: density level "nominal") from the bodies' sizes in JEDEC,
  IEC and makers' outlines; each family names its source (`Family.source` / the comment above it).
- `packages3d.py`: plain shapes from the same numbers, so a lead always stands on its pad (a test checks every one).
- `symbols.py`: drawn after IEC 60617 and, for gates, ANSI Y32.14.
- `parts.py`: a symbol with a package and a value. `Part.source` names the sources of each real part's pins.

## The checks

`tools/fission180/ecad/compare_parts.py` repeats them (KiCad 10.0.9, unpacked by `get_kicad.sh`):

| Command | Result on 2026-12-23 |
|---|---|
| `pins` | 825 pins of 70 symbols: number, name and unit as in KiCad's symbols, no difference |
| `opens` | KiCad opens and draws all 413 footprints and 203 symbols that we write |
| `board` | one of each footprint on one board: KiCad's DRC has no finding (courtyard, silk, mask, clearance, holes) |
| `lands` | 165 footprints against KiCad's of the same package: 119 within 0.15 mm, 46 not (below) |
| in FreeCAD | the 3D shapes of all 399 footprints that have one are made by `electronics_board3d.package_shape`: valid solids, 34 s for all |
| `spice` | all 46 SPICE cards run in ngspice; forward voltage, gain, on resistance, op amps as followers are in range |

## Pins of the real parts

A part gets in only when two public sources agree. The first is always KiCad's symbol, compared by the tool above, with
one exception: the TIP31C and TIP32C, which KiCad 10 does not have (their order B C E: Adafruit's
TIP30, a type of the same family, and the data sheets below). The second is in the tables below. **On 24 December 2026 the data sheets of TI, onsemi and Vishay were
opened and read**: the 48 rows of the first table, every pin of them, and no pin of ours was wrong (74HC00 pins 9 and 10 and the LM7905 / LM7912, the weak ones until
then, are right). The page counts from the first page of the PDF. "As quoted by a web search" means that the text of the data sheet was
seen in a search result, not the PDF itself.

| Parts | The data sheet that was read |
|---|---|
| 2N3904 | onsemi's data sheet 2N3904/D, Rev. 3, page 1 |
| 2N3906 | onsemi's data sheet 2N3906/D, Rev. 4, page 1 |
| PN2222A | onsemi's data sheet PN2222A, Rev. 1.1.0, page 2 |
| BC547B | onsemi's data sheet BC546/D, Rev. 8, page 1 |
| BC557B | onsemi's data sheet BC556B/D, Rev. 3, page 1 |
| MMBT3904 | onsemi's data sheet MMBT3904LT1/D, Rev. 15, page 1 |
| MMBT3906 | onsemi's data sheet MMBT3906LT1/D, Rev. 15, page 1 |
| MMBT2222A | onsemi's data sheet MMBT2222LT1/D, Rev. 13, page 1 |
| BC847B | onsemi's data sheet BC846ALT1/D, Rev. 21, page 1 |
| BC857B | onsemi's data sheet BC856ALT1/D, Rev. 18, page 1 |
| TIP31C | onsemi's data sheet TIP31C/D, Rev. 2, page 2 |
| TIP32C | onsemi's data sheet TIP32C/D, Rev. 2, page 2 |
| 2N7002 | onsemi's data sheet NDS7002A/D, Rev. 11, page 1 |
| BSS138 | onsemi's data sheet BSS138/D, Rev. 7, page 1 |
| 2N7000 | onsemi's data sheet NDS7002A/D, Rev. 11, page 1 |
| BS170 | onsemi's data sheet MMBF170/D, Rev. 9, page 1 |
| LM358 | TI's data sheet SLOS068AB, page 3 |
| LM324 | TI's data sheet SLOS066AE, page 3 |
| TL072 | TI's data sheet SLOS080W, page 5 |
| TL074 | TI's data sheet SLOS080W, page 8 |
| NE5532 | TI's data sheet SLOS075K, page 2 |
| LM741 | TI's data sheet SNOSC25D, page 3 |
| LM339 | TI's data sheet SLCS006Z, page 4 |
| LM393 | TI's data sheet SLCS005AH, page 3 |
| LM7805, LM7809, LM7812 | TI's data sheet SNOSBT0L, page 3, and onsemi's MC7800/D, Rev. 29, page 1 |
| LM7905, LM7912 | TI's data sheet SNOSBQ7C, page 1, and onsemi's MC7900/D, Rev. 21, page 1 |
| LM317 | TI's data sheet SLVS044Z, page 5 |
| LM2596S | TI's data sheet SNVS124G, page 4, and onsemi's LM2596/D, Rev. 2, page 1 |
| TL431 | onsemi's data sheet TL431/D, Rev. 45, page 1; TI's SLVS543S, page 4, has the same leads and counts them from the other end |
| 74HC00 | TI's data sheet SCLS181H, page 3 |
| 74HC02 | TI's data sheet SCLS076G, page 3 |
| 74HC04 | TI's data sheet SCLS078H, page 3 |
| 74HC08 | TI's data sheet SCLS081J, page 3 |
| 74HC14 | TI's data sheet SCLS085L, page 3 |
| 74HC32 | TI's data sheet SCLS200F, page 3 |
| 74HC74 | TI's data sheet SCLS094F, page 3 |
| 74HC86 | TI's data sheet SCLS100F, page 3 |
| 74HC125 | TI's data sheet SCLS104F, page 3 |
| 74HC138 | TI's data sheet SCLS107G, page 3 |
| 74HC165 | TI's data sheet SCLS116H, page 3 |
| 74HC595 | TI's data sheet SCLS041J, page 3 |
| 74HC245 | TI's data sheet SCLS131F, page 3 |
| NE555 | TI's data sheet SLFS022K, page 3 |
| ULN2003A | TI's data sheet SLRS027T, page 3 |
| L293D | TI's data sheet SLRS008D, page 3 |
| MAX232 | TI's data sheet SLLS047N, page 3 |
| PCF8574 | TI's data sheet SCPS068K, page 3 |
| LM35 | TI's data sheet SNIS159H, page 3 |

**Not read** (the makers' sites cannot be opened from here or refuse programs; of a diode the band is all there is to compare):

| Parts | Second source |
|---|---|
| 1N4148, 1N4148W, 1N4148WS, 1N4001, 1N4007, 1N5408, 1N5819, 1N4728A, 1N4733A, 1N4742A | the cathode band is pin 1 (IEC 60617, IPC-7351) |
| M7, SS14, SS34, BZT52C3V3, BZT52C5V1, BZT52C12 | the cathode band is pin 1 |
| SMAJ5.0CA, SMBJ12CA | a part that is the same both ways |
| USBLC6-2SC6 | ST's data sheet of the USBLC6-2SC6Y, as quoted by a web search |
| AO3400A | SparkFun's EAGLE libraries (DiscreteSemi, AO3404A; components101) |
| AO3401A | SparkFun's EAGLE libraries (DiscreteSemi, the P-channel types in SOT23-3; components101) |
| IRF540N | Fairchild's data sheet, as quoted by a web search |
| IRLZ44N | SparkFun's EAGLE libraries (DiscreteSemi, TO220V: G D S) |
| IRF9540N | SparkFun's EAGLE libraries (DiscreteSemi, NDP6020P, TO220V: G D S) |
| MCP6002 SOIC-8, MCP6002 DIP-8 | SparkFun's EAGLE libraries (IC-Amplifiers, OPAMP-DUAL) |
| MCP6001 | Microchip's data sheet (MCP6001R and MCP6001U have other pins), as quoted by a web search |
| AMS1117-3.3, AMS1117-5.0, AMS1117-1.8, AMS1117-ADJ | SparkFun's EAGLE libraries (IC-Power, LD1117 / LM1117 in SOT223) |
| AP2112K-3.3, MCP73831-2 | SparkFun's EAGLE libraries (IC-Power) |
| TP4056 | UMW's data sheet, as quoted by a web search |
| DS1307 SOIC-8, DS1307 DIP-8 | SparkFun's EAGLE libraries (Clocks) |
| PC817 | KTP's data sheet of its PC817C, as quoted by a web search |
| ATmega328P-PU, ATmega328P-AU, ATtiny85-20PU, ATtiny85-20SU, RP2040 | SparkFun's EAGLE libraries (IC-Microcontroller) |
| STM32F103C8T6 | ST's own pin data (STM32_open_pin_data, STM32F103C(8-B)Tx.xml) |
| ESP32-WROOM-32E | Espressif's own library (ESP32-WROOM-E) |
| 24LC256 SOIC-8, 24LC256 DIP-8, W25Q128JVS | SparkFun's EAGLE libraries (IC-Memory) |
| CH340G, CH340C, FT232RL | SparkFun's EAGLE libraries (IC-Comms) |
| MCP3008 DIP-16, MCP3008 SOIC-16 | Adafruit's EAGLE library (MCP3008) |
| TMP36 | Analog Devices' data sheet TMP35_36_37, as quoted by a web search |
| DS18B20 | SparkFun's EAGLE libraries (Sensors) |
| USB-C receptacle | SparkFun's EAGLE libraries (Connectors, USB_C) |

Left out, because only one source was found: IRLR024N. The relay of the SRD size has no maker's name for the same
reason: the places of its pins match KiCad's Sanyou relay, but no second source says which of the contacts 3 and 4
closes. Its description tells the person to compare.

The **P2N2222A** (C B E) is not the PN2222A (E B C) of this library: two parts, two orders. The **BS170** (D G S) is the
2N7000 (S G D) the other way round. Some web pages give wrong pins for the IRF540N (S G D); the data sheet says G D S.

## Lands that differ from KiCad's by more than 0.15 mm, and why

Both are good lands. KiCad often takes the land a maker prints in a data sheet, ours come from the sums.

| Footprint | Largest difference | Why |
|---|---|---|
| Tantalum A to E | 0.30 to 0.46 longer pads | ours has the full fillet at the bend of the terminal; KiCad has Kemet's land |
| SMA, SMB, SMC | 0.31 shorter pads | nominal fillet on both sides; KiCad's pad reaches further in |
| SOD-123, SOD-323, SOD-523 | 0.30 to 0.66 | ours: gull-wing sums with a fillet at heel and toe, as wide as the lead; KiCad has makers' short, wide pads |
| MELF, MiniMELF, MicroMELF | 0.16 to 0.29 | the sums with the tolerance of the metal caps; KiCad has Vishay's lands |
| SC-70, SC-70-5, SC-70-6 | 0.26 to 0.35 longer pads | the lead's length has a wide tolerance (0.26 to 0.46), which the sum adds to the heel |
| SOT-223 | tab 3.19 instead of 3.80 wide | ours is the tab (3.0) with its side fillet; KiCad adds copper for heat |
| SOT-89 | one pad in KiCad, three in ours | KiCad draws lead and tab 2 as one pad of a free shape; ours joins plain pads of the same number |
| DPAK, D2PAK | 0.60 and 0.83 at the leads | leads by the sum of the outline's tolerances; KiCad's are Infineon's lands |
| DFN 2x2, DFN 4x4, SON 5x6 | 0.15 to 0.29 | another maker's thermal pad or terminal length: compare with your part's data sheet |
| Radial capacitors 10 and 18 mm, DO-201 | 0.20 smaller pads, drill 0.1 less | hole = lead + 0.25 to the next 0.1 mm, ring 0.5; KiCad's are rounded up |
| Axial resistors 0204, 0207 | 0.20 larger pads, drill 0.1 more | the same rule, the other way |
| SMD electrolytic capacitors | 0.20 to 0.50 | ours is Panasonic's table for the can sizes; KiCad's are IPC sums |
| Barrel jack | 2.6 x 4.0 instead of 3.5 x 3.5 | same places and slots, another ring |
| Push button 6 x 6 | 1.8 / 1.0 instead of 2.0 / 1.1 | hole for the 0.7 lead by our rule |
| Slide switch 2.0 mm | 2.0 instead of 2.5 high | same places and drills; more room between pads and body |
| CR2032 holder | 17.0 instead of 17.8 | our own sum from the holder's 21.2 mm length; the contact area under the cell |
| ESP32-WROOM-32E | one thermal pad 3.7 x 3.7 | KiCad has nine small squares and 12 vias; ours is Espressif's outline of the pad: add vias on your board |
| Mounting hole with pad | 6.0 instead of 6.4 | a washer for M3 (ISO 7089 is 7.0 outside, a screw head 5.5) needs the choice of the person |
| C 1812, L 0805 | 0.19, 0.22 | one tolerance for all kinds of chip here; KiCad has a table for each kind |

The origin of every footprint is the middle of the part. In KiCad, parts with leads have it at pad 1.

## SPICE cards

Our own, fitted by hand to a few numbers of the data sheets (forward voltage, gain, threshold, on resistance, capacitance,
gain-bandwidth). Good for bias points and switching. Not modelled: slew rate, offset and noise of op amps, heat, the
spread between parts. No maker's model file is in the library.

Regulators (78xx, 79xx, AMS1117, LM317, AP2112K), comparators (LM393, LM339), the NE555 and the TL431 have models of their
behaviour (`ecad/parts/behaviour.py`), made from the public block diagrams; each says in its own words what it shows and
what not, and the simulation passes that on. Beside ngspice: `tools/fission180/ecad/compare_spice.py`, the decks `chip_*`.

**What switches on and off by itself** (`ecad/spice_swing.py`): a 555, a Schmitt gate, a comparator or op amp round a capacitor, two gates
in a ring, two transistors that take turns. Its rest tells nothing, so the panel starts with *Over time*, about four periods long by the
textbook's formula, and the verdict at rest says so in place of calling the LEDs dark. A run over time begins with the capacitor that
decides empty, as when the supply comes on: from the calculated balance a Schmitt gate or a ring of gates would never start.

## What the parts stand

The verdict after a simulation (`ecad/spice_verdict.py`) holds each part against these numbers. The list is
`ecad/parts/limits.py`; a test compares it with this table.

**Where they are from.** "(read)" means that the data sheet itself was opened on 24 December 2026, on the page that is named (counted from the first
page of the PDF): TI, onsemi and Vishay. All other numbers are as a web search quoted them from the data sheet or table named beside them (23 and 24
December 2026): Nexperia's server refuses programs, and the other makers' cannot be opened from here. Before a board goes out, compare the ones
that matter with the data sheet of the very part you buy. Where makers differ, the lower number is taken. What was not found
is not in the list, and the verdict says that it does not know: 1812 resistors, the gate of the IRF540N and the IRF9540N, the
LEDs 0201 and 0402 (they count as their larger relatives), coils, capacitors without a voltage in their value.

Vishay's IRF540 and IRF9540 (documents 91021 and 91078) stand 20 V at the gate, but they are other types than those with the N, and
such relatives do differ: Vishay's IRLZ44 stands 10 V (91328), the IRLZ44N 16 V. So the two gates stay open.

**What the reading put right**: the NE5532 stands 36 V, not 44 V (TI's newest sheet); the LM7905 25 V at its input, not 35 V; the LM7912 30 V between input
and output; MMBT3904, MMBT3906, MMBT2222A, BC847B and BC857B take 0.225 W on a plain board, not 0.35 W or 0.25 W; the LM317 in SOT-223 1.5 W, not 1.67 W;
the 1N4148 150 mA and 400 mA for a moment, not 200 mA and 450 mA. New: what M7, 1N5408, SS14, 1N4148WS, BC857B and BS170 take for a moment, and
the least supply of LM393 and LM339.

* What a part's own fields or value say goes first: `Power`, `Current`, `Voltage` (a diode: `Reverse Voltage`), `10u/16V`.
* "Heat" is without a heat sink. For regulators and parts in TO-220 it is our own sum: 100 degrees more than the air,
  divided by the thermal resistance to the air that the data sheet gives.
* What lasts is the highest mean over 20 ms (our own rule: one wave of 50 Hz). "For a moment" is held against the peak.
* "At most": diodes the wrong way round, transistors from collector to emitter or drain to source, regulators from input to
  ground, chips between their supply pins.

| Part | Limits | From |
|---|---|---|
| FISSION_LED_RED | 30 mA; for a moment 80 mA; at most 5 V | Lite-On's data sheet LTST-C170KRKT; Kingbright's WP7113 and WP813 (5 and 10 mm) say the same 30 mA |
| FISSION_LED_YELLOW | 30 mA; for a moment 80 mA; at most 5 V | Lite-On's data sheets LTST-C170KSKT and LTST-C191KSKT |
| FISSION_LED_GREEN | 30 mA | Arrow's and Avnet's data of Lite-On's LTST-C170GKT |
| FISSION_LED_BLUE | 20 mA; at most 5 V | Lite-On's LTST-C170TBKT: 76 mW, run at 20 mA (RS, datasheets.com) |
| FISSION_LED_WHITE | 20 mA; at most 5 V | Lite-On's data sheet LTW-170TK |
| 1N4148 | 150 mA; for a moment 400 mA; at most 100 V | onsemi's data sheet 1N914/D, Rev. 6, page 2, and Vishay's 81857 of 7 Nov 2024, page 1 (read); Nexperia's 1N4148; 1N4448 (makers differ: the lower number counts) |
| 1N4148W | 150 mA; at most 100 V | onsemi's data sheet MMSD4148T1/D, Rev. 14, page 1 (read: 200 mA); those of Diodes Inc., Vishay and Diotec for SOD-123 (makers differ: the lower number counts) |
| 1N4148WS | 150 mA; for a moment 300 mA; at most 75 V | onsemi's data sheet 1N4148WS/D, Rev. 4, page 1 (read) |
| 1N4001 | 1 A; for a moment 30 A; at most 50 V | onsemi's data sheet 1N4001/D, Rev. 18, page 2, and Vishay's 88503 of 29 Apr 2020, page 1 (read) |
| 1N4007 | 1 A; for a moment 30 A; at most 1 kV | onsemi's data sheet 1N4001/D, Rev. 18, page 2, and Vishay's 88503 of 29 Apr 2020, page 1 (read) |
| M7 | 1 A; for a moment 30 A; at most 1 kV | onsemi's data sheet S1M/D, Rev. 3, page 2, and Vishay's 88711 of 7 May 2024, page 1 (read): the S1M, its like in the same package |
| 1N5408 | 3 A; for a moment 200 A; at most 1 kV | onsemi's data sheet 1N5400/D, Rev. 12, page 2, and Vishay's 88516 of 19 Dec 2025, page 1 (read) |
| 1N5819 | 1 A; for a moment 25 A; at most 40 V | onsemi's data sheet 1N5817/D, Rev. 11, page 2, and Vishay's 88525 of 1 Jul 2020, page 1 (read) |
| SS14 | 1 A; for a moment 40 A; at most 40 V | Vishay's data sheet 88746 of 23 Apr 2020, page 1 (read) |
| SS34 | 3 A; for a moment 100 A; at most 40 V | onsemi's data sheet SS39/D, Rev. 5, page 2, and Vishay's 88751 of 23 Apr 2020, page 1 (read) |
| BZT52 | heat 0.3 W | Vishay's data sheet BZT52 (0.5 W; 0.3 W on the least copper) (makers differ: the lower number counts) |
| 1N47 | heat 1 W | Vishay's data sheet 85816 of 7 Nov 2024, page 1 (read: 1.3 W with its leads kept cool); other makers' 1N4728A to 1N4758A (makers differ: the lower number counts) |
| 2N3904 | 200 mA; at most 40 V; heat 0.625 W | onsemi's data sheet 2N3904/D, Rev. 3, page 1 (read) |
| 2N3906 | 200 mA; at most 40 V; heat 0.625 W | onsemi's data sheet 2N3906/D, Rev. 4, page 1 (read) |
| MMBT3904 | 200 mA; at most 40 V; heat 0.225 W | onsemi's data sheet MMBT3904LT1/D, Rev. 15, page 1 (read): on a plain board (FR-5); 0.3 W and more only on better ones |
| MMBT3906 | 200 mA; at most 40 V; heat 0.225 W | onsemi's data sheet MMBT3906LT1/D, Rev. 15, page 1 (read): on a plain board (FR-5); 0.3 W and more only on better ones |
| PN2222A | 600 mA; at most 40 V; heat 0.625 W | onsemi's (Fairchild's) data sheet PN2222A, Rev. 1.1.0, pages 2 and 3 (read: 1 A); ST's for the current (makers differ: the lower number counts) |
| MMBT2222A | 600 mA; at most 40 V; heat 0.225 W | onsemi's data sheet MMBT2222LT1/D, Rev. 13, page 1 (read): on a plain board (FR-5); 0.3 W and more only on better ones |
| BC547B | 100 mA; at most 45 V; heat 0.5 W | onsemi's data sheet BC546/D, Rev. 8, page 1 (read: 0.625 W); Diotec's BC547 for the heat (makers differ: the lower number counts) |
| BC557B | 100 mA; for a moment 200 mA; at most 45 V; heat 0.5 W | onsemi's data sheet BC556B/D, Rev. 3, page 1 (read: 0.625 W); Philips' BC556; BC557 for the heat (makers differ: the lower number counts) |
| BC847B | 100 mA; at most 45 V; heat 0.225 W | onsemi's data sheet BC846ALT1/D, Rev. 21, page 1 (read): on a plain board (FR-5); 0.3 W and more only on better ones |
| BC857B | 100 mA; for a moment 200 mA; at most 45 V; heat 0.225 W | onsemi's data sheet BC856ALT1/D, Rev. 18, page 1 (read): on a plain board (FR-5); 0.3 W and more only on better ones |
| TIP31C | 3 A; for a moment 5 A; at most 100 V; heat 2 W | onsemi's data sheets TIP31C/D, Rev. 2, page 2, and TIP31A/D, Rev. 17, page 1 (read) |
| TIP32C | 3 A; for a moment 5 A; at most 100 V; heat 2 W | onsemi's data sheets TIP32C/D, Rev. 2, page 2, and TIP31A/D, Rev. 17, page 1 (read) |
| 2N7002 | 115 mA; for a moment 800 mA; at most 60 V; gate 20 V; heat 0.2 W | onsemi's data sheet NDS7002A/D, Rev. 11, page 2, and Vishay's 70226, Rev. F, page 2 (read) |
| 2N7000 | 200 mA; for a moment 500 mA; at most 60 V; gate 20 V; heat 0.4 W | onsemi's data sheet NDS7002A/D, Rev. 11, page 2, and Vishay's 70226, Rev. F, page 2 (read) |
| BSS138 | 220 mA; for a moment 880 mA; at most 50 V; gate 20 V; heat 0.36 W | onsemi's data sheet BSS138/D, Rev. 7, page 2 (read; the BSS138L is another type: 200 mA) |
| BS170 | 500 mA; for a moment 1.2 A; at most 60 V; gate 20 V; heat 0.35 W | onsemi's data sheet MMBF170/D, Rev. 9, page 2, and Vishay's 70226, Rev. F, page 2 (read: both 0.83 W); an older one, BS170/D, for the heat (makers differ: the lower number counts) |
| AO3400A | 5.7 A; for a moment 30 A; at most 30 V; gate 12 V; heat 1.4 W | Alpha & Omega's data sheet AO3400A |
| AO3401A | 4 A; at most 30 V; gate 12 V; heat 1.4 W | Alpha & Omega's data sheet AO3401A |
| IRF540N | 33 A; for a moment 110 A; at most 100 V; heat 1.61 W | International Rectifier's data sheet IRF540N (62 degrees/W) |
| IRLZ44N | 47 A; at most 55 V; gate 16 V; heat 1.61 W | Infineon's data sheet IRLZ44NPbF (62 degrees/W) |
| IRF9540N | 23 A; at most 100 V; heat 1.61 W | International Rectifier's data sheet IRF9540N; the heat as IRF540N's, the same package |
| LM358 | at most 32 V; at least 3 V | TI's data sheet SLOS068AB, page 4 (read); the LM358B stands 40 V |
| LM324 | at most 32 V; at least 3 V | TI's data sheet SLOS066AE, page 5 (read); the LM324B stands 40 V |
| TL072 | at most 36 V | TI's data sheet SLOS080W, page 10 (read); 36 V for some packages, 42 V for the others: the lower number counts |
| TL074 | at most 36 V | TI's data sheet SLOS080W, page 10 (read); 36 V for some packages, 42 V for the others: the lower number counts |
| NE5532 | at most 36 V; at least 10 V | TI's data sheet SLOS075K, page 3 (read); onsemi's NE5532/D, Rev. 2, page 3 (read: 44 V) (makers differ: the lower number counts) |
| MCP6001 | at most 7 V; at least 1.8 V | Microchip's data sheet DS20001733 |
| MCP6002 | at most 7 V; at least 1.8 V | Microchip's data sheet DS20001733 |
| LM741 | at most 36 V | TI's data sheet SNOSC25D, page 4 (read); the LM741C |
| LM393 | 20 mA; at most 36 V; at least 2 V | TI's data sheet SLCS005AH, page 4 (read) |
| LM339 | 20 mA; at most 36 V; at least 2 V | TI's data sheet SLCS006Z, page 5 (read) |
| AMS1117 | 1 A; at most 15 V; heat 1.11 W | Advanced Monolithic Systems' data sheet AMS1117 (90 degrees/W) |
| LM78 | 1.5 A; at most 35 V; heat 1.54 W | TI's data sheet SNOSBT0L (LM7805, LM7812), page 4 (read); onsemi's MC7800/D, Rev. 29, page 1 (read: 65 degrees/W) |
| LM79 | 1.5 A; at most 35 V; input to output 30 V; heat 1.54 W | TI's data sheet SNOSBQ7C, page 2 (read); onsemi's MC7900/D, Rev. 21, page 2 (read: 65 degrees/W) |
| LM7905 | 1.5 A; at most 25 V; heat 1.54 W | TI's data sheet SNOSBQ7C, page 2 (read): 25 V, less than its relatives; onsemi's MC7900/D, Rev. 21, page 2 (read: 35 V) (makers differ: the lower number counts) |
| LM317 | 1.5 A; input to output 40 V; heat TO-220: 1.54 W, SOT-223: 1.5 W | TI's data sheet SLVS044Z, page 6 (read) and 7 (SOT-223: 66.8 degrees/W); onsemi's LM317/D, Rev. 18, page 2 (read: 65 degrees/W) |
| AP2112K | 600 mA; at most 6.5 V; at least 2.5 V; heat 0.54 W | Diodes Inc.'s data sheet AP2112 (184 degrees/W) |
| TL431 | 100 mA; at most 36 V | TI's data sheet SLVS543S, page 5 (read), what it is made for; at most 150 mA and 37 V |
| NE555 | 200 mA; at most 16 V; at least 4.5 V | TI's data sheet SLFS022K, page 4 (read), what it is made for; at most 225 mA and 18 V |
| 74HC | 25 mA; at most 6 V; at least 2 V | TI's data sheets of the SN74HC00 (SCLS181H), 02, 04, 08, 14, 32, 74, 86, 138, 165, page 4 of each (read): made for 6 V, at most 7 V |
| SW_Push | 50 mA; at most 12 V | C&K's data sheet PTS645, a button of this size |
| SW_Slide | 100 mA; at most 12 V | C&K's data sheet OS series (OS102011MS2Q) |
| Chip resistors | 0201: 0.05 W; 0402: 0.0625 W; 0603: 0.1 W; 0805: 0.125 W; 1206: 0.25 W; 1210: 0.33 W; 2010: 0.66 W; 2512: 1 W | Vishay's data sheet 20035 (D/CRCW e3) of 14 Apr 2026, page 1 (read: 0402 to 2512); Yageo's RC_L and JLCPCB's table; 1210 and 2010 (Vishay: 0.5 W and 0.75 W): makers differ, the lower number counts |
| MELF resistors | 0102: 0.2 W; 0204: 0.25 W; 0207: 0.4 W | Vishay's data sheet MMU 0102, MMA 0204, MMB 0207 |
| Resistors with leads | 0204: 0.125 W; 0207: 0.25 W; 0309: 0.5 W; 0414: 1 W | the part's own name in the library |

An electrolytic capacitor stands no voltage the wrong way (Nichicon's and Nippon Chemi-Con's guidelines); the verdict speaks up from 0.5 V.
A closed contact is 0.1 ohm and an open one 100 Mohm, the bounds of C&K's PTS645.

## Not in it yet

No SPICE card: microcontrollers, memories, interface chips, sensors, motor drivers, switching regulators, relays, crystals,
fuses. No connectors by Molex, no RJ45, no SD card holder, no displays, no radio modules but the ESP32-WROOM-32E.
