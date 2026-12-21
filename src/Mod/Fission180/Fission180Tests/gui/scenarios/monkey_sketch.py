# SPDX-License-Identifier: LGPL-2.1-or-later
"""A careless user in and around sketches for 150 random actions, always the same ones
(monkey.py)."""

from Fission180Tests.gui import monkey

monkey.run("monkey_sketch", seed=1, actions=150, in_sketch=True)
