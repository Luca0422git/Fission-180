# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the CONFIGURE panel's AI tools (gap G-66; runner.py runs SESSION after
its own, so every tool of the catalogue is called). The part: a 60 x 40 x 10 plate (24000 mm3),
its configuration Thick 15 mm (36000 mm3). The finer checks: configurations_check.py.

    freecadcmd -c "from Fission180Tests.headless import configuration_tools as c; c.main()"

runs these calls alone."""

import json


def _names(expected, active):
    def check(answer, run):
        data = json.loads(answer["text"])
        got = [c["name"] for c in data["configurations"]]
        now = [c["name"] for c in data["configurations"] if c["active"]]
        ok = got == expected and now == [active]
        return None if ok else "configurations %s, active %s" % (got, now)

    return check


def _two_files(answer, run):
    data = json.loads(answer["text"])
    ok = len(data["files"]) == 2 and not data["not_done"]
    return None if ok else "files %s, not done %s" % (data["files"], data["not_done"])


def _edit(action, **args):
    return {"tool": "edit_configurations", "args": dict(args, action=action)}


def _themes(action, **args):
    return {"tool": "edit_theme_tables", "args": dict(args, action=action)}


def _theme_table(wanted):
    """`wanted`: {theme: (its values, the configurations that use it)}."""

    def check(answer, run):
        (holder,) = json.loads(answer["text"])["theme_tables"]
        got = {t["name"]: (list(t["values"].values()), t["used_by"]) for t in holder["themes"]}
        return None if got == wanted else "themes %s" % got

    return check


SESSION = [
    {"tool": "new_design", "args": {"name": "Variants"}},
    {"tool": "list_configurations", "contains": ['"configured": false']},
    {
        "tool": "create_sketch",
        "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]},
        "save": "conf_sketch",
    },
    {
        "tool": "extrude",
        "args": {"profile": "$conf_sketch", "distance": 10},
        "save": "conf_extrude",
    },
    dict(_edit("add", name="Early"), expect="error", contains=["no configurations yet"]),
    _edit("create"),
    _edit(
        "add_columns",
        columns=[{"kind": "size", "target": "$conf_extrude", "size": "Distance"}],
    ),
    dict(_edit("add", name="Thick", values={"d1": 15}), contains=["Thick", "as before"]),
    dict(_edit("activate", configuration="Thick"), contains=["36000 mm3"]),
    {"tool": "list_configurations", "check": _names(["Variants", "Thick"], "Thick")},
    dict(_edit("delete", configuration="Variants"), expect="error", contains=["original"]),
    dict(_themes("make", columns=["d1"], name="Size"), contains=["'Size'", "as before"]),
    dict(_themes("rename_theme", theme_table="Size", theme="Theme 1", name="Flat")),
    dict(
        _themes("add_theme", theme_table="Size", name="Tall", values={"d1": 20}),
        contains=["'Tall'", "as before"],
    ),
    dict(
        _themes("use", theme_table="Size", theme="Tall", configuration="Thick"),
        contains=["48000 mm3"],
    ),
    dict(_themes("set_theme", theme_table="Size", theme="Tall", values={"d1": 15}),
         contains=["36000 mm3"]),
    dict(
        _themes("delete_theme", theme_table="Size", theme="Tall"),
        expect="error",
        contains=["used by Thick"],
    ),
    {
        "tool": "list_configurations",
        "check": _theme_table(
            {
                "Flat": (["10 mm"], ["Variants"]),
                "Theme 2": (["15 mm"], []),
                "Tall": (["15 mm"], ["Thick"]),
            }
        ),
    },
    dict(_themes("move_out", column="d1"), contains=["as before"]),
    {
        "tool": "export_configurations",
        "args": {"folder": "{tmp}/variants"},
        "check": _two_files,
    },
    # which of the two is strong enough (simulation_configurations.py; its own checks:
    # sim_configurations_check.py)
    {"tool": "solve_configurations", "args": {}, "expect": "error", "contains": ["study"]},
    {"tool": "create_study", "args": {"label": "Sizes"}},
    {
        "tool": "add_constraint",
        "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]},
    },
    {
        "tool": "add_load",
        "args": {
            "kind": "force",
            "on": [{"face": {"normal": [1, 0, 0], "count": 1}}],
            "magnitude": 100,
            "direction": "vector",
            "vector": [0, 0, -1],
        },
    },
    {
        "tool": "solve_configurations",
        "args": {"study": "Sizes", "target": 2, "csv": "{tmp}/sizes.csv"},
        "contains": ["solved 2 of 2", "the lightest of them is Variants", "sizes.csv"],
    },
    {"tool": "export_configuration_table", "args": {"path": "{tmp}/variants.xlsx"},
     "contains": ['"configurations": 2', '"columns": 1']},
    {"tool": "export_configuration_table", "args": {"path": "{tmp}/variants.txt"},
     "expect": "error", "contains": [".xlsx or .csv"]},
    _edit("set", configuration="Thick", values={"d1": 20}),
    {"tool": "import_configuration_table", "args": {"path": "{tmp}/variants.xlsx", "preview": True},
     "contains": ['"done": false', '"old": "20 mm"', '"new": "15 mm"']},
    {"tool": "import_configuration_table", "args": {"path": "{tmp}/variants.xlsx"},
     "contains": ["1 value changes in 1 configuration", "36000 mm3"]},
    {"tool": "import_configuration_table", "args": {"path": "{tmp}/variants.xlsx"},
     "contains": ["Nothing changes"]},
    {"tool": "add_configuration_series", "args": {"preview": True, "name": "T{d1}",
     "series": [{"column": "d1", "from": 5, "to": "2 cm", "step": 5}]},
     "contains": ["2 new configurations", "2 are there already", '"T5"', '"T20"', '"done": false']},
    {"tool": "add_configuration_series", "args": {"name": "T{d1}",
     "series": [{"column": "d1", "values": [5, "2 cm", 5]}]}, "contains": ["T5, T2 cm", "as before"]},
    {"tool": "add_configuration_series", "args": {"series": [{"column": "d1", "from": 5}]},
     "expect": "error", "contains": ["to is missing"]},
    {"tool": "check_configurations", "args": {"configurations": ["T5", "T2 cm"]},
     "contains": ["2 of 2 configurations can be built", '"volume_mm3": 12000', '"volume_mm3": 48000']},
    dict(_edit("activate", configuration="T2 cm"), contains=["48000 mm3"]),
    {"tool": "repair_configuration_table", "expect": "error", "contains": ["Nothing is wrong"]},
]  # fmt: skip


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] configuration tools", r["status"].upper(), r["label"], r["problems"])
