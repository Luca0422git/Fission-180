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
TIP30, a type of the same family, and the data sheets below). The second is in this table. **The makers' own sites could not be opened from here**, so
"as quoted by a web search" means that the text of the data sheet was seen in a search result, not the PDF itself.

| Parts | Second source |
|---|---|
| 1N4148, 1N4148W, 1N4148WS, 1N4001, 1N4007, 1N5408, 1N5819, 1N4728A, 1N4733A, 1N4742A | the cathode band is pin 1 (IEC 60617, IPC-7351) |
| M7, SS14, SS34, BZT52C3V3, BZT52C5V1, BZT52C12 | the cathode band is pin 1 |
| SMAJ5.0CA, SMBJ12CA | a part that is the same both ways |
| USBLC6-2SC6 | ST's data sheet of the USBLC6-2SC6Y, as quoted by a web search |
| 2N3904, MMBT3906, MMBT2222A, 2N7002, BSS138, TL431 | SparkFun's EAGLE libraries (DiscreteSemi) |
| 2N3906 | a maker's data sheet (1 emitter, 2 base, 3 collector), as quoted by a web search |
| PN2222A | Adafruit's EAGLE library (2N2222, TO92-EBC; the P2N2222A is the other way round) |
| BC547B | DigiKey's article on BC107/BC547/BC847 and Wikipedia on the BC548: C B E |
| BC557B | components101 and a Motorola data sheet, as quoted by a web search: C B E (Philips counts the same leads from the other end) |
| MMBT3904 | SparkFun's EAGLE libraries (DiscreteSemi, SOT23-3: B E C) |
| BC847B | Nexperia's data sheet, as quoted by a web search |
| BC857B | onsemi's data sheet BC856ALT1/D, as quoted by a web search |
| TIP31C | onsemi's data sheet TIP31C/D, as quoted by a web search |
| TIP32C | Central Semiconductor's data sheet, as quoted by a web search |
| AO3400A | SparkFun's EAGLE libraries (DiscreteSemi, AO3404A; components101) |
| AO3401A | SparkFun's EAGLE libraries (DiscreteSemi, the P-channel types in SOT23-3; components101) |
| 2N7000 | onsemi's data sheet 2N7000/D, as quoted by a web search |
| BS170 | onsemi's data sheet BS170/D, as quoted by a web search |
| IRF540N | Fairchild's data sheet, as quoted by a web search |
| IRLZ44N | SparkFun's EAGLE libraries (DiscreteSemi, TO220V: G D S) |
| IRF9540N | SparkFun's EAGLE libraries (DiscreteSemi, NDP6020P, TO220V: G D S) |
| LM358 SOIC-8, LM358 DIP-8, LM339 SOIC-14, LM339 DIP-14 | SparkFun's EAGLE libraries (IC-Amplifiers) |
| LM324 SOIC-14, LM324 DIP-14, TL074 SOIC-14, TL074 DIP-14 | Adafruit's EAGLE library (QUAD_OPAMP) |
| TL072 SOIC-8, TL072 DIP-8, NE5532 SOIC-8, NE5532 DIP-8, MCP6002 SOIC-8, MCP6002 DIP-8, LM393 SOIC-8, LM393 DIP-8 | SparkFun's EAGLE libraries (IC-Amplifiers, OPAMP-DUAL) |
| MCP6001 | Microchip's data sheet (MCP6001R and MCP6001U have other pins), as quoted by a web search |
| LM741 DIP-8 | TI's data sheet SNOSC25D, as quoted by a web search |
| AMS1117-3.3, AMS1117-5.0, AMS1117-1.8, AMS1117-ADJ | SparkFun's EAGLE libraries (IC-Power, LD1117 / LM1117 in SOT223) |
| LM7805, LM7809, LM7812 | TI's data sheet LM340, as quoted by a web search |
| LM7905, LM7912 | components101 and circuits-diy: 1 ground, 2 input, 3 output |
| LM317 TO-220, LM317 SOT-223 | SparkFun's EAGLE libraries (IC-Power, V_REG_317) |
| AP2112K-3.3, MCP73831-2 | SparkFun's EAGLE libraries (IC-Power) |
| LM2596S-3.3, LM2596S-5.0 | onsemi's data sheet LM2596/D, as quoted by a web search |
| TP4056 | UMW's data sheet, as quoted by a web search |
| 74HC00 SOIC-14, 74HC00 DIP-14 | TI's data sheet SCLS181H (pins 1 to 5, 7, 11 to 14) and WikiChip's page (outputs 6 and 8), as quoted by a web search; 9 and 10, the two equal inputs of gate 3, are what is left |
| 74HC02 SOIC-14, 74HC02 DIP-14 | build-electronic-circuits.com and TI's data sheet SCHS125, as quoted by a web search |
| 74HC04 SOIC-14, 74HC04 DIP-14 | NESdev's page and TI's data sheet CD74HC04, as quoted by a web search |
| 74HC08 SOIC-14, 74HC08 DIP-14 | NESdev's and build-electronic-circuits.com's pages, as quoted by a web search: all pins |
| 74HC14 SOIC-14, 74HC14 DIP-14 | SparkFun's EAGLE libraries (IC-Logic, 74*7014, the same pins) |
| 74HC32 SOIC-14, 74HC32 DIP-14 | TI's data sheet of the SN74HC32 and Futurlec's page, as quoted by a web search |
| 74HC74 SOIC-14, 74HC74 DIP-14 | TI's data sheet SCLS094F, as quoted by a web search |
| 74HC86 SOIC-14, 74HC86 DIP-14 | build-electronic-circuits.com, all pins |
| 74HC125 SOIC-14, 74HC125 DIP-14, 74HC165 SOIC-16, 74HC165 DIP-16, 74HC595 SOIC-16, 74HC595 DIP-16 | SparkFun's EAGLE libraries (IC-Logic) |
| 74HC138 SOIC-16, 74HC138 DIP-16 | TI's data sheet SCLS107G, as quoted by a web search |
| 74HC245 SOIC-20, 74HC245 TSSOP-20, 74HC245 DIP-20 | Adafruit's EAGLE library (74*245) |
| NE555 SOIC-8, NE555 DIP-8 | SparkFun's EAGLE libraries (IC-Special-Function) |
| DS1307 SOIC-8, DS1307 DIP-8 | SparkFun's EAGLE libraries (Clocks) |
| ULN2003A SOIC-16, ULN2003A DIP-16 | TI's data sheet SLRS027, as quoted by a web search |
| L293D DIP-16 | TI's data sheet SLRS008D (outputs 3, 6, 11, 14; supplies 8, 16) and components101, as quoted by a web search |
| PC817 | KTP's data sheet of its PC817C, as quoted by a web search |
| ATmega328P-PU, ATmega328P-AU, ATtiny85-20PU, ATtiny85-20SU, RP2040 | SparkFun's EAGLE libraries (IC-Microcontroller) |
| STM32F103C8T6 | ST's own pin data (STM32_open_pin_data, STM32F103C(8-B)Tx.xml) |
| ESP32-WROOM-32E | Espressif's own library (ESP32-WROOM-E) |
| 24LC256 SOIC-8, 24LC256 DIP-8, W25Q128JVS | SparkFun's EAGLE libraries (IC-Memory) |
| CH340G, CH340C, FT232RL | SparkFun's EAGLE libraries (IC-Comms) |
| MAX232 SOIC-16, MAX232 DIP-16 | SparkFun's EAGLE libraries (IC-Comms, MAX2323) |
| PCF8574 DIP-16, PCF8574 SOIC-16W | NXP's data sheet, as quoted by a web search |
| MCP3008 DIP-16, MCP3008 SOIC-16 | Adafruit's EAGLE library (MCP3008) |
| LM35 | TI's data sheet SNIS159, as quoted by a web search |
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

## Not in it yet

Comparators, regulators, logic, timers and other chips have no SPICE card. No connectors by Molex, no RJ45, no SD card
holder, no displays, no radio modules but the ESP32-WROOM-32E.
