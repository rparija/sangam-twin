"""Ingest reviewed NLDSL table rows and validate the aggregate route model."""
import argparse
import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

REFERENCE = Path(__file__).resolve().parent.parent / 'data' / 'jnpa_metrics.csv'
TRAIN = ('2026-06', '2026-07')
HOLDOUTS = ('2026-08', '2026-09', '2026-10', '2026-11')
FIT_METRIC = 'port_to_cfs_transit'
METRICS = ('import_port_dwell', FIT_METRIC)
MARKERS = {'2026-06': "Jun'26", '2026-07': "Jul'26", '2026-08': "Aug'26", '2026-09': "Sep'26",
           '2026-10': "Oct'26", '2026-11': "Nov'26"}


def verify_sources(path=REFERENCE):
    """Check the source-page import columns against the checked-in observations."""
    import pymupdf

    observations = ingest(path)
    checked = []
    pages = {}
    with path.open(encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source):
            url, page = row['source_url'], int(row['page'])
            if (url, page) not in pages:
                with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as response:
                    with pymupdf.open(stream=response.read(), filetype='pdf') as document:
                        pages[url, page] = document[page - 1].get_text().split('\nEXPORT')[0]
            content = pages[url, page]
            month, metric = row['month'], row['metric']
            label = 'Overall' if metric == 'import_port_dwell' else 'Port to CFS'
            match = re.search(rf'(?m)^{label}\s*\n\s*(\d+(?:\.\d+)?)', content)
            if ('JNPA Port Performance' not in content or 'IMPORT' not in content or
                    f'{MARKERS[month]}\n(in hrs)' not in content or not match or
                    Decimal(match.group(1)) != observations[month, metric]):
                raise ValueError(f'Original source no longer matches {month} {metric} on page {page}')
            checked.append({'month': month, 'metric': metric, 'page': page, 'source': url})
    return checked


def ingest(path=REFERENCE):
    observations = {}
    with path.open(encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source):
            key = row['month'], row['metric']
            value = Decimal(row['value'])
            url = urlsplit(row['source_url'])
            date.fromisoformat(row['retrieved_on'])
            if (key in observations or row['metric'] not in METRICS or row['month'] not in MARKERS
                    or row['unit'] != 'hours' or row['provenance'] != 'OBSERVED_PUBLIC'
                    or not value.is_finite() or value <= 0 or not row['definition'] or int(row['page']) < 1
                    or url.scheme != 'https' or url.hostname != 'nldsl.in' or not url.path.lower().endswith('.pdf')):
                raise ValueError(f'Invalid reference row for {key}')
            observations[key] = value
    missing = {(month, FIT_METRIC) for month in (*TRAIN, *HOLDOUTS)} - observations.keys()
    if missing:
        raise ValueError(f'Reference data lacks the JNPA port-to-CFS transit value for {sorted(missing)}')
    return observations


def fit_route_ticks(observations):
    pooled_hours = sum(observations[month, FIT_METRIC] for month in TRAIN) / len(TRAIN)
    center_ticks = int((pooled_hours * 2).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return center_ticks - 1, center_ticks + 1


def report(results=None):
    observations = ingest()
    routes = fit_route_ticks(observations)
    published = {month: float(observations[month, FIT_METRIC]) for month in HOLDOUTS}
    design_mean = sum(routes) / 4
    conventional = None if results is None else results['summary']['A']['port_to_cfs_hours']['mean']
    gaps = {month: round(abs(design_mean - hours), 3) for month, hours in published.items()}
    return {'provenance': 'CALIBRATED', 'fit_metric': FIT_METRIC, 'training_months': TRAIN,
            'training_hours': {month: float(observations[month, FIT_METRIC]) for month in TRAIN},
            'holdout_months': HOLDOUTS, 'holdout_hours': published,
            'route_tick_durations': routes, 'equal_mix_hours': design_mean,
            'holdout_absolute_error_hours': gaps, 'max_holdout_error_hours': max(gaps.values()),
            'mean_holdout_hours': round(sum(published.values()) / len(published), 3),
            'simulated_conventional_mean_hours': conventional,
            'simulated_conventional_max_error_hours': None if conventional is None else round(
                max(abs(conventional - hours) for hours in published.values()), 3),
            'dwell_validation': 'Outside scope: completed moves within 24 hours versus a full monthly port cohort.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--verify-sources', action='store_true', help='Check original NLDSL PDFs (requires PyMuPDF)')
    args = parser.parse_args()
    result = json.loads(args.results.read_text(encoding='utf-8')) if args.results else None
    if result and 'comparisons' in result:
        result = result['comparisons'][0]
    data = report(result)
    if args.verify_sources:
        data['verified_source_rows'] = verify_sources()
    payload = json.dumps(data, indent=2)
    if args.out:
        args.out.write_text(payload + '\n', encoding='utf-8')
    print(payload)
