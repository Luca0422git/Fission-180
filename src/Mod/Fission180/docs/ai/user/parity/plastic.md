<!-- A copy of docs/fission180/parity/plastic.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: the PLASTIC tab, part 1 (rules, Boss, Rest, Rule Fillet)

Built in wave 6 on branch `sf/plastic-1` (2026-10-23). Part 2 (Snap Fit, Lip, Design Advice)
is `parity/plastic-2.md`. Code in `src/Mod/Fission180/fission180/`:

| File | What |
|---|---|
| `plastic_core.py` | the rule contract (fields, library, expressions in `Thickness`); plastic-1 added `MATERIAL_KEYS`, `MATERIALS`, `LABELS`, `describe()` |
| `plastic.py` | where a design keeps its rules (`PlasticRules` object), assignment per component, `default_for`; plastic-1 added the user library (`library_rules`, `save_library_rule`, `delete_library_rule`, `default_rule_name`, `set_default_rule`), `is_used`, `unique_name`, `material_key`, `apply_material`, `plastic_components`, `TOOL_DEFAULTS` and `apply_defaults` |
| `plastic_rules_ui.py` | Assign Plastic Rule, Manage Plastic Rules, Rule Fillet (commands and dialogs) |
| `plastic_boss_core.py` | the Boss's settings (no FreeCAD: defaults, rule links, checks, rib angles) |
| `plastic_boss.py` | the Boss's geometry and its step `Fission180::Boss` (one per side) |
| `plastic_boss_ui.py` | the Boss dialog and command |
| `plastic_boss_fastener.py` | the Boss's screws (Fastener > Create Component), step `Fission180::BossFastener` |
| `plastic_rest.py`, `plastic_rest_ui.py` | the Rest's geometry, step `Fission180::Rest`, dialog and command |
| `ai/ops/plastic_ops.py` | golden / AI steps `sf_plastic_rule`, `sf_boss`, `sf_boss_fastener`, `sf_rest` |
| `tools/fission180/icons_plastic.py` | icons `pl_assign`, `pl_manage`, `pl_boss`, `pl_rest`, `pl_rule_fillet` (original artwork) |

The rule defaults go into the existing dialogs by one guarded line each:
`shell_ui.py`, `draft_ui.py`, `rib_ui.py` (Rib and Web), `extrude_ui.py`
(`plastic.apply_defaults(options, body, tool)`, which does nothing for a body whose component
has no rule), and one more line at each dialog's OK (`plastic.remember_links(feature, tool)`)
links the values that are the rule's. The browser's Document Settings get a "Plastic Rule: <name>" row (the active
component's rule; a click opens Assign Plastic Rule), through the settings-row hook sm-forming
added to `browser_ui.py` / `browser_core.py` (merged from `sf/sm-forming`).

## Behaviour spec (with sources)

Sources: `docs/fission180/dev/research/fusion-plastic.md` and its critic pass (in the
scratchpad copy `research/plastic.md`, section "Critic pass"). **A** = Autodesk (help pages
SLD-SETUP-PLASTIC-RULES, SLD-BOSS, SLD-CREATE-SOLID-FROM-SKETCH, the Fusion blog posts on
plastic rules and bosses, the July 2022 What's New, the Fusion API reference: `PlasticRule`,
`BossFeatureInput`, `BossFeatureSideInput`, the enum pages and the official Boss sample),
**F** = forum / tutorial, **G** = Fission 180's guess (nothing found; Luca's screenshots can
settle it).

### Plastic rules

| Fusion | Fission 180 | Src |
|---|---|---|
| PLASTIC > SETUP holds Assign Plastic Rule and Manage Plastic Rules | Same, SETUP first on the tab, Assign as the big button | A (panel), G (place) |
| A rule is assigned to a component, never to a single body | Same: the component's `Fission180PlasticRule` (the root: `PlasticRules.RootRule`); a body follows its component | A |
| The Assign dialog: pick the component (browser or canvas), the rule from In This Design / Library; a row opens to show its values | Same: a component list (the design and every component), a click on a body or component in the canvas / browser picks its component, two lists whose rows open to every value | A |
| Picking a library rule copies it into the design | Same (`assign_rule`); when the design already has a rule of that name the component takes the design's copy (library edits never change a design silently) | A (copy), G (same name) |
| The rule's material becomes the component's physical material | Same for the materials Fission 180's library has (ABS, PC, PP, Nylon, Acetal, Acrylic, PLA, PETG); PC/ABS, HIPS, HDPE, PBT and TPE have none yet: the dialog says the bodies keep theirs | A, G (mapping) |
| Manage Plastic Rules: two lists, a pencil to edit, New, Copy, Delete, Set As Default (library) | Same as buttons under the lists (New, Edit, Copy, Delete, Copy to Library, Copy to Design, Set As Default); Edit opens the rule's fields under the lists (not a second window) | A, G (buttons) |
| Edit Plastic Rule fields: Name, Units (fixed once made), Material, Thickness, Draft Angle, Nominal Radius, Reveal Height, Clearance, Thickness Range min / max, Thickness Variation, Minimum Draft Angle, Knife Edge Threshold | Same fields; lengths may be expressions in Thickness ("Thickness / 2"), a bare number is in the rule's units; switching a new rule's Units converts its plain numbers (2 mm becomes 0.0787 in; QA pass) | A, G (conversion) |
| Thickness must lie in the thickness range; the default library rule and a rule in use cannot be deleted | Same, each refusal said in the dialog | A |
| Editing a design rule (or giving the component another rule) updates the features that use it | Boss and Rest values that came from the rule follow it (linked until typed over; golden `plastic_rule_edit_moves_boss`). A Shell, Draft, Rib / Web or thin Extrude whose value was the rule's when its dialog was OK'd is linked too (`plastic.remember_links`, one line at each dialog's OK) and follows the rule (`plastic.follow`); a value typed over, or a formula, is left alone | A, G (links) |
| The library: Fusion ships base rules in metric and imperial and several resins | Fission 180's own library (16 rules: Default mm / in, ABS, PC, PC/ABS, PP, PA66, POM, HIPS, HDPE, PBT, PMMA, TPE, FDM PLA / PETG); values checked against the research table (unit test) | A (existence), G (values) |
| The library is the user's (cloud) | The user's own rules and the default choice are kept in Fission 180's settings (`Mod/Fission180/Plastic`), the built-in ones always there (an edited built-in rule replaces it) | G |
| Not a timeline step | Same (the assignment is an undo step) | G |
| The rule shows with the component (tooltip / property view) | A "Plastic Rule: <name>" row under Document Settings (the active component's), a click opens Assign; the component's property `Fission180PlasticRule` | G |

### Rule defaults in the repeated SOLID commands

| Command | Field | Rule value | Src |
|---|---|---|---|
| Shell | Inside / Outside thickness | Thickness | A |
| Draft | Angle (and the second side's) | Draft Angle; a rule without draft (0 deg: FDM PLA / PETG) leaves Draft its own angle, and a linked Draft keeps its angle (Draft refuses 0, and a Draft set to 0 silently stops drafting; QA) | A (Draft uses the rule), G (field, the 0 case) |
| Rib, Web | Thickness | 0.6 x Thickness | A (uses the rule), G (factor) |
| Extrude (thin) | Wall thickness (both sides) | Thickness | A (Extrude uses the rule), G (field) |
| Fillet, Rule Fillet | Radius | Nominal Radius (Rule Fillet only) | G |
| Boss | drafts, wall, root radius, rib thickness and draft, clearance | Draft Angle, 0.6 x Thickness, Nominal Radius, Clearance / 2 per side | A (`thickness`, `taperAngle` are rule references), G (mapping) |
| Rest | Thickness, Draft Angle | Thickness, Draft Angle | G |

A design without a rule opens every SOLID dialog exactly as before (checked in
`plastic_rules`). The PLASTIC-only tools (Boss, Rest, Rule Fillet) use the library's default
rule when the component has none, and say so in the dialog; a Boss or Rest made that way
keeps those values (a later change of the library's default never changes the design) and
follows a rule once its component gets one (QA pass).

### Boss (PLASTIC > CREATE)

| Fusion | Fission 180 | Src |
|---|---|---|
| Points: sketch points of one sketch on the parting plane | Same (click a point; a sketch picked before or clicked in the browser gives all its points); points of two sketches are refused | A |
| (brief) a point on a face | A click on a flat face puts a point sketch on that face and raises the parting plane 3 x the screw (a standoff); more clicks on the same face add points; another face is refused | G |
| Side 1 = head side along the sketch's normal, Side 2 = thread side against it; Flip swaps them | Same | A |
| Each side finds the nearest visible solid body along its direction; a side with no body is left out | Same (the dialog lists the two bodies); a point with no body on either side is refused | A |
| Participant bodies may be given (else found) | Side 1 Body / Side 2 Body boxes: Auto, or click the box then a body (in the view or the browser); a picked body the side's direction does not meet is refused in the dialog; the box's x goes back to Auto; Flip moves a picked body to the other box (it stays on its side of the plane) | A (API `participantBodies`), G (boxes) |
| Offset Position moves the parting face along the normal | Same, with a blue arrow and its value box | A |
| One feature per side, joined into its body | One `Fission180::Boss` step per side in its body ("Boss 1", "Boss 2" in the timeline); both share the settings, editing either opens the one dialog | A |
| Shape: Blank / Constant Diameter (Constant Thickness "not supported yet") | Blank and Constant Diameter; Constant Thickness is offered as a Fission 180 extra, labelled so | A (critic C1) |
| Hole Type Simple / Counterbore / Countersink; the head side always goes through; the thread side Through / From Bottom (a floor) / From Top (a depth) | Same; head side's counterbore / countersink open from the outside face, its floor "material under the head" above the tip; thread side's at the tip | A |
| Diameter, draft (wider towards the root), hole diameter and draft, major diameter and depth, countersink angle (90) | Same | A |
| Major Draft Angle (the counterbore wall's draft) | Same, the wall widening to the counterbore's mouth (either side); 0 by default (a plain counterbore the screw head fits), not linked to the rule; a Major Tip Radius on a drafted counterbore is refused with the reason (added by the QA pass; golden `plastic_boss_major_draft`) | A (field), G (default 0) |
| Alignment Step None / In / Out with diameter, depth, draft | Same. Defaults: Side 1 In with a recess of Side 2's diameter + 2 x clearance (Fusion's sample sizes the recess to the mate's diameter), Side 2 Out of its own diameter (its tip carried on 1 mm - clearance into the recess) | A (critic C8), G (clearance, Out) |
| Offset Clearance pulls each side's tip back from the parting face | Same (rule Clearance / 2 per side) | A, G (default) |
| Root Radius, Tip Radius, Hole Start / End Radius, Major Tip / Root Radius, Alignment Tip / Root Radius | Same (root: the rule's Nominal Radius; the others 0); the hole's start radius rounds its mouth (a simple hole; the head side's hole at the tip), the end radius its blind bottom; the counterbore's mouth and floor corner; the recess's mouth and floor corner, or the spigot's top edge and foot (a spigot narrower than the tip). Made as exact revolved rounds or fillets of the cutting tools, so they cannot fail on the part | A, G (defaults) |
| Ribs per side: Quantity, Total Angle (360), Rotation from the sketch X, Thickness, Draft, Outer Draft, Length from the axis or To Next, Step Offset, a Chamfer (angle, size) or Fillet top corner; a To Next rib is web-shaped | Same; the Side 1 / Side 2 check boxes switch ribs on (Fusion's rib shape None = no ribs) | A (critic C2, CP.2 #6) |
| Each rib's extent: By Length / To Next / Suppressed (`setRibExtent`) | Each Rib: one list per rib (up to 12), for all the side's points; a changed side-wide Extent resets them | A, G (all points) |
| Fastener: Create Component (a screw at every boss, in a component of its own), Head Type, Drive, Thread Form, Length, material / finish text | Create Component with Head Type Pan / Round / Flat (countersunk) / Hex / Hex Washer and Length (0 = Auto: 0.5 mm short of the pilot hole's bottom); the head sits on the counterbore's floor (fitting it with 0.25 mm all round: a hex head's corners too, QA), in the countersink, or on the outside face; the screws follow the boss (editing them opens the boss) | A (section), G (sizes) |
| Defaults from the screw size (Thread Diameter) | M3 by default: head side clearance hole d + 0.4, outer 2.5 d + 2.5, counterbore 2 d + 0.5, material under the head = Thickness; thread side pilot 0.8 d, outer 2.5 d, floor Thickness / 2; changing the Thread Diameter re-sizes both sides | G |

### Rest (PLASTIC > CREATE)

| Fusion | Fission 180 | Src |
|---|---|---|
| A closed sketch profile and a body; the profile becomes a flat face, material removed where the body bulges past it and added where it lies below, Thickness and draft | Same: what lies past the sketch plane inside the profile is cut; a plate Thickness thick under the flat face, side walls Thickness thick (drafted, wider towards the body) down to the old wall; in a shelled part the old wall inside the walls is removed (even wall, the inside open), in a solid part the pedestal is solid | A (outcome), G (construction) |
| Flip | Turns the inside round (default: the side of the part's centre of mass); a profile that lies over nothing is refused in the dialog | G |
| The body | Body box: Auto (the body the profile lies over; the sketch's own body first) or picked (click the box, then the body); the dialog says where it builds | A (a body is an input), G (box) |
| Thickness / draft from the rule | Same, linked until typed over; a blue arrow drags the thickness. The dialog says the rule ("Plastic rule: <name>", or the default "(default; no rule assigned)"); the linked values come from the rule of the body the rest builds in, and an edit shows the values it is built with now (a rule edited since) | G |

### Rule Fillet (PLASTIC > MODIFY)

| Fusion | Fission 180 | Src |
|---|---|---|
| A Fillet type (Fillet / Rule Fillet / Full Round Fillet), not a plastic command | The PLASTIC MODIFY menu's Rule Fillet entry opens Fission 180's Fillet dialog already in its Rule Fillet type (everything else is the Fillet dialog of `fillet_sets.py`) | A (critic C3) |
| Radius | The rule's Nominal Radius | G |

## Tests

| Kind | Name | What |
|---|---|---|
| Scenario | `plastic_rules` (67 checks) | Assign (lists, values, library rule copied, material), undo / redo, Shell / Draft / Rib / thin Extrude open with the rule's values, Manage (edit with a refused range, Save, in-use and default rules not deleted, New, Copy, Set As Default, Esc drops design changes), a component's own rule picked by clicking its body, Rule Fillet's type and radius, save and reopen |
| Scenario | `plastic_boss` (58 checks) | enclosure and lid, Boss waits, points from the sketch's browser row, both sides' volumes by hand, ribs turned 45, rib 2 suppressed and back, a too wide hole refused (OK waits), OK, undo / redo, edit from the timeline with Flip then Esc, a second Boss cancelled with Esc, save and reopen |
| Scenario | `plastic_boss_face` (30 checks) | Boss and Rest in an empty design (nothing opens), a boss by clicking the floor (point sketch, standoff by hand), a second point, a body picked for Side 1 that its direction does not meet (refused) then back to Auto, another face refused, OK, undo |
| Scenario | `plastic_boss_fastener` (23 checks) | Create Component: a Fastener component with pan-head screws (volume by hand, clear of the lid), Hex and Round heads, OK, edit and untick (the component goes), undo, save and reopen |
| Scenario | `plastic_rest` (39 checks) | a shelled half pipe, Rest waits, a click in the profile, the pedestal by hand, the Body box (picked, then Auto), thicker wall, Flip refused, OK, undo / redo, edit from the timeline and Esc, save and reopen |
| Golden | `plastic_boss_enclosure` | both sides, counterbore and alignment, no drafts / fillets: exact |
| Golden | `plastic_rest_cylinder` | a solid pedestal on a round bar |
| Golden | `plastic_rule_boss_wall` | a rule edited to 2.5 mm drives a Constant Thickness boss |
| Golden | `plastic_rule_edit_moves_boss` | editing the rule after the boss moves it |
| Golden | `plastic_boss_fastener` | the enclosure's bosses with their pan-head screws (exact) |
| Golden | `plastic_boss_hole_radii` | the pilot holes' mouth and bottom rounded (Pappus, exact) |
| Golden | `plastic_boss_ribs_each` | four square ribs per boss, the second suppressed (exact) |
| Golden | `plastic_boss_blends` | counterbore tip / root, recess and spigot tip radius (Pappus, exact) |
| Golden | `plastic_boss_alignment_roots` | the recess's floor corner and a narrow spigot's foot rounded (Pappus, exact) |
| Golden | `plastic_rest_cut` | a rest whose plane lies below a round bar's crown: only cuts (exact; QA pass) |
| Golden | `plastic_boss_major_draft` | the enclosure's counterbores drafted 5 deg (frustum by hand, exact; QA pass) |
| Scenario | `plastic_qa_rules` (QA pass) | an empty design (Assign gives the default rule and is no timeline step, Ctrl+Z; Manage opens and Esc; Rule Fillet says it needs a solid); a Shell made with the rule follows a reassigned rule, Ctrl+Z puts both back; Assign names the design's copy of a library rule it already holds; Manage: an edit the Shell follows at once, Esc drops both; rename a rule (still assigned, browser row renamed), Ctrl+Z; a new rule switched to inches converts its numbers; a Draft linked to PP 1.5 mm keeps its angle when FDM PLA (no draft) is assigned, a new Draft then opens with its own 1 deg, ABS moves the linked Draft to 1 deg and makes the part ABS, Ctrl+Z (PLA, 1.5 deg) / Ctrl+Y; the browser row's right-click menu opens Manage |
| Scenario | `plastic_qa_tools` (QA pass) | Boss on a face, the blue Offset Position arrow dragged 3 mm up (the standoff grows), then Esc (no step, no point sketch left); a Rest with the rule's 1 deg draft (flat 20 x 12 face), its thickness arrow pulled out 1 mm (thicker, unlinked from the rule), Esc; a Rest OK'd, the library's default set to ABS 1.5 mm (the rest keeps its 2 mm, also recomputed), then PMMA 2.5 mm assigned: the Rest follows, its edit says the rule and shows 2.5; a boss saved and reopened: edit from the timeline, Offset 1 (moves), Major Draft Angle 5 (frustum by hand), a rounded drafted mouth refused, OK, Ctrl+Z; the default ribs switched on at the enclosure's bosses (the rib ends by the walls left square, said), a Flat fastener head on the counterbore refused, Pan, OK; PMMA assigned after reopen: the boss follows, its edit shows the rule's root radius 1.25; Side 1 Body picked (the lid) then Flip: the lid moves to the Side 2 box, no error; the lid in a component of its own (placed by the component) with PMMA 2.5 mm, the enclosure with no rule: each side found, built and shown with its own rule (volumes by hand), OK, Ctrl+Z |
| Unit | `test_plastic_core.py` (25) | the library against the research table, inch rules, expressions, refusals, describe, materials; Boss defaults, rule links, refusals, rib angles; the PLASTIC tab's wiring |

**Sloped and curved walls** (2026-12-22, `plastic_walls`): a boss, its ribs and its screw end on
the wall itself: the shank goes on to the wall's inside face and no further, From Bottom keeps the
floor at its thinnest, a countersink, a counterbore and the screw's seat clear the wall's highest
point, and the root radius is built there too. Checked by `headless/plastic_walls_check.py`.

## Known gaps (not built, with the reason)

- **Boss fastener details**: Round Washer and Oval heads, Drive Type,
  Thread Form and Thread Angle, the material and finish text, and a modelled thread (the
  screw is plain; Fusion carries the thread cosmetically). Fusion's fastener has no API
  (critic CP.2 #10) so the sizes are Fission 180's.
- **Boss blends not built**: the rib outer fillet and a separate rib base fillet (the ribs'
  base takes the root radius), rounds at a countersink's mouth, and an alignment root radius
  on a spigot as wide as the boss's tip (there is no corner; refused with the reason).
- **Per-rib extent per point**: Fusion sets each rib of each point; Fission 180 sets each rib
  once for all the side's points (Each Rib).
- **A rib ending within the root radius of a wall**: OpenCASCADE cannot round the base of
  that rib's end (StdFail_NotDone; each of those edges fails alone, every other root edge
  rounds). Since the QA pass the boss is built with those rib ends left square and the dialog
  says so ("N rib ends next to a wall are left square: ... shorten the ribs, turn them, or
  run them To Next"); before, the whole boss was refused, and the default ribs of a boss
  10 mm from the case's edge (7.75 mm long, 0.25 mm short of the inside wall) hit it. If the
  rest still cannot be rounded the dialog refuses as before. Fusion rounds them.
- (built 2026-12-22, `headless/plastic_walls_check.py`) **A Rest where the wall bulges past the
  Rest's plane** gets side walls in that pocket: before, its hole ran into the hollow part and a
  strip of wall hung inside. **A Web's free ends** are carried on to the wall at every height: at
  a leaning or curved wall they left a gap of up to 1.1 mm.
- **Rest clearance** (Inventor's Rest has one; Fusion's is unconfirmed) and a drafted rest on a
  profile with holes (refused with the reason: set the draft to 0).
- **Boss and Rest values in Change Parameters**: not listed (a rule-linked value would
  override a number typed there); edit them in their dialogs.
- **Rule links of steps made before the rule was assigned**: only values that were the
  rule's at the dialog's OK follow it (Fusion links the parameter when the dialog opens).
- **Thicken and Emboss defaults**: Thicken lives in the SURFACE builders' files (surface-3
  owns them); Emboss has no draft in Fusion either (critic C4) and its depth mapping is a
  guess. Not wired.
- (built 2026-12-18, fix/ki-sheetmetal-plastic) **Rib / Web draft and base fillet**: the Rib
  and Web dialogs have Draft Angle (the rule's draft by default, linked to the rule like the
  thickness), Pull Direction (a plane or flat face; empty: from the part to the curve), Flip
  Pull, Thickness At Bottom / Top and Fillet Radius (where it meets the part; 0 by default,
  Fusion's API default). See sweep-loft-rib.md.
- **Configurations' plastic rule table**: not built (Fission 180 has no configurations).
- **Rules of nested components** (QA pass): a rule assigned to a component gives its
  material, and its rule links, to the bodies of its sub-components that have no rule of
  their own, but `default_for` / `rule_for_body` of such a body give no rule (no
  inheritance). Fusion's behaviour for sub-components is not documented.

## QA pass (sf/plastic-1-qa, 2026-10-23)

Fixed (each with a scenario path, a golden model or a unit test):

- A rule without draft (FDM PLA / PETG, 0 deg) drove Draft to 0: Draft opened at 0 (which it
  refuses) and a Draft linked to the rule silently stopped drafting (valid, the undrafted
  volume). Draft now keeps its own angle then (`plastic.usable`).
- Boss / Rest edits showed the values stored when they were made, not the rule's values they
  are built with after a rule edit or reassignment (root radius 1.0 shown, 1.25 built). A new
  boss's root radius was clamped to T / 2 in the dialog while the step used the nominal
  radius.
- A Boss or Rest in a component without a rule re-read the library's default rule at every
  recompute: Set As Default in the user's library (a setting, not the design), or the file
  opened on another computer, re-sized them. They now keep the values they were made with
  until the component gets a rule.
- Rest did not say which rule it used and took the active body's rule rather than the rule
  of the body it builds in. A boss whose two bodies are in components with different rules
  showed one rule's values for both sides (each side now shows its own, both rules named).
- Major Draft Angle (A-api, the counterbore wall's draft) was neither built nor listed as a
  gap: built (0 by default).
- Flip with a body picked in a Side box kept the body on the side number, so it was looked
  for on the wrong side of the plane (an error): the pick now stays on its side of the plane.
- The default ribs of a boss 10 mm from the case's edge refused the whole boss (their ends,
  0.25 mm from the wall, cannot be rounded by OpenCASCADE): those rib ends are left square,
  said in the dialog.
- Fastener: a Hex / Hex Washer head was 6 mm across flats in a 6.5 mm counterbore, its
  corners cutting 0.2 mm into the wall (the screw collided with the part): sized across its
  corners now. A Flat (countersunk) head on a counterbore's floor or the outside face sank
  22-26 mm3 into the part: a Flat head now needs Side 1's Hole Type Countersink (refused
  with the reason).
- Rules: refusals named the internal keys ("nominal_radius: ..."); a Thickness typed as
  "Thickness / 2" said "unknown name 'Thickness'"; switching a new rule's Units kept the
  numbers (2 mm became 2 in), converted now (G); Assign showed the library's values for a
  library rule the design already holds under that name, while the component takes the
  design's copy (it says so now).
- Tests: the harness's `prepare()` resets the user's plastic library and default rule
  (`plastic.reset_for_tests()`), so a scenario after a failed plastic one in a CI shard
  (plastic-2's too) starts from the built-in default.

New tests: scenarios `plastic_qa_rules` and `plastic_qa_tools`, golden models
`plastic_boss_major_draft` and `plastic_rest_cut`, four unit tests. Every builder scenario,
the plastic golden models, the unit tests, `--only base` and the shared dialogs' scenarios
pass after the fixes.

## Findings while building

- FreeCAD 1.1.4: `Shape.removeSplitter()` on a boolean result can change the shapes the result
  was made from (their shared sub-shapes): a `base.cut(...).fuse(...).removeSplitter()`
  turned `base`'s volume from 9198 to 21463. `plastic_boss` and `plastic_rest` work on
  `base.copy()`.
- FreeCAD 1.1.4: PartDesign Thickness with Join = Intersection (Fission 180's Shell Type Sharp)
  returns a half pipe unshelled but "Valid" (no error, same volume); Join = Arc (Rounded)
  shells it. This is a Shell problem outside the plastic area (`shell_ui` / `shelling.py`):
  a silent wrong result to fix (refuse, or fall back to Rounded with a note).
  Fixed by fix-shell-sharp (2026-10-23): the Shell dialog refuses Sharp there with the reason
  (`shell_draft_qa_sharp`).

## Journey pass (sf/journey-pl, 2026-10-23)

A whole enclosure built with real input across every PLASTIC tool (scenarios
`journey_plastic`, `journey_plastic_rule`; session log `sessions/journey-plastic.md`). Fixed:

- A Rest on a flat wall of a shelled box (an offset plane in front of the wall) filled the
  box: the profile's shadow also crossed the far wall, whose inside face looked like the outer
  skin, so the rest's walls ran through the whole part (+1717 mm3 instead of about 312). Only
  the first layer of material along the rest's direction is used now
  (`plastic_rest._first_layer`).

## Bug hunt (fix/hunt-plastic, 2026-12-18)

The PLASTIC tab driven as a beginner meets it (real input; speed, knife-edge and thickness
readings were another session's). Fixed, each with a test that fails on the old code:

- **Enter did nothing in Assign Plastic Rule and Manage Plastic Rules** with the pointer over
  the 3D view (every other dialog finishes with it): `preview.EnterFinishes` (scenario
  `plastic_hunt_rules` K2, K4).
- **Renaming the library's default rule** (Manage > Edit, a new name) kept both rules and left
  the default on the old name (it could not be deleted, being the default):
  `plastic.rename_library_rule` moves the default first (`plastic_hunt_rules` K5).
- **Sizes in millimetres in an inch design**: the Boss, Rest, Snap Fit, Lip and Design Advice
  messages (and Design Advice's issue rows) said "the hole (25.40 mm) must be smaller than the
  outer diameter (10.00 mm)" for a 1 in hole typed in a box that shows inches. Their labels
  now give a message's lengths in the design's units (`design_units_core.mm_texts_in`,
  `Panel.DESIGN_UNIT_TEXTS`; `plastic_hunt_inch`, unit `test_design_units_core`).
- **Values past what fits were refused, not held** (Luca's rule, `value_limits`): a Lip Width
  wider than the wall (plastic-2.md, Lip) and a Rest thickness that leaves no room inside its
  profile ("The profile is too small for this thickness"): both now stop at the largest that
  fits, arrow or typed, with the usual note (`plastic2_lip`, `plastic_hunt_rest`).

Checked and fine (no change): the whole existing PLASTIC suite on develop (16 scenarios);
Ctrl+Z in both rule dialogs cancels them (nothing assigned, a saved rule edit undone, the
part kept); Rib (and Web, same code) takes 0.6 x the rule's thickness, follows a rule edit,
Ctrl+Z / Ctrl+Y, shows the followed value in its edit, and follows a rule edit after save /
reopen (`plastic_hunt_rib`); inch rules are converted to mm before they drive a step.

## Bug hunt, round 2 (fix/hunt-plastic-2, 2026-12-18)

- **The Boss's and the Snap Fit's values past what fits are held**, no longer refused: a
  typed diameter, depth, radius or rib size of the Boss, its Offset Position arrow, and the
  Snap Fit's Beam Length, Catch Length, Catch Depth... stop at the largest (smallest) value
  that fits, with the usual note ("Side 1 Hole Diameter: 20 mm does not fit: limited to 6.49
  mm"). `plastic_hold.Holder` runs `value_limits.search` over a quick check: the Boss's
  `check_options` and `side_shapes` (the walls, the hole's depth and floor, the radii
  against their walls; no booleans), the Snap Fit's `validate`. The Boss's root fillet and
  its Offset Position are judged by the preview's own build: when that fails, the value is
  searched with whole builds (`build_shape`, 6 s budget, "about" past it) and held there; a
  drag going on past it stops at once. A refusal stays where no value but none fits (a
  rounded mouth on a drafted counterbore: said why). Scenario `plastic_hunt_holds` (40).
- **Checked and fine**: Design Advice's readings on a moulded part against hand values, with
  the rule in mm and in inches (`advice_readings_check`: 2 mm walls and boss read 2.000, a
  1.2 mm rib 1.200 on all its faces, the floor under a pad 6.000, one knife edge at exactly
  30 degrees, the box's own edges and the wedge's concave foot not; 0.4-0.7 s for the part);
  an inch rule drives every PLASTIC tool in mm (`plastic_inch_rules_check`: Shell, thin
  Extrude, Rib / Web, Boss, Rest, Snap Fit, Lip, Rule Fillet).
- **Uncertain (Fusion)**: the rule's Knife Edge Threshold changes nothing in Design Advice: a
  knife edge is "a wedge thinner than the threshold one threshold in" (research 4.x), which
  is the fixed angle 2 atan(1/2) = 53.13 degrees whatever the threshold. Fusion's own use of
  the field could not be read.

