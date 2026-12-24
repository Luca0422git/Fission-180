# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless calls of the ELECTRONICS workspace's AI tools (runner.py runs SESSION after its own, so every tool of the
catalogue is called). The finer checks: elec_ai_check.py.

    freecadcmd -c "from Fission180Tests.headless import elec_calls as c; c.main()"

runs these calls alone."""

SESSION = [
    {"tool": "new_design", "args": {"name": "Lamp"}},
    {"tool": "electronics_info", "args": {}, "expect": "error"},
    {"tool": "electronics_design", "args": {"action": "new", "name": "Lamp"}, "contains": ["Lamp"]},
    {"tool": "electronics_library", "args": {"words": "led 0805"}, "contains": ["LED 0805"]},
    {
        "tool": "electronics_schematic",
        "args": {
            "ops": [
                {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
                {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
                {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
            ]
        },
        "contains": ["LED_A", "D1.2"],
    },
    {"tool": "electronics_schematic", "args": {"ops": [{"do": "move", "refs": ["R9"], "by": [5, 0]}]}, "expect": "error"},
    {
        "tool": "electronics_board",
        "args": {"ops": [{"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]},
        "contains": ["nothing"],
    },
    {"tool": "electronics_check", "args": {"which": "drc"}, "contains": ["Nothing to complain about"]},
    {"tool": "electronics_simulate", "args": {}, "contains": ["V(LED_A)", "I(R1)"]},
    {"tool": "electronics_simulate", "args": {"analysis": "tran 1u"}, "expect": "error"},
    {"tool": "electronics_picture", "args": {"view": "board", "width": 600}},
    {"tool": "electronics_picture", "args": {"view": "schematic", "width": 600}},
    {"tool": "electronics_to_design", "args": {}, "contains": ["3D design"]},
    {"tool": "electronics_info", "args": {"show": ["parts", "routing"]}, "contains": ["R1", "330"]},
    {
        "tool": "electronics_part",
        "args": {"ops": [{"do": "copy", "part": "LED 0805", "name": "Status LED"}, {"do": "set", "part": "Status LED", "value": "Green", "fields": {"MPN": "none"}}]},
        "contains": ["Status LED", "can_be_placed"],
    },
    {"tool": "electronics_part", "args": {"ops": [{"do": "set", "part": "LED 0805", "value": "Green"}]}, "expect": "error"},
    {"tool": "electronics_library_files", "args": {"action": "export", "path": "{tmp}/lamp-parts", "name": "mine"}, "contains": ["mine.kicad_sym"]},
    {"tool": "electronics_library_files", "args": {"action": "look", "path": "{tmp}/lamp-parts/mine.kicad_sym"}, "contains": ["Status LED", "LGPL"]},
    {"tool": "my_library", "args": {"action": "search", "search": "status led"}},
    {"tool": "my_library", "args": {"action": "insert", "part": "no such part"}, "expect": "error"},
    {"tool": "electronics_export", "args": {"folder": "{tmp}/lamp-board", "zip": True}, "contains": [".zip"]},
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] electronics calls", r["status"].upper(), r["label"], r["problems"])
