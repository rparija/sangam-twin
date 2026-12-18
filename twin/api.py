"""Local simulator API. Spring can proxy it and durably store experiment results."""

from dataclasses import asdict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from mimetypes import guess_type
import os
from pathlib import Path
import re
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from .experiment import LABEL, chart, compare, csv_results
from .model import (CREWS, GATES, HOLDING_SLOTS, HORIZON, RAIL_CAPACITY, RAIL_DEPARTURES, RECOVERY_START,
                    SHORTAGE_END, SHORTAGE_START, WINDOW, Twin)

WEB_ROOT = (Path(__file__).resolve().parent.parent / 'web' / 'dist').resolve()
EVIDENCE_ROOT = Path(__file__).resolve().parent.parent / 'public-evidence'
CONTENT_TYPES = {'.zip': 'application/zip', '.mp4': 'video/mp4'}
ASSET_TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2', '.woff': 'font/woff'}
SIMULATION_SLOT = BoundedSemaphore(1)
BYTE_RANGE = re.compile(r'bytes=(\d*)-(\d*)$')


def manifest():
    """public-evidence/manifest.json names the submission run and every file that may be served."""
    try:
        return json.loads((EVIDENCE_ROOT / 'manifest.json').read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return {'files': []}


def evidence_files():
    return {f'/evidence/{name}': name for name in manifest().get('files', [])
            if Path(name).name == name and Path(name).suffix in CONTENT_TYPES}


@lru_cache(maxsize=1)
def submission():
    """Frozen submission results, read straight from the published ZIP so the screen cannot drift from it."""
    listing = manifest()
    try:
        with ZipFile(EVIDENCE_ROOT / listing['submission_zip']) as archive:
            results = json.loads(archive.read('results.json'))
    except (KeyError, FileNotFoundError, ValueError):
        return None
    return {'results': results, 'zip': f'/evidence/{listing["submission_zip"]}',
            'video': f'/evidence/{listing["video"]}' if listing.get('video') else None}


def crews(twin):
    busy = {}
    for move in twin.executed.values():
        if not move.rail and move.tick + twin.duration(move) > twin.tick:
            busy[move.trailer] = move.tick + twin.duration(move)
    short = SHORTAGE_START <= twin.tick < SHORTAGE_END
    return [dict(id=crew, state='on trip' if crew in busy else
                 'unavailable' if short and crew >= CREWS - twin.severity else 'available',
                 free_tick=busy.get(crew)) for crew in range(CREWS)]


def snapshot(twin):
    def describe(move):
        c = twin.containers[move.container]
        return dict(asdict(move), rail=move.rail, duration=twin.duration(move),
                    destination='Inland ICD' if c.rail_eligible else f'CFS {c.cfs + 1}',
                    handling='Rail handling' if move.rail else 'Road gate',
                    booked_tick=c.rail_due if move.rail else c.appointment,
                    release_tick=None if move.rail else move.tick)

    return dict(label=LABEL, tick=twin.tick, horizon=HORIZON, policy=twin.policy, severity=twin.severity,
                available_crews=CREWS - twin.severity if SHORTAGE_START <= twin.tick < SHORTAGE_END else CREWS,
                crews=crews(twin),
                model=dict(crews=CREWS, gates=GATES, holding_slots=HOLDING_SLOTS, rail_capacity=RAIL_CAPACITY,
                           rail_departures=list(RAIL_DEPARTURES), shortage_start=SHORTAGE_START,
                           shortage_end=SHORTAGE_END, recovery_start=RECOVERY_START, window=WINDOW),
                history=twin.history, metrics=twin.metrics(), solver_status=twin.solver_status,
                plan=[describe(m) for m in twin.last_plan],
                executed=[describe(m) for m in twin.executed.values()],
                containers=[dict(asdict(c), state='evacuated' if c.id in twin.executed else
                                 'awaiting arrival' if c.arrival >= twin.tick else
                                 'in holding area' if c.id in twin.holding else
                                 'ready' if c.ready <= twin.tick else 'awaiting release') for c in twin.containers])


@lru_cache(maxsize=16)
def evidence(seed, size, severity):
    return compare((seed, seed + 1, seed + 2), size, severity)


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, content_type='application/json; charset=utf-8', status=200, filename=None, headers=()):
        payload = data if isinstance(data, bytes) else (
            json.dumps(data) if content_type.startswith('application/json') else data
        ).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        if filename is not None:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)

    def respond_file(self, payload, content_type, filename):
        """A whole evidence file, or the one byte range asked for. Safari plays video only from a server
        that answers range requests."""
        size = len(payload)
        asked = BYTE_RANGE.match(self.headers.get('Range', ''))
        if not asked or not (asked[1] or asked[2]):
            self.respond(payload, content_type, filename=filename, headers=[('Accept-Ranges', 'bytes')])
            return
        if asked[1]:
            start, end = int(asked[1]), min(int(asked[2]) if asked[2] else size - 1, size - 1)
        else:
            start, end = max(0, size - int(asked[2])), size - 1
        if start > end:
            self.respond(b'', content_type, 416, headers=[('Content-Range', f'bytes */{size}')])
            return
        self.respond(payload[start:end + 1], content_type, 206, filename,
                     [('Accept-Ranges', 'bytes'), ('Content-Range', f'bytes {start}-{end}/{size}')])

    def do_HEAD(self):
        if urlsplit(self.path).path in evidence_files():
            self.do_GET()
        else:
            self.send_error(405)

    def do_GET(self):
        target = urlsplit(self.path)
        args = parse_qs(target.query)
        files = evidence_files()
        if target.path in files:
            filename = files[target.path]
            content_type = CONTENT_TYPES[Path(filename).suffix]
            try:
                payload = (EVIDENCE_ROOT / filename).read_bytes()
            except FileNotFoundError:
                self.respond({'error': 'Evidence file unavailable'}, status=404)
            else:
                self.respond_file(payload, content_type, filename if content_type == 'application/zip' else None)
            return
        if target.path == '/' or target.path.startswith('/assets/'):
            asset = (WEB_ROOT / ('index.html' if target.path == '/' else target.path[1:])).resolve()
            if asset.is_relative_to(WEB_ROOT) and asset.is_file():
                kind = ASSET_TYPES.get(asset.suffix) or guess_type(asset.name)[0] or 'application/octet-stream'
                self.respond(asset.read_bytes(), kind + ('; charset=utf-8' if kind.startswith('text/') else ''))
            else:
                self.respond('Dashboard unavailable. Run npm run build --prefix web first.', 'text/plain', 404)
            return
        if target.path == '/api/health':
            self.respond({'status': 'ok'})
            return
        if target.path == '/api/submission':
            frozen = submission()
            if frozen is None:
                self.respond({'error': 'Submission results are not bundled with this build.'}, status=404)
            else:
                self.respond(frozen)
            return
        if target.path not in ('/api/results', '/api/results.csv', '/api/comparison.html', '/api/scenario'):
            self.respond({'error': 'Unknown route'}, status=404)
            return
        if not SIMULATION_SLOT.acquire(blocking=False):
            self.respond({'error': 'Another simulation is running. Please retry in a moment.'}, status=503)
            return
        try:
            seed = int(args.get('seed', ['1444'])[0])
            size = int(args.get('size', ['40'])[0])
            severity = int(args.get('severity', ['4'])[0])
            if target.path in ('/api/results', '/api/results.csv', '/api/comparison.html'):
                results = evidence(seed, size, severity)
                expected = args.get('run_id', [None])[0]
                if expected and expected != results['run_id']:
                    self.respond({'error': 'This result expired. Rerun the comparison to export its new run ID.'}, status=409)
                elif target.path.endswith('.csv'):
                    self.respond(csv_results(results), 'text/csv; charset=utf-8')
                elif target.path.endswith('.html'):
                    self.respond(chart(results), 'text/html; charset=utf-8')
                else:
                    self.respond(results)
            else:
                phase = args.get('phase', ['start'])[0]
                stops = {'start': SHORTAGE_START, 'shortage': RECOVERY_START, 'plan': RECOVERY_START, 'execute': HORIZON}
                if phase not in stops:
                    raise ValueError('Unknown scenario phase')
                twin = Twin(seed, size, 0 if phase == 'start' else severity)
                while twin.tick < stops[phase]:
                    if phase == 'execute' and twin.tick >= RECOVERY_START:
                        twin.policy = 'C'
                    twin.advance()
                if phase == 'plan':
                    twin.policy = 'C'
                    twin.plan()
                result = snapshot(twin)
                result['phase'] = phase
                if phase == 'execute':
                    # The same workload and shortage left on conventional dispatch, for a side-by-side reading.
                    reference = Twin(seed, size, severity)
                    while reference.tick < HORIZON:
                        reference.advance()
                    result['conventional'] = dict(metrics=reference.metrics(), history=reference.history)
                self.respond(result)
        except ValueError as error:
            self.respond({'error': str(error)}, status=400)
        finally:
            SIMULATION_SLOT.release()


if __name__ == '__main__':
    address = os.environ.get('SIM_BIND', '127.0.0.1')
    port = int(os.environ.get('PORT', os.environ.get('SIM_PORT', '8000')))
    print(f'SANGAM simulation API at http://{address}:{port}', flush=True)
    ThreadingHTTPServer((address, port), Handler).serve_forever()
