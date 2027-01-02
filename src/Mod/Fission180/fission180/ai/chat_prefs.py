# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the AI chat keeps its settings and its keys (fission180/ai/chat_ui.py re-exports
these). Nothing heavy is imported here: the AI panel and Home list the chat's AIs at
start-up with it, without loading the chat, the tool catalogue and the documentation index
(S02-15)."""

import os

import FreeCAD as App

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/AI"  # no-tr


def secrets_folder():
    return os.path.join(App.getUserAppDataDir(), "Fission180", "secrets")


def key_name(provider):
    return "ai.%s" % provider
