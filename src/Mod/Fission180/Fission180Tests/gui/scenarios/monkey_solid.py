# SPDX-License-Identifier: LGPL-2.1-or-later
"""A careless user for 150 random actions, always the same ones (monkey.py)."""

from Fission180Tests.gui import monkey

monkey.run("monkey_solid", seed=1, actions=150)
