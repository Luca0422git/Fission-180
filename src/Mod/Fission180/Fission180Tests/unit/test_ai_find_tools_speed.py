# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tool search keeps the words of the texts it reads at every search (S01-08:
approach_core._goal_words / _tool_words): the same tools with the same scores as the code before
it, for the GOALS phrases, every tool's own words and plain requests, on the real catalogue; a
changed text is read anew. Runs without FreeCAD."""

import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fission180.ai import approach_core as A  # noqa: E402
from test_ai_approach_core import TOOLS  # noqa: E402  (the real catalogue, as list_tools has it)


def old_find_tools(query, tools, limit=10):  # approach_core.find_tools, no words kept
    asked = set(A._words(query))
    if not asked:
        return []
    scores = {}
    for phrase, names in A.GOALS:
        goal_words = set(A._words(phrase))
        hit = len(asked & goal_words)
        if not hit:
            continue
        weight = 3.0 * hit / max(1.0, len(asked)) ** 0.5
        if set(A._words(phrase.split(",")[0])[:1]) & asked:
            weight += 1.0
        for rank, name in enumerate(names):
            if name in tools:
                scores[name] = scores.get(name, 0.0) + weight / (1.0 + 0.25 * rank)
    for name, entry in tools.items():
        own = set(A._words(name.replace("_", " ")))
        own |= set(A._words(entry.get("title", "")))
        ribbon = set(A._words(entry.get("ribbon", "")))
        about = set(A._words(A.purpose(entry.get("description", ""), limit=400)))
        score = 1.5 * len(asked & own) + 0.8 * len(asked & ribbon) + 0.4 * len(asked & about)
        if score:
            scores[name] = scores.get(name, 0.0) + score / max(1.0, len(asked)) ** 0.5
    low = query.lower()
    if A._A_NEW_THING.search(low) and not A._ONE_THERE.search(low) and "sheet metal" not in low:
        top = max(scores.values()) if scores else 0.0
        for rank, name in enumerate(n for n in A._MAKES_ONE):
            scores[name] = max(scores.get(name, 0.0), top) + 2.0 - 0.3 * rank
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [(name, round(score, 2)) for name, score in ranked[:limit] if score >= 0.5]


def _queries():
    rng = random.Random(8)
    found = [phrase for phrase, _names in A.GOALS]
    found += [
        "round the edges",
        "make it hollow",
        "turn a mesh into a solid",
        "cut a hole through the plate",
        "",
        "the",
        "3-D print it",
        "sheet-metal flange on the edge",
    ]
    words = sorted(
        {w for entry in TOOLS.values() for w in str(entry.get("description", "")).split()}
    )
    for name, entry in sorted(TOOLS.items())[:80]:
        found.append(name.replace("_", " "))
        found.append(entry.get("title", ""))
    for _ in range(150):
        found.append(" ".join(rng.sample(words, rng.randint(1, 6))))
    return found


class FindToolsSpeed(unittest.TestCase):
    def test_the_same_tools_and_scores(self):
        queries = _queries()
        self.assertGreater(len(queries), 300)
        hits = 0
        for limit in (3, 10):
            for query in queries:
                want = old_find_tools(query, TOOLS, limit)
                got = A.find_tools(query, TOOLS, limit)
                if want:  # (since blind round 2 far worse ones than the best are left out)
                    least = 0.4 * want[0][1]
                    self.assertGreaterEqual(min(row[1] for row in got), least - 0.01, query)
                    # (the scores are rounded: one right at the limit may be in or out)
                    want = [row for row in want if row[1] > least + 0.01]
                    got = [row for row in got if row[1] > least + 0.01]
                self.assertEqual(got, want, query)
                hits += bool(want)
        self.assertGreater(hits, 300)

    def test_a_changed_text_is_read_anew(self):
        tools = {"spin_widget": {"title": "Spin", "ribbon": "TOOLS", "description": "Turns it."}}
        self.assertEqual(A.find_tools("spin", tools), old_find_tools("spin", tools))
        self.assertEqual(A.find_tools("flywheel", tools), [])
        tools["spin_widget"]["title"] = "Flywheel"  # a changed title: its words are read anew
        self.assertEqual(A.find_tools("flywheel", tools), old_find_tools("flywheel", tools))
        self.assertEqual(A.find_tools("flywheel", tools), [("spin_widget", 1.5)])
        tools["spin_widget"]["title"] = None  # (not text: read every time, as before)
        self.assertEqual(A.find_tools("spin", tools), old_find_tools("spin", tools))


if __name__ == "__main__":
    unittest.main()
