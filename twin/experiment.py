import argparse
from collections import Counter
import copy
import csv
from hashlib import sha256
from html import escape
from pathlib import Path
from statistics import mean, stdev
from io import StringIO
import json
from zipfile import ZipFile, ZIP_DEFLATED

from . import model
from .model import AGEING_HOURS, HORIZON, RECOVERY_START, Twin
from .data import report as calibration_report
from .validate import breaches

LABEL = 'Synthetic JNPA-inspired simulation with port-to-CFS transit calibrated to published aggregates.'
POLICIES = {'A': 'Conventional dispatch', 'B': 'Independent optimization', 'C': 'SANGAM joint optimization'}
ABLATION = {'G': 'SANGAM priorities applied as a rule, without the solver'}
# Alternative planning priorities for the joint policy: (label, protect booked windows, ageing hours).
SETTINGS = (('Protect bookings, ageing 4 h', True, 4), ('Protect bookings, ageing 8 h', True, 8),
            ('Fair queue, ageing 6 h', False, AGEING_HOURS))
TIMING = 'solver_ms'


def trial(seed, size, severity, policy, **priorities):
    twin = Twin(seed, size, severity, **priorities)
    while twin.tick < HORIZON:
        if twin.tick >= RECOVERY_START:
            twin.policy = policy
        twin.advance()
    return twin


def describe(values):
    values = [value for value in values if value is not None]
    return {'mean': round(mean(values), 3) if values else None,
            'sd': round(stdev(values), 3) if len(values) > 1 else None, 'n': len(values)}


def paired(base_rows, rows, metric):
    differences = [b[metric] - a[metric] for a, b in zip(base_rows, rows)
                   if a[metric] is not None and b[metric] is not None]
    if not differences:
        return None
    return dict(n=len(differences), mean=round(mean(differences), 3), min=round(min(differences), 3),
                max=round(max(differences), 3), sd=round(stdev(differences), 3) if len(differences) > 1 else None)


def summarize(runs, policies):
    by_policy = {policy: [row for row in runs if row['policy'] == policy] for policy in policies}
    metrics = [key for key in runs[0] if key not in ('seed', 'policy')]
    summary = {policy: {metric: describe(row[metric] for row in rows) for metric in metrics}
               for policy, rows in by_policy.items()}
    for policy in policies:
        for metric in metrics:
            entry = summary[policy][metric]
            for code in ('A', 'B'):
                if code not in summary:
                    continue
                base = summary[code][metric]['mean']
                delta = round(entry['mean'] - base, 3) if entry['mean'] is not None and base is not None else None
                entry[f'delta_vs_{code.lower()}'] = delta
                entry[f'pct_vs_{code.lower()}'] = round(100 * delta / base, 2) if base and delta is not None else None
                entry[f'paired_delta_vs_{code.lower()}'] = paired(by_policy[code], by_policy[policy], metric)
            entry['paired_delta'] = entry.get('paired_delta_vs_a')
    return summary


def compare(seeds, size, severity, extras=False):
    seeds = tuple(seeds)
    if not seeds or len(seeds) != len(set(seeds)):
        raise ValueError('Supply at least one seed, with no duplicates')
    runs = []
    solver_status = {policy: {} for policy in POLICIES if policy != 'A'}
    checked = Counter()
    found = Counter()
    for seed in seeds:
        for policy in POLICIES:
            twin = trial(seed, size, severity, policy)
            runs.append(dict(seed=seed, policy=policy, **twin.metrics()))
            checked['runs'] += 1
            checked['moves'] += len(twin.executed)
            found.update(breaches(twin))
            if policy in solver_status:
                solver_status[policy][str(seed)] = dict(twin.solver_calls)
    summary = summarize(runs, POLICIES)
    totals = {}
    for policy, per_seed in solver_status.items():
        counts = Counter()
        for value in per_seed.values():
            counts.update(value)
        totals[policy] = dict(counts)
    results = {'label': LABEL, 'scenario': {'seeds': list(seeds), 'size': size, 'severity': severity,
                                            'cutoff_hours': HORIZON / 2},
               'policies': POLICIES, 'runs': runs, 'summary': summary, 'solver_status': solver_status,
               'solver_status_totals': totals,
               'independent_check': {'runs': checked['runs'], 'moves': checked['moves'], 'breaches': dict(found)}}
    if extras:
        rule_runs = [dict(seed=seed, policy='G', **trial(seed, size, severity, 'G').metrics()) for seed in seeds]
        results['ablation'] = {'policies': ABLATION, 'runs': rule_runs,
                               'summary': summarize([row for row in runs if row['policy'] in 'AB'] + rule_runs,
                                                    ('A', 'B', 'G'))['G']}
        joint_rows = [row for row in runs if row['policy'] == 'C']
        base_rows = [row for row in runs if row['policy'] == 'A']
        results['sensitivity'] = []
        for label, protect, hours in SETTINGS:
            rows = [dict(seed=seed, policy='C', **trial(seed, size, severity, 'C', protect_bookings=protect,
                                                        ageing_hours=hours).metrics()) for seed in seeds]
            results['sensitivity'].append({
                'label': label, 'protect_bookings': protect, 'ageing_hours': hours,
                'summary': {metric: dict(describe(row[metric] for row in rows),
                                         paired_delta_vs_a=paired(base_rows, rows, metric),
                                         paired_delta_vs_default=paired(joint_rows, rows, metric))
                            for metric in rows[0] if metric not in ('seed', 'policy')}})
    results['calibration'] = calibration_report(results)
    results['run_id'] = run_id(results)
    return results


def baseline(seeds, size):
    """Conventional dispatch with no shortage. It shows whether the booked day is workable before disruption."""
    rows = [dict(seed=seed, policy='A', **trial(seed, size, 0, 'A').metrics()) for seed in seeds]
    return {'scenario': {'seeds': list(seeds), 'size': size, 'severity': 0, 'cutoff_hours': HORIZON / 2},
            'runs': rows, 'summary': {metric: describe(row[metric] for row in rows)
                                      for metric in rows[0] if metric not in ('seed', 'policy')}}


def parameters():
    return {'tick_minutes': model.MINUTES, 'crews': model.CREWS, 'gates_per_tick': model.GATES,
            'holding_slots': model.HOLDING_SLOTS, 'rail_capacity': model.RAIL_CAPACITY,
            'rail_departure_ticks': list(model.RAIL_DEPARTURES), 'horizon_ticks': HORIZON,
            'shortage_ticks': [model.SHORTAGE_START, model.SHORTAGE_END], 'recovery_start_tick': RECOVERY_START,
            'pickup_window_ticks': model.WINDOW, 'lookahead_ticks': model.LOOKAHEAD,
            'booking_span_ticks': model.BOOKING_SPAN, 'cfs_transit_ticks': list(model.CFS_TRANSIT_TICKS),
            'move_value': model.BASE, 'missed_booking_cost': model.MISS, 'ageing_hours': AGEING_HOURS}


def stripped(results):
    """Results without wall-clock timing. Run IDs are built from this, so equal outcomes give equal IDs."""
    data = copy.deepcopy(results)

    def clean(node):
        if isinstance(node, dict):
            node.pop(TIMING, None)
            node.pop('run_id', None)
            for value in node.values():
                clean(value)
        elif isinstance(node, list):
            for value in node:
                clean(value)
    clean(data)
    return data


def run_id(results):
    payload = json.dumps(stripped(results), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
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


CHART_METRICS = (('evacuated', 'Containers evacuated by hour 24', '', 1),
                 ('on_time_pickups_pct', 'Booked pickups served by the end of their window', '%', 1),
                 ('truck_wait_cohort_minutes', 'Mean truck wait, all booked trucks', ' min', 0),
                 ('longest_truck_wait_minutes', 'Longest truck wait per workload', ' min', 0))
CHART_COLORS = {'A': '#8a94a0', 'B': '#c9a227', 'C': '#0f766e'}


def chart(results):
    groups = results.get('comparisons', [results])
    parts = []
    for group in groups:
        scenario = group['scenario']
        parts.append(f'<h2>{scenario["severity"]} of {model.CREWS} crews unavailable '
                     f'· {len(scenario["seeds"])} paired workloads of {scenario["size"]} containers</h2>')
        for key, title, unit, digits in CHART_METRICS:
            values = {policy: group['summary'][policy][key]['mean'] for policy in POLICIES}
            top = max(value or 0 for value in values.values()) or 1
            rows = []
            for index, (policy, name) in enumerate(POLICIES.items()):
                value = values[policy] or 0
                width = round(440 * value / top, 1)
                y = 8 + index * 26
                rows.append(f'<text x="0" y="{y + 13}" class="n">{escape(name)}</text>'
                            f'<rect x="210" y="{y}" width="{width}" height="18" rx="2" fill="{CHART_COLORS[policy]}"/>'
                            f'<text x="{218 + width}" y="{y + 13}" class="v">{value:.{digits}f}{unit}</text>')
            parts.append(f'<h3>{escape(title)}</h3><svg viewBox="0 0 760 90" role="img" '
                         f'aria-label="{escape(title)}">{"".join(rows)}</svg>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>SANGAM comparison</title>'
            '<style>body{font:15px system-ui,sans-serif;margin:2.5rem auto;max-width:800px;padding:0 1rem;color:#16202a}'
            'h1{font-size:1.5rem}h2{font-size:1.05rem;margin:2rem 0 .2rem;border-top:1px solid #dfe3e8;padding-top:1rem}'
            'h3{font-size:.9rem;font-weight:600;margin:1rem 0 .2rem;color:#46515d}svg{width:100%;height:auto}'
            '.n{font-size:13px;fill:#16202a}.v{font-size:13px;font-weight:600;fill:#16202a}p{color:#46515d}</style>'
            '<h1>SANGAM three-policy comparison at hour 24</h1>' + f'<p>Run {escape(results["run_id"])}. Means across '
            'paired seeds.</p>' + ''.join(parts) +
            f'<p>{escape(results["label"])} Calibration covers aggregate port-to-CFS transit only.</p></html>')


def study(seeds, size, severities):
    if not severities or len(severities) != len(set(severities)):
        raise ValueError('Supply at least one severity, with no duplicates')
    seeds = tuple(seeds)
    return assemble_study((compare(seeds, size, severity, extras=True) for severity in severities),
                          baseline(seeds, size))


def assemble_study(comparisons, no_shortage=None):
    results = {'label': LABEL, 'model': parameters(), 'comparisons': [
        {key: value for key, value in group.items() if key != 'run_id'} for group in comparisons
    ]}
    if no_shortage is not None:
        results['no_shortage_baseline'] = no_shortage
    results['run_id'] = run_id(results)
    return results


def portal_results(results):
    groups = results['comparisons']
    scenario = groups[0]['scenario']
    seeds = ', '.join(map(str, scenario['seeds']))
    lines = [f'# Stage 2 results · {results["run_id"]}', '',
             f'Each severity uses {len(scenario["seeds"])} paired synthetic workloads of {scenario["size"]} containers '
             f'(seeds {seeds}). Every policy sees the same workload, the same shortage and the same first five hours. '
             'Sample standard deviations and paired ranges are in the JSON.', '']
    quiet = results.get('no_shortage_baseline')
    if quiet:
        base = quiet['summary']
        lines += ['## Booked day without a shortage', '',
                  f'Conventional dispatch evacuates {base["evacuated"]["mean"]:.2f} of {scenario["size"]} containers, '
                  f'serves {base["on_time_pickups_pct"]["mean"]:.1f}% of booked pickups by the end of their window and misses '
                  f'{base["missed_rail"]["mean"]:.2f} rail connections. The disruption, not the booking plan, causes the '
                  'delays reported below.', '']
    for group in groups:
        lines += [f'## {group["scenario"]["severity"]} of {model.CREWS} crews unavailable', '',
                  '| Mean at 24 hours | Conventional | Independent | Joint |', '| --- | ---: | ---: | ---: |']
        for label, key in PORTAL_METRICS:
            cells = [group['summary'][policy][key]['mean'] for policy in POLICIES]
            values = ' | '.join(f'{number:.2f}' if number is not None else '—' for number in cells)
            lines.append(f'| {label} | {values} |')
        joint = group['summary']['C']
        for code, name in (('a', 'conventional'), ('b', 'independent')):
            shifts = []
            for title, metric in SHIFT_METRICS:
                entry = joint[metric]
                if entry[f'pct_vs_{code}'] is not None:
                    shifts.append(f'{title} {entry[f"pct_vs_{code}"]:+.1f}%')
            on_time = joint['on_time_pickups_pct'][f'delta_vs_{code}']
            shifts.insert(1, f'pickups by window end {on_time:+.1f} points')
            lines += ['', f'**Joint versus {name}:** {", ".join(shifts)}.']
        worst = ', '.join(f'{name} {max(run["longest_truck_wait_minutes"] for run in group["runs"] if run["policy"] == policy):.0f}'
                          for policy, name in (('A', 'conventional'), ('B', 'independent'), ('C', 'joint')))
        lines += ['', f'Longest truck wait in any one workload (min): {worst}.']
        gain = joint['evacuated']['paired_delta_vs_a']
        lines += ['', f'Joint evacuated between {gain["min"]:+.0f} and {gain["max"]:+.0f} containers against conventional '
                      f'across the {gain["n"]} paired workloads.']
        if 'ablation' in group:
            rule = group['ablation']['summary']
            lines += ['', f'**Solver contribution.** The same priorities applied as a rule, without the solver, evacuate '
                          f'{rule["evacuated"]["mean"]:.2f} containers and serve {rule["on_time_pickups_pct"]["mean"]:.1f}% '
                          f'of pickups by the end of their window.']
        if 'sensitivity' in group:
            lines += ['', '| Joint planning priority | Evacuated | Pickups by window end (%) | Mean truck wait (min) | '
                          'Longest truck wait per workload (min) |', '| --- | ---: | ---: | ---: | ---: |',
                      f'| Protect bookings, ageing {AGEING_HOURS} h (reported above) | {joint["evacuated"]["mean"]:.2f} | '
                      f'{joint["on_time_pickups_pct"]["mean"]:.1f} | {joint["truck_wait_cohort_minutes"]["mean"]:.1f} | '
                      f'{joint["longest_truck_wait_minutes"]["mean"]:.0f} |']
            for setting in group['sensitivity']:
                item = setting['summary']
                lines.append(f'| {setting["label"]} | {item["evacuated"]["mean"]:.2f} | '
                             f'{item["on_time_pickups_pct"]["mean"]:.1f} | {item["truck_wait_cohort_minutes"]["mean"]:.1f} | '
                             f'{item["longest_truck_wait_minutes"]["mean"]:.0f} |')
        statuses = '; '.join(f'{POLICIES[policy].split()[0]} — ' + ', '.join(
            f'{key} ({value})' for key, value in sorted(counts.items()))
            for policy, counts in group['solver_status_totals'].items())
        check = group['independent_check']
        calibration = group['calibration']
        lines += ['', f'Planning status counts: {statuses}.',
                  f'Independent re-check of {check["moves"]} executed moves in {check["runs"]} runs: '
                  f'{sum(check["breaches"].values())} breaches of the modeled constraints.',
                  f'Port-to-CFS check against {len(calibration["holdout_months"])} held-out months: conventional simulation '
                  f'{calibration["simulated_conventional_mean_hours"]} h; published '
                  f'{", ".join(str(calibration["holdout_hours"][month]) for month in calibration["holdout_months"])} h.', '']
    lines += ['**Policies.** Conventional dispatch serves booked pickups first come first served from their booked time '
              'with the first free crew and keeps every container on its booked mode. Independent optimization lets the '
              'fleet module fix the crew with the lowest empty distance for each job, then optimizes timing around that '
              'choice. Joint optimization chooses time and crew together. Rail-booked containers leave on their booked '
              'train under every policy.', '',
              '**Planning priority.** A move is worth a fixed value plus the delay cost it avoids. Missing a booked window '
              f'has a cost, and lateness cost grows with the square of lateness, so a truck {AGEING_HOURS} hours late '
              'outranks one protected booking. The priority table shows what other settings do.', '',
              '**Truck waiting.** The clock starts at synthetic dispatch readiness (one hour before the booked time, floored '
              'at container arrival) and stops at gate service start. The mean covers every booked road pickup whose truck '
              'was ready before hour 24. A pickup still unserved counts up to hour 24. The longest wait is the largest value '
              'in that same group for one workload. The tables average it over the workloads.', '',
              '**Booked window.** A pickup is served by the end of its window when gate service starts no later than one '
              'hour after the booked time. Service before the booked time counts. Conventional dispatch serves from the '
              'booked time. The optimizing policies may serve a ready truck up to one hour earlier.', '',
              '**Yard time.** The fixed-cohort metric averages yard entry to exit or hour 24, whichever comes first, over '
              'every workload container. It should not be compared with the monthly LDB port-wide dwell.', '',
              '**Limits.** Containers, appointments, crews and rail events are synthetic. One parameter, mean port-to-CFS '
              'transit, is calibrated to published aggregates. The shortage window is known to every policy from hour 2. '
              'Zero violations refers to the constraints implemented in this model.', '']
    return '\n'.join(lines)


PORTAL_METRICS = (
    ('Evacuations', 'evacuated'), ('Completion (%)', 'completion_rate_pct'), ('Backlog', 'backlog'),
    ('Booked pickups served by the end of their window (%)', 'on_time_pickups_pct'),
    ('Pickups that missed their window', 'missed_pickups'),
    ('Mean truck wait, all booked trucks (min)', 'truck_wait_cohort_minutes'),
    ('Longest truck wait per workload (min)', 'longest_truck_wait_minutes'),
    ('Fixed-cohort time in yard through cutoff (h/container)', 'cohort_hours_through_cutoff'),
    ('Total empty travel (km)', 'empty_km'), ('Empty km per evacuation', 'empty_km_per_evacuation'),
    ('Missed rail connections', 'missed_rail'), ('Violations of modeled constraints', 'constraint_violations'),
)
SHIFT_METRICS = (('evacuations', 'evacuated'), ('mean truck wait', 'truck_wait_cohort_minutes'),
                 ('longest truck wait per workload', 'longest_truck_wait_minutes'), ('yard time', 'cohort_hours_through_cutoff'),
                 ('total empty travel', 'empty_km'))


def bundle_files(results):
    return {'results.json': json.dumps(results, indent=2, sort_keys=True), 'results.csv': csv_results(results),
            'comparison.html': chart(results), 'portal-results.md': portal_results(results)}


def write_bundle(results, output):
    target = output / results['run_id']
    target.mkdir(parents=True)
    files = bundle_files(results)
    for name, content in files.items():
        (target / name).write_text(content, encoding='utf-8', newline='')
    with ZipFile(target.with_suffix('.zip'), 'x', compression=ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(target / name, name)
    return target.resolve()


def publish(results, folder):
    """Place the evidence ZIP where the demo serves it and record it as the submission run."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f'{results["run_id"]}.zip'
    with ZipFile(folder / name, 'w', compression=ZIP_DEFLATED) as archive:
        for filename, content in bundle_files(results).items():
            archive.writestr(filename, content)
    path = folder / 'manifest.json'
    listing = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    earlier = [run for run in listing.get('earlier_runs', []) if run != name]
    previous = listing.get('submission_zip')
    if previous and previous != name and previous not in earlier:
        earlier.append(previous)
    video = listing.get('video')
    listing.update(submission_run=results['run_id'], submission_zip=name, earlier_runs=earlier,
                   files=[name, *earlier, *([video] if video else [])])
    path.write_text(json.dumps(listing, indent=2) + '\n', encoding='utf-8')
    return folder / name


def main():
    parser = argparse.ArgumentParser(description='Run paired SANGAM trials and export evidence')
    parser.add_argument('--out', type=Path, default=Path('out'))
    parser.add_argument('--seeds', nargs='+', type=int, default=list(range(1444, 1454)))
    parser.add_argument('--size', type=int, default=40)
    parser.add_argument('--severity', nargs='+', type=int, default=[3, 4])
    parser.add_argument('--publish', type=Path, metavar='FOLDER',
                        help='also write the ZIP into this folder and record it in manifest.json')
    args = parser.parse_args()
    results = study(args.seeds, args.size, args.severity)
    if args.publish:
        print(publish(results, args.publish).resolve())
    else:
        print(write_bundle(results, args.out))


if __name__ == '__main__':
    main()
