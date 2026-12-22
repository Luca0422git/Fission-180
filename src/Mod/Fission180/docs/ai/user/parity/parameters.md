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
| 17 | Every dimension and feature value is a model parameter named d1, d2... once, across the whole design (never reused, never renumbered); the name can be typed in any value box and in Change Parameters (`d6 * 2`) | Luca's brief (2026-12-18); Autodesk's help on model parameters (not readable from the sandbox, **Guess** for the details) |
| 18 | Opening a sketch and finishing it without a change does not ask to save | Luca's brief (2026-12-18); everyday use |
| 19 | A model parameter is renamed in Change Parameters by typing over its name; the formulas that use it follow. The dialog's model rows show what the size is (Parameter: Distance) and its name (Name: d7) | Luca's brief (2026-12-18); **Guess** for the column words |
| 20 | A Trim, Break or other change that would take away a dimension a formula uses is refused (or asked about) | Luca's brief (2026-12-18); **Guess**: whether Fusion refuses or asks, and its words |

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
| 14c | Model parameter names stay (Fusion's d-names) | Every model parameter has a d-name that stays: a sketch's dimensions (`sketch_dimension_names`: a hidden map against the dimension's type and curves) and every size of a step, an Extrude's distance, a fillet's radius, a pattern's quantity... (`model_names`: a hidden map on the object, by property). All numbers come from one counter for the design: one more than every number in use and every number of a deleted parameter (kept in the design's Meta), so none is given twice. The names are kept when a design is opened (an older design is not marked as changed for it), after each finished step, when a sketch opens and after each change in it, when Change Parameters opens and before the AI changes a sketch. A sketch of a design saved before names were kept keeps the names it showed (d + its place); its steps get the next numbers. A dimension made again on the same curves gets its old name back (**Guess**) | scenarios `measure_round_dimension_names` B, `dimension_names_steps` A, headless `inspect_construct_hunt_check` G, H, I |
| 17 | d-names in formulas | See "Model parameters named in formulas" below: `d6 * 2` and `d7 * 2` (an Extrude's distance) in every value box, in Change Parameters (user parameters and model parameters) and in the sketch's dimension boxes; shown back as typed; `Extrude.Length` typed FreeCAD's way still works and shows `d7`; a name two old sketches share is shown and typed `d6 (Sketch 2)`; deleting a dimension a formula names is refused | scenarios `dimension_names_formulas` B-E, `dimension_names_steps` B, headless `inspect_construct_hunt_check` H, I |
| 18 | A sketch only looked at | Finish Sketch puts back the design's "saved" state when nothing of it changed: FreeCAD counts opening a sketch as a change (it turns its own display settings: Show support, the grid, what it hides while the sketch is open), and keeping the dimension names did too, so closing the design asked to save (2026-12-18). The design is noted as it is (its undo steps, its objects and bodies' tips, the sketch's curves, dimensions, place and eye) when it has nothing unsaved, just before FreeCAD opens the sketch, when Fission 180's browser or timeline opens it (`sketch_ui.open_sketch`). A sketch opened by FreeCAD's own commands (the tree's double-click, Sketcher's Edit Sketch) still marks the design as changed: noting it from a view observer (`slotBeforeChangeObject`, as FreeCAD gives the sketch its TempoVis) was tried and taken out, it made FreeCAD fix every new view's Python type and Chamfer / Fillet lost `makeTemporaryVisible` (2026-12-18). `still_saved`, after the sketch closes (Finish Sketch or FreeCAD's Close), takes the mark off only when all of that is the same (FreeCAD's own "Sketch recompute" step aside) | scenario `dimension_names_formulas` A; `dimension_names_steps` D, E (the design's tab closed: no question, nothing written) |
| 19 | Rename a model parameter | Change Parameters' model rows: Parameter says what the size is (Distance, Vertical Dimension), Name its name (d7). Typing over the name renames it (`model_names.rename`): a name in use by another model parameter or by a user parameter, a unit or function name or a word that is no name is refused in red. Formulas hold where the value is (`Extrude.Length`, `Sketch.Constraints[5]`), so every formula that uses it shows the new name at once; Cancel takes it back | scenario `dimension_names_steps` B, headless `inspect_construct_hunt_check` I |
| 20 | Trim, Break and other tools | Every step made in an open sketch (Fission 180's tools and FreeCAD's) is looked at as it is committed (`sketch_mode.SketchSession._taken_away`): when it took away a dimension a formula uses, it is undone and the words say what uses it, as Delete says ("Trim: d1 is used by: the parameter Uses. Change those first."). FreeCAD often keeps a dimension on the curves left (a side deleted, a line broken, a circle trimmed into an arc): that is fine, and the dimension keeps its name (`parameters.carry_names`). The AI's sketch changes do the same | scenario `dimension_names_steps` C, headless `inspect_construct_hunt_check` I |
| 11b | What uses a parameter | Named as the timeline names it: a construction plane's formula lives on its hidden helper ("Plane1 frame"), the refusals now say "Plane 1" | headless `inspect_construct_hunt_check` E |
| 14 | Model parameters | Grouped by step, in the design's units, including Offset Plane, Coil, Thread, Hole, patterns, primitives (every number a step shows) | `book_params_units` F; `parameters_check.py` |
| 14b | An inch design is inch everywhere | Sketch grid and snap from 1 in, drag steps 0.1 in, the adaptive layout grid in round inches, tooltips "Type a value (in)", limit notes in inches | `book_params_units` B, J; `test_design_units_core.py` |
| 15 | Units stay | `design_units.py` holds each design to its units | `book_params_units` (156 checks; fails without the guard) |
| 16 | Thread default | `design_units.design_is_inch(doc)` for the thread builder | see the session log |

Since 2026-12-22 (`dev/hunt-reports/parameters-and-speed.md`): text parameters (`parameters_text.py`), `and` / `or` / `not` / `sign`
(`parameters_logic.py`), names with accents, and only the steps a changed parameter reaches are
computed (`params_recompute.py`). Proof: `parameters_parity_check.py`, `params_recompute_check.py`,
scenarios `params_text`, `params_more_boxes`.

Names: W, H, T, h, t, s, g, A, N... are fine as parameter names (FreeCAD reads them as units:
watt, henry, tesla, hour, tonne...; such a parameter is kept in a property called `F180_<name>`
that the person never sees). mm, cm, m, in, ft, deg, rad, pi and the function names stay
reserved.

## Model parameters named in formulas (2026-12-18)

What a formula holds. FreeCAD has no name for an unnamed sketch dimension, only its place:
`d6` is written into the formula as `Sketch.Constraints[5]` (`parameters.dimension_entries`
gives every dimension's name, its sketch and that spelling; `parameters_core.with_dimensions`
swaps the names for it before the formula is read, so units and kinds work as for a user
parameter). FreeCAD renumbers that reference in every formula of the design when a
constraint before it is deleted (checked: `Base.Constraints[5]` became `[4]`), so the formula
keeps naming the same dimension, and undo puts it back. A dimension that was given a name
(FreeCAD's constraint name: Change Parameters lists it by it) is typed by that name and also
spelled by its place (FreeCAD reads `Sketch.Constraints.h` as hours); FreeCAD rewrites the
reference to the name itself when a dimension is renamed. Shown back the other way
(`parameters_core.from_freecad`, with the formula's owner for a sketch's references to its
own dimensions): `Sketch.Constraints[5] / 3` reads `d6 / 3`. Saved and opened: the
reference is in the file, the names are kept with each sketch (14c), so both come back.

A step's size (an Extrude's distance d7, a fillet's radius, a pattern's quantity...) is
written into the formula as FreeCAD's own spelling of it (`Extrude.Length`; an offset plane's
`DatumPlane.AttachmentOffset.Base.z`; a coil's size as the property that holds it; a primitive's as a hidden number
that is the one its dialog shows, `Cylinder.Fission180Diameter`, not FreeCAD's radius), and shown
back by its name. `Extrude.Length` typed FreeCAD's way is the same formula, so it keeps working
and shows `d7`. A coil's size outside Change Parameters is shown in FreeCAD's spelling.

Which d6. New parameters get numbers nothing else uses (14c), so a name is the design's
own, as in Fusion. Sketches made before names were kept keep the names they showed, and two
of them can both show d6: then Change Parameters lists `d6 (Sketch 1)` and `d6 (Sketch 2)`
(the sketch as the timeline names it), a formula that says bare `d6` is refused in red with
the choices ("d6 is the name of a dimension in 2 sketches: type d6 (Sketch 1) or d6 (Sketch
2)."), and `d6 (Sketch 2)` is taken (with or without the space; the sketch's own label or
object name are accepted too). A formula written while d6 was the only one shows the
qualified form once a second d6 exists. A user parameter of the same name wins over a
dimension. Only formulas that hold a d-number or a word that is no parameter, unit or
function look the dimensions up (typing `10 mm` costs nothing).

Refusals. A dimension a formula names (a feature's value, a user parameter, another sketch's
dimension, another dimension of the same sketch) cannot be deleted: the sketch's Delete and
the AI's delete say "d6 is used by: Extrude 1, the parameter Area_Side. Change those first."
and delete nothing (as deleting a used parameter is refused, 11), also when the dimension
would go with a picked curve. A dimension worked out from itself (`d6` typed into d6's own
box, or through another value) is refused: "d6 cannot be worked out from itself, not even
through another value." (FreeCAD said "Constraints[5] reference creates a cyclic dependency").
A tool that takes a used dimension away with its curve is refused the same way (20): FreeCAD
alone points the formula at the next dimension without a word (checked: a parameter that used
the middle one of three dimensions took the third one's value) or leaves it broken.
"d6 (Sketch 3)" where Sketch 3 has no d6 says where d6 is.

## Still different from Fusion

- `Name = value` makes a user parameter, not a named model parameter (see above). Since
  sketch-c (wave 7) the sketch dimension that made the name keeps being it: a number or
  formula typed into it later sets the parameter (`sketch_named_dimensions.py`).
- The `fx` mark is "(ƒx)" after the value, not "fx:" before it (FreeCAD's C++ draws it).
- (Closed 2026-12-18.) Every model parameter's d-name works in formulas (`d6 * 2`, `d7 * 2`
  for an Extrude's distance, above). Two sketches made before names were kept can share a
  d-name, which Fusion never does: the formula must say which (`d6 (Sketch 2)`).
- (Closed 2026-12-18, 20.) Trim, Break and the other tools that take a dimension away with
  its curve are refused when a formula uses it, as Delete is. Only while the sketch is open
  in Fission 180 (or through the AI): a script, or FreeCAD's sketch editing with Fission 180's
  interface off, is not checked.
- (Closed 2026-12-18, 19.) Model parameters are renamed in Change Parameters.
- Deleting a whole step whose size a formula uses (an Extrude, a fillet) is FreeCAD's and
  Fission 180's step deletion as before, not this check.
- A sketch only looked at stays saved when it was opened with Fission 180's interface on
  (18); FreeCAD's own sketch editing with the interface off marks the design as changed, as
  in FreeCAD.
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
- (Closed 2026-12-18, 2b.) A starred sketch dimension was remembered by its place in the
  sketch's list: a dimension deleted before it moved the star onto the next one.
- Values that follow a parameter after OK: the quantity of a pattern of bodies or components
  (wave 7; components 2026-12-17); the Move dialog's values (2026-12-17: bodies, copies, faces
  and captured moves of components); a joint's or joint origin's Offset X / Y / Z and Angle
  (2026-12-18: after a change the part is put where the offsets now take it, as an edit of
  the offset does); a joint's limits, Minimum, Maximum and Rest (2026-12-18; Autodesk help,
  "Joint Motion Limits": each change to joint limits has a parameter; Minimum and Maximum are
  expressions on FreeCAD's own limit properties, which the solver reads; a joint standing
  outside limits a parameter moved goes to the nearest one, **Guess**: Fusion keeps a joint
  inside its limits). Change Parameters lists the limits that are switched on, by name (2026-12-22:
  before, the seven numbers of FreeCAD's joint, most of which do nothing). The dialogs list the formulas.
- Values that take a parameter's value once, as in Fusion: Drive Joints (a move of the
  components, no timeline step: Autodesk forum, "Component moves (whether by dragging, Align,
  Drive Joint, Animate Model, etc) do not generate timeline entries"; Capture Position keeps
  the place); a move of components without Capture Position (no timeline step either: its
  dialog lists no formula); a Motion Study's points (**Guess**: a motion study is no timeline
  feature and nothing says its values follow a parameter; for Luca to check in Fusion).
- A length under 0.1 mm is written in µm by FreeCAD's value boxes (the "Standard" unit
  schema; the only schema that always writes mm would write pressure as kg/(mm*s^2)).
- (Closed 2026-12-22.) `log` is base 10, `ln` the natural one; formulas made before show `ln`.
  Fusion's base is likely 10, not confirmed. `sin(30)` reads 30 as degrees (FreeCAD); Fusion
  wants `30 deg`.
