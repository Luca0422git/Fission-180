# SPDX-License-Identifier: LGPL-2.1-or-later
"""The materials and colours of a Partdown file as Fission's (no Qt)."""

from ..i18n import tr

# words of a material's name -> a row of Fission's library
SAME = [  # no-tr: begin
    ("stainless", "stainless"), ("304", "stainless"), ("316", "stainless"),
    ("6061", "aluminium_6061"), ("7075", "aluminium_7075"), ("5052", "aluminium_almg3"),
    ("aluminium", "aluminium"), ("aluminum", "aluminium"), ("cast iron", "cast_iron"), ("iron", "iron"),
    ("steel", "steel"), ("brass", "brass"), ("bronze", "bronze"), ("copper", "copper"), ("titanium", "titanium"),
    ("polycarbonate", "polycarbonate"), ("pmma", "acrylic"), ("acrylic", "acrylic"), ("abs", "abs"),
    ("asa", "abs"), ("petg", "pet"), ("pet", "pet"), ("pla", "pla"), ("pom", "acetal"), ("acetal", "acetal"),
    ("delrin", "acetal"), ("polypropylene", "polypropylene"), ("ptfe", "ptfe"), ("peek", "peek"), ("pvc", "pvc"),
    ("nylon", "nylon"), ("pa6", "nylon"), ("glass", "glass"), ("rubber", "rubber"), ("wood", "wood"),
    ("oak", "oak"), ("pine", "pine"), ("walnut", "walnut"), ("concrete", "concrete"),
]  # fmt: skip  # no-tr: end
# materials Fission has no row for: a material of the person's own is made from its nearest one
# (typical densities, g/cm3)
MADE = [("tpu", "TPU", "rubber", 1.21), ("fr4", "FR4", "fibreglass", 1.85), ("pa12", "PA12", "nylon", 1.01),
        ("cork", "Cork", "wood", 0.2)]  # fmt: skip
CLOSE = 0.03  # a stated density this near a library row's is that material


def rgb(text):
    """(r, g, b) from 0 to 1 of "#8a8f98"."""
    text = text.lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    return tuple(int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def words_of(name):
    return "".join(c if c.isalnum() else " " for c in name.lower()).split()


def nearest(name):
    """(library row or None, (label, density) of one to make or None) for a material's name."""
    words = words_of(name)
    for word, label, base, density in MADE:
        if word in words:
            return base, (label, density)
    for told, key in SAME:
        parts = told.split()
        if any(words[i : i + len(parts)] == parts for i in range(len(words))):
            return key, None
    return None, None


def _density(key):
    """g/cm3 of a library row."""
    from .. import material

    found = material.density_of(key)
    return found * 1e6 if found else None


def material_key(name, density=None):
    """(the key of Fission's material, a sentence when it is not the same one). `density` in g/mm3 as the file
    states it."""
    from .. import material

    base, make = nearest(name)
    stated = density * 1000.0 if density else None
    if base and make is None:
        have = _density(base)
        if stated is None or (have and abs(have - stated) <= CLOSE * stated):
            return base, None
    if stated is None and make is None:
        return None, tr("Fission has no material for this name; the part keeps the default one (Steel).")
    label = make[0] if make else name[:60]
    label = "".join(c for c in label if c not in '\\/:*?"<>|').strip().capitalize() if not make else label
    weight = stated or make[1]
    for row in material.available():
        if row["label"].lower() == label.lower():
            have = _density(row["key"])
            if have and abs(have - weight) <= CLOSE * weight:
                return row["key"], None
            label = "%s (%s)" % (label, ("%.3f" % weight).rstrip("0").rstrip("."))
    for row in material.available():
        if row["label"].lower() == label.lower():
            return row["key"], None
    key = material.create_user_material(label, base or "abs", weight)
    return key, None
