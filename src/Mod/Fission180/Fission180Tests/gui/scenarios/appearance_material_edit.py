# SPDX-License-Identifier: LGPL-2.1-or-later
"""A material of your own: thermal values on a copy, and editing it in place so every body
made of it changes (one undo step); Texture Map Controls from a body's row. Real input.

Body = box 0..40 x 0..30 x 10 (12000 mm3).

  T  The browser's right-click on the body > Texture Map Controls: the dialog opens on that
     body. Cancel.
  C  Physical Material, right-click Steel > Edit a Copy: Thermal Conductivity, Specific Heat
     and Thermal Expansion are offered with Steel's values. "Steel Warm", conductivity -1:
     refused; 40, specific heat 450, expansion 12 µm/m·K: made; its card holds 40 W/m·K,
     450 J/kg·K and 0.000012 1/K. A click on the body: it is Steel Warm. OK.
  E  Physical Material again, double-click Steel Warm under In This Design: it is edited in
     place (Edit, its name fixed, Apply). Density 2: Apply: the body weighs 24 g, the card
     says 2 g/cm3. OK. Ctrl+Z: the density as before, on the body and on the card; Ctrl+Y:
     2 again.
  X  Physical Material, Edit Steel Warm, density 3, Apply, Cancel: 2 again, card too.
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
ON = V(20, 15, 10)
state = {}


def body():
    return s.bodies()[0]


def panel():
    p = s.panel()
    return p if p is not None and p.title == "Physical Material" else None


def mass_g():
    from fission180 import material

    kg = material.mass(body())
    return None if kg is None else kg * 1000.0


def warm_key():
    from fission180 import material

    keys = [r["key"] for r in material.user_entries() if r["label"] == "Steel Warm"]
    return keys[0] if keys else None


def card_density():
    from fission180 import material

    rho = material.density_of(warm_key())
    return None if rho is None else rho * 1e6


def near(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol * max(1.0, abs(b))


# -- T ---------------------------------------------------------------------------------------------
def t_menu():
    h.fit()
    h.click_empty()
    tree, pos = t.row_point(body().Label)
    h.check("the body's menu has Texture Map Controls", w.right_click(tree.viewport(), pos, "Texture Map Controls"))
    h.settle("the dialog to open")


def t_open():
    p = s.panel()
    h.check(
        "Texture Map Controls opened on the body",
        p is not None and p.title == "Texture Map Controls" and p.body is body(),
        p and p.title,
    )
    h.task_button("Cancel")


# -- C ---------------------------------------------------------------------------------------------
def c_open():
    h.click_empty()
    s.menu("MODIFY", "Physical Material")


def c_copy():
    p = panel()
    item = p.item_for("Steel") if p is not None else None
    if h.check("Steel listed", item is not None):
        w.right_click(p.library.viewport(), p.library.visualItemRect(item).center(), "Edit a Copy")


def c_thermal():
    from fission180 import material

    p = panel()
    boxes = getattr(p, "copy_values", {}) if p is not None else {}
    names = ("ThermalConductivity", "SpecificHeat", "ThermalExpansionCoefficient")
    if not h.check("thermal values are offered", all(n in boxes for n in names), sorted(boxes)):
        return
    want = material.shown_value("steel", "ThermalConductivity")
    h.check(
        "with Steel's",
        want is not None and boxes["ThermalConductivity"].text() and near(float(boxes["ThermalConductivity"].text()), want, 1e-4),
        (want, boxes["ThermalConductivity"].text()),
    )
    k.type_field(p.copy_name, "Steel Warm")
    k.type_field(boxes["ThermalConductivity"], "-1")
    w.click(p.copy_create)


def c_refused():
    p = panel()
    h.check("a conductivity below 0 is refused", "Thermal Conductivity" in p.message.text(), p.message.text())
    k.type_field(p.copy_values["ThermalConductivity"], "40")
    k.type_field(p.copy_values["SpecificHeat"], "450")
    k.type_field(p.copy_values["ThermalExpansionCoefficient"], "12")
    w.click(p.copy_create)


def c_made():
    from fission180 import material

    p = panel()
    key = warm_key()
    if not h.check("Steel Warm made", key is not None and p.message.text() == "", p.message.text()):
        return
    h.check("card: 40 W/m·K", near(material.value_of(key, "ThermalConductivity", "W/m/K"), 40.0))
    h.check("card: 450 J/kg·K", near(material.value_of(key, "SpecificHeat", "J/kg/K"), 450.0))
    h.check("card: 0.000012 1/K", near(material.value_of(key, "ThermalExpansionCoefficient", "1/K"), 12e-6, 1e-9))
    h.click(ON)


def c_given():
    from fission180 import material

    h.check("the body is Steel Warm", material.key_of(body()) == warm_key(), material.key_of(body()))
    state["rho"] = card_density()
    state["mass"] = mass_g()
    h.check("its mass from the card", near(state["mass"], 12.0 * state["rho"], 1e-6), (state["mass"], state["rho"]))
    h.task_button("OK")


# -- E ---------------------------------------------------------------------------------------------
def e_open():
    h.click_empty()
    s.menu("MODIFY", "Physical Material")


def e_double():
    p = panel()
    items = [p.design.item(i) for i in range(p.design.count())]
    found = [i for i in items if i.data(0x0100) == warm_key()]
    if h.check("Steel Warm is under In This Design", bool(found), [i.text() for i in items]):
        w.double_click(p.design.viewport(), p.design.visualItemRect(found[0]).center())


def e_edit():
    p = panel()
    if not h.check("edited in place", p.copy_box.isVisible() and p.copy_box.title() == "Edit" and p.copy_create.text() == "Apply", p.copy_box.title()):
        return
    h.check("its name is fixed", p.copy_name.isReadOnly() and p.copy_name.text() == "Steel Warm")
    k.type_field(p.copy_density, "2")
    w.click(p.copy_create)


def e_applied():
    p = panel()
    h.check("applied", p.message.text() == "" and not p.copy_box.isVisible(), p.message.text())
    h.check("the body weighs 24 g", near(mass_g(), 24.0), mass_g())
    h.check("the card says 2 g/cm3", near(card_density(), 2.0), card_density())
    h.check("one body changed", "1 body" in p.note.text(), p.note.text())
    h.task_button("OK")


def e_undo():
    s.undo()


def e_undone():
    h.wait_for(lambda: near(card_density(), state["rho"]), "the card to follow the undo")
    h.check("Ctrl+Z: the density as before", near(mass_g(), state["mass"]), mass_g())
    s.redo()


def e_redone():
    h.wait_for(lambda: near(card_density(), 2.0), "the card to follow the redo")
    h.check("Ctrl+Y: 2 again", near(mass_g(), 24.0), mass_g())


# -- X ---------------------------------------------------------------------------------------------
def x_open():
    h.click_empty()
    s.menu("MODIFY", "Physical Material")


def x_edit():
    p = panel()
    item = p.item_for("Steel Warm")
    if h.check("Steel Warm in the library", item is not None):
        w.right_click(p.library.viewport(), p.library.visualItemRect(item).center(), "Edit")


def x_three():
    p = panel()
    k.type_field(p.copy_density, "3")
    w.click(p.copy_create)


def x_cancel():
    h.check("3 for now", near(mass_g(), 36.0), mass_g())
    h.task_button("Cancel")


def x_back():
    h.wait_for(lambda: near(card_density(), 2.0), "the card to follow the cancel")
    h.check("Cancel: 2 again", near(mass_g(), 24.0), mass_g())


def cleanup():
    from fission180 import material

    key = warm_key()
    if key:
        material.delete_user_material(key)


h.run(
    "appearance_material_edit",
    [s.new_design("MaterialEdit")]
    + s.box_steps("box", (0, 0, 40, 30), 10, V(6, -6, 0))
    + [
        t_menu,
        t_open,
        c_open,
        c_copy,
        c_thermal,
        c_refused,
        c_made,
        c_given,
        e_open,
        e_double,
        e_edit,
        e_applied,
        e_undo,
        e_undone,
        e_redone,
        x_open,
        x_edit,
        x_three,
        x_cancel,
        x_back,
        cleanup,
    ],
    paced_by="state",
)
