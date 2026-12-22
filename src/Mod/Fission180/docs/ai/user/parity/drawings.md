<!-- A copy of docs/fission180/parity/drawings.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Drawings (outline 7.16)

Fusion's DRAWING workspace: a 2D drawing made from a design, with views placed by clicks,
section and detail views, centre marks, dimensions, notes, a title block filled from the
design, a parts list with balloons for assemblies, and PDF / DXF export; the drawing
follows the design when the design changes. Fission 180 builds it on FreeCAD's TechDraw
(`DrawPage`, `DrawSVGTemplate`, `DrawViewPart`, `DrawViewSection`, `DrawViewDetail`,
`DrawBrokenView`, `DrawViewDimension`, `DrawViewBalloon`, `DrawViewAnnotation`,
`DrawViewSymbol`, cosmetic lines and centre lines) with its own Fusion-style commands.

Implemented in `src/Mod/Fission180/fission180/`: `drawing_core.py` (no FreeCAD, no Qt: sheets,
scales, the title block template, projection and section maths, section types, dimension
inference, parts-list rows and table, hatch lines, a DXF writer; unit tests
`Fission180Tests/unit/test_drawing_core.py`), `drawing_fits.py` (ISO 286 limits and fits;
`test_drawing_fits.py`), `drawing_dims_core.py` (a dimension's text: override, text
before / after, precision, tolerances, fits, basic, reference; `test_drawing_dims_core.py`),
`drawing_annot_core.py` (leaders, feature control frames, datum identifiers, surface
texture, ordinates, arc lengths as shapes, their SVG and DXF; `test_drawing_annot_core.py`),
`drawing_pdf.py` (one PDF from the sheets' PDFs; tested there too), `drawing_pdf_core.py`, `drawing_pdf_objects.py`, `drawing_pdf_font.py` (no FreeCAD, no Qt: the PDF rewritten with layers, searchable text, links and metadata, a small PDF reader / writer, osifont embedded as a subset; `test_drawing_pdf_core.py`), `drawing_pdf_export.py` (Export PDF: markers in TechDraw's scene, the texts and metadata from the drawing), `drawing.py` (the
TechDraw objects, no GUI), `drawing_annot.py` (dimension settings and annotations that
follow their edges), `drawing_sheets.py` (several sheets per drawing, export of all
sheets), `drawing_depth.py` (Section Depth, and no seam line across a cut hole: the
section's lines that lie deeper, or only on a hole's seam, switched off),
`drawing_breakout.py` (Breakout Section View: the trimmed copy a view draws, its floor's
hatching), `drawing_breakout_ui.py` (its command and dialog), `drawing_ui.py` (the drawing's tab, the mouse on the sheet, the view dialogs and
22 commands), `drawing_annot_ui.py` (the Dimension dialog and 10 commands: Ordinate,
Baseline, Chain, Arc Length, Edit Dimension, Leader, Feature Control Frame, Datum
Identifier, Surface Texture, Edge Extension), `drawing_sheets_ui.py` (the sheet bar; New
Sheet, Delete Sheet), `drawing_exploded.py` (exploded views from an animation storyboard: the
adapter to the Animation workspace, the hidden copy a view draws), `drawing_export.py` /
`drawing_export_ui.py` (Export CSV, Export DWG), `drawing_tools.py` / `drawing_tools_ui.py`
(Move, Rotate, Center Mark Pattern, Renumber, Align Balloons), the contextual DRAWING tab in `ribbon_config.py` / `ribbon_ui.py`,
the Drawings folder of the browser (`browser_core.py`, `browser_ui.py`), icons `dw_*`
(`tools/fission180/make_icons.py`). No FreeCAD core change.
Status: **built and tested with real clicks in the real FreeCAD 1.1.4; not yet checked by
Luca against Fusion.**

## Behaviour spec (researched 2026-10-14)

Sources: **Autodesk** = Autodesk's Fusion help (help.autodesk.com/cloudhelp/ENU/Fusion-Drawing,
read through search excerpts: the site does not answer directly here), Autodesk Learn
tutorials and Autodesk's Fusion blog; **Forum** = Autodesk Community answers; **Guess** = no
source found, chosen to match the rest of Fusion. Behaviour only: nothing of Fusion's
wording, artwork or templates is copied (the title block is Fission 180's own drawing).

| # | Fusion behaviour | Source |
|---|---|---|
| 1 | File > New Drawing > From Design (also Workspace > Drawing > From Design) opens the **Create Drawing** dialog | Autodesk: "Create a new drawing from a design" (DWG-CREATE-FROM-DESIGN), "Create Drawing reference" (DWG-REF-CREATE-DRAWING) |
| 2 | **Contents**: Full Assembly, Visible Only, or Select (pick components) | Autodesk: DWG-REF-CREATE-DRAWING; Learn "create drawings for components and assemblies" |
| 3 | Template (from scratch or a template), **Standard** ASME or ISO, **Units** in or mm, **Sheet Size** listed by standard (ISO A4..A0, ASME A..E) | Autodesk: "Create drawings from designs" (ASM-NEW-DRAWING-FROM-DESIGN), "Sheet Size reference" (DWG-REF-SHEET-SIZE) |
| 4 | Automatic (views made from the template) or Manual creation | Autodesk: DWG-CREATE-FROM-DESIGN |
| 5 | ISO drawings use first angle projection, ASME third angle; fixed once the drawing exists | Forum: "First and Third angle projection are WRONG", "Templates changing from third angle to first angle" |
| 6 | The drawing opens in its own document tab with the Drawing workspace; you are asked to place the base view | Autodesk: DWG-CREATE-FROM-DESIGN |
| 7 | **Base View**: Orientation (standard views, Home), Style (Visible Edges, Visible and Hidden Edges, Shaded, Shaded with Hidden Edges), Scale (a list or typed: ratio, fraction, decimal); Tangent Edges Full Length / Shortened / Off; the view follows the mouse, a click places it, OK | Autodesk: "Placeholder View reference", "Drawing View dialog" (DWG-REF-DRAWING-VIEW-DLG), Learn tutorials |
| 8 | **Projected View**: pick the parent view, move around it (right, left, top, bottom and the four isometric corners), click to place each, Enter or Esc ends; it inherits the parent's style and scale and moves with it | Autodesk: DWG-PROJECTED-VIEW, Learn "create projected views" |
| 9 | Double-click a view: its Drawing View dialog | Autodesk: Learn "create a section view" |
| 10 | **Section View**: pick the parent view, click the cut line's points, place the view; label A-A, hatched cut faces; Section Depth Full / Slice / Distance; lines with several segments | Autodesk: Learn "create a section view"; Forum: "Section Views acting odd" (half / aligned sections) |
| 11 | **Detail View**: pick the parent, click the centre, the circle follows the mouse, click its size, place the view at a larger scale | Autodesk: Learn "Create a detail view in a Fusion drawing" |
| 12 | **Break View**: pick start and end points, set the gap; horizontal or vertical from the view's shape; the orientation of a break cannot be changed later | Autodesk: "Break views" (DWG-BREAK-VIEW), "Break View reference", "Edit a break in a view" |
| 13 | **Center Mark** on circles (with extension lines on full circles), **Centerline** between two parallel edges, Center Mark Pattern; the view dialog can add them to every hole | Autodesk: "Create a center line" (DWG-ADD-CENTERLINE), Learn "create center marks and center lines in Fusion drawings" |
| 14 | One **Dimension** command makes the right kind (linear, aligned, angular, radius, diameter) from what is picked; isometric views cannot be dimensioned; separate Linear / Aligned / Angular / Radius / Diameter commands too | Autodesk: "Dimensions (Drawing workspace)" (DWG-DIMENSIONS); Autodesk blog "How To Create an Angular Dimension in a Fusion 360 Drawing" |
| 15 | Diameter style follows the standard (ISO aligned, ASME leader) | Forum: "trying to jog my dimensions" |
| 16 | **Text**: click two corners of the text box, type, finish; Esc cancels | Autodesk: "Create and modify text" (DWG-CREATE-TEXT) |
| 17 | Title block attributes filled from the design (part name, part number, description, material, created by, date, scale, paper size, sheet number); double-click the title block to type values, typed values override the design's | Autodesk: "Edit attributes in a title block" (DWG-TITLE-BLOCK-EDIT-ATTRIBUTES), "Properties reference" |
| 18 | **Table** (parts list) for the components a view shows: Item, Qty, Part Number, Description, Material; placed on the lower half of the sheet the header goes to the bottom; balloons are added to the view | Autodesk: "Create a parts list" (DWG-CREATE-PARTS-LIST), "Edit Parts List reference"; Learn "Create a parts list and add balloons" |
| 19 | **Balloon**: click an edge of a component on a view, then where the balloon goes; its number is the component's item in the parts list; Esc ends; balloons need a parts list | Autodesk: "Create balloons" (DWG-CREATE-BALLOON); Forum: "Balloons for top-level components" |
| 20 | **Export PDF** (current / selected / all sheets, Open PDF, uniform thin lines), **Export DXF** (current sheet), DWG and CSV | Autodesk: "Export to PDF" (DWG-EXPORT-PDF), "Export to DXF" (DWG-EXPORT-DXF), "DWG export" |
| 21 | The drawing is linked to the design; when the design changes the drawing shows it is out of date and updates | Forum: "Drawing not updated from design", "Drawing not linked to original design file" |
| 22 | Toolbar groups CREATE, MODIFY, GEOMETRY, DIMENSIONS, TEXT, SYMBOLS, TABLES, EXPORT | Autodesk: "Drawing workspace reference" (DWG-REF-DRAWING-TAB) |
| 23 | Undo / redo per command; Esc cancels a command in progress | Guess (as everywhere in Fusion) |
| 24 | Section labels skip letters that read as digits (I, O, Q...) | Guess (ASME Y14.3 practice) |
| 25 | A detail view is drawn at twice its parent's scale by default | Guess |

### Part 2 (researched 2026-10-14: annotations, sheets, more views)

| # | Fusion behaviour | Source |
|---|---|---|
| 26 | Double-click a dimension: the Dimension dialog opens (its value becomes editable); what is set there overrides the Document Settings for that dimension | Autodesk: "Dimension reference (Drawing workspace)" (DWG-REF-DIMENSION-DLG); Forum: "Overriding Drawing Dimensions" |
| 27 | Tolerance types Symmetrical, Deviation, Limit and Fit; Symmetrical takes one value, Deviation and Limit an upper and a lower one | Autodesk: DWG-REF-DIMENSION-DLG, "Edit tolerance" (DWG-EDIT-TOLERANCE), support article "Adding tolerances to dimension in the Fusion drawing environment" |
| 28 | Fit: choose the basis (Hole / Shaft), the fit type, a preferred fit class or Custom, and see the resulting limits | Autodesk: DWG-REF-DIMENSION-DLG ("Hole/Shaft sets which feature is the base for the fit") |
| 29 | Fit classes follow ISO 286 (H7/g6 ...); the preferred fits by type: clearance, transition, interference | ISO 286-1/-2 (the tables); Autodesk: support article (H6, H7 fits) |
| 30 | Linear precision is picked from a list (0, 0.1, 0.12, ...) | Autodesk: DWG-REF-DIMENSION-DLG, "How to change the dimension precision" |
| 31 | Text can be written before / after a dimension's value and symbols inserted (diameter, square, degree...) | Forum: "multiple lines of text can be added to any dimension"; Guess (symbol list from ISO 129 / ASME Y14.5) |
| 32 | A basic dimension is boxed and has no tolerance; a reference dimension is in parentheses | ASME Y14.5 / ISO 129 practice; Forum: reference dimensions take no tolerance |
| 33 | Ordinate Dimension: place the origin (0,0) on a view (an edge, a corner), then each point and where its value goes; the values are associated with the geometry | Autodesk: "How to set ordinate dimension from model origin"; Forum: "ordinate dimensioning", "placing origin for ordinates at a corner that has been filleted" |
| 34 | Baseline Dimension: pick an existing linear dimension's extension line, then further points: each measured from the same base; Chain: each from the end of the one before | Autodesk: "Create chain dimensions", Learn "Create baseline and chain dimensions in Fusion drawings" |
| 35 | Leader: click an edge for the arrow, click for the leader line, type the text in the text box; double-click edits it | Autodesk: "Create and modify leader notes (Drawing workspace)" |
| 36 | SYMBOLS: Surface Texture, Feature Control Frame and Datum Identifier attach to model edges (and to dimensions); a datum identifier: pick the edge, a start point, the next point; its letter is edited in the dialog | Autodesk: "Geometric tolerancing symbols" (DWG-SYMBOLS), DRAWINGS-DATUM-IDENTIFIER-CMD |
| 37 | A feature control frame: geometric characteristic, tolerance (diameter zone, material condition), up to three datum references, a composite second row | Guess from ASME Y14.5 / ISO 1101 (Fusion's FCF help page was not found) |
| 38 | Surface texture: basic / material removal required / prohibited; ASME writes the values above the tick, ISO below the line | Forum: Fusion product manager on surface texture (ASME / ISO); ISO 1302 |
| 39 | Several sheets per drawing in the Sheet Bar: + adds a sheet with the active sheet's properties; right-click a thumbnail: Add Sheet, Rename Sheet, Delete Sheet; drag to reorder | Autodesk: "Drawing sheets" (GUID-F08CCC38), DWG-ADD-SHEET; Learn "Creating Multiple Sheets" |
| 40 | The title block's sheet number and count follow the Sheet Bar's order ("1/3") | Autodesk: "Drawing sheets"; third-party title block guide (SHEET attribute) |
| 41 | Export PDF: All Sheets (or the selected ones) always in one PDF | Autodesk: DWG-EXPORT-PDF |
| 42 | Section View: click more points to bend the cut line; the type follows: Full, Half (two segments at a right angle), Offset (jogged), Aligned (angled) | Autodesk: DWG-CREATE-SECTION-VIEW; Forum: "Section Views acting odd" (half / aligned) |
| 43 | Section Depth: Full (everything), Slice (only what the line cuts), Distance (up to a distance behind the line) | Autodesk: Drawing View dialog (DWG-CREATE-SECTION-VIEW) |
| 44 | Drawing View dialog: Automated Center Marks and Center Lines for Holes, Round Extrudes, Round Cuts | Autodesk: "Create a base view placeholder", Learn "create center marks and center lines" |
| 45 | Edge Extension (GEOMETRY): two edges extended to their intersection, which takes dimensions (a filleted corner) | Forum: "drawings - placing origin for ordinates at a corner that has been filleted" |
| 46 | Text box placed by clicking two corners or dragging | Autodesk: DWG-CREATE-TEXT; Guess for the drag |
| 47 | A view's label can be edited and shown or hidden | Autodesk: Drawing View dialog; Guess for the default (section / detail shown, others hidden) |
| 48 | **Breakout Section View** (CREATE): on a drawing view, a closed profile; Fusion cuts away what lies inside it from the front, by default half the design's depth, any depth typed; a button goes back to the default depth; one breakout per view | Autodesk: "Create breakout section views" (DWG-CREATE-BREAKOUT-SECTION-VIEW), "Breakout Section View dialog" (DWG-REF-BREAKOUT-SECTION-VIEW-DLG), "Breakout section views" (DWG-BREAKOUT-SECTION-VIEW); VDCI tutorial "Cutaway Section View with Breakout Tool" |
| 49 | Isometric views made from a view with a breakout show its cut | Autodesk: DWG-BREAKOUT-SECTION-VIEW |
| 50 | A breakout is edited later (its depth) or removed | Autodesk: "Edit breakout sections" (DWG-EDIT-BREAKOUT-SECTION-VIEW); Guess for opening it by a double-click inside the profile |

### Part 3 (researched 2026-11-11: wave 7, the book parity report)

Sources as above; **Book** = the report quoting *Mastering Autodesk Fusion*, 2nd ed. Where
the report's own claim about Fusion was checked and found wrong, the row says so.

| # | Fusion behaviour | Source |
|---|---|---|
| 51 | Projected View: choose the command, **click the drawing view to use as the parent**, move away from it: right gives a 0 degree view, upper right a 45 degree isometric; the preview follows and locks to horizontal, vertical or isometric directions; click places each, Enter ends | Autodesk: "Projected views" (DWG-PROJECTED-VIEW), "Create projected views", Learn "create drawings for components and assemblies"; Book (p 258) |
| 52 | Create Drawing from the browser: "Select any component in the browser, right-click it, and select Create Drawing. The Contents setting is automatically set to Select and the component is added to the selection set." | Autodesk: "Create a new drawing from a design" (DWG-CREATE-FROM-DESIGN) |
| 53 | An exploded drawing comes from an animation storyboard: File > New Drawing > **From Animation** (also the workspace switcher: Drawing > From Animation), or an existing drawing's Create > **Base View** with a storyboard chosen in the **Representation** drop-down. The view shows the assembly at the storyboard's end | Autodesk: "Create a new drawing from an animation" (GUID-7B57F2B8), Learn "Create exploded view in a drawing", Forum: "How do I make a exploded view drawing" |
| 53b | "When you create an animation in the Animation workspace, turn the Trail Line Visibility on to display trail lines in a drawing"; the base view shows the latest point of the storyboard | Autodesk: "Create a new drawing from an animation" (GUID-54D1504C); Forum: "Trail lines disappearing from drawing after reference update" |
| 54 | Tables > **Table** (a dialog: Custom Table, Parts List, Bend Table, Automatic) and Tables > **Parts List** both exist; "Item numbers are assigned to components in the order in which they were created"; balloons are added to the view automatically | Autodesk: "Table reference" (DWG-REF-TABLE-DIALOG), "Create a parts list" (DWG-CREATE-PARTS-LIST) |
| 55 | The parts list's MATERIAL is the component's physical material, and a component nobody gave a material has Fusion's **default physical material, Steel**: the list says Steel. (The report called "Steel" for parts with no material a friction and expected an empty cell: Fusion shows Steel too.) | Forum: "the parts list reported steel for a wooden design ... change the Material from Steel (default material)"; Fusion Preferences > Material > Default physical material |
| 56 | **Renumber**: Tables > Renumber, Type Automatic or Balloon, a starting Number; "Select the first balloon to renumber. The balloon updates and the parts list sorts to reflect the new number." | Autodesk: "Renumber balloons or bend identifiers" (DWG-RENUMBER-BALLOONS-BEND-IDENTIFIERS), "Renumber reference" |
| 57 | **Align Balloons**: Tables > Align Balloons, select the balloons, Enter | Autodesk: "Align balloons" (DWG-ALIGN-BALLOONS); the placing click and the level / upright choice are a Guess |
| 58 | **Export CSV**: "Creates a CSV containing the contents of the selected table" (a table, a parts list, a bend table); text formatting is not included | Autodesk: "Export to CSV" (DWG-EXPORT-CSV), "Export a table as CSV" (DWG-OUTPUT-TABLES) |
| 59 | **Export DWG**: Simplified DWG (the current sheet as 2D geometry in model space) or AutoCAD DWG (all sheets as layouts); Export Sheet as DXF gives the same as the simplified DWG | Autodesk: "Export to DWG" (DWG-EXPORT-DWG), "Export to DXF" |
| 60 | **Move** (Modify): select objects, move them; "when you move a drawing view, any objects associated with the view, such as dimensions, centerlines, or section lines, will move with the view". **Rotate** (Modify): select objects, the angle | Autodesk: "Move objects (Drawing workspace)" (GUID-83DB30C6), "Rotate objects (Drawing workspace)" (GUID-51A99E95); the two-point move and typed distances are a Guess |
| 61 | **Center Mark Pattern**: the round edges of a pattern of holes, selected in the order that forms the pattern (Auto-complete selects related geometry); it does not pick up holes added later | Autodesk: "Create a center mark pattern" (GUID-32F4BF5A); the bolt circle's own centre mark is a Guess |
| 62 | The Text panel has **Text** and **Leader** (a leader note); there is no separate "Note" command | Autodesk: "Text and notes (Drawing workspace)" (DWG-NOTES), "Create and modify leader notes" |
| 63 | Automatic views are laid out by Fusion without overlapping, at a scale that fits the sheet | Book (the report, line 2545: "Fusion fits the scale"); the 2 x 2 block (base, the view above, the view beside, isometric in the corner) is a Guess |
| 64 | **Auxiliary View** (Create): click an edge or line on the parent view, drag away from the parent to set the direction, click to place it, OK; the view is projected square to the picked edge or line and inherits the parent's properties; an override set on it stays when the parent changes | Autodesk: "Auxiliary views" (DWG-AUXILIARY-VIEW), "Create auxiliary views" (DWG-CREATE-AUXILIARY-VIEW), as summarised by a web search on 2026-12-18 (help.autodesk.com itself could not be opened from here) |
| 65 | The **Drawing View** dialog of a projected view has Style and Scale; a projected view inherits its parent's properties, and a property overridden on it does not follow the parent any more | Autodesk: "Edit a drawing view", "Projected views" (DWG-PROJECTED-VIEW), same search |

### The contract with the Animation workspace (wave 7; the same text is in `animation.md`)

The drawing side reaches storyboards only through `drawing_exploded.animation()` (the one
adapter; it imports `fission180.animation`), and only through these functions:

```python
animation.storyboards(doc)             # -> ["Storyboard1", ...] in the Animation workspace's order
animation.placements_at(doc, name, t)  # -> {component name: App.Placement}: each component's own
                                       #    Placement (in its parent's frame, like obj.Placement) at
                                       #    time t of the storyboard `name`; t None = its end (what
                                       #    an exploded view shows). A component missing from the
                                       #    dict stands where the design has it.
animation.hidden_at(doc, name, t)      # optional -> names of the components hidden at that time
animation.trail_lines(doc, animation.storyboard(doc, name))
                                       # optional -> [[App.Vector, ...]] the trail lines of the
                                       #    components with Trail Line Visibility, design coordinates
```

Checked against the real module after it was merged (2026-11-11, `animation.py`): the
functions are as assumed; the one thing the first draft of the contract did not have is
`trail_lines`, which takes the storyboard's data (`animation.storyboard(doc, name)`), not
its name. `drawing_exploded` works the design-coordinate placements out itself (parents
applied; `global_placements_at` gives the same) and never writes to a storyboard. Without the module (or without a storyboard) Exploded View
says so next to the mouse; an exploded view that cannot read its storyboard any more stays
as it was drawn (its hidden copy keeps the moves).

## What the user does (and what Fission 180 does)

| Fusion | Fission 180 |
|---|---|
| Right-click a component > Create Drawing (wave 7) | The browser's menu entry (components') runs New Drawing with the component selected: Create Drawing opens with Contents **Select** and only that component's bodies ticked (its sub-components' too). A component with no solid body says so. A face or body merely clicked in the view does not change Contents |
| Exploded views (wave 7) | CREATE > **Exploded View** opens Base View with the design's first storyboard chosen under **Representation** (Model = the design as it is; the row shows when the design has storyboards); File > New Drawing From Animation and Drawing > From Animation... open Create Drawing with Representation set, and its Automatic views are all exploded. The view shows the storyboard's end: each component where the storyboard puts it, hidden ones left out, and the storyboard's **trail lines** (the components with Trail Line Visibility on) as thin dashed lines; a new view takes the scale at which the exploded parts fit. Projected views of it show the same exploded parts; the parts list and balloons work on it (each arrow on its part where the storyboard puts it); it follows the storyboard and the design, and is saved with the design. Double-click it: Representation can be changed (another storyboard, or Model: back to the design as it is). No storyboard, or no Animation workspace: the command says what is missing and where to make one |
| File > New Drawing > From Design; Workspace > Drawing > From Design | Same: the application menu's **New Drawing**, and the workspace button **DESIGN > Drawing > From Design...** (that menu also lists the design's drawings). An empty design is refused: "There is nothing to draw yet: the design has no solid bodies..." |
| Create Drawing: Contents, Template, Standard, Units, Sheet Size, Automatic / Manual | Same: Contents Full Assembly / Visible Only / Select (Select shows the bodies, "Component / Body", to tick); Template *Fission 180 title block* or *Blank sheet (frame only)*; Standard ISO / ASME (ISO for an mm design, ASME for an inch one); Units mm / in; Sheet Size ISO A4..A0 (A3) or ASME A..E (B); Views Manual or Automatic (base view, two projected views and an isometric one, one undo step: laid out as a block of four with each view's real size, 25 mm apart, at the largest standard scale at which the block fits above the title block (wave 7: the isometric view was given a corner as small as the part's depth and lay on its neighbours; a long assembly got no view at all); a design too big even at 1:200 says so) |
| The drawing opens in its own tab | Same: a tab "<design> Drawing" ("... Drawing 2" for the next). While it is the active tab the ribbon shows only the **DRAWING** tab, the workspace button says DRAWING, the timeline and the navigation bar step aside; another tab brings the design's ribbon back |
| Base View: the view follows the mouse, a click places it; Orientation, Style, Scale, Tangent Edges; OK | Same: Orientation Front / Back / Top / Bottom / Left / Right / Home; the four styles (Shaded is drawn as faces filled with one light colour, see gaps); Scale from the list (50:1 .. 1:200) or typed (1:2.5, 1/4, 0.5); Tangent Edges Full Length / Off. The changes show live; Esc / Cancel leaves nothing. The title block's Scale follows the base view |
| Projected View | Same: **click the parent view first** (a view selected before the command counts; until then nothing follows the mouse: wave 7, a look-alike preview before any click read as "the base view shifted"); moving round it shows the view that will be made (first angle: the view from above goes below; third angle: above), beyond its four corners isometric views. The side is measured from the view's box, not its middle, so the corner of a long flat view is a corner (it was 18 degrees from the middle of the book's drumstick and counted as "Right": the click made nothing). A side that already has its view says so in the dialog ("This view already has a Right view..."); a click makes the view at that place even with no mouse move before it; a click places each; back over the parent the preview goes; Enter / Esc ends; the projected views are one undo step. They take the parent's style and scale, and stay lined up when the parent is dragged or turned |
| Auxiliary View (2026-12-18) | CREATE > Auxiliary View: click a straight edge of a view (a slanted face seen edge-on), move away from it to the side to look from (the view follows, sliding only away from the edge), click to place it; OK. The view looks square to the edge, so the slanted face shows its true size and can be dimensioned; it stays lined up with its parent point by point along the edge (also after the parent moves, its scale changes or the design changes), takes the parent's style and scale (its own once set in its Edit View dialog), and goes when the parent is deleted. It shows the part as seen from the side it stands on in first angle drawings too (a guess: so moving away from a slanted face shows that face; in first angle projection it would show its back). An isometric, section or detail view is refused. No label or viewing arrow is drawn (Fusion's labelling of auxiliary views was not found) |
| Double-click a view | Its dialog: Base View (orientation, style, scale, tangent edges; the projected views turn with it), Section, Detail, or Edit View (style and scale, 2026-12-18: it had style only; a broken view's gap). A style or scale set on a projected or auxiliary view is its own: the views made from it follow, a later change of its parent's leaves it (Fusion: an override stays). A broken view's scale is its hidden original's too (the views projected from that follow). Cancel puts everything back. Views are moved by dragging their frame |
| Section View | Click the view, then the cut line's points (each within 3 degrees of horizontal or vertical is straightened); more than two bend the line; Enter (or a click on the last point again) ends it, and so does moving well away from the view (more than 12 mm past it); move to the side to look from and click to place: **SECTION A-A** under the view, the cut line with arrows and letters on the parent, the cut faces hatched at 45 degrees, lined up with the parent. The dialog shows the Type found from the line (Full; Half: two segments at a right angle; Offset: jogged; Aligned: another angle; TechDraw's complex section cuts along the bent line) and has Label (B-B...), Scale, Style (hidden edges), Section Depth (Full / Slice / Distance with its mm), Hatch on / off, Show the view label, Center marks. Letters skip I, O, Q, S, X, Z. Depth on a bent line is refused ("works with a straight cut line"). Slice and Distance switch off the section's lines that lie deeper (the cut faces stay TechDraw's own); a hole cut in half shows no line along its middle. A cut line that crosses no part is refused with the reason (2026-12-18: it made an empty section view) |
| Breakout Section View | CREATE > Breakout Section View: click a base or projected view (an isometric one, a section, a detail or a view with a breakout already is refused with a message); the Depth box offers half the parts' depth; click the corners of a boundary around what should show (a preview follows the mouse) and the first corner again (or Enter): the cut is made, what lies inside shows in the view, the floor of the cut is hatched; type another depth (or press Default) and see it change; OK (one undo step), Esc / Cancel leaves nothing. The view's dimensions and annotations stay; an isometric view projected from it shows the cut too, other projected views the whole parts. Double-click inside the boundary later: Edit Breakout (depth, **Remove Breakout**). It follows the design and is saved with it |
| Detail View | Click the view, the centre (it snaps to a fillet's or hole's centre), the circle's size, then place the view: **DETAIL A (2:1)** at twice the parent's scale, a circle and letter on the parent. Label and Scale in the dialog. A circle off the part is refused with the reason (2026-12-18: it made an invalid, red detail view). Section and detail letters are the drawing's: a view on another sheet gets the next free letter, and a letter another view has is refused in the dialogs (2026-12-18: sheet 2's first section was A-A again) |
| Break View | Click the view, then the two ends of the part to leave out: the broken view stands in for the view (the original is hidden), the break follows the direction of the two clicks; Gap (10 mm) in the dialog and in Edit View. Selecting the broken view and Del brings the original view back |
| Create Sketch (2026-12-22) | CREATE > Create Sketch: click the view to draw on, or empty paper; Line (a chain, Enter or Esc ends it), Rectangle, Circle, Text with its Height, Move, Delete; clicks near an end, a corner, a centre or a point of the view snap to it, a nearly level or upright line becomes so; OK is one undo step, double-click a line of the sketch (or its text), or right-click > Edit Sketch, to go on. Sizes typed while a shape is drawn (length and angle, width and height, diameter) in the value boxes of a design's sketch: Tab to the next, Enter or a click places it; Fusion's drawing sketch has none (forum). A click inside a sketch, off its lines, reaches the view under it. On a view the shapes are kept in the part's millimetres (`drawing_sketch_core`; an annotation of kind `sketch`): they move, scale and turn with it, a text keeps its height and stays level; dragged on the sheet the shapes move in the view. In the DXF on the layer SYMBOLS. AI: `add_drawing_annotation` kind sketch |
| Right-click menu (2026-12-22) | A short right click on the sheet opens the marking menu (before: FreeCAD's page menu): Repeat, Dimension, Projected View, Redo, Text, Center Mark, Undo, Delete in the ring; in the list first Edit of the thing under the mouse (Edit View, Edit Sketch, Edit Dimension, Edit Title Block...; it is selected too), then Arrange Dimensions, Create Sketch, Move, Base View, Fit. While a command runs: OK and Cancel. Which commands Fusion's own ring holds on a sheet could not be found on the web |
| Center Mark Pattern (wave 7) | GEOMETRY > Center Mark Pattern: click the holes of one pattern in one view (a second click lets one go), Enter: a centre mark on each hole that has none, and the dash-dot line through their centres (two or more on a line) or the bolt circle through them with its own centre mark (three or more on a circle); holes that are neither are refused in the dialog ("neither on one line nor on one circle"); one undo step; it follows the holes when the design changes |
| Move, Rotate (wave 7) | MODIFY > Move: click views, the parts list, text notes or balloons (a second click lets one go; what is picked is framed), Enter, click the point to move from and where it goes (the things follow the mouse), or type X / Y Distance; a view takes its dimensions, marks and balloons along and a projected view stays on its line; OK, one undo step. MODIFY > Rotate: click views, type the Angle (counter-clockwise, about the view's middle) |
| Center Mark, Centerline | Center Mark: click circles or arcs; two dash-dot lines cross at the centre, 3 mm past the circle; a hole that has one is said; a straight edge is refused ("click a circle"); Enter / Esc ends. Centerline: click two parallel edges: a dash-dot line midway, 3 mm past their ends like the centre marks (2026-12-18: it stopped at their ends; how far Fusion's reaches is a guess). Centre marks follow their hole when the design changes, and go when the hole goes; a centre line stays between its two edges (2026-12-18: TechDraw kept the edges' names, and a change that renumbered them put the line between two other edges) and goes when one of them goes. In the DXF a centre line, and a centre mark pattern's lines, are on CENTER and a hidden thread's dashed circle on HIDDEN (they were solid lines on VISIBLE), and an edge extension's line is written once (it was twice). A detail view's cut rim (1% outside its circle, under the white matting) is no edge to click, dimension or centre-mark (2026-12-18: a centre mark of 9.09 went on a detail of 9) |
| Dimension (D) | Same rules: a straight edge gives its length (horizontal, vertical, or aligned when slanted), a circle its diameter (with the diameter sign), an arc its radius (R), two parallel edges their distance, two edges at an angle the angle, points or circle centres the distance between them (horizontal / vertical / aligned from where the mouse is). The dimension follows the mouse until a click places it; each placed dimension is one undo step; the command stays for the next one; Esc drops an unplaced one, Esc again ends. Linear, Aligned, Angular, Radius and Diameter Dimension force their kind. An isometric view is refused ("An isometric view cannot be dimensioned: its lengths are drawn shorter..."). The same dimension placed twice is kept (**Guess**: no source says Fusion refuses it); the AI's add_drawing_dimension says so in its answer, with how to take the second one away |
| Text | Click two corners or drag the box open, type in the dialog's box (Enter makes a new line), OK: the note in the box's middle, 3.5 mm text. Empty text is refused, in the dialog and through the AI (2026-12-18: the API made an invisible note) |
| Double-click a dimension: the Dimension dialog | Measured value; Text before, Override value, Text after, with symbol buttons (diameter, R, square, degree, plus/minus, arc, depth, counterbore, countersink) typing into the field used last; Precision (Default, 0 ... 0.1234); Tolerance None / Symmetric / Deviation / Limits / Fit with Upper and Lower; for Fit: Basis (Hole / Shaft), Fit type, Fit (the ISO preferred fits of that basis and type, or Custom with typed hole and shaft classes), "This dimension is the" Hole / Shaft, Display (Class: "10 H7"; Class and tolerances: +0.015 over 0 beside it; Limits: 10.015 over 10.000; Fit: "10 H7/g6") and the fit's limits and clearance written in the dialog; Tolerance precision; Basic (boxed, no tolerance); Reference (in parentheses). Live on the sheet; a wrong entry (an upper below the lower, a Symmetric tolerance typed with a minus, a class Fission 180 does not know, a size over 500 mm for a fit) is said in the dialog and OK waits (the AI's edit_drawing_dimension refuses it with the same sentence); Cancel / Esc puts it back; one undo step. Also DIMENSIONS > Edit Dimension on a selected dimension |
| Ordinate Dimension | Click the origin (a corner, an edge's end or a circle's centre), then a point, then where its value goes: up or down measures across (x, the value along the leader in ISO, level in ASME), sideways measures up (y); the origin gets its 0 on that axis; the next values snap onto the first one's line when near it; each placing is one undo step; Esc drops a picked point, Esc again ends. The values follow the design |
| Baseline / Chain Dimension | Click an existing horizontal or vertical dimension near the end to start from, then more points (corners, circle centres, edge ends): Baseline makes each from that end, stacked 8 mm further out; Chain each from the point before, on the first one's line. Real TechDraw dimensions (they follow the design and take the Dimension dialog) |
| Arrange Dimensions | Click the base dimension (it stays), then the others: lengths in the same direction, or angles about the same corner. Stack puts them one Spacing apart (8 mm to begin with; closer than the text needs is refused), away from the part, the shortest nearest it; Align puts them on the base's line, when they do not overlap. The sheet shows it at once; a click on one again lets it go; one undo step |
| Arc Length Dimension | Click an arc, then the place: extension lines, a dimension arc with arrows and the length with the arc sign; a whole circle is refused (it takes a diameter) |
| Leader | Click an edge (the arrow goes on it), then where the text goes (a landing towards it), type the text; double-click edits it; drag its text to move it (the arrow stays) |
| Feature Control Frame | Characteristic (the 14 of ISO 1101), tolerance with a round zone and a material condition (M / L), primary / secondary / tertiary datums with modifiers, Composite (a second row sharing the symbol cell); click an edge for the leader, or empty paper for a frame alone, then the place; double-click edits it. The symbols are drawn from lines and circles (no font needed) |
| Datum Identifier | The next free letter by default (A, B...); click the edge (a filled triangle stands on it), then where the box goes |
| Surface Texture | Symbol (basic, material removal required, prohibited), roughness ("Ra 3.2"), lay, All around; click the edge, then the place: on the edge (a click next to where it was picked) or away with a leader; ISO writes the value under the long leg's line, ASME above |
| Edge Extension | GEOMETRY > Edge Extension: click two straight edges; thin lines run from their ends to where they meet and a point there takes dimensions (a rounded corner's sharp corner); it follows the edges when the design changes |
| Drawing View dialog extras | Every view's dialog (base, projected, section, detail, broken) has Center marks: Holes, Round Extrudes, Round Cuts (centre marks where those rounds are seen end on, centre lines where seen from the side, 3 mm past them, following the design) and the view label (base and projected views: its text and Show; section and detail views: Show). Section and detail dialogs have Style, so hidden edges can be shown per view |
| Several sheets | Every drawing's tab has a sheet bar along its bottom: one tab per sheet and a +. + adds an empty sheet (same size, standard and title block) and shows it; clicking a tab shows that sheet in the drawing's one tab; right-click a tab: New Sheet (after it), Rename Sheet (its name becomes a box: Enter keeps, Esc not; also by double-click), Delete Sheet (the sheet and everything on it; the last sheet cannot go: "delete the whole drawing in the browser instead"), Move Left / Right; dragging a tab moves the sheet. Each is one undo step. The title blocks number the sheets "2 / 3" in the bar's order; fields typed into a title block show on every sheet; each sheet's scale is its own. Deleting the first sheet keeps the drawing (its name passes to the next sheet). The browser lists the drawing once; deleting it there deletes all its sheets |
| Title block | Filled from the design: Title and Part Number (the design's name), Material (the bodies' material), Drawn by (the user), Date, Scale, Size, Sheet (1 / 1, its place among the drawing's sheets), Units, the standard and its projection symbol. Double-click the title block (or MODIFY > Title Block): its fields to type in, live on the sheet; a typed field keeps its text, the others keep following the design (a renamed design renames the title); Cancel puts the old text back |
| Document Settings (2026-12-22) | MODIFY > Document Settings, a sheet tab's right-click menu or the drawing's in the browser: what every sheet shares. Projection (by the standard, first or third angle), text height (small 2.5, medium 3.5, large 5 mm or any), linear and angular precision (0 to 8 decimals), leading and trailing zeros, units after the value, alternate units in brackets with their own precision, line width. Shown on the sheet at once, one undo step; "Use these for new drawings too" keeps them, the standard and the sheet size for the next drawing. A dimension's own settings go first. Older drawings keep their look until a setting is changed |
| Alternate units (2026-12-22) | A dimension's dialog: Leading zeros, Trailing zeros, Units, Alternate units, each as the drawing says, Show or Hide: 25.4 [1]; a symmetric tolerance and both limits get it too |
| Flat pattern and folded part on one sheet (2026-12-22) | As a base view is placed, Representation offers Model, every flat pattern of the design and the storyboards |
| Numbers follow the part (2026-12-22) | A dimension's number keeps its place beside what it measures when the design changes and stops at the sheet's frame; one a person moved starts from there (`drawing_dim_place.py`; Fusion's way unconfirmed) |
| Logo and own fields (2026-12-22) | The Title Block dialog lists the fields a person added in Title Block Layout as well, and takes a picture (Logo > Choose...; PNG, JPEG, TIFF, SVG...) for every sheet: on the block's left, in its own proportions; Title Block Layout moves it; Remove takes it out |
| Objects to Cut, hatching (2026-12-22) | The Section View dialog lists the parts it could cut; an unticked one is drawn whole (fasteners start so); parts that touch are hatched differently, faces under 1 mm on the paper not at all; a detail of a section has its hatching and thread lines |
| Details and sections stay on the part (2026-12-22) | A detail's circle stays on the hole or corner it was put on and a straight section on the hole its line went through, when the design changes (`drawing_spots.py`) |
| Table (parts list) and balloons | TABLES > **Parts List** (the book's name; wave 7) or TABLES > Table, the same command: the table follows the mouse (an outline), a click places its top left corner; rows Item, Qty, Part Number (the component's name), Description, Material, one row per component (same names counted in Qty; an occurrence of a component, "Screw:2", counts as its original: beta 3, vex; a mirrored component is a part number of its own, the original's with " (Mirror)", two mirrors of one original one row: fixed 2026-12-17, Fusion "always new part numbers", the wording a Guess); in the lower half of the sheet the header is at the bottom; a balloon per row is put on the view, outside it, pointing at an edge of that component: round the view on the side nearest each part that has room (no other view, table, title block or sheet edge within a balloon's reach), in the order of their parts so the leaders do not cross, 18 mm apart (wave 7: they stood on rays from the view's middle, the balloons of parts on one axle on one another, and at any scale but 1:1 at the wrong distance: TechDraw keeps a balloon's place in its view's units). A row whose part this view hides gets no balloon and the dialog names it. MATERIAL is the body's material, **Steel** for a part still on the default (Fusion's default physical material; spec 55). A second Table is refused ("This drawing already has a parts list."). The rows follow renamed components, and in a Full Assembly drawing a component added to the design later comes into the views and the parts list (its balloon is added with Balloon) |
| Renumber, Align Balloons (wave 7) | TABLES > Renumber: type the Number, click the balloon that gets it (the next click gets the next number): the row takes that item number, the row that had it takes this row's old one, the parts list sorts by item and every balloon of both rows shows its new number; the numbers stay when the design changes; Enter / Esc ends, one undo step. TABLES > Align Balloons: click two or more balloons, Enter, click where their line goes: they stand on one level line (when they were spread sideways) or one upright line; Cancel puts them back |
| Hole and Thread Note (2026-12-18) | TEXT > Hole and Thread Note: click a hole's edge (a circle) on a view, then where the note goes. The note says what the hole is in the usual notation: ⌀ size, THRU or ↧ depth, ⌴ counterbore / ⌵ countersink, the tapped thread with its class and depth ("M6x1 - 6H ↧ 8.00" over the drill's "⌀5.00 ↧ 12.00"), a left-hand thread LH, "4x" (ISO) / "4X" (ASME) for the holes of one Hole step; a Thread step on a hole or a shaft gives its designation and class; any other round hole (a cut) its size and depth (a guess: Fusion's handling of such holes was not found). A circle that is no hole is refused with the reason. The note keeps its hole in the design (the step, which of its holes, which circle): after a change its arrow goes back onto that hole's circle and its text is worked out again (size, place, depth, count), also after reopening. The command stays for the next hole: Esc and OK keep what was placed, Cancel takes it away (2026-12-22); a note whose hole the design covered is hidden until it is seen again. Drag, double-click, Undo, the DXF and the PDF's searchable text like Leader (`drawing_holenote.py`, `drawing_holenote_core.py`) |
| Hole sizes that say how deep (2026-12-22) | Automatic dimensions and those made through the AI connector write a hole's extent after its size, in the Hole and Thread Note's words (2x ⌀8 THRU, ⌀5 ↧ 10, ⌀11 ↧ 6.5); it follows the hole until the Text after is changed by hand. Automatic views of one part have centre marks on their holes. (Fusion's hole notes; that its automatic drawing marks holes is from the work order, not checked against Fusion itself.) |
| Welding Symbol (2026-12-18) | SYMBOLS > Welding Symbol: click the joint's edge, then where the reference line starts; the dialog: Weld (fillet, square / V / bevel / U groove, plug or slot, spot), Side (arrow side below the line, other side above, both), Size and Length beside the symbol, All around (a circle at the bend), Field weld (a flag), Tail (process or note). It follows its edge like the other symbols; double-click to change it; the DXF on layer SYMBOLS |
| Hole Table (2026-12-18) | TABLES > Hole Table: click the view that looks into the holes, the origin (a corner of the part, or any point) and where the table's top left corner goes. Every hole the view shows end on gets a tag beside it (one letter per size, read from the top left: A1, A2, B1 ...) and a row TAG, X, Y (from the origin, in the drawing's units), SIZE (the Hole and Thread Note's words). It follows the design (holes moved, resized, added, taken away; the origin on its corner); Move, Delete (with its view), Export CSV, the DXF (TABLE; tags on TEXT) and the PDF's searchable text take it (`drawing_holetable.py`). How Fusion orders and letters the holes was not found: a guess |
| Threads seen end on (2026-12-18) | A tapped hole or a Thread step that is not modeled shows its thread in a view looking along it: ISO a thin three-quarter circle (its gap up and right) at the major diameter of an inside thread, at the minor diameter of an outside one; ASME a hidden circle. A Hole and Thread Note can stand on it. It follows the design and the sheet's standard (`drawing_holenote.sync_thread_marks`) |
| Revision Marker, Revision Cloud (2026-12-18) | SYMBOLS > Revision Marker: a click puts a triangle with a revision letter; SYMBOLS > Revision Cloud: two corners, a scalloped cloud round the area with the letter's triangle at its corner. The letter comes from the sheet's revision table (its newest chosen); drag, double-click, Undo, DXF / PDF like the other symbols |
| Title Block Layout, templates (2026-12-18) | MODIFY > Title Block Layout: the sheet's title block as a list of fields (name, caption, X, Y, width, height, text size; @projection and @standard hold the projection symbol and the standard) and its width and height; the sheet follows as they are typed (a field outside the block, two fields of one name, a name with spaces are said in the dialog); Add Field, Delete Field, Fission 180's (back to the original); OK is one undo step. Save as Template keeps the layout by name in the user's Fission 180 folder; Create Drawing's Template list offers it; a sheet added to the drawing and Sheet Settings keep it; the DXF and the PDF draw it (`drawing_templates.py`) |
| Revision Table (2026-12-18) | TABLES > Revision Table: the sheet's revision table in its frame's top right corner (row A "First release", today, the user); its dialog lists the rows REV / DESCRIPTION / DATE / BY to type into, Add Revision (the next letter: A, B ... without I, O, Q, S, X, Z, then AA; or the next number), Delete Row; OK is one undo step, Cancel puts it back; the newest revision goes into the title block's REV field (unless typed there). Double-click it to edit; Move, Export CSV, the DXF (TABLE) and the PDF's searchable text take it (`drawing_revisions.py`) |
| Sheet Settings (2026-12-18) | Right-click a sheet's tab > Sheet Settings...: Standard (ISO / ASME) and Size of that sheet (one undo step). The sheet is drawn again at its size with its title block and every field kept (Size follows); a new standard alone takes the size that stands where the old one did (A3 -> B); the projection follows the standard, the projected views going to the other side of their parent; what is now off the sheet is named, to be moved (`drawing_sheets.set_sheet_settings`). Fusion's place for this is not confirmed |
| Balloon | Click an edge of a component on a view (a click a hair beside the edge counts), then where the balloon goes: its number is the component's item; the next component, Enter / Esc ends; all balloons of one command are one undo step. Without a parts list it is refused ("make the parts list first (TABLES > Table)"); a click on empty paper says to click a component's edge |
| A balloon's arrow stays on its part (fixed 2026-12-17) | Every balloon on a base or projected view (the parts list's and the ones placed by hand) is attached to the part under its arrow: an arrow put a little beside the part goes onto its nearest edge. When the design changes (the part moved, grown or shrunk, the view centred again because a part was added or changed, an exploded view's storyboard changed, Undo) or the view is turned, the arrow goes where the part is now, onto the nearest visible edge of that part when its point is no longer on one; the circle stays where it was put. An arrow dragged by hand is attached where it was put and follows from there. Saved with the design (`drawing.follow_balloons`; balloons made before this are attached at the first change). Balloons on section, detail and broken views keep their place |
| Delete | Select views, dimensions, notes, balloons or the parts list on the sheet and press Del (or MODIFY > Delete): a view takes its dimensions, balloons, sections, details and projected views with it, one undo step |
| PDF without the window (2026-12-22) | An AI or a script without the window gets a PDF too: same page, lines, letters, layers, metadata and links; shaded views by their lines (`drawing_pdf_plain.py`) |
| Print (2026-12-22) | Ctrl+P in a drawing or File > Print: the system's print dialog, all sheets, the current one or a page range, 1:1 on paper of each sheet's own size or fitted. Where Qt has no printing plug-in (the Windows build now) all sheets go to a PDF that opens in the PDF viewer |
| Export PDF | EXPORT > Export PDF: Name (the drawing's), Sheets (All Sheets / Current Sheet), Location (the design's folder, or Documents), *Open the PDF afterwards* (ticked); Export writes the sheets as one vector PDF, each page its sheet's size (white paper, hatching, text), and opens it. An empty name or no folder is said in the dialog, which stays. The PDF has **layers** the viewer's layer panel switches on and off: Visible Edges, Hidden Edges, Centerlines and Center Marks, Hatching and Section Lines (also the section and break lines, detail circles), Dimensions and Annotations (also captions, notes, balloons, symbols, the parts list), Border and Title Block; all of its **text can be searched and copied** (dimensions, notes, captions as TechDraw prints them; the title block, Fission 180's leaders / symbols and the parts list, which TechDraw prints as outlines, get invisible text over them in osifont, embedded as a subset; a character osifont lacks, such as ′ ″ or Chinese, is kept as the text's ActualText, and a feature control frame's drawn symbol and diameter sign read as ⌖ ⌀); a URL (https://..., www....) or mailto: in a note, leader or title block field is a **clickable link**; the **document properties** are the title block's: Title, Author (Drawn By), Subject (Part Number - Description), Keywords (part number, material, scale, size), Creator Fission 180. With every layer on the page looks exactly as TechDraw printed it |
| Export CSV (wave 7) | EXPORT > Export CSV: the drawing's tables in a Table list (the one selected on the sheet first; a parts list, a bend table), Name ("<drawing> - Parts List"), Location; Export writes the header and one row per line of the table as CSV (UTF-8 with a byte order mark, CR LF lines, cells with commas quoted). A drawing with no table says to make the parts list first |
| Export DWG (wave 7) | EXPORT > Export DWG: with a DWG converter on the computer (LibreDWG's dxf2dwg, the ODA File Converter or QCAD: the ones FreeCAD's Preferences > Import-Export > DWG knows, as File > Export uses for the design) each sheet's DXF is converted to name.dwg; a converter that writes nothing is said in the dialog. Without one the dialog says a DWG needs a converter, names the three, and its button reads **Export DXF instead**: it writes the DXF (never a renamed DXF) |
| Export DXF | EXPORT > Export DXF: the same dialog (*Open afterwards* not ticked); All Sheets writes one DXF per sheet named after it ("name - Sheet 1.dxf"). The DXF (R12, the sheet in the drawing's units: a sheet in inches is written in inches since 2026-12-22, mm before; the unit is said in a comment at its top as R12 has no unit variable; Autodesk's forum says ASME drawings are written in inches, ISO ones in mm: no page of the help found; the header gives $EXTMIN / $EXTMAX and the sheet as $LIMMIN / $LIMMAX, 2026-12-18: it had $ACADVER only; FreeCAD's importer, ezdxf, dxfgrabber and dxf-parser read it; Insert DXF reads our comment as millimetres; dimension values as written on the sheet, tolerances on one line) has layers SHEET (frame, title block), VISIBLE, HIDDEN (not a hidden edge right under a visible one: 2026-12-18), a detail view's lines trimmed to its circle and the circle drawn the asked size (TechDraw cuts 1% beyond it and hides the rim under the white matting on the sheet; the DXF had that rim, 8.08 for 8: 2026-12-18), CENTER (centre marks, automated ones, centre lines, section lines with their bends), HATCH, DIMENSIONS (lines, arrows, values as on the sheet, ordinates, arc lengths), TEXT (notes, captions, balloons, leaders), SYMBOLS (feature control frames, datums, surface texture) and TABLE (the parts list) |
| The drawing follows the design | Immediately: the views, dimensions (their values), centre marks, title block, parts list and balloons update when the design changes (an edit in the timeline, Undo in the design, a component moved: since 2026-12-17 a view draws a moved component where it stands, also after Undo of the move), also after the design was saved and opened again |
| The drawing follows a component that moved (Drive Joints, a joint, a drag, Move, Undo of those) | The views showing that component's bodies are drawn again at once (`drawing.views_inside`, `drawing_ui._Observer._component_moved`), and so the exported PDF / DXF. Before (bug hunt 2026-12-18) they kept the old pose, "Up-to-date", even after a recompute: a view links its bodies, not their component, and moving a component changes only the component. Scenario `drawing_driven_assembly` |
| Dimensions stay on the edges they measure when a part moves or changes (Drive Joints, a joint, a drag, Move, Undo / Redo, save and reopen, a design edit) | Every dimension (linear, aligned, angular, radius, diameter, baseline and chain: all made by `drawing.add_dimension`) remembers which body edge or vertex each reference shows (`drawing_track.py`, maths in `drawing_track_core.py`; property `Fission180Sources3D`); before a moved part's views are redrawn TechDraw is told where those will be drawn (so its own exact-match correction re-attaches them), and once drawn every reference that does not show its source goes to the view element that does. Ordinate dimensions' anchors the same way. Before (bug hunt 2026-12-18) a dimension kept the number of the edge it was put on: after a drive a 20 mm dimension read 0. A dimension on a view whose lines are not the bodies' own (an exploded view, a breakout's trimmed copy) keeps TechDraw's behaviour. Undo / Redo: the references a dimension had just before them (right on the drawing still shown) are put back when they end, and TechDraw is told where the sources will be drawn, so the recompute FreeCAD runs before TechDraw has drawn the view reports nothing (before: "2d reference is a Line" once after Redo of a drive). Scenario `drawing_dimension_follow`; unit `test_drawing_track_core` |
| Undo / redo | Every command is one undo step on the design's undo list (Ctrl+Z / Ctrl+Y on the sheet or the quick-access buttons) |
| Drawings are files of their own | Drawings are saved inside the design's file and listed in the browser's **Drawings** folder: double-click (or right-click > Open Drawing) opens one, Rename, Delete (one undo step; its tab closes). Opening a drawing does not mark the design as changed |

### Added 2026-12-22 (parity round)

| What | How |
|---|---|
| Section Depth on half, offset and aligned sections | Slice and Distance count from each run of the cut line (`drawing_bent.py`). No Autodesk page says how Fusion measures it on a bent line: from each run is a Guess ("up to a specified distance beyond the section line") |
| Thread Edges | A box in the view dialogs, on by default (Autodesk: `DrawingViewPreferences.isShowThreadEdges`, default true; forum "Threads Fusion 360 drawings ?"). Threads that are not modeled show their thin lines from the side, in sections and dashed among the hidden edges (`drawing_threads.py`); end on as before |
| Hole and Thread Note, Hole Table | Copies made by patterns and mirrors count and say all the hole is; a bore without a Hole step (imported, revolved) with one wider bore or a cone on it reads as counterbored / countersunk; the table's origin can be the sharp corner of a rounded outline and follows it |
| Circles seen from the side | They are lines: they take dimensions and centre lines (every end face of a turned part) |
| Line styles | Centre lines are dash-dot, thread lines and hatching solid (TechDraw drew every cosmetic line dashed). Lines made before keep their look until drawn again |

## Known gaps (never faked)

| Fusion | Why not (yet) |
|---|---|
| A drawing is a separate document (.f2d) linked to a design version, with an out-of-date badge and Update | Fission 180 keeps drawings inside the design's file (FreeCAD's TechDraw pages live in the document of the parts they show), so a drawing is always up to date. There is no separate drawing file to share; export PDF / DXF for that |
| The Sheet Bar's thumbnails, Destination "an existing drawing" | The sheet bar shows names, not pictures; a new sheet takes the active sheet's size and title block (its size and standard can then be changed: Sheet Settings, below); a new drawing is always a new drawing |
| Templates (Browse, Template contextual environment, Add Title Block) | No Template environment: a title block's layout is edited in MODIFY > Title Block Layout (its fields and size), saved as a template there and chosen in Create Drawing's Template list; a sheet's standard and size are changed with Sheet Settings |
| Shaded and Shaded with Hidden Edges styles | TechDraw cannot render shading: the faces are filled with one light colour |
| Tangent Edges "Shortened" | TechDraw shows tangent edges full length or not at all |
| Exploded views: a breakout on an exploded view, trail lines hidden behind parts | (An exploded view shows the storyboard's end, as Fusion's does: spec 53, 53b; not a gap.) Its trail lines are cosmetic lines drawn on top (TechDraw does not hide them behind the parts); a breakout is refused on it with the reason. A body at the design's top level is not animated (Fusion animates components) and stays where it is |
| Breakout: a sketched spline profile picked in the dialog; components left out of the cut; "move the start point to the front" | The boundary is a polygon of clicked points (no spline), where it cuts material TechDraw draws ordinary lines (Fusion: a thin break line); every part is cut; the depth is measured from the front of the parts when the breakout is made and again after every change (so the start-point button is not needed). A section or detail view made from a view with a breakout shows the breakout too (TechDraw cuts and enlarges what the parent view draws); a break view of a view with a breakout shows the whole parts |
| A hairline at a bent section's jog; Distance cutting a line in two | Section Depth works on bent lines too since 2026-12-22 (below). Where the line jogs TechDraw still frames each hatched face with a hairline (Fusion draws none): the full edge line is switched off, the hairline is part of the face. TechDraw can only switch a whole line off: a line that is partly within the Distance shows whole. After a design change a big section's deeper lines are switched off once TechDraw has drawn it (Fission 180 looks again 1.5, 3, 6 and 12 s later) |
| Hatching in a detail view of a section; the next part's hatching turned the other way | TechDraw's detail has no hatching; every cut part has the same 45 degree lines |
| Detail boundary options (jagged / smooth, full boundary, connection line) | TechDraw draws a circle on the parent and the detail without a boundary |
| Create Sketch: Fusion's sketch environment with its Finish Sketch | A dialog on the sheet. Fusion's sketch does not follow the design either (it is not associative) |
| Break line styles; several breaks in one view; a break of a section view | One break per broken view, TechDraw's break lines |
| Center Mark Pattern's Auto-complete; telling a Hole feature from a Round Cut | The holes of a pattern are clicked one by one (no Auto-complete); Holes and Round Cuts both mark every inner round (Fission 180 cannot tell which feature made a cylinder) |
| Arrange Dimensions for ordinates and arc lengths | Lengths and angles only (Fission 180 draws ordinates and arc lengths itself) |
| Feature control frames and surface texture attached to a dimension; frames without a leader dragged under a dimension stay "associated" | They attach to edges (or stand alone on the paper) |
| ISO 2553's dashed identification line, weld contours and finishing symbols; a title block drawn freehand in a Template environment; a Hole Table's own column choice | Not built. The welding symbol follows AWS A2.4 placement (arrow side below the reference line, other side above it) in both standards; the revision table, markers and clouds are Fission 180's own (Fusion's were not found in its menus or help); a title block layout is a list of fields edited in a dialog (Title Block Layout); the Hole Table has fixed columns TAG, X, Y, SIZE |
| Leader with several segments; text styles (fonts, bold, lists, justification) in notes | One straight leader line with a landing; plain text |
| Tolerance on angles shown stacked | Angles take Symmetric / Deviation / Limits; Fit is refused for angles (there is no ISO fit for an angle) |
| Ordinate dimensions with separate X and Y origins, jogged ordinate leaders, an origin on an edge's middle | One origin point per set; straight leaders |
| A design's sketches in a drawing view (and so a sketch's centre line as a centre line) | A view draws the design's solid bodies only; sketches are not shown in drawing views at all |
| Custom tables; patent balloons; sub-assembly structure in the parts list; column choice and order; Renumber's Automatic type | The parts list lists the components the view shows, first level only, with fixed columns; Renumber gives the typed number to the clicked balloon (Fusion's "Balloon" type) |
| A DWG without a converter program; AutoCAD DWG with every sheet as a layout; uniform line weights in the PDF | FreeCAD (and its AppImage) has no DWG writer: a DWG is its DXF converted by LibreDWG, the ODA File Converter or QCAD when one is installed (looked for 2026-11-11: none is in the AppImage; writing the DWG format ourselves could not be checked against AutoCAD here, and a file AutoCAD refuses would be worse than an honest DXF). With a converter each sheet becomes its own DWG (the R12 DXF has no layouts) |
| PDF layers in a PDF/A file; layers for a view that is off the sheet | FreeCAD's PDF preferences can make Qt write PDF/A-1b, which forbids layers: such a file gets no layers, but the markers are still taken out (Qt paints them opaque there); the added text's osifont subset has a CIDSet, the XMP keeps Qt's PDF/A and xmpMM entries and says pdf:Trapped like the document information (links and metadata still), so the file stays PDF/A as far as Fission 180's additions go (not checked with veraPDF, not available here). PDF/X-4 (the same preference) keeps its PDF/X version, document ids and pdf:Trapped, and gets layers (X-4 allows them) but no link annotations (a print-ready page has none). Without an embeddable font no text is added to either. Qt does not print what is off the sheet, so a view that lies wholly outside it has nothing to sort |
| PDF: the title block's searchable text exactly over the drawn letters | The title block is an SVG that Qt prints as outlines; the searchable text is invisible text placed at the same point, stretched to the width Qt measures for the font the SVG asks for: selecting it highlights roughly, not glyph by glyph, where the letters are |
| PDF: centre lines told from hidden edges by their meaning | In a view TechDraw draws every edge at one stacking level; Fission 180 sorts them by how they are drawn: solid is visible, dashed at the view's hidden line width is hidden, any other dash (Fission 180's centre marks are dashed at 0.18 mm, centre lines dash-dot) is a centre line. An edge a person formats as dashed at the hidden width counts as hidden |
| Move with snapping, Move of the title block and border, Rotate about a picked point | Move takes views, tables, text and balloons by two points or typed distances (dimensions and Fission 180's leaders and symbols are dragged); the title block is part of the sheet; Rotate turns views about their middle |
| Title block attributes Mass, Project Folder, custom attributes | Not filled: the title block has fixed fields |

## FreeCAD / TechDraw facts this relies on

- **A Python event filter on a TechDraw view must go before the view is deleted** (crash
  found by Luca, 2026-10-16: closing a drawing closed the whole program). Closing a
  drawing's tab deletes `MDIViewPage` and its `QGVPage`; `~QWidget` sends one last event
  through the widget's own event filters, and PySide wrapping the half-deleted widget for
  Fission 180's `PageInput.eventFilter` segfaults (`QObject::property` in
  `PySide::getWrapperForQObject`). Nothing in the Python filter can guard it: it never
  runs. `PageInput` now watches the tab's `QMdiSubWindow` for its Close event (x, Window >
  Close) and a Gui document observer for `slotDeletedDocument` (closing the design deletes
  its tabs without a Close event), and takes its filters off first. Scenario
  `drawing_close` (x with the Base View dialog open, x after a view, Window > Close, the
  design closed with the drawing current).

Part 2 (2026-10-14):

- `DrawView.findParentPage()` crashes FreeCAD (a segfault in TechDraw) for a view that
  is on no page yet: `drawing.page_of` uses the InList only.
- `DrawViewDimension.getLinearPoints()` returns its points scaled, from the view's
  centre, with y down (the DXF's dimension lines were mirrored before).
- A dimension's tolerance texts show only with `EqualTolerance = False`; with
  `ArbitraryTolerances` the two `FormatSpecOver/UnderTolerance` strings are written as
  they are, stacked beside the value at `TolSizeAdjust` (TechDraw/Dimensions, 0.5 by
  default; Fission 180 sets 0.7 while it is on). A two-line `FormatSpec` (Arbitrary) shows
  limits stacked; `TheoreticalExact` draws the basic box.
- TechDraw files a "Drag Dimension" undo step whenever a selected dimension's value is
  laid out again (its text changed size) and then deselected: the Dimension dialog
  clears the selection before its own step, so one Undo takes back the dialog.
- A task panel's attribute must not shadow `taskui.Panel` methods (`feature`, `finish`,
  `schedule`...): an attribute `feature = None` made OK fail with "NoneType is not
  callable" and left the panel's mouse handler alive.
- `getGeometricCenter()` measures the parts with the 3D view's mesh; TechDraw centres a
  view on the exact bounding box (a copy without mesh): 0.02 mm apart on an R8 fillet.
  `drawing.centre_of` computes TechDraw's centre.
- `makeCosmeticVertex` takes y-up points (it inverts them itself); `makeCosmeticLine`
  too; `formatGeometricEdge(index, style, weight, colour, visible)` hides one edge by
  index (the sheet and the PDF respect it; `clearGeomFormats()` undoes all).
- `DrawViewSection` cuts its parent view's shape (`getShapeToCut` uses the BaseView's
  `getSourceShape()`), never its own `Source`: a section's depth cannot be given by a
  trimmed copy as its Source; Fission 180 switches the deeper lines off instead, matching
  them by geometry (`getEdgeByIndex(i)`: unscaled, from the section's middle, the same
  way up as `getVisibleEdges(True)`) against `TechDraw.projectEx` of the trimmed parts,
  centred where TechDraw centres a section (the box of the cut pieces in the view's
  axes), and again whenever the section's lines or the parts change.
- A boolean leaves the straight seam (or the join of two halves) of a hole's round face
  as an ordinary edge, which TechDraw's section draws as a hard line across the cut hole;
  such a line, covered by no other edge, is switched off the same way.
- `DrawViewPart.execute()` does nothing while the view's previous hidden-line removal
  still runs: a trimmed copy changed right after a recompute was missed by its view. The
  breakout's copy is a `Part::FeaturePython` linking the parts, so it is remade in the
  recompute before its view (its proxy class is found again when the file is opened).
- `TechDraw::DrawComplexSection` cuts along a sketch (CuttingToolWireObject) that lies
  square to the parent view's direction; `ProjectionStrategy` Offset for jogged / half
  sections, Aligned for angled ones; SectionNormal from the first segment.
- An SVG `DrawViewSymbol` is placed by its middle (X, Y), at its size in mm with
  ScaleType Custom and Scale 1; its texts and shapes go into the PDF as vectors.
- One PDF per page from `TechDrawGui.exportPageAsPdf`; TechDraw's "print all" writes
  every page of the document (all drawings), so Fission 180 merges the sheets' PDFs itself
  (`drawing_pdf.py`: Qt's PDFs have a plain cross-reference table).
- What Qt's PDF from TechDraw holds (FreeCAD 1.1.4, Qt 6.8.3, looked at 2026-10-22):
  vector paths in one Flate content stream per page, PDF 1.4, a plain cross-reference
  table; text TechDraw draws as text (dimensions, notes, captions, balloons, section
  letters) is real text in subset TrueType fonts with ToUnicode maps (searchable), but
  everything from an SVG (the template's title block and zone letters, `DrawViewSymbol`s:
  Fission 180's annotations and parts list) is outlines; no layers, no links; Title is the
  page's internal name ("Drawing001"), Creator "FreeCAD 1.1.4 TechDraw", Producer Qt, no
  author or subject. Qt also writes closepaths without a current point and colour
  operators without values, which viewers report as syntax errors (Fission 180's rewrite
  leaves them out: they draw nothing).
- Layers come from markers: Qt items Fission 180 puts into TechDraw's scene as children of
  each view item for the print, stacked by z-value between the kinds of things TechDraw
  draws in a view (`ZVALUE.h`: faces / hatching 10-41, edges 70 (hidden ones too: their
  60 is overwritten), centre marks 80, section / break lines 90, caption 0). TechDraw
  rebuilds a view's edges when it prints (`refreshViews`) but removes only its own
  primitives, so the markers stay. A marker under the template item crashed FreeCAD in
  the print (`ViewProviderTemplate::setMarkers`): none go there; what is printed before
  the first marker is the template. A marker's `type()` must not be Qt's default
  `UserType` (TechDraw's `QGCustomBorder`). A marker outside what a view covers makes the
  view's extent bigger and TechDraw put the view's caption under it: markers sit at the
  view's middle (its origin). Fully transparent painting is skipped by Qt's PDF writer:
  markers are painted with alpha 1/255 and taken out of the PDF.
- `TechDrawGui.getSceneForPage(page)` gives a page's scene even when its tab is closed (a
  sheet not shown); it comes back as a plain QObject and is cast to `QGraphicsScene`.
- Two prints of the same sheet can differ in a few anti-aliased pixels of SVG text (272 of
  340000 at 50 dpi); a print with markers and the next one without were identical.
- FreeCAD's MDI view is a QMainWindow: the sheet bar is a toolbar at its bottom. FreeCAD
  makes the MDI tabs movable (`setTabsMovable(True)`), so a new sheet's tab can take the
  old sheet's place.
- A page removed by Undo while its tab shows leaves the tab open: the tab of a page that
  is gone is closed after the deletion (`drawing_sheets_ui.close_orphans`).

- TechDraw computes the hidden-line views in a thread in the GUI: a view's edges appear a
  moment after a recompute (scenarios wait for them).
- `DrawPage.addView` centres a new view on the sheet; Fission 180 sets the position after
  adding it. Projection groups (`DrawProjGroup`) left their items unparented and at (0, 0)
  and could crash; Fission 180 makes independent views and keeps them lined up itself.
- A section's `Direction` must equal its `SectionNormal`, and both must be set before the
  section is added to the page, or the cut fails ("failed to create section CS"); its
  `SectionOrigin` is the cut line's middle in the model.
- A view's label shows only when hovered: Fission 180 writes the label as the view's
  `Caption` (also printed in the PDF).
- FreeCAD's default hatch colour is green with no opacity (0x00FF0000): section hatching
  never showed. Fission 180 sets the hatch colours of every section; the light theme's grey
  sheet colour (`TechDraw/Colors/PageColor`, `FaceColor`) is set to white while Fission 180
  is on (theme.py), also for the PDF.
- A broken view's break objects must be sketches (edges raised "TopoDS::Edge" errors).
- TechDraw formats dimensions in FreeCAD's current units only; an inch drawing in a mm
  session writes its dimension text itself (`Arbitrary`), and back.
- TechDraw shows a page's tab by setting the page's Visibility, which marks the document
  as changed; Fission 180 clears that mark when the design was saved.
- PySide ties items added to a scene to the Python wrapper of that scene: the preview
  outlines are added through one kept wrapper and marked, or they cannot be removed.
- FreeCAD's tree brings the tab of a selected object to the front ("Sync view"): the
  browser does not put drawings in FreeCAD's selection.
- When the widget with the keyboard is hidden (a timeline step rebuilt), Qt gives the
  keyboard to the next widget that takes Tab, and a drawing's tab that took it came to the
  front: the parts of a drawing's tab take the keyboard on click only.
- A view's cosmetic lines are drawn from its last recompute: a moved centre mark needs a
  recompute of its view.

Wave 7 (2026-11-11):

- **A balloon's X / Y and OriginX / OriginY are in its view's own units**: TechDraw draws
  them at value x the view's scale from the view's middle. `drawing.add_balloon_at` takes
  page points; `add_balloon` keeps TechDraw's units (the bend identifiers use it).
- TechDraw gives a full circle a vertex at its seam (3 o'clock on a disc seen end on): a
  click there took the vertex. `drawing_ui.pick_at` passes over a vertex that is only a
  closed edge's seam, and prefers an edge of the model to a cosmetic line through the same
  point (a centre mark's lines cross their circle at 3, 6, 9 and 12 o'clock).
- A sight line through the middle of a round part's outline edge lies along the round face:
  `distToShape` then finds nothing. Balloon anchors try a point 0.2 mm to either side.
- (2026-12-17) **A TechDraw view is drawn again only when a body it links changes**: a
  moved component (its `App::Part` Placement: Move, a joint, Undo of either) touches none of
  them, so the view kept the part where it stood (`doc.recompute()` left it "Up-to-date";
  only Undo showed it in the window, headless every move). `drawing.follow_placements`
  remembers where each view's components stood and draws a view again when they moved
  (with the window through `drawing_exploded.STALE`). A balloon's arrow is kept as a point
  on its body in the body's own coordinates (`Fission180BalloonAt`) and projected again with
  `centre_of` / `to_view`, which match TechDraw's own centring exactly, so an arrow still on
  its edge lands on TechDraw's line to 1e-3 mm.
- (2026-12-17) What follows the design on a drawing (balloons, centre marks, leaders, the
  parts list) is written outside any transaction, after the recompute. `undo_fast` takes
  TechDraw objects and the drawing's hidden copies as derived data (`undo_fast.derived`):
  those writes do not stop a later Undo / Redo from skipping the design's rebuild (they did:
  every Undo in a design with such a drawing rebuilt it), and after a fast Undo the
  drawing's objects left out of date are drawn again; `drawing_ui` also refreshes the
  drawings on Undo / Redo themselves (a fast Undo recomputes nothing). Checked by
  `Fission180Tests/headless/undo_drawing_check.py` (`test_undo_drawing_freecad.py`).
- **`DrawViewPart.execute()` does nothing while its last hidden-line removal still runs**
  (already known for breakouts). A view whose source changed outside a document recompute
  (an exploded view following its storyboard), or was changed twice in a row from a dialog,
  is noted in `drawing_exploded.STALE` and recomputed by `drawing_ui.recompute_stale` once
  Qt's thread pool is idle (`drawing_ui.hlr_busy`). The second look of `refresh_drawings`
  (centre marks following their holes) also waits for that instead of a fixed 1.5 s.
- A drawing dialog whose `__init__` raises (`DrawingError`) had already opened its undo step
  and taken the sheet's mouse: `drawing_ui._open_panel` puts such a half-made dialog away.
- `makeCosmeticLine` returns nothing for a view TechDraw has not made ready yet (a base
  view still following the mouse): an exploded view's trail lines are then drawn at the
  next refresh (`drawing_exploded.trails_drawn` / `sync_trails`).
- The drawing dialogs' lengths are in the drawing's units (`drawing_ui.LengthBox`,
  `unit_of` / `to_units` / `from_units`): an inch drawing read " mm" and "(mm)" before.
- `DrawViewPart.makeCosmeticCircle(centre, radius, style, weight)` exists in 1.1.4 (the
  bolt circle); `view.Rotation` turns a view about its middle.
- FreeCAD's DWG export is `importDWG.convertToDwg(dxf, dwg)`: LibreDWG (`dxf2dwg in -y -o
  out`), ODA (`ODAFileConverter indir outdir ACAD2000 DWG 0 1 name.dxf`) or QCAD (`dwg2dwg
  -f -o out in`), found through the Draft preference `TeighaFileConverter` or the PATH.

## Tests

Wave 7 scenarios (`book_drawings_*`, real clicks and keys, paced by state):
`book_drawings_views` (the drumstick: nothing follows the mouse before the parent view is
clicked, the click moves nothing; one-click Right and Top views; a taken side said; the
isometric view by a click beyond the long view's corner; Enter keeps three; undo / redo;
Automatic views that do not overlap, inside the frame, clear of the title block),
`book_drawings_partslist` (the six-component cutter: automatic views, TABLES > Parts List,
six balloons each on its part, apart, clear of views / table / title block, drawn on the
sheet where the drawing says (pixels); the list following a rename, a material and a new
component; Balloon by hand at 1:2; Export CSV read back; a second list refused and no
half-made dialog left), `book_drawings_export` (Export CSV with no table; Export DWG with
no converter: the notice and the DXF; with a stand-in converter: the DWG from the sheet's
real DXF; a converter that writes nothing; PDF and DXF still right; an inch drawing's Text, Section View and Move dialogs in inches),
`book_drawings_exploded` (a stand-in for the Animation workspace's contract: Exploded View
refused without a storyboard; Base View with Representation; the parts where the storyboard
puts them; undo / redo; a projected view; the parts list and balloons on the exploded view;
following the storyboard; another storyboard with a hidden part, Cancel; Model, undo; New
Drawing From Animation with Automatic views; save and reopen without the storyboards),
`book_drawings_animation` (the real Animation workspace with real input: Auto Explode: One Level with trail lines, Drawing > From Animation, Automatic views showing the storyboard's end with the trail lines, a parts list with balloons on it, CREATE > Exploded View on a plain drawing),
`book_drawings_component` (right-click a component > Create Drawing; an empty component
refused; centre mark, Dimension on the circle's seam point, text, title block, a second
sheet; the drawing following a design change), `book_drawings_tools` (Center Mark Pattern
with its refusal, undo / redo and following the design; Move by two clicks and by typed
distances; Rotate), `book_drawings_balloons` (Renumber, its undo and the numbers staying;
Align Balloons; Move on a balloon at 1:2). Unit tests `test_drawing_book.py` (projected
places by the view's box, the automatic layout, the balloon layout, pattern shapes,
renumbering, aligning, CSV).


Part 2 scenarios (real clicks; any Report-view error fails them): `drawing2_tolerance`
(the Dimension dialog: fit H7 with tolerances, as limits, undo / redo, symmetric,
Cancel, deviation, a wrong pair refused, text before / after and a symbol button,
precision, basic, reference, a custom fit H8/f7, an unknown class refused, Esc, the
DXF), `drawing2_ordinate` (ordinates from a corner on both axes, lined up, Esc, undo /
redo, baseline, chain, arc length and its refusal, following the design),
`drawing2_symbols` (leader and its refusal, feature control frame with two datums, a
non-number refused, two datums with their default letters, surface texture on an edge,
editing the frame into a composite one, undo / redo, the view dragged: everything goes
with it, the DXF), `drawing2_sheets` (the sheet bar, +, a base view and a section on
sheet 2, switching, rename in place, move with undo / redo, PDF of all sheets (2 pages)
and of the current one, a DXF per sheet, delete with undo / redo, deleting the first
sheet, the last one refused), `drawing2_sections` (offset section through two holes,
undo / redo, half section, Esc, Slice and Distance depth switching off the deeper lines,
hidden edges, the view label, depth refused on a bent line, an aligned section, no seam
line across a hole cut in half), `drawing2_breakout` (Esc, a breakout with a clicked
boundary and a typed depth: the hole inside shows, the floor hatched; undo / redo; a
second one refused; its dialog by double-click: a depth through the part, Default, undo;
following the design; an isometric view inherits it; the DXF; Remove and undo; save and
reopen; deleting the view takes the copy), `drawing2_views` (automated centre marks and centre
lines, undo / redo, hidden edges per view, edge extension and a dimension to its point,
the view label with undo, a text box dragged open, following the design),
`drawing2_update` (fillet edited in the timeline, a hole moved and resized, Undo in the
design: tolerances, ordinates, leaders, frames, marks, extensions, sections follow),
`drawing2_reopen` (save, close, open: everything back, the dialog edits and undoes,
still following the design), `drawing_pdf_layers` (Export PDF by its dialog: the six
layers, metadata from the title block, osifont subset, the title block, a leader and the
parts list searchable, the dimension once, two links, no marker left, nothing in Undo;
rendered: every layer on looks exactly like TechDraw's print, each layer alone shows only
its things; an A3 and an A4 sheet in one file with one set of layers; a projection
group's items), `drawing_pdf_archival` (hidden edges as thin as the centre marks: the
mark still on its own layer; the file about as big as TechDraw's print; ′ ″ and a frame's
symbols searchable; PDF/A-1b: no layers, no marker, CIDSet, XMP in step; PDF/X-4: its
identity kept, no links). Unit tests: `test_drawing_pdf_core.py` (the PDF reader /
writer, the font subset and its licence check, layers from markers, text read back,
links, the invisible text, metadata, PDF/A and PDF/X, unused objects dropped, poppler
reading the result), `test_drawing_fits.py`,
`test_drawing_dims_core.py`, `test_drawing_annot_core.py` (with the PDF merge),
`test_drawing_core.py` (section types).

Part 1:

- Scenarios (real clicks, keys and menus on the sheet; any Report-view error fails them):
  `drawing_new.py` (empty design refused, the dialog, the drawing's tab and ribbon, the
  title block, Base View by click, undo / redo, Esc, back to the design, the browser's
  Drawings folder), `drawing_views.py` (projected views in first angle, undo, dragging the
  base view, its dialog and Cancel, an ASME Automatic drawing), `drawing_section.py`
  (section through the hole, label, undo, Esc, hatching off), `drawing_detail.py` (detail
  of a fillet, label, Esc, Break View, Del), `drawing_dimensions.py` (every kind from the
  one command, undo, forced Diameter, Esc, isometric refused), `drawing_annotations.py`
  (centre mark, refusals, undo, centre line, text, title block typed / Cancel, Del),
  `drawing_export.py` (PDF read back and rendered: white paper, hatching, the caption; DXF
  read back: the hole, the dimension, centre mark, hatching, texts; empty name refused; an
  inch ASME drawing), `drawing_update.py` (fillet edited in the timeline, Undo in the
  design, the hole moved: views, dimensions, centre mark follow), `drawing_reopen.py`
  (Ctrl+S on the sheet, close, open, everything back, undo / redo after reopening, still
  following the design), `drawing_assembly.py` (Contents Select, Full Assembly, parts list
  and automatic balloons, Balloon command, refusals, a renamed component, a component moved
  and Undo: the view redrawn and every balloon's arrow still on its part, deleting a
  drawing from the browser and Undo); `book_drawings_exploded` E also checks the balloons
  follow the storyboard.
- Unit tests `Fission180Tests/unit/test_drawing_core.py` (sheets and scales, the title block
  template, projected and section maths, dimension inference and formats, parts-list rows
  and table, balloon spots, the balloon-following pieces, hatch lines, the DXF writer).
- Headless (real FreeCAD): `drawing_holetable_check.py`, `drawing_template_check.py`
  (2026-12-18, round 4; the thread circles in `drawing_holenote_check.py`); scenarios
  `drawing_hole_table`, `drawing_revision_marks`, `drawing_title_layout`.
- Headless (real FreeCAD): `drawing_holenote_check.py`, `drawing_revisions_check.py`,
  `drawing_sheet_check.py` (2026-12-18; run by the `test_drawing_*_freecad.py` of the same
  names); scenarios `drawing_hole_note`, `drawing_welding_symbol`, `drawing_revision_table`,
  `drawing_sheet_settings` (real clicks); unit tests `test_drawing_holenote.py`,
  `test_drawing_annot_core.WeldTests`, `test_drawing_core.RevisionTests / SheetSettingsTests`.
- Headless (real FreeCAD): `Fission180Tests/headless/drawing_followers_check.py`, run by
  `test_drawing_followers_freecad.py`: a mirrored component's own part number (parts list,
  two mirrors in one row, a typed number carried over, Properties, Export CSV, reopened)
  and balloons following a moved, a longer and an added part, a dragged arrow, reopened.
