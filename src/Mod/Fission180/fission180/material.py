# SPDX-License-Identifier: LGPL-2.1-or-later
"""Physical Material: what a body is made of (its density, so its mass), no Qt.
material_ui.py is the dialog; Inspect reads the mass through bodies.mass().

The material is FreeCAD's own: the body's ShapeMaterial (FreeCAD's Materials library), so it
is saved in the file, every step of the body has it, and other FreeCAD tools see it too. A
material also gives the body its look (appearance.set_material_look), unless an Appearance
was given to the body, as in Fusion.

Fusion starts every design in Steel; FreeCAD starts with a "Default" material of almost no
weight. A body still on FreeCAD's Default counts as Steel for its mass (effective()).

Two kinds of library rows. LIBRARY: materials FreeCAD's own library has a card for (with a
density). OWN: materials it has none for, or only a colour card (Brass, Gold, Carbon fibre,
anodized aluminium, woods...): Fission 180 states their values here (typical handbook values
from public engineering data) and makes each one in FreeCAD's User library, in a folder of
its own, the first time a body is made of it (FreeCAD stores only a material's id in a
design, so it has to be in a library). A design opened where one is missing gets it made
again (restore_user_materials).
"""

import os
import time

from . import appearance, bodies
from . import transactions, typed_number
from .find_words import fits
from .i18n import tfmt, tr

# (key, label, FreeCAD library material, look key, group)
LIBRARY = [
    ("steel", tr("Steel"), "Steel-Generic", "steel_satin", "Metal"),
    ("stainless", tr("Stainless Steel"), "Steel-X5CrNi18-10", "stainless", "Metal"),
    ("iron", tr("Iron"), "Iron-Generic", "cast_iron", "Metal"),
    ("aluminium", tr("Aluminium"), "Aluminum-Generic", "aluminium_satin", "Metal"),
    ("aluminium_6061", tr("Aluminium 6061"), "Aluminum-6061-T6", "aluminium_satin", "Metal"),
    # (the 5000 series VEX metal is made of, 5052-H32: FreeCAD's AlMg3 card is its close
    # neighbour, yield 180 MPa against 193; Study Materials then has a real yield strength)
    ("aluminium_almg3", tr("Aluminium AlMg3 (5754)"), "AlMg3F24", "aluminium_satin", "Metal"),
    ("copper", tr("Copper", about="the metal"), "Copper-Generic", "copper", "Metal"),
    ("titanium", tr("Titanium"), "Ti-6Al-4V", "titanium", "Metal"),
    ("abs", tr("ABS Plastic"), "ABS-Generic", "plastic_white", "Plastic"),
    ("pla", "PLA", "PLA-Generic", "plastic_grey", "Plastic"),
    ("pet", "PET / PETG", "PET-Generic", "plastic_clear", "Plastic"),
    ("nylon", tr("Nylon 6"), "PA6-Generic", "plastic_matte_white", "Plastic"),
    ("polycarbonate", tr("Polycarbonate"), "PC-Molded", "plastic_clear", "Plastic"),
    ("acetal", tr("Acetal (POM)"), "POM-Copolymer-Generic", "plastic_matte_white", "Plastic"),
    ("acrylic", tr("Acrylic (PMMA)"), "PMMA-Generic", "plastic_clear", "Plastic"),
    ("polypropylene", tr("Polypropylene"), "PP-Generic", "plastic_matte_white", "Plastic"),
    ("ptfe", "PTFE", "PTFE-Generic", "plastic_matte_white", "Plastic"),
    ("peek", "PEEK", "PEEK-Generic", "plastic_matte_black", "Plastic"),
    ("wood", tr("Wood"), "Wood-Generic", "wood_light", "Other"),
    ("glass", tr("Glass"), "Glass-Generic", "glass_clear", "Other"),
    # (wave 7: more of FreeCAD's own cards)
    ("aluminium_7075", tr("Aluminium 7075"), "Aluminum-7075-T6", "aluminium_satin", "Metal"),
    ("cast_iron", tr("Cast Iron"), "Steel-EN-GJL-200", "cast_iron", "Metal"),
    ("pvc", "PVC", "PVC-Generic", "plastic_matte_grey", "Plastic"),
    ("concrete", tr("Concrete"), "Concrete-Generic", "concrete", "Other"),
]

# Materials FreeCAD's library has no card with a density for. Typical values from public
# engineering handbooks (density g/cm^3, Young's modulus GPa, Poisson's ratio, yield strength
# MPa, ultimate tensile strength MPa; None where a value means nothing for the material).
# (key, label, the LIBRARY key it is built on, look key, group, values)
OWN = [
    ("brass", tr("Brass"), "copper", "brass", "Metal", (8.5, 100.0, 0.34, 135.0, 330.0)),
    ("bronze", tr("Bronze"), "copper", "bronze", "Metal", (8.8, 110.0, 0.34, 125.0, 240.0)),
    ("gold", tr("Gold"), "copper", "gold", "Metal", (19.32, 79.0, 0.42, 30.0, 120.0)),
    ("silver", tr("Silver"), "copper", "silver", "Metal", (10.49, 83.0, 0.37, 54.0, 140.0)),
    ("zinc", tr("Zinc"), "copper", "zinc", "Metal", (7.14, 108.0, 0.25, 110.0, 150.0)),
    ("lead", tr("Lead", about="the metal"), "copper", "lead", "Metal", (11.34, 16.0, 0.44, 12.0, 18.0)),
    ("magnesium", tr("Magnesium"), "aluminium", "magnesium", "Metal", (1.74, 45.0, 0.35, 160.0, 260.0)),
    ("nickel", tr("Nickel"), "copper", "nickel", "Metal", (8.9, 200.0, 0.31, 150.0, 460.0)),
    ("tungsten", tr("Tungsten"), "steel", "tungsten", "Metal", (19.25, 400.0, 0.28, 750.0, 980.0)),
    (
        "aluminium_anodized_clear",
        tr("Aluminium, anodized clear"),
        "aluminium_6061",
        "aluminium_clear",
        "Metal",
        (2.7, 68.9, 0.33, 276.0, 310.0),
    ),
    (
        "aluminium_anodized_black",
        tr("Aluminium, anodized black"),
        "aluminium_6061",
        "aluminium_black",
        "Metal",
        (2.7, 68.9, 0.33, 276.0, 310.0),
    ),
    (
        "aluminium_anodized_red",
        tr("Aluminium, anodized red"),
        "aluminium_6061",
        "aluminium_red",
        "Metal",
        (2.7, 68.9, 0.33, 276.0, 310.0),
    ),
    (
        "aluminium_anodized_blue",
        tr("Aluminium, anodized blue"),
        "aluminium_6061",
        "aluminium_blue",
        "Metal",
        (2.7, 68.9, 0.33, 276.0, 310.0),
    ),
    (
        "aluminium_anodized_gold",
        tr("Aluminium, anodized gold"),
        "aluminium_6061",
        "aluminium_gold",
        "Metal",
        (2.7, 68.9, 0.33, 276.0, 310.0),
    ),
    (
        "aluminium_anodized_green",
        tr("Aluminium, anodized green"),
        "aluminium_6061",
        "aluminium_green",
        "Metal",
        (2.7, 68.9, 0.33, 276.0, 310.0),
    ),
    (
        "carbon_fibre",
        tr("Carbon Fibre"),
        "abs",
        "carbon_twill",
        "Composite",
        (1.6, 70.0, 0.3, 300.0, 600.0),
    ),
    ("fibreglass", tr("Fibreglass"), "abs", "fibreglass", "Composite", (1.9, 20.0, 0.25, 150.0, 300.0)),
    ("rubber", tr("Rubber"), "abs", "rubber_black", "Plastic", (1.1, 0.05, 0.49, None, 20.0)),
    (
        "rubber_soft",
        tr("Rubber, soft"),
        "abs",
        "rubber_soft",
        "Plastic",
        (0.93, 0.01, 0.49, None, 15.0),
    ),
    (
        "silicone",
        tr("Silicone Rubber"),
        "abs",
        "silicone_red",
        "Plastic",
        (1.15, 0.01, 0.48, None, 8.0),
    ),
    (
        "polystyrene",
        tr("Polystyrene"),
        "abs",
        "plastic_white",
        "Plastic",
        (1.05, 3.2, 0.34, 40.0, 45.0),
    ),
    (
        "polystyrene_foam",
        tr("Polystyrene Foam"),
        "abs",
        "polystyrene",
        "Plastic",
        (0.03, 0.005, 0.1, None, 0.2),
    ),
    (
        "hdpe",
        tr("Polyethylene (HDPE)"),
        "abs",
        "plastic_matte_white",
        "Plastic",
        (0.95, 1.0, 0.42, 26.0, 30.0),
    ),
    ("oak", tr("Oak"), "wood", "wood_oak", "Wood", (0.75, 11.0, 0.35, None, 95.0)),
    ("pine", tr("Pine"), "wood", "wood_pine", "Wood", (0.5, 9.0, 0.35, None, 80.0)),
    ("mahogany", tr("Mahogany"), "wood", "wood_mahogany", "Wood", (0.6, 10.0, 0.35, None, 85.0)),
    ("walnut", tr("Walnut", about="the wood"), "wood", "wood_walnut", "Wood", (0.65, 11.6, 0.35, None, 100.0)),
    ("leather", tr("Leather"), "abs", "leather_brown", "Other", (0.86, 0.1, 0.4, None, 20.0)),
]
GROUPS = {
    name: name
    for name in (tr("Metal"), tr("Plastic"), tr("Wood"), tr("Composite"), tr("Other"))
}  # (a row says "Metal"; entry() gives the one with its translation)
OWN_FOLDER = "Fission180Library"  # in FreeCAD's User material library (saved: keep it)
OWN_MARK = "Fission 180 library material"  # no-tr (saved in FreeCAD's library: read back)
OWN_VALUES = (
    ("Density", "g/cm^3"),
    ("YoungsModulus", "GPa"),
    ("PoissonRatio", ""),
    ("YieldStrength", "MPa"),
    ("UltimateTensileStrength", "MPa"),
)
DEFAULT_KEY = "steel"
DEFAULT_PREF = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"  # no-tr
FREECAD_DEFAULT_UUID = "7f9fd73b-50c9-41d8-b7b2-575a030c1eeb"


class MaterialError(ValueError):
    pass


USER_LIBRARY = "User"  # FreeCAD's library in the user's settings folder
USER_FOLDER = "Fission180"  # where Manage Materials > New Material keeps the user's own
USER_PREFIX = "user:"
DENSITY_MODEL = "454661e5-265b-4320-8e6f-fcf6223ac3af"  # FreeCAD's Mechanical/Density model
ELASTIC_MODEL = "7b561d1d-fb9b-44f6-9da9-56a4f74d7536"  # FreeCAD's Mechanical/Linear Elastic
THERMAL_MODEL = "9959d007-a970-4ea7-bae4-3eb1b8b883c7"  # FreeCAD's Thermal
# What a material of the user's own can be given besides its density (Simulation reads the
# mechanical ones; the thermal ones are on the card for a thermal study and FreeCAD's tools):
# (property, unit on the card, label, lowest, highest, model, shown = card value x scale)
COPY_VALUES = (
    ("YoungsModulus", "GPa", tr("Young's Modulus (GPa)"), 0.0, 2000.0, ELASTIC_MODEL, 1.0),
    ("PoissonRatio", "", tr("Poisson's Ratio"), 0.0, 0.5, ELASTIC_MODEL, 1.0),
    ("YieldStrength", "MPa", tr("Yield Strength (MPa)"), 0.0, 1e5, ELASTIC_MODEL, 1.0),
    ("UltimateTensileStrength", "MPa", tr("Ultimate Tensile Strength (MPa)"), 0.0, 1e5, ELASTIC_MODEL, 1.0),
    ("ThermalConductivity", "W/m/K", tr("Thermal Conductivity (W/m·K)"), 0.0, 1e4, THERMAL_MODEL, 1.0),
    ("SpecificHeat", "J/kg/K", tr("Specific Heat (J/kg·K)"), 0.0, 1e5, THERMAL_MODEL, 1.0),
    (
        "ThermalExpansionCoefficient",
        "1/K",
        tr("Thermal Expansion (µm/m·K)"),
        -100.0,
        1000.0,
        THERMAL_MODEL,
        1e6,
    ),
)
# Thermal conductivity (W/m·K) and thermal expansion (µm/m·K) at room temperature where the
# card has none, or has one that is not the material's: an own row takes its card from another
# material (Lead's is Copper's: 398 W/m·K). Typical values of public tables: EN 10088-1 (stainless
# 1.4301; FreeCAD's card says 11, a value of steels without nickel), EN 1561 (grey cast iron, 20 to
# 200 °C; the card's 10 is the one below 20 °C), EN 572-1 (glass), ISO 10456 (concrete; wood across
# the grain by its density; rubbers and plastics), engineering handbooks (the metals; Magnesium as
# the alloy AZ31, whose strength this library's Magnesium has). None: no one value fits (wood grows
# differently along and across the grain, a carbon fibre part conducts differently in and across
# its layers), or none was found worth stating.
THERMAL = {
    "stainless": (15.0, 16.0),
    "cast_iron": (50.0, 11.7),
    "glass": (1.0, 9.0),
    "concrete": (2.0, 10.0),
    "wood": (0.13, None),
    "brass": (120.0, 20.5),
    "bronze": (67.0, 18.5),
    "gold": (318.0, 14.2),
    "silver": (429.0, 18.9),
    "zinc": (116.0, 30.2),
    "lead": (35.0, 28.9),
    "magnesium": (96.0, 26.0),
    "nickel": (91.0, 13.4),
    "tungsten": (174.0, 4.5),
    "aluminium_anodized_clear": (167.0, 23.6),
    "aluminium_anodized_black": (167.0, 23.6),
    "aluminium_anodized_red": (167.0, 23.6),
    "aluminium_anodized_blue": (167.0, 23.6),
    "aluminium_anodized_gold": (167.0, 23.6),
    "aluminium_anodized_green": (167.0, 23.6),
    "fibreglass": (0.3, None),
    "rubber": (0.24, None),
    "rubber_soft": (0.13, None),
    "silicone": (0.35, None),
    "polystyrene": (0.16, 70.0),
    "polystyrene_foam": (0.035, None),
    "hdpe": (0.5, 150.0),
    "oak": (0.18, None),
    "pine": (0.13, None),
    "mahogany": (0.15, None),
    "walnut": (0.16, None),
}
THERMAL_PROPS = (  # (name in simulation, property, unit on the card, in THERMAL's unit)
    ("conductivity", "ThermalConductivity", "W/m/K", 1.0),
    ("expansion", "ThermalExpansionCoefficient", "1/K", 1e6),
)
# Specific heat (J/kg·K) of the materials whose card has none or another material's (Brass is built on
# Copper's), for a thermal study over time. EN 10088-1 (stainless 1.4301), EN 1561 (grey cast iron),
# EN 572-1 (glass), ISO 10456 (concrete, wood, rubber as butyl, soft rubber as natural, silicone,
# polystyrene, HDPE), engineering handbooks (the metals; Magnesium as AZ31). None: glass or carbon
# fibre in a resin differs with its share of fibre.
SPECIFIC_HEAT = {
    "stainless": 500.0,
    "cast_iron": 460.0,
    "glass": 720.0,
    "concrete": 1000.0,
    "wood": 1600.0,
    "brass": 380.0,
    "bronze": 377.0,
    "gold": 129.0,
    "silver": 235.0,
    "zinc": 388.0,
    "lead": 129.0,
    "magnesium": 1000.0,
    "nickel": 444.0,
    "tungsten": 134.0,
    "aluminium_anodized_clear": 896.0,
    "aluminium_anodized_black": 896.0,
    "aluminium_anodized_red": 896.0,
    "aluminium_anodized_blue": 896.0,
    "aluminium_anodized_gold": 896.0,
    "aluminium_anodized_green": 896.0,
    "rubber": 1400.0,
    "rubber_soft": 1100.0,
    "silicone": 1000.0,
    "polystyrene": 1300.0,
    "polystyrene_foam": 1450.0,
    "hdpe": 1800.0,
    "oak": 1600.0,
    "pine": 1600.0,
    "mahogany": 1600.0,
    "walnut": 1600.0,
}
FAVORITES = "MaterialFavorites"


def entry(key):
    if str(key or "").startswith(USER_PREFIX):
        for row in user_entries():
            if row["key"] == key:
                return row
        return None
    for row in LIBRARY:
        if row[0] == key:
            return {
                "key": row[0],
                "label": row[1],
                "freecad": row[2],
                "look": row[3],
                "group": GROUPS.get(row[4], row[4]),
            }
    for row in OWN:
        if row[0] == key:
            return {
                "key": row[0],
                "label": row[1],
                "freecad": row[1],
                "look": row[3],
                "group": GROUPS.get(row[4], row[4]),
                "base": row[2],
                "own": dict(zip([name for name, _unit in OWN_VALUES], row[5])),
            }
    return None


def entries():
    return [entry(row[0]) for row in LIBRARY] + [entry(row[0]) for row in OWN]


def own_value(row, prop):
    """A stated value of one of Fission 180's own library materials (None when it has none)."""
    values = (row or {}).get("own") or {}
    return values.get(prop)


_OWN_MADE = {}  # key -> FreeCAD material (made or found this session)


def _own_material(row):
    """FreeCAD's material for one of Fission 180's own rows: found in the User library
    (folder OWN_FOLDER) by its name, made there the first time."""
    key = row["key"]
    if key in _OWN_MADE:
        return _OWN_MADE[key]
    manager = _manager()
    found = _find_own(manager, row["label"])
    if found is None:
        base = material_of(entry(row["base"]))
        if base is None:
            raise MaterialError(tr("FreeCAD's material library has no {material}.", material=row["base"]))
        mat = manager.inheritMaterial(base.UUID)
        mat.Name = row["label"]
        mat.Description = OWN_MARK
        for model in list(base.PhysicalModels) + [DENSITY_MODEL]:
            try:
                if not mat.hasPhysicalModel(model):
                    mat.addPhysicalModel(model)  # (a parent's models are not carried over)
            except Exception:
                pass
        for prop, unit in OWN_VALUES:
            value = own_value(row, prop)
            if value is None:
                continue
            try:
                mat.setPhysicalValue(prop, ("%r %s" % (value, unit)).strip())
            except Exception:
                pass  # (the parent card has no such value: mass needs only the density)
        manager.save(USER_LIBRARY, mat, "%s/%s.FCMat" % (OWN_FOLDER, row["label"]), saveAsCopy=True)
        _refresh(manager)
        found = _find_own(_manager(), row["label"])
        if found is None:
            raise MaterialError(tr("{name} was saved but FreeCAD does not list it.", name=row["label"]))
    _OWN_MADE[key] = found
    return found


def _find_own(manager, label):
    try:
        for uuid, mat in manager.Materials.items():
            if mat.LibraryName != USER_LIBRARY or mat.Name != label:
                continue
            full = manager.getMaterial(uuid)
            if str(getattr(full, "Directory", "")).replace("\\", "/").strip("/") == OWN_FOLDER:
                return full
    except Exception:
        pass
    return None


def _manager():
    import Materials

    return Materials.MaterialManager()


def _refresh(manager=None):
    """FreeCAD reads its library anew after a card was written or deleted, and so do we."""
    _ROWS.clear()
    try:
        (manager or _manager()).refresh()
    except Exception:
        pass


KEPT_S = 2.0  # seconds: how long the list of the user's materials is trusted while its files stand still
_ROWS = {}  # {"rows", "files", "own", "at"}: the user's materials as last read
_now = time.monotonic  # (tests: a clock they drive)


def _card_files():
    """The files of FreeCAD's User library, with when they were written: ((path, time, size), ...)."""
    import FreeCAD as App

    found, folders = [], [os.path.join(App.getUserAppDataDir(), "Material")]
    while folders:
        try:
            with os.scandir(folders.pop()) as inside:
                for one in inside:
                    if one.is_dir():
                        folders.append(one.path)
                    else:
                        about = one.stat()
                        found.append((one.path, about.st_mtime_ns, about.st_size))
        except OSError:
            continue
    return tuple(sorted(found))


def user_entries():
    """The user's own materials (Manage Materials > New Material), from FreeCAD's User
    library: {"key": "user:<uuid>", "label", "freecad", "look", "group": "My Materials",
    "uuid"}. A material made from a library one looks like it.

    Every entry(key) of one of them asks for this list: opening Physical Material in a design of 100 bodies read
    the whole library 83 times, its Cancel 100 times. It is kept for a moment, until a card's file changes."""
    now, files = _now(), None
    if _ROWS and now - _ROWS["at"] < KEPT_S and _ROWS["own"] == len(_OWN_MADE):
        files = _card_files()
        if files == _ROWS["files"]:
            return [dict(row) for row in _ROWS["rows"]]
    files = _card_files() if files is None else files
    rows = _read_user_entries()
    if rows is None:
        return []
    _ROWS.update(rows=rows, files=files, own=len(_OWN_MADE), at=now)
    return [dict(row) for row in rows]


def _read_user_entries():
    """user_entries() from FreeCAD's library; None: it cannot be read."""
    rows = []
    try:
        manager = _manager()
        for uuid, mat in manager.Materials.items():
            if mat.LibraryName != USER_LIBRARY or uuid in _DELETED:
                continue
            full = manager.getMaterial(uuid)
            if str(getattr(full, "Directory", "")).replace("\\", "/").strip("/") == OWN_FOLDER:
                continue  # one of Fission 180's own library rows: listed with the library
            rows.append(
                {
                    "key": USER_PREFIX + uuid,
                    "label": full.Name,
                    "freecad": full.Name,
                    "look": _look_of_parent(getattr(full, "Parent", "")),
                    "base": _base_of_parent(getattr(full, "Parent", ""))[0],
                    "group": tr("My Materials"),
                    "uuid": uuid,
                }
            )
    except Exception:
        return None
    return sorted(rows, key=lambda r: r["label"].lower())


_DELETED = set()  # user materials deleted this session (FreeCAD keeps them in its cache)


def _look_of_parent(uuid):
    return _base_of_parent(uuid)[1]


def _base_of_parent(uuid):
    """(library key, look key) of the library material a user's material was made from."""
    for row in LIBRARY:
        mat = library_material(row[2])
        if mat is not None and uuid and mat.UUID == uuid:
            return row[0], row[3]
    for key, made in _OWN_MADE.items():  # a copy of one of Fission 180's own rows
        if uuid and made.UUID == uuid:
            return key, entry(key)["look"]
    return DEFAULT_KEY, "plastic_grey"


def material_of(row):
    """FreeCAD's material for an entry (library or the user's own), or None."""
    if row is None:
        return None
    if row.get("uuid"):
        try:
            return _manager().getMaterial(row["uuid"])
        except Exception:
            return None
    if row.get("own"):
        try:
            return _own_material(row)
        except MaterialError:
            raise
        except Exception:
            return None
    return library_material(row["freecad"])


def taken_names():
    """The names a new material cannot have: the ones the lists show (the library's and the
    user's own). FreeCAD's library also has colour-only cards called Brass, Gold, Steel...
    that no list shows: counting them said "There is already a material called Brass" with
    no Brass anywhere to be seen (book parity report)."""
    names = {row["label"].lower() for row in user_entries()}
    names.update(row[1].lower() for row in LIBRARY)
    names.update(row[1].lower() for row in OWN)
    return names


def copy_values(values):
    """The values typed for a material of the user's own, checked: {property: number on the
    card}; a value left empty stays the base material's. MaterialError says what is wrong."""
    out = {}
    for prop, _unit, label, low, high, _model, scale in COPY_VALUES:
        text = (values or {}).get(prop)
        if text is None or str(text).strip() == "":
            continue
        try:
            number = typed_number.number(str(text).strip())
        except ValueError as exc:
            raise MaterialError(tfmt("{label}: {error}", label=label, error=str(exc))) from None
        if number != number or number in (float("inf"), float("-inf")):
            raise MaterialError(tr("{label} is a number.", label=label))
        if prop == "PoissonRatio":
            if not low <= number <= high:
                raise MaterialError(tr("Poisson's Ratio is from 0 to 0.5."))
        elif low >= 0.0 and not low < number <= high:
            raise MaterialError(tr("{label} must be more than 0 (at most {high}).", label=label, high="%g" % (high,)))
        elif not low <= number <= high:
            raise MaterialError(tr("{label} is from {low} to {high}.", label=label, low="%g" % (low,), high="%g" % (high,)))
        out[prop] = number / scale
    # (no rule between yield and ultimate: FreeCAD's own cards have yield above ultimate for PLA
    # and PET, so such a rule refused Edit a Copy of them with their own values)
    return out


def _set_values(mat, typed):
    """Write checked values (copy_values) on a FreeCAD material, adding the model each
    belongs to (a parent's models are not carried over)."""
    rows = {row[0]: row for row in COPY_VALUES}
    for prop, number in typed.items():
        _name, unit, _label, _low, _high, model, _scale = rows[prop]
        try:
            if not mat.hasPhysicalModel(model):
                mat.addPhysicalModel(model)
        except Exception:
            pass
        mat.setPhysicalValue(prop, ("%r %s" % (number, unit)).strip())


def box_value(key, prop, row=None):
    """A value of a material as the copy's box shows it (COPY_VALUES' scale), or None. `row`: as value_of."""
    for name, unit, _label, _low, _high, _model, scale in COPY_VALUES:
        if name == prop:
            value = value_of(key, prop, unit, row)
            return None if value is None else value * scale
    return None


# What a design in inches shows of a material (as Properties does): unit -> (its unit, factor)
INCH_VALUES = {
    "g/cm^3": ("lb/in^3", 0.0361272920),
    "GPa": ("ksi", 145.0377377),
    "MPa": ("ksi", 0.1450377377),
}


def shown_value(number, unit, doc=None, digits=4):
    """A material's value (in `unit`) as a design shows it: "7.9 g/cm³", in inches
    "0.285 lb/in³"."""
    from . import design_units

    if unit in INCH_VALUES and design_units.design_is_inch(doc):
        unit, factor = INCH_VALUES[unit]
        number = number * factor
        if number >= 1000.0:
            return "%s %s" % (typed_number.counted(float("%.*g" % (digits, number))), unit)
    return ("%.*g %s" % (digits, number, unit)).strip().replace("^3", "³")


MAX_DENSITY = 1000.0  # g/cm^3 (osmium, the densest metal, is 22.6)


def _checked_density(value):
    """A density typed (g/cm^3) as a number, or MaterialError. ("nan" and "1e400" are numbers
    to Python: a body made of such a material had no mass or an endless one.)"""
    try:
        number = typed_number.number(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise MaterialError(tr("The density is a number in g/cm³ ({error})", error=str(exc))) from None
    if number != number:
        raise MaterialError(tr("The density is a number in g/cm³."))
    if number <= 0:
        raise MaterialError(tr("The density must be more than 0 g/cm³."))
    if number > MAX_DENSITY:
        raise MaterialError(tr("The density can be at most {max_density} g/cm³.", max_density="%g" % (MAX_DENSITY),))
    return number


def create_user_material(name, base_key, density, values=None):
    """Manage Materials > New Material, Physical Material > Edit a Copy: a material of the
    user's own, made from a library one (`base_key`) with its own name and density (g/cm^3),
    and the mechanical `values` typed ({property: text}, COPY_VALUES: what Simulation reads),
    kept in FreeCAD's User library (so FreeCAD's own tools see it too). Returns its key."""
    name = (name or "").strip()
    if not name:
        raise MaterialError(tr("Give the new material a name."))
    if any(c in name for c in '\\/:*?"<>|'):
        raise MaterialError(tr("A material's name cannot have \\ / : * ? \" < > |."))
    if name.lower() in taken_names():
        raise MaterialError(tr("There is already a material called {name}.", name=name))
    density = _checked_density(density)
    copy_values(values)  # (a wrong value says so before anything is made)
    base = material_of(entry(base_key))
    if base is None:
        raise MaterialError(tr("Pick the material it is based on."))
    manager = _manager()
    mat = manager.inheritMaterial(base.UUID)
    mat.Name = name
    try:
        if not mat.hasPhysicalModel(DENSITY_MODEL):
            mat.addPhysicalModel(DENSITY_MODEL)  # not every parent's model is carried over
    except Exception:
        pass
    mat.setPhysicalValue("Density", "%r g/cm^3" % density)
    _set_values(mat, copy_values(values))
    manager.save(USER_LIBRARY, mat, "%s/%s.FCMat" % (USER_FOLDER, name), saveAsCopy=True)
    _refresh(manager)
    for row in user_entries():
        if row["label"] == name:
            return row["key"]
    raise MaterialError(tr("{name} was saved but FreeCAD does not list it.", name=name))


def user_material_file(row):
    import FreeCAD as App

    return os.path.join(App.getUserAppDataDir(), "Material", USER_FOLDER, row["label"] + ".FCMat")


def delete_user_material(key):
    """Remove one of the user's own materials from the User library (bodies made of it keep
    it in their design). False when it is not one of the user's."""
    row = entry(key)
    if row is None or not row.get("uuid"):
        return False
    path = user_material_file(row)
    if os.path.isfile(path):
        os.remove(path)
    _DELETED.add(row["uuid"])
    _refresh()
    return True


def card_values(key, row=None):
    """{property: value as typed (COPY_VALUES' units)} of the values a material's card has."""
    out = {}
    for prop, *_rest in COPY_VALUES:
        value = box_value(key, prop, row)
        if value is not None:
            out[prop] = round(value, 9)
    return out


def _typed(values):
    return {prop: repr(float(v)) for prop, v in (values or {}).items() if v is not None}


def update_user_material(key, density, values=None, dialog_doc=None):
    """Physical Material > Edit on a material of the user's own: its card (the same one, the
    same id) gets the new density and values, so every design that uses it has them; the
    bodies of the open designs that are made of it take them in one undo step each ("Edit
    Material"), and keep them in their design (_remember_user_material). dialog_doc: the
    design whose open dialog made the edit: there it is part of the dialog's step (Cancel
    takes it back). Returns the bodies changed."""
    row = entry(key)
    if row is None or not row.get("uuid"):
        raise MaterialError(tr("Only a material of your own can be edited (make a copy first)."))
    density = _checked_density(density)
    typed = copy_values(values)
    _write_card(row, density, typed)
    return _give_again(row, dialog_doc)


def _write_card(row, density, typed):
    manager = _manager()
    mat = manager.getMaterial(row["uuid"])
    try:
        if not mat.hasPhysicalModel(DENSITY_MODEL):
            mat.addPhysicalModel(DENSITY_MODEL)
    except Exception:
        pass
    mat.setPhysicalValue("Density", "%r g/cm^3" % density)
    _set_values(mat, typed)
    manager.save(
        USER_LIBRARY,
        mat,
        "%s/%s.FCMat" % (USER_FOLDER, row["label"]),
        overwrite=True,
        saveAsCopy=False,
    )
    _refresh(manager)


def _give_again(row, dialog_doc=None):
    """The bodies of the open designs made of `row` take its card again (one undo step per
    design)."""
    import FreeCAD as App

    changed = []
    mat = _manager().getMaterial(row["uuid"])
    for doc in App.listDocuments().values():
        users = [b for b in bodies.list_bodies(doc) if key_of(b) == row["key"]]
        if not users:
            continue
        own = doc is not dialog_doc and not getattr(doc, "HasPendingTransaction", False)
        if own:
            doc.openTransaction("Edit Material")  # no-tr
        try:
            for body in users:
                body.ShapeMaterial = mat
                for step in body.Group:
                    try:
                        if "ShapeMaterial" in step.PropertiesList:
                            step.ShapeMaterial = mat
                    except Exception:
                        pass
                _remember_user_material(body, row)
                changed.append(body)
        finally:
            if own:
                transactions.close(doc)
    return changed


def cards_follow_undo(doc):
    """After an undo, a redo or a cancelled dialog: a material of the user's own whose values the design's bodies
    keep differently from its card (an Edit undone) gets its card back as the design has it,
    so the mass and Simulation follow the undo too."""
    import json

    seen = set()
    for body in bodies.list_bodies(doc):
        text = getattr(body, USER_PROP, "") if USER_PROP in body.PropertiesList else ""
        if not text:
            continue
        try:
            made_of = (body.ShapeMaterial.UUID, body.ShapeMaterial.Name, text)
        except Exception:
            made_of = (body.Name, "", text)
        if made_of in seen:
            continue  # (looked at on another body: 100 bodies of one material read its card 100 times)
        seen.add(made_of)
        key = key_of(body)
        try:
            data = json.loads(text)
        except ValueError:
            continue
        row = entry(key) if key else None
        if row is None or not row.get("uuid") or row["label"] != data.get("name"):
            continue
        rho = density_of(key, row)
        kept = data.get("density")
        values = data.get("values") or {}
        same = kept is None or (rho is not None and abs(rho * 1e6 - kept) <= 1e-9 * max(1.0, kept))
        have = card_values(key, row)
        same = same and all(
            prop in have and abs(have[prop] - float(v)) <= 1e-9 * max(1.0, abs(float(v)))
            for prop, v in values.items()
        )
        if same:
            continue
        try:
            _write_card(row, kept if kept is not None else rho * 1e6, copy_values(_typed(values)))
        except Exception:
            continue


def favorites():
    """The keys of the favourite materials (Manage Materials), in the order they were added."""
    try:
        import FreeCAD as App

        text = App.ParamGet(DEFAULT_PREF).GetString(FAVORITES, "")
    except Exception:
        return []
    return [k for k in text.split(";") if k]


def set_favorite(key, on):
    import FreeCAD as App

    keys = [k for k in favorites() if k != key]
    if on:
        keys.append(key)
    App.ParamGet(DEFAULT_PREF).SetString(FAVORITES, ";".join(keys))


_CACHE = {}


def library_material(name):
    """FreeCAD's library material of this name, or None (cached)."""
    if name in _CACHE:
        return _CACHE[name]
    found = None
    try:
        import Materials

        manager = Materials.MaterialManager()
        for uuid, mat in manager.Materials.items():
            if mat.Name == name and mat.LibraryName == "System":
                found = manager.getMaterial(uuid)
                break
    except Exception:
        found = None
    _CACHE[name] = found
    return found


def available():
    """The library rows whose FreeCAD material exists here (Fission 180's own rows always
    do: they are made when first used), then the user's own."""
    found = [e for e in entries() if e.get("own") or library_material(e["freecad"]) is not None]
    return found + user_entries()


def search(text, rows=None):
    """The rows whose name or group has every word typed ("alu anod", "brass")."""
    rows = available() if rows is None else rows
    typed = str(text or "").replace(",", " ")
    return [r for r in rows if fits(typed, r["label"], r["group"])]


def _card_thermal(mat):
    """[conductivity, expansion] as FreeCAD's card gives them (None where it does not)."""
    out = []
    for _name, prop, unit, scale in THERMAL_PROPS:
        try:
            value = float(mat.getPhysicalValue(prop).getValueAs(unit)) * scale
            out.append(value if value == value else None)
        except Exception:
            out.append(None)
    return out


def _library_origin(mat):
    """(key, FreeCAD's card) of the library row a material is, or was made from as a copy; an
    own row's card is the one it is built on. (None, None): not from the library."""
    for _step in range(6):
        if mat is None:
            break
        if str(getattr(mat, "Description", "") or "") == OWN_MARK:
            for row in OWN:
                if row[1] == mat.Name:
                    return row[0], library_material(entry(row[2])["freecad"])
        for row in LIBRARY:
            if row[2] == mat.Name:
                return row[0], mat
        try:
            parent = str(getattr(mat, "Parent", "") or "")
            mat = _manager().getMaterial(parent) if parent else None
        except Exception:
            mat = None
    return None, None


def thermal_values(mat):
    """{"conductivity": W/m·K, "expansion": µm/m·K, None where the material has none} of a
    FreeCAD material: what its card says, a value typed on a copy, and THERMAL's for the
    library's materials whose card has none or another material's."""
    own = {row[0] for row in OWN}
    values = _card_thermal(mat)
    key, card = _library_origin(mat)
    if key is not None and (key in THERMAL or key in own):
        inherited = _card_thermal(card) if card is not None else [None, None]
        for k, (value, was, known) in enumerate(
            zip(values, inherited, THERMAL.get(key, (None, None)))
        ):
            if value is None or (was is not None and abs(value - was) <= 1e-6 * abs(was)):
                values[k] = known
    return {row[0]: value for row, value in zip(THERMAL_PROPS, values)}


def specific_heat(mat):
    """The specific heat (J/kg·K) of a FreeCAD material, None where it has none: as
    thermal_values, with SPECIFIC_HEAT."""

    def on_card(one):
        try:
            value = float(one.getPhysicalValue("SpecificHeat").getValueAs("J/kg/K"))
            return value if value == value and value > 0 else None
        except Exception:
            return None

    value = on_card(mat)
    key, card = _library_origin(mat)
    if key is not None and (key in SPECIFIC_HEAT or key in {row[0] for row in OWN}):
        was = on_card(card) if card is not None else None
        if value is None or (was is not None and abs(value - was) <= 1e-6 * was):
            value = SPECIFIC_HEAT.get(key)
    return value


def value_of(key, prop, unit, row=None):
    """A physical value of an entry in `unit` ("GPa", "MPa", "g/cm^3", "" for a plain
    number), or None. Fission 180's own rows answer from what is stated here; the others
    from FreeCAD's library card. `row`: entry(key) when the caller has it already (each entry
    reads the whole list of materials)."""
    row = entry(key) if row is None else row
    if row is None:
        return None
    for k, (_name, thermal, on_card, scale) in enumerate(THERMAL_PROPS):
        if prop == thermal and key in THERMAL and unit == on_card:
            value = THERMAL[key][k]
            return None if value is None else value / scale
    if row.get("own"):
        return own_value(row, prop)
    mat = material_of(row)
    if mat is None:
        return None
    try:
        if not mat.hasPhysicalProperty(prop):
            return None
        value = mat.getPhysicalValue(prop)
        number = float(value.getValueAs(unit)) if unit else float(value)
    except Exception:
        return None
    return None if number != number else number  # (nan: the card leaves it open)


def density_of(key, row=None):
    """kg/mm^3 of a library entry, or None. `row`: entry(key) when the caller has it already
    (a list of rows: no new scan of the user's materials for each one)."""
    row = entry(key) if row is None else row
    if row is not None and row.get("own"):
        return own_value(row, "Density") * 1e-6
    mat = material_of(row) if row else None
    if mat is None:
        return None
    try:
        return float(mat.getPhysicalValue("Density").getValueAs("kg/mm^3"))
    except Exception:
        return None


def key_of(body):
    """The library key of the body's material ("" when it is not one of the list)."""
    if _is_mesh(body):
        return _mesh_key(body)
    name = bodies.material_name(body)
    try:
        uuid = body.ShapeMaterial.UUID
    except Exception:
        uuid = ""
    if uuid == FREECAD_DEFAULT_UUID or not name or name == "Default":
        return ""
    for row in LIBRARY:
        if row[2] == name:
            return row[0]
    for row in OWN:  # one of Fission 180's own rows (made in the User library, by its name)
        if row[1] == name:
            if row[0] in _OWN_MADE and _OWN_MADE[row[0]].UUID != uuid:
                continue  # (a material of the user's own that has the same name)
            if _is_own(body):
                return row[0]
    for row in user_entries():
        if row["uuid"] == uuid:
            return row["key"]
    return ""


def _is_own(body):
    try:
        text = getattr(body, USER_PROP, "") if USER_PROP in body.PropertiesList else ""
        if text and '"own"' in text:
            return True
        return str(body.ShapeMaterial.Description) == OWN_MARK
    except Exception:
        return False


def default_key():
    """The material a body counts as until it is given one: Preferences > Material > Default
    physical material (Fusion's designs start in Steel)."""
    key = DEFAULT_KEY
    try:
        import FreeCAD as App

        key = App.ParamGet(DEFAULT_PREF).GetString("DefaultMaterial", DEFAULT_KEY) or DEFAULT_KEY
    except Exception:
        return DEFAULT_KEY
    return key if entry(key) is not None else DEFAULT_KEY


def _rule_key(body):
    """The material of the plastic rule the body's component follows (Fusion: the rule controls
    the component's material). A body made after the rule was assigned was weighed as Steel."""
    try:
        from . import components, plastic

        name = plastic.assigned_rule_name(body.Document, components.container_of(body))
        if not name:
            return None
        rule = plastic.find_rule(body.Document, name) or plastic.library_rule(name)
        key = plastic.material_key(rule)
        return key if key and entry(key) else None
    except Exception:
        return None


def _copied(body):
    """The body a linked copy repeats (None: no copy). A screw's copies are made before the
    screw has its material: they were listed as Steel (default)."""
    try:
        from . import instances

        return instances.source_body(body)
    except Exception:
        return None


def effective(body):
    """(label, density kg/mm^3) the body counts with: its material, or the default material
    (Steel unless the Preferences say otherwise) while it is still on FreeCAD's Default."""
    key = key_of(body)
    if key:
        return entry(key)["label"], density_of(key)
    name = bodies.material_name(body)
    try:
        uuid = body.ShapeMaterial.UUID
    except Exception:
        uuid = ""
    if uuid == FREECAD_DEFAULT_UUID or not name or name == "Default":
        original = _copied(body)
        if original is not None:
            return effective(original)
        ruled = _rule_key(body)
        if ruled:
            return entry(ruled)["label"], density_of(ruled)
        default = default_key()
        return tr("{material} (default)", material=entry(default)["label"]), density_of(default)
    return name, bodies.density(body)


def mass(body):
    """kg, from the effective material (None without a solid)."""
    label, rho = effective(body)
    if rho is None or not bodies.has_solid(body):
        return None
    from . import mass_exact

    return mass_exact.volume(body.Shape) * rho  # (FreeCAD's own: up to twice too much for a spring or a hose)


# A mesh body's Physical Material (Autodesk help, "Mesh properties reference": a mesh body has
# one): FreeCAD's mesh has no material property, so its library key is kept on the mesh step.
MESH_MATERIAL = "Fission180Material"


def _is_mesh(obj):
    return getattr(obj, "TypeId", "").startswith("Mesh::")


def owner_of(obj):
    """The body a pick belongs to that can have a material: a body, or a mesh body."""
    if _is_mesh(obj):
        from . import surface_analysis

        return surface_analysis._mesh_end(obj)
    return bodies.body_of(obj)


def meshes(doc):
    """The closed mesh bodies of the design: those that weigh something."""
    from . import mesh

    return [m for m in mesh.mesh_bodies(doc) if m.Mesh.isSolid()]


def _mesh_key(obj):
    """The material given to a mesh body: on its newest step, on one before it, or on the solid
    body its first step was made of (Tessellate, Volumetric Lattice)."""
    seen = set()
    while obj is not None and obj.Name not in seen:
        if bodies.is_body(obj):
            return key_of(obj)
        seen.add(obj.Name)
        key = getattr(obj, MESH_MATERIAL, "")
        if key and entry(key):
            return key
        obj = getattr(obj, "Source", None)
    return ""


def assign(body, key):
    """Make the body of this material (and give it the material's look)."""
    row = entry(key)
    if row is None:
        raise MaterialError(tr("Unknown material {material}.", material=repr(key)))
    if _is_mesh(body):
        from . import mesh_copies

        body = mesh_copies.original(body)  # (the linked copies are the same part)
        if MESH_MATERIAL not in body.PropertiesList:
            body.addProperty("App::PropertyString", MESH_MATERIAL, "Base", "Physical Material", 4)
        setattr(body, MESH_MATERIAL, key)
        return
    mat = material_of(row)
    if mat is None:
        raise MaterialError(tr("FreeCAD's material library has no {material}.", material=row["freecad"]))
    try:
        current = body.ShapeMaterial.UUID
    except Exception:
        current = None
    if current != mat.UUID:
        body.ShapeMaterial = mat
        for step in body.Group:  # every step, so a rolled-back marker shows it too
            try:
                if "ShapeMaterial" in step.PropertiesList and step.ShapeMaterial.UUID != mat.UUID:
                    step.ShapeMaterial = mat
            except Exception:
                pass
    appearance.set_material_look(body, appearance.find(row["look"]))
    _remember_user_material(body, row)


def _made_again(body, key):
    """assign() for a design that was opened: what it is made of does not change, so its steps are not to be computed
    again (every one of a body with such a material was, each time the design was opened)."""
    clean = [o for o in [body] + list(getattr(body, "Group", ())) if "Touched" not in o.State]
    assign(body, key)
    for obj in clean:
        obj.purgeTouched()


def body_name(body):
    """A body's name with its component's ("Body1 (Bracket)"): in an assembly every
    component's first body is called Body1."""
    try:
        from . import components

        part = components.container_of(body)
        if part is not None:
            return "%s (%s)" % (body.Label, part.Label)
    except Exception:
        pass
    return body.Label


USER_PROP = "Fission180UserMaterial"


def _remember_user_material(body, row):
    """A material of the user's own is only in that computer's User library: the body keeps
    its name, density and base in the design, so it can be made again where it is missing."""
    import json

    if row.get("own"):
        text = json.dumps({"name": row["label"], "own": row["key"]})
        bodies.add_prop(body, "App::PropertyString", USER_PROP, "Base", "", True)
        if getattr(body, USER_PROP) != text:
            setattr(body, USER_PROP, text)
    elif row.get("uuid"):
        rho = density_of(row["key"])
        text = json.dumps(
            {
                "name": row["label"],
                "density": rho * 1e6 if rho else None,
                "base": row.get("base"),
                "values": card_values(row["key"]),
            },
            sort_keys=True,
        )
        bodies.add_prop(body, "App::PropertyString", USER_PROP, "Base", "", True)
        if getattr(body, USER_PROP) != text:
            setattr(body, USER_PROP, text)
    elif USER_PROP in body.PropertiesList and getattr(body, USER_PROP):
        setattr(body, USER_PROP, "")


def restore_user_materials(doc, among=None):
    """A design opened where its bodies' own materials are not in the User library (another
    computer): they are made again from what the bodies keep, and given back. Returns the
    bodies fixed. `among`: only these bodies are looked at."""
    import json

    fixed = []
    for body in bodies.list_bodies(doc) if among is None else among:
        text = getattr(body, USER_PROP, "") if USER_PROP in body.PropertiesList else ""
        if not text:
            continue
        try:
            data = json.loads(text)
        except ValueError:
            continue
        name = data.get("name")
        if not name or bodies.material_name(body) == name:
            continue
        if data.get("own"):  # one of Fission 180's own library rows: made here on demand
            try:
                if entry(data["own"]) is not None:
                    _made_again(body, data["own"])
                    fixed.append(body)
            except Exception:
                pass
            continue
        key = None
        for row in user_entries():
            if row["label"] == name:
                key = row["key"]
        try:
            if key is None and data.get("density"):
                try:
                    key = create_user_material(
                        name,
                        data.get("base") or DEFAULT_KEY,
                        data["density"],
                        _typed(data.get("values") or {}),
                    )
                except MaterialError:  # (a value this version refuses: the density at least)
                    key = create_user_material(name, data.get("base") or DEFAULT_KEY, data["density"])
            if key is not None:
                _made_again(body, key)
                fixed.append(body)
        except Exception:
            continue  # it keeps FreeCAD's Default (counted as the default material)
    return fixed
