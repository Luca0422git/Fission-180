# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's parts library against KiCad (a check, never a source: nothing of KiCad's is written anywhere).

    python3 tools/fission180/ecad/compare_parts.py lands     our land patterns and KiCad's of the same package, by numbers
    python3 tools/fission180/ecad/compare_parts.py pins      our real parts' pins and KiCad's symbols: number, name, unit
    python3 tools/fission180/ecad/compare_parts.py opens     KiCad opens every footprint and symbol we write
    python3 tools/fission180/ecad/compare_parts.py spice     every SPICE card runs in ngspice (the copy inside KiCad) and gives sane numbers
    python3 tools/fission180/ecad/compare_parts.py board     a board with one of each package goes through KiCad's DRC

Needs the unpacked KiCad of get_kicad.sh (or FISSION180_KICAD_DIR=<its folder>). The differences that stay, and why:
docs/fission180/dev/tracks/electronics-parts.md."""

import argparse
import math
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "src/Mod/Fission180")]

import kicad_run  # noqa: E402

from fission180.ecad import board_ops, model, parts  # noqa: E402
from fission180.ecad.kicad import mod, pcb, sexpr, sym  # noqa: E402
from fission180.ecad.parts import packages  # noqa: E402

NEAR = 0.15  # mm
METRIC = {"0201": "0603", "0402": "1005", "0603": "1608", "0805": "2012", "1206": "3216", "1210": "3225", "1812": "4532", "2010": "5025", "2512": "6332"}
CHIP_FOLDERS = {"R": "Resistor_SMD", "C": "Capacitor_SMD", "L": "Inductor_SMD", "LED": "LED_SMD", "D": "Diode_SMD", "Fuse": "Fuse"}
# our footprint: KiCad's of the same package
LANDS = {
    "CP_Tantalum_A_3216-18": "Capacitor_Tantalum_SMD/CP_EIA-3216-18_Kemet-A",
    "CP_Tantalum_B_3528-21": "Capacitor_Tantalum_SMD/CP_EIA-3528-21_Kemet-B",
    "CP_Tantalum_C_6032-28": "Capacitor_Tantalum_SMD/CP_EIA-6032-28_Kemet-C",
    "CP_Tantalum_D_7343-31": "Capacitor_Tantalum_SMD/CP_EIA-7343-31_Kemet-D",
    "CP_Tantalum_E_7343-43": "Capacitor_Tantalum_SMD/CP_EIA-7343-43_Kemet-X",
    "D_SMA": "Diode_SMD/D_SMA",
    "D_SMB": "Diode_SMD/D_SMB",
    "D_SMC": "Diode_SMD/D_SMC",
    "D_SOD-123": "Diode_SMD/D_SOD-123",
    "D_SOD-323": "Diode_SMD/D_SOD-323",
    "D_SOD-523": "Diode_SMD/D_SOD-523",
    "D_MiniMELF": "Diode_SMD/D_MiniMELF",
    "D_MELF": "Diode_SMD/D_MELF",
    "R_MELF_0207": "Resistor_SMD/R_MELF_MMB-0207",
    "R_MiniMELF_0204": "Resistor_SMD/R_MiniMELF_MMA-0204",
    "R_MicroMELF_0102": "Resistor_SMD/R_MicroMELF_MMU-0102",
    "SOT-23": "Package_TO_SOT_SMD/SOT-23",
    "SOT-23-5": "Package_TO_SOT_SMD/SOT-23-5",
    "SOT-23-6": "Package_TO_SOT_SMD/SOT-23-6",
    "SOT-323_SC-70": "Package_TO_SOT_SMD/SOT-323_SC-70",
    "SOT-353_SC-70-5": "Package_TO_SOT_SMD/SOT-353_SC-70-5",
    "SOT-363_SC-70-6": "Package_TO_SOT_SMD/SOT-363_SC-70-6",
    "SOT-223": "Package_TO_SOT_SMD/SOT-223-3_TabPin2",
    "SOT-223-4": "Package_TO_SOT_SMD/SOT-223",
    "SOT-89-3": "Package_TO_SOT_SMD/SOT-89-3",
    "TO-252-2_DPAK": "Package_TO_SOT_SMD/TO-252-2",
    "TO-263-2_D2PAK": "Package_TO_SOT_SMD/TO-263-2",
    "TO-263-5_D2PAK": "Package_TO_SOT_SMD/TO-263-5_TabPin3",
    "SOIC-8": "Package_SO/SOIC-8_3.9x4.9mm_P1.27mm",
    "SOIC-14": "Package_SO/SOIC-14_3.9x8.7mm_P1.27mm",
    "SOIC-16": "Package_SO/SOIC-16_3.9x9.9mm_P1.27mm",
    "SOIC-16W": "Package_SO/SOIC-16W_7.5x10.3mm_P1.27mm",
    "SOIC-28W": "Package_SO/SOIC-28W_7.5x17.9mm_P1.27mm",
    "SOIC-8_5.3x5.3mm": "Package_SO/SOIC-8_5.3x5.3mm_P1.27mm",
    "SSOP-28": "Package_SO/SSOP-28_5.3x10.2mm_P0.65mm",
    "SSOP-20": "Package_SO/SSOP-20_5.3x7.2mm_P0.65mm",
    "TSSOP-8": "Package_SO/TSSOP-8_4.4x3mm_P0.65mm",
    "TSSOP-14": "Package_SO/TSSOP-14_4.4x5mm_P0.65mm",
    "TSSOP-20": "Package_SO/TSSOP-20_4.4x6.5mm_P0.65mm",
    "TSSOP-28": "Package_SO/TSSOP-28_4.4x9.7mm_P0.65mm",
    "MSOP-8": "Package_SO/MSOP-8_3x3mm_P0.65mm",
    "MSOP-10": "Package_SO/MSOP-10_3x3mm_P0.5mm",
    "QSOP-16": "Package_SO/QSOP-16_3.9x4.9mm_P0.635mm",
    "LQFP-32_7x7mm_P0.8mm": "Package_QFP/LQFP-32_7x7mm_P0.8mm",
    "TQFP-32_7x7mm_P0.8mm": "Package_QFP/TQFP-32_7x7mm_P0.8mm",
    "LQFP-48_7x7mm_P0.5mm": "Package_QFP/LQFP-48_7x7mm_P0.5mm",
    "LQFP-64_10x10mm_P0.5mm": "Package_QFP/LQFP-64_10x10mm_P0.5mm",
    "LQFP-100_14x14mm_P0.5mm": "Package_QFP/LQFP-100_14x14mm_P0.5mm",
    "LQFP-144_20x20mm_P0.5mm": "Package_QFP/LQFP-144_20x20mm_P0.5mm",
    "TQFP-44_10x10mm_P0.8mm": "Package_QFP/TQFP-44_10x10mm_P0.8mm",
    "LQFP-52_10x10mm_P0.65mm": "Package_QFP/LQFP-52_10x10mm_P0.65mm",
    "LQFP-128_14x14mm_P0.4mm": "Package_QFP/LQFP-128_14x14mm_P0.4mm",
    "QFN-16_3x3mm_P0.5mm": "Package_DFN_QFN/QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm",
    "QFN-16_4x4mm_P0.65mm": "Package_DFN_QFN/QFN-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm",
    "QFN-20_4x4mm_P0.5mm": "Package_DFN_QFN/QFN-20-1EP_4x4mm_P0.5mm_EP2.5x2.5mm",
    "QFN-24_4x4mm_P0.5mm": "Package_DFN_QFN/QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm",
    "QFN-32_5x5mm_P0.5mm": "Package_DFN_QFN/QFN-32-1EP_5x5mm_P0.5mm_EP3.45x3.45mm",
    "QFN-48_7x7mm_P0.5mm": "Package_DFN_QFN/QFN-48-1EP_7x7mm_P0.5mm_EP5.45x5.45mm",
    "QFN-56_7x7mm_P0.4mm": "Package_DFN_QFN/QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm",
    "QFN-64_9x9mm_P0.5mm": "Package_DFN_QFN/QFN-64-1EP_9x9mm_P0.5mm_EP7.15x7.15mm",
    "QFN-40_6x6mm_P0.5mm": "Package_DFN_QFN/QFN-40-1EP_6x6mm_P0.5mm_EP4.6x4.6mm",
    "DFN-8_2x2mm_P0.5mm": "Package_DFN_QFN/DFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.6mm",
    "DFN-6_2x2mm_P0.65mm": "Package_DFN_QFN/DFN-6-1EP_2x2mm_P0.65mm_EP1x1.6mm",
    "DFN-8_3x3mm_P0.65mm": "Package_DFN_QFN/DFN-8-1EP_3x3mm_P0.65mm_EP1.5x2.25mm",
    "DFN-10_3x3mm_P0.5mm": "Package_DFN_QFN/DFN-10-1EP_3x3mm_P0.5mm_EP1.65x2.38mm",
    "DFN-8_4x4mm_P0.8mm": "Package_DFN_QFN/DFN-8-1EP_4x4mm_P0.8mm_EP2.3x3.24mm",
    "SON-8_5x6mm_P1.27mm": "Package_SON/WSON-8-1EP_6x5mm_P1.27mm_EP3.4x4mm",
    "BGA-256_16x16_17x17mm_P1.0mm": "Package_BGA/BGA-256_17.0x17.0mm_Layout16x16_P1.0mm_Ball0.5mm_Pad0.4mm_NSMD",
    "BGA-324_18x18_15x15mm_P0.8mm": "Package_BGA/BGA-324_15.0x15.0mm_Layout18x18_P0.8mm_Ball0.5mm_Pad0.4mm_NSMD",
    "DIP-8": "Package_DIP/DIP-8_W7.62mm",
    "DIP-14": "Package_DIP/DIP-14_W7.62mm",
    "DIP-28": "Package_DIP/DIP-28_W7.62mm",
    "DIP-40_W15.24mm": "Package_DIP/DIP-40_W15.24mm",
    "TO-92_Inline": "Package_TO_SOT_THT/TO-92_Inline",
    "TO-92_Inline_Wide": "Package_TO_SOT_THT/TO-92_Inline_Wide",
    "TO-220-3_Vertical": "Package_TO_SOT_THT/TO-220-3_Vertical",
    "TO-220-2_Vertical": "Package_TO_SOT_THT/TO-220-2_Vertical",
    "CP_Radial_D5mm_P2.00mm": "Capacitor_THT/CP_Radial_D5.0mm_P2.00mm",
    "CP_Radial_D6.3mm_P2.50mm": "Capacitor_THT/CP_Radial_D6.3mm_P2.50mm",
    "CP_Radial_D10mm_P5.00mm": "Capacitor_THT/CP_Radial_D10.0mm_P5.00mm",
    "CP_Radial_D18mm_P7.50mm": "Capacitor_THT/CP_Radial_D18.0mm_P7.50mm",
    "CP_Elec_4x5.4mm": "Capacitor_SMD/CP_Elec_4x5.4",
    "CP_Elec_5x5.4mm": "Capacitor_SMD/CP_Elec_5x5.4",
    "CP_Elec_6.3x7.7mm": "Capacitor_SMD/CP_Elec_6.3x7.7",
    "CP_Elec_8x10.2mm": "Capacitor_SMD/CP_Elec_8x10",
    "CP_Elec_10x10.2mm": "Capacitor_SMD/CP_Elec_10x10",
    "R_Axial_0204_P7.62mm": "Resistor_THT/R_Axial_DIN0204_L3.6mm_D1.6mm_P7.62mm_Horizontal",
    "R_Axial_0207_P10.16mm": "Resistor_THT/R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
    "R_Axial_0414_P15.24mm": "Resistor_THT/R_Axial_DIN0414_L11.9mm_D4.5mm_P15.24mm_Horizontal",
    "D_DO-35_P7.62mm": "Diode_THT/D_DO-35_SOD27_P7.62mm_Horizontal",
    "D_DO-41_P10.16mm": "Diode_THT/D_DO-41_SOD81_P10.16mm_Horizontal",
    "D_DO-201AD_P15.24mm": "Diode_THT/D_DO-201AD_P15.24mm_Horizontal",
    "C_Disc_D5.0mm_P5.00mm": "Capacitor_THT/C_Disc_D5.0mm_W2.5mm_P5.00mm",
    "C_Disc_D5.0mm_P2.50mm": "Capacitor_THT/C_Disc_D5.0mm_W2.5mm_P2.50mm",
    "Crystal_HC-49U_Vertical": "Crystal/Crystal_HC49-U_Vertical",
    "Crystal_SMD_3225-4Pin": "Crystal/Crystal_SMD_3225-4Pin_3.2x2.5mm",
    "Crystal_SMD_2520-4Pin": "Crystal/Crystal_SMD_2520-4Pin_2.5x2.0mm",
    "Crystal_SMD_2016-4Pin": "Crystal/Crystal_SMD_2016-4Pin_2.0x1.6mm",
    "Crystal_SMD_5032-4Pin": "Crystal/Crystal_SMD_5032-4Pin_5.0x3.2mm",
    "Crystal_SMD_5032-2Pin": "Crystal/Crystal_SMD_5032-2Pin_5.0x3.2mm",
    "Crystal_SMD_3215-2Pin": "Crystal/Crystal_SMD_3215-2Pin_3.2x1.5mm",
    "PinHeader_1x02_2.54mm": "Connector_PinHeader_2.54mm/PinHeader_1x02_P2.54mm_Vertical",
    "PinHeader_2x05_2.54mm": "Connector_PinHeader_2.54mm/PinHeader_2x05_P2.54mm_Vertical",
    "PinHeader_1x04_2.00mm": "Connector_PinHeader_2.00mm/PinHeader_1x04_P2.00mm_Vertical",
    "PinHeader_1x04_1.27mm": "Connector_PinHeader_1.27mm/PinHeader_1x04_P1.27mm_Vertical",
    "PinSocket_1x04_2.54mm": "Connector_PinSocket_2.54mm/PinSocket_1x04_P2.54mm_Vertical",
    "TerminalBlock_1x02_P5.08mm": "TerminalBlock_Phoenix/TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
    "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical": "Connector_JST/JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical",
    "JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical": "Connector_JST/JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical",
    "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical": "Connector_JST/JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
    "JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical": "Connector_JST/JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "USB_C_Receptacle_16Pin": "Connector_USB/USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "BarrelJack_2.1x5.5mm_Horizontal": "Connector_BarrelJack/BarrelJack_Horizontal",
    "SW_Push_6x6mm": "Button_Switch_THT/SW_PUSH_6mm",
    "SW_Slide_SPDT_P2.00mm": "Button_Switch_THT/SW_Slide_SPDT_Straight_CK_OS102011MS2Q",
    "Potentiometer_Trimmer_3296W": "Potentiometer_THT/Potentiometer_Bourns_3296W_Vertical",
    "Relay_SPDT_SRD": "Relay_THT/Relay_SPDT_SANYOU_SRD_Series_Form_C",
    "BatteryHolder_CR2032_SMD": "Battery/BatteryHolder_Keystone_3034_1x20mm",
    "ESP32-WROOM-32E": "RF_Module/ESP32-WROOM-32E",
    "LED_THT_5mm": "LED_THT/LED_D5.0mm",
    "LED_THT_3mm": "LED_THT/LED_D3.0mm",
    "MountingHole_M3_3.2mm": "MountingHole/MountingHole_3.2mm_M3",
    "MountingHole_M3_3.2mm_Pad": "MountingHole/MountingHole_3.2mm_M3_Pad",
    "Fiducial_1.0mm_Mask2.0mm": "Fiducial/Fiducial_1mm_Mask2mm",
    "TestPoint_D1.5mm": "TestPoint/TestPoint_Pad_D1.5mm",
}
for _prefix, _folder in CHIP_FOLDERS.items():
    for _code, _metric in METRIC.items():
        LANDS["%s_%s" % (_prefix, _code)] = "%s/%s_%s_%sMetric" % (_folder, _prefix, _code, _metric)

# our symbol: KiCad's symbols with the same pins
PINS = {
    "OpAmp_Dual": ["Amplifier_Operational:LM358", "Amplifier_Operational:TL072", "Amplifier_Operational:NE5532", "Amplifier_Operational:MCP6002-xP"],
    "OpAmp_Quad": ["Amplifier_Operational:LM324", "Amplifier_Operational:TL074"],
    "OpAmp_Single_741": ["Amplifier_Operational:LM741"],
    "OpAmp_Single_SOT-23-5": ["Amplifier_Operational:MCP6001-OT"],
    "Comparator_Dual_OC": ["Comparator:LM393"],
    "Comparator_Quad_OC": ["Comparator:LM339"],
    "74x00": ["74xx:74HC00"],
    "74x02": ["74xx:74HC02"],
    "74x04": ["74xx:74HC04"],
    "74x08": ["74xx:74LS08"],
    "74x14": ["74xx:74HC14"],
    "74x32": ["74xx:74LS32"],
    "74x86": ["74xx:74HC86"],
    "74x125": ["74xx:74AHCT125"],
    "74x74": ["74xx:74HC74"],
    "74x138": ["74xx:74HC138"],
    "74x165": ["74xx:74HC165"],
    "74x245": ["74xx:74HC245"],
    "74x595": ["74xx:74HC595"],
    "ULN2003": ["Transistor_Array:ULN2003A"],
    "NE555": ["Timer:NE555P"],
    "Regulator_IN_GND_OUT": ["Regulator_Linear:LM7805_TO220", "Regulator_Linear:LM7809_TO220", "Regulator_Linear:LM7812_TO220"],
    "Regulator_GND_IN_OUT": ["Regulator_Linear:LM7905_TO220", "Regulator_Linear:LM7912_TO220"],
    "Regulator_GND_OUT_IN": ["Regulator_Linear:AMS1117-3.3"],
    "Regulator_ADJ_OUT_IN": ["Regulator_Linear:LM317_TO-220", "Regulator_Linear:LM317_SOT-223", "Regulator_Linear:AMS1117"],
    "Regulator_AP2112K": ["Regulator_Linear:AP2112K-3.3"],
    "LM2596-Fixed": ["Regulator_Switching:LM2596S-5"],
    "MCP73831": ["Battery_Management:MCP73831-2-OT"],
    "TP4056": ["Battery_Management:TP4056-42-ESOP8"],
    "TL431": ["Reference_Voltage:TL431LP"],
    "Sensor_VS_OUT_GND": ["Sensor_Temperature:LM35-LP"],
    "DS18B20": ["Sensor_Temperature:DS18B20"],
    "24LC256": ["Memory_EEPROM:24LC256"],
    "W25Q": ["Memory_Flash:W25Q128JVS"],
    "DS1307": ["Timer_RTC:DS1307N+"],
    "PCF8574": ["Interface_Expansion:PCF8574P"],
    "MCP3008": ["Analog_ADC:MCP3008"],
    "CH340G": ["Interface_USB:CH340G"],
    "CH340C": ["Interface_USB:CH340C"],
    "FT232RL": ["Interface_USB:FT232RL"],
    "MAX232": ["Interface_UART:MAX232"],
    "L293D": ["Driver_Motor:L293D"],
    "USBLC6-2": ["Power_Protection:USBLC6-2SC6"],
    "Optocoupler_PC817": ["Isolator:PC817"],
    "ATtiny85": ["MCU_Microchip_ATtiny:ATtiny85-20P"],
    "ATmega328P-DIP": ["MCU_Microchip_ATmega:ATmega328P-P"],
    "ATmega328P-TQFP": ["MCU_Microchip_ATmega:ATmega328P-A"],
    "STM32F103C8T": ["MCU_ST_STM32F1:STM32F103C8Tx"],
    "RP2040": ["MCU_RaspberryPi:RP2040"],
    "ESP32-WROOM-32E": ["RF_Module:ESP32-WROOM-32E"],
    "USB_C_Receptacle_16P": ["Connector:USB_C_Receptacle_USB2.0_16P"],
    "Relay_SPDT": ["Relay:SANYOU_SRD_Form_C"],
    "Barrel_Jack_Switch": ["Connector:Barrel_Jack_Switch"],
    "Q_NPN_EBC": ["Transistor_BJT:2N3904", "Transistor_BJT:PN2222A"],
    "Q_PNP_EBC": ["Transistor_BJT:2N3906"],
    "Q_NPN_CBE": ["Transistor_BJT:BC547"],
    "Q_PNP_CBE": ["Transistor_BJT:BC557"],
    "Q_NPN_BEC": ["Transistor_BJT:MMBT3904", "Transistor_BJT:MMBT2222A", "Transistor_BJT:BC847"],
    "Q_PNP_BEC": ["Transistor_BJT:MMBT3906", "Transistor_BJT:BC857"],
    "Q_NMOS_GSD": ["Transistor_FET:2N7002", "Transistor_FET:BSS138", "Transistor_FET:AO3400A"],
    "Q_PMOS_GSD": ["Transistor_FET:AO3401A"],
    "Q_NMOS_SGD": ["Transistor_FET:2N7000"],
    "Q_NMOS_DGS": ["Transistor_FET:BS170"],
    "Q_NMOS_GDS": ["Transistor_FET:IRF540N", "Transistor_FET:IRLZ44N"],
    "Q_PMOS_GDS": ["Transistor_FET:IRF9540N"],
}
# names KiCad has for the same thing
SAME = [("VI", "IN"), ("VIN", "IN"), ("VO", "OUT"), ("VOUT", "OUT"), ("GND", "VSS"), ("VDD", "3V3"), ("USBDP", "USBD+"), ("USBDM", "USBD-"), ("DSR", "DCR"), ("RST", "RESET"), ("CE", "OE"), ("A->B", "DIR"), ("SWDIO", "SWD"), ("1PRE", "S"), ("2PRE", "S"), ("HOLDIO3", "HOLDRESETIO3"),
        ("E1", "E0"), ("E2", "E1"), ("E3", "E2"), ("EN12", "12EN"), ("EN34", "34EN")]  # (74x138: KiCad counts the enables from 0)


def folder():
    return kicad_run.where() / "usr/share/kicad"


# ------------------------------------------------------------------------------------------------ lands
def _theirs(name):
    library, _slash, one = name.partition("/")
    path = folder() / "footprints" / (library + ".pretty") / (one + ".kicad_mod")
    return mod.read(path.read_text(encoding="utf-8")) if path.exists() else None


def _lands(footprint):
    """[(number, x, y, width, height, drill)] in mm of the copper pads."""
    out = []
    for pad in footprint.pads:
        if pad.kind == "npth" or not any(layer.endswith(".Cu") for layer in pad.layers):
            continue
        wide, high = (pad.height, pad.width) if round(pad.angle) % 180 else (pad.width, pad.height)
        out.append((pad.number, *(value / 1e6 for value in (pad.x, pad.y, wide, high, pad.drill))))
    return out


def _middle(lands):
    return tuple((min(one[k] for one in lands) + max(one[k] for one in lands)) / 2 for k in (1, 2))


def _turned(lands, times):
    for _k in range(times):
        lands = [(n, y, -x, high, wide, drill) for n, x, y, wide, high, drill in lands]
    return lands


def compare(ours, theirs):
    """(pads we do not have, distance of centres, difference of size, of drill, text of the worst size)."""
    best = None
    x0, y0 = _middle(ours)
    for times in range(4):
        turned = _turned(theirs, times)
        x1, y1 = _middle(turned)
        missing, place, size, drill, text = 0, 0.0, 0.0, 0.0, ""
        for n, x, y, wide, high, hole in turned:
            found = [(math.hypot(one[1] - x0 - x + x1, one[2] - y0 - y + y1), one) for one in ours if one[0] == n]
            if not found:
                missing += 1
                continue
            far, one = min(found)
            off = max(abs(one[3] - wide), abs(one[4] - high))
            place, drill = max(place, far), max(drill, abs(one[5] - hole))
            if off > size:
                size, text = off, "pad %s: ours %.2f x %.2f, KiCad's %.2f x %.2f" % (n, one[3], one[4], wide, high)
        if best is None or (missing, place) < best[:2]:
            best = (missing, place, size, drill, text)
    return best


def lands():
    near, far, unknown = [], [], []
    for name, other in LANDS.items():
        if name not in packages.NAMED:
            continue
        theirs = _theirs(other)
        if theirs is None:
            unknown.append(other)
            continue
        ours, theirs = _lands(parts.footprint(name)), _lands(theirs)
        if not ours or not theirs:
            near.append(name)
            continue
        missing, place, size, drill, text = compare(ours, theirs)
        if missing or place > NEAR or size > NEAR or drill > 0.101 or len(ours) != len(theirs):
            far.append(name)
            print("%-38s centre %.2f  size %.2f  drill %.2f  pads %d / %d  %s" % (name, place, size, drill, len(ours), len(theirs), text))
        else:
            near.append(name)
    print("%d footprints compared: %d within %.2f mm, %d not; not in KiCad: %s" % (len(near) + len(far), len(near), NEAR, len(far), ", ".join(unknown) or "none"))
    return 0


# ------------------------------------------------------------------------------------------------ pins
def _pins(symbol):
    out = {}
    for pin in symbol.pins:
        for number in re.sub(r"[\[\]]", "", pin.number).split(","):  # (KiCad's "[1,15,38]": one pin for several pads)
            out[number] = (re.sub(r"[^A-Z0-9+\->]", "", re.sub(r"_\{(.*?)\}", r"\1", pin.name).upper()), pin.unit)
    return out


def _named_alike(ours, theirs):
    if ours in theirs or theirs in ours:  # ("" too: a pin without a name)
        return True
    if (ours, theirs) in SAME or (theirs, ours) in SAME:
        return True
    return bool(re.fullmatch(r"\dB|\dC", ours)) and theirs == {"B": "I", "C": "O"}[ours[1]] + ours[0]  # (ULN2003: "1B" / "I1")


def pins():
    bad, count = 0, 0
    read = {}
    for name, others in PINS.items():
        ours = parts.symbol(name)
        for other in others:
            library, _colon, one = other.partition(":")
            if library not in read:
                read[library] = sym.read((folder() / "symbols" / (library + ".kicad_sym")).read_text(encoding="utf-8"), library)
            symbols = read[library].symbols
            theirs = next((symbol for symbol in symbols if symbol.name == one), None)
            if theirs is None:
                print("KiCad has no %s" % other)
                bad += 1
                continue
            a, b = _pins(ours), _pins(sym.resolved(symbols, theirs))
            units = {}
            wrong = []
            for number in sorted(set(a) | set(b), key=lambda text: (len(text), text)):
                mine, other_pin = a.get(number), b.get(number)
                if mine is None or other_pin is None:
                    kind = (mine or other_pin)[0]
                    if kind not in ("NC", "NULL", ""):
                        wrong.append("%s: %s / %s" % (number, mine and mine[0], other_pin and other_pin[0]))
                    continue
                if not _named_alike(mine[0], other_pin[0]):
                    wrong.append("%s: %s / %s" % (number, mine[0], other_pin[0]))
                if ours.units > 1 and units.setdefault(mine[1], other_pin[1]) != other_pin[1]:
                    wrong.append("%s: unit" % number)
            count += len(a)
            bad += bool(wrong)
            print("%-28s %-48s %2d pins  %s" % (name, other, len(a), "; ".join(wrong) or "the same"))
    print("%d pins compared, %d symbols with a difference" % (count, bad))
    return 1 if bad else 0


# ------------------------------------------------------------------------------------------------ KiCad reads what we write
def opens():
    library = parts.library()
    with tempfile.TemporaryDirectory(prefix="fission180-parts-") as place:
        place = Path(place)
        pretty = place / "Fission180.pretty"
        pretty.mkdir()
        for footprint in library.footprints:
            (pretty / (footprint.name.replace("/", "_") + ".kicad_mod")).write_text(mod.write(footprint), encoding="utf-8")
        (place / "Fission180.kicad_sym").write_text(sym.write(library), encoding="utf-8")
        bad = 0
        for path in (pretty, place / "Fission180.kicad_sym"):
            said = kicad_run.opens(path)
            bad += bool(said)
            print("%s: %s" % (path.name, said or "KiCad opens it"))
        made = kicad_run.run(10, ["fp", "export", "svg", "-o", "OUT", pretty])
        print("footprints written %d, drawn by KiCad %d; symbols %d" % (len(library.footprints), sum(name.endswith(".svg") for name in made.files), len(library.symbols)))
    return 1 if bad else 0


def _box(footprint):
    """(left, low, right, high) of the courtyard, else of the pads and everything drawn."""
    yard = [one for one in footprint.graphics if one.layer.endswith("CrtYd") and one.points]
    xs, ys = [], []
    for one in yard or [one for one in footprint.graphics if one.points]:
        reach = round(math.dist(*one.points[:2])) if one.kind == "circle" else 0
        around = one.points[:1] if one.kind == "circle" else one.points
        xs += [point[0] + side * reach for point in around for side in (-1, 1)]
        ys += [point[1] + side * reach for point in around for side in (-1, 1)]
    for pad in footprint.pads:
        reach = max(pad.width, pad.height) // 2
        xs += [pad.x - reach, pad.x + reach]
        ys += [pad.y - reach, pad.y + reach]
    return min(xs), min(ys), max(xs), max(ys)


JOINED = {"GND": ("A1", "B12", "A12", "B1"), "VBUS": ("A4", "B9", "A9", "B4")}  # USB-C: two contacts on one land, always one net


def one_of_each(gap=3_000_000, across=400_000_000):
    """A Design whose board has every footprint of the library once, in rows."""
    design = model.Design()
    x, y, row, right = gap, gap, 0, 0
    for k, footprint in enumerate(parts.library().footprints):
        left, low, wide, high = _box(footprint)
        if x + wide - left > across:
            x, y, row = gap, y + row + gap, 0
        joined = {pad: net for net, pads in JOINED.items() for pad in pads} if footprint.name.startswith("USB_C") else None
        board_ops.place_footprint(design, footprint, x - left, y - low, reference="X%d" % (k + 1), value=footprint.name, nets=joined)
        x += wide - left + gap
        right, row = max(right, x), max(row, high - low)
    design.board.graphics.append(model.Graphic(kind="rect", points=[(0, 0), (right, y + row + gap)], width=100_000, layer="Edge.Cuts"))
    return design


def board(keep=""):
    design = one_of_each()
    with tempfile.TemporaryDirectory(prefix="fission180-parts-") as place:
        path = Path(keep or place) / "one_of_each.kicad_pcb"
        path.write_text(pcb.write(design.board), encoding="utf-8")
        found = [one for one in kicad_run.drc(path, libraries=False)["findings"] if one["type"] != "lib_footprint_issues"]
    names = {"X%d" % (k + 1): footprint.name for k, footprint in enumerate(parts.library().footprints)}
    kinds = {}
    for one in found:
        about = " ".join(item["text"] for item in one["items"])
        whose = {names[text] for text in re.findall(r"\bX\d+\b", about) if text in names}
        kinds.setdefault((one["type"], one["severity"]), []).append((", ".join(sorted(whose)), one["text"]))
    print("%d footprints on one board; KiCad's DRC: %d findings" % (len(design.board.footprints), len(found)))
    for (kind, severity), places in sorted(kinds.items()):
        print("  %s (%s): %d" % (kind, severity, len(places)))
        for whose, text in sorted(set(places))[:25]:
            print("      %s: %s" % (whose, text))
    return 1 if found else 0


# ------------------------------------------------------------------------------------------------ SPICE
_RUNNER = """import ctypes, glob
ngspice = ctypes.CDLL("libngspice.so.0")
text = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
end = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
said = text(lambda line, _number, _data: print(line.decode()) or 0)
over = end(lambda *_all: 0)
ngspice.ngSpice_Init(said, None, over, None, None, None, None)
for path in sorted(glob.glob("/mnt/in/*.cir")):
    print("## " + path.rpartition("/")[2][:-4], flush=True)
    ngspice.ngSpice_Command(("source " + path).encode())
"""


def _deck(spice):
    """A small circuit around one card, and what of it is asked: [(what, vector, least, most)]."""
    name, card = spice["model"], spice["card"]
    sign = "-" if re.search(r" (PNP|PMOS)\(", card) else ""
    pair = (lambda a: "%s 0" % a) if sign else (lambda a: "0 %s" % a)
    if spice["device"] == "D":
        lines = ["I1 0 a 10m", "D1 a 0 " + name]
        ask = [("forward voltage at 10 mA", "v(a)", 0.2, 3.3)]
    elif spice["device"] == "Q":
        lines = ["VC c 0 %s5" % sign, "IB %s 100u" % pair("b"), "Q1 c b 0 " + name, "IC2 %s 10m" % pair("d"), "IB2 %s 1m" % pair("e"), "Q2 d e 0 " + name]
        ask = [("gain at 0.1 mA into the base", "abs(i(vc))/100u", 40, 500), ("saturation at 10 mA", "abs(v(d))", 0.01, 0.2)]
    elif spice["device"] == "M":
        lines = ["VD d 0 %s0.1" % sign, "VG g 0 %s10" % sign, "M1 d g 0 0 " + name, "VT t 0 %s0.5" % sign, "VX x 0 %s5" % sign, "M2 x t 0 0 " + name]
        ask = [("on resistance at 10 V", "0.1/abs(i(vd))", 0.005, 5), ("current at 0.5 V on the gate", "abs(i(vx))", 0, 1e-6)]
    else:
        ports = spice["pins"]
        plus, minus, out, high, low = {5: "34152", 14: ("3", "2", "1", "4", "11"), 11: ("3", "2", "1", "4", "11")}.get(int(ports[-1]), ("3", "2", "6", "7", "4") if len(ports) == 5 else "32184")
        nodes = [{plus: "in", minus: "out", out: "out", high: "vp", low: "vn"}.get(one, "n" + one) for one in ports]
        lines = ["VP vp 0 5", "VN vn 0 -5", "VI in 0 dc 2 ac 1", "X1 %s %s" % (" ".join(nodes), name)] + ["R%s %s 0 1Meg" % (one, one) for one in nodes if one[0] == "n" and one[1:].isdigit()]
        ask = [("follower at 2 V", "v(out)", 1.99, 2.01), ("supply current", "abs(i(vp))", 5e-5, 1e-2)]
    deck = [".title " + name, card] + lines + [".control", "op"]
    deck += ["let ask%d = %s\nprint ask%d" % (k, one[1], k) for k, one in enumerate(ask)] + [".endc", ".end", ""]
    return "\n".join(deck), ask


def spice():
    cards = {one.spice["model"]: one.spice for one in parts.library().parts if one.spice.get("card")}
    bad = 0
    with tempfile.TemporaryDirectory(prefix="fission180-spice-") as place:
        asked = {}
        for name, card in cards.items():
            deck, asked[name] = _deck(card)
            (Path(place) / (name + ".cir")).write_text(deck, encoding="utf-8")
        (Path(place) / "run.py").write_text(_RUNNER, encoding="utf-8")
        said = kicad_run.run(10, [Path(place) / "run.py"], root=place, program="python3").text
    for block in said.split("## ")[1:]:
        name = block.split()[0]
        got = dict(re.findall(r"ask(\d) = (\S+)", block))
        for k, (what, _vector, least, most) in enumerate(asked[name]):
            value = float(got.get(str(k), "nan"))
            fine = least <= value <= most
            bad += not fine
            print("%-24s %-32s %.4g%s" % (name, what, value, "" if fine else "   <- not between %g and %g" % (least, most)))
    print("%d cards, %d numbers out of their range" % (len(cards), bad))
    return 1 if bad or said.count("## ") != len(cards) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("lands", "pins", "opens", "spice", "board"))
    parser.add_argument("--keep", default="", help="board: write the .kicad_pcb file into this folder")
    given = parser.parse_args()
    if given.what == "board":
        return board(given.keep)
    return {"lands": lands, "pins": pins, "opens": opens, "spice": spice}[given.what]()


if __name__ == "__main__":
    sys.exit(main())
