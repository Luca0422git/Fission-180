# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every configuration of a design built one after the other, in a command-line FreeCAD of its own
(configurations_rows.py starts it; track D2).

Started as `freecadcmd configurations_worker.py` with the job's folder in FISSION180_ROWS_JOB. The folder
holds job.json ({"design": a copy of the design, "rows": [row ids]}). For each row it writes a line of
JSON to results.jsonl: {"begin": id} before it builds it, then what configurations_rows.measured says of
it. The last line is {"end": true}, or {"error": words} when the design cannot be read at all.
"""

import json
import os
import sys


def main():
    folder = os.environ.get("FISSION180_ROWS_JOB", "")
    if not folder:
        return
    out = open(os.path.join(folder, "results.jsonl"), "a", encoding="utf-8")

    def tell(data):
        out.write(json.dumps(data) + "\n")
        out.flush()

    try:
        with open(os.path.join(folder, "job.json"), "r", encoding="utf-8") as handle:
            job = json.load(handle)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if root not in sys.path:
            sys.path.insert(0, root)
        import FreeCAD as App

        from fission180 import configurations_rows, joints

        joints.own_solver_off()
        doc = App.openDocument(job["design"], True)
        for row_id in job["rows"]:
            tell({"begin": row_id})
            tell(configurations_rows.measured(doc, row_id))
        tell({"end": True})
    except Exception as exc:
        tell({"error": str(exc) or exc.__class__.__name__})
    out.close()
    sys.stdout.flush()
    os._exit(0)  # no slow shutdown of the application for a finished job


if os.environ.get("FISSION180_ROWS_JOB"):
    main()
