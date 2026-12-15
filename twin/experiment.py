import argparse
from collections import Counter
import csv
from hashlib import sha256
from html import escape
from pathlib import Path
from statistics import mean, stdev
from io import StringIO
import json
from zipfile import ZipFile, ZIP_DEFLATED

from .model import HORIZON, RECOVERY_START, Twin
from .data import report as calibration_report

LABEL = 'Synthetic JNPA-inspired simulation with port-to-CFS transit calibrated to published aggregates.'
POLICIES = {'A': 'Conventional rules', 'B': 'Independent optimization', 'C': 'SANGAM joint optimization'}


def trial(seed, size, severity, policy):
    twin = Twin(seed, size, severity)
    while twin.tick < HORIZON:
        if twin.tick >= RECOVERY_START:
            twin.policy = policy
        twin.advance()
    return twin


def compare(seeds, size, severity):
    seeds = tuple(seeds)
    if not seeds or len(seeds) != len(set(seeds)):
        raise ValueError('Supply at least one seed, with no duplicates')
    runs = []
    solver_status = {}
    for seed in seeds:
        for policy in POLICIES:
            twin = trial(seed, size, severity, policy)
            runs.append(dict(seed=seed, policy=policy, **twin.metrics()))
            if policy == 'C':
                solver_status[str(seed)] = dict(twin.solver_calls)
    summary = {}
    for policy in POLICIES:
        group = [row for row in runs if row['policy'] == policy]
        summary[policy] = {}
        for metric in group[0].keys() - {'seed', 'policy'}:
            values = [row[metric] for row in group if row[metric] is not None]
            summary[policy][metric] = {'mean': round(mean(values), 3) if values else None,
                                       'sd': round(stdev(values), 3) if len(values) > 1 else None,
                                       'n': len(values)}
    for metric, base in summary['A'].items():
        for policy in POLICIES:
            entry = summary[policy][metric]
            current = entry['mean']
            entry['delta_vs_a'] = round(current - base['mean'], 3) if current is not None and base['mean'] is not None else None
            entry['pct_vs_a'] = (round(100 * entry['delta_vs_a'] / base['mean'], 2)
                                 if base['mean'] and entry['delta_vs_a'] is not None else None)
            paired = [(a[metric], b[metric]) for a, b in zip(
                (row for row in runs if row['policy'] == 'A'),
                (row for row in runs if row['policy'] == policy),
            ) if a[metric] is not None and b[metric] is not None]
            differences = [b - a for a, b in paired]
            entry['paired_delta'] = (dict(n=len(differences), mean=round(mean(differences), 3),
                                          min=round(min(differences), 3), max=round(max(differences), 3),
                                          sd=round(stdev(differences), 3) if len(differences) > 1 else None)
                                     if differences else None)
    status_counts = Counter()
    for counts in solver_status.values():
        status_counts.update(counts)
    results = {'label': LABEL, 'scenario': {'seeds': list(seeds), 'size': size, 'severity': severity,
                                            'cutoff_hours': HORIZON / 2},
               'policies': POLICIES, 'runs': runs, 'summary': summary, 'solver_status': solver_status}
    results['solver_status_totals'] = dict(status_counts)
    results['calibration'] = calibration_report(results)
    results['run_id'] = run_id(results)
    return results


def run_id(results):
    payload = json.dumps(results, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return 'jnpa-' + sha256(payload).hexdigest()[:16]


def csv_results(results):
    stream = StringIO(newline='')
    groups = results.get('comparisons', [results])
    rows = [dict(run_id=results['run_id'], severity=group['scenario']['severity'], **row)
            for group in groups for row in group['runs']]
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def chart(results):
    bars = []
    for group in results.get('comparisons', [results]):
        size, severity = (group['scenario'][key] for key in ('size', 'severity'))
        bars.append(f'<h2>{severity} unavailable crews</h2>')
        for policy, name in POLICIES.items():
            value = group['summary'][policy]['evacuated']['mean']
            cohort = group['summary'][policy]['cohort_hours_through_cutoff']['mean']
            bars.append(f'<p>{escape(name)} <meter min="0" max="{size}" value="{value}">{value:g}</meter> '
                        f'{value:g} / {size} evacuated · {cohort:g} h per cohort container</p>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>SANGAM comparison</title>'
            '<style>body{font:17px system-ui;margin:3rem;color:#152c32}meter{width:19rem;margin:0 1rem}</style>'
            '<h1>Mean containers evacuated by 24 hours</h1>' + f'<p>Run {escape(results["run_id"])}</p>' + ''.join(bars) +
            f'<p>{escape(results["label"])} Calibration covers aggregate port-to-CFS transit only.</p></html>')


def study(seeds, size, severities):
    if not severities or len(severities) != len(set(severities)):
        raise ValueError('Supply at least one severity, with no duplicates')
    seeds = tuple(seeds)
    return assemble_study(compare(seeds, size, severity) for severity in severities)


def assemble_study(comparisons):
    results = {'label': LABEL, 'comparisons': [
        {key: value for key, value in group.items() if key != 'run_id'} for group in comparisons
    ]}
    results['run_id'] = run_id(results)
    return results


def portal_results(results):
    groups = results['comparisons']
    scenario = groups[0]['scenario']
    seeds = ', '.join(map(str, scenario['seeds']))
    lines = [f'# Stage 2 results · {results["run_id"]}', '',
             f'Each severity uses {len(scenario["seeds"])} paired synthetic workloads of {scenario["size"]} containers '
             f'(seeds {seeds}). These fixed scenarios describe simulated shortage recovery. '
             'The sample standard deviations and paired ranges in the JSON describe this experiment.', '']
    for group in groups:
        lines += [f'## {group["scenario"]["severity"]} unavailable crews', '',
                  '| Mean at 24 hours | Conventional | Independent | Joint |', '| --- | ---: | ---: | ---: |']
        for label, key in PORTAL_METRICS:
            cells = [group['summary'][policy][key]['mean'] for policy in POLICIES]
            values = ' | '.join(f'{number:.2f}' if number is not None else '—' for number in cells)
            lines.append(f'| {label} | {values} |')
        joint = group['summary']['C']
        shifts = ', '.join(f'{name} {joint[metric]["pct_vs_a"]:+.2f}%'
                           for name, metric in (('evacuations', 'evacuated'), ('truck waiting', 'truck_wait_minutes'),
                                                ('total empty travel', 'empty_km'), ('empty km per evacuation', 'empty_km_per_evacuation'))
                           if joint[metric]['pct_vs_a'] is not None)
        if shifts:
            lines += ['', f'**Joint versus conventional:** {shifts}.']
        statuses = ', '.join(f'{key} ({value})' for key, value in sorted(group['solver_status_totals'].items()))
        calibration = group['calibration']['simulated_conventional_mean_hours']
        lines += ['', f'Joint planning status counts: {statuses}.',
                  f'Single August port-to-CFS check: conventional simulation {calibration} h versus published '
                  f'{group["calibration"]["report_holdout_hours"]} h.', '']
    lines += ['**Dwell.** The fixed-cohort metric averages yard entry to exit or hour 24, whichever comes first, '
              'over every workload container. Backlogged containers accrue time through the cutoff. Completed-only '
              'dwell has a changing denominator and should not be compared with the monthly LDB port-wide dwell.', '',
              '**Truck waiting.** For executed road moves, the clock starts at synthetic dispatch readiness '
              '(the original booked appointment minus one hour, floored at container arrival) and stops at gate service start. '
              'It includes time queued remotely for a feasible crew and gate slot. It excludes unserved requests, gate service '
              'and driving time.', '',
              '**Solver outcomes.** `fallback: UNKNOWN` uses the deterministic, feasibility-checked greedy plan. '
              '`no feasible candidates` makes no new commitment that tick. Zero violations applies to the constraints implemented '
              'in this model. The August result checks one transit aggregate. Operational decisions and their effects are synthetic.', '']
    return '\n'.join(lines)


PORTAL_METRICS = (
    ('Evacuations', 'evacuated'), ('Completion (%)', 'completion_rate_pct'), ('Backlog', 'backlog'),
    ('Fixed-cohort time in yard through cutoff (h/container)', 'cohort_hours_through_cutoff'),
    ('Completed-only dwell (h)', 'dwell_hours'), ('Truck waiting (min)', 'truck_wait_minutes'),
    ('Total empty travel (km)', 'empty_km'), ('Empty km per evacuation', 'empty_km_per_evacuation'),
    ('Missed rail connections', 'missed_rail'), ('Violations of modeled constraints', 'constraint_violations'),
)


def write_bundle(results, output):
    target = output / results['run_id']
    target.mkdir(parents=True)
    files = {'results.json': json.dumps(results, indent=2, sort_keys=True), 'results.csv': csv_results(results),
             'comparison.html': chart(results), 'portal-results.md': portal_results(results)}
    for name, content in files.items():
        (target / name).write_text(content, encoding='utf-8', newline='')
    with ZipFile(target.with_suffix('.zip'), 'x', compression=ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(target / name, name)
    return target.resolve()


def main():
    parser = argparse.ArgumentParser(description='Run paired SANGAM trials and export evidence')
    parser.add_argument('--out', type=Path, default=Path('out'))
    parser.add_argument('--seeds', nargs='+', type=int, default=list(range(1444, 1454)))
    parser.add_argument('--size', type=int, default=40)
    parser.add_argument('--severity', nargs='+', type=int, default=[3, 4])
    args = parser.parse_args()
    print(write_bundle(study(args.seeds, args.size, args.severity), args.out))


if __name__ == '__main__':
    main()
