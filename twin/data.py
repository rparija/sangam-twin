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
HOLDOUT = '2026-08'
METRICS = ('import_port_dwell', 'port_to_cfs_transit')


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
            marker = {'2026-06': "Jun'26", '2026-07': "Jul'26", '2026-08': "Aug'26"}[month]
            label = 'Overall' if metric == 'import_port_dwell' else 'Port to CFS'
            match = re.search(rf'(?m)^{label}\s*\n\s*(\d+(?:\.\d+)?)', content)
            if ('JNPA Port Performance' not in content or 'IMPORT' not in content or
                    f'{marker}\n(in hrs)' not in content or not match or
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
            if (key in observations or row['unit'] != 'hours' or row['provenance'] != 'OBSERVED_PUBLIC'
                    or not value.is_finite() or value <= 0 or not row['definition'] or int(row['page']) < 1
                    or url.scheme != 'https' or url.hostname != 'nldsl.in' or not url.path.lower().endswith('.pdf')):
                raise ValueError(f'Invalid reference row for {key}')
            observations[key] = value
    if observations.keys() != {(month, metric) for month in (*TRAIN, HOLDOUT) for metric in METRICS}:
        raise ValueError('Reference data must contain both JNPA metrics for all three months')
    return observations


def fit_route_ticks(observations):
    pooled_hours = sum(observations[month, 'port_to_cfs_transit'] for month in TRAIN) / len(TRAIN)
    center_ticks = int((pooled_hours * 2).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return center_ticks - 1, center_ticks + 1


def report(results=None):
    observations = ingest()
    routes = fit_route_ticks(observations)
    target = float(observations[HOLDOUT, 'port_to_cfs_transit'])
    design_mean = sum(routes) / 4
    conventional = None if results is None else results['summary']['A']['port_to_cfs_hours']['mean']
    return {'provenance': 'CALIBRATED', 'fit_metric': 'port_to_cfs_transit', 'training_months': TRAIN,
            'holdout_month': HOLDOUT, 'report_holdout_hours': target,
            'route_tick_durations': routes, 'equal_mix_hours': design_mean,
            'equal_mix_absolute_error_hours': round(abs(design_mean - target), 3),
            'simulated_conventional_mean_hours': conventional,
            'simulated_conventional_absolute_error_hours': None if conventional is None else round(abs(conventional - target), 3),
            'dwell_validation': 'Outside scope: completed moves within 24 hours versus a full monthly port cohort.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--verify-sources', action='store_true', help='Check original NLDSL PDFs (requires PyMuPDF)')
    args = parser.parse_args()
    result = json.loads(args.results.read_text(encoding='utf-8')) if args.results else None
    data = report(result)
    if args.verify_sources:
        data['verified_source_rows'] = verify_sources()
    payload = json.dumps(data, indent=2)
    if args.out:
        args.out.write_text(payload + '\n', encoding='utf-8')
    print(payload)
