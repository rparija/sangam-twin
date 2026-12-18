import csv
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import io
import json
from threading import Thread
import unittest

from twin import api
from twin.experiment import (baseline, chart, compare, csv_results, portal_results, run_id, study, trial)
from twin.data import HOLDOUTS, fit_route_ticks, ingest, report
from twin.model import (CREWS, HORIZON, RAIL_CAPACITY, RAIL_DEPARTURES, SHORTAGE_START, HOLDING_SLOTS, WINDOW, Move,
                        Twin, workload)
from twin.optimizer import TIE_SCALE, tie_break
from twin.validate import breaches, service_timing


class TwinTests(unittest.TestCase):
    def test_reference_fit_and_holdouts(self):
        self.assertEqual(fit_route_ticks(ingest()), (5, 7))
        calibration = report()
        self.assertEqual(tuple(calibration['holdout_months']), HOLDOUTS)
        self.assertEqual(len(HOLDOUTS), 4)
        self.assertEqual(calibration['max_holdout_error_hours'], 0.2)

    def test_bookings_fit_the_fleet_and_the_trains(self):
        containers = workload(1444, 40)
        self.assertEqual([c.appointment for c in containers if c.appointment > c.ready][-1], 42)
        for departure in RAIL_DEPARTURES:
            self.assertLessEqual(sum(c.rail_eligible and c.rail_due == departure for c in containers), RAIL_CAPACITY)

    def test_booked_day_works_without_a_shortage(self):
        quiet = baseline([1444, 1445, 1446], 40)['summary']
        self.assertEqual(quiet['evacuated']['mean'], 40)
        self.assertGreaterEqual(quiet['on_time_pickups_pct']['mean'], 95)
        self.assertEqual(quiet['missed_rail']['mean'], 0)

    def test_shared_prefix_and_shortage_crews(self):
        a, b = Twin(severity=0), Twin(severity=4)
        for _ in range(SHORTAGE_START):
            a.advance()
            b.advance()
        self.assertEqual(a.executed, b.executed)
        self.assertEqual(a.history, b.history)
        self.assertFalse(b.pair_available(Move(7, b.tick, 3, 3), b.tick + 1))
        self.assertTrue(b.pair_available(Move(7, b.tick, 1, 1), b.tick + 1))

    def test_conventional_dispatch_uses_any_free_crew_and_the_booked_mode(self):
        twin = trial(1444, 40, 4, 'A')
        road = [m for m in twin.executed.values() if not m.rail]
        self.assertTrue(any(m.trailer != m.container % CREWS for m in road))
        self.assertTrue(all(m.tick >= twin.containers[m.container].appointment for m in road))
        self.assertTrue(all(m.rail == twin.containers[m.container].rail_eligible for m in twin.executed.values()))
        self.assertEqual(breaches(twin), {})

    def test_joint_executes_feasible_moves(self):
        twin = trial(1444, 40, 4, 'C')
        self.assertEqual(twin.tick, HORIZON)
        self.assertEqual(twin.violations, 0)
        self.assertEqual(breaches(twin), {})
        self.assertGreater(len(twin.executed), 0)
        self.assertEqual(twin.metrics()['evacuated'] + twin.metrics()['backlog'], twin.size)
        self.assertTrue(all(row['holding'] <= HOLDING_SLOTS for row in twin.history))
        self.assertTrue(all(twin.containers[m.container].rail_eligible for m in twin.executed.values() if m.rail))
        self.assertTrue(any(m.rail for m in twin.executed.values()))
        self.assertEqual(set(twin.solver_calls) - {'OPTIMAL', 'no feasible candidates'}, set())

    def test_trucks_leave_until_the_cutoff(self):
        twin = trial(1444, 40, 4, 'A')
        self.assertGreaterEqual(max(m.tick for m in twin.executed.values() if not m.rail), HORIZON - 4)

    def test_repeatable_operational_outcomes_and_run_id(self):
        a = trial(1444, 18, 4, 'C')
        b = trial(1444, 18, 4, 'C')
        self.assertEqual(a.executed, b.executed)
        self.assertEqual(a.history, b.history)
        first, second = compare([11, 12], 14, 4), compare([11, 12], 14, 4)
        self.assertEqual(first['run_id'], second['run_id'])
        second['runs'][0]['solver_ms'] = 123456.0
        self.assertEqual(first['run_id'], run_id(second))

    def test_tie_break_stays_below_one_objective_unit(self):
        values = sorted(tie_break(Move(c, t, k, k)) for c in range(60) for t in range(HORIZON) for k in range(-1, CREWS))
        self.assertLess(sum(values[-60:]), TIE_SCALE)

    def test_comparison_exports_same_runs(self):
        results = compare([11, 12], 14, 4)
        self.assertEqual(len(results['runs']), 6)
        self.assertEqual(len(csv_results(results).splitlines()), 7)
        self.assertIsNone(results['summary']['C']['constraint_violations']['pct_vs_a'])
        self.assertEqual(results['independent_check']['breaches'], {})

    def test_cohort_metrics_include_unserved_work(self):
        twin = Twin(size=4)
        twin.tick = HORIZON
        c = twin.containers[0]
        twin.executed[c.id] = Move(c.id, c.arrival + 5)
        metrics = twin.metrics()
        expected = (6 + sum(HORIZON - other.arrival for other in twin.containers[1:])) / 8
        self.assertEqual(metrics['cohort_hours_through_cutoff'], expected)
        self.assertEqual(metrics['dwell_hours'], 3)
        self.assertEqual(metrics['backlog'], 3)
        trucks = [x for x in twin.containers if not x.rail_eligible]
        self.assertEqual(metrics['truck_wait_cohort_minutes'], round(sum((HORIZON - x.inbound) * 30 for x in trucks) / len(trucks), 2))
        self.assertEqual(metrics['longest_truck_wait_minutes'], max((HORIZON - x.inbound) * 30 for x in trucks))
        self.assertEqual(metrics['missed_pickups'], sum(x.appointment + WINDOW < HORIZON for x in trucks))
        self.assertEqual(metrics['on_time_pickups_pct'], 0)

    def test_study_exports_share_id_severities_and_seeds(self):
        results = study([1444, 1445], 8, [3, 4])
        rows = list(csv.DictReader(io.StringIO(csv_results(results))))
        self.assertEqual(len(rows), 12)
        self.assertEqual({row['run_id'] for row in rows}, {results['run_id']})
        self.assertEqual({row['severity'] for row in rows}, {'3', '4'})
        self.assertEqual({row['seed'] for row in rows}, {'1444', '1445'})
        self.assertIn(results['run_id'], chart(results))
        self.assertIn(results['run_id'], portal_results(results))
        self.assertEqual(len(results['comparisons'][0]['sensitivity']), 3)
        self.assertIn('G', results['comparisons'][0]['ablation']['policies'])
        self.assertEqual(results['no_shortage_baseline']['scenario']['severity'], 0)

    def test_early_service_counts_in_the_submission_workloads(self):
        early = {policy: [] for policy in 'ABC'}
        for severity in (3, 4):
            for policy in 'ABC':
                total = 0
                for seed in range(1444, 1454):
                    twin = trial(seed, 40, severity, policy)
                    timing = service_timing(twin)
                    by_window_end = timing['before_booked_time'] + timing['booked_time_to_window_end']
                    self.assertEqual(twin.metrics()['on_time_pickups_pct'], round(100 * by_window_end / sum(timing.values()), 2))
                    total += timing['before_booked_time']
                early[policy].append(total)
        self.assertEqual(early, {'A': [0, 0], 'B': [47, 30], 'C': [11, 7]})

    def test_rail_restrictions(self):
        twin = Twin()
        self.assertFalse(twin.static_feasible(Move(1, 20)))
        self.assertFalse(twin.static_feasible(Move(0, 11)))
        self.assertTrue(twin.static_feasible(Move(0, 12)))
        self.assertFalse(twin.static_feasible(Move(0, 12, 0, 0)))



class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        quiet = type('Quiet', (api.Handler,), {'log_message': lambda *args: None})
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), quiet)
        Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path, headers=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=300)
        connection.request('GET', path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_published_evidence_is_served_whole_and_by_range(self):
        listing = api.manifest()
        response, body = self.get('/api/submission')
        self.assertEqual(response.status, 200)
        frozen = json.loads(body)
        self.assertEqual(frozen['results']['run_id'], listing['submission_run'])
        self.assertEqual(frozen['zip'], f"/evidence/{listing['submission_zip']}")
        self.assertEqual(frozen['video'], f"/evidence/{listing['video']}")
        for name in listing['files']:
            size = (api.EVIDENCE_ROOT / name).stat().st_size
            response, body = self.get(f'/evidence/{name}')
            self.assertEqual((response.status, len(body)), (200, size))
            self.assertEqual(response.getheader('Accept-Ranges'), 'bytes')
            response, body = self.get(f'/evidence/{name}', {'Range': 'bytes=0-1'})
            self.assertEqual((response.status, len(body)), (206, 2))
            self.assertEqual(response.getheader('Content-Range'), f'bytes 0-1/{size}')
            response, body = self.get(f'/evidence/{name}', {'Range': f'bytes={size}-'})
            self.assertEqual(response.status, 416)
        self.assertEqual(self.get('/evidence/manifest.json')[0].status, 404)

    def test_demo_run_matches_the_published_rows(self):
        frozen = api.submission()['results']
        group = next(g for g in frozen['comparisons'] if g['scenario']['severity'] == 4)
        rows = {r['policy']: r for r in group['runs'] if r['seed'] == 1444}
        response, body = self.get('/api/scenario?seed=1444&size=40&severity=4&phase=execute')
        self.assertEqual(response.status, 200)
        live = json.loads(body)
        for key in ('evacuated', 'on_time_pickups_pct', 'truck_wait_cohort_minutes', 'longest_truck_wait_minutes',
                    'empty_km'):
            self.assertAlmostEqual(live['metrics'][key], rows['C'][key], places=6)
            self.assertAlmostEqual(live['conventional']['metrics'][key], rows['A'][key], places=6)


if __name__ == '__main__':
    unittest.main()
