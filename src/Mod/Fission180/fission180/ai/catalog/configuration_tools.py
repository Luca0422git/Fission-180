# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for the CONFIGURE panel (gap G-66): one design in several variants, kept in a table.
The work is in fission180/ai/actions/configuration_actions.py, on the same code as the window
(fission180/configurations.py). Pure Python."""

from .kit import array, boolean, enum, free_object, integer, obj, schema, string
from .registry import define, example

ACTIONS = (
    "create", "add_columns", "remove_column", "move_column", "add", "duplicate", "set",
    "activate", "rename", "move", "delete", "switch",
)  # fmt: skip
THEME_ACTIONS = (
    "make", "move_in", "move_out", "rename", "remove", "add_theme", "set_theme", "rename_theme",
    "delete_theme", "use",
)  # fmt: skip
KINDS = (
    "parameter", "size", "suppress", "visibility", "material", "appearance", "insert",
    "part_number", "description", "sheet_metal_rule", "plastic_rule", "joint_limit",
    "joint_position", "hole_size", "thread_size", "text",
)  # fmt: skip
FORMATS = ("STEP", "STL (Binary)", "STL (ASCII)", "3MF", "OBJ", "USDZ")
LIMITS = ("angle.min", "angle.max", "angle.rest", "slide.min", "slide.max", "slide.rest")
NO_TARGET = ("part_number", "description", "plastic_rule")
NEEDS = {
    "add_columns": ("columns",),
    "remove_column": ("column",),
    "move_column": ("column", "position"),
    "duplicate": ("configuration",),
    "set": ("configuration", "values"),
    "activate": ("configuration",),
    "rename": ("configuration", "name"),
    "move": ("configuration", "position"),
    "delete": ("configuration",),
    "switch": ("component", "configuration"),
}


THEME_NEEDS = {
    "make": ("columns",),
    "move_in": ("column", "theme_table"),
    "move_out": ("column",),
    "rename": ("theme_table", "name"),
    "remove": ("theme_table",),
    "add_theme": ("theme_table",),
    "set_theme": ("theme_table", "theme", "values"),
    "rename_theme": ("theme_table", "theme", "name"),
    "delete_theme": ("theme_table", "theme"),
    "use": ("theme_table", "theme", "configuration"),
}


def _extra_themes(args, problems):
    for key in THEME_NEEDS.get(args.get("action"), ()):
        if key not in args:
            problems.append("action %s needs %s" % (args["action"], key))


def _size(description):
    return {"type": ["number", "string"], "description": description}


def _extra_series(args, problems):
    for i, item in enumerate(args.get("series") or []):
        if not isinstance(item, dict) or "values" in item:
            if isinstance(item, dict) and any(k in item for k in ("from", "to", "step")):
                problems.append("series[%d]: values, or from, to and step, not both" % i)
            continue
        for key in ("from", "to", "step"):
            if key not in item:
                problems.append("series[%d] needs values, or from, to and step (%s is missing)" % (i, key))


def _extra_edit(args, problems):
    for key in NEEDS.get(args.get("action"), ()):
        if key not in args:
            problems.append("action %s needs %s" % (args["action"], key))
    for i, column in enumerate(args.get("columns") or []):
        if not isinstance(column, dict):
            continue
        if column.get("kind") not in NO_TARGET and "target" not in column:
            problems.append("columns[%d]: kind %s needs target" % (i, column.get("kind")))
        if column.get("kind") == "size" and "size" not in column:
            problems.append("columns[%d]: kind size needs size (the label, e.g. Distance)" % i)
        if column.get("kind") == "joint_limit" and column.get("size") not in LIMITS:
            problems.append("columns[%d]: kind joint_limit needs size: %s" % (i, " | ".join(LIMITS)))
        if column.get("kind") == "joint_position" and column.get("size") not in ("angle", "slide"):
            problems.append("columns[%d]: kind joint_position needs size: angle | slide" % i)


define(
    "list_configurations",
    "List configurations",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table",
    "The variants (configurations) of the design: each one's name, whether it is the active one "
    "(the one the design shows now) and its values by column; the columns with their id, kind "
    "and name; off_with: steps that are off in it because one they stand on is suppressed; the theme "
    "tables (columns that change together) with their themes, each one's "
    "values and the configurations that use it; and the components here that show a "
    "configuration of another design. A design "
    "without a table answers configured: false (edit_configurations, action create, makes it).",
    schema({}),
    changes=False,
    needs=("design",),
    examples=[example({}, "every configuration with its values")],
)

define(
    "edit_configurations",
    "Edit configurations",
    "parameters",
    "SOLID > CONFIGURE > Create Configured Design, Configuration Table; browser > Switch "
    "Configuration",
    "Make and change the variants of one design, kept in a table (Fusion's Configurations). "
    "action: create (the table, with one configuration called name: the design as it is; with columns "
    "too, those at once) | add_columns "
    "(what differs between the configurations: columns of kind parameter (target: a user "
    "parameter's name), size (target: a step, size: its label, e.g. Distance, as "
    "list_parameters says), suppress (target: a step or component), visibility (a body or "
    "component), material or appearance (a body), insert (a component inserted from a design with "
    "configurations: which of them each row has), part_number or description (of the "
    "configuration itself, no target), sheet_metal_rule (a body), plastic_rule (a component, or "
    "no target: the design), joint_limit (a joint, size: angle.min, angle.max, angle.rest, slide.min, "
    "slide.max or slide.rest), joint_position (where a joint stands: size angle or slide), hole_size "
    "(a tapped, clearance or pipe hole: M6x1, M6, 1/8 NPT), thread_size (a Thread step), text (the "
    "words of a sketch's text)) | remove_column | move_column (to position, 1 is the first of its "
    "table) | add (a new configuration "
    "called name, a copy of the active one, with values) | duplicate | set (values of one "
    "configuration) | activate (the design becomes it) | rename | move (to position, 1 is the "
    "top one below the original) | delete | switch (a component that shows a configuration of "
    "another design shows another one). values: {column: value}, the column by its id or "
    "name; a size is a number in mm / degrees or text (a formula or a value with its unit), a "
    "parameter that holds a text takes that text, "
    "suppress and visibility take true / false (suppressed, shown), material, appearance and the "
    "rules a name of the libraries, a joint_limit null (off) or a size, insert a configuration's name of the inserted design. Only the active configuration changes the design; a size that "
    "would break it is refused with the reason. Values changed with other tools belong to "
    "the active configuration. The first configuration cannot be moved or deleted. One undo "
    "step a call. Columns that change together: edit_theme_tables. To insert one into another "
    "design: import_file with configuration.",
    schema(
        {
            "action": enum(ACTIONS, "what to do"),
            "configuration": string("the configuration's name"),
            "name": string("create: the first one's name; add: the new one's; rename: the new name"),
            "values": free_object("{column id or name: value}"),
            "columns": array(
                obj(
                    {
                        "kind": enum(KINDS, "what the column holds"),
                        "target": string("the parameter's name, or the step's, body's or component's id"),
                        "size": string(
                            "kind size: the size's label (Distance, Radius...); joint_limit: "
                            "angle.min...; joint_position: angle or slide"
                        ),
                    },
                    ["kind"],
                ),
                "create, add_columns: what differs",
                min_items=1,
            ),
            "column": string("remove_column, move_column: the column's id or name"),
            "position": integer(
                "move: 1 is right below the original one; move_column: 1 is the first column",
                minimum=1,
            ),
            "component": string("switch: the component's id"),
        },
        ["action"],
    ),
    extra=_extra_edit,
    needs=("design",),
    title_fn=lambda a: "AI: Configurations (%s)" % str(a.get("action", "")).replace("_", " "),
    examples=[
        example({"action": "create"}, "make the design a configured one"),
        example(
            {
                "action": "create",
                "name": "Short",
                "columns": [{"kind": "parameter", "target": "width"}],
            },
            "the design as it is becomes Short, with a column for its width; then add",
        ),
        example(
            {
                "action": "add_columns",
                "columns": [
                    {"kind": "parameter", "target": "width"},
                    {"kind": "suppress", "target": "Fillet1"},
                ],
            },
            "the width and a fillet differ",
        ),
        example(
            {"action": "add", "name": "Long", "values": {"width": 60}}, "a 60 mm wide variant"
        ),
        example({"action": "activate", "configuration": "Long"}, "show it"),
    ],
)


define(
    "edit_theme_tables",
    "Edit theme tables",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table > right-click > Create Theme Table, Move to",
    "A theme table holds columns of the configuration table that change together (a finish: "
    "colour and roughness; a size class: width, height and screw): its rows are themes, and "
    "each configuration names the theme it uses instead of every value. action: make (a theme "
    "table called name from columns; configurations with the same values share a theme) | "
    "move_in (a column into a theme table) | move_out (a column back to the main table; every "
    "configuration keeps its value) | rename | remove (the theme table and its columns) | "
    "add_theme (a theme called name, a copy of the theme like, else of the active "
    "configuration's, with values) | set_theme (values of a theme: every configuration that "
    "uses it follows) | rename_theme | delete_theme (one that no configuration uses) | use "
    "(configuration takes theme). Materials and appearances have a theme table of their own "
    "from the start. values as in edit_configurations; list_configurations shows the theme "
    "tables. One undo step a call.",
    schema(
        {
            "action": enum(THEME_ACTIONS, "what to do"),
            "theme_table": string("the theme table's name (or id)"),
            "theme": string("the theme's name"),
            "name": string("make, rename: the table's name; add_theme, rename_theme: the theme's"),
            "columns": array(string("a column's id or name"), "make: the columns", min_items=1),
            "column": string("move_in, move_out: the column's id or name"),
            "configuration": string("use: the configuration's name"),
            "like": string("add_theme: the theme to copy"),
            "values": free_object("{column id or name: value}, columns of this theme table"),
        },
        ["action"],
    ),
    extra=_extra_themes,
    needs=("design",),
    title_fn=lambda a: "AI: Theme Tables (%s)" % str(a.get("action", "")).replace("_", " "),
    examples=[
        example(
            {"action": "make", "columns": ["width", "height"], "name": "Size class"},
            "width and height are chosen together",
        ),
        example(
            {
                "action": "add_theme",
                "theme_table": "Size class",
                "name": "Large",
                "values": {"width": 80, "height": 30},
            },
            "one more size class",
        ),
        example(
            {
                "action": "use",
                "configuration": "Long",
                "theme_table": "Size class",
                "theme": "Large",
            },
            "the configuration Long takes it",
        ),
    ],
)


define(
    "export_configurations",
    "Export configurations",
    "import_export",
    "SOLID > CONFIGURE > Export Configurations",
    "Write configurations of the design to a file each, named <design>-<configuration>: all of "
    "them, or those named. The design stays on the configuration it shows. export writes the "
    "active one. Answers the files, and why one could not be made. Files that exist are not "
    "replaced unless the person agrees.",
    schema(
        {
            "folder": string("the folder to write into (a full path; made when missing)"),
            "configurations": array(string("a configuration's name"), "default: all", min_items=1),
            "format": enum(FORMATS, "the file type", default="STEP"),
        },
        ["folder"],
    ),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    needs=("design",),
    title_fn=lambda a: "AI: Export Configurations",
    examples=[
        example({"folder": "~/brackets"}, "a STEP file of every configuration"),
        example(
            {"folder": "~/prints", "configurations": ["Long"], "format": "3MF"}, "one of them"
        ),
    ],
)


define(
    "export_configuration_table",
    "Export the configuration table",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table > Spreadsheet > Export to a Spreadsheet",
    "Write the configuration table to a spreadsheet (.xlsx, or .csv): a line per configuration, a "
    "column per aspect, theme tables spelled out, the unit of a size in its heading (length (mm)), "
    "formulas and sizes in another unit as text, the ID of each line last. A person changes it in "
    "Excel, LibreOffice or Google Sheets and import_configuration_table reads it back. The design's "
    "parts themselves: export_configurations.",
    schema({"path": string("the file (a full path ending in .xlsx or .csv)")}, ["path"]),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    needs=("design",),
    title_fn=lambda a: "AI: Export Configuration Table",
    examples=[example({"path": "~/brackets.xlsx"}, "the table as a spreadsheet")],
)

define(
    "import_configuration_table",
    "Import the configuration table",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table > Spreadsheet > Import from a Spreadsheet",
    "Read a spreadsheet (.xlsx, .csv) back into the configuration table: a column headed "
    "Configuration names the lines, the other headings are the table's columns as "
    "export_configuration_table writes them. preview: true only answers what would change, what is "
    "new, what is renamed and what cannot be read (line, column, reason). Else the readable part is "
    "taken over, in one undo step, and what could not be read stays as it was and is told under "
    "not_read. Configurations and columns that are not in the file stay, unless delete_missing. A "
    "line with a new name is a new configuration; an empty cell in it takes the active "
    "configuration's value.",
    schema(
        {
            "path": string("the file (a full path)"),
            "preview": boolean("tell what would change, change nothing", default=False),
            "delete_missing": boolean(
                "delete the configurations the file has no line for (never the original one)",
                default=False,
            ),
        },
        ["path"],
    ),
    needs=("design",),
    title_fn=lambda a: "AI: Import Configuration Table",
    examples=[
        example({"path": "~/brackets.xlsx", "preview": True}, "what the file would change"),
        example({"path": "~/brackets.xlsx"}, "take it over"),
    ],
)

define(
    "add_configuration_series",
    "Add a series of configurations",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table > Add Series",
    "Many configurations in one call: a range of a size column (from, to, step, both ends in), a "
    "list of values of any column, and with several columns every combination of them (3 lengths x "
    "2 materials: 6). Everything else is as in the active configuration. name is a pattern: "
    "{column} stands for its value (a size without its unit), {material}, {n} for the number; left "
    "out: the values. A combination the table has already is not made again and is told. preview: "
    "true answers the count, names and values and adds nothing. At most 500 a call, one undo step; "
    "the design itself stays as it is. The columns must be in the table (edit_configurations, "
    "add_columns).",
    schema(
        {
            "series": array(
                obj(
                    {
                        "column": string("the column's id or name"),
                        "from": _size("the first value: a number in mm / degrees, or text with a unit"),
                        "to": _size("the last value"),
                        "step": _size("the step between two of them"),
                        "values": array(
                            {
                                "type": ["number", "string", "boolean"],
                                "description": "a value as edit_configurations takes it",
                            },
                            "instead of from, to and step: the values",
                            min_items=1,
                        ),
                    },
                    ["column"],
                ),
                "the columns that vary; the last one changes fastest",
                min_items=1,
                max_items=4,
            ),
            "name": string("the names' pattern, e.g. Arm {length} {material}"),
            "preview": boolean("tell what would be added, add nothing", default=False),
        },
        ["series"],
    ),
    extra=_extra_series,
    needs=("design",),
    title_fn=lambda a: "AI: Add Configuration Series",
    examples=[
        example(
            {"series": [{"column": "length", "from": 50, "to": 200, "step": 25}], "name": "Arm {length}"},
            "7 lengths",
        ),
        example(
            {
                "series": [
                    {"column": "length", "values": [50, 100]},
                    {"column": "material", "values": ["PLA", "Steel"]},
                ],
                "name": "Arm {length} {material}",
                "preview": True,
            },
            "what 2 lengths x 2 materials would add",
        ),
    ],
)

define(
    "check_configurations",
    "Check configurations",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table > Check All",
    "Build every configuration (or those named) aside, on a copy: the design is not touched and "
    "stays on the one it shows. For each: can_be_built, else why (the step that fails and the "
    "reason), its volume, mass, size (the box around all shown bodies) and number of bodies. Use it "
    "after changing the table or the design, before an export, and to compare variants.",
    schema(
        {"configurations": array(string("a configuration's name"), "default: all", min_items=1)},
    ),
    changes=False,
    needs=("design",),
    title_fn=lambda a: "AI: Check Configurations",
    examples=[example({}, "every configuration, built and measured")],
)

define(
    "repair_configuration_table",
    "Repair the configuration table",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table (of a design whose table is damaged)",
    "Put a damaged configuration table right (list_configurations answers configured: false and "
    "edit_configurations says it is damaged): every configuration, column and value that is whole is "
    "kept, the answer lists what is lost and what stands there instead. preview: true only tells. One "
    "undo step. A table made by a newer Fission 180 is not damaged and is left alone.",
    schema({"preview": boolean("tell what would be kept and lost, change nothing", default=False)}),
    needs=("design",),
    title_fn=lambda a: "AI: Repair Configuration Table",
    examples=[example({"preview": True}, "what could be kept")],
)
