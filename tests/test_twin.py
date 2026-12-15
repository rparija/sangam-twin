import csv
import io
import unittest

from twin.experiment import chart, compare, csv_results, portal_results, study, trial
from twin.data import fit_route_ticks, ingest, report
from twin.model import HORIZON, SHORTAGE_START, HOLDING_SLOTS, Move, Twin


class TwinTests(unittest.TestCase):
    def test_reference_fit_and_holdout(self):
        self.assertEqual(fit_route_ticks(ingest()), (5, 7))
        self.assertEqual(report()['equal_mix_absolute_error_hours'], 0.1)

    def test_shared_prefix_and_shortage_crews(self):
        a, b = Twin(severity=0), Twin(severity=4)
        for _ in range(SHORTAGE_START):
            a.advance()
            b.advance()
        self.assertEqual(a.executed, b.executed)
        self.assertEqual(a.history, b.history)
        self.assertFalse(b.pair_available(Move(7, b.tick, 3, 3), b.tick + 1))
        self.assertTrue(b.pair_available(Move(7, b.tick, 1, 1), b.tick + 1))

    def test_joint_executes_feasible_moves(self):
        twin = trial(1444, 40, 4, 'C')
        self.assertEqual(twin.tick, HORIZON)
        self.assertEqual(twin.violations, 0)
        self.assertGreater(len(twin.executed), 0)
        self.assertEqual(twin.metrics()['evacuated'] + twin.metrics()['backlog'], twin.size)
        self.assertTrue(all(row['holding'] <= HOLDING_SLOTS for row in twin.history))
        self.assertTrue(all(twin.containers[m.container].rail_eligible for m in twin.executed.values() if m.rail))
        self.assertTrue(any(m.rail for m in twin.executed.values()))

    def test_repeatable_operational_outcomes(self):
        a = trial(1444, 18, 4, 'C')
        b = trial(1444, 18, 4, 'C')
        self.assertEqual(a.executed, b.executed)
        self.assertEqual(a.history, b.history)

    def test_comparison_exports_same_runs(self):
        report = compare([11, 12], 14, 4)
        self.assertEqual(len(report['runs']), 6)
        self.assertEqual(len(csv_results(report).splitlines()), 7)
        self.assertIsNone(report['summary']['C']['constraint_violations']['pct_vs_a'])

    def test_fixed_cohort_includes_backlog(self):
        twin = Twin(size=3)
        twin.tick = HORIZON
        c = twin.containers[0]
        twin.executed[c.id] = Move(c.id, c.arrival + 5)
        metrics = twin.metrics()
        expected = (6 + sum(HORIZON - other.arrival for other in twin.containers[1:])) / 6
        self.assertEqual(metrics['cohort_hours_through_cutoff'], expected)
        self.assertEqual(metrics['dwell_hours'], 3)
        self.assertEqual(metrics['backlog'], 2)
        self.assertAlmostEqual(metrics['completion_rate_pct'], 100 / 3)

    def test_study_exports_share_id_severities_and_seeds(self):
        report = study([1444, 1445], 5, [3, 4])
        rows = list(csv.DictReader(io.StringIO(csv_results(report))))
        self.assertEqual(len(rows), 12)
        self.assertEqual({row['run_id'] for row in rows}, {report['run_id']})
        self.assertEqual({row['severity'] for row in rows}, {'3', '4'})
        self.assertEqual({row['seed'] for row in rows}, {'1444', '1445'})
        self.assertIn(report['run_id'], chart(report))
        self.assertIn(report['run_id'], portal_results(report))

    def test_rail_restrictions(self):
        twin = Twin()
        self.assertFalse(twin.static_feasible(Move(1, 20)))
        self.assertFalse(twin.static_feasible(Move(0, 11)))
        self.assertTrue(twin.static_feasible(Move(0, 12)))
