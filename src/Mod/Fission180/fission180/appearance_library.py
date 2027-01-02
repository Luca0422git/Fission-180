# SPDX-License-Identifier: LGPL-2.1-or-later
"""The appearance library: the looks MODIFY > Appearance offers, by category. Pure data (no
FreeCAD, no Qt), unit tested (test_appearance_library.py).

A row: (key, name, category, (r, g, b) 0..1, shininess 0..1, transparency 0..1, extras).
`extras` (a dict, or None) may hold:
  texture   the name of a pattern of appearance_textures.py drawn over the colour
  emissive  0..1: how much the look glows in its own colour (LEDs, displays)
Names are generic material names. The keys are stored in designs: never rename one (a new
name gets a new key; the 28 looks of beta 3 keep their keys and names).
"""

import re

from .find_words import fits
from .i18n import Text, language, tr

CATEGORIES = [
    tr("Metal"),
    tr("Plastic"),
    tr("Wood"),
    tr("Paint"),
    tr("Glass"),
    tr("Leather and Cloth"),
    tr("Rubber"),
    tr("Ceramic"),
    tr("Carbon Fibre"),
    tr("Stone"),
    tr("Emissive"),
    tr("Other"),
]


_GROUPS = {name: name for name in CATEGORIES}  # (a row says "Metal"; the look gets the one with its translation)


def _t(name):
    return {"texture": name}


ROWS = [
    # -- Metal -----------------------------------------------------------------------------------
    ("steel_satin", tr("Steel, satin"), "Metal", (0.62, 0.63, 0.65), 0.45, 0.0, None),
    ("steel_polished", tr("Steel, polished"), "Metal", (0.76, 0.77, 0.79), 0.9, 0.0, None),
    ("steel_brushed", tr("Steel, brushed"), "Metal", (0.64, 0.65, 0.67), 0.6, 0.0, _t("brushed")),
    ("steel_blued", tr("Steel, blued"), "Metal", (0.17, 0.20, 0.27), 0.6, 0.0, None),
    ("steel_black_oxide", tr("Steel, black oxide"), "Metal", (0.11, 0.11, 0.12), 0.3, 0.0, None),
    ("steel_galvanized", tr("Steel, galvanized"), "Metal", (0.66, 0.68, 0.70), 0.4, 0.0, _t("stone")),
    ("steel_rusty", tr("Steel, rusty"), "Metal", (0.48, 0.27, 0.16), 0.08, 0.0, _t("stone")),
    ("stainless", tr("Stainless steel, brushed"), "Metal", (0.70, 0.71, 0.72), 0.6, 0.0, _t("brushed")),
    (
        "stainless_brushed_long",
        tr("Stainless steel, brushed long"),
        "Metal",
        (0.71, 0.72, 0.73),
        0.6,
        0.0,
        _t("brushed_long"),
    ),
    ("stainless_satin", tr("Stainless steel, satin"), "Metal", (0.72, 0.73, 0.74), 0.5, 0.0, None),
    (
        "stainless_polished",
        tr("Stainless steel, polished"),
        "Metal",
        (0.80, 0.81, 0.82),
        0.95,
        0.0,
        None,
    ),
    (
        "stainless_mesh_large",
        tr("Stainless steel mesh, square large"),
        "Metal",
        (0.72, 0.73, 0.74),
        0.6,
        0.0,
        _t("mesh"),
    ),
    (
        "stainless_mesh_small",
        tr("Stainless steel mesh, square small"),
        "Metal",
        (0.72, 0.73, 0.74),
        0.6,
        0.0,
        _t("mesh_small"),
    ),
    ("aluminium_satin", tr("Aluminium, satin"), "Metal", (0.80, 0.81, 0.83), 0.5, 0.0, None),
    ("aluminium_polished", tr("Aluminium, polished"), "Metal", (0.86, 0.87, 0.88), 0.9, 0.0, None),
    (
        "aluminium_brushed",
        tr("Aluminium, brushed"),
        "Metal",
        (0.79, 0.80, 0.82),
        0.6,
        0.0,
        _t("brushed"),
    ),
    ("aluminium_cast", tr("Aluminium, cast"), "Metal", (0.66, 0.67, 0.68), 0.2, 0.0, _t("speckle")),
    ("aluminium_black", tr("Aluminium, anodized black"), "Metal", (0.13, 0.13, 0.14), 0.5, 0.0, None),
    ("aluminium_blue", tr("Aluminium, anodized blue"), "Metal", (0.16, 0.32, 0.62), 0.5, 0.0, None),
    ("aluminium_red", tr("Aluminium, anodized red"), "Metal", (0.70, 0.10, 0.12), 0.5, 0.0, None),
    ("aluminium_green", tr("Aluminium, anodized green"), "Metal", (0.12, 0.48, 0.24), 0.5, 0.0, None),
    ("aluminium_gold", tr("Aluminium, anodized gold"), "Metal", (0.80, 0.62, 0.22), 0.5, 0.0, None),
    (
        "aluminium_orange",
        tr("Aluminium, anodized orange"),
        "Metal",
        (0.85, 0.42, 0.10),
        0.5,
        0.0,
        None,
    ),
    (
        "aluminium_purple",
        tr("Aluminium, anodized purple"),
        "Metal",
        (0.42, 0.20, 0.58),
        0.5,
        0.0,
        None,
    ),
    (
        "aluminium_clear",
        tr("Aluminium, anodized clear"),
        "Metal",
        (0.74, 0.75, 0.77),
        0.45,
        0.0,
        None,
    ),
    ("titanium", tr("Titanium"), "Metal", (0.55, 0.55, 0.57), 0.45, 0.0, None),
    ("titanium_polished", tr("Titanium, polished"), "Metal", (0.66, 0.66, 0.68), 0.9, 0.0, None),
    ("cast_iron", tr("Iron, cast"), "Metal", (0.30, 0.30, 0.31), 0.2, 0.0, None),
    ("iron_wrought", tr("Iron, wrought"), "Metal", (0.20, 0.20, 0.21), 0.25, 0.0, _t("speckle")),
    ("brass", tr("Brass"), "Metal", (0.78, 0.62, 0.30), 0.7, 0.0, None),
    ("brass_polished", tr("Brass, polished"), "Metal", (0.86, 0.70, 0.34), 0.95, 0.0, None),
    ("brass_satin", tr("Brass, satin"), "Metal", (0.76, 0.61, 0.32), 0.45, 0.0, None),
    ("brass_brushed", tr("Brass, brushed"), "Metal", (0.77, 0.62, 0.31), 0.6, 0.0, _t("brushed")),
    ("bronze", tr("Bronze"), "Metal", (0.62, 0.42, 0.22), 0.6, 0.0, None),
    ("bronze_aged", tr("Bronze, aged"), "Metal", (0.36, 0.30, 0.20), 0.25, 0.0, _t("stone")),
    ("copper", tr("Copper", about="the metal"), "Metal", (0.80, 0.47, 0.33), 0.7, 0.0, None),
    ("copper_polished", tr("Copper, polished"), "Metal", (0.88, 0.52, 0.36), 0.95, 0.0, None),
    ("copper_patina", tr("Copper, patina"), "Metal", (0.36, 0.62, 0.54), 0.15, 0.0, _t("stone")),
    ("gold", tr("Gold"), "Metal", (0.92, 0.72, 0.24), 0.75, 0.0, None),
    ("gold_polished", tr("Gold, polished"), "Metal", (0.98, 0.78, 0.26), 0.98, 0.0, None),
    ("gold_rose", tr("Gold, rose"), "Metal", (0.86, 0.60, 0.50), 0.8, 0.0, None),
    ("silver", tr("Silver"), "Metal", (0.84, 0.84, 0.85), 0.85, 0.0, None),
    ("nickel", tr("Nickel"), "Metal", (0.72, 0.70, 0.66), 0.8, 0.0, None),
    ("zinc", tr("Zinc"), "Metal", (0.62, 0.64, 0.67), 0.35, 0.0, None),
    ("lead", tr("Lead", about="the metal"), "Metal", (0.36, 0.37, 0.40), 0.2, 0.0, None),
    ("magnesium", tr("Magnesium"), "Metal", (0.70, 0.71, 0.70), 0.4, 0.0, None),
    ("tungsten", tr("Tungsten"), "Metal", (0.42, 0.42, 0.44), 0.55, 0.0, None),
    ("chrome", tr("Chrome"), "Metal", (0.86, 0.87, 0.89), 1.0, 0.0, None),
    ("chrome_black", tr("Chrome, black"), "Metal", (0.10, 0.10, 0.11), 1.0, 0.0, None),
    ("metal_knurled", tr("Metal, knurled"), "Metal", (0.66, 0.67, 0.69), 0.6, 0.0, _t("knurl")),
    (
        "metal_diamond_plate",
        tr("Metal, tread plate"),
        "Metal",
        (0.70, 0.71, 0.73),
        0.6,
        0.0,
        _t("knurl"),
    ),
    # -- Plastic ---------------------------------------------------------------------------------
    ("plastic_black", tr("Glossy plastic, black"), "Plastic", (0.06, 0.06, 0.06), 0.8, 0.0, None),
    ("plastic_white", tr("Glossy plastic, white"), "Plastic", (0.93, 0.93, 0.92), 0.8, 0.0, None),
    ("plastic_grey", tr("Glossy plastic, grey"), "Plastic", (0.47, 0.48, 0.50), 0.8, 0.0, None),
    ("plastic_red", tr("Glossy plastic, red"), "Plastic", (0.80, 0.08, 0.08), 0.8, 0.0, None),
    ("plastic_orange", tr("Glossy plastic, orange"), "Plastic", (0.95, 0.45, 0.05), 0.8, 0.0, None),
    ("plastic_yellow", tr("Glossy plastic, yellow"), "Plastic", (0.95, 0.80, 0.10), 0.8, 0.0, None),
    ("plastic_green", tr("Glossy plastic, green"), "Plastic", (0.10, 0.55, 0.20), 0.8, 0.0, None),
    ("plastic_blue", tr("Glossy plastic, blue"), "Plastic", (0.10, 0.28, 0.80), 0.8, 0.0, None),
    ("plastic_purple", tr("Glossy plastic, purple"), "Plastic", (0.45, 0.18, 0.65), 0.8, 0.0, None),
    ("plastic_pink", tr("Glossy plastic, pink"), "Plastic", (0.95, 0.45, 0.68), 0.8, 0.0, None),
    ("plastic_brown", tr("Glossy plastic, brown"), "Plastic", (0.40, 0.24, 0.13), 0.8, 0.0, None),
    ("plastic_matte_black", tr("Matte plastic, black"), "Plastic", (0.09, 0.09, 0.09), 0.1, 0.0, None),
    ("plastic_matte_white", tr("Matte plastic, white"), "Plastic", (0.88, 0.88, 0.86), 0.1, 0.0, None),
    ("plastic_matte_grey", tr("Matte plastic, grey"), "Plastic", (0.45, 0.46, 0.47), 0.1, 0.0, None),
    ("plastic_matte_red", tr("Matte plastic, red"), "Plastic", (0.72, 0.12, 0.10), 0.1, 0.0, None),
    (
        "plastic_matte_orange",
        tr("Matte plastic, orange"),
        "Plastic",
        (0.88, 0.44, 0.10),
        0.1,
        0.0,
        None,
    ),
    (
        "plastic_matte_yellow",
        tr("Matte plastic, yellow"),
        "Plastic",
        (0.90, 0.76, 0.16),
        0.1,
        0.0,
        None,
    ),
    ("plastic_matte_green", tr("Matte plastic, green"), "Plastic", (0.14, 0.48, 0.22), 0.1, 0.0, None),
    ("plastic_matte_blue", tr("Matte plastic, blue"), "Plastic", (0.12, 0.28, 0.68), 0.1, 0.0, None),
    ("abs_white", tr("ABS, white"), "Plastic", (0.90, 0.90, 0.88), 0.35, 0.0, None),
    ("abs_black", tr("ABS, black"), "Plastic", (0.08, 0.08, 0.08), 0.35, 0.0, None),
    ("abs_grey", tr("ABS, grey"), "Plastic", (0.50, 0.51, 0.52), 0.35, 0.0, None),
    ("abs_red", tr("ABS, red"), "Plastic", (0.76, 0.10, 0.10), 0.35, 0.0, None),
    ("abs_blue", tr("ABS, blue"), "Plastic", (0.10, 0.26, 0.72), 0.35, 0.0, None),
    ("abs_green", tr("ABS, green"), "Plastic", (0.12, 0.50, 0.22), 0.35, 0.0, None),
    ("abs_yellow", tr("ABS, yellow"), "Plastic", (0.92, 0.78, 0.12), 0.35, 0.0, None),
    (
        "abs_textured",
        tr("ABS, textured black"),
        "Plastic",
        (0.10, 0.10, 0.10),
        0.15,
        0.0,
        _t("speckle"),
    ),
    ("pla_white", tr("PLA, white"), "Plastic", (0.92, 0.92, 0.90), 0.3, 0.0, None),
    ("pla_grey", tr("PLA, grey"), "Plastic", (0.52, 0.53, 0.55), 0.3, 0.0, None),
    ("nylon_natural", tr("Nylon, natural"), "Plastic", (0.86, 0.84, 0.76), 0.2, 0.0, None),
    ("nylon_black", tr("Nylon, black"), "Plastic", (0.10, 0.10, 0.10), 0.2, 0.0, None),
    ("acetal_white", tr("Acetal, white"), "Plastic", (0.92, 0.92, 0.90), 0.5, 0.0, None),
    ("ptfe_white", tr("PTFE, white"), "Plastic", (0.95, 0.95, 0.94), 0.3, 0.0, None),
    ("peek_natural", tr("PEEK, natural"), "Plastic", (0.74, 0.64, 0.48), 0.3, 0.0, None),
    ("polystyrene", tr("Polystyrene foam"), "Plastic", (0.94, 0.94, 0.92), 0.05, 0.0, _t("foam")),
    (
        "polystyrene_blue",
        tr("Polystyrene foam, blue"),
        "Plastic",
        (0.56, 0.74, 0.88),
        0.05,
        0.0,
        _t("foam"),
    ),
    ("plastic_clear", tr("Clear plastic"), "Plastic", (0.85, 0.90, 0.95), 0.9, 0.65, None),
    ("acrylic_clear", tr("Acrylic, clear"), "Plastic", (0.90, 0.94, 0.96), 0.95, 0.75, None),
    ("acrylic_red", tr("Acrylic, red tint"), "Plastic", (0.85, 0.12, 0.12), 0.95, 0.55, None),
    ("acrylic_blue", tr("Acrylic, blue tint"), "Plastic", (0.15, 0.35, 0.85), 0.95, 0.55, None),
    ("acrylic_smoke", tr("Acrylic, smoke"), "Plastic", (0.20, 0.20, 0.22), 0.95, 0.5, None),
    ("polycarbonate_clear", tr("Polycarbonate, clear"), "Plastic", (0.88, 0.92, 0.95), 0.9, 0.7, None),
    # -- Wood ------------------------------------------------------------------------------------
    ("wood_oak", tr("Oak"), "Wood", (0.72, 0.56, 0.36), 0.2, 0.0, _t("wood_oak")),
    ("wood_oak_dark", tr("Oak, dark stain"), "Wood", (0.42, 0.29, 0.17), 0.25, 0.0, _t("wood_oak")),
    ("wood_mahogany", tr("Mahogany"), "Wood", (0.50, 0.22, 0.14), 0.3, 0.0, _t("wood_fine")),
    ("wood_pine", tr("Pine"), "Wood", (0.86, 0.72, 0.48), 0.15, 0.0, _t("wood_pine")),
    ("wood_walnut", tr("Walnut", about="the wood"), "Wood", (0.38, 0.25, 0.16), 0.25, 0.0, _t("wood_wavy")),
    ("wood_cherry", tr("Cherry", about="the wood"), "Wood", (0.62, 0.32, 0.20), 0.3, 0.0, _t("wood_fine")),
    ("wood_maple", tr("Maple"), "Wood", (0.88, 0.76, 0.58), 0.25, 0.0, _t("wood_fine")),
    ("wood_birch", tr("Birch"), "Wood", (0.90, 0.80, 0.62), 0.2, 0.0, _t("wood_pine")),
    ("wood_beech", tr("Beech"), "Wood", (0.82, 0.66, 0.46), 0.2, 0.0, _t("wood_fine")),
    ("wood_ash", tr("Ash", about="the wood"), "Wood", (0.84, 0.74, 0.58), 0.2, 0.0, _t("wood_oak")),
    ("wood_teak", tr("Teak"), "Wood", (0.60, 0.42, 0.24), 0.25, 0.0, _t("wood_wavy")),
    ("wood_ebony", tr("Ebony"), "Wood", (0.13, 0.10, 0.09), 0.4, 0.0, _t("wood_fine")),
    ("wood_bamboo", tr("Bamboo"), "Wood", (0.84, 0.72, 0.42), 0.3, 0.0, _t("wood_pine")),
    ("wood_plywood", tr("Plywood"), "Wood", (0.82, 0.68, 0.46), 0.1, 0.0, _t("wood_pine")),
    ("wood_light", tr("Wood, light"), "Wood", (0.76, 0.60, 0.42), 0.2, 0.0, _t("wood_oak")),
    ("wood_dark", tr("Wood, dark"), "Wood", (0.42, 0.27, 0.16), 0.2, 0.0, _t("wood_wavy")),
    ("wood_cork", tr("Cork"), "Wood", (0.70, 0.52, 0.34), 0.05, 0.0, _t("speckle")),
    # -- Paint -----------------------------------------------------------------------------------
    ("paint_white", tr("Paint, gloss white"), "Paint", (0.95, 0.95, 0.94), 0.85, 0.0, None),
    ("paint_black", tr("Paint, gloss black"), "Paint", (0.04, 0.04, 0.04), 0.85, 0.0, None),
    ("paint_red", tr("Paint, gloss red"), "Paint", (0.78, 0.06, 0.06), 0.85, 0.0, None),
    ("paint_blue", tr("Paint, gloss blue"), "Paint", (0.06, 0.20, 0.66), 0.85, 0.0, None),
    ("paint_green", tr("Paint, gloss green"), "Paint", (0.06, 0.42, 0.16), 0.85, 0.0, None),
    ("paint_yellow", tr("Paint, gloss yellow"), "Paint", (0.96, 0.80, 0.06), 0.85, 0.0, None),
    ("paint_orange", tr("Paint, gloss orange"), "Paint", (0.94, 0.42, 0.04), 0.85, 0.0, None),
    ("paint_matte_white", tr("Paint, matte white"), "Paint", (0.92, 0.92, 0.90), 0.08, 0.0, None),
    ("paint_matte_black", tr("Paint, matte black"), "Paint", (0.07, 0.07, 0.07), 0.08, 0.0, None),
    ("paint_matte_grey", tr("Paint, matte grey"), "Paint", (0.42, 0.43, 0.44), 0.08, 0.0, None),
    ("paint_primer", tr("Paint, primer grey"), "Paint", (0.56, 0.57, 0.58), 0.05, 0.0, None),
    (
        "paint_metallic_black",
        tr("Paint, metallic black"),
        "Paint",
        (0.09, 0.09, 0.10),
        0.9,
        0.0,
        _t("flake"),
    ),
    (
        "paint_metallic_silver",
        tr("Paint, metallic silver"),
        "Paint",
        (0.70, 0.71, 0.73),
        0.9,
        0.0,
        _t("flake"),
    ),
    (
        "paint_metallic_red",
        tr("Paint, metallic red"),
        "Paint",
        (0.62, 0.06, 0.08),
        0.9,
        0.0,
        _t("flake"),
    ),
    (
        "paint_metallic_blue",
        tr("Paint, metallic blue"),
        "Paint",
        (0.08, 0.20, 0.56),
        0.9,
        0.0,
        _t("flake"),
    ),
    (
        "paint_metallic_green",
        tr("Paint, metallic green"),
        "Paint",
        (0.06, 0.36, 0.20),
        0.9,
        0.0,
        _t("flake"),
    ),
    (
        "paint_metallic_gold",
        tr("Paint, metallic gold"),
        "Paint",
        (0.76, 0.60, 0.24),
        0.9,
        0.0,
        _t("flake"),
    ),
    ("powder_black", tr("Powder coat, black"), "Paint", (0.08, 0.08, 0.08), 0.3, 0.0, _t("speckle")),
    ("powder_white", tr("Powder coat, white"), "Paint", (0.92, 0.92, 0.91), 0.3, 0.0, _t("speckle")),
    ("powder_grey", tr("Powder coat, grey"), "Paint", (0.40, 0.41, 0.42), 0.3, 0.0, _t("speckle")),
    ("powder_red", tr("Powder coat, red"), "Paint", (0.72, 0.08, 0.08), 0.3, 0.0, _t("speckle")),
    ("powder_blue", tr("Powder coat, blue"), "Paint", (0.08, 0.24, 0.62), 0.3, 0.0, _t("speckle")),
    ("powder_yellow", tr("Powder coat, yellow"), "Paint", (0.94, 0.78, 0.08), 0.3, 0.0, _t("speckle")),
    ("powder_green", tr("Powder coat, green"), "Paint", (0.10, 0.42, 0.18), 0.3, 0.0, _t("speckle")),
    ("powder_orange", tr("Powder coat, orange"), "Paint", (0.92, 0.40, 0.06), 0.3, 0.0, _t("speckle")),
    # -- Glass -----------------------------------------------------------------------------------
    ("glass_clear", tr("Glass, clear"), "Glass", (0.80, 0.90, 0.92), 0.95, 0.75, None),
    ("glass_frosted", tr("Glass, frosted"), "Glass", (0.88, 0.92, 0.93), 0.2, 0.45, None),
    ("glass_green", tr("Glass, green tint"), "Glass", (0.50, 0.80, 0.62), 0.95, 0.65, None),
    ("glass_blue", tr("Glass, blue tint"), "Glass", (0.45, 0.65, 0.90), 0.95, 0.65, None),
    ("glass_amber", tr("Glass, amber"), "Glass", (0.85, 0.55, 0.15), 0.95, 0.55, None),
    ("glass_smoke", tr("Glass, smoke"), "Glass", (0.22, 0.23, 0.25), 0.95, 0.5, None),
    ("glass_red", tr("Glass, red tint"), "Glass", (0.85, 0.20, 0.20), 0.95, 0.6, None),
    ("mirror", tr("Mirror", about="a material: what a looking glass is made of"), "Glass", (0.90, 0.91, 0.93), 1.0, 0.0, None),
    # -- Leather and Cloth -----------------------------------------------------------------------
    (
        "leather_black",
        tr("Leather, black"),
        tr("Leather and Cloth"),
        (0.09, 0.08, 0.08),
        0.3,
        0.0,
        _t("leather"),
    ),
    (
        "leather_brown",
        tr("Leather, brown"),
        tr("Leather and Cloth"),
        (0.40, 0.23, 0.13),
        0.3,
        0.0,
        _t("leather"),
    ),
    (
        "leather_tan",
        tr("Leather, tan"),
        tr("Leather and Cloth"),
        (0.68, 0.46, 0.28),
        0.3,
        0.0,
        _t("leather"),
    ),
    (
        "leather_red",
        tr("Leather, red"),
        tr("Leather and Cloth"),
        (0.55, 0.10, 0.10),
        0.3,
        0.0,
        _t("leather"),
    ),
    (
        "leather_white",
        tr("Leather, white"),
        tr("Leather and Cloth"),
        (0.90, 0.88, 0.84),
        0.3,
        0.0,
        _t("leather"),
    ),
    (
        "leather_pebbled",
        tr("Leather, pebbled brown"),
        tr("Leather and Cloth"),
        (0.52, 0.28, 0.14),
        0.25,
        0.0,
        _t("leather_coarse"),
    ),
    (
        "cloth_black",
        tr("Cloth, black"),
        tr("Leather and Cloth"),
        (0.10, 0.10, 0.11),
        0.03,
        0.0,
        _t("cloth"),
    ),
    ("cloth_grey", tr("Cloth, grey"), tr("Leather and Cloth"), (0.46, 0.47, 0.49), 0.03, 0.0, _t("cloth")),
    (
        "cloth_white",
        tr("Cloth, white"),
        tr("Leather and Cloth"),
        (0.90, 0.90, 0.88),
        0.03,
        0.0,
        _t("cloth"),
    ),
    ("cloth_red", tr("Cloth, red"), tr("Leather and Cloth"), (0.66, 0.12, 0.12), 0.03, 0.0, _t("cloth")),
    ("cloth_blue", tr("Cloth, blue"), tr("Leather and Cloth"), (0.14, 0.26, 0.56), 0.03, 0.0, _t("cloth")),
    (
        "cloth_denim",
        tr("Cloth, denim"),
        tr("Leather and Cloth"),
        (0.20, 0.30, 0.48),
        0.03,
        0.0,
        _t("cloth"),
    ),
    (
        "cloth_canvas",
        tr("Cloth, canvas"),
        tr("Leather and Cloth"),
        (0.78, 0.72, 0.58),
        0.03,
        0.0,
        _t("cloth"),
    ),
    # -- Rubber ----------------------------------------------------------------------------------
    ("rubber_black", tr("Rubber, black"), "Rubber", (0.08, 0.08, 0.08), 0.05, 0.0, None),
    ("rubber_grey", tr("Rubber, grey"), "Rubber", (0.38, 0.38, 0.39), 0.05, 0.0, None),
    ("rubber_soft", tr("Rubber, soft"), "Rubber", (0.12, 0.12, 0.12), 0.02, 0.0, None),
    ("rubber_hard", tr("Rubber, hard"), "Rubber", (0.06, 0.06, 0.06), 0.2, 0.0, None),
    ("rubber_red", tr("Rubber, red"), "Rubber", (0.62, 0.10, 0.10), 0.05, 0.0, None),
    ("rubber_blue", tr("Rubber, blue"), "Rubber", (0.12, 0.24, 0.58), 0.05, 0.0, None),
    ("rubber_white", tr("Rubber, white"), "Rubber", (0.88, 0.88, 0.86), 0.05, 0.0, None),
    ("silicone_clear", tr("Silicone, clear"), "Rubber", (0.88, 0.90, 0.90), 0.3, 0.5, None),
    ("silicone_red", tr("Silicone, red"), "Rubber", (0.74, 0.14, 0.12), 0.15, 0.0, None),
    ("rubber_tread", tr("Rubber, textured"), "Rubber", (0.09, 0.09, 0.09), 0.05, 0.0, _t("knurl")),
    # -- Ceramic ---------------------------------------------------------------------------------
    ("ceramic_white", tr("Ceramic, white glazed"), "Ceramic", (0.95, 0.95, 0.93), 0.9, 0.0, None),
    ("ceramic_black", tr("Ceramic, black glazed"), "Ceramic", (0.05, 0.05, 0.06), 0.9, 0.0, None),
    ("ceramic_blue", tr("Ceramic, blue glazed"), "Ceramic", (0.14, 0.30, 0.66), 0.9, 0.0, None),
    ("porcelain", tr("Porcelain"), "Ceramic", (0.96, 0.96, 0.95), 0.75, 0.0, None),
    ("terracotta", tr("Terracotta"), "Ceramic", (0.72, 0.38, 0.24), 0.05, 0.0, _t("speckle")),
    ("ceramic_matte", tr("Ceramic, matte white"), "Ceramic", (0.90, 0.90, 0.88), 0.1, 0.0, None),
    # -- Carbon Fibre ----------------------------------------------------------------------------
    (
        "carbon_twill",
        tr("Carbon fibre, twill"),
        tr("Carbon Fibre"),
        (0.16, 0.16, 0.17),
        0.7,
        0.0,
        _t("carbon"),
    ),
    (
        "carbon_plain",
        tr("Carbon fibre, plain weave"),
        tr("Carbon Fibre"),
        (0.15, 0.15, 0.16),
        0.7,
        0.0,
        _t("carbon_plain"),
    ),
    (
        "carbon_matte",
        tr("Carbon fibre, matte"),
        tr("Carbon Fibre"),
        (0.17, 0.17, 0.18),
        0.15,
        0.0,
        _t("carbon"),
    ),
    (
        "carbon_forged",
        tr("Carbon fibre, forged"),
        tr("Carbon Fibre"),
        (0.14, 0.14, 0.15),
        0.6,
        0.0,
        _t("stone"),
    ),
    ("fibreglass", tr("Fibreglass"), tr("Carbon Fibre"), (0.78, 0.80, 0.70), 0.3, 0.0, _t("carbon_plain")),
    # -- Stone -----------------------------------------------------------------------------------
    ("concrete", tr("Concrete"), "Stone", (0.62, 0.62, 0.60), 0.03, 0.0, _t("stone")),
    ("granite", tr("Granite"), "Stone", (0.50, 0.48, 0.47), 0.5, 0.0, _t("speckle")),
    ("marble_white", tr("Marble, white"), "Stone", (0.92, 0.92, 0.90), 0.7, 0.0, _t("stone")),
    ("marble_black", tr("Marble, black"), "Stone", (0.10, 0.10, 0.11), 0.7, 0.0, _t("stone")),
    ("sandstone", tr("Sandstone"), "Stone", (0.78, 0.66, 0.48), 0.03, 0.0, _t("speckle")),
    ("slate", tr("Slate"), "Stone", (0.26, 0.28, 0.30), 0.15, 0.0, _t("stone")),
    # -- Emissive --------------------------------------------------------------------------------
    ("led_red", tr("LED, red"), "Emissive", (1.00, 0.10, 0.08), 0.6, 0.0, {"emissive": 0.9}),
    ("led_green", tr("LED, green"), "Emissive", (0.10, 1.00, 0.20), 0.6, 0.0, {"emissive": 0.9}),
    ("led_blue", tr("LED, blue"), "Emissive", (0.15, 0.35, 1.00), 0.6, 0.0, {"emissive": 0.9}),
    ("led_white", tr("LED, white"), "Emissive", (1.00, 1.00, 0.96), 0.6, 0.0, {"emissive": 0.9}),
    ("led_warm", tr("LED, warm white"), "Emissive", (1.00, 0.86, 0.60), 0.6, 0.0, {"emissive": 0.9}),
    ("led_yellow", tr("LED, yellow"), "Emissive", (1.00, 0.88, 0.10), 0.6, 0.0, {"emissive": 0.9}),
    ("led_orange", tr("LED, orange"), "Emissive", (1.00, 0.50, 0.05), 0.6, 0.0, {"emissive": 0.9}),
    ("display_on", tr("Display, lit"), "Emissive", (0.55, 0.75, 1.00), 0.8, 0.0, {"emissive": 0.7}),
    # -- Other -----------------------------------------------------------------------------------
    ("paper_white", tr("Paper, white"), "Other", (0.95, 0.95, 0.93), 0.02, 0.0, None),
    ("cardboard", tr("Cardboard"), "Other", (0.68, 0.54, 0.38), 0.02, 0.0, _t("speckle")),
    ("wax", tr("Wax"), "Other", (0.92, 0.86, 0.66), 0.4, 0.15, None),
    ("ice", tr("Ice"), "Other", (0.82, 0.92, 0.96), 0.8, 0.55, None),
    ("water", tr("Water"), "Other", (0.40, 0.65, 0.85), 0.95, 0.7, None),
    ("clay_grey", tr("Modelling clay, grey"), "Other", (0.56, 0.54, 0.52), 0.03, 0.0, None),
    ("foam_black", tr("Foam, black"), "Other", (0.12, 0.12, 0.12), 0.01, 0.0, _t("foam")),
    ("bread_crust", tr("Baked dough"), "Other", (0.78, 0.56, 0.30), 0.1, 0.0, _t("speckle")),
    ("icing_pink", tr("Icing, pink"), "Other", (1.00, 0.44, 0.71), 0.7, 0.0, None),
]


def row_look(row):
    """A library row as a look (the dict designs store)."""
    key, label, group, color, shininess, transparency, extras = row
    look = {
        "key": key,
        "label": label,
        "group": _GROUPS.get(group, group),
        "color": list(color),
        "shininess": shininess,
        "transparency": transparency,
    }
    if extras:
        look.update(extras)
    return look


def looks():
    return [row_look(row) for row in ROWS]


def find(key):
    for row in ROWS:
        if row[0] == key:
            return row_look(row)
    return None


def name_of(look):
    """A look's name for the window. A look read back from a design has plain English for its name: the library's
    own get their translation again (also "Oak (1)", "Steel, satin (default)"), the names people gave stay."""
    label = look.get("label") or ""
    if language() == "en" or isinstance(label, Text):
        return label
    key = str(look.get("key") or "")
    if label.startswith("Custom #") and key.startswith("custom#"):
        return tr("Custom {colour}", colour=label[len("Custom ") :])  # no-tr
    if key == "default":
        name = label[: -len(" (default)")] if label.endswith(" (default)") else label
        found = next((row[1] for row in ROWS if row[1] == name), None)
        return label if found is None else found if name == label else tr("{look} (default)", look=found)
    found = find(key.split("~", 1)[0])
    if found and (label == found["label"] or re.fullmatch(re.escape(found["label"]) + r" \(\d+\)", label)):
        return found["label"] + label[len(found["label"]) :]
    return label


def matches(look, text):
    """Search: every word typed is in the look's name or category ("anod red", "oak")."""
    return fits(str(text or "").replace(",", " "), name_of(look), look.get("group", ""))


def search(text, source=None):
    """The looks whose name or category has every word of `text` (all of them for no text)."""
    source = looks() if source is None else source
    return [look for look in source if matches(look, text)]


def in_category(category, source=None):
    source = looks() if source is None else source
    return [look for look in source if look.get("group") == category]
