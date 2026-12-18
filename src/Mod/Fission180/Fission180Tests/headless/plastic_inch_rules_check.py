# SPDX-License-Identifier: LGPL-2.1-or-later
"""A plastic rule in inches drives every PLASTIC tool in millimetres (bug hunt round 2,
2026-12-18), in real FreeCAD without a window; run by
Fission180Tests/unit/test_plastic_inch_rules_freecad.py. Prints "inch rules OK|BAD <what>" and
"inch rules done <n>".

The library's "Default (in)": Thickness 0.08 in, Clearance 0.004 in, the other lengths as
expressions of the Thickness or plain inches. Assigned to a design: Shell's walls, thin
Extrude's walls, Rib / Web (0.6 x), Boss (its rule-linked sizes), Rest, Snap Fit, Lip and
Rule Fillet all start from the rule's values times 25.4 (worked out here from the rule's own
text), never from the bare inch numbers; a library rule in inches copied into the design and
read back is the same.
"""

DONE = []
IN = 25.4


def _print(ok, what):
    DONE.append(ok)
    print("inch rules %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(a, b, tol=1e-6):
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol


def main():
    try:
        _check()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s: %s" % (type(exc).__name__, exc))
    print("inch rules done %d" % len(DONE), flush=True)


def _check():
    import FreeCAD as App

    from fission180 import bodies, plastic, plastic_core
    from fission180 import plastic_boss_core, plastic_lip_core, plastic_rest, plastic_snap_core

    raw = plastic.library_rule("Default (in)")
    _print(raw is not None and raw["units"] == "in", "the library has Default (in) in inches")
    # by hand from the rule's own text: a plain number is inches, an expression is in the
    # Thickness (inches too), every length then times 25.4
    t_in = float(raw["thickness"])
    want = {}
    for key in plastic_core.LENGTH_FIELDS:
        value = plastic_core.evaluate_expression(raw[key], t_in)
        want[key] = value * IN
    doc = App.newDocument("InchRules")
    body = bodies.new_body(doc, "Body1")
    plastic.assign_rule(doc, "Default (in)")
    rule = plastic.rule_for_body(body)
    for key in ("thickness", "clearance", "nominal_radius", "reveal_height"):
        _print(_near(rule[key], want[key]), "the rule's %s in mm: %s (%s)" % (key, rule[key], want[key]))
    t, c = want["thickness"], want["clearance"]

    for tool, key, factor in (
        ("shell", "inside", 1.0),
        ("extrude", "wall_thickness", 1.0),
        ("rib", "thickness", 0.6),
    ):
        options = {key: 0.0}
        plastic.apply_defaults(options, body, tool)
        _print(_near(options[key], round(t * factor, 4), 1e-4), "%s %s: %s mm" % (tool, key, options[key]))

    sides = plastic_boss_core.default_options(rule)
    s1, s2 = sides["side1"], sides["side2"]
    _print(_near(s2["clearance"], c / 2.0, 1e-3), "Boss clearance per side: %s (%s / 2)" % (s2["clearance"], c))
    _print(_near(s1["root_radius"], want["nominal_radius"], 1e-3), "Boss root radius: %s" % s1["root_radius"])
    _print(_near(s2["rib_thickness"], 0.6 * t, 1e-2), "Boss rib thickness: %s" % s2["rib_thickness"])

    rest = plastic_rest.default_options(rule)
    _print(_near(rest["thickness"], t, 1e-4), "Rest thickness: %s" % rest["thickness"])

    snap = plastic_snap_core.defaults(rule)
    _print(_near(snap["thickness"], t, 1e-4), "Snap Fit thickness at root: %s" % snap["thickness"])
    _print(_near(snap["clearance"], c, 1e-4), "Snap Fit clearance: %s" % snap["clearance"])

    lip = plastic_lip_core.defaults(rule)
    _print(_near(lip["lip_width"], t / 2.0, 1e-4), "Lip width (Thickness / 2): %s" % lip["lip_width"])
    _print(_near(lip["lip_height"], want["reveal_height"], 1e-4), "Lip height (Reveal Height): %s" % lip["lip_height"])
    _print(_near(lip["clearance"], c, 1e-4), "Lip clearance: %s" % lip["clearance"])

    # Rule Fillet's radius: the rule's Nominal Radius
    options = {"radius": 0.0}
    plastic.apply_defaults(options, body, "fillet")
    _print(_near(options["radius"], round(want["nominal_radius"], 4), 1e-4), "Rule Fillet radius: %s" % options["radius"])

    # copied into the design (a design rule now) and read back: the same
    stored = plastic.find_rule(doc, "Default (in)")
    again = plastic_core.evaluated(stored)
    _print(_near(again["thickness"], t) and stored["units"] == "in", "the design's copy stays in inches")
    App.closeDocument(doc.Name)
