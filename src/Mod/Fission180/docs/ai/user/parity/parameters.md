<!-- A copy of docs/fission180/parity/parameters.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity: parameters, formulas and units (wave 7, the book parity report)

Area: MODIFY > Change Parameters, every value box (dialog fields, sketch dimension boxes, the
boxes next to handles), the design's units. Files: `parameters_core.py` (reading what was
typed, no FreeCAD), `parameters.py` (the design side), `parameters_ui.py` (the dialog),
`parameters_complete.py` (names offered while typing), `design_units.py` (the units of a
design), the parsing of `taskui.DistanceField`, `preview.FormulaInput`, `blend_field.py`,
`sketch_mode.DimensionEditor`, `sketch_draw.Field`.

Source marks: **Autodesk** (help.autodesk.com, Autodesk blog / Learn, the Fusion API
reference), **Forum** (forums.autodesk.com), **Book** (the parity report quoting *Mastering
Autodesk Fusion*, 2nd ed.), **Guess**. autodesk.com is only readable through search excerpts
from the sandbox.

## What Fusion does

| # | Behaviour | Source |
|---|---|---|
| 1 | The Parameters dialog lists Favorites, User Parameters and Model Parameters; "+ User Parameter" opens Add User Parameter (Name, Unit, Expression, Value, Comment); a new user parameter appears under Favorites | Autodesk (help "Parameters reference", Learn "Sketch basics": "click + User Parameter ... Name box ... Set the Unit to mm ... Expression") |
| 2 | Any user or model parameter can be starred into Favorites; a model parameter named while modelling is added to Favorites by itself | Autodesk (blog "Mastering Fusion parameters") |
| 3 | A parameter has a unit (mm, in, deg, No Units...); "No unit" is a number | Autodesk (help "Unit types") |
| 4 | A number without a unit is in the document's default units ("6.25 ... interpreted based on whatever the default units are for the document") | Autodesk (API reference, `Parameter.expression`) |
| 5 | A unitless parameter used where a length is meant is rewritten by Fusion as `name * 1 in` (the document's unit) | Forum ("User Parameters set to No Units behave like they are set to units downstream") |
| 6 | The expression is kept and shown with units added (`9.00 in * 1.02`) | Book (report line 2158) |
| 7 | Function arguments are separated by `;` (`pow(expr1; expr2)`, `max(a; b)`) | Autodesk (help "Parameters reference"; Inventor's expression reference lists `max(expr1;expr2)`) |
| 8 | A parameter name is typed bare in any value box (`Head_Length`, `Support_Width/2`), with a list of matching names while typing; Enter fills the name | Autodesk (Learn "Sketch basics"), Book (report 1464) |
| 9 | Typing `width=30` in a sketch dimension or a feature input makes a parameter of that name; it is listed (favourite) and usable everywhere | Autodesk (blog "Mastering Fusion parameters": "type the parameter name ... e.g. width=30"; Learn video: "type a parameter name, the equals sign, and the value") |
| 10 | A dimension driven by a parameter or formula shows `fx:` before its value | Autodesk (Learn "Sketch basics": "fx preceding the value"), Forum |
| 11 | A user parameter that another parameter or a feature uses cannot be deleted ("Parameter deletion failed ... it is used in the expression of another parameter") | Forum (thread 8492871), Autodesk (API `UserParameter.deleteMe`) |
| 12 | Renaming a parameter updates every expression that names it | Guess (the dialog's Name cell is editable; expressions hold references) |
| 13 | The Parameters dialog is modal (a non-modal one is a feature request) | Forum (thread 12575090) |
| 14 | Model Parameters are grouped by component, then by feature / sketch, and shown in the document's units | Autodesk (help "Parameters reference") + Book (report 1657: an inch design should list inches) |
| 15 | The design's units are set per design (Document Settings > Units > Change Active Units, "Set as Default") and never change by themselves | Autodesk (help), Book (bug 2) |
| 16 | In an inch design the thread type offered first is an inch one (ANSI Unified) | Book (report 1674, 1991). Not checked against Autodesk's help |

## Where the report was wrong

- **Bug 3, "the expressions on later dimensions don't renumber".** FreeCAD does renumber them
  (`PropertyConstraintList::applyValues` > `SketchObject::constraintsRenamed`), but only
  formulas bound under the path `Constraints[n]`. Fission 180 bound them under
  `.Constraints[n]`; that spelling is computed the same but not matched by the renumbering.
  The fix is the spelling, not a renumbering of our own.
- **"Parametric dimensions show 53 mm, not fx".** Same cause: FreeCAD marks a parametric
  dimension with "(ƒx)" and a colour of its own, when the formula is bound under
  `Constraints[n]`. It never matched. Now it shows (after the value, not before it as in
  Fusion: the text is built in FreeCAD's C++).
- **Bug 2, "Ctrl+Z resets the units".** Undo is not the cause. Any rebuild of a Fillet or
  Chamfer that has a size per selection set (computed in a hidden throw-away document) wrote
  that document's units (the default, mm) into the active design, through FreeCAD's window
  code (`Gui::Document::slotChangePropertyEditor` > `MainWindow::setUserSchema`, which writes
  into the *active* document). Ctrl+Z, a Change Parameters edit and the chamfer's own OK all
  rebuild that step. A plain one-set chamfer does not use the hidden document, which is why
  it happened "after some Chamfer OKs" only.
- **Bug 1's fix, "connect to lambda: self.add_parameter()".** Right about the cause, but the
  dialog had a second, bigger fault the report could not see: its undo step was closed by
  FreeCAD as soon as the command that opened the dialog returned, so nothing done in it could
  be undone and Cancel put nothing back.
- **Bug 4, "stored as a Length".** Right. New length parameters are `App::PropertyDistance`;
  a length parameter of an older design takes a negative value as a formula (`-2.5 mm`).
- **"Typing Head_Diam = 8.5 should create a user parameter".** In Fusion it names the model
  parameter of that dimension (and stars it). Fission 180 makes a user parameter of that name
  and binds the dimension to it: the name works everywhere and is in Favorites, as in Fusion;
  the difference is where the value is then edited (Change Parameters, not the dimension).

## What Fission 180 does now

| # | Fusion | Fission 180 | Proof |
|---|---|---|---|
| 1 | + User Parameter | A real button with its words; Add User Parameter with Name, Unit, Expression, Value (live), Comment; refusals in red in the box | `book_params_dialog` A, B |
| 2 | Favorites | A star in front of every user and model parameter; a Favorites list on top; new user parameters are starred | `book_params_dialog` A, H |
| 3 | Units per parameter | mm, cm, m, in, ft, deg, rad, No Units; shown and typed in its own unit; the Unit cell is a drop-down | `book_params_dialog` E |
| 4-6 | Unitless numbers | `parameters_core.read`: numbers of a sum, of `min` / `max`, of a comparison take the kind of the other side; a formula without any unit takes the box's kind; the formula stored and shown has the units added | unit tests `test_parameters_read.py`; `book_params_dialog` C, D; `book_params_sketch` D |
| 7 | `;` | `;` and `,` both separate arguments (`max(10,20)` is two numbers; FreeCAD read 10.20); a decimal comma still works (`2,5`, `max(2,5; 3)`) | unit tests |
| 8 | Bare names, the list | Every value box; the list opens under the box (Down / Up choose, Enter or Tab fill, Esc closes) | `book_params_sketch` A, B; `book_params_fields` |
| 9 | `Name = value` | In a sketch dimension box, a dialog field, a box next to a handle, a sketch tool's box: makes the user parameter (the box's kind, the design's unit), stars it, binds the value to it. An existing name is refused with what to do | `book_params_sketch` C, E; `book_params_fields` |
| 10 | `fx:` | FreeCAD's own "(ƒx)" mark after the value | by eye (`book_params_sketch-B-names.png`) |
| 11 | Delete in use | Refused in red with what uses it (other parameters, steps by their timeline names) | `book_params_dialog` G |
| 12 | Rename | Type over the name; every formula follows (`renameProperty`), the row keeps its place | `book_params_dialog` F |
| 13 | Modal | Modal, one undo step, Cancel puts everything back | `book_params_dialog` I |
| 3b | A unit changed while the parameter is used | A unit of the same kind (mm to in) only rewrites it; another kind (a length made an angle or a number) while a step or another parameter uses it is refused in red, naming what uses it, as Delete is (2026-12-18: the dialog took it and the Extrude using it broke without a word; **Guess**: Fusion's exact refusal text) | `book_params_dialog` G; headless `inspect_construct_hunt_check` B |
| 2b | A starred sketch dimension keeps its star | Favorites remember what a starred dimension is (its type and the curves it holds), so a constraint deleted before it no longer moves the star onto the next number (2026-12-18) | headless `inspect_construct_hunt_check` D |
| 14c | Model parameter names stay (Fusion's d-names) | A sketch's dimensions keep their names (d5, d6) when an earlier one is deleted (they went by place: d6 became d5); kept with the sketch (`sketch_dimension_names`: a hidden map against the dimension's type and curves), written when the sketch is opened and after each change in it, when Change Parameters opens and before the AI deletes constraints; a new dimension gets the next number; an old sketch keeps the names it showed. Fusion numbers d-names across the whole design; Fission 180 per sketch, as before (changing that would rename what older designs show). A dimension made again on the same curves gets its old name back (**Guess**) | scenario `measure_round_dimension_names` B, headless `inspect_construct_hunt_check` G |
| 11b | What uses a parameter | Named as the timeline names it: a construction plane's formula lives on its hidden helper ("Plane1 frame"), the refusals now say "Plane 1" | headless `inspect_construct_hunt_check` E |
| 14 | Model parameters | Grouped by step, in the design's units, including Offset Plane, Coil, Thread, Hole, patterns, primitives (every number a step shows) | `book_params_units` F; `parameters_check.py` |
| 14b | An inch design is inch everywhere | Sketch grid and snap from 1 in, drag steps 0.1 in, the adaptive layout grid in round inches, tooltips "Type a value (in)", limit notes in inches | `book_params_units` B, J; `test_design_units_core.py` |
| 15 | Units stay | `design_units.py` holds each design to its units | `book_params_units` (156 checks; fails without the guard) |
| 16 | Thread default | `design_units.design_is_inch(doc)` for the thread builder | see the session log |

Names: W, H, T, h, t, s, g, A, N... are fine as parameter names (FreeCAD reads them as units:
watt, henry, tesla, hour, tonne...; such a parameter is kept in a property called `F180_<name>`
that the person never sees). mm, cm, m, in, ft, deg, rad, pi and the function names stay
reserved.

## Still different from Fusion

- `Name = value` makes a user parameter, not a named model parameter (see above). Since
  sketch-c (wave 7) the sketch dimension that made the name keeps being it: a number or
  formula typed into it later sets the parameter (`sketch_named_dimensions.py`).
- The `fx` mark is "(ƒx)" after the value, not "fx:" before it (FreeCAD's C++ draws it).
- Model parameters have no names of their own (d1, d2...) that a formula could use; a sketch
  dimension can be named in FreeCAD's way (`Sketch.Constraints.name`), a feature's value as
  `Pad.Length`. Fusion's `d12` style is not built.
- (Closed by sketch-c, wave 7.) Every drawing box takes a bare parameter name or a
  formula: Fission 180's own boxes, and FreeCAD's Line / Circle / Rectangle boxes through
  a text box over them (`sketch_field_names.py`). (Closed 2026-12-18.) Any letter typed
  into an empty box starts a name, so `Width=5mm` makes the parameter there too (before, in
  FreeCAD's boxes, a letter that started no parameter ran as the tool key); a parameter
  made from a formula (`Hgt=Wid/2`) has its value at once (it read 0 until the next
  recompute, and a box refused it). Scenario `sketch_value_new_params`.
- (Closed 2026-12-18.) A value a sketch tool's box refuses (`Len=0mm`: "more than 0", a count
  or angle out of its limits) makes no parameter: the parameter and its value are one step
  (`parameters.read_typed(check=...)`), as in the dimension box, which already took its step
  back. Before, `Len` stayed and a second try said it already exists. Fusion's behaviour is
  not documented (**Guess**: Fusion makes nothing for a value it refuses). Headless
  `parameters_check.name_equals_refused_value`, scenario `sketch_value_new_params` R.
- (Closed 2026-12-18.) In a dialog (Fillet, Chamfer, Extrude, Shell, Move, Hole, the
  patterns... every box that takes `Name = value`), the parameter is made in the dialog's own
  undo step and follows its box: typed again after a refused value (a radius too big, a preview
  that cannot be built), `Name = other` gives it the new value (it said "already exists" and
  the box was stuck); OK keeps the ones a box still names or something uses and removes one a
  box made and then replaced (unused); Cancel removes every one the dialog made
  (`parameters.read_in_dialog` / `dialog_ended`, hooked in `taskui.Panel` and both
  end-of-step functions). Fusion's behaviour is not documented (**Guess**: Cancel makes
  nothing; a parameter made and then replaced in the same box stays out). Headless
  `parameters_check.name_equals_in_a_dialog`, scenario `params_dialog_made` (Fillet, Shell).
- Units Fusion also offers for a parameter (mass, time, area...) are not offered: mm, cm, m,
  in, ft, deg, rad and No Units are.
- A starred sketch dimension is remembered by its place in the sketch's list: delete a
  dimension before it and the star sits on the next one (a starred feature size or user
  parameter stays).
- A pattern of bodies takes a plain number as its quantity (FreeCAD cannot add bodies while
  it rebuilds; the modify builder's item).
- Joint offsets and other fields without a stored formula take a parameter's value when it
  is typed and do not follow it afterwards. (The Move dialog's values follow it since the
  known-issues pass of 2026-12-17, for bodies, copies, faces and captured moves of
  components. A move of components without Capture Position is no timeline step, in Fusion
  either: it takes the value once and its dialog lists no formula.)
- A length under 0.1 mm is written in µm by FreeCAD's value boxes (the "Standard" unit
  schema; the only schema that always writes mm would write pressure as kg/(mm*s^2)).
- `log` is the natural logarithm (FreeCAD's); `ln` is accepted too. Fusion's `log` is base 10
  (Inventor's is): type `log10` for that. `sin(30)` reads 30 as degrees (FreeCAD); Fusion
  wants `30 deg`.
