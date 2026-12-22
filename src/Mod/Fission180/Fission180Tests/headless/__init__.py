# SPDX-License-Identifier: LGPL-2.1-or-later
"""Calls every AI tool in real FreeCAD without a window (see runner.py)."""

import os

# The checks drive the AI tools like scripts: the rule that an AI names what it makes before its
# next change is off (run_tests.sh sets it too; here for a check run by itself). Its own tests
# turn it on (naming.FORCE).
os.environ.setdefault("FISSION180_AI_NAMES", "off")
