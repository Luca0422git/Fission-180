# SPDX-License-Identifier: LGPL-2.1-or-later
"""Replace an appearance across the design, Remove Appearance Override from the browser, and a
material of your own with the stiffness and strength Simulation uses (Fusion: drag a library
appearance onto one under In This Design to replace it everywhere; the material editor edits a
copy's mechanical values). Real input.

Body1 = box 0..40 x 0..30 x 10; Body2 = box 60..90 x 0..20 x 15.

  R  Appearance: Oak on Body1, Walnut on Body2, OK. Appearance again, "Cherry" dragged from
     the library onto Oak under In This Design: Body1 is Cherry, Body2 still Walnut, In This
     Design lists Cherry and no Oak. OK. Ctrl+Z: Oak again; Ctrl+Y: Cherry.
  O  Appearance, Faces: a face of Body1 "Leather, brown", OK. The browser's right-click on
     Body1 > Remove Appearance Override: its Appearance and its face's are gone (the default
     look shows). Ctrl+Z: both back.
  M  Physical Material, right-click Steel > Edit a Copy: the copy's Young's Modulus, Poisson's
     Ratio, Yield and Ultimate Tensile Strength are offered with Steel's values. "Steel Stiff",
     150 GPa, yield 300, ultimate 250: refused (below the yield); ultimate 400: made. Its card
     holds them, and Simulation reads 150 000 MPa and 300 MPa from it. Cancel.
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
ON_1 = V(20, 15, 10)
ON_2 = V(75, 10, 15)
FRONT_1 = V(20, 0, 5)
state = {}


def body(n):
    return s.bodies()[n]


def key_of(n):
    from fission180 import appearance

    return ((appearance.get(body(n))["body"]) or {}).get("key")


# -- R ---------------------------------------------------------------------------------------------
def r_open():
    h.fit()
    h.click_empty()
    k.open_appearance()


def r_oak():
    k.drop_look("Oak", ON_1)


def r_walnut():
    k.drop_look("Walnut", ON_2)


def r_ok():
    h.task_button("OK")


def r_check():
    h.check("Body1 Oak, Body2 Walnut", (key_of(0), key_of(1)) == ("wood_oak", "wood_walnut"), (key_of(0), key_of(1)))
    k.open_appearance()


def r_replace():
    p = k.panel()
    item = k.library_item("Cherry")
    target = k.design_item("Oak")
    if not h.check("Cherry in the library, Oak in the design", item is not None and target is not None):
        return
    p.library.scrollToItem(item)
    pos = p.design.visualItemRect(target).center()
    ok = k.drop_events(p.library.mimeData([item]), pos, widget=p.design.viewport())
    h.check("In This Design takes the drop", ok)
    h.settle("the replacement")


def r_replaced():
    h.check("Body1 is Cherry now", key_of(0) == "wood_cherry", key_of(0))
    h.check("Body2 still Walnut", key_of(1) == "wood_walnut", key_of(1))
    labels = k.design_labels()
    h.check("In This Design: Cherry, no Oak", "Cherry" in labels and "Oak" not in labels, labels)
    h.task_button("OK")


def r_undo():
    s.undo()


def r_undone():
    h.check("Ctrl+Z: Oak again", key_of(0) == "wood_oak", key_of(0))
    s.redo()


def r_redone():
    h.check("Ctrl+Y: Cherry", key_of(0) == "wood_cherry", key_of(0))


# -- O ---------------------------------------------------------------------------------------------
def o_open():
    h.click_empty()
    k.open_appearance()


def o_faces():
    b.choose(k.panel().apply_to, "Faces")


def o_leather():
    k.drop_look("Leather, brown", FRONT_1)


def o_ok():
    h.task_button("OK")


def o_menu():
    from fission180 import appearance

    data = appearance.get(body(0))
    h.check("Body1 has its Appearance and a face look", data["body"] is not None and len(data["faces"]) == 1, data)
    h.click_empty()
    tree, pos = t.row_point(body(0).Label)
    ok = w.right_click(tree.viewport(), pos, "Remove Appearance Override")
    h.check("the browser's menu has Remove Appearance Override", ok)
    h.settle("the override to go")


def o_removed():
    from fission180 import appearance

    data = appearance.get(body(0))
    h.check("its Appearance and its face's are gone", data["body"] is None and not data["faces"], data)
    groups, _t = k.pattern_drawn(body(0).Tip)
    h.check("no pattern drawn any more", groups == 0, groups)
    h.check("Body2 untouched", key_of(1) == "wood_walnut", key_of(1))
    s.undo()


def o_back():
    from fission180 import appearance

    data = appearance.get(body(0))
    h.check("Ctrl+Z: both back", (data["body"] or {}).get("key") == "wood_cherry" and len(data["faces"]) == 1, data)


# -- M ---------------------------------------------------------------------------------------------
def material_panel():
    p = s.panel()
    return p if p is not None and p.title == "Physical Material" else None


def m_open():
    h.click_empty()
    s.menu("MODIFY", "Physical Material")


def m_copy():
    p = material_panel()
    item = p.item_for("Steel") if p is not None else None
    if h.check("Physical Material lists Steel", item is not None):
        w.right_click(p.library.viewport(), p.library.visualItemRect(item).center(), "Edit a Copy")


def m_fields():
    from fission180 import material

    p = material_panel()
    if not h.check("Edit a Copy opens", p is not None and p.copy_box.isVisible()):
        return
    boxes = getattr(p, "copy_values", {})
    h.check("stiffness and strength are offered", sorted(boxes) == sorted(v[0] for v in material.COPY_VALUES), sorted(boxes))
    young = material.value_of("steel", "YoungsModulus", "GPa")
    h.check(
        "with Steel's values",
        young is not None and boxes and abs(float(boxes["YoungsModulus"].text()) - young) < 1e-3 * young,
        (young, boxes and boxes["YoungsModulus"].text()),
    )
    k.type_field(p.copy_name, "Steel Stiff")
    k.type_field(boxes["YoungsModulus"], "150")
    k.type_field(boxes["YieldStrength"], "300")
    k.type_field(boxes["UltimateTensileStrength"], "250")
    w.click(p.copy_create)


def m_refused():
    p = material_panel()
    h.check("an ultimate below the yield is refused", "below the Yield" in p.message.text(), p.message.text())
    k.type_field(p.copy_values["UltimateTensileStrength"], "400")
    w.click(p.copy_create)


def m_made():
    from fission180 import material, simulation

    p = material_panel()
    h.check("made", p.message.text() == "" and not p.copy_box.isVisible(), p.message.text())
    keys = [r["key"] for r in material.user_entries() if r["label"] == "Steel Stiff"]
    if not h.check("Steel Stiff is one of My Materials", len(keys) == 1, keys):
        return
    key = keys[0]
    h.check("its card: 150 GPa", abs((material.value_of(key, "YoungsModulus", "GPa") or 0) - 150.0) < 1e-6)
    h.check("its card: ultimate 400 MPa", abs((material.value_of(key, "UltimateTensileStrength", "MPa") or 0) - 400.0) < 1e-6)
    _name, props = simulation.card(material.material_of(material.entry(key)))
    h.check(
        "Simulation reads 150 000 MPa and a yield of 300 MPa",
        abs(props["youngs_mpa"] - 150000.0) < 1e-3 and abs(props["yield_mpa"] - 300.0) < 1e-6,
        props,
    )
    h.task_button("Cancel")


def m_cleanup():
    from fission180 import material

    for row in material.user_entries():
        if row["label"] == "Steel Stiff":
            material.delete_user_material(row["key"])


h.run(
    "appearance_material_replace",
    [s.new_design("Replace")]
    + s.box_steps("box", (0, 0, 40, 30), 10, V(6, -6, 0))
    + s.box_steps("box2", (60, 0, 90, 20), 15, V(66, -6, 0), new_body=True)
    + [
        r_open,
        r_oak,
        r_walnut,
        r_ok,
        r_check,
        r_replace,
        r_replaced,
        r_undo,
        r_undone,
        r_redone,
        o_open,
        o_faces,
        o_leather,
        o_ok,
        o_menu,
        o_removed,
        o_back,
        m_open,
        m_copy,
        m_fields,
        m_refused,
        m_made,
        m_cleanup,
    ],
    paced_by="state",
)
