# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for the CONFIGURE panel (gap G-66): one design in several variants, kept in a table.
The work is in fission180/ai/actions/configuration_actions.py, on the same code as the window
(fission180/configurations.py). Pure Python."""

from .kit import array, enum, free_object, integer, obj, schema, string
from .registry import define, example

ACTIONS = (
    "create", "add_columns", "remove_column", "add", "duplicate", "set", "activate", "rename",
    "move", "delete", "switch",
)  # fmt: skip
KINDS = (
    "parameter", "size", "suppress", "visibility", "material", "appearance", "insert",
    "part_number", "description", "sheet_metal_rule", "plastic_rule",
)  # fmt: skip
FORMATS = ("STEP", "STL (Binary)", "STL (ASCII)", "3MF", "OBJ", "USDZ")
NO_TARGET = ("part_number", "description", "plastic_rule")
NEEDS = {
    "add_columns": ("columns",),
    "remove_column": ("column",),
    "duplicate": ("configuration",),
    "set": ("configuration", "values"),
    "activate": ("configuration",),
    "rename": ("configuration", "name"),
    "move": ("configuration", "position"),
    "delete": ("configuration",),
    "switch": ("component", "configuration"),
}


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


define(
    "list_configurations",
    "List configurations",
    "parameters",
    "SOLID > CONFIGURE > Configuration Table",
    "The variants (configurations) of the design: each one's name, whether it is the active one "
    "(the one the design shows now) and its values by column; the columns with their id, kind "
    "and name; and the components here that show a configuration of another design. A design "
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
    "action: create (the table, with one configuration: the design as it is) | add_columns "
    "(what differs between the configurations: columns of kind parameter (target: a user "
    "parameter's name), size (target: a step, size: its label, e.g. Distance, as "
    "list_parameters says), suppress (target: a step or component), visibility (a body or "
    "component), material or appearance (a body), insert (a component inserted from a design with "
    "configurations: which of them each row has), part_number or description (of the "
    "configuration itself, no target), sheet_metal_rule (a body), plastic_rule (a component, or "
    "no target: the design)) | remove_column | add (a new configuration "
    "called name, a copy of the active one, with values) | duplicate | set (values of one "
    "configuration) | activate (the design becomes it) | rename | move (to position, 1 is the "
    "top one below the original) | delete | switch (a component that shows a configuration of "
    "another design shows another one). values: {column: value}, the column by its id or "
    "name; a size is a number in mm / degrees or text (a formula or a value with its unit), "
    "suppress and visibility take true / false (suppressed, shown), material, appearance and the "
    "rules a name of the libraries, insert a configuration's name of the inserted design. Only the active configuration changes the design; a size that "
    "would break it is refused with the reason. Values changed with other tools belong to "
    "the active configuration. The first configuration cannot be moved or deleted. One undo "
    "step a call. To insert one into another design: import_file with configuration.",
    schema(
        {
            "action": enum(ACTIONS, "what to do"),
            "configuration": string("the configuration's name"),
            "name": string("add: the new one's name; rename: the new name"),
            "values": free_object("{column id or name: value}"),
            "columns": array(
                obj(
                    {
                        "kind": enum(KINDS, "what the column holds"),
                        "target": string("the parameter's name, or the step's, body's or component's id"),
                        "size": string("kind size: the size's label (Distance, Radius...)"),
                    },
                    ["kind"],
                ),
                "add_columns: what differs",
                min_items=1,
            ),
            "column": string("remove_column: the column's id or name"),
            "position": integer("move: 1 is right below the original one", minimum=1),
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
