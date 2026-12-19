"""Adjustable ranking of layout-budget trial proofs."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from mdprint.qt_gui import budget


def trial(columns, body, gap, sheets, warnings=0, findings=0, current=False, tighter=False):
    result = SimpleNamespace(stats={"markdown_warnings": [f"w{i}" for i in range(warnings)]},
                            content_findings=[("p", f"f{i}") for i in range(findings)],
                            sheets=sheets)
    return budget.Trial(columns, body, gap, SimpleNamespace(result=result),
                        tuple(range(sheets)), tuple(range(sheets)), current, tighter)


class BudgetRankingTest(unittest.TestCase):
    def test_ranking_presets_pick_distinct_winners(self):
        dense = trial(4, 7.5, 0.8, 3, warnings=0)
        readable = trial(3, 8.0, 0.8, 4, warnings=0)
        fragmented = trial(3, 8.0, 0.8, 3, warnings=8, findings=2)
        options = [fragmented, readable, dense]

        def first(ranking):
            limits = budget.Budget(3, 8.0, 8.0, 0.8, 0.8, ranking)
            return budget.rank_trials(options, limits)[0]

        self.assertIs(first("Density first"), dense)
        self.assertIs(first("Readability first"), readable)
        self.assertIs(first("Fragmentation first"), dense)
        self.assertIs(first("Balanced"), dense)

    def test_ranking_penalises_out_of_limits_and_tighter_candidates(self):
        inside = trial(4, 8.0, 0.8, 3)
        outside = trial(4, 7.0, 0.8, 3)
        limits = budget.Budget(3, 8.0, 8.0, 0.8, 0.8, "Balanced")
        self.assertLess(budget.trial_score(inside, limits), budget.trial_score(outside, limits))
        tighter = trial(4, 8.0, 0.8, 3, tighter=True)
        self.assertGreater(budget.trial_score(tighter, limits), budget.trial_score(inside, limits))

    def test_ranking_is_sorted_lower_score_and_stable_on_ties(self):
        a = trial(4, 8.0, 0.8, 2)
        b = trial(3, 8.0, 0.8, 2)
        limits = budget.Budget(2, 8.0, 8.0, 0.8, 0.8, "Balanced")
        ordered = budget.rank_trials([a, b], limits)
        self.assertEqual([item.sheets for item in ordered], [2, 2])
        self.assertEqual(ordered[0].columns + ordered[1].columns, 7)
        self.assertTrue(all(score >= 0 for score in
                            (budget.trial_score(item, limits) for item in ordered)))


if __name__ == "__main__":
    unittest.main()
